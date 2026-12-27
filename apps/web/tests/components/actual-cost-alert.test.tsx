import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ActualCostAlertPanel } from "@/app/(app)/cost/actual-cost-alert-panel";
import * as api from "@/lib/api-client";

vi.mock("@/lib/api-client", async (importOriginal) => {
  const original = await importOriginal<typeof import("@/lib/api-client")>();
  return {
    ...original,
    getActualCostAlerts: vi.fn(),
  };
});

function alert(overrides: Partial<api.ActualCostAlert> = {}): api.ActualCostAlert {
  return {
    kind: "actual_cost_near_budget",
    level: "warning",
    scope: "project",
    title: "综合实际成本接近预算上限",
    message: "综合实际成本预算执行率 85.00%，已接近预算上限，预算剩余 150.00。",
    amount: "150.00",
    count: null,
    execution_rate: "85.00",
    source: "P1-INTEGRATION-023 综合实际成本树 + 项目预算汇总",
    ...overrides,
  };
}

function report(
  overrides: Partial<api.ActualCostAlertReport> = {},
): api.ActualCostAlertReport {
  return {
    project_id: "p1",
    currency: "CNY",
    budget_status: "under_budget",
    budget_status_label: "预算内",
    budget_currency_mismatch: false,
    execution_rate: "85.00",
    budget_total: "1000.00",
    actual_cost_total: "850.00",
    material_actual_cost: "600.00",
    labor_actual_cost: "250.00",
    subcontract_actual_cost: "0.00",
    near_limit_percent: "80",
    over_limit_percent: "100",
    budget_status_breakdown: [
      { status: "draft", status_label: "草稿", amount: "0.00", count: 0 },
      { status: "approved", status_label: "已批准", amount: "1000.00", count: 1 },
      { status: "closed", status_label: "已关闭", amount: "0.00", count: 0 },
    ],
    alerts: [alert()],
    alert_count: 1,
    highest_level: "warning",
    comparable: true,
    not_comparable_reason: "",
    rule: "综合实际成本 = 材料实际成本净额 + 有效人工费实际成本。",
    boundary: "综合实际成本预警与传统成本预警是两套独立指标，不可互相替代。",
    ...overrides,
  };
}

function item(kind: api.ActualCostAlertKind): HTMLElement {
  return screen.getByLabelText(`综合实际成本预警-${kind}`);
}

describe("ActualCostAlertPanel 综合实际成本预警", () => {
  beforeEach(() => {
    vi.mocked(api.getActualCostAlerts).mockReset();
    vi.mocked(api.getActualCostAlerts).mockResolvedValue({ data: report() });
  });

  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
  });

  it("接近预算以 warning 展示，并显示执行率与阈值", async () => {
    render(<ActualCostAlertPanel projectId="p1" />);
    await waitFor(() => expect(item("actual_cost_near_budget")).toHaveTextContent("接近预算上限"));
    expect(item("actual_cost_near_budget")).toHaveTextContent("需关注");
    expect(item("actual_cost_near_budget")).toHaveTextContent("金额 150.00");
    expect(screen.getAllByTestId("status-badge")[0]).toHaveTextContent("需关注");
    expect(screen.getByText(/预算执行率：85.00%/)).toBeInTheDocument();
    expect(screen.getByText(/预警阈值：达到 80% 提示接近预算，超过 100%/)).toBeInTheDocument();
  });

  it("超预算以 danger 展示并显示超出金额", async () => {
    vi.mocked(api.getActualCostAlerts).mockResolvedValue({
      data: report({
        execution_rate: "120.00",
        actual_cost_total: "1200.00",
        alerts: [
          alert({
            kind: "actual_cost_over_budget",
            level: "danger",
            title: "综合实际成本超预算",
            message: "综合实际成本 1200.00 超过预算总额 1000.00，执行率 120.00%，超出 200.00。",
            amount: "200.00",
            execution_rate: "120.00",
          }),
        ],
        highest_level: "danger",
      }),
    });
    render(<ActualCostAlertPanel projectId="p1" />);
    await waitFor(() => expect(item("actual_cost_over_budget")).toHaveTextContent("超预算"));
    expect(item("actual_cost_over_budget")).toHaveTextContent("金额 200.00");
    expect(screen.getAllByTestId("status-badge")[0]).toHaveTextContent("超预算");
  });

  it("未分配材料成本与未分配人工费分别展示", async () => {
    vi.mocked(api.getActualCostAlerts).mockResolvedValue({
      data: report({
        alerts: [
          alert({
            kind: "unallocated_material_cost",
            scope: "unallocated",
            title: "存在未归属 WBS 的材料实际成本",
            message: "材料实际成本 2000.00 未归属具体 WBS 任务，该金额已计入项目实际成本总额。",
            amount: "2000.00",
            count: 2,
            execution_rate: null,
            source: "材料实际消耗成本归集记录",
          }),
          alert({
            kind: "unallocated_labor_cost",
            scope: "unallocated",
            title: "存在未归属 WBS 的人工费实际成本",
            message: "有效人工费 250.00 未归属本项目 WBS 任务，该金额已计入项目实际成本总额。",
            amount: "250.00",
            count: 1,
            execution_rate: null,
            source: "人工费 WBS 分摊记录",
          }),
        ],
        alert_count: 2,
      }),
    });
    render(<ActualCostAlertPanel projectId="p1" />);
    await waitFor(() => expect(item("unallocated_material_cost")).toHaveTextContent("2,000.00"));
    expect(item("unallocated_material_cost")).toHaveTextContent("2 条");
    expect(item("unallocated_material_cost")).toHaveTextContent("已计入项目实际成本总额");
    expect(item("unallocated_labor_cost")).toHaveTextContent("250.00");
    expect(item("unallocated_labor_cost")).toHaveTextContent("人工费 WBS 分摊记录");
  });

  it("来源已变更人工费提示记录数量与金额", async () => {
    vi.mocked(api.getActualCostAlerts).mockResolvedValue({
      data: report({
        alerts: [
          alert({
            kind: "source_changed_labor",
            scope: "source",
            title: "人工费分摊来源已变更",
            message: "1 条人工费分摊记录来源已变更，金额 600.00；这些记录不计入有效人工费实际成本。",
            amount: "600.00",
            count: 1,
            execution_rate: null,
            source: "人工费 WBS 分摊记录（source_changed）",
          }),
        ],
      }),
    });
    render(<ActualCostAlertPanel projectId="p1" />);
    await waitFor(() => expect(item("source_changed_labor")).toHaveTextContent("600.00"));
    expect(item("source_changed_labor")).toHaveTextContent("1 条");
    expect(item("source_changed_labor")).toHaveTextContent("不计入有效人工费实际成本");
  });

  it("多种预警同时展示", async () => {
    vi.mocked(api.getActualCostAlerts).mockResolvedValue({
      data: report({
        execution_rate: "120.00",
        alerts: [
          alert({ kind: "actual_cost_over_budget", level: "danger", amount: "200.00" }),
          alert({ kind: "unallocated_material_cost", scope: "unallocated", count: 1 }),
          alert({ kind: "source_changed_labor", scope: "source", count: 2 }),
        ],
        alert_count: 3,
        highest_level: "danger",
      }),
    });
    render(<ActualCostAlertPanel projectId="p1" />);
    await waitFor(() => expect(item("actual_cost_over_budget")).toBeInTheDocument());
    expect(item("unallocated_material_cost")).toBeInTheDocument();
    expect(item("source_changed_labor")).toBeInTheDocument();
  });

  it("无预警时显示空状态", async () => {
    vi.mocked(api.getActualCostAlerts).mockResolvedValue({
      data: report({ execution_rate: "20.00", alerts: [], alert_count: 0, highest_level: null }),
    });
    render(<ActualCostAlertPanel projectId="p1" />);
    await waitFor(() =>
      expect(screen.getByLabelText("综合实际成本预警空状态")).toHaveTextContent(
        "没有综合实际成本预警",
      ),
    );
    expect(screen.getByTestId("status-badge")).toHaveTextContent("无预警");
  });

  it("不可计算状态展示原因且不产生百分比预警", async () => {
    vi.mocked(api.getActualCostAlerts).mockResolvedValue({
      data: report({
        budget_status: "no_budget",
        budget_status_label: "未编制预算",
        budget_total: "0.00",
        execution_rate: null,
        comparable: false,
        not_comparable_reason: "项目尚未编制预算",
        alerts: [
          alert({
            kind: "budget_not_comparable",
            level: "info",
            title: "预算执行率不可计算",
            message: "项目尚未编制预算，无法计算综合实际成本预算执行率。",
            amount: "850.00",
            execution_rate: null,
          }),
        ],
        highest_level: "info",
      }),
    });
    render(<ActualCostAlertPanel projectId="p1" />);
    const reason = await screen.findByLabelText("不可计算原因");
    expect(reason).toHaveTextContent("项目尚未编制预算");
    expect(screen.getByText(/预算执行率：—/)).toBeInTheDocument();
    expect(screen.queryByText(/预算执行率：0.00%/)).not.toBeInTheDocument();
    expect(item("budget_not_comparable")).toHaveTextContent("说明");
  });

  it("预算状态组成分别展示草稿、已批准与已关闭", async () => {
    vi.mocked(api.getActualCostAlerts).mockResolvedValue({
      data: report({
        budget_status_breakdown: [
          { status: "draft", status_label: "草稿", amount: "500.00", count: 1 },
          { status: "approved", status_label: "已批准", amount: "1000.00", count: 1 },
          { status: "closed", status_label: "已关闭", amount: "0.00", count: 0 },
        ],
      }),
    });
    render(<ActualCostAlertPanel projectId="p1" />);
    const breakdown = await screen.findByLabelText("预算状态组成");
    expect(breakdown).toHaveTextContent("草稿 1 份 / 500.00");
    expect(breakdown).toHaveTextContent("已批准 1 份 / 1,000.00");
    expect(breakdown).toHaveTextContent("已关闭 0 份 / 0.00");
  });

  it("项目切换时清空旧项目预警", async () => {
    const { rerender } = render(<ActualCostAlertPanel projectId="p1" />);
    await waitFor(() => expect(item("actual_cost_near_budget")).toBeInTheDocument());
    let release: () => void = () => {};
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    vi.mocked(api.getActualCostAlerts).mockImplementation(async () => {
      await gate;
      return { data: report({ project_id: "p2", alerts: [], alert_count: 0, highest_level: null }) };
    });
    rerender(<ActualCostAlertPanel projectId="p2" />);
    expect(screen.queryByLabelText("综合实际成本预警-actual_cost_near_budget")).toBeNull();
    await act(async () => {
      release();
    });
    await waitFor(() =>
      expect(screen.getByLabelText("综合实际成本预警空状态")).toBeInTheDocument(),
    );
    expect(api.getActualCostAlerts).toHaveBeenLastCalledWith("p2");
  });

  it("加载中、错误与重试", async () => {
    let release: () => void = () => {};
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    vi.mocked(api.getActualCostAlerts).mockImplementation(async () => {
      await gate;
      return { data: report() };
    });
    render(<ActualCostAlertPanel projectId="p1" />);
    expect(screen.getByText("加载中…")).toBeInTheDocument();
    await act(async () => {
      release();
    });
    await waitFor(() => expect(item("actual_cost_near_budget")).toBeInTheDocument());

    cleanup();
    let rejectFirst = true;
    vi.mocked(api.getActualCostAlerts).mockImplementation(async () => {
      if (rejectFirst) {
        rejectFirst = false;
        throw new Error("服务不可用");
      }
      return { data: report() };
    });
    render(<ActualCostAlertPanel projectId="p1" />);
    expect(await screen.findByRole("alert")).toHaveTextContent("综合实际成本预警加载失败");
    fireEvent.click(screen.getByRole("button", { name: "重试" }));
    await waitFor(() => expect(item("actual_cost_near_budget")).toBeInTheDocument());
  });

  it("预算变动事件触发刷新", async () => {
    render(<ActualCostAlertPanel projectId="p1" />);
    await waitFor(() => expect(item("actual_cost_near_budget")).toBeInTheDocument());
    expect(api.getActualCostAlerts).toHaveBeenCalledTimes(1);
    vi.mocked(api.getActualCostAlerts).mockResolvedValue({
      data: report({
        execution_rate: "120.00",
        alerts: [alert({ kind: "actual_cost_over_budget", level: "danger", amount: "200.00" })],
        highest_level: "danger",
      }),
    });
    act(() => {
      window.dispatchEvent(new CustomEvent("budgets-updated", { detail: { projectId: "p1" } }));
    });
    await waitFor(() => expect(api.getActualCostAlerts).toHaveBeenCalledTimes(2));
    await waitFor(() => expect(item("actual_cost_over_budget")).toBeInTheDocument());
  });

  it("材料成本归集与冲正变动事件触发刷新", async () => {
    render(<ActualCostAlertPanel projectId="p1" />);
    await waitFor(() => expect(api.getActualCostAlerts).toBeCalledTimes(1));
    act(() => {
      window.dispatchEvent(
        new CustomEvent("material-cost-allocations-updated", { detail: { projectId: "p1" } }),
      );
    });
    await waitFor(() => expect(api.getActualCostAlerts).toHaveBeenCalledTimes(2));
  });

  it("人工费分摊事件触发刷新，其他项目事件忽略", async () => {
    render(<ActualCostAlertPanel projectId="p1" />);
    await waitFor(() => expect(api.getActualCostAlerts).toHaveBeenCalledTimes(1));
    act(() => {
      window.dispatchEvent(
        new CustomEvent("labor-cost-allocations-updated", { detail: { projectId: "p2" } }),
      );
    });
    await waitFor(() => expect(api.getActualCostAlerts).toHaveBeenCalledTimes(1));
    act(() => {
      window.dispatchEvent(
        new CustomEvent("labor-cost-allocations-updated", { detail: { projectId: "p1" } }),
      );
    });
    await waitFor(() => expect(api.getActualCostAlerts).toHaveBeenCalledTimes(2));
  });
});
