/** 采购工作区各区域共享的类型与展示组件。 */

import type { ReactNode } from "react";

import type { StatusTone } from "@/components/ui/status-badge";

/** 统一动作执行器：成功返回 true，失败由外层展示错误。 */
export type RunAction = (action: () => Promise<unknown>, message?: string) => Promise<boolean>;

export interface SectionProps {
  projectId: string;
  loading: boolean;
  saving: boolean;
  run: RunAction;
  onRetry: () => void;
}

export interface StatItem {
  label: string;
  value: string;
  hint?: string;
}

export function StatCard({ label, value, hint }: StatItem) {
  return (
    <div className="rounded-lg border p-3">
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className="text-xl font-semibold">{value}</div>
      {hint ? <div className="text-xs text-muted-foreground">{hint}</div> : null}
    </div>
  );
}

export interface BadgeLike {
  tone: StatusTone;
  label: string;
}

/** 把「状态 → 标签 / 色调」映射包装为展示对象，避免各处重复取值。 */
export function badge(
  toneMap: Record<string, StatusTone>,
  labelMap: Record<string, string>,
  key: string,
): BadgeLike {
  return { tone: toneMap[key] ?? "neutral", label: labelMap[key] ?? key };
}

export function DetailRow({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex gap-2 text-sm">
      <span className="min-w-24 text-muted-foreground">{label}</span>
      <span className="break-all">{children}</span>
    </div>
  );
}
