/**
 * 统一 API Client。
 * - Base URL 仅来自构建期环境变量，不硬编码生产地址；
 * - 统一超时与错误结构，解析后端 { error, request_id } 约定。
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

const DEFAULT_TIMEOUT_MS = 8000;

export function getApiBaseUrl(): string {
  return process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "") ?? "";
}

export async function apiGet<T>(
  path: string,
  options: ApiClientOptions = {},
): Promise<T> {
  const baseUrl = options.baseUrl ?? getApiBaseUrl();
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), options.timeoutMs ?? DEFAULT_TIMEOUT_MS);

  try {
    const response = await fetch(`${baseUrl}${path}`, {
      method: "GET",
      headers: { Accept: "application/json" },
      signal: controller.signal,
    });

    if (!response.ok) {
      const body = (await response.json().catch(() => ({}))) as ApiErrorBody;
      throw new ApiClientError(
        response.status,
        body.error?.code ?? "HTTP_ERROR",
        body.error?.message ?? `请求失败：${response.status}`,
        body.request_id,
      );
    }

    return (await response.json()) as T;
  } catch (error) {
    if (error instanceof ApiClientError) {
      throw error;
    }
    if (error instanceof DOMException && error.name === "AbortError") {
      throw new ApiClientError(408, "TIMEOUT", "API 请求超时");
    }
    throw new ApiClientError(502, "NETWORK_ERROR", "无法连接 API 服务");
  } finally {
    clearTimeout(timer);
  }
}

export interface HealthResponse {
  status: string;
  app?: string;
  env?: string;
  version?: string;
}

export function fetchHealth(options?: ApiClientOptions): Promise<HealthResponse> {
  return apiGet<HealthResponse>("/api/v1/health", options);
}
