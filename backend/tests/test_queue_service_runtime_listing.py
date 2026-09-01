from __future__ import annotations

from app.models.queue import ApiProcessingItem, ApiProcessingQueue
from app.workflow.queue_service import SequentialQueueService
from app.workflow.queue_store import QueueStore


def test_queue_service_without_runtime_filter_lists_all_queues(tmp_path):
    project_id = "project-all-runtimes"

    class ProjectServiceStub:
        @staticmethod
        def get(requested_project_id: str):
            assert requested_project_id == project_id
            return object()

    first = ApiProcessingQueue(
        run_id="queue-first",
        runtime_session_id="runtime-first",
        project_id=project_id,
        source_document_id="reqdoc-runtime",
        selected_api_ids=["get-item"],
        items=[ApiProcessingItem(api_operation_id="get-item", order=1)],
    )
    second = first.model_copy(
        update={
            "run_id": "queue-second",
            "runtime_session_id": "runtime-second",
            "updated_at": first.updated_at.replace(year=first.updated_at.year + 1),
        }
    )
    store = QueueStore(tmp_path, project_id)
    store.save(first)
    store.save(second)
    service = SequentialQueueService(ProjectServiceStub(), tmp_path, None)

    assert [queue.run_id for queue in service.list(project_id)] == [
        "queue-second",
        "queue-first",
    ]
