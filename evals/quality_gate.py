from __future__ import annotations

import argparse
import json
from pathlib import Path, PureWindowsPath
from typing import Any


_REQUIRED_METRICS = (
    "coverage_recovery_rate",
    "defect_recovery_rate",
    "exact_defect_recovery_rate",
    "detection_rate",
    "repair_success_rate",
    "baseline_supplement_trigger_rate",
)


def _basename_only(value: Any) -> bool:
    if not isinstance(value, str) or not value:
        return False
    return (
        "/" not in value
        and "\\" not in value
        and Path(value).name == value
        and PureWindowsPath(value).name == value
    )


def _check(
    checks: list[dict[str, Any]],
    name: str,
    status: str,
    message: str,
) -> None:
    checks.append({"name": name, "status": status, "message": message})


def evaluate_quality_gate(
    summary: dict[str, Any],
    *,
    min_runs: int = 5,
    threshold: float = 0.90,
    max_clean_control_alarm: float = 0.0,
    require_all_runs: bool = False,
) -> dict[str, Any]:
    """检查多轮 Recovery 汇总是否满足可复现质量门槛。"""

    if min_runs < 1:
        raise ValueError("min_runs must be positive")
    if not 0 <= threshold <= 1:
        raise ValueError("threshold must be between 0 and 1")
    if not 0 <= max_clean_control_alarm <= 1:
        raise ValueError("max_clean_control_alarm must be between 0 and 1")

    checks: list[dict[str, Any]] = []
    if summary.get("status") != "ready":
        _check(checks, "report_status", "fail", "实验汇总不是 ready 状态")

    runs = summary.get("runs")
    if not isinstance(runs, list):
        runs = []
        _check(checks, "run_records", "fail", "实验汇总缺少 runs 明细")

    declared_run_count = summary.get("run_count")
    count_consistent = (
        isinstance(declared_run_count, int)
        and not isinstance(declared_run_count, bool)
        and declared_run_count == len(runs)
    )
    _check(
        checks,
        "run_count_consistency",
        "pass" if count_consistent else "fail",
        "run_count 与 runs 明细一致" if count_consistent else "run_count 与 runs 明细不一致",
    )
    if len(runs) < min_runs:
        _check(
            checks,
            "minimum_run_count",
            "fail",
            f"实验轮数不足：{len(runs)} < {min_runs}",
        )
    else:
        _check(checks, "minimum_run_count", "pass", f"实验轮数满足要求：{len(runs)}")

    dataset = summary.get("dataset")
    dataset_ready = (
        isinstance(dataset, dict)
        and bool(dataset.get("dataset_id"))
        and bool(dataset.get("dataset_version"))
        and bool(dataset.get("expected_operation_ids"))
    )
    _check(
        checks,
        "dataset_identity",
        "pass" if dataset_ready else "fail",
        "数据集 ID、版本和接口集合完整" if dataset_ready else "数据集身份信息不完整",
    )

    metrics = summary.get("metrics")
    metrics_ready = isinstance(metrics, dict)
    if not metrics_ready:
        metrics = {}
    missing_metrics = [
        name
        for name in _REQUIRED_METRICS
        if not isinstance(metrics.get(name), dict)
        or metrics[name].get("mean") is None
    ]
    _check(
        checks,
        "metric_completeness",
        "pass" if not missing_metrics else "fail",
        "核心指标完整" if not missing_metrics else f"缺少核心指标：{', '.join(missing_metrics)}",
    )

    run_ids: list[str] = []
    run_records_ready = True
    legacy_fallback_runs: list[str] = []
    for run in runs:
        if not isinstance(run, dict) or not _basename_only(run.get("report")):
            run_records_ready = False
            continue
        run_id = str(run.get("run_id") or "")
        run_ids.append(run_id)
        run_metrics = run.get("metrics")
        if not isinstance(run_metrics, dict):
            run_records_ready = False
            continue
        for name in _REQUIRED_METRICS:
            if not isinstance(run_metrics.get(name), dict) or run_metrics[name].get("value") is None:
                run_records_ready = False
        exact = run_metrics.get("exact_defect_recovery_rate")
        if isinstance(exact, dict) and exact.get("legacy_fallback"):
            legacy_fallback_runs.append(run_id)

    unique_run_ids = len(run_ids) == len(set(run_ids)) and all(run_ids)
    run_records_ready = run_records_ready and unique_run_ids
    _check(
        checks,
        "run_record_completeness",
        "pass" if run_records_ready else "fail",
        "每轮均有无绝对路径的报告和完整指标"
        if run_records_ready
        else "每轮报告、run_id 或指标明细不完整",
    )
    _check(
        checks,
        "exact_metric_version",
        "pass" if not legacy_fallback_runs else "fail",
        "精确缺陷修复率均来自新口径"
        if not legacy_fallback_runs
        else f"以下轮次使用旧指标回退：{', '.join(legacy_fallback_runs)}",
    )

    coverage_summary = metrics.get("coverage_recovery_rate") or {}
    coverage_mean = coverage_summary.get("mean")
    try:
        coverage_passed = coverage_mean is not None and float(coverage_mean) >= threshold
    except (TypeError, ValueError):
        coverage_passed = False
    _check(
        checks,
        "coverage_mean_threshold",
        "pass" if coverage_passed else "fail",
        f"覆盖恢复率均值达到 {threshold:.0%}" if coverage_passed else "覆盖恢复率均值未达到阈值",
    )

    pooled = coverage_summary.get("pooled") or {}
    pooled_ready = int(pooled.get("denominator", 0) or 0) > 0
    _check(
        checks,
        "pooled_denominator",
        "pass" if pooled_ready else "fail",
        "覆盖率合并分母有效" if pooled_ready else "覆盖率合并分母为空",
    )

    run_coverage_values: list[float] = []
    for run in runs:
        try:
            run_coverage_values.append(float(run["metrics"]["coverage_recovery_rate"]["value"]))
        except (KeyError, TypeError, ValueError):
            run_coverage_values = []
            break
    all_runs_meet = bool(run_coverage_values) and all(
        value >= threshold for value in run_coverage_values
    )
    all_runs_status = "pass" if all_runs_meet else ("fail" if require_all_runs else "warn")
    _check(
        checks,
        "all_runs_threshold",
        all_runs_status,
        "每轮覆盖恢复率均达到阈值"
        if all_runs_meet
        else "存在单轮低于阈值；当前仅按均值判定稳定性",
    )

    alarm_summary = metrics.get("clean_control_alarm_rate") or {}
    alarm_pooled = alarm_summary.get("pooled") or {}
    clean_control_ready = (
        isinstance(alarm_summary, dict)
        and int(alarm_pooled.get("denominator", 0) or 0) > 0
        and alarm_summary.get("mean") is not None
    )
    _check(
        checks,
        "clean_control_availability",
        "pass" if clean_control_ready else "fail",
        "存在经验证 Clean Control，可计算独立误报率"
        if clean_control_ready
        else "缺少经验证 Clean Control；未变异草稿只能计算 baseline supplement trigger rate",
    )
    alarm_mean = alarm_summary.get("mean")
    try:
        alarm_passed = clean_control_ready and float(alarm_mean) <= max_clean_control_alarm
    except (TypeError, ValueError):
        alarm_passed = False
    if clean_control_ready:
        _check(
            checks,
            "clean_control_alarm",
            "pass" if alarm_passed else "fail",
            f"clean control 误报率不高于 {max_clean_control_alarm:.0%}"
            if alarm_passed
            else "clean control 存在超出门槛的误报",
        )

    failed = [item for item in checks if item["status"] == "fail"]
    warnings = [item for item in checks if item["status"] == "warn"]
    return {
        "status": "fail" if failed else ("warn" if warnings else "pass"),
        "passed": not failed,
        "policy": {
            "min_runs": min_runs,
            "coverage_threshold": threshold,
            "max_clean_control_alarm": max_clean_control_alarm,
            "require_all_runs": require_all_runs,
        },
        "checks": checks,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="检查多轮 Recovery Eval 质量门槛")
    parser.add_argument("--summary", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--min-runs", type=int, default=5)
    parser.add_argument("--threshold", type=float, default=0.90)
    parser.add_argument("--max-clean-control-alarm", type=float, default=0.0)
    parser.add_argument("--require-all-runs", action="store_true")
    args = parser.parse_args()

    try:
        summary = json.loads(args.summary.read_text(encoding="utf-8"))
        result = evaluate_quality_gate(
            summary,
            min_runs=args.min_runs,
            threshold=args.threshold,
            max_clean_control_alarm=args.max_clean_control_alarm,
            require_all_runs=args.require_all_runs,
        )
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        result = {"status": "fail", "passed": False, "error": str(exc)}

    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

