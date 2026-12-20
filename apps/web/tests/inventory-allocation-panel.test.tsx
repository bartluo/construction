import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import {
  OutboundSourceAllocationPanel,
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
    movement_id: "mv-out-1",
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

function receiptBrief(overrides: Record<string, unknown> = {}) {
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
    ...overrides,
  };
}

function procurement(overrides: Record<string, unknown> = {}) {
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
    ...overrides,
  };
}

function candidate(overrides: Record<string, unknown> = {}) {
  return {
    movement_id: "mv-in-1",
    document_code: "RC-0009",
    material_id: "mat-1",
    material_code: "MAT-0001",
    material_name: "钢筋",
    warehouse_id: "wh-1",
    warehouse_name: "一号库",
    date: "2026-02-01",
    quantity: "10.000",
    allocated_quantity: "0.000",
    remaining_quantity: "10.000",
    receipt_id: "rc-9",
    receipt_code: "RC-0009",
    receipt_status: "confirmed",
    status: "allocatable",
    invalid_reason: "",
    ...overrides,
  };
}

function allocation(overrides: Record<string, unknown> = {}) {
  return {
    id: "al-1",
    outbound_movement_id: "mv-out-1",
    inbound_movement_id: "mv-in-1",
    receipt_id: "rc-9",
    material_id: "mat-1",
    material_code: "MAT-0001",
    material_name: "钢筋",
    warehouse_id: "wh-1",
    warehouse_name: "一号库",
    allocated_quantity: "5.000",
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
    procurement: procurement(),
    traceable: true,
    untraceable_reason: "",
    ...overrides,
  };
}

function totals(overrides: Record<string, unknown> = {}) {
  const allocated = (overrides.allocated_quantity as string | undefined) ?? "0.000";
  return {
    total_quantity: "8.000",
    allocated_quantity: allocated,
    valid_allocated_quantity: allocated,
    invalid_allocated_quantity: "0.000",
    remaining_quantity: "8.000",
    allocation_count: 0,
    status: "unallocated",
    ...overrides,
  };
}

function outboundSources(overrides: Record<string, unknown> = {}) {
  return {
    outbound_movement: movement(),
    totals: totals(),
    allocations: [],
    candidates: [candidate()],
    ...overrides,
  };
}

function stubFetch(handler: (url: string, init?: RequestInit) => Response | Promise<Response>) {
  const fetchMock = vi.fn((input: RequestInfo | URL, init?: RequestInit) =>
    Promise.resolve(handler(String(input), init)),
  );
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

describe("出库流水入库来源分配面板", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("加载中显示明确状态", () => {
    vi.stubGlobal("fetch", () => new Promise(() => {}));
    render(<OutboundSourceAllocationPanel projectId={PROJECT} movementId="mv-out-1" />);
    expect(screen.getByRole("region", { name: "入库来源分配" })).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("正在加载入库来源分配");
  });

  it("请求路径携带项目与真实出库流水标识", async () => {
    const fetchMock = stubFetch(() => jsonResponse({ data: outboundSources() }));
    render(<OutboundSourceAllocationPanel projectId={PROJECT} movementId="mv-out-1" />);
    await screen.findByText(/出库流水 ISS-0001/);
    expect(String(fetchMock.mock.calls[0][0])).toContain(
      `/api/v1/projects/${PROJECT}/inventory-allocations/outbounds/mv-out-1`,
    );
  });

  it("未分配时展示出库数量、累计分配与剩余未分配", async () => {
    stubFetch(() => jsonResponse({ data: outboundSources() }));
    render(<OutboundSourceAllocationPanel projectId={PROJECT} movementId="mv-out-1" />);
    expect(await screen.findByText("未覆盖出库量")).toBeInTheDocument();
    expect(screen.getByText("已登记分配总量")).toBeInTheDocument();
    expect(screen.getByText("有效来源分配")).toBeInTheDocument();
    expect(screen.getByText("失效来源分配")).toBeInTheDocument();
    expect(
      screen.getByText("该出库流水尚未登记入库来源分配，不能追溯到材料入库单。"),
    ).toBeInTheDocument();
  });

  it("候选入库流水展示入库单编号、仓库、原始数量与剩余可分配数量", async () => {
    stubFetch(() => jsonResponse({ data: outboundSources() }));
    render(<OutboundSourceAllocationPanel projectId={PROJECT} movementId="mv-out-1" />);
    const select = await screen.findByLabelText("入库流水");
    const option = within(select).getByRole("option", { name: /RC-0009/ });
    expect(option).toHaveTextContent("一号库");
    expect(option).toHaveTextContent("原始 10.000");
    expect(option).toHaveTextContent("剩余可分配 10.000");
  });

  it("部分分配时展示已分配来源、累计数量与剩余未分配", async () => {
    stubFetch(() =>
      jsonResponse({
        data: outboundSources({
          totals: totals({
            allocated_quantity: "5.000",
            remaining_quantity: "3.000",
            allocation_count: 1,
            status: "partial",
          }),
          allocations: [allocation()],
        }),
      }),
    );
    render(<OutboundSourceAllocationPanel projectId={PROJECT} movementId="mv-out-1" />);
    const list = await screen.findByTestId("allocated-list");
    expect(within(list).getByText("分配数量 5.000")).toBeInTheDocument();
    expect(within(list).getByText("来源有效")).toBeInTheDocument();
    expect(screen.getByText("部分分配")).toBeInTheDocument();
    expect(screen.getByText("3.000")).toBeInTheDocument();
  });

  it("全部分配时展示全部分配状态", async () => {
    stubFetch(() =>
      jsonResponse({
        data: outboundSources({
          totals: totals({
            allocated_quantity: "8.000",
            remaining_quantity: "0.000",
            allocation_count: 2,
            status: "full",
          }),
          allocations: [
            allocation(),
            allocation({ id: "al-2", inbound_movement_id: "mv-in-2", allocated_quantity: "3.000" }),
          ],
        }),
      }),
    );
    render(<OutboundSourceAllocationPanel projectId={PROJECT} movementId="mv-out-1" />);
    expect(await screen.findByText("全部分配")).toBeInTheDocument();
    expect(screen.getAllByTestId("allocated-row")).toHaveLength(2);
  });

  it("有效与失效来源混合时分别展示登记总量、有效量、失效量与未覆盖量", async () => {
    stubFetch(() =>
      jsonResponse({
        data: outboundSources({
          totals: totals({
            allocated_quantity: "10.000",
            valid_allocated_quantity: "5.000",
            invalid_allocated_quantity: "5.000",
            remaining_quantity: "5.000",
            allocation_count: 2,
            status: "partial",
          }),
          allocations: [allocation()],
        }),
      }),
    );
    render(<OutboundSourceAllocationPanel projectId={PROJECT} movementId="mv-out-1" />);
    const dl = (await screen.findByText("已登记分配总量")).closest("dl");
    expect(dl).not.toBeNull();
    const value = (term: string) =>
      within(dl as HTMLElement)
        .getByText(term)
        .closest("div")
        ?.querySelector("dd")?.textContent;
    expect(value("已登记分配总量")).toBe("10.000");
    expect(value("有效来源分配")).toBe("5.000");
    expect(value("失效来源分配")).toBe("5.000");
    expect(value("未覆盖出库量")).toBe("5.000");
  });

  it("已分配来源提供入库单与采购订单深链", async () => {
    stubFetch(() =>
      jsonResponse({
        data: outboundSources({
          allocations: [allocation()],
          totals: totals({ allocated_quantity: "5.000", status: "partial" }),
        }),
      }),
    );
    render(<OutboundSourceAllocationPanel projectId={PROJECT} movementId="mv-out-1" />);
    const receiptLink = await screen.findByRole("link", { name: "材料入库单 RC-0009" });
    expect(receiptLink).toHaveAttribute("href", `/materials?projectId=${PROJECT}&receiptId=rc-9`);
    const orderLink = screen.getByRole("link", { name: "采购订单 PO-0009" });
    expect(orderLink).toHaveAttribute("href", `/procurement?projectId=${PROJECT}&orderId=order-9`);
  });

  it("登记分配时提交真实入库流水 ID 与数量", async () => {
    let posted: Record<string, unknown> | null = null;
    stubFetch((url, init) => {
      if (init?.method === "POST") {
        posted = JSON.parse(String(init.body)) as Record<string, unknown>;
        return jsonResponse({ data: allocation({ allocated_quantity: "8.000" }) }, 201);
      }
      return jsonResponse({ data: outboundSources() });
    });
    render(<OutboundSourceAllocationPanel projectId={PROJECT} movementId="mv-out-1" />);
    fireEvent.change(await screen.findByLabelText("入库流水"), { target: { value: "mv-in-1" } });
    fireEvent.change(screen.getByLabelText("分配数量"), { target: { value: "8" } });
    fireEvent.click(screen.getByRole("button", { name: "登记来源分配" }));
    expect(await screen.findByText(/已登记来源分配 8.000/)).toBeInTheDocument();
    expect(posted).toEqual({
      outbound_movement_id: "mv-out-1",
      inbound_movement_id: "mv-in-1",
      allocated_quantity: "8",
      note: "",
    });
  });

  it("未选择来源或数量非法时不提交", async () => {
    const fetchMock = stubFetch(() => jsonResponse({ data: outboundSources() }));
    render(<OutboundSourceAllocationPanel projectId={PROJECT} movementId="mv-out-1" />);
    fireEvent.change(await screen.findByLabelText("分配数量"), { target: { value: "0" } });
    fireEvent.click(screen.getByRole("button", { name: "登记来源分配" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("请选择真实入库流水作为来源");
    fireEvent.change(screen.getByLabelText("入库流水"), { target: { value: "mv-in-1" } });
    fireEvent.click(screen.getByRole("button", { name: "登记来源分配" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("分配数量必须为大于零的数字");
    expect(fetchMock.mock.calls.filter((call) => call[1]?.method === "POST")).toHaveLength(0);
  });

  it("超额提交时展示后端业务规则错误", async () => {
    stubFetch((url, init) => {
      if (init?.method === "POST") {
        return jsonResponse(
          { error: { code: "BUSINESS_RULE_VIOLATED", message: "累计分配量超过出库数量" }, request_id: "r1" },
          422,
        );
      }
      return jsonResponse({ data: outboundSources() });
    });
    render(<OutboundSourceAllocationPanel projectId={PROJECT} movementId="mv-out-1" />);
    fireEvent.change(await screen.findByLabelText("入库流水"), { target: { value: "mv-in-1" } });
    fireEvent.change(screen.getByLabelText("分配数量"), { target: { value: "20" } });
    fireEvent.click(screen.getByRole("button", { name: "登记来源分配" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("累计分配量超过出库数量");
  });

  it("重复提交保护：提交中再次点击不会重复发请求", async () => {
    const pending: Array<(value: Response) => void> = [];
    let postCount = 0;
    stubFetch((_url, init) => {
      if (init?.method === "POST") {
        postCount += 1;
        return new Promise<Response>((resolve) => {
          pending.push(resolve);
        });
      }
      return jsonResponse({ data: outboundSources() });
    });
    render(<OutboundSourceAllocationPanel projectId={PROJECT} movementId="mv-out-1" />);
    fireEvent.change(await screen.findByLabelText("入库流水"), { target: { value: "mv-in-1" } });
    fireEvent.change(screen.getByLabelText("分配数量"), { target: { value: "1" } });
    const button = screen.getByRole("button", { name: "登记来源分配" });
    fireEvent.click(button);
    await screen.findByText("提交中…");
    fireEvent.click(screen.getByRole("button", { name: "提交中…" }));
    expect(postCount).toBe(1);
    pending[0](jsonResponse({ data: allocation() }, 201));
    await waitFor(() => expect(screen.getByRole("button", { name: "登记来源分配" })).toBeEnabled());
  });

  it("没有可分配入库流水时显示空状态", async () => {
    stubFetch(() =>
      jsonResponse({
        data: outboundSources({
          candidates: [candidate({ status: "invalid", invalid_reason: "入库单已冲销" })],
        }),
      }),
    );
    render(<OutboundSourceAllocationPanel projectId={PROJECT} movementId="mv-out-1" />);
    expect(await screen.findByText("当前没有可分配的同物料入库流水。")).toBeInTheDocument();
    expect(screen.getByText(/条同物料入库流水不可分配/)).toBeInTheDocument();
  });

  it("接口错误显示错误状态", async () => {
    stubFetch(() =>
      jsonResponse({ error: { code: "NOT_FOUND", message: "流水不存在" }, request_id: "r2" }, 404),
    );
    render(<OutboundSourceAllocationPanel projectId={PROJECT} movementId="mv-out-1" />);
    expect(await screen.findByRole("alert")).toHaveTextContent("入库来源分配加载失败");
  });

  it("项目切换后丢弃旧项目的迟到响应", async () => {
    const resolvers: Array<(value: Response) => void> = [];
    vi.stubGlobal("fetch", () => new Promise<Response>((resolve) => resolvers.push(resolve)));
    const { rerender } = render(
      <OutboundSourceAllocationPanel projectId="proj-old" movementId="mv-out-1" />,
    );
    rerender(<OutboundSourceAllocationPanel projectId="proj-new" movementId="mv-out-1" />);
    await waitFor(() => expect(resolvers).toHaveLength(2));
    resolvers[1](
      jsonResponse({
        data: outboundSources({ outbound_movement: movement({ document_code: "ISS-NEW" }) }),
      }),
    );
    expect(await screen.findByText(/ISS-NEW/)).toBeInTheDocument();
    resolvers[0](
      jsonResponse({
        data: outboundSources({ outbound_movement: movement({ document_code: "ISS-OLD" }) }),
      }),
    );
    await waitFor(() => expect(screen.queryByText(/ISS-OLD/)).toBeNull());
  });
});

describe("施工日志完整来源链", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  function siteLogTrace(link: Record<string, unknown>) {
    return {
      site_log_id: "log-1",
      log_no: "LOG-0001",
      log_date: "2026-02-05",
      status: "submitted",
      title: "主体施工",
      construction_location: "A区",
      wbs_tasks: [{ id: "task-1", code: "W01", name: "钢筋绑扎" }],
      usages: [
        {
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
          traceable: link.traceable as boolean,
          untraceable_reason: link.untraceable_reason as string,
          links: [
            {
              link_id: "link-1",
              usage_record_id: "use-1",
              movement_id: "mv-out-1",
              material_id: "mat-1",
              material_code: "MAT-0001",
              material_name: "钢筋",
              warehouse_id: "wh-1",
              warehouse_name: "一号库",
              linked_quantity: "8.000",
              movement: movement(),
              receipt: null,
              procurement: procurement({ available: false, message: "无显式入库关联" }),
              ...link,
            },
          ],
        },
      ],
      traceable: link.traceable as boolean,
      untraceable_reason: link.untraceable_reason as string,
    };
  }

  const baseLink = {
    allocated_quantity: "0.000",
    unallocated_quantity: "8.000",
    total_allocated_quantity: "0.000",
    valid_allocated_quantity: "0.000",
    invalid_allocated_quantity: "0.000",
    uncovered_quantity: "8.000",
    allocation_status: "unallocated",
    sources: [],
    traceable: false,
    untraceable_reason: "领料出库流水未登记任何入库来源分配",
  };

  it("全部分配时按使用记录→出库流水→来源分配→入库单→采购订单展示", async () => {
    stubFetch(() =>
      jsonResponse({
        data: siteLogTrace({
          ...baseLink,
          allocated_quantity: "8.000",
          unallocated_quantity: "0.000",
          total_allocated_quantity: "8.000",
          valid_allocated_quantity: "8.000",
          invalid_allocated_quantity: "0.000",
          uncovered_quantity: "0.000",
          allocation_status: "full",
          sources: [
            {
              allocation_id: "al-1",
              outbound_movement_id: "mv-out-1",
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
              inbound_movement: movement({ movement_id: "mv-in-1", direction: "in", document_code: "RC-0009" }),
              receipt: receiptBrief(),
              procurement: procurement(),
              traceable: true,
              untraceable_reason: "",
            },
          ],
          traceable: true,
          untraceable_reason: "",
        }),
      }),
    );
    render(<SiteLogMaterialTracePanel projectId={PROJECT} siteLogId="log-1" />);
    expect(await screen.findByText("出库流水")).toBeInTheDocument();
    const sources = screen.getByTestId("allocation-sources");
    expect(within(sources).getByText(/入库流水 RC-0009/)).toBeInTheDocument();
    expect(within(sources).getByText(/第 1 批/)).toBeInTheDocument();
    expect(within(sources).getByText(/验收 1 条/)).toBeInTheDocument();
    const receiptLink = within(sources).getByRole("link", { name: "材料入库单 RC-0009" });
    expect(receiptLink).toHaveAttribute("href", `/materials?projectId=${PROJECT}&receiptId=rc-9`);
    const orderLink = within(sources).getByRole("link", { name: "采购订单 PO-0009" });
    expect(orderLink).toHaveAttribute("href", `/procurement?projectId=${PROJECT}&orderId=order-9`);
    expect(screen.getByText("全部分配入库来源")).toBeInTheDocument();
  });

  it("部分分配时明确提示未覆盖全部出库数量", async () => {
    stubFetch(() =>
      jsonResponse({
        data: siteLogTrace({
          ...baseLink,
          allocated_quantity: "5.000",
          unallocated_quantity: "3.000",
          total_allocated_quantity: "5.000",
          valid_allocated_quantity: "5.000",
          invalid_allocated_quantity: "0.000",
          uncovered_quantity: "3.000",
          allocation_status: "partial",
          untraceable_reason: "出库来源分配尚未覆盖全部出库数量",
        }),
      }),
    );
    render(<SiteLogMaterialTracePanel projectId={PROJECT} siteLogId="log-1" />);
    expect(await screen.findByText("部分分配入库来源")).toBeInTheDocument();
    expect(screen.getByText(/仍有 3.000 出库数量未覆盖/)).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /材料入库单/ })).toBeNull();
  });

  it("有效5、失效5、未覆盖5 时分别展示四量且不认定完整追溯", async () => {
    stubFetch(() =>
      jsonResponse({
        data: siteLogTrace({
          ...baseLink,
          allocated_quantity: "5.000",
          unallocated_quantity: "5.000",
          total_allocated_quantity: "10.000",
          valid_allocated_quantity: "5.000",
          invalid_allocated_quantity: "5.000",
          uncovered_quantity: "5.000",
          allocation_status: "partial",
          untraceable_reason: "出库流水的入库来源分配部分失效，失效数量不计入可核实来源",
        }),
      }),
    );
    render(<SiteLogMaterialTracePanel projectId={PROJECT} siteLogId="log-1" />);
    const quantities = await screen.findByTestId("usage-link-quantities");
    expect(quantities).toHaveTextContent("已登记分配总量 10.000");
    expect(quantities).toHaveTextContent("有效来源分配 5.000");
    expect(quantities).toHaveTextContent("失效来源分配 5.000");
    expect(quantities).toHaveTextContent("未覆盖出库量 5.000");
    expect(screen.getByText("部分分配入库来源")).toBeInTheDocument();
    expect(screen.queryByText("全部分配入库来源")).toBeNull();
    expect(screen.getByText(/不可核实：出库流水的入库来源分配部分失效/)).toBeInTheDocument();
  });

  it("来源冲销失效时展示失效状态与原因", async () => {
    stubFetch(() =>
      jsonResponse({
        data: siteLogTrace({
          ...baseLink,
          allocation_status: "invalid",
          untraceable_reason: "入库来源已冲销",
          sources: [
            {
              allocation_id: "al-1",
              outbound_movement_id: "mv-out-1",
              inbound_movement_id: "mv-in-1",
              receipt_id: "rc-9",
              material_id: "mat-1",
              material_code: "MAT-0001",
              material_name: "钢筋",
              warehouse_id: "wh-1",
              warehouse_name: "一号库",
              allocated_quantity: "8.000",
              status: "source_invalid",
              note: "",
              created_at: "2026-02-05T00:00:00Z",
              inbound_movement: movement({ movement_id: "mv-in-1", direction: "in" }),
              receipt: receiptBrief({ reversed: true, reversal_code: "RC-0009-R" }),
              procurement: procurement({ available: false, message: "入库单已冲销" }),
              traceable: false,
              untraceable_reason: "入库来源已冲销",
            },
          ],
        }),
      }),
    );
    render(<SiteLogMaterialTracePanel projectId={PROJECT} siteLogId="log-1" />);
    expect(await screen.findByText("来源已失效")).toBeInTheDocument();
    expect(screen.getByText("入库单已冲销")).toBeInTheDocument();
    expect(screen.getAllByText(/入库来源已冲销/).length).toBeGreaterThan(0);
  });
});

describe("材料入库单反向出库去向", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("展示出库去向并可深链到出库流水", async () => {
    stubFetch((url) => {
      if (url.includes("/inventory-allocations/receipts/")) {
        return jsonResponse({
          data: {
            receipt_id: "rc-9",
            code: "RC-0009",
            reversed: false,
            inbound_movements: [candidate()],
            destinations: [
              {
                allocation_id: "al-1",
                outbound_movement_id: "mv-out-1",
                outbound_document_type: "issue",
                outbound_document_code: "ISS-0001",
                material_id: "mat-1",
                material_code: "MAT-0001",
                material_name: "钢筋",
                allocated_quantity: "5.000",
                status: "active",
                traceable: true,
                untraceable_reason: "",
              },
            ],
            allocated_quantity: "10.000",
            valid_allocated_quantity: "5.000",
            invalid_allocated_quantity: "5.000",
          },
        });
      }
      return jsonResponse({
        data: {
          receipt_id: "rc-9",
          code: "RC-0009",
          material_id: "mat-1",
          status: "confirmed",
          reversed: false,
          lines: [],
          unlinked_movement_count: 0,
        },
      });
    });
    render(<ReceiptUsageDestinationsPanel projectId={PROJECT} receiptId="rc-9" />);
    const summary = await screen.findByTestId("receipt-allocation-summary");
    const link = within(summary).getByRole("link", { name: "出库流水 ISS-0001" });
    expect(link).toHaveAttribute("href", `/materials?projectId=${PROJECT}&movementId=mv-out-1`);
    expect(within(summary).getByText("来源可核实")).toBeInTheDocument();
    const totalsBlock = screen.getByTestId("receipt-allocation-totals");
    expect(totalsBlock).toHaveTextContent("已登记分配总量 10.000");
    expect(totalsBlock).toHaveTextContent("有效来源分配 5.000");
    expect(totalsBlock).toHaveTextContent("失效来源分配 5.000");
  });

  it("无出库去向时显示空状态", async () => {
    stubFetch((url) => {
      if (url.includes("/inventory-allocations/receipts/")) {
        return jsonResponse({
          data: {
            receipt_id: "rc-9",
            code: "RC-0009",
            reversed: false,
            inbound_movements: [],
            destinations: [],
            allocated_quantity: "0.000",
          },
        });
      }
      return jsonResponse({
        data: {
          receipt_id: "rc-9",
          code: "RC-0009",
          material_id: "mat-1",
          status: "confirmed",
          reversed: false,
          lines: [],
          unlinked_movement_count: 0,
        },
      });
    });
    render(<ReceiptUsageDestinationsPanel projectId={PROJECT} receiptId="rc-9" />);
    expect(
      await screen.findByText("该入库单的入库流水尚未被任何出库流水分配为来源。"),
    ).toBeInTheDocument();
  });
});
