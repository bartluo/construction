import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";

import { ReportsWorkspace } from "@/app/(app)/reports/reports-workspace";

const reportingMocks = vi.hoisted(() => ({
  getReportingSection: vi.fn(),
  listReportingSections: vi.fn(),
}));

const apiMocks = vi.hoisted(() => ({ listProjects: vi.fn() }));

vi.mock("@/lib/reporting-api", () => reportingMocks);

vi.mock("@/lib/api-client", () => ({
  ...apiMocks,
  describeApiError: (error: unknown) => ({
    title: "请求失败",
    description: error instanceof Error ? error.message : "未知错误",
  }),
}));

const SECTION_TITLES = [
  "项目经营驾驶舱",
  "项目进度分析",
  "项目成本分析",
  "采购分析",
  "物料库存分析",
  "质量分析",
  "安全分析",
  "设备分析",
  "劳务分析",
  "合同履约分析",
  "变更与签证分析",
  "计量结算分析",
  "资料归档分析",
  "风险预警中心",
] as const;

function envelope<T>(data: T) {
  return { data };
}

function project(id: string, code: string, name: string) {
  return { id, code, name, status: "active", start_date: "2026-01-01", end_date: "2026-12-31" };
}

function sectionReport(key: string, title: string, overrides: Record<string, unknown> = {}) {
  return {
    key,
    title,
    generated_at: "2026-12-17 10:00:00",
    period: { date_from: null, date_to: null },
    period_rule: "未指定时间范围，采用上游模块当前快照。",
    status: "ok",
    degraded_modules: [],
    metrics: [
      {
        key: "planned_percent",
        name: "计划进度",
        value: "60.00",
        unit: "%",
        status: "available",
        scope: "进度模块当前统计快照",
        source: "wbs.summary",
        updated_at: "2026-12-17 10:00:00",
        note: null,
        detail_url: "/api/v1/projects/p1/reports/progress",
      },
    ],
    breakdowns: [],
    records: [],
    alerts: [],
    notes: [],
    ...overrides,
  };
}

describe("ReportsWorkspace", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiMocks.listProjects.mockResolvedValue(
      envelope([
        project("p1", "PRJ-001", "项目一"),
        project("p2", "PRJ-002", "项目二"),
      ]),
    );
    reportingMocks.listReportingSections.mockResolvedValue(
      envelope(SECTION_TITLES.map((title, index) => ({ key: SECTION_KEYS[index], title }))),
    );
  });

  afterEach(() => cleanup());

  it("渲染 14 个报表分区 tab", async () => {
    reportingMocks.getReportingSection.mockResolvedValue(
      envelope(sectionReport("dashboard", "项目经营驾驶舱")),
    );
    render(<ReportsWorkspace />);
    await waitFor(() =>
      expect(screen.getByRole("tab", { name: "项目经营驾驶舱" })).toBeInTheDocument(),
    );
    const tablist = screen.getByRole("tablist", { name: "项目报表分区" });
    const tabs = within(tablist).getAllByRole("tab");
    expect(tabs).toHaveLength(14);
  });

  it("点击指标可查看来源明细链接", async () => {
    reportingMocks.getReportingSection.mockResolvedValue(
      envelope(
        sectionReport("dashboard", "项目经营驾驶舱", {
          metrics: [
            {
              key: "cost_total",
              name: "成本总额",
              value: "1000.00",
              unit: "元",
              status: "available",
              scope: "成本模块",
              source: "cost.analysis",
              updated_at: "2026-12-17 10:00:00",
              note: null,
              detail_url: "/api/v1/projects/p1/reports/cost",
            },
          ],
        }),
      ),
    );
    render(<ReportsWorkspace />);
    await waitFor(() => expect(screen.getByText("成本总额")).toBeInTheDocument());
    const link = screen.getByRole("link", { name: "查看来源明细" });
    expect(link).toHaveAttribute("href", "/api/v1/projects/p1/reports/cost");
  });

  it("切换项目重新加载报表", async () => {
    reportingMocks.getReportingSection.mockResolvedValue(
      envelope(sectionReport("dashboard", "项目经营驾驶舱")),
    );
    render(<ReportsWorkspace />);
    await waitFor(() => expect(screen.getByText("计划进度")).toBeInTheDocument());
    fireEvent.change(screen.getByLabelText("选择项目"), { target: { value: "p2" } });
    await waitFor(() =>
      expect(reportingMocks.getReportingSection).toHaveBeenCalledWith(
        "p2",
        "dashboard",
        expect.anything(),
      ),
    );
  });

  it("应用时间筛选后重新加载", async () => {
    reportingMocks.getReportingSection.mockResolvedValue(
      envelope(sectionReport("dashboard", "项目经营驾驶舱")),
    );
    render(<ReportsWorkspace />);
    await waitFor(() => expect(screen.getByText("计划进度")).toBeInTheDocument());
    fireEvent.change(screen.getByLabelText("起始日期"), { target: { value: "2026-02-01" } });
    await waitFor(() =>
      expect(reportingMocks.getReportingSection).toHaveBeenCalledWith(
        "p1",
        "dashboard",
        expect.objectContaining({ date_from: "2026-02-01" }),
      ),
    );
  });

  it("加载失败显示错误与重试", async () => {
    reportingMocks.getReportingSection.mockRejectedValue(new Error("网络错误"));
    render(<ReportsWorkspace />);
    await waitFor(() => expect(screen.getByRole("alert")).toBeInTheDocument());
    expect(screen.getByText(/网络错误/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "重试" })).toBeInTheDocument();
  });

  it("风险预警分区展示模块与等级筛选", async () => {
    reportingMocks.getReportingSection.mockImplementation((_project: string, section: string) => {
      if (section === "alerts") {
        return Promise.resolve(
          envelope(
            sectionReport("alerts", "风险预警中心", {
              alerts: [
                {
                  dedupe_key: "cost:成本超支:1",
                  module: "cost",
                  module_label: "成本模块",
                  source: "cost.alerts",
                  category: "成本预警",
                  record_id: "c1",
                  record_code: "COST-1",
                  title: "成本超支预警",
                  level: "high",
                  occurred_at: "2026-12-01 00:00:00",
                  handling_status: "未处理",
                  link: "/api/v1/projects/p1/reports/cost",
                  detail: "已确认成本超过预算",
                },
              ],
            }),
          ),
        );
      }
      return Promise.resolve(envelope(sectionReport("dashboard", "项目经营驾驶舱")));
    });
    render(<ReportsWorkspace />);
    await waitFor(() => expect(screen.getByText("计划进度")).toBeInTheDocument());
    fireEvent.click(screen.getByRole("tab", { name: "风险预警中心" }));
    await waitFor(() => expect(screen.getByText("成本超支预警")).toBeInTheDocument());
    const moduleSelect = screen.getByLabelText("模块筛选");
    const levelSelect = screen.getByLabelText("风险等级筛选");
    expect(moduleSelect).toBeInTheDocument();
    expect(levelSelect).toBeInTheDocument();
  });
});

const SECTION_KEYS = [
  "dashboard",
  "progress",
  "cost",
  "procurement",
  "materials",
  "quality",
  "safety",
  "equipment",
  "labor",
  "contracts",
  "changes",
  "settlements",
  "documents",
  "alerts",
] as const;
