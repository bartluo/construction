"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { PageHeader } from "@/components/ui/page-header";
import {
  ApiClientError,
  describeApiError,
  getMaterialsOverview,
  getRequisitionSummary,
  listMaterialAlerts,
  listMaterialCategories,
  listMaterialIssues,
  listMaterialReceipts,
  listMaterialRequisitions,
  listMaterialReturns,
  listMaterialTransfers,
  listMaterialUnits,
  listMaterialWarehouses,
  listMaterials,
  listProjects,
  listStockMovements,
  listStocktakes,
  listStocks,
  type Project,
} from "@/lib/api-client";

import {
  AlertsSection,
  CatalogsSection,
  MaterialsSection,
  OverviewSection,
  StocksSection,
  WarehousesSection,
} from "./catalog-sections";
import {
  IssuesSection,
  MovementsSection,
  ReceiptsSection,
  RequisitionsSection,
  StocktakesSection,
  TransfersSection,
} from "./document-sections";
import { fieldClass } from "./shared";
import {
  emptyMaterialsData,
  MATERIAL_SECTIONS,
  type MaterialSectionName,
  type MaterialsData,
} from "./types";

export function actionErrorText(error: unknown): string {
  if (error instanceof ApiClientError) return describeApiError(error).description;
  if (error instanceof Error) return error.message;
  return describeApiError(error).description;
}

export function MaterialsWorkspace() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectsLoading, setProjectsLoading] = useState(true);
  const [projectsError, setProjectsError] = useState<unknown>(null);
  const [projectRefresh, setProjectRefresh] = useState(0);
  const [projectId, setProjectId] = useState("");

  const [data, setData] = useState<MaterialsData>(emptyMaterialsData);
  const [loading, setLoading] = useState(false);
  const [loadError, setLoadError] = useState<unknown>(null);
  const [refresh, setRefresh] = useState(0);
  const [saving, setSaving] = useState(false);
  const savingRef = useRef(false);
  const [actionError, setActionError] = useState<unknown>(null);
  const [actionMessage, setActionMessage] = useState("");
  const [activeSection, setActiveSection] = useState<MaterialSectionName>("物料总览");
  const [linkedReceiptId, setLinkedReceiptId] = useState("");
  const [linkedReceiptProjectId, setLinkedReceiptProjectId] = useState("");
  const [linkedMovementId, setLinkedMovementId] = useState("");
  const [linkedMovementProjectId, setLinkedMovementProjectId] = useState("");

  // 深链：从采购订单详情跳转过来时，直接定位项目并打开入库单详情。
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const linkedProject = params.get("projectId") ?? "";
    const linkedReceipt = params.get("receiptId") ?? "";
    const linkedMovement = params.get("movementId") ?? "";
    if (linkedProject) setProjectId(linkedProject);
    if (linkedReceipt) {
      setLinkedReceiptId(linkedReceipt);
      setLinkedReceiptProjectId(linkedProject);
      setActiveSection("入库管理");
    }
    if (linkedMovement) {
      setLinkedMovementId(linkedMovement);
      setLinkedMovementProjectId(linkedProject);
      setActiveSection("库存流水");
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

  useEffect(() => {
    // 深链入库单只属于其来源项目；项目切换后必须清除，避免用旧项目单号查询新项目。
    if (linkedReceiptId && linkedReceiptProjectId !== projectId) {
      setLinkedReceiptId("");
      return;
    }
    // 深链库存流水同理：切换项目后丢弃旧项目的流水 ID，由用户在新项目中重新选择。
    if (linkedMovementId && linkedMovementProjectId && linkedMovementProjectId !== projectId) {
      setLinkedMovementId("");
      return;
    }
    if (!linkedReceiptId && !linkedMovementId) setActiveSection("物料总览");
    setActionError(null);
    setActionMessage("");
  }, [projectId, linkedReceiptId, linkedReceiptProjectId, linkedMovementId, linkedMovementProjectId]);

  useEffect(() => {
    if (!projectId) {
      setData(emptyMaterialsData);
      setLoading(false);
      setLoadError(null);
      return;
    }
    let current = true;
    setData(emptyMaterialsData);
    setLoading(true);
    setLoadError(null);
    Promise.all([
      getMaterialsOverview(projectId),
      listMaterialCategories(projectId),
      listMaterialUnits(projectId),
      listMaterials(projectId),
      listMaterialWarehouses(projectId),
      listStocks(projectId),
      listStockMovements(projectId),
      listMaterialReceipts(projectId),
      listMaterialIssues(projectId),
      listMaterialTransfers(projectId),
      listStocktakes(projectId),
      listMaterialAlerts(projectId),
      listMaterialRequisitions(projectId),
      getRequisitionSummary(projectId),
      listMaterialReturns(projectId),
    ])
      .then(([
        overview,
        categories,
        units,
        materials,
        warehouses,
        stocks,
        movements,
        receipts,
        issues,
        transfers,
        stocktakes,
        alerts,
        requisitions,
        requisitionSummary,
        returns,
      ]) => {
        if (!current) return;
        setData({
          overview: overview.data,
          categories: categories.data,
          units: units.data,
          materials: materials.data,
          warehouses: warehouses.data,
          stocks: stocks.data,
          movements: movements.data,
          receipts: receipts.data,
          issues: issues.data,
          transfers: transfers.data,
          stocktakes: stocktakes.data,
          alerts: alerts.data,
          requisitions: requisitions.data,
          requisitionSummary: requisitionSummary.data,
          returns: returns.data,
        });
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
      case "物料总览":
        return <OverviewSection {...common} data={data} />;
      case "物料档案":
        return <MaterialsSection {...common} materials={data.materials} categories={data.categories} units={data.units} />;
      case "分类与单位":
        return <CatalogsSection {...common} categories={data.categories} units={data.units} />;
      case "仓库管理":
        return <WarehousesSection {...common} warehouses={data.warehouses} />;
      case "库存查询":
        return <StocksSection {...common} stocks={data.stocks} warehouses={data.warehouses} materials={data.materials} categories={data.categories} units={data.units} />;
      case "入库管理":
        return <ReceiptsSection {...common} rows={data.receipts} warehouses={data.warehouses} materials={data.materials} initialDetailId={linkedReceiptProjectId === projectId ? linkedReceiptId : ""} />;
      case "出库管理":
        return <IssuesSection {...common} rows={data.issues} warehouses={data.warehouses} materials={data.materials} />;
      case "仓库调拨":
        return <TransfersSection {...common} rows={data.transfers} warehouses={data.warehouses} materials={data.materials} />;
      case "库存盘点":
        return <StocktakesSection {...common} rows={data.stocktakes} warehouses={data.warehouses} materials={data.materials} />;
      case "库存预警":
        return <AlertsSection {...common} alerts={data.alerts} warehouses={data.warehouses} categories={data.categories} />;
      case "项目领用与退库":
        return <RequisitionsSection {...common} requisitions={data.requisitions} returns={data.returns} summary={data.requisitionSummary ?? { requisition_count: 0, confirmed_count: 0, draft_count: 0, total_quantity: "0" }} warehouses={data.warehouses} materials={data.materials} />;
      case "库存流水":
        return <MovementsSection {...common} rows={data.movements} warehouses={data.warehouses} materials={data.materials} initialDetailId={linkedMovementProjectId === projectId ? linkedMovementId : ""} />;
    }
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title="物料管理"
        description="物料档案、仓库、库存、出入库、调拨、盘点、预警、领用退库与库存流水"
      />
      <div role="note" className="rounded border border-amber-500 bg-amber-50 p-4 text-sm text-amber-950">
        <strong>演示界面 · 临时数据</strong>：物料档案、分类单位、仓库、库存与各类库存单据仅保存在服务进程内存中，服务重启后全部丢失。数量、余额与流水均由 API 返回，前端不计算库存余额；页面没有正式身份认证或审批授权。
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <label className="text-sm">
          选择项目
          <select
            aria-label="选择项目"
            className={`${fieldClass} ml-2`}
            value={projectId}
            disabled={projectsLoading || projectsError !== null}
            onChange={(event) => {
              setProjectId(event.target.value);
              setActionError(null);
              setActionMessage("");
            }}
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
            刷新物料数据
          </Button>
        ) : null}
        {saving ? <span role="status">正在提交…</span> : null}
      </div>

      {projectsLoading ? <p role="status">正在加载项目列表…</p> : null}
      {projectsError !== null ? (
        <p role="alert" className="text-destructive">
          项目列表加载失败：{describeApiError(projectsError).description}{" "}
          <Button type="button" onClick={() => setProjectRefresh((value) => value + 1)}>重试</Button>
        </p>
      ) : null}
      {!projectsLoading && projectsError === null && projects.length === 0 ? (
        <p className="text-sm text-muted-foreground">暂无项目，请先在项目管理中创建项目。</p>
      ) : null}

      {actionError !== null ? (
        <p role="alert" className="text-destructive">操作失败：{actionErrorText(actionError)}</p>
      ) : null}
      {actionMessage ? (
        <p role="status" className="text-sm text-emerald-700">{actionMessage}</p>
      ) : null}

      {projectId && loadError !== null ? (
        <p role="alert" className="text-destructive">
          物料数据加载失败：{describeApiError(loadError).description}{" "}
          <Button type="button" onClick={reload}>重试</Button>
        </p>
      ) : null}

      {projectId ? (
        <div role="tablist" aria-label="物料管理分区" className="flex flex-wrap gap-2 border-b pb-2">
          {MATERIAL_SECTIONS.map((section) => (
            <button
              key={section}
              type="button"
              role="tab"
              id={`materials-tab-${MATERIAL_SECTIONS.indexOf(section)}`}
              aria-selected={activeSection === section}
              aria-controls="materials-panel"
              className={`rounded px-3 py-2 text-sm ${
                activeSection === section ? "bg-primary text-primary-foreground" : "bg-muted text-muted-foreground"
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
          key={projectId}
          role="tabpanel"
          id="materials-panel"
          aria-labelledby={`materials-tab-${MATERIAL_SECTIONS.indexOf(activeSection)}`}
          className="space-y-3"
        >
          {renderSection()}
        </div>
      ) : null}
    </div>
  );
}
