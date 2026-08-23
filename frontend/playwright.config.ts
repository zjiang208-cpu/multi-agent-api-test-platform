import { defineConfig, devices } from "@playwright/test";

const python = process.env.PLAYWRIGHT_PYTHON ?? "python";
const pythonCommand = python.includes(" ") ? `"${python}"` : python;
const reuseExistingServer = process.env.PLAYWRIGHT_REUSE_EXISTING_SERVER === "1";

export default defineConfig({
  testDir: "./e2e",
  outputDir: "../output/playwright/test-results",
  fullyParallel: false,
  retries: process.env.CI ? 1 : 0,
  reporter: "line",
  use: {
    baseURL: "http://127.0.0.1:15173",
    screenshot: "only-on-failure",
    trace: "retain-on-failure",
  },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"] },
    },
  ],
  webServer: [
    {
      command: `${pythonCommand} ../backend/scripts/run_report_browser_e2e.py --data-dir ../backend/.data/playwright --port 18081`,
      url: "http://127.0.0.1:18081/health",
      reuseExistingServer,
      timeout: 120_000,
    },
    {
      command: "npm run dev -- --host 127.0.0.1 --port 15173",
      url: "http://127.0.0.1:15173",
      reuseExistingServer,
      timeout: 120_000,
      env: {
        ...process.env,
        VITE_API_TARGET: "http://127.0.0.1:18081",
        VITE_PORT: "15173",
      },
    },
  ],
});
