from __future__ import annotations

from pathlib import Path
from threading import RLock

from app.models.execution import RunResult
from app.requirements.yaml_store import ArtifactError, YamlArtifactStore


_RUNS_LOCK = RLock()


class RunStore:
    """将通过校验的执行结果持久化为本地产物。"""

    def __init__(self, data_dir: Path, project_id: str) -> None:
        self.data_dir = Path(data_dir).expanduser().resolve()
        self.root_dir = self.data_dir / "projects" / project_id
        self.artifacts = YamlArtifactStore(self.root_dir)

    def save(self, run: RunResult) -> Path:
        with _RUNS_LOCK:
            return self.artifacts.save("runs", run.run_id, run)

    def get(self, run_id: str) -> RunResult | None:
        with _RUNS_LOCK:
            try:
                return self.artifacts.load("runs", run_id, RunResult)
            except ArtifactError:
                return None
