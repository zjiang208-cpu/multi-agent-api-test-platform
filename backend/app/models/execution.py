from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import Field

from app.models.projects import StrictModel

ExecutionStatus = Literal["passed", "failed", "error", "skipped"]


class ExecutionAttempt(StrictModel):
    """单次受限 HTTP 请求尝试，不保存敏感载荷数据。"""

    attempt_number: int = Field(ge=1, le=10)
    trigger: Literal["initial", "retry", "auth_refresh"] = "initial"
    outcome: Literal[
        "response",
        "timeout",
        "policy_error",
        "network_error",
        "protocol_error",
        "transport_error",
        "request_error",
        "invalid_request",
    ]
    retryable: bool = False
    dispatched: bool | None = None
    status_code: int | None = Field(default=None, ge=100, le=599)
    duration_ms: float = Field(ge=0)
    error_message: str | None = Field(default=None, max_length=1000)
    started_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class AssertionResult(StrictModel):
    assertion_id: str
    type: str | None = None
    path: str | None = None
    operator: str | None = None
    evidence_refs: list[str] = Field(default_factory=list)
    passed: bool
    message: str
    expected: Any | None = None
    actual: Any | None = None


class ExecutionResult(StrictModel):
    result_id: str
    case_id: str
    case_title: str | None = None
    requirement_id: str
    api_operation_id: str | None = None
    status: ExecutionStatus
    method: str
    url: str
    status_code: int | None = None
    response_headers: dict[str, str] = Field(default_factory=dict)
    response_body: Any | None = None
    duration_ms: float | None = Field(default=None, ge=0)
    assertion_results: list[AssertionResult] = Field(default_factory=list)
    attempts: list[ExecutionAttempt] = Field(default_factory=list, max_length=10)
    error_category: str | None = None
    error_message: str | None = None
    started_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class RunResult(StrictModel):
    run_id: str
    project_id: str
    requirement_id: str
    queue_run_id: str | None = None
    approval_id: str | None = None
    target_environment: str | None = None
    base_url: str | None = None
    results: list[ExecutionResult] = Field(default_factory=list)
    passed_count: int = Field(ge=0)
    failed_count: int = Field(ge=0)
    error_count: int = Field(ge=0)
    started_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    completed_at: datetime | None = None
