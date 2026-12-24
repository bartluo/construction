import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";

import { SettlementWorkspace } from "@/app/(app)/settlements/settlements-workspace";

const settlementMocks = vi.hoisted(() => ({
  createAdvance: vi.fn(),
  createInvoice: vi.fn(),
  createMeasurement: vi.fn(),
  createMeasurementItem: vi.fn(),
  createPayment: vi.fn(),
  createRelease: vi.fn(),
  createRetention: vi.fn(),
  createSettlement: vi.fn(),
  deleteInvoice: vi.fn(),
  deleteMeasurement: vi.fn(),
  deleteMeasurementItem: vi.fn(),
  deletePayment: vi.fn(),
  deleteSettlement: vi.fn(),
  getSettlementStatistics: vi.fn(),
  getSettlementWarnings: vi.fn(),
  listAdvances: vi.fn(),
  listInvoices: vi.fn(),
  listMeasurementItems: vi.fn(),
  listMeasurements: vi.fn(),
  listPayments: vi.fn(),
  listRetentions: vi.fn(),
  listReleases: vi.fn(),
  listSettlementEvents: vi.fn(),
  listSettlements: vi.fn(),
  measurementAction: vi.fn(),
  paymentAction: vi.fn(),
  releaseAction: vi.fn(),
  settlementAction: vi.fn(),
  updateAdvance: vi.fn(),
  updateMeasurement: vi.fn(),
  updateMeasurementItem: vi.fn(),
  updatePayment: vi.fn(),
  updateSettlement: vi.fn(),
  verifyInvoice: vi.fn(),
}));

const apiMocks = vi.hoisted(() => ({ listProjects: vi.fn() }));

vi.mock("@/lib/settlement-api", () => settlementMocks);

vi.mock("@/lib/api-client", () => ({
  ...apiMocks,
  describeApiError: (error: unknown) => ({
    title: "请求失败",
    description: error instanceof Error ? error.message : "未知错误",
  }),
}));

const SECTION_NAMES = [
  "结算总览",
  "计量清单",
  "计量申报",
  "现场核实",
  "工程量确认",
  "结算申请",
  "结算审核",
  "预付款管理",
  "质量保证金",
  "保证金返还",
  "发票登记",
  "支付申请",
  "支付登记",
  "统计与预警",
] as const;

function envelope<T>(data: T) {
  return { data };
}

function measurementItem(projectId: string) {
  const second = projectId === "p2";
  return {
    id: second ? "item-2" : "item-1",
    project_id: projectId,
    code: second ? "MSI-P2-001" : "MSI-P1-001",
    name: second ? "幕墙面积" : "桩基混凝土",
    unit: "m3",
    cost_contract_id: null,
    cost_contract_code: "",
    subcontract_contract_id: null,
    subcontract_contract_code: "",
    subcontract_item_id: null,
    subcontract_item_code: "",
    contract_quantity: "100.000",
    contract_unit_price: "500.00",
    contract_amount: "50000.00",
    cumulative_claimed_quantity: "10.000",
    cumulative_confirmed_quantity: "8.000",
    cumulative_claimed_amount: "5000.00",
    cumulative_confirmed_amount: "4000.00",
    remaining_quantity: "92.000",
    over_contract: false,
    note: "",
    created_at: "2026-12-01 10:00:00",
    updated_at: "2026-12-01 10:00:00",
  };
}

function statistics(projectId: string) {
  return {
    project_id: projectId,
    contract_amount: "100000.00",
    cumulative_claimed_quantity: "10.000",
    cumulative_confirmed_quantity: "8.000",
    cumulative_claimed_amount: "5000.00",
    cumulative_confirmed_amount: "4000.00",
    cumulative_applied_amount: "3000.00",
    cumulative_approved_amount: "2000.00",
    cumulative_payment_applied_amount: "1000.00",
    cumulative_paid_amount: "500.00",
    unpaid_balance: "1500.00",
    advance_total_amount: "10000.00",
    advance_recovered_amount: "1000.00",
    advance_balance: "9000.00",
    retention_retained_amount: "200.00",
    retention_released_amount: "0.00",
    retention_balance: "200.00",
    over_contract_item_count: 0,
    invoice_total_amount: "1000.00",
    invoice_difference_amount: "0.00",
    item_count: 1,
    measurement_count: 0,
    settlement_count: 0,
    payment_count: 0,
  };
}

function retentionPolicy(projectId: string) {
  return {
    id: secondId(projectId),
    project_id: projectId,
    code: "MSR-001",
    subcontract_contract_id: "sc-1",
    subcontract_contract_code: "SC-001",
    ratio: "0.0500",
    cap_amount: "5000.00",
    cumulative_retained: "200.00",
    current_period_retained: "0.00",
    cumulative_released: "0.00",
    balance: "200.00",
    retain_records: [],
    note: "",
    created_at: "2026-12-01 10:00:00",
    updated_at: "2026-12-01 10:00:00",
  };
}

function secondId(projectId: string) {
  return projectId === "p2" ? "retention-2" : "retention-1";
}

function mockProjectData(projectId: string) {
  settlementMocks.listMeasurementItems.mockResolvedValue(envelope([measurementItem(projectId)]));
  settlementMocks.listMeasurements.mockResolvedValue(envelope([]));
  settlementMocks.listAdvances.mockResolvedValue(envelope([]));
  settlementMocks.listRetentions.mockResolvedValue(envelope([retentionPolicy(projectId)]));
  settlementMocks.listReleases.mockResolvedValue(envelope([]));
  settlementMocks.listSettlements.mockResolvedValue(envelope([]));
  settlementMocks.listInvoices.mockResolvedValue(envelope([]));
  settlementMocks.listPayments.mockResolvedValue(envelope([]));
  settlementMocks.getSettlementStatistics.mockResolvedValue(envelope(statistics(projectId)));
  settlementMocks.getSettlementWarnings.mockResolvedValue(envelope([]));
  settlementMocks.listSettlementEvents.mockResolvedValue(envelope([]));
}

async function renderWorkspace() {
  render(<SettlementWorkspace />);
  await screen.findByRole("tablist", { name: "工程结算管理分区" });
  await waitFor(() => expect(screen.queryByText("正在加载结算数据…")).toBeNull());
}

async function openSection(name: string) {
  fireEvent.click(screen.getByRole("tab", { name }));
  await waitFor(() =>
    expect(screen.getByRole("tab", { name })).toHaveAttribute("aria-selected", "true"),
  );
}

beforeEach(() => {
  Object.values(settlementMocks).forEach((mock) => mock.mockReset());
  apiMocks.listProjects.mockReset();
  apiMocks.listProjects.mockResolvedValue(
    envelope([
      { id: "p1", name: "一号项目", code: "P1" },
      { id: "p2", name: "二号项目", code: "P2" },
    ]),
  );
  mockProjectData("p1");
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe("工程结算工作台", () => {
  it("渲染 14 个分区并默认展示结算总览", async () => {
    await renderWorkspace();
    expect(screen.getAllByRole("tab").map((tab) => tab.textContent)).toEqual([...SECTION_NAMES]);
    expect(screen.getByRole("tab", { name: "结算总览" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    const panel = await screen.findByRole("tabpanel");
    expect(within(panel).getByText("100000.00")).toBeTruthy();
    expect(within(panel).getByText("1500.00")).toBeTruthy();
  });

  it("切换项目后重新加载对应项目数据", async () => {
    await renderWorkspace();
    mockProjectData("p2");
    fireEvent.change(screen.getByLabelText("选择项目"), { target: { value: "p2" } });
    await waitFor(() => expect(screen.queryByText("正在加载结算数据…")).toBeNull());
    await openSection("计量清单");
    expect(screen.getByText("幕墙面积")).toBeTruthy();
    expect(screen.queryByText("桩基混凝土")).toBeNull();
    expect(settlementMocks.getSettlementStatistics).toHaveBeenCalledWith("p2");
  });

  it("新增计量清单项后调用后端并刷新数据", async () => {
    await renderWorkspace();
    await openSection("计量清单");

    settlementMocks.createMeasurementItem.mockResolvedValue(envelope(measurementItem("p1")));
    fireEvent.change(screen.getByLabelText("清单编码"), { target: { value: "MSI-P1-002" } });
    fireEvent.change(screen.getByLabelText("清单名称"), { target: { value: "钢筋制作安装" } });
    fireEvent.change(screen.getByLabelText("单位"), { target: { value: "t" } });
    fireEvent.change(screen.getByLabelText("合同工程量"), { target: { value: "20.000" } });
    fireEvent.change(screen.getByLabelText("合同单价"), { target: { value: "4000.00" } });
    fireEvent.submit(screen.getByRole("form", { name: "计量清单新增表单" }));

    await waitFor(() =>
      expect(settlementMocks.createMeasurementItem).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({ code: "MSI-P1-002", contract_quantity: "20.000" }),
      ),
    );
    await waitFor(() =>
      expect(settlementMocks.listMeasurementItems.mock.calls.length).toBeGreaterThan(1),
    );
  });

  it("加载失败时展示错误并可重试", async () => {
    settlementMocks.listMeasurementItems.mockRejectedValueOnce(new Error("网络中断"));
    render(<SettlementWorkspace />);
    const alert = await screen.findByText(/结算数据加载失败/);
    expect(alert.textContent).toContain("网络中断");
    mockProjectData("p1");
    fireEvent.click(within(alert).getByRole("button", { name: "重试" }));
    await waitFor(() => expect(screen.queryByText("正在加载结算数据…")).toBeNull());
    await openSection("计量清单");
    expect(screen.getByText("桩基混凝土")).toBeTruthy();
  });

  it("发票登记与支付登记展示风险提示", async () => {
    await renderWorkspace();
    await openSection("发票登记");
    expect(screen.getByText(/内部核验状态不代表税务认证/)).toBeTruthy();
    await openSection("支付登记");
    expect(screen.getByText(/不代表银行已扣款/)).toBeTruthy();
  });
});
