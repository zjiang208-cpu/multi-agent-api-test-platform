import { expect, test } from "@playwright/test";

test("报告中心可读取真实历史、完成对比并查看重试时间线", async ({ page }) => {
  await page.addInitScript(() => {
    window.sessionStorage.setItem("api-test-platform.page", "reports");
    window.sessionStorage.setItem("api-test-platform.project-id", "project-browser-e2e");
  });

  await page.goto("/");

  await expect(page.getByRole("heading", { name: "报告中心", level: 2 })).toBeVisible();
  await expect(page.getByText("2 份报告")).toBeVisible();
  await expect(page.locator(".report-history-item", { hasText: "run-browser-current" })).toBeVisible();
  await expect(page.getByText("1 次额外尝试")).toBeVisible();

  await page.getByRole("button", { name: "开始对比" }).click();
  await expect(page.getByText("已恢复", { exact: true })).toBeVisible();
  await expect(page.locator(".comparison-result").getByText("CASE-E2E-001", { exact: true })).toBeVisible();

  const executionDetails = page.locator("details.report-accordion");
  if (!(await executionDetails.evaluate((element: HTMLDetailsElement) => element.open))) {
    await executionDetails.locator("summary").click();
  }
  await page.getByRole("button", { name: "查看详情" }).click();
  const dialog = page.getByRole("dialog", { name: "断言与请求尝试" });
  await expect(dialog).toBeVisible();
  await expect(dialog.getByText("2 次尝试")).toBeVisible();
  await expect(dialog.locator("small").filter({ hasText: /^自动重试/ })).toBeVisible();
  await expect(dialog.getByText("HTTP 状态码符合预期")).toBeVisible();
  await dialog.getByRole("button", { name: "关闭", exact: true }).click();

  await page.locator(".report-history-item", { hasText: "run-browser-baseline" }).click();
  await expect(page.getByText("timeout", { exact: true })).toBeVisible();
  await expect(page.getByText("Run ID：run-browser-baseline")).toBeVisible();
  if (!(await executionDetails.evaluate((element: HTMLDetailsElement) => element.open))) {
    await executionDetails.locator("summary").click();
  }
  await page.getByRole("button", { name: "查看详情" }).click();
  await expect(page.getByRole("dialog", { name: "断言与请求尝试" }).locator(".attempt-section").getByText("模拟上游超时", { exact: true })).toBeVisible();
});
