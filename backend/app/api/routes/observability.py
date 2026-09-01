from __future__ import annotations

from fastapi import APIRouter, Request

from app.observability.models import ObservabilityAggregate
from app.observability.service import ObservabilityStore
from app.projects.service import ProjectService


router = APIRouter(
    prefix="/projects/{project_id}/observability",
    tags=["observability"],
)


@router.get("", response_model=ObservabilityAggregate)
async def get_project_observability(
    request: Request,
    project_id: str,
) -> ObservabilityAggregate:
    settings = request.app.state.settings
    ProjectService(request.app.state.project_store, settings.max_projects).get(project_id)
    return ObservabilityStore(
        settings.resolved_data_dir(),
        project_id,
        enabled=settings.observability_enabled,
    ).aggregate()
