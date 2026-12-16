"use client";

import { useState, type FormEvent, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { describeApiError } from "@/lib/api-client";

export type ResourceFieldValue = string | number | string[];
export type ResourceFieldValues = Record<string, ResourceFieldValue>;

export interface FieldOption {
  value: string;
  label: string;
}

export interface FieldConfig {
  name: string;
  label: string;
  type?: "text" | "date" | "month" | "number" | "select" | "multiselect" | "textarea";
  required?: boolean;
  options?: readonly (FieldOption | string)[];
  placeholder?: string;
  defaultValue?: ResourceFieldValue;
  disabled?: boolean;
}

export interface ResourceColumn<T> {
  key: string;
  header?: string;
  title?: string;
  render?: (record: T) => ReactNode;
}

export interface ResourceAction<T> {
  key: string;
  label: string;
  destructive?: boolean;
  disabled?: (record: T) => boolean;
  confirmTitle?: string;
  confirmText?: string;
  /** 配置后，确认弹窗内展示补充表单，例如计量更正或审批意见。 */
  fields?: readonly FieldConfig[];
}

export interface ResourceSectionProps<T extends object> {
  title: string;
  description?: string;
  notice?: string;
  records: readonly T[];
  columns: readonly ResourceColumn<T>[];
  fields?: readonly FieldConfig[];
  create?: (values: ResourceFieldValues) => Promise<unknown>;
  update?: (id: string, values: ResourceFieldValues) => Promise<unknown>;
  canEdit?: (record: T) => boolean;
  createLabel?: string;
  fixed?: ResourceFieldValues;
  actions?: readonly ResourceAction<T>[];
  onAction?: (
    action: ResourceAction<T>,
    record: T,
    values?: ResourceFieldValues,
  ) => Promise<unknown> | unknown;
  emptyText?: string;
  loading?: boolean;
  saving?: boolean;
  error?: unknown;
  onRetry?: () => void;
}

interface PendingAction<T extends object> {
  action: ResourceAction<T>;
  record: T;
  values: ResourceFieldValues;
  validationError: string;
}

function normalizeOptions(options: readonly (FieldOption | string)[] | undefined): FieldOption[] {
  return (options ?? []).map((option) =>
    typeof option === "string" ? { value: option, label: option } : option,
  );
}

function initialValues(fields: readonly FieldConfig[], fixed?: ResourceFieldValues): ResourceFieldValues {
  const values: ResourceFieldValues = { ...(fixed ?? {}) };
  fields.forEach((field) => {
    if (field.defaultValue !== undefined) values[field.name] = field.defaultValue;
    else if (values[field.name] === undefined) {
      values[field.name] = field.type === "multiselect" ? [] : "";
    }
  });
  return values;
}

/** 必填校验；number 额外检查是否为合法数字，multiselect 检查至少选择一项。 */
function validate(
  fields: readonly FieldConfig[],
  values: ResourceFieldValues,
): string {
  for (const field of fields) {
    const raw = values[field.name];
    if (field.type === "multiselect") {
      const selected = Array.isArray(raw) ? raw : [];
      if (field.required && selected.length === 0) return `请选择${field.label}`;
      continue;
    }
    const text = raw === undefined || raw === null ? "" : String(raw);
    if (field.required && text.trim() === "") return `请填写${field.label}`;
    if (field.type === "number" && text.trim() !== "" && !Number.isFinite(Number(text))) {
      return `${field.label}必须是数字`;
    }
  }
  return "";
}

/** 固定字段与表单字段合并；number 转为数字，multiselect 保持数组，其他字段保持字符串。 */
function buildPayload(
  fields: readonly FieldConfig[],
  fixed: ResourceFieldValues | undefined,
  values: ResourceFieldValues,
): ResourceFieldValues {
  const payload: ResourceFieldValues = { ...(fixed ?? {}) };
  fields.forEach((field) => {
    const raw = values[field.name];
    if (field.type === "multiselect") {
      payload[field.name] = Array.isArray(raw) ? [...raw] : [];
    } else if (field.type === "number") {
      payload[field.name] = raw === undefined || raw === "" ? 0 : Number(raw);
    } else {
      payload[field.name] = raw === undefined || raw === null ? "" : String(raw);
    }
  });
  return payload;
}

function displayValue(value: unknown): ReactNode {
  if (value === null || value === undefined || value === "") return "—";
  if (Array.isArray(value)) return value.length ? value.join("、") : "—";
  if (typeof value === "boolean") return value ? "是" : "否";
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

/** 行内动作的无障碍名称附带记录 ID，便于区分同一分区内的多条记录。 */
function recordId(record: object): string {
  return String((record as { id?: string }).id ?? "");
}

function FieldInput({
  field,
  value,
  disabled,
  onChange,
}: {
  field: FieldConfig;
  value: ResourceFieldValue;
  disabled: boolean;
  onChange: (value: ResourceFieldValue) => void;
}) {
  const common = {
    "aria-label": field.label,
    className: "rounded border bg-background px-2 py-1 text-sm",
    disabled: disabled || field.disabled,
    required: field.required,
    value: String(value ?? ""),
  };

  if (field.type === "multiselect") {
    const selected = Array.isArray(value) ? value : [];
    return (
      <select
        aria-label={field.label}
        className="rounded border bg-background px-2 py-1 text-sm"
        disabled={disabled || field.disabled}
        multiple
        required={field.required}
        value={selected}
        onChange={(event) =>
          onChange(Array.from(event.target.selectedOptions, (option) => option.value))
        }
      >
        {normalizeOptions(field.options).map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    );
  }

  if (field.type === "select") {
    return (
      <select {...common} onChange={(event) => onChange(event.target.value)}>
        <option value="">请选择{field.label}</option>
        {normalizeOptions(field.options).map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    );
  }

  if (field.type === "textarea") {
    return (
      <textarea
        {...common}
        rows={3}
        onChange={(event) => onChange(event.target.value)}
      />
    );
  }

  return (
    <input
      {...common}
      type={field.type === "number" ? "number" : field.type === "date" ? "date" : field.type === "month" ? "month" : "text"}
      step={field.type === "number" ? "any" : undefined}
      placeholder={field.placeholder}
      onChange={(event) => onChange(event.target.value)}
    />
  );
}

function Fields({
  fields,
  values,
  disabled,
  onChange,
}: {
  fields: readonly FieldConfig[];
  values: ResourceFieldValues;
  disabled: boolean;
  onChange: (name: string, value: ResourceFieldValue) => void;
}) {
  return (
    <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
      {fields.map((field) => (
        <label key={field.name} className="flex flex-col gap-1 text-sm">
          <span className="text-muted-foreground">
            {field.label}
            {field.required ? <span className="text-destructive"> *</span> : null}
          </span>
          <FieldInput
            field={field}
            value={values[field.name] ?? ""}
            disabled={disabled}
            onChange={(value) => onChange(field.name, value)}
          />
        </label>
      ))}
    </div>
  );
}

/**
 * 工程资料通用分区：统一提供表单创建、状态动作二次确认、表格、加载/空态和错误重试。
 */
export function ResourceSection<T extends object>({
  title,
  description,
  notice,
  records,
  columns,
  fields = [],
  create,
  update,
  canEdit,
  createLabel,
  fixed,
  actions = [],
  onAction,
  emptyText = "暂无数据",
  loading = false,
  saving = false,
  error = null,
  onRetry,
}: ResourceSectionProps<T>) {
  const [formValues, setFormValues] = useState<ResourceFieldValues>(() =>
    initialValues(fields, fixed),
  );
  const [formError, setFormError] = useState("");
  const [editingId, setEditingId] = useState<string | null>(null);
  const [pending, setPending] = useState<PendingAction<T> | null>(null);

  const hasForm =
    (Boolean(create) || Boolean(update)) &&
    (fields.length > 0 || Object.keys(fixed ?? {}).length > 0);

  function startEdit(record: T) {
    if (!update || saving || canEdit?.(record) === false) return;
    const values = initialValues(fields, fixed);
    fields.forEach((field) => {
      const value = (record as Record<string, unknown>)[field.name];
      values[field.name] = value === null || value === undefined ? "" : String(value);
    });
    setEditingId(recordId(record));
    setFormValues(values);
    setFormError("");
  }

  function cancelEdit() {
    setEditingId(null);
    setFormValues(initialValues(fields, fixed));
    setFormError("");
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (saving || (!create && !editingId)) return;
    const validationError = validate(fields, formValues);
    setFormError(validationError);
    if (validationError) return;
    const payload = buildPayload(fields, fixed, formValues);
    const result = editingId && update ? await update(editingId, payload) : await create?.(payload);
    if (result !== false) {
      cancelEdit();
    }
  }

  function openAction(action: ResourceAction<T>, record: T) {
    if (!onAction || saving || action.disabled?.(record)) return;
    const actionFields = action.fields ?? [];
    setPending({
      action,
      record,
      values: initialValues(actionFields),
      validationError: "",
    });
  }

  async function confirmAction() {
    if (!pending || saving) return;
    const actionFields = pending.action.fields ?? [];
    const validationError = validate(actionFields, pending.values);
    setPending({ ...pending, validationError });
    if (validationError) return;
    const values = actionFields.length
      ? buildPayload(actionFields, undefined, pending.values)
      : undefined;
    await onAction?.(pending.action, pending.record, values);
    setPending(null);
  }

  return (
    <section role="region" aria-label={title} className="space-y-3 rounded-lg border p-4">
      <div>
        <h2 className="text-lg font-semibold">{title}</h2>
        {description ? <p className="text-sm text-muted-foreground">{description}</p> : null}
      </div>

      {notice ? (
        <p role="note" className="rounded border border-amber-500 bg-amber-50 p-2 text-sm text-amber-950">
          {notice}
        </p>
      ) : null}

      {hasForm ? (
        <form
          aria-label={`${title}${editingId ? "编辑" : "新增"}表单`}
          className="space-y-2"
          onSubmit={(event) => void handleSubmit(event)}
        >
          <Fields
            fields={fields}
            values={formValues}
            disabled={saving}
            onChange={(name, value) => {
              setFormValues((current) => ({ ...current, [name]: value }));
              setFormError("");
            }}
          />
          {formError ? (
            <p role="alert" className="text-sm text-destructive">
              {formError}
            </p>
          ) : null}
          <div className="flex gap-2">
            <Button type="submit" size="sm" disabled={saving}>
              {saving ? "提交中…" : editingId ? "保存修改" : createLabel ?? `新增${title}`}
            </Button>
            {editingId ? (
              <Button type="button" size="sm" variant="outline" disabled={saving} onClick={cancelEdit}>
                取消编辑
              </Button>
            ) : null}
          </div>
        </form>
      ) : null}

      {loading ? <p role="status">正在加载{title}…</p> : null}

      {!loading && error !== null && error !== undefined ? (
        <p role="alert" className="text-destructive">
          {title}加载失败：{describeApiError(error).description}{" "}
          <Button type="button" size="sm" disabled={saving} onClick={onRetry}>
            重试
          </Button>
        </p>
      ) : null}

      {!loading && error === null && records.length === 0 ? (
        <p className="text-sm text-muted-foreground">{emptyText}</p>
      ) : null}

      {!loading && records.length > 0 ? (
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-sm">
            <thead>
              <tr className="border-b text-left">
                {columns.map((column) => (
                  <th key={column.key} className="p-2 font-medium">
                    {column.header ?? column.title ?? column.key}
                  </th>
                ))}
                {update || (actions.length && onAction) ? <th className="p-2 font-medium">操作</th> : null}
              </tr>
            </thead>
            <tbody>
              {records.map((record, rowIndex) => (
                <tr key={String((record as { id?: string }).id ?? rowIndex)} className="border-b">
                  {columns.map((column) => (
                    <td key={column.key} className="p-2 align-top">
                      {column.render
                        ? column.render(record)
                        : displayValue((record as Record<string, unknown>)[column.key])}
                    </td>
                  ))}
                  {update || (actions.length && onAction) ? (
                    <td className="p-2">
                      <div className="flex flex-wrap gap-1">
                        {update ? (
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            disabled={saving || canEdit?.(record) === false}
                            aria-label={`编辑-${recordId(record)}`}
                            onClick={() => startEdit(record)}
                          >
                            编辑
                          </Button>
                        ) : null}
                        {onAction ? actions.map((action) => (
                          <Button
                            key={action.key}
                            type="button"
                            size="sm"
                            variant={action.destructive ? "default" : "outline"}
                            disabled={saving || action.disabled?.(record) === true}
                            aria-label={`${action.label}-${recordId(record)}`}
                            title={`${action.label}记录`}
                            onClick={() => openAction(action, record)}
                          >
                            {action.label}
                          </Button>
                        )) : null}
                      </div>
                    </td>
                  ) : null}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}

      <ConfirmDialog
        open={pending !== null}
        title={pending?.action.confirmTitle ?? `确认${pending?.action.label ?? "操作"}`}
        description={pending?.action.confirmText ?? `确认对当前记录执行“${pending?.action.label ?? ""}”吗？`}
        confirmText={pending?.action.destructive ? "确认执行" : "确认"}
        tone={pending?.action.destructive ? "danger" : "default"}
        isConfirming={saving}
        onCancel={() => setPending(null)}
        onConfirm={() => void confirmAction()}
      >
        {pending && pending.action.fields?.length ? (
          <div className="space-y-2">
            <Fields
              fields={pending.action.fields}
              values={pending.values}
              disabled={saving}
              onChange={(name, value) =>
                setPending((current) =>
                  current
                    ? {
                        ...current,
                        values: { ...current.values, [name]: value },
                        validationError: "",
                      }
                    : current,
                )
              }
            />
            {pending.validationError ? (
              <p role="alert" className="text-sm text-destructive">
                {pending.validationError}
              </p>
            ) : null}
          </div>
        ) : null}
      </ConfirmDialog>
    </section>
  );
}
