"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import {
  actionSubcontractEntry,
  actionSubcontractEvaluation,
  actionSubcontractExit,
  activateSubcontractContract,
  archiveSubcontractContract,
  correctSubcontractMeasurement,
  convertSubcontractPaymentToCost,
  createSubcontractCertificate,
  createSubcontractChange,
  createSubcontractContract,
  createSubcontractEntry,
  createSubcontractEvaluation,
  createSubcontractExit,
  createSubcontractIssueLink,
  createSubcontractItem,
  createSubcontractLaborLink,
  createSubcontractMeasurement,
  createSubcontractParty,
  createSubcontractPayment,
  createSubcontractRelation,
  deleteSubcontractItem,
  describeApiError,
  disableSubcontractParty,
  getSubcontractArchive,
  getSubcontractPaymentEvidence,
  listSubcontractCostConversions,
  listSubcontractCostPreview,
  reviewSubcontractChange,
  reviewSubcontractMeasurement,
  reviewSubcontractPayment,
  updateSubcontractCertificate,
  updateSubcontractContract,
  updateSubcontractItem,
  updateSubcontractParty,
  updateSubcontractRelation,
  verifySubcontractCertificate,
} from "@/lib/api-client";
import { listSiteLogs, type SiteLog } from "@/lib/site-log-api";

import {
  ResourceSection,
  type FieldConfig,
  type FieldOption,
  type ResourceColumn,
  type ResourceFieldValue,
  type ResourceFieldValues,
} from "./resource-section";
import {
  CHANGE_KIND_LABELS,
  ISSUE_KIND_LABELS,
  PRICING_METHOD_LABELS,
  WARNING_LEVEL_LABELS,
  labelOf,
  moneyOrZero,
  today,
  type DataSectionProps,
  type SubcontractArchive,
  type SubcontractData,
} from "./types";
import type { SubcontractRelation } from "@/lib/api-client";
import type {
  SubcontractCostConversionRecord,
  SubcontractCostConversionSummary,
  SubcontractCostPreviewRow,
  SubcontractPayment,
  SubcontractPaymentEvidence,
} from "@/lib/api-client";

function str(value: ResourceFieldValue | undefined): string {
  return value === undefined || value === null ? "" : String(value);
}

function num(value: ResourceFieldValue | undefined): number {
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : 0;
}

function optionsOf(
  records: readonly { id: string; name: string; code?: string }[],
): FieldOption[] {
  return records.map((record) => ({
    value: record.id,
    label: record.code ? `${record.code} ${record.name}` : record.name,
  }));
}

function field(
  name: string,
  label: string,
  options: Partial<FieldConfig> = {},
): FieldConfig {
  return { name, label, type: "text", ...options };
}

function contractControl(data: SubcontractData): {
  fixed?: ResourceFieldValues;
  fields: FieldConfig[];
} {
  const contracts = data.contracts;
  if (contracts.length === 1) {
    return { fixed: { contract_id: contracts[0].id }, fields: [] };
  }
  return {
    fields: [
      field("contract_id", "合同", {
        type: "select",
        required: true,
        options: optionsOf(contracts),
        defaultValue: contracts[0]?.id ?? "",
      }),
    ],
  };
}

function StatCard({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="rounded-lg border p-3">
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className="text-xl font-semibold break-all">{value}</div>
      {hint ? <div className="text-xs text-muted-foreground">{hint}</div> : null}
    </div>
  );
}

const SUMMARY_LABELS: Record<string, string> = {
  contract_count: "合同数",
  active_contract_count: "生效合同",
  original_amount: "合同金额",
  approved_change_amount: "变更金额",
  effective_amount: "有效金额",
  measurement_count: "申报数",
  confirmed_quantity: "确认量",
  confirmed_amount: "确认金额",
  pending_count: "待处理",
  item_count: "清单条目",
  confirmed_item_count: "已确认条目",
  payment_count: "申请数",
  approved_amount: "已批金额",
  paid_amount: "已付金额",
  unpaid_amount: "未付金额",
  count: "数量",
  average_score: "平均分",
  max_score: "最高分",
  min_score: "最低分",
};

function summaryLabel(key: string): string {
  return SUMMARY_LABELS[key] ?? labelOf(key);
}

function SummaryRows({ values }: { values: Record<string, number | string> | undefined }) {
  const rows = Object.entries(values ?? {});
  if (!rows.length) return <p className="text-sm text-muted-foreground">暂无统计数据</p>;
  return (
    <dl className="grid gap-1 text-sm sm:grid-cols-2">
      {rows.map(([key, value]) => (
        <div key={key} className="flex justify-between gap-2 rounded border px-2 py-1">
          <dt className="text-muted-foreground">{summaryLabel(key)}</dt>
          <dd className="font-medium">{String(value)}</dd>
        </div>
      ))}
    </dl>
  );
}

export function SubcontractOverviewSection({ data }: DataSectionProps) {
  const overview = data.overview;
  const statistics = data.statistics;
  return (
    <section role="region" aria-label="分包总览" className="space-y-4">
      <h2 className="text-lg font-semibold">分包总览</h2>
      {!overview && !statistics ? (
        <p className="text-sm text-muted-foreground">暂无分包总览数据</p>
      ) : null}
      {overview ? (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <StatCard label="分包单位" value={String(overview.party_count)} />
          <StatCard label="合同数量" value={String(overview.contract_count)} hint={`生效 ${overview.active_contract_count}`} />
          <StatCard label="在场单位" value={String(overview.on_site_party_count)} />
          <StatCard label="清单条目" value={String(overview.item_count)} />
          <StatCard label="计量申报" value={String(overview.measurement_count)} hint={`确认量 ${overview.confirmed_quantity_total}`} />
          <StatCard label="已付款" value={moneyOrZero(overview.paid_amount)} />
          <StatCard label="应付金额" value={moneyOrZero(overview.payable_amount)} />
          <StatCard label="履约预警" value={String(overview.warning_count)} hint={`评价 ${overview.evaluation_count}`} />
        </div>
      ) : null}
      {statistics ? (
        <div className="grid gap-4 lg:grid-cols-2">
          <div className="space-y-2 rounded-lg border p-4">
            <h3 className="font-medium">合同统计</h3>
            <SummaryRows values={statistics.contract_summary} />
          </div>
          <div className="space-y-2 rounded-lg border p-4">
            <h3 className="font-medium">计量与统计（{statistics.month ?? "全部"}）</h3>
            <SummaryRows values={statistics.measurement_summary} />
          </div>
          <div className="space-y-2 rounded-lg border p-4">
            <h3 className="font-medium">付款统计</h3>
            <SummaryRows values={statistics.payment_summary} />
          </div>
          <div className="space-y-2 rounded-lg border p-4">
            <h3 className="font-medium">评价统计</h3>
            <SummaryRows values={statistics.evaluation_summary} />
          </div>
        </div>
      ) : null}
      <div className="grid gap-4 lg:grid-cols-2">
        <div className="space-y-2 rounded-lg border p-4">
          <h3 className="font-medium">近期预警</h3>
          {data.warnings.length === 0 ? (
            <p className="text-sm text-muted-foreground">暂无近期预警</p>
          ) : (
            <ul className="space-y-1 text-sm">
              {data.warnings.slice(0, 8).map((warning) => (
                <li key={warning.id} className="rounded border px-2 py-1">
                  <span className="font-medium">{warning.message}</span>
                  <span className="ml-2 text-muted-foreground">{labelOf(warning.level)}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
        <div className="space-y-2 rounded-lg border p-4">
          <h3 className="font-medium">近期状态事件</h3>
          {data.events.length === 0 ? (
            <p className="text-sm text-muted-foreground">暂无近期事件</p>
          ) : (
            <ul className="space-y-1 text-sm">
              {data.events.slice(0, 8).map((event) => (
                <li key={event.id} className="flex flex-wrap justify-between gap-2 rounded border px-2 py-1">
                  <span>{labelOf(event.action)} → {labelOf(event.to_status)}</span>
                  <span className="text-muted-foreground">{event.created_at}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </section>
  );
}

const partyFields: FieldConfig[] = [
  field("name", "单位名称", { required: true }),
  field("credit_code", "统一社会信用代码"),
  field("legal_representative", "法定代表人"),
  field("party_type", "单位类型"),
  field("contact", "联系人"),
  field("phone", "联系电话"),
  field("address", "地址"),
  field("note", "备注"),
];

export function SubcontractPartySection(props: DataSectionProps) {
  const columns: ResourceColumn<(typeof props.data.parties)[number]>[] = [
    { key: "code", header: "编码" },
    { key: "name", header: "单位名称" },
    { key: "credit_code", header: "信用代码" },
    { key: "legal_representative", header: "法定代表人" },
    { key: "party_type", header: "单位类型" },
    { key: "contact", header: "联系人" },
    { key: "phone", header: "电话" },
    { key: "address", header: "地址" },
    { key: "status", header: "状态", render: (record) => labelOf(record.status) },
  ];
  return (
    <ResourceSection
      title="单位档案"
      description="维护分包单位档案，停用后不可再用于新的合同。"
      records={props.data.parties}
      columns={columns}
      fields={partyFields}
      loading={props.loading}
      saving={props.saving}
      error={props.error}
      onRetry={props.onRetry}
      create={(values) =>
        props.run(
          () =>
            createSubcontractParty(props.projectId, {
              name: str(values.name),
              credit_code: str(values.credit_code),
              legal_representative: values.legal_representative
                ? str(values.legal_representative)
                : null,
              party_type: str(values.party_type),
              contact: str(values.contact),
              phone: str(values.phone),
              address: str(values.address),
              note: str(values.note),
            }),
          "单位档案已创建",
        )
      }
      update={(id, values) =>
        props.run(
          () =>
            updateSubcontractParty(props.projectId, id, {
              name: str(values.name),
              credit_code: str(values.credit_code),
              legal_representative: values.legal_representative
                ? str(values.legal_representative)
                : null,
              party_type: str(values.party_type),
              contact: str(values.contact),
              phone: str(values.phone),
              address: str(values.address),
              note: str(values.note),
            }),
          "单位档案已更新",
        )
      }
      actions={[
        {
          key: "disable",
          label: "停用",
          destructive: true,
          confirmText: "停用后该单位不能再用于新合同，确认继续吗？",
          disabled: (record) => record.status === "inactive",
        },
      ]}
      onAction={(_, party) =>
        props.run(
          () => disableSubcontractParty(props.projectId, party.id, { note: "停用分包单位" }),
          "单位已停用",
        )
      }
    />
  );
}

const certificateFields: FieldConfig[] = [
  field("party_id", "分包单位", { type: "select", required: true }),
  field("name", "证照名称", { required: true }),
  field("certificate_no", "证照编号", { required: true }),
  field("level", "资质等级"),
  field("valid_from", "有效期自", { type: "date" }),
  field("valid_to", "有效期至", { type: "date" }),
  field("note", "备注"),
];

export function SubcontractCertificateSection(props: DataSectionProps) {
  const fields = certificateFields.map((item) =>
    item.name === "party_id"
      ? {
          ...item,
          options: optionsOf(props.data.parties),
          defaultValue: props.data.parties[0]?.id ?? "",
        }
      : item,
  );
  const columns: ResourceColumn<(typeof props.data.certificates)[number]>[] = [
    { key: "code", header: "编码" },
    {
      key: "party_id",
      header: "分包单位",
      render: (record) =>
        props.data.parties.find((party) => party.id === record.party_id)?.name ?? record.party_id,
    },
    { key: "name", header: "证照名称" },
    { key: "certificate_no", header: "证照编号" },
    { key: "level", header: "等级" },
    { key: "valid_from", header: "有效期自" },
    { key: "valid_to", header: "有效期至" },
    { key: "verify_status", header: "核验状态", render: (record) => labelOf(record.verify_status) },
  ];
  return (
    <ResourceSection
      title="资质证照"
      description="登记分包单位资质证照并记录内部核验结果。"
      notice="证照核验仅为本系统内部登记，不代表官方核验结论。"
      records={props.data.certificates}
      columns={columns}
      fields={fields}
      loading={props.loading}
      saving={props.saving}
      error={props.error}
      onRetry={props.onRetry}
      create={(values) =>
        props.run(
          () =>
            createSubcontractCertificate(props.projectId, {
              party_id: str(values.party_id),
              name: str(values.name),
              certificate_no: str(values.certificate_no),
              level: str(values.level),
              valid_from: str(values.valid_from),
              valid_to: str(values.valid_to),
              note: str(values.note),
            }),
          "资质证照已登记",
        )
      }
      update={(id, values) =>
        props.run(
          () =>
            updateSubcontractCertificate(props.projectId, id, {
              name: str(values.name),
              certificate_no: str(values.certificate_no),
              level: str(values.level),
              valid_from: str(values.valid_from),
              valid_to: str(values.valid_to),
              note: str(values.note),
            }),
          "资质证照已更新",
        )
      }
      actions={[
        {
          key: "verify",
          label: "核验通过",
          confirmText: "登记为已核验状态，确认继续吗？",
          disabled: (record) => record.verify_status === "verified",
        },
      ]}
      onAction={(_, certificate) =>
        props.run(
          () =>
            verifySubcontractCertificate(props.projectId, certificate.id, {
              verify_status: "verified",
              operator: "当前用户",
              note: "证照核验通过",
            }),
          "证照核验结果已登记",
        )
      }
    />
  );
}

const contractFields: FieldConfig[] = [
  field("party_id", "分包单位", { type: "select", required: true }),
  field("name", "合同名称", { required: true }),
  field("contract_type", "合同类型"),
  field("scope", "承包范围"),
  field("work_area", "施工区域"),
  field("pricing_method", "计价方式", {
    type: "select",
    options: Object.entries(PRICING_METHOD_LABELS).map(([value, label]) => ({ value, label })),
    defaultValue: "unit_price",
  }),
  field("signed_date", "签订日期", { type: "date" }),
  field("tax_rate", "税率", { required: true, placeholder: "如 0.09" }),
  field("amount_ex_tax", "不含税金额", { type: "number", required: true }),
  field("planned_start", "计划开始", { type: "date" }),
  field("planned_end", "计划结束", { type: "date" }),
  field("note", "备注"),
];

export function SubcontractContractSection(props: DataSectionProps) {
  const fields = contractFields.map((item) =>
    item.name === "party_id"
      ? {
          ...item,
          options: optionsOf(props.data.parties),
          defaultValue: props.data.parties[0]?.id ?? "",
        }
      : item,
  );
  const columns: ResourceColumn<(typeof props.data.contracts)[number]>[] = [
    { key: "code", header: "合同编号" },
    { key: "name", header: "合同名称" },
    {
      key: "party_id",
      header: "分包单位",
      render: (record) =>
        props.data.parties.find((party) => party.id === record.party_id)?.name ?? record.party_id,
    },
    {
      key: "pricing_method",
      header: "计价方式",
      render: (record) => PRICING_METHOD_LABELS[record.pricing_method] ?? record.pricing_method,
    },
    { key: "amount_ex_tax", header: "合同金额（不含税）", render: (record) => moneyOrZero(record.amount_ex_tax) },
    { key: "planned_start", header: "计划开始" },
    { key: "planned_end", header: "计划结束" },
    { key: "status", header: "状态", render: (record) => labelOf(record.status) },
    {
      key: "totals",
      header: "已确认 / 已付 / 应付",
      render: () => {
        const totals = props.data.contractTotals;
        return totals
          ? `${moneyOrZero(totals.confirmed_measurement_amount)} / ${moneyOrZero(totals.paid_amount)} / ${moneyOrZero(totals.unpaid_amount)}`
          : "—";
      },
    },
  ];
  return (
    <ResourceSection
      title="合同管理"
      description="合同生效后联动清单、计量、付款与履约统计。"
      records={props.data.contracts}
      columns={columns}
      fields={fields}
      loading={props.loading}
      saving={props.saving}
      error={props.error}
      onRetry={props.onRetry}
      create={(values) =>
        props.run(
          () =>
            createSubcontractContract(props.projectId, {
              party_id: str(values.party_id),
              name: str(values.name),
              contract_type: str(values.contract_type),
              scope: str(values.scope),
              work_area: str(values.work_area),
              pricing_method: str(values.pricing_method),
              signed_date: str(values.signed_date),
              tax_rate: str(values.tax_rate),
              amount_ex_tax: str(values.amount_ex_tax),
              planned_start: str(values.planned_start),
              planned_end: str(values.planned_end),
              note: str(values.note),
            }),
          "分包合同已创建",
        )
      }
      update={(id, values) =>
        props.run(
          () =>
            updateSubcontractContract(props.projectId, id, {
              name: str(values.name),
              contract_type: str(values.contract_type),
              scope: str(values.scope),
              work_area: str(values.work_area),
              pricing_method: str(values.pricing_method),
              signed_date: str(values.signed_date),
              tax_rate: str(values.tax_rate),
              amount_ex_tax: str(values.amount_ex_tax),
              planned_start: str(values.planned_start),
              planned_end: str(values.planned_end),
              note: str(values.note),
            }),
          "分包合同已更新",
        )
      }
      canEdit={(record) => record.status === "draft"}
      actions={[
        {
          key: "activate",
          label: "生效",
          confirmText: "合同生效后将启用金额与履约控制，确认继续吗？",
          disabled: (record) => record.status === "active",
        },
        {
          key: "archive",
          label: "归档",
          destructive: true,
          confirmText: "归档为终态，确认继续吗？",
          disabled: (record) => record.status === "archived",
        },
      ]}
      onAction={(action, contract) =>
        props.run(
          () =>
            action.key === "activate"
              ? activateSubcontractContract(props.projectId, contract.id, { note: "合同生效" })
              : archiveSubcontractContract(props.projectId, contract.id, { note: "合同归档" }),
          action.key === "activate" ? "合同已生效" : "合同已归档",
        )
      }
    />
  );
}

const itemFields: FieldConfig[] = [
  field("name", "清单名称", { required: true }),
  field("unit", "单位", { required: true }),
  field("quantity", "清单数量", { type: "number", required: true }),
  field("unit_price", "综合单价", { type: "number", required: true }),
  field("location", "部位"),
  field("work_area", "施工区域"),
  field("scope_description", "工作内容"),
  field("note", "备注"),
];

export function SubcontractItemSection(props: DataSectionProps) {
  const contract = contractControl(props.data);
  const columns: ResourceColumn<(typeof props.data.items)[number]>[] = [
    { key: "code", header: "编码" },
    { key: "name", header: "清单名称" },
    { key: "unit", header: "单位" },
    { key: "quantity", header: "清单量" },
    { key: "unit_price", header: "单价", render: (record) => moneyOrZero(record.unit_price) },
    { key: "amount", header: "金额", render: (record) => moneyOrZero(record.amount) },
    { key: "confirmed_quantity", header: "已确认量" },
    { key: "remaining_quantity", header: "剩余量" },
  ];
  return (
    <ResourceSection
      title="清单管理"
      description="合同清单是工程量申报和超合同量校验的基准。"
      records={props.data.items}
      columns={columns}
      fields={[...contract.fields, ...itemFields]}
      fixed={contract.fixed}
      loading={props.loading}
      saving={props.saving}
      error={props.error}
      onRetry={props.onRetry}
      emptyText="暂无清单条目，请先创建分包合同。"
      create={(values) => {
        const contractId = str(values.contract_id);
        return props.run(
          () =>
            createSubcontractItem(props.projectId, contractId, {
              name: str(values.name),
              unit: str(values.unit),
              quantity: str(values.quantity),
              unit_price: str(values.unit_price),
              location: str(values.location),
              work_area: str(values.work_area),
              scope_description: str(values.scope_description),
              note: str(values.note),
            }),
          "清单条目已创建",
        );
      }}
      update={(id, values) => {
        const contractId = str(values.contract_id);
        return props.run(
          () =>
            updateSubcontractItem(props.projectId, contractId, id, {
              name: str(values.name),
              unit: str(values.unit),
              quantity: str(values.quantity),
              unit_price: str(values.unit_price),
              location: str(values.location),
              work_area: str(values.work_area),
              scope_description: str(values.scope_description),
              note: str(values.note),
            }),
          "清单条目已更新",
        );
      }}
      actions={[
        {
          key: "delete",
          label: "删除",
          destructive: true,
          confirmText: "删除清单条目后不可恢复，确认继续吗？",
        },
      ]}
      onAction={(_, item) =>
        props.run(
          () => deleteSubcontractItem(props.projectId, item.contract_id, item.id),
          "清单条目已删除",
        )
      }
    />
  );
}

const changeFields: FieldConfig[] = [
  field("kind", "变更类型", {
    type: "select",
    required: true,
    options: Object.entries(CHANGE_KIND_LABELS).map(([value, label]) => ({ value, label })),
    defaultValue: "variation",
  }),
  field("reason", "变更原因", { required: true }),
  field("amount_delta", "不含税金额增减", { type: "number", required: true }),
  field("scope_change", "范围变化"),
];

export function SubcontractChangeSection(props: DataSectionProps) {
  const contract = contractControl(props.data);
  const columns: ResourceColumn<(typeof props.data.changes)[number]>[] = [
    { key: "code", header: "编号" },
    {
      key: "contract_id",
      header: "合同",
      render: (record) =>
        props.data.contracts.find((item) => item.id === record.contract_id)?.name ?? record.contract_id,
    },
    { key: "kind", header: "类型", render: (record) => CHANGE_KIND_LABELS[record.kind] ?? record.kind },
    { key: "reason", header: "原因" },
    { key: "amount_delta", header: "金额增减", render: (record) => moneyOrZero(record.amount_delta) },
    { key: "amount_after_ex_tax", header: "变更后金额", render: (record) => moneyOrZero(record.amount_after_ex_tax) },
    { key: "status", header: "状态", render: (record) => labelOf(record.status) },
  ];
  return (
    <ResourceSection
      title="变更与补充协议"
      description="审批通过的变更计入合同有效金额。"
      records={props.data.changes}
      columns={columns}
      fields={[...contract.fields, ...changeFields]}
      fixed={contract.fixed}
      loading={props.loading}
      saving={props.saving}
      error={props.error}
      onRetry={props.onRetry}
      create={(values) => {
        const contractId = str(values.contract_id);
        return props.run(
          () =>
            createSubcontractChange(props.projectId, contractId, {
              kind: str(values.kind),
              reason: str(values.reason),
              amount_delta: str(values.amount_delta),
              scope_change: str(values.scope_change),
            }),
          "变更申请已创建",
        );
      }}
      actions={[
        {
          key: "approve",
          label: "批准",
          confirmText: "批准后将更新合同有效金额，确认继续吗？",
          disabled: (record) => record.status !== "submitted" && record.status !== "draft",
        },
        {
          key: "reject",
          label: "驳回",
          destructive: true,
          confirmText: "驳回后该变更不再计入有效金额，确认继续吗？",
          disabled: (record) => record.status !== "submitted" && record.status !== "draft",
        },
      ]}
      onAction={(action, change) =>
        props.run(
          () =>
            reviewSubcontractChange(props.projectId, change.id, {
              action: action.key,
              comment: action.key === "reject" ? "变更被驳回" : "变更已批准",
              operator: "当前用户",
            }),
          action.key === "approve" ? "变更已批准" : "变更已驳回",
        )
      }
    />
  );
}

const partyAndContractFields = (data: SubcontractData): FieldConfig[] => [
  field("party_id", "分包单位", {
    type: "select",
    required: true,
    options: optionsOf(data.parties),
    defaultValue: data.parties[0]?.id ?? "",
  }),
  field("contract_id", "合同", {
    type: "select",
    required: true,
    options: optionsOf(data.contracts),
    defaultValue: data.contracts[0]?.id ?? "",
  }),
];

const entryFields: FieldConfig[] = [
  field("planned_date", "计划进场日期", { type: "date", defaultValue: today() }),
  field("work_area", "作业区域"),
  field("scope", "履约范围"),
  field("site_manager", "现场负责人"),
  field("note", "备注"),
];

const exitFields: FieldConfig[] = [
  field("entry_id", "进场记录", { type: "select" }),
  field("planned_date", "计划退场日期", { type: "date", defaultValue: today() }),
  field("reason", "退场原因", { required: true }),
];

const relationFields: FieldConfig[] = [
  field("wbs_task_id", "WBS 任务 ID"),
  field("schedule_plan_id", "进度计划 ID"),
  field("schedule_task_id", "进度任务 ID"),
  field("description", "履约范围说明"),
];

/**
 * 当前项目施工日志选项：仅用于「来源施工日志」下拉框。
 * 加载失败时返回空列表并交由区域错误提示展示，绝不复用其它项目的日志。
 */
function useSiteLogOptions(projectId: string): { logs: SiteLog[]; error: unknown } {
  const [logs, setLogs] = useState<SiteLog[]>([]);
  const [error, setError] = useState<unknown>(null);
  useEffect(() => {
    let current = true;
    setError(null);
    if (!projectId) {
      setLogs([]);
      return () => {
        current = false;
      };
    }
    listSiteLogs(projectId, { page: 1, limit: 100 })
      .then((result) => {
        if (current) setLogs(result.data.items);
      })
      .catch((cause: unknown) => {
        if (!current) return;
        setLogs([]);
        setError(cause);
      });
    return () => {
      current = false;
    };
  }, [projectId]);
  return { logs, error };
}

/** 来源施工日志只读摘要：仅展示履约记录上显式保存的日志编号、日期与部位。 */
function SourceSiteLogCard({
  relation,
  projectId,
  label = "来源施工日志",
}: {
  relation: SubcontractRelation;
  projectId: string;
  label?: string;
}) {
  return (
    <section aria-label={label} className="space-y-2 rounded-lg border p-4">
      <div className="flex items-center justify-between gap-2">
        <h3 className="font-semibold">{label}</h3>
        <span className="text-xs text-muted-foreground">只读摘要</span>
      </div>
      {relation.site_log_id ? (
        <dl className="grid gap-1 text-sm sm:grid-cols-2">
          <div className="flex justify-between gap-2 rounded border px-2 py-1">
            <dt className="text-muted-foreground">日志编号</dt>
            <dd>
              <Link
                aria-label={`查看施工日志 ${relation.site_log_no ?? relation.site_log_id}`}
                className="font-mono text-blue-600 underline"
                href={`/site-logs?projectId=${encodeURIComponent(projectId)}&logId=${encodeURIComponent(relation.site_log_id)}`}
              >
                {relation.site_log_no ?? relation.site_log_id}
              </Link>
            </dd>
          </div>
          <div className="flex justify-between gap-2 rounded border px-2 py-1">
            <dt className="text-muted-foreground">施工日期</dt>
            <dd>{relation.site_log_date ?? "—"}</dd>
          </div>
          <div className="flex justify-between gap-2 rounded border px-2 py-1 sm:col-span-2">
            <dt className="text-muted-foreground">施工部位</dt>
            <dd>{relation.site_log_location || "—"}</dd>
          </div>
          <div className="flex justify-between gap-2 rounded border px-2 py-1 sm:col-span-2">
            <dt className="text-muted-foreground">履约范围说明</dt>
            <dd>{relation.description || "—"}</dd>
          </div>
        </dl>
      ) : (
        <p className="text-sm text-muted-foreground">该履约记录未关联施工日志。</p>
      )}
    </section>
  );
}

export function SubcontractEntryExitSection(props: DataSectionProps) {
  const commonFields = partyAndContractFields(props.data);
  const relationContract = contractControl(props.data);
  const siteLogOptions = useSiteLogOptions(props.projectId);
  // 解除关联需要显式提交 null；统一在编辑提交时判定，避免把空串当作有效日志 ID。
  const relationSiteLogField = field("site_log_id", "来源施工日志", {
    type: "select",
    options: siteLogOptions.logs.map((log) => ({
      value: log.id,
      label: `${log.log_no} ${log.log_date} ${log.construction_location}`,
    })),
  });
  const exitFieldsWithOptions = exitFields.map((item) =>
    item.name === "entry_id"
      ? {
          ...item,
          options: optionsOf(props.data.entries.map((e) => ({ id: e.id, name: e.code ?? e.id }))),
        }
      : item,
  );
  const entryColumns: ResourceColumn<(typeof props.data.entries)[number]>[] = [
    { key: "code", header: "编号" },
    { key: "party_name", header: "分包单位" },
    { key: "contract_id", header: "合同 ID" },
    { key: "planned_date", header: "计划进场" },
    { key: "actual_date", header: "实际进场" },
    { key: "site_manager", header: "现场负责人" },
    { key: "work_area", header: "作业区域" },
    { key: "status", header: "状态", render: (record) => labelOf(record.status) },
  ];
  const exitColumns: ResourceColumn<(typeof props.data.exits)[number]>[] = [
    { key: "code", header: "编号" },
    { key: "party_name", header: "分包单位" },
    { key: "planned_date", header: "计划退场" },
    { key: "actual_date", header: "实际退场" },
    { key: "reason", header: "原因" },
    { key: "status", header: "状态", render: (record) => labelOf(record.status) },
  ];
  const relationColumns: ResourceColumn<(typeof props.data.relations)[number]>[] = [
    { key: "code", header: "编号" },
    { key: "wbs_task_name", header: "WBS 任务" },
    { key: "schedule_task_name", header: "进度任务" },
    { key: "schedule_planned_percent", header: "计划完成率" },
    { key: "schedule_actual_percent", header: "实际完成率" },
    { key: "description", header: "履约范围" },
    {
      key: "site_log_id",
      header: "来源施工日志",
      render: (record) =>
        record.site_log_id ? (
          <Link
            aria-label={`查看施工日志 ${record.site_log_no ?? record.site_log_id}`}
            className="font-mono text-blue-600 underline"
            href={`/site-logs?projectId=${encodeURIComponent(props.projectId)}&logId=${encodeURIComponent(record.site_log_id)}`}
          >
            {record.site_log_no ?? record.site_log_id}
          </Link>
        ) : (
          "—"
        ),
    },
  ];
  return (
    <section role="region" aria-label="进退场与履约范围" className="space-y-4">
      <h2 className="text-lg font-semibold">进退场与履约范围</h2>
      <ResourceSection
        title="人员进场"
        records={props.data.entries}
        columns={entryColumns}
        fields={[...commonFields, ...entryFields]}
        loading={props.loading}
        saving={props.saving}
        error={props.error}
        onRetry={props.onRetry}
        createLabel="新增进场记录"
        create={(values) =>
          props.run(
            () =>
              createSubcontractEntry(props.projectId, {
                party_id: str(values.party_id),
                contract_id: str(values.contract_id),
                planned_date: str(values.planned_date),
                work_area: str(values.work_area),
                scope: str(values.scope),
                site_manager: str(values.site_manager),
                note: str(values.note),
              }),
            "进场记录已创建",
          )
        }
        actions={[
          { key: "submit", label: "提交", confirmText: "确认提交进场记录？" },
          { key: "approve", label: "批准", confirmText: "确认批准进场记录？" },
          { key: "confirm", label: "确认进场", confirmText: "确认人员已经进场？" },
        ]}
        onAction={(action, entry) =>
          props.run(
            () =>
              actionSubcontractEntry(props.projectId, entry.id, {
                action: action.key,
                actual_date: today(),
                note: `${action.label}进场记录`,
              }),
            `进场记录已${action.label}`,
          )
        }
      />
      <ResourceSection
        title="人员退场"
        records={props.data.exits}
        columns={exitColumns}
        fields={[...commonFields, ...exitFieldsWithOptions]}
        loading={props.loading}
        saving={props.saving}
        error={props.error}
        onRetry={props.onRetry}
        createLabel="新增退场记录"
        create={(values) =>
          props.run(
            () =>
              createSubcontractExit(props.projectId, {
                party_id: str(values.party_id),
                entry_id: str(values.entry_id),
                planned_date: str(values.planned_date),
                reason: str(values.reason),
              }),
            "退场记录已创建",
          )
        }
        actions={[
          { key: "submit", label: "提交", confirmText: "确认提交退场记录？" },
          { key: "approve", label: "批准", confirmText: "确认批准退场记录？" },
          { key: "confirm", label: "确认退场", confirmText: "确认人员已经退场？" },
        ]}
        onAction={(action, exit) =>
          props.run(
            () =>
              actionSubcontractExit(props.projectId, exit.id, {
                action: action.key,
                actual_date: today(),
                note: `${action.label}退场记录`,
              }),
            `退场记录已${action.label}`,
          )
        }
      />
      <ResourceSection
        title="履约范围关联"
        description="关联 WBS、进度计划与进度任务，跟踪计划与实际履约范围；可选关联本项目施工日志作为履约证据。"
        notice="来源施工日志仅建立证据关联，不会据此确认工程量、生成结算或支付，也不会推进履约状态。"
        records={props.data.relations}
        columns={relationColumns}
        fields={[...relationContract.fields, ...relationFields, relationSiteLogField]}
        fixed={relationContract.fixed}
        loading={props.loading}
        saving={props.saving}
        error={props.error}
        onRetry={props.onRetry}
        createLabel="新增履约范围"
        create={(values) =>
          props.run(
            () =>
              createSubcontractRelation(props.projectId, {
                contract_id: str(values.contract_id),
                wbs_task_id: str(values.wbs_task_id),
                schedule_plan_id: str(values.schedule_plan_id),
                schedule_task_id: str(values.schedule_task_id),
                description: str(values.description),
                site_log_id: str(values.site_log_id) || null,
              }),
            "履约范围关联已创建",
          )
        }
        update={(id, values) =>
          props.run(
            () =>
              updateSubcontractRelation(props.projectId, id, {
                description: str(values.description),
                site_log_id: str(values.site_log_id) || null,
              }),
            "履约范围关联已更新",
          )
        }
      />
      {siteLogOptions.error !== null ? (
        <p role="alert" className="text-sm text-destructive">
          施工日志选项加载失败：{describeApiError(siteLogOptions.error).description}
        </p>
      ) : null}
    </section>
  );
}

const measurementFields: FieldConfig[] = [
  field("period", "申报月份", { type: "month", required: true, defaultValue: today().slice(0, 7) }),
  field("item_id", "清单条目", { type: "select", required: true }),
  field("declared_quantity", "申报工程量", { type: "number", required: true }),
  field("declared_date", "申报日期", { type: "date", defaultValue: today() }),
  field("reporter", "申报人"),
  field("location", "部位"),
  field("note", "备注"),
];

export function SubcontractMeasurementDeclareSection(props: DataSectionProps) {
  const contract = contractControl(props.data);
  const fields = measurementFields.map((item) =>
    item.name === "item_id"
      ? {
          ...item,
          options: optionsOf(props.data.items),
          defaultValue: props.data.items[0]?.id ?? "",
        }
      : item,
  );
  const columns: ResourceColumn<(typeof props.data.measurements)[number]>[] = [
    { key: "code", header: "申报编号" },
    { key: "period", header: "申报期间" },
    { key: "item_code", header: "清单编码" },
    { key: "item_name", header: "清单名称" },
    { key: "declared_quantity", header: "申报量" },
    { key: "unit", header: "单位" },
    { key: "declared_date", header: "申报日期" },
    { key: "reporter", header: "申报人" },
    { key: "status", header: "状态", render: (record) => labelOf(record.status) },
  ];
  return (
    <ResourceSection
      title="工程量申报"
      description="按清单条目和期间申报工程量，申报量不得突破合同有效范围。"
      records={props.data.measurements}
      columns={columns}
      fields={[...contract.fields, ...fields]}
      fixed={contract.fixed}
      loading={props.loading}
      saving={props.saving}
      error={props.error}
      onRetry={props.onRetry}
      createLabel="新增工程量申报"
      create={(values) =>
        props.run(
          () =>
            createSubcontractMeasurement(props.projectId, {
              contract_id: str(values.contract_id),
              item_id: str(values.item_id),
              period: str(values.period),
              declared_quantity: str(values.declared_quantity),
              declared_date: str(values.declared_date),
              reporter: str(values.reporter),
              location: str(values.location),
              note: str(values.note),
            }),
          "工程量申报已提交",
        )
      }
    />
  );
}

export function SubcontractMeasurementReviewSection(props: DataSectionProps) {
  const columns: ResourceColumn<(typeof props.data.measurements)[number]>[] = [
    { key: "code", header: "申报编号" },
    { key: "period", header: "期间" },
    { key: "item_name", header: "清单名称" },
    { key: "declared_quantity", header: "申报量" },
    { key: "unit", header: "单位" },
    { key: "reviewed_quantity", header: "审核量" },
    {
      key: "confirmed_quantity",
      header: "已确认量",
      render: (record) => record.confirmed_quantity || "0",
    },
    {
      key: "confirmed_amount",
      header: "已确认金额",
      render: (record) => moneyOrZero(record.confirmed_amount),
    },
    { key: "status", header: "状态", render: (record) => labelOf(record.status) },
    { key: "review_comment", header: "审核意见" },
  ];
  return (
    <ResourceSection
      title="审核与计量"
      description="审核、确认或退回工程量申报；确认后生成已确认量与已确认金额。"
      records={props.data.measurements}
      columns={columns}
      loading={props.loading}
      saving={props.saving}
      error={props.error}
      onRetry={props.onRetry}
      actions={[
        {
          key: "review",
          label: "审核",
          confirmText: "确认完成工程量审核？",
          fields: [field("reviewed_quantity", "审核工程量", { type: "number" }), field("comment", "审核意见")],
        },
        {
          key: "confirm",
          label: "确认计量",
          confirmText: "确认后将锁定已确认量额，确认继续吗？",
          fields: [field("reviewed_quantity", "确认工程量", { type: "number" }), field("comment", "确认意见")],
        },
        {
          key: "return",
          label: "退回",
          destructive: true,
          confirmText: "退回后需重新申报，确认继续吗？",
          fields: [field("comment", "退回原因", { required: true })],
        },
        {
          key: "correct",
          label: "更正",
          destructive: true,
          confirmText: "更正将追加一条更正记录，确认继续吗？",
          fields: [
            field("correction_quantity", "更正后工程量", { type: "number", required: true }),
            field("reason", "更正原因", { required: true }),
          ],
        },
      ]}
      onAction={(action, measurement, values) => {
        if (action.key === "correct") {
          return props.run(
            () =>
              correctSubcontractMeasurement(props.projectId, measurement.id, {
                correction_quantity: str(values?.correction_quantity),
                reason: str(values?.reason),
                operator: "当前用户",
              }),
            "工程量更正已提交",
          );
        }
        return props.run(
          () =>
            reviewSubcontractMeasurement(props.projectId, measurement.id, {
              action: action.key,
              reviewed_quantity: str(values?.reviewed_quantity),
              operator: "当前用户",
              comment: str(values?.comment),
            }),
          `工程量申报已${action.label}`,
        );
      }}
    />
  );
}

const paymentFields: FieldConfig[] = [
  field("term_name", "付款条款"),
  field("amount", "申请金额", { required: true, placeholder: "如 100000.00" }),
  field("apply_date", "申请日期", { type: "date", defaultValue: today() }),
  field("applicant", "申请人", { defaultValue: "当前用户" }),
  field("retention_deduction", "质保金扣款"),
  field("bond_deduction", "履约保证金扣款"),
  field("advance_deduction", "预付款扣回"),
  field("other_deduction", "其他扣款"),
  field("note", "备注"),
];

export function SubcontractPaymentSection(props: DataSectionProps) {
  const contract = contractControl(props.data);
  return (
    <>
      <PaymentLedgerSection {...props} contract={contract} />
      <PaymentEvidencePanel projectId={props.projectId} payments={props.data.payments} />
      <PaymentCostConversionSection projectId={props.projectId} />
    </>
  );
}

function PaymentLedgerSection(
  props: DataSectionProps & { contract: ReturnType<typeof contractControl> },
) {
  // 已选计量依据：仅允许选择当前付款合同下已确认的计量记录
  const [selectedMeasurementIds, setSelectedMeasurementIds] = useState<string[]>([]);
  const fixedContractId = props.contract.fixed?.contract_id;
  const fixedContract = fixedContractId === undefined ? "" : String(fixedContractId);
  const resolveContractId = (value: unknown) => fixedContract || String(value ?? "");
  // 记录表单当前所属合同，用于识别合同切换（合同由 fixed 固定时无切换入口）
  const formContractId = useRef(fixedContract);

  useEffect(() => {
    // 项目切换时清空已选计量依据，避免跨项目残留
    setSelectedMeasurementIds([]);
  }, [props.projectId]);

  function confirmedMeasurements(contractId: string) {
    if (!contractId) return [];
    return props.data.measurements.filter(
      (item) => item.contract_id === contractId && item.status === "confirmed",
    );
  }

  function toggleMeasurement(contractId: string, measurementId: string, checked: boolean) {
    const allowed = new Set(
      confirmedMeasurements(contractId).map((item) => item.id),
    );
    if (!allowed.has(measurementId)) return;
    setSelectedMeasurementIds((current) => {
      if (checked) return current.includes(measurementId) ? current : [...current, measurementId];
      return current.filter((id) => id !== measurementId);
    });
  }

  const columns: ResourceColumn<(typeof props.data.payments)[number]>[] = [
    { key: "code", header: "申请编号" },
    {
      key: "contract_id",
      header: "合同",
      render: (record) =>
        props.data.contracts.find((item) => item.id === record.contract_id)?.name ?? record.contract_id,
    },
    { key: "term_name", header: "付款条款" },
    { key: "amount", header: "申请金额", render: (record) => moneyOrZero(record.amount) },
    { key: "net_amount", header: "应付净额", render: (record) => moneyOrZero(record.net_amount) },
    { key: "apply_date", header: "申请日期" },
    { key: "status", header: "状态", render: (record) => labelOf(record.status) },
    { key: "paid_at", header: "支付时间" },
  ];
  return (
    <ResourceSection
      title="付款申请与应付台账"
      description="付款申请经审批、确认支付后进入应付台账。"
      notice={`当前项目应付金额：${moneyOrZero(props.data.overview?.payable_amount)}；台账仅用于内部记录，不执行真实支付。`}
      records={props.data.payments}
      columns={columns}
      fields={[...props.contract.fields, ...paymentFields]}
      fixed={props.contract.fixed}
      loading={props.loading}
      saving={props.saving}
      error={props.error}
      onRetry={props.onRetry}
      createLabel="新增付款申请"
      onFieldChange={(name, value) => {
        // 付款合同变化时立即清空全部已选计量，避免切回原合同时旧选择复活
        if (name === "contract_id" && value !== formContractId.current) {
          formContractId.current = value;
          setSelectedMeasurementIds([]);
        }
      }}
      renderFields={(values) => {
        const contractId = resolveContractId(values.contract_id);
        const available = confirmedMeasurements(contractId);
        // 合同切换后清除不属于当前合同的已选计量，禁止跨合同残留
        const availableIds = new Set(available.map((item) => item.id));
        const checkedIds = selectedMeasurementIds.filter((id) => availableIds.has(id));
        return (
          <fieldset className="space-y-1 rounded border p-2 text-sm">
            <legend className="px-1 text-muted-foreground">计量依据（本合同已确认计量）</legend>
            {available.length ? (
              available.map((item) => (
                <label key={item.id} className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    aria-label={`计量依据-${item.code}`}
                    checked={checkedIds.includes(item.id)}
                    disabled={props.saving}
                    onChange={(event) =>
                      toggleMeasurement(contractId, item.id, event.target.checked)
                    }
                  />
                  <span>
                    {item.code}｜{item.item_code}｜{item.period}｜确认金额{" "}
                    {moneyOrZero(item.confirmed_amount)}
                  </span>
                </label>
              ))
            ) : (
              <p className="text-muted-foreground">当前合同暂无已确认计量记录</p>
            )}
            {checkedIds.length === 0 ? (
              <p role="note" className="text-amber-600">
                未选择计量依据：该付款申请将不会登记计量来源，追溯面板会显示“来源未关联”。
              </p>
            ) : null}
          </fieldset>
        );
      }}
      create={(values) => {
        const contractId = resolveContractId(values.contract_id);
        const availableIds = new Set(
          confirmedMeasurements(contractId).map((item) => item.id),
        );
        const measurementIds = selectedMeasurementIds.filter((id) => availableIds.has(id));
        return props.run(
          () =>
            createSubcontractPayment(props.projectId, {
              contract_id: str(values.contract_id),
              term_name: str(values.term_name),
              amount: str(values.amount),
              apply_date: str(values.apply_date),
              applicant: str(values.applicant),
              measurement_ids: measurementIds,
              retention_deduction: str(values.retention_deduction),
              bond_deduction: str(values.bond_deduction),
              advance_deduction: str(values.advance_deduction),
              other_deduction: str(values.other_deduction),
              note: str(values.note),
            }).then((result) => {
              setSelectedMeasurementIds([]);
              return result;
            }),
          "付款申请已创建",
        );
      }}
      actions={[
        { key: "submit", label: "提交", confirmText: "确认提交付款申请？" },
        { key: "approve", label: "批准", confirmText: "确认批准付款申请？" },
        { key: "confirm_payment", label: "确认支付", confirmText: "确认该笔款项已支付？" },
        {
          key: "reject",
          label: "驳回",
          destructive: true,
          confirmText: "驳回后需重新申请，确认继续吗？",
          fields: [field("comment", "驳回原因", { required: true })],
        },
      ]}
      onAction={(action, payment, values) =>
        props.run(
          () =>
            reviewSubcontractPayment(props.projectId, payment.id, {
              action: action.key,
              comment: str(values?.comment),
              reference: action.key === "confirm_payment" ? "内部支付登记" : undefined,
              operator: "当前用户",
            }),
          `付款申请已${action.label}`,
        )
      }
    />
  );
}

/**
 * 付款申请 → 关联计量 → 合同 / 清单 / WBS / 期间 只读证据追溯。
 *
 * 仅按付款记录中已登记的来源计量精确追溯，不按合同、金额或日期推测关联；
 * 只有已确认计量标记为有效结算依据；项目或付款切换时丢弃旧请求与迟到响应。
 */
function PaymentEvidencePanel({
  projectId,
  payments,
}: {
  projectId: string;
  payments: readonly SubcontractPayment[];
}) {
  const [paymentId, setPaymentId] = useState("");
  const [evidence, setEvidence] = useState<SubcontractPaymentEvidence | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [reloadToken, setReloadToken] = useState(0);

  useEffect(() => {
    // 项目切换时重置选择与旧证据，避免串项目数据
    setPaymentId("");
    setEvidence(null);
    setError(null);
    setLoading(false);
  }, [projectId]);

  useEffect(() => {
    if (!paymentId) return;
    let cancelled = false;
    setLoading(true);
    setError(null);
    getSubcontractPaymentEvidence(projectId, paymentId)
      .then((result) => {
        if (cancelled) return;
        setEvidence(result.data);
        setLoading(false);
      })
      .catch((failure: unknown) => {
        if (cancelled) return;
        setEvidence(null);
        setError(failure);
        setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [projectId, paymentId, reloadToken]);

  const rows = evidence?.measurements ?? [];
  return (
    <section
      role="region"
      aria-label="付款计量依据追溯"
      className="space-y-3 rounded-lg border p-4"
    >
      <div>
        <h2 className="text-lg font-semibold">付款计量依据追溯</h2>
        <p className="text-sm text-muted-foreground">
          按付款申请登记的来源计量记录追溯合同、清单、WBS 任务与计量期间；本区只读，不确认结算、不执行付款。
        </p>
      </div>
      <label className="flex flex-col gap-1 text-sm">
        <span className="text-muted-foreground">选择付款申请</span>
        <select
          aria-label="选择付款申请"
          className="rounded border bg-background px-2 py-1 text-sm"
          value={paymentId}
          onChange={(event) => setPaymentId(event.target.value)}
        >
          <option value="">请选择付款申请</option>
          {payments.map((payment) => (
            <option key={payment.id} value={payment.id}>
              {payment.code}（{labelOf(payment.status)}）
            </option>
          ))}
        </select>
      </label>

      {!paymentId ? (
        <p className="text-sm text-muted-foreground">请选择付款申请查看计量依据追溯。</p>
      ) : null}

      {loading ? <p role="status">正在加载付款计量依据…</p> : null}

      {!loading && error !== null && error !== undefined ? (
        <p role="alert" className="text-destructive">
          付款计量依据加载失败：{describeApiError(error).description}{" "}
          <Button type="button" size="sm" onClick={() => setReloadToken((token) => token + 1)}>
            重试查询付款计量依据
          </Button>
        </p>
      ) : null}

      {!loading && !error && evidence ? (
        <>
          <div className="grid gap-2 text-sm sm:grid-cols-2 lg:grid-cols-4">
            <p>付款编号：{evidence.payment_code}</p>
            <p>合同：{evidence.contract_code || "—"}｜{evidence.contract_name || "—"}</p>
            <p>分包单位：{evidence.party_name || "—"}</p>
            <p>付款状态：{labelOf(evidence.status)}</p>
            <p>申请金额：{moneyOrZero(evidence.amount)}</p>
            <p>应付净额：{moneyOrZero(evidence.net_amount)}</p>
            <p>计量依据数量：{evidence.measurement_count}</p>
            <p>
              已确认计量依据：<span className={evidence.has_confirmed_basis ? "text-emerald-600" : "text-amber-600"}>
                {evidence.confirmed_basis_count}
              </span>
            </p>
          </div>
          <p className="text-sm text-muted-foreground">{evidence.traceability}</p>
          {!evidence.source_linked ? (
            <p role="note" className="rounded border border-amber-500 bg-amber-50 p-2 text-sm text-amber-950">
              来源未关联：该付款申请未登记来源计量记录，缺少关联不代表付款没有计量依据。
            </p>
          ) : null}
          {rows.length ? (
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-sm">
                <thead>
                  <tr className="border-b text-left">
                    <th className="p-2 font-medium">计量编号</th>
                    <th className="p-2 font-medium">清单</th>
                    <th className="p-2 font-medium">WBS 任务</th>
                    <th className="p-2 font-medium">期间</th>
                    <th className="p-2 font-medium">确认工程量</th>
                    <th className="p-2 font-medium">确认金额</th>
                    <th className="p-2 font-medium">状态</th>
                    <th className="p-2 font-medium">更正来源</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((row) => (
                    <tr key={row.measurement_id} className="border-b">
                      <td className="p-2 align-top">{row.measurement_code || row.measurement_id}</td>
                      <td className="p-2 align-top">
                        {row.item_code || "—"}｜{row.item_name || "—"}
                      </td>
                      <td className="p-2 align-top">{row.wbs_task_id || "—"}</td>
                      <td className="p-2 align-top">{row.period || "—"}</td>
                      <td className="p-2 align-top">
                        {row.is_confirmed_basis ? row.confirmed_quantity : "未确认"}
                      </td>
                      <td className="p-2 align-top">
                        {row.is_confirmed_basis ? moneyOrZero(row.confirmed_amount) : "未确认"}
                      </td>
                      <td className="p-2 align-top">
                        <span className={row.is_confirmed_basis ? "text-emerald-600" : "text-amber-600"}>
                          {labelOf(row.status)}
                          {row.is_confirmed_basis ? "（已确认计量依据）" : "（非已确认依据）"}
                        </span>
                        {row.resolved ? null : <span className="ml-1">｜无法核实：{row.note}</span>}
                      </td>
                      <td className="p-2 align-top">
                        {row.is_correction
                          ? `更正｜来源 ${row.correction_of_code || row.correction_of}`
                          : "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : null}
          {rows.length && evidence.confirmed_basis_count === 0 ? (
            <p role="note" className="text-sm text-amber-600">
              该付款申请关联的计量记录中尚无已确认计量，不存在可核实的已确认计量依据。
            </p>
          ) : null}
        </>
      ) : null}
    </section>
  );
}

function newConversionRequestId(): string {
  if (typeof globalThis.crypto?.randomUUID === "function") return globalThis.crypto.randomUUID();
  return `sc-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

type ConversionLoadState =
  | { phase: "idle" }
  | { phase: "loading" }
  | { phase: "ready"; summary: SubcontractCostConversionSummary; records: SubcontractCostConversionRecord[] }
  | { phase: "error"; message: string };

/**
 * 分包付款转成本（P1-INTEGRATION-041）：把已登记支付的分包付款显式转换为专业分包费成本草稿。
 *
 * 只允许 convertible 行发起转换；请求只提交 payment_id / request_id / note，金额、科目与
 * 成本日期全部由后端按来源记录计算。转换前二次确认并说明「生成草稿、不代表银行到账、
 * 不会自动确认」；转换中禁用重复操作；失败重试复用同一 request_id；
 * 项目切换时清空预览、转换记录与进行中的确认状态，迟到响应被丢弃。
 */
function PaymentCostConversionSection({ projectId }: { projectId: string }) {
  const [state, setState] = useState<ConversionLoadState>({ phase: "idle" });
  const [reloadToken, setReloadToken] = useState(0);
  const [pending, setPending] = useState<string | null>(null);
  const [confirming, setConfirming] = useState<{
    row: SubcontractCostPreviewRow;
    requestId: string;
  } | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    // 项目切换：清空确认弹窗与操作状态；预览与转换记录由下方取数 effect 按新项目重载
    setPending(null);
    setConfirming(null);
    setActionError(null);
    setNotice(null);
  }, [projectId]);

  useEffect(() => {
    if (!projectId) return;
    let cancelled = false;
    setState({ phase: "loading" });
    Promise.all([
      listSubcontractCostPreview(projectId),
      listSubcontractCostConversions(projectId),
    ])
      .then(([preview, conversions]) => {
        if (cancelled) return;
        setState({
          phase: "ready",
          summary: preview.data,
          records: conversions.data,
        });
      })
      .catch((cause: unknown) => {
        if (cancelled) return;
        setState({ phase: "error", message: describeApiError(cause).description });
      });
    return () => {
      cancelled = true;
    };
  }, [projectId, reloadToken]);

  function requestConversion(row: SubcontractCostPreviewRow) {
    if (pending !== null || !row.convertible) return;
    setActionError(null);
    setNotice(null);
    setConfirming({ row, requestId: newConversionRequestId() });
  }

  async function submit(request: { row: SubcontractCostPreviewRow; requestId: string }) {
    if (!projectId || pending !== null) return;
    setPending(request.requestId);
    setActionError(null);
    setNotice(null);
    try {
      const response = await convertSubcontractPaymentToCost(projectId, {
        payment_id: request.row.payment_id,
        request_id: request.requestId,
      });
      const { record, idempotent_replay: replay } = response;
      setNotice(
        replay
          ? `请求 ${request.requestId} 已转换，返回既有结果（成本草稿 ${record.expense_code}，金额 ${moneyOrZero(record.net_amount)}），未重复生成。`
          : `已将分包付款 ${record.payment_code} 转换为专业分包费成本草稿 ${record.expense_code}（金额 ${moneyOrZero(record.net_amount)}，科目 ${record.subject_name}，成本日期 ${record.spent_on}）。草稿不代表银行到账，需在成本模块确认后才计入已确认实际支出。`,
      );
      setConfirming(null);
      setReloadToken((token) => token + 1);
    } catch (cause) {
      // 保留同一 requestId 并保持确认弹窗打开，用户重试不会生成新的操作身份
      setActionError(describeApiError(cause).description);
      setNotice(null);
    } finally {
      setPending(null);
    }
  }

  const summary = state.phase === "ready" ? state.summary : null;
  const records = state.phase === "ready" ? state.records : [];
  const rows = summary?.rows ?? [];
  const loading = state.phase === "loading";

  return (
    <section role="region" aria-label="分包付款转成本" className="space-y-3 rounded-lg border p-4">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="text-lg font-semibold">分包付款转成本</h2>
        <Button type="button" size="sm" variant="outline" onClick={() => setReloadToken((token) => token + 1)}>
          刷新转换预览
        </Button>
      </div>
      <p className="text-sm text-muted-foreground">
        只有已登记支付（paid）的付款可以转换；成本金额取付款登记支付净额，成本日期取登记支付日期；
        科目固定为项目现有启用的专业分包费科目；生成的是成本支出草稿，需在成本模块显式确认。
        分包模块的 paid 只是系统内部登记状态，不代表银行实际到账。
      </p>

      {loading ? <p role="status">正在加载分包付款转换预览…</p> : null}

      {state.phase === "error" ? (
        <p role="alert" className="text-destructive">
          转换预览加载失败：{state.message}{" "}
          <Button type="button" size="sm" onClick={() => setReloadToken((token) => token + 1)}>
            重试查询转换预览
          </Button>
        </p>
      ) : null}

      {summary ? (
        <>
          <div className="grid gap-2 text-sm sm:grid-cols-2 lg:grid-cols-5">
            <p>可转换付款：{summary.convertible_count} 条</p>
            <p>已转换付款：{summary.converted_count} 条</p>
            <p className={summary.source_changed_count ? "text-destructive" : undefined}>
              来源已变更：{summary.source_changed_count} 条
            </p>
            <p>不可转换付款：{summary.not_convertible_count} 条</p>
            <p>可转换金额：{moneyOrZero(summary.convertible_amount)}</p>
          </div>
          {summary.subcontract_subject_id ? (
            <p className="text-sm text-muted-foreground">
              目标科目：{summary.subcontract_subject_code}｜{summary.subcontract_subject_name}；
              {summary.amount_rule}；{summary.date_rule}
            </p>
          ) : (
            <p role="alert" className="rounded border border-destructive p-2 text-sm text-destructive">
              已阻断：{summary.subcontract_subject_missing_reason}
            </p>
          )}
          <p className="text-xs text-muted-foreground">{summary.boundary}</p>
        </>
      ) : null}

      {actionError !== null ? (
        <p role="alert" className="text-destructive">
          转换失败：{actionError}
          {confirming ? "（确认弹窗仍打开，重试将使用同一请求编号）" : ""}
        </p>
      ) : null}
      {notice !== null ? <p role="status">{notice}</p> : null}

      {summary && rows.length === 0 ? (
        <p className="text-sm text-muted-foreground">
          当前项目暂无可转换的分包付款；请先在付款台账中完成审批并登记支付。
        </p>
      ) : null}

      {rows.length ? (
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-sm">
            <thead>
              <tr className="border-b text-left">
                <th className="p-2 font-medium">付款编号</th>
                <th className="p-2 font-medium">合同 / 分包单位</th>
                <th className="p-2 font-medium">登记支付净额</th>
                <th className="p-2 font-medium">登记支付日期</th>
                <th className="p-2 font-medium">转换状态</th>
                <th className="p-2 font-medium">成本草稿</th>
                <th className="p-2 font-medium">操作</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.payment_id} className="border-b">
                  <td className="p-2 align-top">{row.payment_code}</td>
                  <td className="p-2 align-top">
                    {row.contract_code || "—"}｜{row.contract_name || "—"}
                    <span className="block text-muted-foreground">{row.party_name || "—"}</span>
                  </td>
                  <td className="p-2 align-top">{moneyOrZero(row.net_amount)}</td>
                  <td className="p-2 align-top">{row.paid_at ? row.paid_at.slice(0, 10) : "—"}</td>
                  <td className="p-2 align-top">
                    {row.status_label}
                    {row.reason ? (
                      <span className="block text-xs text-muted-foreground">{row.reason}</span>
                    ) : null}
                  </td>
                  <td className="p-2 align-top">{row.expense_code ?? "—"}</td>
                  <td className="p-2 align-top">
                    {row.status === "convertible" ? (
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        aria-label={`转为成本草稿-${row.payment_id}`}
                        disabled={pending !== null}
                        onClick={() => requestConversion(row)}
                      >
                        {pending !== null && confirming?.row.payment_id === row.payment_id
                          ? "转换中…"
                          : "转为成本草稿"}
                      </Button>
                    ) : (
                      "—"
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}

      {records.length ? (
        <div className="space-y-1">
          <h3 className="text-sm font-semibold">转换记录</h3>
          <ul className="space-y-1 text-sm">
            {records.map((record) => (
              <li key={record.id} className="rounded border p-2">
                付款 {record.payment_code} → 成本草稿 {record.expense_code}（{moneyOrZero(record.net_amount)}，
                {record.spent_on}，科目 {record.subject_name}，成本状态 {labelOf(record.expense_status)}）
                {record.source_changed ? (
                  <span role="note" className="ml-2 text-destructive">
                    来源已变更：付款在转换后被修改或撤销，成本草稿不会被自动改写，请通过成本更正流程处理差异。
                  </span>
                ) : null}
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      <ConfirmDialog
        open={confirming !== null}
        title="确认将分包付款转换为专业分包费成本草稿"
        description={
          confirming
            ? `来源付款 ${confirming.row.payment_code}（${confirming.row.party_name || "分包单位"}），登记支付净额 ${moneyOrZero(confirming.row.net_amount)} 元，目标科目 ${confirming.row.subject_name ?? "专业分包费"}，成本日期 ${confirming.row.spent_on ?? "—"}。生成结果为成本支出草稿（draft），不代表银行到账，也不会自动确认成本，需在成本模块显式确认。`
            : undefined
        }
        confirmText="生成成本草稿"
        isConfirming={pending !== null}
        onCancel={() => {
          if (pending !== null) return;
          setConfirming(null);
        }}
        onConfirm={() => {
          if (confirming) void submit(confirming);
        }}
      />
    </section>
  );
}

export function SubcontractWarningSection(props: DataSectionProps) {
  const warningColumns: ResourceColumn<(typeof props.data.warnings)[number]>[] = [
    { key: "type", header: "类型" },
    { key: "level", header: "级别", render: (record) => WARNING_LEVEL_LABELS[record.level] ?? record.level },
    { key: "message", header: "预警内容" },
    { key: "party_code", header: "分包单位编码" },
    { key: "contract_code", header: "合同编码" },
  ];
  const issueContract = contractControl(props.data);
  const issueFields: FieldConfig[] = [
    field("issue_kind", "问题类型", {
      type: "select",
      required: true,
      options: Object.entries(ISSUE_KIND_LABELS).map(([value, label]) => ({ value, label })),
      defaultValue: "quality",
    }),
    field("issue_id", "问题 ID", { required: true }),
    field("description", "关联说明"),
  ];
  const issueColumns: ResourceColumn<(typeof props.data.issueLinks)[number]>[] = [
    { key: "code", header: "编号" },
    { key: "issue_kind", header: "类型", render: (record) => ISSUE_KIND_LABELS[record.issue_kind] ?? record.issue_kind },
    { key: "issue_code", header: "问题编码" },
    { key: "issue_title", header: "问题标题" },
    { key: "issue_status", header: "问题状态", render: (record) => labelOf(record.issue_status) },
    { key: "issue_severity", header: "严重程度", render: (record) => WARNING_LEVEL_LABELS[record.issue_severity] ?? record.issue_severity },
    { key: "description", header: "说明" },
  ];
  const laborContract = contractControl(props.data);
  const laborFields: FieldConfig[] = [
    field("labor_team_id", "劳务班组 ID"),
    field("labor_person_id", "劳务人员 ID"),
    field("description", "关联说明"),
  ];
  const laborColumns: ResourceColumn<(typeof props.data.laborLinks)[number]>[] = [
    { key: "code", header: "编号" },
    { key: "labor_team_name", header: "劳务班组" },
    { key: "labor_person_name", header: "劳务人员" },
    { key: "description", header: "说明" },
    { key: "created_at", header: "关联时间" },
  ];
  return (
    <section role="region" aria-label="履约预警与问题关联" className="space-y-4">
      <h2 className="text-lg font-semibold">履约预警与问题关联</h2>
      <ResourceSection
        title="履约预警"
        description="合同金额、证照有效期、工程量、付款与评价异常会集中形成预警。"
        records={props.data.warnings}
        columns={warningColumns}
        loading={props.loading}
        saving={props.saving}
        error={props.error}
        onRetry={props.onRetry}
      />
      <ResourceSection
        title="质量问题关联"
        records={props.data.issueLinks}
        columns={issueColumns}
        fields={[...issueContract.fields, ...issueFields]}
        fixed={issueContract.fixed}
        loading={props.loading}
        saving={props.saving}
        error={props.error}
        onRetry={props.onRetry}
        createLabel="新增问题关联"
        create={(values) =>
          props.run(
            () =>
              createSubcontractIssueLink(props.projectId, {
                contract_id: str(values.contract_id),
                issue_kind: str(values.issue_kind),
                issue_id: str(values.issue_id),
                description: str(values.description),
              }),
            "问题关联已创建",
          )
        }
      />
      <ResourceSection
        title="劳务关联"
        records={props.data.laborLinks}
        columns={laborColumns}
        fields={[...laborContract.fields, ...laborFields]}
        fixed={laborContract.fixed}
        loading={props.loading}
        saving={props.saving}
        error={props.error}
        onRetry={props.onRetry}
        createLabel="新增劳务关联"
        create={(values) =>
          props.run(
            () =>
              createSubcontractLaborLink(props.projectId, {
                contract_id: str(values.contract_id),
                labor_team_id: str(values.labor_team_id),
                labor_person_id: str(values.labor_person_id),
                description: str(values.description),
              }),
            "劳务关联已创建",
          )
        }
      />
    </section>
  );
}

const evaluationFields: FieldConfig[] = [
  field("contract_id", "合同", { type: "select", required: true }),
  field("period", "评价期间", { type: "month", required: true, defaultValue: today().slice(0, 7) }),
  field("quality_score", "质量得分", { type: "number", required: true }),
  field("schedule_score", "进度得分", { type: "number", required: true }),
  field("safety_score", "安全得分", { type: "number", required: true }),
  field("management_score", "管理得分", { type: "number", required: true }),
  field("comment", "评价意见"),
  field("evaluator", "评价人"),
];

function ArchiveTimeline({ archive }: { archive: SubcontractArchive }) {
  const counts = [
    { label: "合同", value: archive.contracts.length },
    { label: "证照", value: archive.certificates.length },
    { label: "计量", value: archive.measurements.length },
    { label: "付款", value: archive.payments.length },
    { label: "评价", value: archive.evaluations.length },
  ];
  return (
    <div className="space-y-3 rounded-lg border p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-medium">{archive.party.name}履约档案</h3>
        <span className="text-sm text-muted-foreground">
          {`平均分 ${archive.performance.average_evaluation_score || "0.00"} · 预警 ${archive.performance.warning_count}`}
        </span>
      </div>
      <div className="grid gap-2 sm:grid-cols-3 lg:grid-cols-5">
        {counts.map((item) => (
          <div key={item.label} className="rounded border p-2 text-sm">
            <span className="text-muted-foreground">{item.label}</span>
            <span className="ml-2 font-medium">{item.value}</span>
          </div>
        ))}
      </div>
      <h4 className="text-sm font-medium">档案时间线</h4>
      {archive.events.length === 0 ? (
        <p className="text-sm text-muted-foreground">暂无档案事件</p>
      ) : (
        <ol className="space-y-1 text-sm">
          {archive.events.map((event) => (
            <li key={event.id} className="flex flex-wrap justify-between gap-2 rounded border px-2 py-1">
              <span>{`${labelOf(event.action)} → ${labelOf(event.to_status)}`}</span>
              <span className="text-muted-foreground">{event.created_at}</span>
              {event.note ? <span className="w-full text-muted-foreground">{event.note}</span> : null}
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}

/**
 * 履约记录证据详情：选择一条履约记录，展示其显式关联的来源施工日志摘要并支持跳转。
 * 记录来源为当前项目 relations 列表，切换项目即重新加载，不残留其它项目记录。
 */
function RelationEvidencePanel({
  projectId,
  relations,
  focusId,
  loading,
  error,
}: {
  projectId: string;
  relations: readonly SubcontractRelation[];
  focusId: string;
  loading: boolean;
  error: unknown;
}) {
  const [selectedId, setSelectedId] = useState(focusId);

  useEffect(() => {
    // 深链优先定位指定记录；未指定时默认展示当前项目第一条履约记录，避免空白面板。
    setSelectedId(focusId || relations[0]?.id || "");
  }, [focusId, projectId, relations]);

  if (loading) return <p role="status">正在加载履约记录…</p>;
  if (error !== null && error !== undefined) {
    return (
      <p role="alert" className="text-destructive">
        履约记录加载失败：{describeApiError(error).description}
      </p>
    );
  }
  if (relations.length === 0) {
    return <p className="text-sm text-muted-foreground">暂无履约记录，请先在「进退场与履约范围」新增履约范围。</p>;
  }
  const current = relations.find((item) => item.id === selectedId) ?? null;
  const contractCode = (contractId: string) =>
    relations.find((item) => item.contract_id === contractId)?.code ?? contractId;
  return (
    <div className="space-y-3">
      <label className="flex flex-wrap items-center gap-2 text-sm">
        选择履约记录
        <select
          aria-label="选择履约记录"
          className="rounded border bg-background px-2 py-1 text-sm"
          value={current?.id ?? ""}
          onChange={(event) => setSelectedId(event.target.value)}
        >
          <option value="">请选择履约记录</option>
          {relations.map((item) => (
            <option key={item.id} value={item.id}>
              {`${item.code}（合同 ${contractCode(item.contract_id)}）`}
            </option>
          ))}
        </select>
      </label>
      {focusId && !relations.some((item) => item.id === focusId) ? (
        <p role="alert" className="text-sm text-destructive">
          未在当前项目找到指定的履约记录（{focusId}）。
        </p>
      ) : null}
      {current ? (
        <>
          <dl className="grid gap-1 text-sm sm:grid-cols-2">
            <div className="flex justify-between gap-2 rounded border px-2 py-1">
              <dt className="text-muted-foreground">履约记录编号</dt>
              <dd className="font-mono">{current.code}</dd>
            </div>
            <div className="flex justify-between gap-2 rounded border px-2 py-1">
              <dt className="text-muted-foreground">WBS 任务</dt>
              <dd>{current.wbs_task_name || "—"}</dd>
            </div>
            <div className="flex justify-between gap-2 rounded border px-2 py-1">
              <dt className="text-muted-foreground">进度任务</dt>
              <dd>{current.schedule_task_name || "—"}</dd>
            </div>
            <div className="flex justify-between gap-2 rounded border px-2 py-1">
              <dt className="text-muted-foreground">履约范围说明</dt>
              <dd>{current.description || "—"}</dd>
            </div>
          </dl>
          <SourceSiteLogCard relation={current} projectId={projectId} />
        </>
      ) : (
        <p className="text-sm text-muted-foreground">请选择履约记录查看来源施工日志。</p>
      )}
    </div>
  );
}

export function SubcontractEvaluationArchiveSection(props: DataSectionProps) {
  const fields = evaluationFields.map((item) => {
    if (item.name === "contract_id") {
      return { ...item, options: optionsOf(props.data.contracts), defaultValue: props.data.contracts[0]?.id ?? "" };
    }
    return item;
  });
  const [selectedParty, setSelectedParty] = useState("");
  const [archive, setArchive] = useState<SubcontractArchive | null>(props.data.archive);
  const [archiveLoading, setArchiveLoading] = useState(false);
  const [archiveError, setArchiveError] = useState<unknown>(null);
  const archivePartyId = selectedParty || props.data.parties[0]?.id || "";

  useEffect(() => {
    if (!archivePartyId) {
      setArchive(null);
      setArchiveError(null);
      return;
    }
    let current = true;
    setArchiveLoading(true);
    setArchiveError(null);
    getSubcontractArchive(props.projectId, archivePartyId)
      .then((result) => {
        if (current) setArchive(result.data);
      })
      .catch((cause: unknown) => {
        if (current) setArchiveError(cause);
      })
      .finally(() => {
        if (current) setArchiveLoading(false);
      });
    return () => {
      current = false;
    };
  }, [archivePartyId, props.projectId, props.data.archive]);

  const columns: ResourceColumn<(typeof props.data.evaluations)[number]>[] = [
    { key: "code", header: "编号" },
    {
      key: "contract_id",
      header: "合同",
      render: (record) =>
        props.data.contracts.find((item) => item.id === record.contract_id)?.name ?? record.contract_id,
    },
    { key: "period", header: "评价期间" },
    { key: "quality_score", header: "质量" },
    { key: "schedule_score", header: "进度" },
    { key: "safety_score", header: "安全" },
    { key: "management_score", header: "管理" },
    { key: "overall_score", header: "综合得分" },
    { key: "evaluator", header: "评价人" },
    { key: "status", header: "状态", render: (record) => labelOf(record.status) },
  ];
  return (
    <section role="region" aria-label="履约评价与档案" className="space-y-4">
      <h2 className="text-lg font-semibold">履约评价与档案</h2>
      <ResourceSection
        title="履约评价"
        description="按期间对分包单位打分，定稿后计入履约档案。"
        records={props.data.evaluations}
        columns={columns}
        fields={fields}
        loading={props.loading}
        saving={props.saving}
        error={props.error}
        onRetry={props.onRetry}
        createLabel="新增履约评价"
        create={(values) =>
          props.run(
            () =>
              createSubcontractEvaluation(props.projectId, {
                contract_id: str(values.contract_id),
                period: str(values.period),
                quality_score: num(values.quality_score),
                schedule_score: num(values.schedule_score),
                safety_score: num(values.safety_score),
                management_score: num(values.management_score),
                comment: str(values.comment),
                evaluator: str(values.evaluator),
              }),
            "履约评价已创建",
          )
        }
        actions={[
          { key: "submit", label: "提交", confirmText: "确认提交履约评价？" },
          { key: "finalize", label: "定稿", confirmText: "定稿后评价计入履约档案，确认继续吗？" },
        ]}
        onAction={(action, evaluation) =>
          props.run(
            () =>
              actionSubcontractEvaluation(props.projectId, evaluation.id, {
                action: action.key,
                operator: "当前用户",
                comment: `${action.label}履约评价`,
              }),
            `履约评价已${action.label}`,
          )
        }
      />
      <div className="space-y-2 rounded-lg border p-4">
        <h3 className="font-semibold">履约记录证据</h3>
        <RelationEvidencePanel
          projectId={props.projectId}
          relations={props.data.relations}
          focusId={props.focusRelationId ?? ""}
          loading={Boolean(props.loading)}
          error={props.error}
        />
      </div>
      <div className="space-y-2 rounded-lg border p-4">
        <label className="flex flex-wrap items-center gap-2 text-sm">
          选择档案单位
          <select
            aria-label="选择档案单位"
            className="rounded border bg-background px-2 py-1 text-sm"
            value={archivePartyId}
            disabled={props.data.parties.length === 0}
            onChange={(event) => setSelectedParty(event.target.value)}
          >
            {props.data.parties.length === 0 ? <option value="">暂无分包单位</option> : null}
            {optionsOf(props.data.parties).map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </label>
        {archiveLoading ? <p role="status">正在加载履约档案…</p> : null}
        {archiveError !== null ? (
          <p role="alert" className="text-destructive">
            履约档案加载失败：{describeApiError(archiveError).description}
          </p>
        ) : null}
        {!archiveLoading && archiveError === null && archive ? <ArchiveTimeline archive={archive} /> : null}
        {!archiveLoading && archiveError === null && !archive ? (
          <p className="text-sm text-muted-foreground">暂无履约档案，请先创建分包单位。</p>
        ) : null}
      </div>
    </section>
  );
}
