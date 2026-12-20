import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";

import { TestingWorkspace } from "@/app/(app)/testing/testing-workspace";

const testingApiMocks = vi.hoisted(() => ({
  advanceOrder: vi.fn(),
  advanceSample: vi.fn(),
  cancelTestingPlan: vi.fn(),
  closeNonconformity: vi.fn(),
  createCategory: vi.fn(),
  createNonconformity: vi.fn(),
  createOrder: vi.fn(),
  createReport: vi.fn(),
  createSample: vi.fn(),
  createStandard: vi.fn(),
  createTestingPlan: vi.fn(),
  getTestingStatistics: vi.fn(),
  listCategories: vi.fn(),
  listNonconformities: vi.fn(),
  listOrders: vi.fn(),
  listReports: vi.fn(),
  listSamples: vi.fn(),
  listStandards: vi.fn(),
  listTestingPlans: vi.fn(),
  startRecheck: vi.fn(),
  updateNonconformity: vi.fn(),
}));

const apiMocks = vi.hoisted(() => ({ listProjects: vi.fn(), listQualityIssues: vi.fn() }));

vi.mock("@/lib/testing-api", () => testingApiMocks);

vi.mock("@/lib/api-client", () => ({
  ...apiMocks,
  describeApiError: (error: unknown) => ({
    title: "请求失败",
    description: error instanceof Error ? error.message : "未知错误",
  }),
}));

const SECTION_NAMES = [
  "试验检测总览",
  "检测计划",
  "检测项目与标准",
  "取样管理",
  "送检委托",
  "检测过程跟踪",
  "检测报告",
  "检测结果登记",
  "不合格检测处理",
  "复检与闭环",
  "检测档案",
  "统计分析",
] as const;

function envelope<T>(data: T, page?: Record<string, unknown>) {
  return { data, page };
}

function plan(projectId: string, overrides: Record<string, unknown> = {}) {
  return {
    id: "plan-1",
    project_id: projectId,
    plan_no: "PLAN-0001",
    wbs_task_id: null,
    test_category: "混凝土",
    test_item: "抗压强度",
    material_name: "商品混凝土",
    component: "三层柱",
    location: "3#楼",
    planned_sample_date: "2026-12-20",
    planned_submit_date: "2026-12-21",
    frequency: "每 100m3",
    sample_quantity: "2",
    responsible_team: "混凝土班",
    responsible_unit: "施工一队",
    remark: "",
    status: "active",
    created_at: "2026-12-17 08:00:00",
    updated_at: "2026-12-17 08:00:00",
    ...overrides,
  };
}

function sample(projectId: string, overrides: Record<string, unknown> = {}) {
  return {
    id: "smp-1",
    project_id: projectId,
    sample_no: "SMP-0001",
    plan_id: null,
    sample_date: "2026-12-18",
    sample_location: "3#楼",
    sample_name: "混凝土试块",
    specification: "",
    batch_no: "",
    sample_quantity: "1.5",
    unit: "组",
    material_id: null,
    procurement_order_id: null,
    site_log_id: null,
    sample_note: "",
    status: "draft",
    attachments: [],
    events: [],
    created_at: "2026-12-18 08:00:00",
    updated_at: "2026-12-18 08:00:00",
    ...overrides,
  };
}

function order(projectId: string, overrides: Record<string, unknown> = {}) {
  return {
    id: "ord-1",
    project_id: projectId,
    order_no: "ORD-0001",
    agency_name: "检测机构A",
    agency_qualification: "用户提供",
    order_date: "2026-12-19",
    items: [
      { id: "oi-1", sample_id: "smp-1", sample_name: "混凝土试块", specification: "", batch_no: "", sample_quantity: "1.5", unit: "组" },
    ],
    test_items: "",
    test_parameters: "",
    submit_quantity: "1.5",
    handler_name: "",
    handler_phone: "",
    submit_date: "2026-12-19",
    expected_report_date: null,
    remark: "",
    status: "submitted",
    attachments: [],
    events: [],
    created_at: "2026-12-19 08:00:00",
    updated_at: "2026-12-19 08:00:00",
    ...overrides,
  };
}

function report(projectId: string, overrides: Record<string, unknown> = {}) {
  return {
    id: "rpt-1",
    project_id: projectId,
    report_no: "RPT-0001",
    order_id: "ord-1",
    sample_id: "smp-1",
    agency_name: "检测机构A",
    report_date: "2026-12-22",
    test_item: "抗压强度",
    parameters: [{ id: "rp-1", parameter: "抗压强度", result_value: "35.500", unit: "MPa", standard_desc: "", conclusion: "pass" }],
    conclusion: "pass",
    report_file: null,
    review_status: "pending",
    remark: "",
    attachments: [],
    events: [],
    created_at: "2026-12-22 08:00:00",
    updated_at: "2026-12-22 08:00:00",
    ...overrides,
  };
}

function nonconformity(projectId: string, overrides: Record<string, unknown> = {}) {
  return {
    id: "nc-1",
    project_id: projectId,
    report_id: "rpt-1",
    reason: "强度不足",
    material_name: "商品混凝土",
    location: "3#楼",
    quality_issue_id: null,
    quality_issue: null,
    responsible_unit: "",
    measure: "加固处理",
    recheck_plan: "",
    recheck_result: "",
    recheck_conclusion: "",
    status: "open",
    events: [],
    created_at: "2026-12-22 09:00:00",
    updated_at: "2026-12-22 09:00:00",
    ...overrides,
  };
}

function statistics(projectId: string) {
  return {
    plan_count: 1,
    pending_sample: 0,
    pending_submit: 0,
    testing_count: 0,
    reported_count: 1,
    pass_count: 1,
    fail_count: 0,
    overdue_count: 0,
    open_nonconformity_count: 0,
    by_category: [{ name: "混凝土", total: 1, pass_count: 1, fail_count: 0, undetermined_count: 0 }],
    by_agency: [],
    by_material: [],
    by_location: [],
    by_time: [],
    pass_rate: "100.00",
    fail_rate: "0.00",
    overdue: [],
    unreported: [],
    nonconformity_open: [],
  };
}

function mockProjectData(projectId: string) {
  testingApiMocks.listTestingPlans.mockResolvedValue(
    envelope({ items: [plan(projectId)] }, { total: 1, page: 1, limit: 10, total_pages: 1, has_more: false, next_cursor: null }),
  );
  testingApiMocks.getTestingStatistics.mockResolvedValue(envelope(statistics(projectId)));
  testingApiMocks.listSamples.mockResolvedValue(envelope({ items: [sample(projectId)] }));
  testingApiMocks.listOrders.mockResolvedValue(envelope({ items: [order(projectId)] }));
  testingApiMocks.listReports.mockResolvedValue(envelope({ items: [report(projectId)] }));
  testingApiMocks.listNonconformities.mockResolvedValue(envelope({ items: [nonconformity(projectId)] }));
  testingApiMocks.listCategories.mockResolvedValue(envelope({ items: [] }));
  testingApiMocks.listStandards.mockResolvedValue(envelope({ items: [] }));
  testingApiMocks.updateNonconformity.mockResolvedValue(envelope(nonconformity(projectId)));
  apiMocks.listQualityIssues.mockResolvedValue(envelope([]));
}

async function renderWorkspace() {
  render(<TestingWorkspace />);
  await screen.findByRole("tablist", { name: "工程试验与检测管理分区" });
  await waitFor(() => expect(screen.queryByText("正在加载试验检测数据…")).toBeNull());
  await waitFor(() => expect(screen.getByRole("tabpanel")).toHaveAttribute("id", "testing-panel"));
}

async function openSection(name: string) {
  fireEvent.click(screen.getByRole("tab", { name }));
  await waitFor(() =>
    expect(screen.getByRole("tab", { name })).toHaveAttribute("aria-selected", "true"),
  );
}

beforeEach(() => {
  Object.values(testingApiMocks).forEach((mock) => mock.mockReset());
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

describe("工程试验与检测工作台", () => {
  it("渲染 12 个分区并默认展示总览", async () => {
    await renderWorkspace();
    expect(screen.getAllByRole("tab").map((tab) => tab.textContent)).toEqual([...SECTION_NAMES]);
    expect(screen.getByRole("tab", { name: "试验检测总览" })).toHaveAttribute("aria-selected", "true");
    await waitFor(() => {
      const panel = screen.getByRole("tabpanel");
      expect(within(panel).getByText("检测计划")).toBeTruthy();
      expect(within(panel).getByText("合格率")).toBeTruthy();
      expect(within(panel).getByText(/100.00%/)).toBeTruthy();
    });
  });

  it("切换项目后清空旧数据并重新加载对应项目", async () => {
    await renderWorkspace();
    mockProjectData("p2");
    fireEvent.change(screen.getByLabelText("选择项目"), { target: { value: "p2" } });
    await waitFor(() => expect(screen.queryByText("正在加载试验检测数据…")).toBeNull());
    expect(testingApiMocks.listTestingPlans).toHaveBeenCalledWith(
      "p2",
      expect.objectContaining({ page: 1 }),
    );
    expect(testingApiMocks.getTestingStatistics).toHaveBeenCalledWith("p2");
  });

  it("创建检测计划调用 createTestingPlan", async () => {
    await renderWorkspace();
    await openSection("检测计划");

    testingApiMocks.createTestingPlan.mockResolvedValue(envelope(plan("p1")));
    fireEvent.change(screen.getByLabelText(/检测项目分类/), { target: { value: "混凝土" } });
    fireEvent.change(screen.getByLabelText(/检测项目\/内容/), { target: { value: "抗压强度" } });
    fireEvent.change(screen.getByLabelText("材料名称"), { target: { value: "商品混凝土" } });
    fireEvent.submit(screen.getByRole("button", { name: "创建计划" }).closest("form")!);
    await waitFor(() =>
      expect(testingApiMocks.createTestingPlan).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({
          test_category: "混凝土",
          test_item: "抗压强度",
          material_name: "商品混凝土",
        }),
      ),
    );
  });

  it("取样创建与送检委托调用对应 API", async () => {
    await renderWorkspace();
    await openSection("取样管理");

    testingApiMocks.createSample.mockResolvedValue(envelope(sample("p1")));
    fireEvent.change(screen.getByLabelText(/取样名称/), { target: { value: "混凝土试块" } });
    fireEvent.change(screen.getByLabelText(/取样日期/), { target: { value: "2026-12-18" } });
    fireEvent.submit(screen.getByRole("button", { name: "创建取样" }).closest("form")!);
    await waitFor(() =>
      expect(testingApiMocks.createSample).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({ sample_name: "混凝土试块", sample_date: "2026-12-18" }),
      ),
    );
    await waitFor(() => expect(screen.queryByText("正在加载试验检测数据…")).toBeNull());

    await openSection("送检委托");
    testingApiMocks.createOrder.mockResolvedValue(envelope(order("p1")));
    fireEvent.change(screen.getByLabelText(/检测机构名称/), { target: { value: "检测机构A" } });
    fireEvent.change(screen.getByLabelText(/委托日期/), { target: { value: "2026-12-19" } });
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.submit(screen.getByRole("button", { name: "创建委托" }).closest("form")!);
    await waitFor(() =>
      expect(testingApiMocks.createOrder).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({ agency_name: "检测机构A", order_date: "2026-12-19" }),
      ),
    );
  });

  it("状态流转调用 advanceSample / advanceOrder", async () => {
    await renderWorkspace();
    await openSection("取样管理");
    testingApiMocks.advanceSample.mockResolvedValue(envelope(sample("p1", { status: "sampled" })));
    fireEvent.click(screen.getByRole("button", { name: "确认取样" }));
    await waitFor(() =>
      expect(testingApiMocks.advanceSample).toHaveBeenCalledWith("p1", "smp-1", "sampled", "推进状态"),
    );

    await openSection("检测过程跟踪");
    testingApiMocks.advanceOrder.mockResolvedValue(envelope(order("p1", { status: "testing" })));
    fireEvent.click(screen.getByRole("button", { name: "开始检测" }));
    await waitFor(() =>
      expect(testingApiMocks.advanceOrder).toHaveBeenCalledWith("p1", "ord-1", "testing", "推进检测状态"),
    );
  });

  it("报告录入调用 createReport 并登记结果", async () => {
    await renderWorkspace();
    await openSection("检测报告");

    testingApiMocks.createReport.mockResolvedValue(envelope(report("p1")));
    fireEvent.change(screen.getByLabelText(/关联委托/), { target: { value: "ord-1" } });
    fireEvent.change(screen.getByLabelText(/关联样品/), { target: { value: "smp-1" } });
    fireEvent.change(screen.getByLabelText(/报告日期/), { target: { value: "2026-12-22" } });
    fireEvent.change(screen.getByLabelText(/检测参数/), { target: { value: "抗压强度" } });
    fireEvent.change(screen.getByLabelText(/检测结果数值/), { target: { value: "35.500" } });
    fireEvent.submit(screen.getByRole("button", { name: "登记报告" }).closest("form")!);
    await waitFor(() =>
      expect(testingApiMocks.createReport).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({
          order_id: "ord-1",
          sample_id: "smp-1",
          report_date: "2026-12-22",
          conclusion: "pass",
        }),
      ),
    );
  });

  it("不合格处理调用 createNonconformity", async () => {
    await renderWorkspace();
    // 不合格报告才出现在下拉中
    testingApiMocks.listReports.mockResolvedValue(
      envelope({ items: [report("p1", { conclusion: "fail" })] }),
    );
    await openSection("不合格检测处理");

    testingApiMocks.createNonconformity.mockResolvedValue(envelope(nonconformity("p1")));
    fireEvent.change(screen.getByLabelText(/关联报告（不合格）/), { target: { value: "rpt-1" } });
    fireEvent.change(screen.getByLabelText(/不合格原因/), { target: { value: "强度不足" } });
    fireEvent.submit(screen.getByRole("button", { name: "登记不合格" }).closest("form")!);
    await waitFor(() =>
      expect(testingApiMocks.createNonconformity).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({ report_id: "rpt-1", reason: "强度不足" }),
      ),
    );
  });

  it("启动复检调用 startRecheck", async () => {
    await renderWorkspace();
    await openSection("复检与闭环");

    testingApiMocks.startRecheck.mockResolvedValue(
      envelope(nonconformity("p1", { status: "rechecking" })),
    );
    fireEvent.click(screen.getByRole("button", { name: "启动复检" }));
    await waitFor(() =>
      expect(testingApiMocks.startRecheck).toHaveBeenCalledWith("p1", "nc-1", "启动复检"),
    );
  });

  it("复检通过后可点击闭环调用 closeNonconformity", async () => {
    testingApiMocks.listNonconformities.mockResolvedValue(
      envelope({
        items: [nonconformity("p1", { status: "rechecking", recheck_conclusion: "pass" })],
      }),
    );
    await renderWorkspace();
    await openSection("复检与闭环");

    testingApiMocks.closeNonconformity.mockResolvedValue(
      envelope(nonconformity("p1", { status: "closed" })),
    );
    const closeButton = await screen.findByRole("button", { name: "闭环" });
    fireEvent.click(closeButton);
    await waitFor(() =>
      expect(testingApiMocks.closeNonconformity).toHaveBeenCalledWith("p1", "nc-1", "闭环"),
    );
  });

  it("统计分析展示统计卡片与说明", async () => {
    await renderWorkspace();
    await openSection("统计分析");
    const panel = screen.getByRole("tabpanel");
    expect(within(panel).getByText("合格率")).toBeTruthy();
    expect(within(panel).getByText(/100.00%/)).toBeTruthy();
    expect(within(panel).getByText("不合格率")).toBeTruthy();
  });

  it("加载失败时展示错误并可重试恢复", async () => {
    testingApiMocks.listTestingPlans.mockRejectedValueOnce(new Error("网络中断"));
    render(<TestingWorkspace />);
    const alert = await screen.findByText(/试验检测数据加载失败/);
    expect(alert.textContent).toContain("网络中断");
    mockProjectData("p1");
    fireEvent.click(within(alert).getByRole("button", { name: "重试" }));
    await waitFor(() => expect(screen.queryByText("正在加载试验检测数据…")).toBeNull());
    expect(screen.getByRole("tabpanel")).toBeTruthy();
  });

  it("提交期间展示防重复提交状态", async () => {
    await renderWorkspace();
    await openSection("检测计划");

    let resolveCreate: (value: unknown) => void = () => {};
    testingApiMocks.createTestingPlan.mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveCreate = resolve;
        }),
    );
    fireEvent.change(screen.getByLabelText(/检测项目分类/), { target: { value: "混凝土" } });
    fireEvent.change(screen.getByLabelText(/检测项目\/内容/), { target: { value: "抗压强度" } });
    fireEvent.submit(screen.getByRole("button", { name: "创建计划" }).closest("form")!);
    await waitFor(() => expect(screen.getByText("正在提交…")).toBeTruthy());
    expect(testingApiMocks.createTestingPlan).toHaveBeenCalledTimes(1);
    resolveCreate(envelope(plan("p1")));
    await waitFor(() => expect(screen.queryByText("正在提交…")).toBeNull());
  });
});
