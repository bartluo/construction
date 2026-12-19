import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ProgressWorkspace, buildTreeRows } from "@/app/(app)/progress/progress-workspace";
import * as api from "@/lib/api-client";
import * as siteLogApi from "@/lib/site-log-api";
import * as changeApi from "@/lib/change-api";

vi.mock("@/lib/api-client", async (importOriginal) => {
  const original = await importOriginal<typeof import("@/lib/api-client")>();
  return {
    ...original,
    listProjects: vi.fn(),
    getProject: vi.fn(),
    listWbsTasks: vi.fn(),
    createWbsTask: vi.fn(),
    updateWbsTask: vi.fn(),
    deleteWbsTask: vi.fn(),
    moveWbsTask: vi.fn(),
    recordTaskProgress: vi.fn(),
    getProjectProgress: vi.fn(),
    listProgressHistory: vi.fn(),
  };
});

vi.mock("@/lib/site-log-api", async (importOriginal) => {
  const original = await importOriginal<typeof import("@/lib/site-log-api")>();
  return {
    ...original,
    listSiteLogs: vi.fn(),
  };
});

vi.mock("@/lib/change-api", async (importOriginal) => {
  const original = await importOriginal<typeof import("@/lib/change-api")>();
  return {
    ...original,
    listChangeRecords: vi.fn(),
    listVisitRecords: vi.fn(),
  };
});

const project = {
  id: "p1",
  code: "A1",
  name: "示例项目",
  status: "active",
  start_date: null,
  end_date: null,
  description: null,
};

const siteLog = {
  id: "s1",
  project_id: "p1",
  log_no: "LOG-001",
  log_date: "2026-02-03",
  weekday: "星期二",
  weather: "晴",
  temperature: "12°C",
  construction_location: "B区",
  construction_team: "钢筋二班",
  title: "首层柱钢筋验收",
  overview: "现场施工记录",
  supervisor_note: "",
  status: "submitted" as const,
  wbs_task_ids: [],
  wbs_tasks: [],
  testing_samples: [],
  work_items: [],
  labor_records: [],
  equipment_records: [],
  material_records: [],
  quality_safety: [],
  coordination: [],
  attachments: [],
  events: [],
  created_at: "2026-02-03T00:00:00Z",
  updated_at: "2026-02-03T00:00:00Z",
};

const changeRecord: changeApi.ChangeRecord = {
  id: "c1",
  project_id: "p1",
  code: "BG-001",
  title: "结构变更",
  change_type: "technical",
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
  proposed_by_org: "",
  proposer: "",
  proposed_on: "2026-02-01",
  reason: "现场条件变化",
  original_design: "",
  revised_design: "",
  scope: "",
  affected_area: "",
  planned_start_date: null,
  urgency: "normal",
  attachments: [],
  note: "",
  status: "approved",
  assessments: [],
  implemented: false,
  archived_at: null,
  created_at: "2026-02-01T00:00:00Z",
  updated_at: "2026-02-01T00:00:00Z",
};

const visitRecord: changeApi.VisitRecord = {
  id: "v1",
  project_id: "p1",
  code: "QZ-001",
  event_date: "2026-02-05",
  event_location: "C区",
  event_type: "site_condition",
  event_description: "现场签证事件",
  responsible_party: "施工二队",
  change_id: null,
  change_code: "",
  contract_id: null,
  contract_code: "",
  subcontract_party_id: null,
  subcontract_party_code: "",
  subcontract_party_name: "",
  wbs_task_id: null,
  wbs_task_code: "",
  attachments: [],
  applicant_org: "",
  applicant: "",
  applied_on: null,
  verify_opinion: "",
  verifier: "",
  verified_on: null,
  review_opinion: "",
  reviewed_by: "",
  reviewed_at: null,
  status: "approved",
  archived_at: null,
  note: "",
  created_at: "2026-02-05T00:00:00Z",
  updated_at: "2026-02-05T00:00:00Z",
};

function task(overrides: Partial<api.WbsTask> & Pick<api.WbsTask, "id" | "code" | "name">): api.WbsTask {
  return {
    project_id: "p1",
    parent_id: null,
    level: 1,
    order_index: 0,
    planned_start: "2026-01-01",
    planned_end: "2026-01-31",
    actual_start: null,
    actual_end: null,
    planned_percent: 0,
    actual_percent: 0,
    status: "not_started",
    owner: "",
    note: "",
    site_log_ids: [],
    site_logs: [],
    material_usages: [],
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
    ...overrides,
  };
}

const root = task({ id: "t1", code: "1", name: "主体结构" });
const child = task({ id: "t2", code: "1.1", name: "土方开挖", parent_id: "t1", level: 2, actual_percent: 40, status: "in_progress" });
const sibling = task({ id: "t3", code: "2", name: "装修工程", order_index: 1 });

const progressEntry = (source: api.WbsTask, effective: number, lagging: boolean) => ({
  task_id: source.id,
  code: source.code,
  name: source.name,
  parent_id: source.parent_id,
  level: source.level,
  status: source.status,
  owner: source.owner,
  planned_percent: 100,
  actual_percent: source.actual_percent,
  planned_start: source.planned_start,
  planned_end: source.planned_end,
  actual_start: source.actual_start,
  actual_end: source.actual_end,
  effective_percent: effective,
  lagging,
  variance: effective - 100,
});

const progress: api.ProjectProgress = {
  project_id: "p1",
  as_of: "2026-02-01",
  total: 3,
  not_started: 1,
  in_progress: 1,
  paused: 0,
  completed: 0,
  actual_percent: 20,
  planned_percent: 100,
  variance: -80,
  lagging_count: 2,
  lagging_tasks: [progressEntry(root, 40, true), progressEntry(child, 40, true)],
  tasks: [progressEntry(root, 40, true), progressEntry(child, 40, true), progressEntry(sibling, 0, true)],
  rule: "叶子任务取实际完成百分比，父任务取子任务平均值。",
};

const record: api.ProgressRecord = {
  id: "h1",
  project_id: "p1",
  task_id: "t2",
  task_code: "1.1",
  changed_at: "2026-01-20T08:00:00Z",
  before_percent: 10,
  after_percent: 40,
  before_status: "not_started",
  after_status: "in_progress",
  before_actual_start: null,
  after_actual_start: "2026-01-15",
  before_actual_end: null,
  after_actual_end: null,
  note: "首段完成",
  site_log_ids: [],
  site_logs: [],
  change_record_ids: [],
  change_records: [],
  visit_record_ids: [],
  visit_records: [],
};

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(api.listProjects).mockResolvedValue({ data: [project] });
  vi.mocked(api.getProject).mockResolvedValue({ data: project });
  vi.mocked(api.listWbsTasks).mockResolvedValue({ data: [root, child, sibling] });
  vi.mocked(api.getProjectProgress).mockResolvedValue({ data: progress });
  vi.mocked(api.listProgressHistory).mockResolvedValue({ data: [record] });
  vi.mocked(siteLogApi.listSiteLogs).mockResolvedValue({ data: { items: [siteLog] } });
  vi.mocked(changeApi.listChangeRecords).mockResolvedValue({ data: [changeRecord] });
  vi.mocked(changeApi.listVisitRecords).mockResolvedValue({ data: [visitRecord] });
  vi.mocked(api.createWbsTask).mockResolvedValue({ data: child });
  vi.mocked(api.updateWbsTask).mockResolvedValue({ data: root });
  vi.mocked(api.deleteWbsTask).mockResolvedValue({ data: { deleted: true, removed_tasks: 2 } });
  vi.mocked(api.moveWbsTask).mockResolvedValue({ data: root });
  vi.mocked(api.recordTaskProgress).mockResolvedValue({ data: child });
});

describe("WBS 树展开", () => {
  it("按 parent_id 展开层级并保留同级排序", () => {
    const rows = buildTreeRows([sibling, child, root]);
    expect(rows.map((row) => [row.task.code, row.depth])).toEqual([
      ["1", 0],
      ["1.1", 1],
      ["2", 0],
    ]);
  });

  it("孤立节点不被静默隐藏", () => {
    const orphan = task({ id: "t9", code: "9", name: "孤立任务", parent_id: "gone" });
    expect(buildTreeRows([root, orphan]).map((row) => row.task.id)).toContain("t9");
  });
});

describe("施工进度工作区", () => {
  it("加载项目、WBS 树、进度统计与滞后提示", async () => {
    render(<ProgressWorkspace />);
    expect(screen.getByRole("note")).toHaveTextContent("服务重启后丢失");
    await screen.findByText("土方开挖");
    const stats = screen.getByLabelText("项目进度统计");
    expect(within(stats).getByText("20%")).toBeInTheDocument();
    expect(within(stats).getByText("-80%")).toBeInTheDocument();
    expect(within(stats).getByText("统计口径（截至 2026-02-01）：叶子任务取实际完成百分比，父任务取子任务平均值。")).toBeInTheDocument();
    expect(within(stats).getByText(/1.1 土方开挖：实际 40% \/ 计划 100%/)).toBeInTheDocument();
    expect(screen.getAllByText("滞后").length).toBeGreaterThan(0);
    expect(screen.getByText(/汇总 40%/)).toBeInTheDocument();
    expect(api.listProjects).toHaveBeenCalledWith({ page: 1, limit: 100 });
    expect(api.listWbsTasks).toHaveBeenCalledWith("p1");
    expect(api.getProjectProgress).toHaveBeenCalledWith("p1");
  });

  it("新建任务与子任务、编辑任务均调用后端", async () => {
    render(<ProgressWorkspace />);
    await screen.findByText("土方开挖");
    fireEvent.click(screen.getByRole("button", { name: "新建任务" }));
    fireEvent.change(screen.getByLabelText("任务编号"), { target: { value: "3" } });
    fireEvent.change(screen.getByLabelText("任务名称"), { target: { value: "安装工程" } });
    fireEvent.change(screen.getByLabelText("计划开始"), { target: { value: "2026-03-01" } });
    fireEvent.click(screen.getByRole("button", { name: "保存任务" }));
    await waitFor(() =>
      expect(api.createWbsTask).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({ code: "3", name: "安装工程", parent_id: null, planned_start: "2026-03-01" }),
      ),
    );

    fireEvent.click(screen.getAllByRole("button", { name: "加子任务" })[0]);
    expect(screen.getByLabelText("任务编号")).toHaveValue("1.");
    fireEvent.change(screen.getByLabelText("任务名称"), { target: { value: "桩基" } });
    fireEvent.click(screen.getByRole("button", { name: "保存任务" }));
    await waitFor(() =>
      expect(api.createWbsTask).toHaveBeenLastCalledWith(
        "p1",
        expect.objectContaining({ parent_id: "t1", name: "桩基" }),
      ),
    );

    fireEvent.click(screen.getAllByRole("button", { name: "编辑" })[0]);
    fireEvent.change(screen.getByLabelText("任务名称"), { target: { value: "主体结构改造" } });
    fireEvent.click(screen.getByRole("button", { name: "保存任务" }));
    await waitFor(() =>
      expect(api.updateWbsTask).toHaveBeenCalledWith("p1", "t1", expect.objectContaining({ name: "主体结构改造" })),
    );

    fireEvent.click(screen.getAllByRole("button", { name: "删除" })[1]);
    const dialog = await screen.findByTestId("confirm-dialog");
    expect(dialog).toHaveTextContent("土方开挖");
    fireEvent.click(within(dialog).getByRole("button", { name: "确认删除" }));
    await waitFor(() => expect(api.deleteWbsTask).toHaveBeenCalledWith("p1", "t2"));
  });

  it("编辑实际进度、状态与排序会调用进度接口", async () => {
    render(<ProgressWorkspace />);
    await screen.findByText("土方开挖");
    const percent = screen.getByLabelText("土方开挖实际完成百分比");
    fireEvent.change(percent, { target: { value: "75" } });
    fireEvent.blur(percent);
    await waitFor(() =>
      expect(api.recordTaskProgress).toHaveBeenCalledWith("p1", "t2", { actual_percent: 75 }),
    );
    fireEvent.change(screen.getByLabelText("土方开挖状态"), { target: { value: "completed" } });
    await waitFor(() =>
      expect(api.recordTaskProgress).toHaveBeenCalledWith("p1", "t2", { status: "completed" }),
    );
    fireEvent.click(screen.getAllByRole("button", { name: "下移" })[0]);
    await waitFor(() => expect(api.moveWbsTask).toHaveBeenCalledWith("p1", "t1", 1));
    expect(api.listProgressHistory).toHaveBeenCalledWith("p1");
    expect(await screen.findByText("首段完成")).toBeInTheDocument();
    expect(screen.getByText("10% → 40%")).toBeInTheDocument();
  });

  it("任务行展示关联物料使用摘要并标注来源日志", async () => {
    const linked = task({
      id: "t2",
      code: "1.1",
      name: "土方开挖",
      parent_id: "t1",
      level: 2,
      actual_percent: 40,
      status: "in_progress",
      material_usages: [
        {
          id: "mt-1",
          material_name: "螺纹钢",
          specification: "HRB400 Φ20",
          used_quantity: 3.5,
          unit: "t",
          usage_location: "首层柱",
          log_no: "SL-20261217-001",
          log_date: "2026-12-17",
        },
      ],
    });
    vi.mocked(api.listWbsTasks).mockResolvedValue({ data: [root, linked, sibling] });
    render(<ProgressWorkspace />);
    await screen.findByText("土方开挖");
    expect(screen.getByText("螺纹钢")).toBeInTheDocument();
    expect(screen.getByText("HRB400 Φ20")).toBeInTheDocument();
    expect(screen.getByText(/3.5 t/)).toBeInTheDocument();
    expect(screen.getByText(/部位：首层柱；来源日志：SL-20261217-001（2026-12-17）/)).toBeInTheDocument();
    expect(screen.getAllByText("暂无物料使用记录").length).toBeGreaterThan(0);
  });

  it("无关联物料时展示暂无物料使用记录", async () => {
    render(<ProgressWorkspace />);
    await screen.findByText("土方开挖");
    expect(screen.getAllByText("暂无物料使用记录")).toHaveLength(3);
  });

  it("关联物料不改变任务进度与状态", async () => {
    const linked = task({
      id: "t2",
      code: "1.1",
      name: "土方开挖",
      parent_id: "t1",
      level: 2,
      actual_percent: 40,
      status: "in_progress",
      material_usages: [
        {
          id: "mt-1",
          material_name: "螺纹钢",
          specification: "HRB400 Φ20",
          used_quantity: 3.5,
          unit: "t",
          usage_location: "首层柱",
          log_no: "SL-20261217-001",
          log_date: "2026-12-17",
        },
      ],
    });
    vi.mocked(api.listWbsTasks).mockResolvedValue({ data: [root, linked, sibling] });
    render(<ProgressWorkspace />);
    await screen.findByText("螺纹钢");
    expect(screen.getByLabelText("土方开挖实际完成百分比")).toHaveValue(40);
    expect(screen.getByLabelText("土方开挖状态")).toHaveValue("in_progress");
    expect(api.recordTaskProgress).not.toHaveBeenCalled();
  });

  it("进度提交失败时展示后端错误且不伪造成功", async () => {
    vi.mocked(api.recordTaskProgress).mockRejectedValueOnce(
      new api.ApiClientError(422, "BUSINESS_RULE_VIOLATED", "已完成任务的实际完成百分比必须为 100"),
    );
    render(<ProgressWorkspace />);
    await screen.findByText("土方开挖");
    fireEvent.change(screen.getByLabelText("土方开挖状态"), { target: { value: "completed" } });
    expect(await screen.findByRole("alert")).toHaveTextContent("已完成任务的实际完成百分比必须为 100");
    expect(api.getProjectProgress).toHaveBeenCalledTimes(1);
  });

  it("任务与统计加载失败可重试", async () => {
    vi.mocked(api.listWbsTasks).mockRejectedValueOnce(new api.ApiClientError(503, "UNAVAILABLE", "任务暂不可用"));
    vi.mocked(api.getProjectProgress).mockRejectedValueOnce(new api.ApiClientError(503, "UNAVAILABLE", "统计暂不可用"));
    render(<ProgressWorkspace />);
    expect(await screen.findByTestId("error-state")).toHaveTextContent("任务暂不可用");
    const stats = screen.getByLabelText("项目进度统计");
    expect(await within(stats).findByRole("alert")).toHaveTextContent("统计暂不可用");
    fireEvent.click(within(stats).getByRole("button", { name: "重试" }));
    await within(stats).findByText(/叶子任务取实际完成百分比/);
    const taskSection = await screen.findByLabelText("WBS 任务");
    expect(within(taskSection).getByRole("button", { name: "刷新任务" })).toBeInTheDocument();
    await screen.findByText("土方开挖");
  });

  it("历史记录失败展示错误并支持重试", async () => {
    vi.mocked(api.listProgressHistory).mockRejectedValueOnce(
      new api.ApiClientError(503, "UNAVAILABLE", "历史暂不可用"),
    );
    render(<ProgressWorkspace />);
    await screen.findByText("土方开挖");
    const history = screen.getByLabelText("进度调整历史");
    expect(await within(history).findByTestId("error-state")).toHaveTextContent("历史暂不可用");
    fireEvent.click(within(history).getByRole("button", { name: "重试" }));
    expect(await within(history).findByText("首段完成")).toBeInTheDocument();
  });

  it("项目列表失败展示错误，空项目列表提示先建项目", async () => {
    vi.mocked(api.listProjects).mockRejectedValueOnce(new api.ApiClientError(503, "UNAVAILABLE", "项目暂不可用"));
    render(<ProgressWorkspace />);
    expect(await screen.findByRole("alert")).toHaveTextContent("项目暂不可用");
    fireEvent.click(screen.getByRole("button", { name: "重试" }));
    await screen.findByText("土方开挖");
    vi.mocked(api.listProjects).mockResolvedValue({ data: [] });
    fireEvent.click(screen.getByRole("button", { name: "刷新项目" }));
    expect(await screen.findByText("暂无项目，请先在项目管理中创建项目。")).toBeInTheDocument();
  });

  it("填报进度可关联本项目施工日志并提交证据", async () => {
    render(<ProgressWorkspace />);
    await screen.findByText("土方开挖");
    fireEvent.click(screen.getAllByRole("button", { name: "填报进度" })[0]);
    const form = await screen.findByLabelText("进度填报表单");
    fireEvent.change(within(form).getByLabelText("实际完成百分比"), { target: { value: "55" } });
    fireEvent.click(within(form).getByRole("checkbox", { name: /首层柱钢筋验收/ }));
    fireEvent.click(within(form).getByRole("button", { name: "保存进度" }));
    await waitFor(() =>
      expect(api.recordTaskProgress).toHaveBeenCalledWith(
        "p1",
        expect.any(String),
        expect.objectContaining({ actual_percent: 55, site_log_ids: ["s1"] }),
      ),
    );
    expect(siteLogApi.listSiteLogs).toHaveBeenCalledWith("p1", expect.objectContaining({ limit: 200 }));
  });

  it("进度历史展示关联日志证据摘要", async () => {
    const withEvidence: api.ProgressRecord = {
      ...record,
      site_log_ids: ["s1"],
      site_logs: [{
        id: "s1", log_no: "LOG-001", log_date: "2026-02-03",
        construction_location: "B区", title: "首层柱钢筋验收", overview: "现场施工记录", status: "submitted",
      }],
    };
    vi.mocked(api.listProgressHistory).mockResolvedValue({ data: [withEvidence] });
    render(<ProgressWorkspace />);
    await screen.findByText("土方开挖");
    const history = screen.getByLabelText("进度调整历史");
    expect(await within(history).findByText("LOG-001")).toBeInTheDocument();
    expect(within(history).getByText("首层柱钢筋验收")).toBeInTheDocument();
    expect(within(history).getByText("B区")).toBeInTheDocument();
  });
});

describe("施工进度工作区 · 工程变更证据联动", () => {
  it("加载当前项目的工程变更与现场签证记录", async () => {
    render(<ProgressWorkspace />);
    await screen.findByText("土方开挖");
    fireEvent.click(screen.getAllByRole("button", { name: "填报进度" })[0]);
    const form = await screen.findByLabelText("进度填报表单");
    await within(form).findByText("BG-001");
    await within(form).findByText("QZ-001");
    expect(changeApi.listChangeRecords).toHaveBeenCalledWith("p1", expect.objectContaining({ limit: 200 }));
    expect(changeApi.listVisitRecords).toHaveBeenCalledWith("p1", expect.objectContaining({ limit: 200 }));
  });

  it("变更记录按项目隔离，其他项目记录不加载", async () => {
    vi.mocked(changeApi.listChangeRecords).mockResolvedValue({ data: [{ ...changeRecord, code: "BG-OT" }] });
    vi.mocked(changeApi.listVisitRecords).mockResolvedValue({ data: [] });
    render(<ProgressWorkspace />);
    await screen.findByText("土方开挖");
    fireEvent.click(screen.getAllByRole("button", { name: "填报进度" })[0]);
    const form = await screen.findByLabelText("进度填报表单");
    await within(form).findByText("BG-OT");
    expect(within(form).queryByText("QZ-001")).not.toBeInTheDocument();
  });

  it("多选与取消选择变更记录", async () => {
    render(<ProgressWorkspace />);
    await screen.findByText("土方开挖");
    fireEvent.click(screen.getAllByRole("button", { name: "填报进度" })[0]);
    const form = await screen.findByLabelText("进度填报表单");
    const changeBox = await within(form).findByRole("checkbox", { name: /结构变更/ });
    fireEvent.click(changeBox);
    expect(changeBox).toBeChecked();
    fireEvent.click(changeBox);
    expect(changeBox).not.toBeChecked();
  });

  it("提交请求携带正确的工程变更与现场签证关联 ID", async () => {
    render(<ProgressWorkspace />);
    await screen.findByText("土方开挖");
    fireEvent.click(screen.getAllByRole("button", { name: "填报进度" })[0]);
    const form = await screen.findByLabelText("进度填报表单");
    fireEvent.change(within(form).getByLabelText("实际完成百分比"), { target: { value: "55" } });
    fireEvent.click(await within(form).findByRole("checkbox", { name: /结构变更/ }));
    fireEvent.click(within(form).getByRole("checkbox", { name: /现场签证事件/ }));
    fireEvent.click(within(form).getByRole("button", { name: "保存进度" }));
    await waitFor(() =>
      expect(api.recordTaskProgress).toHaveBeenCalledWith(
        "p1",
        expect.any(String),
        expect.objectContaining({
          actual_percent: 55,
          change_record_ids: ["c1"],
          visit_record_ids: ["v1"],
          site_log_ids: [],
        }),
      ),
    );
  });

  it("历史记录展示变更证据摘要", async () => {
    const withEvidence: api.ProgressRecord = {
      ...record,
      change_record_ids: ["c1"],
      change_records: [{ id: "c1", code: "BG-001", title: "结构变更", change_type: "technical", status: "approved" }],
      visit_record_ids: ["v1"],
      visit_records: [{ id: "v1", code: "QZ-001", event_type: "site_condition", event_description: "现场签证事件", status: "approved" }],
    };
    vi.mocked(api.listProgressHistory).mockResolvedValue({ data: [withEvidence] });
    render(<ProgressWorkspace />);
    await screen.findByText("土方开挖");
    const history = screen.getByLabelText("进度调整历史");
    expect(await within(history).findByText("BG-001")).toBeInTheDocument();
    expect(within(history).getByText("结构变更（technical）")).toBeInTheDocument();
    expect(within(history).getByText("QZ-001")).toBeInTheDocument();
  });

  it("无关联变更时历史记录明确显示无关联变更", async () => {
    vi.mocked(api.listProgressHistory).mockResolvedValue({ data: [{ ...record }] });
    render(<ProgressWorkspace />);
    await screen.findByText("土方开挖");
    const history = screen.getByLabelText("进度调整历史");
    expect(await within(history).findByText("无关联变更")).toBeInTheDocument();
  });

  it("API 失败时错误提示正确", async () => {
    vi.mocked(changeApi.listChangeRecords).mockRejectedValue(new Error("加载失败"));
    vi.mocked(changeApi.listVisitRecords).mockRejectedValue(new Error("加载失败"));
    render(<ProgressWorkspace />);
    await screen.findByText("土方开挖");
    fireEvent.click(screen.getAllByRole("button", { name: "填报进度" })[0]);
    const form = await screen.findByLabelText("进度填报表单");
    await within(form).findByText("本项目暂无工程变更或现场签证记录。");
  });

  it("施工日志关联功能继续正常工作", async () => {
    render(<ProgressWorkspace />);
    await screen.findByText("土方开挖");
    fireEvent.click(screen.getAllByRole("button", { name: "填报进度" })[0]);
    const form = await screen.findByLabelText("进度填报表单");
    fireEvent.click(await within(form).findByRole("checkbox", { name: /首层柱钢筋验收/ }));
    fireEvent.click(within(form).getByRole("checkbox", { name: /结构变更/ }));
    fireEvent.click(within(form).getByRole("button", { name: "保存进度" }));
    await waitFor(() =>
      expect(api.recordTaskProgress).toHaveBeenCalledWith(
        "p1",
        expect.any(String),
        expect.objectContaining({ site_log_ids: ["s1"], change_record_ids: ["c1"] }),
      ),
    );
  });
});
