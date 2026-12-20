"use client";

import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { DataTable } from "@/components/ui/data-table";
import { StatusBadge, type StatusTone } from "@/components/ui/status-badge";
import {
  completeMaterialTransfer,
  confirmMaterialIssue,
  confirmMaterialReceipt,
  confirmMaterialRequisition,
  confirmMaterialReturn,
  confirmMaterialTransfer,
  confirmStocktake,
  createMaterialIssue,
  createMaterialReceipt,
  createMaterialRequisition,
  createMaterialReturn,
  createMaterialTransfer,
  createStocktake,
  listStockMovements,
  reverseMaterialReceipt,
  submitStocktake,
  updateMaterialIssue,
  updateMaterialReceipt,
  updateMaterialRequisition,
  updateStocktake,
  type MaterialDocumentLine,
  type MaterialDocumentLineInput,
  type MaterialDocumentType,
  type MaterialIssue,
  type MaterialIssueInput,
  type MaterialReceipt,
  type MaterialReceiptInput,
  type MaterialRequisition,
  type MaterialRequisitionInput,
  type MaterialReturn,
  type MaterialReturnInput,
  type MaterialStocktake,
  type MaterialStocktakeInput,
  type MaterialStocktakeLine,
  type MaterialStocktakeLineInput,
  type MaterialTransfer,
  type MaterialTransferInput,
  type MovementDirection,
  type StockMovement,
  type StockMovementFilters,
} from "@/lib/api-client";

import { OutboundSourceAllocationPanel, ReceiptUsageDestinationsPanel } from "../site-logs/material-trace-panel";
import { ProcurementSourcePanel } from "../procurement/material-link-panel";

import {
  DOCUMENT_STATUS_LABELS,
  DOCUMENT_STATUS_TONES,
  formatQuantity,
  FormError,
  MOVEMENT_DIRECTION_LABELS,
  MOVEMENT_TYPE_LABELS,
  pageRows,
  Pagination,
  SelectField,
  TableFilters,
  TextareaField,
  TextField,
  today,
  validQuantity,
} from "./shared";
import { badge, DetailPanel, DetailRow, StatCard, type SectionProps } from "./types";

const TRANSFER_STATUS_LABELS: Record<string, string> = {
  draft: "草稿",
  confirmed: "已确认",
  completed: "已完成",
};
const TRANSFER_STATUS_TONES: Record<string, StatusTone> = {
  draft: "neutral",
  confirmed: "success",
  completed: "info",
};
const STOCKTAKE_STATUS_LABELS: Record<string, string> = {
  draft: "草稿",
  submitted: "已提交",
  confirmed: "已确认",
};
const STOCKTAKE_STATUS_TONES: Record<string, StatusTone> = {
  draft: "neutral",
  submitted: "warning",
  confirmed: "success",
};
const STOCKTAKE_RESULT_LABELS: Record<string, string> = {
  gain: "盘盈",
  loss: "盘亏",
  none: "无差异",
};

interface LineForm {
  material_id: string;
  quantity: string;
  note: string;
}

type DocumentForm<T> = Omit<T, "lines"> & { lines: LineForm[] };
type ReceiptForm = DocumentForm<MaterialReceiptInput>;
type IssueForm = DocumentForm<MaterialIssueInput>;
type TransferForm = DocumentForm<MaterialTransferInput>;
type StocktakeForm = DocumentForm<MaterialStocktakeInput>;
type RequisitionFormState = DocumentForm<MaterialRequisitionInput>;
type ReturnFormState = DocumentForm<MaterialReturnInput>;

function blankLine(): LineForm {
  return { material_id: "", quantity: "", note: "" };
}

function LinesEditor({
  materials,
  lines,
  onChange,
  quantityLabel = "数量",
}: {
  materials: Array<{ id: string; name: string }>;
  lines: LineForm[];
  onChange: (lines: LineForm[]) => void;
  quantityLabel?: string;
}) {
  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-medium">明细</h3>
        <Button
          type="button"
          variant="outline"
          size="sm"
          disabled={!materials.length}
          onClick={() => onChange([...lines, blankLine()])}
        >
          增加明细
        </Button>
      </div>
      {lines.length === 0 ? <p className="text-sm text-muted-foreground">请增加至少一条明细。</p> : null}
      {lines.map((line, index) => (
        <div key={index} className="grid gap-2 rounded border p-3 sm:grid-cols-4">
          <SelectField
            label={`物料 ${index + 1}`}
            value={line.material_id}
            options={materials.map((item) => ({ value: item.id, label: item.name }))}
            onChange={(value) => {
              const next = [...lines];
              next[index] = { ...line, material_id: value };
              onChange(next);
            }}
            required
          />
          <TextField
            label={`${quantityLabel} ${index + 1}`}
            value={line.quantity}
            onChange={(value) => {
              const next = [...lines];
              next[index] = { ...line, quantity: value };
              onChange(next);
            }}
            required
          />
          <TextField
            label={`备注 ${index + 1}`}
            value={line.note}
            onChange={(value) => {
              const next = [...lines];
              next[index] = { ...line, note: value };
              onChange(next);
            }}
          />
          <div className="flex items-end">
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => onChange(lines.filter((_, lineIndex) => lineIndex !== index))}
            >
              删除明细
            </Button>
          </div>
        </div>
      ))}
    </div>
  );
}

function validateLines(lines: LineForm[], quantityLabel: string): string {
  if (lines.length === 0) return "至少需要一条明细";
  const seen = new Set<string>();
  for (const [index, line] of lines.entries()) {
    const label = `第 ${index + 1} 行`;
    if (!line.material_id) return `${label}：请选择物料`;
    if (!validQuantity(line.quantity)) return `${label}：${quantityLabel}必须大于 0，最多三位小数`;
    if (seen.has(line.material_id)) return `${label}：同一物料不能重复`;
    seen.add(line.material_id);
  }
  return "";
}

function toLines(lines: LineForm[]): MaterialDocumentLineInput[] {
  return lines.map((line) => ({
    material_id: line.material_id,
    quantity: line.quantity,
    note: line.note.trim(),
  }));
}

function toStocktakeLines(lines: LineForm[]): MaterialStocktakeLineInput[] {
  return lines.map((line) => ({
    material_id: line.material_id,
    actual_quantity: line.quantity,
    note: line.note.trim(),
  }));
}

function linesFromDocument(lines: MaterialDocumentLine[], useActual = false): LineForm[] {
  return lines.map((line) => ({
    material_id: line.material_id,
    quantity: useActual && "actual_quantity" in line ? String(line.actual_quantity) : line.quantity,
    note: line.note ?? "",
  }));
}

function DocumentLines({
  lines,
  quantityLabel = "数量",
  stocktake = false,
}: {
  lines: MaterialDocumentLine[];
  quantityLabel?: string;
  stocktake?: boolean;
}) {
  return (
    <div className="space-y-2">
      {lines.map((line, index) => {
        const stocktakeLine = stocktake ? (line as MaterialStocktakeLine) : null;
        return (
          <div key={line.id || index} className="rounded border p-3 text-sm">
            <div className="font-medium">
              第 {line.line_no} 行 · {line.material_code} {line.material_name}
            </div>
            <div className="text-muted-foreground">
              {quantityLabel}：{formatQuantity(line.quantity)} · {line.unit_code} {line.unit_name}
            </div>
            {stocktakeLine ? (
              <div className="text-muted-foreground">
                系统数量：{formatQuantity(stocktakeLine.system_quantity)} · 实盘数量：
                {formatQuantity(stocktakeLine.actual_quantity)} · 差异：{formatQuantity(stocktakeLine.variance)} · 结果：
                {STOCKTAKE_RESULT_LABELS[stocktakeLine.result] ?? stocktakeLine.result}
              </div>
            ) : null}
            {line.note ? <div className="text-muted-foreground">备注：{line.note}</div> : null}
          </div>
        );
      })}
    </div>
  );
}

function statusBadge(status: string) {
  const value = badge(DOCUMENT_STATUS_TONES, DOCUMENT_STATUS_LABELS, status);
  return <StatusBadge tone={value.tone} label={value.label} />;
}

function transferStatusBadge(status: string) {
  const value = badge(TRANSFER_STATUS_TONES, TRANSFER_STATUS_LABELS, status);
  return <StatusBadge tone={value.tone} label={value.label} />;
}

function stocktakeStatusBadge(status: string) {
  const value = badge(STOCKTAKE_STATUS_TONES, STOCKTAKE_STATUS_LABELS, status);
  return <StatusBadge tone={value.tone} label={value.label} />;
}

interface DocumentSectionProps<T> extends SectionProps {
  rows: T[];
  warehouses: Array<{ id: string; name: string }>;
  materials: Array<{ id: string; name: string }>;
}

export function ReceiptsSection({
  projectId,
  rows,
  warehouses,
  materials,
  loading,
  saving,
  run,
  onRetry,
  error,
  initialDetailId = "",
}: DocumentSectionProps<MaterialReceipt> & { initialDetailId?: string }) {
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("");
  const [queryStatus, setQueryStatus] = useState("");
  const [warehouseId, setWarehouseId] = useState("");
  const [queryWarehouseId, setQueryWarehouseId] = useState("");
  const [page, setPage] = useState(1);
  const [form, setForm] = useState<ReceiptForm | null>(null);
  const [editing, setEditing] = useState<string | null>(null);
  const [formError, setFormError] = useState("");
  const [detailId, setDetailId] = useState(initialDetailId);
  const [pending, setPending] = useState<{ item: MaterialReceipt; action: "confirm" | "reverse" } | null>(null);

  // 深链或项目切换：跟随外部指定重新定位入库单详情。
  useEffect(() => {
    setDetailId(initialDetailId);
  }, [initialDetailId, projectId]);

  const filtered = useMemo(
    () =>
      rows.filter((row) => {
        const matchesQuery = !query
          ? true
          : `${row.code}${row.supplier}${row.operator}${row.reason}${row.note}`.toLowerCase().includes(query.toLowerCase());
        return (
          matchesQuery &&
          (!queryStatus || row.status === queryStatus) &&
          (!queryWarehouseId || row.warehouse_id === queryWarehouseId)
        );
      }),
    [rows, query, queryStatus, queryWarehouseId],
  );
  const detail = rows.find((row) => row.id === detailId) ?? null;

  function openCreate() {
    setForm({
      warehouse_id: "",
      date: today(),
      supplier: "",
      operator: "",
      reason: "",
      note: "",
      lines: [blankLine()],
    });
    setEditing(null);
    setFormError("");
  }

  function openEdit(row: MaterialReceipt) {
    setForm({
      warehouse_id: row.warehouse_id,
      date: row.date,
      supplier: row.supplier,
      operator: row.operator,
      reason: row.reason,
      note: row.note,
      lines: linesFromDocument(row.lines),
    });
    setEditing(row.id);
    setFormError("");
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!form) return;
    if (!form.warehouse_id || !form.date || !form.supplier.trim() || !form.operator.trim() || !form.reason.trim()) {
      setFormError("请填写仓库、日期、供应商、经办人和入库原因");
      return;
    }
    const lineError = validateLines(form.lines, "入库数量");
    if (lineError) {
      setFormError(lineError);
      return;
    }
    setFormError("");
    const payload: MaterialReceiptInput = {
      warehouse_id: form.warehouse_id,
      date: form.date,
      supplier: form.supplier.trim(),
      operator: form.operator.trim(),
      reason: form.reason.trim(),
      note: form.note?.trim() ?? "",
      lines: toLines(form.lines),
    };
    void run(async () => {
      if (editing) await updateMaterialReceipt(projectId, editing, payload);
      else await createMaterialReceipt(projectId, payload);
      setForm(null);
      setEditing(null);
    }, editing ? "入库单已更新" : "入库单已创建（草稿）");
  }

  async function executePending() {
    if (!pending) return;
    const target = pending;
    const ok = await run(
      () =>
        target.action === "confirm"
          ? confirmMaterialReceipt(projectId, target.item.id)
          : reverseMaterialReceipt(projectId, target.item.id),
      `${target.item.code} 已${target.action === "confirm" ? "确认" : "冲销"}`,
    );
    setPending(null);
    if (ok) onRetry();
  }

  return (
    <section aria-label="入库管理" className="space-y-3">
      <div className="flex justify-end">
        <Button type="button" size="sm" onClick={openCreate} disabled={saving}>
          新增入库单
        </Button>
      </div>
      {form ? (
        <form onSubmit={submit} className="space-y-3 rounded-lg border p-4">
          <div className="grid gap-3 sm:grid-cols-3">
            <SelectField
              label="仓库"
              value={form.warehouse_id}
              options={warehouses.map((item) => ({ value: item.id, label: item.name }))}
              onChange={(value) => setForm({ ...form, warehouse_id: value })}
              required
            />
            <TextField label="日期" value={form.date} onChange={(value) => setForm({ ...form, date: value })} required />
            <TextField
              label="供应商"
              value={form.supplier}
              onChange={(value) => setForm({ ...form, supplier: value })}
              required
            />
            <TextField
              label="经办人"
              value={form.operator}
              onChange={(value) => setForm({ ...form, operator: value })}
              required
            />
            <TextField label="入库原因" value={form.reason} onChange={(value) => setForm({ ...form, reason: value })} required />
            <TextareaField label="备注" value={form.note ?? ""} onChange={(value) => setForm({ ...form, note: value })} />
          </div>
          <LinesEditor materials={materials} lines={form.lines} quantityLabel="入库数量" onChange={(lines) => setForm({ ...form, lines })} />
          <FormError message={formError} />
          <div className="flex gap-2">
            <Button type="submit" size="sm" disabled={saving}>
              保存入库单
            </Button>
            <Button type="button" variant="outline" size="sm" onClick={() => setForm(null)} disabled={saving}>
              取消
            </Button>
          </div>
        </form>
      ) : null}
      <TableFilters
        onSearch={() => {
          setQuery(search.trim());
          setQueryStatus(status);
          setQueryWarehouseId(warehouseId);
          setPage(1);
        }}
        onReset={() => {
          setSearch("");
          setQuery("");
          setStatus("");
          setQueryStatus("");
          setWarehouseId("");
          setQueryWarehouseId("");
          setPage(1);
        }}
      >
        <TextField label="入库单关键词" value={search} onChange={setSearch} />
        <SelectField
          label="状态筛选"
          value={status}
          options={Object.entries(DOCUMENT_STATUS_LABELS).map(([value, label]) => ({ value, label }))}
          onChange={setStatus}
        />
        <SelectField
          label="仓库筛选"
          value={warehouseId}
          options={warehouses.map((item) => ({ value: item.id, label: item.name }))}
          onChange={setWarehouseId}
        />
      </TableFilters>
      <DataTable
        caption="入库单列表"
        columns={[
          { key: "code", header: "单号", render: (row) => row.code },
          { key: "date", header: "日期", render: (row) => row.date },
          { key: "warehouse", header: "仓库", render: (row) => row.warehouse_name },
          { key: "supplier", header: "供应商", render: (row) => row.supplier },
          { key: "operator", header: "经办人", render: (row) => row.operator },
          { key: "reason", header: "原因", render: (row) => row.reason || "—" },
          { key: "status", header: "状态", render: (row) => statusBadge(row.status) },
          {
            key: "actions",
            header: "操作",
            render: (row) => (
              <div className="flex gap-2">
                <Button type="button" variant="outline" size="sm" onClick={() => openEdit(row)} disabled={saving}>
                  编辑入库单
                </Button>
                <Button type="button" variant="outline" size="sm" onClick={() => setDetailId(row.id)}>
                  入库单详情
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setPending({ item: row, action: "confirm" })}
                  disabled={saving || row.status !== "draft"}
                >
                  确认入库单
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setPending({ item: row, action: "reverse" })}
                  disabled={saving || row.status !== "confirmed"}
                >
                  冲销入库单
                </Button>
              </div>
            ),
          },
        ]}
        rows={pageRows(filtered, page)}
        rowKey={(row) => row.id}
        isLoading={loading}
        error={error}
        onRetry={onRetry}
        emptyTitle="暂无入库单"
      />
      <Pagination total={filtered.length} page={page} onPageChange={setPage} />
      {detail ? (
        <DetailPanel title={`入库单详情：${detail.code}`} onClose={() => setDetailId("")}>
          <DetailRow label="单号">{detail.code}</DetailRow>
          <DetailRow label="日期">{detail.date}</DetailRow>
          <DetailRow label="仓库">{detail.warehouse_code} {detail.warehouse_name}</DetailRow>
          <DetailRow label="供应商">{detail.supplier}</DetailRow>
          <DetailRow label="经办人">{detail.operator}</DetailRow>
          <DetailRow label="入库原因">{detail.reason || "—"}</DetailRow>
          <DetailRow label="备注">{detail.note || "—"}</DetailRow>
          <DetailRow label="状态">{DOCUMENT_STATUS_LABELS[detail.status] ?? detail.status}</DetailRow>
          <DetailRow label="确认时间">{detail.confirmed_at ?? "—"}</DetailRow>
          <DetailRow label="冲销单号">{detail.reversal_code ?? "—"}</DetailRow>
          <div className="space-y-2">
            <h4 className="text-sm font-medium">明细</h4>
            <DocumentLines lines={detail.lines} quantityLabel="入库数量" />
          </div>
          <ProcurementSourcePanel projectId={projectId} receiptId={detail.id} />
          <ReceiptUsageDestinationsPanel projectId={projectId} receiptId={detail.id} />
        </DetailPanel>
      ) : null}
      <ConfirmDialog
        open={pending !== null}
        title={pending ? `${pending.item.code} 将${pending.action === "confirm" ? "被确认" : "被冲销"}` : ""}
        description="确认后会调用后端接口更新单据与库存流水。"
        confirmText={pending?.action === "confirm" ? "确认入库" : "冲销"}
        isConfirming={saving}
        tone={pending?.action === "reverse" ? "danger" : "default"}
        onConfirm={() => void executePending()}
        onCancel={() => setPending(null)}
      />
    </section>
  );
}

export function IssuesSection({
  projectId,
  rows,
  warehouses,
  materials,
  loading,
  saving,
  run,
  onRetry,
  error,
}: DocumentSectionProps<MaterialIssue>) {
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("");
  const [queryStatus, setQueryStatus] = useState("");
  const [warehouseId, setWarehouseId] = useState("");
  const [queryWarehouseId, setQueryWarehouseId] = useState("");
  const [page, setPage] = useState(1);
  const [form, setForm] = useState<IssueForm | null>(null);
  const [editing, setEditing] = useState<string | null>(null);
  const [formError, setFormError] = useState("");
  const [detailId, setDetailId] = useState("");
  const [pending, setPending] = useState<MaterialIssue | null>(null);

  const filtered = useMemo(
    () =>
      rows.filter((row) => {
        const matchesQuery = !query
          ? true
          : `${row.code}${row.requester}${row.department}${row.use_location}${row.operator}${row.reason}`
              .toLowerCase()
              .includes(query.toLowerCase());
        return (
          matchesQuery &&
          (!queryStatus || row.status === queryStatus) &&
          (!queryWarehouseId || row.warehouse_id === queryWarehouseId)
        );
      }),
    [rows, query, queryStatus, queryWarehouseId],
  );
  const detail = rows.find((row) => row.id === detailId) ?? null;

  function openCreate() {
    setForm({
      warehouse_id: "",
      date: today(),
      requester: "",
      department: "",
      use_location: "",
      operator: "",
      reason: "",
      note: "",
      lines: [blankLine()],
    });
    setEditing(null);
    setFormError("");
  }

  function openEdit(row: MaterialIssue) {
    setForm({
      warehouse_id: row.warehouse_id,
      date: row.date,
      requester: row.requester,
      department: row.department,
      use_location: row.use_location,
      operator: row.operator,
      reason: row.reason,
      note: row.note,
      lines: linesFromDocument(row.lines),
    });
    setEditing(row.id);
    setFormError("");
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!form) return;
    if (
      !form.warehouse_id ||
      !form.date ||
      !form.requester.trim() ||
      !form.department.trim() ||
      !form.use_location.trim() ||
      !form.operator.trim() ||
      !form.reason.trim()
    ) {
      setFormError("请填写仓库、日期、领用人、部门、使用位置、经办人和出库原因");
      return;
    }
    const lineError = validateLines(form.lines, "出库数量");
    if (lineError) {
      setFormError(lineError);
      return;
    }
    setFormError("");
    const payload: MaterialIssueInput = {
      warehouse_id: form.warehouse_id,
      date: form.date,
      requester: form.requester.trim(),
      department: form.department.trim(),
      use_location: form.use_location.trim(),
      operator: form.operator.trim(),
      reason: form.reason.trim(),
      note: form.note?.trim() ?? "",
      lines: toLines(form.lines),
    };
    void run(async () => {
      if (editing) await updateMaterialIssue(projectId, editing, payload);
      else await createMaterialIssue(projectId, payload);
      setForm(null);
      setEditing(null);
    }, editing ? "出库单已更新" : "出库单已创建（草稿）");
  }

  async function executePending() {
    if (!pending) return;
    const target = pending;
    const ok = await run(() => confirmMaterialIssue(projectId, target.id), `${target.code} 已确认`);
    setPending(null);
    if (ok) onRetry();
  }

  return (
    <section aria-label="出库管理" className="space-y-3">
      <div className="flex justify-end">
        <Button type="button" size="sm" onClick={openCreate} disabled={saving}>
          新增出库单
        </Button>
      </div>
      {form ? (
        <form onSubmit={submit} className="space-y-3 rounded-lg border p-4">
          <div className="grid gap-3 sm:grid-cols-3">
            <SelectField
              label="仓库"
              value={form.warehouse_id}
              options={warehouses.map((item) => ({ value: item.id, label: item.name }))}
              onChange={(value) => setForm({ ...form, warehouse_id: value })}
              required
            />
            <TextField label="日期" value={form.date} onChange={(value) => setForm({ ...form, date: value })} required />
            <TextField
              label="领用人"
              value={form.requester}
              onChange={(value) => setForm({ ...form, requester: value })}
              required
            />
            <TextField
              label="领用部门"
              value={form.department}
              onChange={(value) => setForm({ ...form, department: value })}
              required
            />
            <TextField
              label="使用位置"
              value={form.use_location}
              onChange={(value) => setForm({ ...form, use_location: value })}
              required
            />
            <TextField
              label="经办人"
              value={form.operator}
              onChange={(value) => setForm({ ...form, operator: value })}
              required
            />
            <TextField label="出库原因" value={form.reason} onChange={(value) => setForm({ ...form, reason: value })} required />
            <TextareaField label="备注" value={form.note ?? ""} onChange={(value) => setForm({ ...form, note: value })} />
          </div>
          <LinesEditor materials={materials} lines={form.lines} quantityLabel="出库数量" onChange={(lines) => setForm({ ...form, lines })} />
          <FormError message={formError} />
          <div className="flex gap-2">
            <Button type="submit" size="sm" disabled={saving}>
              保存出库单
            </Button>
            <Button type="button" variant="outline" size="sm" onClick={() => setForm(null)} disabled={saving}>
              取消
            </Button>
          </div>
        </form>
      ) : null}
      <TableFilters
        onSearch={() => {
          setQuery(search.trim());
          setQueryStatus(status);
          setQueryWarehouseId(warehouseId);
          setPage(1);
        }}
        onReset={() => {
          setSearch("");
          setQuery("");
          setStatus("");
          setQueryStatus("");
          setWarehouseId("");
          setQueryWarehouseId("");
          setPage(1);
        }}
      >
        <TextField label="出库单关键词" value={search} onChange={setSearch} />
        <SelectField
          label="状态筛选"
          value={status}
          options={Object.entries(DOCUMENT_STATUS_LABELS).map(([value, label]) => ({ value, label }))}
          onChange={setStatus}
        />
        <SelectField
          label="仓库筛选"
          value={warehouseId}
          options={warehouses.map((item) => ({ value: item.id, label: item.name }))}
          onChange={setWarehouseId}
        />
      </TableFilters>
      <DataTable
        caption="出库单列表"
        columns={[
          { key: "code", header: "单号", render: (row) => row.code },
          { key: "date", header: "日期", render: (row) => row.date },
          { key: "warehouse", header: "仓库", render: (row) => row.warehouse_name },
          { key: "requester", header: "领用人", render: (row) => row.requester },
          { key: "department", header: "部门", render: (row) => row.department },
          { key: "operator", header: "经办人", render: (row) => row.operator },
          { key: "reason", header: "原因", render: (row) => row.reason || "—" },
          { key: "status", header: "状态", render: (row) => statusBadge(row.status) },
          {
            key: "actions",
            header: "操作",
            render: (row) => (
              <div className="flex gap-2">
                <Button type="button" variant="outline" size="sm" onClick={() => openEdit(row)} disabled={saving}>
                  编辑出库单
                </Button>
                <Button type="button" variant="outline" size="sm" onClick={() => setDetailId(row.id)}>
                  出库单详情
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setPending(row)}
                  disabled={saving || row.status !== "draft"}
                >
                  确认出库单
                </Button>
              </div>
            ),
          },
        ]}
        rows={pageRows(filtered, page)}
        rowKey={(row) => row.id}
        isLoading={loading}
        error={error}
        onRetry={onRetry}
        emptyTitle="暂无出库单"
      />
      <Pagination total={filtered.length} page={page} onPageChange={setPage} />
      {detail ? (
        <DetailPanel title={`出库单详情：${detail.code}`} onClose={() => setDetailId("")}>
          <DetailRow label="单号">{detail.code}</DetailRow>
          <DetailRow label="日期">{detail.date}</DetailRow>
          <DetailRow label="仓库">{detail.warehouse_code} {detail.warehouse_name}</DetailRow>
          <DetailRow label="领用人">{detail.requester}</DetailRow>
          <DetailRow label="部门">{detail.department}</DetailRow>
          <DetailRow label="使用位置">{detail.use_location}</DetailRow>
          <DetailRow label="经办人">{detail.operator}</DetailRow>
          <DetailRow label="出库原因">{detail.reason || "—"}</DetailRow>
          <DetailRow label="备注">{detail.note || "—"}</DetailRow>
          <DetailRow label="状态">{DOCUMENT_STATUS_LABELS[detail.status] ?? detail.status}</DetailRow>
          <DetailRow label="确认时间">{detail.confirmed_at ?? "—"}</DetailRow>
          <div className="space-y-2">
            <h4 className="text-sm font-medium">明细</h4>
            <DocumentLines lines={detail.lines} quantityLabel="出库数量" />
          </div>
        </DetailPanel>
      ) : null}
      <ConfirmDialog
        open={pending !== null}
        title={pending ? `${pending.code} 将被确认` : ""}
        description="确认后会调用后端接口扣减库存并生成库存流水。"
        confirmText="确认出库"
        isConfirming={saving}
        onConfirm={() => void executePending()}
        onCancel={() => setPending(null)}
      />
    </section>
  );
}

export function TransfersSection({
  projectId,
  rows,
  warehouses,
  materials,
  loading,
  saving,
  run,
  onRetry,
  error,
}: DocumentSectionProps<MaterialTransfer>) {
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("");
  const [queryStatus, setQueryStatus] = useState("");
  const [warehouseId, setWarehouseId] = useState("");
  const [queryWarehouseId, setQueryWarehouseId] = useState("");
  const [page, setPage] = useState(1);
  const [form, setForm] = useState<TransferForm | null>(null);
  const [formError, setFormError] = useState("");
  const [detailId, setDetailId] = useState("");
  const [pending, setPending] = useState<{ item: MaterialTransfer; action: "confirm" | "complete" } | null>(null);

  const filtered = useMemo(
    () =>
      rows.filter((row) => {
        const matchesQuery = !query
          ? true
          : `${row.code}${row.from_warehouse_name}${row.to_warehouse_name}${row.operator}${row.reason}`
              .toLowerCase()
              .includes(query.toLowerCase());
        return (
          matchesQuery &&
          (!queryStatus || row.status === queryStatus) &&
          (!queryWarehouseId ||
            row.from_warehouse_id === queryWarehouseId ||
            row.to_warehouse_id === queryWarehouseId)
        );
      }),
    [rows, query, queryStatus, queryWarehouseId],
  );
  const detail = rows.find((row) => row.id === detailId) ?? null;

  function openCreate() {
    setForm({
      from_warehouse_id: "",
      to_warehouse_id: "",
      date: today(),
      operator: "",
      reason: "",
      note: "",
      lines: [blankLine()],
    });
    setFormError("");
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!form) return;
    if (
      !form.from_warehouse_id ||
      !form.to_warehouse_id ||
      form.from_warehouse_id === form.to_warehouse_id ||
      !form.date ||
      !form.operator.trim() ||
      !form.reason.trim()
    ) {
      setFormError("请选择不同的源仓库和目标仓库，并填写日期、经办人和调拨原因");
      return;
    }
    const lineError = validateLines(form.lines, "调拨数量");
    if (lineError) {
      setFormError(lineError);
      return;
    }
    setFormError("");
    const payload: MaterialTransferInput = {
      from_warehouse_id: form.from_warehouse_id,
      to_warehouse_id: form.to_warehouse_id,
      date: form.date,
      operator: form.operator.trim(),
      reason: form.reason.trim(),
      note: form.note?.trim() ?? "",
      lines: toLines(form.lines),
    };
    void run(async () => {
      await createMaterialTransfer(projectId, payload);
      setForm(null);
    }, "调拨单已创建（草稿）");
  }

  async function executePending() {
    if (!pending) return;
    const target = pending;
    const ok = await run(
      () =>
        target.action === "confirm"
          ? confirmMaterialTransfer(projectId, target.item.id)
          : completeMaterialTransfer(projectId, target.item.id),
      `${target.item.code} 已${target.action === "confirm" ? "确认" : "完成"}`,
    );
    setPending(null);
    if (ok) onRetry();
  }

  return (
    <section aria-label="仓库调拨" className="space-y-3">
      <div className="flex justify-end">
        <Button type="button" size="sm" onClick={openCreate} disabled={saving}>
          新增调拨单
        </Button>
      </div>
      {form ? (
        <form onSubmit={submit} className="space-y-3 rounded-lg border p-4">
          <div className="grid gap-3 sm:grid-cols-3">
            <SelectField
              label="源仓库"
              value={form.from_warehouse_id}
              options={warehouses.map((item) => ({ value: item.id, label: item.name }))}
              onChange={(value) => setForm({ ...form, from_warehouse_id: value })}
              required
            />
            <SelectField
              label="目标仓库"
              value={form.to_warehouse_id}
              options={warehouses.map((item) => ({ value: item.id, label: item.name }))}
              onChange={(value) => setForm({ ...form, to_warehouse_id: value })}
              required
            />
            <TextField label="日期" value={form.date} onChange={(value) => setForm({ ...form, date: value })} required />
            <TextField
              label="经办人"
              value={form.operator}
              onChange={(value) => setForm({ ...form, operator: value })}
              required
            />
            <TextField label="调拨原因" value={form.reason} onChange={(value) => setForm({ ...form, reason: value })} required />
            <TextareaField label="备注" value={form.note ?? ""} onChange={(value) => setForm({ ...form, note: value })} />
          </div>
          <LinesEditor materials={materials} lines={form.lines} onChange={(lines) => setForm({ ...form, lines })} />
          <FormError message={formError} />
          <div className="flex gap-2">
            <Button type="submit" size="sm" disabled={saving}>
              保存调拨单
            </Button>
            <Button type="button" variant="outline" size="sm" onClick={() => setForm(null)} disabled={saving}>
              取消
            </Button>
          </div>
        </form>
      ) : null}
      <TableFilters
        onSearch={() => {
          setQuery(search.trim());
          setQueryStatus(status);
          setQueryWarehouseId(warehouseId);
          setPage(1);
        }}
        onReset={() => {
          setSearch("");
          setQuery("");
          setStatus("");
          setQueryStatus("");
          setWarehouseId("");
          setQueryWarehouseId("");
          setPage(1);
        }}
      >
        <TextField label="调拨单关键词" value={search} onChange={setSearch} />
        <SelectField
          label="状态筛选"
          value={status}
          options={Object.entries(TRANSFER_STATUS_LABELS).map(([value, label]) => ({ value, label }))}
          onChange={setStatus}
        />
        <SelectField
          label="仓库筛选"
          value={warehouseId}
          options={warehouses.map((item) => ({ value: item.id, label: item.name }))}
          onChange={setWarehouseId}
        />
      </TableFilters>
      <DataTable
        caption="调拨单列表"
        columns={[
          { key: "code", header: "单号", render: (row) => row.code },
          { key: "date", header: "日期", render: (row) => row.date },
          { key: "from", header: "源仓库", render: (row) => row.from_warehouse_name },
          { key: "to", header: "目标仓库", render: (row) => row.to_warehouse_name },
          { key: "operator", header: "经办人", render: (row) => row.operator },
          { key: "reason", header: "原因", render: (row) => row.reason || "—" },
          { key: "status", header: "状态", render: (row) => transferStatusBadge(row.status) },
          {
            key: "actions",
            header: "操作",
            render: (row) => (
              <div className="flex gap-2">
                <Button type="button" variant="outline" size="sm" onClick={() => setDetailId(row.id)}>
                  调拨单详情
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setPending({ item: row, action: "confirm" })}
                  disabled={saving || row.status !== "draft"}
                >
                  确认调拨单
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setPending({ item: row, action: "complete" })}
                  disabled={saving || row.status !== "confirmed"}
                >
                  完成调拨单
                </Button>
              </div>
            ),
          },
        ]}
        rows={pageRows(filtered, page)}
        rowKey={(row) => row.id}
        isLoading={loading}
        error={error}
        onRetry={onRetry}
        emptyTitle="暂无调拨单"
      />
      <Pagination total={filtered.length} page={page} onPageChange={setPage} />
      {detail ? (
        <DetailPanel title={`调拨单详情：${detail.code}`} onClose={() => setDetailId("")}>
          <DetailRow label="单号">{detail.code}</DetailRow>
          <DetailRow label="日期">{detail.date}</DetailRow>
          <DetailRow label="源仓库">{detail.from_warehouse_code} {detail.from_warehouse_name}</DetailRow>
          <DetailRow label="目标仓库">{detail.to_warehouse_code} {detail.to_warehouse_name}</DetailRow>
          <DetailRow label="经办人">{detail.operator}</DetailRow>
          <DetailRow label="调拨原因">{detail.reason || "—"}</DetailRow>
          <DetailRow label="备注">{detail.note || "—"}</DetailRow>
          <DetailRow label="状态">{TRANSFER_STATUS_LABELS[detail.status] ?? detail.status}</DetailRow>
          <DetailRow label="确认时间">{detail.confirmed_at ?? "—"}</DetailRow>
          <DetailRow label="完成时间">{detail.completed_at ?? "—"}</DetailRow>
          <div className="space-y-2">
            <h4 className="text-sm font-medium">明细</h4>
            <DocumentLines lines={detail.lines} quantityLabel="调拨数量" />
          </div>
        </DetailPanel>
      ) : null}
      <ConfirmDialog
        open={pending !== null}
        title={pending ? `${pending.item.code} 将${pending.action === "confirm" ? "被确认" : "被完成"}` : ""}
        description="确认后会调用后端接口更新调拨单与库存流水。"
        confirmText={pending?.action === "confirm" ? "确认调拨" : "完成调拨"}
        isConfirming={saving}
        onConfirm={() => void executePending()}
        onCancel={() => setPending(null)}
      />
    </section>
  );
}

export function StocktakesSection({
  projectId,
  rows,
  warehouses,
  materials,
  loading,
  saving,
  run,
  onRetry,
  error,
}: DocumentSectionProps<MaterialStocktake>) {
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("");
  const [queryStatus, setQueryStatus] = useState("");
  const [warehouseId, setWarehouseId] = useState("");
  const [queryWarehouseId, setQueryWarehouseId] = useState("");
  const [page, setPage] = useState(1);
  const [form, setForm] = useState<StocktakeForm | null>(null);
  const [editing, setEditing] = useState<string | null>(null);
  const [formError, setFormError] = useState("");
  const [detailId, setDetailId] = useState("");
  const [pending, setPending] = useState<{ item: MaterialStocktake; action: "submit" | "confirm" } | null>(null);

  const filtered = useMemo(
    () =>
      rows.filter((row) => {
        const matchesQuery = !query
          ? true
          : `${row.code}${row.warehouse_name}${row.reason}${row.operator}${row.note}`
              .toLowerCase()
              .includes(query.toLowerCase());
        return (
          matchesQuery &&
          (!queryStatus || row.status === queryStatus) &&
          (!queryWarehouseId || row.warehouse_id === queryWarehouseId)
        );
      }),
    [rows, query, queryStatus, queryWarehouseId],
  );
  const detail = rows.find((row) => row.id === detailId) ?? null;

  function openCreate() {
    setForm({
      warehouse_id: "",
      date: today(),
      reason: "",
      note: "",
      operator: "",
      lines: [blankLine()],
    });
    setEditing(null);
    setFormError("");
  }

  function openEdit(row: MaterialStocktake) {
    setForm({
      warehouse_id: row.warehouse_id,
      date: row.date,
      reason: row.reason,
      note: row.note,
      operator: row.operator,
      lines: linesFromDocument(row.lines, true),
    });
    setEditing(row.id);
    setFormError("");
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!form) return;
    if (!form.warehouse_id || !form.date || !form.reason.trim() || !form.operator.trim()) {
      setFormError("请填写仓库、日期、盘点原因和经办人");
      return;
    }
    const lineError = validateLines(form.lines, "实盘数量");
    if (lineError) {
      setFormError(lineError);
      return;
    }
    setFormError("");
    const payload: MaterialStocktakeInput = {
      warehouse_id: form.warehouse_id,
      date: form.date,
      reason: form.reason.trim(),
      note: form.note?.trim() ?? "",
      operator: form.operator.trim(),
      lines: toStocktakeLines(form.lines),
    };
    void run(async () => {
      if (editing) await updateStocktake(projectId, editing, payload);
      else await createStocktake(projectId, payload);
      setForm(null);
      setEditing(null);
    }, editing ? "盘点单已更新" : "盘点单已创建（草稿）");
  }

  async function executePending() {
    if (!pending) return;
    const target = pending;
    await run(
      () =>
        target.action === "submit"
          ? submitStocktake(projectId, target.item.id)
          : confirmStocktake(projectId, target.item.id),
      `${target.item.code} 已${target.action === "submit" ? "提交" : "确认"}`,
    );
    setPending(null);
  }

  return (
    <section aria-label="库存盘点" className="space-y-3">
      <div className="flex justify-end">
        <Button type="button" size="sm" onClick={openCreate} disabled={saving}>
          新增盘点单
        </Button>
      </div>
      {form ? (
        <form onSubmit={submit} className="space-y-3 rounded-lg border p-4">
          <div className="grid gap-3 sm:grid-cols-3">
            <SelectField
              label="仓库"
              value={form.warehouse_id}
              options={warehouses.map((item) => ({ value: item.id, label: item.name }))}
              onChange={(value) => setForm({ ...form, warehouse_id: value })}
              required
            />
            <TextField label="日期" value={form.date} onChange={(value) => setForm({ ...form, date: value })} required />
            <TextField
              label="经办人"
              value={form.operator}
              onChange={(value) => setForm({ ...form, operator: value })}
              required
            />
            <TextField label="盘点原因" value={form.reason} onChange={(value) => setForm({ ...form, reason: value })} required />
            <TextareaField label="备注" value={form.note ?? ""} onChange={(value) => setForm({ ...form, note: value })} />
          </div>
          <LinesEditor
            materials={materials}
            lines={form.lines}
            quantityLabel="实盘数量"
            onChange={(lines) => setForm({ ...form, lines })}
          />
          <FormError message={formError} />
          <div className="flex gap-2">
            <Button type="submit" size="sm" disabled={saving}>
              保存盘点单
            </Button>
            <Button type="button" variant="outline" size="sm" onClick={() => setForm(null)} disabled={saving}>
              取消
            </Button>
          </div>
        </form>
      ) : null}
      <TableFilters
        onSearch={() => {
          setQuery(search.trim());
          setQueryStatus(status);
          setQueryWarehouseId(warehouseId);
          setPage(1);
        }}
        onReset={() => {
          setSearch("");
          setQuery("");
          setStatus("");
          setQueryStatus("");
          setWarehouseId("");
          setQueryWarehouseId("");
          setPage(1);
        }}
      >
        <TextField label="盘点单关键词" value={search} onChange={setSearch} />
        <SelectField
          label="状态筛选"
          value={status}
          options={Object.entries(STOCKTAKE_STATUS_LABELS).map(([value, label]) => ({ value, label }))}
          onChange={setStatus}
        />
        <SelectField
          label="仓库筛选"
          value={warehouseId}
          options={warehouses.map((item) => ({ value: item.id, label: item.name }))}
          onChange={setWarehouseId}
        />
      </TableFilters>
      <DataTable
        caption="盘点单列表"
        columns={[
          { key: "code", header: "单号", render: (row) => row.code },
          { key: "date", header: "日期", render: (row) => row.date },
          { key: "warehouse", header: "仓库", render: (row) => row.warehouse_name },
          { key: "reason", header: "盘点原因", render: (row) => row.reason },
          { key: "operator", header: "经办人", render: (row) => row.operator },
          { key: "status", header: "状态", render: (row) => stocktakeStatusBadge(row.status) },
          {
            key: "actions",
            header: "操作",
            render: (row) => (
              <div className="flex gap-2">
                <Button type="button" variant="outline" size="sm" onClick={() => openEdit(row)} disabled={saving}>
                  编辑盘点单
                </Button>
                <Button type="button" variant="outline" size="sm" onClick={() => setDetailId(row.id)}>
                  盘点单详情
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setPending({ item: row, action: "submit" })}
                  disabled={saving || row.status !== "draft"}
                >
                  提交盘点单
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setPending({ item: row, action: "confirm" })}
                  disabled={saving || row.status !== "submitted"}
                >
                  确认盘点单
                </Button>
              </div>
            ),
          },
        ]}
        rows={pageRows(filtered, page)}
        rowKey={(row) => row.id}
        isLoading={loading}
        error={error}
        onRetry={onRetry}
        emptyTitle="暂无盘点单"
      />
      <Pagination total={filtered.length} page={page} onPageChange={setPage} />
      {detail ? (
        <DetailPanel title={`盘点单详情：${detail.code}`} onClose={() => setDetailId("")}>
          <DetailRow label="单号">{detail.code}</DetailRow>
          <DetailRow label="日期">{detail.date}</DetailRow>
          <DetailRow label="仓库">{detail.warehouse_code} {detail.warehouse_name}</DetailRow>
          <DetailRow label="盘点原因">{detail.reason}</DetailRow>
          <DetailRow label="经办人">{detail.operator}</DetailRow>
          <DetailRow label="备注">{detail.note || "—"}</DetailRow>
          <DetailRow label="状态">{STOCKTAKE_STATUS_LABELS[detail.status] ?? detail.status}</DetailRow>
          <DetailRow label="提交时间">{detail.submitted_at ?? "—"}</DetailRow>
          <DetailRow label="确认时间">{detail.confirmed_at ?? "—"}</DetailRow>
          <div className="space-y-2">
            <h4 className="text-sm font-medium">明细</h4>
            <DocumentLines lines={detail.lines} quantityLabel="实盘数量" stocktake />
          </div>
        </DetailPanel>
      ) : null}
      <ConfirmDialog
        open={pending !== null}
        title={pending ? `${pending.item.code} 将${pending.action === "submit" ? "被提交" : "被确认"}` : ""}
        description="提交或确认盘点单会调用后端接口，差异与库存流水由后端计算。"
        confirmText={pending?.action === "submit" ? "提交盘点" : "确认盘点"}
        isConfirming={saving}
        onConfirm={() => void executePending()}
        onCancel={() => setPending(null)}
      />
    </section>
  );
}

type RequisitionView = "requisitions" | "returns";

export function RequisitionsSection({
  projectId,
  requisitions,
  returns,
  summary,
  warehouses,
  materials,
  loading,
  saving,
  run,
  onRetry,
  error,
}: SectionProps & {
  requisitions: MaterialRequisition[];
  returns: MaterialReturn[];
  summary: { requisition_count: number; confirmed_count: number; draft_count: number; total_quantity: string };
  warehouses: Array<{ id: string; name: string }>;
  materials: Array<{ id: string; name: string }>;
}) {
  const [view, setView] = useState<RequisitionView>("requisitions");
  const [requisitionForm, setRequisitionForm] = useState<RequisitionFormState | null>(null);
  const [editingRequisition, setEditingRequisition] = useState<string | null>(null);
  const [returnForm, setReturnForm] = useState<ReturnFormState | null>(null);
  const [formError, setFormError] = useState("");
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("");
  const [queryStatus, setQueryStatus] = useState("");
  const [warehouseId, setWarehouseId] = useState("");
  const [queryWarehouseId, setQueryWarehouseId] = useState("");
  const [page, setPage] = useState(1);
  const [detail, setDetail] = useState<{ kind: RequisitionView; id: string } | null>(null);
  const [pending, setPending] = useState<{ kind: RequisitionView; item: MaterialRequisition | MaterialReturn } | null>(null);

  const filteredRequisitions = useMemo(
    () =>
      requisitions.filter((row) => {
        const matchesQuery = !query
          ? true
          : `${row.code}${row.requester}${row.department}${row.use_location}${row.purpose}${row.operator}`
              .toLowerCase()
              .includes(query.toLowerCase());
        return (
          matchesQuery &&
          (!queryStatus || row.status === queryStatus) &&
          (!queryWarehouseId || row.warehouse_id === queryWarehouseId)
        );
      }),
    [requisitions, query, queryStatus, queryWarehouseId],
  );
  const filteredReturns = useMemo(
    () =>
      returns.filter((row) => {
        const matchesQuery = !query
          ? true
          : `${row.code}${row.requisition_code}${row.reason}${row.operator}`.toLowerCase().includes(query.toLowerCase());
        return matchesQuery && (!queryStatus || row.status === queryStatus);
      }),
    [returns, query, queryStatus],
  );
  const requisitionDetail =
    detail?.kind === "requisitions" ? requisitions.find((row) => row.id === detail.id) ?? null : null;
  const returnDetail = detail?.kind === "returns" ? returns.find((row) => row.id === detail.id) ?? null : null;

  function openRequisitionCreate() {
    setRequisitionForm({
      warehouse_id: "",
      date: today(),
      requester: "",
      department: "",
      use_location: "",
      purpose: "",
      operator: "",
      note: "",
      lines: [blankLine()],
    });
    setEditingRequisition(null);
    setFormError("");
  }

  function openRequisitionEdit(row: MaterialRequisition) {
    setRequisitionForm({
      warehouse_id: row.warehouse_id,
      date: row.date,
      requester: row.requester,
      department: row.department,
      use_location: row.use_location,
      purpose: row.purpose,
      operator: row.operator,
      note: row.note,
      lines: linesFromDocument(row.lines),
    });
    setEditingRequisition(row.id);
    setFormError("");
  }

  function openReturnCreate() {
    const source = requisitions.find((row) => row.status === "confirmed") ?? requisitions[0];
    setReturnForm({
      requisition_id: source?.id ?? "",
      warehouse_id: source?.warehouse_id ?? "",
      date: today(),
      reason: "",
      operator: "",
      note: "",
      lines: source ? linesFromDocument(source.lines) : [blankLine()],
    });
    setFormError("");
  }

  function chooseRequisition(requisitionId: string) {
    if (!returnForm) return;
    const source = requisitions.find((row) => row.id === requisitionId);
    setReturnForm({
      ...returnForm,
      requisition_id: requisitionId,
      warehouse_id: source?.warehouse_id ?? returnForm.warehouse_id,
      lines: source ? linesFromDocument(source.lines) : returnForm.lines,
    });
  }

  function submitRequisition(event: FormEvent) {
    event.preventDefault();
    if (!requisitionForm) return;
    if (
      !requisitionForm.warehouse_id ||
      !requisitionForm.date ||
      !requisitionForm.requester.trim() ||
      !requisitionForm.department.trim() ||
      !requisitionForm.use_location.trim() ||
      !requisitionForm.purpose.trim() ||
      !requisitionForm.operator.trim()
    ) {
      setFormError("请填写仓库、日期、领用人、部门、使用位置、用途和经办人");
      return;
    }
    const lineError = validateLines(requisitionForm.lines, "领用数量");
    if (lineError) {
      setFormError(lineError);
      return;
    }
    setFormError("");
    const payload: MaterialRequisitionInput = {
      warehouse_id: requisitionForm.warehouse_id,
      date: requisitionForm.date,
      requester: requisitionForm.requester.trim(),
      department: requisitionForm.department.trim(),
      use_location: requisitionForm.use_location.trim(),
      purpose: requisitionForm.purpose.trim(),
      operator: requisitionForm.operator.trim(),
      note: requisitionForm.note?.trim() ?? "",
      lines: toLines(requisitionForm.lines),
    };
    void run(async () => {
      if (editingRequisition) await updateMaterialRequisition(projectId, editingRequisition, payload);
      else await createMaterialRequisition(projectId, payload);
      setRequisitionForm(null);
      setEditingRequisition(null);
    }, editingRequisition ? "领用单已更新" : "领用单已创建（草稿）");
  }

  function submitReturn(event: FormEvent) {
    event.preventDefault();
    if (!returnForm) return;
    if (!returnForm.requisition_id || !returnForm.warehouse_id || !returnForm.date || !returnForm.reason.trim() || !returnForm.operator.trim()) {
      setFormError("请选择关联领用单和仓库，并填写日期、退库原因与经办人");
      return;
    }
    const lineError = validateLines(returnForm.lines, "退库数量");
    if (lineError) {
      setFormError(lineError);
      return;
    }
    setFormError("");
    const payload: MaterialReturnInput = {
      requisition_id: returnForm.requisition_id,
      warehouse_id: returnForm.warehouse_id,
      date: returnForm.date,
      reason: returnForm.reason.trim(),
      operator: returnForm.operator.trim(),
      note: returnForm.note?.trim() ?? "",
      lines: toLines(returnForm.lines),
    };
    void run(async () => {
      await createMaterialReturn(projectId, payload);
      setReturnForm(null);
    }, "退库单已创建（草稿）");
  }

  async function executePending() {
    if (!pending) return;
    const target = pending;
    await run(
      () =>
        target.kind === "requisitions"
          ? confirmMaterialRequisition(projectId, target.item.id)
          : confirmMaterialReturn(projectId, target.item.id),
      `${target.item.code} 已确认`,
    );
    setPending(null);
  }

  return (
    <section aria-label="项目领用与退库" className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-4">
        <StatCard label="领用单数" value={String(summary.requisition_count)} />
        <StatCard label="已确认领用" value={String(summary.confirmed_count)} />
        <StatCard label="草稿领用" value={String(summary.draft_count)} />
        <StatCard label="领用总量" value={formatQuantity(summary.total_quantity)} />
      </div>
      <div className="flex gap-2">
        <Button
          type="button"
          variant={view === "requisitions" ? "default" : "outline"}
          size="sm"
          onClick={() => {
            setView("requisitions");
            setFormError("");
          }}
        >
          领用单列表
        </Button>
        <Button
          type="button"
          variant={view === "returns" ? "default" : "outline"}
          size="sm"
          onClick={() => {
            setView("returns");
            setFormError("");
          }}
        >
          退库单列表
        </Button>
      </div>

      {view === "requisitions" ? (
        <div className="space-y-3">
          <div className="flex justify-end">
            <Button type="button" size="sm" onClick={openRequisitionCreate} disabled={saving}>
              新增领用单
            </Button>
          </div>
          {requisitionForm ? (
            <form onSubmit={submitRequisition} className="space-y-3 rounded-lg border p-4">
              <div className="grid gap-3 sm:grid-cols-3">
                <SelectField
                  label="仓库"
                  value={requisitionForm.warehouse_id}
                  options={warehouses.map((item) => ({ value: item.id, label: item.name }))}
                  onChange={(value) => setRequisitionForm({ ...requisitionForm, warehouse_id: value })}
                  required
                />
                <TextField
                  label="日期"
                  value={requisitionForm.date}
                  onChange={(value) => setRequisitionForm({ ...requisitionForm, date: value })}
                  required
                />
                <TextField
                  label="领用人"
                  value={requisitionForm.requester}
                  onChange={(value) => setRequisitionForm({ ...requisitionForm, requester: value })}
                  required
                />
                <TextField
                  label="领用部门"
                  value={requisitionForm.department}
                  onChange={(value) => setRequisitionForm({ ...requisitionForm, department: value })}
                  required
                />
                <TextField
                  label="使用位置"
                  value={requisitionForm.use_location}
                  onChange={(value) => setRequisitionForm({ ...requisitionForm, use_location: value })}
                  required
                />
                <TextField
                  label="用途"
                  value={requisitionForm.purpose}
                  onChange={(value) => setRequisitionForm({ ...requisitionForm, purpose: value })}
                  required
                />
                <TextField
                  label="经办人"
                  value={requisitionForm.operator}
                  onChange={(value) => setRequisitionForm({ ...requisitionForm, operator: value })}
                  required
                />
                <TextareaField
                  label="备注"
                  value={requisitionForm.note ?? ""}
                  onChange={(value) => setRequisitionForm({ ...requisitionForm, note: value })}
                />
              </div>
              <LinesEditor
                materials={materials}
                lines={requisitionForm.lines}
                quantityLabel="领用数量"
                onChange={(lines) => setRequisitionForm({ ...requisitionForm, lines })}
              />
              <FormError message={formError} />
              <div className="flex gap-2">
                <Button type="submit" size="sm" disabled={saving}>
                  保存领用单
                </Button>
                <Button type="button" variant="outline" size="sm" onClick={() => setRequisitionForm(null)} disabled={saving}>
                  取消
                </Button>
              </div>
            </form>
          ) : null}
          <DataTable
            caption="领用单列表"
            columns={[
              { key: "code", header: "单号", render: (row) => row.code },
              { key: "date", header: "日期", render: (row) => row.date },
              { key: "requester", header: "领用人", render: (row) => row.requester },
              { key: "purpose", header: "用途", render: (row) => row.purpose },
              { key: "returned", header: "已退数量", render: (row) => formatQuantity(row.returned_quantity) },
              { key: "status", header: "状态", render: (row) => statusBadge(row.status) },
              {
                key: "actions",
                header: "操作",
                render: (row) => (
                  <div className="flex gap-2">
                    <Button type="button" variant="outline" size="sm" onClick={() => openRequisitionEdit(row)} disabled={saving}>
                      编辑领用单
                    </Button>
                    <Button type="button" variant="outline" size="sm" onClick={() => setDetail({ kind: "requisitions", id: row.id })}>
                      领用单详情
                    </Button>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => setPending({ kind: "requisitions", item: row })}
                      disabled={saving || row.status !== "draft"}
                    >
                      确认领用单
                    </Button>
                  </div>
                ),
              },
            ]}
            rows={pageRows(filteredRequisitions, page)}
            rowKey={(row) => row.id}
            isLoading={loading}
            error={error}
            onRetry={onRetry}
            emptyTitle="暂无领用单"
          />
          {requisitionDetail ? (
            <DetailPanel title={`领用单详情：${requisitionDetail.code}`} onClose={() => setDetail(null)}>
              <DetailRow label="单号">{requisitionDetail.code}</DetailRow>
              <DetailRow label="日期">{requisitionDetail.date}</DetailRow>
              <DetailRow label="仓库">{requisitionDetail.warehouse_code} {requisitionDetail.warehouse_name}</DetailRow>
              <DetailRow label="领用人">{requisitionDetail.requester}</DetailRow>
              <DetailRow label="部门">{requisitionDetail.department}</DetailRow>
              <DetailRow label="使用位置">{requisitionDetail.use_location}</DetailRow>
              <DetailRow label="用途">{requisitionDetail.purpose}</DetailRow>
              <DetailRow label="经办人">{requisitionDetail.operator}</DetailRow>
              <DetailRow label="已退数量">{formatQuantity(requisitionDetail.returned_quantity)}</DetailRow>
              <DetailRow label="状态">{DOCUMENT_STATUS_LABELS[requisitionDetail.status] ?? requisitionDetail.status}</DetailRow>
              <div className="space-y-2">
                <h4 className="text-sm font-medium">明细</h4>
                <DocumentLines lines={requisitionDetail.lines} quantityLabel="领用数量" />
              </div>
            </DetailPanel>
          ) : null}
        </div>
      ) : (
        <div className="space-y-3">
          <div className="flex justify-end">
            <Button type="button" size="sm" onClick={openReturnCreate} disabled={saving}>
              新增退库单
            </Button>
          </div>
          {returnForm ? (
            <form onSubmit={submitReturn} className="space-y-3 rounded-lg border p-4">
              <div className="grid gap-3 sm:grid-cols-3">
                <SelectField
                  label="关联领用单"
                  value={returnForm.requisition_id}
                  options={requisitions.map((item) => ({ value: item.id, label: item.code }))}
                  onChange={chooseRequisition}
                  required
                />
                <SelectField
                  label="仓库"
                  value={returnForm.warehouse_id}
                  options={warehouses.map((item) => ({ value: item.id, label: item.name }))}
                  onChange={(value) => setReturnForm({ ...returnForm, warehouse_id: value })}
                  required
                />
                <TextField
                  label="日期"
                  value={returnForm.date}
                  onChange={(value) => setReturnForm({ ...returnForm, date: value })}
                  required
                />
                <TextField
                  label="经办人"
                  value={returnForm.operator}
                  onChange={(value) => setReturnForm({ ...returnForm, operator: value })}
                  required
                />
                <TextField
                  label="退库原因"
                  value={returnForm.reason}
                  onChange={(value) => setReturnForm({ ...returnForm, reason: value })}
                  required
                />
                <TextareaField
                  label="备注"
                  value={returnForm.note ?? ""}
                  onChange={(value) => setReturnForm({ ...returnForm, note: value })}
                />
              </div>
              <LinesEditor
                materials={materials}
                lines={returnForm.lines}
                quantityLabel="退库数量"
                onChange={(lines) => setReturnForm({ ...returnForm, lines })}
              />
              <FormError message={formError} />
              <div className="flex gap-2">
                <Button type="submit" size="sm" disabled={saving}>
                  保存退库单
                </Button>
                <Button type="button" variant="outline" size="sm" onClick={() => setReturnForm(null)} disabled={saving}>
                  取消
                </Button>
              </div>
            </form>
          ) : null}
          <DataTable
            caption="退库单列表"
            columns={[
              { key: "code", header: "单号", render: (row) => row.code },
              { key: "date", header: "日期", render: (row) => row.date },
              { key: "requisition", header: "关联领用单", render: (row) => row.requisition_code },
              { key: "reason", header: "退库原因", render: (row) => row.reason },
              { key: "operator", header: "经办人", render: (row) => row.operator },
              { key: "status", header: "状态", render: (row) => statusBadge(row.status) },
              {
                key: "actions",
                header: "操作",
                render: (row) => (
                  <div className="flex gap-2">
                    <Button type="button" variant="outline" size="sm" onClick={() => setDetail({ kind: "returns", id: row.id })}>
                      退库单详情
                    </Button>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => setPending({ kind: "returns", item: row })}
                      disabled={saving || row.status !== "draft"}
                    >
                      确认退库单
                    </Button>
                  </div>
                ),
              },
            ]}
            rows={pageRows(filteredReturns, page)}
            rowKey={(row) => row.id}
            isLoading={loading}
            error={error}
            onRetry={onRetry}
            emptyTitle="暂无退库单"
          />
          {returnDetail ? (
            <DetailPanel title={`退库单详情：${returnDetail.code}`} onClose={() => setDetail(null)}>
              <DetailRow label="单号">{returnDetail.code}</DetailRow>
              <DetailRow label="关联领用单">{returnDetail.requisition_code}</DetailRow>
              <DetailRow label="日期">{returnDetail.date}</DetailRow>
              <DetailRow label="仓库">{returnDetail.warehouse_code} {returnDetail.warehouse_name}</DetailRow>
              <DetailRow label="退库原因">{returnDetail.reason}</DetailRow>
              <DetailRow label="经办人">{returnDetail.operator}</DetailRow>
              <DetailRow label="状态">{DOCUMENT_STATUS_LABELS[returnDetail.status] ?? returnDetail.status}</DetailRow>
              <div className="space-y-2">
                <h4 className="text-sm font-medium">明细</h4>
                <DocumentLines lines={returnDetail.lines} quantityLabel="退库数量" />
              </div>
            </DetailPanel>
          ) : null}
        </div>
      )}

      <TableFilters
        onSearch={() => {
          setQuery(search.trim());
          setQueryStatus(status);
          setQueryWarehouseId(warehouseId);
          setPage(1);
        }}
        onReset={() => {
          setSearch("");
          setQuery("");
          setStatus("");
          setQueryStatus("");
          setWarehouseId("");
          setQueryWarehouseId("");
          setPage(1);
        }}
      >
        <TextField label={view === "requisitions" ? "领用单关键词" : "退库单关键词"} value={search} onChange={setSearch} />
        <SelectField
          label="状态筛选"
          value={status}
          options={Object.entries(DOCUMENT_STATUS_LABELS)
            .filter(([value]) => value === "draft" || value === "confirmed")
            .map(([value, label]) => ({ value, label }))}
          onChange={setStatus}
        />
        {view === "requisitions" ? (
          <SelectField
            label="仓库筛选"
            value={warehouseId}
            options={warehouses.map((item) => ({ value: item.id, label: item.name }))}
            onChange={setWarehouseId}
          />
        ) : null}
      </TableFilters>
      <Pagination
        total={view === "requisitions" ? filteredRequisitions.length : filteredReturns.length}
        page={page}
        onPageChange={setPage}
      />
      <ConfirmDialog
        open={pending !== null}
        title={pending ? `${pending.item.code} 将被确认` : ""}
        description="确认后会调用后端接口更新领用或退库单据。"
        confirmText={pending?.kind === "requisitions" ? "确认领用" : "确认退库"}
        isConfirming={saving}
        onConfirm={() => void executePending()}
        onCancel={() => setPending(null)}
      />
    </section>
  );
}

export function MovementsSection({
  projectId,
  rows: initialRows,
  warehouses,
  materials,
  loading,
  onRetry,
  error,
  initialDetailId = "",
}: DocumentSectionProps<StockMovement> & { initialDetailId?: string }) {
  const [rows, setRows] = useState<StockMovement[]>(initialRows);
  const [materialId, setMaterialId] = useState("");
  const [warehouseId, setWarehouseId] = useState("");
  const [direction, setDirection] = useState<"" | MovementDirection>("");
  const [documentType, setDocumentType] = useState<"" | MaterialDocumentType>("");
  const [documentId, setDocumentId] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [filters, setFilters] = useState<StockMovementFilters>({});
  const [queryLoading, setQueryLoading] = useState(false);
  const [queryError, setQueryError] = useState<unknown>(null);
  const [page, setPage] = useState(1);
  const [detailId, setDetailId] = useState(initialDetailId);
  const requestRef = useRef(0);

  useEffect(() => {
    const requestId = ++requestRef.current;
    let current = true;
    setRows(initialRows);
    setQueryLoading(true);
    setQueryError(null);
    listStockMovements(projectId, filters)
      .then((result) => {
        if (!current || requestRef.current !== requestId) return;
        setRows(result.data);
      })
      .catch((cause: unknown) => {
        if (current && requestRef.current === requestId) setQueryError(cause);
      })
      .finally(() => {
        if (current && requestRef.current === requestId) setQueryLoading(false);
      });
    return () => {
      current = false;
    };
  }, [projectId, initialRows, filters]);

  const detail = rows.find((row) => row.id === detailId) ?? null;

  function applyFilters() {
    setFilters({
      ...(materialId ? { material_id: materialId } : {}),
      ...(warehouseId ? { warehouse_id: warehouseId } : {}),
      ...(direction ? { direction } : {}),
      ...(documentType ? { document_type: documentType } : {}),
      ...(documentId.trim() ? { document_id: documentId.trim() } : {}),
      ...(dateFrom ? { date_from: dateFrom } : {}),
      ...(dateTo ? { date_to: dateTo } : {}),
    });
    setPage(1);
  }

  function resetFilters() {
    setMaterialId("");
    setWarehouseId("");
    setDirection("");
    setDocumentType("");
    setDocumentId("");
    setDateFrom("");
    setDateTo("");
    setFilters({});
    setPage(1);
  }

  return (
    <section aria-label="库存流水" className="space-y-3">
      <p role="note" className="text-xs text-muted-foreground">
        流水方向、变动前后余额与关联单据均由后端返回，前端只按后端字段筛选和展示。
      </p>
      <TableFilters
        onSearch={applyFilters}
        onReset={resetFilters}
      >
        <SelectField
          label="物料筛选"
          value={materialId}
          options={materials.map((item) => ({ value: item.id, label: item.name }))}
          onChange={setMaterialId}
        />
        <SelectField
          label="仓库筛选"
          value={warehouseId}
          options={warehouses.map((item) => ({ value: item.id, label: item.name }))}
          onChange={setWarehouseId}
        />
        <SelectField
          label="方向筛选"
          value={direction}
          options={Object.entries(MOVEMENT_DIRECTION_LABELS).map(([value, label]) => ({ value, label }))}
          onChange={(value) => setDirection(value as "" | MovementDirection)}
        />
        <SelectField
          label="单据类型筛选"
          value={documentType}
          options={Object.entries(MOVEMENT_TYPE_LABELS).map(([value, label]) => ({ value, label }))}
          onChange={(value) => setDocumentType(value as "" | MaterialDocumentType)}
        />
        <TextField label="单据编号" value={documentId} onChange={setDocumentId} />
        <TextField label="开始日期" value={dateFrom} onChange={setDateFrom} />
        <TextField label="结束日期" value={dateTo} onChange={setDateTo} />
      </TableFilters>
      <DataTable
        caption="库存流水列表"
        columns={[
          { key: "code", header: "流水编号", render: (row) => row.id },
          { key: "date", header: "日期", render: (row) => row.date },
          { key: "material", header: "物料", render: (row) => `${row.material_code} ${row.material_name}` },
          { key: "warehouse", header: "仓库", render: (row) => `${row.warehouse_code} ${row.warehouse_name}` },
          {
            key: "direction",
            header: "方向",
            render: (row) => (
              <StatusBadge
                tone={row.direction === "in" ? "success" : "warning"}
                label={MOVEMENT_DIRECTION_LABELS[row.direction] ?? row.direction}
              />
            ),
          },
          { key: "quantity", header: "数量", render: (row) => formatQuantity(row.quantity) },
          { key: "balance", header: "变动后余额", render: (row) => formatQuantity(row.balance_after) },
          { key: "type", header: "单据类型", render: (row) => MOVEMENT_TYPE_LABELS[row.document_type] ?? row.document_type },
          { key: "document", header: "关联单据", render: (row) => row.document_code },
          { key: "operator", header: "经办人", render: (row) => row.operator },
          {
            key: "actions",
            header: "操作",
            render: (row) => (
              <Button type="button" variant="outline" size="sm" onClick={() => setDetailId(row.id)}>
                流水详情
              </Button>
            ),
          },
        ]}
        rows={pageRows(rows, page)}
        rowKey={(row) => row.id}
        isLoading={loading || queryLoading}
        error={queryError ?? error}
        onRetry={() => {
          setFilters((value) => ({ ...value }));
          onRetry();
        }}
        emptyTitle="暂无库存流水"
      />
      <Pagination total={rows.length} page={page} onPageChange={setPage} />
      {detail ? (
        <DetailPanel title={`流水详情：${detail.id}`} onClose={() => setDetailId("")}>
          <DetailRow label="流水编号">{detail.id}</DetailRow>
          <DetailRow label="项目">{detail.project_id}</DetailRow>
          <DetailRow label="物料">{detail.material_code} {detail.material_name}</DetailRow>
          <DetailRow label="仓库">{detail.warehouse_code} {detail.warehouse_name}</DetailRow>
          <DetailRow label="方向">{MOVEMENT_DIRECTION_LABELS[detail.direction] ?? detail.direction}</DetailRow>
          <DetailRow label="数量">{formatQuantity(detail.quantity)}</DetailRow>
          <DetailRow label="变动前数量">{formatQuantity(detail.before_quantity)}</DetailRow>
          <DetailRow label="变动后数量">{formatQuantity(detail.after_quantity)}</DetailRow>
          <DetailRow label="变动前余额">{formatQuantity(detail.balance_before)}</DetailRow>
          <DetailRow label="变动后余额">{formatQuantity(detail.balance_after)}</DetailRow>
          <DetailRow label="日期">{detail.date}</DetailRow>
          <DetailRow label="单据类型">{MOVEMENT_TYPE_LABELS[detail.document_type] ?? detail.document_type}</DetailRow>
          <DetailRow label="单据编号">{detail.document_code}</DetailRow>
          <DetailRow label="经办人">{detail.operator}</DetailRow>
          <DetailRow label="原因">{detail.reason || "—"}</DetailRow>
          <DetailRow label="备注">{detail.note || "—"}</DetailRow>
          <DetailRow label="关联单据">
            {detail.reference_document_code
              ? `${detail.reference_document_type ?? ""} ${detail.reference_document_code}`
              : "—"}
          </DetailRow>
          <DetailRow label="对方仓库">{detail.counterparty_warehouse_name ?? "—"}</DetailRow>
          <DetailRow label="创建时间">{detail.created_at}</DetailRow>
          {detail.direction === "out" ? (
            <OutboundSourceAllocationPanel projectId={projectId} movementId={detail.id} />
          ) : null}
        </DetailPanel>
      ) : null}
    </section>
  );
}

