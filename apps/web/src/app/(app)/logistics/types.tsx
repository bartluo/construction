/** 后勤工作区共享的数据容器与展示组件。 */

import type { ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { StatusBadge, type StatusTone } from "@/components/ui/status-badge";
import { describeApiError } from "@/lib/api-client";

export type RunAction = (action: () => Promise<unknown>, message?: string) => Promise<boolean>;

export interface LogisticsData {
  overview: import("@/lib/api-client").LogisticsOverview | null;
  resources: import("@/lib/api-client").LogisticsResource[];
  facilities: import("@/lib/api-client").LogisticsFacility[];
  requests: import("@/lib/api-client").LogisticsServiceRequest[];
  tasks: import("@/lib/api-client").LogisticsTask[];
  maintenances: import("@/lib/api-client").LogisticsMaintenance[];
  inspections: import("@/lib/api-client").LogisticsInspection[];
  expenses: import("@/lib/api-client").LogisticsExpense[];
  expenseSummary: import("@/lib/api-client").LogisticsExpenseSummary | null;
  evaluations: import("@/lib/api-client").LogisticsEvaluation[];
  evaluationSummary: import("@/lib/api-client").LogisticsEvaluationSummary | null;
}

export const emptyLogisticsData: LogisticsData = {
  overview: null,
  resources: [],
  facilities: [],
  requests: [],
  tasks: [],
  maintenances: [],
  inspections: [],
  expenses: [],
  expenseSummary: null,
  evaluations: [],
  evaluationSummary: null,
};

export const LOGISTICS_SECTIONS = [
  "后勤总览",
  "后勤资源档案",
  "临建设施",
  "服务申请",
  "任务派发",
  "维修维护",
  "巡检管理",
  "后勤费用",
  "服务评价",
  "后勤统计",
] as const;

export type LogisticsSectionName = (typeof LOGISTICS_SECTIONS)[number];

export interface SectionProps {
  projectId: string;
  loading: boolean;
  saving: boolean;
  run: RunAction;
  onRetry: () => void;
  error?: unknown;
}

export interface StatItem {
  label: string;
  value: string;
}

export function StatCard({ label, value }: StatItem) {
  return (
    <div className="rounded-lg border p-3">
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className="text-xl font-semibold">{value}</div>
    </div>
  );
}

export interface BadgeLike {
  tone: StatusTone;
  label: string;
}

export function badge(
  toneMap: Record<string, StatusTone>,
  labelMap: Record<string, string>,
  key: string | undefined,
): BadgeLike {
  const value = key ?? "";
  return { tone: toneMap[value] ?? "neutral", label: labelMap[value] ?? value ?? "未知" };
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
  const item = badge(toneMap, labelMap, status);
  return <StatusBadge tone={item.tone} label={item.label} />;
}

export function DetailRow({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex gap-2 text-sm">
      <span className="min-w-24 shrink-0 text-muted-foreground">{label}</span>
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

/** 状态时间线：任务、申请、设施、维修等状态事件统一展示，数据完全来自后端。 */
export interface TimelineEntry {
  key: string;
  action: string;
  from?: string | null;
  to?: string | null;
  operator?: string;
  note?: string;
  at?: string;
}

export function EventTimeline({ events }: { events: TimelineEntry[] | undefined }) {
  if (!events || events.length === 0) {
    return <p className="text-sm text-muted-foreground">暂无状态事件。</p>;
  }
  return (
    <ol className="space-y-2 text-sm">
      {events.map((event) => (
        <li key={event.key} className="rounded border p-2">
          <div className="font-medium">
            {event.action}
            {event.to ? `（${event.from ? `${event.from} → ` : ""}${event.to}）` : ""}
          </div>
          {event.operator ? <div className="text-muted-foreground">操作人：{event.operator}</div> : null}
          {event.note ? <div className="text-muted-foreground">说明：{event.note}</div> : null}
          {event.at ? <div className="text-xs text-muted-foreground">{event.at}</div> : null}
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
