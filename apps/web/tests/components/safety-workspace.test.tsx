import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { SafetyWorkspace } from "@/app/(app)/safety/safety-workspace";
import * as api from "@/lib/api-client";
import { listSiteLogs } from "@/lib/site-log-api";

vi.mock("@/lib/site-log-api", () => ({
  listSiteLogs: vi.fn(),
}));

vi.mock("@/lib/api-client", async (importOriginal) => {
  const original = await importOriginal<typeof import("@/lib/api-client")>();
  return {
    ...original,
    listProjects: vi.fn(),
    getSafetyOverview: vi.fn(),
    getSafetyStatistics: vi.fn(),
    listSafetyRisks: vi.fn(),
    listSafetyHazards: vi.fn(),
    listSafetyInspections: vi.fn(),
    listSafetyInspectionPlans: vi.fn(),
    listSafetyIssues: vi.fn(),
    listSafetyRectifications: vi.fn(),
    listSafetyReviews: vi.fn(),
    listSafetySchemes: vi.fn(),
    listSafetyMonitorings: vi.fn(),
    listSafetyTrainings: vi.fn(),
    listSafetyDrills: vi.fn(),
    listSafetyEvents: vi.fn(),
    listWbsTasks: vi.fn(),
    createSafetyRisk: vi.fn(),
    updateSafetyRisk: vi.fn(),
    createSafetyInspection: vi.fn(),
    getSafetyInspection: vi.fn(),
    updateSafetyInspection: vi.fn(),
    createSafetyIssue: vi.fn(),
    getSafetyIssue: vi.fn(),
    getSafetyIssueTimeline: vi.fn(),
    createSafetyReview: vi.fn(),
    getSafetyRisk: vi.fn(),
    getSafetyRiskHistory: vi.fn(),
    assessSafetyRisk: vi.fn(),
    markSafetyRectificationsOverdue: vi.fn(),
    getSafetyScheme: vi.fn(),
    getSafetyMonitoring: vi.fn(),
    createSafetyScheme: vi.fn(),
    addSafetySchemeVersion: vi.fn(),
    addSafetyMonitoringReading: vi.fn(),
    createSafetyTraining: vi.fn(),
    createSafetyDrill: vi.fn(),
    createSafetyEvent: vi.fn(),
  };
});

const timestamp = "2026-12-01T08:00:00Z";

const project: api.Project = {
  id: "p1",
  code: "PRJ-01",
  name: "示例项目",
  status: "active",
  start_date: null,
  end_date: null,
  description: null,
};

const secondProject: api.Project = { ...project, id: "p2", code: "PRJ-02", name: "第二个项目" };

const siteLog = {
  id: "log-1",
  project_id: "p1",
  log_no: "SL-20261220-001",
  log_date: "2026-12-20",
  title: "混凝土浇筑日志",
  construction_location: "A区",
  weather: "晴",
  status: "submitted",
  testing_samples: [],
} as never;

const wbsTask: api.WbsTask = {
  id: "t1",
  project_id: "p1",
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
  created_at: timestamp,
  updated_at: timestamp,
};

const overview: api.SafetyOverview = {
  risk_total: 3,
  risk_by_level: { low: 1, medium: 1, high: 0, critical: 1 },
  risk_controlled: 1,
  risk_pending_assessment: 1,
  hazard_total: 2,
  hazard_active: 2,
  hazard_disabled: 0,
  inspection_total: 4,
  inspection_qualified: 3,
  inspection_unqualified: 1,
  inspection_rate: 75,
  issue_total: 5,
  pending_rectification: 1,
  rectifying: 1,
  pending_review: 1,
  closed_issues: 1,
  escalated_issues: 1,
  overdue_rectifications: 0,
  rectification_total: 4,
  rectification_passed: 3,
  rectification_rate: 75,
  review_total: 3,
  review_passed: 2,
  review_pass_rate: 66.67,
  scheme_total: 2,
  scheme_review_pending: 1,
  monitoring_total: 1,
  monitoring_warning: 1,
  monitoring_alarm: 0,
  monitoring_anomalies: 1,
  training_total: 2,
  training_participants: 30,
  drill_total: 1,
  drill_completed: 1,
  event_total: 1,
  event_open: 0,
  as_of: "2026-12-01",
};

const statistics: api.SafetyStatistics = {
  overview,
  by_risk_level: [{ key: "critical", label: "重大", risks: 1, hazards: 0, issues: 1 }],
  by_area: [{ key: "主体结构", inspections: 4, issues: 5, open_issues: 4 }],
  by_responsible_unit: [
    { key: "一号施工队", issues: 3, closed_issues: 1, rectifications: 2, overdue: 0 },
  ],
  by_hazard: [],
  monthly_trend: [
    { month: "2026-12", risks: 3, issues: 5, closed_issues: 1, inspections: 4 },
  ],
  by_training_type: [{ key: "induction", label: "入场教育", sessions: 2, participants: 30 }],
  risk_trend: [],
  inspection_by_type: { daily: 4 },
  issue_by_severity: { minor: 2, major: 2, critical: 1 },
  event_by_type: { injury: 1 },
  monitoring_warnings: [
    {
      monitoring_id: "m1",
      monitoring_code: "SMN-20261201-0001",
      name: "基坑沉降监测",
      status: "warning",
      warnings: 1,
      alarms: 0,
    },
  ],
};

const risk: api.SafetyRisk = {
  id: "r1",
  project_id: "p1",
  code: "SRK-20261201-0001",
  name: "深基坑坍塌",
  category: "collapse",
  description: "",
  area: "基坑区",
  location: "北侧",
  consequence: "",
  responsible_unit: "一号施工队",
  responsible_person: "李工",
  measures: "",
  wbs_task_id: null,
  status: "assessed",
  likelihood: 5,
  impact: 5,
  score: 25,
  level: "critical",
  assessments: [
    {
      likelihood: 5,
      impact: 5,
      score: 25,
      level: "critical",
      consequence: "人员伤亡",
      measures: "支护加固",
      assessor: "安全员",
      assessed_at: timestamp,
      note: "",
    },
  ],
  level_history: [],
  status_events: [],
  note: "",
  idempotency_key: null,
  created_at: timestamp,
  updated_at: timestamp,
};

const hazard: api.SafetyHazard = {
  id: "h1",
  project_id: "p1",
  code: "SHZ-20261201-0001",
  name: "塔吊回转半径",
  category: "lifting",
  level: "high",
  area: "塔吊区",
  location: "东侧",
  control_unit: "机械班",
  control_person: "王工",
  measures: "限位装置",
  patrol_frequency: "daily",
  risk_id: "r1",
  wbs_task_id: null,
  status: "active",
  control_records: [],
  status_events: [],
  note: "",
  idempotency_key: null,
  created_at: timestamp,
  updated_at: timestamp,
};

const inspection: api.SafetyInspection = {
  id: "in1",
  project_id: "p1",
  code: "SIN-20261201-0001",
  title: "日常巡检",
  type: "daily",
  area: "基坑区",
  location: "北侧",
  inspector: "安全员",
  inspected_at: timestamp,
  items: [{ id: "ii1", name: "临边防护", result: "qualified", standard: "符合" }],
  description: "",
  attachments: [],
  issue_count: 0,
  result: "qualified",
  hazard_id: null,
  wbs_task_id: null,
  site_log_id: null,
  note: "",
  idempotency_key: null,
  created_at: timestamp,
};

const issue: api.SafetyIssue = {
  id: "i1",
  project_id: "p1",
  code: "SIS-20261201-0001",
  title: "临边防护缺失",
  type: "protection",
  severity: "major",
  location: "二层东侧",
  description: "防护栏缺失",
  responsible_unit: "一号施工队",
  responsible_person: "李工",
  rectification_deadline: "2026-12-05",
  discovered_at: timestamp,
  hazard_id: "h1",
  inspection_id: "in1",
  wbs_task_id: null,
  status: "pending_review",
  escalated: false,
  escalate_reason: "",
  status_events: [],
  attachments: [],
  active_rectification_id: "rc1",
  closed_at: null,
  note: "",
  idempotency_key: null,
  created_at: timestamp,
  updated_at: timestamp,
};

const rectification: api.SafetyRectification = {
  id: "rc1",
  project_id: "p1",
  code: "SRC-20261201-0001",
  issue_id: "i1",
  issue_code: "SIS-20261201-0001",
  responsible_unit: "一号施工队",
  responsible_person: "李工",
  deadline: "2026-12-05",
  requirement: "补齐防护",
  measures: "",
  status: "submitted",
  completed_at: timestamp,
  completion_description: "已补齐",
  completion_result: "符合",
  returned_count: 0,
  return_reason: "",
  attachments: [],
  events: [],
  note: "",
  idempotency_key: null,
  created_at: timestamp,
  updated_at: timestamp,
};

const scheme: api.SafetyScheme = {
  id: "sc1",
  project_id: "p1",
  code: "SSP-20261201-0001",
  name: "深基坑专项施工方案",
  type: "deep_foundation_pit",
  area: "基坑区",
  preparing_unit: "技术部",
  preparer: "赵工",
  version: "V1",
  prepared_date: "2026-12-01",
  planned_start: null,
  attachments: [],
  status: "draft",
  status_events: [],
  reviews: [],
  versions: [
    {
      version: "V1",
      change_reason: "初版",
      prepared_date: "2026-12-01",
      attachments: [],
      note: "",
      created_at: timestamp,
    },
  ],
  note: "",
  idempotency_key: null,
  created_at: timestamp,
  updated_at: timestamp,
};

const monitoring: api.SafetyMonitoring = {
  id: "m1",
  project_id: "p1",
  code: "SMN-20261201-0001",
  name: "基坑沉降监测",
  category: "settlement",
  engineering_type: "深基坑",
  area: "基坑区",
  hazard_id: null,
  item: "沉降量",
  frequency: "daily",
  unit: "mm",
  responsible_unit: "监测单位",
  responsible_person: "监测员",
  warning_threshold: 20,
  alarm_threshold: 30,
  status: "warning",
  readings: [
    {
      id: "rd1",
      value: 25,
      measured_at: timestamp,
      operator: "监测员",
      status: "warning",
      note: "",
      created_at: timestamp,
    },
  ],
  disposals: [],
  anomaly_count: 1,
  note: "",
  idempotency_key: null,
  created_at: timestamp,
  updated_at: timestamp,
};

const training: api.SafetyTraining = {
  id: "tr1",
  project_id: "p1",
  code: "STR-20261201-0001",
  topic: "入场安全教育",
  type: "induction",
  trained_at: "2026-12-01",
  location: "会议室",
  lecturer: "安全员",
  organizer: "安全部",
  content: "",
  attendees: [{ id: "at1", name: "张三", result: "passed", score: null, note: "" }],
  attendee_count: 1,
  passed_count: 1,
  failed_count: 0,
  absent_count: 0,
  attachments: [],
  note: "",
  idempotency_key: null,
  created_at: timestamp,
};

const drill: api.SafetyDrill = {
  id: "dr1",
  project_id: "p1",
  code: "SDR-20261201-0001",
  name: "消防应急演练",
  type: "fire",
  planned_at: "2026-12-10",
  location: "施工现场",
  units: [],
  participants: [],
  plan: "",
  status: "planned",
  processes: [],
  status_events: [],
  note: "",
  idempotency_key: null,
  created_at: timestamp,
  updated_at: timestamp,
};

const event: api.SafetyEvent = {
  id: "ev1",
  project_id: "p1",
  code: "SEV-20261201-0001",
  title: "高处坠落未遂",
  type: "near_miss",
  occurred_at: timestamp,
  location: "三层外架",
  description: "工人踩空",
  units: [],
  hazard_id: null,
  wbs_task_id: null,
  status: "reported",
  records: [],
  status_events: [],
  attachments: [],
  note: "",
  idempotency_key: null,
  created_at: timestamp,
  updated_at: timestamp,
};

function envelope<T>(data: T): { data: T } {
  return { data };
}

function list<T>(data: T[]) {
  return { data, page: { page: 1, limit: 100, total: data.length, total_pages: 1 } };
}

function setupApi() {
  vi.mocked(api.listProjects).mockResolvedValue(list([project, secondProject]));
  vi.mocked(api.getSafetyOverview).mockResolvedValue(envelope(overview));
  vi.mocked(api.getSafetyStatistics).mockResolvedValue(envelope(statistics));
  vi.mocked(api.listSafetyRisks).mockResolvedValue(envelope([risk]));
  vi.mocked(api.listSafetyHazards).mockResolvedValue(envelope([hazard]));
  vi.mocked(api.listSafetyInspections).mockResolvedValue(envelope([inspection]));
  vi.mocked(api.listSafetyInspectionPlans).mockResolvedValue(envelope([]));
  vi.mocked(api.listSafetyIssues).mockResolvedValue(envelope([issue]));
  vi.mocked(api.listSafetyRectifications).mockResolvedValue(envelope([rectification]));
  vi.mocked(api.listSafetyReviews).mockResolvedValue(envelope([]));
  vi.mocked(api.listSafetySchemes).mockResolvedValue(envelope([scheme]));
  vi.mocked(api.listSafetyMonitorings).mockResolvedValue(envelope([monitoring]));
  vi.mocked(api.listSafetyTrainings).mockResolvedValue(envelope([training]));
  vi.mocked(api.listSafetyDrills).mockResolvedValue(envelope([drill]));
  vi.mocked(api.listSafetyEvents).mockResolvedValue(envelope([event]));
  vi.mocked(api.listWbsTasks).mockResolvedValue(list([wbsTask]));
  vi.mocked(listSiteLogs).mockResolvedValue({ data: { items: [siteLog] } } as never);
}

function tab(name: string) {
  return screen.getByRole("tab", { name });
}

describe("SafetyWorkspace", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    window.history.pushState({}, "", "/");
    setupApi();
  });

  it("加载项目并默认展示后端计算的安全总览", async () => {
    render(<SafetyWorkspace />);
    expect(await screen.findByRole("option", { name: /示例项目/ })).toBeTruthy();
    expect(await screen.findByText("安全风险总数")).toBeTruthy();
    expect(screen.getByText("重大风险")).toBeTruthy();
    expect(screen.getByText("复查通过率")).toBeTruthy();
    expect(api.getSafetyOverview).toHaveBeenCalledWith("p1");
  });

  it("项目切换后清空并重新加载，回到安全总览分区", async () => {
    render(<SafetyWorkspace />);
    await screen.findByText("安全风险总数");
    fireEvent.click(tab("安全风险辨识"));
    expect(await screen.findByText("深基坑坍塌")).toBeTruthy();

    fireEvent.change(screen.getByLabelText("选择项目"), { target: { value: "p2" } });
    await waitFor(() => expect(api.getSafetyOverview).toHaveBeenCalledWith("p2"));
    expect(tab("安全总览").getAttribute("aria-selected")).toBe("true");
    expect(screen.queryByText("深基坑坍塌")).toBeNull();
  });

  it("登记安全风险并调用后端接口", async () => {
    vi.mocked(api.createSafetyRisk).mockResolvedValue(risk);
    render(<SafetyWorkspace />);
    await screen.findByText("安全风险总数");
    fireEvent.click(tab("安全风险辨识"));
    await screen.findByText("深基坑坍塌");

    fireEvent.change(screen.getByLabelText("风险名称"), { target: { value: "触电风险" } });
    fireEvent.change(screen.getByLabelText("风险区域"), { target: { value: "配电区" } });
    fireEvent.change(screen.getByLabelText("风险责任单位"), { target: { value: "电气班" } });
    fireEvent.change(screen.getByLabelText("可能后果"), { target: { value: "人员触电" } });
    const riskForm = screen.getByRole("button", { name: "登记风险" }).closest("div")!;
    fireEvent.change(within(riskForm).getByLabelText("评估人"), { target: { value: "安全员" } });
    fireEvent.click(screen.getByRole("button", { name: "登记风险" }));

    await waitFor(() =>
      expect(api.createSafetyRisk).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({ name: "触电风险", category: "fall" }),
      ),
    );
  });

  it("在风险详情中复评，提交可能性与影响", async () => {
    vi.mocked(api.getSafetyRisk).mockResolvedValue(envelope(risk));
    vi.mocked(api.getSafetyRiskHistory).mockResolvedValue(envelope([]));
    vi.mocked(api.assessSafetyRisk).mockResolvedValue(risk);
    render(<SafetyWorkspace />);
    await screen.findByText("安全风险总数");
    fireEvent.click(tab("安全风险辨识"));
    await screen.findByText("深基坑坍塌");

    fireEvent.change(screen.getByLabelText("复评风险"), { target: { value: "r1" } });
    fireEvent.change(screen.getByLabelText("复评后果"), { target: { value: "人员受伤" } });
    fireEvent.change(screen.getByLabelText("复评评估人"), { target: { value: "安全员" } });
    fireEvent.click(screen.getByRole("button", { name: "提交复评" }));

    await waitFor(() =>
      expect(api.assessSafetyRisk).toHaveBeenCalledWith(
        "p1",
        "r1",
        expect.objectContaining({ consequence: "人员受伤", assessor: "安全员" }),
      ),
    );
  });

  it("危险源台账按关键字筛选", async () => {
    render(<SafetyWorkspace />);
    await screen.findByText("安全风险总数");
    fireEvent.click(tab("危险源台账"));
    await screen.findByText("塔吊回转半径");

    fireEvent.change(screen.getByLabelText("危险源关键字"), { target: { value: "不存在的关键字" } });
    expect(screen.queryByText("塔吊回转半径")).toBeNull();

    fireEvent.change(screen.getByLabelText("危险源关键字"), { target: { value: "塔吊" } });
    expect(screen.getByText("塔吊回转半径")).toBeTruthy();
  });

  it("录入安全检查项并提交检查记录", async () => {
    vi.mocked(api.createSafetyInspection).mockResolvedValue(inspection);
    render(<SafetyWorkspace />);
    await screen.findByText("安全风险总数");
    fireEvent.click(tab("安全检查"));
    await screen.findByLabelText("检查主题");

    fireEvent.change(screen.getByLabelText("检查主题"), { target: { value: "节前安全检查" } });
    const createForm = screen.getByRole("button", { name: "添加检查项" }).closest("div")!.parentElement!;
    fireEvent.change(within(createForm).getByLabelText("检查人"), { target: { value: "安全员" } });
    fireEvent.click(screen.getByRole("button", { name: "添加检查项" }));
    const itemInputs = screen.getAllByLabelText(/检查项 \d+$/);
    fireEvent.change(itemInputs[0], { target: { value: "临时用电" } });
    fireEvent.click(screen.getByRole("button", { name: /提交检查/ }));

    await waitFor(() =>
      expect(api.createSafetyInspection).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({ title: "节前安全检查", inspector: "安全员" }),
      ),
    );
  });

  it("登记安全隐患并查看完整时间线", async () => {
    vi.mocked(api.createSafetyIssue).mockResolvedValue(issue);
    vi.mocked(api.getSafetyIssue).mockResolvedValue(envelope(issue));
    vi.mocked(api.getSafetyIssueTimeline).mockResolvedValue(envelope([]));
    render(<SafetyWorkspace />);
    await screen.findByText("安全风险总数");
    fireEvent.click(tab("安全隐患"));
    await screen.findByLabelText("安全隐患标题");

    fireEvent.change(screen.getByLabelText("安全隐患标题"), { target: { value: "洞口未封闭" } });
    fireEvent.change(screen.getByLabelText("安全隐患部位"), { target: { value: "四层" } });
    fireEvent.change(screen.getByLabelText("安全隐患责任单位"), { target: { value: "一号施工队" } });
    fireEvent.change(screen.getByLabelText("安全隐患责任人"), { target: { value: "李工" } });
    fireEvent.click(screen.getByRole("button", { name: "登记隐患" }));

    await waitFor(() =>
      expect(api.createSafetyIssue).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({ title: "洞口未封闭", location: "四层" }),
      ),
    );

    fireEvent.click(within(screen.getByRole("table", { name: "安全隐患列表" })).getByRole("button", { name: "详情" }));
    await waitFor(() => expect(api.getSafetyIssue).toHaveBeenCalledWith("p1", "i1"));
    expect(await screen.findByText("完整时间线（追加式历史）")).toBeTruthy();
  });

  it("整改通知为活动任务存在的隐患生成通知", async () => {
    render(<SafetyWorkspace />);
    await screen.findByText("安全风险总数");
    fireEvent.click(tab("整改通知"));
    await screen.findByText(/同一隐患存在活动整改任务时/);
    expect(screen.getByLabelText("整改隐患")).toBeTruthy();
  });

  it("整改处理中标记逾期整改", async () => {
    vi.mocked(api.markSafetyRectificationsOverdue).mockResolvedValue([]);
    render(<SafetyWorkspace />);
    await screen.findByText("安全风险总数");
    fireEvent.click(tab("整改处理"));
    await screen.findByRole("button", { name: "标记逾期整改" });
    fireEvent.click(screen.getByRole("button", { name: "标记逾期整改" }));
    await waitFor(() => expect(api.markSafetyRectificationsOverdue).toHaveBeenCalledWith("p1"));
  });

  it("复查通过时调用 createSafetyReview，结果为 passed", async () => {
    vi.mocked(api.createSafetyReview).mockResolvedValue({
      id: "rv1",
      project_id: "p1",
      code: "SRV-20261201-0001",
      issue_id: "i1",
      issue_code: "SIS-20261201-0001",
      rectification_id: "rc1",
      reviewer: "安全员",
      reviewed_at: "2026-12-06",
      result: "passed",
      opinion: "符合要求",
      attachments: [],
      created_at: timestamp,
    });
    render(<SafetyWorkspace />);
    await screen.findByText("安全风险总数");
    fireEvent.click(tab("复查验收"));
    await screen.findByLabelText("待复查隐患");

    fireEvent.change(screen.getByLabelText("待复查隐患"), { target: { value: "i1" } });
    fireEvent.change(screen.getByLabelText("复查人"), { target: { value: "安全员" } });
    fireEvent.change(screen.getByLabelText("复查结论"), { target: { value: "passed" } });
    fireEvent.change(screen.getByLabelText("复查意见"), { target: { value: "符合要求" } });
    fireEvent.click(screen.getByRole("button", { name: "提交复查" }));

    await waitFor(() =>
      expect(api.createSafetyReview).toHaveBeenCalledWith(
        "p1",
        "i1",
        expect.objectContaining({ result: "passed", opinion: "符合要求" }),
      ),
    );
  });

  it("复查不通过时结果为 failed", async () => {
    vi.mocked(api.createSafetyReview).mockResolvedValue({
      id: "rv2",
      project_id: "p1",
      code: "SRV-20261201-0002",
      issue_id: "i1",
      issue_code: "SIS-20261201-0001",
      rectification_id: "rc1",
      reviewer: "安全员",
      reviewed_at: "2026-12-06",
      result: "failed",
      opinion: "防护仍不达标",
      attachments: [],
      created_at: timestamp,
    });
    render(<SafetyWorkspace />);
    await screen.findByText("安全风险总数");
    fireEvent.click(tab("复查验收"));
    await screen.findByLabelText("待复查隐患");

    fireEvent.change(screen.getByLabelText("待复查隐患"), { target: { value: "i1" } });
    fireEvent.change(screen.getByLabelText("复查人"), { target: { value: "安全员" } });
    fireEvent.change(screen.getByLabelText("复查结论"), { target: { value: "failed" } });
    fireEvent.change(screen.getByLabelText("复查意见"), { target: { value: "防护仍不达标" } });
    fireEvent.click(screen.getByRole("button", { name: "提交复查" }));

    await waitFor(() =>
      expect(api.createSafetyReview).toHaveBeenCalledWith(
        "p1",
        "i1",
        expect.objectContaining({ result: "failed" }),
      ),
    );
  });

  it("专项施工方案追加新版本", async () => {
    vi.mocked(api.getSafetyScheme).mockResolvedValue(envelope(scheme));
    vi.mocked(api.addSafetySchemeVersion).mockResolvedValue(scheme);
    render(<SafetyWorkspace />);
    await screen.findByText("安全风险总数");
    fireEvent.click(tab("专项施工方案"));
    await screen.findByText("深基坑专项施工方案");

    fireEvent.click(screen.getByRole("button", { name: "详情" }));
    await screen.findByLabelText("新版本号");
    fireEvent.change(screen.getByLabelText("新版本号"), { target: { value: "V2" } });
    fireEvent.change(screen.getByLabelText("变更原因"), { target: { value: "支护变更" } });
    fireEvent.click(screen.getByRole("button", { name: "追加版本" }));

    await waitFor(() =>
      expect(api.addSafetySchemeVersion).toHaveBeenCalledWith(
        "p1",
        "sc1",
        expect.objectContaining({ version: "V2", change_reason: "支护变更" }),
      ),
    );
  });

  it("危大工程监测展示预警并录入读数", async () => {
    vi.mocked(api.getSafetyMonitoring).mockResolvedValue(envelope(monitoring));
    vi.mocked(api.addSafetyMonitoringReading).mockResolvedValue(monitoring);
    render(<SafetyWorkspace />);
    await screen.findByText("安全风险总数");
    fireEvent.click(tab("危大工程监测"));
    await screen.findByText("基坑沉降监测");
    expect(screen.getAllByText("预警").length).toBeGreaterThan(0);

    fireEvent.click(screen.getByRole("button", { name: "详情" }));
    await screen.findByLabelText("监测值");
    fireEvent.change(screen.getByLabelText("监测值"), { target: { value: "35" } });
    fireEvent.change(screen.getByLabelText("监测记录人"), { target: { value: "监测员" } });
    fireEvent.click(screen.getByRole("button", { name: "记录监测读数" }));

    await waitFor(() =>
      expect(api.addSafetyMonitoringReading).toHaveBeenCalledWith(
        "p1",
        "m1",
        expect.objectContaining({ value: 35, operator: "监测员" }),
      ),
    );
  });

  it("提交安全教育培训记录", async () => {
    vi.mocked(api.createSafetyTraining).mockResolvedValue(training);
    render(<SafetyWorkspace />);
    await screen.findByText("安全风险总数");
    fireEvent.click(tab("安全教育培训"));
    await screen.findByLabelText("培训主题");

    fireEvent.change(screen.getByLabelText("培训主题"), { target: { value: "特种作业培训" } });
    fireEvent.change(screen.getByLabelText("培训类型"), { target: { value: "special" } });
    fireEvent.change(screen.getByLabelText("主讲人"), { target: { value: "安全员" } });
    fireEvent.change(screen.getByLabelText("参训人员 1"), { target: { value: "李四" } });
    fireEvent.click(screen.getByRole("button", { name: "提交培训记录" }));

    await waitFor(() =>
      expect(api.createSafetyTraining).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({ topic: "特种作业培训", type: "special" }),
      ),
    );
  });

  it("登记应急演练", async () => {
    vi.mocked(api.createSafetyDrill).mockResolvedValue(drill);
    render(<SafetyWorkspace />);
    await screen.findByText("安全风险总数");
    fireEvent.click(tab("应急演练"));
    await screen.findByLabelText("演练名称");

    fireEvent.change(screen.getByLabelText("演练名称"), { target: { value: "防汛演练" } });
    fireEvent.change(screen.getByLabelText("演练类型"), { target: { value: "flood" } });
    fireEvent.change(screen.getByLabelText("演练计划时间"), { target: { value: "2026-12-20T09:00" } });
    fireEvent.click(screen.getByRole("button", { name: "登记演练" }));

    await waitFor(() =>
      expect(api.createSafetyDrill).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({ name: "防汛演练", type: "flood" }),
      ),
    );
  });

  it("登记安全事件", async () => {
    vi.mocked(api.createSafetyEvent).mockResolvedValue(event);
    render(<SafetyWorkspace />);
    await screen.findByText("安全风险总数");
    fireEvent.click(tab("安全事件"));
    await screen.findByLabelText("事件标题");

    fireEvent.change(screen.getByLabelText("事件标题"), { target: { value: "小型火情" } });
    fireEvent.change(screen.getByLabelText("事件类型"), { target: { value: "fire" } });
    fireEvent.change(screen.getByLabelText("事件地点"), { target: { value: "材料堆场" } });
    fireEvent.change(screen.getByLabelText("事件经过"), { target: { value: "电焊火花引燃" } });
    fireEvent.click(screen.getByRole("button", { name: "登记事件" }));

    await waitFor(() =>
      expect(api.createSafetyEvent).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({ title: "小型火情", type: "fire", location: "材料堆场" }),
      ),
    );
  });

  it("数据加载失败时展示错误并允许重试", async () => {
    vi.mocked(api.getSafetyOverview).mockRejectedValueOnce(
      new api.ApiClientError(500, "INTERNAL_ERROR", "服务异常"),
    );
    render(<SafetyWorkspace />);
    expect(await screen.findByText(/安全数据加载失败/)).toBeTruthy();

    vi.mocked(api.getSafetyOverview).mockResolvedValue(envelope(overview));
    fireEvent.click(screen.getAllByRole("button", { name: "重试" })[0]);
    expect(await screen.findByText("安全风险总数")).toBeTruthy();
  });

  it("写操作在途时阻止重复提交", async () => {
    let resolve!: (value: api.SafetyRisk) => void;
    vi.mocked(api.createSafetyRisk).mockImplementation(
      () =>
        new Promise<api.SafetyRisk>((done) => {
          resolve = done;
        }),
    );
    render(<SafetyWorkspace />);
    await screen.findByText("安全风险总数");
    fireEvent.click(tab("安全风险辨识"));
    await screen.findByLabelText("风险名称");

    fireEvent.change(screen.getByLabelText("风险名称"), { target: { value: "高处作业" } });
    fireEvent.change(screen.getByLabelText("可能后果"), { target: { value: "坠落" } });
    const riskForm = screen.getByRole("button", { name: "登记风险" }).closest("div")!;
    fireEvent.change(within(riskForm).getByLabelText("评估人"), { target: { value: "安全员" } });
    const button = screen.getByRole("button", { name: "登记风险" });
    fireEvent.click(button);
    fireEvent.click(button);

    expect(api.createSafetyRisk).toHaveBeenCalledTimes(1);
    resolve(risk);
    await waitFor(() => expect(screen.getByText("安全风险已登记")).toBeTruthy());
  });

  it("创建安全检查时可以选择施工日志并回传显式关联", async () => {
    vi.mocked(api.createSafetyInspection).mockResolvedValue(inspection);
    render(<SafetyWorkspace />);
    await screen.findByText("安全风险总数");
    fireEvent.click(tab("安全检查"));
    await screen.findByLabelText("关联施工日志（检查）");

    fireEvent.change(screen.getByLabelText("检查主题"), { target: { value: "关联日志检查" } });
    const createForm = screen.getByRole("button", { name: "添加检查项" }).closest("div")!.parentElement!;
    fireEvent.change(within(createForm).getByLabelText("检查人"), { target: { value: "安全员" } });
    fireEvent.change(within(createForm).getByLabelText("检查项 1"), { target: { value: "临边防护" } });
    fireEvent.change(within(createForm).getByLabelText("关联施工日志（检查）"), { target: { value: "log-1" } });
    fireEvent.click(screen.getByRole("button", { name: "提交检查记录" }));

    await waitFor(() =>
      expect(api.createSafetyInspection).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({ site_log_id: "log-1" }),
      ),
    );
  });

  it("安全检查详情展示来源日志，并可修改或解除施工日志关联", async () => {
    const linked = { ...inspection, site_log_id: "log-1" };
    vi.mocked(api.getSafetyInspection).mockResolvedValue(envelope(linked));
    vi.mocked(api.updateSafetyInspection).mockResolvedValue(linked);
    render(<SafetyWorkspace />);
    await screen.findByText("安全风险总数");
    fireEvent.click(tab("安全检查"));
    await screen.findByRole("button", { name: "详情" });
    fireEvent.click(screen.getByRole("button", { name: "详情" }));

    expect(await screen.findByText("SL-20261220-001｜2026-12-20｜混凝土浇筑日志")).toBeTruthy();
    const link = screen.getByRole("link", { name: "查看施工日志详情" });
    expect(link.getAttribute("href")).toBe("/site-logs?projectId=p1&logId=log-1");

    const select = await screen.findByLabelText("编辑关联施工日志");
    expect((select as HTMLSelectElement).value).toBe("log-1");
    fireEvent.change(select, { target: { value: "" } });
    fireEvent.click(screen.getByRole("button", { name: "保存关联" }));

    await waitFor(() =>
      expect(api.updateSafetyInspection).toHaveBeenCalledWith(
        "p1",
        "in1",
        expect.objectContaining({ site_log_id: null }),
      ),
    );
  });

  it("施工日志关联失败时展示真实错误信息", async () => {
    vi.mocked(api.getSafetyInspection).mockResolvedValue(envelope({ ...inspection, site_log_id: "log-1" }));
    vi.mocked(api.updateSafetyInspection).mockRejectedValue(
      new Error("施工日志校验不可用，无法关联施工日志"),
    );
    render(<SafetyWorkspace />);
    await screen.findByText("安全风险总数");
    fireEvent.click(tab("安全检查"));
    fireEvent.click(await screen.findByRole("button", { name: "详情" }));
    const select = await screen.findByLabelText("编辑关联施工日志");
    fireEvent.change(select, { target: { value: "" } });
    fireEvent.click(screen.getByRole("button", { name: "保存关联" }));

    expect(
      await screen.findByText(/操作失败：施工日志校验不可用，无法关联施工日志/),
    ).toBeTruthy();
  });

  it("通过 inspectionId 深链直接定位安全检查详情", async () => {
    window.history.pushState({}, "", "/safety?inspectionId=in1");
    vi.mocked(api.getSafetyInspection).mockResolvedValue(
      envelope({ ...inspection, site_log_id: "log-1" }),
    );
    render(<SafetyWorkspace />);
    expect(await screen.findByText("安全检查详情 · SIN-20261201-0001")).toBeTruthy();
    expect(api.getSafetyInspection).toHaveBeenCalledWith("p1", "in1");
  });

  it("通过 issueId 深链直接定位隐患详情并展示来源施工日志入口", async () => {
    window.history.pushState({}, "", "/safety?issueId=i1");
    const linkedInspection = { ...inspection, site_log_id: "log-1" };
    vi.mocked(api.listSafetyInspections).mockResolvedValue(envelope([linkedInspection]));
    vi.mocked(api.getSafetyIssue).mockResolvedValue(envelope(issue));
    vi.mocked(api.getSafetyIssueTimeline).mockResolvedValue(envelope([]));
    render(<SafetyWorkspace />);
    expect(await screen.findByText("安全隐患详情 · SIS-20261201-0001")).toBeTruthy();
    expect(api.getSafetyIssue).toHaveBeenCalledWith("p1", "i1");
    const inspectionLink = screen.getByRole("link", { name: "查看来源检查 SIN-20261201-0001" });
    expect(inspectionLink.getAttribute("href")).toBe("/safety?inspectionId=in1");
    const logLink = screen.getByRole("link", { name: "查看施工日志详情" });
    expect(logLink.getAttribute("href")).toBe("/site-logs?projectId=p1&logId=log-1");
    expect(screen.getByText("SL-20261220-001｜2026-12-20｜混凝土浇筑日志")).toBeTruthy();
  });
});
