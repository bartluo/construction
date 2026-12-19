import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { QualityWorkspace } from "@/app/(app)/quality/quality-workspace";
import * as api from "@/lib/api-client";

vi.mock("@/lib/api-client", async (importOriginal) => {
  const original = await importOriginal<typeof import("@/lib/api-client")>();
  return {
    ...original,
    listProjects: vi.fn(),
    getQualityOverview: vi.fn(),
    getQualityStatistics: vi.fn(),
    listQualityStandards: vi.fn(),
    listQualityLots: vi.fn(),
    listQualityChecks: vi.fn(),
    listQualityIssues: vi.fn(),
    listQualityRectifications: vi.fn(),
    listQualityReviews: vi.fn(),
    listQualityMaterialChecks: vi.fn(),
    listQualityAcceptances: vi.fn(),
    listQualityArchive: vi.fn(),
    listWbsTasks: vi.fn(),
    listMaterials: vi.fn(),
    createQualityIssue: vi.fn(),
    getQualityIssueTimeline: vi.fn(),
    escalateQualityIssue: vi.fn(),
    changeQualityLotStatus: vi.fn(),
    createQualityReview: vi.fn(),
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

const standard: api.QualityStandard = {
  id: "s1",
  project_id: "p1",
  code: "QST-20261201-0001",
  name: "钢筋隐蔽验收标准",
  specialty: "structure",
  subdivision: "主体结构",
  subitem: "钢筋工程",
  basis: "GB50204",
  version: "V1",
  effective_date: "2026-12-01",
  note: "",
  items: [
    {
      id: "si1",
      name: "钢筋间距",
      category: "size",
      method: "measure",
      standard: "±10mm",
      acceptance_requirement: "合格率≥90%",
      sort_order: 1,
    },
  ],
  status: "active",
  version_history: [],
  created_at: timestamp,
  updated_at: timestamp,
};

const lot: api.QualityLot = {
  id: "l1",
  project_id: "p1",
  code: "QLT-20261201-0001",
  name: "一层柱钢筋检验批",
  wbs_task_id: "t1",
  subdivision: "主体结构",
  subitem: "钢筋工程",
  specialty: "structure",
  location: "一层柱",
  team: "钢筋班",
  construction_unit: "一号施工队",
  supervisor_unit: "监理部",
  construction_date: "2026-12-01",
  standards: [
    {
      standard_id: "s1",
      standard_code: "QST-20261201-0001",
      standard_version: "V1",
      standard_name: "钢筋隐蔽验收标准",
    },
  ],
  check_items: [
    {
      id: "ci1",
      name: "钢筋间距",
      category: "size",
      method: "measure",
      standard: "±10mm",
      acceptance_requirement: "合格率≥90%",
      sort_order: 1,
    },
  ],
  status: "draft",
  status_events: [],
  latest_check_id: null,
  note: "",
  created_at: timestamp,
  updated_at: timestamp,
};

const issue: api.QualityIssue = {
  id: "i1",
  project_id: "p1",
  code: "QIS-20261201-0001",
  title: "一层柱钢筋间距超差",
  type: "workmanship",
  severity: "major",
  discovered_at: "2026-12-01",
  location: "一层柱",
  description: "间距偏差 25mm",
  lot_id: "l1",
  check_id: null,
  wbs_task_id: "t1",
  material_check_id: null,
  responsible_unit: "一号施工队",
  responsible_person: "赵班长",
  rectification_deadline: "2026-12-10",
  status: "pending_rectification",
  status_events: [],
  attachments: [],
  site_log_ids: [],
  site_logs: [],
  active_rectification_id: null,
  closed_at: null,
  idempotency_key: null,
  created_at: timestamp,
  updated_at: timestamp,
};

const overview: api.QualityOverview = {
  lot_total: 1,
  lot_qualified: 0,
  lot_unqualified: 0,
  lot_pending: 1,
  check_count: 0,
  issue_total: 1,
  pending_rectification: 1,
  rectifying: 0,
  pending_review: 0,
  closed_issues: 0,
  escalated_issues: 0,
  overdue_rectifications: 0,
  rectification_total: 0,
  rectification_passed: 0,
  rectification_rate: 0,
  review_total: 0,
  review_passed: 0,
  review_pass_rate: 0,
  material_check_total: 0,
  material_unqualified: 0,
  acceptance_total: 0,
  acceptance_qualified: 0,
  open_issues: 1,
  quality_rate: 0,
  as_of: "2026-12-01T08:00:00Z",
};

const statistics: api.QualityStatistics = {
  overview,
  by_specialty: [],
  by_location: [],
  by_responsible_unit: [],
  monthly_trend: [],
  specialties: [],
};

const rectification: api.QualityRectification = {
  id: "r1",
  project_id: "p1",
  code: "QRC-20261201-0001",
  issue_id: "i1",
  issue_code: "QIS-20261201-0001",
  responsible_unit: "一号施工队",
  responsible_person: "赵班长",
  deadline: "2026-12-10",
  requirement: "重新绑扎",
  measures: "按图施工",
  status: "submitted",
  completed_at: "2026-12-05",
  completion_description: "已按图重新绑扎",
  completion_result: "已整改",
  rectification_started_at: null,
  rectification_note: "",
  rectification_location: "",
  site_log_ids: [],
  site_logs: [],
  returned_count: 0,
  return_reason: "",
  attachments: [],
  events: [],
  idempotency_key: null,
  created_at: timestamp,
  updated_at: timestamp,
};

const review: api.QualityReview = {
  id: "v1",
  project_id: "p1",
  code: "QRV-20261201-0001",
  issue_id: "i1",
  issue_code: "QIS-20261201-0001",
  rectification_id: "r1",
  reviewer: "李监理",
  reviewed_at: "2026-12-06",
  result: "passed",
  opinion: "整改到位",
  attachments: [],
  created_at: timestamp,
};

const timeline: api.QualityTimelineEvent[] = [
  {
    category: "issue",
    action: "register",
    from_status: null,
    to_status: "pending_rectification",
    operator: "质检员",
    note: "",
    created_at: timestamp,
  },
  {
    category: "rectification",
    action: "notify",
    from_status: "pending_rectification",
    to_status: "rectifying",
    operator: "质检员",
    note: "",
    rectification_id: "r1",
    rectification_code: "QRC-20261201-0001",
    created_at: timestamp,
  },
];

type Envelope<T> = { data: T };

function envelope<T>(data: T): Envelope<T> {
  return { data };
}

function mockLoads(issues: api.QualityIssue[] = [issue]) {
  vi.mocked(api.listProjects).mockResolvedValue({
    data: [project, secondProject],
    page: { page: 1, limit: 100, total: 2, total_pages: 1 },
  });
  vi.mocked(api.getQualityOverview).mockResolvedValue(envelope(overview));
  vi.mocked(api.getQualityStatistics).mockResolvedValue(envelope(statistics));
  vi.mocked(api.listQualityStandards).mockResolvedValue(envelope([standard]));
  vi.mocked(api.listQualityLots).mockResolvedValue(envelope([lot]));
  vi.mocked(api.listQualityChecks).mockResolvedValue(envelope([]));
  vi.mocked(api.listQualityIssues).mockImplementation((projectId: string) =>
    Promise.resolve(envelope(issues.filter((item) => item.project_id === projectId))),
  );
  vi.mocked(api.listQualityRectifications).mockResolvedValue(envelope([rectification]));
  vi.mocked(api.listQualityReviews).mockResolvedValue(envelope([review]));
  vi.mocked(api.listQualityMaterialChecks).mockResolvedValue(envelope([]));
  vi.mocked(api.listQualityAcceptances).mockResolvedValue(envelope([]));
  vi.mocked(api.listQualityArchive).mockResolvedValue(envelope([]));
  vi.mocked(api.listWbsTasks).mockResolvedValue(envelope([wbsTask]));
  vi.mocked(api.listMaterials).mockResolvedValue(envelope([]));
}

function openTab(name: string) {
  fireEvent.click(screen.getByRole("tab", { name }));
}

beforeEach(() => {
  vi.clearAllMocks();
  mockLoads();
});

describe("质量管理总览", () => {
  it("展示后端统计与内存存储提示", async () => {
    render(<QualityWorkspace />);
    await screen.findByRole("tablist", { name: "质量管理分区" });
    await waitFor(() => expect(api.getQualityOverview).toHaveBeenCalledWith("p1"));
    expect(screen.getByRole("note")).toHaveTextContent("内存存储");
    expect(screen.getByText("检验批总数")).toBeTruthy();
    expect(screen.getByRole("tab", { name: "质量管理总览" }).getAttribute("aria-selected")).toBe(
      "true",
    );
    expect(screen.getAllByRole("tab")).toHaveLength(12);
  });

  it("加载失败展示错误并可重试", async () => {
    vi.mocked(api.getQualityOverview).mockImplementationOnce(() =>
      Promise.reject(new api.ApiClientError(500, "INTERNAL_ERROR", "服务异常")),
    );
    render(<QualityWorkspace />);
    const alert = await screen.findByText(/质量数据加载失败/);
    expect(alert).toBeTruthy();
    fireEvent.click(within(alert.parentElement as HTMLElement).getByRole("button", { name: "重试" }));
    await waitFor(() => expect(screen.getByRole("tablist", { name: "质量管理分区" })).toBeTruthy());
  });

  it("切换项目时清空旧数据并重新加载", async () => {
    render(<QualityWorkspace />);
    await screen.findByRole("tablist", { name: "质量管理分区" });
    openTab("质量问题");
    await screen.findByText(issue.code);

    fireEvent.change(screen.getByLabelText("选择项目"), { target: { value: "p2" } });
    await waitFor(() => expect(api.listQualityIssues).toHaveBeenCalledWith("p2"));
    expect(api.getQualityOverview).toHaveBeenCalledWith("p2");
    expect(screen.getByRole("tab", { name: "质量管理总览" }).getAttribute("aria-selected")).toBe(
      "true",
    );
    expect(screen.queryByText(issue.code)).toBeNull();
  });
});

describe("检验批", () => {
  it("详情展示检查项目并按状态显示动作", async () => {
    render(<QualityWorkspace />);
    await screen.findByRole("tablist", { name: "质量管理分区" });
    openTab("检验批管理");
    const table = await screen.findByRole("table", { name: "检验批列表" });
    fireEvent.click(within(table).getByRole("button", { name: "详情" }));
    const panel = screen.getByRole("region", { name: `检验批详情 ${lot.code}` });
    expect(within(panel).getByText("检查项目")).toBeTruthy();
    expect(within(panel).getByText("钢筋间距")).toBeTruthy();
    expect(within(table).getByRole("button", { name: "提交待检查" })).toBeTruthy();
  });

  it("状态动作需要二次确认后调用接口", async () => {
    vi.mocked(api.changeQualityLotStatus).mockResolvedValue({ ...lot, status: "pending_inspection" });
    render(<QualityWorkspace />);
    await screen.findByRole("tablist", { name: "质量管理分区" });
    openTab("检验批管理");
    const table = await screen.findByRole("table", { name: "检验批列表" });
    fireEvent.click(within(table).getByRole("button", { name: "提交待检查" }));
    const dialog = await screen.findByTestId("confirm-dialog");
    expect(api.changeQualityLotStatus).not.toHaveBeenCalled();
    fireEvent.click(within(dialog).getByRole("button", { name: "确认执行" }));
    await waitFor(() =>
      expect(api.changeQualityLotStatus).toHaveBeenCalledWith("p1", "l1", {
        action: "submit",
        operator: "质量员",
      }),
    );
  });
});

describe("质量问题", () => {
  it("登记问题调用接口并展示成功提示", async () => {
    vi.mocked(api.createQualityIssue).mockResolvedValue({ ...issue, id: "i2", code: "QIS-0002" });
    render(<QualityWorkspace />);
    await screen.findByRole("tablist", { name: "质量管理分区" });
    openTab("质量问题");
    await screen.findByRole("table", { name: "质量问题列表" });

    fireEvent.change(screen.getByLabelText("问题标题"), { target: { value: "砼蜂窝麻面" } });
    fireEvent.change(screen.getByLabelText("发现时间"), { target: { value: "2026-12-02" } });
    fireEvent.change(screen.getByLabelText("发现位置"), { target: { value: "二层板" } });
    fireEvent.change(screen.getByLabelText("责任单位"), { target: { value: "二号施工队" } });
    fireEvent.change(screen.getByLabelText("责任人"), { target: { value: "钱班长" } });
    fireEvent.change(screen.getByLabelText("整改期限"), { target: { value: "2026-12-12" } });
    fireEvent.click(screen.getByRole("button", { name: "登记问题" }));

    await waitFor(() => expect(api.createQualityIssue).toHaveBeenCalledTimes(1));
    const body = vi.mocked(api.createQualityIssue).mock.calls[0][1];
    expect(body.title).toBe("砼蜂窝麻面");
    expect(body.responsible_unit).toBe("二号施工队");
    expect(await screen.findByText("质量问题已登记")).toBeTruthy();
  });

  it("缺少必填项时不发请求并提示", async () => {
    render(<QualityWorkspace />);
    await screen.findByRole("tablist", { name: "质量管理分区" });
    openTab("质量问题");
    await screen.findByRole("table", { name: "质量问题列表" });
    fireEvent.click(screen.getByRole("button", { name: "登记问题" }));
    expect(api.createQualityIssue).not.toHaveBeenCalled();
    expect(await screen.findByRole("alert")).toHaveTextContent("请");
  });

  it("详情展示整改时间线并关联 WBS 任务", async () => {
    vi.mocked(api.getQualityIssueTimeline).mockResolvedValue({
      data: timeline,
      request_id: "req-1",
    });
    render(<QualityWorkspace />);
    await screen.findByRole("tablist", { name: "质量管理分区" });
    openTab("质量问题");
    const table = await screen.findByRole("table", { name: "质量问题列表" });
    fireEvent.click(within(table).getByRole("button", { name: "详情" }));
    const panel = screen.getByRole("region", { name: `质量问题详情 ${issue.code}` });
    expect(await within(panel).findByRole("list", { name: "整改时间线" })).toBeTruthy();
    expect(within(panel).getAllByText(/登记问题/).length).toBeGreaterThan(0);
    expect(within(panel).getAllByText(/生成整改通知/).length).toBeGreaterThan(0);
    expect(within(panel).getByText(/WBS-01/)).toBeTruthy();
  });

  it("重复提交只发出一次请求", async () => {
    let release: ((value: api.QualityIssue) => void) | undefined;
    vi.mocked(api.escalateQualityIssue).mockImplementation(
      () => new Promise<api.QualityIssue>((resolve) => (release = resolve)),
    );
    render(<QualityWorkspace />);
    await screen.findByRole("tablist", { name: "质量管理分区" });
    openTab("质量问题");
    const table = await screen.findByRole("table", { name: "质量问题列表" });
    fireEvent.click(within(table).getByRole("button", { name: "升级" }));
    const dialog = await screen.findByTestId("confirm-dialog");
    const confirm = within(dialog).getByRole("button", { name: "确认升级" });
    fireEvent.click(confirm);
    fireEvent.click(confirm);
    await waitFor(() => expect(api.escalateQualityIssue).toHaveBeenCalledTimes(1));
    release?.({ ...issue, status: "escalated" });
  });
});

describe("整改与复查", () => {
  it("复查意见为空时阻止提交", async () => {
    const pendingReview: api.QualityIssue = {
      ...issue,
      status: "pending_review",
      active_rectification_id: "r1",
    };
    mockLoads([pendingReview]);
    render(<QualityWorkspace />);
    await screen.findByRole("tablist", { name: "质量管理分区" });
    openTab("复查验收");
    await screen.findByRole("table", { name: "复查记录列表" });

    fireEvent.change(screen.getByLabelText("待复查问题"), { target: { value: "i1" } });
    fireEvent.change(screen.getByLabelText("复查人员"), { target: { value: "李监理" } });
    fireEvent.click(screen.getByRole("button", { name: "提交复查结果" }));
    expect(api.createQualityReview).not.toHaveBeenCalled();
    expect(await screen.findByRole("alert")).toHaveTextContent("复查意见");
  });

  it("填写复查意见后提交复查并调用接口", async () => {
    const pendingReview: api.QualityIssue = {
      ...issue,
      status: "pending_review",
      active_rectification_id: "r1",
    };
    mockLoads([pendingReview]);
    vi.mocked(api.createQualityReview).mockResolvedValue({
      ...review,
      id: "v2",
      code: "QRV-0002",
    });
    render(<QualityWorkspace />);
    await screen.findByRole("tablist", { name: "质量管理分区" });
    openTab("复查验收");
    await screen.findByRole("table", { name: "复查记录列表" });

    fireEvent.change(screen.getByLabelText("待复查问题"), { target: { value: "i1" } });
    fireEvent.change(screen.getByLabelText("复查人员"), { target: { value: "李监理" } });
    fireEvent.change(screen.getByLabelText("复查意见"), {
      target: { value: "整改到位，同意关闭" },
    });
    fireEvent.click(screen.getByRole("button", { name: "提交复查结果" }));

    await waitFor(() => expect(api.createQualityReview).toHaveBeenCalledTimes(1));
    expect(vi.mocked(api.createQualityReview).mock.calls[0][2]).toMatchObject({
      reviewer: "李监理",
      result: "passed",
      opinion: "整改到位，同意关闭",
    });
    expect(await screen.findByText("复查通过，质量问题已关闭")).toBeTruthy();
  });

  it("复查历史按问题筛选展示", async () => {
    render(<QualityWorkspace />);
    await screen.findByRole("tablist", { name: "质量管理分区" });
    openTab("复查验收");
    const table = await screen.findByRole("table", { name: "复查记录列表" });
    expect(within(table).getByText(review.code)).toBeTruthy();
    expect(within(table).getByText("整改到位")).toBeTruthy();
  });

  it("整改处理页展示待处理整改任务", async () => {
    render(<QualityWorkspace />);
    await screen.findByRole("tablist", { name: "质量管理分区" });
    openTab("整改处理");
    const table = await screen.findByRole("table", { name: "整改处理列表" });
    expect(within(table).getByText(rectification.code)).toBeTruthy();
  });
});
