from __future__ import annotations

import ast
from datetime import datetime, timezone
from pathlib import Path

import pytest

from app.core.errors import WorkflowRunError
from app.models.contracts import OperationContract
from app.models.evidence import EvidenceBundle
from app.models.queue import ApiProcessingItem, ApiProcessingQueue
from app.models.requirements import RequirementDocument
from app.models.testpoints import TestPointCollection
from app.workflow.models import FinalCaseSet, RequirementApproval, WorkflowRunSnapshot
from app.workflow.queue_retry_policy import (
    CachedDesignRetryPlan,
    plan_cached_design_retry,
    transition_cached_design_retry,
)


def _queue(
    *,
    queue_status: str = "FAILED",
    item_status: str = "FAILED",
    current_index: int = 0,
    stage: str = "REVIEWER",
    workflow_id: str | None = "workflow-retry",
) -> ApiProcessingQueue:
    return ApiProcessingQueue(
        run_id="queue-retry",
        project_id="project-retry",
        source_document_id="document-retry",
        selected_api_ids=["get-item"],
        current_index=current_index,
        status=queue_status,
        items=[
            ApiProcessingItem(
                api_operation_id="get-item",
                order=1,
                status=item_status,
                current_stage=stage,
                workflow_id=workflow_id,
                requirement_id="REQ-ITEM",
                requirement_version=1,
                final_case_set_id="final-old",
                error_message="old downstream failure",
            )
        ],
    )


def _snapshot() -> WorkflowRunSnapshot:
    operation = OperationContract(
        operation_id="get-item",
        method="GET",
        path="/items/{id}",
        responses=[{"status_code": 200}],
    )
    requirement = RequirementDocument(
        requirement_id="REQ-ITEM",
        source_document_id="document-retry",
        api=operation,
    )
    return WorkflowRunSnapshot(
        workflow_id="workflow-retry",
        project_id="project-retry",
        operation_id="get-item",
        source_document_id="document-retry",
        status="NEEDS_CLARIFICATION",
        requirement=requirement,
        evidence=EvidenceBundle(operation_id="get-item"),
        test_points=TestPointCollection(
            requirement_id="REQ-ITEM",
            requirement_version=1,
        ),
        requirement_approval=RequirementApproval(
            workflow_id="workflow-retry",
            project_id="project-retry",
            requirement_id="REQ-ITEM",
            requirement_version=1,
            requirement_fingerprint="fingerprint",
            test_point_count=0,
            approved_at=datetime.now(timezone.utc),
        ),
        final_cases=FinalCaseSet(
            final_case_set_id="final-old",
            requirement_id="REQ-ITEM",
            requirement_fingerprint="fingerprint",
            status="NEEDS_CLARIFICATION",
            remaining_gaps=["missing boundary case"],
        ),
        errors=["old downstream failure"],
        events=[{"node": "reviewer", "status": "FAILED", "message": "old"}],
        metadata={"preserved": "yes"},
    )


def test_retry_plan_selects_failed_current_item_without_mutation():
    queue = _queue()

    plan = plan_cached_design_retry(queue)

    assert plan == CachedDesignRetryPlan(
        retry_index=0,
        workflow_id="workflow-retry",
    )
    assert queue.status == "FAILED"
    assert queue.items[0].status == "FAILED"


def test_retry_plan_restores_single_terminal_skipped_item():
    queue = _queue(
        queue_status="SKIPPED",
        item_status="SKIPPED",
        current_index=1,
        stage="DESIGNER",
    )

    plan = plan_cached_design_retry(queue)

    assert plan.retry_index == 0
    assert plan.workflow_id == "workflow-retry"


@pytest.mark.parametrize(
    ("queue", "message"),
    [
        (_queue(queue_status="RUNNING"), "requires a failed, interrupted or single-item skipped queue"),
        (_queue(item_status="INTERRUPTED"), "not eligible for a downstream retry"),
        (_queue(stage="NLU"), "only available after NLU"),
        (_queue(workflow_id=None), "only available after NLU"),
    ],
)
def test_retry_plan_rejects_ineligible_queue_states(queue, message):
    with pytest.raises(WorkflowRunError, match=message):
        plan_cached_design_retry(queue)


def test_retry_transition_reuses_nlu_artifacts_and_clears_downstream_state():
    queue = _queue()
    snapshot = _snapshot()
    plan = plan_cached_design_retry(queue)

    retry_queue, retry_snapshot = transition_cached_design_retry(
        queue,
        snapshot,
        plan,
    )

    assert queue.status == "FAILED"
    assert snapshot.status == "NEEDS_CLARIFICATION"
    assert snapshot.final_cases is not None
    assert retry_queue.status == "RUNNING"
    assert retry_queue.current_index == 0
    assert retry_queue.items[0].status == "DESIGNING"
    assert retry_queue.items[0].current_stage == "DESIGNER"
    assert retry_queue.items[0].final_case_set_id is None
    assert retry_queue.items[0].error_message is None
    assert retry_snapshot.status == "DESIGNING"
    assert retry_snapshot.requirement is snapshot.requirement
    assert retry_snapshot.evidence is snapshot.evidence
    assert retry_snapshot.test_points is snapshot.test_points
    assert retry_snapshot.requirement_approval is snapshot.requirement_approval
    assert retry_snapshot.final_cases is None
    assert retry_snapshot.errors == []
    assert retry_snapshot.events[-1]["node"] == "cached_nlu_retry"
    assert retry_snapshot.metadata["preserved"] == "yes"
    assert retry_snapshot.metadata["nlu_cache_reused"] == "true"
    assert retry_snapshot.metadata["nlu_cache_workflow_id"] == "workflow-retry"


def test_retry_transition_rejects_incomplete_cached_nlu_artifacts():
    queue = _queue()
    snapshot = _snapshot().model_copy(update={"evidence": None})

    with pytest.raises(WorkflowRunError, match="cached NLU artifacts are incomplete"):
        transition_cached_design_retry(
            queue,
            snapshot,
            plan_cached_design_retry(queue),
        )


def test_retry_policy_module_has_no_store_service_or_network_dependencies():
    module_path = Path(__file__).parents[1] / "app" / "workflow" / "queue_retry_policy.py"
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

    forbidden = ("store", "service", "http", "requests", "app.providers")
    assert not [name for name in imports if any(part in name for part in forbidden)]
