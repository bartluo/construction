/** 工程试验与检测管理 API 客户端。
 * 检测结果等数字字段后端返回字符串（DecimalText），前端只展示、不计算；
 * 表单输入一律以字符串提交，由后端统一 Decimal 校验与舍入。
 * 本模块不替代第三方检测机构；检测机构资质仅记录用户提供信息，不自动声称已完成官方核验。
 */

import { apiGetEnvelope, apiRequest, type ApiEnvelope } from "@/lib/api-client";

export type DecimalText = string;

export type PlanStatus = "active" | "cancelled";
export type SampleStatus =
  | "draft"
  | "sampled"
  | "submitted"
  | "testing"
  | "reported"
  | "cancelled"
  | "returned";
export type OrderStatus =
  | "draft"
  | "submitted"
  | "testing"
  | "reported"
  | "cancelled"
  | "returned";
export type ReportConclusion = "pass" | "fail" | "undetermined";
export type NonconformityStatus = "open" | "rechecking" | "closed";
export type TestStage =
  | "no_data"
  | "planned"
  | "sampled"
  | "submitted"
  | "testing"
  | "reported"
  | "failed";

export interface FileMeta {
  name: string;
  content_type: string;
  storage_key: string;
  size: number;
}

export interface StatusEvent {
  id: string;
  action: string;
  from_status: string | null;
  to_status: string;
  comment: string;
  operator: string;
  created_at: string;
}

export interface TestingPlan {
  id: string;
  project_id: string;
  plan_no: string;
  wbs_task_id: string | null;
  test_category: string;
  test_item: string;
  material_name: string;
  component: string;
  location: string;
  planned_sample_date: string | null;
  planned_submit_date: string | null;
  frequency: string;
  sample_quantity: DecimalText | null;
  responsible_team: string;
  responsible_unit: string;
  remark: string;
  status: PlanStatus;
  created_at: string;
  updated_at: string;
}

export interface StandardCategory {
  id: string;
  project_id: string;
  code: string;
  name: string;
  description: string;
  created_at: string;
  updated_at: string;
}

export interface TestStandard {
  id: string;
  project_id: string;
  code: string;
  name: string;
  category_id: string | null;
  parameters: string;
  unit: string;
  standard_desc: string;
  standard_no: string;
  standard_version: string;
  applicable_material: string;
  applicable_category: string;
  enabled: boolean;
  created_at: string;
  updated_at: string;
}

export interface SampleAttachment {
  id: string;
  file: FileMeta;
  note: string;
  created_at: string;
}

export interface Sample {
  id: string;
  project_id: string;
  sample_no: string;
  plan_id: string | null;
  sample_date: string;
  sample_location: string;
  sample_name: string;
  specification: string;
  batch_no: string;
  sample_quantity: DecimalText | null;
  unit: string;
  material_id: string | null;
  procurement_order_id: string | null;
  site_log_id: string | null;
  sample_note: string;
  status: SampleStatus;
  attachments: SampleAttachment[];
  events: StatusEvent[];
  created_at: string;
  updated_at: string;
}

export interface OrderSampleItem {
  id: string;
  sample_id: string;
  sample_name: string;
  specification: string;
  batch_no: string;
  sample_quantity: DecimalText | null;
  unit: string;
}

export interface SubmitOrder {
  id: string;
  project_id: string;
  order_no: string;
  agency_name: string;
  agency_qualification: string;
  order_date: string;
  items: OrderSampleItem[];
  test_items: string;
  test_parameters: string;
  submit_quantity: DecimalText | null;
  handler_name: string;
  handler_phone: string;
  submit_date: string | null;
  expected_report_date: string | null;
  remark: string;
  status: OrderStatus;
  attachments: SampleAttachment[];
  events: StatusEvent[];
  created_at: string;
  updated_at: string;
}

export interface ReportParameter {
  id: string;
  parameter: string;
  result_value: DecimalText | null;
  unit: string;
  standard_desc: string;
  conclusion: ReportConclusion;
}

export interface TestReport {
  id: string;
  project_id: string;
  report_no: string;
  order_id: string;
  sample_id: string;
  agency_name: string;
  report_date: string;
  test_item: string;
  parameters: ReportParameter[];
  conclusion: ReportConclusion;
  report_file: FileMeta | null;
  review_status: "pending" | "reviewed";
  remark: string;
  attachments: SampleAttachment[];
  events: StatusEvent[];
  created_at: string;
  updated_at: string;
}

export interface NonconformityEvent {
  id: string;
  action: string;
  status: NonconformityStatus;
  comment: string;
  operator: string;
  created_at: string;
}

export interface QualityIssueBrief {
  id: string;
  code: string;
  title: string;
  status: string;
}

export interface Nonconformity {
  id: string;
  project_id: string;
  report_id: string;
  reason: string;
  material_name: string;
  location: string;
  quality_issue_id: string | null;
  quality_issue: QualityIssueBrief | null;
  responsible_unit: string;
  measure: string;
  recheck_plan: string;
  recheck_result: string;
  recheck_conclusion: "" | "pass" | "fail";
  status: NonconformityStatus;
  events: NonconformityEvent[];
  created_at: string;
  updated_at: string;
}

export interface CategoryCount {
  name: string;
  total: number;
  pass_count: number;
  fail_count: number;
  undetermined_count: number;
}

export interface AgencyCount {
  name: string;
  total: number;
  pass_count: number;
  fail_count: number;
}

export interface MaterialCount {
  name: string;
  total: number;
  pass_count: number;
  fail_count: number;
}

export interface LocationCount {
  name: string;
  total: number;
  pass_count: number;
  fail_count: number;
}

export interface TimeCount {
  period: string;
  total: number;
  pass_count: number;
  fail_count: number;
}

export interface TestingStatistics {
  plan_count: number;
  pending_sample: number;
  pending_submit: number;
  testing_count: number;
  reported_count: number;
  pass_count: number;
  fail_count: number;
  overdue_count: number;
  open_nonconformity_count: number;
  by_category: CategoryCount[];
  by_agency: AgencyCount[];
  by_material: MaterialCount[];
  by_location: LocationCount[];
  by_time: TimeCount[];
  pass_rate: DecimalText | null;
  fail_rate: DecimalText | null;
  overdue: TestingPlan[];
  unreported: SubmitOrder[];
  nonconformity_open: Nonconformity[];
}

export interface TestingPageInfo {
  total: number;
  page: number;
  limit: number;
  total_pages: number;
  has_more: boolean;
  next_cursor: string | null;
}

export interface TestingListResult {
  items: TestingPlan[];
}

export interface TestingListQuery {
  test_category?: string;
  status?: string;
  search?: string;
  page?: number;
  limit?: number;
}

// 输入模型
export interface TestingPlanInput {
  plan_no?: string;
  project_id?: string;
  wbs_task_id?: string;
  test_category: string;
  test_item: string;
  material_name?: string;
  component?: string;
  location?: string;
  planned_sample_date?: string;
  planned_submit_date?: string;
  frequency?: string;
  sample_quantity?: DecimalText;
  responsible_team?: string;
  responsible_unit?: string;
  remark?: string;
}

export type TestingPlanPatch = Partial<TestingPlanInput>;

export interface StandardCategoryInput {
  code: string;
  name: string;
  description?: string;
}

export interface TestStandardInput {
  code: string;
  name: string;
  category_id?: string;
  parameters?: string;
  unit?: string;
  standard_desc?: string;
  standard_no?: string;
  standard_version?: string;
  applicable_material?: string;
  applicable_category?: string;
  enabled?: boolean;
}

export interface AttachmentInput {
  file_name?: string;
  content_type?: string;
  storage_key?: string;
  size?: number;
  note?: string;
}

export interface SampleInput {
  sample_no?: string;
  plan_id?: string;
  sample_date: string;
  sample_location?: string;
  sample_name: string;
  specification?: string;
  batch_no?: string;
  sample_quantity?: DecimalText;
  unit?: string;
  material_id?: string;
  procurement_order_id?: string;
  site_log_id?: string;
  sample_note?: string;
  attachments?: AttachmentInput[];
}

export type SamplePatch = Partial<SampleInput>;

export interface SampleItemInput {
  sample_id: string;
  sample_name?: string;
  specification?: string;
  batch_no?: string;
  sample_quantity?: DecimalText;
  unit?: string;
}

export interface SubmitOrderInput {
  order_no?: string;
  agency_name: string;
  agency_qualification?: string;
  order_date: string;
  items: SampleItemInput[];
  test_items?: string;
  test_parameters?: string;
  submit_quantity?: DecimalText;
  handler_name?: string;
  handler_phone?: string;
  submit_date?: string;
  expected_report_date?: string;
  remark?: string;
  attachments?: AttachmentInput[];
}

export type SubmitOrderPatch = Partial<SubmitOrderInput>;

export interface ReportParameterInput {
  parameter: string;
  result_value?: DecimalText;
  unit?: string;
  standard_desc?: string;
  conclusion?: ReportConclusion;
}

export interface TestReportInput {
  report_no?: string;
  order_id: string;
  sample_id: string;
  agency_name?: string;
  report_date: string;
  test_item?: string;
  parameters: ReportParameterInput[];
  conclusion?: ReportConclusion;
  report_file?: AttachmentInput;
  review_status?: "pending" | "reviewed";
  remark?: string;
  attachments?: AttachmentInput[];
}

export type TestReportPatch = Partial<TestReportInput>;

export interface NonconformityInput {
  report_id: string;
  reason: string;
  material_name?: string;
  location?: string;
  quality_issue_id?: string;
  responsible_unit?: string;
  measure?: string;
  recheck_plan?: string;
  recheck_result?: string;
  recheck_conclusion?: "" | "pass" | "fail";
}

export type NonconformityPatch = Partial<NonconformityInput>;

/** 实际 base 路径为 /api/v1/testing/{project_id}。 */
const testingPath = (projectId: string) => `/api/v1/testing/${encodeURIComponent(projectId)}`;

function query(params: Record<string, string | number | boolean | null | undefined>) {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== "") search.set(key, String(value));
  }
  const text = search.toString();
  return text ? `?${text}` : "";
}

function write<T>(path: string, method: "POST" | "PATCH" | "PUT" | "DELETE", body?: unknown) {
  return apiRequest<ApiEnvelope<T>>(path, { method, body });
}

// 统计
export function getTestingStatistics(projectId: string) {
  return apiGetEnvelope<TestingStatistics>(`${testingPath(projectId)}/statistics`);
}

// 检测计划
export function listTestingPlans(projectId: string, params: TestingListQuery = {}) {
  return apiGetEnvelope<TestingListResult>(
    `${testingPath(projectId)}/plans${query({
      test_category: params.test_category,
      status: params.status,
      search: params.search,
      page: params.page,
      limit: params.limit,
    })}`,
  );
}

export function getTestingPlan(projectId: string, planId: string) {
  return apiGetEnvelope<TestingPlan>(
    `${testingPath(projectId)}/plans/${encodeURIComponent(planId)}`,
  );
}

export function createTestingPlan(projectId: string, input: TestingPlanInput) {
  return write<TestingPlan>(`${testingPath(projectId)}/plans`, "POST", input);
}

export function updateTestingPlan(projectId: string, planId: string, patch: TestingPlanPatch) {
  return write<TestingPlan>(
    `${testingPath(projectId)}/plans/${encodeURIComponent(planId)}`,
    "PATCH",
    patch,
  );
}

export function cancelTestingPlan(projectId: string, planId: string, comment: string) {
  return write<TestingPlan>(
    `${testingPath(projectId)}/plans/${encodeURIComponent(planId)}/cancel`,
    "POST",
    { comment },
  );
}

// 分类
export function listCategories(projectId: string, params: { search?: string } = {}) {
  return apiGetEnvelope<{ items: StandardCategory[] }>(
    `${testingPath(projectId)}/categories${query({ search: params.search })}`,
  );
}

export function createCategory(projectId: string, input: StandardCategoryInput) {
  return write<StandardCategory>(`${testingPath(projectId)}/categories`, "POST", input);
}

// 标准
export function listStandards(
  projectId: string,
  params: { category_id?: string; enabled?: boolean; search?: string } = {},
) {
  return apiGetEnvelope<{ items: TestStandard[] }>(
    `${testingPath(projectId)}/standards${query({
      category_id: params.category_id,
      enabled: params.enabled,
      search: params.search,
    })}`,
  );
}

export function createStandard(projectId: string, input: TestStandardInput) {
  return write<TestStandard>(`${testingPath(projectId)}/standards`, "POST", input);
}

// 取样
export function listSamples(
  projectId: string,
  params: { status?: string; search?: string; page?: number; limit?: number } = {},
) {
  return apiGetEnvelope<{ items: Sample[] }>(
    `${testingPath(projectId)}/samples${query({
      status: params.status,
      search: params.search,
      page: params.page,
      limit: params.limit,
    })}`,
  );
}

export function getSample(projectId: string, sampleId: string) {
  return apiGetEnvelope<Sample>(`${testingPath(projectId)}/samples/${encodeURIComponent(sampleId)}`);
}

export function createSample(projectId: string, input: SampleInput) {
  return write<Sample>(`${testingPath(projectId)}/samples`, "POST", input);
}

export function updateSample(projectId: string, sampleId: string, patch: SamplePatch) {
  return write<Sample>(
    `${testingPath(projectId)}/samples/${encodeURIComponent(sampleId)}`,
    "PATCH",
    patch,
  );
}

export function advanceSample(
  projectId: string,
  sampleId: string,
  target: SampleStatus,
  comment: string,
) {
  return write<Sample>(
    `${testingPath(projectId)}/samples/${encodeURIComponent(sampleId)}/advance${query({
      target,
    })}`,
    "POST",
    { comment },
  );
}

// 委托
export function listOrders(
  projectId: string,
  params: { status?: string; search?: string; page?: number; limit?: number } = {},
) {
  return apiGetEnvelope<{ items: SubmitOrder[] }>(
    `${testingPath(projectId)}/orders${query({
      status: params.status,
      search: params.search,
      page: params.page,
      limit: params.limit,
    })}`,
  );
}

export function getOrder(projectId: string, orderId: string) {
  return apiGetEnvelope<SubmitOrder>(`${testingPath(projectId)}/orders/${encodeURIComponent(orderId)}`);
}

export function createOrder(projectId: string, input: SubmitOrderInput) {
  return write<SubmitOrder>(`${testingPath(projectId)}/orders`, "POST", input);
}

export function updateOrder(projectId: string, orderId: string, patch: SubmitOrderPatch) {
  return write<SubmitOrder>(
    `${testingPath(projectId)}/orders/${encodeURIComponent(orderId)}`,
    "PATCH",
    patch,
  );
}

export function advanceOrder(
  projectId: string,
  orderId: string,
  target: OrderStatus,
  comment: string,
) {
  return write<SubmitOrder>(
    `${testingPath(projectId)}/orders/${encodeURIComponent(orderId)}/advance${query({ target })}`,
    "POST",
    { comment },
  );
}

// 报告
export function listReports(
  projectId: string,
  params: { conclusion?: string; search?: string; page?: number; limit?: number } = {},
) {
  return apiGetEnvelope<{ items: TestReport[] }>(
    `${testingPath(projectId)}/reports${query({
      conclusion: params.conclusion,
      search: params.search,
      page: params.page,
      limit: params.limit,
    })}`,
  );
}

export function getReport(projectId: string, reportId: string) {
  return apiGetEnvelope<TestReport>(
    `${testingPath(projectId)}/reports/${encodeURIComponent(reportId)}`,
  );
}

export function createReport(projectId: string, input: TestReportInput) {
  return write<TestReport>(`${testingPath(projectId)}/reports`, "POST", input);
}

export function updateReport(projectId: string, reportId: string, patch: TestReportPatch) {
  return write<TestReport>(
    `${testingPath(projectId)}/reports/${encodeURIComponent(reportId)}`,
    "PATCH",
    patch,
  );
}

// 不合格
export function listNonconformities(
  projectId: string,
  params: { status?: string; page?: number; limit?: number } = {},
) {
  return apiGetEnvelope<{ items: Nonconformity[] }>(
    `${testingPath(projectId)}/nonconformities${query({
      status: params.status,
      page: params.page,
      limit: params.limit,
    })}`,
  );
}

export function getNonconformity(projectId: string, ncId: string) {
  return apiGetEnvelope<Nonconformity>(
    `${testingPath(projectId)}/nonconformities/${encodeURIComponent(ncId)}`,
  );
}

export function createNonconformity(projectId: string, input: NonconformityInput) {
  return write<Nonconformity>(`${testingPath(projectId)}/nonconformities`, "POST", input);
}

export function updateNonconformity(
  projectId: string,
  ncId: string,
  patch: NonconformityPatch,
) {
  return write<Nonconformity>(
    `${testingPath(projectId)}/nonconformities/${encodeURIComponent(ncId)}`,
    "PATCH",
    patch,
  );
}

export function startRecheck(projectId: string, ncId: string, comment: string) {
  return write<Nonconformity>(
    `${testingPath(projectId)}/nonconformities/${encodeURIComponent(ncId)}/start-recheck`,
    "POST",
    { comment },
  );
}

export function closeNonconformity(projectId: string, ncId: string, comment: string) {
  return write<Nonconformity>(
    `${testingPath(projectId)}/nonconformities/${encodeURIComponent(ncId)}/close`,
    "POST",
    { comment },
  );
}
