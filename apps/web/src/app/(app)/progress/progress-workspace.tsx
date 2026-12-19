"use client";

import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { DataTable } from "@/components/ui/data-table";
import { PageHeader } from "@/components/ui/page-header";
import { StatusBadge, type StatusTone } from "@/components/ui/status-badge";
import {
  TASK_STATUS_LABELS,
  createWbsTask,
  deleteWbsTask,
  describeApiError,
  getProject,
  getProjectProgress,
  listProgressHistory,
  listProjects,
  listWbsTasks,
  moveWbsTask,
  recordTaskProgress,
  updateWbsTask,
  type ProgressRecord,
  type ProgressUpdateInput,
  type Project,
  type ProjectProgress,
  type TaskStatus,
  type WbsTask,
  type WbsTaskInput,
} from "@/lib/api-client";
import { listSiteLogs, type SiteLog } from "@/lib/site-log-api";
import {
  listChangeRecords,
  listVisitRecords,
  type ChangeRecord,
  type VisitRecord,
} from "@/lib/change-api";

const fieldClass = "rounded border bg-background px-3 py-2 text-sm";
const STATUS_TONES: Record<TaskStatus, StatusTone> = {
  not_started: "neutral",
  in_progress: "info",
  paused: "warning",
  completed: "success",
};
const statusOptions = (Object.keys(TASK_STATUS_LABELS) as TaskStatus[]).map((value) => ({
  value,
  label: TASK_STATUS_LABELS[value],
}));

const blankTask: WbsTaskInput = {
  code: "",
  name: "",
  parent_id: null,
  planned_start: null,
  planned_end: null,
  actual_start: null,
  actual_end: null,
  planned_percent: 0,
  actual_percent: 0,
  status: "not_started",
  owner: "",
  note: "",
};

function taskToInput(task: WbsTask): WbsTaskInput {
  return {
    code: task.code,
    name: task.name,
    parent_id: task.parent_id,
    planned_start: task.planned_start,
    planned_end: task.planned_end,
    actual_start: task.actual_start,
    actual_end: task.actual_end,
    planned_percent: task.planned_percent,
    actual_percent: task.actual_percent,
    status: task.status,
    owner: task.owner,
    note: task.note,
  };
}

interface TreeRow {
  task: WbsTask;
  depth: number;
}

/** 按 parent_id 把扁平任务列表展开成树，保持后端给出的层级与排序。 */
export function buildTreeRows(tasks: readonly WbsTask[]): TreeRow[] {
  const byParent = new Map<string | null, WbsTask[]>();
  for (const task of tasks) {
    const list = byParent.get(task.parent_id) ?? [];
    list.push(task);
    byParent.set(task.parent_id, list);
  }
  const rows: TreeRow[] = [];
  const walk = (parentId: string | null, depth: number) => {
    for (const task of (byParent.get(parentId) ?? []).slice().sort((a, b) => a.order_index - b.order_index)) {
      rows.push({ task, depth });
      walk(task.id, depth + 1);
    }
  };
  walk(null, 0);
  // 父任务被删除或数据异常时，孤立节点仍按原顺序展示，避免数据被静默隐藏
  const placed = new Set(rows.map((row) => row.task.id));
  for (const task of tasks) {
    if (!placed.has(task.id)) rows.push({ task, depth: 0 });
  }
  return rows;
}

function StatCard({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="rounded-lg border p-3">
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className="text-xl font-semibold">{value}</div>
      {hint ? <div className="text-xs text-muted-foreground">{hint}</div> : null}
    </div>
  );
}

export function ProgressWorkspace() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectsError, setProjectsError] = useState<unknown>(null);
  const [projectsLoading, setProjectsLoading] = useState(true);
  const [projectRefresh, setProjectRefresh] = useState(0);
  const [projectId, setProjectId] = useState("");
  const [project, setProject] = useState<Project | null>(null);

  const [tasks, setTasks] = useState<WbsTask[]>([]);
  const [tasksLoading, setTasksLoading] = useState(false);
  const [tasksError, setTasksError] = useState<unknown>(null);
  const [taskRefresh, setTaskRefresh] = useState(0);

  const [progress, setProgress] = useState<ProjectProgress | null>(null);
  const [progressError, setProgressError] = useState<unknown>(null);
  const [progressRefresh, setProgressRefresh] = useState(0);

  const [history, setHistory] = useState<ProgressRecord[]>([]);
  const [historyError, setHistoryError] = useState<unknown>(null);
  const [historyRefresh, setHistoryRefresh] = useState(0);

  const [siteLogs, setSiteLogs] = useState<SiteLog[]>([]);
  const [changeRecords, setChangeRecords] = useState<ChangeRecord[]>([]);
  const [visitRecords, setVisitRecords] = useState<VisitRecord[]>([]);
  const [progressTask, setProgressTask] = useState<WbsTask | null>(null);
  const [progressForm, setProgressForm] = useState<ProgressUpdateInput>({});
  const [selectedLogIds, setSelectedLogIds] = useState<string[]>([]);
  const [selectedChangeIds, setSelectedChangeIds] = useState<string[]>([]);
  const [selectedVisitIds, setSelectedVisitIds] = useState<string[]>([]);

  const [editing, setEditing] = useState<{ taskId: string | null; parentId: string | null } | null>(null);
  const [form, setForm] = useState<WbsTaskInput>(blankTask);
  const [pendingDelete, setPendingDelete] = useState<WbsTask | null>(null);
  const [saving, setSaving] = useState(false);
  const [actionError, setActionError] = useState<unknown>(null);

  useEffect(() => {
    let current = true;
    setProjectsLoading(true);
    setProjectsError(null);
    listProjects({ page: 1, limit: 100 })
      .then((result) => {
        if (!current) return;
        setProjects(result.data);
        setProjectId((value) => value || result.data[0]?.id || "");
      })
      .catch((cause: unknown) => {
        if (current) setProjectsError(cause);
      })
      .finally(() => {
        if (current) setProjectsLoading(false);
      });
    return () => {
      current = false;
    };
  }, [projectRefresh]);

  useEffect(() => {
    if (!projectId) {
      setTasks([]);
      setProgress(null);
      setProject(null);
      return;
    }
    let current = true;
    setProject(null);
    getProject(projectId).then((result) => { if (current) setProject(result.data); }).catch(() => undefined);
    setTasksLoading(true);
    setTasksError(null);
    listWbsTasks(projectId)
      .then((result) => { if (current) setTasks(result.data); })
      .catch((cause: unknown) => { if (current) setTasksError(cause); })
      .finally(() => { if (current) setTasksLoading(false); });
    setProgressError(null);
    getProjectProgress(projectId)
      .then((result) => { if (current) setProgress(result.data); })
      .catch((cause: unknown) => { if (current) setProgressError(cause); });
    return () => { current = false; };
  }, [projectId, taskRefresh, progressRefresh]);

  useEffect(() => {
    if (!projectId) {
      setHistory([]);
      return;
    }
    let current = true;
    setHistoryError(null);
    listProgressHistory(projectId)
      .then((result) => { if (current) setHistory(result.data); })
      .catch((cause: unknown) => { if (current) setHistoryError(cause); });
    return () => { current = false; };
  }, [projectId, historyRefresh]);

  useEffect(() => {
    if (!projectId) {
      setSiteLogs([]);
      return;
    }
    let current = true;
    listSiteLogs(projectId, { limit: 200 })
      .then((result) => { if (current) setSiteLogs(result.data.items); })
      .catch(() => { if (current) setSiteLogs([]); });
    return () => { current = false; };
  }, [projectId, taskRefresh]);

  useEffect(() => {
    if (!projectId) {
      setChangeRecords([]);
      setVisitRecords([]);
      return;
    }
    let current = true;
    // 仅加载当前项目的工程变更与现场签证记录
    listChangeRecords(projectId, { limit: 200 })
      .then((result) => { if (current) setChangeRecords(result.data); })
      .catch(() => { if (current) setChangeRecords([]); });
    listVisitRecords(projectId, { limit: 200 })
      .then((result) => { if (current) setVisitRecords(result.data); })
      .catch(() => { if (current) setVisitRecords([]); });
    return () => { current = false; };
  }, [projectId, taskRefresh]);

  const rows = useMemo(() => buildTreeRows(tasks), [tasks]);
  const effectiveByTask = useMemo(() => {
    const map = new Map<string, number>();
    for (const entry of progress?.tasks ?? []) map.set(entry.task_id, entry.effective_percent);
    return map;
  }, [progress]);
  const laggingIds = useMemo(
    () => new Set((progress?.lagging_tasks ?? []).map((entry) => entry.task_id)),
    [progress],
  );

  const reloadAll = useCallback(() => {
    setTaskRefresh((value) => value + 1);
    setHistoryRefresh((value) => value + 1);
  }, []);

  async function run(action: () => Promise<unknown>) {
    setSaving(true);
    setActionError(null);
    try {
      await action();
      reloadAll();
    } catch (cause) {
      setActionError(cause);
    } finally {
      setSaving(false);
    }
  }

  function startCreate(parentId: string | null) {
    const parent = parentId ? tasks.find((task) => task.id === parentId) : undefined;
    setForm({ ...blankTask, parent_id: parentId, code: parent ? `${parent.code}.` : "" });
    setEditing({ taskId: null, parentId });
    setActionError(null);
  }

  function startEdit(task: WbsTask) {
    setForm(taskToInput(task));
    setEditing({ taskId: task.id, parentId: task.parent_id });
    setActionError(null);
  }

  function saveTask(event: FormEvent) {
    event.preventDefault();
    if (!projectId || !editing) return;
    void run(async () => {
      if (editing.taskId) {
        await updateWbsTask(projectId, editing.taskId, form);
      } else {
        await createWbsTask(projectId, { ...form, parent_id: editing.parentId });
      }
      setEditing(null);
    });
  }

  async function updateProgress(task: WbsTask, input: ProgressUpdateInput) {
    if (!projectId) return;
    await run(() => recordTaskProgress(projectId, task.id, input));
  }

  function startProgress(task: WbsTask) {
    setProgressTask(task);
    setProgressForm({
      actual_percent: task.actual_percent,
      status: task.status,
      note: "",
    });
    setSelectedLogIds([]);
    setSelectedChangeIds([]);
    setSelectedVisitIds([]);
    setActionError(null);
  }

  function toggleLog(logId: string) {
    setSelectedLogIds((ids) =>
      ids.includes(logId) ? ids.filter((id) => id !== logId) : [...ids, logId],
    );
  }

  function toggleChange(changeId: string) {
    setSelectedChangeIds((ids) =>
      ids.includes(changeId) ? ids.filter((id) => id !== changeId) : [...ids, changeId],
    );
  }

  function toggleVisit(visitId: string) {
    setSelectedVisitIds((ids) =>
      ids.includes(visitId) ? ids.filter((id) => id !== visitId) : [...ids, visitId],
    );
  }

  function submitProgress(event: FormEvent) {
    event.preventDefault();
    if (!projectId || !progressTask) return;
    void run(async () => {
      await recordTaskProgress(projectId, progressTask.id, {
        ...progressForm,
        site_log_ids: selectedLogIds,
        change_record_ids: selectedChangeIds,
        visit_record_ids: selectedVisitIds,
      });
      setProgressTask(null);
    });
  }

  return (
    <div className="space-y-5">
      <PageHeader title="施工进度" description="WBS 任务分解、计划与实际进度维护、项目进度汇总" />
      <div role="note" className="rounded border border-amber-500 bg-amber-50 p-4 text-sm text-amber-950">
        <strong>演示界面 · 临时数据</strong>：WBS 与进度数据仅保存在服务进程内存中，服务重启后丢失。本页面没有真实身份认证或授权，所有结果以 API 实际响应为准。
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <label className="text-sm">
          选择项目
          <select
            aria-label="选择项目"
            className={`${fieldClass} ml-2`}
            value={projectId}
            disabled={projectsLoading || projectsError !== null}
            onChange={(event) => { setProjectId(event.target.value); setEditing(null); setActionError(null); }}
          >
            <option value="">请选择项目</option>
            {projects.map((item) => (
              <option key={item.id} value={item.id}>{item.name}（{item.code}）</option>
            ))}
          </select>
        </label>
        <Button type="button" variant="outline" onClick={() => setProjectRefresh((value) => value + 1)}>刷新项目</Button>
        {project ? <span className="text-sm text-muted-foreground">当前项目：{project.name}</span> : null}
      </div>
      {projectsLoading ? <p role="status">正在加载项目列表…</p> : null}
      {projectsError !== null ? (
        <p role="alert" className="text-destructive">
          项目列表加载失败：{describeApiError(projectsError).description}{" "}
          <Button type="button" onClick={() => setProjectRefresh((value) => value + 1)}>重试</Button>
        </p>
      ) : null}
      {!projectsLoading && projectsError === null && projects.length === 0 ? (
        <p className="text-sm text-muted-foreground">暂无项目，请先在项目管理中创建项目。</p>
      ) : null}

      {projectId ? (
        <>
          <section aria-label="项目进度统计" className="space-y-3">
            <h2 className="text-lg font-semibold">项目整体进度</h2>
            {progressError !== null ? (
              <p role="alert" className="text-destructive">
                进度汇总加载失败：{describeApiError(progressError).description}{" "}
                <Button type="button" onClick={() => setProgressRefresh((value) => value + 1)}>重试</Button>
              </p>
            ) : null}
            {progress ? (
              <>
                <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-5">
                  <StatCard label="任务总数" value={String(progress.total)} />
                  <StatCard label="未开始 / 进行中" value={`${progress.not_started} / ${progress.in_progress}`} />
                  <StatCard label="已暂停 / 已完成" value={`${progress.paused} / ${progress.completed}`} />
                  <StatCard label="实际进度" value={`${progress.actual_percent}%`} hint={`计划 ${progress.planned_percent}%`} />
                  <StatCard
                    label="进度偏差"
                    value={`${progress.variance > 0 ? "+" : ""}${progress.variance}%`}
                    hint={progress.variance < 0 ? "落后于计划" : "不落后于计划"}
                  />
                </div>
                <p className="text-xs text-muted-foreground">统计口径（截至 {progress.as_of}）：{progress.rule}</p>
                <div>
                  <h3 className="font-semibold">滞后任务（{progress.lagging_count}）</h3>
                  {progress.lagging_count === 0 ? (
                    <p className="text-sm text-muted-foreground">当前没有进度滞后任务。</p>
                  ) : (
                    <ul className="list-disc pl-6 text-sm">
                      {progress.lagging_tasks.map((entry) => (
                        <li key={entry.task_id}>
                          {entry.code} {entry.name}：实际 {entry.effective_percent}% / 计划 {entry.planned_percent}%（偏差 {entry.variance}%）
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </>
            ) : progressError === null ? <p role="status">正在计算项目进度…</p> : null}
          </section>

          <section aria-label="WBS 任务" className="space-y-3">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-lg font-semibold">WBS 任务分解</h2>
              <Button type="button" onClick={() => startCreate(null)}>新建任务</Button>
              <Button type="button" variant="outline" onClick={() => setTaskRefresh((value) => value + 1)}>刷新任务</Button>
            </div>
            {actionError !== null ? (
              <p role="alert" className="text-destructive">操作失败：{describeApiError(actionError).description}</p>
            ) : null}
            <DataTable
              rows={rows}
              rowKey={(row) => row.task.id}
              isLoading={tasksLoading}
              error={tasksError}
              onRetry={() => setTaskRefresh((value) => value + 1)}
              emptyTitle="暂无 WBS 任务"
              emptyDescription="点击“新建任务”建立第一级施工任务"
              columns={[
                {
                  key: "name",
                  header: "任务",
                  render: ({ task, depth }) => (
                    <div style={{ paddingLeft: `${depth * 20}px` }}>
                      <span className="font-mono text-xs text-muted-foreground">{task.code}</span>{" "}
                      <span className="font-medium">{task.name}</span>
                      {laggingIds.has(task.id) ? <StatusBadge label="滞后" tone="danger" className="ml-2" /> : null}
                    </div>
                  ),
                },
                {
                  key: "status",
                  header: "状态",
                  render: ({ task }) => (
                    <select
                      aria-label={`${task.name}状态`}
                      className={fieldClass}
                      value={task.status}
                      disabled={saving}
                      onChange={(event) => void updateProgress(task, { status: event.target.value as TaskStatus })}
                    >
                      {statusOptions.map((option) => (
                        <option key={option.value} value={option.value}>{option.label}</option>
                      ))}
                    </select>
                  ),
                },
                {
                  key: "plan",
                  header: "计划起止",
                  render: ({ task }) => `${task.planned_start ?? "未设置"} — ${task.planned_end ?? "未设置"}`,
                },
                {
                  key: "actual",
                  header: "实际起止",
                  render: ({ task }) => `${task.actual_start ?? "未开始"} — ${task.actual_end ?? "未结束"}`,
                },
                {
                  key: "percent",
                  header: "实际进度",
                  render: ({ task }) => {
                    const isParent = tasks.some((item) => item.parent_id === task.id);
                    return (
                      <span className="flex items-center gap-2">
                        <input
                          aria-label={`${task.name}实际完成百分比`}
                          type="number"
                          min={0}
                          max={100}
                          className={`${fieldClass} w-20`}
                          defaultValue={task.actual_percent}
                          disabled={saving}
                          onBlur={(event) => {
                            const value = Number(event.target.value);
                            if (value !== task.actual_percent) void updateProgress(task, { actual_percent: value });
                          }}
                        />
                        %
                        {isParent ? (
                          <span className="text-xs text-muted-foreground">汇总 {effectiveByTask.get(task.id) ?? "-"}%</span>
                        ) : null}
                      </span>
                    );
                  },
                },
                {
                  key: "evidence",
                  header: "现场日志证据",
                  render: ({ task }) => {
                    if (task.site_logs.length === 0) return <span className="text-xs text-muted-foreground">无现场日志</span>;
                    return (
                      <ul className="space-y-1 text-xs">
                        {task.site_logs.map((log) => (
                          <li key={log.id} className="rounded border px-2 py-1">
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="font-mono">{log.log_no}</span>
                              <span>{log.log_date ?? "—"}</span>
                              <span>{log.construction_location || "—"}</span>
                              <StatusBadge label={log.status} tone="neutral" />
                            </div>
                            <div className="text-muted-foreground">{log.title}</div>
                          </li>
                        ))}
                      </ul>
                    );
                  },
                },
                {
                  key: "material_usages",
                  header: "物料使用记录",
                  render: ({ task }) => {
                    if (task.material_usages.length === 0) {
                      return <span className="text-xs text-muted-foreground">暂无物料使用记录</span>;
                    }
                    return (
                      <ul className="space-y-1 text-xs">
                        {task.material_usages.map((usage) => (
                          <li key={usage.id} className="rounded border px-2 py-1">
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="font-medium">{usage.material_name}</span>
                              <span>{usage.specification || "—"}</span>
                              <span>{usage.used_quantity ?? "—"} {usage.unit}</span>
                            </div>
                            <div className="text-muted-foreground">
                              部位：{usage.usage_location || "—"}；来源日志：{usage.log_no}（{usage.log_date ?? "—"}）
                            </div>
                          </li>
                        ))}
                      </ul>
                    );
                  },
                },
                {
                  key: "action",
                  header: "操作",
                  render: ({ task }) => (
                    <span className="flex flex-wrap gap-1">
                      <Button type="button" size="sm" variant="outline" disabled={saving} onClick={() => startCreate(task.id)}>加子任务</Button>
                      <Button type="button" size="sm" variant="outline" disabled={saving} onClick={() => startProgress(task)}>填报进度</Button>
                      <Button type="button" size="sm" variant="outline" disabled={saving} onClick={() => startEdit(task)}>编辑</Button>
                      <Button type="button" size="sm" variant="outline" disabled={saving} onClick={() => void run(() => moveWbsTask(projectId, task.id, Math.max(0, task.order_index - 1)))}>上移</Button>
                      <Button type="button" size="sm" variant="outline" disabled={saving} onClick={() => void run(() => moveWbsTask(projectId, task.id, task.order_index + 1))}>下移</Button>
                      <Button type="button" size="sm" variant="outline" disabled={saving} onClick={() => setPendingDelete(task)}>删除</Button>
                    </span>
                  ),
                },
              ]}
            />

            {editing ? (
              <form onSubmit={saveTask} className="grid max-w-2xl gap-3 rounded border p-4" aria-label="任务表单">
                <h3 className="text-lg font-semibold">{editing.taskId ? "编辑任务" : editing.parentId ? "新建子任务" : "新建任务"}</h3>
                <label>任务编号<input required className={`${fieldClass} ml-2`} value={form.code} onChange={(event) => setForm({ ...form, code: event.target.value })} /></label>
                <label>任务名称<input required className={`${fieldClass} ml-2`} value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} /></label>
                <label>负责人<input aria-label="负责人" className={`${fieldClass} ml-2`} value={form.owner} onChange={(event) => setForm({ ...form, owner: event.target.value })} /></label>
                <label>计划开始<input aria-label="计划开始" type="date" className={`${fieldClass} ml-2`} value={form.planned_start ?? ""} onChange={(event) => setForm({ ...form, planned_start: event.target.value || null })} /></label>
                <label>计划结束<input aria-label="计划结束" type="date" className={`${fieldClass} ml-2`} value={form.planned_end ?? ""} onChange={(event) => setForm({ ...form, planned_end: event.target.value || null })} /></label>
                <label>实际开始<input aria-label="实际开始" type="date" className={`${fieldClass} ml-2`} value={form.actual_start ?? ""} onChange={(event) => setForm({ ...form, actual_start: event.target.value || null })} /></label>
                <label>实际结束<input aria-label="实际结束" type="date" className={`${fieldClass} ml-2`} value={form.actual_end ?? ""} onChange={(event) => setForm({ ...form, actual_end: event.target.value || null })} /></label>
                <label>计划完成百分比<input aria-label="计划完成百分比" type="number" min={0} max={100} className={`${fieldClass} ml-2`} value={form.planned_percent} onChange={(event) => setForm({ ...form, planned_percent: Number(event.target.value) })} /></label>
                <label>实际完成百分比<input aria-label="实际完成百分比" type="number" min={0} max={100} className={`${fieldClass} ml-2`} value={form.actual_percent} onChange={(event) => setForm({ ...form, actual_percent: Number(event.target.value) })} /></label>
                <label>任务状态<select aria-label="任务状态" className={`${fieldClass} ml-2`} value={form.status} onChange={(event) => setForm({ ...form, status: event.target.value as TaskStatus })}>{statusOptions.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}</select></label>
                <label>备注<textarea aria-label="备注" className={`${fieldClass} ml-2`} value={form.note} onChange={(event) => setForm({ ...form, note: event.target.value })} /></label>
                <div className="flex gap-2">
                  <Button type="submit" disabled={saving}>保存任务</Button>
                  <Button type="button" variant="outline" onClick={() => setEditing(null)}>取消</Button>
                </div>
              </form>
            ) : null}

            {progressTask ? (
              <form onSubmit={submitProgress} className="grid max-w-2xl gap-3 rounded border p-4" aria-label="进度填报表单">
                <h3 className="text-lg font-semibold">填报进度 — {progressTask.code} {progressTask.name}</h3>
                <label>实际完成百分比
                  <input aria-label="实际完成百分比" type="number" min={0} max={100} className={`${fieldClass} ml-2`}
                    value={progressForm.actual_percent ?? 0}
                    onChange={(event) => setProgressForm({ ...progressForm, actual_percent: Number(event.target.value) })} />
                </label>
                <label>任务状态
                  <select aria-label="任务状态" className={`${fieldClass} ml-2`} value={progressForm.status ?? "not_started"}
                    onChange={(event) => setProgressForm({ ...progressForm, status: event.target.value as TaskStatus })}>
                    {statusOptions.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}
                  </select>
                </label>
                <label>进度说明
                  <textarea aria-label="进度说明" className={`${fieldClass} ml-2`} value={progressForm.note ?? ""}
                    onChange={(event) => setProgressForm({ ...progressForm, note: event.target.value })} />
                </label>
                <fieldset className="rounded border p-3">
                  <legend className="text-sm">关联施工日志证据（可选，仅作追溯，不改变进度）</legend>
                  {siteLogs.length === 0 ? (
                    <p className="text-sm text-muted-foreground">本项目暂无施工日志，可先在施工日志工作台创建。</p>
                  ) : (
                    <ul className="grid gap-1 text-sm sm:grid-cols-2">
                      {siteLogs.map((log) => (
                        <li key={log.id}>
                          <label className="flex items-start gap-2">
                            <input type="checkbox" checked={selectedLogIds.includes(log.id)} onChange={() => toggleLog(log.id)} />
                            <span>
                              <span className="font-mono">{log.log_no}</span>{" "}
                              <span className="text-muted-foreground">{log.log_date ?? "—"} {log.construction_location || ""}</span>
                              <span className="block text-muted-foreground">{log.title}</span>
                            </span>
                          </label>
                        </li>
                      ))}
                    </ul>
                  )}
                </fieldset>
                <fieldset className="rounded border p-3">
                  <legend className="text-sm">关联工程变更 / 现场签证（可选，证据追溯，不代表已批准或已实施）</legend>
                  {changeRecords.length === 0 && visitRecords.length === 0 ? (
                    <p className="text-sm text-muted-foreground">本项目暂无工程变更或现场签证记录。</p>
                  ) : (
                    <div className="space-y-3 text-sm">
                      {changeRecords.length > 0 ? (
                        <div>
                          <div className="mb-1 text-xs text-muted-foreground">工程变更</div>
                          <ul className="grid gap-1 sm:grid-cols-2">
                            {changeRecords.map((record) => (
                              <li key={record.id}>
                                <label className="flex items-start gap-2">
                                  <input type="checkbox" checked={selectedChangeIds.includes(record.id)} onChange={() => toggleChange(record.id)} />
                                  <span>
                                    <span className="font-mono">{record.code}</span>{" "}
                                    <StatusBadge label={record.status} tone="neutral" className="ml-1" />
                                    <span className="block text-muted-foreground">{record.title}</span>
                                    <span className="block text-xs text-muted-foreground">类型：{record.change_type}</span>
                                  </span>
                                </label>
                              </li>
                            ))}
                          </ul>
                        </div>
                      ) : null}
                      {visitRecords.length > 0 ? (
                        <div>
                          <div className="mb-1 text-xs text-muted-foreground">现场签证</div>
                          <ul className="grid gap-1 sm:grid-cols-2">
                            {visitRecords.map((record) => (
                              <li key={record.id}>
                                <label className="flex items-start gap-2">
                                  <input type="checkbox" checked={selectedVisitIds.includes(record.id)} onChange={() => toggleVisit(record.id)} />
                                  <span>
                                    <span className="font-mono">{record.code}</span>{" "}
                                    <StatusBadge label={record.status} tone="neutral" className="ml-1" />
                                    <span className="block text-muted-foreground">{record.event_description}</span>
                                    <span className="block text-xs text-muted-foreground">类型：{record.event_type}</span>
                                  </span>
                                </label>
                              </li>
                            ))}
                          </ul>
                        </div>
                      ) : null}
                    </div>
                  )}
                </fieldset>
                <div className="flex gap-2">
                  <Button type="submit" disabled={saving}>保存进度</Button>
                  <Button type="button" variant="outline" disabled={saving} onClick={() => setProgressTask(null)}>取消</Button>
                </div>
              </form>
            ) : null}
          </section>

          <section aria-label="进度调整历史" className="space-y-3">
            <div className="flex items-center gap-2">
              <h2 className="text-lg font-semibold">进度调整历史</h2>
              <Button type="button" variant="outline" onClick={() => setHistoryRefresh((value) => value + 1)}>刷新历史</Button>
            </div>
            <DataTable
              rows={history}
              rowKey={(row) => row.id}
              error={historyError}
              onRetry={() => setHistoryRefresh((value) => value + 1)}
              emptyTitle="暂无进度调整记录"
              columns={[
                { key: "changed_at", header: "调整时间", render: (row) => new Date(row.changed_at).toLocaleString("zh-CN") },
                { key: "task_code", header: "任务编号" },
                { key: "percent", header: "进度变化", render: (row) => `${row.before_percent}% → ${row.after_percent}%` },
                { key: "status", header: "状态变化", render: (row) => `${TASK_STATUS_LABELS[row.before_status] ?? row.before_status} → ${TASK_STATUS_LABELS[row.after_status] ?? row.after_status}` },
                { key: "dates", header: "实际起止变化", render: (row) => `${row.before_actual_start ?? "-"} → ${row.after_actual_start ?? "-"}；${row.before_actual_end ?? "-"} → ${row.after_actual_end ?? "-"}` },
                { key: "evidence", header: "关联日志证据", render: (row) => {
                  if (row.site_logs.length === 0) return <span className="text-xs text-muted-foreground">无关联日志</span>;
                  return (
                    <ul className="space-y-1 text-xs">
                      {row.site_logs.map((log) => (
                        <li key={log.id} className="rounded border px-2 py-1">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-mono">{log.log_no}</span>
                            <span>{log.log_date ?? "—"}</span>
                            <span>{log.construction_location || "—"}</span>
                            <StatusBadge label={log.status} tone="neutral" />
                          </div>
                          <div className="text-muted-foreground">{log.title}</div>
                        </li>
                      ))}
                    </ul>
                  );
                } },
                { key: "change_evidence", header: "工程变更证据", render: (row) => {
                  if (row.change_records.length === 0 && row.visit_records.length === 0) {
                    return <span className="text-xs text-muted-foreground">无关联变更</span>;
                  }
                  return (
                    <ul className="space-y-1 text-xs">
                      {row.change_records.map((change) => (
                        <li key={change.id} className="rounded border px-2 py-1">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-mono">{change.code}</span>
                            <StatusBadge label={change.status} tone="neutral" />
                          </div>
                          <div className="text-muted-foreground">{change.title}（{change.change_type}）</div>
                        </li>
                      ))}
                      {row.visit_records.map((visit) => (
                        <li key={visit.id} className="rounded border px-2 py-1">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-mono">{visit.code}</span>
                            <StatusBadge label={visit.status} tone="neutral" />
                          </div>
                          <div className="text-muted-foreground">{visit.event_description}（{visit.event_type}）</div>
                        </li>
                      ))}
                    </ul>
                  );
                } },
                { key: "note", header: "备注", render: (row) => row.note || "—" },
              ]}
            />
          </section>
        </>
      ) : null}

      <ConfirmDialog
        open={pendingDelete !== null}
        title="删除任务"
        description={pendingDelete ? `将删除任务 ${pendingDelete.code} ${pendingDelete.name} 及其全部子任务，删除后无法恢复。` : undefined}
        confirmText="确认删除"
        tone="danger"
        isConfirming={saving}
        onCancel={() => setPendingDelete(null)}
        onConfirm={() => {
          const target = pendingDelete;
          if (!target || !projectId) return;
          void run(async () => {
            await deleteWbsTask(projectId, target.id);
            setPendingDelete(null);
          });
        }}
      />
    </div>
  );
}
