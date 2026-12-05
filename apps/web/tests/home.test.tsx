import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import HomePage from "@/app/page";

describe("首页", () => {
  it("渲染系统名称与阶段信息", () => {
    render(<HomePage />);
    expect(
      screen.getByRole("heading", { level: 1, name: "Construction PM" }),
    ).toBeInTheDocument();
    expect(screen.getByText("工程建设项目管理系统")).toBeInTheDocument();
    expect(screen.getByTestId("stage")).toHaveTextContent("P0-A");
  });
});
