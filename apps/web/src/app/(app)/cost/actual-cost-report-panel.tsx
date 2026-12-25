"use client";

import { useCallback, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { StatusBadge } from "@/components/ui/status-badge";
import {
  describeApiError,
  getActualCostAlerts,
  getActualCostMonthlyDetails,
  getActualCostTrend,
  getBudgetComparison,
  getProject,
  type ActualCostAlertReport,
  type ActualCostMonthlyDetails,
  type ActualCostTrend,
  type BudgetComparison,
  type Project,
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

function wbsLabel(code: string, name: string, allocated: boolean): string {
  if (!allocated) return "未分配 WBS";
  return code ? `${code} ${name}`.trim() : name || "—";
}

function currentMonth(): string {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
}

interface ReportData {
  project: Project;
  month: string;
  generatedAt: string;
  details: ActualCostMonthlyDetails;
  budget: BudgetComparison;
  alerts: ActualCostAlertReport;
  trend: ActualCostTrend;
}

type State =
  | { phase: "idle" }
  | { phase: "loading"; month: string }
  | { phase: "ready"; data: ReportData }
  | { phase: "error"; month: string; message: string };

const LEVEL_LABEL = { danger: "超预算", warning: "需关注", info: "说明" } as const;
const LEVEL_TONE = { danger: "danger", warning: "warning", info: "neutral" } as const;

/**
 * 综合实际成本月报（P1-INTEGRATION-028）。
 *
 * 只整合 023—027 已验收的只读接口结果，前端不累计、不重算任何成本金额；
 * 打印使用浏览器打印能力，打印数据必须是已完整加载的接口响应。
 */
export function ActualCostReportPanel({ projectId }: { projectId: string }) {
  const [month, setMonth] = useState(currentMonth());
  const [state, setState] = useState<State>({ phase: "idle" });
  const [reloadToken, setReloadToken] = useState(0);

  useEffect(() => {
    setState({ phase: "idle" });
  }, [projectId]);

  const generate = useCallback(() => {
    if (!projectId || !month) return;
    setReloadToken((value) => value + 1);
  }, [projectId, month]);

  useEffect(() => {
    if (!projectId || reloadToken === 0) return;
    let current = true;
    const target = month;
    setState({ phase: "loading", month: target });
    Promise.all([
      getProject(projectId),
      getActualCostMonthlyDetails(projectId, target),
      getBudgetComparison(projectId),
      getActualCostAlerts(projectId),
      getActualCostTrend(projectId, { startMonth: target, endMonth: target }),
    ])
      .then(([project, details, budget, alerts, trend]) => {
        if (!current) return;
        setState({
          phase: "ready",
          data: {
            project: project.data,
            month: target,
            generatedAt: new Date().toLocaleString("zh-CN", { hour12: false }),
            details: details.data,
            budget: budget.data,
            alerts: alerts.data,
            trend: trend.data,
          },
        });
      })
      .catch((cause: unknown) => {
        if (!current) return;
        setState({ phase: "error", month: target, message: describeApiError(cause).description });
      });
    return () => {
      current = false;
    };
  }, [projectId, reloadToken, month]);

  useEffect(() => {
    function onChanged(event: Event) {
      const payload = (event as CustomEvent<{ projectId?: string }>).detail;
      if (payload?.projectId !== projectId) return;
      setReloadToken((value) => (value === 0 ? value : value + 1));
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
  }, [projectId]);

  const data = state.phase === "ready" ? state.data : null;
  const title = data ? `${data.project.name}（${data.project.code}）${data.month} 综合实际成本月报` : "";

  return (
    <section aria-label="综合实际成本月报" className="space-y-3">
      <style>{`
        @media print {
          .no-print { display: none !important; }
          /* 只隐藏应用外层导航与页头/页脚：AppShell 的 aside、header、footer 与显式标记元素。
             不使用全局 header 选择器，避免误隐藏 .report-print-area 内的报告标题与基本信息。 */
          aside, [data-print-hide] { display: none !important; }
          body > header, body > footer,
          .min-h-screen > header, .min-h-screen > footer,
          main > header, main > footer { display: none !important; }
          main { padding: 0 !important; }
          .container { padding: 0 !important; max-width: none !important; }
          body { background: #fff !important; }
          /* 打印时只保留月报正文：隐藏工作台内除月报外的所有兄弟区块 */
          main .container > * { display: none !important; }
          main .container > section[aria-label="综合实际成本月报"] { display: block !important; }
          main .container section[aria-label="综合实际成本月报"] > :not(.report-print-area) { display: none !important; }
          .report-print-area { display: block !important; }
          /* 显式恢复月报正文内的 header 与标题，抵消任何外层隐藏规则 */
          .report-print-area header { display: block !important; }
          .report-print-area header h3, .report-print-area header h4,
          .report-print-area header div { display: block !important; visibility: visible !important; }
          .report-print-area table { width: 100%; border-collapse: collapse; font-size: 10pt; }
          .report-print-area th, .report-print-area td { border: 1px solid #999; padding: 2px 4px; }
          .report-print-area tr, .report-print-area li, .report-print-area section { break-inside: avoid; page-break-inside: avoid; }
          .report-print-area thead { display: table-header-group; }
          .report-print-area h3, .report-print-area h4 { break-after: avoid; page-break-after: avoid; }
          @page { margin: 14mm; }
        }
      `}</style>
      <div className="no-print flex flex-wrap items-end gap-2">
        <h2 className="text-lg font-semibold">综合实际成本月报</h2>
        <label className="text-sm">
          <span className="mr-1 text-muted-foreground">报告月份</span>
          <input
            aria-label="报告月份"
            type="month"
            className="rounded border px-2 py-1"
            value={month}
            onChange={(event) => setMonth(event.target.value)}
          />
        </label>
        <Button type="button" onClick={generate} disabled={!projectId || !month}>
          生成月报
        </Button>
        <Button
          type="button"
          variant="outline"
          disabled={!data}
          title={data ? "使用浏览器打印，可另存为 PDF" : "月报数据未加载完成，不能打印"}
          onClick={() => window.print()}
        >
          打印月报
        </Button>
      </div>
      {state.phase === "loading" ? (
        <p className="no-print text-sm text-muted-foreground">{state.month} 月报加载中…</p>
      ) : null}
      {state.phase === "error" ? (
        <div role="alert" className="no-print flex flex-wrap items-center gap-2 text-sm">
          <span>{state.month} 月报加载失败：{state.message}</span>
          <Button type="button" variant="outline" onClick={generate}>
            重试
          </Button>
        </div>
      ) : null}
      {!data ? (
        <p aria-label="月报空状态" className="no-print text-sm text-muted-foreground">
          选择月份后点击“生成月报”，数据完整加载后才能打印。
        </p>
      ) : (
        <article aria-label="月报正文" className="report-print-area space-y-4">
          <header className="space-y-1">
            <h3 className="text-xl font-bold">{title}</h3>
            <div className="text-xs text-muted-foreground">
              项目名称 {data.project.name} · 项目编号 {data.project.code} · 报告月份 {data.month} ·
              生成时间 {data.generatedAt} · 成本币种 {data.details.currency}
            </div>
            <div className="text-xs text-muted-foreground">
              数据范围：{data.month} 月度成本发生额（023—027 只读接口）+ 项目当前预算汇总状态。
              统计口径：{data.details.detail_rule}
            </div>
          </header>

          <section aria-label="月报月度成本汇总" className="space-y-1 text-sm">
            <h4 className="font-semibold">一、月度成本汇总（{data.month}）</h4>
            <ul className="grid gap-1 sm:grid-cols-2">
              <li>当月材料实际成本：{money(data.details.material_total)}</li>
              <li>当月有效人工费实际成本：{money(data.details.labor_total)}</li>
              <li>当月综合实际成本：{money(data.details.actual_cost_total)}</li>
              <li>材料原归集金额：{money(data.details.material_original_total)}</li>
              <li>材料冲正金额：{money(data.details.material_reversal_total)}</li>
              <li>材料净额：{money(data.details.material_total)}</li>
              <li>材料记录数量：{data.details.material_record_count}</li>
              <li>有效人工费记录数量：{data.details.labor_record_count}</li>
            </ul>
          </section>

          <section aria-label="月报预算执行情况" className="space-y-1 text-sm">
            <h4 className="font-semibold">二、预算执行情况（项目当前汇总状态）</h4>
            <p className="text-xs text-muted-foreground">
              以下为生成时的项目当前预算汇总状态，不是 {data.month} 的历史预算快照。
            </p>
            <ul className="grid gap-1 sm:grid-cols-2">
              <li>项目预算总额：{money(data.budget.budget_total)}（{data.budget.currency}）</li>
              <li>项目累计综合实际成本：{money(data.budget.actual_cost_total)}</li>
              <li>预算剩余金额：{money(data.budget.remaining_budget)}</li>
              <li>预算执行率：{percent(data.budget.execution_rate)}</li>
            </ul>
            {!data.budget.budget_currency_mismatch && data.budget.budget_status !== "no_budget" && data.budget.budget_status !== "zero_budget" ? null : (
              <p aria-label="预算不可比较说明" className="text-xs">
                不可比较：{data.budget.budget_status_label}
                {data.budget.budget_currency_mismatch
                  ? `（预算币种：${data.budget.budget_currencies.join(" / ")}，不做汇率换算）`
                  : ""}
                ，不计算预算执行率。
              </p>
            )}
          </section>

          <section aria-label="月报成本预警" className="space-y-1 text-sm">
            <h4 className="font-semibold">三、综合实际成本预警</h4>
            {data.alerts.alerts.length === 0 ? (
              <p className="text-muted-foreground">当前项目没有综合实际成本预警。</p>
            ) : (
              <ul className="space-y-1">
                {data.alerts.alerts.map((alert) => (
                  <li key={alert.kind} className="text-xs">
                    <StatusBadge label={LEVEL_LABEL[alert.level]} tone={LEVEL_TONE[alert.level]} />
                    <span className="ml-2 font-medium">{alert.title}</span>
                    <span className="ml-2">{alert.message}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section aria-label="月报材料成本明细" className="space-y-1 text-sm">
            <h4 className="font-semibold">四、材料成本明细</h4>
            {data.details.material_details.length === 0 ? (
              <p className="text-muted-foreground">本月没有材料成本记录。</p>
            ) : (
              <table className="w-full text-left text-xs">
                <thead>
                  <tr>
                    <th>材料</th>
                    <th>规格</th>
                    <th>数量</th>
                    <th>单价</th>
                    <th>原金额</th>
                    <th>冲正</th>
                    <th>净额</th>
                    <th>施工日志</th>
                    <th>WBS</th>
                  </tr>
                </thead>
                <tbody>
                  {data.details.material_details.map((row) => (
                    <tr key={row.allocation_id}>
                      <td>{row.material_name}</td>
                      <td>{row.specification || "—"}</td>
                      <td>{row.quantity}</td>
                      <td>{money(row.unit_price)}</td>
                      <td>{money(row.amount)}</td>
                      <td>{money(row.reversed_amount)}</td>
                      <td>{money(row.net_amount)}</td>
                      <td>{row.log_no}（{row.log_date}）</td>
                      <td>{wbsLabel(row.wbs_task_code, row.wbs_task_name, row.wbs_allocated)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </section>

          <section aria-label="月报人工费明细" className="space-y-1 text-sm">
            <h4 className="font-semibold">五、人工费明细</h4>
            {data.details.labor_details.length === 0 ? (
              <p className="text-muted-foreground">本月没有有效人工费记录。</p>
            ) : (
              <table className="w-full text-left text-xs">
                <thead>
                  <tr>
                    <th>支出编号</th>
                    <th>支出日期</th>
                    <th>科目</th>
                    <th>分摊金额</th>
                    <th>工资来源</th>
                    <th>WBS</th>
                  </tr>
                </thead>
                <tbody>
                  {data.details.labor_details.map((row) => (
                    <tr key={row.allocation_id}>
                      <td>{row.expense_code} {row.expense_name}</td>
                      <td>{row.spent_on || "—"}</td>
                      <td>{row.subject_code} {row.subject_name}</td>
                      <td>{money(row.amount)}</td>
                      <td>{row.wage_code ?? "—"}</td>
                      <td>{wbsLabel(row.wbs_task_code, row.wbs_task_name, row.wbs_allocated)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </section>

          <section aria-label="月报异常披露" className="space-y-1 text-sm">
            <h4 className="font-semibold">六、异常与未归属披露</h4>
            <ul className="space-y-1 text-xs">
              <li>未分配 WBS 材料成本：{money(data.details.unallocated_material_total)}（已计入实际成本）</li>
              <li>未分配 WBS 人工费：{money(data.details.unallocated_labor_total)}（已计入实际成本）</li>
              {data.details.source_changed_labor_details.map((row) => (
                <li key={row.allocation_id} aria-label={`月报来源已变更-${row.allocation_id}`}>
                  来源已变更人工费（不计入有效成本）：{row.expense_code} {row.expense_name}
                  {money(row.amount)}，支出日期 {row.spent_on || "—"}，{row.source_changed_reason}
                </li>
              ))}
              {data.details.date_issues.map((issue) => (
                <li key={`${issue.cost_type}-${issue.record_id}`} aria-label={`月报无法追溯-${issue.record_id}`}>
                  {issue.cost_type === "material" ? "材料" : "人工费"}：{issue.reason}
                  （金额 {money(issue.amount)}，记录 {issue.record_id}）
                </li>
              ))}
            </ul>
          </section>

          <section aria-label="月报月度趋势" className="space-y-1 text-sm">
            <h4 className="font-semibold">七、月度趋势位置</h4>
            <p className="text-xs text-muted-foreground">
              趋势查询区间：{data.trend.start_month} ~ {data.trend.end_month}；区间累计
              {money(data.trend.cumulative_total)}为查询区间累计，不是项目全生命周期累计。
            </p>
            {data.trend.monthly_items.map((item) => (
              <div key={item.month} className="text-xs">
                {item.month}：材料 {money(item.material_cost)} · 人工费 {money(item.labor_cost)} ·
                综合 {money(item.actual_cost)}
                {item.month_increase ? ` · 成本增加，建议核查` : ""}
              </div>
            ))}
          </section>
        </article>
      )}
    </section>
  );
}
