"use client";

import { useMemo, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import {
  acceptLogisticsMaintenance,
  acceptLogisticsTask,
  cancelLogisticsTask,
  completeLogisticsMaintenance,
  completeLogisticsTask,
  createLogisticsMaintenance,
  createLogisticsServiceRequest,
  createLogisticsTask,
  dispatchLogisticsMaintenance,
  returnLogisticsTask,
  startLogisticsMaintenance,
  startLogisticsTask,
  submitLogisticsServiceRequest,
  updateLogisticsServiceRequest,
  withdrawLogisticsServiceRequest,
  type LogisticsFacility,
  type LogisticsMaintenance,
  type LogisticsResource,
  type LogisticsServiceRequest,
  type LogisticsTask,
} from "@/lib/api-client";

import {
  actionEvents,
  currentMonth,
  FACILITY_STATUS_LABELS,
  formatDateTime,
  formatMoney,
  isoFromDate,
  label,
  MAINTENANCE_ACTION_LABELS,
  MAINTENANCE_STATUS_LABELS,
  MAINTENANCE_STATUS_TONES,
  maintenanceActions,
  options,
  REQUEST_STATUS_LABELS,
  REQUEST_STATUS_TONES,
  REQUEST_TYPE_LABELS,
  requestEvents,
  TASK_ACTION_LABELS,
  TASK_STATUS_LABELS,
  TASK_STATUS_TONES,
  taskActions,
  today,
  URGENCY_LABELS,
  URGENCY_TONES,
} from "./shared";
import {
  DetailPanel,
  DetailRow,
  EventTimeline,
  sectionError,
  StatusPill,
  type SectionProps,
} from "./types";
import {
  FormError,
  Pagination,
  SelectField,
  TableFilters,
  TextField,
  TextareaField,
} from "./form";

const PAGE_SIZE = 8;

/* ------------------------------ 服务申请 ------------------------------ */

interface RequestForm {
  type: string;
  applicant: string;
  department: string;
  requested_date: string;
  content: string;
  location: string;
  urgency: string;
  note: string;
}

const emptyRequestForm: RequestForm = {
  type: "accommodation",
  applicant: "",
  department: "",
  requested_date: "",
  content: "",
  location: "",
  urgency: "normal",
  note: "",
};

type RequestAction =
  | { kind: "submit" | "withdraw"; row: LogisticsServiceRequest; reason?: string };

export function RequestsSection({
  projectId,
  requests,
  saving,
  run,
  loading,
  onRetry,
  error,
}: SectionProps & { requests: LogisticsServiceRequest[] }) {
  const [form, setForm] = useState<RequestForm | null>(null);
  const [editing, setEditing] = useState<string | null>(null);
  const [formError, setFormError] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [urgencyFilter, setUrgencyFilter] = useState("");
  const [search, setSearch] = useState("");
  const [applied, setApplied] = useState({ status: "", type: "", urgency: "", search: "" });
  const [page, setPage] = useState(1);
  const [detail, setDetail] = useState<LogisticsServiceRequest | null>(null);
  const [pending, setPending] = useState<RequestAction | null>(null);
  const [reason, setReason] = useState("");

  const rows = useMemo(
    () =>
      requests.filter((row) => {
        if (applied.status && row.status !== applied.status) return false;
        if (applied.type && row.type !== applied.type) return false;
        if (applied.urgency && row.urgency !== applied.urgency) return false;
        if (
          applied.search &&
          ![row.code, row.content, row.applicant, row.department, row.location].some((field) =>
            field.toLowerCase().includes(applied.search.toLowerCase()),
          )
        )
          return false;
        return true;
      }),
    [requests, applied],
  );

  function openCreate() {
    setForm({ ...emptyRequestForm, requested_date: today() });
    setEditing(null);
    setFormError("");
  }

  function openEdit(row: LogisticsServiceRequest) {
    setEditing(row.id);
    setFormError("");
    setForm({
      type: row.type,
      applicant: row.applicant,
      department: row.department,
      requested_date: row.requested_at.slice(0, 10),
      content: row.content,
      location: row.location,
      urgency: row.urgency,
      note: row.note,
    });
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!form) return;
    if (!form.content.trim()) return setFormError("请填写需求内容");
    if (!form.requested_date) return setFormError("请选择申请日期");
    const payload = {
      type: form.type,
      applicant: form.applicant,
      department: form.department,
      requested_at: isoFromDate(form.requested_date),
      content: form.content.trim(),
      location: form.location,
      urgency: form.urgency,
      note: form.note,
    };
    const ok = await run(
      () =>
        editing
          ? updateLogisticsServiceRequest(projectId, editing, payload)
          : createLogisticsServiceRequest(projectId, payload),
      editing ? "服务申请已更新" : "服务申请已保存为草稿",
    );
    if (ok) {
      setForm(null);
      setEditing(null);
    }
  }

  async function executePending() {
    if (!pending) return;
    const { kind, row } = pending;
    if (kind === "withdraw" && !reason.trim()) return;
    const ok = await run(
      () =>
        kind === "submit"
          ? submitLogisticsServiceRequest(projectId, row.id)
          : withdrawLogisticsServiceRequest(projectId, row.id, reason.trim()),
      kind === "submit" ? "服务申请已提交" : "服务申请已撤回",
    );
    if (ok) {
      setPending(null);
      setReason("");
      setDetail(null);
    }
  }

  return (
    <section aria-label="服务申请" className="space-y-3">
      <div className="flex flex-wrap gap-2">
        <Button type="button" onClick={openCreate}>
          新建服务申请
        </Button>
      </div>

      <TableFilters
        onSearch={() => {
          setApplied({ status: statusFilter, type: typeFilter, urgency: urgencyFilter, search });
          setPage(1);
        }}
        onReset={() => {
          setStatusFilter("");
          setTypeFilter("");
          setUrgencyFilter("");
          setSearch("");
          setApplied({ status: "", type: "", urgency: "", search: "" });
          setPage(1);
        }}
      >
        <input
          aria-label="申请搜索"
          className="h-10 rounded-md border bg-background px-3 text-sm"
          placeholder="编号 / 内容 / 申请人"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />
        <select
          aria-label="申请状态筛选"
          className="h-10 rounded-md border bg-background px-3 text-sm"
          value={statusFilter}
          onChange={(event) => setStatusFilter(event.target.value)}
        >
          <option value="">全部状态</option>
          {options(REQUEST_STATUS_LABELS).map((item) => (
            <option key={item.value} value={item.value}>
              {item.label}
            </option>
          ))}
        </select>
        <select
          aria-label="申请类型筛选"
          className="h-10 rounded-md border bg-background px-3 text-sm"
          value={typeFilter}
          onChange={(event) => setTypeFilter(event.target.value)}
        >
          <option value="">全部类型</option>
          {options(REQUEST_TYPE_LABELS).map((item) => (
            <option key={item.value} value={item.value}>
              {item.label}
            </option>
          ))}
        </select>
        <select
          aria-label="紧急程度筛选"
          className="h-10 rounded-md border bg-background px-3 text-sm"
          value={urgencyFilter}
          onChange={(event) => setUrgencyFilter(event.target.value)}
        >
          <option value="">全部紧急程度</option>
          {options(URGENCY_LABELS).map((item) => (
            <option key={item.value} value={item.value}>
              {item.label}
            </option>
          ))}
        </select>
      </TableFilters>

      {form ? (
        <form onSubmit={submit} className="grid gap-3 rounded-lg border p-4 sm:grid-cols-2">
          <SelectField
            label="申请类型"
            required
            value={form.type}
            options={options(REQUEST_TYPE_LABELS)}
            onChange={(value) => setForm({ ...form, type: value })}
          />
          <TextField
            label="申请人"
            value={form.applicant}
            onChange={(value) => setForm({ ...form, applicant: value })}
          />
          <TextField
            label="申请部门"
            value={form.department}
            onChange={(value) => setForm({ ...form, department: value })}
          />
          <TextField
            label="申请日期"
            type="date"
            required
            value={form.requested_date}
            onChange={(value) => setForm({ ...form, requested_date: value })}
          />
          <TextField
            label="需求地点"
            value={form.location}
            onChange={(value) => setForm({ ...form, location: value })}
          />
          <SelectField
            label="紧急程度"
            value={form.urgency}
            options={options(URGENCY_LABELS)}
            onChange={(value) => setForm({ ...form, urgency: value })}
          />
          <TextareaField
            label="需求内容"
            required
            value={form.content}
            onChange={(value) => setForm({ ...form, content: value })}
          />
          <TextareaField
            label="申请备注"
            value={form.note}
            onChange={(value) => setForm({ ...form, note: value })}
          />
          <FormError message={formError} />
          <div className="flex gap-2 sm:col-span-2">
            <Button type="submit" disabled={saving}>
              {saving ? "保存中…" : "保存草稿"}
            </Button>
            <Button
              type="button"
              variant="outline"
              disabled={saving}
              onClick={() => {
                setForm(null);
                setEditing(null);
              }}
            >
              取消
            </Button>
          </div>
        </form>
      ) : null}

      {loading ? <p role="status">正在加载服务申请…</p> : error ? sectionError(error, onRetry) : null}
      {!loading && !error && requests.length === 0 ? (
        <p data-testid="empty-state" className="text-sm text-muted-foreground">
          暂无服务申请，可新建草稿后提交。
        </p>
      ) : null}

      {rows.length > 0 ? (
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-muted-foreground">
              <th className="p-2">申请编号</th>
              <th className="p-2">类型</th>
              <th className="p-2">申请人</th>
              <th className="p-2">紧急程度</th>
              <th className="p-2">状态</th>
              <th className="p-2">申请时间</th>
              <th className="p-2">操作</th>
            </tr>
          </thead>
          <tbody>
            {rows.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE).map((row) => (
              <tr key={row.id} className="border-t">
                <td className="p-2 font-mono text-xs">{row.code}</td>
                <td className="p-2">{label(REQUEST_TYPE_LABELS, row.type)}</td>
                <td className="p-2">{row.applicant || "—"}</td>
                <td className="p-2">
                  <StatusPill toneMap={URGENCY_TONES} labelMap={URGENCY_LABELS} status={row.urgency} />
                </td>
                <td className="p-2">
                  <StatusPill
                    toneMap={REQUEST_STATUS_TONES}
                    labelMap={REQUEST_STATUS_LABELS}
                    status={row.status}
                  />
                </td>
                <td className="p-2">{formatDateTime(row.requested_at)}</td>
                <td className="flex flex-wrap gap-1 p-2">
                  <Button type="button" variant="outline" size="sm" onClick={() => setDetail(row)}>
                    申请详情
                  </Button>
                  {row.status === "draft" ? (
                    <>
                      <Button type="button" variant="outline" size="sm" onClick={() => openEdit(row)}>
                        编辑申请
                      </Button>
                      <Button
                        type="button"
                        size="sm"
                        onClick={() => setPending({ kind: "submit", row })}
                      >
                        提交申请
                      </Button>
                    </>
                  ) : null}
                  {row.status === "submitted" ? (
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => setPending({ kind: "withdraw", row })}
                    >
                      撤回申请
                    </Button>
                  ) : null}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : null}

      <Pagination total={rows.length} page={page} pageSize={PAGE_SIZE} onPageChange={setPage} />

      {detail ? (
        <DetailPanel title={`申请详情：${detail.code}`} onClose={() => setDetail(null)}>
          <DetailRow label="申请类型">{label(REQUEST_TYPE_LABELS, detail.type)}</DetailRow>
          <DetailRow label="申请人">{detail.applicant || "—"}</DetailRow>
          <DetailRow label="申请部门">{detail.department || "—"}</DetailRow>
          <DetailRow label="申请时间">{formatDateTime(detail.requested_at)}</DetailRow>
          <DetailRow label="需求内容">{detail.content}</DetailRow>
          <DetailRow label="地点">{detail.location || "—"}</DetailRow>
          <DetailRow label="紧急程度">{label(URGENCY_LABELS, detail.urgency)}</DetailRow>
          <DetailRow label="当前状态">{label(REQUEST_STATUS_LABELS, detail.status)}</DetailRow>
          <div className="space-y-2">
            <div className="font-medium">状态流转</div>
            <EventTimeline events={requestEvents(detail.status_events)} />
          </div>
        </DetailPanel>
      ) : null}

      <ConfirmDialog
        open={pending !== null}
        title={
          pending
            ? pending.kind === "submit"
              ? `提交申请「${pending.row.code}」？提交后内容不可再覆盖。`
              : `撤回申请「${pending.row.code}」？`
            : ""
        }
        confirmText={pending?.kind === "submit" ? "确认提交" : "确认撤回"}
        isConfirming={saving}
        tone={pending?.kind === "withdraw" ? "danger" : "default"}
        onConfirm={() => void executePending()}
        onCancel={() => {
          setPending(null);
          setReason("");
        }}
      >
        {pending?.kind === "withdraw" ? (
          <div className="space-y-1">
            <label htmlFor="withdraw-reason" className="text-sm font-medium">
              撤回原因
            </label>
            <textarea
              id="withdraw-reason"
              rows={2}
              className="w-full rounded-md border px-3 py-2 text-sm"
              value={reason}
              onChange={(event) => setReason(event.target.value)}
            />
            {reason.trim() ? null : <p className="text-xs text-red-600">撤回原因必填</p>}
          </div>
        ) : null}
      </ConfirmDialog>
    </section>
  );
}

/* ------------------------------ 任务派发 ------------------------------ */

interface TaskForm {
  request_id: string;
  assignee: string;
  department: string;
  planned_date: string;
  note: string;
}

type TaskPending =
  | { kind: "start" | "complete" | "accept"; row: LogisticsTask }
  | { kind: "return" | "cancel"; row: LogisticsTask };

export function TasksSection({
  projectId,
  tasks,
  requests,
  saving,
  run,
  loading,
  onRetry,
  error,
}: SectionProps & { tasks: LogisticsTask[]; requests: LogisticsServiceRequest[] }) {
  const dispatchable = requests.filter((row) => row.status === "submitted");
  const [form, setForm] = useState<TaskForm | null>(null);
  const [formError, setFormError] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [assignee, setAssignee] = useState("");
  const [overdueOnly, setOverdueOnly] = useState(false);
  const [applied, setApplied] = useState({ status: "", assignee: "", overdue: false });
  const [page, setPage] = useState(1);
  const [detail, setDetail] = useState<LogisticsTask | null>(null);
  const [pending, setPending] = useState<TaskPending | null>(null);
  const [note, setNote] = useState("");

  const rows = useMemo(
    () =>
      tasks.filter((row) => {
        if (applied.status && row.status !== applied.status) return false;
        if (applied.assignee && !row.assignee.includes(applied.assignee)) return false;
        if (applied.overdue) {
          const open = row.status === "pending" || row.status === "processing";
          if (!open || new Date(row.planned_completion_at).getTime() >= Date.now()) return false;
        }
        return true;
      }),
    [tasks, applied],
  );

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!form) return;
    if (!form.request_id) return setFormError("请选择要派发的服务申请");
    if (!form.assignee.trim()) return setFormError("请指定责任人");
    if (!form.planned_date) return setFormError("请选择计划完成时间");
    const ok = await run(
      () =>
        createLogisticsTask(projectId, {
          request_id: form.request_id,
          assignee: form.assignee.trim(),
          department: form.department,
          planned_completion_at: isoFromDate(form.planned_date),
          note: form.note,
        }),
      "后勤任务已派发",
    );
    if (ok) {
      setForm(null);
      setFormError("");
    }
  }

  async function executePending() {
    if (!pending) return;
    const { kind, row } = pending;
    if ((kind === "return" || kind === "cancel") && !note.trim()) return;
    const actions: Record<string, () => Promise<unknown>> = {
      start: () => startLogisticsTask(projectId, row.id, { note }),
      complete: () => completeLogisticsTask(projectId, row.id, { note }),
      accept: () => acceptLogisticsTask(projectId, row.id, { note }),
      return: () => returnLogisticsTask(projectId, row.id, { reason: note.trim() }),
      cancel: () => cancelLogisticsTask(projectId, row.id, { reason: note.trim() }),
    };
    const messages: Record<string, string> = {
      start: "任务已接收并进入处理中",
      complete: "任务已提交完成，等待验收",
      accept: "任务已验收完成",
      return: "任务已退回处理",
      cancel: "任务已取消",
    };
    const ok = await run(actions[kind], messages[kind]);
    if (ok) {
      setPending(null);
      setNote("");
      setDetail(null);
    }
  }

  const needsReason = pending?.kind === "return" || pending?.kind === "cancel";

  return (
    <section aria-label="任务派发" className="space-y-3">
      <div className="flex flex-wrap gap-2">
        <Button
          type="button"
          onClick={() => {
            setForm({ request_id: "", assignee: "", department: "", planned_date: today(), note: "" });
            setFormError("");
          }}
          disabled={dispatchable.length === 0}
        >
          派发后勤任务
        </Button>
        {dispatchable.length === 0 ? (
          <span className="self-center text-xs text-muted-foreground">
            暂无可派发的已提交申请
          </span>
        ) : null}
      </div>

      <TableFilters
        onSearch={() => {
          setApplied({ status: statusFilter, assignee, overdue: overdueOnly });
          setPage(1);
        }}
        onReset={() => {
          setStatusFilter("");
          setAssignee("");
          setOverdueOnly(false);
          setApplied({ status: "", assignee: "", overdue: false });
          setPage(1);
        }}
      >
        <select
          aria-label="任务状态筛选"
          className="h-10 rounded-md border bg-background px-3 text-sm"
          value={statusFilter}
          onChange={(event) => setStatusFilter(event.target.value)}
        >
          <option value="">全部状态</option>
          {options(TASK_STATUS_LABELS).map((item) => (
            <option key={item.value} value={item.value}>
              {item.label}
            </option>
          ))}
        </select>
        <input
          aria-label="责任人筛选"
          className="h-10 rounded-md border bg-background px-3 text-sm"
          placeholder="责任人"
          value={assignee}
          onChange={(event) => setAssignee(event.target.value)}
        />
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={overdueOnly}
            onChange={(event) => setOverdueOnly(event.target.checked)}
          />
          仅看逾期
        </label>
      </TableFilters>

      {form ? (
        <form onSubmit={submit} className="grid gap-3 rounded-lg border p-4 sm:grid-cols-2">
          <SelectField
            label="关联服务申请"
            required
            value={form.request_id}
            placeholder="请选择已提交的申请"
            options={dispatchable.map((row) => ({ value: row.id, label: `${row.code} · ${row.content}` }))}
            onChange={(value) => setForm({ ...form, request_id: value })}
          />
          <TextField
            label="责任人"
            required
            value={form.assignee}
            onChange={(value) => setForm({ ...form, assignee: value })}
          />
          <TextField
            label="处理部门"
            value={form.department}
            onChange={(value) => setForm({ ...form, department: value })}
          />
          <TextField
            label="计划完成时间"
            type="date"
            required
            value={form.planned_date}
            onChange={(value) => setForm({ ...form, planned_date: value })}
          />
          <TextareaField
            label="派发说明"
            value={form.note}
            onChange={(value) => setForm({ ...form, note: value })}
          />
          <FormError message={formError} />
          <div className="flex gap-2 sm:col-span-2">
            <Button type="submit" disabled={saving}>
              {saving ? "提交中…" : "确认派发"}
            </Button>
            <Button type="button" variant="outline" disabled={saving} onClick={() => setForm(null)}>
              取消
            </Button>
          </div>
        </form>
      ) : null}

      {loading ? <p role="status">正在加载后勤任务…</p> : error ? sectionError(error, onRetry) : null}
      {!loading && !error && tasks.length === 0 ? (
        <p data-testid="empty-state" className="text-sm text-muted-foreground">
          暂无后勤任务，派发已提交的服务申请后生成任务。
        </p>
      ) : null}

      {rows.length > 0 ? (
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-muted-foreground">
              <th className="p-2">任务编号</th>
              <th className="p-2">来源申请</th>
              <th className="p-2">标题</th>
              <th className="p-2">责任人</th>
              <th className="p-2">计划完成</th>
              <th className="p-2">状态</th>
              <th className="p-2">操作</th>
            </tr>
          </thead>
          <tbody>
            {rows.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE).map((row) => (
              <tr key={row.id} className="border-t">
                <td className="p-2 font-mono text-xs">{row.code}</td>
                <td className="p-2 font-mono text-xs">{row.request_code}</td>
                <td className="p-2">{row.title || "—"}</td>
                <td className="p-2">{row.assignee || "—"}</td>
                <td className="p-2">{formatDateTime(row.planned_completion_at)}</td>
                <td className="p-2">
                  <StatusPill
                    toneMap={TASK_STATUS_TONES}
                    labelMap={TASK_STATUS_LABELS}
                    status={row.status}
                  />
                </td>
                <td className="flex flex-wrap gap-1 p-2">
                  <Button type="button" variant="outline" size="sm" onClick={() => setDetail(row)}>
                    任务详情
                  </Button>
                  {taskActions(row.status).map((action) => (
                    <Button
                      key={action}
                      type="button"
                      size="sm"
                      variant={action === "accept" ? "default" : "outline"}
                      onClick={() => {
                        setNote("");
                        setPending({ kind: action as TaskPending["kind"], row });
                      }}
                    >
                      {TASK_ACTION_LABELS[action]}
                    </Button>
                  ))}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : null}

      <Pagination total={rows.length} page={page} pageSize={PAGE_SIZE} onPageChange={setPage} />

      {detail ? (
        <DetailPanel title={`任务详情：${detail.code}`} onClose={() => setDetail(null)}>
          <DetailRow label="来源申请">{detail.request_code}</DetailRow>
          <DetailRow label="任务标题">{detail.title || "—"}</DetailRow>
          <DetailRow label="任务说明">{detail.description || "—"}</DetailRow>
          <DetailRow label="责任人">{detail.assignee || "—"}</DetailRow>
          <DetailRow label="处理部门">{detail.department || "—"}</DetailRow>
          <DetailRow label="计划完成">{formatDateTime(detail.planned_completion_at)}</DetailRow>
          <DetailRow label="当前状态">{label(TASK_STATUS_LABELS, detail.status)}</DetailRow>
          <DetailRow label="派发时间">{formatDateTime(detail.dispatched_at)}</DetailRow>
          <DetailRow label="开始处理">{formatDateTime(detail.started_at)}</DetailRow>
          <DetailRow label="提交完成">{formatDateTime(detail.completed_at)}</DetailRow>
          <DetailRow label="验收时间">{formatDateTime(detail.accepted_at)}</DetailRow>
          {detail.return_reason ? (
            <DetailRow label="退回原因">{detail.return_reason}</DetailRow>
          ) : null}
          <div className="space-y-2">
            <div className="font-medium">状态流转</div>
            <EventTimeline events={actionEvents(detail.events)} />
          </div>
        </DetailPanel>
      ) : null}

      <ConfirmDialog
        open={pending !== null}
        title={pending ? `确认对任务「${pending.row.code}」执行${TASK_ACTION_LABELS[pending.kind]}？` : ""}
        description={
          needsReason
            ? "退回或取消任务必须填写原因，原因会写入任务流转记录。"
            : "操作结果由后端状态机校验，已完成任务不可重复完成。"
        }
        confirmText={pending ? TASK_ACTION_LABELS[pending.kind] : "确认"}
        isConfirming={saving}
        tone={needsReason ? "danger" : "default"}
        onConfirm={() => void executePending()}
        onCancel={() => {
          setPending(null);
          setNote("");
        }}
      >
        <div className="space-y-1">
          <label htmlFor="task-note" className="text-sm font-medium">
            {needsReason ? "原因（必填）" : "操作说明（可选）"}
          </label>
          <textarea
            id="task-note"
            rows={2}
            className="w-full rounded-md border px-3 py-2 text-sm"
            value={note}
            onChange={(event) => setNote(event.target.value)}
          />
          {needsReason && !note.trim() ? (
            <p className="text-xs text-red-600">请填写原因</p>
          ) : null}
        </div>
      </ConfirmDialog>
    </section>
  );
}

/* ------------------------------ 维修维护 ------------------------------ */

interface MaintenanceForm {
  facility_id: string;
  resource_id: string;
  applicant: string;
  issue_description: string;
  assignee: string;
}

type MaintenancePending =
  | { kind: "dispatch"; row: LogisticsMaintenance }
  | { kind: "start" | "accept"; row: LogisticsMaintenance }
  | { kind: "complete"; row: LogisticsMaintenance };

export function MaintenanceSection({
  projectId,
  maintenances,
  facilities,
  resources,
  saving,
  run,
  loading,
  onRetry,
  error,
}: SectionProps & {
  maintenances: LogisticsMaintenance[];
  facilities: LogisticsFacility[];
  resources: LogisticsResource[];
}) {
  const [form, setForm] = useState<MaintenanceForm | null>(null);
  const [formError, setFormError] = useState("");
  const [facilityFilter, setFacilityFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [applied, setApplied] = useState({ facility_id: "", status: "" });
  const [page, setPage] = useState(1);
  const [detail, setDetail] = useState<LogisticsMaintenance | null>(null);
  const [pending, setPending] = useState<MaintenancePending | null>(null);
  const [note, setNote] = useState("");
  const [assignee, setAssignee] = useState("");
  const [result, setResult] = useState("");
  const [cost, setCost] = useState("0");
  const [afterStatus, setAfterStatus] = useState("active");

  const rows = useMemo(
    () =>
      maintenances.filter((row) => {
        if (applied.facility_id && row.facility_id !== applied.facility_id) return false;
        if (applied.status && row.status !== applied.status) return false;
        return true;
      }),
    [maintenances, applied],
  );

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!form) return;
    if (!form.facility_id) return setFormError("请选择维修设施");
    if (!form.issue_description.trim()) return setFormError("请填写故障描述");
    const ok = await run(
      () =>
        createLogisticsMaintenance(projectId, {
          facility_id: form.facility_id,
          resource_id: form.resource_id || null,
          applicant: form.applicant,
          issue_description: form.issue_description.trim(),
          assignee: form.assignee,
        }),
      "维修单已创建",
    );
    if (ok) {
      setForm(null);
      setFormError("");
    }
  }

  function openAction(row: LogisticsMaintenance, kind: MaintenancePending["kind"]) {
    setNote("");
    setAssignee(row.assignee);
    setResult(row.result);
    setCost(row.cost);
    setAfterStatus(row.before_status && row.before_status !== "scrapped" ? row.before_status : "active");
    setPending({ kind, row });
  }

  async function executePending() {
    if (!pending) return;
    const { kind, row } = pending;
    if (kind === "dispatch" && !assignee.trim()) return;
    if (kind === "complete" && (!result.trim() || !/^\d+(\.\d{1,2})?$/.test(cost))) return;
    const actions: Record<string, () => Promise<unknown>> = {
      dispatch: () => dispatchLogisticsMaintenance(projectId, row.id, { assignee: assignee.trim(), note }),
      start: () => startLogisticsMaintenance(projectId, row.id, { note }),
      complete: () =>
        completeLogisticsMaintenance(projectId, row.id, {
          result: result.trim(),
          cost,
          after_status: afterStatus,
          operator: row.assignee,
        }),
      accept: () => acceptLogisticsMaintenance(projectId, row.id, { acceptance_note: note }),
    };
    const messages: Record<string, string> = {
      dispatch: "维修任务已派发",
      start: "维修已开始，设施状态同步更新",
      complete: "维修已完工，等待验收",
      accept: "维修已验收",
    };
    const ok = await run(actions[kind], messages[kind]);
    if (ok) {
      setPending(null);
      setDetail(null);
    }
  }

  return (
    <section aria-label="维修维护" className="space-y-3">
      <div className="flex flex-wrap gap-2">
        <Button
          type="button"
          onClick={() => {
            setForm({ facility_id: "", resource_id: "", applicant: "", issue_description: "", assignee: "" });
            setFormError("");
          }}
        >
          新建维修单
        </Button>
      </div>

      <TableFilters
        onSearch={() => {
          setApplied({ facility_id: facilityFilter, status: statusFilter });
          setPage(1);
        }}
        onReset={() => {
          setFacilityFilter("");
          setStatusFilter("");
          setApplied({ facility_id: "", status: "" });
          setPage(1);
        }}
      >
        <select
          aria-label="维修设施筛选"
          className="h-10 rounded-md border bg-background px-3 text-sm"
          value={facilityFilter}
          onChange={(event) => setFacilityFilter(event.target.value)}
        >
          <option value="">全部设施</option>
          {facilities.map((row) => (
            <option key={row.id} value={row.id}>
              {row.name}（{row.code}）
            </option>
          ))}
        </select>
        <select
          aria-label="维修状态筛选"
          className="h-10 rounded-md border bg-background px-3 text-sm"
          value={statusFilter}
          onChange={(event) => setStatusFilter(event.target.value)}
        >
          <option value="">全部状态</option>
          {options(MAINTENANCE_STATUS_LABELS).map((item) => (
            <option key={item.value} value={item.value}>
              {item.label}
            </option>
          ))}
        </select>
      </TableFilters>

      {form ? (
        <form onSubmit={submit} className="grid gap-3 rounded-lg border p-4 sm:grid-cols-2">
          <SelectField
            label="维修设施"
            required
            value={form.facility_id}
            placeholder="请选择设施"
            options={facilities.map((row) => ({ value: row.id, label: `${row.name}（${row.code}）` }))}
            onChange={(value) => setForm({ ...form, facility_id: value })}
          />
          <SelectField
            label="关联后勤资源"
            value={form.resource_id}
            placeholder="可不关联"
            options={resources.map((row) => ({ value: row.id, label: `${row.name}（${row.code}）` }))}
            onChange={(value) => setForm({ ...form, resource_id: value })}
          />
          <TextField
            label="报修人"
            value={form.applicant}
            onChange={(value) => setForm({ ...form, applicant: value })}
          />
          <TextField
            label="维修负责人"
            value={form.assignee}
            onChange={(value) => setForm({ ...form, assignee: value })}
          />
          <TextareaField
            label="故障描述"
            required
            value={form.issue_description}
            onChange={(value) => setForm({ ...form, issue_description: value })}
          />
          <FormError message={formError} />
          <div className="flex gap-2 sm:col-span-2">
            <Button type="submit" disabled={saving}>
              {saving ? "提交中…" : "创建维修单"}
            </Button>
            <Button type="button" variant="outline" disabled={saving} onClick={() => setForm(null)}>
              取消
            </Button>
          </div>
        </form>
      ) : null}

      {loading ? <p role="status">正在加载维修记录…</p> : error ? sectionError(error, onRetry) : null}
      {!loading && !error && maintenances.length === 0 ? (
        <p data-testid="empty-state" className="text-sm text-muted-foreground">
          暂无维修单。同一设施存在未完成维修时，后端会拒绝重复创建。
        </p>
      ) : null}

      {rows.length > 0 ? (
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-muted-foreground">
              <th className="p-2">维修编号</th>
              <th className="p-2">设施</th>
              <th className="p-2">故障描述</th>
              <th className="p-2">维修负责人</th>
              <th className="p-2">费用</th>
              <th className="p-2">状态</th>
              <th className="p-2">操作</th>
            </tr>
          </thead>
          <tbody>
            {rows.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE).map((row) => (
              <tr key={row.id} className="border-t">
                <td className="p-2 font-mono text-xs">{row.code}</td>
                <td className="p-2">{row.facility_name}</td>
                <td className="p-2">{row.issue_description}</td>
                <td className="p-2">{row.assignee || "—"}</td>
                <td className="p-2">{formatMoney(row.cost)}</td>
                <td className="p-2">
                  <StatusPill
                    toneMap={MAINTENANCE_STATUS_TONES}
                    labelMap={MAINTENANCE_STATUS_LABELS}
                    status={row.status}
                  />
                </td>
                <td className="flex flex-wrap gap-1 p-2">
                  <Button type="button" variant="outline" size="sm" onClick={() => setDetail(row)}>
                    维修详情
                  </Button>
                  {maintenanceActions(row.status).map((action) => (
                    <Button
                      key={action}
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => openAction(row, action as MaintenancePending["kind"])}
                    >
                      {MAINTENANCE_ACTION_LABELS[action]}
                    </Button>
                  ))}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : null}

      <Pagination total={rows.length} page={page} pageSize={PAGE_SIZE} onPageChange={setPage} />

      {detail ? (
        <DetailPanel title={`维修详情：${detail.code}`} onClose={() => setDetail(null)}>
          <DetailRow label="维修设施">{detail.facility_name}</DetailRow>
          <DetailRow label="故障描述">{detail.issue_description}</DetailRow>
          <DetailRow label="维修负责人">{detail.assignee || "—"}</DetailRow>
          <DetailRow label="维修材料">{detail.repair_materials || "—"}</DetailRow>
          <DetailRow label="维修费用">{formatMoney(detail.cost)}</DetailRow>
          <DetailRow label="开始时间">{formatDateTime(detail.start_at)}</DetailRow>
          <DetailRow label="完成时间">{formatDateTime(detail.complete_at)}</DetailRow>
          <DetailRow label="维修前状态">
            {label(FACILITY_STATUS_LABELS, detail.before_status)}
          </DetailRow>
          <DetailRow label="维修后状态">
            {label(FACILITY_STATUS_LABELS, detail.after_status)}
          </DetailRow>
          <DetailRow label="维修结果">{detail.result || "—"}</DetailRow>
          <DetailRow label="验收记录">{detail.acceptance_note || "—"}</DetailRow>
          <DetailRow label="当前状态">{label(MAINTENANCE_STATUS_LABELS, detail.status)}</DetailRow>
          <div className="space-y-2">
            <div className="font-medium">维修流转</div>
            <EventTimeline events={actionEvents(detail.events)} />
          </div>
        </DetailPanel>
      ) : null}

      <ConfirmDialog
        open={pending !== null}
        title={
          pending ? `确认对维修单「${pending.row.code}」执行${MAINTENANCE_ACTION_LABELS[pending.kind]}？` : ""
        }
        confirmText={pending ? MAINTENANCE_ACTION_LABELS[pending.kind] : "确认"}
        isConfirming={saving}
        onConfirm={() => void executePending()}
        onCancel={() => setPending(null)}
      >
        {pending?.kind === "dispatch" ? (
          <TextField label="派给维修人员" required value={assignee} onChange={setAssignee} />
        ) : null}
        {pending?.kind === "complete" ? (
          <div className="space-y-2">
            <TextareaField label="维修结果" required value={result} onChange={setResult} />
            <TextField label="维修材料" value={note} onChange={setNote} />
            <TextField label="维修费用" value={cost} onChange={setCost} hint="最多两位小数" />
            <SelectField
              label="维修后设施状态"
              value={afterStatus}
              options={[
                { value: "active", label: "启用" },
                { value: "disabled", label: "停用" },
                { value: "scrapped", label: "报废" },
              ]}
              onChange={setAfterStatus}
            />
          </div>
        ) : null}
        {pending?.kind === "start" || pending?.kind === "accept" ? (
          <TextareaField
            label={pending.kind === "accept" ? "验收记录" : "操作说明"}
            value={note}
            onChange={setNote}
          />
        ) : null}
      </ConfirmDialog>
    </section>
  );
}
