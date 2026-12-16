"use client";

/** 收发文与借阅分区：收文登记签收、发文登记发出签收、借阅申请审批借出归还。 */

import {
  acknowledgeOutgoingRecord,
  approveBorrowRecord,
  createBorrowRecord,
  createIncomingRecord,
  createOutgoingRecord,
  issueOutgoingRecord,
  lendBorrowRecord,
  receiveIncomingRecord,
  rejectBorrowRecord,
  returnBorrowRecord,
  type BorrowRecord,
  type IncomingRecord,
  type OutgoingRecord,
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
  return raw === undefined || raw === null ? "" : String(raw).trim();
}

function optStr(values: ResourceFieldValues, key: string): string | null {
  const value = str(values, key);
  return value === "" ? null : value;
}

function bool(values: ResourceFieldValues, key: string): boolean {
  return str(values, key) === "true";
}

// 收文与借阅共用 returned 状态值，中文含义不同，按分区单独映射。
const INCOMING_STATUS_LABELS: Record<string, string> = { returned: "已退回" };
const BORROW_STATUS_LABELS: Record<string, string> = {
  requested: "待审批",
  approved: "已审批",
  lent: "已借出",
  returned: "已归还",
  rejected: "已驳回",
  cancelled: "已取消",
};

const URGENT_OPTIONS = [
  { value: "false", label: "普通" },
  { value: "true", label: "加急" },
];

function documentOptions(data: SectionProps["data"]) {
  return data.documents.map((item) => ({
    value: item.id,
    label: `${item.doc_number} ${item.name}`,
  }));
}

/** 收文：登记 → 签收；未签收不可归档，签收状态由后端状态机校验。 */
export function DocumentIncomingSection({
  projectId,
  data,
  saving,
  loading,
  error,
  onRetry,
  run,
}: SectionProps) {
  const columns: ResourceColumn<IncomingRecord>[] = [
    { key: "code", header: "收文编号" },
    { key: "title", header: "来文标题" },
    { key: "sender", header: "来文单位", render: (r) => r.sender || "—" },
    { key: "received_date", header: "收文日期" },
    { key: "doc_date", header: "来文日期", render: (r) => r.doc_date || "—" },
    { key: "urgent", header: "紧急程度", render: (r) => (r.urgent ? "加急" : "普通") },
    { key: "status", header: "状态", render: (r) => INCOMING_STATUS_LABELS[r.status] ?? labelOf(r.status) },
    { key: "received_by", header: "签收人", render: (r) => r.received_by || "—" },
    { key: "received_at", header: "签收时间", render: (r) => r.received_at || "—" },
  ];

  const fields: FieldConfig[] = [
    { name: "title", label: "来文标题", required: true },
    { name: "sender", label: "来文单位" },
    { name: "received_date", label: "收文日期", type: "date", required: true, defaultValue: today() },
    { name: "doc_date", label: "来文日期", type: "date" },
    { name: "document_id", label: "关联资料", type: "select", options: documentOptions(data) },
    { name: "urgent", label: "紧急程度", type: "select", defaultValue: "false", options: URGENT_OPTIONS },
    { name: "note", label: "备注" },
  ];

  const actions: ResourceAction<IncomingRecord>[] = [
    {
      key: "receive",
      label: "签收",
      disabled: (record) => record.status !== "registered",
      confirmTitle: "签收收文",
      confirmText: "签收后收文状态变为已签收，签收记录不可撤销。",
      fields: [
        { name: "operator", label: "签收人（演示）" },
        { name: "note", label: "签收说明" },
      ],
    },
  ];

  return (
    <ResourceSection<IncomingRecord>
      title="收文登记"
      description="登记外部来文并签收；可关联本项目资料档案，未签收的收文不可归档。"
      notice="收发文为项目内部登记，不构成正式电子公文系统或主管部门备案。"
      records={data.incoming}
      columns={columns}
      fields={fields}
      createLabel="登记收文"
      loading={loading}
      saving={saving}
      error={error}
      onRetry={onRetry}
      create={(values) =>
        run(
          () =>
            createIncomingRecord(projectId, {
              title: str(values, "title"),
              sender: str(values, "sender"),
              received_date: str(values, "received_date"),
              doc_date: optStr(values, "doc_date"),
              document_id: optStr(values, "document_id"),
              urgent: bool(values, "urgent"),
              note: str(values, "note"),
            }),
          "收文已登记",
        )
      }
      actions={actions}
      onAction={(action, record, values) =>
        run(
          () =>
            receiveIncomingRecord(projectId, record.id, {
              operator: str(values ?? {}, "operator"),
              note: str(values ?? {}, "note"),
            }),
          "收文已签收",
        )
      }
      emptyText="暂无收文记录，请先登记。"
    />
  );
}

/** 发文：拟稿 → 发出 → 对方签收确认；已签收不可再次确认。 */
export function DocumentOutgoingSection({
  projectId,
  data,
  saving,
  loading,
  error,
  onRetry,
  run,
}: SectionProps) {
  const columns: ResourceColumn<OutgoingRecord>[] = [
    { key: "code", header: "发文编号" },
    { key: "title", header: "发文标题" },
    { key: "recipient", header: "接收单位", render: (r) => r.recipient || "—" },
    { key: "issue_date", header: "发文日期" },
    { key: "urgent", header: "紧急程度", render: (r) => (r.urgent ? "加急" : "普通") },
    { key: "status", header: "状态", render: (r) => labelOf(r.status) },
    { key: "issued_at", header: "发出时间", render: (r) => r.issued_at || "—" },
    { key: "acknowledged_at", header: "签收确认时间", render: (r) => r.acknowledged_at || "—" },
  ];

  const fields: FieldConfig[] = [
    { name: "title", label: "发文标题", required: true },
    { name: "recipient", label: "接收单位" },
    { name: "issue_date", label: "发文日期", type: "date", required: true, defaultValue: today() },
    { name: "document_id", label: "关联资料", type: "select", options: documentOptions(data) },
    { name: "urgent", label: "紧急程度", type: "select", defaultValue: "false", options: URGENT_OPTIONS },
    { name: "note", label: "备注" },
  ];

  const actions: ResourceAction<OutgoingRecord>[] = [
    {
      key: "issue",
      label: "发出",
      disabled: (record) => record.status !== "draft",
      confirmTitle: "发出文件",
      confirmText: "发出后记录发出时间，状态变为已发出。",
      fields: [{ name: "operator", label: "操作人（演示）" }],
    },
    {
      key: "acknowledge",
      label: "签收确认",
      disabled: (record) => record.status !== "issued",
      confirmText: "确认对方已签收该文件？",
      fields: [
        { name: "operator", label: "操作人（演示）" },
        { name: "note", label: "签收说明" },
      ],
    },
  ];

  return (
    <ResourceSection<OutgoingRecord>
      title="发文登记"
      description="登记对外发文，依次执行发出与对方签收确认；状态流转由后端状态机校验。"
      notice="发文登记仅为项目内部留痕，不代表已通过正式公文交换渠道送达。"
      records={data.outgoing}
      columns={columns}
      fields={fields}
      createLabel="登记发文"
      loading={loading}
      saving={saving}
      error={error}
      onRetry={onRetry}
      create={(values) =>
        run(
          () =>
            createOutgoingRecord(projectId, {
              title: str(values, "title"),
              recipient: str(values, "recipient"),
              issue_date: str(values, "issue_date"),
              document_id: optStr(values, "document_id"),
              urgent: bool(values, "urgent"),
              note: str(values, "note"),
            }),
          "发文已登记",
        )
      }
      actions={actions}
      onAction={(action, record, values) => {
        const payload = {
          operator: str(values ?? {}, "operator"),
          note: str(values ?? {}, "note"),
        };
        if (action.key === "acknowledge") {
          return run(
            () => acknowledgeOutgoingRecord(projectId, record.id, payload),
            "发文已签收确认",
          );
        }
        return run(() => issueOutgoingRecord(projectId, record.id, payload), "发文已发出");
      }}
      emptyText="暂无发文记录，请先登记。"
    />
  );
}

/** 借阅：申请 → 审批 → 借出 → 归还；未审批不可借出，已归还不能重复归还。 */
export function DocumentBorrowSection({
  projectId,
  data,
  saving,
  loading,
  error,
  onRetry,
  run,
}: SectionProps) {
  const columns: ResourceColumn<BorrowRecord>[] = [
    { key: "code", header: "借阅编号" },
    {
      key: "document",
      header: "借阅资料",
      render: (r) => `${r.document_code} ${r.document_name}`.trim() || "—",
    },
    { key: "borrower", header: "借阅人" },
    { key: "department", header: "部门", render: (r) => r.department || "—" },
    { key: "purpose", header: "借阅用途", render: (r) => r.purpose || "—" },
    { key: "planned_return_date", header: "计划归还", render: (r) => r.planned_return_date || "—" },
    { key: "status", header: "状态", render: (r) => BORROW_STATUS_LABELS[r.status] ?? labelOf(r.status) },
    { key: "overdue", header: "是否逾期", render: (r) => (r.overdue ? "逾期" : "否") },
    { key: "approver", header: "审批人", render: (r) => r.approver || "—" },
    { key: "returned_at", header: "归还时间", render: (r) => r.returned_at || "—" },
  ];

  // 后端只允许借阅已归档资料，前端只列出已归档档案，避免无效请求。
  const fields: FieldConfig[] = [
    {
      name: "document_id",
      label: "借阅资料",
      type: "select",
      required: true,
      options: data.documents
        .filter((item) => item.status === "archived")
        .map((item) => ({ value: item.id, label: `${item.doc_number} ${item.name}` })),
    },
    { name: "borrower", label: "借阅人", required: true },
    { name: "department", label: "部门" },
    { name: "purpose", label: "借阅用途" },
    { name: "planned_return_date", label: "计划归还日期", type: "date" },
    { name: "note", label: "备注" },
  ];

  const actions: ResourceAction<BorrowRecord>[] = [
    {
      key: "approve",
      label: "审批通过",
      disabled: (record) => record.status !== "requested",
      confirmTitle: "审批借阅申请",
      confirmText: "审批通过后才能办理借出。",
      fields: [
        { name: "operator", label: "审批人（演示）" },
        { name: "note", label: "审批意见" },
      ],
    },
    {
      key: "reject",
      label: "驳回",
      destructive: true,
      disabled: (record) => record.status !== "requested",
      confirmText: "驳回后借阅申请终止，需重新申请。",
      fields: [
        { name: "operator", label: "审批人（演示）" },
        { name: "note", label: "驳回原因", required: true },
      ],
    },
    {
      key: "lend",
      label: "借出",
      disabled: (record) => record.status !== "approved",
      confirmText: "确认资料已实际借出给借阅人？",
      fields: [{ name: "operator", label: "经办人（演示）" }],
    },
    {
      key: "return",
      label: "归还",
      disabled: (record) => record.status !== "lent",
      confirmTitle: "登记资料归还",
      confirmText: "归还后借阅流程结束，不能重复归还。",
      fields: [
        { name: "operator", label: "经办人（演示）" },
        { name: "note", label: "归还说明" },
      ],
    },
  ];

  return (
    <ResourceSection<BorrowRecord>
      title="资料借阅"
      description="借阅申请 → 审批 → 借出 → 归还；仅已归档资料可借阅，未审批不可借出，超过计划归还日期标记逾期。"
      notice="逾期标记按计划归还日期计算，仅用于内部提醒。"
      records={data.borrows}
      columns={columns}
      fields={fields}
      createLabel="提交借阅申请"
      loading={loading}
      saving={saving}
      error={error}
      onRetry={onRetry}
      create={(values) =>
        run(
          () =>
            createBorrowRecord(projectId, {
              document_id: str(values, "document_id"),
              borrower: str(values, "borrower"),
              department: str(values, "department"),
              purpose: str(values, "purpose"),
              planned_return_date: optStr(values, "planned_return_date"),
              note: str(values, "note"),
            }),
          "借阅申请已提交",
        )
      }
      actions={actions}
      onAction={(action, record, values) => {
        const payload = {
          operator: str(values ?? {}, "operator"),
          note: str(values ?? {}, "note"),
        };
        switch (action.key) {
          case "approve":
            return run(() => approveBorrowRecord(projectId, record.id, payload), "借阅申请已审批通过");
          case "reject":
            return run(() => rejectBorrowRecord(projectId, record.id, payload), "借阅申请已驳回");
          case "lend":
            return run(() => lendBorrowRecord(projectId, record.id, payload), "资料已借出");
          default:
            return run(() => returnBorrowRecord(projectId, record.id, payload), "资料已归还");
        }
      }}
      emptyText="暂无借阅记录，请先提交申请。"
    />
  );
}
