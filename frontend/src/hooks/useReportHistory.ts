import { useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import type {
  BatchExecutionResponse,
  ReportComparison,
  ReportSnapshot,
} from "../types/api";

interface UseReportHistoryOptions {
  projectId: string | null;
  liveExecution: BatchExecutionResponse | null;
}

export function useReportHistory({ projectId, liveExecution }: UseReportHistoryOptions) {
  const [reports, setReports] = useState<ReportSnapshot[]>([]);
  const [selectedReportId, setSelectedReportId] = useState("");
  const [baselineReportId, setBaselineReportId] = useState("");
  const [displayedExecution, setDisplayedExecution] = useState<BatchExecutionResponse | null>(liveExecution);
  const [comparison, setComparison] = useState<ReportComparison | null>(null);
  const [loadingHistory, setLoadingHistory] = useState(false);
  const [loadingReport, setLoadingReport] = useState(false);
  const [comparing, setComparing] = useState(false);
  const [error, setError] = useState("");
  const comparisonRequestId = useRef(0);
  const reportsProjectId = useRef<string | null>(null);

  useEffect(() => {
    comparisonRequestId.current += 1;
    setComparison(null);
    setComparing(false);
    if (!projectId) {
      reportsProjectId.current = null;
      setReports([]);
      setSelectedReportId("");
      setBaselineReportId("");
      setDisplayedExecution(null);
      setComparison(null);
      return;
    }
    if (reportsProjectId.current !== projectId) {
      setReports([]);
      setSelectedReportId("");
      setBaselineReportId("");
      setDisplayedExecution(liveExecution);
    }
    let cancelled = false;
    setLoadingHistory(true);
    setError("");
    void api.reports(projectId)
      .then((items) => {
        if (cancelled) return;
        reportsProjectId.current = projectId;
        const sorted = [...items].sort((left, right) => Date.parse(right.generated_at) - Date.parse(left.generated_at));
        setReports(sorted);
        const liveReportId = liveExecution?.report.report_id;
        setSelectedReportId((current) => {
          if (sorted.some((item) => item.report_id === current)) return current;
          return sorted.find((item) => item.report_id === liveReportId)?.report_id ?? sorted[0]?.report_id ?? "";
        });
        setBaselineReportId((current) => {
          if (sorted.some((item) => item.report_id === current)) return current;
          const currentId = liveReportId ?? sorted[0]?.report_id;
          return sorted.find((item) => item.report_id !== currentId)?.report_id ?? "";
        });
      })
      .catch((reason: Error) => {
        if (!cancelled) setError(`报告历史加载失败：${reason.message}`);
      })
      .finally(() => {
        if (!cancelled) setLoadingHistory(false);
      });
    return () => {
      cancelled = true;
    };
  }, [projectId, liveExecution?.report.report_id]);

  useEffect(() => {
    if (!projectId || reportsProjectId.current !== projectId || !selectedReportId) {
      setDisplayedExecution(liveExecution);
      return;
    }
    if (liveExecution?.report.report_id === selectedReportId) {
      setDisplayedExecution(liveExecution);
      setLoadingReport(false);
      return;
    }
    const report = reports.find((item) => item.report_id === selectedReportId);
    if (!report) return;
    let cancelled = false;
    setLoadingReport(true);
    setError("");
    void api.run(projectId, report.run_id)
      .then((run) => {
        if (!cancelled) setDisplayedExecution({ report, run });
      })
      .catch((reason: Error) => {
        if (!cancelled) setError(`报告明细加载失败：${reason.message}`);
      })
      .finally(() => {
        if (!cancelled) setLoadingReport(false);
      });
    return () => {
      cancelled = true;
    };
  }, [projectId, selectedReportId, reports, liveExecution]);

  async function compareReports() {
    if (!projectId || !baselineReportId || !selectedReportId || baselineReportId === selectedReportId) return;
    const requestId = comparisonRequestId.current + 1;
    comparisonRequestId.current = requestId;
    setComparing(true);
    setError("");
    try {
      const result = await api.compareReports(projectId, baselineReportId, selectedReportId);
      if (comparisonRequestId.current === requestId) setComparison(result);
    } catch (reason) {
      if (comparisonRequestId.current === requestId) {
        setComparison(null);
        setError(`报告对比失败：${reason instanceof Error ? reason.message : "未知错误"}`);
      }
    } finally {
      if (comparisonRequestId.current === requestId) setComparing(false);
    }
  }

  function selectReport(reportId: string) {
    comparisonRequestId.current += 1;
    setBaselineReportId((current) => current === reportId ? selectedReportId : current);
    setSelectedReportId(reportId);
    setComparison(null);
    setComparing(false);
  }

  function selectBaselineReport(reportId: string) {
    comparisonRequestId.current += 1;
    setBaselineReportId(reportId);
    setComparison(null);
    setComparing(false);
  }

  return {
    reports,
    selectedReportId,
    baselineReportId,
    displayedExecution,
    comparison,
    loadingHistory,
    loadingReport,
    comparing,
    error,
    selectReport,
    selectBaselineReport,
    compareReports,
  };
}
