"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { PageHeader } from "@/components/ui/page-header";
import {
  ApiClientError,
  describeApiError,
  getLogisticsEvaluationSummary,
  getLogisticsExpenseSummary,
  getLogisticsOverview,
  listLogisticsEvaluations,
  listLogisticsExpenses,
  listLogisticsFacilities,
  listLogisticsInspections,
  listLogisticsMaintenances,
  listLogisticsResources,
  listLogisticsServiceRequests,
  listLogisticsTasks,
  listProjects,
  type Project,
} from "@/lib/api-client";

import { FacilitiesSection, OverviewSection, ResourcesSection } from "./catalog-sections";
import { MaintenanceSection, RequestsSection, TasksSection } from "./document-sections";
import {
  EvaluationsSection,
  ExpensesSection,
  InspectionsSection,
  StatisticsSection,
} from "./finance-sections";
import { fieldClass } from "./shared";
import {
  emptyLogisticsData,
  LOGISTICS_SECTIONS,
  type LogisticsData,
  type LogisticsSectionName,
} from "./types";

export function actionErrorText(error: unknown): string {
  if (error instanceof ApiClientError) return describeApiError(error).description;
  if (error instanceof Error) return error.message;
  return describeApiError(error).description;
}

export function LogisticsWorkspace() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectsLoading, setProjectsLoading] = useState(true);
  const [projectsError, setProjectsError] = useState<unknown>(null);
  const [projectRefresh, setProjectRefresh] = useState(0);
  const [projectId, setProjectId] = useState("");

  const [data, setData] = useState<LogisticsData>(emptyLogisticsData);
  const [loading, setLoading] = useState(false);
  const [loadError, setLoadError] = useState<unknown>(null);
  const [refresh, setRefresh] = useState(0);
  const [saving, setSaving] = useState(false);
  const savingRef = useRef(false);
  const [actionError, setActionError] = useState<unknown>(null);
  const [actionMessage, setActionMessage] = useState("");
  const [activeSection, setActiveSection] = useState<LogisticsSectionName>("后勤总览");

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
    setActiveSection("后勤总览");
    setActionError(null);
    setActionMessage("");
  }, [projectId]);

  useEffect(() => {
    if (!projectId) {
      setData(emptyLogisticsData);
      setLoading(false);
      setLoadError(null);
      return;
    }
    let current = true;
    setData(emptyLogisticsData);
    setLoading(true);
    setLoadError(null);
    Promise.all([
      getLogisticsOverview(projectId),
      listLogisticsResources(projectId),
      listLogisticsFacilities(projectId),
      listLogisticsServiceRequests(projectId),
      listLogisticsTasks(projectId),
      listLogisticsMaintenances(projectId),
      listLogisticsInspections(projectId),
      listLogisticsExpenses(projectId),
      getLogisticsExpenseSummary(projectId),
      listLogisticsEvaluations(projectId),
      getLogisticsEvaluationSummary(projectId),
    ])
      .then(
        ([
          overview,
          resources,
          facilities,
          requests,
          tasks,
          maintenances,
          inspections,
          expenses,
          expenseSummary,
          evaluations,
          evaluationSummary,
        ]) => {
          if (!current) return;
          setData({
            overview: overview.data,
            resources: resources.data,
            facilities: facilities.data,
            requests: requests.data,
            tasks: tasks.data,
            maintenances: maintenances.data,
            inspections: inspections.data,
            expenses: expenses.data,
            expenseSummary: expenseSummary.data,
            evaluations: evaluations.data,
            evaluationSummary: evaluationSummary.data,
          });
        },
      )
      .catch((cause: unknown) => {
        if (current) setLoadError(cause);
      })
      .finally(() => {
        if (current) setLoading(false);
      });
    return () => {
      current = false;
    };
  }, [projectId, refresh]);

  const reload = useCallback(() => setRefresh((value) => value + 1), []);

  async function run(action: () => Promise<unknown>, message = ""): Promise<boolean> {
    if (savingRef.current) return false;
    savingRef.current = true;
    setSaving(true);
    setActionError(null);
    setActionMessage("");
    try {
      await action();
      setActionMessage(message);
      reload();
      return true;
    } catch (cause) {
      setActionError(cause);
      return false;
    } finally {
      savingRef.current = false;
      setSaving(false);
    }
  }

  const common = {
    projectId,
    loading,
    saving,
    run,
    onRetry: reload,
    error: loadError,
  };

  function renderSection() {
    switch (activeSection) {
      case "后勤总览":
        return <OverviewSection {...common} data={data} />;
      case "后勤资源档案":
        return <ResourcesSection {...common} resources={data.resources} />;
      case "临建设施":
        return <FacilitiesSection {...common} facilities={data.facilities} />;
      case "服务申请":
        return <RequestsSection {...common} requests={data.requests} />;
      case "任务派发":
        return <TasksSection {...common} tasks={data.tasks} requests={data.requests} />;
      case "维修维护":
        return (
          <MaintenanceSection
            {...common}
            maintenances={data.maintenances}
            facilities={data.facilities}
            resources={data.resources}
          />
        );
      case "巡检管理":
        return (
          <InspectionsSection {...common} inspections={data.inspections} facilities={data.facilities} />
        );
      case "后勤费用":
        return (
          <ExpensesSection
            {...common}
            expenses={data.expenses}
            expenseSummary={data.expenseSummary}
            facilities={data.facilities}
          />
        );
      case "服务评价":
        return (
          <EvaluationsSection
            {...common}
            evaluations={data.evaluations}
            evaluationSummary={data.evaluationSummary}
            tasks={data.tasks}
          />
        );
      case "后勤统计":
        return (
          <StatisticsSection
            overview={data.overview}
            expenseSummary={data.expenseSummary}
            evaluationSummary={data.evaluationSummary}
            inspections={data.inspections}
            maintenances={data.maintenances}
            tasks={data.tasks}
            loading={loading}
            onRetry={reload}
            error={loadError}
          />
        );
    }
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title="后勤管理"
        description="后勤资源档案、临建设施、服务申请、任务派发、维修维护、巡检、后勤费用、服务评价与统计"
      />
      <div role="note" className="rounded border border-amber-500 bg-amber-50 p-4 text-sm text-amber-950">
        <strong>演示界面 · 内存存储</strong>
        ：后勤资源、临建设施、服务申请、任务、维修、巡检、费用与评价全部保存在服务进程内存中，服务重启后丢失；单据编号由后端生成，统计结果由后端计算，前端不构造任何业务数据；页面没有正式身份认证或审批授权。
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <label className="text-sm">
          选择项目
          <select
            aria-label="选择项目"
            className={`${fieldClass} ml-2`}
            value={projectId}
            disabled={projectsLoading || projectsError !== null}
            onChange={(event) => setProjectId(event.target.value)}
          >
            <option value="">请选择项目</option>
            {projects.map((item) => (
              <option key={item.id} value={item.id}>
                {item.name}（{item.code}）
              </option>
            ))}
          </select>
        </label>
        <Button type="button" variant="outline" onClick={() => setProjectRefresh((value) => value + 1)}>
          刷新项目
        </Button>
        {projectId ? (
          <Button type="button" variant="outline" onClick={reload}>
            刷新后勤数据
          </Button>
        ) : null}
        {saving ? <span role="status">正在提交…</span> : null}
      </div>

      {projectsLoading ? <p role="status">正在加载项目列表…</p> : null}
      {projectsError !== null ? (
        <p role="alert" className="text-destructive">
          项目列表加载失败：{describeApiError(projectsError).description}{" "}
          <Button type="button" onClick={() => setProjectRefresh((value) => value + 1)}>
            重试
          </Button>
        </p>
      ) : null}
      {!projectsLoading && projectsError === null && projects.length === 0 ? (
        <p className="text-sm text-muted-foreground">暂无项目，请先在项目管理中创建项目。</p>
      ) : null}

      {actionError !== null ? (
        <p role="alert" className="text-destructive">
          操作失败：{actionErrorText(actionError)}
        </p>
      ) : null}
      {actionMessage ? <p role="status" className="text-sm text-emerald-700">{actionMessage}</p> : null}

      {projectId && loadError !== null ? (
        <p role="alert" className="text-destructive">
          后勤数据加载失败：{describeApiError(loadError).description}{" "}
          <Button type="button" onClick={reload}>
            重试
          </Button>
        </p>
      ) : null}

      {projectId ? (
        <div role="tablist" aria-label="后勤管理分区" className="flex flex-wrap gap-2 border-b pb-2">
          {LOGISTICS_SECTIONS.map((section, index) => (
            <button
              key={section}
              type="button"
              role="tab"
              id={`logistics-tab-${index}`}
              aria-selected={activeSection === section}
              aria-controls="logistics-panel"
              className={`rounded px-3 py-2 text-sm ${
                activeSection === section
                  ? "bg-primary text-primary-foreground"
                  : "bg-muted text-muted-foreground"
              }`}
              onClick={() => setActiveSection(section)}
            >
              {section}
            </button>
          ))}
        </div>
      ) : null}

      {projectId && loadError === null ? (
        <div
          key={projectId}
          role="tabpanel"
          id="logistics-panel"
          aria-labelledby={`logistics-tab-${LOGISTICS_SECTIONS.indexOf(activeSection)}`}
          className="space-y-3"
        >
          {renderSection()}
        </div>
      ) : null}
    </div>
  );
}
