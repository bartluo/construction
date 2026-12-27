"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { StatusBadge } from "@/components/ui/status-badge";
import {
  allocateSubcontractExpense,
  describeApiError,
  listSubcontractAllocatableExpenses,
  type ActualCostNode,
  type SubcontractAllocationRow,
} from "@/lib/api-client";

function money(value: string | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  const amount = Number(value);
  if (!Number.isFinite(amount)) return value;
  return amount.toLocaleString("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function newRequestId(): string {
  const cryptoApi = globalThis.crypto;
  if (cryptoApi && typeof cryptoApi.randomUUID === "function") return cryptoApi.randomUUID();
  return `alloc-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

type LoadState =
  | { phase: "idle" }
  | { phase: "loading" }
  | { phase: "ready"; rows: SubcontractAllocationRow[] }
  | { phase: "error"; message: string };

interface SubcontractWbsAllocationPanelProps {
  projectId: string;
  nodes: ActualCostNode[];
}

/**
 * 专业分包费显式 WBS 归集（P1-INTEGRATION-044）。
 *
 * 只有用户显式选择支出与目标 WBS 任务后才提交归集；目标任务列表只包含当前项目节点，
 * 跨项目任务无法选择。归集前展示项目、支出编号、金额与目标 WBS；成功后由父面板刷新
 * 成本树。项目切换时清空旧选择与旧响应；失败保留输入并允许重试；提交中禁用按钮防止
 * 重复归集（同一 request_id 在后端也是幂等的）。
 */
export function SubcontractWbsAllocationPanel({ projectId, nodes }: SubcontractWbsAllocationPanelProps) {
  const [state, setState] = useState<LoadState>({ phase: "idle" });
  const [reloadToken, setReloadToken] = useState(0);
  const [expenseId, setExpenseId] = useState<string | null>(null);
  const [taskId, setTaskId] = useState<string>("");
  const [note, setNote] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [message, setMessage] = useState<{ tone: "success" | "danger"; text: string } | null>(
    null,
  );
  const requestRef = useRef<{ key: string; id: string } | null>(null);

  useEffect(() => {
    setState({ phase: "idle" });
    setExpenseId(null);
    setTaskId("");
    setNote("");
    setMessage(null);
    setSubmitting(false);
    requestRef.current = null;
  }, [projectId]);

  useEffect(() => {
    if (!projectId) return;
    let current = true;
    setState({ phase: "loading" });
    listSubcontractAllocatableExpenses(projectId)
      .then((result) => {
        if (current) setState({ phase: "ready", rows: result.data });
      })
      .catch((cause: unknown) => {
        if (current) setState({ phase: "error", message: describeApiError(cause).description });
      });
    return () => {
      current = false;
    };
  }, [projectId, reloadToken]);

  const rows = state.phase === "ready" ? state.rows : [];
  const selected = rows.find((row) => row.expense_id === expenseId) ?? null;
  const target = nodes.find((node) => node.wbs_task_id === taskId) ?? null;
  const canSubmit = selected !== null && target !== null && !submitting;

  const submit = useCallback(async () => {
    if (selected === null || target === null) return;
    setSubmitting(true);
    setMessage(null);
    // 同一份输入复用同一 request_id：网络重试不会重复归集
    const key = `${selected.expense_id}|${target.wbs_task_id}|${note}`;
    if (requestRef.current?.key !== key) requestRef.current = { key, id: newRequestId() };
    try {
      const result = await allocateSubcontractExpense(projectId, {
        expense_id: selected.expense_id,
        wbs_task_id: target.wbs_task_id,
        request_id: requestRef.current.id,
        note,
      });
      setMessage({
        tone: "success",
        text: result.data.idempotent_replay
          ? `${selected.expense_code} 已归集到 ${target.wbs_task_code}（重复提交按幂等处理，未重复归集）`
          : `${selected.expense_code} 已归集到 ${target.wbs_task_code}`,
      });
      requestRef.current = null;
      setNote("");
      setReloadToken((value) => value + 1);
      window.dispatchEvent(
        new CustomEvent("subcontract-wbs-allocations-updated", { detail: { projectId } }),
      );
    } catch (cause: unknown) {
      // 失败保留输入，同一 request_id 可直接重试
      setMessage({ tone: "danger", text: describeApiError(cause).description });
    } finally {
      setSubmitting(false);
    }
  }, [note, projectId, selected, target]);

  return (
    <section aria-label="专业分包费 WBS 归集" className="space-y-2 rounded-lg border p-3">
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="text-sm font-semibold">专业分包费 WBS 归集</h3>
        <Button
          type="button"
          variant="outline"
          aria-label="刷新专业分包费归集"
          onClick={() => setReloadToken((value) => value + 1)}
        >
          刷新
        </Button>
        <span className="text-xs text-muted-foreground">
          WBS 归属必须由用户显式选择，系统不推断、不自动分摊
        </span>
      </div>
      {state.phase === "error" ? (
        <p role="alert" className="text-xs text-red-600">
          {state.message}
        </p>
      ) : null}
      {state.phase === "ready" && rows.length === 0 ? (
        <p className="text-xs text-muted-foreground">
          本项目暂无专业分包费成本支出（成本模块科目类型为专业分包费的支出）。
        </p>
      ) : null}
      {rows.length > 0 ? (
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b text-left">
                <th scope="col">选择</th>
                <th scope="col">支出编号</th>
                <th scope="col">支出名称</th>
                <th scope="col">业务日期</th>
                <th scope="col" className="text-right">金额</th>
                <th scope="col">支出状态</th>
                <th scope="col">WBS 归集</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr
                  key={row.expense_id}
                  role="row"
                  aria-label={`归集支出-${row.expense_id}`}
                  className="border-b align-top"
                >
                  <td>
                    <input
                      type="radio"
                      name="subcontract-allocation-expense"
                      aria-label={`选择支出 ${row.expense_code}`}
                      checked={expenseId === row.expense_id}
                      onChange={() => {
                        setExpenseId(row.expense_id);
                        setTaskId(row.wbs_task_id ?? "");
                        setMessage(null);
                      }}
                    />
                  </td>
                  <td>{row.expense_code}</td>
                  <td>{row.expense_name}</td>
                  <td>{row.spent_on}</td>
                  <td className="text-right font-medium">{money(row.amount)}</td>
                  <td>{row.expense_status}</td>
                  <td>
                    {row.wbs_allocated ? (
                      <span className="flex flex-col gap-1">
                        <StatusBadge
                          label={row.status_label}
                          tone={row.status === "allocated" ? "success" : "warning"}
                        />
                        <span>
                          {row.wbs_task_code} {row.wbs_task_name}
                        </span>
                      </span>
                    ) : (
                      <StatusBadge label="待归集WBS" tone="warning" />
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
      {selected !== null ? (
        <div aria-label="WBS 归集确认" className="space-y-2 rounded border p-2 text-xs">
          <div className="font-medium">归集确认</div>
          <div aria-label="归集预览" className="grid gap-1 sm:grid-cols-2">
            <span>项目：{projectId}</span>
            <span>支出编号：{selected.expense_code}</span>
            <span>支出名称：{selected.expense_name}</span>
            <span>金额：{money(selected.amount)}</span>
            <span>目标 WBS：{target ? `${target.wbs_task_code} ${target.wbs_task_name}` : "未选择"}</span>
            <span>
              操作：
              {selected.wbs_allocated ? `更换归集（原 ${selected.wbs_task_code}）` : "首次归集"}
            </span>
          </div>
          <label className="flex flex-col gap-1">
            <span>目标 WBS 任务（仅限本项目任务）</span>
            <select
              aria-label="目标 WBS 任务"
              className="rounded border px-2 py-1"
              value={taskId}
              onChange={(event) => {
                setTaskId(event.target.value);
                setMessage(null);
              }}
            >
              <option value="">请选择 WBS 任务</option>
              {nodes.map((node) => (
                <option key={node.wbs_task_id} value={node.wbs_task_id}>
                  {`${"　".repeat(Math.max(node.level - 1, 0))}${node.wbs_task_code} ${node.wbs_task_name}`}
                </option>
              ))}
            </select>
          </label>
          <label className="flex flex-col gap-1">
            <span>归集说明（可选）</span>
            <input
              aria-label="归集说明"
              className="rounded border px-2 py-1"
              maxLength={500}
              value={note}
              onChange={(event) => {
                setNote(event.target.value);
                setMessage(null);
              }}
            />
          </label>
          <div className="flex flex-wrap items-center gap-2">
            <Button type="button" disabled={!canSubmit} onClick={() => void submit()}>
              {submitting ? "提交中…" : selected.wbs_allocated ? "确认更换 WBS 归集" : "确认归集"}
            </Button>
            <Button
              type="button"
              variant="outline"
              onClick={() => {
                setExpenseId(null);
                setTaskId("");
                setNote("");
                setMessage(null);
              }}
            >
              取消
            </Button>
            {target === null ? (
              <span className="text-muted-foreground">请选择本项目 WBS 任务后再提交</span>
            ) : null}
          </div>
        </div>
      ) : null}
      {message !== null ? (
        <p
          role={message.tone === "danger" ? "alert" : "status"}
          aria-label="归集结果"
          className={message.tone === "danger" ? "text-xs text-red-600" : "text-xs text-emerald-700"}
        >
          {message.text}
        </p>
      ) : null}
    </section>
  );
}
