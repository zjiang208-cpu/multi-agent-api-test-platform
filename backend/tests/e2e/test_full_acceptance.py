from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator
from uuid import uuid4

import httpx
import pytest

from app.models.cases import Assertion, RequestTemplate, TestCase as DomainTestCase
from app.models.contracts import OperationContract
from app.models.evidence import EvidenceBundle, EvidenceFact
from app.models.projects import ProjectSettings
from app.models.projects import TestProject as DomainTestProject
from app.models.projects import TestProjectCreate as DomainTestProjectCreate
from app.models.requirements import RequirementDocument, RequirementEvidenceRef
from app.models.testpoints import TestPoint as DomainTestPoint
from app.models.testpoints import TestPointCollection as DomainTestPointCollection
from app.projects.store import ProjectStore
from app.requirements.operation_store import OperationStore
from app.requirements.requirement_store import RequirementStore
from app.testpoints.store import TestPointStore as DomainTestPointStore
from app.workflow.fingerprint import requirement_fingerprint
from app.workflow.models import FinalCaseSet, WorkflowRunSnapshot
from app.workflow.store import WorkflowStore


pytestmark = pytest.mark.e2e

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
BACKEND_ROOT = REPOSITORY_ROOT / "backend"
WORKFLOW_ID = "workflow-e2e-no-llm"
FINAL_CASE_SET_ID = "final-e2e-no-llm"
CASE_FOUND_ID = "CASE-E2E-ITEM-FOUND"
CASE_MISSING_ID = "CASE-E2E-ITEM-MISSING"


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def _wait_until_healthy(base_url: str, process: subprocess.Popen[str]) -> None:
    deadline = time.monotonic() + 20
    last_error = "service did not answer"
    while time.monotonic() < deadline:
        if process.poll() is not None:
            output = process.stdout.read() if process.stdout else ""
            raise AssertionError(
                f"service exited with code {process.returncode}: {output[-4000:]}"
            )
        try:
            response = httpx.get(f"{base_url}/health", timeout=1)
            if response.status_code == 200:
                return
            last_error = f"HTTP {response.status_code}: {response.text}"
        except httpx.HTTPError as exc:
            last_error = str(exc)
        time.sleep(0.1)
    raise AssertionError(f"service did not become healthy: {last_error}")


@contextmanager
def _running_service(
    module: str,
    *,
    port: int,
    cwd: Path,
    env: dict[str, str],
) -> Iterator[subprocess.Popen[str]]:
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            module,
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--log-level",
            "warning",
        ],
        cwd=cwd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
    )
    try:
        _wait_until_healthy(f"http://127.0.0.1:{port}", process)
        yield process
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
        if process.stdout:
            process.stdout.close()


def _seed_approved_cases(data_dir: Path, sut_base_url: str) -> str:
    project = DomainTestProject.new(
        DomainTestProjectCreate(
            name=f"No-LLM black-box acceptance {uuid4().hex[:8]}",
            description="Deterministic E2E fixture for approval, execution and recovery.",
            settings=ProjectSettings(
                sut_target={
                    "base_url": sut_base_url,
                    "timeout_seconds": 5,
                    "allow_redirects": False,
                    "verify_tls": True,
                    "auth_ref": None,
                },
                llm={"enabled": False, "call_budget": 1},
            ),
        )
    )
    operation = OperationContract(
        operation_id="get-item",
        method="GET",
        path="/items/{item_id}",
        summary="Get one inventory item",
        parameters=[
            {
                "name": "item_id",
                "location": "path",
                "required": True,
                "type": "integer",
            }
        ],
        responses=[{"status_code": 200, "description": "Business result"}],
        confidence="confirmed",
    )
    evidence = EvidenceFact(
        evidence_id="EVIDENCE-E2E-CONTRACT",
        source_type="acceptance_fixture",
        reference="sample-sut:get-item",
        fact="Existing items return success=true; absent items return success=false.",
        operation_id=operation.operation_id,
    )
    requirement = RequirementDocument(
        requirement_id="REQ-E2E-GET-ITEM",
        api=operation,
        expected_behaviors=[
            "An existing item returns its identifier.",
            "An absent item returns the item-not-found business result.",
        ],
        evidence_refs=[
            RequirementEvidenceRef(
                evidence_id=evidence.evidence_id,
                source_type=evidence.source_type,
                reference=evidence.reference,
            )
        ],
    )
    test_points = DomainTestPointCollection(
        requirement_id=requirement.requirement_id,
        requirement_version=requirement.version,
        points=[
            DomainTestPoint(
                point_id="TP-E2E-ITEM-FOUND",
                requirement_id=requirement.requirement_id,
                title="Existing item",
                category="positive",
                action="Request item 1.",
                expected_result="The response identifies item 1 and reports success.",
                evidence_refs=[evidence.evidence_id],
                parameter_refs=["item_id"],
            ),
            DomainTestPoint(
                point_id="TP-E2E-ITEM-MISSING",
                requirement_id=requirement.requirement_id,
                title="Missing item",
                category="negative",
                action="Request an item identifier that does not exist.",
                expected_result="The response reports item not found.",
                evidence_refs=[evidence.evidence_id],
                parameter_refs=["item_id"],
            ),
        ],
    )
    found_case = DomainTestCase(
        case_id=CASE_FOUND_ID,
        requirement_id=requirement.requirement_id,
        test_point_ids=["TP-E2E-ITEM-FOUND"],
        title="Read an existing item",
        category="positive",
        priority="high",
        steps=["Send GET /items/1."],
        expected_behavior="HTTP 200, success=true and data.id=1.",
        request=RequestTemplate(
            method="GET",
            path="/items/{item_id}",
            path_params={"item_id": 1},
        ),
        assertions=[
            Assertion(
                assertion_id="ASSERT-E2E-FOUND-STATUS",
                type="status_code",
                expected=200,
                evidence_refs=[evidence.evidence_id],
            ),
            Assertion(
                assertion_id="ASSERT-E2E-FOUND-SUCCESS",
                type="json_value",
                path="$.success",
                expected=True,
                evidence_refs=[evidence.evidence_id],
            ),
            Assertion(
                assertion_id="ASSERT-E2E-FOUND-ID",
                type="json_value",
                path="$.data.id",
                expected=1,
                evidence_refs=[evidence.evidence_id],
            ),
        ],
        evidence_refs=[evidence.evidence_id],
    )
    missing_case = DomainTestCase(
        case_id=CASE_MISSING_ID,
        requirement_id=requirement.requirement_id,
        test_point_ids=["TP-E2E-ITEM-MISSING"],
        title="Read an absent item",
        category="negative",
        priority="high",
        steps=["Send GET /items/999999."],
        expected_behavior="HTTP 200, success=false and errorMsg=item not found.",
        request=RequestTemplate(
            method="GET",
            path="/items/{item_id}",
            path_params={"item_id": 999999},
        ),
        assertions=[
            Assertion(
                assertion_id="ASSERT-E2E-MISSING-STATUS",
                type="status_code",
                expected=200,
                evidence_refs=[evidence.evidence_id],
            ),
            Assertion(
                assertion_id="ASSERT-E2E-MISSING-SUCCESS",
                type="json_value",
                path="$.success",
                expected=False,
                evidence_refs=[evidence.evidence_id],
            ),
            Assertion(
                assertion_id="ASSERT-E2E-MISSING-MESSAGE",
                type="json_value",
                path="$.errorMsg",
                expected="item not found",
                evidence_refs=[evidence.evidence_id],
            ),
        ],
        evidence_refs=[evidence.evidence_id],
    )
    fingerprint = requirement_fingerprint(requirement)
    final_cases = FinalCaseSet(
        final_case_set_id=FINAL_CASE_SET_ID,
        requirement_id=requirement.requirement_id,
        requirement_fingerprint=fingerprint,
        api_operation_id=operation.operation_id,
        cases=[found_case, missing_case],
        status="READY",
    )
    workflow = WorkflowRunSnapshot(
        workflow_id=WORKFLOW_ID,
        project_id=project.project_id,
        operation_id=operation.operation_id,
        status="FINAL_CASES_READY",
        requirement=requirement,
        evidence=EvidenceBundle(operation_id=operation.operation_id, facts=[evidence]),
        test_points=test_points,
        final_cases=final_cases,
        metadata={"fixture": "deterministic_no_llm"},
    )

    ProjectStore(data_dir).save(project)
    OperationStore(data_dir, project.project_id).save_many([operation])
    RequirementStore(data_dir, project.project_id).save(requirement)
    DomainTestPointStore(data_dir, project.project_id).save(test_points)
    workflow_store = WorkflowStore(data_dir, project.project_id)
    workflow_store.save_run(workflow)
    workflow_store.save_final_cases(final_cases)
    return project.project_id


def _child_environment(data_dir: Path) -> dict[str, str]:
    env = os.environ.copy()
    env["AI_TEST_DATA_DIR"] = str(data_dir)
    env["AI_TEST_LLM_ENABLED"] = "false"
    env["PYTHONUNBUFFERED"] = "1"
    for secret_name in ("DEEPSEEK_API_KEY", "OPENAI_API_KEY"):
        env.pop(secret_name, None)
    return env


def test_human_gate_execution_report_and_restart_recovery(tmp_path: Path) -> None:
    sut_port = _free_port()
    api_port = _free_port()
    sut_base_url = f"http://127.0.0.1:{sut_port}"
    api_base_url = f"http://127.0.0.1:{api_port}"
    data_dir = tmp_path / "durable-data"
    project_id = _seed_approved_cases(data_dir, sut_base_url)
    child_env = _child_environment(data_dir)

    with _running_service(
        "examples.sample_sut.main:app",
        port=sut_port,
        cwd=REPOSITORY_ROOT,
        env=child_env,
    ):
        with _running_service(
            "app.main:app",
            port=api_port,
            cwd=BACKEND_ROOT,
            env=child_env,
        ):
            with httpx.Client(base_url=api_base_url, timeout=20) as client:
                workflow = client.get(
                    f"/api/projects/{project_id}/workflows/{WORKFLOW_ID}"
                )
                assert workflow.status_code == 200, workflow.text
                assert workflow.json()["metadata"]["fixture"] == "deterministic_no_llm"

                approval_response = client.post(
                    f"/api/projects/{project_id}/workflows/{WORKFLOW_ID}/approve",
                    json={
                        "final_case_set_id": FINAL_CASE_SET_ID,
                        "target_environment": "local-e2e",
                        "base_url": sut_base_url,
                        "case_ids": [CASE_FOUND_ID, CASE_MISSING_ID],
                        "case_count": 2,
                        "side_effect_case_ids": [],
                        "side_effects_confirmed": False,
                        "auto_regression_allowed": True,
                    },
                )
                assert approval_response.status_code == 200, approval_response.text
                approval = approval_response.json()
                assert approval["status"] == "APPROVED"

                execution_response = client.post(
                    f"/api/projects/{project_id}/runs/execute",
                    json={"approval_id": approval["approval_id"]},
                )
                assert execution_response.status_code == 200, execution_response.text
                execution = execution_response.json()
                run = execution["run"]
                report = execution["report"]

                assert run["passed_count"] == 2
                assert run["failed_count"] == 0
                assert run["error_count"] == 0
                assert {item["case_id"] for item in run["results"]} == {
                    CASE_FOUND_ID,
                    CASE_MISSING_ID,
                }
                assert all(item["status"] == "passed" for item in run["results"])
                assert all(
                    assertion["passed"]
                    for item in run["results"]
                    for assertion in item["assertion_results"]
                )
                assert report["status"] == "passed"
                assert report["total_cases"] == 2
                assert report["assertion_total"] == 6
                assert report["assertion_failures"] == 0
                assert report["attempt_total"] == 2
                assert report["retried_case_count"] == 0
                assert report["retry_attempt_count"] == 0
                assert report["error_categories"] == {}
                assert report["traceability"] == {
                    "cases": 2,
                    "execution_results": 2,
                    "assertions": 6,
                }
                assert report["by_api"]["get-item"] == {
                    "total": 2,
                    "passed": 2,
                    "failed": 0,
                    "error": 0,
                }

                run_id = run["run_id"]
                report_id = report["report_id"]
                approval_id = approval["approval_id"]

                auto_regression_response = client.post(
                    f"/api/projects/{project_id}/runs/auto-regress",
                    json={"approval_id": approval_id},
                )
                assert auto_regression_response.status_code == 200, (
                    auto_regression_response.text
                )
                auto_regression = auto_regression_response.json()
                auto_run_id = auto_regression["run"]["run_id"]
                auto_report_id = auto_regression["report"]["report_id"]
                assert auto_run_id != run_id
                assert auto_report_id != report_id

                comparison_response = client.post(
                    f"/api/projects/{project_id}/reports/compare",
                    json={
                        "baseline_report_id": report_id,
                        "current_report_id": auto_report_id,
                    },
                )
                assert comparison_response.status_code == 200, comparison_response.text
                comparison = comparison_response.json()
                assert comparison["baseline_status"] == "passed"
                assert comparison["current_status"] == "passed"
                assert comparison["total_cases_delta"] == 0
                assert comparison["assertion_failures_delta"] == 0
                assert comparison["newly_non_passing_case_ids"] == []
                assert comparison["recovered_case_ids"] == []
                assert comparison["by_api"]["get-item"] == {
                    "total": 0,
                    "passed": 0,
                    "failed": 0,
                    "error": 0,
                }

        with _running_service(
            "app.main:app",
            port=api_port,
            cwd=BACKEND_ROOT,
            env=child_env,
        ):
            with httpx.Client(base_url=api_base_url, timeout=20) as client:
                persisted_run = client.get(
                    f"/api/projects/{project_id}/runs/{run_id}"
                )
                assert persisted_run.status_code == 200, persisted_run.text
                assert persisted_run.json()["run_id"] == run_id
                assert persisted_run.json()["passed_count"] == 2

                persisted_report = client.get(
                    f"/api/projects/{project_id}/reports/{report_id}"
                )
                assert persisted_report.status_code == 200, persisted_report.text
                assert persisted_report.json()["report_id"] == report_id
                assert persisted_report.json()["assertion_failures"] == 0
                persisted_auto_report = client.get(
                    f"/api/projects/{project_id}/reports/{auto_report_id}"
                )
                assert persisted_auto_report.status_code == 200, (
                    persisted_auto_report.text
                )
                assert persisted_auto_report.json()["report_id"] == auto_report_id


                listed_reports = client.get(f"/api/projects/{project_id}/reports")
                assert listed_reports.status_code == 200, listed_reports.text
                assert {item["report_id"] for item in listed_reports.json()} == {
                    report_id,
                    auto_report_id,
                }

                replay = client.post(
                    f"/api/projects/{project_id}/runs/execute",
                    json={"approval_id": approval_id},
                )
                assert replay.status_code == 200, replay.text
                assert replay.json()["run"]["run_id"] == run_id
                assert replay.json()["report"]["report_id"] == report_id
