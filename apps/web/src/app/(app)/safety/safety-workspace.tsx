"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { PageHeader } from "@/components/ui/page-header";
import {
  ApiClientError,
  describeApiError,
  getSafetyOverview,
  getSafetyStatistics,
  listProjects,
  listSafetyDrills,
  listSafetyEvents,
  listSafetyHazards,
  listSafetyInspectionPlans,
  listSafetyInspections,
  listSafetyIssues,
  listSafetyMonitorings,
  listSafetyRectifications,
  listSafetyReviews,
  listSafetyRisks,
  listSafetySchemes,
  listSafetyTrainings,
  listWbsTasks,
  type Project,
} from "@/lib/api-client";
import { listSiteLogs } from "@/lib/site-log-api";

import { SafetyInspectionsSection, SafetyIssuesSection, SafetyRectificationHandlingSection, SafetyRectificationNoticeSection, SafetyReviewsSection } from "./inspections-issues-sections";
import {
  SafetyArchiveSection,
  SafetyOverviewSection,
  SafetyStatisticsSection,
} from "./overview-sections";
import { SafetyHazardsSection, SafetyRisksSection } from "./risks-hazards-sections";
import {
  SafetyDrillsSection,
  SafetyEventsSection,
  SafetyMonitoringsSection,
  SafetySchemesSection,
  SafetyTrainingsSection,
} from "./schemes-monitoring-others-sections";
import { emptySafetyData, SAFETY_SECTIONS, type SafetyData, type SafetySectionName } from "./types";

const FIELD_CLASS = "rounded border px-2 py-1 text-sm";

export function actionErrorText(error: unknown): string {
  if (error instanceof ApiClientError) return describeApiError(error).description;
  if (error instanceof Error) return error.message;
  return describeApiError(error).description;
}

function currentMonth(): string {
  return new Date().toISOString().slice(0, 7);
}

export function SafetyWorkspace() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectsLoading, setProjectsLoading] = useState(true);
  const [projectsError, setProjectsError] = useState<unknown>(null);
  const [projectRefresh, setProjectRefresh] = useState(0);
  const [projectId, setProjectId] = useState("");

  const [data, setData] = useState<SafetyData>(emptySafetyData);
  const [loading, setLoading] = useState(false);
  const [loadError, setLoadError] = useState<unknown>(null);
  const [refresh, setRefresh] = useState(0);
  const [month, setMonth] = useState(currentMonth);
  const [saving, setSaving] = useState(false);
  const savingRef = useRef(false);
  const [actionError, setActionError] = useState<unknown>(null);
  const [actionMessage, setActionMessage] = useState("");
  const [activeSection, setActiveSection] = useState<SafetySectionName>("安全总览");
  const [focusInspectionId, setFocusInspectionId] = useState<string | null>(null);
  const [focusIssueId, setFocusIssueId] = useState<string | null>(null);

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

  // 切换项目：清空旧数据、回到总览，避免上一项目数据残留。
  useEffect(() => {
    setData(emptySafetyData);
    setActiveSection("安全总览");
    setActionError(null);
    setActionMessage("");
  }, [projectId]);

  useEffect(() => {
    if (!projectId) {
      setData(emptySafetyData);
      setLoading(false);
      setLoadError(null);
      return;
    }
    let current = true;
    setLoading(true);
    setLoadError(null);
    Promise.all([
      getSafetyOverview(projectId),
      getSafetyStatistics(projectId, month || undefined),
      listSafetyRisks(projectId),
      listSafetyHazards(projectId),
      listSafetyInspections(projectId),
      listSafetyInspectionPlans(projectId),
      listSafetyIssues(projectId),
      listSafetyRectifications(projectId),
      listSafetyReviews(projectId),
      listSafetySchemes(projectId),
      listSafetyMonitorings(projectId),
      listSafetyTrainings(projectId),
      listSafetyDrills(projectId),
      listSafetyEvents(projectId),
      listWbsTasks(projectId),
      listSiteLogs(projectId, { page: 1, limit: 100 }),
    ])
      .then(
        ([
          overview,
          statistics,
          risks,
          hazards,
          inspections,
          inspectionPlans,
          issues,
          rectifications,
          reviews,
          schemes,
          monitorings,
          trainings,
          drills,
          events,
          wbsTasks,
          siteLogs,
        ]) => {
          if (!current) return;
          setData({
            overview: overview.data,
            statistics: statistics.data,
            risks: risks.data,
            hazards: hazards.data,
            inspections: inspections.data,
            inspectionPlans: inspectionPlans.data,
            issues: issues.data,
            rectifications: rectifications.data,
            reviews: reviews.data,
            schemes: schemes.data,
            monitorings: monitorings.data,
            trainings: trainings.data,
            drills: drills.data,
            events: events.data,
            wbsTasks: wbsTasks.data,
            siteLogs: siteLogs.data.items,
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
  }, [projectId, month, refresh]);

  // 深链定位：来源施工日志携带 issueId 时直接定位安全隐患详情；
  // 安全检查详情携带 inspectionId 时定位对应安全检查记录。
  useEffect(() => {
    if (!projectId) return;
    const focusIssue = new URLSearchParams(window.location.search).get("issueId");
    if (focusIssue) {
      setActiveSection("安全隐患");
      setFocusIssueId(focusIssue);
      return;
    }
    const focus = new URLSearchParams(window.location.search).get("inspectionId");
    if (!focus) return;
    setActiveSection("安全检查");
    setFocusInspectionId(focus);
  }, [projectId]);

  const reload = useCallback(() => setRefresh((value) => value + 1), []);

  // 重复提交防护：同一时刻只允许一个写操作在途。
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
      case "安全总览":
        return <SafetyOverviewSection {...common} data={data} onReload={reload} />;
      case "安全风险辨识":
        return <SafetyRisksSection {...common} data={data} onReload={reload} />;
      case "危险源台账":
        return <SafetyHazardsSection {...common} data={data} onReload={reload} />;
      case "安全检查":
        return (
          <SafetyInspectionsSection
            {...common}
            data={data}
            onReload={reload}
            initialInspectionId={focusInspectionId}
          />
        );
      case "安全隐患":
        return (
          <SafetyIssuesSection
            {...common}
            data={data}
            onReload={reload}
            initialIssueId={focusIssueId}
          />
        );
      case "整改通知":
        return <SafetyRectificationNoticeSection {...common} data={data} onReload={reload} />;
      case "整改处理":
        return <SafetyRectificationHandlingSection {...common} data={data} onReload={reload} />;
      case "复查验收":
        return <SafetyReviewsSection {...common} data={data} onReload={reload} />;
      case "专项施工方案":
        return <SafetySchemesSection {...common} data={data} onReload={reload} />;
      case "危大工程监测":
        return <SafetyMonitoringsSection {...common} data={data} onReload={reload} />;
      case "安全教育培训":
        return <SafetyTrainingsSection {...common} data={data} onReload={reload} />;
      case "应急演练":
        return <SafetyDrillsSection {...common} data={data} onReload={reload} />;
      case "安全事件":
        return <SafetyEventsSection {...common} data={data} onReload={reload} />;
      case "安全统计":
        return (
          <SafetyStatisticsSection
            {...common}
            data={data}
            onReload={reload}
            month={month}
            onMonthChange={setMonth}
          />
        );
      case "安全档案":
        return <SafetyArchiveSection {...common} data={data} onReload={reload} />;
    }
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title="安全管理"
        description="安全风险辨识、危险源台账、安全检查、安全隐患、整改与复查、专项施工方案、危大工程监测、教育培训、应急演练、安全事件、安全统计与档案"
      />
      <div role="note" className="rounded border border-amber-500 bg-amber-50 p-4 text-sm text-amber-950">
        <strong>演示界面 · 内存存储</strong>
        ：风险、危险源、检查、隐患、整改、复查、方案、监测、培训、演练与事件记录全部保存在服务进程内存中，服务重启后丢失；单据编号与统计结果由后端真实计算，前端不构造任何业务数据；页面没有正式身份认证或审批授权，内部审查、监测预警与事件登记均不替代法定审批、专家论证、主管部门审查、专业监测或法定事故报告流程。
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <label className="text-sm">
          选择项目
          <select
            aria-label="选择项目"
            className={`${FIELD_CLASS} ml-2`}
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
            刷新安全数据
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
          安全数据加载失败：{describeApiError(loadError).description}{" "}
          <Button type="button" onClick={reload}>
            重试
          </Button>
        </p>
      ) : null}

      {projectId ? (
        <div role="tablist" aria-label="安全管理分区" className="flex flex-wrap gap-2 border-b pb-2">
          {SAFETY_SECTIONS.map((section, index) => (
            <button
              key={section}
              type="button"
              role="tab"
              id={`safety-tab-${index}`}
              aria-selected={activeSection === section}
              aria-controls="safety-panel"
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
          key={`${projectId}-${activeSection}`}
          role="tabpanel"
          id="safety-panel"
          aria-labelledby={`safety-tab-${SAFETY_SECTIONS.indexOf(activeSection)}`}
          className="space-y-3"
        >
          {renderSection()}
        </div>
      ) : null}
    </div>
  );
}
