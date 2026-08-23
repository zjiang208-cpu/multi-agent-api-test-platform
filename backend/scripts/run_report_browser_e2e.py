from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timezone
from pathlib import Path


BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))


PROJECT_ID = "project-browser-e2e"
OPERATION_ID = "get-order"
CASE_ID = "CASE-E2E-001"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="准备固定报告样本并启动本地后端，不调用 LLM。"
    )
    parser.add_argument("--data-dir", required=True, type=Path, help="独立测试数据目录")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", default=18081, type=int)
    return parser.parse_args()


def seed_report_history(data_dir: Path, port: int) -> None:
    from app.models.contracts import OperationContract, ResponseContract
    from app.models.execution import (
        AssertionResult,
        ExecutionAttempt,
        ExecutionResult,
        RunResult,
    )
    from app.models.projects import ProjectSettings, TargetSettings, TestProject
    from app.models.reports import ReportSnapshot
    from app.projects.store import ProjectStore
    from app.reports.store import ReportStore
    from app.requirements.operation_store import OperationStore
    from app.runs.store import RunStore

    baseline_time = datetime(2026, 8, 22, 9, 0, tzinfo=timezone.utc)
    current_time = datetime(2026, 8, 23, 9, 0, tzinfo=timezone.utc)
    project = TestProject(
        project_id=PROJECT_ID,
        name="浏览器验收样本项目",
        description="报告中心真实接口验收使用的固定离线样本",
        settings=ProjectSettings(
            sut_target=TargetSettings(base_url=f"http://127.0.0.1:{port}")
        ),
        created_at=baseline_time,
        updated_at=current_time,
    )
    ProjectStore(data_dir).save(project)
    OperationStore(data_dir, PROJECT_ID).save_many(
        [
            OperationContract(
                operation_id=OPERATION_ID,
                method="GET",
                path="/orders/{id}",
                summary="查询订单",
                responses=[ResponseContract(status_code=200, description="查询成功")],
                confidence="confirmed",
            )
        ]
    )

    baseline_result = ExecutionResult(
        result_id="result-browser-baseline",
        case_id=CASE_ID,
        case_title="超时订单可在重试后恢复",
        requirement_id="REQ-E2E-001",
        api_operation_id=OPERATION_ID,
        status="error",
        method="GET",
        url=f"http://127.0.0.1:{port}/orders/1001",
        duration_ms=1500.0,
        attempts=[
            ExecutionAttempt(
                attempt_number=1,
                outcome="timeout",
                retryable=True,
                dispatched=True,
                duration_ms=1500.0,
                error_message="模拟上游超时",
                started_at=baseline_time,
            )
        ],
        error_category="timeout",
        error_message="模拟上游超时",
        started_at=baseline_time,
    )
    current_result = ExecutionResult(
        result_id="result-browser-current",
        case_id=CASE_ID,
        case_title="超时订单可在重试后恢复",
        requirement_id="REQ-E2E-001",
        api_operation_id=OPERATION_ID,
        status="passed",
        method="GET",
        url=f"http://127.0.0.1:{port}/orders/1001",
        status_code=200,
        response_headers={"content-type": "application/json"},
        response_body={"id": 1001, "status": "paid"},
        duration_ms=1532.0,
        assertion_results=[
            AssertionResult(
                assertion_id="ASSERT-E2E-001",
                type="status_code",
                operator="equals",
                passed=True,
                message="HTTP 状态码符合预期",
                expected=200,
                actual=200,
            )
        ],
        attempts=[
            ExecutionAttempt(
                attempt_number=1,
                outcome="timeout",
                retryable=True,
                dispatched=True,
                duration_ms=1500.0,
                error_message="首次请求超时，进入自动重试",
                started_at=current_time,
            ),
            ExecutionAttempt(
                attempt_number=2,
                trigger="retry",
                outcome="response",
                retryable=False,
                dispatched=True,
                status_code=200,
                duration_ms=32.0,
                started_at=current_time,
            ),
        ],
        started_at=current_time,
    )

    baseline_run = RunResult(
        run_id="run-browser-baseline",
        project_id=PROJECT_ID,
        requirement_id="REQ-E2E-001",
        target_environment="browser-e2e",
        base_url=f"http://127.0.0.1:{port}",
        results=[baseline_result],
        passed_count=0,
        failed_count=0,
        error_count=1,
        started_at=baseline_time,
        completed_at=baseline_time,
    )
    current_run = RunResult(
        run_id="run-browser-current",
        project_id=PROJECT_ID,
        requirement_id="REQ-E2E-001",
        target_environment="browser-e2e",
        base_url=f"http://127.0.0.1:{port}",
        results=[current_result],
        passed_count=1,
        failed_count=0,
        error_count=0,
        started_at=current_time,
        completed_at=current_time,
    )
    run_store = RunStore(data_dir, PROJECT_ID)
    run_store.save(baseline_run)
    run_store.save(current_run)

    baseline_report = ReportSnapshot(
        report_id="report-browser-baseline",
        run_id=baseline_run.run_id,
        project_id=PROJECT_ID,
        requirement_id="REQ-E2E-001",
        status="error",
        total_cases=1,
        passed_cases=0,
        failed_cases=0,
        error_cases=1,
        assertion_total=0,
        assertion_failures=0,
        attempt_total=1,
        error_categories={"timeout": 1},
        failure_case_ids=[CASE_ID],
        by_api={OPERATION_ID: {"total": 1, "passed": 0, "failed": 0, "error": 1}},
        generated_at=baseline_time,
    )
    current_report = ReportSnapshot(
        report_id="report-browser-current",
        run_id=current_run.run_id,
        project_id=PROJECT_ID,
        requirement_id="REQ-E2E-001",
        status="passed",
        total_cases=1,
        passed_cases=1,
        failed_cases=0,
        error_cases=0,
        assertion_total=1,
        assertion_failures=0,
        attempt_total=2,
        retried_case_count=1,
        retry_attempt_count=1,
        failure_case_ids=[],
        by_api={OPERATION_ID: {"total": 1, "passed": 1, "failed": 0, "error": 0}},
        generated_at=current_time,
    )
    report_store = ReportStore(data_dir, PROJECT_ID)
    report_store.save(baseline_report)
    report_store.save(current_report)


def main() -> int:
    args = parse_args()
    data_dir = args.data_dir.expanduser().resolve()
    os.environ["AI_TEST_DATA_DIR"] = str(data_dir)
    os.environ["AI_TEST_LLM_ENABLED"] = "false"
    os.environ.pop("DEEPSEEK_API_KEY", None)
    os.environ.pop("OPENAI_API_KEY", None)
    seed_report_history(data_dir, args.port)

    import uvicorn

    uvicorn.run("app.main:app", host=args.host, port=args.port, log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
