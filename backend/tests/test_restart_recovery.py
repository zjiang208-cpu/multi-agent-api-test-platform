from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.config import AppSettings
from app.main import create_app
from app.models.projects import (
    ProjectSettings,
    TestProject as ProjectModel,
    TestProjectCreate as ProjectCreateRequest,
)
from app.models.queue import ApiProcessingItem, ApiProcessingQueue
from app.projects.store import ProjectStore
from app.workflow.queue_store import QueueStore


def _project(project_name: str = "restart-recovery") -> ProjectModel:
    return ProjectModel.new(
        ProjectCreateRequest(
            name=project_name,
            settings=ProjectSettings(sut_target={"base_url": "http://127.0.0.1"}),
        )
    )


def test_running_queue_is_marked_interrupted_and_retryable_after_restart(tmp_path):
    project = _project()
    ProjectStore(tmp_path).save(project)
    QueueStore(tmp_path, project.project_id).save(
        ApiProcessingQueue(
            run_id="queue-restart",
            runtime_session_id="runtime-before-restart",
            project_id=project.project_id,
            source_document_id="document-1",
            selected_api_ids=["get-item"],
            status="RUNNING",
            items=[
                ApiProcessingItem(
                    api_operation_id="get-item",
                    order=1,
                    status="NLU_RUNNING",
                    current_stage="NLU",
                )
            ],
        )
    )

    with TestClient(create_app(settings=AppSettings(data_dir=tmp_path))) as client:
        response = client.get(
            f"/api/projects/{project.project_id}/processing-queues/queue-restart"
        )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "INTERRUPTED"
    assert body["items"][0]["status"] == "INTERRUPTED"
    assert "retry" in body["items"][0]["error_message"]

    persisted = QueueStore(tmp_path, project.project_id).get("queue-restart")
    assert persisted.status == "INTERRUPTED"
    assert persisted.runtime_session_id != "runtime-before-restart"


def test_runtime_session_id_is_stable_for_the_same_data_dir(tmp_path):
    settings = AppSettings(data_dir=tmp_path)

    first = create_app(settings=settings)
    second = create_app(settings=settings)

    assert first.state.runtime_session_id == second.state.runtime_session_id
