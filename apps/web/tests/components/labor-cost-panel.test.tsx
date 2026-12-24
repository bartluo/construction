import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { LaborCostPanel } from "@/app/(app)/cost/labor-cost-panel";
import * as api from "@/lib/api-client";

vi.mock("@/lib/api-client", async (importOriginal) => {
  const original = await importOriginal<typeof import("@/lib/api-client")>();
  return {
    ...original,
    getLaborCostPreview: vi.fn(),
    createLaborCostConversion: vi.fn(),
    listLaborTeams: vi.fn(),
  };
});

function row(overrides: Partial<api.LaborCostPreviewRow> = {}): api.LaborCostPreviewRow {
  return {
    wage_id: "w1",
    wage_code: "WAG-0001",
    person_id: "p-1",
    person_code: "PRS-0001",
    person_name: "张三",
    company_id: "c1",
    company_name: "华建劳务公司",
    team_id: "t1",
    team_name: "钢筋班组",
    wage_month: "2026-02",
    wage_status: "confirmed",
    wage_status_label: "已确认",
    gross_amount: "8800.00",
    net_amount: "7600.00",
    deduction: "1200.00",
    status: "convertible",
    status_label: "可转换",
    convertible: true,
    converted: false,
    source_changed: false,
    reason: "",
    expected_expense_amount: "8800.00",
    conversion_id: null,
    expense_id: null,
    expense_code: null,
    expense_status: null,
    subject_id: "s1",
    subject_code: "01",
    subject_name: "人工费",
    spent_on: "2026-02-28",
    converted_at: null,
    ...overrides,
  };
}

function summary(
  overrides: Partial<api.LaborCostConversionSummary> = {},
): api.LaborCostConversionSummary {
  return {
    rows: [row()],
    convertible_count: 1,
    converted_count: 0,
    source_changed_count: 0,
    not_convertible_count: 0,
    convertible_amount: "8800.00",
    labor_subject_id: "s1",
    labor_subject_code: "01",
    labor_subject_name: "人工费",
    labor_subject_missing_reason: "",
    amount_rule: "人工费成本金额 = 工资应发金额 gross_amount，不使用实发金额 net_amount",
    date_rule: "成本归属日期 spent_on = 工资月份最后一个自然日",
    boundary: "转换只生成成本支出草稿（draft）",
    ...overrides,
  };
}

function result(overrides: Partial<api.LaborCostConversionRecord> = {}): api.LaborCostConversionResult {
  return {
    record: {
      id: "conv-1",
      project_id: "p1",
      request_id: "req-1",
      wage_id: "w1",
      wage_code: "WAG-0001",
      wage_month: "2026-02",
      wage_status: "confirmed",
      person_id: "p-1",
      person_code: "PRS-0001",
      person_name: "张三",
      company_id: "c1",
      company_name: "华建劳务公司",
      team_id: "t1",
      team_name: "钢筋班组",
      gross_amount: "8800.00",
      net_amount_snapshot: "7600.00",
      deduction_snapshot: "1200.00",
      spent_on: "2026-02-28",
      expense_id: "e1",
      expense_code: "EXP-20260228-001",
      expense_status: "draft",
      subject_id: "s1",
      subject_code: "01",
      subject_name: "人工费",
      source_fingerprint: "f".repeat(64),
      source_changed: false,
      note: "",
      created_at: "2026-02-28T00:00:00Z",
      ...overrides,
    },
    idempotent_replay: false,
  };
}

describe("LaborCostPanel", () => {
  beforeEach(() => {
    vi.mocked(api.createLaborCostConversion).mockReset();
    vi.mocked(api.getLaborCostPreview).mockReset();
    vi.mocked(api.listLaborTeams).mockReset();
    vi.mocked(api.listLaborTeams).mockResolvedValue({
      data: [
        {
          id: "t1",
          project_id: "p1",
          code: "TEA-0001",
          name: "钢筋班组",
          company_id: "c1",
          company_name: "华建劳务公司",
          leader: "",
          trade: "钢筋工",
          work_area: "",
          planned_count: 0,
          current_count: 0,
          status: "active",
          note: "",
          status_events: [],
          site_log_usages: [],
          idempotency_key: null,
          created_at: "2026-02-01T00:00:00Z",
          updated_at: "2026-02-01T00:00:00Z",
        },
      ],
    });
    vi.mocked(api.getLaborCostPreview).mockResolvedValue({ data: summary() });
    vi.mocked(api.createLaborCostConversion).mockResolvedValue({ data: result() });
  });

  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
  });

  it("展示待转换工资列表、应发金额、归属日期与人工费科目", async () => {
    render(<LaborCostPanel projectId="p1" />);
    expect(await screen.findByText("WAG-0001")).toBeInTheDocument();
    expect(api.getLaborCostPreview).toHaveBeenCalledWith("p1", {
      month: "",
      team_id: "",
      wage_status: "",
    });
    expect(screen.getByText("华建劳务公司 / 钢筋班组")).toBeInTheDocument();
    expect(screen.getAllByText("8,800.00", { selector: "td" })).toHaveLength(2);
    expect(screen.getByText("2026-02-28")).toBeInTheDocument();
    expect(screen.getByText("人工费")).toBeInTheDocument();
    expect(screen.queryByText("7600.00")).not.toBeInTheDocument();
  });

  it("按月份、班组、工资状态筛选后重新查询", async () => {
    render(<LaborCostPanel projectId="p1" />);
    await screen.findByText("WAG-0001");
    fireEvent.change(screen.getByLabelText("工资月份筛选"), { target: { value: "2026-02" } });
    await waitFor(() =>
      expect(api.getLaborCostPreview).toHaveBeenLastCalledWith("p1", {
        month: "2026-02",
        team_id: "",
        wage_status: "",
      }),
    );
    fireEvent.change(screen.getByLabelText("班组筛选"), { target: { value: "t1" } });
    fireEvent.change(screen.getByLabelText("工资状态筛选"), { target: { value: "paid" } });
    await waitFor(() =>
      expect(api.getLaborCostPreview).toHaveBeenLastCalledWith("p1", {
        month: "2026-02",
        team_id: "t1",
        wage_status: "paid",
      }),
    );
  });

  it("转换前二次确认，明确生成的是成本草稿不代表付款", async () => {
    render(<LaborCostPanel projectId="p1" />);
    fireEvent.click(await screen.findByRole("button", { name: "转换预览：工资 WAG-0001" }));
    const dialog = screen.getByTestId("confirm-dialog");
    expect(within(dialog).getByText(/生成的是草稿，不代表付款/)).toBeInTheDocument();
    expect(api.createLaborCostConversion).not.toHaveBeenCalled();
  });

  it("转换成功提示成本支出编号并刷新列表与发出刷新事件", async () => {
    const listener = vi.fn();
    window.addEventListener("labor-cost-conversions-updated", listener);
    render(<LaborCostPanel projectId="p1" />);
    fireEvent.click(await screen.findByRole("button", { name: "转换预览：工资 WAG-0001" }));
    fireEvent.click(within(screen.getByTestId("confirm-dialog")).getByRole("button", { name: "生成成本草稿" }));
    await waitFor(() =>
      expect(api.createLaborCostConversion).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({ wage_id: "w1", request_id: expect.any(String) }),
      ),
    );
    expect(await screen.findByText(/EXP-20260228-001/)).toBeInTheDocument();
    expect(screen.getByText(/草稿不代表付款/)).toBeInTheDocument();
    await waitFor(() => expect(api.getLaborCostPreview).toHaveBeenCalledTimes(2));
    expect(listener).toHaveBeenCalled();
    window.removeEventListener("labor-cost-conversions-updated", listener);
  });

  it("失败后使用原 request_id 重试", async () => {
    vi.mocked(api.createLaborCostConversion).mockRejectedValueOnce(new Error("网络超时"));
    render(<LaborCostPanel projectId="p1" />);
    fireEvent.click(await screen.findByRole("button", { name: "转换预览：工资 WAG-0001" }));
    fireEvent.click(within(screen.getByTestId("confirm-dialog")).getByRole("button", { name: "生成成本草稿" }));
    expect(await screen.findByText(/转换失败/)).toBeInTheDocument();
    fireEvent.click(within(screen.getByTestId("confirm-dialog")).getByRole("button", { name: "生成成本草稿" }));
    await waitFor(() => expect(api.createLaborCostConversion).toHaveBeenCalledTimes(2));
    const first = vi.mocked(api.createLaborCostConversion).mock.calls[0][1].request_id;
    const second = vi.mocked(api.createLaborCostConversion).mock.calls[1][1].request_id;
    expect(second).toBe(first);
  });

  it("转换期间禁用重复提交", async () => {
    const deferred: { resolve?: (value: { data: api.LaborCostConversionResult }) => void } = {};
    vi.mocked(api.createLaborCostConversion).mockImplementation(
      () =>
        new Promise((resolve) => {
          deferred.resolve = resolve;
        }),
    );
    render(<LaborCostPanel projectId="p1" />);
    fireEvent.click(await screen.findByRole("button", { name: "转换预览：工资 WAG-0001" }));
    fireEvent.click(within(screen.getByTestId("confirm-dialog")).getByRole("button", { name: "生成成本草稿" }));
    await waitFor(() =>
      expect(within(screen.getByTestId("confirm-dialog")).getByRole("button", { name: "处理中…" })).toBeDisabled(),
    );
    expect(screen.getByRole("button", { name: "转换预览：工资 WAG-0001" })).toBeDisabled();
    deferred.resolve?.({ data: result() });
    await waitFor(() => expect(screen.queryByTestId("confirm-dialog")).not.toBeInTheDocument());
    expect(api.createLaborCostConversion).toHaveBeenCalledTimes(1);
  });

  it("项目切换清空筛选、选择、预览与错误状态", async () => {
    const { rerender } = render(<LaborCostPanel projectId="p1" />);
    // 1. P1 加载出工资记录（定位到表格行内的工资编号单元格）
    const p1Cell = await screen.findByText("WAG-0001", { selector: "td" });
    expect(p1Cell.closest("tr")).not.toBeNull();
    expect(api.getLaborCostPreview).toHaveBeenLastCalledWith("p1", {
      month: "",
      team_id: "",
      wage_status: "",
    });

    // 2. 打开转换预览并触发一次失败，制造“选中记录 + 错误状态”
    fireEvent.change(screen.getByLabelText("工资月份筛选"), { target: { value: "2026-02" } });
    await waitFor(() =>
      expect(api.getLaborCostPreview).toHaveBeenLastCalledWith("p1", {
        month: "2026-02",
        team_id: "",
        wage_status: "",
      }),
    );
    const openButton = await screen.findByRole("button", { name: "转换预览：工资 WAG-0001" });
    vi.mocked(api.createLaborCostConversion).mockRejectedValueOnce(new Error("网络超时"));
    fireEvent.click(openButton);
    const dialog = screen.getByTestId("confirm-dialog");
    expect(within(dialog).getByText(/WAG-0001/)).toBeInTheDocument();
    fireEvent.click(within(dialog).getByRole("button", { name: "生成成本草稿" }));
    await waitFor(() => expect(api.createLaborCostConversion).toHaveBeenCalledTimes(1));
    expect(await screen.findByRole("alert")).toHaveTextContent(/转换失败/);

    // 3. 切换到 P2：只返回 P2 自己的工资记录
    vi.mocked(api.getLaborCostPreview).mockResolvedValue({
      data: summary({
        rows: [row({ wage_id: "w9", wage_code: "WAG-9009", person_name: "王五" })],
      }),
    });
    rerender(<LaborCostPanel projectId="p2" />);

    // 4. P1 的预览、选中记录与错误状态全部清空
    expect(screen.queryByTestId("confirm-dialog")).not.toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect((screen.getByLabelText("工资月份筛选") as HTMLInputElement).value).toBe("");
    expect((screen.getByLabelText("班组筛选") as HTMLSelectElement).value).toBe("");
    expect((screen.getByLabelText("工资状态筛选") as HTMLSelectElement).value).toBe("");
    expect(screen.queryByText("WAG-0001", { selector: "td" })).not.toBeInTheDocument();

    // 5. P2 只展示自己的记录，且使用清空后的筛选条件查询
    const p2Cell = await screen.findByText("WAG-9009", { selector: "td" });
    expect(p2Cell.closest("tr")).not.toBeNull();
    expect(screen.getByText("王五")).toBeInTheDocument();
    await waitFor(() =>
      expect(api.getLaborCostPreview).toHaveBeenLastCalledWith("p2", {
        month: "",
        team_id: "",
        wage_status: "",
      }),
    );
    expect(screen.getByRole("button", { name: "转换预览：工资 WAG-9009" })).toBeEnabled();
  });

  it("展示来源已变更、不可转换与已转换状态并禁用入口", async () => {
    vi.mocked(api.getLaborCostPreview).mockResolvedValue({
      data: summary({
        rows: [
          row({
            wage_id: "w2",
            wage_code: "WAG-0002",
            status: "source_changed",
            status_label: "来源已变更",
            converted: true,
            source_changed: true,
            convertible: false,
            reason: "工资记录在转换后已被修正",
            expense_code: "EXP-20260228-002",
          }),
          row({
            wage_id: "w3",
            wage_code: "WAG-0003",
            status: "already_converted",
            status_label: "已转换",
            converted: true,
            convertible: false,
            reason: "该工资记录已转换为人工费成本支出",
            expense_code: "EXP-20260228-003",
          }),
          row({
            wage_id: "w4",
            wage_code: "WAG-0004",
            status: "not_convertible",
            status_label: "不可转换",
            convertible: false,
            wage_status: "draft",
            wage_status_label: "草稿",
            reason: "工资状态为草稿，只有已确认、待支付或已支付的工资可以转换人工费成本",
          }),
        ],
        convertible_count: 0,
        converted_count: 2,
        source_changed_count: 1,
        not_convertible_count: 1,
      }),
    });
    render(<LaborCostPanel projectId="p1" />);
    await screen.findByText("WAG-0002");
    expect(screen.getByText("来源已变更", { selector: "span" })).toBeInTheDocument();
    expect(screen.getByText("已转换", { selector: "span" })).toBeInTheDocument();
    expect(screen.getByText("不可转换", { selector: "span" })).toBeInTheDocument();
    expect(screen.getByText("EXP-20260228-002")).toBeInTheDocument();
    for (const code of ["WAG-0002", "WAG-0003", "WAG-0004"]) {
      expect(screen.getByRole("button", { name: `转换预览：工资 ${code}` })).toBeDisabled();
    }
  });

  it("缺少人工费科目时提示且不显示可转换入口", async () => {
    vi.mocked(api.getLaborCostPreview).mockResolvedValue({
      data: summary({
        rows: [
          row({
            status: "not_convertible",
            status_label: "不可转换",
            convertible: false,
            subject_id: null,
            subject_code: null,
            subject_name: null,
            reason: "项目不存在启用的劳务人工费科目",
          }),
        ],
        convertible_count: 0,
        convertible_amount: "0.00",
        labor_subject_id: null,
        labor_subject_code: null,
        labor_subject_name: null,
        labor_subject_missing_reason: "项目不存在启用的劳务人工费科目（subject_type=labor），无法转换",
      }),
    });
    render(<LaborCostPanel projectId="p1" />);
    expect(await screen.findByRole("alert")).toHaveTextContent("人工费科目");
    expect(screen.getByText("未配置")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "转换预览：工资 WAG-0001" })).toBeDisabled();
  });
});
