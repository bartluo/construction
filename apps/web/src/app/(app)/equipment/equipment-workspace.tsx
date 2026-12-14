"use client";

/** 施工设备管理工作台：项目切换、13 个业务分区、统一写操作防重复提交与错误处理。 */

import { useCallback, useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { PageHeader } from "@/components/ui/page-header";
import {
  describeApiError,
  getEquipmentOverview,
  getEquipmentStatistics,
  listEquipment,
  listEquipmentCategories,
  listEquipmentCheckPlans,
  listEquipmentChecks,
  listEquipmentCosts,
  listEquipmentEntries,
  listEquipmentExits,
  listEquipmentFaults,
  listEquipmentMaintenances,
  listEquipmentRepairs,
  listEquipmentTransfers,
  listEquipmentUsages,
  listEquipmentWarnings,
  listProjects,
  listWbsTasks,
  type Project,
} from "@/lib/api-client";

import { EquipmentArchiveSection, EquipmentCategorySection, EquipmentOverviewSection } from "./assets-sections";
import { EquipmentWarningSection } from "./archive-sections";
import {
  EquipmentCheckSection,
  EquipmentEntrySection,
  EquipmentUsageSection,
} from "./entry-usage-sections";
import {
  EquipmentFaultSection,
  EquipmentMaintenanceSection,
  EquipmentRepairSection,
} from "./maintenance-repair-sections";
import {
  EquipmentCostSection,
  EquipmentExitSection,
  EquipmentTransferSection,
} from "./transfer-exit-cost-sections";
import {
  EQUIPMENT_SECTIONS,
  emptyEquipmentData,
  type EquipmentData,
  type EquipmentSectionName,
  type RunAction,
} from "./types";
import { actionErrorText } from "./ui";

const FIELD_CLASS = "rounded border px-2 py-1 text-sm";

export function EquipmentWorkspace() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectsLoading, setProjectsLoading] = useState(true);
  const [projectsError, setProjectsError] = useState<unknown>(null);
  const [projectRefresh, setProjectRefresh] = useState(0);
  const [projectId, setProjectId] = useState("");

  const [data, setData] = useState<EquipmentData>(emptyEquipmentData);
  const [loading, setLoading] = useState(false);
  const [loadError, setLoadError] = useState<unknown>(null);
  const [refresh, setRefresh] = useState(0);
  const [saving, setSaving] = useState(false);
  const savingRef = useRef(false);
  const [actionError, setActionError] = useState<unknown>(null);
  const [actionMessage, setActionMessage] = useState("");
  const [activeSection, setActiveSection] = useState<EquipmentSectionName>("设备总览");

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

  // 切换项目：清空旧项目数据并回到总览，避免跨项目数据残留。
  useEffect(() => {
    setData(emptyEquipmentData);
    setActiveSection("设备总览");
    setActionError(null);
    setActionMessage("");
  }, [projectId]);

  useEffect(() => {
    if (!projectId) {
      setData(emptyEquipmentData);
      setLoading(false);
      setLoadError(null);
      return;
    }
    let current = true;
    setLoading(true);
    setLoadError(null);
    Promise.all([
      getEquipmentOverview(projectId),
      getEquipmentStatistics(projectId),
      listEquipmentWarnings(projectId),
      listEquipmentCategories(projectId),
      listEquipment(projectId),
      listEquipmentEntries(projectId),
      listEquipmentUsages(projectId),
      listEquipmentChecks(projectId),
      listEquipmentCheckPlans(projectId),
      listEquipmentMaintenances(projectId),
      listEquipmentFaults(projectId),
      listEquipmentRepairs(projectId),
      listEquipmentTransfers(projectId),
      listEquipmentExits(projectId),
      listEquipmentCosts(projectId),
      listWbsTasks(projectId),
    ])
      .then(
        ([
          overview,
          statistics,
          warnings,
          categories,
          equipment,
          entries,
          usages,
          checks,
          checkPlans,
          maintenances,
          faults,
          repairs,
          transfers,
          exits,
          costs,
          wbsTasks,
        ]) => {
          if (!current) return;
          setData({
            overview: overview.data,
            statistics: statistics.data,
            warnings: warnings.data,
            categories: categories.data,
            equipment: equipment.data,
            entries: entries.data,
            usages: usages.data,
            checks: checks.data,
            checkPlans: checkPlans.data,
            maintenances: maintenances.data,
            faults: faults.data,
            repairs: repairs.data,
            transfers: transfers.data,
            exits: exits.data,
            costs: costs.data,
            wbsTasks: wbsTasks.data,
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

  // 防重复提交：同一时刻只允许一个写操作在途；失败保留后端原始错误信息。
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
      case "设备总览":
        return <EquipmentOverviewSection {...common} data={data} />;
      case "设备档案":
        return <EquipmentArchiveSection {...common} data={data} />;
      case "设备分类":
        return <EquipmentCategorySection {...common} data={data} />;
      case "设备进场":
        return <EquipmentEntrySection {...common} data={data} />;
      case "设备使用":
        return <EquipmentUsageSection {...common} data={data} />;
      case "设备检查":
        return <EquipmentCheckSection {...common} data={data} />;
      case "设备保养":
        return <EquipmentMaintenanceSection {...common} data={data} />;
      case "故障管理":
        return <EquipmentFaultSection {...common} data={data} />;
      case "维修管理":
        return <EquipmentRepairSection {...common} data={data} />;
      case "设备调拨":
        return <EquipmentTransferSection {...common} data={data} projects={projects} />;
      case "设备退场":
        return <EquipmentExitSection {...common} data={data} />;
      case "设备费用":
        return <EquipmentCostSection {...common} data={data} />;
      case "设备档案与预警":
        return <EquipmentWarningSection {...common} data={data} />;
    }
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title="设备管理"
        description="设备档案、分类字典、进场验收、项目分配与使用、检查、保养、故障与维修、调拨、退场、费用统计与档案预警"
      />
      <div role="note" className="rounded border border-amber-500 bg-amber-50 p-4 text-sm text-amber-950">
        <strong>演示界面 · 内存存储</strong>
        ：设备档案、进退场、使用、检查、保养、故障、维修、调拨、退场与费用记录全部保存在服务进程内存中，服务重启后丢失；单据编号、状态流转、金额与统计结果均由后端真实计算，前端不构造任何业务数据；页面没有正式身份认证或审批授权，设备内部检查不代表法定特种设备检验或专业检测，调拨仅建立单项目仓储范围内的业务记录，不代表已建立跨项目组织授权。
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
          <Button type="button" variant="outline" disabled={loading} onClick={reload}>
            {loading ? "刷新中…" : "刷新设备数据"}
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
          设备数据加载失败：{describeApiError(loadError).description}{" "}
          <Button type="button" onClick={reload}>
            重试
          </Button>
        </p>
      ) : null}

      {projectId ? (
        <div role="tablist" aria-label="设备管理分区" className="flex flex-wrap gap-2 border-b pb-2">
          {EQUIPMENT_SECTIONS.map((section, index) => (
            <button
              key={section}
              type="button"
              role="tab"
              id={`equipment-tab-${index}`}
              aria-selected={activeSection === section}
              aria-controls="equipment-panel"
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
          id="equipment-panel"
          aria-labelledby={`equipment-tab-${EQUIPMENT_SECTIONS.indexOf(activeSection)}`}
          className="space-y-3"
        >
          {renderSection()}
        </div>
      ) : null}
    </div>
  );
}
