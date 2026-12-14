"use client";

import { useEffect, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { DataTable } from "@/components/ui/data-table";
import { StatusBadge } from "@/components/ui/status-badge";
import {
  changeProcurementOrderStatus,
  createProcurementOrder,
  describeApiError,
  getProcurementInquiry,
  getProcurementOrder,
  listProcurementInquiries,
  updateProcurementOrder,
  type Inquiry,
  type OrderDetail,
  type OrderStatus,
  type ProcurementAction,
  type PurchaseOrder,
  type PurchaseRequest,
  type Supplier,
} from "@/lib/api-client";

import {
  ACTION_CONFIRM_TEXT,
  ACTION_LABELS,
  AMOUNT_PATTERN,
  fieldClass,
  formatMoney,
  formatQuantity,
  ORDER_ACTIONS,
  ORDER_STATUS_LABELS,
  ORDER_STATUS_TONES,
  QUANTITY_PATTERN,
  today,
} from "./shared";
import { badge, DetailRow, type RunAction } from "./types";

interface OrdersSectionProps {
  projectId: string;
  orders: PurchaseOrder[];
  approvedRequests: PurchaseRequest[];
  inquiries: Inquiry[];
  suppliers: Supplier[];
  loading: boolean;
  saving: boolean;
  run: RunAction;
  onRetry: () => void;
}

interface OrderLineDraft {
  request_line_id: string;
  quantity: string;
  unit_price: string;
}

interface OrderFormState {
  request_id: string;
  quote_id: string;
  order_date: string;
  expected_delivery_date: string;
  remark: string;
  lines: OrderLineDraft[];
}

interface QuoteOption {
  quote_id: string;
  inquiry_id: string;
  inquiry_code: string;
  supplier_name: string;
  total_amount: string;
  revision: number;
}

export function OrdersSection({
  projectId,
  orders,
  approvedRequests,
  suppliers,
  loading,
  saving,
  run,
  onRetry,
}: OrdersSectionProps) {
  const [statusFilter, setStatusFilter] = useState<OrderStatus | "">("");
  const [supplierFilter, setSupplierFilter] = useState("");
  const [form, setForm] = useState<OrderFormState | null>(null);
  const [closedInquiries, setClosedInquiries] = useState<Inquiry[]>([]);
  const [quoteOptions, setQuoteOptions] = useState<QuoteOption[]>([]);
  const [inquiryError, setInquiryError] = useState<unknown>(null);
  const [formError, setFormError] = useState("");
  const [detail, setDetail] = useState<OrderDetail | null>(null);
  const [detailError, setDetailError] = useState<unknown>(null);
  const [edit, setEdit] = useState<{ expected_delivery_date: string; remark: string } | null>(
    null,
  );
  const [pending, setPending] = useState<{ order: PurchaseOrder; action: ProcurementAction } | null>(
    null,
  );

  useEffect(() => {
    let current = true;
    setInquiryError(null);
    listProcurementInquiries(projectId, { status: "closed" })
      .then((result) => {
        if (current) setClosedInquiries(result.data);
      })
      .catch((cause: unknown) => {
        if (current) setInquiryError(cause);
      });
    return () => {
      current = false;
    };
  }, [projectId, form]);

  /** 选定申请后加载其已结束询价的报价，供选择来源报价。 */
  useEffect(() => {
    if (!form?.request_id) {
      setQuoteOptions([]);
      return;
    }
    let current = true;
    const related = closedInquiries.filter((item) => item.request_id === form.request_id);
    setInquiryError(null);
    Promise.all(related.map((item) => getProcurementInquiry(projectId, item.id)))
      .then((details) => {
        if (!current) return;
        setQuoteOptions(
          details.flatMap((detail) =>
            detail.data.quotes.map((quote) => ({
              quote_id: quote.id,
              inquiry_id: detail.data.id,
              inquiry_code: detail.data.code,
              supplier_name: quote.supplier_name,
              total_amount: quote.total_amount,
              revision: quote.revision,
            })),
          ),
        );
      })
      .catch((cause: unknown) => {
        if (current) setInquiryError(cause);
      });
    return () => {
      current = false;
    };
  }, [projectId, form?.request_id, closedInquiries]);

  const visible = orders.filter((order) => {
    if (statusFilter && order.status !== statusFilter) return false;
    if (supplierFilter && order.supplier_id !== supplierFilter) return false;
    return true;
  });

  const candidateRequests = approvedRequests.filter((request) =>
    closedInquiries.some((item) => item.request_id === request.id),
  );

  function startCreate() {
    setForm({
      request_id: candidateRequests[0]?.id ?? "",
      quote_id: "",
      order_date: today(),
      expected_delivery_date: today(),
      remark: "",
      lines: [],
    });
    setFormError("");
  }

  function submitForm(event: FormEvent) {
    event.preventDefault();
    if (!form) return;
    if (!form.request_id) {
      setFormError("请选择已批准的采购申请");
      return;
    }
    if (!form.quote_id) {
      setFormError("请选择来源报价（须来自已结束的询价）");
      return;
    }
    if (!form.order_date || !form.expected_delivery_date) {
      setFormError("请填写订单日期与预计交货日期");
      return;
    }
    for (const [index, line] of form.lines.entries()) {
      const label = `第 ${index + 1} 行`;
      if (!QUANTITY_PATTERN.test(line.quantity) || Number(line.quantity) <= 0) {
        setFormError(`${label}：订单数量必须大于 0，最多三位小数`);
        return;
      }
      if (!AMOUNT_PATTERN.test(line.unit_price)) {
        setFormError(`${label}：单价必须为非负数字，最多两位小数`);
        return;
      }
    }
    setFormError("");
    void run(async () => {
      await createProcurementOrder(projectId, {
        request_id: form.request_id,
        quote_id: form.quote_id,
        order_date: form.order_date,
        expected_delivery_date: form.expected_delivery_date,
        remark: form.remark.trim(),
        lines:
          form.lines.length === 0
            ? undefined
            : form.lines.map((line) => ({
                request_line_id: line.request_line_id,
                quantity: line.quantity,
                unit_price: line.unit_price,
              })),
      });
      setForm(null);
    }, "采购订单已创建（草稿），发出前可修改关键内容");
  }

  async function loadDetail(order: PurchaseOrder) {
    setDetailError(null);
    try {
      const result = await getProcurementOrder(projectId, order.id);
      setDetail(result.data);
      setEdit(null);
    } catch (cause) {
      setDetail(null);
      setDetailError(cause);
    }
  }

  async function confirmStatus() {
    if (!pending) return;
    const target = pending.order;
    const ok = await run(
      () => changeProcurementOrderStatus(projectId, target.id, { action: pending.action }),
      `${target.code} 已执行：${ACTION_LABELS[pending.action]}`,
    );
    setPending(null);
    if (ok && detail?.id === target.id) await loadDetail(target);
  }

  async function saveEdit(event: FormEvent) {
    event.preventDefault();
    if (!detail || !edit) return;
    const ok = await run(
      () =>
        updateProcurementOrder(projectId, detail.id, {
          expected_delivery_date: edit.expected_delivery_date,
          remark: edit.remark.trim(),
        }),
      "订单已更新（发出后仅允许修改交货日期与备注，并保留变更记录）",
    );
    if (ok) await loadDetail(detail);
  }

  return (
    <section aria-label="采购订单" className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-lg font-semibold">采购订单</h2>
        <Button
          type="button"
          size="sm"
          disabled={candidateRequests.length === 0}
          onClick={startCreate}
        >
          新建采购订单
        </Button>
      </div>
      <p className="text-xs text-muted-foreground">
        订单必须来自已批准申请与已结束询价中的选定报价；采购订单金额为采购口径，不会自动计入成本模块的已确认支出。
      </p>
      {!form && inquiryError !== null ? (
        <p role="alert" className="text-destructive">
          询价列表加载失败：{describeApiError(inquiryError).description}
        </p>
      ) : null}

      {form ? (
        <form aria-label="采购订单表单" className="space-y-3 rounded-lg border p-4" onSubmit={submitForm}>
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="space-y-1 text-sm">
              <span>来源采购申请 *</span>
              <select
                aria-label="来源采购申请"
                className={`${fieldClass} w-full`}
                value={form.request_id}
                onChange={(event) =>
                  setForm({ ...form, request_id: event.target.value, quote_id: "", lines: [] })
                }
              >
                <option value="">请选择</option>
                {candidateRequests.map((request) => (
                  <option key={request.id} value={request.id}>
                    {request.code} · {request.title}
                  </option>
                ))}
              </select>
            </label>
            <label className="space-y-1 text-sm">
              <span>来源报价 *</span>
              <select
                aria-label="来源报价"
                className={`${fieldClass} w-full`}
                value={form.quote_id}
                onChange={(event) => {
                  const quoteId = event.target.value;
                  setForm({ ...form, quote_id: quoteId, lines: [] });
                }}
              >
                <option value="">请选择（来自已结束询价）</option>
                {quoteOptions.map((option) => (
                  <option key={option.quote_id} value={option.quote_id}>
                    {option.inquiry_code} · {option.supplier_name} · 总额{" "}
                    {formatMoney(option.total_amount)} · 版本 {option.revision}
                  </option>
                ))}
              </select>
            </label>
            <label className="space-y-1 text-sm">
              <span>订单日期 *</span>
              <input
                type="date"
                aria-label="订单日期"
                className={`${fieldClass} w-full`}
                value={form.order_date}
                onChange={(event) => setForm({ ...form, order_date: event.target.value })}
              />
            </label>
            <label className="space-y-1 text-sm">
              <span>预计交货日期 *</span>
              <input
                type="date"
                aria-label="预计交货日期"
                className={`${fieldClass} w-full`}
                value={form.expected_delivery_date}
                onChange={(event) =>
                  setForm({ ...form, expected_delivery_date: event.target.value })
                }
              />
            </label>
          </div>
          <label className="block space-y-1 text-sm">
            <span>订单备注</span>
            <textarea
              aria-label="订单备注"
              className={`${fieldClass} w-full`}
              value={form.remark}
              onChange={(event) => setForm({ ...form, remark: event.target.value })}
            />
          </label>
          <p role="note" className="text-xs text-muted-foreground">
            未指定明细时按来源报价的全部明细生成订单；单价必须与报价一致，数量不得超过申请数量。
          </p>
          {inquiryError !== null ? (
            <p role="alert" className="text-destructive">
              询价列表加载失败：{describeApiError(inquiryError).description}
            </p>
          ) : null}
          {formError ? (
            <p role="alert" className="text-destructive">
              {formError}
            </p>
          ) : null}
          <div className="flex gap-2">
            <Button type="submit" size="sm" disabled={saving}>
              创建订单
            </Button>
            <Button type="button" variant="outline" size="sm" onClick={() => setForm(null)}>
              取消
            </Button>
          </div>
        </form>
      ) : null}

      <div className="flex flex-wrap items-center gap-2">
        <select
          aria-label="订单状态筛选"
          className={fieldClass}
          value={statusFilter}
          onChange={(event) => setStatusFilter(event.target.value as OrderStatus | "")}
        >
          <option value="">全部状态</option>
          {Object.entries(ORDER_STATUS_LABELS).map(([key, label]) => (
            <option key={key} value={key}>
              {label}
            </option>
          ))}
        </select>
        <select
          aria-label="订单供应商筛选"
          className={fieldClass}
          value={supplierFilter}
          onChange={(event) => setSupplierFilter(event.target.value)}
        >
          <option value="">全部供应商</option>
          {suppliers.map((supplier) => (
            <option key={supplier.id} value={supplier.id}>
              {supplier.name}
            </option>
          ))}
        </select>
      </div>

      <DataTable
        caption="采购订单列表"
        isLoading={loading && orders.length === 0}
        onRetry={onRetry}
        rows={visible}
        rowKey={(row) => row.id}
        emptyTitle="暂无采购订单"
        emptyDescription="订单需要已批准申请与已结束询价的报价。"
        columns={[
          { key: "code", header: "订单编号" },
          { key: "supplier_name", header: "供应商" },
          { key: "request_code", header: "来源申请" },
          { key: "order_date", header: "订单日期" },
          { key: "expected_delivery_date", header: "预计交货" },
          {
            key: "total_amount",
            header: "订单金额",
            align: "right",
            render: (row) => formatMoney(row.total_amount),
          },
          {
            key: "accepted_quantity",
            header: "合格到货",
            align: "right",
            render: (row) => formatQuantity(row.accepted_quantity),
          },
          {
            key: "pending_quantity",
            header: "待到货",
            align: "right",
            render: (row) => formatQuantity(row.pending_quantity),
          },
          {
            key: "status",
            header: "状态",
            render: (row) => {
              const info = badge(ORDER_STATUS_TONES, ORDER_STATUS_LABELS, row.status);
              return <StatusBadge label={info.label} tone={info.tone} />;
            },
          },
          {
            key: "actions",
            header: "操作",
            render: (row) => (
              <div className="flex flex-wrap gap-2">
                <Button type="button" variant="outline" size="sm" onClick={() => void loadDetail(row)}>
                  详情
                </Button>
                {ORDER_ACTIONS[row.status].map((action) => (
                  <Button
                    key={action}
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => setPending({ order: row, action })}
                  >
                    {ACTION_LABELS[action]}
                  </Button>
                ))}
              </div>
            ),
          },
        ]}
      />

      {detailError !== null ? (
        <p role="alert" className="text-destructive">
          订单详情加载失败：{describeApiError(detailError).description}
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => {
              const order = orders.find((item) => item.id === detail?.id);
              if (order) void loadDetail(order);
            }}
          >
            重试
          </Button>
        </p>
      ) : null}

      {detail ? (
        <div className="space-y-3 rounded-lg border p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-medium">
              {detail.code} · {ORDER_STATUS_LABELS[detail.status]}
            </h3>
            <div className="flex gap-2">
              {detail.status !== "closed" && detail.status !== "cancelled" ? (
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() =>
                    setEdit({
                      expected_delivery_date: detail.expected_delivery_date,
                      remark: detail.remark,
                    })
                  }
                >
                  修改交货/备注
                </Button>
              ) : null}
              <Button type="button" variant="outline" size="sm" onClick={() => setDetail(null)}>
                收起
              </Button>
            </div>
          </div>
          <div className="grid gap-1 sm:grid-cols-2">
            <DetailRow label="供应商">{detail.supplier_name}</DetailRow>
            <DetailRow label="来源申请">{detail.request_code}</DetailRow>
            <DetailRow label="来源询价">{detail.inquiry_code}</DetailRow>
            <DetailRow label="来源报价">
              版本 {detail.quote_revision} · 报价总额 {formatMoney(detail.quote.total_amount)}
            </DetailRow>
            <DetailRow label="订单金额">{formatMoney(detail.total_amount)}</DetailRow>
            <DetailRow label="预计交货">{detail.expected_delivery_date}</DetailRow>
            <DetailRow label="待到货数量">{formatQuantity(detail.pending_quantity)}</DetailRow>
            <DetailRow label="不合格数量">{formatQuantity(detail.rejected_quantity)}</DetailRow>
            {detail.pending_reason ? (
              <DetailRow label="到货状态说明">{detail.pending_reason}</DetailRow>
            ) : null}
          </div>
          {edit ? (
            <form aria-label="修改订单表单" className="flex flex-wrap items-end gap-2" onSubmit={saveEdit}>
              <label className="space-y-1 text-sm">
                <span>预计交货日期</span>
                <input
                  type="date"
                  aria-label="修改预计交货日期"
                  className={fieldClass}
                  value={edit.expected_delivery_date}
                  onChange={(event) =>
                    setEdit({ ...edit, expected_delivery_date: event.target.value })
                  }
                />
              </label>
              <label className="space-y-1 text-sm">
                <span>备注</span>
                <input
                  aria-label="修改订单备注"
                  className={fieldClass}
                  value={edit.remark}
                  onChange={(event) => setEdit({ ...edit, remark: event.target.value })}
                />
              </label>
              <Button type="submit" size="sm" disabled={saving}>
                保存
              </Button>
              <Button type="button" variant="outline" size="sm" onClick={() => setEdit(null)}>
                取消
              </Button>
            </form>
          ) : null}
          <div className="overflow-x-auto rounded border">
            <table className="w-full text-sm">
              <caption className="sr-only">采购订单明细</caption>
              <thead className="bg-muted/60 text-muted-foreground">
                <tr>
                  <th className="px-3 py-2 text-left font-medium">行号</th>
                  <th className="px-3 py-2 text-left font-medium">名称</th>
                  <th className="px-3 py-2 text-left font-medium">单位</th>
                  <th className="px-3 py-2 text-right font-medium">订单数量</th>
                  <th className="px-3 py-2 text-right font-medium">累计到货</th>
                  <th className="px-3 py-2 text-right font-medium">合格</th>
                  <th className="px-3 py-2 text-right font-medium">待到货</th>
                  <th className="px-3 py-2 text-right font-medium">单价</th>
                  <th className="px-3 py-2 text-right font-medium">金额</th>
                </tr>
              </thead>
              <tbody>
                {detail.lines.map((line) => (
                  <tr key={line.id} className="border-t">
                    <td className="px-3 py-2">{line.line_no}</td>
                    <td className="px-3 py-2">
                      {line.name}
                      <span className="ml-1 text-xs text-muted-foreground">
                        申请行 {line.request_line_no}
                      </span>
                    </td>
                    <td className="px-3 py-2">{line.unit}</td>
                    <td className="px-3 py-2 text-right">{formatQuantity(line.quantity)}</td>
                    <td className="px-3 py-2 text-right">{formatQuantity(line.received_quantity)}</td>
                    <td className="px-3 py-2 text-right">{formatQuantity(line.accepted_quantity)}</td>
                    <td className="px-3 py-2 text-right">{formatQuantity(line.pending_quantity)}</td>
                    <td className="px-3 py-2 text-right">{formatMoney(line.unit_price)}</td>
                    <td className="px-3 py-2 text-right">{formatMoney(line.amount)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div>
            <h4 className="text-xs font-medium text-muted-foreground">变更与状态记录</h4>
            {detail.history.length === 0 && detail.status_events.length === 0 ? (
              <p className="text-xs text-muted-foreground">暂无记录</p>
            ) : (
              <ul className="space-y-1 text-xs">
                {[...detail.status_events, ...detail.history].map((event, index) => (
                  <li key={index}>
                    {event.at ?? ""} · {event.action ?? ""}
                    {event.status ? ` → ${event.status}` : ""}
                    {event.comment ? ` · ${event.comment}` : ""}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      ) : null}

      <ConfirmDialog
        open={pending !== null}
        title={pending ? `${ACTION_LABELS[pending.action]}：${pending.order.code}` : ""}
        description={pending ? ACTION_CONFIRM_TEXT[pending.action] : ""}
        confirmText={pending ? ACTION_LABELS[pending.action] : "确认"}
        tone={pending?.action === "cancel" ? "danger" : "default"}
        isConfirming={saving}
        onConfirm={() => void confirmStatus()}
        onCancel={() => setPending(null)}
      />
    </section>
  );
}
