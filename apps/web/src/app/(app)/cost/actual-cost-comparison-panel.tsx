"use client";

import { Fragment, useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { StatusBadge } from "@/components/ui/status-badge";
import { ActualCostMonthDetail } from "./actual-cost-month-detail";
import {
  describeApiError,
  getActualCostTrend,
  type ActualCostMonthlyDetails,
  type ActualCostTrend,
  type TrendMonthItem,
} from "@/lib/api-client";

const MONTH_PATTERN = /^\d{4}-(0[1-9]|1[0-2])$/;

const EVENT_NAMES = [
  "budgets-updated",
  "material-cost-allocations-updated",
  "labor-cost-allocations-updated",
];

type MetricKey = "material" | "labor" | "actual";

const METRICS: { key: MetricKey; label: string; barClass: string }[] = [
  { key: "material", label: "材料实际成本", barClass: "bg-primary" },
  { key: "labor", label: "有效人工费", barClass: "bg-amber-500" },
  { key: "actual", label: "综合实际成本", barClass: "bg-slate-500" },
];

type Range = { start: string; end: string };

type LoadState =
  | { phase: "idle" }
  | { phase: "loading"; range: Range }
  | {
      phase: "ready";
      range: Range;
      /** 发起请求时的项目：项目切换后的首次渲染不会继续展示旧项目结果。 */
      projectId: string;
      trend: ActualCostTrend;
    }
  | { phase: "error"; range: Range; message: string };

interface ComparisonRow {
  month: string;
  item: TrendMonthItem;
  material: number;
  labor: number;
  actual: number;
  /** 与上一个自然月相比的金额变化；首月为 null */
  actualChange: string | null;
  /** 与上一个自然月相比的变化率；首月或上月为零时为 null */
  actualChangePercent: string | null;
  previousMonth: string | null;
}

function toNumber(value: string | null | undefined): number | null {
  if (value === null || value === undefined || value === "") return null;
  const amount = Number(value);
  return Number.isFinite(amount) ? amount : null;
}

function money(value: string | null | undefined): string {
  const amount = toNumber(value);
  if (amount === null) return "—";
  return amount.toLocaleString("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function signedMoney(value: string | null): string {
  const amount = toNumber(value);
  if (amount === null) return "—";
  if (amount === 0) return "0.00";
  const abs = Math.abs(amount).toLocaleString("zh-CN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  return `${amount > 0 ? "+" : "-"}${abs}`;
}

/** 相邻两个后端金额的展示性差值；任一缺失返回 null。 */
function diffAmount(current: string | null, previous: string | null): string | null {
  const now = toNumber(current);
  const before = toNumber(previous);
  if (now === null || before === null) return null;
  const diff = now - before;
  return Number.isFinite(diff) ? diff.toFixed(2) : null;
}

/** 环比变化率；上月为零或不可解析返回 null，由界面显示“不可计算”，绝不产生 Infinity/NaN。 */
function diffPercent(current: string | null, previous: string | null): string | null {
  const now = toNumber(current);
  const before = toNumber(previous);
  if (now === null || before === null || before === 0) return null;
  const percent = (now / before - 1) * 100;
  return Number.isFinite(percent) ? percent.toFixed(2) : null;
}

function percentText(value: string | null, previousMonth: string | null): string {
  if (previousMonth === null) return "无上月对比";
  if (value === null) return "不可计算（上月为零）";
  const rate = toNumber(value);
  if (rate === null) return "不可计算";
  return `${rate > 0 ? "+" : ""}${rate.toFixed(2)}%`;
}

function barWidth(value: string, max: number): string {
  const amount = toNumber(value);
  if (amount === null || max <= 0 || amount <= 0) return "0%";
  return `${Math.max((amount / max) * 100, 1)}%`;
}

function maxOf(rows: ComparisonRow[], key: MetricKey): number {
  return rows.reduce((acc, row) => {
    const value = toNumber(row.item[key === "material" ? "material_cost" : key === "labor" ? "labor_cost" : "actual_cost"]);
    return value !== null && value > acc ? value : acc;
  }, 0);
}

function metricCost(item: TrendMonthItem, key: MetricKey): string {
  if (key === "material") return item.material_cost;
  if (key === "labor") return item.labor_cost;
  return item.actual_cost;
}

function previousMonthOf(month: string): string {
  const [year, value] = month.split("-").map(Number);
  const date = new Date(year, value - 2, 1);
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}`;
}

function buildRows(items: TrendMonthItem[]): ComparisonRow[] {
  return items.map((item, index) => {
    const previous = index > 0 ? items[index - 1] : null;
    return {
      month: item.month,
      item,
      material: toNumber(item.material_cost) ?? 0,
      labor: toNumber(item.labor_cost) ?? 0,
      actual: toNumber(item.actual_cost) ?? 0,
      actualChange: previous ? diffAmount(item.actual_cost, previous.actual_cost) : null,
      actualChangePercent: previous ? diffPercent(item.actual_cost, previous.actual_cost) : null,
      previousMonth: previous?.month ?? null,
    };
  });
}

function contributionLabel(change: number | null): string {
  if (change === null) return "不可比较";
  if (change > 0) return "增加";
  if (change < 0) return "减少";
  return "无变化";
}

type MonthStatus = "no_cost" | "unknown" | "zero_amount_with_records";

/**
 * 空月份状态只由 027 明细接口结果判定，不依赖综合成本金额：
 * - 明细缺失（接口失败或未返回）→ unknown，不得显示为无成本；
 * - 明细成功且材料、有效人工费记录数均为 0 → no_cost；
 * - 明细成功但仍有记录（即使金额为 0）→ zero_amount_with_records。
 */
function monthStatusOf(detail: ActualCostMonthlyDetails | null): MonthStatus {
  if (detail === null) return "unknown";
  if (detail.material_record_count === 0 && detail.labor_record_count === 0) return "no_cost";
  return "zero_amount_with_records";
}

const MONTH_STATUS_TEXT: Record<MonthStatus, string> = {
  no_cost: "明细接口返回该月 0 条材料与人工费记录，确实无有效成本记录",
  unknown: "明细接口未返回数据，不能判定为无成本",
  zero_amount_with_records:
    "明细接口返回该月仍有材料或人工费记录，金额为 0 不代表没有记录，不能判定为无成本",
};

const MONTH_STATUS_BADGE: Record<MonthStatus, string> = {
  no_cost: "无有效成本记录",
  unknown: "无法确认",
  zero_amount_with_records: "无法确认（仍有记录）",
};

/**
 * 明细缓存：明细只按需加载，按“项目|月份”缓存，收起再展开不重复请求。
 *
 * 每一轮分析持有独立的缓存实例（generation 递增）：重新生成分析、刷新、成本事件刷新与项目切换时
 * 切换到新的 Map，旧请求即使迟到也只能写入旧实例，不会污染当前分析周期。
 */
type DetailStore = {
  generation: number;
  cache: Map<string, ActualCostMonthlyDetails>;
};

function createDetailStore(generation: number): DetailStore {
  return { generation, cache: new Map<string, ActualCostMonthlyDetails>() };
}

/**
 * 月度成本对比分析（P1-INTEGRATION-029）。
 *
 * 月度金额全部来自 026 `/actual-costs/trend`；环比金额与变化率只对相邻两个月的后端金额做展示性相减，
 * 上月为零时显示“不可计算”。月份明细按需穿透：仅在该月首次展开时调用 027
 * `/actual-costs/monthly-details`，用于区分
 * “确实无成本记录”与“明细加载失败”，并披露冲正、来源已变更人工费、未分配 WBS 与日期异常。
 */
export function ActualCostComparisonPanel({ projectId }: { projectId: string }) {
  const [startMonth, setStartMonth] = useState("");
  const [endMonth, setEndMonth] = useState("");
  const [state, setState] = useState<LoadState>({ phase: "idle" });
  const [request, setRequest] = useState<{ range: Range; projectId: string; token: number } | null>(null);
  const [rangeError, setRangeError] = useState<string | null>(null);
  const [expandedMonths, setExpandedMonths] = useState<string[]>([]);
  // 明细缓存由面板持有：每一轮分析使用独立实例，旧周期在途请求无法写入新周期缓存。
  const [detailStore, setDetailStore] = useState<DetailStore>(() => createDetailStore(0));
  // 已加载明细的版本号：仅用于让空月份状态随明细加载刷新，不会触发任何明细请求。
  const [detailVersion, setDetailVersion] = useState(0);
  const onDetailLoaded = useCallback(() => setDetailVersion((value) => value + 1), []);
  /** 切换到新一轮分析的明细缓存实例，丢弃上一轮所有在途请求的写入目标。 */
  const resetDetailStore = useCallback(() => {
    setDetailStore((current) => createDetailStore(current.generation + 1));
  }, []);

  useEffect(() => {
    setState({ phase: "idle" });
    setRequest(null);
    setStartMonth("");
    setEndMonth("");
    setRangeError(null);
    setExpandedMonths([]);
    resetDetailStore();
  }, [projectId, resetDetailStore]);

  useEffect(() => {
    if (!request || !projectId) return;
    // 请求绑定发起时的项目：项目切换后旧请求结果直接丢弃，不残留上一个项目的数据。
    if (request.projectId !== projectId) return;
    const { range } = request;
    let current = true;
    setState({ phase: "loading", range });
    getActualCostTrend(projectId, { startMonth: range.start, endMonth: range.end })
      .then((result) => {
        if (!current) return;
        // 只加载趋势；月份明细仅在对应月份首次展开时按需请求。
        setState({ phase: "ready", range, projectId, trend: result.data });
      })
      .catch((cause: unknown) => {
        if (!current) return;
        setState({ phase: "error", range, message: describeApiError(cause).description });
      });
    return () => {
      current = false;
    };
  }, [projectId, request]);

  const submitRange = useCallback(
    (range: Range) => {
      setRangeError(null);
      // 重新生成分析：切换到新的明细缓存实例并清空展开状态，上一轮在途请求不会写入本轮。
      setExpandedMonths([]);
      resetDetailStore();
      setRequest((value) => ({ range, projectId, token: (value?.token ?? 0) + 1 }));
    },
    [projectId, resetDetailStore],
  );

  const generate = useCallback(() => {
    if (!projectId) return;
    const start = startMonth.trim();
    const end = endMonth.trim();
    if (!MONTH_PATTERN.test(start) || !MONTH_PATTERN.test(end)) {
      setRangeError("请选择开始月份和结束月份（YYYY-MM）");
      return;
    }
    if (start > end) {
      setRangeError(`开始月份（${start}）不能晚于结束月份（${end}）`);
      return;
    }
    submitRange({ start, end });
  }, [projectId, startMonth, endMonth, submitRange]);

  /** 刷新沿用已应用的查询区间，不受输入框中尚未提交的修改影响。 */
  const refresh = useCallback(() => {
    if (state.phase === "loading" || state.phase === "idle") return;
    submitRange(state.range);
  }, [state, submitRange]);

  useEffect(() => {
    function onChanged(event: Event) {
      const payload = (event as CustomEvent<{ projectId?: string }>).detail;
      if (payload?.projectId !== projectId) return;
      if (state.phase !== "ready" && state.phase !== "error") return;
      submitRange(state.range);
    }
    for (const name of EVENT_NAMES) window.addEventListener(name, onChanged);
    return () => {
      for (const name of EVENT_NAMES) window.removeEventListener(name, onChanged);
    };
  }, [projectId, state, submitRange]);

  const data =
    state.phase === "ready" && state.projectId === projectId ? state.trend : null;
  const appliedRange = state.phase === "idle" ? null : state.range;
  const rows = data ? buildRows(data.monthly_items) : [];
  // 明细只按需加载：未展开或未加载完成的月份没有缓存，状态只能是“无法确认”。
  // detailVersion 在明细加载成功后递增，快照随之重建，空月份状态读取的始终是当前周期缓存。
  const detailSnapshot = useMemo(
    () => ({ version: detailVersion, cache: detailStore.cache }),
    [detailVersion, detailStore],
  );
  function monthStatus(month: string): MonthStatus {
    return monthStatusOf(detailSnapshot.cache.get(`${projectId}|${month}`) ?? null);
  }
  const empty = data !== null && data.active_month_count === 0;
  const rangeChanged =
    appliedRange !== null &&
    state.phase !== "loading" &&
    (startMonth.trim() !== appliedRange.start || endMonth.trim() !== appliedRange.end);

  return (
    <section aria-label="月度成本对比分析" className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="text-lg font-semibold">月度成本对比分析</h2>
        <span className="text-xs text-muted-foreground">
          口径：材料实际成本净额 + 有效人工费；区间金额为查询区间累计，不是项目全生命周期累计。
        </span>
        <Button
          type="button"
          variant="outline"
          aria-label="刷新对比分析"
          disabled={state.phase === "idle" || state.phase === "loading"}
          onClick={refresh}
        >
          刷新分析
        </Button>
      </div>
      <form
        aria-label="对比月份区间"
        className="flex flex-wrap items-end gap-2"
        onSubmit={(event: FormEvent<HTMLFormElement>) => {
          event.preventDefault();
          generate();
        }}
      >
        <label className="text-sm">
          <span className="mr-1 text-muted-foreground">开始月份</span>
          <input
            aria-label="对比开始月份"
            type="month"
            className="rounded border px-2 py-1"
            value={startMonth}
            onChange={(event) => setStartMonth(event.target.value)}
          />
        </label>
        <label className="text-sm">
          <span className="mr-1 text-muted-foreground">结束月份</span>
          <input
            aria-label="对比结束月份"
            type="month"
            className="rounded border px-2 py-1"
            value={endMonth}
            onChange={(event) => setEndMonth(event.target.value)}
          />
        </label>
        <Button type="submit" disabled={state.phase === "loading" || !projectId}>
          {state.phase === "loading" ? "分析中…" : "生成对比分析"}
        </Button>
      </form>
      {rangeError ? (
        <p role="alert" aria-label="区间校验错误" className="text-sm text-destructive">
          {rangeError}
        </p>
      ) : null}
      {rangeChanged && appliedRange ? (
        <p aria-label="区间未应用提示" className="text-sm text-amber-700">
          查询区间已修改，当前展示的仍是 {appliedRange.start} ~ {appliedRange.end} 的结果，请点击“生成对比分析”。
        </p>
      ) : null}
      {state.phase === "idle" ? (
        <p aria-label="对比分析空状态" className="text-sm text-muted-foreground">
          选择开始与结束月份后点击“生成对比分析”，数据完整加载后才能解读成本变化。
        </p>
      ) : null}
      {state.phase === "loading" ? (
        <p className="text-sm text-muted-foreground">
          {state.range.start} ~ {state.range.end} 对比分析加载中…
        </p>
      ) : null}
      {state.phase === "error" ? (
        <div role="alert" className="flex flex-wrap items-center gap-2 text-sm">
          <span>
            {state.range.start} ~ {state.range.end} 对比分析加载失败：{state.message}
          </span>
          <Button type="button" variant="outline" onClick={refresh}>
            重试
          </Button>
        </div>
      ) : null}
      {data ? (
        <>
          <div aria-label="对比分析范围" className="flex flex-wrap gap-x-6 gap-y-1 text-sm text-muted-foreground">
            <span>
              分析区间 {data.start_month} ~ {data.end_month}（{data.month_count} 个月，其中{" "}
              {data.active_month_count} 个月有成本）
            </span>
            <span>币种 {data.currency}</span>
            <span>区间综合实际成本：{money(data.actual_cost_total)}</span>
            <span>成本增加阈值：{data.growth_threshold_percent}%（相对上一个有成本的月份）</span>
          </div>
          {empty ? (
            <p aria-label="对比分析无成本" className="text-sm text-muted-foreground">
              查询区间内没有综合实际成本记录。
            </p>
          ) : (
            <>
              <div className="overflow-x-auto">
                <table aria-label="月度成本对比表" className="w-full text-sm">
                  <caption className="text-left text-xs text-muted-foreground">
                    单位：{data.currency}；环比仅对比查询区间内的上一个自然月。
                  </caption>
                  <thead>
                    <tr className="border-b text-left">
                      <th scope="col">月份</th>
                      <th scope="col" className="text-right">材料实际成本</th>
                      <th scope="col" className="text-right">有效人工费</th>
                      <th scope="col" className="text-right">综合实际成本</th>
                      <th scope="col" className="text-right">综合环比金额</th>
                      <th scope="col" className="text-right">综合环比变化率</th>
                      <th scope="col">标记</th>
                      <th scope="col">明细</th>
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((row) => {
                      const isExpanded = expandedMonths.includes(row.month);
                      return (
                        <Fragment key={row.month}>
                          <tr
                            key={`${row.month}-summary`}
                            aria-label={`对比月份-${row.month}`}
                            className="border-b align-top"
                          >
                            <td>{row.month}</td>
                            <td className="text-right">{money(row.item.material_cost)}</td>
                            <td className="text-right">{money(row.item.labor_cost)}</td>
                            <td className="text-right">{money(row.item.actual_cost)}</td>
                            <td className="text-right">
                              {row.previousMonth === null ? "无上月对比" : signedMoney(row.actualChange)}
                            </td>
                            <td className="text-right">
                              {percentText(row.actualChangePercent, row.previousMonth)}
                            </td>
                            <td className="space-x-1">
                              {row.item.month_increase ? <StatusBadge label="成本增加" tone="warning" /> : null}
                              {toNumber(row.actualChange) !== null && (toNumber(row.actualChange) ?? 0) < 0 ? (
                                <StatusBadge label="环比下降" tone="neutral" />
                              ) : null}
                              {row.actual === 0 ? (
                                <StatusBadge
                                  label={MONTH_STATUS_BADGE[monthStatus(row.month)]}
                                  tone="neutral"
                                />
                              ) : null}
                            </td>
                            <td>
                              <Button
                                type="button"
                                variant="outline"
                                aria-label={`${isExpanded ? "收起" : "查看"} ${row.month} 明细`}
                                aria-expanded={isExpanded}
                                onClick={() =>
                                  setExpandedMonths((current) =>
                                    current.includes(row.month)
                                      ? current.filter((month) => month !== row.month)
                                      : [...current, row.month],
                                  )
                                }
                              >
                                {isExpanded ? "收起明细" : "查看明细"}
                              </Button>
                            </td>
                          </tr>
                          <tr key={`${row.month}-detail`} aria-label={`明细展开行-${row.month}`}>
                            <td colSpan={8} className="py-2">
                              {isExpanded ? (
                                <ActualCostMonthDetail
                                  key={`${detailStore.generation}-${row.month}`}
                                  projectId={projectId}
                                  month={row.month}
                                  currency={data.currency}
                                  expanded
                                  generation={detailStore.generation}
                                  cache={detailStore.cache}
                                  onLoaded={onDetailLoaded}
                                  onClose={() =>
                                    setExpandedMonths((current) =>
                                      current.filter((month) => month !== row.month),
                                    )
                                  }
                                />
                              ) : null}
                            </td>
                          </tr>
                        </Fragment>
                      );
                    })}
                  </tbody>
                </table>
              </div>

              <div aria-label="三项成本月度趋势" className="space-y-3">
                <div className="text-sm font-medium">
                  月度趋势（单位：{data.currency}，横轴为月份，条长相对该指标区间内峰值）
                </div>
                <ul className="flex flex-wrap gap-3 text-xs text-muted-foreground" aria-label="图例">
                  {METRICS.map((metric) => (
                    <li key={metric.key} className="flex items-center gap-1">
                      <span className={`inline-block h-2 w-4 rounded ${metric.barClass}`} aria-hidden="true" />
                      {metric.label}
                    </li>
                  ))}
                </ul>
                {METRICS.map((metric) => (
                  <div key={metric.key} aria-label={`${metric.label}月度趋势`} className="space-y-1">
                    <div className="text-xs font-medium">{metric.label}</div>
                    {rows.map((row) => {
                      const value = metricCost(row.item, metric.key);
                      const previous = row.previousMonth
                        ? rows.find((item) => item.month === row.previousMonth) ?? null
                        : null;
                      const previousValue = previous ? metricCost(previous.item, metric.key) : null;
                      const change = diffAmount(value, previousValue);
                      const changePercent = diffPercent(value, previousValue);
                      const changeNumber = toNumber(change);
                      return (
                        <div
                          key={row.month}
                          aria-label={`${metric.label}-${row.month}`}
                          className="flex flex-wrap items-center gap-2 text-xs"
                        >
                          <span className="w-16 text-muted-foreground">{row.month}</span>
                          <div className="flex h-2 w-40 overflow-hidden rounded bg-muted" aria-hidden="true">
                            <div
                              className={metric.barClass}
                              style={{ width: barWidth(value, maxOf(rows, metric.key)) }}
                            />
                          </div>
                          <span className="w-28 text-right">{money(value)}</span>
                          <span className="text-muted-foreground">
                            {row.previousMonth === null
                              ? "无上月对比"
                              : `环比 ${signedMoney(change)} / ${percentText(changePercent, row.previousMonth)}`}
                          </span>
                          {changeNumber !== null && changeNumber < 0 ? (
                            <span className="text-muted-foreground">成本下降（如实展示，不代表经营改善）</span>
                          ) : null}
                        </div>
                      );
                    })}
                  </div>
                ))}
              </div>

              <div aria-label="成本变化分析" className="space-y-2 rounded-lg border p-3 text-sm">
                <div className="font-medium">成本变化分析</div>
                <ul className="space-y-1 text-xs">
                  {rows.map((row) => {
                    const previous = row.previousMonth
                      ? rows.find((item) => item.month === row.previousMonth) ?? null
                      : null;
                    const materialChange = previous
                      ? diffAmount(row.item.material_cost, previous.item.material_cost)
                      : null;
                    const laborChange = previous
                      ? diffAmount(row.item.labor_cost, previous.item.labor_cost)
                      : null;
                    const materialNumber = toNumber(materialChange);
                    const laborNumber = toNumber(laborChange);
                    let dominant = "—";
                    if (materialNumber !== null && laborNumber !== null) {
                      const materialAbs = Math.abs(materialNumber);
                      const laborAbs = Math.abs(laborNumber);
                      if (materialAbs === laborAbs) {
                        dominant = materialAbs === 0 ? "无变化" : "材料与人工费共同影响";
                      } else {
                        dominant = materialAbs > laborAbs ? "材料实际成本" : "有效人工费";
                      }
                    }
                    return (
                      <li key={row.month} aria-label={`变化贡献-${row.month}`} className="flex flex-wrap gap-x-3">
                        <span className="font-medium">{row.month}</span>
                        {row.previousMonth === null ? (
                          <span className="text-muted-foreground">无上月对比，不做变化归因</span>
                        ) : (
                          <>
                            <span>
                              材料{contributionLabel(materialNumber)} {signedMoney(materialChange)}
                            </span>
                            <span>
                              人工费{contributionLabel(laborNumber)} {signedMoney(laborChange)}
                            </span>
                            <span>综合 {signedMoney(row.actualChange)}</span>
                            <span className="text-muted-foreground">变化主要来源：{dominant}</span>
                            <span className="text-muted-foreground">
                              现有数据无法判断原因（仅能比较金额构成）
                            </span>
                          </>
                        )}
                      </li>
                    );
                  })}
                </ul>
                {data.increase_months.length > 0 ? (
                  <div aria-label="成本增加月份" className="text-xs text-amber-700">
                    成本增加明显月份：{data.increase_months.join("、")}
                    {rows
                      .filter((row) => row.item.month_increase)
                      .map((row) => `；${row.month} ${row.item.increase_note}`)
                      .join("")}
                  </div>
                ) : (
                  <div aria-label="成本增加月份" className="text-xs text-muted-foreground">
                    区间内没有触发成本增加阈值的月份。
                  </div>
                )}
              </div>
            </>
          )}

          <div aria-label="对比分析空月份" className="space-y-1 text-xs">
            <div className="text-sm font-medium">空月份核对</div>
            {rows
              .filter((row) => row.actual === 0)
              .map((row) => {
                const status = monthStatus(row.month);
                return (
                  <div key={row.month} aria-label={`空月份-${row.month}`}>
                    {row.month}：{MONTH_STATUS_TEXT[status]}
                  </div>
                );
              })}
            {rows.every((row) => row.actual !== 0) ? (
              <div className="text-muted-foreground">区间内每个月都有成本记录。</div>
            ) : null}
          </div>

          <div aria-label="对比口径披露" className="space-y-1 rounded-lg border border-dashed p-3 text-xs">
            <div className="text-sm font-medium">口径与异常披露</div>
            <div>
              材料冲正回原归集月份扣减：区间冲正 {money(data.material_reversal_amount)}，已从材料净额中扣除。
            </div>
            <div>
              来源已变更人工费 {data.excluded_source_changed_labor_count} 条（
              {money(data.excluded_source_changed_labor_amount)}）不计入有效人工费，但仍在此披露。
            </div>
            <div>
              未分配 WBS 的有效成本仍计入项目实际成本（口径为项目实际成本合计，未单独拆分金额）。
            </div>
            <div>
              日期缺失或无法追溯 {data.date_issue_count} 条（{money(data.date_issue_amount)}）未计入任何月份：
              {data.date_issues.length > 0
                ? data.date_issues
                    .map((issue) => ` ${issue.reason} ${issue.count} 条 / ${money(issue.amount)}`)
                    .join("；")
                : " 无"}
            </div>
            <div>日期口径：{data.date_semantics}</div>
            <div>
              区间累计为 {data.start_month} ~ {data.end_month} 查询区间累计，不是项目全生命周期累计；
              区间外已存在成本：材料 {money(data.outside_range_material_cost)} / 人工费{" "}
              {money(data.outside_range_labor_cost)}。
            </div>
            <div aria-label="对比计算规则">{data.trend_rule}</div>
            <div>{data.boundary}</div>
          </div>
        </>
      ) : null}
    </section>
  );
}
