import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ProjectCostLedgerPanel } from "@/app/(app)/cost/project-cost-ledger-panel";
import * as api from "@/lib/api-client";

vi.mock("@/lib/api-client", async (importOriginal) => {
  const original = await importOriginal<typeof import("@/lib/api-client")>();
  return { ...original, getProjectCostLedger: vi.fn() };
});

const mockedGetLedger = api.getProjectCostLedger as unknown as ReturnType<typeof vi.fn>;

function line(
  category: api.LedgerCategory,
  overrides: Partial<api.ProjectCostLedgerLine> = {},
): api.ProjectCostLedgerLine {
  const label =
    category === "material" ? "材料费" : category === "labor" ? "人工费" : "专业分包费";
  return {
    category,
    category_label: label,
    business_date: "2026-02-10",
    business_date_status: "ok",
    allocation_created_at: null,
    source_code: "SRC-1",
    source_name: "来源名称",
    amount: "100.00",
    wbs_task_id: null,
    wbs_task_code: null,
    wbs_task_name: null,
    allocation_status: "unallocated",
    allocation_status_label: "未分配",
    valid_status: "valid",
    valid_status_label: "有效",
    counted: true,
    source_record_id: `${category}-1`,
    source_reference: "REF-1",
    note: "",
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
    subcontract_allocation_record_id: null,
    subcontract_allocation_operation: null,
    ...overrides,
  };
}

function summary(
  category: api.LedgerCategory,
  overrides: Partial<api.LedgerCategorySummary> = {},
): api.LedgerCategorySummary {
  const label =
    category === "material" ? "材料费" : category === "labor" ? "人工费" : "专业分包费";
  return {
    category,
    category_label: label,
    available: true,
    reason: "",
    project_cost: "0.00",
    allocated_cost: "0.00",
    unallocated_cost: "0.00",
    allocated_count: 0,
    unallocated_count: 0,
    source_changed_cost: "0.00",
    source_changed_count: 0,
    line_count: 0,
    conserved: true,
    ...overrides,
  };
}

function ledger(overrides: Partial<api.ProjectCostLedger> = {}): api.ProjectCostLedger {
  return {
    project_id: "p1",
    categories: [
      summary("material", {
        project_cost: "2000.00",
        allocated_cost: "1000.00",
        unallocated_cost: "1000.00",
      }),
      summary("labor", {
        project_cost: "100.00",
        allocated_cost: "100.00",
        source_changed_cost: "200.00",
        source_changed_count: 1,
      }),
      summary("subcontract", {
        project_cost: "1000.00",
        allocated_cost: "600.00",
        unallocated_cost: "400.00",
      }),
    ],
    lines: [
      line("material", {
        amount: "1000.00",
        wbs_task_id: "t1",
        wbs_task_code: "1",
        wbs_task_name: "主体结构",
        allocation_status: "allocated",
        allocation_status_label: "已分配",
        material_log_no: "LOG-001",
        material_code: "MAT-01",
        material_name: "C30 混凝土",
        material_specification: "C30",
        material_quantity: "10.000",
        source_record_id: "mat-alloc-1",
      }),
      line("material", {
        amount: "1000.00",
        source_record_id: "mat-alloc-2",
        source_code: "LOG-002",
      }),
      line("labor", {
        amount: "100.00",
        allocation_created_at: "2026-03-31T09:00:00",
        business_date: "2026-03-31",
        labor_expense_code: "EXP-1",
        labor_expense_name: "人工费支出",
        source_record_id: "labor-alloc-1",
        source_code: "EXP-1",
        source_name: "人工费支出",
      }),
      line("labor", {
        amount: "200.00",
        business_date: "2026-03-31",
        valid_status: "source_changed",
        valid_status_label: "来源已变更，不计入有效成本",
        counted: false,
        labor_source_changed: true,
        source_record_id: "labor-alloc-2",
        source_code: "EXP-2",
        source_name: "已变更人工费",
      }),
      line("subcontract", {
        amount: "600.00",
        wbs_task_id: "t1",
        wbs_task_code: "1",
        wbs_task_name: "主体结构",
        allocation_status: "allocated",
        allocation_status_label: "已分配",
        subcontract_expense_code: "SUB-1",
        subcontract_expense_name: "主体分包",
        subcontract_payee: "华建分包",
        source_record_id: "sub-exp-1",
        source_code: "SUB-1",
        source_name: "主体分包",
        business_date: "2026-03-31",
      }),
      line("subcontract", {
        amount: "400.00",
        subcontract_expense_code: "SUB-2",
        subcontract_expense_name: "未归集分包",
        subcontract_payee: "华建分包",
        source_record_id: "sub-exp-2",
        source_code: "SUB-2",
        source_name: "未归集分包",
        business_date: "2026-03-31",
      }),
    ],
    total_lines: 6,
    page: null,
    page_size: null,
    project_material_cost: "2000.00",
    project_labor_cost: "100.00",
    project_subcontract_cost: "1000.00",
    project_actual_cost: "3100.00",
    allocated_cost: "1700.00",
    unallocated_cost: "1400.00",
    source_changed_labor_cost: "200.00",
    source_changed_labor_count: 1,
    reconciled: true,
    reconcile_message: "",
    rule: "综合台账口径",
    boundary: "只读边界",
    ...overrides,
  };
}

function resolve(data: api.ProjectCostLedger) {
  return Promise.resolve({ data });
}

function deferred<T>() {
  let resolveFn!: (value: T) => void;
  let rejectFn!: (reason?: unknown) => void;
  const promise = new Promise<T>((resolvePromise, rejectPromise) => {
    resolveFn = resolvePromise;
    rejectFn = rejectPromise;
  });
  return { promise, resolve: resolveFn, reject: rejectFn };
}

describe("ProjectCostLedgerPanel", () => {
  beforeEach(() => {
    mockedGetLedger.mockReset();
  });

  afterEach(() => {
    cleanup();
  });

  it("三类成本统一展示且金额与后端响应一致", async () => {
    mockedGetLedger.mockImplementation(() => resolve(ledger()));
    render(<ProjectCostLedgerPanel projectId="p1" />);
    await screen.findByText("实际成本综合明细台账");

    expect(screen.getAllByText("材料费").length).toBeGreaterThan(0);
    expect(screen.getAllByText("人工费").length).toBeGreaterThan(0);
    expect(screen.getAllByText("专业分包费").length).toBeGreaterThan(0);

    // 项目汇总区金额来自后端响应
    expect(screen.getByText("3,100.00")).toBeInTheDocument();
    expect(screen.getAllByText("1,700.00").length).toBeGreaterThan(0);
    expect(screen.getAllByText("1,400.00").length).toBeGreaterThan(0);
    expect(screen.getAllByText("核对一致").length).toBeGreaterThan(0);

    // 来源已变更异常金额单独披露
    expect(screen.getAllByText("200.00").length).toBeGreaterThan(0);
  });

  it("已分配记录展示 WBS 任务，未分配记录展示未分配状态", async () => {
    mockedGetLedger.mockImplementation(() => resolve(ledger()));
    render(<ProjectCostLedgerPanel projectId="p1" />);
    await screen.findByText("实际成本综合明细台账");
    expect(screen.getAllByText("主体结构").length).toBeGreaterThan(0);
    expect(screen.getAllByText("1").length).toBeGreaterThan(0);
    expect(screen.getAllByText("已分配").length).toBeGreaterThan(0);
    expect(screen.getAllByText("未分配").length).toBeGreaterThan(0);
  });

  it("原始来源凭据展示", async () => {
    mockedGetLedger.mockImplementation(() => resolve(ledger()));
    render(<ProjectCostLedgerPanel projectId="p1" />);
    await screen.findByText("实际成本综合明细台账");
    expect(screen.getByText(/施工日志 LOG-001/)).toBeInTheDocument();
    expect(screen.getByText("SUB-1 · 主体分包 · 华建分包")).toBeInTheDocument();
    expect(screen.getByText("mat-alloc-1")).toBeInTheDocument();
  });

  it("source_changed 记录醒目展示且不计入有效成本", async () => {
    mockedGetLedger.mockImplementation(() => resolve(ledger()));
    render(<ProjectCostLedgerPanel projectId="p1" />);
    await screen.findByText("实际成本综合明细台账");
    expect(screen.getByText("来源已变更，不计入有效成本")).toBeInTheDocument();
    expect(screen.getByText("不计入有效成本")).toBeInTheDocument();
  });

  it("类别筛选请求后端且不重复累计金额", async () => {
    mockedGetLedger.mockImplementation((_id: string, query: api.ProjectCostLedgerQuery) =>
      resolve(ledger({ lines: query.category ? ledger().lines.filter((l) => l.category === query.category) : ledger().lines })),
    );
    render(<ProjectCostLedgerPanel projectId="p1" />);
    await screen.findByText("实际成本综合明细台账");

    fireEvent.change(screen.getByLabelText("按成本类别筛选"), { target: { value: "material" } });

    await waitFor(() => {
      const lastCall = mockedGetLedger.mock.calls.at(-1);
      expect(lastCall?.[1]).toMatchObject({ category: "material" });
    });
    await screen.findByText("3,100.00");
    expect(screen.getAllByText("3,100.00").length).toBe(1);
  });

  it("日期、WBS、分配状态、有效状态、关键字筛选分别传参", async () => {
    mockedGetLedger.mockImplementation(() => resolve(ledger()));
    render(<ProjectCostLedgerPanel projectId="p1" />);
    await screen.findByText("实际成本综合明细台账");

    fireEvent.change(screen.getByLabelText("业务日期起"), { target: { value: "2026-02-01" } });
    fireEvent.change(screen.getByLabelText("业务日期止"), { target: { value: "2026-02-28" } });
    fireEvent.change(screen.getByLabelText("按 WBS 任务筛选"), { target: { value: "t1" } });
    fireEvent.change(screen.getByLabelText("按分配状态筛选"), { target: { value: "allocated" } });
    fireEvent.change(screen.getByLabelText("按有效状态筛选"), { target: { value: "source_changed" } });
    fireEvent.change(screen.getByLabelText("按关键字筛选"), { target: { value: "LOG-001" } });

    await waitFor(() => {
      const lastCall = mockedGetLedger.mock.calls.at(-1);
      expect(lastCall?.[1]).toMatchObject({
        date_from: "2026-02-01",
        date_to: "2026-02-28",
        wbs_task_id: "t1",
        allocation_status: "allocated",
        valid_status: "source_changed",
        keyword: "LOG-001",
      });
    });
  });

  it("清空筛选后恢复完整明细", async () => {
    mockedGetLedger.mockImplementation(() => resolve(ledger()));
    render(<ProjectCostLedgerPanel projectId="p1" />);
    await screen.findByText("实际成本综合明细台账");

    fireEvent.change(screen.getByLabelText("按成本类别筛选"), { target: { value: "material" } });
    await waitFor(() => {
      expect(mockedGetLedger.mock.calls.at(-1)?.[1]).toMatchObject({ category: "material" });
    });

    const clearButton = screen.getByLabelText("清空筛选条件");
    expect(clearButton).toBeEnabled();
    fireEvent.click(clearButton);

    await waitFor(() => {
      const lastCall = mockedGetLedger.mock.calls.at(-1);
      expect(lastCall?.[1]).toEqual({ page: 1, page_size: 20 });
    });
  });

  it("项目切换清空旧数据并隔离迟到旧请求", async () => {
    const first = deferred<{ data: api.ProjectCostLedger }>();
    const second = deferred<{ data: api.ProjectCostLedger }>();
    mockedGetLedger.mockImplementationOnce(() => first.promise);
    mockedGetLedger.mockImplementationOnce(() => second.promise);

    const { rerender } = render(<ProjectCostLedgerPanel projectId="p1" />);
    rerender(<ProjectCostLedgerPanel projectId="p2" />);

    // 新项目先返回
    await act(async () => {
      second.resolve({ data: ledger({ project_id: "p2", project_actual_cost: "9999.00" }) });
      await Promise.resolve();
    });
    await waitFor(() => {
      expect(screen.getByText("9,999.00")).toBeInTheDocument();
    });

    // 旧项目迟到返回，不应覆盖新项目
    await act(async () => {
      first.resolve({ data: ledger({ project_id: "p1", project_actual_cost: "1111.00" }) });
      await Promise.resolve();
    });
    expect(screen.queryByText("1,111.00")).not.toBeInTheDocument();
    expect(screen.getByText("9,999.00")).toBeInTheDocument();
  });

  it("加载、失败与重试状态", async () => {
    mockedGetLedger.mockImplementationOnce(() => Promise.reject(new Error("boom")));
    render(<ProjectCostLedgerPanel projectId="p1" />);
    await screen.findByText(/实际成本综合明细台账加载失败/);

    mockedGetLedger.mockImplementationOnce(() => resolve(ledger()));
    fireEvent.click(screen.getByLabelText("重试"));
    await screen.findByText("实际成本综合明细台账");
    expect(screen.getByText("3,100.00")).toBeInTheDocument();
  });

  it("空数据状态", async () => {
    mockedGetLedger.mockImplementation(() =>
      resolve(
        ledger({
          lines: [],
          total_lines: 0,
          categories: [
            summary("material"),
            summary("labor"),
            summary("subcontract"),
          ],
          project_material_cost: "0.00",
          project_labor_cost: "0.00",
          project_subcontract_cost: "0.00",
          project_actual_cost: "0.00",
          allocated_cost: "0.00",
          unallocated_cost: "0.00",
          source_changed_labor_cost: "0.00",
          source_changed_labor_count: 0,
        }),
      ),
    );
    render(<ProjectCostLedgerPanel projectId="p1" />);
    await screen.findByText("暂无符合条件的成本记录");
  });

  it("来源不可用时展示不可用来源与原因且核对不成立", async () => {
    mockedGetLedger.mockImplementation(() =>
      resolve(
        ledger({
          categories: [
            summary("material", {
              available: false,
              reason: "材料费台账不可用：RuntimeError",
              conserved: false,
            }),
            summary("labor"),
            summary("subcontract"),
          ],
          reconciled: false,
          reconcile_message: "来源不可用或金额核对不成立，请查看分类原因",
        }),
      ),
    );
    render(<ProjectCostLedgerPanel projectId="p1" />);
    await screen.findByText("实际成本综合明细台账");
    expect(screen.getByText("核对不成立或不可核对")).toBeInTheDocument();
    expect(screen.getByText(/材料费来源不可用：材料费台账不可用：RuntimeError/)).toBeInTheDocument();
  });

  it.each([
    ["valid", "有效"],
    ["source_changed", "来源已变更"],
    ["reversed", "已冲正"],
    ["corrected", "已更正"],
  ] as const)("有效状态筛选 %s 传递对应参数", async (status, label) => {
    mockedGetLedger.mockImplementation(() => resolve(ledger()));
    render(<ProjectCostLedgerPanel projectId="p1" />);
    await screen.findByText("实际成本综合明细台账");

    const select = screen.getByLabelText("按有效状态筛选");
    expect(select).toHaveTextContent(label);
    fireEvent.change(select, { target: { value: status } });

    await waitFor(() => {
      expect(mockedGetLedger.mock.calls.at(-1)?.[1]).toMatchObject({
        valid_status: status,
      });
    });
  });

  it("已更正专业分包费可被独立筛出", async () => {
    const correctedLine = line("subcontract", {
      valid_status: "corrected",
      valid_status_label: "支出已更正，按更正后金额",
      subcontract_expense_code: "SUB-CO",
      subcontract_expense_name: "已更正分包",
      amount: "600.00",
      source_record_id: "sub-exp-co",
      source_code: "SUB-CO",
      source_name: "已更正分包",
    });
    mockedGetLedger.mockImplementation((_id: string, query: api.ProjectCostLedgerQuery) =>
      resolve(
        ledger({
          lines: query.valid_status === "corrected" ? [correctedLine] : ledger().lines,
        }),
      ),
    );
    render(<ProjectCostLedgerPanel projectId="p1" />);
    await screen.findByText("实际成本综合明细台账");

    fireEvent.change(screen.getByLabelText("按有效状态筛选"), {
      target: { value: "corrected" },
    });

    await waitFor(() => {
      expect(mockedGetLedger.mock.calls.at(-1)?.[1]).toMatchObject({
        valid_status: "corrected",
      });
    });
    expect(screen.getByText("已更正分包")).toBeInTheDocument();
    expect(screen.getByText("支出已更正，按更正后金额")).toBeInTheDocument();

    fireEvent.click(screen.getByLabelText("清空筛选条件"));
    await waitFor(() => {
      expect(mockedGetLedger.mock.calls.at(-1)?.[1]).toEqual({ page: 1, page_size: 20 });
    });
    expect(screen.queryByText("已更正分包")).not.toBeInTheDocument();
  });

  // ==================== P1-INTEGRATION-049：服务端分页 ====================

  it("首次加载传入 page=1、page_size=20", async () => {
    mockedGetLedger.mockImplementation(() => resolve(pagedLedger(45, 1, 20)));
    render(<ProjectCostLedgerPanel projectId="p1" />);
    await screen.findByText("实际成本综合明细台账");

    const firstCall = mockedGetLedger.mock.calls[0];
    expect(firstCall?.[1]).toMatchObject({ page: 1, page_size: 20 });
    expect(screen.getByText("第 1 / 3 页")).toBeInTheDocument();
    expect(screen.getByText("共 45 条")).toBeInTheDocument();
  });

  it("上一页、下一页请求参数正确", async () => {
    mockedGetLedger.mockImplementation((_id: string, query: api.ProjectCostLedgerQuery) =>
      resolve(pagedLedger(45, query.page ?? 1, query.page_size ?? 20)),
    );
    render(<ProjectCostLedgerPanel projectId="p1" />);
    await screen.findByText("第 1 / 3 页");

    fireEvent.click(screen.getByLabelText("下一页"));
    await waitFor(() => {
      expect(mockedGetLedger.mock.calls.at(-1)?.[1]).toMatchObject({ page: 2, page_size: 20 });
    });
    await screen.findByText("第 2 / 3 页");

    fireEvent.click(screen.getByLabelText("上一页"));
    await waitFor(() => {
      expect(mockedGetLedger.mock.calls.at(-1)?.[1]).toMatchObject({ page: 1, page_size: 20 });
    });
    await screen.findByText("第 1 / 3 页");
  });

  it("切换每页条数回到第一页", async () => {
    mockedGetLedger.mockImplementation((_id: string, query: api.ProjectCostLedgerQuery) =>
      resolve(pagedLedger(45, query.page ?? 1, query.page_size ?? 20)),
    );
    render(<ProjectCostLedgerPanel projectId="p1" />);
    await screen.findByText("第 1 / 3 页");

    fireEvent.click(screen.getByLabelText("下一页"));
    await screen.findByText("第 2 / 3 页");

    fireEvent.change(screen.getByLabelText("每页条数"), { target: { value: "50" } });
    await waitFor(() => {
      expect(mockedGetLedger.mock.calls.at(-1)?.[1]).toMatchObject({ page: 1, page_size: 50 });
    });
    await screen.findByText("第 1 / 1 页");
  });

  it("修改成本类别、日期、WBS、分配状态、有效状态和关键字后回到第一页", async () => {
    mockedGetLedger.mockImplementation((_id: string, query: api.ProjectCostLedgerQuery) =>
      resolve(
        pagedLedger(45, query.page ?? 1, query.page_size ?? 20, 3, {
          wbs_task_id: "t1",
          wbs_task_code: "1",
          wbs_task_name: "主体结构",
          allocation_status: "allocated",
          allocation_status_label: "已分配",
        }),
      ),
    );
    render(<ProjectCostLedgerPanel projectId="p1" />);
    await screen.findByText("第 1 / 3 页");

    fireEvent.click(screen.getByLabelText("下一页"));
    await screen.findByText("第 2 / 3 页");

    fireEvent.change(screen.getByLabelText("按成本类别筛选"), { target: { value: "material" } });
    await waitFor(() => {
      expect(mockedGetLedger.mock.calls.at(-1)?.[1]).toMatchObject({
        category: "material",
        page: 1,
        page_size: 20,
      });
    });

    fireEvent.change(screen.getByLabelText("业务日期起"), { target: { value: "2026-02-01" } });
    await waitFor(() => {
      expect(mockedGetLedger.mock.calls.at(-1)?.[1]).toMatchObject({ date_from: "2026-02-01", page: 1 });
    });

    fireEvent.change(screen.getByLabelText("按 WBS 任务筛选"), { target: { value: "t1" } });
    await waitFor(() => {
      expect(mockedGetLedger.mock.calls.at(-1)?.[1]).toMatchObject({ wbs_task_id: "t1", page: 1 });
    });

    fireEvent.change(screen.getByLabelText("按分配状态筛选"), { target: { value: "allocated" } });
    await waitFor(() => {
      expect(mockedGetLedger.mock.calls.at(-1)?.[1]).toMatchObject({ allocation_status: "allocated", page: 1 });
    });

    fireEvent.change(screen.getByLabelText("按有效状态筛选"), { target: { value: "reversed" } });
    await waitFor(() => {
      expect(mockedGetLedger.mock.calls.at(-1)?.[1]).toMatchObject({ valid_status: "reversed", page: 1 });
    });

    fireEvent.change(screen.getByLabelText("按关键字筛选"), { target: { value: "LOG-001" } });
    await waitFor(() => {
      expect(mockedGetLedger.mock.calls.at(-1)?.[1]).toMatchObject({ keyword: "LOG-001", page: 1 });
    });
  });

  it("清空筛选后恢复第一页完整查询", async () => {
    mockedGetLedger.mockImplementation((_id: string, query: api.ProjectCostLedgerQuery) =>
      resolve(pagedLedger(45, query.page ?? 1, query.page_size ?? 20)),
    );
    render(<ProjectCostLedgerPanel projectId="p1" />);
    await screen.findByText("第 1 / 3 页");

    fireEvent.change(screen.getByLabelText("按成本类别筛选"), { target: { value: "material" } });
    await waitFor(() => {
      expect(mockedGetLedger.mock.calls.at(-1)?.[1]).toMatchObject({ category: "material" });
    });

    fireEvent.click(screen.getByLabelText("清空筛选条件"));
    await waitFor(() => {
      expect(mockedGetLedger.mock.calls.at(-1)?.[1]).toEqual({ page: 1, page_size: 20 });
    });
  });

  it("最后一页禁用下一页", async () => {
    mockedGetLedger.mockImplementation((_id: string, query: api.ProjectCostLedgerQuery) =>
      resolve(pagedLedger(45, query.page ?? 1, query.page_size ?? 20)),
    );
    render(<ProjectCostLedgerPanel projectId="p1" />);
    await screen.findByText("第 1 / 3 页");

    fireEvent.click(screen.getByLabelText("下一页"));
    await screen.findByText("第 2 / 3 页");
    fireEvent.click(screen.getByLabelText("下一页"));
    await screen.findByText("第 3 / 3 页");

    expect(screen.getByLabelText("下一页")).toBeDisabled();
    expect(screen.getByLabelText("上一页")).toBeEnabled();
  });

  it("第一页禁用上一页", async () => {
    mockedGetLedger.mockImplementation(() => resolve(pagedLedger(45, 1, 20)));
    render(<ProjectCostLedgerPanel projectId="p1" />);
    await screen.findByText("第 1 / 3 页");

    expect(screen.getByLabelText("上一页")).toBeDisabled();
    expect(screen.getByLabelText("下一页")).toBeEnabled();
  });

  it("空数据正确展示且分页显示第 1 / 1 页", async () => {
    mockedGetLedger.mockImplementation(() => resolve(pagedLedger(0, 1, 20, 0)));
    render(<ProjectCostLedgerPanel projectId="p1" />);
    await screen.findByText("暂无符合条件的成本记录");
    expect(screen.getByText("第 1 / 1 页")).toBeInTheDocument();
    expect(screen.getByText("共 0 条")).toBeInTheDocument();
    expect(screen.getByLabelText("上一页")).toBeDisabled();
    expect(screen.getByLabelText("下一页")).toBeDisabled();
  });

  it("连续快速翻页时迟到响应不能覆盖最新页面", async () => {
    const page2 = deferred<{ data: api.ProjectCostLedger }>();
    const page3 = deferred<{ data: api.ProjectCostLedger }>();
    mockedGetLedger.mockImplementationOnce(() => resolve(pagedLedger(45, 1, 20)));
    mockedGetLedger.mockImplementationOnce(() => page2.promise);
    mockedGetLedger.mockImplementationOnce(() => page3.promise);

    render(<ProjectCostLedgerPanel projectId="p1" />);
    await screen.findByText("第 1 / 3 页");

    fireEvent.click(screen.getByLabelText("下一页"));
    fireEvent.click(screen.getByLabelText("下一页"));

    // 第 3 页先返回
    await act(async () => {
      page3.resolve({ data: pagedLedger(45, 3, 20) });
      await Promise.resolve();
    });
    await screen.findByText("第 3 / 3 页");

    // 第 2 页迟到，不应覆盖第 3 页
    await act(async () => {
      page2.resolve({ data: pagedLedger(45, 2, 20) });
      await Promise.resolve();
    });
    expect(screen.getByText("第 3 / 3 页")).toBeInTheDocument();
    expect(screen.queryByText("第 2 / 3 页")).not.toBeInTheDocument();
  });

  it("分页切换时项目汇总金额和守恒状态保持后端返回值", async () => {
    mockedGetLedger.mockImplementation((_id: string, query: api.ProjectCostLedgerQuery) =>
      resolve(pagedLedger(45, query.page ?? 1, query.page_size ?? 20)),
    );
    render(<ProjectCostLedgerPanel projectId="p1" />);
    await screen.findByText("第 1 / 3 页");
    expect(screen.getByText("3,100.00")).toBeInTheDocument();
    expect(screen.getAllByText("核对一致").length).toBeGreaterThan(0);

    fireEvent.click(screen.getByLabelText("下一页"));
    await screen.findByText("第 2 / 3 页");
    expect(screen.getByText("3,100.00")).toBeInTheDocument();
    expect(screen.getAllByText("核对一致").length).toBeGreaterThan(0);
  });

  it("项目切换后页码和旧数据清空", async () => {
    mockedGetLedger.mockImplementation((_id: string, query: api.ProjectCostLedgerQuery) =>
      resolve(pagedLedger(45, query.page ?? 1, query.page_size ?? 20)),
    );
    const { rerender } = render(<ProjectCostLedgerPanel projectId="p1" />);
    await screen.findByText("第 1 / 3 页");

    fireEvent.click(screen.getByLabelText("下一页"));
    await screen.findByText("第 2 / 3 页");

    rerender(<ProjectCostLedgerPanel projectId="p2" />);
    await waitFor(() => {
      expect(mockedGetLedger.mock.calls.at(-1)?.[1]).toMatchObject({ page: 1, page_size: 20 });
    });
    await screen.findByText("第 1 / 3 页");
  });

  it("请求失败后重试能正确恢复", async () => {
    mockedGetLedger.mockImplementationOnce(() => Promise.reject(new Error("boom")));
    render(<ProjectCostLedgerPanel projectId="p1" />);
    await screen.findByText(/实际成本综合明细台账加载失败/);

    mockedGetLedger.mockImplementationOnce(() => resolve(pagedLedger(45, 1, 20)));
    fireEvent.click(screen.getByLabelText("重试"));
    await screen.findByText("第 1 / 3 页");
    expect(screen.getByText("共 45 条")).toBeInTheDocument();
  });
});

// 分页测试辅助：避免与既有 ledger 默认 total_lines 冲突
function pagedLedger(
  total: number,
  currentPage: number,
  currentPageSize: number,
  lineCount = currentPageSize,
  overrides: Partial<api.ProjectCostLedgerLine> = {},
): api.ProjectCostLedger {
  const lines = Array.from({ length: lineCount }, (_, index) =>
    line("material", {
      amount: "10.00",
      source_code: `PG-${currentPage}-${index}`,
      source_name: `第${currentPage}页记录${index}`,
      source_record_id: `pg-${currentPage}-${index}`,
      ...overrides,
    }),
  );
  return ledger({
    lines,
    total_lines: total,
    page: currentPage,
    page_size: currentPageSize,
    project_actual_cost: "3100.00",
    allocated_cost: "1700.00",
    unallocated_cost: "1400.00",
    reconciled: true,
  });
}
