from __future__ import annotations

from pathlib import Path

from app.projects.store import ProjectStore
from app.requirements.document_store import RequirementDocumentStore
from app.requirements.operation_store import OperationStore
from app.workflow.queue_store import QueueStore


def recover_persisted_state(
    data_dir: Path,
    project_store: ProjectStore,
    runtime_session_id: str,
) -> list[str]:
    """Adopt old local artifacts and mark interrupted queues as retryable."""

    recovered_queue_ids: list[str] = []
    for project in project_store.list():
        project_id = project.project_id
        document_store = RequirementDocumentStore(data_dir, project_id)
        for document in document_store.list():
            if document.runtime_session_id != runtime_session_id:
                document_store.save(document.model_copy(update={"runtime_session_id": runtime_session_id}))

        operation_store = OperationStore(data_dir, project_id)
        operations = operation_store.list()
        rebound_operations = [
            operation.model_copy(update={"runtime_session_id": runtime_session_id})
            for operation in operations
            if operation.runtime_session_id != runtime_session_id
        ]
        if rebound_operations:
            operation_store.save_many(rebound_operations)

        queue_store = QueueStore(data_dir, project_id)
        queue_store.rebind_runtime_session(runtime_session_id)
        recovered_queue_ids.extend(
            queue.run_id
            for queue in queue_store.recover_interrupted(runtime_session_id)
        )
    return recovered_queue_ids
