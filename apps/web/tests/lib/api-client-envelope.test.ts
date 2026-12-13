import { afterEach, describe, expect, it, vi } from "vitest";

import {
  ApiClientError,
  apiGetEnvelope,
  describeApiError,
  fetchHealth,
  fetchReadiness,
} from "@/lib/api-client";

/**
 * 前后端接口契约联调测试：
 * 覆盖成功信封、错误信封、request_id 传递与后端不可达场景。
 * 所有数据均来自 mock 响应，断言的是解析行为，不代表真实后端数据。
 */

function jsonResponse(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("API Client 信封解析与联调", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("请求 /api/v1/health/live 并解包成功信封", async () => {
    const urls: string[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        urls.push(String(input));
        return jsonResponse(200, {
          data: { status: "ok", app: "Construction PM", env: "test" },
          request_id: "req-live",
        });
      }),
    );

    const health = await fetchHealth({ baseUrl: "http://local" });

    expect(health.status).toBe("ok");
    expect(health.env).toBe("test");
    expect(urls[0]).toBe("http://local/api/v1/health/live");
  });

  it("请求 /api/v1/health/ready 并解包依赖状态", async () => {
    const urls: string[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        urls.push(String(input));
        return jsonResponse(200, {
          data: { status: "ok", dependencies: { postgresql: "ok", redis: "ok" } },
          request_id: "req-ready",
        });
      }),
    );

    const readiness = await fetchReadiness({ baseUrl: "http://local" });

    expect(readiness.dependencies.postgresql).toBe("ok");
    expect(urls[0]).toBe("http://local/api/v1/health/ready");
  });

  it("就绪检查 503 时如实抛错，不伪造就绪", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        jsonResponse(503, {
          data: { status: "degraded", dependencies: { postgresql: "unavailable" } },
          request_id: "req-degraded",
        }),
      ),
    );

    await expect(fetchReadiness({ baseUrl: "http://local" })).rejects.toMatchObject({
      name: "ApiClientError",
      status: 503,
      code: "SERVICE_UNAVAILABLE",
      requestId: "req-degraded",
    });
  });

  it("响应缺少 data 信封时抛 INVALID_RESPONSE，不猜测数据", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => jsonResponse(200, { status: "ok", request_id: "req-flat" })),
    );

    await expect(fetchHealth({ baseUrl: "http://local" })).rejects.toMatchObject({
      status: 502,
      code: "INVALID_RESPONSE",
      requestId: "req-flat",
    });
  });

  it("解析后端错误信封并保留错误码与 request_id", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        jsonResponse(403, {
          error: { code: "PERMISSION_DENIED", message: "无项目访问权限", details: [] },
          request_id: "req-denied",
        }),
      ),
    );

    let error: unknown;
    try {
      await apiGetEnvelope("/api/v1/projects/p-1", { baseUrl: "http://local" });
    } catch (caught) {
      error = caught;
    }

    expect(error).toBeInstanceOf(ApiClientError);
    expect((error as ApiClientError).status).toBe(403);
    expect((error as ApiClientError).code).toBe("PERMISSION_DENIED");
    expect((error as ApiClientError).requestId).toBe("req-denied");
    expect(describeApiError(error).title).toBe("没有访问权限");
  });

  it("请求携带 X-Request-Id，后端回传的 request_id 优先", async () => {
    let captured: RequestInit | undefined;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => {
        captured = init;
        return jsonResponse(404, {
          error: { code: "NOT_FOUND", message: "资源不存在" },
          request_id: "req-from-server",
        });
      }),
    );

    await expect(
      apiGetEnvelope("/api/v1/projects/missing", { baseUrl: "http://local", requestId: "req-client" }),
    ).rejects.toMatchObject({ requestId: "req-from-server" });

    const headers = captured?.headers as Record<string, string> | undefined;
    expect(headers?.["X-Request-Id"]).toBe("req-client");
  });

  it("列表信封解析 page 元信息", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        jsonResponse(200, {
          data: [],
          page: { next_cursor: null, limit: 50, has_more: false },
          request_id: "req-list",
        }),
      ),
    );

    const envelope = await apiGetEnvelope<unknown[]>("/api/v1/probe/list", {
      baseUrl: "http://local",
    });

    expect(envelope.data).toEqual([]);
    expect(envelope.page?.limit).toBe(50);
    expect(envelope.request_id).toBe("req-list");
  });

  it("后端不可达时显示连接错误，不返回伪造成功数据", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => {
        throw new TypeError("Failed to fetch");
      }),
    );

    let error: unknown;
    try {
      await fetchHealth({ baseUrl: "http://local" });
    } catch (caught) {
      error = caught;
    }

    expect(error).toBeInstanceOf(ApiClientError);
    expect((error as ApiClientError).status).toBe(502);
    expect((error as ApiClientError).code).toBe("NETWORK_ERROR");
    expect(describeApiError(error).title).toBe("无法连接服务");
  });
});
