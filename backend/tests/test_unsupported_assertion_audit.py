from app.cases.validator import unsupported_assertion_ids
from app.models.cases import Assertion, RequestTemplate, TestCase


def _case(*assertions: Assertion) -> TestCase:
    return TestCase(
        case_id="CASE-PATH-AUDIT",
        requirement_id="REQ-PATH-AUDIT",
        test_point_ids=["TP-PATH-AUDIT"],
        title="path audit",
        category="contract",
        steps=["send request"],
        expected_behavior="response is checked",
        request=RequestTemplate(method="GET", path="/items"),
        assertions=list(assertions),
        evidence_refs=["E-CONTRACT"],
    )


def test_unsupported_assertion_audit_catches_missing_and_wildcard_paths():
    case = _case(
        Assertion(
            assertion_id="ASSERT-MISSING-PATH",
            type="json_exists",
            evidence_refs=["E-CONTRACT"],
        ),
        Assertion(
            assertion_id="ASSERT-WILDCARD-PATH",
            type="json_type",
            path="$.data[*].id",
            expected="integer",
            evidence_refs=["E-CONTRACT"],
        ),
        Assertion(
            assertion_id="ASSERT-SUPPORTED-PATH",
            type="json_type",
            path="$.data[0].id",
            expected="integer",
            evidence_refs=["E-CONTRACT"],
        ),
    )

    assert unsupported_assertion_ids(case) == {
        "ASSERT-MISSING-PATH",
        "ASSERT-WILDCARD-PATH",
    }
