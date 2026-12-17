"use client";

/** 工程计量、结算与支付申请工作台：项目切换、14 分区导航、统一加载/错误/重试与防重复提交。 */

import { useCallback, useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { PageHeader } from "@/components/ui/page-header";
import {
  describeApiError,
  listProjects,
  type ApiEnvelope,
  type Project,
} from "@/lib/api-client";
import {
  getSettlementStatistics,
  getSettlementWarnings,
  listAdvances,
  listInvoices,
  listMeasurementItems,
  listMeasurements,
  listPayments,
  listRetentions,
  listReleases,
  listSettlementEvents,
  listSettlements,
} from "@/lib/settlement-api";

import {
  emptySettlementData,
  SECTION_COMPONENTS,
  SETTLEMENT_SECTIONS,
  type Runner,
  type SettlementData,
  type SettlementSection,
} from "./sections";

const FIELD_CLASS = "rounded border bg-background px-2 py-1 text-sm";
const PAGE_LIMIT = 100;

function errorText(error: unknown): string {
  if (error instanceof Error) return error.message;
  return describeApiError(error).description;
}

/** 逐页拉取，避免工作台聚合数据被分页截断。 */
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

async function loadSettlementData(projectId: string): Promise<SettlementData> {
  const [items, measurements, advances, retentions, settlements, invoices, payments, statistics, warnings, events] =
    await Promise.all([
      loadAll((page) => listMeasurementItems(projectId, { page, limit: PAGE_LIMIT })),
      loadAll((page) => listMeasurements(projectId, { page, limit: PAGE_LIMIT })),
      loadAll((page) => listAdvances(projectId, { page, limit: PAGE_LIMIT })),
      loadAll((page) => listRetentions(projectId, { page, limit: PAGE_LIMIT })),
      loadAll((page) => listSettlements(projectId, { page, limit: PAGE_LIMIT })),
      loadAll((page) => listInvoices(projectId, { page, limit: PAGE_LIMIT })),
      loadAll((page) => listPayments(projectId, { page, limit: PAGE_LIMIT })),
      getSettlementStatistics(projectId).then((envelope) => envelope.data),
      getSettlementWarnings(projectId).then((envelope) => envelope.data),
      listSettlementEvents(projectId).then((envelope) => envelope.data),
    ]);

  // 保证金返还记录挂在政策下，按政策 ID 拉取后展平。
  const releases = (
    await Promise.all(
      retentions.map((policy) =>
        loadAll((page) => listReleases(projectId, policy.id, { page, limit: PAGE_LIMIT })),
      ),
    )
  ).flat();

  return {
    items,
    measurements,
    advances,
    retentions,
    releases,
    settlements,
    invoices,
    payments,
    statistics,
    warnings,
    events,
  };
}

export function SettlementWorkspace() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectsLoading, setProjectsLoading] = useState(true);
  const [projectsError, setProjectsError] = useState<unknown>(null);
  const [projectRefresh, setProjectRefresh] = useState(0);
  const [projectId, setProjectId] = useState("");

  const [data, setData] = useState<SettlementData>(emptySettlementData);
  const [loading, setLoading] = useState(false);
  const [loadError, setLoadError] = useState<unknown>(null);
  const [refresh, setRefresh] = useState(0);
  const [saving, setSaving] = useState(false);
  const savingRef = useRef(false);
  const [actionError, setActionError] = useState<unknown>(null);
  const [actionMessage, setActionMessage] = useState("");
  const [activeSection, setActiveSection] = useState<SettlementSection>("结算总览");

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
    setData(emptySettlementData);
    setActiveSection("结算总览");
    setActionError(null);
    setActionMessage("");
  }, [projectId]);

  useEffect(() => {
    if (!projectId) {
      setData(emptySettlementData);
      setLoading(false);
      setLoadError(null);
      return;
    }
    let current = true;
    setLoading(true);
    setLoadError(null);
    loadSettlementData(projectId)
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
  const common = {
    projectId,
    data,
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
        title="工程计量、结算与支付申请管理"
        description="计量清单、计量申报、现场核实、工程量确认、进度款结算、预付款、质量保证金、发票登记、支付申请与支付登记"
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
            {loading ? "刷新中…" : "刷新结算数据"}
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
          结算数据加载失败：{errorText(loadError)}{" "}
          <Button type="button" disabled={saving} onClick={reload}>
            重试
          </Button>
        </p>
      ) : null}

      {projectId ? (
        <div
          role="tablist"
          aria-label="工程结算管理分区"
          className="flex flex-wrap gap-2 border-b pb-2"
        >
          {SETTLEMENT_SECTIONS.map((section, index) => (
            <button
              key={section}
              type="button"
              role="tab"
              aria-label={section}
              id={`settlement-tab-${index}`}
              aria-selected={activeSection === section}
              aria-controls="settlement-panel"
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

      {projectId && loading ? <p role="status">正在加载结算数据…</p> : null}

      {projectId && !loading && loadError === null ? (
        <div
          key={`${projectId}-${activeSection}`}
          role="tabpanel"
          id="settlement-panel"
          aria-labelledby={`settlement-tab-${SETTLEMENT_SECTIONS.indexOf(activeSection)}`}
          className="space-y-3"
        >
          <ActiveSection {...common} />
        </div>
      ) : null}
    </div>
  );
}
