"""Internal sequential runner; user-facing approval routes are a separate integration."""
from __future__ import annotations

import hashlib
import json
import re
from copy import deepcopy
from uuid import uuid4

from app.assertions.engine import read_json_path
from app.executor.http import HttpExecutor
from app.models.cases import TestCase
from app.models.projects import ProjectSettings
from app.models.scenario import Scenario, ScenarioResult, ScenarioStepResult


VARIABLE = re.compile(r'\$\{([A-Za-z_][A-Za-z0-9_]*)\}')
NAME = re.compile(r'[A-Za-z_][A-Za-z0-9_]*')
PATH = re.compile(r'\$(?:\.[A-Za-z_][A-Za-z0-9_]*|\[\d+\])*')


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


def _bind(value, variables):
    if isinstance(value, dict):
        return {key: _bind(item, variables) for key, item in value.items()}
    if isinstance(value, list):
        return [_bind(item, variables) for item in value]
    if not isinstance(value, str):
        return value
    match = VARIABLE.fullmatch(value)
    if match:
        return deepcopy(variables[match[1]])
    return VARIABLE.sub(lambda match: str(variables[match[1]]), value)


def _fingerprint(scenario, settings):
    payload = [scenario.model_dump(mode='json'), settings.model_dump(mode='json')]
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


class _ExtractingExecutor(HttpExecutor):
    def __init__(self, exports, **kwargs):
        super().__init__(max_attempts=1, **kwargs)
        self.exports = exports
        self.values = {}
        self.extraction_failed = False

    def _observe_passed_response(self, body):
        try:
            values = {name: read_json_path(body, path) for name, path in self.exports.items()}
            if any(type(value) not in (str, int, float, bool) for value in values.values()):
                raise ValueError('Only scalar exports supported')
            self.values = values
        except (KeyError, ValueError, TypeError, IndexError):
            self.extraction_failed = True


class ScenarioExecutor:
    """Approval is explicit, bound to all settings and consumed once per run.

    Kept internal until wired to the platform's human approval UI. Instances are
    process-local; restarting invalidates approvals and never replays requests.
    """

    def __init__(self, *, transport=None):
        self.transport = transport
        self._approvals: dict[str, str] = {}

    def _validate(self, scenario, settings):
        HttpExecutor().validate_target(str(settings.sut_target.base_url))
        names, ids = set(), set()
        for phase in ('setup', 'steps', 'cleanup'):
            for step in getattr(scenario, phase):
                if step.step_id in ids:
                    raise ValueError('Duplicate step ID')
                ids.add(step.step_id)
                request = step.case.request
                if request.method.upper() not in {'GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'HEAD', 'OPTIONS'}:
                    raise ValueError('Unsupported HTTP method')
                if not request.path.startswith('/') or request.path.startswith('//'):
                    raise ValueError('Relative operation path required')
                for value in _strings(step.case.model_dump()):
                    refs = set(VARIABLE.findall(value))
                    if refs - names or '${' in VARIABLE.sub('', value):
                        raise ValueError('Unknown, forward or invalid variable reference')
                for name, path in step.exports.items():
                    if not NAME.fullmatch(name) or name in names or not PATH.fullmatch(path):
                        raise ValueError('Invalid or duplicate export')
                    names.add(name)

    def approve(self, scenario: Scenario, settings: ProjectSettings) -> str:
        scenario = Scenario.model_validate(scenario.model_dump())
        settings = ProjectSettings.model_validate(settings.model_dump())
        self._validate(scenario, settings)
        approval = uuid4().hex
        self._approvals[approval] = _fingerprint(scenario, settings)
        return approval

    async def execute(self, scenario: Scenario, settings: ProjectSettings, approval: str | None) -> ScenarioResult:
        scenario = Scenario.model_validate(scenario.model_dump())
        settings = ProjectSettings.model_validate(settings.model_dump())
        self._validate(scenario, settings)
        fingerprint = _fingerprint(scenario, settings)
        if approval is None or self._approvals.pop(approval, None) != fingerprint:
            raise ValueError('Missing, changed or consumed scenario approval')
        variables = {}
        results = []
        status = 'passed'
        interrupted = False

        async def run_step(step, phase):
            try:
                case = TestCase.model_validate(_bind(step.case.model_dump(), variables))
            except (KeyError, ValueError, TypeError):
                return ScenarioStepResult(step_id=step.step_id, phase=phase, status='blocked', reason='Required binding missing or invalid')
            executor = _ExtractingExecutor(step.exports, transport=self.transport)
            try:
                result = await executor.execute(case, settings)
                if result.status == 'passed' and executor.extraction_failed:
                    return ScenarioStepResult(step_id=step.step_id, phase=phase, status='blocked', reason='Required response export missing or not scalar', execution=result)
                if result.status == 'passed':
                    variables.update(executor.values)
                step_status = result.status
                if phase == 'setup' and step_status == 'failed':
                    step_status = 'blocked'
                return ScenarioStepResult(step_id=step.step_id, phase=phase, status=step_status, execution=result)
            except Exception:
                return ScenarioStepResult(step_id=step.step_id, phase=phase, status='error', reason='Step execution error')
            finally:
                executor.values.clear()

        try:
            for phase in ('setup', 'steps'):
                for step in getattr(scenario, phase):
                    if status != 'passed':
                        results.append(ScenarioStepResult(step_id=step.step_id, phase=phase, status='skipped', reason='Previous step did not complete'))
                        continue
                    result = await run_step(step, phase)
                    results.append(result)
                    if result.status != 'passed':
                        status = result.status
        except BaseException:
            interrupted = True
            raise
        finally:
            try:
                for step in scenario.cleanup:
                    results.append(await run_step(step, 'cleanup'))
            except BaseException:
                variables.clear()
                raise
            finally:
                if interrupted:
                    variables.clear()

        cleanup_results = [result for result in results if result.phase == 'cleanup']
        cleanup_status = ('not_required' if not cleanup_results else
                          'passed' if all(result.status == 'passed' for result in cleanup_results) else 'incomplete')
        # Also scrub dynamically exported strings in arbitrary fields and URLs.
        # Values are runtime-only, including credentials extracted before preview masking.
        secrets = sorted({v for v in variables.values() if isinstance(v, str) and v}, key=len, reverse=True)
        def scrub(value):
            if isinstance(value, str):
                for secret in secrets:
                    value = value.replace(secret, '[REDACTED]')
                return value
            if isinstance(value, dict):
                return {key: scrub(item) for key, item in value.items()}
            if isinstance(value, list):
                return [scrub(item) for item in value]
            return value
        try:
            safe_results = []
            for result in results:
                payload = result.model_dump()
                execution = payload.get('execution')
                if execution:
                    # Keep status enums and identifiers intact; only payload and
                    # diagnostic fields can contain runtime values.
                    for key in ('url', 'response_headers', 'response_body', 'error_message'):
                        execution[key] = scrub(execution.get(key))
                    for assertion in execution['assertion_results']:
                        for key in ('expected', 'actual', 'message'):
                            assertion[key] = scrub(assertion.get(key))
                safe_results.append(ScenarioStepResult.model_validate(payload))
            return ScenarioResult(run_id=uuid4().hex, scenario_id=scenario.scenario_id,
                                  plan_fingerprint=fingerprint, status=status,
                                  cleanup_status=cleanup_status, steps=safe_results)
        finally:
            variables.clear()
