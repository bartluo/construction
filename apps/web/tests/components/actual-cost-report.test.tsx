import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ActualCostReportPanel } from "@/app/(app)/cost/actual-cost-report-panel";
import * as api from "@/lib/api-client";

vi.mock("@/lib/api-client", async (importOriginal) => {
  const original = await importOriginal<typeof import("@/lib/api-client")>();
  return {
    ...original,
    getProject: vi.fn(),
    getActualCostMonthlyDetails: vi.fn(),
    getBudgetComparison: vi.fn(),
    getActualCostAlerts: vi.fn(),
    getActualCostTrend: vi.fn(),
  };
});

const MATERIAL: api.MonthlyMaterialDetail = {
  allocation_id: "m1",
  site_log_id: "log-1",
  log_no: "LOG-0210",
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
};

const LABOR: api.MonthlyLaborDetail = {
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
};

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
    material_details: [MATERIAL],
    labor_details: [LABOR],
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

function budget(overrides: Partial<api.BudgetComparison> = {}): api.BudgetComparison {
  return {
    project_id: "p1",
    currency: "CNY",
    budget_status: "under_budget",
    budget_status_label: "预算内",
    budget_total: "10000.00",
    budget_count: 1,
    actual_cost_total: "1300.00",
    material_actual_cost: "800.00",
    labor_actual_cost: "500.00",
    subcontract_actual_cost: "0.00",
    remaining_budget: "8700.00",
    over_budget_amount: "0.00",
    execution_rate: "13.00",
    budget_currency_mismatch: false,
    budget_currencies: ["CNY"],
    wbs_unallocated_material_cost: "0.00",
    wbs_unallocated_labor_cost: "0.00",
    wbs_unallocated_subcontract_cost: "0.00",
    source_changed_labor_amount: "0.00",
    comparison_rule: "预算取项目汇总。",
    boundary: "只读。",
    ...overrides,
  } as api.BudgetComparison;
}

function alerts(overrides: Partial<api.ActualCostAlertReport> = {}): api.ActualCostAlertReport {
  return {
    project_id: "p1",
    currency: "CNY",
    budget_status: "under_budget",
    budget_status_label: "预算内",
    budget_currency_mismatch: false,
    execution_rate: "13.00",
    budget_total: "10000.00",
    actual_cost_total: "1300.00",
    material_actual_cost: "800.00",
    labor_actual_cost: "500.00",
    subcontract_actual_cost: "0.00",
    near_limit_percent: "80",
    over_limit_percent: "100",
    budget_status_breakdown: [],
    alerts: [],
    alert_count: 0,
    highest_level: null,
    comparable: true,
    not_comparable_reason: "",
    rule: "预警规则。",
    boundary: "只读。",
    ...overrides,
  };
}

function trend(overrides: Partial<api.ActualCostTrend> = {}): api.ActualCostTrend {
  return {
    project_id: "p1",
    currency: "CNY",
    start_month: "2026-02",
    end_month: "2026-02",
    month_count: 1,
    monthly_items: [
      {
        month: "2026-02",
        material_cost: "800.00",
        labor_cost: "500.00",
        subcontract_cost: "0.00",
        actual_cost: "1300.00",
        cumulative_material_cost: "800.00",
        cumulative_labor_cost: "500.00",
        cumulative_subcontract_cost: "0.00",
        cumulative_actual_cost: "1300.00",
        material_record_count: 1,
        labor_record_count: 1,
        subcontract_expense_count: 0,
        material_reversal_amount: "200.00",
        month_increase: false,
        previous_active_month: null,
        previous_month_amount: null,
        increase_amount: null,
        increase_percent: null,
        increase_note: "",
      },
    ],
    material_total: "800.00",
    labor_total: "500.00",
    subcontract_total: "0.00",
    actual_cost_total: "1300.00",
    cumulative_total: "1300.00",
    peak_month: "2026-02",
    peak_month_amount: "1300.00",
    active_month_count: 1,
    increase_months: [],
    growth_threshold_percent: "30",
    material_record_count: 1,
    labor_record_count: 1,
    subcontract_expense_count: 0,
    material_reversal_amount: "200.00",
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
    trend_rule: "按自然月统计。",
    date_semantics: "材料 log_date；人工费 spent_on。",
    boundary: "只读。",
    ...overrides,
  };
}

const PROJECT = { id: "p1", code: "PRJ-001", name: "滨江项目", status: "active", start_date: null, end_date: null, description: null };

function setMocks() {
  vi.mocked(api.getProject).mockResolvedValue({ data: PROJECT });
  vi.mocked(api.getActualCostMonthlyDetails).mockResolvedValue({ data: details() });
  vi.mocked(api.getBudgetComparison).mockResolvedValue({ data: budget() });
  vi.mocked(api.getActualCostAlerts).mockResolvedValue({ data: alerts() });
  vi.mocked(api.getActualCostTrend).mockResolvedValue({ data: trend() });
}

async function generateReport() {
  render(<ActualCostReportPanel projectId="p1" />);
  fireEvent.change(screen.getByLabelText("报告月份"), { target: { value: "2026-02" } });
  fireEvent.click(screen.getByRole("button", { name: "生成月报" }));
  await waitFor(() => expect(screen.getByLabelText("月报正文")).toBeInTheDocument());
}

describe("ActualCostReportPanel 综合实际成本月报", () => {
  beforeEach(() => {
    vi.mocked(api.getProject).mockReset();
    vi.mocked(api.getActualCostMonthlyDetails).mockReset();
    vi.mocked(api.getBudgetComparison).mockReset();
    vi.mocked(api.getActualCostAlerts).mockReset();
    vi.mocked(api.getActualCostTrend).mockReset();
    setMocks();
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    vi.clearAllMocks();
  });

  it("提供月报入口与月份选择，初始不加载数据", () => {
    render(<ActualCostReportPanel projectId="p1" />);
    expect(screen.getByLabelText("综合实际成本月报")).toBeInTheDocument();
    expect(screen.getByLabelText("报告月份")).toBeInTheDocument();
    expect(screen.getByLabelText("月报空状态")).toBeInTheDocument();
    expect(api.getActualCostMonthlyDetails).not.toHaveBeenCalled();
  });

  it("选择月份并生成后加载五个数据源", async () => {
    await generateReport();
    expect(api.getProject).toHaveBeenCalledWith("p1");
    expect(api.getActualCostMonthlyDetails).toHaveBeenCalledWith("p1", "2026-02");
    expect(api.getBudgetComparison).toHaveBeenCalledWith("p1");
    expect(api.getActualCostAlerts).toHaveBeenCalledWith("p1");
    expect(api.getActualCostTrend).toHaveBeenCalledWith("p1", {
      startMonth: "2026-02",
      endMonth: "2026-02",
    });
  });

  it("报告标题含项目与月份，信息来自真实项目数据", async () => {
    await generateReport();
    expect(screen.getByRole("heading", { level: 3 })).toHaveTextContent("滨江项目（PRJ-001）2026-02 综合实际成本月报");
    expect(screen.getByLabelText("月报正文")).toHaveTextContent("生成时间");
    expect(screen.getByLabelText("月报正文")).toHaveTextContent("成本币种 CNY");
  });

  it("月度成本汇总展示各项金额与记录数", async () => {
    await generateReport();
    const summary = screen.getByLabelText("月报月度成本汇总");
    expect(summary).toHaveTextContent("当月综合实际成本：1,300.00");
    expect(summary).toHaveTextContent("材料原归集金额：1,000.00");
    expect(summary).toHaveTextContent("材料冲正金额：200.00");
    expect(summary).toHaveTextContent("材料记录数量：1");
    expect(summary).toHaveTextContent("有效人工费记录数量：1");
  });

  it("预算执行展示并说明为当前汇总状态", async () => {
    await generateReport();
    const block = screen.getByLabelText("月报预算执行情况");
    expect(block).toHaveTextContent("预算执行率：13.00%");
    expect(block).toHaveTextContent("不是 2026-02 的历史预算快照");
  });

  it("预算不可比较时展示原因且不显示执行率百分比", async () => {
    vi.mocked(api.getBudgetComparison).mockResolvedValue({
      data: budget({
        budget_status: "no_budget",
        budget_status_label: "未编制预算",
        budget_total: "0.00",
        remaining_budget: null,
        execution_rate: null,
      }),
    });
    await generateReport();
    expect(screen.getByLabelText("预算不可比较说明")).toHaveTextContent("未编制预算");
    expect(screen.getByLabelText("月报预算执行情况")).toHaveTextContent("预算执行率：—");
  });

  it("预警展示与空状态", async () => {
    vi.mocked(api.getActualCostAlerts).mockResolvedValue({
      data: alerts({
        alerts: [
          {
            kind: "actual_cost_over_budget",
            level: "danger",
            scope: "project",
            title: "综合实际成本超预算",
            message: "超出 200.00。",
            amount: "200.00",
            count: null,
            execution_rate: "120.00",
            source: "023",
          },
        ],
        alert_count: 1,
        highest_level: "danger",
      }),
    });
    await generateReport();
    const block = screen.getByLabelText("月报成本预警");
    expect(block).toHaveTextContent("超预算");
    expect(block).toHaveTextContent("综合实际成本超预算");
    cleanup();
    setMocks();
    await generateReport();
    expect(screen.getByLabelText("月报成本预警")).toHaveTextContent("没有综合实际成本预警");
  });

  it("材料明细含冲正与净额、日志与 WBS", async () => {
    await generateReport();
    const block = screen.getByLabelText("月报材料成本明细");
    expect(block).toHaveTextContent("钢筋");
    expect(block).toHaveTextContent("1,000.00");
    expect(block).toHaveTextContent("200.00");
    expect(block).toHaveTextContent("800.00");
    expect(block).toHaveTextContent("LOG-0210");
    expect(block).toHaveTextContent("3.1 主体结构");
  });

  it("人工费明细含支出、日期、科目与工资来源", async () => {
    await generateReport();
    const block = screen.getByLabelText("月报人工费明细");
    expect(block).toHaveTextContent("EXP-001");
    expect(block).toHaveTextContent("2026-02-28");
    expect(block).toHaveTextContent("W-001");
    expect(block).toHaveTextContent("500.00");
  });

  it("来源已变更人工费明确不计入有效成本", async () => {
    vi.mocked(api.getActualCostMonthlyDetails).mockResolvedValue({
      data: details({
        labor_details: [],
        source_changed_labor_details: [
          { ...LABOR, source_changed: true, counted: false, source_changed_reason: "支出金额已变更" },
        ],
        source_changed_labor_count: 1,
        source_changed_labor_amount: "500.00",
      }),
    });
    await generateReport();
    const row = screen.getByLabelText("月报来源已变更-l1");
    expect(row).toHaveTextContent("不计入有效成本");
    expect(row).toHaveTextContent("支出金额已变更");
  });

  it("未分配 WBS 成本与日期异常单独披露", async () => {
    vi.mocked(api.getActualCostMonthlyDetails).mockResolvedValue({
      data: details({
        unallocated_material_total: "300.00",
        unallocated_labor_total: "120.00",
        date_issues: [
          { cost_type: "material", reason: "材料归集记录缺少有效业务日期（log_date）", record_id: "m9", amount: "50.00", source_id: "log-9", wbs_task_id: null },
        ],
        date_issue_count: 1,
        date_issue_amount: "50.00",
      }),
    });
    await generateReport();
    const block = screen.getByLabelText("月报异常披露");
    expect(block).toHaveTextContent("未分配 WBS 材料成本：300.00");
    expect(block).toHaveTextContent("未分配 WBS 人工费：120.00");
    expect(screen.getByLabelText("月报无法追溯-m9")).toHaveTextContent("缺少有效业务日期");
  });

  it("趋势区间说明不得冒充全生命周期累计", async () => {
    await generateReport();
    const block = screen.getByLabelText("月报月度趋势");
    expect(block).toHaveTextContent("趋势查询区间：2026-02 ~ 2026-02");
    expect(block).toHaveTextContent("不是项目全生命周期累计");
    expect(block).toHaveTextContent("综合 1,300.00");
  });

  it("项目切换清空旧报告", async () => {
    const { rerender } = render(<ActualCostReportPanel projectId="p1" />);
    fireEvent.change(screen.getByLabelText("报告月份"), { target: { value: "2026-02" } });
    fireEvent.click(screen.getByRole("button", { name: "生成月报" }));
    await waitFor(() => expect(screen.getByLabelText("月报正文")).toBeInTheDocument());
    rerender(<ActualCostReportPanel projectId="p2" />);
    expect(screen.queryByLabelText("月报正文")).toBeNull();
    expect(screen.getByLabelText("月报空状态")).toBeInTheDocument();
  });

  it("月份切换后重新加载对应月份", async () => {
    await generateReport();
    fireEvent.change(screen.getByLabelText("报告月份"), { target: { value: "2026-03" } });
    fireEvent.click(screen.getByRole("button", { name: "生成月报" }));
    await waitFor(() =>
      expect(api.getActualCostMonthlyDetails).toHaveBeenLastCalledWith("p1", "2026-03"),
    );
    expect(api.getActualCostTrend).toHaveBeenLastCalledWith("p1", {
      startMonth: "2026-03",
      endMonth: "2026-03",
    });
  });

  it("加载失败显示错误并支持重试", async () => {
    vi.mocked(api.getActualCostMonthlyDetails).mockRejectedValueOnce(new Error("服务不可用"));
    render(<ActualCostReportPanel projectId="p1" />);
    fireEvent.change(screen.getByLabelText("报告月份"), { target: { value: "2026-02" } });
    fireEvent.click(screen.getByRole("button", { name: "生成月报" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("2026-02 月报加载失败");
    fireEvent.click(screen.getByRole("button", { name: "重试" }));
    await waitFor(() => expect(screen.getByLabelText("月报正文")).toBeInTheDocument());
  });

  it("数据未完成时禁止打印", async () => {
    const printSpy = vi.fn();
    Object.defineProperty(window, "print", { value: printSpy, writable: true, configurable: true });
    let release: () => void = () => {};
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    vi.mocked(api.getActualCostMonthlyDetails).mockImplementation(async () => {
      await gate;
      return { data: details() };
    });
    render(<ActualCostReportPanel projectId="p1" />);
    fireEvent.change(screen.getByLabelText("报告月份"), { target: { value: "2026-02" } });
    fireEvent.click(screen.getByRole("button", { name: "生成月报" }));
    const printButton = screen.getByRole("button", { name: "打印月报" });
    expect(printButton).toBeDisabled();
    fireEvent.click(printButton);
    expect(printSpy).not.toHaveBeenCalled();
    await act(async () => {
      release();
    });
    await waitFor(() => expect(screen.getByRole("button", { name: "打印月报" })).toBeEnabled());
    fireEvent.click(screen.getByRole("button", { name: "打印月报" }));
    expect(printSpy).toHaveBeenCalledTimes(1);
  });

  it("成本事件刷新已生成的月报，其他项目事件忽略", async () => {    await generateReport();
    const calls = vi.mocked(api.getActualCostMonthlyDetails).mock.calls.length;
    act(() => {
      window.dispatchEvent(
        new CustomEvent("material-cost-allocations-updated", { detail: { projectId: "p2" } }),
      );
    });
    await waitFor(() =>
      expect(vi.mocked(api.getActualCostMonthlyDetails).mock.calls.length).toBe(calls),
    );
    act(() => {
      window.dispatchEvent(
        new CustomEvent("labor-cost-allocations-updated", { detail: { projectId: "p1" } }),
      );
    });
    await waitFor(() =>
      expect(vi.mocked(api.getActualCostMonthlyDetails).mock.calls.length).toBe(calls + 1),
    );
    const article = screen.getByLabelText("月报正文");
    expect(within(article).getByLabelText("月报材料成本明细")).toBeInTheDocument();
  });

  describe("打印样式回归（FIX-01）", () => {
    function printStyleText(container: HTMLElement): string {
      const style = container.querySelector("style");
      if (!style) throw new Error("缺少打印样式");
      const css = style.textContent ?? "";
      const start = css.indexOf("@media print");
      expect(start).toBeGreaterThanOrEqual(0);
      return css.slice(start);
    }

    it("隐藏应用导航与操作控件，但不过度隐藏正文 header", async () => {
      const { container } = render(<ActualCostReportPanel projectId="p1" />);
      fireEvent.change(screen.getByLabelText("报告月份"), { target: { value: "2026-02" } });
      fireEvent.click(screen.getByRole("button", { name: "生成月报" }));
      await waitFor(() => expect(screen.getByLabelText("月报正文")).toBeInTheDocument());
      const css = printStyleText(container);
      // 应用外层导航、页头、页脚与操作控件被隐藏
      expect(css).toMatch(/\.no-print\s*\{\s*display:\s*none\s*!important;/);
      expect(css).toMatch(/aside,\s*\[data-print-hide\]\s*\{\s*display:\s*none\s*!important;/);
      expect(css).toMatch(/\.min-h-screen\s*>\s*header/);
      expect(css).toMatch(/\.min-h-screen\s*>\s*footer/);
      // 不再存在全局 header 隐藏规则：含 header 的选择器都必须带限定，禁止裸 header 选择器
      const rules = css.replace(/\/\*[\s\S]*?\*\//g, "");
      const selectorBlocks = [...rules.matchAll(/([^{}]+)\{/g)].map((match) => match[1].trim());
      const headerSelectors = selectorBlocks.flatMap((block) =>
        block
          .split(",")
          .map((selector) => selector.trim())
          .filter((selector) => /(^|[\s>+~])header([\s>+~.#:]|$)/.test(selector)),
      );
      expect(headerSelectors.length).toBeGreaterThan(0);
      for (const selector of headerSelectors) {
        expect(selector).not.toBe("header");
        expect(selector).not.toMatch(/^header\s*$/);
      }
      expect(rules).not.toMatch(/(^|[{,;]\s*)header\s*[,{]/);
      // 正文 header 被显式恢复
      expect(css).toMatch(/\.report-print-area\s+header\s*\{\s*display:\s*block\s*!important;/);
      expect(css).toMatch(
        /\.report-print-area\s+header\s+h3[\s\S]*?visibility:\s*visible\s*!important;/,
      );
    });

    it("打印布局保留月报标题、项目名称、项目编号与报告月份", async () => {
      const { container } = render(<ActualCostReportPanel projectId="p1" />);
      fireEvent.change(screen.getByLabelText("报告月份"), { target: { value: "2026-02" } });
      fireEvent.click(screen.getByRole("button", { name: "生成月报" }));
      await waitFor(() => expect(screen.getByLabelText("月报正文")).toBeInTheDocument());
      const header = container.querySelector(".report-print-area > header");
      expect(header).not.toBeNull();
      expect(header).toHaveTextContent("滨江项目（PRJ-001）2026-02 综合实际成本月报");
      expect(header).toHaveTextContent("项目名称 滨江项目");
      expect(header).toHaveTextContent("项目编号 PRJ-001");
      expect(header).toHaveTextContent("报告月份 2026-02");
      expect(header).toHaveTextContent("生成时间");
      expect(header).toHaveTextContent("成本币种 CNY");
      expect(header).toHaveTextContent("统计口径");
    });

    it("打印时只显示月报正文，工作台其他面板不进入打印内容", async () => {
      const { container } = render(<ActualCostReportPanel projectId="p1" />);
      fireEvent.change(screen.getByLabelText("报告月份"), { target: { value: "2026-02" } });
      fireEvent.click(screen.getByRole("button", { name: "生成月报" }));
      await waitFor(() => expect(screen.getByLabelText("月报正文")).toBeInTheDocument());
      const css = printStyleText(container);
      expect(css).toMatch(/main\s+\.container\s*>\s*\*\s*\{\s*display:\s*none\s*!important;/);
      expect(css).toMatch(
        /main\s+\.container\s*>\s*section\[aria-label="综合实际成本月报"\]\s*\{\s*display:\s*block\s*!important;/,
      );
      expect(css).toMatch(
        /section\[aria-label="综合实际成本月报"\]\s*>\s*:not\(\.report-print-area\)\s*\{\s*display:\s*none\s*!important;/,
      );
      // 表格跨页表头与行截断保护保留
      expect(css).toMatch(/thead\s*\{\s*display:\s*table-header-group;/);
      expect(css).toMatch(/tr,[\s\S]*?break-inside:\s*avoid/);
    });

    it("未加载完成时打印按钮禁用且不保留打印正文", () => {
      render(<ActualCostReportPanel projectId="p1" />);
      expect(screen.getByRole("button", { name: "打印月报" })).toBeDisabled();
      expect(document.querySelector(".report-print-area")).toBeNull();
    });
  });
});
