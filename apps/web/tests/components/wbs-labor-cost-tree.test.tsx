import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { WbsLaborCostPanel } from "@/app/(app)/cost/wbs-labor-cost-panel";
import * as api from "@/lib/api-client";

vi.mock("@/lib/api-client", async (importOriginal) => {
  const original = await importOriginal<typeof import("@/lib/api-client")>();
  return {
    ...original,
    getLaborCostTree: vi.fn(),
    getWbsLaborCost: vi.fn(),
  };
});

function node(
  id: string,
  code: string,
  name: string,
  overrides: Partial<api.WbsLaborCostSummary> = {},
): api.WbsLaborCostSummary {
  return {
    project_id: "p1",
    wbs_task_id: id,
    wbs_task_code: code,
    wbs_task_name: name,
    actual_labor_cost: "0.00",
    line_count: 0,
    lines: [],
    parent_id: null,
    level: 1,
    direct_labor_cost: "0.00",
    descendant_labor_cost: "0.00",
    total_labor_cost: "0.00",
    direct_allocation_count: 0,
    descendant_allocation_count: 0,
    total_allocation_count: 0,
    amount_rule: "分摊金额由用户逐条显式填写",
    boundary: "分摊记录只追加",
    ...overrides,
  };
}

function line(overrides: Partial<api.WbsLaborCostLine> = {}): api.WbsLaborCostLine {
  return {
    allocation_id: "a1",
    expense_id: "e1",
    expense_code: "EXP-0001",
    expense_name: "人工费-张三-2026-02 工资",
    subject_id: "s1",
    subject_code: "01",
    subject_name: "人工费",
    amount: "2000.00",
    note: "首层钢筋",
    wage_id: "w1",
    wage_code: "WAG-0001",
    labor_conversion_id: "c1",
    source_changed: false,
    created_at: "2026-02-28T00:00:00Z",
    ...overrides,
  };
}

function tree(overrides: Partial<api.WbsLaborCostTree> = {}): api.WbsLaborCostTree {
  return {
    project_id: "p1",
    nodes: [
      node("root", "1", "主体工程", {
        direct_labor_cost: "100.00",
        descendant_labor_cost: "900.00",
        total_labor_cost: "1000.00",
        actual_labor_cost: "100.00",
        direct_allocation_count: 1,
        descendant_allocation_count: 3,
        total_allocation_count: 4,
        lines: [line({ allocation_id: "a-root", amount: "100.00", note: "管理层人工" })],
      }),
      node("mid", "1.1", "结构工程", {
        parent_id: "root",
        level: 2,
        direct_labor_cost: "200.00",
        descendant_labor_cost: "700.00",
        total_labor_cost: "900.00",
        actual_labor_cost: "200.00",
        direct_allocation_count: 1,
        descendant_allocation_count: 2,
        total_allocation_count: 3,
        lines: [line({ allocation_id: "a-mid", amount: "200.00" })],
      }),
      node("leaf", "1.1.1", "钢筋绑扎", {
        parent_id: "mid",
        level: 3,
        direct_labor_cost: "300.00",
        descendant_labor_cost: "400.00",
        total_labor_cost: "700.00",
        actual_labor_cost: "300.00",
        direct_allocation_count: 1,
        descendant_allocation_count: 1,
        total_allocation_count: 2,
        lines: [line({ allocation_id: "a-leaf", amount: "300.00" })],
      }),
      node("deep", "1.1.1.1", "一层钢筋", {
        parent_id: "leaf",
        level: 4,
        direct_labor_cost: "400.00",
        total_labor_cost: "400.00",
        actual_labor_cost: "400.00",
        direct_allocation_count: 1,
        total_allocation_count: 1,
        lines: [line({ allocation_id: "a-deep", amount: "400.00" })],
      }),
    ],
    project_labor_cost: "1000.00",
    valid_allocation_count: 4,
    source_changed_amount: "0.00",
    source_changed_count: 0,
    total_rule: "直接成本与含下级合计不可相加",
    amount_rule: "分摊金额由用户逐条显式填写",
    boundary: "分摊记录只追加",
    ...overrides,
  };
}

function taskRow(code: string): HTMLElement {
  const button = screen.getByRole("button", { name: `查看任务成本 ${code}` });
  return button.closest("tr") as HTMLElement;
}

/** 行内金额按列位置读取：[直接成本, 子任务成本, 含下级合计, 有效分摊记录]。 */
function rowAmounts(code: string): string[] {
  const cells = within(taskRow(code)).getAllByRole("cell");
  return cells.slice(1).map((cell) => (cell.textContent ?? "").trim());
}

describe("WbsLaborCostPanel 树形汇总", () => {
  beforeEach(() => {
    vi.mocked(api.getLaborCostTree).mockReset();
    vi.mocked(api.getWbsLaborCost).mockReset();
    vi.mocked(api.getLaborCostTree).mockResolvedValue({ data: tree() });
    vi.mocked(api.getWbsLaborCost).mockImplementation(async (projectId, taskId) => {
      const result = await vi.mocked(api.getLaborCostTree)(projectId);
      const found = result.data.nodes.find((item) => item.wbs_task_id === taskId);
      if (found === undefined) throw new Error("WBS 任务不存在");
      return { data: found };
    });
  });

  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
  });

  it("多层 WBS 树按层级展示直接成本、子任务成本与含下级合计", async () => {
    render(<WbsLaborCostPanel projectId="p1" />);
    await screen.findByRole("button", { name: "查看任务成本 1" });
    for (const [code, direct, descendant, total, count] of [
      ["1", "100.00", "900.00", "1,000.00", "4 条"],
      ["1.1", "200.00", "700.00", "900.00", "3 条"],
      ["1.1.1", "300.00", "400.00", "700.00", "2 条"],
      ["1.1.1.1", "400.00", "0.00", "400.00", "1 条"],
    ]) {
      expect(rowAmounts(code)).toEqual([direct, descendant, total, count]);
    }
    // 项目合计来自 API，不是对节点含下级合计求和（求和会得到 3,000.00）
    expect(screen.getByText("项目人工费成本（有效分摊合计）").parentElement).toHaveTextContent(
      "1,000.00",
    );
    expect(screen.queryByText("3,000.00")).not.toBeInTheDocument();
    expect(screen.getByLabelText("树形汇总口径说明")).toHaveTextContent(
      /不能相加|不能对各任务含下级合计求和/,
    );
  });

  it("支持收起与展开子任务，收起时金额仍计入父任务", async () => {
    render(<WbsLaborCostPanel projectId="p1" />);
    await screen.findByRole("button", { name: "查看任务成本 1.1.1.1" });
    fireEvent.click(screen.getByRole("button", { name: "收起子任务 1" }));
    expect(screen.queryByRole("button", { name: "查看任务成本 1.1" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "查看任务成本 1.1.1.1" })).not.toBeInTheDocument();
    expect(screen.getByText(/已收起 3 个子任务/)).toBeInTheDocument();
    expect(within(taskRow("1")).getByText("1,000.00", { selector: "td" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "展开子任务 1" }));    expect(await screen.findByRole("button", { name: "查看任务成本 1.1" })).toBeInTheDocument();
  });

  it("点击父任务只显示父任务直接分摊记录，不含子任务记录", async () => {
    render(<WbsLaborCostPanel projectId="p1" />);
    fireEvent.click(await screen.findByRole("button", { name: "查看任务成本 1" }));
    const panel = await screen.findByLabelText("任务直接分摊明细");
    await waitFor(() => expect(within(panel).getByText(/EXP-0001/)).toBeInTheDocument());
    expect(api.getWbsLaborCost).toHaveBeenCalledWith("p1", "root");
    expect(within(panel).getByText(/管理层人工/)).toBeInTheDocument();
    expect(within(panel).queryByText(/首层钢筋/)).not.toBeInTheDocument();
    expect(within(panel).getAllByText(/EXP-0001/)).toHaveLength(1);
    expect(within(panel).getByText(/直接成本 100\.00/)).toBeInTheDocument();
    expect(within(panel).getByText(/子任务成本 900\.00/)).toBeInTheDocument();
  });

  it("来源异常记录明确标识且不计入有效成本", async () => {
    vi.mocked(api.getLaborCostTree).mockResolvedValue({
      data: tree({
        source_changed_count: 1,
        source_changed_amount: "250.00",
        nodes: [
          node("root", "1", "主体工程", {
            direct_labor_cost: "0.00",
            total_labor_cost: "0.00",
            lines: [line({ allocation_id: "a-bad", amount: "250.00", source_changed: true })],
            line_count: 1,
          }),
        ],
        project_labor_cost: "0.00",
        valid_allocation_count: 0,
      }),
    });
    vi.mocked(api.getWbsLaborCost).mockResolvedValue({
      data: node("root", "1", "主体工程", {
        direct_labor_cost: "0.00",
        total_labor_cost: "0.00",
        lines: [line({ allocation_id: "a-bad", amount: "250.00", source_changed: true })],
        line_count: 1,
      }),
    });
    render(<WbsLaborCostPanel projectId="p1" />);
    await screen.findByRole("button", { name: "查看任务成本 1" });
    expect(screen.getByText("来源异常记录数")).toBeInTheDocument();
    expect(screen.getByText("来源异常金额（不计入成本）").parentElement).toHaveTextContent(
      "250.00",
    );
    fireEvent.click(screen.getByRole("button", { name: "查看任务成本 1" }));
    const panel = await screen.findByLabelText("任务直接分摊明细");
    expect(await within(panel).findByText("来源已变更，不计入有效成本")).toBeInTheDocument();
    expect(rowAmounts("1")).toEqual(["0.00", "0.00", "0.00", "0 条"]);
  });

  it("加载中、错误与重试、空状态", async () => {
    let rejectFirst = true;
    vi.mocked(api.getLaborCostTree).mockImplementation(async () => {
      if (rejectFirst) {
        rejectFirst = false;
        throw new Error("服务不可用");
      }
      return { data: tree() };
    });
    render(<WbsLaborCostPanel projectId="p1" />);
    const retry = await screen.findByRole("button", { name: /重试/ });
    fireEvent.click(retry);
    expect(await screen.findByRole("button", { name: "查看任务成本 1" })).toBeInTheDocument();

    cleanup();
    vi.mocked(api.getLaborCostTree).mockResolvedValue({ data: tree({ nodes: [], project_labor_cost: "0.00" }) });
    render(<WbsLaborCostPanel projectId="p1" />);
    expect(await screen.findByText("暂无 WBS 任务")).toBeInTheDocument();
  });

  it("项目切换清理旧树形汇总与已选任务明细", async () => {
    const { rerender } = render(<WbsLaborCostPanel projectId="p1" />);
    fireEvent.click(await screen.findByRole("button", { name: "查看任务成本 1" }));
    await screen.findByLabelText("任务直接分摊明细");
    vi.mocked(api.getLaborCostTree).mockResolvedValue({
      data: tree({ project_id: "p2", nodes: [node("x", "2", "P2 任务", { direct_labor_cost: "77.00", total_labor_cost: "77.00", actual_labor_cost: "77.00" })], project_labor_cost: "77.00" }),
    });
    rerender(<WbsLaborCostPanel projectId="p2" />);
    expect(screen.queryByLabelText("任务直接分摊明细")).not.toBeInTheDocument();
    expect(await screen.findByText("2 P2 任务")).toBeInTheDocument();
    expect(screen.queryByText("1 主体工程")).not.toBeInTheDocument();
    await waitFor(() => expect(api.getLaborCostTree).toHaveBeenLastCalledWith("p2"));
  });

  it("分摊成功后刷新树形汇总", async () => {
    render(<WbsLaborCostPanel projectId="p1" />);
    await screen.findByRole("button", { name: "查看任务成本 1" });
    expect(api.getLaborCostTree).toHaveBeenCalledTimes(1);
    vi.mocked(api.getLaborCostTree).mockResolvedValue({
      data: tree({
        nodes: [node("root", "1", "主体工程", { direct_labor_cost: "1100.00", total_labor_cost: "1100.00", actual_labor_cost: "1100.00" })],
        project_labor_cost: "1100.00",
      }),
    });
    window.dispatchEvent(
      new CustomEvent("labor-cost-allocations-updated", { detail: { projectId: "p1" } }),
    );
    await waitFor(() => expect(api.getLaborCostTree).toHaveBeenCalledTimes(2));
    await waitFor(() =>
      expect(rowAmounts("1")).toEqual(["1,100.00", "0.00", "1,100.00", "0 条"]),
    );
    expect(screen.getByText("项目人工费成本（有效分摊合计）").parentElement).toHaveTextContent(
      "1,100.00",
    );
  });
});
