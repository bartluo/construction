"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { StatusBadge } from "@/components/ui/status-badge";
import {
  createAllocation,
  describeApiError,
  getOutboundSources,
  getReceiptAllocationSummary,
  getReceiptUsageDestinations,
  getSiteLogMaterialTrace,
  toApiClientError,
  type AllocationSourceTrace,
  type AllocationTotals,
  type AllocationView,
  type InboundCandidate,
  type OutboundSources,
  type ReceiptAllocationSummary,
  type ReceiptUsageDestinations,
  type SiteLogTrace,
  type UsageLinkTrace,
  type UsageTrace,
} from "@/lib/api-client";

/** 数量展示：后端已按三位小数聚合，这里只做空值兜底，不改写口径。 */
export function formatTraceQuantity(value: string | null | undefined, unit: string): string {
  if (value === null || value === undefined || value === "") return "未登记";
  return unit ? `${value} ${unit}` : value;
}

function siteLogHref(projectId: string, logId: string): string {
  return `/site-logs?projectId=${encodeURIComponent(projectId)}&logId=${encodeURIComponent(logId)}`;
}

function receiptHref(projectId: string, receiptId: string): string {
  return `/materials?projectId=${encodeURIComponent(projectId)}&receiptId=${encodeURIComponent(receiptId)}`;
}

function orderHref(projectId: string, orderId: string): string {
  return `/procurement?projectId=${encodeURIComponent(projectId)}&orderId=${encodeURIComponent(orderId)}`;
}

type PanelState<T> =
  | { phase: "loading" }
  | { phase: "ready"; data: T }
  | { phase: "error"; message: string };

function useTraceQuery<T>(
  projectId: string,
  key: string,
  load: () => Promise<{ data: T }>,
): PanelState<T> {
  const [state, setState] = useState<PanelState<T>>({ phase: "loading" });
  useEffect(() => {
    if (!projectId || !key) {
      setState({ phase: "error", message: "缺少项目或记录标识，无法查询追溯信息。" });
      return;
    }
    // 项目切换或组件卸载后丢弃迟到响应，避免旧项目数据覆盖新项目。
    let current = true;
    setState({ phase: "loading" });
    load()
      .then((result) => {
        if (current) setState({ phase: "ready", data: result.data });
      })
      .catch((cause: unknown) => {
        if (current) setState({ phase: "error", message: describeApiError(cause).description });
      });
    return () => {
      current = false;
    };
    // load 依赖 projectId/key，闭包内容随之变化，无需列入依赖。
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId, key]);
  return state;
}

function Shell({
  label,
  children,
}: {
  label: string;
  children: React.ReactNode;
}) {
  return (
    <div role="region" aria-label={label} className="space-y-2 rounded border p-3 text-xs">
      <div className="text-sm font-medium">{label}</div>
      {children}
    </div>
  );
}

function Loading({ label }: { label: string }) {
  return (
    <Shell label={label}>
      <p role="status" className="text-muted-foreground">
        正在加载{label}…
      </p>
    </Shell>
  );
}

function Failure({ label, message }: { label: string; message: string }) {
  return (
    <Shell label={label}>
      <p role="alert" className="text-destructive">
        {label}加载失败：{message}
      </p>
    </Shell>
  );
}

/**
 * 施工日志「材料来源追溯」（只读）。
 *
 * 只展示后端返回的真实关联：使用数量与出库数量分别展示，缺失或差异如实提示，不做补齐。
 */
export function SiteLogMaterialTracePanel({
  projectId,
  siteLogId,
}: {
  projectId: string;
  siteLogId: string;
}) {
  const state = useTraceQuery<SiteLogTrace>(projectId, siteLogId, () =>
    getSiteLogMaterialTrace(projectId, siteLogId),
  );
  const label = "材料来源追溯";
  if (state.phase === "loading") return <Loading label={label} />;
  if (state.phase === "error") return <Failure label={label} message={state.message} />;

  const trace = state.data;
  return (
    <Shell label={label}>
      <div className="flex flex-wrap items-center gap-2">
        <span>
          施工日志 {trace.log_no} · {trace.log_date}
        </span>
        <StatusBadge
          label={trace.traceable ? "来源可核实" : "存在不可核实项"}
          tone={trace.traceable ? "success" : "warning"}
        />
      </div>
      {trace.title ? <div className="text-muted-foreground">{trace.title}</div> : null}
      {trace.construction_location ? (
        <div className="text-muted-foreground">施工部位：{trace.construction_location}</div>
      ) : null}
      <div>
        <div className="mb-1 font-medium">关联 WBS 任务</div>
        {trace.wbs_tasks.length === 0 ? (
          <p className="text-muted-foreground">该施工日志未关联 WBS 任务。</p>
        ) : (
          <ul className="space-y-0.5">
            {trace.wbs_tasks.map((task) => (
              <li key={task.id}>
                {task.code} {task.name}
              </li>
            ))}
          </ul>
        )}
      </div>
      {trace.usages.length === 0 ? (
        <p className="text-muted-foreground">该施工日志没有登记物料使用记录。</p>
      ) : (
        <ul className="space-y-2">
          {trace.usages.map((usage) => (
            <UsageBlock key={usage.usage_record_id} projectId={projectId} usage={usage} />
          ))}
        </ul>
      )}
      {!trace.traceable && trace.untraceable_reason ? (
        <p className="text-amber-700">{trace.untraceable_reason}</p>
      ) : null}
    </Shell>
  );
}

function UsageBlock({ projectId, usage }: { projectId: string; usage: UsageTrace }) {
  const quantityNote =
    usage.difference_quantity === null
      ? "施工日志未登记使用数量，无法与出库数量核对。"
      : usage.difference_quantity === "0.000"
        ? "登记数量与已关联出库数量一致。"
        : `登记数量与已关联出库数量存在差异 ${usage.difference_quantity} ${usage.unit}，需人工核实，系统不自动修正。`;
  return (
    <li className="space-y-1 rounded border p-2" data-testid="usage-block">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-medium">
          {usage.material_name || "未命名材料"}
          {usage.material_code ? `（${usage.material_code}）` : ""}
        </span>
        {usage.specification ? <span className="text-muted-foreground">{usage.specification}</span> : null}
        <StatusBadge
          label={usage.traceable ? "可追溯" : "不可追溯"}
          tone={usage.traceable ? "success" : "warning"}
        />
      </div>
      <dl className="grid grid-cols-2 gap-x-4 gap-y-1 sm:grid-cols-4">
        <div>
          <dt className="text-muted-foreground">登记使用数量</dt>
          <dd>{formatTraceQuantity(usage.used_quantity, usage.unit)}</dd>
        </div>
        <div>
          <dt className="text-muted-foreground">已关联出库数量</dt>
          <dd>{formatTraceQuantity(usage.issued_quantity, usage.unit)}</dd>
        </div>
        <div>
          <dt className="text-muted-foreground">差异（登记−出库）</dt>
          <dd>{usage.difference_quantity ?? "无法核对"}</dd>
        </div>
        <div>
          <dt className="text-muted-foreground">使用部位</dt>
          <dd>{usage.usage_location || "—"}</dd>
        </div>
      </dl>
      <p className={usage.difference_quantity === "0.000" ? "text-muted-foreground" : "text-amber-700"}>
        {quantityNote}
      </p>
      {usage.links.length === 0 ? (
        <p className="text-amber-700">
          未登记库存出库关联{usage.untraceable_reason ? `：${usage.untraceable_reason}` : ""}。
        </p>
      ) : (
        <ul className="space-y-1">
          {usage.links.map((link) => (
            <UsageLinkBlock
              key={link.link_id}
              projectId={projectId}
              unit={usage.unit}
              link={link}
            />
          ))}
        </ul>
      )}
    </li>
  );
}

const ALLOCATION_STATUS_LABELS: Record<UsageLinkTrace["allocation_status"], string> = {
  unallocated: "未分配入库来源",
  partial: "部分分配入库来源",
  full: "全部分配入库来源",
  invalid: "来源已失效",
};

export function allocationStatusTone(
  status: UsageLinkTrace["allocation_status"],
): "success" | "warning" | "danger" {
  if (status === "full") return "success";
  if (status === "invalid") return "danger";
  return "warning";
}

function usageLinkStatusHint(link: UsageLinkTrace): string {
  const invalid = link.invalid_allocated_quantity ?? "0";
  switch (link.allocation_status) {
    case "unallocated":
      return "该出库流水尚未登记任何入库来源分配，无法追溯到材料入库单。";
    case "partial":
      return link.uncovered_quantity && Number(link.uncovered_quantity) > 0
        ? `有效来源仅覆盖 ${link.valid_allocated_quantity ?? link.allocated_quantity}，仍有 ${link.uncovered_quantity} 出库数量未覆盖，未覆盖全部出库数量前不视为可追溯。`
        : `有效来源未覆盖全部出库数量（失效来源 ${invalid} 不计入有效覆盖），不视为可追溯。`;
    case "invalid":
      return "已登记的入库来源已失效（冲销或入库单不可用），失效数量不计入可核实来源，需重新分配。";
    default:
      return "已登记的入库来源覆盖全部出库数量。";
  }
}

/** 施工日志追溯中的单条出库流水：先展示出库流水，再展示显式来源分配及其采购链。 */
function UsageLinkBlock({
  projectId,
  unit,
  link,
}: {
  projectId: string;
  unit: string;
  link: UsageLinkTrace;
}) {
  return (
    <li className="rounded bg-muted/40 p-2" data-testid="usage-link">
      <div className="flex flex-wrap items-center gap-2">
        <span>出库流水</span>
        {link.movement ? (
          <span>
            {link.movement.document_code} · {link.movement.date} ·{" "}
            {formatTraceQuantity(link.movement.quantity, unit)}
          </span>
        ) : (
          <span className="text-destructive">流水 {link.movement_id} 已不存在</span>
        )}
        <span className="text-muted-foreground">
          关联数量 {formatTraceQuantity(link.linked_quantity, unit)}
        </span>
        <StatusBadge
          label={ALLOCATION_STATUS_LABELS[link.allocation_status]}
          tone={allocationStatusTone(link.allocation_status)}
        />
      </div>
      <div className="text-muted-foreground" data-testid="usage-link-quantities">
        仓库 {link.warehouse_name || link.warehouse_id}
        {link.movement?.reference_document_code
          ? ` · 领料单 ${link.movement.reference_document_code}`
          : ""}
        {` · 已登记分配总量 ${link.total_allocated_quantity ?? link.allocated_quantity}`}
        {` · 有效来源分配 ${link.valid_allocated_quantity ?? link.allocated_quantity}`}
        {` · 失效来源分配 ${link.invalid_allocated_quantity ?? "0"}`}
        {` · 未覆盖出库量 ${link.uncovered_quantity ?? link.unallocated_quantity}`}
      </div>
      {link.allocation_status !== "full" ? (
        <div className="text-amber-700">来源分配：{usageLinkStatusHint(link)}</div>
      ) : null}
      {link.sources.length > 0 ? (
        <ul className="mt-1 space-y-1" data-testid="allocation-sources">
          {link.sources.map((source) => (
            <AllocationSourceRow
              key={source.allocation_id}
              projectId={projectId}
              unit={unit}
              source={source}
            />
          ))}
        </ul>
      ) : null}
      {!link.traceable && link.untraceable_reason ? (
        <div className="text-amber-700">不可核实：{link.untraceable_reason}</div>
      ) : null}
    </li>
  );
}

function AllocationSourceRow({
  projectId,
  unit,
  source,
}: {
  projectId: string;
  unit: string;
  source: AllocationSourceTrace;
}) {
  return (
    <li className="rounded border p-2" data-testid="allocation-source">
      <div className="flex flex-wrap items-center gap-2">
        <span>来源分配</span>
        <span className="text-muted-foreground">{source.allocation_id}</span>
        <span>入库流水 {source.inbound_movement?.document_code ?? source.inbound_movement_id}</span>
        <span>分配数量 {formatTraceQuantity(source.allocated_quantity, unit)}</span>
        <StatusBadge
          label={source.status === "active" ? "来源有效" : "来源失效"}
          tone={source.status === "active" ? "success" : "danger"}
        />
      </div>
      {source.receipt ? (
        <div>
          <Link
            className="text-primary underline-offset-2 hover:underline"
            href={receiptHref(projectId, source.receipt.receipt_id)}
          >
            材料入库单 {source.receipt.code}
          </Link>
          <span className="text-muted-foreground">
            {" "}
            · {source.receipt.warehouse_name} · {source.receipt.date} · 原始数量{" "}
            {source.receipt.quantity}
          </span>
          {source.receipt.reversed ? <StatusBadge label="入库单已冲销" tone="danger" /> : null}
        </div>
      ) : (
        <div className="text-destructive">入库单 {source.receipt_id} 已不存在</div>
      )}
      {source.procurement.available ? (
        <div>
          <Link
            className="text-primary underline-offset-2 hover:underline"
            href={orderHref(projectId, source.procurement.order_id)}
          >
            采购订单 {source.procurement.order_code}
          </Link>
          <span className="text-muted-foreground">
            {" "}
            · {source.procurement.supplier_name || "—"} · 第 {source.procurement.batch_no} 批 ·{" "}
            {source.procurement.received_on} · 验收 {source.procurement.acceptances.length} 条
          </span>
        </div>
      ) : source.procurement.message ? (
        <div className="text-muted-foreground">采购段：{source.procurement.message}</div>
      ) : null}
      {!source.traceable && source.untraceable_reason ? (
        <div className="text-amber-700">不可核实：{source.untraceable_reason}</div>
      ) : null}
    </li>
  );
}

const TOTALS_STATUS_LABELS: Record<AllocationTotals["status"], string> = {
  unallocated: "未分配",
  partial: "部分分配",
  full: "全部分配",
};

export function totalsTone(status: AllocationTotals["status"]): "success" | "warning" {
  return status === "full" ? "success" : "warning";
}

/**
 * 材料入库单「使用去向」（只读反向追溯）。
 *
 * 入库流水本身不等于现场消耗；只有已登记「使用记录 ↔ 出库流水」关联的流水才会出现在去向中。
 */
export function ReceiptUsageDestinationsPanel({
  projectId,
  receiptId,
}: {
  projectId: string;
  receiptId: string;
}) {
  const state = useTraceQuery<ReceiptUsageDestinations>(projectId, receiptId, () =>
    getReceiptUsageDestinations(projectId, receiptId),
  );
  const label = "使用去向";
  if (state.phase === "loading") return <Loading label={label} />;
  if (state.phase === "error") return <Failure label={label} message={state.message} />;

  const destinations = state.data;
  return (
    <Shell label={label}>
      <div className="flex flex-wrap items-center gap-2">
        <span>
          入库单 {destinations.code} · {destinations.status}
        </span>
        {destinations.reversed ? <StatusBadge label="已冲销" tone="danger" /> : null}
      </div>
      <ReceiptAllocationSummaryBlock projectId={projectId} receiptId={receiptId} />
      {destinations.lines.length === 0 ? (
        <p className="text-muted-foreground">
          该入库单暂无已登记的现场使用去向：入库流水与施工日志使用记录之间没有显式出库关联，不能视为已被消耗。
        </p>
      ) : (
        <ul className="space-y-1">
          {destinations.lines.map((line) => (
            <li key={line.link_id} className="rounded border p-2" data-testid="destination-row">
              <div>
                <Link
                  className="text-primary underline-offset-2 hover:underline"
                  href={siteLogHref(projectId, line.site_log_id)}
                >
                  施工日志 {line.log_no}
                </Link>
                <span className="text-muted-foreground">
                  {" "}
                  · {line.log_date} · 出库 {line.movement_document_code} · 关联数量{" "}
                  {line.linked_quantity} · 登记使用 {line.used_quantity ?? "未登记"}
                </span>
              </div>
            </li>
          ))}
        </ul>
      )}
      {destinations.unlinked_movement_count > 0 ? (
        <p className="text-muted-foreground">
          另有 {destinations.unlinked_movement_count} 条入库流水未关联任何使用记录。
        </p>
      ) : null}
    </Shell>
  );
}

/**
 * 入库单「出库去向」（只读反向来源追溯）。
 *
 * 只有显式登记「出库流水 ← 入库流水」来源分配的流水才会出现在去向中，不按数量/名称推断。
 */
function ReceiptAllocationSummaryBlock({
  projectId,
  receiptId,
}: {
  projectId: string;
  receiptId: string;
}) {
  const state = useTraceQuery<ReceiptAllocationSummary>(projectId, receiptId, () =>
    getReceiptAllocationSummary(projectId, receiptId),
  );
  if (state.phase === "loading") {
    return (
      <p role="status" className="text-muted-foreground">
        正在加载入库来源分配去向…
      </p>
    );
  }
  if (state.phase === "error") {
    return (
      <p role="alert" className="text-destructive">
        入库来源分配去向加载失败：{state.message}
      </p>
    );
  }
  const summary = state.data;
  return (
    <div className="space-y-1" data-testid="receipt-allocation-summary">
      <div className="font-medium">出库去向（显式来源分配）</div>
      <div className="text-muted-foreground" data-testid="receipt-allocation-totals">
        入库流水 {summary.inbound_movements.length} 条
        {` · 已登记分配总量 ${summary.allocated_quantity}`}
        {` · 有效来源分配 ${summary.valid_allocated_quantity ?? summary.allocated_quantity}`}
        {` · 失效来源分配 ${summary.invalid_allocated_quantity ?? "0"}`}
      </div>
      {summary.destinations.length === 0 ? (
        <p className="text-muted-foreground">该入库单的入库流水尚未被任何出库流水分配为来源。</p>
      ) : (
        <ul className="space-y-1">
          {summary.destinations.map((row) => (
            <li key={row.allocation_id} className="rounded border p-2" data-testid="receipt-outbound-row">
              <div className="flex flex-wrap items-center gap-2">
                <Link
                  className="text-primary underline-offset-2 hover:underline"
                  href={outboundHref(projectId, row.outbound_movement_id)}
                >
                  出库流水 {row.outbound_document_code}
                </Link>
                <span className="text-muted-foreground">
                  · 分配数量 {row.allocated_quantity}
                </span>
                <StatusBadge
                  label={row.traceable ? "来源可核实" : "来源失效"}
                  tone={row.traceable ? "success" : "danger"}
                />
              </div>
              {!row.traceable && row.untraceable_reason ? (
                <div className="text-amber-700">不可核实：{row.untraceable_reason}</div>
              ) : null}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function outboundHref(projectId: string, movementId: string): string {
  return `/materials?projectId=${encodeURIComponent(projectId)}&movementId=${encodeURIComponent(movementId)}`;
}

/**
 * 出库流水「入库来源分配」管理入口。
 *
 * 只允许通过真实入库流水 ID 登记来源；候选列表来自后端，剩余可分配量由后端计算。
 */
export function OutboundSourceAllocationPanel({
  projectId,
  movementId,
}: {
  projectId: string;
  movementId: string;
}) {
  const label = "入库来源分配";
  const [reloadToken, setReloadToken] = useState(0);
  const state = useTraceQuery<OutboundSources>(projectId, `${movementId}#${reloadToken}`, () =>
    getOutboundSources(projectId, movementId),
  );
  if (state.phase === "loading") return <Loading label={label} />;
  if (state.phase === "error") return <Failure label={label} message={state.message} />;
  return (
    <Shell label={label}>
      <OutboundSourceAllocationBody
        projectId={projectId}
        movementId={movementId}
        sources={state.data}
        onAllocated={() => setReloadToken((token) => token + 1)}
      />
    </Shell>
  );
}

function OutboundSourceAllocationBody({
  projectId,
  movementId,
  sources,
  onAllocated,
}: {
  projectId: string;
  movementId: string;
  sources: OutboundSources;
  onAllocated: () => void;
}) {
  const [selected, setSelected] = useState("");
  const [quantity, setQuantity] = useState("");
  const [note, setNote] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [message, setMessage] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const totals = sources.totals;
  const allocatable = sources.candidates.filter((candidate) => candidate.status === "allocatable");

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting) return;
    const trimmed = quantity.trim();
    if (!selected) {
      setMessage({ tone: "error", text: "请选择真实入库流水作为来源。" });
      return;
    }
    if (!/^\d+(\.\d+)?$/.test(trimmed) || Number(trimmed) <= 0) {
      setMessage({ tone: "error", text: "分配数量必须为大于零的数字。" });
      return;
    }
    setSubmitting(true);
    setMessage(null);
    try {
      const result = await createAllocation(projectId, {
        outbound_movement_id: movementId,
        inbound_movement_id: selected,
        allocated_quantity: trimmed,
        note: note.trim(),
      });
      setMessage({
        tone: "success",
        text: `已登记来源分配 ${result.data.allocated_quantity}，入库单 ${result.data.receipt?.code ?? result.data.receipt_id}。`,
      });
      setSelected("");
      setQuantity("");
      setNote("");
      onAllocated();
    } catch (cause: unknown) {
      const apiError = toApiClientError(cause);
      setMessage({ tone: "error", text: `${describeApiError(cause).description}（${apiError.status}）` });
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="space-y-2" data-testid="outbound-sources">
      <div className="flex flex-wrap items-center gap-2">
        <span>
          出库流水 {sources.outbound_movement.document_code} · {sources.outbound_movement.date}
        </span>
        <span className="text-muted-foreground">
          出库数量 {totals.total_quantity}
        </span>
        <StatusBadge label={TOTALS_STATUS_LABELS[totals.status]} tone={totalsTone(totals.status)} />
      </div>
      <dl className="grid grid-cols-2 gap-x-4 gap-y-1 sm:grid-cols-5">
        <div>
          <dt className="text-muted-foreground">出库数量</dt>
          <dd>{totals.total_quantity}</dd>
        </div>
        <div>
          <dt className="text-muted-foreground">已登记分配总量</dt>
          <dd>{totals.allocated_quantity}</dd>
        </div>
        <div>
          <dt className="text-muted-foreground">有效来源分配</dt>
          <dd>{totals.valid_allocated_quantity ?? totals.allocated_quantity}</dd>
        </div>
        <div>
          <dt className="text-muted-foreground">失效来源分配</dt>
          <dd>{totals.invalid_allocated_quantity ?? "0"}</dd>
        </div>
        <div>
          <dt className="text-muted-foreground">未覆盖出库量</dt>
          <dd>{totals.remaining_quantity}</dd>
        </div>
        <div>
          <dt className="text-muted-foreground">分配笔数</dt>
          <dd>{totals.allocation_count}</dd>
        </div>
      </dl>

      <div className="font-medium">已分配入库来源</div>
      {sources.allocations.length === 0 ? (
        <p className="text-muted-foreground">
          该出库流水尚未登记入库来源分配，不能追溯到材料入库单。
        </p>
      ) : (
        <ul className="space-y-1" data-testid="allocated-list">
          {sources.allocations.map((allocation) => (
            <AllocatedRow key={allocation.id} projectId={projectId} allocation={allocation} />
          ))}
        </ul>
      )}

      <div className="font-medium">登记来源分配</div>
      {allocatable.length === 0 ? (
        <p className="text-muted-foreground">当前没有可分配的同物料入库流水。</p>
      ) : (
        <form className="space-y-1" onSubmit={submit} aria-label="登记入库来源分配">
          <label className="block">
            <span className="text-muted-foreground">入库流水</span>
            <select
              aria-label="入库流水"
              className="block w-full rounded border px-2 py-1"
              value={selected}
              onChange={(event) => setSelected(event.target.value)}
            >
              <option value="">请选择入库流水</option>
              {allocatable.map((candidate) => (
                <option key={candidate.movement_id} value={candidate.movement_id}>
                  {candidateOptionLabel(candidate)}
                </option>
              ))}
            </select>
          </label>
          <label className="block">
            <span className="text-muted-foreground">分配数量</span>
            <input
              aria-label="分配数量"
              className="block w-full rounded border px-2 py-1"
              value={quantity}
              onChange={(event) => setQuantity(event.target.value)}
              inputMode="decimal"
            />
          </label>
          <label className="block">
            <span className="text-muted-foreground">备注</span>
            <input
              aria-label="备注"
              className="block w-full rounded border px-2 py-1"
              value={note}
              onChange={(event) => setNote(event.target.value)}
            />
          </label>
          <button
            type="submit"
            className="rounded border px-2 py-1"
            disabled={submitting}
          >
            {submitting ? "提交中…" : "登记来源分配"}
          </button>
          {message ? (
            <p
              role={message.tone === "error" ? "alert" : "status"}
              className={message.tone === "error" ? "text-destructive" : "text-emerald-700"}
            >
              {message.text}
            </p>
          ) : null}
        </form>
      )}

      {sources.candidates.some((candidate) => candidate.status === "invalid") ? (
        <div className="text-muted-foreground">
          另有{" "}
          {sources.candidates.filter((candidate) => candidate.status === "invalid").length}{" "}
          条同物料入库流水不可分配（如入库单已冲销）。
        </div>
      ) : null}
    </div>
  );
}

function candidateOptionLabel(candidate: InboundCandidate): string {
  return `${candidate.receipt_code || candidate.movement_id} · ${candidate.warehouse_name} · 原始 ${candidate.quantity} · 剩余可分配 ${candidate.remaining_quantity}`;
}

function AllocatedRow({
  projectId,
  allocation,
}: {
  projectId: string;
  allocation: AllocationView;
}) {
  return (
    <li className="rounded border p-2" data-testid="allocated-row">
      <div className="flex flex-wrap items-center gap-2">
        <span>入库流水 {allocation.inbound_movement?.document_code ?? allocation.inbound_movement_id}</span>
        <span>分配数量 {allocation.allocated_quantity}</span>
        <StatusBadge
          label={allocation.status === "active" ? "来源有效" : "来源失效"}
          tone={allocation.status === "active" ? "success" : "danger"}
        />
      </div>
      {allocation.receipt ? (
        <div>
          <Link
            className="text-primary underline-offset-2 hover:underline"
            href={receiptHref(projectId, allocation.receipt.receipt_id)}
          >
            材料入库单 {allocation.receipt.code}
          </Link>
          <span className="text-muted-foreground">
            {" "}
            · {allocation.material_name} · {allocation.receipt.warehouse_name} · 原始数量{" "}
            {allocation.receipt.quantity}
          </span>
          {allocation.receipt.reversed ? <StatusBadge label="入库单已冲销" tone="danger" /> : null}
        </div>
      ) : null}
      {allocation.procurement.available ? (
        <div>
          <Link
            className="text-primary underline-offset-2 hover:underline"
            href={orderHref(projectId, allocation.procurement.order_id)}
          >
            采购订单 {allocation.procurement.order_code}
          </Link>
          <span className="text-muted-foreground">
            {" "}
            · 第 {allocation.procurement.batch_no} 批 · 验收 {allocation.procurement.acceptances.length} 条
          </span>
        </div>
      ) : allocation.procurement.message ? (
        <div className="text-muted-foreground">采购段：{allocation.procurement.message}</div>
      ) : null}
      {allocation.note ? <div className="text-muted-foreground">备注：{allocation.note}</div> : null}
      {!allocation.traceable && allocation.untraceable_reason ? (
        <div className="text-amber-700">不可核实：{allocation.untraceable_reason}</div>
      ) : null}
    </li>
  );
}
