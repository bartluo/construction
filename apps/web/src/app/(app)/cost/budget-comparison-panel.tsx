"use client";

import { useCallback, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { StatusBadge } from "@/components/ui/status-badge";
import { describeApiError, getBudgetComparison, type BudgetComparison } from "@/lib/api-client";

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
  | { phase: "ready"; data: BudgetComparison }
  | { phase: "error"; message: string };

const TONE: Record<BudgetComparison["budget_status"], "success" | "warning" | "danger" | "neutral"> = {
  under_budget: "success",
  on_budget: "success",
  over_budget: "danger",
  no_budget: "neutral",
  zero_budget: "warning",
};

/**
 * 项目预算执行对比（P1-INTEGRATION-024）。
 *
 * 预算总额与实际成本金额全部来自后端：预算复用成本模块项目汇总口径，实际成本复用 023
 * 综合实际成本树。前端不累计、不推导任何成本；预算为零、未编制或币种不一致时不显示执行率。
 */
export function BudgetComparisonPanel({ projectId }: { projectId: string }) {
  const [state, setState] = useState<LoadState>({ phase: "idle" });
  const [reloadToken, setReloadToken] = useState(0);

  useEffect(() => {
    setState({ phase: "idle" });
  }, [projectId]);

  useEffect(() => {
    if (!projectId) return;
    let current = true;
    setState({ phase: "loading" });
    getBudgetComparison(projectId)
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
    <section aria-label="项目预算执行对比" className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="text-lg font-semibold">项目预算执行对比（预算 vs 综合实际成本）</h2>
        {data ? (
          <StatusBadge
            label={
              data.budget_currency_mismatch
                ? "预算币种不一致，无法计算执行率"
                : data.budget_status_label
            }
            tone={data.budget_currency_mismatch ? "danger" : TONE[data.budget_status]}
          />
        ) : null}
        <Button type="button" variant="outline" onClick={refresh}>
          刷新对比
        </Button>
      </div>
      {state.phase === "loading" ? <p className="text-sm text-muted-foreground">加载中…</p> : null}
      {state.phase === "error" ? (
        <div role="alert" className="flex flex-wrap items-center gap-2 text-sm">
          <span>预算执行对比加载失败：{state.message}</span>
          <Button type="button" variant="outline" onClick={refresh}>
            重试
          </Button>
        </div>
      ) : null}
      {state.phase === "ready" && !data ? (
        <p className="text-sm text-muted-foreground">暂无预算执行数据</p>
      ) : null}
      {data ? (
        <>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-lg border p-3">
              <div className="text-xs text-muted-foreground">预算总额（{data.currency}）</div>
              <div className="text-xl font-semibold">{money(data.budget_total)}</div>
              <div className="text-xs text-muted-foreground">预算 {data.budget_count} 份</div>
            </div>
            <div className="rounded-lg border p-3">
              <div className="text-xs text-muted-foreground">综合实际成本</div>
              <div className="text-xl font-semibold">{money(data.actual_cost_total)}</div>
              <div className="text-xs text-muted-foreground">
                材料 {money(data.material_actual_cost)} · 人工费 {money(data.labor_actual_cost)} ·
                专业分包费 {money(data.subcontract_actual_cost)}
              </div>
            </div>
            <div className="rounded-lg border p-3">
              <div className="text-xs text-muted-foreground">预算剩余</div>
              <div className="text-xl font-semibold">
                {data.budget_status === "no_budget" || data.budget_status === "zero_budget"
                  ? "未编制预算"
                  : money(data.remaining_budget)}
              </div>
            </div>
            <div className="rounded-lg border p-3">
              <div className="text-xs text-muted-foreground">预算执行率</div>
              <div className="text-xl font-semibold">{percent(data.execution_rate)}</div>
              <div className="text-xs text-muted-foreground">
                {data.execution_rate === null
                  ? "预算未编制或为零，不计算执行率"
                  : "实际成本 / 预算总额"}
              </div>
            </div>
          </div>
          {data.budget_status === "over_budget" ? (
            <p aria-label="超预算提示" className="rounded-lg border border-destructive p-3 text-sm">
              已超预算 {money(data.over_budget_amount)}，请复核材料实际消耗、人工费分摊与已确认专业分包费支出。
            </p>
          ) : null}
          {data.budget_currency_mismatch ? (
            <p aria-label="币种不一致提示" className="rounded-lg border border-destructive p-3 text-sm">
              项目预算存在多种币种（{data.budget_currencies.join(" / ")}），系统不做汇率换算，
              无法计算预算执行率；实际成本仍按原币种口径展示。
            </p>
          ) : null}
          <p aria-label="预算对比口径说明" className="text-xs text-muted-foreground">
            {data.comparison_rule}
          </p>
          <p className="text-xs text-muted-foreground">{data.boundary}</p>
        </>
      ) : null}
    </section>
  );
}
