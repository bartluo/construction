"use client";

import { useCallback, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { StatusBadge } from "@/components/ui/status-badge";
import {
  describeApiError,
  getActualCostAlerts,
  type ActualCostAlert,
  type ActualCostAlertReport,
} from "@/lib/api-client";

function money(value: string | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  const amount = Number(value);
  if (!Number.isFinite(amount)) return value;
  return amount.toLocaleString("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function percent(value: string | null): string {
  if (value === null) return "—";
  const rate = Number(value);
  if (!Number.isFinite(rate)) return value;
  return `${rate.toFixed(2)}%`;
}

type LoadState =
  | { phase: "idle" }
  | { phase: "loading" }
  | { phase: "ready"; data: ActualCostAlertReport }
  | { phase: "error"; message: string };

const TONE: Record<ActualCostAlert["level"], "warning" | "danger" | "neutral"> = {
  danger: "danger",
  warning: "warning",
  info: "neutral",
};

const LEVEL_LABEL: Record<ActualCostAlert["level"], string> = {
  danger: "超预算",
  warning: "需关注",
  info: "说明",
};

const STYLE: Record<ActualCostAlert["level"], string> = {
  danger: "rounded-lg border border-destructive p-3 text-sm",
  warning: "rounded-lg border border-amber-500 p-3 text-sm",
  info: "rounded-lg border p-3 text-sm text-muted-foreground",
};

/**
 * 综合实际成本预警（P1-INTEGRATION-025）。
 *
 * 与原有“成本预警”（已确认成本支出与预算、科目预算、合同口径）是两套独立指标：
 * 本面板只展示综合实际成本口径（材料净额 + 有效人工费）与项目预算的比较，以及 WBS 未分配
 * 成本、来源已变更人工费。执行率与阈值判定全部由后端返回，前端不计算、不累计。
 */
export function ActualCostAlertPanel({ projectId }: { projectId: string }) {
  const [state, setState] = useState<LoadState>({ phase: "idle" });
  const [reloadToken, setReloadToken] = useState(0);

  useEffect(() => {
    setState({ phase: "idle" });
  }, [projectId]);

  useEffect(() => {
    if (!projectId) return;
    let current = true;
    setState({ phase: "loading" });
    getActualCostAlerts(projectId)
      .then((result) => {
        if (current) setState({ phase: "ready", data: result.data });
      })
      .catch((cause: unknown) => {
        if (current) setState({ phase: "error", message: describeApiError(cause).description });
      });
    return () => {
      current = false;
    };
  }, [projectId, reloadToken]);

  const refresh = useCallback(() => setReloadToken((value) => value + 1), []);

  useEffect(() => {
    function onChanged(event: Event) {
      const payload = (event as CustomEvent<{ projectId?: string }>).detail;
      if (payload?.projectId === projectId) refresh();
    }
    const events = [
      "budgets-updated",
      "material-cost-allocations-updated",
      "labor-cost-allocations-updated",
    ];
    for (const name of events) window.addEventListener(name, onChanged);
    return () => {
      for (const name of events) window.removeEventListener(name, onChanged);
    };
  }, [projectId, refresh]);

  const data = state.phase === "ready" ? state.data : null;

  return (
    <section aria-label="综合实际成本预警" className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="text-lg font-semibold">综合实际成本预警</h2>
        <span className="text-xs text-muted-foreground">
          口径：材料实际成本净额 + 有效人工费；与下方“成本预警”（已确认成本支出口径）分开展示，不互相替代。
        </span>
        {data && data.highest_level ? (
          <StatusBadge label={LEVEL_LABEL[data.highest_level]} tone={TONE[data.highest_level]} />
        ) : null}
        {data && !data.highest_level ? (
          <StatusBadge label="无预警" tone="success" />
        ) : null}
        <Button type="button" variant="outline" onClick={refresh}>
          刷新预警
        </Button>
      </div>
      {state.phase === "loading" ? <p className="text-sm text-muted-foreground">加载中…</p> : null}
      {state.phase === "error" ? (
        <div role="alert" className="flex flex-wrap items-center gap-2 text-sm">
          <span>综合实际成本预警加载失败：{state.message}</span>
          <Button type="button" variant="outline" onClick={refresh}>
            重试
          </Button>
        </div>
      ) : null}
      {data ? (
        <>
          <div className="flex flex-wrap gap-x-6 gap-y-1 text-sm text-muted-foreground">
            <span>
              综合实际成本（{data.currency}）：{money(data.actual_cost_total)}
            </span>
            <span>
              材料 {money(data.material_actual_cost)} · 人工费 {money(data.labor_actual_cost)} ·
              专业分包费 {money(data.subcontract_actual_cost)}
            </span>
            <span>预算总额：{money(data.budget_total)}</span>
            <span>预算执行率：{percent(data.execution_rate)}</span>
            <span>
              预警阈值：达到 {data.near_limit_percent}% 提示接近预算，超过 {data.over_limit_percent}
              % 标记超预算
            </span>
          </div>
          {data.budget_status_breakdown.length > 0 ? (
            <p aria-label="预算状态组成" className="text-xs text-muted-foreground">
              预算状态组成：
              {data.budget_status_breakdown
                .map((item) => `${item.status_label} ${item.count} 份 / ${money(item.amount)}`)
                .join("；")}
              （预算总额含全部登记状态，草稿预算尚未批准）
            </p>
          ) : null}
          {!data.comparable ? (
            <p
              aria-label="不可计算原因"
              className="rounded-lg border border-dashed p-3 text-sm text-muted-foreground"
            >
              {data.not_comparable_reason}，无法计算综合实际成本预算执行率，因此不产生接近预算或超预算预警。
            </p>
          ) : null}
          {data.alerts.length === 0 ? (
            <p aria-label="综合实际成本预警空状态" className="text-sm text-muted-foreground">
              当前项目没有综合实际成本预警。
            </p>
          ) : (
            <ul className="space-y-2">
              {data.alerts.map((alert) => (
                <li
                  key={alert.kind}
                  aria-label={`综合实际成本预警-${alert.kind}`}
                  className={STYLE[alert.level]}
                >
                  <div className="flex flex-wrap items-center gap-2">
                    <StatusBadge label={LEVEL_LABEL[alert.level]} tone={TONE[alert.level]} />
                    <span className="font-medium">{alert.title}</span>
                    {alert.amount !== null ? (
                      <span className="text-xs text-muted-foreground">
                        金额 {money(alert.amount)}
                        {alert.count !== null ? ` · ${alert.count} 条` : ""}
                      </span>
                    ) : null}
                  </div>
                  <div className="mt-1">{alert.message}</div>
                  <div className="mt-1 text-xs text-muted-foreground">来源：{alert.source}</div>
                </li>
              ))}
            </ul>
          )}
          <p aria-label="综合实际成本预警规则" className="text-xs text-muted-foreground">
            {data.rule}
          </p>
          <p className="text-xs text-muted-foreground">{data.boundary}</p>
        </>
      ) : null}
    </section>
  );
}
