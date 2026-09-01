import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { ExecutionPage } from "./ExecutionPage";
import { TestCasesPage } from "./TestCasesPage";
import type { FinalCaseSet, TestCase } from "../types/api";

const testCase = {
  case_id: "CASE-1",
  requirement_id: "REQ-1",
  test_point_ids: ["TP-1"],
  title: "returns an item",
  category: "positive",
  priority: "high",
  expected_behavior: "item returned",
  side_effect: false,
} as TestCase;

const partial = {
  final_case_set_id: "final-partial",
  requirement_id: "REQ-1",
  requirement_fingerprint: "fingerprint",
  cases: [testCase],
  added_case_ids: [],
  remaining_gaps: ["TP-2 remains uncovered"],
  unresolved_questions: [],
  status: "READY",
  execution_readiness: "READY",
  quality_state: "WITH_GAPS",
  coverage_summary: {
    executable_case_count: 1,
    covered_test_point_count: 1,
    gap_count: 1,
    unresolved_question_count: 0,
    assembly_error_count: 0,
  },
  assembly_errors: [],
} as FinalCaseSet;

describe("O5 quality state", () => {
  it("shows executable-with-gaps separately from complete", () => {
    render(
      <TestCasesPage
        finalCaseSets={[partial]}
        allFinalCases={[testCase]}
        operations={[]}
        selectedCaseIds={[testCase.case_id]}
        batchApproval={null}
        onNavigate={vi.fn()}
        onToggleAllCases={vi.fn()}
        onToggleCase={vi.fn()}
        onToggleCaseSet={vi.fn()}
      />,
    );

    expect(screen.getAllByText("可执行但仍有缺口").length).toBeGreaterThan(0);
    expect(screen.getByText("TP-2 remains uncovered")).toBeInTheDocument();
  });

  it("requires an explicit quality confirmation before approval", async () => {
    const onQualityConfirmedChange = vi.fn();
    const onApprove = vi.fn();
    render(
      <ExecutionPage
        allFinalCases={[testCase]}
        finalCaseSets={[partial]}
        batchApproval={null}
        selectedCaseIds={[testCase.case_id]}
        targetEnvironment="local"
        baseUrl="http://127.0.0.1:8081"
        sideEffectCaseIds={[]}
        sideEffectsConfirmed={false}
        qualityIssuesConfirmed={false}
        busy={false}
        onNavigate={vi.fn()}
        onTargetEnvironmentChange={vi.fn()}
        onBaseUrlChange={vi.fn()}
        onSideEffectsConfirmedChange={vi.fn()}
        onQualityIssuesConfirmedChange={onQualityConfirmedChange}
        onApproveForExecution={onApprove}
        onExecuteApproved={vi.fn()}
      />,
    );

    const approve = screen.getByRole("button", { name: "确认并生成批量执行许可" });
    expect(approve).toBeDisabled();
    await userEvent.click(screen.getByRole("checkbox", { name: /确认仍以部分覆盖执行/ }));
    expect(onQualityConfirmedChange).toHaveBeenCalledWith(true);
  });
});
