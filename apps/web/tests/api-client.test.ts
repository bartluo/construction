import { afterEach, describe, expect, it, vi } from "vitest";

import {
  ApiClientError,
  apiGet,
  fetchHealth,
  listProjects,
  createProject,
  updateProjectMember,
  removeProjectMember,
  getProjectCostLedger,
  exportProjectCostLedgerCsv,
} from "@/lib/api-client";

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

  it("台账分页参数与筛选参数正确序列化共存", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ data: { project_id: "p1" }, request_id: "req-ledger" }),
    });
    vi.stubGlobal("fetch", fetchMock);

    await getProjectCostLedger("p1", {
      page: 2,
      page_size: 20,
      category: "material",
      date_from: "2026-02-01",
      date_to: "2026-02-28",
      wbs_task_id: "t1",
      allocation_status: "allocated",
      valid_status: "corrected",
      keyword: "LOG-001",
    });

    const url = fetchMock.mock.calls[0][0] as string;
    expect(url.startsWith("/api/v1/projects/p1/actual-costs/cost-ledger?")).toBe(true);
    const params = new URLSearchParams(url.split("?")[1]);
    expect(params.get("page")).toBe("2");
    expect(params.get("page_size")).toBe("20");
    expect(params.get("category")).toBe("material");
    expect(params.get("date_from")).toBe("2026-02-01");
    expect(params.get("date_to")).toBe("2026-02-28");
    expect(params.get("wbs_task_id")).toBe("t1");
    expect(params.get("allocation_status")).toBe("allocated");
    expect(params.get("valid_status")).toBe("corrected");
    expect(params.get("keyword")).toBe("LOG-001");
  });

  it("台账未传分页参数时不附加 page/page_size", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ data: { project_id: "p1" }, request_id: "req-ledger" }),
    });
    vi.stubGlobal("fetch", fetchMock);

    await getProjectCostLedger("p1", { category: "labor" });

    const url = fetchMock.mock.calls[0][0] as string;
    const params = new URLSearchParams(url.split("?")[1]);
    expect(params.get("category")).toBe("labor");
    expect(params.has("page")).toBe(false);
    expect(params.has("page_size")).toBe(false);
  });

  it("台账导出序列化筛选参数且不携带分页参数", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      headers: new Headers({
        "Content-Disposition": 'attachment; filename="project-cost-ledger-p1.csv"',
        "X-Export-Row-Count": "12",
        "X-Export-Generated-At": "2026-01-01T00:00:00+00:00",
      }),
      blob: async () => new Blob(["\ufeff成本类别\r\n"], { type: "text/csv; charset=utf-8" }),
    });
    vi.stubGlobal("fetch", fetchMock);

    const result = await exportProjectCostLedgerCsv("p1", {
      category: "material",
      date_from: "2026-02-01",
      date_to: "2026-02-28",
      wbs_task_id: "t1",
      allocation_status: "allocated",
      valid_status: "corrected",
      keyword: "LOG-001",
    });

    const url = fetchMock.mock.calls[0][0] as string;
    expect(url.startsWith("/api/v1/projects/p1/actual-costs/cost-ledger/export?")).toBe(true);
    const params = new URLSearchParams(url.split("?")[1]);
    expect(params.get("category")).toBe("material");
    expect(params.get("date_from")).toBe("2026-02-01");
    expect(params.get("date_to")).toBe("2026-02-28");
    expect(params.get("wbs_task_id")).toBe("t1");
    expect(params.get("allocation_status")).toBe("allocated");
    expect(params.get("valid_status")).toBe("corrected");
    expect(params.get("keyword")).toBe("LOG-001");
    expect(params.has("page")).toBe(false);
    expect(params.has("page_size")).toBe(false);
    expect(result.filename).toBe("project-cost-ledger-p1.csv");
    expect(result.rowCount).toBe(12);
    expect(result.generatedAt).toBe("2026-01-01T00:00:00+00:00");
  });

  it("台账导出失败解析后端错误", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        status: 422,
        json: async () => ({
          error: { code: "BUSINESS_RULE_VIOLATED", message: "超过导出上限" },
          request_id: "req-export",
        }),
      }),
    );

    await expect(exportProjectCostLedgerCsv("p1")).rejects.toMatchObject({
      name: "ApiClientError",
      status: 422,
      code: "BUSINESS_RULE_VIOLATED",
      requestId: "req-export",
    });
  });
});
