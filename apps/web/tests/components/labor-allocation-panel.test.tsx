import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { LaborAllocationPanel } from "@/app/(app)/cost/labor-allocation-panel";
import { WbsLaborCostPanel } from "@/app/(app)/cost/wbs-labor-cost-panel";
import * as api from "@/lib/api-client";

vi.mock("@/lib/api-client", async (importOriginal) => {
  const original = await importOriginal<typeof import("@/lib/api-client")>();
  return {
    ...original,
    listLaborAllocationExpenses: vi.fn(),
    getLaborAllocationExpense: vi.fn(),
    getLaborAllocationSummary: vi.fn(),
    listWbsTasks: vi.fn(),
    createLaborAllocation: vi.fn(),
  };
});

function task(id: string, code: string, name: string, status = "in_progress"): api.WbsTask {
  return {
    id,
    project_id: "p1",
    code,
    name,
    parent_id: null,
    level: 1,
    order_index: 1,
    planned_start: null,
    planned_end: null,
    actual_start: null,
    actual_end: null,
    planned_percent: 0,
    actual_percent: 0,
    status: status as api.WbsTask["status"],
    owner: "",
    note: "",
    site_log_ids: [],
    site_logs: [],
    material_usages: [],
    created_at: "2026-02-01T00:00:00Z",
    updated_at: "2026-02-01T00:00:00Z",
  };
}

function expenseRow(overrides: Partial<api.LaborAllocationExpenseRow> = {}): api.LaborAllocationExpenseRow {
  return {
    expense_id: "e1",
    expense_code: "EXP-0001",
    expense_name: "人工费-张三-2026-02 工资",
    subject_id: "s1",
    subject_code: "01",
    subject_name: "人工费",
    expense_amount: "10000.00",
    allocated_amount: "2000.00",
    remaining_amount: "8000.00",
    allocation_count: 1,
    status: "partial",
    status_label: "部分已分摊",
    allocatable: true,
    reason: "",
    spent_on: "2026-02-28",
    labor_conversion_id: "c1",
    wage_id: "w1",
    wage_code: "WAG-0001",
    source_changed: false,
    source_changed_reason: "",
    ...overrides,
  };
}

function record(overrides: Partial<api.LaborAllocationRecord> = {}): api.LaborAllocationRecord {
  return {
    id: "a1",
    project_id: "p1",
    request_id: "r1",
    expense_id: "e1",
    expense_code: "EXP-0001",
    expense_name: "人工费-张三-2026-02 工资",
    expense_amount: "10000.00",
    subject_id: "s1",
    subject_code: "01",
    subject_name: "人工费",
    wbs_task_id: "t1",
    wbs_task_code: "1.1",
    wbs_task_name: "钢筋工程",
    amount: "2000.00",
    note: "首层钢筋",
    labor_conversion_id: "c1",
    wage_id: "w1",
    wage_code: "WAG-0001",
    source_fingerprint: "fp",
    source_changed: false,
    source_changed_reason: "",
    created_at: "2026-02-28T00:00:00Z",
    ...overrides,
  };
}

function detail(overrides: Partial<api.LaborAllocationExpenseDetail> = {}): api.LaborAllocationExpenseDetail {
  return {
    expense: expenseRow(),
    records: [record()],
    amount_rule: "分摊金额由用户逐条显式填写",
    status_rule: "只有已确认的人工费科目支出可以分摊",
    boundary: "分摊记录只追加",
    ...overrides,
  };
}

function summary(overrides: Partial<api.ProjectLaborAllocationSummary> = {}): api.ProjectLaborAllocationSummary {
  return {
    project_id: "p1",
    confirmed_labor_expense_amount: "10000.00",
    allocated_amount: "2000.00",
    unallocated_amount: "8000.00",
    allocation_count: 1,
    expenses: [expenseRow()],
    tasks: [
      {
        project_id: "p1",
        wbs_task_id: "t1",
        wbs_task_code: "1.1",
        wbs_task_name: "钢筋工程",
        actual_labor_cost: "2000.00",
        line_count: 1,
        lines: [
          {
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
          },
        ],
        amount_rule: "分摊金额由用户逐条显式填写",
        boundary: "分摊记录只追加",
      },
    ],
    amount_rule: "分摊金额由用户逐条显式填写",
    status_rule: "只有已确认的人工费科目支出可以分摊",
    boundary: "分摊记录只追加",
    ...overrides,
  };
}

function allocationResult(code = "1.1"): { data: api.LaborAllocationResult } {
  return {
    data: {
      record: record({ wbs_task_code: code, id: `a-${code}` }),
      idempotent_replay: false,
    },
  };
}

async function openDraft() {
  fireEvent.click(await screen.findByRole("button", { name: "分摊：支出 EXP-0001" }));
  await screen.findByText(/分摊明细：EXP-0001/);
}

function fillLine(index: number, taskId: string, amount: string) {
  fireEvent.change(screen.getByLabelText(`第 ${index + 1} 行 WBS 任务`), {
    target: { value: taskId },
  });
  fireEvent.change(screen.getByLabelText(`第 ${index + 1} 行分摊金额`), {
    target: { value: amount },
  });
}

describe("LaborAllocationPanel", () => {
  beforeEach(() => {
    vi.mocked(api.listLaborAllocationExpenses).mockReset();
    vi.mocked(api.getLaborAllocationExpense).mockReset();
    vi.mocked(api.listWbsTasks).mockReset();
    vi.mocked(api.createLaborAllocation).mockReset();
    vi.mocked(api.listLaborAllocationExpenses).mockResolvedValue({
      data: [
        expenseRow(),
        expenseRow({
          expense_id: "e2",
          expense_code: "EXP-0002",
          status: "not_allocatable",
          status_label: "不可分摊",
          allocatable: false,
          reason: "草稿支出不能分摊人工费成本，请先在成本工作台确认支出",
          allocated_amount: "0.00",
          remaining_amount: "5000.00",
          expense_amount: "5000.00",
          allocation_count: 0,
          wage_code: null,
        }),
      ],
    });
    vi.mocked(api.getLaborAllocationExpense).mockResolvedValue({ data: detail() });
    vi.mocked(api.listWbsTasks).mockResolvedValue({
      data: [task("t1", "1.1", "钢筋工程"), task("t2", "1.2", "模板工程"), task("t3", "1.3", "已完成任务", "completed")],
    });
    vi.mocked(api.createLaborAllocation).mockResolvedValue(allocationResult());
  });

  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
  });

  it("展示已确认支出金额、已分摊与剩余金额，并禁用草稿支出", async () => {
    render(<LaborAllocationPanel projectId="p1" />);
    await screen.findByText("EXP-0001");
    expect(screen.getByText("部分已分摊")).toBeInTheDocument();
    expect(screen.getAllByText("10,000.00", { selector: "td" })).toHaveLength(1);
    expect(screen.getByText("2,000.00", { selector: "td" })).toBeInTheDocument();
    expect(screen.getByText("8,000.00", { selector: "td" })).toBeInTheDocument();
    expect(screen.getByText("WAG-0001")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "分摊：支出 EXP-0002" })).toBeDisabled();
    expect(screen.getByText(/草稿支出不能分摊/)).toBeInTheDocument();
  });

  it("多任务录入并实时显示分摊合计与剩余余额", async () => {
    render(<LaborAllocationPanel projectId="p1" />);
    await openDraft();
    fillLine(0, "t1", "3000");
    fireEvent.click(screen.getByRole("button", { name: "添加任务行" }));
    fillLine(1, "t2", "1500.50");
    expect(screen.getByText(/分摊合计 4,500.50/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "提交人工费分摊" })).toBeEnabled();
    // 已完成任务不进入可选任务
    const options = within(screen.getByLabelText("第 1 行 WBS 任务")).getAllByRole("option");
    expect(options.map((item) => item.textContent)).not.toContain("1.3 已完成任务（已完成）");
  });

  it("超额、零金额与非两位小数均阻止提交", async () => {
    render(<LaborAllocationPanel projectId="p1" />);
    await openDraft();
    fillLine(0, "t1", "8000.01");
    expect(screen.getByRole("alert")).toHaveTextContent(/超过剩余可分摊金额/);
    expect(screen.getByRole("button", { name: "提交人工费分摊" })).toBeDisabled();

    fillLine(0, "t1", "0");
    expect(screen.getByRole("alert")).toHaveTextContent(/必须大于 0.00/);

    fillLine(0, "t1", "12.345");
    expect(screen.getByRole("alert")).toHaveTextContent(/最多两位小数/);

    fillLine(0, "t1", "100");
    fireEvent.click(screen.getByRole("button", { name: "添加任务行" }));
    fillLine(1, "t1", "100");
    expect(screen.getByRole("alert")).toHaveTextContent(/同一 WBS 任务只能填写一行/);
  });

  it("提交前二次确认并说明不代表付款、余额不自动分配", async () => {
    render(<LaborAllocationPanel projectId="p1" />);
    await openDraft();
    fillLine(0, "t1", "3000");
    fireEvent.click(screen.getByRole("button", { name: "提交人工费分摊" }));
    const dialog = screen.getByTestId("confirm-dialog");
    expect(within(dialog).getByText(/不可修改，也不代表付款/)).toBeInTheDocument();
    expect(within(dialog).getByText(/不会被自动分配/)).toBeInTheDocument();
    expect(api.createLaborAllocation).not.toHaveBeenCalled();
  });

  it("成功后提示并刷新支出分摊状态、发出汇总刷新事件", async () => {
    const listener = vi.fn();
    window.addEventListener("labor-cost-allocations-updated", listener);
    render(<LaborAllocationPanel projectId="p1" />);
    await openDraft();
    fillLine(0, "t1", "3000");
    fireEvent.click(screen.getByRole("button", { name: "提交人工费分摊" }));
    fireEvent.click(
      within(screen.getByTestId("confirm-dialog")).getByRole("button", { name: "生成分摊记录" }),
    );
    await waitFor(() =>
      expect(api.createLaborAllocation).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({
          expense_id: "e1",
          wbs_task_id: "t1",
          amount: "3000",
          request_id: expect.any(String),
        }),
      ),
    );
    expect(await screen.findByText(/分摊到 WBS 任务 1.1/)).toBeInTheDocument();
    await waitFor(() => expect(api.listLaborAllocationExpenses).toHaveBeenCalledTimes(2));
    expect(listener).toHaveBeenCalled();
    window.removeEventListener("labor-cost-allocations-updated", listener);
  });

  it("失败后使用原 request_id 重试", async () => {
    vi.mocked(api.createLaborAllocation).mockRejectedValueOnce(new Error("网络超时"));
    render(<LaborAllocationPanel projectId="p1" />);
    await openDraft();
    fillLine(0, "t1", "3000");
    fireEvent.click(screen.getByRole("button", { name: "提交人工费分摊" }));
    const confirm = within(screen.getByTestId("confirm-dialog")).getByRole("button", {
      name: "生成分摊记录",
    });
    fireEvent.click(confirm);
    expect(await screen.findByText(/分摊失败/)).toBeInTheDocument();
    fireEvent.click(confirm);
    await waitFor(() => expect(api.createLaborAllocation).toHaveBeenCalledTimes(2));
    const first = vi.mocked(api.createLaborAllocation).mock.calls[0][1].request_id;
    const second = vi.mocked(api.createLaborAllocation).mock.calls[1][1].request_id;
    expect(second).toBe(first);
  });

  it("项目切换清空选择、录入明细与错误状态", async () => {
    vi.mocked(api.createLaborAllocation).mockRejectedValueOnce(new Error("网络超时"));
    const { rerender } = render(<LaborAllocationPanel projectId="p1" />);
    await openDraft();
    fillLine(0, "t1", "3000");
    fireEvent.click(screen.getByRole("button", { name: "提交人工费分摊" }));
    fireEvent.click(
      within(screen.getByTestId("confirm-dialog")).getByRole("button", { name: "生成分摊记录" }),
    );
    await screen.findByText(/分摊失败/);

    vi.mocked(api.listLaborAllocationExpenses).mockResolvedValue({
      data: [expenseRow({ expense_id: "e9", expense_code: "EXP-9009", allocated_amount: "0.00", allocation_count: 0, status: "allocatable", status_label: "可分摊" })],
    });
    rerender(<LaborAllocationPanel projectId="p2" />);
    expect(screen.queryByText(/分摊失败/)).not.toBeInTheDocument();
    expect(screen.queryByTestId("confirm-dialog")).not.toBeInTheDocument();
    expect(screen.queryByText(/分摊明细：EXP-0001/)).not.toBeInTheDocument();
    await screen.findByText("EXP-9009");
    expect(screen.queryByText("EXP-0001")).not.toBeInTheDocument();
    await waitFor(() => expect(api.listLaborAllocationExpenses).toHaveBeenLastCalledWith("p2"));
  });

  it("展示每笔支出的分摊历史与来源状态", async () => {
    vi.mocked(api.getLaborAllocationExpense).mockResolvedValue({
      data: detail({
        records: [
          record(),
          record({ id: "a2", wbs_task_id: "t2", wbs_task_code: "1.2", wbs_task_name: "模板工程", amount: "500.00", source_changed: true, source_changed_reason: "成本支出金额已变化" }),
        ],
      }),
    });
    render(<LaborAllocationPanel projectId="p1" />);
    await openDraft();
    expect(screen.getByText("1.1 钢筋工程")).toBeInTheDocument();
    expect(screen.getByText("1.2 模板工程")).toBeInTheDocument();
    expect(screen.getAllByText("首层钢筋").length).toBeGreaterThan(0);
    expect(screen.getByText("来源已变更")).toBeInTheDocument();
    // 支出列表 1 条 + 分摊历史 2 条均保留工资来源编号
    expect(screen.getAllByText("WAG-0001", { selector: "td" })).toHaveLength(3);
  });

  it("支出不可分摊时提示来源已变更原因", async () => {
    vi.mocked(api.listLaborAllocationExpenses).mockResolvedValue({
      data: [
        expenseRow({
          status: "not_allocatable",
          status_label: "不可分摊",
          allocatable: false,
          source_changed: true,
          source_changed_reason: "成本支出金额已由 10000.00 变为 4000.00，已生成的分摊记录不会被自动改写",
        }),
      ],
    });
    render(<LaborAllocationPanel projectId="p1" />);
    expect(await screen.findByText(/成本支出金额已由 10000.00 变为 4000.00/)).toBeInTheDocument();
  });
});

describe("WbsLaborCostPanel", () => {
  beforeEach(() => {
    vi.mocked(api.getLaborAllocationSummary).mockReset();
    vi.mocked(api.getLaborAllocationSummary).mockResolvedValue({ data: summary() });
  });

  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
  });

  it("展示 WBS 任务人工费实际成本与来源明细", async () => {
    render(<WbsLaborCostPanel projectId="p1" />);
    expect(await screen.findByText("1.1 钢筋工程")).toBeInTheDocument();
    expect(screen.getByText("2,000.00", { selector: "td" })).toBeInTheDocument();
    expect(screen.getByText(/EXP-0001 · 2,000.00 元 · 工资 WAG-0001/)).toBeInTheDocument();
    expect(screen.getByText("8,000.00")).toBeInTheDocument();
    expect(screen.getByText("1 条")).toBeInTheDocument();
  });

  it("项目切换后重新加载新项目汇总", async () => {
    const { rerender } = render(<WbsLaborCostPanel projectId="p1" />);
    await screen.findByText("1.1 钢筋工程");
    vi.mocked(api.getLaborAllocationSummary).mockResolvedValue({
      data: summary({
        project_id: "p2",
        tasks: [],
        allocation_count: 0,
        allocated_amount: "0.00",
        unallocated_amount: "0.00",
        confirmed_labor_expense_amount: "0.00",
      }),
    });
    rerender(<WbsLaborCostPanel projectId="p2" />);
    expect(await screen.findByText("暂无 WBS 任务人工费成本")).toBeInTheDocument();
    expect(screen.queryByText("1.1 钢筋工程")).not.toBeInTheDocument();
    await waitFor(() => expect(api.getLaborAllocationSummary).toHaveBeenLastCalledWith("p2"));
  });
});
