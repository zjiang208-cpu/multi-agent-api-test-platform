from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from evals.graders.recovery import aggregate_recovery
from evals.models import GeneratedCase, GeneratedReviewerOutput
from evals.quality_gate import evaluate_quality_gate
from evals.recovery.models import (
    CleanControlVerification,
    RecoveryEvalSample,
    RecoveryMutationSpec,
    recovery_case_set_sha256,
)
from evals.recovery_experiment import build_experiment_report


OPERATION_IDS = [f"operation-{index:02d}" for index in range(1, 11)]


def _case(operation_id: str, *, suffix: str) -> GeneratedCase:
    return GeneratedCase(
        case_id=f"case-{operation_id}-{suffix}",
        test_point_ids=[f"point-{operation_id}"],
        request={"method": "GET", "path": f"/{operation_id}"},
    )


def _recovery_samples(run_number: int) -> list[RecoveryEvalSample]:
    samples: list[RecoveryEvalSample] = []
    for operation_id in OPERATION_IDS:
        point_id = f"point-{operation_id}"
        original = _case(operation_id, suffix="original")
        recovered = _case(operation_id, suffix=f"recovered-{run_number}")
        verification = CleanControlVerification(
            verification_record_id=f"review-{operation_id}",
            operation_id=operation_id,
            dataset_id="p0-verified-clean-control",
            dataset_version="1.0.0",
            dataset_manifest_sha256="a" * 64,
            case_set_sha256=recovery_case_set_sha256([original]),
            reviewer_ids=["reviewer-a", "reviewer-b"],
            verified_at="2026-08-20T00:00:00Z",
        )

        samples.extend(
            [
                RecoveryEvalSample(
                    sample_id=f"run-{run_number}:{operation_id}:baseline",
                    operation_id=operation_id,
                    variant="recovery_control",
                    reviewer_output=GeneratedReviewerOutput(),
                    final_cases=[original],
                    final_status="READY",
                ),
                RecoveryEvalSample(
                    sample_id=f"run-{run_number}:{operation_id}:verified-clean",
                    operation_id=operation_id,
                    variant="recovery_control",
                    reviewer_output=GeneratedReviewerOutput(),
                    original_cases=[original],
                    mutated_cases=[original],
                    final_cases=[original],
                    final_status="READY",
                    control_kind="verified_clean",
                    control_verification=verification,
                ),
                RecoveryEvalSample(
                    sample_id=f"run-{run_number}:{operation_id}:mutation",
                    operation_id=operation_id,
                    variant="recovery_mutation",
                    original_cases=[original],
                    mutated_cases=[],
                    reviewer_output=GeneratedReviewerOutput(
                        missing_test_point_ids=[point_id]
                    ),
                    supplemental_cases=[recovered],
                    final_cases=[recovered],
                    final_status="READY",
                    mutation=RecoveryMutationSpec(
                        mutation_id=f"run-{run_number}:{operation_id}:delete-case",
                        kind="delete_case",
                        target_case_id=original.case_id,
                        target_test_point_ids=[point_id],
                        description="remove one required case",
                    ),
                ),
            ]
        )
    return samples


def _write_ready_run(root: Path, run_number: int) -> Path:
    summary = aggregate_recovery(_recovery_samples(run_number))
    assert summary["verified_clean_control_count"] == len(OPERATION_IDS)
    assert summary["clean_control_alarm_rate"] == {
        "value": 0.0,
        "numerator": 0,
        "denominator": len(OPERATION_IDS),
        "status": "ready",
    }

    payload = {
        "status": "ready",
        "dataset_id": "p0-verified-clean-control",
        "dataset_version": "1.0.0",
        "generated_at": f"2026-08-{20 + run_number:02d}T00:00:00+00:00",
        "experiment": {
            "run_id": f"run-{run_number}",
            "prompt_versions": ["nlu-test", "designer-test", "reviewer-test"],
            "provider": "deterministic-fixture",
            "model": "fixture-v1",
            "code_version": "p0-contract-v1",
        },
        "source_summary": {
            "dataset_coverage_status": "ready",
            "expected_operation_ids": OPERATION_IDS,
        },
        "recovery_summary": summary,
    }
    report_path = root / f"run-{run_number}" / "recovery-evaluation.json"
    report_path.parent.mkdir(parents=True)
    report_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return report_path


def test_o1_verified_clean_controls_pass_the_five_run_quality_gate(tmp_path: Path):
    reports = [_write_ready_run(tmp_path, run_number) for run_number in range(1, 6)]

    experiment = build_experiment_report(reports)
    gate = evaluate_quality_gate(experiment)

    clean_metric = experiment["metrics"]["clean_control_alarm_rate"]
    assert clean_metric["mean"] == 0.0
    assert clean_metric["pooled"] == {
        "numerator": 0,
        "denominator": 50,
        "value": 0.0,
    }
    assert experiment["dataset"]["expected_operation_ids"] == OPERATION_IDS
    assert experiment["run_count"] == 5
    assert gate["status"] == "pass"
    assert gate["passed"] is True


def test_o1_baseline_triggers_never_leak_into_clean_control_alarm_rate():
    samples = _recovery_samples(1)
    baseline = next(
        sample
        for sample in samples
        if sample.sample_id.endswith(":baseline")
    )
    baseline.reviewer_output = GeneratedReviewerOutput(
        missing_test_point_ids=[f"point-{baseline.operation_id}"]
    )
    baseline.supplemental_cases = [_case(baseline.operation_id, suffix="baseline-added")]

    summary = aggregate_recovery(samples)

    assert summary["baseline_supplement_trigger_rate"]["numerator"] == 1
    assert summary["baseline_supplement_trigger_rate"]["denominator"] == 10
    assert summary["clean_control_alarm_rate"]["numerator"] == 0
    assert summary["clean_control_alarm_rate"]["denominator"] == 10

def test_o1_metadata_flag_cannot_spoof_a_verified_clean_control():
    case = _case("operation-01", suffix="legacy-metadata")
    spoofed = RecoveryEvalSample(
        sample_id="spoofed-clean-control",
        operation_id="operation-01",
        variant="recovery_control",
        original_cases=[case],
        mutated_cases=[case],
        metadata={"control_kind": "verified_clean"},
    )

    summary = aggregate_recovery([spoofed])

    assert summary["baseline_control_count"] == 1
    assert summary["verified_clean_control_count"] == 0
    assert summary["clean_control_alarm_rate"]["status"] == "pending_input"


def test_o1_clean_control_requires_two_distinct_reviewers():
    case = _case("operation-01", suffix="one-reviewer")

    with pytest.raises(ValidationError, match="distinct reviewers"):
        CleanControlVerification(
            verification_record_id="review-operation-01",
            operation_id="operation-01",
            dataset_id="dataset",
            dataset_version="1.0.0",
            dataset_manifest_sha256="a" * 64,
            case_set_sha256=recovery_case_set_sha256([case]),
            reviewer_ids=["reviewer-a", "reviewer-a"],
            verified_at="2026-08-20T00:00:00Z",
        )


def test_o1_clean_control_verification_is_bound_to_the_exact_case_set():
    reviewed = _case("operation-01", suffix="reviewed")
    changed = _case("operation-01", suffix="changed-after-review")
    verification = CleanControlVerification(
        verification_record_id="review-operation-01",
        operation_id="operation-01",
        dataset_id="dataset",
        dataset_version="1.0.0",
        dataset_manifest_sha256="a" * 64,
        case_set_sha256=recovery_case_set_sha256([reviewed]),
        reviewer_ids=["reviewer-a", "reviewer-b"],
        verified_at="2026-08-20T00:00:00Z",
    )

    with pytest.raises(ValidationError, match="does not match the case set"):
        RecoveryEvalSample(
            sample_id="changed-clean-control",
            operation_id="operation-01",
            variant="recovery_control",
            original_cases=[changed],
            mutated_cases=[changed],
            control_kind="verified_clean",
            control_verification=verification,
        )
