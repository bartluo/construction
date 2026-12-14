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
    accepted_quantity?: string;
    rejected_quantity?: string;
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
