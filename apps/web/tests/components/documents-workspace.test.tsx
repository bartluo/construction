import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";

import { DocumentWorkspace } from "@/app/(app)/documents/documents-workspace";

const apiMocks = vi.hoisted(() => ({
  acknowledgeOutgoingRecord: vi.fn(),
  addDocumentVersion: vi.fn(),
  approveBorrowRecord: vi.fn(),
  checkDocumentArchive: vi.fn(),
  createBorrowRecord: vi.fn(),
  createDocumentCategory: vi.fn(),
  createDocumentDirectory: vi.fn(),
  createDocumentRecord: vi.fn(),
  createIncomingRecord: vi.fn(),
  createOutgoingRecord: vi.fn(),
  createTransferRecord: vi.fn(),
  deleteDocumentDirectory: vi.fn(),
  disableDocumentCategory: vi.fn(),
  disableDocumentDirectory: vi.fn(),
  handOverTransferRecord: vi.fn(),
  issueOutgoingRecord: vi.fn(),
  lendBorrowRecord: vi.fn(),
  listArchiveRecords: vi.fn(),
  listBorrowRecords: vi.fn(),
  listDocumentCategories: vi.fn(),
  listDocumentDirectories: vi.fn(),
  listDocumentEvents: vi.fn(),
  listDocumentLinks: vi.fn(),
  listDocumentRecords: vi.fn(),
  listDocumentVersions: vi.fn(),
  listDocumentWarnings: vi.fn(),
  getDocumentStatistics: vi.fn(),
  getDocumentSiteLog: vi.fn(),
  getDocumentChangeRecords: vi.fn(),
  listSiteLogs: vi.fn(),
  searchDocumentRecords: vi.fn(),
  listIncomingRecords: vi.fn(),
  listOutgoingRecords: vi.fn(),
  listProjects: vi.fn(),
  listTransferRecords: vi.fn(),
  receiveIncomingRecord: vi.fn(),
  receiveTransferRecord: vi.fn(),
  rejectBorrowRecord: vi.fn(),
  returnBorrowRecord: vi.fn(),
  runDocumentAction: vi.fn(),
  updateDocumentCategory: vi.fn(),
  updateDocumentDirectory: vi.fn(),
  updateDocumentRecord: vi.fn(),
  uploadDocumentFile: vi.fn(),
}));

vi.mock("@/lib/api-client", () => ({
  ...apiMocks,
  describeApiError: (error: unknown) => ({
    title: "请求失败",
    description: error instanceof Error ? error.message : "未知错误",
  }),
}));

vi.mock("@/lib/site-log-api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/site-log-api")>();
  return { ...actual, listSiteLogs: apiMocks.listSiteLogs };
});

const SECTION_NAMES = [
  "资料总览",
  "资料分类与目录",
  "资料档案",
  "文件版本管理",
  "资料审批",
  "收文管理",
  "发文管理",
  "资料借阅",
  "资料归档",
  "资料移交",
  "资料检索",
  "统计与预警",
] as const;

function envelope<T>(data: T) {
  return { data };
}

function statusEvent(action: string, toStatus: string, at = "2026-12-01 10:00:00") {
  return {
    id: `${action}-1`,
    document_id: "doc-1",
    action,
    from_status: null,
    to_status: toStatus,
    operator: "演示用户",
    note: "",
    created_at: at,
  };
}

function mockDocumentData(projectId: string, status = "draft") {
  const isSecond = projectId === "p2";
  const categoryName = isSecond ? "竣工验收资料" : "施工组织设计";
  const docNumber = isSecond ? "ZL-P2-001" : "ZL-P1-001";
  const docName = isSecond ? "竣工图册" : "桩基施工方案";

  apiMocks.listDocumentCategories.mockResolvedValue(
    envelope([
      {
        id: "cat-1",
        project_id: projectId,
        code: "DCA-0001",
        name: categoryName,
        parent_id: null,
        description: "分类说明",
        status: "active",
        status_events: [statusEvent("create", "active")],
        idempotency_key: null,
        created_at: "2026-12-01 10:00:00",
        updated_at: "2026-12-01 10:00:00",
      },
    ]),
  );

  apiMocks.listDocumentDirectories.mockResolvedValue(
    envelope([
      {
        id: "dir-1",
        project_id: projectId,
        code: "DDI-0001",
        name: "主体结构目录",
        category_id: "cat-1",
        category_name: categoryName,
        parent_id: null,
        description: "",
        status: "active",
        status_events: [statusEvent("create", "active")],
        idempotency_key: null,
        created_at: "2026-12-01 10:00:00",
        updated_at: "2026-12-01 10:00:00",
      },
    ]),
  );

  apiMocks.listDocumentRecords.mockResolvedValue(
    envelope([
      {
        id: "doc-1",
        project_id: projectId,
        doc_number: docNumber,
        code: "DOC-0001",
        name: docName,
        category_id: "cat-1",
        category_name: categoryName,
        directory_id: "dir-1",
        directory_name: "主体结构目录",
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
        status,
        attachments: [],
        note: "",
        status_events: [statusEvent("create", status)],
        idempotency_key: null,
        created_at: "2026-12-01 10:00:00",
        updated_at: "2026-12-01 10:00:00",
      },
    ]),
  );

  apiMocks.listDocumentEvents.mockResolvedValue(envelope([statusEvent("create", "draft")]));
  apiMocks.getDocumentSiteLog.mockResolvedValue(envelope(null));
  apiMocks.getDocumentChangeRecords.mockResolvedValue(envelope([]));
  apiMocks.listSiteLogs.mockResolvedValue(envelope({ items: [] }));

  apiMocks.listIncomingRecords.mockResolvedValue(
    envelope([
      {
        id: "in-1",
        project_id: projectId,
        code: "DIN-0001",
        title: "监理来文",
        sender: "监理单位",
        received_date: "2026-12-01",
        doc_date: null,
        document_id: null,
        urgent: false,
        status: "registered",
        received_by: "",
        received_at: null,
        note: "",
        status_events: [],
        created_at: "2026-12-01 10:00:00",
        updated_at: "2026-12-01 10:00:00",
      },
    ]),
  );

  apiMocks.listOutgoingRecords.mockResolvedValue(
    envelope([
      {
        id: "out-1",
        project_id: projectId,
        code: "DOU-0001",
        title: "报验申请",
        recipient: "建设单位",
        issue_date: "2026-12-01",
        document_id: null,
        urgent: false,
        status: "draft",
        issued_at: null,
        acknowledged_at: null,
        acknowledge_note: "",
        note: "",
        status_events: [],
        created_at: "2026-12-01 10:00:00",
        updated_at: "2026-12-01 10:00:00",
      },
    ]),
  );

  apiMocks.listBorrowRecords.mockResolvedValue(
    envelope([
      {
        id: "brw-1",
        project_id: projectId,
        code: "DBR-0001",
        document_id: "doc-1",
        document_code: docNumber,
        document_name: docName,
        borrower: "王五",
        department: "技术部",
        purpose: "查阅图纸",
        planned_return_date: "2026-12-20",
        status: "requested",
        approver: "",
        approved_at: null,
        approval_comment: "",
        lent_at: null,
        returned_at: null,
        return_note: "",
        overdue: false,
        note: "",
        status_events: [],
        created_at: "2026-12-01 10:00:00",
        updated_at: "2026-12-01 10:00:00",
      },
    ]),
  );

  apiMocks.listArchiveRecords.mockResolvedValue(
    envelope([
      {
        id: "arc-1",
        project_id: projectId,
        code: "DAR-0001",
        document_id: "doc-1",
        document_code: docNumber,
        document_name: docName,
        category_name: "专项施工方案",
        check_status: "failed",
        items: [
          { key: "version", label: "存在文件版本", passed: false, detail: "尚未登记任何文件版本" },
        ],
        missing_keys: ["version"],
        completeness_rate: 0.75,
        locked: false,
        checked_by: "资料员",
        checked_at: "2026-12-02 09:00:00",
        archived_at: null,
        note: "",
        status_events: [],
        created_at: "2026-12-02 09:00:00",
        updated_at: "2026-12-02 09:00:00",
      },
    ]),
  );

  apiMocks.listTransferRecords.mockResolvedValue(
    envelope([
      {
        id: "tr-1",
        project_id: projectId,
        code: "DTR-0001",
        title: "竣工资料移交",
        recipient: "建设单位",
        transfer_date: "2026-12-20",
        items: [
          {
            document_id: "doc-1",
            document_code: docNumber,
            document_name: docName,
            category_name: "专项施工方案",
            version_no: 2,
            file_count: 1,
            archive_code: "DAR-0001",
            note: "",
          },
        ],
        status: "draft",
        handover_by: "资料员",
        handed_over_at: null,
        receiver: "",
        received_at: null,
        note: "",
        status_events: [],
        created_at: "2026-12-02 10:00:00",
        updated_at: "2026-12-02 10:00:00",
      },
    ]),
  );

  apiMocks.getDocumentStatistics.mockResolvedValue(
    envelope({
      total_documents: 1,
      by_status: [
        { key: "draft", label: "草稿", count: 1 },
        { key: "archived", label: "已归档", count: 0 },
      ],
      by_category: [{ key: "专项施工方案", label: "专项施工方案", count: 1 }],
      overdue_borrows: 0,
      pending_incoming: 1,
      pending_outgoing: 0,
      pending_archive: 0,
      version_files: 1,
      archive_completeness: 0.5,
    }),
  );
  apiMocks.listDocumentWarnings.mockResolvedValue(
    envelope([
      {
        code: "incoming_unreceived",
        level: "warning",
        title: "收文待签收",
        detail: "已登记但尚未签收的收文。",
        count: 1,
        document_ids: ["doc-1"],
      },
    ]),
  );
  apiMocks.searchDocumentRecords.mockResolvedValue(
    envelope([
      {
        id: "doc-1",
        project_id: projectId,
        doc_number: docNumber,
        code: "DOC-0001",
        name: docName,
        category_id: "cat-1",
        category_name: "专项施工方案",
        directory_id: null,
        directory_name: "",
        description: "",
        authoring_org: "项目经理部",
        author: "资料员",
        receiver: "",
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
        status,
        attachments: [],
        note: "",
        status_events: [],
        idempotency_key: null,
        created_at: "2026-12-02 09:00:00",
        updated_at: "2026-12-02 09:00:00",
      },
    ]),
  );
  apiMocks.listDocumentLinks.mockResolvedValue(
    envelope([
      {
        module: "wbs",
        module_label: "WBS 任务",
        record_id: "wbs-1",
        name: "主体结构",
        code: "1",
        exists: true,
      },
    ]),
  );
}

function setDefaults() {
  apiMocks.listProjects.mockResolvedValue(
    envelope([
      { id: "p1", code: "PRJ-001", name: "示例项目", status: "active" },
      { id: "p2", code: "PRJ-002", name: "第二个项目", status: "active" },
    ]),
  );
  mockDocumentData("p1");

  const writeMocks = [
    apiMocks.createDocumentCategory,
    apiMocks.createDocumentDirectory,
    apiMocks.createDocumentRecord,
    apiMocks.deleteDocumentDirectory,
    apiMocks.disableDocumentCategory,
    apiMocks.disableDocumentDirectory,
    apiMocks.runDocumentAction,
    apiMocks.addDocumentVersion,
    apiMocks.uploadDocumentFile,
    apiMocks.updateDocumentCategory,
    apiMocks.updateDocumentDirectory,
    apiMocks.updateDocumentRecord,
    apiMocks.createIncomingRecord,
    apiMocks.createOutgoingRecord,
    apiMocks.createBorrowRecord,
    apiMocks.receiveIncomingRecord,
    apiMocks.issueOutgoingRecord,
    apiMocks.acknowledgeOutgoingRecord,
    apiMocks.approveBorrowRecord,
    apiMocks.rejectBorrowRecord,
    apiMocks.lendBorrowRecord,
    apiMocks.returnBorrowRecord,
    apiMocks.checkDocumentArchive,
    apiMocks.createTransferRecord,
    apiMocks.handOverTransferRecord,
    apiMocks.receiveTransferRecord,
  ];
  for (const mock of writeMocks) {
    mock.mockResolvedValue({ id: "created-1" });
  }
}

async function renderLoaded() {
  render(<DocumentWorkspace />);
  await waitFor(() => {
    expect(apiMocks.listProjects).toHaveBeenCalledWith({ page: 1, limit: 100 });
  });
  await screen.findByRole("tabpanel");
}

function openTab(name: string): HTMLElement {
  fireEvent.click(screen.getByRole("tab", { name }));
  return screen.getByRole("tabpanel");
}

function changeField(root: HTMLElement, label: string, value: string) {
  fireEvent.change(within(root).getByLabelText(label), { target: { value } });
}

function confirmDialog(confirmName = "确认") {
  const dialog = screen.getByTestId("confirm-dialog");
  fireEvent.click(within(dialog).getByRole("button", { name: confirmName }));
}

async function waitForReload(mock: { mock: { calls: readonly unknown[] } }, previous: number) {
  await waitFor(() => expect(mock.mock.calls.length).toBeGreaterThan(previous));
  await screen.findByRole("tabpanel");
}

describe("DocumentWorkspace", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    setDefaults();
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("默认加载首个项目并渲染 12 个分区标签与真实总览统计", async () => {
    await renderLoaded();

    expect(screen.getByRole("combobox", { name: "选择项目" })).toHaveValue("p1");
    expect(screen.getByLabelText("当前项目").textContent).toContain("示例项目");

    const tabs = within(screen.getByRole("tablist", { name: "工程资料管理分区" }))
      .getAllByRole("tab")
      .map((tab) => tab.textContent?.trim() ?? "");
    expect(tabs).toEqual([...SECTION_NAMES]);

    const overview = within(await screen.findByRole("tabpanel")).getByRole("region", { name: "资料总览" });
    expect(within(overview).getByText("资料总数")).toBeTruthy();
    expect(within(overview).getByText("施工组织设计")).toBeTruthy();
  });

  it("切换项目时清空旧数据、回到总览并重新请求资料接口", async () => {
    await renderLoaded();
    openTab("资料档案");
    expect(within(screen.getByRole("tabpanel")).getByText("桩基施工方案")).toBeTruthy();

    mockDocumentData("p2");
    vi.clearAllMocks();
    mockDocumentData("p2");
    fireEvent.change(screen.getByRole("combobox", { name: "选择项目" }), {
      target: { value: "p2" },
    });

    await waitFor(() => expect(apiMocks.listDocumentRecords).toHaveBeenCalledWith("p2"));
    await screen.findByRole("tabpanel");
    expect(screen.getByRole("tab", { name: "资料总览" }).getAttribute("aria-selected")).toBe("true");
    openTab("资料档案");
    expect(within(screen.getByRole("tabpanel")).getByText("竣工图册")).toBeTruthy();
    expect(within(screen.getByRole("tabpanel")).queryByText("桩基施工方案")).toBeNull();
  });

  it("资料加载失败时展示错误并可重试", async () => {
    apiMocks.listDocumentRecords.mockRejectedValueOnce(new Error("资料服务不可用"));
    render(<DocumentWorkspace />);
    expect(await screen.findByText(/资料数据加载失败/)).toBeTruthy();

    const previous = apiMocks.listDocumentRecords.mock.calls.length;
    fireEvent.click(screen.getByRole("button", { name: "重试" }));
    await waitForReload(apiMocks.listDocumentRecords, previous);
    openTab("资料档案");
    expect(within(screen.getByRole("tabpanel")).getByText("桩基施工方案")).toBeTruthy();
  });

  it("新增资料分类携带表单参数，成功后刷新分类列表", async () => {
    await renderLoaded();
    const panel = openTab("资料分类与目录");
    const form = within(panel).getByRole("form", { name: "资料分类新增表单" });
    changeField(form, "分类名称", "专项施工方案");
    changeField(form, "分类编码", "ZX");

    const previous = apiMocks.listDocumentCategories.mock.calls.length;
    fireEvent.click(within(form).getByRole("button", { name: "新增分类" }));

    await waitForReload(apiMocks.listDocumentCategories, previous);
    expect(apiMocks.createDocumentCategory).toHaveBeenCalledWith("p1", {
      name: "专项施工方案",
      code: "ZX",
      description: null,
    });
  });

  it("编辑分类表单回填原值，保存后重新加载", async () => {
    await renderLoaded();
    const panel = openTab("资料分类与目录");
    fireEvent.click(within(panel).getByRole("button", { name: "编辑-cat-1" }));

    const form = within(panel).getByRole("form", { name: "资料分类编辑表单" });
    expect(within(form).getByLabelText("分类名称")).toHaveValue("施工组织设计");
    changeField(form, "分类名称", "施工组织设计（修订）");

    const previous = apiMocks.listDocumentCategories.mock.calls.length;
    fireEvent.click(within(form).getByRole("button", { name: "保存修改" }));

    await waitForReload(apiMocks.listDocumentCategories, previous);
    expect(apiMocks.updateDocumentCategory).toHaveBeenCalledWith("p1", "cat-1", {
      name: "施工组织设计（修订）",
      code: "DCA-0001",
      description: "分类说明",
    });
  });

  it("新增资料目录携带关联分类，删除目录需二次确认", async () => {
    await renderLoaded();
    const panel = openTab("资料分类与目录");
    const form = within(panel).getByRole("form", { name: "资料目录新增表单" });
    changeField(form, "目录名称", "地下室目录");
    changeField(form, "关联分类", "cat-1");

    fireEvent.click(within(form).getByRole("button", { name: "新增目录" }));
    await waitFor(() =>
      expect(apiMocks.createDocumentDirectory).toHaveBeenCalledWith("p1", {
        name: "地下室目录",
        category_id: "cat-1",
        code: null,
        description: null,
      }),
    );

    // 取消删除不发请求
    fireEvent.click(within(panel).getByRole("button", { name: "删除-dir-1" }));
    confirmDialog("取消");
    expect(apiMocks.deleteDocumentDirectory).not.toHaveBeenCalled();

    // 确认删除调用接口
    fireEvent.click(within(panel).getByRole("button", { name: "删除-dir-1" }));
    confirmDialog("确认执行");
    await waitFor(() =>
      expect(apiMocks.deleteDocumentDirectory).toHaveBeenCalledWith("p1", "dir-1"),
    );
  });

  it("登记资料档案携带表单参数并刷新列表", async () => {
    await renderLoaded();
    const panel = openTab("资料档案");
    const form = within(panel).getByRole("form", { name: "资料档案新增表单" });
    changeField(form, "资料编号", "ZL-2026-001");
    changeField(form, "资料名称", "基础验收记录");
    changeField(form, "资料类型", "cat-1");
    changeField(form, "责任部门", "质量部");

    const previous = apiMocks.listDocumentRecords.mock.calls.length;
    fireEvent.click(within(form).getByRole("button", { name: "登记资料" }));

    await waitForReload(apiMocks.listDocumentRecords, previous);
    expect(apiMocks.createDocumentRecord).toHaveBeenCalledWith(
      "p1",
      expect.objectContaining({
        doc_number: "ZL-2026-001",
        name: "基础验收记录",
        category_id: "cat-1",
        responsible_dept: "质量部",
      }),
    );
  });

  it("草稿资料可提交审批，退回按钮在草稿状态下禁用", async () => {
    await renderLoaded();
    const panel = openTab("资料档案");
    // 草稿状态下退回不可用，与后端状态机保持一致。
    expect(within(panel).getByRole("button", { name: "退回-doc-1" }).hasAttribute("disabled")).toBe(true);

    fireEvent.click(within(panel).getByRole("button", { name: "提交-doc-1" }));
    confirmDialog("确认");
    await waitFor(() =>
      expect(apiMocks.runDocumentAction).toHaveBeenCalledWith(
        "p1",
        "doc-1",
        "submit",
        expect.objectContaining({ operator: "", note: "", reason: "" }),
      ),
    );
  });

  it("已提交资料退回必须填写原因，填写后调用退回接口", async () => {
    mockDocumentData("p1", "submitted");
    await renderLoaded();
    const panel = openTab("资料档案");
    expect(within(panel).getByRole("button", { name: "提交-doc-1" }).hasAttribute("disabled")).toBe(true);

    // 退回原因必填：空原因不调用接口
    fireEvent.click(within(panel).getByRole("button", { name: "退回-doc-1" }));
    confirmDialog("确认执行");
    expect(apiMocks.runDocumentAction).not.toHaveBeenCalled();
    expect(screen.getByText("请填写退回原因")).toBeTruthy();

    changeField(screen.getByTestId("confirm-dialog"), "退回原因", "缺少监理签认页");
    confirmDialog("确认执行");
    await waitFor(() =>
      expect(apiMocks.runDocumentAction).toHaveBeenCalledWith(
        "p1",
        "doc-1",
        "reject",
        expect.objectContaining({ reason: "缺少监理签认页" }),
      ),
    );
  });

  it("写操作提交中禁用按钮且重复点击只发送一次请求", async () => {
    await renderLoaded();
    const panel = openTab("资料档案");
    const form = within(panel).getByRole("form", { name: "资料档案新增表单" });
    changeField(form, "资料编号", "ZL-DUP-001");
    changeField(form, "资料名称", "重复提交测试");
    changeField(form, "资料类型", "cat-1");

    let release: (value: unknown) => void = () => {};
    apiMocks.createDocumentRecord.mockReturnValueOnce(
      new Promise((resolve) => {
        release = resolve;
      }),
    );

    const submit = within(form).getByRole("button", { name: "登记资料" });
    fireEvent.click(submit);
    fireEvent.click(submit);
    await waitFor(() => expect(apiMocks.createDocumentRecord).toHaveBeenCalledTimes(1));
    release({ id: "created-1" });
    await screen.findByRole("tabpanel");
  });

  it("文件版本管理：上传成功后可登记版本并展示历史", async () => {
    apiMocks.listDocumentVersions.mockResolvedValue(
      envelope([
        {
          id: "ver-1",
          project_id: "p1",
          document_id: "doc-1",
          code: "DVR-0001",
          version_no: 1,
          change_note: "初版",
          operator: "张三",
          attachments: [],
          idempotency_key: null,
          created_at: "2026-12-01 10:00:00",
        },
      ]),
    );
    apiMocks.uploadDocumentFile.mockResolvedValue({
      file: {
        name: "方案.pdf",
        size: 2048,
        content_type: "application/pdf",
        storage_key: "documents/p1/abc/方案.pdf",
        sha256: "a".repeat(64),
        status: "stored",
      },
      note: "",
    });

    await renderLoaded();
    const panel = openTab("文件版本管理");
    changeField(panel, "选择资料", "doc-1");
    await waitFor(() => expect(apiMocks.listDocumentVersions).toHaveBeenCalledWith("p1", "doc-1"));
    expect(within(panel).getByText("初版")).toBeTruthy();

    const file = new File(["hello"], "方案.pdf", { type: "application/pdf" });
    fireEvent.change(within(panel).getByLabelText("选择文件"), { target: { files: [file] } });
    await waitFor(() => expect(apiMocks.uploadDocumentFile).toHaveBeenCalledTimes(1));
    expect(apiMocks.uploadDocumentFile).toHaveBeenCalledWith(
      "p1",
      expect.objectContaining({ name: "方案.pdf", content_type: "application/pdf" }),
    );

    changeField(panel, "变更说明", "补充监理签认页");
    fireEvent.click(within(panel).getByRole("button", { name: "登记版本" }));
    await waitFor(() =>
      expect(apiMocks.addDocumentVersion).toHaveBeenCalledWith(
        "p1",
        "doc-1",
        expect.objectContaining({ change_note: "补充监理签认页" }),
      ),
    );
    // 提交的附件必须是服务端确认落盘后的元数据
    const [, , input] = apiMocks.addDocumentVersion.mock.calls[0];
    expect(input.attachments[0].file.storage_key).toBe("documents/p1/abc/方案.pdf");
  });

  it("文件版本管理：未上传文件时不提交版本", async () => {
    apiMocks.listDocumentVersions.mockResolvedValue(envelope([]));
    await renderLoaded();
    const panel = openTab("文件版本管理");
    changeField(panel, "选择资料", "doc-1");
    await waitFor(() => expect(apiMocks.listDocumentVersions).toHaveBeenCalled());

    changeField(panel, "变更说明", "只填说明");
    // 未上传文件时登记按钮保持禁用，与后端“必须有已落盘附件”的校验一致
    expect(
      within(panel).getByRole("button", { name: "登记版本" }).hasAttribute("disabled"),
    ).toBe(true);
    fireEvent.click(within(panel).getByRole("button", { name: "登记版本" }));
    expect(apiMocks.addDocumentVersion).not.toHaveBeenCalled();
  });

  it("资料审批分区展示待审批资料与只追加的事件历史", async () => {
    mockDocumentData("p1", "reviewing");
    await renderLoaded();
    const panel = openTab("资料审批");

    const pending = within(panel).getByRole("region", { name: "待审批资料" });
    expect(await within(pending).findByText("桩基施工方案")).toBeTruthy();

    // 事件历史按“编号 名称”关联回具体资料
    const history = within(panel).getByRole("region", { name: "审批事件历史" });
    expect(await within(history).findByText("ZL-P1-001 桩基施工方案")).toBeTruthy();
  });

  it("收文管理：登记收文携带必填参数，未签收时可签收", async () => {
    await renderLoaded();
    const panel = openTab("收文管理");
    const form = within(panel).getByRole("form", { name: "收文登记新增表单" });
    changeField(form, "来文标题", "安全监督通知");
    changeField(form, "来文单位", "安监站");
    changeField(form, "收文日期", "2026-12-10");

    const previous = apiMocks.listIncomingRecords.mock.calls.length;
    fireEvent.click(within(form).getByRole("button", { name: "登记收文" }));

    await waitForReload(apiMocks.listIncomingRecords, previous);
    expect(apiMocks.createIncomingRecord).toHaveBeenCalledWith(
      "p1",
      expect.objectContaining({
        title: "安全监督通知",
        sender: "安监站",
        received_date: "2026-12-10",
        urgent: false,
      }),
    );

    fireEvent.click(within(panel).getByRole("button", { name: "签收-in-1" }));
    confirmDialog("确认");
    await waitFor(() =>
      expect(apiMocks.receiveIncomingRecord).toHaveBeenCalledWith("p1", "in-1", {
        operator: "",
        note: "",
      }),
    );
  });

  it("发文管理：拟稿只能发出，发出后签收确认可用", async () => {
    await renderLoaded();
    const panel = openTab("发文管理");
    // 拟稿状态下签收确认不可用，与后端状态机一致
    expect(
      within(panel).getByRole("button", { name: "签收确认-out-1" }).hasAttribute("disabled"),
    ).toBe(true);

    fireEvent.click(within(panel).getByRole("button", { name: "发出-out-1" }));
    confirmDialog("确认");
    await waitFor(() =>
      expect(apiMocks.issueOutgoingRecord).toHaveBeenCalledWith("p1", "out-1", {
        operator: "",
        note: "",
      }),
    );
    expect(apiMocks.acknowledgeOutgoingRecord).not.toHaveBeenCalled();
  });

  it("资料借阅：未审批不可借出，借出后归还需二次确认", async () => {
    await renderLoaded();
    const panel = openTab("资料借阅");
    expect(
      within(panel).getByRole("button", { name: "借出-brw-1" }).hasAttribute("disabled"),
    ).toBe(true);
    expect(
      within(panel).getByRole("button", { name: "归还-brw-1" }).hasAttribute("disabled"),
    ).toBe(true);

    fireEvent.click(within(panel).getByRole("button", { name: "审批通过-brw-1" }));
    confirmDialog("确认");
    await waitFor(() =>
      expect(apiMocks.approveBorrowRecord).toHaveBeenCalledWith("p1", "brw-1", {
        operator: "",
        note: "",
      }),
    );
  });

  it("资料借阅：已借出资料归还前可取消，确认后调用归还接口", async () => {
    apiMocks.listBorrowRecords.mockResolvedValue(
      envelope([
        {
          id: "brw-2",
          project_id: "p1",
          code: "DBR-0002",
          document_id: "doc-1",
          document_code: "ZL-P1-001",
          document_name: "桩基施工方案",
          borrower: "王五",
          department: "技术部",
          purpose: "查阅图纸",
          planned_return_date: "2026-12-01",
          status: "lent",
          approver: "李四",
          approved_at: "2026-12-01 10:00:00",
          approval_comment: "",
          lent_at: "2026-12-01 11:00:00",
          returned_at: null,
          return_note: "",
          overdue: true,
          note: "",
          status_events: [],
          created_at: "2026-12-01 10:00:00",
          updated_at: "2026-12-01 10:00:00",
        },
      ]),
    );

    render(<DocumentWorkspace />);
    await screen.findByRole("tabpanel");
    const panel = openTab("资料借阅");
    expect(within(panel).getByText("逾期")).toBeTruthy();

    const returnButton = within(panel).getByRole("button", { name: "归还-brw-2" });
    expect(returnButton.hasAttribute("disabled")).toBe(false);
    fireEvent.click(returnButton);
    confirmDialog("取消");
    expect(apiMocks.returnBorrowRecord).not.toHaveBeenCalled();

    fireEvent.click(within(panel).getByRole("button", { name: "归还-brw-2" }));
    confirmDialog("确认");
    await waitFor(() =>
      expect(apiMocks.returnBorrowRecord).toHaveBeenCalledWith("p1", "brw-2", {
        operator: "",
        note: "",
      }),
    );
  });

  it("资料归档：展示缺失项与内部完整率，重新检查携带资料 ID", async () => {
    await renderLoaded();
    const panel = openTab("资料归档");
    expect(within(panel).getByText("检查未通过")).toBeTruthy();
    expect(within(panel).getByText("存在文件版本")).toBeTruthy();
    expect(within(panel).getByText("75%")).toBeTruthy();
    expect(within(panel).getByText("未锁定")).toBeTruthy();

    fireEvent.click(within(panel).getByRole("button", { name: "重新检查-arc-1" }));
    confirmDialog("确认");
    await waitFor(() =>
      expect(apiMocks.checkDocumentArchive).toHaveBeenCalledWith("p1", "doc-1", {
        operator: "",
      }),
    );
  });

  it("资料归档：执行检查使用选中的资料", async () => {
    // 归档下拉仅列出已审批资料，这里以 approved 状态渲染
    mockDocumentData("p1", "approved");
    await renderLoaded();
    const panel = openTab("资料归档");
    const form = within(panel).getByRole("form", { name: "资料归档新增表单" });
    fireEvent.change(within(form).getByLabelText("归档资料"), { target: { value: "doc-1" } });
    fireEvent.change(within(form).getByLabelText("归档说明"), { target: { value: "竣工归档" } });

    fireEvent.click(within(form).getByRole("button", { name: "执行归档检查" }));
    await waitFor(() =>
      expect(apiMocks.checkDocumentArchive).toHaveBeenCalledWith("p1", "doc-1", {
        operator: "",
        note: "竣工归档",
      }),
    );
  });

  it("资料移交：待移交只能移交，接收签收禁用", async () => {
    await renderLoaded();
    const panel = openTab("资料移交");
    expect(within(panel).getByText("待移交")).toBeTruthy();
    expect(
      within(panel).getByRole("button", { name: "接收签收-tr-1" }).hasAttribute("disabled"),
    ).toBe(true);

    fireEvent.click(within(panel).getByRole("button", { name: "移交-tr-1" }));
    confirmDialog("确认");
    await waitFor(() =>
      expect(apiMocks.handOverTransferRecord).toHaveBeenCalledWith("p1", "tr-1", {
        operator: "",
        note: "",
      }),
    );
    expect(apiMocks.receiveTransferRecord).not.toHaveBeenCalled();
  });

  it("资料检索：提交组合条件并展示命中结果", async () => {
    await renderLoaded();
    const panel = openTab("资料检索");
    expect(within(panel).getByText(/结果将在此展示/)).toBeTruthy();

    const form = within(panel).getByRole("form", { name: "资料检索条件" });
    fireEvent.change(within(form).getByLabelText("关键字"), { target: { value: " 施工方案 " } });
    fireEvent.change(within(form).getByLabelText("资料分类"), { target: { value: "cat-1" } });
    fireEvent.change(within(form).getByLabelText("审批状态"), { target: { value: "draft" } });
    fireEvent.change(within(form).getByLabelText("资料日期起"), {
      target: { value: "2026-12-01" },
    });
    fireEvent.click(within(form).getByRole("button", { name: "检索" }));

    await waitFor(() =>
      expect(apiMocks.searchDocumentRecords).toHaveBeenCalledWith("p1", {
        keyword: "施工方案",
        responsible_dept: "",
        keyword_tag: "",
        category_id: "cat-1",
        status: "draft",
        doc_date_from: "2026-12-01",
      }),
    );
    await waitFor(() => expect(within(panel).getByText("共检索到 1 条资料")).toBeTruthy());
    expect(within(panel).getByText("专项施工方案")).toBeTruthy();
  });

  it("资料检索：查看跨模块关联为只读回显", async () => {
    await renderLoaded();
    const panel = openTab("资料检索");
    fireEvent.click(within(panel).getByRole("button", { name: "检索" }));
    await waitFor(() => expect(within(panel).getByText("共检索到 1 条资料")).toBeTruthy());

    fireEvent.click(within(panel).getByRole("button", { name: "查看关联-doc-1" }));
    await waitFor(() =>
      expect(apiMocks.listDocumentLinks).toHaveBeenCalledWith("p1", "doc-1"),
    );
    await waitFor(() =>
      expect(within(panel).getByLabelText("关联信息-doc-1").textContent).toContain(
        "WBS 任务：1 主体结构",
      ),
    );
  });

  it("资料检索：无匹配结果给出空态提示", async () => {
    apiMocks.searchDocumentRecords.mockResolvedValueOnce(envelope([]));
    await renderLoaded();
    const panel = openTab("资料检索");
    fireEvent.click(within(panel).getByRole("button", { name: "检索" }));
    await waitFor(() =>
      expect(within(panel).getByText("没有符合条件的资料，可放宽条件后重试。")).toBeTruthy(),
    );
  });

  it("资料检索：失败提示并支持重试", async () => {
    apiMocks.searchDocumentRecords.mockRejectedValueOnce(new Error("检索服务不可用"));
    await renderLoaded();
    const panel = openTab("资料检索");
    fireEvent.click(within(panel).getByRole("button", { name: "检索" }));
    await waitFor(() =>
      expect(within(panel).getByText("检索失败：检索服务不可用")).toBeTruthy(),
    );

    fireEvent.click(within(panel).getByRole("button", { name: "重试" }));
    await waitFor(() => expect(apiMocks.searchDocumentRecords).toHaveBeenCalledTimes(2));
    await waitFor(() => expect(within(panel).getByText("共检索到 1 条资料")).toBeTruthy());
  });

  it("统计与预警：展示统计口径与内部预警", async () => {
    await renderLoaded();
    const panel = openTab("统计与预警");
    await waitFor(() =>
      expect(within(panel).getByLabelText("资料统计概览")).toBeTruthy(),
    );
    expect(within(panel).getByText("50%")).toBeTruthy();
    expect(within(panel).getByText("【关注】收文待签收（1 项）")).toBeTruthy();
    expect(within(panel).getByText("统计与预警均为内部管理口径，不代表法定档案验收或合规结论。")).toBeTruthy();
  });

  it("统计与预警：加载失败可重试", async () => {
    apiMocks.getDocumentStatistics.mockRejectedValueOnce(new Error("统计服务不可用"));
    await renderLoaded();
    const panel = openTab("统计与预警");
    await waitFor(() =>
      expect(within(panel).getByText("统计加载失败：统计服务不可用")).toBeTruthy(),
    );
    fireEvent.click(within(panel).getByRole("button", { name: "重试" }));
    await waitFor(() => expect(within(panel).getByLabelText("资料统计概览")).toBeTruthy());
  });
});
