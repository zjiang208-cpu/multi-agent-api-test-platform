from __future__ import annotations

from datetime import datetime, timezone

from app.models.queue import ApiProcessingItem, ApiProcessingQueue


def _replace_item(
    queue: ApiProcessingQueue,
    index: int,
    item: ApiProcessingItem,
) -> ApiProcessingQueue:
    items = list(queue.items)
    items[index] = item
    return queue.model_copy(
        update={"items": items, "updated_at": datetime.now(timezone.utc)}
    )


def skip_failed_current(
    queue: ApiProcessingQueue,
    reason: str | None,
) -> ApiProcessingQueue:
    """Return the deterministic queue state after skipping its failed cursor item.

    The caller owns validation, locking and persistence. This function only
    transforms an immutable Pydantic snapshot and preserves audit references.
    """

    item = queue.items[queue.current_index]
    message = (
        (reason or "").strip()
        or (item.error_message or "").strip()
        or "Skipped after clarification was required"
    )
    skipped = item.model_copy(
        update={"status": "SKIPPED", "error_message": message[:2000]}
    )
    transitioned = _replace_item(queue, queue.current_index, skipped)
    next_index = transitioned.current_index + 1
    if next_index >= len(transitioned.items):
        has_completed = any(
            candidate.status == "COMPLETED" for candidate in transitioned.items
        )
        return transitioned.model_copy(
            update={
                "current_index": next_index,
                "status": "READY_WITH_SKIPS" if has_completed else "SKIPPED",
                "updated_at": datetime.now(timezone.utc),
            }
        )

    next_item = transitioned.items[next_index].model_copy(
        update={
            "status": "NLU_RUNNING",
            "current_stage": "NLU",
            "workflow_id": None,
            "requirement_id": None,
            "requirement_version": None,
            "final_case_set_id": None,
            "error_message": None,
        }
    )
    return _replace_item(transitioned, next_index, next_item).model_copy(
        update={"current_index": next_index, "status": "RUNNING"}
    )
