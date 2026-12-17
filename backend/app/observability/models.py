from __future__ import annotations

from datetime import datetime, timezone

from pydantic import Field

from app.models.projects import StrictModel


class CorrelationContext(StrictModel):
    correlation_id: str = Field(min_length=1, max_length=200)
    project_id: str = Field(min_length=1, max_length=200)
    workflow_id: str = Field(min_length=1, max_length=200)
    queue_run_id: str | None = Field(default=None, max_length=200)


class TimelineStage(StrictModel):
    node: str = Field(min_length=1, max_length=120)
    status: str = Field(min_length=1, max_length=120)


class AgentObservation(StrictModel):
    calls: int = Field(default=0, ge=0)
    successes: int = Field(default=0, ge=0)
    failures: int = Field(default=0, ge=0)
    repairs: int = Field(default=0, ge=0)
    total_duration_ms: int = Field(default=0, ge=0)
    average_duration_ms: int = Field(default=0, ge=0)
    prompt_tokens: int = Field(default=0, ge=0)
    completion_tokens: int = Field(default=0, ge=0)
    reasoning_tokens: int = Field(default=0, ge=0)


class ModelCallIdentity(StrictModel):
    stage: str
    attempt: int
    mode: str
    status: str
    requested_model: str | None = None
    response_model: str | None = None
    model_version: str | None = None
    system_fingerprint: str | None = None


class WorkflowObservation(StrictModel):
    observation_id: str = Field(min_length=1, max_length=240)
    context: CorrelationContext
    prompt_version: str = Field(min_length=1, max_length=200)
    model_calls: list[ModelCallIdentity] = Field(default_factory=list)
    agents: dict[str, AgentObservation] = Field(default_factory=dict, max_length=50)
    timeline: list[TimelineStage] = Field(default_factory=list, max_length=100)
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ObservabilityAggregate(StrictModel):
    workflow_count: int = Field(default=0, ge=0)
    by_agent: dict[str, AgentObservation] = Field(default_factory=dict, max_length=50)
