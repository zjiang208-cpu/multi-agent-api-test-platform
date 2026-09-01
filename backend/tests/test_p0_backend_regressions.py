from __future__ import annotations

from pathlib import Path

import pytest

from app.cases.validator import validate_case
from app.core.config import AppSettings
from app.core.errors import WorkflowRunError
from app.models.cases import Assertion, TestCase as CaseModel
from app.models.contracts import OperationContract
from app.workflow.fingerprint import requirement_fingerprint
from app.workflow.models import WorkflowRunSnapshot
from app.workflow.service import WorkflowService
from app.workflow.store import WorkflowStore
from tests.test_workflow import _build_workflow


def _waiting_for_requirement_approval(tmp_path: Path):
    workflow, project_id, operation, _ = _build_workflow(tmp_path)
    state = workflow.invoke_nlu(
        {
            "workflow_id": "workflow-p0-approval",
            "project_id": project_id,
            "operation_id": operation.operation_id,
            "input_document_id": "document-p0",
            "input_document": "GET /items/{id}",
            "events": [],
            "errors": [],
        }
    )
    snapshot = WorkflowRunSnapshot(
        workflow_id="workflow-p0-approval",
        project_id=project_id,
        operation_id=operation.operation_id,
        source_document_id="document-p0",
        status=state["status"],
        requirement=state["requirement"],
        evidence=state["evidence"],
        test_points=state["test_points"],
        events=state["events"],
        errors=state["errors"],
    )
    store = WorkflowStore(tmp_path, project_id)
    store.save_run(snapshot)
    service = WorkflowService(
        workflow.project_service,
        tmp_path,
        AppSettings(data_dir=tmp_path),
    )
    return service, store, snapshot


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"requirement_id": "REQ-OTHER"}, "does not match"),
        ({"requirement_version": 999}, "version changed"),
        ({"requirement_fingerprint_value": "0" * 64}, "fingerprint does not match"),
    ],
)
def test_o2_requirement_gate_rejects_stale_or_mismatched_approval(
    tmp_path: Path,
    overrides: dict[str, object],
    message: str,
):
    service, store, snapshot = _waiting_for_requirement_approval(tmp_path)
    requirement = snapshot.requirement
    assert requirement is not None
    payload: dict[str, object] = {
        "requirement_id": requirement.requirement_id,
        "requirement_version": requirement.version,
        "requirement_fingerprint_value": requirement_fingerprint(requirement),
    }
    payload.update(overrides)

    with pytest.raises(WorkflowRunError, match=message):
        service.approve_requirement(
            snapshot.project_id,
            snapshot.workflow_id,
            **payload,
        )

    restored = store.get_run(snapshot.workflow_id)
    assert restored.status == "WAITING_REQUIREMENT_APPROVAL"
    assert restored.requirement_approval is None


def test_o2_requirement_gate_is_single_use(tmp_path: Path):
    service, store, snapshot = _waiting_for_requirement_approval(tmp_path)
    requirement = snapshot.requirement
    assert requirement is not None
    payload = {
        "requirement_id": requirement.requirement_id,
        "requirement_version": requirement.version,
        "requirement_fingerprint_value": requirement_fingerprint(requirement),
    }

    service.approve_requirement(snapshot.project_id, snapshot.workflow_id, **payload)

    with pytest.raises(WorkflowRunError, match="only a workflow waiting"):
        service.approve_requirement(snapshot.project_id, snapshot.workflow_id, **payload)
    assert store.get_run(snapshot.workflow_id).status == "DESIGNING"


def test_o2_designer_cannot_continue_after_approved_requirement_changes(tmp_path: Path):
    service, store, snapshot = _waiting_for_requirement_approval(tmp_path)
    requirement = snapshot.requirement
    assert requirement is not None
    service.approve_requirement(
        snapshot.project_id,
        snapshot.workflow_id,
        requirement_id=requirement.requirement_id,
        requirement_version=requirement.version,
        requirement_fingerprint_value=requirement_fingerprint(requirement),
    )
    approved = store.get_run(snapshot.workflow_id)
    assert approved.requirement is not None
    changed_requirement = approved.requirement.model_copy(
        update={"business_rules": [*approved.requirement.business_rules, "changed after approval"]}
    )
    store.save_run(approved.model_copy(update={"requirement": changed_requirement}))

    with pytest.raises(WorkflowRunError, match="Requirement changed after approval"):
        service.continue_after_requirement_approval(snapshot.project_id, snapshot.workflow_id)


def test_o2_case_validator_reports_all_required_parameter_locations_and_placeholders():
    operation = OperationContract(
        operation_id="update-item",
        method="POST",
        path="/items/{item_id}",
        parameters=[
            {"name": "item_id", "location": "path", "required": True},
            {"name": "locale", "location": "query", "required": True},
            {"name": "X-Tenant", "location": "header", "required": True},
        ],
        responses=[{"status_code": 200}],
    )
    case = CaseModel(
        case_id="CASE-P0-VALIDATION",
        requirement_id="REQ-P0",
        test_point_ids=["TP-P0"],
        title="Update item with incomplete inputs",
        category="negative",
        steps=["Send request"],
        expected_behavior="Validation errors are explicit.",
        request={
            "method": "POST",
            "path": "/items/{item_id}",
            "path_params": {},
            "query_params": {"trace": "{{runtime_value}}"},
            "body": {"name": "$UNRESOLVED[item-name]"},
        },
        assertions=[
            Assertion(
                assertion_id="ASSERT-P0",
                type="status_code",
                expected=200,
                evidence_refs=["E-P0"],
            )
        ],
        evidence_refs=["E-P0"],
        side_effect=True,
        side_effect_note="Updates an item.",
    )

    errors = validate_case(
        case,
        known_test_points={"TP-P0"},
        known_evidence={"E-P0"},
        operation=operation,
    )

    assert "missing path parameters: ['item_id']" in errors
    assert "missing required path parameter: item_id" in errors
    assert "missing required query parameter: locale" in errors
    assert "missing required header parameter: X-Tenant" in errors
    assert "query parameters contain unresolved placeholders" in errors
    assert "request body contains unresolved placeholders" in errors
