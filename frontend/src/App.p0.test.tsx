import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";


vi.mock("./api/client", () => ({
  api: {
    projects: vi.fn().mockResolvedValue([]),
    reports: vi.fn().mockResolvedValue([]),
  },
}));


describe("P0 application workspace", () => {
  beforeEach(() => {
    window.sessionStorage.clear();
  });

  it("loads an empty workspace and routes through every primary page", async () => {
    const user = userEvent.setup();
    render(<App />);

    expect(await screen.findByText("还没有测试项目")).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByRole("status")).toHaveTextContent(
        "需求文档可以独立解析；开始测试分析前，请先创建测试项目。",
      );
    });

    const pages = [
      "需求文档",
      "接口目录",
      "需求分析",
      "测试用例",
      "执行中心",
      "报告中心",
      "项目设置",
      "项目概览",
    ];
    for (const page of pages) {
      const navigation = screen.getByRole("button", { name: page });
      await user.click(navigation);
      expect(navigation).toHaveAttribute("aria-current", "page");
      expect(screen.getByRole("heading", { level: 1, name: page })).toBeInTheDocument();
    }
  });
});
