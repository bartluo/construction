/** P1-INTEGRATION-014：工程变更与工程资料档案双向证据联动前端专项测试。 */

import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ChangeWorkspace } from "@/app/(app)/changes/changes-workspace";
import { DocumentWorkspace } from "@/app/(app)/documents/documents-workspace";

const changeMocks = vi.hoisted(() => ({
  changeAction: vi.fn(),
  completeImplementation: vi.fn(),
  costAction: vi.fn(),
  createAssessment: vi.fn(),
  createChangeRecord: vi.fn(),
  createCost: vi.fn(),
  createImpact: vi.fn(),
  createQuantity: vi.fn(),
  createVisitRecord: vi.fn(),
  getArchiveCheck: vi.fn(),
  getChangeDetail: vi.fn(),
  getChangeStatistics: vi.fn(),
  getChangeWarnings: vi.fn(),
  getImplementation: vi.fn(),
  listAssessments: vi.fn(),
  listChangeEvents: vi.fn(),
  listChangeRecords: vi.fn(),
  listCostLinks: vi.fn(),
  listCosts: vi.fn(),
  listImpacts: vi.fn(),
  listQuantities: vi.fn(),
  listVisitRecords: vi.fn(),
  quantityAction: vi.fn(),
  startImplementation: vi.fn(),
  updateChangeRecord: vi.fn(),
  updateImplementation: vi.fn(),
  updateVisitRecord: vi.fn(),
  visitAction: vi.fn(),
}));

const apiMocks = vi.hoisted(() => ({
  getDocumentChangeRecords: vi.fn(),
  getDocumentSiteLog: vi.fn(),
  getDocumentStatistics: vi.fn(),
  listArchiveRecords: vi.fn(),
  listBorrowRecords: vi.fn(),
  listDocumentCategories: vi.fn(),
  listDocumentDirectories: vi.fn(),
  listDocumentEvents: vi.fn(),
  listDocumentLinks: vi.fn(),
  listDocumentRecords: vi.fn(),
  listDocumentVersions: vi.fn(),
  listDocumentWarnings: vi.fn(),
  listIncomingRecords: vi.fn(),
  listOutgoingRecords: vi.fn(),
  listProjects: vi.fn(),
  listSiteLogs: vi.fn(),
  listTransferRecords: vi.fn(),
  listWbsTasks: vi.fn(),
  searchDocumentRecords: vi.fn(),
}));

vi.mock("@/lib/change-api", () => ({
  ...changeMocks,
  CHANGE_TYPE_OPTIONS: [
    { value: "design", label: "设计变更" },
    { value: "material", label: "材料变更" },
  ],
  CHANGE_STATUS_OPTIONS: [
    { value: "draft", label: "草稿" },
    { value: "approved", label: "已批准" },
  ],
  VISIT_STATUS_OPTIONS: [{ value: "draft", label: "草稿" }],
  URGENCY_OPTIONS: [{ value: "normal", label: "一般" }],
  RISK_OPTIONS: [{ value: "low", label: "低" }],
  ASSESSMENT_TYPE_OPTIONS: [{ value: "technical", label: "技术评估" }],
  EVENT_TYPE_OPTIONS: [{ value: "delay", label: "工期延误" }],
}));

vi.mock("@/lib/api-client", () => ({
  ...apiMocks,
  describeApiError: (error: unknown) => ({
    title: "请求失败",
    description: error instanceof Error ? error.message : "未知错误",
  }),
}));

vi.mock("@/lib/site-log-api", async (importOriginal) => {
  const actual = await importOriginal<Record<string, unknown>>();
  return { ...actual, listSiteLogs: apiMocks.listSiteLogs };
});

function envelope<T>(data: T) {
  return { data };
}

function changeRecord(overrides: Record<string, unknown> = {}) {
  return {
    id: "chg-1",
    project_id: "p1",
    code: "BG-P1-001",
    title: "承台尺寸调整",
    change_type: "design",
    wbs_task_id: null,
    wbs_task_code: "",
    wbs_task_name: "",
    schedule_plan_id: null,
    schedule_plan_code: "",
    contract_id: null,
    contract_code: "",
    subcontract_party_id: null,
    subcontract_party_code: "",
    subcontract_party_name: "",
    proposed_by_org: "设计院",
    proposer: "张工",
    proposed_on: "2026-02-01",
    reason: "地质条件变化",
    original_design: "原设计",
    revised_design: "新设计",
    scope: "桩基",
    affected_area: "A 区",
    planned_start_date: null,
    urgency: "normal",
    attachments: [],
    note: "",
    status: "draft",
    assessments: [],
    implemented: false,
    archived_at: null,
    created_at: "2026-12-01 10:00:00",
    updated_at: "2026-12-01 10:00:00",
    ...overrides,
  };
}

const CHANGES = [
  changeRecord(),
  changeRecord({
    id: "chg-2",
    code: "BG-P1-002",
    title: "材料替换",
    change_type: "material",
    status: "approved",
    proposed_on: "2026-01-15",
  }),
];

function documentSummary(overrides: Record<string, unknown> = {}) {
  return {
    document_id: "doc-1",
    document_code: "DOC-0001",
    document_name: "桩基施工方案",
    category_name: "施工组织设计",
    status: "approved",
    archived: false,
    archived_date: null,
    attachment_count: 2,
    note: "变更依据",
    available: true,
    ...overrides,
  };
}

function changeDetail(documents: unknown[], change = CHANGES[0]) {
  return envelope({
    change,
    visits: [],
    assessments: [],
    quantities: [],
    costs: [],
    impacts: [],
    implementation: null,
    links: [],
    events: [],
    cost_links: [],
    documents,
  });
}

function documentRecord(projectId: string, overrides: Record<string, unknown> = {}) {
  const second = projectId === "p2";
  return {
    id: second ? "doc-2" : "doc-1",
    project_id: projectId,
    doc_number: second ? "ZL-P2-001" : "ZL-P1-001",
    code: second ? "DOC-0002" : "DOC-0001",
    name: second ? "竣工图册" : "桩基施工方案",
    category_id: "cat-1",
    category_name: "施工组织设计",
    directory_id: null,
    directory_name: null,
    description: "",
    authoring_org: "华建总包",
    author: "张三",
    receiver: "李四",
    responsible_dept: "技术部",
    doc_date: "2026-12-01",
    received_date: null,
    archived_date: null,
    confidentiality: "internal",
    keywords: [],
    wbs_task_id: null,
    contract_id: null,
    quality_record_id: null,
    safety_record_id: null,
    labor_record_id: null,
    equipment_record_id: null,
    site_log_id: null,
    current_version: 1,
    status: "draft",
    attachments: [],
    note: "",
    status_events: [],
    idempotency_key: null,
    created_at: "2026-12-01 10:00:00",
    updated_at: "2026-12-01 10:00:00",
    ...overrides,
  };
}

function changeLink(overrides: Record<string, unknown> = {}) {
  return {
    change_id: "chg-1",
    code: "BG-P1-001",
    title: "承台尺寸调整",
    change_type: "design",
    status: "draft",
    proposed_on: "2026-02-01",
    project_id: "p1",
    ...overrides,
  };
}

function mockProjects() {
  apiMocks.listProjects.mockResolvedValue(
    envelope([
      { id: "p1", name: "一号项目", code: "P1", status: "active" },
      { id: "p2", name: "二号项目", code: "P2", status: "active" },
    ]),
  );
}

function mockChangeWorkspace(detailDocuments: unknown[], detail = CHANGES[0]) {
  changeMocks.listChangeRecords.mockResolvedValue(envelope(CHANGES));
  changeMocks.listVisitRecords.mockResolvedValue(envelope([]));
  changeMocks.listQuantities.mockResolvedValue(envelope([]));
  changeMocks.listCosts.mockResolvedValue(envelope([]));
  changeMocks.listImpacts.mockResolvedValue(envelope([]));
  changeMocks.listChangeEvents.mockResolvedValue(envelope([]));
  changeMocks.listCostLinks.mockResolvedValue(envelope([]));
  changeMocks.getChangeWarnings.mockResolvedValue(envelope([]));
  changeMocks.listAssessments.mockResolvedValue(envelope([]));
  changeMocks.getImplementation.mockResolvedValue(envelope(null));
  changeMocks.getArchiveCheck.mockResolvedValue(
    envelope({ change_id: "chg-1", complete: true, missing: [], checked_at: null }),
  );
  changeMocks.getChangeDetail.mockImplementation((_pid: string, changeId: string) =>
    Promise.resolve(
      changeDetail(
        detailDocuments,
        changeId === "chg-2" ? CHANGES[1] : detail,
      ),
    ),
  );
}

function mockDocumentWorkspace(projectId = "p1") {
  apiMocks.listDocumentCategories.mockResolvedValue(
    envelope([
      {
        id: "cat-1",
        project_id: projectId,
        code: "DCA-0001",
        name: "施工组织设计",
        parent_id: null,
        description: "",
        status: "active",
        status_events: [],
        idempotency_key: null,
        created_at: "2026-12-01 10:00:00",
        updated_at: "2026-12-01 10:00:00",
      },
    ]),
  );
  apiMocks.listDocumentDirectories.mockResolvedValue(envelope([]));
  apiMocks.listDocumentRecords.mockResolvedValue(envelope([documentRecord(projectId)]));
  apiMocks.listDocumentEvents.mockResolvedValue(envelope([]));
  apiMocks.listIncomingRecords.mockResolvedValue(envelope([]));
  apiMocks.listOutgoingRecords.mockResolvedValue(envelope([]));
  apiMocks.listBorrowRecords.mockResolvedValue(envelope([]));
  apiMocks.listArchiveRecords.mockResolvedValue(envelope([]));
  apiMocks.listTransferRecords.mockResolvedValue(envelope([]));
  apiMocks.listDocumentWarnings.mockResolvedValue(envelope([]));
  apiMocks.listDocumentVersions.mockResolvedValue(envelope([]));
  apiMocks.listDocumentLinks.mockResolvedValue(envelope([]));
  apiMocks.searchDocumentRecords.mockResolvedValue(envelope([]));
  apiMocks.getDocumentStatistics.mockResolvedValue(
    envelope({ total: 1, by_status: [], by_category: [] }),
  );
  apiMocks.getDocumentSiteLog.mockResolvedValue(envelope(null));
  apiMocks.listSiteLogs.mockResolvedValue(envelope({ items: [] }));
  apiMocks.listWbsTasks.mockResolvedValue(envelope([]));
  apiMocks.getDocumentChangeRecords.mockResolvedValue(envelope([]));
}

async function openChangeEvidence() {
  render(<ChangeWorkspace />);
  await screen.findByRole("tablist", { name: "变更签证管理分区" });
  await waitFor(() => expect(screen.queryByText("正在加载变更数据…")).toBeNull());
  fireEvent.click(screen.getByRole("tab", { name: "关联资料与归档" }));
  await waitFor(() =>
    expect(screen.getByRole("tab", { name: "关联资料与归档" }).getAttribute("aria-selected")).toBe(
      "true",
    ),
  );
  const panel = await screen.findByRole("tabpanel");
  return within(panel).getByRole("region", { name: "变更关联资料" });
}

/** 打开资料档案分区并返回「关联工程变更」区域；项目切换后可复用，不再重复渲染。 */
async function openDocumentChangeCard(expectedProjectId = "p1", expectedDocumentId = "doc-1") {
  await screen.findByRole("tabpanel");
  fireEvent.click(screen.getByRole("tab", { name: "资料档案" }));
  await waitFor(() =>
    expect(screen.getByRole("tab", { name: "资料档案" }).getAttribute("aria-selected")).toBe(
      "true",
    ),
  );
  const panel = await screen.findByRole("tabpanel");
  const card = await within(panel).findByRole("region", { name: "关联工程变更" });
  await waitFor(() =>
    expect(apiMocks.getDocumentChangeRecords).toHaveBeenCalledWith(
      expectedProjectId,
      expectedDocumentId,
    ),
  );
  return card;
}

async function openDocumentDetail(expectedProjectId = "p1", expectedDocumentId = "doc-1") {
  render(<DocumentWorkspace />);
  await waitFor(() =>
    expect(apiMocks.listDocumentRecords).toHaveBeenCalledWith(expectedProjectId),
  );
  return openDocumentChangeCard(expectedProjectId, expectedDocumentId);
}

beforeEach(() => {
  Object.values(changeMocks).forEach((mock) => mock.mockReset());
  Object.values(apiMocks).forEach((mock) => mock.mockReset());
  mockProjects();
  mockDocumentWorkspace();
  window.history.replaceState({}, "", "/");
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
  window.history.replaceState({}, "", "/");
});

describe("工程变更详情关联工程资料", () => {
  it("展示单份资料的编号、名称、分类、状态、归档与附件数量", async () => {
    mockChangeWorkspace([documentSummary()]);
    const region = await openChangeEvidence();
    const card = await within(region).findByRole("region", { name: "关联工程资料" });
    expect(within(card).getByText("DOC-0001 桩基施工方案")).toBeTruthy();
    expect(within(card).getByText("施工组织设计")).toBeTruthy();
    expect(within(card).getByText("已批准")).toBeTruthy();
    expect(within(card).getByText("未归档")).toBeTruthy();
    expect(within(card).getByText("2")).toBeTruthy();
    expect(changeMocks.getChangeDetail).toHaveBeenCalledWith("p1", "chg-1");
  });

  it("展示多份资料并保留附件顺序", async () => {
    mockChangeWorkspace([
      documentSummary(),
      documentSummary({ document_id: "doc-9", document_code: "DOC-0009", document_name: "地质勘察报告" }),
    ]);
    const region = await openChangeEvidence();
    const card = await within(region).findByRole("region", { name: "关联工程资料" });
    const items = within(card).getAllByRole("listitem");
    expect(items.map((item) => item.textContent)).toEqual([
      expect.stringContaining("DOC-0001 桩基施工方案"),
      expect.stringContaining("DOC-0009 地质勘察报告"),
    ]);
  });

  it("无关联资料时展示明确空状态", async () => {
    mockChangeWorkspace([]);
    const region = await openChangeEvidence();
    const card = await within(region).findByRole("region", { name: "关联工程资料" });
    expect(within(card).getByText("该工程变更未关联工程资料。")).toBeTruthy();
  });

  it("关联资料加载失败时展示真实错误而不是空状态", async () => {
    mockChangeWorkspace([]);
    changeMocks.getChangeDetail.mockRejectedValue(new Error("资料摘要服务不可用"));
    const region = await openChangeEvidence();
    const card = await within(region).findByRole("region", { name: "关联工程资料" });
    expect(await within(card).findByRole("alert")).toHaveTextContent(
      "关联工程资料加载失败：资料摘要服务不可用",
    );
    expect(within(card).queryByText("该工程变更未关联工程资料。")).toBeNull();
  });

  it("资料缺失时明确提示不可用，不伪造分类与状态", async () => {
    mockChangeWorkspace([
      documentSummary({
        available: false,
        category_name: "",
        status: "",
        attachment_count: 0,
        archived: false,
      }),
    ]);
    const region = await openChangeEvidence();
    const card = await within(region).findByRole("region", { name: "关联工程资料" });
    expect(await within(card).findByRole("alert")).toHaveTextContent("资料不可用：DOC-0001");
    expect(within(card).queryByText("施工组织设计")).toBeNull();
    expect(within(card).getAllByText("不可用").length).toBeGreaterThanOrEqual(4);
  });

  it("关联资料可跳转到资料详情并保留项目", async () => {
    mockChangeWorkspace([documentSummary()]);
    const region = await openChangeEvidence();
    const card = await within(region).findByRole("region", { name: "关联工程资料" });
    const link = within(card).getByRole("link", { name: "DOC-0001 桩基施工方案" });
    expect(link).toHaveAttribute("href", "/documents?projectId=p1&documentId=doc-1");
  });

  it("切换选择变更后展示该变更的资料并丢弃旧请求结果", async () => {
    mockChangeWorkspace([documentSummary()]);
    const region = await openChangeEvidence();
    await within(region).findByRole("region", { name: "关联工程资料" });
    changeMocks.getChangeDetail.mockImplementation((_pid: string, changeId: string) =>
      Promise.resolve(
        changeDetail(
          changeId === "chg-2"
            ? [documentSummary({ document_id: "doc-2", document_code: "DOC-0002", document_name: "竣工图册" })]
            : [documentSummary()],
          changeId === "chg-2" ? CHANGES[1] : CHANGES[0],
        ),
      ),
    );
    fireEvent.change(within(region).getByLabelText("选择工程变更"), { target: { value: "chg-2" } });
    const card = await within(region).findByRole("region", { name: "关联工程资料" });
    await waitFor(() => expect(within(card).getByText("DOC-0002 竣工图册")).toBeTruthy());
    expect(within(card).queryByText("DOC-0001 桩基施工方案")).toBeNull();
  });

  it("深链 ?projectId=&changeId= 自动切换项目并定位目标变更", async () => {
    window.history.replaceState({}, "", "/changes?projectId=p2&changeId=chg-2");
    mockChangeWorkspace([documentSummary({ document_id: "doc-2" })]);
    render(<ChangeWorkspace />);
    await waitFor(() => expect(changeMocks.listChangeRecords).toHaveBeenCalledWith("p2", { page: 1, limit: 100 }));
    const panel = await screen.findByRole("tabpanel");
    const region = within(panel).getByRole("region", { name: "变更关联资料" });
    await waitFor(() =>
      expect((within(region).getByLabelText("选择工程变更") as HTMLSelectElement).value).toBe("chg-2"),
    );
    await waitFor(() => expect(changeMocks.getChangeDetail).toHaveBeenCalledWith("p2", "chg-2"));
  });

  it("深链目标不存在时明确提示而不是跳到其他变更", async () => {
    window.history.replaceState({}, "", "/changes?projectId=p1&changeId=chg-missing");
    mockChangeWorkspace([documentSummary()]);
    render(<ChangeWorkspace />);
    const panel = await screen.findByRole("tabpanel");
    const region = within(panel).getByRole("region", { name: "变更关联资料" });
    expect(
      await within(region).findByText("未在当前项目找到指定的工程变更（chg-missing）。"),
    ).toBeTruthy();
    // 不得静默回落到第一条变更的资料摘要
    expect(within(region).queryByRole("region", { name: "关联工程资料" })).toBeNull();
  });

  it("移除附件后刷新展示最新状态，不残留旧关联", async () => {
    mockChangeWorkspace([documentSummary()]);
    const region = await openChangeEvidence();
    await within(region).findByRole("region", { name: "关联工程资料" });
    changeMocks.getChangeDetail.mockResolvedValue(changeDetail([]));
    fireEvent.change(within(region).getByLabelText("选择工程变更"), { target: { value: "chg-2" } });
    const card = await within(region).findByRole("region", { name: "关联工程资料" });
    await waitFor(() => expect(within(card).getByText("该工程变更未关联工程资料。")).toBeTruthy());
    expect(within(card).queryByText("DOC-0001 桩基施工方案")).toBeNull();
  });
});

describe("工程资料详情关联工程变更", () => {
  it("展示关联变更的编号、标题、类型、状态与提出日期", async () => {
    apiMocks.getDocumentChangeRecords.mockResolvedValue(envelope([changeLink()]));
    const card = await openDocumentDetail();
    const inner = await within(card).findByRole("listitem");
    expect(within(inner).getByText("BG-P1-001 承台尺寸调整")).toBeTruthy();
    expect(within(inner).getByText("设计变更")).toBeTruthy();
    expect(within(inner).getByText("草稿")).toBeTruthy();
    expect(within(inner).getByText("2026-02-01")).toBeTruthy();
    expect(apiMocks.getDocumentChangeRecords).toHaveBeenCalledWith("p1", "doc-1");
  });

  it("一份资料关联多个变更时全部展示", async () => {
    apiMocks.getDocumentChangeRecords.mockResolvedValue(
      envelope([
        changeLink(),
        changeLink({ change_id: "chg-2", code: "BG-P1-002", title: "材料替换", change_type: "material", status: "approved", proposed_on: "2026-01-15" }),
      ]),
    );
    const card = await openDocumentDetail();
    await waitFor(() => expect(within(card).getAllByRole("listitem")).toHaveLength(2));
    expect(within(card).getByText("BG-P1-002 材料替换")).toBeTruthy();
    expect(within(card).getByText("材料变更")).toBeTruthy();
    expect(within(card).getByText("已批准")).toBeTruthy();
  });

  it("关联变更可跳转到工程变更详情并保留项目", async () => {
    apiMocks.getDocumentChangeRecords.mockResolvedValue(envelope([changeLink()]));
    const card = await openDocumentDetail();
    const link = await within(card).findByRole("link", { name: "BG-P1-001 承台尺寸调整" });
    expect(link).toHaveAttribute("href", "/changes?projectId=p1&changeId=chg-1");
  });

  it("未被引用时展示明确空状态", async () => {
    const card = await openDocumentDetail();
    expect(await within(card).findByText("该资料未被任何工程变更引用。")).toBeTruthy();
  });

  it("查询失败时展示错误而不是空状态", async () => {
    apiMocks.getDocumentChangeRecords.mockRejectedValue(new Error("反向查询服务不可用"));
    const card = await openDocumentDetail();
    expect(await within(card).findByRole("alert")).toHaveTextContent(
      "关联工程变更加载失败：反向查询服务不可用",
    );
    expect(within(card).queryByText("该资料未被任何工程变更引用。")).toBeNull();
  });

  it("切换项目后只加载当前项目的关联变更", async () => {
    apiMocks.getDocumentChangeRecords.mockResolvedValue(envelope([changeLink()]));
    await openDocumentDetail();
    await waitFor(() =>
      expect(apiMocks.getDocumentChangeRecords).toHaveBeenCalledWith("p1", "doc-1"),
    );
    apiMocks.listDocumentRecords.mockImplementation((pid: string) =>
      Promise.resolve(envelope([documentRecord(pid)])),
    );
    apiMocks.getDocumentChangeRecords.mockImplementation((pid: string) =>
      Promise.resolve(envelope(pid === "p1" ? [changeLink()] : [])),
    );
    fireEvent.change(screen.getByLabelText("选择项目"), { target: { value: "p2" } });
    await waitFor(() => expect(apiMocks.listDocumentRecords).toHaveBeenCalledWith("p2"));
    // 项目切换会回到资料总览，需重新进入资料档案
    const card = await openDocumentChangeCard("p2", "doc-2");
    expect(within(card).getByText("该资料未被任何工程变更引用。")).toBeTruthy();
    expect(apiMocks.getDocumentChangeRecords).not.toHaveBeenCalledWith("p2", "doc-1");
  });

  it("旧项目返回的迟到结果不得污染当前项目", async () => {
    let resolveOld: (value: unknown) => void = () => {};
    const oldPending = new Promise((resolve) => {
      resolveOld = resolve;
    });
    apiMocks.getDocumentChangeRecords.mockImplementationOnce(() => oldPending);
    const card = await openDocumentDetail();
    expect(await within(card).findByText("正在加载关联工程变更…")).toBeTruthy();
    apiMocks.listDocumentRecords.mockImplementation((pid: string) =>
      Promise.resolve(envelope([documentRecord(pid)])),
    );
    fireEvent.change(screen.getByLabelText("选择项目"), { target: { value: "p2" } });
    await waitFor(() => expect(apiMocks.listDocumentRecords).toHaveBeenCalledWith("p2"));
    apiMocks.getDocumentChangeRecords.mockResolvedValue(envelope([]));
    const current = await openDocumentChangeCard("p2", "doc-2");
    resolveOld(envelope([changeLink({ title: "旧项目残留变更" })]));
    await waitFor(() =>
      expect(within(current).getByText("该资料未被任何工程变更引用。")).toBeTruthy(),
    );
    expect(within(current).queryByText("旧项目残留变更")).toBeNull();
  });
});
