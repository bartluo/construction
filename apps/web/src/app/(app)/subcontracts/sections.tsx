"use client";

import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  actionSubcontractEntry,
  actionSubcontractEvaluation,
  actionSubcontractExit,
  activateSubcontractContract,
  archiveSubcontractContract,
  correctSubcontractMeasurement,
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
  reviewSubcontractChange,
  reviewSubcontractMeasurement,
  reviewSubcontractPayment,
  verifySubcontractCertificate,
} from "@/lib/api-client";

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

function SummaryRows({ values }: { values: Record<string, number | string> | undefined }) {
  const rows = Object.entries(values ?? {});
  if (!rows.length) return <p className="text-sm text-muted-foreground">暂无统计数据</p>;
  return (
    <dl className="grid gap-1 text-sm sm:grid-cols-2">
      {rows.map(([key, value]) => (
        <div key={key} className="flex justify-between gap-2 rounded border px-2 py-1">
          <dt className="text-muted-foreground">{labelOf(key)}</dt>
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
                  <span className="font-medium">{warning.title}</span>
                  <span className="ml-2 text-muted-foreground">{labelOf(warning.level)}</span>
                  <p className="text-muted-foreground">{warning.message}</p>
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
  field("contact", "联系人"),
  field("phone", "联系电话"),
  field("qualification_level", "资质等级"),
  field("qualification_expiry", "资质有效期", { type: "date" }),
  field("address", "地址"),
  field("note", "备注"),
];

export function SubcontractPartySection(props: DataSectionProps) {
  const columns: ResourceColumn<(typeof props.data.parties)[number]>[] = [
    { key: "code", header: "编码" },
    { key: "name", header: "单位名称" },
    { key: "credit_code", header: "信用代码" },
    { key: "legal_representative", header: "法定代表人" },
    { key: "contact", header: "联系人" },
    { key: "phone", header: "电话" },
    { key: "qualification_level", header: "资质等级" },
    { key: "qualification_expiry", header: "资质有效期" },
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
              legal_representative: str(values.legal_representative),
              contact: str(values.contact),
              phone: str(values.phone),
              qualification_level: str(values.qualification_level),
              qualification_expiry: str(values.qualification_expiry),
              address: str(values.address),
              note: str(values.note),
            }),
          "单位档案已创建",
        )
      }
      actions={[
        {
          key: "disable",
          label: "停用",
          destructive: true,
          confirmText: "停用后该单位不能再用于新合同，确认继续吗？",
          disabled: (record) => record.status === "disabled" || record.status === "inactive",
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
  field("issued_at", "发证日期", { type: "date", required: true }),
  field("expires_at", "有效期至", { type: "date", required: true }),
  field("scope", "业务范围"),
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
    { key: "issued_at", header: "发证日期" },
    { key: "expires_at", header: "有效期至" },
    { key: "scope", header: "范围" },
    { key: "status", header: "状态", render: (record) => labelOf(record.status) },
    { key: "verify_result", header: "核验结果", render: (record) => labelOf(record.verify_result) },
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
              issued_at: str(values.issued_at),
              expires_at: str(values.expires_at),
              scope: str(values.scope),
              note: str(values.note),
            }),
          "资质证照已登记",
        )
      }
      actions={[
        {
          key: "verify",
          label: "核验通过",
          confirmText: "登记为已核验状态，确认继续吗？",
          disabled: (record) => record.verify_result === "verified",
        },
      ]}
      onAction={(_, certificate) =>
        props.run(
          () =>
            verifySubcontractCertificate(props.projectId, certificate.id, {
              result: "verified",
              verifier: "当前用户",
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
  field("scope", "承包范围"),
  field("pricing_method", "计价方式", {
    type: "select",
    options: Object.entries(PRICING_METHOD_LABELS).map(([value, label]) => ({ value, label })),
    defaultValue: "unit_price",
  }),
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
    { key: "status", header: "状态", render: (record) => labelOf(record.status) },
    {
      key: "totals",
      header: "已确认 / 已付 / 应付",
      render: () => {
        const totals = props.data.contractTotals;
        return totals
          ? `${moneyOrZero(totals.confirmed_amount_ex_tax)} / ${moneyOrZero(totals.paid_amount)} / ${moneyOrZero(totals.payable_amount)}`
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
              scope: str(values.scope),
              pricing_method: str(values.pricing_method),
              tax_rate: str(values.tax_rate),
              amount_ex_tax: str(values.amount_ex_tax),
              planned_start: str(values.planned_start),
              planned_end: str(values.planned_end),
              note: str(values.note),
            }),
          "分包合同已创建",
        )
      }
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
  field("specification", "规格型号"),
  field("unit", "单位", { required: true }),
  field("quantity", "清单数量", { type: "number", required: true }),
  field("unit_price", "综合单价", { type: "number", required: true }),
  field("tax_rate", "税率"),
  field("note", "备注"),
];

export function SubcontractItemSection(props: DataSectionProps) {
  const contract = contractControl(props.data);
  const columns: ResourceColumn<(typeof props.data.items)[number]>[] = [
    { key: "code", header: "编码" },
    { key: "name", header: "清单名称" },
    { key: "specification", header: "规格" },
    { key: "unit", header: "单位" },
    { key: "quantity", header: "清单量" },
    { key: "unit_price", header: "单价", render: (record) => moneyOrZero(record.unit_price) },
    { key: "amount_ex_tax", header: "不含税金额", render: (record) => moneyOrZero(record.amount_ex_tax) },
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
              specification: str(values.specification),
              unit: str(values.unit),
              quantity: str(values.quantity),
              unit_price: str(values.unit_price),
              tax_rate: str(values.tax_rate),
              note: str(values.note),
            }),
          "清单条目已创建",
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
  field("title", "变更标题", { required: true }),
  field("reason", "变更原因"),
  field("amount_delta_ex_tax", "不含税金额增减", { type: "number", required: true }),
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
    { key: "title", header: "标题" },
    { key: "reason", header: "原因" },
    { key: "amount_delta_ex_tax", header: "金额增减", render: (record) => moneyOrZero(record.amount_delta_ex_tax) },
    { key: "new_amount_ex_tax", header: "变更后金额", render: (record) => moneyOrZero(record.new_amount_ex_tax) },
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
              title: str(values.title),
              reason: str(values.reason),
              amount_delta_ex_tax: str(values.amount_delta_ex_tax),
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
              reviewer: "当前用户",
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
  field("person_count", "进场人数", { type: "number" }),
  field("entry_date", "进场日期", { type: "date", required: true, defaultValue: today() }),
  field("work_area", "作业区域"),
  field("scope", "履约范围"),
  field("note", "备注"),
];

const exitFields: FieldConfig[] = [
  field("person_count", "退场人数", { type: "number" }),
  field("exit_date", "退场日期", { type: "date", required: true, defaultValue: today() }),
  field("work_area", "作业区域"),
  field("reason", "退场原因"),
  field("note", "备注"),
];

const relationFields: FieldConfig[] = [
  field("wbs_task_id", "WBS 任务 ID"),
  field("schedule_plan_id", "进度计划 ID"),
  field("schedule_task_id", "进度任务 ID"),
  field("planned_percent", "计划完成率", { type: "number" }),
  field("description", "履约范围说明"),
];

export function SubcontractEntryExitSection(props: DataSectionProps) {
  const commonFields = partyAndContractFields(props.data);
  const relationContract = contractControl(props.data);
  const entryColumns: ResourceColumn<(typeof props.data.entries)[number]>[] = [
    { key: "code", header: "编号" },
    { key: "party_id", header: "分包单位 ID" },
    { key: "contract_id", header: "合同 ID" },
    { key: "person_count", header: "人数" },
    { key: "entry_date", header: "进场日期" },
    { key: "work_area", header: "作业区域" },
    { key: "scope", header: "履约范围" },
    { key: "status", header: "状态", render: (record) => labelOf(record.status) },
  ];
  const exitColumns: ResourceColumn<(typeof props.data.exits)[number]>[] = [
    { key: "code", header: "编号" },
    { key: "party_id", header: "分包单位 ID" },
    { key: "contract_id", header: "合同 ID" },
    { key: "person_count", header: "人数" },
    { key: "exit_date", header: "退场日期" },
    { key: "work_area", header: "作业区域" },
    { key: "reason", header: "原因" },
    { key: "status", header: "状态", render: (record) => labelOf(record.status) },
  ];
  const relationColumns: ResourceColumn<(typeof props.data.relations)[number]>[] = [
    { key: "code", header: "编号" },
    { key: "wbs_task_name", header: "WBS 任务" },
    { key: "schedule_plan_name", header: "进度计划" },
    { key: "schedule_task_name", header: "进度任务" },
    { key: "planned_percent", header: "计划完成率" },
    { key: "actual_percent", header: "实际完成率" },
    { key: "description", header: "履约范围" },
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
                person_count: num(values.person_count),
                entry_date: str(values.entry_date),
                work_area: str(values.work_area),
                scope: str(values.scope),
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
        fields={[...commonFields, ...exitFields]}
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
                contract_id: str(values.contract_id),
                person_count: num(values.person_count),
                exit_date: str(values.exit_date),
                work_area: str(values.work_area),
                reason: str(values.reason),
                note: str(values.note),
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
        description="关联 WBS、进度计划与进度任务，跟踪计划与实际履约范围。"
        records={props.data.relations}
        columns={relationColumns}
        fields={[...relationContract.fields, ...relationFields]}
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
                planned_percent: num(values.planned_percent),
                description: str(values.description),
              }),
            "履约范围关联已创建",
          )
        }
      />
    </section>
  );
}

const measurementFields: FieldConfig[] = [
  field("period", "申报月份", { type: "month", required: true, defaultValue: today().slice(0, 7) }),
  field("item_id", "清单条目", { type: "select", required: true }),
  field("declared_quantity", "申报工程量", { type: "number", required: true }),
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
    { key: "item_id", header: "清单条目 ID" },
    { key: "declared_quantity", header: "申报量" },
    { key: "reviewed_quantity", header: "审核量" },
    { key: "confirmed_quantity", header: "确认量" },
    { key: "declared_amount_ex_tax", header: "申报金额", render: (record) => moneyOrZero(record.declared_amount_ex_tax) },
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
    { key: "declared_quantity", header: "申报量" },
    { key: "reviewed_quantity", header: "审核量" },
    {
      key: "confirmed_quantity",
      header: "已确认量",
      render: (record) => record.confirmed_quantity || "0",
    },
    {
      key: "confirmed_amount_ex_tax",
      header: "已确认金额（不含税）",
      render: (record) => moneyOrZero(record.confirmed_amount_ex_tax),
    },
    {
      key: "confirmed_amount_incl_tax",
      header: "已确认金额（含税）",
      render: (record) => moneyOrZero(record.confirmed_amount_incl_tax),
    },
    { key: "status", header: "状态", render: (record) => labelOf(record.status) },
    { key: "review_note", header: "审核意见" },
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
              reviewer: "当前用户",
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
      fields={[...contract.fields, ...paymentFields]}
      fixed={contract.fixed}
      loading={props.loading}
      saving={props.saving}
      error={props.error}
      onRetry={props.onRetry}
      createLabel="新增付款申请"
      create={(values) =>
        props.run(
          () =>
            createSubcontractPayment(props.projectId, {
              contract_id: str(values.contract_id),
              term_name: str(values.term_name),
              amount: str(values.amount),
              apply_date: str(values.apply_date),
              applicant: str(values.applicant),
              retention_deduction: str(values.retention_deduction),
              bond_deduction: str(values.bond_deduction),
              advance_deduction: str(values.advance_deduction),
              other_deduction: str(values.other_deduction),
              note: str(values.note),
            }),
          "付款申请已创建",
        )
      }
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

export function SubcontractWarningSection(props: DataSectionProps) {
  const warningColumns: ResourceColumn<(typeof props.data.warnings)[number]>[] = [
    { key: "kind", header: "类型" },
    { key: "level", header: "级别", render: (record) => WARNING_LEVEL_LABELS[record.level] ?? record.level },
    { key: "title", header: "标题" },
    { key: "message", header: "说明" },
    { key: "due_date", header: "处理期限" },
    { key: "created_at", header: "产生时间" },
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
  field("party_id", "分包单位", { type: "select", required: true }),
  field("contract_id", "合同", { type: "select", required: true }),
  field("period", "评价期间", { type: "month", required: true, defaultValue: today().slice(0, 7) }),
  field("quality_score", "质量得分", { type: "number", required: true }),
  field("schedule_score", "进度得分", { type: "number", required: true }),
  field("safety_score", "安全得分", { type: "number", required: true }),
  field("cooperation_score", "配合得分", { type: "number", required: true }),
  field("comment", "评价意见"),
  field("improvement", "改进要求"),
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
          {`平均分 ${archive.performance.average_score || "0.00"} · 预警 ${archive.performance.warning_count}`}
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

export function SubcontractEvaluationArchiveSection(props: DataSectionProps) {
  const fields = evaluationFields.map((item) => {
    if (item.name === "party_id") {
      return { ...item, options: optionsOf(props.data.parties), defaultValue: props.data.parties[0]?.id ?? "" };
    }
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
      key: "party_id",
      header: "分包单位",
      render: (record) =>
        props.data.parties.find((party) => party.id === record.party_id)?.name ?? record.party_id,
    },
    { key: "period", header: "评价期间" },
    { key: "quality_score", header: "质量" },
    { key: "schedule_score", header: "进度" },
    { key: "safety_score", header: "安全" },
    { key: "cooperation_score", header: "配合" },
    { key: "total_score", header: "总分" },
    { key: "level", header: "等级" },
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
                party_id: str(values.party_id),
                contract_id: str(values.contract_id),
                period: str(values.period),
                quality_score: num(values.quality_score),
                schedule_score: num(values.schedule_score),
                safety_score: num(values.safety_score),
                cooperation_score: num(values.cooperation_score),
                comment: str(values.comment),
                improvement: str(values.improvement),
              }),
            "履约评价已创建",
          )
        }
        actions={[
          { key: "submit", label: "提交", confirmText: "确认提交履约评价？" },
          { key: "approve", label: "批准", confirmText: "确认批准履约评价？" },
          {
            key: "archive",
            label: "归档",
            destructive: true,
            confirmText: "归档后评价不再修改，确认继续吗？",
          },
        ]}
        onAction={(action, evaluation) =>
          props.run(
            () =>
              actionSubcontractEvaluation(props.projectId, evaluation.id, {
                action: action.key,
                reviewer: "当前用户",
                comment: `${action.label}履约评价`,
              }),
            `履约评价已${action.label}`,
          )
        }
      />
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
