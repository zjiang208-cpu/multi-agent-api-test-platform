import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import type { WorkflowRunSnapshot } from "../types/api";
import { ModelCallsPanel } from "./ModelCallsPanel";

it("distinguishes an alias, returned identity, missing version and failed retry", () => {
  const workflow = {project_id: "p", operation_id: "get-blog", metadata: {
    llm_reviewer_call_1_requested_model: "alias",
    llm_reviewer_call_1_status: "error",
    llm_reviewer_call_2_requested_model: "alias",
    llm_reviewer_call_2_response_model: "returned",
    llm_reviewer_call_2_model_version: "v7",
    llm_reviewer_call_2_system_fingerprint: "fp_123",
    llm_reviewer_call_2_status: "success",
  }} as unknown as WorkflowRunSnapshot;
  const { rerender, container } = render(<ModelCallsPanel workflow={workflow} projectId="p" />);
  expect(screen.getByText(/第 1 次 · 失败/)).toBeInTheDocument();
  expect(screen.getAllByText("未返回")).toHaveLength(3);
  for (const text of ["returned","v7","fp_123"]) expect(screen.getByText(text)).toBeInTheDocument();
  rerender(<ModelCallsPanel workflow={workflow} projectId="other" />);
  expect(container).toBeEmptyDOMElement();
  rerender(<ModelCallsPanel workflow={{...workflow, metadata: {}}} projectId="p" />);
  expect(container).toBeEmptyDOMElement();
});
