import { useEffect, useState } from "react";

import { api } from "../api/client";
import type { ObservabilitySummary } from "../types/api";


interface ObservabilityPanelProps {
  projectId?: string | null;
  summary?: ObservabilitySummary | null;
}


export function ObservabilityPanel({ projectId, summary: supplied }: ObservabilityPanelProps) {
  const [loaded, setLoaded] = useState<ObservabilitySummary | null>(supplied ?? null);

  useEffect(() => {
    setLoaded(supplied ?? null);
    if (supplied || !projectId || typeof api.observability !== "function") return;
    let cancelled = false;
    void api.observability(projectId)
      .then((result) => { if (!cancelled) setLoaded(result); })
      .catch(() => { if (!cancelled) setLoaded(null); });
    return () => { cancelled = true; };
  }, [projectId, supplied]);

  if (!loaded) return null;
  const agents = Object.entries(loaded.by_agent);
  return <section className="card observability-card">
    <div className="card-heading">
      <div><span className="kicker">运行可观测性</span><h3>工作流与 Agent 指标</h3></div>
      <span className="status-badge status-neutral">{loaded.workflow_count} 个工作流</span>
    </div>
    {agents.length ? <div className="table-wrap"><table><thead><tr><th>Agent</th><th>调用</th><th>成功率</th><th>平均延迟</th><th>Token</th><th>修复</th></tr></thead><tbody>
      {agents.map(([name, metric]) => {
        const successRate = metric.calls ? (metric.successes / metric.calls) * 100 : 0;
        const tokens = metric.prompt_tokens + metric.completion_tokens + metric.reasoning_tokens;
        return <tr key={name}><td><strong>{name}</strong></td><td>{metric.calls}</td><td>{successRate.toFixed(1)}%</td><td>{metric.average_duration_ms} ms</td><td>{tokens}</td><td>{metric.repairs}</td></tr>;
      })}
    </tbody></table></div> : <p className="muted">当前还没有 Agent 调用指标。</p>}
  </section>;
}
