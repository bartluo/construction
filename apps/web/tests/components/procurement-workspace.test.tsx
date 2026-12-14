import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ProcurementWorkspace } from "@/app/(app)/procurement/procurement-workspace";
import * as api from "@/lib/api-client";

vi.mock("@/lib/api-client", async (importOriginal) => {
  const original = await importOriginal<typeof import("@/lib/api-client")>();
  return {
    ...original,
    listProjects: vi.fn(),
    listProcurementSuppliers: vi.fn(),
    createProcurementSupplier: vi.fn(),
    updateProcurementSupplier: vi.fn(),
    setProcurementSupplierStatus: vi.fn(),
    listProcurementRequests: vi.fn(),
    createProcurementRequest: vi.fn(),
    updateProcurementRequest: vi.fn(),
    changeProcurementRequestStatus: vi.fn(),
    listProcurementInquiries: vi.fn(),
    createProcurementInquiry: vi.fn(),
    getProcurementInquiry: vi.fn(),
    changeProcurementInquiryStatus: vi.fn(),
    submitProcurementQuote: vi.fn(),
    getProcurementComparison: vi.fn(),
    listProcurementOrders: vi.fn(),
    createProcurementOrder: vi.fn(),
    getProcurementOrder: vi.fn(),
    updateProcurementOrder: vi.fn(),
    changeProcurementOrderStatus: vi.fn(),
    listProcurementReceipts: vi.fn(),
    registerProcurementReceipt: vi.fn(),
    acceptProcurementReceipt: vi.fn(),
    registerProcurementReturn: vi.fn(),
    getProcurementLedger: vi.fn(),
  };
});

const project: api.Project = {
  id: "p1",
  code: "A1",
  name: "示例项目",
  status: "active",
  start_date: null,
  end_date: null,
  description: null,
};

const supplier: api.Supplier = {
  id: "sup1",
  project_id: "p1",
  name: "华东钢材有限公司",
  credit_code: "91310000XXXXXXXX1A",
  contact: "李经理",
  phone: "13800000000",
  address: "上海市",
  category: "钢材",
  note: "",
  status: "active",
  created_at: "2026-03-01T00:00:00Z",
  updated_at: "2026-03-01T00:00:00Z",
};

const disabledSupplier: api.Supplier = {
  ...supplier,
  id: "sup2",
  name: "停用供应商",
  credit_code: "",
  status: "disabled",
};

const requestLine: api.RequestLine = {
  id: "rl1",
  line_no: 1,
  name: "螺纹钢",
  specification: "HRB400 Φ20",
  unit: "吨",
  quantity: "100.000",
  required_on: "2026-04-01",
  technical_requirement: "符合国标",
  note: "",
};

const approvedRequest: api.PurchaseRequest = {
  id: "req1",
  project_id: "p1",
  code: "PR-20260301-0001",
  title: "主体结构钢材",
  applicant: "张三",
  requested_on: "2026-03-01",
  remark: "",
  lines: [requestLine],
  status: "approved",
  status_events: [{ action: "approve", status: "approved", at: "2026-03-01T10:00:00Z" }],
  reference_amount: "50000.00",
  created_at: "2026-03-01T00:00:00Z",
  updated_at: "2026-03-01T00:00:00Z",
};

const draftRequest: api.PurchaseRequest = {
  ...approvedRequest,
  id: "req2",
  code: "PR-20260302-0001",
  title: "临时周转材料",
  status: "draft",
  status_events: [],
  reference_amount: null,
};

const inquiry: api.Inquiry = {
  id: "inq1",
  project_id: "p1",
  code: "RFQ-PR-20260301-0001-01",
  request_id: "req1",
  request_code: approvedRequest.code,
  request_title: approvedRequest.title,
  title: "钢材询价",
  deadline: "2026-03-10",
  remark: "",
  supplier_ids: ["sup1"],
  supplier_names: [supplier.name],
  status: "closed",
  status_events: [],
  created_at: "2026-03-02T00:00:00Z",
  updated_at: "2026-03-05T00:00:00Z",
};

const quoteLine: api.QuoteLine = {
  id: "ql1",
  line_no: 1,
  request_line_id: "rl1",
  name: "螺纹钢",
  specification: "HRB400 Φ20",
  unit: "吨",
  quantity: "100.000",
  unit_price: "500.00",
  tax_rate: "13",
  amount: "50000.00",
  delivery_days: 7,
  valid_until: "2026-04-30",
  note: "",
};

const quote: api.Quote = {
  id: "q1",
  project_id: "p1",
  inquiry_id: "inq1",
  supplier_id: "sup1",
  supplier_name: supplier.name,
  revision: 2,
  total_amount: "50000.00",
  delivery_days: 7,
  valid_until: "2026-04-30",
  remark: "",
  lines: [quoteLine],
  status: "revised",
  revisions: [
    {
      revision: 1,
      total_amount: "52000.00",
      lines: [],
      remark: "",
      revised_at: "2026-03-04T00:00:00Z",
    },
  ],
  submitted_at: "2026-03-03T00:00:00Z",
  created_at: "2026-03-03T00:00:00Z",
  updated_at: "2026-03-04T00:00:00Z",
};

const inquiryDetail: api.InquiryDetail = {
  ...inquiry,
  request: approvedRequest,
  quotes: [quote],
};

const orderLine: api.OrderLine = {
  id: "ol1",
  line_no: 1,
  request_line_id: "rl1",
  request_line_no: 1,
  name: "螺纹钢",
  specification: "HRB400 Φ20",
  unit: "吨",
  quantity: "100.000",
  unit_price: "500.00",
  tax_rate: "13",
  amount: "50000.00",
  delivery_days: 7,
  received_quantity: "60.000",
  accepted_quantity: "55.000",
  rejected_quantity: "5.000",
  pending_quantity: "45.000",
};

const order: api.PurchaseOrder = {
  id: "po1",
  project_id: "p1",
  code: "PO-20260305-0001",
  request_id: "req1",
  request_code: approvedRequest.code,
  quote_id: "q1",
  quote_revision: 2,
  inquiry_id: "inq1",
  inquiry_code: inquiry.code,
  supplier_id: "sup1",
  supplier_name: supplier.name,
  order_date: "2026-03-05",
  expected_delivery_date: "2026-03-15",
  total_amount: "50000.00",
  lines: [orderLine],
  remark: "",
  status: "issued",
  status_events: [{ action: "issue", status: "issued", at: "2026-03-05T09:00:00Z" }],
  history: [],
  received_quantity: "60.000",
  accepted_quantity: "55.000",
  rejected_quantity: "5.000",
  pending_quantity: "45.000",
  created_at: "2026-03-05T00:00:00Z",
  updated_at: "2026-03-06T00:00:00Z",
};

const receiptLine: api.ReceiptLine = {
  order_line_id: "ol1",
  line_no: 1,
  name: "螺纹钢",
  unit: "吨",
  received_quantity: "60.000",
  accepted_quantity: "55.000",
  rejected_quantity: "5.000",
  note: "",
};

const receipt: api.Receipt = {
  id: "rc1",
  project_id: "p1",
  order_id: "po1",
  order_code: order.code,
  batch_no: 1,
  received_on: "2026-03-08",
  delivery_no: "DN-001",
  supplier_id: "sup1",
  supplier_name: supplier.name,
  remark: "",
  lines: [receiptLine],
  status: "accepted",
  acceptances: [
    {
      id: "ac1",
      accepted_on: "2026-03-09",
      result: "partial",
      remark: "外观检查",
      lines: [],
      accepted_at: "2026-03-09T00:00:00Z",
    },
  ],
  returns: [],
  created_at: "2026-03-08T00:00:00Z",
  updated_at: "2026-03-09T00:00:00Z",
};

const pendingReceipt: api.Receipt = {
  ...receipt,
  id: "rc2",
  batch_no: 2,
  received_on: "2026-03-10",
  delivery_no: "DN-002",
  status: "pending",
  lines: [
    {
      ...receiptLine,
      received_quantity: "20.000",
      accepted_quantity: "0.000",
      rejected_quantity: "0.000",
    },
  ],
  acceptances: [],
  updated_at: "2026-03-10T00:00:00Z",
};

const orderDetail: api.OrderDetail = {
  ...order,
  request: approvedRequest,
  quote,
  receipts: [receipt],
  can_confirm_received: false,
  pending_reason: "仍有 45 吨未到货",
};

const ledger: api.ProcurementLedger = {
  project_id: "p1",
  date_from: null,
  date_to: null,
  order_status: null,
  supplier_id: null,
  totals: {
    order_total: "50000.00",
    issued_order_total: "50000.00",
    received_order_total: "0.00",
    ordered_quantity: "100.000",
    accepted_quantity: "55.000",
    pending_quantity: "45.000",
    rejected_quantity: "5.000",
    receipt_count: 1,
    request_count: 2,
    inquiry_count: 1,
    order_count: 1,
  },
  orders: [
    {
      order_id: "po1",
      code: order.code,
      supplier_id: "sup1",
      supplier_name: supplier.name,
      request_code: approvedRequest.code,
      order_date: "2026-03-05",
      expected_delivery_date: "2026-03-15",
      status: "issued",
      total_amount: "50000.00",
      ordered_quantity: "100.000",
      accepted_quantity: "55.000",
      pending_quantity: "45.000",
      rejected_quantity: "5.000",
    },
  ],
  suppliers: [
    {
      supplier_id: "sup1",
      supplier_name: supplier.name,
      order_count: 1,
      order_total: "50000.00",
      issued_order_total: "50000.00",
      accepted_quantity: "55.000",
      rejected_quantity: "5.000",
      pending_quantity: "45.000",
    },
  ],
  requests: [approvedRequest],
  inquiries: [inquiry],
  receipts: [receipt],
  rule: "订单总额为采购订单金额合计，不含报价与成本口径。",
  cost_boundary: "采购订单金额不会自动计入成本模块的已确认支出。",
};

const comparison: api.Comparison = {
  inquiry_id: "inq1",
  inquiry_code: inquiry.code,
  request_id: "req1",
  rows: [
    {
      request_line_id: "rl1",
      line_no: 1,
      name: "螺纹钢",
      specification: "HRB400 Φ20",
      unit: "吨",
      quantity: "100.000",
      suppliers: [
        {
          quote_id: "q1",
          supplier_id: "sup1",
          supplier_name: supplier.name,
          quoted: "true",
          unit: "吨",
          unit_price: "500.00",
          quantity: "100.000",
          amount: "50000.00",
          delivery_days: "7",
          valid_until: "2026-04-30",
        },
      ],
    },
  ],
  quotes: [
    {
      quote_id: "q1",
      supplier_id: "sup1",
      supplier_name: supplier.name,
      status: "revised",
      revision: 2,
      total_amount: "50000.00",
      delivery_days: 7,
      valid_until: "2026-04-30",
      priced_lines: 1,
    },
  ],
  lowest_total_quote_id: "q1",
  rule: "系统只给出比较结果，不自动认定最低价中标。",
};

function defaultMocks() {
  vi.mocked(api.listProjects).mockResolvedValue({ data: [project] });
  vi.mocked(api.listProcurementSuppliers).mockResolvedValue({ data: [supplier, disabledSupplier] });
  vi.mocked(api.createProcurementSupplier).mockResolvedValue(supplier);
  vi.mocked(api.updateProcurementSupplier).mockResolvedValue(supplier);
  vi.mocked(api.setProcurementSupplierStatus).mockResolvedValue(disabledSupplier);
  vi.mocked(api.listProcurementRequests).mockResolvedValue({ data: [approvedRequest, draftRequest] });
  vi.mocked(api.createProcurementRequest).mockResolvedValue(draftRequest);
  vi.mocked(api.updateProcurementRequest).mockResolvedValue(draftRequest);
  vi.mocked(api.changeProcurementRequestStatus).mockResolvedValue({
    ...draftRequest,
    status: "submitted",
  });
  vi.mocked(api.listProcurementInquiries).mockResolvedValue({ data: [inquiry] });
  vi.mocked(api.createProcurementInquiry).mockResolvedValue(inquiry);
  vi.mocked(api.getProcurementInquiry).mockResolvedValue({ data: inquiryDetail });
  vi.mocked(api.changeProcurementInquiryStatus).mockResolvedValue(inquiry);
  vi.mocked(api.submitProcurementQuote).mockResolvedValue(quote);
  vi.mocked(api.getProcurementComparison).mockResolvedValue({ data: comparison });
  vi.mocked(api.listProcurementOrders).mockResolvedValue({ data: [order] });
  vi.mocked(api.createProcurementOrder).mockResolvedValue(order);
  vi.mocked(api.getProcurementOrder).mockResolvedValue({ data: orderDetail });
  vi.mocked(api.updateProcurementOrder).mockResolvedValue(order);
  vi.mocked(api.changeProcurementOrderStatus).mockResolvedValue(order);
  vi.mocked(api.listProcurementReceipts).mockResolvedValue({ data: [receipt, pendingReceipt] });
  vi.mocked(api.registerProcurementReceipt).mockResolvedValue(receipt);
  vi.mocked(api.acceptProcurementReceipt).mockResolvedValue(receipt);
  vi.mocked(api.registerProcurementReturn).mockResolvedValue(receipt);
  vi.mocked(api.getProcurementLedger).mockResolvedValue({ data: ledger });
}

beforeEach(() => {
  vi.clearAllMocks();
  defaultMocks();
});

async function renderWorkspace() {
  render(<ProcurementWorkspace />);
  const overview = await screen.findByRole("region", { name: "采购总览" });
  await within(overview).findAllByText("50,000.00");
  return overview;
}

describe("采购工作区", () => {
  it("加载采购总览并提示内存数据", async () => {
    const overview = await renderWorkspace();
    expect(within(overview).getByText("待到货数量")).toBeInTheDocument();
    expect(within(overview).getByText("55 / 100")).toBeInTheDocument();
    expect(within(overview).getByText(/不合格数量 5/)).toBeInTheDocument();
    expect(within(overview).getByText(/不会自动计入成本模块的已确认支出/)).toBeInTheDocument();
    expect(screen.getAllByRole("note")[0]).toHaveTextContent("服务重启后全部丢失");
    expect(api.getProcurementLedger).toHaveBeenCalledWith("p1");
    expect(api.listProjects).toHaveBeenCalledWith({ page: 1, limit: 100 });
  });

  it("维护供应商：必填校验、重复校验失败提示与停用确认", async () => {
    await renderWorkspace();
    const section = await screen.findByRole("region", { name: "供应商管理" });
    expect(await within(section).findByText(disabledSupplier.name)).toBeInTheDocument();

    fireEvent.click(within(section).getByRole("button", { name: "新增供应商" }));
    const form = within(section).getByRole("form", { name: "供应商表单" });
    fireEvent.submit(form);
    expect(await within(section).findByText("请填写供应商名称")).toBeInTheDocument();
    expect(api.createProcurementSupplier).not.toHaveBeenCalled();

    vi.mocked(api.createProcurementSupplier).mockRejectedValueOnce(
      new api.ApiClientError(409, "supplier_duplicated", "供应商名称已存在", "req-1"),
    );
    fireEvent.change(within(form).getByLabelText("供应商名称"), {
      target: { value: supplier.name },
    });
    fireEvent.submit(form);
    expect(await screen.findByText(/操作失败：.*供应商名称已存在/)).toBeInTheDocument();
    expect(api.createProcurementSupplier).toHaveBeenCalledWith(
      "p1",
      expect.objectContaining({ name: supplier.name }),
    );

    fireEvent.click(within(section).getAllByRole("button", { name: "停用" })[0]);
    const dialog = await screen.findByTestId("confirm-dialog");
    fireEvent.click(within(dialog).getByRole("button", { name: /停用/ }));
    await waitFor(() =>
      expect(api.setProcurementSupplierStatus).toHaveBeenCalledWith("p1", "sup1", "disable"),
    );
  });

  it("创建采购申请并校验明细数量", async () => {
    await renderWorkspace();
    const section = await screen.findByRole("region", { name: "采购申请" });
    fireEvent.click(within(section).getByRole("button", { name: "新建采购申请" }));
    const form = within(section).getByRole("form", { name: "采购申请表单" });
    fireEvent.change(within(form).getByLabelText("申请标题"), { target: { value: "脚手架租赁" } });
    fireEvent.change(within(form).getByLabelText("明细1名称"), { target: { value: "钢管" } });
    fireEvent.change(within(form).getByLabelText("明细1单位"), { target: { value: "根" } });
    fireEvent.change(within(form).getByLabelText("明细1数量"), { target: { value: "0" } });
    fireEvent.submit(form);
    expect(await within(section).findByText(/数量必须大于 0/)).toBeInTheDocument();
    expect(api.createProcurementRequest).not.toHaveBeenCalled();

    fireEvent.change(within(form).getByLabelText("明细1数量"), { target: { value: "120.5" } });
    fireEvent.submit(form);
    await waitFor(() => expect(api.createProcurementRequest).toHaveBeenCalledTimes(1));
    expect(api.createProcurementRequest).toHaveBeenCalledWith(
      "p1",
      expect.objectContaining({
        title: "脚手架租赁",
        lines: [expect.objectContaining({ name: "钢管", unit: "根", quantity: "120.5" })],
      }),
    );
  });

  it("采购申请状态流转需确认后提交", async () => {
    await renderWorkspace();
    const section = await screen.findByRole("region", { name: "采购申请" });
    fireEvent.click((await within(section).findAllByRole("button", { name: "提交申请" }))[0]);
    const dialog = await screen.findByTestId("confirm-dialog");
    fireEvent.change(screen.getByLabelText("状态操作说明"), { target: { value: "紧急采购" } });
    fireEvent.click(within(dialog).getByRole("button", { name: /提交申请/ }));
    await waitFor(() =>
      expect(api.changeProcurementRequestStatus).toHaveBeenCalledWith("p1", "req2", {
        action: "submit",
        comment: "紧急采购",
      }),
    );
    expect(await screen.findByText(/PR-20260302-0001 已执行：提交申请/)).toBeInTheDocument();
  });

  it("录入报价并展示修订历史", async () => {
    await renderWorkspace();
    const section = await screen.findByRole("region", { name: "询价管理" });
    vi.mocked(api.getProcurementInquiry).mockResolvedValue({
      data: { ...inquiryDetail, status: "open" },
    });
    fireEvent.click((await within(section).findAllByRole("button", { name: "报价" }))[0]);
    expect(await within(section).findByText(/版本 1 · 总额\s*52,000.00/)).toBeInTheDocument();

    fireEvent.click(within(section).getAllByRole("button", { name: "修订报价" })[0]);
    const form = await within(section).findByRole("form", { name: "报价表单" });
    fireEvent.change(within(form).getByLabelText("第1行单价"), { target: { value: "1.234" } });
    fireEvent.submit(form);
    expect(await within(section).findByText(/单价必须为非负数字，最多两位小数/)).toBeInTheDocument();
    expect(api.submitProcurementQuote).not.toHaveBeenCalled();

    fireEvent.change(within(form).getByLabelText("第1行单价"), { target: { value: "495.50" } });
    fireEvent.submit(form);
    await waitFor(() => expect(api.submitProcurementQuote).toHaveBeenCalledTimes(1));
    expect(api.submitProcurementQuote).toHaveBeenCalledWith(
      "p1",
      "inq1",
      "sup1",
      expect.objectContaining({
        lines: [expect.objectContaining({ request_line_id: "rl1", unit_price: "495.50" })],
      }),
    );
  });

  it("多供应商比价按明细对照并标注最低价仅为参考", async () => {
    await renderWorkspace();
    const section = await screen.findByRole("region", { name: "询价管理" });
    fireEvent.click((await within(section).findAllByRole("button", { name: "报价比较" }))[0]);
    const panel = await screen.findByRole("region", { name: "报价比较" });
    expect(await within(panel).findByText("（最低总价，仅供参考）")).toBeInTheDocument();
    expect(within(panel).getByText(/单价 500.00 \/ 吨/)).toBeInTheDocument();
    expect(within(panel).getByRole("note")).toHaveTextContent("不自动认定最低价中标");
    expect(api.getProcurementComparison).toHaveBeenCalledWith("p1", "inq1");
  });

  it("创建采购订单并展示来源追溯与状态", async () => {
    await renderWorkspace();
    const section = await screen.findByRole("region", { name: "采购订单" });
    const table = await within(section).findByRole("table", { name: "采购订单列表" });
    expect(within(table).getByText(order.code)).toBeInTheDocument();
    expect(within(table).getByText("已发出")).toBeInTheDocument();

    fireEvent.click(within(section).getByRole("button", { name: "新建采购订单" }));
    const form = await within(section).findByRole("form", { name: "采购订单表单" });
    fireEvent.submit(form);
    expect(await within(section).findByText(/请选择来源报价/)).toBeInTheDocument();
    expect(api.createProcurementOrder).not.toHaveBeenCalled();

    const quoteSelect = within(form).getByLabelText("来源报价");
    await waitFor(() =>
      expect(
        within(quoteSelect).getByRole("option", { name: /华东钢材有限公司 · 总额 50,000.00/ }),
      ).toBeInTheDocument(),
    );
    fireEvent.change(quoteSelect, { target: { value: "q1" } });
    fireEvent.submit(form);
    await waitFor(() => expect(api.createProcurementOrder).toHaveBeenCalledTimes(1));
    expect(api.createProcurementOrder).toHaveBeenCalledWith(
      "p1",
      expect.objectContaining({ request_id: "req1", quote_id: "q1" }),
    );

    fireEvent.click(within(table).getByRole("button", { name: "详情" }));
    expect(await within(section).findByText("来源询价")).toBeInTheDocument();
    expect(within(section).getByText(inquiry.code)).toBeInTheDocument();
    expect(within(section).getByText("版本 2 · 报价总额 50,000.00")).toBeInTheDocument();
  });

  it("到货登记与验收分离：只登记数量、覆盖全部明细、失败保留表单", async () => {
    await renderWorkspace();
    const section = await screen.findByRole("region", { name: "到货与验收" });
    fireEvent.change(within(section).getByLabelText("到货订单"), { target: { value: "po1" } });
    const progress = await within(section).findByRole("table", { name: "订单到货进度" });
    const row = within(progress).getByText("螺纹钢").closest("tr") as HTMLElement;
    expect(within(row).getByText("100")).toBeInTheDocument();
    expect(within(row).getByText("60")).toBeInTheDocument();
    expect(within(row).getByText("55")).toBeInTheDocument();
    expect(within(row).getByText("45")).toBeInTheDocument();

    fireEvent.click(within(section).getByRole("button", { name: "登记到货" }));
    const form = await within(section).findByRole("form", { name: "到货登记表单" });
    expect(within(form).queryByLabelText("到货第1行合格数量")).toBeNull();
    expect(within(form).queryByLabelText("到货第1行不合格数量")).toBeNull();
    fireEvent.change(within(form).getByLabelText("到货第1行数量"), { target: { value: "20" } });
    fireEvent.submit(form);
    await waitFor(() => expect(api.registerProcurementReceipt).toHaveBeenCalledTimes(1));
    expect(api.registerProcurementReceipt).toHaveBeenCalledWith(
      "p1",
      "po1",
      expect.objectContaining({
        lines: [expect.objectContaining({ order_line_id: "ol1", received_quantity: "20" })],
      }),
    );
    const registerPayload = vi.mocked(api.registerProcurementReceipt).mock.calls[0][2];
    expect(registerPayload.lines[0]).not.toHaveProperty("accepted_quantity");
    expect(registerPayload.lines[0]).not.toHaveProperty("rejected_quantity");
    expect(
      await within(section).findByText(/已登记待验收批次 1/),
    ).toBeInTheDocument();

    const receipts = within(section).getByRole("table", { name: "到货批次列表" });
    expect(within(receipts).getByText("第 2 批")).toBeInTheDocument();
    const pendingRow = within(receipts).getByText("第 2 批").closest("tr") as HTMLElement;
    fireEvent.click(within(pendingRow).getByRole("button", { name: "登记验收" }));
    const acceptForm = await within(section).findByRole("form", { name: "验收表单" });
    expect(within(acceptForm).getByText("20")).toBeInTheDocument();

    fireEvent.change(within(acceptForm).getByLabelText("验收第1行合格数量"), {
      target: { value: "15" },
    });
    fireEvent.submit(acceptForm);
    expect(
      await within(section).findByText(/合计必须等于待验收 20\.000/),
    ).toBeInTheDocument();
    expect(api.acceptProcurementReceipt).not.toHaveBeenCalled();

    vi.mocked(api.acceptProcurementReceipt).mockRejectedValueOnce(
      new api.ApiClientError(422, "BUSINESS_RULE", "验收失败", "req-1"),
    );
    fireEvent.change(within(acceptForm).getByLabelText("验收第1行不合格数量"), {
      target: { value: "5" },
    });
    fireEvent.submit(acceptForm);
    await waitFor(() => expect(api.acceptProcurementReceipt).toHaveBeenCalledTimes(1));
    expect(within(section).getByText("验收失败，请检查数量后重试")).toBeInTheDocument();
    expect(within(section).getByRole("form", { name: "验收表单" })).toBeInTheDocument();
    expect(
      within(section).getByLabelText("验收第1行合格数量"),
    ).toHaveValue("15");
    expect(
      within(section).getByLabelText("验收第1行不合格数量"),
    ).toHaveValue("5");

    fireEvent.submit(within(section).getByRole("form", { name: "验收表单" }));
    await waitFor(() => expect(api.acceptProcurementReceipt).toHaveBeenCalledTimes(2));
    expect(api.acceptProcurementReceipt).toHaveBeenLastCalledWith(
      "p1",
      "rc2",
      expect.objectContaining({
        lines: [
          expect.objectContaining({
            order_line_id: "ol1",
            accepted_quantity: "15",
            rejected_quantity: "5",
          }),
        ],
      }),
    );
    expect(await within(section).findByText(/批次 1 验收结果/)).toBeInTheDocument();

    const firstRow = within(receipts).getByText("第 1 批").closest("tr") as HTMLElement;
    fireEvent.click(within(firstRow).getByRole("button", { name: "登记退货" }));
    const returnForm = await within(section).findByRole("form", { name: "退货表单" });
    fireEvent.change(within(returnForm).getByLabelText("退货第1行数量"), { target: { value: "2" } });
    fireEvent.submit(returnForm);
    await waitFor(() =>
      expect(api.registerProcurementReturn).toHaveBeenCalledWith(
        "p1",
        "rc1",
        expect.objectContaining({ lines: [expect.objectContaining({ quantity: "2" })] }),
      ),
    );
  });

  it("采购台账按供应商与状态筛选并展示后端统计", async () => {
    await renderWorkspace();
    const section = await screen.findByRole("region", { name: "采购台账" });
    expect(await within(section).findByText(`统计口径：${ledger.rule}`)).toBeInTheDocument();
    expect(within(section).getByText("已发出订单金额")).toBeInTheDocument();

    fireEvent.change(within(section).getByLabelText("台账供应商筛选"), {
      target: { value: "sup1" },
    });
    fireEvent.change(within(section).getByLabelText("台账订单状态筛选"), {
      target: { value: "issued" },
    });
    fireEvent.click(within(section).getByRole("button", { name: "应用筛选" }));
    await waitFor(() =>
      expect(api.getProcurementLedger).toHaveBeenLastCalledWith("p1", {
        supplier_id: "sup1",
        status: "issued",
      }),
    );

    fireEvent.click(within(section).getByRole("button", { name: "供应商维度" }));
    const supplierTable = await within(section).findByRole("table", { name: "供应商维度台账" });
    expect(within(supplierTable).getAllByText(supplier.name).length).toBeGreaterThan(0);
  });

  it("空状态提示", async () => {
    vi.mocked(api.listProcurementSuppliers).mockResolvedValue({ data: [] });
    vi.mocked(api.listProcurementOrders).mockResolvedValue({ data: [] });
    vi.mocked(api.listProcurementReceipts).mockResolvedValue({ data: [] });
    render(<ProcurementWorkspace />);
    const section = await screen.findByRole("region", { name: "供应商管理" });
    expect(await within(section).findByText("暂无供应商")).toBeInTheDocument();
    const orders = await screen.findByRole("region", { name: "采购订单" });
    expect(await within(orders).findByText("暂无采购订单")).toBeInTheDocument();
  });

  it("API 失败展示错误并可重试", async () => {
    vi.mocked(api.listProcurementOrders).mockRejectedValueOnce(
      new api.ApiClientError(503, "unavailable", "服务暂时不可用", "req-2"),
    );
    render(<ProcurementWorkspace />);
    expect(await screen.findByText(/采购数据加载失败：.*服务暂时不可用/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "重试" }));
    expect(await screen.findByRole("region", { name: "采购总览" })).toBeInTheDocument();
    await waitFor(() => expect(api.listProcurementOrders).toHaveBeenCalledTimes(2));
  });

  it("项目切换后重新拉取采购数据", async () => {
    const otherProject: api.Project = { ...project, id: "p2", code: "A2", name: "第二项目" };
    vi.mocked(api.listProjects).mockResolvedValue({ data: [project, otherProject] });
    await renderWorkspace();
    fireEvent.change(screen.getByLabelText("选择项目"), { target: { value: "p2" } });
    await waitFor(() => expect(api.listProcurementSuppliers).toHaveBeenCalledWith("p2"));
    await waitFor(() => expect(api.listProcurementRequests).toHaveBeenLastCalledWith("p2"));
  });
});
