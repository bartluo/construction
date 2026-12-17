/** 项目综合报表前端分区：只读展示后端聚合结果。
 *
 * 所有金额为后端字符串（ROUND_HALF_UP），缺失指标为"暂无数据"；
 * 前端不计算任何金额，仅做展示与链接跳转。
 */

"use client";

import type { ComponentType } from "react";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { StatusBadge, type StatusTone } from "@/components/ui/status-badge";
import type {
  ReportingAlert,
  ReportingBreakdown,
  ReportingMetric,
  ReportingSection,
} from "@/lib/reporting-api";

export const REPORT_SECTIONS = [
  { key: "dashboard", title: "项目经营驾驶舱" },
  { key: "progress", title: "项目进度分析" },
  { key: "cost", title: "项目成本分析" },
  { key: "procurement", title: "采购分析" },
  { key: "materials", title: "物料库存分析" },
  { key: "quality", title: "质量分析" },
  { key: "safety", title: "安全分析" },
  { key: "equipment", title: "设备分析" },
  { key: "labor", title: "劳务分析" },
  { key: "contracts", title: "合同履约分析" },
  { key: "changes", title: "变更与签证分析" },
  { key: "settlements", title: "计量结算分析" },
  { key: "documents", title: "资料归档分析" },
  { key: "alerts", title: "风险预警中心" },
] as const;

export type ReportSectionKey = (typeof REPORT_SECTIONS)[number]["key"];

export interface ReportSectionProps {
  report: ReportingSection | null;
}

const STATUS_TONE: Record<string, StatusTone> = {
  ok: "success",
  partial: "warning",
  unavailable: "danger",
};

const METRIC_TONE: Record<string, StatusTone> = {
  available: "neutral",
  no_data: "warning",
  degraded: "danger",
};

const ALERT_TONE: Record<string, StatusTone> = {
  low: "neutral",
  medium: "warning",
  high: "danger",
  critical: "danger",
};

function displayValue(value: unknown): string {
  if (value === null || value === undefined || value === "") return "暂无数据";
  return String(value);
}

/** 指标卡：点击可展开查看来源与口径说明。 */
function MetricCard({ metric }: { metric: ReportingMetric }) {
  const detailUrl = metric.detail_url;
  return (
    <Card className="flex flex-col">
      <CardHeader className="pb-2">
        <CardTitle className="text-sm font-medium">{metric.name}</CardTitle>
        <StatusBadge label={metric.status} tone={METRIC_TONE[metric.status] ?? "neutral"} />
      </CardHeader>
      <CardContent className="flex-1 space-y-1">
        <p className="text-2xl font-semibold tracking-tight">{displayValue(metric.value)}</p>
        {metric.unit ? <p className="text-xs text-muted-foreground">{metric.unit}</p> : null}
        <p className="text-xs text-muted-foreground">口径：{metric.scope}</p>
        <p className="text-xs text-muted-foreground">来源：{metric.source}</p>
        {metric.note ? <p className="text-xs text-amber-700">{metric.note}</p> : null}
        {detailUrl ? (
          <a
            href={detailUrl}
            target="_blank"
            rel="noreferrer"
            className="text-xs text-blue-700 underline"
          >
            查看来源明细
          </a>
        ) : null}
      </CardContent>
    </Card>
  );
}

function formatCell(value: unknown): string {
  if (value === null || value === undefined || value === "") return "暂无数据";
  return String(value);
}

/** 分区明细表格：把 breakdown.items 渲染为动态列。 */
function BreakdownTable({ breakdown }: { breakdown: ReportingBreakdown }) {
  if (!breakdown.items.length) {
    return <p className="text-sm text-muted-foreground">暂无数据</p>;
  }
  const keys = Object.keys(breakdown.items[0] ?? {});
  return (
    <div className="overflow-x-auto rounded border">
      <table className="w-full text-sm">
        <thead className="bg-muted text-left">
          <tr>
            {keys.map((key) => (
              <th key={key} className="px-3 py-2 font-medium">
                {key}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {breakdown.items.map((item, index) => (
            <tr key={index} className="border-t">
              {keys.map((key) => (
                <td key={key} className="px-3 py-2">
                  {formatCell(item[key])}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function AlertItem({ alert }: { alert: ReportingAlert }) {
  return (
    <li className="flex flex-col gap-1 rounded border p-3">
      <div className="flex flex-wrap items-center gap-2">
        <StatusBadge label={alert.level} tone={ALERT_TONE[alert.level] ?? "neutral"} />
        <span className="text-sm font-medium">{alert.title}</span>
        {alert.handling_status ? (
          <span className="text-xs text-muted-foreground">处理状态：{alert.handling_status}</span>
        ) : null}
      </div>
      <p className="text-xs text-muted-foreground">
        {alert.module_label} · {alert.category} · 来源 {alert.source}
      </p>
      {alert.occurred_at ? <p className="text-xs text-muted-foreground">时间：{alert.occurred_at}</p> : null}
      {alert.detail ? <p className="text-xs">{alert.detail}</p> : null}
      {alert.link ? (
        <a
          href={alert.link}
          target="_blank"
          rel="noreferrer"
          className="text-xs text-blue-700 underline"
        >
          查看记录
        </a>
      ) : null}
    </li>
  );
}

function RecordItem({ record }: { record: ReportingSection["records"][number] }) {
  return (
    <li className="flex flex-col gap-1 rounded border p-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-sm font-medium">{record.name || record.record_type}</span>
        {record.status ? <span className="text-xs text-muted-foreground">{record.status}</span> : null}
      </div>
      {record.code ? <p className="text-xs text-muted-foreground">编号：{record.code}</p> : null}
      {record.summary ? <p className="text-xs">{record.summary}</p> : null}
      {record.occurred_at ? <p className="text-xs text-muted-foreground">时间：{record.occurred_at}</p> : null}
      {record.link ? (
        <a
          href={record.link}
          target="_blank"
          rel="noreferrer"
          className="text-xs text-blue-700 underline"
        >
          查看记录
        </a>
      ) : null}
    </li>
  );
}

/** 通用分区展示：状态、口径说明、指标卡、分区明细、记录、预警。 */
export function ReportSectionView({ report }: ReportSectionProps) {
  if (!report) {
    return <p className="text-sm text-muted-foreground">暂无数据</p>;
  }
  const metrics = report.metrics ?? [];
  const breakdowns = report.breakdowns ?? [];
  const records = report.records ?? [];
  const alerts = report.alerts ?? [];
  const degradedModules = report.degraded_modules ?? [];
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-2">
        <StatusBadge label={report.status} tone={STATUS_TONE[report.status] ?? "neutral"} />
        {report.period_rule ? <p className="text-xs text-muted-foreground">{report.period_rule}</p> : null}
      </div>

      {degradedModules.length ? (
        <p role="status" className="text-xs text-amber-700">
          以下模块数据降级或未接入：{degradedModules.join("、")}
        </p>
      ) : null}

      {metrics.length ? (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {metrics.map((metric) => (
            <MetricCard key={metric.key} metric={metric} />
          ))}
        </div>
      ) : null}

      {breakdowns.map((breakdown) => (
        <Card key={breakdown.name}>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-medium">{breakdown.name}</CardTitle>
            {breakdown.scope ? (
              <p className="text-xs text-muted-foreground">口径：{breakdown.scope}</p>
            ) : null}
          </CardHeader>
          <CardContent>
            <BreakdownTable breakdown={breakdown} />
          </CardContent>
        </Card>
      ))}

      {records.length ? (
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-medium">来源明细</CardTitle>
          </CardHeader>
          <CardContent>
            <ul className="space-y-2">
              {records.map((record, index) => (
                <RecordItem key={`${record.module}-${record.record_id}-${index}`} record={record} />
              ))}
            </ul>
          </CardContent>
        </Card>
      ) : null}

      {alerts.length ? (
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-medium">风险预警（{alerts.length}）</CardTitle>
          </CardHeader>
          <CardContent>
            <ul className="space-y-2">
              {alerts.map((alert) => (
                <AlertItem key={alert.dedupe_key} alert={alert} />
              ))}
            </ul>
          </CardContent>
        </Card>
      ) : null}

      {!metrics.length && !breakdowns.length && !records.length && !alerts.length ? (
        <p className="text-sm text-muted-foreground">当前分区暂无数据。</p>
      ) : null}
    </div>
  );
}

export type ReportSectionComponent = ComponentType<ReportSectionProps>;
