from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Literal

from pydantic import Field, model_validator

from evals.models import EvalModel, GeneratedCase, GeneratedReviewerOutput, TelemetryRecord


RecoveryMutationKind = Literal["delete_case", "remove_required_path_param", "remove_all_assertions", "remove_auth_header"]


def recovery_case_set_sha256(cases: list[GeneratedCase]) -> str:
    """Return a stable fingerprint for the exact cases approved as clean."""

    payload = sorted(
        (case.model_dump(mode="json") for case in cases),
        key=lambda case: (
            str(case.get("case_id", "")),
            json.dumps(case, sort_keys=True, default=str),
        ),
    )
    encoded = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


class CleanControlVerification(EvalModel):
    """Auditable independent approval for one exact clean-control case set."""

    verification_record_id: str = Field(min_length=1)
    operation_id: str = Field(min_length=1)
    dataset_id: str = Field(min_length=1)
    dataset_version: str = Field(min_length=1)
    dataset_manifest_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    case_set_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    reviewer_ids: list[str] = Field(min_length=2)
    verified_at: datetime
    method: Literal["independent_manual_review"] = "independent_manual_review"

    @model_validator(mode="after")
    def validate_independent_reviewers(self) -> "CleanControlVerification":
        normalized = [reviewer.strip() for reviewer in self.reviewer_ids]
        if any(not reviewer for reviewer in normalized):
            raise ValueError("clean-control reviewer IDs must not be blank")
        if len(set(normalized)) != len(normalized):
            raise ValueError("clean-control verification requires distinct reviewers")
        self.reviewer_ids = normalized
        return self


class RecoveryMutationSpec(EvalModel):
    """A controlled omission whose recovery can be scored against Ground Truth."""

    mutation_id: str
    kind: RecoveryMutationKind
    target_case_id: str
    target_test_point_ids: list[str] = Field(min_length=1)
    target_parameter_name: str | None = None
    target_assertion_id: str | None = None
    target_header_name: str | None = None
    target_match: Literal["all", "any"] = "all"
    description: str

    @model_validator(mode="after")
    def validate_mutation_target(self) -> "RecoveryMutationSpec":
        if self.kind == "remove_required_path_param" and not self.target_parameter_name:
            raise ValueError("remove_required_path_param requires target_parameter_name")
        if self.kind == "remove_auth_header" and not self.target_header_name:
            raise ValueError("remove_auth_header requires target_header_name")
        return self


class RecoveryEvalSample(EvalModel):
    """Redacted result of Reviewer -> Supplement -> Validator evaluation."""

    sample_id: str
    operation_id: str
    variant: Literal["recovery_control", "recovery_mutation"]
    original_cases: list[GeneratedCase] = Field(default_factory=list)
    mutated_cases: list[GeneratedCase] = Field(default_factory=list)
    reviewer_initial_output: GeneratedReviewerOutput | None = None
    reviewer_initial_suggested_test_point_ids: list[str] = Field(default_factory=list)
    reviewer_output: GeneratedReviewerOutput | None = None
    reviewer_suggested_test_point_ids: list[str] = Field(default_factory=list)
    supplemental_cases: list[GeneratedCase] = Field(default_factory=list)
    final_cases: list[GeneratedCase] = Field(default_factory=list)
    final_status: Literal["READY", "NEEDS_CLARIFICATION"] | None = None
    final_added_case_ids: list[str] = Field(default_factory=list)
    final_remaining_gaps: list[str] = Field(default_factory=list)
    final_assembly_errors: list[str] = Field(default_factory=list)
    mutation: RecoveryMutationSpec | None = None
    control_kind: Literal["unmutated_baseline", "verified_clean"] = "unmutated_baseline"
    control_verification: CleanControlVerification | None = None
    telemetry: list[TelemetryRecord] = Field(default_factory=list)
    metadata: dict[str, object] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_control_provenance(self) -> "RecoveryEvalSample":
        if self.mutation is not None:
            if self.control_verification is not None or self.control_kind == "verified_clean":
                raise ValueError("mutation samples cannot carry clean-control verification")
            return self
        if self.variant != "recovery_control":
            raise ValueError("samples without a mutation must use recovery_control variant")
        if self.control_kind != "verified_clean":
            if self.control_verification is not None:
                raise ValueError("baseline controls cannot carry clean-control verification")
            return self
        verification = self.control_verification
        if verification is None:
            raise ValueError("verified-clean controls require a verification record")
        if verification.operation_id != self.operation_id:
            raise ValueError("clean-control verification operation_id does not match sample")
        if not self.original_cases:
            raise ValueError("verified-clean controls require the reviewed original cases")
        fingerprint = recovery_case_set_sha256(self.original_cases)
        if verification.case_set_sha256 != fingerprint:
            raise ValueError("clean-control verification does not match the case set")
        if self.mutated_cases and recovery_case_set_sha256(self.mutated_cases) != fingerprint:
            raise ValueError("verified-clean control input differs from reviewed cases")
        return self
