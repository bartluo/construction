"use client";

import { useMemo, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { StatusBadge } from "@/components/ui/status-badge";
import {
  changeLogisticsFacilityStatus,
  createLogisticsFacility,
  createLogisticsResource,
  deleteLogisticsFacility,
  deleteLogisticsResource,
  getLogisticsFacilityHistory,
  normalizeLogisticsResource,
  repairLogisticsResource,
  scrapLogisticsResource,
  disableLogisticsResource,
  updateLogisticsFacility,
  updateLogisticsResource,
  type LogisticsFacility,
  type LogisticsFacilityEvent,
  type LogisticsResource,
  type LogisticsResourceInput,
} from "@/lib/api-client";

import {
  FACILITY_ACTION_LABELS,
  FACILITY_STATUS_LABELS,
  FACILITY_STATUS_TONES,
  FACILITY_TYPE_LABELS,
  facilityEvents,
  formatDateTime,
  formatMoney,
  formatQuantity,
  formatRate,
  label,
  options,
  QUANTITY_PATTERN,
  RESOURCE_CATEGORY_LABELS,
  RESOURCE_STATUS_LABELS,
  RESOURCE_STATUS_TONES,
} from "./shared";
import {
  DetailPanel,
  DetailRow,
  EventTimeline,
  sectionError,
  StatCard,
  StatusPill,
  type LogisticsData,
  type SectionProps,
} from "./types";
import { FormError, pageRows, Pagination, SelectField, TableFilters, TextField, TextareaField } from "./form";

const PAGE_SIZE = 8;

export function OverviewSection({
  data,
  loading,
  onRetry,
  error,
}: SectionProps & { data: LogisticsData }) {
  if (loading) return <p role="status">正在加载后勤总览…</p>;
  if (error) return sectionError(error, onRetry);
  const overview = data.overview;
  if (!overview) return <p role="status">暂无总览数据，请刷新后重试。</p>;

  const stats = [
    { label: "后勤资源", value: String(overview.resource_count) },
    { label: "临建设施", value: String(overview.facility_count) },
    { label: "待处理申请", value: String(overview.pending_request_count) },
    { label: "处理中任务", value: String(overview.processing_task_count) },
    { label: "待验收任务", value: String(overview.pending_acceptance_task_count) },
    { label: "逾期任务", value: String(overview.overdue_task_count) },
    { label: "维修单总数", value: String(overview.maintenance_total) },
    { label: "维修完成率", value: formatRate(overview.maintenance_completion_rate) },
    { label: "巡检单总数", value: String(overview.inspection_total) },
    { label: "巡检完成率", value: formatRate(overview.inspection_completion_rate) },
    { label: "巡检异常", value: String(overview.inspection_abnormal_count) },
    { label: "本月后勤费用", value: formatMoney(overview.expense_current_month_total) },
    { label: "服务评价数", value: String(overview.evaluation_count) },
    { label: "平均评分", value: overview.evaluation_average_score },
  ];

  return (
    <section aria-label="后勤总览" className="space-y-3">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {stats.map((item) => (
          <StatCard key={item.label} label={item.label} value={item.value} />
        ))}
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="rounded-lg border p-3 text-sm">
          <div className="font-medium">资源状态分布</div>
          {Object.entries(overview.resources_by_status).map(([status, count]) => (
            <div key={status} className="flex justify-between">
              <span>{label(RESOURCE_STATUS_LABELS, status)}</span>
              <span>{count}</span>
            </div>
          ))}
        </div>
        <div className="rounded-lg border p-3 text-sm">
          <div className="font-medium">设施状态分布</div>
          {Object.entries(overview.facilities_by_status).map(([status, count]) => (
            <div key={status} className="flex justify-between">
              <span>{label(FACILITY_STATUS_LABELS, status)}</span>
              <span>{count}</span>
            </div>
          ))}
        </div>
      </div>
      <p role="note" className="text-xs text-muted-foreground">
        全部指标由后端接口实时计算，前端仅做展示。
      </p>
    </section>
  );
}

interface ResourceForm {
  name: string;
  category: string;
  specification: string;
  quantity: string;
  unit: string;
  location: string;
  owner: string;
  activation_date: string;
  note: string;
}

const emptyResourceForm: ResourceForm = {
  name: "",
  category: "office_facility",
  specification: "",
  quantity: "1",
  unit: "",
  location: "",
  owner: "",
  activation_date: "",
  note: "",
};

type ResourcePending =
  | { kind: "disable" | "repair" | "normalize" | "scrap"; row: LogisticsResource }
  | { kind: "delete"; row: LogisticsResource };

export function ResourcesSection({
  projectId,
  resources,
  loading,
  saving,
  run,
  onRetry,
  error,
}: SectionProps & { resources: LogisticsResource[] }) {
  const [form, setForm] = useState<ResourceForm | null>(null);
  const [editing, setEditing] = useState<string | null>(null);
  const [formError, setFormError] = useState("");
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [applied, setApplied] = useState({ search: "", status: "", category: "" });
  const [page, setPage] = useState(1);
  const [detail, setDetail] = useState<LogisticsResource | null>(null);
  const [pending, setPending] = useState<ResourcePending | null>(null);

  const rows = useMemo(
    () =>
      resources.filter((row) => {
        if (applied.status && row.status !== applied.status) return false;
        if (applied.category && row.category !== applied.category) return false;
        if (
          applied.search &&
          ![row.code, row.name, row.owner, row.location].some((field) =>
            field.toLowerCase().includes(applied.search.toLowerCase()),
          )
        )
          return false;
        return true;
      }),
    [resources, applied],
  );

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!form) return;
    if (!form.name.trim()) return setFormError("请填写资源名称");
    if (!QUANTITY_PATTERN.test(form.quantity)) return setFormError("数量需为非负数，最多三位小数");
    const payload: LogisticsResourceInput = {
      name: form.name.trim(),
      category: form.category,
      specification: form.specification,
      quantity: form.quantity,
      unit: form.unit,
      location: form.location,
      owner: form.owner,
      activation_date: form.activation_date || null,
      note: form.note,
    };
    const ok = await run(
      () =>
        editing
          ? updateLogisticsResource(projectId, editing, payload)
          : createLogisticsResource(projectId, payload),
      editing ? "后勤资源已更新" : "后勤资源已创建",
    );
    if (ok) {
      setForm(null);
      setEditing(null);
      setFormError("");
    }
  }

  async function executePending() {
    if (!pending) return;
    const { kind, row } = pending;
    const action =
      kind === "delete"
        ? () => deleteLogisticsResource(projectId, row.id)
        : kind === "disable"
          ? () => disableLogisticsResource(projectId, row.id)
          : kind === "repair"
            ? () => repairLogisticsResource(projectId, row.id)
            : kind === "normalize"
              ? () => normalizeLogisticsResource(projectId, row.id)
              : () => scrapLogisticsResource(projectId, row.id);
    const messages: Record<string, string> = {
      delete: "后勤资源已删除",
      disable: "后勤资源已停用",
      repair: "后勤资源已转入维修",
      normalize: "后勤资源已恢复正常",
      scrap: "后勤资源已报废",
    };
    const ok = await run(action, messages[kind]);
    if (ok) {
      setPending(null);
      setDetail(null);
    }
  }

  const confirmTexts: Record<string, string> = {
    delete: "删除资源",
    disable: "停用资源",
    repair: "转入维修",
    normalize: "恢复正常",
    scrap: "报废资源",
  };

  return (
    <section aria-label="后勤资源档案" className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <Button
          type="button"
          onClick={() => {
            setForm(emptyResourceForm);
            setEditing(null);
            setFormError("");
          }}
        >
          新增后勤资源
        </Button>
      </div>

      <TableFilters
        onSearch={() => {
          setApplied({ search, status: statusFilter, category: categoryFilter });
          setPage(1);
        }}
        onReset={() => {
          setSearch("");
          setStatusFilter("");
          setCategoryFilter("");
          setApplied({ search: "", status: "", category: "" });
          setPage(1);
        }}
      >
        <input
          aria-label="资源搜索"
          className="rounded border bg-background px-3 py-2 text-sm"
          placeholder="编码 / 名称 / 责任人 / 位置"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />
        <select
          aria-label="资源状态筛选"
          className="rounded border bg-background px-3 py-2 text-sm"
          value={statusFilter}
          onChange={(event) => setStatusFilter(event.target.value)}
        >
          <option value="">全部状态</option>
          {options(RESOURCE_STATUS_LABELS).map((item) => (
            <option key={item.value} value={item.value}>
              {item.label}
            </option>
          ))}
        </select>
        <select
          aria-label="资源分类筛选"
          className="rounded border bg-background px-3 py-2 text-sm"
          value={categoryFilter}
          onChange={(event) => setCategoryFilter(event.target.value)}
        >
          <option value="">全部分类</option>
          {options(RESOURCE_CATEGORY_LABELS).map((item) => (
            <option key={item.value} value={item.value}>
              {item.label}
            </option>
          ))}
        </select>
      </TableFilters>

      {form ? (
        <form onSubmit={submit} className="grid gap-3 rounded-lg border p-4 sm:grid-cols-2">
          <TextField
            label="资源名称"
            required
            value={form.name}
            onChange={(value) => setForm({ ...form, name: value })}
          />
          <SelectField
            label="资源分类"
            required
            value={form.category}
            options={options(RESOURCE_CATEGORY_LABELS)}
            onChange={(value) => setForm({ ...form, category: value })}
          />
          <TextField
            label="规格"
            value={form.specification}
            onChange={(value) => setForm({ ...form, specification: value })}
          />
          <TextField
            label="数量"
            value={form.quantity}
            onChange={(value) => setForm({ ...form, quantity: value })}
          />
          <TextField
            label="单位"
            value={form.unit}
            onChange={(value) => setForm({ ...form, unit: value })}
          />
          <TextField
            label="位置"
            value={form.location}
            onChange={(value) => setForm({ ...form, location: value })}
          />
          <TextField
            label="责任人"
            value={form.owner}
            onChange={(value) => setForm({ ...form, owner: value })}
          />
          <TextField
            label="启用日期"
            type="date"
            value={form.activation_date}
            onChange={(value) => setForm({ ...form, activation_date: value })}
          />
          <TextareaField
            label="备注"
            value={form.note}
            onChange={(value) => setForm({ ...form, note: value })}
          />
          <FormError message={formError} />
          <div className="flex gap-2 sm:col-span-2">
            <Button type="submit" disabled={saving}>
              {saving ? "保存中…" : "保存资源"}
            </Button>
            <Button
              type="button"
              variant="outline"
              disabled={saving}
              onClick={() => {
                setForm(null);
                setEditing(null);
              }}
            >
              取消
            </Button>
          </div>
        </form>
      ) : null}

      {loading ? <p role="status">正在加载后勤资源…</p> : error ? sectionError(error, onRetry) : null}
      {!loading && !error && resources.length === 0 ? (
        <p data-testid="empty-state" className="text-sm text-muted-foreground">
          暂无后勤资源，请先新增资源档案。
        </p>
      ) : null}

      {rows.length > 0 ? (
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-muted-foreground">
              <th className="p-2">资源编码</th>
              <th className="p-2">名称</th>
              <th className="p-2">分类</th>
              <th className="p-2">数量</th>
              <th className="p-2">位置</th>
              <th className="p-2">责任人</th>
              <th className="p-2">状态</th>
              <th className="p-2">操作</th>
            </tr>
          </thead>
          <tbody>
            {pageRows(rows, page, PAGE_SIZE).map((row) => (
              <tr key={row.id} className="border-t">
                <td className="p-2 font-mono text-xs">{row.code}</td>
                <td className="p-2">{row.name}</td>
                <td className="p-2">{label(RESOURCE_CATEGORY_LABELS, row.category)}</td>
                <td className="p-2">
                  {formatQuantity(row.quantity)} {row.unit}
                </td>
                <td className="p-2">{row.location || "—"}</td>
                <td className="p-2">{row.owner || "—"}</td>
                <td className="p-2">
                  <StatusPill
                    toneMap={RESOURCE_STATUS_TONES}
                    labelMap={RESOURCE_STATUS_LABELS}
                    status={row.status}
                  />
                </td>
                <td className="flex flex-wrap gap-1 p-2">
                  <Button type="button" variant="outline" size="sm" onClick={() => setDetail(row)}>
                    资源详情
                  </Button>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => {
                      setEditing(row.id);
                      setFormError("");
                      setForm({
                        name: row.name,
                        category: row.category,
                        specification: row.specification,
                        quantity: row.quantity,
                        unit: row.unit,
                        location: row.location,
                        owner: row.owner,
                        activation_date: row.activation_date ?? "",
                        note: row.note,
                      });
                    }}
                  >
                    编辑资源
                  </Button>
                  {row.status === "disabled" || row.status === "scrapped" ? null : (
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => setPending({ kind: "disable", row })}
                    >
                      停用资源
                    </Button>
                  )}
                  {row.status === "repairing" ? (
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => setPending({ kind: "normalize", row })}
                    >
                      恢复正常
                    </Button>
                  ) : row.status === "normal" ? (
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => setPending({ kind: "repair", row })}
                    >
                      转入维修
                    </Button>
                  ) : null}
                  {row.status === "scrapped" ? null : (
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => setPending({ kind: "scrap", row })}
                    >
                      报废资源
                    </Button>
                  )}
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => setPending({ kind: "delete", row })}
                  >
                    删除资源
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : null}

      <Pagination total={rows.length} page={page} pageSize={PAGE_SIZE} onPageChange={setPage} />

      {detail ? (
        <DetailPanel title={`资源详情：${detail.name}`} onClose={() => setDetail(null)}>
          <DetailRow label="资源编码">{detail.code}</DetailRow>
          <DetailRow label="分类">{label(RESOURCE_CATEGORY_LABELS, detail.category)}</DetailRow>
          <DetailRow label="规格">{detail.specification || "—"}</DetailRow>
          <DetailRow label="数量">
            {formatQuantity(detail.quantity)} {detail.unit}
          </DetailRow>
          <DetailRow label="位置">{detail.location || "—"}</DetailRow>
          <DetailRow label="责任人">{detail.owner || "—"}</DetailRow>
          <DetailRow label="启用日期">{detail.activation_date ?? "—"}</DetailRow>
          <DetailRow label="状态">
            <StatusPill
              toneMap={RESOURCE_STATUS_TONES}
              labelMap={RESOURCE_STATUS_LABELS}
              status={detail.status}
            />
          </DetailRow>
          <DetailRow label="备注">{detail.note || "—"}</DetailRow>
          <DetailRow label="创建时间">{formatDateTime(detail.created_at)}</DetailRow>
          <DetailRow label="更新时间">{formatDateTime(detail.updated_at)}</DetailRow>
        </DetailPanel>
      ) : null}

      <ConfirmDialog
        open={pending !== null}
        title={pending ? `确定对「${pending.row.name}」执行${confirmTexts[pending.kind]}？` : ""}
        description="操作会立即提交到后端接口；已有业务历史的资源会被后端拒绝删除。"
        confirmText={pending ? confirmTexts[pending.kind] : "确认"}
        isConfirming={saving}
        tone={pending && (pending.kind === "delete" || pending.kind === "scrap") ? "danger" : "default"}
        onConfirm={() => void executePending()}
        onCancel={() => setPending(null)}
      />
    </section>
  );
}

interface FacilityForm {
  name: string;
  type: string;
  location: string;
  area: string;
  capacity: string;
  owner: string;
  note: string;
}

const emptyFacilityForm: FacilityForm = {
  name: "",
  type: "dormitory",
  location: "",
  area: "0",
  capacity: "0",
  owner: "",
  note: "",
};

type FacilityPending =
  | { kind: "enable" | "disable" | "repair" | "scrap" | "delete"; row: LogisticsFacility };

export function FacilitiesSection({
  projectId,
  facilities,
  loading,
  saving,
  run,
  onRetry,
  error,
}: SectionProps & { facilities: LogisticsFacility[] }) {
  const [form, setForm] = useState<FacilityForm | null>(null);
  const [editing, setEditing] = useState<string | null>(null);
  const [formError, setFormError] = useState("");
  const [search, setSearch] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [locationFilter, setLocationFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [applied, setApplied] = useState({ search: "", type: "", location: "", status: "" });
  const [page, setPage] = useState(1);
  const [detail, setDetail] = useState<LogisticsFacility | null>(null);
  const [history, setHistory] = useState<LogisticsFacilityEvent[] | null>(null);
  const [historyError, setHistoryError] = useState<unknown>(null);
  const [pending, setPending] = useState<FacilityPending | null>(null);

  const rows = useMemo(
    () =>
      facilities.filter((row) => {
        if (applied.type && row.type !== applied.type) return false;
        if (applied.status && row.status !== applied.status) return false;
        if (
          applied.location &&
          !row.location.toLowerCase().includes(applied.location.toLowerCase())
        )
          return false;
        if (
          applied.search &&
          ![row.code, row.name, row.owner].some((field) =>
            field.toLowerCase().includes(applied.search.toLowerCase()),
          )
        )
          return false;
        return true;
      }),
    [facilities, applied],
  );

  async function openDetail(row: LogisticsFacility) {
    setDetail(row);
    setHistory(null);
    setHistoryError(null);
    try {
      const response = await getLogisticsFacilityHistory(projectId, row.id);
      setHistory(response.data);
    } catch (cause) {
      setHistoryError(cause);
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!form) return;
    if (!form.name.trim()) return setFormError("请填写设施名称");
    if (!/^\d+(\.\d{1,2})?$/.test(form.area)) return setFormError("面积需为非负数，最多两位小数");
    if (!/^\d+$/.test(form.capacity)) return setFormError("容量需为非负整数");
    const payload = {
      name: form.name.trim(),
      type: form.type,
      location: form.location,
      area: form.area,
      capacity: Number(form.capacity),
      owner: form.owner,
      note: form.note,
    };
    const ok = await run(
      () =>
        editing
          ? updateLogisticsFacility(projectId, editing, payload)
          : createLogisticsFacility(projectId, payload),
      editing ? "临建设施已更新" : "临建设施已创建",
    );
    if (ok) {
      setForm(null);
      setEditing(null);
      setFormError("");
    }
  }

  async function executePending() {
    if (!pending) return;
    const { kind, row } = pending;
    const messages: Record<string, string> = {
      enable: "设施已启用",
      disable: "设施已停用",
      repair: "设施已转入维修",
      scrap: "设施已报废",
      delete: "临建设施已删除",
    };
    const ok = await run(
      () =>
        kind === "delete"
          ? deleteLogisticsFacility(projectId, row.id)
          : changeLogisticsFacilityStatus(projectId, row.id, { action: kind }),
      messages[kind],
    );
    if (ok) {
      setPending(null);
      setDetail(null);
    }
  }

  const confirmTexts: Record<string, string> = {
    enable: "启用设施",
    disable: "停用设施",
    repair: "转入维修",
    scrap: "报废设施",
    delete: "删除设施",
  };

  const nextActions = (row: LogisticsFacility): string[] => {
    if (row.status === "active") return ["repair", "disable", "scrap"];
    if (row.status === "repairing") return ["enable", "disable", "scrap"];
    if (row.status === "disabled") return ["enable", "scrap"];
    return [];
  };

  return (
    <section aria-label="临建设施" className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <Button
          type="button"
          onClick={() => {
            setForm(emptyFacilityForm);
            setEditing(null);
            setFormError("");
          }}
        >
          新增临建设施
        </Button>
      </div>

      <TableFilters
        onSearch={() => {
          setApplied({ search, type: typeFilter, location: locationFilter, status: statusFilter });
          setPage(1);
        }}
        onReset={() => {
          setSearch("");
          setTypeFilter("");
          setLocationFilter("");
          setStatusFilter("");
          setApplied({ search: "", type: "", location: "", status: "" });
          setPage(1);
        }}
      >
        <input
          aria-label="设施搜索"
          className="rounded border bg-background px-3 py-2 text-sm"
          placeholder="编号 / 名称 / 责任人"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />
        <select
          aria-label="设施类型筛选"
          className="rounded border bg-background px-3 py-2 text-sm"
          value={typeFilter}
          onChange={(event) => setTypeFilter(event.target.value)}
        >
          <option value="">全部类型</option>
          {options(FACILITY_TYPE_LABELS).map((item) => (
            <option key={item.value} value={item.value}>
              {item.label}
            </option>
          ))}
        </select>
        <input
          aria-label="设施区域筛选"
          className="rounded border bg-background px-3 py-2 text-sm"
          placeholder="区域"
          value={locationFilter}
          onChange={(event) => setLocationFilter(event.target.value)}
        />
        <select
          aria-label="设施状态筛选"
          className="rounded border bg-background px-3 py-2 text-sm"
          value={statusFilter}
          onChange={(event) => setStatusFilter(event.target.value)}
        >
          <option value="">全部状态</option>
          {options(FACILITY_STATUS_LABELS).map((item) => (
            <option key={item.value} value={item.value}>
              {item.label}
            </option>
          ))}
        </select>
      </TableFilters>

      {form ? (
        <form onSubmit={submit} className="grid gap-3 rounded-lg border p-4 sm:grid-cols-2">
          <TextField
            label="设施名称"
            required
            value={form.name}
            onChange={(value) => setForm({ ...form, name: value })}
          />
          <SelectField
            label="设施类型"
            required
            value={form.type}
            options={options(FACILITY_TYPE_LABELS)}
            onChange={(value) => setForm({ ...form, type: value })}
          />
          <TextField
            label="设施位置"
            value={form.location}
            onChange={(value) => setForm({ ...form, location: value })}
          />
          <TextField
            label="设施面积"
            value={form.area}
            onChange={(value) => setForm({ ...form, area: value })}
          />
          <TextField
            label="设施容量"
            value={form.capacity}
            onChange={(value) => setForm({ ...form, capacity: value })}
          />
          <TextField
            label="设施责任人"
            value={form.owner}
            onChange={(value) => setForm({ ...form, owner: value })}
          />
          <TextareaField
            label="设施备注"
            value={form.note}
            onChange={(value) => setForm({ ...form, note: value })}
          />
          <FormError message={formError} />
          <div className="flex gap-2 sm:col-span-2">
            <Button type="submit" disabled={saving}>
              {saving ? "保存中…" : "保存设施"}
            </Button>
            <Button
              type="button"
              variant="outline"
              disabled={saving}
              onClick={() => {
                setForm(null);
                setEditing(null);
              }}
            >
              取消
            </Button>
          </div>
        </form>
      ) : null}

      {loading ? <p role="status">正在加载临建设施…</p> : error ? sectionError(error, onRetry) : null}
      {!loading && !error && facilities.length === 0 ? (
        <p data-testid="empty-state" className="text-sm text-muted-foreground">
          暂无临建设施，请先建立设施档案。
        </p>
      ) : null}

      {rows.length > 0 ? (
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-muted-foreground">
              <th className="p-2">设施编号</th>
              <th className="p-2">名称</th>
              <th className="p-2">类型</th>
              <th className="p-2">位置</th>
              <th className="p-2">面积</th>
              <th className="p-2">容量</th>
              <th className="p-2">状态</th>
              <th className="p-2">操作</th>
            </tr>
          </thead>
          <tbody>
            {pageRows(rows, page, PAGE_SIZE).map((row) => (
              <tr key={row.id} className="border-t">
                <td className="p-2 font-mono text-xs">{row.code}</td>
                <td className="p-2">{row.name}</td>
                <td className="p-2">{label(FACILITY_TYPE_LABELS, row.type)}</td>
                <td className="p-2">{row.location || "—"}</td>
                <td className="p-2">{row.area} ㎡</td>
                <td className="p-2">{row.capacity}</td>
                <td className="p-2">
                  <StatusPill
                    toneMap={FACILITY_STATUS_TONES}
                    labelMap={FACILITY_STATUS_LABELS}
                    status={row.status}
                  />
                </td>
                <td className="flex flex-wrap gap-1 p-2">
                  <Button type="button" variant="outline" size="sm" onClick={() => void openDetail(row)}>
                    设施详情
                  </Button>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => {
                      setEditing(row.id);
                      setFormError("");
                      setForm({
                        name: row.name,
                        type: row.type,
                        location: row.location,
                        area: row.area,
                        capacity: String(row.capacity),
                        owner: row.owner,
                        note: row.note,
                      });
                    }}
                  >
                    编辑设施
                  </Button>
                  {nextActions(row).map((action) => (
                    <Button
                      key={action}
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() =>
                        setPending({ kind: action as FacilityPending["kind"], row })
                      }
                    >
                      {FACILITY_ACTION_LABELS[action]}
                    </Button>
                  ))}
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => setPending({ kind: "delete", row })}
                  >
                    删除设施
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : null}

      <Pagination total={rows.length} page={page} pageSize={PAGE_SIZE} onPageChange={setPage} />

      {detail ? (
        <DetailPanel title={`设施详情：${detail.name}`} onClose={() => setDetail(null)}>
          <DetailRow label="设施编号">{detail.code}</DetailRow>
          <DetailRow label="类型">{label(FACILITY_TYPE_LABELS, detail.type)}</DetailRow>
          <DetailRow label="位置">{detail.location || "—"}</DetailRow>
          <DetailRow label="面积">{detail.area} ㎡</DetailRow>
          <DetailRow label="容量">{detail.capacity}</DetailRow>
          <DetailRow label="责任人">{detail.owner || "—"}</DetailRow>
          <DetailRow label="状态">
            <StatusBadge
              tone={FACILITY_STATUS_TONES[detail.status] ?? "neutral"}
              label={label(FACILITY_STATUS_LABELS, detail.status)}
            />
          </DetailRow>
          <DetailRow label="备注">{detail.note || "—"}</DetailRow>
          <div className="space-y-2">
            <div className="font-medium">状态历史</div>
            {historyError ? sectionError(historyError, () => void openDetail(detail)) : null}
            {history === null && !historyError ? <p role="status">正在加载历史…</p> : null}
            {history ? <EventTimeline events={facilityEvents(history)} /> : null}
          </div>
        </DetailPanel>
      ) : null}

      <ConfirmDialog
        open={pending !== null}
        title={pending ? `确定对「${pending.row.name}」执行${confirmTexts[pending.kind]}？` : ""}
        description="设施状态变更会记录操作人与时间，可在设施详情中查看历史。"
        confirmText={pending ? confirmTexts[pending.kind] : "确认"}
        isConfirming={saving}
        tone={pending && (pending.kind === "delete" || pending.kind === "scrap") ? "danger" : "default"}
        onConfirm={() => void executePending()}
        onCancel={() => setPending(null)}
      />
    </section>
  );
}
