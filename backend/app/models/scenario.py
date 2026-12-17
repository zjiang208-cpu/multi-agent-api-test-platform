from typing import Literal
from datetime import datetime, timezone

from pydantic import Field

from app.models.cases import TestCase
from app.models.execution import ExecutionResult
from app.models.projects import StrictModel


class ScenarioStep(StrictModel):
    step_id: str = Field(min_length=1, max_length=100, pattern=r'^[A-Za-z0-9_-]+$')
    case: TestCase
    exports: dict[str, str] = Field(default_factory=dict, max_length=30)


class Scenario(StrictModel):
    scenario_id: str = Field(min_length=1, max_length=100)
    version: int = Field(default=1, ge=1)
    setup: list[ScenarioStep] = Field(default_factory=list, max_length=30)
    steps: list[ScenarioStep] = Field(min_length=1, max_length=50)
    cleanup: list[ScenarioStep] = Field(default_factory=list, max_length=20)


class ScenarioStepResult(StrictModel):
    step_id: str
    phase: Literal['setup', 'steps', 'cleanup']
    status: Literal['passed', 'failed', 'error', 'blocked', 'skipped']
    reason: str | None = None
    execution: ExecutionResult | None = None


class ScenarioResult(StrictModel):
    run_id: str
    scenario_id: str
    plan_fingerprint: str
    status: Literal['passed', 'failed', 'error', 'blocked']
    cleanup_status: Literal['passed', 'incomplete', 'not_required']
    steps: list[ScenarioStepResult]


class ScenarioSnapshot(StrictModel):
    scenario: Scenario
    fingerprint: str
    base_url: str


class ScenarioConfirmation(StrictModel):
    fingerprint: str = Field(pattern=r'^[0-9a-f]{64}$')
    confirm: Literal[True]


class ScenarioApproval(StrictModel):
    approval_id: str
    scenario_id: str
    fingerprint: str
    session_id: str
    run_id: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ScenarioExecutionRequest(StrictModel):
    approval_id: str = Field(min_length=1, max_length=100, pattern=r'^[A-Za-z0-9_-]+$')
