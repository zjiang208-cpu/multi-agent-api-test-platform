from __future__ import annotations

import ast
from pathlib import Path

from app.models.queue import ApiProcessingItem, ApiProcessingQueue
from app.workflow.queue_transitions import skip_failed_current


def _queue(*, completed_first: bool = False, has_next: bool = False) -> ApiProcessingQueue:
    items = []
    if completed_first:
        items.append(
            ApiProcessingItem(
                api_operation_id="completed",
                order=1,
                status="COMPLETED",
                current_stage="COMPLETED",
                final_case_set_id="final-completed",
            )
        )
    items.append(
        ApiProcessingItem(
            api_operation_id="failed",
            order=len(items) + 1,
            status="FAILED",
            current_stage="REVIEWER",
            workflow_id="workflow-failed",
            error_message="original failure",
        )
    )
    if has_next:
        items.append(ApiProcessingItem(api_operation_id="next", order=len(items) + 1))
    return ApiProcessingQueue(
        run_id="queue-transition",
        project_id="project-transition",
        source_document_id="document-transition",
        selected_api_ids=[item.api_operation_id for item in items],
        current_index=1 if completed_first else 0,
        status="FAILED",
        items=items,
    )


def test_skip_transition_is_pure_and_preserves_audit_references():
    original = _queue()
    transitioned = skip_failed_current(original, "accepted for manual review")

    assert original.status == "FAILED"
    assert original.items[0].status == "FAILED"
    assert transitioned.status == "SKIPPED"
    assert transitioned.current_index == 1
    assert transitioned.items[0].status == "SKIPPED"
    assert transitioned.items[0].workflow_id == "workflow-failed"
    assert transitioned.items[0].error_message == "accepted for manual review"


def test_skip_transition_advances_or_finishes_with_explicit_terminal_state():
    advanced = skip_failed_current(_queue(has_next=True), None)
    terminal = skip_failed_current(_queue(completed_first=True), None)

    assert advanced.status == "RUNNING"
    assert advanced.current_index == 1
    assert advanced.items[1].status == "NLU_RUNNING"
    assert advanced.items[1].current_stage == "NLU"
    assert terminal.status == "READY_WITH_SKIPS"
    assert terminal.current_index == 2


def test_transition_module_has_no_store_service_or_network_dependencies():
    module_path = Path(__file__).parents[1] / "app" / "workflow" / "queue_transitions.py"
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
