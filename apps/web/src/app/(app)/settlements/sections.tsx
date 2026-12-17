/** 工程计量、结算与支付申请前端分区：所有金额直接展示后端字符串；支付登记仅作内部台账录入，不触发转账。 */

"use client";

import type { ComponentType, ReactNode } from "react";

import { StatusBadge, type StatusTone } from "@/components/ui/status-badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  createAdvance,
  createInvoice,
  createMeasurement,
  createMeasurementItem,
  createPayment,
  createRelease,
  createRetention,
  createSettlement,
  deleteInvoice,
  deleteMeasurement,
  deleteMeasurementItem,
  deletePayment,
  deleteSettlement,
  measurementAction,
  paymentAction,
  releaseAction,
  settlementAction,
  updateAdvance,
  updateMeasurement,
  updateMeasurementItem,
  updatePayment,
  updateSettlement,
  verifyInvoice,
  type Advance,
  type Invoice,
  type Measurement,
  type MeasurementItem,
  type PaymentApplication,
  type ReleaseInput,
  type RetentionPolicy,
  type RetentionRelease,
  type Settlement,
  type SettlementStatistics,
  type SettlementWarning,
  type StatusEvent,
} from "@/lib/settlement-api";

import {
  ResourceSection,
  type FieldConfig,
  type ResourceAction,
  type ResourceColumn,
  type ResourceFieldValue,
  type ResourceFieldValues,
} from "../changes/resource-section";

export const SETTLEMENT_SECTIONS = [
  "结算总览",
  "计量清单",
  "计量申报",
  "现场核实",
  "工程量确认",
  "结算申请",
  "结算审核",
  "预付款管理",
  "质量保证金",
  "保证金返还",
  "发票登记",
  "支付申请",
  "支付登记",
  "统计与预警",
] as const;

export type SettlementSection = (typeof SETTLEMENT_SECTIONS)[number];
export type Runner = (task: () => Promise<unknown>) => Promise<void>;

export interface SettlementData {
  items: MeasurementItem[];
  measurements: Measurement[];
  advances: Advance[];
  retentions: RetentionPolicy[];
  releases: RetentionRelease[];
  settlements: Settlement[];
  invoices: Invoice[];
  payments: PaymentApplication[];
  statistics: SettlementStatistics | null;
  warnings: SettlementWarning[];
  events: StatusEvent[];
}

export const emptySettlementData: SettlementData = {
  items: [],
  measurements: [],
  advances: [],
  retentions: [],
  releases: [],
  settlements: [],
  invoices: [],
  payments: [],
  statistics: null,
  warnings: [],
  events: [],
};

export interface SectionProps {
  projectId: string;
  data: SettlementData;
  loading: boolean;
  saving: boolean;
  error: unknown;
  onRetry: () => void;
  onRefresh: () => void;
  run: Runner;
}

const STATUS_LABELS: Record<string, string> = {
  draft: "草稿",
  submitted: "已提交",
  verifying: "核实中",
  reviewing: "审核中",
  reviewed: "已复核",
  confirmed: "已确认",
  approved: "已批准",
  payment_pending: "待支付登记",
  paid: "已登记支付",
  rejected: "已退回",
  withdrawn: "已撤回",
  released: "已返还",
  registered: "已登记",
  verified: "内部核验通过",
  mismatch: "金额不一致",
};

const STATUS_TONES: Record<string, StatusTone> = {
  draft: "neutral",
  submitted: "info",
  verifying: "info",
  reviewing: "info",
  payment_pending: "warning",
  reviewed: "info",
  confirmed: "success",
  approved: "success",
  paid: "success",
  released: "success",
  verified: "success",
  rejected: "danger",
  mismatch: "danger",
  withdrawn: "neutral",
};

function statusNode(status: string) {
  return (
    <StatusBadge
      label={STATUS_LABELS[status] ?? status}
      tone={STATUS_TONES[status] ?? "neutral"}
      className="whitespace-nowrap"
    />
  );
}

function read(value: ResourceFieldValue | undefined): string {
  if (value === undefined || value === null) return "";
  return String(value).trim();
}

function parseRows(value: ResourceFieldValue | undefined): string[][] {
  return read(value)
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean)
    .map((line) => line.split("|").map((part) => part.trim()));
}

function parseClaimLines(value: ResourceFieldValue | undefined) {
  return parseRows(value).map((parts) => ({
    item_id: parts[0] ?? "",
    claimed_quantity: parts[1] ?? "",
    location: parts[2] ?? "",
    note: parts[3] ?? "",
  }));
}

function parseVerifiedLines(value: ResourceFieldValue | undefined, measurement: Measurement) {
  return parseRows(value).flatMap((parts) => {
    const index = Number(parts[0]) - 1;
    const line = measurement.lines[index];
    if (!line || !parts[1]) return [];
    return [{ line_id: line.id, verified_quantity: parts[1], note: parts[2] ?? "" }];
  });
}

function parseSources(value: ResourceFieldValue | undefined) {
  return parseRows(value)
    .filter((parts) => parts[0] && parts[1])
    .map((parts) => ({
      module: parts[3] ?? "change",
      record_id: parts[0],
      amount: parts[1],
      quantity: parts[2] || undefined,
    }));
}

function parseDeductions(value: ResourceFieldValue | undefined) {
  return parseRows(value)
    .filter((parts) => parts[0] && parts[1])
    .map((parts) => ({ kind: parts[0], amount: parts[1], basis: parts[2] ?? "" }));
}

/** 所有写操作统一经过 run，保证分区按钮的加载态与错误提示一致。 */
function track(run: Runner, task: () => Promise<unknown>): Promise<unknown> {
  return run(task).then(() => undefined);
}

function resourceProps(props: SectionProps) {
  return {
    saving: props.saving,
    error: props.error,
    loading: props.loading,
    onRetry: props.onRetry,
  };
}

const ITEM_FIELDS: readonly FieldConfig[] = [
  { name: "code", label: "清单编码", required: true },
  { name: "name", label: "清单名称", required: true },
  { name: "unit", label: "单位", required: true, placeholder: "m3" },
  { name: "subcontract_contract_id", label: "分包合同 ID" },
  { name: "subcontract_item_id", label: "分包清单项 ID" },
  { name: "contract_quantity", label: "合同工程量", required: true, placeholder: "100.000" },
  { name: "contract_unit_price", label: "合同单价", required: true, placeholder: "100.00" },
  { name: "note", label: "备注", type: "textarea" },
];

const ITEM_COLUMNS: readonly ResourceColumn<MeasurementItem>[] = [
  { key: "code", title: "编码" },
  { key: "name", title: "名称" },
  { key: "unit", title: "单位" },
  { key: "contract_quantity", title: "合同工程量" },
  { key: "contract_unit_price", title: "合同单价" },
  { key: "cumulative_confirmed_quantity", title: "累计确认量" },
  {
    key: "over_contract",
    title: "超合同",
    render: (item) => (item.over_contract ? <StatusBadge label="是" tone="danger" /> : "否"),
  },
];

function SummaryCard({ title, value }: { title: string; value: ReactNode }) {
  return (
    <Card>
      <CardHeader className="pb-2">
        <CardTitle className="text-sm text-muted-foreground">{title}</CardTitle>
      </CardHeader>
      <CardContent className="text-lg font-semibold">{value}</CardContent>
    </Card>
  );
}

function OverviewSection({ data, onRefresh }: SectionProps) {
  const statistics = data.statistics;
  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <p className="text-sm text-muted-foreground">统计口径来自后端，金额与工程量均为后端 Decimal 计算结果。</p>
        <Button type="button" variant="outline" onClick={onRefresh}>
          刷新总览
        </Button>
      </div>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <SummaryCard title="合同金额" value={statistics?.contract_amount ?? "0.00"} />
        <SummaryCard title="累计确认产值" value={statistics?.cumulative_confirmed_amount ?? "0.00"} />
        <SummaryCard title="累计批准结算" value={statistics?.cumulative_approved_amount ?? "0.00"} />
        <SummaryCard title="累计登记支付" value={statistics?.cumulative_paid_amount ?? "0.00"} />
        <SummaryCard title="未支付余额" value={statistics?.unpaid_balance ?? "0.00"} />
        <SummaryCard title="预付款余额" value={statistics?.advance_balance ?? "0.00"} />
        <SummaryCard title="质保金余额" value={statistics?.retention_balance ?? "0.00"} />
        <SummaryCard title="超合同清单项" value={statistics?.over_contract_item_count ?? 0} />
      </div>
      {data.warnings.length ? (
        <p role="status" className="text-sm text-amber-700">
          当前有 {data.warnings.length} 条预警，请在“统计与预警”分区查看。
        </p>
      ) : null}
    </div>
  );
}

function ItemSection(props: SectionProps) {
  const { projectId, data, run } = props;
  const deleteAction: ResourceAction<MeasurementItem> = {
    key: "delete",
    label: "删除",
    destructive: true,
    fields: [{ name: "reason", label: "删除原因", type: "textarea" }],
  };
  return (
    <ResourceSection
      {...resourceProps(props)}
      title="计量清单"
      description="维护分包合同清单与合同量价；清单金额、累计确认量与超合同标识由后端计算。"
      records={data.items}
      columns={ITEM_COLUMNS}
      fields={ITEM_FIELDS}
      create={(values) =>
        track(run, () =>
          createMeasurementItem(projectId, {
            ...values,
            contract_quantity: read(values.contract_quantity),
            contract_unit_price: read(values.contract_unit_price),
          } as never),
        )
      }
      update={(id, values) => track(run, () => updateMeasurementItem(projectId, id, values))}
      canEdit={() => true}
      actions={[deleteAction]}
      onAction={(action, record) =>
        track(run, () => {
          if (action.key === "delete") return deleteMeasurementItem(projectId, record.id);
          return Promise.resolve();
        })
      }
    />
  );
}

function MeasurementSection(props: SectionProps) {
  const { projectId, data, run } = props;
  const fields: readonly FieldConfig[] = [
    { name: "period_start", label: "起始日期", type: "date", required: true },
    { name: "period_end", label: "截止日期", type: "date", required: true },
    { name: "claim_date", label: "申报日期", type: "date", required: true },
    { name: "subcontract_contract_id", label: "分包合同 ID" },
    { name: "declarant", label: "申报人", required: true },
    {
      name: "lines",
      label: "申报明细",
      type: "textarea",
      required: true,
      placeholder: "每行：清单ID|申报工程量|部位|备注",
    },
  ];
  const actions: readonly ResourceAction<Measurement>[] = [
    {
      key: "submit",
      label: "提交申报",
      disabled: (record) => record.status !== "draft",
      fields: [{ name: "operator", label: "操作人", required: true }],
    },
    {
      key: "withdraw",
      label: "撤回",
      destructive: true,
      disabled: (record) => record.status !== "submitted",
      fields: [{ name: "operator", label: "操作人", required: true }],
    },
    {
      key: "delete",
      label: "删除",
      destructive: true,
      disabled: (record) => record.status !== "draft",
      fields: [{ name: "reason", label: "删除原因", type: "textarea" }],
    },
  ];
  return (
    <ResourceSection
      {...resourceProps(props)}
      title="计量申报"
      description="按清单行申报本期完成工程量；申报金额由后端按合同单价与申报量计算。"
      records={data.measurements.filter((item) => item.status !== "confirmed")}
      columns={[
        { key: "code", title: "批次" },
        { key: "period_start", title: "起始" },
        { key: "period_end", title: "截止" },
        { key: "status", title: "状态", render: (record) => statusNode(record.status) },
        { key: "total_claimed_amount", title: "申报金额" },
        { key: "total_confirmed_amount", title: "确认金额" },
      ]}
      fields={fields}
      create={(values) =>
        track(run, () =>
          createMeasurement(projectId, {
            period_start: read(values.period_start),
            period_end: read(values.period_end),
            claim_date: read(values.claim_date),
            subcontract_contract_id: read(values.subcontract_contract_id) || undefined,
            declarant: read(values.declarant),
            lines: parseClaimLines(values.lines),
          }),
        )
      }
      update={(id, values) => track(run, () => updateMeasurement(projectId, id, values))}
      canEdit={(record) => record.status === "draft"}
      actions={actions}
      onAction={(action, record, values = {}) =>
        track(run, () => {
          if (action.key === "delete") return deleteMeasurement(projectId, record.id);
          return measurementAction(projectId, record.id, action.key, {
            operator: read(values.operator),
          });
        })
      }
    />
  );
}

function VerifySection(props: SectionProps) {
  const { projectId, data, run } = props;
  const actions: readonly ResourceAction<Measurement>[] = [
    {
      key: "verify-start",
      label: "开始核实",
      disabled: (record) => record.status !== "submitted",
      fields: [{ name: "operator", label: "操作人", required: true }],
    },
    {
      key: "verify",
      label: "登记核实数据",
      confirmTitle: "登记现场核实数据",
      confirmText: "核实数据只作内部登记，不直接改变计量状态；复核后才会推进状态。",
      disabled: (record) => record.status !== "verifying",
      fields: [
        { name: "verifier", label: "核实人", required: true },
        { name: "opinion", label: "核实意见", type: "textarea", required: true },
        {
          name: "lines",
          label: "核实明细",
          type: "textarea",
          required: true,
          placeholder: "每行：行号|核实工程量|备注（行号对应明细序号）",
        },
      ],
    },
    {
      key: "review",
      label: "复核申报",
      disabled: (record) => record.status !== "verifying",
      fields: [
        { name: "reviewer", label: "复核人", required: true },
        { name: "opinion", label: "复核意见", type: "textarea", required: true },
      ],
    },
  ];
  return (
    <ResourceSection
      {...resourceProps(props)}
      title="现场核实"
      description="核实数据只登记不推进状态；复核通过后才进入已复核状态。未确认签证不得作为正式结算依据。"
      records={data.measurements.filter((item) => ["submitted", "verifying", "reviewed"].includes(item.status))}
      columns={[
        { key: "code", title: "批次" },
        { key: "status", title: "状态", render: (record) => statusNode(record.status) },
        { key: "declarant", title: "申报人" },
        { key: "total_claimed_amount", title: "申报金额" },
        { key: "total_verified_amount", title: "核实金额" },
        {
          key: "lines",
          title: "明细序号",
          render: (record) =>
            record.lines.map((line, index) => `${index + 1}:${line.item_code}`).join("，"),
        },
      ]}
      actions={actions}
      onAction={(action, record, values = {}) =>
        track(run, () => {
          if (action.key === "verify") {
            return measurementAction(projectId, record.id, "verify", {
              verifier: read(values.verifier),
              opinion: read(values.opinion),
              lines: parseVerifiedLines(values.lines, record),
            });
          }
          if (action.key === "review") {
            return measurementAction(projectId, record.id, "review", {
              reviewer: read(values.reviewer),
              opinion: read(values.opinion),
            });
          }
          return measurementAction(projectId, record.id, action.key, {
            operator: read(values.operator),
          });
        })
      }
    />
  );
}

function ConfirmSection(props: SectionProps) {
  const { projectId, data, run } = props;
  return (
    <ResourceSection
      {...resourceProps(props)}
      title="工程量确认"
      description="复核通过后由授权人员确认工程量；确认后清单累计确认量与剩余量由后端重算。"
      records={data.measurements.filter((item) => ["reviewed", "confirmed"].includes(item.status))}
      columns={[
        { key: "code", title: "批次" },
        { key: "status", title: "状态", render: (record) => statusNode(record.status) },
        { key: "confirm_operator", title: "确认人" },
        { key: "confirmed_on", title: "确认日期" },
        { key: "total_confirmed_quantity", title: "确认工程量" },
        { key: "total_confirmed_amount", title: "确认金额" },
      ]}
      actions={[
        {
          key: "confirm",
          label: "确认工程量",
          disabled: (record) => record.status !== "reviewed",
          fields: [
            { name: "reviewer", label: "确认人", required: true },
            { name: "opinion", label: "确认意见", type: "textarea", required: true },
          ],
        },
      ]}
      onAction={(action, record, values = {}) =>
        track(run, () =>
          measurementAction(projectId, record.id, action.key, {
            reviewer: read(values.reviewer),
            opinion: read(values.opinion),
          }),
        )
      }
    />
  );
}

function SettlementApplySection(props: SectionProps) {
  const { projectId, data, run } = props;
  const confirmed = data.measurements.filter((item) => item.status === "confirmed");
  const fields: readonly FieldConfig[] = [
    { name: "subcontract_contract_id", label: "分包合同 ID", required: true },
    { name: "period_no", label: "期号", required: true, defaultValue: "1" },
    { name: "period_start", label: "起始日期", type: "date", required: true },
    { name: "period_end", label: "截止日期", type: "date", required: true },
    {
      name: "measurement_ids",
      label: "引用确认计量批次",
      type: "multiselect",
      required: true,
      options: confirmed.map((item) => ({
        value: item.id,
        label: `${item.code}｜${item.total_confirmed_amount}`,
      })),
    },
    { name: "tax_rate", label: "税率", defaultValue: "0.0900" },
    { name: "advance_recovery_amount", label: "本期预付款扣回", defaultValue: "0.00" },
    { name: "retention_amount", label: "本期质保金扣留", defaultValue: "0.00" },
    {
      name: "sources",
      label: "正式依据",
      type: "textarea",
      placeholder: "每行：记录ID|金额|工程量|模块（change/visit，默认 change）",
    },
    {
      name: "deductions",
      label: "其他扣款",
      type: "textarea",
      placeholder: "每行：类型|金额|说明（material/labor/penalty/other）",
    },
  ];
  const actions: readonly ResourceAction<Settlement>[] = [
    {
      key: "submit",
      label: "提交结算",
      disabled: (record) => record.status !== "draft",
      fields: [{ name: "operator", label: "操作人", required: true }],
    },
    {
      key: "withdraw",
      label: "撤回",
      destructive: true,
      disabled: (record) => record.status !== "submitted",
      fields: [{ name: "operator", label: "操作人", required: true }],
    },
    {
      key: "reject",
      label: "退回",
      destructive: true,
      disabled: (record) => !["submitted", "reviewing", "reviewed"].includes(record.status),
      fields: [
        { name: "reviewer", label: "退回人", required: true },
        { name: "opinion", label: "退回原因", type: "textarea", required: true },
      ],
    },
    {
      key: "delete",
      label: "删除",
      destructive: true,
      disabled: (record) => record.status !== "draft",
      fields: [{ name: "reason", label: "删除原因", type: "textarea" }],
    },
  ];
  return (
    <ResourceSection
      {...resourceProps(props)}
      title="结算申请"
      description="结算必须引用已确认计量批次；本期申请净额、税额与合同余额由后端计算。"
      records={data.settlements.filter((item) => item.status !== "approved")}
      columns={[
        { key: "code", title: "编号" },
        { key: "period_no", title: "期号" },
        { key: "status", title: "状态", render: (record) => statusNode(record.status) },
        { key: "measured_amount", title: "计量产值" },
        { key: "period_output_amount", title: "本期产值" },
        { key: "net_amount", title: "申请净额" },
      ]}
      fields={fields}
      create={(values) => {
        const ids = values.measurement_ids;
        return track(run, () =>
          createSettlement(projectId, {
            subcontract_contract_id: read(values.subcontract_contract_id),
            period_no: Number(read(values.period_no)),
            period_start: read(values.period_start),
            period_end: read(values.period_end),
            measurement_ids: Array.isArray(ids) ? ids : [],
            tax_rate: read(values.tax_rate) || undefined,
            advance_recovery_amount: read(values.advance_recovery_amount) || undefined,
            retention_amount: read(values.retention_amount) || undefined,
            sources: parseSources(values.sources),
            deductions: parseDeductions(values.deductions),
          }),
        );
      }}
      update={(id, values) => track(run, () => updateSettlement(projectId, id, values))}
      canEdit={(record) => record.status === "draft"}
      actions={actions}
      onAction={(action, record, values = {}) =>
        track(run, () => {
          if (action.key === "delete") return deleteSettlement(projectId, record.id);
          if (action.key === "reject") {
            return settlementAction(projectId, record.id, "reject", {
              reviewer: read(values.reviewer),
              opinion: read(values.opinion),
            });
          }
          return settlementAction(projectId, record.id, action.key, {
            operator: read(values.operator),
          });
        })
      }
    />
  );
}

function SettlementReviewSection(props: SectionProps) {
  const { projectId, data, run } = props;
  return (
    <ResourceSection
      {...resourceProps(props)}
      title="结算审核"
      description="初审、复审与批准分阶段执行；批准结算只形成内部应付依据，不代表已付款。"
      records={data.settlements.filter((item) =>
        ["submitted", "reviewing", "reviewed", "approved"].includes(item.status),
      )}
      columns={[
        { key: "code", title: "编号" },
        { key: "status", title: "状态", render: (record) => statusNode(record.status) },
        { key: "net_amount", title: "申请净额" },
        { key: "approved_amount", title: "批准金额" },
        { key: "cumulative_paid_amount", title: "累计登记支付" },
      ]}
      actions={[
        {
          key: "review",
          label: "审核/批准",
          confirmTitle: "结算审核",
          confirmText: "批准后将实际写入预付款扣回与质保金扣留余额，请核对金额后提交。",
          disabled: (record) => !["submitted", "reviewing", "reviewed"].includes(record.status),
          fields: [
            {
              name: "stage",
              label: "阶段",
              type: "select",
              required: true,
              options: ["initial", "review", "approve"],
              defaultValue: "initial",
            },
            { name: "operator", label: "审核人", required: true },
            { name: "opinion", label: "审核意见", type: "textarea", required: true },
          ],
        },
      ]}
      onAction={(action, record, values = {}) =>
        track(run, () =>
          settlementAction(projectId, record.id, action.key, {
            stage: read(values.stage),
            operator: read(values.operator),
            opinion: read(values.opinion),
          }),
        )
      }
    />
  );
}

function AdvanceSection(props: SectionProps) {
  const { projectId, data, run } = props;
  return (
    <ResourceSection
      {...resourceProps(props)}
      title="预付款管理"
      description="同一分包合同仅允许一笔预付款；已发生扣回后不得修改，余额由后端按结算批准金额更新。"
      records={data.advances}
      columns={[
        { key: "code", title: "编号" },
        { key: "subcontract_contract_code", title: "分包合同" },
        { key: "amount", title: "预付款金额" },
        { key: "recovery_ratio", title: "扣回比例" },
        { key: "recovered_amount", title: "累计扣回" },
        { key: "remaining_amount", title: "剩余金额" },
      ]}
      fields={[
        { name: "subcontract_contract_id", label: "分包合同 ID", required: true },
        { name: "amount", label: "预付款金额", required: true, placeholder: "10000.00" },
        { name: "recovery_ratio", label: "扣回比例", defaultValue: "0.0000" },
        { name: "paid_on", label: "支付日期", type: "date" },
        { name: "recovery_rule", label: "扣回规则", type: "textarea" },
        { name: "note", label: "备注", type: "textarea" },
      ]}
      create={(values) => track(run, () => createAdvance(projectId, values as never))}
      update={(id, values) => track(run, () => updateAdvance(projectId, id, values))}
      canEdit={(record) => record.recovered_amount === "0.00"}
    />
  );
}

function RetentionSection(props: SectionProps) {
  const { projectId, data, run } = props;
  return (
    <ResourceSection
      {...resourceProps(props)}
      title="质量保证金"
      description="按分包合同设置扣留比例与上限；累计扣留与余额由后端在结算批准时写入。"
      records={data.retentions}
      columns={[
        { key: "code", title: "编号" },
        { key: "subcontract_contract_code", title: "分包合同" },
        { key: "ratio", title: "扣留比例" },
        { key: "cap_amount", title: "扣留上限" },
        { key: "cumulative_retained", title: "累计扣留" },
        { key: "balance", title: "可用余额" },
      ]}
      fields={[
        { name: "subcontract_contract_id", label: "分包合同 ID", required: true },
        { name: "ratio", label: "扣留比例", required: true, placeholder: "0.0500" },
        { name: "cap_amount", label: "扣留上限", required: true, placeholder: "5000.00" },
        { name: "note", label: "备注", type: "textarea" },
      ]}
      create={(values) => track(run, () => createRetention(projectId, values as never))}
    />
  );
}

function ReleaseSection(props: SectionProps) {
  const { projectId, data, run } = props;
  const fields: readonly FieldConfig[] = [
    {
      name: "policy_id",
      label: "质保金政策",
      type: "select",
      required: true,
      options: data.retentions.map((policy) => ({
        value: policy.id,
        label: `${policy.code}｜余额 ${policy.balance}`,
      })),
    },
    { name: "amount", label: "返还金额", required: true, placeholder: "1000.00" },
    { name: "reason", label: "返还原因", required: true },
    { name: "requested_on", label: "申请日期", type: "date" },
    { name: "operator", label: "经办人" },
    { name: "note", label: "备注", type: "textarea" },
  ];
  const actions: readonly ResourceAction<RetentionRelease>[] = [
    {
      key: "submit",
      label: "提交返还",
      disabled: (record) => record.status !== "draft",
      fields: [{ name: "operator", label: "操作人", required: true }],
    },
    {
      key: "review",
      label: "审核返还",
      disabled: (record) => record.status !== "submitted",
      fields: [
        { name: "reviewer", label: "审核人", required: true },
        { name: "opinion", label: "审核意见", type: "textarea", required: true },
      ],
    },
    {
      key: "reject",
      label: "退回",
      destructive: true,
      disabled: (record) => record.status !== "submitted",
      fields: [
        { name: "reviewer", label: "退回人", required: true },
        { name: "opinion", label: "退回原因", type: "textarea", required: true },
      ],
    },
    {
      key: "release",
      label: "登记返还",
      confirmTitle: "登记保证金返还",
      confirmText: "此操作仅更新内部台账，不代表银行已转账。",
      disabled: (record) => record.status !== "approved",
      fields: [
        { name: "operator", label: "操作人", required: true },
        { name: "note", label: "登记说明", type: "textarea" },
      ],
    },
  ];
  return (
    <ResourceSection
      {...resourceProps(props)}
      title="保证金返还"
      description="返还审批通过后登记返还结果；质保金余额由后端同步更新。"
      records={data.releases}
      columns={[
        { key: "code", title: "编号" },
        { key: "policy_id", title: "政策 ID" },
        { key: "status", title: "状态", render: (record) => statusNode(record.status) },
        { key: "amount", title: "返还金额" },
        { key: "reason", title: "原因" },
        { key: "released_on", title: "登记日期" },
      ]}
      fields={fields}
      create={(values) => {
        const policyId = read(values.policy_id);
        const input: ReleaseInput = {
          amount: read(values.amount),
          reason: read(values.reason),
          requested_on: read(values.requested_on) || undefined,
          note: read(values.note),
        };
        return track(run, () => createRelease(projectId, policyId, input, read(values.operator)));
      }}
      actions={actions}
      onAction={(action, record, values = {}) =>
        track(run, () => {
          if (action.key === "review" || action.key === "reject") {
            return releaseAction(projectId, record.id, action.key, {
              reviewer: read(values.reviewer),
              opinion: read(values.opinion),
            });
          }
          return releaseAction(projectId, record.id, action.key, {
            operator: read(values.operator),
            note: read(values.note),
          });
        })
      }
    />
  );
}

function InvoiceSection(props: SectionProps) {
  const { projectId, data, run } = props;
  const approved = data.settlements.filter((item) => item.status === "approved");
  return (
    <ResourceSection
      {...resourceProps(props)}
      title="发票登记"
      notice="内部核验状态不代表税务认证；已核验发票不得删除。"
      description="金额差异由后端按批准结算金额计算；前端不自行计算税额或价税合计。"
      records={data.invoices}
      columns={[
        { key: "invoice_no", title: "发票号码" },
        { key: "issued_on", title: "开票日期" },
        { key: "issuer", title: "开票方" },
        { key: "amount_ex_tax", title: "不含税金额" },
        { key: "tax_amount", title: "税额" },
        { key: "amount_incl_tax", title: "价税合计" },
        { key: "amount_difference", title: "金额差异" },
        {
          key: "verify_status",
          title: "核验状态",
          render: (record) => statusNode(record.verify_status),
        },
      ]}
      fields={[
        { name: "invoice_no", label: "发票号码", required: true },
        { name: "invoice_code", label: "发票代码" },
        {
          name: "invoice_type",
          label: "发票类型",
          type: "select",
          options: ["vat_special", "vat_normal", "electronic", "other"],
          defaultValue: "vat_special",
        },
        { name: "issued_on", label: "开票日期", type: "date", required: true },
        { name: "amount_ex_tax", label: "不含税金额", required: true },
        { name: "tax_rate", label: "税率", required: true, defaultValue: "0.0900" },
        { name: "issuer", label: "开票方", required: true },
        { name: "receiver", label: "收票方", required: true },
        {
          name: "settlement_id",
          label: "关联批准结算",
          type: "select",
          options: approved.map((item) => ({
            value: item.id,
            label: `${item.code}｜${item.approved_amount}`,
          })),
        },
        { name: "note", label: "备注", type: "textarea" },
      ]}
      create={(values) => track(run, () => createInvoice(projectId, values as never))}
      actions={[
        {
          key: "delete",
          label: "删除",
          destructive: true,
          disabled: (record) => record.verify_status === "verified",
          fields: [{ name: "reason", label: "删除原因", type: "textarea" }],
        },
        {
          key: "verify",
          label: "内部核验",
          disabled: (record) => record.verify_status === "verified",
          fields: [
            {
              name: "status",
              label: "核验结果",
              type: "select",
              required: true,
              options: ["verified", "mismatch", "rejected"],
              defaultValue: "verified",
            },
            { name: "verifier", label: "核验人", required: true },
            { name: "opinion", label: "核验意见", type: "textarea", required: true },
          ],
        },
      ]}
      onAction={(action, record, values = {}) =>
        track(run, () => {
          if (action.key === "delete") return deleteInvoice(projectId, record.id);
          return verifyInvoice(projectId, record.id, {
            status: read(values.status),
            verifier: read(values.verifier),
            opinion: read(values.opinion),
          });
        })
      }
    />
  );
}

function PaymentApplySection(props: SectionProps) {
  const { projectId, data, run } = props;
  const approved = data.settlements.filter((item) => item.status === "approved");
  const fields: readonly FieldConfig[] = [
    {
      name: "settlement_id",
      label: "已批准结算",
      type: "select",
      required: true,
      options: approved.map((item) => ({
        value: item.id,
        label: `${item.code}｜批准 ${item.approved_amount}｜已登记付 ${item.cumulative_paid_amount}`,
      })),
    },
    { name: "payee_name", label: "收款人", required: true },
    { name: "payee_account_name", label: "收款户名" },
    { name: "payee_bank", label: "开户银行" },
    { name: "payee_account_no", label: "收款账号" },
    { name: "apply_amount", label: "申请金额", required: true, placeholder: "1000.00" },
    { name: "description", label: "申请说明", type: "textarea" },
  ];
  const actions: readonly ResourceAction<PaymentApplication>[] = [
    {
      key: "submit",
      label: "提交支付申请",
      disabled: (record) => record.status !== "draft",
      fields: [{ name: "operator", label: "操作人", required: true }],
    },
    {
      key: "withdraw",
      label: "撤回",
      destructive: true,
      disabled: (record) => record.status !== "submitted" && record.status !== "approved",
      fields: [{ name: "operator", label: "操作人", required: true }],
    },
    {
      key: "reject",
      label: "退回",
      destructive: true,
      disabled: (record) => !["submitted", "reviewed"].includes(record.status),
      fields: [
        { name: "operator", label: "退回人", required: true },
        { name: "reason", label: "退回原因", type: "textarea", required: true },
      ],
    },
    {
      key: "review",
      label: "审核/批准",
      disabled: (record) => !["submitted", "reviewed"].includes(record.status),
      fields: [
        {
          name: "stage",
          label: "阶段",
          type: "select",
          required: true,
          options: ["review", "approve"],
          defaultValue: "review",
        },
        { name: "operator", label: "审核人", required: true },
        { name: "opinion", label: "审核意见", type: "textarea", required: true },
      ],
    },
    {
      key: "start",
      label: "进入待支付登记",
      disabled: (record) => record.status !== "approved",
      fields: [{ name: "operator", label: "操作人", required: true }],
    },
    {
      key: "delete",
      label: "删除",
      destructive: true,
      disabled: (record) => record.status !== "draft",
      fields: [{ name: "reason", label: "删除原因", type: "textarea" }],
    },
  ];
  return (
    <ResourceSection
      {...resourceProps(props)}
      title="支付申请"
      notice="本系统不连接银行、不执行转账；支付登记只代表内部台账记录。"
      description="只有已批准结算可申请支付；累计申请与批准金额由后端校验。"
      records={data.payments.filter((item) => item.status !== "paid")}
      columns={[
        { key: "code", title: "编号" },
        { key: "settlement_code", title: "结算编号" },
        { key: "payee_name", title: "收款人" },
        { key: "status", title: "状态", render: (record) => statusNode(record.status) },
        { key: "apply_amount", title: "申请金额" },
        { key: "approved_amount", title: "批准金额" },
      ]}
      fields={fields}
      create={(values) => track(run, () => createPayment(projectId, values as never))}
      update={(id, values) => track(run, () => updatePayment(projectId, id, values))}
      canEdit={(record) => record.status === "draft"}
      actions={actions}
      onAction={(action, record, values = {}) =>
        track(run, () => {
          if (action.key === "delete") return deletePayment(projectId, record.id);
          if (action.key === "review") {
            return paymentAction(projectId, record.id, "review", {
              stage: read(values.stage),
              operator: read(values.operator),
              opinion: read(values.opinion),
            });
          }
          if (action.key === "reject") {
            return paymentAction(projectId, record.id, "reject", {
              operator: read(values.operator),
              reason: read(values.reason),
            });
          }
          return paymentAction(projectId, record.id, action.key, {
            operator: read(values.operator),
          });
        })
      }
    />
  );
}

function PaymentRecordSection(props: SectionProps) {
  const { projectId, data, run } = props;
  return (
    <ResourceSection
      {...resourceProps(props)}
      title="支付登记"
      notice="必须提供凭证号或不少于 10 字说明；本操作不代表银行已扣款，也不触发转账。"
      description="仅人工登记内部支付台账，实际金额留空时由后端按批准金额登记。"
      records={data.payments.filter((item) => ["payment_pending", "paid"].includes(item.status))}
      columns={[
        { key: "code", title: "编号" },
        { key: "settlement_code", title: "结算编号" },
        { key: "status", title: "状态", render: (record) => statusNode(record.status) },
        { key: "approved_amount", title: "批准支付" },
        { key: "paid_amount", title: "登记金额" },
        { key: "paid_on", title: "登记日期" },
        { key: "voucher_no", title: "凭证号" },
      ]}
      actions={[
        {
          key: "paid",
          label: "登记支付结果",
          confirmTitle: "人工登记支付结果",
          confirmText: "请确认已取得真实付款凭证；本系统不连接银行，也不会执行转账。",
          disabled: (record) => record.status !== "payment_pending",
          fields: [
            { name: "paid_on", label: "登记日期", type: "date", required: true },
            { name: "operator", label: "登记人", required: true },
            { name: "paid_amount", label: "实际金额", placeholder: "留空则按批准金额登记" },
            { name: "voucher_no", label: "付款凭证号" },
            { name: "note", label: "说明", type: "textarea" },
          ],
        },
      ]}
      onAction={(action, record, values = {}) => {
        const amount = read(values.paid_amount);
        return track(run, () =>
          paymentAction(projectId, record.id, action.key, {
            paid_on: read(values.paid_on),
            operator: read(values.operator),
            paid_amount: amount || undefined,
            voucher_no: read(values.voucher_no),
            note: read(values.note),
          }),
        );
      }}
    />
  );
}

function WarningSection(props: SectionProps) {
  const { data, onRefresh } = props;
  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <p className="text-sm text-muted-foreground">统计、预警与状态事件均由后端生成，前端仅展示。</p>
        <Button type="button" variant="outline" onClick={onRefresh}>
          刷新统计与预警
        </Button>
      </div>
      <Card>
        <CardHeader>
          <CardTitle>预警清单</CardTitle>
        </CardHeader>
        <CardContent>
          {data.warnings.length === 0 ? (
            <p className="text-sm text-muted-foreground">当前没有预警。</p>
          ) : (
            <ul className="space-y-2 text-sm">
              {data.warnings.map((warning, index) => (
                <li
                  key={`${warning.kind}-${warning.entity_id}-${index}`}
                  className="flex flex-wrap items-center gap-2"
                >
                  <StatusBadge
                    label={warning.level}
                    tone={
                      warning.level === "high" || warning.level === "danger"
                        ? "danger"
                        : warning.level === "medium" || warning.level === "warning"
                          ? "warning"
                          : "neutral"
                    }
                  />
                  <span className="font-medium">{warning.message}</span>
                  <span className="text-muted-foreground">{warning.code || warning.entity_id}</span>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>状态事件</CardTitle>
        </CardHeader>
        <CardContent>
          {data.events.length === 0 ? (
            <p className="text-sm text-muted-foreground">暂无状态事件。</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b text-muted-foreground">
                    <th className="py-2">时间</th>
                    <th>对象</th>
                    <th>动作</th>
                    <th>状态变化</th>
                    <th>操作人</th>
                  </tr>
                </thead>
                <tbody>
                  {data.events.map((event) => (
                    <tr key={event.id} className="border-b last:border-0">
                      <td className="py-2">{event.created_at}</td>
                      <td>{`${event.entity_type}/${event.entity_id}`}</td>
                      <td>{event.action}</td>
                      <td>{`${event.from_status ?? "—"} → ${event.to_status}`}</td>
                      <td>{event.operator}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

export const SECTION_COMPONENTS: Record<SettlementSection, ComponentType<SectionProps>> = {
  结算总览: OverviewSection,
  计量清单: ItemSection,
  计量申报: MeasurementSection,
  现场核实: VerifySection,
  工程量确认: ConfirmSection,
  结算申请: SettlementApplySection,
  结算审核: SettlementReviewSection,
  预付款管理: AdvanceSection,
  质量保证金: RetentionSection,
  保证金返还: ReleaseSection,
  发票登记: InvoiceSection,
  支付申请: PaymentApplySection,
  支付登记: PaymentRecordSection,
  统计与预警: WarningSection,
};
