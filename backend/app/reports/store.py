from __future__ import annotations

from pathlib import Path
from threading import RLock

from app.models.reports import ReportSnapshot
from app.requirements.yaml_store import ArtifactError, YamlArtifactStore


_REPORTS_LOCK = RLock()


class ReportStore:
    """将通过校验的报告快照持久化为本地产物。"""

    def __init__(self, data_dir: Path, project_id: str) -> None:
        self.data_dir = Path(data_dir).expanduser().resolve()
        self.root_dir = self.data_dir / "projects" / project_id
        self.artifacts = YamlArtifactStore(self.root_dir)

    def save(self, report: ReportSnapshot) -> Path:
        with _REPORTS_LOCK:
            return self.artifacts.save("reports", report.report_id, report)

    def get(self, report_id: str) -> ReportSnapshot | None:
        with _REPORTS_LOCK:
            try:
                return self.artifacts.load("reports", report_id, ReportSnapshot)
            except ArtifactError:
                return None

    def list(self) -> list[ReportSnapshot]:
        with _REPORTS_LOCK:
            root = self.root_dir / "reports"
            if not root.is_dir():
                return []
            reports: list[ReportSnapshot] = []
            for path in sorted(root.glob("*.yaml")):
                try:
                    reports.append(self.artifacts.load("reports", path.stem, ReportSnapshot))
                except ArtifactError:
                    continue
            return sorted(reports, key=lambda report: report.generated_at, reverse=True)
