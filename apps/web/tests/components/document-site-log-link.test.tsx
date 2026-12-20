import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";

import { DocumentWorkspace } from "@/app/(app)/documents/documents-workspace";
import { SiteLogsWorkspace } from "@/app/(app)/site-logs/site-logs-workspace";

/** P1-INTEGRATION-013：工程资料档案与施工日志证据联动前端专项测试。 */

const apiMocks = vi.hoisted(() => ({
  addDocumentVersion: vi.fn(),
  checkDocumentArchive: vi.fn(),
  createDocumentRecord: vi.fn(),
  getDocumentSiteLog: vi.fn(),
  getDocumentChangeRecords: vi.fn(),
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
  listTransferRecords: vi.fn(),
  runDocumentAction: vi.fn(),
  searchDocumentRecords: vi.fn(),
  updateDocumentRecord: vi.fn(),
  listWbsTasks: vi.fn(),
  // 资料分区通过 site-log-api 加载施工日志选项，与施工日志工作台共用同一份 mock。
  listSiteLogs: vi.fn(),
}));

const siteLogMocks = vi.hoisted(() => ({
  addAttachment: vi.fn(),
  addWorkItem: vi.fn(),
  archiveSiteLog: vi.fn(),
  createSiteLog: vi.fn(),
  getSiteLog: vi.fn(),
  getSiteLogStatistics: vi.fn(),
  linkSiteLogWbsTasks: vi.fn(),
  removeAttachment: vi.fn(),
  removeWorkItem: vi.fn(),
  returnSiteLog: vi.fn(),
  setCoordination: vi.fn(),
  setEquipmentRecords: vi.fn(),
  setLaborRecords: vi.fn(),
  setMaterialRecords: vi.fn(),
  setQualitySafety: vi.fn(),
  submitSiteLog: vi.fn(),
  unlinkSiteLogWbsTask: vi.fn(),
  updateSiteLog: vi.fn(),
}));

vi.mock("@/lib/api-client", () => ({
  ...apiMocks,
  describeApiError: (error: unknown) => ({
    title: "请求失败",
    description: error instanceof Error ? error.message : "未知错误",
  }),
}));

vi.mock("@/lib/site-log-api", () => ({
  ...siteLogMocks,
  listSiteLogs: apiMocks.listSiteLogs,
}));

function envelope<T>(data: T) {
  return { data };
}

function projects() {
  return envelope([
    { id: "p1", code: "PRJ-001", name: "示例项目", status: "active" },
    { id: "p2", code: "PRJ-002", name: "第二个项目", status: "active" },
  ]);
}

function siteLogItem(projectId: string) {
  const second = projectId === "p2";
  return {
    id: second ? "log-2" : "log-1",
    project_id: projectId,
    log_no: second ? "SL-20261218-002" : "SL-20261217-001",
    log_date: second ? "2026-12-18" : "2026-12-17",
    construction_location: second ? "B 区主体" : "A 区基坑",
    title: second ? "二层主体施工" : "基坑开挖",
    status: "draft",
  };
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
    subcontract_party_id: null,
    quality_record_id: null,
    safety_record_id: null,
    equipment_record_id: null,
    labor_record_id: null,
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

function siteLogDocument(projectId: string, overrides: Record<string, unknown> = {}) {
  const second = projectId === "p2";
  return {
    document_id: second ? "doc-2" : "doc-1",
    code: second ? "DOC-0002" : "DOC-0001",
    doc_number: second ? "ZL-P2-001" : "ZL-P1-001",
    name: second ? "竣工图册" : "桩基施工方案",
    category_name: "施工组织设计",
    status: "draft",
    attachment_count: 0,
    attachment_name: "",
    archived_date: null,
    created_at: "2026-12-01 10:00:00",
    ...overrides,
  };
}

function sourceLogBrief(projectId: string) {
  const second = projectId === "p2";
  return {
    log_id: second ? "log-2" : "log-1",
    log_no: second ? "SL-20261218-002" : "SL-20261217-001",
    log_date: second ? "2026-12-18" : "2026-12-17",
    construction_location: second ? "B 区主体" : "A 区基坑",
    content_summary: second ? "二层主体施工" : "基坑开挖",
    project_id: projectId,
  };
}

function setDocumentData(projectId: string, records: unknown[]) {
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
  apiMocks.listDocumentRecords.mockResolvedValue(envelope(records));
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
    envelope({ total: records.length, by_status: [], by_category: [] }),
  );
  apiMocks.listSiteLogs.mockResolvedValue(envelope({ items: [siteLogItem(projectId)] }));
}

async function renderDocuments(expectedProjectId = "p1") {
  render(<DocumentWorkspace />);
  await waitFor(() =>
    expect(apiMocks.listDocumentRecords).toHaveBeenCalledWith(expectedProjectId),
  );
  return screen.findByRole("tabpanel");
}

/** 分区切换会重建 tabpanel，必须在点击后重新取面板节点。 */
async function openTab(name: string): Promise<HTMLElement> {
  fireEvent.click(screen.getByRole("tab", { name }));
  await waitFor(() =>
    expect(screen.getByRole("tab", { name }).getAttribute("aria-selected")).toBe("true"),
  );
  return screen.findByRole("tabpanel");
}

function setDocumentDefaults() {
  apiMocks.listProjects.mockResolvedValue(projects());
  setDocumentData("p1", [documentRecord("p1")]);
  apiMocks.getDocumentSiteLog.mockResolvedValue(envelope(null));
  apiMocks.getDocumentChangeRecords.mockResolvedValue(envelope([]));
  for (const mock of [
    apiMocks.createDocumentRecord,
    apiMocks.updateDocumentRecord,
    apiMocks.runDocumentAction,
    apiMocks.addDocumentVersion,
    apiMocks.checkDocumentArchive,
  ]) {
    mock.mockResolvedValue({ id: "created-1" });
  }
}

describe("工程资料档案选择施工日志", () => {
  beforeEach(() => {
    window.history.pushState({}, "", "/");
    vi.resetAllMocks();
    setDocumentDefaults();
  });

  afterEach(() => {
    cleanup();
  });

  it("登记资料时选择当前项目施工日志并提交 site_log_id", async () => {
    await renderDocuments();
    const panel = await openTab("资料档案");
    const form = within(panel).getByRole("form", { name: "资料档案新增表单" });
    fireEvent.change(within(form).getByLabelText("资料编号"), {
      target: { value: "ZL-2026-013" },
    });
    fireEvent.change(within(form).getByLabelText("资料名称"), {
      target: { value: "基坑验收记录" },
    });
    fireEvent.change(within(form).getByLabelText("资料类型"), { target: { value: "cat-1" } });
    await waitFor(() =>
      expect(
        within(within(form).getByLabelText("来源施工日志")).getByRole("option", {
          name: /SL-20261217-001/,
        }),
      ).toBeTruthy(),
    );
    fireEvent.change(within(form).getByLabelText("来源施工日志"), { target: { value: "log-1" } });
    fireEvent.click(within(form).getByRole("button", { name: "登记资料" }));
    await waitFor(() =>
      expect(apiMocks.createDocumentRecord).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({ site_log_id: "log-1" }),
      ),
    );
  });

  it("编辑资料时回显已有施工日志并可解除关联", async () => {
    setDocumentData("p1", [documentRecord("p1", { site_log_id: "log-1" })]);
    await renderDocuments();
    const panel = await openTab("资料档案");
    fireEvent.click(within(panel).getByRole("button", { name: "编辑-doc-1" }));
    const form = within(panel).getByRole("form", { name: "资料档案编辑表单" });
    await waitFor(() =>
      expect((within(form).getByLabelText("来源施工日志") as HTMLSelectElement).value).toBe(
        "log-1",
      ),
    );
    fireEvent.change(within(form).getByLabelText("来源施工日志"), { target: { value: "" } });
    fireEvent.click(within(form).getByRole("button", { name: "保存修改" }));
    await waitFor(() =>
      expect(apiMocks.updateDocumentRecord).toHaveBeenCalledWith(
        "p1",
        "doc-1",
        expect.objectContaining({ site_log_id: null }),
      ),
    );
  });

  it("资料档案列表展示来源施工日志并跳转日志详情", async () => {
    setDocumentData("p1", [documentRecord("p1", { site_log_id: "log-1" })]);
    await renderDocuments();
    const panel = await openTab("资料档案");
    const link = within(panel).getAllByRole("link", { name: "查看施工日志" })[0];
    expect(link.getAttribute("href")).toBe("/site-logs?projectId=p1&logId=log-1");
  });

  it("施工日志选项加载失败时展示真实错误", async () => {
    apiMocks.listSiteLogs.mockRejectedValue(new Error("施工日志服务不可用"));
    await renderDocuments();
    const panel = await openTab("资料档案");
    await waitFor(() =>
      expect(within(panel).getByRole("alert").textContent).toContain("施工日志服务不可用"),
    );
  });

  it("切换项目后施工日志选项只加载当前项目日志", async () => {
    await renderDocuments();
    await openTab("资料档案");
    await waitFor(() => expect(apiMocks.listSiteLogs).toHaveBeenCalledWith("p1", expect.anything()));
    apiMocks.listSiteLogs.mockClear();
    fireEvent.change(screen.getByLabelText("选择项目"), { target: { value: "p2" } });
    await waitFor(() => expect(apiMocks.listSiteLogs).toHaveBeenCalledWith("p2", expect.anything()));
    const calls = apiMocks.listSiteLogs.mock.calls.map((call) => call[0]);
    expect(calls).not.toContain("p1");
  });

  it("资料详情来源施工日志区域展示摘要并可跳转", async () => {
    setDocumentData("p1", [documentRecord("p1", { site_log_id: "log-1" })]);
    apiMocks.getDocumentSiteLog.mockResolvedValue(envelope(sourceLogBrief("p1")));
    await renderDocuments();
    const panel = await openTab("资料档案");
    const evidence = await within(panel).findByRole("region", { name: "来源施工日志" });
    await waitFor(() => expect(within(evidence).getByText("SL-20261217-001")).toBeTruthy());
    expect(within(evidence).getByText("A 区基坑")).toBeTruthy();
    const link = within(evidence).getByRole("link", { name: /查看施工日志/ });
    expect(link.getAttribute("href")).toBe("/site-logs?projectId=p1&logId=log-1");
    expect(apiMocks.getDocumentSiteLog).toHaveBeenCalledWith("p1", "doc-1");
  });

  it("未关联施工日志时展示明确空状态", async () => {
    await renderDocuments();
    const panel = await openTab("资料档案");
    const evidence = await within(panel).findByRole("region", { name: "来源施工日志" });
    await waitFor(() => expect(within(evidence).getByText("该资料未关联施工日志。")).toBeTruthy());
    expect(within(evidence).queryByRole("link")).toBeNull();
  });

  it("来源施工日志加载失败时展示真实错误而不是空状态", async () => {
    setDocumentData("p1", [documentRecord("p1", { site_log_id: "log-1" })]);
    apiMocks.getDocumentSiteLog.mockRejectedValue(new Error("来源日志服务不可用"));
    await renderDocuments();
    const panel = await openTab("资料档案");
    const evidence = await within(panel).findByRole("region", { name: "来源施工日志" });
    await waitFor(() =>
      expect(within(evidence).getByRole("alert").textContent).toContain("来源日志服务不可用"),
    );
    expect(within(evidence).queryByText("该资料未关联施工日志。")).toBeNull();
  });

  it("深链 ?projectId=&documentId= 定位资料并展示来源施工日志", async () => {
    window.history.pushState({}, "", "/documents?projectId=p1&documentId=doc-1");
    const panel = await renderDocuments();
    expect(screen.getByRole("tab", { name: "资料档案" }).getAttribute("aria-selected")).toBe(
      "true",
    );
    const select = within(panel).getByLabelText("选择资料") as HTMLSelectElement;
    await waitFor(() => expect(select.value).toBe("doc-1"));
    const evidence = await within(panel).findByRole("region", { name: "来源施工日志" });
    await waitFor(() => expect(within(evidence).getByText("该资料未关联施工日志。")).toBeTruthy());
    expect(apiMocks.getDocumentSiteLog).toHaveBeenCalledWith("p1", "doc-1");
  });

  it("深链资料不在当前项目时给出明确提示", async () => {
    window.history.pushState({}, "", "/documents?projectId=p1&documentId=doc-missing");
    const panel = await renderDocuments();
    const alert = await within(panel).findByRole("alert");
    expect(alert.textContent).toContain("doc-missing");
  });
});

describe("施工日志详情关联工程资料", () => {
  function detail(projectId: string, documents: unknown[]) {
    return {
      ...siteLogItem(projectId),
      weather: "晴",
      temperature: "12℃",
      construction_team: "钢筋一班",
      overview: "完成基坑开挖。",
      supervisor_note: "",
      wbs_task_ids: [],
      wbs_tasks: [],
      testing_samples: [],
      safety_inspections: [],
      safety_issues: [],
      subcontract_records: [],
      documents,
      work_items: [],
      labor_records: [],
      equipment_records: [],
      material_records: [],
      quality_safety: [],
      coordination: [],
      attachments: [],
      events: [],
      created_at: "2026-12-17 08:00:00",
      updated_at: "2026-12-17 08:00:00",
    };
  }

  async function renderSiteLogs(projectId: string, documents: unknown[]) {
    apiMocks.listProjects.mockResolvedValue(projects());
    const item = detail(projectId, documents);
    apiMocks.listSiteLogs.mockResolvedValue(envelope({ items: [item] }));
    siteLogMocks.getSiteLog.mockResolvedValue(envelope(item));
    siteLogMocks.getSiteLogStatistics.mockResolvedValue(
      envelope({ total: 1, draft: 1, submitted: 0, returned: 0, archived: 0 }),
    );
    apiMocks.listWbsTasks.mockResolvedValue(envelope([]));
    render(<SiteLogsWorkspace />);
    await screen.findByRole("tablist", { name: "施工日志与现场日报分区" });
    await waitFor(() => expect(screen.queryByText("正在加载施工日志…")).toBeNull());
    return screen.findByRole("region", { name: "关联工程资料" });
  }

  beforeEach(() => {
    window.history.pushState({}, "", "/");
    vi.resetAllMocks();
  });

  afterEach(() => {
    cleanup();
  });

  it("施工日志展示单条关联工程资料并可跳转资料详情", async () => {
    const card = await renderSiteLogs("p1", [siteLogDocument("p1")]);
    expect(within(card).getByText("只读摘要 · 1 条")).toBeTruthy();
    expect(within(card).getByText("ZL-P1-001")).toBeTruthy();
    expect(within(card).getByText("桩基施工方案")).toBeTruthy();
    const link = within(card).getByRole("link", { name: "查看工程资料 ZL-P1-001" });
    expect(link.getAttribute("href")).toBe("/documents?projectId=p1&documentId=doc-1");
  });

  it("施工日志展示多条关联工程资料", async () => {
    const card = await renderSiteLogs("p1", [
      siteLogDocument("p1"),
      siteLogDocument("p1", {
        document_id: "doc-9",
        doc_number: "ZL-P1-009",
        name: "钢筋隐蔽记录",
      }),
    ]);
    expect(within(card).getByText("只读摘要 · 2 条")).toBeTruthy();
    expect(within(card).getByText("钢筋隐蔽记录")).toBeTruthy();
  });

  it("无关联工程资料时展示明确空状态", async () => {
    const card = await renderSiteLogs("p1", []);
    expect(within(card).getByText("该施工日志暂无关联的工程资料。")).toBeTruthy();
    expect(within(card).queryByRole("table")).toBeNull();
  });

  it("关联工程资料加载失败时展示真实错误而不是空状态", async () => {
    apiMocks.listProjects.mockResolvedValue(projects());
    apiMocks.listSiteLogs.mockResolvedValue(envelope({ items: [siteLogItem("p1")] }));
    siteLogMocks.getSiteLog.mockRejectedValue(new Error("关联资料服务不可用"));
    siteLogMocks.getSiteLogStatistics.mockResolvedValue(envelope({ total: 0 }));
    apiMocks.listWbsTasks.mockResolvedValue(envelope([]));
    render(<SiteLogsWorkspace />);

    const alert = await screen.findByText(/施工日志数据加载失败/);
    expect(alert.textContent).toContain("关联资料服务不可用");
    expect(screen.queryByText("该施工日志暂无关联的工程资料。")).toBeNull();
  });

  it("切换项目后不显示其他项目的关联工程资料", async () => {
    const card = await renderSiteLogs("p1", [siteLogDocument("p1")]);
    expect(within(card).getByText("ZL-P1-001")).toBeTruthy();

    cleanup();
    const second = await renderSiteLogs("p2", []);
    expect(within(second).queryByText("ZL-P1-001")).toBeNull();
    expect(within(second).getByText("该施工日志暂无关联的工程资料。")).toBeTruthy();
  });

  it("深链 ?projectId=&logId= 定位施工日志并展示关联工程资料", async () => {
    window.history.pushState({}, "", "/site-logs?projectId=p1&logId=log-1");
    const card = await renderSiteLogs("p1", [
      siteLogDocument("p1", { doc_number: "ZL-P1-DEEP" }),
    ]);
    expect(within(card).getByText("ZL-P1-DEEP")).toBeTruthy();
    expect(siteLogMocks.getSiteLog).toHaveBeenCalledWith("p1", "log-1");
  });
});
