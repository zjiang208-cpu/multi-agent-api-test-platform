import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { ObservabilityPanel } from "./ObservabilityPanel";

describe("O7 observability panel", () => {
  it("shows cross-workflow calls, success rate, latency and tokens", () => {
    render(
      <ObservabilityPanel
        summary={{
          workflow_count: 3,
          by_agent: {
            designer: {
              calls: 5,
              successes: 4,
              failures: 1,
              repairs: 1,
              total_duration_ms: 250,
              average_duration_ms: 50,
              prompt_tokens: 120,
              completion_tokens: 80,
              reasoning_tokens: 0,
            },
          },
        }}
      />,
    );

    expect(screen.getByText("3 个工作流")).toBeInTheDocument();
    expect(screen.getByText("80.0%")).toBeInTheDocument();
    expect(screen.getByText("50 ms")).toBeInTheDocument();
    expect(screen.getByText("200")).toBeInTheDocument();
  });
});
