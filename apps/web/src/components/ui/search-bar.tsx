"use client";

import { useId } from "react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export interface SearchBarProps {
  value: string;
  onChange: (value: string) => void;
  onSubmit?: (value: string) => void;
  label?: string;
  placeholder?: string;
  disabled?: boolean;
  className?: string;
}

export function SearchBar({
  value,
  onChange,
  onSubmit,
  label = "搜索",
  placeholder = "输入关键词",
  disabled = false,
  className,
}: SearchBarProps) {
  const inputId = useId();

  return (
    <form
      role="search"
      className={cn("flex w-full flex-col gap-2 sm:flex-row sm:items-center", className)}
      onSubmit={(event) => {
        event.preventDefault();
        onSubmit?.(value);
      }}
    >
      <label htmlFor={inputId} className="sr-only">
        {label}
      </label>
      <div className="flex flex-1 items-center gap-2">
        <input
          id={inputId}
          type="search"
          value={value}
          disabled={disabled}
          placeholder={placeholder}
          onChange={(event) => onChange(event.target.value)}
          className="h-10 w-full rounded-md border border-border bg-background px-3 text-sm outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-50"
        />
        {value ? (
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => onChange("")}
            aria-label="清空搜索"
          >
            清空
          </Button>
        ) : null}
      </div>
      <Button type="submit" size="sm" disabled={disabled}>
        搜索
      </Button>
    </form>
  );
}
