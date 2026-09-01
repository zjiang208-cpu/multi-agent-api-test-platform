import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  test: {
    include: [
      "src/App.p0.test.tsx",
      "src/app/p0CoreFlows.test.ts",
      "src/app/p0ActionSuccess.test.ts",
      "src/components/ReportsPage.test.tsx",
      "src/components/WorkflowStatusPage.test.tsx",
    ],
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
    coverage: {
      provider: "v8",
      reporter: ["text", "html", "lcov"],
      include: [
        "src/App.tsx",
        "src/components/AppPageRouter.tsx",
        "src/components/ReportsPage.tsx",
        "src/hooks/useProjectWorkspace.ts",
        "src/hooks/useExecutionState.ts",
        "src/hooks/useReportHistory.ts",
        "src/app/projectActions.ts",
        "src/app/documentActions.ts",
        "src/app/workflowActions.ts",
        "src/app/selectionActions.ts",
        "src/app/caseSelectionActions.ts",
        "src/app/executionActions.ts",
      ],
      thresholds: {
        lines: 65,
        functions: 50,
        statements: 65,
        branches: 60,
      },
    },
  },
});
