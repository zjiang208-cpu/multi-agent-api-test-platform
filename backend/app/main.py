from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.router import api_router
from app.core.config import AppSettings
from app.core.errors import register_exception_handlers
from app.core.recovery import recover_persisted_state
from app.core.runtime import get_or_create_runtime_session_id
from app.executor.auth import AutomaticAuthProvider
from app.projects.store import ProjectStore


def create_app(
    settings: AppSettings | None = None,
    project_store: ProjectStore | None = None,
) -> FastAPI:
    app_settings = settings or AppSettings()
    store = project_store or ProjectStore(app_settings.data_dir)

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        application.state.recovered_queue_ids = recover_persisted_state(
            app_settings.resolved_data_dir(), store, application.state.runtime_session_id
        )
        application.state.auth_provider.start(store)
        try:
            yield
        finally:
            await application.state.auth_provider.stop()
            application.state.workflow_executor.shutdown(
                wait=False,
                cancel_futures=False,
            )

    app = FastAPI(
        title=app_settings.app_name,
        version="0.1.0",
        description="基于 Multi-Agent 的接口自动化测试平台",
        lifespan=lifespan,
    )
    app.state.settings = app_settings
    app.state.project_store = store
    app.state.auth_provider = AutomaticAuthProvider(
        allow_remote_targets=app_settings.allow_remote_targets
    )
    app.state.runtime_session_id = get_or_create_runtime_session_id(app_settings.data_dir)
    app.state.workflow_executor = ThreadPoolExecutor(
        max_workers=1,
        thread_name_prefix="workflow-queue",
    )
    app.include_router(api_router, prefix=app_settings.api_prefix)
    register_exception_handlers(app)

    @app.get("/health", tags=["health"])
    async def health() -> dict[str, str]:
        return {"status": "ok", "service": "api-test-platform"}

    return app


app = create_app()
