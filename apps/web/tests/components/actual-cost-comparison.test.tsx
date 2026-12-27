import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ActualCostComparisonPanel } from "@/app/(app)/cost/actual-cost-comparison-panel";
import * as api from "@/lib/api-client";

vi.mock("@/lib/api-client", async (importOriginal) => {
  const original = await importOriginal<typeof import("@/lib/api-client")>();
  return {
    ...original,
    getActualCostTrend: vi.fn(),
    getActualCostMonthlyDetails: vi.fn(),
  };
});

function monthItem(
  month: string,
  material: string,
  labor: string,
  overrides: Partial<api.TrendMonthItem> = {},
): api.TrendMonthItem {
  const actual = (Number(material) + Number(labor)).toFixed(2);
  return {
    month,
    material_cost: material,
    labor_cost: labor,
    subcontract_cost: "0.00",
    actual_cost: actual,
    cumulative_material_cost: material,
    cumulative_labor_cost: labor,
    cumulative_subcontract_cost: "0.00",
    cumulative_actual_cost: actual,
    material_record_count: Number(material) > 0 ? 1 : 0,
    labor_record_count: Number(labor) > 0 ? 1 : 0,
    subcontract_expense_count: 0,
    material_reversal_amount: "0.00",
    month_increase: false,
    previous_active_month: null,
    previous_month_amount: null,
    increase_amount: null,
    increase_percent: null,
    increase_note: "",
    ...overrides,
  };
}

function trend(
  items: api.TrendMonthItem[],
  overrides: Partial<api.ActualCostTrend> = {},
): api.ActualCostTrend {
  const total = items.reduce((acc, item) => acc + Number(item.actual_cost), 0).toFixed(2);
  return {
    project_id: "p1",
    currency: "CNY",
    start_month: items[0]?.month ?? "2026-01",
    end_month: items[items.length - 1]?.month ?? "2026-03",
    month_count: items.length,
    monthly_items: items,
    material_total: "0.00",
    labor_total: "0.00",
    subcontract_total: "0.00",
    actual_cost_total: total,
    cumulative_total: total,
    peak_month: null,
    peak_month_amount: null,
    active_month_count: items.filter((item) => Number(item.actual_cost) !== 0).length,
    increase_months: items.filter((item) => item.month_increase).map((item) => item.month),
    growth_threshold_percent: "30.00",
    material_record_count: 0,
    labor_record_count: 0,
    subcontract_expense_count: 0,
    material_reversal_amount: "300.00",
    excluded_source_changed_labor_count: 2,
    excluded_source_changed_labor_amount: "700.00",
    excluded_draft_subcontract_count: 0,
    excluded_draft_subcontract_amount: "0.00",
    excluded_cancelled_subcontract_count: 0,
    excluded_cancelled_subcontract_amount: "0.00",
    date_issues: [
      { cost_type: "material", reason: "材料归集记录缺少有效业务日期（log_date）", count: 1, amount: "88.00" },
    ],
    date_issue_count: 1,
    date_issue_amount: "88.00",
    outside_range_material_cost: "120.00",
    outside_range_labor_cost: "80.00",
    outside_range_subcontract_cost: "0.00",
    trend_rule: "按业务日期归入自然月；材料取 log_date，人工费取来源成本支出 spent_on。",
    date_semantics: "材料 log_date；人工费 spent_on。",
    boundary: "只读接口，金额以服务进程内存数据为准。",
    ...overrides,
  };
}

function details(month: string, overrides: Partial<api.ActualCostMonthlyDetails> = {}): api.ActualCostMonthlyDetails {
  return {
    project_id: "p1",
    month,
    currency: "CNY",
    material_total: "0.00",
    labor_total: "0.00",
    subcontract_total: "0.00",
    actual_cost_total: "0.00",
    material_record_count: 0,
    labor_record_count: 0,
    subcontract_expense_count: 0,
    material_original_total: "0.00",
    material_reversal_total: "0.00",
    material_reversal_count: 0,
    unallocated_material_total: "0.00",
    unallocated_labor_total: "0.00",
    unallocated_subcontract_total: "0.00",
    allocated_subcontract_total: "0.00",
    pending_allocation_subcontract_total: "0.00",
    pending_allocation_subcontract_count: 0,
    source_changed_labor_count: 0,
    source_changed_labor_amount: "0.00",
    material_details: [],
    labor_details: [],
    subcontract_details: [],
    source_changed_labor_details: [],
    excluded_subcontract_details: [],
    date_issues: [],
    date_issue_count: 0,
    date_issue_amount: "0.00",
    trend_consistent: true,
    trend_material_cost: "0.00",
    trend_labor_cost: "0.00",
    trend_subcontract_cost: "0.00",
    trend_actual_cost: "0.00",
    detail_rule: "与 026 趋势口径一致。",
    boundary: "只读。",
    ...overrides,
  };
}

const DEFAULT_ITEMS = [
  monthItem("2026-01", "1000.00", "500.00"),
  monthItem("2026-02", "1500.00", "500.00", { month_increase: true }),
  monthItem("2026-03", "0.00", "0.00"),
];

function setDefaultMocks() {
  vi.mocked(api.getActualCostTrend).mockResolvedValue({ data: trend(DEFAULT_ITEMS) });
  vi.mocked(api.getActualCostMonthlyDetails).mockImplementation(async (_projectId, month) => ({
    data: details(month),
  }));
}

async function generate(start = "2026-01", end = "2026-03") {
  fireEvent.change(screen.getByLabelText("对比开始月份"), { target: { value: start } });
  fireEvent.change(screen.getByLabelText("对比结束月份"), { target: { value: end } });
  fireEvent.click(screen.getByRole("button", { name: "生成对比分析" }));
  await waitFor(() => expect(screen.getByLabelText("月度成本对比表")).toBeInTheDocument());
}

describe("ActualCostComparisonPanel 月度成本对比分析", () => {
  beforeEach(() => {
    vi.mocked(api.getActualCostTrend).mockReset();
    vi.mocked(api.getActualCostMonthlyDetails).mockReset();
    setDefaultMocks();
  });

  afterEach(async () => {
    cleanup();
    // 冲刷上一个用例残留的异步明细请求，避免计入下一个用例的调用次数。
    await new Promise((resolve) => setTimeout(resolve, 0));
    vi.restoreAllMocks();
    vi.clearAllMocks();
  });

  /** 展开某月明细并等待明细数据真正加载完成（明细按需加载，不再随分析生成预加载）。 */
  async function expandMonth(month: string) {
    fireEvent.click(screen.getByRole("button", { name: `查看 ${month} 明细` }));
    await waitFor(
      () => {
        const block = screen.queryByLabelText(`月度明细-${month}`);
        expect(block).not.toBeNull();
        const settled =
          block!.querySelector(`[aria-label="明细汇总-${month}"]`) !== null ||
          block!.querySelector(`[aria-label="月度明细空状态-${month}"]`) !== null ||
          block!.querySelector('[role="alert"]') !== null;
        expect(settled).toBe(true);
      },
      { timeout: 2000 },
    );
  }

  it("正常月份区间查询只调用趋势，生成时不请求任何月份明细", async () => {
    render(<ActualCostComparisonPanel projectId="p1" />);
    expect(screen.getByLabelText("对比分析空状态")).toBeInTheDocument();
    expect(api.getActualCostTrend).not.toHaveBeenCalled();
    await generate();
    expect(api.getActualCostTrend).toHaveBeenCalledWith("p1", { startMonth: "2026-01", endMonth: "2026-03" });
    expect(api.getActualCostMonthlyDetails).toHaveBeenCalledTimes(0);
    expect(screen.getByLabelText("对比分析范围")).toHaveTextContent("分析区间 2026-01 ~ 2026-03");
  });

  it("开始月份晚于结束月份时提示校验错误且不请求", () => {
    render(<ActualCostComparisonPanel projectId="p1" />);
    fireEvent.change(screen.getByLabelText("对比开始月份"), { target: { value: "2026-05" } });
    fireEvent.change(screen.getByLabelText("对比结束月份"), { target: { value: "2026-02" } });
    fireEvent.click(screen.getByRole("button", { name: "生成对比分析" }));
    expect(screen.getByLabelText("区间校验错误")).toHaveTextContent("不能晚于结束月份");
    expect(api.getActualCostTrend).not.toHaveBeenCalled();
  });

  it("修改区间后不把旧结果当成新查询结果", async () => {
    render(<ActualCostComparisonPanel projectId="p1" />);
    await generate();
    fireEvent.change(screen.getByLabelText("对比结束月份"), { target: { value: "2026-06" } });
    expect(screen.getByLabelText("区间未应用提示")).toHaveTextContent("当前展示的仍是 2026-01 ~ 2026-03 的结果");
    expect(screen.getByLabelText("对比分析范围")).toHaveTextContent("2026-01 ~ 2026-03");
  });

  it("月度三项金额按后端结果展示", async () => {
    render(<ActualCostComparisonPanel projectId="p1" />);
    await generate();
    const jan = screen.getByLabelText("对比月份-2026-01");
    expect(jan).toHaveTextContent("1,000.00");
    expect(jan).toHaveTextContent("500.00");
    expect(jan).toHaveTextContent("1,500.00");
  });

  it("环比金额与变化率基于上月计算", async () => {
    render(<ActualCostComparisonPanel projectId="p1" />);
    await generate();
    const feb = screen.getByLabelText("对比月份-2026-02");
    expect(feb).toHaveTextContent("+500.00");
    expect(feb).toHaveTextContent("+33.33%");
  });

  it("上月为零时显示不可计算，不产生 Infinity 或 NaN", async () => {
    vi.mocked(api.getActualCostTrend).mockResolvedValue({
      data: trend([monthItem("2026-01", "0.00", "0.00"), monthItem("2026-02", "800.00", "200.00")]),
    });
    render(<ActualCostComparisonPanel projectId="p1" />);
    await generate("2026-01", "2026-02");
    const feb = screen.getByLabelText("对比月份-2026-02");
    expect(feb).toHaveTextContent("不可计算（上月为零）");
    expect(document.body.textContent).not.toMatch(/Infinity|NaN/);
  });

  it("首月显示无上月对比", async () => {
    render(<ActualCostComparisonPanel projectId="p1" />);
    await generate();
    const jan = screen.getByLabelText("对比月份-2026-01");
    expect(jan).toHaveTextContent("无上月对比");
    expect(screen.getByLabelText("变化贡献-2026-01")).toHaveTextContent("无上月对比，不做变化归因");
  });

  it("空月份区分确实无成本与明细缺失", async () => {
    vi.mocked(api.getActualCostMonthlyDetails).mockImplementation(async (_projectId, month) => {
      if (month === "2026-03") throw new Error("明细服务不可用");
      return { data: details(month) };
    });
    render(<ActualCostComparisonPanel projectId="p1" />);
    await generate();
    // 明细按需加载：未展开时只能“无法确认”，不会请求明细。
    expect(api.getActualCostMonthlyDetails).toHaveBeenCalledTimes(0);
    expect(screen.getByLabelText("空月份-2026-03")).toHaveTextContent("明细接口未返回数据，不能判定为无成本");
    await expandMonth("2026-03");
    expect(screen.getByLabelText("空月份-2026-03")).toHaveTextContent("明细接口未返回数据，不能判定为无成本");
    cleanup();
    setDefaultMocks();
    render(<ActualCostComparisonPanel projectId="p1" />);
    await generate();
    await expandMonth("2026-03");
    await waitFor(
      () => expect(screen.getByLabelText("空月份-2026-03")).toHaveTextContent("确实无有效成本记录"),
      { timeout: 2000 },
    );
  });

  describe("空月份状态判定回归（FIX-01）", () => {
    it("金额为0且明细成功、记录数为0时显示无有效成本记录", async () => {
      render(<ActualCostComparisonPanel projectId="p1" />);
      await generate();
      await expandMonth("2026-03");
      await waitFor(
        () => expect(screen.getByLabelText("空月份-2026-03")).toHaveTextContent("确实无有效成本记录"),
        { timeout: 2000 },
      );
      expect(screen.getByLabelText("对比月份-2026-03")).toHaveTextContent("无有效成本记录");
    });

    it("金额为0但明细接口失败时显示无法确认，不显示无成本记录", async () => {
      vi.mocked(api.getActualCostMonthlyDetails).mockImplementation(async (_projectId, month) => {
        if (month === "2026-03") throw new Error("明细服务不可用");
        return { data: details(month) };
      });
      render(<ActualCostComparisonPanel projectId="p1" />);
      await generate();
      await expandMonth("2026-03");
      const row = screen.getByLabelText("对比月份-2026-03");
      expect(row).toHaveTextContent("无法确认");
      expect(row).not.toHaveTextContent("无有效成本记录");
      const block = screen.getByLabelText("空月份-2026-03");
      expect(block).toHaveTextContent("明细接口未返回数据，不能判定为无成本");
      expect(block).not.toHaveTextContent("确实无有效成本记录");
    });

    it("金额为0但明细成功且记录数不为0时不得显示无成本记录", async () => {
      vi.mocked(api.getActualCostMonthlyDetails).mockImplementation(async (_projectId, month) => ({
        data:
          month === "2026-03"
            ? details(month, {
                material_record_count: 1,
                labor_record_count: 0,
                material_original_total: "500.00",
                material_reversal_total: "500.00",
              })
            : details(month),
      }));
      render(<ActualCostComparisonPanel projectId="p1" />);
      await generate();
      await expandMonth("2026-03");
      const row = screen.getByLabelText("对比月份-2026-03");
      expect(row).toHaveTextContent("无法确认");
      expect(row).not.toHaveTextContent("无有效成本记录");
      await waitFor(
        () =>
          expect(screen.getByLabelText("空月份-2026-03")).toHaveTextContent(
            "明细接口返回该月仍有材料或人工费记录",
          ),
        { timeout: 2000 },
      );
      expect(screen.getByLabelText("空月份-2026-03")).not.toHaveTextContent("确实无有效成本记录");
    });

    it("明细接口失败时月度表格与空月份披露区域状态一致", async () => {
      vi.mocked(api.getActualCostMonthlyDetails).mockImplementation(async () => {
        throw new Error("明细服务不可用");
      });
      render(<ActualCostComparisonPanel projectId="p1" />);
      await generate();
      expect(screen.getByLabelText("对比月份-2026-03")).toHaveTextContent("无法确认");
      expect(screen.getByLabelText("空月份-2026-03")).toHaveTextContent("不能判定为无成本");
      expect(document.body.textContent).not.toMatch(/无成本记录/);
    });
  });

  it("材料冲正与有效人工费口径说明", async () => {
    render(<ActualCostComparisonPanel projectId="p1" />);
    await generate();
    const block = screen.getByLabelText("对比口径披露");
    expect(block).toHaveTextContent("材料冲正回原归集月份扣减");
    expect(block).toHaveTextContent("300.00");
    expect(screen.getByLabelText("月度成本对比分析")).toHaveTextContent("材料实际成本净额 + 有效人工费");
  });

  it("来源已变更人工费披露且不计入有效成本", async () => {
    render(<ActualCostComparisonPanel projectId="p1" />);
    await generate();
    expect(screen.getByLabelText("对比口径披露")).toHaveTextContent(
      "来源已变更人工费 2 条（700.00）不计入有效人工费",
    );
  });

  it("未分配 WBS 成本披露仍计入实际成本", async () => {
    render(<ActualCostComparisonPanel projectId="p1" />);
    await generate();
    expect(screen.getByLabelText("对比口径披露")).toHaveTextContent(
      "未分配 WBS 的有效成本仍计入项目实际成本",
    );
  });

  it("日期异常披露并注明未计入任何月份", async () => {
    render(<ActualCostComparisonPanel projectId="p1" />);
    await generate();
    const block = screen.getByLabelText("对比口径披露");
    expect(block).toHaveTextContent("日期缺失或无法追溯 1 条（88.00）未计入任何月份");
    expect(block).toHaveTextContent("缺少有效业务日期");
    expect(block).toHaveTextContent("不是项目全生命周期累计");
  });

  it("项目切换清空旧结果", async () => {
    const { rerender } = render(<ActualCostComparisonPanel projectId="p1" />);
    await generate();
    rerender(<ActualCostComparisonPanel projectId="p2" />);
    expect(screen.queryByLabelText("月度成本对比表")).toBeNull();
    expect(screen.getByLabelText("对比分析空状态")).toBeInTheDocument();
  });

  it("加载失败显示错误并支持重试", async () => {
    vi.mocked(api.getActualCostTrend).mockRejectedValueOnce(new Error("趋势服务不可用"));
    render(<ActualCostComparisonPanel projectId="p1" />);
    fireEvent.change(screen.getByLabelText("对比开始月份"), { target: { value: "2026-01" } });
    fireEvent.change(screen.getByLabelText("对比结束月份"), { target: { value: "2026-03" } });
    fireEvent.click(screen.getByRole("button", { name: "生成对比分析" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("2026-01 ~ 2026-03 对比分析加载失败");
    fireEvent.click(screen.getByRole("button", { name: "重试" }));
    await waitFor(() => expect(screen.getByLabelText("月度成本对比表")).toBeInTheDocument());
  });

  it("手动刷新沿用已应用区间", async () => {
    render(<ActualCostComparisonPanel projectId="p1" />);
    await generate();
    const calls = vi.mocked(api.getActualCostTrend).mock.calls.length;
    fireEvent.change(screen.getByLabelText("对比结束月份"), { target: { value: "2026-09" } });
    fireEvent.click(screen.getByRole("button", { name: "刷新对比分析" }));
    await waitFor(() => expect(vi.mocked(api.getActualCostTrend).mock.calls.length).toBe(calls + 1));
    expect(api.getActualCostTrend).toHaveBeenLastCalledWith("p1", {
      startMonth: "2026-01",
      endMonth: "2026-03",
    });
  });

  it("本项目成本事件刷新，其他项目事件忽略", async () => {
    render(<ActualCostComparisonPanel projectId="p1" />);
    await generate();
    const calls = vi.mocked(api.getActualCostTrend).mock.calls.length;
    act(() => {
      window.dispatchEvent(new CustomEvent("material-cost-allocations-updated", { detail: { projectId: "p2" } }));
    });
    await waitFor(() => expect(vi.mocked(api.getActualCostTrend).mock.calls.length).toBe(calls));
    act(() => {
      window.dispatchEvent(new CustomEvent("labor-cost-allocations-updated", { detail: { projectId: "p1" } }));
    });
    await waitFor(() => expect(vi.mocked(api.getActualCostTrend).mock.calls.length).toBe(calls + 1));
  });

  it("加载中禁止重复提交", async () => {
    let release: () => void = () => {};
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    vi.mocked(api.getActualCostTrend).mockImplementation(async () => {
      await gate;
      return { data: trend(DEFAULT_ITEMS) };
    });
    render(<ActualCostComparisonPanel projectId="p1" />);
    fireEvent.change(screen.getByLabelText("对比开始月份"), { target: { value: "2026-01" } });
    fireEvent.change(screen.getByLabelText("对比结束月份"), { target: { value: "2026-03" } });
    fireEvent.click(screen.getByRole("button", { name: "生成对比分析" }));
    const submit = screen.getByRole("button", { name: "分析中…" });
    expect(submit).toBeDisabled();
    fireEvent.click(submit);
    expect(api.getActualCostTrend).toHaveBeenCalledTimes(1);
    await act(async () => {
      release();
    });
    await waitFor(() => expect(screen.getByLabelText("月度成本对比表")).toBeInTheDocument());
  });

  it("趋势图带单位与文字图例，下降如实展示", async () => {
    vi.mocked(api.getActualCostTrend).mockResolvedValue({
      data: trend([monthItem("2026-01", "2000.00", "1000.00"), monthItem("2026-02", "1200.00", "600.00")]),
    });
    render(<ActualCostComparisonPanel projectId="p1" />);
    await generate("2026-01", "2026-02");
    const chart = screen.getByLabelText("三项成本月度趋势");
    expect(chart).toHaveTextContent("单位：CNY");
    const legend = screen.getByLabelText("图例");
    expect(legend).toHaveTextContent("材料实际成本");
    expect(legend).toHaveTextContent("有效人工费");
    expect(legend).toHaveTextContent("综合实际成本");
    expect(screen.getByLabelText("对比月份-2026-02")).toHaveTextContent("环比下降");
    expect(screen.getByLabelText("有效人工费月度趋势")).toHaveTextContent(/成本下降.*不代表经营改善/);
    expect(screen.getByLabelText("变化贡献-2026-02")).toHaveTextContent("现有数据无法判断原因");
  });

  describe("月度明细穿透（P1-INTEGRATION-030）", () => {
    const MATERIAL_ROW: api.MonthlyMaterialDetail = {
      allocation_id: "mat-1",
      site_log_id: "log-1",
      log_no: "LOG-0210",
      log_date: "2026-02-10",
      usage_record_id: "usage-1",
      movement_id: "mv-1",
      material_id: "m-1",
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
      wbs_task_id: "t-1",
      wbs_task_code: "3.1",
      wbs_task_name: "主体结构",
      wbs_allocated: true,
      reversal_ids: ["rev-1"],
      reversal_reasons: ["现场退回"],
    };

    const LABOR_ROW: api.MonthlyLaborDetail = {
      allocation_id: "lab-1",
      expense_id: "exp-1",
      expense_code: "EXP-001",
      expense_name: "人工费-李四",
      spent_on: "2026-02-28",
      subject_code: "01",
      subject_name: "人工费",
      amount: "500.00",
      wage_id: "w-1",
      wage_code: "W-001",
      labor_conversion_id: "conv-1",
      wbs_task_id: "t-1",
      wbs_task_code: "3.1",
      wbs_task_name: "主体结构",
      wbs_allocated: true,
      source_changed: false,
      source_changed_reason: "",
      counted: true,
      created_at: "2026-02-28T09:00:00",
    };

    function richDetails(month: string): api.ActualCostMonthlyDetails {
      return details(month, {
        material_total: "800.00",
        labor_total: "500.00",
        actual_cost_total: "1300.00",
        material_record_count: 1,
        labor_record_count: 1,
        material_original_total: "1000.00",
        material_reversal_total: "200.00",
        material_reversal_count: 1,
        unallocated_material_total: "150.00",
        unallocated_labor_total: "0.00",
        source_changed_labor_count: 1,
        source_changed_labor_amount: "300.00",
        material_details: [MATERIAL_ROW],
        labor_details: [LABOR_ROW],
        source_changed_labor_details: [
          {
            ...LABOR_ROW,
            allocation_id: "lab-changed",
            source_changed: true,
            source_changed_reason: "支出金额已变更",
            counted: false,
          },
        ],
        date_issues: [
          {
            cost_type: "material",
            reason: "材料归集记录缺少有效业务日期（log_date）",
            record_id: "mat-9",
            amount: "50.00",
            source_id: "log-9",
            wbs_task_id: null,
          },
        ],
        date_issue_count: 1,
        date_issue_amount: "50.00",
      });
    }

    async function expand(month = "2026-01") {
      fireEvent.click(screen.getByRole("button", { name: `查看 ${month} 明细` }));
      await waitFor(() => expect(screen.getByLabelText(`月度明细-${month}`)).toBeInTheDocument());
    }

    it("点击查看明细才请求对应月份", async () => {
      render(<ActualCostComparisonPanel projectId="p1" />);
      await generate();
      const before = vi.mocked(api.getActualCostMonthlyDetails).mock.calls.length;
      fireEvent.click(screen.getByRole("button", { name: "查看 2026-02 明细" }));
      await waitFor(() =>
        expect(vi.mocked(api.getActualCostMonthlyDetails).mock.calls.length).toBe(before + 1),
      );
      expect(api.getActualCostMonthlyDetails).toHaveBeenLastCalledWith("p1", "2026-02");
    });

    it("展开与收起，多月份可独立展开", async () => {
      render(<ActualCostComparisonPanel projectId="p1" />);
      await generate();
      await expand("2026-01");
      expect(screen.getByLabelText("月度明细-2026-01")).toHaveTextContent("2026-01 综合实际成本明细（币种 CNY）");
      await expand("2026-02");
      expect(screen.getByLabelText("月度明细-2026-01")).toBeInTheDocument();
      expect(screen.getByLabelText("月度明细-2026-02")).toBeInTheDocument();
      fireEvent.click(screen.getByRole("button", { name: "收起 2026-01 明细" }));
      await waitFor(() => expect(screen.queryByLabelText("月度明细-2026-01")).toBeNull());
      expect(screen.getByLabelText("月度明细-2026-02")).toBeInTheDocument();
    });

    it("材料明细含来源、冲正、净额与 WBS", async () => {
      vi.mocked(api.getActualCostMonthlyDetails).mockImplementation(async (_p, month) => ({
        data: richDetails(month),
      }));
      render(<ActualCostComparisonPanel projectId="p1" />);
      await generate();
      await expand();
      const block = screen.getByLabelText("材料成本明细-2026-01");
      expect(block).toHaveTextContent("钢筋 HRB400");
      expect(block).toHaveTextContent("2026-02-10");
      expect(block).toHaveTextContent("LOG-0210");
      expect(block).toHaveTextContent("1,000.00");
      expect(block).toHaveTextContent("200.00（部分冲正）");
      expect(block).toHaveTextContent("800.00");
      expect(block).toHaveTextContent("3.1 主体结构");
      expect(block).toHaveTextContent("rev-1");
      expect(block).toHaveTextContent("现场退回");
    });

    it("人工费明细含支出编号、日期、金额、WBS 与工资来源", async () => {
      vi.mocked(api.getActualCostMonthlyDetails).mockImplementation(async (_p, month) => ({
        data: richDetails(month),
      }));
      render(<ActualCostComparisonPanel projectId="p1" />);
      await generate();
      await expand();
      const block = screen.getByLabelText("人工费明细-2026-01");
      expect(block).toHaveTextContent("EXP-001");
      expect(block).toHaveTextContent("2026-02-28");
      expect(block).toHaveTextContent("500.00");
      expect(block).toHaveTextContent("W-001");
      expect(block).toHaveTextContent("3.1 主体结构");
    });

    it("来源已变更人工费醒目标注不计入有效人工费", async () => {
      vi.mocked(api.getActualCostMonthlyDetails).mockImplementation(async (_p, month) => ({
        data: richDetails(month),
      }));
      render(<ActualCostComparisonPanel projectId="p1" />);
      await generate();
      await expand();
      const row = screen.getByLabelText("来源已变更-lab-changed");
      expect(row).toHaveTextContent("不计入有效人工费");
      expect(row).toHaveTextContent("支出金额已变更");
      expect(screen.getByLabelText("人工费明细-2026-01")).not.toHaveTextContent("lab-changed");
    });

    it("未分配 WBS 与日期异常记录单独披露", async () => {
      vi.mocked(api.getActualCostMonthlyDetails).mockImplementation(async (_p, month) => ({
        data: richDetails(month),
      }));
      render(<ActualCostComparisonPanel projectId="p1" />);
      await generate();
      await expand();
      expect(screen.getByLabelText("未分配WBS-2026-01")).toHaveTextContent("仍计入项目实际成本");
      expect(screen.getByLabelText("未分配WBS-2026-01")).toHaveTextContent("150.00");
      const issue = screen.getByLabelText("日期异常记录-mat-9");
      expect(issue).toHaveTextContent("缺少有效业务日期");
      expect(issue).toHaveTextContent("未计入任何月份");
    });

    it("成功但无记录显示真实空状态", async () => {
      render(<ActualCostComparisonPanel projectId="p1" />);
      await generate();
      await expand();
      expect(screen.getByLabelText("月度明细空状态-2026-01")).toHaveTextContent("未返回任何材料、人工费、专业分包费或异常记录");
    });

    it("请求失败显示错误并只重试当前月份", async () => {
      vi.mocked(api.getActualCostMonthlyDetails).mockImplementation(async (_p, month) => {
        if (month === "2026-01") throw new Error("明细服务不可用");
        return { data: details(month) };
      });
      render(<ActualCostComparisonPanel projectId="p1" />);
      await generate();
      fireEvent.click(screen.getByRole("button", { name: "查看 2026-01 明细" }));
      expect(await screen.findByRole("alert")).toHaveTextContent("2026-01 明细加载失败");
      const before = vi.mocked(api.getActualCostMonthlyDetails).mock.calls.length;
      vi.mocked(api.getActualCostMonthlyDetails).mockImplementation(async (_p, month) => ({
        data: details(month),
      }));
      fireEvent.click(screen.getByRole("button", { name: "重试 2026-01 明细" }));
      await waitFor(() => expect(screen.getByLabelText("月度明细空状态-2026-01")).toBeInTheDocument());
      expect(vi.mocked(api.getActualCostMonthlyDetails).mock.calls.length).toBe(before + 1);
    });

    it("已成功加载的月份重复展开不重复请求", async () => {
      render(<ActualCostComparisonPanel projectId="p1" />);
      await generate();
      await expand("2026-01");
      const before = vi.mocked(api.getActualCostMonthlyDetails).mock.calls.length;
      fireEvent.click(screen.getByRole("button", { name: "收起 2026-01 明细" }));
      await expand("2026-01");
      expect(vi.mocked(api.getActualCostMonthlyDetails).mock.calls.length).toBe(before);
    });

    it("项目切换清空展开状态与旧明细", async () => {
      const { rerender } = render(<ActualCostComparisonPanel projectId="p1" />);
      await generate();
      await expand("2026-01");
      rerender(<ActualCostComparisonPanel projectId="p2" />);
      expect(screen.queryByLabelText("月度明细-2026-01")).toBeNull();
      expect(screen.getByLabelText("对比分析空状态")).toBeInTheDocument();
    });

    it("快速切换项目时旧请求结果不污染新项目", async () => {
      const { rerender } = render(<ActualCostComparisonPanel projectId="p1" />);
      await generate();
      let release: () => void = () => {};
      const gate = new Promise<void>((resolve) => {
        release = resolve;
      });
      vi.mocked(api.getActualCostMonthlyDetails).mockImplementation(async (_p, month) => {
        await gate;
        return { data: details(month, { month }) };
      });
      fireEvent.click(screen.getByRole("button", { name: "查看 2026-01 明细" }));
      rerender(<ActualCostComparisonPanel projectId="p2" />);
      await act(async () => {
        release();
      });
      expect(screen.queryByLabelText("月度明细-2026-01")).toBeNull();
    });

    it("专业分包费明细展示已确认支出、WBS 未分配与未计入的草稿支出（043）", async () => {
      vi.mocked(api.getActualCostMonthlyDetails).mockImplementation(async (_p, month) => ({
        data: details(month, {
          subcontract_total: "900.00",
          subcontract_expense_count: 1,
          unallocated_subcontract_total: "900.00",
          pending_allocation_subcontract_total: "900.00",
          pending_allocation_subcontract_count: 1,
          actual_cost_total: "900.00",
          subcontract_details: [
            {
              expense_id: "e-sub",
              expense_code: "EXP-SUB-001",
              expense_name: "专业分包费-土方",
              subject_id: "s2",
              subject_code: "04",
              subject_name: "专业分包费",
              contract_id: "c1",
              amount: "900.00",
              spent_on: "2026-01-20",
              payee: "华建分包",
              confirmed_at: "2026-01-21T09:00:00",
              corrected: true,
              correction_count: 1,
              wbs_task_id: null,
              wbs_task_code: "",
              wbs_task_name: "",
              wbs_allocated: false,
              allocation_status: "unallocated",
              allocation_status_label: "待归集 WBS",
              allocation_record_id: null,
              allocation_count: 0,
              counted: true,
              created_at: "2026-01-20T10:00:00",
            },
          ],
          excluded_subcontract_details: [
            {
              expense_id: "e-draft",
              expense_code: "EXP-SUB-002",
              expense_name: "专业分包费-草稿",
              subject_id: "s2",
              subject_code: "04",
              subject_name: "专业分包费",
              contract_id: null,
              amount: "300.00",
              spent_on: "2026-01-21",
              payee: "",
              confirmed_at: "",
              corrected: false,
              correction_count: 0,
              wbs_task_id: null,
              wbs_task_code: "",
              wbs_task_name: "",
              wbs_allocated: false,
              allocation_status: "unallocated",
              allocation_status_label: "待归集 WBS",
              allocation_record_id: null,
              allocation_count: 0,
              counted: false,
              created_at: "2026-01-21T10:00:00",
            },
          ],
        }),
      }));
      render(<ActualCostComparisonPanel projectId="p1" />);
      await generate();
      await expand();
      const table = screen.getByLabelText("专业分包费明细-2026-01");
      expect(table).toHaveTextContent("EXP-SUB-001");
      expect(table).toHaveTextContent("专业分包费-土方");
      expect(table).toHaveTextContent("900.00");
      expect(table).toHaveTextContent("已更正 1 次");
      expect(table).toHaveTextContent("未分配 WBS");
      expect(screen.getByLabelText("未计入分包支出-e-draft")).toHaveTextContent(
        "草稿或已取消支出，不计入综合实际成本",
      );
      expect(screen.getByLabelText("明细汇总-2026-01")).toHaveTextContent(
        "已确认专业分包费 1 笔 · 合计 900.00",
      );
      expect(screen.getByLabelText("未分配WBS-2026-01")).toHaveTextContent(
        "专业分包费 900.00",
      );
    });

    it("专业分包费明细展示归集状态、WBS 与已归集/待归集汇总（044）", async () => {
      const base = {
        subject_id: "s2",
        subject_code: "04",
        subject_name: "专业分包费",
        contract_id: null,
        spent_on: "2026-01-20",
        payee: "华建分包",
        confirmed_at: "2026-01-21T09:00:00",
        corrected: false,
        correction_count: 0,
        counted: true,
        created_at: "2026-01-20T10:00:00",
      };
      vi.mocked(api.getActualCostMonthlyDetails).mockImplementation(async (_p, month) => ({
        data: details(month, {
          subcontract_total: "1600.00",
          subcontract_expense_count: 2,
          actual_cost_total: "1600.00",
          allocated_subcontract_total: "600.00",
          unallocated_subcontract_total: "1000.00",
          pending_allocation_subcontract_total: "1000.00",
          pending_allocation_subcontract_count: 1,
          subcontract_details: [
            {
              ...base,
              expense_id: "e-alloc",
              expense_code: "EXP-SUB-001",
              expense_name: "专业分包费-土方",
              amount: "600.00",
              wbs_task_id: "t1",
              wbs_task_code: "3.1",
              wbs_task_name: "主体结构",
              wbs_allocated: true,
              allocation_status: "allocated",
              allocation_status_label: "已归集",
              allocation_record_id: "rec-1",
              allocation_count: 1,
            },
            {
              ...base,
              expense_id: "e-pending",
              expense_code: "EXP-SUB-002",
              expense_name: "专业分包费-装饰",
              amount: "1000.00",
              wbs_task_id: null,
              wbs_task_code: "",
              wbs_task_name: "",
              wbs_allocated: false,
              allocation_status: "unallocated",
              allocation_status_label: "待归集 WBS",
              allocation_record_id: null,
              allocation_count: 0,
            },
          ],
        }),
      }));
      render(<ActualCostComparisonPanel projectId="p1" />);
      await generate();
      await expand();
      const allocatedRow = screen.getByLabelText("专业分包费明细-e-alloc");
      expect(allocatedRow).toHaveTextContent("EXP-SUB-001");
      expect(allocatedRow).toHaveTextContent("600.00");
      expect(allocatedRow).toHaveTextContent("3.1 主体结构");
      expect(allocatedRow).toHaveTextContent("已归集 WBS");
      const pendingRow = screen.getByLabelText("专业分包费明细-e-pending");
      expect(pendingRow).toHaveTextContent("EXP-SUB-002");
      expect(pendingRow).toHaveTextContent("1,000.00");
      expect(pendingRow).toHaveTextContent("待归集WBS");
      const summary = screen.getByLabelText("分包归集汇总-2026-01");
      expect(summary).toHaveTextContent("本月已确认专业分包费 1,600.00 = 已归集 WBS 600.00");
      expect(summary).toHaveTextContent("待归集 WBS 1,000.00（1 笔）");
    });

    it("汇总核对披露趋势口径且不自行调整金额", async () => {
      vi.mocked(api.getActualCostMonthlyDetails).mockImplementation(async (_p, month) => ({
        data: richDetails(month),
      }));
      render(<ActualCostComparisonPanel projectId="p1" />);
      await generate();
      await expand();
      const check = screen.getByLabelText("明细汇总核对-2026-01");
      expect(check).toHaveTextContent(
        "材料净额 800.00 + 有效人工费 500.00 + 已确认专业分包费 0.00 = 1,300.00",
      );
      expect(check).toHaveTextContent("一致");
      expect(screen.getByLabelText("明细汇总-2026-01")).toHaveTextContent("不计入有效人工费");
    });
  });

  describe("明细按需加载（P1-INTEGRATION-030-FIX-01）", () => {
    function detailCalls() {
      return vi.mocked(api.getActualCostMonthlyDetails).mock.calls;
    }

    it("生成月度分析后不请求任何月份明细", async () => {
      render(<ActualCostComparisonPanel projectId="p1" />);
      await generate();
      expect(api.getActualCostTrend).toHaveBeenCalledTimes(1);
      expect(detailCalls()).toHaveLength(0);
    });

    it("展开一个月份只请求该月份一次", async () => {
      render(<ActualCostComparisonPanel projectId="p1" />);
      await generate();
      await expandMonth("2026-02");
      expect(detailCalls()).toEqual([["p1", "2026-02"]]);
    });

    it("展开第二个月份只新增第二个月份的一次请求", async () => {
      render(<ActualCostComparisonPanel projectId="p1" />);
      await generate();
      await expandMonth("2026-01");
      await expandMonth("2026-02");
      expect(detailCalls()).toEqual([
        ["p1", "2026-01"],
        ["p1", "2026-02"],
      ]);
    });

    it("收起再展开已成功加载的月份不增加请求", async () => {
      render(<ActualCostComparisonPanel projectId="p1" />);
      await generate();
      await expandMonth("2026-01");
      fireEvent.click(screen.getByRole("button", { name: "收起 2026-01 明细" }));
      await waitFor(() => expect(screen.queryByLabelText("月度明细-2026-01")).toBeNull());
      await expandMonth("2026-01");
      expect(detailCalls()).toEqual([["p1", "2026-01"]]);
    });

    it("某月请求失败后重试只请求该月", async () => {
      vi.mocked(api.getActualCostMonthlyDetails).mockImplementation(async (_p, month) => {
        if (month === "2026-02") throw new Error("明细服务不可用");
        return { data: details(month) };
      });
      render(<ActualCostComparisonPanel projectId="p1" />);
      await generate();
      await expandMonth("2026-01");
      fireEvent.click(screen.getByRole("button", { name: "查看 2026-02 明细" }));
      expect(await screen.findByRole("alert")).toHaveTextContent("2026-02 明细加载失败");
      vi.mocked(api.getActualCostMonthlyDetails).mockImplementation(async (_p, month) => ({
        data: details(month),
      }));
      fireEvent.click(screen.getByRole("button", { name: "重试 2026-02 明细" }));
      await waitFor(() => expect(screen.getByLabelText("月度明细空状态-2026-02")).toBeInTheDocument());
      expect(detailCalls()).toEqual([
        ["p1", "2026-01"],
        ["p1", "2026-02"],
        ["p1", "2026-02"],
      ]);
    });

    it("项目切换后不显示旧项目明细且未加载新项目明细", async () => {
      const { rerender } = render(<ActualCostComparisonPanel projectId="p1" />);
      await generate();
      await expandMonth("2026-01");
      const calls = detailCalls().length;
      rerender(<ActualCostComparisonPanel projectId="p2" />);
      expect(screen.queryByLabelText("月度明细-2026-01")).toBeNull();
      expect(detailCalls()).toHaveLength(calls);
    });

    it("重新生成分析后旧明细缓存不被复用", async () => {
      render(<ActualCostComparisonPanel projectId="p1" />);
      await generate();
      await expandMonth("2026-01");
      fireEvent.submit(screen.getByLabelText("对比月份区间"));
      await waitFor(() => expect(api.getActualCostTrend).toHaveBeenCalledTimes(2));
      await waitFor(
        () => expect(screen.queryByRole("button", { name: "查看 2026-01 明细" })).not.toBeNull(),
        { timeout: 2000 },
      );
      fireEvent.click(screen.getByRole("button", { name: "查看 2026-01 明细" }));
      await waitFor(() =>
        expect(detailCalls().filter(([p, m]) => p === "p1" && m === "2026-01")).toHaveLength(2),
      );
    });

    it("未展开的空月份不会被判定为无有效成本记录", async () => {
      render(<ActualCostComparisonPanel projectId="p1" />);
      await generate();
      expect(detailCalls()).toHaveLength(0);
      expect(screen.getByLabelText("对比月份-2026-03")).toHaveTextContent("无法确认");
      expect(screen.getByLabelText("空月份-2026-03")).toHaveTextContent("明细接口未返回数据，不能判定为无成本");
    });
  });

  describe("在途明细请求隔离（P1-INTEGRATION-030-FIX-02）", () => {
    const MATERIAL_ROW: api.MonthlyMaterialDetail = {
      allocation_id: "mat-1",
      site_log_id: "log-1",
      log_no: "LOG-0210",
      log_date: "2026-03-10",
      usage_record_id: "usage-1",
      movement_id: "mv-1",
      material_id: "m-1",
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
      created_at: "2026-03-10T08:00:00",
      wbs_task_id: "t-1",
      wbs_task_code: "3.1",
      wbs_task_name: "主体结构",
      wbs_allocated: true,
      reversal_ids: ["rev-1"],
      reversal_reasons: ["现场退回"],
    };

    /** 可控 deferred：不使用固定 sleep，由用例显式决定旧明细响应何时返回。 */
    function deferred<T>() {
      let resolve!: (value: T) => void;
      let reject!: (cause: unknown) => void;
      const promise = new Promise<T>((res, rej) => {
        resolve = res;
        reject = rej;
      });
      return { promise, resolve, reject };
    }

    function detailCalls() {
      return vi.mocked(api.getActualCostMonthlyDetails).mock.calls;
    }

    function detailCallsFor(projectId: string, month: string) {
      return detailCalls().filter(([p, m]) => p === projectId && m === month);
    }

    /** 让所有已排队的微任务与宏任务跑完，确认旧响应确实已被处理（或被丢弃）。 */
    async function flush() {
      await act(async () => {
        await Promise.resolve();
        await new Promise((resolve) => setTimeout(resolve, 0));
      });
    }

    it("重新生成分析后，旧的在途明细响应不写入新周期缓存", async () => {
      const stale = deferred<{ data: api.ActualCostMonthlyDetails }>();
      vi.mocked(api.getActualCostMonthlyDetails).mockImplementation((projectId, month) => {
        if (projectId === "p1" && month === "2026-01" && detailCallsFor("p1", "2026-01").length === 1) {
          return stale.promise;
        }
        return Promise.resolve({ data: details(month) });
      });

      render(<ActualCostComparisonPanel projectId="p1" />);
      await generate();

      // 展开 2026-01：请求被 deferred 挂起，明细仍处于加载中。
      fireEvent.click(screen.getByRole("button", { name: "查看 2026-01 明细" }));
      await waitFor(() => expect(detailCallsFor("p1", "2026-01")).toHaveLength(1), { timeout: 2000 });
      await waitFor(
        () => expect(screen.queryByLabelText("月度明细-2026-01")).not.toBeNull(),
        { timeout: 2000 },
      );
      // 请求仍被 deferred 挂起：明细未成功，尚未写入任何缓存。
      expect(screen.queryByLabelText("明细汇总-2026-01")).toBeNull();
      expect(screen.queryByLabelText("月度明细空状态-2026-01")).toBeNull();

      // 重新生成同一项目、同一区间的分析：进入新的明细缓存周期。
      fireEvent.submit(screen.getByLabelText("对比月份区间"));
      await waitFor(() => expect(api.getActualCostTrend).toHaveBeenCalledTimes(2), { timeout: 2000 });
      await waitFor(
        () => expect(screen.queryByRole("button", { name: "查看 2026-01 明细" })).not.toBeNull(),
        { timeout: 2000 },
      );

      // 释放旧请求：它属于上一轮分析，不得写入新周期缓存。
      await act(async () => {
        stale.resolve({ data: details("2026-01") });
      });
      await flush();

      expect(screen.queryByLabelText("月度明细-2026-01")).toBeNull();
      expect(screen.getByLabelText("空月份-2026-03")).toHaveTextContent("明细接口未返回数据，不能判定为无成本");

      // 再次展开：必须重新请求，不能命中旧请求结果。
      await expandMonth("2026-01");
      expect(detailCallsFor("p1", "2026-01")).toHaveLength(2);
      expect(screen.getByLabelText("月度明细空状态-2026-01")).toBeInTheDocument();
    });

    it("旧在途明细响应不改变新周期的明细展示与空月份状态", async () => {
      const stale = deferred<{ data: api.ActualCostMonthlyDetails }>();
      vi.mocked(api.getActualCostMonthlyDetails).mockImplementation((projectId, month) => {
        if (projectId === "p1" && month === "2026-03" && detailCallsFor("p1", "2026-03").length === 1) {
          return stale.promise;
        }
        return Promise.resolve({
          data:
            month === "2026-03"
              ? details(month, {
                  material_record_count: 1,
                  material_original_total: "500.00",
                  material_reversal_total: "500.00",
                  material_details: [MATERIAL_ROW],
                })
              : details(month),
        });
      });

      render(<ActualCostComparisonPanel projectId="p1" />);
      await generate();
      fireEvent.click(screen.getByRole("button", { name: "查看 2026-03 明细" }));
      await waitFor(() => expect(detailCallsFor("p1", "2026-03")).toHaveLength(1), { timeout: 2000 });

      // 旧请求在途时重新生成分析。
      fireEvent.submit(screen.getByLabelText("对比月份区间"));
      await waitFor(() => expect(api.getActualCostTrend).toHaveBeenCalledTimes(2), { timeout: 2000 });
      await waitFor(
        () => expect(screen.queryByRole("button", { name: "查看 2026-03 明细" })).not.toBeNull(),
        { timeout: 2000 },
      );

      // 新周期展开同月并成功加载：显示仍有记录，不得判定为无成本。
      await expandMonth("2026-03");
      expect(screen.getByLabelText("对比月份-2026-03")).toHaveTextContent("无法确认（仍有记录）");

      // 释放旧响应：不得覆盖新周期已展示的明细，也不得改写空月份状态。
      await act(async () => {
        stale.resolve({
          data: details("2026-03", {
            material_record_count: 0,
            labor_record_count: 0,
            material_details: [],
          }),
        });
      });
      await flush();

      expect(screen.getByLabelText("对比月份-2026-03")).toHaveTextContent("无法确认（仍有记录）");
      expect(screen.getByLabelText("空月份-2026-03")).toHaveTextContent("明细接口返回该月仍有材料或人工费记录");
      expect(screen.getByLabelText("明细汇总-2026-03")).toBeInTheDocument();
      expect(detailCallsFor("p1", "2026-03")).toHaveLength(2);
    });

    it("项目切换后旧项目在途明细响应不污染新项目", async () => {
      const stale = deferred<{ data: api.ActualCostMonthlyDetails }>();
      vi.mocked(api.getActualCostMonthlyDetails).mockImplementation((projectId, month) => {
        if (projectId === "p1" && detailCallsFor("p1", month).length === 1) {
          return stale.promise;
        }
        return Promise.resolve({ data: details(month) });
      });

      const { rerender } = render(<ActualCostComparisonPanel projectId="p1" />);
      await generate();
      fireEvent.click(screen.getByRole("button", { name: "查看 2026-03 明细" }));
      await waitFor(() => expect(detailCallsFor("p1", "2026-03")).toHaveLength(1), { timeout: 2000 });

      rerender(<ActualCostComparisonPanel projectId="p2" />);
      await generate();
      await waitFor(
        () => expect(screen.queryByRole("button", { name: "查看 2026-03 明细" })).not.toBeNull(),
        { timeout: 2000 },
      );

      await act(async () => {
        stale.resolve({ data: details("2026-03", { material_record_count: 1, material_details: [MATERIAL_ROW] }) });
      });
      await flush();

      expect(screen.getByLabelText("对比月份-2026-03")).toHaveTextContent("无法确认");
      expect(screen.getByLabelText("空月份-2026-03")).toHaveTextContent("明细接口未返回数据，不能判定为无成本");
      expect(screen.queryByLabelText("月度明细-2026-03")).toBeNull();
      expect(detailCallsFor("p2", "2026-03")).toHaveLength(0);

      await expandMonth("2026-03");
      expect(detailCallsFor("p2", "2026-03")).toHaveLength(1);
      expect(screen.getByLabelText("月度明细-2026-03")).toBeInTheDocument();
    });

    it("新周期成功加载后收起再展开仍命中缓存，不重复请求", async () => {
      render(<ActualCostComparisonPanel projectId="p1" />);
      await generate();
      await expandMonth("2026-01");
      fireEvent.click(screen.getByRole("button", { name: "收起 2026-01 明细" }));
      await expandMonth("2026-01");
      expect(detailCallsFor("p1", "2026-01")).toHaveLength(1);
    });

    it("新周期某月失败后重试只请求该月", async () => {
      let fail = true;
      vi.mocked(api.getActualCostMonthlyDetails).mockImplementation(async (projectId, month) => {
        if (month === "2026-02" && fail) {
          fail = false;
          throw new Error("明细服务不可用");
        }
        return { data: details(month) };
      });

      render(<ActualCostComparisonPanel projectId="p1" />);
      await generate();
      await expandMonth("2026-01");
      fireEvent.click(screen.getByRole("button", { name: "查看 2026-02 明细" }));
      await waitFor(
        () => expect(screen.getByLabelText("月度明细-2026-02")).toHaveTextContent("明细加载失败"),
        { timeout: 2000 },
      );

      fireEvent.click(screen.getByRole("button", { name: "重试 2026-02 明细" }));
      await waitFor(
        () => expect(screen.getByLabelText("月度明细-2026-02")).not.toHaveTextContent("明细加载失败"),
        { timeout: 2000 },
      );
      expect(detailCallsFor("p1", "2026-02")).toHaveLength(2);
      expect(detailCallsFor("p1", "2026-01")).toHaveLength(1);
    });
  });
});
