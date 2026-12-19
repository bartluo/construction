"use client";

/** 工程试验与检测管理工作台：项目切换、12 分区导航、统一加载/错误/重试与防重复提交。 */

import { useCallback, useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { PageHeader } from "@/components/ui/page-header";
import { describeApiError, listProjects, type Project } from "@/lib/api-client";
import {
  getTestingStatistics,
  listTestingPlans,
  type TestingListQuery,
  type TestingStatistics,
} from "@/lib/testing-api";

import {
  SECTION_COMPONENTS,
  TESTING_SECTIONS,
  type Runner,
  type SectionProps,
  type TestingListData,
} from "./sections";

const FIELD_CLASS = "rounded border bg-background px-2 py-1 text-sm";
const LIST_LIMIT = 10;

function errorText(error: unknown): string {
  if (error instanceof Error) return error.message;
  return describeApiError(error).description;
}

const DEFAULT_PAGE = {
  total: 0,
  page: 1,
  limit: LIST_LIMIT,
  total_pages: 0,
  has_more: false,
  next_cursor: null as string | null,
};

async function loadTestingData(
  projectId: string,
  listQuery: TestingListQuery,
): Promise<{ list: TestingListData; statistics: TestingStatistics | null }> {
  const [listEnvelope, statisticsEnvelope] = await Promise.all([
    listTestingPlans(projectId, listQuery),
    getTestingStatistics(projectId),
  ]);
  const items = listEnvelope.data.items;
  const page = {
    total: listEnvelope.page?.total ?? DEFAULT_PAGE.total,
    page: listEnvelope.page?.page ?? DEFAULT_PAGE.page,
    limit: listEnvelope.page?.limit ?? LIST_LIMIT,
    total_pages: listEnvelope.page?.total_pages ?? DEFAULT_PAGE.total_pages,
    has_more: listEnvelope.page?.has_more ?? DEFAULT_PAGE.has_more,
    next_cursor: listEnvelope.page?.next_cursor ?? DEFAULT_PAGE.next_cursor,
  };
  return { list: { items, page }, statistics: statisticsEnvelope.data };
}

function readDeepLink(): { section: string | null; sampleId: string | null } {
  if (typeof window === "undefined") return { section: null, sampleId: null };
  const params = new URLSearchParams(window.location.search);
  return { section: params.get("section"), sampleId: params.get("sampleId") };
}

export function TestingWorkspace() {
  const [deepLink] = useState(readDeepLink);
  const linkedSection = TESTING_SECTIONS.find((section) => section === deepLink.section);
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectsLoading, setProjectsLoading] = useState(true);
  const [projectsError, setProjectsError] = useState<unknown>(null);
  const [projectRefresh, setProjectRefresh] = useState(0);
  const [projectId, setProjectId] = useState("");

  const [listData, setListData] = useState<TestingListData>({
    items: [],
    page: DEFAULT_PAGE,
  });
  const [statistics, setStatistics] = useState<TestingStatistics | null>(null);
  const [listQuery, setListQuery] = useState<TestingListQuery>({
    page: 1,
    limit: LIST_LIMIT,
  });
  const [loading, setLoading] = useState(false);
  const [loadError, setLoadError] = useState<unknown>(null);
  const [refresh, setRefresh] = useState(0);
  const [saving, setSaving] = useState(false);
  const savingRef = useRef(false);
  const [actionError, setActionError] = useState<unknown>(null);
  const [actionMessage, setActionMessage] = useState("");
  const [activeSection, setActiveSection] = useState<(typeof TESTING_SECTIONS)[number]>(
    linkedSection ?? "试验检测总览",
  );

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
    setListData({ items: [], page: DEFAULT_PAGE });
    setStatistics(null);
    setListQuery({ page: 1, limit: LIST_LIMIT });
    setActiveSection(linkedSection ?? "试验检测总览");
    setActionError(null);
    setActionMessage("");
  }, [projectId, linkedSection]);

  useEffect(() => {
    if (!projectId) {
      setListData({ items: [], page: DEFAULT_PAGE });
      setStatistics(null);
      setLoading(false);
      setLoadError(null);
      return;
    }
    let current = true;
    setLoading(true);
    setLoadError(null);
    loadTestingData(projectId, listQuery)
      .then((result) => {
        if (!current) return;
        setListData(result.list);
        setStatistics(result.statistics);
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
  }, [projectId, refresh, listQuery]);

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
    list: listData,
    statistics,
    listQuery,
    onListQueryChange: (patch) =>
      setListQuery((current) => ({ ...current, ...patch })),
    saving,
    loading,
    error: loadError,
    onRetry: reload,
    onRefresh: reload,
    run,
    highlightSampleId: deepLink.sampleId,
  };
  const ActiveSection = SECTION_COMPONENTS[activeSection];

  return (
    <div className="space-y-5">
      <PageHeader
        title="工程试验与检测管理"
        description="试验计划、检测项目与标准、取样送检、检测报告、结果判定、不合格处理、复检闭环与统计分析"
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
          试验检测数据加载失败：{errorText(loadError)}{" "}
          <Button type="button" disabled={saving} onClick={reload}>
            重试
          </Button>
        </p>
      ) : null}

      {projectId ? (
        <div
          role="tablist"
          aria-label="工程试验与检测管理分区"
          className="flex flex-wrap gap-2 border-b pb-2"
        >
          {TESTING_SECTIONS.map((section, index) => (
            <button
              key={section}
              type="button"
              role="tab"
              aria-label={section}
              id={`testing-tab-${index}`}
              aria-selected={activeSection === section}
              aria-controls="testing-panel"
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

      {projectId && loading ? <p role="status">正在加载试验检测数据…</p> : null}

      {projectId && !loading && loadError === null ? (
        <div
          key={`${projectId}-${activeSection}`}
          role="tabpanel"
          id="testing-panel"
          aria-labelledby={`testing-tab-${TESTING_SECTIONS.indexOf(activeSection)}`}
          className="space-y-3"
        >
          <ActiveSection {...common} />
        </div>
      ) : null}
    </div>
  );
}
