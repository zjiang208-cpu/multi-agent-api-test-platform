from __future__ import annotations

from pathlib import Path

from app.models.execution import RunResult
from app.models.reports import ReportSnapshot
from app.reports.service import ReportService
from app.reports.store import ReportStore
from app.runs.store import RunStore
from app.workflow.models import FinalCaseSet


class ExecutionReportFinalizer:
    """Persist one completed Run and its derived quality-aware Report."""

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = Path(data_dir)

    def finalize(
        self,
        project_id: str,
        run: RunResult,
        *,
        final_case_sets: list[FinalCaseSet],
    ) -> ReportSnapshot:
        RunStore(self.data_dir, project_id).save(run)
        report = ReportService.build(run, final_case_sets=final_case_sets)
        ReportStore(self.data_dir, project_id).save(report)
        return report
