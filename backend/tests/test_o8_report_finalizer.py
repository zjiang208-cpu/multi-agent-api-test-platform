from __future__ import annotations

import ast
from pathlib import Path

from app.models.execution import RunResult
from app.reports.store import ReportStore
from app.runs.store import RunStore
from app.workflow.models import FinalCaseSet
from app.workflow.report_finalizer import ExecutionReportFinalizer


def _run(*, queue_run_id: str | None = None) -> RunResult:
    return RunResult(
        run_id="run-finalizer",
        project_id="project-finalizer",
        requirement_id="BATCH" if queue_run_id else "REQ-ITEM",
        queue_run_id=queue_run_id,
        approval_id="approval-finalizer",
        target_environment="local",
        base_url="http://127.0.0.1:8001",
        results=[],
        passed_count=0,
        failed_count=0,
        error_count=0,
    )


def _final_cases(
    final_case_set_id: str,
    requirement_id: str,
    *,
    gap: str | None = None,
    question: str | None = None,
) -> FinalCaseSet:
    return FinalCaseSet(
        final_case_set_id=final_case_set_id,
        requirement_id=requirement_id,
        requirement_fingerprint=f"fingerprint-{requirement_id}",
        api_operation_id=f"operation-{requirement_id}",
        status="READY",
        remaining_gaps=[gap] if gap else [],
        unresolved_questions=[question] if question else [],
    )


def test_report_finalizer_persists_run_and_quality_report(tmp_path):
    run = _run()
    final_cases = _final_cases(
        "final-single",
        "REQ-ITEM",
        gap="missing boundary case",
    )

    report = ExecutionReportFinalizer(tmp_path).finalize(
        "project-finalizer",
        run,
        final_case_sets=[final_cases],
    )

    persisted_run = RunStore(tmp_path, "project-finalizer").get(run.run_id)
    persisted_report = ReportStore(tmp_path, "project-finalizer").get(report.report_id)
    assert persisted_run is not None
    assert persisted_run.model_dump(mode="json") == run.model_dump(mode="json")
    assert persisted_report is not None
    assert persisted_report.model_dump(mode="json") == report.model_dump(mode="json")
    assert report.quality_state == "WITH_GAPS"
    assert report.coverage_summary is not None
    assert report.coverage_summary.gap_count == 1
    assert report.remaining_gaps == ["missing boundary case"]


def test_report_finalizer_preserves_batch_quality_aggregation(tmp_path):
    run = _run(queue_run_id="queue-finalizer")
    final_sets = [
        _final_cases("final-one", "REQ-ONE", gap="shared gap"),
        _final_cases(
            "final-two",
            "REQ-TWO",
            gap="shared gap",
            question="confirm error response",
        ),
    ]

    report = ExecutionReportFinalizer(tmp_path).finalize(
        "project-finalizer",
        run,
        final_case_sets=final_sets,
    )

    assert report.queue_run_id == "queue-finalizer"
    assert report.quality_state == "NEEDS_REVIEW"
    assert report.coverage_summary is not None
    assert report.coverage_summary.gap_count == 2
    assert report.coverage_summary.unresolved_question_count == 1
    assert report.remaining_gaps == ["shared gap"]
    assert report.unresolved_questions == ["confirm error response"]


def test_report_finalizer_has_no_executor_auth_provider_or_orchestrator_dependency():
    module_path = Path(__file__).parents[1] / "app" / "workflow" / "report_finalizer.py"
    tree = ast.parse(module_path.read_text(encoding="utf-8"))
    imports = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
    }
    imports.update(
        node.module or ""
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
    )

    forbidden = ("app.executor", "app.providers", "app.workflow.execution", "http", "requests")
    assert not [name for name in imports if any(part in name for part in forbidden)]


def test_execution_services_delegate_report_finalization_to_one_boundary():
    execution_path = Path(__file__).parents[1] / "app" / "workflow" / "execution.py"
    source = execution_path.read_text(encoding="utf-8")

    assert "ReportService.build(" not in source
    assert ".save(report)" not in source
    assert source.count("self.report_finalizer.finalize(") == 2
