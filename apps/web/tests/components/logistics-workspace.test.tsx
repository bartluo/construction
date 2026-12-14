import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { LogisticsWorkspace } from "@/app/(app)/logistics/logistics-workspace";
import * as api from "@/lib/api-client";

vi.mock("@/lib/api-client", async (importOriginal) => {
  const original = await importOriginal<typeof import("@/lib/api-client")>();
  return {
    ...original,
    listProjects: vi.fn(),
    getLogisticsOverview: vi.fn(),
    listLogisticsResources: vi.fn(),
    createLogisticsResource: vi.fn(),
    updateLogisticsResource: vi.fn(),
    disableLogisticsResource: vi.fn(),
    repairLogisticsResource: vi.fn(),
    normalizeLogisticsResource: vi.fn(),
    scrapLogisticsResource: vi.fn(),
    deleteLogisticsResource: vi.fn(),
    listLogisticsFacilities: vi.fn(),
    createLogisticsFacility: vi.fn(),
    updateLogisticsFacility: vi.fn(),
    changeLogisticsFacilityStatus: vi.fn(),
    getLogisticsFacilityHistory: vi.fn(),
    listLogisticsServiceRequests: vi.fn(),
    createLogisticsServiceRequest: vi.fn(),
    updateLogisticsServiceRequest: vi.fn(),
    submitLogisticsServiceRequest: vi.fn(),
    withdrawLogisticsServiceRequest: vi.fn(),
    listLogisticsTasks: vi.fn(),
    createLogisticsTask: vi.fn(),
    startLogisticsTask: vi.fn(),
    completeLogisticsTask: vi.fn(),
    acceptLogisticsTask: vi.fn(),
    returnLogisticsTask: vi.fn(),
    cancelLogisticsTask: vi.fn(),
    listLogisticsMaintenances: vi.fn(),
    createLogisticsMaintenance: vi.fn(),
    dispatchLogisticsMaintenance: vi.fn(),
    startLogisticsMaintenance: vi.fn(),
    completeLogisticsMaintenance: vi.fn(),
    acceptLogisticsMaintenance: vi.fn(),
    listLogisticsInspections: vi.fn(),
    createLogisticsInspection: vi.fn(),
    updateLogisticsInspection: vi.fn(),
    scheduleLogisticsInspection: vi.fn(),
    completeLogisticsInspection: vi.fn(),
    convertInspectionToMaintenance: vi.fn(),
    listLogisticsExpenses: vi.fn(),
    getLogisticsExpenseSummary: vi.fn(),
    createLogisticsExpense: vi.fn(),
    updateLogisticsExpense: vi.fn(),
    confirmLogisticsExpense: vi.fn(),
    adjustLogisticsExpense: vi.fn(),
    listLogisticsEvaluations: vi.fn(),
    getLogisticsEvaluationSummary: vi.fn(),
    createLogisticsEvaluation: vi.fn(),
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

const secondProject: api.Project = {
  ...project,
  id: "p2",
  code: "PRJ-02",
  name: "第二个项目",
};

const resource: api.LogisticsResource = {
  id: "r1",
  project_id: "p1",
  code: "LRS-20261201-0001",
  name: "项目部通勤班车",
  category: "vehicle",
  specification: "19 座",
  quantity: "2.000",
  unit: "辆",
  location: "东区",
  owner: "王班长",
  activation_date: "2026-11-01",
  status: "normal",
  note: "",
  created_at: timestamp,
  updated_at: timestamp,
};

const facility: api.LogisticsFacility = {
  id: "f1",
  project_id: "p1",
  code: "FAC-20261201-0001",
  name: "1 号生活区板房",
  type: "dormitory",
  location: "生活区",
  area: "生活区",
  capacity: 60,
  owner: "李管理员",
  status: "normal",
  note: "",
  status_events: [],
  created_at: timestamp,
  updated_at: timestamp,
};

const request: api.LogisticsServiceRequest = {
  id: "q1",
  project_id: "p1",
  code: "SRQ-20261201-0001",
  type: "canteen",
  applicant: "张三",
  department: "综合办",
  requested_at: timestamp,
  content: "晚间加班餐配送",
  location: "生活区",
  urgency: "normal",
  status: "submitted",
  note: "",
  status_events: [],
  created_at: timestamp,
  updated_at: timestamp,
};

const draftRequest: api.LogisticsServiceRequest = {
  ...request,
  id: "q2",
  code: "SRQ-20261201-0002",
  content: "办公区清洁",
  status: "draft",
};

const task: api.LogisticsTask = {
  id: "t1",
  project_id: "p1",
  code: "LST-20261201-0001",
  request_id: "q1",
  request_code: "SRQ-20261201-0001",
  title: "晚间加班餐配送",
  description: "",
  assignee: "赵师傅",
  department: "综合办",
  planned_completion_at: "2026-12-10T00:00:00Z",
  status: "pending",
  events: [],
  return_reason: "",
  dispatched_at: timestamp,
  started_at: null,
  completed_at: null,
  accepted_at: null,
  cancelled_at: null,
  created_at: timestamp,
  updated_at: timestamp,
};

const maintenance: api.LogisticsMaintenance = {
  id: "m1",
  project_id: "p1",
  code: "MNT-20261201-0001",
  facility_id: "f1",
  facility_name: "1 号生活区板房",
  resource_id: null,
  applicant: "李管理员",
  issue_description: "卫生间水管漏水",
  assignee: "周师傅",
  repair_materials: "",
  cost: "0.00",
  start_at: null,
  complete_at: null,
  before_status: null,
  after_status: null,
  result: "",
  acceptance_note: "",
  linked_task_id: null,
  linked_inspection_id: null,
  status: "pending",
  events: [],
  created_at: timestamp,
  updated_at: timestamp,
};

const inspection: api.LogisticsInspection = {
  id: "i1",
  project_id: "p1",
  code: "INS-20261201-0001",
  title: "生活区安全巡检",
  facility_id: "f1",
  area: "生活区",
  planned_date: "2026-12-05",
  inspection_date: null,
  inspector: "陈工",
  items: [{ id: "i1-1", line_no: 1, name: "消防通道", result: null, problem_description: "" }],
  status: "scheduled",
  note: "",
  converted_maintenance_ids: [],
  scheduled_at: timestamp,
  completed_at: null,
  created_at: timestamp,
  updated_at: timestamp,
};

const expense: api.LogisticsExpense = {
  id: "e1",
  project_id: "p1",
  code: "EXP-20261201-0001",
  category: "water",
  amount: "1234.56",
  occurred_on: "2026-12-03",
  supplier: "市政水务",
  description: "生活区用水",
  facility_id: "f1",
  department: "综合办",
  operator: "刘会计",
  status: "draft",
  adjustment_of_id: null,
  adjustment_reason: null,
  confirmed_at: null,
  created_at: timestamp,
  updated_at: timestamp,
};

const overview: api.LogisticsOverview = {
  project_id: "p1",
  resource_count: 1,
  resources_by_status: { normal: 1 },
  facility_count: 1,
  facilities_by_status: { normal: 1 },
  pending_request_count: 1,
  processing_task_count: 0,
  pending_acceptance_task_count: 0,
  overdue_task_count: 0,
  maintenance_total: 1,
  maintenance_completed: 0,
  maintenance_completion_rate: "0.00",
  inspection_total: 1,
  inspection_completed: 0,
  inspection_completion_rate: "0.00",
  inspection_abnormal_count: 0,
  expense_current_month_total: "0.00",
  evaluation_count: 0,
  evaluation_average_score: "0.00",
};

const expenseSummary: api.LogisticsExpenseSummary = {
  project_id: "p1",
  by_category: [{ category: "water", amount: "1234.56", count: 1 }],
  by_month: [{ month: "2026-12", amount: "1234.56", count: 1 }],
  total_amount: "1234.56",
  total_count: 1,
};

const evaluationSummary: api.LogisticsEvaluationSummary = {
  project_id: "p1",
  count: 0,
  average_score: "0.00",
  distribution: {},
};

const envelope = <T,>(data: T): api.ApiEnvelope<T> => ({ data });

function setDefaults() {
  vi.clearAllMocks();
  vi.mocked(api.listProjects).mockResolvedValue(envelope([project, secondProject]));
  vi.mocked(api.getLogisticsOverview).mockResolvedValue(envelope(overview));
  vi.mocked(api.listLogisticsResources).mockResolvedValue(envelope([resource]));
  vi.mocked(api.listLogisticsFacilities).mockResolvedValue(envelope([facility]));
  vi.mocked(api.listLogisticsServiceRequests).mockResolvedValue(envelope([request, draftRequest]));
  vi.mocked(api.listLogisticsTasks).mockResolvedValue(envelope([task]));
  vi.mocked(api.listLogisticsMaintenances).mockResolvedValue(envelope([maintenance]));
  vi.mocked(api.listLogisticsInspections).mockResolvedValue(envelope([inspection]));
  vi.mocked(api.listLogisticsExpenses).mockResolvedValue(envelope([expense]));
  vi.mocked(api.getLogisticsExpenseSummary).mockResolvedValue(envelope(expenseSummary));
  vi.mocked(api.listLogisticsEvaluations).mockResolvedValue(envelope([]));
  vi.mocked(api.getLogisticsEvaluationSummary).mockResolvedValue(envelope(evaluationSummary));

  vi.mocked(api.createLogisticsResource).mockResolvedValue(resource);
  vi.mocked(api.disableLogisticsResource).mockResolvedValue({ ...resource, status: "disabled" });
  vi.mocked(api.createLogisticsFacility).mockResolvedValue(facility);
  vi.mocked(api.changeLogisticsFacilityStatus).mockResolvedValue({ ...facility, status: "disabled" });
  vi.mocked(api.createLogisticsServiceRequest).mockResolvedValue(draftRequest);
  vi.mocked(api.submitLogisticsServiceRequest).mockResolvedValue({ ...draftRequest, status: "submitted" });
  vi.mocked(api.withdrawLogisticsServiceRequest).mockResolvedValue({ ...request, status: "withdrawn" });
  vi.mocked(api.createLogisticsTask).mockResolvedValue(task);
  vi.mocked(api.startLogisticsTask).mockResolvedValue({ ...task, status: "processing" });
  vi.mocked(api.completeLogisticsTask).mockResolvedValue({ ...task, status: "pending_acceptance" });
  vi.mocked(api.acceptLogisticsTask).mockResolvedValue({ ...task, status: "completed" });
  vi.mocked(api.returnLogisticsTask).mockResolvedValue({ ...task, status: "pending" });
  vi.mocked(api.cancelLogisticsTask).mockResolvedValue({ ...task, status: "cancelled" });
  vi.mocked(api.createLogisticsMaintenance).mockResolvedValue(maintenance);
  vi.mocked(api.dispatchLogisticsMaintenance).mockResolvedValue({ ...maintenance, assignee: "周师傅" });
  vi.mocked(api.startLogisticsMaintenance).mockResolvedValue({ ...maintenance, status: "processing" });
  vi.mocked(api.completeLogisticsMaintenance).mockResolvedValue({
    ...maintenance,
    status: "completed",
  });
  vi.mocked(api.acceptLogisticsMaintenance).mockResolvedValue({ ...maintenance, status: "accepted" });
  vi.mocked(api.createLogisticsInspection).mockResolvedValue(inspection);
  vi.mocked(api.scheduleLogisticsInspection).mockResolvedValue(inspection);
  vi.mocked(api.completeLogisticsInspection).mockResolvedValue({ ...inspection, status: "completed" });
  vi.mocked(api.createLogisticsExpense).mockResolvedValue(expense);
  vi.mocked(api.confirmLogisticsExpense).mockResolvedValue({ ...expense, status: "confirmed" });
  vi.mocked(api.createLogisticsEvaluation).mockResolvedValue({
    id: "v1",
    project_id: "p1",
    code: "EVL-20261201-0001",
    task_id: "t1",
    evaluator: "张三",
    score: 5,
    content: "及时",
    evaluated_at: timestamp,
    created_at: timestamp,
    updated_at: timestamp,
  });
}

function section(name: string) {
  return screen.getByRole("region", { name });
}

function rowWith(sectionName: string, text: string) {
  const row = within(section(sectionName)).getByText(text).closest("tr");
  expect(row).not.toBeNull();
  return row as HTMLElement;
}

function openTab(name: string) {
  fireEvent.click(screen.getByRole("tab", { name }));
}

function confirmAction(name: string) {
  const dialog = screen.getByTestId("confirm-dialog");
  fireEvent.click(within(dialog).getByRole("button", { name }));
}

async function renderLoaded() {
  render(<LogisticsWorkspace />);
  await waitFor(() => expect(screen.getAllByRole("tab")).toHaveLength(10));
  await waitFor(() => expect(within(section("后勤总览")).getByText("维修单总数")).toBeTruthy());
}

describe("LogisticsWorkspace", () => {
  beforeEach(() => {
    setDefaults();
  });

  it("加载真实接口数据并支持十个分区切换", async () => {
    await renderLoaded();

    expect(api.listProjects).toHaveBeenCalledWith({ page: 1, limit: 100 });
    expect(api.getLogisticsOverview).toHaveBeenCalledWith("p1");
    expect(api.listLogisticsExpenses).toHaveBeenCalledWith("p1");
    expect(screen.getByText(/服务进程内存中，服务重启后丢失/)).toBeTruthy();

    openTab("后勤资源档案");
    await waitFor(() =>
      expect(within(section("后勤资源档案")).getByText("项目部通勤班车")).toBeTruthy(),
    );

    openTab("临建设施");
    await waitFor(() =>
      expect(within(section("临建设施")).getByText("1 号生活区板房")).toBeTruthy(),
    );

    openTab("服务申请");
    await waitFor(() =>
      expect(within(section("服务申请")).getByText("SRQ-20261201-0002")).toBeTruthy(),
    );

    openTab("任务派发");
    await waitFor(() =>
      expect(within(section("任务派发")).getByText("LST-20261201-0001")).toBeTruthy(),
    );

    openTab("维修维护");
    await waitFor(() =>
      expect(within(section("维修维护")).getByText("MNT-20261201-0001")).toBeTruthy(),
    );

    openTab("巡检管理");
    await waitFor(() =>
      expect(within(section("巡检管理")).getByText("生活区安全巡检")).toBeTruthy(),
    );

    openTab("后勤费用");
    await waitFor(() =>
      expect(within(section("后勤费用")).getByText("EXP-20261201-0001")).toBeTruthy(),
    );

    openTab("服务评价");
    await waitFor(() =>
      expect(within(section("服务评价")).getByTestId("empty-state")).toBeTruthy(),
    );

    openTab("后勤统计");
    await waitFor(() => expect(within(section("后勤统计")).getByText("维修完成率")).toBeTruthy());
  });

  it("新增资源并提交后重新加载列表", async () => {
    await renderLoaded();
    openTab("后勤资源档案");

    fireEvent.click(screen.getByRole("button", { name: "新增后勤资源" }));
    fireEvent.change(await screen.findByLabelText(/^资源名称/), { target: { value: "发电机" } });
    fireEvent.click(screen.getByRole("button", { name: "保存资源" }));

    await waitFor(() => expect(api.createLogisticsResource).toHaveBeenCalledTimes(1));
    expect(vi.mocked(api.createLogisticsResource).mock.calls[0][1]).toMatchObject({
      name: "发电机",
    });
    await waitFor(() => expect(screen.getByText("后勤资源已创建")).toBeTruthy());
    await waitFor(() => expect(api.listLogisticsResources).toHaveBeenCalledTimes(2));
  });

  it("资源停用需要二次确认", async () => {
    await renderLoaded();
    openTab("后勤资源档案");

    const row = rowWith("后勤资源档案", "项目部通勤班车");
    fireEvent.click(within(row).getByRole("button", { name: "停用资源" }));
    confirmAction("停用资源");

    await waitFor(() => expect(api.disableLogisticsResource).toHaveBeenCalledWith("p1", "r1"));
    await waitFor(() => expect(screen.getByText("后勤资源已停用")).toBeTruthy());
  });

  it("服务申请草稿提交后不可再编辑", async () => {
    await renderLoaded();
    openTab("服务申请");

    const draftRow = rowWith("服务申请", "SRQ-20261201-0002");
    expect(within(draftRow).getByRole("button", { name: "编辑申请" })).toBeTruthy();
    fireEvent.click(within(draftRow).getByRole("button", { name: "提交申请" }));
    confirmAction("确认提交");

    await waitFor(() =>
      expect(api.submitLogisticsServiceRequest).toHaveBeenCalledWith("p1", "q2"),
    );
    await waitFor(() => expect(screen.getByText("服务申请已提交")).toBeTruthy());

    const submittedRow = rowWith("服务申请", "SRQ-20261201-0001");
    expect(within(submittedRow).queryByRole("button", { name: "编辑申请" })).toBeNull();
  });

  it("撤回申请必须填写原因", async () => {
    await renderLoaded();
    openTab("服务申请");

    const row = rowWith("服务申请", "SRQ-20261201-0001");
    fireEvent.click(within(row).getByRole("button", { name: "撤回申请" }));
    const dialog = screen.getByTestId("confirm-dialog");
    fireEvent.click(within(dialog).getByRole("button", { name: "确认撤回" }));
    expect(api.withdrawLogisticsServiceRequest).not.toHaveBeenCalled();

    fireEvent.change(await within(dialog).findByLabelText(/^撤回原因/), {
      target: { value: "需求取消" },
    });
    fireEvent.click(within(dialog).getByRole("button", { name: "确认撤回" }));

    await waitFor(() =>
      expect(api.withdrawLogisticsServiceRequest).toHaveBeenCalledWith("p1", "q1", "需求取消"),
    );
    await waitFor(() => expect(screen.getByText("服务申请已撤回")).toBeTruthy());
  });

  it("任务派发到已提交申请并完成接收、完工、验收流转", async () => {
    await renderLoaded();
    openTab("任务派发");

    fireEvent.click(screen.getByRole("button", { name: "派发后勤任务" }));
    const form = within(section("任务派发"));
    await waitFor(() => expect(form.getAllByLabelText(/^关联服务申请/).length).toBeGreaterThan(0));
    fireEvent.change(form.getAllByLabelText(/^关联服务申请/)[0], { target: { value: "q1" } });
    fireEvent.change(form.getAllByLabelText(/^责任人/)[0], { target: { value: "赵师傅" } });
    fireEvent.click(screen.getByRole("button", { name: "确认派发" }));

    await waitFor(() => expect(api.createLogisticsTask).toHaveBeenCalledTimes(1));
    expect(vi.mocked(api.createLogisticsTask).mock.calls[0][1]).toMatchObject({
      request_id: "q1",
      assignee: "赵师傅",
    });
    await waitFor(() => expect(screen.getByText("后勤任务已派发")).toBeTruthy());

    const row = rowWith("任务派发", "LST-20261201-0001");
    fireEvent.click(within(row).getByRole("button", { name: "接收处理" }));
    confirmAction("接收处理");
    await waitFor(() => expect(api.startLogisticsTask).toHaveBeenCalledWith("p1", "t1", { note: "" }));
    await waitFor(() => expect(screen.getByText("任务已接收并进入处理中")).toBeTruthy());
  });

  it("任务退回必须填写原因并回写流转记录", async () => {
    vi.mocked(api.listLogisticsTasks).mockResolvedValue(
      envelope([{ ...task, status: "pending_acceptance" }]),
    );
    await renderLoaded();
    openTab("任务派发");

    const row = rowWith("任务派发", "LST-20261201-0001");
    fireEvent.click(within(row).getByRole("button", { name: "退回处理" }));
    const dialog = screen.getByTestId("confirm-dialog");
    fireEvent.change(await within(dialog).findByLabelText(/^原因（必填）/), {
      target: { value: "餐食温度不达标" },
    });
    fireEvent.click(within(dialog).getByRole("button", { name: "退回处理" }));

    await waitFor(() =>
      expect(api.returnLogisticsTask).toHaveBeenCalledWith("p1", "t1", {
        reason: "餐食温度不达标",
      }),
    );
    await waitFor(() => expect(screen.getByText("任务已退回处理")).toBeTruthy());
  });

  it("已完成任务不再显示任何流转按钮", async () => {
    vi.mocked(api.listLogisticsTasks).mockResolvedValue(
      envelope([{ ...task, status: "completed" }]),
    );
    await renderLoaded();
    openTab("任务派发");

    const row = rowWith("任务派发", "LST-20261201-0001");
    expect(within(row).getByRole("button", { name: "任务详情" })).toBeTruthy();
    expect(within(row).queryByRole("button", { name: "接收处理" })).toBeNull();
    expect(within(row).queryByRole("button", { name: "验收通过" })).toBeNull();
  });

  it("同一设施存在进行中维修时展示后端冲突提示", async () => {
    await renderLoaded();
    openTab("维修维护");

    fireEvent.click(screen.getByRole("button", { name: "新建维修单" }));
    const form = within(section("维修维护"));
    await waitFor(() => expect(form.getAllByLabelText(/^维修设施/).length).toBeGreaterThan(0));
    fireEvent.change(form.getAllByLabelText(/^维修设施/)[0], { target: { value: "f1" } });
    fireEvent.change(form.getAllByLabelText(/^故障描述/)[0], { target: { value: "水管漏水" } });
    vi.mocked(api.createLogisticsMaintenance).mockRejectedValueOnce(
      new api.ApiClientError(409, "CONFLICT", "该设施存在进行中的维修单"),
    );
    fireEvent.click(screen.getByRole("button", { name: "创建维修单" }));

    await waitFor(() =>
      expect(screen.getByText(/操作失败：.*该设施存在进行中的维修单/)).toBeTruthy(),
    );
  });

  it("费用金额按两位小数提交并支持确认", async () => {
    await renderLoaded();
    openTab("后勤费用");

    fireEvent.click(screen.getByRole("button", { name: "新增费用草稿" }));
    fireEvent.change(await screen.findByLabelText(/^费用金额/), { target: { value: "1234.567" } });
    fireEvent.click(screen.getByRole("button", { name: "保存费用草稿" }));
    await waitFor(() => expect(screen.getAllByText(/最多两位小数/).length).toBeGreaterThan(0));
    expect(screen.getByText("金额需为数字，最多两位小数")).toBeTruthy();
    expect(api.createLogisticsExpense).not.toHaveBeenCalled();

    fireEvent.change(await screen.findByLabelText(/^费用金额/), { target: { value: "1234.56" } });
    fireEvent.click(screen.getByRole("button", { name: "保存费用草稿" }));
    await waitFor(() => expect(api.createLogisticsExpense).toHaveBeenCalledTimes(1));

    const row = rowWith("后勤费用", "EXP-20261201-0001");
    fireEvent.click(within(row).getByRole("button", { name: "确认费用" }));
    confirmAction("确认费用");
    await waitFor(() => expect(api.confirmLogisticsExpense).toHaveBeenCalledWith("p1", "e1"));
    await waitFor(() => expect(screen.getByText("后勤费用已确认")).toBeTruthy());
  });

  it("未完成任务不可评价，仅已完成任务可提交评价", async () => {
    await renderLoaded();
    openTab("服务评价");

    const trigger = screen.getByRole("button", { name: "提交服务评价" }) as HTMLButtonElement;
    expect(trigger.disabled).toBe(true);
    expect(screen.getByText("暂无可评价的已完成任务")).toBeTruthy();

    vi.mocked(api.listLogisticsTasks).mockResolvedValue(
      envelope([{ ...task, status: "completed" }]),
    );
    fireEvent.click(screen.getByRole("button", { name: "刷新后勤数据" }));
    await waitFor(() =>
      expect((screen.getByRole("button", { name: "提交服务评价" }) as HTMLButtonElement).disabled).toBe(
        false,
      ),
    );

    fireEvent.click(screen.getByRole("button", { name: "提交服务评价" }));
    fireEvent.change(await screen.findByLabelText(/^评价任务/), { target: { value: "t1" } });
    fireEvent.click(screen.getByRole("button", { name: "提交评价" }));
    confirmAction("提交评价");
    await waitFor(() => expect(api.createLogisticsEvaluation).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(screen.getByText("服务评价已提交")).toBeTruthy());
  });

  it("切换项目会清空旧数据并按新项目重新加载", async () => {
    await renderLoaded();
    openTab("后勤资源档案");
    await waitFor(() =>
      expect(within(section("后勤资源档案")).getByText("项目部通勤班车")).toBeTruthy(),
    );

    vi.mocked(api.listLogisticsResources).mockResolvedValue(envelope([]));
    fireEvent.change(await screen.findByLabelText(/^选择项目/), { target: { value: "p2" } });

    await waitFor(() => expect(api.listLogisticsResources).toHaveBeenCalledWith("p2"));
    expect(api.listLogisticsTasks).toHaveBeenCalledWith("p2");
    expect(api.getLogisticsOverview).toHaveBeenCalledWith("p2");
    await waitFor(() => expect(screen.getByRole("tab", { name: "后勤总览" }).getAttribute("aria-selected")).toBe("true"));
    await waitFor(() => expect(api.listLogisticsResources).toHaveBeenCalledWith("p1"));
    expect(
      vi.mocked(api.listLogisticsResources).mock.calls.filter((call) => call[0] === "p2"),
    ).toHaveLength(1);
  });

  it("加载失败展示错误提示并可重试", async () => {
    vi.mocked(api.listLogisticsResources).mockRejectedValueOnce(
      new api.ApiClientError(500, "INTERNAL_ERROR", "服务端失败"),
    );
    render(<LogisticsWorkspace />);

    await waitFor(() =>
      expect(screen.getByText(/后勤数据加载失败/)).toBeTruthy(),
    );
    expect(screen.getByRole("button", { name: "重试" })).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "重试" }));
    await waitFor(() => expect(screen.getAllByRole("tab")).toHaveLength(10));
    await waitFor(() => expect(within(section("后勤总览")).getByText("维修单总数")).toBeTruthy());
  });

  it("提交中禁止重复提交", async () => {
    await renderLoaded();
    openTab("后勤资源档案");

    let release: (value: api.LogisticsResource) => void = () => undefined;
    vi.mocked(api.createLogisticsResource).mockImplementation(
      () => new Promise((resolve) => {
        release = resolve;
      }),
    );

    fireEvent.click(screen.getByRole("button", { name: "新增后勤资源" }));
    fireEvent.change(await screen.findByLabelText(/^资源名称/), { target: { value: "发电机" } });
    const submit = screen.getByRole("button", { name: "保存资源" });
    fireEvent.click(submit);
    fireEvent.click(submit);

    await waitFor(() => expect(api.createLogisticsResource).toHaveBeenCalledTimes(1));
    release(resource);
    await waitFor(() => expect(screen.getByText("后勤资源已创建")).toBeTruthy());
  });

  it("没有项目时给出空提示", async () => {
    vi.mocked(api.listProjects).mockResolvedValue(envelope([]));
    render(<LogisticsWorkspace />);

    await waitFor(() => expect(screen.getByText(/暂无项目/)).toBeTruthy());
    expect(screen.queryAllByRole("tab")).toHaveLength(0);
    expect(api.getLogisticsOverview).not.toHaveBeenCalled();
  });
});
