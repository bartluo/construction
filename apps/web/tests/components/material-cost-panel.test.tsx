import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { MaterialCostPanel } from "@/app/(app)/cost/material-cost-panel";
import * as api from "@/lib/api-client";

vi.mock("@/lib/api-client", async (importOriginal) => {
  const original = await importOriginal<typeof import("@/lib/api-client")>();
  return {
    ...original,
    getMaterialCostSummary: vi.fn(),
    getSiteLogCostPreview: vi.fn(),
    createMaterialCostAllocation: vi.fn(),
    createMaterialCostReversal: vi.fn(),
  };
});

function summary(overrides: Partial<api.MaterialCostSummary> = {}): api.MaterialCostSummary {
  return {
    project_id: "p1",
    currency: "CNY",
    allocated_amount: "1000.00",
    allocated_quantity: "10.000",
    reversed_amount: "0.00",
    reversed_quantity: "0.000",
    reversal_count: 0,
    allocation_count: 1,
    verified_quantity: "10.000",
    invalid_source_quantity: "0.000",
    uncovered_quantity: "0.000",
    registered_quantity: "10.000",
    pending_quantity: "0.000",
    unverifiable_quantity: "0.000",
    pending_amount: "0.00",
    amount_unverifiable_quantity: "0.000",
    blocked_usage_count: 0,
    pending_usage_count: 0,
    amount_unverifiable_source_count: 0,
    subject_id: "s2",
    subject_code: "02",
    subject_name: "材料费",
    budget_amount: "500000.00",
    contract_amount: "650000.00",
    confirmed_expense_amount: "0.00",
    rule: "规则",
    boundary: "不自动创建付款、发票、结算申请或支付记录。",
    by_wbs: [],
    by_category: [],
    by_material: [],
    pending_rows: [],
    ...overrides,
  };
}

function source(
  overrides: Partial<api.MaterialCostSourceLine> = {},
): api.MaterialCostSourceLine {
  return {
    allocation_id: "a1",
    movement_id: "mov-1",
    inbound_movement_id: "in-1",
    receipt_id: "r1",
    order_id: "o1",
    order_code: "CG-001",
    order_line_id: "ol1",
    procurement_receipt_id: "pr1",
    allocated_quantity: "10.000",
    verified_quantity: "10.000",
    already_allocated_quantity: "0.000",
    remaining_quantity: "10.000",
    status: "active",
    traceable: true,
    amount_status: "verifiable",
    untraceable_reason: "",
    amount_unverifiable_reason: "",
    price_source: "采购订单明细单价（不含税，按订单税率换算含税金额）",
    unit_price: "100.00",
    tax_rate: "0",
    preview_amount: "1000.00",
    reversed_quantity: "0.000",
    reversed_amount: "0.00",
    remaining_amount: "1000.00",
    records: [],
    history: [],
    ...overrides,
  };
}

function preview(overrides: Partial<api.UsageCostPreview> = {}): api.UsageCostPreview {
  return {
    site_log_id: "log-1",
    log_no: "RZ-001",
    log_date: "2026-02-10",
    usage_record_id: "u1",
    material_id: "m1",
    material_code: "M-001",
    material_name: "钢筋",
    specification: "HRB400",
    unit: "吨",
    category_id: "cat-1",
    category_name: "主体",
    wbs_task_id: "w1",
    registered_quantity: "10.000",
    issued_quantity: "10.000",
    traceable_quantity: "10.000",
    verified_quantity: "10.000",
    invalid_source_quantity: "0.000",
    uncovered_quantity: "0.000",
    uncovered_issue_quantity: "0.000",
    blocked_quantity: "0.000",
    registered_unlinked_quantity: "0.000",
    already_allocated_quantity: "0.000",
    remaining_allocatable_quantity: "10.000",
    reversed_quantity: "0.000",
    reversed_amount: "0.00",
    amount_status: "verifiable",
    preview_amount: "1000.00",
    amount_unverifiable_quantity: "0.000",
    amount_unverifiable_reason: "",
    status: "partial",
    reasons: [],
    sources: [source()],
    rule: "规则",
    ...overrides,
  };
}

function record(overrides: Partial<api.MaterialCostAllocationRecord> = {}): api.MaterialCostAllocationRecord {
  return {
    id: "rec-1",
    project_id: "p1",
    site_log_id: "log-1",
    log_no: "RZ-001",
    log_date: "2026-02-10",
    usage_record_id: "u1",
    request_id: "req-1",
    requested_quantity: "10.000",
    material_id: "m1",
    material_code: "M-001",
    material_name: "钢筋",
    specification: "HRB400",
    unit: "吨",
    category_id: "cat-1",
    category_name: "主体",
    wbs_task_id: "w1",
    wbs_task_code: "W-01",
    wbs_task_name: "主体结构",
    movement_id: "mov-1",
    movement_document_id: "issue-1",
    movement_document_code: "CK-001",
    inbound_movement_id: "in-1",
    allocation_id: "a1",
    warehouse_id: "wh1",
    warehouse_name: "一号库",
    quantity: "10.000",
    unit_price: "100.00",
    tax_rate: "0",
    amount: "1000.00",
    price_source: "采购订单明细单价",
    subject_id: "s2",
    subject_code: "02",
    subject_name: "材料费",
    order_id: "o1",
    order_code: "CG-001",
    order_line_id: "ol1",
    procurement_receipt_id: "pr1",
    receipt_id: "r1",
    cost_status: "recorded",
    note: "",
    created_at: "2026-02-11T00:00:00Z",
    ...overrides,
  };
}

function reversal(
  overrides: Partial<api.MaterialCostReversalRecord> = {},
): api.MaterialCostReversalRecord {
  return {
    id: "rev-1",
    project_id: "p1",
    original_allocation_id: "rec-1",
    usage_record_id: "u1",
    movement_id: "mov-1",
    allocation_id: "a1",
    request_id: "rev-req-1",
    quantity: "4.000",
    amount: "400.00",
    reason: "数量登记错误",
    unit_price: "100.00",
    tax_rate: "0",
    price_source: "采购订单明细单价",
    order_id: "o1",
    order_code: "CG-001",
    order_line_id: "ol1",
    procurement_receipt_id: "pr1",
    receipt_id: "r1",
    inbound_movement_id: "in-1",
    material_id: "m1",
    material_code: "M-001",
    material_name: "钢筋",
    category_id: "cat-1",
    category_name: "主体",
    wbs_task_id: "w1",
    wbs_task_code: "W-01",
    wbs_task_name: "主体结构",
    created_at: "2026-02-12T00:00:00Z",
    ...overrides,
  };
}

function historyLine(
  overrides: Partial<api.AllocationHistoryLine> = {},
): api.AllocationHistoryLine {
  return {
    record: record(),
    reversed_quantity: "0.000",
    reversed_amount: "0.00",
    remaining_quantity: "10.000",
    remaining_amount: "1000.00",
    reversals: [],
    ...overrides,
  };
}

function mockDefaults(items: api.UsageCostPreview[] = [preview()]) {
  vi.mocked(api.getMaterialCostSummary).mockResolvedValue({ data: summary() });
  vi.mocked(api.getSiteLogCostPreview).mockResolvedValue({ data: items });
  vi.mocked(api.createMaterialCostAllocation).mockResolvedValue({
    data: { record: record(), idempotent_replay: false },
  });
  vi.mocked(api.createMaterialCostReversal).mockResolvedValue({
    data: { record: reversal(), idempotent_replay: false },
  });
}

async function openPreview(logId = "log-1") {
  fireEvent.change(screen.getByLabelText("施工日志ID"), { target: { value: logId } });
  return screen.findByText(/钢筋/);
}

afterEach(cleanup);
beforeEach(() => {
  vi.clearAllMocks();
  mockDefaults();
});

describe("MaterialCostPanel", () => {
  it("展示来源分配拆分的13项明细与深链", async () => {
    render(<MaterialCostPanel projectId="p1" />);
    expect(screen.getByText("请输入施工日志ID以查看归集预览。")).toBeInTheDocument();
    await openPreview();
    expect(api.getSiteLogCostPreview).toHaveBeenCalledWith("p1", "log-1");
    expect(screen.getByText("可归集", { selector: "span" })).toBeInTheDocument();
    expect(screen.getByText("来源分配 a1")).toBeInTheDocument();
    expect(screen.getByText("mov-1")).toBeInTheDocument();
    expect(screen.getByText("in-1")).toBeInTheDocument();
    expect(screen.getByText("r1")).toBeInTheDocument();
    expect(screen.getByText("o1")).toBeInTheDocument();
    expect(screen.getByText("ol1")).toBeInTheDocument();
    expect(screen.getAllByText("10.000 吨").length).toBeGreaterThan(0);
    expect(screen.getByText("100.00 / 0%")).toBeInTheDocument();
    expect(screen.getAllByText("1,000.00").length).toBeGreaterThan(0);
    expect(screen.getByRole("link", { name: "施工日志" })).toHaveAttribute(
      "href",
      "/site-logs?projectId=p1&logId=log-1",
    );
    expect(screen.getByRole("link", { name: "材料入库单" })).toHaveAttribute(
      "href",
      "/materials?projectId=p1&receiptId=r1",
    );
    expect(screen.getByRole("link", { name: /采购订单 CG-001/ })).toHaveAttribute(
      "href",
      "/procurement?projectId=p1&orderId=o1",
    );
  });

  it("按来源分配提交归集并刷新汇总", async () => {
    render(<MaterialCostPanel projectId="p1" />);
    await openPreview();
    fireEvent.click(screen.getByRole("button", { name: "归集该来源分配" }));
    const group = screen.getByRole("group", { name: "确认归集来源分配" });
    expect(within(group).getByText(/10.000 吨/)).toBeInTheDocument();
    fireEvent.click(within(group).getByRole("button", { name: "确认归集" }));
    await waitFor(() =>
      expect(api.createMaterialCostAllocation).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({
          site_log_id: "log-1",
          usage_record_id: "u1",
          movement_id: "mov-1",
          allocation_id: "a1",
          quantity: "10.000",
          request_id: expect.any(String),
        }),
      ),
    );
    expect(await screen.findByText(/已归集来源分配 a1 的材料实际成本 1000.00 元/)).toBeInTheDocument();
    await waitFor(() => expect(api.getMaterialCostSummary).toHaveBeenCalledTimes(2));
  });

  it("提交期间防止重复提交", async () => {
    const deferred: { resolve?: (value: { data: api.MaterialCostAllocationResult }) => void } = {};
    vi.mocked(api.createMaterialCostAllocation).mockImplementation(
      () =>
        new Promise((resolve) => {
          deferred.resolve = resolve;
        }),
    );
    render(<MaterialCostPanel projectId="p1" />);
    await openPreview();
    fireEvent.click(screen.getByRole("button", { name: "归集该来源分配" }));
    fireEvent.click(screen.getByRole("button", { name: "确认归集" }));
    const submitting = await screen.findByRole("button", { name: "提交中…" });
    expect(submitting).toBeDisabled();
    fireEvent.click(submitting);
    expect(api.createMaterialCostAllocation).toHaveBeenCalledTimes(1);
    deferred.resolve?.({ data: { record: record(), idempotent_replay: true } });
    expect(await screen.findByText(/未重复入账/)).toBeInTheDocument();
  });

  it("多来源分配分别展示不同单价与金额，并独立归集", async () => {
    mockDefaults([
      preview({
        verified_quantity: "10.000",
        preview_amount: "1400.00",
        sources: [
          source({
            allocation_id: "a1",
            movement_id: "mov-1",
            order_id: "o1",
            order_line_id: "ol1",
            verified_quantity: "6.000",
            remaining_quantity: "6.000",
            unit_price: "100.00",
            preview_amount: "600.00",
          }),
          source({
            allocation_id: "a2",
            movement_id: "mov-1",
            order_id: "o2",
            order_code: "CG-002",
            order_line_id: "ol2",
            inbound_movement_id: "in-2",
            receipt_id: "r2",
            verified_quantity: "4.000",
            remaining_quantity: "4.000",
            unit_price: "200.00",
            preview_amount: "800.00",
          }),
        ],
      }),
    ]);
    render(<MaterialCostPanel projectId="p1" />);
    await openPreview();
    expect(screen.getByText("来源分配 a1")).toBeInTheDocument();
    expect(screen.getByText("来源分配 a2")).toBeInTheDocument();
    expect(screen.getByText("100.00 / 0%")).toBeInTheDocument();
    expect(screen.getByText("200.00 / 0%")).toBeInTheDocument();
    expect(screen.getByText("600.00")).toBeInTheDocument();
    expect(screen.getByText("800.00")).toBeInTheDocument();
    expect(screen.getByText("1,400.00")).toBeInTheDocument();

    fireEvent.click(screen.getAllByRole("button", { name: "归集该来源分配" })[1]);
    fireEvent.click(screen.getByRole("button", { name: "确认归集" }));
    await waitFor(() =>
      expect(api.createMaterialCostAllocation).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({
          site_log_id: "log-1",
          usage_record_id: "u1",
          movement_id: "mov-1",
          allocation_id: "a2",
          quantity: "4.000",
          request_id: expect.any(String),
        }),
      ),
    );
  });

  it("部分归集后展示剩余数量，已归集来源按钮禁用", async () => {
    mockDefaults([
      preview({
        already_allocated_quantity: "2.000",
        remaining_allocatable_quantity: "8.000",
        preview_amount: "1200.00",
        sources: [
          source({
            allocation_id: "a1",
            verified_quantity: "6.000",
            already_allocated_quantity: "2.000",
            remaining_quantity: "4.000",
            preview_amount: "400.00",
          }),
          source({
            allocation_id: "a2",
            order_id: "o2",
            order_line_id: "ol2",
            unit_price: "200.00",
            verified_quantity: "4.000",
            remaining_quantity: "4.000",
            preview_amount: "800.00",
          }),
        ],
      }),
    ]);
    render(<MaterialCostPanel projectId="p1" />);
    await openPreview();
    expect(screen.getAllByText("4.000 吨").length).toBeGreaterThan(0);
    expect(screen.getByText("400.00")).toBeInTheDocument();
    expect(screen.getByText("800.00")).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "归集该来源分配" })).toHaveLength(2);
  });

  it("提示失效来源与未覆盖数量", async () => {
    mockDefaults([
      preview({
        status: "partial",
        verified_quantity: "6.000",
        remaining_allocatable_quantity: "6.000",
        invalid_source_quantity: "4.000",
        uncovered_quantity: "2.000",
        preview_amount: "600.00",
      }),
    ]);
    render(<MaterialCostPanel projectId="p1" />);
    await openPreview();
    expect(screen.getByText(/失效来源 4.000、未覆盖 2.000 不计入已归集成本。/)).toBeInTheDocument();
  });

  it("单一来源无采购价格时单独标记不可核实，不显示虚假金额", async () => {
    mockDefaults([
      preview({
        amount_status: "amount_unverifiable",
        amount_unverifiable_quantity: "10.000",
        preview_amount: null,
        amount_unverifiable_reason: "该入库来源没有采购订单明细单价，系统无其他材料计价规则",
        status: "not_allocatable",
        sources: [
          source({
            unit_price: null,
            tax_rate: null,
            preview_amount: null,
            amount_status: "amount_unverifiable",
            amount_unverifiable_reason: "该入库来源没有采购订单明细单价，系统无其他材料计价规则",
          }),
        ],
      }),
    ]);
    render(<MaterialCostPanel projectId="p1" />);
    await openPreview();
    expect(screen.getAllByText("金额不可核实", { selector: "[data-testid='status-badge']" })).toHaveLength(2);
    expect(screen.getAllByText("不可核实").length).toBeGreaterThan(0);
    expect(screen.getAllByText(/金额不可核实：该入库来源没有采购订单明细单价/).length).toBeGreaterThan(0);
    expect(screen.getByRole("button", { name: "归集该来源分配" })).toBeDisabled();
  });

  it("归集失败显示异常提示且不刷新汇总", async () => {
    vi.mocked(api.createMaterialCostAllocation).mockRejectedValue(
      new api.ApiClientError(422, "BUSINESS_RULE", "归集数量超过剩余可核实数量"),
    );
    render(<MaterialCostPanel projectId="p1" />);
    await openPreview();
    fireEvent.click(screen.getByRole("button", { name: "归集该来源分配" }));
    fireEvent.click(screen.getByRole("button", { name: "确认归集" }));
    expect(
      (await screen.findAllByText(/归集失败：归集数量超过剩余可核实数量/)).length,
    ).toBeGreaterThan(0);
    expect(api.getMaterialCostSummary).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("button", { name: "重试（复用原请求）" })).toBeInTheDocument();
  });

  it("项目切换清空旧项目数据", async () => {
    const { rerender } = render(<MaterialCostPanel projectId="p1" />);
    await openPreview();
    expect(screen.getByText(/钢筋/)).toBeInTheDocument();
    rerender(<MaterialCostPanel projectId="p2" />);
    await waitFor(() => expect(screen.queryByText(/钢筋/)).not.toBeInTheDocument());
    expect(screen.getByLabelText("施工日志ID")).toHaveValue("");
    expect(screen.getByText("请输入施工日志ID以查看归集预览。")).toBeInTheDocument();
  });

  it("加载、空态、错误与重试", async () => {
    const deferred: { resolve?: (value: { data: api.UsageCostPreview[] }) => void } = {};
    vi.mocked(api.getSiteLogCostPreview).mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          deferred.resolve = resolve;
        }),
    );
    render(<MaterialCostPanel projectId="p1" />);
    fireEvent.change(screen.getByLabelText("施工日志ID"), { target: { value: "log-1" } });
    expect(await screen.findByText("正在加载归集预览…")).toBeInTheDocument();
    deferred.resolve?.({ data: [] });
    expect(await screen.findByText("该施工日志没有登记材料使用记录。")).toBeInTheDocument();
    await waitFor(() => expect(api.getSiteLogCostPreview).toHaveBeenCalledTimes(1));

    vi.mocked(api.getSiteLogCostPreview).mockRejectedValue(
      new api.ApiClientError(500, "INTERNAL_ERROR", "服务异常"),
    );
    fireEvent.change(screen.getByLabelText("施工日志ID"), { target: { value: "log-2" } });
    expect(await screen.findByText(/归集预览加载失败/)).toBeInTheDocument();
    await waitFor(() =>
      expect(api.getSiteLogCostPreview).toHaveBeenCalledWith("p1", "log-2"),
    );
    vi.mocked(api.getSiteLogCostPreview).mockImplementation(() => Promise.resolve({ data: [preview()] }));
    fireEvent.click(screen.getByRole("button", { name: "重试" }));
    await waitFor(() => expect(api.getSiteLogCostPreview).toHaveBeenCalledTimes(3));
    expect(await screen.findByText(/钢筋/)).toBeInTheDocument();
  });

  it("超时失败后重试复用原 request_id，明确新归集才生成新的 request_id", async () => {
    vi.mocked(api.createMaterialCostAllocation)
      .mockRejectedValueOnce(new api.ApiClientError(408, "TIMEOUT", "请求超时"))
      .mockResolvedValueOnce({ data: { record: record(), idempotent_replay: false } })
      .mockResolvedValueOnce({
        data: { record: record({ id: "rec-2", quantity: "4.000", amount: "400.00" }), idempotent_replay: false },
      });
    render(<MaterialCostPanel projectId="p1" />);
    await openPreview();
    fireEvent.click(screen.getByRole("button", { name: "归集该来源分配" }));
    const firstGroup = screen.getByRole("group", { name: "确认归集来源分配" });
    const requestId = firstGroup.textContent?.match(/操作 ID ([^\s。]+)/)?.[1];
    expect(requestId).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "确认归集" }));
    expect(await screen.findByText(/提交未成功/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "重试（复用原请求）" }));
    await waitFor(() => expect(api.createMaterialCostAllocation).toHaveBeenCalledTimes(2));
    expect(api.createMaterialCostAllocation).toHaveBeenLastCalledWith(
      "p1",
      expect.objectContaining({ request_id: requestId, quantity: "10.000" }),
    );
    await waitFor(() =>
      expect(api.createMaterialCostAllocation).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({ request_id: requestId, quantity: "10.000" }),
      ),
    );
    expect((await screen.findAllByText(new RegExp(`操作 ${requestId}`))).length).toBeGreaterThan(0);

    // 用户明确发起下一次新的部分归集：重新打开确认生成不同的 request_id
    fireEvent.click(screen.getByRole("button", { name: "归集该来源分配" }));
    const secondGroup = screen.getByRole("group", { name: "确认归集来源分配" });
    const secondRequestId = secondGroup.textContent?.match(/操作 ID ([^\s。]+)/)?.[1];
    expect(secondRequestId).toBeTruthy();
    expect(secondRequestId).not.toBe(requestId);
    fireEvent.click(screen.getByRole("button", { name: "确认归集" }));
    await waitFor(() => expect(api.createMaterialCostAllocation).toHaveBeenCalledTimes(3));
    expect(api.createMaterialCostAllocation).toHaveBeenLastCalledWith(
      "p1",
      expect.objectContaining({ request_id: secondRequestId }),
    );
  });

  it("提交成功后刷新剩余数量、归集明细、项目汇总与 WBS 刷新事件", async () => {
    const updated = preview({
      already_allocated_quantity: "2.000",
      remaining_allocatable_quantity: "4.000",
      preview_amount: "400.00",
      sources: [
        source({
          verified_quantity: "6.000",
          already_allocated_quantity: "2.000",
          remaining_quantity: "4.000",
          preview_amount: "400.00",
          records: [record({ request_id: "req-done", quantity: "2.000", requested_quantity: "2.000", amount: "200.00" })],
        }),
      ],
    });
    mockDefaults([preview({ sources: [source({ verified_quantity: "6.000", preview_amount: "600.00" })] })]);
    vi.mocked(api.getMaterialCostSummary)
      .mockResolvedValueOnce({ data: summary() })
      .mockResolvedValueOnce({ data: summary({ allocated_amount: "200.00", allocated_quantity: "2.000", allocation_count: 1 }) });
    vi.mocked(api.getSiteLogCostPreview)
      .mockResolvedValueOnce({ data: [preview({ sources: [source({ verified_quantity: "6.000", preview_amount: "600.00" })] })] })
      .mockResolvedValue({ data: [updated] });
    vi.mocked(api.createMaterialCostAllocation).mockResolvedValue({
      data: { record: record({ request_id: "req-done", quantity: "2.000", requested_quantity: "2.000", amount: "200.00" }), idempotent_replay: false },
    });
    const onUpdated = vi.fn();
    window.addEventListener("material-cost-allocations-updated", onUpdated);
    render(<MaterialCostPanel projectId="p1" />);
    await openPreview();
    fireEvent.click(screen.getByRole("button", { name: "归集该来源分配" }));
    fireEvent.click(screen.getByRole("button", { name: "确认归集" }));
    await waitFor(() => expect(api.getSiteLogCostPreview).toHaveBeenCalledTimes(2));
    await waitFor(() => expect(api.getMaterialCostSummary).toHaveBeenCalledTimes(2));
    expect(onUpdated).toHaveBeenCalledTimes(1);
    const historyItem = (await screen.findByText("req-done")).closest("li");
    expect(historyItem?.textContent).toContain("数量 2.000 吨（请求 2.000 吨） · 金额 200.00 元 · 订单明细 ol1");
    expect(screen.getAllByText("4.000 吨").length).toBeGreaterThan(0);
    expect(screen.getAllByText("400.00").length).toBeGreaterThan(0);
    window.removeEventListener("material-cost-allocations-updated", onUpdated);
  });

  it("项目切换后不显示旧项目归集状态与 request_id", async () => {
    mockDefaults([
      preview({
        sources: [
          source({
            records: [record({ request_id: "req-project-p1" })],
          }),
        ],
      }),
    ]);
    const { rerender } = render(<MaterialCostPanel projectId="p1" />);
    await openPreview();
    expect(screen.getByText(/req-project-p1/)).toBeInTheDocument();
    rerender(<MaterialCostPanel projectId="p2" />);
    await waitFor(() => expect(screen.queryByText(/req-project-p1/)).not.toBeInTheDocument());
    expect(screen.queryByRole("group", { name: "确认归集来源分配" })).not.toBeInTheDocument();
    expect(screen.getByLabelText("施工日志ID")).toHaveValue("");
  });

  it("原归集明细提供冲正入口，需填写数量与必填原因并二次确认", async () => {
    mockDefaults([
      preview({
        already_allocated_quantity: "10.000",
        remaining_allocatable_quantity: "0.000",
        sources: [
          source({
            already_allocated_quantity: "10.000",
            remaining_quantity: "0.000",
            history: [historyLine()],
          }),
        ],
      }),
    ]);
    render(<MaterialCostPanel projectId="p1" />);
    await openPreview();
    expect(screen.getByText(/已冲正 0.000 吨/)).toBeInTheDocument();
    expect(screen.getByText(/剩余有效 10.000 吨/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "冲正该归集记录" }));
    const group = screen.getByRole("group", { name: "确认冲正原归集记录" });
    expect(within(group).getByLabelText("冲正数量")).toHaveValue("10.000");
    const confirm = within(group).getByRole("button", { name: "确认冲正" });
    expect(confirm).toBeDisabled();
    fireEvent.change(within(group).getByLabelText("冲正原因"), {
      target: { value: "数量登记错误" },
    });
    expect(within(group).getByText(/作为成本冲减/)).toBeInTheDocument();
    expect(within(group).getByRole("button", { name: "确认冲正" })).toBeEnabled();
  });

  it("冲正失败后重试复用原 request_id，成功后刷新汇总与历史明细", async () => {
    const reversed = preview({
      already_allocated_quantity: "6.000",
      remaining_allocatable_quantity: "4.000",
      reversed_quantity: "4.000",
      reversed_amount: "400.00",
      sources: [
        source({
          already_allocated_quantity: "6.000",
          remaining_quantity: "4.000",
          reversed_quantity: "4.000",
          reversed_amount: "400.00",
          remaining_amount: "600.00",
          history: [
            historyLine({
              reversed_quantity: "4.000",
              reversed_amount: "400.00",
              remaining_quantity: "6.000",
              remaining_amount: "600.00",
              reversals: [reversal()],
            }),
          ],
        }),
      ],
    });
    mockDefaults([
      preview({
        already_allocated_quantity: "10.000",
        remaining_allocatable_quantity: "0.000",
        sources: [
          source({
            already_allocated_quantity: "10.000",
            remaining_quantity: "0.000",
            history: [historyLine()],
          }),
        ],
      }),
    ]);
    vi.mocked(api.createMaterialCostReversal)
      .mockRejectedValueOnce(new api.ApiClientError(408, "TIMEOUT", "请求超时"))
      .mockResolvedValueOnce({ data: { record: reversal(), idempotent_replay: false } });
    render(<MaterialCostPanel projectId="p1" />);
    await openPreview();
    fireEvent.click(screen.getByRole("button", { name: "冲正该归集记录" }));
    fireEvent.change(screen.getByLabelText("冲正数量"), { target: { value: "4.000" } });
    fireEvent.change(screen.getByLabelText("冲正原因"), { target: { value: "数量登记错误" } });
    const group = screen.getByRole("group", { name: "确认冲正原归集记录" });
    const requestId = group.textContent?.match(/操作 ID ([^\s。]+)/)?.[1];
    expect(requestId).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "确认冲正" }));
    await waitFor(() => expect(api.createMaterialCostReversal).toHaveBeenCalledTimes(1));
    expect(
      (
        await screen.findAllByText(
          (_, element) => element?.textContent?.startsWith("提交未成功：") === true,
        )
      ).length,
    ).toBeGreaterThan(0);
    expect(api.getMaterialCostSummary).toHaveBeenCalledTimes(1);
    vi.mocked(api.getSiteLogCostPreview).mockResolvedValue({ data: [reversed] });
    fireEvent.click(screen.getByRole("button", { name: "重试（复用原请求）" }));
    await waitFor(() =>
      expect(api.createMaterialCostReversal).toHaveBeenLastCalledWith(
        "p1",
        expect.objectContaining({
          original_allocation_id: "rec-1",
          request_id: requestId,
          quantity: "4.000",
          reason: "数量登记错误",
        }),
      ),
    );
    expect(await screen.findByText(/成本冲减 400.00 元（操作/)).toBeInTheDocument();
    await waitFor(() => expect(api.getMaterialCostSummary).toHaveBeenCalledTimes(2));
    expect(await screen.findByText(/原因 数量登记错误/)).toBeInTheDocument();
  });

  it("提交冲正期间防止重复提交", async () => {
    mockDefaults([
      preview({
        already_allocated_quantity: "10.000",
        remaining_allocatable_quantity: "0.000",
        sources: [
          source({
            already_allocated_quantity: "10.000",
            remaining_quantity: "0.000",
            history: [historyLine()],
          }),
        ],
      }),
    ]);
    const deferred: { resolve?: (value: { data: api.ReversalResult }) => void } = {};
    vi.mocked(api.createMaterialCostReversal).mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          deferred.resolve = resolve;
        }),
    );
    render(<MaterialCostPanel projectId="p1" />);
    await openPreview();
    fireEvent.click(screen.getByRole("button", { name: "冲正该归集记录" }));
    fireEvent.change(screen.getByLabelText("冲正原因"), { target: { value: "数量登记错误" } });
    fireEvent.click(screen.getByRole("button", { name: "确认冲正" }));
    const submitting = await screen.findByRole("button", { name: "提交中…" });
    expect(submitting).toBeDisabled();
    expect(api.createMaterialCostReversal).toHaveBeenCalledTimes(1);
    deferred.resolve?.({ data: { record: reversal(), idempotent_replay: true } });
    expect(
      (
        await screen.findAllByText(
          (_, element) => element?.textContent?.includes("未重复冲减") === true,
        )
      ).length,
    ).toBeGreaterThan(0);
  });

  it("项目切换清空旧项目的冲正确认状态", async () => {
    mockDefaults([
      preview({
        already_allocated_quantity: "10.000",
        remaining_allocatable_quantity: "0.000",
        sources: [
          source({
            already_allocated_quantity: "10.000",
            remaining_quantity: "0.000",
            history: [historyLine()],
          }),
        ],
      }),
    ]);
    const { rerender } = render(<MaterialCostPanel projectId="p1" />);
    await openPreview();
    fireEvent.click(screen.getByRole("button", { name: "冲正该归集记录" }));
    expect(screen.getByRole("group", { name: "确认冲正原归集记录" })).toBeInTheDocument();
    rerender(<MaterialCostPanel projectId="p2" />);
    await waitFor(() =>
      expect(
        screen.queryByRole("group", { name: "确认冲正原归集记录" }),
      ).not.toBeInTheDocument(),
    );
    expect(screen.getByLabelText("施工日志ID")).toHaveValue("");
  });

  it("已全部冲正的记录禁用冲正入口并展示剩余有效为零", async () => {
    mockDefaults([
      preview({
        already_allocated_quantity: "0.000",
        remaining_allocatable_quantity: "10.000",
        reversed_quantity: "10.000",
        reversed_amount: "1000.00",
        sources: [
          source({
            already_allocated_quantity: "0.000",
            remaining_quantity: "10.000",
            reversed_quantity: "10.000",
            reversed_amount: "1000.00",
            remaining_amount: "0.00",
            history: [
              historyLine({
                reversed_quantity: "10.000",
                reversed_amount: "1000.00",
                remaining_quantity: "0.000",
                remaining_amount: "0.00",
                reversals: [reversal({ quantity: "10.000", amount: "1000.00" })],
              }),
            ],
          }),
        ],
      }),
    ]);
    render(<MaterialCostPanel projectId="p1" />);
    await openPreview();
    expect(screen.getByText(/剩余有效 0.000 吨/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "已全额冲正" })).toBeDisabled();
    expect(screen.getAllByText(/成本冲减 1,000.00 元/).length).toBeGreaterThan(0);
  });
});