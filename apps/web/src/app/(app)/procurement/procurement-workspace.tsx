"use client";

import { useCallback, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { PageHeader } from "@/components/ui/page-header";
import {
  ApiClientError,
  describeApiError,
  getProcurementLedger,
  listProcurementInquiries,
  listProcurementOrders,
  listProcurementReceipts,
  listProcurementRequests,
  listProcurementSuppliers,
  listProjects,
  type Inquiry,
  type ProcurementLedger,
  type Project,
  type PurchaseOrder,
  type PurchaseRequest,
  type Receipt,
  type Supplier,
} from "@/lib/api-client";

import { InquiriesSection } from "./inquiries-section";
import { LedgerSection } from "./ledger-section";
import { OrdersSection } from "./orders-section";
import { OverviewSection } from "./overview-section";
import { ReceiptsSection } from "./receipts-section";
import { RequestsSection } from "./requests-section";
import { fieldClass } from "./shared";
import { SuppliersSection } from "./suppliers-section";

/** 采购数据：全部来自后端接口，本组件不做任何统计推算。 */
export interface ProcurementData {
  suppliers: Supplier[];
  requests: PurchaseRequest[];
  inquiries: Inquiry[];
  orders: PurchaseOrder[];
  receipts: Receipt[];
  ledger: ProcurementLedger | null;
}

const emptyData: ProcurementData = {
  suppliers: [],
  requests: [],
  inquiries: [],
  orders: [],
  receipts: [],
  ledger: null,
};

export function actionErrorText(error: unknown): string {
  if (error instanceof ApiClientError) return describeApiError(error).description;
  if (error instanceof Error) return error.message;
  return describeApiError(error).description;
}

export function ProcurementWorkspace() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectsLoading, setProjectsLoading] = useState(true);
  const [projectsError, setProjectsError] = useState<unknown>(null);
  const [projectRefresh, setProjectRefresh] = useState(0);
  const [projectId, setProjectId] = useState("");
  const [linkedOrderId, setLinkedOrderId] = useState("");

  const [data, setData] = useState<ProcurementData>(emptyData);
  const [loading, setLoading] = useState(false);
  const [loadError, setLoadError] = useState<unknown>(null);
  const [refresh, setRefresh] = useState(0);
  const [saving, setSaving] = useState(false);
  const [actionError, setActionError] = useState<unknown>(null);
  const [actionMessage, setActionMessage] = useState("");

  useEffect(() => {
    let current = true;
    // 深链：从材料入库单详情跳转过来时直接定位项目与订单。
    const params = new URLSearchParams(window.location.search);
    const linkedProject = params.get("projectId") ?? "";
    const linkedOrder = params.get("orderId") ?? "";
    if (linkedProject) setProjectId(linkedProject);
    if (linkedOrder) setLinkedOrderId(linkedOrder);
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
      setData(emptyData);
      return;
    }
    let current = true;
    setLoading(true);
    setLoadError(null);
    Promise.all([
      listProcurementSuppliers(projectId),
      listProcurementRequests(projectId),
      listProcurementInquiries(projectId),
      listProcurementOrders(projectId),
      listProcurementReceipts(projectId),
      getProcurementLedger(projectId),
    ])
      .then(([suppliers, requests, inquiries, orders, receipts, ledger]) => {
        if (!current) return;
        setData({
          suppliers: suppliers.data,
          requests: requests.data,
          inquiries: inquiries.data,
          orders: orders.data,
          receipts: receipts.data,
          ledger: ledger.data,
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

  /** 统一动作执行：失败原子性由后端保证，前端只负责提示与重新加载。 */
  async function run(action: () => Promise<unknown>, message = ""): Promise<boolean> {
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
      setSaving(false);
    }
  }

  const approvedRequests = data.requests.filter((item) => item.status === "approved");
  const activeSuppliers = data.suppliers.filter((item) => item.status === "active");

  return (
    <div className="space-y-5">
      <PageHeader
        title="采购管理"
        description="采购申请、供应商、询价、报价比较、采购订单、到货验收与采购台账"
      />
      <div
        role="note"
        className="rounded border border-amber-500 bg-amber-50 p-4 text-sm text-amber-950"
      >
        <strong>演示界面 · 临时数据</strong>：采购申请、供应商、询价、报价、订单与到货验收记录仅保存在服务进程内存中，服务重启后全部丢失，不写入任何数据库。本页面没有真实身份认证或授权，状态流转只记录状态与操作时间，不构成正式 RBAC 审批；金额与统计均以 API 实际响应为准。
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
        <Button
          type="button"
          variant="outline"
          onClick={() => setProjectRefresh((value) => value + 1)}
        >
          刷新项目
        </Button>
        {projectId ? (
          <Button type="button" variant="outline" onClick={reload}>
            刷新采购数据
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
          采购数据加载失败：{describeApiError(loadError).description}{" "}
          <Button type="button" onClick={reload}>
            重试
          </Button>
        </p>
      ) : null}

      {projectId && loadError === null ? (
        <>
          <OverviewSection data={data} loading={loading} />
          <SuppliersSection
            projectId={projectId}
            loading={loading}
            saving={saving}
            run={run}
          />
          <RequestsSection
            projectId={projectId}
            requests={data.requests}
            loading={loading}
            saving={saving}
            run={run}
            onRetry={reload}
          />
          <InquiriesSection
            projectId={projectId}
            inquiries={data.inquiries}
            approvedRequests={approvedRequests}
            activeSuppliers={activeSuppliers}
            loading={loading}
            saving={saving}
            run={run}
            onRetry={reload}
          />
          <OrdersSection
            projectId={projectId}
            orders={data.orders}
            approvedRequests={approvedRequests}
            inquiries={data.inquiries}
            suppliers={data.suppliers}
            loading={loading}
            saving={saving}
            run={run}
            onRetry={reload}
          />
          <ReceiptsSection
            projectId={projectId}
            orders={data.orders}
            receipts={data.receipts}
            loading={loading}
            saving={saving}
            run={run}
            onRetry={reload}
            initialOrderId={linkedOrderId}
          />
          <LedgerSection
            projectId={projectId}
            suppliers={data.suppliers}
            loading={loading}
          />
        </>
      ) : null}
    </div>
  );
}
