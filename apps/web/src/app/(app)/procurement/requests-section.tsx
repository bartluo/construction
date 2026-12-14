"use client";

import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { DataTable } from "@/components/ui/data-table";
import { StatusBadge } from "@/components/ui/status-badge";
import {
  changeProcurementRequestStatus,
  createProcurementRequest,
  updateProcurementRequest,
  type ProcurementAction,
  type PurchaseRequest,
  type RequestLineInput,
  type RequestStatus,
} from "@/lib/api-client";

import {
  ACTION_CONFIRM_TEXT,
  ACTION_LABELS,
  fieldClass,
  formatMoney,
  formatQuantity,
  QUANTITY_PATTERN,
  REQUEST_ACTIONS,
  REQUEST_STATUS_LABELS,
  REQUEST_STATUS_TONES,
  today,
} from "./shared";
import { badge, type RunAction } from "./types";

interface RequestsSectionProps {
  projectId: string;
  requests: PurchaseRequest[];
  loading: boolean;
  saving: boolean;
  run: RunAction;
  onRetry: () => void;
}

interface RequestFormState {
  title: string;
  applicant: string;
  requested_on: string;
  remark: string;
  lines: RequestLineInput[];
}

function blankLine(): RequestLineInput {
  return {
    name: "",
    specification: "",
    unit: "",
    quantity: "",
    required_on: today(),
    technical_requirement: "",
    note: "",
  };
}

function blankRequest(): RequestFormState {
  return {
    title: "",
    applicant: "",
    requested_on: today(),
    remark: "",
    lines: [blankLine()],
  };
}

/** 前端校验与后端规则保持一致：名称/单位必填、数量 > 0、金额两位小数。 */
function validateLines(lines: RequestLineInput[]): string {
  if (lines.length === 0) return "至少需要一条采购明细";
  const seen = new Set<string>();
  for (const [index, line] of lines.entries()) {
    const label = `第 ${index + 1} 行`;
    if (!line.name.trim()) return `${label}：请填写物料/服务名称`;
    if (!line.unit.trim()) return `${label}：请填写单位`;
    if (!QUANTITY_PATTERN.test(line.quantity) || Number(line.quantity) <= 0) {
      return `${label}：数量必须大于 0，最多三位小数`;
    }
    if (!line.required_on) return `${label}：请填写需求日期`;
    const key = `${line.name.trim()}::${line.unit.trim()}`;
    if (seen.has(key)) return `${label}：同一物料与计量单位不能重复`;
    seen.add(key);
  }
  return "";
}

export function RequestsSection({
  projectId,
  requests,
  loading,
  saving,
  run,
  onRetry,
}: RequestsSectionProps) {
  const [form, setForm] = useState<RequestFormState | null>(null);
  const [editing, setEditing] = useState<string | null>(null);
  const [formError, setFormError] = useState("");
  const [detailId, setDetailId] = useState<string>("");
  const [pending, setPending] = useState<{
    request: PurchaseRequest;
    action: ProcurementAction;
  } | null>(null);
  const [comment, setComment] = useState("");

  const detail = requests.find((item) => item.id === detailId) ?? null;

  function openCreate() {
    setForm(blankRequest());
    setEditing(null);
    setFormError("");
  }

  function openEdit(item: PurchaseRequest) {
    setForm({
      title: item.title,
      applicant: item.applicant,
      requested_on: item.requested_on,
      remark: item.remark,
      lines: item.lines.map((line) => ({
        name: line.name,
        specification: line.specification,
        unit: line.unit,
        quantity: line.quantity,
        required_on: line.required_on,
        technical_requirement: line.technical_requirement,
        note: line.note,
      })),
    });
    setEditing(item.id);
    setFormError("");
  }

  function submitForm(event: FormEvent) {
    event.preventDefault();
    if (!form) return;
    if (!form.title.trim()) {
      setFormError("请填写申请标题");
      return;
    }
    if (!form.requested_on) {
      setFormError("请填写申请日期");
      return;
    }
    const lineError = validateLines(form.lines);
    if (lineError) {
      setFormError(lineError);
      return;
    }
    setFormError("");
    void run(async () => {
      const payload = {
        title: form.title.trim(),
        applicant: form.applicant.trim(),
        requested_on: form.requested_on,
        remark: form.remark.trim(),
        lines: form.lines.map((line) => ({
          ...line,
          name: line.name.trim(),
          unit: line.unit.trim(),
          specification: line.specification?.trim() ?? "",
          technical_requirement: line.technical_requirement?.trim() ?? "",
          note: line.note?.trim() ?? "",
        })),
      };
      if (editing) {
        await updateProcurementRequest(projectId, editing, payload);
      } else {
        await createProcurementRequest(projectId, payload);
      }
      setForm(null);
      setEditing(null);
    }, editing ? "采购申请已更新" : "采购申请已创建（草稿）");
  }

  async function confirmStatus() {
    if (!pending) return;
    const { request, action } = pending;
    const ok = await run(
      () =>
        changeProcurementRequestStatus(projectId, request.id, {
          action,
          comment: comment.trim(),
        }),
      `${request.code} 已执行：${ACTION_LABELS[action]}`,
    );
    setPending(null);
    setComment("");
    if (ok) setDetailId(request.id);
  }

  const canEdit = (item: PurchaseRequest) =>
    item.status === "draft" || item.status === "rejected";

  return (
    <section aria-label="采购申请" className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-lg font-semibold">采购申请</h2>
        <Button type="button" size="sm" onClick={openCreate}>
          新建采购申请
        </Button>
      </div>

      {form ? (
        <form
          aria-label="采购申请表单"
          className="space-y-3 rounded-lg border p-4"
          onSubmit={submitForm}
        >
          <div className="grid gap-3 sm:grid-cols-3">
            <label className="space-y-1 text-sm">
              <span>申请标题 *</span>
              <input
                aria-label="申请标题"
                className={`${fieldClass} w-full`}
                value={form.title}
                onChange={(event) => setForm({ ...form, title: event.target.value })}
              />
            </label>
            <label className="space-y-1 text-sm">
              <span>申请人</span>
              <input
                aria-label="申请人"
                className={`${fieldClass} w-full`}
                value={form.applicant}
                onChange={(event) => setForm({ ...form, applicant: event.target.value })}
              />
            </label>
            <label className="space-y-1 text-sm">
              <span>申请日期 *</span>
              <input
                type="date"
                aria-label="申请日期"
                className={`${fieldClass} w-full`}
                value={form.requested_on}
                onChange={(event) => setForm({ ...form, requested_on: event.target.value })}
              />
            </label>
          </div>

          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-medium">采购明细</h3>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => setForm({ ...form, lines: [...form.lines, blankLine()] })}
              >
                增加明细
              </Button>
            </div>
            {form.lines.map((line, index) => (
              <div key={index} className="space-y-2 rounded border p-3">
                <div className="flex items-center justify-between text-xs text-muted-foreground">
                  <span>第 {index + 1} 行</span>
                  {form.lines.length > 1 ? (
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() =>
                        setForm({ ...form, lines: form.lines.filter((_, i) => i !== index) })
                      }
                    >
                      删除该行
                    </Button>
                  ) : null}
                </div>
                <div className="grid gap-3 sm:grid-cols-4">
                  <label className="space-y-1 text-sm">
                    <span>物料/服务名称 *</span>
                    <input
                      aria-label={`明细${index + 1}名称`}
                      className={`${fieldClass} w-full`}
                      value={line.name}
                      onChange={(event) =>
                        setForm({
                          ...form,
                          lines: form.lines.map((item, i) =>
                            i === index ? { ...item, name: event.target.value } : item,
                          ),
                        })
                      }
                    />
                  </label>
                  <label className="space-y-1 text-sm">
                    <span>规格型号</span>
                    <input
                      aria-label={`明细${index + 1}规格型号`}
                      className={`${fieldClass} w-full`}
                      value={line.specification ?? ""}
                      onChange={(event) =>
                        setForm({
                          ...form,
                          lines: form.lines.map((item, i) =>
                            i === index ? { ...item, specification: event.target.value } : item,
                          ),
                        })
                      }
                    />
                  </label>
                  <label className="space-y-1 text-sm">
                    <span>单位 *</span>
                    <input
                      aria-label={`明细${index + 1}单位`}
                      className={`${fieldClass} w-full`}
                      value={line.unit}
                      onChange={(event) =>
                        setForm({
                          ...form,
                          lines: form.lines.map((item, i) =>
                            i === index ? { ...item, unit: event.target.value } : item,
                          ),
                        })
                      }
                    />
                  </label>
                  <label className="space-y-1 text-sm">
                    <span>数量 *</span>
                    <input
                      aria-label={`明细${index + 1}数量`}
                      className={`${fieldClass} w-full`}
                      value={line.quantity}
                      onChange={(event) =>
                        setForm({
                          ...form,
                          lines: form.lines.map((item, i) =>
                            i === index ? { ...item, quantity: event.target.value } : item,
                          ),
                        })
                      }
                    />
                  </label>
                  <label className="space-y-1 text-sm">
                    <span>需求日期 *</span>
                    <input
                      type="date"
                      aria-label={`明细${index + 1}需求日期`}
                      className={`${fieldClass} w-full`}
                      value={line.required_on}
                      onChange={(event) =>
                        setForm({
                          ...form,
                          lines: form.lines.map((item, i) =>
                            i === index ? { ...item, required_on: event.target.value } : item,
                          ),
                        })
                      }
                    />
                  </label>
                  <label className="space-y-1 text-sm sm:col-span-2">
                    <span>技术要求</span>
                    <input
                      aria-label={`明细${index + 1}技术要求`}
                      className={`${fieldClass} w-full`}
                      value={line.technical_requirement ?? ""}
                      onChange={(event) =>
                        setForm({
                          ...form,
                          lines: form.lines.map((item, i) =>
                            i === index
                              ? { ...item, technical_requirement: event.target.value }
                              : item,
                          ),
                        })
                      }
                    />
                  </label>
                  <label className="space-y-1 text-sm">
                    <span>备注</span>
                    <input
                      aria-label={`明细${index + 1}备注`}
                      className={`${fieldClass} w-full`}
                      value={line.note ?? ""}
                      onChange={(event) =>
                        setForm({
                          ...form,
                          lines: form.lines.map((item, i) =>
                            i === index ? { ...item, note: event.target.value } : item,
                          ),
                        })
                      }
                    />
                  </label>
                </div>
              </div>
            ))}
          </div>

          <label className="block space-y-1 text-sm">
            <span>申请说明</span>
            <textarea
              aria-label="申请说明"
              className={`${fieldClass} w-full`}
              value={form.remark}
              onChange={(event) => setForm({ ...form, remark: event.target.value })}
            />
          </label>
          <p role="note" className="text-xs text-muted-foreground">
            申请参考金额只能由询价结果形成，不在申请阶段手工填写；提交后关键内容锁定，如需调整须退回草稿。
          </p>
          {formError ? (
            <p role="alert" className="text-destructive">
              {formError}
            </p>
          ) : null}
          <div className="flex gap-2">
            <Button type="submit" size="sm" disabled={saving}>
              {editing ? "保存修改" : "创建申请"}
            </Button>
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => {
                setForm(null);
                setEditing(null);
                setFormError("");
              }}
            >
              取消
            </Button>
          </div>
        </form>
      ) : null}

      <DataTable
        caption="采购申请列表"
        isLoading={loading && requests.length === 0}
        onRetry={onRetry}
        rows={requests}
        rowKey={(row) => row.id}
        emptyTitle="暂无采购申请"
        emptyDescription="先创建采购申请并提交批准，才能发起询价。"
        columns={[
          { key: "code", header: "申请编号" },
          { key: "title", header: "申请标题" },
          { key: "applicant", header: "申请人" },
          { key: "requested_on", header: "申请日期" },
          { key: "line_count", header: "明细", render: (row) => `${row.lines.length} 行` },
          {
            key: "reference_amount",
            header: "参考金额",
            align: "right",
            render: (row) => (row.reference_amount ? formatMoney(row.reference_amount) : "—"),
          },
          {
            key: "status",
            header: "状态",
            render: (row) => {
              const info = badge(REQUEST_STATUS_TONES, REQUEST_STATUS_LABELS, row.status);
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
                  onClick={() => setDetailId(row.id)}
                >
                  详情
                </Button>
                {canEdit(row) ? (
                  <Button type="button" variant="outline" size="sm" onClick={() => openEdit(row)}>
                    编辑
                  </Button>
                ) : null}
                {REQUEST_ACTIONS[row.status].map((action) => (
                  <Button
                    key={action}
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => {
                      setPending({ request: row, action });
                      setComment("");
                    }}
                  >
                    {ACTION_LABELS[action]}
                  </Button>
                ))}
              </div>
            ),
          },
        ]}
      />

      {detail ? (
        <div className="space-y-3 rounded-lg border p-4">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-medium">
              {detail.code} · {detail.title}
            </h3>
            <Button type="button" variant="outline" size="sm" onClick={() => setDetailId("")}>
              收起
            </Button>
          </div>
          <p className="text-xs text-muted-foreground">
            参考金额：
            {detail.reference_amount ? formatMoney(detail.reference_amount) : "尚未形成"}
            {detail.reference_rule ? `；${detail.reference_rule}` : ""}
          </p>
          <div className="overflow-x-auto rounded border">
            <table className="w-full text-sm">
              <caption className="sr-only">采购申请明细</caption>
              <thead className="bg-muted/60 text-muted-foreground">
                <tr>
                  <th className="px-3 py-2 text-left font-medium">行号</th>
                  <th className="px-3 py-2 text-left font-medium">名称</th>
                  <th className="px-3 py-2 text-left font-medium">规格型号</th>
                  <th className="px-3 py-2 text-left font-medium">单位</th>
                  <th className="px-3 py-2 text-right font-medium">数量</th>
                  <th className="px-3 py-2 text-left font-medium">需求日期</th>
                  <th className="px-3 py-2 text-left font-medium">技术要求</th>
                </tr>
              </thead>
              <tbody>
                {detail.lines.map((line) => (
                  <tr key={line.id} className="border-t">
                    <td className="px-3 py-2">{line.line_no}</td>
                    <td className="px-3 py-2">{line.name}</td>
                    <td className="px-3 py-2">{line.specification || "—"}</td>
                    <td className="px-3 py-2">{line.unit}</td>
                    <td className="px-3 py-2 text-right">{formatQuantity(line.quantity)}</td>
                    <td className="px-3 py-2">{line.required_on}</td>
                    <td className="px-3 py-2">{line.technical_requirement || "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div>
            <h4 className="text-xs font-medium text-muted-foreground">状态记录</h4>
            {detail.status_events.length === 0 ? (
              <p className="text-xs text-muted-foreground">暂无状态记录</p>
            ) : (
              <ul className="space-y-1 text-xs">
                {detail.status_events.map((event, index) => (
                  <li key={index}>
                    {event.at ?? ""} · {event.action ?? ""} → {event.status ?? ""}
                    {event.comment ? ` · ${event.comment}` : ""}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      ) : null}

      {pending ? (
        <label className="block text-sm">
          操作说明（可选）
          <input
            aria-label="状态操作说明"
            className={`${fieldClass} mt-1 w-full`}
            value={comment}
            onChange={(event) => setComment(event.target.value)}
          />
        </label>
      ) : null}
      <ConfirmDialog
        open={pending !== null}
        title={pending ? `${ACTION_LABELS[pending.action]}：${pending.request.code}` : ""}
        description={
          pending ? `${ACTION_CONFIRM_TEXT[pending.action]} 当前状态：${REQUEST_STATUS_LABELS[pending.request.status as RequestStatus]}` : ""
        }
        confirmText={pending ? ACTION_LABELS[pending.action] : "确认"}
        tone={pending && (pending.action === "cancel" || pending.action === "reject") ? "danger" : "default"}
        isConfirming={saving}
        onConfirm={() => void confirmStatus()}
        onCancel={() => setPending(null)}
      />
    </section>
  );
}
