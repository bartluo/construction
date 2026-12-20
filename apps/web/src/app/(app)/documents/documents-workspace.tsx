"use client";

/** 工程资料与档案管理工作台：项目切换、分区导航、统一加载/错误/重试与防重复提交。 */

import { useCallback, useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { PageHeader } from "@/components/ui/page-header";
import {
  describeApiError,
  listArchiveRecords,
  listBorrowRecords,
  listDocumentCategories,
  listDocumentDirectories,
  listDocumentEvents,
  listDocumentRecords,
  listIncomingRecords,
  listOutgoingRecords,
  listProjects,
  listTransferRecords,
  type Project,
} from "@/lib/api-client";

import {
  DocumentArchiveSection,
  DocumentTransferSection,
} from "./archive-section";
import {
  DocumentBorrowSection,
  DocumentIncomingSection,
  DocumentOutgoingSection,
} from "./circulation-section";
import {
  DocumentApprovalSection,
  DocumentCategoryDirectorySection,
  DocumentOverviewSection,
  DocumentRecordSection,
} from "./sections";
import { DocumentVersionSection } from "./version-section";
import { DocumentSearchSection } from "./search-section";
import { DocumentStatisticsSection } from "./statistics-section";
import {
  DOCUMENT_SECTIONS,
  emptyDocumentData,
  type DocumentData,
  type DocumentSectionName,
  type RunAction,
} from "./types";

const FIELD_CLASS = "rounded border bg-background px-2 py-1 text-sm";

function errorText(error: unknown): string {
  if (error instanceof Error) return error.message;
  return describeApiError(error).description;
}

export function DocumentWorkspace() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectsLoading, setProjectsLoading] = useState(true);
  const [projectsError, setProjectsError] = useState<unknown>(null);
  const [projectRefresh, setProjectRefresh] = useState(0);
  const [projectId, setProjectId] = useState("");

  const [data, setData] = useState<DocumentData>(emptyDocumentData);
  const [loading, setLoading] = useState(false);
  const [loadError, setLoadError] = useState<unknown>(null);
  const [refresh, setRefresh] = useState(0);
  const [saving, setSaving] = useState(false);
  const savingRef = useRef(false);
  const [actionError, setActionError] = useState<unknown>(null);
  const [actionMessage, setActionMessage] = useState("");
  const [activeSection, setActiveSection] = useState<DocumentSectionName>("资料总览");
  const [focusDocumentId, setFocusDocumentId] = useState("");
  // 深链带来的项目 ID 只用于首次定位，不作为「用户切换项目」处理。
  const deepLinkProjectId = useRef("");

  useEffect(() => {
    // 来源追溯：施工日志详情「关联工程资料」链接携带 ?projectId=...&documentId=...，
    // 进入后锁定对应项目并定位资料关联证据区，避免落到默认项目或第一条资料。
    if (typeof window === "undefined") return;
    const params = new URLSearchParams(window.location.search);
    const documentId = params.get("documentId");
    const fromProjectId = params.get("projectId");
    if (fromProjectId) {
      deepLinkProjectId.current = fromProjectId;
      setProjectId(fromProjectId);
    }
    if (documentId) {
      setFocusDocumentId(documentId);
      setActiveSection("资料档案");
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

  // 切换项目时先清空旧项目数据与提示，避免跨项目残留；深链定位也随之失效。
  // 首次赋值（空串 → 项目）不清空，否则会抹掉 URL 深链定位到的分区和资料。
  const previousProjectId = useRef<string | null>(null);
  useEffect(() => {
    if (previousProjectId.current === null) {
      previousProjectId.current = projectId;
      return;
    }
    if (deepLinkProjectId.current === projectId) return;
    if (previousProjectId.current === projectId) return;
    previousProjectId.current = projectId;
    setData(emptyDocumentData);
    setActiveSection("资料总览");
    setFocusDocumentId("");
    setActionError(null);
    setActionMessage("");
  }, [projectId]);

  useEffect(() => {
    if (!projectId) {
      setData(emptyDocumentData);
      setLoading(false);
      setLoadError(null);
      return;
    }
    let current = true;
    setLoading(true);
    setLoadError(null);
    Promise.all([
      listDocumentCategories(projectId),
      listDocumentDirectories(projectId),
      listDocumentRecords(projectId),
      listDocumentEvents(projectId),
      listIncomingRecords(projectId),
      listOutgoingRecords(projectId),
      listBorrowRecords(projectId),
      listArchiveRecords(projectId),
      listTransferRecords(projectId),
    ])
      .then(
        ([
          categories,
          directories,
          documents,
          events,
          incoming,
          outgoing,
          borrows,
          archives,
          transfers,
        ]) => {
          if (!current) return;
          setData({
            categories: categories.data,
            directories: directories.data,
            documents: documents.data,
            events: events.data,
            incoming: incoming.data,
            outgoing: outgoing.data,
            borrows: borrows.data,
            archives: archives.data,
            transfers: transfers.data,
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
    focusDocumentId,
  };

  function renderSection() {
    switch (activeSection) {
      case "资料总览":
        return <DocumentOverviewSection {...common} />;
      case "资料分类与目录":
        return <DocumentCategoryDirectorySection {...common} />;
      case "资料档案":
        return <DocumentRecordSection {...common} />;
      case "文件版本管理":
        return <DocumentVersionSection {...common} />;
      case "资料审批":
        return <DocumentApprovalSection {...common} />;
      case "收文管理":
        return <DocumentIncomingSection {...common} />;
      case "发文管理":
        return <DocumentOutgoingSection {...common} />;
      case "资料借阅":
        return <DocumentBorrowSection {...common} />;
      case "资料归档":
        return <DocumentArchiveSection {...common} />;
      case "资料移交":
        return <DocumentTransferSection {...common} />;
      case "资料检索":
        return <DocumentSearchSection {...common} />;
      case "统计与预警":
        return <DocumentStatisticsSection key={refresh} {...common} />;
      default:
        return (
          <p role="status" className="text-sm text-muted-foreground">
            该分区尚未在本阶段开放。
          </p>
        );
    }
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title="工程资料与档案管理"
        description="资料分类、目录、档案、版本、审批、收发文、借阅、归档、移交与统计"
      />

      <div className="flex flex-wrap items-center gap-2">
        <label className="text-sm">
          选择项目
          <select
            aria-label="选择项目"
            className={`${FIELD_CLASS} ml-2`}
            value={projectId}
            disabled={projectsLoading || projectsError !== null}
            onChange={(event) => {
              // 与 projectId 同批清空，避免新项目首帧渲染旧项目资料
              setData(emptyDocumentData);
              setProjectId(event.target.value);
            }}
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
            {loading ? "刷新中…" : "刷新资料数据"}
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
          资料数据加载失败：{errorText(loadError)}{" "}
          <Button type="button" disabled={saving} onClick={reload}>
            重试
          </Button>
        </p>
      ) : null}

      {projectId ? (
        <div role="tablist" aria-label="工程资料管理分区" className="flex flex-wrap gap-2 border-b pb-2">
          {DOCUMENT_SECTIONS.map((section, index) => (
            <button
              key={section}
              type="button"
              role="tab"
              aria-label={section}
              id={`document-tab-${index}`}
              aria-selected={activeSection === section}
              aria-controls="document-panel"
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

      {projectId && loading ? <p role="status">正在加载资料数据…</p> : null}

      {projectId && !loading && loadError === null ? (
        <div
          key={`${projectId}-${activeSection}`}
          role="tabpanel"
          id="document-panel"
          aria-labelledby={`document-tab-${DOCUMENT_SECTIONS.indexOf(activeSection)}`}
          className="space-y-3"
        >
          {renderSection()}
        </div>
      ) : null}
    </div>
  );
}
