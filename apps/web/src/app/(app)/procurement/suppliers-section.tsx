"use client";

import { useEffect, useMemo, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { DataTable } from "@/components/ui/data-table";
import { StatusBadge } from "@/components/ui/status-badge";
import {
  createProcurementSupplier,
  listProcurementSuppliers,
  setProcurementSupplierStatus,
  updateProcurementSupplier,
  type Supplier,
  type SupplierInput,
  type SupplierStatus,
} from "@/lib/api-client";

import { fieldClass, SUPPLIER_STATUS_LABELS } from "./shared";
import type { RunAction } from "./types";

const blankSupplier: SupplierInput = {
  name: "",
  credit_code: "",
  contact: "",
  phone: "",
  address: "",
  category: "",
  note: "",
};

interface SuppliersSectionProps {
  projectId: string;
  loading: boolean;
  saving: boolean;
  run: RunAction;
}

export function SuppliersSection({ projectId, loading, saving, run }: SuppliersSectionProps) {
  const [suppliers, setSuppliers] = useState<Supplier[]>([]);
  const [listLoading, setListLoading] = useState(true);
  const [listError, setListError] = useState<unknown>(null);
  const [statusFilter, setStatusFilter] = useState<SupplierStatus | "">("");
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [listRefresh, setListRefresh] = useState(0);

  const [form, setForm] = useState<SupplierInput | null>(null);
  const [editing, setEditing] = useState<string | null>(null);
  const [pendingToggle, setPendingToggle] = useState<Supplier | null>(null);
  const [formError, setFormError] = useState("");

  useEffect(() => {
    let current = true;
    setListLoading(true);
    setListError(null);
    listProcurementSuppliers(projectId, { status: statusFilter, search: query })
      .then((result) => {
        if (current) setSuppliers(result.data);
      })
      .catch((cause: unknown) => {
        if (current) setListError(cause);
      })
      .finally(() => {
        if (current) setListLoading(false);
      });
    return () => {
      current = false;
    };
  }, [projectId, statusFilter, query, listRefresh]);

  const rows = useMemo(() => suppliers, [suppliers]);

  function submitForm(event: FormEvent) {
    event.preventDefault();
    if (!form) return;
    setFormError("");
    if (!form.name.trim()) {
      setFormError("请填写供应商名称");
      return;
    }
    const payload: SupplierInput = {
      name: form.name.trim(),
      credit_code: form.credit_code?.trim() ?? "",
      contact: form.contact?.trim() ?? "",
      phone: form.phone?.trim() ?? "",
      address: form.address?.trim() ?? "",
      category: form.category?.trim() ?? "",
      note: form.note?.trim() ?? "",
    };
    void run(async () => {
      if (editing) {
        await updateProcurementSupplier(projectId, editing, payload);
      } else {
        await createProcurementSupplier(projectId, payload);
      }
      setForm(null);
      setEditing(null);
      setListRefresh((value) => value + 1);
    }, editing ? "供应商已更新" : "供应商已创建");
  }

  async function toggleStatus() {
    if (!pendingToggle) return;
    const target = pendingToggle;
    const action = target.status === "active" ? "disable" : "enable";
    const ok = await run(
      () => setProcurementSupplierStatus(projectId, target.id, action),
      action === "disable" ? "供应商已停用" : "供应商已启用",
    );
    setPendingToggle(null);
    if (ok) setListRefresh((value) => value + 1);
  }

  return (
    <section aria-label="供应商管理" className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-lg font-semibold">供应商管理</h2>
        <Button
          type="button"
          size="sm"
          onClick={() => {
            setForm({ ...blankSupplier });
            setEditing(null);
            setFormError("");
          }}
        >
          新增供应商
        </Button>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <input
          aria-label="供应商搜索"
          className={fieldClass}
          placeholder="按名称 / 联系人 / 类别搜索"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />
        <Button type="button" variant="outline" size="sm" onClick={() => setQuery(search.trim())}>
          搜索
        </Button>
        <select
          aria-label="供应商状态筛选"
          className={fieldClass}
          value={statusFilter}
          onChange={(event) => setStatusFilter(event.target.value as SupplierStatus | "")}
        >
          <option value="">全部状态</option>
          <option value="active">启用</option>
          <option value="disabled">停用</option>
        </select>
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={() => {
            setSearch("");
            setQuery("");
            setStatusFilter("");
          }}
        >
          清除筛选
        </Button>
      </div>

      {form ? (
        <form
          aria-label="供应商表单"
          className="space-y-3 rounded-lg border p-4"
          onSubmit={submitForm}
        >
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="space-y-1 text-sm">
              <span>供应商名称 *</span>
              <input
                aria-label="供应商名称"
                className={`${fieldClass} w-full`}
                value={form.name}
                onChange={(event) => setForm({ ...form, name: event.target.value })}
              />
            </label>
            <label className="space-y-1 text-sm">
              <span>统一社会信用代码</span>
              <input
                aria-label="统一社会信用代码"
                className={`${fieldClass} w-full`}
                value={form.credit_code ?? ""}
                onChange={(event) => setForm({ ...form, credit_code: event.target.value })}
              />
            </label>
            <label className="space-y-1 text-sm">
              <span>联系人</span>
              <input
                aria-label="联系人"
                className={`${fieldClass} w-full`}
                value={form.contact ?? ""}
                onChange={(event) => setForm({ ...form, contact: event.target.value })}
              />
            </label>
            <label className="space-y-1 text-sm">
              <span>电话</span>
              <input
                aria-label="电话"
                className={`${fieldClass} w-full`}
                value={form.phone ?? ""}
                onChange={(event) => setForm({ ...form, phone: event.target.value })}
              />
            </label>
            <label className="space-y-1 text-sm">
              <span>供应类别</span>
              <input
                aria-label="供应类别"
                className={`${fieldClass} w-full`}
                value={form.category ?? ""}
                onChange={(event) => setForm({ ...form, category: event.target.value })}
              />
            </label>
            <label className="space-y-1 text-sm">
              <span>地址</span>
              <input
                aria-label="地址"
                className={`${fieldClass} w-full`}
                value={form.address ?? ""}
                onChange={(event) => setForm({ ...form, address: event.target.value })}
              />
            </label>
          </div>
          <label className="block space-y-1 text-sm">
            <span>备注</span>
            <textarea
              aria-label="供应商备注"
              className={`${fieldClass} w-full`}
              value={form.note ?? ""}
              onChange={(event) => setForm({ ...form, note: event.target.value })}
            />
          </label>
          <p role="note" className="text-xs text-muted-foreground">
            供应商名称与统一社会信用代码不能与已有供应商重复；停用供应商不能参与新的询价与采购订单。
          </p>
          {formError ? (
            <p role="alert" className="text-destructive">
              {formError}
            </p>
          ) : null}
          <div className="flex gap-2">
            <Button type="submit" size="sm" disabled={saving}>
              {editing ? "保存修改" : "创建供应商"}
            </Button>
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => {
                setForm(null);
                setEditing(null);
                setFormError("");
              }}
            >
              取消
            </Button>
          </div>
        </form>
      ) : null}

      <DataTable
        caption="供应商列表"
        isLoading={listLoading || (loading && rows.length === 0)}
        error={listError}
        onRetry={() => setListRefresh((value) => value + 1)}
        rows={rows}
        rowKey={(row) => row.id}
        emptyTitle="暂无供应商"
        emptyDescription="新增供应商后才能发起询价与创建采购订单。"
        columns={[
          { key: "name", header: "供应商名称" },
          { key: "category", header: "供应类别" },
          { key: "contact", header: "联系人" },
          { key: "phone", header: "电话" },
          { key: "credit_code", header: "信用代码" },
          {
            key: "status",
            header: "状态",
            render: (row) => (
              <StatusBadge
                label={SUPPLIER_STATUS_LABELS[row.status]}
                tone={row.status === "active" ? "success" : "warning"}
              />
            ),
          },
          {
            key: "actions",
            header: "操作",
            render: (row) => (
              <div className="flex gap-2">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => {
                    setEditing(row.id);
                    setFormError("");
                    setForm({
                      name: row.name,
                      credit_code: row.credit_code,
                      contact: row.contact,
                      phone: row.phone,
                      address: row.address,
                      category: row.category,
                      note: row.note,
                    });
                  }}
                >
                  编辑
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setPendingToggle(row)}
                >
                  {row.status === "active" ? "停用" : "启用"}
                </Button>
              </div>
            ),
          },
        ]}
      />

      <ConfirmDialog
        open={pendingToggle !== null}
        title={pendingToggle?.status === "active" ? "停用供应商" : "启用供应商"}
        description={
          pendingToggle?.status === "active"
            ? `停用后「${pendingToggle.name}」不能参与新的询价和采购订单，已有记录保留。`
            : `启用后「${pendingToggle?.name ?? ""}」可以重新参与询价。`
        }
        confirmText={pendingToggle?.status === "active" ? "确认停用" : "确认启用"}
        tone={pendingToggle?.status === "active" ? "danger" : "default"}
        isConfirming={saving}
        onConfirm={() => void toggleStatus()}
        onCancel={() => setPendingToggle(null)}
      />
    </section>
  );
}
