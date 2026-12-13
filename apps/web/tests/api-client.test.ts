import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiClientError, apiGet, fetchHealth } from "@/lib/api-client";

describe("API Client", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("成功返回健康检查数据", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({
          data: { status: "ok", app: "Construction PM" },
          request_id: "req-health",
        }),
      }),
    );

    const result = await fetchHealth({ baseUrl: "http://local", timeoutMs: 1000 });
    expect(result.status).toBe("ok");
  });

  it("解析后端统一错误结构", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        status: 503,
        json: async () => ({
          error: { code: "DEPENDENCY_UNAVAILABLE", message: "依赖不可用" },
          request_id: "abc",
        }),
      }),
    );

    await expect(
      apiGet("/api/v1/health/ready", { baseUrl: "http://local" }),
    ).rejects.toMatchObject({
      name: "ApiClientError",
      status: 503,
      code: "DEPENDENCY_UNAVAILABLE",
      requestId: "abc",
    });
  });

  it("网络异常时返回统一网络错误", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("fail")));
    await expect(
      apiGet("/api/v1/health", { baseUrl: "http://local" }),
    ).rejects.toBeInstanceOf(ApiClientError);
  });
});
