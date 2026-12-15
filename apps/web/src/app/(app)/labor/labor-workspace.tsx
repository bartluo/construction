"use client";

/** 施工劳务管理工作台：项目切换、14 个业务分区、统一加载/错误/重试与防重复提交。 */

import { useCallback, useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { PageHeader } from "@/components/ui/page-header";
import {
  describeApiError,
  getLaborOverview,
  getLaborStatistics,
  listLaborArchive,
  listLaborAttendance,
  listLaborCertificates,
  listLaborCompanies,
  listLaborEntries,
  listLaborExits,
  listLaborLeaves,
  listLaborPersons,
  listLaborTeams,
  listLaborTrainings,
  listLaborWages,
  listLaborWarnings,
  listProjects,
  type Project,
} from "@/lib/api-client";

import {
  LaborAttendanceSection,
  LaborLeaveSection,
  LaborMonthlyAttendanceSection,
} from "./labor-attendance-sections";
import {
  LaborCompanySection,
  LaborOverviewSection,
  LaborWarningArchiveSection,
} from "./labor-overview-sections";
import {
  LaborCertificateSection,
  LaborEntrySection,
  LaborExitSection,
  LaborPersonSection,
  LaborTeamSection,
} from "./labor-person-sections";
import {
  LaborDisclosureSection,
  LaborTrainingSection,
  LaborWageSection,
} from "./labor-training-wage-sections";
import { LABOR_SECTIONS, emptyLaborData, type LaborData, type LaborSectionName, type RunAction } from "./types";
import { actionErrorText } from "./ui";

const FIELD_CLASS = "rounded border px-2 py-1 text-sm";

export function LaborWorkspace() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectsLoading, setProjectsLoading] = useState(true);
  const [projectsError, setProjectsError] = useState<unknown>(null);
  const [projectRefresh, setProjectRefresh] = useState(0);
  const [projectId, setProjectId] = useState("");

  const [data, setData] = useState<LaborData>(emptyLaborData);
  const [loading, setLoading] = useState(false);
  const [loadError, setLoadError] = useState<unknown>(null);
  const [refresh, setRefresh] = useState(0);
  const [saving, setSaving] = useState(false);
  const savingRef = useRef(false);
  const [actionError, setActionError] = useState<unknown>(null);
  const [actionMessage, setActionMessage] = useState("");
  const [activeSection, setActiveSection] = useState<LaborSectionName>("劳务总览");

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

  // 切换项目：先清空所有劳务数据，再并发加载新项目数据。
  useEffect(() => {
    setData(emptyLaborData);
    setActiveSection("劳务总览");
    setActionError(null);
    setActionMessage("");
  }, [projectId]);

  useEffect(() => {
    if (!projectId) {
      setData(emptyLaborData);
      setLoading(false);
      setLoadError(null);
      return;
    }
    let current = true;
    setLoading(true);
    setLoadError(null);
    Promise.all([
      getLaborOverview(projectId),
      getLaborStatistics(projectId),
      listLaborWarnings(projectId),
      listLaborArchive(projectId),
      listLaborCompanies(projectId),
      listLaborTeams(projectId),
      listLaborPersons(projectId),
      listLaborEntries(projectId),
      listLaborExits(projectId),
      listLaborCertificates(projectId),
      listLaborAttendance(projectId),
      listLaborLeaves(projectId),
      listLaborTrainings(projectId),
      listLaborWages(projectId),
    ])
      .then(
        ([
          overview,
          statistics,
          warnings,
          archives,
          companies,
          teams,
          persons,
          entries,
          exits,
          certificates,
          attendance,
          leaves,
          trainings,
          wages,
        ]) => {
          if (!current) return;
          setData({
            overview: overview.data,
            statistics: statistics.data,
            warnings: warnings.data,
            archives: archives.data,
            companies: companies.data,
            teams: teams.data,
            persons: persons.data,
            entries: entries.data,
            exits: exits.data,
            certificates: certificates.data,
            attendance: attendance.data,
            leaves: leaves.data,
            trainings: trainings.data,
            wages: wages.data,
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
      } catch (cause) {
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
    loading,
    saving,
    run,
    onRetry: reload,
    error: loadError,
  };

  function renderSection() {
    switch (activeSection) {
      case "劳务总览":
        return <LaborOverviewSection {...common} data={data} />;
      case "人员档案":
        return <LaborPersonSection {...common} data={data} />;
      case "劳务公司":
        return <LaborCompanySection {...common} data={data} />;
      case "班组管理":
        return <LaborTeamSection {...common} data={data} />;
      case "人员进场":
        return <LaborEntrySection {...common} data={data} />;
      case "人员退场":
        return <LaborExitSection {...common} data={data} />;
      case "工种与证书":
        return <LaborCertificateSection {...common} data={data} />;
      case "考勤管理":
        return <LaborAttendanceSection {...common} data={data} />;
      case "月度考勤":
        return <LaborMonthlyAttendanceSection {...common} data={data} />;
      case "请假管理":
        return <LaborLeaveSection {...common} data={data} />;
      case "教育培训":
        return <LaborTrainingSection {...common} data={data} />;
      case "安全交底":
        return <LaborDisclosureSection {...common} data={data} />;
      case "工资台账":
        return <LaborWageSection {...common} data={data} />;
      case "人员档案与预警":
        return <LaborWarningArchiveSection {...common} data={data} />;
    }
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title="劳务管理"
        description="劳务总览、人员档案、劳务公司、班组、进退场、证书、考勤、请假、培训交底、工资台账与档案预警"
      />

      <div role="note" className="rounded border border-amber-500 bg-amber-50 p-4 text-sm text-amber-950">
        <strong>演示界面 · 服务进程内存</strong>
        ：所有劳务记录仅保存在服务进程内存中，服务重启后丢失；身份证号与手机号均已脱敏展示；页面没有正式身份认证或授权；证书核验只是内部登记，不代表官方证书核验，也不替代实名制监管与真实支付。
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
        <Button type="button" variant="outline" onClick={() => setProjectRefresh((value) => value + 1)}>
          刷新项目
        </Button>
        {projectId ? (
          <Button type="button" variant="outline" disabled={loading} onClick={reload}>
            {loading ? "刷新中…" : "刷新劳务数据"}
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
      {actionMessage ? (
        <p role="status" className="text-sm text-emerald-700">
          {actionMessage}
        </p>
      ) : null}

      {projectId && loadError !== null ? (
        <p role="alert" className="text-destructive">
          劳务数据加载失败：{describeApiError(loadError).description}{" "}
          <Button type="button" onClick={reload}>
            重试
          </Button>
        </p>
      ) : null}

      {projectId ? (
        <div role="tablist" aria-label="劳务管理分区" className="flex flex-wrap gap-2 border-b pb-2">
          {LABOR_SECTIONS.map((section, index) => (
            <button
              key={section}
              type="button"
              role="tab"
              aria-label={section}
              id={`labor-tab-${index}`}
              aria-selected={activeSection === section}
              aria-controls="labor-panel"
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

      {projectId && loading ? <p role="status">正在加载劳务数据…</p> : null}

      {projectId && !loading && loadError === null ? (
        <div
          key={`${projectId}-${activeSection}`}
          role="tabpanel"
          id="labor-panel"
          aria-labelledby={`labor-tab-${LABOR_SECTIONS.indexOf(activeSection)}`}
          className="space-y-3"
        >
          {renderSection()}
        </div>
      ) : null}
    </div>
  );
}
