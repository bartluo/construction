import type {
  ScheduleBaseline,
  ScheduleCpmResult,
  ScheduleChange,
  ScheduleDependency,
  ScheduleEvent,
  ScheduleMilestone,
  ScheduleOverview,
  SchedulePlan,
  ScheduleStatistics,
  ScheduleTask,
  ScheduleVariance,
  ScheduleVersionDiff,
  ScheduleWarning,
} from "@/lib/api-client";

export const SCHEDULE_SECTIONS = [
  "计划总览",
  "计划列表",
  "计划任务",
  "逻辑关系",
  "里程碑",
  "基准管理",
  "关键线路",
  "进度偏差",
  "执行偏差分析",
  "计划变更",
  "延期风险",
  "版本历史",
  "计划归档",
] as const;

export type ScheduleSectionName = (typeof SCHEDULE_SECTIONS)[number];

export interface ScheduleData {
  overview: ScheduleOverview | null;
  statistics: ScheduleStatistics | null;
  plans: SchedulePlan[];
  tasks: ScheduleTask[];
  relations: ScheduleDependency[];
  milestones: ScheduleMilestone[];
  baselines: ScheduleBaseline[];
  cpm: ScheduleCpmResult | null;
  variance: ScheduleVariance | null;
  changes: ScheduleChange[];
  planWarnings: ScheduleWarning[];
  projectWarnings: ScheduleWarning[];
  versions: SchedulePlan[];
  events: ScheduleEvent[];
  baselineDiff: ScheduleVersionDiff | null;
  changeImpact: { change: ScheduleChange; before: ScheduleCpmResult; after: ScheduleCpmResult | null } | null;
}

export const emptyScheduleData: ScheduleData = {
  overview: null,
  statistics: null,
  plans: [],
  tasks: [],
  relations: [],
  milestones: [],
  baselines: [],
  cpm: null,
  variance: null,
  changes: [],
  planWarnings: [],
  projectWarnings: [],
  versions: [],
  events: [],
  baselineDiff: null,
  changeImpact: null,
};

export type RunAction = (
  action: () => Promise<unknown>,
  message?: string,
  confirmText?: string,
) => Promise<boolean>;

export interface SectionProps {
  projectId: string;
  planId: string;
  data: ScheduleData;
  saving: boolean;
  run: RunAction;
}

export const PLAN_TYPE_LABELS: Record<string, string> = {
  master: "总控计划",
  level1: "一级计划",
  level2: "二级计划",
  level3: "三级计划",
  monthly: "月度计划",
  weekly: "周计划",
  special: "专项计划",
};

export const PLAN_STATUS_LABELS: Record<string, string> = {
  draft: "草稿",
  pending_review: "待审核",
  approved: "已批准",
  rejected: "已驳回",
  published: "已发布",
  archived: "已归档",
};

export const TASK_STATUS_LABELS: Record<string, string> = {
  not_started: "未开始",
  in_progress: "进行中",
  completed: "已完成",
  blocked: "受阻",
};

export const RISK_LABELS: Record<string, string> = {
  low: "低",
  medium: "中",
  high: "高",
  critical: "严重",
};
