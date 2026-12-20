/** 工程变更与现场签证 12 个业务分区。所有写入经统一 API 客户端，状态合法性以后端为准。 */

"use client";

import { useEffect, useMemo, useState } from "react";

import {
  ASSESSMENT_TYPE_OPTIONS,
  CHANGE_TYPE_OPTIONS,
  EVENT_TYPE_OPTIONS,
  RISK_OPTIONS,
  URGENCY_OPTIONS,
  changeAction,
  completeImplementation,
  costAction,
  createAssessment,
  createChangeRecord,
  createCost,
  createImpact,
  createQuantity,
  createVisitRecord,
  getArchiveCheck,
  getChangeStatistics,
  quantityAction,
  startImplementation,
  updateChangeRecord,
  updateImplementation,
  updateVisitRecord,
  visitAction,
  type ArchiveCheck,
  type AssessmentType,
  type ChangeRecord,
  type ChangeStatistics,
  type ChangeType,
  type CostRecord,
  type EventType,
  type ImpactRecord,
  type QuantityRecord,
  type RiskLevel,
  type Urgency,
  type VisitRecord,
} from "@/lib/change-api";

import { ChangeDocumentEvidenceCard } from "./document-evidence";
import {
  ResourceSection,
  type FieldConfig,
  type ResourceAction,
  type ResourceFieldValues,
} from "./resource-section";
import { isChangeEditable, isVisitEditable, labelOf, optionalText, text, type SectionProps } from "./types";

const CHANGE_FIELDS: readonly FieldConfig[] = [
  { name: "code", label: "变更编号", required: true },
  { name: "title", label: "变更标题", required: true },
  {
    name: "change_type",
    label: "变更类型",
    type: "select",
    options: CHANGE_TYPE_OPTIONS,
    required: true,
  },
  { name: "wbs_task_id", label: "关联 WBS 任务" },
  { name: "schedule_plan_id", label: "关联施工计划" },
  { name: "contract_id", label: "关联合同" },
  { name: "subcontract_party_id", label: "关联分包单位" },
  { name: "proposed_by_org", label: "变更提出单位" },
  { name: "proposer", label: "提出人" },
  { name: "proposed_on", label: "提出日期", type: "date", required: true },
  { name: "urgency", label: "紧急程度", type: "select", options: URGENCY_OPTIONS },
  { name: "planned_start_date", label: "计划实施日期", type: "date" },
  { name: "reason", label: "变更原因", type: "textarea", required: true },
  { name: "original_design", label: "原设计内容", type: "textarea" },
  { name: "revised_design", label: "变更后内容", type: "textarea" },
  { name: "scope", label: "变更范围", type: "textarea" },
  { name: "affected_area", label: "影响区域" },
  { name: "note", label: "备注", type: "textarea" },
];

const CHANGE_COLUMNS = [
  { key: "code", header: "编号" },
  { key: "title", header: "标题" },
  {
    key: "change_type",
    header: "类型",
    render: (record: ChangeRecord) => labelOf(record.change_type),
  },
  {
    key: "urgency",
    header: "紧急程度",
    render: (record: ChangeRecord) => labelOf(record.urgency),
  },
  { key: "proposed_on", header: "提出日期" },
  { key: "proposer", header: "提出人" },
  {
    key: "status",
    header: "状态",
    render: (record: ChangeRecord) => labelOf(record.status),
  },
];

const VISIT_FIELDS: readonly FieldConfig[] = [
  { name: "code", label: "签证编号", required: true },
  { name: "event_date", label: "现场事件日期", type: "date", required: true },
  { name: "event_location", label: "事件发生地点", required: true },
  {
    name: "event_type",
    label: "事件类型",
    type: "select",
    options: EVENT_TYPE_OPTIONS,
    required: true,
  },
  { name: "event_description", label: "事件描述", type: "textarea", required: true },
  { name: "responsible_party", label: "责任单位", required: true },
  { name: "change_id", label: "关联变更" },
  { name: "contract_id", label: "关联合同" },
  { name: "subcontract_party_id", label: "关联分包单位" },
  { name: "wbs_task_id", label: "关联 WBS" },
  { name: "document_id", label: "现场照片资料编号", required: true },
  { name: "applicant_org", label: "申请单位" },
  { name: "applicant", label: "申请人" },
  { name: "applied_on", label: "申请日期", type: "date" },
  { name: "note", label: "备注", type: "textarea" },
];

const VISIT_COLUMNS = [
  { key: "code", header: "编号" },
  { key: "event_date", header: "事件日期" },
  {
    key: "event_type",
    header: "事件类型",
    render: (record: VisitRecord) => labelOf(record.event_type),
  },
  { key: "event_location", header: "发生地点" },
  { key: "responsible_party", header: "责任单位" },
  {
    key: "attachments",
    header: "现场资料",
    render: (record: VisitRecord) =>
      record.attachments.length ? `${record.attachments.length} 项` : "缺失",
  },
  {
    key: "status",
    header: "状态",
    render: (record: VisitRecord) => labelOf(record.status),
  },
];

function visitPayload(values: ResourceFieldValues) {
  const documentId = text(values, "document_id");
  return {
    code: text(values, "code"),
    event_date: text(values, "event_date"),
    event_location: text(values, "event_location"),
    event_type: text(values, "event_type") as EventType,
    event_description: text(values, "event_description"),
    responsible_party: text(values, "responsible_party"),
    change_id: optionalText(values, "change_id"),
    contract_id: optionalText(values, "contract_id"),
    subcontract_party_id: optionalText(values, "subcontract_party_id"),
    wbs_task_id: optionalText(values, "wbs_task_id"),
    applicant_org: text(values, "applicant_org"),
    applicant: text(values, "applicant"),
    applied_on: optionalText(values, "applied_on"),
    note: text(values, "note"),
    attachments: documentId ? [{ document_id: documentId, note: "现场照片" }] : [],
  };
}

function changePayload(values: ResourceFieldValues) {
  return {
    ...values,
    change_type: text(values, "change_type") as ChangeType,
    urgency: (text(values, "urgency") || "normal") as Urgency,
    wbs_task_id: optionalText(values, "wbs_task_id"),
    schedule_plan_id: optionalText(values, "schedule_plan_id"),
    contract_id: optionalText(values, "contract_id"),
    subcontract_party_id: optionalText(values, "subcontract_party_id"),
    planned_start_date: optionalText(values, "planned_start_date"),
  };
}

/** 工程量明细按“编码|名称|单位|数量|单价”逐行录入，合价一律由后端计算。 */
function parseQuantityLines(raw: string) {
  return raw
    .split(/\n+/)
    .map((line) => line.split("|").map((part) => part.trim()))
    .filter((parts) => parts.length >= 5 && parts[0] !== "")
    .map((parts) => ({
      code: parts[0],
      name: parts[1],
      unit: parts[2],
      quantity: parts[3],
      unit_price: parts[4],
    }));
}

/** 核实/审核数量按“编码=数量”录入，前端只负责拆分，精度与合价由后端重算。 */
function parsePairs(raw: string): Record<string, string> {
  const pairs = raw
    .split(/[,，;；\n]+/)
    .map((pair) => pair.split("=").map((part) => part.trim()))
    .filter((pair) => pair.length === 2 && pair[0] !== "");
  return Object.fromEntries(pairs as [string, string][]);
}

const CHANGE_ACTIONS: readonly ResourceAction<ChangeRecord>[] = [
  {
    key: "submit",
    label: "提交",
    disabled: (record) => !["draft", "rejected", "withdrawn"].includes(record.status),
    fields: [{ name: "note", label: "提交说明" }],
  },
  {
    key: "review",
    label: "进入审核",
    disabled: (record) => record.status !== "submitted",
    fields: [{ name: "note", label: "审核安排" }],
  },
  {
    key: "approve",
    label: "批准",
    disabled: (record) => record.status !== "reviewing",
    confirmText: "批准前必须完成 8 类技术评估，确认继续？",
    fields: [{ name: "note", label: "审批意见" }],
  },
  {
    key: "reject",
    label: "退回",
    disabled: (record) => !["submitted", "reviewing"].includes(record.status),
    fields: [
      { name: "note", label: "退回意见", required: true },
      { name: "reason", label: "退回原因", required: true },
    ],
  },
  {
    key: "withdraw",
    label: "撤回",
    destructive: true,
    disabled: (record) => !["draft", "submitted", "rejected"].includes(record.status),
    fields: [{ name: "reason", label: "撤回原因", required: true }],
  },
  {
    key: "archive",
    label: "归档",
    disabled: (record) => !["approved", "implemented"].includes(record.status),
    confirmText: "归档后不可再编辑，确认归档？",
    fields: [{ name: "note", label: "归档说明" }],
  },
];

const VISIT_ACTIONS: readonly ResourceAction<VisitRecord>[] = [
  {
    key: "submit",
    label: "提交",
    disabled: (record) => !["draft", "rejected", "withdrawn"].includes(record.status),
    fields: [{ name: "note", label: "提交说明" }],
  },
  {
    key: "withdraw",
    label: "撤回",
    destructive: true,
    disabled: (record) => !["draft", "submitted", "rejected"].includes(record.status),
    fields: [{ name: "reason", label: "撤回原因", required: true }],
  },
  {
    key: "reject",
    label: "退回",
    disabled: (record) => !["submitted", "verified", "reviewed"].includes(record.status),
    fields: [
      { name: "note", label: "退回意见", required: true },
      { name: "reason", label: "退回原因", required: true },
    ],
  },
  {
    key: "archive",
    label: "归档",
    disabled: (record) => record.status !== "approved",
    fields: [{ name: "note", label: "归档说明" }],
  },
];

// ---------------- 1. 变更总览 ----------------
export function OverviewSection({ data, loading, error, onRetry }: SectionProps) {
  const pending = data.changes.filter((item) =>
    ["submitted", "reviewing"].includes(item.status),
  ).length;
  return (
    <ResourceSection<ChangeRecord>
      title="变更总览"
      description={`变更 ${data.changes.length} 项，待审批 ${pending} 项，现场签证 ${data.visits.length} 项，费用测算 ${data.costs.length} 项，预警 ${data.warnings.length} 项。`}
      notice="变更审批不等同于合同补充协议签署，签证审核不等同于法定工程结算确认。"
      records={data.changes}
      columns={CHANGE_COLUMNS}
      emptyText="当前项目暂无变更记录"
      loading={loading}
      error={error}
      onRetry={onRetry}
    />
  );
}

// ---------------- 2. 变更申请 ----------------
export function ApplySection({ projectId, data, run, ...rest }: SectionProps) {
  return (
    <ResourceSection<ChangeRecord>
      title="变更申请"
      description="登记设计变更、技术变更、范围变更等申请，项目内编号唯一；草稿、退回与撤回状态可编辑。"
      records={data.changes}
      columns={CHANGE_COLUMNS}
      fields={CHANGE_FIELDS}
      createLabel="新增变更"
      emptyText="暂无变更申请"
      canEdit={isChangeEditable}
      create={(values) =>
        run(() => createChangeRecord(projectId, changePayload(values) as never))
      }
      update={(id, values) =>
        run(() => updateChangeRecord(projectId, id, changePayload(values) as never))
      }
      {...rest}
    />
  );
}

// ---------------- 3. 技术评估 ----------------
interface AssessmentRow {
  id: string;
  change_code: string;
  assessment_type: string;
  conclusion: string;
  risk_level: string;
  assessor: string;
  assessed_at: string;
}

export function AssessmentSection({ projectId, data, run, ...rest }: SectionProps) {
  const records = useMemo<AssessmentRow[]>(
    () =>
      data.assessments.map((item) => ({
        id: item.id,
        change_code:
          data.changes.find((change) => change.id === item.change_id)?.code ?? item.change_id,
        assessment_type: item.assessment_type,
        conclusion: item.conclusion,
        risk_level: item.risk_level,
        assessor: item.assessor,
        assessed_at: item.assessed_at,
      })),
    [data.assessments, data.changes],
  );
  return (
    <ResourceSection<AssessmentRow>
      title="技术评估"
      description="8 类评估记录只追加不覆盖；未完成必要评估的变更不得审批通过。"
      records={records}
      columns={[
        { key: "change_code", header: "变更编号" },
        {
          key: "assessment_type",
          header: "评估类别",
          render: (record) => labelOf(record.assessment_type),
        },
        { key: "conclusion", header: "评估结论" },
        {
          key: "risk_level",
          header: "风险等级",
          render: (record) => labelOf(record.risk_level),
        },
        { key: "assessor", header: "评估人" },
        { key: "assessed_at", header: "评估时间" },
      ]}
      fields={[
        { name: "change_id", label: "变更 ID", required: true },
        {
          name: "assessment_type",
          label: "评估类别",
          type: "select",
          options: ASSESSMENT_TYPE_OPTIONS,
          required: true,
        },
        { name: "conclusion", label: "评估结论", type: "textarea", required: true },
        { name: "impact_description", label: "影响说明", type: "textarea" },
        { name: "risk_level", label: "风险等级", type: "select", options: RISK_OPTIONS },
        { name: "recommendation", label: "建议措施", type: "textarea" },
        { name: "assessor", label: "评估人（留痕）" },
        { name: "document_id", label: "评估附件资料编号" },
      ]}
      createLabel="新增评估"
      emptyText="暂无评估记录"
      create={(values) => {
        const documentId = text(values, "document_id");
        return run(() =>
          createAssessment(projectId, text(values, "change_id"), {
            assessment_type: text(values, "assessment_type") as AssessmentType,
            conclusion: text(values, "conclusion"),
            impact_description: text(values, "impact_description"),
            risk_level: (text(values, "risk_level") || "low") as RiskLevel,
            recommendation: text(values, "recommendation"),
            assessor: text(values, "assessor"),
            attachments: documentId ? [{ document_id: documentId }] : [],
          }),
        );
      }}
      {...rest}
    />
  );
}

// ---------------- 4. 变更审批 ----------------
export function ApprovalSection({ projectId, data, run, ...rest }: SectionProps) {
  const records = useMemo(
    () => data.changes.filter((record) => record.status !== "draft"),
    [data.changes],
  );
  return (
    <ResourceSection<ChangeRecord>
      title="变更审批"
      description="状态机由后端强制：draft → submitted → reviewing → approved；退回后可修改并重新提交。"
      records={records}
      columns={[
        ...CHANGE_COLUMNS,
        {
          key: "assessments",
          header: "已评估类别",
          render: (record) => `${record.assessments.length}/8`,
        },
      ]}
      actions={CHANGE_ACTIONS}
      onAction={(action, record, values) =>
        run(() => changeAction(projectId, record.id, action.key, (values ?? {}) as never))
      }
      emptyText="暂无进入审批流程的变更"
      {...rest}
    />
  );
}

// ---------------- 5. 现场签证 ----------------
export function VisitSection({ projectId, data, run, ...rest }: SectionProps) {
  return (
    <ResourceSection<VisitRecord>
      title="现场签证"
      description="现场事件登记后发起签证申请；必须关联真实现场照片或资料才能提交。"
      records={data.visits}
      columns={VISIT_COLUMNS}
      fields={VISIT_FIELDS}
      createLabel="新增签证"
      emptyText="暂无现场签证"
      canEdit={isVisitEditable}
      create={(values) => run(() => createVisitRecord(projectId, visitPayload(values)))}
      update={(id, values) => run(() => updateVisitRecord(projectId, id, visitPayload(values)))}
      actions={VISIT_ACTIONS}
      onAction={(action, record, values) =>
        run(() => visitAction(projectId, record.id, action.key, (values ?? {}) as never))
      }
      {...rest}
    />
  );
}

// ---------------- 6. 现场核实 ----------------
export function VerifySection({ projectId, data, run, ...rest }: SectionProps) {
  const records = useMemo(
    () => data.visits.filter((record) => ["submitted", "verified", "reviewed"].includes(record.status)),
    [data.visits],
  );
  return (
    <ResourceSection<VisitRecord>
      title="现场核实"
      description="现场核实意见、核实人员与核实日期由后端留痕；费用审核与现场核实分别登记。"
      records={records}
      columns={[
        ...VISIT_COLUMNS,
        { key: "verifier", header: "核实人员" },
        { key: "verified_on", header: "核实日期" },
        { key: "review_opinion", header: "审核意见" },
      ]}
      actions={[
        {
          key: "verify",
          label: "现场核实",
          disabled: (record) => record.status !== "submitted",
          fields: [
            { name: "verify_opinion", label: "现场核实意见", type: "textarea", required: true },
            { name: "verifier", label: "核实人员", required: true },
            { name: "verified_on", label: "核实日期", type: "date" },
          ],
        },
        {
          key: "review",
          label: "费用审核",
          disabled: (record) => record.status !== "verified",
          fields: [
            { name: "review_opinion", label: "审核意见", type: "textarea", required: true },
          ],
        },
        {
          key: "approve",
          label: "审批通过",
          disabled: (record) => record.status !== "reviewed",
          fields: [{ name: "note", label: "审批意见" }],
        },
      ]}
      onAction={(action, record, values) =>
        run(() => visitAction(projectId, record.id, action.key, (values ?? {}) as never))
      }
      emptyText="暂无待核实的签证"
      {...rest}
    />
  );
}

// ---------------- 7. 工程量确认 ----------------
export function QuantitySection({ projectId, data, run, ...rest }: SectionProps) {
  return (
    <ResourceSection<QuantityRecord>
      title="工程量确认"
      description="合价由后端按 Decimal + ROUND_HALF_UP 计算；核实、审核、确认各生成新版本并保留历史。"
      records={data.quantities}
      columns={[
        { key: "code", header: "工程量编码" },
        { key: "version", header: "版本" },
        {
          key: "status",
          header: "状态",
          render: (record) => labelOf(record.status),
        },
        {
          key: "lines",
          header: "明细",
          render: (record) =>
            record.lines
              .map((line) => `${line.name} ${line.quantity}${line.unit}×${line.unit_price}`)
              .join("；"),
        },
        { key: "amount", header: "合价" },
        {
          key: "confirmed_quantities",
          header: "确认数量",
          render: (record) =>
            Object.entries(record.confirmed_quantities)
              .map(([code, value]) => `${code}=${value}`)
              .join("，") || "—",
        },
      ]}
      fields={[
        { name: "change_id", label: "关联变更 ID（与签证二选一）" },
        { name: "visit_id", label: "关联签证 ID（与变更二选一）" },
        {
          name: "lines",
          label: "工程量明细（编码|名称|单位|数量|单价）",
          type: "textarea",
          required: true,
          placeholder: "Q1|土方开挖|m3|12.345|520.50",
        },
      ]}
      createLabel="登记工程量"
      emptyText="暂无工程量记录"
      create={(values) =>
        run(() =>
          createQuantity(projectId, {
            change_id: optionalText(values, "change_id"),
            visit_id: optionalText(values, "visit_id"),
            lines: parseQuantityLines(text(values, "lines")),
          }),
        )
      }
      actions={[
        {
          key: "verify",
          label: "现场核实数量",
          disabled: (record) => record.status !== "draft",
          fields: [
            { name: "verified", label: "现场核实数量（编码=数量，逗号分隔）", required: true },
            { name: "verified_by", label: "核实人" },
          ],
        },
        {
          key: "review",
          label: "审核数量",
          disabled: (record) => record.status !== "verified",
          fields: [
            { name: "reviewed", label: "审核数量（编码=数量，逗号分隔）", required: true },
            { name: "review_note", label: "审核说明", type: "textarea" },
          ],
        },
        {
          key: "confirm",
          label: "确认工程量",
          disabled: (record) => record.status !== "reviewed",
          confirmText: "确认后按审核数量重算合价，确认继续？",
        },
      ]}
      onAction={(action, record, values) => {
        const payload = values ?? {};
        const body =
          action.key === "verify"
            ? {
                verified_quantities: parsePairs(text(payload, "verified")),
                verified_by: text(payload, "verified_by"),
              }
            : action.key === "review"
              ? {
                  reviewed_quantities: parsePairs(text(payload, "reviewed")),
                  review_note: text(payload, "review_note"),
                }
              : {};
        return run(() => quantityAction(projectId, record.id, action.key, body));
      }}
      {...rest}
    />
  );
}

// ---------------- 8. 费用测算 ----------------
export function CostSection({ projectId, data, run, ...rest }: SectionProps) {
  return (
    <ResourceSection<CostRecord>
      title="费用测算"
      description="税额与含税金额由后端计算；预计、审核、确认三类费用分别统计，互不混用。"
      notice="成本模块只读：同步成本仅生成待处理关联记录，不伪造成本已入账。"
      records={data.costs}
      columns={[
        { key: "code", header: "费用编号" },
        { key: "version", header: "版本" },
        { key: "status", header: "状态", render: (record) => labelOf(record.status) },
        { key: "increase_amount", header: "增加金额" },
        { key: "decrease_amount", header: "减少金额" },
        { key: "net_amount", header: "净额" },
        { key: "tax_rate", header: "税率" },
        { key: "tax_amount", header: "税额" },
        { key: "amount_with_tax", header: "含税金额" },
        { key: "estimated_cost", header: "预计费用" },
        { key: "reviewed_cost", header: "审核费用" },
        { key: "confirmed_cost", header: "确认费用" },
      ]}
      fields={[
        { name: "change_id", label: "关联变更 ID（与签证二选一）" },
        { name: "visit_id", label: "关联签证 ID" },
        { name: "contract_before_amount", label: "变更前合同金额", required: true },
        { name: "increase_amount", label: "变更增加金额" },
        { name: "decrease_amount", label: "变更减少金额" },
        { name: "visit_amount", label: "签证金额" },
        { name: "tax_rate", label: "税率（0~1）", required: true },
        { name: "estimated_cost", label: "预计费用", required: true },
        { name: "cost_subject_id", label: "成本科目 ID" },
        { name: "description", label: "费用说明", type: "textarea" },
        { name: "calculation_basis", label: "计算依据", type: "textarea" },
      ]}
      createLabel="新增费用测算"
      emptyText="暂无费用测算记录"
      create={(values) =>
        run(() =>
          createCost(projectId, {
            change_id: optionalText(values, "change_id"),
            visit_id: optionalText(values, "visit_id"),
            contract_before_amount: text(values, "contract_before_amount"),
            increase_amount: text(values, "increase_amount") || "0",
            decrease_amount: text(values, "decrease_amount") || "0",
            visit_amount: text(values, "visit_amount") || "0",
            tax_rate: text(values, "tax_rate"),
            estimated_cost: text(values, "estimated_cost"),
            cost_subject_id: optionalText(values, "cost_subject_id"),
            description: text(values, "description"),
            calculation_basis: text(values, "calculation_basis"),
          }),
        )
      }
      actions={[
        {
          key: "review",
          label: "费用审核",
          disabled: (record) => record.status !== "draft",
          fields: [{ name: "reviewed_cost", label: "审核费用", required: true }],
        },
        {
          key: "confirm",
          label: "确认费用",
          disabled: (record) => record.status !== "reviewed",
          fields: [{ name: "confirmed_cost", label: "确认费用", required: true }],
        },
      ]}
      onAction={(action, record, values) => {
        const payload = values ?? {};
        const field = action.key === "review" ? "reviewed_cost" : "confirmed_cost";
        return run(() => costAction(projectId, record.id, action.key, { [field]: text(payload, field) }));
      }}
      {...rest}
    />
  );
}

// ---------------- 9. 进度影响 ----------------
export function ImpactSection({ projectId, data, run, ...rest }: SectionProps) {
  return (
    <ResourceSection<ImpactRecord>
      title="进度影响"
      description="只记录影响与建议，延误天数由后端按日期差计算；未经审批不修改已发布施工计划。"
      records={data.impacts}
      columns={[
        { key: "code", header: "编号" },
        { key: "wbs_task_code", header: "WBS 任务" },
        { key: "original_start", header: "原计划开始" },
        { key: "original_finish", header: "原计划完成" },
        { key: "adjusted_start", header: "调整后开始" },
        { key: "adjusted_finish", header: "调整后完成" },
        { key: "delay_days", header: "预计延误天数" },
        {
          key: "critical_path",
          header: "关键线路影响",
          render: (record) => (record.critical_path ? "是" : "否"),
        },
      ]}
      fields={[
        { name: "change_id", label: "影响变更 ID", required: true },
        { name: "wbs_task_id", label: "影响 WBS 任务 ID", required: true },
        { name: "original_start", label: "原计划开始日期", type: "date", required: true },
        { name: "original_finish", label: "原计划完成日期", type: "date", required: true },
        { name: "adjusted_start", label: "调整后计划开始日期", type: "date", required: true },
        { name: "adjusted_finish", label: "调整后计划完成日期", type: "date", required: true },
        {
          name: "critical_path",
          label: "关键线路影响",
          type: "select",
          options: [
            { value: "true", label: "是" },
            { value: "false", label: "否" },
          ],
        },
        { name: "description", label: "进度影响说明", type: "textarea" },
        { name: "mitigation", label: "补救措施", type: "textarea" },
      ]}
      createLabel="登记进度影响"
      emptyText="暂无进度影响记录"
      create={(values) =>
        run(() =>
          createImpact(projectId, {
            change_id: text(values, "change_id"),
            wbs_task_id: text(values, "wbs_task_id"),
            original_start: text(values, "original_start"),
            original_finish: text(values, "original_finish"),
            adjusted_start: text(values, "adjusted_start"),
            adjusted_finish: text(values, "adjusted_finish"),
            critical_path: text(values, "critical_path") === "true",
            description: text(values, "description"),
            mitigation: text(values, "mitigation"),
          }),
        )
      }
      {...rest}
    />
  );
}

// ---------------- 10. 变更实施 ----------------
interface ImplementationRow {
  id: string;
  change_id: string;
  change_code: string;
  owner: string;
  start_date: string;
  finish_date: string | null;
  progress: number;
  status: string;
}

export function ImplementationSection({ projectId, data, run, ...rest }: SectionProps) {
  const records = useMemo<ImplementationRow[]>(
    () =>
      data.implementations.map((item) => ({
        id: item.id,
        change_id: item.change_id,
        change_code:
          data.changes.find((change) => change.id === item.change_id)?.code ?? item.change_id,
        owner: item.owner,
        start_date: item.start_date,
        finish_date: item.finish_date,
        progress: item.progress,
        status: item.status,
      })),
    [data.implementations, data.changes],
  );
  return (
    <ResourceSection<ImplementationRow>
      title="变更实施"
      description="审批通过不代表实施完成；实施完成须单独登记，并保留实施过程事件。"
      records={records}
      columns={[
        { key: "change_code", header: "变更编号" },
        { key: "owner", header: "实施负责人" },
        { key: "start_date", header: "实施开始日期" },
        { key: "finish_date", header: "实施完成日期" },
        { key: "progress", header: "实施进度", render: (record) => `${record.progress}%` },
        { key: "status", header: "状态", render: (record) => labelOf(record.status) },
      ]}
      fields={[
        { name: "change_id", label: "已批准变更 ID", required: true },
        { name: "owner", label: "实施负责人", required: true },
        { name: "start_date", label: "实施开始日期", type: "date", required: true },
        { name: "progress", label: "实施进度", type: "number" },
        { name: "description", label: "实施说明", type: "textarea" },
        { name: "document_id", label: "实施附件资料编号" },
      ]}
      createLabel="登记实施"
      emptyText="暂无实施记录"
      create={(values) => {
        const documentId = text(values, "document_id");
        return run(() =>
          startImplementation(projectId, text(values, "change_id"), {
            owner: text(values, "owner"),
            start_date: text(values, "start_date"),
            progress: Number(text(values, "progress") || 0),
            description: text(values, "description"),
            attachments: documentId ? [{ document_id: documentId }] : [],
          }),
        );
      }}
      actions={[
        {
          key: "update",
          label: "更新进度",
          disabled: (record) => record.status === "completed",
          fields: [
            { name: "progress", label: "实施进度", type: "number" },
            { name: "description", label: "实施说明", type: "textarea" },
          ],
        },
        {
          key: "complete",
          label: "完成确认",
          disabled: (record) => record.status === "completed",
          confirmText: "完成后变更状态将变为已实施，确认继续？",
          fields: [
            { name: "finish_date", label: "实施完成日期", type: "date", required: true },
            { name: "description", label: "完成说明", type: "textarea" },
          ],
        },
      ]}
      onAction={(action, record, values) => {
        const payload = values ?? {};
        if (action.key === "complete") {
          return run(() =>
            completeImplementation(projectId, record.change_id, {
              finish_date: text(payload, "finish_date"),
              description: text(payload, "description"),
            }),
          );
        }
        return run(() =>
          updateImplementation(projectId, record.change_id, {
            progress: Number(text(payload, "progress") || record.progress),
            description: text(payload, "description"),
          }),
        );
      }}
      {...rest}
    />
  );
}

// ---------------- 11. 关联资料与归档 ----------------
export function ArchiveSection({ projectId, data, run, focusChangeId, ...rest }: SectionProps) {
  const [check, setCheck] = useState<ArchiveCheck | null>(null);
  const [target, setTarget] = useState("");
  const [selectedId, setSelectedId] = useState("");
  const fallbackId = data.changes[0]?.id ?? "";
  const initialId = focusChangeId || fallbackId;
  const selected = data.changes.find((item) => item.id === selectedId);
  const deepLinkMissing = Boolean(
    focusChangeId && !data.changes.some((item) => item.id === focusChangeId),
  );
  useEffect(() => {
    setSelectedId(initialId);
  }, [initialId]);
  return (
    <div className="space-y-4">
      <ResourceSection<ChangeRecord>
        title="关联资料与归档"
        description="归档只引用资料模块中真实存在的档案；已归档记录展示完整资料清单与事件历史。"
        notice="关联资料为只读引用，不复制或伪造档案记录。"
        records={data.changes}
        columns={[
          { key: "code", header: "编号" },
          { key: "title", header: "标题" },
          {
            key: "attachments",
            header: "关联资料",
            render: (record) =>
              record.attachments.map((item) => item.document_code).join("；") || "无",
          },
          { key: "status", header: "状态", render: (record) => labelOf(record.status) },
          { key: "archived_at", header: "归档时间" },
        ]}
        actions={[
          {
            key: "archive",
            label: "归档",
            disabled: (record) => !["approved", "implemented"].includes(record.status),
            fields: [{ name: "note", label: "归档说明" }],
          },
        ]}
        onAction={(action, record, values) =>
          run(() => changeAction(projectId, record.id, action.key, (values ?? {}) as never))
        }
        emptyText="暂无变更记录"
        {...rest}
      />

      <section role="region" aria-label="变更关联资料" className="space-y-2 rounded-lg border p-4">
        <h2 className="text-lg font-semibold">变更关联资料</h2>
        <label className="grid gap-1 text-sm">
          <span>选择工程变更</span>
          <select
            aria-label="选择工程变更"
            className="rounded border bg-background px-2 py-1 text-sm"
            value={selectedId}
            onChange={(event) => setSelectedId(event.target.value)}
          >
            {data.changes.length === 0 ? <option value="">暂无变更记录</option> : null}
            {data.changes.map((item) => (
              <option key={item.id} value={item.id}>
                {item.code} {item.title}
              </option>
            ))}
          </select>
        </label>
        {deepLinkMissing ? (
          <p role="alert" className="text-sm text-destructive">
            {`未在当前项目找到指定的工程变更（${focusChangeId}）。`}
          </p>
        ) : null}
        {selected ? (
          <ChangeDocumentEvidenceCard
            key={selected.id}
            projectId={projectId}
            changeId={selected.id}
          />
        ) : null}
      </section>

      <section role="region" aria-label="归档完整性检查" className="space-y-2 rounded-lg border p-4">
        <h2 className="text-lg font-semibold">归档完整性检查</h2>
        <div className="flex flex-wrap items-end gap-2">
          <label className="flex flex-col gap-1 text-sm">
            <span className="text-muted-foreground">变更 ID</span>
            <input
              aria-label="归档检查变更 ID"
              className="rounded border bg-background px-2 py-1 text-sm"
              value={target}
              onChange={(event) => setTarget(event.target.value)}
            />
          </label>
          <button
            type="button"
            className="rounded border px-3 py-1 text-sm"
            disabled={!target || rest.saving}
            onClick={() =>
              void run(async () => {
                const envelope = await getArchiveCheck(projectId, target);
                setCheck(envelope.data);
              })
            }
          >
            检查
          </button>
        </div>
        {check ? (
          <ul className="space-y-1 text-sm">
            <li>{check.ready ? "资料齐全，可归档" : "资料不完整，暂不可归档"}</li>
            {check.items.map((item) => (
              <li key={item.key}>
                {item.label}：
                {item.present
                  ? item.documents.map((doc) => doc.document_code).join("；")
                  : "缺失"}
              </li>
            ))}
          </ul>
        ) : null}
      </section>

      <section role="region" aria-label="事件历史" className="space-y-2 rounded-lg border p-4">
        <h2 className="text-lg font-semibold">事件历史（只追加）</h2>
        {data.events.length === 0 ? (
          <p className="text-sm text-muted-foreground">暂无事件记录</p>
        ) : (
          <ol className="space-y-1 text-sm">
            {data.events.map((event) => (
              <li key={event.id}>
                #{event.seq} {event.action}：{event.from_status ?? "—"} → {event.to_status}
                （{event.operator}，{event.created_at}）{event.reason}
              </li>
            ))}
          </ol>
        )}
      </section>

      <section role="region" aria-label="成本待处理关联" className="space-y-2 rounded-lg border p-4">
        <h2 className="text-lg font-semibold">成本待处理关联（未入账）</h2>
        {data.costLinks.length === 0 ? (
          <p className="text-sm text-muted-foreground">暂无待处理关联</p>
        ) : (
          <ul className="space-y-1 text-sm">
            {data.costLinks.map((link) => (
              <li key={link.id}>
                {link.source_code} → {link.cost_subject_id ?? "未指定科目"}：{link.amount}（
                {labelOf(link.status)}）
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}

// ---------------- 12. 统计与预警 ----------------
interface WarningRow {
  id: string;
  kind: string;
  code: string;
  title: string;
  status: string;
  detail: string;
  days_overdue: number;
}

const STAT_ITEMS: readonly { key: keyof ChangeStatistics; label: string }[] = [
  { key: "total", label: "变更总数" },
  { key: "pending_approval", label: "待审批变更" },
  { key: "approved", label: "已批准变更" },
  { key: "implemented", label: "已实施变更" },
  { key: "increase_amount", label: "变更增加金额" },
  { key: "decrease_amount", label: "变更减少金额" },
  { key: "confirmed_visit_amount", label: "已确认签证金额" },
  { key: "estimated_cost", label: "预计费用" },
  { key: "reviewed_cost", label: "审核费用" },
  { key: "confirmed_cost", label: "已确认费用" },
  { key: "delay_days", label: "进度影响天数" },
  { key: "critical_path_count", label: "关键线路影响项" },
];

export function StatisticsSection({ projectId, data, run, ...rest }: SectionProps) {
  const [stats, setStats] = useState<ChangeStatistics | null>(null);
  const records = useMemo<WarningRow[]>(
    () => data.warnings.map((item) => ({ ...item, id: `${item.entity_type}-${item.entity_id}` })),
    [data.warnings],
  );
  return (
    <div className="space-y-4">
      <section role="region" aria-label="统计汇总" className="space-y-2 rounded-lg border p-4">
        <h2 className="text-lg font-semibold">统计汇总</h2>
        <p className="text-sm text-muted-foreground">
          统计全部来自实际业务记录：未审批变更不计入正式变更金额，未确认签证不计入确认金额。
        </p>
        <button
          type="button"
          className="rounded border px-3 py-1 text-sm"
          disabled={rest.saving}
          onClick={() =>
            void run(async () => {
              const envelope = await getChangeStatistics(projectId);
              setStats(envelope.data);
            })
          }
        >
          刷新统计
        </button>
        {stats ? (
          <dl className="grid grid-cols-2 gap-2 text-sm md:grid-cols-4">
            {STAT_ITEMS.map((item) => (
              <div key={item.key}>
                <dt className="text-muted-foreground">{item.label}</dt>
                <dd>{String(stats[item.key])}</dd>
              </div>
            ))}
            <div>
              <dt className="text-muted-foreground">签证总数</dt>
              <dd>{stats.visits.total}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">待核实签证</dt>
              <dd>{stats.visits.pending_verify}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">待审批签证</dt>
              <dd>{stats.visits.pending_approval}</dd>
            </div>
          </dl>
        ) : null}
      </section>

      <ResourceSection<WarningRow>
        title="预警事项"
        description="超期未处理、缺少附件、已批准未实施等事项从实际业务记录计算。"
        records={records}
        columns={[
          { key: "kind", header: "预警类型" },
          { key: "code", header: "编号" },
          { key: "title", header: "标题" },
          { key: "status", header: "状态", render: (record) => labelOf(record.status) },
          { key: "detail", header: "说明" },
          { key: "days_overdue", header: "超期天数" },
        ]}
        emptyText="当前无预警事项"
        {...rest}
      />
    </div>
  );
}

export const SECTION_COMPONENTS = {
  变更总览: OverviewSection,
  变更申请: ApplySection,
  技术评估: AssessmentSection,
  变更审批: ApprovalSection,
  现场签证: VisitSection,
  现场核实: VerifySection,
  工程量确认: QuantitySection,
  费用测算: CostSection,
  进度影响: ImpactSection,
  变更实施: ImplementationSection,
  关联资料与归档: ArchiveSection,
  统计与预警: StatisticsSection,
} as const;
