import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiClientError, apiGet, fetchHealth, listProjects, createProject, updateProjectMember, removeProjectMember } from "@/lib/api-client";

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

  it("项目分页查询及成员操作传递真实路径与 JSON 数据", async () => {
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ data: [], page: { has_more: false, total_pages: 1 }, request_id: "req-1" }) });
    vi.stubGlobal("fetch", fetchMock);
    const result = await listProjects({ search: "施工 A", status: "active", page: 2, limit: 10 });
    expect(result.page?.total_pages).toBe(1);
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/projects?page=2&limit=10&search=%E6%96%BD%E5%B7%A5+A&status=active");
    await createProject({ code: "A", name: "项目", status: "active", start_date: null, end_date: null, description: null });
    expect(fetchMock.mock.calls[1][1]).toMatchObject({ method: "POST", body: JSON.stringify({ code: "A", name: "项目", status: "active", start_date: null, end_date: null, description: null }) });
    await updateProjectMember("p/1", "m/1", { role: "manager", status: "active" });
    expect(fetchMock.mock.calls[2][0]).toBe("/api/v1/projects/p%2F1/members/m%2F1");
    expect(fetchMock.mock.calls[2][1].method).toBe("PATCH");
    await removeProjectMember("p/1", "m/1");
    expect(fetchMock.mock.calls[3][1].method).toBe("DELETE");
  });

  it("网络异常时返回统一网络错误", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("fail")));
    await expect(
      apiGet("/api/v1/health", { baseUrl: "http://local" }),
    ).rejects.toBeInstanceOf(ApiClientError);
  });
});
