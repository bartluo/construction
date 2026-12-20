import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";

import { SiteLogsWorkspace } from "@/app/(app)/site-logs/site-logs-workspace";

const siteLogMocks = vi.hoisted(() => ({
  addAttachment: vi.fn(),
  addWorkItem: vi.fn(),
  archiveSiteLog: vi.fn(),
  createSiteLog: vi.fn(),
  getSiteLog: vi.fn(),
  getSiteLogStatistics: vi.fn(),
  linkSiteLogWbsTasks: vi.fn(),
  listSiteLogs: vi.fn(),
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

const apiMocks = vi.hoisted(() => ({
  listProjects: vi.fn(),
  listWbsTasks: vi.fn(),
  listLaborCompanies: vi.fn(),
  listLaborTeams: vi.fn(),
  getLaborTeam: vi.fn(),
}));

vi.mock("@/lib/site-log-api", () => siteLogMocks);

vi.mock("@/lib/api-client", () => ({
  ...apiMocks,
  getSiteLogMaterialTrace: () => new Promise(() => {}),
  getReceiptUsageDestinations: () => new Promise(() => {}),
  describeApiError: (error: unknown) => ({
    title: "请求失败",
    description: error instanceof Error ? error.message : "未知错误",
  }),
}));

const SECTION_NAMES = [
  "总览",
  "日志列表",
  "新建施工日志",
  "WBS 任务关联",
  "当日施工内容",
  "人员投入",
  "机械设备投入",
  "材料使用记录",
  "质量与安全情况",
  "现场协调事项",
  "附件与现场照片",
  "日志提交与归档",
  "日志统计分析",
] as const;

function envelope<T>(data: T) {
  return { data };
}

function siteLog(projectId: string, overrides: Record<string, unknown> = {}) {
  const second = projectId === "p2";
  return {
    id: second ? "log-2" : "log-1",
    project_id: projectId,
    log_no: second ? "SL-20261218-002" : "SL-20261217-001",
    log_date: "2026-12-17",
    weather: "晴",
    temperature: "12℃",
    construction_location: "A 区基坑",
    construction_team: "钢筋一班",
    title: "基坑开挖与支护施工",
    overview: "完成基坑东侧开挖 120m³。",
    supervisor_note: "",
    status: "draft",
    wbs_task_ids: [],
    wbs_tasks: [],
    testing_samples: [],
    safety_inspections: [],
    safety_issues: [],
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
    ...overrides,
  };
}

function testingSample(overrides: Record<string, unknown> = {}) {
  return {
    sample_id: "s1",
    sample_no: "S-001",
    sample_date: "2026-12-18",
    sample_name: "梁混凝土试块",
    specification: "C35",
    batch_no: "B-001",
    sample_quantity: "1.50",
    unit: "组",
    sample_location: "A区基坑",
    material_id: "m1",
    procurement_order_id: "po1",
    status: "sampled",
    sample_note: "东侧取样",
    ...overrides,
  };
}

function safetyInspection(overrides: Record<string, unknown> = {}) {
  return {
    inspection_id: "in1",
    code: "SIN-20261220-0001",
    type: "daily",
    title: "基坑日常检查",
    inspected_at: "2026-12-20T08:30:00Z",
    location: "A区基坑",
    result: "qualified",
    status: null,
    inspector: "王五",
    issue_count: 0,
    ...overrides,
  };
}

function safetyIssue(overrides: Record<string, unknown> = {}) {
  return {
    issue_id: "is1",
    code: "SIS-20261220-0001",
    title: "临边防护缺失",
    type: "protection",
    severity: "major",
    location: "A区基坑东侧",
    responsible_unit: "钢筋一班",
    responsible_person: "张三",
    rectification_deadline: "2026-12-25",
    status: "pending_review",
    inspection_id: "in1",
    inspection_code: "SIN-20261220-0001",
    rectification_id: "rc1",
    rectification_code: "SRC-20261220-0001",
    rectification_status: "submitted",
    rectification_completed_at: "2026-12-21T10:00:00Z",
    rectification_completion_description: "防护栏杆已补齐",
    review_id: "rv1",
    review_code: "SRV-20261222-0001",
    review_result: "passed",
    review_reviewed_at: "2026-12-22",
    review_opinion: "现场复核符合要求",
    ...overrides,
  };
}

function statistics() {
  return {
    total: 3,
    draft: 2,
    submitted: 1,
    returned: 0,
    archived: 0,
    by_date: [
      { log_date: "2026-12-17", count: 2 },
      { log_date: "2026-12-16", count: 1 },
    ],
    by_team: [{ team: "钢筋一班", count: 2 }],
    by_location: [{ location: "A 区基坑", count: 2 }],
    labor_trend: [{ log_date: "2026-12-17", value: 12 }],
    equipment_trend: [{ log_date: "2026-12-17", value: 3 }],
    material_summary: [
      { material_name: "商品混凝土", unit: "m3", total_quantity: "120.00", count: 1 },
    ],
    stop_count: 0,
    abnormal_count: 0,
  };
}

function mockProjectData(projectId: string, log: Record<string, unknown> = {}) {
  const item = siteLog(projectId, log);
  siteLogMocks.listSiteLogs.mockResolvedValue(envelope({ items: [item] }));
  siteLogMocks.getSiteLog.mockResolvedValue(envelope(item));
  siteLogMocks.getSiteLogStatistics.mockResolvedValue(envelope(statistics()));
  apiMocks.listWbsTasks.mockResolvedValue(
    envelope([
      {
        id: "t1",
        project_id: projectId,
        code: "WBS-01",
        name: "一层柱钢筋绑扎",
        parent_id: null,
        level: 1,
        order_index: 1,
        planned_start: "2026-11-01",
        planned_end: "2026-11-10",
        actual_start: null,
        actual_end: null,
        planned_percent: 100,
        actual_percent: 50,
        status: "in_progress",
        owner: "张工",
        note: "",
        site_log_ids: [],
        site_logs: [],
        material_usages: [],
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      },
    ]),
  );
}

async function renderWorkspace() {
  render(<SiteLogsWorkspace />);
  await screen.findByRole("tablist", { name: "施工日志与现场日报分区" });
  await waitFor(() => expect(screen.queryByText("正在加载施工日志…")).toBeNull());
  await waitFor(() => expect(screen.getByRole("tabpanel")).toHaveAttribute("id", "site-log-panel"));
}

async function openSection(name: string) {
  fireEvent.click(screen.getByRole("tab", { name }));
  await waitFor(() =>
    expect(screen.getByRole("tab", { name })).toHaveAttribute("aria-selected", "true"),
  );
}

beforeEach(() => {
  window.history.pushState({}, "", "/");
  Object.values(siteLogMocks).forEach((mock) => mock.mockReset());
  apiMocks.listProjects.mockReset();
  apiMocks.listWbsTasks.mockReset();
  apiMocks.listLaborCompanies.mockReset();
  apiMocks.listLaborTeams.mockReset();
  apiMocks.getLaborTeam.mockReset();
  apiMocks.listLaborCompanies.mockResolvedValue(envelope([]));
  apiMocks.listLaborTeams.mockResolvedValue(envelope([]));
  apiMocks.getLaborTeam.mockResolvedValue(envelope({ site_log_usages: [] }));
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

describe("施工日志工作台", () => {
  it("渲染 13 个分区并默认展示总览", async () => {
    await renderWorkspace();
    expect(screen.getAllByRole("tab").map((tab) => tab.textContent)).toEqual([...SECTION_NAMES]);
    expect(screen.getByRole("tab", { name: "总览" })).toHaveAttribute("aria-selected", "true");
    await waitFor(() => {
      const panel = screen.getByRole("tabpanel");
      expect(within(panel).getByText("SL-20261217-001")).toBeTruthy();
      expect(within(panel).getByText("3")).toBeTruthy();
    });
  });

  it("深链按 projectId + logId 定位指定项目的施工日志", async () => {
    window.history.pushState({}, "", "/site-logs?projectId=p2&logId=log-2");
    mockProjectData("p2", { log_no: "SL-P2-DEEP" });
    await renderWorkspace();
    expect(await screen.findByText("SL-P2-DEEP")).toBeTruthy();
    expect(siteLogMocks.getSiteLog).toHaveBeenCalledWith("p2", "log-2");
  });

  it("WBS 任务关联分区展示已关联任务并提供解除关联", async () => {
    mockProjectData("p1", {
      wbs_task_ids: ["t1"],
      wbs_tasks: [
        {
          id: "t1",
          code: "WBS-01",
          name: "一层柱钢筋绑扎",
          level: 1,
          status: "in_progress",
          planned_start: "2026-11-01",
          planned_end: "2026-11-10",
        },
      ],
    });
    siteLogMocks.unlinkSiteLogWbsTask.mockResolvedValue(envelope(siteLog("p1")));
    await renderWorkspace();
    await openSection("WBS 任务关联");
    expect(screen.getByText("WBS-01")).toBeTruthy();
    expect(screen.getByText("一层柱钢筋绑扎")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "解除关联 WBS-01" }));
    await waitFor(() =>
      expect(siteLogMocks.unlinkSiteLogWbsTask).toHaveBeenCalledWith("p1", "log-1", "t1"),
    );
  });

  it("WBS 任务关联分区可关联未关联任务", async () => {
    siteLogMocks.linkSiteLogWbsTasks.mockResolvedValue(envelope(siteLog("p1")));
    await renderWorkspace();
    await openSection("WBS 任务关联");
    fireEvent.change(screen.getByLabelText("选择 WBS 任务"), { target: { value: "t1" } });
    fireEvent.click(screen.getByRole("button", { name: "关联任务" }));
    await waitFor(() =>
      expect(siteLogMocks.linkSiteLogWbsTasks).toHaveBeenCalledWith("p1", "log-1", ["t1"]),
    );
  });

  it("切换项目后重新加载对应项目数据", async () => {
    await renderWorkspace();
    mockProjectData("p2");
    fireEvent.change(screen.getByLabelText("选择项目"), { target: { value: "p2" } });
    await waitFor(() => expect(screen.queryByText("正在加载施工日志…")).toBeNull());
    expect(siteLogMocks.listSiteLogs).toHaveBeenCalledWith(
      "p2",
      expect.objectContaining({ page: 1 }),
    );
    await waitFor(() => expect(siteLogMocks.getSiteLog).toHaveBeenCalledWith("p2", "log-2"));
    expect(await screen.findByText("SL-20261218-002")).toBeTruthy();
  });

  it("新建施工日志表单提交调用 createSiteLog", async () => {
    await renderWorkspace();
    await openSection("新建施工日志");

    siteLogMocks.createSiteLog.mockResolvedValue(envelope(siteLog("p1")));
    fireEvent.change(screen.getByLabelText(/^施工日期/), { target: { value: "2026-12-18" } });
    fireEvent.change(screen.getByLabelText(/^天气/), { target: { value: "多云" } });
    fireEvent.change(screen.getByLabelText("温度"), { target: { value: "10℃" } });
    fireEvent.change(screen.getByLabelText(/^施工部位/), { target: { value: "B 区主体" } });
    fireEvent.change(screen.getByLabelText("施工班组"), { target: { value: "木工班" } });
    fireEvent.change(screen.getByLabelText(/^日志标题/), { target: { value: "主体模板支设" } });
    fireEvent.change(screen.getByLabelText("总体情况摘要"), {
      target: { value: "完成三层模板支设。" },
    });
    fireEvent.submit(screen.getByRole("form", { name: "新建施工日志表单" }));

    await waitFor(() =>
      expect(siteLogMocks.createSiteLog).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({
          log_date: "2026-12-18",
          weather: "多云",
          title: "主体模板支设",
          construction_location: "B 区主体",
        }),
      ),
    );
    await waitFor(() => expect(siteLogMocks.listSiteLogs.mock.calls.length).toBeGreaterThan(1));
  });

  it("施工内容新增调用 addWorkItem、删除调用 removeWorkItem", async () => {
    await renderWorkspace();
    await openSection("当日施工内容");

    siteLogMocks.addWorkItem.mockResolvedValue(
      envelope({ id: "wi-9", wbs_task_id: null, content: "绑扎基础钢筋" }),
    );
    fireEvent.change(screen.getByLabelText("施工内容"), { target: { value: "绑扎基础钢筋" } });
    fireEvent.change(screen.getByLabelText("计划工程量"), { target: { value: "10.00" } });
    fireEvent.submit(screen.getByRole("form", { name: "新增施工内容表单" }));
    await waitFor(() =>
      expect(siteLogMocks.addWorkItem).toHaveBeenCalledWith(
        "p1",
        "log-1",
        expect.objectContaining({ content: "绑扎基础钢筋", planned_quantity: "10.00" }),
      ),
    );
    await waitFor(() => expect(screen.queryByText("正在加载施工日志…")).toBeNull());

    mockProjectData("p1", {
      work_items: [
        {
          id: "wi-1",
          wbs_task_id: null,
          construction_location: "A 区基坑",
          process: "钢筋",
          content: "绑扎基础钢筋",
          planned_quantity: "10.00",
          actual_quantity: "9.50",
          unit: "t",
          completion: "95%",
          construction_team: "钢筋一班",
          remark: "",
        },
      ],
    });
    fireEvent.click(screen.getByRole("button", { name: "刷新数据" }));
    await waitFor(() => expect(screen.queryByText("正在加载施工日志…")).toBeNull());
    await waitFor(() => expect(screen.getByText("绑扎基础钢筋")).toBeTruthy());
    fireEvent.click(screen.getByRole("button", { name: /删除施工内容/ }));
    await waitFor(() =>
      expect(siteLogMocks.removeWorkItem).toHaveBeenCalledWith("p1", "log-1", "wi-1"),
    );
  });

  it("草稿日志可提交并调用 submitSiteLog", async () => {
    await renderWorkspace();
    await openSection("日志提交与归档");

    siteLogMocks.submitSiteLog.mockResolvedValue(envelope(siteLog("p1", { status: "submitted" })));
    fireEvent.change(screen.getByLabelText("流转意见"), { target: { value: "同意提交" } });
    fireEvent.click(screen.getByRole("button", { name: "提交" }));
    await waitFor(() =>
      expect(siteLogMocks.submitSiteLog).toHaveBeenCalledWith("p1", "log-1", "同意提交"),
    );
  });

  it("已提交日志展示退回与归档按钮，归档调用 archiveSiteLog", async () => {
    await renderWorkspace();
    mockProjectData("p1", {
      status: "submitted",
      events: [
        {
          id: "e1",
          action: "submit",
          from_status: "draft",
          to_status: "submitted",
          comment: "",
          operator: "张三",
          created_at: "2026-12-17 09:00:00",
        },
      ],
    });
    fireEvent.click(screen.getByRole("button", { name: "刷新数据" }));
    await waitFor(() => expect(screen.queryByText("正在加载施工日志…")).toBeNull());
    await openSection("日志提交与归档");

    expect(screen.getByRole("button", { name: "退回" })).toBeTruthy();
    siteLogMocks.archiveSiteLog.mockResolvedValue(envelope(siteLog("p1", { status: "archived" })));
    fireEvent.click(screen.getByRole("button", { name: "归档" }));
    await waitFor(() =>
      expect(siteLogMocks.archiveSiteLog).toHaveBeenCalledWith("p1", "log-1", ""),
    );
  });

  it("已归档日志展示禁止编辑提示", async () => {
    await renderWorkspace();
    mockProjectData("p1", { status: "archived" });
    fireEvent.click(screen.getByRole("button", { name: "刷新数据" }));
    await waitFor(() => expect(screen.queryByText("正在加载施工日志…")).toBeNull());
    await openSection("日志提交与归档");

    expect(screen.getByText(/已归档，禁止编辑/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "提交" })).toBeNull();
    expect(screen.queryByRole("button", { name: "归档" })).toBeNull();
  });

  it("日志列表筛选条件传递给 listSiteLogs", async () => {
    await renderWorkspace();
    await openSection("日志列表");

    fireEvent.change(screen.getByLabelText("按日期筛选"), { target: { value: "2026-12-17" } });
    fireEvent.change(screen.getByLabelText("按状态筛选"), { target: { value: "submitted" } });
    fireEvent.change(screen.getByLabelText("按关键词搜索"), { target: { value: "基坑" } });
    fireEvent.click(screen.getByRole("button", { name: "查询" }));

    await waitFor(() =>
      expect(siteLogMocks.listSiteLogs).toHaveBeenLastCalledWith(
        "p1",
        expect.objectContaining({
          log_date: "2026-12-17",
          status: "submitted",
          search: "基坑",
          page: 1,
        }),
      ),
    );
  });

  it("加载失败时展示错误并可重试恢复", async () => {
    siteLogMocks.listSiteLogs.mockRejectedValueOnce(new Error("网络中断"));
    render(<SiteLogsWorkspace />);
    const alert = await screen.findByText(/施工日志数据加载失败/);
    expect(alert.textContent).toContain("网络中断");
    mockProjectData("p1");
    fireEvent.click(within(alert).getByRole("button", { name: "重试" }));
    await waitFor(() => expect(screen.queryByText("正在加载施工日志…")).toBeNull());
    expect(screen.getByText("SL-20261217-001")).toBeTruthy();
  });

  it("人员投入整表保存调用 setLaborRecords", async () => {
    await renderWorkspace();
    mockProjectData("p1", {
      labor_records: [
        {
          id: "lr-1",
          labor_company: "劳务一队",
          team: "钢筋一班",
          trade: "钢筋工",
          attendance_count: 10,
          working_count: 10,
          absence_count: 0,
          work_content: "绑扎钢筋",
          remark: "",
        },
      ],
    });
    fireEvent.click(screen.getByRole("button", { name: "刷新数据" }));
    await waitFor(() => expect(screen.queryByText("正在加载施工日志…")).toBeNull());
    await openSection("人员投入");

    const row = await screen.findByRole("group", { name: "人员记录 1" });
    fireEvent.change(within(row).getByLabelText("出勤人数"), { target: { value: "12" } });
    siteLogMocks.setLaborRecords.mockResolvedValue(envelope([]));
    fireEvent.click(screen.getByRole("button", { name: "保存人员投入" }));
    await waitFor(() =>
      expect(siteLogMocks.setLaborRecords).toHaveBeenCalledWith(
        "p1",
        "log-1",
        expect.arrayContaining([
          expect.objectContaining({ attendance_count: 12, labor_company: "劳务一队" }),
        ]),
      ),
    );
  });

  it("无数据分区展示空状态", async () => {
    await renderWorkspace();
    await openSection("人员投入");
    expect(screen.getByText("暂无记录")).toBeTruthy();
  });

  const laborCompanies = [
    {
      id: "co-1",
      project_id: "p1",
      name: "劳务公司甲",
      credit_code: "91110108MA01ABCD2K",
      legal_person: "张三",
      phone: "13800138000",
      address: "北京市",
      status: "active",
      note: "",
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z",
    },
    {
      id: "co-2",
      project_id: "p1",
      name: "劳务公司乙",
      credit_code: "91310101MA1FL2XY3P",
      legal_person: "李四",
      phone: "13900139000",
      address: "上海市",
      status: "active",
      note: "",
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z",
    },
  ];
  const laborTeams = [
    {
      id: "tm-1",
      project_id: "p1",
      code: "T-01",
      name: "钢筋班",
      company_id: "co-1",
      company_name: "劳务公司甲",
      leader: "",
      trade: "钢筋",
      work_area: "",
      planned_count: 0,
      current_count: 0,
      status: "active",
      note: "",
      status_events: [],
      site_log_usages: [],
      idempotency_key: null,
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z",
    },
    {
      id: "tm-2",
      project_id: "p1",
      code: "T-02",
      name: "木工班",
      company_id: "co-2",
      company_name: "劳务公司乙",
      leader: "",
      trade: "木工",
      work_area: "",
      planned_count: 0,
      current_count: 0,
      status: "active",
      note: "",
      status_events: [],
      site_log_usages: [],
      idempotency_key: null,
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z",
    },
  ];

  async function openLaborWithRecords(logOverride: Record<string, unknown> = {}) {
    mockProjectData("p1", {
      labor_records: [
        {
          id: "lr-1",
          labor_company: "劳务公司甲",
          team: "钢筋班",
          company_id: "co-1",
          team_id: "tm-1",
          trade: "钢筋工",
          attendance_count: 10,
          working_count: 10,
          absence_count: 0,
          work_content: "绑扎钢筋",
          remark: "",
          ...logOverride,
        },
      ],
    });
    apiMocks.listLaborCompanies.mockResolvedValue(envelope(laborCompanies));
    apiMocks.listLaborTeams.mockResolvedValue(envelope(laborTeams));
    await renderWorkspace();
    fireEvent.click(screen.getByRole("button", { name: "刷新数据" }));
    await waitFor(() => expect(screen.queryByText("正在加载施工日志…")).toBeNull());
    await openSection("人员投入");
    return (await screen.findByRole("group", { name: "人员记录 1" }));
  }

  it("人员投入可选择劳务公司与班组并回显已有组织", async () => {
    const row = await openLaborWithRecords();
    const companySelect = within(row).getByLabelText("劳务公司") as HTMLSelectElement;
    const teamSelect = within(row).getByLabelText("劳务班组") as HTMLSelectElement;
    expect(companySelect.value).toBe("co-1");
    expect(teamSelect.value).toBe("tm-1");
    expect(within(row).getByRole("option", { name: "劳务公司甲" })).toBeTruthy();
    expect(within(row).getByRole("option", { name: "钢筋班" })).toBeTruthy();
  });

  it("切换劳务公司后班组选项按公司过滤", async () => {
    const row = await openLaborWithRecords();
    const companySelect = within(row).getByLabelText("劳务公司") as HTMLSelectElement;
    fireEvent.change(companySelect, { target: { value: "co-2" } });
    const teamSelect = within(row).getByLabelText("劳务班组") as HTMLSelectElement;
    const optionNames = Array.from(teamSelect.options).map((option) => option.textContent);
    expect(optionNames).toContain("木工班");
    expect(optionNames).not.toContain("钢筋班");
    expect(teamSelect.value).toBe("");
  });

  it("解除组织关联时提交 null 并保留记录字段", async () => {
    const row = await openLaborWithRecords();
    fireEvent.change(within(row).getByLabelText("劳务公司"), { target: { value: "" } });
    siteLogMocks.setLaborRecords.mockResolvedValue(envelope([]));
    fireEvent.click(screen.getByRole("button", { name: "保存人员投入" }));
    await waitFor(() =>
      expect(siteLogMocks.setLaborRecords).toHaveBeenCalledWith(
        "p1",
        "log-1",
        expect.arrayContaining([
          expect.objectContaining({ company_id: null, team_id: null, labor_company: "劳务公司甲" }),
        ]),
      ),
    );
  });

  it("保存失败时展示后端真实错误", async () => {
    const row = await openLaborWithRecords();
    fireEvent.change(within(row).getByLabelText("出勤人数"), { target: { value: "12" } });
    siteLogMocks.setLaborRecords.mockRejectedValue(new Error("劳务班组不属于所选劳务公司"));
    fireEvent.click(screen.getByRole("button", { name: "保存人员投入" }));
    expect(await screen.findByText(/劳务班组不属于所选劳务公司/)).toBeTruthy();
  });

  it("未关联时继续支持自由文本录入", async () => {
    mockProjectData("p1", {
      labor_records: [
        {
          id: "lr-1",
          labor_company: "自由公司",
          team: "自由班组",
          trade: "钢筋工",
          attendance_count: 5,
          working_count: 5,
          absence_count: 0,
          work_content: "现场记录",
          remark: "",
        },
      ],
    });
    await renderWorkspace();
    fireEvent.click(screen.getByRole("button", { name: "刷新数据" }));
    await waitFor(() => expect(screen.queryByText("正在加载施工日志…")).toBeNull());
    await openSection("人员投入");
    const row = await screen.findByRole("group", { name: "人员记录 1" });
    expect((within(row).getByLabelText("劳务公司") as HTMLSelectElement).value).toBe("");
    expect((within(row).getByLabelText("班组（文本）") as HTMLInputElement).value).toBe("自由班组");
  });

  it("材料使用记录每条可选择本项目 WBS 施工任务并回显", async () => {
    await renderWorkspace();
    mockProjectData("p1", {
      material_records: [
        {
          id: "mt-1",
          material_id: null,
          material_name: "螺纹钢",
          specification: "HRB400 Φ20",
          used_quantity: "3.5",
          unit: "t",
          usage_location: "首层柱",
          wbs_task_id: "t1",
          remark: "",
        },
        {
          id: "mt-2",
          material_id: null,
          material_name: "商品混凝土",
          specification: "C30",
          used_quantity: "12",
          unit: "m3",
          usage_location: "首层梁",
          wbs_task_id: null,
          remark: "",
        },
      ],
    });
    fireEvent.click(screen.getByRole("button", { name: "刷新数据" }));
    await waitFor(() => expect(screen.queryByText("正在加载施工日志…")).toBeNull());
    await openSection("材料使用记录");

    const first = await screen.findByRole("group", { name: "材料记录 1" });
    const second = screen.getByRole("group", { name: "材料记录 2" });
    const firstSelect = within(first).getByLabelText("关联施工任务") as HTMLSelectElement;
    const secondSelect = within(second).getByLabelText("关联施工任务") as HTMLSelectElement;
    expect(firstSelect.value).toBe("t1");
    expect(secondSelect.value).toBe("");
    const options = within(firstSelect).getAllByRole("option").map((item) => item.textContent);
    expect(options).toEqual(["不关联任务", "WBS-01 一层柱钢筋绑扎"]);
  });

  it("材料记录选择任务后保存调用 setMaterialRecords 并提交 wbs_task_id", async () => {
    await renderWorkspace();
    mockProjectData("p1", {
      material_records: [
        {
          id: "mt-1",
          material_id: null,
          material_name: "螺纹钢",
          specification: "HRB400 Φ20",
          used_quantity: "3.5",
          unit: "t",
          usage_location: "首层柱",
          wbs_task_id: null,
          remark: "",
        },
      ],
    });
    fireEvent.click(screen.getByRole("button", { name: "刷新数据" }));
    await waitFor(() => expect(screen.queryByText("正在加载施工日志…")).toBeNull());
    await openSection("材料使用记录");

    const row = await screen.findByRole("group", { name: "材料记录 1" });
    fireEvent.change(within(row).getByLabelText("关联施工任务"), { target: { value: "t1" } });
    siteLogMocks.setMaterialRecords.mockResolvedValue(envelope([]));
    fireEvent.click(screen.getByRole("button", { name: "保存材料记录" }));
    await waitFor(() =>
      expect(siteLogMocks.setMaterialRecords).toHaveBeenCalledWith(
        "p1",
        "log-1",
        expect.arrayContaining([
          expect.objectContaining({ material_name: "螺纹钢", wbs_task_id: "t1" }),
        ]),
      ),
    );
  });

  it("解除物料与任务关联时提交 null 而不是空字符串", async () => {
    await renderWorkspace();
    mockProjectData("p1", {
      material_records: [
        {
          id: "mt-1",
          material_id: null,
          material_name: "螺纹钢",
          specification: "HRB400 Φ20",
          used_quantity: "3.5",
          unit: "t",
          usage_location: "首层柱",
          wbs_task_id: "t1",
          remark: "",
        },
      ],
    });
    fireEvent.click(screen.getByRole("button", { name: "刷新数据" }));
    await waitFor(() => expect(screen.queryByText("正在加载施工日志…")).toBeNull());
    await openSection("材料使用记录");

    const row = await screen.findByRole("group", { name: "材料记录 1" });
    fireEvent.change(within(row).getByLabelText("关联施工任务"), { target: { value: "" } });
    siteLogMocks.setMaterialRecords.mockResolvedValue(envelope([]));
    fireEvent.click(screen.getByRole("button", { name: "保存材料记录" }));
    await waitFor(() =>
      expect(siteLogMocks.setMaterialRecords).toHaveBeenCalledWith(
        "p1",
        "log-1",
        [expect.objectContaining({ material_name: "螺纹钢", wbs_task_id: null })],
      ),
    );
  });

  it("保存材料记录失败时展示真实错误提示", async () => {
    await renderWorkspace();
    mockProjectData("p1", {
      material_records: [
        {
          id: "mt-1",
          material_id: null,
          material_name: "螺纹钢",
          specification: "HRB400 Φ20",
          used_quantity: "3.5",
          unit: "t",
          usage_location: "首层柱",
          wbs_task_id: "t1",
          remark: "",
        },
      ],
    });
    fireEvent.click(screen.getByRole("button", { name: "刷新数据" }));
    await waitFor(() => expect(screen.queryByText("正在加载施工日志…")).toBeNull());
    await openSection("材料使用记录");

    siteLogMocks.setMaterialRecords.mockRejectedValue(
      new Error("关联 WBS 任务不存在或不属于当前项目"),
    );
    fireEvent.click(await screen.findByRole("button", { name: "保存材料记录" }));
    expect(await screen.findByText(/关联 WBS 任务不存在或不属于当前项目/)).toBeTruthy();
  });

  it("WBS 任务列表加载失败时材料分区展示提示", async () => {
    await renderWorkspace();
    mockProjectData("p1", {
      material_records: [
        {
          id: "mt-1",
          material_id: null,
          material_name: "螺纹钢",
          specification: "HRB400 Φ20",
          used_quantity: "3.5",
          unit: "t",
          usage_location: "首层柱",
          wbs_task_id: null,
          remark: "",
        },
      ],
    });
    apiMocks.listWbsTasks.mockRejectedValue(new Error("WBS 服务不可用"));
    fireEvent.click(screen.getByRole("button", { name: "刷新数据" }));
    await waitFor(() => expect(screen.queryByText("正在加载施工日志…")).toBeNull());
    await openSection("材料使用记录");
    expect(await screen.findByText(/WBS 任务加载失败/)).toBeTruthy();
  });

  it("施工日志详情展示关联的试验检测取样记录", async () => {
    mockProjectData("p1", { testing_samples: [testingSample()] });
    await renderWorkspace();

    expect(await screen.findByText("试验检测记录")).toBeTruthy();
    expect(screen.getByText("S-001")).toBeTruthy();
    expect(screen.getByText("2026-12-18")).toBeTruthy();
    expect(screen.getByText("梁混凝土试块")).toBeTruthy();
    expect(screen.getByText("C35")).toBeTruthy();
    expect(screen.getByText("B-001")).toBeTruthy();
    expect(screen.getByText("1.50 组")).toBeTruthy();
    expect(screen.getByText("A区基坑")).toBeTruthy();
    expect(screen.getByText("已取样")).toBeTruthy();
    expect(screen.getByText("材料 m1 / 采购单 po1")).toBeTruthy();
    expect(screen.getByText("东侧取样")).toBeTruthy();
  });

  it("施工日志详情展示多条取样记录并使用检测状态文案", async () => {
    mockProjectData("p1", {
      testing_samples: [
        testingSample(),
        testingSample({
          sample_id: "s2",
          sample_no: "S-002",
          sample_name: "柱混凝土试块",
          status: "reported",
          material_id: null,
          procurement_order_id: null,
          sample_note: "",
        }),
      ],
    });
    await renderWorkspace();

    expect(await screen.findByText("S-001")).toBeTruthy();
    expect(screen.getByText("S-002")).toBeTruthy();
    expect(screen.getByText("已取样")).toBeTruthy();
    expect(screen.getByText("已报告")).toBeTruthy();
    expect(screen.getByText("2 条")).toBeTruthy();
  });

  it("没有关联取样记录时展示明确空状态", async () => {
    await renderWorkspace();
    expect(await screen.findByText("试验检测记录")).toBeTruthy();
    expect(screen.getByText(/暂无试验检测记录/)).toBeTruthy();
    expect(screen.getByText("0 条")).toBeTruthy();
  });

  it("试验检测记录加载失败时展示真实错误而不是空数据", async () => {
    siteLogMocks.getSiteLog.mockRejectedValue(new Error("试验检测摘要服务不可用"));
    render(<SiteLogsWorkspace />);
    const alert = await screen.findByText(/施工日志数据加载失败/);
    expect(alert.textContent).toContain("试验检测摘要服务不可用");
    expect(screen.queryByText(/暂无试验检测记录/)).toBeNull();
  });

  it("查看取样记录入口跳转到检测模块取样管理并携带样品 ID", async () => {
    mockProjectData("p1", { testing_samples: [testingSample()] });
    await renderWorkspace();
    const link = await screen.findByRole("link", { name: "查看取样记录" });
    expect(link.getAttribute("href")).toBe(
      "/testing?section=%E5%8F%96%E6%A0%B7%E7%AE%A1%E7%90%86&sampleId=s1",
    );
  });

  it("施工日志详情展示单条关联安全检查记录", async () => {
    mockProjectData("p1", {
      safety_inspections: [safetyInspection({ issue_count: 2, status: "closed" })],
    });
    await renderWorkspace();
    expect(await screen.findByText("SIN-20261220-0001")).toBeTruthy();
    expect(screen.getByText("基坑日常检查")).toBeTruthy();
    expect(screen.getByText("A区基坑")).toBeTruthy();
    expect(screen.getByText("王五")).toBeTruthy();
    expect(screen.getByText("2 项")).toBeTruthy();
    expect(screen.getByText("closed")).toBeTruthy();
    expect(screen.getByText(/1 条/)).toBeTruthy();
  });

  it("施工日志详情展示多条关联安全检查记录并携带定位参数跳转", async () => {
    mockProjectData("p1", {
      safety_inspections: [
        safetyInspection(),
        safetyInspection({
          inspection_id: "in2",
          code: "SIN-20261220-0002",
          title: "临边防护复查",
          type: "special",
          result: "unqualified",
          inspector: "李四",
        }),
      ],
    });
    await renderWorkspace();
    expect(await screen.findByText("SIN-20261220-0001")).toBeTruthy();
    expect(screen.getByText("SIN-20261220-0002")).toBeTruthy();
    expect(screen.getByText(/2 条/)).toBeTruthy();
    const link = screen.getByRole("link", { name: "查看安全检查 SIN-20261220-0002" });
    expect(link.getAttribute("href")).toBe("/safety?inspectionId=in2");
  });

  it("没有关联安全检查记录时展示明确空状态", async () => {
    await renderWorkspace();
    expect(await screen.findByText("安全检查记录")).toBeTruthy();
    expect(screen.getByText(/尚未关联安全检查记录/)).toBeTruthy();
    expect(screen.getByText("0 条")).toBeTruthy();
  });

  it("安全检查摘要加载失败时展示真实错误而不是空数据", async () => {
    siteLogMocks.getSiteLog.mockRejectedValue(new Error("安全检查摘要服务不可用"));
    render(<SiteLogsWorkspace />);
    const alert = await screen.findByText(/施工日志数据加载失败/);
    expect(alert.textContent).toContain("安全检查摘要服务不可用");
    expect(screen.queryByText(/尚未关联安全检查记录/)).toBeNull();
  });

  it("施工日志详情展示单条关联安全隐患及整改进展", async () => {
    mockProjectData("p1", { safety_issues: [safetyIssue()] });
    await renderWorkspace();

    expect(await screen.findByText("安全隐患与整改进展")).toBeTruthy();
    expect(screen.getByText("SIS-20261220-0001")).toBeTruthy();
    expect(screen.getByText("临边防护缺失")).toBeTruthy();
    expect(screen.getByText("防护缺失")).toBeTruthy();
    expect(screen.getByText("较严重")).toBeTruthy();
    expect(screen.getByText("A区基坑东侧")).toBeTruthy();
    expect(screen.getByText("钢筋一班 / 张三")).toBeTruthy();
    expect(screen.getByText("2026-12-25")).toBeTruthy();
    expect(screen.getByText("待复查")).toBeTruthy();
    expect(screen.getByText(/1 条/)).toBeTruthy();
  });

  it("施工日志隐患摘要展示整改状态与复查结果", async () => {
    mockProjectData("p1", {
      safety_issues: [
        safetyIssue({
          review_result: "failed",
          review_opinion: "仍不符合要求，继续整改",
        }),
      ],
    });
    await renderWorkspace();

    expect(await screen.findByText("SRC-20261220-0001")).toBeTruthy();
    const table = screen.getByRole("table", { name: "关联安全隐患与整改进展" });
    expect(within(table).getByText("已提交")).toBeTruthy();
    expect(within(table).getByText("防护栏杆已补齐")).toBeTruthy();
    expect(within(table).getByText("SRV-20261222-0001")).toBeTruthy();
    expect(within(table).getByText("不通过")).toBeTruthy();
    expect(within(table).getByText("仍不符合要求，继续整改")).toBeTruthy();
  });

  it("施工日志详情展示多条关联安全隐患", async () => {
    mockProjectData("p1", {
      safety_issues: [
        safetyIssue(),
        safetyIssue({
          issue_id: "is2",
          code: "SIS-20261220-0002",
          title: "安全通道堵塞",
          type: "other",
          severity: "minor",
          status: "closed",
          rectification_id: null,
          rectification_code: null,
          rectification_status: null,
          rectification_completed_at: null,
          rectification_completion_description: null,
          review_id: null,
          review_code: null,
          review_result: null,
          review_reviewed_at: null,
          review_opinion: null,
        }),
      ],
    });
    await renderWorkspace();

    expect(await screen.findByText("SIS-20261220-0001")).toBeTruthy();
    expect(screen.getByText("SIS-20261220-0002")).toBeTruthy();
    expect(screen.getByText("安全通道堵塞")).toBeTruthy();
    expect(screen.getByText(/2 条/)).toBeTruthy();
  });

  it("没有关联安全隐患时展示明确空状态", async () => {
    await renderWorkspace();
    expect(await screen.findByText("安全隐患与整改进展")).toBeTruthy();
    expect(screen.getByText(/暂无关联的安全隐患/)).toBeTruthy();
    expect(within(screen.getByRole("tabpanel")).getAllByText("只读摘要 · 0 条").length).toBe(4);
  });

  it("安全隐患摘要加载失败时展示真实错误而不是空数据", async () => {
    siteLogMocks.getSiteLog.mockRejectedValue(new Error("安全隐患摘要服务不可用"));
    render(<SiteLogsWorkspace />);
    const alert = await screen.findByText(/施工日志数据加载失败/);
    expect(alert.textContent).toContain("安全隐患摘要服务不可用");
    expect(screen.queryByText(/暂无关联的安全隐患/)).toBeNull();
  });

  it("隐患详情与来源检查跳转携带定位参数", async () => {
    mockProjectData("p1", { safety_issues: [safetyIssue()] });
    await renderWorkspace();

    const issueLink = await screen.findByRole("link", { name: "查看安全隐患 SIS-20261220-0001" });
    expect(issueLink.getAttribute("href")).toBe("/safety?issueId=is1");
    const detailLink = screen.getByRole("link", { name: "查看隐患详情 SIS-20261220-0001" });
    expect(detailLink.getAttribute("href")).toBe("/safety?issueId=is1");
    const inspectionLink = screen.getByRole("link", { name: "查看来源安全检查 SIN-20261220-0001" });
    expect(inspectionLink.getAttribute("href")).toBe("/safety?inspectionId=in1");
  });

  it("切换项目后不显示其他项目的关联安全隐患", async () => {
    await renderWorkspace();
    mockProjectData("p1", { safety_issues: [safetyIssue()] });
    fireEvent.click(screen.getByRole("button", { name: "刷新数据" }));
    await waitFor(() => expect(screen.queryByText("正在加载施工日志…")).toBeNull());
    expect(await screen.findByText("SIS-20261220-0001")).toBeTruthy();

    mockProjectData("p2", { safety_issues: [] });
    fireEvent.change(screen.getByLabelText("选择项目"), { target: { value: "p2" } });
    await waitFor(() => expect(siteLogMocks.getSiteLog).toHaveBeenCalledWith("p2", "log-2"));
    expect(screen.queryByText("SIS-20261220-0001")).toBeNull();
    expect(screen.getByText(/暂无关联的安全隐患/)).toBeTruthy();
  });
});
