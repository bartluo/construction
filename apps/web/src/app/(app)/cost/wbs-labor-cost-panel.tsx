"use client";

import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { DataTable } from "@/components/ui/data-table";
import { StatusBadge } from "@/components/ui/status-badge";
import {
  describeApiError,
  getLaborAllocationSummary,
  type ProjectLaborAllocationSummary,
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
 * WBS 施工任务人工费实际成本来源明细（P1-INTEGRATION-021）。
 *
 * 只展示由已确认人工费支出分摊产生的任务人工费实际成本；来源已变更的分摊记录单独标记，
 * 且不计入任务实际成本。本面板只读，不修改 WBS 计划数据。
 */
export function WbsLaborCostPanel({ projectId }: WbsLaborCostPanelProps) {
  const [state, setState] = useState<LoadState<ProjectLaborAllocationSummary>>({ phase: "idle" });
  const [reloadToken, setReloadToken] = useState(0);

  useEffect(() => {
    setState({ phase: "idle" });
  }, [projectId]);

  useEffect(() => {
    if (!projectId) return;
    let current = true;
    setState({ phase: "loading" });
    getLaborAllocationSummary(projectId)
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
    function onAllocated(event: Event) {
      const detail = (event as CustomEvent<{ projectId?: string }>).detail;
      if (detail?.projectId === projectId) setReloadToken((value) => value + 1);
    }
    window.addEventListener("labor-cost-allocations-updated", onAllocated);
    return () => window.removeEventListener("labor-cost-allocations-updated", onAllocated);
  }, [projectId]);

  const data = state.phase === "ready" ? state.data : null;
  const tasks = data?.tasks ?? [];

  return (
    <section aria-label="WBS 任务人工费实际成本" className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="text-lg font-semibold">WBS 任务人工费实际成本</h2>
        <Button type="button" variant="outline" onClick={() => setReloadToken((v) => v + 1)}>
          刷新
        </Button>
      </div>
      <p className="text-xs text-muted-foreground">
        只统计已确认人工费支出经用户显式分摊后形成的任务人工费实际成本；未确认支出、未分摊余额与
        来源已变更的分摊记录都不计入。数据仅保存在服务进程内存，重启后丢失。
      </p>
      {data ? (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-lg border p-3">
            <div className="text-xs text-muted-foreground">已确认人工费支出</div>
            <div className="text-xl font-semibold">{money(data.confirmed_labor_expense_amount)}</div>
          </div>
          <div className="rounded-lg border p-3">
            <div className="text-xs text-muted-foreground">已分摊金额</div>
            <div className="text-xl font-semibold">{money(data.allocated_amount)}</div>
          </div>
          <div className="rounded-lg border p-3">
            <div className="text-xs text-muted-foreground">未分摊余额</div>
            <div className="text-xl font-semibold">{money(data.unallocated_amount)}</div>
          </div>
          <div className="rounded-lg border p-3">
            <div className="text-xs text-muted-foreground">分摊记录数</div>
            <div className="text-xl font-semibold">{data.allocation_count} 条</div>
          </div>
        </div>
      ) : null}
      <DataTable
        rows={tasks}
        rowKey={(task) => task.wbs_task_id}
        isLoading={state.phase === "loading"}
        error={state.phase === "error" ? new Error(state.message) : null}
        onRetry={() => setReloadToken((value) => value + 1)}
        emptyTitle="暂无 WBS 任务人工费成本"
        emptyDescription="在人工费 WBS 分摊中提交分摊后，任务人工费实际成本会显示在这里"
        columns={[
          {
            key: "task",
            header: "WBS 任务",
            render: (task) => `${task.wbs_task_code} ${task.wbs_task_name}`,
          },
          {
            key: "actual_labor_cost",
            header: "人工费实际成本",
            align: "right",
            render: (task) => money(task.actual_labor_cost),
          },
          { key: "line_count", header: "分摊笔数", align: "right" },
          {
            key: "sources",
            header: "成本来源明细",
            render: (task) => (
              <span className="flex flex-col gap-1 text-xs">
                {task.lines.map((line) => (
                  <span key={line.allocation_id} className="flex items-center gap-1">
                    <span>
                      {line.expense_code} · {money(line.amount)} 元
                      {line.wage_code ? ` · 工资 ${line.wage_code}` : ""}
                    </span>
                    {line.source_changed ? <StatusBadge label="来源已变更" tone="danger" /> : null}
                  </span>
                ))}
              </span>
            ),
          },
        ]}
      />
    </section>
  );
}
