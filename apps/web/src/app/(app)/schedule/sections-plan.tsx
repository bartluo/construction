import type { FormEvent } from "react";

import {
  createSchedulePlan,
  createScheduleTask,
  schedulePlanAction,
} from "@/lib/api-client";
import type { SchedulePageInfo } from "@/lib/api-client";

import {
  Empty,
  ErrorText,
  Field,
  FormGrid,
  Metric,
  SectionCard,
  TextTable,
  dateValue,
  display,
  formValue,
} from "./schedule-ui";
import {
  PLAN_STATUS_LABELS,
  PLAN_TYPE_LABELS,
  TASK_STATUS_LABELS,
  type SectionProps,
} from "./types";

export function OverviewSection({ data }: SectionProps) {
  const statistics = data.statistics ?? data.overview?.statistics;
  if (!statistics) return <Empty text="暂无计划总览数据" />;
  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Metric label="计划总数" value={statistics.plan_count} />
        <Metric label="已发布计划" value={statistics.published_plan_count} />
        <Metric label="任务总数" value={statistics.task_count} />
        <Metric label="已完成任务" value={statistics.completed_task_count} />
        <Metric label="进行中任务" value={statistics.in_progress_task_count} />
        <Metric label="逾期任务" value={statistics.overdue_task_count} />
        <Metric label="关键任务" value={statistics.critical_task_count} />
        <Metric
          label="整体进度偏差"
          value={`${statistics.overall_variance.toFixed(1)}%`}
          help={`风险等级：${statistics.risk_level}`}
        />
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <SectionCard title="里程碑与预测" description="计划完成与预测完成对比">
          <TextTable
            headers={["指标", "数值"]}
            rows={[
              ["计划完成率", `${statistics.completed_task_count} / ${statistics.task_count}`],
              ["预测完工日期", dateValue(statistics.forecast_finish_date)],
              [
                "里程碑完成率",
                `${statistics.milestone_completion_rate.toFixed(1)}%（${statistics.milestone_completed}/${statistics.milestone_total}）`,
              ],
              ["统计时间", dateValue(statistics.generated_at)],
            ]}
          />
        </SectionCard>
        <SectionCard title="风险提示" description="项目级延期风险摘要">
          {data.projectWarnings.length ? (
            <ul className="space-y-2">
              {data.projectWarnings.slice(0, 8).map((warning) => (
                <li key={`${warning.code}-${warning.target_id}`} className="rounded border border-slate-200 p-3 text-sm">
                  <span className="font-medium text-slate-800">{warning.detail}</span>
                  <span className="ml-2 text-xs text-slate-500">
                    {warning.level} · {warning.target_name}
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <Empty text="暂无延期风险" />
          )}
        </SectionCard>
      </div>
    </div>
  );
}

export interface PlansSectionProps extends SectionProps {
  planSearch: string;
  planStatus: string;
  planPage: number;
  planPageInfo: SchedulePageInfo | null;
  onPlanSearch: (value: string) => void;
  onPlanStatus: (value: string) => void;
  onPlanPageChange: (page: number) => void;
  onSelectPlan: (planId: string) => void;
  error: unknown;
}

export function PlansSection({
  projectId,
  planId,
  data,
  saving,
  run,
  planSearch,
  planStatus,
  planPage,
  planPageInfo,
  onPlanSearch,
  onPlanStatus,
  onPlanPageChange,
  onSelectPlan,
  error,
}: PlansSectionProps) {
  async function createPlan(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const ok = await run(async () => {
      await createSchedulePlan(projectId, {
        code: formValue(form, "code"),
        name: formValue(form, "name"),
        plan_type: formValue(form, "plan_type") as "master",
        start_date: formValue(form, "start_date"),
        end_date: formValue(form, "end_date"),
        compiler: formValue(form, "compiler"),
        description: formValue(form, "description") || null,
      });
      form.reset();
    }, "计划创建成功");
    if (ok) onPlanPageChange(1);
  }

  return (
    <SectionCard
      title="计划列表"
      description="支持计划状态流转、版本查看与复制；WBS 仅做只读关联校验，不修改 WBS。"
      actions={
        <>
          <input
            aria-label="搜索施工计划"
            className="rounded border border-slate-300 px-2 py-1 text-sm"
            placeholder="搜索计划编码或名称"
            value={planSearch}
            onChange={(event) => onPlanSearch(event.target.value)}
          />
          <select
            aria-label="筛选计划状态"
            className="rounded border border-slate-300 px-2 py-1 text-sm"
            value={planStatus}
            onChange={(event) => onPlanStatus(event.target.value)}
          >
            <option value="">全部状态</option>
            {Object.entries(PLAN_STATUS_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </>
      }
    >
      <form onSubmit={createPlan} className="rounded-lg border border-slate-200 bg-slate-50 p-4">
        <FormGrid>
          <Field label="计划编码" name="code" required />
          <Field label="计划名称" name="name" required />
          <Field
            label="计划类型"
            name="plan_type"
            options={Object.entries(PLAN_TYPE_LABELS).map(([value, label]) => ({ value, label }))}
          />
          <Field label="编制人" name="compiler" required />
          <Field label="开始日期" name="start_date" type="date" required />
          <Field label="完成日期" name="end_date" type="date" required />
          <Field label="说明" name="description" placeholder="可选" />
        </FormGrid>
        <div className="mt-3">
          <button className="rounded bg-slate-900 px-3 py-1.5 text-sm text-white disabled:opacity-50" disabled={saving}>
            创建计划
          </button>
        </div>
      </form>
      {error ? <ErrorText error={error} /> : null}
      {data.plans.length ? (
        <>
          <TextTable
            headers={["编码", "名称", "类型", "版本", "状态", "工期", "偏差", "操作"]}
            rows={data.plans.map((plan) => [
              plan.code,
              <button
                key={plan.id}
                className={`text-left font-medium underline ${plan.id === planId ? "text-blue-700" : "text-slate-700"}`}
                onClick={() => onSelectPlan(plan.id)}
              >
                {plan.name}
              </button>,
              PLAN_TYPE_LABELS[plan.plan_type] ?? plan.plan_type,
              `v${plan.version}`,
              PLAN_STATUS_LABELS[plan.status] ?? plan.status,
              plan.critical_duration === null ? "—" : `${plan.critical_duration} 天`,
              `${plan.current_variance.toFixed(1)}%`,
              <div key={`${plan.id}-actions`} className="flex flex-wrap gap-1">
                <button className="text-xs text-blue-600" onClick={() => run(() => schedulePlanAction(projectId, plan.id, "submit"), "已提交审核")} disabled={saving}>
                  提交
                </button>
                <button className="text-xs text-blue-600" onClick={() => run(() => schedulePlanAction(projectId, plan.id, "review", { result: "approved" }), "审核通过")} disabled={saving}>
                  通过
                </button>
                <button className="text-xs text-blue-600" onClick={() => run(() => schedulePlanAction(projectId, plan.id, "review", { result: "rejected" }), "已驳回")} disabled={saving}>
                  驳回
                </button>
                <button className="text-xs text-blue-600" onClick={() => run(() => schedulePlanAction(projectId, plan.id, "publish"), "计划已发布")} disabled={saving}>
                  发布
                </button>
                <button className="text-xs text-blue-600" onClick={() => run(() => schedulePlanAction(projectId, plan.id, "revise"), "已转为修订")} disabled={saving}>
                  修订
                </button>
                <button className="text-xs text-red-600" onClick={() => run(() => schedulePlanAction(projectId, plan.id, "archive"), "计划已归档", "确认归档该计划？")} disabled={saving}>
                  归档
                </button>
              </div>,
            ])}
          />
          <div className="flex items-center gap-2 text-sm">
            <button className="rounded border px-2 py-1 disabled:opacity-40" disabled={!planPageInfo?.has_prev} onClick={() => onPlanPageChange(planPage - 1)}>
              上一页
            </button>
            <span>第 {planPageInfo?.page ?? planPage} 页 / 共 {planPageInfo?.total_pages ?? 1} 页</span>
            <button className="rounded border px-2 py-1 disabled:opacity-40" disabled={!planPageInfo?.has_more} onClick={() => onPlanPageChange(planPage + 1)}>
              下一页
            </button>
          </div>
        </>
      ) : (
        <Empty text="暂无符合条件的施工计划" />
      )}
    </SectionCard>
  );
}

export interface TasksSectionProps extends SectionProps {
  taskSearch: string;
  taskStatus: string;
  taskPage: number;
  taskPageInfo: SchedulePageInfo | null;
  onTaskSearch: (value: string) => void;
  onTaskStatus: (value: string) => void;
  onTaskPageChange: (page: number) => void;
}

export function TasksSection({
  projectId,
  planId,
  data,
  saving,
  run,
  taskSearch,
  taskStatus,
  taskPage,
  taskPageInfo,
  onTaskSearch,
  onTaskStatus,
  onTaskPageChange,
}: TasksSectionProps) {
  const cpmByTask = new Map(data.cpm?.tasks.map((task) => [task.task_id, task]) ?? []);

  async function createTask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    await run(async () => {
      await createScheduleTask(projectId, planId, {
        code: formValue(form, "code"),
        wbs_task_id: formValue(form, "wbs_task_id"),
        name: formValue(form, "name"),
        start_date: formValue(form, "start_date"),
        end_date: formValue(form, "end_date"),
        duration_days: Number(formValue(form, "duration_days")) || null,
        responsible_unit: formValue(form, "responsible_unit") || null,
        is_milestone: formValue(form, "is_milestone") === "true",
      });
      form.reset();
    }, "计划任务创建成功");
  }

  if (!planId) return <Empty text="请先选择施工计划" />;
  return (
    <SectionCard
      title="计划任务"
      description="任务通过只读 WBS 任务 ID 关联；CPM 显示 ES/EF/LS/LF/总时差。"
      actions={
        <>
          <input
            aria-label="搜索计划任务"
            className="rounded border border-slate-300 px-2 py-1 text-sm"
            placeholder="搜索任务编码或名称"
            value={taskSearch}
            onChange={(event) => onTaskSearch(event.target.value)}
          />
          <select
            aria-label="筛选任务状态"
            className="rounded border border-slate-300 px-2 py-1 text-sm"
            value={taskStatus}
            onChange={(event) => onTaskStatus(event.target.value)}
          >
            <option value="">全部状态</option>
            {Object.entries(TASK_STATUS_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </>
      }
    >
      <form onSubmit={createTask} className="rounded-lg border border-slate-200 bg-slate-50 p-4">
        <FormGrid>
          <Field label="任务编码" name="code" required />
          <Field label="WBS 任务 ID（只读关联）" name="wbs_task_id" required />
          <Field label="任务名称" name="name" required />
          <Field label="开始日期" name="start_date" type="date" required />
          <Field label="完成日期" name="end_date" type="date" required />
          <Field label="工期（天）" name="duration_days" type="number" />
          <Field label="责任单位" name="responsible_unit" />
          <Field
            label="类型"
            name="is_milestone"
            options={[
              { value: "false", label: "普通任务" },
              { value: "true", label: "里程碑任务" },
            ]}
          />
        </FormGrid>
        <div className="mt-3">
          <button className="rounded bg-slate-900 px-3 py-1.5 text-sm text-white disabled:opacity-50" disabled={saving}>
            添加任务
          </button>
        </div>
      </form>
      <p className="text-xs text-slate-500">WBS 数据仅被读取用于存在性与项目归属校验，本页面不会新增、修改或删除 WBS 任务。</p>
      {data.tasks.length ? (
        <>
          <TextTable
            headers={["编码", "名称", "WBS", "日期", "状态", "实际%", "ES", "EF", "LS", "LF", "TF", "关键"]}
            rows={data.tasks.map((task) => {
              const cpm = cpmByTask.get(task.id);
              return [
                task.code,
                task.name,
                task.wbs_task_code,
                `${dateValue(task.start_date)} ~ ${dateValue(task.end_date)}`,
                TASK_STATUS_LABELS[task.status] ?? task.status,
                `${task.actual_percent.toFixed(0)}%`,
                cpm ? String(cpm.es) : "—",
                cpm ? String(cpm.ef) : "—",
                cpm ? String(cpm.ls) : "—",
                cpm ? String(cpm.lf) : "—",
                cpm ? String(cpm.total_float) : "—",
                display(task.is_critical),
              ];
            })}
          />
          <div className="flex items-center gap-2 text-sm">
            <button className="rounded border px-2 py-1 disabled:opacity-40" disabled={!taskPageInfo?.has_prev} onClick={() => onTaskPageChange(taskPage - 1)}>
              上一页
            </button>
            <span>第 {taskPageInfo?.page ?? taskPage} 页 / 共 {taskPageInfo?.total_pages ?? 1} 页</span>
            <button className="rounded border px-2 py-1 disabled:opacity-40" disabled={!taskPageInfo?.has_more} onClick={() => onTaskPageChange(taskPage + 1)}>
              下一页
            </button>
          </div>
        </>
      ) : (
        <Empty text="暂无符合条件的计划任务" />
      )}
    </SectionCard>
  );
}
