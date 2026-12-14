"use client";

import { useMemo, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { DataTable } from "@/components/ui/data-table";
import { StatusBadge } from "@/components/ui/status-badge";
import {
  createMaterial,
  createMaterialCategory,
  createMaterialUnit,
  createMaterialWarehouse,
  deleteMaterial,
  deleteMaterialCategory,
  deleteMaterialUnit,
  deleteMaterialWarehouse,
  describeApiError,
  disableMaterial,
  disableMaterialCategory,
  disableMaterialUnit,
  disableMaterialWarehouse,
  updateMaterial,
  updateMaterialCategory,
  updateMaterialUnit,
  updateMaterialWarehouse,
  updateStockMinStock,
  type CategoryInput,
  type Material,
  type MaterialAlert,
  type MaterialCategory,
  type MaterialInput,
  type Stock,
  type UnitInput,
  type UnitOfMeasure,
  type Warehouse,
  type WarehouseInput,
} from "@/lib/api-client";

import {
  enabledStatus,
  formatQuantity,
  FormError,
  pageRows,
  Pagination,
  SelectField,
  statValue,
  statusText,
  TableFilters,
  TextField,
  validQuantity,
} from "./shared";
import {
  DetailPanel,
  DetailRow,
  StatCard,
  type MaterialsData,
  type SectionProps,
} from "./types";

function enabledBadge(status: string | undefined) {
  return <StatusBadge tone={status === "active" ? "success" : "neutral"} label={statusText(status)} />;
}

function sectionError(error: unknown, onRetry: () => void) {
  const detail = describeApiError(error);
  return (
    <div role="alert" className="space-y-2 rounded-lg border p-4 text-sm">
      <p className="font-medium">{detail.title}</p>
      <p className="text-muted-foreground">{detail.description}</p>
      <Button type="button" variant="outline" size="sm" onClick={onRetry}>
        重试
      </Button>
    </div>
  );
}

export function OverviewSection({ data, loading, onRetry, error }: SectionProps & { data: MaterialsData }) {
  if (loading) return <p role="status">正在加载物料总览…</p>;
  if (error) return sectionError(error, onRetry);
  const overview = data.overview;
  if (!overview) return <p role="status">暂无总览数据，请刷新后重试。</p>;

  const stats = [
    { label: "物料档案", value: statValue(overview.material_count) },
    { label: "物料分类", value: statValue(overview.category_count) },
    { label: "计量单位", value: statValue(overview.unit_count) },
    { label: "仓库", value: statValue(overview.warehouse_count) },
    { label: "库存记录", value: statValue(overview.stock_record_count) },
    { label: "库存流水", value: statValue(overview.movement_count) },
    { label: "入库单", value: statValue(overview.receipt_count) },
    { label: "出库单", value: statValue(overview.issue_count) },
    { label: "调拨单", value: statValue(overview.transfer_count) },
    { label: "盘点单", value: statValue(overview.stocktake_count) },
    { label: "领用单", value: statValue(overview.requisition_count) },
    { label: "退库单", value: statValue(overview.return_count) },
    { label: "草稿单据", value: statValue(overview.draft_document_count) },
    { label: "已确认单据", value: statValue(overview.confirmed_document_count) },
    { label: "库存总量", value: formatQuantity(overview.total_quantity) },
    { label: "可用库存", value: formatQuantity(overview.available_quantity) },
    { label: "锁定库存", value: formatQuantity(overview.locked_quantity) },
    { label: "库存预警", value: statValue(overview.alert_count) },
  ];

  return (
    <section aria-label="物料总览" className="space-y-3">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {stats.map((item) => (
          <StatCard key={item.label} label={item.label} value={item.value} />
        ))}
      </div>
      <p role="note" className="text-xs text-muted-foreground">
        总览指标均由后端接口计算，前端仅展示，不参与库存余额计算。
      </p>
    </section>
  );
}

type CatalogPending =
  | { kind: "category-disable" | "category-delete"; id: string; name: string }
  | { kind: "unit-disable" | "unit-delete"; id: string; name: string }
  | null;

export function CatalogsSection({
  projectId,
  categories,
  units,
  loading,
  saving,
  run,
  onRetry,
  error,
}: SectionProps & { categories: MaterialCategory[]; units: UnitOfMeasure[] }) {
  const [categoryForm, setCategoryForm] = useState<CategoryInput | null>(null);
  const [unitForm, setUnitForm] = useState<UnitInput | null>(null);
  const [editingCategory, setEditingCategory] = useState<string | null>(null);
  const [editingUnit, setEditingUnit] = useState<string | null>(null);
  const [categoryError, setCategoryError] = useState("");
  const [unitError, setUnitError] = useState("");
  const [categorySearch, setCategorySearch] = useState("");
  const [categoryQuery, setCategoryQuery] = useState("");
  const [unitSearch, setUnitSearch] = useState("");
  const [unitQuery, setUnitQuery] = useState("");
  const [categoryPage, setCategoryPage] = useState(1);
  const [unitPage, setUnitPage] = useState(1);
  const [detail, setDetail] = useState<{ kind: "category" | "unit"; id: string } | null>(null);
  const [pending, setPending] = useState<CatalogPending>(null);

  const filteredCategories = useMemo(
    () =>
      categories.filter((row) =>
        !categoryQuery
          ? true
          : `${row.code}${row.name}${row.note ?? ""}`.toLowerCase().includes(categoryQuery.toLowerCase()),
      ),
    [categories, categoryQuery],
  );
  const filteredUnits = useMemo(
    () =>
      units.filter((row) =>
        !unitQuery ? true : `${row.code}${row.name}${row.note ?? ""}`.toLowerCase().includes(unitQuery.toLowerCase()),
      ),
    [units, unitQuery],
  );

  function openCategoryCreate() {
    setCategoryForm({ code: "", name: "", parent_id: null, note: "" });
    setEditingCategory(null);
    setCategoryError("");
  }

  function openCategoryEdit(row: MaterialCategory) {
    setCategoryForm({ code: row.code, name: row.name, parent_id: row.parent_id, note: row.note });
    setEditingCategory(row.id);
    setCategoryError("");
  }

  function openUnitCreate() {
    setUnitForm({ code: "", name: "", note: "" });
    setEditingUnit(null);
    setUnitError("");
  }

  function openUnitEdit(row: UnitOfMeasure) {
    setUnitForm({ code: row.code, name: row.name, note: row.note });
    setEditingUnit(row.id);
    setUnitError("");
  }

  function submitCategory(event: FormEvent) {
    event.preventDefault();
    if (!categoryForm) return;
    if (!categoryForm.code.trim() || !categoryForm.name.trim()) {
      setCategoryError("请填写分类编码和分类名称");
      return;
    }
    setCategoryError("");
    const payload: CategoryInput = {
      code: categoryForm.code.trim(),
      name: categoryForm.name.trim(),
      parent_id: categoryForm.parent_id || null,
      note: categoryForm.note?.trim() ?? "",
    };
    void run(async () => {
      if (editingCategory) await updateMaterialCategory(projectId, editingCategory, payload);
      else await createMaterialCategory(projectId, payload);
      setCategoryForm(null);
      setEditingCategory(null);
    }, editingCategory ? "物料分类已更新" : "物料分类已创建");
  }

  function submitUnit(event: FormEvent) {
    event.preventDefault();
    if (!unitForm) return;
    if (!unitForm.code.trim() || !unitForm.name.trim()) {
      setUnitError("请填写单位编码和单位名称");
      return;
    }
    setUnitError("");
    const payload: UnitInput = {
      code: unitForm.code.trim(),
      name: unitForm.name.trim(),
      note: unitForm.note?.trim() ?? "",
    };
    void run(async () => {
      if (editingUnit) await updateMaterialUnit(projectId, editingUnit, payload);
      else await createMaterialUnit(projectId, payload);
      setUnitForm(null);
      setEditingUnit(null);
    }, editingUnit ? "计量单位已更新" : "计量单位已创建");
  }

  async function executePending() {
    if (!pending) return;
    const target = pending;
    const action = () => {
      if (target.kind === "category-disable") return disableMaterialCategory(projectId, target.id);
      if (target.kind === "category-delete") return deleteMaterialCategory(projectId, target.id);
      if (target.kind === "unit-disable") return disableMaterialUnit(projectId, target.id);
      return deleteMaterialUnit(projectId, target.id);
    };
    await run(action, `${target.name} 已${target.kind.endsWith("delete") ? "删除" : "停用"}`);
    setPending(null);
  }

  const categoryDetail = detail?.kind === "category" ? categories.find((row) => row.id === detail.id) : undefined;
  const unitDetail = detail?.kind === "unit" ? units.find((row) => row.id === detail.id) : undefined;

  return (
    <section aria-label="分类与单位" className="space-y-6">
      <div className="space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="font-medium">物料分类</h3>
          <Button type="button" size="sm" onClick={openCategoryCreate} disabled={saving}>
            新增分类
          </Button>
        </div>
        {categoryForm ? (
          <form onSubmit={submitCategory} className="grid gap-3 rounded-lg border p-4 sm:grid-cols-2">
            <TextField
              label="分类编码"
              value={categoryForm.code}
              onChange={(value) => setCategoryForm({ ...categoryForm, code: value })}
              required
            />
            <TextField
              label="分类名称"
              value={categoryForm.name}
              onChange={(value) => setCategoryForm({ ...categoryForm, name: value })}
              required
            />
            <SelectField
              label="上级分类"
              value={categoryForm.parent_id ?? ""}
              options={categories
                .filter((row) => row.id !== editingCategory)
                .map((row) => ({ value: row.id, label: row.name }))}
              onChange={(value) => setCategoryForm({ ...categoryForm, parent_id: value || null })}
            />
            <TextField
              label="分类备注"
              value={categoryForm.note ?? ""}
              onChange={(value) => setCategoryForm({ ...categoryForm, note: value })}
            />
            <FormError message={categoryError} />
            <div className="flex gap-2 sm:col-span-2">
              <Button type="submit" size="sm" disabled={saving}>
                保存分类
              </Button>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => setCategoryForm(null)}
                disabled={saving}
              >
                取消
              </Button>
            </div>
          </form>
        ) : null}
        <TableFilters
          onSearch={() => {
            setCategoryQuery(categorySearch.trim());
            setCategoryPage(1);
          }}
          onReset={() => {
            setCategorySearch("");
            setCategoryQuery("");
            setCategoryPage(1);
          }}
        >
          <TextField label="分类关键词" value={categorySearch} onChange={setCategorySearch} />
        </TableFilters>
        <DataTable
          caption="物料分类列表"
          columns={[
            { key: "code", header: "编码", render: (row) => row.code },
            { key: "name", header: "名称", render: (row) => row.name },
            {
              key: "parent",
              header: "上级分类",
              render: (row) => categories.find((item) => item.id === row.parent_id)?.name ?? "—",
            },
            {
              key: "status",
              header: "状态",
              render: (row) => enabledBadge(enabledStatus(row.status)),
            },
            {
              key: "actions",
              header: "操作",
              render: (row) => (
                <div className="flex gap-2">
                  <Button type="button" variant="outline" size="sm" onClick={() => openCategoryEdit(row)} disabled={saving}>
                    编辑分类
                  </Button>
                  <Button type="button" variant="outline" size="sm" onClick={() => setDetail({ kind: "category", id: row.id })}>
                    分类详情
                  </Button>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => setPending({ kind: "category-disable", id: row.id, name: row.name })}
                    disabled={saving || row.status !== "active"}
                  >
                    停用分类
                  </Button>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => setPending({ kind: "category-delete", id: row.id, name: row.name })}
                    disabled={saving}
                  >
                    删除分类
                  </Button>
                </div>
              ),
            },
          ]}
          rows={pageRows(filteredCategories, categoryPage)}
          rowKey={(row) => row.id}
          isLoading={loading}
          error={error}
          onRetry={onRetry}
          emptyTitle="暂无物料分类"
        />
        <Pagination total={filteredCategories.length} page={categoryPage} onPageChange={setCategoryPage} />
        {categoryDetail ? (
          <DetailPanel title={`分类详情：${categoryDetail.name}`} onClose={() => setDetail(null)}>
            <DetailRow label="编码">{categoryDetail.code}</DetailRow>
            <DetailRow label="上级分类">
              {categories.find((item) => item.id === categoryDetail.parent_id)?.name ?? "—"}
            </DetailRow>
            <DetailRow label="备注">{categoryDetail.note || "—"}</DetailRow>
            <DetailRow label="状态">{statusText(categoryDetail.status)}</DetailRow>
            <DetailRow label="创建时间">{categoryDetail.created_at}</DetailRow>
          </DetailPanel>
        ) : null}
      </div>

      <div className="space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="font-medium">计量单位</h3>
          <Button type="button" size="sm" onClick={openUnitCreate} disabled={saving}>
            新增单位
          </Button>
        </div>
        {unitForm ? (
          <form onSubmit={submitUnit} className="grid gap-3 rounded-lg border p-4 sm:grid-cols-2">
            <TextField
              label="单位编码"
              value={unitForm.code}
              onChange={(value) => setUnitForm({ ...unitForm, code: value })}
              required
            />
            <TextField
              label="单位名称"
              value={unitForm.name}
              onChange={(value) => setUnitForm({ ...unitForm, name: value })}
              required
            />
            <TextField
              label="单位备注"
              value={unitForm.note ?? ""}
              onChange={(value) => setUnitForm({ ...unitForm, note: value })}
            />
            <FormError message={unitError} />
            <div className="flex gap-2 sm:col-span-2">
              <Button type="submit" size="sm" disabled={saving}>
                保存单位
              </Button>
              <Button type="button" variant="outline" size="sm" onClick={() => setUnitForm(null)} disabled={saving}>
                取消
              </Button>
            </div>
          </form>
        ) : null}
        <TableFilters
          onSearch={() => {
            setUnitQuery(unitSearch.trim());
            setUnitPage(1);
          }}
          onReset={() => {
            setUnitSearch("");
            setUnitQuery("");
            setUnitPage(1);
          }}
        >
          <TextField label="单位关键词" value={unitSearch} onChange={setUnitSearch} />
        </TableFilters>
        <DataTable
          caption="计量单位列表"
          columns={[
            { key: "code", header: "编码", render: (row) => row.code },
            { key: "name", header: "名称", render: (row) => row.name },
            { key: "note", header: "备注", render: (row) => row.note || "—" },
            { key: "status", header: "状态", render: (row) => enabledBadge(enabledStatus(row.status)) },
            {
              key: "actions",
              header: "操作",
              render: (row) => (
                <div className="flex gap-2">
                  <Button type="button" variant="outline" size="sm" onClick={() => openUnitEdit(row)} disabled={saving}>
                    编辑单位
                  </Button>
                  <Button type="button" variant="outline" size="sm" onClick={() => setDetail({ kind: "unit", id: row.id })}>
                    单位详情
                  </Button>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => setPending({ kind: "unit-disable", id: row.id, name: row.name })}
                    disabled={saving || row.status !== "active"}
                  >
                    停用单位
                  </Button>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => setPending({ kind: "unit-delete", id: row.id, name: row.name })}
                    disabled={saving}
                  >
                    删除单位
                  </Button>
                </div>
              ),
            },
          ]}
          rows={pageRows(filteredUnits, unitPage)}
          rowKey={(row) => row.id}
          isLoading={loading}
          error={error}
          onRetry={onRetry}
          emptyTitle="暂无计量单位"
        />
        <Pagination total={filteredUnits.length} page={unitPage} onPageChange={setUnitPage} />
        {unitDetail ? (
          <DetailPanel title={`单位详情：${unitDetail.name}`} onClose={() => setDetail(null)}>
            <DetailRow label="编码">{unitDetail.code}</DetailRow>
            <DetailRow label="备注">{unitDetail.note || "—"}</DetailRow>
            <DetailRow label="状态">{statusText(unitDetail.status)}</DetailRow>
            <DetailRow label="创建时间">{unitDetail.created_at}</DetailRow>
          </DetailPanel>
        ) : null}
      </div>

      <ConfirmDialog
        open={pending !== null}
        title={pending ? `${pending.name} 将${pending.kind.endsWith("delete") ? "被删除" : "被停用"}` : ""}
        description="该操作会提交到后端接口，请确认。"
        confirmText={pending?.kind.endsWith("delete") ? "删除" : "停用"}
        isConfirming={saving}
        tone="danger"
        onConfirm={() => void executePending()}
        onCancel={() => setPending(null)}
      />
    </section>
  );
}

export function MaterialsSection({
  projectId,
  materials,
  categories,
  units,
  loading,
  saving,
  run,
  onRetry,
  error,
}: SectionProps & { materials: Material[]; categories: MaterialCategory[]; units: UnitOfMeasure[] }) {
  const [form, setForm] = useState<MaterialInput | null>(null);
  const [editing, setEditing] = useState<string | null>(null);
  const [formError, setFormError] = useState("");
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [queryCategoryId, setQueryCategoryId] = useState("");
  const [unitId, setUnitId] = useState("");
  const [queryUnitId, setQueryUnitId] = useState("");
  const [page, setPage] = useState(1);
  const [detailId, setDetailId] = useState("");
  const [pending, setPending] = useState<{ kind: "disable" | "delete"; item: Material } | null>(null);

  const filtered = useMemo(
    () =>
      materials.filter((row) => {
        const matchesQuery = !query
          ? true
          : `${row.code}${row.name}${row.specification}${row.brand}`.toLowerCase().includes(query.toLowerCase());
        return (
          matchesQuery &&
          (!queryCategoryId || row.category_id === queryCategoryId) &&
          (!queryUnitId || row.unit_id === queryUnitId)
        );
      }),
    [materials, query, queryCategoryId, queryUnitId],
  );
  const detail = materials.find((row) => row.id === detailId) ?? null;

  function openCreate() {
    setForm({
      name: "",
      category_id: "",
      unit_id: "",
      specification: "",
      brand: "",
      technical_params: "",
      note: "",
      min_stock: "0",
    });
    setEditing(null);
    setFormError("");
  }

  function openEdit(row: Material) {
    setForm({
      name: row.name,
      category_id: row.category_id,
      unit_id: row.unit_id,
      specification: row.specification,
      brand: row.brand,
      technical_params: row.technical_params,
      note: row.note,
      min_stock: row.min_stock,
    });
    setEditing(row.id);
    setFormError("");
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!form) return;
    if (!form.name.trim() || !form.category_id || !form.unit_id) {
      setFormError("请填写名称、分类和单位");
      return;
    }
    if (!validQuantity(form.min_stock, true)) {
      setFormError("安全库存必须是不小于 0 的数字，最多三位小数");
      return;
    }
    setFormError("");
    const payload: MaterialInput = {
      name: form.name.trim(),
      category_id: form.category_id,
      unit_id: form.unit_id,
      specification: form.specification?.trim() ?? "",
      brand: form.brand?.trim() ?? "",
      technical_params: form.technical_params?.trim() ?? "",
      note: form.note?.trim() ?? "",
      min_stock: form.min_stock,
    };
    void run(async () => {
      if (editing) await updateMaterial(projectId, editing, payload);
      else await createMaterial(projectId, payload);
      setForm(null);
      setEditing(null);
    }, editing ? "物料档案已更新" : "物料档案已创建");
  }

  async function executePending() {
    if (!pending) return;
    const target = pending;
    const ok = await run(
      () => (target.kind === "disable" ? disableMaterial(projectId, target.item.id) : deleteMaterial(projectId, target.item.id)),
      `${target.item.name} 已${target.kind === "disable" ? "停用" : "删除"}`,
    );
    setPending(null);
    if (ok && detailId === target.item.id) setDetailId("");
  }

  const categoryName = (id: string) => categories.find((item) => item.id === id)?.name ?? id;
  const unitName = (id: string) => units.find((item) => item.id === id)?.name ?? id;

  return (
    <section aria-label="物料档案" className="space-y-3">
      <div className="flex justify-end">
        <Button type="button" size="sm" onClick={openCreate} disabled={saving}>
          新增物料
        </Button>
      </div>
      {form ? (
        <form onSubmit={submit} className="grid gap-3 rounded-lg border p-4 sm:grid-cols-3">
          <TextField label="物料名称" value={form.name} onChange={(value) => setForm({ ...form, name: value })} required />
          <SelectField
            label="物料分类"
            value={form.category_id}
            options={categories.map((item) => ({ value: item.id, label: item.name }))}
            onChange={(value) => setForm({ ...form, category_id: value })}
            required
          />
          <SelectField
            label="计量单位"
            value={form.unit_id}
            options={units.map((item) => ({ value: item.id, label: item.name }))}
            onChange={(value) => setForm({ ...form, unit_id: value })}
            required
          />
          <TextField
            label="规格型号"
            value={form.specification ?? ""}
            onChange={(value) => setForm({ ...form, specification: value })}
          />
          <TextField label="品牌" value={form.brand ?? ""} onChange={(value) => setForm({ ...form, brand: value })} />
          <TextField
            label="技术参数"
            value={form.technical_params ?? ""}
            onChange={(value) => setForm({ ...form, technical_params: value })}
          />
          <TextField
            label="安全库存"
            value={form.min_stock}
            onChange={(value) => setForm({ ...form, min_stock: value })}
            required
          />
          <TextField label="备注" value={form.note ?? ""} onChange={(value) => setForm({ ...form, note: value })} />
          <FormError message={formError} />
          <div className="flex gap-2 sm:col-span-3">
            <Button type="submit" size="sm" disabled={saving}>
              保存物料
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
          setQueryCategoryId(categoryId);
          setQueryUnitId(unitId);
          setPage(1);
        }}
        onReset={() => {
          setSearch("");
          setQuery("");
          setCategoryId("");
          setQueryCategoryId("");
          setUnitId("");
          setQueryUnitId("");
          setPage(1);
        }}
      >
        <TextField label="物料关键词" value={search} onChange={setSearch} />
        <SelectField
          label="分类筛选"
          value={categoryId}
          options={categories.map((item) => ({ value: item.id, label: item.name }))}
          onChange={setCategoryId}
        />
        <SelectField
          label="单位筛选"
          value={unitId}
          options={units.map((item) => ({ value: item.id, label: item.name }))}
          onChange={setUnitId}
        />
      </TableFilters>
      <DataTable
        caption="物料档案列表"
        columns={[
          { key: "code", header: "编码", render: (row) => row.code },
          { key: "name", header: "名称", render: (row) => row.name },
          { key: "category", header: "分类", render: (row) => categoryName(row.category_id) },
          { key: "unit", header: "单位", render: (row) => unitName(row.unit_id) },
          { key: "specification", header: "规格", render: (row) => row.specification || "—" },
          { key: "min_stock", header: "安全库存", render: (row) => formatQuantity(row.min_stock) },
          { key: "status", header: "状态", render: (row) => enabledBadge(row.status) },
          {
            key: "actions",
            header: "操作",
            render: (row) => (
              <div className="flex gap-2">
                <Button type="button" variant="outline" size="sm" onClick={() => openEdit(row)} disabled={saving}>
                  编辑物料
                </Button>
                <Button type="button" variant="outline" size="sm" onClick={() => setDetailId(row.id)}>
                  物料详情
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setPending({ kind: "disable", item: row })}
                  disabled={saving || row.status !== "active"}
                >
                  停用物料
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setPending({ kind: "delete", item: row })}
                  disabled={saving}
                >
                  删除物料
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
        emptyTitle="暂无物料档案"
      />
      <Pagination total={filtered.length} page={page} onPageChange={setPage} />
      {detail ? (
        <DetailPanel title={`物料详情：${detail.name}`} onClose={() => setDetailId("")}>
          <DetailRow label="编码">{detail.code}</DetailRow>
          <DetailRow label="分类">{categoryName(detail.category_id)}</DetailRow>
          <DetailRow label="单位">{unitName(detail.unit_id)}</DetailRow>
          <DetailRow label="规格型号">{detail.specification || "—"}</DetailRow>
          <DetailRow label="品牌">{detail.brand || "—"}</DetailRow>
          <DetailRow label="技术参数">{detail.technical_params || "—"}</DetailRow>
          <DetailRow label="安全库存">{formatQuantity(detail.min_stock)}</DetailRow>
          <DetailRow label="备注">{detail.note || "—"}</DetailRow>
          <DetailRow label="状态">{statusText(detail.status)}</DetailRow>
          <DetailRow label="创建时间">{detail.created_at}</DetailRow>
        </DetailPanel>
      ) : null}
      <ConfirmDialog
        open={pending !== null}
        title={pending ? `${pending.item.name} 将${pending.kind === "delete" ? "被删除" : "被停用"}` : ""}
        description="该操作会提交到后端接口，请确认。"
        confirmText={pending?.kind === "delete" ? "删除" : "停用"}
        isConfirming={saving}
        tone="danger"
        onConfirm={() => void executePending()}
        onCancel={() => setPending(null)}
      />
    </section>
  );
}

export function WarehousesSection({
  projectId,
  warehouses,
  loading,
  saving,
  run,
  onRetry,
  error,
}: SectionProps & { warehouses: Warehouse[] }) {
  const [form, setForm] = useState<WarehouseInput | null>(null);
  const [editing, setEditing] = useState<string | null>(null);
  const [formError, setFormError] = useState("");
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(1);
  const [detailId, setDetailId] = useState("");
  const [pending, setPending] = useState<{ kind: "disable" | "delete"; item: Warehouse } | null>(null);

  const filtered = useMemo(
    () =>
      warehouses.filter((row) =>
        !query ? true : `${row.code}${row.name}${row.manager}${row.contact}`.toLowerCase().includes(query.toLowerCase()),
      ),
    [warehouses, query],
  );
  const detail = warehouses.find((row) => row.id === detailId) ?? null;

  function openCreate() {
    setForm({ code: "", name: "", address: "", manager: "", contact: "", note: "" });
    setEditing(null);
    setFormError("");
  }

  function openEdit(row: Warehouse) {
    setForm({
      code: row.code,
      name: row.name,
      address: row.address,
      manager: row.manager,
      contact: row.contact,
      note: row.note,
    });
    setEditing(row.id);
    setFormError("");
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!form) return;
    if (!form.code.trim() || !form.name.trim()) {
      setFormError("请填写仓库编码和仓库名称");
      return;
    }
    setFormError("");
    const payload: WarehouseInput = {
      code: form.code.trim(),
      name: form.name.trim(),
      address: form.address?.trim() ?? "",
      manager: form.manager?.trim() ?? "",
      contact: form.contact?.trim() ?? "",
      note: form.note?.trim() ?? "",
    };
    void run(async () => {
      if (editing) await updateMaterialWarehouse(projectId, editing, payload);
      else await createMaterialWarehouse(projectId, payload);
      setForm(null);
      setEditing(null);
    }, editing ? "仓库已更新" : "仓库已创建");
  }

  async function executePending() {
    if (!pending) return;
    const target = pending;
    const ok = await run(
      () =>
        target.kind === "disable"
          ? disableMaterialWarehouse(projectId, target.item.id)
          : deleteMaterialWarehouse(projectId, target.item.id),
      `${target.item.name} 已${target.kind === "disable" ? "停用" : "删除"}`,
    );
    setPending(null);
    if (ok && detailId === target.item.id) setDetailId("");
  }

  return (
    <section aria-label="仓库管理" className="space-y-3">
      <div className="flex justify-end">
        <Button type="button" size="sm" onClick={openCreate} disabled={saving}>
          新增仓库
        </Button>
      </div>
      {form ? (
        <form onSubmit={submit} className="grid gap-3 rounded-lg border p-4 sm:grid-cols-3">
          <TextField label="仓库编码" value={form.code} onChange={(value) => setForm({ ...form, code: value })} required />
          <TextField label="仓库名称" value={form.name} onChange={(value) => setForm({ ...form, name: value })} required />
          <TextField label="地址" value={form.address ?? ""} onChange={(value) => setForm({ ...form, address: value })} />
          <TextField label="负责人" value={form.manager ?? ""} onChange={(value) => setForm({ ...form, manager: value })} />
          <TextField label="联系方式" value={form.contact ?? ""} onChange={(value) => setForm({ ...form, contact: value })} />
          <TextField label="备注" value={form.note ?? ""} onChange={(value) => setForm({ ...form, note: value })} />
          <FormError message={formError} />
          <div className="flex gap-2 sm:col-span-3">
            <Button type="submit" size="sm" disabled={saving}>
              保存仓库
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
          setPage(1);
        }}
        onReset={() => {
          setSearch("");
          setQuery("");
          setPage(1);
        }}
      >
        <TextField label="仓库关键词" value={search} onChange={setSearch} />
      </TableFilters>
      <DataTable
        caption="仓库列表"
        columns={[
          { key: "code", header: "编码", render: (row) => row.code },
          { key: "name", header: "名称", render: (row) => row.name },
          { key: "manager", header: "负责人", render: (row) => row.manager || "—" },
          { key: "contact", header: "联系方式", render: (row) => row.contact || "—" },
          { key: "status", header: "状态", render: (row) => enabledBadge(row.status) },
          {
            key: "actions",
            header: "操作",
            render: (row) => (
              <div className="flex gap-2">
                <Button type="button" variant="outline" size="sm" onClick={() => openEdit(row)} disabled={saving}>
                  编辑仓库
                </Button>
                <Button type="button" variant="outline" size="sm" onClick={() => setDetailId(row.id)}>
                  仓库详情
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setPending({ kind: "disable", item: row })}
                  disabled={saving || row.status !== "active"}
                >
                  停用仓库
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setPending({ kind: "delete", item: row })}
                  disabled={saving}
                >
                  删除仓库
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
        emptyTitle="暂无仓库"
      />
      <Pagination total={filtered.length} page={page} onPageChange={setPage} />
      {detail ? (
        <DetailPanel title={`仓库详情：${detail.name}`} onClose={() => setDetailId("")}>
          <DetailRow label="编码">{detail.code}</DetailRow>
          <DetailRow label="地址">{detail.address || "—"}</DetailRow>
          <DetailRow label="负责人">{detail.manager || "—"}</DetailRow>
          <DetailRow label="联系方式">{detail.contact || "—"}</DetailRow>
          <DetailRow label="备注">{detail.note || "—"}</DetailRow>
          <DetailRow label="状态">{statusText(detail.status)}</DetailRow>
          <DetailRow label="创建时间">{detail.created_at}</DetailRow>
        </DetailPanel>
      ) : null}
      <ConfirmDialog
        open={pending !== null}
        title={pending ? `${pending.item.name} 将${pending.kind === "delete" ? "被删除" : "被停用"}` : ""}
        description="该操作会提交到后端接口，请确认。"
        confirmText={pending?.kind === "delete" ? "删除" : "停用"}
        isConfirming={saving}
        tone="danger"
        onConfirm={() => void executePending()}
        onCancel={() => setPending(null)}
      />
    </section>
  );
}

export function StocksSection({
  projectId,
  stocks,
  materials,
  categories,
  units,
  warehouses,
  loading,
  saving,
  run,
  onRetry,
  error,
}: SectionProps & {
  stocks: Stock[];
  materials: Material[];
  categories: MaterialCategory[];
  units: UnitOfMeasure[];
  warehouses: Warehouse[];
}) {
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [materialId, setMaterialId] = useState("");
  const [queryMaterialId, setQueryMaterialId] = useState("");
  const [warehouseId, setWarehouseId] = useState("");
  const [queryWarehouseId, setQueryWarehouseId] = useState("");
  const [page, setPage] = useState(1);
  const [detailKey, setDetailKey] = useState("");
  const [form, setForm] = useState<{ material_id: string; warehouse_id: string; min_stock: string } | null>(null);
  const [formError, setFormError] = useState("");

  const filtered = useMemo(
    () =>
      stocks.filter((row) => {
        const matchesQuery = !query
          ? true
          : `${row.material_code}${row.material_name}${row.warehouse_code}${row.warehouse_name}`
              .toLowerCase()
              .includes(query.toLowerCase());
        return (
          matchesQuery &&
          (!queryMaterialId || row.material_id === queryMaterialId) &&
          (!queryWarehouseId || row.warehouse_id === queryWarehouseId)
        );
      }),
    [stocks, query, queryMaterialId, queryWarehouseId],
  );
  const detail = stocks.find((row) => `${row.material_id}:${row.warehouse_id}` === detailKey) ?? null;

  function openMinStock(row: Stock) {
    setForm({ material_id: row.material_id, warehouse_id: row.warehouse_id, min_stock: row.min_stock ?? "0" });
    setFormError("");
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!form) return;
    if (!form.material_id || !form.warehouse_id || !validQuantity(form.min_stock, true)) {
      setFormError("请选择物料和仓库，并填写不小于 0 的安全库存");
      return;
    }
    setFormError("");
    void run(
      () =>
        updateStockMinStock(projectId, form.material_id, form.warehouse_id, {
          min_stock: form.min_stock,
        }),
      "安全库存已更新",
    ).then((ok) => {
      if (ok) setForm(null);
    });
  }

  return (
    <section aria-label="库存查询" className="space-y-3">
      <p role="note" className="text-xs text-muted-foreground">
        库存余额、累计出入库和锁定库存均由后端计算，前端仅展示，不自行推算或修改。
      </p>
      {form ? (
        <form onSubmit={submit} className="grid gap-3 rounded-lg border p-4 sm:grid-cols-3">
          <SelectField
            label="物料"
            value={form.material_id}
            options={materials.map((item) => ({ value: item.id, label: item.name }))}
            onChange={(value) => setForm({ ...form, material_id: value })}
            required
          />
          <SelectField
            label="仓库"
            value={form.warehouse_id}
            options={warehouses.map((item) => ({ value: item.id, label: item.name }))}
            onChange={(value) => setForm({ ...form, warehouse_id: value })}
            required
          />
          <TextField
            label="安全库存"
            value={form.min_stock}
            onChange={(value) => setForm({ ...form, min_stock: value })}
            required
          />
          <FormError message={formError} />
          <div className="flex gap-2 sm:col-span-3">
            <Button type="submit" size="sm" disabled={saving}>
              保存安全库存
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
          setQueryMaterialId(materialId);
          setQueryWarehouseId(warehouseId);
          setPage(1);
        }}
        onReset={() => {
          setSearch("");
          setQuery("");
          setMaterialId("");
          setQueryMaterialId("");
          setWarehouseId("");
          setQueryWarehouseId("");
          setPage(1);
        }}
      >
        <TextField label="库存搜索" value={search} onChange={setSearch} />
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
      </TableFilters>
      <DataTable
        caption="库存记录列表"
        columns={[
          { key: "material", header: "物料", render: (row) => `${row.material_code} ${row.material_name}` },
          { key: "warehouse", header: "仓库", render: (row) => `${row.warehouse_code} ${row.warehouse_name}` },
          { key: "category", header: "分类", render: (row) => categories.find((item) => item.id === materials.find((material) => material.id === row.material_id)?.category_id)?.name ?? "—" },
          { key: "unit", header: "单位", render: (row) => units.find((item) => item.id === materials.find((material) => material.id === row.material_id)?.unit_id)?.name ?? "—" },
          { key: "quantity", header: "库存数量", render: (row) => formatQuantity(row.quantity) },
          { key: "available", header: "可用数量", render: (row) => formatQuantity(row.available_quantity) },
          { key: "locked", header: "锁定数量", render: (row) => formatQuantity(row.locked_quantity) },
          { key: "cumulative_in", header: "累计入库", render: (row) => formatQuantity(row.cumulative_in) },
          { key: "cumulative_out", header: "累计出库", render: (row) => formatQuantity(row.cumulative_out) },
          {
            key: "actions",
            header: "操作",
            render: (row) => (
              <div className="flex gap-2">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setDetailKey(`${row.material_id}:${row.warehouse_id}`)}
                >
                  库存详情
                </Button>
                <Button type="button" variant="outline" size="sm" onClick={() => openMinStock(row)} disabled={saving}>
                  调整安全库存
                </Button>
              </div>
            ),
          },
        ]}
        rows={pageRows(filtered, page)}
        rowKey={(row) => `${row.material_id}:${row.warehouse_id}`}
        isLoading={loading}
        error={error}
        onRetry={onRetry}
        emptyTitle="暂无库存记录"
      />
      <Pagination total={filtered.length} page={page} onPageChange={setPage} />
      {detail ? (
        <DetailPanel title={`库存详情：${detail.material_name}`} onClose={() => setDetailKey("")}>
          <DetailRow label="物料编码">{detail.material_code}</DetailRow>
          <DetailRow label="仓库">{detail.warehouse_code} {detail.warehouse_name}</DetailRow>
          <DetailRow label="分类">{categories.find((item) => item.id === materials.find((material) => material.id === detail.material_id)?.category_id)?.name ?? "—"}</DetailRow>
          <DetailRow label="单位">{units.find((item) => item.id === materials.find((material) => material.id === detail.material_id)?.unit_id)?.name ?? "—"}</DetailRow>
          <DetailRow label="库存数量">{formatQuantity(detail.quantity)}</DetailRow>
          <DetailRow label="可用数量">{formatQuantity(detail.available_quantity)}</DetailRow>
          <DetailRow label="锁定数量">{formatQuantity(detail.locked_quantity)}</DetailRow>
          <DetailRow label="安全库存">{formatQuantity(detail.min_stock ?? "0")}</DetailRow>
          <DetailRow label="累计入库">{formatQuantity(detail.cumulative_in)}</DetailRow>
          <DetailRow label="累计出库">{formatQuantity(detail.cumulative_out)}</DetailRow>
          <DetailRow label="最后变动时间">{detail.last_movement_at ?? "—"}</DetailRow>
        </DetailPanel>
      ) : null}
    </section>
  );
}

export function AlertsSection({
  alerts,
  categories,
  warehouses,
  loading,
  onRetry,
  error,
}: SectionProps & { alerts: MaterialAlert[]; categories: MaterialCategory[]; warehouses: Warehouse[] }) {
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [queryCategoryId, setQueryCategoryId] = useState("");
  const [warehouseId, setWarehouseId] = useState("");
  const [queryWarehouseId, setQueryWarehouseId] = useState("");
  const [page, setPage] = useState(1);
  const [detailId, setDetailId] = useState("");

  const filtered = useMemo(
    () =>
      alerts.filter((row) => {
        const matchesQuery = !query
          ? true
          : `${row.material_code}${row.material_name}${row.warehouse_code}${row.warehouse_name}`
              .toLowerCase()
              .includes(query.toLowerCase());
        return (
          matchesQuery &&
          (!queryCategoryId || row.category_id === queryCategoryId) &&
          (!queryWarehouseId || row.warehouse_id === queryWarehouseId)
        );
      }),
    [alerts, query, queryCategoryId, queryWarehouseId],
  );
  const detail = alerts.find((row) => `${row.material_id}:${row.warehouse_id}` === detailId) ?? null;

  return (
    <section aria-label="库存预警" className="space-y-3">
      <TableFilters
        onSearch={() => {
          setQuery(search.trim());
          setQueryCategoryId(categoryId);
          setQueryWarehouseId(warehouseId);
          setPage(1);
        }}
        onReset={() => {
          setSearch("");
          setQuery("");
          setCategoryId("");
          setQueryCategoryId("");
          setWarehouseId("");
          setQueryWarehouseId("");
          setPage(1);
        }}
      >
        <TextField label="预警搜索" value={search} onChange={setSearch} />
        <SelectField
          label="分类筛选"
          value={categoryId}
          options={categories.map((item) => ({ value: item.id, label: item.name }))}
          onChange={setCategoryId}
        />
        <SelectField
          label="仓库筛选"
          value={warehouseId}
          options={warehouses.map((item) => ({ value: item.id, label: item.name }))}
          onChange={setWarehouseId}
        />
      </TableFilters>
      <DataTable
        caption="库存预警列表"
        columns={[
          { key: "material", header: "物料", render: (row) => `${row.material_code} ${row.material_name}` },
          { key: "warehouse", header: "仓库", render: (row) => `${row.warehouse_code} ${row.warehouse_name}` },
          { key: "current", header: "当前库存", render: (row) => formatQuantity(row.current_quantity) },
          { key: "threshold", header: "预警阈值", render: (row) => formatQuantity(row.threshold) },
          { key: "shortage", header: "缺口", render: (row) => formatQuantity(row.shortage) },
          {
            key: "threshold_source",
            header: "阈值来源",
            render: (row) => (row.threshold_source === "stock" ? "库存阈值" : "物料阈值"),
          },
          {
            key: "actions",
            header: "操作",
            render: (row) => (
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => setDetailId(`${row.material_id}:${row.warehouse_id}`)}
              >
                预警详情
              </Button>
            ),
          },
        ]}
        rows={pageRows(filtered, page)}
        rowKey={(row) => `${row.material_id}:${row.warehouse_id}`}
        isLoading={loading}
        error={error}
        onRetry={onRetry}
        emptyTitle="暂无库存预警"
      />
      <Pagination total={filtered.length} page={page} onPageChange={setPage} />
      {detail ? (
        <DetailPanel title={`预警详情：${detail.material_name}`} onClose={() => setDetailId("")}>
          <DetailRow label="物料编码">{detail.material_code}</DetailRow>
          <DetailRow label="仓库">{detail.warehouse_code} {detail.warehouse_name}</DetailRow>
          <DetailRow label="当前库存">{formatQuantity(detail.current_quantity)}</DetailRow>
          <DetailRow label="预警阈值">{formatQuantity(detail.threshold)}</DetailRow>
          <DetailRow label="缺口">{formatQuantity(detail.shortage)}</DetailRow>
          <DetailRow label="阈值来源">
            {detail.threshold_source === "stock" ? "库存阈值" : "物料阈值"}
          </DetailRow>
        </DetailPanel>
      ) : null}
    </section>
  );
}
