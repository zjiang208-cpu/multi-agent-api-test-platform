from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from app.core.errors import WorkflowRunError
from app.models.queue import ApiProcessingQueue
from app.workflow.models import WorkflowRunSnapshot


@dataclass(frozen=True)
class CachedDesignRetryPlan:
    retry_index: int
    workflow_id: str


def plan_cached_design_retry(queue: ApiProcessingQueue) -> CachedDesignRetryPlan:
    """Select and validate the queue item eligible for cached-NLU retry."""

    retry_index = queue.current_index
    if (
        queue.status == "SKIPPED"
        and len(queue.items) == 1
        and queue.current_index == len(queue.items)
    ):
        retry_index = 0
    if queue.status not in {"FAILED", "INTERRUPTED", "SKIPPED"}:
        raise WorkflowRunError(
            "cached design retry requires a failed, interrupted or single-item "
            f"skipped queue, got {queue.status}"
        )
    item = queue.items[retry_index] if retry_index < len(queue.items) else None
    expected_item_status = (
        queue.status if queue.status in {"INTERRUPTED", "SKIPPED"} else "FAILED"
    )
    if item is None or item.status != expected_item_status:
        raise WorkflowRunError("current API is not eligible for a downstream retry")
    if item.current_stage not in {"DESIGNER", "REVIEWER"} or not item.workflow_id:
        raise WorkflowRunError(
            "cached NLU retry is only available after NLU has produced a workflow snapshot"
        )
    return CachedDesignRetryPlan(
        retry_index=retry_index,
        workflow_id=item.workflow_id,
    )


def transition_cached_design_retry(
    queue: ApiProcessingQueue,
    snapshot: WorkflowRunSnapshot,
    plan: CachedDesignRetryPlan,
) -> tuple[ApiProcessingQueue, WorkflowRunSnapshot]:
    """Build retry snapshots without reading or writing external state."""

    if (
        snapshot.requirement is None
        or snapshot.evidence is None
        or snapshot.test_points is None
        or snapshot.requirement_approval is None
    ):
        raise WorkflowRunError(
            "cached NLU artifacts are incomplete; restart NLU to create a fresh snapshot"
        )

    retry_snapshot = snapshot.model_copy(
        update={
            "status": "DESIGNING",
            "draft_cases": None,
            "reviewer_output": None,
            "final_cases": None,
            "errors": [],
            "events": [
                *snapshot.events,
                {
                    "node": "cached_nlu_retry",
                    "status": "DESIGNING",
                    "message": "reusing persisted NLU artifacts",
                },
            ][-100:],
            "metadata": {
                **snapshot.metadata,
                "nlu_cache_reused": "true",
                "nlu_cache_workflow_id": snapshot.workflow_id,
            },
        }
    )
    retry_item = queue.items[plan.retry_index].model_copy(
        update={
            "status": "DESIGNING",
            "current_stage": "DESIGNER",
            "final_case_set_id": None,
            "error_message": None,
        }
    )
    items = list(queue.items)
    items[plan.retry_index] = retry_item
    retry_queue = queue.model_copy(
        update={
            "items": items,
            "current_index": plan.retry_index,
            "status": "RUNNING",
            "updated_at": datetime.now(timezone.utc),
        }
    )
    return retry_queue, retry_snapshot
