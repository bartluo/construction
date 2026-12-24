"use client";

import { useEffect, useMemo, useState } from "react";

import { Button } from "@/components/ui/button";
import { DataTable } from "@/components/ui/data-table";
import { StatusBadge } from "@/components/ui/status-badge";
import {
  describeApiError,
  getLaborCostTree,
  getWbsLaborCost,
  type WbsLaborCostSummary,
  type WbsLaborCostTree,
} from "@/lib/api-client";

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

interface WbsLaborCostPanelProps {
  projectId: string;
}

/**
 * WBS 施工任务人工费成本树形汇总（P1-INTEGRATION-022，基于 P1-INTEGRATION-021 分摊记录）。
 *
 * 按 WBS parent_id 层级展示，每个任务区分「直接成本」「子任务成本」「含下级合计」三种口径，
 * 三者不可相加；来源已变更的分摊记录不计入有效成本但保留在明细中并明确标记。
 * 本面板只读，不修改分摊记录或 WBS 计划数据。
 */
export function WbsLaborCostPanel({ projectId }: WbsLaborCostPanelProps) {
  const [state, setState] = useState<LoadState<WbsLaborCostTree>>({ phase: "idle" });
  const [reloadToken, setReloadToken] = useState(0);
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set());
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<LoadState<WbsLaborCostSummary>>({ phase: "idle" });

  useEffect(() => {
    setState({ phase: "idle" });
    setCollapsed(new Set());
    setSelectedId(null);
    setDetail({ phase: "idle" });
  }, [projectId]);

  useEffect(() => {
    if (!projectId) return;
    let current = true;
    setState({ phase: "loading" });
    getLaborCostTree(projectId)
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
    if (!projectId || selectedId === null) return;
    let current = true;
    setDetail({ phase: "loading" });
    getWbsLaborCost(projectId, selectedId)
      .then((result) => {
        if (current) setDetail({ phase: "ready", data: result.data });
      })
      .catch((cause: unknown) => {
        if (current) setDetail({ phase: "error", message: describeApiError(cause).description });
      });
    return () => {
      current = false;
    };
  }, [projectId, selectedId, reloadToken]);

  useEffect(() => {
    function onAllocated(event: Event) {
      const payload = (event as CustomEvent<{ projectId?: string }>).detail;
      if (payload?.projectId === projectId) setReloadToken((value) => value + 1);
    }
    window.addEventListener("labor-cost-allocations-updated", onAllocated);
    return () => window.removeEventListener("labor-cost-allocations-updated", onAllocated);
  }, [projectId]);

  const data = state.phase === "ready" ? state.data : null;
  /** 按 parent_id 展开为可见行：被收起任务的后代不显示，但金额仍计入父任务合计。 */
  const { rows, hiddenCount } = useMemo(() => {
    if (data === null) return { rows: [] as WbsLaborCostSummary[], hiddenCount: 0 };
    const byParent = new Map<string | null, WbsLaborCostSummary[]>();
    const known = new Set(data.nodes.map((node) => node.wbs_task_id));
    for (const node of data.nodes) {
      const parent = node.parent_id !== null && known.has(node.parent_id) ? node.parent_id : null;
      byParent.set(parent, [...(byParent.get(parent) ?? []), node]);
    }
    const visible: WbsLaborCostSummary[] = [];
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
    <section aria-label="WBS 任务人工费实际成本" className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="text-lg font-semibold">WBS 任务人工费成本树形汇总</h2>
        <Button type="button" variant="outline" onClick={() => setReloadToken((v) => v + 1)}>
          刷新
        </Button>
        {hiddenCount > 0 ? (
          <span className="text-xs text-muted-foreground">已收起 {hiddenCount} 个子任务</span>
        ) : null}
      </div>
      <p aria-label="树形汇总口径说明" className="text-xs text-muted-foreground">
        只统计已确认人工费支出经用户显式分摊后形成的有效成本，来源已变更的分摊记录不计入。
        直接成本、子任务成本、含下级合计是三种口径，不能相加：含下级合计已经包含子任务成本；
        项目人工费成本以有效分摊记录合计为准，不能对各任务含下级合计求和。
      </p>
      {data ? (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-lg border p-3">
            <div className="text-xs text-muted-foreground">项目人工费成本（有效分摊合计）</div>
            <div className="text-xl font-semibold">{money(data.project_labor_cost)}</div>
          </div>
          <div className="rounded-lg border p-3">
            <div className="text-xs text-muted-foreground">有效分摊记录数</div>
            <div className="text-xl font-semibold">{data.valid_allocation_count} 条</div>
          </div>
          <div className="rounded-lg border p-3">
            <div className="text-xs text-muted-foreground">来源异常记录数</div>
            <div className="text-xl font-semibold">{data.source_changed_count} 条</div>
          </div>
          <div className="rounded-lg border p-3">
            <div className="text-xs text-muted-foreground">来源异常金额（不计入成本）</div>
            <div className="text-xl font-semibold">{money(data.source_changed_amount)}</div>
          </div>
        </div>
      ) : null}
      <DataTable
        rows={rows}
        rowKey={(row) => row.wbs_task_id}
        isLoading={state.phase === "loading"}
        error={state.phase === "error" ? new Error(state.message) : null}
        onRetry={() => setReloadToken((value) => value + 1)}
        emptyTitle="暂无 WBS 任务"
        emptyDescription="先在 WBS 任务中建立层级并提交人工费分摊，树形成本会显示在这里"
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
                    aria-label={`查看任务成本 ${row.wbs_task_code}`}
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
            key: "direct_labor_cost",
            header: "直接成本",
            align: "right",
            render: (row) => money(row.direct_labor_cost),
          },
          {
            key: "descendant_labor_cost",
            header: "子任务成本",
            align: "right",
            render: (row) => money(row.descendant_labor_cost),
          },
          {
            key: "total_labor_cost",
            header: "含下级合计",
            align: "right",
            render: (row) => money(row.total_labor_cost),
          },
          {
            key: "total_allocation_count",
            header: "有效分摊记录",
            align: "right",
            render: (row) => `${row.total_allocation_count} 条`,
          },
        ]}
      />
      {selected ? (
        <div aria-label="任务直接分摊明细" className="rounded-lg border p-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="font-medium">
              任务直接分摊明细：{selected.wbs_task_code} {selected.wbs_task_name}
            </h3>
            <Button type="button" variant="outline" onClick={() => setSelectedId(null)}>
              关闭明细
            </Button>
          </div>
          <p className="mt-1 text-xs text-muted-foreground">
            只列出直接分摊到本任务的分摊记录（不含子任务）；直接成本 {money(selected.direct_labor_cost)}，
            子任务成本 {money(selected.descendant_labor_cost)}，含下级合计 {money(selected.total_labor_cost)}。
          </p>
          {detail.phase === "error" ? (
            <p role="alert" className="mt-2 text-sm text-destructive">
              加载任务明细失败：{detail.message}
              <Button type="button" variant="outline" onClick={() => setReloadToken((v) => v + 1)}>
                重试
              </Button>
            </p>
          ) : detail.phase === "ready" ? (
            <DataTable
              rows={detail.data.lines}
              rowKey={(line) => line.allocation_id}
              isLoading={false}
              emptyTitle="该任务暂无直接分摊记录"
              emptyDescription="本任务没有直接分摊的人工费成本，含下级合计来自子任务"
              columns={[
                { key: "expense", header: "成本支出", render: (line) => `${line.expense_code} ${line.expense_name}` },
                { key: "amount", header: "分摊金额", align: "right", render: (line) => money(line.amount) },
                {
                  key: "source",
                  header: "来源",
                  render: (line) => (
                    <span className="flex flex-col gap-1 text-xs">
                      {line.wage_code ? `工资 ${line.wage_code}` : "非工资来源"}
                      {line.note ? <span>{line.note}</span> : null}
                      {line.source_changed ? (
                        <StatusBadge label="来源已变更，不计入有效成本" tone="danger" />
                      ) : (
                        <StatusBadge label="有效" tone="success" />
                      )}
                    </span>
                  ),
                },
              ]}
            />
          ) : (
            <p className="mt-2 text-sm text-muted-foreground">正在加载任务直接分摊明细…</p>
          )}
        </div>
      ) : null}
    </section>
  );
}
