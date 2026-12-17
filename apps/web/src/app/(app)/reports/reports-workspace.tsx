"use client";

/** 项目综合报表与经营驾驶舱工作台：项目切换、时间筛选、分区导航、统一加载/错误/重试。 */

import { useCallback, useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { PageHeader } from "@/components/ui/page-header";
import {
  describeApiError,
  listProjects,
  type Project,
} from "@/lib/api-client";
import {
  getReportingSection,
  listReportingSections,
  type ReportingSection,
  type ReportingSectionMeta,
} from "@/lib/reporting-api";

import { REPORT_SECTIONS, ReportSectionView, type ReportSectionKey } from "./sections";

const FIELD_CLASS = "rounded border bg-background px-2 py-1 text-sm";

function errorText(error: unknown): string {
  if (error instanceof Error) return error.message;
  return describeApiError(error).description;
}

export function ReportsWorkspace() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectsLoading, setProjectsLoading] = useState(true);
  const [projectsError, setProjectsError] = useState<unknown>(null);
  const [projectRefresh, setProjectRefresh] = useState(0);
  const [projectId, setProjectId] = useState("");

  const [sectionMeta, setSectionMeta] = useState<ReportingSectionMeta[]>([]);
  const [activeSection, setActiveSection] = useState<ReportSectionKey>("dashboard");
  const [reports, setReports] = useState<Record<string, ReportingSection | null>>({});
  const [loading, setLoading] = useState(false);
  const [loadError, setLoadError] = useState<unknown>(null);
  const [refresh, setRefresh] = useState(0);
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [moduleFilter, setModuleFilter] = useState("");
  const [levelFilter, setLevelFilter] = useState("");

  const requestSeq = useRef(0);
  const abortRef = useRef<AbortController | null>(null);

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
    if (!projectId) {
      setSectionMeta([]);
      setReports({});
      return;
    }
    let current = true;
    listReportingSections(projectId)
      .then((envelope) => {
        if (current) setSectionMeta(envelope.data);
      })
      .catch((cause: unknown) => {
        if (current) setLoadError(cause);
      });
    return () => {
      current = false;
    };
  }, [projectId]);

  // 切换项目时重置筛选与已缓存报表，并使旧项目的在途请求立即失效。
  useEffect(() => {
    requestSeq.current += 1;
    abortRef.current?.abort();
    abortRef.current = null;
    setActiveSection("dashboard");
    setReports({});
    setDateFrom("");
    setDateTo("");
    setModuleFilter("");
    setLevelFilter("");
    setLoadError(null);
    setLoading(false);
  }, [projectId]);

  const loadSection = useCallback(
    (key: ReportSectionKey) => {
      if (!projectId) return;
      // 请求序号保证最终展示结果对应最新筛选条件；旧请求结果一律丢弃。
      const seq = ++requestSeq.current;
      abortRef.current?.abort();
      const controller = new AbortController();
      abortRef.current = controller;
      setLoading(true);
      setLoadError(null);
      getReportingSection(projectId, key, {
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
        signal: controller.signal,
      })
        .then((envelope) => {
          if (seq !== requestSeq.current) return;
          setReports((prev) => ({ ...prev, [key]: envelope.data }));
        })
        .catch((cause: unknown) => {
          if (seq !== requestSeq.current) return;
          if (controller.signal.aborted) return;
          setLoadError(cause);
        })
        .finally(() => {
          // 仅最新请求才允许清除 loading，避免旧请求误清新请求的加载态。
          if (seq === requestSeq.current) {
            setLoading(false);
            abortRef.current = null;
          }
        });
    },
    [projectId, dateFrom, dateTo],
  );

  useEffect(() => {
    if (!projectId) return;
    loadSection(activeSection);
  }, [projectId, activeSection, refresh, dateFrom, dateTo, loadSection]);

  const reload = useCallback(() => setRefresh((value) => value + 1), []);

  const selectedProject = projects.find((item) => item.id === projectId);
  const currentReport = reports[activeSection] ?? null;

  const alerts = (currentReport?.alerts ?? []).filter((alert) => {
    if (moduleFilter && alert.module !== moduleFilter) return false;
    if (levelFilter && alert.level !== levelFilter) return false;
    return true;
  });

  const moduleOptions = Array.from(new Set((currentReport?.alerts ?? []).map((a) => a.module)));

  return (
    <div className="space-y-5">
      <PageHeader
        title="项目综合报表与经营驾驶舱"
        description="基于各业务模块真实台账的只读聚合：进度、成本、质量、安全、设备、劳务、合同、变更、结算、资料与风险预警"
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
          disabled={loading}
          onClick={() => setProjectRefresh((value) => value + 1)}
        >
          刷新项目
        </Button>
        {projectId ? (
          <Button type="button" variant="outline" onClick={reload}>
            {loading ? "刷新中…" : "刷新报表"}
          </Button>
        ) : null}
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <label className="text-sm">
          起始日期
          <input
            type="date"
            aria-label="起始日期"
            className={`${FIELD_CLASS} ml-2`}
            value={dateFrom}
            onChange={(event) => setDateFrom(event.target.value)}
          />
        </label>
        <label className="text-sm">
          截止日期
          <input
            type="date"
            aria-label="截止日期"
            className={`${FIELD_CLASS} ml-2`}
            value={dateTo}
            onChange={(event) => setDateTo(event.target.value)}
          />
        </label>
        {activeSection === "alerts" ? (
          <>
            <label className="text-sm">
              模块筛选
              <select
                aria-label="模块筛选"
                className={`${FIELD_CLASS} ml-2`}
                value={moduleFilter}
                onChange={(event) => setModuleFilter(event.target.value)}
              >
                <option value="">全部模块</option>
                {moduleOptions.map((mod) => (
                  <option key={mod} value={mod}>
                    {mod}
                  </option>
                ))}
              </select>
            </label>
            <label className="text-sm">
              风险等级
              <select
                aria-label="风险等级筛选"
                className={`${FIELD_CLASS} ml-2`}
                value={levelFilter}
                onChange={(event) => setLevelFilter(event.target.value)}
              >
                <option value="">全部等级</option>
                <option value="low">低</option>
                <option value="medium">中</option>
                <option value="high">高</option>
                <option value="critical">严重</option>
              </select>
            </label>
          </>
        ) : null}
      </div>

      {projectsLoading ? <p role="status">正在加载项目列表…</p> : null}
      {projectsError !== null ? (
        <p role="alert" className="text-destructive">
          项目列表加载失败：{errorText(projectsError)}{" "}
          <Button
            type="button"
            disabled={loading}
            onClick={() => setProjectRefresh((value) => value + 1)}
          >
            重试
          </Button>
        </p>
      ) : null}
      {!projectsLoading && projectsError === null && projects.length === 0 ? (
        <p className="text-sm text-muted-foreground">暂无项目，请先在项目管理中创建项目。</p>
      ) : null}

      {projectId && loadError !== null ? (
        <p role="alert" className="text-destructive">
          报表加载失败：{errorText(loadError)}{" "}
          <Button type="button" disabled={loading} onClick={reload}>
            重试
          </Button>
        </p>
      ) : null}

      {projectId ? (
        <div
          role="tablist"
          aria-label="项目报表分区"
          className="flex flex-wrap gap-2 border-b pb-2"
        >
          {REPORT_SECTIONS.map((section, index) => (
            <button
              key={section.key}
              type="button"
              role="tab"
              aria-label={section.title}
              id={`report-tab-${index}`}
              aria-selected={activeSection === section.key}
              aria-controls="report-panel"
              disabled={loading}
              className={`rounded px-3 py-2 text-sm disabled:opacity-50 ${
                activeSection === section.key
                  ? "bg-primary text-primary-foreground"
                  : "bg-muted text-muted-foreground"
              }`}
              onClick={() => setActiveSection(section.key)}
            >
              {section.title}
            </button>
          ))}
        </div>
      ) : null}

      {projectId && loading ? <p role="status">正在加载报表数据…</p> : null}

      {projectId && !loading && loadError === null ? (
        <div
          key={`${projectId}-${activeSection}`}
          role="tabpanel"
          id="report-panel"
          aria-labelledby={`report-tab-${REPORT_SECTIONS.findIndex((s) => s.key === activeSection)}`}
          className="space-y-3"
        >
          {activeSection === "alerts" ? (
            <ReportSectionView report={{ ...(currentReport ?? {}), alerts } as ReportingSection} />
          ) : (
            <ReportSectionView report={currentReport} />
          )}
        </div>
      ) : null}
    </div>
  );
}
