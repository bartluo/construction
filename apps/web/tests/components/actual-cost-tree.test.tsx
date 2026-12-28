import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ActualCostTreePanel } from "@/app/(app)/cost/actual-cost-tree-panel";
import * as api from "@/lib/api-client";

vi.mock("@/lib/api-client", async (importOriginal) => {
  const original = await importOriginal<typeof import("@/lib/api-client")>();
  return {
    ...original,
    getActualCostTree: vi.fn(),
    getWbsCostBreakdown: vi.fn(),
    getUnallocatedCostBreakdown: vi.fn(),
    listSubcontractAllocatableExpenses: vi.fn(),
    allocateSubcontractExpense: vi.fn(),
  };
});

function node(
  id: string,
  code: string,
  name: string,
  overrides: Partial<api.ActualCostNode> = {},
): api.ActualCostNode {
  return {
    wbs_task_id: id,
    wbs_task_code: code,
    wbs_task_name: name,
    parent_id: null,
    level: 1,
    direct_material_cost: "0.00",
    descendant_material_cost: "0.00",
    total_material_cost: "0.00",
    direct_material_count: 0,
    descendant_material_count: 0,
    total_material_count: 0,
    direct_labor_cost: "0.00",
    descendant_labor_cost: "0.00",
    total_labor_cost: "0.00",
    direct_labor_count: 0,
    descendant_labor_count: 0,
    total_labor_count: 0,
    direct_subcontract_cost: "0.00",
    descendant_subcontract_cost: "0.00",
    total_subcontract_cost: "0.00",
    direct_subcontract_count: 0,
    descendant_subcontract_count: 0,
    total_subcontract_count: 0,
    direct_actual_cost: "0.00",
    descendant_actual_cost: "0.00",
    total_actual_cost: "0.00",
    source_changed_labor_count: 0,
    source_changed_labor_amount: "0.00",
    material_lines: [],
    labor_lines: [],
    subcontract_lines: [],
    ...overrides,
  };
}

function materialLine(overrides: Partial<api.ActualCostMaterialLine> = {}): api.ActualCostMaterialLine {
  return {
    allocation_id: "m1",
    site_log_id: "log1",
    log_no: "LOG-0001",
    log_date: "2026-02-10",
    usage_record_id: "u1",
    movement_id: "mv1",
    allocation_source_id: "src1",
    material_id: "mat1",
    material_code: "MAT-001",
    material_name: "钢筋",
    specification: "HRB400",
    unit: "吨",
    category_name: "主体",
    quantity: "10.000",
    unit_price: "100.00",
    tax_rate: "0",
    amount: "1000.00",
    reversed_quantity: "0.000",
    reversed_amount: "0.00",
    net_amount: "1000.00",
    price_source: "采购订单明细单价（不含税，按订单税率换算含税金额）",
    order_code: "PO-0001",
    order_line_id: "ol1",
    receipt_id: "rcpt0001abcd",
    procurement_receipt_id: "pr1",
    reversal_count: 0,
    created_at: "2026-02-10T00:00:00Z",
    ...overrides,
  };
}

function laborLine(overrides: Partial<api.ActualCostLaborLine> = {}): api.ActualCostLaborLine {
  return {
    allocation_id: "l1",
    expense_id: "e1",
    expense_code: "EXP-0001",
    expense_name: "人工费-张三-2026-02 工资",
    subject_code: "01",
    subject_name: "人工费",
    amount: "2000.00",
    note: "首层钢筋",
    wage_id: "w1",
    wage_code: "WAG-0001",
    labor_conversion_id: "c1",
    status: "valid",
    counted: true,
    source_changed_reason: "",
    created_at: "2026-02-28T00:00:00Z",
    ...overrides,
  };
}

function tree(overrides: Partial<api.ActualCostTree> = {}): api.ActualCostTree {
  return {
    project_id: "p1",
    project_material_cost: "1300.00",
    project_labor_cost: "1000.00",
    project_subcontract_cost: "0.00",
    project_actual_cost: "2300.00",
    wbs_allocated_subcontract_cost: "0.00",
    wbs_unallocated_subcontract_cost: "0.00",
    wbs_unallocated_subcontract_count: 0,
    wbs_allocated_subcontract_expense_count: 0,
    confirmed_subcontract_expense_count: 0,
    subcontract_conserved: true,
    wbs_allocated_material_cost: "1000.00",
    wbs_unallocated_material_cost: "300.00",
    wbs_unallocated_material_count: 1,
    wbs_allocated_labor_cost: "1000.00",
    wbs_unallocated_labor_cost: "0.00",
    wbs_unallocated_labor_count: 0,
    material_allocation_count: 2,
    material_reversal_count: 0,
    material_reversed_amount: "0.00",
    valid_labor_allocation_count: 4,
    source_changed_labor_count: 0,
    source_changed_labor_amount: "0.00",
    nodes: [
      node("root", "1", "主体工程", {
        direct_material_cost: "0.00",
        descendant_material_cost: "1000.00",
        total_material_cost: "1000.00",
        direct_material_count: 0,
        descendant_material_count: 1,
        total_material_count: 1,
        direct_labor_cost: "100.00",
        descendant_labor_cost: "900.00",
        total_labor_cost: "1000.00",
        direct_labor_count: 1,
        descendant_labor_count: 3,
        total_labor_count: 4,
        direct_actual_cost: "100.00",
        descendant_actual_cost: "1900.00",
        total_actual_cost: "2000.00",
        labor_lines: [laborLine({ allocation_id: "l-root", amount: "100.00", note: "管理层人工" })],
      }),
      node("mid", "1.1", "结构工程", {
        parent_id: "root",
        level: 2,
        direct_material_cost: "1000.00",
        total_material_cost: "1000.00",
        direct_material_count: 1,
        total_material_count: 1,
        direct_labor_cost: "200.00",
        descendant_labor_cost: "700.00",
        total_labor_cost: "900.00",
        direct_labor_count: 1,
        descendant_labor_count: 2,
        total_labor_count: 3,
        direct_actual_cost: "1200.00",
        descendant_actual_cost: "700.00",
        total_actual_cost: "1900.00",
        material_lines: [materialLine()],
        labor_lines: [laborLine({ allocation_id: "l-mid", amount: "200.00" })],
      }),
      node("leaf", "1.1.1", "钢筋绑扎", {
        parent_id: "mid",
        level: 3,
        direct_labor_cost: "300.00",
        descendant_labor_cost: "400.00",
        total_labor_cost: "700.00",
        direct_labor_count: 1,
        descendant_labor_count: 1,
        total_labor_count: 2,
        direct_actual_cost: "300.00",
        descendant_actual_cost: "400.00",
        total_actual_cost: "700.00",
        labor_lines: [laborLine({ allocation_id: "l-leaf", amount: "300.00" })],
      }),
      node("deep", "1.1.1.1", "一层钢筋", {
        parent_id: "leaf",
        level: 4,
        direct_labor_cost: "400.00",
        total_labor_cost: "400.00",
        direct_labor_count: 1,
        total_labor_count: 1,
        direct_actual_cost: "400.00",
        total_actual_cost: "400.00",
        labor_lines: [laborLine({ allocation_id: "l-deep", amount: "400.00" })],
      }),
    ],
    total_rule:
      "项目综合实际成本总额 = 材料实际成本净额 + 有效人工费实际成本 + 已确认专业分包费；直接成本、后代成本、含下级合计是三种口径，不能相加。",
    material_rule: "材料实际成本按归集金额减冲正金额计算净额",
    labor_rule: "人工费实际成本按有效分摊记录金额合计",
    subcontract_rule: "专业分包费取已确认的成本支出有效金额，不推断 WBS 归属",
    unallocated_rule:
      "材料归集记录没有 WBS 任务 ID 时，按项目级实际成本保留在项目材料总额中，单列为「WBS 未分配材料成本」。",
    boundary: "本查询只读",
    ...overrides,
  };
}

function taskRow(code: string): HTMLElement {
  const button = screen.getByRole("button", { name: `查看综合成本明细 ${code}` });
  return button.closest("tr") as HTMLElement;
}

/** 行内金额按列位置读取：[直接材料, 子任务材料, 材料合计, 直接人工费, 子任务人工费, 人工费合计,
 * 直接专业分包费, 子任务专业分包费, 专业分包费合计, 含下级合计]。 */
function rowAmounts(code: string): string[] {
  const cells = within(taskRow(code)).getAllByRole("cell");
  return cells.slice(1).map((cell) => (cell.textContent ?? "").trim());
}

function subcontractLine(
  overrides: Partial<api.ActualCostSubcontractLine> = {},
): api.ActualCostSubcontractLine {
  return {
    allocation_id: "rec-1",
    expense_id: "e-sub",
    expense_code: "EXP-SUB-001",
    expense_name: "专业分包费-土方",
    subject_code: "04",
    subject_name: "专业分包费",
    amount: "600.00",
    spent_on: "2026-02-20",
    payee: "华建分包",
    corrected: false,
    allocation_record_id: "rec-1",
    allocation_operation: "allocate",
    created_at: "2026-02-21T00:00:00Z",
    ...overrides,
  };
}

function allocationRow(
  overrides: Partial<api.SubcontractAllocationRow> = {},
): api.SubcontractAllocationRow {
  return {
    expense_id: "e-sub",
    expense_code: "EXP-SUB-001",
    expense_name: "专业分包费-土方",
    expense_status: "confirmed",
    subject_id: "s2",
    subject_code: "04",
    subject_name: "专业分包费",
    amount: "600.00",
    spent_on: "2026-02-20",
    payee: "华建分包",
    status: "unallocated",
    status_label: "待归集 WBS",
    wbs_allocated: false,
    wbs_task_id: null,
    wbs_task_code: "",
    wbs_task_name: "",
    counted: false,
    record_id: null,
    allocation_count: 0,
    history_count: 0,
    ...overrides,
  };
}

describe("ActualCostTreePanel 综合成本树", () => {
  beforeEach(() => {
    vi.mocked(api.getActualCostTree).mockReset();
    vi.mocked(api.getActualCostTree).mockResolvedValue({ data: tree() });
    vi.mocked(api.listSubcontractAllocatableExpenses).mockReset();
    vi.mocked(api.listSubcontractAllocatableExpenses).mockResolvedValue({ data: [] });
    vi.mocked(api.allocateSubcontractExpense).mockReset();
    vi.mocked(api.getWbsCostBreakdown).mockReset();
    vi.mocked(api.getWbsCostBreakdown).mockRejectedValue(new Error("穿透明细不在本用例范围"));
  });

  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
  });

  it("多层 WBS 树同时展示材料费、人工费与含下级实际成本合计", async () => {
    render(<ActualCostTreePanel projectId="p1" />);
    await screen.findByRole("button", { name: "查看综合成本明细 1" });
    for (const [code, expected] of [
      ["1", ["0.00", "1,000.00", "1,000.00", "100.00", "900.00", "1,000.00", "0.00", "0.00", "0.00", "2,000.00"]],
      ["1.1", ["1,000.00", "0.00", "1,000.00", "200.00", "700.00", "900.00", "0.00", "0.00", "0.00", "1,900.00"]],
      ["1.1.1", ["0.00", "0.00", "0.00", "300.00", "400.00", "700.00", "0.00", "0.00", "0.00", "700.00"]],
      ["1.1.1.1", ["0.00", "0.00", "0.00", "400.00", "0.00", "400.00", "0.00", "0.00", "0.00", "400.00"]],
    ] as const) {
      expect(rowAmounts(code)).toEqual([...expected]);
    }
    expect(screen.getByText("项目综合实际成本总额").parentElement).toHaveTextContent("2,300.00");
    expect(screen.getByText("材料实际成本（净额）").parentElement).toHaveTextContent("1,300.00");
    expect(screen.getByText("人工费实际成本（有效分摊）").parentElement).toHaveTextContent(
      "1,000.00",
    );
  });

  it("项目总额来自 API 而不是对节点含下级合计求和，并说明口径", async () => {
    render(<ActualCostTreePanel projectId="p1" />);
    await screen.findByRole("button", { name: "查看综合成本明细 1" });
    // 各节点含下级合计求和为 5,000.00，项目总额必须是 API 返回的 2,300.00
    expect(screen.queryByText("5,000.00")).not.toBeInTheDocument();
    expect(screen.getByLabelText("综合成本口径说明")).toHaveTextContent(
      /三种口径，不能相加/,
    );
  });

  it("未分配 WBS 的材料成本单独提示且不计入任何任务节点", async () => {
    render(<ActualCostTreePanel projectId="p1" />);
    const hint = await screen.findByLabelText("WBS 未分配材料成本提示");
    expect(hint).toHaveTextContent("WBS 未分配材料成本 300.00");
    expect(hint).toHaveTextContent("1 条归集记录");
    expect(hint).toHaveTextContent(/不猜测所属任务|单列为/);
    expect(hint).toHaveTextContent(/WBS 已分配 1,000.00 \+ WBS 未分配 300.00/);
    expect(rowAmounts("1")).toEqual([
      "0.00",
      "1,000.00",
      "1,000.00",
      "100.00",
      "900.00",
      "1,000.00",
      "0.00",
      "0.00",
      "0.00",
      "2,000.00",
    ]);
  });

  it("支持多层收起与展开，收起后金额仍计入父任务", async () => {
    render(<ActualCostTreePanel projectId="p1" />);
    await screen.findByRole("button", { name: "查看综合成本明细 1.1.1.1" });
    fireEvent.click(screen.getByRole("button", { name: "收起子任务 1" }));
    expect(
      screen.queryByRole("button", { name: "查看综合成本明细 1.1" }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "查看综合成本明细 1.1.1.1" }),
    ).not.toBeInTheDocument();
    expect(screen.getByText(/已收起 3 个子任务/)).toBeInTheDocument();
    expect(within(taskRow("1")).getByText("2,000.00", { selector: "td" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "展开子任务 1" }));
    expect(
      await screen.findByRole("button", { name: "查看综合成本明细 1.1" }),
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "收起子任务 1.1" }));
    expect(
      screen.queryByRole("button", { name: "查看综合成本明细 1.1.1" }),
    ).not.toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "查看综合成本明细 1.1" }),
    ).toBeInTheDocument();
  });

  it("点击节点分别查看直接材料明细与直接人工费明细，保留来源凭据", async () => {
    render(<ActualCostTreePanel projectId="p1" />);
    fireEvent.click(await screen.findByRole("button", { name: "查看综合成本明细 1.1" }));
    const panel = await screen.findByLabelText("任务综合成本明细");
    expect(within(panel).getByText("直接材料成本明细")).toBeInTheDocument();
    expect(within(panel).getByText("直接人工费明细")).toBeInTheDocument();
    expect(within(panel).getByText(/MAT-001 钢筋 HRB400/)).toBeInTheDocument();
    expect(within(panel).getByText(/LOG-0001/)).toBeInTheDocument();
    expect(within(panel).getByText(/采购 PO-0001/)).toBeInTheDocument();
    expect(within(panel).getByText(/采购订单明细单价/)).toBeInTheDocument();
    expect(within(panel).getByText("1,000.00")).toBeInTheDocument();
    expect(within(panel).getAllByText(/EXP-0001/)).toHaveLength(1);
    // 父任务明细不含子任务记录
    expect(within(panel).queryByText(/管理层人工/)).not.toBeInTheDocument();
  });

  it("父任务无直接成本时明细为空并提示合计来自子任务", async () => {
    render(<ActualCostTreePanel projectId="p1" />);
    fireEvent.click(await screen.findByRole("button", { name: "查看综合成本明细 1" }));
    const panel = await screen.findByLabelText("任务综合成本明细");
    expect(within(panel).getByText("该任务暂无直接材料成本")).toBeInTheDocument();
    expect(within(panel).getByText(/管理层人工/)).toBeInTheDocument();
    expect(within(panel).queryByText(/首层钢筋/)).not.toBeInTheDocument();
  });

  it("来源已变更的人工费明细明确标识", async () => {
    vi.mocked(api.getActualCostTree).mockResolvedValue({
      data: tree({
        nodes: [
          node("root", "1", "主体工程", {
            direct_labor_cost: "0.00",
            total_labor_cost: "0.00",
            direct_labor_count: 0,
            total_labor_count: 0,
            source_changed_labor_count: 1,
            source_changed_labor_amount: "250.00",
            labor_lines: [
              laborLine({
                allocation_id: "l-bad",
                amount: "250.00",
                status: "source_changed",
                counted: false,
                source_changed_reason: "成本支出金额已更正，分摊记录来源发生变化",
              }),
            ],
          }),
        ],
        project_labor_cost: "0.00",
        valid_labor_allocation_count: 0,
        source_changed_labor_count: 1,
        source_changed_labor_amount: "250.00",
      }),
    });
    render(<ActualCostTreePanel projectId="p1" />);
    fireEvent.click(await screen.findByRole("button", { name: "查看综合成本明细 1" }));
    const panel = await screen.findByLabelText("任务综合成本明细");
    expect(await within(panel).findByText("来源已变更，不计入有效成本")).toBeInTheDocument();
    expect(within(panel).getByText(/EXP-0001/)).toBeInTheDocument();
    expect(rowAmounts("1")).toEqual([
      "0.00",
      "0.00",
      "0.00",
      "0.00",
      "0.00",
      "0.00",
      "0.00",
      "0.00",
      "0.00",
      "0.00",
    ]);
    expect(screen.getByText("项目综合实际成本总额").parentElement).toHaveTextContent("2,300.00");
  });

  it("项目级未分配人工费提示正确且包含在项目人工费总额中", async () => {
    vi.mocked(api.getActualCostTree).mockResolvedValue({
      data: tree({
        project_labor_cost: "1300.00",
        wbs_allocated_labor_cost: "1000.00",
        wbs_unallocated_labor_cost: "300.00",
        wbs_unallocated_labor_count: 1,
        source_changed_labor_count: 2,
        source_changed_labor_amount: "450.00",
      }),
    });
    render(<ActualCostTreePanel projectId="p1" />);
    const hint = await screen.findByLabelText("WBS 未分配人工费提示");
    const text = (hint.textContent ?? "").replace(/\s+/g, " ");
    expect(text).toContain("WBS 未分配人工费 300.00（1 条有效分摊记录）");
    expect(text).toContain(
      "项目人工费总额 1,300.00 = WBS 已分配 1,000.00 + WBS 未分配 300.00",
    );
    expect(text).toContain("来源已变更 450.00（2 条）不计入有效成本");
    expect(screen.getByText("人工费实际成本（有效分摊）").parentElement).toHaveTextContent(
      "1,300.00",
    );
  });

  it("加载中、错误、重试与空状态", async () => {
    let release: () => void = () => {};
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    vi.mocked(api.getActualCostTree).mockImplementation(async () => {
      await gate;
      return { data: tree() };
    });
    render(<ActualCostTreePanel projectId="p1" />);
    expect(screen.getByRole("button", { name: "刷新" })).toBeInTheDocument();
    expect(screen.queryByText("暂无 WBS 任务")).not.toBeInTheDocument();
    await act(async () => {
      release();
    });
    await screen.findByRole("button", { name: "查看综合成本明细 1" });

    cleanup();
    let rejectFirst = true;
    vi.mocked(api.getActualCostTree).mockImplementation(async () => {
      if (rejectFirst) {
        rejectFirst = false;
        throw new Error("服务不可用");
      }
      return { data: tree() };
    });
    render(<ActualCostTreePanel projectId="p1" />);
    fireEvent.click(await screen.findByRole("button", { name: /重试/ }));
    expect(await screen.findByRole("button", { name: "查看综合成本明细 1" })).toBeInTheDocument();

    cleanup();
    vi.mocked(api.getActualCostTree).mockResolvedValue({
      data: tree({ nodes: [], project_material_cost: "0.00", project_labor_cost: "0.00", project_actual_cost: "0.00", wbs_allocated_material_cost: "0.00", wbs_unallocated_material_cost: "0.00", wbs_unallocated_material_count: 0 }),
    });
    render(<ActualCostTreePanel projectId="p1" />);
    expect(await screen.findByText("暂无 WBS 任务")).toBeInTheDocument();
  });

  it("项目切换时清理旧树、旧卡片与已选明细", async () => {
    const { rerender } = render(<ActualCostTreePanel projectId="p1" />);
    fireEvent.click(await screen.findByRole("button", { name: "查看综合成本明细 1" }));
    await screen.findByLabelText("任务综合成本明细");
    vi.mocked(api.getActualCostTree).mockResolvedValue({
      data: tree({
        project_id: "p2",
        project_actual_cost: "77.00",
        project_material_cost: "0.00",
        project_labor_cost: "77.00",
        wbs_allocated_material_cost: "0.00",
        wbs_unallocated_material_cost: "0.00",
        wbs_unallocated_material_count: 0,
        nodes: [
          node("x", "2", "P2 任务", {
            direct_labor_cost: "77.00",
            total_labor_cost: "77.00",
            direct_actual_cost: "77.00",
            total_actual_cost: "77.00",
          }),
        ],
      }),
    });
    rerender(<ActualCostTreePanel projectId="p2" />);
    expect(screen.queryByLabelText("任务综合成本明细")).not.toBeInTheDocument();
    expect(screen.queryByText("1 主体工程")).not.toBeInTheDocument();
    expect(await screen.findByText("2 P2 任务")).toBeInTheDocument();
    expect(screen.getByText("项目综合实际成本总额").parentElement).toHaveTextContent("77.00");
    await waitFor(() => expect(api.getActualCostTree).toHaveBeenLastCalledWith("p2"));
  });

  it("手动刷新与成本变动事件都会重新拉取后端金额", async () => {
    render(<ActualCostTreePanel projectId="p1" />);
    await screen.findByRole("button", { name: "查看综合成本明细 1" });
    expect(api.getActualCostTree).toHaveBeenCalledTimes(1);

    vi.mocked(api.getActualCostTree).mockResolvedValue({
      data: tree({
        project_actual_cost: "2500.00",
        nodes: [
          node("root", "1", "主体工程", {
            direct_material_cost: "1500.00",
            total_material_cost: "1500.00",
            direct_actual_cost: "1500.00",
            total_actual_cost: "1500.00",
          }),
        ],
      }),
    });
    fireEvent.click(screen.getByRole("button", { name: "刷新" }));
    await waitFor(() => expect(api.getActualCostTree).toHaveBeenCalledTimes(2));
    await waitFor(() =>
      expect(screen.getByText("项目综合实际成本总额").parentElement).toHaveTextContent("2,500.00"),
    );

    act(() => {
      window.dispatchEvent(
        new CustomEvent("material-cost-allocations-updated", { detail: { projectId: "p1" } }),
      );
    });
    await waitFor(() => expect(api.getActualCostTree).toHaveBeenCalledTimes(3));
    act(() => {
      window.dispatchEvent(
        new CustomEvent("labor-cost-allocations-updated", { detail: { projectId: "p2" } }),
      );
    });
    await waitFor(() => expect(api.getActualCostTree).toHaveBeenCalledTimes(3));
  });
});
