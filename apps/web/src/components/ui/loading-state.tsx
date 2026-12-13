import { cn } from "@/lib/utils";

export interface LoadingStateProps {
  label?: string;
  className?: string;
}

export function LoadingState({ label = "加载中…", className }: LoadingStateProps) {
  return (
    <div
      role="status"
      aria-live="polite"
      className={cn(
        "flex items-center justify-center gap-3 rounded-lg border border-dashed py-12 text-sm text-muted-foreground",
        className,
      )}
    >
      <span
        aria-hidden
        className="h-4 w-4 animate-spin rounded-full border-2 border-muted-foreground/30 border-t-primary"
      />
      {label}
    </div>
  );
}
