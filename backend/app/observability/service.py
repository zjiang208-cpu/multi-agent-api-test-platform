from __future__ import annotations

from pathlib import Path

from app.observability.models import (
    AgentObservation,
    ObservabilityAggregate,
    WorkflowObservation,
)
from app.requirements.yaml_store import YamlArtifactStore


def aggregate_observations(
    observations: list[WorkflowObservation],
) -> ObservabilityAggregate:
    totals: dict[str, dict[str, int]] = {}
    for observation in observations:
        for agent_name, metric in observation.agents.items():
            summary = totals.setdefault(
                agent_name,
                {
                    "calls": 0,
                    "successes": 0,
                    "failures": 0,
                    "repairs": 0,
                    "total_duration_ms": 0,
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "reasoning_tokens": 0,
                },
            )
            for field_name in summary:
                summary[field_name] += getattr(metric, field_name)
    by_agent = {
        agent_name: AgentObservation(
            **summary,
            average_duration_ms=(
                round(summary["total_duration_ms"] / summary["calls"])
                if summary["calls"]
                else 0
            ),
        )
        for agent_name, summary in sorted(totals.items())
    }
    return ObservabilityAggregate(
        workflow_count=len(
            {observation.context.workflow_id for observation in observations}
        ),
        by_agent=by_agent,
    )


class ObservabilityStore:
    """Best-effort, metadata-only observation artifacts."""

    def __init__(
        self,
        data_dir: Path,
        project_id: str,
        *,
        enabled: bool = True,
    ) -> None:
        root = Path(data_dir).expanduser().resolve() / "projects" / project_id / "artifacts"
        self.artifacts = YamlArtifactStore(root)
        self.enabled = enabled

    def save_best_effort(self, snapshot: WorkflowObservation) -> bool:
        if not self.enabled:
            return False
        try:
            self._save(snapshot)
        except Exception:
            return False
        return True

    def _save(self, snapshot: WorkflowObservation) -> Path:
        return self.artifacts.save(
            "observability",
            snapshot.observation_id,
            snapshot,
        )

    def list(self) -> list[WorkflowObservation]:
        if not self.enabled:
            return []
        directory = self.artifacts.root_dir / "observability"
        if not directory.is_dir():
            return []
        observations: list[WorkflowObservation] = []
        for path in sorted(directory.glob("*.yaml")):
            try:
                observations.append(
                    self.artifacts.load(
                        "observability",
                        path.stem,
                        WorkflowObservation,
                    )
                )
            except Exception:
                continue
        return observations

    def aggregate(self) -> ObservabilityAggregate:
        return aggregate_observations(self.list())
