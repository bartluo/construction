"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { StatusBadge } from "@/components/ui/status-badge";
import {
  describeApiError,
  getReceiptUsageDestinations,
  getSiteLogMaterialTrace,
  type ReceiptUsageDestinations,
  type SiteLogTrace,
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
            <li key={link.link_id} className="rounded bg-muted/40 p-2" data-testid="usage-link">
              <div className="flex flex-wrap items-center gap-2">
                <span>库存流水</span>
                {link.movement ? (
                  <span>
                    {link.movement.document_code} · {link.movement.date} ·{" "}
                    {formatTraceQuantity(link.movement.quantity, usage.unit)}
                  </span>
                ) : (
                  <span className="text-destructive">流水 {link.movement_id} 已不存在</span>
                )}
                <span className="text-muted-foreground">
                  关联数量 {formatTraceQuantity(link.linked_quantity, usage.unit)}
                </span>
              </div>
              <div className="text-muted-foreground">
                仓库 {link.warehouse_name || link.warehouse_id}
                {link.movement?.reference_document_code
                  ? ` · 领料单 ${link.movement.reference_document_code}`
                  : ""}
              </div>
              {link.receipt ? (
                <div>
                  <Link
                    className="text-primary underline-offset-2 hover:underline"
                    href={receiptHref(projectId, link.receipt.receipt_id)}
                  >
                    材料入库单 {link.receipt.code}
                  </Link>
                  <span className="text-muted-foreground">
                    {" "}
                    · {link.receipt.warehouse_name} · {link.receipt.date}
                  </span>
                  {link.receipt.reversed ? <StatusBadge label="入库单已冲销" tone="danger" /> : null}
                </div>
              ) : null}
              {link.procurement.available ? (
                <div>
                  <Link
                    className="text-primary underline-offset-2 hover:underline"
                    href={orderHref(projectId, link.procurement.order_id)}
                  >
                    采购订单 {link.procurement.order_code}
                  </Link>
                  <span className="text-muted-foreground">
                    {" "}
                    · {link.procurement.supplier_name || "—"} · 第 {link.procurement.batch_no} 批 ·{" "}
                    {link.procurement.received_on} · 验收 {link.procurement.acceptances.length} 条
                  </span>
                </div>
              ) : link.procurement.message ? (
                <div className="text-muted-foreground">采购段：{link.procurement.message}</div>
              ) : null}
              {!link.traceable && link.untraceable_reason ? (
                <div className="text-amber-700">不可核实：{link.untraceable_reason}</div>
              ) : null}
            </li>
          ))}
        </ul>
      )}
    </li>
  );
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
