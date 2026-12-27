import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ActualCostTrendPanel } from "@/app/(app)/cost/actual-cost-trend-panel";
import * as api from "@/lib/api-client";

vi.mock("@/lib/api-client", async (importOriginal) => {
  const original = await importOriginal<typeof import("@/lib/api-client")>();
  return {
    ...original,
    getActualCostTrend: vi.fn(),
    getActualCostMonthlyDetails: vi.fn(),
  };
});

function trend(): api.ActualCostTrend {
  const base: api.TrendMonthItem = {
    month: "2026-02",
    material_cost: "1000.00",
    labor_cost: "500.00",
    subcontract_cost: "0.00",
    actual_cost: "1500.00",
    cumulative_material_cost: "1000.00",
    cumulative_labor_cost: "500.00",
    cumulative_subcontract_cost: "0.00",
    cumulative_actual_cost: "1500.00",
    material_record_count: 1,
    labor_record_count: 1,
    subcontract_expense_count: 0,
    material_reversal_amount: "0.00",
    month_increase: false,
    previous_active_month: null,
    previous_month_amount: null,
    increase_amount: null,
    increase_percent: null,
    increase_note: "",
  };
  return {
    project_id: "p1",
    currency: "CNY",
    start_month: "2026-01",
    end_month: "2026-03",
    month_count: 2,
    monthly_items: [base, { ...base, month: "2026-03", material_cost: "0.00", labor_cost: "0.00", actual_cost: "0.00", cumulative_actual_cost: "1500.00" }],
    material_total: "1000.00",
    labor_total: "500.00",
    subcontract_total: "0.00",
    actual_cost_total: "1500.00",
    cumulative_total: "1500.00",
    peak_month: "2026-02",
    peak_month_amount: "1500.00",
    active_month_count: 1,
    increase_months: [],
    growth_threshold_percent: "30",
    material_record_count: 1,
    labor_record_count: 1,
    subcontract_expense_count: 0,
    material_reversal_amount: "0.00",
    excluded_source_changed_labor_count: 0,
    excluded_source_changed_labor_amount: "0.00",
    excluded_draft_subcontract_count: 0,
    excluded_draft_subcontract_amount: "0.00",
    excluded_cancelled_subcontract_count: 0,
    excluded_cancelled_subcontract_amount: "0.00",
    date_issues: [],
    date_issue_count: 0,
    date_issue_amount: "0.00",
    outside_range_material_cost: "0.00",
    outside_range_labor_cost: "0.00",
    outside_range_subcontract_cost: "0.00",
    trend_rule: "按自然月升序统计综合实际成本。",
    date_semantics: "材料 log_date；人工费 spent_on。",
    boundary: "只读。",
  };
}

function materialRow(overrides: Partial<api.MonthlyMaterialDetail> = {}): api.MonthlyMaterialDetail {
  return {
    allocation_id: "m1",
    site_log_id: "log-1",
    log_no: "LOG-2026-0210",
    log_date: "2026-02-10",
    usage_record_id: "u1",
    movement_id: "mv1",
    material_id: "mat1",
    material_code: "M-01",
    material_name: "钢筋",
    specification: "HRB400",
    unit: "吨",
    quantity: "10.000",
    unit_price: "100.00",
    amount: "1000.00",
    reversed_quantity: "2.000",
    reversed_amount: "200.00",
    net_amount: "800.00",
    source: "材料实际消耗成本归集记录",
    created_at: "2026-02-10T08:00:00",
    wbs_task_id: "t1",
    wbs_task_code: "3.1",
    wbs_task_name: "主体结构",
    wbs_allocated: true,
    reversal_ids: ["r1"],
    reversal_reasons: ["现场退回"],
    ...overrides,
  };
}

function laborRow(overrides: Partial<api.MonthlyLaborDetail> = {}): api.MonthlyLaborDetail {
  return {
    allocation_id: "l1",
    expense_id: "e1",
    expense_code: "EXP-001",
    expense_name: "人工费-李四",
    spent_on: "2026-02-28",
    subject_code: "01",
    subject_name: "人工费",
    amount: "500.00",
    wage_id: "w1",
    wage_code: "W-001",
    labor_conversion_id: "c1",
    wbs_task_id: "t1",
    wbs_task_code: "3.1",
    wbs_task_name: "主体结构",
    wbs_allocated: true,
    source_changed: false,
    source_changed_reason: "",
    counted: true,
    created_at: "2026-02-28T09:00:00",
    ...overrides,
  };
}

function details(overrides: Partial<api.ActualCostMonthlyDetails> = {}): api.ActualCostMonthlyDetails {
  return {
    project_id: "p1",
    month: "2026-02",
    currency: "CNY",
    material_total: "800.00",
    labor_total: "500.00",
    subcontract_total: "0.00",
    actual_cost_total: "1300.00",
    material_record_count: 1,
    labor_record_count: 1,
    subcontract_expense_count: 0,
    material_original_total: "1000.00",
    material_reversal_total: "200.00",
    material_reversal_count: 1,
    unallocated_material_total: "0.00",
    unallocated_labor_total: "0.00",
    unallocated_subcontract_total: "0.00",
    allocated_subcontract_total: "0.00",
    pending_allocation_subcontract_total: "0.00",
    pending_allocation_subcontract_count: 0,
    source_changed_labor_count: 0,
    source_changed_labor_amount: "0.00",
    material_details: [materialRow()],
    labor_details: [laborRow()],
    subcontract_details: [],
    source_changed_labor_details: [],
    excluded_subcontract_details: [],
    date_issues: [],
    date_issue_count: 0,
    date_issue_amount: "0.00",
    trend_consistent: true,
    trend_material_cost: "800.00",
    trend_labor_cost: "500.00",
    trend_subcontract_cost: "0.00",
    trend_actual_cost: "1300.00",
    detail_rule: "与 026 趋势口径一致。",
    boundary: "只读。",
    ...overrides,
  };
}

async function openDetails(month = "2026-02") {
  render(<ActualCostTrendPanel projectId="p1" />);
  await waitFor(() => expect(screen.getByLabelText(`查看 ${month} 明细`)).toBeInTheDocument());
  fireEvent.click(screen.getByLabelText(`查看 ${month} 明细`));
  await waitFor(() => expect(screen.getByLabelText("月度成本明细")).toBeInTheDocument());
}

describe("ActualCostTrendPanel 月度明细穿透", () => {
  beforeEach(() => {
    vi.mocked(api.getActualCostTrend).mockReset();
    vi.mocked(api.getActualCostMonthlyDetails).mockReset();
    vi.mocked(api.getActualCostTrend).mockResolvedValue({ data: trend() });
    vi.mocked(api.getActualCostMonthlyDetails).mockResolvedValue({ data: details() });
  });

  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
  });

  it("每月提供明细入口", async () => {
    render(<ActualCostTrendPanel projectId="p1" />);
    await waitFor(() => expect(screen.getByLabelText("查看 2026-02 明细")).toBeInTheDocument());
    expect(screen.getByLabelText("查看 2026-03 明细")).toBeInTheDocument();
    expect(api.getActualCostMonthlyDetails).not.toHaveBeenCalled();
  });

  it("点击月份加载对应明细", async () => {
    await openDetails();
    expect(api.getActualCostMonthlyDetails).toHaveBeenCalledWith("p1", "2026-02");
    expect(screen.getByText("2026-02 综合实际成本明细")).toBeInTheDocument();
    expect(screen.getByLabelText("月度明细口径")).toHaveTextContent("与 026 月度趋势金额一致");
  });

  it("材料明细显示名称、规格、数量、单价、净额、日志与 WBS", async () => {
    await openDetails();
    const row = screen.getByLabelText("材料明细-m1");
    expect(row).toHaveTextContent("钢筋 HRB400");
    expect(row).toHaveTextContent("数量 10.000");
    expect(row).toHaveTextContent("单价 100.00");
    expect(row).toHaveTextContent("净额 800.00");
    expect(row).toHaveTextContent("LOG-2026-0210");
    expect(row).toHaveTextContent("3.1 主体结构");
  });

  it("人工费明细显示支出、日期、科目、工资来源与状态", async () => {
    await openDetails();
    const row = screen.getByLabelText("人工费明细-l1");
    expect(row).toHaveTextContent("EXP-001");
    expect(row).toHaveTextContent("支出日期 2026-02-28");
    expect(row).toHaveTextContent("科目 01 人工费");
    expect(row).toHaveTextContent("分摊 500.00");
    expect(row).toHaveTextContent("工资来源 W-001");
    expect(row).toHaveTextContent("来源有效");
  });

  it("冲正信息显示原金额、冲正金额与原因", async () => {
    await openDetails();
    const row = screen.getByLabelText("材料明细-m1");
    expect(row).toHaveTextContent("原金额 1,000.00");
    expect(row).toHaveTextContent("冲正 200.00");
    expect(row).toHaveTextContent("冲正原因：现场退回");
  });

  it("来源已变更人工费明确标识不计入有效成本", async () => {
    vi.mocked(api.getActualCostMonthlyDetails).mockResolvedValue({
      data: details({
        labor_details: [],
        labor_record_count: 0,
        labor_total: "0.00",
        source_changed_labor_count: 1,
        source_changed_labor_amount: "500.00",
        source_changed_labor_details: [
          laborRow({ source_changed: true, counted: false, source_changed_reason: "成本支出金额已变更" }),
        ],
      }),
    });
    await openDetails();
    const changed = screen.getByLabelText("来源已变更人工费-l1");
    expect(changed).toHaveTextContent("不计入有效成本");
    expect(changed).toHaveTextContent("成本支出金额已变更");
    expect(screen.queryByLabelText("人工费明细-l1")).toBeNull();
  });

  it("展示未分配成本与无法追溯记录", async () => {
    vi.mocked(api.getActualCostMonthlyDetails).mockResolvedValue({
      data: details({
        unallocated_material_total: "300.00",
        unallocated_labor_total: "120.00",
        material_details: [materialRow({ wbs_allocated: false, wbs_task_id: null, wbs_task_code: "", wbs_task_name: "" })],
        date_issues: [
          { cost_type: "labor", reason: "来源成本支出缺少有效业务日期（spent_on）", record_id: "l9", amount: "80.00", source_id: "e9", wbs_task_id: null },
        ],
        date_issue_count: 1,
        date_issue_amount: "80.00",
      }),
    });
    await openDetails();
    const block = screen.getByLabelText("未归属与异常");
    expect(block).toHaveTextContent("未分配 WBS 材料成本 300.00");
    expect(block).toHaveTextContent("未分配 WBS 人工费 120.00");
    expect(screen.getByLabelText("材料明细-m1")).toHaveTextContent("未分配 WBS");
    expect(screen.getByLabelText("无法追溯-l9")).toHaveTextContent("缺少有效业务日期");
  });

  it("切换月份重新加载明细", async () => {
    await openDetails();
    fireEvent.click(screen.getByLabelText("查看 2026-03 明细"));
    await waitFor(() =>
      expect(api.getActualCostMonthlyDetails).toHaveBeenLastCalledWith("p1", "2026-03"),
    );
    expect(screen.getByText("2026-03 综合实际成本明细")).toBeInTheDocument();
  });

  it("关闭明细", async () => {
    await openDetails();
    fireEvent.click(screen.getByRole("button", { name: "关闭明细" }));
    await waitFor(() => expect(screen.queryByLabelText("月度成本明细")).toBeNull());
  });

  it("空明细显示空状态", async () => {
    vi.mocked(api.getActualCostMonthlyDetails).mockResolvedValue({
      data: details({
        material_details: [],
        labor_details: [],
        material_record_count: 0,
        labor_record_count: 0,
        material_total: "0.00",
        labor_total: "0.00",
        actual_cost_total: "0.00",
        material_original_total: "0.00",
        material_reversal_total: "0.00",
        material_reversal_count: 0,
      }),
    });
    await openDetails();
    expect(screen.getByLabelText("月度明细空状态")).toHaveTextContent("没有综合实际成本记录");
  });

  it("明细加载失败并可重试", async () => {
    vi.mocked(api.getActualCostMonthlyDetails).mockRejectedValueOnce(new Error("服务不可用"));
    await openDetails();
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("2026-02 成本明细加载失败");
    vi.mocked(api.getActualCostMonthlyDetails).mockResolvedValue({ data: details() });
    fireEvent.click(screen.getByRole("button", { name: "重试" }));
    await waitFor(() => expect(screen.getByLabelText("材料明细-m1")).toBeInTheDocument());
  });

  it("项目切换清空旧项目明细", async () => {
    const { rerender } = render(<ActualCostTrendPanel projectId="p1" />);
    await waitFor(() => expect(screen.getByLabelText("查看 2026-02 明细")).toBeInTheDocument());
    fireEvent.click(screen.getByLabelText("查看 2026-02 明细"));
    await waitFor(() => expect(screen.getByLabelText("材料明细-m1")).toBeInTheDocument());
    rerender(<ActualCostTrendPanel projectId="p2" />);
    expect(screen.queryByLabelText("月度成本明细")).toBeNull();
    await waitFor(() =>
      expect(api.getActualCostTrend).toHaveBeenLastCalledWith("p2", { startMonth: "", endMonth: "" }),
    );
  });

  it("成本事件同时刷新趋势与已打开的明细", async () => {
    await openDetails();
    await waitFor(() => expect(api.getActualCostMonthlyDetails).toHaveBeenCalledTimes(1));
    act(() => {
      window.dispatchEvent(
        new CustomEvent("material-cost-allocations-updated", { detail: { projectId: "p1" } }),
      );
    });
    await waitFor(() => expect(api.getActualCostMonthlyDetails).toHaveBeenCalledTimes(2));
    expect(api.getActualCostMonthlyDetails).toHaveBeenLastCalledWith("p1", "2026-02");
  });
});

