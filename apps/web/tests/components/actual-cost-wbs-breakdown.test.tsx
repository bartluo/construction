import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { WbsCostBreakdownPanel } from "@/app/(app)/cost/wbs-cost-breakdown-panel";
import * as api from "@/lib/api-client";

vi.mock("@/lib/api-client", async (importOriginal) => {
  const original = await importOriginal<typeof import("@/lib/api-client")>();
  return { ...original, getWbsCostBreakdown: vi.fn() };
});

function node(id: string, code: string, name: string, parent: string | null = null): api.ActualCostNode {
  return {
    wbs_task_id: id,
    wbs_task_code: code,
    wbs_task_name: name,
    parent_id: parent,
    level: parent === null ? 1 : 2,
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
  };
}

function line(
  category: api.WbsCostCategory,
  overrides: Partial<api.WbsCostBreakdownLine> = {},
): api.WbsCostBreakdownLine {
  return {
    category,
    category_label: category === "material" ? "材料费" : category === "labor" ? "人工费" : "专业分包费",
    business_date: "2026-02-10",
    business_date_status: "ok",
    allocation_created_at: "2026-12-27T10:00:00+00:00",
    source_code: "SRC-1",
    source_name: "来源名称",
    amount: "100.00",
    valid_status: "valid",
    valid_status_label: "有效",
    counted: true,
    source_record_id: `${category}-1`,
    material_allocation_id: null,
    material_reversed_amount: null,
    material_log_no: null,
    labor_allocation_id: null,
    labor_wage_id: null,
    labor_conversion_id: null,
    subcontract_allocation_record_id: null,
    subcontract_expense_id: null,
    subcontract_operation: null,
    note: "",
    ...overrides,
  };
}

function breakdown(overrides: Partial<api.WbsCostBreakdown> = {}): api.WbsCostBreakdown {
  return {
    project_id: "p1",
    wbs_task_id: "t1",
    wbs_task_code: "1",
    wbs_task_name: "主体结构",
    parent_id: null,
    level: 1,
    totals: {
      direct_material_cost: "1000.00",
      direct_labor_cost: "333.33",
      direct_subcontract_cost: "600.00",
      direct_actual_cost: "1933.33",
      descendant_material_cost: "200.00",
      descendant_labor_cost: "0.00",
      descendant_subcontract_cost: "0.00",
      descendant_actual_cost: "200.00",
      total_material_cost: "1200.00",
      total_labor_cost: "333.33",
      total_subcontract_cost: "600.00",
      total_actual_cost: "2133.33",
      direct_line_count: 3,
      direct_balanced: true,
    },
    lines: [
      line("material", {
        source_code: "LOG-0001",
        source_name: "钢筋 HRB400",
        amount: "1000.00",
        business_date: "2026-02-10",
        material_log_no: "LOG-0001",
      }),
      line("labor", {
        source_code: "EXP-0002",
        source_name: "人工费-李四-2026-03 工资",
        amount: "333.33",
        business_date: "2026-03-31",
      }),
      line("subcontract", {
        source_code: "EXP-0003",
        source_name: "钢结构分包",
        amount: "600.00",
        business_date: "2026-01-15",
      }),
    ],
    sources: [
      { category: "material", category_label: "材料费", available: true, reason: "", line_count: 1 },
      { category: "labor", category_label: "人工费", available: true, reason: "", line_count: 1 },
      {
        category: "subcontract",
        category_label: "专业分包费",
        available: true,
        reason: "",
        line_count: 1,
      },
    ],
    descendants: [node("t2", "1.1", "主体", "t1")],
    project_material_cost: "1200.00",
    project_labor_cost: "333.33",
    project_subcontract_cost: "600.00",
    project_actual_cost: "2133.33",
    project_wbs_allocated_cost: "2133.33",
    project_wbs_unallocated_cost: "0.00",
    project_consistent: true,
    rule: "直接明细只含本节点自身记录",
    boundary: "只读，不产生成本记录",
    ...overrides,
  };
}

function renderPanel(projectId = "p1", taskId = "t1", code = "1", name = "主体结构") {
  return render(
    <WbsCostBreakdownPanel
      projectId={projectId}
      taskId={taskId}
      taskCode={code}
      taskName={name}
      onClose={() => {}}
    />,
  );
}

function tableRows(): HTMLElement[] {
  const table = screen.getByRole("table", { name: "节点直接成本明细" });
  return within(table).getAllByRole("row").slice(1);
}

describe("WbsCostBreakdownPanel 节点综合成本穿透", () => {
  beforeEach(() => {
    vi.mocked(api.getWbsCostBreakdown).mockReset();
    vi.mocked(api.getWbsCostBreakdown).mockResolvedValue({ data: breakdown() });
  });

  afterEach(() => {
    cleanup();
  });

  it("按请求返回展示三类明细与金额核对", async () => {
    renderPanel();
    expect(await screen.findByLabelText("节点综合成本明细穿透")).toBeInTheDocument();
    expect(api.getWbsCostBreakdown).toHaveBeenCalledWith("p1", "t1");

    const panel = screen.getByLabelText("节点综合成本明细穿透");
    const totals = within(panel).getAllByRole("definition").map((item) => item.textContent);
    expect(totals).toEqual([
      "1,000.00",
      "333.33",
      "600.00",
      "1,933.33",
      "200.00",
      "0.00",
      "0.00",
      "200.00",
      "2,133.33",
      "0.00",
      "2,133.33",
      "核对一致",
    ]);
    expect(within(panel).getByText("后代成本合计（不计入直接）")).toBeInTheDocument();

    await waitFor(() => expect(tableRows()).toHaveLength(3));
    const labels = tableRows().map((row) => within(row).getAllByRole("cell")[0].textContent);
    expect(labels).toEqual(["专业分包费", "材料费", "人工费"]);
  });

  it("按成本类型筛选只保留对应明细", async () => {
    renderPanel();
    await screen.findByLabelText("节点综合成本明细穿透");
    await waitFor(() => expect(tableRows()).toHaveLength(3));

    fireEvent.click(screen.getByLabelText("按人工费筛选"));
    await waitFor(() => expect(tableRows()).toHaveLength(1));
    expect(screen.getByText("EXP-0002")).toBeInTheDocument();
    expect(screen.queryByText("LOG-0001")).not.toBeInTheDocument();

    fireEvent.click(screen.getByLabelText("按全部成本筛选"));
    await waitFor(() => expect(tableRows()).toHaveLength(3));
  });

  it("按业务日期排序，可切换升序与降序", async () => {
    renderPanel();
    await screen.findByLabelText("节点综合成本明细穿透");
    await waitFor(() => expect(tableRows()).toHaveLength(3));

    const firstDate = () => within(tableRows()[0]).getAllByRole("cell")[1].textContent;
    expect(firstDate()).toBe("2026-01-15");

    fireEvent.click(screen.getByLabelText("按业务日期切换排序"));
    await waitFor(() => expect(firstDate()).toBe("2026-03-31"));
    expect(screen.getByLabelText("按业务日期切换排序")).toHaveTextContent("业务日期降序");
  });

  it("人工费业务日期展示来源支出日期，并同时展示分摊登记时间", async () => {
    renderPanel();
    await screen.findByLabelText("节点综合成本明细穿透");
    await waitFor(() => expect(tableRows()).toHaveLength(3));

    const laborRow = tableRows().find(
      (row) => within(row).getAllByRole("cell")[0].textContent === "人工费",
    );
    expect(laborRow).toBeDefined();
    const cells = within(laborRow as HTMLElement).getAllByRole("cell");
    // 业务日期 = 来源支出 spent_on（2026-03-31），不是分摊登记时间
    expect(cells[1].textContent).toBe("2026-03-31");
    // 分摊登记时间单独展示
    expect(cells[2].textContent).toBe("2026-12-27T10:00:00+00:00");
  });

  it("业务日期不可用时显示明确说明而不是空白", async () => {
    vi.mocked(api.getWbsCostBreakdown).mockResolvedValue({
      data: breakdown({
        lines: [
          line("material", { source_code: "LOG-0001", source_name: "钢筋 HRB400" }),
          line("labor", {
            source_code: "EXP-0002",
            source_name: "人工费",
            business_date: "",
            business_date_status: "empty",
            allocation_created_at: "2026-12-27T10:00:00+00:00",
            note: "来源支出日期缺失，业务日期不可用",
          }),
        ],
      }),
    });
    renderPanel();
    await screen.findByLabelText("节点综合成本明细穿透");
    await waitFor(() => expect(tableRows()).toHaveLength(2));

    const unavailableRow = tableRows().find(
      (row) => within(row).getAllByRole("cell")[0].textContent === "人工费",
    );
    expect(within(unavailableRow as HTMLElement).getByText("业务日期不可用")).toBeInTheDocument();
    expect(within(unavailableRow as HTMLElement).getByText(/来源支出日期缺失/)).toBeInTheDocument();
    // 分摊登记时间仍展示
    expect(within(unavailableRow as HTMLElement).getAllByRole("cell")[2].textContent).toBe(
      "2026-12-27T10:00:00+00:00",
    );
  });

  it("日期不可用的行在排序时排在末尾", async () => {
    vi.mocked(api.getWbsCostBreakdown).mockResolvedValue({
      data: breakdown({
        lines: [
          line("material", { source_code: "LOG-0001", business_date: "2026-02-10" }),
          line("labor", {
            source_code: "EXP-0002",
            business_date: "",
            business_date_status: "invalid",
            allocation_created_at: "2026-12-27T10:00:00+00:00",
            note: "来源支出日期不可解析",
          }),
          line("subcontract", { source_code: "EXP-0003", business_date: "2026-01-15" }),
        ],
      }),
    });
    renderPanel();
    await screen.findByLabelText("节点综合成本明细穿透");
    await waitFor(() => expect(tableRows()).toHaveLength(3));
    const labels = tableRows().map((row) => within(row).getAllByRole("cell")[0].textContent);
    expect(labels[labels.length - 1]).toBe("人工费");
  });

  it("部分来源不可用时说明原因且其余明细照常展示", async () => {
    vi.mocked(api.getWbsCostBreakdown).mockResolvedValue({
      data: breakdown({
        lines: breakdown().lines.filter((item) => item.category !== "labor"),
        sources: [
          { category: "material", category_label: "材料费", available: true, reason: "", line_count: 1 },
          {
            category: "labor",
            category_label: "人工费",
            available: false,
            reason: "人工费明细不可用：ValueError",
            line_count: 0,
          },
          {
            category: "subcontract",
            category_label: "专业分包费",
            available: true,
            reason: "",
            line_count: 1,
          },
        ],
        totals: { ...breakdown().totals, direct_balanced: false, direct_line_count: 2 },
      }),
    });
    renderPanel();

    expect(await screen.findByLabelText("部分来源不可用")).toBeInTheDocument();
    expect(screen.getByText(/人工费明细不可用：ValueError/)).toBeInTheDocument();
    expect(screen.getByText("核对不成立")).toBeInTheDocument();
    await waitFor(() => expect(tableRows()).toHaveLength(2));
    expect(screen.getByText("LOG-0001")).toBeInTheDocument();
    expect(screen.getByText("EXP-0003")).toBeInTheDocument();
  });

  it("请求失败时展示原因并可重试", async () => {
    vi.mocked(api.getWbsCostBreakdown).mockRejectedValueOnce(new Error("boom"));
    renderPanel();
    expect(await screen.findByLabelText("节点成本穿透失败")).toBeInTheDocument();

    fireEvent.click(screen.getByText("重试"));
    await waitFor(() => expect(api.getWbsCostBreakdown).toHaveBeenCalledTimes(2));
    expect(await screen.findByText("核对一致")).toBeInTheDocument();
  });

  it("空明细展示空状态而不是 0 元核对成功", async () => {
    vi.mocked(api.getWbsCostBreakdown).mockResolvedValue({
      data: breakdown({ lines: [], descendants: [] }),
    });
    renderPanel();
    expect(await screen.findByText("该节点暂无直接成本明细")).toBeInTheDocument();
    expect(screen.getByText("该节点没有后代节点")).toBeInTheDocument();
  });

  it("重复点击刷新不会重复累计请求结果", async () => {
    renderPanel();
    await screen.findByText("核对一致");
    const refresh = screen.getByLabelText("刷新节点成本穿透");
    fireEvent.click(refresh);
    fireEvent.click(refresh);
    await waitFor(() => expect(api.getWbsCostBreakdown).toHaveBeenCalledTimes(3));
    expect(screen.getAllByText("核对一致")).toHaveLength(1);
  });

  it("切换节点时清空旧结果并丢弃迟到响应", async () => {
    let resolveFirst: (value: { data: api.WbsCostBreakdown }) => void = () => {};
    vi.mocked(api.getWbsCostBreakdown).mockImplementationOnce(
      () => new Promise((resolve) => {
        resolveFirst = resolve;
      }),
    );
    const view = renderPanel();

    view.rerender(
      <WbsCostBreakdownPanel
        projectId="p1"
        taskId="t2"
        taskCode="1.1"
        taskName="主体"
        onClose={() => {}}
      />,
    );
    await waitFor(() => expect(api.getWbsCostBreakdown).toHaveBeenLastCalledWith("p1", "t2"));
    expect(await screen.findByText("核对一致")).toBeInTheDocument();

    await act(async () => {
      resolveFirst({
        data: breakdown({ wbs_task_id: "t1", wbs_task_code: "1", lines: [], descendants: [] }),
      });
    });
    expect(screen.queryByText("该节点暂无直接成本明细")).not.toBeInTheDocument();
    expect(screen.getByText("节点成本穿透：1.1 主体")).toBeInTheDocument();
  });

  it("切换项目时清空旧结果并丢弃迟到响应", async () => {
    let resolveFirst: (value: { data: api.WbsCostBreakdown }) => void = () => {};
    vi.mocked(api.getWbsCostBreakdown).mockImplementationOnce(
      () => new Promise((resolve) => {
        resolveFirst = resolve;
      }),
    );
    const view = renderPanel();

    view.rerender(
      <WbsCostBreakdownPanel
        projectId="p2"
        taskId="t9"
        taskCode="9"
        taskName="新项目任务"
        onClose={() => {}}
      />,
    );
    await waitFor(() => expect(api.getWbsCostBreakdown).toHaveBeenLastCalledWith("p2", "t9"));
    expect(await screen.findByText("核对一致")).toBeInTheDocument();

    await act(async () => {
      resolveFirst({ data: breakdown({ project_id: "p1" }) });
    });
    expect(screen.queryByText("节点成本穿透：1 主体结构")).not.toBeInTheDocument();
    expect(screen.getByText("节点成本穿透：9 新项目任务")).toBeInTheDocument();
  });
});
