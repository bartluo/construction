"use client";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export interface FilterOption {
  value: string;
  label: string;
}

export interface FilterField {
  id: string;
  label: string;
  type?: "text" | "select";
  placeholder?: string;
  options?: readonly FilterOption[];
}

export type FilterValues = Record<string, string>;

export interface FilterPanelProps {
  fields: readonly FilterField[];
  values: FilterValues;
  onChange: (values: FilterValues) => void;
  onApply?: (values: FilterValues) => void;
  onReset?: () => void;
  className?: string;
}

/**
 * 通用筛选面板：受控状态 + 应用/重置；不内置具体业务筛选条件。
 */
export function FilterPanel({
  fields,
  values,
  onChange,
  onApply,
  onReset,
  className,
}: FilterPanelProps) {
  const activeCount = fields.filter((field) => (values[field.id] ?? "") !== "").length;

  const update = (id: string, value: string) => {
    onChange({ ...values, [id]: value });
  };

  return (
    <section
      aria-label="筛选条件"
      className={cn("rounded-lg border bg-muted/20 p-4", className)}
    >
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {fields.map((field) => (
          <div key={field.id} className="space-y-1">
            <label htmlFor={`filter-${field.id}`} className="text-xs font-medium text-muted-foreground">
              {field.label}
            </label>
            {field.type === "select" ? (
              <select
                id={`filter-${field.id}`}
                value={values[field.id] ?? ""}
                onChange={(event) => update(field.id, event.target.value)}
                className="h-10 w-full rounded-md border border-border bg-background px-3 text-sm outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                <option value="">{field.placeholder ?? "全部"}</option>
                {(field.options ?? []).map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            ) : (
              <input
                id={`filter-${field.id}`}
                type="text"
                value={values[field.id] ?? ""}
                placeholder={field.placeholder}
                onChange={(event) => update(field.id, event.target.value)}
                className="h-10 w-full rounded-md border border-border bg-background px-3 text-sm outline-none focus-visible:ring-2 focus-visible:ring-primary"
              />
            )}
          </div>
        ))}
      </div>

      <div className="mt-3 flex items-center justify-between gap-2">
        <span className="text-xs text-muted-foreground">已启用筛选：{activeCount}</span>
        <div className="flex items-center gap-2">
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => {
              onChange({});
              onReset?.();
            }}
          >
            重置
          </Button>
          <Button type="button" size="sm" onClick={() => onApply?.(values)}>
            应用筛选
          </Button>
        </div>
      </div>
    </section>
  );
}
