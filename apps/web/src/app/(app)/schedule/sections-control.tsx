import type { FormEvent } from "react";

import {
  copySchedulePlan,
  createScheduleChange,
  executeScheduleChange,
  getScheduleChangeImpact,
  reviewScheduleChange,
} from "@/lib/api-client";
import type { ScheduleChangeImpact } from "@/lib/api-client";

import {
  Empty,
  Field,
  FormGrid,
  Metric,
  SectionCard,
  TextTable,
  dateValue,
  display,
  formValue,
} from "./schedule-ui";
import { PLAN_STATUS_LABELS, RISK_LABELS, type SectionProps } from "./types";

export function VarianceSection({ data }: SectionProps) {
  const variance = data.variance;
  if (!variance) return <Empty text="暂无进度偏差数据" />;
  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Metric label="计划进度" value={`${variance.planned_percent.toFixed(1)}%`} />
        <Metric label="实际进度" value={`${variance.actual_percent.toFixed(1)}%`} />
        <Metric label="进度偏差" value={`${variance.progress_variance.toFixed(1)}%`} />
        <Metric label="完工偏差" value={`${variance.finish_variance_days} 天`} help={`预测完工：${dateValue(variance.forecast_finish_date)}`} />
      </div>
      <SectionCard title="任务偏差" description="计划与实际对比、逾期与预测完工日期">
        {variance.tasks.length ? (
          <TextTable
            headers={["任务", "计划完成", "实际完成", "计划%", "实际%", "进度偏差", "完工偏差", "总时差", "逾期", "预测完工", "延期原因"]}
            rows={variance.tasks.map((task) => [
              `${task.code} ${task.name}`,
              dateValue(task.planned_end_date),
              dateValue(task.actual_end_date),
              task.planned_percent.toFixed(0),
              task.actual_percent.toFixed(0),
              task.progress_variance.toFixed(1),
              task.finish_variance_days ?? "—",
              task.total_float ?? "—",
              display(task.is_overdue),
              dateValue(task.forecast_end_date),
              display(task.risk_reason),
            ])}
          />
        ) : (
          <Empty text="暂无任务偏差" />
        )}
      </SectionCard>
      <SectionCard title="里程碑偏差">
        {variance.milestones.length ? (
          <TextTable
            headers={["里程碑", "计划日期", "实际日期", "偏差", "逾期", "责任单位"]}
            rows={variance.milestones.map((milestone) => [
              milestone.name,
              dateValue(milestone.planned_date),
              dateValue(milestone.actual_date),
              `${milestone.variance_days} 天`,
              display(milestone.is_overdue),
              display(milestone.responsible_unit),
            ])}
          />
        ) : (
          <Empty text="暂无里程碑偏差" />
        )}
      </SectionCard>
    </div>
  );
}

export interface ChangesSectionProps extends SectionProps {
  changeImpact: ScheduleChangeImpact | null;
  onChangeImpact: (impact: ScheduleChangeImpact | null) => void;
}

export function ChangesSection({
  projectId,
  planId,
  data,
  saving,
  run,
  changeImpact,
  onChangeImpact,
}: ChangesSectionProps) {
  async function createChange(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    await run(async () => {
      await createScheduleChange(projectId, planId, {
        task_id: formValue(form, "task_id"),
        reason: formValue(form, "reason"),
        impact_analysis: formValue(form, "impact_analysis") || null,
        new_start_date: formValue(form, "new_start_date") || null,
        new_end_date: formValue(form, "new_end_date") || null,
        new_duration_days: Number(formValue(form, "new_duration_days")) || null,
      });
      form.reset();
    }, "变更申请已提交");
  }

  async function showImpact(changeId: string) {
    await run(async () => {
      const impact = await getScheduleChangeImpact(projectId, planId, changeId);
      onChangeImpact(impact.data);
    }, "影响分析完成");
  }

  if (!planId) return <Empty text="请先选择施工计划" />;
  return (
    <SectionCard title="计划变更" description="变更执行后生成新版本计划并自动重算 CPM。">
      <form onSubmit={createChange} className="rounded-lg border border-slate-200 bg-slate-50 p-4">
        <FormGrid>
          <Field label="任务 ID" name="task_id" required />
          <Field label="变更原因" name="reason" required />
          <Field label="影响分析" name="impact_analysis" />
          <Field label="新开始日期" name="new_start_date" type="date" />
          <Field label="新完成日期" name="new_end_date" type="date" />
          <Field label="新工期（天）" name="new_duration_days" type="number" />
        </FormGrid>
        <div className="mt-3">
          <button className="rounded bg-slate-900 px-3 py-1.5 text-sm text-white disabled:opacity-50" disabled={saving}>
            提交变更申请
          </button>
        </div>
      </form>
      {data.changes.length ? (
        <TextTable
          headers={["编码", "任务", "原因", "日期调整", "状态", "操作"]}
          rows={data.changes.map((change) => [
            change.code,
            change.task_id.slice(0, 8),
            change.reason,
            `${dateValue(change.before_start_date)} ~ ${dateValue(change.after_end_date ?? change.before_end_date)}`,
            PLAN_STATUS_LABELS[change.status] ?? change.status,
            <div key={`${change.id}-actions`} className="flex flex-wrap gap-1">
              <button className="text-xs text-blue-600 disabled:opacity-50" disabled={saving} onClick={() => showImpact(change.id)}>
                影响分析
              </button>
              <button
                className="text-xs text-blue-600 disabled:opacity-50"
                disabled={saving}
                onClick={() => run(() => reviewScheduleChange(projectId, planId, change.id, { result: "approved" }), "变更已批准")}
              >
                批准
              </button>
              <button
                className="text-xs text-blue-600 disabled:opacity-50"
                disabled={saving}
                onClick={() => run(() => reviewScheduleChange(projectId, planId, change.id, { result: "rejected" }), "变更已驳回")}
              >
                驳回
              </button>
              <button
                className="text-xs text-red-600 disabled:opacity-50"
                disabled={saving}
                onClick={() => run(() => executeScheduleChange(projectId, planId, change.id), "变更已执行并生成新版本", "确认执行该变更？")}
              >
                执行
              </button>
            </div>,
          ])}
        />
      ) : (
        <Empty text="暂无计划变更" />
      )}
      {changeImpact ? (
        <SectionCard
          title="变更影响分析"
          description={`${changeImpact.before.total_duration_days} 天 → ${changeImpact.after?.total_duration_days ?? "—"} 天`}
        >
          <TextTable
            headers={["项目", "变更前", "变更后"]}
            rows={[
              ["计划工期", `${changeImpact.before.total_duration_days} 天`, changeImpact.after ? `${changeImpact.after.total_duration_days} 天` : "—"],
              ["关键任务", changeImpact.before.critical_tasks.length, changeImpact.after?.critical_tasks.length ?? "—"],
              ["计划完工", dateValue(changeImpact.before.project_finish), dateValue(changeImpact.after?.project_finish)],
              ["摘要", changeImpact.before.input_digest.slice(0, 12), changeImpact.after?.input_digest.slice(0, 12) ?? "—"],
            ]}
          />
        </SectionCard>
      ) : null}
    </SectionCard>
  );
}

export function RisksSection({ data }: SectionProps) {
  const warnings = [...data.projectWarnings, ...data.planWarnings];
  const counts = warnings.reduce<Record<string, number>>((acc, warning) => {
    acc[warning.level] = (acc[warning.level] ?? 0) + 1;
    return acc;
  }, {});
  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {Object.entries(RISK_LABELS).map(([level, label]) => (
          <Metric key={level} label={`${label}风险`} value={counts[level] ?? 0} />
        ))}
      </div>
      <SectionCard title="延期风险预警" description="来自逾期任务、七日/三十日到期任务及关键线路延误。">
        {warnings.length ? (
          <TextTable
            headers={["级别", "目标", "预警", "到期日"]}
            rows={warnings.map((warning, index) => [
              RISK_LABELS[warning.level] ?? warning.level,
              warning.target_name,
              warning.detail,
              dateValue(warning.due_date),
            ])}
          />
        ) : (
          <Empty text="暂无延期风险预警" />
        )}
      </SectionCard>
    </div>
  );
}

export function VersionsSection({ data }: SectionProps) {
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <SectionCard title="版本历史" description="计划修订与变更生成的新版本。">
        {data.versions.length ? (
          <TextTable
            headers={["版本", "名称", "状态", "更新时间"]}
            rows={data.versions.map((version) => [
              `v${version.version}`,
              version.name,
              PLAN_STATUS_LABELS[version.status] ?? version.status,
              dateValue(version.updated_at),
            ])}
          />
        ) : (
          <Empty text="暂无版本历史" />
        )}
      </SectionCard>
      <SectionCard title="操作事件" description="计划状态、基准、变更等关键事件。">
        {data.events.length ? (
          <ol className="space-y-2">
            {data.events.map((event, index) => (
              <li key={`${event.seq}-${index}`} className="rounded border border-slate-200 p-3 text-sm">
                <div className="font-medium text-slate-800">
                  #{event.seq} {event.entity_type} · {event.action}
                </div>
                <div className="text-xs text-slate-500">
                  {event.from_status ?? "—"} → {event.to_status ?? "—"} · {event.actor ?? "系统"} · {dateValue(event.at)}
                </div>
                {event.reason ? <div className="mt-1 text-xs text-slate-600">{event.reason}</div> : null}
              </li>
            ))}
          </ol>
        ) : (
          <Empty text="暂无操作事件" />
        )}
      </SectionCard>
    </div>
  );
}

export interface ArchiveSectionProps extends SectionProps {
  onRefreshData: () => void;
}

export function ArchiveSection({
  projectId,
  data,
  saving,
  run,
  onRefreshData,
}: ArchiveSectionProps) {
  const archived = data.plans.filter((plan) => plan.status === "archived");
  async function copyPlan(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const planId = formValue(form, "plan_id");
    if (!planId) return;
    await run(async () => {
      await copySchedulePlan(projectId, planId, {
        code: formValue(form, "code"),
        name: formValue(form, "name") || null,
        start_date: formValue(form, "start_date") || null,
        end_date: formValue(form, "end_date") || null,
      });
      form.reset();
      onRefreshData();
    }, "计划副本创建成功");
  }

  return (
    <div className="space-y-4">
      <SectionCard title="计划归档" description="已归档计划只读保留，可基于任意计划创建副本继续修订。">
        <form onSubmit={copyPlan} className="rounded-lg border border-slate-200 bg-slate-50 p-4">
          <FormGrid>
            <label className="flex flex-col gap-1 text-xs font-medium text-slate-600">
              源计划
              <select className="rounded border border-slate-300 px-2 py-1 text-sm" name="plan_id">
                <option value="">请选择</option>
                {data.plans.map((plan) => (
                  <option key={plan.id} value={plan.id}>
                    {plan.code} {plan.name}
                  </option>
                ))}
              </select>
            </label>
            <Field label="副本编码" name="code" required />
            <Field label="副本名称" name="name" />
            <Field label="新开始日期" name="start_date" type="date" />
            <Field label="新完成日期" name="end_date" type="date" />
          </FormGrid>
          <div className="mt-3">
            <button className="rounded bg-slate-900 px-3 py-1.5 text-sm text-white disabled:opacity-50" disabled={saving}>
              创建计划副本
            </button>
          </div>
        </form>
        {archived.length ? (
          <TextTable
            headers={["编码", "名称", "版本", "归档时间", "说明"]}
            rows={archived.map((plan) => [
              plan.code,
              plan.name,
              `v${plan.version}`,
              dateValue(plan.updated_at),
              display(plan.description),
            ])}
          />
        ) : (
          <Empty text="暂无已归档计划" />
        )}
      </SectionCard>
    </div>
  );
}
