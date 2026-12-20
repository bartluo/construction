"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { StatusBadge } from "@/components/ui/status-badge";
import {
  describeApiError,
  getMaterialReceiptProcurementSource,
  getOrderMaterialLinks,
  type MaterialLinkView,
  type MaterialProcurementSource,
  type ProcurementLinkSummary,
  type ReceiptStatus,
} from "@/lib/api-client";

import { formatQuantity, RECEIPT_STATUS_LABELS, RECEIPT_STATUS_TONES } from "./shared";

const RECEIPT_DOCUMENT_LABELS: Record<string, string> = {
  draft: "草稿",
  confirmed: "已确认",
};

/**
 * 采购来源面板（材料入库单详情）。
 *
 * 只读查询，按入库单 ID 拉取；项目切换或组件卸载时丢弃过期响应，避免旧项目数据污染。
 */
export function ProcurementSourcePanel({
  projectId,
  receiptId,
}: {
  projectId: string;
  receiptId: string;
}) {
  const [state, setState] = useState<
    | { phase: "loading" }
    | { phase: "ready"; source: MaterialProcurementSource }
    | { phase: "error"; message: string }
  >({ phase: "loading" });

  useEffect(() => {
    let current = true;
    setState({ phase: "loading" });
    getMaterialReceiptProcurementSource(projectId, receiptId)
      .then((result) => {
        if (current) setState({ phase: "ready", source: result.data });
      })
      .catch((cause: unknown) => {
        if (current) setState({ phase: "error", message: describeApiError(cause).description });
      });
    return () => {
      current = false;
    };
  }, [projectId, receiptId]);

  if (state.phase === "loading") {
    return (
      <div role="region" className="space-y-1 rounded border p-3 text-xs" aria-label="采购来源">
        <div className="font-medium">采购来源</div>
        <p role="status" className="text-muted-foreground">
          正在加载采购来源…
        </p>
      </div>
    );
  }
  if (state.phase === "error") {
    return (
      <div role="region" className="space-y-1 rounded border p-3 text-xs" aria-label="采购来源">
        <div className="font-medium">采购来源</div>
        <p role="alert" className="text-destructive">
          采购来源加载失败：{state.message}
        </p>
      </div>
    );
  }

  const source = state.source;
  if (!source.is_procurement) {
    return (
      <div role="region" className="space-y-1 rounded border p-3 text-xs" aria-label="采购来源">
        <div className="font-medium">采购来源：非采购来源</div>
        <p className="text-muted-foreground">该入库单未关联采购订单，按普通入库处理。</p>
      </div>
    );
  }
  if (!source.lookup_available) {
    return (
      <div role="region" className="space-y-1 rounded border p-3 text-xs" aria-label="采购来源">
        <div className="font-medium">采购来源：不可用</div>
        <p className="text-muted-foreground">{source.message || "采购数据暂不可用"}</p>
      </div>
    );
  }

  return (
    <div role="region" className="space-y-2 rounded border p-3 text-xs" aria-label="采购来源">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="font-medium">采购来源</div>
        <Link
          className="text-primary underline-offset-2 hover:underline"
          href={`/procurement?projectId=${encodeURIComponent(projectId)}&orderId=${encodeURIComponent(source.order_id)}`}
        >
          查看采购订单 {source.order_code}
        </Link>
      </div>
      <dl className="grid grid-cols-2 gap-x-4 gap-y-1 sm:grid-cols-4">
        <Item label="采购订单">{source.order_code}</Item>
        <Item label="供应商">{source.supplier_name || "—"}</Item>
        <Item label="到货批次">第 {source.batch_no} 批</Item>
        <Item label="到货日期">{source.received_on}</Item>
      </dl>
      <div>
        <div className="mb-1 font-medium">采购订单明细</div>
        <ul className="space-y-0.5">
          {source.lines.map((line) => (
            <li key={line.order_line_id}>
              {line.line_no}. {line.name} · {formatQuantity(line.quantity)} {line.unit}
            </li>
          ))}
        </ul>
      </div>
      <div>
        <div className="mb-1 font-medium">验收记录与可入库数量</div>
        {source.acceptances.every((record) => record.lines.length === 0) ? (
          <p className="text-muted-foreground">该入库单暂无验收关联明细。</p>
        ) : (
          <ul className="space-y-1">
            {source.acceptances.flatMap((record) =>
              record.lines.map((line) => (
                <li key={line.link_id} className="rounded border p-2">
                  <div>
                    验收 {record.accepted_on} · {line.order_line_name}
                    {line.material_receipt_reversed ? (
                      <StatusBadge label="入库单已冲销" tone="danger" />
                    ) : null}
                  </div>
                  <div className="text-muted-foreground">
                    验收合格 {formatQuantity(line.accepted_quantity)} {line.unit} · 已退货{" "}
                    {formatQuantity(line.returned_quantity)} · 本次入库{" "}
                    {formatQuantity(line.quantity)} · 剩余可入库{" "}
                    {formatQuantity(line.remaining_quantity)}
                  </div>
                  <div className="text-muted-foreground">
                    入库单 {line.material_receipt_id} · 明细数量{" "}
                    {formatQuantity(line.material_receipt_quantity)} {line.unit} · 明细剩余可关联{" "}
                    {formatQuantity(line.material_receipt_remaining_quantity)}
                  </div>
                </li>
              )),
            )}
          </ul>
        )}
      </div>
    </div>
  );
}

/** 采购侧入库关联面板（采购订单详情）。 */
export function OrderMaterialLinksPanel({
  projectId,
  orderId,
}: {
  projectId: string;
  orderId: string;
}) {
  const [state, setState] = useState<
    | { phase: "loading" }
    | { phase: "ready"; batches: ProcurementLinkSummary[] }
    | { phase: "error"; message: string }
  >({ phase: "loading" });

  useEffect(() => {
    let current = true;
    setState({ phase: "loading" });
    getOrderMaterialLinks(projectId, orderId)
      .then((result) => {
        if (current) setState({ phase: "ready", batches: result.data });
      })
      .catch((cause: unknown) => {
        if (current) setState({ phase: "error", message: describeApiError(cause).description });
      });
    return () => {
      current = false;
    };
  }, [projectId, orderId]);

  if (state.phase === "loading") {
    return (
      <div role="region" className="space-y-2 rounded border p-3 text-xs" aria-label="入库关联">
        <div className="font-medium">入库关联</div>
        <p role="status" className="text-muted-foreground">
          正在加载入库关联…
        </p>
      </div>
    );
  }
  if (state.phase === "error") {
    return (
      <div role="region" className="space-y-2 rounded border p-3 text-xs" aria-label="入库关联">
        <div className="font-medium">入库关联</div>
        <p role="alert" className="text-destructive">
          入库关联加载失败：{state.message}
        </p>
      </div>
    );
  }

  const batches = state.batches;
  return (
    <div role="region" className="space-y-2 rounded border p-3 text-xs" aria-label="入库关联">
      <div className="font-medium">入库关联</div>
      {batches.length === 0 ? (
        <p className="text-muted-foreground">该采购订单暂无到货批次。</p>
      ) : (
        <ul className="space-y-2">
          {batches.map((batch) => (
            <li key={batch.procurement_receipt_id} className="space-y-1 rounded border p-2">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-medium">
                  第 {batch.batch_no} 批 · 到货 {batch.received_on}
                </span>
                <StatusBadge label={RECEIPT_STATUS_LABELS[batch.receipt_status as ReceiptStatus] ?? batch.receipt_status} tone={RECEIPT_STATUS_TONES[batch.receipt_status as ReceiptStatus] ?? "neutral"} />
              </div>
              <div className="text-muted-foreground">
                验收记录 {batch.acceptances.length} 条 · 关联入库单 {batch.material_receipts.length} 张
              </div>
              {batch.material_receipts.length === 0 ? (
                <p className="text-muted-foreground">该批次尚未关联材料入库单。</p>
              ) : (
                <ul className="space-y-1">
                  {batch.material_receipts.map((brief) => (
                    <li key={brief.receipt_id} className="rounded bg-muted/40 p-2">
                      {brief.available ? (
                        <ReceiptLines projectId={projectId} brief={brief} />
                      ) : (
                        <span className="text-destructive">
                          入库单 {brief.receipt_id} 不可用（{brief.message || brief.error_code}）
                        </span>
                      )}
                    </li>
                  ))}
                </ul>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function ReceiptLines({
  projectId,
  brief,
}: {
  projectId: string;
  brief: { receipt_id: string; code: string; warehouse_name: string; date: string; status: string; reversed: boolean; lines: Array<Record<string, string>>; links: MaterialLinkView[] };
}) {
  return (
    <div className="space-y-1">
      <div className="flex flex-wrap items-center gap-2">
        <Link
          className="text-primary underline-offset-2 hover:underline"
          href={`/materials?projectId=${encodeURIComponent(projectId)}&receiptId=${encodeURIComponent(brief.receipt_id)}`}
        >
          入库单 {brief.code}
        </Link>
        <StatusBadge
          label={brief.reversed ? "已冲销" : RECEIPT_DOCUMENT_LABELS[brief.status] ?? brief.status}
          tone={brief.reversed ? "danger" : brief.status === "confirmed" ? "success" : "neutral"}
        />
        <span className="text-muted-foreground">
          {brief.warehouse_name} · {brief.date}
        </span>
      </div>
      <ul className="space-y-0.5">
        {brief.lines.map((line, index) => (
          <li key={`${brief.receipt_id}-${index}`}>
            {line.material_name} · {formatQuantity(line.quantity)} {line.unit_name}
          </li>
        ))}
      </ul>
    </div>
  );
}

function Item({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <dt className="text-muted-foreground">{label}</dt>
      <dd>{children}</dd>
    </div>
  );
}
