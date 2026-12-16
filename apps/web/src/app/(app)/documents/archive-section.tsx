"use client";

/** 归档与移交分区：完整性检查、归档锁定、移交清单快照与交接签收。 */

import {
  checkDocumentArchive,
  createTransferRecord,
  handOverTransferRecord,
  receiveTransferRecord,
  type ArchiveRecord,
  type TransferRecord,
} from "@/lib/api-client";

import {
  ResourceSection,
  type FieldConfig,
  type ResourceAction,
  type ResourceColumn,
  type ResourceFieldValues,
} from "./resource-section";
import { labelOf, today, type SectionProps } from "./types";

function str(values: ResourceFieldValues, key: string): string {
  const raw = values[key];
  return Array.isArray(raw) ? "" : (raw ?? "").toString().trim();
}

const ARCHIVE_STATUS_LABELS: Record<string, string> = {
  pending: "待检查",
  passed: "检查通过",
  failed: "检查未通过",
};

const TRANSFER_STATUS_LABELS: Record<string, string> = {
  draft: "待移交",
  handed_over: "已移交",
  received: "已签收",
  voided: "已作废",
};

/**
 * 资料归档：完整性检查逐项展示，全部通过时后端在同一操作内归档并锁定。
 * 完整率为内部管理指标，不代表法定档案验收结论。
 */
export function DocumentArchiveSection({
  projectId,
  data,
  saving,
  loading,
  error,
  onRetry,
  run,
}: SectionProps) {
  const columns: ResourceColumn<ArchiveRecord>[] = [
    { key: "code", header: "归档编号" },
    {
      key: "document",
      header: "资料档案",
      render: (r) => `${r.document_code} ${r.document_name}`.trim() || "—",
    },
    { key: "category_name", header: "分类", render: (r) => r.category_name || "—" },
    {
      key: "check_status",
      header: "检查结果",
      render: (r) => ARCHIVE_STATUS_LABELS[r.check_status] ?? r.check_status,
    },
    {
      key: "missing_keys",
      header: "缺失项",
      render: (r) =>
        r.items
          .filter((item) => !item.passed)
          .map((item) => item.label)
          .join("、") || "—",
    },
    {
      key: "completeness_rate",
      header: "完整率（内部）",
      render: (r) => `${Math.round(r.completeness_rate * 100)}%`,
    },
    { key: "locked", header: "是否锁定", render: (r) => (r.locked ? "已锁定" : "未锁定") },
    { key: "archived_at", header: "归档时间", render: (r) => r.archived_at || "—" },
  ];

  const fields: FieldConfig[] = [
    {
      name: "document_id",
      label: "归档资料",
      type: "select",
      required: true,
      // 已作废资料不可归档，已归档资料无需重复检查
      options: data.documents
        .filter((item) => item.status === "approved" || item.status === "archived")
        .map((item) => ({
          value: item.id,
          label: `${item.doc_number} ${item.name}（${labelOf(item.status)}）`,
        })),
    },
    { name: "operator", label: "检查人（演示）" },
    { name: "note", label: "归档说明" },
  ];

  const actions: ResourceAction<ArchiveRecord>[] = [
    {
      key: "recheck",
      label: "重新检查",
      confirmTitle: "重新执行完整性检查",
      confirmText: "将按当前资料与文件重新检查，补齐缺失项后可再次检查直至通过。",
      fields: [{ name: "operator", label: "检查人（演示）" }],
    },
  ];

  return (
    <ResourceSection<ArchiveRecord>
      title="资料归档"
      description="对已审批资料执行归档完整性检查；检查全部通过时自动归档并锁定，锁定后不可再新增文件版本。"
      notice="完整率与检查结果为内部管理指标，不代表已通过城建档案馆或主管部门验收。"
      records={data.archives}
      columns={columns}
      fields={fields}
      createLabel="执行归档检查"
      loading={loading}
      saving={saving}
      error={error}
      onRetry={onRetry}
      create={(values) =>
        run(
          () =>
            checkDocumentArchive(projectId, str(values, "document_id"), {
              operator: str(values, "operator"),
              note: str(values, "note"),
            }),
          "归档检查已完成",
        )
      }
      actions={actions}
      onAction={(action, record, values) =>
        run(
          () =>
            checkDocumentArchive(projectId, record.document_id, {
              operator: str(values ?? {}, "operator"),
            }),
          "归档检查已完成",
        )
      }
      emptyText="暂无归档记录，请选择已审批资料执行检查。"
    />
  );
}

/** 资料移交：登记清单快照 → 移交 → 接收签收。 */
export function DocumentTransferSection({
  projectId,
  data,
  saving,
  loading,
  error,
  onRetry,
  run,
}: SectionProps) {
  const columns: ResourceColumn<TransferRecord>[] = [
    { key: "code", header: "移交编号" },
    { key: "title", header: "移交事项" },
    { key: "recipient", header: "接收单位" },
    { key: "transfer_date", header: "移交日期" },
    { key: "items", header: "清单条目", render: (r) => `${r.items.length} 项` },
    { key: "status", header: "状态", render: (r) => TRANSFER_STATUS_LABELS[r.status] ?? r.status },
    { key: "handover_by", header: "移交人", render: (r) => r.handover_by || "—" },
    { key: "receiver", header: "接收人", render: (r) => r.receiver || "—" },
  ];

  const fields: FieldConfig[] = [
    { name: "title", label: "移交事项", required: true },
    { name: "recipient", label: "接收单位", required: true },
    { name: "transfer_date", label: "移交日期", type: "date", required: true, defaultValue: today() },
    {
      name: "document_ids",
      label: "移交资料",
      type: "multiselect",
      required: true,
      // 后端仅接受已归档资料
      options: data.documents
        .filter((item) => item.status === "archived")
        .map((item) => ({ value: item.id, label: `${item.doc_number} ${item.name}` })),
    },
    { name: "operator", label: "移交人（演示）" },
    { name: "note", label: "备注" },
  ];

  const actions: ResourceAction<TransferRecord>[] = [
    {
      key: "hand-over",
      label: "移交",
      disabled: (record) => record.status !== "draft",
      confirmTitle: "确认移交",
      confirmText: "移交后清单内容固定，不能修改。",
      fields: [{ name: "operator", label: "移交人（演示）" }],
    },
    {
      key: "receive",
      label: "接收签收",
      disabled: (record) => record.status !== "handed_over",
      confirmText: "确认已接收全部移交资料？",
      fields: [
        { name: "operator", label: "接收人（演示）" },
        { name: "note", label: "签收说明" },
      ],
    },
  ];

  return (
    <ResourceSection<TransferRecord>
      title="资料移交"
      description="选择已归档资料登记移交清单；清单为登记时刻的快照，依次执行移交与接收签收。"
      notice="移交清单为项目内部交接留痕，不代表档案主管部门的正式移交。"
      records={data.transfers}
      columns={columns}
      fields={fields}
      createLabel="登记移交清单"
      loading={loading}
      saving={saving}
      error={error}
      onRetry={onRetry}
      create={(values) =>
        run(
          () =>
            createTransferRecord(projectId, {
              title: str(values, "title"),
              recipient: str(values, "recipient"),
              transfer_date: str(values, "transfer_date"),
              document_ids: Array.isArray(values.document_ids)
                ? values.document_ids.map(String)
                : [],
              operator: str(values, "operator"),
              note: str(values, "note"),
            }),
          "移交清单已登记",
        )
      }
      actions={actions}
      onAction={(action, record, values) => {
        const payload = {
          operator: str(values ?? {}, "operator"),
          note: str(values ?? {}, "note"),
        };
        if (action.key === "receive") {
          return run(() => receiveTransferRecord(projectId, record.id, payload), "移交已签收");
        }
        return run(() => handOverTransferRecord(projectId, record.id, payload), "已完成移交");
      }}
      emptyText="暂无移交记录，请先登记移交清单。"
    />
  );
}
