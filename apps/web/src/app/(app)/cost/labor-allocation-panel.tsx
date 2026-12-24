"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { DataTable } from "@/components/ui/data-table";
import { StatusBadge, type StatusTone } from "@/components/ui/status-badge";
import {
  createLaborAllocation,
  describeApiError,
  getLaborAllocationExpense,
  listLaborAllocationExpenses,
  listWbsTasks,
  type LaborAllocationExpenseDetail,
  type LaborAllocationExpenseRow,
  type LaborAllocationStatus,
  type WbsTask,
} from "@/lib/api-client";

const fieldClass = "rounded border bg-background px-3 py-2 text-sm";
const inputClass = "rounded border bg-background px-2 py-1 text-sm w-32";

export const LABOR_ALLOCATION_STATUS_LABELS: Record<LaborAllocationStatus, string> = {
  allocatable: "可分摊",
  partial: "部分已分摊",
  fully_allocated: "已全部分摊",
  not_allocatable: "不可分摊",
};

const STATUS_TONES: Record<LaborAllocationStatus, StatusTone> = {
  allocatable: "info",
  partial: "warning",
  fully_allocated: "success",
  not_allocatable: "danger",
};

/** 后端金额为精确 Decimal 字符串；前端只做展示与“用户输入合计”的本地比较，不做业务累计计算。 */
function money(value: string | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  const amount = Number(value);
  if (!Number.isFinite(amount)) return value;
  return amount.toLocaleString("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

/** 以“分”为单位比较用户输入，避免浮点误差影响超额判断。 */
function toCents(value: string): number | null {
  const trimmed = value.trim();
  if (!/^\d+(\.\d{1,2})?$/.test(trimmed)) return null;
  return Math.round(Number(trimmed) * 100);
}

function newRequestId(): string {
  if (typeof globalThis.crypto?.randomUUID === "function") return globalThis.crypto.randomUUID();
  return `la-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

type LoadState<T> =
  | { phase: "idle" }
  | { phase: "loading" }
  | { phase: "ready"; data: T }
  | { phase: "error"; message: string };

interface DraftLine {
  taskId: string;
  amount: string;
  note: string;
}

/** 批次中的一行：每行绑定独立 request_id，失败重试始终复用该行原 request_id。 */
interface BatchLine extends DraftLine {
  requestId: string;
}

/** 行级结果：成功行记录后端返回的任务编码，失败行保留可重试原因。 */
interface BatchLineResult {
  requestId: string;
  taskId: string;
  amount: string;
  status: "success" | "failed";
  taskCode: string;
  message: string;
}

interface PendingSubmit {
  expenseId: string;
  expenseCode: string;
  lines: BatchLine[];
  results: BatchLineResult[];
}

const TASK_STATUS_LABELS: Record<string, string> = {
  not_started: "未开始",
  in_progress: "进行中",
  paused: "已暂停",
  completed: "已完成",
};

interface LaborAllocationPanelProps {
  projectId: string;
}

/**
 * 人工费成本支出 WBS 分摊面板（P1-INTEGRATION-021）。
 *
 * 只有已确认的人工费科目支出可分摊；金额由用户逐任务显式填写，界面实时显示合计与剩余余额，
 * 超额、负数、零金额、非两位小数或任务重复时禁止提交；提交前二次确认，失败后复用同一
 * request_id 重试；成功后刷新支出分摊状态并通知成本工作台刷新汇总；项目切换清空全部状态。
 * 不按人数、工时或工程量推算任何金额，也不自动分配未分摊余额。
 */
export function LaborAllocationPanel({ projectId }: LaborAllocationPanelProps) {
  const [expenses, setExpenses] = useState<LoadState<LaborAllocationExpenseRow[]>>({
    phase: "idle",
  });
  const [tasks, setTasks] = useState<WbsTask[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<LoadState<LaborAllocationExpenseDetail>>({ phase: "idle" });
  const [draft, setDraft] = useState<DraftLine[]>([{ taskId: "", amount: "", note: "" }]);
  const [reloadToken, setReloadToken] = useState(0);
  const [pending, setPending] = useState<PendingSubmit | null>(null);
  const [confirming, setConfirming] = useState<PendingSubmit | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    setExpenses({ phase: "idle" });
    setTasks([]);
    setSelectedId(null);
    setDetail({ phase: "idle" });
    setDraft([{ taskId: "", amount: "", note: "" }]);
    setPending(null);
    setConfirming(null);
    setActionError(null);
    setNotice(null);
  }, [projectId]);

  useEffect(() => {
    if (!projectId) return;
    let current = true;
    setExpenses({ phase: "loading" });
    listLaborAllocationExpenses(projectId)
      .then((result) => {
        if (current) setExpenses({ phase: "ready", data: result.data });
      })
      .catch((cause: unknown) => {
        if (current) setExpenses({ phase: "error", message: describeApiError(cause).description });
      });
    listWbsTasks(projectId)
      .then((result) => {
        if (current) setTasks(result.data);
      })
      .catch(() => {
        if (current) setTasks([]);
      });
    return () => {
      current = false;
    };
  }, [projectId, reloadToken]);

  const loadDetail = useCallback(
    (expenseId: string) => {
      setDetail({ phase: "loading" });
      getLaborAllocationExpense(projectId, expenseId)
        .then((result) => setDetail({ phase: "ready", data: result.data }))
        .catch((cause: unknown) =>
          setDetail({ phase: "error", message: describeApiError(cause).description }),
        );
    },
    [projectId],
  );

  useEffect(() => {
    if (selectedId === null) {
      setDetail({ phase: "idle" });
      return;
    }
    loadDetail(selectedId);
  }, [selectedId, loadDetail, reloadToken]);

  const current = detail.phase === "ready" ? detail.data : null;
  const selectedRow =
    current?.expense ??
    (expenses.phase === "ready"
      ? expenses.data.find((item) => item.expense_id === selectedId) ?? null
      : null);

  const tasks_ = useMemo(
    () => tasks.filter((task) => task.status !== "completed"),
    [tasks],
  );

  const totals = useMemo(() => {
    const remaining = selectedRow ? toCents(selectedRow.remaining_amount) ?? 0 : 0;
    let sum = 0;
    let problem: string | null = null;
    const seen = new Set<string>();
    for (const line of draft) {
      if (line.taskId === "" && line.amount.trim() === "") continue;
      if (line.taskId === "") {
        problem = "请选择每条分摊对应的 WBS 任务";
        break;
      }
      if (seen.has(line.taskId)) {
        problem = "同一 WBS 任务只能填写一行，请合并金额";
        break;
      }
      seen.add(line.taskId);
      const cents = toCents(line.amount);
      if (cents === null) {
        problem = "分摊金额必须为大于 0 的数字，最多两位小数";
        break;
      }
      if (cents <= 0) {
        problem = "分摊金额必须大于 0.00";
        break;
      }
      sum += cents;
    }
    if (problem === null && sum > remaining) {
      problem = `分摊合计 ${money((sum / 100).toFixed(2))} 超过剩余可分摊金额 ${money(
        selectedRow?.remaining_amount,
      )}`;
    }
    return { sumCents: sum, remainingCents: remaining, problem };
  }, [draft, selectedRow]);

  function selectExpense(row: LaborAllocationExpenseRow) {
    if (pending !== null) return;
    setActionError(null);
    setNotice(null);
    setDraft([{ taskId: "", amount: "", note: "" }]);
    setSelectedId(row.expense_id);
  }

  function updateLine(index: number, patch: Partial<DraftLine>) {
    setDraft((lines) => lines.map((line, i) => (i === index ? { ...line, ...patch } : line)));
  }

  function requestSubmit() {
    if (pending !== null || selectedRow === null || totals.problem !== null) return;
    const lines = draft.filter((line) => line.taskId !== "" || line.amount.trim() !== "");
    if (lines.length === 0) {
      setActionError("请至少填写一条 WBS 任务分摊金额");
      return;
    }
    setActionError(null);
    setNotice(null);
    // 二次确认时一次性生成整批请求 ID：每行独立 UUID，重试时原样复用
    setConfirming({
      expenseId: selectedRow.expense_id,
      expenseCode: selectedRow.expense_code,
      lines: lines.map((line) => ({ ...line, requestId: newRequestId() })),
      results: [],
    });
  }

  /**
   * 逐行提交分摊：每行使用该行独立 request_id，后端按 (支出, 任务, 金额, 说明) 做幂等指纹校验。
   *
   * 重试（payload.results 非空）只提交仍失败的行，并复用其原 request_id；
   * 已成功的行不会再次提交，因此不会重复创建记录。全部行成功才显示完整成功提示。
   */
  async function submit(payload: PendingSubmit) {
    if (!projectId || pending !== null) return;
    setPending(payload);
    setActionError(null);
    setNotice(null);
    const retry = payload.results.length > 0;
    const done = new Map(
      payload.results.filter((item) => item.status === "success").map((item) => [item.requestId, item]),
    );
    const results: BatchLineResult[] = [];
    const failed: string[] = [];
    let succeededNow = 0;
    try {
      for (const line of payload.lines) {
        if (done.has(line.requestId)) continue;
        try {
          const response = await createLaborAllocation(projectId, {
            expense_id: payload.expenseId,
            wbs_task_id: line.taskId,
            amount: line.amount.trim(),
            request_id: line.requestId,
            note: line.note,
          });
          results.push({
            requestId: line.requestId,
            taskId: line.taskId,
            amount: line.amount.trim(),
            status: "success",
            taskCode: response.data.record.wbs_task_code,
            message: "",
          });
          succeededNow += 1;
        } catch (cause) {
          const message = describeApiError(cause).description;
          results.push({
            requestId: line.requestId,
            taskId: line.taskId,
            amount: line.amount.trim(),
            status: "failed",
            taskCode: "",
            message,
          });
          failed.push(`${taskLabel(line.taskId)}：${message}`);
        }
      }
      const all = [...done.values(), ...results];
      const successCodes = all.filter((item) => item.status === "success").map((item) => item.taskCode);
      const total = payload.lines.length;
      setReloadToken((value) => value + 1);
      window.dispatchEvent(
        new CustomEvent("labor-cost-allocations-updated", { detail: { projectId } }),
      );
      if (failed.length === 0) {
        setNotice(
          `已按 ${total} 条记录将人工费成本分摊到 WBS 任务 ${successCodes.join("、")}，` +
            "分摊记录不可修改；WBS 任务人工费实际成本与项目分摊汇总已刷新。" +
            (retry && succeededNow === 0 ? "（本次为幂等重试，未重复创建记录）" : ""),
        );
        setConfirming(null);
        setDraft([{ taskId: "", amount: "", note: "" }]);
      } else {
        // 部分成功：保留批次与已成功行，仅失败行可再次确认重试
        setConfirming({ ...payload, results: all });
        setActionError(
          `${retry ? "重试后仍有" : "批次部分成功："} ${failed.length} 行失败，` +
            `已成功 ${all.length - failed.length}/${total} 行` +
            `（成功任务 ${successCodes.join("、") || "无"}）。失败行：${failed.join("；")}。` +
            "已成功的行不会重复创建，可再次确认仅重试失败行。",
        );
      }
    } finally {
      setPending(null);
    }
  }

  function taskLabel(taskId: string): string {
    const task = tasks.find((item) => item.id === taskId);
    return task ? `${task.code} ${task.name}` : taskId;
  }

  return (
    <section aria-label="人工费 WBS 分摊" className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="text-lg font-semibold">人工费 WBS 分摊</h2>
        <Button
          type="button"
          variant="outline"
          onClick={() => setReloadToken((value) => value + 1)}
        >
          刷新
        </Button>
      </div>
      <p className="text-xs text-muted-foreground">
        只有已确认的人工费科目成本支出可以分摊；金额由你逐条显式填写，系统不按人数、工时或工程量推算，
        也不会自动分配未分摊余额。分摊记录一经生成不可修改。数据仅保存在服务进程内存，重启后丢失。
      </p>

      <DataTable
        rows={expenses.phase === "ready" ? expenses.data : []}
        rowKey={(row) => row.expense_id}
        isLoading={expenses.phase === "loading"}
        error={expenses.phase === "error" ? new Error(expenses.message) : null}
        onRetry={() => setReloadToken((value) => value + 1)}
        emptyTitle="暂无人工费成本支出"
        emptyDescription="请先在成本工作台登记并确认人工费科目支出"
        columns={[
          { key: "expense_code", header: "支出编号" },
          { key: "expense_name", header: "支出名称" },
          { key: "subject_name", header: "科目" },
          {
            key: "expense_amount",
            header: "支出金额",
            align: "right",
            render: (row) => money(row.expense_amount),
          },
          {
            key: "allocated_amount",
            header: "已分摊",
            align: "right",
            render: (row) => money(row.allocated_amount),
          },
          {
            key: "remaining_amount",
            header: "剩余可分摊",
            align: "right",
            render: (row) => money(row.remaining_amount),
          },
          {
            key: "status",
            header: "分摊状态",
            render: (row) => (
              <span className="flex flex-col gap-1">
                <StatusBadge
                  label={LABOR_ALLOCATION_STATUS_LABELS[row.status]}
                  tone={STATUS_TONES[row.status]}
                />
                {row.source_changed ? (
                  <span className="text-xs text-destructive">{row.source_changed_reason}</span>
                ) : row.reason ? (
                  <span className="text-xs text-muted-foreground">{row.reason}</span>
                ) : null}
              </span>
            ),
          },
          {
            key: "wage",
            header: "工资来源",
            render: (row) => row.wage_code ?? "—",
          },
          {
            key: "action",
            header: "操作",
            render: (row) => (
              <Button
                type="button"
                size="sm"
                variant="outline"
                aria-label={`分摊：支出 ${row.expense_code}`}
                disabled={!row.allocatable || pending !== null}
                onClick={() => selectExpense(row)}
              >
                {selectedId === row.expense_id ? "已选择" : "选择分摊"}
              </Button>
            ),
          },
        ]}
      />

      {actionError !== null ? (
        <p role="alert" className="text-destructive">
          分摊失败：{actionError}
          {confirming ? "（可再次确认，使用同一请求编号重试）" : ""}
        </p>
      ) : null}
      {notice !== null ? <p role="status">{notice}</p> : null}

      {selectedRow ? (
        <div className="space-y-3 rounded-lg border p-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="font-semibold">
              分摊明细：{selectedRow.expense_code}（{selectedRow.expense_name}）
            </h3>
            <span className="text-sm text-muted-foreground">
              支出 {money(selectedRow.expense_amount)} · 已分摊{" "}
              {money(selectedRow.allocated_amount)} · 剩余 {money(selectedRow.remaining_amount)}
            </span>
          </div>
          {!selectedRow.allocatable ? (
            <p role="alert" className="text-sm text-destructive">
              {selectedRow.source_changed ? selectedRow.source_changed_reason : selectedRow.reason}
            </p>
          ) : (
            <div className="space-y-2">
              {draft.map((line, index) => (
                <div key={index} className="flex flex-wrap items-center gap-2 text-sm">
                  <select
                    aria-label={`第 ${index + 1} 行 WBS 任务`}
                    className={fieldClass}
                    value={line.taskId}
                    onChange={(event) => updateLine(index, { taskId: event.target.value })}
                  >
                    <option value="">选择 WBS 任务</option>
                    {tasks_.map((task) => (
                      <option key={task.id} value={task.id}>
                        {task.code} {task.name}（{TASK_STATUS_LABELS[task.status] ?? task.status}）
                      </option>
                    ))}
                  </select>
                  <input
                    aria-label={`第 ${index + 1} 行分摊金额`}
                    className={inputClass}
                    inputMode="decimal"
                    placeholder="0.00"
                    value={line.amount}
                    onChange={(event) => updateLine(index, { amount: event.target.value })}
                  />
                  <input
                    aria-label={`第 ${index + 1} 行分摊说明`}
                    className={fieldClass}
                    placeholder="分摊说明"
                    value={line.note}
                    onChange={(event) => updateLine(index, { note: event.target.value })}
                  />
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    aria-label={`删除第 ${index + 1} 行`}
                    disabled={draft.length === 1 || pending !== null}
                    onClick={() => setDraft((lines) => lines.filter((_, i) => i !== index))}
                  >
                    删除
                  </Button>
                </div>
              ))}
              <div className="flex flex-wrap items-center gap-3">
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  disabled={pending !== null}
                  onClick={() =>
                    setDraft((lines) => [...lines, { taskId: "", amount: "", note: "" }])
                  }
                >
                  添加任务行
                </Button>
                <span role="status" className="text-sm">
                  分摊合计 {money((totals.sumCents / 100).toFixed(2))} · 剩余{" "}
                  {money(selectedRow.remaining_amount)}
                </span>
                <Button
                  type="button"
                  aria-label="提交人工费分摊"
                  disabled={pending !== null || totals.problem !== null}
                  onClick={requestSubmit}
                >
                  {pending !== null ? "提交中…" : "提交分摊"}
                </Button>
              </div>
              {totals.problem !== null ? (
                <p role="alert" className="text-sm text-destructive">
                  {totals.problem}
                </p>
              ) : null}
            </div>
          )}

          <div>
            <h4 className="mb-2 text-sm font-semibold">分摊历史</h4>
            <DataTable
              rows={current?.records ?? []}
              rowKey={(row) => row.id}
              isLoading={detail.phase === "loading"}
              emptyTitle="尚无分摊记录"
              emptyDescription="填写任务与金额后提交即可生成分摊记录"
              columns={[
                { key: "created_at", header: "分摊时间" },
                {
                  key: "task",
                  header: "WBS 任务",
                  render: (row) => `${row.wbs_task_code} ${row.wbs_task_name}`,
                },
                {
                  key: "amount",
                  header: "分摊金额",
                  align: "right",
                  render: (row) => money(row.amount),
                },
                { key: "note", header: "说明" },
                {
                  key: "wage",
                  header: "工资来源",
                  render: (row) => row.wage_code ?? "—",
                },
                {
                  key: "source",
                  header: "来源状态",
                  render: (row) =>
                    row.source_changed ? (
                      <StatusBadge label="来源已变更" tone="danger" />
                    ) : (
                      <StatusBadge label="正常" tone="success" />
                    ),
                },
              ]}
            />
          </div>
        </div>
      ) : null}

      <ConfirmDialog
        open={confirming !== null}
        title={
          confirming && confirming.results.length > 0 ? "确认重试失败的分摊行" : "确认提交人工费 WBS 分摊"
        }
        description={confirming ? confirmDescription(confirming, selectedRow) : undefined}
        confirmText={confirming && confirming.results.length > 0 ? "重试失败行" : "生成分摊记录"}
        isConfirming={pending !== null}
        onCancel={() => {
          if (pending !== null) return;
          setConfirming(null);
        }}
        onConfirm={() => {
          if (confirming) void submit(confirming);
        }}
      />
    </section>
  );
}

/** 确认文案：首次提交列出整批；重试只列出仍失败的行，并说明已成功行不会重复创建。 */
function confirmDescription(
  batch: PendingSubmit,
  row: LaborAllocationExpenseRow | null,
): string {
  const done = new Set(
    batch.results.filter((item) => item.status === "success").map((item) => item.requestId),
  );
  const todo = batch.lines.filter((line) => !done.has(line.requestId));
  const cents = todo.reduce((sum, line) => sum + (toCents(line.amount) ?? 0), 0);
  const retry = batch.results.length > 0;
  return (
    `将为支出 ${row?.expense_code ?? batch.expenseCode} 生成 ${todo.length} 条分摊记录，合计 ${money(
      (cents / 100).toFixed(2),
    )} 元。每条记录使用独立请求编号，` +
    (retry
      ? `已成功的 ${done.size} 行不会重复创建，仅重试失败行。`
      : "重试失败行时沿用原请求编号。") +
    `分摊记录生成后不可修改，也不代表付款；剩余 ${money(
      row?.remaining_amount,
    )} 元不会被自动分配。`
  );
}
