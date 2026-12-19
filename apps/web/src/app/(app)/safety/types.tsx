/** 安全工作区共享的数据容器、枚举标签与展示组件。 */

import type { ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { StatusBadge, type StatusTone } from "@/components/ui/status-badge";
import {
  describeApiError,
  type SafetyDrill,
  type SafetyEvent,
  type SafetyHazard,
  type SafetyInspection,
  type SafetyInspectionPlan,
  type SafetyIssue,
  type SafetyMonitoring,
  type SafetyOverview,
  type SafetyRectification,
  type SafetyReview,
  type SafetyRisk,
  type SafetyScheme,
  type SafetyStatistics,
  type SafetyTimelineEvent,
  type SafetyTraining,
  type WbsTask,
} from "@/lib/api-client";
import type { SiteLog } from "@/lib/site-log-api";

export type RunAction = (action: () => Promise<unknown>, message?: string) => Promise<boolean>;

export interface SafetyData {
  overview: SafetyOverview | null;
  statistics: SafetyStatistics | null;
  risks: SafetyRisk[];
  hazards: SafetyHazard[];
  inspections: SafetyInspection[];
  inspectionPlans: SafetyInspectionPlan[];
  issues: SafetyIssue[];
  rectifications: SafetyRectification[];
  reviews: SafetyReview[];
  schemes: SafetyScheme[];
  monitorings: SafetyMonitoring[];
  trainings: SafetyTraining[];
  drills: SafetyDrill[];
  events: SafetyEvent[];
  wbsTasks: WbsTask[];
  siteLogs: SiteLog[];
}

export const emptySafetyData: SafetyData = {
  overview: null,
  statistics: null,
  risks: [],
  hazards: [],
  inspections: [],
  inspectionPlans: [],
  issues: [],
  rectifications: [],
  reviews: [],
  schemes: [],
  monitorings: [],
  trainings: [],
  drills: [],
  events: [],
  wbsTasks: [],
  siteLogs: [],
};

export const SAFETY_SECTIONS = [
  "安全总览",
  "安全风险辨识",
  "危险源台账",
  "安全检查",
  "安全隐患",
  "整改通知",
  "整改处理",
  "复查验收",
  "专项施工方案",
  "危大工程监测",
  "安全教育培训",
  "应急演练",
  "安全事件",
  "安全统计",
  "安全档案",
] as const;

export type SafetySectionName = (typeof SAFETY_SECTIONS)[number];

export interface SectionProps {
  projectId: string;
  loading: boolean;
  saving: boolean;
  run: RunAction;
  onRetry: () => void | Promise<void>;
  error?: unknown;
}

export interface DataSectionProps extends SectionProps {
  data: SafetyData;
  onReload: () => void;
}

export function StatCard({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border p-3">
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className="text-xl font-semibold">{value}</div>
    </div>
  );
}

export function StatusPill({
  toneMap,
  labelMap,
  status,
}: {
  toneMap: Record<string, StatusTone>;
  labelMap: Record<string, string>;
  status: string | null | undefined;
}) {
  const value = status ?? "";
  return (
    <StatusBadge tone={toneMap[value] ?? "neutral"} label={labelMap[value] ?? (value || "未评估")} />
  );
}

export function DetailRow({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex gap-2 text-sm">
      <span className="min-w-28 shrink-0 text-muted-foreground">{label}</span>
      <span className="break-all">{children}</span>
    </div>
  );
}

export function DetailPanel({
  title,
  onClose,
  children,
}: {
  title: string;
  onClose: () => void;
  children: ReactNode;
}) {
  return (
    <div role="region" aria-label={title} className="space-y-3 rounded-lg border p-4">
      <div className="flex items-center justify-between">
        <h3 className="font-medium">{title}</h3>
        <button type="button" onClick={onClose} className="text-sm text-muted-foreground underline">
          关闭详情
        </button>
      </div>
      {children}
    </div>
  );
}

/** 通用状态事件时间线：直接展示后端追加式历史，前端不重排、不合并。 */
export function EventTimeline({
  events,
  emptyText = "暂无状态事件。",
}: {
  events: { action: string; from_status: string | null; to_status: string; operator: string; note: string; created_at: string }[];
  emptyText?: string;
}) {
  if (events.length === 0) {
    return <p className="text-sm text-muted-foreground">{emptyText}</p>;
  }
  return (
    <ol aria-label="状态事件时间线" className="space-y-2 text-sm">
      {events.map((event, index) => (
        <li key={`${event.created_at}-${index}`} className="rounded border p-2">
          <div className="font-medium">
            {event.action}（{event.from_status ? `${event.from_status} → ` : ""}
            {event.to_status}）
          </div>
          {event.operator ? (
            <div className="text-muted-foreground">操作人：{event.operator}</div>
          ) : null}
          {event.note ? <div className="text-muted-foreground">说明：{event.note}</div> : null}
          <div className="text-xs text-muted-foreground">{event.created_at}</div>
        </li>
      ))}
    </ol>
  );
}

export const TIMELINE_CATEGORY_LABELS: Record<string, string> = {
  issue: "安全隐患",
  rectification: "整改",
  review: "复查",
};

export const TIMELINE_ACTION_LABELS: Record<string, string> = {
  register: "登记隐患",
  notify: "生成整改通知",
  submit: "提交整改完成",
  return: "退回整改",
  mark_overdue: "逾期标记",
  escalate: "隐患升级",
  review_passed: "复查通过",
  review_failed: "复查不通过",
  update: "更新信息",
};

/** 安全隐患完整时间线：登记、整改通知、提交/退回、逾期、复查，按后端返回顺序展示。 */
export function IssueTimeline({ events }: { events: SafetyTimelineEvent[] }) {
  if (events.length === 0) {
    return <p className="text-sm text-muted-foreground">暂无隐患时间线记录。</p>;
  }
  return (
    <ol aria-label="安全隐患时间线" className="space-y-2 text-sm">
      {events.map((event, index) => (
        <li key={`${event.category}-${event.created_at}-${index}`} className="rounded border p-2">
          <div className="font-medium">
            [{TIMELINE_CATEGORY_LABELS[event.category] ?? event.category}]{" "}
            {TIMELINE_ACTION_LABELS[event.action] ?? event.action}
            {event.to_status
              ? `（${event.from_status ? `${event.from_status} → ` : ""}${event.to_status}）`
              : ""}
          </div>
          {event.rectification_code ? (
            <div className="text-muted-foreground">整改单：{event.rectification_code}</div>
          ) : null}
          {event.review_code ? (
            <div className="text-muted-foreground">复查单：{event.review_code}</div>
          ) : null}
          {event.operator ? (
            <div className="text-muted-foreground">操作人：{event.operator}</div>
          ) : null}
          {event.note ? <div className="text-muted-foreground">说明：{event.note}</div> : null}
          <div className="text-xs text-muted-foreground">{event.created_at}</div>
        </li>
      ))}
    </ol>
  );
}

export function sectionError(error: unknown, onRetry: () => void) {
  const detail = describeApiError(error);
  return (
    <div role="alert" className="space-y-2 rounded-lg border p-4 text-sm">
      <p className="font-medium">{detail.title}</p>
      <p className="text-muted-foreground">{detail.description}</p>
      <Button type="button" variant="outline" size="sm" onClick={onRetry}>
        重试
      </Button>
    </div>
  );
}

/* ------------------------------ 枚举标签 ------------------------------ */

export const RISK_CATEGORY_LABELS: Record<string, string> = {
  fall: "高处坠落",
  collapse: "坍塌",
  lifting: "起重吊装",
  electric: "触电",
  fire: "火灾",
  chemical: "化学危险",
  mechanical: "机械伤害",
  other: "其他",
};

export const RISK_LEVEL_LABELS: Record<string, string> = {
  low: "低风险",
  medium: "中风险",
  high: "高风险",
  critical: "重大风险",
};
export const RISK_LEVEL_TONES: Record<string, StatusTone> = {
  low: "success",
  medium: "info",
  high: "warning",
  critical: "danger",
};

export const RISK_STATUS_LABELS: Record<string, string> = {
  pending_assessment: "待评估",
  assessed: "已评估",
  controlled: "已管控",
  released: "已解除",
};
export const RISK_STATUS_TONES: Record<string, StatusTone> = {
  pending_assessment: "warning",
  assessed: "info",
  controlled: "success",
  released: "neutral",
};

export const HAZARD_STATUS_LABELS: Record<string, string> = {
  active: "管控中",
  suspended: "暂停管控",
  disabled: "已停用",
};
export const HAZARD_STATUS_TONES: Record<string, StatusTone> = {
  active: "success",
  suspended: "warning",
  disabled: "neutral",
};

export const INSPECTION_TYPES = [
  { value: "daily", label: "日常检查" },
  { value: "special", label: "专项检查" },
  { value: "comprehensive", label: "综合检查" },
  { value: "pre_holiday", label: "节前检查" },
  { value: "resume", label: "复工检查" },
];
export const INSPECTION_TYPE_LABELS: Record<string, string> = Object.fromEntries(
  INSPECTION_TYPES.map((item) => [item.value, item.label]),
);

export const ITEM_RESULT_LABELS: Record<string, string> = {
  qualified: "合格",
  unqualified: "不合格",
  not_applicable: "不适用",
};
export const ITEM_RESULT_TONES: Record<string, StatusTone> = {
  qualified: "success",
  unqualified: "danger",
  not_applicable: "neutral",
};

export const ISSUE_TYPE_LABELS: Record<string, string> = {
  fall: "高处坠落",
  collapse: "坍塌",
  lifting: "起重吊装",
  electric: "触电",
  fire: "火灾",
  protection: "防护缺失",
  document: "资料问题",
  other: "其他",
};

export const ISSUE_SEVERITY_LABELS: Record<string, string> = {
  minor: "一般",
  major: "较严重",
  critical: "重大",
};
export const ISSUE_SEVERITY_TONES: Record<string, StatusTone> = {
  minor: "neutral",
  major: "warning",
  critical: "danger",
};

export const ISSUE_STATUS_LABELS: Record<string, string> = {
  pending_rectification: "待整改",
  rectifying: "整改中",
  pending_review: "待复查",
  closed: "已关闭",
  escalated: "已升级",
};
export const ISSUE_STATUS_TONES: Record<string, StatusTone> = {
  pending_rectification: "warning",
  rectifying: "info",
  pending_review: "info",
  closed: "success",
  escalated: "danger",
};

export const RECTIFICATION_STATUS_LABELS: Record<string, string> = {
  pending: "待处理",
  processing: "处理中",
  submitted: "已提交",
  returned: "已退回",
  overdue: "已逾期",
  passed: "复查通过",
  failed: "复查不通过",
};
export const RECTIFICATION_STATUS_TONES: Record<string, StatusTone> = {
  pending: "warning",
  processing: "info",
  submitted: "info",
  returned: "warning",
  overdue: "danger",
  passed: "success",
  failed: "danger",
};

export const REVIEW_RESULT_LABELS: Record<string, string> = {
  passed: "通过",
  failed: "不通过",
};
export const REVIEW_RESULT_TONES: Record<string, StatusTone> = {
  passed: "success",
  failed: "danger",
};

export const SCHEME_STATUS_LABELS: Record<string, string> = {
  draft: "草稿",
  pending_review: "待内部审查",
  review_passed: "内部审查通过",
  review_returned: "内部审查退回",
  archived: "已归档",
};
export const SCHEME_STATUS_TONES: Record<string, StatusTone> = {
  draft: "neutral",
  pending_review: "warning",
  review_passed: "info",
  review_returned: "danger",
  archived: "success",
};

export const MONITORING_CATEGORY_LABELS: Record<string, string> = {
  settlement: "沉降",
  displacement: "位移",
  stress: "应力",
  crack: "裂缝",
  vibration: "振动",
  groundwater: "地下水位",
  other: "其他",
};

export const MONITORING_STATUS_LABELS: Record<string, string> = {
  normal: "正常",
  warning: "预警",
  alarm: "报警",
  stopped: "已停止",
};
export const MONITORING_STATUS_TONES: Record<string, StatusTone> = {
  normal: "success",
  warning: "warning",
  alarm: "danger",
  stopped: "neutral",
};

export const TRAINING_TYPES = [
  { value: "induction", label: "三级教育" },
  { value: "special", label: "专项培训" },
  { value: "technical", label: "技术交底" },
  { value: "emergency", label: "应急培训" },
  { value: "refresher", label: "复训" },
  { value: "other", label: "其他" },
];
export const TRAINING_TYPE_LABELS: Record<string, string> = Object.fromEntries(
  TRAINING_TYPES.map((item) => [item.value, item.label]),
);

export const ATTENDEE_RESULT_LABELS: Record<string, string> = {
  passed: "通过",
  failed: "未通过",
  absent: "缺席",
};

export const DRILL_TYPES = [
  { value: "fire", label: "消防" },
  { value: "collapse", label: "坍塌" },
  { value: "flood", label: "防汛" },
  { value: "electric", label: "触电" },
  { value: "chemical", label: "化学" },
  { value: "injury", label: "人员伤害" },
  { value: "other", label: "其他" },
];
export const DRILL_TYPE_LABELS: Record<string, string> = Object.fromEntries(
  DRILL_TYPES.map((item) => [item.value, item.label]),
);

export const DRILL_STATUS_LABELS: Record<string, string> = {
  planned: "已计划",
  in_progress: "进行中",
  completed: "已完成",
  cancelled: "已取消",
};
export const DRILL_STATUS_TONES: Record<string, StatusTone> = {
  planned: "neutral",
  in_progress: "info",
  completed: "success",
  cancelled: "neutral",
};

export const EVENT_TYPE_LABELS: Record<string, string> = {
  injury: "人员伤害",
  near_miss: "险情未遂",
  property_damage: "财产损失",
  fire: "火灾",
  collapse: "坍塌",
  other: "其他",
};

export const EVENT_STATUS_LABELS: Record<string, string> = {
  reported: "已登记",
  investigating: "调查中",
  rectifying: "整改中",
  closed: "已关闭",
};
export const EVENT_STATUS_TONES: Record<string, StatusTone> = {
  reported: "warning",
  investigating: "info",
  rectifying: "info",
  closed: "success",
};

export const ARCHIVE_KINDS = [
  { value: "", label: "全部" },
  { value: "risk", label: "安全风险" },
  { value: "hazard", label: "危险源" },
  { value: "inspection", label: "安全检查" },
  { value: "issue", label: "安全隐患" },
  { value: "rectification", label: "整改" },
  { value: "review", label: "复查" },
  { value: "scheme", label: "专项施工方案" },
  { value: "monitoring", label: "危大工程监测" },
  { value: "training", label: "安全教育培训" },
  { value: "drill", label: "应急演练" },
  { value: "event", label: "安全事件" },
];

export function todayIso(): string {
  return new Date().toISOString().slice(0, 10);
}

export function nowLocalInput(): string {
  const now = new Date();
  const offset = now.getTimezoneOffset() * 60_000;
  return new Date(now.getTime() - offset).toISOString().slice(0, 16);
}

export function formatDateTime(value: string | null | undefined): string {
  return value ? value.replace("T", " ").slice(0, 16) : "-";
}

export function formatNumber(value: number | null | undefined, digits = 3): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "-";
  return Number(value).toFixed(digits);
}

export function formatRate(value: number | null | undefined): string {
  if (value === null || value === undefined) return "-";
  return `${Number(value).toFixed(2)}%`;
}
