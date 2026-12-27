import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { BudgetComparisonPanel } from "@/app/(app)/cost/budget-comparison-panel";
import * as api from "@/lib/api-client";

vi.mock("@/lib/api-client", async (importOriginal) => {
  const original = await importOriginal<typeof import("@/lib/api-client")>();
  return {
    ...original,
    getBudgetComparison: vi.fn(),
  };
});

function comparison(overrides: Partial<api.BudgetComparison> = {}): api.BudgetComparison {
  return {
    project_id: "p1",
    currency: "CNY",
    budget_status: "under_budget",
    budget_status_label: "预算内",
    budget_total: "10000.00",
    budget_count: 1,
    actual_cost_total: "3000.00",
    material_actual_cost: "2000.00",
    labor_actual_cost: "1000.00",
    subcontract_actual_cost: "0.00",
    remaining_budget: "7000.00",
    over_budget_amount: "0.00",
    execution_rate: "30.00",
    budget_currency_mismatch: false,
    budget_currencies: ["CNY"],
    wbs_unallocated_material_cost: "0.00",
    wbs_unallocated_labor_cost: "0.00",
    wbs_unallocated_subcontract_cost: "0.00",
    source_changed_labor_amount: "0.00",
    comparison_rule: "预算总额取现有成本模块项目汇总口径；综合实际成本取 P1-INTEGRATION-023 综合实际成本树。",
    boundary: "本查询只读，不创建或修改任何预算与成本记录。",
    ...overrides,
  };
}

function card(label: string): HTMLElement {
  return screen.getByText(label).parentElement as HTMLElement;
}

describe("BudgetComparisonPanel 项目预算执行对比", () => {
  beforeEach(() => {
    vi.mocked(api.getBudgetComparison).mockReset();
    vi.mocked(api.getBudgetComparison).mockResolvedValue({ data: comparison() });
  });

  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
  });

  it("正常预算执行：展示预算、实际成本、剩余与执行率", async () => {
    render(<BudgetComparisonPanel projectId="p1" />);
    await waitFor(() =>
      expect(card("预算总额（CNY）")).toHaveTextContent("10,000.00"),
    );
    expect(card("综合实际成本")).toHaveTextContent("3,000.00");
    expect(card("预算剩余")).toHaveTextContent("7,000.00");
    expect(card("预算执行率")).toHaveTextContent("30.00%");
    expect(screen.getByText("预算内")).toBeInTheDocument();
    expect(screen.getByLabelText("预算对比口径说明")).toHaveTextContent(/预算总额/);
  });

  it("材料与人工费构成展示，来源为 023 返回值", async () => {
    render(<BudgetComparisonPanel projectId="p1" />);
    await waitFor(() => expect(card("综合实际成本")).toHaveTextContent("3,000.00"));
    expect(card("综合实际成本")).toHaveTextContent("材料 2,000.00");
    expect(card("综合实际成本")).toHaveTextContent("人工费 1,000.00");
  });

  it("超预算时显示明确提示与超预算金额", async () => {
    vi.mocked(api.getBudgetComparison).mockResolvedValue({
      data: comparison({
        budget_status: "over_budget",
        budget_status_label: "超预算",
        budget_total: "2000.00",
        actual_cost_total: "2500.00",
        remaining_budget: "-500.00",
        over_budget_amount: "500.00",
        execution_rate: "125.00",
      }),
    });
    render(<BudgetComparisonPanel projectId="p1" />);
    const alert = await screen.findByLabelText("超预算提示");
    expect(alert).toHaveTextContent("已超预算 500.00");
    expect(screen.getByText("超预算")).toBeInTheDocument();
    expect(card("预算执行率")).toHaveTextContent("125.00%");
  });

  it("预算未编制时执行率为 — 并提示未编制预算", async () => {
    vi.mocked(api.getBudgetComparison).mockResolvedValue({
      data: comparison({
        budget_status: "no_budget",
        budget_status_label: "未编制预算",
        budget_total: "0.00",
        budget_count: 0,
        actual_cost_total: "120.00",
        material_actual_cost: "0.00",
        labor_actual_cost: "120.00",
        remaining_budget: null,
        over_budget_amount: null,
        execution_rate: null,
      }),
    });
    render(<BudgetComparisonPanel projectId="p1" />);
    await waitFor(() => expect(card("预算执行率")).toHaveTextContent("—"));
    expect(card("预算执行率")).toHaveTextContent("预算未编制或为零，不计算执行率");
    expect(card("预算剩余")).toHaveTextContent("未编制预算");
    expect(card("综合实际成本")).toHaveTextContent("120.00");
    expect(screen.getByTestId("status-badge")).toHaveTextContent("未编制预算");
  });

  it("零预算时执行率为 — 且状态为预算金额为零", async () => {
    vi.mocked(api.getBudgetComparison).mockResolvedValue({
      data: comparison({
        budget_status: "zero_budget",
        budget_status_label: "预算金额为零",
        budget_total: "0.00",
        budget_count: 1,
        remaining_budget: null,
        over_budget_amount: null,
        execution_rate: null,
      }),
    });
    render(<BudgetComparisonPanel projectId="p1" />);
    await waitFor(() => expect(card("预算执行率")).toHaveTextContent("—"));
    expect(card("预算执行率")).not.toHaveTextContent("0.00%");
    expect(screen.getByText("预算金额为零")).toBeInTheDocument();
  });

  it("币种不一致时不显示执行率并给出提示", async () => {
    vi.mocked(api.getBudgetComparison).mockResolvedValue({
      data: comparison({
        budget_currency_mismatch: true,
        budget_currencies: ["CNY", "USD"],
        remaining_budget: null,
        over_budget_amount: null,
        execution_rate: null,
      }),
    });
    render(<BudgetComparisonPanel projectId="p1" />);
    const hint = await screen.findByLabelText("币种不一致提示");
    expect(hint).toHaveTextContent("CNY / USD");
    expect(card("预算执行率")).toHaveTextContent("—");
  });

  it("加载中、错误与重试", async () => {
    let release: () => void = () => {};
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    vi.mocked(api.getBudgetComparison).mockImplementation(async () => {
      await gate;
      return { data: comparison() };
    });
    render(<BudgetComparisonPanel projectId="p1" />);
    expect(screen.getByText("加载中…")).toBeInTheDocument();
    await act(async () => {
      release();
    });
    await waitFor(() => expect(card("预算总额（CNY）")).toHaveTextContent("10,000.00"));

    cleanup();
    let rejectFirst = true;
    vi.mocked(api.getBudgetComparison).mockImplementation(async () => {
      if (rejectFirst) {
        rejectFirst = false;
        throw new Error("服务不可用");
      }
      return { data: comparison() };
    });
    render(<BudgetComparisonPanel projectId="p1" />);
    expect(await screen.findByRole("alert")).toHaveTextContent("预算执行对比加载失败");
    fireEvent.click(screen.getByRole("button", { name: "重试" }));
    await waitFor(() => expect(card("预算总额（CNY）")).toHaveTextContent("10,000.00"));
  });

  it("项目切换时清空旧项目数据", async () => {
    const { rerender } = render(<BudgetComparisonPanel projectId="p1" />);
    await waitFor(() => expect(card("预算总额（CNY）")).toHaveTextContent("10,000.00"));
    vi.mocked(api.getBudgetComparison).mockResolvedValue({
      data: comparison({ project_id: "p2", budget_total: "88.00", actual_cost_total: "0.00", remaining_budget: "88.00", execution_rate: "0.00" }),
    });
    rerender(<BudgetComparisonPanel projectId="p2" />);
    expect(screen.queryByText("10,000.00")).not.toBeInTheDocument();
    await waitFor(() => expect(card("预算总额（CNY）")).toHaveTextContent("88.00"));
    expect(api.getBudgetComparison).toHaveBeenLastCalledWith("p2");
  });

  it("预算变动事件触发刷新", async () => {
    render(<BudgetComparisonPanel projectId="p1" />);
    await waitFor(() => expect(card("预算总额（CNY）")).toHaveTextContent("10,000.00"));
    expect(api.getBudgetComparison).toHaveBeenCalledTimes(1);
    vi.mocked(api.getBudgetComparison).mockResolvedValue({
      data: comparison({ budget_total: "20000.00", remaining_budget: "17000.00", execution_rate: "15.00" }),
    });
    act(() => {
      window.dispatchEvent(new CustomEvent("budgets-updated", { detail: { projectId: "p1" } }));
    });
    await waitFor(() => expect(api.getBudgetComparison).toHaveBeenCalledTimes(2));
    await waitFor(() => expect(card("预算总额（CNY）")).toHaveTextContent("20,000.00"));
  });

  it("实际成本变动事件触发刷新，其他项目事件忽略", async () => {
    render(<BudgetComparisonPanel projectId="p1" />);
    await waitFor(() => expect(card("预算总额（CNY）")).toHaveTextContent("10,000.00"));
    vi.mocked(api.getBudgetComparison).mockResolvedValue({
      data: comparison({ actual_cost_total: "4500.00", remaining_budget: "5500.00", execution_rate: "45.00" }),
    });
    act(() => {
      window.dispatchEvent(
        new CustomEvent("labor-cost-allocations-updated", { detail: { projectId: "p2" } }),
      );
    });
    await waitFor(() => expect(api.getBudgetComparison).toHaveBeenCalledTimes(1));
    act(() => {
      window.dispatchEvent(
        new CustomEvent("material-cost-allocations-updated", { detail: { projectId: "p1" } }),
      );
    });
    await waitFor(() => expect(api.getBudgetComparison).toHaveBeenCalledTimes(2));
    await waitFor(() => expect(card("综合实际成本")).toHaveTextContent("4,500.00"));
  });
});
