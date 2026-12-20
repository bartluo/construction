"use client";

/** 工程变更与现场签证工作台：项目切换、12 分区导航、统一加载/错误/重试与防重复提交。 */

import { useCallback, useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { PageHeader } from "@/components/ui/page-header";
import {
  getChangeWarnings,
  getImplementation,
  listAssessments,
  listChangeEvents,
  listChangeRecords,
  listCostLinks,
  listCosts,
  listImpacts,
  listQuantities,
  listVisitRecords,
} from "@/lib/change-api";
import {
  describeApiError,
  listProjects,
  type ApiEnvelope,
  type Project,
} from "@/lib/api-client";

import { SECTION_COMPONENTS } from "./sections";
import {
  CHANGE_SECTIONS,
  emptyChangeData,
  type ChangeData,
  type ChangeSectionName,
  type RunAction,
} from "./types";

const FIELD_CLASS = "rounded border bg-background px-2 py-1 text-sm";
const PAGE_LIMIT = 100;

function errorText(error: unknown): string {
  if (error instanceof Error) return error.message;
  return describeApiError(error).description;
}

/** 逐页拉取，直到取满或不再返回记录，避免工作台聚合数据被默认分页截断。 */
async function loadAll<T>(
  fetchPage: (page: number) => Promise<ApiEnvelope<T[]>>,
): Promise<T[]> {
  const items: T[] = [];
  for (let page = 1; page <= 50; page += 1) {
    const envelope = await fetchPage(page);
    items.push(...envelope.data);
    if (envelope.data.length < PAGE_LIMIT) break;
  }
  return items;
}

async function loadChangeData(projectId: string): Promise<ChangeData> {
  const [changes, visits, quantities, costs, impacts, events, costLinks, warnings] =
    await Promise.all([
      loadAll((page) => listChangeRecords(projectId, { page, limit: PAGE_LIMIT })),
      loadAll((page) => listVisitRecords(projectId, { page, limit: PAGE_LIMIT })),
      loadAll((page) => listQuantities(projectId, { page, limit: PAGE_LIMIT })),
      loadAll((page) => listCosts(projectId, { page, limit: PAGE_LIMIT })),
      loadAll((page) => listImpacts(projectId, { page, limit: PAGE_LIMIT })),
      listChangeEvents(projectId).then((envelope) => envelope.data),
      listCostLinks(projectId).then((envelope) => envelope.data),
      getChangeWarnings(projectId).then((envelope) => envelope.data),
    ]);

  // 评估记录挂在变更下，按变更 ID 逐个拉取后展平。
  const assessments = (
    await Promise.all(
      changes.map((change) =>
        listAssessments(projectId, change.id).then((envelope) => envelope.data),
      ),
    )
  ).flat();

  // 实施记录仅已批准及之后的变更存在，未登记时后端返回 null。
  const implementations = (
    await Promise.all(
      changes.map((change) =>
        getImplementation(projectId, change.id)
          .then((envelope) => envelope.data)
          .catch(() => null),
      ),
    )
  ).flatMap((record) => (record ? [record] : []));

  return {
    changes,
    visits,
    assessments,
    quantities,
    costs,
    impacts,
    implementations,
    events,
    costLinks,
    warnings,
  };
}

export function ChangeWorkspace() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectsLoading, setProjectsLoading] = useState(true);
  const [projectsError, setProjectsError] = useState<unknown>(null);
  const [projectRefresh, setProjectRefresh] = useState(0);
  const [projectId, setProjectId] = useState("");

  const [data, setData] = useState<ChangeData>(emptyChangeData);
  const [loading, setLoading] = useState(false);
  const [loadError, setLoadError] = useState<unknown>(null);
  const [refresh, setRefresh] = useState(0);
  const [saving, setSaving] = useState(false);
  const savingRef = useRef(false);
  const [actionError, setActionError] = useState<unknown>(null);
  const [actionMessage, setActionMessage] = useState("");
  const [activeSection, setActiveSection] = useState<ChangeSectionName>("变更总览");
  // 深链 ?changeId=：进入关联资料区并定位目标变更；目标不存在时由分区明确提示。
  const [focusChangeId, setFocusChangeId] = useState("");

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

  // 深链 ?projectId=&changeId=：进入后锁定目标项目并定位该变更的关联资料证据区。
  const deepLinkProjectId = useRef("");
  useEffect(() => {
    if (typeof window === "undefined") return;
    const params = new URLSearchParams(window.location.search);
    const changeId = params.get("changeId");
    const fromProjectId = params.get("projectId");
    if (fromProjectId) {
      deepLinkProjectId.current = fromProjectId;
      setProjectId(fromProjectId);
    }
    if (changeId) {
      setFocusChangeId(changeId);
      setActiveSection("关联资料与归档");
    }
  }, []);

  // 切换项目时清空旧项目数据与提示，避免跨项目残留；深链目标属于当前项目时保留定位。
  useEffect(() => {
    setData(emptyChangeData);
    setActionError(null);
    setActionMessage("");
    if (deepLinkProjectId.current && projectId && projectId !== deepLinkProjectId.current) {
      setFocusChangeId("");
      setActiveSection("变更总览");
    }
  }, [projectId]);

  useEffect(() => {
    if (!projectId) {
      setData(emptyChangeData);
      setLoading(false);
      setLoadError(null);
      return;
    }
    let current = true;
    setLoading(true);
    setLoadError(null);
    loadChangeData(projectId)
      .then((result) => {
        if (current) setData(result);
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
  }, [projectId, refresh]);

  const reload = useCallback(() => setRefresh((value) => value + 1), []);

  /** 防重复提交：同时只允许一个写操作在途，成功后统一刷新项目数据。 */
  const run: RunAction = useCallback(
    async (action, message = "") => {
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
      } catch (cause: unknown) {
        setActionError(cause);
        return false;
      } finally {
        savingRef.current = false;
        setSaving(false);
      }
    },
    [reload],
  );

  const selectedProject = projects.find((item) => item.id === projectId);
  const common = {
    projectId,
    data,
    saving,
    loading,
    error: loadError,
    onRetry: reload,
    run,
    focusChangeId,
  };
  const ActiveSection = SECTION_COMPONENTS[activeSection];

  return (
    <div className="space-y-5">
      <PageHeader
        title="工程变更与现场签证管理"
        description="变更申请、技术评估、审批、现场签证、工程量确认、费用测算、进度影响、实施跟踪、归档与统计"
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
            {loading ? "刷新中…" : "刷新变更数据"}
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
          变更数据加载失败：{errorText(loadError)}{" "}
          <Button type="button" disabled={saving} onClick={reload}>
            重试
          </Button>
        </p>
      ) : null}

      {projectId ? (
        <div
          role="tablist"
          aria-label="变更签证管理分区"
          className="flex flex-wrap gap-2 border-b pb-2"
        >
          {CHANGE_SECTIONS.map((section, index) => (
            <button
              key={section}
              type="button"
              role="tab"
              aria-label={section}
              id={`change-tab-${index}`}
              aria-selected={activeSection === section}
              aria-controls="change-panel"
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

      {projectId && loading ? <p role="status">正在加载变更数据…</p> : null}

      {projectId && !loading && loadError === null ? (
        <div
          key={`${projectId}-${activeSection}`}
          role="tabpanel"
          id="change-panel"
          aria-labelledby={`change-tab-${CHANGE_SECTIONS.indexOf(activeSection)}`}
          className="space-y-3"
        >
          <ActiveSection {...common} />
        </div>
      ) : null}
    </div>
  );
}
