import { describe, expect, it } from "vitest";

import { ApiClientError, apiRequest, describeApiError } from "@/lib/api-client";

function jsonResponse(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("API Client 错误处理", () => {
  it("401 返回未登录提示并保留 request_id", () => {
    const error = new ApiClientError(401, "UNAUTHENTICATED", "未认证", "req-401");
    const described = describeApiError(error);

    expect(described.title).toBe("未登录或登录已失效");
    expect(described.requestId).toBe("req-401");
  });

  it("403 返回无权限提示", () => {
    const described = describeApiError(new ApiClientError(403, "PERMISSION_DENIED", "拒绝"));
    expect(described.title).toBe("没有访问权限");
  });

  it("404 返回资源不存在提示", () => {
    const described = describeApiError(new ApiClientError(404, "NOT_FOUND", "不存在"));
    expect(described.title).toBe("资源不存在");
  });

  it("500 返回服务内部错误提示并保留 request_id", () => {
    const described = describeApiError(new ApiClientError(500, "INTERNAL_ERROR", "boom", "req-500"));
    expect(described.title).toBe("服务内部错误");
    expect(described.requestId).toBe("req-500");
  });

  it("未知异常归一为 500", () => {
    const described = describeApiError(new Error("unexpected"));
    expect(described.title).toBe("服务内部错误");
  });

  it("HTTP 401 解析后端错误体并抛出 ApiClientError", async () => {
    const fetchMock = async () =>
      jsonResponse(401, {
        error: { code: "UNAUTHENTICATED", message: "登录已失效" },
        request_id: "req-body",
      });
    const originalFetch = globalThis.fetch;
    globalThis.fetch = fetchMock as typeof fetch;

    try {
      await expect(apiRequest("/api/v1/me/permissions")).rejects.toMatchObject({
        status: 401,
        code: "UNAUTHENTICATED",
        requestId: "req-body",
      });
    } finally {
      globalThis.fetch = originalFetch;
    }
  });

  it("HTTP 500 无错误体时使用默认错误码", async () => {
    const originalFetch = globalThis.fetch;
    globalThis.fetch = (async () => jsonResponse(500, {})) as typeof fetch;

    try {
      await expect(apiRequest("/api/v1/me/permissions")).rejects.toMatchObject({
        status: 500,
        code: "INTERNAL_ERROR",
      });
    } finally {
      globalThis.fetch = originalFetch;
    }
  });

  it("请求携带 X-Request-Id", async () => {
    let captured: RequestInit | undefined;
    const originalFetch = globalThis.fetch;
    globalThis.fetch = (async (_input: RequestInfo | URL, init?: RequestInit) => {
      captured = init;
      return jsonResponse(200, { status: "ok" });
    }) as typeof fetch;

    try {
      await apiRequest("/api/v1/health", { requestId: "req-fixed" });
      const headers = captured?.headers as Record<string, string> | undefined;
      expect(headers?.["X-Request-Id"]).toBe("req-fixed");
    } finally {
      globalThis.fetch = originalFetch;
    }
  });
});
