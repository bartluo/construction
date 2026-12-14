"use client";

import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { DataTable } from "@/components/ui/data-table";
import { StatusBadge } from "@/components/ui/status-badge";
import {
  changeProcurementInquiryStatus,
  createProcurementInquiry,
  getProcurementInquiry,
  submitProcurementQuote,
  type Inquiry,
  type InquiryDetail,
  type ProcurementAction,
  type PurchaseRequest,
  type Quote,
  type QuoteLineInput,
  type Supplier,
} from "@/lib/api-client";

import { ComparisonPanel } from "./comparison-panel";
import {
  ACTION_CONFIRM_TEXT,
  ACTION_LABELS,
  AMOUNT_PATTERN,
  fieldClass,
  formatMoney,
  INQUIRY_ACTIONS,
  INQUIRY_STATUS_LABELS,
  INQUIRY_STATUS_TONES,
  QUANTITY_PATTERN,
  today,
} from "./shared";
import { badge, type RunAction } from "./types";

interface InquiriesSectionProps {
  projectId: string;
  inquiries: Inquiry[];
  approvedRequests: PurchaseRequest[];
  activeSuppliers: Supplier[];
  loading: boolean;
  saving: boolean;
  run: RunAction;
  onRetry: () => void;
}

interface QuoteDraft {
  request_line_id: string;
  unit_price: string;
  quantity: string;
  tax_rate: string;
  delivery_days: string;
  valid_until: string;
  note: string;
}

interface QuoteForm {
  supplier_id: string;
  delivery_days: string;
  valid_until: string;
  remark: string;
  lines: QuoteDraft[];
}

function blankQuoteForm(detail: InquiryDetail, suppliers: Supplier[]): QuoteForm {
  const invited = suppliers.filter((item) => detail.supplier_ids.includes(item.id));
  return {
    supplier_id: invited[0]?.id ?? "",
    delivery_days: "",
    valid_until: detail.deadline,
    remark: "",
    lines: detail.request.lines.map((line) => ({
      request_line_id: line.id,
      unit_price: "",
      quantity: line.quantity,
      tax_rate: "",
      delivery_days: "",
      valid_until: detail.deadline,
      note: "",
    })),
  };
}

export function InquiriesSection({
  projectId,
  inquiries,
  approvedRequests,
  activeSuppliers,
  loading,
  saving,
  run,
  onRetry,
}: InquiriesSectionProps) {
  const [createForm, setCreateForm] = useState<{
    request_id: string;
    title: string;
    deadline: string;
    remark: string;
    supplier_ids: string[];
  } | null>(null);
  const [formError, setFormError] = useState("");
  const [detail, setDetail] = useState<InquiryDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState<unknown>(null);
  const [quoteForm, setQuoteForm] = useState<QuoteForm | null>(null);
  const [quoteError, setQuoteError] = useState("");
  const [comparisonId, setComparisonId] = useState("");
  const [pending, setPending] = useState<{ inquiry: Inquiry; action: ProcurementAction } | null>(
    null,
  );

  const invitableRequests = approvedRequests.filter(
    (request) => !inquiries.some((item) => item.request_id === request.id && item.status !== "cancelled"),
  );

  function submitCreate(event: FormEvent) {
    event.preventDefault();
    if (!createForm) return;
    if (!createForm.request_id) {
      setFormError("请选择已批准的采购申请");
      return;
    }
    if (!createForm.deadline) {
      setFormError("请填写报价截止日期");
      return;
    }
    if (createForm.supplier_ids.length === 0) {
      setFormError("至少邀请一家启用状态的供应商");
      return;
    }
    setFormError("");
    void run(async () => {
      await createProcurementInquiry(projectId, {
        request_id: createForm.request_id,
        title: createForm.title.trim(),
        deadline: createForm.deadline,
        remark: createForm.remark.trim(),
        supplier_ids: createForm.supplier_ids,
      });
      setCreateForm(null);
    }, "询价已创建（草稿），发起后供应商可录入报价");
  }

  async function loadDetail(inquiry: Inquiry) {
    setDetailLoading(true);
    setDetailError(null);
    try {
      const result = await getProcurementInquiry(projectId, inquiry.id);
      setDetail(result.data);
    } catch (cause) {
      setDetailError(cause);
      setDetail(null);
    } finally {
      setDetailLoading(false);
    }
  }

  function openQuoteForm(current: InquiryDetail, existing?: Quote) {
    const invited = activeSuppliers.filter((item) => current.supplier_ids.includes(item.id));
    if (!existing) {
      setQuoteForm(blankQuoteForm(current, activeSuppliers));
    } else {
      setQuoteForm({
        supplier_id: existing.supplier_id,
        delivery_days: String(existing.delivery_days),
        valid_until: existing.valid_until,
        remark: existing.remark,
        lines: current.request.lines.map((line) => {
          const quoted = existing.lines.find((item) => item.request_line_id === line.id);
          return {
            request_line_id: line.id,
            unit_price: quoted?.unit_price ?? "",
            quantity: quoted?.quantity ?? line.quantity,
            tax_rate: quoted?.tax_rate ?? "",
            delivery_days: quoted ? String(quoted.delivery_days) : "",
            valid_until: quoted?.valid_until ?? current.deadline,
            note: quoted?.note ?? "",
          };
        }),
      });
    }
    if (invited.length === 0) {
      setQuoteError("该询价没有启用的受邀供应商，无法录入报价");
    } else {
      setQuoteError("");
    }
  }

  function submitQuote(event: FormEvent) {
    event.preventDefault();
    if (!detail || !quoteForm) return;
    if (!quoteForm.supplier_id) {
      setQuoteError("请选择报价供应商");
      return;
    }
    const priced = quoteForm.lines.filter((line) => line.unit_price.trim() !== "");
    if (priced.length === 0) {
      setQuoteError("至少录入一条明细单价");
      return;
    }
    for (const [index, line] of quoteForm.lines.entries()) {
      if (line.unit_price.trim() === "") continue;
      const label = `第 ${index + 1} 行`;
      if (!AMOUNT_PATTERN.test(line.unit_price)) {
        setQuoteError(`${label}：单价必须为非负数字，最多两位小数`);
        return;
      }
      if (!QUANTITY_PATTERN.test(line.quantity) || Number(line.quantity) <= 0) {
        setQuoteError(`${label}：报价数量必须大于 0，最多三位小数`);
        return;
      }
      if (line.tax_rate.trim() !== "" && !AMOUNT_PATTERN.test(line.tax_rate)) {
        setQuoteError(`${label}：税率必须为数字，最多两位小数`);
        return;
      }
      if (!line.valid_until) {
        setQuoteError(`${label}：请填写报价有效期`);
        return;
      }
    }
    setQuoteError("");
    void run(async () => {
      const body = {
        delivery_days: quoteForm.delivery_days === "" ? undefined : Number(quoteForm.delivery_days),
        valid_until: quoteForm.valid_until || undefined,
        remark: quoteForm.remark.trim(),
        lines: priced.map<QuoteLineInput>((line) => ({
          request_line_id: line.request_line_id,
          unit_price: line.unit_price,
          quantity: line.quantity,
          tax_rate: line.tax_rate.trim() === "" ? null : line.tax_rate,
          delivery_days: line.delivery_days === "" ? undefined : Number(line.delivery_days),
          valid_until: line.valid_until,
          note: line.note.trim(),
        })),
      };
      await submitProcurementQuote(projectId, detail.id, quoteForm.supplier_id, body);
      setQuoteForm(null);
      await loadDetail(detail);
    }, "报价已提交，历史修订版本保留");
  }

  async function confirmStatus() {
    if (!pending) return;
    const target = pending.inquiry;
    const ok = await run(
      () => changeProcurementInquiryStatus(projectId, target.id, { action: pending.action }),
      `${target.code} 已执行：${ACTION_LABELS[pending.action]}`,
    );
    setPending(null);
    if (ok && detail?.id === target.id) await loadDetail(target);
  }

  return (
    <section aria-label="询价管理" className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-lg font-semibold">询价管理</h2>
        <Button
          type="button"
          size="sm"
          disabled={invitableRequests.length === 0}
          onClick={() => {
            setCreateForm({
              request_id: invitableRequests[0]?.id ?? "",
              title: "",
              deadline: today(),
              remark: "",
              supplier_ids: [],
            });
            setFormError("");
          }}
        >
          发起询价
        </Button>
      </div>
      {invitableRequests.length === 0 ? (
        <p className="text-xs text-muted-foreground">
          暂无可用询价的采购申请：需要已批准且尚未发起询价。
        </p>
      ) : null}

      {createForm ? (
        <form
          aria-label="询价表单"
          className="space-y-3 rounded-lg border p-4"
          onSubmit={submitCreate}
        >
          <div className="grid gap-3 sm:grid-cols-3">
            <label className="space-y-1 text-sm">
              <span>来源采购申请 *</span>
              <select
                aria-label="来源采购申请"
                className={`${fieldClass} w-full`}
                value={createForm.request_id}
                onChange={(event) => setCreateForm({ ...createForm, request_id: event.target.value })}
              >
                <option value="">请选择</option>
                {invitableRequests.map((request) => (
                  <option key={request.id} value={request.id}>
                    {request.code} · {request.title}
                  </option>
                ))}
              </select>
            </label>
            <label className="space-y-1 text-sm">
              <span>询价标题</span>
              <input
                aria-label="询价标题"
                className={`${fieldClass} w-full`}
                value={createForm.title}
                onChange={(event) => setCreateForm({ ...createForm, title: event.target.value })}
              />
            </label>
            <label className="space-y-1 text-sm">
              <span>报价截止日期 *</span>
              <input
                type="date"
                aria-label="报价截止日期"
                className={`${fieldClass} w-full`}
                value={createForm.deadline}
                onChange={(event) => setCreateForm({ ...createForm, deadline: event.target.value })}
              />
            </label>
          </div>
          <fieldset className="space-y-2">
            <legend className="text-sm font-medium">邀请供应商 *（仅启用状态可邀请）</legend>
            {activeSuppliers.length === 0 ? (
              <p className="text-xs text-muted-foreground">暂无启用供应商，请先在供应商管理中维护。</p>
            ) : (
              <div className="grid gap-2 sm:grid-cols-3">
                {activeSuppliers.map((supplier) => (
                  <label key={supplier.id} className="flex items-center gap-2 text-sm">
                    <input
                      type="checkbox"
                      aria-label={`邀请${supplier.name}`}
                      checked={createForm.supplier_ids.includes(supplier.id)}
                      onChange={(event) =>
                        setCreateForm({
                          ...createForm,
                          supplier_ids: event.target.checked
                            ? [...createForm.supplier_ids, supplier.id]
                            : createForm.supplier_ids.filter((id) => id !== supplier.id),
                        })
                      }
                    />
                    {supplier.name}
                  </label>
                ))}
              </div>
            )}
          </fieldset>
          <label className="block space-y-1 text-sm">
            <span>询价说明</span>
            <textarea
              aria-label="询价说明"
              className={`${fieldClass} w-full`}
              value={createForm.remark}
              onChange={(event) => setCreateForm({ ...createForm, remark: event.target.value })}
            />
          </label>
          {formError ? (
            <p role="alert" className="text-destructive">
              {formError}
            </p>
          ) : null}
          <div className="flex gap-2">
            <Button type="submit" size="sm" disabled={saving}>
              创建询价
            </Button>
            <Button type="button" variant="outline" size="sm" onClick={() => setCreateForm(null)}>
              取消
            </Button>
          </div>
        </form>
      ) : null}

      <DataTable
        caption="询价列表"
        isLoading={loading && inquiries.length === 0}
        onRetry={onRetry}
        rows={inquiries}
        rowKey={(row) => row.id}
        emptyTitle="暂无询价"
        emptyDescription="从已批准的采购申请发起询价，并邀请多家供应商报价。"
        columns={[
          { key: "code", header: "询价编号" },
          { key: "request_code", header: "来源申请" },
          { key: "request_title", header: "申请标题" },
          { key: "deadline", header: "报价截止" },
          {
            key: "suppliers",
            header: "受邀供应商",
            render: (row) => row.supplier_names.join("、") || "—",
          },
          {
            key: "status",
            header: "状态",
            render: (row) => {
              const info = badge(INQUIRY_STATUS_TONES, INQUIRY_STATUS_LABELS, row.status);
              return <StatusBadge label={info.label} tone={info.tone} />;
            },
          },
          {
            key: "actions",
            header: "操作",
            render: (row) => (
              <div className="flex flex-wrap gap-2">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  disabled={detailLoading}
                  onClick={() => void loadDetail(row)}
                >
                  报价
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setComparisonId(row.id)}
                >
                  报价比较
                </Button>
                {INQUIRY_ACTIONS[row.status].map((action) => (
                  <Button
                    key={action}
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => setPending({ inquiry: row, action })}
                  >
                    {ACTION_LABELS[action]}
                  </Button>
                ))}
              </div>
            ),
          },
        ]}
      />

      {comparisonId ? (
        <ComparisonPanel
          projectId={projectId}
          inquiryId={comparisonId}
          onClose={() => setComparisonId("")}
        />
      ) : null}

      {detailError !== null ? (
        <p role="alert" className="text-destructive">
          询价详情加载失败，请重试。
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => {
              const inquiry = inquiries.find((item) => item.id === detail?.id);
              if (inquiry) void loadDetail(inquiry);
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
              {detail.code} · {detail.request_title}（{INQUIRY_STATUS_LABELS[detail.status]}）
            </h3>
            <div className="flex gap-2">
              {detail.status === "open" ? (
                <Button type="button" size="sm" onClick={() => openQuoteForm(detail)}>
                  录入报价
                </Button>
              ) : null}
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => {
                  setDetail(null);
                  setQuoteForm(null);
                }}
              >
                收起
              </Button>
            </div>
          </div>
          <p className="text-xs text-muted-foreground">
            截止日期 {detail.deadline} · 受邀供应商 {detail.supplier_names.join("、")}
          </p>
          <div className="overflow-x-auto rounded border">
            <table className="w-full text-sm">
              <caption className="sr-only">询价报价汇总</caption>
              <thead className="bg-muted/60 text-muted-foreground">
                <tr>
                  <th className="px-3 py-2 text-left font-medium">供应商</th>
                  <th className="px-3 py-2 text-right font-medium">报价总额</th>
                  <th className="px-3 py-2 text-right font-medium">交货周期</th>
                  <th className="px-3 py-2 text-left font-medium">报价有效期</th>
                  <th className="px-3 py-2 text-right font-medium">修订版本</th>
                  <th className="px-3 py-2 text-left font-medium">操作</th>
                </tr>
              </thead>
              <tbody>
                {detail.supplier_names.map((name, index) => {
                  const supplierId = detail.supplier_ids[index];
                  const quote = detail.quotes.find((item) => item.supplier_id === supplierId);
                  return (
                    <tr key={supplierId} className="border-t">
                      <td className="px-3 py-2">{name}</td>
                      <td className="px-3 py-2 text-right">
                        {quote ? formatMoney(quote.total_amount) : "未报价"}
                      </td>
                      <td className="px-3 py-2 text-right">
                        {quote ? `${quote.delivery_days} 天` : "—"}
                      </td>
                      <td className="px-3 py-2">{quote?.valid_until ?? "—"}</td>
                      <td className="px-3 py-2 text-right">{quote ? quote.revision : "—"}</td>
                      <td className="px-3 py-2">
                        {detail.status === "open" ? (
                          <Button
                            type="button"
                            variant="outline"
                            size="sm"
                            onClick={() => openQuoteForm(detail, quote)}
                          >
                            {quote ? "修订报价" : "录入报价"}
                          </Button>
                        ) : (
                          "—"
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          {detail.quotes.some((quote) => quote.revisions.length > 0) ? (
            <div className="space-y-1">
              <h4 className="text-xs font-medium text-muted-foreground">报价修订历史</h4>
              <ul className="space-y-1 text-xs">
                {detail.quotes.flatMap((quote) =>
                  quote.revisions.map((revision) => (
                    <li key={`${quote.id}-${revision.revision}`}>
                      {quote.supplier_name} · 版本 {revision.revision} · 总额{" "}
                      {formatMoney(revision.total_amount)} · {revision.revised_at}
                    </li>
                  )),
                )}
              </ul>
            </div>
          ) : null}
        </div>
      ) : null}

      {quoteForm && detail ? (
        <form
          aria-label="报价表单"
          className="space-y-3 rounded-lg border p-4"
          onSubmit={submitQuote}
        >
          <div className="grid gap-3 sm:grid-cols-3">
            <label className="space-y-1 text-sm">
              <span>报价供应商 *</span>
              <select
                aria-label="报价供应商"
                className={`${fieldClass} w-full`}
                value={quoteForm.supplier_id}
                onChange={(event) => setQuoteForm({ ...quoteForm, supplier_id: event.target.value })}
              >
                <option value="">请选择</option>
                {activeSuppliers
                  .filter((item) => detail.supplier_ids.includes(item.id))
                  .map((supplier) => (
                    <option key={supplier.id} value={supplier.id}>
                      {supplier.name}
                    </option>
                  ))}
              </select>
            </label>
            <label className="space-y-1 text-sm">
              <span>整体交货周期（天）</span>
              <input
                aria-label="整体交货周期"
                className={`${fieldClass} w-full`}
                value={quoteForm.delivery_days}
                onChange={(event) => setQuoteForm({ ...quoteForm, delivery_days: event.target.value })}
              />
            </label>
            <label className="space-y-1 text-sm">
              <span>整体报价有效期</span>
              <input
                type="date"
                aria-label="整体报价有效期"
                className={`${fieldClass} w-full`}
                value={quoteForm.valid_until}
                onChange={(event) => setQuoteForm({ ...quoteForm, valid_until: event.target.value })}
              />
            </label>
          </div>
          <div className="space-y-2">
            {detail.request.lines.map((line, index) => {
              const draft = quoteForm.lines[index];
              return (
                <div key={line.id} className="grid gap-2 rounded border p-3 sm:grid-cols-5">
                  <div className="text-sm">
                    <div className="font-medium">
                      {line.line_no}. {line.name}
                    </div>
                    <div className="text-xs text-muted-foreground">
                      需求 {line.quantity} {line.unit} · {line.specification || "无规格"}
                    </div>
                  </div>
                  <label className="space-y-1 text-xs">
                    <span>单价</span>
                    <input
                      aria-label={`第${index + 1}行单价`}
                      className={`${fieldClass} w-full`}
                      value={draft.unit_price}
                      onChange={(event) =>
                        setQuoteForm({
                          ...quoteForm,
                          lines: quoteForm.lines.map((item, i) =>
                            i === index ? { ...item, unit_price: event.target.value } : item,
                          ),
                        })
                      }
                    />
                  </label>
                  <label className="space-y-1 text-xs">
                    <span>数量</span>
                    <input
                      aria-label={`第${index + 1}行报价数量`}
                      className={`${fieldClass} w-full`}
                      value={draft.quantity}
                      onChange={(event) =>
                        setQuoteForm({
                          ...quoteForm,
                          lines: quoteForm.lines.map((item, i) =>
                            i === index ? { ...item, quantity: event.target.value } : item,
                          ),
                        })
                      }
                    />
                  </label>
                  <label className="space-y-1 text-xs">
                    <span>税率（可选）</span>
                    <input
                      aria-label={`第${index + 1}行税率`}
                      className={`${fieldClass} w-full`}
                      value={draft.tax_rate}
                      onChange={(event) =>
                        setQuoteForm({
                          ...quoteForm,
                          lines: quoteForm.lines.map((item, i) =>
                            i === index ? { ...item, tax_rate: event.target.value } : item,
                          ),
                        })
                      }
                    />
                  </label>
                  <label className="space-y-1 text-xs">
                    <span>交货周期（天）</span>
                    <input
                      aria-label={`第${index + 1}行交货周期`}
                      className={`${fieldClass} w-full`}
                      value={draft.delivery_days}
                      onChange={(event) =>
                        setQuoteForm({
                          ...quoteForm,
                          lines: quoteForm.lines.map((item, i) =>
                            i === index ? { ...item, delivery_days: event.target.value } : item,
                          ),
                        })
                      }
                    />
                  </label>
                  <label className="space-y-1 text-xs sm:col-span-2">
                    <span>报价有效期</span>
                    <input
                      type="date"
                      aria-label={`第${index + 1}行报价有效期`}
                      className={`${fieldClass} w-full`}
                      value={draft.valid_until}
                      onChange={(event) =>
                        setQuoteForm({
                          ...quoteForm,
                          lines: quoteForm.lines.map((item, i) =>
                            i === index ? { ...item, valid_until: event.target.value } : item,
                          ),
                        })
                      }
                    />
                  </label>
                  <label className="space-y-1 text-xs sm:col-span-3">
                    <span>备注</span>
                    <input
                      aria-label={`第${index + 1}行报价备注`}
                      className={`${fieldClass} w-full`}
                      value={draft.note}
                      onChange={(event) =>
                        setQuoteForm({
                          ...quoteForm,
                          lines: quoteForm.lines.map((item, i) =>
                            i === index ? { ...item, note: event.target.value } : item,
                          ),
                        })
                      }
                    />
                  </label>
                </div>
              );
            })}
          </div>
          <p className="text-xs text-muted-foreground">
            含税金额与总额由后端按 Decimal 计算；修订报价会保留上一版本快照。
          </p>
          {quoteError ? (
            <p role="alert" className="text-destructive">
              {quoteError}
            </p>
          ) : null}
          <div className="flex gap-2">
            <Button type="submit" size="sm" disabled={saving}>
              提交报价
            </Button>
            <Button type="button" variant="outline" size="sm" onClick={() => setQuoteForm(null)}>
              取消
            </Button>
          </div>
        </form>
      ) : null}

      <ConfirmDialog
        open={pending !== null}
        title={pending ? `${ACTION_LABELS[pending.action]}：${pending.inquiry.code}` : ""}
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
