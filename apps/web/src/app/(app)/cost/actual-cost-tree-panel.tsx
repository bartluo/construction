"use client";

import { useEffect, useMemo, useState } from "react";

import { Button } from "@/components/ui/button";
import { DataTable } from "@/components/ui/data-table";
import { StatusBadge } from "@/components/ui/status-badge";
import {
  describeApiError,
  getActualCostTree,
  type ActualCostNode,
  type ActualCostTree,
} from "@/lib/api-client";
import { ProjectCostLedgerPanel } from "./project-cost-ledger-panel";
import { SubcontractWbsAllocationPanel } from "./subcontract-wbs-allocation-panel";
import { UnallocatedCostBreakdownPanel } from "./unallocated-cost-breakdown-panel";
import { WbsCostBreakdownPanel } from "./wbs-cost-breakdown-panel";

function money(value: string | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  const amount = Number(value);
  if (!Number.isFinite(amount)) return value;
  return amount.toLocaleString("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

type LoadState<T> =
  | { phase: "idle" }
  | { phase: "loading" }
  | { phase: "ready"; data: T }
  | { phase: "error"; message: string };

interface ActualCostTreePanelProps {
  projectId: string;
}

/**
 * WBS 项目实际成本综合树（P1-INTEGRATION-023 / 043）。
 *
 * 把材料实际消耗成本净额（018/019 归集与冲正）、有效人工费实际成本（021 分摊）与已确认
 * 专业分包费（043，成本模块专业分包费科目且已确认的支出）按同一项目的 WBS 层级统一展示。
 * 金额全部使用后端返回值，不在前端重新计算；项目总额来自后端记录净额，不是各节点合计之和。
 * 专业分包费的 WBS 归属只来自用户在「专业分包费 WBS 归集」中显式提交的归集记录（044），
 * 没有归集记录的部分保留为项目级未分配金额。
 */
export function ActualCostTreePanel({ projectId }: ActualCostTreePanelProps) {
  const [state, setState] = useState<LoadState<ActualCostTree>>({ phase: "idle" });
  const [reloadToken, setReloadToken] = useState(0);
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set());
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [showUnallocated, setShowUnallocated] = useState(false);
  const [showLedger, setShowLedger] = useState(false);

  useEffect(() => {
    setState({ phase: "idle" });
    setCollapsed(new Set());
    setSelectedId(null);
    setShowUnallocated(false);
    setShowLedger(false);
  }, [projectId]);

  useEffect(() => {
    if (!projectId) return;
    let current = true;
    setState({ phase: "loading" });
    getActualCostTree(projectId)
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

  useEffect(() => {
    function onCostChanged(event: Event) {
      const payload = (event as CustomEvent<{ projectId?: string }>).detail;
      if (payload?.projectId === projectId) setReloadToken((value) => value + 1);
    }
    const events = [
      "labor-cost-allocations-updated",
      "material-cost-allocations-updated",
      "subcontract-wbs-allocations-updated",
    ];
    for (const name of events) window.addEventListener(name, onCostChanged);
    return () => {
      for (const name of events) window.removeEventListener(name, onCostChanged);
    };
  }, [projectId]);

  const data = state.phase === "ready" ? state.data : null;
  const { rows, hiddenCount } = useMemo(() => {
    if (data === null) return { rows: [] as ActualCostNode[], hiddenCount: 0 };
    const byParent = new Map<string | null, ActualCostNode[]>();
    const known = new Set(data.nodes.map((node) => node.wbs_task_id));
    for (const node of data.nodes) {
      const parent = node.parent_id !== null && known.has(node.parent_id) ? node.parent_id : null;
      byParent.set(parent, [...(byParent.get(parent) ?? []), node]);
    }
    const visible: ActualCostNode[] = [];
    let hidden = 0;
    const walk = (parent: string | null, parentCollapsed: boolean) => {
      for (const node of byParent.get(parent) ?? []) {
        const isCollapsed = parentCollapsed || collapsed.has(node.wbs_task_id);
        if (parentCollapsed) hidden += 1;
        else visible.push(node);
        walk(node.wbs_task_id, isCollapsed);
      }
    };
    walk(null, false);
    return { rows: visible, hiddenCount: hidden };
  }, [data, collapsed]);

  const selected = data?.nodes.find((node) => node.wbs_task_id === selectedId) ?? null;
  const childCount = (taskId: string) =>
    data?.nodes.filter((node) => node.parent_id === taskId).length ?? 0;

  function toggle(taskId: string) {
    setCollapsed((current) => {
      const next = new Set(current);
      if (next.has(taskId)) next.delete(taskId);
      else next.add(taskId);
      return next;
    });
  }

  return (
    <section aria-label="WBS 项目实际成本综合树" className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="text-lg font-semibold">WBS 项目实际成本综合树（材料 + 人工费 + 专业分包费）</h2>
        <Button type="button" variant="outline" onClick={() => setReloadToken((v) => v + 1)}>
          刷新
        </Button>
        {hiddenCount > 0 ? (
          <span className="text-xs text-muted-foreground">已收起 {hiddenCount} 个子任务</span>
        ) : null}
      </div>
      <p aria-label="综合成本口径说明" className="text-xs text-muted-foreground">
        {data
          ? data.total_rule
          : "项目综合实际成本总额 = 材料实际成本净额 + 有效人工费实际成本 + 已确认专业分包费；直接成本、后代成本、含下级合计是三种口径，不能相加。"}
      </p>
      {data ? (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          <div className="rounded-lg border p-3">
            <div className="text-xs text-muted-foreground">项目综合实际成本总额</div>
            <div className="text-xl font-semibold">{money(data.project_actual_cost)}</div>
          </div>
          <div className="rounded-lg border p-3">
            <div className="text-xs text-muted-foreground">材料实际成本（净额）</div>
            <div className="text-xl font-semibold">{money(data.project_material_cost)}</div>
          </div>
          <div className="rounded-lg border p-3">
            <div className="text-xs text-muted-foreground">人工费实际成本（有效分摊）</div>
            <div className="text-xl font-semibold">{money(data.project_labor_cost)}</div>
          </div>
          <div className="rounded-lg border p-3">
            <div className="text-xs text-muted-foreground">专业分包费（已确认支出）</div>
            <div className="text-xl font-semibold">{money(data.project_subcontract_cost)}</div>
            <div className="text-xs text-muted-foreground">
              {data.confirmed_subcontract_expense_count} 笔已确认支出
            </div>
          </div>
          <div className="rounded-lg border p-3">
            <div className="text-xs text-muted-foreground">WBS 已分配材料成本</div>
            <div className="text-xl font-semibold">
              {money(data.wbs_allocated_material_cost)}
            </div>
          </div>
        </div>
      ) : null}
      {data ? (
        <div
          aria-label="WBS 未分配专业分包费提示"
          className="rounded-lg border border-dashed p-3 text-sm"
        >
          <div className="font-medium">
            WBS 未分配专业分包费 {money(data.wbs_unallocated_subcontract_cost)}（
            {data.wbs_unallocated_subcontract_count} 笔已确认支出）
          </div>
          <p className="mt-1 text-xs text-muted-foreground">{data.subcontract_rule}</p>
          <p className="mt-1 text-xs text-muted-foreground">
            项目专业分包费总额 {money(data.project_subcontract_cost)} = WBS 已归集{" "}
            {money(data.wbs_allocated_subcontract_cost)}（
            {data.wbs_allocated_subcontract_expense_count} 笔）+ WBS 未分配{" "}
            {money(data.wbs_unallocated_subcontract_cost)}；归集不改变项目综合实际成本总额。
            {data.subcontract_conserved ? null : (
              <StatusBadge label="归集金额未守恒，请核对" tone="danger" />
            )}
          </p>
        </div>
      ) : null}
      {data ? (
        <div
          aria-label="WBS 未分配材料成本提示"
          className="rounded-lg border border-dashed p-3 text-sm"
        >
          <div className="font-medium">
            WBS 未分配材料成本 {money(data.wbs_unallocated_material_cost)}（
            {data.wbs_unallocated_material_count} 条归集记录）
          </div>
          <p className="mt-1 text-xs text-muted-foreground">{data.unallocated_rule}</p>
          <p className="mt-1 text-xs text-muted-foreground">
            项目材料总额 {money(data.project_material_cost)} = WBS 已分配{" "}
            {money(data.wbs_allocated_material_cost)} + WBS 未分配{" "}
            {money(data.wbs_unallocated_material_cost)}；材料冲正{" "}
            {money(data.material_reversed_amount)} 已从净额中扣除。
          </p>
          <p aria-label="WBS 未分配人工费提示" className="mt-1 text-xs">
            WBS 未分配人工费 {money(data.wbs_unallocated_labor_cost)}（
            {data.wbs_unallocated_labor_count} 条有效分摊记录）；项目人工费总额{" "}
            {money(data.project_labor_cost)} = WBS 已分配{" "}
            {money(data.wbs_allocated_labor_cost)} + WBS 未分配{" "}
            {money(data.wbs_unallocated_labor_cost)}；来源已变更{" "}
            {money(data.source_changed_labor_amount)}（{data.source_changed_labor_count} 条）不计入有效成本。
          </p>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <Button
              type="button"
              variant="outline"
              aria-label="查看 WBS 未分配成本明细"
              onClick={() => setShowUnallocated(true)}
            >
              查看 WBS 未分配成本明细
            </Button>
            <Button
              type="button"
              variant="outline"
              aria-label="查看实际成本综合明细台账"
              onClick={() => setShowLedger(true)}
            >
              查看实际成本综合明细台账
            </Button>
          </div>
        </div>
      ) : null}
      {showUnallocated ? (
        <UnallocatedCostBreakdownPanel
          projectId={projectId}
          onClose={() => setShowUnallocated(false)}
        />
      ) : null}
      {showLedger ? (
        <ProjectCostLedgerPanel
          projectId={projectId}
          onClose={() => setShowLedger(false)}
        />
      ) : null}
      <DataTable
        rows={rows}
        rowKey={(row) => row.wbs_task_id}
        isLoading={state.phase === "loading"}
        error={state.phase === "error" ? new Error(state.message) : null}
        onRetry={() => setReloadToken((value) => value + 1)}
        emptyTitle="暂无 WBS 任务"
        emptyDescription="先在 WBS 任务中建立层级并归集材料成本或分摊人工费，综合成本会显示在这里"
        columns={[
          {
            key: "task",
            header: "WBS 任务",
            render: (row) => {
              const hasChildren = childCount(row.wbs_task_id) > 0;
              const isCollapsed = collapsed.has(row.wbs_task_id);
              return (
                <span
                  className="flex items-center gap-1"
                  style={{ paddingLeft: `${Math.max(row.level - 1, 0) * 16}px` }}
                >
                  {hasChildren ? (
                    <button
                      type="button"
                      aria-label={`${isCollapsed ? "展开" : "收起"}子任务 ${row.wbs_task_code}`}
                      onClick={() => toggle(row.wbs_task_id)}
                    >
                      {isCollapsed ? "▸" : "▾"}
                    </button>
                  ) : null}
                  <button
                    type="button"
                    aria-label={`查看综合成本明细 ${row.wbs_task_code}`}
                    className="text-left underline-offset-2 hover:underline"
                    onClick={() => setSelectedId(row.wbs_task_id)}
                  >
                    {row.wbs_task_code} {row.wbs_task_name}
                  </button>
                </span>
              );
            },
          },
          {
            key: "material",
            header: "直接材料",
            align: "right",
            render: (row) => money(row.direct_material_cost),
          },
          {
            key: "material_descendant",
            header: "子任务材料",
            align: "right",
            render: (row) => money(row.descendant_material_cost),
          },
          {
            key: "material_total",
            header: "材料合计",
            align: "right",
            render: (row) => money(row.total_material_cost),
          },
          {
            key: "labor",
            header: "直接人工费",
            align: "right",
            render: (row) => money(row.direct_labor_cost),
          },
          {
            key: "labor_descendant",
            header: "子任务人工费",
            align: "right",
            render: (row) => money(row.descendant_labor_cost),
          },
          {
            key: "labor_total",
            header: "人工费合计",
            align: "right",
            render: (row) => money(row.total_labor_cost),
          },
          {
            key: "subcontract",
            header: "直接专业分包费",
            align: "right",
            render: (row) => money(row.direct_subcontract_cost),
          },
          {
            key: "subcontract_descendant",
            header: "子任务专业分包费",
            align: "right",
            render: (row) => money(row.descendant_subcontract_cost),
          },
          {
            key: "subcontract_total",
            header: "专业分包费合计",
            align: "right",
            render: (row) => money(row.total_subcontract_cost),
          },
          {
            key: "actual_total",
            header: "含下级实际成本合计",
            align: "right",
            render: (row) => money(row.total_actual_cost),
          },
        ]}
      />
      {selected ? (
        <div aria-label="任务综合成本明细" className="rounded-lg border p-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="font-medium">
              任务成本明细：{selected.wbs_task_code} {selected.wbs_task_name}
            </h3>
            <Button type="button" variant="outline" onClick={() => setSelectedId(null)}>
              关闭明细
            </Button>
          </div>
          <p className="mt-1 text-xs text-muted-foreground">
            直接材料 {money(selected.direct_material_cost)}，子任务材料{" "}
            {money(selected.descendant_material_cost)}，材料合计{" "}
            {money(selected.total_material_cost)}；直接人工费{" "}
            {money(selected.direct_labor_cost)}，子任务人工费{" "}
            {money(selected.descendant_labor_cost)}，人工费合计{" "}
            {money(selected.total_labor_cost)}；直接专业分包费{" "}
            {money(selected.direct_subcontract_cost)}，子任务专业分包费{" "}
            {money(selected.descendant_subcontract_cost)}，专业分包费合计{" "}
            {money(selected.total_subcontract_cost)}。明细只列出直接归属本任务的记录，不含子任务。
          </p>
          <h4 className="mt-3 text-sm font-medium">直接材料成本明细</h4>
          <DataTable
            rows={selected.material_lines}
            rowKey={(line) => line.allocation_id}
            isLoading={false}
            emptyTitle="该任务暂无直接材料成本"
            emptyDescription="本任务没有材料成本归集记录，材料合计来自子任务"
            columns={[
              {
                key: "material",
                header: "材料",
                render: (line) => `${line.material_code} ${line.material_name} ${line.specification}`,
              },
              {
                key: "source",
                header: "来源凭据",
                render: (line) => (
                  <span className="flex flex-col text-xs">
                    <span>
                      日志 {line.log_no}（{line.log_date}）
                    </span>
                    <span>
                      采购 {line.order_code || "—"} · 入库 {line.receipt_id.slice(0, 8)}
                    </span>
                    <span>{line.price_source}</span>
                  </span>
                ),
              },
              {
                key: "quantity",
                header: "数量",
                align: "right",
                render: (line) => `${line.quantity} ${line.unit}`,
              },
              {
                key: "net",
                header: "净额",
                align: "right",
                render: (line) => (
                  <span className="flex flex-col">
                    <span>{money(line.net_amount)}</span>
                    <span className="text-xs text-muted-foreground">
                      归集 {money(line.amount)}
                      {Number(line.reversed_amount) > 0
                        ? ` − 冲正 ${money(line.reversed_amount)}`
                        : ""}
                    </span>
                  </span>
                ),
              },
            ]}
          />
          <h4 className="mt-3 text-sm font-medium">直接人工费明细</h4>
          <DataTable
            rows={selected.labor_lines}
            rowKey={(line) => line.allocation_id}
            isLoading={false}
            emptyTitle="该任务暂无直接人工费"
            emptyDescription="本任务没有人工费分摊记录，人工费合计来自子任务"
            columns={[
              {
                key: "expense",
                header: "成本支出",
                render: (line) => `${line.expense_code} ${line.expense_name}`,
              },
              { key: "amount", header: "分摊金额", align: "right", render: (line) => money(line.amount) },
              {
                key: "source",
                header: "来源",
                render: (line) => (
                  <span className="flex flex-col gap-1 text-xs">
                    {line.wage_code ? `工资 ${line.wage_code}` : "非工资来源"}
                    {line.note ? <span>{line.note}</span> : null}
                    {line.status === "source_changed" ? (
                      <StatusBadge label="来源已变更，不计入有效成本" tone="danger" />
                    ) : (
                      <StatusBadge label="有效" tone="success" />
                    )}
                  </span>
                ),
              },
            ]}
          />
          <h4 className="mt-3 text-sm font-medium">直接专业分包费明细</h4>
          <DataTable
            rows={selected.subcontract_lines}
            rowKey={(line) => line.allocation_id}
            isLoading={false}
            emptyTitle="该任务暂无直接专业分包费"
            emptyDescription="本任务没有专业分包费归集记录，专业分包费合计来自子任务"
            columns={[
              {
                key: "expense",
                header: "成本支出",
                render: (line) => `${line.expense_code} ${line.expense_name}`,
              },
              {
                key: "amount",
                header: "归集金额",
                align: "right",
                render: (line) => money(line.amount),
              },
              {
                key: "source",
                header: "来源",
                render: (line) => (
                  <span className="flex flex-col gap-1 text-xs">
                    <span>
                      {line.spent_on} · {line.payee || "未填写收款方"}
                    </span>
                    <span>{line.allocation_operation === "reallocate" ? "归集更正" : "首次归集"}</span>
                    {line.corrected ? <StatusBadge label="支出已更正，按更正后金额" tone="warning" /> : null}
                  </span>
                ),
              },
            ]}
          />
          <WbsCostBreakdownPanel
            projectId={projectId}
            taskId={selected.wbs_task_id}
            taskCode={selected.wbs_task_code}
            taskName={selected.wbs_task_name}
            onClose={() => setSelectedId(null)}
          />
        </div>
      ) : null}
      <SubcontractWbsAllocationPanel projectId={projectId} nodes={data?.nodes ?? []} />
    </section>
  );
}
