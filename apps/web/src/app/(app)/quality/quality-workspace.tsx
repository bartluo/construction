"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { PageHeader } from "@/components/ui/page-header";
import {
  ApiClientError,
  describeApiError,
  getQualityOverview,
  getQualityStatistics,
  listMaterials,
  listProjects,
  listQualityAcceptances,
  listQualityArchive,
  listQualityChecks,
  listQualityIssues,
  listQualityLots,
  listQualityMaterialChecks,
  listQualityRectifications,
  listQualityReviews,
  listQualityStandards,
  listWbsTasks,
  type Project,
} from "@/lib/api-client";

import { QualityChecksSection, QualityIssuesSection } from "./checks-issues-sections";
import { QualityAcceptanceSection, QualityMaterialChecksSection } from "./material-acceptance-sections";
import {
  QualityArchiveSection,
  QualityOverviewSection,
  QualityStatisticsSection,
} from "./overview-sections";
import {
  QualityRectificationHandlingSection,
  QualityRectificationNoticeSection,
  QualityReviewsSection,
} from "./rectification-sections";
import { QualityLotsSection, QualityStandardsSection } from "./standards-lots-sections";
import {
  emptyQualityData,
  QUALITY_SECTIONS,
  type QualityData,
  type QualitySectionName,
} from "./types";

const FIELD_CLASS = "rounded border px-2 py-1 text-sm";

export function actionErrorText(error: unknown): string {
  if (error instanceof ApiClientError) return describeApiError(error).description;
  if (error instanceof Error) return error.message;
  return describeApiError(error).description;
}

function currentMonth(): string {
  return new Date().toISOString().slice(0, 7);
}

export function QualityWorkspace() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectsLoading, setProjectsLoading] = useState(true);
  const [projectsError, setProjectsError] = useState<unknown>(null);
  const [projectRefresh, setProjectRefresh] = useState(0);
  const [projectId, setProjectId] = useState("");

  const [data, setData] = useState<QualityData>(emptyQualityData);
  const [loading, setLoading] = useState(false);
  const [loadError, setLoadError] = useState<unknown>(null);
  const [refresh, setRefresh] = useState(0);
  const [month, setMonth] = useState(currentMonth);
  const [saving, setSaving] = useState(false);
  const savingRef = useRef(false);
  const [actionError, setActionError] = useState<unknown>(null);
  const [actionMessage, setActionMessage] = useState("");
  const [activeSection, setActiveSection] = useState<QualitySectionName>("质量管理总览");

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
    setData(emptyQualityData);
    setActiveSection("质量管理总览");
    setActionError(null);
    setActionMessage("");
  }, [projectId]);

  useEffect(() => {
    if (!projectId) {
      setData(emptyQualityData);
      setLoading(false);
      setLoadError(null);
      return;
    }
    let current = true;
    setLoading(true);
    setLoadError(null);
    Promise.all([
      getQualityOverview(projectId),
      getQualityStatistics(projectId, month || undefined),
      listQualityStandards(projectId),
      listQualityLots(projectId),
      listQualityChecks(projectId),
      listQualityIssues(projectId),
      listQualityRectifications(projectId),
      listQualityReviews(projectId),
      listQualityMaterialChecks(projectId),
      listQualityAcceptances(projectId),
      listQualityArchive(projectId),
      listWbsTasks(projectId),
      listMaterials(projectId),
    ])
      .then(
        ([
          overview,
          statistics,
          standards,
          lots,
          checks,
          issues,
          rectifications,
          reviews,
          materialChecks,
          acceptances,
          archive,
          wbsTasks,
          materials,
        ]) => {
          if (!current) return;
          setData({
            overview: overview.data,
            statistics: statistics.data,
            standards: standards.data,
            lots: lots.data,
            checks: checks.data,
            issues: issues.data,
            rectifications: rectifications.data,
            reviews: reviews.data,
            materialChecks: materialChecks.data,
            acceptances: acceptances.data,
            archive: archive.data,
            wbsTasks: wbsTasks.data,
            materials: materials.data,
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
      case "质量管理总览":
        return <QualityOverviewSection {...common} data={data} />;
      case "质量标准":
        return <QualityStandardsSection {...common} data={data} onReload={reload} />;
      case "检验批管理":
        return <QualityLotsSection {...common} data={data} onReload={reload} />;
      case "质量检查":
        return <QualityChecksSection {...common} data={data} onReload={reload} />;
      case "质量问题":
        return <QualityIssuesSection {...common} data={data} onReload={reload} />;
      case "整改通知":
        return <QualityRectificationNoticeSection {...common} data={data} onReload={reload} />;
      case "整改处理":
        return <QualityRectificationHandlingSection {...common} data={data} onReload={reload} />;
      case "复查验收":
        return <QualityReviewsSection {...common} data={data} onReload={reload} />;
      case "材料质量检查":
        return <QualityMaterialChecksSection {...common} data={data} onReload={reload} />;
      case "工程质量验收":
        return <QualityAcceptanceSection {...common} data={data} onReload={reload} />;
      case "质量统计":
        return (
          <QualityStatisticsSection
            {...common}
            data={data}
            month={month}
            onMonthChange={setMonth}
          />
        );
      case "质量档案":
        return <QualityArchiveSection {...common} onRefresh={reload} />;
    }
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title="质量管理"
        description="质量标准、检验批、质量检查、质量问题、整改通知与处理、复查验收、材料质量检查、工程质量验收与质量统计"
      />
      <div role="note" className="rounded border border-amber-500 bg-amber-50 p-4 text-sm text-amber-950">
        <strong>演示界面 · 内存存储</strong>
        ：质量标准、检验批、检查记录、质量问题、整改、复查、材料质量检查与验收记录全部保存在服务进程内存中，服务重启后丢失；单据编号由后端生成，统计结果由后端真实计算，前端不构造任何业务数据；页面没有正式身份认证或审批授权，也不能替代法定工程验收手续。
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
            刷新质量数据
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
          质量数据加载失败：{describeApiError(loadError).description}{" "}
          <Button type="button" onClick={reload}>
            重试
          </Button>
        </p>
      ) : null}

      {projectId ? (
        <div role="tablist" aria-label="质量管理分区" className="flex flex-wrap gap-2 border-b pb-2">
          {QUALITY_SECTIONS.map((section, index) => (
            <button
              key={section}
              type="button"
              role="tab"
              id={`quality-tab-${index}`}
              aria-selected={activeSection === section}
              aria-controls="quality-panel"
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
          id="quality-panel"
          aria-labelledby={`quality-tab-${QUALITY_SECTIONS.indexOf(activeSection)}`}
          className="space-y-3"
        >
          {renderSection()}
        </div>
      ) : null}
    </div>
  );
}
