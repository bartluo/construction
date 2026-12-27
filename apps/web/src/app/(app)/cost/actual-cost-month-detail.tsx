"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { StatusBadge } from "@/components/ui/status-badge";
import {
  describeApiError,
  getActualCostMonthlyDetails,
  type ActualCostMonthlyDetails,
  type MonthlyDetailIssue,
  type MonthlyLaborDetail,
  type MonthlyMaterialDetail,
} from "@/lib/api-client";

type DetailState =
  | { phase: "loading"; projectId: string; month: string }
  | { phase: "ready"; projectId: string; month: string; data: ActualCostMonthlyDetails }
  | { phase: "error"; projectId: string; month: string; message: string };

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

function text(value: string | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  return value;
}

function wbsLabel(code: string, name: string, allocated: boolean): string {
  if (!allocated) return "未分配 WBS";
  return code ? `${code} ${name}`.trim() : name || "—";
}

function reversalState(row: MonthlyMaterialDetail): "none" | "partial" | "full" {
  const reversed = toNumber(row.reversed_amount) ?? 0;
  if (reversed === 0) return "none";
  const original = toNumber(row.amount) ?? 0;
  return Math.abs(reversed - original) < 0.005 ? "full" : "partial";
}

/**
 * 月度成本对比中的单月明细穿透（P1-INTEGRATION-030）。
 *
 * 全部字段来自 027 `/actual-costs/monthly-details`，不推断、不补算任何来源或金额。
 * 月份首次展开时才请求，成功结果按“项目 + 月份”缓存；项目切换后旧请求结果直接丢弃。
 */
export function ActualCostMonthDetail({
  projectId,
  month,
  currency,
  expanded,
  generation,
  cache,
  onLoaded,
  onClose,
}: {
  projectId: string;
  month: string;
  currency: string;
  expanded: boolean;
  /** 当前分析周期的代际号：缓存实例按周期切换，旧周期迟到响应不得写入或改变本轮状态。 */
  generation: number;
  /** 由父组件持有的当前周期明细缓存：收起后再次展开、同项目其他月份都不重复请求。 */
  cache: Map<string, ActualCostMonthlyDetails>;
  /** 明细成功加载后通知父组件刷新空月份状态，不触发任何请求。 */
  onLoaded?: () => void;
  onClose: () => void;
}) {
  const [state, setState] = useState<DetailState | null>(null);
  const inflightRef = useRef<Set<string>>(new Set());
  const [tick, setTick] = useState(0);
  const key = `${projectId}|${month}`;

  // 请求代际：组件卸载或切到新一轮分析后，旧响应直接丢弃，不写缓存也不更新状态。
  const generationRef = useRef(generation);
  generationRef.current = generation;
  const mountedRef = useRef(true);
  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);
  const isCurrent = (requestGeneration: number) =>
    mountedRef.current && generationRef.current === requestGeneration;

  const load = useCallback(() => {
    const cached = cache.get(key);
    if (cached) {
      setState({ phase: "ready", projectId, month, data: cached });
      return;
    }
    if (inflightRef.current.has(key)) return;
    inflightRef.current.add(key);
    const requestGeneration = generation;
    setState({ phase: "loading", projectId, month });
    getActualCostMonthlyDetails(projectId, month)
      .then((result) => {
        if (!isCurrent(requestGeneration)) return;
        cache.set(key, result.data);
        setState({ phase: "ready", projectId, month, data: result.data });
        onLoaded?.();
      })
      .catch((cause: unknown) => {
        if (!isCurrent(requestGeneration)) return;
        setState({ phase: "error", projectId, month, message: describeApiError(cause).description });
      })
      .finally(() => {
        inflightRef.current.delete(key);
      });
  }, [cache, generation, key, projectId, month, onLoaded]);

  useEffect(() => {
    if (!expanded) return;
    const cached = cache.get(key);
    if (cached) {
      setState({ phase: "ready", projectId, month, data: cached });
      return;
    }
    load();
  }, [cache, expanded, key, load, month, projectId, tick]);

  const visible = state !== null && state.projectId === projectId && state.month === month;
  const current = visible ? state : null;

  function retry() {
    cache.delete(key);
    setState(null);
    setTick((value) => value + 1);
  }

  if (!expanded) return null;

  const data = current?.phase === "ready" ? current.data : null;
  const hasRecords =
    data !== null &&
    (data.material_details.length > 0 ||
      data.labor_details.length > 0 ||
      data.subcontract_details.length > 0 ||
      data.excluded_subcontract_details.length > 0 ||
      data.source_changed_labor_details.length > 0 ||
      data.date_issues.length > 0);

  return (
    <section
      aria-label={`月度明细-${month}`}
      className="space-y-3 rounded-lg border bg-muted/20 p-3"
    >
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="font-semibold">
          {month} 综合实际成本明细（币种 {currency}）
        </h3>
        <span className="text-xs text-muted-foreground">
          来源：027 月度成本明细接口，字段与金额均为接口返回值。
        </span>
        <Button type="button" variant="outline" onClick={onClose}>
          收起明细
        </Button>
      </div>
      {current?.phase === "loading" ? (
        <p className="text-sm text-muted-foreground">{month} 明细加载中…</p>
      ) : null}
      {current?.phase === "error" ? (
        <div role="alert" className="flex flex-wrap items-center gap-2 text-sm">
          <span>
            {month} 明细加载失败：{current.message}
          </span>
          <Button type="button" variant="outline" aria-label={`重试 ${month} 明细`} onClick={retry}>
            重试
          </Button>
        </div>
      ) : null}
      {data && !hasRecords ? (
        <p aria-label={`月度明细空状态-${month}`} className="text-sm text-muted-foreground">
          {month} 明细接口未返回任何材料、人工费、专业分包费或异常记录。
        </p>
      ) : null}
      {data && hasRecords ? (
        <>
          <div aria-label={`明细汇总-${month}`} className="flex flex-wrap gap-x-6 gap-y-1 text-xs">
            <span>
              材料记录 {data.material_record_count} 条 · 原归集 {money(data.material_original_total)} ·
              冲正 {money(data.material_reversal_total)}（{data.material_reversal_count} 笔）· 净额{" "}
              {money(data.material_total)}
            </span>
            <span>
              有效人工费记录 {data.labor_record_count} 条 · 合计 {money(data.labor_total)}
            </span>
            <span>
              已确认专业分包费 {data.subcontract_expense_count} 笔 · 合计{" "}
              {money(data.subcontract_total)}
            </span>
            <span>
              综合实际成本 {money(data.actual_cost_total)}（{data.currency}）
            </span>
            <span>
              未分配 WBS：材料 {money(data.unallocated_material_total)} / 人工费{" "}
              {money(data.unallocated_labor_total)} / 专业分包费{" "}
              {money(data.unallocated_subcontract_total)}（已计入项目实际成本）
            </span>
            <span>
              来源已变更人工费 {data.source_changed_labor_count} 条（
              {money(data.source_changed_labor_amount)}）不计入有效人工费
            </span>
            <span>
              日期异常 {data.date_issue_count} 条（{money(data.date_issue_amount)}）未计入任何月份
            </span>
          </div>
          <div aria-label={`明细汇总核对-${month}`} className="space-y-1 rounded border border-dashed p-2 text-xs">
            <div className="font-medium">汇总核对</div>
            <div>
              接口明细口径：材料净额 {money(data.material_total)} + 有效人工费 {money(data.labor_total)} +
              已确认专业分包费 {money(data.subcontract_total)} ={" "}
              {money(data.actual_cost_total)}；明细合计口径与趋势当月金额
              {data.trend_consistent ? "一致" : "不一致，请以接口口径说明为准，不在此自行调整金额"}。
            </div>
            <div>
              趋势当月金额（026）：材料{" "}
              {data.trend_material_cost === null ? "现有接口未提供" : money(data.trend_material_cost)} ·
              人工费 {data.trend_labor_cost === null ? "现有接口未提供" : money(data.trend_labor_cost)} ·
              专业分包费{" "}
              {data.trend_subcontract_cost === null ? "现有接口未提供" : money(data.trend_subcontract_cost)} ·
              综合 {data.trend_actual_cost === null ? "现有接口未提供" : money(data.trend_actual_cost)}
            </div>
            <div>{data.detail_rule}</div>
          </div>

          {data.material_details.length > 0 ? (
            <div aria-label={`材料成本明细-${month}`} className="space-y-1">
              <div className="font-medium text-sm">材料成本明细</div>
              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="border-b text-left">
                      <th scope="col">材料</th>
                      <th scope="col">业务日期</th>
                      <th scope="col">施工日志</th>
                      <th scope="col" className="text-right">原归集金额</th>
                      <th scope="col" className="text-right">冲正金额</th>
                      <th scope="col" className="text-right">净额</th>
                      <th scope="col">WBS</th>
                      <th scope="col">冲正关联</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.material_details.map((row) => {
                      const status = reversalState(row);
                      return (
                        <tr key={row.allocation_id} aria-label={`材料明细-${row.allocation_id}`} className="border-b align-top">
                          <td>
                            <div className="font-medium">
                              {row.material_name}
                              {row.specification ? ` ${row.specification}` : ""}
                            </div>
                            <div className="text-muted-foreground">
                              {row.material_code} · {text(row.quantity)} {row.unit} × {money(row.unit_price)}
                            </div>
                            <div className="text-muted-foreground">归集 {row.source}</div>
                          </td>
                          <td>{text(row.log_date)}</td>
                          <td>{text(row.log_no)}</td>
                          <td className="text-right">{money(row.amount)}</td>
                          <td className="text-right">
                            {status === "none" ? (
                              money(row.reversed_amount)
                            ) : (
                              <span className="text-amber-700">
                                {money(row.reversed_amount)}（
                                {status === "full" ? "全额冲正" : "部分冲正"}）
                              </span>
                            )}
                          </td>
                          <td className="text-right font-medium">{money(row.net_amount)}</td>
                          <td>{wbsLabel(row.wbs_task_code, row.wbs_task_name, row.wbs_allocated)}</td>
                          <td>
                            {row.reversal_ids.length === 0 ? (
                              <span className="text-muted-foreground">无冲正</span>
                            ) : (
                              <span>
                                冲正单 {row.reversal_ids.join("、")}
                                {row.reversal_reasons.length > 0
                                  ? `（原因：${row.reversal_reasons.join("；")}）`
                                  : ""}
                              </span>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
              <p className="text-xs text-muted-foreground">
                冲正回原归集月份扣减，已计入上表“冲正金额”，净额不再重复扣除。
              </p>
            </div>
          ) : null}

          {data.labor_details.length > 0 ? (
            <div aria-label={`人工费明细-${month}`} className="space-y-1">
              <div className="font-medium text-sm">人工费明细（有效）</div>
              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="border-b text-left">
                      <th scope="col">支出编号</th>
                      <th scope="col">支出名称</th>
                      <th scope="col">支出日期</th>
                      <th scope="col" className="text-right">金额</th>
                      <th scope="col">科目</th>
                      <th scope="col">工资来源</th>
                      <th scope="col">WBS</th>
                      <th scope="col">来源状态</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.labor_details.map((row) => (
                      <tr key={row.allocation_id} aria-label={`人工费明细-${row.allocation_id}`} className="border-b align-top">
                        <td>{text(row.expense_code)}</td>
                        <td>{text(row.expense_name)}</td>
                        <td>{text(row.spent_on)}</td>
                        <td className="text-right font-medium">{money(row.amount)}</td>
                        <td>{`${row.subject_code} ${row.subject_name}`.trim() || "—"}</td>
                        <td>{text(row.wage_code)}</td>
                        <td>{wbsLabel(row.wbs_task_code, row.wbs_task_name, row.wbs_allocated)}</td>
                        <td>
                          {row.counted ? (
                            <span>有效（计入人工费）</span>
                          ) : (
                            <span className="text-amber-700">未计入</span>
                          )}
                          {row.source_changed ? ` · 来源已变更` : ""}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          ) : null}

          {data.subcontract_details.length > 0 ? (
            <div aria-label={`专业分包费明细-${month}`} className="space-y-1">
              <div className="font-medium text-sm">专业分包费明细（已确认成本支出）</div>
              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="border-b text-left">
                      <th scope="col">支出编号</th>
                      <th scope="col">支出名称</th>
                      <th scope="col">业务日期</th>
                      <th scope="col" className="text-right">金额</th>
                      <th scope="col">科目</th>
                      <th scope="col">收款方</th>
                      <th scope="col">WBS</th>
                      <th scope="col">归集状态</th>
                      <th scope="col">更正</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.subcontract_details.map((row) => (
                      <tr
                        key={row.expense_id}
                        role="row"
                        aria-label={`专业分包费明细-${row.expense_id}`}
                        className="border-b align-top"
                      >
                        <td>{text(row.expense_code)}</td>
                        <td>{text(row.expense_name)}</td>
                        <td>{text(row.spent_on)}</td>
                        <td className="text-right font-medium">{money(row.amount)}</td>
                        <td>{`${row.subject_code} ${row.subject_name}`.trim() || "—"}</td>
                        <td>{text(row.payee)}</td>
                        <td>{wbsLabel(row.wbs_task_code, row.wbs_task_name, row.wbs_allocated)}</td>
                        <td>
                          {row.wbs_allocated ? (
                            <StatusBadge label="已归集 WBS" tone="success" />
                          ) : (
                            <StatusBadge label="待归集WBS" tone="warning" />
                          )}
                        </td>
                        <td>
                          {row.corrected
                            ? `已更正 ${row.correction_count} 次，金额为更正后有效金额`
                            : "未更正"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p aria-label={`分包归集汇总-${month}`} className="text-xs">
                本月已确认专业分包费 {money(data.subcontract_total)} = 已归集 WBS{" "}
                {money(data.allocated_subcontract_total)} + 待归集 WBS{" "}
                {money(data.unallocated_subcontract_total)}（{data.pending_allocation_subcontract_count}{" "}
                笔）。
              </p>
              <p className="text-xs text-muted-foreground">
                只统计科目类型为专业分包费且已确认的成本支出最终有效金额；WBS 归属只来自用户显式
                提交的归集记录，不按合同名称、付款描述或分包单位名称推断归属。
              </p>
            </div>
          ) : null}

          {data.excluded_subcontract_details.length > 0 ? (
            <div aria-label={`未计入专业分包费-${month}`} className="space-y-1">
              <div className="font-medium text-sm">未计入综合实际成本的专业分包费支出</div>
              <ul className="space-y-1 text-xs">
                {data.excluded_subcontract_details.map((row) => (
                  <li key={row.expense_id} aria-label={`未计入分包支出-${row.expense_id}`}>
                    {text(row.expense_code)} {text(row.expense_name)} · {money(row.amount)} ·{" "}
                    {text(row.spent_on)} · 草稿或已取消支出，不计入综合实际成本
                  </li>
                ))}
              </ul>
            </div>
          ) : null}

          <div aria-label={`明细异常披露-${month}`} className="space-y-2">
            <div className="font-medium text-sm">未归属与异常记录</div>
            {data.source_changed_labor_details.length === 0 &&
            data.date_issues.length === 0 &&
            data.unallocated_material_total === "0.00" &&
            data.unallocated_labor_total === "0.00" &&
            data.unallocated_subcontract_total === "0.00" ? (
              <p className="text-xs text-muted-foreground">
                本月没有来源已变更、日期异常或未分配 WBS 的记录。
              </p>
            ) : null}
            {data.unallocated_material_total !== "0.00" ||
            data.unallocated_labor_total !== "0.00" ||
            data.unallocated_subcontract_total !== "0.00" ? (
              <div aria-label={`未分配WBS-${month}`} className="text-xs">
                未分配 WBS 有效成本：材料 {money(data.unallocated_material_total)} / 人工费{" "}
                {money(data.unallocated_labor_total)} / 专业分包费{" "}
                {money(data.unallocated_subcontract_total)}，仍计入项目实际成本，不属于异常删除项。
              </div>
            ) : null}
            {data.source_changed_labor_details.length > 0 ? (
              <div aria-label={`来源已变更人工费-${month}`} className="space-y-1">
                {data.source_changed_labor_details.map((row) => (
                  <SourceChangedRow key={row.allocation_id} row={row} />
                ))}
              </div>
            ) : null}
            {data.date_issues.length > 0 ? (
              <div aria-label={`日期异常-${month}`} className="space-y-1">
                {data.date_issues.map((issue) => (
                  <IssueRow key={`${issue.cost_type}-${issue.record_id}`} issue={issue} />
                ))}
              </div>
            ) : null}
          </div>
        </>
      ) : null}
    </section>
  );
}

function SourceChangedRow({ row }: { row: MonthlyLaborDetail }) {
  return (
    <div
      aria-label={`来源已变更-${row.allocation_id}`}
      className="rounded border border-amber-500 p-2 text-xs"
    >
      <div className="flex flex-wrap items-center gap-2">
        <StatusBadge label="不计入有效人工费" tone="warning" />
        <span>{text(row.expense_code)}</span>
        <span>{text(row.expense_name)}</span>
        <span>支出日期 {text(row.spent_on)}</span>
        <span>金额 {money(row.amount)}</span>
        <span>{wbsLabel(row.wbs_task_code, row.wbs_task_name, row.wbs_allocated)}</span>
      </div>
      <div className="text-muted-foreground">
        来源变更原因：{row.source_changed_reason || "接口未提供原因"}
      </div>
    </div>
  );
}

function IssueRow({ issue }: { issue: MonthlyDetailIssue }) {
  return (
    <div
      aria-label={`日期异常记录-${issue.record_id}`}
      className="rounded border border-dashed p-2 text-xs"
    >
      <div className="flex flex-wrap gap-x-3">
        <span className="font-medium">{issue.cost_type === "material" ? "材料" : "人工费"}</span>
        <span>记录 {issue.record_id}</span>
        <span>来源 {text(issue.source_id)}</span>
        <span>金额 {money(issue.amount)}</span>
        <span>WBS {text(issue.wbs_task_id)}</span>
      </div>
      <div className="text-muted-foreground">
        {issue.reason}（未计入任何月份，需补齐业务日期后才能归属月份）
      </div>
    </div>
  );
}
