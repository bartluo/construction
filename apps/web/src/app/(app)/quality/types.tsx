/** 质量工作区共享的数据容器与展示组件。 */

import type { ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { StatusBadge, type StatusTone } from "@/components/ui/status-badge";
import {
  describeApiError,
  type Material,
  type QualityAcceptance,
  type QualityCheckRecord,
  type QualityIssue,
  type QualityLot,
  type QualityMaterialCheck,
  type QualityOverview,
  type QualityRectification,
  type QualityReview,
  type QualityStandard,
  type QualityStatistics,
  type QualityTimelineEvent,
  type WbsTask,
} from "@/lib/api-client";

export type RunAction = (action: () => Promise<unknown>, message?: string) => Promise<boolean>;

export interface QualityData {
  overview: QualityOverview | null;
  statistics: QualityStatistics | null;
  standards: QualityStandard[];
  lots: QualityLot[];
  checks: QualityCheckRecord[];
  issues: QualityIssue[];
  rectifications: QualityRectification[];
  reviews: QualityReview[];
  materialChecks: QualityMaterialCheck[];
  acceptances: QualityAcceptance[];
  archive: import("@/lib/api-client").QualityArchiveEntry[];
  wbsTasks: WbsTask[];
  materials: Material[];
}

export const emptyQualityData: QualityData = {
  overview: null,
  statistics: null,
  standards: [],
  lots: [],
  checks: [],
  issues: [],
  rectifications: [],
  reviews: [],
  materialChecks: [],
  acceptances: [],
  archive: [],
  wbsTasks: [],
  materials: [],
};

export const QUALITY_SECTIONS = [
  "质量管理总览",
  "质量标准",
  "检验批管理",
  "质量检查",
  "质量问题",
  "整改通知",
  "整改处理",
  "复查验收",
  "材料质量检查",
  "工程质量验收",
  "质量统计",
  "质量档案",
] as const;

export type QualitySectionName = (typeof QUALITY_SECTIONS)[number];

export interface SectionProps {
  projectId: string;
  loading: boolean;
  saving: boolean;
  run: RunAction;
  onRetry: () => void | Promise<void>;
  error?: unknown;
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
  status: string | undefined;
}) {
  const value = status ?? "";
  return <StatusBadge tone={toneMap[value] ?? "neutral"} label={labelMap[value] ?? (value || "未知")} />;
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
        <button
          type="button"
          onClick={onClose}
          className="text-sm text-muted-foreground underline"
        >
          关闭详情
        </button>
      </div>
      {children}
    </div>
  );
}

export interface TimelineEntry {
  key: string;
  action: string;
  from?: string | null;
  to?: string | null;
  operator?: string;
  note?: string;
  at?: string;
}

export function EventTimeline({
  events,
  emptyText = "暂无状态事件。",
}: {
  events: TimelineEntry[] | undefined;
  emptyText?: string;
}) {
  if (!events || events.length === 0) {
    return <p className="text-sm text-muted-foreground">{emptyText}</p>;
  }
  return (
    <ol aria-label="状态事件时间线" className="space-y-2 text-sm">
      {events.map((event) => (
        <li key={event.key} className="rounded border p-2">
          <div className="font-medium">
            {event.action}
            {event.to ? `（${event.from ? `${event.from} → ` : ""}${event.to}）` : ""}
          </div>
          {event.operator ? (
            <div className="text-muted-foreground">操作人：{event.operator}</div>
          ) : null}
          {event.note ? <div className="text-muted-foreground">说明：{event.note}</div> : null}
          {event.at ? <div className="text-xs text-muted-foreground">{event.at}</div> : null}
        </li>
      ))}
    </ol>
  );
}

/** 质量问题完整时间线：登记、整改通知、整改提交/退回、复查等全部事件按后端返回顺序展示。 */
export function IssueTimeline({ events }: { events: QualityTimelineEvent[] }) {
  if (events.length === 0) {
    return <p className="text-sm text-muted-foreground">暂无整改时间线记录。</p>;
  }
  return (
    <ol aria-label="整改时间线" className="space-y-2 text-sm">
      {events.map((event, index) => (
        <li key={`${event.category}-${event.created_at}-${index}`} className="rounded border p-2">
          <div className="font-medium">
            [{CATEGORY_LABELS[event.category] ?? event.category}]{" "}
            {ACTION_LABELS[event.action] ?? event.action}
            {event.to_status ? `（${event.from_status ? `${event.from_status} → ` : ""}${event.to_status}）` : ""}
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

export const CATEGORY_LABELS: Record<string, string> = {
  issue: "质量问题",
  rectification: "整改",
  review: "复查",
};

export const ACTION_LABELS: Record<string, string> = {
  register: "登记问题",
  notify: "生成整改通知",
  submit: "提交整改完成申请",
  return: "退回整改",
  mark_overdue: "逾期标记",
  escalate: "问题升级",
  review_passed: "复查通过",
  review_failed: "复查不通过",
  update: "更新信息",
};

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
