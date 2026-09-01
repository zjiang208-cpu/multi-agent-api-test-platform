from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import Field

from app.models.projects import StrictModel
from app.workflow.models import CoverageSummary, QualityState


class ReportSnapshot(StrictModel):
    report_id: str
    run_id: str
    project_id: str
    requirement_id: str
    queue_run_id: str | None = None
    status: Literal["passed", "failed", "error", "mixed"]
    total_cases: int = Field(ge=0)
    passed_cases: int = Field(ge=0)
    failed_cases: int = Field(ge=0)
    error_cases: int = Field(ge=0)
    assertion_total: int = Field(ge=0)
    assertion_failures: int = Field(ge=0)
    attempt_total: int = Field(default=0, ge=0)
    retried_case_count: int = Field(default=0, ge=0)
    retry_attempt_count: int = Field(default=0, ge=0)
    error_categories: dict[str, int] = Field(default_factory=dict)
    traceability: dict[str, int] = Field(default_factory=dict)
    failure_case_ids: list[str] = Field(default_factory=list)
    by_api: dict[str, dict[str, int]] = Field(default_factory=dict)
    quality_state: QualityState | None = None
    coverage_summary: CoverageSummary | None = None
    remaining_gaps: list[str] = Field(default_factory=list, max_length=1000)
    unresolved_questions: list[str] = Field(default_factory=list, max_length=1000)
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
class ReportCountDelta(StrictModel):
    total: int = 0
    passed: int = 0
    failed: int = 0
    error: int = 0


class ReportComparison(StrictModel):
    baseline_report_id: str
    current_report_id: str
    project_id: str
    baseline_status: Literal["passed", "failed", "error", "mixed"]
    current_status: Literal["passed", "failed", "error", "mixed"]
    total_cases_delta: int = 0
    passed_cases_delta: int = 0
    failed_cases_delta: int = 0
    error_cases_delta: int = 0
    assertion_failures_delta: int = 0
    retry_attempts_delta: int = 0
    newly_non_passing_case_ids: list[str] = Field(default_factory=list)
    recovered_case_ids: list[str] = Field(default_factory=list)
    still_non_passing_case_ids: list[str] = Field(default_factory=list)
    by_api: dict[str, ReportCountDelta] = Field(default_factory=dict)
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
