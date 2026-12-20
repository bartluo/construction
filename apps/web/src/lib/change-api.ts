/**
 * 工程变更与现场签证 API 客户端。
 *
 * 全部请求经统一 apiRequest 发出，复用信封解包、超时与错误归一化；
 * 金额与数量在后端以固定小数位字符串返回，前端只做展示，不参与计算。
 */

import { apiGetEnvelope, apiRequest, type ApiEnvelope } from "@/lib/api-client";

export type ChangeType =
  | "design"
  | "technical"
  | "scope"
  | "material"
  | "process"
  | "condition"
  | "owner"
  | "other";

export type ChangeStatus =
  | "draft"
  | "submitted"
  | "reviewing"
  | "approved"
  | "rejected"
  | "withdrawn"
  | "implemented"
  | "archived";

export type VisitStatus =
  | "draft"
  | "submitted"
  | "verified"
  | "reviewed"
  | "approved"
  | "rejected"
  | "withdrawn"
  | "archived";

export type Urgency = "low" | "normal" | "high" | "urgent";
export type RiskLevel = "low" | "medium" | "high";
export type AssessmentType =
  | "technical"
  | "construction"
  | "quality"
  | "safety"
  | "progress"
  | "cost"
  | "material"
  | "contract";
export type EventType =
  | "delay"
  | "site_condition"
  | "owner_instruction"
  | "design_gap"
  | "third_party"
  | "other";
export type MaterialStatus = "draft" | "verified" | "reviewed" | "confirmed";
export type CostStatus = "draft" | "estimated" | "reviewed" | "confirmed";

export const CHANGE_TYPE_OPTIONS = [
  { value: "design", label: "设计变更" },
  { value: "technical", label: "技术变更" },
  { value: "scope", label: "工程范围变更" },
  { value: "material", label: "材料替代" },
  { value: "process", label: "工艺变更" },
  { value: "condition", label: "施工条件变化" },
  { value: "owner", label: "业主指令" },
  { value: "other", label: "其他" },
] as const;

export const CHANGE_STATUS_OPTIONS = [
  { value: "draft", label: "草稿" },
  { value: "submitted", label: "已提交" },
  { value: "reviewing", label: "审核中" },
  { value: "approved", label: "已批准" },
  { value: "rejected", label: "已退回" },
  { value: "withdrawn", label: "已撤回" },
  { value: "implemented", label: "已实施" },
  { value: "archived", label: "已归档" },
] as const;

export const VISIT_STATUS_OPTIONS = [
  { value: "draft", label: "草稿" },
  { value: "submitted", label: "已提交" },
  { value: "verified", label: "已核实" },
  { value: "reviewed", label: "已审核" },
  { value: "approved", label: "已批准" },
  { value: "rejected", label: "已退回" },
  { value: "withdrawn", label: "已撤回" },
  { value: "archived", label: "已归档" },
] as const;

export const URGENCY_OPTIONS = [
  { value: "low", label: "低" },
  { value: "normal", label: "一般" },
  { value: "high", label: "高" },
  { value: "urgent", label: "紧急" },
] as const;

export const RISK_OPTIONS = [
  { value: "low", label: "低" },
  { value: "medium", label: "中" },
  { value: "high", label: "高" },
] as const;

export const ASSESSMENT_TYPE_OPTIONS = [
  { value: "technical", label: "技术评估" },
  { value: "construction", label: "施工组织影响" },
  { value: "quality", label: "质量影响" },
  { value: "safety", label: "安全影响" },
  { value: "progress", label: "进度影响" },
  { value: "cost", label: "成本影响" },
  { value: "material", label: "材料设备影响" },
  { value: "contract", label: "合同影响" },
] as const;

export const EVENT_TYPE_OPTIONS = [
  { value: "delay", label: "工期延误" },
  { value: "site_condition", label: "现场条件变化" },
  { value: "owner_instruction", label: "业主指令" },
  { value: "design_gap", label: "设计缺漏" },
  { value: "third_party", label: "第三方原因" },
  { value: "other", label: "其他" },
] as const;

export interface AttachmentInput {
  document_id: string;
  note?: string;
}

export interface AttachmentRef {
  document_id: string;
  document_code: string;
  document_name: string;
  note: string;
}

export interface StatusEvent {
  id: string;
  seq: number;
  entity_type: "change" | "visit" | "quantity" | "cost" | "impact" | "implementation";
  entity_id: string;
  action: string;
  from_status: string | null;
  to_status: string;
  operator: string;
  note: string;
  reason: string;
  created_at: string;
}

export interface ChangeRecord {
  id: string;
  project_id: string;
  code: string;
  title: string;
  change_type: ChangeType;
  wbs_task_id: string | null;
  wbs_task_code: string;
  wbs_task_name: string;
  schedule_plan_id: string | null;
  schedule_plan_code: string;
  contract_id: string | null;
  contract_code: string;
  subcontract_party_id: string | null;
  subcontract_party_code: string;
  subcontract_party_name: string;
  proposed_by_org: string;
  proposer: string;
  proposed_on: string;
  reason: string;
  original_design: string;
  revised_design: string;
  scope: string;
  affected_area: string;
  planned_start_date: string | null;
  urgency: Urgency;
  attachments: AttachmentRef[];
  note: string;
  status: ChangeStatus;
  assessments: string[];
  implemented: boolean;
  archived_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ChangeInput {
  code: string;
  title: string;
  change_type: ChangeType;
  wbs_task_id?: string | null;
  schedule_plan_id?: string | null;
  contract_id?: string | null;
  subcontract_party_id?: string | null;
  proposed_by_org?: string;
  proposer?: string;
  proposed_on: string;
  reason: string;
  original_design?: string;
  revised_design?: string;
  scope?: string;
  affected_area?: string;
  planned_start_date?: string | null;
  urgency?: Urgency;
  attachments?: AttachmentInput[];
  note?: string;
  operator?: string;
}

export type ChangePatch = Partial<Omit<ChangeInput, "code">> & { operator?: string };

export interface AssessmentRecord {
  id: string;
  project_id: string;
  change_id: string;
  assessment_type: AssessmentType;
  conclusion: string;
  impact_description: string;
  risk_level: RiskLevel;
  recommendation: string;
  assessor: string;
  assessed_at: string;
  attachments: AttachmentRef[];
  created_at: string;
}

export interface AssessmentInput {
  assessment_type: AssessmentType;
  conclusion: string;
  impact_description?: string;
  risk_level?: RiskLevel;
  recommendation?: string;
  assessor?: string;
  attachments?: AttachmentInput[];
}

export interface VisitRecord {
  id: string;
  project_id: string;
  code: string;
  event_date: string;
  event_location: string;
  event_type: EventType;
  event_description: string;
  responsible_party: string;
  change_id: string | null;
  change_code: string;
  contract_id: string | null;
  contract_code: string;
  subcontract_party_id: string | null;
  subcontract_party_code: string;
  subcontract_party_name: string;
  wbs_task_id: string | null;
  wbs_task_code: string;
  attachments: AttachmentRef[];
  applicant_org: string;
  applicant: string;
  applied_on: string | null;
  verify_opinion: string;
  verifier: string;
  verified_on: string | null;
  review_opinion: string;
  reviewed_by: string;
  reviewed_at: string | null;
  status: VisitStatus;
  archived_at: string | null;
  note: string;
  created_at: string;
  updated_at: string;
}

export interface VisitInput {
  code: string;
  event_date: string;
  event_location: string;
  event_type: EventType;
  event_description: string;
  responsible_party: string;
  change_id?: string | null;
  contract_id?: string | null;
  subcontract_party_id?: string | null;
  wbs_task_id?: string | null;
  attachments?: AttachmentInput[];
  applicant_org?: string;
  applicant?: string;
  applied_on?: string | null;
  note?: string;
  operator?: string;
}

export type VisitPatch = Partial<Omit<VisitInput, "code">> & { operator?: string };

export interface OperationInput {
  operator?: string;
  note?: string;
  reason?: string;
}

export interface QuantityLine {
  id: string;
  code: string;
  name: string;
  specification: string;
  unit: string;
  quantity: string;
  unit_price: string;
  amount: string;
  calculation_basis: string;
  location: string;
  work_date: string | null;
  contract_item_code: string;
}

export interface QuantityLineInput {
  code: string;
  name: string;
  specification?: string;
  unit: string;
  quantity: string;
  unit_price: string;
  calculation_basis?: string;
  location?: string;
  work_date?: string | null;
  contract_item_code?: string;
}

export interface QuantityRecord {
  id: string;
  project_id: string;
  code: string;
  version: number;
  change_id: string | null;
  visit_id: string | null;
  status: MaterialStatus;
  lines: QuantityLine[];
  verified_quantities: Record<string, string>;
  reviewed_quantities: Record<string, string>;
  confirmed_quantities: Record<string, string>;
  review_note: string;
  verified_by: string;
  verified_at: string | null;
  reviewed_by: string;
  reviewed_at: string | null;
  confirmed_by: string;
  confirmed_at: string | null;
  amount: string;
  created_at: string;
  updated_at: string;
}

export interface CostRecord {
  id: string;
  project_id: string;
  code: string;
  version: number;
  change_id: string | null;
  visit_id: string | null;
  status: CostStatus;
  contract_before_amount: string;
  increase_amount: string;
  decrease_amount: string;
  visit_amount: string;
  net_amount: string;
  tax_rate: string;
  tax_amount: string;
  amount_with_tax: string;
  estimated_cost: string;
  reviewed_cost: string | null;
  confirmed_cost: string | null;
  cost_subject_id: string | null;
  cost_subject_code: string;
  description: string;
  calculation_basis: string;
  reviewed_by: string;
  reviewed_at: string | null;
  confirmed_by: string;
  confirmed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface CostInput {
  change_id?: string | null;
  visit_id?: string | null;
  contract_before_amount: string;
  increase_amount: string;
  decrease_amount: string;
  visit_amount: string;
  tax_rate: string;
  estimated_cost: string;
  cost_subject_id?: string | null;
  description?: string;
  calculation_basis?: string;
  operator?: string;
}

export interface ImpactRecord {
  id: string;
  project_id: string;
  code: string;
  change_id: string;
  wbs_task_id: string;
  wbs_task_code: string;
  wbs_task_name: string;
  original_start: string;
  original_finish: string;
  adjusted_start: string;
  adjusted_finish: string;
  delay_days: number;
  start_delay_days: number;
  critical_path: boolean;
  description: string;
  mitigation: string;
  operator: string;
  created_at: string;
}

export interface ImpactInput {
  change_id: string;
  wbs_task_id: string;
  original_start: string;
  original_finish: string;
  adjusted_start: string;
  adjusted_finish: string;
  critical_path?: boolean;
  description?: string;
  mitigation?: string;
  operator?: string;
}

export interface ImplementationRecord {
  id: string;
  project_id: string;
  code: string;
  change_id: string;
  owner: string;
  start_date: string;
  finish_date: string | null;
  progress: number;
  status: "in_progress" | "completed";
  description: string;
  attachments: AttachmentRef[];
  checks: Record<string, unknown>[];
  created_at: string;
  updated_at: string;
}

export interface ImplementationInput {
  owner: string;
  start_date: string;
  progress?: number;
  description?: string;
  attachments?: AttachmentInput[];
  operator?: string;
}

export interface ImplementationCheckInput {
  check_date: string;
  quality_record_id?: string | null;
  safety_record_id?: string | null;
  conclusion?: string;
  operator?: string;
}

export interface CostLinkRecord {
  id: string;
  project_id: string;
  code: string;
  source_type: "change" | "visit";
  source_id: string;
  source_code: string;
  contract_id: string | null;
  amount: string;
  cost_subject_id: string | null;
  status: "pending";
  note: string;
  created_at: string;
}

export interface ArchiveItem {
  key: string;
  label: string;
  present: boolean;
  documents: AttachmentRef[];
}

export interface ArchiveCheck {
  change_id: string;
  ready: boolean;
  items: ArchiveItem[];
}

export interface VisitStatistics {
  total: number;
  pending_verify: number;
  pending_review: number;
  pending_approval: number;
  approved: number;
  archived: number;
  confirmed_amount: string;
}

export interface ChangeStatistics {
  total: number;
  draft: number;
  pending_approval: number;
  approved: number;
  implemented: number;
  archived: number;
  rejected: number;
  increase_amount: string;
  decrease_amount: string;
  approved_net_amount: string;
  estimated_cost: string;
  reviewed_cost: string;
  confirmed_cost: string;
  confirmed_visit_amount: string;
  delay_days: number;
  critical_path_count: number;
  by_type: Record<string, number>;
  by_contract: Record<string, number>;
  by_responsible_party: Record<string, number>;
  by_month: Record<string, number>;
  visits: VisitStatistics;
}

export interface ChangeWarning {
  kind:
    | "overdue_unhandled"
    | "missing_attachment"
    | "approved_not_implemented"
    | "assessment_incomplete"
    | "missing_quantity"
    | "pending_cost_link";
  entity_type: "change" | "visit";
  entity_id: string;
  code: string;
  title: string;
  status: string;
  detail: string;
  days_overdue: number;
}

export interface ChangeLink {
  module: string;
  module_label: string;
  record_id: string;
  record_code: string;
  record_name: string;
}

/** 工程变更详情回显的关联工程资料只读摘要；available=false 表示资料已缺失或不可读取。 */
export interface DocumentAttachmentSummary {
  document_id: string;
  document_code: string;
  document_name: string;
  category_name: string;
  status: string;
  archived: boolean;
  archived_date: string | null;
  attachment_count: number;
  note: string;
  available: boolean;
}

export interface ChangeDetail {
  change: ChangeRecord;
  visits: VisitRecord[];
  assessments: AssessmentRecord[];
  quantities: QuantityRecord[];
  costs: CostRecord[];
  impacts: ImpactRecord[];
  implementation: ImplementationRecord | null;
  links: ChangeLink[];
  events: StatusEvent[];
  cost_links: CostLinkRecord[];
  documents: DocumentAttachmentSummary[];
}

export interface ChangeSearchInput {
  keyword?: string;
  change_type?: ChangeType;
  status?: ChangeStatus;
  urgency?: Urgency;
  contract_id?: string;
  subcontract_party_id?: string;
  has_attachment?: boolean;
  proposed_from?: string;
  proposed_to?: string;
}

export interface VisitSearchInput {
  keyword?: string;
  status?: VisitStatus;
  event_type?: EventType;
  responsible_party?: string;
  has_attachment?: boolean;
  event_from?: string;
  event_to?: string;
}

export interface PageQuery {
  page?: number;
  limit?: number;
}

const changePath = (projectId: string) =>
  `/api/v1/projects/${encodeURIComponent(projectId)}/changes`;

function query(params: Record<string, string | number | boolean | undefined>): string {
  const search = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== "") search.set(key, String(value));
  });
  return search.size ? `?${search}` : "";
}

function write<T>(path: string, method: "POST" | "PATCH" | "DELETE", body?: unknown) {
  return apiRequest<ApiEnvelope<T>>(path, { method, body });
}

export function listChangeRecords(projectId: string, page: PageQuery = {}) {
  return apiGetEnvelope<ChangeRecord[]>(
    `${changePath(projectId)}${query({ page: page.page, limit: page.limit })}`,
  );
}

export function getChangeRecord(projectId: string, changeId: string) {
  return apiGetEnvelope<ChangeRecord>(`${changePath(projectId)}/${encodeURIComponent(changeId)}`);
}

export function getChangeDetail(projectId: string, changeId: string) {
  return apiGetEnvelope<ChangeDetail>(
    `${changePath(projectId)}/${encodeURIComponent(changeId)}/detail`,
  );
}

export function createChangeRecord(projectId: string, input: ChangeInput) {
  return write<ChangeRecord>(changePath(projectId), "POST", input);
}

export function updateChangeRecord(projectId: string, changeId: string, input: ChangePatch) {
  return write<ChangeRecord>(
    `${changePath(projectId)}/${encodeURIComponent(changeId)}`,
    "PATCH",
    input,
  );
}

export function deleteChangeRecord(projectId: string, changeId: string) {
  return write<ChangeRecord>(
    `${changePath(projectId)}/${encodeURIComponent(changeId)}`,
    "DELETE",
  );
}

export function searchChangeRecords(
  projectId: string,
  input: ChangeSearchInput,
  page: PageQuery = {},
) {
  return write<ChangeRecord[]>(
    `${changePath(projectId)}/search${query({ page: page.page, limit: page.limit })}`,
    "POST",
    input,
  );
}

export function changeAction(
  projectId: string,
  changeId: string,
  action: string,
  body: OperationInput = {},
) {
  return write<ChangeRecord>(
    `${changePath(projectId)}/${encodeURIComponent(changeId)}/${action}`,
    "POST",
    body,
  );
}

export function listAssessments(projectId: string, changeId: string) {
  return apiGetEnvelope<AssessmentRecord[]>(
    `${changePath(projectId)}/${encodeURIComponent(changeId)}/assessments`,
  );
}

export function createAssessment(
  projectId: string,
  changeId: string,
  input: AssessmentInput,
) {
  return write<AssessmentRecord>(
    `${changePath(projectId)}/${encodeURIComponent(changeId)}/assessments`,
    "POST",
    input,
  );
}

export function getArchiveCheck(projectId: string, changeId: string) {
  return apiGetEnvelope<ArchiveCheck>(
    `${changePath(projectId)}/${encodeURIComponent(changeId)}/archive-check`,
  );
}

export function listVisitRecords(projectId: string, page: PageQuery = {}) {
  return apiGetEnvelope<VisitRecord[]>(
    `${changePath(projectId)}/visits${query({ page: page.page, limit: page.limit })}`,
  );
}

export function searchVisitRecords(
  projectId: string,
  input: VisitSearchInput,
  page: PageQuery = {},
) {
  return write<VisitRecord[]>(
    `${changePath(projectId)}/visits/search${query({ page: page.page, limit: page.limit })}`,
    "POST",
    input,
  );
}

export function createVisitRecord(projectId: string, input: VisitInput) {
  return write<VisitRecord>(`${changePath(projectId)}/visits`, "POST", input);
}

export function updateVisitRecord(projectId: string, visitId: string, input: VisitPatch) {
  return write<VisitRecord>(
    `${changePath(projectId)}/visits/${encodeURIComponent(visitId)}`,
    "PATCH",
    input,
  );
}

export function visitAction(
  projectId: string,
  visitId: string,
  action: string,
  body: OperationInput | Record<string, unknown> = {},
) {
  return write<VisitRecord>(
    `${changePath(projectId)}/visits/${encodeURIComponent(visitId)}/${action}`,
    "POST",
    body,
  );
}

export function listQuantities(
  projectId: string,
  filters: { change_id?: string; visit_id?: string } & PageQuery = {},
) {
  return apiGetEnvelope<QuantityRecord[]>(
    `${changePath(projectId)}/quantities${query({ ...filters })}`,
  );
}

export function createQuantity(
  projectId: string,
  input: { change_id?: string | null; visit_id?: string | null; lines: QuantityLineInput[] },
) {
  return write<QuantityRecord>(`${changePath(projectId)}/quantities`, "POST", input);
}

export function quantityAction(
  projectId: string,
  quantityId: string,
  action: string,
  body: Record<string, unknown> = {},
) {
  return write<QuantityRecord>(
    `${changePath(projectId)}/quantities/${encodeURIComponent(quantityId)}/${action}`,
    "POST",
    body,
  );
}

export function listCosts(
  projectId: string,
  filters: { change_id?: string; visit_id?: string } & PageQuery = {},
) {
  return apiGetEnvelope<CostRecord[]>(
    `${changePath(projectId)}/costs${query({ ...filters })}`,
  );
}

export function createCost(projectId: string, input: CostInput) {
  return write<CostRecord>(`${changePath(projectId)}/costs`, "POST", input);
}

export function costAction(
  projectId: string,
  costId: string,
  action: string,
  body: Record<string, unknown> = {},
) {
  return write<CostRecord>(
    `${changePath(projectId)}/costs/${encodeURIComponent(costId)}/${action}`,
    "POST",
    body,
  );
}

export function listImpacts(projectId: string, page: PageQuery = {}) {
  return apiGetEnvelope<ImpactRecord[]>(
    `${changePath(projectId)}/impacts${query({ page: page.page, limit: page.limit })}`,
  );
}

export function createImpact(projectId: string, input: ImpactInput) {
  return write<ImpactRecord>(`${changePath(projectId)}/impacts`, "POST", input);
}

export function getImplementation(projectId: string, changeId: string) {
  return apiGetEnvelope<ImplementationRecord | null>(
    `${changePath(projectId)}/${encodeURIComponent(changeId)}/implementation`,
  );
}

export function startImplementation(
  projectId: string,
  changeId: string,
  input: ImplementationInput,
) {
  return write<ImplementationRecord>(
    `${changePath(projectId)}/${encodeURIComponent(changeId)}/implementation`,
    "POST",
    input,
  );
}

export function updateImplementation(
  projectId: string,
  changeId: string,
  input: Partial<ImplementationInput>,
) {
  return write<ImplementationRecord>(
    `${changePath(projectId)}/${encodeURIComponent(changeId)}/implementation`,
    "PATCH",
    input,
  );
}

export function addImplementationCheck(
  projectId: string,
  changeId: string,
  input: ImplementationCheckInput,
) {
  return write<ImplementationRecord>(
    `${changePath(projectId)}/${encodeURIComponent(changeId)}/implementation/checks`,
    "POST",
    input,
  );
}

export function completeImplementation(
  projectId: string,
  changeId: string,
  input: { finish_date: string; description?: string; operator?: string },
) {
  return write<ImplementationRecord>(
    `${changePath(projectId)}/${encodeURIComponent(changeId)}/implementation/complete`,
    "POST",
    input,
  );
}

export function listChangeEvents(projectId: string) {
  return apiGetEnvelope<StatusEvent[]>(`${changePath(projectId)}/events`);
}

export function listCostLinks(projectId: string) {
  return apiGetEnvelope<CostLinkRecord[]>(`${changePath(projectId)}/cost-links`);
}

export function getChangeStatistics(projectId: string) {
  return apiGetEnvelope<ChangeStatistics>(`${changePath(projectId)}/statistics`);
}

export function getChangeWarnings(projectId: string) {
  return apiGetEnvelope<ChangeWarning[]>(`${changePath(projectId)}/warnings`);
}
