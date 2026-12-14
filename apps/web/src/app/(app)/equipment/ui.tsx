"use client";

/** 设备工作区共享展示组件：统计卡、状态徽标、详情行、时间线与二次确认按钮。 */

import type { InputHTMLAttributes, ReactNode, SelectHTMLAttributes, TextareaHTMLAttributes } from "react";

import { Button } from "@/components/ui/button";
import { ErrorState } from "@/components/ui/error-state";
import { LoadingState } from "@/components/ui/loading-state";
import { StatusBadge, type StatusTone } from "@/components/ui/status-badge";
import { ApiClientError, describeApiError } from "@/lib/api-client";
import { ACTION_LABELS, STATUS_LABELS, formatDateTime } from "./types";

export function actionErrorText(error: unknown): string {
  if (error instanceof ApiClientError) return describeApiError(error).description;
  if (error instanceof Error) return error.message;
  return describeApiError(error).description;
}

export function StatCard({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border p-3">
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className="text-xl font-semibold">{value}</div>
    </div>
  );
}

export function Pill({
  labelMap,
  toneMap,
  status,
}: {
  labelMap: Record<string, string>;
  toneMap: Record<string, StatusTone>;
  status: string | null | undefined;
}) {
  const value = status ?? "";
  return <StatusBadge tone={toneMap[value] ?? "neutral"} label={labelMap[value] ?? (value || "-")} />;
}

export function DetailRow({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex gap-2 text-sm">
      <span className="min-w-32 shrink-0 text-muted-foreground">{label}</span>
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

interface StatusEvent {
  action: string;
  from_status: string | null;
  to_status: string;
  operator: string;
  note: string;
  created_at: string;
}

/** 追加式状态事件时间线：按后端顺序展示，不重排、不合并。 */
export function EventTimeline({
  events,
  emptyText = "暂无状态事件。",
}: {
  events: StatusEvent[];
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
            {ACTION_LABELS[event.action] ?? event.action}
            {`（${event.from_status ? `${STATUS_LABELS[event.from_status] ?? event.from_status} → ` : ""}${
              STATUS_LABELS[event.to_status] ?? event.to_status
            }）`}
          </div>
          {event.operator ? <div className="text-muted-foreground">操作人：{event.operator}</div> : null}
          {event.note ? <div className="text-muted-foreground">说明：{event.note}</div> : null}
          <div className="text-xs text-muted-foreground">{formatDateTime(event.created_at)}</div>
        </li>
      ))}
    </ol>
  );
}

/** 分区级加载/错误/空数据统一状态。 */
export function SectionShell({
  loading,
  error,
  empty,
  emptyText,
  onRetry,
  children,
}: {
  loading: boolean;
  error?: unknown;
  empty?: boolean;
  emptyText?: string;
  onRetry: () => void;
  children: ReactNode;
}) {
  if (loading) {
    return <LoadingState label="正在加载设备数据…" />;
  }
  if (error) {
    return <ErrorState title="加载失败" description="设备数据加载失败，请重试。" onRetry={onRetry} />;
  }
  if (empty) {
    return (
      <div className="space-y-2 rounded-lg border p-4 text-sm">
        <p>{emptyText ?? "暂无数据。"}</p>
        <Button type="button" variant="outline" size="sm" onClick={onRetry}>
          重新加载
        </Button>
      </div>
    );
  }
  return <>{children}</>;
}

/** 二次确认：重要状态操作必须显式确认后才提交。 */
export function ConfirmButton({
  label,
  confirmText,
  disabled,
  onConfirm,
  testId,
}: {
  label: string;
  confirmText: string;
  disabled?: boolean;
  onConfirm: () => unknown;
  testId?: string;
}) {
  return (
    <Button
      type="button"
      size="sm"
      data-testid={testId}
      disabled={disabled}
      onClick={() => {
        if (typeof window !== "undefined" && typeof window.confirm === "function") {
          if (!window.confirm(confirmText)) return;
        }
        void onConfirm();
      }}
    >
      {label}
    </Button>
  );
}

export function Field({
  label,
  required,
  children,
}: {
  label: string;
  required?: boolean;
  children: ReactNode;
}) {
  return (
    <label className="flex flex-col gap-1 text-sm">
      <span className="text-muted-foreground">
        {label}
        {required ? <span className="text-destructive"> *</span> : null}
      </span>
      {children}
    </label>
  );
}

export function TextInput(props: InputHTMLAttributes<HTMLInputElement>) {
  return <input {...props} className={`rounded border px-2 py-1 text-sm ${props.className ?? ""}`} />;
}

export function TextArea(props: TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return <textarea {...props} className={`rounded border px-2 py-1 text-sm ${props.className ?? ""}`} />;
}

export function Select({
  options,
  includeEmpty,
  ...props
}: SelectHTMLAttributes<HTMLSelectElement> & {
  options: { value: string; label: string }[];
  includeEmpty?: string;
}) {
  return (
    <select {...props} className={`rounded border px-2 py-1 text-sm ${props.className ?? ""}`}>
      {includeEmpty !== undefined ? <option value="">{includeEmpty}</option> : null}
      {options.map((option) => (
        <option key={option.value} value={option.value}>
          {option.label}
        </option>
      ))}
    </select>
  );
}

export function FormMessage({ error }: { error?: unknown }) {
  if (error) {
    return (
      <p role="alert" className="text-sm text-destructive">
        {actionErrorText(error)}
      </p>
    );
  }
  return null;
}

export function Table({ head, children }: { head: string[]; children: ReactNode }) {
  return (
    <div className="overflow-x-auto rounded-lg border">
      <table className="w-full text-left text-sm">
        <thead className="bg-muted/50">
          <tr>
            {head.map((title) => (
              <th key={title} className="whitespace-nowrap px-3 py-2 font-medium">
                {title}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  );
}
