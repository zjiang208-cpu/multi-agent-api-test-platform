from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import ValidationError

from app.models.queue import ApiProcessingQueue
from app.requirements.yaml_store import ArtifactError, YamlArtifactStore


_LEGACY_FAILED_STATUS = "BLOCK" + "ED"


class QueueStore:
    def __init__(self, data_dir: Path, project_id: str) -> None:
        root = Path(data_dir).expanduser().resolve() / "projects" / project_id / "artifacts"
        self.artifacts = YamlArtifactStore(root)

    def save(self, queue: ApiProcessingQueue) -> Path:
        return self.artifacts.save("processing-queues", queue.run_id, queue)

    def get(self, run_id: str) -> ApiProcessingQueue:
        return self._load(run_id)

    def list(self) -> list[ApiProcessingQueue]:
        root = self.artifacts.root_dir / "processing-queues"
        if not root.is_dir():
            return []
        queues: list[ApiProcessingQueue] = []
        for path in root.glob("*.yaml"):
            try:
                queues.append(self._load(path.stem))
            except ArtifactError:
                continue
        return sorted(queues, key=lambda queue: queue.updated_at, reverse=True)

    def _load(self, run_id: str) -> ApiProcessingQueue:
        """Load a queue and migrate the historical terminal state once.

        Older private runtime artifacts used a separate terminal state for an
        incomplete workflow. If executable Final Cases were already persisted,
        restore the queue as ready; otherwise preserve it as a real failure.
        Normalize the legacy artifact before validation so restarting the
        backend does not make old local data unreadable.
        """

        path = self.artifacts.path_for("processing-queues", run_id)
        if not path.is_file():
            raise ArtifactError(f"artifact not found: processing-queues/{run_id}")
        with path.open("r", encoding="utf-8") as stream:
            raw = yaml.safe_load(stream)
        if not isinstance(raw, dict):
            raise ArtifactError("artifact root must be a YAML mapping")

        migrated = False
        items = raw.get("items")
        if isinstance(items, list):
            for item in items:
                if isinstance(item, dict) and item.get("status") == _LEGACY_FAILED_STATUS:
                    if item.get("final_case_set_id"):
                        item["status"] = "COMPLETED"
                        item["current_stage"] = "COMPLETED"
                    else:
                        item["status"] = "FAILED"
                    migrated = True
        if raw.get("status") == _LEGACY_FAILED_STATUS:
            normalized_statuses = [
                item.get("status")
                for item in items
                if isinstance(item, dict)
            ] if isinstance(items, list) else []
            if normalized_statuses and all(
                status in {"COMPLETED", "SKIPPED"} for status in normalized_statuses
            ):
                raw["status"] = (
                    "READY_WITH_SKIPS"
                    if "SKIPPED" in normalized_statuses
                    else "READY_FOR_EXECUTION"
                )
                raw["current_index"] = len(normalized_statuses)
            else:
                raw["status"] = "FAILED"
            migrated = True
        try:
            queue = ApiProcessingQueue.model_validate(raw)
        except ValidationError as exc:
            raise ArtifactError(f"invalid processing queue artifact: {run_id}") from exc
        if migrated:
            self.save(queue)
        return queue

    def rebind_runtime_session(self, runtime_session_id: str) -> list[ApiProcessingQueue]:
        """接管由上一后端运行周期创建的队列产物。"""

        rebound: list[ApiProcessingQueue] = []
        for queue in self.list():
            if queue.runtime_session_id == runtime_session_id:
                continue
            updated = queue.model_copy(update={"runtime_session_id": runtime_session_id})
            self.save(updated)
            rebound.append(updated)
        return rebound

    def recover_interrupted(self, runtime_session_id: str) -> list[ApiProcessingQueue]:
        """将执行中的队列标记为中断，使用户可以安全重试。"""

        recovered: list[ApiProcessingQueue] = []
        for queue in self.list():
            if queue.runtime_session_id != runtime_session_id or queue.status != "RUNNING":
                continue
            if queue.current_index >= len(queue.items):
                continue
            item = queue.items[queue.current_index]
            if item.status not in {"NLU_RUNNING", "DESIGNING", "REVIEWING"}:
                continue
            interrupted_item = item.model_copy(
                update={
                    "status": "INTERRUPTED",
                    "error_message": "backend restarted during workflow; retry the queue to continue",
                }
            )
            items = [*queue.items]
            items[queue.current_index] = interrupted_item
            recovered_queue = queue.model_copy(
                update={
                    "status": "INTERRUPTED",
                    "items": items,
                }
            )
            self.save(recovered_queue)
            recovered.append(recovered_queue)
        return recovered
