from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class RiskThreshold:
    line_percent: float
    branch_percent: float | None = None


RISK_THRESHOLDS = {
    "app/api/routes/reports.py": RiskThreshold(80.0, 35.0),
    "app/workflow/service.py": RiskThreshold(60.0, 40.0),
    "app/executor/auth.py": RiskThreshold(55.0, 34.0),
    "app/cases/validator.py": RiskThreshold(54.0, 45.0),
    "app/requirements/document_parser.py": RiskThreshold(80.0, 70.0),
    "app/api/routes/runs.py": RiskThreshold(65.0, 45.0),
    "app/api/routes/projects.py": RiskThreshold(65.0, 15.0),
    "app/workflow/execution.py": RiskThreshold(68.0, 50.0),
    "app/workflow/queue_service.py": RiskThreshold(68.0, 55.0),
    "app/workflow/queue_store.py": RiskThreshold(70.0, 55.0),
}


def _percent(covered: int, total: int) -> float:
    return 100.0 if total == 0 else 100.0 * covered / total


def check_coverage(path: Path) -> list[str]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    files = {name.replace("\\", "/"): value for name, value in payload["files"].items()}
    failures: list[str] = []
    for filename, threshold in RISK_THRESHOLDS.items():
        entry = files.get(filename)
        if entry is None:
            failures.append(f"{filename}: missing from coverage report")
            continue
        summary = entry["summary"]
        line_percent = _percent(summary["covered_lines"], summary["num_statements"])
        if line_percent + 1e-9 < threshold.line_percent:
            failures.append(
                f"{filename}: line coverage {line_percent:.1f}% < {threshold.line_percent:.1f}%"
            )
        if threshold.branch_percent is not None:
            branch_percent = _percent(
                summary["covered_branches"], summary["num_branches"]
            )
            if branch_percent + 1e-9 < threshold.branch_percent:
                failures.append(
                    f"{filename}: branch coverage {branch_percent:.1f}% < {threshold.branch_percent:.1f}%"
                )
    return failures


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Enforce coverage floors for P0 high-risk backend modules"
    )
    parser.add_argument("coverage_json", type=Path)
    args = parser.parse_args()

    failures = check_coverage(args.coverage_json)
    if failures:
        print("P0 backend risk coverage gate failed:")
        for failure in failures:
            print(f"- {failure}")
        return 1
    print(f"P0 backend risk coverage gate passed ({len(RISK_THRESHOLDS)} modules).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
