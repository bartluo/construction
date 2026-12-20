/** P1-INTEGRATION-015：采购验收与材料入库双向联动前端专项测试。 */

import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { MaterialsWorkspace } from "@/app/(app)/materials/materials-workspace";
import { ProcurementWorkspace } from "@/app/(app)/procurement/procurement-workspace";

vi.mock("@/lib/api-client", async (importOriginal) => {
  const original = await importOriginal<typeof import("@/lib/api-client")>();
  return {
    ...original,
    listProjects: vi.fn(),
    listProcurementSuppliers: vi.fn(),
    listProcurementRequests: vi.fn(),
    listProcurementInquiries: vi.fn(),
    listProcurementOrders: vi.fn(),
    getProcurementOrder: vi.fn(),
    listProcurementReceipts: vi.fn(),
    getProcurementLedger: vi.fn(),
    getOrderMaterialLinks: vi.fn(),
    getMaterialReceiptProcurementSource: vi.fn(),
    getMaterialsOverview: vi.fn(),
    listMaterialCategories: vi.fn(),
    listMaterialUnits: vi.fn(),
    listMaterials: vi.fn(),
    listMaterialWarehouses: vi.fn(),
    listStocks: vi.fn(),
    listStockMovements: vi.fn(),
    listMaterialReceipts: vi.fn(),
    listMaterialIssues: vi.fn(),
    listMaterialTransfers: vi.fn(),
    listStocktakes: vi.fn(),
    listMaterialAlerts: vi.fn(),
    listMaterialRequisitions: vi.fn(),
    getRequisitionSummary: vi.fn(),
    listMaterialReturns: vi.fn(),
  };
});

import * as api from "@/lib/api-client";

const mocked = {
  listProjects: vi.mocked(api.listProjects),
  listProcurementSuppliers: vi.mocked(api.listProcurementSuppliers),
  listProcurementRequests: vi.mocked(api.listProcurementRequests),
  listProcurementInquiries: vi.mocked(api.listProcurementInquiries),
  listProcurementOrders: vi.mocked(api.listProcurementOrders),
  getProcurementOrder: vi.mocked(api.getProcurementOrder),
  listProcurementReceipts: vi.mocked(api.listProcurementReceipts),
  getProcurementLedger: vi.mocked(api.getProcurementLedger),
  getOrderMaterialLinks: vi.mocked(api.getOrderMaterialLinks),
  getMaterialReceiptProcurementSource: vi.mocked(api.getMaterialReceiptProcurementSource),
  getMaterialsOverview: vi.mocked(api.getMaterialsOverview),
  listMaterialCategories: vi.mocked(api.listMaterialCategories),
  listMaterialUnits: vi.mocked(api.listMaterialUnits),
  listMaterials: vi.mocked(api.listMaterials),
  listMaterialWarehouses: vi.mocked(api.listMaterialWarehouses),
  listStocks: vi.mocked(api.listStocks),
  listStockMovements: vi.mocked(api.listStockMovements),
  listMaterialReceipts: vi.mocked(api.listMaterialReceipts),
  listMaterialIssues: vi.mocked(api.listMaterialIssues),
  listMaterialTransfers: vi.mocked(api.listMaterialTransfers),
  listStocktakes: vi.mocked(api.listStocktakes),
  listMaterialAlerts: vi.mocked(api.listMaterialAlerts),
  listMaterialRequisitions: vi.mocked(api.listMaterialRequisitions),
  getRequisitionSummary: vi.mocked(api.getRequisitionSummary),
  listMaterialReturns: vi.mocked(api.listMaterialReturns),
};

function envelope<T>(data: T) {
  // 测试夹具按组件实际读取的字段构造，未实现 API 的全部返回类型。
  return { data } as never;
}

const PROJECTS = [
  { id: "p1", code: "P1", name: "一号项目", status: "active", start_date: null, end_date: null, description: null },
  { id: "p2", code: "P2", name: "二号项目", status: "active", start_date: null, end_date: null, description: null },
];

const ORDER_LINE = {
  id: "ol-1",
  line_no: 1,
  request_line_id: "",
  request_line_no: 1,
  name: "螺纹钢",
  specification: "HRB400 Φ20",
  unit: "吨",
  quantity: "10.000",
  unit_price: "4000.00",
  tax_rate: null,
  amount: "40000.00",
  delivery_days: 0,
  received_quantity: "10.000",
  accepted_quantity: "8.000",
};

function orderDetail() {
  return {
    id: "ord-1",
    project_id: "p1",
    code: "PO-0001",
    supplier_id: "sup-1",
    supplier_name: "华东钢材",
    request_id: null,
    contract_id: null,
    order_date: "2026-03-01",
    expected_date: "2026-03-10",
    status: "partially_received",
    pending_reason: "",
    remark: "",
    total_amount: "40000.00",
    lines: [ORDER_LINE],
    receipts: [],
    created_at: "2026-03-01T00:00:00Z",
    updated_at: "2026-03-01T00:00:00Z",
  };
}

function linkView(overrides: Record<string, unknown> = {}) {
  return {
    link_id: "lk-1",
    acceptance_id: "acc-1",
    accepted_on: "2026-03-06",
    acceptance_result: "accepted",
    order_id: "ord-1",
    order_code: "PO-0001",
    order_line_id: "ol-1",
    order_line_no: 1,
    order_line_name: "螺纹钢",
    unit: "吨",
    procurement_receipt_id: "pr-1",
    batch_no: 1,
    material_receipt_id: "rc-1",
    material_id: "mat-1",
    material_code: "MAT-001",
    material_name: "螺纹钢",
    quantity: "3.000",
    accepted_quantity: "8.000",
    returned_quantity: "0.000",
    available_quantity: "8.000",
    consumed_quantity: "3.000",
    remaining_quantity: "5.000",
    material_receipt_status: "confirmed",
    material_receipt_reversed: false,
    material_receipt_quantity: "3.000",
    material_receipt_consumed_quantity: "3.000",
    material_receipt_remaining_quantity: "0.000",
    ...overrides,
  };
}

function receiptBrief(overrides: Record<string, unknown> = {}) {
  return {
    receipt_id: "rc-1",
    code: "RC-001",
    warehouse_id: "wh-1",
    warehouse_name: "中心仓库",
    date: "2026-03-08",
    status: "confirmed",
    reversed: false,
    reversal_code: "",
    lines: [{ material_name: "螺纹钢", quantity: "3.000", unit_name: "吨" }],
    links: [linkView()],
    available: true,
    error_code: "",
    message: "",
    ...overrides,
  };
}

function linkSummary(overrides: Record<string, unknown> = {}) {
  return {
    procurement_receipt_id: "pr-1",
    order_id: "ord-1",
    order_code: "PO-0001",
    batch_no: 1,
    receipt_status: "accepted",
    received_on: "2026-03-05",
    acceptances: [
      {
        acceptance_id: "acc-1",
        accepted_on: "2026-03-06",
        result: "accepted",
        lines: [linkView()],
      },
    ],
    material_receipts: [receiptBrief()],
    lookup_available: true,
    ...overrides,
  };
}

function materialReceipt(overrides: Record<string, unknown> = {}) {
  return {
    id: "rc-1",
    project_id: "p1",
    code: "RC-001",
    warehouse_id: "wh-1",
    warehouse_code: "WH-01",
    warehouse_name: "中心仓库",
    date: "2026-03-08",
    supplier: "华东钢材",
    operator: "张三",
    reason: "采购入库",
    note: "",
    lines: [
      {
        id: "rl-1",
        material_id: "mat-1",
        material_code: "MAT-001",
        material_name: "螺纹钢",
        specification: "HRB400 Φ20",
        unit_id: "unit-1",
        unit_code: "T",
        unit_name: "吨",
        quantity: "3.000",
        note: "",
      },
    ],
    status: "confirmed",
    reversal_id: null,
    reversal_code: null,
    reversed_at: null,
    confirmed_at: "2026-03-08T10:00:00Z",
    created_at: "2026-03-08T09:00:00Z",
    updated_at: "2026-03-08T10:00:00Z",
    ...overrides,
  };
}

function procurementSource(overrides: Record<string, unknown> = {}) {
  return {
    material_receipt_id: "rc-1",
    is_procurement: true,
    lookup_available: true,
    message: "",
    order_id: "ord-1",
    order_code: "PO-0001",
    supplier_name: "华东钢材",
    procurement_receipt_id: "pr-1",
    batch_no: 1,
    received_on: "2026-03-05",
    lines: [{ order_line_id: "ol-1", line_no: 1, name: "螺纹钢", quantity: "10.000", unit: "吨" }],
    acceptances: [
      {
        acceptance_id: "acc-1",
        accepted_on: "2026-03-06",
        result: "accepted",
        lines: [linkView()],
      },
    ],
    ...overrides,
  };
}

function mockProcurement(links: unknown[] = [linkSummary()]) {
  mocked.listProjects.mockResolvedValue(envelope(PROJECTS));
  mocked.listProcurementSuppliers.mockResolvedValue(envelope([]));
  mocked.listProcurementRequests.mockResolvedValue(envelope([]));
  mocked.listProcurementInquiries.mockResolvedValue(envelope([]));
  mocked.listProcurementOrders.mockResolvedValue(envelope([orderDetail()]));
  mocked.listProcurementReceipts.mockResolvedValue(envelope([]));
  mocked.getProcurementLedger.mockResolvedValue(envelope([]));
  mocked.getProcurementOrder.mockResolvedValue(envelope(orderDetail()));
  mocked.getOrderMaterialLinks.mockResolvedValue(envelope(links));
}

function mockMaterials(receipts: unknown[] = [materialReceipt()]) {
  mocked.listProjects.mockResolvedValue(envelope(PROJECTS));
  mocked.getMaterialsOverview.mockResolvedValue(envelope({}));
  mocked.listMaterialCategories.mockResolvedValue(envelope([]));
  mocked.listMaterialUnits.mockResolvedValue(envelope([]));
  mocked.listMaterials.mockResolvedValue(envelope([]));
  mocked.listMaterialWarehouses.mockResolvedValue(envelope([]));
  mocked.listStocks.mockResolvedValue(envelope([]));
  mocked.listStockMovements.mockResolvedValue(envelope([]));
  mocked.listMaterialReceipts.mockResolvedValue(envelope(receipts));
  mocked.listMaterialIssues.mockResolvedValue(envelope([]));
  mocked.listMaterialTransfers.mockResolvedValue(envelope([]));
  mocked.listStocktakes.mockResolvedValue(envelope([]));
  mocked.listMaterialAlerts.mockResolvedValue(envelope([]));
  mocked.listMaterialRequisitions.mockResolvedValue(envelope([]));
  mocked.getRequisitionSummary.mockResolvedValue(envelope({}));
  mocked.listMaterialReturns.mockResolvedValue(envelope([]));
}

async function openOrderLinks() {
  window.history.replaceState({}, "", "/procurement?projectId=p1&orderId=ord-1");
  render(<ProcurementWorkspace />);
  const section = await screen.findByRole("region", { name: "到货与验收" });
  await waitFor(() =>
    expect((within(section).getByLabelText("到货订单") as HTMLSelectElement).value).toBe("ord-1"),
  );
  return within(section).findByRole("region", { name: "入库关联" });
}

async function openMaterialSource() {
  render(<MaterialsWorkspace />);
  await waitFor(() => expect(screen.getAllByRole("tab").length).toBeGreaterThan(0));
  fireEvent.click(screen.getByRole("tab", { name: "入库管理" }));
  const section = await screen.findByRole("region", { name: "入库管理" });
  fireEvent.click(await within(section).findByRole("button", { name: "入库单详情" }));
  await within(section).findByRole("region", { name: "入库单详情：RC-001" });
  return within(section).findByRole("region", { name: "采购来源" });
}

beforeEach(() => {
  Object.values(mocked).forEach((mock) => mock.mockReset());
  window.history.replaceState({}, "", "/");
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
  window.history.replaceState({}, "", "/");
});

describe("采购订单详情展示入库关联", () => {
  it("展示入库单编号、仓库、日期、状态与明细数量", async () => {
    mockProcurement();
    const region = await openOrderLinks();
    expect(await within(region).findByText("入库单 RC-001")).toBeTruthy();
    expect(within(region).getByText(/中心仓库 · 2026-03-08/)).toBeTruthy();
    expect(within(region).getByText("已确认")).toBeTruthy();
    expect(within(region).getByText("螺纹钢 · 3 吨")).toBeTruthy();
    expect(mocked.getOrderMaterialLinks).toHaveBeenCalledWith("p1", "ord-1");
  });

  it("展示到货批次与验收记录条数", async () => {
    mockProcurement();
    const region = await openOrderLinks();
    expect(await within(region).findByText(/第 1 批 · 到货 2026-03-05/)).toBeTruthy();
    expect(within(region).getByText(/验收记录 1 条 · 关联入库单 1 张/)).toBeTruthy();
    expect(within(region).getByText("验收通过")).toBeTruthy();
  });

  it("入库单详情入口保留项目并指向材料入库单", async () => {
    mockProcurement();
    const region = await openOrderLinks();
    const link = await within(region).findByRole("link", { name: "入库单 RC-001" });
    expect(link.getAttribute("href")).toBe("/materials?projectId=p1&receiptId=rc-1");
  });

  it("一张验收记录关联多张入库单时全部展示", async () => {
    mockProcurement([
      linkSummary({
        material_receipts: [
          receiptBrief(),
          receiptBrief({
            receipt_id: "rc-2",
            code: "RC-002",
            date: "2026-03-12",
            status: "draft",
            lines: [{ material_name: "螺纹钢", quantity: "2.000", unit_name: "吨" }],
          }),
        ],
      }),
    ]);
    const region = await openOrderLinks();
    await within(region).findByText("入库单 RC-001");
    const items = within(region).getAllByText(/^入库单 RC-00/);
    expect(items.map((item) => item.textContent)).toEqual(["入库单 RC-001", "入库单 RC-002"]);
  });

  it("批次未关联入库单时展示明确空状态", async () => {
    mockProcurement([linkSummary({ acceptances: [], material_receipts: [] })]);
    const region = await openOrderLinks();
    expect(await within(region).findByText("该批次尚未关联材料入库单。")).toBeTruthy();
  });

  it("入库单不可用时明确提示，不伪造仓库与日期", async () => {
    mockProcurement([
      linkSummary({
        material_receipts: [
          receiptBrief({
            code: "",
            warehouse_name: "",
            date: "",
            lines: [],
            links: [],
            available: false,
            error_code: "not_found",
            message: "入库单不存在",
          }),
        ],
      }),
    ]);
    const region = await openOrderLinks();
    expect(await within(region).findByText(/不可用（入库单不存在）/)).toBeTruthy();
    expect(within(region).queryByRole("link", { name: /入库单/ })).toBeNull();
  });

  it("加载失败时展示真实错误而不是空状态", async () => {
    mockProcurement();
    mocked.getOrderMaterialLinks.mockRejectedValue(new Error("关联服务不可用"));
    const region = await openOrderLinks();
    expect(await within(region).findByRole("alert")).toHaveTextContent("入库关联加载失败：");
    expect(within(region).queryByText("该批次尚未关联材料入库单。")).toBeNull();
  });
});

describe("材料入库单详情展示采购来源", () => {
  it("入库单已冲销时关联上明确标记，仍展示占用", async () => {
    mockMaterials();
    mocked.getMaterialReceiptProcurementSource.mockResolvedValue(
      envelope(
        procurementSource({
          acceptances: [
            {
              acceptance_id: "acc-1",
              accepted_on: "2026-03-06",
              result: "accepted",
              lines: [linkView({ material_receipt_reversed: true })],
            },
          ],
        }),
      ),
    );
    const region = await openMaterialSource();
    expect(await within(region).findByText("入库单已冲销")).toBeTruthy();
    expect(within(region).getByText(/剩余可入库 5/)).toBeTruthy();
  });

  it("展示入库单明细数量与明细剩余可关联数量", async () => {
    mockMaterials();
    mocked.getMaterialReceiptProcurementSource.mockResolvedValue(
      envelope(
        procurementSource({
          acceptances: [
            {
              acceptance_id: "acc-1",
              accepted_on: "2026-03-06",
              result: "accepted",
              lines: [
                linkView({
                  material_receipt_quantity: "6.000",
                  material_receipt_consumed_quantity: "3.000",
                  material_receipt_remaining_quantity: "3.000",
                }),
              ],
            },
          ],
        }),
      ),
    );
    const region = await openMaterialSource();
    const detail = await within(region).findByText(/入库单 rc-1/);
    const row = detail.closest("li") ?? detail;
    expect(row.textContent).toContain("明细数量 6 吨");
    expect(row.textContent).toContain("明细剩余可关联 3");
  });

  it("展示采购订单编号、供应商、到货批次与验收数量", async () => {
    mockMaterials();
    mocked.getMaterialReceiptProcurementSource.mockResolvedValue(envelope(procurementSource()));
    const region = await openMaterialSource();
    expect(within(region).getByText("PO-0001")).toBeTruthy();
    expect(within(region).getByText("华东钢材")).toBeTruthy();
    expect(within(region).getByText("第 1 批")).toBeTruthy();
    expect(within(region).getByText(/验收合格 8 吨/)).toBeTruthy();
    expect(within(region).getByText(/本次入库 3/)).toBeTruthy();
    expect(within(region).getByText(/剩余可入库 5/)).toBeTruthy();
    expect(mocked.getMaterialReceiptProcurementSource).toHaveBeenCalledWith("p1", "rc-1");
  });

  it("展示采购订单明细并可跳转采购订单详情", async () => {
    mockMaterials();
    mocked.getMaterialReceiptProcurementSource.mockResolvedValue(envelope(procurementSource()));
    const region = await openMaterialSource();
    expect(within(region).getByText(/1\. 螺纹钢 · 10 吨/)).toBeTruthy();
    const link = within(region).getByRole("link", { name: "查看采购订单 PO-0001" });
    expect(link.getAttribute("href")).toBe("/procurement?projectId=p1&orderId=ord-1");
  });

  it("普通入库单显示非采购来源且不报错", async () => {
    mockMaterials();
    mocked.getMaterialReceiptProcurementSource.mockResolvedValue(
      envelope(procurementSource({ is_procurement: false, order_id: "", order_code: "", lines: [], acceptances: [] })),
    );
    const region = await openMaterialSource();
    expect(within(region).getByText("采购来源：非采购来源")).toBeTruthy();
    expect(within(region).queryByRole("link")).toBeNull();
    expect(within(region).queryByRole("alert")).toBeNull();
  });

  it("采购数据不可用时明确提示", async () => {
    mockMaterials();
    mocked.getMaterialReceiptProcurementSource.mockResolvedValue(
      envelope(procurementSource({ lookup_available: false, message: "采购订单已删除" })),
    );
    const region = await openMaterialSource();
    expect(within(region).getByText("采购来源：不可用")).toBeTruthy();
    expect(within(region).getByText("采购订单已删除")).toBeTruthy();
  });

  it("加载失败时展示错误而不是非采购来源", async () => {
    mockMaterials();
    mocked.getMaterialReceiptProcurementSource.mockRejectedValue(new Error("来源服务不可用"));
    const region = await openMaterialSource();
    expect(await within(region).findByRole("alert")).toHaveTextContent("采购来源加载失败：");
    expect(within(region).queryByText("采购来源：非采购来源")).toBeNull();
  });

  it("先展示加载中，再展示结果", async () => {
    mockMaterials();
    let resolveSource: (value: never) => void = () => {};
    mocked.getMaterialReceiptProcurementSource.mockImplementationOnce(
      () => new Promise((resolve) => {
        resolveSource = resolve;
      }),
    );
    const region = await openMaterialSource();
    expect(within(region).getByRole("status")).toHaveTextContent("正在加载采购来源…");
    resolveSource(envelope(procurementSource()));
    await waitFor(() => expect(within(region).getByText("PO-0001")).toBeTruthy());
  });

  it("深链 ?projectId=&receiptId= 自动打开对应入库单详情", async () => {
    mockMaterials();
    mocked.getMaterialReceiptProcurementSource.mockResolvedValue(envelope(procurementSource()));
    window.history.replaceState({}, "", "/materials?projectId=p1&receiptId=rc-1");
    const region = await openMaterialSource();
    expect(within(region).getByText("PO-0001")).toBeTruthy();
    expect(mocked.listMaterialReceipts).toHaveBeenCalledWith("p1");
  });

  it("旧入库单迟到的来源结果不得污染当前入库单", async () => {
    mockMaterials([
      materialReceipt(),
      materialReceipt({ id: "rc-2", code: "RC-002", date: "2026-03-12" }),
    ]);
    let resolveOld: (value: never) => void = () => {};
    mocked.getMaterialReceiptProcurementSource.mockImplementationOnce(
      () => new Promise((resolve) => {
        resolveOld = resolve;
      }),
    );
    window.history.replaceState({}, "", "/materials?projectId=p1&receiptId=rc-1");
    render(<MaterialsWorkspace />);
    await waitFor(() => expect(screen.getAllByRole("tab").length).toBeGreaterThan(0));
    fireEvent.click(screen.getByRole("tab", { name: "入库管理" }));
    const section = await screen.findByRole("region", { name: "入库管理" });
    await within(section).findByRole("region", { name: "入库单详情：RC-001" });

    mocked.getMaterialReceiptProcurementSource.mockResolvedValue(
      envelope(procurementSource({ order_code: "PO-0002", order_id: "ord-2" })),
    );
    fireEvent.click(within(section).getAllByRole("button", { name: "入库单详情" })[1]);
    await within(section).findByRole("region", { name: "入库单详情：RC-002" });
    const current = within(section).getByRole("region", { name: "采购来源" });
    await waitFor(() => expect(within(current).getByText("PO-0002")).toBeTruthy());

    resolveOld(envelope(procurementSource({ order_code: "PO-OLD", order_id: "ord-old" })));
    await waitFor(() => expect(within(current).queryByText("PO-OLD")).toBeNull());
  });

  it("切换项目后清除旧入库单详情", async () => {
    mockMaterials();
    mocked.getMaterialReceiptProcurementSource.mockResolvedValue(envelope(procurementSource()));
    window.history.replaceState({}, "", "/materials?projectId=p1&receiptId=rc-1");
    render(<MaterialsWorkspace />);
    await waitFor(() => expect(screen.getAllByRole("tab").length).toBeGreaterThan(0));
    fireEvent.click(screen.getByRole("tab", { name: "入库管理" }));
    const section = await screen.findByRole("region", { name: "入库管理" });
    await within(section).findByRole("region", { name: "入库单详情：RC-001" });

    mockMaterials([]);
    fireEvent.change(screen.getByLabelText("选择项目"), { target: { value: "p2" } });
    await waitFor(() => expect(mocked.listMaterialReceipts).toHaveBeenCalledWith("p2"));
    await waitFor(() =>
      expect(screen.queryByRole("region", { name: "入库单详情：RC-001" })).toBeNull(),
    );
    expect(mocked.getMaterialReceiptProcurementSource).not.toHaveBeenCalledWith("p2", "rc-1");
  });
});
