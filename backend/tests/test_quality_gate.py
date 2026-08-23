from __future__ import annotations

import json
from pathlib import Path

from evals.quality_gate import evaluate_quality_gate


def _fixture() -> dict:
    root = Path(__file__).resolve().parents[2]
    return json.loads(
        (root / "evals" / "fixtures" / "quality_gate" / "passing-experiment-summary.json").read_text(
            encoding="utf-8"
        )
    )


def test_quality_gate_accepts_five_complete_runs():
    result = evaluate_quality_gate(_fixture())

    assert result["status"] == "pass"
    assert result["passed"] is True
    assert all(item["status"] == "pass" for item in result["checks"])


def test_quality_gate_requires_minimum_run_count():
    summary = _fixture()
    summary["runs"] = summary["runs"][:4]

    result = evaluate_quality_gate(summary)

    assert result["status"] == "fail"
    assert any(item["name"] == "minimum_run_count" and item["status"] == "fail" for item in result["checks"])


def test_quality_gate_fails_on_clean_control_alarm():
    summary = _fixture()
    summary["metrics"]["clean_control_alarm_rate"]["mean"] = 0.2
    for run in summary["runs"]:
        run["metrics"]["clean_control_alarm_rate"]["value"] = 0.2

    result = evaluate_quality_gate(summary)

    assert result["status"] == "fail"
    assert any(item["name"] == "clean_control_alarm" and item["status"] == "fail" for item in result["checks"])


def test_quality_gate_requires_verified_clean_control():
    summary = _fixture()
    summary["metrics"]["clean_control_alarm_rate"] = {
        "mean": None,
        "pooled": {"numerator": 0, "denominator": 0, "value": None},
    }
    for run in summary["runs"]:
        run["metrics"]["clean_control_alarm_rate"]["value"] = None

    result = evaluate_quality_gate(summary)

    assert result["status"] == "fail"
    assert any(
        item["name"] == "clean_control_availability" and item["status"] == "fail"
        for item in result["checks"]
    )


def test_quality_gate_warns_when_only_mean_reaches_threshold():
    summary = _fixture()
    summary["runs"][0]["metrics"]["coverage_recovery_rate"]["value"] = 0.85

    result = evaluate_quality_gate(summary)

    assert result["status"] == "warn"
    assert result["passed"] is True
    assert any(item["name"] == "all_runs_threshold" and item["status"] == "warn" for item in result["checks"])

    strict = evaluate_quality_gate(summary, require_all_runs=True)
    assert strict["status"] == "fail"


def test_quality_gate_rejects_absolute_report_paths():
    summary = _fixture()
    summary["runs"][0]["report"] = r"C:\private\recovery-evaluation.json"

    result = evaluate_quality_gate(summary)

    assert result["status"] == "fail"
    assert any(item["name"] == "run_record_completeness" and item["status"] == "fail" for item in result["checks"])
