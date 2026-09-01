import { formatDate, assertionTarget, formatDetailValue, statusText } from "../app/platform";
import type { PageKey } from "../app/platform";
import { useReportHistory } from "../hooks/useReportHistory";
import { ObservabilityPanel } from "./ObservabilityPanel";
import type {
  BatchExecutionResponse,
  ExecutionAttempt,
  ExecutionResult,
  OperationContract,
  ReportComparison,
  ReportSnapshot,
  TestCase,
} from "../types/api";

interface ReportsPageProps {
  projectId: string | null;
  execution: BatchExecutionResponse | null;
  allFinalCases: TestCase[];
  operations: OperationContract[];
  selectedResult: ExecutionResult | null;
  onSelectResult: (result: ExecutionResult) => void;
  onClearResult: () => void;
  onNavigate: (page: PageKey) => void;
  onExportReportHtml: (execution: BatchExecutionResponse) => void;
}

function statusClass(status: string): string {
  if (status === "passed") return "status-ready";
  if (status === "failed") return "status-danger";
  if (status === "error") return "status-warning";
  return "status-neutral";
}

function delta(value: number): string {
  return value > 0 ? `+${value}` : String(value);
}

function attemptOutcome(attempt: ExecutionAttempt): string {
  const labels: Record<ExecutionAttempt["outcome"], string> = {
    response: "收到响应",
    timeout: "请求超时",
    policy_error: "策略拦截",
    network_error: "网络错误",
    protocol_error: "协议错误",
    transport_error: "传输错误",
    request_error: "请求错误",
    invalid_request: "请求无效",
  };
  return labels[attempt.outcome];
}

function ComparisonPanel({ comparison }: { comparison: ReportComparison }) {
  const groups = [
    ["新增非通过", comparison.newly_non_passing_case_ids, "comparison-danger"],
    ["已恢复", comparison.recovered_case_ids, "comparison-success"],
    ["持续非通过", comparison.still_non_passing_case_ids, "comparison-warning"],
  ] as const;
  return <div className="comparison-result" aria-live="polite">
    <div className="comparison-metrics">
      <div><span>通过变化</span><strong className={comparison.passed_cases_delta >= 0 ? "metric-success" : "metric-danger"}>{delta(comparison.passed_cases_delta)}</strong></div>
      <div><span>失败变化</span><strong className={comparison.failed_cases_delta <= 0 ? "metric-success" : "metric-danger"}>{delta(comparison.failed_cases_delta)}</strong></div>
      <div><span>错误变化</span><strong className={comparison.error_cases_delta <= 0 ? "metric-success" : "metric-danger"}>{delta(comparison.error_cases_delta)}</strong></div>
      <div><span>重试变化</span><strong>{delta(comparison.retry_attempts_delta)}</strong></div>
    </div>
    <div className="comparison-case-groups">
      {groups.map(([label, caseIds, className]) => <div className={className} key={label}>
        <span>{label}</span><strong>{caseIds.length}</strong>
        <small>{caseIds.length ? caseIds.join("、") : "无"}</small>
      </div>)}
    </div>
  </div>;
}

function ReportHistory({
  reports,
  selectedReportId,
  baselineReportId,
  comparison,
  loading,
  comparing,
  onSelect,
  onBaselineChange,
  onCompare,
}: {
  reports: ReportSnapshot[];
  selectedReportId: string;
  baselineReportId: string;
  comparison: ReportComparison | null;
  loading: boolean;
  comparing: boolean;
  onSelect: (reportId: string) => void;
  onBaselineChange: (reportId: string) => void;
  onCompare: () => void;
}) {
  return <section className="card report-history-card">
    <div className="card-heading">
      <div><span className="kicker">历史趋势</span><h3>报告历史与基线对比</h3></div>
      <span className="status-badge status-neutral">{loading ? "加载中" : `${reports.length} 份报告`}</span>
    </div>
    {reports.length ? <>
      <div className="report-history-layout">
        <div className="report-history-list" aria-label="历史报告">
          {reports.map((report) => <button
            className={`report-history-item ${report.report_id === selectedReportId ? "is-selected" : ""}`}
            key={report.report_id}
            onClick={() => onSelect(report.report_id)}
            aria-pressed={report.report_id === selectedReportId}
            type="button"
          >
            <span><strong>{formatDate(report.generated_at)}</strong><small>{report.run_id}</small></span>
            <span className={`status-badge ${statusClass(report.status)}`}>{statusText(report.status)}</span>
            <small>{report.passed_cases} 通过 · {report.failed_cases} 失败 · {report.error_cases} 错误</small>
          </button>)}
        </div>
        <div className="comparison-panel">
          <div className="comparison-controls">
            <label>基线报告<select aria-label="基线报告" value={baselineReportId} onChange={(event) => onBaselineChange(event.target.value)}>
              <option value="">请选择基线</option>
              {reports.filter((item) => item.report_id !== selectedReportId).map((report) => <option value={report.report_id} key={report.report_id}>{formatDate(report.generated_at)} · {report.run_id}</option>)}
            </select></label>
            <label>当前报告<select aria-label="当前报告" value={selectedReportId} onChange={(event) => onSelect(event.target.value)}>
              {reports.map((report) => <option value={report.report_id} key={report.report_id}>{formatDate(report.generated_at)} · {report.run_id}</option>)}
            </select></label>
            <button className="button button-primary" type="button" disabled={!baselineReportId || baselineReportId === selectedReportId || comparing} onClick={() => void onCompare()}>{comparing ? "对比中…" : "开始对比"}</button>
          </div>
          {comparison ? <ComparisonPanel comparison={comparison} /> : <div className="comparison-empty"><strong>选择一份历史报告作为基线</strong><p>对比新增失败、恢复用例、断言变化和重试变化。</p></div>}
        </div>
      </div>
    </> : !loading && <div className="empty-inline"><p>当前项目还没有历史报告。</p></div>}
  </section>;
}

export function ReportsPage({
  projectId,
  execution,
  allFinalCases,
  operations,
  selectedResult,
  onSelectResult,
  onClearResult,
  onNavigate,
  onExportReportHtml,
}: ReportsPageProps) {
  const history = useReportHistory({ projectId, liveExecution: execution });
  const displayed = history.displayedExecution;
  const resultTitle = new Map(allFinalCases.map((item) => [item.case_id, item.title]));
  const resultsByOperation = displayed ? [...displayed.run.results.reduce((grouped, result) => {
    const operationId = result.api_operation_id ?? result.requirement_id;
    grouped.set(operationId, [...(grouped.get(operationId) ?? []), result]);
    return grouped;
  }, new Map<string, ExecutionResult[]>()).entries()] : [];

  return <>
    <div className="page-heading">
      <div><span className="kicker">执行结果</span><h2>报告中心</h2><p>查看历史执行、回归变化、HTTP 尝试和每条断言的期望值与实际值。</p></div>
      {displayed && <div className="page-heading-actions">
        <span className={`status-badge ${statusClass(displayed.report.status)}`}>{statusText(displayed.report.status)}</span>
        <button className="button button-secondary" onClick={() => onExportReportHtml(displayed)}>导出当前 HTML</button>
      </div>}
    </div>
    {history.error && <div className="callout callout-danger" role="alert"><strong>报告中心暂时不可用</strong><p>{history.error}</p></div>}
    <ObservabilityPanel projectId={projectId} />
    <ReportHistory
      reports={history.reports}
      selectedReportId={history.selectedReportId}
      baselineReportId={history.baselineReportId}
      comparison={history.comparison}
      loading={history.loadingHistory}
      comparing={history.comparing}
      onSelect={(reportId) => { onClearResult(); history.selectReport(reportId); }}
      onBaselineChange={history.selectBaselineReport}
      onCompare={history.compareReports}
    />
    {!displayed && !history.loadingHistory ? <div className="empty-card"><div className="empty-mark">报</div><h3>还没有执行报告</h3><p>确认执行范围并运行用例后，报告会在这里展示。</p><button className="button button-primary" onClick={() => onNavigate("execution")}>去执行中心</button></div> : null}
    {history.loadingReport && <div className="callout callout-info" aria-live="polite"><strong>正在读取报告明细…</strong></div>}
    {displayed && <>
      <div className="stats-grid report-stats-grid">
        <div className="metric-card"><span>总用例</span><strong>{displayed.report.total_cases}</strong><small>本次批量执行</small></div>
        <div className="metric-card"><span>PASS</span><strong className="metric-success">{displayed.report.passed_cases}</strong><small>通过用例</small></div>
        <div className="metric-card"><span>FAIL</span><strong className="metric-danger">{displayed.report.failed_cases}</strong><small>断言失败</small></div>
        <div className="metric-card"><span>ERROR</span><strong className="metric-danger">{displayed.report.error_cases}</strong><small>执行错误</small></div>
        <div className="metric-card"><span>发生重试</span><strong>{displayed.report.retried_case_count}</strong><small>{displayed.report.retry_attempt_count} 次额外尝试</small></div>
        <div className="metric-card"><span>HTTP 尝试</span><strong>{displayed.report.attempt_total}</strong><small>包含首次请求</small></div>
      </div>
      {!!Object.keys(displayed.report.error_categories).length && <section className="card error-category-card"><div><span className="kicker">失败归因</span><h3>错误分类</h3></div><div className="error-category-list">{Object.entries(displayed.report.error_categories).map(([category, count]) => <span key={category}><code>{category}</code><strong>{count}</strong></span>)}</div></section>}
      <section className="card report-library-card">
        <div className="toolbar"><div><strong>执行明细</strong><span>Run ID：{displayed.run.run_id}</span></div><span className="source-text">{displayed.run.target_environment ?? "local"}</span></div>
        <div className="report-accordion-list">{resultsByOperation.map(([operationId, results]) => {
          const operation = operations.find((item) => item.operation_id === operationId);
          const passed = results.filter((item) => item.status === "passed").length;
          return <details className="report-accordion" key={operationId}>
            <summary><span><strong>{operation ? `${operation.method} ${operation.path}` : operationId}</strong><small>{results.length} 条结果 · {passed} 条通过</small></span><span className={`status-badge ${passed === results.length ? "status-ready" : "status-danger"}`}>{passed === results.length ? "全部通过" : "存在非通过"}</span></summary>
            <div className="table-wrap"><table><thead><tr><th>用例编号</th><th>用例名称</th><th>结果</th><th>HTTP 状态</th><th>尝试</th><th>断言</th><th>操作</th></tr></thead><tbody>{results.map((result) => {
              const passedAssertions = result.assertion_results.filter((assertion) => assertion.passed).length;
              return <tr key={result.result_id}>
                <td><code>{result.case_id}</code></td><td>{result.case_title ?? resultTitle.get(result.case_id) ?? "—"}</td>
                <td><span className={`status-badge ${statusClass(result.status)}`}>{statusText(result.status)}</span></td><td>{result.status_code ?? "—"}</td>
                <td><span className={result.attempts.length > 1 ? "retry-count is-retried" : "retry-count"}>{result.attempts.length || 1} 次</span></td>
                <td><span className="assertion-summary">{passedAssertions} / {result.assertion_results.length} 通过</span></td>
                <td><button className="button button-small button-ghost" onClick={() => onSelectResult(result)}>查看详情</button></td>
              </tr>;
            })}</tbody></table></div>
          </details>;
        })}</div>
      </section>
    </>}
    {selectedResult && <div className="modal-backdrop" role="presentation" onClick={onClearResult}>
      <section className="result-modal" role="dialog" aria-modal="true" aria-labelledby="result-detail-title" onClick={(event) => event.stopPropagation()}>
        <button className="modal-close" aria-label="关闭断言详情" onClick={onClearResult}>×</button>
        <div className="result-modal-heading"><div><span className="kicker">执行详情</span><h2 id="result-detail-title">断言与请求尝试</h2><p>{selectedResult.case_title ?? resultTitle.get(selectedResult.case_id) ?? selectedResult.case_id}</p></div><span className={`status-badge ${statusClass(selectedResult.status)}`}>{statusText(selectedResult.status)}</span></div>
        <div className="result-meta-grid"><div><span>请求方法</span><strong>{selectedResult.method}</strong></div><div><span>HTTP 状态</span><strong>{selectedResult.status_code ?? "—"}</strong></div><div><span>总耗时</span><strong>{selectedResult.duration_ms == null ? "—" : `${selectedResult.duration_ms.toFixed(1)} ms`}</strong></div><div className="result-meta-wide"><span>请求 URL</span><code>{selectedResult.url}</code></div></div>
        {!!selectedResult.attempts.length && <div className="attempt-section"><div className="assertion-detail-heading"><strong>HTTP 尝试时间线</strong><span>{selectedResult.attempts.length} 次尝试</span></div><ol className="attempt-list">{selectedResult.attempts.map((attempt) => <li key={attempt.attempt_number}><span className={`attempt-marker ${attempt.retryable ? "is-retryable" : ""}`}>{attempt.attempt_number}</span><div><strong>{attemptOutcome(attempt)}</strong><small>{attempt.trigger === "initial" ? "首次请求" : attempt.trigger === "auth_refresh" ? "鉴权刷新" : "自动重试"} · {attempt.duration_ms.toFixed(1)} ms{attempt.status_code ? ` · HTTP ${attempt.status_code}` : ""}</small>{attempt.error_message && <p>{attempt.error_message}</p>}</div><span className={`status-badge ${attempt.retryable ? "status-warning" : "status-neutral"}`}>{attempt.retryable ? "可重试" : "终态"}</span></li>)}</ol></div>}
        {selectedResult.error_message && <div className="callout callout-danger"><strong>{selectedResult.error_category ?? "执行错误"}</strong><p>{selectedResult.error_message}</p></div>}
        <div className="assertion-detail-heading"><strong>断言列表</strong><span>{selectedResult.assertion_results.filter((item) => item.passed).length} / {selectedResult.assertion_results.length} 通过</span></div>
        {selectedResult.assertion_results.length ? <div className="assertion-detail-list">{selectedResult.assertion_results.map((assertion) => <article className={`assertion-detail-item ${assertion.passed ? "is-passed" : "is-failed"}`} key={assertion.assertion_id}><div className="assertion-detail-title"><div><span className={`assertion-state ${assertion.passed ? "passed" : "failed"}`}>{assertion.passed ? "PASS" : "FAIL"}</span><code>{assertion.assertion_id}</code></div><span>{assertion.type ?? "类型未记录"}</span></div><dl className="assertion-detail-grid"><div><dt>断言字段</dt><dd><code>{assertionTarget(assertion.type, assertion.path)}</code></dd></div><div><dt>运算符</dt><dd><code>{assertion.operator || "默认相等"}</code></dd></div><div><dt>期望值</dt><dd><pre>{formatDetailValue(assertion.expected)}</pre></dd></div><div><dt>实际值</dt><dd><pre>{formatDetailValue(assertion.actual)}</pre></dd></div></dl><p className="assertion-message">{assertion.message}</p>{!!assertion.evidence_refs?.length && <p className="assertion-evidence">辅助证据：{assertion.evidence_refs.join("、")}</p>}</article>)}</div> : <div className="empty-inline"><p>该用例没有生成断言结果；请查看执行错误信息。</p></div>}
        <details className="response-detail"><summary>查看响应 Body</summary><pre>{formatDetailValue(selectedResult.response_body)}</pre></details>
        <div className="modal-actions"><button className="button button-primary" onClick={onClearResult}>关闭</button></div>
      </section>
    </div>}
  </>;
}
