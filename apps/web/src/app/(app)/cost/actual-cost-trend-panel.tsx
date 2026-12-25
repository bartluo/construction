"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { StatusBadge } from "@/components/ui/status-badge";
import {
  describeApiError,
  getActualCostTrend,
  type ActualCostTrend,
  type TrendMonthItem,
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

function width(value: string, max: number): string {
  const amount = Number(value);
  if (!Number.isFinite(amount) || max <= 0 || amount <= 0) return "0%";
  return `${Math.max((amount / max) * 100, 1)}%`;
}

function maxOf(items: TrendMonthItem[], pick: (item: TrendMonthItem) => string): number {
  return items.reduce((acc, item) => {
    const value = Number(pick(item));
    return Number.isFinite(value) && value > acc ? value : acc;
  }, 0);
}

type LoadState =
  | { phase: "idle" }
  | { phase: "loading" }
  | { phase: "ready"; data: ActualCostTrend }
  | { phase: "error"; message: string };

/**
 * 综合实际成本趋势分析（P1-INTEGRATION-026）。
 *
 * 月度金额、累计金额、峰值月份与成本增加提示全部来自后端；前端不累计、不推导成本，
 * 仅用现有 CSS 条展示相对高低，不引入新图表依赖。
 */
export function ActualCostTrendPanel({ projectId }: { projectId: string }) {
  const [state, setState] = useState<LoadState>({ phase: "idle" });
  const [reloadToken, setReloadToken] = useState(0);
  const [startMonth, setStartMonth] = useState("");
  const [endMonth, setEndMonth] = useState("");
  const [applied, setApplied] = useState({ startMonth: "", endMonth: "" });

  useEffect(() => {
    setState({ phase: "idle" });
    setStartMonth("");
    setEndMonth("");
  }, [projectId]);

  useEffect(() => {
    if (!projectId) return;
    let current = true;
    setState({ phase: "loading" });
    getActualCostTrend(projectId, applied)
      .then((result) => {
        if (current) setState({ phase: "ready", data: result.data });
      })
      .catch((cause: unknown) => {
        if (current) setState({ phase: "error", message: describeApiError(cause).description });
      });
    return () => {
      current = false;
    };
  }, [projectId, applied, reloadToken]);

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

  function applyRange(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setApplied({ startMonth: startMonth.trim(), endMonth: endMonth.trim() });
  }

  function resetRange() {
    setStartMonth("");
    setEndMonth("");
    setApplied({ startMonth: "", endMonth: "" });
  }

  const data = state.phase === "ready" ? state.data : null;
  const items = data?.monthly_items ?? [];
  const maxMonthly = maxOf(items, (item) => item.actual_cost);
  const maxCumulative = maxOf(items, (item) => item.cumulative_actual_cost);
  const empty = data !== null && data.active_month_count === 0;

  return (
    <section aria-label="综合实际成本趋势分析" className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="text-lg font-semibold">综合实际成本趋势分析</h2>
        <span className="text-xs text-muted-foreground">
          口径：材料实际成本净额 + 有效人工费；累计金额为查询区间累计，不是项目全生命周期累计。
        </span>
        {data && data.increase_months.length > 0 ? (
          <StatusBadge label={`${data.increase_months.length} 个月成本增加`} tone="warning" />
        ) : null}
        <Button type="button" variant="outline" onClick={refresh}>
          刷新趋势
        </Button>
      </div>
      <form aria-label="趋势月份筛选" className="flex flex-wrap items-end gap-2" onSubmit={applyRange}>
        <label className="text-sm">
          <span className="mr-1 text-muted-foreground">开始月份</span>
          <input
            aria-label="趋势开始月份"
            type="month"
            className="rounded border px-2 py-1"
            value={startMonth}
            onChange={(event) => setStartMonth(event.target.value)}
          />
        </label>
        <label className="text-sm">
          <span className="mr-1 text-muted-foreground">结束月份</span>
          <input
            aria-label="趋势结束月份"
            type="month"
            className="rounded border px-2 py-1"
            value={endMonth}
            onChange={(event) => setEndMonth(event.target.value)}
          />
        </label>
        <Button type="submit" variant="outline">
          应用筛选
        </Button>
        <Button type="button" variant="outline" onClick={resetRange}>
          重置区间
        </Button>
      </form>
      {state.phase === "loading" ? <p className="text-sm text-muted-foreground">加载中…</p> : null}
      {state.phase === "error" ? (
        <div role="alert" className="flex flex-wrap items-center gap-2 text-sm">
          <span>综合实际成本趋势加载失败：{state.message}</span>
          <Button type="button" variant="outline" onClick={refresh}>
            重试
          </Button>
        </div>
      ) : null}
      {data ? (
        <>
          <div className="flex flex-wrap gap-x-6 gap-y-1 text-sm text-muted-foreground">
            <span>
              区间 {data.start_month} ~ {data.end_month}（{data.month_count} 个月，其中{" "}
              {data.active_month_count} 个月有成本）
            </span>
            <span>区间材料合计：{money(data.material_total)}</span>
            <span>区间人工费合计：{money(data.labor_total)}</span>
            <span>
              区间综合实际成本：{money(data.actual_cost_total)}（{data.currency}）
            </span>
            <span>累计：{money(data.cumulative_total)}</span>
            <span>
              峰值月份：{data.peak_month ?? "—"}
              {data.peak_month_amount === null ? "" : `（${money(data.peak_month_amount)}）`}
            </span>
            <span>
              成本增加阈值：{data.growth_threshold_percent}%（相对上一个有成本的月份）
            </span>
          </div>
          {empty ? (
            <p aria-label="趋势空状态" className="text-sm text-muted-foreground">
              查询区间内没有综合实际成本记录。
            </p>
          ) : (
            <>
              <div aria-label="月度成本趋势" className="space-y-2">
                <div className="text-sm font-medium">月度综合实际成本（材料 / 人工费）</div>
                {items.map((item) => (
                  <div
                    key={item.month}
                    aria-label={`月度趋势-${item.month}`}
                    className="space-y-1"
                  >
                    <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                      <span className="w-16 font-medium text-foreground">{item.month}</span>
                      <span>材料 {money(item.material_cost)}</span>
                      <span>人工费 {money(item.labor_cost)}</span>
                      <span className="font-medium text-foreground">
                        合计 {money(item.actual_cost)}
                      </span>
                      <span>
                        记录 材料 {item.material_record_count} / 人工费 {item.labor_record_count}
                      </span>
                      {item.material_reversal_amount !== "0.00" ? (
                        <span>当月冲正 -{money(item.material_reversal_amount)}</span>
                      ) : null}
                    </div>
                    <div className="flex h-2 overflow-hidden rounded bg-muted">
                      <div
                        className="bg-primary"
                        style={{ width: width(item.material_cost, maxMonthly) }}
                        title={`材料 ${money(item.material_cost)}`}
                      />
                      <div
                        className="bg-amber-500"
                        style={{ width: width(item.labor_cost, maxMonthly) }}
                        title={`人工费 ${money(item.labor_cost)}`}
                      />
                    </div>
                  </div>
                ))}
              </div>
              <div aria-label="累计成本趋势" className="space-y-2">
                <div className="text-sm font-medium">累计综合实际成本（自查询开始月份）</div>
                {items.map((item) => (
                  <div key={item.month} className="flex items-center gap-2 text-xs">
                    <span className="w-16 text-muted-foreground">{item.month}</span>
                    <div className="h-2 flex-1 rounded bg-muted">
                      <div
                        className="h-2 rounded bg-emerald-600"
                        style={{ width: width(item.cumulative_actual_cost, maxCumulative) }}
                      />
                    </div>
                    <span className="w-28 text-right">{money(item.cumulative_actual_cost)}</span>
                  </div>
                ))}
              </div>
            </>
          )}
          {data.increase_months.length > 0 ? (
            <ul aria-label="成本增加提示" className="space-y-2">
              {items
                .filter((item) => item.month_increase)
                .map((item) => (
                  <li
                    key={item.month}
                    aria-label={`成本增加提示-${item.month}`}
                    className="rounded-lg border border-amber-500 p-3 text-sm"
                  >
                    <div className="flex flex-wrap items-center gap-2">
                      <StatusBadge label="成本增加" tone="warning" />
                      <span className="font-medium">{item.month}</span>
                      <span className="text-xs text-muted-foreground">
                        本月 {money(item.actual_cost)} · 上月（{item.previous_active_month}）
                        {money(item.previous_month_amount)} · 增加 {money(item.increase_amount)} ·
                        增幅 {percent(item.increase_percent)}
                      </span>
                    </div>
                    <div className="mt-1">{item.increase_note}</div>
                  </li>
                ))}
            </ul>
          ) : null}
          <div aria-label="趋势日期口径" className="space-y-1 text-xs text-muted-foreground">
            <div>日期口径：{data.date_semantics}</div>
            {data.date_issue_count > 0 ? (
              <div aria-label="趋势日期缺失提示">
                日期缺失或无法解析 {data.date_issue_count} 条（金额 {money(data.date_issue_amount)}），
                未计入任何月份：
                {data.date_issues
                  .map((issue) => ` ${issue.reason} ${issue.count} 条 / ${money(issue.amount)}`)
                  .join("；")}
              </div>
            ) : null}
            {data.excluded_source_changed_labor_count > 0 ? (
              <div>
                来源已变更人工费 {data.excluded_source_changed_labor_count} 条（
                {money(data.excluded_source_changed_labor_amount)}）未计入趋势。
              </div>
            ) : null}
            <div>
              区间外已存在成本：材料 {money(data.outside_range_material_cost)} / 人工费{" "}
              {money(data.outside_range_labor_cost)}（未计入本区间累计）。
            </div>
            <div aria-label="趋势计算规则">{data.trend_rule}</div>
            <div>{data.boundary}</div>
          </div>
        </>
      ) : null}
    </section>
  );
}
