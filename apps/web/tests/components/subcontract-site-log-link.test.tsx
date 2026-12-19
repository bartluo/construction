import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";

import { SubcontractWorkspace } from "@/app/(app)/subcontracts/subcontract-workspace";
import { SiteLogsWorkspace } from "@/app/(app)/site-logs/site-logs-workspace";

/** P1-INTEGRATION-012：分包履约记录与施工日志的证据联动前端专项测试。 */

const apiMocks = vi.hoisted(() => ({
  actionSubcontractEntry: vi.fn(),
  actionSubcontractEvaluation: vi.fn(),
  actionSubcontractExit: vi.fn(),
  activateSubcontractContract: vi.fn(),
  archiveSubcontractContract: vi.fn(),
  correctSubcontractMeasurement: vi.fn(),
  createSubcontractCertificate: vi.fn(),
  createSubcontractChange: vi.fn(),
  createSubcontractContract: vi.fn(),
  createSubcontractEntry: vi.fn(),
  createSubcontractEvaluation: vi.fn(),
  createSubcontractExit: vi.fn(),
  createSubcontractIssueLink: vi.fn(),
  createSubcontractItem: vi.fn(),
  createSubcontractLaborLink: vi.fn(),
  createSubcontractMeasurement: vi.fn(),
  createSubcontractParty: vi.fn(),
  createSubcontractPayment: vi.fn(),
  createSubcontractRelation: vi.fn(),
  deleteSubcontractItem: vi.fn(),
  disableSubcontractParty: vi.fn(),
  getSubcontractArchive: vi.fn(),
  getSubcontractContractTotals: vi.fn(),
  getSubcontractOverview: vi.fn(),
  getSubcontractStatistics: vi.fn(),
  listProjects: vi.fn(),
  listSubcontractCertificates: vi.fn(),
  listSubcontractChanges: vi.fn(),
  listSubcontractEntries: vi.fn(),
  listSubcontractEvaluations: vi.fn(),
  listSubcontractEvents: vi.fn(),
  listSubcontractExits: vi.fn(),
  listSubcontractIssueLinks: vi.fn(),
  listSubcontractItems: vi.fn(),
  listSubcontractLaborLinks: vi.fn(),
  listSubcontractMeasurements: vi.fn(),
  listSubcontractParties: vi.fn(),
  listSubcontractPayments: vi.fn(),
  listSubcontractRelations: vi.fn(),
  listSubcontractWarnings: vi.fn(),
  listSubcontractContracts: vi.fn(),
  reviewSubcontractChange: vi.fn(),
  reviewSubcontractMeasurement: vi.fn(),
  reviewSubcontractPayment: vi.fn(),
  updateSubcontractParty: vi.fn(),
  updateSubcontractRelation: vi.fn(),
  verifySubcontractCertificate: vi.fn(),
  listWbsTasks: vi.fn(),
  // 分包分区通过 site-log-api 加载施工日志选项，这里与施工日志工作台共用同一份 mock。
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

function createdEntity() {
  return { id: "created-1", code: "CREATED-001", status: "active" };
}

function relation(projectId: string, overrides: Record<string, unknown> = {}) {
  const second = projectId === "p2";
  return {
    id: second ? "relation-2" : "relation-1",
    project_id: projectId,
    contract_id: "contract-1",
    code: second ? "SUB-R-002" : "SUB-R-001",
    wbs_task_id: "wbs-1",
    wbs_task_code: "WBS-1",
    wbs_task_name: "主体结构",
    schedule_plan_id: "plan-1",
    schedule_plan_code: "PLAN-1",
    schedule_plan_name: "总进度计划",
    schedule_task_id: "task-1",
    schedule_task_code: "TASK-1",
    schedule_task_name: "一层结构",
    schedule_planned_percent: "20.00",
    schedule_actual_percent: "10.00",
    description: "主体结构施工",
    site_log_id: null,
    site_log_no: null,
    site_log_date: null,
    site_log_location: null,
    created_at: "2026-12-01 10:00:00",
    updated_at: "2026-12-01 10:00:00",
    ...overrides,
  };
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

function setSubcontractData(projectId: string, relations: unknown[]) {
  apiMocks.getSubcontractOverview.mockResolvedValue(
    envelope({ project_id: projectId, party_count: 0, contract_count: 0 }),
  );
  apiMocks.getSubcontractStatistics.mockResolvedValue(
    envelope({ project_id: projectId, party_count: 0 }),
  );
  apiMocks.listSubcontractWarnings.mockResolvedValue(envelope([]));
  apiMocks.listSubcontractEvents.mockResolvedValue(envelope([]));
  apiMocks.listSubcontractParties.mockResolvedValue(
    envelope([
      {
        id: "party-1",
        project_id: projectId,
        code: "SUB-P-001",
        name: projectId === "p2" ? "乙单位" : "甲单位",
        status: "active",
        status_events: [],
      },
    ]),
  );
  apiMocks.listSubcontractCertificates.mockResolvedValue(envelope([]));
  apiMocks.listSubcontractContracts.mockResolvedValue(
    envelope([
      {
        id: "contract-1",
        project_id: projectId,
        party_id: "party-1",
        code: "SUB-C-001",
        name: "主体施工分包合同",
        status: "active",
        status_events: [],
      },
    ]),
  );
  apiMocks.listSubcontractChanges.mockResolvedValue(envelope([]));
  apiMocks.listSubcontractEntries.mockResolvedValue(envelope([]));
  apiMocks.listSubcontractExits.mockResolvedValue(envelope([]));
  apiMocks.listSubcontractMeasurements.mockResolvedValue(envelope([]));
  apiMocks.listSubcontractPayments.mockResolvedValue(envelope([]));
  apiMocks.listSubcontractRelations.mockResolvedValue(envelope(relations));
  apiMocks.listSubcontractIssueLinks.mockResolvedValue(envelope([]));
  apiMocks.listSubcontractLaborLinks.mockResolvedValue(envelope([]));
  apiMocks.listSubcontractEvaluations.mockResolvedValue(envelope([]));
  apiMocks.getSubcontractArchive.mockResolvedValue(
    envelope({
      party: {
        id: "party-1",
        project_id: projectId,
        code: "SUB-P-001",
        name: "甲单位",
        status: "active",
        status_events: [],
      },
      contracts: [],
      certificates: [],
      measurements: [],
      payments: [],
      evaluations: [],
      events: [],
      performance: { average_evaluation_score: "0.00", warning_count: 0 },
    }),
  );
  apiMocks.getSubcontractContractTotals.mockResolvedValue(
    envelope({ contract_id: "contract-1" }),
  );
  apiMocks.listSubcontractItems.mockResolvedValue({ data: [], page: null, notice: null });
}

function setSiteLogList(projectId: string) {
  apiMocks.listSiteLogs.mockResolvedValue(envelope({ items: [siteLogItem(projectId)] }));
}

async function renderSubcontract(expectedProjectId = "p1") {
  render(<SubcontractWorkspace />);
  await waitFor(() =>
    expect(apiMocks.getSubcontractOverview).toHaveBeenCalledWith(expectedProjectId),
  );
  await screen.findByRole("tabpanel");
}

async function openTab(name: string): Promise<HTMLElement> {
  fireEvent.click(screen.getByRole("tab", { name }));
  return screen.getByRole("tabpanel");
}

describe("分包履约记录与施工日志联动", () => {
  beforeEach(() => {
    window.history.pushState({}, "", "/");
    vi.resetAllMocks();
    apiMocks.listProjects.mockResolvedValue(
      envelope([
        { id: "p1", code: "PRJ-001", name: "示例项目", status: "active" },
        { id: "p2", code: "PRJ-002", name: "第二个项目", status: "active" },
      ]),
    );
    setSubcontractData("p1", [relation("p1")]);
    setSiteLogList("p1");
    for (const mock of [
      apiMocks.createSubcontractRelation,
      apiMocks.updateSubcontractRelation,
      apiMocks.createSubcontractParty,
    ]) {
      mock.mockResolvedValue(createdEntity());
    }
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("创建履约记录时可选择当前项目施工日志并提交 site_log_id", async () => {
    await renderSubcontract();
    const panel = await openTab("进退场与履约范围");
    const region = within(panel).getByRole("region", { name: "履约范围关联" });
    const form = within(region).getByRole("form", { name: "履约范围关联新增表单" });

    const select = within(form).getByLabelText("来源施工日志") as HTMLSelectElement;
    await waitFor(() =>
      expect(
        Array.from(select.options).some((item) => (item.textContent ?? "").includes("SL-20261217-001")),
      ).toBe(true),
    );
    expect(apiMocks.listSiteLogs).toHaveBeenCalledWith("p1", expect.objectContaining({ page: 1 }));

    fireEvent.change(within(form).getByLabelText("WBS 任务 ID"), {
      target: { value: "wbs-9" },
    });
    fireEvent.change(select, { target: { value: "log-1" } });
    fireEvent.click(within(form).getByRole("button", { name: "新增履约范围" }));

    await waitFor(() =>
      expect(apiMocks.createSubcontractRelation).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({ wbs_task_id: "wbs-9", site_log_id: "log-1" }),
      ),
    );
  });

  it("编辑履约记录时回显来源施工日志并可解除关联提交 null", async () => {
    setSubcontractData("p1", [
      relation("p1", {
        site_log_id: "log-1",
        site_log_no: "SL-20261217-001",
        site_log_date: "2026-12-17",
        site_log_location: "A 区基坑",
      }),
    ]);
    await renderSubcontract();
    const panel = await openTab("进退场与履约范围");
    const region = within(panel).getByRole("region", { name: "履约范围关联" });

    fireEvent.click(within(region).getByRole("button", { name: "编辑-relation-1" }));
    const form = within(region).getByRole("form", { name: "履约范围关联编辑表单" });
    const select = within(form).getByLabelText("来源施工日志") as HTMLSelectElement;
    expect(select.value).toBe("log-1");

    fireEvent.change(select, { target: { value: "" } });
    fireEvent.click(within(form).getByRole("button", { name: "保存修改" }));

    await waitFor(() =>
      expect(apiMocks.updateSubcontractRelation).toHaveBeenCalledWith("p1", "relation-1", {
        description: "主体结构施工",
        site_log_id: null,
      }),
    );
  });

  it("履约范围列表展示来源施工日志并提供跳转", async () => {
    setSubcontractData("p1", [
      relation("p1", {
        site_log_id: "log-1",
        site_log_no: "SL-20261217-001",
        site_log_date: "2026-12-17",
        site_log_location: "A 区基坑",
      }),
    ]);
    await renderSubcontract();
    const panel = await openTab("进退场与履约范围");
    const region = within(panel).getByRole("region", { name: "履约范围关联" });
    const link = within(region).getByRole("link", { name: "查看施工日志 SL-20261217-001" });
    expect(link.getAttribute("href")).toBe("/site-logs?projectId=p1&logId=log-1");
  });

  it("施工日志选项加载失败时展示真实错误", async () => {
    apiMocks.listSiteLogs.mockRejectedValue(new Error("施工日志服务不可用"));
    await renderSubcontract();
    const panel = await openTab("进退场与履约范围");
    expect(await within(panel).findByText(/施工日志选项加载失败/)).toBeTruthy();
    expect(within(panel).getByText(/施工日志服务不可用/)).toBeTruthy();
  });

  it("切换项目后施工日志选项只加载当前项目日志", async () => {
    await renderSubcontract();
    await openTab("进退场与履约范围");
    expect(apiMocks.listSiteLogs).toHaveBeenLastCalledWith(
      "p1",
      expect.objectContaining({ page: 1 }),
    );

    setSubcontractData("p2", [relation("p2")]);
    setSiteLogList("p2");
    fireEvent.change(screen.getByRole("combobox", { name: "选择项目" }), {
      target: { value: "p2" },
    });
    await waitFor(() => expect(apiMocks.listSiteLogs).toHaveBeenLastCalledWith(
      "p2",
      expect.objectContaining({ page: 1 }),
    ));
    const panel = await openTab("进退场与履约范围");
    const region = within(panel).getByRole("region", { name: "履约范围关联" });
    const form = within(region).getByRole("form", { name: "履约范围关联新增表单" });
    const select = within(form).getByLabelText("来源施工日志") as HTMLSelectElement;
    await waitFor(() => {
      const optionNames = Array.from(select.options).map((item) => item.textContent ?? "");
      expect(optionNames.some((name) => name.includes("SL-20261218-002"))).toBe(true);
      expect(optionNames.some((name) => name.includes("SL-20261217-001"))).toBe(false);
    });
  });

  it("履约评价与档案展示履约记录来源施工日志摘要并可跳转", async () => {
    setSubcontractData("p1", [
      relation("p1", {
        site_log_id: "log-1",
        site_log_no: "SL-20261217-001",
        site_log_date: "2026-12-17",
        site_log_location: "A 区基坑",
      }),
    ]);
    await renderSubcontract();
    const panel = await openTab("履约评价与档案");
    const evidence = within(panel).getByRole("region", { name: "来源施工日志" });
    expect(within(evidence).getByText("SL-20261217-001")).toBeTruthy();
    expect(within(evidence).getByText("2026-12-17")).toBeTruthy();
    expect(within(evidence).getByText("A 区基坑")).toBeTruthy();
    const link = within(evidence).getByRole("link", { name: "查看施工日志 SL-20261217-001" });
    expect(link.getAttribute("href")).toBe("/site-logs?projectId=p1&logId=log-1");
  });

  it("履约记录未关联施工日志时展示明确空状态", async () => {
    await renderSubcontract();
    const panel = await openTab("履约评价与档案");
    const evidence = within(panel).getByRole("region", { name: "来源施工日志" });
    expect(within(evidence).getByText("该履约记录未关联施工日志。")).toBeTruthy();
  });

  it("深链 ?projectId=p2&relationId=relation-2 定位到履约记录证据区", async () => {
    window.history.pushState({}, "", "/subcontracts?projectId=p2&relationId=relation-2");
    setSubcontractData("p2", [relation("p2")]);
    setSiteLogList("p2");
    await renderSubcontract("p2");

    expect(await screen.findByRole("tab", { name: "履约评价与档案" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    const panel = screen.getByRole("tabpanel");
    const select = within(panel).getByLabelText("选择履约记录") as HTMLSelectElement;
    expect(select.value).toBe("relation-2");
  });

  it("深链指定的履约记录不在当前项目时给出明确提示", async () => {
    window.history.pushState({}, "", "/subcontracts?projectId=p1&relationId=relation-404");
    await renderSubcontract();
    const panel = await screen.findByRole("tabpanel");
    expect(within(panel).getByText(/未在当前项目找到指定的履约记录/)).toBeTruthy();
  });
});

describe("施工日志详情分包履约记录区域", () => {
  function detail(projectId: string, records: unknown[]) {
    const base = siteLogItem(projectId);
    return {
      ...base,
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
      subcontract_records: records,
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

  function record(overrides: Record<string, unknown> = {}) {
    return {
      record_id: "relation-1",
      code: "SUB-R-001",
      contract_id: "contract-1",
      contract_code: "SUB-C-001",
      party_id: "party-1",
      party_name: "甲单位",
      record_date: "2026-12-17",
      description: "主体结构施工",
      status: "active",
      wbs_task_name: "主体结构",
      schedule_task_name: null,
      created_at: "2026-12-17 09:00:00",
      ...overrides,
    };
  }

  async function renderSiteLogs(projectId: string, records: unknown[]) {
    apiMocks.listProjects.mockResolvedValue(
      envelope([
        { id: "p1", name: "一号项目", code: "P1" },
        { id: "p2", name: "二号项目", code: "P2" },
      ]),
    );
    const item = detail(projectId, records);
    apiMocks.listSiteLogs.mockResolvedValue(envelope({ items: [item] }));
    siteLogMocks.getSiteLog.mockResolvedValue(envelope(item));
    siteLogMocks.getSiteLogStatistics.mockResolvedValue(
      envelope({ total: 1, draft: 1, submitted: 0, returned: 0, archived: 0 }),
    );
    apiMocks.listWbsTasks.mockResolvedValue(envelope([]));
    render(<SiteLogsWorkspace />);
    await screen.findByRole("tablist", { name: "施工日志与现场日报分区" });
    await waitFor(() => expect(screen.queryByText("正在加载施工日志…")).toBeNull());
  }

  beforeEach(() => {
    window.history.pushState({}, "", "/");
    vi.resetAllMocks();
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("展示单条分包履约记录并提供履约记录详情跳转", async () => {
    await renderSiteLogs("p1", [record()]);
    const card = await screen.findByRole("region", { name: "分包履约记录" });
    expect(within(card).getByText("SUB-R-001")).toBeTruthy();
    expect(within(card).getByText("SUB-C-001")).toBeTruthy();
    expect(within(card).getByText("甲单位")).toBeTruthy();
    expect(within(card).getByText("主体结构施工")).toBeTruthy();
    expect(within(card).getByText("主体结构")).toBeTruthy();
    expect(within(card).getByText(/1 条/)).toBeTruthy();
    const link = within(card).getByRole("link", { name: "查看分包履约记录 SUB-R-001" });
    expect(link.getAttribute("href")).toBe("/subcontracts?projectId=p1&relationId=relation-1");
  });

  it("一条施工日志关联多条履约记录时全部展示", async () => {
    await renderSiteLogs("p1", [
      record(),
      record({ record_id: "relation-3", code: "SUB-R-003", description: "二次结构施工" }),
    ]);
    const card = await screen.findByRole("region", { name: "分包履约记录" });
    expect(within(card).getByText("SUB-R-001")).toBeTruthy();
    expect(within(card).getByText("SUB-R-003")).toBeTruthy();
    expect(within(card).getByText("二次结构施工")).toBeTruthy();
    expect(within(card).getByText(/2 条/)).toBeTruthy();
  });

  it("没有关联履约记录时展示明确空状态", async () => {
    await renderSiteLogs("p1", []);
    const card = await screen.findByRole("region", { name: "分包履约记录" });
    expect(within(card).getByText("该施工日志暂无关联的分包履约记录。")).toBeTruthy();
    expect(within(card).queryByRole("table")).toBeNull();
  });

  it("分包履约摘要加载失败时展示真实错误而不是空数据", async () => {
    apiMocks.listProjects.mockResolvedValue(
      envelope([{ id: "p1", name: "一号项目", code: "P1" }]),
    );
    siteLogMocks.getSiteLog.mockRejectedValue(new Error("分包履约摘要服务不可用"));
    apiMocks.listSiteLogs.mockResolvedValue(envelope({ items: [siteLogItem("p1")] }));
    siteLogMocks.getSiteLogStatistics.mockResolvedValue(envelope({ total: 0 }));
    apiMocks.listWbsTasks.mockResolvedValue(envelope([]));
    render(<SiteLogsWorkspace />);

    const alert = await screen.findByText(/施工日志数据加载失败/);
    expect(alert.textContent).toContain("分包履约摘要服务不可用");
    expect(screen.queryByText("该施工日志暂无关联的分包履约记录。")).toBeNull();
  });

  it("切换项目后不显示其他项目的分包履约记录", async () => {
    await renderSiteLogs("p1", [record()]);
    expect(await screen.findByText("SUB-R-001")).toBeTruthy();

    cleanup();
    await renderSiteLogs("p2", []);
    expect(screen.queryByText("SUB-R-001")).toBeNull();
    const card = await screen.findByRole("region", { name: "分包履约记录" });
    expect(within(card).getByText("该施工日志暂无关联的分包履约记录。")).toBeTruthy();
  });

  it("深链 ?projectId=&logId= 定位施工日志后展示其分包履约记录", async () => {
    window.history.pushState({}, "", "/site-logs?projectId=p1&logId=log-1");
    await renderSiteLogs("p1", [record({ code: "SUB-R-DEEP" })]);
    expect(await screen.findByText("SUB-R-DEEP")).toBeTruthy();
    expect(siteLogMocks.getSiteLog).toHaveBeenCalledWith("p1", "log-1");
  });
});
