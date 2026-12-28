"use client";

import { useEffect, useMemo, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { DataTable } from "@/components/ui/data-table";
import { StatusBadge } from "@/components/ui/status-badge";
import {
  describeApiError,
  getUnallocatedCostBreakdown,
  type UnallocatedCategory,
  type UnallocatedCategorySummary,
  type UnallocatedCostBreakdown,
  type UnallocatedCostLine,
} from "@/lib/api-client";

function money(value: string | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  const amount = Number(value);
  if (!Number.isFinite(amount)) return value;
  return amount.toLocaleString("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

type LoadState =
  | { phase: "idle" }
  | { phase: "loading" }
  | { phase: "ready"; data: UnallocatedCostBreakdown }
  | { phase: "error"; message: string };

type CategoryFilter = "all" | UnallocatedCategory;

const FILTER_OPTIONS: Array<{ value: CategoryFilter; label: string }> = [
  { value: "all", label: "全部类别" },
  { value: "material", label: "材料费" },
  { value: "labor", label: "人工费" },
  { value: "subcontract", label: "专业分包费" },
];

interface UnallocatedCostBreakdownPanelProps {
  projectId: string;
  onClose?: () => void;
}

function statusTone(status: string): "success" | "warning" | "danger" {
  if (status === "valid") return "success";
  if (status === "corrected" || status === "reversed") return "warning";
  return "danger";
}

/**
 * 项目级 WBS 未分配实际成本明细穿透（P1-INTEGRATION-047）。
 *
 * 只读展示没有有效 WBS 归属的三类来源记录（材料 / 人工费 / 专业分包费），每条保留真实业务凭据
 * 与未分配原因；项目未分配总额、分类金额与守恒核对独立展示。切换项目时清空旧结果并通过请求
 * 序号丢弃迟到的旧响应；分类筛选只影响返回的明细，汇总金额始终基于完整数据。
 */
export function UnallocatedCostBreakdownPanel({
  projectId,
  onClose,
}: UnallocatedCostBreakdownPanelProps) {
  const [state, setState] = useState<LoadState>({ phase: "idle" });
  const [reloadToken, setReloadToken] = useState(0);
  const [filter, setFilter] = useState<CategoryFilter>("all");
  const requestSeq = useRef(0);

  useEffect(() => {
    setState({ phase: "idle" });
    setFilter("all");
    requestSeq.current += 1;
  }, [projectId]);

  useEffect(() => {
    if (!projectId) return;
    const seq = (requestSeq.current += 1);
    setState({ phase: "loading" });
    getUnallocatedCostBreakdown(projectId)
      .then((result) => {
        if (seq === requestSeq.current) setState({ phase: "ready", data: result.data });
      })
      .catch((cause: unknown) => {
        if (seq === requestSeq.current) {
          setState({ phase: "error", message: describeApiError(cause).description });
        }
      });
  }, [projectId, reloadToken]);

  const data = state.phase === "ready" ? state.data : null;
  const lines = useMemo(() => {
    const source = data?.lines ?? [];
    if (filter === "all") return source;
    return source.filter((line) => line.category === filter);
  }, [data, filter]);

  const unavailable = (data?.categories ?? []).filter((item) => !item.available);

  return (
    <div aria-label="WBS 未分配成本明细" className="rounded-lg border p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-medium">WBS 未分配成本明细</h3>
        <div className="flex items-center gap-2">
          <Button
            type="button"
            variant="outline"
            aria-label="刷新未分配成本明细"
            onClick={() => setReloadToken((value) => value + 1)}
          >
            刷新明细
          </Button>
          {onClose ? (
            <Button type="button" variant="outline" onClick={onClose}>
              关闭未分配明细
            </Button>
          ) : null}
        </div>
      </div>

      {state.phase === "error" ? (
        <div aria-label="未分配成本明细失败" className="mt-3 rounded border p-3 text-sm">
          <p>未分配成本明细加载失败：{state.message}</p>
          <Button
            type="button"
            variant="outline"
            className="mt-2"
            onClick={() => setReloadToken((v) => v + 1)}
          >
            重试
          </Button>
        </div>
      ) : null}

      {state.phase === "loading" ? (
        <p className="mt-3 text-sm text-muted-foreground">未分配成本明细加载中…</p>
      ) : null}

      {data ? (
        <>
          <p className="mt-1 text-xs text-muted-foreground">{data.rule}</p>
          <dl className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1 text-sm md:grid-cols-4">
            <div>
              <dt className="text-muted-foreground">项目未分配成本总额</dt>
              <dd>{money(data.project_wbs_unallocated_cost)}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">材料费未分配</dt>
              <dd>{money(_summary(data, "material")?.unallocated_cost)}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">人工费未分配</dt>
              <dd>{money(_summary(data, "labor")?.unallocated_cost)}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">专业分包费未分配</dt>
              <dd>{money(_summary(data, "subcontract")?.unallocated_cost)}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">项目已分配成本</dt>
              <dd>{money(data.project_wbs_allocated_cost)}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">项目综合实际成本</dt>
              <dd>{money(data.project_actual_cost)}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">来源已变更人工费（不计入有效）</dt>
              <dd>{money(data.source_changed_labor_cost)}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">金额核对</dt>
              <dd>
                {data.project_consistent ? (
                  <StatusBadge label="核对一致" tone="success" />
                ) : (
                  <StatusBadge label="核对不成立" tone="danger" />
                )}
              </dd>
            </div>
          </dl>

          {unavailable.length > 0 ? (
            <div aria-label="部分来源不可用" className="mt-2 rounded border p-2 text-xs">
              {unavailable.map((item) => (
                <p key={item.category}>
                  {item.category_label}来源不可用：{item.reason || "未返回原因"}
                </p>
              ))}
            </div>
          ) : null}

          <div className="mt-3 flex flex-wrap items-center gap-2">
            {FILTER_OPTIONS.map((option) => (
              <Button
                key={option.value}
                type="button"
                variant={filter === option.value ? "default" : "outline"}
                aria-pressed={filter === option.value}
                aria-label={`按${option.label}筛选未分配`}
                onClick={() => setFilter(option.value)}
              >
                {option.label}
              </Button>
            ))}
          </div>

          <DataTable
            className="mt-2"
            caption="未分配成本明细"
            rows={lines}
            rowKey={(line) => `${line.category}-${line.source_record_id}`}
            isLoading={state.phase === "loading"}
            emptyTitle="该类别暂无未分配成本"
            emptyDescription="没有未分配的材料费、人工费或专业分包费记录"
            columns={[
              { key: "category", header: "成本类型", render: (line) => line.category_label },
              {
                key: "business_date",
                header: "业务日期",
                render: (line: UnallocatedCostLine) => {
                  if (line.business_date_status === "ok" && line.business_date) {
                    return line.business_date;
                  }
                  return (
                    <StatusBadge
                      label={
                        line.business_date_status === "invalid"
                          ? "业务日期不可解析"
                          : "业务日期不可用"
                      }
                      tone="danger"
                    />
                  );
                },
              },
              {
                key: "allocation_created_at",
                header: "分摊登记时间",
                render: (line: UnallocatedCostLine) =>
                  line.allocation_created_at ? line.allocation_created_at : "—",
              },
              {
                key: "source",
                header: "来源编号 / 名称",
                render: (line: UnallocatedCostLine) => (
                  <span className="flex flex-col text-xs">
                    <span>{line.source_code || "—"}</span>
                    <span className="text-muted-foreground">{line.source_name || "—"}</span>
                  </span>
                ),
              },
              {
                key: "amount",
                header: "金额",
                align: "right",
                render: (line) => money(line.amount),
              },
              {
                key: "reason",
                header: "未分配原因",
                render: (line: UnallocatedCostLine) => (
                  <span className="flex flex-col text-xs">
                    <span>{line.unallocated_reason_label}</span>
                    <span className="text-muted-foreground">{line.unallocated_reason}</span>
                  </span>
                ),
              },
              {
                key: "status",
                header: "有效状态",
                render: (line: UnallocatedCostLine) => (
                  <StatusBadge label={line.valid_status_label} tone={statusTone(line.valid_status)} />
                ),
              },
              {
                key: "record",
                header: "来源记录标识",
                render: (line: UnallocatedCostLine) => (
                  <span className="flex flex-col text-xs text-muted-foreground">
                    <span>{line.source_record_id}</span>
                    {line.note ? <span>{line.note}</span> : null}
                  </span>
                ),
              },
            ]}
          />
        </>
      ) : null}
    </div>
  );
}

function _summary(
  data: UnallocatedCostBreakdown,
  category: UnallocatedCategory,
): UnallocatedCategorySummary | undefined {
  return data.categories.find((item) => item.category === category);
}
