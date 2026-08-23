from __future__ import annotations

import json
from typing import Any

from evals.graders.common import ratio
from evals.recovery.models import RecoveryEvalSample


def _point_ids(cases) -> set[str]:
    return {
        str(point_id)
        for case in cases
        for point_id in (case.test_point_ids or [])
    }


def _metric(numerator: int, denominator: int) -> dict[str, Any]:
    return ratio(numerator, denominator)


def _target_points_match(found: set[str], targets: set[str], target_match: str) -> bool:
    return found == targets if target_match == "all" else bool(found & targets)


def _exact_defect_recovered(
    sample: RecoveryEvalSample,
    targets: set[str],
    recovered: set[str],
) -> bool:
    mutation = sample.mutation
    if mutation is None or not _target_points_match(
        recovered,
        targets,
        mutation.target_match,
    ):
        return False
    if mutation.kind == "delete_case":
        return True

    target_case = next(
        (case for case in sample.final_cases if case.case_id == mutation.target_case_id),
        None,
    )
    if target_case is None:
        return False
    request = target_case.request or {}
    if mutation.kind == "remove_required_path_param":
        return str(mutation.target_parameter_name) in (request.get("path_params") or {})
    if mutation.kind == "remove_all_assertions":
        assertion_ids = {str(assertion.assertion_id) for assertion in target_case.assertions}
        return (
            str(mutation.target_assertion_id) in assertion_ids
            if mutation.target_assertion_id
            else bool(assertion_ids)
        )
    if mutation.kind == "remove_auth_header":
        headers = request.get("headers") or {}
        return any(
            str(name).lower() == str(mutation.target_header_name).lower()
            for name in headers
        )
    return False


def _assertion_signature(assertion: Any) -> str:
    """比较断言语义，不强制要求生成的断言 ID 保持一致。"""

    payload = {
        "type": getattr(assertion, "type", None),
        "path": getattr(assertion, "path", None),
        "operator": getattr(assertion, "operator", None),
        "expected": getattr(assertion, "expected", None),
    }
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str)


def _semantic_recovery_candidates(
    sample: RecoveryEvalSample,
    targets: set[str],
) -> list[Any]:
    mutated_case_ids = {case.case_id for case in sample.mutated_cases}
    candidates = [
        case
        for case in sample.final_cases
        if _target_points_match(
            set(case.test_point_ids or []),
            targets,
            sample.mutation.target_match if sample.mutation else "all",
        )
    ]
    # 仅目标用例自身或本轮新增用例可以证明缺陷已修复；
    # 同测试点下未参与变异的旧用例不能作为恢复证据。
    return [
        case
        for case in candidates
        if case.case_id == sample.mutation.target_case_id
        or case.case_id not in mutated_case_ids
    ]


def _semantic_defect_recovered(
    sample: RecoveryEvalSample,
    targets: set[str],
    recovered: set[str],
) -> bool:
    """判断变异缺陷是否已恢复，同时允许使用语义等价的新用例 ID。"""

    mutation = sample.mutation
    if mutation is None or not _target_points_match(
        recovered,
        targets,
        mutation.target_match,
    ):
        return False

    candidates = _semantic_recovery_candidates(sample, targets)
    if not candidates:
        return False
    if mutation.kind == "delete_case":
        return True

    original = next(
        (case for case in sample.original_cases if case.case_id == mutation.target_case_id),
        None,
    )
    if mutation.kind == "remove_required_path_param":
        return any(
            str(mutation.target_parameter_name)
            in ((case.request or {}).get("path_params") or {})
            for case in candidates
        )
    if mutation.kind == "remove_auth_header":
        return any(
            any(
                str(name).lower() == str(mutation.target_header_name).lower()
                for name in ((case.request or {}).get("headers") or {})
            )
            for case in candidates
        )
    if mutation.kind == "remove_all_assertions":
        if mutation.target_assertion_id:
            return any(
                str(mutation.target_assertion_id)
                in {str(assertion.assertion_id) for assertion in case.assertions}
                for case in candidates
            )
        if original is None:
            return any(bool(case.assertions) for case in candidates)
        expected = {_assertion_signature(assertion) for assertion in original.assertions}
        return any(
            expected.issubset(
                {_assertion_signature(assertion) for assertion in case.assertions}
            )
            for case in candidates
        )
    return False


def grade_recovery(sample: RecoveryEvalSample) -> dict[str, Any]:
    """基于结构化结果计算缺陷识别与最终质量恢复，不评价自由文本。"""

    reviewer = sample.reviewer_initial_output or sample.reviewer_output
    reviewer_detected = set(reviewer.missing_test_point_ids) if reviewer else set()
    reviewer_detected.update(
        sample.reviewer_initial_suggested_test_point_ids
        or sample.reviewer_suggested_test_point_ids
    )
    supplement_points = _point_ids(sample.supplemental_cases)
    final_points = _point_ids(sample.final_cases)

    if sample.mutation is None:
        unexpected = sorted(supplement_points)
        control_kind = str(
            sample.metadata.get("control_kind") or "unmutated_baseline"
        )
        is_verified_clean = control_kind == "verified_clean"
        return {
            "status": "ready",
            "variant": sample.variant,
            "control_kind": control_kind,
            "verified_clean_control": is_verified_clean,
            "reviewer_finding_count": (
                sum(
                    len(getattr(reviewer, field, []))
                    for field in (
                        "missing_test_point_ids",
                        "invalid_case_ids",
                        "duplicate_case_ids",
                        "unsupported_assertion_ids",
                        "semantic_gaps",
                        "remaining_gaps",
                    )
                )
                if reviewer
                else 0
            ),
            "supplement_case_count": len(sample.supplemental_cases),
            "unexpected_supplement_test_point_ids": unexpected,
            "baseline_supplement_trigger": (
                bool(unexpected) if not is_verified_clean else None
            ),
            "clean_control_alarm": bool(unexpected) if is_verified_clean else None,
            "final_validator_passed": (
                sample.final_status == "READY" and not sample.final_assembly_errors
            ),
        }

    targets = set(sample.mutation.target_test_point_ids)
    detected = reviewer_detected & targets
    supplemented = supplement_points & targets
    recovered = final_points & targets
    extras = supplement_points - targets
    final_valid = sample.final_status == "READY" and not sample.final_assembly_errors
    exact_defect_recovered = bool(final_valid and _exact_defect_recovered(sample, targets, recovered))
    semantic_defect_recovered = bool(final_valid and _semantic_defect_recovered(sample, targets, recovered))
    return {
        "status": "ready",
        "variant": "recovery_mutation",
        "mutation_id": sample.mutation.mutation_id,
        "mutation_kind": sample.mutation.kind,
        "target_test_point_ids": sorted(targets),
        "detected_test_point_ids": sorted(detected),
        "supplemented_test_point_ids": sorted(supplemented),
        "recovered_test_point_ids": sorted(recovered),
        "unexpected_supplement_test_point_ids": sorted(extras),
        "detection_rate": _metric(len(detected), len(targets)),
        "supplement_target_recall": _metric(len(supplemented), len(targets)),
        "coverage_recovery": _metric(len(recovered), len(targets)),
        "final_validator_passed": final_valid,
        "exact_defect_recovered": exact_defect_recovered,
        "semantic_defect_recovered": semantic_defect_recovered,
        "defect_recovered": semantic_defect_recovered,
        "mutation_recovery_rate": _metric(int(semantic_defect_recovered), 1),
        "exact_repair_success_rate": _metric(int(exact_defect_recovered), 1),
        "repair_success": semantic_defect_recovered,
        "repair_success_rate": _metric(int(semantic_defect_recovered), 1),
    }


def aggregate_recovery(samples: list[RecoveryEvalSample]) -> dict[str, Any]:
    mutation_samples = [sample for sample in samples if sample.mutation is not None]
    controls = [sample for sample in samples if sample.mutation is None]
    reports = [grade_recovery(sample) for sample in mutation_samples]
    control_reports = [grade_recovery(sample) for sample in controls]
    baseline_controls = [
        report for report in control_reports if not report["verified_clean_control"]
    ]
    clean_controls = [
        report for report in control_reports if report["verified_clean_control"]
    ]
    target_count = sum(len(report["target_test_point_ids"]) for report in reports)
    detected_count = sum(len(report["detected_test_point_ids"]) for report in reports)
    supplemented_count = sum(len(report["supplemented_test_point_ids"]) for report in reports)
    recovered_count = sum(len(report["recovered_test_point_ids"]) for report in reports)
    unexpected_count = sum(
        len(report["unexpected_supplement_test_point_ids"]) for report in reports
    )
    return {
        "status": "ready" if mutation_samples else "pending_input",
        "mutation_count": len(mutation_samples),
        "control_count": len(controls),
        "baseline_control_count": len(baseline_controls),
        "verified_clean_control_count": len(clean_controls),
        "target_test_point_count": target_count,
        "detected_target_count": detected_count,
        "supplemented_target_count": supplemented_count,
        "recovered_target_count": recovered_count,
        "detection_rate": _metric(detected_count, target_count),
        "supplement_target_recall": _metric(supplemented_count, target_count),
        "recovery_rate": _metric(recovered_count, target_count),
        "defect_recovery_rate": _metric(
            sum(int(report["defect_recovered"]) for report in reports),
            len(reports),
        ),
        "repair_success_rate": _metric(
            sum(int(report["repair_success"]) for report in reports),
            len(reports),
        ),
        "exact_defect_recovery_rate": _metric(
            sum(int(report["exact_defect_recovered"]) for report in reports),
            len(reports),
        ),
        "semantic_defect_recovery_rate": _metric(
            sum(int(report["semantic_defect_recovered"]) for report in reports),
            len(reports),
        ),
        "final_validator_pass_rate": _metric(
            sum(int(report["final_validator_passed"]) for report in reports),
            len(reports),
        ),
        "unexpected_supplement_count": unexpected_count,
        "baseline_supplement_trigger_rate": _metric(
            sum(int(report["baseline_supplement_trigger"]) for report in baseline_controls),
            len(baseline_controls),
        ),
        "clean_control_alarm_rate": _metric(
            sum(int(report["clean_control_alarm"]) for report in clean_controls),
            len(clean_controls),
        ),
        "by_mutation": [
            {
                "mutation_id": report["mutation_id"],
                "kind": report["mutation_kind"],
                "detection_rate": report["detection_rate"],
                "coverage_recovery": report["coverage_recovery"],
                "exact_defect_recovered": report["exact_defect_recovered"],
                "semantic_defect_recovered": report["semantic_defect_recovered"],
                "defect_recovered": report["defect_recovered"],
                "repair_success": report["repair_success"],
            }
            for report in reports
        ],
    }
