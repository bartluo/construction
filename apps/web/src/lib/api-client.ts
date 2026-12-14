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


