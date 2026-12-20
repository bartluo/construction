"use client";

import { useEffect, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { DataTable } from "@/components/ui/data-table";
import { StatusBadge } from "@/components/ui/status-badge";
import {
  acceptProcurementReceipt,
  describeApiError,
  getProcurementOrder,
  registerProcurementReceipt,
  registerProcurementReturn,
  type LineResult,
  type OrderDetail,
  type OrderStatus,
  type PurchaseOrder,
  type Receipt,
  type ReceiptStatus,
} from "@/lib/api-client";

import {
  fieldClass,
  formatMoney,
  formatQuantity,
  LINE_RESULT_LABELS,
  ORDER_STATUS_LABELS,
  ORDER_STATUS_TONES,
  QUANTITY_PATTERN,
  RECEIPT_STATUS_LABELS,
  RECEIPT_STATUS_TONES,
  today,
} from "./shared";
import { badge, type RunAction } from "./types";
import { OrderMaterialLinksPanel } from "./material-link-panel";

interface ReceiptsSectionProps {
  projectId: string;
  orders: PurchaseOrder[];
  receipts: Receipt[];
  loading: boolean;
  saving: boolean;
  run: RunAction;
  onRetry: () => void;
  initialOrderId?: string;
}

interface ReceiptDraftLine {
  order_line_id: string;
  received_quantity: string;
  note: string;
}

interface AcceptanceDraftLine {
  order_line_id: string;
  received_quantity?: string;
  accepted_quantity: string;
  rejected_quantity: string;
  issue: string;
}

const RECEIVABLE: OrderStatus[] = ["issued", "partially_received"];

/** 把三位小数数量转成整数千分位，避免浮点累加导致验收合计误判。 */
function quantityUnits(value: string): number | null {
  const normalized = value.trim() || "0";
  if (!QUANTITY_PATTERN.test(normalized)) return null;
  const [whole, fraction = ""] = normalized.split(".");
  return Number(whole) * 1000 + Number(fraction.padEnd(3, "0"));
}

function formatUnits(units: number): string {
  return String(units / 1000);
}

export function ReceiptsSection({
  projectId,
  orders,
  receipts,
  loading,
  saving,
  run,
  onRetry,
  initialOrderId = "",
}: ReceiptsSectionProps) {
  const [orderId, setOrderId] = useState(initialOrderId);
  const [detail, setDetail] = useState<OrderDetail | null>(null);
  const [detailError, setDetailError] = useState<unknown>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [refresh, setRefresh] = useState(0);

  const [receiptForm, setReceiptForm] = useState<{
    received_on: string;
    delivery_no: string;
    remark: string;
    lines: ReceiptDraftLine[];
  } | null>(null);
  const [receiptError, setReceiptError] = useState("");
  const [registeredBatch, setRegisteredBatch] = useState<Receipt | null>(null);
  const [acceptanceResult, setAcceptanceResult] = useState<Receipt | null>(null);

  const [acceptForm, setAcceptForm] = useState<{
    receipt_id: string;
    accepted_on: string;
    remark: string;
    lines: AcceptanceDraftLine[];
  } | null>(null);
  const [acceptError, setAcceptError] = useState("");

  const [returnForm, setReturnForm] = useState<{
    receipt_id: string;
    returned_on: string;
    reason: string;
    lines: AcceptanceDraftLine[];
  } | null>(null);
  const [returnError, setReturnError] = useState("");

  const [scope, setScope] = useState<"order" | "all">("order");

  // 深链或项目切换：跟随外部指定重新定位订单，避免沿用上一项目的订单。
  useEffect(() => {
    setOrderId(initialOrderId);
  }, [initialOrderId, projectId]);

  useEffect(() => {
    if (!orderId) {
      setDetail(null);
      return;
    }
    let current = true;
    setDetailLoading(true);
    setDetailError(null);
    getProcurementOrder(projectId, orderId)
      .then((result) => {
        if (current) setDetail(result.data);
      })
      .catch((cause: unknown) => {
        if (current) setDetailError(cause);
      })
      .finally(() => {
        if (current) setDetailLoading(false);
      });
    return () => {
      current = false;
    };
  }, [projectId, orderId, refresh]);

  const receivableOrders = orders.filter((order) => RECEIVABLE.includes(order.status));
  const visibleReceipts = scope === "order" && orderId
    ? receipts.filter((receipt) => receipt.order_id === orderId)
    : receipts;

  function openReceiptForm(current: OrderDetail) {
    setReceiptForm({
      received_on: today(),
      delivery_no: "",
      remark: "",
      lines: current.lines.map((line) => ({
        order_line_id: line.id,
        received_quantity: "",
        note: "",
      })),
    });
    setReceiptError("");
    setRegisteredBatch(null);
  }

  function submitReceipt(event: FormEvent) {
    event.preventDefault();
    if (!detail || !receiptForm) return;
    const filled = receiptForm.lines.filter((line) => line.received_quantity.trim() !== "");
    if (filled.length === 0) {
      setReceiptError("至少录入一条到货明细数量");
      return;
    }
    for (const [index, line] of receiptForm.lines.entries()) {
      if (line.received_quantity.trim() === "") continue;
      const label = `第 ${index + 1} 行`;
      const units = quantityUnits(line.received_quantity);
      if (units === null || units <= 0) {
        setReceiptError(`${label}：到货数量必须大于 0，最多三位小数`);
        return;
      }
    }
    setReceiptError("");
    let created: Receipt | null = null;
    void run(async () => {
      created = await registerProcurementReceipt(projectId, detail.id, {
        received_on: receiptForm.received_on,
        delivery_no: receiptForm.delivery_no.trim(),
        remark: receiptForm.remark.trim(),
        lines: filled.map((line) => ({
          order_line_id: line.order_line_id,
          received_quantity: line.received_quantity,
          note: line.note.trim(),
        })),
      });
    }, "到货批次已登记，请继续执行验收").then((ok) => {
      if (ok && created) {
        setRegisteredBatch(created);
        setReceiptForm(null);
      } else if (!ok) {
        setReceiptError("登记失败，请检查内容后重试");
      }
    });
  }

  function openAcceptForm(receipt: Receipt) {
    setAcceptForm({
      receipt_id: receipt.id,
      accepted_on: today(),
      remark: "",
      lines: receipt.lines.map((line) => ({
        order_line_id: line.order_line_id,
        received_quantity: line.received_quantity,
        accepted_quantity: "",
        rejected_quantity: "",
        issue: "",
      })),
    });
    setAcceptError("");
    setAcceptanceResult(null);
  }

  function submitAcceptance(event: FormEvent) {
    event.preventDefault();
    if (!acceptForm) return;
    for (const [index, line] of acceptForm.lines.entries()) {
      const label = `第 ${index + 1} 行`;
      const accepted = quantityUnits(line.accepted_quantity);
      const rejected = quantityUnits(line.rejected_quantity);
      const received = quantityUnits(line.received_quantity ?? "");
      if (accepted === null || rejected === null || received === null) {
        setAcceptError(`${label}：合格与不合格数量最多三位小数`);
        return;
      }
      if (accepted + rejected !== received) {
        setAcceptError(
          `${label}：合格 ${line.accepted_quantity || "0"} 与不合格 ${line.rejected_quantity || "0"} 的合计必须等于待验收 ${line.received_quantity}`,
        );
        return;
      }
    }
    setAcceptError("");
    const receiptId = acceptForm.receipt_id;
    let acceptedReceipt: Receipt | null = null;
    void run(async () => {
      acceptedReceipt = await acceptProcurementReceipt(projectId, receiptId, {
        accepted_on: acceptForm.accepted_on,
        remark: acceptForm.remark.trim(),
        lines: acceptForm.lines.map((line) => ({
          order_line_id: line.order_line_id,
          accepted_quantity: line.accepted_quantity || "0",
          rejected_quantity: line.rejected_quantity || "0",
          issue: line.issue.trim(),
        })),
      });
    }, "验收已登记，订单收货状态已按合格到货自动更新").then((ok) => {
      if (ok && acceptedReceipt) {
        setAcceptanceResult(acceptedReceipt);
        setAcceptForm(null);
      } else if (!ok) {
        setAcceptError("验收失败，请检查数量后重试");
      }
    });
  }

  function openReturnForm(receipt: Receipt) {
    setReturnForm({
      receipt_id: receipt.id,
      returned_on: today(),
      reason: "",
      lines: receipt.lines.map((line) => ({
        order_line_id: line.order_line_id,
        accepted_quantity: "",
        rejected_quantity: "",
        issue: "",
      })),
    });
    setReturnError("");
  }

  function submitReturn(event: FormEvent) {
    event.preventDefault();
    if (!returnForm) return;
    const filled = returnForm.lines.filter((line) => line.accepted_quantity.trim() !== "");
    if (filled.length === 0) {
      setReturnError("至少录入一条退货数量");
      return;
    }
    for (const [index, line] of filled.entries()) {
      if (!QUANTITY_PATTERN.test(line.accepted_quantity) || Number(line.accepted_quantity) <= 0) {
        setReturnError(`第 ${index + 1} 条：退货数量必须大于 0，最多三位小数`);
        return;
      }
    }
    setReturnError("");
    const receiptId = returnForm.receipt_id;
    void run(async () => {
      await registerProcurementReturn(projectId, receiptId, {
        returned_on: returnForm.returned_on,
        reason: returnForm.reason.trim(),
        lines: filled.map((line) => ({
          order_line_id: line.order_line_id,
          quantity: line.accepted_quantity,
          reason: line.issue.trim(),
        })),
      });
      setReturnForm(null);
      setRefresh((value) => value + 1);
    }, "退货记录已登记，原到货记录保留");
  }

  return (
    <section aria-label="到货与验收" className="space-y-3">
      <h2 className="text-lg font-semibold">到货与验收</h2>
      <div className="flex flex-wrap items-center gap-2">
        <label className="text-sm">
          选择订单
          <select
            aria-label="到货订单"
            className={`${fieldClass} ml-2`}
            value={orderId}
            onChange={(event) => {
              setOrderId(event.target.value);
              setReceiptForm(null);
            }}
          >
            <option value="">请选择订单</option>
            {orders.map((order) => (
              <option key={order.id} value={order.id}>
                {order.code} · {order.supplier_name}（{ORDER_STATUS_LABELS[order.status]}）
              </option>
            ))}
          </select>
        </label>
        <select
          aria-label="到货记录范围"
          className={fieldClass}
          value={scope}
          onChange={(event) => setScope(event.target.value as "order" | "all")}
        >
          <option value="order">仅当前订单到货</option>
          <option value="all">全部到货记录</option>
        </select>
        <Button type="button" variant="outline" size="sm" onClick={() => setRefresh((v) => v + 1)}>
          刷新
        </Button>
      </div>

      {detailLoading ? <p role="status">正在加载订单与到货记录…</p> : null}
      {detailError !== null ? (
        <p role="alert" className="text-destructive">
          订单加载失败：{describeApiError(detailError).description}
          <Button type="button" variant="outline" size="sm" onClick={() => setRefresh((v) => v + 1)}>
            重试
          </Button>
        </p>
      ) : null}

      {detail ? (
        <div className="space-y-3 rounded-lg border p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-medium">
              {detail.code} ·{" "}
              <StatusBadge
                label={ORDER_STATUS_LABELS[detail.status]}
                tone={ORDER_STATUS_TONES[detail.status]}
              />
            </h3>
            {RECEIVABLE.includes(detail.status) ? (
              <Button type="button" size="sm" onClick={() => openReceiptForm(detail)}>
                登记到货
              </Button>
            ) : (
              <span className="text-xs text-muted-foreground">
                订单当前状态不可登记到货（需已发出或部分到货）。
              </span>
            )}
          </div>
          <div className="overflow-x-auto rounded border">
            <table className="w-full text-sm">
              <caption className="sr-only">订单到货进度</caption>
              <thead className="bg-muted/60 text-muted-foreground">
                <tr>
                  <th className="px-3 py-2 text-left font-medium">名称</th>
                  <th className="px-3 py-2 text-left font-medium">单位</th>
                  <th className="px-3 py-2 text-right font-medium">订单数量</th>
                  <th className="px-3 py-2 text-right font-medium">累计到货</th>
                  <th className="px-3 py-2 text-right font-medium">合格数量</th>
                  <th className="px-3 py-2 text-right font-medium">待验收数量</th>
                  <th className="px-3 py-2 text-right font-medium">不合格数量</th>
                </tr>
              </thead>
              <tbody>
                {detail.lines.map((line) => (
                  <tr key={line.id} className="border-t">
                    <td className="px-3 py-2">{line.name}</td>
                    <td className="px-3 py-2">{line.unit}</td>
                    <td className="px-3 py-2 text-right">{formatQuantity(line.quantity)}</td>
                    <td className="px-3 py-2 text-right">{formatQuantity(line.received_quantity)}</td>
                    <td className="px-3 py-2 text-right">{formatQuantity(line.accepted_quantity)}</td>
                    <td className="px-3 py-2 text-right">{formatQuantity(line.pending_quantity)}</td>
                    <td className="px-3 py-2 text-right">{formatQuantity(line.rejected_quantity)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="text-xs text-muted-foreground">
            订单金额 {formatMoney(detail.total_amount)} · 待验收说明：{detail.pending_reason || "无"}
          </p>
          <OrderMaterialLinksPanel projectId={projectId} orderId={detail.id} />
          {registeredBatch ? (
            <p role="status" className="text-sm text-emerald-700">
              已登记待验收批次 {registeredBatch.batch_no}，共 {registeredBatch.lines.length} 条明细；请继续执行验收。
            </p>
          ) : null}
          {acceptanceResult ? (
            <p role="status" className="text-sm text-emerald-700">
              批次 {acceptanceResult.batch_no} 验收结果：{RECEIPT_STATUS_LABELS[acceptanceResult.status]}
              （合格 {formatQuantity(formatUnits(acceptanceResult.lines.reduce((sum, line) => sum + (quantityUnits(line.accepted_quantity) ?? 0), 0)))} · 不合格{" "}
              {formatQuantity(formatUnits(acceptanceResult.lines.reduce((sum, line) => sum + (quantityUnits(line.rejected_quantity) ?? 0), 0)))}）
            </p>
          ) : null}

          {receiptForm ? (
            <form aria-label="到货登记表单" className="space-y-3 rounded border p-3" onSubmit={submitReceipt}>
              <div className="grid gap-3 sm:grid-cols-3">
                <label className="space-y-1 text-sm">
                  <span>到货日期 *</span>
                  <input
                    type="date"
                    aria-label="到货日期"
                    className={`${fieldClass} w-full`}
                    value={receiptForm.received_on}
                    onChange={(event) =>
                      setReceiptForm({ ...receiptForm, received_on: event.target.value })
                    }
                  />
                </label>
                <label className="space-y-1 text-sm">
                  <span>送货单号</span>
                  <input
                    aria-label="送货单号"
                    className={`${fieldClass} w-full`}
                    value={receiptForm.delivery_no}
                    onChange={(event) =>
                      setReceiptForm({ ...receiptForm, delivery_no: event.target.value })
                    }
                  />
                </label>
                <label className="space-y-1 text-sm">
                  <span>供应商</span>
                  <input className={`${fieldClass} w-full`} value={detail.supplier_name} readOnly />
                </label>
              </div>
              {receiptForm.lines.map((line, index) => {
                const orderLine = detail.lines[index];
                return (
                  <div key={line.order_line_id} className="grid gap-2 rounded border p-2 sm:grid-cols-3">
                    <div className="text-sm">
                      <div className="font-medium">{orderLine.name}</div>
                      <div className="text-xs text-muted-foreground">
                        订单 {orderLine.quantity} {orderLine.unit} · 待验收 {orderLine.pending_quantity}
                      </div>
                    </div>
                    <label className="space-y-1 text-xs">
                      <span>到货数量</span>
                      <input
                        aria-label={`到货第${index + 1}行数量`}
                        className={`${fieldClass} w-full`}
                        value={line.received_quantity}
                        onChange={(event) =>
                          setReceiptForm({
                            ...receiptForm,
                            lines: receiptForm.lines.map((item, i) =>
                              i === index ? { ...item, received_quantity: event.target.value } : item,
                            ),
                          })
                        }
                      />
                    </label>
                    <label className="space-y-1 text-xs">
                      <span>备注</span>
                      <input
                        aria-label={`到货第${index + 1}行备注`}
                        className={`${fieldClass} w-full`}
                        value={line.note}
                        onChange={(event) =>
                          setReceiptForm({
                            ...receiptForm,
                            lines: receiptForm.lines.map((item, i) =>
                              i === index ? { ...item, note: event.target.value } : item,
                            ),
                          })
                        }
                      />
                    </label>
                  </div>
                );
              })}
              <label className="block space-y-1 text-sm">
                <span>到货备注</span>
                <input
                  aria-label="到货备注"
                  className={`${fieldClass} w-full`}
                  value={receiptForm.remark}
                  onChange={(event) => setReceiptForm({ ...receiptForm, remark: event.target.value })}
                />
              </label>
              <p className="text-xs text-muted-foreground">
                累计到货不得超过订单数量；不合格数量不计入合格到货；合格与不合格都填齐时该批次直接完成验收，否则为待验收。
              </p>
              {receiptError ? (
                <p role="alert" className="text-destructive">
                  {receiptError}
                </p>
              ) : null}
              <div className="flex gap-2">
                <Button type="submit" size="sm" disabled={saving}>
                  登记到货
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setReceiptForm(null)}
                >
                  取消
                </Button>
              </div>
            </form>
          ) : null}
        </div>
      ) : null}

      <DataTable
        caption="到货批次列表"
        isLoading={loading && receipts.length === 0}
        onRetry={onRetry}
        rows={visibleReceipts}
        rowKey={(row) => row.id}
        emptyTitle="暂无到货记录"
        emptyDescription="订单发出后可分批登记到货并验收。"
        columns={[
          { key: "order_code", header: "订单编号" },
          {
            key: "batch_no",
            header: "批次",
            render: (row) => `第 ${row.batch_no} 批`,
          },
          { key: "received_on", header: "到货日期" },
          { key: "delivery_no", header: "送货单号" },
          { key: "supplier_name", header: "供应商" },
          {
            key: "status",
            header: "验收状态",
            render: (row) => {
              const info = badge(RECEIPT_STATUS_TONES, RECEIPT_STATUS_LABELS, row.status as ReceiptStatus);
              return <StatusBadge label={info.label} tone={info.tone} />;
            },
          },
          {
            key: "actions",
            header: "操作",
            render: (row) => (
              <div className="flex flex-wrap gap-2">
                {row.status === "pending" ? (
                  <Button type="button" variant="outline" size="sm" onClick={() => openAcceptForm(row)}>
                    登记验收
                  </Button>
                ) : null}
                {row.status === "accepted" ? (
                  <Button type="button" variant="outline" size="sm" onClick={() => openReturnForm(row)}>
                    登记退货
                  </Button>
                ) : null}
              </div>
            ),
          },
        ]}
      />

      {acceptForm ? (
        <form
          aria-label="验收表单"
          className="space-y-3 rounded-lg border p-4"
          onSubmit={submitAcceptance}
        >
          <h3 className="text-sm font-medium">到货验收登记</h3>
          <p className="text-xs text-muted-foreground">
            必须覆盖该批次全部明细，每条合格与不合格数量合计等于待验收数量。
          </p>
          <div className="grid gap-3 sm:grid-cols-3">
            <label className="space-y-1 text-sm">
              <span>验收日期 *</span>
              <input
                type="date"
                aria-label="验收日期"
                className={`${fieldClass} w-full`}
                value={acceptForm.accepted_on}
                onChange={(event) => setAcceptForm({ ...acceptForm, accepted_on: event.target.value })}
              />
            </label>
            <label className="space-y-1 text-sm sm:col-span-2">
              <span>验收说明</span>
              <input
                aria-label="验收说明"
                className={`${fieldClass} w-full`}
                value={acceptForm.remark}
                onChange={(event) => setAcceptForm({ ...acceptForm, remark: event.target.value })}
              />
            </label>
          </div>
          {acceptForm.lines.map((line, index) => (
            <div key={line.order_line_id} className="grid gap-2 rounded border p-2 sm:grid-cols-5">
              <div className="text-xs">
                <div className="text-muted-foreground">待验收数量</div>
                <div className="font-medium">{formatQuantity(line.received_quantity)}</div>
              </div>
              <label className="space-y-1 text-xs">
                <span>合格数量</span>
                <input
                  aria-label={`验收第${index + 1}行合格数量`}
                  className={`${fieldClass} w-full`}
                  value={line.accepted_quantity}
                  onChange={(event) =>
                    setAcceptForm({
                      ...acceptForm,
                      lines: acceptForm.lines.map((item, i) =>
                        i === index ? { ...item, accepted_quantity: event.target.value } : item,
                      ),
                    })
                  }
                />
              </label>
              <label className="space-y-1 text-xs">
                <span>不合格数量</span>
                <input
                  aria-label={`验收第${index + 1}行不合格数量`}
                  className={`${fieldClass} w-full`}
                  value={line.rejected_quantity}
                  onChange={(event) =>
                    setAcceptForm({
                      ...acceptForm,
                      lines: acceptForm.lines.map((item, i) =>
                        i === index ? { ...item, rejected_quantity: event.target.value } : item,
                      ),
                    })
                  }
                />
              </label>
              <label className="space-y-1 text-xs sm:col-span-2">
                <span>问题描述</span>
                <input
                  aria-label={`验收第${index + 1}行问题描述`}
                  className={`${fieldClass} w-full`}
                  value={line.issue}
                  onChange={(event) =>
                    setAcceptForm({
                      ...acceptForm,
                      lines: acceptForm.lines.map((item, i) =>
                        i === index ? { ...item, issue: event.target.value } : item,
                      ),
                    })
                  }
                />
              </label>
            </div>
          ))}
          {acceptError ? (
            <p role="alert" className="text-destructive">
              {acceptError}
            </p>
          ) : null}
          <div className="flex gap-2">
            <Button type="submit" size="sm" disabled={saving}>
              提交验收
            </Button>
            <Button type="button" variant="outline" size="sm" onClick={() => setAcceptForm(null)}>
              取消
            </Button>
          </div>
        </form>
      ) : null}

      {returnForm ? (
        <form
          aria-label="退货表单"
          className="space-y-3 rounded-lg border p-4"
          onSubmit={submitReturn}
        >
          <h3 className="text-sm font-medium">退货登记（原到货记录保留）</h3>
          <div className="grid gap-3 sm:grid-cols-3">
            <label className="space-y-1 text-sm">
              <span>退货日期 *</span>
              <input
                type="date"
                aria-label="退货日期"
                className={`${fieldClass} w-full`}
                value={returnForm.returned_on}
                onChange={(event) => setReturnForm({ ...returnForm, returned_on: event.target.value })}
              />
            </label>
            <label className="space-y-1 text-sm sm:col-span-2">
              <span>退货原因</span>
              <input
                aria-label="退货原因"
                className={`${fieldClass} w-full`}
                value={returnForm.reason}
                onChange={(event) => setReturnForm({ ...returnForm, reason: event.target.value })}
              />
            </label>
          </div>
          {returnForm.lines.map((line, index) => (
            <div key={line.order_line_id} className="grid gap-2 rounded border p-2 sm:grid-cols-3">
              <label className="space-y-1 text-xs">
                <span>退货数量</span>
                <input
                  aria-label={`退货第${index + 1}行数量`}
                  className={`${fieldClass} w-full`}
                  value={line.accepted_quantity}
                  onChange={(event) =>
                    setReturnForm({
                      ...returnForm,
                      lines: returnForm.lines.map((item, i) =>
                        i === index ? { ...item, accepted_quantity: event.target.value } : item,
                      ),
                    })
                  }
                />
              </label>
              <label className="space-y-1 text-xs sm:col-span-2">
                <span>行备注</span>
                <input
                  aria-label={`退货第${index + 1}行原因`}
                  className={`${fieldClass} w-full`}
                  value={line.issue}
                  onChange={(event) =>
                    setReturnForm({
                      ...returnForm,
                      lines: returnForm.lines.map((item, i) =>
                        i === index ? { ...item, issue: event.target.value } : item,
                      ),
                    })
                  }
                />
              </label>
            </div>
          ))}
          {returnError ? (
            <p role="alert" className="text-destructive">
              {returnError}
            </p>
          ) : null}
          <div className="flex gap-2">
            <Button type="submit" size="sm" disabled={saving}>
              登记退货
            </Button>
            <Button type="button" variant="outline" size="sm" onClick={() => setReturnForm(null)}>
              取消
            </Button>
          </div>
        </form>
      ) : null}

      <div className="space-y-1">
        <h3 className="text-sm font-medium">验收与退货历史</h3>
        {visibleReceipts.every((receipt) => receipt.acceptances.length === 0 && receipt.returns.length === 0) ? (
          <p className="text-xs text-muted-foreground">暂无验收或退货记录</p>
        ) : (
          <ul className="space-y-1 text-xs">
            {visibleReceipts.flatMap((receipt) => [
              ...receipt.acceptances.map((item) => (
                <li key={`a-${item.id}`}>
                  {receipt.order_code} 第 {receipt.batch_no} 批 · 验收 {item.accepted_on} ·{" "}
                  {LINE_RESULT_LABELS[item.result as LineResult] ?? item.result}
                  {item.remark ? ` · ${item.remark}` : ""}
                </li>
              )),
              ...receipt.returns.map((item) => (
                <li key={`r-${item.id}`}>
                  {receipt.order_code} 第 {receipt.batch_no} 批 · 退货 {item.returned_on}
                  {item.reason ? ` · ${item.reason}` : ""}
                </li>
              )),
            ])}
          </ul>
        )}
      </div>
      <p className="text-xs text-muted-foreground">
        可登记到货订单：{receivableOrders.length} 份（已发出或部分到货）
      </p>
    </section>
  );
}
