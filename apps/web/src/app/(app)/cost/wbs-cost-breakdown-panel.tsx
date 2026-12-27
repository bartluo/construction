"use client";

import { useEffect, useMemo, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { DataTable } from "@/components/ui/data-table";
import { StatusBadge } from "@/components/ui/status-badge";
import {
  describeApiError,
  getWbsCostBreakdown,
  type WbsCostBreakdown,
  type WbsCostBreakdownLine,
  type WbsCostCategory,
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
  | { phase: "ready"; data: WbsCostBreakdown }
  | { phase: "error"; message: string };

type CategoryFilter = "all" | WbsCostCategory;
type SortOrder = "asc" | "desc";

const FILTER_OPTIONS: Array<{ value: CategoryFilter; label: string }> = [
  { value: "all", label: "全部成本" },
  { value: "material", label: "材料费" },
  { value: "labor", label: "人工费" },
  { value: "subcontract", label: "专业分包费" },
];

interface WbsCostBreakdownPanelProps {
  projectId: string;
  taskId: string;
  taskCode: string;
  taskName: string;
  onClose: () => void;
}

function statusTone(status: string): "success" | "warning" | "danger" {
  if (status === "valid") return "success";
  if (status === "corrected" || status === "reversed") return "warning";
  return "danger";
}

/**
 * WBS 节点综合实际成本明细穿透（P1-INTEGRATION-045）。
 *
 * 只读展示该节点直接归属的材料费、人工费与专业分包费明细，每条保留各自来源记录标识；
 * 后代汇总与项目级已分配 / 未分配金额单独展示，不并入直接明细。切换项目或节点时清空旧结果，
 * 并通过请求序号丢弃迟到的旧响应，防止异步结果串项目、串节点。
 */
export function WbsCostBreakdownPanel({
  projectId,
  taskId,
  taskCode,
  taskName,
  onClose,
}: WbsCostBreakdownPanelProps) {
  const [state, setState] = useState<LoadState>({ phase: "idle" });
  const [reloadToken, setReloadToken] = useState(0);
  const [filter, setFilter] = useState<CategoryFilter>("all");
  const [sortOrder, setSortOrder] = useState<SortOrder>("asc");
  const requestSeq = useRef(0);

  useEffect(() => {
    setState({ phase: "idle" });
    setFilter("all");
    setSortOrder("asc");
    requestSeq.current += 1;
  }, [projectId, taskId]);

  useEffect(() => {
    if (!projectId || !taskId) return;
    const seq = (requestSeq.current += 1);
    setState({ phase: "loading" });
    getWbsCostBreakdown(projectId, taskId)
      .then((result) => {
        if (seq === requestSeq.current) setState({ phase: "ready", data: result.data });
      })
      .catch((cause: unknown) => {
        if (seq === requestSeq.current) {
          setState({ phase: "error", message: describeApiError(cause).description });
        }
      });
  }, [projectId, taskId, reloadToken]);

  const data = state.phase === "ready" ? state.data : null;
  const lines = useMemo(() => {
    const source = data?.lines ?? [];
    const visible = filter === "all" ? source : source.filter((line) => line.category === filter);
    const direction = sortOrder === "asc" ? 1 : -1;
    return [...visible].sort((left, right) => {
      // 业务日期不可用的行固定排在末尾，不伪装为正常日期参与排序
      const leftMissing = left.business_date_status !== "ok" || !left.business_date;
      const rightMissing = right.business_date_status !== "ok" || !right.business_date;
      if (leftMissing !== rightMissing) return leftMissing ? 1 : -1;
      if (!leftMissing && left.business_date !== right.business_date) {
        return left.business_date < right.business_date ? -direction : direction;
      }
      return left.source_code.localeCompare(right.source_code) * direction;
    });
  }, [data, filter, sortOrder]);

  const unavailable = (data?.sources ?? []).filter((item) => !item.available);

  return (
    <div aria-label="节点综合成本明细穿透" className="rounded-lg border p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-medium">
          节点成本穿透：{taskCode} {taskName}
        </h3>
        <div className="flex items-center gap-2">
          <Button
            type="button"
            variant="outline"
            aria-label="刷新节点成本穿透"
            onClick={() => setReloadToken((value) => value + 1)}
          >
            刷新明细
          </Button>
          <Button type="button" variant="outline" onClick={onClose}>
            关闭穿透
          </Button>
        </div>
      </div>

      {state.phase === "error" ? (
        <div aria-label="节点成本穿透失败" className="mt-3 rounded border p-3 text-sm">
          <p>节点成本明细加载失败：{state.message}</p>
          <Button type="button" variant="outline" className="mt-2" onClick={() => setReloadToken((v) => v + 1)}>
            重试
          </Button>
        </div>
      ) : null}

      {data ? (
        <>
          <p className="mt-1 text-xs text-muted-foreground">{data.rule}</p>
          <dl className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1 text-sm md:grid-cols-4">
            <div>
              <dt className="text-muted-foreground">材料直接成本合计</dt>
              <dd>{money(data.totals.direct_material_cost)}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">人工直接成本合计</dt>
              <dd>{money(data.totals.direct_labor_cost)}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">专业分包费直接成本合计</dt>
              <dd>{money(data.totals.direct_subcontract_cost)}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">节点直接实际成本合计</dt>
              <dd>{money(data.totals.direct_actual_cost)}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">后代材料成本</dt>
              <dd>{money(data.totals.descendant_material_cost)}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">后代人工费</dt>
              <dd>{money(data.totals.descendant_labor_cost)}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">后代专业分包费</dt>
              <dd>{money(data.totals.descendant_subcontract_cost)}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">后代成本合计（不计入直接）</dt>
              <dd>{money(data.totals.descendant_actual_cost)}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">项目已分配成本</dt>
              <dd>{money(data.project_wbs_allocated_cost)}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">项目未分配成本</dt>
              <dd>{money(data.project_wbs_unallocated_cost)}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">项目综合实际成本</dt>
              <dd>{money(data.project_actual_cost)}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">金额核对</dt>
              <dd>
                {data.totals.direct_balanced && data.project_consistent ? (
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
                aria-label={`按${option.label}筛选`}
                onClick={() => setFilter(option.value)}
              >
                {option.label}
              </Button>
            ))}
            <Button
              type="button"
              variant="outline"
              aria-label="按业务日期切换排序"
              onClick={() => setSortOrder((value) => (value === "asc" ? "desc" : "asc"))}
            >
              业务日期{sortOrder === "asc" ? "升序" : "降序"}
            </Button>
          </div>

          <DataTable
            className="mt-2"
            caption="节点直接成本明细"
            rows={lines}
            rowKey={(line) => `${line.category}-${line.source_record_id}`}
            isLoading={state.phase === "loading"}
            emptyTitle="该节点暂无直接成本明细"
            emptyDescription="本节点没有直接归属的材料、人工费或专业分包费记录"
            columns={[
              { key: "category", header: "成本类型", render: (line) => line.category_label },
              {
                key: "business_date",
                header: "业务日期",
                render: (line: WbsCostBreakdownLine) => {
                  if (line.business_date_status === "ok" && line.business_date) {
                    return line.business_date;
                  }
                  return (
                    <StatusBadge
                      label={line.business_date_status === "invalid" ? "业务日期不可解析" : "业务日期不可用"}
                      tone="danger"
                    />
                  );
                },
              },
              {
                key: "allocation_created_at",
                header: "分摊登记时间",
                render: (line: WbsCostBreakdownLine) =>
                  line.allocation_created_at ? line.allocation_created_at : "—",
              },
              {
                key: "source",
                header: "来源编号 / 名称",
                render: (line: WbsCostBreakdownLine) => (
                  <span className="flex flex-col text-xs">
                    <span>{line.source_code || "—"}</span>
                    <span className="text-muted-foreground">{line.source_name || "—"}</span>
                  </span>
                ),
              },
              { key: "amount", header: "金额", align: "right", render: (line) => money(line.amount) },
              {
                key: "status",
                header: "有效状态",
                render: (line) => (
                  <StatusBadge label={line.valid_status_label} tone={statusTone(line.valid_status)} />
                ),
              },
              {
                key: "record",
                header: "来源记录标识",
                render: (line: WbsCostBreakdownLine) => (
                  <span className="flex flex-col text-xs text-muted-foreground">
                    <span>{line.source_record_id}</span>
                    {line.note ? <span>{line.note}</span> : null}
                  </span>
                ),
              },
            ]}
          />

          <h4 className="mt-3 text-sm font-medium">后代节点成本（单独汇总，不计入直接明细）</h4>
          <DataTable
            rows={data.descendants}
            rowKey={(node) => node.wbs_task_id}
            isLoading={false}
            emptyTitle="该节点没有后代节点"
            emptyDescription="直接明细即为该节点全部成本"
            columns={[
              {
                key: "task",
                header: "后代任务",
                render: (node) => `${node.wbs_task_code} ${node.wbs_task_name}`,
              },
              {
                key: "material",
                header: "材料合计",
                align: "right",
                render: (node) => money(node.total_material_cost),
              },
              {
                key: "labor",
                header: "人工费合计",
                align: "right",
                render: (node) => money(node.total_labor_cost),
              },
              {
                key: "subcontract",
                header: "专业分包费合计",
                align: "right",
                render: (node) => money(node.total_subcontract_cost),
              },
              {
                key: "actual",
                header: "含下级实际成本合计",
                align: "right",
                render: (node) => money(node.total_actual_cost),
              },
            ]}
          />
        </>
      ) : null}
    </div>
  );
}
