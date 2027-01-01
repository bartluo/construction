/**
 * 统一 API Client。
 * - Base URL 仅来自构建期环境变量，不硬编码生产地址；
 * - 统一超时与错误结构，解析后端 { error, request_id } 约定；
 * - 支持 GET/POST/PUT/PATCH/DELETE，并透传 X-Request-Id 以便前后端关联日志。
 */

export interface ApiErrorBody {
  error?: {
    code?: string;
    message?: string;
    details?: Array<Record<string, string>>;
  };
  request_id?: string;
}

export class ApiClientError extends Error {
  readonly status: number;
  readonly code: string;
  readonly requestId?: string;

  constructor(status: number, code: string, message: string, requestId?: string) {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
    this.code = code;
    this.requestId = requestId;
  }
}

export interface ApiClientOptions {
  baseUrl?: string;
  timeoutMs?: number;
}

export type ApiMethod = "GET" | "POST" | "PUT" | "PATCH" | "DELETE";

export interface ApiRequestOptions extends ApiClientOptions {
  method?: ApiMethod;
  body?: unknown;
  headers?: Record<string, string>;
  requestId?: string;
  signal?: AbortSignal;
}

const DEFAULT_TIMEOUT_MS = 8000;

const DEFAULT_ERROR_CODE: Record<number, string> = {
  400: "VALIDATION_ERROR",
  401: "UNAUTHENTICATED",
  403: "PERMISSION_DENIED",
  404: "NOT_FOUND",
  409: "CONFLICT",
  422: "BUSINESS_RULE_VIOLATED",
  429: "RATE_LIMITED",
  500: "INTERNAL_ERROR",
  503: "SERVICE_UNAVAILABLE",
};

export function getApiBaseUrl(): string {
  return process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "") ?? "";
}

/**
 * 生成请求 ID。优先使用 crypto.randomUUID，测试环境或旧浏览器下降级。
 */
export function createRequestId(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `req-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
}

export async function apiRequest<T>(
  path: string,
  options: ApiRequestOptions = {},
): Promise<T> {
  const baseUrl = options.baseUrl ?? getApiBaseUrl();
  const method = options.method ?? "GET";
  const requestId = options.requestId ?? createRequestId();
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), options.timeoutMs ?? DEFAULT_TIMEOUT_MS);
  const abortFromCaller = () => controller.abort();
  options.signal?.addEventListener("abort", abortFromCaller);

  try {
    const response = await fetch(`${baseUrl}${path}`, {
      method,
      headers: {
        Accept: "application/json",
        "X-Request-Id": requestId,
        ...(options.body === undefined ? {} : { "Content-Type": "application/json" }),
        ...options.headers,
      },
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
      signal: controller.signal,
    });

    if (!response.ok) {
      const body = (await response.json().catch(() => ({}))) as ApiErrorBody;
      throw new ApiClientError(
        response.status,
        body.error?.code ?? DEFAULT_ERROR_CODE[response.status] ?? "HTTP_ERROR",
        body.error?.message ?? `请求失败：${response.status}`,
        body.request_id ?? requestId,
      );
    }

    return (await response.json()) as T;
  } catch (error) {
    if (error instanceof ApiClientError) {
      throw error;
    }
    if (error instanceof DOMException && error.name === "AbortError") {
      throw new ApiClientError(408, "TIMEOUT", "API 请求超时", requestId);
    }
    throw new ApiClientError(502, "NETWORK_ERROR", "无法连接 API 服务", requestId);
  } finally {
    clearTimeout(timer);
    options.signal?.removeEventListener("abort", abortFromCaller);
  }
}

export function apiGet<T>(path: string, options: ApiClientOptions = {}): Promise<T> {
  return apiRequest<T>(path, { ...options, method: "GET" });
}

/**
 * 统一成功响应信封（docs/engineering/10_API_CONVENTIONS.md）：
 * 单个资源 `{ data, request_id }`，列表额外带 `page`。
 */
export interface ApiEnvelope<T> {
  data: T;
  request_id?: string;
  page?: {
    next_cursor?: string | null;
    limit?: number;
    has_more?: boolean;
    page?: number;
    total?: number;
    total_pages?: number;
  };
}

/**
 * 读取成功信封并解包 data。结构不符时抛出 INVALID_RESPONSE，
 * 不猜测、不补全、不返回伪造数据。
 */
export async function apiGetEnvelope<T>(
  path: string,
  options: Omit<ApiRequestOptions, "method" | "body"> = {},
): Promise<ApiEnvelope<T>> {
  const body = await apiGet<unknown>(path, options);
  if (body === null || typeof body !== "object" || !("data" in body)) {
    const requestId =
      typeof body === "object" && body !== null && "request_id" in body
        ? String((body as { request_id?: unknown }).request_id)
        : undefined;
    throw new ApiClientError(502, "INVALID_RESPONSE", "响应结构不符合 API 约定", requestId);
  }
  return body as ApiEnvelope<T>;
}

/**
 * 将未知异常归一为 ApiClientError，供 UI 统一处理。
 */
export function toApiClientError(error: unknown): ApiClientError {
  if (error instanceof ApiClientError) {
    return error;
  }
  const message = error instanceof Error ? error.message : "未知错误";
  return new ApiClientError(500, "INTERNAL_ERROR", message);
}

export interface ApiErrorDescription {
  title: string;
  description: string;
  requestId?: string;
}

/**
 * 401/403/404/500 等状态的统一用户提示。仅做展示，不改变后端授权结果。
 */
export function describeApiError(error: unknown): ApiErrorDescription {
  const apiError = toApiClientError(error);

  switch (apiError.status) {
    case 401:
      return {
        title: "未登录或登录已失效",
        description: "请重新登录后再访问该功能。",
        requestId: apiError.requestId,
      };
    case 403:
      return {
        title: "没有访问权限",
        description: "当前账号缺少所需权限或数据范围，如需开通请联系管理员。",
        requestId: apiError.requestId,
      };
    case 404:
      return {
        title: "资源不存在",
        description: "请求的资源不存在，或当前账号无权查看。",
        requestId: apiError.requestId,
      };
    case 500:
      return {
        title: "服务内部错误",
        description: "服务端处理失败，请稍后重试；若持续出现请凭请求 ID 联系管理员。",
        requestId: apiError.requestId,
      };
    case 502:
    case 408:
      return {
        title: "无法连接服务",
        description: "网络不可达或服务未启动，请稍后重试。",
        requestId: apiError.requestId,
      };
    default:
      return {
        title: "请求失败",
        description: apiError.message,
        requestId: apiError.requestId,
      };
  }
}

export interface Project {
  id: string;
  code: string;
  name: string;
  status: string;
  start_date: string | null;
  end_date: string | null;
  description: string | null;
}

export type ProjectInput = Pick<Project, "code" | "name" | "status" | "start_date" | "end_date" | "description">;

export interface ProjectMember {
  id: string;
  name: string;
  role: string;
  status: string;
}

export type ProjectMemberInput = Pick<ProjectMember, "name" | "role" | "status">;

const projectPath = (id: string) => `/api/v1/projects/${encodeURIComponent(id)}`;
const memberPath = (projectId: string) => `${projectPath(projectId)}/members`;

export function listProjects(query: { search?: string; status?: string; page: number; limit: number }) {
  const params = new URLSearchParams({ page: String(query.page), limit: String(query.limit) });
  if (query.search) params.set("search", query.search);
  if (query.status) params.set("status", query.status);
  return apiGetEnvelope<Project[]>(`/api/v1/projects?${params}`);
}

export function getProject(id: string) {
  return apiGetEnvelope<Project>(projectPath(id));
}

export function createProject(input: ProjectInput) {
  return apiRequest<ApiEnvelope<Project>>("/api/v1/projects", { method: "POST", body: input });
}

export function updateProject(id: string, input: ProjectInput) {
  return apiRequest<ApiEnvelope<Project>>(projectPath(id), { method: "PATCH", body: input });
}

export function listProjectMembers(projectId: string, search = "") {
  const params = new URLSearchParams();
  if (search) params.set("search", search);
  return apiGetEnvelope<ProjectMember[]>(`${memberPath(projectId)}${params.size ? `?${params}` : ""}`);
}

export function addProjectMember(projectId: string, input: ProjectMemberInput) {
  return apiRequest<ApiEnvelope<ProjectMember>>(memberPath(projectId), { method: "POST", body: input });
}

export function updateProjectMember(projectId: string, memberId: string, input: Pick<ProjectMemberInput, "role" | "status">) {
  return apiRequest<ApiEnvelope<ProjectMember>>(`${memberPath(projectId)}/${encodeURIComponent(memberId)}`, { method: "PATCH", body: input });
}

export function removeProjectMember(projectId: string, memberId: string) {
  return apiRequest<ApiEnvelope<unknown>>(`${memberPath(projectId)}/${encodeURIComponent(memberId)}`, { method: "DELETE" });
}

/** 施工进度与 WBS 任务。数据由后端内存仓储提供，服务重启即丢失。 */
export type TaskStatus = "not_started" | "in_progress" | "paused" | "completed";

export const TASK_STATUS_LABELS: Record<TaskStatus, string> = {
  not_started: "未开始",
  in_progress: "进行中",
  paused: "已暂停",
  completed: "已完成",
};

export interface SiteLogEvidenceBrief {
  id: string;
  log_no: string;
  log_date: string | null;
  construction_location: string;
  title: string;
  overview: string;
  status: string;
}

export interface ChangeEvidenceBrief {
  id: string;
  code: string;
  title: string;
  change_type: string;
  status: string;
}

export interface VisitEvidenceBrief {
  id: string;
  code: string;
  event_type: string;
  event_description: string;
  status: string;
}

export interface MaterialUsageBrief {
  id: string;
  material_name: string;
  specification: string;
  used_quantity: number | null;
  unit: string;
  usage_location: string;
  log_no: string;
  log_date: string | null;
}

export interface WbsTask {
  id: string;
  project_id: string;
  code: string;
  name: string;
  parent_id: string | null;
  level: number;
  order_index: number;
  planned_start: string | null;
  planned_end: string | null;
  actual_start: string | null;
  actual_end: string | null;
  planned_percent: number;
  actual_percent: number;
  status: TaskStatus;
  owner: string;
  note: string;
  site_log_ids: string[];
  site_logs: SiteLogEvidenceBrief[];
  material_usages: MaterialUsageBrief[];
  created_at: string;
  updated_at: string;
}

export type WbsTaskInput = Pick<
  WbsTask,
  | "code"
  | "name"
  | "parent_id"
  | "planned_start"
  | "planned_end"
  | "actual_start"
  | "actual_end"
  | "planned_percent"
  | "actual_percent"
  | "status"
  | "owner"
  | "note"
>;

export type WbsTaskPatch = Partial<WbsTaskInput>;

export interface ProgressUpdateInput {
  actual_percent?: number;
  status?: TaskStatus;
  actual_start?: string | null;
  actual_end?: string | null;
  note?: string;
  site_log_ids?: string[];
  change_record_ids?: string[];
  visit_record_ids?: string[];
}

export interface ProgressEntry {
  task_id: string;
  code: string;
  name: string;
  parent_id: string | null;
  level: number;
  status: TaskStatus;
  owner: string;
  planned_percent: number;
  actual_percent: number;
  planned_start: string | null;
  planned_end: string | null;
  actual_start: string | null;
  actual_end: string | null;
  effective_percent: number;
  lagging: boolean;
  variance: number;
}

export interface ProjectProgress {
  project_id: string;
  as_of: string;
  total: number;
  not_started: number;
  in_progress: number;
  paused: number;
  completed: number;
  actual_percent: number;
  planned_percent: number;
  variance: number;
  lagging_count: number;
  lagging_tasks: ProgressEntry[];
  tasks: ProgressEntry[];
  rule: string;
}

export interface ProgressRecord {
  id: string;
  project_id: string;
  task_id: string;
  task_code: string;
  changed_at: string;
  before_percent: number;
  after_percent: number;
  before_status: TaskStatus;
  after_status: TaskStatus;
  before_actual_start: string | null;
  after_actual_start: string | null;
  before_actual_end: string | null;
  after_actual_end: string | null;
  note: string;
  site_log_ids: string[];
  site_logs: SiteLogEvidenceBrief[];
  change_record_ids: string[];
  change_records: ChangeEvidenceBrief[];
  visit_record_ids: string[];
  visit_records: VisitEvidenceBrief[];
}

const wbsPath = (projectId: string) => `${projectPath(projectId)}/wbs`;
const taskPath = (projectId: string, taskId: string) =>
  `${wbsPath(projectId)}/${encodeURIComponent(taskId)}`;

export function listWbsTasks(projectId: string) {
  return apiGetEnvelope<WbsTask[]>(wbsPath(projectId));
}

export function getWbsTask(projectId: string, taskId: string) {
  return apiGetEnvelope<WbsTask>(taskPath(projectId, taskId));
}

export function createWbsTask(projectId: string, input: WbsTaskInput) {
  return apiRequest<ApiEnvelope<WbsTask>>(wbsPath(projectId), { method: "POST", body: input });
}

export function updateWbsTask(projectId: string, taskId: string, input: WbsTaskPatch) {
  return apiRequest<ApiEnvelope<WbsTask>>(taskPath(projectId, taskId), {
    method: "PATCH",
    body: input,
  });
}

export function deleteWbsTask(projectId: string, taskId: string) {
  return apiRequest<ApiEnvelope<{ deleted: boolean; removed_tasks: number }>>(
    taskPath(projectId, taskId),
    { method: "DELETE" },
  );
}

export function moveWbsTask(projectId: string, taskId: string, orderIndex: number) {
  return apiRequest<ApiEnvelope<WbsTask>>(
    `${taskPath(projectId, taskId)}/move?order_index=${orderIndex}`,
    { method: "POST" },
  );
}

export function recordTaskProgress(projectId: string, taskId: string, input: ProgressUpdateInput) {
  return apiRequest<ApiEnvelope<WbsTask>>(`${taskPath(projectId, taskId)}/progress`, {
    method: "POST",
    body: input,
  });
}

export function getProjectProgress(projectId: string) {
  return apiGetEnvelope<ProjectProgress>(`${projectPath(projectId)}/progress`);
}

export function listProgressHistory(projectId: string, taskId?: string) {
  const params = new URLSearchParams();
  if (taskId) params.set("task_id", taskId);
  const suffix = params.size ? `?${params}` : "";
  return apiGetEnvelope<ProgressRecord[]>(`${projectPath(projectId)}/progress/history${suffix}`);
}

export interface HealthResponse {
  status: string;
  app?: string;
  env?: string;
  version?: string;
}

export interface ReadinessResponse {
  status: string;
  dependencies: Record<string, string>;
}

/**
 * 存活探针：GET /api/v1/health/live（后端不可用时抛出 ApiClientError）。
 */
export async function fetchHealth(options?: ApiClientOptions): Promise<HealthResponse> {
  const envelope = await apiGetEnvelope<HealthResponse>("/api/v1/health/live", options);
  return envelope.data;
}

/**
 * 就绪探针：GET /api/v1/health/ready。
 * 依赖不可用时后端返回 503，此处如实抛错，不伪造"已就绪"。
 */
export async function fetchReadiness(options?: ApiClientOptions): Promise<ReadinessResponse> {
  const envelope = await apiGetEnvelope<ReadinessResponse>("/api/v1/health/ready", options);
  return envelope.data;
}

// ---------------- 成本管理（运行时内存，重启即丢失） ----------------
export type BudgetStatus = "draft" | "approved" | "closed";
export type ContractStatus = "draft" | "active" | "completed" | "terminated";
export type ExpenseStatus = "draft" | "confirmed" | "cancelled";
export type SubjectType =
  | "labor"
  | "material"
  | "machine"
  | "subcontract"
  | "labor_service"
  | "measure"
  | "overhead"
  | "other";

/** 后端金额以字符串形式返回精确 Decimal，前端仅用于展示与提交，不做浮点累计。 */
export interface CostBudget {
  id: string;
  project_id: string;
  name: string;
  code: string;
  total_amount: string;
  currency: string;
  compiled_on: string;
  description: string;
  status: BudgetStatus;
  created_at: string;
  updated_at: string;
}

export interface CostBudgetInput {
  name: string;
  code: string;
  total_amount: string;
  currency?: string;
  compiled_on: string;
  description?: string;
  status?: BudgetStatus;
}

export interface CostSubject {
  id: string;
  project_id: string;
  code: string;
  name: string;
  subject_type: SubjectType;
  parent_id: string | null;
  level: number;
  description: string;
  is_active: boolean;
  budget_amount: string;
  created_at: string;
  updated_at: string;
}

export interface CostSubjectNode extends CostSubject {
  children: CostSubjectNode[];
}

export interface CostSubjectInput {
  code: string;
  name: string;
  subject_type: SubjectType;
  parent_id?: string | null;
  description?: string;
  is_active?: boolean;
  budget_amount?: string;
}

export interface CostContract {
  id: string;
  project_id: string;
  code: string;
  name: string;
  contract_type: string;
  counterparty: string;
  original_amount: string;
  confirmed_change_amount: string;
  current_amount: string;
  signed_on: string;
  status: ContractStatus;
  note: string;
  created_at: string;
  updated_at: string;
}

export interface CostContractInput {
  code: string;
  name: string;
  contract_type: string;
  counterparty?: string;
  original_amount: string;
  signed_on: string;
  status?: ContractStatus;
  note?: string;
}

export interface CostContractChange {
  id: string;
  project_id: string;
  contract_id: string;
  contract_code: string;
  before_amount: string;
  change_amount: string;
  after_amount: string;
  changed_on: string;
  description: string;
  confirmed: boolean;
  created_at: string;
}

export interface CostContractChangeInput {
  amount: string;
  changed_on: string;
  description?: string;
  confirmed?: boolean;
}

export interface CostExpenseCorrection {
  id: string;
  project_id: string;
  expense_id: string;
  expense_code: string;
  before_amount: string;
  corrected_amount: string;
  reason: string;
  corrected_at: string;
}

export interface CostExpense {
  id: string;
  project_id: string;
  code: string;
  subject_id: string;
  subject_name: string;
  contract_id: string | null;
  name: string;
  amount: string;
  spent_on: string;
  payee: string;
  handler: string;
  description: string;
  status: ExpenseStatus;
  confirmed_at: string | null;
  corrected_at: string | null;
  created_at: string;
  updated_at: string;
  corrections: CostExpenseCorrection[];
}

export interface CostExpenseInput {
  subject_id: string;
  contract_id?: string | null;
  name: string;
  amount: string;
  spent_on: string;
  payee?: string;
  handler?: string;
  description?: string;
}

export interface CostExpenseFilters {
  status?: ExpenseStatus | "";
  subject_id?: string;
  contract_id?: string;
  date_from?: string;
  date_to?: string;
}

export interface CostSummary {
  project_id: string;
  currency: string;
  budget_total: string;
  subject_budget_total: string;
  contract_current_total: string;
  confirmed_expense_total: string;
  unconfirmed_expense_total: string;
  remaining_budget: string;
  execution_rate: string;
  budget_count: number;
  contract_count: number;
  expense_count: number;
  rule: string;
  currency_rule?: string;
}

export interface SubjectBreakdown {
  subject_id: string;
  subject_code: string;
  subject_name: string;
  budget_amount: string;
  confirmed_amount: string;
  draft_amount: string;
  variance: string;
  over_budget: boolean;
}

export interface ContractBreakdown {
  contract_id: string;
  contract_code: string;
  contract_name: string;
  current_amount: string;
  confirmed_amount: string;
  remaining_amount: string;
  over_contract: boolean;
}

export interface MonthBreakdown {
  month: string;
  confirmed_amount: string;
  draft_amount: string;
}

export interface CostAnalysis extends CostSummary {
  by_subject: SubjectBreakdown[];
  by_contract: ContractBreakdown[];
  by_month: MonthBreakdown[];
}

export type CostAlertKind =
  | "near_budget"
  | "over_budget"
  | "subject_over_budget"
  | "contract_overrun"
  | "budget_missing";

export interface CostAlert {
  kind: CostAlertKind;
  level: "info" | "warning" | "danger";
  scope: string;
  target_id: string | null;
  message: string;
  execution_rate: string | null;
}

export interface CostAlertReport {
  project_id: string;
  near_limit_percent: string;
  alerts: CostAlert[];
  rule: string;
}

function costPath(projectId: string): string {
  return `${projectPath(projectId)}/cost`;
}

function queryString(params: Record<string, string | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value) search.set(key, value);
  }
  return search.size ? `?${search}` : "";
}

export function listCostBudgets(projectId: string) {
  return apiGetEnvelope<CostBudget[]>(`${costPath(projectId)}/budgets?limit=100`);
}

export function createCostBudget(projectId: string, body: CostBudgetInput) {
  return apiRequest<CostBudget>(`${costPath(projectId)}/budgets`, { method: "POST", body });
}

export function updateCostBudget(
  projectId: string,
  budgetId: string,
  body: Partial<CostBudgetInput>,
) {
  return apiRequest<CostBudget>(`${costPath(projectId)}/budgets/${budgetId}`, {
    method: "PATCH",
    body,
  });
}

export function listCostSubjects(projectId: string) {
  return apiGetEnvelope<CostSubjectNode[]>(`${costPath(projectId)}/subjects?tree=true`);
}

export function createCostSubject(projectId: string, body: CostSubjectInput) {
  return apiRequest<CostSubject>(`${costPath(projectId)}/subjects`, { method: "POST", body });
}

export function updateCostSubject(
  projectId: string,
  subjectId: string,
  body: Partial<CostSubjectInput>,
) {
  return apiRequest<CostSubject>(`${costPath(projectId)}/subjects/${subjectId}`, {
    method: "PATCH",
    body,
  });
}

export function seedDefaultCostSubjects(projectId: string) {
  return apiRequest<CostSubject[]>(`${costPath(projectId)}/subjects/seed-defaults`, {
    method: "POST",
  });
}

export function listCostContracts(projectId: string) {
  return apiGetEnvelope<CostContract[]>(`${costPath(projectId)}/contracts?limit=100`);
}

export function createCostContract(projectId: string, body: CostContractInput) {
  return apiRequest<CostContract>(`${costPath(projectId)}/contracts`, { method: "POST", body });
}

export function listCostContractChanges(projectId: string, contractId: string) {
  return apiGetEnvelope<CostContractChange[]>(
    `${costPath(projectId)}/contracts/${contractId}/changes?limit=100`,
  );
}

export function createCostContractChange(
  projectId: string,
  contractId: string,
  body: CostContractChangeInput,
) {
  return apiRequest<CostContractChange>(
    `${costPath(projectId)}/contracts/${contractId}/changes`,
    { method: "POST", body },
  );
}

export function listCostExpenses(projectId: string, filters: CostExpenseFilters = {}) {
  const suffix = queryString({ ...filters, limit: "100" });
  return apiGetEnvelope<CostExpense[]>(`${costPath(projectId)}/expenses${suffix}`);
}

export function createCostExpense(projectId: string, body: CostExpenseInput) {
  return apiRequest<CostExpense>(`${costPath(projectId)}/expenses`, { method: "POST", body });
}

export function confirmCostExpense(projectId: string, expenseId: string) {
  return apiRequest<CostExpense>(`${costPath(projectId)}/expenses/${expenseId}/confirm`, {
    method: "POST",
  });
}

export function cancelCostExpense(projectId: string, expenseId: string) {
  return apiRequest<CostExpense>(`${costPath(projectId)}/expenses/${expenseId}/cancel`, {
    method: "POST",
  });
}

export function correctCostExpense(
  projectId: string,
  expenseId: string,
  body: { corrected_amount: string; reason: string },
) {
  return apiRequest<CostExpense>(`${costPath(projectId)}/expenses/${expenseId}/corrections`, {
    method: "POST",
    body,
  });
}

export function getCostSummary(projectId: string) {
  return apiGetEnvelope<CostSummary>(`${costPath(projectId)}/summary`);
}

export function getCostAnalysis(projectId: string) {
  return apiGetEnvelope<CostAnalysis>(`${costPath(projectId)}/analysis`);
}

export function getCostAlerts(projectId: string) {
  return apiGetEnvelope<CostAlertReport>(`${costPath(projectId)}/alerts`);
}

// ---------------- 人工费成本支出 WBS 分摊（P1-INTEGRATION-021，运行时内存，重启即丢失） ----------------
export type LaborAllocationStatus =
  | "allocatable"
  | "partial"
  | "fully_allocated"
  | "not_allocatable";

export interface LaborAllocationExpenseRow {
  expense_id: string;
  expense_code: string;
  expense_name: string;
  subject_id: string;
  subject_code: string;
  subject_name: string;
  expense_amount: string;
  allocated_amount: string;
  remaining_amount: string;
  allocation_count: number;
  status: LaborAllocationStatus;
  status_label: string;
  allocatable: boolean;
  reason: string;
  spent_on: string;
  labor_conversion_id: string | null;
  wage_id: string | null;
  wage_code: string | null;
  source_changed: boolean;
  source_changed_reason: string;
}

export interface LaborAllocationRecord {
  id: string;
  project_id: string;
  request_id: string;
  expense_id: string;
  expense_code: string;
  expense_name: string;
  expense_amount: string;
  subject_id: string;
  subject_code: string;
  subject_name: string;
  wbs_task_id: string;
  wbs_task_code: string;
  wbs_task_name: string;
  amount: string;
  note: string;
  labor_conversion_id: string | null;
  wage_id: string | null;
  wage_code: string | null;
  source_fingerprint: string;
  source_changed: boolean;
  source_changed_reason: string;
  created_at: string;
}

export interface LaborAllocationExpenseDetail {
  expense: LaborAllocationExpenseRow;
  records: LaborAllocationRecord[];
  amount_rule: string;
  status_rule: string;
  boundary: string;
}

export interface WbsLaborCostLine {
  allocation_id: string;
  expense_id: string;
  expense_code: string;
  expense_name: string;
  subject_id: string;
  subject_code: string;
  subject_name: string;
  amount: string;
  note: string;
  wage_id: string | null;
  wage_code: string | null;
  labor_conversion_id: string | null;
  source_changed: boolean;
  created_at: string;
}

export interface WbsLaborCostSummary {
  project_id: string;
  wbs_task_id: string;
  wbs_task_code: string;
  wbs_task_name: string;
  actual_labor_cost: string;
  line_count: number;
  lines: WbsLaborCostLine[];
  parent_id: string | null;
  level: number;
  direct_labor_cost: string;
  descendant_labor_cost: string;
  total_labor_cost: string;
  direct_allocation_count: number;
  descendant_allocation_count: number;
  total_allocation_count: number;
  amount_rule: string;
  boundary: string;
}

export interface WbsLaborCostTree {
  project_id: string;
  nodes: WbsLaborCostSummary[];
  project_labor_cost: string;
  valid_allocation_count: number;
  source_changed_amount: string;
  source_changed_count: number;
  total_rule: string;
  amount_rule: string;
  boundary: string;
}

export interface ProjectLaborAllocationSummary {
  project_id: string;
  confirmed_labor_expense_amount: string;
  allocated_amount: string;
  unallocated_amount: string;
  allocation_count: number;
  expenses: LaborAllocationExpenseRow[];
  tasks: WbsLaborCostSummary[];
  amount_rule: string;
  status_rule: string;
  boundary: string;
}

export interface LaborAllocationInput {
  expense_id: string;
  wbs_task_id: string;
  amount: string;
  request_id: string;
  note?: string;
}

export interface LaborAllocationResult {
  record: LaborAllocationRecord;
  idempotent_replay: boolean;
}

function laborAllocationPath(projectId: string): string {
  return `${projectPath(projectId)}/labor-cost-allocations`;
}

export function listLaborAllocationExpenses(projectId: string) {
  return apiGetEnvelope<LaborAllocationExpenseRow[]>(`${laborAllocationPath(projectId)}/expenses`);
}

export function getLaborAllocationExpense(projectId: string, expenseId: string) {
  return apiGetEnvelope<LaborAllocationExpenseDetail>(
    `${laborAllocationPath(projectId)}/expenses/${encodeURIComponent(expenseId)}`,
  );
}

export function getWbsLaborCost(projectId: string, taskId: string) {
  return apiGetEnvelope<WbsLaborCostSummary>(
    `${laborAllocationPath(projectId)}/tasks/${encodeURIComponent(taskId)}`,
  );
}

export function getLaborCostTree(projectId: string) {
  return apiGetEnvelope<WbsLaborCostTree>(`${laborAllocationPath(projectId)}/tree`);
}

export function getLaborAllocationSummary(projectId: string) {
  return apiGetEnvelope<ProjectLaborAllocationSummary>(
    `${laborAllocationPath(projectId)}/summary`,
  );
}

/** WBS 项目实际成本综合树（P1-INTEGRATION-023）：材料净额 + 有效人工费，只读查询。 */
export interface ActualCostMaterialLine {
  allocation_id: string;
  site_log_id: string;
  log_no: string;
  log_date: string;
  usage_record_id: string;
  movement_id: string;
  allocation_source_id: string;
  material_id: string;
  material_code: string;
  material_name: string;
  specification: string;
  unit: string;
  category_name: string;
  quantity: string;
  unit_price: string;
  tax_rate: string;
  amount: string;
  reversed_quantity: string;
  reversed_amount: string;
  net_amount: string;
  price_source: string;
  order_code: string;
  order_line_id: string;
  receipt_id: string;
  procurement_receipt_id: string;
  reversal_count: number;
  created_at: string;
}

export interface ActualCostLaborLine {
  allocation_id: string;
  expense_id: string;
  expense_code: string;
  expense_name: string;
  subject_code: string;
  subject_name: string;
  amount: string;
  note: string;
  wage_id: string | null;
  wage_code: string | null;
  labor_conversion_id: string | null;
  status: "valid" | "source_changed";
  counted: boolean;
  source_changed_reason: string;
  created_at: string;
}

export interface ActualCostSubcontractLine {
  allocation_id: string;
  expense_id: string;
  expense_code: string;
  expense_name: string;
  subject_code: string;
  subject_name: string;
  amount: string;
  spent_on: string;
  payee: string;
  corrected: boolean;
  allocation_record_id: string;
  allocation_operation: "allocate" | "reallocate";
  created_at: string;
}

export interface ActualCostNode {
  wbs_task_id: string;
  wbs_task_code: string;
  wbs_task_name: string;
  parent_id: string | null;
  level: number;
  direct_material_cost: string;
  descendant_material_cost: string;
  total_material_cost: string;
  direct_material_count: number;
  descendant_material_count: number;
  total_material_count: number;
  direct_labor_cost: string;
  descendant_labor_cost: string;
  total_labor_cost: string;
  direct_labor_count: number;
  descendant_labor_count: number;
  total_labor_count: number;
  direct_subcontract_cost: string;
  descendant_subcontract_cost: string;
  total_subcontract_cost: string;
  direct_subcontract_count: number;
  descendant_subcontract_count: number;
  total_subcontract_count: number;
  direct_actual_cost: string;
  descendant_actual_cost: string;
  total_actual_cost: string;
  source_changed_labor_count: number;
  source_changed_labor_amount: string;
  material_lines: ActualCostMaterialLine[];
  labor_lines: ActualCostLaborLine[];
  subcontract_lines: ActualCostSubcontractLine[];
}

export interface ActualCostTree {
  project_id: string;
  project_material_cost: string;
  project_labor_cost: string;
  project_subcontract_cost: string;
  project_actual_cost: string;
  wbs_allocated_subcontract_cost: string;
  wbs_unallocated_subcontract_cost: string;
  wbs_unallocated_subcontract_count: number;
  wbs_allocated_subcontract_expense_count: number;
  confirmed_subcontract_expense_count: number;
  subcontract_conserved: boolean;
  wbs_allocated_material_cost: string;
  wbs_unallocated_material_cost: string;
  wbs_unallocated_material_count: number;
  wbs_allocated_labor_cost: string;
  wbs_unallocated_labor_cost: string;
  wbs_unallocated_labor_count: number;
  material_allocation_count: number;
  material_reversal_count: number;
  material_reversed_amount: string;
  valid_labor_allocation_count: number;
  source_changed_labor_count: number;
  source_changed_labor_amount: string;
  nodes: ActualCostNode[];
  total_rule: string;
  material_rule: string;
  labor_rule: string;
  subcontract_rule: string;
  unallocated_rule: string;
  boundary: string;
}

export function getActualCostTree(projectId: string) {
  return apiGetEnvelope<ActualCostTree>(
    `${projectPath(projectId)}/actual-costs/wbs-tree`,
  );
}

/** WBS 节点综合实际成本明细穿透（P1-INTEGRATION-045）：只读，三类来源分别可追溯。 */
export type WbsCostCategory = "material" | "labor" | "subcontract";

export interface WbsCostBreakdownLine {
  category: WbsCostCategory;
  category_label: string;
  business_date: string;
  /** 业务日期是否可用：ok=正常，empty=来源未提供，invalid=不可解析 */
  business_date_status: "ok" | "empty" | "invalid";
  /** 分摊登记时间（人工费分摊记录 created_at），与业务日期分开 */
  allocation_created_at: string | null;
  source_code: string;
  source_name: string;
  amount: string;
  valid_status: string;
  valid_status_label: string;
  counted: boolean;
  source_record_id: string;
  material_allocation_id: string | null;
  material_reversed_amount: string | null;
  material_log_no: string | null;
  labor_allocation_id: string | null;
  labor_wage_id: string | null;
  labor_conversion_id: string | null;
  subcontract_allocation_record_id: string | null;
  subcontract_expense_id: string | null;
  subcontract_operation: string | null;
  note: string;
}

export interface WbsCostBreakdownTotals {
  direct_material_cost: string;
  direct_labor_cost: string;
  direct_subcontract_cost: string;
  direct_actual_cost: string;
  descendant_material_cost: string;
  descendant_labor_cost: string;
  descendant_subcontract_cost: string;
  descendant_actual_cost: string;
  total_material_cost: string;
  total_labor_cost: string;
  total_subcontract_cost: string;
  total_actual_cost: string;
  direct_line_count: number;
  direct_balanced: boolean;
}

export interface WbsCostSourceStatus {
  category: WbsCostCategory;
  category_label: string;
  available: boolean;
  reason: string;
  line_count: number;
}

export interface WbsCostBreakdown {
  project_id: string;
  wbs_task_id: string;
  wbs_task_code: string;
  wbs_task_name: string;
  parent_id: string | null;
  level: number;
  totals: WbsCostBreakdownTotals;
  lines: WbsCostBreakdownLine[];
  sources: WbsCostSourceStatus[];
  descendants: ActualCostNode[];
  project_material_cost: string;
  project_labor_cost: string;
  project_subcontract_cost: string;
  project_actual_cost: string;
  project_wbs_allocated_cost: string;
  project_wbs_unallocated_cost: string;
  project_consistent: boolean;
  rule: string;
  boundary: string;
}

export function getWbsCostBreakdown(projectId: string, taskId: string) {
  return apiGetEnvelope<WbsCostBreakdown>(
    `${projectPath(projectId)}/actual-costs/wbs-tree/nodes/${encodeURIComponent(taskId)}/breakdown`,
  );
}

// ---------------- 项目级 WBS 未分配实际成本明细穿透（P1-INTEGRATION-047） ----------------

export type UnallocatedCategory = "material" | "labor" | "subcontract";

export interface UnallocatedCostLine {
  category: UnallocatedCategory;
  category_label: string;
  business_date: string;
  business_date_status: "ok" | "empty" | "invalid";
  allocation_created_at: string | null;
  source_code: string;
  source_name: string;
  amount: string;
  valid_status: string;
  valid_status_label: string;
  counted: boolean;
  source_record_id: string;
  unallocated_reason: string;
  unallocated_reason_label: string;
  material_allocation_id: string | null;
  material_log_no: string | null;
  material_log_date: string | null;
  material_code: string | null;
  material_name: string | null;
  material_specification: string | null;
  material_quantity: string | null;
  material_reversed_amount: string | null;
  labor_allocation_id: string | null;
  labor_expense_id: string | null;
  labor_expense_code: string | null;
  labor_expense_name: string | null;
  labor_wage_id: string | null;
  labor_conversion_id: string | null;
  labor_source_changed: boolean;
  subcontract_expense_id: string | null;
  subcontract_expense_code: string | null;
  subcontract_expense_name: string | null;
  subcontract_payee: string | null;
  subcontract_allocation_status: string | null;
  note: string;
}

export interface UnallocatedCategorySummary {
  category: UnallocatedCategory;
  category_label: string;
  available: boolean;
  reason: string;
  unallocated_cost: string;
  unallocated_count: number;
  project_cost: string;
  allocated_cost: string;
  conserved: boolean;
  source_changed_cost: string;
  source_changed_count: number;
}

export interface UnallocatedCostBreakdown {
  project_id: string;
  categories: UnallocatedCategorySummary[];
  lines: UnallocatedCostLine[];
  project_material_cost: string;
  project_labor_cost: string;
  project_subcontract_cost: string;
  project_actual_cost: string;
  project_wbs_allocated_cost: string;
  project_wbs_unallocated_cost: string;
  project_consistent: boolean;
  source_changed_labor_cost: string;
  source_changed_labor_count: number;
  rule: string;
  boundary: string;
}

/** 项目实际成本综合明细台账（P1-INTEGRATION-048）：三类来源统一只读查询。 */
export type LedgerCategory = "material" | "labor" | "subcontract";
export type LedgerAllocationStatus = "allocated" | "unallocated";
export type LedgerValidStatus = "valid" | "source_changed" | "reversed" | "corrected";

export interface ProjectCostLedgerLine {
  category: LedgerCategory;
  category_label: string;
  business_date: string;
  business_date_status: "ok" | "empty" | "invalid";
  allocation_created_at: string | null;
  source_code: string;
  source_name: string;
  amount: string;
  wbs_task_id: string | null;
  wbs_task_code: string | null;
  wbs_task_name: string | null;
  allocation_status: LedgerAllocationStatus;
  allocation_status_label: string;
  valid_status: LedgerValidStatus;
  valid_status_label: string;
  counted: boolean;
  source_record_id: string;
  source_reference: string;
  note: string;
  material_allocation_id: string | null;
  material_log_no: string | null;
  material_log_date: string | null;
  material_code: string | null;
  material_name: string | null;
  material_specification: string | null;
  material_quantity: string | null;
  material_reversed_amount: string | null;
  labor_allocation_id: string | null;
  labor_expense_id: string | null;
  labor_expense_code: string | null;
  labor_expense_name: string | null;
  labor_wage_id: string | null;
  labor_conversion_id: string | null;
  labor_source_changed: boolean;
  subcontract_expense_id: string | null;
  subcontract_expense_code: string | null;
  subcontract_expense_name: string | null;
  subcontract_payee: string | null;
  subcontract_allocation_record_id: string | null;
  subcontract_allocation_operation: string | null;
}

export interface LedgerCategorySummary {
  category: LedgerCategory;
  category_label: string;
  available: boolean;
  reason: string;
  project_cost: string;
  allocated_cost: string;
  unallocated_cost: string;
  allocated_count: number;
  unallocated_count: number;
  source_changed_cost: string;
  source_changed_count: number;
  line_count: number;
  conserved: boolean;
}

export interface ProjectCostLedger {
  project_id: string;
  categories: LedgerCategorySummary[];
  lines: ProjectCostLedgerLine[];
  total_lines: number;
  page: number | null;
  page_size: number | null;
  project_material_cost: string;
  project_labor_cost: string;
  project_subcontract_cost: string;
  project_actual_cost: string;
  allocated_cost: string;
  unallocated_cost: string;
  source_changed_labor_cost: string;
  source_changed_labor_count: number;
  reconciled: boolean;
  reconcile_message: string;
  rule: string;
  boundary: string;
}

export interface ProjectCostLedgerQuery {
  category?: LedgerCategory;
  date_from?: string;
  date_to?: string;
  wbs_task_id?: string;
  allocation_status?: LedgerAllocationStatus;
  valid_status?: LedgerValidStatus;
  keyword?: string;
  page?: number;
  page_size?: number;
}

export function getProjectCostLedger(projectId: string, query: ProjectCostLedgerQuery = {}) {
  const params = new URLSearchParams();
  if (query.category) params.set("category", query.category);
  if (query.date_from) params.set("date_from", query.date_from);
  if (query.date_to) params.set("date_to", query.date_to);
  if (query.wbs_task_id) params.set("wbs_task_id", query.wbs_task_id);
  if (query.allocation_status) params.set("allocation_status", query.allocation_status);
  if (query.valid_status) params.set("valid_status", query.valid_status);
  if (query.keyword) params.set("keyword", query.keyword);
  if (query.page) params.set("page", String(query.page));
  if (query.page_size) params.set("page_size", String(query.page_size));
  const search = params.toString();
  return apiGetEnvelope<ProjectCostLedger>(
    `${projectPath(projectId)}/actual-costs/cost-ledger${search ? `?${search}` : ""}`,
  );
}

/** 台账导出查询：仅筛选条件，不接受分页参数（导出始终为全量筛选结果）。 */
export interface ProjectCostLedgerExportQuery {
  category?: LedgerCategory;
  date_from?: string;
  date_to?: string;
  wbs_task_id?: string;
  allocation_status?: LedgerAllocationStatus;
  valid_status?: LedgerValidStatus;
  keyword?: string;
}

export interface ProjectCostLedgerExportResult {
  blob: Blob;
  filename: string;
  rowCount: number;
  generatedAt: string | null;
}

function ledgerExportFilename(projectId: string): string {
  return `project-cost-ledger-${projectId}.csv`;
}

function filenameFromDisposition(header: string | null, fallback: string): string {
  if (!header) return fallback;
  const match = /filename="?([^";]+)"?/i.exec(header);
  return match?.[1] ? decodeURIComponent(match[1]) : fallback;
}

/**
 * 导出当前筛选条件下的全部台账明细（UTF-8 BOM CSV，服务端生成，不受分页影响）。
 *
 * 不传 `page` / `page_size`；返回文件内容与元信息，由调用方决定如何下载。
 */
export async function exportProjectCostLedgerCsv(
  projectId: string,
  query: ProjectCostLedgerExportQuery = {},
  options: ApiClientOptions & { signal?: AbortSignal; requestId?: string } = {},
): Promise<ProjectCostLedgerExportResult> {
  const params = new URLSearchParams();
  if (query.category) params.set("category", query.category);
  if (query.date_from) params.set("date_from", query.date_from);
  if (query.date_to) params.set("date_to", query.date_to);
  if (query.wbs_task_id) params.set("wbs_task_id", query.wbs_task_id);
  if (query.allocation_status) params.set("allocation_status", query.allocation_status);
  if (query.valid_status) params.set("valid_status", query.valid_status);
  if (query.keyword) params.set("keyword", query.keyword);
  const search = params.toString();
  const baseUrl = options.baseUrl ?? getApiBaseUrl();
  const requestId = options.requestId ?? createRequestId();
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), options.timeoutMs ?? DEFAULT_TIMEOUT_MS);
  const abortFromCaller = () => controller.abort();
  options.signal?.addEventListener("abort", abortFromCaller);
  try {
    const response = await fetch(
      `${baseUrl}${projectPath(projectId)}/actual-costs/cost-ledger/export${search ? `?${search}` : ""}`,
      {
        method: "GET",
        headers: { Accept: "text/csv", "X-Request-Id": requestId },
        signal: controller.signal,
      },
    );
    if (!response.ok) {
      const body = (await response.json().catch(() => ({}))) as ApiErrorBody;
      throw new ApiClientError(
        response.status,
        body.error?.code ?? DEFAULT_ERROR_CODE[response.status] ?? "HTTP_ERROR",
        body.error?.message ?? `导出失败：${response.status}`,
        body.request_id ?? requestId,
      );
    }
    const blob = await response.blob();
    const rowCountHeader = response.headers.get("X-Export-Row-Count");
    return {
      blob,
      filename: filenameFromDisposition(
        response.headers.get("Content-Disposition"),
        ledgerExportFilename(projectId),
      ),
      rowCount: rowCountHeader ? Number(rowCountHeader) : 0,
      generatedAt: response.headers.get("X-Export-Generated-At"),
    };
  } catch (error) {
    if (error instanceof ApiClientError) {
      throw error;
    }
    if (error instanceof DOMException && error.name === "AbortError") {
      throw new ApiClientError(408, "TIMEOUT", "导出请求超时", requestId);
    }
    throw new ApiClientError(502, "NETWORK_ERROR", "无法连接 API 服务", requestId);
  } finally {
    clearTimeout(timer);
    options.signal?.removeEventListener("abort", abortFromCaller);
  }
}

export function getUnallocatedCostBreakdown(
  projectId: string,
  category?: UnallocatedCategory,
) {
  const query = category ? `?category=${encodeURIComponent(category)}` : "";
  return apiGetEnvelope<UnallocatedCostBreakdown>(
    `${projectPath(projectId)}/actual-costs/wbs-tree/unallocated-breakdown${query}`,
  );
}

/** 项目预算与综合实际成本执行对比（P1-INTEGRATION-024）：只读，实际成本来自 023。 */
export interface BudgetComparison {
  project_id: string;
  currency: string;
  budget_status:
    | "no_budget"
    | "zero_budget"
    | "under_budget"
    | "on_budget"
    | "over_budget";
  budget_status_label: string;
  budget_total: string;
  budget_count: number;
  actual_cost_total: string;
  material_actual_cost: string;
  labor_actual_cost: string;
  subcontract_actual_cost: string;
  remaining_budget: string | null;
  over_budget_amount: string | null;
  execution_rate: string | null;
  budget_currency_mismatch: boolean;
  budget_currencies: string[];
  wbs_unallocated_material_cost: string;
  wbs_unallocated_labor_cost: string;
  wbs_unallocated_subcontract_cost: string;
  source_changed_labor_amount: string;
  comparison_rule: string;
  boundary: string;
}

export function getBudgetComparison(projectId: string) {
  return apiGetEnvelope<BudgetComparison>(
    `${projectPath(projectId)}/actual-costs/budget-comparison`,
  );
}

// ---------------- 综合实际成本预警（P1-INTEGRATION-025，运行时内存，重启即丢失） ----------------
export type ActualCostAlertKind =
  | "actual_cost_near_budget"
  | "actual_cost_over_budget"
  | "unallocated_material_cost"
  | "unallocated_labor_cost"
  | "unallocated_subcontract_cost"
  | "source_changed_labor"
  | "budget_not_comparable";

export interface ActualCostAlert {
  kind: ActualCostAlertKind;
  level: "info" | "warning" | "danger";
  scope: "project" | "unallocated" | "source";
  title: string;
  message: string;
  amount: string | null;
  count: number | null;
  execution_rate: string | null;
  source: string;
}

export interface BudgetStatusBreakdown {
  status: "draft" | "approved" | "closed";
  status_label: string;
  amount: string;
  count: number;
}

export interface ActualCostAlertReport {
  project_id: string;
  currency: string;
  budget_status: BudgetComparison["budget_status"];
  budget_status_label: string;
  budget_currency_mismatch: boolean;
  execution_rate: string | null;
  budget_total: string;
  actual_cost_total: string;
  material_actual_cost: string;
  labor_actual_cost: string;
  subcontract_actual_cost: string;
  near_limit_percent: string;
  over_limit_percent: string;
  budget_status_breakdown: BudgetStatusBreakdown[];
  alerts: ActualCostAlert[];
  alert_count: number;
  highest_level: "info" | "warning" | "danger" | null;
  comparable: boolean;
  not_comparable_reason: string;
  rule: string;
  boundary: string;
}

export function getActualCostAlerts(projectId: string) {
  return apiGetEnvelope<ActualCostAlertReport>(`${projectPath(projectId)}/actual-costs/alerts`);
}

// ---------------- 综合实际成本月度趋势（P1-INTEGRATION-026，运行时内存，重启即丢失） ----------------
export interface TrendMonthItem {
  month: string;
  material_cost: string;
  labor_cost: string;
  subcontract_cost: string;
  actual_cost: string;
  cumulative_material_cost: string;
  cumulative_labor_cost: string;
  cumulative_subcontract_cost: string;
  cumulative_actual_cost: string;
  material_record_count: number;
  labor_record_count: number;
  subcontract_expense_count: number;
  material_reversal_amount: string;
  month_increase: boolean;
  previous_active_month: string | null;
  previous_month_amount: string | null;
  increase_amount: string | null;
  increase_percent: string | null;
  increase_note: string;
}

export interface TrendDateIssue {
  cost_type: "material" | "labor" | "subcontract";
  reason: string;
  count: number;
  amount: string;
}

export interface ActualCostTrend {
  project_id: string;
  currency: string;
  start_month: string;
  end_month: string;
  month_count: number;
  monthly_items: TrendMonthItem[];
  material_total: string;
  labor_total: string;
  subcontract_total: string;
  actual_cost_total: string;
  cumulative_total: string;
  peak_month: string | null;
  peak_month_amount: string | null;
  active_month_count: number;
  increase_months: string[];
  growth_threshold_percent: string;
  material_record_count: number;
  labor_record_count: number;
  subcontract_expense_count: number;
  material_reversal_amount: string;
  excluded_source_changed_labor_count: number;
  excluded_source_changed_labor_amount: string;
  excluded_draft_subcontract_count: number;
  excluded_draft_subcontract_amount: string;
  excluded_cancelled_subcontract_count: number;
  excluded_cancelled_subcontract_amount: string;
  date_issues: TrendDateIssue[];
  date_issue_count: number;
  date_issue_amount: string;
  outside_range_material_cost: string;
  outside_range_labor_cost: string;
  outside_range_subcontract_cost: string;
  trend_rule: string;
  date_semantics: string;
  boundary: string;
}

export function getActualCostTrend(
  projectId: string,
  range: { startMonth?: string; endMonth?: string } = {},
) {
  const params = new URLSearchParams();
  if (range.startMonth) params.set("start_month", range.startMonth);
  if (range.endMonth) params.set("end_month", range.endMonth);
  const query = params.toString();
  return apiGetEnvelope<ActualCostTrend>(
    `${projectPath(projectId)}/actual-costs/trend${query ? `?${query}` : ""}`,
  );
}

// ---------------- 综合实际成本月度明细穿透（P1-INTEGRATION-027，运行时内存，重启即丢失） ----------------
export interface MonthlyMaterialDetail {
  allocation_id: string;
  site_log_id: string;
  log_no: string;
  log_date: string;
  usage_record_id: string;
  movement_id: string;
  material_id: string;
  material_code: string;
  material_name: string;
  specification: string;
  unit: string;
  quantity: string;
  unit_price: string;
  amount: string;
  reversed_quantity: string;
  reversed_amount: string;
  net_amount: string;
  source: string;
  created_at: string;
  wbs_task_id: string | null;
  wbs_task_code: string;
  wbs_task_name: string;
  wbs_allocated: boolean;
  reversal_ids: string[];
  reversal_reasons: string[];
}

export interface MonthlyLaborDetail {
  allocation_id: string;
  expense_id: string;
  expense_code: string;
  expense_name: string;
  spent_on: string;
  subject_code: string;
  subject_name: string;
  amount: string;
  wage_id: string | null;
  wage_code: string | null;
  labor_conversion_id: string | null;
  wbs_task_id: string | null;
  wbs_task_code: string;
  wbs_task_name: string;
  wbs_allocated: boolean;
  source_changed: boolean;
  source_changed_reason: string;
  counted: boolean;
  created_at: string;
}

export type SubcontractAllocationStatus =
  | "unallocated"
  | "allocated_draft"
  | "allocated"
  | "allocated_cancelled";

export interface MonthlySubcontractDetail {
  expense_id: string;
  expense_code: string;
  expense_name: string;
  subject_id: string;
  subject_code: string;
  subject_name: string;
  contract_id: string | null;
  amount: string;
  spent_on: string;
  payee: string;
  confirmed_at: string;
  corrected: boolean;
  correction_count: number;
  wbs_task_id: string | null;
  wbs_task_code: string;
  wbs_task_name: string;
  wbs_allocated: boolean;
  allocation_status: SubcontractAllocationStatus;
  allocation_status_label: string;
  allocation_record_id: string | null;
  allocation_count: number;
  counted: boolean;
  created_at: string;
}

export interface MonthlyDetailIssue {
  cost_type: "material" | "labor" | "subcontract";
  reason: string;
  record_id: string;
  amount: string;
  source_id: string;
  wbs_task_id: string | null;
}

export interface ActualCostMonthlyDetails {
  project_id: string;
  month: string;
  currency: string;
  material_total: string;
  labor_total: string;
  subcontract_total: string;
  actual_cost_total: string;
  material_record_count: number;
  labor_record_count: number;
  subcontract_expense_count: number;
  material_original_total: string;
  material_reversal_total: string;
  material_reversal_count: number;
  unallocated_material_total: string;
  unallocated_labor_total: string;
  unallocated_subcontract_total: string;
  allocated_subcontract_total: string;
  pending_allocation_subcontract_total: string;
  pending_allocation_subcontract_count: number;
  source_changed_labor_count: number;
  source_changed_labor_amount: string;
  material_details: MonthlyMaterialDetail[];
  labor_details: MonthlyLaborDetail[];
  subcontract_details: MonthlySubcontractDetail[];
  source_changed_labor_details: MonthlyLaborDetail[];
  excluded_subcontract_details: MonthlySubcontractDetail[];
  date_issues: MonthlyDetailIssue[];
  date_issue_count: number;
  date_issue_amount: string;
  trend_consistent: boolean;
  trend_material_cost: string | null;
  trend_labor_cost: string | null;
  trend_subcontract_cost: string | null;
  trend_actual_cost: string | null;
  detail_rule: string;
  boundary: string;
}

export function getActualCostMonthlyDetails(projectId: string, month: string) {
  const params = new URLSearchParams({ month });
  return apiGetEnvelope<ActualCostMonthlyDetails>(
    `${projectPath(projectId)}/actual-costs/monthly-details?${params.toString()}`,
  );
}

/** 专业分包费成本支出显式 WBS 归集（P1-INTEGRATION-044）：归属只由用户显式提交。 */
export interface SubcontractAllocationRecord {
  id: string;
  project_id: string;
  request_id: string;
  expense_id: string;
  expense_code: string;
  expense_name: string;
  expense_status: string;
  subject_id: string;
  subject_code: string;
  subject_name: string;
  wbs_task_id: string;
  wbs_task_code: string;
  wbs_task_name: string;
  previous_wbs_task_id: string | null;
  previous_wbs_task_code: string;
  previous_wbs_task_name: string;
  previous_record_id: string | null;
  operation: "allocate" | "reallocate";
  superseded: boolean;
  superseded_by_record_id: string | null;
  note: string;
  created_at: string;
}

export interface SubcontractAllocationRow {
  expense_id: string;
  expense_code: string;
  expense_name: string;
  expense_status: string;
  subject_id: string;
  subject_code: string;
  subject_name: string;
  amount: string;
  spent_on: string;
  payee: string;
  status: SubcontractAllocationStatus;
  status_label: string;
  wbs_allocated: boolean;
  wbs_task_id: string | null;
  wbs_task_code: string;
  wbs_task_name: string;
  counted: boolean;
  record_id: string | null;
  allocation_count: number;
  history_count: number;
}

export interface SubcontractAllocationResult {
  record: SubcontractAllocationRecord;
  idempotent_replay: boolean;
}

export interface SubcontractAllocationInput {
  expense_id: string;
  wbs_task_id: string;
  request_id: string;
  note?: string;
}

function subcontractAllocationPath(projectId: string): string {
  return `${projectPath(projectId)}/subcontract-wbs-allocations`;
}

export function listSubcontractAllocatableExpenses(projectId: string) {
  return apiGetEnvelope<SubcontractAllocationRow[]>(
    `${subcontractAllocationPath(projectId)}/expenses`,
  );
}

export function allocateSubcontractExpense(
  projectId: string,
  body: SubcontractAllocationInput,
  options: ApiRequestOptions = {},
) {
  return apiRequest<ApiEnvelope<SubcontractAllocationResult>>(
    `${subcontractAllocationPath(projectId)}/records`,
    { ...options, method: "POST", body },
  );
}

export async function createLaborAllocation(
  projectId: string,
  body: LaborAllocationInput,
  options: ApiClientOptions = {},
) {
  return apiRequest<ApiEnvelope<LaborAllocationResult>>(
    `${laborAllocationPath(projectId)}/records`,
    { ...options, method: "POST", body },
  );
}


// ---------------- 劳务工资转人工费成本（P1-INTEGRATION-020，运行时内存，重启即丢失） ----------------
export type LaborCostConversionStatus =
  | "convertible"
  | "already_converted"
  | "source_changed"
  | "not_convertible";

export interface LaborCostPreviewRow {
  wage_id: string;
  wage_code: string;
  person_id: string;
  person_code: string;
  person_name: string;
  company_id: string | null;
  company_name: string;
  team_id: string | null;
  team_name: string;
  wage_month: string;
  wage_status: string;
  wage_status_label: string;
  gross_amount: string;
  net_amount: string;
  deduction: string;
  status: LaborCostConversionStatus;
  status_label: string;
  convertible: boolean;
  converted: boolean;
  source_changed: boolean;
  reason: string;
  expected_expense_amount: string;
  conversion_id: string | null;
  expense_id: string | null;
  expense_code: string | null;
  expense_status: string | null;
  subject_id: string | null;
  subject_code: string | null;
  subject_name: string | null;
  spent_on: string;
  converted_at: string | null;
}

export interface LaborCostConversionSummary {
  rows: LaborCostPreviewRow[];
  convertible_count: number;
  converted_count: number;
  source_changed_count: number;
  not_convertible_count: number;
  convertible_amount: string;
  labor_subject_id: string | null;
  labor_subject_code: string | null;
  labor_subject_name: string | null;
  labor_subject_missing_reason: string;
  amount_rule: string;
  date_rule: string;
  boundary: string;
}

export interface LaborCostConversionRecord {
  id: string;
  project_id: string;
  request_id: string;
  wage_id: string;
  wage_code: string;
  wage_month: string;
  wage_status: string;
  person_id: string;
  person_code: string;
  person_name: string;
  company_id: string | null;
  company_name: string;
  team_id: string | null;
  team_name: string;
  gross_amount: string;
  net_amount_snapshot: string;
  deduction_snapshot: string;
  spent_on: string;
  expense_id: string;
  expense_code: string;
  expense_status: string;
  subject_id: string;
  subject_code: string;
  subject_name: string;
  source_fingerprint: string;
  source_changed: boolean;
  note: string;
  created_at: string;
}

export interface LaborCostConversionInput {
  wage_id: string;
  request_id: string;
  note?: string;
}

export interface LaborCostConversionResult {
  record: LaborCostConversionRecord;
  idempotent_replay: boolean;
}

export interface LaborCostPreviewFilters {
  month?: string;
  team_id?: string;
  wage_status?: string;
}

function laborCostPath(projectId: string): string {
  return `${projectPath(projectId)}/labor-costs`;
}

export function getLaborCostPreview(projectId: string, filters: LaborCostPreviewFilters = {}) {
  return apiGetEnvelope<LaborCostConversionSummary>(
    `${laborCostPath(projectId)}${queryString({
      month: filters.month,
      team_id: filters.team_id,
      wage_status: filters.wage_status,
    })}`,
  );
}

export function getLaborCostWagePreview(projectId: string, wageId: string) {
  return apiGetEnvelope<LaborCostPreviewRow>(
    `${laborCostPath(projectId)}/wages/${encodeURIComponent(wageId)}`,
  );
}

export async function createLaborCostConversion(
  projectId: string,
  body: LaborCostConversionInput,
  options: ApiClientOptions = {},
) {
  return apiRequest<ApiEnvelope<LaborCostConversionResult>>(
    `${laborCostPath(projectId)}/conversions`,
    { ...options, method: "POST", body },
  );
}


// ---------------- 采购管理（运行时内存，重启即丢失） ----------------
export type SupplierStatus = "active" | "disabled";
export type RequestStatus = "draft" | "submitted" | "approved" | "rejected" | "cancelled";
export type InquiryStatus = "draft" | "open" | "closed" | "cancelled";
export type QuoteStatus = "draft" | "submitted" | "revised" | "withdrawn";
export type OrderStatus =
  | "draft"
  | "issued"
  | "partially_received"
  | "received"
  | "closed"
  | "cancelled";
export type ReceiptStatus = "pending" | "accepted" | "rejected";
export type LineResult = "accepted" | "rejected" | "partial";
export type ProcurementAction =
  | "submit"
  | "approve"
  | "reject"
  | "cancel"
  | "reopen"
  | "open"
  | "close"
  | "issue"
  | "confirm_received";

export interface Supplier {
  id: string;
  project_id: string;
  name: string;
  credit_code: string;
  contact: string;
  phone: string;
  address: string;
  category: string;
  note: string;
  status: SupplierStatus;
  created_at: string;
  updated_at: string;
}

export interface SupplierInput {
  name: string;
  credit_code?: string;
  contact?: string;
  phone?: string;
  address?: string;
  category?: string;
  note?: string;
}

export interface RequestLineInput {
  name: string;
  specification?: string;
  unit: string;
  quantity: string;
  required_on: string;
  technical_requirement?: string;
  note?: string;
}

export interface RequestLine extends RequestLineInput {
  id: string;
  line_no: number;
}

export interface StatusEvent {
  action?: string;
  status?: string;
  comment?: string;
  operator?: string;
  at?: string;
  from_status?: string | null;
  to_status?: string;
  note?: string;
  created_at?: string;
}

export interface PurchaseRequest {
  id: string;
  project_id: string;
  code: string;
  title: string;
  applicant: string;
  requested_on: string;
  remark: string;
  lines: RequestLine[];
  status: RequestStatus;
  status_events: StatusEvent[];
  reference_amount: string | null;
  reference_rule?: string;
  created_at: string;
  updated_at: string;
}

export interface RequestInput {
  title: string;
  applicant?: string;
  requested_on: string;
  remark?: string;
  lines: RequestLineInput[];
}

export interface StatusInput {
  action: ProcurementAction;
  comment?: string;
  operator?: string;
}

export interface QuoteLine {
  id: string;
  line_no: number;
  request_line_id: string;
  name: string;
  specification: string;
  unit: string;
  quantity: string;
  unit_price: string;
  tax_rate: string | null;
  amount: string;
  delivery_days: number;
  valid_until: string;
  note: string;
}

export interface QuoteRevision {
  revision: number;
  total_amount: string;
  lines: QuoteLine[];
  remark: string;
  revised_at: string;
}

export interface Quote {
  id: string;
  project_id: string;
  inquiry_id: string;
  supplier_id: string;
  supplier_name: string;
  revision: number;
  total_amount: string;
  delivery_days: number;
  valid_until: string;
  remark: string;
  lines: QuoteLine[];
  status: QuoteStatus;
  revisions: QuoteRevision[];
  submitted_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface QuoteLineInput {
  request_line_id: string;
  unit_price: string;
  quantity?: string | null;
  tax_rate?: string | null;
  delivery_days?: number;
  valid_until: string;
  note?: string;
}

export interface QuoteInput {
  delivery_days?: number;
  valid_until?: string;
  remark?: string;
  lines: QuoteLineInput[];
}

export interface Inquiry {
  id: string;
  project_id: string;
  code: string;
  request_id: string;
  request_code: string;
  request_title: string;
  title: string;
  deadline: string;
  remark: string;
  supplier_ids: string[];
  supplier_names: string[];
  status: InquiryStatus;
  status_events: StatusEvent[];
  created_at: string;
  updated_at: string;
}

export interface InquiryDetail extends Inquiry {
  request: PurchaseRequest;
  quotes: Quote[];
}

export interface InquiryInput {
  request_id: string;
  title?: string;
  deadline: string;
  remark?: string;
  supplier_ids: string[];
}

/** 比价单元格：后端以字符串下发，未报价时 quoted 为 "false"。 */
export interface ComparisonCell {
  quote_id: string;
  supplier_id: string;
  supplier_name: string;
  quoted: string;
  unit: string;
  unit_price: string;
  quantity: string;
  amount: string;
  delivery_days: string;
  valid_until: string;
}

export interface ComparisonRow {
  request_line_id: string;
  line_no: number;
  name: string;
  specification: string;
  unit: string;
  quantity: string;
  suppliers: ComparisonCell[];
}

export interface ComparisonQuote {
  quote_id: string;
  supplier_id: string;
  supplier_name: string;
  status: QuoteStatus;
  revision: number;
  total_amount: string;
  delivery_days: number;
  valid_until: string;
  priced_lines: number;
}

export interface Comparison {
  inquiry_id: string;
  inquiry_code: string;
  request_id: string;
  rows: ComparisonRow[];
  quotes: ComparisonQuote[];
  lowest_total_quote_id: string | null;
  rule: string;
}

export interface OrderLine {
  id: string;
  line_no: number;
  request_line_id: string;
  request_line_no: number;
  name: string;
  specification: string;
  unit: string;
  quantity: string;
  unit_price: string;
  tax_rate: string | null;
  amount: string;
  delivery_days: number;
  received_quantity: string;
  accepted_quantity: string;
  rejected_quantity: string;
  pending_quantity: string;
}

export interface PurchaseOrder {
  id: string;
  project_id: string;
  code: string;
  request_id: string;
  request_code: string;
  quote_id: string;
  quote_revision: number;
  inquiry_id: string;
  inquiry_code: string;
  supplier_id: string;
  supplier_name: string;
  order_date: string;
  expected_delivery_date: string;
  total_amount: string;
  lines: OrderLine[];
  remark: string;
  status: OrderStatus;
  status_events: StatusEvent[];
  history: StatusEvent[];
  received_quantity: string;
  accepted_quantity: string;
  rejected_quantity: string;
  pending_quantity: string;
  created_at: string;
  updated_at: string;
}

export interface OrderInput {
  request_id: string;
  quote_id: string;
  order_date: string;
  expected_delivery_date: string;
  remark?: string;
  lines?: Array<{
    request_line_id: string;
    quantity: string;
    unit_price: string;
    tax_rate?: string | null;
    delivery_days?: number;
  }>;
}

export interface ReceiptLine {
  order_line_id: string;
  line_no: number;
  name: string;
  unit: string;
  received_quantity: string;
  accepted_quantity: string;
  rejected_quantity: string;
  note: string;
}

export interface AcceptanceRecord {
  id: string;
  accepted_on: string;
  result: LineResult;
  remark: string;
  lines: Array<Record<string, string>>;
  accepted_at: string;
}

export interface ReturnRecord {
  id: string;
  returned_on: string;
  reason: string;
  lines: Array<Record<string, string>>;
  created_at: string;
}

export interface Receipt {
  id: string;
  project_id: string;
  order_id: string;
  order_code: string;
  batch_no: number;
  received_on: string;
  delivery_no: string;
  supplier_id: string;
  supplier_name: string;
  remark: string;
  lines: ReceiptLine[];
  status: ReceiptStatus;
  acceptances: AcceptanceRecord[];
  returns: ReturnRecord[];
  created_at: string;
  updated_at: string;
}

export interface OrderDetail extends PurchaseOrder {
  request: PurchaseRequest;
  quote: Quote;
  receipts: Receipt[];
  can_confirm_received: boolean;
  pending_reason: string;
}

export interface ReceiptInput {
  received_on: string;
  delivery_no?: string;
  remark?: string;
  lines: Array<{
    order_line_id: string;
    received_quantity: string;
    note?: string;
  }>;
}

export interface AcceptanceInput {
  accepted_on: string;
  result?: LineResult;
  remark?: string;
  lines: Array<{
    order_line_id: string;
    accepted_quantity: string;
    rejected_quantity: string;
    issue?: string;
  }>;
}

export interface ReturnInput {
  returned_on: string;
  reason?: string;
  lines: Array<{ order_line_id: string; quantity: string; reason?: string }>;
}

export interface LedgerTotals {
  order_total: string;
  issued_order_total: string;
  received_order_total: string;
  ordered_quantity: string;
  accepted_quantity: string;
  pending_quantity: string;
  rejected_quantity: string;
  receipt_count: number;
  request_count: number;
  inquiry_count: number;
  order_count: number;
}

export interface SupplierLedger {
  supplier_id: string;
  supplier_name: string;
  order_count: number;
  order_total: string;
  issued_order_total: string;
  accepted_quantity: string;
  rejected_quantity: string;
  pending_quantity: string;
}

export interface OrderLedgerRow {
  order_id: string;
  code: string;
  supplier_id: string;
  supplier_name: string;
  request_code: string;
  order_date: string;
  expected_delivery_date: string;
  status: OrderStatus;
  total_amount: string;
  ordered_quantity: string;
  accepted_quantity: string;
  pending_quantity: string;
  rejected_quantity: string;
}

export interface ProcurementLedger {
  project_id: string;
  date_from: string | null;
  date_to: string | null;
  order_status: string | null;
  supplier_id: string | null;
  totals: LedgerTotals;
  orders: OrderLedgerRow[];
  suppliers: SupplierLedger[];
  requests: PurchaseRequest[];
  inquiries: Inquiry[];
  receipts: Receipt[];
  rule: string;
  cost_boundary: string;
}

export interface LedgerFilters {
  supplier_id?: string;
  status?: OrderStatus | "";
  date_from?: string;
  date_to?: string;
}

function procurementPath(projectId: string): string {
  return `${projectPath(projectId)}/procurement`;
}

export function listProcurementSuppliers(
  projectId: string,
  filters: { status?: SupplierStatus | ""; search?: string } = {},
) {
  const suffix = queryString({ ...filters, limit: "100" });
  return apiGetEnvelope<Supplier[]>(`${procurementPath(projectId)}/suppliers${suffix}`);
}

export function createProcurementSupplier(projectId: string, body: SupplierInput) {
  return apiRequest<Supplier>(`${procurementPath(projectId)}/suppliers`, {
    method: "POST",
    body,
  });
}

export function updateProcurementSupplier(
  projectId: string,
  supplierId: string,
  body: Partial<SupplierInput>,
) {
  return apiRequest<Supplier>(`${procurementPath(projectId)}/suppliers/${supplierId}`, {
    method: "PATCH",
    body,
  });
}

export function setProcurementSupplierStatus(
  projectId: string,
  supplierId: string,
  action: "enable" | "disable",
) {
  return apiRequest<Supplier>(`${procurementPath(projectId)}/suppliers/${supplierId}/${action}`, {
    method: "POST",
  });
}

export function listProcurementRequests(
  projectId: string,
  filters: { status?: RequestStatus | ""; search?: string } = {},
) {
  const suffix = queryString({ ...filters, limit: "100" });
  return apiGetEnvelope<PurchaseRequest[]>(`${procurementPath(projectId)}/requests${suffix}`);
}

export function createProcurementRequest(projectId: string, body: RequestInput) {
  return apiRequest<PurchaseRequest>(`${procurementPath(projectId)}/requests`, {
    method: "POST",
    body,
  });
}

export function updateProcurementRequest(
  projectId: string,
  requestId: string,
  body: Partial<RequestInput>,
) {
  return apiRequest<PurchaseRequest>(`${procurementPath(projectId)}/requests/${requestId}`, {
    method: "PATCH",
    body,
  });
}

export function changeProcurementRequestStatus(
  projectId: string,
  requestId: string,
  body: StatusInput,
) {
  return apiRequest<PurchaseRequest>(
    `${procurementPath(projectId)}/requests/${requestId}/status`,
    { method: "POST", body },
  );
}

export function listProcurementInquiries(
  projectId: string,
  filters: { status?: InquiryStatus | ""; request_id?: string } = {},
) {
  const suffix = queryString({ ...filters, limit: "100" });
  return apiGetEnvelope<Inquiry[]>(`${procurementPath(projectId)}/inquiries${suffix}`);
}

export function createProcurementInquiry(projectId: string, body: InquiryInput) {
  return apiRequest<Inquiry>(`${procurementPath(projectId)}/inquiries`, {
    method: "POST",
    body,
  });
}

export function getProcurementInquiry(projectId: string, inquiryId: string) {
  return apiGetEnvelope<InquiryDetail>(`${procurementPath(projectId)}/inquiries/${inquiryId}`);
}

export function changeProcurementInquiryStatus(
  projectId: string,
  inquiryId: string,
  body: StatusInput,
) {
  return apiRequest<Inquiry>(
    `${procurementPath(projectId)}/inquiries/${inquiryId}/status`,
    { method: "POST", body },
  );
}

export function submitProcurementQuote(
  projectId: string,
  inquiryId: string,
  supplierId: string,
  body: QuoteInput,
) {
  return apiRequest<Quote>(
    `${procurementPath(projectId)}/inquiries/${inquiryId}/quotes/${supplierId}`,
    { method: "PUT", body },
  );
}

export function getProcurementComparison(projectId: string, inquiryId: string) {
  return apiGetEnvelope<Comparison>(
    `${procurementPath(projectId)}/inquiries/${inquiryId}/comparison`,
  );
}

export function listProcurementOrders(
  projectId: string,
  filters: {
    status?: OrderStatus | "";
    supplier_id?: string;
    date_from?: string;
    date_to?: string;
  } = {},
) {
  const suffix = queryString({ ...filters, limit: "100" });
  return apiGetEnvelope<PurchaseOrder[]>(`${procurementPath(projectId)}/orders${suffix}`);
}

export function createProcurementOrder(projectId: string, body: OrderInput) {
  return apiRequest<PurchaseOrder>(`${procurementPath(projectId)}/orders`, {
    method: "POST",
    body,
  });
}

export function getProcurementOrder(projectId: string, orderId: string) {
  return apiGetEnvelope<OrderDetail>(`${procurementPath(projectId)}/orders/${orderId}`);
}

/** 采购明细与材料入库明细的关联视图（只读）。 */
export interface MaterialLinkView {
  link_id: string;
  acceptance_id: string;
  accepted_on: string;
  acceptance_result: LineResult;
  order_id: string;
  order_code: string;
  order_line_id: string;
  order_line_no: number;
  order_line_name: string;
  unit: string;
  procurement_receipt_id: string;
  batch_no: number;
  material_receipt_id: string;
  material_id: string;
  material_code: string;
  material_name: string;
  quantity: string;
  accepted_quantity: string;
  returned_quantity: string;
  available_quantity: string;
  consumed_quantity: string;
  remaining_quantity: string;
  material_receipt_status: string;
  material_receipt_reversed: boolean;
  material_receipt_quantity: string;
  material_receipt_consumed_quantity: string;
  material_receipt_remaining_quantity: string;
}

export interface MaterialReceiptBrief {
  receipt_id: string;
  code: string;
  warehouse_id: string;
  warehouse_name: string;
  date: string;
  status: string;
  reversed: boolean;
  reversal_code: string;
  lines: Array<Record<string, string>>;
  links: MaterialLinkView[];
  available: boolean;
  error_code: string;
  message: string;
}

export interface AcceptanceLinkSummary {
  acceptance_id: string;
  accepted_on: string;
  result: string;
  lines: MaterialLinkView[];
}

export interface ProcurementLinkSummary {
  procurement_receipt_id: string;
  order_id: string;
  order_code: string;
  batch_no: number;
  receipt_status: string;
  received_on: string;
  acceptances: AcceptanceLinkSummary[];
  material_receipts: MaterialReceiptBrief[];
  lookup_available: boolean;
}

export interface MaterialProcurementSource {
  material_receipt_id: string;
  is_procurement: boolean;
  lookup_available: boolean;
  message: string;
  order_id: string;
  order_code: string;
  supplier_name: string;
  procurement_receipt_id: string;
  batch_no: number;
  received_on: string;
  lines: Array<Record<string, string>>;
  acceptances: AcceptanceLinkSummary[];
}

export function getOrderMaterialLinks(projectId: string, orderId: string) {
  return apiGetEnvelope<ProcurementLinkSummary[]>(
    `${procurementPath(projectId)}/orders/${encodeURIComponent(orderId)}/material-links`,
  );
}

export function getMaterialReceiptProcurementSource(projectId: string, receiptId: string) {
  return apiGetEnvelope<MaterialProcurementSource>(
    `${materialsPath(projectId)}/receipts/${encodeURIComponent(receiptId)}/procurement-source`,
  );
}

// ---------------- 现场物料来源追溯（只读） ----------------

export interface TraceMovement {
  movement_id: string;
  material_id: string;
  material_code: string;
  material_name: string;
  warehouse_id: string;
  warehouse_code: string;
  warehouse_name: string;
  direction: string;
  quantity: string;
  date: string;
  document_type: string;
  document_id: string;
  document_code: string;
  reference_document_type: string | null;
  reference_document_id: string | null;
  reference_document_code: string | null;
}

export interface TraceReceipt {
  receipt_id: string;
  code: string;
  warehouse_id: string;
  warehouse_name: string;
  date: string;
  supplier: string;
  status: string;
  reversed: boolean;
  reversal_code: string | null;
  quantity: string;
}

export interface TraceProcurement {
  available: boolean;
  order_id: string;
  order_code: string;
  supplier_name: string;
  procurement_receipt_id: string;
  batch_no: number;
  received_on: string;
  acceptances: Array<Record<string, unknown>>;
  message: string;
}

export interface AllocationSourceTrace {
  allocation_id: string;
  outbound_movement_id: string;
  inbound_movement_id: string;
  receipt_id: string;
  material_id: string;
  material_code: string;
  material_name: string;
  warehouse_id: string;
  warehouse_name: string;
  allocated_quantity: string;
  status: string;
  note: string;
  created_at: string;
  inbound_movement: TraceMovement | null;
  receipt: TraceReceipt | null;
  procurement: TraceProcurement;
  traceable: boolean;
  untraceable_reason: string;
}

export interface UsageLinkTrace {
  link_id: string;
  usage_record_id: string;
  movement_id: string;
  material_id: string;
  material_code: string;
  material_name: string;
  warehouse_id: string;
  warehouse_name: string;
  linked_quantity: string;
  movement: TraceMovement | null;
  receipt: TraceReceipt | null;
  procurement: TraceProcurement;
  allocated_quantity: string;
  unallocated_quantity: string;
  total_allocated_quantity?: string;
  valid_allocated_quantity?: string;
  invalid_allocated_quantity?: string;
  uncovered_quantity?: string;
  allocation_status: "unallocated" | "partial" | "full" | "invalid";
  sources: AllocationSourceTrace[];
  traceable: boolean;
  untraceable_reason: string;
}

export interface UsageTrace {
  usage_record_id: string;
  material_id: string | null;
  material_code: string;
  material_name: string;
  specification: string;
  unit: string;
  usage_location: string;
  wbs_task_id: string | null;
  used_quantity: string | null;
  issued_quantity: string;
  difference_quantity: string | null;
  traceable: boolean;
  untraceable_reason: string;
  links: UsageLinkTrace[];
}

export interface SiteLogTrace {
  site_log_id: string;
  log_no: string;
  log_date: string;
  status: string;
  title: string;
  construction_location: string;
  wbs_tasks: Array<{ id: string; code: string; name: string }>;
  usages: UsageTrace[];
  traceable: boolean;
  untraceable_reason: string;
}

export interface WbsUsageRow {
  material_id: string;
  material_code: string;
  material_name: string;
  unit: string;
  used_quantity: string;
  issued_quantity: string;
  difference_quantity: string;
  usage_count: number;
  untraceable_count: number;
}

export interface WbsTraceSummary {
  wbs_task_id: string;
  wbs_task_code: string;
  wbs_task_name: string;
  rows: WbsUsageRow[];
  total_used: string;
  total_issued: string;
}

export interface ProjectTraceSummary {
  usage_record_count: number;
  traceable_usage_count: number;
  untraceable_usage_count: number;
  total_used: string;
  total_issued: string;
  difference_quantity: string;
  materials: WbsUsageRow[];
}

export interface ReceiptUsageRow {
  movement_id: string;
  movement_document_type: string;
  movement_document_code: string;
  quantity: string;
  usage_record_id: string;
  site_log_id: string;
  log_no: string;
  log_date: string;
  wbs_task_id: string | null;
  used_quantity: string | null;
  link_id: string;
  linked_quantity: string;
}

export interface ReceiptUsageDestinations {
  receipt_id: string;
  code: string;
  material_id: string;
  status: string;
  reversed: boolean;
  lines: ReceiptUsageRow[];
  unlinked_movement_count: number;
}

function materialTracePath(projectId: string) {
  return `/api/v1/projects/${encodeURIComponent(projectId)}/material-trace`;
}

export function getSiteLogMaterialTrace(projectId: string, siteLogId: string) {
  return apiGetEnvelope<SiteLogTrace>(
    `${materialTracePath(projectId)}/site-logs/${encodeURIComponent(siteLogId)}`,
  );
}

export function getReceiptUsageDestinations(projectId: string, receiptId: string) {
  return apiGetEnvelope<ReceiptUsageDestinations>(
    `${materialTracePath(projectId)}/receipts/${encodeURIComponent(receiptId)}`,
  );
}

export function getWbsMaterialTrace(projectId: string, wbsTaskId: string) {
  return apiGetEnvelope<WbsTraceSummary>(
    `${materialTracePath(projectId)}/wbs/${encodeURIComponent(wbsTaskId)}`,
  );
}

export function getProjectMaterialTrace(projectId: string) {
  return apiGetEnvelope<ProjectTraceSummary>(materialTracePath(projectId));
}

// ---------------- 库存出库来源分配（P1-INTEGRATION-017） ----------------

export interface AllocationTotals {
  total_quantity: string;
  allocated_quantity: string;
  valid_allocated_quantity?: string;
  invalid_allocated_quantity?: string;
  remaining_quantity: string;
  allocation_count: number;
  status: "unallocated" | "partial" | "full";
}

export interface AllocationView {
  id: string;
  outbound_movement_id: string;
  inbound_movement_id: string;
  receipt_id: string;
  material_id: string;
  material_code: string;
  material_name: string;
  warehouse_id: string;
  warehouse_name: string;
  allocated_quantity: string;
  status: string;
  note: string;
  created_at: string;
  inbound_movement: TraceMovement | null;
  receipt: TraceReceipt | null;
  procurement: TraceProcurement;
  traceable: boolean;
  untraceable_reason: string;
}

export interface InboundCandidate {
  movement_id: string;
  document_code: string;
  material_id: string;
  material_code: string;
  material_name: string;
  warehouse_id: string;
  warehouse_name: string;
  date: string;
  quantity: string;
  allocated_quantity: string;
  remaining_quantity: string;
  receipt_id: string;
  receipt_code: string;
  receipt_status: string;
  status: "allocatable" | "invalid";
  invalid_reason: string;
}

export interface OutboundSources {
  outbound_movement: TraceMovement;
  totals: AllocationTotals;
  allocations: AllocationView[];
  candidates: InboundCandidate[];
}

export interface InboundDestinationRow {
  allocation_id: string;
  outbound_movement_id: string;
  outbound_document_type: string;
  outbound_document_code: string;
  material_id: string;
  material_code: string;
  material_name: string;
  allocated_quantity: string;
  status: string;
  traceable: boolean;
  untraceable_reason: string;
}

export interface InboundDestinations {
  inbound_movement: TraceMovement;
  receipt: TraceReceipt | null;
  procurement: TraceProcurement;
  totals: AllocationTotals;
  destinations: InboundDestinationRow[];
}

export interface ReceiptAllocationSummary {
  receipt_id: string;
  code: string;
  reversed: boolean;
  inbound_movements: InboundCandidate[];
  destinations: InboundDestinationRow[];
  allocated_quantity: string;
  valid_allocated_quantity?: string;
  invalid_allocated_quantity?: string;
}

export interface ProjectAllocationSummary {
  outbound_movement_count: number;
  allocatable_outbound_count: number;
  fully_allocated_outbound_count: number;
  partially_allocated_outbound_count: number;
  unallocated_outbound_count: number;
  allocation_count: number;
  traceable_allocation_count: number;
  invalid_allocation_count: number;
  invalid_inbound_movement_count: number;
  valid_allocated_quantity?: string;
  invalid_allocated_quantity?: string;
  uncovered_outbound_quantity?: string;
}

export interface WbsMaterialSourceRow {
  material_id: string;
  material_code: string;
  material_name: string;
  allocated_quantity: string;
  invalid_allocated_quantity?: string;
  receipt_ids: string[];
  order_ids: string[];
  allocation_count: number;
}

export interface WbsAllocationSummary {
  wbs_task_id: string;
  wbs_task_code: string;
  wbs_task_name: string;
  rows: WbsMaterialSourceRow[];
  total_allocated: string;
  total_invalid_allocated?: string;
  invalid_allocation_count?: number;
  unallocated_outbound_count: number;
}

export interface AllocationInput {
  outbound_movement_id: string;
  inbound_movement_id: string;
  allocated_quantity: string;
  note?: string;
}

function allocationsPath(projectId: string) {
  return `/api/v1/projects/${encodeURIComponent(projectId)}/inventory-allocations`;
}

export function getOutboundSources(projectId: string, movementId: string) {
  return apiGetEnvelope<OutboundSources>(
    `${allocationsPath(projectId)}/outbounds/${encodeURIComponent(movementId)}`,
  );
}

export function getInboundDestinations(projectId: string, movementId: string) {
  return apiGetEnvelope<InboundDestinations>(
    `${allocationsPath(projectId)}/inbounds/${encodeURIComponent(movementId)}`,
  );
}

export function getReceiptAllocationSummary(projectId: string, receiptId: string) {
  return apiGetEnvelope<ReceiptAllocationSummary>(
    `${allocationsPath(projectId)}/receipts/${encodeURIComponent(receiptId)}`,
  );
}

export function getWbsAllocationSummary(projectId: string, wbsTaskId: string) {
  return apiGetEnvelope<WbsAllocationSummary>(
    `${allocationsPath(projectId)}/wbs/${encodeURIComponent(wbsTaskId)}`,
  );
}

export function getProjectAllocationSummary(projectId: string) {
  return apiGetEnvelope<ProjectAllocationSummary>(allocationsPath(projectId));
}

export async function createAllocation(
  projectId: string,
  body: AllocationInput,
  options: ApiClientOptions = {},
) {
  return apiRequest<ApiEnvelope<AllocationView>>(`${allocationsPath(projectId)}/allocations`, {
    ...options,
    method: "POST",
    body,
  });
}

// ---------------- 材料实际消耗成本归集（P1-INTEGRATION-018） ----------------
export interface MaterialCostSourceLine {
  allocation_id: string;
  movement_id: string;
  inbound_movement_id: string;
  receipt_id: string;
  order_id: string;
  order_code: string;
  order_line_id: string;
  procurement_receipt_id: string;
  allocated_quantity: string;
  verified_quantity: string;
  already_allocated_quantity: string;
  remaining_quantity: string;
  status: string;
  traceable: boolean;
  amount_status: "verifiable" | "amount_unverifiable";
  untraceable_reason: string;
  amount_unverifiable_reason: string;
  price_source: string;
  unit_price: string | null;
  tax_rate: string | null;
  preview_amount: string | null;
  reversed_quantity: string;
  reversed_amount: string;
  remaining_amount: string | null;
  records: MaterialCostAllocationRecord[];
  history: AllocationHistoryLine[];
}

export interface UsageCostPreview {
  site_log_id: string;
  log_no: string;
  log_date: string;
  usage_record_id: string;
  material_id: string;
  material_code: string;
  material_name: string;
  specification: string;
  unit: string;
  category_id: string;
  category_name: string;
  wbs_task_id: string | null;
  registered_quantity: string | null;
  issued_quantity: string;
  traceable_quantity: string;
  verified_quantity: string;
  invalid_source_quantity: string;
  uncovered_quantity: string;
  uncovered_issue_quantity: string;
  blocked_quantity: string;
  registered_unlinked_quantity: string;
  already_allocated_quantity: string;
  remaining_allocatable_quantity: string;
  reversed_quantity: string;
  reversed_amount: string;
  amount_status: "verifiable" | "amount_unverifiable";
  preview_amount: string | null;
  amount_unverifiable_quantity: string;
  amount_unverifiable_reason: string;
  status: "allocated" | "partial" | "not_allocatable" | "blocked";
  reasons: string[];
  sources: MaterialCostSourceLine[];
  rule: string;
}

export interface MaterialCostAllocationRecord {
  id: string;
  project_id: string;
  site_log_id: string;
  log_no: string;
  log_date: string;
  usage_record_id: string;
  material_id: string;
  material_code: string;
  material_name: string;
  specification: string;
  unit: string;
  category_id: string;
  category_name: string;
  wbs_task_id: string | null;
  wbs_task_code: string;
  wbs_task_name: string;
  movement_id: string;
  movement_document_id: string;
  movement_document_code: string;
  warehouse_id: string;
  warehouse_name: string;
  quantity: string;
  unit_price: string;
  tax_rate: string;
  amount: string;
  price_source: string;
  subject_id: string;
  subject_code: string;
  subject_name: string;
  order_id: string;
  order_code: string;
  order_line_id: string;
  procurement_receipt_id: string;
  receipt_id: string;
  inbound_movement_id: string;
  allocation_id: string;
  request_id: string;
  requested_quantity: string;
  cost_status: "recorded";
  note: string;
  created_at: string;
}

export interface MaterialCostAllocationResult {
  record: MaterialCostAllocationRecord;
  idempotent_replay: boolean;
}

export interface MaterialCostReversalInput {
  original_allocation_id: string;
  request_id: string;
  quantity: string;
  reason: string;
}

export interface MaterialCostReversalRecord {
  id: string;
  project_id: string;
  original_allocation_id: string;
  usage_record_id: string;
  movement_id: string;
  allocation_id: string;
  request_id: string;
  quantity: string;
  amount: string;
  reason: string;
  unit_price: string;
  tax_rate: string;
  price_source: string;
  order_id: string;
  order_code: string;
  order_line_id: string;
  procurement_receipt_id: string;
  receipt_id: string;
  inbound_movement_id: string;
  material_id: string;
  material_code: string;
  material_name: string;
  category_id: string;
  category_name: string;
  wbs_task_id: string | null;
  wbs_task_code: string;
  wbs_task_name: string;
  created_at: string;
}

export interface ReversalResult {
  record: MaterialCostReversalRecord;
  idempotent_replay: boolean;
}

export interface AllocationHistoryLine {
  record: MaterialCostAllocationRecord;
  reversed_quantity: string;
  reversed_amount: string;
  remaining_quantity: string;
  remaining_amount: string;
  reversals: MaterialCostReversalRecord[];
}

export interface MaterialCostRow {
  key: string;
  code: string;
  name: string;
  unit: string;
  category_id: string;
  category_name: string;
  wbs_task_id: string | null;
  wbs_task_code: string;
  wbs_task_name: string;
  allocated_amount: string;
  allocated_quantity: string;
  reversed_amount: string;
  reversed_quantity: string;
  reversal_count: number;
  verified_quantity: string;
  invalid_source_quantity: string;
  uncovered_quantity: string;
  pending_quantity: string;
  unverifiable_quantity: string;
  pending_amount: string;
  allocation_count: number;
}

export interface MaterialCostSummary {
  project_id: string;
  currency: string;
  allocated_amount: string;
  allocated_quantity: string;
  reversed_amount: string;
  reversed_quantity: string;
  reversal_count: number;
  allocation_count: number;
  verified_quantity: string;
  invalid_source_quantity: string;
  uncovered_quantity: string;
  registered_quantity: string;
  pending_quantity: string;
  unverifiable_quantity: string;
  pending_amount: string;
  amount_unverifiable_quantity: string;
  blocked_usage_count: number;
  pending_usage_count: number;
  amount_unverifiable_source_count: number;
  subject_id: string;
  subject_code: string;
  subject_name: string;
  budget_amount: string | null;
  contract_amount: string | null;
  confirmed_expense_amount: string | null;
  rule: string;
  boundary: string;
  by_wbs: MaterialCostRow[];
  by_category: MaterialCostRow[];
  by_material: MaterialCostRow[];
  pending_rows: MaterialCostRow[];
}

export interface MaterialCostDetail {
  summary: MaterialCostSummary;
  records: MaterialCostAllocationRecord[];
  reversals: MaterialCostReversalRecord[];
}

export interface WbsMaterialCost {
  wbs_task_id: string;
  wbs_task_code: string;
  wbs_task_name: string;
  rows: MaterialCostRow[];
  allocated_amount: string;
  allocated_quantity: string;
  reversed_amount: string;
  reversed_quantity: string;
  reversal_count: number;
  verified_quantity: string;
  invalid_source_quantity: string;
  uncovered_quantity: string;
  pending_quantity: string;
  unverifiable_quantity: string;
  pending_amount: string;
  allocation_count: number;
  rule: string;
}

export interface MaterialCostAllocationInput {
  site_log_id: string;
  usage_record_id: string;
  movement_id: string;
  allocation_id: string;
  request_id: string;
  quantity?: string;
  note?: string;
}

function materialCostPath(projectId: string) {
  return `/api/v1/projects/${encodeURIComponent(projectId)}/material-costs`;
}

export function getMaterialCostSummary(projectId: string) {
  return apiGetEnvelope<MaterialCostSummary>(materialCostPath(projectId));
}

export function getMaterialCostDetail(projectId: string) {
  return apiGetEnvelope<MaterialCostDetail>(`${materialCostPath(projectId)}/detail`);
}

export function getWbsMaterialCost(projectId: string, wbsTaskId: string) {
  return apiGetEnvelope<WbsMaterialCost>(
    `${materialCostPath(projectId)}/wbs/${encodeURIComponent(wbsTaskId)}`,
  );
}

export function getSiteLogCostPreview(projectId: string, siteLogId: string) {
  return apiGetEnvelope<UsageCostPreview[]>(
    `${materialCostPath(projectId)}/previews/${encodeURIComponent(siteLogId)}`,
  );
}

export function getUsageCostPreview(
  projectId: string,
  siteLogId: string,
  usageRecordId: string,
) {
  return apiGetEnvelope<UsageCostPreview>(
    `${materialCostPath(projectId)}/previews/${encodeURIComponent(siteLogId)}/usages/${encodeURIComponent(usageRecordId)}`,
  );
}

export async function createMaterialCostAllocation(
  projectId: string,
  body: MaterialCostAllocationInput,
  options: ApiClientOptions = {},
) {
  return apiRequest<ApiEnvelope<MaterialCostAllocationResult>>(
    `${materialCostPath(projectId)}/allocations`,
    {
      ...options,
      method: "POST",
      body,
    },
  );
}

export async function createMaterialCostReversal(
  projectId: string,
  body: MaterialCostReversalInput,
  options: ApiClientOptions = {},
) {
  return apiRequest<ApiEnvelope<ReversalResult>>(
    `${materialCostPath(projectId)}/reversals`,
    {
      ...options,
      method: "POST",
      body,
    },
  );
}

export function getMaterialCostReversals(projectId: string) {
  return apiGetEnvelope<MaterialCostReversalRecord[]>(`${materialCostPath(projectId)}/reversals`);
}

export function updateProcurementOrder(
  projectId: string,
  orderId: string,
  body: { expected_delivery_date?: string; remark?: string; supplier_id?: string },
) {
  return apiRequest<PurchaseOrder>(`${procurementPath(projectId)}/orders/${orderId}`, {
    method: "PATCH",
    body,
  });
}

export function changeProcurementOrderStatus(
  projectId: string,
  orderId: string,
  body: StatusInput,
) {
  return apiRequest<PurchaseOrder>(`${procurementPath(projectId)}/orders/${orderId}/status`, {
    method: "POST",
    body,
  });
}

export function listProcurementReceipts(projectId: string, orderId = "") {
  const suffix = queryString({ order_id: orderId || undefined, limit: "100" });
  return apiGetEnvelope<Receipt[]>(`${procurementPath(projectId)}/receipts${suffix}`);
}

export function registerProcurementReceipt(
  projectId: string,
  orderId: string,
  body: ReceiptInput,
) {
  return apiRequest<Receipt>(`${procurementPath(projectId)}/orders/${orderId}/receipts`, {
    method: "POST",
    body,
  });
}

export function acceptProcurementReceipt(
  projectId: string,
  receiptId: string,
  body: AcceptanceInput,
) {
  return apiRequest<Receipt>(`${procurementPath(projectId)}/receipts/${receiptId}/acceptance`, {
    method: "POST",
    body,
  });
}

export function registerProcurementReturn(
  projectId: string,
  receiptId: string,
  body: ReturnInput,
) {
  return apiRequest<Receipt>(`${procurementPath(projectId)}/receipts/${receiptId}/returns`, {
    method: "POST",
    body,
  });
}

export function getProcurementLedger(projectId: string, filters: LedgerFilters = {}) {
  const suffix = queryString({ ...filters });
  return apiGetEnvelope<ProcurementLedger>(`${procurementPath(projectId)}/ledger${suffix}`);
}

/** 物料管理。数量与金额均由后端以 Decimal 字符串返回，前端不做余额推算。 */
const materialsPath = (projectId: string) => `${projectPath(projectId)}/materials`;

async function writeMaterial<T>(
  path: string,
  method: ApiMethod,
  body: unknown,
): Promise<T> {
  const response = await apiRequest<ApiEnvelope<T>>(path, { method, body });
  return response.data;
}

/** 物料管理 API 契约：字段命名与 apps/api/app/modules/materials.py 保持一致。 */

export type MaterialEnabledStatus = "active" | "disabled";
export type DocumentStatus = "draft" | "confirmed";
export type TransferStatus = "draft" | "confirmed" | "completed";
export type StocktakeStatus = "draft" | "submitted" | "confirmed";
export type MovementDirection = "in" | "out";
export type MaterialDocumentType =
  | "receipt"
  | "receipt_reverse"
  | "issue"
  | "transfer"
  | "stocktake"
  | "requisition"
  | "return";
export type StocktakeResult = "gain" | "loss" | "none";
export type AlertThresholdSource = "stock" | "material";

export interface MaterialsOverview {
  project_id: string;
  category_count: number;
  unit_count: number;
  material_count: number;
  warehouse_count: number;
  stock_record_count: number;
  movement_count: number;
  receipt_count: number;
  issue_count: number;
  transfer_count: number;
  stocktake_count: number;
  requisition_count: number;
  return_count: number;
  draft_document_count: number;
  confirmed_document_count: number;
  total_quantity: string;
  available_quantity: string;
  locked_quantity: string;
  alert_count: number;
}

export interface RequisitionSummary {
  project_id: string;
  requisition_count: number;
  confirmed_count: number;
  draft_count: number;
  total_quantity: string;
  materials: RequisitionSummaryRow[];
}

export interface RequisitionSummaryRow {
  material_id: string;
  material_code: string;
  material_name: string;
  specification: string;
  unit_code: string;
  unit_name: string;
  requisition_count: number;
  line_count: number;
  quantity: string;
  confirmed_quantity: string;
  draft_quantity: string;
}

export interface CategoryInput {
  code: string;
  name: string;
  parent_id?: string | null;
  note?: string;
  sort_order?: number;
}

export interface CategoryPatch {
  code?: string | null;
  name?: string | null;
  parent_id?: string | null;
  note?: string | null;
  sort_order?: number | null;
}

export interface MaterialCategory {
  project_id: string;
  id: string;
  code: string;
  name: string;
  parent_id: string | null;
  note: string;
  sort_order: number;
  status: MaterialEnabledStatus;
  created_at: string;
  updated_at: string;
}

export interface UnitInput {
  code: string;
  name: string;
  note?: string;
}

export interface UnitPatch {
  code?: string | null;
  name?: string | null;
  note?: string | null;
}

export interface UnitOfMeasure {
  project_id: string;
  id: string;
  code: string;
  name: string;
  note: string;
  status: MaterialEnabledStatus;
  created_at: string;
  updated_at: string;
}

export interface MaterialInput {
  name: string;
  category_id: string;
  unit_id: string;
  specification?: string;
  brand?: string;
  technical_params?: string;
  note?: string;
  min_stock: string;
}

export interface MaterialPatch {
  name?: string | null;
  category_id?: string | null;
  unit_id?: string | null;
  specification?: string | null;
  brand?: string | null;
  technical_params?: string | null;
  note?: string | null;
  min_stock?: string | null;
}

export interface Material {
  project_id: string;
  id: string;
  code: string;
  name: string;
  category_id: string;
  unit_id: string;
  specification: string;
  brand: string;
  technical_params: string;
  note: string;
  min_stock: string;
  status: MaterialEnabledStatus;
  created_at: string;
  updated_at: string;
}

export interface WarehouseInput {
  code: string;
  name: string;
  address?: string;
  manager?: string;
  contact?: string;
  note?: string;
}

export interface WarehousePatch {
  code?: string | null;
  name?: string | null;
  address?: string | null;
  manager?: string | null;
  contact?: string | null;
  note?: string | null;
}

export interface Warehouse {
  project_id: string;
  id: string;
  code: string;
  name: string;
  address: string;
  manager: string;
  contact: string;
  note: string;
  status: MaterialEnabledStatus;
  created_at: string;
  updated_at: string;
}

export interface Stock {
  id: string;
  project_id: string;
  material_id: string;
  material_code: string;
  material_name: string;
  warehouse_id: string;
  warehouse_code: string;
  warehouse_name: string;
  quantity: string;
  available_quantity: string;
  locked_quantity: string;
  cumulative_in: string;
  cumulative_out: string;
  min_stock: string | null;
  last_movement_at: string | null;
}

export interface StockMinStockInput {
  min_stock: string;
}

export interface MaterialDocumentLine {
  id: string;
  line_no: number;
  material_id: string;
  material_code: string;
  material_name: string;
  specification: string;
  unit_code: string;
  unit_name: string;
  quantity: string;
  note: string;
}

export interface MaterialStocktakeLine extends MaterialDocumentLine {
  system_quantity: string;
  actual_quantity: string;
  variance: string;
  result: StocktakeResult;
}

export interface MaterialDocumentLineInput {
  material_id: string;
  quantity: string;
  note?: string;
}

export interface MaterialReceiptLineInput extends MaterialDocumentLineInput {}

export interface MaterialStocktakeLineInput {
  material_id: string;
  actual_quantity: string;
  note?: string;
}

export interface MaterialFilters {
  search?: string;
  category_id?: string;
  unit_id?: string;
  status?: MaterialEnabledStatus;
}

export interface CategoryFilters {
  status?: MaterialEnabledStatus;
  search?: string;
}

export interface UnitFilters {
  status?: MaterialEnabledStatus;
  search?: string;
}

export interface WarehouseFilters {
  search?: string;
  status?: MaterialEnabledStatus;
}

export interface StockFilters {
  material_id?: string;
  warehouse_id?: string;
}

export interface StockMovementFilters {
  material_id?: string;
  warehouse_id?: string;
  direction?: MovementDirection;
  document_type?: MaterialDocumentType;
  document_id?: string;
  date_from?: string;
  date_to?: string;
}

export interface ReceiptFilters {
  status?: DocumentStatus;
  warehouse_id?: string;
}

export interface IssueFilters {
  status?: DocumentStatus;
  warehouse_id?: string;
}

export interface TransferFilters {
  status?: TransferStatus;
  warehouse_id?: string;
}

export interface StocktakeFilters {
  status?: StocktakeStatus;
  warehouse_id?: string;
}

export interface RequisitionFilters {
  status?: DocumentStatus;
  warehouse_id?: string;
  search?: string;
}

export interface ReturnFilters {
  status?: DocumentStatus;
}

export interface AlertFilters {
  warehouse_id?: string;
  category_id?: string;
}

export interface RequisitionSummaryFilters {
  status?: DocumentStatus;
  warehouse_id?: string;
  date_from?: string;
  date_to?: string;
}

export interface MaterialReceiptInput {
  warehouse_id: string;
  date: string;
  supplier: string;
  operator: string;
  reason: string;
  note?: string;
  lines: MaterialDocumentLineInput[];
}

export interface MaterialReceiptPatch {
  warehouse_id?: string | null;
  date?: string | null;
  supplier?: string | null;
  operator?: string | null;
  reason?: string | null;
  note?: string | null;
  lines?: MaterialDocumentLineInput[] | null;
}

export interface MaterialReceipt {
  project_id: string;
  id: string;
  code: string;
  warehouse_id: string;
  warehouse_code: string;
  warehouse_name: string;
  date: string;
  supplier: string;
  operator: string;
  reason: string;
  note: string;
  lines: MaterialDocumentLine[];
  status: DocumentStatus;
  created_at: string;
  updated_at: string;
  confirmed_at: string | null;
  reversal_id: string | null;
  reversal_code: string | null;
  reversed_at: string | null;
}

export interface MaterialIssueInput {
  warehouse_id: string;
  date: string;
  requester: string;
  department: string;
  use_location: string;
  operator: string;
  reason: string;
  note?: string;
  lines: MaterialDocumentLineInput[];
}

export interface MaterialIssuePatch {
  warehouse_id?: string | null;
  date?: string | null;
  requester?: string | null;
  department?: string | null;
  use_location?: string | null;
  operator?: string | null;
  reason?: string | null;
  note?: string | null;
  lines?: MaterialDocumentLineInput[] | null;
}

export interface MaterialIssue {
  project_id: string;
  id: string;
  code: string;
  warehouse_id: string;
  warehouse_code: string;
  warehouse_name: string;
  date: string;
  requester: string;
  department: string;
  use_location: string;
  operator: string;
  reason: string;
  note: string;
  lines: MaterialDocumentLine[];
  status: DocumentStatus;
  created_at: string;
  updated_at: string;
  confirmed_at: string | null;
}

export interface MaterialTransferInput {
  from_warehouse_id: string;
  to_warehouse_id: string;
  date: string;
  operator: string;
  reason: string;
  note?: string;
  lines: MaterialDocumentLineInput[];
}

export interface MaterialTransfer {
  project_id: string;
  id: string;
  code: string;
  from_warehouse_id: string;
  from_warehouse_code: string;
  from_warehouse_name: string;
  to_warehouse_id: string;
  to_warehouse_code: string;
  to_warehouse_name: string;
  date: string;
  operator: string;
  reason: string;
  note: string;
  lines: MaterialDocumentLine[];
  status: TransferStatus;
  created_at: string;
  updated_at: string;
  confirmed_at: string | null;
  completed_at: string | null;
}

export interface MaterialStocktakeInput {
  warehouse_id: string;
  date: string;
  reason: string;
  note?: string;
  operator: string;
  lines: MaterialStocktakeLineInput[];
}

export interface MaterialStocktakePatch {
  warehouse_id?: string | null;
  date?: string | null;
  reason?: string | null;
  note?: string | null;
  operator?: string | null;
  lines?: MaterialStocktakeLineInput[] | null;
}

export interface MaterialStocktake {
  project_id: string;
  id: string;
  code: string;
  warehouse_id: string;
  warehouse_code: string;
  warehouse_name: string;
  date: string;
  reason: string;
  note: string;
  operator: string;
  lines: MaterialStocktakeLine[];
  status: StocktakeStatus;
  gain_quantity: string;
  loss_quantity: string;
  created_at: string;
  updated_at: string;
  submitted_at: string | null;
  confirmed_at: string | null;
}

export interface StockMovement {
  project_id: string;
  id: string;
  material_id: string;
  material_code: string;
  material_name: string;
  warehouse_id: string;
  warehouse_code: string;
  warehouse_name: string;
  direction: MovementDirection;
  quantity: string;
  document_type: MaterialDocumentType;
  document_id: string;
  document_code: string;
  date: string;
  operator: string;
  reason: string;
  note: string;
  reference_document_type: string | null;
  reference_document_id: string | null;
  reference_document_code: string | null;
  before_quantity: string;
  after_quantity: string;
  balance_before: string;
  balance_after: string;
  counterparty_warehouse_id: string | null;
  counterparty_warehouse_name: string | null;
  created_at: string;
}

export interface MaterialAlert {
  project_id: string;
  material_id: string;
  material_code: string;
  material_name: string;
  category_id: string;
  warehouse_id: string;
  warehouse_code: string;
  warehouse_name: string;
  current_quantity: string;
  threshold: string;
  shortage: string;
  threshold_source: AlertThresholdSource;
}

export interface MaterialRequisitionInput {
  warehouse_id: string;
  date: string;
  requester: string;
  department: string;
  use_location: string;
  purpose: string;
  operator: string;
  note?: string;
  lines: MaterialDocumentLineInput[];
}

export interface MaterialRequisitionPatch {
  warehouse_id?: string | null;
  date?: string | null;
  requester?: string | null;
  department?: string | null;
  use_location?: string | null;
  purpose?: string | null;
  operator?: string | null;
  note?: string | null;
  lines?: MaterialDocumentLineInput[] | null;
}

export interface MaterialRequisition {
  project_id: string;
  id: string;
  code: string;
  warehouse_id: string;
  warehouse_code: string;
  warehouse_name: string;
  date: string;
  requester: string;
  department: string;
  use_location: string;
  purpose: string;
  operator: string;
  note: string;
  lines: MaterialDocumentLine[];
  status: DocumentStatus;
  created_at: string;
  updated_at: string;
  confirmed_at: string | null;
  returned_quantity: string;
}

export interface MaterialReturnInput {
  requisition_id: string;
  warehouse_id: string;
  date: string;
  reason: string;
  operator: string;
  note?: string;
  lines: MaterialDocumentLineInput[];
}

export interface MaterialReturn {
  project_id: string;
  id: string;
  code: string;
  requisition_id: string;
  requisition_code: string;
  warehouse_id: string;
  warehouse_code: string;
  warehouse_name: string;
  date: string;
  reason: string;
  operator: string;
  note: string;
  lines: MaterialDocumentLine[];
  status: DocumentStatus;
  created_at: string;
  updated_at: string;
  confirmed_at: string | null;
}

export function getMaterialsOverview(projectId: string) {
  return apiGetEnvelope<MaterialsOverview>(`${materialsPath(projectId)}/overview`);
}

export function listMaterialCategories(projectId: string, filters: CategoryFilters = {}) {
  const suffix = queryString({ ...filters });
  return apiGetEnvelope<MaterialCategory[]>(`${materialsPath(projectId)}/categories${suffix}`);
}

export function getMaterialCategory(projectId: string, categoryId: string) {
  return apiGetEnvelope<MaterialCategory>(
    `${materialsPath(projectId)}/categories/${encodeURIComponent(categoryId)}`,
  );
}

export function createMaterialCategory(projectId: string, body: CategoryInput) {
  return writeMaterial<MaterialCategory>(
    `${materialsPath(projectId)}/categories`,
    "POST",
    body,
  );
}

export function updateMaterialCategory(projectId: string, categoryId: string, body: CategoryPatch) {
  return writeMaterial<MaterialCategory>(
    `${materialsPath(projectId)}/categories/${encodeURIComponent(categoryId)}`,
    "PATCH",
    body,
  );
}

export function disableMaterialCategory(projectId: string, categoryId: string) {
  return writeMaterial<MaterialCategory>(
    `${materialsPath(projectId)}/categories/${encodeURIComponent(categoryId)}/disable`,
    "POST",
    {},
  );
}

export function deleteMaterialCategory(projectId: string, categoryId: string) {
  return writeMaterial<unknown>(
    `${materialsPath(projectId)}/categories/${encodeURIComponent(categoryId)}`,
    "DELETE",
    undefined,
  );
}

export function listMaterialUnits(projectId: string, filters: UnitFilters = {}) {
  const suffix = queryString({ ...filters });
  return apiGetEnvelope<UnitOfMeasure[]>(`${materialsPath(projectId)}/units${suffix}`);
}

export function getMaterialUnit(projectId: string, unitId: string) {
  return apiGetEnvelope<UnitOfMeasure>(
    `${materialsPath(projectId)}/units/${encodeURIComponent(unitId)}`,
  );
}

export function createMaterialUnit(projectId: string, body: UnitInput) {
  return writeMaterial<UnitOfMeasure>(`${materialsPath(projectId)}/units`, "POST", body);
}

export function updateMaterialUnit(projectId: string, unitId: string, body: UnitPatch) {
  return writeMaterial<UnitOfMeasure>(
    `${materialsPath(projectId)}/units/${encodeURIComponent(unitId)}`,
    "PATCH",
    body,
  );
}

export function disableMaterialUnit(projectId: string, unitId: string) {
  return writeMaterial<UnitOfMeasure>(
    `${materialsPath(projectId)}/units/${encodeURIComponent(unitId)}/disable`,
    "POST",
    {},
  );
}

export function deleteMaterialUnit(projectId: string, unitId: string) {
  return writeMaterial<unknown>(
    `${materialsPath(projectId)}/units/${encodeURIComponent(unitId)}`,
    "DELETE",
    undefined,
  );
}

export function listMaterials(projectId: string, filters: MaterialFilters = {}) {
  const suffix = queryString({ ...filters });
  return apiGetEnvelope<Material[]>(`${materialsPath(projectId)}/materials${suffix}`);
}

export function getMaterial(projectId: string, materialId: string) {
  return apiGetEnvelope<Material>(
    `${materialsPath(projectId)}/materials/${encodeURIComponent(materialId)}`,
  );
}

export function createMaterial(projectId: string, body: MaterialInput) {
  return writeMaterial<Material>(`${materialsPath(projectId)}/materials`, "POST", body);
}

export function updateMaterial(projectId: string, materialId: string, body: MaterialPatch) {
  return writeMaterial<Material>(
    `${materialsPath(projectId)}/materials/${encodeURIComponent(materialId)}`,
    "PATCH",
    body,
  );
}

export function disableMaterial(projectId: string, materialId: string) {
  return writeMaterial<Material>(
    `${materialsPath(projectId)}/materials/${encodeURIComponent(materialId)}/disable`,
    "POST",
    {},
  );
}

export function deleteMaterial(projectId: string, materialId: string) {
  return writeMaterial<unknown>(
    `${materialsPath(projectId)}/materials/${encodeURIComponent(materialId)}`,
    "DELETE",
    undefined,
  );
}

export function listMaterialWarehouses(projectId: string, filters: WarehouseFilters = {}) {
  const suffix = queryString({ ...filters });
  return apiGetEnvelope<Warehouse[]>(`${materialsPath(projectId)}/warehouses${suffix}`);
}

export function getMaterialWarehouse(projectId: string, warehouseId: string) {
  return apiGetEnvelope<Warehouse>(
    `${materialsPath(projectId)}/warehouses/${encodeURIComponent(warehouseId)}`,
  );
}

export function createMaterialWarehouse(projectId: string, body: WarehouseInput) {
  return writeMaterial<Warehouse>(`${materialsPath(projectId)}/warehouses`, "POST", body);
}

export function updateMaterialWarehouse(
  projectId: string,
  warehouseId: string,
  body: WarehousePatch,
) {
  return writeMaterial<Warehouse>(
    `${materialsPath(projectId)}/warehouses/${encodeURIComponent(warehouseId)}`,
    "PATCH",
    body,
  );
}

export function disableMaterialWarehouse(projectId: string, warehouseId: string) {
  return writeMaterial<Warehouse>(
    `${materialsPath(projectId)}/warehouses/${encodeURIComponent(warehouseId)}/disable`,
    "POST",
    {},
  );
}

export function deleteMaterialWarehouse(projectId: string, warehouseId: string) {
  return writeMaterial<unknown>(
    `${materialsPath(projectId)}/warehouses/${encodeURIComponent(warehouseId)}`,
    "DELETE",
    undefined,
  );
}

export function listStocks(projectId: string, filters: StockFilters = {}) {
  const suffix = queryString({ ...filters });
  return apiGetEnvelope<Stock[]>(`${materialsPath(projectId)}/stocks${suffix}`);
}

export function getStock(projectId: string, materialId: string, warehouseId: string) {
  return apiGetEnvelope<Stock>(
    `${materialsPath(projectId)}/stocks/${encodeURIComponent(materialId)}/${encodeURIComponent(warehouseId)}`,
  );
}

export function updateStockMinStock(
  projectId: string,
  materialId: string,
  warehouseId: string,
  body: StockMinStockInput,
) {
  return writeMaterial<Stock>(
    `${materialsPath(projectId)}/stocks/${encodeURIComponent(materialId)}/${encodeURIComponent(warehouseId)}/min-stock`,
    "PATCH",
    body,
  );
}

export function listStockMovements(projectId: string, filters: StockMovementFilters = {}) {
  const suffix = queryString({ ...filters });
  return apiGetEnvelope<StockMovement[]>(`${materialsPath(projectId)}/movements${suffix}`);
}

export function listMaterialReceipts(projectId: string, filters: ReceiptFilters = {}) {
  const suffix = queryString({ ...filters });
  return apiGetEnvelope<MaterialReceipt[]>(`${materialsPath(projectId)}/receipts${suffix}`);
}

export function getMaterialReceipt(projectId: string, receiptId: string) {
  return apiGetEnvelope<MaterialReceipt>(
    `${materialsPath(projectId)}/receipts/${encodeURIComponent(receiptId)}`,
  );
}

export function createMaterialReceipt(projectId: string, body: MaterialReceiptInput) {
  return writeMaterial<MaterialReceipt>(`${materialsPath(projectId)}/receipts`, "POST", body);
}

export function updateMaterialReceipt(
  projectId: string,
  receiptId: string,
  body: MaterialReceiptPatch,
) {
  return writeMaterial<MaterialReceipt>(
    `${materialsPath(projectId)}/receipts/${encodeURIComponent(receiptId)}`,
    "PATCH",
    body,
  );
}

export function confirmMaterialReceipt(projectId: string, receiptId: string) {
  return writeMaterial<MaterialReceipt>(
    `${materialsPath(projectId)}/receipts/${encodeURIComponent(receiptId)}/confirm`,
    "POST",
    {},
  );
}

export function reverseMaterialReceipt(projectId: string, receiptId: string) {
  return writeMaterial<MaterialReceipt>(
    `${materialsPath(projectId)}/receipts/${encodeURIComponent(receiptId)}/reverse`,
    "POST",
    {},
  );
}

export function listMaterialIssues(projectId: string, filters: IssueFilters = {}) {
  const suffix = queryString({ ...filters });
  return apiGetEnvelope<MaterialIssue[]>(`${materialsPath(projectId)}/issues${suffix}`);
}

export function getMaterialIssue(projectId: string, issueId: string) {
  return apiGetEnvelope<MaterialIssue>(
    `${materialsPath(projectId)}/issues/${encodeURIComponent(issueId)}`,
  );
}

export function createMaterialIssue(projectId: string, body: MaterialIssueInput) {
  return writeMaterial<MaterialIssue>(`${materialsPath(projectId)}/issues`, "POST", body);
}

export function updateMaterialIssue(projectId: string, issueId: string, body: MaterialIssuePatch) {
  return writeMaterial<MaterialIssue>(
    `${materialsPath(projectId)}/issues/${encodeURIComponent(issueId)}`,
    "PATCH",
    body,
  );
}

export function confirmMaterialIssue(projectId: string, issueId: string) {
  return writeMaterial<MaterialIssue>(
    `${materialsPath(projectId)}/issues/${encodeURIComponent(issueId)}/confirm`,
    "POST",
    {},
  );
}

export function listMaterialTransfers(projectId: string, filters: TransferFilters = {}) {
  const suffix = queryString({ ...filters });
  return apiGetEnvelope<MaterialTransfer[]>(`${materialsPath(projectId)}/transfers${suffix}`);
}

export function getMaterialTransfer(projectId: string, transferId: string) {
  return apiGetEnvelope<MaterialTransfer>(
    `${materialsPath(projectId)}/transfers/${encodeURIComponent(transferId)}`,
  );
}

export function createMaterialTransfer(projectId: string, body: MaterialTransferInput) {
  return writeMaterial<MaterialTransfer>(`${materialsPath(projectId)}/transfers`, "POST", body);
}

export function confirmMaterialTransfer(projectId: string, transferId: string) {
  return writeMaterial<MaterialTransfer>(
    `${materialsPath(projectId)}/transfers/${encodeURIComponent(transferId)}/confirm`,
    "POST",
    {},
  );
}

export function completeMaterialTransfer(projectId: string, transferId: string) {
  return writeMaterial<MaterialTransfer>(
    `${materialsPath(projectId)}/transfers/${encodeURIComponent(transferId)}/complete`,
    "POST",
    {},
  );
}

export function listStocktakes(projectId: string, filters: StocktakeFilters = {}) {
  const suffix = queryString({ ...filters });
  return apiGetEnvelope<MaterialStocktake[]>(`${materialsPath(projectId)}/stocktakes${suffix}`);
}

export function getStocktake(projectId: string, stocktakeId: string) {
  return apiGetEnvelope<MaterialStocktake>(
    `${materialsPath(projectId)}/stocktakes/${encodeURIComponent(stocktakeId)}`,
  );
}

export function createStocktake(projectId: string, body: MaterialStocktakeInput) {
  return writeMaterial<MaterialStocktake>(`${materialsPath(projectId)}/stocktakes`, "POST", body);
}

export function updateStocktake(
  projectId: string,
  stocktakeId: string,
  body: MaterialStocktakePatch,
) {
  return writeMaterial<MaterialStocktake>(
    `${materialsPath(projectId)}/stocktakes/${encodeURIComponent(stocktakeId)}`,
    "PATCH",
    body,
  );
}

export function submitStocktake(projectId: string, stocktakeId: string) {
  return writeMaterial<MaterialStocktake>(
    `${materialsPath(projectId)}/stocktakes/${encodeURIComponent(stocktakeId)}/submit`,
    "POST",
    {},
  );
}

export function confirmStocktake(projectId: string, stocktakeId: string) {
  return writeMaterial<MaterialStocktake>(
    `${materialsPath(projectId)}/stocktakes/${encodeURIComponent(stocktakeId)}/confirm`,
    "POST",
    {},
  );
}

export function listMaterialAlerts(projectId: string, filters: AlertFilters = {}) {
  const suffix = queryString({ ...filters });
  return apiGetEnvelope<MaterialAlert[]>(`${materialsPath(projectId)}/alerts${suffix}`);
}

export function listMaterialRequisitions(projectId: string, filters: RequisitionFilters = {}) {
  const suffix = queryString({ ...filters });
  return apiGetEnvelope<MaterialRequisition[]>(`${materialsPath(projectId)}/requisitions${suffix}`);
}

export function getRequisitionSummary(projectId: string, filters: RequisitionSummaryFilters = {}) {
  const suffix = queryString({ ...filters });
  return apiGetEnvelope<RequisitionSummary>(`${materialsPath(projectId)}/requisitions/summary${suffix}`);
}

export function getMaterialRequisition(projectId: string, requisitionId: string) {
  return apiGetEnvelope<MaterialRequisition>(
    `${materialsPath(projectId)}/requisitions/${encodeURIComponent(requisitionId)}`,
  );
}

export function createMaterialRequisition(projectId: string, body: MaterialRequisitionInput) {
  return writeMaterial<MaterialRequisition>(
    `${materialsPath(projectId)}/requisitions`,
    "POST",
    body,
  );
}

export function updateMaterialRequisition(
  projectId: string,
  requisitionId: string,
  body: MaterialRequisitionPatch,
) {
  return writeMaterial<MaterialRequisition>(
    `${materialsPath(projectId)}/requisitions/${encodeURIComponent(requisitionId)}`,
    "PATCH",
    body,
  );
}

export function confirmMaterialRequisition(projectId: string, requisitionId: string) {
  return writeMaterial<MaterialRequisition>(
    `${materialsPath(projectId)}/requisitions/${encodeURIComponent(requisitionId)}/confirm`,
    "POST",
    {},
  );
}

export function listMaterialReturns(projectId: string, filters: ReturnFilters = {}) {
  const suffix = queryString({ ...filters });
  return apiGetEnvelope<MaterialReturn[]>(`${materialsPath(projectId)}/returns${suffix}`);
}

export function getMaterialReturn(projectId: string, returnId: string) {
  return apiGetEnvelope<MaterialReturn>(
    `${materialsPath(projectId)}/returns/${encodeURIComponent(returnId)}`,
  );
}

export function createMaterialReturn(projectId: string, body: MaterialReturnInput) {
  return writeMaterial<MaterialReturn>(`${materialsPath(projectId)}/returns`, "POST", body);
}

export function confirmMaterialReturn(projectId: string, returnId: string) {
  return writeMaterial<MaterialReturn>(
    `${materialsPath(projectId)}/returns/${encodeURIComponent(returnId)}/confirm`,
    "POST",
    {},
  );
}

/**
 * 后勤管理。基础路径 /api/v1/projects/{projectId}/logistics。
 * Decimal、日期与时间字段均以后端字符串返回，前端不做金额/数量推算。
 * 数据由后端内存仓储提供，服务重启即丢失。
 */
const logisticsPath = (projectId: string) => `${projectPath(projectId)}/logistics`;

async function writeLogistics<T>(
  path: string,
  method: ApiMethod,
  body: unknown,
): Promise<T> {
  const response = await apiRequest<ApiEnvelope<T>>(path, { method, body });
  return response.data;
}

/* 后勤管理 API 客户端 —— 字段与 apps/api/app/modules/logistics.py 的响应模型逐一对应。 */

/** 后勤各列表接口共用的筛选、分页参数；未提供的字段不会出现在查询串中。 */
export interface LogisticsListFilters {
  status?: string;
  type?: string;
  category?: string;
  search?: string;
  month?: string;
  location?: string;
  facility_id?: string;
  department?: string;
  assignee?: string;
  urgency?: string;
  area?: string;
  overdue?: boolean;
  page?: number;
  limit?: number;
}

function logisticsQuery(filters: LogisticsListFilters): string {
  return queryString({
    status: filters.status,
    type: filters.type,
    category: filters.category,
    search: filters.search,
    month: filters.month,
    location: filters.location,
    facility_id: filters.facility_id,
    department: filters.department,
    assignee: filters.assignee,
    urgency: filters.urgency,
    area: filters.area,
    overdue: filters.overdue === undefined ? undefined : filters.overdue ? "true" : "false",
    page: filters.page ? String(filters.page) : undefined,
    limit: filters.limit ? String(filters.limit) : undefined,
  });
}

/** 设施状态事件。 */
export interface LogisticsFacilityEvent {
  from_status: string | null;
  to_status: string;
  action: string;
  operator: string;
  note: string;
  created_at: string;
}

/** 申请 / 任务 / 维修的动作记录。 */
export interface LogisticsActionEvent {
  action: string;
  operator: string;
  note: string;
  created_at: string;
}

/** 申请状态事件。 */
export interface LogisticsRequestEvent extends LogisticsActionEvent {
  from_status: string;
  to_status: string;
}

/** 后勤总览：全部字段由后端计算，前端只做展示。 */
export interface LogisticsOverview {
  project_id: string;
  resource_count: number;
  resources_by_status: Record<string, number>;
  facility_count: number;
  facilities_by_status: Record<string, number>;
  pending_request_count: number;
  processing_task_count: number;
  pending_acceptance_task_count: number;
  overdue_task_count: number;
  maintenance_total: number;
  maintenance_completed: number;
  maintenance_completion_rate: string;
  inspection_total: number;
  inspection_completed: number;
  inspection_completion_rate: string;
  inspection_abnormal_count: number;
  expense_current_month_total: string;
  evaluation_count: number;
  evaluation_average_score: string;
}

export function getLogisticsOverview(projectId: string) {
  return apiGetEnvelope<LogisticsOverview>(`${logisticsPath(projectId)}/overview`);
}

/* ----------------------------- 后勤资源档案 ----------------------------- */

export interface LogisticsResource {
  id: string;
  project_id: string;
  code: string;
  name: string;
  category: string;
  specification: string;
  quantity: string;
  unit: string;
  location: string;
  owner: string;
  activation_date: string | null;
  status: string;
  note: string;
  created_at: string;
  updated_at: string;
}

export interface LogisticsResourceInput {
  name: string;
  category: string;
  specification?: string;
  quantity?: string;
  unit?: string;
  location?: string;
  owner?: string;
  activation_date?: string | null;
  note?: string;
}

export function listLogisticsResources(projectId: string, filters: LogisticsListFilters = {}) {
  return apiGetEnvelope<LogisticsResource[]>(
    `${logisticsPath(projectId)}/resources${logisticsQuery(filters)}`,
  );
}

export function getLogisticsResource(projectId: string, resourceId: string) {
  return apiGetEnvelope<LogisticsResource>(
    `${logisticsPath(projectId)}/resources/${encodeURIComponent(resourceId)}`,
  );
}

export function createLogisticsResource(projectId: string, body: LogisticsResourceInput) {
  return writeLogistics<LogisticsResource>(`${logisticsPath(projectId)}/resources`, "POST", body);
}

export function updateLogisticsResource(
  projectId: string,
  resourceId: string,
  body: Partial<LogisticsResourceInput>,
) {
  return writeLogistics<LogisticsResource>(
    `${logisticsPath(projectId)}/resources/${encodeURIComponent(resourceId)}`,
    "PATCH",
    body,
  );
}

function logisticsResourceAction(projectId: string, resourceId: string, action: string) {
  return writeLogistics<LogisticsResource>(
    `${logisticsPath(projectId)}/resources/${encodeURIComponent(resourceId)}/${action}`,
    "POST",
    {},
  );
}

export function disableLogisticsResource(projectId: string, resourceId: string) {
  return logisticsResourceAction(projectId, resourceId, "disable");
}

export function repairLogisticsResource(projectId: string, resourceId: string) {
  return logisticsResourceAction(projectId, resourceId, "repair");
}

export function normalizeLogisticsResource(projectId: string, resourceId: string) {
  return logisticsResourceAction(projectId, resourceId, "normalize");
}

export function scrapLogisticsResource(projectId: string, resourceId: string) {
  return logisticsResourceAction(projectId, resourceId, "scrap");
}

export function deleteLogisticsResource(projectId: string, resourceId: string) {
  return writeLogistics<unknown>(
    `${logisticsPath(projectId)}/resources/${encodeURIComponent(resourceId)}`,
    "DELETE",
    undefined,
  );
}

/* ------------------------------ 临建设施 ------------------------------ */

export interface LogisticsFacility {
  id: string;
  project_id: string;
  code: string;
  name: string;
  type: string;
  location: string;
  area: string;
  capacity: number;
  owner: string;
  status: string;
  note: string;
  status_events: LogisticsFacilityEvent[];
  created_at: string;
  updated_at: string;
}

export interface LogisticsFacilityInput {
  name: string;
  type: string;
  location?: string;
  area?: string;
  capacity?: number;
  owner?: string;
  note?: string;
}

export interface LogisticsFacilityStatusInput {
  action: "enable" | "disable" | "repair" | "scrap";
  operator?: string;
  note?: string;
}

export function listLogisticsFacilities(projectId: string, filters: LogisticsListFilters = {}) {
  return apiGetEnvelope<LogisticsFacility[]>(
    `${logisticsPath(projectId)}/facilities${logisticsQuery(filters)}`,
  );
}

export function getLogisticsFacility(projectId: string, facilityId: string) {
  return apiGetEnvelope<LogisticsFacility>(
    `${logisticsPath(projectId)}/facilities/${encodeURIComponent(facilityId)}`,
  );
}

export function createLogisticsFacility(projectId: string, body: LogisticsFacilityInput) {
  return writeLogistics<LogisticsFacility>(`${logisticsPath(projectId)}/facilities`, "POST", body);
}

export function updateLogisticsFacility(
  projectId: string,
  facilityId: string,
  body: Partial<LogisticsFacilityInput>,
) {
  return writeLogistics<LogisticsFacility>(
    `${logisticsPath(projectId)}/facilities/${encodeURIComponent(facilityId)}`,
    "PATCH",
    body,
  );
}

export function changeLogisticsFacilityStatus(
  projectId: string,
  facilityId: string,
  body: LogisticsFacilityStatusInput,
) {
  return writeLogistics<LogisticsFacility>(
    `${logisticsPath(projectId)}/facilities/${encodeURIComponent(facilityId)}/status`,
    "POST",
    body,
  );
}

export function getLogisticsFacilityHistory(projectId: string, facilityId: string) {
  return apiGetEnvelope<LogisticsFacilityEvent[]>(
    `${logisticsPath(projectId)}/facilities/${encodeURIComponent(facilityId)}/history`,
  );
}

export function deleteLogisticsFacility(projectId: string, facilityId: string) {
  return writeLogistics<unknown>(
    `${logisticsPath(projectId)}/facilities/${encodeURIComponent(facilityId)}`,
    "DELETE",
    undefined,
  );
}

/* ------------------------------ 服务申请 ------------------------------ */

export interface LogisticsServiceRequest {
  id: string;
  project_id: string;
  code: string;
  type: string;
  applicant: string;
  department: string;
  requested_at: string;
  content: string;
  location: string;
  urgency: string;
  status: string;
  note: string;
  status_events: LogisticsRequestEvent[];
  created_at: string;
  updated_at: string;
}

export interface LogisticsServiceRequestInput {
  type: string;
  applicant?: string;
  department?: string;
  requested_at: string;
  content: string;
  location?: string;
  urgency?: string;
  note?: string;
}

export function listLogisticsServiceRequests(
  projectId: string,
  filters: LogisticsListFilters = {},
) {
  return apiGetEnvelope<LogisticsServiceRequest[]>(
    `${logisticsPath(projectId)}/requests${logisticsQuery(filters)}`,
  );
}

export function getLogisticsServiceRequest(projectId: string, requestId: string) {
  return apiGetEnvelope<LogisticsServiceRequest>(
    `${logisticsPath(projectId)}/requests/${encodeURIComponent(requestId)}`,
  );
}

export function createLogisticsServiceRequest(
  projectId: string,
  body: LogisticsServiceRequestInput,
) {
  return writeLogistics<LogisticsServiceRequest>(
    `${logisticsPath(projectId)}/requests`,
    "POST",
    body,
  );
}

export function updateLogisticsServiceRequest(
  projectId: string,
  requestId: string,
  body: Partial<LogisticsServiceRequestInput>,
) {
  return writeLogistics<LogisticsServiceRequest>(
    `${logisticsPath(projectId)}/requests/${encodeURIComponent(requestId)}`,
    "PATCH",
    body,
  );
}

export function submitLogisticsServiceRequest(projectId: string, requestId: string) {
  return writeLogistics<LogisticsServiceRequest>(
    `${logisticsPath(projectId)}/requests/${encodeURIComponent(requestId)}/submit`,
    "POST",
    {},
  );
}

export function withdrawLogisticsServiceRequest(
  projectId: string,
  requestId: string,
  reason: string,
) {
  return writeLogistics<LogisticsServiceRequest>(
    `${logisticsPath(projectId)}/requests/${encodeURIComponent(requestId)}/withdraw`,
    "POST",
    { reason },
  );
}

/* ------------------------------ 任务派发 ------------------------------ */

export interface LogisticsTask {
  id: string;
  project_id: string;
  code: string;
  request_id: string;
  request_code: string;
  title: string;
  description: string;
  assignee: string;
  department: string;
  planned_completion_at: string;
  status: string;
  events: LogisticsActionEvent[];
  return_reason: string;
  dispatched_at: string | null;
  started_at: string | null;
  completed_at: string | null;
  accepted_at: string | null;
  cancelled_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface LogisticsTaskInput {
  request_id: string;
  assignee: string;
  department?: string;
  planned_completion_at: string;
  note?: string;
}

export function listLogisticsTasks(projectId: string, filters: LogisticsListFilters = {}) {
  return apiGetEnvelope<LogisticsTask[]>(
    `${logisticsPath(projectId)}/tasks${logisticsQuery(filters)}`,
  );
}

export function getLogisticsTask(projectId: string, taskId: string) {
  return apiGetEnvelope<LogisticsTask>(
    `${logisticsPath(projectId)}/tasks/${encodeURIComponent(taskId)}`,
  );
}

export function createLogisticsTask(projectId: string, body: LogisticsTaskInput) {
  return writeLogistics<LogisticsTask>(`${logisticsPath(projectId)}/tasks`, "POST", body);
}

function logisticsTaskAction(
  projectId: string,
  taskId: string,
  action: string,
  body: unknown,
) {
  return writeLogistics<LogisticsTask>(
    `${logisticsPath(projectId)}/tasks/${encodeURIComponent(taskId)}/${action}`,
    "POST",
    body,
  );
}

export function startLogisticsTask(
  projectId: string,
  taskId: string,
  body: { operator?: string; note?: string } = {},
) {
  return logisticsTaskAction(projectId, taskId, "start", body);
}

export function completeLogisticsTask(
  projectId: string,
  taskId: string,
  body: { operator?: string; note?: string } = {},
) {
  return logisticsTaskAction(projectId, taskId, "complete", body);
}

export function acceptLogisticsTask(
  projectId: string,
  taskId: string,
  body: { operator?: string; note?: string } = {},
) {
  return logisticsTaskAction(projectId, taskId, "accept", body);
}

export function returnLogisticsTask(
  projectId: string,
  taskId: string,
  body: { reason: string; operator?: string },
) {
  return logisticsTaskAction(projectId, taskId, "return", body);
}

export function cancelLogisticsTask(
  projectId: string,
  taskId: string,
  body: { reason: string; operator?: string },
) {
  return logisticsTaskAction(projectId, taskId, "cancel", body);
}

/* ------------------------------ 维修维护 ------------------------------ */

export interface LogisticsMaintenance {
  id: string;
  project_id: string;
  code: string;
  facility_id: string;
  facility_name: string;
  resource_id: string | null;
  applicant: string;
  issue_description: string;
  assignee: string;
  repair_materials: string;
  cost: string;
  start_at: string | null;
  complete_at: string | null;
  before_status: string | null;
  after_status: string | null;
  result: string;
  acceptance_note: string;
  linked_task_id: string | null;
  linked_inspection_id: string | null;
  status: string;
  events: LogisticsActionEvent[];
  created_at: string;
  updated_at: string;
}

export interface LogisticsMaintenanceInput {
  facility_id: string;
  resource_id?: string | null;
  applicant?: string;
  issue_description: string;
  assignee?: string;
  repair_materials?: string;
  cost?: string;
  linked_task_id?: string | null;
  linked_inspection_id?: string | null;
}

export interface LogisticsMaintenanceCompleteInput {
  repair_materials?: string;
  cost?: string;
  result: string;
  after_status: string;
  operator?: string;
}

export interface LogisticsMaintenanceAcceptInput {
  acceptance_note?: string;
  operator?: string;
}

export function listLogisticsMaintenances(
  projectId: string,
  filters: LogisticsListFilters = {},
) {
  return apiGetEnvelope<LogisticsMaintenance[]>(
    `${logisticsPath(projectId)}/maintenances${logisticsQuery(filters)}`,
  );
}

export function getLogisticsMaintenance(projectId: string, maintenanceId: string) {
  return apiGetEnvelope<LogisticsMaintenance>(
    `${logisticsPath(projectId)}/maintenances/${encodeURIComponent(maintenanceId)}`,
  );
}

export function createLogisticsMaintenance(projectId: string, body: LogisticsMaintenanceInput) {
  return writeLogistics<LogisticsMaintenance>(
    `${logisticsPath(projectId)}/maintenances`,
    "POST",
    body,
  );
}

function logisticsMaintenanceAction(
  projectId: string,
  maintenanceId: string,
  action: string,
  body: unknown,
) {
  return writeLogistics<LogisticsMaintenance>(
    `${logisticsPath(projectId)}/maintenances/${encodeURIComponent(maintenanceId)}/${action}`,
    "POST",
    body,
  );
}

export function dispatchLogisticsMaintenance(
  projectId: string,
  maintenanceId: string,
  body: { assignee: string; operator?: string; note?: string },
) {
  return logisticsMaintenanceAction(projectId, maintenanceId, "dispatch", body);
}

export function startLogisticsMaintenance(
  projectId: string,
  maintenanceId: string,
  body: { operator?: string; note?: string } = {},
) {
  return logisticsMaintenanceAction(projectId, maintenanceId, "start", body);
}

export function completeLogisticsMaintenance(
  projectId: string,
  maintenanceId: string,
  body: LogisticsMaintenanceCompleteInput,
) {
  return logisticsMaintenanceAction(projectId, maintenanceId, "complete", body);
}

export function acceptLogisticsMaintenance(
  projectId: string,
  maintenanceId: string,
  body: LogisticsMaintenanceAcceptInput = {},
) {
  return logisticsMaintenanceAction(projectId, maintenanceId, "accept", body);
}

/* ------------------------------- 巡检 ------------------------------- */

export interface LogisticsInspectionItem {
  id: string;
  line_no: number;
  name: string;
  result: string | null;
  problem_description: string;
}

export interface LogisticsInspection {
  id: string;
  project_id: string;
  code: string;
  title: string;
  facility_id: string | null;
  area: string;
  planned_date: string;
  inspection_date: string | null;
  inspector: string;
  items: LogisticsInspectionItem[];
  status: string;
  note: string;
  converted_maintenance_ids: string[];
  scheduled_at: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface LogisticsInspectionInput {
  title: string;
  facility_id?: string | null;
  area?: string;
  planned_date: string;
  inspector?: string;
  items?: LogisticsInspectionItem[];
  note?: string;
}

export interface LogisticsInspectionCompleteInput {
  items: LogisticsInspectionItem[];
  inspection_date: string;
  operator?: string;
  note?: string;
}

export function listLogisticsInspections(
  projectId: string,
  filters: LogisticsListFilters = {},
) {
  return apiGetEnvelope<LogisticsInspection[]>(
    `${logisticsPath(projectId)}/inspections${logisticsQuery(filters)}`,
  );
}

export function getLogisticsInspection(projectId: string, inspectionId: string) {
  return apiGetEnvelope<LogisticsInspection>(
    `${logisticsPath(projectId)}/inspections/${encodeURIComponent(inspectionId)}`,
  );
}

export function createLogisticsInspection(projectId: string, body: LogisticsInspectionInput) {
  return writeLogistics<LogisticsInspection>(
    `${logisticsPath(projectId)}/inspections`,
    "POST",
    body,
  );
}

export function updateLogisticsInspection(
  projectId: string,
  inspectionId: string,
  body: Partial<LogisticsInspectionInput>,
) {
  return writeLogistics<LogisticsInspection>(
    `${logisticsPath(projectId)}/inspections/${encodeURIComponent(inspectionId)}`,
    "PATCH",
    body,
  );
}

export function scheduleLogisticsInspection(projectId: string, inspectionId: string) {
  return writeLogistics<LogisticsInspection>(
    `${logisticsPath(projectId)}/inspections/${encodeURIComponent(inspectionId)}/schedule`,
    "POST",
    {},
  );
}

export function completeLogisticsInspection(
  projectId: string,
  inspectionId: string,
  body: LogisticsInspectionCompleteInput,
) {
  return writeLogistics<LogisticsInspection>(
    `${logisticsPath(projectId)}/inspections/${encodeURIComponent(inspectionId)}/complete`,
    "POST",
    body,
  );
}

export function convertInspectionToMaintenance(
  projectId: string,
  inspectionId: string,
  body: { facility_id: string; issue_description: string; applicant?: string; assignee?: string },
) {
  return writeLogistics<LogisticsMaintenance>(
    `${logisticsPath(projectId)}/inspections/${encodeURIComponent(inspectionId)}/convert-maintenance`,
    "POST",
    body,
  );
}

/* ------------------------------ 后勤费用 ------------------------------ */

export interface LogisticsExpense {
  id: string;
  project_id: string;
  code: string;
  category: string;
  amount: string;
  occurred_on: string;
  supplier: string;
  description: string;
  facility_id: string | null;
  department: string;
  operator: string;
  status: string;
  adjustment_of_id: string | null;
  adjustment_reason: string | null;
  confirmed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface LogisticsExpenseInput {
  category: string;
  amount: string;
  occurred_on: string;
  supplier?: string;
  description?: string;
  facility_id?: string | null;
  department?: string;
  operator?: string;
}

export interface LogisticsExpenseCategorySummary {
  category: string;
  amount: string;
  count: number;
}

export interface LogisticsExpenseMonthSummary {
  month: string;
  amount: string;
  count: number;
}

export interface LogisticsExpenseSummary {
  project_id: string;
  by_category: LogisticsExpenseCategorySummary[];
  by_month: LogisticsExpenseMonthSummary[];
  total_amount: string;
  total_count: number;
}

export function listLogisticsExpenses(projectId: string, filters: LogisticsListFilters = {}) {
  return apiGetEnvelope<LogisticsExpense[]>(
    `${logisticsPath(projectId)}/expenses${logisticsQuery(filters)}`,
  );
}

export function getLogisticsExpense(projectId: string, expenseId: string) {
  return apiGetEnvelope<LogisticsExpense>(
    `${logisticsPath(projectId)}/expenses/${encodeURIComponent(expenseId)}`,
  );
}

export function createLogisticsExpense(projectId: string, body: LogisticsExpenseInput) {
  return writeLogistics<LogisticsExpense>(`${logisticsPath(projectId)}/expenses`, "POST", body);
}

export function updateLogisticsExpense(
  projectId: string,
  expenseId: string,
  body: Partial<LogisticsExpenseInput>,
) {
  return writeLogistics<LogisticsExpense>(
    `${logisticsPath(projectId)}/expenses/${encodeURIComponent(expenseId)}`,
    "PATCH",
    body,
  );
}

export function confirmLogisticsExpense(projectId: string, expenseId: string) {
  return writeLogistics<LogisticsExpense>(
    `${logisticsPath(projectId)}/expenses/${encodeURIComponent(expenseId)}/confirm`,
    "POST",
    {},
  );
}

export function adjustLogisticsExpense(
  projectId: string,
  expenseId: string,
  body: { amount: string; reason: string; occurred_on: string; operator?: string },
) {
  return writeLogistics<LogisticsExpense>(
    `${logisticsPath(projectId)}/expenses/${encodeURIComponent(expenseId)}/adjust`,
    "POST",
    body,
  );
}

export function getLogisticsExpenseSummary(projectId: string, month?: string) {
  return apiGetEnvelope<LogisticsExpenseSummary>(
    `${logisticsPath(projectId)}/expenses/summary${logisticsQuery({ month })}`,
  );
}

/* ------------------------------ 服务评价 ------------------------------ */

export interface LogisticsEvaluation {
  id: string;
  project_id: string;
  code: string;
  task_id: string;
  evaluator: string;
  score: number;
  content: string;
  evaluated_at: string;
  created_at: string;
  updated_at: string;
}

export interface LogisticsEvaluationInput {
  task_id: string;
  evaluator?: string;
  score: number;
  content?: string;
  evaluated_at: string;
}

export interface LogisticsEvaluationSummary {
  project_id: string;
  count: number;
  average_score: string;
  distribution: Record<string, number>;
}

export function listLogisticsEvaluations(
  projectId: string,
  filters: LogisticsListFilters = {},
) {
  return apiGetEnvelope<LogisticsEvaluation[]>(
    `${logisticsPath(projectId)}/evaluations${logisticsQuery(filters)}`,
  );
}

export function getLogisticsEvaluationSummary(projectId: string) {
  return apiGetEnvelope<LogisticsEvaluationSummary>(
    `${logisticsPath(projectId)}/evaluations/summary`,
  );
}

export function createLogisticsEvaluation(projectId: string, body: LogisticsEvaluationInput) {
  return writeLogistics<LogisticsEvaluation>(
    `${logisticsPath(projectId)}/evaluations`,
    "POST",
    body,
  );
}

/**
 * 工程质量管理。基础路径 /api/v1/projects/{projectId}/quality。
 * 统计与比率全部由后端计算，前端只负责展示；数据由后端内存仓储提供，服务重启即丢失。
 */
const qualityPath = (projectId: string) => `${projectPath(projectId)}/quality`;

async function writeQuality<T>(path: string, method: ApiMethod, body: unknown): Promise<T> {
  const response = await apiRequest<ApiEnvelope<T>>(path, { method, body });
  return response.data;
}

/** 质量各列表接口共用的筛选与分页参数。 */
export interface QualityListFilters {
  status?: string;
  specialty?: string;
  subdivision?: string;
  subitem?: string;
  type?: string;
  result?: string;
  severity?: string;
  lot_id?: string;
  wbs_task_id?: string;
  responsible_unit?: string;
  location?: string;
  search?: string;
  month?: string;
  entity?: string;
  start?: string;
  end?: string;
  page?: number;
  limit?: number;
}

function qualityQuery(filters: QualityListFilters): string {
  return queryString({
    status: filters.status,
    specialty: filters.specialty,
    subdivision: filters.subdivision,
    subitem: filters.subitem,
    type: filters.type,
    result: filters.result,
    severity: filters.severity,
    lot_id: filters.lot_id,
    wbs_task_id: filters.wbs_task_id,
    responsible_unit: filters.responsible_unit,
    location: filters.location,
    search: filters.search,
    month: filters.month,
    entity: filters.entity,
    start: filters.start,
    end: filters.end,
    page: filters.page ? String(filters.page) : undefined,
    limit: filters.limit ? String(filters.limit) : undefined,
  });
}

export interface QualityAttachment {
  id: string;
  name: string;
  url: string;
  note: string;
  created_at: string;
}

export interface QualityAttachmentInput {
  name: string;
  url: string;
  note?: string;
}

/* ------------------------------ 质量标准 ------------------------------ */

export interface QualityStandardItem {
  id: string;
  name: string;
  category: string;
  method: string;
  standard: string;
  acceptance_requirement: string;
  sort_order: number;
}

export type QualityStandardItemInput = Omit<QualityStandardItem, "id">;

export interface QualityStandard {
  id: string;
  project_id: string;
  code: string;
  name: string;
  specialty: string;
  subdivision: string;
  subitem: string;
  basis: string;
  version: string;
  effective_date: string | null;
  note: string;
  items: QualityStandardItem[];
  status: string;
  version_history: Record<string, unknown>[];
  created_at: string;
  updated_at: string;
}

export interface QualityStandardInput {
  name: string;
  specialty: string;
  subdivision?: string;
  subitem?: string;
  basis?: string;
  version?: string;
  effective_date?: string | null;
  note?: string;
  items?: QualityStandardItemInput[];
}

export type QualityStandardPatch = Partial<Omit<QualityStandardInput, "version">>;

export interface QualityStandardVersionInput {
  version: string;
  basis?: string;
  note?: string;
  effective_date?: string | null;
  items?: QualityStandardItemInput[];
}

export function listQualityStandards(projectId: string, filters: QualityListFilters = {}) {
  return apiGetEnvelope<QualityStandard[]>(
    `${qualityPath(projectId)}/standards${qualityQuery(filters)}`,
  );
}

export function createQualityStandard(projectId: string, body: QualityStandardInput) {
  return writeQuality<QualityStandard>(`${qualityPath(projectId)}/standards`, "POST", body);
}

export function updateQualityStandard(
  projectId: string,
  standardId: string,
  body: QualityStandardPatch,
) {
  return writeQuality<QualityStandard>(
    `${qualityPath(projectId)}/standards/${encodeURIComponent(standardId)}`,
    "PATCH",
    body,
  );
}

export function disableQualityStandard(projectId: string, standardId: string, note = "") {
  return writeQuality<QualityStandard>(
    `${qualityPath(projectId)}/standards/${encodeURIComponent(standardId)}/disable`,
    "POST",
    { note },
  );
}

export function publishQualityStandardVersion(
  projectId: string,
  standardId: string,
  body: QualityStandardVersionInput,
) {
  return writeQuality<QualityStandard>(
    `${qualityPath(projectId)}/standards/${encodeURIComponent(standardId)}/versions`,
    "POST",
    body,
  );
}

/* ------------------------------ 检验批 ------------------------------ */

export interface QualityLotStandardRef {
  standard_id: string;
  standard_code: string;
  standard_version: string;
  standard_name: string;
}

export interface QualityLotCheckItem {
  id: string;
  name: string;
  category: string;
  method: string;
  standard: string;
  acceptance_requirement: string;
  sort_order: number;
}

export interface QualityLotStatusEvent {
  action: string;
  from_status: string | null;
  to_status: string;
  operator: string;
  note: string;
  created_at: string;
}

export interface QualityLot {
  id: string;
  project_id: string;
  code: string;
  name: string;
  wbs_task_id: string | null;
  subdivision: string;
  subitem: string;
  specialty: string;
  location: string;
  team: string;
  construction_unit: string;
  supervisor_unit: string;
  construction_date: string;
  standards: QualityLotStandardRef[];
  check_items: QualityLotCheckItem[];
  status: string;
  status_events: QualityLotStatusEvent[];
  latest_check_id: string | null;
  note: string;
  created_at: string;
  updated_at: string;
}

export interface QualityLotInput {
  name: string;
  wbs_task_id?: string | null;
  subdivision?: string;
  subitem?: string;
  specialty?: string;
  location?: string;
  team?: string;
  construction_unit?: string;
  supervisor_unit?: string;
  construction_date: string;
  standard_ids?: string[];
  note?: string;
}

export type QualityLotPatch = Partial<QualityLotInput>;

export type QualityLotAction =
  | "submit"
  | "start_inspection"
  | "submit_for_acceptance"
  | "accept"
  | "reject";

export function listQualityLots(projectId: string, filters: QualityListFilters = {}) {
  return apiGetEnvelope<QualityLot[]>(`${qualityPath(projectId)}/lots${qualityQuery(filters)}`);
}

export function createQualityLot(projectId: string, body: QualityLotInput) {
  return writeQuality<QualityLot>(`${qualityPath(projectId)}/lots`, "POST", body);
}

export function updateQualityLot(projectId: string, lotId: string, body: QualityLotPatch) {
  return writeQuality<QualityLot>(
    `${qualityPath(projectId)}/lots/${encodeURIComponent(lotId)}`,
    "PATCH",
    body,
  );
}

export function changeQualityLotStatus(
  projectId: string,
  lotId: string,
  body: { action: QualityLotAction; operator?: string; note?: string },
) {
  return writeQuality<QualityLot>(
    `${qualityPath(projectId)}/lots/${encodeURIComponent(lotId)}/status`,
    "POST",
    body,
  );
}

export function deleteQualityLot(projectId: string, lotId: string) {
  return apiRequest<ApiEnvelope<null>>(`${qualityPath(projectId)}/lots/${encodeURIComponent(lotId)}`, {
    method: "DELETE",
  });
}

/* ------------------------------ 质量检查 ------------------------------ */

export interface QualityCheckItemRecord {
  check_item_id: string;
  name: string;
  category: string;
  method: string;
  standard: string;
  acceptance_requirement: string;
  result: string;
  remark: string;
}

export interface QualityCheckRecord {
  id: string;
  project_id: string;
  code: string;
  lot_id: string;
  lot_code: string;
  type: string;
  inspector: string;
  checked_at: string;
  location: string;
  description: string;
  items: QualityCheckItemRecord[];
  attachments: QualityAttachment[];
  result: string;
  unqualified_count: number;
  idempotency_key: string | null;
  created_at: string;
}

export interface QualityCheckInput {
  lot_id: string;
  type?: string;
  inspector: string;
  checked_at: string;
  location?: string;
  description?: string;
  items: { check_item_id: string; result: string; remark?: string }[];
  attachments?: QualityAttachmentInput[];
  idempotency_key?: string | null;
}

export function listQualityChecks(projectId: string, filters: QualityListFilters = {}) {
  return apiGetEnvelope<QualityCheckRecord[]>(
    `${qualityPath(projectId)}/checks${qualityQuery(filters)}`,
  );
}

export function createQualityCheck(projectId: string, body: QualityCheckInput) {
  return writeQuality<QualityCheckRecord>(`${qualityPath(projectId)}/checks`, "POST", body);
}

export function getQualityCheck(projectId: string, checkId: string) {
  return apiGetEnvelope<QualityCheckRecord>(
    `${qualityPath(projectId)}/checks/${encodeURIComponent(checkId)}`,
  );
}

/* ------------------------------ 质量问题 ------------------------------ */

export interface QualityIssueStatusEvent {
  action: string;
  from_status: string;
  to_status: string;
  operator: string;
  note: string;
  created_at: string;
}

export interface QualitySiteLogBrief {
  id: string;
  log_no: string;
  log_date: string;
  construction_location: string;
  title: string;
  overview: string;
  status: string;
}

export interface QualityIssue {
  id: string;
  project_id: string;
  code: string;
  title: string;
  type: string;
  severity: string;
  discovered_at: string;
  location: string;
  description: string;
  lot_id: string | null;
  check_id: string | null;
  wbs_task_id: string | null;
  material_check_id: string | null;
  responsible_unit: string;
  responsible_person: string;
  rectification_deadline: string;
  status: string;
  status_events: QualityIssueStatusEvent[];
  attachments: QualityAttachment[];
  site_log_ids: string[];
  site_logs: QualitySiteLogBrief[];
  active_rectification_id: string | null;
  closed_at: string | null;
  idempotency_key: string | null;
  created_at: string;
  updated_at: string;
}

export interface QualityIssueInput {
  title: string;
  type?: string;
  severity?: string;
  discovered_at: string;
  location: string;
  description?: string;
  lot_id?: string | null;
  check_id?: string | null;
  wbs_task_id?: string | null;
  responsible_unit: string;
  responsible_person: string;
  rectification_deadline: string;
  attachments?: QualityAttachmentInput[];
  idempotency_key?: string | null;
}

export type QualityIssuePatch = Partial<Omit<QualityIssueInput, "idempotency_key">>;

export interface QualityTimelineEvent {
  category: string;
  action: string;
  from_status: string | null;
  to_status: string | null;
  operator: string;
  note: string;
  created_at: string;
  rectification_id?: string;
  rectification_code?: string;
  review_id?: string;
  review_code?: string;
}

export function listQualityIssues(projectId: string, filters: QualityListFilters = {}) {
  return apiGetEnvelope<QualityIssue[]>(`${qualityPath(projectId)}/issues${qualityQuery(filters)}`);
}

export function createQualityIssue(projectId: string, body: QualityIssueInput) {
  return writeQuality<QualityIssue>(`${qualityPath(projectId)}/issues`, "POST", body);
}

export function getQualityIssue(projectId: string, issueId: string) {
  return apiGetEnvelope<QualityIssue>(
    `${qualityPath(projectId)}/issues/${encodeURIComponent(issueId)}`,
  );
}

export function updateQualityIssue(projectId: string, issueId: string, body: QualityIssuePatch) {
  return writeQuality<QualityIssue>(
    `${qualityPath(projectId)}/issues/${encodeURIComponent(issueId)}`,
    "PATCH",
    body,
  );
}

export function deleteQualityIssue(projectId: string, issueId: string) {
  return apiRequest<ApiEnvelope<null>>(
    `${qualityPath(projectId)}/issues/${encodeURIComponent(issueId)}`,
    { method: "DELETE" },
  );
}

export function escalateQualityIssue(projectId: string, issueId: string, note = "") {
  return writeQuality<QualityIssue>(
    `${qualityPath(projectId)}/issues/${encodeURIComponent(issueId)}/escalate`,
    "POST",
    { note },
  );
}

export function getQualityIssueTimeline(projectId: string, issueId: string) {
  return apiGetEnvelope<QualityTimelineEvent[]>(
    `${qualityPath(projectId)}/issues/${encodeURIComponent(issueId)}/timeline`,
  );
}

/* ------------------------- 质量问题/整改关联施工日志 ------------------------- */

export interface QualitySiteLogLinkInput {
  log_ids: string[];
}

export function linkQualityIssueSiteLogs(projectId: string, issueId: string, logIds: string[]) {
  return writeQuality<QualityIssue>(
    `${qualityPath(projectId)}/issues/${encodeURIComponent(issueId)}/site-logs`,
    "POST",
    { log_ids: logIds },
  );
}

export function unlinkQualityIssueSiteLog(projectId: string, issueId: string, logId: string) {
  return apiRequest<ApiEnvelope<QualityIssue>>(
    `${qualityPath(projectId)}/issues/${encodeURIComponent(issueId)}/site-logs/${encodeURIComponent(logId)}`,
    { method: "DELETE" },
  ).then((response) => response.data);
}

export function linkQualityRectificationSiteLogs(
  projectId: string,
  rectificationId: string,
  logIds: string[],
) {
  return writeQuality<QualityRectification>(
    `${qualityPath(projectId)}/rectifications/${encodeURIComponent(rectificationId)}/site-logs`,
    "POST",
    { log_ids: logIds },
  );
}

export function unlinkQualityRectificationSiteLog(
  projectId: string,
  rectificationId: string,
  logId: string,
) {
  return apiRequest<ApiEnvelope<QualityRectification>>(
    `${qualityPath(projectId)}/rectifications/${encodeURIComponent(rectificationId)}/site-logs/${encodeURIComponent(logId)}`,
    { method: "DELETE" },
  ).then((response) => response.data);
}

/* ------------------------------ 整改通知与处理 ------------------------------ */

export interface QualityRectificationEvent {
  action: string;
  from_status: string | null;
  to_status: string;
  operator: string;
  note: string;
  created_at: string;
}

export interface QualityRectification {
  id: string;
  project_id: string;
  code: string;
  issue_id: string;
  issue_code: string;
  responsible_unit: string;
  responsible_person: string;
  deadline: string;
  requirement: string;
  measures: string;
  status: string;
  completed_at: string | null;
  completion_description: string;
  completion_result: string;
  rectification_started_at: string | null;
  rectification_note: string;
  rectification_location: string;
  site_log_ids: string[];
  site_logs: QualitySiteLogBrief[];
  returned_count: number;
  return_reason: string;
  attachments: QualityAttachment[];
  events: QualityRectificationEvent[];
  idempotency_key: string | null;
  created_at: string;
  updated_at: string;
}

export interface QualityRectificationInput {
  responsible_unit: string;
  responsible_person: string;
  deadline: string;
  requirement: string;
  measures?: string;
  operator?: string;
  idempotency_key?: string | null;
}

export function listQualityRectifications(projectId: string, filters: QualityListFilters = {}) {
  return apiGetEnvelope<QualityRectification[]>(
    `${qualityPath(projectId)}/rectifications${qualityQuery(filters)}`,
  );
}

export function createQualityRectification(
  projectId: string,
  issueId: string,
  body: QualityRectificationInput,
) {
  return writeQuality<QualityRectification>(
    `${qualityPath(projectId)}/issues/${encodeURIComponent(issueId)}/rectifications`,
    "POST",
    body,
  );
}

export function submitQualityRectification(
  projectId: string,
  rectificationId: string,
  body: {
    completed_at: string;
    description: string;
    result: string;
    operator?: string;
    attachments?: QualityAttachmentInput[];
  },
) {
  return writeQuality<QualityRectification>(
    `${qualityPath(projectId)}/rectifications/${encodeURIComponent(rectificationId)}/submit`,
    "POST",
    body,
  );
}

export function returnQualityRectification(
  projectId: string,
  rectificationId: string,
  body: { reason: string; operator?: string },
) {
  return writeQuality<QualityRectification>(
    `${qualityPath(projectId)}/rectifications/${encodeURIComponent(rectificationId)}/return`,
    "POST",
    body,
  );
}

export function markQualityRectificationsOverdue(projectId: string, asOf?: string) {
  const suffix = asOf ? `?as_of=${encodeURIComponent(asOf)}` : "";
  return writeQuality<QualityRectification[]>(
    `${qualityPath(projectId)}/rectifications/mark-overdue${suffix}`,
    "POST",
    {},
  );
}

export function getQualityRectification(projectId: string, rectificationId: string) {
  return apiGetEnvelope<QualityRectification>(
    `${qualityPath(projectId)}/rectifications/${encodeURIComponent(rectificationId)}`,
  );
}

/* ------------------------------ 复查验收 ------------------------------ */

export interface QualityReview {
  id: string;
  project_id: string;
  code: string;
  issue_id: string;
  issue_code: string;
  rectification_id: string;
  reviewer: string;
  reviewed_at: string;
  result: string;
  opinion: string;
  attachments: QualityAttachment[];
  created_at: string;
}

export interface QualityReviewInput {
  reviewer: string;
  reviewed_at: string;
  result: string;
  opinion: string;
  attachments?: QualityAttachmentInput[];
}

export function listQualityReviews(projectId: string, filters: QualityListFilters = {}) {
  return apiGetEnvelope<QualityReview[]>(
    `${qualityPath(projectId)}/reviews${qualityQuery(filters)}`,
  );
}

export function createQualityReview(projectId: string, issueId: string, body: QualityReviewInput) {
  return writeQuality<QualityReview>(
    `${qualityPath(projectId)}/issues/${encodeURIComponent(issueId)}/reviews`,
    "POST",
    body,
  );
}

/* ------------------------------ 材料质量检查 ------------------------------ */

export interface QualityMaterialCheckEvent {
  action: string;
  from_status: string;
  to_status: string;
  operator: string;
  note: string;
  created_at: string;
}

export interface QualityMaterialCheck {
  id: string;
  project_id: string;
  code: string;
  material_id: string | null;
  material_name: string;
  specification: string;
  batch_no: string;
  supplier: string;
  supplier_source: string;
  quantity: string;
  unit: string;
  arrived_at: string;
  certificate_no: string;
  test_report_no: string;
  note: string;
  status: string;
  inspector: string;
  inspected_at: string | null;
  opinion: string;
  attachments: QualityAttachment[];
  events: QualityMaterialCheckEvent[];
  issue_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface QualityMaterialCheckInput {
  material_id?: string | null;
  material_name?: string;
  specification?: string;
  batch_no: string;
  supplier?: string;
  supplier_source?: string;
  quantity?: string;
  unit?: string;
  arrived_at: string;
  certificate_no?: string;
  test_report_no?: string;
  note?: string;
}

export type QualityMaterialCheckPatch = Partial<Omit<QualityMaterialCheckInput, "material_id">>;

export function listQualityMaterialChecks(projectId: string, filters: QualityListFilters = {}) {
  return apiGetEnvelope<QualityMaterialCheck[]>(
    `${qualityPath(projectId)}/material-checks${qualityQuery(filters)}`,
  );
}

export function createQualityMaterialCheck(projectId: string, body: QualityMaterialCheckInput) {
  return writeQuality<QualityMaterialCheck>(
    `${qualityPath(projectId)}/material-checks`,
    "POST",
    body,
  );
}

export function getQualityMaterialCheck(projectId: string, checkId: string) {
  return apiGetEnvelope<QualityMaterialCheck>(
    `${qualityPath(projectId)}/material-checks/${encodeURIComponent(checkId)}`,
  );
}

export function updateQualityMaterialCheck(
  projectId: string,
  checkId: string,
  body: QualityMaterialCheckPatch,
) {
  return writeQuality<QualityMaterialCheck>(
    `${qualityPath(projectId)}/material-checks/${encodeURIComponent(checkId)}`,
    "PATCH",
    body,
  );
}

export function recordQualityMaterialCheckResult(
  projectId: string,
  checkId: string,
  body: {
    result: "qualified" | "unqualified";
    inspector: string;
    inspected_at: string;
    opinion?: string;
    attachments?: QualityAttachmentInput[];
  },
) {
  return writeQuality<QualityMaterialCheck>(
    `${qualityPath(projectId)}/material-checks/${encodeURIComponent(checkId)}/result`,
    "POST",
    body,
  );
}

export function convertQualityMaterialCheck(
  projectId: string,
  checkId: string,
  body: {
    severity?: string;
    responsible_unit: string;
    responsible_person: string;
    rectification_deadline: string;
    title?: string;
  },
) {
  return writeQuality<QualityIssue>(
    `${qualityPath(projectId)}/material-checks/${encodeURIComponent(checkId)}/convert`,
    "POST",
    body,
  );
}

/* ------------------------------ 工程质量验收 ------------------------------ */

export interface QualityAcceptance {
  id: string;
  project_id: string;
  code: string;
  level: string;
  name: string;
  specialty: string;
  subdivision: string;
  subitem: string;
  lot_ids: string[];
  lot_codes: string[];
  inspector: string;
  accepted_at: string;
  result: string;
  opinion: string;
  remaining_issues: string;
  related_issue_ids: string[];
  attachments: QualityAttachment[];
  idempotency_key: string | null;
  created_at: string;
}

export interface QualityAcceptanceInput {
  level: string;
  name: string;
  specialty?: string;
  subdivision?: string;
  subitem?: string;
  lot_ids: string[];
  inspector: string;
  accepted_at: string;
  result: string;
  opinion: string;
  remaining_issues?: string;
  attachments?: QualityAttachmentInput[];
  idempotency_key?: string | null;
}

export function listQualityAcceptances(projectId: string, filters: QualityListFilters = {}) {
  return apiGetEnvelope<QualityAcceptance[]>(
    `${qualityPath(projectId)}/acceptances${qualityQuery(filters)}`,
  );
}

export function createQualityAcceptance(projectId: string, body: QualityAcceptanceInput) {
  return writeQuality<QualityAcceptance>(`${qualityPath(projectId)}/acceptances`, "POST", body);
}

/* ------------------------------ 总览、统计与档案 ------------------------------ */

export interface QualityOverview {
  lot_total: number;
  lot_qualified: number;
  lot_unqualified: number;
  lot_pending: number;
  check_count: number;
  issue_total: number;
  pending_rectification: number;
  rectifying: number;
  pending_review: number;
  closed_issues: number;
  escalated_issues: number;
  overdue_rectifications: number;
  rectification_total: number;
  rectification_passed: number;
  rectification_rate: number;
  review_total: number;
  review_passed: number;
  review_pass_rate: number;
  material_check_total: number;
  material_unqualified: number;
  acceptance_total: number;
  acceptance_qualified: number;
  open_issues: number;
  quality_rate: number;
  as_of: string;
}

export interface QualitySpecialtyStat {
  key: string;
  label: string;
  lots: number;
  qualified_lots: number;
  unqualified_lots: number;
  issues: number;
  closed_issues: number;
}

export interface QualityLocationStat {
  key: string;
  lots: number;
  issues: number;
  open_issues: number;
}

export interface QualityUnitStat {
  key: string;
  issues: number;
  closed_issues: number;
  overdue: number;
  rectifications: number;
}

export interface QualityMonthTrend {
  month: string;
  issues: number;
  closed_issues: number;
  severe_issues: number;
}

export interface QualityStatistics {
  overview: QualityOverview;
  by_specialty: QualitySpecialtyStat[];
  by_location: QualityLocationStat[];
  by_responsible_unit: QualityUnitStat[];
  monthly_trend: QualityMonthTrend[];
  specialties: QualitySpecialtyStat[];
}

export interface QualityArchiveEntry {
  entity: string;
  entity_id: string;
  code: string;
  title: string;
  status: string;
  happened_at: string;
  detail: string;
}

export function getQualityOverview(projectId: string) {
  return apiGetEnvelope<QualityOverview>(`${qualityPath(projectId)}/overview`);
}

export function getQualityStatistics(projectId: string, month?: string) {
  return apiGetEnvelope<QualityStatistics>(
    `${qualityPath(projectId)}/statistics${qualityQuery({ month })}`,
  );
}

export function listQualityArchive(projectId: string, filters: QualityListFilters = {}) {
  return apiGetEnvelope<QualityArchiveEntry[]>(
    `${qualityPath(projectId)}/archive${qualityQuery(filters)}`,
  );
}

/**
 * 施工安全管理。基础路径 /api/v1/projects/{projectId}/safety。
 * 编号、状态流转、统计与档案全部由后端计算，前端只负责展示与提交表单；
 * 数据由后端内存仓储提供，服务重启即丢失；内部台账不替代法定审批、专家论证或事故上报。
 */
const safetyPath = (projectId: string) => `${projectPath(projectId)}/safety`;

async function writeSafety<T>(path: string, method: ApiMethod, body: unknown): Promise<T> {
  const response = await apiRequest<ApiEnvelope<T>>(path, { method, body });
  return response.data;
}

/** 安全各列表接口共用的筛选与分页参数。 */
export interface SafetyListFilters {
  status?: string;
  level?: string;
  category?: string;
  type?: string;
  result?: string;
  severity?: string;
  area?: string;
  hazard_id?: string;
  issue_id?: string;
  responsible_unit?: string;
  keyword?: string;
  kind?: string;
  month?: string;
  page?: number;
  limit?: number;
}

function safetyQuery(filters: SafetyListFilters): string {
  return queryString({
    status: filters.status,
    level: filters.level,
    category: filters.category,
    type: filters.type,
    result: filters.result,
    severity: filters.severity,
    area: filters.area,
    hazard_id: filters.hazard_id,
    issue_id: filters.issue_id,
    responsible_unit: filters.responsible_unit,
    keyword: filters.keyword,
    kind: filters.kind,
    month: filters.month,
    page: filters.page ? String(filters.page) : undefined,
    limit: filters.limit ? String(filters.limit) : undefined,
  });
}

export interface SafetyAttachment {
  name: string;
  description: string;
  url: string;
}

export interface SafetyStatusEvent {
  action: string;
  from_status: string | null;
  to_status: string;
  operator: string;
  note: string;
  created_at: string;
}

/** 状态类写操作（停用、解除、提交、归档、启动、关闭等）的公共请求体。 */
export interface SafetyActionInput {
  operator?: string;
  note?: string;
  attachments?: SafetyAttachment[];
}

/* ------------------------------ 安全风险辨识 ------------------------------ */

export interface SafetyRiskAssessmentInput {
  likelihood: number;
  impact: number;
  consequence: string;
  measures?: string;
  assessor: string;
  assessed_at?: string | null;
  note?: string;
}

export interface SafetyRiskAssessment {
  likelihood: number;
  impact: number;
  score: number;
  level: string;
  consequence: string;
  measures: string;
  assessor: string;
  assessed_at: string;
  note: string;
}

export interface SafetyRiskLevelHistoryEntry {
  from_level: string | null;
  to_level: string;
  score: number;
  assessor: string;
  changed_at: string;
}

export interface SafetyRisk {
  id: string;
  project_id: string;
  code: string;
  name: string;
  category: string;
  description: string;
  area: string;
  location: string;
  consequence: string;
  responsible_unit: string;
  responsible_person: string;
  measures: string;
  wbs_task_id: string | null;
  status: string;
  level: string | null;
  likelihood: number | null;
  impact: number | null;
  score: number | null;
  assessments: SafetyRiskAssessment[];
  level_history: SafetyRiskLevelHistoryEntry[];
  status_events: SafetyStatusEvent[];
  note: string;
  idempotency_key: string | null;
  created_at: string;
  updated_at: string;
}

export interface SafetyRiskInput {
  name: string;
  category: string;
  description?: string;
  area?: string;
  location?: string;
  consequence?: string;
  responsible_unit?: string;
  responsible_person?: string;
  measures?: string;
  wbs_task_id?: string | null;
  note?: string;
  assessment?: SafetyRiskAssessmentInput | null;
  idempotency_key?: string | null;
}

export type SafetyRiskPatch = Partial<Omit<SafetyRiskInput, "assessment" | "idempotency_key">>;

export function listSafetyRisks(projectId: string, filters: SafetyListFilters = {}) {
  return apiGetEnvelope<SafetyRisk[]>(`${safetyPath(projectId)}/risks${safetyQuery(filters)}`);
}

export function createSafetyRisk(projectId: string, body: SafetyRiskInput) {
  return writeSafety<SafetyRisk>(`${safetyPath(projectId)}/risks`, "POST", body);
}

export function getSafetyRisk(projectId: string, riskId: string) {
  return apiGetEnvelope<SafetyRisk>(`${safetyPath(projectId)}/risks/${encodeURIComponent(riskId)}`);
}

export function updateSafetyRisk(projectId: string, riskId: string, body: SafetyRiskPatch) {
  return writeSafety<SafetyRisk>(
    `${safetyPath(projectId)}/risks/${encodeURIComponent(riskId)}`,
    "PATCH",
    body,
  );
}

export function assessSafetyRisk(projectId: string, riskId: string, body: SafetyRiskAssessmentInput) {
  return writeSafety<SafetyRisk>(
    `${safetyPath(projectId)}/risks/${encodeURIComponent(riskId)}/assess`,
    "POST",
    body,
  );
}

export function releaseSafetyRisk(projectId: string, riskId: string, body: SafetyActionInput) {
  return writeSafety<SafetyRisk>(
    `${safetyPath(projectId)}/risks/${encodeURIComponent(riskId)}/release`,
    "POST",
    body,
  );
}

/** 风险评估与状态事件合并历史：assessment 条目带分值，status 条目带状态流转。 */
export interface SafetyRiskHistoryEntry {
  category: "assessment" | "status";
  assessed_at?: string;
  likelihood?: number;
  impact?: number;
  score?: number;
  level?: string;
  assessor?: string;
  action?: string;
  from_status?: string | null;
  to_status?: string;
  operator?: string;
  note?: string;
  created_at?: string;
}

export function getSafetyRiskHistory(projectId: string, riskId: string) {
  return apiGetEnvelope<SafetyRiskHistoryEntry[]>(
    `${safetyPath(projectId)}/risks/${encodeURIComponent(riskId)}/history`,
  );
}

/* ------------------------------ 危险源台账 ------------------------------ */

export interface SafetyControlRecord {
  id: string;
  record_type: string;
  content: string;
  confirmed_by: string;
  note: string;
  recorded_at: string;
}

export interface SafetyControlRecordInput {
  record_type?: "confirmation" | "patrol";
  content?: string;
  confirmed_by: string;
  recorded_at?: string | null;
  operator?: string;
  note?: string;
}

export interface SafetyHazard {
  id: string;
  project_id: string;
  code: string;
  name: string;
  category: string;
  level: string;
  area: string;
  location: string;
  wbs_task_id: string | null;
  risk_id: string | null;
  control_unit: string;
  control_person: string;
  measures: string;
  patrol_frequency: string;
  status: string;
  status_events: SafetyStatusEvent[];
  control_records: SafetyControlRecord[];
  note: string;
  idempotency_key: string | null;
  created_at: string;
  updated_at: string;
}

export interface SafetyHazardInput {
  name: string;
  category: string;
  level?: string;
  area?: string;
  location?: string;
  wbs_task_id?: string | null;
  risk_id?: string | null;
  control_unit?: string;
  control_person?: string;
  measures?: string;
  patrol_frequency?: string;
  note?: string;
  idempotency_key?: string | null;
}

export type SafetyHazardPatch = Partial<Omit<SafetyHazardInput, "idempotency_key">>;

export function listSafetyHazards(projectId: string, filters: SafetyListFilters = {}) {
  return apiGetEnvelope<SafetyHazard[]>(`${safetyPath(projectId)}/hazards${safetyQuery(filters)}`);
}

export function createSafetyHazard(projectId: string, body: SafetyHazardInput) {
  return writeSafety<SafetyHazard>(`${safetyPath(projectId)}/hazards`, "POST", body);
}

export function getSafetyHazard(projectId: string, hazardId: string) {
  return apiGetEnvelope<SafetyHazard>(
    `${safetyPath(projectId)}/hazards/${encodeURIComponent(hazardId)}`,
  );
}

export function updateSafetyHazard(
  projectId: string,
  hazardId: string,
  body: SafetyHazardPatch,
) {
  return writeSafety<SafetyHazard>(
    `${safetyPath(projectId)}/hazards/${encodeURIComponent(hazardId)}`,
    "PATCH",
    body,
  );
}

/** 危险源状态操作：action 取 suspend（暂停管控）、resume（恢复管控）、disable（停用）。 */
export function changeSafetyHazardStatus(
  projectId: string,
  hazardId: string,
  body: SafetyActionInput & { action: string },
) {
  return writeSafety<SafetyHazard>(
    `${safetyPath(projectId)}/hazards/${encodeURIComponent(hazardId)}/status`,
    "POST",
    body,
  );
}

export function addSafetyControlRecord(
  projectId: string,
  hazardId: string,
  body: SafetyControlRecordInput,
) {
  return writeSafety<SafetyHazard>(
    `${safetyPath(projectId)}/hazards/${encodeURIComponent(hazardId)}/control-records`,
    "POST",
    body,
  );
}

/* ------------------------------ 安全检查 ------------------------------ */

export interface SafetyInspectionItemInput {
  name: string;
  result: string;
  standard?: string;
  note?: string;
}

export interface SafetyInspectionItem extends SafetyInspectionItemInput {
  id: string;
}

export interface SiteLogSafetyInspection {
  inspection_id: string;
  code: string;
  type: string;
  title: string;
  inspected_at: string;
  location: string;
  result: string;
  status: string | null;
  inspector: string;
  issue_count: number;
}

/** 施工日志关联安全检查所产生的隐患与整改进展只读摘要（来源：SiteLogDetail.safety_issues）。 */
export interface SiteLogSafetyIssue {
  issue_id: string;
  code: string;
  title: string;
  type: string;
  severity: string;
  location: string;
  responsible_unit: string;
  responsible_person: string;
  rectification_deadline: string;
  status: string;
  inspection_id: string | null;
  inspection_code: string | null;
  rectification_id: string | null;
  rectification_code: string | null;
  rectification_status: string | null;
  rectification_completed_at: string | null;
  rectification_completion_description: string | null;
  review_id: string | null;
  review_code: string | null;
  review_result: string | null;
  review_reviewed_at: string | null;
  review_opinion: string | null;
}

/** 施工日志关联的分包履约记录只读摘要（来源：SiteLogDetail.subcontract_records）。 */
export interface SiteLogSubcontractRecord {
  record_id: string;
  code: string;
  contract_id: string;
  contract_code: string;
  party_id: string;
  party_name: string;
  record_date: string;
  description: string;
  status: string;
  wbs_task_name: string;
  schedule_task_name: string;
  created_at: string;
}

export interface SafetyInspection {
  id: string;
  project_id: string;
  code: string;
  title: string;
  type: string;
  area: string;
  location: string;
  hazard_id: string | null;
  wbs_task_id: string | null;
  site_log_id: string | null;
  inspector: string;
  inspected_at: string;
  items: SafetyInspectionItem[];
  result: string;
  description: string;
  attachments: SafetyAttachment[];
  issue_count: number;
  note: string;
  idempotency_key: string | null;
  created_at: string;
}

export interface SafetyInspectionInput {
  title: string;
  type: string;
  area?: string;
  location?: string;
  hazard_id?: string | null;
  wbs_task_id?: string | null;
  site_log_id?: string | null;
  inspector: string;
  inspected_at: string;
  items: SafetyInspectionItemInput[];
  description?: string;
  attachments?: SafetyAttachment[];
  idempotency_key?: string | null;
}

/** 提交后只允许修改说明类字段，检查结果与检查项不可覆盖。 */
export interface SafetyInspectionPatch {
  title?: string;
  area?: string;
  location?: string;
  description?: string;
  attachments?: SafetyAttachment[];
  site_log_id?: string | null;
}

export interface SafetyInspectionPlan {
  id: string;
  project_id: string;
  code: string;
  title: string;
  type: string;
  area: string;
  planned_date: string;
  inspector: string;
  note: string;
  executed_count: number;
  created_at: string;
}

export interface SafetyInspectionPlanInput {
  title: string;
  type: string;
  area?: string;
  planned_date: string;
  inspector?: string;
  note?: string;
}

export interface SafetyInspectionConvertInput {
  title: string;
  item_ids: string[];
  type?: string;
  severity?: string;
  location?: string;
  responsible_unit: string;
  responsible_person: string;
  rectification_deadline: string;
  description?: string;
  hazard_id?: string | null;
  wbs_task_id?: string | null;
  idempotency_key?: string | null;
}

export function listSafetyInspections(projectId: string, filters: SafetyListFilters = {}) {
  return apiGetEnvelope<SafetyInspection[]>(
    `${safetyPath(projectId)}/inspections${safetyQuery(filters)}`,
  );
}

export function createSafetyInspection(projectId: string, body: SafetyInspectionInput) {
  return writeSafety<SafetyInspection>(`${safetyPath(projectId)}/inspections`, "POST", body);
}

export function getSafetyInspection(projectId: string, inspectionId: string) {
  return apiGetEnvelope<SafetyInspection>(
    `${safetyPath(projectId)}/inspections/${encodeURIComponent(inspectionId)}`,
  );
}

export function updateSafetyInspection(
  projectId: string,
  inspectionId: string,
  body: SafetyInspectionPatch,
) {
  return writeSafety<SafetyInspection>(
    `${safetyPath(projectId)}/inspections/${encodeURIComponent(inspectionId)}`,
    "PATCH",
    body,
  );
}

export function convertSafetyInspection(
  projectId: string,
  inspectionId: string,
  body: SafetyInspectionConvertInput,
) {
  return writeSafety<SafetyIssue[]>(
    `${safetyPath(projectId)}/inspections/${encodeURIComponent(inspectionId)}/issues`,
    "POST",
    body,
  );
}

export function listSafetyInspectionPlans(projectId: string) {
  return apiGetEnvelope<SafetyInspectionPlan[]>(`${safetyPath(projectId)}/inspection-plans`);
}

export function createSafetyInspectionPlan(projectId: string, body: SafetyInspectionPlanInput) {
  return writeSafety<SafetyInspectionPlan>(
    `${safetyPath(projectId)}/inspection-plans`,
    "POST",
    body,
  );
}

/* ------------------------------ 安全隐患 ------------------------------ */

export interface SafetyIssue {
  id: string;
  project_id: string;
  code: string;
  title: string;
  type: string;
  severity: string;
  location: string;
  description: string;
  hazard_id: string | null;
  inspection_id: string | null;
  wbs_task_id: string | null;
  responsible_unit: string;
  responsible_person: string;
  rectification_deadline: string;
  discovered_at: string;
  status: string;
  escalated: boolean;
  escalate_reason: string;
  status_events: SafetyStatusEvent[];
  attachments: SafetyAttachment[];
  active_rectification_id: string | null;
  closed_at: string | null;
  note: string;
  idempotency_key: string | null;
  created_at: string;
  updated_at: string;
}

export interface SafetyIssueInput {
  title: string;
  type: string;
  severity: string;
  location: string;
  description?: string;
  hazard_id?: string | null;
  inspection_id?: string | null;
  wbs_task_id?: string | null;
  responsible_unit: string;
  responsible_person: string;
  rectification_deadline: string;
  discovered_at?: string | null;
  attachments?: SafetyAttachment[];
  note?: string;
  idempotency_key?: string | null;
}

export type SafetyIssuePatch = Partial<Omit<SafetyIssueInput, "idempotency_key">>;

export interface SafetyTimelineEvent {
  category: string;
  action: string;
  from_status: string | null;
  to_status: string;
  operator: string;
  note: string;
  rectification_id: string | null;
  rectification_code: string | null;
  review_code: string | null;
  created_at: string;
}

export function listSafetyIssues(projectId: string, filters: SafetyListFilters = {}) {
  return apiGetEnvelope<SafetyIssue[]>(`${safetyPath(projectId)}/issues${safetyQuery(filters)}`);
}

export function createSafetyIssue(projectId: string, body: SafetyIssueInput) {
  return writeSafety<SafetyIssue>(`${safetyPath(projectId)}/issues`, "POST", body);
}

export function getSafetyIssue(projectId: string, issueId: string) {
  return apiGetEnvelope<SafetyIssue>(
    `${safetyPath(projectId)}/issues/${encodeURIComponent(issueId)}`,
  );
}

export function updateSafetyIssue(projectId: string, issueId: string, body: SafetyIssuePatch) {
  return writeSafety<SafetyIssue>(
    `${safetyPath(projectId)}/issues/${encodeURIComponent(issueId)}`,
    "PATCH",
    body,
  );
}

export function deleteSafetyIssue(projectId: string, issueId: string) {
  return apiRequest<ApiEnvelope<null>>(
    `${safetyPath(projectId)}/issues/${encodeURIComponent(issueId)}`,
    { method: "DELETE" },
  );
}

export function escalateSafetyIssue(
  projectId: string,
  issueId: string,
  body: SafetyActionInput & { reason: string },
) {
  return writeSafety<SafetyIssue>(
    `${safetyPath(projectId)}/issues/${encodeURIComponent(issueId)}/escalate`,
    "POST",
    body,
  );
}

export function getSafetyIssueTimeline(projectId: string, issueId: string) {
  return apiGetEnvelope<SafetyTimelineEvent[]>(
    `${safetyPath(projectId)}/issues/${encodeURIComponent(issueId)}/timeline`,
  );
}

/* ------------------------------ 整改通知与整改处理 ------------------------------ */

export interface SafetyRectificationEvent {
  action: string;
  operator: string;
  note: string;
  created_at: string;
}

export interface SafetyRectification {
  id: string;
  project_id: string;
  code: string;
  issue_id: string;
  issue_code: string;
  responsible_unit: string;
  responsible_person: string;
  deadline: string;
  requirement: string;
  measures: string;
  status: string;
  completed_at: string | null;
  completion_description: string;
  completion_result: string;
  returned_count: number;
  return_reason: string;
  attachments: SafetyAttachment[];
  events: SafetyRectificationEvent[];
  note: string;
  idempotency_key: string | null;
  created_at: string;
  updated_at: string;
}

export interface SafetyRectificationInput {
  responsible_unit: string;
  responsible_person: string;
  deadline: string;
  requirement: string;
  measures?: string;
  note?: string;
  idempotency_key?: string | null;
}

export interface SafetyRectificationSubmitInput {
  operator: string;
  completion_description: string;
  completion_result: string;
  completed_at?: string | null;
  attachments?: SafetyAttachment[];
  note?: string;
}

export function listSafetyRectifications(projectId: string, filters: SafetyListFilters = {}) {
  return apiGetEnvelope<SafetyRectification[]>(
    `${safetyPath(projectId)}/rectifications${safetyQuery(filters)}`,
  );
}

export function createSafetyRectification(
  projectId: string,
  issueId: string,
  body: SafetyRectificationInput,
) {
  return writeSafety<SafetyRectification>(
    `${safetyPath(projectId)}/issues/${encodeURIComponent(issueId)}/rectifications`,
    "POST",
    body,
  );
}

export function getSafetyRectification(projectId: string, rectificationId: string) {
  return apiGetEnvelope<SafetyRectification>(
    `${safetyPath(projectId)}/rectifications/${encodeURIComponent(rectificationId)}`,
  );
}

export function submitSafetyRectification(
  projectId: string,
  rectificationId: string,
  body: SafetyRectificationSubmitInput,
) {
  return writeSafety<SafetyRectification>(
    `${safetyPath(projectId)}/rectifications/${encodeURIComponent(rectificationId)}/submit`,
    "POST",
    body,
  );
}

export function returnSafetyRectification(
  projectId: string,
  rectificationId: string,
  body: { operator: string; reason: string },
) {
  return writeSafety<SafetyRectification>(
    `${safetyPath(projectId)}/rectifications/${encodeURIComponent(rectificationId)}/return`,
    "POST",
    body,
  );
}

export function markSafetyRectificationsOverdue(projectId: string, asOf?: string) {
  const suffix = asOf ? `?as_of=${encodeURIComponent(asOf)}` : "";
  return writeSafety<SafetyRectification[]>(
    `${safetyPath(projectId)}/rectifications/mark-overdue${suffix}`,
    "POST",
    {},
  );
}

/* ------------------------------ 复查验收 ------------------------------ */

export interface SafetyReview {
  id: string;
  project_id: string;
  code: string;
  issue_id: string;
  issue_code: string;
  rectification_id: string;
  reviewer: string;
  reviewed_at: string;
  result: string;
  opinion: string;
  attachments: SafetyAttachment[];
  created_at: string;
}

export interface SafetyReviewInput {
  reviewer: string;
  reviewed_at: string;
  result: string;
  opinion: string;
  attachments?: SafetyAttachment[];
}

export function listSafetyReviews(projectId: string, filters: SafetyListFilters = {}) {
  return apiGetEnvelope<SafetyReview[]>(`${safetyPath(projectId)}/reviews${safetyQuery(filters)}`);
}

export function createSafetyReview(projectId: string, issueId: string, body: SafetyReviewInput) {
  return writeSafety<SafetyReview>(
    `${safetyPath(projectId)}/issues/${encodeURIComponent(issueId)}/reviews`,
    "POST",
    body,
  );
}

/* ------------------------------ 专项施工方案台账 ------------------------------ */

export interface SafetySchemeVersion {
  version: string;
  change_reason: string;
  prepared_date: string | null;
  attachments: SafetyAttachment[];
  note: string;
  created_at: string;
}

export interface SafetySchemeReview {
  action: string;
  from_status: string;
  to_status: string;
  reviewer: string;
  opinion: string;
  created_at: string;
}

export interface SafetyScheme {
  id: string;
  project_id: string;
  code: string;
  name: string;
  type: string;
  area: string;
  preparing_unit: string;
  preparer: string;
  version: string;
  prepared_date: string;
  planned_start: string | null;
  attachments: SafetyAttachment[];
  status: string;
  status_events: SafetyStatusEvent[];
  reviews: SafetySchemeReview[];
  versions: SafetySchemeVersion[];
  note: string;
  idempotency_key: string | null;
  created_at: string;
  updated_at: string;
}

export interface SafetySchemeInput {
  name: string;
  type: string;
  area?: string;
  preparing_unit: string;
  preparer: string;
  version?: string;
  prepared_date: string;
  planned_start?: string | null;
  attachments?: SafetyAttachment[];
  note?: string;
  idempotency_key?: string | null;
}

export interface SafetySchemeVersionInput {
  version: string;
  change_reason: string;
  prepared_date?: string | null;
  attachments?: SafetyAttachment[];
  note?: string;
}

export function listSafetySchemes(projectId: string, filters: SafetyListFilters = {}) {
  return apiGetEnvelope<SafetyScheme[]>(`${safetyPath(projectId)}/schemes${safetyQuery(filters)}`);
}

export function createSafetyScheme(projectId: string, body: SafetySchemeInput) {
  return writeSafety<SafetyScheme>(`${safetyPath(projectId)}/schemes`, "POST", body);
}

export function getSafetyScheme(projectId: string, schemeId: string) {
  return apiGetEnvelope<SafetyScheme>(
    `${safetyPath(projectId)}/schemes/${encodeURIComponent(schemeId)}`,
  );
}

export function addSafetySchemeVersion(
  projectId: string,
  schemeId: string,
  body: SafetySchemeVersionInput,
) {
  return writeSafety<SafetyScheme>(
    `${safetyPath(projectId)}/schemes/${encodeURIComponent(schemeId)}/versions`,
    "POST",
    body,
  );
}

/** 方案内部状态操作：action 取 submit、pass、return、archive、revise。 */
export function changeSafetySchemeStatus(
  projectId: string,
  schemeId: string,
  body: SafetyActionInput & { action: string },
) {
  return writeSafety<SafetyScheme>(
    `${safetyPath(projectId)}/schemes/${encodeURIComponent(schemeId)}/status`,
    "POST",
    body,
  );
}

/* ------------------------------ 危大工程监测台账 ------------------------------ */

export interface SafetyMonitoringReading {
  id: string;
  value: number;
  measured_at: string;
  status: string;
  operator: string;
  note: string;
  created_at: string;
}

export interface SafetyMonitoringDisposal {
  id: string;
  reading_id: string | null;
  operator: string;
  measures: string;
  handled_at: string;
  note: string;
  created_at: string;
}

export interface SafetyMonitoring {
  id: string;
  project_id: string;
  code: string;
  name: string;
  category: string;
  engineering_type: string;
  area: string;
  hazard_id: string | null;
  item: string;
  frequency: string;
  unit: string;
  responsible_unit: string;
  responsible_person: string;
  warning_threshold: number;
  alarm_threshold: number | null;
  status: string;
  readings: SafetyMonitoringReading[];
  disposals: SafetyMonitoringDisposal[];
  anomaly_count: number;
  note: string;
  idempotency_key: string | null;
  created_at: string;
  updated_at: string;
}

/** 阈值由项目参数确定，必须由项目自行填写，不内置任何法规阈值。 */
export interface SafetyMonitoringInput {
  name: string;
  category: string;
  engineering_type: string;
  area?: string;
  hazard_id?: string | null;
  item: string;
  frequency?: string;
  unit?: string;
  responsible_unit: string;
  responsible_person: string;
  warning_threshold: number;
  alarm_threshold?: number | null;
  note?: string;
  idempotency_key?: string | null;
}

export interface SafetyMonitoringPatch {
  name?: string;
  item?: string;
  frequency?: string;
  unit?: string;
  responsible_unit?: string;
  responsible_person?: string;
  note?: string;
}

export interface SafetyMonitoringReadingInput {
  value: number;
  measured_at: string;
  operator: string;
  note?: string;
  idempotency_key?: string | null;
}

export interface SafetyMonitoringDisposalInput {
  operator: string;
  measures: string;
  handled_at?: string | null;
  note?: string;
}

export function listSafetyMonitorings(projectId: string, filters: SafetyListFilters = {}) {
  return apiGetEnvelope<SafetyMonitoring[]>(
    `${safetyPath(projectId)}/monitorings${safetyQuery(filters)}`,
  );
}

export function createSafetyMonitoring(projectId: string, body: SafetyMonitoringInput) {
  return writeSafety<SafetyMonitoring>(`${safetyPath(projectId)}/monitorings`, "POST", body);
}

export function getSafetyMonitoring(projectId: string, monitoringId: string) {
  return apiGetEnvelope<SafetyMonitoring>(
    `${safetyPath(projectId)}/monitorings/${encodeURIComponent(monitoringId)}`,
  );
}

export function updateSafetyMonitoring(
  projectId: string,
  monitoringId: string,
  body: SafetyMonitoringPatch,
) {
  return writeSafety<SafetyMonitoring>(
    `${safetyPath(projectId)}/monitorings/${encodeURIComponent(monitoringId)}`,
    "PATCH",
    body,
  );
}

export function addSafetyMonitoringReading(
  projectId: string,
  monitoringId: string,
  body: SafetyMonitoringReadingInput,
) {
  return writeSafety<SafetyMonitoring>(
    `${safetyPath(projectId)}/monitorings/${encodeURIComponent(monitoringId)}/readings`,
    "POST",
    body,
  );
}

export function addSafetyMonitoringDisposal(
  projectId: string,
  monitoringId: string,
  body: SafetyMonitoringDisposalInput,
) {
  return writeSafety<SafetyMonitoring>(
    `${safetyPath(projectId)}/monitorings/${encodeURIComponent(monitoringId)}/disposals`,
    "POST",
    body,
  );
}

export function stopSafetyMonitoring(
  projectId: string,
  monitoringId: string,
  body: SafetyActionInput,
) {
  return writeSafety<SafetyMonitoring>(
    `${safetyPath(projectId)}/monitorings/${encodeURIComponent(monitoringId)}/stop`,
    "POST",
    body,
  );
}

/* ------------------------------ 安全教育培训 ------------------------------ */

export interface SafetyAttendeeInput {
  name: string;
  unit?: string;
  result?: "passed" | "failed" | "absent";
  score?: number | null;
  note?: string;
}

export interface SafetyAttendee extends SafetyAttendeeInput {
  id: string;
  result: "passed" | "failed" | "absent";
}

export interface SafetyTraining {
  id: string;
  project_id: string;
  code: string;
  topic: string;
  type: string;
  trained_at: string;
  location: string;
  lecturer: string;
  organizer: string;
  content: string;
  attendees: SafetyAttendee[];
  attendee_count: number;
  passed_count: number;
  failed_count: number;
  absent_count: number;
  attachments: SafetyAttachment[];
  note: string;
  idempotency_key: string | null;
  created_at: string;
}

export interface SafetyTrainingInput {
  topic: string;
  type: string;
  trained_at: string;
  location?: string;
  lecturer: string;
  organizer?: string;
  content?: string;
  attendees: SafetyAttendeeInput[];
  attachments?: SafetyAttachment[];
  note?: string;
  idempotency_key?: string | null;
}

export function listSafetyTrainings(projectId: string, filters: SafetyListFilters = {}) {
  return apiGetEnvelope<SafetyTraining[]>(
    `${safetyPath(projectId)}/trainings${safetyQuery(filters)}`,
  );
}

export function createSafetyTraining(projectId: string, body: SafetyTrainingInput) {
  return writeSafety<SafetyTraining>(`${safetyPath(projectId)}/trainings`, "POST", body);
}

export function getSafetyTraining(projectId: string, trainingId: string) {
  return apiGetEnvelope<SafetyTraining>(
    `${safetyPath(projectId)}/trainings/${encodeURIComponent(trainingId)}`,
  );
}

/* ------------------------------ 应急演练 ------------------------------ */

export interface SafetyDrillProcess {
  process: string;
  evaluation: string;
  problems: string;
  improvements: string;
  operator: string;
  completed_at: string | null;
  follow_up_status: "pending" | "in_progress" | "done";
  follow_up_deadline: string | null;
  created_at: string;
}

export interface SafetyDrill {
  id: string;
  project_id: string;
  code: string;
  name: string;
  type: string;
  planned_at: string;
  location: string;
  units: string[];
  participants: string[];
  plan: string;
  status: string;
  processes: SafetyDrillProcess[];
  status_events: SafetyStatusEvent[];
  note: string;
  idempotency_key: string | null;
  created_at: string;
  updated_at: string;
}

export interface SafetyDrillInput {
  name: string;
  type: string;
  planned_at: string;
  location?: string;
  units?: string[];
  participants?: string[];
  plan?: string;
  note?: string;
  idempotency_key?: string | null;
}

export interface SafetyDrillProcessInput {
  process: string;
  evaluation?: string;
  problems?: string;
  improvements?: string;
  operator: string;
  completed_at?: string | null;
  follow_up_deadline?: string | null;
}

export function listSafetyDrills(projectId: string, filters: SafetyListFilters = {}) {
  return apiGetEnvelope<SafetyDrill[]>(`${safetyPath(projectId)}/drills${safetyQuery(filters)}`);
}

export function createSafetyDrill(projectId: string, body: SafetyDrillInput) {
  return writeSafety<SafetyDrill>(`${safetyPath(projectId)}/drills`, "POST", body);
}

export function getSafetyDrill(projectId: string, drillId: string) {
  return apiGetEnvelope<SafetyDrill>(
    `${safetyPath(projectId)}/drills/${encodeURIComponent(drillId)}`,
  );
}

/** 演练状态操作：action 取 start、complete、cancel。 */
export function changeSafetyDrillStatus(
  projectId: string,
  drillId: string,
  body: SafetyActionInput & { action: string },
) {
  return writeSafety<SafetyDrill>(
    `${safetyPath(projectId)}/drills/${encodeURIComponent(drillId)}/status`,
    "POST",
    body,
  );
}

export function addSafetyDrillProcess(
  projectId: string,
  drillId: string,
  body: SafetyDrillProcessInput,
) {
  return writeSafety<SafetyDrill>(
    `${safetyPath(projectId)}/drills/${encodeURIComponent(drillId)}/processes`,
    "POST",
    body,
  );
}

export function updateSafetyDrillFollowUp(
  projectId: string,
  drillId: string,
  body: { operator: string; status: "pending" | "in_progress" | "done"; note?: string },
) {
  return writeSafety<SafetyDrill>(
    `${safetyPath(projectId)}/drills/${encodeURIComponent(drillId)}/follow-up`,
    "POST",
    body,
  );
}

/* ------------------------------ 安全事件 ------------------------------ */

export interface SafetyEventRecord {
  action: string;
  from_status: string;
  to_status: string;
  operator: string;
  content: string;
  created_at: string;
}

export interface SafetyEvent {
  id: string;
  project_id: string;
  code: string;
  title: string;
  type: string;
  occurred_at: string;
  location: string;
  description: string;
  units: string[];
  hazard_id: string | null;
  wbs_task_id: string | null;
  status: string;
  records: SafetyEventRecord[];
  status_events: SafetyStatusEvent[];
  attachments: SafetyAttachment[];
  note: string;
  idempotency_key: string | null;
  created_at: string;
  updated_at: string;
}

export interface SafetyEventInput {
  title: string;
  type: string;
  occurred_at: string;
  location: string;
  description: string;
  units?: string[];
  hazard_id?: string | null;
  wbs_task_id?: string | null;
  attachments?: SafetyAttachment[];
  note?: string;
  idempotency_key?: string | null;
}

export function listSafetyEvents(projectId: string, filters: SafetyListFilters = {}) {
  return apiGetEnvelope<SafetyEvent[]>(`${safetyPath(projectId)}/events${safetyQuery(filters)}`);
}

export function createSafetyEvent(projectId: string, body: SafetyEventInput) {
  return writeSafety<SafetyEvent>(`${safetyPath(projectId)}/events`, "POST", body);
}

export function getSafetyEvent(projectId: string, eventId: string) {
  return apiGetEnvelope<SafetyEvent>(
    `${safetyPath(projectId)}/events/${encodeURIComponent(eventId)}`,
  );
}

/** 事件状态操作：action 取 investigate、rectify、close。 */
export function changeSafetyEventStatus(
  projectId: string,
  eventId: string,
  body: SafetyActionInput & { action: string; content?: string },
) {
  return writeSafety<SafetyEvent>(
    `${safetyPath(projectId)}/events/${encodeURIComponent(eventId)}/status`,
    "POST",
    body,
  );
}

/* ------------------------------ 总览、统计与档案 ------------------------------ */

export interface SafetyOverview {
  risk_total: number;
  risk_by_level: Record<string, number>;
  risk_controlled: number;
  risk_pending_assessment: number;
  hazard_total: number;
  hazard_active: number;
  hazard_disabled: number;
  inspection_total: number;
  inspection_qualified: number;
  inspection_unqualified: number;
  inspection_rate: number;
  issue_total: number;
  pending_rectification: number;
  rectifying: number;
  pending_review: number;
  closed_issues: number;
  escalated_issues: number;
  overdue_rectifications: number;
  rectification_total: number;
  rectification_passed: number;
  rectification_rate: number;
  review_total: number;
  review_passed: number;
  review_pass_rate: number;
  scheme_total: number;
  scheme_review_pending: number;
  monitoring_total: number;
  monitoring_warning: number;
  monitoring_alarm: number;
  monitoring_anomalies: number;
  training_total: number;
  training_participants: number;
  drill_total: number;
  drill_completed: number;
  event_total: number;
  event_open: number;
  as_of: string;
}

export interface SafetyRiskLevelStat {
  key: string;
  label: string;
  risks: number;
  hazards: number;
  issues: number;
}

export interface SafetyAreaStat {
  key: string;
  inspections: number;
  issues: number;
  open_issues: number;
}

export interface SafetyUnitStat {
  key: string;
  issues: number;
  closed_issues: number;
  rectifications: number;
  overdue: number;
}

export interface SafetyHazardStat {
  hazard_id: string;
  hazard_code: string;
  hazard_name: string;
  inspections: number;
  issues: number;
  open_issues: number;
}

export interface SafetyMonthTrend {
  month: string;
  risks: number;
  issues: number;
  closed_issues: number;
  inspections: number;
}

export interface SafetyTrainingTypeStat {
  key: string;
  label: string;
  sessions: number;
  participants: number;
}

export interface SafetyMonitoringWarningStat {
  monitoring_id: string;
  monitoring_code: string;
  name: string;
  status: string;
  warnings: number;
  alarms: number;
}

export interface SafetyStatistics {
  overview: SafetyOverview;
  by_risk_level: SafetyRiskLevelStat[];
  by_area: SafetyAreaStat[];
  by_responsible_unit: SafetyUnitStat[];
  by_hazard: SafetyHazardStat[];
  monthly_trend: SafetyMonthTrend[];
  by_training_type: SafetyTrainingTypeStat[];
  risk_trend: SafetyMonthTrend[];
  inspection_by_type: Record<string, number>;
  issue_by_severity: Record<string, number>;
  event_by_type: Record<string, number>;
  monitoring_warnings: SafetyMonitoringWarningStat[];
}

export interface SafetyArchiveEntry {
  kind: string;
  id: string;
  code: string;
  title: string;
  status: string;
  area: string;
  responsible_unit: string;
  hazard_id: string | null;
  occurred_on: string;
  detail: Record<string, unknown>;
}

export function getSafetyOverview(projectId: string) {
  return apiGetEnvelope<SafetyOverview>(`${safetyPath(projectId)}/overview`);
}

export function getSafetyStatistics(projectId: string, month?: string) {
  return apiGetEnvelope<SafetyStatistics>(
    `${safetyPath(projectId)}/statistics${safetyQuery({ month })}`,
  );
}

export function listSafetyArchive(projectId: string, filters: SafetyListFilters = {}) {
  return apiGetEnvelope<SafetyArchiveEntry[]>(
    `${safetyPath(projectId)}/archive${safetyQuery(filters)}`,
  );
}

/* ------------------------------ 施工设备管理 ------------------------------ */

/**
 * 施工设备管理。数据由后端内存仓储提供，服务重启即丢失；金额由后端以 Decimal 计算，
 * 接口统一返回两位小数文本，前端只做展示，不做金额运算。
 */
export type EquipmentStatus =
  | "pending_acceptance"
  | "idle"
  | "in_use"
  | "fault"
  | "maintenance"
  | "returned"
  | "disabled";

export const EQUIPMENT_STATUS_LABELS: Record<EquipmentStatus, string> = {
  pending_acceptance: "待验收",
  idle: "闲置",
  in_use: "使用中",
  fault: "故障",
  maintenance: "保养中",
  returned: "已退场",
  disabled: "停用",
};

export type EquipmentSource = "owned" | "leased" | "subcontractor";
export type EquipmentCheckType = "daily" | "periodic" | "special" | "entry" | "exit";
export type EquipmentCheckResult = "qualified" | "unqualified" | "not_applicable";
export type EquipmentMaintenanceType =
  | "routine"
  | "level_one"
  | "level_two"
  | "overhaul"
  | "special";
export type EquipmentMaintenanceStatus = "planned" | "in_progress" | "completed" | "failed" | "cancelled";
export type EquipmentFaultType =
  | "mechanical"
  | "electrical"
  | "hydraulic"
  | "structural"
  | "control"
  | "other";
export type EquipmentFaultSeverity = "minor" | "major" | "critical";
export type EquipmentRepairStatus =
  | "reported"
  | "assigned"
  | "repairing"
  | "pending_acceptance"
  | "completed"
  | "cancelled"
  | "returned";
export type EquipmentTransferStatus = "pending" | "accepted" | "rejected" | "cancelled";
export type EquipmentExitStatus = "pending" | "approved" | "rejected";
export type EquipmentCostCategory = "lease" | "repair" | "maintenance" | "usage" | "other";
export type EquipmentAcceptanceResult = "passed" | "rejected";
export type EquipmentUsageStatus = "active" | "ended";
export type EquipmentWarningType =
  | "maintenance_overdue"
  | "inspection_overdue"
  | "fault"
  | "repair_overdue"
  | "idle";

export interface EquipmentAttachment {
  name: string;
  description: string;
  url: string;
}

export interface EquipmentCheckItem {
  name: string;
  result: EquipmentCheckResult;
  note: string;
}

export interface EquipmentMaintenanceItem {
  name: string;
  result: string;
  note: string;
}

export interface EquipmentPartUsage {
  material_id: string | null;
  material_code: string;
  name: string;
  quantity: string;
  unit: string;
}

export interface EquipmentStatusEvent {
  action: string;
  from_status: string | null;
  to_status: string;
  operator: string;
  note: string;
  created_at: string;
}

export interface EquipmentCategory {
  id: string;
  project_id: string;
  kind: string;
  code: string;
  name: string;
  description: string;
  enabled: boolean;
  system: boolean;
  created_at: string;
  updated_at: string;
}

export type EquipmentCategoryInput = Pick<EquipmentCategory, "kind" | "code" | "name" | "description"> & {
  idempotency_key?: string | null;
};

export type EquipmentCategoryPatch = Partial<Pick<EquipmentCategory, "name" | "description" | "enabled">>;

export interface SiteLogEquipmentUsage {
  site_log_id: string;
  log_no: string;
  log_date: string | null;
  construction_location: string;
  equipment_id: string;
  equipment_name: string;
  equipment_no: string;
  machine_shift: string | null;
  usage_hours: string | null;
  work_status: string;
  fault_status: string;
  remark: string;
}

export interface Equipment {
  id: string;
  project_id: string;
  code: string;
  name: string;
  category: string;
  model: string;
  specification: string;
  brand: string;
  manufacturer: string;
  serial_number: string;
  purchase_date: string | null;
  original_value: string | null;
  source: EquipmentSource;
  owner_unit: string;
  responsible_person: string;
  technical_params: string;
  unit: string;
  equipment_type: string;
  usage: string;
  status: EquipmentStatus;
  current_location: string;
  current_area: string;
  wbs_task_id: string | null;
  note: string;
  attachments: EquipmentAttachment[];
  status_events: EquipmentStatusEvent[];
  site_log_usages: SiteLogEquipmentUsage[];
  idempotency_key: string | null;
  created_at: string;
  updated_at: string;
}

export type EquipmentInput = Pick<
  Equipment,
  | "name"
  | "category"
  | "model"
  | "specification"
  | "brand"
  | "manufacturer"
  | "serial_number"
  | "purchase_date"
  | "original_value"
  | "source"
  | "owner_unit"
  | "responsible_person"
  | "technical_params"
  | "unit"
  | "equipment_type"
  | "usage"
  | "note"
> & { attachments?: EquipmentAttachment[]; idempotency_key?: string | null };

export type EquipmentPatch = Partial<EquipmentInput>;

export interface EquipmentStatusActionInput {
  operator?: string;
  note?: string;
  attachments?: EquipmentAttachment[];
}

export interface EquipmentEntry {
  id: string;
  project_id: string;
  code: string;
  equipment_id: string;
  equipment_code: string;
  equipment_name: string;
  entry_date: string;
  source: EquipmentSource;
  entry_unit: string;
  location: string;
  quantity: number;
  responsible_person: string;
  items: EquipmentCheckItem[];
  result: EquipmentAcceptanceResult | null;
  acceptor: string;
  opinion: string;
  reason: string;
  accepted_at: string | null;
  attachments: EquipmentAttachment[];
  note: string;
  idempotency_key: string | null;
  created_at: string;
  updated_at: string;
}

export interface EquipmentEntryInput {
  equipment_id: string;
  entry_date: string;
  source?: EquipmentSource;
  entry_unit?: string;
  location?: string;
  quantity?: number;
  responsible_person?: string;
  items?: EquipmentCheckItem[];
  attachments?: EquipmentAttachment[];
  note?: string;
  idempotency_key?: string | null;
}

export interface EquipmentEntryAcceptanceInput {
  result: EquipmentAcceptanceResult;
  acceptor: string;
  opinion?: string;
  reason?: string;
  items?: EquipmentCheckItem[] | null;
  attachments?: EquipmentAttachment[];
  accepted_at?: string | null;
}

export interface EquipmentUsageWorkload {
  hours: string;
  shifts: string;
  workload: string;
  recorded_at: string;
  operator: string;
  note: string;
}

export interface EquipmentUsage {
  id: string;
  project_id: string;
  code: string;
  equipment_id: string;
  equipment_code: string;
  equipment_name: string;
  area: string;
  wbs_task_id: string | null;
  wbs_task_code: string;
  wbs_task_name: string;
  use_unit: string;
  operator: string;
  start_date: string;
  planned_end_date: string | null;
  actual_end_date: string | null;
  status: EquipmentUsageStatus;
  total_hours: string;
  total_shifts: string;
  workloads: EquipmentUsageWorkload[];
  status_events: EquipmentStatusEvent[];
  note: string;
  idempotency_key: string | null;
  created_at: string;
  updated_at: string;
}

export interface EquipmentUsageInput {
  equipment_id: string;
  area?: string;
  wbs_task_id?: string | null;
  use_unit?: string;
  operator?: string;
  start_date: string;
  planned_end_date?: string | null;
  note?: string;
  idempotency_key?: string | null;
}

export interface EquipmentUsageWorkloadInput {
  hours?: string;
  shifts?: string;
  workload?: string;
  recorded_at?: string | null;
  operator?: string;
  note?: string;
}

export interface EquipmentUsageEndInput {
  end_date: string;
  operator?: string;
  note?: string;
  suspended?: boolean;
}

export interface EquipmentCheck {
  id: string;
  project_id: string;
  code: string;
  equipment_id: string;
  equipment_code: string;
  equipment_name: string;
  type: EquipmentCheckType;
  items: EquipmentCheckItem[];
  result: EquipmentCheckResult;
  inspector: string;
  checked_at: string;
  opinion: string;
  issue_description: string;
  safety_inspection_id: string | null;
  safety_hazard_id: string | null;
  fault_id: string | null;
  repair_id: string | null;
  attachments: EquipmentAttachment[];
  idempotency_key: string | null;
  created_at: string;
  updated_at: string;
}

export interface EquipmentCheckInput {
  equipment_id: string;
  type?: EquipmentCheckType;
  items: EquipmentCheckItem[];
  inspector: string;
  checked_at?: string | null;
  opinion?: string;
  issue_description?: string;
  safety_inspection_id?: string | null;
  safety_hazard_id?: string | null;
  attachments?: EquipmentAttachment[];
  idempotency_key?: string | null;
}

export interface EquipmentCheckPlan {
  id: string;
  project_id: string;
  code: string;
  equipment_id: string;
  equipment_code: string;
  equipment_name: string;
  type: EquipmentCheckType;
  interval_days: number;
  next_due: string;
  responsible_person: string;
  active: boolean;
  note: string;
  idempotency_key: string | null;
  created_at: string;
  updated_at: string;
}

export interface EquipmentCheckPlanInput {
  equipment_id: string;
  type?: EquipmentCheckType;
  interval_days?: number;
  next_due: string;
  responsible_person?: string;
  note?: string;
  idempotency_key?: string | null;
}

export interface EquipmentCheckConvertInput {
  target: "fault" | "repair";
  severity?: EquipmentFaultSeverity;
  fault_type?: EquipmentFaultType;
  description?: string;
  reporter?: string;
  reporter_note?: string;
}

export interface EquipmentMaintenance {
  id: string;
  project_id: string;
  code: string;
  equipment_id: string;
  equipment_code: string;
  equipment_name: string;
  type: EquipmentMaintenanceType;
  interval_days: number;
  items: EquipmentMaintenanceItem[];
  planned_date: string;
  actual_date: string | null;
  responsible_person: string;
  maintenance_unit: string;
  content: string;
  result: string;
  cost: string;
  next_planned_date: string | null;
  status: EquipmentMaintenanceStatus;
  overdue: boolean;
  fault_id: string | null;
  attachments: EquipmentAttachment[];
  status_events: EquipmentStatusEvent[];
  note: string;
  idempotency_key: string | null;
  created_at: string;
  updated_at: string;
}

export interface EquipmentMaintenancePlanInput {
  equipment_id: string;
  type?: EquipmentMaintenanceType;
  interval_days?: number;
  items?: EquipmentMaintenanceItem[];
  planned_date: string;
  responsible_person?: string;
  maintenance_unit?: string;
  note?: string;
  idempotency_key?: string | null;
}

export interface EquipmentMaintenanceCompleteInput {
  actual_date: string;
  performer: string;
  maintenance_unit?: string;
  content?: string;
  result?: "qualified" | "failed";
  cost?: string;
  items?: EquipmentMaintenanceItem[] | null;
  next_planned_date?: string | null;
  fault_found?: boolean;
  attachments?: EquipmentAttachment[];
  note?: string;
}

export interface EquipmentFault {
  id: string;
  project_id: string;
  code: string;
  equipment_id: string;
  equipment_code: string;
  equipment_name: string;
  type: EquipmentFaultType;
  description: string;
  discovered_at: string;
  discoverer: string;
  severity: EquipmentFaultSeverity;
  impact: string;
  safety_risk: string;
  suspended: boolean;
  source_check_id: string | null;
  safety_hazard_id: string | null;
  repair_ids: string[];
  attachments: EquipmentAttachment[];
  idempotency_key: string | null;
  created_at: string;
  updated_at: string;
}

export interface EquipmentFaultInput {
  equipment_id: string;
  type?: EquipmentFaultType;
  description: string;
  discovered_at?: string | null;
  discoverer?: string;
  severity?: EquipmentFaultSeverity;
  impact?: string;
  safety_risk?: string;
  suspend_equipment?: boolean;
  source_check_id?: string | null;
  safety_hazard_id?: string | null;
  attachments?: EquipmentAttachment[];
  idempotency_key?: string | null;
}

export interface EquipmentRepair {
  id: string;
  project_id: string;
  code: string;
  fault_id: string;
  fault_code: string;
  equipment_id: string;
  equipment_code: string;
  equipment_name: string;
  status: EquipmentRepairStatus;
  repair_unit: string;
  repairer: string;
  started_at: string | null;
  ended_at: string | null;
  content: string;
  parts: EquipmentPartUsage[];
  cost: string;
  labor_cost: string;
  parts_cost: string;
  result: string;
  acceptance_result: EquipmentAcceptanceResult | null;
  acceptor: string;
  acceptance_opinion: string;
  acceptance_reason: string;
  accepted_at: string | null;
  restore_requested: boolean;
  attachments: EquipmentAttachment[];
  status_events: EquipmentStatusEvent[];
  note: string;
  idempotency_key: string | null;
  created_at: string;
  updated_at: string;
}

export interface EquipmentRepairInput {
  fault_id: string;
  repair_unit?: string;
  note?: string;
  idempotency_key?: string | null;
}

export interface EquipmentRepairAssignInput {
  repair_unit: string;
  repairer?: string;
  operator?: string;
  note?: string;
}

export interface EquipmentRepairStartInput {
  repairer?: string;
  started_at?: string | null;
  operator?: string;
  note?: string;
}

export interface EquipmentRepairFinishInput {
  ended_at?: string | null;
  content: string;
  parts?: EquipmentPartUsage[];
  cost?: string;
  labor_cost?: string;
  parts_cost?: string;
  result?: string;
  operator?: string;
  attachments?: EquipmentAttachment[];
  note?: string;
}

export interface EquipmentRepairAcceptInput {
  result: EquipmentAcceptanceResult;
  acceptor: string;
  opinion?: string;
  reason?: string;
  accepted_at?: string | null;
  restore_equipment?: boolean;
}

export interface EquipmentTransfer {
  id: string;
  project_id: string;
  code: string;
  equipment_id: string;
  equipment_code: string;
  equipment_name: string;
  from_project_id: string;
  to_project_id: string;
  reason: string;
  transfer_date: string;
  from_responsible: string;
  to_responsible: string;
  status: EquipmentTransferStatus;
  acceptance_result: EquipmentAcceptanceResult | null;
  acceptor: string;
  acceptance_opinion: string;
  accepted_at: string | null;
  status_events: EquipmentStatusEvent[];
  note: string;
  idempotency_key: string | null;
  created_at: string;
  updated_at: string;
}

export interface EquipmentTransferInput {
  equipment_id: string;
  to_project_id: string;
  reason: string;
  transfer_date: string;
  from_responsible?: string;
  to_responsible?: string;
  note?: string;
  idempotency_key?: string | null;
}

export interface EquipmentTransferAcceptInput {
  result: EquipmentAcceptanceResult;
  acceptor: string;
  opinion?: string;
  accepted_at?: string | null;
}

export interface EquipmentExit {
  id: string;
  project_id: string;
  code: string;
  equipment_id: string;
  equipment_code: string;
  equipment_name: string;
  reason: string;
  exit_date: string;
  responsible_person: string;
  status: EquipmentExitStatus;
  result: EquipmentAcceptanceResult | null;
  acceptor: string;
  opinion: string;
  reject_reason: string;
  accepted_at: string | null;
  items: EquipmentCheckItem[];
  force_closed: boolean;
  pending_note: string;
  attachments: EquipmentAttachment[];
  status_events: EquipmentStatusEvent[];
  note: string;
  idempotency_key: string | null;
  created_at: string;
  updated_at: string;
}

export interface EquipmentExitInput {
  equipment_id: string;
  reason: string;
  exit_date: string;
  responsible_person?: string;
  items?: EquipmentCheckItem[];
  force_close_pending?: boolean;
  pending_note?: string;
  attachments?: EquipmentAttachment[];
  note?: string;
  idempotency_key?: string | null;
}

export interface EquipmentExitAcceptInput {
  result: EquipmentAcceptanceResult;
  acceptor: string;
  opinion?: string;
  reason?: string;
  accepted_at?: string | null;
  items?: EquipmentCheckItem[] | null;
}

export interface EquipmentCost {
  id: string;
  project_id: string;
  code: string;
  equipment_id: string;
  equipment_code: string;
  equipment_name: string;
  category: EquipmentCostCategory;
  amount: string;
  occurred_on: string;
  source_id: string | null;
  source_kind: string;
  description: string;
  unit_name: string;
  idempotency_key: string | null;
  created_at: string;
  updated_at: string;
}

export interface EquipmentCostInput {
  equipment_id: string;
  category: EquipmentCostCategory;
  amount: string;
  occurred_on: string;
  source_id?: string | null;
  source_kind?: string;
  description?: string;
  unit_name?: string;
  idempotency_key?: string | null;
}

export interface EquipmentCategoryCount {
  key: string;
  label: string;
  count: number;
}

export interface EquipmentMonthTrend {
  month: string;
  entries: number;
  exits: number;
  in_use: number;
}

export interface EquipmentOverview {
  total: number;
  on_site: number;
  returned: number;
  pending_acceptance: number;
  in_use: number;
  idle: number;
  fault: number;
  maintenance: number;
  disabled: number;
  maintenance_due: number;
  maintenance_overdue: number;
  pending_repair: number;
  utilization_rate: string;
  fault_rate: string;
  repair_count: number;
  repair_cost: string;
  maintenance_cost: string;
  lease_cost: string;
  total_cost: string;
  by_status: Record<string, number>;
  by_category: EquipmentCategoryCount[];
  as_of: string;
}

export interface EquipmentCostStat {
  equipment_id: string;
  equipment_code: string;
  equipment_name: string;
  category: string;
  repair_cost: string;
  maintenance_cost: string;
  lease_cost: string;
  usage_cost: string;
  total_cost: string;
  repair_count: number;
}

export interface EquipmentCostCategoryStat {
  key: string;
  label: string;
  amount: string;
}

export interface EquipmentMonthCostStat {
  month: string;
  amount: string;
}

export interface EquipmentSourceCostStat {
  key: string;
  label: string;
  equipment_count: number;
  amount: string;
}

export interface EquipmentRepairStat {
  repair_id: string;
  repair_code: string;
  equipment_code: string;
  equipment_name: string;
  status: string;
  cost: string;
  overdue: boolean;
}

export interface EquipmentMaintenanceDue {
  maintenance_id: string;
  maintenance_code: string;
  equipment_id: string;
  equipment_code: string;
  equipment_name: string;
  planned_date: string;
  overdue_days: number;
  overdue: boolean;
}

export interface EquipmentStatistics {
  overview: EquipmentOverview;
  by_category: EquipmentCategoryCount[];
  by_status: EquipmentCategoryCount[];
  by_source: EquipmentCategoryCount[];
  monthly_trend: EquipmentMonthTrend[];
  by_equipment: EquipmentCostStat[];
  by_category_cost: EquipmentCostCategoryStat[];
  by_month_cost: EquipmentMonthCostStat[];
  by_source_cost: EquipmentSourceCostStat[];
  repair_stats: EquipmentRepairStat[];
  maintenance_due: EquipmentMaintenanceDue[];
}

export interface EquipmentArchiveEntry {
  kind: string;
  id: string;
  code: string;
  title: string;
  status: string;
  equipment_id: string;
  equipment_code: string;
  occurred_on: string;
  detail: Record<string, unknown>;
}

export interface EquipmentWarning {
  type: EquipmentWarningType;
  label: string;
  equipment_id: string;
  equipment_code: string;
  equipment_name: string;
  source_kind: string;
  source_id: string;
  source_code: string;
  rule: string;
  trigger: string;
  due_date: string | null;
  overdue_days: number;
  severity: "info" | "warning" | "critical";
}

export interface EquipmentArchive {
  equipment: Equipment;
  entries: EquipmentEntry[];
  usages: EquipmentUsage[];
  checks: EquipmentCheck[];
  maintenances: EquipmentMaintenance[];
  faults: EquipmentFault[];
  repairs: EquipmentRepair[];
  transfers: EquipmentTransfer[];
  exits: EquipmentExit[];
  costs: EquipmentCost[];
  warnings: EquipmentWarning[];
  total_cost: string;
}

export interface EquipmentListFilters {
  status?: string;
  category?: string;
  source?: string;
  result?: string;
  type?: string;
  severity?: string;
  kind?: string;
  equipment_id?: string;
  month?: string;
  overdue_only?: boolean;
  keyword?: string;
  page?: number;
  limit?: number;
}

const equipmentPath = (projectId: string) => `${projectPath(projectId)}/equipment`;

function equipmentQuery(filters: EquipmentListFilters): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(filters)) {
    if (value === undefined || value === null || value === "" || value === false) continue;
    search.set(key, String(value));
  }
  return search.size ? `?${search}` : "";
}

async function writeEquipment<T>(path: string, method: ApiMethod, body: unknown): Promise<T> {
  const response = await apiRequest<ApiEnvelope<T>>(path, { method, body });
  return response.data;
}

export function getEquipmentOverview(projectId: string) {
  return apiGetEnvelope<EquipmentOverview>(`${equipmentPath(projectId)}/overview`);
}

export function getEquipmentStatistics(projectId: string, month?: string) {
  return apiGetEnvelope<EquipmentStatistics>(
    `${equipmentPath(projectId)}/statistics${equipmentQuery({ month })}`,
  );
}

export function listEquipmentWarnings(projectId: string) {
  return apiGetEnvelope<EquipmentWarning[]>(`${equipmentPath(projectId)}/warnings`);
}

export function listEquipmentArchive(projectId: string, filters: EquipmentListFilters = {}) {
  return apiGetEnvelope<EquipmentArchiveEntry[]>(
    `${equipmentPath(projectId)}/archive${equipmentQuery({ ...filters, limit: filters.limit ?? 100 })}`,
  );
}

export function getEquipmentArchive(projectId: string, equipmentId: string) {
  return apiGetEnvelope<EquipmentArchive>(
    `${equipmentPath(projectId)}/equipment/${encodeURIComponent(equipmentId)}/archive`,
  );
}

export function listEquipmentCategories(projectId: string, kind?: string) {
  return apiGetEnvelope<EquipmentCategory[]>(
    `${equipmentPath(projectId)}/categories${equipmentQuery({ kind })}`,
  );
}

export function createEquipmentCategory(projectId: string, input: EquipmentCategoryInput) {
  return writeEquipment<EquipmentCategory>(`${equipmentPath(projectId)}/categories`, "POST", input);
}

export function updateEquipmentCategory(
  projectId: string,
  categoryId: string,
  input: EquipmentCategoryPatch,
) {
  return writeEquipment<EquipmentCategory>(
    `${equipmentPath(projectId)}/categories/${encodeURIComponent(categoryId)}`,
    "PATCH",
    input,
  );
}

export function listEquipment(projectId: string, filters: EquipmentListFilters = {}) {
  return apiGetEnvelope<Equipment[]>(
    `${equipmentPath(projectId)}/equipment${equipmentQuery({ ...filters, limit: filters.limit ?? 100 })}`,
  );
}

export function getEquipment(projectId: string, equipmentId: string) {
  return apiGetEnvelope<Equipment>(
    `${equipmentPath(projectId)}/equipment/${encodeURIComponent(equipmentId)}`,
  );
}

export function createEquipment(projectId: string, input: EquipmentInput) {
  return writeEquipment<Equipment>(`${equipmentPath(projectId)}/equipment`, "POST", input);
}

export function updateEquipment(projectId: string, equipmentId: string, input: EquipmentPatch) {
  return writeEquipment<Equipment>(
    `${equipmentPath(projectId)}/equipment/${encodeURIComponent(equipmentId)}`,
    "PATCH",
    input,
  );
}

export function disableEquipment(projectId: string, equipmentId: string, input: EquipmentStatusActionInput = {}) {
  return writeEquipment<Equipment>(
    `${equipmentPath(projectId)}/equipment/${encodeURIComponent(equipmentId)}/disable`,
    "POST",
    input,
  );
}

export function listEquipmentEntries(projectId: string, filters: EquipmentListFilters = {}) {
  return apiGetEnvelope<EquipmentEntry[]>(
    `${equipmentPath(projectId)}/entries${equipmentQuery({ ...filters, limit: filters.limit ?? 100 })}`,
  );
}

export function createEquipmentEntry(projectId: string, input: EquipmentEntryInput) {
  return writeEquipment<EquipmentEntry>(`${equipmentPath(projectId)}/entries`, "POST", input);
}

export function acceptEquipmentEntry(projectId: string, entryId: string, input: EquipmentEntryAcceptanceInput) {
  return writeEquipment<EquipmentEntry>(
    `${equipmentPath(projectId)}/entries/${encodeURIComponent(entryId)}/accept`,
    "POST",
    input,
  );
}

export function listEquipmentUsages(projectId: string, filters: EquipmentListFilters = {}) {
  return apiGetEnvelope<EquipmentUsage[]>(
    `${equipmentPath(projectId)}/usages${equipmentQuery({ ...filters, limit: filters.limit ?? 100 })}`,
  );
}

export function createEquipmentUsage(projectId: string, input: EquipmentUsageInput) {
  return writeEquipment<EquipmentUsage>(`${equipmentPath(projectId)}/usages`, "POST", input);
}

export function addEquipmentWorkload(projectId: string, usageId: string, input: EquipmentUsageWorkloadInput) {
  return writeEquipment<EquipmentUsage>(
    `${equipmentPath(projectId)}/usages/${encodeURIComponent(usageId)}/workloads`,
    "POST",
    input,
  );
}

export function endEquipmentUsage(projectId: string, usageId: string, input: EquipmentUsageEndInput) {
  return writeEquipment<EquipmentUsage>(
    `${equipmentPath(projectId)}/usages/${encodeURIComponent(usageId)}/end`,
    "POST",
    input,
  );
}

export function listEquipmentChecks(projectId: string, filters: EquipmentListFilters = {}) {
  return apiGetEnvelope<EquipmentCheck[]>(
    `${equipmentPath(projectId)}/checks${equipmentQuery({ ...filters, limit: filters.limit ?? 100 })}`,
  );
}

export function createEquipmentCheck(projectId: string, input: EquipmentCheckInput) {
  return writeEquipment<EquipmentCheck>(`${equipmentPath(projectId)}/checks`, "POST", input);
}

export function convertEquipmentCheck(projectId: string, checkId: string, input: EquipmentCheckConvertInput) {
  return writeEquipment<EquipmentCheck>(
    `${equipmentPath(projectId)}/checks/${encodeURIComponent(checkId)}/convert`,
    "POST",
    input,
  );
}

export function listEquipmentCheckPlans(projectId: string) {
  return apiGetEnvelope<EquipmentCheckPlan[]>(`${equipmentPath(projectId)}/check-plans`);
}

export function createEquipmentCheckPlan(projectId: string, input: EquipmentCheckPlanInput) {
  return writeEquipment<EquipmentCheckPlan>(`${equipmentPath(projectId)}/check-plans`, "POST", input);
}

export function listEquipmentMaintenances(projectId: string, filters: EquipmentListFilters = {}) {
  return apiGetEnvelope<EquipmentMaintenance[]>(
    `${equipmentPath(projectId)}/maintenances${equipmentQuery({ ...filters, limit: filters.limit ?? 100 })}`,
  );
}

export function createEquipmentMaintenancePlan(projectId: string, input: EquipmentMaintenancePlanInput) {
  return writeEquipment<EquipmentMaintenance>(`${equipmentPath(projectId)}/maintenances`, "POST", input);
}

export function completeEquipmentMaintenance(
  projectId: string,
  maintenanceId: string,
  input: EquipmentMaintenanceCompleteInput,
) {
  return writeEquipment<EquipmentMaintenance>(
    `${equipmentPath(projectId)}/maintenances/${encodeURIComponent(maintenanceId)}/complete`,
    "POST",
    input,
  );
}

export function cancelEquipmentMaintenance(
  projectId: string,
  maintenanceId: string,
  input: EquipmentStatusActionInput = {},
) {
  return writeEquipment<EquipmentMaintenance>(
    `${equipmentPath(projectId)}/maintenances/${encodeURIComponent(maintenanceId)}/cancel`,
    "POST",
    input,
  );
}

export function listEquipmentFaults(projectId: string, filters: EquipmentListFilters = {}) {
  return apiGetEnvelope<EquipmentFault[]>(
    `${equipmentPath(projectId)}/faults${equipmentQuery({ ...filters, limit: filters.limit ?? 100 })}`,
  );
}

export function createEquipmentFault(projectId: string, input: EquipmentFaultInput) {
  return writeEquipment<EquipmentFault>(`${equipmentPath(projectId)}/faults`, "POST", input);
}

export function listEquipmentRepairs(projectId: string, filters: EquipmentListFilters = {}) {
  return apiGetEnvelope<EquipmentRepair[]>(
    `${equipmentPath(projectId)}/repairs${equipmentQuery({ ...filters, limit: filters.limit ?? 100 })}`,
  );
}

export function createEquipmentRepair(projectId: string, input: EquipmentRepairInput) {
  return writeEquipment<EquipmentRepair>(`${equipmentPath(projectId)}/repairs`, "POST", input);
}

export function assignEquipmentRepair(projectId: string, repairId: string, input: EquipmentRepairAssignInput) {
  return writeEquipment<EquipmentRepair>(
    `${equipmentPath(projectId)}/repairs/${encodeURIComponent(repairId)}/assign`,
    "POST",
    input,
  );
}

export function startEquipmentRepair(projectId: string, repairId: string, input: EquipmentRepairStartInput = {}) {
  return writeEquipment<EquipmentRepair>(
    `${equipmentPath(projectId)}/repairs/${encodeURIComponent(repairId)}/start`,
    "POST",
    input,
  );
}

export function finishEquipmentRepair(projectId: string, repairId: string, input: EquipmentRepairFinishInput) {
  return writeEquipment<EquipmentRepair>(
    `${equipmentPath(projectId)}/repairs/${encodeURIComponent(repairId)}/finish`,
    "POST",
    input,
  );
}

export function acceptEquipmentRepair(projectId: string, repairId: string, input: EquipmentRepairAcceptInput) {
  return writeEquipment<EquipmentRepair>(
    `${equipmentPath(projectId)}/repairs/${encodeURIComponent(repairId)}/accept`,
    "POST",
    input,
  );
}

export function cancelEquipmentRepair(
  projectId: string,
  repairId: string,
  input: EquipmentStatusActionInput = {},
) {
  return writeEquipment<EquipmentRepair>(
    `${equipmentPath(projectId)}/repairs/${encodeURIComponent(repairId)}/cancel`,
    "POST",
    input,
  );
}

export function listEquipmentTransfers(projectId: string, filters: EquipmentListFilters = {}) {
  return apiGetEnvelope<EquipmentTransfer[]>(
    `${equipmentPath(projectId)}/transfers${equipmentQuery({ ...filters, limit: filters.limit ?? 100 })}`,
  );
}

export function createEquipmentTransfer(projectId: string, input: EquipmentTransferInput) {
  return writeEquipment<EquipmentTransfer>(`${equipmentPath(projectId)}/transfers`, "POST", input);
}

export function acceptEquipmentTransfer(projectId: string, transferId: string, input: EquipmentTransferAcceptInput) {
  return writeEquipment<EquipmentTransfer>(
    `${equipmentPath(projectId)}/transfers/${encodeURIComponent(transferId)}/accept`,
    "POST",
    input,
  );
}

export function listEquipmentExits(projectId: string, filters: EquipmentListFilters = {}) {
  return apiGetEnvelope<EquipmentExit[]>(
    `${equipmentPath(projectId)}/exits${equipmentQuery({ ...filters, limit: filters.limit ?? 100 })}`,
  );
}

export function createEquipmentExit(projectId: string, input: EquipmentExitInput) {
  return writeEquipment<EquipmentExit>(`${equipmentPath(projectId)}/exits`, "POST", input);
}

export function acceptEquipmentExit(projectId: string, exitId: string, input: EquipmentExitAcceptInput) {
  return writeEquipment<EquipmentExit>(
    `${equipmentPath(projectId)}/exits/${encodeURIComponent(exitId)}/accept`,
    "POST",
    input,
  );
}

export function listEquipmentCosts(projectId: string, filters: EquipmentListFilters = {}) {
  return apiGetEnvelope<EquipmentCost[]>(
    `${equipmentPath(projectId)}/costs${equipmentQuery({ ...filters, limit: filters.limit ?? 100 })}`,
  );
}

export function createEquipmentCost(projectId: string, input: EquipmentCostInput) {
  return writeEquipment<EquipmentCost>(`${equipmentPath(projectId)}/costs`, "POST", input);
}

export type LaborPersonStatus = "registered" | "pending_entry" | "active" | "exited" | "disabled";
export type LaborGender = "male" | "female" | "other";
export type LaborCompanyStatus = "active" | "inactive";
export type LaborTeamStatus = "active" | "inactive";
export type LaborEntryResult = "pending" | "passed" | "rejected";
export type LaborExitResult = "pending" | "passed" | "rejected";
export type LaborVerificationStatus = "unverified" | "pending" | "verified" | "rejected";
export type LaborCertificateType = "special_operation" | "vocational" | "position" | "other";
export type LaborAttendanceStatus =
  | "normal"
  | "late"
  | "early_leave"
  | "late_and_early"
  | "absent"
  | "leave"
  | "rest"
  | "overtime";
export type LaborAttendanceSource = "manual" | "import";
export type LaborLeaveType = "personal" | "sick" | "annual" | "marriage" | "bereavement" | "other";
export type LaborApprovalStatus = "pending" | "approved" | "rejected";
export type LaborTrainingType = "safety" | "pre_shift" | "disclosure" | "skill" | "other";
export type LaborTrainingResult = "pending" | "completed" | "failed";
export type LaborWageMethod = "daily" | "monthly" | "piece" | "other";
export type LaborWageStatus =
  | "draft"
  | "pending_confirm"
  | "confirmed"
  | "pending_payment"
  | "paid"
  | "cancelled";
export type LaborWarningType =
  | "cert_expiring"
  | "cert_expired"
  | "cert_unverified"
  | "training_incomplete"
  | "wage_unconfirmed";

export interface LaborStatusEvent extends StatusEvent {
  action: string;
  from_status: string | null;
  to_status: string;
  operator: string;
  note: string;
  created_at: string;
}

export interface LaborAttachment {
  name: string;
  description: string;
  url: string;
}

export interface LaborCheckItem {
  name: string;
  result: string;
  note: string;
}

export interface LaborCompany {
  id: string;
  project_id: string;
  code: string;
  name: string;
  credit_code: string;
  legal_representative: string;
  contact: string;
  phone: string;
  qualification_level: string;
  qualification_expiry: string | null;
  status: LaborCompanyStatus;
  note: string;
  status_events: LaborStatusEvent[];
  idempotency_key: string | null;
  created_at: string;
  updated_at: string;
}

export interface LaborCompanyInput {
  name: string;
  credit_code: string;
  legal_representative?: string;
  contact?: string;
  phone?: string;
  qualification_level?: string;
  qualification_expiry?: string | null;
  note?: string;
  idempotency_key?: string | null;
}

export interface LaborCompanyPatch {
  name?: string | null;
  legal_representative?: string | null;
  contact?: string | null;
  phone?: string | null;
  qualification_level?: string | null;
  qualification_expiry?: string | null;
  note?: string | null;
}

export interface SiteLogLaborUsage {
  log_id: string;
  log_no: string;
  log_date: string | null;
  construction_location: string;
  team: string;
  trade: string;
  attendance_count: number;
  working_count: number;
  absence_count: number;
  work_content: string;
  remark: string;
}

export interface LaborTeam {
  id: string;
  project_id: string;
  code: string;
  name: string;
  company_id: string | null;
  company_name: string;
  leader: string;
  trade: string;
  work_area: string;
  planned_count: number;
  current_count: number;
  status: LaborTeamStatus;
  note: string;
  status_events: LaborStatusEvent[];
  site_log_usages: SiteLogLaborUsage[];
  idempotency_key: string | null;
  created_at: string;
  updated_at: string;
}

export interface LaborTeamInput {
  name: string;
  company_id?: string | null;
  leader?: string;
  trade?: string;
  work_area?: string;
  planned_count?: number;
  note?: string;
  idempotency_key?: string | null;
}

export interface LaborTeamPatch {
  name?: string | null;
  company_id?: string | null;
  leader?: string | null;
  trade?: string | null;
  work_area?: string | null;
  planned_count?: number | null;
  note?: string | null;
}

export interface TeamAssignment {
  id: string;
  project_id: string;
  person_id: string;
  person_name: string;
  team_id: string;
  team_name: string;
  change_type: "assign" | "transfer_in" | "transfer_out" | "leader_change";
  from_team_id: string | null;
  from_team_name: string;
  operator: string;
  note: string;
  created_at: string;
}

export interface TeamHistory {
  id: string;
  project_id: string;
  person_id: string;
  person_name: string;
  team_id: string;
  team_name: string;
  change_type: "assign" | "transfer_in" | "transfer_out" | "leader_change";
  from_team_id: string | null;
  from_team_name: string;
  operator: string;
  note: string;
  created_at: string;
}

export interface LaborPerson {
  id: string;
  project_id: string;
  code: string;
  name: string;
  gender: LaborGender;
  phone: string;
  id_number: string;
  unit: string;
  company_id: string | null;
  company_name: string;
  team_id: string | null;
  team_name: string;
  trade: string;
  position: string;
  skill_level: string;
  contact: string;
  emergency_phone: string;
  status: LaborPersonStatus;
  note: string;
  attachments: LaborAttachment[];
  status_events: LaborStatusEvent[];
  created_at: string;
  updated_at: string;
}

export interface LaborPersonInput {
  name: string;
  gender?: LaborGender;
  phone?: string;
  id_number?: string;
  unit?: string;
  company_id?: string | null;
  team_id?: string | null;
  trade?: string;
  position?: string;
  skill_level?: string;
  contact?: string;
  emergency_phone?: string;
  note?: string;
  attachments?: LaborAttachment[];
  idempotency_key?: string | null;
}

export interface LaborPersonPatch {
  name?: string | null;
  gender?: LaborGender | null;
  phone?: string | null;
  id_number?: string | null;
  unit?: string | null;
  company_id?: string | null;
  trade?: string | null;
  position?: string | null;
  skill_level?: string | null;
  contact?: string | null;
  emergency_phone?: string | null;
  note?: string | null;
}

export interface LaborEntry {
  id: string;
  project_id: string;
  code: string;
  person_id: string;
  person_code: string;
  person_name: string;
  company_id: string | null;
  company_name: string;
  team_id: string | null;
  team_name: string;
  trade: string;
  position: string;
  entry_date: string;
  id_checked: boolean;
  id_check_status: string;
  materials: LaborCheckItem[];
  safety_education: string;
  certificate_check: string;
  result: LaborEntryResult;
  acceptor: string;
  opinion: string;
  reason: string;
  accepted_at: string | null;
  status_events: LaborStatusEvent[];
  note: string;
  idempotency_key: string | null;
  created_at: string;
  updated_at: string;
}

export interface LaborEntryInput {
  person_id: string;
  company_id?: string | null;
  team_id?: string | null;
  trade?: string;
  position?: string;
  entry_date: string;
  id_checked?: boolean;
  id_check_status?: string;
  materials?: LaborCheckItem[];
  safety_education?: string;
  certificate_check?: string;
  note?: string;
  idempotency_key?: string | null;
}

export interface LaborExit {
  id: string;
  project_id: string;
  code: string;
  person_id: string;
  person_code: string;
  person_name: string;
  exit_date: string;
  reason: string;
  team_handling: string;
  materials: LaborCheckItem[];
  unpaid_wage_count: number;
  pending_attendance_count: number;
  result: LaborExitResult;
  acceptor: string;
  opinion: string;
  reason_rejected: string;
  accepted_at: string | null;
  status_events: LaborStatusEvent[];
  note: string;
  idempotency_key: string | null;
  created_at: string;
  updated_at: string;
}

export interface LaborExitInput {
  person_id: string;
  exit_date: string;
  reason?: string;
  team_handling?: string;
  materials?: LaborCheckItem[];
  note?: string;
  idempotency_key?: string | null;
}

export interface LaborCertificate {
  id: string;
  project_id: string;
  code: string;
  person_id: string;
  person_code: string;
  person_name: string;
  name: string;
  number: string;
  issuer: string;
  type: LaborCertificateType;
  level: string;
  issued_date: string | null;
  expiry_date: string;
  verify_status: LaborVerificationStatus;
  verifier: string;
  note: string;
  attachments: LaborAttachment[];
  status_events: LaborStatusEvent[];
  idempotency_key: string | null;
  created_at: string;
  updated_at: string;
}

export interface LaborCertificateInput {
  person_id: string;
  name: string;
  number: string;
  issuer?: string;
  type?: LaborCertificateType;
  level?: string;
  issued_date?: string | null;
  expiry_date: string;
  note?: string;
  attachments?: LaborAttachment[];
  idempotency_key?: string | null;
}

export interface LaborAttendance {
  id: string;
  project_id: string;
  code: string;
  person_id: string;
  person_code: string;
  person_name: string;
  team_id: string | null;
  team_name: string;
  trade: string;
  attendance_date: string;
  status: LaborAttendanceStatus;
  check_in: string | null;
  check_out: string | null;
  late: boolean;
  early_leave: boolean;
  absent: boolean;
  overtime_hours: string;
  source: LaborAttendanceSource;
  note: string;
  corrections: AttendanceCorrection[];
  created_at: string;
  updated_at: string;
}

export interface LaborAttendanceInput {
  person_id: string;
  attendance_date: string;
  status?: LaborAttendanceStatus;
  check_in?: string | null;
  check_out?: string | null;
  late?: boolean;
  early_leave?: boolean;
  absent?: boolean;
  overtime_hours?: string;
  source?: LaborAttendanceSource;
  note?: string;
}

export interface LaborAttendanceCorrectionInput {
  status?: LaborAttendanceStatus;
  check_in?: string | null;
  check_out?: string | null;
  late?: boolean;
  early_leave?: boolean;
  absent?: boolean;
  overtime_hours?: string;
  reason: string;
  operator?: string;
}

export interface LaborLeave {
  id: string;
  project_id: string;
  code: string;
  person_id: string;
  person_code: string;
  person_name: string;
  leave_type: LaborLeaveType;
  start_date: string;
  end_date: string;
  hours: string;
  reason: string;
  apply_date: string | null;
  status: LaborApprovalStatus;
  approver: string;
  opinion: string;
  approved_at: string | null;
  status_events: LaborStatusEvent[];
  idempotency_key: string | null;
  created_at: string;
  updated_at: string;
}

export interface LaborLeaveInput {
  person_id: string;
  leave_type?: LaborLeaveType;
  start_date: string;
  end_date: string;
  hours?: string;
  reason?: string;
  apply_date?: string | null;
  idempotency_key?: string | null;
}

export interface TrainingParticipant {
  person_id: string;
  person_code: string;
  person_name: string;
  attended: boolean;
  passed: boolean | null;
  result: string;
}

export interface LaborTrainingParticipantInput {
  person_id: string;
  attended?: boolean;
  passed?: boolean | null;
  result?: string;
}

export interface LaborTraining {
  id: string;
  project_id: string;
  code: string;
  name: string;
  type: LaborTrainingType;
  content: string;
  location: string;
  training_date: string | null;
  lecturer: string;
  duration_hours: string;
  wbs_task_id: string | null;
  wbs_task_code: string;
  wbs_task_name: string;
  safety_training_id: string | null;
  safety_training_name: string;
  result: LaborTrainingResult;
  participants: TrainingParticipant[];
  attachments: LaborAttachment[];
  status_events: LaborStatusEvent[];
  note: string;
  idempotency_key: string | null;
  created_at: string;
  updated_at: string;
}

export interface LaborTrainingInput {
  name: string;
  type?: LaborTrainingType;
  content?: string;
  location?: string;
  training_date?: string | null;
  lecturer?: string;
  duration_hours?: string;
  wbs_task_id?: string | null;
  safety_training_id?: string | null;
  participants?: TrainingParticipant[];
  attachments?: LaborAttachment[];
  note?: string;
  idempotency_key?: string | null;
}

export interface AttendanceCorrection {
  before: Record<string, unknown>;
  after: Record<string, unknown>;
  reason: string;
  operator: string;
  created_at: string;
}

export interface WageCorrection {
  before: Record<string, unknown>;
  after: Record<string, unknown>;
  reason: string;
  operator: string;
  created_at: string;
}

export interface LaborWage {
  id: string;
  project_id: string;
  code: string;
  person_id: string;
  person_code: string;
  person_name: string;
  company_id: string | null;
  company_name: string;
  team_id: string | null;
  team_name: string;
  month: string;
  method: LaborWageMethod;
  work_days: string;
  hours: string;
  quantity: string;
  base_amount: string;
  overtime_amount: string;
  bonus: string;
  deduction: string;
  gross_amount: string;
  net_amount: string;
  attendance_summary: Record<string, unknown>;
  status: LaborWageStatus;
  paid_date: string | null;
  note: string;
  corrections: WageCorrection[];
  status_events: LaborStatusEvent[];
  idempotency_key: string | null;
  created_at: string;
  updated_at: string;
}

export interface LaborWageInput {
  person_id: string;
  month: string;
  method?: LaborWageMethod;
  work_days?: string;
  hours?: string;
  quantity?: string;
  base_amount?: string;
  overtime_amount?: string;
  bonus?: string;
  deduction?: string;
  note?: string;
  idempotency_key?: string | null;
}

export interface LaborWagePatch {
  method?: LaborWageMethod | null;
  work_days?: string | null;
  hours?: string | null;
  quantity?: string | null;
  base_amount?: string | null;
  overtime_amount?: string | null;
  bonus?: string | null;
  deduction?: string | null;
  note?: string | null;
}

export interface NameCount {
  name: string;
  count: number;
}

export interface MonthTrend {
  month: string;
  entries: number;
  exits: number;
}

export interface LaborOverview {
  total_persons: number;
  active_persons: number;
  exited_persons: number;
  pending_entry_persons: number;
  team_count: number;
  today_attendance: number;
  absent_count: number;
  late_count: number;
  early_leave_count: number;
  cert_expiring_count: number;
  cert_expired_count: number;
  training_pending_count: number;
  wage_total_amount: string;
  wage_pending_count: number;
  trade_distribution: NameCount[];
  team_distribution: NameCount[];
  entry_exit_trend: MonthTrend[];
}

export interface LaborStatistics {
  month: string;
  attendance_total: number;
  normal_count: number;
  late_count: number;
  early_leave_count: number;
  absent_count: number;
  leave_count: number;
  overtime_count: number;
  by_team: NameCount[];
  by_trade: NameCount[];
}

export interface LaborWarning {
  type: LaborWarningType;
  target_id: string;
  target_name: string;
  person_id: string | null;
  person_name: string;
  detail: string;
  due_date: string | null;
}

export interface LaborArchiveEntry {
  kind: string;
  id: string;
  code: string;
  title: string;
  status: string;
  person_id: string;
  person_code: string;
  team_id: string | null;
  team_name: string;
  occurred_on: string;
  detail: Record<string, unknown>;
}

export interface LaborArchive {
  person: LaborPerson;
  company: LaborCompany | null;
  team_history: TeamHistory[];
  entries: LaborEntry[];
  exits: LaborExit[];
  attendance: LaborAttendance[];
  leaves: LaborLeave[];
  certificates: LaborCertificate[];
  trainings: LaborTraining[];
  wages: LaborWage[];
  warnings: LaborWarning[];
  events: LaborStatusEvent[];
}

export interface LaborListFilters {
  status?: string;
  result?: string;
  person_id?: string;
  team_id?: string;
  company_id?: string;
  trade?: string;
  type?: string;
  warning?: string;
  keyword?: string;
  month?: string;
  attendance_date?: string;
  page?: number;
  limit?: number;
}

export interface LaborArchiveFilters {
  person_id?: string;
  team_id?: string;
  kind?: string;
  keyword?: string;
  month?: string;
  page?: number;
  limit?: number;
}

const laborPath = (projectId: string) => `${projectPath(projectId)}/labor`;

function laborQuery(filters: Record<string, string | number | boolean | null | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(filters)) {
    if (value === undefined || value === null || value === "" || value === false) continue;
    search.set(key, String(value));
  }
  return search.size ? `?${search}` : "";
}

async function writeLabor<T>(path: string, method: ApiMethod, body: unknown): Promise<T> {
  const response = await apiRequest<ApiEnvelope<T>>(path, { method, body });
  return response.data;
}

export function getLaborOverview(projectId: string) {
  return apiGetEnvelope<LaborOverview>(`${laborPath(projectId)}/overview`);
}

export function getLaborStatistics(projectId: string, month?: string) {
  return apiGetEnvelope<LaborStatistics>(
    `${laborPath(projectId)}/statistics${laborQuery({ month })}`,
  );
}

export function listLaborWarnings(projectId: string) {
  return apiGetEnvelope<LaborWarning[]>(`${laborPath(projectId)}/warnings`);
}

export function listLaborArchive(projectId: string, filters: LaborArchiveFilters = {}) {
  return apiGetEnvelope<LaborArchiveEntry[]>(
    `${laborPath(projectId)}/archive${laborQuery({ ...filters, limit: filters.limit ?? 100 })}`,
  );
}

export function getLaborArchive(projectId: string, personId: string) {
  return apiGetEnvelope<LaborArchive>(
    `${laborPath(projectId)}/archive/${encodeURIComponent(personId)}`,
  );
}

export function listLaborCompanies(
  projectId: string,
  filters: { status?: string; keyword?: string } = {},
) {
  return apiGetEnvelope<LaborCompany[]>(`${laborPath(projectId)}/companies${laborQuery(filters)}`);
}

export function createLaborCompany(projectId: string, input: LaborCompanyInput) {
  return writeLabor<LaborCompany>(`${laborPath(projectId)}/companies`, "POST", input);
}

export function updateLaborCompany(
  projectId: string,
  companyId: string,
  input: LaborCompanyPatch,
) {
  return writeLabor<LaborCompany>(
    `${laborPath(projectId)}/companies/${encodeURIComponent(companyId)}`,
    "PATCH",
    input,
  );
}

export function disableLaborCompany(
  projectId: string,
  companyId: string,
  input: { reason?: string },
) {
  return writeLabor<LaborCompany>(
    `${laborPath(projectId)}/companies/${encodeURIComponent(companyId)}/disable`,
    "POST",
    input,
  );
}

export function getLaborTeam(projectId: string, teamId: string) {
  return apiGetEnvelope<LaborTeam>(
    `${laborPath(projectId)}/teams/${encodeURIComponent(teamId)}`,
  );
}

export function listLaborTeams(
  projectId: string,
  filters: { status?: string; keyword?: string } = {},
) {
  return apiGetEnvelope<LaborTeam[]>(`${laborPath(projectId)}/teams${laborQuery(filters)}`);
}

export function createLaborTeam(projectId: string, input: LaborTeamInput) {
  return writeLabor<LaborTeam>(`${laborPath(projectId)}/teams`, "POST", input);
}

export function updateLaborTeam(projectId: string, teamId: string, input: LaborTeamPatch) {
  return writeLabor<LaborTeam>(
    `${laborPath(projectId)}/teams/${encodeURIComponent(teamId)}`,
    "PATCH",
    input,
  );
}

export function disableLaborTeam(projectId: string, teamId: string, input: { reason?: string }) {
  return writeLabor<LaborTeam>(
    `${laborPath(projectId)}/teams/${encodeURIComponent(teamId)}/disable`,
    "POST",
    input,
  );
}

export function listTeamMembers(projectId: string, teamId: string) {
  return apiGetEnvelope<LaborPerson[]>(
    `${laborPath(projectId)}/teams/${encodeURIComponent(teamId)}/members`,
  );
}

export function assignTeamMember(
  projectId: string,
  teamId: string,
  input: {
    person_id: string;
    note?: string;
    operator?: string;
    idempotency_key?: string;
  },
) {
  return writeLabor<TeamAssignment>(
    `${laborPath(projectId)}/teams/${encodeURIComponent(teamId)}/members`,
    "POST",
    input,
  );
}

export function transferOutTeamMember(
  projectId: string,
  teamId: string,
  input: { person_id: string; operator?: string; note?: string },
) {
  return writeLabor<TeamAssignment>(
    `${laborPath(projectId)}/teams/${encodeURIComponent(teamId)}/transfer-out`,
    "POST",
    input,
  );
}

export function changeTeamLeader(
  projectId: string,
  teamId: string,
  input: {
    leader: string;
    note?: string;
    operator?: string;
  },
) {
  return writeLabor<TeamAssignment>(
    `${laborPath(projectId)}/teams/${encodeURIComponent(teamId)}/leader`,
    "POST",
    input,
  );
}

export function listTeamHistory(projectId: string, teamId: string) {
  return apiGetEnvelope<TeamHistory[]>(
    `${laborPath(projectId)}/teams/${encodeURIComponent(teamId)}/history`,
  );
}

export function listLaborPersons(
  projectId: string,
  filters: {
    status?: string;
    trade?: string;
    company_id?: string;
    team_id?: string;
    keyword?: string;
    page?: number;
    limit?: number;
  } = {},
) {
  return apiGetEnvelope<LaborPerson[]>(`${laborPath(projectId)}/persons${laborQuery(filters)}`);
}

export function createLaborPerson(projectId: string, input: LaborPersonInput) {
  return writeLabor<LaborPerson>(`${laborPath(projectId)}/persons`, "POST", input);
}

export function updateLaborPerson(projectId: string, personId: string, input: LaborPersonPatch) {
  return writeLabor<LaborPerson>(
    `${laborPath(projectId)}/persons/${encodeURIComponent(personId)}`,
    "PATCH",
    input,
  );
}

export function disableLaborPerson(
  projectId: string,
  personId: string,
  input: { reason?: string },
) {
  return writeLabor<LaborPerson>(
    `${laborPath(projectId)}/persons/${encodeURIComponent(personId)}/disable`,
    "POST",
    input,
  );
}

export function listLaborEntries(projectId: string, filters: LaborListFilters = {}) {
  return apiGetEnvelope<LaborEntry[]>(
    `${laborPath(projectId)}/entries${laborQuery({ ...filters })}`,
  );
}

export function createLaborEntry(projectId: string, input: LaborEntryInput) {
  return writeLabor<LaborEntry>(`${laborPath(projectId)}/entries`, "POST", input);
}

export function acceptLaborEntry(
  projectId: string,
  entryId: string,
  input: { result: string; acceptor: string; opinion?: string; reason?: string },
) {
  return writeLabor<LaborEntry>(
    `${laborPath(projectId)}/entries/${encodeURIComponent(entryId)}/accept`,
    "POST",
    input,
  );
}

export function listLaborExits(projectId: string, filters: LaborListFilters = {}) {
  return apiGetEnvelope<LaborExit[]>(`${laborPath(projectId)}/exits${laborQuery({ ...filters })}`);
}

export function createLaborExit(projectId: string, input: LaborExitInput) {
  return writeLabor<LaborExit>(`${laborPath(projectId)}/exits`, "POST", input);
}

export function acceptLaborExit(
  projectId: string,
  exitId: string,
  input: { result: string; acceptor: string; opinion?: string; reason?: string },
) {
  return writeLabor<LaborExit>(
    `${laborPath(projectId)}/exits/${encodeURIComponent(exitId)}/accept`,
    "POST",
    input,
  );
}

export function listLaborCertificates(
  projectId: string,
  filters: { person_id?: string; warning?: string; keyword?: string; limit?: number } = {},
) {
  return apiGetEnvelope<LaborCertificate[]>(
    `${laborPath(projectId)}/certificates${laborQuery(filters)}`,
  );
}

export function createLaborCertificate(projectId: string, input: LaborCertificateInput) {
  return writeLabor<LaborCertificate>(`${laborPath(projectId)}/certificates`, "POST", input);
}

export function updateLaborCertificate(
  projectId: string,
  certificateId: string,
  input: Partial<LaborCertificateInput>,
) {
  return writeLabor<LaborCertificate>(
    `${laborPath(projectId)}/certificates/${encodeURIComponent(certificateId)}`,
    "PATCH",
    input,
  );
}

export function verifyLaborCertificate(
  projectId: string,
  certificateId: string,
  input: { status: "unverified" | "pending" | "verified" | "rejected"; verifier?: string; note?: string },
) {
  return writeLabor<LaborCertificate>(
    `${laborPath(projectId)}/certificates/${encodeURIComponent(certificateId)}/verify`,
    "POST",
    input,
  );
}

export function listLaborAttendance(
  projectId: string,
  filters: {
    person_id?: string;
    attendance_date?: string;
    status?: string;
    month?: string;
    keyword?: string;
    limit?: number;
  } = {},
) {
  return apiGetEnvelope<LaborAttendance[]>(
    `${laborPath(projectId)}/attendance${laborQuery(filters)}`,
  );
}

export function createLaborAttendance(projectId: string, input: LaborAttendanceInput) {
  return writeLabor<LaborAttendance>(`${laborPath(projectId)}/attendance`, "POST", input);
}

export function correctLaborAttendance(
  projectId: string,
  attendanceId: string,
  input: LaborAttendanceCorrectionInput,
) {
  return writeLabor<LaborAttendance>(
    `${laborPath(projectId)}/attendance/${encodeURIComponent(attendanceId)}/correct`,
    "POST",
    input,
  );
}

export function listLaborLeaves(
  projectId: string,
  filters: { person_id?: string; status?: string; month?: string; limit?: number } = {},
) {
  return apiGetEnvelope<LaborLeave[]>(`${laborPath(projectId)}/leaves${laborQuery(filters)}`);
}

export function createLaborLeave(projectId: string, input: LaborLeaveInput) {
  return writeLabor<LaborLeave>(`${laborPath(projectId)}/leaves`, "POST", input);
}

export function approveLaborLeave(
  projectId: string,
  leaveId: string,
  input: { result: string; approver: string; opinion?: string; reason?: string },
) {
  return writeLabor<LaborLeave>(
    `${laborPath(projectId)}/leaves/${encodeURIComponent(leaveId)}/approve`,
    "POST",
    input,
  );
}

export function listLaborTrainings(
  projectId: string,
  filters: { type?: string; result?: string; keyword?: string; limit?: number } = {},
) {
  return apiGetEnvelope<LaborTraining[]>(
    `${laborPath(projectId)}/trainings${laborQuery(filters)}`,
  );
}

export function createLaborTraining(projectId: string, input: LaborTrainingInput) {
  return writeLabor<LaborTraining>(`${laborPath(projectId)}/trainings`, "POST", input);
}

export function recordLaborTraining(
  projectId: string,
  trainingId: string,
  input: { participants: LaborTrainingParticipantInput[]; note?: string },
) {
  return writeLabor<LaborTraining>(
    `${laborPath(projectId)}/trainings/${encodeURIComponent(trainingId)}/record`,
    "POST",
    input,
  );
}

export function listLaborWages(
  projectId: string,
  filters: {
    person_id?: string;
    month?: string;
    status?: string;
    keyword?: string;
    limit?: number;
  } = {},
) {
  return apiGetEnvelope<LaborWage[]>(`${laborPath(projectId)}/wages${laborQuery(filters)}`);
}

export function createLaborWage(projectId: string, input: LaborWageInput) {
  return writeLabor<LaborWage>(`${laborPath(projectId)}/wages`, "POST", input);
}

export function updateLaborWage(projectId: string, wageId: string, input: LaborWagePatch) {
  return writeLabor<LaborWage>(
    `${laborPath(projectId)}/wages/${encodeURIComponent(wageId)}`,
    "PATCH",
    input,
  );
}

export function correctLaborWage(
  projectId: string,
  wageId: string,
  input: { patch: Partial<LaborWageInput>; reason: string; operator?: string },
) {
  return writeLabor<LaborWage>(
    `${laborPath(projectId)}/wages/${encodeURIComponent(wageId)}/correct`,
    "POST",
    input,
  );
}

export function advanceLaborWage(
  projectId: string,
  wageId: string,
  action: string,
  input: { operator?: string; note?: string; paid_date?: string } = {},
) {
  return writeLabor<LaborWage>(
    `${laborPath(projectId)}/wages/${encodeURIComponent(wageId)}/${encodeURIComponent(action)}`,
    "POST",
    input,
  );
}

export function deleteLaborWage(projectId: string, wageId: string) {
  return writeLabor<{ deleted: boolean }>(
    `${laborPath(projectId)}/wages/${encodeURIComponent(wageId)}`,
    "DELETE",
    undefined,
  );
}

// ---------- 施工计划与关键线路 ----------
export type SchedulePlanType =
  | "master"
  | "level1"
  | "level2"
  | "level3"
  | "monthly"
  | "weekly"
  | "special";
export type SchedulePlanStatus =
  | "draft"
  | "pending_review"
  | "approved"
  | "rejected"
  | "published"
  | "archived";
export type ScheduleTaskStatus = "not_started" | "in_progress" | "completed" | "blocked";
export type ScheduleRelationType = "FS" | "SS" | "FF" | "SF";
export type ScheduleImportance = "low" | "medium" | "high" | "critical";
export type ScheduleRiskLevel = "low" | "medium" | "high" | "critical";

export const SCHEDULE_PLAN_TYPE_LABELS: Record<SchedulePlanType, string> = {
  master: "总控计划",
  level1: "一级计划",
  level2: "二级计划",
  level3: "三级计划",
  monthly: "月度计划",
  weekly: "周计划",
  special: "专项计划",
};

export const SCHEDULE_PLAN_STATUS_LABELS: Record<SchedulePlanStatus, string> = {
  draft: "草稿",
  pending_review: "待审核",
  approved: "已批准",
  rejected: "已驳回",
  published: "已发布",
  archived: "已归档",
};

export const SCHEDULE_TASK_STATUS_LABELS: Record<ScheduleTaskStatus, string> = {
  not_started: "未开始",
  in_progress: "进行中",
  completed: "已完成",
  blocked: "受阻",
};

export interface ScheduleOperation {
  operator?: string | null;
  reason?: string | null;
  idempotency_key?: string | null;
}

export interface SchedulePlan extends ScheduleOperation {
  id: string;
  project_id: string;
  root_plan_id: string;
  code: string;
  name: string;
  plan_type: string;
  version: number;
  start_date: string;
  end_date: string;
  compiler: string;
  compiled_date: string | null;
  description: string | null;
  status: string;
  predecessor_plan_id: string | null;
  task_count: number;
  milestone_count: number;
  critical_duration: number | null;
  current_variance: number;
  created_at: string;
  updated_at: string;
}

export interface SchedulePlanInput extends ScheduleOperation {
  code: string;
  name: string;
  plan_type: SchedulePlanType;
  start_date: string;
  end_date: string;
  compiler: string;
  compiled_date?: string | null;
  description?: string | null;
}

export interface SchedulePlanPatch extends ScheduleOperation {
  name?: string | null;
  plan_type?: SchedulePlanType | null;
  start_date?: string | null;
  end_date?: string | null;
  compiler?: string | null;
  compiled_date?: string | null;
  description?: string | null;
}

export interface SchedulePlanCopyInput extends ScheduleOperation {
  code: string;
  name?: string | null;
  start_date?: string | null;
  end_date?: string | null;
}

export interface SchedulePlanActionInput extends ScheduleOperation {
  result?: "approved" | "rejected" | null;
  comment?: string | null;
}

export interface ScheduleTask extends ScheduleOperation {
  id: string;
  project_id: string;
  plan_id: string;
  code: string;
  wbs_task_id: string;
  wbs_task_code: string;
  wbs_task_name: string;
  name: string;
  parent_id: string | null;
  start_date: string;
  end_date: string;
  duration_days: number;
  actual_start: string | null;
  actual_end: string | null;
  planned_percent: number;
  actual_percent: number;
  status: string;
  is_milestone: boolean;
  is_critical: boolean;
  responsible_unit: string | null;
  note: string | null;
  created_at: string;
  updated_at: string;
}

export interface ScheduleTaskInput extends ScheduleOperation {
  code: string;
  wbs_task_id: string;
  name: string;
  parent_id?: string | null;
  start_date: string;
  end_date: string;
  duration_days?: number | null;
  status?: ScheduleTaskStatus;
  is_milestone?: boolean;
  responsible_unit?: string | null;
  note?: string | null;
  actual_start?: string | null;
  actual_end?: string | null;
  actual_percent?: number;
}

export interface ScheduleTaskPatch extends ScheduleOperation {
  name?: string | null;
  parent_id?: string | null;
  start_date?: string | null;
  end_date?: string | null;
  duration_days?: number | null;
  status?: ScheduleTaskStatus | null;
  is_milestone?: boolean | null;
  responsible_unit?: string | null;
  note?: string | null;
  actual_start?: string | null;
  actual_end?: string | null;
  actual_percent?: number | null;
}

export interface ScheduleDependency extends ScheduleOperation {
  id: string;
  project_id: string;
  plan_id: string;
  predecessor_id: string;
  successor_id: string;
  relation_type: string;
  lag_days: number;
  lead_days: number;
  created_at: string;
  updated_at: string;
  reason: string | null;
}

export interface ScheduleDependencyInput extends ScheduleOperation {
  predecessor_id: string;
  successor_id: string;
  relation_type: ScheduleRelationType;
  lag_days?: number;
  lead_days?: number;
}

export interface ScheduleDependencyPatch extends ScheduleOperation {
  relation_type?: ScheduleRelationType | null;
  lag_days?: number | null;
  lead_days?: number | null;
}

export interface ScheduleMilestone extends ScheduleOperation {
  id: string;
  project_id: string;
  plan_id: string;
  code: string;
  name: string;
  task_id: string | null;
  planned_date: string;
  actual_date: string | null;
  milestone_type: string;
  importance: string;
  responsible_unit: string | null;
  note: string | null;
  is_completed: boolean;
  variance_days: number | null;
  created_at: string;
  updated_at: string;
}

export interface ScheduleMilestoneInput extends ScheduleOperation {
  name: string;
  task_id?: string | null;
  planned_date: string;
  milestone_type?: "milestone" | "handover" | "inspection" | "opening" | "closing" | "other";
  importance?: ScheduleImportance;
  responsible_unit?: string | null;
  note?: string | null;
}

export interface ScheduleMilestonePatch extends ScheduleOperation {
  name?: string | null;
  task_id?: string | null;
  planned_date?: string | null;
  milestone_type?: ScheduleMilestoneInput["milestone_type"] | null;
  importance?: ScheduleImportance | null;
  responsible_unit?: string | null;
  note?: string | null;
}

export interface ScheduleMilestoneCompleteInput extends ScheduleOperation {
  actual_date: string;
  result?: "completed" | "reopened";
}

export interface ScheduleBaselineTask {
  task_id: string;
  code: string;
  name: string;
  wbs_task_id: string;
  parent_id: string | null;
  start_date: string;
  end_date: string;
  duration_days: number;
  is_milestone: boolean;
  responsible_unit: string | null;
}

export interface ScheduleBaseline extends ScheduleOperation {
  id: string;
  project_id: string;
  plan_id: string;
  root_plan_id: string;
  version: number;
  name: string;
  effective_date: string;
  description: string | null;
  created_at: string;
  operator: string | null;
  task_count: number;
  duration_days: number;
  digest: string;
  tasks: ScheduleBaselineTask[];
  relations: Array<Record<string, unknown>>;
  milestones: Array<Record<string, unknown>>;
}

export interface ScheduleBaselineInput extends ScheduleOperation {
  name: string;
  effective_date: string;
  description?: string | null;
}

export interface ScheduleChange extends ScheduleOperation {
  id: string;
  project_id: string;
  plan_id: string;
  code: string;
  task_id: string;
  before_start_date: string;
  before_end_date: string;
  before_duration_days: number;
  after_start_date: string | null;
  after_end_date: string | null;
  after_duration_days: number | null;
  reason: string;
  impact_analysis: string | null;
  applied_at: string;
  status: string;
  reviewer: string | null;
  opinion: string | null;
  reviewed_at: string | null;
  executed_at: string | null;
  new_plan_id: string | null;
  cpm_before_digest: string | null;
  cpm_after_digest: string | null;
  result: string | null;
}

export interface ScheduleChangeInput extends ScheduleOperation {
  task_id: string;
  reason: string;
  impact_analysis?: string | null;
  new_start_date?: string | null;
  new_end_date?: string | null;
  new_duration_days?: number | null;
}

export interface ScheduleChangeReviewInput extends ScheduleOperation {
  result: "approved" | "rejected";
  opinion?: string | null;
}

export interface ScheduleEvent {
  seq: number;
  project_id: string;
  entity_type: string;
  entity_id: string;
  action: string;
  from_status: string | null;
  to_status: string | null;
  actor: string | null;
  reason: string | null;
  at: string;
}

export interface ScheduleCpmTask {
  task_id: string;
  code: string;
  name: string;
  duration_days: number;
  es: number;
  ef: number;
  ls: number;
  lf: number;
  total_float: number;
  free_float: number;
  is_critical: boolean;
  start_date: string;
  end_date: string;
}

export interface ScheduleCpmResult {
  plan_id: string;
  project_id: string;
  version: number;
  calculated_at: string;
  input_digest: string;
  total_duration_days: number;
  project_start: string;
  project_finish: string;
  critical_tasks: string[];
  critical_paths: string[][];
  tasks: ScheduleCpmTask[];
  unsupported_relations: string[];
  algorithm: string;
}

export interface ScheduleVarianceTask {
  task_id: string;
  code: string;
  name: string;
  planned_start_date: string;
  planned_end_date: string;
  actual_start_date: string | null;
  actual_end_date: string | null;
  planned_percent: number;
  actual_percent: number;
  progress_variance: number;
  start_variance_days: number | null;
  finish_variance_days: number | null;
  total_float: number | null;
  is_critical: boolean;
  is_overdue: boolean;
  risk_reason: string | null;
  forecast_end_date: string | null;
}

export interface ScheduleVarianceMilestone {
  milestone_id: string;
  name: string;
  planned_date: string;
  actual_date: string | null;
  variance_days: number;
  is_overdue: boolean;
  importance: string;
  responsible_unit: string | null;
}

export interface ScheduleVariance {
  plan_id: string;
  project_id: string;
  as_of: string;
  planned_percent: number;
  actual_percent: number;
  progress_variance: number;
  planned_finish_date: string;
  forecast_finish_date: string;
  finish_variance_days: number;
  overdue_task_ids: string[];
  due_7_days_task_ids: string[];
  due_30_days_task_ids: string[];
  critical_delay_task_ids: string[];
  tasks: ScheduleVarianceTask[];
  milestones: ScheduleVarianceMilestone[];
}

export interface ScheduleExecutionDeviationTask {
  plan_id: string;
  task_id: string;
  wbs_task_id: string;
  wbs_task_code: string;
  wbs_task_name: string;
  code: string;
  name: string;
  planned_start_date: string;
  planned_end_date: string;
  actual_start_date: string | null;
  actual_end_date: string | null;
  planned_percent: number | null;
  actual_percent: number | null;
  progress_variance: number | null;
  status: string;
  is_critical: boolean;
  is_lagged: boolean;
  is_critical_delay: boolean;
  deviation_types: string[];
  max_lag_days: number | null;
  lag_days_by_type: Record<string, number>;
  is_data_insufficient: boolean;
  data_insufficient_reasons: string[];
  basis: string[];
}

export interface ScheduleExecutionDeviationSummary {
  task_count: number;
  not_started_task_count: number;
  normal_task_count: number;
  lagged_task_count: number;
  overdue_unfinished_task_count: number;
  late_completion_task_count: number;
  critical_delay_task_count: number;
  data_insufficient_task_count: number;
  start_delay_task_count: number;
  progress_behind_task_count: number;
  planned_percent: number;
  actual_percent: number;
  progress_variance: number;
  as_of: string;
  detail_rule: string;
}

export interface ScheduleExecutionDeviation {
  project_id: string;
  plan_id: string;
  plan_code: string;
  plan_name: string;
  plan_status: string;
  as_of: string;
  applicable: boolean;
  not_applicable_reason: string | null;
  summary: ScheduleExecutionDeviationSummary;
  deviation_counts: Record<string, number>;
  tasks: ScheduleExecutionDeviationTask[];
  detail_rule: string;
}

export interface ScheduleWarning {
  code: string;
  level: string;
  target_type: string;
  target_id: string;
  target_name: string;
  plan_id: string;
  detail: string;
  due_date: string | null;
}

export interface ScheduleStatistics {
  project_id: string;
  plan_count: number;
  published_plan_count: number;
  task_count: number;
  completed_task_count: number;
  in_progress_task_count: number;
  overdue_task_count: number;
  critical_task_count: number;
  critical_overdue_task_count: number;
  milestone_total: number;
  milestone_completed: number;
  milestone_completion_rate: number;
  overall_variance: number;
  forecast_finish_date: string | null;
  risk_level: string;
  generated_at: string;
}

export interface ScheduleVersionDiffItem {
  task_id: string;
  code: string;
  name: string;
  field: string;
  before: unknown;
  after: unknown;
}

export interface ScheduleVersionDiff {
  project_id: string;
  plan_id: string;
  from_version_id: string;
  from_version_name: string;
  to_version_id: string;
  to_version_name: string;
  changes: ScheduleVersionDiffItem[];
}

export interface ScheduleOverview {
  project_id: string;
  statistics: ScheduleStatistics;
  plans: SchedulePlan[];
  notice?: string;
}

export interface ScheduleChangeImpact {
  change: ScheduleChange;
  before: ScheduleCpmResult;
  after: ScheduleCpmResult | null;
}

export interface ScheduleListFilters {
  search?: string;
  status?: string;
  page?: number;
  limit?: number;
  cursor?: string;
}

export interface SchedulePageInfo {
  page: number;
  limit: number;
  total: number | null;
  total_pages: number | null;
  has_more: boolean;
  has_prev: boolean;
  cursor: string | null;
  next_cursor: string | null;
}

function schedulePath(projectId: string): string {
  return `/api/v1/projects/${encodeURIComponent(projectId)}/schedule`;
}

function scheduleQuery<T extends object>(filters: T): string {
  const search = new URLSearchParams();
  Object.entries(filters).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== "") search.set(key, String(value));
  });
  return search.size ? `?${search}` : "";
}

async function writeSchedule<T>(path: string, method: ApiMethod, body?: unknown): Promise<T> {
  const response = await apiRequest<ApiEnvelope<T>>(path, { method, body });
  return response.data;
}

export function getScheduleOverview(projectId: string) {
  return apiGetEnvelope<ScheduleOverview>(`${schedulePath(projectId)}/overview`);
}

export function getScheduleStatistics(projectId: string) {
  return apiGetEnvelope<ScheduleStatistics>(`${schedulePath(projectId)}/statistics`);
}

export function listScheduleWarnings(projectId: string, planId?: string) {
  return apiGetEnvelope<ScheduleWarning[]>(
    `${schedulePath(projectId)}/warnings${scheduleQuery({ plan_id: planId })}`,
  );
}

export function listScheduleEvents(
  projectId: string,
  filters: { entity_id?: string; page?: number; limit?: number } = {},
) {
  return apiGetEnvelope<ScheduleEvent[]>(
    `${schedulePath(projectId)}/events${scheduleQuery(filters)}`,
  );
}

export function listSchedulePlans(projectId: string, filters: ScheduleListFilters = {}) {
  return apiGetEnvelope<SchedulePlan[]>(
    `${schedulePath(projectId)}/plans${scheduleQuery(filters)}`,
  );
}

export function createSchedulePlan(projectId: string, input: SchedulePlanInput) {
  return writeSchedule<SchedulePlan>(`${schedulePath(projectId)}/plans`, "POST", input);
}

export function getSchedulePlan(projectId: string, planId: string) {
  return apiGetEnvelope<SchedulePlan>(
    `${schedulePath(projectId)}/plans/${encodeURIComponent(planId)}`,
  );
}

export function updateSchedulePlan(
  projectId: string,
  planId: string,
  input: SchedulePlanPatch,
) {
  return writeSchedule<SchedulePlan>(
    `${schedulePath(projectId)}/plans/${encodeURIComponent(planId)}`,
    "PATCH",
    input,
  );
}

export function copySchedulePlan(
  projectId: string,
  planId: string,
  input: SchedulePlanCopyInput,
) {
  return writeSchedule<SchedulePlan>(
    `${schedulePath(projectId)}/plans/${encodeURIComponent(planId)}/copy`,
    "POST",
    input,
  );
}

export function schedulePlanAction(
  projectId: string,
  planId: string,
  action: "submit" | "review" | "publish" | "archive" | "revise",
  input: SchedulePlanActionInput = {},
) {
  return writeSchedule<SchedulePlan>(
    `${schedulePath(projectId)}/plans/${encodeURIComponent(planId)}/${action}`,
    "POST",
    input,
  );
}

export function listSchedulePlanVersions(projectId: string, planId: string) {
  return apiGetEnvelope<SchedulePlan[]>(
    `${schedulePath(projectId)}/plans/${encodeURIComponent(planId)}/versions`,
  );
}

export function listScheduleTasks(
  projectId: string,
  planId: string,
  filters: ScheduleListFilters = {},
) {
  return apiGetEnvelope<ScheduleTask[]>(
    `${schedulePath(projectId)}/plans/${encodeURIComponent(planId)}/tasks${scheduleQuery(filters)}`,
  );
}

export function createScheduleTask(projectId: string, planId: string, input: ScheduleTaskInput) {
  return writeSchedule<ScheduleTask>(
    `${schedulePath(projectId)}/plans/${encodeURIComponent(planId)}/tasks`,
    "POST",
    input,
  );
}

export function updateScheduleTask(
  projectId: string,
  planId: string,
  taskId: string,
  input: ScheduleTaskPatch,
) {
  return writeSchedule<ScheduleTask>(
    `${schedulePath(projectId)}/plans/${encodeURIComponent(planId)}/tasks/${encodeURIComponent(taskId)}`,
    "PATCH",
    input,
  );
}

export function deleteScheduleTask(
  projectId: string,
  planId: string,
  taskId: string,
  reason?: string,
) {
  return writeSchedule<{ deleted: boolean }>(
    `${schedulePath(projectId)}/plans/${encodeURIComponent(planId)}/tasks/${encodeURIComponent(taskId)}${scheduleQuery({ reason })}`,
    "DELETE",
  );
}

export function listScheduleRelations(projectId: string, planId: string) {
  return apiGetEnvelope<ScheduleDependency[]>(
    `${schedulePath(projectId)}/plans/${encodeURIComponent(planId)}/relations`,
  );
}

export function createScheduleRelation(
  projectId: string,
  planId: string,
  input: ScheduleDependencyInput,
) {
  return writeSchedule<ScheduleDependency>(
    `${schedulePath(projectId)}/plans/${encodeURIComponent(planId)}/relations`,
    "POST",
    input,
  );
}

export function updateScheduleRelation(
  projectId: string,
  planId: string,
  relationId: string,
  input: ScheduleDependencyPatch,
) {
  return writeSchedule<ScheduleDependency>(
    `${schedulePath(projectId)}/plans/${encodeURIComponent(planId)}/relations/${encodeURIComponent(relationId)}`,
    "PATCH",
    input,
  );
}

export function deleteScheduleRelation(
  projectId: string,
  planId: string,
  relationId: string,
  reason?: string,
) {
  return writeSchedule<{ deleted: boolean }>(
    `${schedulePath(projectId)}/plans/${encodeURIComponent(planId)}/relations/${encodeURIComponent(relationId)}${scheduleQuery({ reason })}`,
    "DELETE",
  );
}

export function listScheduleMilestones(
  projectId: string,
  planId: string,
  filters: ScheduleListFilters = {},
) {
  return apiGetEnvelope<ScheduleMilestone[]>(
    `${schedulePath(projectId)}/plans/${encodeURIComponent(planId)}/milestones${scheduleQuery(filters)}`,
  );
}

export function createScheduleMilestone(
  projectId: string,
  planId: string,
  input: ScheduleMilestoneInput,
) {
  return writeSchedule<ScheduleMilestone>(
    `${schedulePath(projectId)}/plans/${encodeURIComponent(planId)}/milestones`,
    "POST",
    input,
  );
}

export function updateScheduleMilestone(
  projectId: string,
  planId: string,
  milestoneId: string,
  input: ScheduleMilestonePatch,
) {
  return writeSchedule<ScheduleMilestone>(
    `${schedulePath(projectId)}/plans/${encodeURIComponent(planId)}/milestones/${encodeURIComponent(milestoneId)}`,
    "PATCH",
    input,
  );
}

export function completeScheduleMilestone(
  projectId: string,
  planId: string,
  milestoneId: string,
  input: ScheduleMilestoneCompleteInput,
) {
  return writeSchedule<ScheduleMilestone>(
    `${schedulePath(projectId)}/plans/${encodeURIComponent(planId)}/milestones/${encodeURIComponent(milestoneId)}/complete`,
    "POST",
    input,
  );
}

export function listScheduleBaselines(projectId: string, planId: string) {
  return apiGetEnvelope<ScheduleBaseline[]>(
    `${schedulePath(projectId)}/plans/${encodeURIComponent(planId)}/baselines`,
  );
}

export function createScheduleBaseline(
  projectId: string,
  planId: string,
  input: ScheduleBaselineInput,
) {
  return writeSchedule<ScheduleBaseline>(
    `${schedulePath(projectId)}/plans/${encodeURIComponent(planId)}/baselines`,
    "POST",
    input,
  );
}

export function compareScheduleBaselineCurrent(
  projectId: string,
  planId: string,
  baselineId: string,
) {
  return apiGetEnvelope<ScheduleVersionDiff>(
    `${schedulePath(projectId)}/plans/${encodeURIComponent(planId)}/baselines/compare${scheduleQuery({ baseline_id: baselineId })}`,
  );
}

export function compareScheduleBaselineVersions(
  projectId: string,
  planId: string,
  baselineId: string,
  otherBaselineId: string,
) {
  return apiGetEnvelope<ScheduleVersionDiff>(
    `${schedulePath(projectId)}/plans/${encodeURIComponent(planId)}/baselines/${encodeURIComponent(baselineId)}/compare${scheduleQuery({ other_baseline_id: otherBaselineId })}`,
  );
}

export function calculateScheduleCpm(projectId: string, planId: string) {
  return writeSchedule<ScheduleCpmResult>(
    `${schedulePath(projectId)}/plans/${encodeURIComponent(planId)}/cpm/calculate`,
    "POST",
  );
}

export function getScheduleCpm(projectId: string, planId: string) {
  return apiGetEnvelope<ScheduleCpmResult>(
    `${schedulePath(projectId)}/plans/${encodeURIComponent(planId)}/cpm`,
  );
}

export function getScheduleVariance(projectId: string, planId: string, asOf?: string) {
  return apiGetEnvelope<ScheduleVariance>(
    `${schedulePath(projectId)}/plans/${encodeURIComponent(planId)}/variance${scheduleQuery({ as_of: asOf })}`,
  );
}

export function getScheduleExecutionDeviation(
  projectId: string,
  planId: string,
  asOf?: string,
) {
  return apiGetEnvelope<ScheduleExecutionDeviation>(
    `${schedulePath(projectId)}/plans/${encodeURIComponent(planId)}/execution-deviation${scheduleQuery({ as_of: asOf })}`,
  );
}

export interface ScheduleExecutionEvidenceLog {
  log_id: string;
  log_no: string;
  log_date: string;
  weekday: string;
  title: string;
  overview: string;
  status: string;
  weather: string;
  construction_location: string;
  construction_team: string;
  recorder: string | null;
}

export interface ScheduleExecutionEvidenceBriefLog {
  id: string;
  log_no: string;
  log_date: string | null;
  construction_location: string;
  title: string;
  overview: string;
  status: string;
}

export interface ScheduleExecutionEvidenceBriefChange {
  id: string;
  code: string;
  title: string;
  change_type: string;
  status: string;
}

export interface ScheduleExecutionEvidenceBriefVisit {
  id: string;
  code: string;
  event_type: string;
  event_description: string;
  status: string;
}

export interface ScheduleExecutionEvidenceProgress {
  record_id: string;
  wbs_task_id: string;
  wbs_task_code: string;
  changed_at: string;
  before_percent: number;
  after_percent: number;
  before_status: string;
  after_status: string;
  before_actual_start: string | null;
  after_actual_start: string | null;
  before_actual_end: string | null;
  after_actual_end: string | null;
  note: string;
  site_log_ids: string[];
  site_logs: ScheduleExecutionEvidenceBriefLog[];
  change_record_ids: string[];
  change_records: ScheduleExecutionEvidenceBriefChange[];
  visit_record_ids: string[];
  visit_records: ScheduleExecutionEvidenceBriefVisit[];
}

export interface ScheduleExecutionEvidenceTestingParameter {
  parameter: string;
  result_value: string | null;
  unit: string;
  standard_desc: string;
  conclusion: string;
}

export interface ScheduleExecutionEvidenceTestingReport {
  report_id: string;
  report_no: string;
  sample_id: string;
  order_id: string;
  agency_name: string;
  report_date: string;
  test_item: string;
  parameters: ScheduleExecutionEvidenceTestingParameter[];
  conclusion: string;
  review_status: string;
  remark: string;
}

export interface ScheduleExecutionEvidenceTestingOrder {
  order_id: string;
  order_no: string;
  agency_name: string;
  order_date: string;
  submit_date: string | null;
  expected_report_date: string | null;
  status: string;
  sample_ids: string[];
  reports: ScheduleExecutionEvidenceTestingReport[];
}

export interface ScheduleExecutionEvidenceTestingSample {
  sample_id: string;
  sample_no: string;
  plan_id: string;
  sample_date: string;
  sample_name: string;
  specification: string;
  batch_no: string;
  sample_quantity: string | null;
  unit: string;
  status: string;
  site_log_id: string | null;
  orders: ScheduleExecutionEvidenceTestingOrder[];
  reports: ScheduleExecutionEvidenceTestingReport[];
}

export interface ScheduleExecutionEvidenceTestingPlan {
  plan_id: string;
  plan_no: string;
  test_category: string;
  test_item: string;
  material_name: string;
  component: string;
  location: string;
  planned_sample_date: string | null;
  planned_submit_date: string | null;
  status: string;
  samples: ScheduleExecutionEvidenceTestingSample[];
}

export interface ScheduleExecutionEvidenceMaterialSource {
  allocation_id: string;
  inbound_movement_id: string;
  receipt_id: string;
  allocated_quantity: string;
  status: string;
  order_id: string;
  order_code: string;
  order_line_id: string;
  procurement_receipt_id: string;
  traceable: boolean;
  untraceable_reason: string;
}

export interface ScheduleExecutionEvidenceMaterialMovement {
  movement_id: string;
  movement_document_id: string;
  movement_document_code: string;
  warehouse_id: string;
  warehouse_name: string;
  quantity: string;
  date: string;
  linked_quantity: string;
  allocation_status: string;
  traceable: boolean;
  untraceable_reason: string;
  sources: ScheduleExecutionEvidenceMaterialSource[];
}

export interface ScheduleExecutionEvidenceMaterialUsage {
  usage_record_id: string;
  material_id: string | null;
  material_code: string;
  material_name: string;
  specification: string;
  unit: string;
  usage_location: string;
  used_quantity: string | null;
  issued_quantity: string;
  difference_quantity: string | null;
  traceable: boolean;
  untraceable_reason: string;
  movements: ScheduleExecutionEvidenceMaterialMovement[];
}

export interface ScheduleExecutionEvidenceMaterialLog {
  site_log_id: string;
  log_no: string;
  log_date: string;
  status: string;
  title: string;
  construction_location: string;
  usages: ScheduleExecutionEvidenceMaterialUsage[];
}

export interface ScheduleExecutionEvidenceMaterialReversal {
  reversal_id: string;
  quantity: string;
  amount: string;
  reason: string;
  unit_price: string;
  tax_rate: string;
  created_at: string;
}

export interface ScheduleExecutionEvidenceMaterialAllocation {
  record_id: string;
  site_log_id: string;
  log_no: string;
  log_date: string;
  usage_record_id: string;
  movement_id: string;
  movement_document_id: string;
  movement_document_code: string;
  allocation_id: string;
  request_id: string;
  requested_quantity: string;
  material_id: string;
  material_code: string;
  material_name: string;
  specification: string;
  unit: string;
  wbs_task_id: string | null;
  wbs_task_code: string;
  wbs_task_name: string;
  inbound_movement_id: string;
  warehouse_id: string;
  warehouse_name: string;
  quantity: string;
  unit_price: string;
  tax_rate: string;
  amount: string;
  price_source: string;
  subject_id: string;
  subject_code: string;
  subject_name: string;
  order_id: string;
  order_code: string;
  order_line_id: string;
  procurement_receipt_id: string;
  receipt_id: string;
  note: string;
  created_at: string;
  reversed_quantity: string;
  remaining_quantity: string;
  reversed_amount: string;
  remaining_amount: string;
  reversals: ScheduleExecutionEvidenceMaterialReversal[];
}

export interface ScheduleExecutionEvidenceEquipmentProfile {
  equipment_id: string;
  code: string;
  name: string;
  category: string;
  model: string;
  specification: string;
  unit: string;
  status: string;
  location: string;
  ownership: string;
  owner_unit: string;
}

export interface ScheduleExecutionEvidenceEquipmentRecord {
  usage_record_id: string;
  site_log_id: string;
  log_no: string;
  log_date: string;
  log_title: string;
  equipment_id: string | null;
  equipment_name: string;
  equipment_no: string;
  usage_location: string;
  machine_shift: string | null;
  usage_hours: string | null;
  work_status: string;
  fault_status: string;
  remark: string;
  profile_status: "linked" | "unlinked" | "unavailable";
  profile_unavailable_reason: string;
  profile: ScheduleExecutionEvidenceEquipmentProfile | null;
}

export interface ScheduleExecutionEvidenceLaborCompany {
  company_id: string;
  code: string;
  name: string;
  credit_code: string;
  qualification_level: string;
  status: string;
}

export interface ScheduleExecutionEvidenceLaborTeam {
  team_id: string;
  code: string;
  name: string;
  company_id: string | null;
  leader: string;
  trade: string;
  work_area: string;
  status: string;
}

export interface ScheduleExecutionEvidenceLaborRecord {
  usage_record_id: string;
  site_log_id: string;
  log_no: string;
  log_date: string;
  log_title: string;
  company_id: string | null;
  labor_company: string;
  team_id: string | null;
  team: string;
  trade: string;
  attendance_count: number;
  working_count: number;
  absence_count: number;
  work_content: string;
  remark: string;
  company_profile_status: "linked" | "unlinked" | "unavailable";
  company_unavailable_reason: string;
  company_profile: ScheduleExecutionEvidenceLaborCompany | null;
  team_profile_status: "linked" | "unlinked" | "unavailable";
  team_unavailable_reason: string;
  team_profile: ScheduleExecutionEvidenceLaborTeam | null;
}

export interface ScheduleExecutionEvidenceSafetyInspection {
  inspection_id: string;
  inspection_code: string;
  title: string;
  inspection_type: string;
  area: string;
  location: string;
  inspector: string;
  inspected_at: string;
  content: string;
  item_count: number;
  unqualified_item_count: number;
  result: "qualified" | "unqualified";
  issue_count: number;
  site_log_id: string | null;
  hazard_id: string | null;
}

export interface ScheduleExecutionEvidenceSafetyRectification {
  rectification_id: string;
  rectification_code: string;
  responsible_unit: string;
  responsible_person: string;
  requirement: string;
  measures: string;
  deadline: string;
  status: string;
  completed_at: string | null;
  completion_description: string;
  completion_result: string;
  returned_count: number;
  return_reason: string;
}

export interface ScheduleExecutionEvidenceSafetyReview {
  review_id: string;
  review_code: string;
  rectification_id: string;
  reviewer: string;
  reviewed_at: string;
  result: "passed" | "failed";
  opinion: string;
}

export interface ScheduleExecutionEvidenceSafetyIssue {
  issue_id: string;
  issue_code: string;
  title: string;
  issue_type: string;
  description: string;
  severity: string;
  location: string;
  status: string;
  responsible_unit: string;
  responsible_person: string;
  rectification_deadline: string;
  discovered_at: string;
  inspection_id: string | null;
  inspection_code: string;
  hazard_id: string | null;
  closed_at: string | null;
  closed_by_review: boolean;
  rectifications: ScheduleExecutionEvidenceSafetyRectification[];
  reviews: ScheduleExecutionEvidenceSafetyReview[];
}

export interface ScheduleExecutionEvidenceSubcontractMeasurement {
  measurement_id: string;
  measurement_code: string;
  contract_id: string;
  contract_code: string;
  contract_name: string;
  party_id: string;
  party_name: string;
  item_id: string;
  item_code: string;
  item_name: string;
  unit: string;
  wbs_task_id: string;
  period: string;
  declared_date: string;
  declared_quantity: string;
  reviewed_quantity: string;
  confirmed_quantity: string;
  confirmed_amount: string;
  status: string;
  is_confirmed: boolean;
  correction_of: string | null;
  correction_of_code: string;
  is_correction: boolean;
  created_at: string;
}

export interface ScheduleExecutionEvidence {
  project_id: string;
  plan_id: string;
  plan_code: string;
  plan_name: string;
  plan_status: string;
  task_id: string;
  task_code: string;
  task_name: string;
  task_status: string;
  wbs_task_id: string;
  wbs_task_code: string;
  wbs_task_name: string;
  log_count: number;
  has_logs: boolean;
  logs: ScheduleExecutionEvidenceLog[];
  progress_record_count: number;
  progress_records: ScheduleExecutionEvidenceProgress[];
  progress_traceability: string;
  testing_plan_count: number;
  testing_sample_count: number;
  testing_order_count: number;
  testing_report_count: number;
  testing_plans: ScheduleExecutionEvidenceTestingPlan[];
  testing_traceability: string;
  material_site_log_count: number;
  material_usage_count: number;
  material_movement_count: number;
  material_allocation_count: number;
  material_reversal_count: number;
  material_registered_usage_quantity: string;
  material_issued_quantity: string;
  material_verified_source_quantity: string;
  material_allocated_quantity: string;
  material_reversed_quantity: string;
  material_remaining_effective_quantity: string;
  material_untraceable_quantity: string;
  material_unverifiable_amount_quantity: string;
  material_logs: ScheduleExecutionEvidenceMaterialLog[];
  material_allocations: ScheduleExecutionEvidenceMaterialAllocation[];
  material_traceability: string;
  equipment_log_count: number;
  equipment_record_count: number;
  equipment_count: number;
  equipment_linked_profile_count: number;
  equipment_unlinked_profile_count: number;
  equipment_unavailable_profile_count: number;
  equipment_total_machine_shift: string;
  equipment_total_usage_hours: string;
  equipment_records: ScheduleExecutionEvidenceEquipmentRecord[];
  equipment_traceability: string;
  labor_log_count: number;
  labor_record_count: number;
  labor_company_count: number;
  labor_team_count: number;
  labor_trade_count: number;
  labor_total_attendance_count: number;
  labor_total_working_count: number;
  labor_total_absence_count: number;
  labor_linked_company_count: number;
  labor_unlinked_company_count: number;
  labor_unavailable_company_count: number;
  labor_linked_team_count: number;
  labor_unlinked_team_count: number;
  labor_unavailable_team_count: number;
  labor_records: ScheduleExecutionEvidenceLaborRecord[];
  labor_traceability: string;
  safety_inspection_count: number;
  safety_unqualified_inspection_count: number;
  safety_issue_count: number;
  safety_closed_issue_count: number;
  safety_open_issue_count: number;
  safety_rectification_count: number;
  safety_submitted_rectification_count: number;
  safety_passed_rectification_count: number;
  safety_review_count: number;
  safety_passed_review_count: number;
  safety_inspections: ScheduleExecutionEvidenceSafetyInspection[];
  safety_issues: ScheduleExecutionEvidenceSafetyIssue[];
  safety_traceability: string;
  subcontract_measurement_count: number;
  subcontract_confirmed_measurement_count: number;
  subcontract_pending_measurement_count: number;
  subcontract_returned_measurement_count: number;
  subcontract_rejected_measurement_count: number;
  subcontract_voided_measurement_count: number;
  subcontract_correction_count: number;
  subcontract_measurements: ScheduleExecutionEvidenceSubcontractMeasurement[];
  subcontract_traceability: string;
  traceability: string;
  detail_rule: string;
}

export function getScheduleTaskExecutionEvidence(
  projectId: string,
  planId: string,
  taskId: string,
) {
  return apiGetEnvelope<ScheduleExecutionEvidence>(
    `${schedulePath(projectId)}/plans/${encodeURIComponent(planId)}/tasks/${encodeURIComponent(taskId)}/execution-evidence`,
  );
}

export function getSchedulePlanWarnings(projectId: string, planId: string) {  return apiGetEnvelope<ScheduleWarning[]>(
    `${schedulePath(projectId)}/plans/${encodeURIComponent(planId)}/warnings`,
  );
}

export function listScheduleChanges(projectId: string, planId: string) {
  return apiGetEnvelope<ScheduleChange[]>(
    `${schedulePath(projectId)}/plans/${encodeURIComponent(planId)}/changes`,
  );
}

export function createScheduleChange(projectId: string, planId: string, input: ScheduleChangeInput) {
  return writeSchedule<ScheduleChange>(
    `${schedulePath(projectId)}/plans/${encodeURIComponent(planId)}/changes`,
    "POST",
    input,
  );
}

export function reviewScheduleChange(
  projectId: string,
  planId: string,
  changeId: string,
  input: ScheduleChangeReviewInput,
) {
  return writeSchedule<ScheduleChange>(
    `${schedulePath(projectId)}/plans/${encodeURIComponent(planId)}/changes/${encodeURIComponent(changeId)}/review`,
    "POST",
    input,
  );
}

export function executeScheduleChange(
  projectId: string,
  planId: string,
  changeId: string,
  input: ScheduleOperation = {},
) {
  return writeSchedule<ScheduleChange>(
    `${schedulePath(projectId)}/plans/${encodeURIComponent(planId)}/changes/${encodeURIComponent(changeId)}/execute`,
    "POST",
    input,
  );
}

export function getScheduleChangeImpact(
  projectId: string,
  planId: string,
  changeId: string,
) {
  return apiGetEnvelope<ScheduleChangeImpact>(
    `${schedulePath(projectId)}/plans/${encodeURIComponent(planId)}/changes/${encodeURIComponent(changeId)}/impact`,
  );
}

// ---------- 分包合同与履约管理 ----------
export type SubcontractOperationInput = {
  operator?: string | null;
  note?: string | null;
  reason?: string | null;
  idempotency_key?: string | null;
};

export type SubcontractStatusEvent = {
  id: string;
  action: string;
  from_status: string | null;
  to_status: string;
  operator: string;
  note: string;
  created_at: string;
};

export type SubcontractAttachment = {
  name: string;
  description: string;
  url: string;
};

export type SubcontractParty = {
  id: string;
  project_id: string;
  code: string;
  name: string;
  credit_code: string;
  legal_representative: string | null;
  party_type: string;
  contact: string;
  phone: string;
  address: string;
  status: string;
  note: string;
  status_events: SubcontractStatusEvent[];
  idempotency_key: string | null;
  created_at: string;
  updated_at: string;
};

export type SubcontractCertificate = {
  id: string;
  project_id: string;
  party_id: string;
  party_name: string;
  code: string;
  name: string;
  certificate_no: string;
  level: string;
  valid_from: string | null;
  valid_to: string | null;
  attachments: SubcontractAttachment[];
  verify_status: string;
  note: string;
  verify_events: SubcontractStatusEvent[];
  idempotency_key: string | null;
  created_at: string;
  updated_at: string;
};

export type SubcontractPaymentTerm = {
  name: string;
  kind: string;
  ratio: string | null;
  amount: string | null;
  condition: string;
  due_date: string | null;
};

export type SubcontractContractTotals = {
  amount_ex_tax: string;
  tax_amount: string;
  amount_incl_tax: string;
  approved_change_amount: string;
  effective_amount_ex_tax: string;
  effective_tax_amount: string;
  effective_amount_incl_tax: string;
  confirmed_measurement_amount: string;
  approved_payment_amount: string;
  paid_amount: string;
  unpaid_amount: string;
  remaining_payable: string;
  retention_amount: string;
  advance_amount: string;
  payment_usage_ratio: string;
  amount_usage_ratio: string;
};

export type SubcontractContract = {
  id: string;
  project_id: string;
  party_id: string;
  party_name: string;
  contract_type: string;
  code: string;
  name: string;
  scope: string;
  work_area: string;
  signed_date: string | null;
  pricing_method: string;
  status: string;
  tax_rate: string;
  amount_ex_tax: string;
  tax_amount: string;
  amount_incl_tax: string;
  planned_start: string | null;
  planned_end: string | null;
  quality_requirement: string;
  safety_requirement: string;
  duration_requirement: string;
  breach_summary: string;
  retention_ratio: string;
  performance_bond_amount: string;
  advance_amount: string;
  deduction_rule: string;
  payment_terms: SubcontractPaymentTerm[];
  attachments: SubcontractAttachment[];
  note: string;
  status_events: SubcontractStatusEvent[];
  idempotency_key: string | null;
  created_at: string;
  updated_at: string;
  archived_at: string | null;
};

export type SubcontractItem = {
  id: string;
  project_id: string;
  contract_id: string;
  code: string;
  name: string;
  unit: string;
  quantity: string;
  unit_price: string;
  amount: string;
  location: string;
  work_area: string;
  scope_description: string;
  note: string;
  approved_quantity_adjustment: string;
  effective_quantity: string;
  confirmed_quantity: string;
  confirmed_amount: string;
  remaining_quantity: string;
  over_contract: boolean;
  idempotency_key: string | null;
  created_at: string;
  updated_at: string;
};

export type SubcontractItemAdjustment = {
  item_id: string;
  quantity_delta: string;
};

export type SubcontractChange = {
  id: string;
  project_id: string;
  contract_id: string;
  code: string;
  kind: string;
  reason: string;
  scope_change: string;
  amount_delta: string;
  duration_delta_days: number;
  item_adjustments: SubcontractItemAdjustment[];
  attachments: SubcontractAttachment[];
  note: string;
  status: string;
  amount_before_ex_tax: string;
  amount_after_ex_tax: string;
  approval_history: SubcontractStatusEvent[];
  idempotency_key: string | null;
  created_at: string;
  updated_at: string;
};

export type SubcontractEntry = {
  id: string;
  project_id: string;
  party_id: string;
  party_name: string;
  contract_id: string | null;
  code: string;
  planned_date: string | null;
  actual_date: string | null;
  work_area: string;
  scope: string;
  site_manager: string;
  status: string;
  note: string;
  status_events: SubcontractStatusEvent[];
  idempotency_key: string | null;
  created_at: string;
  updated_at: string;
};

export type SubcontractExit = {
  id: string;
  project_id: string;
  party_id: string;
  party_name: string;
  entry_id: string | null;
  code: string;
  planned_date: string | null;
  actual_date: string | null;
  reason: string;
  status: string;
  status_events: SubcontractStatusEvent[];
  idempotency_key: string | null;
  created_at: string;
  updated_at: string;
};

export type SubcontractMeasurement = {
  id: string;
  project_id: string;
  contract_id: string;
  item_id: string;
  item_code: string;
  item_name: string;
  unit: string;
  unit_price: string;
  code: string;
  period: string;
  declared_date: string;
  reporter: string;
  location: string;
  declared_quantity: string;
  reviewed_quantity: string;
  confirmed_quantity: string;
  confirmed_amount: string;
  over_contract: boolean;
  over_contract_exception: boolean;
  exception_reason: string;
  attachments: SubcontractAttachment[];
  note: string;
  review_comment: string;
  reviewer: string;
  reviewed_at: string | null;
  status: string;
  correction_of: string | null;
  status_events: SubcontractStatusEvent[];
  idempotency_key: string | null;
  created_at: string;
  updated_at: string;
};

export type SubcontractPayment = {
  id: string;
  project_id: string;
  contract_id: string;
  code: string;
  term_name: string;
  amount: string;
  apply_date: string;
  applicant: string;
  measurement_ids: string[];
  retention_deduction: string;
  bond_deduction: string;
  advance_deduction: string;
  other_deduction: string;
  net_amount: string;
  status: string;
  review_comment: string;
  reviewer: string;
  reviewed_at: string | null;
  paid_at: string | null;
  payment_reference: string;
  note: string;
  over_limit_exception: boolean;
  exception_reason: string;
  status_events: SubcontractStatusEvent[];
  idempotency_key: string | null;
  created_at: string;
  updated_at: string;
};

export type SubcontractPaymentEvidenceMeasurement = {
  measurement_id: string;
  measurement_code: string;
  contract_id: string;
  item_id: string;
  item_code: string;
  item_name: string;
  unit: string;
  wbs_task_id: string | null;
  period: string;
  declared_date: string | null;
  declared_quantity: string;
  reviewed_quantity: string;
  confirmed_quantity: string;
  confirmed_amount: string;
  status: string;
  is_confirmed_basis: boolean;
  correction_of: string | null;
  correction_of_code: string;
  is_correction: boolean;
  resolved: boolean;
  note: string;
};

export type SubcontractPaymentEvidence = {
  payment_id: string;
  payment_code: string;
  project_id: string;
  contract_id: string;
  contract_code: string;
  contract_name: string;
  party_name: string;
  term_name: string;
  amount: string;
  net_amount: string;
  status: string;
  apply_date: string;
  measurement_count: number;
  confirmed_basis_count: number;
  unresolved_count: number;
  correction_count: number;
  has_confirmed_basis: boolean;
  source_linked: boolean;
  measurements: SubcontractPaymentEvidenceMeasurement[];
  traceability: string;
};

export type SubcontractRelation = {
  id: string;
  project_id: string;
  contract_id: string;
  code: string;
  wbs_task_id: string | null;
  wbs_task_code: string;
  wbs_task_name: string;
  schedule_plan_id: string | null;
  schedule_task_id: string | null;
  schedule_task_code: string;
  schedule_task_name: string;
  schedule_planned_percent: number;
  schedule_actual_percent: number;
  planned_percent: number;
  actual_percent: number;
  description: string;
  site_log_id: string | null;
  site_log_no: string | null;
  site_log_date: string | null;
  site_log_location: string | null;
  note: string;
  idempotency_key: string | null;
  created_at: string;
  updated_at: string;
};

export type SubcontractIssueLink = {
  id: string;
  project_id: string;
  contract_id: string;
  code: string;
  issue_kind: string;
  issue_id: string;
  issue_code: string;
  issue_title: string;
  issue_status: string;
  issue_severity: string;
  issue_location: string;
  description: string;
  note: string;
  idempotency_key: string | null;
  created_at: string;
};

export type SubcontractLaborLink = {
  id: string;
  project_id: string;
  contract_id: string;
  code: string;
  labor_team_id: string | null;
  labor_team_name: string;
  labor_person_id: string | null;
  labor_person_name: string;
  description: string;
  note: string;
  idempotency_key: string | null;
  created_at: string;
};

export type SubcontractEvaluation = {
  id: string;
  project_id: string;
  contract_id: string;
  party_id: string;
  party_name: string;
  code: string;
  period: string;
  quality_score: number;
  safety_score: number;
  schedule_score: number;
  management_score: number;
  overall_score: number;
  comment: string;
  evaluator: string;
  status: string;
  status_events: SubcontractStatusEvent[];
  idempotency_key: string | null;
  created_at: string;
  updated_at: string;
};

export type SubcontractWarning = {
  id: string;
  type: string;
  level: string;
  message: string;
  party_id: string | null;
  party_code: string;
  contract_id: string | null;
  contract_code: string;
  source_type: string;
  source_id: string;
  source_code: string;
  detail: string;
};

export type SubcontractOverview = {
  party_count: number;
  active_party_count: number;
  contract_count: number;
  active_contract_count: number;
  item_count: number;
  measurement_count: number;
  evaluation_count: number;
  on_site_party_count: number;
  entry_count: number;
  exited_party_count: number;
  pending_measurement_count: number;
  pending_payment_count: number;
  warning_count: number;
  certificate_expiring_count: number;
  quality_issue_count: number;
  safety_issue_count: number;
  contract_original_amount: string;
  approved_change_amount: string;
  effective_amount: string;
  confirmed_measurement_amount: string;
  approved_payment_amount: string;
  paid_amount: string;
  unpaid_amount: string;
  payable_amount: string;
  confirmed_quantity_total: string;
};

export type SubcontractContractPerformance = {
  contract_id: string;
  contract_code: string;
  party_name: string;
  effective_amount: string;
  confirmed_measurement_amount: string;
  approved_payment_amount: string;
  paid_amount: string;
  quantity_completion_ratio: string;
  amount_execution_ratio: string;
  performance_ratio: string;
  quality_issue_count: number;
  safety_issue_count: number;
  latest_evaluation_score: number;
  warning_count: number;
};

export type SubcontractPartyPerformance = {
  party_id: string;
  party_code: string;
  party_name: string;
  contract_count: number;
  effective_amount: string;
  confirmed_measurement_amount: string;
  paid_amount: string;
  average_evaluation_score: string;
  evaluation_count: number;
  warning_count: number;
  current_status: string;
};

export type SubcontractStatistics = {
  month: string | null;
  contract_summary: Record<string, number | string>;
  measurement_summary: Record<string, number | string>;
  payment_summary: Record<string, number | string>;
  evaluation_summary: Record<string, number | string>;
  party_performance: SubcontractPartyPerformance[];
  contract_performance: SubcontractContractPerformance[];
};

export type SubcontractArchive = {
  party: SubcontractParty;
  contracts: SubcontractContract[];
  certificates: SubcontractCertificate[];
  measurements: SubcontractMeasurement[];
  payments: SubcontractPayment[];
  evaluations: SubcontractEvaluation[];
  events: SubcontractStatusEvent[];
  performance: SubcontractPartyPerformance;
};

export type SubcontractFilters = {
  status?: string;
  keyword?: string;
  party_id?: string;
  contract_id?: string;
  item_id?: string;
  period?: string;
  month?: string;
  issue_kind?: string;
  limit?: number;
  page?: number;
  cursor?: string;
};

export type SubcontractPartyInput = {
  name: string;
  credit_code?: string | null;
  legal_representative?: string | null;
  party_type?: string | null;
  contact?: string | null;
  phone?: string | null;
  address?: string | null;
  note?: string | null;
  idempotency_key?: string | null;
};

export type SubcontractCertificateInput = {
  party_id: string;
  name: string;
  certificate_no: string;
  level?: string | null;
  valid_from?: string | null;
  valid_to?: string | null;
  attachments?: SubcontractAttachment[];
  note?: string | null;
  idempotency_key?: string | null;
};

export type SubcontractContractInput = {
  party_id: string;
  name: string;
  contract_type?: string | null;
  scope?: string | null;
  work_area?: string | null;
  signed_date?: string | null;
  pricing_method?: string | null;
  amount_ex_tax: string;
  tax_rate?: string | null;
  planned_start?: string | null;
  planned_end?: string | null;
  quality_requirement?: string | null;
  safety_requirement?: string | null;
  duration_requirement?: string | null;
  breach_summary?: string | null;
  retention_ratio?: string | null;
  performance_bond_amount?: string | null;
  advance_amount?: string | null;
  deduction_rule?: string | null;
  payment_terms?: SubcontractPaymentTerm[];
  attachments?: SubcontractAttachment[];
  note?: string | null;
  operator?: string | null;
  idempotency_key?: string | null;
};

export type SubcontractItemInput = {
  code?: string | null;
  name: string;
  unit: string;
  quantity: string;
  unit_price: string;
  location?: string | null;
  work_area?: string | null;
  scope_description?: string | null;
  note?: string | null;
  idempotency_key?: string | null;
};

export type SubcontractChangeInput = {
  kind: string;
  reason: string;
  scope_change?: string | null;
  amount_delta: string;
  duration_delta_days?: number | null;
  item_adjustments?: SubcontractItemAdjustment[];
  attachments?: SubcontractAttachment[];
  note?: string | null;
  operator?: string | null;
  idempotency_key?: string | null;
};

export type SubcontractEntryInput = {
  party_id: string;
  contract_id: string | null;
  planned_date?: string | null;
  work_area?: string | null;
  scope?: string | null;
  site_manager?: string | null;
  note?: string | null;
  operator?: string | null;
  idempotency_key?: string | null;
};

export type SubcontractExitInput = {
  party_id: string;
  entry_id: string | null;
  planned_date?: string | null;
  reason: string;
  operator?: string | null;
  idempotency_key?: string | null;
};

export type SubcontractMeasurementInput = {
  contract_id: string;
  item_id: string;
  period: string;
  declared_date?: string | null;
  declared_quantity: string;
  location?: string | null;
  reporter?: string | null;
  attachments?: SubcontractAttachment[];
  note?: string | null;
  over_contract_exception?: boolean;
  exception_reason?: string | null;
  operator?: string | null;
  idempotency_key?: string | null;
};

export type SubcontractPaymentInput = {
  contract_id: string;
  term_name?: string | null;
  amount: string;
  apply_date?: string | null;
  applicant?: string | null;
  measurement_ids?: string[];
  retention_deduction?: string | null;
  bond_deduction?: string | null;
  advance_deduction?: string | null;
  other_deduction?: string | null;
  note?: string | null;
  over_limit_exception?: boolean;
  exception_reason?: string | null;
  operator?: string | null;
  idempotency_key?: string | null;
};

export type SubcontractEvaluationInput = {
  contract_id: string;
  period: string;
  quality_score: number;
  schedule_score: number;
  safety_score: number;
  management_score: number;
  comment?: string | null;
  evaluator?: string | null;
  operator?: string | null;
  idempotency_key?: string | null;
};

function subcontractPath(projectId: string): string {
  return `/api/v1/projects/${encodeURIComponent(projectId)}/subcontracts`;
}

function subcontractQuery(filters: SubcontractFilters): string {
  const search = new URLSearchParams();
  Object.entries(filters).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== "") search.set(key, String(value));
  });
  return search.size ? `?${search}` : "";
}

async function writeSubcontract<T>(path: string, method: ApiMethod, body?: unknown): Promise<T> {
  const response = await apiRequest<ApiEnvelope<T>>(path, { method, body });
  return response.data;
}

export function getSubcontractOverview(projectId: string) {
  return apiGetEnvelope<SubcontractOverview>(`${subcontractPath(projectId)}/overview`);
}

export function getSubcontractStatistics(projectId: string, month?: string) {
  return apiGetEnvelope<SubcontractStatistics>(
    `${subcontractPath(projectId)}/statistics${subcontractQuery({ month })}`,
  );
}

export function listSubcontractWarnings(projectId: string) {
  return apiGetEnvelope<SubcontractWarning[]>(`${subcontractPath(projectId)}/warnings`);
}

export function listSubcontractEvents(projectId: string, contractId?: string) {
  return apiGetEnvelope<SubcontractStatusEvent[]>(
    `${subcontractPath(projectId)}/events${subcontractQuery({ contract_id: contractId })}`,
  );
}

export function getSubcontractArchive(projectId: string, partyId: string) {
  return apiGetEnvelope<SubcontractArchive>(
    `${subcontractPath(projectId)}/archive/${encodeURIComponent(partyId)}`,
  );
}

export function listSubcontractParties(projectId: string, filters: SubcontractFilters = {}) {
  return apiGetEnvelope<SubcontractParty[]>(
    `${subcontractPath(projectId)}/parties${subcontractQuery(filters)}`,
  );
}

export function getSubcontractParty(projectId: string, partyId: string) {
  return apiGetEnvelope<SubcontractParty>(
    `${subcontractPath(projectId)}/parties/${encodeURIComponent(partyId)}`,
  );
}

export function createSubcontractParty(projectId: string, input: SubcontractPartyInput) {
  return writeSubcontract<SubcontractParty>(
    `${subcontractPath(projectId)}/parties`,
    "POST",
    input,
  );
}

export function updateSubcontractParty(
  projectId: string,
  partyId: string,
  input: Partial<SubcontractPartyInput>,
) {
  return writeSubcontract<SubcontractParty>(
    `${subcontractPath(projectId)}/parties/${encodeURIComponent(partyId)}`,
    "PATCH",
    input,
  );
}

export function disableSubcontractParty(
  projectId: string,
  partyId: string,
  input: SubcontractOperationInput = {},
) {
  return writeSubcontract<SubcontractParty>(
    `${subcontractPath(projectId)}/parties/${encodeURIComponent(partyId)}/disable`,
    "POST",
    input,
  );
}

export function listSubcontractCertificates(projectId: string, filters: SubcontractFilters = {}) {
  return apiGetEnvelope<SubcontractCertificate[]>(
    `${subcontractPath(projectId)}/certificates${subcontractQuery(filters)}`,
  );
}

export function createSubcontractCertificate(
  projectId: string,
  input: SubcontractCertificateInput,
) {
  return writeSubcontract<SubcontractCertificate>(
    `${subcontractPath(projectId)}/certificates`,
    "POST",
    input,
  );
}

export function updateSubcontractCertificate(
  projectId: string,
  certificateId: string,
  input: Partial<SubcontractCertificateInput>,
) {
  return writeSubcontract<SubcontractCertificate>(
    `${subcontractPath(projectId)}/certificates/${encodeURIComponent(certificateId)}`,
    "PATCH",
    input,
  );
}

export function verifySubcontractCertificate(
  projectId: string,
  certificateId: string,
  input: { verify_status: string; operator?: string; note?: string; idempotency_key?: string },
) {
  return writeSubcontract<SubcontractCertificate>(
    `${subcontractPath(projectId)}/certificates/${encodeURIComponent(certificateId)}/verify`,
    "POST",
    input,
  );
}

export function listSubcontractContracts(projectId: string, filters: SubcontractFilters = {}) {
  return apiGetEnvelope<SubcontractContract[]>(
    `${subcontractPath(projectId)}/contracts${subcontractQuery(filters)}`,
  );
}

export function getSubcontractContract(projectId: string, contractId: string) {
  return apiGetEnvelope<SubcontractContract>(
    `${subcontractPath(projectId)}/contracts/${encodeURIComponent(contractId)}`,
  );
}

export function createSubcontractContract(projectId: string, input: SubcontractContractInput) {
  return writeSubcontract<SubcontractContract>(
    `${subcontractPath(projectId)}/contracts`,
    "POST",
    input,
  );
}

export function updateSubcontractContract(
  projectId: string,
  contractId: string,
  input: Partial<SubcontractContractInput>,
) {
  return writeSubcontract<SubcontractContract>(
    `${subcontractPath(projectId)}/contracts/${encodeURIComponent(contractId)}`,
    "PATCH",
    input,
  );
}

export function activateSubcontractContract(
  projectId: string,
  contractId: string,
  input: SubcontractOperationInput = {},
) {
  return writeSubcontract<SubcontractContract>(
    `${subcontractPath(projectId)}/contracts/${encodeURIComponent(contractId)}/activate`,
    "POST",
    input,
  );
}

export function archiveSubcontractContract(
  projectId: string,
  contractId: string,
  input: SubcontractOperationInput = {},
) {
  return writeSubcontract<SubcontractContract>(
    `${subcontractPath(projectId)}/contracts/${encodeURIComponent(contractId)}/archive`,
    "POST",
    input,
  );
}

export function getSubcontractContractTotals(projectId: string, contractId: string) {
  return apiGetEnvelope<SubcontractContractTotals>(
    `${subcontractPath(projectId)}/contracts/${encodeURIComponent(contractId)}/totals`,
  );
}

export function listSubcontractItems(
  projectId: string,
  contractId: string,
  filters: SubcontractFilters = {},
) {
  return apiGetEnvelope<SubcontractItem[]>(
    `${subcontractPath(projectId)}/contracts/${encodeURIComponent(contractId)}/items${subcontractQuery(filters)}`,
  );
}

export function createSubcontractItem(
  projectId: string,
  contractId: string,
  input: SubcontractItemInput,
) {
  return writeSubcontract<SubcontractItem>(
    `${subcontractPath(projectId)}/contracts/${encodeURIComponent(contractId)}/items`,
    "POST",
    input,
  );
}

export function updateSubcontractItem(
  projectId: string,
  contractId: string,
  itemId: string,
  input: Partial<SubcontractItemInput>,
) {
  return writeSubcontract<SubcontractItem>(
    `${subcontractPath(projectId)}/contracts/${encodeURIComponent(contractId)}/items/${encodeURIComponent(itemId)}`,
    "PATCH",
    input,
  );
}

export function deleteSubcontractItem(projectId: string, contractId: string, itemId: string) {
  return writeSubcontract<{ deleted: boolean }>(
    `${subcontractPath(projectId)}/contracts/${encodeURIComponent(contractId)}/items/${encodeURIComponent(itemId)}`,
    "DELETE",
  );
}

export function listSubcontractChanges(projectId: string, filters: SubcontractFilters = {}) {
  return apiGetEnvelope<SubcontractChange[]>(
    `${subcontractPath(projectId)}/changes${subcontractQuery(filters)}`,
  );
}

export function createSubcontractChange(
  projectId: string,
  contractId: string,
  input: SubcontractChangeInput,
) {
  return writeSubcontract<SubcontractChange>(
    `${subcontractPath(projectId)}/contracts/${encodeURIComponent(contractId)}/changes`,
    "POST",
    input,
  );
}

export function reviewSubcontractChange(
  projectId: string,
  changeId: string,
  input: { action: string; comment?: string; operator?: string; idempotency_key?: string },
) {
  return writeSubcontract<SubcontractChange>(
    `${subcontractPath(projectId)}/changes/${encodeURIComponent(changeId)}/review`,
    "POST",
    input,
  );
}

export function listSubcontractEntries(projectId: string, filters: SubcontractFilters = {}) {
  return apiGetEnvelope<SubcontractEntry[]>(
    `${subcontractPath(projectId)}/entries${subcontractQuery(filters)}`,
  );
}

export function createSubcontractEntry(projectId: string, input: SubcontractEntryInput) {
  return writeSubcontract<SubcontractEntry>(`${subcontractPath(projectId)}/entries`, "POST", input);
}

export function actionSubcontractEntry(
  projectId: string,
  entryId: string,
  input: { action: string; actual_date?: string; note?: string; operator?: string },
) {
  return writeSubcontract<SubcontractEntry>(
    `${subcontractPath(projectId)}/entries/${encodeURIComponent(entryId)}/actions`,
    "POST",
    input,
  );
}

export function listSubcontractExits(projectId: string, filters: SubcontractFilters = {}) {
  return apiGetEnvelope<SubcontractExit[]>(
    `${subcontractPath(projectId)}/exits${subcontractQuery(filters)}`,
  );
}

export function createSubcontractExit(projectId: string, input: SubcontractExitInput) {
  return writeSubcontract<SubcontractExit>(`${subcontractPath(projectId)}/exits`, "POST", input);
}

export function actionSubcontractExit(
  projectId: string,
  exitId: string,
  input: { action: string; actual_date?: string; note?: string; operator?: string },
) {
  return writeSubcontract<SubcontractExit>(
    `${subcontractPath(projectId)}/exits/${encodeURIComponent(exitId)}/actions`,
    "POST",
    input,
  );
}

export function listSubcontractMeasurements(projectId: string, filters: SubcontractFilters = {}) {
  return apiGetEnvelope<SubcontractMeasurement[]>(
    `${subcontractPath(projectId)}/measurements${subcontractQuery(filters)}`,
  );
}

export function createSubcontractMeasurement(
  projectId: string,
  input: SubcontractMeasurementInput,
) {
  return writeSubcontract<SubcontractMeasurement>(
    `${subcontractPath(projectId)}/measurements`,
    "POST",
    input,
  );
}

export function reviewSubcontractMeasurement(
  projectId: string,
  measurementId: string,
  input: {
    action: string;
    reviewed_quantity?: string;
    operator?: string;
    comment?: string;
    idempotency_key?: string;
  },
) {
  return writeSubcontract<SubcontractMeasurement>(
    `${subcontractPath(projectId)}/measurements/${encodeURIComponent(measurementId)}/review`,
    "POST",
    input,
  );
}

export function correctSubcontractMeasurement(
  projectId: string,
  measurementId: string,
  input: { correction_quantity: string; reason: string; operator?: string; idempotency_key?: string },
) {
  return writeSubcontract<SubcontractMeasurement>(
    `${subcontractPath(projectId)}/measurements/${encodeURIComponent(measurementId)}/correction`,
    "POST",
    input,
  );
}

export function listSubcontractPayments(projectId: string, filters: SubcontractFilters = {}) {
  return apiGetEnvelope<SubcontractPayment[]>(
    `${subcontractPath(projectId)}/payments${subcontractQuery(filters)}`,
  );
}

export function createSubcontractPayment(projectId: string, input: SubcontractPaymentInput) {
  return writeSubcontract<SubcontractPayment>(`${subcontractPath(projectId)}/payments`, "POST", input);
}

export function reviewSubcontractPayment(
  projectId: string,
  paymentId: string,
  input: { action: string; comment?: string; reference?: string; operator?: string; idempotency_key?: string },
) {
  return writeSubcontract<SubcontractPayment>(
    `${subcontractPath(projectId)}/payments/${encodeURIComponent(paymentId)}/review`,
    "POST",
    input,
  );
}

export function getSubcontractPaymentEvidence(projectId: string, paymentId: string) {
  return apiGetEnvelope<SubcontractPaymentEvidence>(
    `${subcontractPath(projectId)}/payments/${encodeURIComponent(paymentId)}/evidence`,
  );
}

export type SubcontractCostConversionStatus =
  | "convertible"
  | "already_converted"
  | "source_changed"
  | "not_convertible";

export type SubcontractCostPreviewRow = {
  payment_id: string;
  payment_code: string;
  contract_id: string;
  contract_code: string;
  contract_name: string;
  party_name: string;
  term_name: string;
  payment_amount: string;
  retention_deduction: string;
  bond_deduction: string;
  advance_deduction: string;
  other_deduction: string;
  deduction_total: string;
  net_amount: string;
  payment_status: string;
  payment_status_label: string;
  paid_at: string | null;
  spent_on: string | null;
  status: SubcontractCostConversionStatus;
  status_label: string;
  convertible: boolean;
  converted: boolean;
  source_changed: boolean;
  reason: string;
  expected_expense_amount: string;
  conversion_id: string | null;
  expense_id: string | null;
  expense_code: string | null;
  expense_status: string | null;
  subject_id: string | null;
  subject_code: string | null;
  subject_name: string | null;
  converted_at: string | null;
};

export type SubcontractCostConversionSummary = {
  rows: SubcontractCostPreviewRow[];
  convertible_count: number;
  converted_count: number;
  source_changed_count: number;
  not_convertible_count: number;
  convertible_amount: string;
  subcontract_subject_id: string | null;
  subcontract_subject_code: string | null;
  subcontract_subject_name: string | null;
  subcontract_subject_missing_reason: string;
  amount_rule: string;
  date_rule: string;
  boundary: string;
};

export type SubcontractCostConversionRecord = {
  id: string;
  project_id: string;
  request_id: string;
  payment_id: string;
  payment_code: string;
  payment_status: string;
  contract_id: string;
  contract_code: string;
  contract_name: string;
  party_id: string;
  party_name: string;
  term_name: string;
  amount: string;
  retention_deduction: string;
  bond_deduction: string;
  advance_deduction: string;
  other_deduction: string;
  net_amount: string;
  paid_at: string;
  payment_reference: string;
  measurement_ids: string[];
  spent_on: string;
  expense_id: string;
  expense_code: string;
  expense_status: string;
  subject_id: string;
  subject_code: string;
  subject_name: string;
  source_fingerprint: string;
  source_changed: boolean;
  note: string;
  created_at: string;
};

export type SubcontractCostConversionResult = {
  record: SubcontractCostConversionRecord;
  idempotent_replay: boolean;
};

export function listSubcontractCostPreview(projectId: string, contractId?: string) {
  const query = contractId ? `?contract_id=${encodeURIComponent(contractId)}` : "";
  return apiGetEnvelope<SubcontractCostConversionSummary>(
    `${projectPath(projectId)}/subcontract-costs${query}`,
  );
}

export function listSubcontractCostConversions(projectId: string) {
  return apiGetEnvelope<SubcontractCostConversionRecord[]>(
    `${projectPath(projectId)}/subcontract-costs/conversions`,
  );
}

export function convertSubcontractPaymentToCost(
  projectId: string,
  input: { payment_id: string; request_id: string; note?: string },
) {
  return writeSubcontract<SubcontractCostConversionResult>(
    `${projectPath(projectId)}/subcontract-costs/conversions`,
    "POST",
    input,
  );
}

export function listSubcontractRelations(projectId: string, filters: SubcontractFilters = {}) {
  return apiGetEnvelope<SubcontractRelation[]>(
    `${subcontractPath(projectId)}/relations${subcontractQuery(filters)}`,
  );
}

export function getSubcontractRelation(projectId: string, relationId: string) {
  return apiGet<SubcontractRelation>(
    `${subcontractPath(projectId)}/relations/${encodeURIComponent(relationId)}`,
  );
}

export function createSubcontractRelation(
  projectId: string,
  input: {
    contract_id: string;
    wbs_task_id?: string;
    schedule_plan_id?: string;
    schedule_task_id?: string;
    planned_percent?: number;
    description?: string;
    site_log_id?: string | null;
    operator?: string;
    idempotency_key?: string;
  },
) {
  return writeSubcontract<SubcontractRelation>(
    `${subcontractPath(projectId)}/relations`,
    "POST",
    input,
  );
}

export function updateSubcontractRelation(
  projectId: string,
  relationId: string,
  input: {
    planned_percent?: number;
    actual_percent?: number;
    description?: string;
    site_log_id?: string | null;
    operator?: string;
  },
) {
  return writeSubcontract<SubcontractRelation>(
    `${subcontractPath(projectId)}/relations/${encodeURIComponent(relationId)}`,
    "PATCH",
    input,
  );
}

export function listSubcontractIssueLinks(projectId: string, filters: SubcontractFilters = {}) {
  return apiGetEnvelope<SubcontractIssueLink[]>(
    `${subcontractPath(projectId)}/issue-links${subcontractQuery(filters)}`,
  );
}

export function createSubcontractIssueLink(
  projectId: string,
  input: {
    contract_id: string;
    issue_kind: string;
    issue_id: string;
    description?: string;
    operator?: string;
    idempotency_key?: string;
  },
) {
  return writeSubcontract<SubcontractIssueLink>(
    `${subcontractPath(projectId)}/issue-links`,
    "POST",
    input,
  );
}

export function listSubcontractLaborLinks(projectId: string, filters: SubcontractFilters = {}) {
  return apiGetEnvelope<SubcontractLaborLink[]>(
    `${subcontractPath(projectId)}/labor-links${subcontractQuery(filters)}`,
  );
}

export function createSubcontractLaborLink(
  projectId: string,
  input: {
    contract_id: string;
    labor_team_id?: string;
    labor_person_id?: string;
    description?: string;
    operator?: string;
    idempotency_key?: string;
  },
) {
  return writeSubcontract<SubcontractLaborLink>(
    `${subcontractPath(projectId)}/labor-links`,
    "POST",
    input,
  );
}

export function listSubcontractEvaluations(projectId: string, filters: SubcontractFilters = {}) {
  return apiGetEnvelope<SubcontractEvaluation[]>(
    `${subcontractPath(projectId)}/evaluations${subcontractQuery(filters)}`,
  );
}

export function createSubcontractEvaluation(
  projectId: string,
  input: SubcontractEvaluationInput,
) {
  return writeSubcontract<SubcontractEvaluation>(
    `${subcontractPath(projectId)}/evaluations`,
    "POST",
    input,
  );
}

export function actionSubcontractEvaluation(
  projectId: string,
  evaluationId: string,
  input: { action: string; comment?: string; operator?: string; idempotency_key?: string },
) {
  return writeSubcontract<SubcontractEvaluation>(
    `${subcontractPath(projectId)}/evaluations/${encodeURIComponent(evaluationId)}/actions`,
    "POST",
    input,
  );
}

// ---------------- 工程资料与档案管理 ----------------

export type DocumentStatusEvent = {
  id: string;
  document_id?: string;
  action: string;
  from_status: string | null;
  to_status: string;
  operator: string;
  note: string;
  created_at: string;
};

export type DocumentFileMeta = {
  name: string;
  size: number;
  content_type: string;
  storage_key: string;
  sha256: string;
  status: string;
};

export type DocumentAttachment = {
  file: DocumentFileMeta;
  note: string;
};

export type DocumentCategory = {
  id: string;
  project_id: string;
  code: string;
  name: string;
  parent_id: string | null;
  description: string;
  status: string;
  status_events: DocumentStatusEvent[];
  idempotency_key: string | null;
  created_at: string;
  updated_at: string;
};

export type DocumentDirectory = {
  id: string;
  project_id: string;
  code: string;
  name: string;
  category_id: string | null;
  category_name: string;
  parent_id: string | null;
  description: string;
  status: string;
  status_events: DocumentStatusEvent[];
  idempotency_key: string | null;
  created_at: string;
  updated_at: string;
};

export type DocumentRecord = {
  id: string;
  project_id: string;
  doc_number: string;
  code: string;
  name: string;
  category_id: string;
  category_name: string;
  directory_id: string | null;
  directory_name: string;
  description: string;
  authoring_org: string;
  author: string;
  receiver: string;
  responsible_dept: string;
  doc_date: string | null;
  received_date: string | null;
  archived_date: string | null;
  confidentiality: string;
  keywords: string[];
  wbs_task_id: string | null;
  contract_id: string | null;
  subcontract_party_id: string | null;
  quality_record_id: string | null;
  safety_record_id: string | null;
  equipment_record_id: string | null;
  labor_record_id: string | null;
  site_log_id: string | null;
  current_version: number;
  status: string;
  attachments: DocumentAttachment[];
  note: string;
  status_events: DocumentStatusEvent[];
  idempotency_key: string | null;
  created_at: string;
  updated_at: string;
};

export type DocumentCategoryInput = {
  name: string;
  code?: string | null;
  parent_id?: string | null;
  description?: string | null;
  idempotency_key?: string | null;
};

export type DocumentDirectoryInput = {
  name: string;
  code?: string | null;
  category_id?: string | null;
  parent_id?: string | null;
  description?: string | null;
  idempotency_key?: string | null;
};

export type DocumentRecordInput = {
  doc_number: string;
  name: string;
  category_id: string;
  directory_id?: string | null;
  description?: string | null;
  authoring_org?: string | null;
  author?: string | null;
  receiver?: string | null;
  responsible_dept?: string | null;
  doc_date?: string | null;
  received_date?: string | null;
  confidentiality?: string | null;
  keywords?: string[];
  site_log_id?: string | null;
  note?: string | null;
  idempotency_key?: string | null;
};

/** 资料详情回显的来源施工日志只读摘要（来源：GET /documents/{id}/site-log）。 */
export type DocumentSiteLogBrief = {
  log_id: string;
  log_no: string;
  log_date: string | null;
  construction_location: string;
  content_summary: string;
  project_id: string;
};

/** 资料详情反向只读摘要中的工程变更（来源：GET /documents/{id}/change-records）。 */
export type DocumentChangeLink = {
  change_id: string;
  code: string;
  title: string;
  change_type: string;
  status: string;
  proposed_on: string | null;
  project_id: string;
};

/** 施工日志反向只读摘要中的工程资料（来源：SiteLogDetail.documents）。 */
export type SiteLogDocumentSummary = {
  document_id: string;
  code: string;
  doc_number: string;
  name: string;
  category_name: string;
  status: string;
  attachment_count: number;
  attachment_name: string;
  archived_date: string | null;
  created_at: string;
};

export type DocumentOperationInput = {
  operator?: string | null;
  note?: string | null;
  reason?: string | null;
  idempotency_key?: string | null;
};

export type DocumentFilters = {
  category_id?: string;
  status?: string;
  keyword?: string;
  responsible_dept?: string;
  doc_date_from?: string;
  doc_date_to?: string;
  limit?: number;
  page?: number;
  cursor?: string;
};

function documentPath(projectId: string): string {
  return `/api/v1/projects/${encodeURIComponent(projectId)}/documents`;
}

function documentQuery(filters: DocumentFilters): string {
  const search = new URLSearchParams();
  Object.entries(filters).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== "") search.set(key, String(value));
  });
  return search.size ? `?${search}` : "";
}

async function writeDocument<T>(path: string, method: ApiMethod, body?: unknown): Promise<T> {
  const response = await apiRequest<ApiEnvelope<T>>(path, { method, body });
  return response.data;
}

// 资料分类
export function listDocumentCategories(projectId: string, filters: DocumentFilters = {}) {
  return apiGetEnvelope<DocumentCategory[]>(
    `${documentPath(projectId)}/categories${documentQuery(filters)}`,
  );
}

export function createDocumentCategory(projectId: string, input: DocumentCategoryInput) {
  return writeDocument<DocumentCategory>(`${documentPath(projectId)}/categories`, "POST", input);
}

export function updateDocumentCategory(
  projectId: string,
  categoryId: string,
  input: Partial<DocumentCategoryInput>,
) {
  return writeDocument<DocumentCategory>(
    `${documentPath(projectId)}/categories/${encodeURIComponent(categoryId)}`,
    "PATCH",
    input,
  );
}

export function disableDocumentCategory(
  projectId: string,
  categoryId: string,
  input: DocumentOperationInput,
) {
  return writeDocument<DocumentCategory>(
    `${documentPath(projectId)}/categories/${encodeURIComponent(categoryId)}/disable`,
    "POST",
    input,
  );
}

// 资料目录
export function listDocumentDirectories(projectId: string, filters: DocumentFilters = {}) {
  return apiGetEnvelope<DocumentDirectory[]>(
    `${documentPath(projectId)}/directories${documentQuery(filters)}`,
  );
}

export function createDocumentDirectory(projectId: string, input: DocumentDirectoryInput) {
  return writeDocument<DocumentDirectory>(`${documentPath(projectId)}/directories`, "POST", input);
}

export function updateDocumentDirectory(
  projectId: string,
  directoryId: string,
  input: Partial<DocumentDirectoryInput>,
) {
  return writeDocument<DocumentDirectory>(
    `${documentPath(projectId)}/directories/${encodeURIComponent(directoryId)}`,
    "PATCH",
    input,
  );
}

export function disableDocumentDirectory(
  projectId: string,
  directoryId: string,
  input: DocumentOperationInput,
) {
  return writeDocument<DocumentDirectory>(
    `${documentPath(projectId)}/directories/${encodeURIComponent(directoryId)}/disable`,
    "POST",
    input,
  );
}

export function deleteDocumentDirectory(projectId: string, directoryId: string) {
  return writeDocument<DocumentDirectory>(
    `${documentPath(projectId)}/directories/${encodeURIComponent(directoryId)}`,
    "DELETE",
  );
}

// 资料档案
export function listDocumentRecords(projectId: string, filters: DocumentFilters = {}) {
  return apiGetEnvelope<DocumentRecord[]>(`${documentPath(projectId)}${documentQuery(filters)}`);
}

export function getDocumentRecord(projectId: string, documentId: string) {
  return apiGetEnvelope<DocumentRecord>(
    `${documentPath(projectId)}/${encodeURIComponent(documentId)}`,
  );
}

/** 资料详情来源施工日志：未关联或日志已不可见时返回 null。 */
export function getDocumentSiteLog(projectId: string, documentId: string) {
  return apiGetEnvelope<DocumentSiteLogBrief | null>(
    `${documentPath(projectId)}/${encodeURIComponent(documentId)}/site-log`,
  );
}

/** 资料详情反向关联工程变更：未被引用时返回空数组，查询失败由 apiGetEnvelope 抛出。 */
export function getDocumentChangeRecords(projectId: string, documentId: string) {
  return apiGetEnvelope<DocumentChangeLink[]>(
    `${documentPath(projectId)}/${encodeURIComponent(documentId)}/change-records`,
  );
}

export function createDocumentRecord(projectId: string, input: DocumentRecordInput) {
  return writeDocument<DocumentRecord>(documentPath(projectId), "POST", input);
}

export function updateDocumentRecord(
  projectId: string,
  documentId: string,
  input: Partial<DocumentRecordInput>,
) {
  return writeDocument<DocumentRecord>(
    `${documentPath(projectId)}/${encodeURIComponent(documentId)}`,
    "PATCH",
    input,
  );
}

const DOCUMENT_ACTIONS = ["submit", "review", "approve", "reject", "void", "archive"] as const;
export type DocumentAction = (typeof DOCUMENT_ACTIONS)[number];

export function runDocumentAction(
  projectId: string,
  documentId: string,
  action: DocumentAction,
  input: DocumentOperationInput = {},
) {
  return writeDocument<DocumentRecord>(
    `${documentPath(projectId)}/${encodeURIComponent(documentId)}/${action}`,
    "POST",
    input,
  );
}

export function listDocumentEvents(projectId: string, documentId?: string) {
  const suffix = documentId ? `?document_id=${encodeURIComponent(documentId)}` : "";
  return apiGetEnvelope<DocumentStatusEvent[]>(`${documentPath(projectId)}/events${suffix}`);
}

// 文件版本
export type DocumentVersion = {
  id: string;
  project_id: string;
  document_id: string;
  code: string;
  version_no: number;
  change_note: string;
  operator: string;
  attachments: DocumentAttachment[];
  idempotency_key: string | null;
  created_at: string;
};

export type DocumentUploadInput = {
  name: string;
  content_type: string;
  content_base64: string;
  note?: string;
};

export type DocumentVersionInput = {
  attachments: DocumentAttachment[];
  change_note?: string;
  operator?: string;
  idempotency_key?: string | null;
};

export function uploadDocumentFile(projectId: string, input: DocumentUploadInput) {
  return writeDocument<DocumentAttachment>(`${documentPath(projectId)}/files/upload`, "POST", input);
}

export function listDocumentVersions(projectId: string, documentId: string) {
  return apiGetEnvelope<DocumentVersion[]>(
    `${documentPath(projectId)}/${encodeURIComponent(documentId)}/versions`,
  );
}

export function addDocumentVersion(
  projectId: string,
  documentId: string,
  input: DocumentVersionInput,
) {
  return writeDocument<DocumentVersion>(
    `${documentPath(projectId)}/${encodeURIComponent(documentId)}/versions`,
    "POST",
    input,
  );
}

// 收发文
export type IncomingStatus = "registered" | "received" | "returned";

export type IncomingRecord = {
  id: string;
  project_id: string;
  code: string;
  title: string;
  sender: string;
  received_date: string;
  doc_date: string | null;
  document_id: string | null;
  urgent: boolean;
  status: IncomingStatus;
  received_by: string;
  received_at: string | null;
  note: string;
  status_events: DocumentStatusEvent[];
  created_at: string;
  updated_at: string;
};

export type IncomingInput = {
  title: string;
  sender?: string;
  received_date: string;
  doc_date?: string | null;
  document_id?: string | null;
  urgent?: boolean;
  note?: string;
  idempotency_key?: string | null;
};

export type OutgoingStatus = "draft" | "issued" | "acknowledged" | "voided";

export type OutgoingRecord = {
  id: string;
  project_id: string;
  code: string;
  title: string;
  recipient: string;
  issue_date: string;
  document_id: string | null;
  urgent: boolean;
  status: OutgoingStatus;
  issued_at: string | null;
  acknowledged_at: string | null;
  acknowledge_note: string;
  note: string;
  status_events: DocumentStatusEvent[];
  created_at: string;
  updated_at: string;
};

export type OutgoingInput = {
  title: string;
  recipient?: string;
  issue_date: string;
  document_id?: string | null;
  urgent?: boolean;
  note?: string;
  idempotency_key?: string | null;
};

export function listIncomingRecords(projectId: string) {
  return apiGetEnvelope<IncomingRecord[]>(`${documentPath(projectId)}/incoming`);
}

export function createIncomingRecord(projectId: string, input: IncomingInput) {
  return writeDocument<IncomingRecord>(`${documentPath(projectId)}/incoming`, "POST", input);
}

export function receiveIncomingRecord(
  projectId: string,
  incomingId: string,
  input: DocumentOperationInput,
) {
  return writeDocument<IncomingRecord>(
    `${documentPath(projectId)}/incoming/${encodeURIComponent(incomingId)}/receive`,
    "POST",
    input,
  );
}

export function listOutgoingRecords(projectId: string) {
  return apiGetEnvelope<OutgoingRecord[]>(`${documentPath(projectId)}/outgoing`);
}

export function createOutgoingRecord(projectId: string, input: OutgoingInput) {
  return writeDocument<OutgoingRecord>(`${documentPath(projectId)}/outgoing`, "POST", input);
}

export function issueOutgoingRecord(
  projectId: string,
  outgoingId: string,
  input: DocumentOperationInput,
) {
  return writeDocument<OutgoingRecord>(
    `${documentPath(projectId)}/outgoing/${encodeURIComponent(outgoingId)}/issue`,
    "POST",
    input,
  );
}

export function acknowledgeOutgoingRecord(
  projectId: string,
  outgoingId: string,
  input: DocumentOperationInput,
) {
  return writeDocument<OutgoingRecord>(
    `${documentPath(projectId)}/outgoing/${encodeURIComponent(outgoingId)}/acknowledge`,
    "POST",
    input,
  );
}

// 借阅
export type BorrowStatus = "requested" | "approved" | "lent" | "returned" | "rejected" | "cancelled";

export type BorrowRecord = {
  id: string;
  project_id: string;
  code: string;
  document_id: string;
  document_code: string;
  document_name: string;
  borrower: string;
  department: string;
  purpose: string;
  planned_return_date: string | null;
  status: BorrowStatus;
  approver: string;
  approved_at: string | null;
  approval_comment: string;
  lent_at: string | null;
  returned_at: string | null;
  return_note: string;
  overdue: boolean;
  note: string;
  status_events: DocumentStatusEvent[];
  created_at: string;
  updated_at: string;
};

export type BorrowInput = {
  document_id: string;
  borrower: string;
  department?: string;
  purpose?: string;
  planned_return_date?: string | null;
  note?: string;
  idempotency_key?: string | null;
};

export function listBorrowRecords(projectId: string) {
  return apiGetEnvelope<BorrowRecord[]>(`${documentPath(projectId)}/borrows`);
}

export function createBorrowRecord(projectId: string, input: BorrowInput) {
  return writeDocument<BorrowRecord>(`${documentPath(projectId)}/borrows`, "POST", input);
}

export function approveBorrowRecord(
  projectId: string,
  borrowId: string,
  input: DocumentOperationInput,
) {
  return writeDocument<BorrowRecord>(
    `${documentPath(projectId)}/borrows/${encodeURIComponent(borrowId)}/approve`,
    "POST",
    input,
  );
}

export function rejectBorrowRecord(
  projectId: string,
  borrowId: string,
  input: DocumentOperationInput,
) {
  return writeDocument<BorrowRecord>(
    `${documentPath(projectId)}/borrows/${encodeURIComponent(borrowId)}/reject`,
    "POST",
    input,
  );
}

export function lendBorrowRecord(
  projectId: string,
  borrowId: string,
  input: DocumentOperationInput,
) {
  return writeDocument<BorrowRecord>(
    `${documentPath(projectId)}/borrows/${encodeURIComponent(borrowId)}/lend`,
    "POST",
    input,
  );
}

export function returnBorrowRecord(
  projectId: string,
  borrowId: string,
  input: DocumentOperationInput,
) {
  return writeDocument<BorrowRecord>(
    `${documentPath(projectId)}/borrows/${encodeURIComponent(borrowId)}/return`,
    "POST",
    input,
  );
}

/** 归档完整性检查结果：内部管理指标，不代表法定档案验收。 */
export interface ArchiveCheckItem {
  key: string;
  label: string;
  passed: boolean;
  detail: string;
}

export type ArchiveCheckStatus = "pending" | "passed" | "failed";

export interface ArchiveRecord {
  id: string;
  project_id: string;
  code: string;
  document_id: string;
  document_code: string;
  document_name: string;
  category_name: string;
  check_status: ArchiveCheckStatus;
  items: ArchiveCheckItem[];
  missing_keys: string[];
  completeness_rate: number;
  locked: boolean;
  checked_by: string;
  checked_at: string | null;
  archived_at: string | null;
  note: string;
  status_events: DocumentStatusEvent[];
  created_at: string;
  updated_at: string;
}

export interface ArchiveInput {
  required_keys?: string[];
  operator?: string;
  note?: string;
  idempotency_key?: string;
}

export interface ArchiveCompleteness {
  total_documents: number;
  archived_documents: number;
  failed_checks: number;
  completeness_rate: number;
}

export type DocumentTransferStatus = "draft" | "handed_over" | "received" | "voided";

export interface TransferItem {
  document_id: string;
  document_code: string;
  document_name: string;
  category_name: string;
  version_no: number;
  file_count: number;
  archive_code: string;
  note: string;
}

export interface TransferRecord {
  id: string;
  project_id: string;
  code: string;
  title: string;
  recipient: string;
  transfer_date: string;
  items: TransferItem[];
  status: DocumentTransferStatus;
  handover_by: string;
  handed_over_at: string | null;
  receiver: string;
  received_at: string | null;
  note: string;
  status_events: DocumentStatusEvent[];
  created_at: string;
  updated_at: string;
}

export interface TransferInput {
  title: string;
  recipient: string;
  transfer_date: string;
  document_ids: string[];
  operator?: string;
  note?: string;
  idempotency_key?: string;
}

export function listArchiveRecords(projectId: string) {
  return apiGetEnvelope<ArchiveRecord[]>(`${documentPath(projectId)}/archives`);
}

export function getArchiveRecord(projectId: string, archiveId: string) {
  return apiGetEnvelope<ArchiveRecord>(
    `${documentPath(projectId)}/archives/${encodeURIComponent(archiveId)}`,
  );
}

export function getArchiveCompleteness(projectId: string) {
  return apiGetEnvelope<ArchiveCompleteness>(`${documentPath(projectId)}/archives/completeness`);
}

/** 执行完整性检查；全部通过时后端在同一操作内归档并锁定资料。 */
export function checkDocumentArchive(projectId: string, documentId: string, input: ArchiveInput) {
  return writeDocument<ArchiveRecord>(
    `${documentPath(projectId)}/${encodeURIComponent(documentId)}/archive-check`,
    "POST",
    input,
  );
}

export function listTransferRecords(projectId: string) {
  return apiGetEnvelope<TransferRecord[]>(`${documentPath(projectId)}/transfers`);
}

export function createTransferRecord(projectId: string, input: TransferInput) {
  return writeDocument<TransferRecord>(`${documentPath(projectId)}/transfers`, "POST", input);
}

export function handOverTransferRecord(
  projectId: string,
  transferId: string,
  input: DocumentOperationInput,
) {
  return writeDocument<TransferRecord>(
    `${documentPath(projectId)}/transfers/${encodeURIComponent(transferId)}/hand-over`,
    "POST",
    input,
  );
}

export function receiveTransferRecord(
  projectId: string,
  transferId: string,
  input: DocumentOperationInput,
) {
  return writeDocument<TransferRecord>(
    `${documentPath(projectId)}/transfers/${encodeURIComponent(transferId)}/receive`,
    "POST",
    input,
  );
}

/** 资料检索条件：全部可选，多个条件之间为“且”关系。 */
export interface DocumentSearchInput {
  keyword?: string;
  category_id?: string | null;
  status?: string | null;
  confidentiality?: string | null;
  responsible_dept?: string;
  keyword_tag?: string;
  doc_date_from?: string | null;
  doc_date_to?: string | null;
  has_link?: boolean | null;
}

export interface DocumentStatusCount {
  key: string;
  label: string;
  count: number;
}

/** 项目资料统计：内部管理口径，不代表法定验收结论。 */
export interface DocumentStatistics {
  total_documents: number;
  by_status: DocumentStatusCount[];
  by_category: DocumentStatusCount[];
  overdue_borrows: number;
  pending_incoming: number;
  pending_outgoing: number;
  pending_archive: number;
  version_files: number;
  archive_completeness: number;
}

export type DocumentWarningLevel = "info" | "warning" | "critical";

export interface DocumentWarning {
  code: string;
  level: DocumentWarningLevel;
  title: string;
  detail: string;
  count: number;
  document_ids: string[];
}

export type DocumentLinkModule =
  | "wbs"
  | "subcontract"
  | "quality"
  | "safety"
  | "equipment"
  | "labor"
  | "procurement";

/** 跨模块只读关联：仅回显上游名称，不修改上游模块数据。 */
export interface DocumentLink {
  module: DocumentLinkModule;
  module_label: string;
  record_id: string;
  name: string;
  code: string;
  exists: boolean;
}

export function searchDocumentRecords(projectId: string, input: DocumentSearchInput) {
  return apiRequest<ApiEnvelope<DocumentRecord[]>>(`${documentPath(projectId)}/search`, {
    method: "POST",
    body: input,
  });
}

export function getDocumentStatistics(projectId: string) {
  return apiGetEnvelope<DocumentStatistics>(`${documentPath(projectId)}/statistics`);
}

export function listDocumentWarnings(projectId: string) {
  return apiGetEnvelope<DocumentWarning[]>(`${documentPath(projectId)}/warnings`);
}

export function listDocumentLinks(projectId: string, documentId: string) {
  return apiGetEnvelope<DocumentLink[]>(
    `${documentPath(projectId)}/${encodeURIComponent(documentId)}/links`,
  );
}


