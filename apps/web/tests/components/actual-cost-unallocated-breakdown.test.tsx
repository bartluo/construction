import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { UnallocatedCostBreakdownPanel } from "@/app/(app)/cost/unallocated-cost-breakdown-panel";
import * as api from "@/lib/api-client";

vi.mock("@/lib/api-client", async (importOriginal) => {
  const original = await importOriginal<typeof import("@/lib/api-client")>();
  return { ...original, getUnallocatedCostBreakdown: vi.fn() };
});

function line(
  category: api.UnallocatedCategory,
  overrides: Partial<api.UnallocatedCostLine> = {},
): api.UnallocatedCostLine {
  return {
    category,
    category_label:
      category === "material" ? "材料费" : category === "labor" ? "人工费" : "专业分包费",
    business_date: "2026-02-10",
    business_date_status: "ok",
    allocation_created_at: null,
    source_code: "SRC-1",
    source_name: "来源名称",
    amount: "100.00",
    valid_status: "valid",
    valid_status_label: "有效",
    counted: true,
    source_record_id: `${category}-1`,
    unallocated_reason: "NO_WBS_ALLOCATION",
    unallocated_reason_label: "从未建立 WBS 归集关系",
    material_allocation_id: null,
    material_log_no: null,
    material_log_date: null,
    material_code: null,
    material_name: null,
    material_specification: null,
    material_quantity: null,
    material_reversed_amount: null,
    labor_allocation_id: null,
    labor_expense_id: null,
    labor_expense_code: null,
    labor_expense_name: null,
    labor_wage_id: null,
    labor_conversion_id: null,
    labor_source_changed: false,
    subcontract_expense_id: null,
    subcontract_expense_code: null,
    subcontract_expense_name: null,
    subcontract_payee: null,
    subcontract_allocation_status: null,
    note: "",
    ...overrides,
  };
}

function summary(
  category: api.UnallocatedCategory,
  overrides: Partial<api.UnallocatedCategorySummary> = {},
): api.UnallocatedCategorySummary {
  return {
    category,
    category_label:
      category === "material" ? "材料费" : category === "labor" ? "人工费" : "专业分包费",
    available: true,
    reason: "",
    unallocated_cost: "0.00",
    unallocated_count: 0,
    project_cost: "0.00",
    allocated_cost: "0.00",
    conserved: true,
    source_changed_cost: "0.00",
    source_changed_count: 0,
    ...overrides,
  };
}

function breakdown(
  overrides: Partial<api.UnallocatedCostBreakdown> = {},
): api.UnallocatedCostBreakdown {
  return {
    project_id: "p1",
    categories: [
      summary("material", {
        unallocated_cost: "1000.00",
        unallocated_count: 1,
        project_cost: "1000.00",
      }),
      summary("labor", {
        unallocated_cost: "333.33",
        unallocated_count: 1,
        project_cost: "333.33",
        source_changed_cost: "200.00",
        source_changed_count: 1,
      }),
      summary("subcontract", {
        unallocated_cost: "600.00",
        unallocated_count: 1,
        project_cost: "600.00",
      }),
    ],
    lines: [
      line("material", {
        source_code: "LOG-0001",
        source_name: "HRB400 钢筋",
        amount: "1000.00",
        business_date: "2026-02-10",
        material_log_no: "LOG-0001",
      }),
      line("labor", {
        source_code: "EXP-0002",
        source_name: "人工费-李四",
        amount: "333.33",
        business_date: "2026-03-31",
        allocation_created_at: "2026-12-27T10:00:00+00:00",
        unallocated_reason: "WBS_ALLOCATION_INVALID",
        unallocated_reason_label: "WBS 归集关系不满足当前项目或有效性约束",
      }),
      line("subcontract", {
        source_code: "EXP-0003",
        source_name: "钢结构分包",
        amount: "600.00",
        business_date: "2026-01-15",
        subcontract_payee: "某分包公司",
      }),
    ],
    project_material_cost: "1000.00",
    project_labor_cost: "333.33",
    project_subcontract_cost: "600.00",
    project_actual_cost: "1933.33",
    project_wbs_allocated_cost: "0.00",
    project_wbs_unallocated_cost: "1933.33",
    project_consistent: true,
    source_changed_labor_cost: "200.00",
    source_changed_labor_count: 1,
    rule: "未分配明细只列出没有有效 WBS 归属的三类来源记录",
    boundary: "只读，不产生成本记录",
    ...overrides,
  };
}

function renderPanel(projectId = "p1") {
  return render(<UnallocatedCostBreakdownPanel projectId={projectId} onClose={() => {}} />);
}

function tableRows(): HTMLElement[] {
  const table = screen.getByRole("table", { name: "未分配成本明细" });
  return within(table).getAllByRole("row").slice(1);
}

describe("UnallocatedCostBreakdownPanel 项目级未分配成本明细", () => {
  beforeEach(() => {
    vi.mocked(api.getUnallocatedCostBreakdown).mockReset();
    vi.mocked(api.getUnallocatedCostBreakdown).mockResolvedValue({ data: breakdown() });
  });

  afterEach(() => {
    cleanup();
  });

  it("展示三类未分配成本、分类金额与项目未分配总额", async () => {
    renderPanel();
    expect(await screen.findByLabelText("WBS 未分配成本明细")).toBeInTheDocument();
    expect(api.getUnallocatedCostBreakdown).toHaveBeenCalledWith("p1");

    const panel = screen.getByLabelText("WBS 未分配成本明细");
    expect(within(panel).getByText("项目未分配成本总额")).toBeInTheDocument();
    expect(within(panel).getAllByText("1,933.33").length).toBeGreaterThanOrEqual(1);
    expect(within(panel).getAllByText("1,000.00").length).toBeGreaterThanOrEqual(1);
    expect(within(panel).getAllByText("600.00").length).toBeGreaterThanOrEqual(1);
    expect(within(panel).getByText("核对一致")).toBeInTheDocument();

    await waitFor(() => expect(tableRows()).toHaveLength(3));
    const labels = tableRows().map((row) => within(row).getAllByRole("cell")[0].textContent);
    expect(labels).toEqual(["材料费", "人工费", "专业分包费"]);
  });

  it("按成本类别筛选只保留对应明细", async () => {
    renderPanel();
    await screen.findByLabelText("WBS 未分配成本明细");
    await waitFor(() => expect(tableRows()).toHaveLength(3));

    fireEvent.click(screen.getByLabelText("按人工费筛选未分配"));
    await waitFor(() => expect(tableRows()).toHaveLength(1));
    expect(screen.getByText("EXP-0002")).toBeInTheDocument();
    expect(screen.queryByText("LOG-0001")).not.toBeInTheDocument();

    fireEvent.click(screen.getByLabelText("按全部类别筛选未分配"));
    await waitFor(() => expect(tableRows()).toHaveLength(3));
  });

  it("人工费同时展示业务日期与分摊登记时间", async () => {
    renderPanel();
    await screen.findByLabelText("WBS 未分配成本明细");
    await waitFor(() => expect(tableRows()).toHaveLength(3));

    const laborRow = tableRows().find(
      (row) => within(row).getAllByRole("cell")[0].textContent === "人工费",
    );
    expect(laborRow).toBeDefined();
    const cells = within(laborRow as HTMLElement).getAllByRole("cell");
    expect(cells[1].textContent).toBe("2026-03-31");
    expect(cells[2].textContent).toBe("2026-12-27T10:00:00+00:00");
  });

  it("展示未分配原因与未分配原因代码", async () => {
    renderPanel();
    await screen.findByLabelText("WBS 未分配成本明细");
    await waitFor(() => expect(tableRows()).toHaveLength(3));

    expect(screen.getAllByText("从未建立 WBS 归集关系").length).toBeGreaterThanOrEqual(2);
    expect(screen.getAllByText("NO_WBS_ALLOCATION").length).toBeGreaterThanOrEqual(2);
    expect(
      screen.getByText("WBS 归集关系不满足当前项目或有效性约束"),
    ).toBeInTheDocument();
    expect(screen.getByText("WBS_ALLOCATION_INVALID")).toBeInTheDocument();
  });

  it("source_changed 人工费单独披露且不计入有效未分配金额", async () => {
    vi.mocked(api.getUnallocatedCostBreakdown).mockResolvedValue({
      data: breakdown({
        lines: [
          line("labor", {
            source_code: "EXP-0009",
            source_name: "人工费-已变更",
            amount: "200.00",
            valid_status: "source_changed",
            valid_status_label: "来源已变更，不计入有效成本",
            counted: false,
            unallocated_reason: "SOURCE_CHANGED",
            unallocated_reason_label: "来源已变化，保留记录但不计入有效成本",
            labor_source_changed: true,
            allocation_created_at: "2026-12-27T10:00:00+00:00",
          }),
        ],
        categories: [
          summary("material"),
          summary("labor", {
            unallocated_cost: "0.00",
            unallocated_count: 0,
            project_cost: "0.00",
            source_changed_cost: "200.00",
            source_changed_count: 1,
          }),
          summary("subcontract"),
        ],
        project_actual_cost: "0.00",
        project_wbs_allocated_cost: "0.00",
        project_wbs_unallocated_cost: "0.00",
        project_consistent: true,
        source_changed_labor_cost: "200.00",
        source_changed_labor_count: 1,
      }),
    });
    renderPanel();
    await screen.findByLabelText("WBS 未分配成本明细");
    await waitFor(() => expect(tableRows()).toHaveLength(1));

    expect(screen.getByText("来源已变更人工费（不计入有效）")).toBeInTheDocument();
    expect(screen.getAllByText("200.00").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText("来源已变更，不计入有效成本")).toBeInTheDocument();
    expect(screen.getByText("来源已变化，保留记录但不计入有效成本")).toBeInTheDocument();
    expect(screen.getByText("SOURCE_CHANGED")).toBeInTheDocument();
  });

  it("部分来源不可用时说明原因且其余来源照常展示", async () => {
    vi.mocked(api.getUnallocatedCostBreakdown).mockResolvedValue({
      data: breakdown({
        categories: [
          summary("material", {
            available: false,
            reason: "材料费未分配明细不可用：RuntimeError",
            conserved: false,
          }),
          summary("labor", { unallocated_cost: "333.33", project_cost: "333.33" }),
          summary("subcontract", { unallocated_cost: "600.00", project_cost: "600.00" }),
        ],
        project_consistent: false,
      }),
    });
    renderPanel();
    expect(await screen.findByLabelText("部分来源不可用")).toBeInTheDocument();
    expect(screen.getByText(/材料费未分配明细不可用：RuntimeError/)).toBeInTheDocument();
    expect(screen.getByText("核对不成立")).toBeInTheDocument();
  });

  it("请求失败时展示原因并可重试", async () => {
    vi.mocked(api.getUnallocatedCostBreakdown).mockRejectedValueOnce(new Error("boom"));
    renderPanel();
    expect(await screen.findByLabelText("未分配成本明细失败")).toBeInTheDocument();

    fireEvent.click(screen.getByText("重试"));
    await waitFor(() => expect(api.getUnallocatedCostBreakdown).toHaveBeenCalledTimes(2));
    expect(await screen.findByText("核对一致")).toBeInTheDocument();
  });

  it("空数据展示空状态", async () => {
    vi.mocked(api.getUnallocatedCostBreakdown).mockResolvedValue({
      data: breakdown({
        lines: [],
        categories: [
          summary("material"),
          summary("labor"),
          summary("subcontract"),
        ],
        project_actual_cost: "0.00",
        project_wbs_allocated_cost: "0.00",
        project_wbs_unallocated_cost: "0.00",
        source_changed_labor_cost: "0.00",
        source_changed_labor_count: 0,
      }),
    });
    renderPanel();
    expect(await screen.findByText("该类别暂无未分配成本")).toBeInTheDocument();
  });

  it("加载中展示加载状态", async () => {
    vi.mocked(api.getUnallocatedCostBreakdown).mockImplementation(
      () => new Promise(() => {}),
    );
    renderPanel();
    expect(await screen.findByText("未分配成本明细加载中…")).toBeInTheDocument();
  });

  it("切换项目时清空旧数据并丢弃迟到的旧请求", async () => {
    let resolveFirst: (value: { data: api.UnallocatedCostBreakdown }) => void = () => {};
    vi.mocked(api.getUnallocatedCostBreakdown).mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          resolveFirst = resolve;
        }),
    );
    const view = renderPanel();

    view.rerender(<UnallocatedCostBreakdownPanel projectId="p2" onClose={() => {}} />);
    await waitFor(() => expect(api.getUnallocatedCostBreakdown).toHaveBeenLastCalledWith("p2"));
    expect(await screen.findByText("核对一致")).toBeInTheDocument();

    await act(async () => {
      resolveFirst({ data: breakdown({ project_id: "p1", project_wbs_unallocated_cost: "999.00" }) });
    });
    // 旧项目迟到响应不得覆盖新项目数据
    expect(screen.queryByText("999.00")).not.toBeInTheDocument();
    expect(screen.getAllByText("1,933.33").length).toBeGreaterThanOrEqual(1);
  });

  it("重复点击刷新不会重复累计请求结果", async () => {
    renderPanel();
    await screen.findByText("核对一致");
    const refresh = screen.getByLabelText("刷新未分配成本明细");
    fireEvent.click(refresh);
    fireEvent.click(refresh);
    await waitFor(() => expect(api.getUnallocatedCostBreakdown).toHaveBeenCalledTimes(3));
    expect(screen.getAllByText("核对一致")).toHaveLength(1);
  });
});
