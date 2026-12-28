import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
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

function tree(overrides: Partial<api.ActualCostTree> = {}): api.ActualCostTree {
  return {
    project_id: "p1",
    project_material_cost: "0.00",
    project_labor_cost: "0.00",
    project_subcontract_cost: "1600.00",
    project_actual_cost: "1600.00",
    wbs_allocated_subcontract_cost: "600.00",
    wbs_unallocated_subcontract_cost: "1000.00",
    wbs_unallocated_subcontract_count: 1,
    wbs_allocated_subcontract_expense_count: 1,
    confirmed_subcontract_expense_count: 2,
    subcontract_conserved: true,
    wbs_allocated_material_cost: "0.00",
    wbs_unallocated_material_cost: "0.00",
    wbs_unallocated_material_count: 0,
    wbs_allocated_labor_cost: "0.00",
    wbs_unallocated_labor_cost: "0.00",
    wbs_unallocated_labor_count: 0,
    material_allocation_count: 0,
    material_reversal_count: 0,
    material_reversed_amount: "0.00",
    valid_labor_allocation_count: 0,
    source_changed_labor_count: 0,
    source_changed_labor_amount: "0.00",
    nodes: [
      node("t1", "1", "主体结构", {
        direct_subcontract_cost: "600.00",
        total_subcontract_cost: "600.00",
        direct_subcontract_count: 1,
        total_subcontract_count: 1,
        direct_actual_cost: "600.00",
        total_actual_cost: "600.00",
        subcontract_lines: [
          {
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
          },
        ],
      }),
      node("t2", "2", "装饰装修", { level: 1 }),
    ],
    total_rule: "项目综合实际成本总额 = 材料实际成本净额 + 有效人工费实际成本 + 已确认专业分包费。",
    material_rule: "材料实际成本按归集金额减冲正金额计算净额",
    labor_rule: "人工费实际成本按有效分摊记录金额合计",
    subcontract_rule: "WBS 归属只来自用户显式提交的归集记录，不推断归属。",
    unallocated_rule: "WBS 已归集 + WBS 未归集始终等于项目已确认专业分包费总额。",
    boundary: "本查询只读",
    ...overrides,
  };
}

function row(overrides: Partial<api.SubcontractAllocationRow> = {}): api.SubcontractAllocationRow {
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

function allocationResult(
  overrides: Partial<api.SubcontractAllocationRecord> = {},
): api.SubcontractAllocationResult {
  return {
    record: {
      id: "rec-new",
      project_id: "p1",
      request_id: "req-1",
      expense_id: "e-sub",
      expense_code: "EXP-SUB-001",
      expense_name: "专业分包费-土方",
      expense_status: "confirmed",
      subject_id: "s2",
      subject_code: "04",
      subject_name: "专业分包费",
      wbs_task_id: "t1",
      wbs_task_code: "1",
      wbs_task_name: "主体结构",
      previous_wbs_task_id: null,
      previous_wbs_task_code: "",
      previous_wbs_task_name: "",
      previous_record_id: null,
      operation: "allocate",
      superseded: false,
      superseded_by_record_id: null,
      note: "",
      created_at: "2026-02-21T00:00:00Z",
      ...overrides,
    },
    idempotent_replay: false,
  };
}

async function selectExpense() {
  await screen.findByLabelText("选择支出 EXP-SUB-001");
  fireEvent.click(screen.getByLabelText("选择支出 EXP-SUB-001"));
}

describe("专业分包费 WBS 归集（044）", () => {
  beforeEach(() => {
    vi.mocked(api.getActualCostTree).mockReset();
    vi.mocked(api.getActualCostTree).mockResolvedValue({ data: tree() });
    vi.mocked(api.listSubcontractAllocatableExpenses).mockReset();
    vi.mocked(api.listSubcontractAllocatableExpenses).mockResolvedValue({
      data: [row(), row({ expense_id: "e-sub2", expense_code: "EXP-SUB-002" })],
    });
    vi.mocked(api.allocateSubcontractExpense).mockReset();
    vi.mocked(api.getWbsCostBreakdown).mockReset();
    vi.mocked(api.getWbsCostBreakdown).mockRejectedValue(new Error("穿透明细不在本用例范围"));
    vi.mocked(api.allocateSubcontractExpense).mockResolvedValue({ data: allocationResult() });
  });

  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
  });

  it("树展示专业分包费直接、子任务与合计，并展示归集守恒", async () => {
    render(<ActualCostTreePanel projectId="p1" />);
    await screen.findByRole("button", { name: "查看综合成本明细 1" });
    const cells = within(
      screen.getByRole("button", { name: "查看综合成本明细 1" }).closest("tr") as HTMLElement,
    ).getAllByRole("cell");
    expect(cells.slice(-4).map((cell) => (cell.textContent ?? "").trim())).toEqual([
      "600.00",
      "0.00",
      "600.00",
      "600.00",
    ]);
    const hint = screen.getByLabelText("WBS 未分配专业分包费提示");
    expect(hint).toHaveTextContent("项目专业分包费总额 1,600.00 = WBS 已归集 600.00（1 笔）");
    expect(hint).toHaveTextContent("WBS 未分配 1,000.00；归集不改变项目综合实际成本总额");
    expect(screen.queryByText("归集金额未守恒，请核对")).toBeNull();
  });

  it("归集守恒校验失败时明确提示", async () => {
    vi.mocked(api.getActualCostTree).mockResolvedValue({
      data: tree({ subcontract_conserved: false }),
    });
    render(<ActualCostTreePanel projectId="p1" />);
    await screen.findByRole("button", { name: "查看综合成本明细 1" });
    expect(screen.getByText("归集金额未守恒，请核对")).toBeInTheDocument();
  });

  it("归集前展示项目、支出编号、金额与目标 WBS，且只允许选择本项目任务", async () => {
    render(<ActualCostTreePanel projectId="p1" />);
    await selectExpense();
    const preview = screen.getByLabelText("归集预览");
    expect(preview).toHaveTextContent("项目：p1");
    expect(preview).toHaveTextContent("支出编号：EXP-SUB-001");
    expect(preview).toHaveTextContent("金额：600.00");
    expect(preview).toHaveTextContent("目标 WBS：未选择");
    const options = within(screen.getByLabelText("目标 WBS 任务")).getAllByRole("option");
    expect(options.map((option) => option.textContent)).toEqual([
      "请选择 WBS 任务",
      "1 主体结构",
      "2 装饰装修",
    ]);
    expect(screen.getByRole("button", { name: "确认归集" })).toBeDisabled();
  });

  it("显式归集后刷新成本树并提示成功", async () => {
    render(<ActualCostTreePanel projectId="p1" />);
    await selectExpense();
    fireEvent.change(screen.getByLabelText("目标 WBS 任务"), { target: { value: "t1" } });
    expect(screen.getByLabelText("归集预览")).toHaveTextContent("目标 WBS：1 主体结构");
    fireEvent.change(screen.getByLabelText("归集说明"), { target: { value: "按施工部位" } });
    fireEvent.click(screen.getByRole("button", { name: "确认归集" }));
    await screen.findByText("EXP-SUB-001 已归集到 1");
    expect(api.allocateSubcontractExpense).toHaveBeenCalledTimes(1);
    const [projectId, body] = vi.mocked(api.allocateSubcontractExpense).mock.calls[0];
    expect(projectId).toBe("p1");
    expect(body.expense_id).toBe("e-sub");
    expect(body.wbs_task_id).toBe("t1");
    expect(body.note).toBe("按施工部位");
    expect(body.request_id).toMatch(/.+/);
    expect(vi.mocked(api.getActualCostTree).mock.calls.length).toBeGreaterThanOrEqual(2);
    expect(vi.mocked(api.listSubcontractAllocatableExpenses).mock.calls.length).toBeGreaterThanOrEqual(
      2,
    );
  });

  it("提交中禁用按钮，防止重复归集", async () => {
    let release: (value: { data: api.SubcontractAllocationResult }) => void = () => {};
    vi.mocked(api.allocateSubcontractExpense).mockImplementation(
      () =>
        new Promise((resolve) => {
          release = resolve;
        }),
    );
    render(<ActualCostTreePanel projectId="p1" />);
    await selectExpense();
    fireEvent.change(screen.getByLabelText("目标 WBS 任务"), { target: { value: "t1" } });
    fireEvent.click(screen.getByRole("button", { name: "确认归集" }));
    const pending = await screen.findByRole("button", { name: "提交中…" });
    expect(pending).toBeDisabled();
    fireEvent.click(pending);
    expect(api.allocateSubcontractExpense).toHaveBeenCalledTimes(1);
    release({ data: allocationResult() });
    await screen.findByText("EXP-SUB-001 已归集到 1");
  });

  it("失败时保留用户输入并允许重试，重试复用同一 request_id", async () => {
    vi.mocked(api.allocateSubcontractExpense)
      .mockRejectedValueOnce(new Error("网络异常"))
      .mockResolvedValueOnce({ data: allocationResult() });
    render(<ActualCostTreePanel projectId="p1" />);
    await selectExpense();
    fireEvent.change(screen.getByLabelText("目标 WBS 任务"), { target: { value: "t1" } });
    fireEvent.change(screen.getByLabelText("归集说明"), { target: { value: "按施工部位" } });
    fireEvent.click(screen.getByRole("button", { name: "确认归集" }));
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toBeTruthy();
    expect((screen.getByLabelText("目标 WBS 任务") as HTMLSelectElement).value).toBe("t1");
    expect((screen.getByLabelText("归集说明") as HTMLInputElement).value).toBe("按施工部位");
    fireEvent.click(screen.getByRole("button", { name: "确认归集" }));
    await screen.findByText("EXP-SUB-001 已归集到 1");
    const first = vi.mocked(api.allocateSubcontractExpense).mock.calls[0][1];
    const second = vi.mocked(api.allocateSubcontractExpense).mock.calls[1][1];
    expect(second.request_id).toBe(first.request_id);
  });

  it("重复提交按幂等重放提示，不重复归集", async () => {
    vi.mocked(api.allocateSubcontractExpense).mockResolvedValue({
      data: { ...allocationResult(), idempotent_replay: true },
    });
    render(<ActualCostTreePanel projectId="p1" />);
    await selectExpense();
    fireEvent.change(screen.getByLabelText("目标 WBS 任务"), { target: { value: "t1" } });
    fireEvent.click(screen.getByRole("button", { name: "确认归集" }));
    await screen.findByText(
      "EXP-SUB-001 已归集到 1（重复提交按幂等处理，未重复归集）",
    );
  });

  it("已归集支出展示归集任务并支持更换归集", async () => {
    vi.mocked(api.listSubcontractAllocatableExpenses).mockResolvedValue({
      data: [
        row({
          status: "allocated",
          status_label: "已归集",
          wbs_allocated: true,
          wbs_task_id: "t2",
          wbs_task_code: "2",
          wbs_task_name: "装饰装修",
          counted: true,
          record_id: "rec-old",
          allocation_count: 1,
          history_count: 1,
        }),
      ],
    });
    render(<ActualCostTreePanel projectId="p1" />);
    await selectExpense();
    const tableRow = screen.getByLabelText("归集支出-e-sub");
    expect(tableRow).toHaveTextContent("已归集");
    expect(tableRow).toHaveTextContent("2 装饰装修");
    expect(screen.getByLabelText("归集预览")).toHaveTextContent("操作：更换归集（原 2）");
    fireEvent.change(screen.getByLabelText("目标 WBS 任务"), { target: { value: "t1" } });
    expect(screen.getByRole("button", { name: "确认更换 WBS 归集" })).toBeEnabled();
  });

  it("未归集支出展示待归集 WBS 状态", async () => {
    render(<ActualCostTreePanel projectId="p1" />);
    const tableRow = await screen.findByLabelText("归集支出-e-sub");
    expect(tableRow).toHaveTextContent("待归集WBS");
    expect(tableRow).toHaveTextContent("EXP-SUB-001");
    expect(tableRow).toHaveTextContent("600.00");
  });

  it("项目切换清空旧选择并丢弃迟到响应", async () => {
    let releaseOld: (value: { data: api.SubcontractAllocationRow[] }) => void = () => {};
    vi.mocked(api.listSubcontractAllocatableExpenses)
      .mockImplementationOnce(
        () =>
          new Promise((resolve) => {
            releaseOld = resolve;
          }),
      )
      .mockResolvedValueOnce({ data: [] });
    const view = render(<ActualCostTreePanel projectId="p1" />);
    view.rerender(<ActualCostTreePanel projectId="p2" />);
    await waitFor(() =>
      expect(api.listSubcontractAllocatableExpenses).toHaveBeenCalledWith("p2"),
    );
    expect(screen.queryByLabelText("选择支出 EXP-SUB-001")).toBeNull();
    releaseOld({ data: [row()] });
    await Promise.resolve();
    expect(screen.queryByLabelText("选择支出 EXP-SUB-001")).toBeNull();
  });

  it("切换项目后不保留上一个项目的已选支出", async () => {
    const view = render(<ActualCostTreePanel projectId="p1" />);
    await selectExpense();
    fireEvent.change(screen.getByLabelText("目标 WBS 任务"), { target: { value: "t1" } });
    view.rerender(<ActualCostTreePanel projectId="p2" />);
    await waitFor(() =>
      expect(api.listSubcontractAllocatableExpenses).toHaveBeenCalledWith("p2"),
    );
    await screen.findByLabelText("选择支出 EXP-SUB-001");
    expect(screen.queryByLabelText("归集预览")).toBeNull();
  });

  it("任务明细展示直接专业分包费明细", async () => {
    render(<ActualCostTreePanel projectId="p1" />);
    fireEvent.click(await screen.findByRole("button", { name: "查看综合成本明细 1" }));
    const table = screen.getByText("直接专业分包费明细").parentElement as HTMLElement;
    expect(table).toHaveTextContent("EXP-SUB-001 专业分包费-土方");
    expect(table).toHaveTextContent("600.00");
    expect(table).toHaveTextContent("2026-02-20");
    expect(table).toHaveTextContent("华建分包");
    expect(table).toHaveTextContent("首次归集");
  });
});
