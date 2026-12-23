import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { MaterialCostPanel } from "@/app/(app)/cost/material-cost-panel";
import * as api from "@/lib/api-client";

vi.mock("@/lib/api-client", async (importOriginal) => {
  const original = await importOriginal<typeof import("@/lib/api-client")>();
  return {
    ...original,
    getMaterialCostSummary: vi.fn(),
    getSiteLogCostPreview: vi.fn(),
    createMaterialCostAllocation: vi.fn(),
  };
});

function summary(overrides: Partial<api.MaterialCostSummary> = {}): api.MaterialCostSummary {
  return {
    project_id: "p1",
    currency: "CNY",
    allocated_amount: "1000.00",
    allocated_quantity: "10.000",
    allocation_count: 1,
    verified_quantity: "10.000",
    invalid_source_quantity: "0.000",
    uncovered_quantity: "0.000",
    registered_quantity: "10.000",
    pending_quantity: "0.000",
    unverifiable_quantity: "0.000",
    pending_amount: "0.00",
    allocatable_amount: "0.00",
    blocked_usage_count: 0,
    pending_usage_count: 0,
    amount_unverifiable_usage_count: 0,
    subject_id: "s2",
    subject_code: "02",
    subject_name: "材料费",
    budget_amount: "500000.00",
    contract_amount: "650000.00",
    confirmed_expense_amount: "0.00",
    rule: "已核实归集成本 = 可核实来源数量 × 采购订单明细不含税单价 × (1 + 税率/100)",
    boundary: "不自动创建付款、发票、结算申请或支付记录。",
    by_wbs: [],
    by_category: [],
    by_material: [],
    pending_rows: [],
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
    movement_id: "mov-1",
    movement_document_id: "issue-1",
    movement_document_code: "CK-001",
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
    allocatable_quantity: "10.000",
    amount_status: "verifiable",
    price_source: "采购订单明细单价（不含税，按订单税率换算含税金额）",
    unit_price: "100.00",
    tax_rate: "0",
    preview_amount: "1000.00",
    amount_unverifiable_reason: "",
    status: "partial",
    reasons: [],
    sources: [
      {
        allocation_id: "a1",
        inbound_movement_id: "in-1",
        receipt_id: "r1",
        allocated_quantity: "10.000",
        status: "active",
        traceable: true,
        untraceable_reason: "",
        order_id: "o1",
        order_code: "CG-001",
        order_line_id: "ol1",
        unit_price: "100.00",
        tax_rate: "0",
      },
    ],
    order_id: "o1",
    order_code: "CG-001",
    order_line_id: "ol1",
    procurement_receipt_id: "pr1",
    receipt_id: "r1",
    allocation_ids: ["a1"],
    rule: "规则",
    ...overrides,
  };
}

function record(): api.MaterialCostAllocationRecord {
  return {
    id: "rec-1",
    project_id: "p1",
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
    wbs_task_code: "W-01",
    wbs_task_name: "主体结构",
    movement_id: "mov-1",
    movement_document_id: "issue-1",
    movement_document_code: "CK-001",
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
    allocation_ids: ["a1"],
    cost_status: "recorded",
    note: "",
    created_at: "2026-02-11T00:00:00Z",
  };
}

function mockDefaults(items: api.UsageCostPreview[] = [preview()]) {
  vi.mocked(api.getMaterialCostSummary).mockResolvedValue({ data: summary() });
  vi.mocked(api.getSiteLogCostPreview).mockResolvedValue({ data: items });
  vi.mocked(api.createMaterialCostAllocation).mockResolvedValue({
    data: { record: record(), idempotent_replay: false },
  });
}

async function openPreview(logId = "log-1") {
  fireEvent.change(screen.getByLabelText("施工日志ID"), { target: { value: logId } });
  return screen.findByText(/钢筋/);
}

beforeEach(() => {
  vi.clearAllMocks();
  mockDefaults();
});

describe("MaterialCostPanel", () => {
  it("展示归集前可核实数量与金额预览及深链", async () => {
    render(<MaterialCostPanel projectId="p1" />);
    expect(screen.getByText("请输入施工日志ID以查看归集预览。")).toBeInTheDocument();
    await openPreview();
    expect(api.getSiteLogCostPreview).toHaveBeenCalledWith("p1", "log-1");
    expect(screen.getByText("可归集", { selector: "span" })).toBeInTheDocument();
    expect(screen.getByText("金额可核实")).toBeInTheDocument();
    expect(screen.getAllByText("10.000 吨").length).toBeGreaterThan(0);
    expect(screen.getAllByText("1,000.00").length).toBeGreaterThan(0);
    expect(screen.getByText("100.00 / 0%")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "施工日志" })).toHaveAttribute(
      "href",
      "/site-logs?projectId=p1&logId=log-1",
    );
    expect(screen.getByRole("link", { name: /出库单 CK-001/ })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "材料入库单" })).toHaveAttribute(
      "href",
      "/materials?projectId=p1&receiptId=r1",
    );
    expect(screen.getByRole("link", { name: /采购订单 CG-001/ })).toHaveAttribute(
      "href",
      "/procurement?projectId=p1&orderId=o1",
    );
  });

  it("确认后提交归集并刷新汇总", async () => {
    render(<MaterialCostPanel projectId="p1" />);
    await openPreview();
    fireEvent.click(screen.getByRole("button", { name: "归集材料实际成本" }));
    const group = screen.getByRole("group", { name: "确认归集" });
    expect(within(group).getByText(/10.000 吨/)).toBeInTheDocument();
    fireEvent.click(within(group).getByRole("button", { name: "确认归集" }));
    await waitFor(() =>
      expect(api.createMaterialCostAllocation).toHaveBeenCalledWith("p1", {
        site_log_id: "log-1",
        usage_record_id: "u1",
        movement_id: "mov-1",
      }),
    );
    expect(await screen.findByText(/已归集材料实际成本 1000.00 元/)).toBeInTheDocument();
    await waitFor(() => expect(api.getMaterialCostSummary).toHaveBeenCalledTimes(2));
    expect(screen.getAllByText("1,000.00").length).toBeGreaterThan(0);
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
    fireEvent.click(screen.getByRole("button", { name: "归集材料实际成本" }));
    fireEvent.click(screen.getByRole("button", { name: "确认归集" }));
    const submitting = await screen.findByRole("button", { name: "提交中…" });
    expect(submitting).toBeDisabled();
    fireEvent.click(submitting);
    expect(api.createMaterialCostAllocation).toHaveBeenCalledTimes(1);
    deferred.resolve?.({ data: { record: record(), idempotent_replay: true } });
    expect(await screen.findByText(/未重复入账/)).toBeInTheDocument();
  });

  it("提示失效来源与未覆盖数量", async () => {
    mockDefaults([
      preview({
        status: "partial",
        verified_quantity: "6.000",
        allocatable_quantity: "6.000",
        invalid_source_quantity: "4.000",
        uncovered_quantity: "2.000",
        preview_amount: "600.00",
      }),
    ]);
    render(<MaterialCostPanel projectId="p1" />);
    await openPreview();
    expect(screen.getByText(/失效来源 4.000、未覆盖 2.000 不计入已归集成本。/)).toBeInTheDocument();
  });

  it("单价缺失时提示金额不可核实且不能提交", async () => {
    mockDefaults([
      preview({
        amount_status: "amount_unverifiable",
        unit_price: null,
        tax_rate: null,
        preview_amount: null,
        price_source: "该入库来源没有采购订单明细单价，系统无其他材料计价规则",
        amount_unverifiable_reason: "该入库来源没有采购订单明细单价，系统无其他材料计价规则",
        status: "not_allocatable",
      }),
    ]);
    render(<MaterialCostPanel projectId="p1" />);
    await openPreview();
    expect(screen.getByText("金额不可核实", { selector: "[data-testid='status-badge']" })).toBeInTheDocument();
    expect(screen.getByText("不可核实")).toBeInTheDocument();
    expect(screen.getByText(/数量可追溯、金额不可核实/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "归集材料实际成本" })).toBeDisabled();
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
    // 迟到响应不得覆盖后续状态：先结束首个请求再切换日志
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
});
