import type { WorkflowRunSnapshot } from "../types/api";

const stages: Record<string, string> = {
  nlu: "需求分析", designer: "用例设计", reviewer: "用例审查",
  nlu_evidence_revision: "需求补证", reviewer_evidence_repair: "审查补证",
  nlu_revision: "需求修订",
};

export function ModelCallsPanel({ workflow, projectId }: {
  workflow: WorkflowRunSnapshot | null;
  projectId: string | undefined;
}) {
  if (!workflow || !projectId || workflow.project_id !== projectId) return null;
  const meta = workflow.metadata ?? {};
  const rows = Object.keys(meta).flatMap((key) => {
    const match = /^(llm_(.+)_call_(\d+))_requested_model$/.exec(key);
    if (!match) return [];
    const [, prefix, stage, index] = match;
    const field = (suffix: string) => meta[prefix + "_" + suffix];
    return [{ prefix, stage, index: Number(index), requested: meta[key], model: field("response_model"),
      version: field("model_version"), fingerprint: field("system_fingerprint"), status: field("status") }];
  }).sort((a, b) => a.stage.localeCompare(b.stage) || a.index - b.index);
  if (!rows.length) return null;
  return <details className="card">
    <summary>模型调用记录（{rows.length}） · {workflow.operation_id}</summary>
    <p className="muted">版本号仅展示服务端明确返回的值。模型别名和系统指纹可用于核对调用。</p>
    {rows.map((row) => <div className="list-section" key={row.prefix}>
      <h4>{stages[row.stage] ?? row.stage} · 第 {row.index} 次 · {row.status === "success" ? "成功" : row.status === "error" ? "失败" : "状态未知"}</h4>
      <p>请求模型 <code>{row.requested}</code> · 返回模型 <code>{row.model ?? "未返回"}</code></p>
      <p>版本号 <code>{row.version ?? "未返回"}</code> · 系统指纹 <code>{row.fingerprint ?? "未返回"}</code></p>
    </div>)}
  </details>;
}
