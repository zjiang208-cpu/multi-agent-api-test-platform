from __future__ import annotations

import json

from scripts.check_backend_risk_coverage import RISK_THRESHOLDS, check_coverage


def _coverage_payload(*, covered_lines: int, covered_branches: int) -> dict:
    return {
        "files": {
            filename: {
                "summary": {
                    "covered_lines": covered_lines,
                    "num_statements": 100,
                    "covered_branches": covered_branches,
                    "num_branches": 100,
                }
            }
            for filename in RISK_THRESHOLDS
        }
    }


def test_o2_risk_coverage_gate_accepts_all_module_floors(tmp_path):
    path = tmp_path / "coverage.json"
    path.write_text(
        json.dumps(_coverage_payload(covered_lines=100, covered_branches=100)),
        encoding="utf-8",
    )

    assert check_coverage(path) == []


def test_o2_risk_coverage_gate_reports_missing_and_regressed_modules(tmp_path):
    payload = _coverage_payload(covered_lines=100, covered_branches=100)
    payload["files"].pop("app/api/routes/reports.py")
    payload["files"]["app/workflow/service.py"]["summary"]["covered_lines"] = 1
    path = tmp_path / "coverage.json"
    path.write_text(json.dumps(payload), encoding="utf-8")

    failures = check_coverage(path)

    assert any("reports.py: missing" in failure for failure in failures)
    assert any("service.py: line coverage" in failure for failure in failures)
