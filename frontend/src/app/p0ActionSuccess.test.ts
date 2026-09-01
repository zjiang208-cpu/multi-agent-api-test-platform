import { beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../api/client";
import type {
  ApiProcessingQueue,
  FinalCaseSet,
  OperationContract,
  ParsedRequirementDocument,
  TestProject,
  WorkflowRunSnapshot,
} from "../types/api";
import { createDocumentActions } from "./documentActions";
import type { DocumentActionContext } from "./documentActions";
import { createProjectActions } from "./projectActions";
import type { ProjectActionContext } from "./projectActions";
import { createWorkflowActions } from "./workflowActions";
import type { WorkflowActionContext } from "./workflowActions";


vi.mock("../api/client", () => ({
  api: {
    createProject: vi.fn(),
    parseRequirementText: vi.fn(),
    createProcessingQueue: vi.fn(),
    startProcessingQueue: vi.fn(),
    approveCurrentRequirement: vi.fn(),
    processingQueue: vi.fn(),
    projectFinalCases: vi.fn(),
    workflowRun: vi.fn(),
  },
}));


const mockedApi = vi.mocked(api);
const setter = () => vi.fn();

const project = {
  project_id: "project-p0-success",
  name: "P0 success",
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

const document = {
  document_id: "document-p0",
  filename: "requirement.md",
  format: "md",
  detected_kind: "operation_contract",
  media_type: "text/markdown",
  content: "# Item API\nGET /items/{id}",
  char_count: 26,
  line_count: 2,
  sha256: "a".repeat(64),
  sections: [],
  warnings: [],
} as ParsedRequirementDocument;

const operation = {
  operation_id: "get-item",
  method: "GET",
  path: "/items/{id}",
  source_document_id: document.document_id,
} as OperationContract;

function queue(status: string): ApiProcessingQueue {
  return {
    run_id: "queue-p0",
    status,
    source_document_id: document.document_id,
    selected_api_ids: [operation.operation_id],
    current_index: 0,
    items: [
      {
        api_operation_id: operation.operation_id,
        workflow_id: "workflow-p0",
        status,
        current_stage: "REQUIREMENT_APPROVAL",
      },
    ],
  } as ApiProcessingQueue;
}

const workflow = {
  workflow_id: "workflow-p0",
  status: "WAITING_REQUIREMENT_APPROVAL",
  requirement: { requirement_id: "REQ-P0", version: 2 },
} as WorkflowRunSnapshot;

function workflowContext(
  overrides: Partial<WorkflowActionContext> = {},
): WorkflowActionContext {
  return {
    selectedOperationIds: [operation.operation_id],
    selectedOperation: operation,
    selectedProject: project,
    parsedDocument: document,
    completedOperationIds: new Set<string>(),
    operations: [operation],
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

describe("P0 successful frontend actions", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("creates a project and moves to its overview", async () => {
    mockedApi.createProject.mockResolvedValue(project);
    const context = {
      projects: [],
      selectedProject: null,
      projectEditor: null,
      newProjectName: " P0 success ",
      newProjectDescription: "",
      newBaseUrl: "http://127.0.0.1:18281",
      newOpenapiSource: "",
      newWorkspace: "",
      newDbEnabled: false,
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

    expect(mockedApi.createProject).toHaveBeenCalledOnce();
    expect(context.setSelectedProject).toHaveBeenCalledWith(project);
    expect(context.setPage).toHaveBeenCalledWith("overview");
    expect(context.setBusy).toHaveBeenLastCalledWith(false);
  });

  it("parses pasted content and exposes the normalized document", async () => {
    mockedApi.parseRequirementText.mockResolvedValue(document);
    const context = {
      activeFlowOperationId: null,
      selectedProject: null,
      parsedDocument: null,
      documentText: document.content,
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
    } as DocumentActionContext;

    await createDocumentActions(context).parseTextDocument();

    expect(mockedApi.parseRequirementText).toHaveBeenCalledWith(
      "pasted-requirement.md",
      document.content,
    );
    expect(context.setParsedDocument).toHaveBeenCalledWith(document);
    expect(context.setParseSuccess).toHaveBeenCalledWith(
      expect.objectContaining({ documentId: document.document_id }),
    );
    expect(context.setBusy).toHaveBeenLastCalledWith(false);
  });

  it("creates and starts a queue for the selected interface", async () => {
    const created = queue("PENDING");
    const started = queue("WAITING_REQUIREMENT_APPROVAL");
    mockedApi.createProcessingQueue.mockResolvedValue(created);
    mockedApi.startProcessingQueue.mockResolvedValue({ queue: started, workflow });
    const context = workflowContext();

    await createWorkflowActions(context).runWorkflow();

    expect(mockedApi.createProcessingQueue).toHaveBeenCalledWith(
      project.project_id,
      document.document_id,
      [operation.operation_id],
    );
    expect(mockedApi.startProcessingQueue).toHaveBeenCalledWith(
      project.project_id,
      created.run_id,
    );
    expect(context.setWorkflow).toHaveBeenCalledWith(workflow);
    expect(context.setPage).toHaveBeenCalledWith("requirements");
  });

  it("approves the requirement and restores the generated case selection", async () => {
    const waiting = queue("WAITING_REQUIREMENT_APPROVAL");
    const ready = queue("READY_FOR_EXECUTION");
    const finalCases = [
      {
        final_case_set_id: "case-set-p0",
        requirement_id: "REQ-P0",
        requirement_fingerprint: "a".repeat(64),
        api_operation_id: operation.operation_id,
        cases: [
          {
            case_id: "case-p0",
            requirement_id: "REQ-P0",
            test_point_ids: ["TP-P0"],
            title: "Get item",
            category: "positive",
            priority: "P0",
            expected_behavior: "The item is returned.",
            side_effect: false,
          },
        ],
        added_case_ids: [],
        remaining_gaps: [],
        unresolved_questions: [],
        status: "READY",
        execution_readiness: "READY",
        quality_state: "COMPLETE",
        coverage_summary: {
          executable_case_count: 1,
          covered_test_point_count: 1,
          gap_count: 0,
          unresolved_question_count: 0,
          assembly_error_count: 0,
        },
        assembly_errors: [],
      },
    ] as FinalCaseSet[];
    mockedApi.approveCurrentRequirement.mockResolvedValue({
      queue: waiting,
      workflow,
    });
    mockedApi.processingQueue.mockResolvedValue(ready);
    mockedApi.projectFinalCases.mockResolvedValue(finalCases);
    const context = workflowContext({ queue: waiting, workflow });

    await createWorkflowActions(context).approveCurrentRequirement();

    expect(mockedApi.approveCurrentRequirement).toHaveBeenCalledWith(
      project.project_id,
      waiting.run_id,
      { requirement_id: "REQ-P0", requirement_version: 2 },
    );
    expect(context.setFinalCaseSets).toHaveBeenCalledWith(finalCases);
    expect(context.setSelectedCaseIds).toHaveBeenCalledWith(["case-p0"]);
    expect(context.setPage).toHaveBeenCalledWith("cases");
  });
});
