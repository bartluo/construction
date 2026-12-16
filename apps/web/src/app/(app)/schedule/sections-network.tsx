import type { FormEvent } from "react";

import {
  calculateScheduleCpm,
  compareScheduleBaselineCurrent,
  compareScheduleBaselineVersions,
  completeScheduleMilestone,
  createScheduleBaseline,
  createScheduleMilestone,
  createScheduleRelation,
  deleteScheduleRelation,
} from "@/lib/api-client";
import type { ScheduleVersionDiff } from "@/lib/api-client";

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
import { RISK_LABELS, type SectionProps } from "./types";

export function RelationsSection({ projectId, planId, data, saving, run }: SectionProps) {
  const taskName = (taskId: string) =>
    data.tasks.find((task) => task.id === taskId)?.code ?? taskId.slice(0, 8);

  async function createRelation(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    await run(async () => {
      await createScheduleRelation(projectId, planId, {
        predecessor_id: formValue(form, "predecessor_id"),
        successor_id: formValue(form, "successor_id"),
        relation_type: formValue(form, "relation_type") as "FS",
        lag_days: Number(formValue(form, "lag_days")) || 0,
        lead_days: Number(formValue(form, "lead_days")) || 0,
        reason: formValue(form, "reason") || undefined,
      });
      form.reset();
    }, "逻辑关系创建成功");
  }

  if (!planId) return <Empty text="请先选择施工计划" />;
  return (
    <SectionCard title="逻辑关系" description="支持 FS/SS/FF/SF 与 Lag/Lead；CPM 会拒绝成环关系。">
      <form onSubmit={createRelation} className="rounded-lg border border-slate-200 bg-slate-50 p-4">
        <FormGrid>
          <Field label="前置任务 ID" name="predecessor_id" required />
          <Field label="后续任务 ID" name="successor_id" required />
          <Field
            label="关系类型"
            name="relation_type"
            options={[
              { value: "FS", label: "FS 完成-开始" },
              { value: "SS", label: "SS 开始-开始" },
              { value: "FF", label: "FF 完成-完成" },
              { value: "SF", label: "SF 开始-完成" },
            ]}
          />
          <Field label="滞后 Lag（天）" name="lag_days" type="number" defaultValue={0} />
          <Field label="提前 Lead（天）" name="lead_days" type="number" defaultValue={0} />
          <Field label="原因" name="reason" placeholder="可选" />
        </FormGrid>
        <div className="mt-3">
          <button className="rounded bg-slate-900 px-3 py-1.5 text-sm text-white disabled:opacity-50" disabled={saving}>
            添加逻辑关系
          </button>
        </div>
      </form>
      {data.relations.length ? (
        <TextTable
          headers={["逻辑关系", "Lag/Lead", "原因", "操作"]}
          rows={data.relations.map((relation) => [
            <span key={relation.id}>
              {taskName(relation.predecessor_id)} <strong>-{relation.relation_type}-</strong> {taskName(relation.successor_id)}
            </span>,
            `${relation.lag_days} / ${relation.lead_days}`,
            display(relation.reason),
            <button
              key={`${relation.id}-delete`}
              className="text-xs text-red-600 disabled:opacity-50"
              disabled={saving}
              onClick={() =>
                run(
                  () => deleteScheduleRelation(projectId, planId, relation.id, "前端删除逻辑关系"),
                  "逻辑关系已删除",
                  "确认删除该逻辑关系？",
                )
              }
            >
              删除
            </button>,
          ])}
        />
      ) : (
        <Empty text="暂无逻辑关系" />
      )}
    </SectionCard>
  );
}

export function MilestonesSection({ projectId, planId, data, saving, run }: SectionProps) {
  async function createMilestone(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    await run(async () => {
      await createScheduleMilestone(projectId, planId, {
        name: formValue(form, "name"),
        task_id: formValue(form, "task_id") || null,
        planned_date: formValue(form, "planned_date"),
        milestone_type: formValue(form, "milestone_type") as "milestone",
        importance: formValue(form, "importance") as "medium",
        responsible_unit: formValue(form, "responsible_unit") || null,
      });
      form.reset();
    }, "里程碑创建成功");
  }

  async function completeMilestone(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const milestoneId = formValue(form, "milestone_id");
    if (!milestoneId) return;
    await run(async () => {
      await completeScheduleMilestone(projectId, planId, milestoneId, {
        actual_date: formValue(form, "actual_date"),
        result: "completed",
      });
    }, "里程碑完成记录成功");
  }

  if (!planId) return <Empty text="请先选择施工计划" />;
  return (
    <SectionCard title="里程碑" description="计划日期与实际日期对比，完成后自动计算偏差。">
      <form onSubmit={createMilestone} className="rounded-lg border border-slate-200 bg-slate-50 p-4">
        <FormGrid>
          <Field label="里程碑名称" name="name" required />
          <Field label="关联任务 ID" name="task_id" placeholder="可选" />
          <Field label="计划日期" name="planned_date" type="date" required />
          <Field
            label="类型"
            name="milestone_type"
            options={[
              { value: "milestone", label: "一般里程碑" },
              { value: "handover", label: "移交" },
              { value: "inspection", label: "验收" },
              { value: "opening", label: "开工" },
              { value: "closing", label: "竣工" },
            ]}
          />
          <Field
            label="重要程度"
            name="importance"
            options={[
              { value: "low", label: "低" },
              { value: "medium", label: "中" },
              { value: "high", label: "高" },
              { value: "critical", label: "关键" },
            ]}
          />
          <Field label="责任单位" name="responsible_unit" />
        </FormGrid>
        <div className="mt-3">
          <button className="rounded bg-slate-900 px-3 py-1.5 text-sm text-white disabled:opacity-50" disabled={saving}>
            添加里程碑
          </button>
        </div>
      </form>
      {data.milestones.length ? (
        <>
          <TextTable
            headers={["编码", "名称", "计划日期", "实际日期", "偏差", "状态", "重要性"]}
            rows={data.milestones.map((milestone) => [
              milestone.code,
              milestone.name,
              dateValue(milestone.planned_date),
              dateValue(milestone.actual_date),
              milestone.variance_days === null ? "—" : `${milestone.variance_days} 天`,
              milestone.is_completed ? "已完成" : "未完成",
              RISK_LABELS[milestone.importance] ?? milestone.importance,
            ])}
          />
          <form onSubmit={completeMilestone} className="flex flex-wrap items-end gap-3 rounded-lg border border-slate-200 p-4">
            <label className="flex flex-col gap-1 text-xs font-medium text-slate-600">
              选择里程碑
              <select className="rounded border border-slate-300 px-2 py-1 text-sm" name="milestone_id">
                <option value="">请选择</option>
                {data.milestones.map((milestone) => (
                  <option key={milestone.id} value={milestone.id}>
                    {milestone.name}
                  </option>
                ))}
              </select>
            </label>
            <Field label="实际日期" name="actual_date" type="date" required />
            <button className="rounded bg-slate-900 px-3 py-1.5 text-sm text-white disabled:opacity-50" disabled={saving}>
              确认完成
            </button>
          </form>
        </>
      ) : (
        <Empty text="暂无里程碑" />
      )}
    </SectionCard>
  );
}

export interface BaselinesSectionProps extends SectionProps {
  onBaselineDiff: (diff: ScheduleVersionDiff | null) => void;
}

export function BaselinesSection({
  projectId,
  planId,
  data,
  saving,
  run,
  onBaselineDiff,
}: BaselinesSectionProps) {
  async function createBaseline(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    await run(async () => {
      await createScheduleBaseline(projectId, planId, {
        name: formValue(form, "name"),
        effective_date: formValue(form, "effective_date"),
        description: formValue(form, "description") || null,
      });
      form.reset();
    }, "基准创建成功");
  }

  async function compareCurrent(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const baselineId = formValue(form, "baseline_id");
    if (!baselineId) return;
    await run(async () => {
      const diff = await compareScheduleBaselineCurrent(projectId, planId, baselineId);
      onBaselineDiff(diff.data);
    }, "基准对比完成");
  }

  async function compareVersions(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const baselineId = formValue(form, "from_baseline_id");
    const otherBaselineId = formValue(form, "to_baseline_id");
    if (!baselineId || !otherBaselineId) return;
    await run(async () => {
      const diff = await compareScheduleBaselineVersions(projectId, planId, baselineId, otherBaselineId);
      onBaselineDiff(diff.data);
    }, "基准版本对比完成");
  }

  if (!planId) return <Empty text="请先选择施工计划" />;
  return (
    <SectionCard title="基准管理" description="基准快照只读保存；可将基准与当前计划或两个基准版本对比。">
      <form onSubmit={createBaseline} className="rounded-lg border border-slate-200 bg-slate-50 p-4">
        <FormGrid>
          <Field label="基准名称" name="name" required />
          <Field label="生效日期" name="effective_date" type="date" required />
          <Field label="说明" name="description" placeholder="可选" />
        </FormGrid>
        <div className="mt-3">
          <button className="rounded bg-slate-900 px-3 py-1.5 text-sm text-white disabled:opacity-50" disabled={saving}>
            创建基准
          </button>
        </div>
      </form>
      {data.baselines.length ? (
        <>
          <TextTable
            headers={["版本", "名称", "生效日期", "任务数", "工期", "摘要"]}
            rows={data.baselines.map((baseline) => [
              `v${baseline.version}`,
              baseline.name,
              dateValue(baseline.effective_date),
              baseline.task_count,
              `${baseline.duration_days} 天`,
              baseline.digest.slice(0, 12),
            ])}
          />
          <div className="grid gap-4 lg:grid-cols-2">
            <form onSubmit={compareCurrent} className="flex flex-wrap items-end gap-3 rounded-lg border border-slate-200 p-4">
              <label className="flex flex-col gap-1 text-xs font-medium text-slate-600">
                选择基准
                <select className="rounded border border-slate-300 px-2 py-1 text-sm" name="baseline_id">
                  <option value="">请选择</option>
                  {data.baselines.map((baseline) => (
                    <option key={baseline.id} value={baseline.id}>
                      v{baseline.version} {baseline.name}
                    </option>
                  ))}
                </select>
              </label>
              <button className="rounded bg-slate-900 px-3 py-1.5 text-sm text-white disabled:opacity-50" disabled={saving}>
                对比当前计划
              </button>
            </form>
            <form onSubmit={compareVersions} className="flex flex-wrap items-end gap-3 rounded-lg border border-slate-200 p-4">
              <label className="flex flex-col gap-1 text-xs font-medium text-slate-600">
                原基准
                <select className="rounded border border-slate-300 px-2 py-1 text-sm" name="from_baseline_id">
                  <option value="">请选择</option>
                  {data.baselines.map((baseline) => (
                    <option key={baseline.id} value={baseline.id}>
                      v{baseline.version} {baseline.name}
                    </option>
                  ))}
                </select>
              </label>
              <label className="flex flex-col gap-1 text-xs font-medium text-slate-600">
                目标基准
                <select className="rounded border border-slate-300 px-2 py-1 text-sm" name="to_baseline_id">
                  <option value="">请选择</option>
                  {data.baselines.map((baseline) => (
                    <option key={baseline.id} value={baseline.id}>
                      v{baseline.version} {baseline.name}
                    </option>
                  ))}
                </select>
              </label>
              <button className="rounded bg-slate-900 px-3 py-1.5 text-sm text-white disabled:opacity-50" disabled={saving}>
                对比基准版本
              </button>
            </form>
          </div>
        </>
      ) : (
        <Empty text="暂无基准快照" />
      )}
      {data.baselineDiff ? (
        <SectionCard
          title="对比结果"
          description={`${data.baselineDiff.from_version_name} → ${data.baselineDiff.to_version_name}`}
        >
          {data.baselineDiff.changes.length ? (
            <TextTable
              headers={["任务", "名称", "字段", "基准值", "目标值"]}
              rows={data.baselineDiff.changes.map((item, index) => [
                item.code,
                item.name,
                item.field,
                display(item.before),
                display(item.after),
              ])}
            />
          ) : (
            <Empty text="两个版本之间没有差异" />
          )}
        </SectionCard>
      ) : null}
    </SectionCard>
  );
}

export interface CriticalPathSectionProps extends SectionProps {
  onRefreshData: () => void;
}

export function CriticalPathSection({
  projectId,
  planId,
  data,
  saving,
  run,
  onRefreshData,
}: CriticalPathSectionProps) {
  const cpm = data.cpm;
  async function calculate() {
    await run(async () => {
      await calculateScheduleCpm(projectId, planId);
      onRefreshData();
    }, "关键线路已重新计算");
  }

  if (!planId) return <Empty text="请先选择施工计划" />;
  return (
    <SectionCard
      title="关键线路"
      description="按 FS/SS/FF/SF 与 Lag/Lead 计算 ES、EF、LS、LF 和总时差。"
      actions={
        <button className="rounded bg-slate-900 px-3 py-1.5 text-sm text-white disabled:opacity-50" disabled={saving} onClick={calculate}>
          重新计算 CPM
        </button>
      }
    >
      {cpm ? (
        <>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Metric label="计划工期" value={`${cpm.total_duration_days} 天`} />
            <Metric label="计划开工" value={dateValue(cpm.project_start)} />
            <Metric label="计划完工" value={dateValue(cpm.project_finish)} />
            <Metric label="关键任务数" value={cpm.critical_tasks.length} />
          </div>
          <SectionCard title="关键路径" description={cpm.algorithm}>
            {cpm.critical_paths.length ? (
              <ol className="space-y-2">
                {cpm.critical_paths.map((path, index) => (
                  <li key={index} className="rounded border border-slate-200 p-3 text-sm">
                    <span className="font-medium">路径 {index + 1}：</span>
                    {path.length ? path.join(" → ") : "—"}
                  </li>
                ))}
              </ol>
            ) : (
              <Empty text="暂无关键路径" />
            )}
          </SectionCard>
          {cpm.unsupported_relations.length ? (
            <p className="text-sm text-amber-700">已忽略的关系：{cpm.unsupported_relations.join("、")}</p>
          ) : null}
          <TextTable
            headers={["编码", "任务", "工期", "ES", "EF", "LS", "LF", "总时差", "自由时差", "关键"]}
            rows={cpm.tasks.map((task) => [
              task.code,
              task.name,
              task.duration_days,
              task.es,
              task.ef,
              task.ls,
              task.lf,
              task.total_float,
              task.free_float,
              display(task.is_critical),
            ])}
          />
        </>
      ) : (
        <Empty text="暂无 CPM 计算结果，请点击重新计算" />
      )}
    </SectionCard>
  );
}
