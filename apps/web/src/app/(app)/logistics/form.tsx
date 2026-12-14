/** 后勤工作区表单、分页与筛选工具。 */

import { Button } from "@/components/ui/button";
import { FormField, formFieldInputClassName } from "@/components/ui/form-field";

export function TextField({
  label,
  value,
  onChange,
  type = "text",
  required = false,
  placeholder,
  hint,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  type?: string;
  required?: boolean;
  placeholder?: string;
  hint?: string;
}) {
  const id = `field-${label}`;
  return (
    <FormField id={id} label={label} required={required} hint={hint}>
      <input
        id={id}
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

export function TextareaField({
  label,
  value,
  onChange,
  required = false,
  placeholder,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  required?: boolean;
  placeholder?: string;
}) {
  const id = `field-${label}`;
  return (
    <FormField id={id} label={label} required={required} className="sm:col-span-2">
      <textarea
        id={id}
        value={value}
        required={required}
        placeholder={placeholder}
        rows={3}
        className={`${formFieldInputClassName} h-auto py-2`}
        onChange={(event) => onChange(event.target.value)}
      />
    </FormField>
  );
}

export function SelectField({
  label,
  value,
  options,
  onChange,
  required = false,
  placeholder,
}: {
  label: string;
  value: string;
  options: Array<{ value: string; label: string }>;
  onChange: (value: string) => void;
  required?: boolean;
  placeholder?: string;
}) {
  const id = `field-${label}`;
  return (
    <FormField id={id} label={label} required={required}>
      <select
        id={id}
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

export function FormError({ message }: { message: string }) {
  if (!message) return null;
  return (
    <p role="alert" className="text-sm text-red-600 sm:col-span-2">
      {message}
    </p>
  );
}

export function TableFilters({
  children,
  onSearch,
  onReset,
}: {
  children: React.ReactNode;
  onSearch: () => void;
  onReset: () => void;
}) {
  return (
    <div className="flex flex-wrap items-end gap-2 rounded-lg border bg-muted/20 p-3">
      {children}
      <Button type="button" size="sm" onClick={onSearch}>
        查询
      </Button>
      <Button type="button" size="sm" variant="outline" onClick={onReset}>
        重置
      </Button>
    </div>
  );
}

export function Pagination({
  total,
  page,
  pageSize,
  onPageChange,
}: {
  total: number;
  page: number;
  pageSize: number;
  onPageChange: (page: number) => void;
}) {
  const pageCount = Math.max(1, Math.ceil(total / pageSize));
  return (
    <div className="flex items-center justify-between text-sm text-muted-foreground">
      <span data-testid="pagination-info">
        共 {total} 条 · 第 {Math.min(page, pageCount)} / {pageCount} 页
      </span>
      <div className="flex gap-2">
        <Button
          type="button"
          variant="outline"
          size="sm"
          aria-label="上一页"
          disabled={page <= 1}
          onClick={() => onPageChange(page - 1)}
        >
          上一页
        </Button>
        <Button
          type="button"
          variant="outline"
          size="sm"
          aria-label="下一页"
          disabled={page >= pageCount}
          onClick={() => onPageChange(page + 1)}
        >
          下一页
        </Button>
      </div>
    </div>
  );
}

export function pageRows<T>(rows: T[], page: number, pageSize: number): T[] {
  const start = (page - 1) * pageSize;
  return rows.slice(start, start + pageSize);
}
