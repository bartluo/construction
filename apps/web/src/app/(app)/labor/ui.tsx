"use client";

/** 劳务工作区共享展示组件与表单控件，沿用设备工作区的表单/表格/确认交互模式。 */

import { useRef, useState, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes } from "react";

import { Button } from "@/components/ui/button";
import { ApiClientError, describeApiError } from "@/lib/api-client";

import { maskedValue as maskText } from "./types";

export function actionErrorText(error: unknown): string {
  if (error instanceof ApiClientError) return describeApiError(error).description;
  if (error instanceof Error) return error.message;
  return describeApiError(error).description;
}

export function Panel({
  title,
  description,
  children,
}: {
  title: string;
  description?: string;
  children: ReactNode;
}) {
  return (
    <section role="region" aria-label={title} className="space-y-3 rounded-lg border p-4">
      <div>
        <h3 className="font-medium">{title}</h3>
        {description ? <p className="text-xs text-muted-foreground">{description}</p> : null}
      </div>
      {children}
    </section>
  );
}

export function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border p-3">
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className="text-xl font-semibold break-all">{value}</div>
    </div>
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

export function SelectField({
  label,
  value,
  options,
  onChange,
  includeEmpty,
  required,
  ariaLabel,
  disabled,
}: {
  label: string;
  value: string;
  options: { value: string; label: string }[];
  onChange: (value: string) => void;
  includeEmpty?: string;
  required?: boolean;
  ariaLabel?: string;
  disabled?: boolean;
}) {
  return (
    <Field label={label} required={required}>
      <select
        aria-label={ariaLabel ?? label}
        className="rounded border px-2 py-1 text-sm"
        value={value}
        disabled={disabled}
        onChange={(event) => onChange(event.target.value)}
      >
        {includeEmpty !== undefined ? <option value="">{includeEmpty}</option> : null}
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </Field>
  );
}

/** 与设备 ui.tsx 的 Select 对齐，供表格筛选复用。 */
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

export function TextareaField({
  label,
  value,
  onChange,
  placeholder,
  rows = 2,
  required,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  rows?: number;
  required?: boolean;
}) {
  return (
    <Field label={label} required={required}>
      <textarea
        aria-label={label}
        className="rounded border px-2 py-1 text-sm"
        value={value}
        rows={rows}
        placeholder={placeholder}
        onChange={(event) => onChange(event.target.value)}
      />
    </Field>
  );
}

export function Input(props: InputHTMLAttributes<HTMLInputElement>) {
  return <input {...props} className={`rounded border px-2 py-1 text-sm ${props.className ?? ""}`} />;
}

/**
 * 所有写操作按钮共用：本地 busy 标记防止同一按钮在请求在途时重复提交；
 * 破坏性/驳回动作通过 confirmText 走 window.confirm 二次确认。
 */
export function ActionButton({
  label,
  onAction,
  busy = false,
  busyLabel = "提交中…",
  confirmText,
  disabled = false,
  variant = "default",
  size = "sm",
  title,
}: {
  label: string;
  onAction: () => Promise<unknown> | unknown;
  busy?: boolean;
  busyLabel?: string;
  confirmText?: string;
  disabled?: boolean;
  variant?: "default" | "outline";
  size?: "default" | "sm";
  title?: string;
}) {
  const [pending, setPending] = useState(false);
  const pendingRef = useRef(false);
  const locked = busy || pending || disabled;

  async function handleClick() {
    if (locked || pendingRef.current) return;
    if (confirmText && typeof window !== "undefined" && typeof window.confirm === "function") {
      if (!window.confirm(confirmText)) return;
    }
    pendingRef.current = true;
    setPending(true);
    try {
      await onAction();
    } finally {
      pendingRef.current = false;
      setPending(false);
    }
  }

  return (
    <Button
      type="button"
      variant={variant}
      size={size}
      title={title}
      disabled={locked}
      onClick={() => void handleClick()}
    >
      {pending || busy ? busyLabel : label}
    </Button>
  );
}

export function ConfirmButton({
  label,
  confirmText,
  disabled,
  onConfirm,
}: {
  label: string;
  confirmText: string;
  disabled?: boolean;
  onConfirm: () => unknown;
}) {
  return (
    <ActionButton label={label} busyLabel={label} confirmText={confirmText} disabled={disabled} onAction={onConfirm} />
  );
}

export function EmptyState({ text }: { text: string }) {
  return <p className="text-sm text-muted-foreground">{text}</p>;
}

export function ErrorText({ error, prefix = "操作失败：" }: { error: unknown; prefix?: string }) {
  if (!error) return null;
  return (
    <p role="alert" className="text-sm text-destructive">
      {prefix}
      {actionErrorText(error)}
    </p>
  );
}

export function SuccessText({ children }: { children: ReactNode }) {
  if (!children) return null;
  return (
    <p role="status" className="text-sm text-emerald-700">
      {children}
    </p>
  );
}

export function LoadingState({ label = "正在加载劳务数据…" }: { label?: string }) {
  return (
    <p role="status" className="text-sm text-muted-foreground">
      {label}
    </p>
  );
}

/** 后端返回脱敏字符串；前端仅对漏出的长数字再做截断，不还原原始值。 */
export function MaskedText({ value }: { value: string | number | null | undefined }) {
  return <span className="font-mono text-xs">{maskText(value)}</span>;
}

export function formatMoney(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") return "-";
  const numeric = Number(value);
  if (!Number.isFinite(numeric)) return "-";
  return numeric.toLocaleString("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

export function today(): string {
  const now = new Date();
  const offset = now.getTimezoneOffset() * 60_000;
  return new Date(now.getTime() - offset).toISOString().slice(0, 10);
}

export function monthOf(value?: string): string {
  return (value ?? today()).slice(0, 7);
}

export function Table({ head, children, ariaLabel }: { head: string[]; children: ReactNode; ariaLabel?: string }) {
  return (
    <div className="overflow-x-auto rounded-lg border">
      <table aria-label={ariaLabel} className="w-full text-left text-sm">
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
