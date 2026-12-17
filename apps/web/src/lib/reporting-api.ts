/** 项目综合报表与经营驾驶舱 API 客户端。
 *
 * 所有统计由后端 ReportingService 基于真实 InMemory 上游数据做只读聚合，
 * 金额为字符串（ROUND_HALF_UP）、缺失指标为"暂无数据"，前端不做任何金额计算。
 */

import { apiGetEnvelope, type ApiEnvelope } from "@/lib/api-client";

export type DecimalText = string;

export type ReportStatus = "ok" | "partial" | "unavailable";
export type MetricStatus = "available" | "no_data" | "degraded";
export type AlertLevel = "low" | "medium" | "high" | "critical";

export interface ReportingPeriod {
  date_from: string | null;
  date_to: string | null;
}

export interface ReportingMetric {
  key: string;
  name: string;
  value: unknown;
  unit: string;
  status: MetricStatus;
  scope: string;
  source: string;
  updated_at: string | null;
  note: string | null;
  detail_url: string | null;
}

export interface ReportingBreakdown {
  name: string;
  source: string;
  scope: string;
  items: Array<Record<string, unknown>>;
  note: string | null;
}

export interface ReportingSourceRecord {
  module: string;
  record_type: string;
  record_id: string;
  code: string;
  name: string;
  status: string;
  occurred_at: string | null;
  link: string;
  summary: string;
}

export interface ReportingAlert {
  dedupe_key: string;
  module: string;
  module_label: string;
  source: string;
  category: string;
  record_id: string;
  record_code: string;
  title: string;
  level: AlertLevel;
  occurred_at: string | null;
  handling_status: string;
  link: string;
  detail: string;
}

export interface ReportingSection {
  key: string;
  title: string;
  generated_at: string;
  period: ReportingPeriod;
  period_rule: string;
  status: ReportStatus;
  degraded_modules: string[];
  metrics: ReportingMetric[];
  breakdowns: ReportingBreakdown[];
  records: ReportingSourceRecord[];
  alerts: ReportingAlert[];
  notes: string[];
}

export interface ReportingSectionMeta {
  key: string;
  title: string;
}

export interface ReportQuery {
  date_from?: string;
  date_to?: string;
  signal?: AbortSignal;
}

const reportsPath = (projectId: string) =>
  `/projects/${encodeURIComponent(projectId)}/reports`;

function query(params: Record<string, string | null | undefined>) {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== "") search.set(key, value);
  }
  const text = search.toString();
  return text ? `?${text}` : "";
}

export function listReportingSections(projectId: string) {
  return apiGetEnvelope<ReportingSectionMeta[]>(`${reportsPath(projectId)}`);
}

export function getReportingSection(projectId: string, section: string, opts: ReportQuery = {}) {
  return apiGetEnvelope<ReportingSection>(
    `${reportsPath(projectId)}/${encodeURIComponent(section)}${query({
      date_from: opts.date_from,
      date_to: opts.date_to,
    })}`,
    { signal: opts.signal },
  );
}

export type { ApiEnvelope };
