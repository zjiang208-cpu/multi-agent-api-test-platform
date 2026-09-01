import { beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../api/client";
import type { BatchExecutionApproval, BatchExecutionResponse, TestCase, TestProject } from "../types/api";
import { createCaseSelectionActions } from "./caseSelectionActions";
import type { CaseSelectionActionContext } from "./caseSelectionActions";
import { createDocumentActions } from "./documentActions";
import type { DocumentActionContext } from "./documentActions";
import { createExecutionActions } from "./executionActions";
import type { ExecutionActionContext } from "./executionActions";
import { createProjectActions } from "./projectActions";
import type { ProjectActionContext } from "./projectActions";
import { createWorkflowActions } from "./workflowActions";
import type { WorkflowActionContext } from "./workflowActions";

vi.mock("../api/client", () => ({
  api: {
    approveProjectExecution: vi.fn(),
    executeBatch: vi.fn(),
    autoRegressBatch: vi.fn(),
    parseRequirementText: vi.fn(),
    createProject: vi.fn(),
    processingQueue: vi.fn(),
  },
}));

const mockedApi = vi.mocked(api);
const setter = () => vi.fn();

const project = {
  project_id: "project-p0",
  name: "P0 project",
  description: "",
  settings: {
    openapi_sources: [],
    source_workspace: null,
    sut_target: {
      base_url: "http://127.0.0.1:18281",
      timeout_seconds: 10,
      allow_redirects: false,
      verify_tls: false,
      auth_ref: null,
    },
    auth_provider: {
      enabled: false,
      kind: "http",
      token_ttl_seconds: 1800,
      login: null,
      extract: { source: "json", path: "$.data" },
      inject: { location: "header", name: "Authorization", prefix: "Bearer" },
    },
    database: { enabled: false, readonly: true, allowed_tables: [] },
    llm: { enabled: false, provider: "openai_compatible", call_budget: 20 },
  },
  created_at: "2026-08-30T00:00:00Z",
  updated_at: "2026-08-30T00:00:00Z",
} as TestProject;

function documentContext(overrides: Partial<DocumentActionContext> = {}): DocumentActionContext {
  return {
    activeFlowOperationId: null,
    selectedProject: project,
    parsedDocument: null,
    documentText: "",
    setParsedDocument: setter(),
    setRequirementDocuments: setter(),
    setDocumentText: setter(),
    setDocumentName: setter(),
    setDocumentError: setter(),
    setOperations: setter(),
    setSelectedOperation: setter(),
    setSelectedOperationIds: setter(),
    setQueue: setter(),
    setWorkflow: setter(),
    setApproval: setter(),
    setBatchApproval: setter(),
    setFinalCaseSets: setter(),
    setExecution: setter(),
    setSelectedCaseIds: setter(),
    setStartingWorkflow: setter(),
    setBusy: setter(),
    setMessage: setter(),
    setPage: setter(),
    setParseSuccess: setter(),
    ...overrides,
  } as DocumentActionContext;
}

function workflowContext(overrides: Partial<WorkflowActionContext> = {}): WorkflowActionContext {
  return {
    selectedOperationIds: [],
    selectedOperation: null,
    selectedProject: null,
    parsedDocument: null,
    completedOperationIds: new Set<string>(),
    operations: [],
    workflow: null,
    queue: null,
    rememberRequirementDocument: vi.fn(),
    setBusy: setter(),
    setStartingWorkflow: setter(),
    setMessage: setter(),
    setWorkflow: setter(),
    setApproval: setter(),
    setBatchApproval: setter(),
    setExecution: setter(),
    setQueue: setter(),
    setPage: setter(),
    setSelectedOperation: setter(),
    setSelectedOperationIds: setter(),
    setDocumentText: setter(),
    setOperations: setter(),
    setFinalCaseSets: setter(),
    setSelectedCaseIds: setter(),
    ...overrides,
  } as WorkflowActionContext;
}

describe("P0 frontend core flows", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("blocks empty documents and active workflows before calling the API", async () => {
    const emptyContext = documentContext();
    await createDocumentActions(emptyContext).parseTextDocument();
    expect(emptyContext.setDocumentError).toHaveBeenCalledWith("请先粘贴需求文档内容。");

    const activeContext = documentContext({
      activeFlowOperationId: "operation-active",
      documentText: "GET /items",
    });
    await createDocumentActions(activeContext).parseTextDocument();
    expect(activeContext.setMessage).toHaveBeenCalledWith("请先完成当前接口的用例生成，再上传新的需求文档。");
    expect(mockedApi.parseRequirementText).not.toHaveBeenCalled();
  });

  it("keeps workflow preconditions explicit before queue creation", async () => {
    const noProject = workflowContext();
    await createWorkflowActions(noProject).runWorkflow();
    expect(noProject.setMessage).toHaveBeenCalledWith("请先选择项目，再启动顺序分析。");

    const noDocument = workflowContext({
      selectedProject: project,
      selectedOperationIds: ["operation-1"],
    });
    await createWorkflowActions(noDocument).runWorkflow();
    expect(noDocument.setMessage).toHaveBeenCalledWith("请先在“需求文档”页面完成解析，当前页面不会自动跳转。");
  });

  it("validates project database evidence settings before creation", async () => {
    const context = {
      projects: [],
      selectedProject: null,
      projectEditor: null,
      newProjectName: "P0 project",
      newProjectDescription: "",
      newBaseUrl: "http://127.0.0.1:18281",
      newOpenapiSource: "",
      newWorkspace: "",
      newDbEnabled: true,
      newDbDialect: "mysql",
      newDbRef: "",
      newDbSchema: "",
      newDbTables: "",
      setProjects: setter(),
      setSelectedProject: setter(),
      setShowCreateForm: setter(),
      setPage: setter(),
      setMessage: setter(),
      setBusy: setter(),
      setSaveSuccess: setter(),
      setBaseUrl: setter(),
      setOperations: setter(),
    } as ProjectActionContext;

    await createProjectActions(context).createProject();

    expect(context.setMessage).toHaveBeenCalledWith("启用数据库证据时，必须填写数据库连接引用和允许读取的表名。");
    expect(mockedApi.createProject).not.toHaveBeenCalled();
  });

  it("resets stale approvals and side-effect confirmation when case selection changes", () => {
    let selectedIds = ["case-1"];
    const cases = [{ case_id: "case-1" }, { case_id: "case-2" }] as TestCase[];
    const context = {
      allFinalCases: cases,
      setSelectedCaseIds: vi.fn((update: (current: string[]) => string[]) => {
        selectedIds = update(selectedIds);
      }),
      setBatchApproval: setter(),
      setExecution: setter(),
      setSelectedResult: setter(),
      setSideEffectsConfirmed: setter(),
    } as unknown as CaseSelectionActionContext;

    createCaseSelectionActions(context).toggleCase("case-2");

    expect(selectedIds).toEqual(["case-1", "case-2"]);
    expect(context.setBatchApproval).toHaveBeenCalledWith(null);
    expect(context.setExecution).toHaveBeenCalledWith(null);
    expect(context.setSelectedResult).toHaveBeenCalledWith(null);
    expect(context.setSideEffectsConfirmed).toHaveBeenCalledWith(false);
  });

  it("sends the frozen Human Gate selection and moves to execution", async () => {
    const approval = { approval_id: "approval-p0", selected_case_count: 2 } as BatchExecutionApproval;
    mockedApi.approveProjectExecution.mockResolvedValue(approval);
    const context = {
      selectedProject: project,
      selectedCaseIds: ["case-1", "case-2"],
      targetEnvironment: "local",
      baseUrl: "http://127.0.0.1:18281",
      sideEffectCaseIds: ["case-2"],
      sideEffectsConfirmed: true,
      batchApproval: null,
      execution: null,
      allFinalCases: [],
      setBusy: setter(),
      setBatchApproval: setter(),
      setExecution: setter(),
      setPage: setter(),
      setMessage: setter(),
    } as ExecutionActionContext;

    await createExecutionActions(context).approveForExecution();

    expect(mockedApi.approveProjectExecution).toHaveBeenCalledWith("project-p0", {
      target_environment: "local",
      base_url: "http://127.0.0.1:18281",
      case_ids: ["case-1", "case-2"],
      case_count: 2,
      side_effect_case_ids: ["case-2"],
      side_effects_confirmed: true,
      partial_coverage_confirmed: false,
      auto_regression_allowed: true,
    });
    expect(context.setBatchApproval).toHaveBeenCalledWith(approval);
    expect(context.setPage).toHaveBeenCalledWith("execution");
    expect(context.setBusy).toHaveBeenLastCalledWith(false);
  });

  it("clears a consumed approval and exposes deterministic execution totals", async () => {
    const approval = { approval_id: "approval-p0" } as BatchExecutionApproval;
    const execution = { run: { passed_count: 3, failed_count: 1, error_count: 1 } } as BatchExecutionResponse;
    mockedApi.executeBatch.mockResolvedValue(execution);
    const context = {
      selectedProject: project,
      selectedCaseIds: ["case-1"],
      targetEnvironment: "local",
      baseUrl: "http://127.0.0.1:18281",
      sideEffectCaseIds: [],
      sideEffectsConfirmed: false,
      batchApproval: approval,
      execution: null,
      allFinalCases: [],
      setBusy: setter(),
      setBatchApproval: setter(),
      setExecution: setter(),
      setPage: setter(),
      setMessage: setter(),
    } as ExecutionActionContext;

    await createExecutionActions(context).executeApproved();

    expect(mockedApi.executeBatch).toHaveBeenCalledWith("project-p0", "approval-p0");
    expect(context.setBatchApproval).toHaveBeenCalledWith(null);
    expect(context.setExecution).toHaveBeenCalledWith(execution);
    expect(context.setPage).toHaveBeenCalledWith("reports");
    expect(context.setMessage).toHaveBeenCalledWith("执行完成：3 条 PASS，1 条 FAIL，1 条错误。");
  });
});
