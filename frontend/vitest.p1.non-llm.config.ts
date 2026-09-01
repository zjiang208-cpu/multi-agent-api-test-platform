import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  test: {
    include: [
      "src/components/O5QualityGate.test.tsx",
      "src/components/O7ObservabilityPanel.test.tsx",
    ],
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
  },
});
