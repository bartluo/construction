"use client";

/** 分包合同与履约管理工作台：项目切换、12 个业务分区、统一加载/错误/重试与防重复提交。 */

import { useCallback, useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { PageHeader } from "@/components/ui/page-header";
import {
  describeApiError,
  getSubcontractArchive,
  getSubcontractContractTotals,
  getSubcontractOverview,
  getSubcontractStatistics,
  listProjects,
  listSubcontractCertificates,
  listSubcontractChanges,
  listSubcontractEntries,
  listSubcontractEvaluations,
  listSubcontractEvents,
  listSubcontractExits,
  listSubcontractIssueLinks,
  listSubcontractItems,
  listSubcontractLaborLinks,
  listSubcontractMeasurements,
  listSubcontractParties,
  listSubcontractPayments,
  listSubcontractRelations,
  listSubcontractWarnings,
  listSubcontractContracts,
  type Project,
  type SubcontractItem,
} from "@/lib/api-client";

import {
  SubcontractCertificateSection,
  SubcontractChangeSection,
  SubcontractContractSection,
  SubcontractEntryExitSection,
  SubcontractEvaluationArchiveSection,
  SubcontractItemSection,
  SubcontractMeasurementDeclareSection,
  SubcontractMeasurementReviewSection,
  SubcontractOverviewSection,
  SubcontractPartySection,
  SubcontractPaymentSection,
  SubcontractWarningSection,
} from "./sections";
import {
  SUBCONTRACT_SECTIONS,
  emptySubcontractData,
  type RunAction,
  type SubcontractData,
  type SubcontractSectionName,
} from "./types";

const FIELD_CLASS = "rounded border bg-background px-2 py-1 text-sm";

function errorText(error: unknown): string {
  if (error instanceof Error) return error.message;
  return describeApiError(error).description;
}

export function SubcontractWorkspace() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectsLoading, setProjectsLoading] = useState(true);
  const [projectsError, setProjectsError] = useState<unknown>(null);
  const [projectRefresh, setProjectRefresh] = useState(0);
  const [projectId, setProjectId] = useState("");

  const [data, setData] = useState<SubcontractData>(emptySubcontractData);
  const [loading, setLoading] = useState(false);
  const [loadError, setLoadError] = useState<unknown>(null);
  const [refresh, setRefresh] = useState(0);
  const [saving, setSaving] = useState(false);
  const savingRef = useRef(false);
  const [actionError, setActionError] = useState<unknown>(null);
  const [actionMessage, setActionMessage] = useState("");
  const [activeSection, setActiveSection] = useState<SubcontractSectionName>("分包总览");
  const [focusRelationId, setFocusRelationId] = useState("");
  // 深链带来的项目 ID 只用于首次定位，不作为「用户切换项目」处理。
  const deepLinkProjectId = useRef("");

  useEffect(() => {
    // 来源追溯：施工日志详情「分包履约记录」链接携带 ?projectId=...&relationId=...，
    // 进入后锁定对应项目并定位履约记录证据区，避免落到默认项目或第一条记录。
    if (typeof window === "undefined") return;
    const params = new URLSearchParams(window.location.search);
    const relationId = params.get("relationId");
    const fromProjectId = params.get("projectId");
    if (fromProjectId) {
      deepLinkProjectId.current = fromProjectId;
      setProjectId(fromProjectId);
    }
    if (relationId) {
      setFocusRelationId(relationId);
      setActiveSection("履约评价与档案");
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

  // 切换项目时先清空旧数据和提示，避免跨项目残留；深链定位也随之失效。
  // 首次赋值（空串 → 项目）不清空，否则会抹掉 URL 深链定位到的分区和履约记录。
  const previousProjectId = useRef<string | null>(null);
  useEffect(() => {
    // 首次赋值项目（含 URL 深链指定项目）只记录基线，不按「切换项目」清空，
    // 否则会抹掉深链定位到的分区和履约记录；之后用户切换项目才清空。
    if (previousProjectId.current === null) {
      previousProjectId.current = projectId;
      return;
    }
    if (deepLinkProjectId.current === projectId) return;
    if (previousProjectId.current === projectId) return;
    previousProjectId.current = projectId;
    setData(emptySubcontractData);
    setActiveSection("分包总览");
    setFocusRelationId("");
    setActionError(null);
    setActionMessage("");
  }, [projectId]);

  useEffect(() => {
    if (!projectId) {
      setData(emptySubcontractData);
      setLoading(false);
      setLoadError(null);
      return;
    }
    let current = true;
    setLoading(true);
    setLoadError(null);
    Promise.all([
      getSubcontractOverview(projectId),
      getSubcontractStatistics(projectId),
      listSubcontractWarnings(projectId),
      listSubcontractEvents(projectId),
      listSubcontractParties(projectId),
      listSubcontractCertificates(projectId),
      listSubcontractContracts(projectId),
      listSubcontractChanges(projectId),
      listSubcontractEntries(projectId),
      listSubcontractExits(projectId),
      listSubcontractMeasurements(projectId),
      listSubcontractPayments(projectId),
      listSubcontractRelations(projectId),
      listSubcontractIssueLinks(projectId),
      listSubcontractLaborLinks(projectId),
      listSubcontractEvaluations(projectId),
    ])
      .then(
        async ([
          overview,
          statistics,
          warnings,
          events,
          parties,
          certificates,
          contracts,
          changes,
          entries,
          exits,
          measurements,
          payments,
          relations,
          issueLinks,
          laborLinks,
          evaluations,
        ]) => {
          const partyId = parties.data[0]?.id;
          const contractId = contracts.data[0]?.id;
          // 档案、合同汇总和清单依赖前一批结果，拿到单位/合同后并发加载。
          const [archiveResult, totalsResult, itemsResult] = await Promise.all([
            partyId ? getSubcontractArchive(projectId, partyId) : Promise.resolve(null),
            contractId ? getSubcontractContractTotals(projectId, contractId) : Promise.resolve(null),
            contractId ? listSubcontractItems(projectId, contractId) : Promise.resolve({ data: [] as SubcontractItem[] }),
          ]);
          if (!current) return;
          setData({
            overview: overview.data,
            statistics: statistics.data,
            archive: archiveResult?.data ?? null,
            contractTotals: totalsResult?.data ?? null,
            parties: parties.data,
            certificates: certificates.data,
            contracts: contracts.data,
            items: itemsResult.data,
            changes: changes.data,
            entries: entries.data,
            exits: exits.data,
            measurements: measurements.data,
            payments: payments.data,
            relations: relations.data,
            issueLinks: issueLinks.data,
            laborLinks: laborLinks.data,
            evaluations: evaluations.data,
            warnings: warnings.data,
            events: events.data,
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
    focusRelationId,
  };

  function renderSection() {
    switch (activeSection) {
      case "分包总览":
        return <SubcontractOverviewSection {...common} />;
      case "单位档案":
        return <SubcontractPartySection {...common} />;
      case "资质证照":
        return <SubcontractCertificateSection {...common} />;
      case "合同管理":
        return <SubcontractContractSection {...common} />;
      case "清单管理":
        return <SubcontractItemSection {...common} />;
      case "变更与补充协议":
        return <SubcontractChangeSection {...common} />;
      case "进退场与履约范围":
        return <SubcontractEntryExitSection {...common} />;
      case "工程量申报":
        return <SubcontractMeasurementDeclareSection {...common} />;
      case "审核与计量":
        return <SubcontractMeasurementReviewSection {...common} />;
      case "付款申请与应付台账":
        return <SubcontractPaymentSection {...common} />;
      case "履约预警与问题关联":
        return <SubcontractWarningSection {...common} />;
      case "履约评价与档案":
        return <SubcontractEvaluationArchiveSection {...common} />;
    }
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title="分包合同与履约管理"
        description="分包单位、资质证照、合同清单、变更计量、付款台账、履约预警与评价档案"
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
        <Button type="button" variant="outline" disabled={saving} onClick={() => setProjectRefresh((value) => value + 1)}>
          刷新项目
        </Button>
        {projectId ? (
          <Button type="button" variant="outline" disabled={loading || saving} onClick={reload}>
            {loading ? "刷新中…" : "刷新分包数据"}
          </Button>
        ) : null}
        {saving ? <span role="status">正在提交…</span> : null}
      </div>

      {projectsLoading ? <p role="status">正在加载项目列表…</p> : null}
      {projectsError !== null ? (
        <p role="alert" className="text-destructive">
          项目列表加载失败：{errorText(projectsError)}{" "}
          <Button type="button" disabled={saving} onClick={() => setProjectRefresh((value) => value + 1)}>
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
          分包数据加载失败：{errorText(loadError)}{" "}
          <Button type="button" disabled={saving} onClick={reload}>
            重试
          </Button>
        </p>
      ) : null}

      {projectId ? (
        <div role="tablist" aria-label="分包管理分区" className="flex flex-wrap gap-2 border-b pb-2">
          {SUBCONTRACT_SECTIONS.map((section, index) => (
            <button
              key={section}
              type="button"
              role="tab"
              aria-label={section}
              id={`subcontract-tab-${index}`}
              aria-selected={activeSection === section}
              aria-controls="subcontract-panel"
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

      {projectId && loading ? <p role="status">正在加载分包数据…</p> : null}

      {projectId && !loading && loadError === null ? (
        <div
          key={`${projectId}-${activeSection}`}
          role="tabpanel"
          id="subcontract-panel"
          aria-labelledby={`subcontract-tab-${SUBCONTRACT_SECTIONS.indexOf(activeSection)}`}
          className="space-y-3"
        >
          {renderSection()}
        </div>
      ) : null}
    </div>
  );
}
