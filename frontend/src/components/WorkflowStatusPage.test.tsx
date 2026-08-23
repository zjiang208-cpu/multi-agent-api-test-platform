import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import type { ApiProcessingQueue } from "../types/api";
import { WorkflowStatusPage } from "./WorkflowStatusPage";

it("为 Designer 阶段的中断任务提供复用 NLU 的恢复入口", async () => {
  const onRetry = vi.fn();
  const queue = {
    run_id: "queue-interrupted",
    project_id: "project-1",
    source_document_id: "document-1",
    selected_api_ids: ["get-item"],
    current_index: 0,
    status: "INTERRUPTED",
    items: [{
      api_operation_id: "get-item",
      order: 1,
      status: "INTERRUPTED",
      current_stage: "DESIGNER",
      workflow_id: "workflow-1",
    }],
  } as ApiProcessingQueue;

  render(
    <WorkflowStatusPage
      mode="failure"
      queue={queue}
      message=""
      finalCaseSets={[]}
      busy={false}
      onRetry={onRetry}
      onSkip={vi.fn()}
      onNavigate={vi.fn()}
    />,
  );

  expect(screen.getByRole("heading", { name: "用例设计已中断" })).toBeInTheDocument();
  expect(screen.getByText("已中断")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "复用需求结果重试" }));
  expect(onRetry).toHaveBeenCalledOnce();
});
