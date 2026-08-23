from __future__ import annotations

from app.models.execution import AssertionResult, ExecutionAttempt, ExecutionResult, RunResult
from app.models.reports import ReportSnapshot
from app.reports.service import ReportService
from app.reports.store import ReportStore


def test_report_snapshot_aggregates_failures_and_traceability(tmp_path):
    run = RunResult(
        run_id="run-1",
        project_id="project-1",
        requirement_id="REQ-1",
        results=[
            ExecutionResult(
                result_id="result-1",
                case_id="CASE-1",
                requirement_id="REQ-1",
                status="passed",
                method="GET",
                url="http://127.0.0.1/items/1",
                assertion_results=[
                    AssertionResult(assertion_id="A-1", passed=True, message="assertion passed")
                ],
                attempts=[
                    ExecutionAttempt(
                        attempt_number=1,
                        outcome="response",
                        status_code=200,
                        duration_ms=2,
                    )
                ],
            ),
            ExecutionResult(
                result_id="result-2",
                case_id="CASE-2",
                requirement_id="REQ-1",
                status="failed",
                method="GET",
                url="http://127.0.0.1/items/2",
                status_code=200,
                attempts=[
                    ExecutionAttempt(
                        attempt_number=1,
                        outcome="timeout",
                        retryable=True,
                        duration_ms=3,
                    ),
                    ExecutionAttempt(
                        attempt_number=2,
                        trigger="retry",
                        outcome="response",
                        status_code=200,
                        duration_ms=2,
                    ),
                ],
                assertion_results=[
                    AssertionResult(assertion_id="A-2", passed=False, message="assertion failed")
                ],
            ),
        ],
        passed_count=1,
        failed_count=1,
        error_count=0,
    )
    report = ReportService.build(run)
    assert report.status == "mixed"
    assert report.assertion_total == 2
    assert report.assertion_failures == 1
    assert report.failure_case_ids == ["CASE-2"]
    store = ReportStore(tmp_path, "project-1")
    store.save(report)
    assert report.attempt_total == 3
    assert report.retried_case_count == 1
    assert report.retry_attempt_count == 1
    assert report.error_categories == {"timeout": 1}
    assert ReportStore(tmp_path, "project-1").get(report.report_id).run_id == "run-1"
    assert len(ReportStore(tmp_path, "project-1").list()) == 1
    assert (tmp_path / "projects" / "project-1" / "reports" / f"{report.report_id}.yaml").exists()


def test_report_comparison_identifies_regressions_and_recoveries():
    baseline = ReportSnapshot(
        report_id="report-baseline",
        run_id="run-baseline",
        project_id="project-1",
        requirement_id="REQ-1",
        status="mixed",
        total_cases=2,
        passed_cases=1,
        failed_cases=1,
        error_cases=0,
        assertion_total=2,
        assertion_failures=1,
        retry_attempt_count=1,
        failure_case_ids=["CASE-RECOVERED", "CASE-STILL-FAILING"],
        by_api={
            "get-item": {"total": 2, "passed": 1, "failed": 1, "error": 0}
        },
    )
    current = ReportSnapshot(
        report_id="report-current",
        run_id="run-current",
        project_id="project-1",
        requirement_id="REQ-1",
        status="mixed",
        total_cases=3,
        passed_cases=1,
        failed_cases=1,
        error_cases=1,
        assertion_total=3,
        assertion_failures=2,
        retry_attempt_count=2,
        failure_case_ids=["CASE-NEW", "CASE-STILL-FAILING"],
        by_api={
            "get-item": {"total": 3, "passed": 1, "failed": 1, "error": 1}
        },
    )

    comparison = ReportService.compare(baseline, current)

    assert comparison.total_cases_delta == 1
    assert comparison.error_cases_delta == 1
    assert comparison.assertion_failures_delta == 1
    assert comparison.retry_attempts_delta == 1
    assert comparison.newly_non_passing_case_ids == ["CASE-NEW"]
    assert comparison.recovered_case_ids == ["CASE-RECOVERED"]
    assert comparison.still_non_passing_case_ids == ["CASE-STILL-FAILING"]
    assert comparison.by_api["get-item"].model_dump() == {
        "total": 1,
        "passed": 0,
        "failed": 0,
        "error": 1,
    }
