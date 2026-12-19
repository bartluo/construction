import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";

import type {
  LaborArchive,
  LaborAttendance,
  LaborCertificate,
  LaborCompany,
  LaborEntry,
  LaborExit,
  LaborLeave,
  LaborOverview,
  LaborPerson,
  LaborStatistics,
  LaborTeam,
  LaborTraining,
  LaborWarning,
  LaborWage,
  Project,
} from "@/lib/api-client";
import { LaborWorkspace } from "@/app/(app)/labor/labor-workspace";

const apiMocks = vi.hoisted(() => ({
  acceptLaborEntry: vi.fn(),
  acceptLaborExit: vi.fn(),
  advanceLaborWage: vi.fn(),
  approveLaborLeave: vi.fn(),
  assignTeamMember: vi.fn(),
  changeTeamLeader: vi.fn(),
  correctLaborAttendance: vi.fn(),
  correctLaborWage: vi.fn(),
  createLaborAttendance: vi.fn(),
  createLaborCertificate: vi.fn(),
  createLaborCompany: vi.fn(),
  createLaborEntry: vi.fn(),
  createLaborExit: vi.fn(),
  createLaborLeave: vi.fn(),
  createLaborPerson: vi.fn(),
  createLaborTeam: vi.fn(),
  createLaborTraining: vi.fn(),
  createLaborWage: vi.fn(),
  deleteLaborWage: vi.fn(),
  disableLaborCompany: vi.fn(),
  disableLaborPerson: vi.fn(),
  disableLaborTeam: vi.fn(),
  getLaborArchive: vi.fn(),
  getLaborOverview: vi.fn(),
  getLaborStatistics: vi.fn(),
  getLaborTeam: vi.fn(),
  listLaborArchive: vi.fn(),
  listLaborAttendance: vi.fn(),
  listLaborCertificates: vi.fn(),
  listLaborCompanies: vi.fn(),
  listLaborEntries: vi.fn(),
  listLaborExits: vi.fn(),
  listLaborLeaves: vi.fn(),
  listLaborPersons: vi.fn(),
  listLaborTeams: vi.fn(),
  listLaborTrainings: vi.fn(),
  listLaborWages: vi.fn(),
  listLaborWarnings: vi.fn(),
  listProjects: vi.fn(),
  listTeamHistory: vi.fn(),
  listTeamMembers: vi.fn(),
  recordLaborTraining: vi.fn(),
  transferOutTeamMember: vi.fn(),
  updateLaborCertificate: vi.fn(),
  updateLaborCompany: vi.fn(),
  updateLaborPerson: vi.fn(),
  updateLaborTeam: vi.fn(),
  updateLaborWage: vi.fn(),
  verifyLaborCertificate: vi.fn(),
}));

vi.mock("@/lib/api-client", () => ({
  ...apiMocks,
  ApiClientError: class ApiClientError extends Error {
    readonly status: number;
    readonly code: string;
    readonly requestId?: string;

    constructor(status: number, code: string, message: string, requestId?: string) {
      super(message);
      this.name = "ApiClientError";
      this.status = status;
      this.code = code;
      this.requestId = requestId;
    }
  },
  describeApiError: (error: unknown) => ({
    title: "请求失败",
    description: error instanceof Error ? error.message : "未知错误",
  }),
}));

const DEMO_NOTICE = "DEMO ONLY";
const RAW_ID = "110101199001011234";
const RAW_PHONE = "13800138000";
const MASKED_ID = "110101********1234";
const MASKED_PHONE = "138****8000";

const TAB_PANELS = [
  { name: "劳务总览", panel: "劳务总览" },
  { name: "人员档案", panel: "人员档案" },
  { name: "劳务公司", panel: "劳务公司" },
  { name: "班组管理", panel: "班组管理" },
  { name: "人员进场", panel: "人员进场" },
  { name: "人员退场", panel: "人员退场" },
  { name: "工种与证书", panel: "工种与证书" },
  { name: "考勤管理", panel: "考勤管理" },
  { name: "月度考勤", panel: "月度考勤" },
  { name: "请假管理", panel: "请假管理" },
  { name: "教育培训", panel: "教育培训" },
  { name: "安全交底", panel: "安全交底" },
  { name: "工资台账", panel: "工资台账" },
  { name: "人员档案与预警", panel: "预警清单" },
] as const;

const TAB_NAMES = TAB_PANELS.map((tab) => tab.name);

const projectP1: Project = {
  id: "p1",
  code: "PRJ-001",
  name: "示例项目",
  status: "active",
  start_date: null,
  end_date: null,
  description: null,
};

const projectP2: Project = {
  id: "p2",
  code: "PRJ-002",
  name: "第二个项目",
  status: "active",
  start_date: null,
  end_date: null,
  description: null,
};

function envelope<T>(data: T): { data: T; notice: string } {
  return { data, notice: DEMO_NOTICE };
}

function createdRecord() {
  return { id: "created-1", code: "CREATED-001", name: "新建记录", status: "active" };
}

function mockLaborData(projectId = "p1") {
  const personName = projectId === "p2" ? "李四" : "张三";
  const companyName = projectId === "p2" ? "海诚劳务" : "宏远劳务";

  const overview = {
    total_persons: 2,
    active_persons: 1,
    exited_persons: 1,
    pending_entry_persons: 0,
    team_count: 1,
    today_attendance: 1,
    absent_count: 0,
    late_count: 1,
    early_leave_count: 0,
    cert_expiring_count: 1,
    cert_expired_count: 0,
    training_pending_count: 1,
    wage_total_amount: "12000.00",
    wage_pending_count: 1,
    trade_distribution: [{ name: "木工", count: 1 }],
    team_distribution: [{ name: "木工班", count: 1 }],
    entry_exit_trend: [{ month: "2026-12", entries: 1, exits: 1 }],
  } as unknown as LaborOverview;

  const statistics = {
    month: "2026-12",
    attendance_total: 1,
    normal_count: 1,
    late_count: 0,
    early_leave_count: 0,
    absent_count: 0,
    leave_count: 0,
    overtime_count: 1,
    by_team: [{ name: "木工班", count: 1 }],
    by_trade: [{ name: "木工", count: 1 }],
  } as unknown as LaborStatistics;

  const warnings = [
    {
      type: "cert_expiring",
      target_id: "cert-1",
      target_name: "电工证",
      person_id: "person-1",
      person_name: personName,
      detail: "证书即将到期",
      due_date: "2026-12-31",
    },
  ] as unknown as LaborWarning[];

  const archives = [
    {
      kind: "entry",
      id: "archive-1",
      code: "LAB-A-001",
      title: "进场登记",
      status: "pending",
      person_id: "person-1",
      person_code: "LAB-P-001",
      team_id: "team-1",
      team_name: "木工班",
      occurred_on: "2026-12-01",
      detail: {},
    },
  ] as unknown as LaborArchive[];

  const companies = [
    {
      id: "company-1",
      project_id: projectId,
      code: "LCO-001",
      name: companyName,
      credit_code: "91310000MA1K123456",
      contact: "王经理",
      phone: RAW_PHONE,
      qualification_level: "二级",
      status: "active",
    },
  ] as unknown as LaborCompany[];

  const teams = [
    {
      id: "team-1",
      project_id: projectId,
      code: "LT-001",
      name: "木工班",
      company_id: "company-1",
      company_name: companyName,
      leader: "班组长",
      trade: "木工",
      work_area: "一标段",
      planned_count: 10,
      current_count: 1,
      status: "active",
    },
  ] as unknown as LaborTeam[];

  const persons = [
    {
      id: "person-1",
      project_id: projectId,
      code: "LAB-P-001",
      name: personName,
      gender: "other",
      phone: RAW_PHONE,
      id_number: RAW_ID,
      company_id: "company-1",
      company_name: companyName,
      team_id: "team-1",
      team_name: "木工班",
      trade: "木工",
      status: "active",
    },
  ] as unknown as LaborPerson[];

  const entries = [
    {
      id: "entry-1",
      project_id: projectId,
      code: "LAB-E-001",
      person_id: "person-1",
      person_code: "LAB-P-001",
      person_name: personName,
      company_id: "company-1",
      company_name: companyName,
      team_id: "team-1",
      team_name: "木工班",
      trade: "木工",
      position: "木工",
      entry_date: "2026-12-01",
      id_checked: true,
      materials: [],
      safety_education: "已完成",
      certificate_check: "已核验",
      result: "pending",
      acceptor: "",
      opinion: "",
      reason: "",
      accepted_at: null,
    },
  ] as unknown as LaborEntry[];

  const exits = [
    {
      id: "exit-1",
      project_id: projectId,
      code: "LAB-X-001",
      person_id: "person-1",
      person_code: "LAB-P-001",
      person_name: personName,
      exit_date: "2026-12-10",
      reason: "完工退场",
      team_handling: "已结清",
      materials: [],
      unpaid_wage_count: 0,
      pending_attendance_count: 0,
      result: "pending",
      acceptor: "",
      opinion: "",
      reason_rejected: "",
      accepted_at: null,
    },
  ] as unknown as LaborExit[];

  const certificates = [
    {
      id: "cert-1",
      project_id: projectId,
      code: "LAB-C-001",
      person_id: "person-1",
      person_code: "LAB-P-001",
      person_name: personName,
      name: "电工证",
      number: "TZ-1234567890123456",
      issuer: "应急管理局",
      type: "special_operation",
      level: "初级",
      issued_date: "2025-12-31",
      expiry_date: "2026-12-31",
      verify_status: "unverified",
      verifier: "",
    },
  ] as unknown as LaborCertificate[];

  const attendance = [
    {
      id: "att-1",
      project_id: projectId,
      code: "LAB-AT-001",
      person_id: "person-1",
      person_code: "LAB-P-001",
      person_name: personName,
      team_id: "team-1",
      team_name: "木工班",
      trade: "木工",
      attendance_date: "2026-12-01",
      status: "normal",
      check_in: "08:00",
      check_out: "17:00",
      late: false,
      early_leave: false,
      absent: false,
      overtime_hours: "1.00",
      source: "manual",
    },
  ] as unknown as LaborAttendance[];

  const leaves = [
    {
      id: "leave-1",
      project_id: projectId,
      code: "LAB-L-001",
      person_id: "person-1",
      person_code: "LAB-P-001",
      person_name: personName,
      leave_type: "personal",
      start_date: "2026-12-02",
      end_date: "2026-12-03",
      hours: "16",
      reason: "回家探亲",
      apply_date: "2026-12-01",
      status: "pending",
      approver: "",
      opinion: "",
      approved_at: null,
    },
  ] as unknown as LaborLeave[];

  const trainings = [
    {
      id: "training-1",
      project_id: projectId,
      code: "LAB-TR-001",
      name: "入场安全教育",
      type: "safety",
      content: "三级安全教育",
      location: "项目部会议室",
      training_date: "2026-12-01",
      lecturer: "安全员",
      duration_hours: "2",
      wbs_task_id: null,
      wbs_task_code: "",
      wbs_task_name: "",
      safety_training_id: null,
      safety_training_name: "",
      result: "pending",
      participants: [],
    },
    {
      id: "training-2",
      project_id: projectId,
      code: "LAB-TR-002",
      name: "模板交底",
      type: "disclosure",
      content: "模板安装交底",
      location: "施工现场",
      training_date: "2026-12-02",
      lecturer: "技术员",
      duration_hours: "1",
      wbs_task_id: null,
      wbs_task_code: "",
      wbs_task_name: "",
      safety_training_id: null,
      safety_training_name: "",
      result: "pending",
      participants: [],
    },
  ] as unknown as LaborTraining[];

  const wages = [
    {
      id: "wage-1",
      project_id: projectId,
      code: "LAB-W-001",
      person_id: "person-1",
      person_code: "LAB-P-001",
      person_name: personName,
      company_id: "company-1",
      company_name: companyName,
      team_id: "team-1",
      team_name: "木工班",
      month: "2026-12",
      method: "monthly",
      work_days: "22",
      hours: "176",
      quantity: "1",
      base_amount: "6000.00",
      overtime_amount: "0.00",
      bonus: "0.00",
      deduction: "0.00",
      gross_amount: "6000.00",
      net_amount: "6000.00",
      attendance_summary: {},
      status: "draft",
      paid_date: null,
    },
  ] as unknown as LaborWage[];

  return {
    overview,
    statistics,
    warnings,
    archives,
    companies,
    teams,
    persons,
    entries,
    exits,
    certificates,
    attendance,
    leaves,
    trainings,
    wages,
  };
}

function setProjectReadData(projectId: string) {
  const data = mockLaborData(projectId);

  apiMocks.getLaborOverview.mockResolvedValue(envelope(data.overview));
  apiMocks.getLaborStatistics.mockResolvedValue(envelope(data.statistics));
  apiMocks.listLaborWarnings.mockResolvedValue(envelope(data.warnings));
  apiMocks.listLaborArchive.mockResolvedValue(envelope(data.archives));
  apiMocks.listLaborCompanies.mockResolvedValue(envelope(data.companies));
  apiMocks.listLaborTeams.mockResolvedValue(envelope(data.teams));
  apiMocks.listLaborPersons.mockResolvedValue(envelope(data.persons));
  apiMocks.listLaborEntries.mockResolvedValue(envelope(data.entries));
  apiMocks.listLaborExits.mockResolvedValue(envelope(data.exits));
  apiMocks.listLaborCertificates.mockResolvedValue(envelope(data.certificates));
  apiMocks.listLaborAttendance.mockResolvedValue(envelope(data.attendance));
  apiMocks.listLaborLeaves.mockResolvedValue(envelope(data.leaves));
  apiMocks.listLaborTrainings.mockResolvedValue(envelope(data.trainings));
  apiMocks.listLaborWages.mockResolvedValue(envelope(data.wages));
  apiMocks.getLaborArchive.mockResolvedValue(envelope({} as unknown as LaborArchive));
  apiMocks.listTeamMembers.mockResolvedValue(envelope(data.persons));
  apiMocks.listTeamHistory.mockResolvedValue(envelope([]));
  apiMocks.getLaborTeam.mockResolvedValue(envelope({ site_log_usages: [] }));

  return data;
}

function setDefaults() {
  apiMocks.listProjects.mockResolvedValue(envelope([projectP1, projectP2]));
  setProjectReadData("p1");

  const writeMocks = [
    apiMocks.acceptLaborEntry,
    apiMocks.acceptLaborExit,
    apiMocks.advanceLaborWage,
    apiMocks.approveLaborLeave,
    apiMocks.assignTeamMember,
    apiMocks.changeTeamLeader,
    apiMocks.correctLaborAttendance,
    apiMocks.correctLaborWage,
    apiMocks.createLaborAttendance,
    apiMocks.createLaborCertificate,
    apiMocks.createLaborCompany,
    apiMocks.createLaborEntry,
    apiMocks.createLaborExit,
    apiMocks.createLaborLeave,
    apiMocks.createLaborPerson,
    apiMocks.createLaborTeam,
    apiMocks.createLaborTraining,
    apiMocks.createLaborWage,
    apiMocks.deleteLaborWage,
    apiMocks.disableLaborCompany,
    apiMocks.disableLaborPerson,
    apiMocks.disableLaborTeam,
    apiMocks.recordLaborTraining,
    apiMocks.transferOutTeamMember,
    apiMocks.updateLaborCertificate,
    apiMocks.updateLaborCompany,
    apiMocks.updateLaborPerson,
    apiMocks.updateLaborTeam,
    apiMocks.updateLaborWage,
    apiMocks.verifyLaborCertificate,
  ];
  for (const mock of writeMocks) {
    mock.mockResolvedValue(createdRecord());
  }
}

async function renderLoaded() {
  render(<LaborWorkspace />);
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
  fireEvent.change(within(root).getByRole("textbox", { name: label }), { target: { value } });
}

function changeSelect(root: HTMLElement, label: string, value: string) {
  fireEvent.change(within(root).getByRole("combobox", { name: label }), { target: { value } });
}

describe("LaborWorkspace", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    setDefaults();
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("按精确顺序渲染 14 个劳务管理分区标签", async () => {
    await renderLoaded();

    const tabs = within(screen.getByRole("tablist", { name: "劳务管理分区" }))
      .getAllByRole("tab")
      .map((tab) => tab.textContent?.trim() ?? "");

    expect(tabs).toEqual(TAB_NAMES);
  });

  it("切换到每个分区时显示对应的面板标题", async () => {
    await renderLoaded();

    for (const { name, panel } of TAB_PANELS) {
      const tab = screen.getByRole("tab", { name });
      fireEvent.click(tab);
      const activePanel = screen.getByRole("tabpanel");

      expect(tab.getAttribute("aria-selected")).toBe("true");
      expect(within(activePanel).getByRole("region", { name: panel })).toBeTruthy();
    }
  });

  it("人员档案按姓名、身份证号、手机号和工种创建人员", async () => {
    await renderLoaded();
    const panel = openTab("人员档案");

    changeField(panel, "姓名", "王五");
    changeField(panel, "身份证号", RAW_ID);
    changeField(panel, "手机号", RAW_PHONE);
    changeField(panel, "工种", "钢筋工");
    fireEvent.click(within(panel).getByRole("button", { name: "创建人员" }));

    await waitFor(() => {
      expect(apiMocks.createLaborPerson).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({
          name: "王五",
          id_number: RAW_ID,
          phone: RAW_PHONE,
          trade: "钢筋工",
        }),
      );
    });
    expect(await within(panel).findByText("人员档案已创建")).toBeTruthy();
  });

  it("人员档案表格显示脱敏值且不泄露原始身份证号和手机号", async () => {
    await renderLoaded();
    const panel = openTab("人员档案");

    expect(within(panel).getByText(MASKED_ID)).toBeTruthy();
    expect(within(panel).getByText(MASKED_PHONE)).toBeTruthy();
    expect(document.body.textContent).not.toContain(RAW_ID);
    expect(document.body.textContent).not.toContain(RAW_PHONE);
  });

  it("劳务公司可按表单内容创建公司", async () => {
    await renderLoaded();
    const panel = openTab("劳务公司");

    changeField(panel, "公司名称", "诚信劳务");
    changeField(panel, "统一社会信用代码", "91310000MA1K654321");
    fireEvent.click(within(panel).getByRole("button", { name: "创建公司" }));

    await waitFor(() => {
      expect(apiMocks.createLaborCompany).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({
          name: "诚信劳务",
          credit_code: "91310000MA1K654321",
        }),
      );
    });
    expect(await within(panel).findByText("劳务公司已创建")).toBeTruthy();
  });

  it("班组支持创建、分配人员、调出人员和更换班组长", async () => {
    await renderLoaded();
    const panel = openTab("班组管理");

    changeField(panel, "班组名称", "钢筋一班");
    fireEvent.click(within(panel).getByRole("button", { name: "创建班组" }));

    await waitFor(() => {
      expect(apiMocks.createLaborTeam).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({ name: "钢筋一班" }),
      );
    });

    fireEvent.click(within(panel).getByRole("button", { name: "分配人员" }));
    changeSelect(panel, "人员", "person-1");
    fireEvent.click(within(panel).getByRole("button", { name: "确认提交" }));
    await waitFor(() => {
      expect(apiMocks.assignTeamMember).toHaveBeenCalledWith(
        "p1",
        "team-1",
        expect.objectContaining({ person_id: "person-1" }),
      );
    });

    fireEvent.click(within(panel).getByRole("button", { name: "调出" }));
    changeSelect(panel, "人员", "person-1");
    fireEvent.click(within(panel).getByRole("button", { name: "确认提交" }));
    await waitFor(() => {
      expect(apiMocks.transferOutTeamMember).toHaveBeenCalledWith(
        "p1",
        "team-1",
        expect.objectContaining({ person_id: "person-1" }),
      );
    });

    fireEvent.click(within(panel).getByRole("button", { name: "更换班组长" }));
    changeField(panel, "新班组长", "赵六");
    fireEvent.click(within(panel).getByRole("button", { name: "确认提交" }));
    await waitFor(() => {
      expect(apiMocks.changeTeamLeader).toHaveBeenCalledWith(
        "p1",
        "team-1",
        expect.objectContaining({ leader: "赵六" }),
      );
    });
  });

  it("班组详情展示施工日志投入摘要与来源日志入口", async () => {
    apiMocks.getLaborTeam.mockResolvedValue(
      envelope({
        site_log_usages: [
          {
            log_id: "log-9",
            log_no: "SL-20260105-001",
            log_date: "2026-01-05",
            construction_location: "A区",
            team: "钢筋班",
            trade: "钢筋",
            attendance_count: 12,
            working_count: 10,
            absence_count: 2,
            work_content: "绑扎钢筋",
            remark: "现场快照",
          },
        ],
      }),
    );
    await renderLoaded();
    const panel = openTab("班组管理");
    fireEvent.click(within(panel).getByRole("button", { name: "分配人员" }));
    await waitFor(() => expect(apiMocks.getLaborTeam).toHaveBeenCalledWith("p1", "team-1"));
    expect(await within(panel).findByText("施工日志投入记录")).toBeTruthy();
    expect(within(panel).getByText("SL-20260105-001")).toBeTruthy();
    expect(within(panel).getByText("绑扎钢筋")).toBeTruthy();
    const sourceLink = within(panel).getByRole("link", { name: "查看来源日志" });
    expect(sourceLink.getAttribute("href")).toBe("/site-logs?logId=log-9");
  });

  it("班组详情无关联投入记录时展示空状态", async () => {
    apiMocks.getLaborTeam.mockResolvedValue(envelope({ site_log_usages: [] }));
    await renderLoaded();
    const panel = openTab("班组管理");
    fireEvent.click(within(panel).getByRole("button", { name: "分配人员" }));
    expect(await within(panel).findByText("暂无关联的施工日志投入记录。")).toBeTruthy();
  });

  it("人员进场和人员退场在确认后调用验收接口", async () => {
    const confirmSpy = vi.spyOn(window, "confirm").mockReturnValue(true);
    await renderLoaded();

    const entryPanel = openTab("人员进场");
    fireEvent.click(within(entryPanel).getByRole("button", { name: "验收" }));
    await waitFor(() => {
      expect(apiMocks.acceptLaborEntry).toHaveBeenCalledWith(
        "p1",
        "entry-1",
        expect.objectContaining({
          result: "passed",
          acceptor: "现场验收人",
          opinion: "验收通过",
        }),
      );
    });

    const exitPanel = openTab("人员退场");
    fireEvent.click(within(exitPanel).getByRole("button", { name: "验收" }));
    await waitFor(() => {
      expect(apiMocks.acceptLaborExit).toHaveBeenCalledWith(
        "p1",
        "exit-1",
        expect.objectContaining({
          result: "passed",
          acceptor: "项目管理员",
          opinion: "退场验收通过",
        }),
      );
    });

    confirmSpy.mockRestore();
  });

  it("验收取消时不会调用人员进场验收接口", async () => {
    const confirmSpy = vi.spyOn(window, "confirm").mockReturnValue(false);
    await renderLoaded();
    const panel = openTab("人员进场");

    fireEvent.click(within(panel).getByRole("button", { name: "验收" }));
    await waitFor(() => expect(confirmSpy).toHaveBeenCalled());
    expect(apiMocks.acceptLaborEntry).not.toHaveBeenCalled();

    confirmSpy.mockRestore();
  });

  it("证书核验调用 verifyLaborCertificate 并标记为已核验", async () => {
    await renderLoaded();
    const panel = openTab("工种与证书");

    fireEvent.click(within(panel).getByRole("button", { name: "核验" }));

    await waitFor(() => {
      expect(apiMocks.verifyLaborCertificate).toHaveBeenCalledWith(
        "p1",
        "cert-1",
        expect.objectContaining({
          status: "verified",
          verifier: "项目管理员",
          note: "内部核验登记",
        }),
      );
    });
  });

  it("考勤登记在提交中重复点击只调用一次接口", async () => {
    apiMocks.createLaborAttendance.mockImplementation(() => new Promise<never>(() => {}));
    await renderLoaded();
    const panel = openTab("考勤管理");

    changeSelect(panel, "考勤人员", "person-1");
    const submitButton = within(panel).getByRole("button", { name: "登记考勤" });
    fireEvent.click(submitButton);
    fireEvent.click(submitButton);

    expect(apiMocks.createLaborAttendance).toHaveBeenCalledTimes(1);
    expect(within(panel).getByRole("button", { name: "提交中…" })).toBeTruthy();
  });

  it("请假审批通过且月度考勤表支持演示导出", async () => {
    const confirmSpy = vi.spyOn(window, "confirm").mockReturnValue(true);
    await renderLoaded();

    const leavePanel = openTab("请假管理");
    fireEvent.click(within(leavePanel).getByRole("button", { name: "审批" }));
    await waitFor(() => {
      expect(apiMocks.approveLaborLeave).toHaveBeenCalledWith(
        "p1",
        "leave-1",
        expect.objectContaining({
          result: "approved",
          approver: "项目管理员",
          opinion: "同意",
        }),
      );
    });

    const monthPanel = openTab("月度考勤");
    expect(within(monthPanel).getByRole("table", { name: "月度考勤汇总" })).toBeTruthy();
    fireEvent.click(within(monthPanel).getByRole("button", { name: "导出月份" }));
    expect(await within(monthPanel).findByText("导出功能仅演示")).toBeTruthy();

    confirmSpy.mockRestore();
  });

  it("培训、安全交底和工资台账分别调用对应写入接口", async () => {
    await renderLoaded();

    const trainingPanel = openTab("教育培训");
    changeField(trainingPanel, "培训名称", "入场安全教育");
    fireEvent.click(within(trainingPanel).getByRole("button", { name: "创建培训" }));
    await waitFor(() => {
      expect(apiMocks.createLaborTraining).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({ name: "入场安全教育", type: "safety" }),
      );
    });

    fireEvent.click(within(trainingPanel).getByRole("button", { name: "登记参加结果" }));
    changeSelect(trainingPanel, "参训人员", "person-1");
    fireEvent.click(within(trainingPanel).getByRole("button", { name: "保存参加结果" }));
    await waitFor(() => {
      expect(apiMocks.recordLaborTraining).toHaveBeenCalledWith(
        "p1",
        "training-1",
        expect.objectContaining({
          participants: [
            expect.objectContaining({ person_id: "person-1", attended: true, passed: true }),
          ],
        }),
      );
    });

    const disclosurePanel = openTab("安全交底");
    changeField(disclosurePanel, "交底主题", "消防交底");
    fireEvent.click(within(disclosurePanel).getByRole("button", { name: "登记安全交底" }));
    await waitFor(() => {
      expect(apiMocks.createLaborTraining).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({ name: "消防交底", type: "disclosure" }),
      );
    });

    const wagePanel = openTab("工资台账");
    fireEvent.click(within(wagePanel).getByRole("button", { name: "提交确认" }));
    await waitFor(() => {
      expect(apiMocks.advanceLaborWage).toHaveBeenCalledWith(
        "p1",
        "wage-1",
        "submit",
        expect.objectContaining({ operator: "项目管理员" }),
      );
    });

    const confirmSpy = vi.spyOn(window, "confirm").mockReturnValue(true);
    fireEvent.click(within(wagePanel).getByRole("button", { name: "删除" }));
    await waitFor(() => {
      expect(apiMocks.deleteLaborWage).toHaveBeenCalledWith("p1", "wage-1");
    });
    confirmSpy.mockRestore();
  });

  it("切换项目时清空面板并按新项目重新加载全部劳务数据", async () => {
    await renderLoaded();
    const p1Panel = openTab("人员档案");
    expect(within(p1Panel).getByText("张三")).toBeTruthy();

    setProjectReadData("p2");
    fireEvent.change(screen.getByRole("combobox", { name: "选择项目" }), {
      target: { value: "p2" },
    });

    expect(screen.getByText("正在加载劳务数据…")).toBeTruthy();
    expect(screen.queryByRole("tabpanel")).toBeNull();
    expect(screen.getByRole("tab", { name: "劳务总览" }).getAttribute("aria-selected")).toBe("true");

    await waitFor(() => expect(apiMocks.getLaborOverview).toHaveBeenCalledWith("p2"));
    expect(apiMocks.getLaborStatistics).toHaveBeenCalledWith("p2");
    expect(apiMocks.listLaborWarnings).toHaveBeenCalledWith("p2");
    expect(apiMocks.listLaborArchive).toHaveBeenCalledWith("p2");
    expect(apiMocks.listLaborCompanies).toHaveBeenCalledWith("p2");
    expect(apiMocks.listLaborTeams).toHaveBeenCalledWith("p2");
    expect(apiMocks.listLaborPersons).toHaveBeenCalledWith("p2");
    expect(apiMocks.listLaborEntries).toHaveBeenCalledWith("p2");
    expect(apiMocks.listLaborExits).toHaveBeenCalledWith("p2");
    expect(apiMocks.listLaborCertificates).toHaveBeenCalledWith("p2");
    expect(apiMocks.listLaborAttendance).toHaveBeenCalledWith("p2");
    expect(apiMocks.listLaborLeaves).toHaveBeenCalledWith("p2");
    expect(apiMocks.listLaborTrainings).toHaveBeenCalledWith("p2");
    expect(apiMocks.listLaborWages).toHaveBeenCalledWith("p2");

    await screen.findByRole("tabpanel");
    expect(screen.queryByText("张三")).toBeNull();
    const p2Panel = openTab("人员档案");
    expect(within(p2Panel).getByText("李四")).toBeTruthy();
  });

  it("概览加载失败后可通过重试重新载入数据", async () => {
    const data = mockLaborData("p1");
    apiMocks.getLaborOverview.mockRejectedValueOnce(new Error("boom"));

    render(<LaborWorkspace />);
    expect(await screen.findByText(/劳务数据加载失败/)).toBeTruthy();
    const retryButton = screen.getByRole("button", { name: "重试" });

    apiMocks.getLaborOverview.mockResolvedValue(envelope(data.overview));
    fireEvent.click(retryButton);

    expect(await screen.findByRole("tabpanel")).toBeTruthy();
    expect(screen.getByText("人员总数")).toBeTruthy();
    expect(screen.queryByText(/劳务数据加载失败/)).toBeNull();
  });
});
