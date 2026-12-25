"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import {
  SCHEDULE_SECTIONS,
  emptyScheduleData,
  type ScheduleData,
  type ScheduleSectionName,
  type RunAction,
} from "./types";
import {
  ArchiveSection,
  ChangesSection,
  RisksSection,
  VarianceSection,
  VersionsSection,
} from "./sections-control";
import { ExecutionDeviationSection } from "./sections-execution";
import {
  BaselinesSection,
  CriticalPathSection,
  MilestonesSection,
  RelationsSection,
} from "./sections-network";
import { OverviewSection, PlansSection, TasksSection } from "./sections-plan";
import { actionErrorText } from "./schedule-ui";
import { listProjects } from "@/lib/api-client";
import type { Project, SchedulePageInfo } from "@/lib/api-client";
import {
  getScheduleCpm,
  getScheduleOverview,
  getSchedulePlanWarnings,
  getScheduleStatistics,
  getScheduleVariance,
  listScheduleBaselines,
  listScheduleChanges,
  listScheduleEvents,
  listScheduleMilestones,
  listSchedulePlans,
  listScheduleRelations,
  listScheduleTasks,
  listScheduleWarnings,
  listSchedulePlanVersions,
} from "@/lib/api-client";
import type { ScheduleChangeImpact } from "@/lib/api-client";

type PageLike = {
  page?: number | null;
  limit?: number | null;
  total?: number | null;
  total_pages?: number | null;
  has_more?: boolean | null;
  has_prev?: boolean | null;
  cursor?: string | null;
  next_cursor?: string | null;
} | null;

function normalizePageInfo(page: PageLike): SchedulePageInfo | null {
  if (!page) return null;
  return {
    page: page.page ?? 1,
    limit: page.limit ?? 20,
    total: page.total ?? null,
    total_pages: page.total_pages ?? null,
    has_more: page.has_more ?? false,
    has_prev: page.has_prev ?? false,
    cursor: page.cursor ?? null,
    next_cursor: page.next_cursor ?? null,
  };
}

export default function ScheduleWorkspace() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectId, setProjectId] = useState("");
  const [planId, setPlanId] = useState("");
  const [section, setSection] = useState<ScheduleSectionName>("计划总览");
  const [data, setData] = useState<ScheduleData>(emptyScheduleData);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [notice, setNotice] = useState("");
  const [saving, setSaving] = useState(false);
  const [refreshKey, setRefreshKey] = useState(0);
  const [planSearch, setPlanSearch] = useState("");
  const [planStatus, setPlanStatus] = useState("");
  const [planPage, setPlanPage] = useState(1);
  const [planPageInfo, setPlanPageInfo] = useState<SchedulePageInfo | null>(null);
  const [taskSearch, setTaskSearch] = useState("");
  const [taskStatus, setTaskStatus] = useState("");
  const [taskPage, setTaskPage] = useState(1);
  const [taskPageInfo, setTaskPageInfo] = useState<SchedulePageInfo | null>(null);
  const busyRef = useRef(false);

  useEffect(() => {
    let alive = true;
    setLoading(true);
    listProjects({ page: 1, limit: 100 })
      .then((response) => {
        if (!alive) return;
        setProjects(response.data);
        setProjectId((current) => current || response.data[0]?.id || "");
      })
      .catch((cause: unknown) => {
        if (alive) setError(cause);
      })
      .finally(() => {
        if (alive) setLoading(false);
      });
    return () => {
      alive = false;
    };
  }, []);

  useEffect(() => {
    setData(emptyScheduleData);
    setPlanId("");
    setSection("计划总览");
    setPlanSearch("");
    setPlanStatus("");
    setPlanPage(1);
    setTaskSearch("");
    setTaskStatus("");
    setTaskPage(1);
    setError(null);
    setNotice("");
  }, [projectId]);

  useEffect(() => {
    if (!projectId) return;
    let alive = true;
    setLoading(true);
    Promise.all([
      getScheduleOverview(projectId),
      getScheduleStatistics(projectId),
      listScheduleWarnings(projectId),
      listScheduleEvents(projectId, { limit: 100 }),
      listSchedulePlans(projectId, {
        search: planSearch,
        status: planStatus,
        page: planPage,
        limit: 20,
      }),
    ])
      .then(([overview, statistics, warnings, events, plans]) => {
        if (!alive) return;
        setData((current) => ({
          ...current,
          overview: overview.data,
          statistics: statistics.data,
          projectWarnings: warnings.data,
          events: events.data,
          plans: plans.data,
        }));
        setPlanPageInfo(normalizePageInfo(plans.page ?? null));
        setPlanId((current) =>
          plans.data.some((plan) => plan.id === current) ? current : (plans.data[0]?.id ?? ""),
        );
      })
      .catch((cause: unknown) => {
        if (alive) setError(cause);
      })
      .finally(() => {
        if (alive) setLoading(false);
      });
    return () => {
      alive = false;
    };
  }, [projectId, planSearch, planStatus, planPage, refreshKey]);

  useEffect(() => {
    if (!projectId || !planId) return;
    let alive = true;
    setLoading(true);
    Promise.all([
      listScheduleTasks(projectId, planId, {
        search: taskSearch,
        status: taskStatus,
        page: taskPage,
        limit: 20,
      }),
      listScheduleRelations(projectId, planId),
      listScheduleMilestones(projectId, planId),
      listScheduleBaselines(projectId, planId),
      getScheduleCpm(projectId, planId),
      getScheduleVariance(projectId, planId),
      listScheduleChanges(projectId, planId),
      listSchedulePlanVersions(projectId, planId),
      getSchedulePlanWarnings(projectId, planId),
    ])
      .then(
        ([
          tasks,
          relations,
          milestones,
          baselines,
          cpm,
          variance,
          changes,
          versions,
          warnings,
        ]) => {
          if (!alive) return;
          setData((current) => ({
            ...current,
            tasks: tasks.data,
            relations: relations.data,
            milestones: milestones.data,
            baselines: baselines.data,
            cpm: cpm.data,
            variance: variance.data,
            changes: changes.data,
            versions: versions.data,
            planWarnings: warnings.data,
          }));
          setTaskPageInfo(normalizePageInfo(tasks.page ?? null));
        },
      )
      .catch((cause: unknown) => {
        if (alive) setError(cause);
      })
      .finally(() => {
        if (alive) setLoading(false);
      });
    return () => {
      alive = false;
    };
  }, [projectId, planId, taskSearch, taskStatus, taskPage, refreshKey]);

  const refreshData = useCallback(() => setRefreshKey((key) => key + 1), []);
  const retry = useCallback(() => {
    setError(null);
    setRefreshKey((key) => key + 1);
  }, []);

  const run: RunAction = useCallback(async (action, message = "操作成功", confirmText) => {
    if (busyRef.current) return false;
    if (confirmText && !window.confirm(confirmText)) return false;
    busyRef.current = true;
    setSaving(true);
    setError(null);
    setNotice("");
    try {
      await action();
      setNotice(message);
      setRefreshKey((key) => key + 1);
      return true;
    } catch (cause: unknown) {
      setError(cause);
      return false;
    } finally {
      busyRef.current = false;
      setSaving(false);
    }
  }, []);

  const changeImpact = data.changeImpact as ScheduleChangeImpact | null;
  const setChangeImpact = useCallback((impact: ScheduleChangeImpact | null) => {
    setData((current) => ({ ...current, changeImpact: impact }));
  }, []);
  const setBaselineDiff = useCallback((diff: ScheduleData["baselineDiff"]) => {
    setData((current) => ({ ...current, baselineDiff: diff }));
  }, []);

  function renderSection() {
    const common = { projectId, planId, data, saving, run };
    switch (section) {
      case "计划总览":
        return <OverviewSection {...common} />;
      case "计划列表":
        return (
          <PlansSection
            {...common}
            planSearch={planSearch}
            planStatus={planStatus}
            planPage={planPage}
            planPageInfo={planPageInfo}
            onPlanSearch={setPlanSearch}
            onPlanStatus={setPlanStatus}
            onPlanPageChange={setPlanPage}
            onSelectPlan={setPlanId}
            error={error}
          />
        );
      case "计划任务":
        return (
          <TasksSection
            {...common}
            taskSearch={taskSearch}
            taskStatus={taskStatus}
            taskPage={taskPage}
            taskPageInfo={taskPageInfo}
            onTaskSearch={setTaskSearch}
            onTaskStatus={setTaskStatus}
            onTaskPageChange={setTaskPage}
          />
        );
      case "逻辑关系":
        return <RelationsSection {...common} />;
      case "里程碑":
        return <MilestonesSection {...common} />;
      case "基准管理":
        return <BaselinesSection {...common} onBaselineDiff={setBaselineDiff} />;
      case "关键线路":
        return <CriticalPathSection {...common} onRefreshData={refreshData} />;
      case "进度偏差":
        return <VarianceSection {...common} />;
      case "执行偏差分析":
        return <ExecutionDeviationSection {...common} />;
      case "计划变更":
        return (
          <ChangesSection
            {...common}
            changeImpact={changeImpact}
            onChangeImpact={setChangeImpact}
          />
        );
      case "延期风险":
        return <RisksSection {...common} />;
      case "版本历史":
        return <VersionsSection {...common} />;
      case "计划归档":
        return <ArchiveSection {...common} onRefreshData={refreshData} />;
    }
  }

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">施工计划与关键线路</h1>
          <p className="mt-1 text-sm text-slate-500">计划、任务、逻辑关系、基准、偏差、变更与 CPM 分析</p>
        </div>
        <div className="flex flex-wrap items-end gap-3">
          <label className="flex flex-col gap-1 text-xs font-medium text-slate-600">
            项目
            <select
              aria-label="选择计划项目"
              className="rounded border border-slate-300 px-2 py-1 text-sm"
              value={projectId}
              onChange={(event) => setProjectId(event.target.value)}
            >
              {projects.length === 0 ? <option value="">暂无项目</option> : null}
              {projects.map((project) => (
                <option key={project.id} value={project.id}>
                  {project.code} {project.name}
                </option>
              ))}
            </select>
          </label>
          <label className="flex flex-col gap-1 text-xs font-medium text-slate-600">
            施工计划
            <select
              aria-label="选择施工计划"
              className="rounded border border-slate-300 px-2 py-1 text-sm"
              value={planId}
              onChange={(event) => setPlanId(event.target.value)}
            >
              <option value="">请选择计划</option>
              {data.plans.map((plan) => (
                <option key={plan.id} value={plan.id}>
                  v{plan.version} {plan.name}
                </option>
              ))}
            </select>
          </label>
          <button className="rounded border border-slate-300 px-3 py-1.5 text-sm" onClick={retry}>
            刷新数据
          </button>
        </div>
      </header>

      <div role="note" className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800">
        InMemory 演示存储：施工计划数据仅保存在进程内存中，服务重启后丢失；权限码仅用于前端展示，不代表真实 RBAC。
      </div>

      {notice ? <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-700">{notice}</div> : null}
      {error ? (
        <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          加载或操作失败：{actionErrorText(error)}
          <button className="ml-3 rounded border border-red-300 px-2 py-1" onClick={retry}>
            重试
          </button>
        </div>
      ) : null}
      {loading ? <p className="text-sm text-slate-500">正在加载施工计划数据…</p> : null}

      <div role="tablist" aria-label="施工计划分区" className="flex flex-wrap gap-2 border-b border-slate-200 pb-2">
        {SCHEDULE_SECTIONS.map((item) => (
          <button
            key={item}
            role="tab"
            type="button"
            aria-selected={section === item}
            aria-controls="schedule-panel"
            className={`rounded px-3 py-1.5 text-sm ${
              section === item ? "bg-slate-900 text-white" : "bg-slate-100 text-slate-700"
            }`}
            onClick={() => setSection(item)}
          >
            {item}
          </button>
        ))}
      </div>
      <div
        id="schedule-panel"
        role="tabpanel"
        data-ready={data.cpm ? "true" : "false"}
        className="min-h-[24rem]"
      >
        {renderSection()}
      </div>
    </div>
  );
}
