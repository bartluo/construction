"use client";

import { StatCard } from "./types";
import {
  formatMoney,
  formatQuantity,
  INQUIRY_STATUS_LABELS,
  ORDER_STATUS_LABELS,
  REQUEST_STATUS_LABELS,
  SUPPLIER_STATUS_LABELS,
} from "./shared";

interface OverviewProps {
  loading: boolean;
  data: {
    suppliers: Array<{ status: string }>;
    requests: Array<{ status: string }>;
    inquiries: Array<{ status: string }>;
    orders: Array<{ status: string; total_amount: string }>;
    receipts: Array<{ status: string }>;
    ledger: {
      totals: {
        order_total: string;
        issued_order_total: string;
        received_order_total: string;
        ordered_quantity: string;
        accepted_quantity: string;
        pending_quantity: string;
        rejected_quantity: string;
        order_count: number;
        request_count: number;
        inquiry_count: number;
        receipt_count: number;
      };
      rule: string;
      cost_boundary: string;
    } | null;
  };
}

function countBy(items: Array<{ status: string }>, status: string): number {
  return items.filter((item) => item.status === status).length;
}

export function OverviewSection({ data, loading }: OverviewProps) {
  const totals = data.ledger?.totals;
  const statusRows = [
    ...Object.entries(REQUEST_STATUS_LABELS).map(([key, label]) => ({
      key: `request-${key}`,
      scope: "采购申请",
      label,
      count: countBy(data.requests, key),
    })),
    ...Object.entries(INQUIRY_STATUS_LABELS).map(([key, label]) => ({
      key: `inquiry-${key}`,
      scope: "询价",
      label,
      count: countBy(data.inquiries, key),
    })),
    ...Object.entries(ORDER_STATUS_LABELS).map(([key, label]) => ({
      key: `order-${key}`,
      scope: "采购订单",
      label,
      count: countBy(data.orders, key),
    })),
  ];

  return (
    <section aria-label="采购总览" className="space-y-3">
      <h2 className="text-lg font-semibold">采购总览</h2>
      {loading && !totals ? <p role="status">正在加载采购数据…</p> : null}
      {totals ? (
        <>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <StatCard
              label="采购订单总额"
              value={formatMoney(totals.order_total)}
              hint={`订单 ${totals.order_count} 份（采购口径，不等于实际成本支出）`}
            />
            <StatCard
              label="已发出订单金额"
              value={formatMoney(totals.issued_order_total)}
              hint="含已发出、部分到货与已到货订单"
            />
            <StatCard
              label="已到货订单金额"
              value={formatMoney(totals.received_order_total)}
              hint={`到货批次 ${totals.receipt_count} 次`}
            />
            <StatCard
              label="待到货数量"
              value={formatQuantity(totals.pending_quantity)}
              hint={`不合格数量 ${formatQuantity(totals.rejected_quantity)}`}
            />
          </div>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <StatCard
              label="供应商"
              value={String(data.suppliers.length)}
              hint={`启用 ${data.suppliers.filter((item) => item.status === "active").length} · 停用 ${data.suppliers.filter((item) => item.status === "disabled").length}`}
            />
            <StatCard
              label="采购申请"
              value={String(totals.request_count)}
              hint={`已批准 ${countBy(data.requests, "approved")}`}
            />
            <StatCard
              label="询价"
              value={String(totals.inquiry_count)}
              hint={`询价中 ${countBy(data.inquiries, "open")}`}
            />
            <StatCard
              label="订单数量进度"
              value={`${formatQuantity(totals.accepted_quantity)} / ${formatQuantity(totals.ordered_quantity)}`}
              hint="合格到货数量 / 订单数量"
            />
          </div>
          <div className="overflow-x-auto rounded-lg border">
            <table className="w-full text-sm">
              <caption className="sr-only">采购单据状态数量</caption>
              <thead className="bg-muted/60 text-muted-foreground">
                <tr>
                  <th className="px-4 py-2 text-left font-medium">单据</th>
                  <th className="px-4 py-2 text-left font-medium">状态</th>
                  <th className="px-4 py-2 text-right font-medium">数量</th>
                </tr>
              </thead>
              <tbody>
                {statusRows.map((row) => (
                  <tr key={row.key} className="border-t">
                    <td className="px-4 py-2">{row.scope}</td>
                    <td className="px-4 py-2">{row.label}</td>
                    <td className="px-4 py-2 text-right">{row.count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="text-xs text-muted-foreground">
            供应商状态说明：{Object.entries(SUPPLIER_STATUS_LABELS)
              .map(([key, label]) => `${label}（${key}）`)
              .join("、")}
            ；统计口径：{data.ledger?.rule}
          </p>
          <p role="note" className="text-xs text-amber-800">
            成本边界：{data.ledger?.cost_boundary}
          </p>
        </>
      ) : null}
    </section>
  );
}
