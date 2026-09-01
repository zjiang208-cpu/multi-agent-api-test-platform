from __future__ import annotations

import json

from app.observability.models import CorrelationContext
from app.observability.service import ObservabilityStore, aggregate_observations
from app.workflow.agents import LlmCallMetric, LlmTelemetry


def _snapshot(workflow_id: str, *, status: str = "success"):
    telemetry = LlmTelemetry()
    telemetry.record(
        LlmCallMetric(
            stage="designer",
            attempt=1,
            duration_ms=40,
            input_chars=120,
            output_chars=80,
            status=status,
            prompt_tokens=30,
            completion_tokens=20,
        )
    )
    telemetry.record(
        LlmCallMetric(
            stage="designer",
            attempt=2,
            duration_ms=10,
            input_chars=20,
            output_chars=10,
            status="success",
            mode="repair",
            prompt_tokens=5,
            completion_tokens=3,
        )
    )
    return telemetry.snapshot(
        CorrelationContext(
            correlation_id="trace-project-queue",
            project_id="project-observe",
            queue_run_id="queue-observe",
            workflow_id=workflow_id,
        ),
        prompt_version="workflow.v1",
        timeline=[{"node": "designer_agent", "status": "DESIGNING", "message": "done"}],
    )


def test_structured_observation_links_trace_and_aggregates_agent_metrics():
    snapshot = _snapshot("workflow-a", status="error")
    agent = snapshot.agents["designer"]

    assert snapshot.context.correlation_id == "trace-project-queue"
    assert snapshot.context.queue_run_id == "queue-observe"
    assert agent.calls == 2
    assert agent.successes == 1
    assert agent.failures == 1
    assert agent.repairs == 1
    assert agent.total_duration_ms == 50
    assert agent.average_duration_ms == 25
    assert agent.prompt_tokens == 35
    assert agent.completion_tokens == 23


def test_cross_workflow_aggregate_reports_success_latency_calls_and_tokens():
    aggregate = aggregate_observations([_snapshot("workflow-a"), _snapshot("workflow-b")])

    assert aggregate.workflow_count == 2
    assert aggregate.by_agent["designer"].calls == 4
    assert aggregate.by_agent["designer"].successes == 4
    assert aggregate.by_agent["designer"].total_duration_ms == 100
    assert aggregate.by_agent["designer"].prompt_tokens == 70


def test_observation_schema_cannot_persist_prompts_outputs_or_secrets():
    telemetry = LlmTelemetry()
    telemetry.record(
        LlmCallMetric(
            stage="nlu",
            attempt=1,
            duration_ms=1,
            input_chars=10,
            output_chars=10,
            status="error",
            error_category="schema_validation",
            validation_issues=("Authorization: Bearer secret-token",),
        )
    )
    snapshot = telemetry.snapshot(
        CorrelationContext(
            correlation_id="trace-safe",
            project_id="project-safe",
            workflow_id="workflow-safe",
        ),
        prompt_version="workflow.v1",
        timeline=[],
    )
    serialized = json.dumps(snapshot.model_dump(mode="json"), ensure_ascii=False)

    assert "secret-token" not in serialized
    assert "Authorization" not in serialized
    assert "raw_prompt" not in {key.lower() for key in snapshot.model_dump()}
    assert snapshot.prompt_version == "workflow.v1"


def test_disabled_or_failed_observability_write_never_blocks_workflow(tmp_path, monkeypatch):
    snapshot = _snapshot("workflow-safe-write")
    disabled = ObservabilityStore(tmp_path, "project-observe", enabled=False)

    assert disabled.save_best_effort(snapshot) is False
    assert disabled.list() == []

    enabled = ObservabilityStore(tmp_path, "project-observe", enabled=True)
    monkeypatch.setattr(enabled, "_save", lambda _snapshot: (_ for _ in ()).throw(OSError("disk full")))
    assert enabled.save_best_effort(snapshot) is False
