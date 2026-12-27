import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import ScheduleWorkspace from "@/app/(app)/schedule/schedule-workspace";

const apiMocks = vi.hoisted(() => ({
  listProjects: vi.fn(),
  getScheduleOverview: vi.fn(),
  getScheduleStatistics: vi.fn(),
  listScheduleWarnings: vi.fn(),
  listScheduleEvents: vi.fn(),
  listSchedulePlans: vi.fn(),
  createSchedulePlan: vi.fn(),
  schedulePlanAction: vi.fn(),
  listScheduleTasks: vi.fn(),
  createScheduleTask: vi.fn(),
  listScheduleRelations: vi.fn(),
  createScheduleRelation: vi.fn(),
  deleteScheduleRelation: vi.fn(),
  listScheduleMilestones: vi.fn(),
  createScheduleMilestone: vi.fn(),
  completeScheduleMilestone: vi.fn(),
  listScheduleBaselines: vi.fn(),
  createScheduleBaseline: vi.fn(),
  compareScheduleBaselineCurrent: vi.fn(),
  compareScheduleBaselineVersions: vi.fn(),
  calculateScheduleCpm: vi.fn(),
  getScheduleCpm: vi.fn(),
  getScheduleVariance: vi.fn(),
  getScheduleExecutionDeviation: vi.fn(),
  getScheduleTaskExecutionEvidence: vi.fn(),
  getSchedulePlanWarnings: vi.fn(),
  listScheduleChanges: vi.fn(),
  createScheduleChange: vi.fn(),
  reviewScheduleChange: vi.fn(),
  executeScheduleChange: vi.fn(),
  getScheduleChangeImpact: vi.fn(),
  listSchedulePlanVersions: vi.fn(),
  copySchedulePlan: vi.fn(),
  updateSchedulePlan: vi.fn(),
  getSchedulePlan: vi.fn(),
  updateScheduleTask: vi.fn(),
  deleteScheduleTask: vi.fn(),
  updateScheduleRelation: vi.fn(),
  updateScheduleMilestone: vi.fn(),
}));

vi.mock("@/lib/api-client", () => ({ ...apiMocks }));

const NOTICE = "InMemory 演示存储：施工计划数据仅保存在进程内存中，服务重启后丢失";

const projectP1 = {
  id: "p1",
  code: "PRJ-001",
  name: "示例项目",
  status: "active",
  start_date: null,
  end_date: null,
  description: null,
};
const projectP2 = {
  id: "p2",
  code: "PRJ-002",
  name: "第二个项目",
  status: "active",
  start_date: null,
  end_date: null,
  description: null,
};

const plan1 = {
  id: "plan-1",
  project_id: "p1",
  root_plan_id: "plan-1",
  code: "PLAN-1",
  name: "主体施工计划",
  plan_type: "master",
  version: 2,
  start_date: "2026-01-01",
  end_date: "2026-02-01",
  compiler: "计划工程师",
  compiled_date: "2026-01-01",
  description: "专项测试",
  status: "published",
  predecessor_plan_id: null,
  task_count: 2,
  milestone_count: 1,
  critical_duration: 8,
  current_variance: 3.5,
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-05T00:00:00Z",
};
const plan2 = {
  ...plan1,
  id: "plan-2",
  project_id: "p2",
  code: "PLAN-2",
  name: "第二项目施工计划",
  status: "archived",
};

const draftPlan = {
  ...plan1,
  id: "plan-draft",
  code: "PLAN-D",
  name: "草稿施工计划",
  status: "draft",
};

const statistics = {
  project_id: "p1",
  plan_count: 1,
  published_plan_count: 1,
  task_count: 2,
  completed_task_count: 1,
  in_progress_task_count: 1,
  overdue_task_count: 1,
  critical_task_count: 1,
  critical_overdue_task_count: 1,
  milestone_total: 1,
  milestone_completed: 1,
  milestone_completion_rate: 100,
  overall_variance: 3.5,
  forecast_finish_date: "2026-02-04",
  risk_level: "high",
  generated_at: "2026-01-10T00:00:00Z",
};

const tasks = [
  {
    id: "task-a",
    project_id: "p1",
    plan_id: "plan-1",
    code: "A",
    wbs_task_id: "wbs-a",
    wbs_task_code: "WBS-A",
    wbs_task_name: "WBS 任务 A",
    name: "基础施工",
    parent_id: null,
    start_date: "2026-01-01",
    end_date: "2026-01-04",
    duration_days: 4,
    actual_start: "2026-01-01",
    actual_end: null,
    planned_percent: 50,
    actual_percent: 40,
    status: "in_progress",
    is_milestone: false,
    is_critical: true,
    responsible_unit: "一公司",
    note: null,
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-05T00:00:00Z",
  },
  {
    id: "task-b",
    project_id: "p1",
    plan_id: "plan-1",
    code: "B",
    wbs_task_id: "wbs-b",
    wbs_task_code: "WBS-B",
    wbs_task_name: "WBS 任务 B",
    name: "主体封顶",
    parent_id: null,
    start_date: "2026-01-05",
    end_date: "2026-01-08",
    duration_days: 4,
    actual_start: null,
    actual_end: null,
    planned_percent: 0,
    actual_percent: 0,
    status: "not_started",
    is_milestone: false,
    is_critical: true,
    responsible_unit: "二公司",
    note: null,
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-05T00:00:00Z",
  },
];

const cpm = {
  plan_id: "plan-1",
  project_id: "p1",
  version: 1,
  calculated_at: "2026-01-10T00:00:00Z",
  input_digest: "digest-cpm-123456",
  total_duration_days: 8,
  project_start: "2026-01-01",
  project_finish: "2026-01-08",
  critical_tasks: ["task-a", "task-b"],
  critical_paths: [["A", "B"]],
  tasks: [
    {
      task_id: "task-a",
      code: "A",
      name: "基础施工",
      duration_days: 4,
      es: 0,
      ef: 4,
      ls: 0,
      lf: 4,
      total_float: 0,
      free_float: 0,
      is_critical: true,
      start_date: "2026-01-01",
      end_date: "2026-01-04",
    },
    {
      task_id: "task-b",
      code: "B",
      name: "主体封顶",
      duration_days: 4,
      es: 4,
      ef: 8,
      ls: 4,
      lf: 8,
      total_float: 0,
      free_float: 0,
      is_critical: true,
      start_date: "2026-01-05",
      end_date: "2026-01-08",
    },
  ],
  unsupported_relations: [],
  algorithm: "forward/backward pass",
};

const variance = {
  plan_id: "plan-1",
  project_id: "p1",
  as_of: "2026-01-10",
  planned_percent: 50,
  actual_percent: 40,
  progress_variance: -10,
  planned_finish_date: "2026-01-08",
  forecast_finish_date: "2026-01-11",
  finish_variance_days: 3,
  overdue_task_ids: ["task-a"],
  due_7_days_task_ids: ["task-b"],
  due_30_days_task_ids: [],
  critical_delay_task_ids: ["task-a"],
  tasks: [
    {
      task_id: "task-a",
      code: "A",
      name: "基础施工",
      planned_start_date: "2026-01-01",
      planned_end_date: "2026-01-04",
      actual_start_date: "2026-01-01",
      actual_end_date: null,
      planned_percent: 50,
      actual_percent: 40,
      progress_variance: -10,
      start_variance_days: 0,
      finish_variance_days: 3,
      total_float: 0,
      is_critical: true,
      is_overdue: true,
      risk_reason: "关键任务延误",
      forecast_end_date: "2026-01-07",
    },
  ],
  milestones: [
    {
      milestone_id: "ms-1",
      name: "基础验收",
      planned_date: "2026-01-04",
      actual_date: null,
      variance_days: 2,
      is_overdue: true,
      importance: "high",
      responsible_unit: "一公司",
    },
  ],
};

const relations = [
  {
    id: "rel-1",
    project_id: "p1",
    plan_id: "plan-1",
    predecessor_id: "task-a",
    successor_id: "task-b",
    relation_type: "FS",
    lag_days: 2,
    lead_days: 0,
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
    reason: "施工顺序",
  },
];

const milestones = [
  {
    id: "ms-1",
    project_id: "p1",
    plan_id: "plan-1",
    code: "MS-1",
    name: "基础验收",
    task_id: "task-a",
    planned_date: "2026-01-04",
    actual_date: null,
    milestone_type: "inspection",
    importance: "high",
    responsible_unit: "一公司",
    note: null,
    is_completed: false,
    variance_days: null,
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
  },
];

const baseline = {
  id: "baseline-1",
  project_id: "p1",
  plan_id: "plan-1",
  root_plan_id: "plan-1",
  version: 1,
  name: "批准基准",
  effective_date: "2026-01-01",
  description: null,
  created_at: "2026-01-01T00:00:00Z",
  operator: "计划工程师",
  task_count: 2,
  duration_days: 8,
  digest: "digest-baseline-123456",
  tasks: [],
  relations: [],
  milestones: [],
};

const changes = [
  {
    id: "change-1",
    project_id: "p1",
    plan_id: "plan-1",
    code: "CHG-1",
    task_id: "task-a",
    before_start_date: "2026-01-01",
    before_end_date: "2026-01-04",
    before_duration_days: 4,
    after_start_date: "2026-01-02",
    after_end_date: "2026-01-05",
    after_duration_days: 4,
    reason: "雨季影响",
    impact_analysis: "关键任务延误 1 天",
    applied_at: "2026-01-06T00:00:00Z",
    status: "pending",
    reviewer: null,
    opinion: null,
    reviewed_at: null,
    executed_at: null,
    new_plan_id: null,
    cpm_before_digest: "digest-cpm-123456",
    cpm_after_digest: null,
    result: null,
  },
];

const warnings = [
  {
    code: "OVERDUE_TASK",
    level: "high",
    target_type: "task",
    target_id: "task-a",
    target_name: "基础施工",
    plan_id: "plan-1",
    detail: "关键任务已逾期 3 天",
    due_date: "2026-01-07",
  },
];

const events = [
  {
    seq: 1,
    project_id: "p1",
    entity_type: "plan",
    entity_id: "plan-1",
    action: "publish",
    from_status: "approved",
    to_status: "published",
    actor: "计划工程师",
    reason: null,
    at: "2026-01-05T00:00:00Z",
  },
];

const diff = {
  project_id: "p1",
  plan_id: "plan-1",
  from_version_id: "baseline-1",
  from_version_name: "批准基准",
  to_version_id: "current",
  to_version_name: "当前计划",
  changes: [
    { task_id: "task-a", code: "A", name: "基础施工", field: "end_date", before: "2026-01-04", after: "2026-01-07" },
  ],
};

function envelope<T>(data: T) {
  return { data, notice: NOTICE };
}

function pageInfo(overrides: Record<string, unknown> = {}) {
  return {
    page: 1,
    limit: 20,
    total: 1,
    total_pages: 2,
    has_more: true,
    has_prev: false,
    cursor: null,
    next_cursor: "cursor-2",
    ...overrides,
  };
}

function listed<T>(data: T[], page = pageInfo()) {
  return { ...envelope(data), page };
}

const deviationTasks = [
  {
    plan_id: "plan-1",
    task_id: "task-late",
    wbs_task_id: "wbs-1",
    wbs_task_code: "3.1",
    wbs_task_name: "主体结构",
    code: "T-LATE",
    name: "关键线路滞后任务",
    planned_start_date: "2026-01-01",
    planned_end_date: "2026-01-05",
    actual_start_date: "2026-01-02",
    actual_end_date: null,
    planned_percent: 100,
    actual_percent: 40,
    progress_variance: -60,
    status: "in_progress",
    is_critical: true,
    is_lagged: true,
    is_critical_delay: true,
    deviation_types: ["overdue_unfinished", "progress_behind", "critical_delay"],
    max_lag_days: 6,
    lag_days_by_type: { overdue_unfinished: 6, progress_behind: 0, critical_delay: 6 },
    is_data_insufficient: false,
    data_insufficient_reasons: [],
    basis: ["未完成，基准日期 2026-01-11 晚于计划完成日期 2026-01-05", "关键线路任务存在滞后事实"],
  },
  {
    plan_id: "plan-1",
    task_id: "task-lack",
    wbs_task_id: "wbs-2",
    wbs_task_code: "3.2",
    wbs_task_name: "装饰装修",
    code: "T-LACK",
    name: "缺少实际完成日期任务",
    planned_start_date: "2026-01-01",
    planned_end_date: "2026-01-03",
    actual_start_date: null,
    actual_end_date: null,
    planned_percent: 100,
    actual_percent: 100,
    progress_variance: 0,
    status: "completed",
    is_critical: false,
    is_lagged: false,
    is_critical_delay: false,
    deviation_types: [],
    max_lag_days: null,
    lag_days_by_type: {},
    is_data_insufficient: true,
    data_insufficient_reasons: ["缺少实际完成日期，无法判定逾期完成"],
    basis: [],
  },
];

function executionDeviation(
  projectId: string,
  planId: string,
  override: Record<string, unknown> | null,
) {
  const tasks = override ? (override.tasks as typeof deviationTasks) : deviationTasks;
  return {
    project_id: projectId,
    plan_id: planId,
    plan_code: "PLAN-1",
    plan_name: "主体施工计划",
    plan_status: "published",
    as_of: "2026-01-11",
    applicable: true,
    not_applicable_reason: null,
    summary: {
      task_count: tasks.length,
      not_started_task_count: 0,
      normal_task_count: 0,
      lagged_task_count: 1,
      overdue_unfinished_task_count: 1,
      late_completion_task_count: 0,
      critical_delay_task_count: 1,
      data_insufficient_task_count: 1,
      start_delay_task_count: 0,
      progress_behind_task_count: 1,
      planned_percent: 100,
      actual_percent: 70,
      progress_variance: -30,
      as_of: "2026-01-11",
      detail_rule: "以后端判定为准",
    },
    deviation_counts: {
      start_delay: 0,
      overdue_unfinished: 1,
      progress_behind: 1,
      late_completion: 0,
      critical_delay: 1,
    },
    tasks,
    detail_rule: "以后端判定为准",
    ...(override ?? {}),
  };
}

const secondDeviation = {
  plan_name: "第二项目施工计划",
  plan_code: "PLAN-2",
  tasks: [
    {
      ...deviationTasks[0],
      plan_id: "plan-2",
      task_id: "task-second",
      code: "T-SECOND",
      name: "第二项目偏差任务",
    },
  ],
};

function progressRecord(index: number, override: Record<string, unknown> = {}) {
  return {
    record_id: `pr-${index}`,
    wbs_task_id: "wbs-1",
    wbs_task_code: "3.1",
    changed_at: `2026-01-${String(10 + index).padStart(2, "0")}T09:00:00`,
    before_percent: index * 10,
    after_percent: (index + 1) * 10,
    before_status: "not_started",
    after_status: "in_progress",
    before_actual_start: null,
    after_actual_start: "2026-01-02",
    before_actual_end: null,
    after_actual_end: null,
    note: `第 ${index} 次填报`,
    site_log_ids: [],
    site_logs: [],
    change_record_ids: [],
    change_records: [],
    visit_record_ids: [],
    visit_records: [],
    ...override,
  };
}

function executionEvidence(
  projectId: string,
  planId: string,
  taskId: string,
  override: Record<string, unknown> | null = null,
) {
  const logs =
    (override?.logs as Record<string, unknown>[] | undefined) ??
    [
      {
        log_id: "sl-1",
        log_no: "LOG-0001",
        log_date: "2026-01-03",
        weekday: "星期六",
        title: "基础垫层浇筑日志",
        overview: "完成垫层浇筑 120 平方米",
        status: "draft",
        weather: "多云",
        construction_location: "A区一层",
        construction_team: "土建一班",
        recorder: "现场记录员",
      },
    ];
  const progressRecords =
    (override?.progress_records as Record<string, unknown>[] | undefined) ??
    [progressRecord(1), progressRecord(0)];
  const testingPlans =
    (override?.testing_plans as
      | { samples: { orders: { reports: unknown[] }[]; reports: unknown[] }[] }[]
      | undefined) ?? [];
  return {
    project_id: projectId,
    plan_id: planId,
    plan_code: "PLAN-1",
    plan_name: "主体施工计划",
    plan_status: "published",
    task_id: taskId,
    task_code: "T-LATE",
    task_name: "逾期关键任务",
    task_status: "in_progress",
    wbs_task_id: "wbs-1",
    wbs_task_code: "3.1",
    wbs_task_name: "主体结构",
    log_count: logs.length,
    has_logs: logs.length > 0,
    logs,
    traceability:
      logs.length > 0
        ? "施工日志按关联 WBS 任务匹配，仅作现场记录证据，不代表任务已开工或已完成"
        : "未找到关联 WBS 任务的施工日志；施工日志仅作现场记录证据，不代表任务已开工或已完成",
    detail_rule: "日志数量不作为完成率依据",
    progress_record_count: progressRecords.length,
    progress_records: progressRecords,
    progress_traceability:
      progressRecords.length > 0
        ? "进度填报历史按关联 WBS 任务匹配，仅作填报追溯，不覆盖计划任务实际进度"
        : "关联 WBS 任务 3.1 暂无进度填报历史；进度历史仅作填报追溯，不代表计划任务的实际进度",
    testing_plan_count: testingPlans.length,
    testing_sample_count: testingPlans.reduce(
      (total, plan) => total + plan.samples.length,
      0,
    ),
    testing_order_count: testingPlans.reduce(
      (total, plan) =>
        total + plan.samples.reduce((inner, sample) => inner + sample.orders.length, 0),
      0,
    ),
    testing_report_count: testingPlans.reduce(
      (total, plan) =>
        total +
        plan.samples.reduce(
          (inner, sample) =>
            inner +
            sample.reports.length +
            sample.orders.reduce((deep, order) => deep + order.reports.length, 0),
          0,
        ),
      0,
    ),
    testing_plans: testingPlans,
    testing_traceability: testingPlans.length
      ? "工程试验检测按 WBS 任务显式关联匹配；检测报告结论仅作原始记录展示，不等同于项目正式验收结论"
      : "未找到关联 WBS 任务 3.1 的工程试验检测计划；检测报告仅作试验检测证据，不等同于项目正式验收结论",
    material_site_log_count: 0,
    material_usage_count: 0,
    material_movement_count: 0,
    material_allocation_count: 0,
    material_reversal_count: 0,
    material_registered_usage_quantity: "0",
    material_issued_quantity: "0",
    material_verified_source_quantity: "0",
    material_allocated_quantity: "0",
    material_reversed_quantity: "0",
    material_remaining_effective_quantity: "0",
    material_untraceable_quantity: "0",
    material_unverifiable_amount_quantity: "0",
    material_logs: [],
    material_allocations: [],
    material_traceability:
      "未找到关联 WBS 任务 3.1 的材料实际消耗归集记录；材料消耗数量不作为工程量或完成率依据",
    equipment_log_count: 0,
    equipment_record_count: 0,
    equipment_count: 0,
    equipment_linked_profile_count: 0,
    equipment_unlinked_profile_count: 0,
    equipment_unavailable_profile_count: 0,
    equipment_total_machine_shift: "0",
    equipment_total_usage_hours: "0",
    equipment_records: [],
    equipment_traceability:
      "未找到关联 WBS 任务 3.1 的设备投入记录；设备投入台班与时长不作为工程量或完成率依据",
    labor_log_count: 0,
    labor_record_count: 0,
    labor_company_count: 0,
    labor_team_count: 0,
    labor_trade_count: 0,
    labor_total_attendance_count: 0,
    labor_total_working_count: 0,
    labor_total_absence_count: 0,
    labor_linked_company_count: 0,
    labor_unlinked_company_count: 0,
    labor_unavailable_company_count: 0,
    labor_linked_team_count: 0,
    labor_unlinked_team_count: 0,
    labor_unavailable_team_count: 0,
    labor_records: [],
    labor_traceability:
      "未找到关联 WBS 任务 3.1 的劳务投入记录；施工日志人数不作为正式考勤或工资结算依据",
    safety_inspection_count: 0,
    safety_unqualified_inspection_count: 0,
    safety_issue_count: 0,
    safety_closed_issue_count: 0,
    safety_open_issue_count: 0,
    safety_rectification_count: 0,
    safety_submitted_rectification_count: 0,
    safety_passed_rectification_count: 0,
    safety_review_count: 0,
    safety_passed_review_count: 0,
    safety_inspections: [],
    safety_issues: [],
    safety_traceability:
      "未找到关联 WBS 任务 3.1 的安全检查与安全隐患记录；缺少记录不代表该任务安全合格",
    subcontract_measurement_count: 0,
    subcontract_confirmed_measurement_count: 0,
    subcontract_pending_measurement_count: 0,
    subcontract_returned_measurement_count: 0,
    subcontract_rejected_measurement_count: 0,
    subcontract_voided_measurement_count: 0,
    subcontract_correction_count: 0,
    subcontract_measurements: [],
    subcontract_traceability:
      "未找到关联 WBS 任务 3.1 的分包计量记录；缺少计量记录不代表该任务没有分包履约",
    ...(override ?? {}),
  };
}

async function renderWorkspace() {
  render(<ScheduleWorkspace />);  await waitFor(() => expect(apiMocks.listSchedulePlans).toHaveBeenCalled());
  await waitFor(() => expect(screen.getByRole("tabpanel")).toHaveAttribute("data-ready", "true"));
}

function openTab(name: string) {
  fireEvent.click(screen.getByRole("tab", { name }));
  return screen.getByRole("tabpanel");
}

beforeEach(() => {
  apiMocks.listProjects.mockResolvedValue(envelope([projectP1, projectP2]));
  apiMocks.getScheduleOverview.mockImplementation(async (projectId: string) =>
    envelope({ project_id: projectId, statistics, plans: [plan1] }),
  );
  apiMocks.getScheduleStatistics.mockResolvedValue(envelope(statistics));
  apiMocks.listScheduleWarnings.mockResolvedValue(envelope(warnings));
  apiMocks.listScheduleEvents.mockResolvedValue(envelope(events));
  apiMocks.listSchedulePlans.mockImplementation(async (projectId: string) =>
    listed([projectId === "p2" ? plan2 : plan1]),
  );
  apiMocks.createSchedulePlan.mockResolvedValue(plan1);
  apiMocks.schedulePlanAction.mockResolvedValue(plan1);
  apiMocks.listScheduleTasks.mockResolvedValue(listed(tasks));
  apiMocks.createScheduleTask.mockResolvedValue(tasks[0]);
  apiMocks.listScheduleRelations.mockResolvedValue(envelope(relations));
  apiMocks.createScheduleRelation.mockResolvedValue(relations[0]);
  apiMocks.deleteScheduleRelation.mockResolvedValue({ deleted: true });
  apiMocks.listScheduleMilestones.mockResolvedValue(envelope(milestones));
  apiMocks.createScheduleMilestone.mockResolvedValue(milestones[0]);
  apiMocks.completeScheduleMilestone.mockResolvedValue(milestones[0]);
  apiMocks.listScheduleBaselines.mockResolvedValue(envelope([baseline]));
  apiMocks.createScheduleBaseline.mockResolvedValue(baseline);
  apiMocks.compareScheduleBaselineCurrent.mockResolvedValue(envelope(diff));
  apiMocks.compareScheduleBaselineVersions.mockResolvedValue(envelope(diff));
  apiMocks.calculateScheduleCpm.mockResolvedValue(envelope(cpm));
  apiMocks.getScheduleCpm.mockResolvedValue(envelope(cpm));
  apiMocks.getScheduleVariance.mockResolvedValue(envelope(variance));
  apiMocks.getScheduleExecutionDeviation.mockImplementation(
    async (projectId: string, planId: string) =>
      envelope(
        executionDeviation(
          projectId,
          planId,
          projectId === "p2" ? secondDeviation : null,
        ),
      ),
  );
  apiMocks.getScheduleTaskExecutionEvidence.mockImplementation(
    async (projectId: string, planId: string, taskId: string) =>
      envelope(executionEvidence(projectId, planId, taskId)),
  );
  apiMocks.getSchedulePlanWarnings.mockResolvedValue(envelope(warnings));  apiMocks.listScheduleChanges.mockResolvedValue(envelope(changes));
  apiMocks.createScheduleChange.mockResolvedValue(changes[0]);
  apiMocks.reviewScheduleChange.mockResolvedValue(changes[0]);
  apiMocks.executeScheduleChange.mockResolvedValue(changes[0]);
  apiMocks.getScheduleChangeImpact.mockResolvedValue(envelope({ change: changes[0], before: cpm, after: cpm }));
  apiMocks.listSchedulePlanVersions.mockResolvedValue(envelope([plan1]));
  apiMocks.copySchedulePlan.mockResolvedValue(plan1);
  apiMocks.updateSchedulePlan.mockResolvedValue(plan1);
  apiMocks.getSchedulePlan.mockResolvedValue(envelope(plan1));
  apiMocks.updateScheduleTask.mockResolvedValue(tasks[0]);
  apiMocks.deleteScheduleTask.mockResolvedValue({ deleted: true });
  apiMocks.updateScheduleRelation.mockResolvedValue(relations[0]);
  apiMocks.updateScheduleMilestone.mockResolvedValue(milestones[0]);
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("施工计划与关键线路工作台", () => {
  it("渲染十三个分区与 InMemory 提示", async () => {
    await renderWorkspace();
    expect(screen.getAllByRole("tab")).toHaveLength(13);
    expect(screen.getByText(/InMemory 演示存储/)).toBeInTheDocument();
  });

  it("加载项目级总览与统计", async () => {
    await renderWorkspace();
    expect(screen.getByText("计划总数")).toBeInTheDocument();
    expect(screen.getAllByText("1").length).toBeGreaterThan(0);
    expect(screen.getByText("整体进度偏差")).toBeInTheDocument();
    expect(screen.getByText("3.5%")).toBeInTheDocument();
  });

  it("无计划时显示空状态", async () => {
    apiMocks.listSchedulePlans.mockResolvedValue(listed([]));
    render(<ScheduleWorkspace />);
    await waitFor(() => expect(apiMocks.listSchedulePlans).toHaveBeenCalled());
    const panel = openTab("计划列表");
    expect(await within(panel).findByText("暂无符合条件的施工计划")).toBeInTheDocument();
  });

  it("加载失败时显示重试并可恢复", async () => {
    apiMocks.getScheduleOverview.mockRejectedValueOnce(new Error("后端暂时不可用"));
    render(<ScheduleWorkspace />);
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(screen.getByText(/后端暂时不可用/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "重试" }));
    await waitFor(() => expect(screen.queryByRole("alert")).not.toBeInTheDocument());
    expect(apiMocks.getScheduleOverview).toHaveBeenCalledTimes(2);
  });

  it("切换项目时清空旧数据并重新加载计划", async () => {
    await renderWorkspace();
    fireEvent.change(screen.getByLabelText("选择计划项目"), { target: { value: "p2" } });
    await waitFor(() =>
      expect(apiMocks.getScheduleOverview).toHaveBeenCalledWith("p2"),
    );
    await waitFor(() =>
      expect(screen.queryByText("主体施工计划")).not.toBeInTheDocument(),
    );
    expect(screen.getByRole("option", { name: /第二项目施工计划/ })).toBeInTheDocument();
  });

  it("计划与任务支持搜索、筛选和分页", async () => {
    await renderWorkspace();
    let panel = openTab("计划列表");
    fireEvent.change(within(panel).getByLabelText("搜索施工计划"), { target: { value: "主体" } });
    await waitFor(() =>
      expect(apiMocks.listSchedulePlans).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({ search: "主体" }),
      ),
    );
    fireEvent.change(within(panel).getByLabelText("筛选计划状态"), { target: { value: "published" } });
    await waitFor(() =>
      expect(apiMocks.listSchedulePlans).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({ status: "published" }),
      ),
    );
    fireEvent.click(within(panel).getByRole("button", { name: "下一页" }));
    await waitFor(() =>
      expect(apiMocks.listSchedulePlans).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({ page: 2 }),
      ),
    );

    panel = openTab("计划任务");
    fireEvent.change(within(panel).getByLabelText("搜索计划任务"), { target: { value: "基础" } });
    await waitFor(() =>
      expect(apiMocks.listScheduleTasks).toHaveBeenCalledWith(
        "p1",
        "plan-1",
        expect.objectContaining({ search: "基础" }),
      ),
    );
    fireEvent.change(within(panel).getByLabelText("筛选任务状态"), { target: { value: "in_progress" } });
    await waitFor(() =>
      expect(apiMocks.listScheduleTasks).toHaveBeenCalledWith(
        "p1",
        "plan-1",
        expect.objectContaining({ status: "in_progress" }),
      ),
    );
    fireEvent.click(within(panel).getByRole("button", { name: "下一页" }));
    await waitFor(() =>
      expect(apiMocks.listScheduleTasks).toHaveBeenCalledWith(
        "p1",
        "plan-1",
        expect.objectContaining({ page: 2 }),
      ),
    );
  });

  it("选择计划状态后按 status 请求并更新列表", async () => {
    apiMocks.listSchedulePlans.mockImplementation(
      async (_projectId: string, filters: { status?: string } = {}) =>
        listed(filters.status === "draft" ? [draftPlan] : [plan1]),
    );
    await renderWorkspace();
    const panel = openTab("计划列表");
    expect(within(panel).getByText("主体施工计划")).toBeInTheDocument();

    fireEvent.change(within(panel).getByLabelText("筛选计划状态"), {
      target: { value: "draft" },
    });

    await waitFor(() =>
      expect(apiMocks.listSchedulePlans).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({ status: "draft" }),
      ),
    );
    expect(await within(panel).findByText("草稿施工计划")).toBeInTheDocument();
    expect(within(panel).queryByText("主体施工计划")).not.toBeInTheDocument();
  });

  it("创建计划时防重复提交，归档前需要确认", async () => {
    await renderWorkspace();
    const panel = openTab("计划列表");
    let resolveCreate: () => void = () => {};
    apiMocks.createSchedulePlan.mockImplementationOnce(
      () =>
        new Promise<void>((resolve) => {
          resolveCreate = resolve;
        }),
    );
    const form = panel.querySelector("form");
    expect(form).not.toBeNull();
    fireEvent.submit(form as HTMLFormElement);
    fireEvent.submit(form as HTMLFormElement);
    expect(apiMocks.createSchedulePlan).toHaveBeenCalledTimes(1);
    resolveCreate();
    await screen.findByText("计划创建成功");

    const confirmSpy = vi.spyOn(window, "confirm").mockReturnValue(false);
    fireEvent.click(within(panel).getAllByRole("button", { name: "归档" })[0]);
    expect(confirmSpy).toHaveBeenCalledWith("确认归档该计划？");
    expect(apiMocks.schedulePlanAction).not.toHaveBeenCalled();
    confirmSpy.mockReturnValue(true);
    fireEvent.click(within(panel).getAllByRole("button", { name: "归档" })[0]);
    await waitFor(() =>
      expect(apiMocks.schedulePlanAction).toHaveBeenCalledWith("p1", "plan-1", "archive"),
    );
  });

  it("任务表展示 ES/EF/LS/LF/TF 与 WBS 只读说明", async () => {
    await renderWorkspace();
    const panel = openTab("计划任务");
    expect(within(panel).getByText(/WBS 数据仅被读取用于存在性与项目归属校验/)).toBeInTheDocument();
    ["ES", "EF", "LS", "LF", "TF"].forEach((header) => {
      expect(within(panel).getByRole("columnheader", { name: header })).toBeInTheDocument();
    });
    ["0", "4", "8"].forEach((value) => {
      expect(within(panel).getAllByText(value).length).toBeGreaterThan(0);
    });
  });

  it("创建逻辑关系并展示可读关系链，删除需确认", async () => {
    await renderWorkspace();
    const panel = openTab("逻辑关系");
    const chain = within(panel)
      .getAllByText(/-FS-/)
      .map((node) => node.closest("span"))
      .find((node) => node?.textContent?.includes("A") && node.textContent.includes("B"));
    expect(chain?.textContent).toContain("A");
    expect(chain?.textContent).toContain("-FS-");
    expect(chain?.textContent).toContain("B");
    fireEvent.change(within(panel).getByLabelText("前置任务 ID"), { target: { value: "task-a" } });
    fireEvent.change(within(panel).getByLabelText("后续任务 ID"), { target: { value: "task-b" } });
    fireEvent.change(within(panel).getByLabelText("关系类型"), { target: { value: "SS" } });
    fireEvent.change(within(panel).getByLabelText("滞后 Lag（天）"), { target: { value: "1" } });
    fireEvent.click(within(panel).getByRole("button", { name: "添加逻辑关系" }));
    await waitFor(() =>
      expect(apiMocks.createScheduleRelation).toHaveBeenCalledWith(
        "p1",
        "plan-1",
        expect.objectContaining({
          predecessor_id: "task-a",
          successor_id: "task-b",
          relation_type: "SS",
          lag_days: 1,
        }),
      ),
    );
    const confirmSpy = vi.spyOn(window, "confirm").mockReturnValue(true);
    fireEvent.click(within(panel).getByRole("button", { name: "删除" }));
    await waitFor(() => expect(confirmSpy).toHaveBeenCalled());
    expect(apiMocks.deleteScheduleRelation).toHaveBeenCalledWith(
      "p1",
      "plan-1",
      "rel-1",
      "前端删除逻辑关系",
    );
  });

  it("创建里程碑并记录完成日期", async () => {
    await renderWorkspace();
    const panel = openTab("里程碑");
    fireEvent.change(within(panel).getByLabelText("里程碑名称"), { target: { value: "竣工验收" } });
    fireEvent.change(within(panel).getByLabelText("计划日期"), { target: { value: "2026-02-01" } });
    fireEvent.click(within(panel).getByRole("button", { name: "添加里程碑" }));
    await waitFor(() =>
      expect(apiMocks.createScheduleMilestone).toHaveBeenCalledWith(
        "p1",
        "plan-1",
        expect.objectContaining({ name: "竣工验收", planned_date: "2026-02-01" }),
      ),
    );
    fireEvent.change(within(panel).getByLabelText("选择里程碑"), { target: { value: "ms-1" } });
    fireEvent.change(within(panel).getByLabelText("实际日期"), { target: { value: "2026-02-03" } });
    fireEvent.click(within(panel).getByRole("button", { name: "确认完成" }));
    await waitFor(() =>
      expect(apiMocks.completeScheduleMilestone).toHaveBeenCalledWith("p1", "plan-1", "ms-1", {
        actual_date: "2026-02-03",
        result: "completed",
      }),
    );
  });

  it("创建基准并对比当前计划", async () => {
    await renderWorkspace();
    const panel = openTab("基准管理");
    fireEvent.change(within(panel).getByLabelText("基准名称"), { target: { value: "新基准" } });
    fireEvent.change(within(panel).getByLabelText("生效日期"), { target: { value: "2026-01-01" } });
    fireEvent.click(within(panel).getByRole("button", { name: "创建基准" }));
    await waitFor(() =>
      expect(apiMocks.createScheduleBaseline).toHaveBeenCalledWith(
        "p1",
        "plan-1",
        expect.objectContaining({ name: "新基准" }),
      ),
    );
    fireEvent.change(within(panel).getByLabelText("选择基准"), { target: { value: "baseline-1" } });
    fireEvent.click(within(panel).getByRole("button", { name: "对比当前计划" }));
    await waitFor(() => expect(apiMocks.compareScheduleBaselineCurrent).toHaveBeenCalledWith("p1", "plan-1", "baseline-1"));
    expect(await within(panel).findByText("对比结果")).toBeInTheDocument();
    expect(within(panel).getByText("2026-01-04")).toBeInTheDocument();
  });

  it("重新计算 CPM 并展示关键路径与日期参数", async () => {
    await renderWorkspace();
    const panel = openTab("关键线路");
    expect(within(panel).getByText("路径 1：")).toBeInTheDocument();
    expect(within(panel).getByText(/A → B/)).toBeInTheDocument();
    fireEvent.click(within(panel).getByRole("button", { name: "重新计算 CPM" }));
    await waitFor(() => expect(apiMocks.calculateScheduleCpm).toHaveBeenCalledWith("p1", "plan-1"));
  });

  it("进度偏差展示计划实际对比与延期原因", async () => {
    await renderWorkspace();
    const panel = openTab("进度偏差");
    expect(within(panel).getByText("关键任务延误")).toBeInTheDocument();
    expect(await within(panel).findByText(/2026-01-11/)).toBeInTheDocument();
    expect(within(panel).getByText("-10.0%")).toBeInTheDocument();
  });

  it("变更支持影响分析、审批与确认后执行", async () => {
    await renderWorkspace();
    const panel = openTab("计划变更");
    fireEvent.click(within(panel).getByRole("button", { name: "影响分析" }));
    await waitFor(() => expect(apiMocks.getScheduleChangeImpact).toHaveBeenCalledWith("p1", "plan-1", "change-1"));
    expect(await within(panel).findByText("变更影响分析")).toBeInTheDocument();
    fireEvent.click(within(panel).getByRole("button", { name: "批准" }));
    await waitFor(() =>
      expect(apiMocks.reviewScheduleChange).toHaveBeenCalledWith(
        "p1",
        "plan-1",
        "change-1",
        { result: "approved" },
      ),
    );
    vi.spyOn(window, "confirm").mockReturnValue(true);
    fireEvent.click(within(panel).getByRole("button", { name: "执行" }));
    await waitFor(() => expect(apiMocks.executeScheduleChange).toHaveBeenCalledWith("p1", "plan-1", "change-1"));
  });

  it("延期风险按级别汇总预警", async () => {
    await renderWorkspace();
    const panel = openTab("延期风险");
    expect(within(panel).getByText("高风险")).toBeInTheDocument();
    expect(within(panel).getAllByText("关键任务已逾期 3 天").length).toBeGreaterThan(0);
  });

  it("版本历史展示版本与操作事件", async () => {
    await renderWorkspace();
    const panel = openTab("版本历史");
    expect(within(panel).getByText("v2")).toBeInTheDocument();
    expect(within(panel).getByText(/#1 plan · publish/)).toBeInTheDocument();
  });

  it("归档分区展示已归档计划并支持创建副本", async () => {
    await renderWorkspace();
    const panel = openTab("计划归档");
    fireEvent.change(within(panel).getByLabelText("源计划"), { target: { value: "plan-1" } });
    fireEvent.change(within(panel).getByLabelText("副本编码"), { target: { value: "PLAN-COPY" } });
    fireEvent.click(within(panel).getByRole("button", { name: "创建计划副本" }));
    await waitFor(() =>
      expect(apiMocks.copySchedulePlan).toHaveBeenCalledWith(
        "p1",
        "plan-1",
        expect.objectContaining({ code: "PLAN-COPY" }),
      ),
    );
  });

  describe("执行偏差分析（P1-INTEGRATION-031）", () => {
    it("汇总指标、偏差统计与明细由后端结果展示", async () => {
      await renderWorkspace();
      const panel = openTab("执行偏差分析");
      expect(await within(panel).findByText(/T-LATE/)).toBeInTheDocument();
      expect(within(panel).getByText("任务总数")).toBeInTheDocument();
      expect(within(panel).getByText("分析基准日期")).toBeInTheDocument();
      expect(within(panel).getByText("2026-01-11")).toBeInTheDocument();
      expect(within(panel).getByText("偏差类型统计")).toBeInTheDocument();
      expect(within(panel).getByText("关键线路任务存在滞后事实")).toBeInTheDocument();
      expect(within(panel).getByText("缺少实际完成日期，无法判定逾期完成")).toBeInTheDocument();
      expect(apiMocks.getScheduleExecutionDeviation).toHaveBeenCalledWith("p1", "plan-1");
    });

    it("按偏差类型筛选任务", async () => {
      await renderWorkspace();
      const panel = openTab("执行偏差分析");
      await within(panel).findByText(/T-LATE/);
      fireEvent.change(within(panel).getByLabelText("偏差类型筛选"), {
        target: { value: "critical_delay" },
      });
      expect(within(panel).getByText(/T-LATE/)).toBeInTheDocument();
      expect(within(panel).queryByText(/T-LACK/)).not.toBeInTheDocument();
    });

    it("按关键线路筛选任务", async () => {
      await renderWorkspace();
      const panel = openTab("执行偏差分析");
      await within(panel).findByText(/T-LATE/);
      fireEvent.change(within(panel).getByLabelText("关键线路筛选"), {
        target: { value: "仅关键线路滞后" },
      });
      expect(within(panel).getByText(/T-LATE/)).toBeInTheDocument();
      expect(within(panel).queryByText(/T-LACK/)).not.toBeInTheDocument();
    });

    it("按任务名称或编码搜索", async () => {
      await renderWorkspace();
      const panel = openTab("执行偏差分析");
      await within(panel).findByText(/T-LATE/);
      fireEvent.change(within(panel).getByLabelText("搜索任务名称或编码"), {
        target: { value: "T-LACK" },
      });
      expect(within(panel).getByText(/T-LACK/)).toBeInTheDocument();
      expect(within(panel).queryByText(/T-LATE/)).not.toBeInTheDocument();
      fireEvent.change(within(panel).getByLabelText("搜索任务名称或编码"), {
        target: { value: "不存在的任务" },
      });
      expect(within(panel).getByText("当前筛选条件下没有任务偏差")).toBeInTheDocument();
    });

    it("加载失败时显示错误并可重试", async () => {
      apiMocks.getScheduleExecutionDeviation.mockRejectedValueOnce(new Error("偏差服务不可用"));
      await renderWorkspace();
      const panel = openTab("执行偏差分析");
      expect(await within(panel).findByText(/偏差服务不可用/)).toBeInTheDocument();
      fireEvent.click(within(panel).getByRole("button", { name: "重试执行偏差分析" }));
      expect(await within(panel).findByText(/T-LATE/)).toBeInTheDocument();
    });

    it("计划状态不适用时展示原因而不是偏差数据", async () => {
      apiMocks.getScheduleExecutionDeviation.mockResolvedValue(
        envelope(
          executionDeviation("p1", "plan-1", {
            applicable: false,
            not_applicable_reason: "计划状态为 draft，未发布计划不做执行偏差判定",
            tasks: [],
          }),
        ),
      );
      await renderWorkspace();
      const panel = openTab("执行偏差分析");
      expect(
        await within(panel).findByText("计划状态为 draft，未发布计划不做执行偏差判定"),
      ).toBeInTheDocument();
      expect(within(panel).queryByText("偏差类型统计")).not.toBeInTheDocument();
    });

    it("项目切换后清空旧结果且迟到响应不覆盖新项目", async () => {
      let releaseFirst: (() => void) | undefined;
      apiMocks.getScheduleExecutionDeviation.mockImplementationOnce(
        () =>
          new Promise((resolve) => {
            releaseFirst = () =>
              resolve(
                envelope(
                  executionDeviation("p1", "plan-1", {
                    tasks: [
                      { ...deviationTasks[0], name: "旧项目迟到偏差任务" },
                    ],
                  }),
                ),
              );
          }),
      );
      await renderWorkspace();
      openTab("执行偏差分析");
      fireEvent.change(screen.getByLabelText("选择计划项目"), { target: { value: "p2" } });
      const panel = openTab("执行偏差分析");
      expect(await within(panel).findByText(/第二项目偏差任务/)).toBeInTheDocument();
      expect(apiMocks.getScheduleExecutionDeviation).toHaveBeenCalledWith("p2", "plan-2");
      releaseFirst?.();
      await waitFor(() =>
        expect(within(panel).queryByText(/旧项目迟到偏差任务/)).not.toBeInTheDocument(),
      );
      expect(within(panel).getByText(/第二项目偏差任务/)).toBeInTheDocument();
    });

    it("计划切换后清空旧结果且迟到响应不覆盖新计划", async () => {
      const extraPlan = { ...plan1, id: "plan-3", code: "PLAN-3", name: "第三计划" };
      apiMocks.listSchedulePlans.mockResolvedValue(listed([plan1, extraPlan]));
      let releaseFirst: (() => void) | undefined;
      apiMocks.getScheduleExecutionDeviation.mockImplementationOnce(
        () =>
          new Promise((resolve) => {
            releaseFirst = () =>
              resolve(
                envelope(
                  executionDeviation("p1", "plan-1", {
                    tasks: [{ ...deviationTasks[0], name: "旧计划迟到偏差任务" }],
                  }),
                ),
              );
          }),
      );
      apiMocks.getScheduleExecutionDeviation.mockImplementation(async (projectId: string, planId: string) =>
        envelope(
          executionDeviation(projectId, planId, {
            tasks: [{ ...deviationTasks[0], name: `计划 ${planId} 偏差任务` }],
          }),
        ),
      );
      await renderWorkspace();
      openTab("执行偏差分析");
      fireEvent.change(screen.getByLabelText("选择施工计划"), { target: { value: "plan-3" } });
      const panel = openTab("执行偏差分析");
      expect(await within(panel).findByText(/计划 plan-3 偏差任务/)).toBeInTheDocument();
      expect(apiMocks.getScheduleExecutionDeviation).toHaveBeenCalledWith("p1", "plan-3");
      releaseFirst?.();
      await waitFor(() =>
        expect(within(panel).queryByText(/旧计划迟到偏差任务/)).not.toBeInTheDocument(),
      );
      expect(within(panel).getByText(/计划 plan-3 偏差任务/)).toBeInTheDocument();
    });
  });
});

describe("现场执行证据（P1-INTEGRATION-032）", () => {
  async function openEvidence(panel: HTMLElement, code = "T-LATE") {
    fireEvent.click(await within(panel).findByLabelText(`查看 ${code} 现场执行证据`));
  }

  it("展示任务关联 WBS 与施工日志", async () => {
    await renderWorkspace();
    const panel = openTab("执行偏差分析");
    await openEvidence(panel);
    expect(await within(panel).findByText("LOG-0001")).toBeInTheDocument();
    expect(within(panel).getByText("基础垫层浇筑日志")).toBeInTheDocument();
    expect(within(panel).getByText("现场记录员")).toBeInTheDocument();
    expect(within(panel).getByText("施工日志数量")).toBeInTheDocument();
    expect(apiMocks.getScheduleTaskExecutionEvidence).toHaveBeenCalledWith(
      "p1",
      "plan-1",
      "task-late",
    );
  });

  it("展示多条关联施工日志", async () => {
    const logs = [
      {
        log_id: "sl-1",
        log_no: "LOG-0001",
        log_date: "2026-01-03",
        weekday: "星期六",
        title: "日志一",
        overview: "内容一",
        status: "draft",
        weather: "晴",
        construction_location: "A区",
        construction_team: "一班",
        recorder: "甲",
      },
      {
        log_id: "sl-2",
        log_no: "LOG-0002",
        log_date: "2026-01-05",
        weekday: "星期一",
        title: "日志二",
        overview: "内容二",
        status: "submitted",
        weather: "雨",
        construction_location: "B区",
        construction_team: "二班",
        recorder: "乙",
      },
    ];
    apiMocks.getScheduleTaskExecutionEvidence.mockResolvedValue(
      envelope(executionEvidence("p1", "plan-1", "task-late", { logs })),
    );
    await renderWorkspace();
    const panel = openTab("执行偏差分析");
    await openEvidence(panel);
    expect(await within(panel).findByText("LOG-0001")).toBeInTheDocument();
    expect(within(panel).getByText("LOG-0002")).toBeInTheDocument();
  });

  it("无施工日志时展示空状态", async () => {
    apiMocks.getScheduleTaskExecutionEvidence.mockResolvedValue(
      envelope(executionEvidence("p1", "plan-1", "task-late", { logs: [] })),
    );
    await renderWorkspace();
    const panel = openTab("执行偏差分析");
    await openEvidence(panel);
    expect(
      await within(panel).findByText("关联 WBS 任务暂无施工日志记录"),
    ).toBeInTheDocument();
    expect(within(panel).getByText(/未找到关联 WBS 任务的施工日志/)).toBeInTheDocument();
  });

  it("加载失败展示错误并可重试", async () => {
    apiMocks.getScheduleTaskExecutionEvidence.mockRejectedValueOnce(
      new Error("施工日志服务不可用"),
    );
    await renderWorkspace();
    const panel = openTab("执行偏差分析");
    await openEvidence(panel);
    expect(await within(panel).findByText(/施工日志服务不可用/)).toBeInTheDocument();
    fireEvent.click(within(panel).getByText("重试查询现场执行证据"));
    expect(await within(panel).findByText("LOG-0001")).toBeInTheDocument();
  });

  it("项目切换后清空旧任务证据", async () => {
    await renderWorkspace();
    const panel = openTab("执行偏差分析");
    await openEvidence(panel);
    expect(await within(panel).findByText("LOG-0001")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("选择计划项目"), { target: { value: "p2" } });
    const next = openTab("执行偏差分析");
    expect(await within(next).findByText(/第二项目偏差任务/)).toBeInTheDocument();
    expect(within(next).queryByText("LOG-0001")).not.toBeInTheDocument();
    expect(within(next).getByText(/未选择/)).toBeInTheDocument();
  });

  it("计划切换后清空旧任务证据", async () => {
    const extraPlan = { ...plan1, id: "plan-3", code: "PLAN-3", name: "第三计划" };
    apiMocks.listSchedulePlans.mockResolvedValue(listed([plan1, extraPlan]));
    await renderWorkspace();
    const panel = openTab("执行偏差分析");
    await openEvidence(panel);
    expect(await within(panel).findByText("LOG-0001")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("选择施工计划"), { target: { value: "plan-3" } });
    expect(await within(panel).findByText(/T-LATE/)).toBeInTheDocument();
    expect(within(panel).queryByText("LOG-0001")).not.toBeInTheDocument();
  });

  it("任务切换后清空旧任务日志", async () => {
    apiMocks.getScheduleTaskExecutionEvidence.mockImplementation(
      async (projectId: string, planId: string, taskId: string) =>
        envelope(
          executionEvidence(projectId, planId, taskId, {
            task_code: taskId,
            logs: [
              {
                log_id: `sl-${taskId}`,
                log_no: `LOG-${taskId}`,
                log_date: "2026-01-04",
                weekday: "星期日",
                title: `任务 ${taskId} 日志`,
                overview: "内容",
                status: "draft",
                weather: "晴",
                construction_location: "A区",
                construction_team: "一班",
                recorder: "甲",
              },
            ],
          }),
        ),
    );
    await renderWorkspace();
    const panel = openTab("执行偏差分析");
    await openEvidence(panel);
    expect(await within(panel).findByText("LOG-task-late")).toBeInTheDocument();
    await openEvidence(panel, "T-LACK");
    expect(await within(panel).findByText("LOG-task-lack")).toBeInTheDocument();
    expect(within(panel).queryByText("LOG-task-late")).not.toBeInTheDocument();
  });

  it("迟到响应不覆盖当前任务证据", async () => {
    let releaseFirst: (() => void) | undefined;
    apiMocks.getScheduleTaskExecutionEvidence.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          releaseFirst = () =>
            resolve(
              envelope(
                executionEvidence("p1", "plan-1", "task-late", {
                  logs: [
                    {
                      log_id: "sl-old",
                      log_no: "LOG-OLD",
                      log_date: "2026-01-02",
                      weekday: "星期五",
                      title: "旧任务迟到日志",
                      overview: "旧",
                      status: "draft",
                      weather: "晴",
                      construction_location: "A区",
                      construction_team: "一班",
                      recorder: "甲",
                    },
                  ],
                }),
              ),
            );
        }),
    );
    await renderWorkspace();
    const panel = openTab("执行偏差分析");
    await openEvidence(panel);
    await openEvidence(panel, "T-LACK");
    expect(await within(panel).findByText("LOG-0001")).toBeInTheDocument();
    releaseFirst?.();
    await waitFor(() =>
      expect(within(panel).queryByText("LOG-OLD")).not.toBeInTheDocument(),
    );
    expect(within(panel).getByText("LOG-0001")).toBeInTheDocument();
  });
});

describe("WBS 进度填报历史（P1-INTEGRATION-033）", () => {
  async function openEvidence(panel: HTMLElement, code = "T-LATE") {
    fireEvent.click(await within(panel).findByLabelText(`查看 ${code} 现场执行证据`));
  }

  it("展示进度填报历史与调整前后完成率", async () => {
    await renderWorkspace();
    const panel = openTab("执行偏差分析");
    await openEvidence(panel);
    expect(await within(panel).findByText("第 1 次填报")).toBeInTheDocument();
    expect(within(panel).getByText("第 0 次填报")).toBeInTheDocument();
    expect(within(panel).getAllByText("10.0%").length).toBeGreaterThan(0);
    expect(within(panel).getAllByText("20.0%").length).toBeGreaterThan(0);
    expect(within(panel).getAllByText("0.0%").length).toBeGreaterThan(0);
  });

  it("多条历史按时间倒序展示", async () => {
    const records = [
      progressRecord(3, { note: "最新填报" }),
      progressRecord(2, { note: "中间填报" }),
      progressRecord(1, { note: "最早填报" }),
    ];
    apiMocks.getScheduleTaskExecutionEvidence.mockResolvedValue(
      envelope(
        executionEvidence("p1", "plan-1", "task-late", { progress_records: records }),
      ),
    );
    await renderWorkspace();
    const panel = openTab("执行偏差分析");
    await openEvidence(panel);
    await within(panel).findByText("最新填报");
    const text = panel.textContent ?? "";
    expect(text.indexOf("最新填报")).toBeLessThan(text.indexOf("中间填报"));
    expect(text.indexOf("中间填报")).toBeLessThan(text.indexOf("最早填报"));
  });

  it("展示调整前后状态与实际日期变化", async () => {
    const record = progressRecord(1, {
      before_status: "not_started",
      after_status: "completed",
      before_actual_end: null,
      after_actual_end: "2026-01-08",
    });
    apiMocks.getScheduleTaskExecutionEvidence.mockResolvedValue(
      envelope(
        executionEvidence("p1", "plan-1", "task-late", { progress_records: [record] }),
      ),
    );
    await renderWorkspace();
    const panel = openTab("执行偏差分析");
    await openEvidence(panel);
    expect(await within(panel).findByText("completed")).toBeInTheDocument();
    expect(within(panel).getByText("not_started")).toBeInTheDocument();
    expect(within(panel).getByText(/→ 2026-01-08/)).toBeInTheDocument();
  });

  it("展示历史关联的施工日志、工程变更与现场签证证据", async () => {
    const record = progressRecord(1, {
      site_log_ids: ["sl-9"],
      change_record_ids: ["ch-1"],
      visit_record_ids: ["vs-1"],
      site_logs: [
        {
          id: "sl-9",
          log_no: "LOG-0009",
          log_date: "2026-01-04",
          construction_location: "A区",
          title: "关联日志",
          overview: "",
          status: "draft",
        },
      ],
      change_records: [
        { id: "ch-1", code: "BG-001", title: "结构变更", change_type: "technical", status: "draft" },
      ],
      visit_records: [
        {
          id: "vs-1",
          code: "QZ-001",
          event_type: "site_condition",
          event_description: "现场签证",
          status: "draft",
        },
      ],
    });
    apiMocks.getScheduleTaskExecutionEvidence.mockResolvedValue(
      envelope(
        executionEvidence("p1", "plan-1", "task-late", { progress_records: [record] }),
      ),
    );
    await renderWorkspace();
    const panel = openTab("执行偏差分析");
    await openEvidence(panel);
    expect(await within(panel).findByText(/施工日志 LOG-0009/)).toBeInTheDocument();
    expect(within(panel).getByText(/工程变更 BG-001/)).toBeInTheDocument();
    expect(within(panel).getByText(/现场签证 QZ-001/)).toBeInTheDocument();
  });

  it("无历史时展示空状态", async () => {
    apiMocks.getScheduleTaskExecutionEvidence.mockResolvedValue(
      envelope(executionEvidence("p1", "plan-1", "task-late", { progress_records: [] })),
    );
    await renderWorkspace();
    const panel = openTab("执行偏差分析");
    await openEvidence(panel);
    expect(
      await within(panel).findByText("关联 WBS 任务暂无进度填报历史"),
    ).toBeInTheDocument();
    expect(within(panel).getByText(/进度历史仅作填报追溯/)).toBeInTheDocument();
  });

  it("进度历史加载失败可重试", async () => {
    apiMocks.getScheduleTaskExecutionEvidence.mockRejectedValueOnce(
      new Error("WBS 历史不可用"),
    );
    await renderWorkspace();
    const panel = openTab("执行偏差分析");
    await openEvidence(panel);
    expect(await within(panel).findByText(/WBS 历史不可用/)).toBeInTheDocument();
    fireEvent.click(within(panel).getByText("重试查询现场执行证据"));
    expect(await within(panel).findByText("第 1 次填报")).toBeInTheDocument();
  });

  it("项目切换后清空旧进度历史", async () => {
    await renderWorkspace();
    const panel = openTab("执行偏差分析");
    await openEvidence(panel);
    expect(await within(panel).findByText("第 1 次填报")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("选择计划项目"), { target: { value: "p2" } });
    const next = openTab("执行偏差分析");
    expect(await within(next).findByText(/第二项目偏差任务/)).toBeInTheDocument();
    expect(within(next).queryByText("第 1 次填报")).not.toBeInTheDocument();
  });

  it("计划切换后清空旧进度历史", async () => {
    const extraPlan = { ...plan1, id: "plan-3", code: "PLAN-3", name: "第三计划" };
    apiMocks.listSchedulePlans.mockResolvedValue(listed([plan1, extraPlan]));
    await renderWorkspace();
    const panel = openTab("执行偏差分析");
    await openEvidence(panel);
    expect(await within(panel).findByText("第 1 次填报")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("选择施工计划"), { target: { value: "plan-3" } });
    expect(await within(panel).findByText(/T-LATE/)).toBeInTheDocument();
    expect(within(panel).queryByText("第 1 次填报")).not.toBeInTheDocument();
  });

  it("任务切换后清空旧进度历史", async () => {
    apiMocks.getScheduleTaskExecutionEvidence.mockImplementation(
      async (projectId: string, planId: string, taskId: string) =>
        envelope(
          executionEvidence(projectId, planId, taskId, {
            task_code: taskId,
            progress_records: [progressRecord(1, { note: `任务 ${taskId} 填报` })],
          }),
        ),
    );
    await renderWorkspace();
    const panel = openTab("执行偏差分析");
    await openEvidence(panel);
    expect(await within(panel).findByText("任务 task-late 填报")).toBeInTheDocument();
    await openEvidence(panel, "T-LACK");
    expect(await within(panel).findByText("任务 task-lack 填报")).toBeInTheDocument();
    expect(within(panel).queryByText("任务 task-late 填报")).not.toBeInTheDocument();
  });

  it("迟到响应不覆盖当前任务的进度历史", async () => {
    let releaseFirst: (() => void) | undefined;
    apiMocks.getScheduleTaskExecutionEvidence.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          releaseFirst = () =>
            resolve(
              envelope(
                executionEvidence("p1", "plan-1", "task-late", {
                  progress_records: [progressRecord(1, { note: "旧任务迟到填报" })],
                }),
              ),
            );
        }),
    );
    await renderWorkspace();
    const panel = openTab("执行偏差分析");
    await openEvidence(panel);
    await openEvidence(panel, "T-LACK");
    expect(await within(panel).findByText("第 1 次填报")).toBeInTheDocument();
    releaseFirst?.();
    await waitFor(() =>
      expect(within(panel).queryByText("旧任务迟到填报")).not.toBeInTheDocument(),
    );
    expect(within(panel).getByText("第 1 次填报")).toBeInTheDocument();
  });

  it("大量历史按展示上限分页并可展开", async () => {
    const records = Array.from({ length: 25 }, (_, index) => progressRecord(index));
    apiMocks.getScheduleTaskExecutionEvidence.mockResolvedValue(
      envelope(
        executionEvidence("p1", "plan-1", "task-late", { progress_records: records }),
      ),
    );
    await renderWorkspace();
    const panel = openTab("执行偏差分析");
    await openEvidence(panel);
    expect(await within(panel).findByText(/共 25 条，当前显示前 20 条/)).toBeInTheDocument();
    const rows = () => panel.querySelectorAll("tbody tr").length;
    const firstScreenRows = rows();
    fireEvent.click(within(panel).getByText("显示更多"));
    await waitFor(() => expect(rows()).toBe(firstScreenRows + 5));
    expect(within(panel).queryByText("显示更多")).not.toBeInTheDocument();
  });
});

describe("WBS 进度历史原始证据关联 ID（P1-INTEGRATION-033-FIX-01）", () => {
  async function openEvidence(panel: HTMLElement, code = "T-LATE") {
    fireEvent.click(await within(panel).findByLabelText(`查看 ${code} 现场执行证据`));
  }

  async function renderWithRecord(record: Record<string, unknown>) {
    apiMocks.getScheduleTaskExecutionEvidence.mockResolvedValue(
      envelope(
        executionEvidence("p1", "plan-1", "task-late", {
          progress_records: [progressRecord(1, record)],
        }),
      ),
    );
    await renderWorkspace();
    const panel = openTab("执行偏差分析");
    await openEvidence(panel);
    return panel;
  }

  it("brief 存在时展示编号与原始 ID", async () => {
    const panel = await renderWithRecord({
      site_log_ids: ["sl-9"],
      site_logs: [
        {
          id: "sl-9",
          log_no: "LOG-0009",
          log_date: "2026-01-04",
          construction_location: "A区",
          title: "关联日志",
          overview: "",
          status: "draft",
        },
      ],
    });
    expect(await within(panel).findByText(/施工日志 LOG-0009\(sl-9\)/)).toBeInTheDocument();
  });

  it("brief 缺失但原始 ID 存在时展示不可查询状态并保留 ID", async () => {
    const panel = await renderWithRecord({
      site_log_ids: ["sl-gone"],
      change_record_ids: ["ch-gone"],
      visit_record_ids: ["vs-gone"],
      site_logs: [],
      change_records: [],
      visit_records: [],
    });
    expect(
      await within(panel).findByText(/施工日志 sl-gone（关联记录当前不可查询）/),
    ).toBeInTheDocument();
    expect(within(panel).getByText(/工程变更 ch-gone（关联记录当前不可查询）/)).toBeInTheDocument();
    expect(within(panel).getByText(/现场签证 vs-gone（关联记录当前不可查询）/)).toBeInTheDocument();
  });

  it("三类证据 ID 分组展示互不混淆", async () => {
    const panel = await renderWithRecord({
      site_log_ids: ["sl-1"],
      change_record_ids: ["ch-1"],
      visit_record_ids: ["vs-1"],
      site_logs: [
        {
          id: "sl-1",
          log_no: "LOG-0001",
          log_date: "2026-01-04",
          construction_location: "A区",
          title: "日志",
          overview: "",
          status: "draft",
        },
      ],
      change_records: [
        { id: "ch-1", code: "BG-001", title: "变更", change_type: "technical", status: "draft" },
      ],
      visit_records: [
        {
          id: "vs-1",
          code: "QZ-001",
          event_type: "site_condition",
          event_description: "签证",
          status: "draft",
        },
      ],
    });
    const text = (await within(panel).findByText(/施工日志 LOG-0001/)).textContent ?? "";
    expect(text).toMatch(/施工日志 LOG-0001\(sl-1\)/);
    expect(text).toMatch(/工程变更 BG-001\(ch-1\)/);
    expect(text).toMatch(/现场签证 QZ-001\(vs-1\)/);
  });

  it("无原始 ID 且无 brief 时显示无关联证据", async () => {
    const panel = await renderWithRecord({});
    expect(await within(panel).findByText("无关联证据")).toBeInTheDocument();
  });

  it("项目、计划、任务切换时不残留旧证据 ID", async () => {
    await renderWithRecord({
      site_log_ids: ["sl-old"],
      site_logs: [],
      change_record_ids: [],
      visit_record_ids: [],
    });
    const panel = screen.getByRole("tabpanel");
    expect(await within(panel).findByText(/sl-old/)).toBeInTheDocument();
    apiMocks.getScheduleTaskExecutionEvidence.mockImplementation(
      async (projectId: string, planId: string, taskId: string) =>
        envelope(executionEvidence(projectId, planId, taskId, { progress_records: [] })),
    );
    await openEvidence(panel, "T-LACK");
    expect(await within(panel).findByText("关联 WBS 任务暂无进度填报历史")).toBeInTheDocument();
    expect(within(panel).queryByText(/sl-old/)).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("选择计划项目"), { target: { value: "p2" } });
    const next = openTab("执行偏差分析");
    expect(await within(next).findByText(/第二项目偏差任务/)).toBeInTheDocument();
    expect(within(next).queryByText(/sl-old/)).not.toBeInTheDocument();
  });
});

describe("工程试验检测证据（P1-INTEGRATION-034）", () => {
  async function openEvidence(panel: HTMLElement, code = "T-LATE") {
    fireEvent.click(await within(panel).findByLabelText(`查看 ${code} 现场执行证据`));
  }

  function testingReport(no: string, conclusion: string, reviewStatus = "pending") {
    return {
      report_id: `rpt-${no}`,
      report_no: no,
      sample_id: "sp-1",
      order_id: "ord-1",
      agency_name: "第三方检测中心",
      report_date: "2026-01-10",
      test_item: "抗压强度",
      parameters: [
        {
          parameter: "28d 抗压强度",
          result_value: "38.250",
          unit: "MPa",
          standard_desc: "≥30.0",
          conclusion,
        },
      ],
      conclusion,
      review_status: reviewStatus,
      remark: "",
    };
  }

  function testingSample(
    no: string,
    orders: Record<string, unknown>[] = [],
    reports: Record<string, unknown>[] = [],
    status = "draft",
  ) {
    return {
      sample_id: `sp-${no}`,
      sample_no: no,
      plan_id: "tp-1",
      sample_date: "2026-01-06",
      sample_name: "C30 混凝土试块",
      specification: "150mm",
      batch_no: "B-001",
      sample_quantity: "3.00",
      unit: "组",
      status,
      site_log_id: null,
      orders,
      reports,
    };
  }

  function testingPlan(
    no: string,
    samples: Record<string, unknown>[] = [],
    status = "active",
  ) {
    return {
      plan_id: `tp-${no}`,
      plan_no: no,
      test_category: "混凝土",
      test_item: "抗压强度",
      material_name: "C30 混凝土",
      component: "二层柱",
      location: "A区二层",
      planned_sample_date: "2026-01-06",
      planned_submit_date: "2026-01-07",
      status,
      samples,
    };
  }

  async function renderWithTesting(plans: Record<string, unknown>[]) {
    apiMocks.getScheduleTaskExecutionEvidence.mockResolvedValue(
      envelope(executionEvidence("p1", "plan-1", "task-late", { testing_plans: plans })),
    );
    await renderWorkspace();
    const panel = openTab("执行偏差分析");
    await openEvidence(panel);
    return panel;
  }

  it("检测计划、取样、委托、报告按链路正常展示", async () => {
    const panel = await renderWithTesting([
      testingPlan(
        "TP-034-1",
        [
          testingSample(
            "S-034-1",
            [
              {
                order_id: "ord-1",
                order_no: "ORD-034-1",
                agency_name: "第三方检测中心",
                order_date: "2026-01-07",
                submit_date: "2026-01-07",
                expected_report_date: "2026-01-12",
                status: "reported",
                sample_ids: ["sp-S-034-1"],
                reports: [testingReport("RPT-034-1", "pass")],
              },
            ],
            [testingReport("RPT-034-1", "pass")],
          ),
        ],
      ),
    ]);
    expect(await within(panel).findByText("工程试验检测证据")).toBeInTheDocument();
    expect(within(panel).getByText("TP-034-1")).toBeInTheDocument();
    expect(within(panel).getByText(/取样 S-034-1/)).toBeInTheDocument();
    expect(within(panel).getByText(/送检委托 ORD-034-1/)).toBeInTheDocument();
    expect(within(panel).getByText(/报告 RPT-034-1/)).toBeInTheDocument();
  });

  it("多个检测计划正确分组", async () => {
    const panel = await renderWithTesting([
      testingPlan("TP-034-A", [testingSample("S-A")]),
      testingPlan("TP-034-B", [testingSample("S-B")]),
    ]);
    expect(await within(panel).findByText("TP-034-A")).toBeInTheDocument();
    expect(within(panel).getByText("TP-034-B")).toBeInTheDocument();
    expect(within(panel).getByText(/取样 S-A/)).toBeInTheDocument();
    expect(within(panel).getByText(/取样 S-B/)).toBeInTheDocument();
  });

  it("三种检测结论标签与待审核状态正确展示", async () => {
    const reports = [
      testingReport("RPT-P", "pass"),
      testingReport("RPT-F", "fail"),
      testingReport("RPT-U", "undetermined"),
    ];
    const panel = await renderWithTesting([
      testingPlan("TP-034-C", [testingSample("S-C", [], reports)]),
    ]);
    await waitFor(() =>
      expect(panel.textContent ?? "").toContain("样品全部检测报告：RPT-P、RPT-F、RPT-U"),
    );
    const text = panel.textContent ?? "";
    expect(text).not.toContain("检测结论：合格");
    expect(text).not.toContain("报告已复核");
  });

  it("委托内报告展示三种原始结论标签与待审核状态", async () => {
    const reports = [
      testingReport("RPT-P", "pass"),
      testingReport("RPT-F", "fail"),
      testingReport("RPT-U", "undetermined"),
    ];
    const panel = await renderWithTesting([
      testingPlan("TP-034-C2", [
        testingSample(
          "S-C2",
          [
            {
              order_id: "ord-1",
              order_no: "ORD-034-C2",
              agency_name: "检测中心",
              order_date: "2026-01-07",
              submit_date: null,
              expected_report_date: null,
              status: "reported",
              sample_ids: ["sp-S-C2"],
              reports,
            },
          ],
          reports,
        ),
      ]),
    ]);
    await waitFor(() => expect(panel.textContent ?? "").toContain("报告 RPT-P"));
    const text = panel.textContent ?? "";
    expect(text).toContain("检测结论：合格（报告原始结论）");
    expect(text).toContain("检测结论：不合格（报告原始结论）");
    expect(text).toContain("检测结论：待定（报告原始结论）");
    expect(within(panel).getAllByText(/报告待审核/).length).toBe(3);
    expect(text).not.toContain("报告已复核");
    expect(text).toContain("28d 抗压强度=38.250 MPa（检测结论：合格（报告原始结论））");
  });

  it("一个样品多委托多报告完整展示", async () => {
    const panel = await renderWithTesting([
      testingPlan("TP-034-D", [
        testingSample(
          "S-D",
          [
            {
              order_id: "ord-d1",
              order_no: "ORD-D1",
              agency_name: "检测中心",
              order_date: "2026-01-07",
              submit_date: null,
              expected_report_date: null,
              status: "reported",
              sample_ids: ["sp-S-D"],
              reports: [testingReport("RPT-D1", "pass")],
            },
            {
              order_id: "ord-d2",
              order_no: "ORD-D2",
              agency_name: "检测中心",
              order_date: "2026-01-08",
              submit_date: null,
              expected_report_date: null,
              status: "reported",
              sample_ids: ["sp-S-D"],
              reports: [testingReport("RPT-D2", "fail")],
            },
          ],
          [testingReport("RPT-D1", "pass"), testingReport("RPT-D2", "fail")],
        ),
      ]),
    ]);
    expect(await within(panel).findByText(/报告 RPT-D1/)).toBeInTheDocument();
    expect(within(panel).getByText(/报告 RPT-D2/)).toBeInTheDocument();
    expect(within(panel).getByText(/样品全部检测报告：RPT-D1、RPT-D2/)).toBeInTheDocument();
  });

  it("无报告时不显示检测合格", async () => {
    const panel = await renderWithTesting([
      testingPlan("TP-034-E", [testingSample("S-E")]),
    ]);
    expect(await within(panel).findByText("该样品暂无送检委托")).toBeInTheDocument();
    expect(within(panel).queryByText(/检测结论：合格/)).not.toBeInTheDocument();
    expect(within(panel).queryByText(/检测合格/)).not.toBeInTheDocument();
  });

  it("取消、退回状态按真实状态展示", async () => {
    const panel = await renderWithTesting([
      testingPlan(
        "TP-034-F",
        [
          testingSample(
            "S-F1",
            [
              {
                order_id: "ord-f1",
                order_no: "ORD-F1",
                agency_name: "检测中心",
                order_date: "2026-01-07",
                submit_date: null,
                expected_report_date: null,
                status: "cancelled",
                sample_ids: ["sp-S-F1"],
                reports: [],
              },
            ],
            [],
            "cancelled",
          ),
          testingSample("S-F2", [], [], "returned"),
        ],
        "cancelled",
      ),
    ]);
    expect(await within(panel).findByText(/计划已取消/)).toBeInTheDocument();
    expect(within(panel).getByText(/取样已取消/)).toBeInTheDocument();
    expect(within(panel).getByText(/委托已取消/)).toBeInTheDocument();
    expect(within(panel).getByText(/取样已退回/)).toBeInTheDocument();
  });

  it("无关联检测记录时显示空状态", async () => {
    const panel = await renderWithTesting([]);
    expect(
      await within(panel).findByText("关联 WBS 任务暂无工程试验检测记录"),
    ).toBeInTheDocument();
    expect(within(panel).getByText(/不等同于项目正式验收结论/)).toBeInTheDocument();
  });

  it("检测证据查询失败时提供重试", async () => {
    apiMocks.getScheduleTaskExecutionEvidence.mockRejectedValueOnce(
      new Error("试验检测查询失败"),
    );
    await renderWorkspace();
    const panel = openTab("执行偏差分析");
    await openEvidence(panel);
    expect(await within(panel).findByText(/试验检测查询失败/)).toBeInTheDocument();
    apiMocks.getScheduleTaskExecutionEvidence.mockResolvedValue(
      envelope(
        executionEvidence("p1", "plan-1", "task-late", {
          testing_plans: [testingPlan("TP-034-G", [testingSample("S-G")])],
        }),
      ),
    );
    fireEvent.click(within(panel).getByRole("button", { name: "重试查询现场执行证据" }));
    expect(await within(panel).findByText("TP-034-G")).toBeInTheDocument();
  });

  it("项目、计划、任务切换时清空旧检测证据", async () => {
    const panel = await renderWithTesting([
      testingPlan("TP-034-OLD", [testingSample("S-OLD")]),
    ]);
    expect(await within(panel).findByText("TP-034-OLD")).toBeInTheDocument();
    apiMocks.getScheduleTaskExecutionEvidence.mockImplementation(
      async (projectId: string, planId: string, taskId: string) =>
        envelope(executionEvidence(projectId, planId, taskId, { testing_plans: [] })),
    );
    await openEvidence(panel, "T-LACK");
    expect(
      await within(panel).findByText("关联 WBS 任务暂无工程试验检测记录"),
    ).toBeInTheDocument();
    expect(within(panel).queryByText("TP-034-OLD")).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("选择计划项目"), { target: { value: "p2" } });
    const next = openTab("执行偏差分析");
    expect(await within(next).findByText(/第二项目偏差任务/)).toBeInTheDocument();
    expect(within(next).queryByText("TP-034-OLD")).not.toBeInTheDocument();
  });

  it("迟到检测证据响应不覆盖当前任务", async () => {
    let releaseFirst: (() => void) | undefined;
    apiMocks.getScheduleTaskExecutionEvidence.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          releaseFirst = () =>
            resolve(
              envelope(
                executionEvidence("p1", "plan-1", "task-late", {
                  testing_plans: [testingPlan("TP-034-STALE", [testingSample("S-STALE")])],
                }),
              ),
            );
        }),
    );
    await renderWorkspace();
    const panel = openTab("执行偏差分析");
    await openEvidence(panel);
    await openEvidence(panel, "T-LACK");
    expect(await within(panel).findByText(/未找到关联 WBS 任务 3.1 的工程试验检测计划/)).toBeInTheDocument();
    releaseFirst?.();
    await waitFor(() =>
      expect(within(panel).queryByText("TP-034-STALE")).not.toBeInTheDocument(),
    );
  });

  it("032 施工日志与 033 进度历史分区无回归", async () => {
    const panel = await renderWithTesting([
      testingPlan("TP-034-H", [testingSample("S-H")]),
    ]);
    expect(await within(panel).findByText("施工日志证据")).toBeInTheDocument();
    expect(within(panel).getByText("LOG-0001")).toBeInTheDocument();
    expect(within(panel).getByText("WBS 进度填报历史")).toBeInTheDocument();
    expect(within(panel).getByText("第 1 次填报")).toBeInTheDocument();
    expect(within(panel).getByText("工程试验检测证据")).toBeInTheDocument();
    expect(within(panel).getByText("TP-034-H")).toBeInTheDocument();
  });
});

describe("材料实际消耗证据（P1-INTEGRATION-035）", () => {
  async function openEvidence(panel: HTMLElement, code = "T-LATE") {
    fireEvent.click(await within(panel).findByLabelText(`查看 ${code} 现场执行证据`));
  }

  function sourceRow(overrides: Record<string, unknown> = {}) {
    return {
      allocation_id: "al-1",
      inbound_movement_id: "in-1",
      receipt_id: "rc-1",
      allocated_quantity: "5.000",
      status: "active",
      order_id: "po-1",
      order_code: "PO-035-1",
      order_line_id: "",
      procurement_receipt_id: "",
      traceable: true,
      untraceable_reason: "",
      ...overrides,
    };
  }

  function movementRow(
    sources: Record<string, unknown>[] = [sourceRow()],
    overrides: Record<string, unknown> = {},
  ) {
    return {
      movement_id: "mv-1",
      movement_document_id: "doc-1",
      movement_document_code: "ISSUE-035-1",
      warehouse_id: "wh-1",
      warehouse_name: "主材库",
      quantity: "5.000",
      date: "2026-03-10",
      linked_quantity: "5.000",
      allocation_status: "allocated",
      traceable: true,
      untraceable_reason: "",
      sources,
      ...overrides,
    };
  }

  function usageRow(
    movements: Record<string, unknown>[] = [movementRow()],
    overrides: Record<string, unknown> = {},
  ) {
    return {
      usage_record_id: "us-1",
      material_id: "mat-1",
      material_code: "M-035",
      material_name: "钢筋",
      specification: "HRB400",
      unit: "吨",
      usage_location: "A区",
      used_quantity: "5.00",
      issued_quantity: "5.000",
      difference_quantity: "0.000",
      traceable: true,
      untraceable_reason: "",
      movements,
      ...overrides,
    };
  }

  function logRow(usages: Record<string, unknown>[] = [usageRow()]) {
    return {
      site_log_id: "log-1",
      log_no: "LOG-0035",
      log_date: "2026-03-10",
      status: "submitted",
      title: "施工日志",
      construction_location: "A区",
      usages,
    };
  }

  function allocationRow(
    reversals: Record<string, unknown>[] = [],
    overrides: Record<string, unknown> = {},
  ) {
    return {
      record_id: "rec-1",
      site_log_id: "log-1",
      log_no: "LOG-0035",
      log_date: "2026-03-10",
      usage_record_id: "us-1",
      movement_id: "mv-1",
      movement_document_id: "doc-1",
      movement_document_code: "ISSUE-035-1",
      allocation_id: "al-1",
      request_id: "req-1",
      requested_quantity: "5.000",
      material_id: "mat-1",
      material_code: "M-035",
      material_name: "钢筋",
      specification: "HRB400",
      unit: "吨",
      wbs_task_id: "wbs-3",
      wbs_task_code: "3.1",
      wbs_task_name: "主体结构",
      inbound_movement_id: "in-1",
      warehouse_id: "wh-1",
      warehouse_name: "主材库",
      quantity: "5.00",
      unit_price: "100.00",
      tax_rate: "13.00",
      amount: "500.00",
      price_source: "procurement",
      subject_id: "sub-1",
      subject_code: "5401",
      subject_name: "工程施工",
      order_id: "po-1",
      order_code: "PO-035-1",
      order_line_id: "pol-1",
      procurement_receipt_id: "",
      receipt_id: "rc-1",
      note: "",
      created_at: "2026-03-10T08:00:00+00:00",
      reversed_quantity: "0",
      remaining_quantity: "5.00",
      reversed_amount: "0",
      remaining_amount: "500.00",
      reversals,
      ...overrides,
    };
  }

  async function renderWithMaterial(overrides: Record<string, unknown>) {
    apiMocks.getScheduleTaskExecutionEvidence.mockResolvedValue(
      envelope(executionEvidence("p1", "plan-1", "task-late", overrides)),
    );
    await renderWorkspace();
    const panel = openTab("执行偏差分析");
    await openEvidence(panel);
    return panel;
  }

  it("材料消耗证据正常展示", async () => {
    const panel = await renderWithMaterial({
      material_logs: [logRow()],
      material_allocations: [allocationRow()],
      material_allocation_count: 1,
      material_usage_count: 1,
    });
    expect(await within(panel).findByText("材料实际消耗证据")).toBeInTheDocument();
    await waitFor(() => expect(panel.textContent ?? "").toContain("LOG-0035"));
    expect(within(panel).getByText(/材料成本归集记录与冲正历史/)).toBeInTheDocument();
    expect(within(panel).getByText(/采购订单 PO-035-1/)).toBeInTheDocument();
    expect(within(panel).getAllByText("已归集").length).toBeGreaterThan(0);
  });

  it("多条材料使用记录与多条出库流水逐条展示", async () => {
    const panel = await renderWithMaterial({
      material_logs: [
        logRow([
          usageRow(
            [
              movementRow(),
              movementRow([sourceRow()], {
                movement_id: "mv-2",
                movement_document_code: "ISSUE-035-2",
              }),
            ],
            { usage_record_id: "us-1" },
          ),
          usageRow([movementRow()], {
            usage_record_id: "us-2",
            material_name: "钢板",
            material_code: "M-036",
          }),
        ]),
      ],
      material_usage_count: 2,
      material_movement_count: 3,
    });
    await waitFor(() => expect(panel.textContent ?? "").toContain("使用记录 us-1"));
    await waitFor(() => expect(panel.textContent ?? "").toContain("使用记录 us-2"));
    const text = panel.textContent ?? "";
    expect(text).toContain("ISSUE-035-1");
    expect(text).toContain("ISSUE-035-2");
  });

  it("同一出库流水多采购来源分别展示", async () => {
    const panel = await renderWithMaterial({
      material_logs: [
        logRow([
          usageRow([
            movementRow([
              sourceRow(),
              sourceRow({
                allocation_id: "al-2",
                inbound_movement_id: "in-2",
                order_id: "po-2",
                order_code: "PO-035-2",
              }),
            ]),
          ]),
        ]),
      ],
    });
    expect(await within(panel).findByText(/采购订单 PO-035-1/)).toBeInTheDocument();
    expect(within(panel).getByText(/采购订单 PO-035-2/)).toBeInTheDocument();
  });

  it("采购来源缺失时显示采购来源不可追溯", async () => {
    const panel = await renderWithMaterial({
      material_logs: [
        logRow([
          usageRow([
            movementRow([sourceRow({ order_id: "", order_code: "" })]),
          ]),
        ]),
      ],
    });
    expect(await within(panel).findByText(/采购来源不可追溯/)).toBeInTheDocument();
  });

  it("金额不可核实时不显示为 0 元", async () => {
    const panel = await renderWithMaterial({
      material_logs: [logRow()],
      material_allocations: [allocationRow([], { amount: "0", price_source: "" })],
      material_allocation_count: 1,
    });
    await waitFor(() => expect(panel.textContent ?? "").toContain("金额不可核实"));
    expect(panel.textContent ?? "").not.toContain("金额 0.00｜");
  });

  it("部分冲正展示冲正数量、金额与剩余有效", async () => {
    const panel = await renderWithMaterial({
      material_logs: [logRow()],
      material_allocations: [
        allocationRow(
          [
            {
              reversal_id: "rev-1",
              quantity: "2.00",
              amount: "200.00",
              reason: "现场退料",
              unit_price: "100.00",
              tax_rate: "13.00",
              created_at: "2026-03-11T08:00:00+00:00",
            },
          ],
          { reversed_quantity: "2.00", remaining_quantity: "3.00", reversed_amount: "200.00", remaining_amount: "300.00" },
        ),
      ],
      material_allocation_count: 1,
      material_reversal_count: 1,
    });
    expect(await within(panel).findByText(/存在冲正/)).toBeInTheDocument();
    expect(within(panel).getByText(/冲正 rev-1/)).toBeInTheDocument();
    expect(within(panel).getByText(/原因 现场退料/)).toBeInTheDocument();
  });

  it("全部冲正后显示已全部冲正", async () => {
    const panel = await renderWithMaterial({
      material_logs: [logRow()],
      material_allocations: [
        allocationRow(
          [
            {
              reversal_id: "rev-2",
              quantity: "5.00",
              amount: "500.00",
              reason: "全部退回",
              unit_price: "100.00",
              tax_rate: "13.00",
              created_at: "2026-03-12T08:00:00+00:00",
            },
          ],
          { reversed_quantity: "5.00", remaining_quantity: "0.00", reversed_amount: "500.00", remaining_amount: "0.00" },
        ),
      ],
      material_allocation_count: 1,
      material_reversal_count: 1,
    });
    expect(await within(panel).findByText(/已全部冲正/)).toBeInTheDocument();
  });

  it("无材料证据时显示空状态", async () => {
    const panel = await renderWithMaterial({});
    expect(
      await within(panel).findByText("关联 WBS 任务暂无材料实际消耗证据"),
    ).toBeInTheDocument();
    expect(within(panel).getByText(/材料消耗数量不作为工程量或完成率依据/)).toBeInTheDocument();
  });

  it("材料证据查询失败时提供重试", async () => {
    apiMocks.getScheduleTaskExecutionEvidence.mockRejectedValueOnce(
      new Error("材料消耗查询失败"),
    );
    await renderWorkspace();
    const panel = openTab("执行偏差分析");
    await openEvidence(panel);
    expect(await within(panel).findByText(/材料消耗查询失败/)).toBeInTheDocument();
    apiMocks.getScheduleTaskExecutionEvidence.mockResolvedValue(
      envelope(
        executionEvidence("p1", "plan-1", "task-late", {
          material_logs: [logRow()],
          material_allocation_count: 1,
        }),
      ),
    );
    fireEvent.click(within(panel).getByRole("button", { name: "重试查询现场执行证据" }));
    await waitFor(() => expect(panel.textContent ?? "").toContain("LOG-0035"));
  });

  it("项目切换时清空旧材料证据", async () => {
    const panel = await renderWithMaterial({
      material_logs: [logRow()],
      material_allocation_count: 1,
    });
    await waitFor(() => expect(panel.textContent ?? "").toContain("LOG-0035"));
    apiMocks.getScheduleTaskExecutionEvidence.mockImplementation(
      async (projectId: string, planId: string, taskId: string) =>
        envelope(executionEvidence(projectId, planId, taskId, {})),
    );
    fireEvent.change(screen.getByLabelText("选择计划项目"), { target: { value: "p2" } });
    const next = openTab("执行偏差分析");
    expect(await within(next).findByText(/第二项目偏差任务/)).toBeInTheDocument();
    expect(within(next).queryByText(/LOG-0035/)).not.toBeInTheDocument();
  });

  it("任务切换时清空旧材料证据", async () => {
    const panel = await renderWithMaterial({
      material_logs: [logRow()],
      material_allocation_count: 1,
    });
    await waitFor(() => expect(panel.textContent ?? "").toContain("LOG-0035"));
    apiMocks.getScheduleTaskExecutionEvidence.mockImplementation(
      async (projectId: string, planId: string, taskId: string) =>
        envelope(executionEvidence(projectId, planId, taskId, {})),
    );
    await openEvidence(panel, "T-LACK");
    expect(
      await within(panel).findByText("关联 WBS 任务暂无材料实际消耗证据"),
    ).toBeInTheDocument();
    expect(within(panel).queryByText(/LOG-0035/)).not.toBeInTheDocument();
  });

  it("迟到材料证据响应不覆盖当前任务", async () => {
    let releaseFirst: (() => void) | undefined;
    apiMocks.getScheduleTaskExecutionEvidence.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          releaseFirst = () =>
            resolve(
              envelope(
                executionEvidence("p1", "plan-1", "task-late", {
                  material_logs: [logRow()],
                  material_allocation_count: 1,
                }),
              ),
            );
        }),
    );
    await renderWorkspace();
    const panel = openTab("执行偏差分析");
    await openEvidence(panel);
    await openEvidence(panel, "T-LACK");
    expect(
      await within(panel).findByText("关联 WBS 任务暂无材料实际消耗证据"),
    ).toBeInTheDocument();
    releaseFirst?.();
    await waitFor(() =>
      expect(within(panel).queryByText(/LOG-0035/)).not.toBeInTheDocument(),
    );
  });
});

describe("设备实际投入证据（P1-INTEGRATION-036）", () => {
  async function openEvidence(panel: HTMLElement, code = "T-LATE") {
    fireEvent.click(await within(panel).findByLabelText(`查看 ${code} 现场执行证据`));
  }

  function equipmentProfile(overrides: Record<string, unknown> = {}) {
    return {
      equipment_id: "eq-1",
      code: "EQ-036-1",
      name: "塔吊 1 号",
      category: "起重机械",
      model: "QTZ80",
      specification: "80t·m",
      unit: "台",
      status: "in_use",
      location: "A区",
      ownership: "owned",
      owner_unit: "自有",
      ...overrides,
    };
  }

  function equipmentRow(overrides: Record<string, unknown> = {}) {
    return {
      usage_record_id: "eqr-1",
      site_log_id: "log-1",
      log_no: "LOG-0036",
      log_date: "2026-04-01",
      log_title: "主体施工日志",
      equipment_id: "eq-1",
      equipment_name: "塔吊 1 号",
      equipment_no: "EQ-036-1",
      usage_location: "A区三层",
      machine_shift: "1.50",
      usage_hours: "12.00",
      work_status: "正常作业",
      fault_status: "无故障",
      remark: "现场投入",
      profile_status: "linked",
      profile_unavailable_reason: "",
      profile: equipmentProfile(),
      ...overrides,
    };
  }

  function equipmentOverrides(records: Record<string, unknown>[], extra: Record<string, unknown> = {}) {
    return {
      equipment_log_count: new Set(records.map((row) => row.site_log_id)).size,
      equipment_record_count: records.length,
      equipment_count: new Set(records.map((row) => row.equipment_id)).size,
      equipment_linked_profile_count: records.filter((row) => row.profile_status === "linked").length,
      equipment_unlinked_profile_count: records.filter((row) => row.profile_status === "unlinked").length,
      equipment_unavailable_profile_count: records.filter((row) => row.profile_status === "unavailable")
        .length,
      equipment_total_machine_shift: records
        .reduce((total, row) => total + Number(row.machine_shift ?? 0), 0)
        .toFixed(2),
      equipment_total_usage_hours: records
        .reduce((total, row) => total + Number(row.usage_hours ?? 0), 0)
        .toFixed(2),
      equipment_records: records,
      equipment_traceability:
        "设备实际投入按施工日志设备投入记录的显式 WBS 任务关联匹配；台班与使用时长仅为现场记录",
      ...extra,
    };
  }

  async function renderWithEquipment(
    records: Record<string, unknown>[],
    extra: Record<string, unknown> = {},
  ) {
    apiMocks.getScheduleTaskExecutionEvidence.mockResolvedValue(
      envelope(
        executionEvidence("p1", "plan-1", "task-late", equipmentOverrides(records, extra)),
      ),
    );
    await renderWorkspace();
    const panel = openTab("执行偏差分析");
    await openEvidence(panel);
    return panel;
  }

  it("设备投入证据正常展示日志、设备与状态", async () => {
    const panel = await renderWithEquipment([equipmentRow()]);
    expect(await within(panel).findByText("设备实际投入证据")).toBeInTheDocument();
    await waitFor(() => expect(panel.textContent ?? "").toContain("LOG-0036"));
    const text = panel.textContent ?? "";
    expect(text).toContain("投入记录 eqr-1");
    expect(text).toContain("设备编号 EQ-036-1");
    expect(text).toContain("设备名称 塔吊 1 号");
    expect(text).toContain("使用地点 A区三层");
    expect(text).toContain("工作状态 正常作业");
    expect(text).toContain("故障状态 无故障");
    expect(text).toContain("备注 现场投入");
    expect(within(panel).getAllByText(/已关联设备档案/).length).toBeGreaterThan(0);
    expect(text).toContain("不作为工程量");
  });

  it("多条设备投入记录逐条展示", async () => {
    const panel = await renderWithEquipment([
      equipmentRow(),
      equipmentRow({
        usage_record_id: "eqr-2",
        equipment_id: "eq-2",
        equipment_name: "挖掘机",
        equipment_no: "EQ-036-2",
        profile: equipmentProfile({ equipment_id: "eq-2", code: "EQ-036-2", name: "挖掘机" }),
      }),
    ]);
    await waitFor(() => expect(panel.textContent ?? "").toContain("投入记录 eqr-1"));
    await waitFor(() => expect(panel.textContent ?? "").toContain("投入记录 eqr-2"));
    expect(within(panel).getAllByText(/已关联设备档案/).length).toBeGreaterThan(1);
  });

  it("多施工日志分组展示", async () => {
    const panel = await renderWithEquipment([
      equipmentRow(),
      equipmentRow({
        usage_record_id: "eqr-3",
        site_log_id: "log-2",
        log_no: "LOG-0037",
        log_date: "2026-04-02",
        log_title: "二次施工日志",
        equipment_id: "eq-2",
        equipment_name: "汽车吊",
        equipment_no: "EQ-036-2",
        profile: equipmentProfile({ equipment_id: "eq-2", code: "EQ-036-2", name: "汽车吊" }),
      }),
    ]);
    await waitFor(() => expect(panel.textContent ?? "").toContain("LOG-0036"));
    expect(panel.textContent ?? "").toContain("LOG-0037");
    expect(
      within(panel).getByText(/涉及设备数量/).parentElement?.textContent,
    ).toContain("2");
  });

  it("台班与使用时长按原精度展示", async () => {
    const panel = await renderWithEquipment([
      equipmentRow({ machine_shift: "0.75", usage_hours: "7.25" }),
    ]);
    await waitFor(() => expect(panel.textContent ?? "").toContain("使用台班 0.75"));
    const text = panel.textContent ?? "";
    expect(text).toContain("使用时长 7.25");
    expect(text).toContain("0.75");
    expect(within(panel).getByText(/使用台班合计/).parentElement?.textContent).toContain("0.75");
  });

  it("未关联设备档案时显示提示", async () => {
    const panel = await renderWithEquipment([
      equipmentRow({
        equipment_id: null,
        profile_status: "unlinked",
        profile: null,
        profile_unavailable_reason: "投入记录未关联设备档案",
      }),
    ]);
    expect(
      await within(panel).findByText(/未关联设备档案：投入记录未关联设备档案/),
    ).toBeInTheDocument();
  });

  it("设备档案不存在时显示不可查询原因", async () => {
    const panel = await renderWithEquipment([
      equipmentRow({
        profile_status: "unlinked",
        profile: null,
        profile_unavailable_reason: "设备档案不存在或不属于当前项目",
      }),
    ]);
    expect(
      await within(panel).findByText(/未关联设备档案：设备档案不存在或不属于当前项目/),
    ).toBeInTheDocument();
  });

  it("设备档案查询异常时显示暂不可查询", async () => {
    const panel = await renderWithEquipment([
      equipmentRow({
        profile_status: "unavailable",
        profile: null,
        profile_unavailable_reason: "设备档案暂不可查询：设备仓储不可用",
      }),
    ]);
    expect(await within(panel).findByText(/设备档案暂不可查询/)).toBeInTheDocument();
    expect(panel.textContent ?? "").toContain("设备仓储不可用");
  });

  it("无设备投入证据时显示空状态", async () => {
    const panel = await renderWithEquipment([], {
      equipment_traceability:
        "未找到关联 WBS 任务 3.1 的设备投入记录；设备投入台班与时长不作为工程量或完成率依据",
    });
    expect(
      await within(panel).findByText("关联 WBS 任务暂无设备实际投入证据"),
    ).toBeInTheDocument();
  });

  it("设备证据查询失败时提供重试", async () => {
    apiMocks.getScheduleTaskExecutionEvidence.mockRejectedValueOnce(
      new Error("设备投入查询失败"),
    );
    await renderWorkspace();
    const panel = openTab("执行偏差分析");
    await openEvidence(panel);
    expect(await within(panel).findByText(/设备投入查询失败/)).toBeInTheDocument();
    apiMocks.getScheduleTaskExecutionEvidence.mockResolvedValue(
      envelope(
        executionEvidence("p1", "plan-1", "task-late", equipmentOverrides([equipmentRow()])),
      ),
    );
    fireEvent.click(within(panel).getByRole("button", { name: "重试查询现场执行证据" }));
    await waitFor(() => expect(panel.textContent ?? "").toContain("LOG-0036"));
  });

  it("项目切换时清空旧设备证据", async () => {
    const panel = await renderWithEquipment([equipmentRow()]);
    await waitFor(() => expect(panel.textContent ?? "").toContain("LOG-0036"));
    apiMocks.getScheduleTaskExecutionEvidence.mockImplementation(
      async (projectId: string, planId: string, taskId: string) =>
        envelope(executionEvidence(projectId, planId, taskId, {})),
    );
    fireEvent.change(screen.getByLabelText("选择计划项目"), { target: { value: "p2" } });
    const next = openTab("执行偏差分析");
    expect(await within(next).findByText(/第二项目偏差任务/)).toBeInTheDocument();
    expect(within(next).queryByText(/LOG-0036/)).not.toBeInTheDocument();
  });

  it("任务切换时清空旧设备证据", async () => {
    const panel = await renderWithEquipment([equipmentRow()]);
    await waitFor(() => expect(panel.textContent ?? "").toContain("LOG-0036"));
    apiMocks.getScheduleTaskExecutionEvidence.mockImplementation(
      async (projectId: string, planId: string, taskId: string) =>
        envelope(executionEvidence(projectId, planId, taskId, {})),
    );
    await openEvidence(panel, "T-LACK");
    expect(
      await within(panel).findByText("关联 WBS 任务暂无设备实际投入证据"),
    ).toBeInTheDocument();
    expect(within(panel).queryByText(/LOG-0036/)).not.toBeInTheDocument();
  });

  it("迟到设备证据响应不覆盖当前任务", async () => {
    let releaseFirst: (() => void) | undefined;
    apiMocks.getScheduleTaskExecutionEvidence.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          releaseFirst = () =>
            resolve(
              envelope(
                executionEvidence(
                  "p1",
                  "plan-1",
                  "task-late",
                  equipmentOverrides([equipmentRow()]),
                ),
              ),
            );
        }),
    );
    await renderWorkspace();
    const panel = openTab("执行偏差分析");
    await openEvidence(panel);
    await openEvidence(panel, "T-LACK");
    expect(
      await within(panel).findByText("关联 WBS 任务暂无设备实际投入证据"),
    ).toBeInTheDocument();
    releaseFirst?.();
    await waitFor(() =>
      expect(within(panel).queryByText(/LOG-0036/)).not.toBeInTheDocument(),
    );
  });

  it("未关联 WBS 的设备投入不归入计划任务", async () => {
    const panel = await renderWithEquipment([], {
      equipment_record_count: 0,
      equipment_records: [],
      equipment_traceability:
        "未找到关联 WBS 任务 3.1 的设备投入记录；未关联 WBS 的设备投入记录不计入任何计划任务",
    });
    expect(
      await within(panel).findByText("关联 WBS 任务暂无设备实际投入证据"),
    ).toBeInTheDocument();
    expect(panel.textContent ?? "").toContain("未关联 WBS 的设备投入记录不计入任何计划任务");
  });

  it("032—035 既有分区无回归", async () => {
    const panel = await renderWithEquipment([equipmentRow()], {
      testing_plans: [
        {
          plan_id: "tp-1",
          plan_no: "TP-036",
          wbs_task_id: "wbs-1",
          wbs_task_code: "3.1",
          test_category: "混凝土",
          test_item: "抗压强度",
          status: "active",
          samples: [],
        },
      ],
      material_logs: [
        {
          site_log_id: "log-1",
          log_no: "LOG-0036",
          log_date: "2026-04-01",
          status: "submitted",
          title: "主体施工日志",
          construction_location: "A区",
          usages: [],
        },
      ],
      material_site_log_count: 1,
    });
    expect(await within(panel).findByText("施工日志证据")).toBeInTheDocument();
    expect(within(panel).getByText("WBS 进度填报历史")).toBeInTheDocument();
    expect(within(panel).getByText("工程试验检测证据")).toBeInTheDocument();
    expect(within(panel).getByText("材料实际消耗证据")).toBeInTheDocument();
    expect(within(panel).getByText("设备实际投入证据")).toBeInTheDocument();
    expect(panel.textContent ?? "").toContain("TP-036");
  });
});

describe("劳务实际投入证据（P1-INTEGRATION-037）", () => {
  async function openEvidence(panel: HTMLElement, code = "T-LATE") {
    fireEvent.click(await within(panel).findByLabelText(`查看 ${code} 现场执行证据`));
  }

  function laborCompany(overrides: Record<string, unknown> = {}) {
    return {
      company_id: "co-1",
      code: "LC-037",
      name: "宏建劳务",
      credit_code: "910000000000000001",
      qualification_level: "劳务分包一级",
      status: "active",
      ...overrides,
    };
  }

  function laborTeam(overrides: Record<string, unknown> = {}) {
    return {
      team_id: "tm-1",
      code: "TM-037",
      name: "钢筋一班",
      company_id: "co-1",
      leader: "班组长",
      trade: "钢筋工",
      work_area: "A区",
      status: "active",
      ...overrides,
    };
  }

  function laborRow(overrides: Record<string, unknown> = {}) {
    return {
      usage_record_id: "lbr-1",
      site_log_id: "log-1",
      log_no: "LOG-0037",
      log_date: "2026-05-03",
      log_title: "主体施工日志",
      company_id: "co-1",
      labor_company: "宏建劳务",
      team_id: "tm-1",
      team: "钢筋一班",
      trade: "钢筋工",
      attendance_count: 12,
      working_count: 10,
      absence_count: 2,
      work_content: "三层梁板钢筋绑扎",
      remark: "现场记录",
      company_profile_status: "linked",
      company_unavailable_reason: "",
      company_profile: laborCompany(),
      team_profile_status: "linked",
      team_unavailable_reason: "",
      team_profile: laborTeam(),
      ...overrides,
    };
  }

  function laborOverrides(records: Record<string, unknown>[], extra: Record<string, unknown> = {}) {
    return {
      labor_log_count: new Set(records.map((row) => row.site_log_id)).size,
      labor_record_count: records.length,
      labor_company_count: new Set(records.map((row) => row.company_id).filter(Boolean)).size,
      labor_team_count: new Set(records.map((row) => row.team_id).filter(Boolean)).size,
      labor_trade_count: new Set(records.map((row) => row.trade).filter(Boolean)).size,
      labor_total_attendance_count: records.reduce(
        (total, row) => total + Number(row.attendance_count ?? 0),
        0,
      ),
      labor_total_working_count: records.reduce(
        (total, row) => total + Number(row.working_count ?? 0),
        0,
      ),
      labor_total_absence_count: records.reduce(
        (total, row) => total + Number(row.absence_count ?? 0),
        0,
      ),
      labor_linked_company_count: records.filter((row) => row.company_profile_status === "linked")
        .length,
      labor_unlinked_company_count: records.filter((row) => row.company_profile_status === "unlinked")
        .length,
      labor_unavailable_company_count: records.filter(
        (row) => row.company_profile_status === "unavailable",
      ).length,
      labor_linked_team_count: records.filter((row) => row.team_profile_status === "linked").length,
      labor_unlinked_team_count: records.filter((row) => row.team_profile_status === "unlinked")
        .length,
      labor_unavailable_team_count: records.filter((row) => row.team_profile_status === "unavailable")
        .length,
      labor_records: records,
      labor_traceability:
        "劳务实际投入按施工日志人员投入记录的显式 WBS 任务关联匹配；人数仅为现场记录",
      ...extra,
    };
  }

  async function renderWithLabor(
    records: Record<string, unknown>[],
    extra: Record<string, unknown> = {},
  ) {
    apiMocks.getScheduleTaskExecutionEvidence.mockResolvedValue(
      envelope(executionEvidence("p1", "plan-1", "task-late", laborOverrides(records, extra))),
    );
    await renderWorkspace();
    const panel = openTab("执行偏差分析");
    await openEvidence(panel);
    return panel;
  }

  it("劳务投入证据正常展示日志、公司、班组与工种", async () => {
    const panel = await renderWithLabor([laborRow()]);
    expect(await within(panel).findByText("劳务实际投入证据")).toBeInTheDocument();
    await waitFor(() => expect(panel.textContent ?? "").toContain("LOG-0037"));
    const text = panel.textContent ?? "";
    expect(text).toContain("投入记录 lbr-1");
    expect(text).toContain("劳务公司 宏建劳务");
    expect(text).toContain("班组 钢筋一班");
    expect(text).toContain("工种 钢筋工");
    expect(text).toContain("工作内容 三层梁板钢筋绑扎");
    expect(text).toContain("备注 现场记录");
    expect(within(panel).getAllByText(/已关联劳务公司档案/).length).toBeGreaterThan(0);
    expect(within(panel).getAllByText(/已关联劳务班组档案/).length).toBeGreaterThan(0);
    expect(text).toContain("不作为正式考勤");
  });

  it("人数按原始值展示", async () => {
    const panel = await renderWithLabor([
      laborRow({ attendance_count: 17, working_count: 15, absence_count: 2 }),
    ]);
    await waitFor(() => expect(panel.textContent ?? "").toContain("出勤人数 17"));
    const text = panel.textContent ?? "";
    expect(text).toContain("在岗人数 15");
    expect(text).toContain("缺勤人数 2");
    expect(
      within(panel).getByText(/出勤人数合计/).parentElement?.textContent,
    ).toContain("17");
  });

  it("多班组多工种记录逐条展示", async () => {
    const panel = await renderWithLabor([
      laborRow(),
      laborRow({
        usage_record_id: "lbr-2",
        team_id: "tm-2",
        team: "木工一班",
        trade: "木工",
        attendance_count: 8,
        working_count: 7,
        absence_count: 1,
        team_profile: laborTeam({ team_id: "tm-2", code: "TM-038", name: "木工一班", trade: "木工" }),
      }),
    ]);
    await waitFor(() => expect(panel.textContent ?? "").toContain("投入记录 lbr-1"));
    await waitFor(() => expect(panel.textContent ?? "").toContain("投入记录 lbr-2"));
    const text = panel.textContent ?? "";
    expect(text).toContain("工种 木工");
    expect(
      within(panel).getByText(/涉及班组数量/).parentElement?.textContent,
    ).toContain("2");
  });

  it("多施工日志分组展示", async () => {
    const panel = await renderWithLabor([
      laborRow(),
      laborRow({
        usage_record_id: "lbr-3",
        site_log_id: "log-2",
        log_no: "LOG-0038",
        log_date: "2026-05-04",
        log_title: "二次施工日志",
      }),
    ]);
    await waitFor(() => expect(panel.textContent ?? "").toContain("LOG-0037"));
    expect(panel.textContent ?? "").toContain("LOG-0038");
    expect(
      within(panel).getByText(/劳务投入记录数量/).parentElement?.textContent,
    ).toContain("2");
  });

  it("未关联劳务组织时显示提示", async () => {
    const panel = await renderWithLabor([
      laborRow({
        company_id: null,
        team_id: null,
        company_profile_status: "unlinked",
        company_profile: null,
        company_unavailable_reason: "投入记录未关联劳务公司档案",
        team_profile_status: "unlinked",
        team_profile: null,
        team_unavailable_reason: "投入记录未关联劳务班组档案",
      }),
    ]);
    expect(
      await within(panel).findByText(/未关联劳务公司档案：投入记录未关联劳务公司档案/),
    ).toBeInTheDocument();
    expect(
      within(panel).getByText(/未关联劳务班组档案：投入记录未关联劳务班组档案/),
    ).toBeInTheDocument();
  });

  it("组织档案缺失时显示不存在原因", async () => {
    const panel = await renderWithLabor([
      laborRow({
        company_profile_status: "unlinked",
        company_profile: null,
        company_unavailable_reason: "劳务公司档案不存在或不属于当前项目",
        team_profile_status: "unlinked",
        team_profile: null,
        team_unavailable_reason: "劳务班组档案不存在或不属于当前项目",
      }),
    ]);
    expect(
      await within(panel).findByText(/未关联劳务公司档案：劳务公司档案不存在或不属于当前项目/),
    ).toBeInTheDocument();
    expect(
      within(panel).getByText(/未关联劳务班组档案：劳务班组档案不存在或不属于当前项目/),
    ).toBeInTheDocument();
  });

  it("组织查询异常时显示暂不可查询", async () => {
    const panel = await renderWithLabor([
      laborRow({
        company_profile_status: "unavailable",
        company_profile: null,
        company_unavailable_reason: "劳务公司档案暂不可查询：劳务公司仓储不可用",
        team_profile_status: "unavailable",
        team_profile: null,
        team_unavailable_reason: "劳务班组档案暂不可查询：劳务班组仓储不可用",
      }),
    ]);
    expect(
      await within(panel).findByText(/劳务公司档案暂不可查询：劳务公司仓储不可用/),
    ).toBeInTheDocument();
    expect(
      within(panel).getByText(/劳务班组档案暂不可查询：劳务班组仓储不可用/),
    ).toBeInTheDocument();
    expect(panel.textContent ?? "").toContain("投入记录 lbr-1");
  });

  it("无劳务证据时显示空状态", async () => {
    const panel = await renderWithLabor([], {
      labor_traceability:
        "未找到关联 WBS 任务 3.1 的劳务投入记录；施工日志人数不作为正式考勤或工资结算依据",
    });
    expect(
      await within(panel).findByText("关联 WBS 任务暂无劳务实际投入证据"),
    ).toBeInTheDocument();
  });

  it("劳务证据查询失败时提供重试", async () => {
    apiMocks.getScheduleTaskExecutionEvidence.mockRejectedValueOnce(
      new Error("劳务投入查询失败"),
    );
    await renderWorkspace();
    const panel = openTab("执行偏差分析");
    await openEvidence(panel);
    expect(await within(panel).findByText(/劳务投入查询失败/)).toBeInTheDocument();
    apiMocks.getScheduleTaskExecutionEvidence.mockResolvedValue(
      envelope(executionEvidence("p1", "plan-1", "task-late", laborOverrides([laborRow()]))),
    );
    fireEvent.click(within(panel).getByRole("button", { name: "重试查询现场执行证据" }));
    await waitFor(() => expect(panel.textContent ?? "").toContain("LOG-0037"));
  });

  it("项目切换时清空旧劳务证据", async () => {
    const panel = await renderWithLabor([laborRow()]);
    await waitFor(() => expect(panel.textContent ?? "").toContain("LOG-0037"));
    apiMocks.getScheduleTaskExecutionEvidence.mockImplementation(
      async (projectId: string, planId: string, taskId: string) =>
        envelope(executionEvidence(projectId, planId, taskId, {})),
    );
    fireEvent.change(screen.getByLabelText("选择计划项目"), { target: { value: "p2" } });
    const next = openTab("执行偏差分析");
    expect(await within(next).findByText(/第二项目偏差任务/)).toBeInTheDocument();
    expect(within(next).queryByText(/LOG-0037/)).not.toBeInTheDocument();
  });

  it("任务切换时清空旧劳务证据", async () => {
    const panel = await renderWithLabor([laborRow()]);
    await waitFor(() => expect(panel.textContent ?? "").toContain("LOG-0037"));
    apiMocks.getScheduleTaskExecutionEvidence.mockImplementation(
      async (projectId: string, planId: string, taskId: string) =>
        envelope(executionEvidence(projectId, planId, taskId, {})),
    );
    await openEvidence(panel, "T-LACK");
    expect(
      await within(panel).findByText("关联 WBS 任务暂无劳务实际投入证据"),
    ).toBeInTheDocument();
    expect(within(panel).queryByText(/LOG-0037/)).not.toBeInTheDocument();
  });

  it("计划切换时清空旧劳务证据", async () => {
    const extraPlan = { ...plan1, id: "plan-3", code: "PLAN-3", name: "第三计划" };
    apiMocks.listSchedulePlans.mockResolvedValue(listed([plan1, extraPlan]));
    const panel = await renderWithLabor([laborRow()]);
    await waitFor(() => expect(panel.textContent ?? "").toContain("LOG-0037"));
    apiMocks.getScheduleTaskExecutionEvidence.mockImplementation(
      async (projectId: string, planId: string, taskId: string) =>
        envelope(executionEvidence(projectId, planId, taskId, {})),
    );
    fireEvent.change(screen.getByLabelText("选择施工计划"), { target: { value: "plan-3" } });
    await waitFor(() => expect(within(panel).queryByText(/LOG-0037/)).not.toBeInTheDocument());
  });

  it("迟到劳务证据响应不覆盖当前任务", async () => {
    let releaseFirst: (() => void) | undefined;
    apiMocks.getScheduleTaskExecutionEvidence.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          releaseFirst = () =>
            resolve(
              envelope(
                executionEvidence("p1", "plan-1", "task-late", laborOverrides([laborRow()])),
              ),
            );
        }),
    );
    await renderWorkspace();
    const panel = openTab("执行偏差分析");
    await openEvidence(panel);
    await openEvidence(panel, "T-LACK");
    expect(
      await within(panel).findByText("关联 WBS 任务暂无劳务实际投入证据"),
    ).toBeInTheDocument();
    releaseFirst?.();
    await waitFor(() => expect(within(panel).queryByText(/LOG-0037/)).not.toBeInTheDocument());
  });

  it("032—036 既有分区无回归", async () => {
    const panel = await renderWithLabor([laborRow()], {
      equipment_records: [
        {
          usage_record_id: "eqr-1",
          site_log_id: "log-1",
          log_no: "LOG-0036",
          log_date: "2026-04-01",
          log_title: "设备施工日志",
          equipment_id: "eq-1",
          equipment_name: "塔吊 1 号",
          equipment_no: "EQ-036-1",
          usage_location: "A区",
          machine_shift: "1.50",
          usage_hours: "12.00",
          work_status: "正常作业",
          fault_status: "无故障",
          remark: "",
          profile_status: "linked",
          profile_unavailable_reason: "",
          profile: null,
        },
      ],
      equipment_record_count: 1,
      equipment_log_count: 1,
    });
    expect(await within(panel).findByText("施工日志证据")).toBeInTheDocument();
    expect(within(panel).getByText("WBS 进度填报历史")).toBeInTheDocument();
    expect(within(panel).getByText("工程试验检测证据")).toBeInTheDocument();
    expect(within(panel).getByText("材料实际消耗证据")).toBeInTheDocument();
    expect(within(panel).getByText("设备实际投入证据")).toBeInTheDocument();
    expect(within(panel).getByText("劳务实际投入证据")).toBeInTheDocument();
    expect(panel.textContent ?? "").toContain("EQ-036-1");
  });
});

describe("施工计划 API Client 状态筛选契约", () => {  it("listSchedulePlans 在真实请求 URL 中携带 status 参数", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => listed([plan1]),
    } as unknown as Response);
    vi.stubGlobal("fetch", fetchMock);
    const { listSchedulePlans } = await vi.importActual<
      typeof import("@/lib/api-client")
    >("@/lib/api-client");

    const response = await listSchedulePlans("p1", {
      search: "主体",
      status: "published",
      page: 1,
      limit: 20,
    });

    const requestUrl = new URL(String(fetchMock.mock.calls[0][0]), "http://localhost");
    expect(requestUrl.pathname).toBe("/api/v1/projects/p1/schedule/plans");
    expect(requestUrl.searchParams.get("status")).toBe("published");
    expect(requestUrl.searchParams.get("search")).toBe("主体");
    expect(requestUrl.searchParams.get("page")).toBe("1");
    expect(response.data).toEqual([plan1]);
  });
});

describe("安全检查与隐患整改证据（P1-INTEGRATION-038）", () => {
  async function openEvidence(panel: HTMLElement, code = "T-LATE") {
    fireEvent.click(await within(panel).findByLabelText(`查看 ${code} 现场执行证据`));
  }

  function safetyInspection(overrides: Record<string, unknown> = {}) {
    return {
      inspection_id: "ins-1",
      inspection_code: "SIN-038-0001",
      title: "主体结构安全综合检查",
      inspection_type: "comprehensive",
      area: "主体结构区",
      location: "三层东侧",
      inspector: "安全员王五",
      inspected_at: "2026-06-01T09:00:00+00:00",
      content: "临边防护：qualified；安全网挂设：unqualified（破损未更换）",
      item_count: 2,
      unqualified_item_count: 1,
      result: "unqualified",
      issue_count: 1,
      site_log_id: null,
      hazard_id: null,
      ...overrides,
    };
  }

  function safetyRectification(overrides: Record<string, unknown> = {}) {
    return {
      rectification_id: "rec-1",
      rectification_code: "SRC-038-0001",
      responsible_unit: "土建一队",
      responsible_person: "张三",
      requirement: "补齐临边防护栏杆并更换破损安全网",
      measures: "加装 1.2m 高防护栏杆",
      deadline: "2026-06-18",
      status: "pending",
      completed_at: null,
      completion_description: "",
      completion_result: "",
      returned_count: 0,
      return_reason: "",
      ...overrides,
    };
  }

  function safetyReview(overrides: Record<string, unknown> = {}) {
    return {
      review_id: "rev-1",
      review_code: "SRV-038-0001",
      rectification_id: "rec-1",
      reviewer: "复查员赵六",
      reviewed_at: "2026-06-12",
      result: "passed",
      opinion: "复查通过",
      ...overrides,
    };
  }

  function safetyIssue(overrides: Record<string, unknown> = {}) {
    return {
      issue_id: "iss-1",
      issue_code: "SIS-038-0001",
      title: "临边防护栏杆缺失",
      issue_type: "fall",
      description: "防护栏杆缺失一段，安全网破损",
      severity: "major",
      location: "三层临边",
      status: "rectifying",
      responsible_unit: "土建一队",
      responsible_person: "张三",
      rectification_deadline: "2026-06-20",
      discovered_at: "2026-06-01",
      inspection_id: "ins-1",
      inspection_code: "SIN-038-0001",
      hazard_id: null,
      closed_at: null,
      closed_by_review: false,
      rectifications: [safetyRectification()],
      reviews: [],
      ...overrides,
    };
  }

  function safetyOverrides(
    inspections: Record<string, unknown>[],
    issues: Record<string, unknown>[],
    extra: Record<string, unknown> = {},
  ) {
    const rectificationStatuses = issues.flatMap(
      (issue) => (issue.rectifications as Record<string, unknown>[]).map((row) => row.status),
    );
    const reviewRows = issues.flatMap(
      (issue) => issue.reviews as Record<string, unknown>[],
    );
    return {
      safety_inspection_count: inspections.length,
      safety_unqualified_inspection_count: inspections.filter(
        (row) => row.result === "unqualified",
      ).length,
      safety_issue_count: issues.length,
      safety_closed_issue_count: issues.filter((row) => row.status === "closed").length,
      safety_open_issue_count: issues.filter((row) => row.status !== "closed").length,
      safety_rectification_count: rectificationStatuses.length,
      safety_submitted_rectification_count: rectificationStatuses.filter(
        (status) => status === "submitted",
      ).length,
      safety_passed_rectification_count: rectificationStatuses.filter(
        (status) => status === "passed",
      ).length,
      safety_review_count: reviewRows.length,
      safety_passed_review_count: reviewRows.filter((row) => row.result === "passed").length,
      safety_inspections: inspections,
      safety_issues: issues,
      safety_traceability:
        "安全检查与安全隐患按显式 WBS 任务关联匹配；检查通过不代表隐患已整改，提交整改不代表复查通过",
      ...extra,
    };
  }

  async function renderWithSafety(
    inspections: Record<string, unknown>[],
    issues: Record<string, unknown>[],
    extra: Record<string, unknown> = {},
  ) {
    apiMocks.getScheduleTaskExecutionEvidence.mockResolvedValue(
      envelope(
        executionEvidence("p1", "plan-1", "task-late", safetyOverrides(inspections, issues, extra)),
      ),
    );
    await renderWorkspace();
    const panel = openTab("执行偏差分析");
    await openEvidence(panel);
    return panel;
  }

  it("安全检查与隐患证据正常展示", async () => {
    const panel = await renderWithSafety([safetyInspection()], [safetyIssue()]);
    expect(await within(panel).findByText("安全检查与隐患整改证据")).toBeInTheDocument();
    await waitFor(() => expect(panel.textContent ?? "").toContain("SIN-038-0001"));
    const text = panel.textContent ?? "";
    expect(text).toContain("检查人员 安全员王五");
    expect(text).toContain("检查区域 主体结构区");
    expect(text).toContain("检查内容 临边防护：qualified");
    expect(text).toContain("检查结论：不合格（检查记录原始结论）");
    expect(text).toContain("SIS-038-0001");
    expect(text).toContain("隐患描述 防护栏杆缺失一段，安全网破损");
    expect(text).toContain("较大隐患");
    expect(text).toContain("整改责任单位 土建一队");
    expect(text).toContain("整改要求 补齐临边防护栏杆并更换破损安全网");
    expect(text).toContain("整改期限 2026-06-18");
    expect(text).toContain("来源记录 iss-1");
    expect(text).toContain("暂无复查记录");
    expect(text).toContain("不作为安全合格依据");
  });

  it("多条安全检查记录分别展示", async () => {
    const panel = await renderWithSafety(
      [
        safetyInspection(),
        safetyInspection({
          inspection_id: "ins-2",
          inspection_code: "SIN-038-0002",
          title: "日常巡查",
          inspection_type: "daily",
          result: "qualified",
          unqualified_item_count: 0,
        }),
      ],
      [],
    );
    await waitFor(() => expect(panel.textContent ?? "").toContain("SIN-038-0002"));
    const text = panel.textContent ?? "";
    expect(text).toContain("SIN-038-0001");
    expect(text).toContain("日常检查");
    expect(text).toContain("检查结论：合格（检查记录原始结论）");
    expect(
      within(panel).getByText(/安全检查记录数量/).parentElement?.textContent,
    ).toContain("2");
  });

  it("多个隐患及各自整改记录分别展示", async () => {
    const panel = await renderWithSafety(
      [],
      [
        safetyIssue(),
        safetyIssue({
          issue_id: "iss-2",
          issue_code: "SIS-038-0002",
          title: "配电箱未上锁",
          issue_type: "electric",
          severity: "critical",
          rectifications: [
            safetyRectification({
              rectification_id: "rec-2",
              rectification_code: "SRC-038-0002",
              requirement: "配电箱加锁并设置警示标识",
              responsible_unit: "机电队",
            }),
          ],
        }),
      ],
    );
    await waitFor(() => expect(panel.textContent ?? "").toContain("SIS-038-0002"));
    const text = panel.textContent ?? "";
    expect(text).toContain("重大隐患");
    expect(text).toContain("SRC-038-0001");
    expect(text).toContain("SRC-038-0002");
    expect(text).toContain("机电队");
    expect(
      within(panel).getByText(/安全隐患数量/).parentElement?.textContent,
    ).toContain("2");
  });

  it("整改中隐患显示为未闭环", async () => {
    const panel = await renderWithSafety([], [safetyIssue()]);
    await waitFor(() => expect(panel.textContent ?? "").toContain("SIS-038-0001"));
    const text = panel.textContent ?? "";
    expect(text).toContain("整改状态 整改中");
    expect(text).toContain("未闭环");
    expect(text).not.toContain("已复查闭环");
    expect(text).toContain("暂无复查记录");
  });

  it("待复查隐患不显示为闭环", async () => {
    const panel = await renderWithSafety(
      [],
      [
        safetyIssue({
          status: "pending_review",
          rectifications: [
            safetyRectification({
              status: "submitted",
              completed_at: "2026-06-10T10:00:00+00:00",
              completion_description: "已补齐防护栏杆并更换安全网",
              completion_result: "符合规范要求",
            }),
          ],
        }),
      ],
    );
    await waitFor(() => expect(panel.textContent ?? "").toContain("SIS-038-0001"));
    const text = panel.textContent ?? "";
    expect(text).toContain("整改状态 待复查");
    expect(text).toContain("已提交整改结果（待复查）");
    expect(text).toContain("完成时间 2026-06-10 10:00");
    expect(text).toContain("未闭环");
    expect(text).not.toContain("已复查闭环");
    expect(text).toContain("已提交待复查整改数量");
  });

  it("复查通过后显示整改状态与复查结果", async () => {
    const panel = await renderWithSafety(
      [safetyInspection()],
      [
        safetyIssue({
          status: "closed",
          closed_at: "2026-06-12T09:00:00+00:00",
          closed_by_review: true,
          rectifications: [safetyRectification({ status: "passed" })],
          reviews: [safetyReview()],
        }),
      ],
    );
    await waitFor(() => expect(panel.textContent ?? "").toContain("SRV-038-0001"));
    const text = panel.textContent ?? "";
    expect(text).toContain("已复查闭环");
    expect(text).toContain("复查通过");
    expect(text).toContain("复查意见 复查通过");
    expect(text).toContain("复查人 复查员赵六");
    expect(text).toContain("来源复查记录 rev-1");
    expect(
      within(panel).getByText(/复查通过数量/).parentElement?.textContent,
    ).toContain("1");
  });

  it("复查未通过时不显示为闭环", async () => {
    const panel = await renderWithSafety(
      [],
      [
        safetyIssue({
          status: "rectifying",
          rectifications: [safetyRectification({ status: "failed" })],
          reviews: [
            safetyReview({ result: "failed", opinion: "防护高度不足，退回整改" }),
          ],
        }),
      ],
    );
    await waitFor(() => expect(panel.textContent ?? "").toContain("SRV-038-0001"));
    const text = panel.textContent ?? "";
    expect(text).toContain("复查未通过");
    expect(text).toContain("防护高度不足，退回整改");
    expect(text).toContain("未闭环");
    expect(text).not.toContain("已复查闭环");
  });

  it("无安全检查与隐患记录时显示空状态", async () => {
    const panel = await renderWithSafety([], [], {
      safety_traceability:
        "未找到关联 WBS 任务 3.1 的安全检查与安全隐患记录；缺少记录不代表该任务安全合格",
    });
    expect(
      await within(panel).findByText("关联 WBS 任务暂无安全检查记录"),
    ).toBeInTheDocument();
    expect(within(panel).getByText("关联 WBS 任务暂无安全隐患记录")).toBeInTheDocument();
    expect(panel.textContent ?? "").toContain("缺少记录不代表该任务安全合格");
  });

  it("未关联状态显示未找到关联 WBS 任务", async () => {
    apiMocks.getScheduleTaskExecutionEvidence.mockResolvedValue(
      envelope(executionEvidence("p1", "plan-1", "task-late", {})),
    );
    await renderWorkspace();
    const panel = openTab("执行偏差分析");
    await openEvidence(panel);
    await waitFor(() =>
      expect(panel.textContent ?? "").toContain("未找到关联 WBS 任务 3.1 的安全检查与安全隐患记录"),
    );
    expect(
      within(panel).getByText("关联 WBS 任务暂无安全检查记录"),
    ).toBeInTheDocument();
  });

  it("查询失败时提供重试入口", async () => {
    apiMocks.getScheduleTaskExecutionEvidence.mockRejectedValueOnce(
      new Error("安全检查查询失败"),
    );
    await renderWorkspace();
    const panel = openTab("执行偏差分析");
    await openEvidence(panel);
    expect(await within(panel).findByText(/安全检查查询失败/)).toBeInTheDocument();
    apiMocks.getScheduleTaskExecutionEvidence.mockResolvedValue(
      envelope(
        executionEvidence(
          "p1",
          "plan-1",
          "task-late",
          safetyOverrides([safetyInspection()], [safetyIssue()]),
        ),
      ),
    );
    fireEvent.click(within(panel).getByRole("button", { name: "重试查询现场执行证据" }));
    await waitFor(() => expect(panel.textContent ?? "").toContain("SIN-038-0001"));
  });

  it("项目切换时清空旧安全证据", async () => {
    const panel = await renderWithSafety([safetyInspection()], [safetyIssue()]);
    await waitFor(() => expect(panel.textContent ?? "").toContain("SIN-038-0001"));
    apiMocks.getScheduleTaskExecutionEvidence.mockImplementation(
      async (projectId: string, planId: string, taskId: string) =>
        envelope(executionEvidence(projectId, planId, taskId, {})),
    );
    fireEvent.change(screen.getByLabelText("选择计划项目"), { target: { value: "p2" } });
    const next = openTab("执行偏差分析");
    expect(await within(next).findByText(/第二项目偏差任务/)).toBeInTheDocument();
    expect(within(next).queryByText(/SIN-038-0001/)).not.toBeInTheDocument();
  });

  it("计划切换时清空旧安全证据", async () => {
    const extraPlan = { ...plan1, id: "plan-3", code: "PLAN-3", name: "第三计划" };
    apiMocks.listSchedulePlans.mockResolvedValue(listed([plan1, extraPlan]));
    const panel = await renderWithSafety([safetyInspection()], [safetyIssue()]);
    await waitFor(() => expect(panel.textContent ?? "").toContain("SIN-038-0001"));
    apiMocks.getScheduleTaskExecutionEvidence.mockImplementation(
      async (projectId: string, planId: string, taskId: string) =>
        envelope(executionEvidence(projectId, planId, taskId, {})),
    );
    fireEvent.change(screen.getByLabelText("选择施工计划"), { target: { value: "plan-3" } });
    await waitFor(() =>
      expect(within(panel).queryByText(/SIN-038-0001/)).not.toBeInTheDocument(),
    );
  });

  it("任务切换时清空旧安全证据", async () => {
    const panel = await renderWithSafety([safetyInspection()], [safetyIssue()]);
    await waitFor(() => expect(panel.textContent ?? "").toContain("SIN-038-0001"));
    apiMocks.getScheduleTaskExecutionEvidence.mockImplementation(
      async (projectId: string, planId: string, taskId: string) =>
        envelope(executionEvidence(projectId, planId, taskId, {})),
    );
    await openEvidence(panel, "T-LACK");
    expect(
      await within(panel).findByText("关联 WBS 任务暂无安全隐患记录"),
    ).toBeInTheDocument();
    expect(within(panel).queryByText(/SIN-038-0001/)).not.toBeInTheDocument();
  });

  it("迟到安全证据响应不覆盖当前任务", async () => {
    let releaseFirst: (() => void) | undefined;
    apiMocks.getScheduleTaskExecutionEvidence.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          releaseFirst = () =>
            resolve(
              envelope(
                executionEvidence(
                  "p1",
                  "plan-1",
                  "task-late",
                  safetyOverrides([safetyInspection()], [safetyIssue()]),
                ),
              ),
            );
        }),
    );
    await renderWorkspace();
    const panel = openTab("执行偏差分析");
    await openEvidence(panel);
    await openEvidence(panel, "T-LACK");
    expect(
      await within(panel).findByText("关联 WBS 任务暂无安全检查记录"),
    ).toBeInTheDocument();
    releaseFirst?.();
    await waitFor(() =>
      expect(within(panel).queryByText(/SIN-038-0001/)).not.toBeInTheDocument(),
    );
  });

  it("032—037 既有证据分区无回归", async () => {
    const panel = await renderWithSafety([safetyInspection()], [safetyIssue()], {
      equipment_records: [
        {
          usage_record_id: "eqr-1",
          site_log_id: "log-1",
          log_no: "LOG-0036",
          log_date: "2026-05-03",
          log_title: "主体施工日志",
          equipment_id: "eq-1",
          equipment_name: "塔吊",
          equipment_no: "EQ-036",
          usage_location: "A区",
          machine_shift: "2.50",
          usage_hours: "8.00",
          work_status: "working",
          fault_status: "none",
          remark: "设备投入记录",
          profile_status: "linked",
          profile_unavailable_reason: "",
          profile: {
            equipment_id: "eq-1",
            code: "EQ-036",
            name: "塔吊",
            category: "起重设备",
            model: "QTZ63",
            specification: "",
            unit: "台",
            status: "in_use",
            location: "A区",
            ownership: "leased",
            owner_unit: "设备公司",
          },
        },
      ],
      labor_records: [
        {
          usage_record_id: "lbr-1",
          site_log_id: "log-1",
          log_no: "LOG-0037",
          log_date: "2026-05-03",
          log_title: "主体施工日志",
          company_id: "co-1",
          labor_company: "宏建劳务",
          team_id: "tm-1",
          team: "钢筋一班",
          trade: "钢筋工",
          attendance_count: 12,
          working_count: 10,
          absence_count: 2,
          work_content: "钢筋绑扎",
          remark: "",
          company_profile_status: "linked",
          company_unavailable_reason: "",
          company_profile: {
            company_id: "co-1",
            code: "LC-037",
            name: "宏建劳务",
            credit_code: "",
            qualification_level: "劳务分包一级",
            status: "active",
          },
          team_profile_status: "linked",
          team_unavailable_reason: "",
          team_profile: {
            team_id: "tm-1",
            code: "TM-037",
            name: "钢筋一班",
            company_id: "co-1",
            leader: "班组长",
            trade: "钢筋工",
            work_area: "A区",
            status: "active",
          },
        },
      ],
    });
    await waitFor(() => expect(panel.textContent ?? "").toContain("SIN-038-0001"));
    const text = panel.textContent ?? "";
    expect(text).toContain("施工日志证据");
    expect(text).toContain("WBS 进度填报历史");
    expect(text).toContain("工程试验检测证据");
    expect(text).toContain("材料实际消耗证据");
    expect(text).toContain("设备实际投入证据");
    expect(text).toContain("劳务实际投入证据");
    expect(text).toContain("LOG-0036");
    expect(text).toContain("LOG-0037");
  });
});

describe("分包计量记录证据（P1-INTEGRATION-039）", () => {
  async function openEvidence(panel: HTMLElement, code = "T-LATE") {
    fireEvent.click(await within(panel).findByLabelText(`查看 ${code} 现场执行证据`));
  }

  function measurement(overrides: Record<string, unknown> = {}) {
    const status = (overrides.status as string | undefined) ?? "confirmed";
    return {
      measurement_id: "sms-1",
      measurement_code: "SM-0001",
      contract_id: "c-1",
      contract_code: "SC-0001",
      contract_name: "主体施工分包合同",
      party_id: "sp-1",
      party_name: "华建分包",
      item_id: "it-1",
      item_code: "BOQ-001",
      item_name: "土方开挖",
      unit: "m3",
      wbs_task_id: "wbs-1",
      period: "2026-05",
      declared_date: "2026-05-06",
      declared_quantity: "120.000",
      reviewed_quantity: "115.000",
      confirmed_quantity: "115.000",
      confirmed_amount: "5750.00",
      status,
      is_confirmed: status === "confirmed",
      correction_of: null,
      correction_of_code: "",
      is_correction: false,
      created_at: "2026-05-06T08:00:00+00:00",
      ...overrides,
    };
  }

  function measurementOverrides(
    rows: Record<string, unknown>[],
    extra: Record<string, unknown> = {},
  ) {
    const statuses = rows.map((row) => row.status as string);
    return {
      subcontract_measurement_count: rows.length,
      subcontract_confirmed_measurement_count: statuses.filter((s) => s === "confirmed").length,
      subcontract_pending_measurement_count: statuses.filter((s) =>
        ["submitted", "reviewed", "approved"].includes(s),
      ).length,
      subcontract_returned_measurement_count: statuses.filter((s) => s === "returned").length,
      subcontract_rejected_measurement_count: statuses.filter((s) => s === "rejected").length,
      subcontract_voided_measurement_count: statuses.filter((s) => s === "voided").length,
      subcontract_correction_count: rows.filter((row) => row.is_correction).length,
      subcontract_measurements: rows,
      subcontract_traceability:
        "分包计量记录按显式 WBS 任务关联匹配；只有已确认计量的确认工程量与确认金额视为已确认数据",
      ...extra,
    };
  }

  async function renderWithMeasurements(
    rows: Record<string, unknown>[],
    extra: Record<string, unknown> = {},
  ) {
    apiMocks.getScheduleTaskExecutionEvidence.mockResolvedValue(
      envelope(executionEvidence("p1", "plan-1", "task-late", measurementOverrides(rows, extra))),
    );
    await renderWorkspace();
    const panel = openTab("执行偏差分析");
    await openEvidence(panel);
    return panel;
  }

  it("分包计量记录正常展示", async () => {
    const panel = await renderWithMeasurements([measurement()]);
    expect(await within(panel).findByText("分包计量记录")).toBeInTheDocument();
    await waitFor(() => expect(panel.textContent ?? "").toContain("SM-0001"));
    const text = panel.textContent ?? "";
    expect(text).toContain("SC-0001");
    expect(text).toContain("主体施工分包合同");
    expect(text).toContain("华建分包");
    expect(text).toContain("清单 BOQ-001");
    expect(text).toContain("土方开挖");
    expect(text).toContain("计量单位 m3");
    expect(text).toContain("申报期间 2026-05");
    expect(text).toContain("申报日期 2026-05-06");
    expect(text).toContain("申报工程量 120.000");
    expect(text).toContain("审核工程量 115.000");
    expect(text).toContain("确认工程量 115.000");
    expect(text).toContain("确认金额 5750.00");
    expect(text).toContain("WBS 任务 wbs-1");
    expect(text).toContain("来源计量记录 sms-1");
    expect(text).toContain("已确认计量");
  });

  it("多条计量记录分别展示", async () => {
    const panel = await renderWithMeasurements([
      measurement(),
      measurement({
        measurement_id: "sms-2",
        measurement_code: "SM-0002",
        item_code: "BOQ-002",
        item_name: "混凝土浇筑",
        confirmed_quantity: "30.000",
        confirmed_amount: "9000.00",
      }),
    ]);
    await waitFor(() => expect(panel.textContent ?? "").toContain("SM-0002"));
    const text = panel.textContent ?? "";
    expect(text).toContain("SM-0001");
    expect(text).toContain("混凝土浇筑");
    expect(within(panel).getByText(/分包计量记录数量/).parentElement?.textContent).toContain("2");
    expect(
      within(panel).getByText(/已确认计量数量/).parentElement?.textContent,
    ).toContain("2");
  });

  it("处理中状态不显示为已确认计量", async () => {
    const panel = await renderWithMeasurements([
      measurement({ status: "submitted", is_confirmed: false, confirmed_quantity: "0", confirmed_amount: "0.00" }),
      measurement({ measurement_id: "sms-2", measurement_code: "SM-0002", status: "reviewed", is_confirmed: false }),
      measurement({ measurement_id: "sms-3", measurement_code: "SM-0003", status: "approved", is_confirmed: false }),
    ]);
    await waitFor(() => expect(panel.textContent ?? "").toContain("SM-0003"));
    const text = panel.textContent ?? "";
    expect(text).toContain("已申报（处理中）");
    expect(text).toContain("已审核（处理中）");
    expect(text).toContain("已批准（处理中）");
    expect(text).toContain("非已确认计量");
    expect(text).toContain("确认工程量 未确认");
    expect(text).toContain("确认金额 未确认");
    expect(text).not.toContain("已确认计量｜已确认计量");
    expect(
      within(panel).getByText(/已确认计量数量/).parentElement?.textContent,
    ).toContain("0");
  });

  it("已退回、已拒绝、已作废保留真实状态", async () => {
    const panel = await renderWithMeasurements([
      measurement({ status: "returned", is_confirmed: false, confirmed_quantity: "0" }),
      measurement({ measurement_id: "sms-2", measurement_code: "SM-0002", status: "rejected", is_confirmed: false }),
      measurement({ measurement_id: "sms-3", measurement_code: "SM-0003", status: "voided", is_confirmed: false }),
    ]);
    await waitFor(() => expect(panel.textContent ?? "").toContain("SM-0003"));
    const text = panel.textContent ?? "";
    expect(text).toContain("已退回");
    expect(text).toContain("已拒绝");
    expect(text).toContain("已作废");
    expect(text).not.toContain("已确认计量｜已确认计量");
    expect(
      within(panel).getByText(/已退回计量数量/).parentElement?.textContent,
    ).toContain("1");
    expect(
      within(panel).getByText(/已作废计量数量/).parentElement?.textContent,
    ).toContain("1");
  });

  it("更正记录展示与原记录的关联", async () => {
    const panel = await renderWithMeasurements([
      measurement(),
      measurement({
        measurement_id: "sms-9",
        measurement_code: "SM-0009",
        confirmed_quantity: "-5.000",
        confirmed_amount: "-250.00",
        correction_of: "sms-1",
        correction_of_code: "SM-0001",
        is_correction: true,
      }),
    ]);
    await waitFor(() => expect(panel.textContent ?? "").toContain("SM-0009"));
    const text = panel.textContent ?? "";
    expect(text).toContain("更正记录｜更正来源 SM-0001");
    expect(text).toContain("sms-1");
    expect(text).toContain("-5.000");
    expect(
      within(panel).getByText(/更正记录数量/).parentElement?.textContent,
    ).toContain("1");
  });

  it("空数据时显示明确空状态", async () => {
    const panel = await renderWithMeasurements([], {
      subcontract_traceability:
        "未找到关联 WBS 任务 3.1 的分包计量记录；缺少计量记录不代表该任务没有分包履约",
    });
    expect(
      await within(panel).findByText("关联 WBS 任务暂无分包计量记录"),
    ).toBeInTheDocument();
    expect(panel.textContent ?? "").toContain("缺少计量记录不代表该任务没有分包履约");
  });

  it("查询失败时显示错误与重试，不静默显示为空", async () => {
    apiMocks.getScheduleTaskExecutionEvidence.mockRejectedValueOnce(
      new Error("分包计量查询失败"),
    );
    await renderWorkspace();
    const panel = openTab("执行偏差分析");
    await openEvidence(panel);
    expect(await within(panel).findByText(/分包计量查询失败/)).toBeInTheDocument();
    expect(within(panel).queryByText("关联 WBS 任务暂无分包计量记录")).not.toBeInTheDocument();
    apiMocks.getScheduleTaskExecutionEvidence.mockResolvedValue(
      envelope(executionEvidence("p1", "plan-1", "task-late", measurementOverrides([measurement()]))),
    );
    fireEvent.click(within(panel).getByRole("button", { name: "重试查询现场执行证据" }));
    await waitFor(() => expect(panel.textContent ?? "").toContain("SM-0001"));
  });

  it("项目切换时清空旧分包计量记录", async () => {
    const panel = await renderWithMeasurements([measurement()]);
    await waitFor(() => expect(panel.textContent ?? "").toContain("SM-0001"));
    apiMocks.getScheduleTaskExecutionEvidence.mockImplementation(
      async (projectId: string, planId: string, taskId: string) =>
        envelope(executionEvidence(projectId, planId, taskId, {})),
    );
    fireEvent.change(screen.getByLabelText("选择计划项目"), { target: { value: "p2" } });
    const next = openTab("执行偏差分析");
    expect(await within(next).findByText(/第二项目偏差任务/)).toBeInTheDocument();
    expect(within(next).queryByText(/SM-0001/)).not.toBeInTheDocument();
  });

  it("计划切换时清空旧分包计量记录", async () => {
    const extraPlan = { ...plan1, id: "plan-3", code: "PLAN-3", name: "第三计划" };
    apiMocks.listSchedulePlans.mockResolvedValue(listed([plan1, extraPlan]));
    const panel = await renderWithMeasurements([measurement()]);
    await waitFor(() => expect(panel.textContent ?? "").toContain("SM-0001"));
    apiMocks.getScheduleTaskExecutionEvidence.mockImplementation(
      async (projectId: string, planId: string, taskId: string) =>
        envelope(executionEvidence(projectId, planId, taskId, {})),
    );
    fireEvent.change(screen.getByLabelText("选择施工计划"), { target: { value: "plan-3" } });
    await waitFor(() => expect(within(panel).queryByText(/SM-0001/)).not.toBeInTheDocument());
  });

  it("任务切换时清空旧分包计量记录", async () => {
    const panel = await renderWithMeasurements([measurement()]);
    await waitFor(() => expect(panel.textContent ?? "").toContain("SM-0001"));
    apiMocks.getScheduleTaskExecutionEvidence.mockImplementation(
      async (projectId: string, planId: string, taskId: string) =>
        envelope(executionEvidence(projectId, planId, taskId, {})),
    );
    await openEvidence(panel, "T-LACK");
    expect(
      await within(panel).findByText("关联 WBS 任务暂无分包计量记录"),
    ).toBeInTheDocument();
    expect(within(panel).queryByText(/SM-0001/)).not.toBeInTheDocument();
  });

  it("迟到分包计量响应不覆盖当前任务", async () => {
    let releaseFirst: (() => void) | undefined;
    apiMocks.getScheduleTaskExecutionEvidence.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          releaseFirst = () =>
            resolve(
              envelope(
                executionEvidence(
                  "p1",
                  "plan-1",
                  "task-late",
                  measurementOverrides([measurement()]),
                ),
              ),
            );
        }),
    );
    await renderWorkspace();
    const panel = openTab("执行偏差分析");
    await openEvidence(panel);
    await openEvidence(panel, "T-LACK");
    expect(
      await within(panel).findByText("关联 WBS 任务暂无分包计量记录"),
    ).toBeInTheDocument();
    releaseFirst?.();
    await waitFor(() => expect(within(panel).queryByText(/SM-0001/)).not.toBeInTheDocument());
  });

  it("既有 032—038 证据分区无回归", async () => {
    const panel = await renderWithMeasurements([measurement()], {
      safety_inspection_count: 1,
      safety_inspections: [
        {
          inspection_id: "ins-1",
          inspection_code: "SIN-038-0001",
          title: "综合检查",
          inspection_type: "comprehensive",
          area: "A区",
          location: "三层",
          inspector: "安全员",
          inspected_at: "2026-06-01T09:00:00+00:00",
          content: "临边防护",
          item_count: 1,
          unqualified_item_count: 0,
          result: "qualified",
          issue_count: 0,
          site_log_id: null,
          hazard_id: null,
        },
      ],
    });
    await waitFor(() => expect(panel.textContent ?? "").toContain("SM-0001"));
    const text = panel.textContent ?? "";
    expect(text).toContain("施工日志证据");
    expect(text).toContain("WBS 进度填报历史");
    expect(text).toContain("工程试验检测证据");
    expect(text).toContain("材料实际消耗证据");
    expect(text).toContain("设备实际投入证据");
    expect(text).toContain("劳务实际投入证据");
    expect(text).toContain("安全检查与隐患整改证据");
    expect(text).toContain("SIN-038-0001");
    expect(text).toContain("分包计量记录");
  });
});
