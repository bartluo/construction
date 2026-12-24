"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { StatusBadge, type StatusTone } from "@/components/ui/status-badge";
import {
  createMaterialCostAllocation,
  createMaterialCostReversal,
  describeApiError,
  getMaterialCostSummary,
  getSiteLogCostPreview,
  type AllocationHistoryLine,
  type MaterialCostSourceLine,
  type MaterialCostSummary,
  type UsageCostPreview,
} from "@/lib/api-client";

const fieldClass = "rounded border bg-background px-3 py-2 text-sm";

export const MATERIAL_COST_STATUS_LABELS: Record<UsageCostPreview["status"], string> = {
  allocated: "已归集",
  partial: "可归集",
  not_allocatable: "不可归集",
  blocked: "缺少来源分配",
};

const STATUS_TONES: Record<UsageCostPreview["status"], StatusTone> = {
  allocated: "success",
  partial: "info",
  not_allocatable: "warning",
  blocked: "warning",
};

/** 后端返回精确 Decimal 字符串；展示保留两位小数并加千分位，不在前端做累计运算。 */
function money(value: string | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  const amount = Number(value);
  if (!Number.isFinite(amount)) return value;
  return amount.toLocaleString("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function quantity(value: string | null | undefined, unit: string): string {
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

type LoadState<T> =
  | { phase: "idle" }
  | { phase: "loading" }
  | { phase: "ready"; data: T }
  | { phase: "error"; message: string };

interface Confirmation {
  usage: UsageCostPreview;
  source: MaterialCostSourceLine;
  requestId: string;
  quantity: string;
}

interface ReversalConfirmation {
  line: AllocationHistoryLine;
  requestId: string;
  quantity: string;
  reason: string;
}

interface MaterialCostPanelProps {
  projectId: string;
}

function newRequestId(): string {
  if (typeof globalThis.crypto?.randomUUID === "function") {
    return globalThis.crypto.randomUUID();
  }
  return `mc-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

/**
 * 材料实际消耗成本归集面板（P1-INTEGRATION-018，FIX-02）。
 *
 * 按「来源分配」拆分预览与归集：每条归集明细绑定唯一 (使用记录, 出库流水, 来源分配)，
 * 使用对应采购订单明细单价与税率独立计价，不跨出库流水取价、不套用其他来源单价。
 * 每次明确归集操作生成独立 request_id：同一来源分配可分批归集，同一 request_id 重试
 * 复用原请求身份，失败后重试沿用同一 request_id；项目切换时清空旧数据并丢弃迟到响应。
 *
 * P1-INTEGRATION-019：每条原归集记录可追加不可变冲正记录（全额/部分），冲正金额作为成本
 * 冲减从已归集成本中扣除；冲正数量与原因必填，提交前二次确认，失败重试复用同一 request_id，
 * 明确发起新冲正才生成新 request_id；已全部冲正的记录禁用冲正入口。
 */
export function MaterialCostPanel({ projectId }: MaterialCostPanelProps) {
  const [siteLogId, setSiteLogId] = useState("");
  const [summary, setSummary] = useState<LoadState<MaterialCostSummary>>({ phase: "idle" });
  const [previews, setPreviews] = useState<LoadState<UsageCostPreview[]>>({ phase: "idle" });
  const [reloadToken, setReloadToken] = useState(0);
  const [pending, setPending] = useState<string | null>(null);
  const [confirming, setConfirming] = useState<Confirmation | null>(null);
  const [reversing, setReversing] = useState<ReversalConfirmation | null>(null);
  const [reversalError, setReversalError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    setSiteLogId("");
    setSummary({ phase: "idle" });
    setPreviews({ phase: "idle" });
    setPending(null);
    setConfirming(null);
    setReversing(null);
    setReversalError(null);
    setActionError(null);
    setNotice(null);
  }, [projectId]);

  useEffect(() => {
    if (!projectId) return;
    let current = true;
    setSummary({ phase: "loading" });
    getMaterialCostSummary(projectId)
      .then((result) => {
        if (current) setSummary({ phase: "ready", data: result.data });
      })
      .catch((cause: unknown) => {
        if (current) setSummary({ phase: "error", message: describeApiError(cause).description });
      });
    return () => {
      current = false;
    };
  }, [projectId, reloadToken]);

  useEffect(() => {
    if (!projectId || !siteLogId) {
      setPreviews({ phase: "idle" });
      return;
    }
    let current = true;
    setPreviews({ phase: "loading" });
    getSiteLogCostPreview(projectId, siteLogId)
      .then((result) => {
        if (current) setPreviews({ phase: "ready", data: result.data });
      })
      .catch((cause: unknown) => {
        if (current) setPreviews({ phase: "error", message: describeApiError(cause).description });
      });
    return () => {
      current = false;
    };
  }, [projectId, siteLogId, reloadToken]);

  async function submit(confirmation: Confirmation) {
    if (!projectId || pending !== null) return;
    const { usage, source, requestId, quantity } = confirmation;
    setPending(requestId);
    setActionError(null);
    setNotice(null);
    try {
      const response = await createMaterialCostAllocation(projectId, {
        site_log_id: usage.site_log_id,
        usage_record_id: usage.usage_record_id,
        movement_id: source.movement_id,
        allocation_id: source.allocation_id,
        request_id: requestId,
        quantity,
      });
      setNotice(
        response.data.idempotent_replay
          ? `请求 ${requestId} 已归集，返回既有记录（金额 ${response.data.record.amount} 元），未重复入账。`
          : `已归集来源分配 ${source.allocation_id} 的材料实际成本 ${response.data.record.amount} 元（数量 ${response.data.record.quantity} ${usage.unit}，操作 ${requestId}）。`,
      );
      setConfirming(null);
      setReloadToken((value) => value + 1);
      window.dispatchEvent(
        new CustomEvent("material-cost-allocations-updated", { detail: { projectId } }),
      );
    } catch (cause) {
      // 失败/超时保留同一 requestId，用户重试不会生成新操作
      setActionError(describeApiError(cause).description);
    } finally {
      setPending(null);
    }
  }

  async function submitReversal(confirmation: ReversalConfirmation) {
    if (!projectId || pending !== null) return;
    const { line, requestId, quantity: reversalQuantity, reason } = confirmation;
    setPending(requestId);
    setReversalError(null);
    setActionError(null);
    setNotice(null);
    try {
      const response = await createMaterialCostReversal(projectId, {
        original_allocation_id: line.record.id,
        request_id: requestId,
        quantity: reversalQuantity,
        reason,
      });
      const { record: reversal, idempotent_replay: replayed } = response.data;
      setNotice(
        replayed
          ? `请求 ${requestId} 已冲正，返回既有冲正记录（成本冲减 ${reversal.amount} 元），未重复冲减。`
          : `已冲正原归集记录 ${reversal.original_allocation_id}：冲减数量 ${reversal.quantity} ${line.record.unit}，成本冲减 ${reversal.amount} 元（操作 ${requestId}）。`,
      );
      setReversing(null);
      setReloadToken((value) => value + 1);
      window.dispatchEvent(
        new CustomEvent("material-cost-allocations-updated", { detail: { projectId } }),
      );
    } catch (cause) {
      // 失败/超时保留同一 requestId 与冲正参数，用户重试不会生成新冲正
      setReversalError(describeApiError(cause).description);
    } finally {
      setPending(null);
    }
  }

  const summaryData = summary.phase === "ready" ? summary.data : null;

  return (
    <section aria-label="材料实际消耗成本" className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <div>
          <h2 className="text-lg font-semibold">材料实际消耗成本归集</h2>
          <p className="text-xs text-muted-foreground">
            预算、合同、采购金额、材料入库金额与现场实际消耗成本分属不同口径，不可相加。
          </p>
        </div>
        <Button type="button" variant="outline" onClick={() => setReloadToken((v) => v + 1)}>
          刷新材料成本
        </Button>
      </div>

      {summary.phase === "loading" ? <p role="status">正在加载材料成本汇总…</p> : null}
      {summary.phase === "error" ? (
        <p role="alert" className="text-destructive">
          材料成本汇总加载失败：{summary.message}{" "}
          <Button type="button" onClick={() => setReloadToken((v) => v + 1)}>
            重试
          </Button>
        </p>
      ) : null}
      {summaryData !== null ? (
        <>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-lg border p-3">
              <div className="text-xs text-muted-foreground">
                已归集实际消耗成本（{summaryData.currency}）
              </div>
              <div className="text-xl font-semibold">{money(summaryData.allocated_amount)}</div>
              <div className="text-xs text-muted-foreground">
                记录 {summaryData.allocation_count} 条 · 数量 {summaryData.allocated_quantity}
              </div>
              <div className="text-xs text-muted-foreground">
                成本冲减 {money(summaryData.reversed_amount)} 元 · 冲正数量{" "}
                {summaryData.reversed_quantity} · 冲正 {summaryData.reversal_count} 条
              </div>
            </div>
            <div className="rounded-lg border p-3">
              <div className="text-xs text-muted-foreground">已核实可追溯数量</div>
              <div className="text-xl font-semibold">{money(summaryData.verified_quantity)}</div>
              <div className="text-xs text-muted-foreground">
                失效来源 {summaryData.invalid_source_quantity} · 未覆盖{" "}
                {summaryData.uncovered_quantity}
              </div>
            </div>
            <div className="rounded-lg border p-3">
              <div className="text-xs text-muted-foreground">待核实 / 不可归集</div>
              <div className="text-xl font-semibold">
                {money(summaryData.pending_quantity)} / {money(summaryData.unverifiable_quantity)}
              </div>
              <div className="text-xs text-muted-foreground">
                待核实 {summaryData.pending_usage_count} 条 · 缺来源分配{" "}
                {summaryData.blocked_usage_count} 条
              </div>
            </div>
            <div className="rounded-lg border p-3">
              <div className="text-xs text-muted-foreground">金额不可核实来源</div>
              <div className="text-xl font-semibold">
                {summaryData.amount_unverifiable_source_count} 条
              </div>
              <div className="text-xs text-muted-foreground">
                数量可追溯但无采购单价，不计入已归集金额
              </div>
            </div>
          </div>
          <p className="text-xs text-muted-foreground">{summaryData.rule}</p>
          {summaryData.pending_rows.length > 0 ? (
            <div className="space-y-2">
              <h3 className="text-sm font-semibold">待核实材料（不计入已归集成本）</h3>
              <ul className="space-y-1 text-sm">
                {summaryData.pending_rows.map((row) => (
                  <li key={row.key} className="rounded border p-2">
                    {row.name || row.key}
                    {row.code ? `（${row.code}）` : ""} · 待核实 {row.pending_quantity}
                    {row.unit ? ` ${row.unit}` : ""} · 缺来源分配 {row.unverifiable_quantity}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
        </>
      ) : null}

      <div className="flex flex-wrap items-center gap-2">
        <label className="text-sm">
          施工日志ID
          <input
            aria-label="施工日志ID"
            className={`${fieldClass} ml-2`}
            value={siteLogId}
            onChange={(event) => setSiteLogId(event.target.value.trim())}
            placeholder="粘贴施工日志ID 以加载归集预览"
          />
        </label>
        <span className="text-xs text-muted-foreground">
          只按施工日志中登记的材料使用记录展示，不做名称或数量匹配。
        </span>
      </div>

      {actionError !== null ? (
        <p role="alert" className="text-destructive">
          归集失败：{actionError}
        </p>
      ) : null}
      {notice !== null ? (
        <p role="status" className="text-sm text-emerald-700">
          {notice}
        </p>
      ) : null}

      {previews.phase === "idle" ? (
        <p className="text-sm text-muted-foreground">请输入施工日志ID以查看归集预览。</p>
      ) : null}
      {previews.phase === "loading" ? <p role="status">正在加载归集预览…</p> : null}
      {previews.phase === "error" ? (
        <p role="alert" className="text-destructive">
          归集预览加载失败：{previews.message}{" "}
          <Button type="button" onClick={() => setReloadToken((v) => v + 1)}>
            重试
          </Button>
        </p>
      ) : null}
      {previews.phase === "ready" && previews.data.length === 0 ? (
        <p className="text-sm text-muted-foreground">该施工日志没有登记材料使用记录。</p>
      ) : null}
      {previews.phase === "ready" && previews.data.length > 0 ? (
        <div className="space-y-3">
          {previews.data.map((item) => (
            <article key={item.usage_record_id} className="space-y-2 rounded border p-3">
              <header className="flex flex-wrap items-center gap-2">
                <strong>
                  {item.material_name}
                  {item.specification ? ` ${item.specification}` : ""}
                </strong>
                <StatusBadge
                  tone={STATUS_TONES[item.status]}
                  label={MATERIAL_COST_STATUS_LABELS[item.status]}
                />
                <StatusBadge
                  tone={item.amount_status === "verifiable" ? "success" : "warning"}
                  label={item.amount_status === "verifiable" ? "金额可核实" : "金额不可核实"}
                />
                <span className="text-xs text-muted-foreground">
                  日志 {item.log_no}（{item.log_date}）
                </span>
              </header>
              <dl className="grid gap-2 text-sm sm:grid-cols-2 lg:grid-cols-4">
                <div>
                  <dt className="text-xs text-muted-foreground">登记使用数量</dt>
                  <dd>{quantity(item.registered_quantity, item.unit)}</dd>
                </div>
                <div>
                  <dt className="text-xs text-muted-foreground">关联出库数量</dt>
                  <dd>{quantity(item.issued_quantity, item.unit)}</dd>
                </div>
                <div>
                  <dt className="text-xs text-muted-foreground">可核实来源数量</dt>
                  <dd>{quantity(item.verified_quantity, item.unit)}</dd>
                </div>
                <div>
                  <dt className="text-xs text-muted-foreground">已归集数量</dt>
                  <dd>{quantity(item.already_allocated_quantity, item.unit)}</dd>
                </div>
                <div>
                  <dt className="text-xs text-muted-foreground">剩余可归集数量</dt>
                  <dd>{quantity(item.remaining_allocatable_quantity, item.unit)}</dd>
                </div>
                <div>
                  <dt className="text-xs text-muted-foreground">失效来源数量</dt>
                  <dd>{quantity(item.invalid_source_quantity, item.unit)}</dd>
                </div>
                <div>
                  <dt className="text-xs text-muted-foreground">未覆盖数量</dt>
                  <dd>{quantity(item.uncovered_quantity, item.unit)}</dd>
                </div>
                <div>
                  <dt className="text-xs text-muted-foreground">金额不可核实数量</dt>
                  <dd>{quantity(item.amount_unverifiable_quantity, item.unit)}</dd>
                </div>
                <div>
                  <dt className="text-xs text-muted-foreground">未登记来源分配的出库数量</dt>
                  <dd>{quantity(item.uncovered_issue_quantity, item.unit)}</dd>
                </div>
                <div>
                  <dt className="text-xs text-muted-foreground">未关联出库的登记数量</dt>
                  <dd>{quantity(item.registered_unlinked_quantity, item.unit)}</dd>
                </div>
                <div>
                  <dt className="text-xs text-muted-foreground">剩余预估金额合计</dt>
                  <dd>{item.preview_amount === null ? "不可核实" : money(item.preview_amount)}</dd>
                </div>
              </dl>

              {item.amount_unverifiable_reason ? (
                <p role="note" className="text-sm text-amber-700">
                  金额不可核实：{item.amount_unverifiable_reason}
                </p>
              ) : null}
              {item.invalid_source_quantity !== "0.000" || item.uncovered_quantity !== "0.000" ? (
                <p role="note" className="text-sm text-amber-700">
                  失效来源 {item.invalid_source_quantity}、未覆盖 {item.uncovered_quantity}{" "}
                  不计入已归集成本。
                </p>
              ) : null}
              {item.reasons.length > 0 ? (
                <ul className="list-disc pl-5 text-xs text-muted-foreground">
                  {item.reasons.map((reason) => (
                    <li key={reason}>{reason}</li>
                  ))}
                </ul>
              ) : null}

              <div>
                <Link className="underline text-sm" href={siteLogHref(projectId, item.site_log_id)}>
                  施工日志
                </Link>
              </div>

              <div className="space-y-2">
                <h4 className="text-sm font-semibold">来源分配拆分（逐条计价）</h4>
                {item.sources.length === 0 ? (
                  <p className="text-sm text-muted-foreground">该使用记录无来源分配。</p>
                ) : (
                  <ul className="space-y-2">
                    {item.sources.map((source, index) => {
                      const key = source.allocation_id || `${source.movement_id}-${index}`;
                      const canAllocate =
                        source.allocation_id !== "" &&
                        source.amount_status === "verifiable" &&
                        source.preview_amount !== null &&
                        pending === null;
                      const activeConfirmation =
                        confirming?.usage.usage_record_id === item.usage_record_id &&
                        confirming.source.allocation_id === source.allocation_id &&
                        confirming.source.movement_id === source.movement_id
                          ? confirming
                          : null;
                      return (
                        <li key={key} className="space-y-2 rounded border bg-muted/30 p-2">
                          <div className="flex flex-wrap items-center gap-2">
                            <strong className="text-sm">来源分配 {source.allocation_id || "未分配"}</strong>
                            <StatusBadge
                              tone={source.amount_status === "verifiable" ? "success" : "warning"}
                              label={
                                source.amount_status === "verifiable"
                                  ? "金额可核实"
                                  : "金额不可核实"
                              }
                            />
                          </div>
                          <dl className="grid gap-2 text-xs sm:grid-cols-2 lg:grid-cols-4">
                            <div>
                              <dt className="text-muted-foreground">来源分配 ID</dt>
                              <dd>{source.allocation_id || "—"}</dd>
                            </div>
                            <div>
                              <dt className="text-muted-foreground">出库流水 ID</dt>
                              <dd>{source.movement_id || "—"}</dd>
                            </div>
                            <div>
                              <dt className="text-muted-foreground">入库流水 ID</dt>
                              <dd>{source.inbound_movement_id || "—"}</dd>
                            </div>
                            <div>
                              <dt className="text-muted-foreground">入库单 ID</dt>
                              <dd>{source.receipt_id || "—"}</dd>
                            </div>
                            <div>
                              <dt className="text-muted-foreground">采购订单 ID</dt>
                              <dd>{source.order_id || "—"}</dd>
                            </div>
                            <div>
                              <dt className="text-muted-foreground">采购订单明细 ID</dt>
                              <dd>{source.order_line_id || "—"}</dd>
                            </div>
                            <div>
                              <dt className="text-muted-foreground">可核实数量</dt>
                              <dd>{quantity(source.verified_quantity, item.unit)}</dd>
                            </div>
                            <div>
                              <dt className="text-muted-foreground">已归集数量</dt>
                              <dd>{quantity(source.already_allocated_quantity, item.unit)}</dd>
                            </div>
                            <div>
                              <dt className="text-muted-foreground">剩余可归集数量</dt>
                              <dd>{quantity(source.remaining_quantity, item.unit)}</dd>
                            </div>
                            <div>
                              <dt className="text-muted-foreground">单价 / 税率</dt>
                              <dd>
                                {source.unit_price === null
                                  ? "—"
                                  : `${money(source.unit_price)} / ${source.tax_rate ?? "0"}%`}
                              </dd>
                            </div>
                            <div>
                              <dt className="text-muted-foreground">预估金额</dt>
                              <dd>
                                {source.preview_amount === null
                                  ? "不可核实"
                                  : money(source.preview_amount)}
                              </dd>
                            </div>
                            <div>
                              <dt className="text-muted-foreground">来源状态</dt>
                              <dd>
                                {source.status}
                                {source.untraceable_reason ? `（${source.untraceable_reason}）` : ""}
                              </dd>
                            </div>
                          </dl>
                          {source.amount_unverifiable_reason ? (
                            <p role="note" className="text-xs text-amber-700">
                              金额不可核实：{source.amount_unverifiable_reason}
                            </p>
                          ) : null}
                          {source.history.length > 0 ? (
                            <div className="space-y-1">
                              <h5 className="text-xs font-semibold">
                                历史归集与冲正明细（冲正只追加，不修改原记录）
                              </h5>
                              <ul className="space-y-2 text-xs">
                                {source.history.map((line) => {
                                  const unit = line.record.unit;
                                  const fullyReversed = line.remaining_quantity === "0.000";
                                  const activeReversal =
                                    reversing !== null &&
                                    reversing.line.record.id === line.record.id
                                      ? reversing
                                      : null;
                                  return (
                                    <li
                                      key={line.record.id}
                                      className="space-y-1 rounded bg-background p-1.5"
                                    >
                                      <div>
                                        原归集 <span className="font-mono">{line.record.id}</span> ·
                                        操作 <span className="font-mono">{line.record.request_id}</span>{" "}
                                        · 原数量 {quantity(line.record.quantity, unit)} · 原金额{" "}
                                        {money(line.record.amount)} 元
                                      </div>
                                      <div>
                                        已冲正 {quantity(line.reversed_quantity, unit)} · 成本冲减{" "}
                                        {money(line.reversed_amount)} 元 · 剩余有效{" "}
                                        {quantity(line.remaining_quantity, unit)} · 剩余金额{" "}
                                        {money(line.remaining_amount)} 元
                                      </div>
                                      {line.reversals.length > 0 ? (
                                        <ul className="space-y-0.5 pl-3">
                                          {line.reversals.map((reversal) => (
                                            <li key={reversal.id}>
                                              冲正 <span className="font-mono">{reversal.id}</span> ·
                                              数量 {quantity(reversal.quantity, unit)} · 成本冲减{" "}
                                              {money(reversal.amount)} 元 · 原因 {reversal.reason} ·
                                              订单明细 {reversal.order_line_id}
                                            </li>
                                          ))}
                                        </ul>
                                      ) : null}
                                      {activeReversal !== null ? (
                                        <div
                                          role="group"
                                          aria-label="确认冲正原归集记录"
                                          className="mt-1 rounded border p-2"
                                        >
                                          <label className="block">
                                            本次冲正数量（最多 {line.remaining_quantity} {unit}）
                                            <input
                                              aria-label="冲正数量"
                                              className={`${fieldClass} ml-2 w-28`}
                                              value={activeReversal.quantity}
                                              onChange={(event) =>
                                                setReversing({
                                                  ...activeReversal,
                                                  quantity: event.target.value.trim(),
                                                })
                                              }
                                            />
                                          </label>
                                          <label className="mt-1 block">
                                            冲正原因（必填）
                                            <input
                                              aria-label="冲正原因"
                                              className={`${fieldClass} ml-2 w-64`}
                                              value={activeReversal.reason}
                                              onChange={(event) =>
                                                setReversing({
                                                  ...activeReversal,
                                                  reason: event.target.value,
                                                })
                                              }
                                            />
                                          </label>
                                          <p className="mt-1">
                                            确认冲正原归集记录 {line.record.id} 的数量{" "}
                                            {quantity(activeReversal.quantity, unit)}
                                            ？冲正金额按原单价与税率计算后作为成本冲减，从已归集成本中扣除；原记录不会被修改或删除。操作 ID{" "}
                                            {activeReversal.requestId}。
                                          </p>
                                          {reversalError !== null ? (
                                            <p role="alert" className="text-destructive">
                                              提交未成功：{reversalError}。请复用当前操作 ID
                                              重试，或取消后重新发起新冲正。
                                            </p>
                                          ) : null}
                                          <div className="mt-2 flex gap-2">
                                            <Button
                                              type="button"
                                              disabled={
                                                pending !== null ||
                                                activeReversal.quantity === "" ||
                                                activeReversal.reason.trim() === ""
                                              }
                                              onClick={() => void submitReversal(activeReversal)}
                                            >
                                              {pending !== null
                                                ? "提交中…"
                                                : reversalError !== null
                                                  ? "重试（复用原请求）"
                                                  : "确认冲正"}
                                            </Button>
                                            <Button
                                              type="button"
                                              variant="outline"
                                              disabled={pending !== null}
                                              onClick={() => {
                                                setReversing(null);
                                                setReversalError(null);
                                              }}
                                            >
                                              取消
                                            </Button>
                                          </div>
                                        </div>
                                      ) : (
                                        <Button
                                          type="button"
                                          variant="outline"
                                          disabled={fullyReversed || pending !== null}
                                          onClick={() => {
                                            setReversing({
                                              line,
                                              requestId: newRequestId(),
                                              quantity: line.remaining_quantity,
                                              reason: "",
                                            });
                                            setReversalError(null);
                                          }}
                                        >
                                          {fullyReversed ? "已全额冲正" : "冲正该归集记录"}
                                        </Button>
                                      )}
                                    </li>
                                  );
                                })}
                              </ul>
                            </div>
                          ) : null}
                          {source.records.length > 0 ? (
                            <div className="space-y-1">
                              <h5 className="text-xs font-semibold">历史归集明细（含操作 request_id）</h5>
                              <ul className="space-y-1 text-xs">
                                {source.records.map((entry) => (
                                  <li key={entry.id} className="rounded bg-background p-1.5">
                                    <span className="font-mono">{entry.request_id}</span> · 数量{" "}
                                    {quantity(entry.quantity, item.unit)}（请求{" "}
                                    {quantity(entry.requested_quantity, item.unit)}） · 金额{" "}
                                    {money(entry.amount)} 元 · 订单明细 {entry.order_line_id}
                                  </li>
                                ))}
                              </ul>
                            </div>
                          ) : null}                          <div className="flex flex-wrap items-center gap-3 text-xs">
                            {source.receipt_id ? (
                              <Link
                                className="underline"
                                href={receiptHref(projectId, source.receipt_id)}
                              >
                                材料入库单
                              </Link>
                            ) : null}
                            {source.order_id ? (
                              <Link className="underline" href={orderHref(projectId, source.order_id)}>
                                采购订单 {source.order_code}
                              </Link>
                            ) : null}
                          </div>
                          {activeConfirmation !== null ? (
                            <div
                              role="group"
                              aria-label="确认归集来源分配"
                              className="rounded bg-background p-2 text-sm"
                            >
                              <p>
                                确认将来源分配 {source.allocation_id} 的{" "}
                                {quantity(activeConfirmation.quantity, item.unit)}{" "}
                                归集为材料实际成本
                                {source.preview_amount !== null
                                  ? `，金额 ${money(source.preview_amount)} 元`
                                  : ""}
                                ？操作 ID {activeConfirmation.requestId}。归集后不可修改或删除。
                              </p>
                              {actionError !== null ? (
                                <p role="alert" className="text-destructive">
                                  提交未成功：{actionError}。请复用当前操作 ID 重试，或取消后重新发起新归集。
                                </p>
                              ) : null}
                              <div className="mt-2 flex gap-2">
                                <Button
                                  type="button"
                                  disabled={pending !== null}
                                  onClick={() => void submit(activeConfirmation)}
                                >
                                  {pending !== null
                                    ? "提交中…"
                                    : actionError !== null
                                      ? "重试（复用原请求）"
                                      : "确认归集"}
                                </Button>
                                <Button
                                  type="button"
                                  variant="outline"
                                  disabled={pending !== null}
                                  onClick={() => {
                                    setConfirming(null);
                                    setActionError(null);
                                  }}
                                >
                                  取消
                                </Button>
                              </div>
                            </div>
                          ) : (
                            <Button
                              type="button"
                              disabled={!canAllocate}
                              onClick={() =>
                                setConfirming({
                                  usage: item,
                                  source,
                                  requestId: newRequestId(),
                                  quantity: source.remaining_quantity,
                                })
                              }
                            >
                              归集该来源分配
                            </Button>
                          )}
                        </li>
                      );
                    })}
                  </ul>
                )}
              </div>
            </article>
          ))}
        </div>
      ) : null}
    </section>
  );
}
