/** 物料工作区共享的表单、状态与分页工具。 */

import { useEffect, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import type { StatusTone } from "@/components/ui/status-badge";

export const fieldClass = "rounded border bg-background px-3 py-2 text-sm";
export const QUANTITY_PATTERN = /^\d+(\.\d{1,3})?$/;

export const DOCUMENT_STATUS_LABELS: Record<string, string> = {
  draft: "草稿",
  pending: "待处理",
  submitted: "已提交",
  confirmed: "已确认",
  completed: "已完成",
  reversed: "已冲销",
  cancelled: "已取消",
};

export const DOCUMENT_STATUS_TONES: Record<string, StatusTone> = {
  draft: "neutral",
  pending: "warning",
  submitted: "info",
  confirmed: "success",
  completed: "success",
  reversed: "danger",
  cancelled: "danger",
};

export const ALERT_LEVEL_LABELS: Record<string, string> = {
  low: "低库存",
  warning: "预警",
  high: "严重",
  critical: "紧急",
};

export const MOVEMENT_TYPE_LABELS: Record<string, string> = {
  receipt: "入库",
  receipt_reverse: "入库冲销",
  issue: "出库",
  transfer: "调拨",
  stocktake: "盘点",
  requisition: "领用",
  return: "退库",
};

export const MOVEMENT_DIRECTION_LABELS: Record<string, string> = {
  in: "增加",
  out: "减少",
};

export const ALERT_LEVEL_TONES: Record<string, StatusTone> = {
  low: "info",
  warning: "warning",
  high: "danger",
  critical: "danger",
};

export function enabledStatus(status: string | undefined): string {
  return status === "active" ? "active" : "disabled";
}

export function statusText(key: string | undefined): string {
  if (!key) return "—";
  if (key === "active") return "启用";
  if (key === "disabled") return "停用";
  return DOCUMENT_STATUS_LABELS[key] ?? key;
}

export function isDraft(status: string | undefined): boolean {
  return !status || status === "draft";
}

export function formatQuantity(value: string | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  const amount = Number(value);
  if (!Number.isFinite(amount)) return value;
  return amount.toLocaleString("zh-CN", { maximumFractionDigits: 3 });
}

export function statValue(value: unknown): string {
  if (value === null || value === undefined || value === "") return "—";
  return String(value);
}

export function today(): string {
  const now = new Date();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${now.getFullYear()}-${month}-${day}`;
}

/** 数量字段始终为字符串；校验只检查格式与正负，不参与余额计算。 */
export function validQuantity(value: string, allowZero = false): boolean {
  if (!QUANTITY_PATTERN.test(value)) return false;
  return allowZero ? Number(value) >= 0 : Number(value) > 0;
}

export function TableFilters({
  children,
  onSearch,
  onReset,
}: {
  children: ReactNode;
  onSearch: () => void;
  onReset: () => void;
}) {
  return (
    <div className="flex flex-wrap items-center gap-2 rounded-lg border p-3">
      {children}
      <Button type="button" variant="outline" size="sm" onClick={onSearch}>
        搜索
      </Button>
      <Button type="button" variant="outline" size="sm" onClick={onReset}>
        清除筛选
      </Button>
    </div>
  );
}

export function Pagination({
  total,
  page,
  pageSize = 8,
  onPageChange,
}: {
  total: number;
  page: number;
  pageSize?: number;
  onPageChange: (page: number) => void;
}) {
  const pageCount = Math.max(1, Math.ceil(total / pageSize));

  useEffect(() => {
    if (page > pageCount) onPageChange(1);
  }, [page, pageCount, onPageChange]);

  return (
    <div className="flex items-center justify-end gap-2 text-xs text-muted-foreground">
      <span>
        第 {Math.min(page, pageCount)} / {pageCount} 页，共 {total} 条
      </span>
      <Button
        type="button"
        variant="outline"
        size="sm"
        disabled={page <= 1}
        onClick={() => onPageChange(page - 1)}
      >
        上一页
      </Button>
      <Button
        type="button"
        variant="outline"
        size="sm"
        disabled={page >= pageCount}
        onClick={() => onPageChange(page + 1)}
      >
        下一页
      </Button>
    </div>
  );
}

export function pageRows<T>(rows: readonly T[], page: number, pageSize = 8): T[] {
  const start = (Math.max(1, page) - 1) * pageSize;
  return rows.slice(start, start + pageSize);
}

export function TextField({
  label,
  value,
  onChange,
  required = false,
  type = "text",
  placeholder,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  required?: boolean;
  type?: string;
  placeholder?: string;
}) {
  return (
    <label className="space-y-1 text-sm">
      <span>
        {label}
        {required ? " *" : ""}
      </span>
      <input
        aria-label={label}
        type={type}
        className={`${fieldClass} w-full`}
        value={value}
        placeholder={placeholder}
        onChange={(event) => onChange(event.target.value)}
      />
    </label>
  );
}

export function SelectField({
  label,
  value,
  onChange,
  options,
  required = false,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  options: Array<{ value: string; label: string }>;
  required?: boolean;
}) {
  return (
    <label className="space-y-1 text-sm">
      <span>
        {label}
        {required ? " *" : ""}
      </span>
      <select
        aria-label={label}
        className={`${fieldClass} w-full`}
        value={value}
        onChange={(event) => onChange(event.target.value)}
      >
        <option value="">请选择</option>
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </label>
  );
}

export function TextareaField({
  label,
  value,
  onChange,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <label className="space-y-1 text-sm">
      <span>{label}</span>
      <textarea
        aria-label={label}
        className={`${fieldClass} w-full`}
        value={value}
        rows={2}
        onChange={(event) => onChange(event.target.value)}
      />
    </label>
  );
}

export function FormError({ message }: { message: string }) {
  if (!message) return null;
  return (
    <p role="alert" className="text-sm text-destructive">
      {message}
    </p>
  );
}
