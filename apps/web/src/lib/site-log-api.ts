/** 施工日志与现场日报 API 客户端。数量、温度等数字字段由后端返回字符串（DecimalText），前端只展示、不计算；表单输入一律以字符串提交。 */

import {
  apiGetEnvelope,
  apiRequest,
  type ApiEnvelope,
  type SiteLogDocumentSummary,
  type SiteLogSafetyInspection,
  type SiteLogSafetyIssue,
  type SiteLogSubcontractRecord,
} from "@/lib/api-client";

export type {
  SiteLogDocumentSummary,
  SiteLogSafetyInspection,
  SiteLogSafetyIssue,
  SiteLogSubcontractRecord,
} from "@/lib/api-client";

export type DecimalText = string;

export type SiteLogStatus = "draft" | "submitted" | "returned" | "archived";

export interface WorkItem {
  id: string;
  wbs_task_id: string | null;
  construction_location: string;
  process: string;
  content: string;
  planned_quantity: DecimalText | null;
  actual_quantity: DecimalText | null;
  unit: string;
  completion: string;
  construction_team: string;
  remark: string;
}

export interface LaborRecord {
  id: string;
  labor_company: string;
  team: string;
  company_id: string | null;
  team_id: string | null;
  trade: string;
  attendance_count: number;
  working_count: number;
  absence_count: number;
  work_content: string;
  remark: string;
}

export interface EquipmentRecord {
  id: string;
  equipment_id: string | null;
  equipment_name: string;
  equipment_no: string;
  usage_location: string;
  machine_shift: string | null;
  usage_hours: DecimalText | null;
  work_status: string;
  fault_status: string;
  remark: string;
}

export interface MaterialUseRecord {
  id: string;
  material_id: string | null;
  material_name: string;
  specification: string;
  used_quantity: DecimalText | null;
  unit: string;
  usage_location: string;
  wbs_task_id: string | null;
  remark: string;
}

export interface QualitySafetyRecord {
  id: string;
  quality_check: string;
  quality_issue_desc: string;
  quality_rectify: string;
  quality_issue_id: string | null;
  safety_check: string;
  safety_hazard_desc: string;
  safety_rectify: string;
  safety_issue_id: string | null;
  emergency_events: string;
}

export interface CoordinationRecord {
  id: string;
  coordination_items: string;
  design_issue: string;
  construction_obstacle: string;
  weather_impact: string;
  work_stop: boolean;
  stop_reason: string;
  days_affected: DecimalText | null;
  hours_affected: DecimalText | null;
  responsible_unit: string;
  handling_suggestion: string;
  follow_up_status: string;
}

export interface SiteLogAttachment {
  id: string;
  category: "photo" | "record" | "inspection" | "other";
  file: {
    name: string;
    content_type: string;
    storage_key: string;
    size: number;
  };
  note: string;
  status: string;
  created_at: string;
}

export interface StatusEvent {
  id: string;
  action: "create" | "submit" | "return" | "archive";
  from_status: string | null;
  to_status: string;
  comment: string;
  operator: string;
  created_at: string;
}

export interface WbsTaskBrief {
  id: string;
  code: string;
  name: string;
  level: number;
  status: string;
  planned_start: string | null;
  planned_end: string | null;
}

export interface SiteLogTestingSample {
  sample_id: string;
  sample_no: string;
  sample_date: string;
  sample_name: string;
  specification: string;
  batch_no: string;
  sample_quantity: DecimalText | null;
  unit: string;
  sample_location: string;
  material_id: string | null;
  procurement_order_id: string | null;
  status: string;
  sample_note: string;
}

export interface SiteLog {
  id: string;
  project_id: string;
  log_no: string;
  log_date: string;
  weekday: string;
  weather: string;
  temperature: string | null;
  construction_location: string;
  construction_team: string;
  title: string;
  overview: string;
  supervisor_note: string;
  status: SiteLogStatus;
  wbs_task_ids: string[];
  wbs_tasks: WbsTaskBrief[];
  testing_samples: SiteLogTestingSample[];
  safety_inspections?: SiteLogSafetyInspection[];
  safety_issues?: SiteLogSafetyIssue[];
  work_items: WorkItem[];
  labor_records: LaborRecord[];
  equipment_records: EquipmentRecord[];
  material_records: MaterialUseRecord[];
  quality_safety: QualitySafetyRecord[];
  coordination: CoordinationRecord[];
  attachments: SiteLogAttachment[];
  events: StatusEvent[];
  created_at: string;
  updated_at: string;
}

export interface SiteLogDetail extends SiteLog {
  safety_inspections: SiteLogSafetyInspection[];
  safety_issues: SiteLogSafetyIssue[];
  subcontract_records: SiteLogSubcontractRecord[];
  documents: SiteLogDocumentSummary[];
}

export interface SiteLogStatistics {
  total: number;
  draft: number;
  submitted: number;
  returned: number;
  archived: number;
  by_date: Array<{ log_date: string; count: number }>;
  by_team: Array<{ team: string; count: number }>;
  by_location: Array<{ location: string; count: number }>;
  labor_trend: Array<{ log_date: string; value: number }>;
  equipment_trend: Array<{ log_date: string; value: number }>;
  material_summary: Array<{
    material_name: string;
    unit: string;
    total_quantity: DecimalText;
    count: number;
  }>;
  stop_count: number;
  abnormal_count: number;
}

export interface SiteLogPageInfo {
  total: number;
  page: number;
  limit: number;
  total_pages: number;
  has_more: boolean;
  next_cursor: string | null;
}

/** 列表响应：data.items 为日志数组，分页信息位于信封的 page 字段。 */
export interface SiteLogListResult {
  items: SiteLog[];
}

export interface SiteLogListQuery {
  log_date?: string;
  status?: string;
  search?: string;
  page?: number;
  limit?: number;
}

export interface SiteLogInput {
  log_date: string;
  weather: string;
  temperature?: string;
  construction_location: string;
  construction_team?: string;
  title: string;
  overview?: string;
  supervisor_note?: string;
}

export type SiteLogPatch = Partial<SiteLogInput>;

export interface WorkItemInput {
  wbs_task_id?: string;
  construction_location?: string;
  process?: string;
  content?: string;
  planned_quantity?: DecimalText;
  actual_quantity?: DecimalText;
  unit?: string;
  completion?: string;
  construction_team?: string;
  remark?: string;
}

export interface LaborInput {
  labor_company?: string;
  team?: string;
  company_id?: string | null;
  team_id?: string | null;
  trade?: string;
  attendance_count?: number;
  working_count?: number;
  absence_count?: number;
  work_content?: string;
  remark?: string;
}

export interface EquipmentInput {
  equipment_id?: string;
  equipment_name?: string;
  equipment_no?: string;
  usage_location?: string;
  machine_shift?: string;
  usage_hours?: DecimalText;
  work_status?: string;
  fault_status?: string;
  remark?: string;
}

export interface MaterialUseInput {
  material_id?: string;
  material_name?: string;
  specification?: string;
  used_quantity?: DecimalText;
  unit?: string;
  usage_location?: string;
  wbs_task_id?: string | null;
  remark?: string;
}

export interface QualitySafetyInput {
  quality_check?: string;
  quality_issue_desc?: string;
  quality_rectify?: string;
  quality_issue_id?: string;
  safety_check?: string;
  safety_hazard_desc?: string;
  safety_rectify?: string;
  safety_issue_id?: string;
  emergency_events?: string;
}

export interface CoordinationInput {
  coordination_items?: string;
  design_issue?: string;
  construction_obstacle?: string;
  weather_impact?: string;
  work_stop?: boolean;
  stop_reason?: string;
  days_affected?: DecimalText;
  hours_affected?: DecimalText;
  responsible_unit?: string;
  handling_suggestion?: string;
  follow_up_status?: string;
}

export interface AttachmentInput {
  category: "photo" | "record" | "inspection" | "other";
  file_name: string;
  content_type: string;
  storage_key: string;
  size: number;
  note?: string;
}

/** 实际 base 路径为 /api/v1/site-logs/{project_id}，无需 projects 前缀。 */
const siteLogPath = (projectId: string) =>
  `/api/v1/site-logs/${encodeURIComponent(projectId)}`;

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

export function listSiteLogs(projectId: string, params: SiteLogListQuery = {}) {
  return apiGetEnvelope<SiteLogListResult>(
    `${siteLogPath(projectId)}/logs${query({
      log_date: params.log_date,
      status: params.status,
      search: params.search,
      page: params.page,
      limit: params.limit,
    })}`,
  );
}

export function getSiteLog(projectId: string, logId: string) {
  return apiGetEnvelope<SiteLogDetail>(
    `${siteLogPath(projectId)}/logs/${encodeURIComponent(logId)}`,
  );
}

export function createSiteLog(projectId: string, input: SiteLogInput) {
  return write<SiteLog>(`${siteLogPath(projectId)}/logs`, "POST", input);
}

export function updateSiteLog(projectId: string, logId: string, patch: SiteLogPatch) {
  return write<SiteLog>(
    `${siteLogPath(projectId)}/logs/${encodeURIComponent(logId)}`,
    "PATCH",
    patch,
  );
}

export function linkSiteLogWbsTasks(projectId: string, logId: string, taskIds: string[]) {
  return write<SiteLog>(
    `${siteLogPath(projectId)}/logs/${encodeURIComponent(logId)}/wbs-tasks`,
    "POST",
    { task_ids: taskIds },
  );
}

export function unlinkSiteLogWbsTask(projectId: string, logId: string, taskId: string) {
  return write<SiteLog>(
    `${siteLogPath(projectId)}/logs/${encodeURIComponent(logId)}/wbs-tasks/${encodeURIComponent(taskId)}`,
    "DELETE",
  );
}

export function submitSiteLog(projectId: string, logId: string, comment: string) {
  return write<SiteLog>(
    `${siteLogPath(projectId)}/logs/${encodeURIComponent(logId)}/submit`,
    "POST",
    { comment },
  );
}

export function returnSiteLog(projectId: string, logId: string, comment: string) {
  return write<SiteLog>(
    `${siteLogPath(projectId)}/logs/${encodeURIComponent(logId)}/return`,
    "POST",
    { comment },
  );
}

export function archiveSiteLog(projectId: string, logId: string, comment: string) {
  return write<SiteLog>(
    `${siteLogPath(projectId)}/logs/${encodeURIComponent(logId)}/archive`,
    "POST",
    { comment },
  );
}

export function addWorkItem(projectId: string, logId: string, input: WorkItemInput) {
  return write<WorkItem>(
    `${siteLogPath(projectId)}/logs/${encodeURIComponent(logId)}/work-items`,
    "POST",
    input,
  );
}

export function removeWorkItem(projectId: string, logId: string, itemId: string) {
  return write<WorkItem>(
    `${siteLogPath(projectId)}/logs/${encodeURIComponent(logId)}/work-items/${encodeURIComponent(
      itemId,
    )}`,
    "DELETE",
  );
}

export function setLaborRecords(projectId: string, logId: string, inputs: LaborInput[]) {
  return write<LaborRecord[]>(
    `${siteLogPath(projectId)}/logs/${encodeURIComponent(logId)}/labor-records`,
    "PUT",
    inputs,
  );
}

export function setEquipmentRecords(projectId: string, logId: string, inputs: EquipmentInput[]) {
  return write<EquipmentRecord[]>(
    `${siteLogPath(projectId)}/logs/${encodeURIComponent(logId)}/equipment-records`,
    "PUT",
    inputs,
  );
}

export function setMaterialRecords(projectId: string, logId: string, inputs: MaterialUseInput[]) {
  return write<MaterialUseRecord[]>(
    `${siteLogPath(projectId)}/logs/${encodeURIComponent(logId)}/material-records`,
    "PUT",
    inputs,
  );
}

export function setQualitySafety(projectId: string, logId: string, input: QualitySafetyInput) {
  return write<QualitySafetyRecord>(
    `${siteLogPath(projectId)}/logs/${encodeURIComponent(logId)}/quality-safety`,
    "PUT",
    input,
  );
}

export function setCoordination(projectId: string, logId: string, input: CoordinationInput) {
  return write<CoordinationRecord>(
    `${siteLogPath(projectId)}/logs/${encodeURIComponent(logId)}/coordination`,
    "PUT",
    input,
  );
}

export function addAttachment(projectId: string, logId: string, input: AttachmentInput) {
  return write<SiteLogAttachment>(
    `${siteLogPath(projectId)}/logs/${encodeURIComponent(logId)}/attachments`,
    "POST",
    input,
  );
}

export function removeAttachment(projectId: string, logId: string, attachmentId: string) {
  return write<SiteLogAttachment>(
    `${siteLogPath(projectId)}/logs/${encodeURIComponent(
      logId,
    )}/attachments/${encodeURIComponent(attachmentId)}`,
    "DELETE",
  );
}

export function getSiteLogStatistics(projectId: string) {
  return apiGetEnvelope<SiteLogStatistics>(`${siteLogPath(projectId)}/statistics`);
}
