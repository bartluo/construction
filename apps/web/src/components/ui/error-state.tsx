import type { ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export interface ErrorStateProps {
  title?: string;
  description?: string;
  requestId?: string;
  onRetry?: () => void;
  retryLabel?: string;
  action?: ReactNode;
  className?: string;
}

export function ErrorState({
  title = "加载失败",
  description,
  requestId,
  onRetry,
  retryLabel = "重试",
  action,
  className,
}: ErrorStateProps) {
  return (
    <div
      role="alert"
      data-testid="error-state"
      className={cn(
        "space-y-2 rounded-lg border border-dashed border-red-200 bg-red-50/40 px-6 py-8 text-center",
        className,
      )}
    >
      <p className="text-sm font-medium text-red-900">{title}</p>
      {description ? (
        <p className="text-sm text-muted-foreground">{description}</p>
      ) : null}
      {requestId ? (
        <p className="text-xs text-muted-foreground">请求 ID：{requestId}</p>
      ) : null}
      {action ?? (onRetry ? (
        <Button type="button" variant="outline" size="sm" onClick={onRetry}>
          {retryLabel}
        </Button>
      ) : null)}
    </div>
  );
}
