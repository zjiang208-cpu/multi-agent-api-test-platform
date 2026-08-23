import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../api/client";
import type {
  BatchExecutionResponse,
  ExecutionResult,
  ReportComparison,
  ReportSnapshot,
} from "../types/api";
import { ReportsPage } from "./ReportsPage";

vi.mock("../api/client", () => ({
  api: {
    reports: vi.fn(),
    run: vi.fn(),
    compareReports: vi.fn(),
  },
}));

const mockedApi = vi.mocked(api);

const currentResult: ExecutionResult = {
  result_id: "result-current",
  case_id: "case-login",
  case_title: "登录成功后返回令牌",
  requirement_id: "requirement-login",
  api_operation_id: "operation-login",
  status: "passed",
  method: "POST",
  url: "http://127.0.0.1:9000/login",
  status_code: 200,
  response_headers: {},
  response_body: { token: "masked" },
  duration_ms: 36,
  assertion_results: [{
    assertion_id: "assert-status",
    type: "status_code",
    passed: true,
    message: "状态码符合预期",
    expected: 200,
    actual: 200,
  }],
  attempts: [
    {
      attempt_number: 1,
      trigger: "initial",
      outcome: "timeout",
      retryable: true,
      duration_ms: 20,
      error_message: "请求超时",
      started_at: "2026-08-23T01:00:00Z",
    },
    {
      attempt_number: 2,
      trigger: "retry",
      outcome: "response",
      retryable: false,
      status_code: 200,
      duration_ms: 16,
      started_at: "2026-08-23T01:00:01Z",
    },
  ],
  started_at: "2026-08-23T01:00:00Z",
};

const baselineResult: ExecutionResult = {
  ...currentResult,
  result_id: "result-baseline",
  status: "failed",
  status_code: 500,
  assertion_results: [{
    assertion_id: "assert-status",
    type: "status_code",
    passed: false,
    message: "期望 200，实际 500",
    expected: 200,
    actual: 500,
  }],
  attempts: [{
    attempt_number: 1,
    trigger: "initial",
    outcome: "response",
    retryable: false,
    status_code: 500,
    duration_ms: 18,
    started_at: "2026-08-22T01:00:00Z",
  }],
  error_category: "unexpected_server_error",
  error_message: "服务返回未预期的 500",
  started_at: "2026-08-22T01:00:00Z",
};

const currentReport: ReportSnapshot = {
  report_id: "report-current",
  run_id: "run-current",
  project_id: "project-1",
  requirement_id: "batch",
  status: "passed",
  total_cases: 1,
  passed_cases: 1,
  failed_cases: 0,
  error_cases: 0,
  assertion_total: 1,
  assertion_failures: 0,
  attempt_total: 2,
  retried_case_count: 1,
  retry_attempt_count: 1,
  error_categories: { timeout: 1 },
  traceability: {},
  failure_case_ids: [],
  by_api: { "operation-login": { total: 1, passed: 1, failed: 0, error: 0 } },
  generated_at: "2026-08-23T01:01:00Z",
};

const baselineReport: ReportSnapshot = {
  ...currentReport,
  report_id: "report-baseline",
  run_id: "run-baseline",
  status: "failed",
  passed_cases: 0,
  failed_cases: 1,
  attempt_total: 1,
  retried_case_count: 0,
  retry_attempt_count: 0,
  error_categories: { unexpected_server_error: 1 },
  failure_case_ids: ["case-login"],
  by_api: { "operation-login": { total: 1, passed: 0, failed: 1, error: 0 } },
  generated_at: "2026-08-22T01:01:00Z",
};

const olderReport: ReportSnapshot = {
  ...baselineReport,
  report_id: "report-older",
  run_id: "run-older",
  generated_at: "2026-08-21T01:01:00Z",
};

const currentExecution: BatchExecutionResponse = {
  report: currentReport,
  run: {
    run_id: "run-current",
    project_id: "project-1",
    requirement_id: "batch",
    target_environment: "test",
    results: [currentResult],
    passed_count: 1,
    failed_count: 0,
    error_count: 0,
  },
};

const comparison: ReportComparison = {
  baseline_report_id: "report-baseline",
  current_report_id: "report-current",
  project_id: "project-1",
  baseline_status: "failed",
  current_status: "passed",
  total_cases_delta: 0,
  passed_cases_delta: 1,
  failed_cases_delta: -1,
  error_cases_delta: 0,
  assertion_failures_delta: -1,
  retry_attempts_delta: 1,
  newly_non_passing_case_ids: [],
  recovered_case_ids: ["case-login"],
  still_non_passing_case_ids: [],
  by_api: { "operation-login": { total: 0, passed: 1, failed: -1, error: 0 } },
  generated_at: "2026-08-23T01:02:00Z",
};

function installHandlers() {
  mockedApi.reports.mockResolvedValue([currentReport, baselineReport]);
  mockedApi.run.mockResolvedValue({
    ...currentExecution.run,
    run_id: "run-baseline",
    results: [baselineResult],
    passed_count: 0,
    failed_count: 1,
  });
  mockedApi.compareReports.mockResolvedValue(comparison);
}

function ReportHarness({ projectId = "project-1", execution = currentExecution }: { projectId?: string; execution?: BatchExecutionResponse | null } = {}) {
  const [selectedResult, setSelectedResult] = useState<ExecutionResult | null>(null);
  return <ReportsPage
    projectId={projectId}
    execution={execution}
    allFinalCases={[]}
    operations={[]}
    selectedResult={selectedResult}
    onSelectResult={setSelectedResult}
    onClearResult={() => setSelectedResult(null)}
    onNavigate={vi.fn()}
    onExportReportHtml={vi.fn()}
  />;
}

describe("ReportsPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("展示报告历史、重试统计和 HTTP 尝试时间线", async () => {
    installHandlers();
    const user = userEvent.setup();
    render(<ReportHarness />);

    expect(await screen.findByText("2 份报告")).toBeInTheDocument();
    expect(screen.getByText("1 次额外尝试")).toBeInTheDocument();
    expect(screen.getByText("timeout")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "查看详情" }));
    const dialog = screen.getByRole("dialog", { name: "断言与请求尝试" });
    expect(within(dialog).getByText("HTTP 尝试时间线")).toBeInTheDocument();
    expect(within(dialog).getByText(/自动重试/)).toBeInTheDocument();
    expect(within(dialog).getAllByText("请求超时")).toHaveLength(2);
  });

  it("调用后端报告对比并展示恢复用例", async () => {
    installHandlers();
    const user = userEvent.setup();
    render(<ReportHarness />);

    await screen.findByText("2 份报告");
    await user.click(screen.getByRole("button", { name: "开始对比" }));

    const recovered = await screen.findByText("已恢复");
    const group = recovered.parentElement;
    expect(group).not.toBeNull();
    expect(within(group as HTMLElement).getByText("case-login")).toBeInTheDocument();
    expect(screen.getByText("-1")).toBeInTheDocument();
    expect(mockedApi.compareReports).toHaveBeenCalledWith("project-1", "report-baseline", "report-current");
  });

  it("切换基线后清除旧结果并忽略已失效的对比响应", async () => {
    let resolveComparison!: (value: ReportComparison) => void;
    mockedApi.reports.mockResolvedValue([currentReport, baselineReport, olderReport]);
    mockedApi.run.mockResolvedValue(currentExecution.run);
    mockedApi.compareReports.mockImplementation(() => new Promise<ReportComparison>((resolve) => {
      resolveComparison = resolve;
    }));
    const user = userEvent.setup();
    render(<ReportHarness />);

    await screen.findByText("3 份报告");
    await user.click(screen.getByRole("button", { name: "开始对比" }));
    await user.selectOptions(screen.getByRole("combobox", { name: "基线报告" }), "report-older");
    await act(async () => {
      resolveComparison(comparison);
    });

    expect(screen.queryByText("已恢复")).not.toBeInTheDocument();
    expect(screen.getByText("选择一份历史报告作为基线")).toBeInTheDocument();
  });


  it("切换项目时不会用旧 Run 请求新项目", async () => {
    mockedApi.reports.mockImplementation(async (projectId) => (
      projectId === "project-1" ? [currentReport, baselineReport] : []
    ));
    mockedApi.run.mockResolvedValue(currentExecution.run);
    const { rerender } = render(<ReportHarness />);

    await screen.findByText("2 份报告");
    rerender(<ReportHarness projectId="project-2" execution={null} />);

    expect(await screen.findByText("0 份报告")).toBeInTheDocument();
    expect(screen.getByText("还没有执行报告")).toBeInTheDocument();
    expect(mockedApi.run).not.toHaveBeenCalledWith("project-2", "run-current");
  });
  it("选择历史报告后加载对应 Run 明细", async () => {
    installHandlers();
    const user = userEvent.setup();
    render(<ReportHarness />);

    const baselineRuns = await screen.findAllByText("run-baseline");
    const historyButton = baselineRuns.map((item) => item.closest("button")).find(Boolean);
    expect(historyButton).not.toBeNull();
    await user.click(historyButton as HTMLButtonElement);

    expect(screen.getByText("unexpected_server_error")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "查看详情" }));
    expect(await screen.findByText("服务返回未预期的 500")).toBeInTheDocument();
    expect(mockedApi.run).toHaveBeenCalledWith("project-1", "run-baseline");
  });
});
