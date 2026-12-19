"use client";

/** 施工日志与现场日报工作台：项目切换、12 分区导航、统一加载/错误/重试与防重复提交。 */

import { useCallback, useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { PageHeader } from "@/components/ui/page-header";
import {
  describeApiError,
  listProjects,
  type Project,
} from "@/lib/api-client";
import {
  getSiteLog,
  getSiteLogStatistics,
  listSiteLogs,
  type SiteLogDetail,
  type SiteLogListQuery,
  type SiteLogPageInfo,
  type SiteLogStatistics,
} from "@/lib/site-log-api";

import {
  SECTION_COMPONENTS,
  SITE_LOG_SECTIONS,
  type Runner,
  type SectionProps,
  type SiteLogListData,
} from "./sections";

const FIELD_CLASS = "rounded border bg-background px-2 py-1 text-sm";
const LIST_LIMIT = 10;

function errorText(error: unknown): string {
  if (error instanceof Error) return error.message;
  return describeApiError(error).description;
}

const DEFAULT_PAGE: SiteLogPageInfo = {
  total: 0,
  page: 1,
  limit: LIST_LIMIT,
  total_pages: 0,
  has_more: false,
  next_cursor: null,
};

async function loadSiteLogData(
  projectId: string,
  selectedId: string,
  focusLogId: string,
  listQuery: SiteLogListQuery,
): Promise<{ detail: SiteLogDetail | null; list: SiteLogListData; statistics: SiteLogStatistics | null }> {
  const [listEnvelope, statisticsEnvelope] = await Promise.all([
    listSiteLogs(projectId, listQuery),
    getSiteLogStatistics(projectId),
  ]);
  const items = listEnvelope.data.items;
  const page: SiteLogPageInfo = {
    total: listEnvelope.page?.total ?? DEFAULT_PAGE.total,
    page: listEnvelope.page?.page ?? DEFAULT_PAGE.page,
    limit: listEnvelope.page?.limit ?? LIST_LIMIT,
    total_pages: listEnvelope.page?.total_pages ?? DEFAULT_PAGE.total_pages,
    has_more: listEnvelope.page?.has_more ?? DEFAULT_PAGE.has_more,
    next_cursor: listEnvelope.page?.next_cursor ?? DEFAULT_PAGE.next_cursor,
  };
  const nextId =
    focusLogId || (selectedId && items.some((item) => item.id === selectedId) ? selectedId : items[0]?.id ?? "");
  const detail = nextId ? (await getSiteLog(projectId, nextId)).data : null;
  return {
    detail,
    list: { items, page },
    statistics: statisticsEnvelope.data,
  };
}

export function SiteLogsWorkspace() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectsLoading, setProjectsLoading] = useState(true);
  const [projectsError, setProjectsError] = useState<unknown>(null);
  const [projectRefresh, setProjectRefresh] = useState(0);
  const [projectId, setProjectId] = useState("");

  const [data, setData] = useState<SiteLogDetail | null>(null);
  const [listData, setListData] = useState<SiteLogListData>({ items: [], page: DEFAULT_PAGE });
  const [statistics, setStatistics] = useState<SiteLogStatistics | null>(null);
  const [listQuery, setListQuery] = useState<SiteLogListQuery>({ page: 1, limit: LIST_LIMIT });
  const [selectedId, setSelectedId] = useState("");
  const [focusLogId, setFocusLogId] = useState("");
  const [loading, setLoading] = useState(false);
  const [loadError, setLoadError] = useState<unknown>(null);
  const [refresh, setRefresh] = useState(0);
  const [saving, setSaving] = useState(false);
  const savingRef = useRef(false);
  const [actionError, setActionError] = useState<unknown>(null);
  const [actionMessage, setActionMessage] = useState("");
  const [activeSection, setActiveSection] = useState<(typeof SITE_LOG_SECTIONS)[number]>(
    "总览",
  );

  useEffect(() => {
    // 来源追溯：安全检查详情「查看施工日志详情」链接携带 ?projectId=...&logId=...，
    // 进入后锁定对应项目和日志，避免落到默认项目或第一页第一条日志。
    if (typeof window === "undefined") return;
    const params = new URLSearchParams(window.location.search);
    const logId = params.get("logId");
    const fromProjectId = params.get("projectId");
    if (fromProjectId) setProjectId(fromProjectId);
    if (logId) {
      setFocusLogId(logId);
      setSelectedId(logId);
      setActiveSection("总览");
    }
  }, []);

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

  // 切换项目时清空旧项目数据与提示，避免跨项目残留。
  useEffect(() => {
    setData(null);
    setListData({ items: [], page: DEFAULT_PAGE });
    setStatistics(null);
    setSelectedId(focusLogId);
    setListQuery({ page: 1, limit: LIST_LIMIT });
    setActiveSection("总览");
    setActionError(null);
    setActionMessage("");
  }, [projectId, focusLogId]);

  useEffect(() => {
    if (!projectId) {
      setData(null);
      setListData({ items: [], page: DEFAULT_PAGE });
      setStatistics(null);
      setLoading(false);
      setLoadError(null);
      return;
    }
    let current = true;
    setLoading(true);
    setLoadError(null);
    loadSiteLogData(projectId, selectedId, focusLogId, listQuery)
      .then((result) => {
        if (!current) return;
        setListData(result.list);
        setStatistics(result.statistics);
        setData(result.detail);
        if (result.list.items.length > 0 && result.detail && result.detail.id !== selectedId) {
          setSelectedId(result.detail.id);
        }
      })
      .catch((cause: unknown) => {
        if (current) setLoadError(cause);
      })
      .finally(() => {
        if (current) setLoading(false);
      });
    return () => {
      current = false;
    };
  }, [projectId, refresh, selectedId, focusLogId, listQuery]);

  const reload = useCallback(() => setRefresh((value) => value + 1), []);

  /** 防重复提交：同时只允许一个写操作在途，成功后统一刷新项目数据。 */
  const run: Runner = useCallback(
    async (task) => {
      if (savingRef.current) return;
      savingRef.current = true;
      setSaving(true);
      setActionError(null);
      setActionMessage("");
      try {
        await task();
        setActionMessage("操作成功，数据已刷新。");
        reload();
      } catch (cause: unknown) {
        setActionError(cause);
      } finally {
        savingRef.current = false;
        setSaving(false);
      }
    },
    [reload],
  );

  const selectedProject = projects.find((item) => item.id === projectId);
  const common: SectionProps = {
    projectId,
    data,
    list: listData,
    statistics,
    listQuery,
    onListQueryChange: (patch) =>
      setListQuery((current) => ({ ...current, ...patch })),
    onSelectLog: (id) => setSelectedId(id),
    saving,
    loading,
    error: loadError,
    onRetry: reload,
    onRefresh: reload,
    run,
  };
  const ActiveSection = SECTION_COMPONENTS[activeSection];

  return (
    <div className="space-y-5">
      <PageHeader
        title="施工日志与现场日报"
        description="施工日志登记、状态流转、质量安全、现场协调、附件管理与统计分析"
      />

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
                {`${item.name}（${item.code}）`}
              </option>
            ))}
          </select>
        </label>
        {selectedProject ? (
          <span aria-label="当前项目" className="text-sm text-muted-foreground">
            {`${selectedProject.name}（${selectedProject.code}）`}
          </span>
        ) : null}
        <Button
          type="button"
          variant="outline"
          disabled={saving}
          onClick={() => setProjectRefresh((value) => value + 1)}
        >
          刷新项目
        </Button>
        {projectId ? (
          <Button type="button" variant="outline" disabled={loading || saving} onClick={reload}>
            {loading ? "刷新中…" : "刷新数据"}
          </Button>
        ) : null}
        {saving ? <span role="status">正在提交…</span> : null}
      </div>

      {projectsLoading ? <p role="status">正在加载项目列表…</p> : null}
      {projectsError !== null ? (
        <p role="alert" className="text-destructive">
          项目列表加载失败：{errorText(projectsError)}{" "}
          <Button
            type="button"
            disabled={saving}
            onClick={() => setProjectRefresh((value) => value + 1)}
          >
            重试
          </Button>
        </p>
      ) : null}
      {!projectsLoading && projectsError === null && projects.length === 0 ? (
        <p className="text-sm text-muted-foreground">暂无项目，请先在项目管理中创建项目。</p>
      ) : null}

      {actionError !== null ? (
        <p role="alert" className="text-destructive">
          操作失败：{errorText(actionError)}
        </p>
      ) : null}
      {actionMessage ? (
        <p role="status" className="text-sm text-emerald-700">
          {actionMessage}
        </p>
      ) : null}

      {projectId && loadError !== null ? (
        <p role="alert" className="text-destructive">
          施工日志数据加载失败：{errorText(loadError)}{" "}
          <Button type="button" disabled={saving} onClick={reload}>
            重试
          </Button>
        </p>
      ) : null}

      {projectId ? (
        <div
          role="tablist"
          aria-label="施工日志与现场日报分区"
          className="flex flex-wrap gap-2 border-b pb-2"
        >
          {SITE_LOG_SECTIONS.map((section, index) => (
            <button
              key={section}
              type="button"
              role="tab"
              aria-label={section}
              id={`site-log-tab-${index}`}
              aria-selected={activeSection === section}
              aria-controls="site-log-panel"
              disabled={saving}
              className={`rounded px-3 py-2 text-sm disabled:opacity-50 ${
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

      {projectId && loading ? <p role="status">正在加载施工日志…</p> : null}

      {projectId && !loading && loadError === null ? (
        <div
          key={`${projectId}-${activeSection}`}
          role="tabpanel"
          id="site-log-panel"
          aria-labelledby={`site-log-tab-${SITE_LOG_SECTIONS.indexOf(activeSection)}`}
          className="space-y-3"
        >
          <ActiveSection {...common} />
        </div>
      ) : null}
    </div>
  );
}
