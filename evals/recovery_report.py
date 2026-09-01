from __future__ import annotations

import argparse
import html
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from evals.dataset import load_manifest
from evals.graders.recovery import aggregate_recovery, grade_recovery
from evals.graders.telemetry import aggregate_telemetry
from evals.input_audit import audit_input_payload
from evals.recovery.models import RecoveryEvalSample
from evals.recovery.validation import validate_recovery_suite


def _metric_text(metric: Any) -> str:
    if not isinstance(metric, dict):
        return "pending"
    value = metric.get("value")
    return "pending" if value is None else f"{float(value):.2%}"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _build_experiment_context(
    samples: list[RecoveryEvalSample],
    input_path: Path,
    dataset_path: Path,
    context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    result = dict(context or {})
    result.setdefault(
        "prompt_versions",
        sorted({str(sample.metadata.get("prompt_version")) for sample in samples if sample.metadata.get("prompt_version")}),
    )
    result.setdefault("input_sha256", _sha256(input_path))
    result.setdefault("dataset_manifest_sha256", _sha256(dataset_path))
    return result

def render_html(payload: dict[str, Any]) -> str:
    rows = []
    for sample in payload.get("samples", []):
        recovery = sample.get("recovery", {})
        rows.append(
            "<tr>"
            f"<td>{html.escape(str(sample.get('operation_id', '')))}</td>"
            f"<td>{html.escape(str(sample.get('variant', '')))}</td>"
            f"<td>{html.escape(_metric_text(recovery.get('detection_rate')))}</td>"
            f"<td>{html.escape(_metric_text(recovery.get('coverage_recovery')))}</td>"
            f"<td>{html.escape(str(recovery.get('final_validator_passed', 'pending')))}</td>"
            "</tr>"
        )
    summary = payload.get("recovery_summary", {})
    body = "".join(rows) or "<tr><td colspan='5'>暂无可评分样本</td></tr>"
    raw = html.escape(json.dumps(payload, ensure_ascii=False, indent=2))
    return f"""<!doctype html>
<html lang='zh-CN'><head><meta charset='utf-8'><title>Workflow Recovery Eval</title>
<style>body{{font-family:system-ui,sans-serif;margin:2rem;color:#202124}}table{{border-collapse:collapse;width:100%}}th,td{{border:1px solid #ddd;padding:.5rem;text-align:left}}pre{{background:#f6f8fa;padding:1rem;overflow:auto}}</style>
</head><body><h1>Multi-Agent Workflow Recovery Eval</h1>
<p>状态：{html.escape(str(payload.get('status')))}</p>
<p>Detection：{_metric_text(summary.get('detection_rate'))}；Recovery：{_metric_text(summary.get('recovery_rate'))}；Repair Success：{_metric_text(summary.get('repair_success_rate'))}</p>
<table><thead><tr><th>接口</th><th>变体</th><th>Detection Rate</th><th>Coverage Recovery</th><th>Validator</th></tr></thead><tbody>{body}</tbody></table>
<h2>结构化 JSON</h2><pre>{raw}</pre></body></html>"""


def build_report(dataset_path: Path, input_path: Path, *, experiment_context: dict[str, Any] | None = None) -> dict[str, Any]:
    manifest = load_manifest(dataset_path)
    payload = json.loads(input_path.read_text(encoding="utf-8"))
    audit = audit_input_payload(payload)
    if audit["status"] != "ready":
        raise ValueError("recovery suite failed redaction audit")
    samples = [RecoveryEvalSample.model_validate(item) for item in payload.get("samples", [])]
    expected = {operation.operation_id for operation in manifest.operations}
    validation = validate_recovery_suite(
        samples,
        expected,
        operation_id_aliases=getattr(manifest, "operation_id_aliases", {}),
        dataset_id=manifest.dataset_id,
        dataset_version=manifest.version,
        dataset_manifest_sha256=_sha256(dataset_path),
    )
    reports = [
        {
            "sample_id": sample.sample_id,
            "operation_id": sample.operation_id,
            "variant": sample.variant,
            "status": "ready",
            "recovery": grade_recovery(sample),
            "telemetry": aggregate_telemetry(sample.telemetry),
        }
        for sample in samples
    ]
    telemetry = aggregate_telemetry(
        [record for sample in samples for record in sample.telemetry]
    )
    summary = aggregate_recovery(samples)
    return {
        "dataset_id": manifest.dataset_id,
        "dataset_version": manifest.version,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "status": "ready" if samples and validation["status"] == "ready" else "pending_input",
        "experiment": _build_experiment_context(samples, input_path, dataset_path, experiment_context),
        "component_eval": {
            "reviewer": {
                "status": summary["status"],
                "detection_rate": summary["detection_rate"],
            },
            "supplement": {
                "status": summary["status"],
                "target_recall": summary["supplement_target_recall"],
            },
        },
        "e2e_eval": {
            "status": summary["status"],
            "recovery_rate": summary["recovery_rate"],
            "final_validator_pass_rate": summary["final_validator_pass_rate"],
            "repair_success_rate": summary["repair_success_rate"],
            "semantic_defect_recovery_rate": summary["semantic_defect_recovery_rate"],
            "exact_defect_recovery_rate": summary["exact_defect_recovery_rate"],
        },
        "recovery_summary": summary,
        "telemetry": telemetry,
        "samples": reports,
        "source_summary": {
            "input": input_path.name,
            "input_sha256": _sha256(input_path),
            "dataset_manifest_sha256": _sha256(dataset_path),
            "expected_operation_ids": validation["expected_operation_ids"],
            "observed_operation_ids": validation["observed_operation_ids"],
            "missing_operation_ids": [
                issue["operation_id"]
                for issue in validation["issues"]
                if issue["type"] == "missing_operation_id"
            ],
            "unexpected_operation_ids": [
                issue["operation_id"]
                for issue in validation["issues"]
                if issue["type"] == "unexpected_operation_id"
            ],
            "dataset_coverage_status": validation["status"],
            "input_validation": validation,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="生成 Workflow Recovery Eval 报告")
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    payload = build_report(args.dataset, args.input)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    json_path = args.output if args.output.suffix == ".json" else args.output.with_suffix(".json")
    html_path = json_path.with_suffix(".html")
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    html_path.write_text(render_html(payload), encoding="utf-8")
    print(json.dumps({"status": payload["status"], "json": str(json_path), "html": str(html_path)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
