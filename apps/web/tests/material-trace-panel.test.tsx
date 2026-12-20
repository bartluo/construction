import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import {
  ReceiptUsageDestinationsPanel,
  SiteLogMaterialTracePanel,
} from "@/app/(app)/site-logs/material-trace-panel";

const PROJECT = "proj-1";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function movement(overrides: Record<string, unknown> = {}) {
  return {
    movement_id: "mv-1",
    material_id: "mat-1",
    material_code: "MAT-0001",
    material_name: "钢筋",
    warehouse_id: "wh-1",
    warehouse_code: "WH-1",
    warehouse_name: "一号库",
    direction: "out",
    quantity: "8.000",
    date: "2026-02-05",
    document_type: "issue",
    document_id: "issue-1",
    document_code: "ISS-0001",
    reference_document_type: "requisition",
    reference_document_id: "req-1",
    reference_document_code: "RQ-0001",
    ...overrides,
  };
}

function usage(overrides: Record<string, unknown> = {}) {
  return {
    usage_record_id: "use-1",
    material_id: "mat-1",
    material_code: "MAT-0001",
    material_name: "钢筋",
    specification: "HRB400",
    unit: "吨",
    usage_location: "A区",
    wbs_task_id: "task-1",
    used_quantity: "8.00",
    issued_quantity: "8.000",
    difference_quantity: "0.000",
    traceable: false,
    untraceable_reason: "领料出库流水未关联材料入库单",
    links: [
      {
        link_id: "link-1",
        usage_record_id: "use-1",
        movement_id: "mv-1",
        material_id: "mat-1",
        material_code: "MAT-0001",
        material_name: "钢筋",
        warehouse_id: "wh-1",
        warehouse_name: "一号库",
        linked_quantity: "8.000",
        movement: movement(),
        receipt: null,
        procurement: {
          available: false,
          order_id: "",
          order_code: "",
          supplier_name: "",
          procurement_receipt_id: "",
          batch_no: 0,
          received_on: "",
          acceptances: [],
          message: "无显式入库关联",
        },
        allocated_quantity: "0.000",
        unallocated_quantity: "8.000",
        allocation_status: "unallocated",
        sources: [],
        traceable: false,
        untraceable_reason: "领料出库流水未关联材料入库单",
      },
    ],
    ...overrides,
  };
}

function siteLogTrace(overrides: Record<string, unknown> = {}) {
  return {
    site_log_id: "log-1",
    log_no: "LOG-0001",
    log_date: "2026-02-05",
    status: "submitted",
    title: "主体施工",
    construction_location: "A区",
    wbs_tasks: [{ id: "task-1", code: "W01", name: "钢筋绑扎" }],
    usages: [usage()],
    traceable: false,
    untraceable_reason: "存在未建立出库关联或来源不可核实的物料使用记录",
    ...overrides,
  };
}

function receiptBrief() {
  return {
    receipt_id: "rc-9",
    code: "RC-0009",
    warehouse_id: "wh-1",
    warehouse_name: "一号库",
    date: "2026-02-01",
    supplier: "供应商甲",
    status: "confirmed",
    reversed: false,
    reversal_code: null,
    quantity: "10.000",
  };
}

function procurementSource() {
  return {
    available: true,
    order_id: "order-9",
    order_code: "PO-0009",
    supplier_name: "供应商甲",
    procurement_receipt_id: "pr-9",
    batch_no: 1,
    received_on: "2026-02-01",
    acceptances: [{ link_id: "acc-1" }],
    message: "",
  };
}

function allocationSource(overrides: Record<string, unknown> = {}) {
  return {
    allocation_id: "al-1",
    outbound_movement_id: "mv-1",
    inbound_movement_id: "mv-in-1",
    receipt_id: "rc-9",
    material_id: "mat-1",
    material_code: "MAT-0001",
    material_name: "钢筋",
    warehouse_id: "wh-1",
    warehouse_name: "一号库",
    allocated_quantity: "8.000",
    status: "active",
    note: "",
    created_at: "2026-02-05T00:00:00Z",
    inbound_movement: movement({
      movement_id: "mv-in-1",
      direction: "in",
      document_type: "receipt",
      document_id: "rc-9",
      document_code: "RC-0009",
      quantity: "10.000",
      reference_document_type: null,
      reference_document_id: null,
      reference_document_code: null,
    }),
    receipt: receiptBrief(),
    procurement: procurementSource(),
    traceable: true,
    untraceable_reason: "",
    ...overrides,
  };
}

function destinations(overrides: Record<string, unknown> = {}) {
  return {
    receipt_id: "rc-1",
    code: "RC-0001",
    material_id: "mat-1",
    status: "confirmed",
    reversed: false,
    lines: [],
    unlinked_movement_count: 2,
    ...overrides,
  };
}

describe("施工日志材料来源追溯面板", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("加载中显示明确状态", () => {
    vi.stubGlobal("fetch", () => new Promise(() => {}));
    render(<SiteLogMaterialTracePanel projectId={PROJECT} siteLogId="log-1" />);
    expect(screen.getByRole("region", { name: "材料来源追溯" })).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("正在加载材料来源追溯");
  });

  it("请求路径携带项目与日志标识", async () => {
    const fetchMock = vi.fn((_input: RequestInfo | URL, _init?: RequestInit) =>
      Promise.resolve(jsonResponse({ data: siteLogTrace() })),
    );
    vi.stubGlobal("fetch", fetchMock);
    render(<SiteLogMaterialTracePanel projectId={PROJECT} siteLogId="log-1" />);
    await screen.findByText(/LOG-0001/);
    const url = String(fetchMock.mock.calls[0][0]);
    expect(url).toContain(`/api/v1/projects/${PROJECT}/material-trace/site-logs/log-1`);
  });

  it("展示施工日志与 WBS 任务信息", async () => {
    vi.stubGlobal("fetch", () => Promise.resolve(jsonResponse({ data: siteLogTrace() })));
    render(<SiteLogMaterialTracePanel projectId={PROJECT} siteLogId="log-1" />);
    expect(await screen.findByText("W01 钢筋绑扎")).toBeInTheDocument();
    expect(screen.getByText("施工部位：A区")).toBeInTheDocument();
  });

  it("分别展示登记数量与出库数量，不认定两者相等", async () => {
    vi.stubGlobal("fetch", () => Promise.resolve(jsonResponse({ data: siteLogTrace() })));
    render(<SiteLogMaterialTracePanel projectId={PROJECT} siteLogId="log-1" />);
    await screen.findByText("8.00 吨");
    expect(screen.getByText("8.000 吨")).toBeInTheDocument();
    expect(screen.getByText("登记使用数量")).toBeInTheDocument();
    expect(screen.getByText("已关联出库数量")).toBeInTheDocument();
  });

  it("数量差异显示差异值与不可核实提示", async () => {
    vi.stubGlobal(
      "fetch",
      () =>
        Promise.resolve(
          jsonResponse({
            data: siteLogTrace({
              usages: [usage({ used_quantity: "8.00", issued_quantity: "3.000", difference_quantity: "5.000" })],
            }),
          }),
        ),
    );
    render(<SiteLogMaterialTracePanel projectId={PROJECT} siteLogId="log-1" />);
    expect(await screen.findByText(/存在差异 5.000 吨/)).toBeInTheDocument();
    expect(screen.getByText(/系统不自动修正/)).toBeInTheDocument();
  });

  it("未登记使用数量时显示无法核对", async () => {
    vi.stubGlobal(
      "fetch",
      () =>
        Promise.resolve(
          jsonResponse({
            data: siteLogTrace({
              usages: [usage({ used_quantity: null, difference_quantity: null })],
            }),
          }),
        ),
    );
    render(<SiteLogMaterialTracePanel projectId={PROJECT} siteLogId="log-1" />);
    expect(await screen.findByText("未登记")).toBeInTheDocument();
    expect(screen.getByText("无法核对")).toBeInTheDocument();
  });

  it("展示出库单与领料单，并如实提示入库段不可追溯", async () => {
    vi.stubGlobal("fetch", () => Promise.resolve(jsonResponse({ data: siteLogTrace() })));
    render(<SiteLogMaterialTracePanel projectId={PROJECT} siteLogId="log-1" />);
    expect(await screen.findByText(/ISS-0001/)).toBeInTheDocument();
    expect(screen.getByText(/领料单 RQ-0001/)).toBeInTheDocument();
    expect(screen.getByText(/来源分配：该出库流水尚未登记任何入库来源分配/)).toBeInTheDocument();
    expect(screen.getByText(/不可核实：领料出库流水未关联材料入库单/)).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /材料入库单/ })).toBeNull();
  });

  it("显式来源分配成立时展示入库单与采购订单深链", async () => {
    const link = usage().links[0] as Record<string, unknown>;
    vi.stubGlobal(
      "fetch",
      () =>
        Promise.resolve(
          jsonResponse({
            data: siteLogTrace({
              traceable: true,
              untraceable_reason: "",
              usages: [
                usage({
                  traceable: true,
                  untraceable_reason: "",
                  links: [
                    {
                      ...link,
                      receipt: receiptBrief(),
                      procurement: procurementSource(),
                      allocated_quantity: "8.000",
                      unallocated_quantity: "0.000",
                      allocation_status: "full",
                      sources: [allocationSource()],
                      traceable: true,
                      untraceable_reason: "",
                    },
                  ],
                }),
              ],
            }),
          }),
        ),
    );
    render(<SiteLogMaterialTracePanel projectId={PROJECT} siteLogId="log-1" />);
    const receiptLink = await screen.findByRole("link", { name: "材料入库单 RC-0009" });
    expect(receiptLink).toHaveAttribute(
      "href",
      `/materials?projectId=${PROJECT}&receiptId=rc-9`,
    );
    const orderLink = screen.getByRole("link", { name: "采购订单 PO-0009" });
    expect(orderLink).toHaveAttribute("href", `/procurement?projectId=${PROJECT}&orderId=order-9`);
    expect(screen.getByText("全部分配入库来源")).toBeInTheDocument();
    expect(screen.getByText("来源有效")).toBeInTheDocument();
  });

  it("无物料使用记录时显示空状态", async () => {
    vi.stubGlobal(
      "fetch",
      () =>
        Promise.resolve(
          jsonResponse({ data: siteLogTrace({ usages: [], wbs_tasks: [], untraceable_reason: "" }) }),
        ),
    );
    render(<SiteLogMaterialTracePanel projectId={PROJECT} siteLogId="log-1" />);
    expect(await screen.findByText("该施工日志没有登记物料使用记录。")).toBeInTheDocument();
    expect(screen.getByText("该施工日志未关联 WBS 任务。")).toBeInTheDocument();
  });

  it("接口错误显示错误状态", async () => {
    vi.stubGlobal(
      "fetch",
      () =>
        Promise.resolve(
          jsonResponse({ error: { code: "NOT_FOUND", message: "日志不存在" }, request_id: "r1" }, 404),
        ),
    );
    render(<SiteLogMaterialTracePanel projectId={PROJECT} siteLogId="log-1" />);
    expect(await screen.findByRole("alert")).toHaveTextContent("材料来源追溯加载失败");
  });

  it("切换项目后丢弃旧项目的迟到响应", async () => {
    const resolvers: Array<(value: Response) => void> = [];
    vi.stubGlobal(
      "fetch",
      () => new Promise<Response>((resolve) => resolvers.push(resolve)),
    );
    const { rerender } = render(
      <SiteLogMaterialTracePanel projectId="proj-old" siteLogId="log-1" />,
    );
    rerender(<SiteLogMaterialTracePanel projectId="proj-new" siteLogId="log-1" />);
    await waitFor(() => expect(resolvers).toHaveLength(2));
    resolvers[1](jsonResponse({ data: siteLogTrace({ log_no: "LOG-NEW" }) }));
    expect(await screen.findByText(/LOG-NEW/)).toBeInTheDocument();
    resolvers[0](jsonResponse({ data: siteLogTrace({ log_no: "LOG-OLD" }) }));
    await waitFor(() => expect(screen.queryByText(/LOG-OLD/)).toBeNull());
  });
});

describe("材料入库单使用去向面板", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  /** 入库单详情面板同时查询「使用去向」与「出库去向」，这里按 URL 分流。 */
  function stubReceiptFetch(
    usageBody: unknown,
    summaryBody: unknown = {
      receipt_id: "rc-1",
      code: "RC-0001",
      reversed: false,
      inbound_movements: [],
      destinations: [],
      allocated_quantity: "0.000",
    },
    summaryStatus = 200,
  ) {
    const fetchMock = vi.fn((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/inventory-allocations/receipts/")) {
        return Promise.resolve(jsonResponse({ data: summaryBody }, summaryStatus));
      }
      return Promise.resolve(jsonResponse({ data: usageBody }));
    });
    vi.stubGlobal("fetch", fetchMock);
    return fetchMock;
  }

  it("加载中显示明确状态", () => {
    vi.stubGlobal("fetch", () => new Promise(() => {}));
    render(<ReceiptUsageDestinationsPanel projectId={PROJECT} receiptId="rc-1" />);
    expect(screen.getAllByRole("status")[0]).toHaveTextContent("正在加载使用去向");
  });

  it("无使用去向时明确说明入库不等于消耗", async () => {
    stubReceiptFetch(destinations());
    render(<ReceiptUsageDestinationsPanel projectId={PROJECT} receiptId="rc-1" />);
    expect(await screen.findByText(/不能视为已被消耗/)).toBeInTheDocument();
    expect(screen.getByText(/另有 2 条入库流水未关联任何使用记录/)).toBeInTheDocument();
  });

  it("展示使用去向并可跳回施工日志", async () => {
    stubReceiptFetch(
      destinations({
        lines: [
          {
            movement_id: "mv-1",
            movement_document_type: "issue",
            movement_document_code: "ISS-0001",
            quantity: "8.000",
            usage_record_id: "use-1",
            site_log_id: "log-1",
            log_no: "LOG-0001",
            log_date: "2026-02-05",
            wbs_task_id: "task-1",
            used_quantity: "8.00",
            link_id: "link-1",
            linked_quantity: "8.000",
          },
        ],
        unlinked_movement_count: 0,
      }),
    );
    render(<ReceiptUsageDestinationsPanel projectId={PROJECT} receiptId="rc-1" />);
    const link = await screen.findByRole("link", { name: "施工日志 LOG-0001" });
    expect(link).toHaveAttribute("href", `/site-logs?projectId=${PROJECT}&logId=log-1`);
    expect(screen.getByText(/出库 ISS-0001/)).toBeInTheDocument();
  });

  it("已冲销入库单显示冲销标记", async () => {
    stubReceiptFetch(destinations({ reversed: true }));
    render(<ReceiptUsageDestinationsPanel projectId={PROJECT} receiptId="rc-1" />);
    expect(await screen.findByText("已冲销")).toBeInTheDocument();
  });

  it("接口错误显示错误状态", async () => {
    vi.stubGlobal(
      "fetch",
      () =>
        Promise.resolve(
          jsonResponse({ error: { code: "NOT_FOUND", message: "入库单不存在" }, request_id: "r2" }, 404),
        ),
    );
    render(<ReceiptUsageDestinationsPanel projectId={PROJECT} receiptId="rc-1" />);
    expect(await screen.findByRole("alert")).toHaveTextContent("使用去向加载失败");
  });

  it("切换入库单后丢弃旧单据的迟到响应", async () => {
    const usageResolvers: Array<(value: Response) => void> = [];
    vi.stubGlobal("fetch", (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/inventory-allocations/receipts/")) {
        return Promise.resolve(
          jsonResponse({
            data: {
              receipt_id: "rc",
              code: "RC",
              reversed: false,
              inbound_movements: [],
              destinations: [],
              allocated_quantity: "0.000",
            },
          }),
        );
      }
      return new Promise<Response>((resolve) => usageResolvers.push(resolve));
    });
    const { rerender } = render(<ReceiptUsageDestinationsPanel projectId={PROJECT} receiptId="rc-1" />);
    rerender(<ReceiptUsageDestinationsPanel projectId={PROJECT} receiptId="rc-2" />);
    await waitFor(() => expect(usageResolvers).toHaveLength(2));
    usageResolvers[1](jsonResponse({ data: destinations({ code: "RC-NEW" }) }));
    expect(await screen.findByText(/RC-NEW/)).toBeInTheDocument();
    usageResolvers[0](jsonResponse({ data: destinations({ code: "RC-OLD" }) }));
    await waitFor(() => expect(screen.queryByText(/RC-OLD/)).toBeNull());
  });
});
