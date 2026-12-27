import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ActualCostTrendPanel } from "@/app/(app)/cost/actual-cost-trend-panel";
import * as api from "@/lib/api-client";

vi.mock("@/lib/api-client", async (importOriginal) => {
  const original = await importOriginal<typeof import("@/lib/api-client")>();
  return {
    ...original,
    getActualCostTrend: vi.fn(),
  };
});

function month(overrides: Partial<api.TrendMonthItem> = {}): api.TrendMonthItem {
  return {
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
    labor_record_count: 2,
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

function trend(overrides: Partial<api.ActualCostTrend> = {}): api.ActualCostTrend {
  return {
    project_id: "p1",
    currency: "CNY",
    start_month: "2026-01",
    end_month: "2026-03",
    month_count: 3,
    monthly_items: [
      month({ month: "2026-01", material_cost: "0.00", labor_cost: "0.00", actual_cost: "0.00", cumulative_material_cost: "0.00", cumulative_labor_cost: "0.00", cumulative_actual_cost: "0.00", material_record_count: 0, labor_record_count: 0 }),
      month(),
      month({ month: "2026-03", material_cost: "2000.00", labor_cost: "0.00", actual_cost: "2000.00", cumulative_material_cost: "3000.00", cumulative_labor_cost: "500.00", cumulative_actual_cost: "3500.00", material_record_count: 2, labor_record_count: 0, month_increase: true, previous_active_month: "2026-02", previous_month_amount: "1500.00", increase_amount: "500.00", increase_percent: "33.33", increase_note: "2026-03 综合实际成本 2000.00 较上一个有成本的月份 2026-02（增幅 33.33%），成本增加，建议核查。" }),
    ],
    material_total: "3000.00",
    labor_total: "500.00",
    subcontract_total: "0.00",
    actual_cost_total: "3500.00",
    cumulative_total: "3500.00",
    peak_month: "2026-03",
    peak_month_amount: "2000.00",
    active_month_count: 2,
    increase_months: ["2026-03"],
    growth_threshold_percent: "30",
    material_record_count: 3,
    labor_record_count: 2,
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
    trend_rule: "按自然月升序统计综合实际成本；累计金额为查询区间累计。",
    date_semantics:
      "材料成本日期字段：log_date（施工日志业务日期）；人工费日期字段：来源成本支出 spent_on；不使用分摊记录 created_at。",
    boundary: "本查询只读，不新增成本登记、分摊、预算或付款业务。",
    ...overrides,
  };
}

function row(m: string): HTMLElement {
  return screen.getByLabelText(`月度趋势-${m}`);
}

describe("ActualCostTrendPanel 综合实际成本趋势分析", () => {
  beforeEach(() => {
    vi.mocked(api.getActualCostTrend).mockReset();
    vi.mocked(api.getActualCostTrend).mockResolvedValue({ data: trend() });
  });

  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
  });

  it("月度趋势显示金额、记录数与空月份", async () => {
    render(<ActualCostTrendPanel projectId="p1" />);
    await waitFor(() => expect(row("2026-02")).toHaveTextContent("合计 1,500.00"));
    expect(row("2026-01")).toHaveTextContent("材料 0.00");
    expect(row("2026-02")).toHaveTextContent("记录 材料 1 / 人工费 2");
    expect(screen.getByText(/峰值月份：2026-03/)).toBeInTheDocument();
  });

  it("累计趋势显示各月累计综合实际成本", async () => {
    render(<ActualCostTrendPanel projectId="p1" />);
    const cumulative = await screen.findByLabelText("累计成本趋势");
    expect(cumulative).toHaveTextContent("3,500.00");
    expect(cumulative).toHaveTextContent("1,500.00");
  });

  it("材料与人工费分别展示", async () => {
    render(<ActualCostTrendPanel projectId="p1" />);
    await waitFor(() => expect(row("2026-02")).toBeInTheDocument());
    expect(row("2026-02")).toHaveTextContent("材料 1,000.00");
    expect(row("2026-02")).toHaveTextContent("人工费 500.00");
    expect(row("2026-03")).toHaveTextContent("材料 2,000.00");
  });

  it("月份筛选按所选区间请求后端", async () => {
    render(<ActualCostTrendPanel projectId="p1" />);
    await waitFor(() => expect(api.getActualCostTrend).toHaveBeenCalledWith("p1", { startMonth: "", endMonth: "" }));
    fireEvent.change(screen.getByLabelText("趋势开始月份"), { target: { value: "2026-02" } });
    fireEvent.change(screen.getByLabelText("趋势结束月份"), { target: { value: "2026-04" } });
    fireEvent.click(screen.getByRole("button", { name: "应用筛选" }));
    await waitFor(() =>
      expect(api.getActualCostTrend).toHaveBeenLastCalledWith("p1", {
        startMonth: "2026-02",
        endMonth: "2026-04",
      }),
    );
    fireEvent.click(screen.getByRole("button", { name: "重置区间" }));
    await waitFor(() =>
      expect(api.getActualCostTrend).toHaveBeenLastCalledWith("p1", { startMonth: "", endMonth: "" }),
    );
  });

  it("无数据时显示空状态", async () => {
    vi.mocked(api.getActualCostTrend).mockResolvedValue({
      data: trend({
        monthly_items: [month({ month: "2026-01", material_cost: "0.00", labor_cost: "0.00", actual_cost: "0.00", cumulative_actual_cost: "0.00" })],
        month_count: 1,
        start_month: "2026-01",
        end_month: "2026-01",
        active_month_count: 0,
        increase_months: [],
        peak_month: null,
        peak_month_amount: null,
        material_total: "0.00",
        labor_total: "0.00",
        actual_cost_total: "0.00",
        cumulative_total: "0.00",
      }),
    });
    render(<ActualCostTrendPanel projectId="p1" />);
    expect(await screen.findByLabelText("趋势空状态")).toHaveTextContent("没有综合实际成本记录");
  });

  it("加载中显示加载状态", async () => {
    let release: () => void = () => {};
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    vi.mocked(api.getActualCostTrend).mockImplementation(async () => {
      await gate;
      return { data: trend() };
    });
    render(<ActualCostTrendPanel projectId="p1" />);
    expect(screen.getByText("加载中…")).toBeInTheDocument();
    await act(async () => {
      release();
    });
    await waitFor(() => expect(row("2026-02")).toBeInTheDocument());
  });

  it("加载失败显示错误并支持重试", async () => {
    let rejectFirst = true;
    vi.mocked(api.getActualCostTrend).mockImplementation(async () => {
      if (rejectFirst) {
        rejectFirst = false;
        throw new Error("服务不可用");
      }
      return { data: trend() };
    });
    render(<ActualCostTrendPanel projectId="p1" />);
    expect(await screen.findByRole("alert")).toHaveTextContent("综合实际成本趋势加载失败");
    vi.mocked(api.getActualCostTrend).mockResolvedValue({ data: trend() });
    fireEvent.click(screen.getByRole("button", { name: "重试" }));
    await waitFor(() => expect(row("2026-02")).toBeInTheDocument());
  });

  it("项目切换时清空旧项目数据", async () => {
    const { rerender } = render(<ActualCostTrendPanel projectId="p1" />);
    await waitFor(() => expect(row("2026-02")).toBeInTheDocument());
    let release: () => void = () => {};
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    vi.mocked(api.getActualCostTrend).mockImplementation(async () => {
      await gate;
      return { data: trend({ project_id: "p2" }) };
    });
    rerender(<ActualCostTrendPanel projectId="p2" />);
    expect(screen.queryByLabelText("月度趋势-2026-02")).toBeNull();
    await act(async () => {
      release();
    });
    await waitFor(() => expect(row("2026-02")).toBeInTheDocument());
    expect(api.getActualCostTrend).toHaveBeenLastCalledWith("p2", { startMonth: "", endMonth: "" });
  });

  it("预算、材料归集与人工费分摊事件触发刷新", async () => {
    render(<ActualCostTrendPanel projectId="p1" />);
    await waitFor(() => expect(row("2026-02")).toBeInTheDocument());
    const calls = vi.mocked(api.getActualCostTrend).mock.calls.length;
    for (const name of [
      "budgets-updated",
      "material-cost-allocations-updated",
      "labor-cost-allocations-updated",
    ]) {
      act(() => {
        window.dispatchEvent(new CustomEvent(name, { detail: { projectId: "p1" } }));
      });
    }
    await waitFor(() =>
      expect(vi.mocked(api.getActualCostTrend).mock.calls.length).toBe(calls + 3),
    );
    const settled = vi.mocked(api.getActualCostTrend).mock.calls.length;
    act(() => {
      window.dispatchEvent(
        new CustomEvent("material-cost-allocations-updated", { detail: { projectId: "p2" } }),
      );
    });
    await waitFor(() =>
      expect(vi.mocked(api.getActualCostTrend).mock.calls.length).toBe(settled),
    );
  });

  it("成本增加提示展示本月、上月、增减金额与中性说明", async () => {
    render(<ActualCostTrendPanel projectId="p1" />);
    const hint = await screen.findByLabelText("成本增加提示-2026-03");
    expect(hint).toHaveTextContent("本月 2,000.00");
    expect(hint).toHaveTextContent("2026-02");
    expect(hint).toHaveTextContent("1,500.00");
    expect(hint).toHaveTextContent("增加 500.00");
    expect(hint).toHaveTextContent("33.33%");
    expect(hint).toHaveTextContent("建议核查");
    expect(hint).not.toHaveTextContent("违规");
    const list = screen.getByLabelText("成本增加提示");
    expect(within(list).getAllByRole("listitem")).toHaveLength(1);
  });

  it("展示真实日期口径说明", async () => {
    render(<ActualCostTrendPanel projectId="p1" />);
    const semantics = await screen.findByLabelText("趋势日期口径");
    expect(semantics).toHaveTextContent("log_date");
    expect(semantics).toHaveTextContent("spent_on");
    expect(semantics).toHaveTextContent("created_at");
    expect(semantics).toHaveTextContent("区间外已存在成本");
  });

  it("无效或缺失数据时披露数量与处理规则，不编造月份", async () => {
    vi.mocked(api.getActualCostTrend).mockResolvedValue({
      data: trend({
        date_issues: [
          {
            cost_type: "labor",
            reason: "人工费分摊记录来源成本支出缺少有效业务日期（spent_on）或支出不存在",
            count: 2,
            amount: "300.00",
          },
        ],
        date_issue_count: 2,
        date_issue_amount: "300.00",
        excluded_source_changed_labor_count: 1,
        excluded_source_changed_labor_amount: "600.00",
      }),
    });
    render(<ActualCostTrendPanel projectId="p1" />);
    const hint = await screen.findByLabelText("趋势日期缺失提示");
    expect(hint).toHaveTextContent("日期缺失或无法解析 2 条");
    expect(hint).toHaveTextContent("300.00");
    expect(screen.getByLabelText("趋势日期口径")).toHaveTextContent("来源已变更人工费 1 条");
    expect(row("2026-02")).toHaveTextContent("合计 1,500.00");
  });
});
