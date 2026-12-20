/** 施工日志与现场日报前端分区：数量、温度、工程量等数字字段后端返回字符串，前端只展示、不计算；表单输入以字符串提交。 */

"use client";

import Link from "next/link";
import type { ComponentType, FormEvent, ReactNode } from "react";
import { useEffect, useState } from "react";

import {
  INSPECTION_TYPE_LABELS,
  ISSUE_SEVERITY_LABELS,
  ISSUE_SEVERITY_TONES,
  ISSUE_STATUS_LABELS,
  ISSUE_STATUS_TONES,
  ISSUE_TYPE_LABELS,
  ITEM_RESULT_LABELS,
  ITEM_RESULT_TONES,
  RECTIFICATION_STATUS_LABELS,
  RECTIFICATION_STATUS_TONES,
  REVIEW_RESULT_LABELS,
  REVIEW_RESULT_TONES,
} from "@/app/(app)/safety/types";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { FormField, formFieldInputClassName } from "@/components/ui/form-field";
import { StatusBadge, type StatusTone } from "@/components/ui/status-badge";
import {
  describeApiError,
  getLaborTeam,
  listLaborCompanies,
  listLaborTeams,
  listWbsTasks,
  type LaborCompany,
  type LaborTeam,
  type SiteLogLaborUsage,
  type SiteLogDocumentSummary,
  type WbsTask,
} from "@/lib/api-client";
import {
  addAttachment,
  addWorkItem,
  archiveSiteLog,
  createSiteLog,
  linkSiteLogWbsTasks,
  removeAttachment,
  removeWorkItem,
  returnSiteLog,
  setCoordination,
  setEquipmentRecords,
  setLaborRecords,
  setMaterialRecords,
  setQualitySafety,
  submitSiteLog,
  unlinkSiteLogWbsTask,
  type AttachmentInput,
  type CoordinationInput,
  type EquipmentInput,
  type LaborInput,
  type MaterialUseInput,
  type QualitySafetyInput,
  type SiteLog,
  type SiteLogListQuery,
  type SiteLogDetail,
  type SiteLogPageInfo,
  type SiteLogSafetyInspection,
  type SiteLogSafetyIssue,
  type SiteLogStatistics,
  type SiteLogSubcontractRecord,
  type SiteLogTestingSample,
  type WorkItemInput,
} from "@/lib/site-log-api";

import { SiteLogMaterialTracePanel } from "./material-trace-panel";

function formatDateTime(value: string): string {
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return value;
  return parsed.toLocaleString("zh-CN", { hour12: false });
}

export const SITE_LOG_SECTIONS = [
  "总览",
  "日志列表",
  "新建施工日志",
  "WBS 任务关联",
  "当日施工内容",
  "人员投入",
  "机械设备投入",
  "材料使用记录",
  "质量与安全情况",
  "现场协调事项",
  "附件与现场照片",
  "日志提交与归档",
  "日志统计分析",
] as const;

export type SiteLogSection = (typeof SITE_LOG_SECTIONS)[number];
export type Runner = (task: () => Promise<unknown>) => Promise<void>;

export interface SiteLogListData {
  items: SiteLog[];
  page: SiteLogPageInfo;
}

export interface SectionProps {
  projectId: string;
  data: SiteLogDetail | null;
  list: SiteLogListData;
  statistics: SiteLogStatistics | null;
  listQuery: SiteLogListQuery;
  onListQueryChange: (patch: Partial<SiteLogListQuery>) => void;
  onSelectLog: (id: string) => void;
  saving: boolean;
  loading: boolean;
  error: unknown;
  onRetry: () => void;
  onRefresh: () => void;
  run: Runner;
}

const STATUS_LABELS: Record<string, string> = {
  draft: "草稿",
  submitted: "已提交",
  returned: "已退回",
  archived: "已归档",
};

const STATUS_TONES: Record<string, StatusTone> = {
  draft: "neutral",
  submitted: "info",
  returned: "danger",
  archived: "success",
};

// 与检测模块取样状态文案保持一致，避免把取样记录解释为检测报告。
const TESTING_SAMPLE_STATUS_LABELS: Record<string, string> = {
  draft: "草稿",
  sampled: "已取样",
  submitted: "已送检",
  testing: "检测中",
  reported: "已报告",
  cancelled: "已取消",
  returned: "已退回",
};

const ACTION_LABELS: Record<string, string> = {
  create: "创建",
  submit: "提交",
  return: "退回",
  archive: "归档",
};

const ATTACHMENT_CATEGORY_LABELS: Record<string, string> = {
  photo: "现场照片",
  record: "施工记录",
  inspection: "检查记录",
  other: "其他文件",
};

function statusNode(status: string) {
  return (
    <StatusBadge
      label={STATUS_LABELS[status] ?? status}
      tone={STATUS_TONES[status] ?? "neutral"}
      className="whitespace-nowrap"
    />
  );
}

function textOrEmpty(value: string | number | null | undefined): string {
  if (value === null || value === undefined) return "";
  return String(value);
}

function toNumber(value: string): number | undefined {
  const text = value.trim();
  if (text === "") return undefined;
  const parsed = Number(text);
  return Number.isFinite(parsed) ? parsed : undefined;
}

function toInput(value: string): string | undefined {
  const text = value.trim();
  return text === "" ? undefined : text;
}

function SummaryCard({ title, value }: { title: string; value: ReactNode }) {
  return (
    <Card>
      <CardHeader className="pb-2">
        <CardTitle className="text-sm text-muted-foreground">{title}</CardTitle>
      </CardHeader>
      <CardContent className="text-lg font-semibold">{value}</CardContent>
    </Card>
  );
}

function EmptyNotice({ text = "暂无记录" }: { text?: string }) {
  return <p className="text-sm text-muted-foreground">{text}</p>;
}

function TextField({
  label,
  value,
  onChange,
  type = "text",
  required = false,
  placeholder,
  id,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  type?: string;
  required?: boolean;
  placeholder?: string;
  id?: string;
}) {
  const inputId = id ?? `field-${label}`;
  return (
    <FormField id={inputId} label={label} required={required}>
      <input
        id={inputId}
        type={type}
        value={value}
        required={required}
        placeholder={placeholder}
        className={formFieldInputClassName}
        onChange={(event) => onChange(event.target.value)}
      />
    </FormField>
  );
}

function TextareaField({
  label,
  value,
  onChange,
  required = false,
  placeholder,
  rows = 3,
  id,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  required?: boolean;
  placeholder?: string;
  rows?: number;
  id?: string;
}) {
  const inputId = id ?? `field-${label}`;
  return (
    <FormField id={inputId} label={label} required={required} className="sm:col-span-2">
      <textarea
        id={inputId}
        value={value}
        required={required}
        placeholder={placeholder}
        rows={rows}
        className={`${formFieldInputClassName} h-auto py-2`}
        onChange={(event) => onChange(event.target.value)}
      />
    </FormField>
  );
}

function SelectField({
  label,
  value,
  options,
  onChange,
  required = false,
  placeholder,
  id,
}: {
  label: string;
  value: string;
  options: Array<{ value: string; label: string }>;
  onChange: (value: string) => void;
  required?: boolean;
  placeholder?: string;
  id?: string;
}) {
  const inputId = id ?? `field-${label}`;
  return (
    <FormField id={inputId} label={label} required={required}>
      <select
        id={inputId}
        value={value}
        required={required}
        className={formFieldInputClassName}
        onChange={(event) => onChange(event.target.value)}
      >
        {placeholder ? <option value="">{placeholder}</option> : null}
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </FormField>
  );
}

function CheckboxField({
  label,
  checked,
  onChange,
}: {
  label: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
}) {
  const id = `field-${label}`;
  return (
    <FormField id={id} label={label}>
      <div className="flex h-10 items-center">
        <input
          id={id}
          type="checkbox"
          checked={checked}
          className="h-5 w-5 rounded border-border"
          onChange={(event) => onChange(event.target.checked)}
        />
      </div>
    </FormField>
  );
}

function RecordRow({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div role="group" aria-label={label} className="space-y-3 rounded-lg border p-3">
      {children}
    </div>
  );
}

/** 总览：当前日志基本要素 + 统计卡片。 */
function TestingSamplesCard({ samples }: { samples: SiteLogTestingSample[] }) {
  return (
    <Card className="mt-5">
      <CardHeader className="flex flex-row items-center justify-between gap-3">
        <div>
          <CardTitle>试验检测记录</CardTitle>
          <p className="mt-1 text-xs text-muted-foreground">
            仅显示通过 site_log_id 显式关联本日志的取样记录；取样记录不等同于检测报告。
          </p>
        </div>
        <span className="text-xs text-muted-foreground">{samples.length} 条</span>
      </CardHeader>
      <CardContent>
        {samples.length === 0 ? (
          <EmptyNotice text="暂无试验检测记录：当前施工日志没有显式关联的取样记录，请到试验检测模块查看取样管理。" />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[980px] text-sm">
              <thead className="text-left text-xs text-muted-foreground">
                <tr>
                  <th className="py-2 pr-3">样品编号</th>
                  <th className="py-2 pr-3">取样日期</th>
                  <th className="py-2 pr-3">样品名称</th>
                  <th className="py-2 pr-3">规格型号</th>
                  <th className="py-2 pr-3">批次</th>
                  <th className="py-2 pr-3">取样数量</th>
                  <th className="py-2 pr-3">取样地点</th>
                  <th className="py-2 pr-3">样品状态</th>
                  <th className="py-2 pr-3">关联材料 / 采购单</th>
                  <th className="py-2 pr-3">备注</th>
                  <th className="py-2">操作</th>
                </tr>
              </thead>
              <tbody>
                {samples.map((sample) => {
                  const related = [
                    sample.material_id ? `材料 ${sample.material_id}` : "",
                    sample.procurement_order_id ? `采购单 ${sample.procurement_order_id}` : "",
                  ]
                    .filter(Boolean)
                    .join(" / ");
                  return (
                    <tr key={sample.sample_id} className="border-t align-top">
                      <td className="py-2 pr-3 font-medium">{sample.sample_no}</td>
                      <td className="py-2 pr-3">{sample.sample_date}</td>
                      <td className="py-2 pr-3">{sample.sample_name}</td>
                      <td className="py-2 pr-3">{sample.specification || "—"}</td>
                      <td className="py-2 pr-3">{sample.batch_no || "—"}</td>
                      <td className="py-2 pr-3">
                        {sample.sample_quantity || "—"}
                        {sample.unit ? ` ${sample.unit}` : ""}
                      </td>
                      <td className="py-2 pr-3">{sample.sample_location || "—"}</td>
                      <td className="py-2 pr-3">
                        {TESTING_SAMPLE_STATUS_LABELS[sample.status] ?? sample.status}
                      </td>
                      <td className="py-2 pr-3">{related || "—"}</td>
                      <td className="py-2 pr-3">{sample.sample_note || "—"}</td>
                      <td className="py-2">
                        <Link
                          href={`/testing?section=${encodeURIComponent("取样管理")}&sampleId=${encodeURIComponent(sample.sample_id)}`}
                          className="text-primary underline underline-offset-2"
                        >
                          查看取样记录
                        </Link>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

function SafetyInspectionsCard({
  items,
  error,
}: {
  items: SiteLogSafetyInspection[];
  error: unknown;
}) {
  return (
    <section className="space-y-3 rounded-lg border p-4">
      <div className="flex items-center justify-between gap-2">
        <h3 className="font-semibold">安全检查记录</h3>
        <span className="text-xs text-muted-foreground">只读摘要 · {items.length} 条</span>
      </div>
      {error !== null ? (
        <p role="alert" className="text-sm text-destructive">
          安全检查记录加载失败：{describeApiError(error).description}
        </p>
      ) : items.length === 0 ? (
        <p className="text-sm text-muted-foreground">该施工日志尚未关联安全检查记录。</p>
      ) : (
        <div className="overflow-x-auto">
          <table aria-label="关联安全检查记录" className="w-full text-sm">
            <thead className="bg-muted text-left">
              <tr>
                <th className="p-2">检查编号</th>
                <th className="p-2">检查日期</th>
                <th className="p-2">检查类型</th>
                <th className="p-2">检查对象</th>
                <th className="p-2">检查地点</th>
                <th className="p-2">检查结果</th>
                <th className="p-2">检查状态</th>
                <th className="p-2">检查人</th>
                <th className="p-2">关联隐患</th>
                <th className="p-2">操作</th>
              </tr>
            </thead>
            <tbody>
              {items.map((item) => (
                <tr key={item.inspection_id} className="border-t">
                  <td className="p-2 font-mono">{item.code}</td>
                  <td className="p-2">{formatDateTime(item.inspected_at)}</td>
                  <td className="p-2">{INSPECTION_TYPE_LABELS[item.type] ?? item.type}</td>
                  <td className="p-2">{item.title}</td>
                  <td className="p-2">{item.location || "-"}</td>
                  <td className="p-2">
                    <StatusBadge
                      label={ITEM_RESULT_LABELS[item.result] ?? item.result}
                      tone={ITEM_RESULT_TONES[item.result] ?? "neutral"}
                    />
                  </td>
                  <td className="p-2">
                    <StatusBadge label={item.status ?? "无状态字段"} tone="neutral" />
                  </td>
                  <td className="p-2">{item.inspector}</td>
                  <td className="p-2">{item.issue_count} 项</td>
                  <td className="p-2">
                    <Link
                      aria-label={`查看安全检查 ${item.code}`}
                      className="text-blue-600 underline"
                      href={`/safety?inspectionId=${encodeURIComponent(item.inspection_id)}`}
                    >
                      查看详情
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

/** 安全隐患与整改进展：仅展示来源检查显式关联的隐患及其整改、复查只读进展。 */
function SafetyIssuesCard({
  items,
  error,
}: {
  items: SiteLogSafetyIssue[];
  error: unknown;
}) {
  return (
    <section className="space-y-3 rounded-lg border p-4">
      <div className="flex items-center justify-between gap-2">
        <h3 className="font-semibold">安全隐患与整改进展</h3>
        <span className="text-xs text-muted-foreground">只读摘要 · {items.length} 条</span>
      </div>
      {error !== null ? (
        <p role="alert" className="text-sm text-destructive">
          安全隐患与整改进展加载失败：{describeApiError(error).description}
        </p>
      ) : items.length === 0 ? (
        <p className="text-sm text-muted-foreground">该施工日志暂无关联的安全隐患。</p>
      ) : (
        <div className="overflow-x-auto">
          <table aria-label="关联安全隐患与整改进展" className="w-full text-sm">
            <thead className="bg-muted text-left">
              <tr>
                <th className="p-2">隐患编号</th>
                <th className="p-2">隐患标题</th>
                <th className="p-2">类型</th>
                <th className="p-2">严重程度</th>
                <th className="p-2">隐患位置</th>
                <th className="p-2">责任单位 / 责任人</th>
                <th className="p-2">整改期限</th>
                <th className="p-2">隐患状态</th>
                <th className="p-2">整改 / 复查进展</th>
                <th className="p-2">来源检查</th>
                <th className="p-2">操作</th>
              </tr>
            </thead>
            <tbody>
              {items.map((item) => (
                <tr key={item.issue_id} className="border-t">
                  <td className="p-2">
                    <Link
                      aria-label={`查看安全隐患 ${item.code}`}
                      className="font-mono text-blue-600 underline"
                      href={`/safety?issueId=${encodeURIComponent(item.issue_id)}`}
                    >
                      {item.code}
                    </Link>
                  </td>
                  <td className="p-2">{item.title}</td>
                  <td className="p-2">{ISSUE_TYPE_LABELS[item.type] ?? item.type}</td>
                  <td className="p-2">
                    <StatusBadge
                      label={ISSUE_SEVERITY_LABELS[item.severity] ?? item.severity}
                      tone={ISSUE_SEVERITY_TONES[item.severity] ?? "neutral"}
                    />
                  </td>
                  <td className="p-2">{item.location}</td>
                  <td className="p-2">
                    {item.responsible_unit} / {item.responsible_person}
                  </td>
                  <td className="p-2">{item.rectification_deadline}</td>
                  <td className="p-2">
                    <StatusBadge
                      label={ISSUE_STATUS_LABELS[item.status] ?? item.status}
                      tone={ISSUE_STATUS_TONES[item.status] ?? "neutral"}
                    />
                  </td>
                  <td className="p-2">
                    <div className="space-y-1">
                      {item.rectification_code ? (
                        <div>
                          <StatusBadge
                            label={
                              RECTIFICATION_STATUS_LABELS[item.rectification_status ?? ""] ??
                              item.rectification_status ??
                              "-"
                            }
                            tone={
                              RECTIFICATION_STATUS_TONES[item.rectification_status ?? ""] ??
                              "neutral"
                            }
                          />
                          <span className="ml-1 font-mono text-xs">{item.rectification_code}</span>
                        </div>
                      ) : null}
                      {item.rectification_completion_description ? (
                        <div className="text-xs text-muted-foreground">
                          {item.rectification_completion_description}
                        </div>
                      ) : null}
                      {item.review_code ? (
                        <div>
                          <StatusBadge
                            label={
                              REVIEW_RESULT_LABELS[item.review_result ?? ""] ??
                              item.review_result ??
                              "-"
                            }
                            tone={REVIEW_RESULT_TONES[item.review_result ?? ""] ?? "neutral"}
                          />
                          <span className="ml-1 font-mono text-xs">{item.review_code}</span>
                        </div>
                      ) : null}
                      {item.review_opinion ? (
                        <div className="text-xs text-muted-foreground">{item.review_opinion}</div>
                      ) : null}
                      {!item.rectification_code && !item.review_code ? (
                        <span className="text-xs text-muted-foreground">暂无整改与复查记录</span>
                      ) : null}
                    </div>
                  </td>
                  <td className="p-2">
                    {item.inspection_id ? (
                      <Link
                        aria-label={`查看来源安全检查 ${item.inspection_code ?? item.inspection_id}`}
                        className="font-mono text-blue-600 underline"
                        href={`/safety?inspectionId=${encodeURIComponent(item.inspection_id)}`}
                      >
                        {item.inspection_code ?? item.inspection_id}
                      </Link>
                    ) : (
                      "-"
                    )}
                  </td>
                  <td className="p-2">
                    <Link
                      aria-label={`查看隐患详情 ${item.code}`}
                      className="text-blue-600 underline"
                      href={`/safety?issueId=${encodeURIComponent(item.issue_id)}`}
                    >
                      查看详情
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

/**
 * 分包履约记录：仅展示显式 site_log_id 指向本日志的履约记录只读摘要。
 * 加载失败与「无关联」必须区分，避免把接口异常误读成没有证据。
 */
// 履约状态沿用分包模块状态文案；未映射的新状态原样显示。
const SUBCONTRACT_STATUS_LABELS: Record<string, string> = {
  active: "生效",
  inactive: "未生效",
  pending: "待处理",
  in_progress: "进行中",
  completed: "已完成",
  exited: "已退场",
  disabled: "已停用",
};
function SubcontractRecordsCard({
  items,
  error,
  projectId,
}: {
  items: SiteLogSubcontractRecord[];
  error: unknown;
  projectId: string;
}) {
  return (
    <section aria-label="分包履约记录" className="space-y-3 rounded-lg border p-4">
      <div className="flex items-center justify-between gap-2">
        <h3 className="font-semibold">分包履约记录</h3>
        <span className="text-xs text-muted-foreground">只读摘要 · {items.length} 条</span>
      </div>
      {error !== null ? (
        <p role="alert" className="text-sm text-destructive">
          分包履约记录加载失败：{describeApiError(error).description}
        </p>
      ) : items.length === 0 ? (
        <p className="text-sm text-muted-foreground">该施工日志暂无关联的分包履约记录。</p>
      ) : (
        <div className="overflow-x-auto">
          <table aria-label="关联分包履约记录" className="w-full text-sm">
            <thead className="bg-muted text-left">
              <tr>
                <th className="p-2">履约记录编号</th>
                <th className="p-2">分包合同</th>
                <th className="p-2">分包单位</th>
                <th className="p-2">履约日期</th>
                <th className="p-2">施工内容 / 履约说明</th>
                <th className="p-2">履约状态</th>
                <th className="p-2">关联任务 / 施工部位</th>
                <th className="p-2">创建时间</th>
                <th className="p-2">操作</th>
              </tr>
            </thead>
            <tbody>
              {items.map((item) => (
                <tr key={item.record_id} className="border-t">
                  <td className="p-2 font-mono">{item.code}</td>
                  <td className="p-2 font-mono">{item.contract_code || item.contract_id}</td>
                  <td className="p-2">{item.party_name || item.party_id}</td>
                  <td className="p-2">{item.record_date}</td>
                  <td className="p-2">{item.description || "—"}</td>
                  <td className="p-2">{SUBCONTRACT_STATUS_LABELS[item.status] ?? item.status}</td>
                  <td className="p-2">{item.wbs_task_name || item.schedule_task_name || "—"}</td>
                  <td className="p-2">{formatDateTime(item.created_at)}</td>
                  <td className="p-2">
                    <Link
                      aria-label={`查看分包履约记录 ${item.code}`}
                      className="text-blue-600 underline"
                      href={`/subcontracts?projectId=${encodeURIComponent(
                        projectId,
                      )}&relationId=${encodeURIComponent(item.record_id)}`}
                    >
                      查看详情
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

const DOCUMENT_STATUS_LABELS: Record<string, string> = {
  draft: "草稿",
  submitted: "已提交",
  reviewing: "审核中",
  approved: "已通过",
  rejected: "已退回",
  archived: "已归档",
  voided: "已作废",
};

function LinkedDocumentsCard({
  items,
  error,
  projectId,
}: {
  items: SiteLogDocumentSummary[];
  error: unknown;
  projectId: string;
}) {
  return (
    <section aria-label="关联工程资料" className="space-y-3 rounded-lg border p-4">
      <div className="flex items-center justify-between gap-2">
        <h3 className="font-semibold">关联工程资料</h3>
        <span className="text-xs text-muted-foreground">只读摘要 · {items.length} 条</span>
      </div>
      {error !== null ? (
        <p role="alert" className="text-sm text-destructive">
          关联工程资料加载失败：{describeApiError(error).description}
        </p>
      ) : items.length === 0 ? (
        <p className="text-sm text-muted-foreground">该施工日志暂无关联的工程资料。</p>
      ) : (
        <div className="overflow-x-auto">
          <table aria-label="关联工程资料" className="w-full text-sm">
            <thead className="bg-muted text-left">
              <tr>
                <th className="p-2">资料编号</th>
                <th className="p-2">资料名称</th>
                <th className="p-2">资料类别</th>
                <th className="p-2">附件</th>
                <th className="p-2">资料状态</th>
                <th className="p-2">归档日期</th>
                <th className="p-2">创建时间</th>
                <th className="p-2">操作</th>
              </tr>
            </thead>
            <tbody>
              {items.map((item) => (
                <tr key={item.document_id} className="border-t">
                  <td className="p-2 font-mono">{item.doc_number || item.code}</td>
                  <td className="p-2">{item.name}</td>
                  <td className="p-2">{item.category_name || "—"}</td>
                  <td className="p-2">
                    {item.attachment_count > 0
                      ? `${item.attachment_name || "附件"}（${item.attachment_count}）`
                      : "—"}
                  </td>
                  <td className="p-2">{DOCUMENT_STATUS_LABELS[item.status] ?? item.status}</td>
                  <td className="p-2">{item.archived_date ?? "—"}</td>
                  <td className="p-2">{formatDateTime(item.created_at)}</td>
                  <td className="p-2">
                    <Link
                      aria-label={`查看工程资料 ${item.doc_number || item.code}`}
                      className="text-blue-600 underline"
                      href={`/documents?projectId=${encodeURIComponent(
                        projectId,
                      )}&documentId=${encodeURIComponent(item.document_id)}`}
                    >
                      查看详情
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function OverviewSection({ data, statistics, error, projectId }: SectionProps) {
  if (!data && !statistics) return <EmptyNotice />;
  return (
    <div className="space-y-4">
      {data ? (
        <>
          <Card>
            <CardHeader className="flex-row items-center justify-between space-y-0">
              <CardTitle className="text-base">{data.title}</CardTitle>
              {statusNode(data.status)}
            </CardHeader>
            <CardContent className="space-y-1 text-sm">
            <p>
              <span className="text-muted-foreground">日志编号：</span>
              <span>{data.log_no}</span>
            </p>
            <p>
              <span className="text-muted-foreground">施工日期：</span>
              <span>{data.log_date}</span>
              {data.weekday ? <span className="ml-2 text-muted-foreground">{data.weekday}</span> : null}
              <span className="ml-4 text-muted-foreground">天气：</span>
              <span>{data.weather}</span>
              {data.temperature ? <span className="ml-4">{data.temperature}</span> : null}
            </p>
            <p>
              <span className="text-muted-foreground">施工部位：</span>
              <span>{data.construction_location}</span>
              <span className="ml-4 text-muted-foreground">施工班组：</span>
              <span>{data.construction_team || "—"}</span>
            </p>
            {data.overview ? (
              <p>
                <span className="text-muted-foreground">总体情况摘要：</span>
                <span>{data.overview}</span>
              </p>
            ) : null}
            {data.supervisor_note ? (
              <p>
                <span className="text-muted-foreground">现场负责人记录：</span>
                <span>{data.supervisor_note}</span>
              </p>
            ) : null}
          </CardContent>
        </Card>
        <TestingSamplesCard samples={data.testing_samples ?? []} />
        <SafetyInspectionsCard items={data.safety_inspections ?? []} error={error} />
        <SafetyIssuesCard items={data.safety_issues ?? []} error={error} />
        <SubcontractRecordsCard
          items={data.subcontract_records ?? []}
          error={error}
          projectId={projectId}
        />
        <LinkedDocumentsCard
          items={data.documents ?? []}
          error={error}
          projectId={projectId}
        />
        </>
      ) : (
        <EmptyNotice text="暂无施工日志，请先在「新建施工日志」分区创建，或在「日志列表」中选择。" />
      )}
      {statistics ? (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          <SummaryCard title="日志总数" value={statistics.total} />
          <SummaryCard title="草稿" value={statistics.draft} />
          <SummaryCard title="已提交" value={statistics.submitted} />
          <SummaryCard title="已退回" value={statistics.returned} />
          <SummaryCard title="已归档" value={statistics.archived} />
          <SummaryCard title="停工天数" value={statistics.stop_count} />
          <SummaryCard title="异常天数" value={statistics.abnormal_count} />
        </div>
      ) : null}
    </div>
  );
}

/** WBS 任务关联：当前日志关联的 WBS 任务摘要 + 选择本项目任务关联 + 解除关联。 */
function WbsLinkSection({ projectId, data, run, saving }: SectionProps) {
  const [tasks, setTasks] = useState<WbsTask[]>([]);
  const [tasksError, setTasksError] = useState<unknown>(null);
  const [selectedTaskId, setSelectedTaskId] = useState("");

  useEffect(() => {
    let current = true;
    setTasksError(null);
    listWbsTasks(projectId)
      .then((result) => {
        if (!current) return;
        setTasks(result.data);
      })
      .catch((cause: unknown) => {
        if (current) setTasksError(cause);
      });
    return () => {
      current = false;
    };
  }, [projectId]);

  if (!data) return <EmptyNotice />;

  const linkedIds = new Set(data.wbs_task_ids);
  const available = tasks.filter((task) => !linkedIds.has(task.id));

  const link = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!selectedTaskId) return;
    run(async () => {
      await linkSiteLogWbsTasks(projectId, data.id, [selectedTaskId]);
      setSelectedTaskId("");
    });
  };

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader>
          <CardTitle>已关联 WBS 施工任务（{data.log_no}）</CardTitle>
        </CardHeader>
        <CardContent>
          {tasksError !== null ? (
            <p role="alert" className="text-sm text-destructive">
              WBS 任务加载失败：{describeApiError(tasksError).description}
            </p>
          ) : data.wbs_tasks.length === 0 ? (
            <EmptyNotice text="尚未关联 WBS 任务。" />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b text-muted-foreground">
                    <th className="py-2">任务编号</th>
                    <th>任务名称</th>
                    <th>层级</th>
                    <th>状态</th>
                    <th>计划开始</th>
                    <th>计划完成</th>
                    <th>操作</th>
                  </tr>
                </thead>
                <tbody>
                  {data.wbs_tasks.map((task) => (
                    <tr key={task.id} className="border-b last:border-0">
                      <td className="py-2">{task.code}</td>
                      <td>{task.name}</td>
                      <td>{task.level}</td>
                      <td>{task.status}</td>
                      <td>{task.planned_start ?? "—"}</td>
                      <td>{task.planned_end ?? "—"}</td>
                      <td>
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          aria-label={`解除关联 ${task.code}`}
                          disabled={saving}
                          onClick={() =>
                            run(() => unlinkSiteLogWbsTask(projectId, data.id, task.id))
                          }
                        >
                          解除关联
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>关联 WBS 任务</CardTitle>
        </CardHeader>
        <CardContent>
          <form aria-label="关联 WBS 任务表单" className="flex flex-wrap items-end gap-2" onSubmit={link}>
            <label className="text-sm">
              选择任务（仅本项目）
              <select
                aria-label="选择 WBS 任务"
                value={selectedTaskId}
                className="ml-2 rounded border bg-background px-2 py-1 text-sm"
                onChange={(event) => setSelectedTaskId(event.target.value)}
              >
                <option value="">请选择任务</option>
                {available.map((task) => (
                  <option key={task.id} value={task.id}>
                    {`${task.code} ${task.name}`}
                  </option>
                ))}
              </select>
            </label>
            <Button type="submit" disabled={saving || !selectedTaskId}>
              关联任务
            </Button>
          </form>
          {available.length === 0 && data.wbs_tasks.length > 0 ? (
            <p className="mt-2 text-sm text-muted-foreground">
              当前项目其余 WBS 任务均已关联。
            </p>
          ) : null}
        </CardContent>
      </Card>
    </div>
  );
}

/** 日志列表：日期/状态/搜索筛选 + 分页，点击行选中日志。 */
function LogListSection({ list, listQuery, onListQueryChange, onSelectLog, data }: SectionProps) {
  const [dateDraft, setDateDraft] = useState(listQuery.log_date ?? "");
  const [statusDraft, setStatusDraft] = useState(listQuery.status ?? "");
  const [searchDraft, setSearchDraft] = useState(listQuery.search ?? "");
  const page = list.page;
  const totalPages = Math.max(1, page.total_pages);
  const apply = () =>
    onListQueryChange({
      log_date: dateDraft || undefined,
      status: statusDraft || undefined,
      search: searchDraft || undefined,
      page: 1,
    });
  const reset = () => {
    setDateDraft("");
    setStatusDraft("");
    setSearchDraft("");
    onListQueryChange({ log_date: undefined, status: undefined, search: undefined, page: 1 });
  };
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-end gap-2 rounded-lg border bg-muted/20 p-3">
        <label className="text-sm">
          日期
          <input
            type="date"
            aria-label="按日期筛选"
            value={dateDraft}
            className="ml-2 rounded border bg-background px-2 py-1 text-sm"
            onChange={(event) => setDateDraft(event.target.value)}
          />
        </label>
        <label className="text-sm">
          状态
          <select
            aria-label="按状态筛选"
            value={statusDraft}
            className="ml-2 rounded border bg-background px-2 py-1 text-sm"
            onChange={(event) => setStatusDraft(event.target.value)}
          >
            <option value="">全部</option>
            <option value="draft">草稿</option>
            <option value="submitted">已提交</option>
            <option value="returned">已退回</option>
            <option value="archived">已归档</option>
          </select>
        </label>
        <label className="text-sm">
          搜索
          <input
            aria-label="按关键词搜索"
            value={searchDraft}
            placeholder="标题 / 施工部位"
            className="ml-2 rounded border bg-background px-2 py-1 text-sm"
            onChange={(event) => setSearchDraft(event.target.value)}
          />
        </label>
        <Button type="button" size="sm" onClick={apply}>
          查询
        </Button>
        <Button type="button" size="sm" variant="outline" onClick={reset}>
          重置
        </Button>
      </div>
      {list.items.length === 0 ? (
        <EmptyNotice text="暂无日志。" />
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b text-muted-foreground">
                <th className="py-2">编号</th>
                <th>日期</th>
                <th>标题</th>
                <th>状态</th>
                <th>施工部位</th>
              </tr>
            </thead>
            <tbody>
              {list.items.map((item) => (
                <tr
                  key={item.id}
                  className={`cursor-pointer border-b last:border-0 ${
                    data?.id === item.id ? "bg-muted" : ""
                  }`}
                  onClick={() => onSelectLog(item.id)}
                >
                  <td className="py-2">
                    <button
                      type="button"
                      aria-label={`选择日志 ${item.log_no}`}
                      className="text-primary hover:underline"
                      onClick={() => onSelectLog(item.id)}
                    >
                      {item.log_no}
                    </button>
                  </td>
                  <td>{item.log_date}</td>
                  <td>{item.title}</td>
                  <td>{statusNode(item.status)}</td>
                  <td>{item.construction_location}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <div className="flex items-center justify-between text-sm text-muted-foreground">
        <span>
          共 {page.total} 条 · 第 {Math.min(listQuery.page ?? 1, totalPages)} / {totalPages} 页
        </span>
        <div className="flex gap-2">
          <Button
            type="button"
            variant="outline"
            size="sm"
            aria-label="上一页"
            disabled={(listQuery.page ?? 1) <= 1}
            onClick={() => onListQueryChange({ page: Math.max(1, (listQuery.page ?? 1) - 1) })}
          >
            上一页
          </Button>
          <Button
            type="button"
            variant="outline"
            size="sm"
            aria-label="下一页"
            disabled={(listQuery.page ?? 1) >= totalPages}
            onClick={() => onListQueryChange({ page: (listQuery.page ?? 1) + 1 })}
          >
            下一页
          </Button>
        </div>
      </div>
      <p className="text-sm text-muted-foreground">点击日志行可切换当前日志。</p>
    </div>
  );
}

/** 新建施工日志：创建表单，成功后自动选中新日志。 */
function CreateSection({ projectId, run, onSelectLog, saving }: SectionProps) {
  const [logDate, setLogDate] = useState("");
  const [weather, setWeather] = useState("");
  const [temperature, setTemperature] = useState("");
  const [location, setLocation] = useState("");
  const [team, setTeam] = useState("");
  const [title, setTitle] = useState("");
  const [overview, setOverview] = useState("");
  const [supervisorNote, setSupervisorNote] = useState("");

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    run(async () => {
      const result = await createSiteLog(projectId, {
        log_date: logDate,
        weather,
        temperature: toInput(temperature),
        construction_location: location,
        construction_team: toInput(team),
        title,
        overview: toInput(overview),
        supervisor_note: toInput(supervisorNote),
      });
      onSelectLog(result.data.id);
    });
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle>新建施工日志</CardTitle>
      </CardHeader>
      <CardContent>
        <form
          aria-label="新建施工日志表单"
          className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3"
          onSubmit={handleSubmit}
        >
          <TextField label="施工日期" type="date" required value={logDate} onChange={setLogDate} />
          <TextField label="天气" required value={weather} onChange={setWeather} placeholder="晴 / 多云 / 小雨" />
          <TextField label="温度" value={temperature} onChange={setTemperature} placeholder="12℃" />
          <TextField label="施工部位" required value={location} onChange={setLocation} placeholder="A 区基坑" />
          <TextField label="施工班组" value={team} onChange={setTeam} placeholder="钢筋一班" />
          <TextField label="日志标题" required value={title} onChange={setTitle} placeholder="基坑开挖与支护施工" />
          <TextareaField label="总体情况摘要" value={overview} onChange={setOverview} placeholder="当日施工总体情况…" />
          <TextareaField label="现场负责人记录" value={supervisorNote} onChange={setSupervisorNote} placeholder="现场负责人当日记录（普通文本，非电子签名）…" />
          <div className="sm:col-span-2 lg:col-span-3">
            <Button type="submit" disabled={saving}>
              创建施工日志
            </Button>
          </div>
        </form>
      </CardContent>
    </Card>
  );
}

/** 当日施工内容：当前日志 work_items 列表 + 新增表单 + 删除。 */
function WorkItemsSection({ projectId, data, run, saving }: SectionProps) {
  const [wbsTaskId, setWbsTaskId] = useState("");
  const [location, setLocation] = useState("");
  const [process, setProcess] = useState("");
  const [content, setContent] = useState("");
  const [plannedQuantity, setPlannedQuantity] = useState("");
  const [actualQuantity, setActualQuantity] = useState("");
  const [unit, setUnit] = useState("");
  const [completion, setCompletion] = useState("");
  const [team, setTeam] = useState("");
  const [remark, setRemark] = useState("");

  if (!data) return <EmptyNotice />;

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const input: WorkItemInput = {
      wbs_task_id: toInput(wbsTaskId),
      construction_location: toInput(location),
      process: toInput(process),
      content: toInput(content),
      planned_quantity: toInput(plannedQuantity),
      actual_quantity: toInput(actualQuantity),
      unit: toInput(unit),
      completion: toInput(completion),
      construction_team: toInput(team),
      remark: toInput(remark),
    };
    run(() => addWorkItem(projectId, data.id, input));
  };

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader>
          <CardTitle>当日施工内容（{data.log_no}）</CardTitle>
        </CardHeader>
        <CardContent>
          {data.work_items.length === 0 ? (
            <EmptyNotice />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b text-muted-foreground">
                    <th className="py-2">施工部位</th>
                    <th>工艺</th>
                    <th>内容</th>
                    <th>计划量</th>
                    <th>实际量</th>
                    <th>单位</th>
                    <th>完成情况</th>
                    <th>班组</th>
                    <th>操作</th>
                  </tr>
                </thead>
                <tbody>
                  {data.work_items.map((item) => (
                    <tr key={item.id} className="border-b last:border-0">
                      <td className="py-2">{item.construction_location}</td>
                      <td>{item.process}</td>
                      <td>{item.content}</td>
                      <td>{item.planned_quantity ?? "—"}</td>
                      <td>{item.actual_quantity ?? "—"}</td>
                      <td>{item.unit}</td>
                      <td>{item.completion}</td>
                      <td>{item.construction_team}</td>
                      <td>
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          aria-label={`删除施工内容 ${item.content || item.id}`}
                          disabled={saving}
                          onClick={() => run(() => removeWorkItem(projectId, data.id, item.id))}
                        >
                          删除
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>新增施工内容</CardTitle>
        </CardHeader>
        <CardContent>
          <form
            aria-label="新增施工内容表单"
            className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3"
            onSubmit={handleSubmit}
          >
            <TextField label="WBS 任务 ID" value={wbsTaskId} onChange={setWbsTaskId} />
            <TextField label="施工部位" value={location} onChange={setLocation} />
            <TextField label="施工工艺" value={process} onChange={setProcess} />
            <TextField label="施工内容" value={content} onChange={setContent} placeholder="绑扎基础钢筋" />
            <TextField label="计划工程量" value={plannedQuantity} onChange={setPlannedQuantity} placeholder="10.00" />
            <TextField label="实际工程量" value={actualQuantity} onChange={setActualQuantity} placeholder="9.50" />
            <TextField label="单位" value={unit} onChange={setUnit} placeholder="m3" />
            <TextField label="完成情况" value={completion} onChange={setCompletion} placeholder="完成 95%" />
            <TextField label="施工班组" value={team} onChange={setTeam} />
            <TextareaField label="备注" value={remark} onChange={setRemark} />
            <div className="sm:col-span-2 lg:col-span-3">
              <Button type="submit" disabled={saving}>
                新增施工内容
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}

interface LaborDraft {
  labor_company: string;
  team: string;
  company_id: string;
  team_id: string;
  trade: string;
  attendance_count: string;
  working_count: string;
  absence_count: string;
  work_content: string;
  remark: string;
}

function emptyLaborDraft(): LaborDraft {
  return {
    labor_company: "",
    team: "",
    company_id: "",
    team_id: "",
    trade: "",
    attendance_count: "",
    working_count: "",
    absence_count: "",
    work_content: "",
    remark: "",
  };
}

function laborToInput(draft: LaborDraft): LaborInput {
  return {
    labor_company: toInput(draft.labor_company),
    team: toInput(draft.team),
    // 解除关联时明确提交 null，未选择组织时同样提交 null
    company_id: draft.company_id === "" ? null : draft.company_id,
    team_id: draft.team_id === "" ? null : draft.team_id,
    trade: toInput(draft.trade),
    attendance_count: toNumber(draft.attendance_count),
    working_count: toNumber(draft.working_count),
    absence_count: toNumber(draft.absence_count),
    work_content: toInput(draft.work_content),
    remark: toInput(draft.remark),
  };
}

/** 人员投入：行内编辑，整表 PUT 覆盖；劳务公司/班组下拉来自劳务管理 API。 */
function LaborSection({ projectId, data, run, saving }: SectionProps) {
  const [drafts, setDrafts] = useState<LaborDraft[]>([]);
  const [companies, setCompanies] = useState<LaborCompany[]>([]);
  const [allTeams, setAllTeams] = useState<LaborTeam[]>([]);
  const [orgError, setOrgError] = useState<unknown>(null);
  useEffect(() => {
    setDrafts(
      (data?.labor_records ?? []).map((record) => ({
        labor_company: record.labor_company,
        team: record.team,
        company_id: record.company_id ?? "",
        team_id: record.team_id ?? "",
        trade: record.trade,
        attendance_count: textOrEmpty(record.attendance_count),
        working_count: textOrEmpty(record.working_count),
        absence_count: textOrEmpty(record.absence_count),
        work_content: record.work_content,
        remark: record.remark,
      })),
    );
  }, [data]);

  useEffect(() => {
    let active = true;
    setOrgError(null);
    Promise.all([listLaborCompanies(projectId), listLaborTeams(projectId)])
      .then(([companyRes, teamRes]) => {
        if (!active) return;
        setCompanies(companyRes.data);
        setAllTeams(teamRes.data);
      })
      .catch((cause: unknown) => {
        if (active) setOrgError(cause);
      });
    return () => {
      active = false;
    };
  }, [projectId]);

  if (!data) return <EmptyNotice />;

  const update = (index: number, key: keyof LaborDraft, value: string) => {
    setDrafts((current) =>
      current.map((draft, i) => {
        if (i !== index) return draft;
        if (key === "company_id") {
          // 切换公司时清空班组关联与自由文本，避免归属不一致
          return { ...draft, company_id: value, team_id: "", team: "" };
        }
        return { ...draft, [key]: value };
      }),
    );
  };

  const save = () => {
    run(() => setLaborRecords(projectId, data.id, drafts.map(laborToInput)));
  };

  const companyOptions = [
    { value: "", label: "不关联（自由文本）" },
    ...companies.map((company) => ({ value: company.id, label: company.name })),
  ];

  return (
    <div className="space-y-4">
      {orgError ? (
        <p className="text-sm text-destructive">
          劳务组织加载失败：{describeApiError(orgError).description}
        </p>
      ) : null}
      {drafts.length === 0 ? <EmptyNotice /> : null}
      {drafts.map((draft, index) => {
        const teamOptions = [
          { value: "", label: "不关联（自由文本）" },
          ...allTeams
            .filter((team) =>
              draft.company_id === "" ? true : team.company_id === draft.company_id,
            )
            .map((team) => ({ value: team.id, label: team.name })),
        ];
        return (
          <RecordRow key={`labor-${index}`} label={`人员记录 ${index + 1}`}>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              <SelectField
                id={`labor-company-id-${index}`}
                label="劳务公司"
                value={draft.company_id}
                options={companyOptions}
                onChange={(value) => update(index, "company_id", value)}
              />
              <SelectField
                id={`labor-team-id-${index}`}
                label="劳务班组"
                value={draft.team_id}
                options={teamOptions}
                onChange={(value) => update(index, "team_id", value)}
              />
              <TextField id={`labor-company-${index}`} label="劳务公司（文本）" value={draft.labor_company} onChange={(value) => update(index, "labor_company", value)} />
              <TextField id={`labor-team-${index}`} label="班组（文本）" value={draft.team} onChange={(value) => update(index, "team", value)} />
              <TextField id={`labor-trade-${index}`} label="工种" value={draft.trade} onChange={(value) => update(index, "trade", value)} />
              <TextField id={`labor-attendance-${index}`} label="出勤人数" value={draft.attendance_count} onChange={(value) => update(index, "attendance_count", value)} />
              <TextField id={`labor-working-${index}`} label="出勤工日" value={draft.working_count} onChange={(value) => update(index, "working_count", value)} />
              <TextField id={`labor-absence-${index}`} label="缺勤人数" value={draft.absence_count} onChange={(value) => update(index, "absence_count", value)} />
              <TextareaField id={`labor-work-content-${index}`} label="工作内容" value={draft.work_content} onChange={(value) => update(index, "work_content", value)} />
              <TextareaField id={`labor-remark-${index}`} label="备注" value={draft.remark} onChange={(value) => update(index, "remark", value)} />
            </div>
            <div>
              <Button
                type="button"
                variant="outline"
                size="sm"
                aria-label={`删除人员记录 ${index + 1}`}
                disabled={saving}
                onClick={() => setDrafts((current) => current.filter((_, i) => i !== index))}
              >
                删除该行
              </Button>
            </div>
          </RecordRow>
        );
      })}
      <div className="flex gap-2">
        <Button type="button" variant="outline" disabled={saving} onClick={() => setDrafts((current) => [...current, emptyLaborDraft()])}>
          添加一行
        </Button>
        <Button type="button" disabled={saving} onClick={save}>
          保存人员投入
        </Button>
      </div>
    </div>
  );
}

interface EquipmentDraft {
  equipment_id: string;
  equipment_name: string;
  equipment_no: string;
  usage_location: string;
  machine_shift: string;
  usage_hours: string;
  work_status: string;
  fault_status: string;
  remark: string;
}

function emptyEquipmentDraft(): EquipmentDraft {
  return {
    equipment_id: "",
    equipment_name: "",
    equipment_no: "",
    usage_location: "",
    machine_shift: "",
    usage_hours: "",
    work_status: "",
    fault_status: "",
    remark: "",
  };
}

function equipmentToInput(draft: EquipmentDraft): EquipmentInput {
  return {
    equipment_id: toInput(draft.equipment_id),
    equipment_name: toInput(draft.equipment_name),
    equipment_no: toInput(draft.equipment_no),
    usage_location: toInput(draft.usage_location),
    machine_shift: toInput(draft.machine_shift),
    usage_hours: toInput(draft.usage_hours),
    work_status: toInput(draft.work_status),
    fault_status: toInput(draft.fault_status),
    remark: toInput(draft.remark),
  };
}

/** 机械设备投入：行内编辑，整表 PUT 覆盖。 */
function EquipmentSection({ projectId, data, run, saving }: SectionProps) {
  const [drafts, setDrafts] = useState<EquipmentDraft[]>([]);
  useEffect(() => {
    setDrafts(
      (data?.equipment_records ?? []).map((record) => ({
        equipment_id: textOrEmpty(record.equipment_id),
        equipment_name: record.equipment_name,
        equipment_no: record.equipment_no,
        usage_location: record.usage_location,
        machine_shift: textOrEmpty(record.machine_shift),
        usage_hours: textOrEmpty(record.usage_hours),
        work_status: record.work_status,
        fault_status: record.fault_status,
        remark: record.remark,
      })),
    );
  }, [data]);

  if (!data) return <EmptyNotice />;

  const update = (index: number, key: keyof EquipmentDraft, value: string) => {
    setDrafts((current) =>
      current.map((draft, i) => (i === index ? { ...draft, [key]: value } : draft)),
    );
  };

  const save = () => {
    run(() => setEquipmentRecords(projectId, data.id, drafts.map(equipmentToInput)));
  };

  return (
    <div className="space-y-4">
      {drafts.length === 0 ? <EmptyNotice /> : null}
      {drafts.map((draft, index) => (
        <RecordRow key={`equipment-${index}`} label={`设备记录 ${index + 1}`}>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            <TextField id={`equipment-id-${index}`} label="设备 ID" value={draft.equipment_id} onChange={(value) => update(index, "equipment_id", value)} />
            <TextField id={`equipment-name-${index}`} label="设备名称" value={draft.equipment_name} onChange={(value) => update(index, "equipment_name", value)} />
            <TextField id={`equipment-no-${index}`} label="设备编号" value={draft.equipment_no} onChange={(value) => update(index, "equipment_no", value)} />
            <TextField id={`equipment-location-${index}`} label="使用部位" value={draft.usage_location} onChange={(value) => update(index, "usage_location", value)} />
            <TextField id={`equipment-shift-${index}`} label="台班" value={draft.machine_shift} onChange={(value) => update(index, "machine_shift", value)} />
            <TextField id={`equipment-hours-${index}`} label="使用台时" value={draft.usage_hours} onChange={(value) => update(index, "usage_hours", value)} />
            <TextField id={`equipment-work-status-${index}`} label="工作状态" value={draft.work_status} onChange={(value) => update(index, "work_status", value)} />
            <TextField id={`equipment-fault-status-${index}`} label="故障状态" value={draft.fault_status} onChange={(value) => update(index, "fault_status", value)} />
            <TextareaField id={`equipment-remark-${index}`} label="备注" value={draft.remark} onChange={(value) => update(index, "remark", value)} />
          </div>
          <div>
            <Button
              type="button"
              variant="outline"
              size="sm"
              aria-label={`删除设备记录 ${index + 1}`}
              disabled={saving}
              onClick={() => setDrafts((current) => current.filter((_, i) => i !== index))}
            >
              删除该行
            </Button>
          </div>
        </RecordRow>
      ))}
      <div className="flex gap-2">
        <Button type="button" variant="outline" disabled={saving} onClick={() => setDrafts((current) => [...current, emptyEquipmentDraft()])}>
          添加一行
        </Button>
        <Button type="button" disabled={saving} onClick={save}>
          保存设备投入
        </Button>
      </div>
    </div>
  );
}

interface MaterialDraft {
  material_id: string;
  material_name: string;
  specification: string;
  used_quantity: string;
  unit: string;
  usage_location: string;
  wbs_task_id: string;
  remark: string;
}

function emptyMaterialDraft(): MaterialDraft {
  return {
    material_id: "",
    material_name: "",
    specification: "",
    used_quantity: "",
    unit: "",
    usage_location: "",
    wbs_task_id: "",
    remark: "",
  };
}

function materialToInput(draft: MaterialDraft): MaterialUseInput {
  return {
    material_id: toInput(draft.material_id),
    material_name: toInput(draft.material_name),
    specification: toInput(draft.specification),
    used_quantity: toInput(draft.used_quantity),
    unit: toInput(draft.unit),
    usage_location: toInput(draft.usage_location),
    // 空选择必须显式提交 null，否则字段被丢弃、后端无法解除关联。
    wbs_task_id: toInput(draft.wbs_task_id) ?? null,
    remark: toInput(draft.remark),
  };
}

/** 材料使用记录：行内编辑，整表 PUT 覆盖；每条记录可关联本项目 WBS 施工任务。 */
function MaterialSection({ projectId, data, run, saving }: SectionProps) {
  const [drafts, setDrafts] = useState<MaterialDraft[]>([]);
  const [tasks, setTasks] = useState<WbsTask[]>([]);
  const [tasksError, setTasksError] = useState<unknown>(null);

  useEffect(() => {
    let current = true;
    setTasksError(null);
    listWbsTasks(projectId)
      .then((result) => {
        if (current) setTasks(result.data);
      })
      .catch((cause: unknown) => {
        if (current) setTasksError(cause);
      });
    return () => {
      current = false;
    };
  }, [projectId]);

  useEffect(() => {
    setDrafts(
      (data?.material_records ?? []).map((record) => ({
        material_id: textOrEmpty(record.material_id),
        material_name: record.material_name,
        specification: record.specification,
        used_quantity: textOrEmpty(record.used_quantity),
        unit: record.unit,
        usage_location: record.usage_location,
        wbs_task_id: textOrEmpty(record.wbs_task_id),
        remark: record.remark,
      })),
    );
  }, [data]);

  if (!data) return <EmptyNotice />;

  const taskOptions = tasks.map((task) => ({ value: task.id, label: `${task.code} ${task.name}` }));

  const update = (index: number, key: keyof MaterialDraft, value: string) => {
    setDrafts((current) =>
      current.map((draft, i) => (i === index ? { ...draft, [key]: value } : draft)),
    );
  };

  const save = () => {
    run(() => setMaterialRecords(projectId, data.id, drafts.map(materialToInput)));
  };

  return (
    <div className="space-y-4">
      {tasksError !== null ? (
        <p role="alert" className="text-sm text-destructive">
          WBS 任务加载失败：{describeApiError(tasksError).description}
        </p>
      ) : null}
      {drafts.length === 0 ? <EmptyNotice /> : null}
      {drafts.map((draft, index) => (
        <RecordRow key={`material-${index}`} label={`材料记录 ${index + 1}`}>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            <SelectField
              id={`material-wbs-task-${index}`}
              label="关联施工任务"
              value={draft.wbs_task_id}
              options={taskOptions}
              placeholder="不关联任务"
              onChange={(value) => update(index, "wbs_task_id", value)}
            />
            <TextField id={`material-id-${index}`} label="材料 ID" value={draft.material_id} onChange={(value) => update(index, "material_id", value)} />
            <TextField id={`material-name-${index}`} label="材料名称" value={draft.material_name} onChange={(value) => update(index, "material_name", value)} />
            <TextField id={`material-spec-${index}`} label="规格型号" value={draft.specification} onChange={(value) => update(index, "specification", value)} />
            <TextField id={`material-quantity-${index}`} label="使用数量" value={draft.used_quantity} onChange={(value) => update(index, "used_quantity", value)} />
            <TextField id={`material-unit-${index}`} label="单位" value={draft.unit} onChange={(value) => update(index, "unit", value)} />
            <TextField id={`material-location-${index}`} label="使用部位" value={draft.usage_location} onChange={(value) => update(index, "usage_location", value)} />
            <TextareaField id={`material-remark-${index}`} label="备注" value={draft.remark} onChange={(value) => update(index, "remark", value)} />
          </div>
          <div>
            <Button
              type="button"
              variant="outline"
              size="sm"
              aria-label={`删除材料记录 ${index + 1}`}
              disabled={saving}
              onClick={() => setDrafts((current) => current.filter((_, i) => i !== index))}
            >
              删除该行
            </Button>
          </div>
        </RecordRow>
      ))}
      <div className="flex gap-2">
        <Button type="button" variant="outline" disabled={saving} onClick={() => setDrafts((current) => [...current, emptyMaterialDraft()])}>
          添加一行
        </Button>
        <Button type="button" disabled={saving} onClick={save}>
          保存材料记录
        </Button>
      </div>
      <SiteLogMaterialTracePanel projectId={projectId} siteLogId={data.id} />
    </div>
  );
}

interface QualitySafetyDraft {
  quality_check: string;
  quality_issue_desc: string;
  quality_rectify: string;
  quality_issue_id: string;
  safety_check: string;
  safety_hazard_desc: string;
  safety_rectify: string;
  safety_issue_id: string;
  emergency_events: string;
}

function emptyQualitySafetyDraft(): QualitySafetyDraft {
  return {
    quality_check: "",
    quality_issue_desc: "",
    quality_rectify: "",
    quality_issue_id: "",
    safety_check: "",
    safety_hazard_desc: "",
    safety_rectify: "",
    safety_issue_id: "",
    emergency_events: "",
  };
}

/** 质量与安全情况：单对象表单，PUT 覆盖。 */
function QualitySafetySection({ projectId, data, run, saving }: SectionProps) {
  const [draft, setDraft] = useState<QualitySafetyDraft>(emptyQualitySafetyDraft);
  useEffect(() => {
    const record = data?.quality_safety[0];
    setDraft(
      record
        ? {
            quality_check: record.quality_check,
            quality_issue_desc: record.quality_issue_desc,
            quality_rectify: record.quality_rectify,
            quality_issue_id: textOrEmpty(record.quality_issue_id),
            safety_check: record.safety_check,
            safety_hazard_desc: record.safety_hazard_desc,
            safety_rectify: record.safety_rectify,
            safety_issue_id: textOrEmpty(record.safety_issue_id),
            emergency_events: record.emergency_events,
          }
        : emptyQualitySafetyDraft(),
    );
  }, [data]);

  if (!data) return <EmptyNotice />;

  const update = (key: keyof QualitySafetyDraft, value: string) => {
    setDraft((current) => ({ ...current, [key]: value }));
  };

  const save = () => {
    const input: QualitySafetyInput = {
      quality_check: toInput(draft.quality_check),
      quality_issue_desc: toInput(draft.quality_issue_desc),
      quality_rectify: toInput(draft.quality_rectify),
      quality_issue_id: toInput(draft.quality_issue_id),
      safety_check: toInput(draft.safety_check),
      safety_hazard_desc: toInput(draft.safety_hazard_desc),
      safety_rectify: toInput(draft.safety_rectify),
      safety_issue_id: toInput(draft.safety_issue_id),
      emergency_events: toInput(draft.emergency_events),
    };
    run(() => setQualitySafety(projectId, data.id, input));
  };

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader>
          <CardTitle>质量与安全情况（{data.log_no}）</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            <TextareaField label="质量检查内容" value={draft.quality_check} onChange={(value) => update("quality_check", value)} />
            <TextareaField label="质量问题描述" value={draft.quality_issue_desc} onChange={(value) => update("quality_issue_desc", value)} />
            <TextareaField label="质量整改措施" value={draft.quality_rectify} onChange={(value) => update("quality_rectify", value)} />
            <TextField label="质量问题 ID" value={draft.quality_issue_id} onChange={(value) => update("quality_issue_id", value)} />
            <TextareaField label="安全检查内容" value={draft.safety_check} onChange={(value) => update("safety_check", value)} />
            <TextareaField label="安全隐患描述" value={draft.safety_hazard_desc} onChange={(value) => update("safety_hazard_desc", value)} />
            <TextareaField label="安全整改措施" value={draft.safety_rectify} onChange={(value) => update("safety_rectify", value)} />
            <TextField label="安全隐患 ID" value={draft.safety_issue_id} onChange={(value) => update("safety_issue_id", value)} />
            <TextareaField label="突发事件情况" value={draft.emergency_events} onChange={(value) => update("emergency_events", value)} />
          </div>
          <div className="mt-4">
            <Button type="button" disabled={saving} onClick={save}>
              保存质量与安全情况
            </Button>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}

interface CoordinationDraft {
  coordination_items: string;
  design_issue: string;
  construction_obstacle: string;
  weather_impact: string;
  work_stop: boolean;
  stop_reason: string;
  days_affected: string;
  hours_affected: string;
  responsible_unit: string;
  handling_suggestion: string;
  follow_up_status: string;
}

function emptyCoordinationDraft(): CoordinationDraft {
  return {
    coordination_items: "",
    design_issue: "",
    construction_obstacle: "",
    weather_impact: "",
    work_stop: false,
    stop_reason: "",
    days_affected: "",
    hours_affected: "",
    responsible_unit: "",
    handling_suggestion: "",
    follow_up_status: "",
  };
}

/** 现场协调事项：单对象表单（含停工标记），PUT 覆盖。 */
function CoordinationSection({ projectId, data, run, saving }: SectionProps) {
  const [draft, setDraft] = useState<CoordinationDraft>(emptyCoordinationDraft);
  useEffect(() => {
    const record = data?.coordination[0];
    setDraft(
      record
        ? {
            coordination_items: record.coordination_items,
            design_issue: record.design_issue,
            construction_obstacle: record.construction_obstacle,
            weather_impact: record.weather_impact,
            work_stop: record.work_stop,
            stop_reason: record.stop_reason,
            days_affected: textOrEmpty(record.days_affected),
            hours_affected: textOrEmpty(record.hours_affected),
            responsible_unit: record.responsible_unit,
            handling_suggestion: record.handling_suggestion,
            follow_up_status: record.follow_up_status,
          }
        : emptyCoordinationDraft(),
    );
  }, [data]);

  if (!data) return <EmptyNotice />;

  const update = (key: keyof CoordinationDraft, value: string) => {
    setDraft((current) => ({ ...current, [key]: value }));
  };

  const save = () => {
    const input: CoordinationInput = {
      coordination_items: toInput(draft.coordination_items),
      design_issue: toInput(draft.design_issue),
      construction_obstacle: toInput(draft.construction_obstacle),
      weather_impact: toInput(draft.weather_impact),
      work_stop: draft.work_stop,
      stop_reason: toInput(draft.stop_reason),
      days_affected: toInput(draft.days_affected),
      hours_affected: toInput(draft.hours_affected),
      responsible_unit: toInput(draft.responsible_unit),
      handling_suggestion: toInput(draft.handling_suggestion),
      follow_up_status: toInput(draft.follow_up_status),
    };
    run(() => setCoordination(projectId, data.id, input));
  };

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader>
          <CardTitle>现场协调事项（{data.log_no}）</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            <TextareaField label="协调事项" value={draft.coordination_items} onChange={(value) => update("coordination_items", value)} />
            <TextareaField label="设计问题" value={draft.design_issue} onChange={(value) => update("design_issue", value)} />
            <TextareaField label="施工障碍" value={draft.construction_obstacle} onChange={(value) => update("construction_obstacle", value)} />
            <TextareaField label="天气影响" value={draft.weather_impact} onChange={(value) => update("weather_impact", value)} />
            <CheckboxField
              label="是否停工"
              checked={draft.work_stop}
              onChange={(checked) => setDraft((current) => ({ ...current, work_stop: checked }))}
            />
            <TextField label="停工原因" value={draft.stop_reason} onChange={(value) => update("stop_reason", value)} />
            <TextField label="影响天数" value={draft.days_affected} onChange={(value) => update("days_affected", value)} />
            <TextField label="影响小时数" value={draft.hours_affected} onChange={(value) => update("hours_affected", value)} />
            <TextField label="责任单位" value={draft.responsible_unit} onChange={(value) => update("responsible_unit", value)} />
            <TextareaField label="处理建议" value={draft.handling_suggestion} onChange={(value) => update("handling_suggestion", value)} />
            <TextField label="跟踪状态" value={draft.follow_up_status} onChange={(value) => update("follow_up_status", value)} />
          </div>
          <div className="mt-4">
            <Button type="button" disabled={saving} onClick={save}>
              保存现场协调事项
            </Button>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}

/** 附件与现场照片：附件列表 + 添加表单 + 删除。 */
function AttachmentSection({ projectId, data, run, saving }: SectionProps) {
  const [category, setCategory] = useState("photo");
  const [fileName, setFileName] = useState("");
  const [contentType, setContentType] = useState("");
  const [storageKey, setStorageKey] = useState("");
  const [size, setSize] = useState("");
  const [note, setNote] = useState("");

  if (!data) return <EmptyNotice />;

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const input: AttachmentInput = {
      category: category as AttachmentInput["category"],
      file_name: fileName,
      content_type: toInput(contentType) ?? "",
      storage_key: storageKey,
      size: toNumber(size) ?? 0,
      note: toInput(note),
    };
    run(() => addAttachment(projectId, data.id, input));
  };

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader>
          <CardTitle>附件与现场照片（{data.log_no}）</CardTitle>
        </CardHeader>
        <CardContent>
          {data.attachments.length === 0 ? (
            <EmptyNotice />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b text-muted-foreground">
                    <th className="py-2">类别</th>
                    <th>文件名称</th>
                    <th>备注</th>
                    <th>大小</th>
                    <th>时间</th>
                    <th>操作</th>
                  </tr>
                </thead>
                <tbody>
                  {data.attachments.map((attachment) => (
                    <tr key={attachment.id} className="border-b last:border-0">
                      <td className="py-2">
                        {ATTACHMENT_CATEGORY_LABELS[attachment.category] ?? attachment.category}
                      </td>
                      <td>{attachment.file.name}</td>
                      <td>{attachment.note}</td>
                      <td>{attachment.file.size}</td>
                      <td>{attachment.created_at}</td>
                      <td>
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          aria-label={`删除附件 ${attachment.file.name}`}
                          disabled={saving}
                          onClick={() =>
                            run(() => removeAttachment(projectId, data.id, attachment.id))
                          }
                        >
                          删除
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>添加附件</CardTitle>
        </CardHeader>
        <CardContent>
          <form
            aria-label="添加附件表单"
            className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3"
            onSubmit={handleSubmit}
          >
            <SelectField
              label="附件类别"
              value={category}
              onChange={setCategory}
              options={[
                { value: "photo", label: "现场照片" },
                { value: "record", label: "施工记录" },
                { value: "inspection", label: "检查记录" },
                { value: "other", label: "其他文件" },
              ]}
            />
            <TextField label="文件名称" required value={fileName} onChange={setFileName} />
            <TextField label="内容类型" value={contentType} onChange={setContentType} placeholder="image/jpeg" />
            <TextField label="存储键" required value={storageKey} onChange={setStorageKey} placeholder="uploads/xxx.jpg" />
            <TextField label="大小" value={size} onChange={setSize} placeholder="102400" />
            <TextareaField label="备注" value={note} onChange={setNote} />
            <div className="sm:col-span-2 lg:col-span-3">
              <Button type="submit" disabled={saving}>
                添加附件
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}

/** 日志提交与归档：状态事件 timeline + 状态流转按钮。 */
function SubmitSection({ projectId, data, run, saving }: SectionProps) {
  const [comment, setComment] = useState("");
  if (!data) return <EmptyNotice />;

  const canSubmit = data.status === "draft" || data.status === "returned";
  const canReturn = data.status === "submitted";
  const canArchive = data.status === "submitted";

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader className="flex-row items-center justify-between space-y-0">
          <CardTitle className="text-base">日志状态：{data.log_no}</CardTitle>
          {statusNode(data.status)}
        </CardHeader>
        <CardContent className="space-y-3">
          {data.status === "archived" ? (
            <p role="status" className="text-sm text-amber-700">
              该日志已归档，禁止编辑。
            </p>
          ) : (
            <>
              <FormField id="field-流转意见" label="流转意见">
                <textarea
                  id="field-流转意见"
                  aria-label="流转意见"
                  value={comment}
                  rows={3}
                  placeholder="提交 / 退回 / 归档意见（可选）"
                  className={`${formFieldInputClassName} h-auto py-2`}
                  onChange={(event) => setComment(event.target.value)}
                />
              </FormField>
              <div className="flex flex-wrap gap-2">
                {canSubmit ? (
                  <Button
                    type="button"
                    disabled={saving}
                    onClick={() => run(() => submitSiteLog(projectId, data.id, comment.trim()))}
                  >
                    提交
                  </Button>
                ) : null}
                {canReturn ? (
                  <Button
                    type="button"
                    variant="outline"
                    disabled={saving}
                    onClick={() => run(() => returnSiteLog(projectId, data.id, comment.trim()))}
                  >
                    退回
                  </Button>
                ) : null}
                {canArchive ? (
                  <Button
                    type="button"
                    variant="outline"
                    disabled={saving}
                    onClick={() => run(() => archiveSiteLog(projectId, data.id, comment.trim()))}
                  >
                    归档
                  </Button>
                ) : null}
              </div>
            </>
          )}
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>状态事件历史</CardTitle>
        </CardHeader>
        <CardContent>
          {data.events.length === 0 ? (
            <EmptyNotice />
          ) : (
            <ol className="space-y-3 text-sm">
              {[...data.events].reverse().map((event) => (
                <li key={event.id} className="flex flex-wrap items-start gap-2">
                  <StatusBadge
                    label={ACTION_LABELS[event.action] ?? event.action}
                    tone={event.action === "return" ? "danger" : event.action === "archive" ? "success" : "info"}
                  />
                  <span>
                    {STATUS_LABELS[event.from_status ?? ""] ?? event.from_status ?? "—"} →{" "}
                    {STATUS_LABELS[event.to_status] ?? event.to_status}
                  </span>
                  {event.comment ? <span className="text-muted-foreground">：{event.comment}</span> : null}
                  <span className="ml-auto text-muted-foreground">
                    {event.operator} · {event.created_at}
                  </span>
                </li>
              ))}
            </ol>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

/** 日志统计分析：统计卡片 + 简易条状图 + 汇总列表。 */
function StatisticsSection({ statistics }: SectionProps) {
  if (!statistics) return <EmptyNotice text="暂无统计数据。" />;
  const maxCount = Math.max(1, ...statistics.by_date.map((item) => item.count));
  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <SummaryCard title="日志总数" value={statistics.total} />
        <SummaryCard title="草稿" value={statistics.draft} />
        <SummaryCard title="已提交" value={statistics.submitted} />
        <SummaryCard title="已退回" value={statistics.returned} />
        <SummaryCard title="已归档" value={statistics.archived} />
        <SummaryCard title="停工天数" value={statistics.stop_count} />
        <SummaryCard title="异常天数" value={statistics.abnormal_count} />
      </div>
      <Card>
        <CardHeader>
          <CardTitle>按日期分布</CardTitle>
        </CardHeader>
        <CardContent>
          {statistics.by_date.length === 0 ? (
            <EmptyNotice />
          ) : (
            <div className="space-y-2">
              {statistics.by_date.map((item) => (
                <div key={item.log_date} className="flex items-center gap-2 text-sm">
                  <span className="w-28 shrink-0 text-muted-foreground">{item.log_date}</span>
                  <div className="h-4 flex-1 rounded bg-muted">
                    <div
                      className="h-4 rounded bg-primary"
                      style={{ width: `${Math.round((item.count / maxCount) * 100)}%` }}
                    />
                  </div>
                  <span className="w-10 shrink-0 text-right">{item.count}</span>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
      <div className="grid gap-3 sm:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>按班组分布</CardTitle>
          </CardHeader>
          <CardContent>
            {statistics.by_team.length === 0 ? (
              <EmptyNotice />
            ) : (
              <ul className="space-y-1 text-sm">
                {statistics.by_team.map((item) => (
                  <li key={item.team} className="flex justify-between">
                    <span>{item.team}</span>
                    <span className="text-muted-foreground">{item.count}</span>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>按施工部位分布</CardTitle>
          </CardHeader>
          <CardContent>
            {statistics.by_location.length === 0 ? (
              <EmptyNotice />
            ) : (
              <ul className="space-y-1 text-sm">
                {statistics.by_location.map((item) => (
                  <li key={item.location} className="flex justify-between">
                    <span>{item.location}</span>
                    <span className="text-muted-foreground">{item.count}</span>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      </div>
      <Card>
        <CardHeader>
          <CardTitle>材料用量汇总</CardTitle>
        </CardHeader>
        <CardContent>
          {statistics.material_summary.length === 0 ? (
            <EmptyNotice />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b text-muted-foreground">
                    <th className="py-2">材料名称</th>
                    <th>单位</th>
                    <th>总用量</th>
                    <th>记录次数</th>
                  </tr>
                </thead>
                <tbody>
                  {statistics.material_summary.map((item, index) => (
                    <tr key={`${item.material_name}-${index}`} className="border-b last:border-0">
                      <td className="py-2">{item.material_name}</td>
                      <td>{item.unit}</td>
                      <td>{item.total_quantity}</td>
                      <td>{item.count}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>
      <div className="grid gap-3 sm:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>人员投入趋势</CardTitle>
          </CardHeader>
          <CardContent>
            {statistics.labor_trend.length === 0 ? (
              <EmptyNotice />
            ) : (
              <ul className="space-y-1 text-sm">
                {statistics.labor_trend.map((item) => (
                  <li key={item.log_date} className="flex justify-between">
                    <span>{item.log_date}</span>
                    <span className="text-muted-foreground">{item.value}</span>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>设备投入趋势</CardTitle>
          </CardHeader>
          <CardContent>
            {statistics.equipment_trend.length === 0 ? (
              <EmptyNotice />
            ) : (
              <ul className="space-y-1 text-sm">
                {statistics.equipment_trend.map((item) => (
                  <li key={item.log_date} className="flex justify-between">
                    <span>{item.log_date}</span>
                    <span className="text-muted-foreground">{item.value}</span>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

export const SECTION_COMPONENTS: Record<SiteLogSection, ComponentType<SectionProps>> = {
  总览: OverviewSection,
  日志列表: LogListSection,
  新建施工日志: CreateSection,
  "WBS 任务关联": WbsLinkSection,
  当日施工内容: WorkItemsSection,
  人员投入: LaborSection,
  机械设备投入: EquipmentSection,
  材料使用记录: MaterialSection,
  质量与安全情况: QualitySafetySection,
  现场协调事项: CoordinationSection,
  附件与现场照片: AttachmentSection,
  日志提交与归档: SubmitSection,
  日志统计分析: StatisticsSection,
};
