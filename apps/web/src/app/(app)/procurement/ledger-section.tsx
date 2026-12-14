"use client";

import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { DataTable } from "@/components/ui/data-table";
import { StatusBadge } from "@/components/ui/status-badge";
import {
  describeApiError,
  getProcurementLedger,
  type LedgerFilters,
  type OrderStatus,
  type ProcurementLedger,
  type Supplier,
} from "@/lib/api-client";

import {
  fieldClass,
  formatMoney,
  formatQuantity,
  ORDER_STATUS_LABELS,
  ORDER_STATUS_TONES,
} from "./shared";
import { StatCard } from "./types";

interface LedgerSectionProps {
  projectId: string;
  suppliers: Supplier[];
  loading: boolean;
}

export function LedgerSection({ projectId, suppliers, loading }: LedgerSectionProps) {
  const [filters, setFilters] = useState<LedgerFilters>({});
  const [applied, setApplied] = useState<LedgerFilters>({});
  const [ledger, setLedger] = useState<ProcurementLedger | null>(null);
  const [ledgerLoading, setLedgerLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [refresh, setRefresh] = useState(0);
  const [scope, setScope] = useState<"order" | "supplier">("order");

  useEffect(() => {
    let current = true;
    setLedgerLoading(true);
    setError(null);
    getProcurementLedger(projectId, applied)
      .then((result) => {
        if (current) setLedger(result.data);
      })
      .catch((cause: unknown) => {
        if (current) setError(cause);
      })
      .finally(() => {
        if (current) setLedgerLoading(false);
      });
    return () => {
      current = false;
    };
  }, [projectId, applied, refresh]);

  const totals = ledger?.totals;

  return (
    <section aria-label="采购台账" className="space-y-3">
      <h2 className="text-lg font-semibold">采购台账</h2>
      <div className="flex flex-wrap items-end gap-2">
        <label className="space-y-1 text-sm">
          <span>供应商</span>
          <select
            aria-label="台账供应商筛选"
            className={`${fieldClass} block`}
            value={filters.supplier_id ?? ""}
            onChange={(event) => setFilters({ ...filters, supplier_id: event.target.value })}
          >
            <option value="">全部供应商</option>
            {suppliers.map((supplier) => (
              <option key={supplier.id} value={supplier.id}>
                {supplier.name}
              </option>
            ))}
          </select>
        </label>
        <label className="space-y-1 text-sm">
          <span>订单状态</span>
          <select
            aria-label="台账订单状态筛选"
            className={`${fieldClass} block`}
            value={filters.status ?? ""}
            onChange={(event) =>
              setFilters({ ...filters, status: event.target.value as OrderStatus | "" })
            }
          >
            <option value="">全部状态</option>
            {Object.entries(ORDER_STATUS_LABELS).map(([key, label]) => (
              <option key={key} value={key}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label className="space-y-1 text-sm">
          <span>订单日期起</span>
          <input
            type="date"
            aria-label="台账起始日期"
            className={`${fieldClass} block`}
            value={filters.date_from ?? ""}
            onChange={(event) => setFilters({ ...filters, date_from: event.target.value })}
          />
        </label>
        <label className="space-y-1 text-sm">
          <span>订单日期止</span>
          <input
            type="date"
            aria-label="台账截止日期"
            className={`${fieldClass} block`}
            value={filters.date_to ?? ""}
            onChange={(event) => setFilters({ ...filters, date_to: event.target.value })}
          />
        </label>
        <Button type="button" size="sm" onClick={() => setApplied({ ...filters })}>
          应用筛选
        </Button>
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={() => {
            setFilters({});
            setApplied({});
          }}
        >
          清除筛选
        </Button>
        <Button type="button" variant="outline" size="sm" onClick={() => setRefresh((v) => v + 1)}>
          刷新
        </Button>
      </div>

      {ledgerLoading || (loading && !ledger) ? <p role="status">正在加载采购台账…</p> : null}
      {error !== null ? (
        <p role="alert" className="text-destructive">
          采购台账加载失败：{describeApiError(error).description}
          <Button type="button" variant="outline" size="sm" onClick={() => setRefresh((v) => v + 1)}>
            重试
          </Button>
        </p>
      ) : null}

      {totals && error === null ? (
        <>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            <StatCard label="采购订单总额" value={formatMoney(totals.order_total)} />
            <StatCard label="已发出订单金额" value={formatMoney(totals.issued_order_total)} />
            <StatCard label="已到货订单金额" value={formatMoney(totals.received_order_total)} />
            <StatCard label="订单数量" value={formatQuantity(totals.ordered_quantity)} />
            <StatCard label="合格到货数量" value={formatQuantity(totals.accepted_quantity)} />
            <StatCard label="待到货数量" value={formatQuantity(totals.pending_quantity)} />
            <StatCard label="不合格数量" value={formatQuantity(totals.rejected_quantity)} />
            <StatCard label="采购申请 / 询价" value={`${totals.request_count} / ${totals.inquiry_count}`} />
            <StatCard label="订单 / 到货批次" value={`${totals.order_count} / ${totals.receipt_count}`} />
          </div>

          <div className="flex gap-2">
            <Button
              type="button"
              variant={scope === "order" ? "default" : "outline"}
              size="sm"
              onClick={() => setScope("order")}
            >
              订单维度
            </Button>
            <Button
              type="button"
              variant={scope === "supplier" ? "default" : "outline"}
              size="sm"
              onClick={() => setScope("supplier")}
            >
              供应商维度
            </Button>
          </div>

          {scope === "order" ? (
            <DataTable
              caption="订单维度台账"
              rows={ledger.orders}
              rowKey={(row) => row.order_id}
              emptyTitle="筛选条件下暂无订单"
              emptyDescription="调整供应商、状态或日期区间后重试。"
              columns={[
                { key: "code", header: "订单编号" },
                { key: "supplier_name", header: "供应商" },
                { key: "request_code", header: "来源申请" },
                { key: "order_date", header: "订单日期" },
                {
                  key: "total_amount",
                  header: "订单金额",
                  align: "right",
                  render: (row) => formatMoney(row.total_amount),
                },
                {
                  key: "ordered_quantity",
                  header: "订单数量",
                  align: "right",
                  render: (row) => formatQuantity(row.ordered_quantity),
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
                  key: "rejected_quantity",
                  header: "不合格",
                  align: "right",
                  render: (row) => formatQuantity(row.rejected_quantity),
                },
                {
                  key: "status",
                  header: "状态",
                  render: (row) => (
                    <StatusBadge
                      label={ORDER_STATUS_LABELS[row.status]}
                      tone={ORDER_STATUS_TONES[row.status]}
                    />
                  ),
                },
              ]}
            />
          ) : (
            <DataTable
              caption="供应商维度台账"
              rows={ledger.suppliers}
              rowKey={(row) => row.supplier_id}
              emptyTitle="筛选条件下暂无供应商汇总"
              emptyDescription="调整供应商、状态或日期区间后重试。"
              columns={[
                { key: "supplier_name", header: "供应商" },
                { key: "order_count", header: "订单数", align: "right" },
                {
                  key: "order_total",
                  header: "订单总额",
                  align: "right",
                  render: (row) => formatMoney(row.order_total),
                },
                {
                  key: "issued_order_total",
                  header: "已发出金额",
                  align: "right",
                  render: (row) => formatMoney(row.issued_order_total),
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
                  key: "rejected_quantity",
                  header: "不合格",
                  align: "right",
                  render: (row) => formatQuantity(row.rejected_quantity),
                },
              ]}
            />
          )}

          <div className="grid gap-3 sm:grid-cols-3">
            <StatCard
              label="台账内采购申请"
              value={String(ledger.requests.length)}
              hint="按筛选结果中的来源申请统计"
            />
            <StatCard
              label="台账内询价"
              value={String(ledger.inquiries.length)}
              hint="按筛选结果中的来源询价统计"
            />
            <StatCard
              label="台账内到货批次"
              value={String(ledger.receipts.length)}
              hint="保留每次到货与验收历史"
            />
          </div>
          <p className="text-xs text-muted-foreground">统计口径：{ledger.rule}</p>
          <p role="note" className="text-xs text-amber-800">
            成本边界：{ledger.cost_boundary}
          </p>
        </>
      ) : null}
    </section>
  );
}
