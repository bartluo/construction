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
    actual_cost: actual,
    cumulative_material_cost: material,
    cumulative_labor_cost: labor,
    cumulative_actual_cost: actual,
    material_record_count: Number(material) > 0 ? 1 : 0,
    labor_record_count: Number(labor) > 0 ? 1 : 0,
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
    actual_cost_total: total,
    cumulative_total: total,
    peak_month: null,
    peak_month_amount: null,
    active_month_count: items.filter((item) => Number(item.actual_cost) !== 0).length,
    increase_months: items.filter((item) => item.month_increase).map((item) => item.month),
    growth_threshold_percent: "30.00",
    material_record_count: 0,
    labor_record_count: 0,
    material_reversal_amount: "300.00",
    excluded_source_changed_labor_count: 2,
    excluded_source_changed_labor_amount: "700.00",
    date_issues: [
      { cost_type: "material", reason: "材料归集记录缺少有效业务日期（log_date）", count: 1, amount: "88.00" },
    ],
    date_issue_count: 1,
    date_issue_amount: "88.00",
    outside_range_material_cost: "120.00",
    outside_range_labor_cost: "80.00",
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
    actual_cost_total: "0.00",
    material_record_count: 0,
    labor_record_count: 0,
    material_original_total: "0.00",
    material_reversal_total: "0.00",
    material_reversal_count: 0,
    unallocated_material_total: "0.00",
    unallocated_labor_total: "0.00",
    source_changed_labor_count: 0,
    source_changed_labor_amount: "0.00",
    material_details: [],
    labor_details: [],
    source_changed_labor_details: [],
    date_issues: [],
    date_issue_count: 0,
    date_issue_amount: "0.00",
    trend_consistent: true,
    trend_material_cost: "0.00",
    trend_labor_cost: "0.00",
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

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    vi.clearAllMocks();
  });

  it("正常月份区间查询按区间调用趋势与逐月明细", async () => {
    render(<ActualCostComparisonPanel projectId="p1" />);
    expect(screen.getByLabelText("对比分析空状态")).toBeInTheDocument();
    expect(api.getActualCostTrend).not.toHaveBeenCalled();
    await generate();
    expect(api.getActualCostTrend).toHaveBeenCalledWith("p1", { startMonth: "2026-01", endMonth: "2026-03" });
    expect(api.getActualCostMonthlyDetails).toHaveBeenCalledTimes(3);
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
    expect(screen.getByLabelText("空月份-2026-03")).toHaveTextContent("明细接口未返回数据，不能判定为无成本");
    cleanup();
    setDefaultMocks();
    render(<ActualCostComparisonPanel projectId="p1" />);
    await generate();
    expect(screen.getByLabelText("空月份-2026-03")).toHaveTextContent("确实无有效成本记录");
  });

  describe("空月份状态判定回归（FIX-01）", () => {
    it("金额为0且明细成功、记录数为0时显示无有效成本记录", async () => {
      render(<ActualCostComparisonPanel projectId="p1" />);
      await generate();
      expect(screen.getByLabelText("空月份-2026-03")).toHaveTextContent("确实无有效成本记录");
      expect(screen.getByLabelText("对比月份-2026-03")).toHaveTextContent("无有效成本记录");
    });

    it("金额为0但明细接口失败时显示无法确认，不显示无成本记录", async () => {
      vi.mocked(api.getActualCostMonthlyDetails).mockImplementation(async (_projectId, month) => {
        if (month === "2026-03") throw new Error("明细服务不可用");
        return { data: details(month) };
      });
      render(<ActualCostComparisonPanel projectId="p1" />);
      await generate();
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
      const row = screen.getByLabelText("对比月份-2026-03");
      expect(row).toHaveTextContent("无法确认");
      expect(row).not.toHaveTextContent("无有效成本记录");
      expect(screen.getByLabelText("空月份-2026-03")).toHaveTextContent(
        "明细接口返回该月仍有材料或人工费记录",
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
});
