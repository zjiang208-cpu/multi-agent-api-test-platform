from types import SimpleNamespace

import httpx
import pytest
from pydantic import BaseModel

from app.cases.contract_review import markdown_response_paths, path_audit, readback_plan
from app.models.cases import TestCase
from app.models.contracts import OperationContract
from app.observability.models import CorrelationContext, WorkflowObservation
from app.observability.service import ObservabilityStore
from app.providers.llm import OpenAICompatibleProvider, ProviderError
from app.workflow.agents import LlmTelemetry, provider_agent
from app.workflow.service import WorkflowService
from evals.graders.telemetry import telemetry_from_metadata, aggregate_telemetry


class Reply(BaseModel):
    value: int


def provider(monkeypatch, replies):
    monkeypatch.setenv("TEST_ONLY_LLM_KEY", "sk-test-secret")

    def post(url, **kwargs):
        response = next(replies)
        if isinstance(response, Exception):
            raise response
        return httpx.Response(200, request=httpx.Request("POST", url), json=response)

    monkeypatch.setattr(httpx, "post", post)
    return OpenAICompatibleProvider(base_url="https://example.invalid", model="flash-alias",
                                    api_key_ref="env:TEST_ONLY_LLM_KEY")


def message(**fields):
    return {"choices": [{"message": {"content": '{"value":7}'}}], **fields}


def test_record_identity_across_retry_resume_and_export(monkeypatch, tmp_path):
    llm = provider(monkeypatch, iter([
        httpx.ReadTimeout("timeout"),
        message(model="flash-2026", model_version="2026.12", system_fingerprint="fp_A"),
        message(model="flash-alias"),
    ]))
    telemetry = LlmTelemetry()
    stage = "reviewer_evidence_repair"
    agent = provider_agent(llm, system_prompt="test", response_model=Reply, max_attempts=2,
                           telemetry=telemetry, stage=stage)
    assert agent.invoke({}).value == 7
    assert telemetry.records[0].requested_model == "flash-alias"
    assert telemetry.records[0].response_model is None
    obs = telemetry.snapshot(CorrelationContext(correlation_id="c", project_id="p", workflow_id="w"),
                             prompt_version="v", timeline=[])
    store = ObservabilityStore(tmp_path, "p")
    assert store.save_best_effort(obs)
    assert store.list()[0].model_calls[1].model_version == "2026.12"
    assert WorkflowObservation.model_validate(obs.model_dump(exclude={"model_calls"})).model_calls == []
    resumed = LlmTelemetry()
    provider_agent(llm, system_prompt="test", response_model=Reply, telemetry=resumed, stage=stage).invoke({})
    merged = WorkflowService._append_telemetry(telemetry.metadata(), SimpleNamespace(telemetry=resumed))
    records = telemetry_from_metadata(merged)
    assert len(records) == 3
    assert records[1].response_model == "flash-2026"
    assert records[2].response_model == "flash-alias"
    assert records[2].model_version is None and records[2].system_fingerprint is None
    assert aggregate_telemetry(records)["by_stage"][stage]["model_calls"][1]["system_fingerprint"] == "fp_A"
    assert "sk-test-secret" not in str(merged)


def test_malformed_and_timeout_do_not_reuse_prior_version(monkeypatch):
    llm = provider(monkeypatch, iter([message(model_version="v1"),
        {"model":"returned","model_version":"secret=private","system_fingerprint":"sk-private"},
        httpx.ReadTimeout("timeout")]))
    def call():
        llm.complete(system="test", user="test", response_model=Reply)
    call()
    with pytest.raises(ProviderError) as malformed:
        call()
    assert malformed.value.call_info.response_model == "returned"
    assert malformed.value.call_info.model_version is None
    assert malformed.value.call_info.system_fingerprint is None
    with pytest.raises(ProviderError):
        call()
    assert llm.last_call_info.response_model is None


def operation(method, path, schema=None, session="a"):
    return OperationContract(operation_id=method+path, method=method, path=path,
                             runtime_session_id=session, responses=[{"status_code":200, "schema":schema}])


def test_closed_open_multiple_and_negative_paths():
    case = TestCase(case_id="c", requirement_id="r", title="name", category="positive", steps=["read"],
        expected_behavior="match", request={"method":"GET","path":"/books"},
        assertions=[dict(assertion_id="s",type="status_code",expected=200),
                    dict(assertion_id="a",type="json_value",path="$.data.author.name",expected="a"),
                    dict(assertion_id="b",type="json_exists",path="$.data.internal",expected=False)])
    schema = {"properties":{"data":{"type":"object","properties":{"name":{"type":"string"}},
                                     "additionalProperties":False}}}
    op = operation("GET","/books",schema)
    assert path_audit(case, op)[0] == {"a"}
    op.responses.extend(operation("GET","/books").responses)
    assert path_audit(case, op)==(set(),[])
    hints = markdown_response_paths(["## 成功响应数据","| 字段 | 类型 |","| name | String |",
                                     "## 请求参数","| unrelated | int |"])
    assert hints == ["$.data.name"]
    op.contract_metadata["response_field_hints"] = hints
    blocked, notes = path_audit(case, op)
    assert not blocked and len(notes)==1 and "$.data.name" in notes[0]


def test_readback_is_limited_to_current_resource_and_session():
    write = operation("POST","/books")
    items = [operation("GET","/books/list"),operation("GET","/bookstore/list"),
             operation("GET","/books/{id}"),operation("GET","/books",session="b")]
    plans = readback_plan(write,items)
    assert len(plans)==1 and "GET /books/list" in plans[0]
    assert not readback_plan(items[0],items)
