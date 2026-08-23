from __future__ import annotations

from collections import Counter
from uuid import uuid4

from app.models.execution import RunResult
from app.models.reports import ReportComparison, ReportCountDelta, ReportSnapshot


class ReportService:
    @staticmethod
    def build(run: RunResult) -> ReportSnapshot:
        total_assertions = sum(len(item.assertion_results) for item in run.results)
        failed_assertions = sum(
            sum(not assertion.passed for assertion in item.assertion_results)
            for item in run.results
        )
        attempt_total = sum(len(item.attempts) for item in run.results)
        retried_case_count = sum(len(item.attempts) > 1 for item in run.results)
        retry_attempt_count = sum(max(0, len(item.attempts) - 1) for item in run.results)
        error_categories: Counter[str] = Counter()
        for result in run.results:
            if result.attempts:
                error_categories.update(
                    attempt.outcome
                    for attempt in result.attempts
                    if attempt.outcome != "response"
                )
            elif result.error_category:
                error_categories[result.error_category] += 1
        statuses = {item.status for item in run.results}
        if not statuses or statuses == {"passed"}:
            status = "passed"
        elif statuses == {"failed"}:
            status = "failed"
        elif statuses == {"error"}:
            status = "error"
        else:
            status = "mixed"
        return ReportSnapshot(
            report_id=f"report-{uuid4().hex}",
            run_id=run.run_id,
            project_id=run.project_id,
            requirement_id=run.requirement_id,
            queue_run_id=run.queue_run_id,
            status=status,
            total_cases=len(run.results),
            passed_cases=run.passed_count,
            failed_cases=run.failed_count,
            error_cases=run.error_count,
            assertion_total=total_assertions,
            attempt_total=attempt_total,
            retried_case_count=retried_case_count,
            retry_attempt_count=retry_attempt_count,
            error_categories=dict(sorted(error_categories.items())),
            assertion_failures=failed_assertions,
            traceability={
                "cases": len(run.results),
                "execution_results": len(run.results),
                "assertions": total_assertions,
            },
            failure_case_ids=[item.case_id for item in run.results if item.status != "passed"],
            by_api=ReportService._by_api(run),
        )

    @staticmethod
    def _by_api(run: RunResult) -> dict[str, dict[str, int]]:
        grouped: dict[str, dict[str, int]] = {}
        for result in run.results:
            key = result.api_operation_id or result.requirement_id
            summary = grouped.setdefault(key, {"total": 0, "passed": 0, "failed": 0, "error": 0})
            summary["total"] += 1
            if result.status == "passed":
                summary["passed"] += 1
            elif result.status == "failed":
                summary["failed"] += 1
            elif result.status == "error":
                summary["error"] += 1

        return grouped
    @staticmethod
    def compare(
        baseline: ReportSnapshot,
        current: ReportSnapshot,
    ) -> ReportComparison:
        if baseline.project_id != current.project_id:
            raise ValueError("reports must belong to the same project")
        baseline_failures = set(baseline.failure_case_ids)
        current_failures = set(current.failure_case_ids)
        api_keys = sorted(set(baseline.by_api) | set(current.by_api))
        by_api = {
            key: ReportCountDelta(
                total=current.by_api.get(key, {}).get("total", 0)
                - baseline.by_api.get(key, {}).get("total", 0),
                passed=current.by_api.get(key, {}).get("passed", 0)
                - baseline.by_api.get(key, {}).get("passed", 0),
                failed=current.by_api.get(key, {}).get("failed", 0)
                - baseline.by_api.get(key, {}).get("failed", 0),
                error=current.by_api.get(key, {}).get("error", 0)
                - baseline.by_api.get(key, {}).get("error", 0),
            )
            for key in api_keys
        }
        return ReportComparison(
            baseline_report_id=baseline.report_id,
            current_report_id=current.report_id,
            project_id=current.project_id,
            baseline_status=baseline.status,
            current_status=current.status,
            total_cases_delta=current.total_cases - baseline.total_cases,
            passed_cases_delta=current.passed_cases - baseline.passed_cases,
            failed_cases_delta=current.failed_cases - baseline.failed_cases,
            error_cases_delta=current.error_cases - baseline.error_cases,
            assertion_failures_delta=(
                current.assertion_failures - baseline.assertion_failures
            ),
            retry_attempts_delta=(
                current.retry_attempt_count - baseline.retry_attempt_count
            ),
            newly_non_passing_case_ids=sorted(current_failures - baseline_failures),
            recovered_case_ids=sorted(baseline_failures - current_failures),
            still_non_passing_case_ids=sorted(baseline_failures & current_failures),
            by_api=by_api,
        )
