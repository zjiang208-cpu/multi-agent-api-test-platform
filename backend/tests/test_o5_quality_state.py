from __future__ import annotations

from app.models.execution import RunResult
from app.reports.service import ReportService
from app.workflow.execution import HumanGateService
from app.workflow.models import FinalCaseSet
from app.workflow.store import WorkflowStore
from tests.test_human_gate import _persist_ready_workflow


def _legacy_payload(**updates):
    payload = {
        "final_case_set_id": "final-legacy",
        "requirement_id": "REQ-LEGACY",
        "requirement_fingerprint": "fingerprint",
        "cases": [],
        "added_case_ids": [],
        "remaining_gaps": [],
        "unresolved_questions": [],
        "status": "READY",
        "assembly_errors": [],
    }
    payload.update(updates)
    return payload


def test_legacy_final_case_artifact_derives_complete_quality_without_migration():
    final_cases = FinalCaseSet.model_validate(_legacy_payload())

    assert final_cases.status == "READY"
    assert final_cases.execution_readiness == "READY"
    assert final_cases.quality_state == "COMPLETE"
    assert final_cases.coverage_summary.gap_count == 0
    assert final_cases.coverage_summary.unresolved_question_count == 0


def test_ready_cases_with_gaps_and_questions_expose_orthogonal_quality_states():
    with_gaps = FinalCaseSet.model_validate(
        _legacy_payload(remaining_gaps=["TP-2 remains uncovered"])
    )
    needs_review = FinalCaseSet.model_validate(
        _legacy_payload(unresolved_questions=["Which error code is authoritative?"])
    )
    not_executable = FinalCaseSet.model_validate(
        _legacy_payload(
            status="NEEDS_CLARIFICATION",
            assembly_errors=["no test cases were generated"],
        )
    )

    assert (with_gaps.execution_readiness, with_gaps.quality_state) == (
        "READY",
        "WITH_GAPS",
    )
    assert with_gaps.coverage_summary.gap_count == 1
    assert (needs_review.execution_readiness, needs_review.quality_state) == (
        "READY",
        "NEEDS_REVIEW",
    )
    assert needs_review.coverage_summary.unresolved_question_count == 1
    assert not_executable.execution_readiness == "NOT_EXECUTABLE"


def test_human_gate_requires_explicit_partial_coverage_confirmation(tmp_path):
    project_id, _, snapshot, project_service = _persist_ready_workflow(tmp_path)
    payload = snapshot.final_cases.model_dump(mode="json")
    for field in ("execution_readiness", "quality_state", "coverage_summary"):
        payload.pop(field, None)
    payload["remaining_gaps"] = ["TP-PARTIAL remains uncovered"]
    partial = FinalCaseSet.model_validate(payload)
    store = WorkflowStore(tmp_path, project_id)
    store.save_run(snapshot.model_copy(update={"final_cases": partial}))
    store.save_final_cases(partial)
    gate = HumanGateService(project_service, tmp_path)
    case_ids = [case.case_id for case in partial.cases]

    try:
        gate.approve(
            project_id,
            snapshot.workflow_id,
            final_case_set_id=partial.final_case_set_id,
            target_environment="local",
            base_url="http://127.0.0.1:8081",
            case_ids=case_ids,
            case_count=len(case_ids),
            side_effect_case_ids=[],
            side_effects_confirmed=False,
            partial_coverage_confirmed=False,
        )
    except Exception as exc:
        assert "coverage" in str(exc).lower() or "gap" in str(exc).lower()
    else:
        raise AssertionError("partial coverage was approved without explicit confirmation")

    approval = gate.approve(
        project_id,
        snapshot.workflow_id,
        final_case_set_id=partial.final_case_set_id,
        target_environment="local",
        base_url="http://127.0.0.1:8081",
        case_ids=case_ids,
        case_count=len(case_ids),
        side_effect_case_ids=[],
        side_effects_confirmed=False,
        partial_coverage_confirmed=True,
    )

    assert approval.quality_state == "WITH_GAPS"
    assert approval.partial_coverage_confirmed is True
    assert approval.gap_count == 1


def test_report_preserves_quality_summary_and_gap_details():
    final_cases = FinalCaseSet.model_validate(
        _legacy_payload(
            remaining_gaps=["TP-2 remains uncovered"],
            unresolved_questions=["Confirm the 409 response contract"],
        )
    )
    run = RunResult(
        run_id="run-quality",
        project_id="project-quality",
        requirement_id="REQ-LEGACY",
        results=[],
        passed_count=0,
        failed_count=0,
        error_count=0,
    )

    report = ReportService.build(run, final_case_sets=[final_cases])

    assert report.quality_state == "NEEDS_REVIEW"
    assert report.coverage_summary.gap_count == 1
    assert report.remaining_gaps == ["TP-2 remains uncovered"]
    assert report.unresolved_questions == ["Confirm the 409 response contract"]
