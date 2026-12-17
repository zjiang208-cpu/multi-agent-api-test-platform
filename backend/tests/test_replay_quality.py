import httpx
import pytest

from app.assertions.engine import evaluate_assertion
from app.cases.validator import validate_case
from app.executor.http import HttpExecutor
from app.models.cases import Assertion, TestCase
from app.models.contracts import OperationContract
from app.models.projects import ProjectSettings
from app.workflow.assertion_rules import enrich_case_assertions


def make_case(*checks, headers=None):
    return TestCase(
        case_id="c", requirement_id="r", test_point_ids=["p"], evidence_refs=["e"],
        title="read", category="contract", steps=["read"], expected_behavior="rank值集合为1、1、2",
        request={"method": "GET", "path": "/items", "headers": headers or {}},
        assertions=[Assertion(assertion_id=str(i), evidence_refs=["e"], **check)
                    for i, check in enumerate(checks)],
    )


def errors(case, required=True):
    operation = OperationContract(operation_id="read", method="GET", path="/items",
                                  responses=[{"status_code": 200}], contract_metadata={"auth_required": required})
    return validate_case(case, known_test_points={"p"}, known_evidence={"e"}, operation=operation)


@pytest.mark.parametrize("values,passed", [
    ([2, 1, 1], True), ([2, 2, 1], False), ([1, 2], False), ([True, 1, 2], False),
    ([1, 1, 2, 2], False), ([1, None, 2], False),
])
def test_exact_array_projection(values, passed):
    case = make_case(dict(type="json_contains", path="$.items", expected={"rank": [1, 1, 2]}),
                     dict(type="json_value", path="$.items.length", expected=3))
    normalized = enrich_case_assertions(case, [])
    assert not errors(normalized)
    body = {"items": [{"rank": v} if v is not None else {} for v in values]}
    args = dict(body=body, status_code=200, headers={}, duration_ms=1)
    assert evaluate_assertion(normalized.assertions[0], **args).passed is passed
    assert not evaluate_assertion(case.assertions[0], **args).passed
    assert enrich_case_assertions(normalized, []) == normalized


def test_field_multiset_requires_an_explicit_projection():
    check = dict(type="json_contains", path="$", expected={"rank": [1, 2]})
    case = make_case(check)
    assert enrich_case_assertions(case, []) == case
    assert errors(make_case(dict(check, operator="field_multiset", expected={"rank": 2})))
    assert errors(make_case(dict(check, operator="field_multiset", type="json_value")))


@pytest.mark.parametrize("kind", ["expired", "nonexistent"])
def test_negative_auth_conflict_only_on_protected_operation(kind):
    headers = {"Authorization": f"$AUTH_FIXTURE[{kind}:token]"}
    case = make_case(dict(type="status_code", expected=400), headers=headers)
    assert not errors(case, required=False)
    assert errors(case) == ["negative authentication fixture conflicts with HTTP 400"]
    assert not errors(make_case(dict(type="status_code", expected=401), headers=headers))


@pytest.mark.asyncio
@pytest.mark.parametrize("content,exists", [(b"", False), (b'""', True), (b"null", True)])
async def test_empty_body_and_explicit_auth_fixture(content, exists):
    def respond(request):
        assert request.headers["authorization"].startswith("__api_test_nonexistent_token_")
        return httpx.Response(401, content=content, headers={"Content-Type": "application/json"})

    case = make_case(dict(type="json_exists", path="$", expected=exists),
                     headers={"Authorization": "$AUTH_FIXTURE[nonexistent:token]"})
    executor = HttpExecutor(auth_token="valid", transport=httpx.MockTransport(respond))
    result = await executor.execute(case, ProjectSettings(sut_target={"base_url": "http://127.0.0.1:8080"}))
    assert result.status == "passed"
