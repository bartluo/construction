"use client";

/** 工程资料与档案管理分区：D1 覆盖资料总览、资料分类与目录、资料档案。 */

import Link from "next/link";
import { useEffect, useState } from "react";

import {
  createDocumentCategory,
  createDocumentDirectory,
  createDocumentRecord,
  deleteDocumentDirectory,
  disableDocumentCategory,
  disableDocumentDirectory,
  runDocumentAction,
  updateDocumentCategory,
  updateDocumentDirectory,
  updateDocumentRecord,
  type DocumentCategory,
  type DocumentDirectory,
  type DocumentRecord,
  type DocumentStatusEvent,
} from "@/lib/api-client";

import {
  ResourceSection,
  type FieldConfig,
  type ResourceAction,
  type ResourceColumn,
  type ResourceFieldValues,
} from "./resource-section";
import { SourceSiteLogCard, useSiteLogOptions } from "./site-log-evidence";
import { SourceChangeCard } from "./change-evidence";
import {
  confidentialityOf,
  labelOf,
  today,
  type SectionProps,
} from "./types";

function str(values: ResourceFieldValues, key: string): string {
  const raw = values[key];
  return raw === undefined || raw === null ? "" : String(raw).trim();
}

function optStr(values: ResourceFieldValues, key: string): string | null {
  const value = str(values, key);
  return value === "" ? null : value;
}

function isEditable(record: DocumentRecord): boolean {
  return record.status === "draft" || record.status === "rejected";
}

/** 总览：聚合统计与状态分布，全部来自真实数据。 */
export function DocumentOverviewSection({ data, loading, error, onRetry }: SectionProps) {
  const byStatus = data.documents.reduce<Record<string, number>>((acc, item) => {
    acc[item.status] = (acc[item.status] ?? 0) + 1;
    return acc;
  }, {});
  const byCategory = data.documents.reduce<Record<string, number>>((acc, item) => {
    const key = item.category_name || "未分类";
    acc[key] = (acc[key] ?? 0) + 1;
    return acc;
  }, {});

  const summary = [
    { key: "total", label: "资料总数", value: data.documents.length },
    { key: "categories", label: "资料分类", value: data.categories.length },
    { key: "directories", label: "资料目录", value: data.directories.length },
    { key: "events", label: "事件记录", value: data.events.length },
  ];

  return (
    <section role="region" aria-label="资料总览" className="space-y-3 rounded-lg border p-4">
      <div>
        <h2 className="text-lg font-semibold">资料总览</h2>
        <p className="text-sm text-muted-foreground">
          工程资料档案的分类、目录、状态与事件汇总（项目内部管理指标，不代表法定档案验收）。
        </p>
      </div>

      {loading ? <p role="status">正在加载资料总览…</p> : null}
      {!loading && error !== null && error !== undefined ? (
        <p role="alert" className="text-destructive">
          资料总览加载失败，请重试。
        </p>
      ) : null}

      <dl className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
        {summary.map((item) => (
          <div key={item.key} className="rounded border p-3">
            <dt className="text-sm text-muted-foreground">{item.label}</dt>
            <dd className="text-2xl font-semibold">{item.value}</dd>
          </div>
        ))}
      </dl>

      <div className="grid gap-3 sm:grid-cols-2">
        <div className="rounded border p-3">
          <h3 className="mb-2 text-sm font-medium">按状态</h3>
          {Object.keys(byStatus).length === 0 ? (
            <p className="text-sm text-muted-foreground">暂无数据</p>
          ) : (
            <ul className="space-y-1 text-sm">
              {Object.entries(byStatus).map(([status, count]) => (
                <li key={status} className="flex justify-between">
                  <span>{labelOf(status)}</span>
                  <span>{count}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
        <div className="rounded border p-3">
          <h3 className="mb-2 text-sm font-medium">按分类</h3>
          {Object.keys(byCategory).length === 0 ? (
            <p className="text-sm text-muted-foreground">暂无数据</p>
          ) : (
            <ul className="space-y-1 text-sm">
              {Object.entries(byCategory).map(([name, count]) => (
                <li key={name} className="flex justify-between">
                  <span>{name}</span>
                  <span>{count}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>

      {error !== null && error !== undefined ? (
        <button type="button" className="rounded border px-3 py-1 text-sm" onClick={onRetry}>
          重试
        </button>
      ) : null}
    </section>
  );
}

/** 分类与目录：两个分区同屏，分类停用与目录删除均受后端规则约束。 */
export function DocumentCategoryDirectorySection({ projectId, data, saving, loading, error, onRetry, run }: SectionProps) {
  const categoryColumns: ResourceColumn<DocumentCategory>[] = [
    { key: "code", header: "分类编码" },
    { key: "name", header: "分类名称" },
    { key: "description", header: "说明" },
    { key: "status", header: "状态", render: (r) => labelOf(r.status) },
  ];

  const categoryFields: FieldConfig[] = [
    { name: "name", label: "分类名称", required: true },
    { name: "code", label: "分类编码" },
    { name: "description", label: "说明" },
  ];

  const directoryColumns: ResourceColumn<DocumentDirectory>[] = [
    { key: "code", header: "目录编码" },
    { key: "name", header: "目录名称" },
    { key: "category_name", header: "关联分类" },
    { key: "status", header: "状态", render: (r) => labelOf(r.status) },
  ];

  const categoryOptions = data.categories
    .filter((item) => item.status === "active")
    .map((item) => ({ value: item.id, label: `${item.name}（${item.code}）` }));

  const directoryFields: FieldConfig[] = [
    { name: "name", label: "目录名称", required: true },
    { name: "category_id", label: "关联分类", type: "select", options: categoryOptions },
    { name: "code", label: "目录编码" },
    { name: "description", label: "说明" },
  ];

  const categoryActions: ResourceAction<DocumentCategory>[] = [
    {
      key: "disable",
      label: "停用",
      destructive: true,
      disabled: (record) => record.status === "inactive",
      confirmTitle: "停用资料分类",
      confirmText: "停用后不能用于新建目录或资料，且不可恢复。",
      fields: [{ name: "reason", label: "停用原因" }],
    },
  ];

  const directoryActions: ResourceAction<DocumentDirectory>[] = [
    {
      key: "disable",
      label: "停用",
      destructive: true,
      disabled: (record) => record.status === "inactive",
      confirmTitle: "停用资料目录",
      confirmText: "停用后不能用于新建资料，且不可恢复。",
      fields: [{ name: "reason", label: "停用原因" }],
    },
    {
      key: "delete",
      label: "删除",
      destructive: true,
      confirmTitle: "删除资料目录",
      confirmText: "仅未被任何资料使用的目录可删除，删除后不可恢复。",
    },
  ];

  return (
    <div className="space-y-4">
      <ResourceSection<DocumentCategory>
        title="资料分类"
        description="工程资料分类体系，支持查询与停用；停用前需先停用其下启用中的目录。"
        records={data.categories}
        columns={categoryColumns}
        fields={categoryFields}
        createLabel="新增分类"
        loading={loading}
        saving={saving}
        error={error}
        onRetry={onRetry}
        canEdit={(record) => record.status === "active"}
        create={(values) =>
          run(
            () =>
              createDocumentCategory(projectId, {
                name: str(values, "name"),
                code: optStr(values, "code"),
                description: optStr(values, "description"),
              }),
            "资料分类已创建",
          )
        }
        update={(id, values) =>
          run(
            () =>
              updateDocumentCategory(projectId, id, {
                name: str(values, "name"),
                code: optStr(values, "code"),
                description: optStr(values, "description"),
              }),
            "资料分类已更新",
          )
        }
        actions={categoryActions}
        onAction={(action, record, values) =>
          run(
            () => disableDocumentCategory(projectId, record.id, { reason: str(values ?? {}, "reason") }),
            "资料分类已停用",
          )
        }
        emptyText="暂无资料分类，请先新增。"
      />

      <ResourceSection<DocumentDirectory>
        title="资料目录"
        description="按项目建立资料目录，可关联分类与上级目录；已被资料使用的目录不能删除。"
        records={data.directories}
        columns={directoryColumns}
        fields={directoryFields}
        createLabel="新增目录"
        loading={loading}
        saving={saving}
        error={error}
        onRetry={onRetry}
        canEdit={(record) => record.status === "active"}
        create={(values) =>
          run(
            () =>
              createDocumentDirectory(projectId, {
                name: str(values, "name"),
                category_id: optStr(values, "category_id"),
                code: optStr(values, "code"),
                description: optStr(values, "description"),
              }),
            "资料目录已创建",
          )
        }
        update={(id, values) =>
          run(
            () =>
              updateDocumentDirectory(projectId, id, {
                name: str(values, "name"),
                category_id: optStr(values, "category_id"),
                code: optStr(values, "code"),
                description: optStr(values, "description"),
              }),
            "资料目录已更新",
          )
        }
        actions={directoryActions}
        onAction={(action, record, values) => {
          if (action.key === "delete") {
            return run(() => deleteDocumentDirectory(projectId, record.id), "资料目录已删除");
          }
          return run(
            () => disableDocumentDirectory(projectId, record.id, { reason: str(values ?? {}, "reason") }),
            "资料目录已停用",
          );
        }}
        emptyText="暂无资料目录，请先新增。"
      />
    </div>
  );
}

/** 资料档案：CRUD、筛选与审批状态机动作。 */
export function DocumentRecordSection({
  projectId,
  data,
  saving,
  loading,
  error,
  onRetry,
  run,
  focusDocumentId,
}: SectionProps) {
  const siteLogs = useSiteLogOptions(projectId);
  const categoryOptions = data.categories
    .filter((item) => item.status === "active")
    .map((item) => ({ value: item.id, label: item.name }));
  const directoryOptions = data.directories
    .filter((item) => item.status === "active")
    .map((item) => ({ value: item.id, label: item.name }));

  const columns: ResourceColumn<DocumentRecord>[] = [
    { key: "doc_number", header: "资料编号" },
    { key: "name", header: "资料名称" },
    { key: "category_name", header: "资料类型" },
    { key: "directory_name", header: "所属目录", render: (r) => r.directory_name || "—" },
    { key: "authoring_org", header: "编制单位" },
    { key: "responsible_dept", header: "责任部门" },
    { key: "confidentiality", header: "保密级别", render: (r) => confidentialityOf(r.confidentiality) },
    { key: "status", header: "状态", render: (r) => labelOf(r.status) },
    {
      key: "site_log_id",
      header: "来源施工日志",
      render: (r) =>
        r.site_log_id ? (
          <Link
            className="text-primary underline"
            href={`/site-logs?projectId=${encodeURIComponent(projectId)}&logId=${encodeURIComponent(r.site_log_id)}`}
          >
            查看施工日志
          </Link>
        ) : (
          "—"
        ),
    },
  ];

  const fields: FieldConfig[] = [
    { name: "doc_number", label: "资料编号", required: true },
    { name: "name", label: "资料名称", required: true },
    { name: "category_id", label: "资料类型", type: "select", required: true, options: categoryOptions },
    { name: "directory_id", label: "所属目录", type: "select", options: directoryOptions },
    { name: "authoring_org", label: "编制单位" },
    { name: "author", label: "编制人" },
    { name: "receiver", label: "接收人" },
    { name: "responsible_dept", label: "责任部门" },
    { name: "doc_date", label: "资料日期", type: "date", defaultValue: today() },
    { name: "received_date", label: "接收日期", type: "date" },
    {
      name: "confidentiality",
      label: "保密级别",
      type: "select",
      defaultValue: "internal",
      options: [
        { value: "public", label: "公开" },
        { value: "internal", label: "内部" },
        { value: "confidential", label: "秘密" },
        { value: "secret", label: "机密" },
      ],
    },
    { name: "description", label: "资料描述" },
    {
      name: "site_log_id",
      label: "来源施工日志",
      type: "select",
      options: [{ value: "", label: "不关联施工日志" }, ...siteLogs.options],
    },
    { name: "note", label: "备注" },
  ];

  const actions: ResourceAction<DocumentRecord>[] = [
    {
      key: "submit",
      label: "提交",
      disabled: (r) => !isEditable(r),
      confirmTitle: "提交资料审核",
      confirmText: "提交后资料进入审核流程，原始内容将被锁定。",
      fields: [{ name: "operator", label: "操作人（演示）" }],
    },
    {
      key: "review",
      label: "开始审核",
      disabled: (r) => r.status !== "submitted",
      confirmText: "确认开始审核该资料？",
      fields: [{ name: "operator", label: "操作人（演示）" }],
    },
    {
      key: "approve",
      label: "通过",
      disabled: (r) => r.status !== "reviewing",
      confirmText: "确认审核通过该资料？",
      fields: [
        { name: "operator", label: "操作人（演示）" },
        { name: "note", label: "审核意见" },
      ],
    },
    {
      key: "reject",
      label: "退回",
      destructive: true,
      disabled: (r) => !["submitted", "reviewing"].includes(r.status),
      confirmText: "退回后资料可修改并重新提交。",
      fields: [
        { name: "reason", label: "退回原因", required: true },
        { name: "operator", label: "操作人（演示）" },
      ],
    },
    {
      key: "void",
      label: "作废",
      destructive: true,
      disabled: (r) => ["archived", "voided"].includes(r.status),
      confirmText: "作废后不可恢复，必须填写原因。",
      fields: [
        { name: "reason", label: "作废原因", required: true },
        { name: "operator", label: "操作人（演示）" },
      ],
    },
  ];

  return (
    <div className="space-y-4">
      <ResourceSection<DocumentRecord>
        title="资料档案"
        description="工程资料档案的登记、编辑与审批；编号在项目范围内唯一，审核中与已归档资料不可修改。"
      notice="内部归档检查与状态仅为项目内部管理，不代表城建档案馆或主管部门验收。"
      records={data.documents}
      columns={columns}
      fields={fields}
      createLabel="登记资料"
      loading={loading}
      saving={saving}
      error={error}
      onRetry={onRetry}
      canEdit={isEditable}
      create={(values) =>
        run(
          () =>
            createDocumentRecord(projectId, {
              doc_number: str(values, "doc_number"),
              name: str(values, "name"),
              category_id: str(values, "category_id"),
              directory_id: optStr(values, "directory_id"),
              authoring_org: optStr(values, "authoring_org"),
              author: optStr(values, "author"),
              receiver: optStr(values, "receiver"),
              responsible_dept: optStr(values, "responsible_dept"),
              doc_date: optStr(values, "doc_date"),
              received_date: optStr(values, "received_date"),
              confidentiality: optStr(values, "confidentiality"),
              description: optStr(values, "description"),
              site_log_id: optStr(values, "site_log_id"),
              note: optStr(values, "note"),
            }),
          "资料档案已登记",
        )
      }
      update={(id, values) =>
        run(
          () =>
            updateDocumentRecord(projectId, id, {
              name: str(values, "name"),
              category_id: str(values, "category_id"),
              directory_id: optStr(values, "directory_id"),
              authoring_org: optStr(values, "authoring_org"),
              author: optStr(values, "author"),
              receiver: optStr(values, "receiver"),
              responsible_dept: optStr(values, "responsible_dept"),
              doc_date: optStr(values, "doc_date"),
              received_date: optStr(values, "received_date"),
              confidentiality: optStr(values, "confidentiality"),
              description: optStr(values, "description"),
              site_log_id: optStr(values, "site_log_id"),
              note: optStr(values, "note"),
            }),
          "资料档案已更新",
        )
      }
      actions={actions}
      onAction={(action, record, values) =>
        run(
          () =>
            runDocumentAction(projectId, record.id, action.key as Parameters<typeof runDocumentAction>[2], {
              operator: str(values ?? {}, "operator"),
              note: str(values ?? {}, "note"),
              reason: str(values ?? {}, "reason"),
            }),
          "资料状态已更新",
        )
      }
      emptyText="暂无资料档案，请先登记。"
      />
      {siteLogs.error ? (
        <p role="alert" className="text-sm text-destructive">
          施工日志选项加载失败：{siteLogs.error}
        </p>
      ) : null}
      <DocumentEvidencePanel
        projectId={projectId}
        records={data.documents}
        focusDocumentId={focusDocumentId}
      />
    </div>
  );
}

/** 资料详情来源施工日志：支持深链定位，未关联/加载失败/无数据严格区分。 */
function DocumentEvidencePanel({
  projectId,
  records,
  focusDocumentId,
}: {
  projectId: string;
  records: DocumentRecord[];
  focusDocumentId?: string;
}) {
  const initial = focusDocumentId || records[0]?.id || "";
  const [selectedId, setSelectedId] = useState(initial);
  useEffect(() => {
    setSelectedId(focusDocumentId || records[0]?.id || "");
  }, [focusDocumentId, records]);
  const selected = records.find((item) => item.id === selectedId);
  const missing = Boolean(focusDocumentId && !records.some((item) => item.id === focusDocumentId));

  return (
    <section aria-label="资料关联证据" className="space-y-3 rounded border p-4">
      <h3 className="font-medium">资料关联证据</h3>
      <p className="text-sm text-muted-foreground">来源施工日志为只读关联，不代表资料审批或归档状态。</p>
      <label className="grid gap-1 text-sm">
        <span>选择资料</span>
        <select
          aria-label="选择资料"
          className="rounded border px-2 py-1"
          value={selectedId}
          onChange={(event) => setSelectedId(event.target.value)}
        >
          {records.length === 0 ? <option value="">暂无资料档案</option> : null}
          {records.map((item) => (
            <option key={item.id} value={item.id}>
              {item.doc_number} {item.name}
            </option>
          ))}
        </select>
      </label>
      {missing ? (
        <p role="alert" className="text-sm text-destructive">
          未在当前项目找到指定的资料（{focusDocumentId}）。
        </p>
      ) : null}
      {selected ? (
        <>
          <SourceSiteLogCard key={selected.id} projectId={projectId} documentId={selected.id} />
          <SourceChangeCard key={`change-${selected.id}`} projectId={projectId} documentId={selected.id} />
        </>
      ) : null}
    </section>
  );
}

/** 资料审批：按状态汇总待办，并展示只追加的状态事件历史。 */
export function DocumentApprovalSection({ data, loading, error, onRetry, saving }: SectionProps) {
  const pending = data.documents.filter((item) => ["submitted", "reviewing"].includes(item.status));
  const documentById = new Map(data.documents.map((item) => [item.id, item]));
  const events = [...data.events].sort((a, b) => (a.created_at < b.created_at ? 1 : -1));

  const columns: ResourceColumn<DocumentRecord>[] = [
    { key: "doc_number", header: "资料编号" },
    { key: "name", header: "资料名称" },
    { key: "category_name", header: "资料类型" },
    { key: "responsible_dept", header: "责任部门" },
    { key: "status", header: "状态", render: (r) => labelOf(r.status) },
    { key: "updated_at", header: "最近更新" },
  ];

  return (
    <div className="space-y-4">
      <ResourceSection<DocumentRecord>
        title="待审批资料"
        description="仅展示已提交与审核中的资料；审批动作在“资料档案”分区执行，状态流转由后端状态机校验。"
        notice="审批状态为项目内部管理流程，不代表行政主管部门审批结论。"
        records={pending}
        columns={columns}
        loading={loading}
        saving={saving}
        error={error}
        onRetry={onRetry}
        emptyText="当前没有待审批资料。"
      />

      <ResourceSection<DocumentStatusEvent>
        title="审批事件历史"
        description="事件只追加不修改，用于追溯每次状态流转、退回与作废原因。"
        records={events}
        columns={[
          { key: "created_at", header: "时间" },
          {
            key: "document",
            header: "资料",
            render: (event) => {
              const doc = documentById.get(event.document_id ?? "");
              return doc ? `${doc.doc_number} ${doc.name}` : (event.document_id ?? "—");
            },
          },
          { key: "action", header: "动作" },
          {
            key: "from_status",
            header: "原状态",
            render: (event) => labelOf(event.from_status),
          },
          {
            key: "to_status",
            header: "新状态",
            render: (event) => labelOf(event.to_status),
          },
          { key: "operator", header: "操作人", render: (event) => event.operator || "—" },
          { key: "note", header: "说明", render: (event) => event.note || "—" },
        ]}
        loading={loading}
        saving={saving}
        error={error}
        onRetry={onRetry}
        emptyText="暂无审批事件。"
      />
    </div>
  );
}
