import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";

import { SubcontractWorkspace } from "@/app/(app)/subcontracts/subcontract-workspace";

const apiMocks = vi.hoisted(() => ({
  actionSubcontractEntry: vi.fn(),
  actionSubcontractEvaluation: vi.fn(),
  actionSubcontractExit: vi.fn(),
  activateSubcontractContract: vi.fn(),
  archiveSubcontractContract: vi.fn(),
  correctSubcontractMeasurement: vi.fn(),
  createSubcontractCertificate: vi.fn(),
  createSubcontractChange: vi.fn(),
  createSubcontractContract: vi.fn(),
  createSubcontractEntry: vi.fn(),
  createSubcontractEvaluation: vi.fn(),
  createSubcontractExit: vi.fn(),
  createSubcontractIssueLink: vi.fn(),
  createSubcontractItem: vi.fn(),
  createSubcontractLaborLink: vi.fn(),
  createSubcontractMeasurement: vi.fn(),
  createSubcontractParty: vi.fn(),
  createSubcontractPayment: vi.fn(),
  createSubcontractRelation: vi.fn(),
  deleteSubcontractItem: vi.fn(),
  disableSubcontractParty: vi.fn(),
  getSubcontractArchive: vi.fn(),
  getSubcontractContractTotals: vi.fn(),
  getSubcontractOverview: vi.fn(),
  getSubcontractStatistics: vi.fn(),
  listProjects: vi.fn(),
  listSubcontractCertificates: vi.fn(),
  listSubcontractChanges: vi.fn(),
  listSubcontractEntries: vi.fn(),
  listSubcontractEvaluations: vi.fn(),
  listSubcontractEvents: vi.fn(),
  listSubcontractExits: vi.fn(),
  listSubcontractIssueLinks: vi.fn(),
  listSubcontractItems: vi.fn(),
  listSubcontractLaborLinks: vi.fn(),
  listSubcontractMeasurements: vi.fn(),
  listSubcontractParties: vi.fn(),
  listSubcontractPayments: vi.fn(),
  listSubcontractRelations: vi.fn(),
  listSubcontractWarnings: vi.fn(),
  listSubcontractContracts: vi.fn(),
  reviewSubcontractChange: vi.fn(),
  reviewSubcontractMeasurement: vi.fn(),
  reviewSubcontractPayment: vi.fn(),
  verifySubcontractCertificate: vi.fn(),
}));

vi.mock("@/lib/api-client", () => ({
  ...apiMocks,
  describeApiError: (error: unknown) => ({
    title: "请求失败",
    description: error instanceof Error ? error.message : "未知错误",
  }),
}));

const SECTION_NAMES = [
  "分包总览",
  "单位档案",
  "资质证照",
  "合同管理",
  "清单管理",
  "变更与补充协议",
  "进退场与履约范围",
  "工程量申报",
  "审核与计量",
  "付款申请与应付台账",
  "履约预警与问题关联",
  "履约评价与档案",
] as const;

function envelope<T>(data: T) {
  return { data };
}

function createdEntity() {
  return { id: "created-1", code: "CREATED-001", status: "active", deleted: true };
}

function statusEvent(id: string) {
  return {
    id,
    action: "create",
    from_status: null,
    to_status: "draft",
    operator: "系统",
    note: "",
    reference: "",
    created_at: "2026-12-01 10:00:00",
  };
}

function mockSubcontractData(projectId: string) {
  const isSecond = projectId === "p2";
  const partyName = isSecond ? "乙单位" : "甲单位";
  const secondPartyName = isSecond ? "乙单位二" : "甲单位二";

  const parties = [
    {
      id: "party-1",
      project_id: projectId,
      code: "SUB-P-001",
      name: partyName,
      credit_code: "91310000MA1K000001",
      legal_representative: "张三",
      contact: "联系人甲",
      phone: "13800000001",
      qualification_level: "一级",
      qualification_expiry: "2027-12-31",
      address: "地址甲",
      status: "active",
      note: "",
      status_events: [],
      created_at: "2026-12-01 10:00:00",
      updated_at: "2026-12-01 10:00:00",
    },
    {
      id: "party-2",
      project_id: projectId,
      code: "SUB-P-002",
      name: secondPartyName,
      credit_code: "91310000MA1K000002",
      legal_representative: "李四",
      contact: "联系人乙",
      phone: "13800000002",
      qualification_level: "二级",
      qualification_expiry: "2027-11-30",
      address: "地址乙",
      status: "active",
      note: "",
      status_events: [],
      created_at: "2026-12-01 10:00:00",
      updated_at: "2026-12-01 10:00:00",
    },
  ];

  const contracts = [
    {
      id: "contract-1",
      project_id: projectId,
      party_id: "party-1",
      code: "SUB-C-001",
      name: "主体施工分包合同",
      scope: "主体施工",
      pricing_method: "unit_price",
      status: "draft",
      tax_rate: "0.09",
      amount_ex_tax: "1000000.00",
      tax_amount: "90000.00",
      amount_incl_tax: "1090000.00",
      planned_start: "2026-12-01",
      planned_end: "2027-06-30",
      terms: [],
      note: "",
      version: 1,
      status_events: [],
      created_at: "2026-12-01 10:00:00",
      updated_at: "2026-12-01 10:00:00",
      archived_at: null,
    },
  ];

  const measurements = [
    {
      id: "measure-1",
      project_id: projectId,
      contract_id: "contract-1",
      item_id: "item-1",
      code: "SUB-M-001",
      period: "2026-12",
      declared_quantity: "10",
      reviewed_quantity: "0",
      confirmed_quantity: "0",
      unit_price: "320.00",
      declared_amount_ex_tax: "3200.00",
      confirmed_amount_ex_tax: "0.00",
      confirmed_tax_amount: "0.00",
      confirmed_amount_incl_tax: "0.00",
      status: "submitted",
      correction_of: null,
      over_contract_exception: false,
      exception_reason: "",
      note: "",
      reviewer: "",
      review_note: "",
      status_events: [],
      created_at: "2026-12-01 10:00:00",
      updated_at: "2026-12-01 10:00:00",
    },
  ];

  return {
    overview: {
      project_id: projectId,
      party_count: 11,
      contract_count: 7,
      active_contract_count: 3,
      item_count: 13,
      on_site_party_count: 5,
      measurement_count: 17,
      confirmed_quantity_total: "19",
      payment_count: 23,
      paid_amount: "1000.00",
      payable_amount: isSecond ? "123.45" : "98765.43",
      warning_count: 29,
      evaluation_count: 31,
    },
    statistics: {
      project_id: projectId,
      month: "2026-12",
      party_count: 11,
      contract_summary: { contract_total: 37 },
      measurement_summary: { declared: 41 },
      payment_summary: { paid: 43 },
      evaluation_summary: { evaluated: 47 },
      party_performance: [],
      contract_performance: [],
    },
    warnings: [
      {
        id: "warning-1",
        project_id: projectId,
        kind: "contract_amount",
        level: "warning",
        title: "合同金额预警",
        message: "合同金额接近上限",
        party_id: "party-1",
        contract_id: "contract-1",
        related_id: "contract-1",
        due_date: "2026-12-31",
        created_at: "2026-12-01 10:00:00",
      },
    ],
    events: [statusEvent("event-1")],
    parties,
    certificates: [
      {
        id: "cert-1",
        project_id: projectId,
        party_id: "party-1",
        code: "SUB-CERT-001",
        name: "施工资质证照",
        certificate_no: "CERT-001",
        issued_at: "2025-01-01",
        expires_at: "2027-12-31",
        scope: "主体施工",
        status: "active",
        verify_result: "unverified",
        verified_at: null,
        verifier: "",
        note: "",
        status_events: [],
        created_at: "2026-12-01 10:00:00",
        updated_at: "2026-12-01 10:00:00",
      },
    ],
    contracts,
    totals: {
      contract_id: "contract-1",
      original_amount_ex_tax: "1000000.00",
      current_amount_ex_tax: "1000000.00",
      change_amount_ex_tax: "0.00",
      tax_rate: "0.09",
      tax_amount: "90000.00",
      amount_incl_tax: "1090000.00",
      confirmed_amount_ex_tax: "3200.00",
      confirmed_tax_amount: "288.00",
      confirmed_amount_incl_tax: "3488.00",
      paid_amount: "1000.00",
      payable_amount: "2488.00",
      remaining_amount: "997512.00",
    },
    items: [
      {
        id: "item-1",
        project_id: projectId,
        contract_id: "contract-1",
        code: "SUB-I-001",
        name: "混凝土浇筑",
        specification: "C30",
        unit: "m³",
        quantity: "100",
        unit_price: "320.00",
        amount_ex_tax: "32000.00",
        tax_rate: "0.09",
        tax_amount: "2880.00",
        amount_incl_tax: "34880.00",
        confirmed_quantity: "10",
        confirmed_amount_ex_tax: "3200.00",
        remaining_quantity: "90",
        effective_quantity: "100",
        note: "",
        created_at: "2026-12-01 10:00:00",
        updated_at: "2026-12-01 10:00:00",
      },
    ],
    changes: [
      {
        id: "change-1",
        project_id: projectId,
        contract_id: "contract-1",
        code: "SUB-CH-001",
        kind: "variation",
        title: "增加施工范围",
        reason: "设计调整",
        amount_delta_ex_tax: "10000.00",
        tax_delta: "900.00",
        amount_delta_incl_tax: "10900.00",
        original_amount_ex_tax: "1000000.00",
        new_amount_ex_tax: "1010000.00",
        status: "submitted",
        review_note: "",
        reviewer: "",
        reviewed_at: null,
        status_events: [],
        created_at: "2026-12-01 10:00:00",
        updated_at: "2026-12-01 10:00:00",
      },
    ],
    entries: [
      {
        id: "entry-1",
        project_id: projectId,
        party_id: "party-1",
        contract_id: "contract-1",
        code: "SUB-E-001",
        person_count: 10,
        entry_date: "2026-12-01",
        work_area: "一标段",
        scope: "主体施工",
        status: "draft",
        note: "",
        status_events: [],
        created_at: "2026-12-01 10:00:00",
        updated_at: "2026-12-01 10:00:00",
      },
    ],
    exits: [
      {
        id: "exit-1",
        project_id: projectId,
        party_id: "party-1",
        contract_id: "contract-1",
        code: "SUB-X-001",
        person_count: 5,
        exit_date: "2026-12-20",
        work_area: "一标段",
        reason: "阶段完工",
        status: "draft",
        note: "",
        status_events: [],
        created_at: "2026-12-01 10:00:00",
        updated_at: "2026-12-01 10:00:00",
      },
    ],
    measurements,
    payments: [
      {
        id: "payment-1",
        project_id: projectId,
        contract_id: "contract-1",
        code: "SUB-PAY-001",
        term_name: "进度款",
        amount: "50000.00",
        apply_date: "2026-12-01",
        applicant: "申请人甲",
        measurement_ids: ["measure-1"],
        retention_deduction: "0.00",
        bond_deduction: "0.00",
        advance_deduction: "0.00",
        other_deduction: "0.00",
        net_amount: "50000.00",
        status: "draft",
        reference: "",
        note: "",
        over_limit_exception: false,
        exception_reason: "",
        status_events: [],
        created_at: "2026-12-01 10:00:00",
        updated_at: "2026-12-01 10:00:00",
        paid_at: null,
      },
    ],
    relations: [
      {
        id: "relation-1",
        project_id: projectId,
        contract_id: "contract-1",
        code: "SUB-R-001",
        wbs_task_id: "wbs-1",
        wbs_task_code: "WBS-1",
        wbs_task_name: "主体结构",
        schedule_plan_id: "plan-1",
        schedule_plan_code: "PLAN-1",
        schedule_plan_name: "总进度计划",
        schedule_task_id: "task-1",
        schedule_task_name: "一层结构",
        planned_percent: 20,
        actual_percent: 10,
        description: "主体结构施工",
        note: "",
        created_at: "2026-12-01 10:00:00",
        updated_at: "2026-12-01 10:00:00",
      },
    ],
    issueLinks: [
      {
        id: "issue-link-1",
        project_id: projectId,
        contract_id: "contract-1",
        code: "SUB-IL-001",
        issue_kind: "quality",
        issue_id: "ISSUE-1",
        issue_code: "Q-001",
        issue_title: "质量问题",
        issue_status: "open",
        issue_severity: "medium",
        description: "质量问题关联",
        note: "",
        created_at: "2026-12-01 10:00:00",
      },
    ],
    laborLinks: [
      {
        id: "labor-link-1",
        project_id: projectId,
        contract_id: "contract-1",
        code: "SUB-LL-001",
        labor_team_id: "team-1",
        labor_team_name: "木工班组",
        labor_person_id: "person-1",
        labor_person_name: "王五",
        description: "劳务关联",
        note: "",
        idempotency_key: null,
        created_at: "2026-12-01 10:00:00",
      },
    ],
    evaluations: [
      {
        id: "eval-1",
        project_id: projectId,
        party_id: "party-1",
        contract_id: "contract-1",
        code: "SUB-EV-001",
        period: "2026-12",
        quality_score: 90,
        schedule_score: 88,
        safety_score: 92,
        cooperation_score: 86,
        total_score: "89.00",
        level: "优秀",
        status: "draft",
        reviewer: "",
        comment: "",
        improvement: "",
        status_events: [],
        created_at: "2026-12-01 10:00:00",
        updated_at: "2026-12-01 10:00:00",
      },
    ],
    archive: {
      party: parties[0],
      contracts,
      certificates: [],
      measurements,
      payments: [],
      evaluations: [],
      events: [statusEvent("archive-event-1")],
      performance: {
        party_id: "party-1",
        party_code: "SUB-P-001",
        party_name: partyName,
        contract_count: 1,
        active_contract_count: 0,
        contract_amount_ex_tax: "1000000.00",
        confirmed_amount_ex_tax: "3200.00",
        paid_amount: "1000.00",
        evaluation_count: 1,
        average_score: "89.00",
        warning_count: 1,
      },
    },
  };
}

function setProjectReadData(projectId: string) {
  const data = mockSubcontractData(projectId);

  apiMocks.getSubcontractOverview.mockResolvedValue(envelope(data.overview));
  apiMocks.getSubcontractStatistics.mockResolvedValue(envelope(data.statistics));
  apiMocks.listSubcontractWarnings.mockResolvedValue(envelope(data.warnings));
  apiMocks.listSubcontractEvents.mockResolvedValue(envelope(data.events));
  apiMocks.listSubcontractParties.mockResolvedValue(envelope(data.parties));
  apiMocks.listSubcontractCertificates.mockResolvedValue(envelope(data.certificates));
  apiMocks.listSubcontractContracts.mockResolvedValue(envelope(data.contracts));
  apiMocks.listSubcontractChanges.mockResolvedValue(envelope(data.changes));
  apiMocks.listSubcontractEntries.mockResolvedValue(envelope(data.entries));
  apiMocks.listSubcontractExits.mockResolvedValue(envelope(data.exits));
  apiMocks.listSubcontractMeasurements.mockResolvedValue(envelope(data.measurements));
  apiMocks.listSubcontractPayments.mockResolvedValue(envelope(data.payments));
  apiMocks.listSubcontractRelations.mockResolvedValue(envelope(data.relations));
  apiMocks.listSubcontractIssueLinks.mockResolvedValue(envelope(data.issueLinks));
  apiMocks.listSubcontractLaborLinks.mockResolvedValue(envelope(data.laborLinks));
  apiMocks.listSubcontractEvaluations.mockResolvedValue(envelope(data.evaluations));
  apiMocks.getSubcontractArchive.mockResolvedValue(envelope(data.archive));
  apiMocks.getSubcontractContractTotals.mockResolvedValue(envelope(data.totals));
  apiMocks.listSubcontractItems.mockResolvedValue(envelope(data.items));

  return data;
}

function setDefaults() {
  apiMocks.listProjects.mockResolvedValue(
    envelope([
      { id: "p1", code: "PRJ-001", name: "示例项目", status: "active" },
      { id: "p2", code: "PRJ-002", name: "第二个项目", status: "active" },
    ]),
  );
  setProjectReadData("p1");

  const writeMocks = [
    apiMocks.actionSubcontractEntry,
    apiMocks.actionSubcontractEvaluation,
    apiMocks.actionSubcontractExit,
    apiMocks.activateSubcontractContract,
    apiMocks.archiveSubcontractContract,
    apiMocks.correctSubcontractMeasurement,
    apiMocks.createSubcontractCertificate,
    apiMocks.createSubcontractChange,
    apiMocks.createSubcontractContract,
    apiMocks.createSubcontractEntry,
    apiMocks.createSubcontractEvaluation,
    apiMocks.createSubcontractExit,
    apiMocks.createSubcontractIssueLink,
    apiMocks.createSubcontractItem,
    apiMocks.createSubcontractLaborLink,
    apiMocks.createSubcontractMeasurement,
    apiMocks.createSubcontractParty,
    apiMocks.createSubcontractPayment,
    apiMocks.createSubcontractRelation,
    apiMocks.deleteSubcontractItem,
    apiMocks.disableSubcontractParty,
    apiMocks.reviewSubcontractChange,
    apiMocks.reviewSubcontractMeasurement,
    apiMocks.reviewSubcontractPayment,
    apiMocks.verifySubcontractCertificate,
  ];
  for (const mock of writeMocks) {
    mock.mockResolvedValue(createdEntity());
  }
}

async function renderLoaded() {
  render(<SubcontractWorkspace />);
  await waitFor(() => {
    expect(apiMocks.listProjects).toHaveBeenCalledWith({ page: 1, limit: 100 });
  });
  await screen.findByRole("tabpanel");
}

function openTab(name: string): HTMLElement {
  fireEvent.click(screen.getByRole("tab", { name }));
  return screen.getByRole("tabpanel");
}

function changeField(root: HTMLElement, label: string, value: string) {
  fireEvent.change(within(root).getByLabelText(label), { target: { value } });
}

/** 行内动作的无障碍名称是「动作-记录ID」，直接定位到目标记录。 */
function actionButton(root: HTMLElement, label: string, recordId: string): HTMLElement {
  return within(root).getByRole("button", { name: `${label}-${recordId}` });
}

function confirmDialog(confirmName = "确认") {
  const dialog = screen.getByTestId("confirm-dialog");
  fireEvent.click(within(dialog).getByRole("button", { name: confirmName }));
}

function callCount(mock: { mock: { calls: readonly unknown[] } }): number {
  return mock.mock.calls.length;
}

async function waitForReload(
  mock: { mock: { calls: readonly unknown[] } },
  previousCalls: number,
) {
  await waitFor(() => expect(callCount(mock)).toBeGreaterThan(previousCalls));
  await screen.findByRole("tabpanel");
}

describe("SubcontractWorkspace", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    setDefaults();
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("默认加载首个项目并展示 12 个分区标签与真实总览统计", async () => {
    await renderLoaded();

    expect(screen.getByRole("combobox", { name: "选择项目" })).toHaveValue("p1");
    expect(screen.getByLabelText("当前项目").textContent).toContain("示例项目");

    const tabs = within(screen.getByRole("tablist", { name: "分包管理分区" }))
      .getAllByRole("tab")
      .map((tab) => tab.textContent?.trim() ?? "");
    expect(tabs).toEqual([...SECTION_NAMES]);

    const overview = within(await screen.findByRole("tabpanel")).getByRole("region", {
      name: "分包总览",
    });
    expect(within(overview).getByText("11")).toBeTruthy();
    expect(within(overview).getByText("98765.43")).toBeTruthy();
    expect(within(overview).getByText("37")).toBeTruthy();
    expect(within(overview).getByText("41")).toBeTruthy();
    expect(within(overview).getByText("合同金额预警")).toBeTruthy();
  });

  it("切换项目时清空旧数据、回到总览并重新请求所有分包接口", async () => {
    await renderLoaded();
    openTab("单位档案");
    expect(within(screen.getByRole("tabpanel")).getByText("甲单位")).toBeTruthy();

    setProjectReadData("p2");
    vi.clearAllMocks();
    fireEvent.change(screen.getByRole("combobox", { name: "选择项目" }), {
      target: { value: "p2" },
    });

    expect(screen.getByText("正在加载分包数据…")).toBeTruthy();
    expect(screen.queryByRole("tabpanel")).toBeNull();
    expect(screen.getByRole("tab", { name: "分包总览" }).getAttribute("aria-selected")).toBe("true");

    await waitFor(() => expect(apiMocks.getSubcontractOverview).toHaveBeenCalledWith("p2"));
    expect(apiMocks.getSubcontractStatistics).toHaveBeenCalledWith("p2");
    expect(apiMocks.listSubcontractWarnings).toHaveBeenCalledWith("p2");
    expect(apiMocks.listSubcontractEvents).toHaveBeenCalledWith("p2");
    expect(apiMocks.listSubcontractParties).toHaveBeenCalledWith("p2");
    expect(apiMocks.listSubcontractCertificates).toHaveBeenCalledWith("p2");
    expect(apiMocks.listSubcontractContracts).toHaveBeenCalledWith("p2");
    expect(apiMocks.listSubcontractChanges).toHaveBeenCalledWith("p2");
    expect(apiMocks.listSubcontractEntries).toHaveBeenCalledWith("p2");
    expect(apiMocks.listSubcontractExits).toHaveBeenCalledWith("p2");
    expect(apiMocks.listSubcontractMeasurements).toHaveBeenCalledWith("p2");
    expect(apiMocks.listSubcontractPayments).toHaveBeenCalledWith("p2");
    expect(apiMocks.listSubcontractRelations).toHaveBeenCalledWith("p2");
    expect(apiMocks.listSubcontractIssueLinks).toHaveBeenCalledWith("p2");
    expect(apiMocks.listSubcontractLaborLinks).toHaveBeenCalledWith("p2");
    expect(apiMocks.listSubcontractEvaluations).toHaveBeenCalledWith("p2");
    expect(apiMocks.getSubcontractArchive).toHaveBeenCalledWith("p2", "party-1");
    expect(apiMocks.getSubcontractContractTotals).toHaveBeenCalledWith("p2", "contract-1");
    expect(apiMocks.listSubcontractItems).toHaveBeenCalledWith("p2", "contract-1");

    await screen.findByRole("tabpanel");
    expect(screen.queryByText("甲单位")).toBeNull();
    expect(within(openTab("单位档案")).getByText("乙单位")).toBeTruthy();
  });

  it("列表接口失败时显示错误，重试后重新载入数据", async () => {
    apiMocks.listSubcontractParties.mockRejectedValueOnce(new Error("boom"));

    render(<SubcontractWorkspace />);
    expect(await screen.findByText(/分包数据加载失败/)).toBeTruthy();
    expect(screen.queryByRole("tabpanel")).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "重试" }));

    expect(await screen.findByRole("tabpanel")).toBeTruthy();
    expect(screen.queryByText(/分包数据加载失败/)).toBeNull();
    expect(within(screen.getByRole("tabpanel")).getByText("11")).toBeTruthy();
  });

  it("分包单位创建携带表单参数并在成功后刷新列表", async () => {
    const before = callCount(apiMocks.listSubcontractParties);
    await renderLoaded();
    const panel = openTab("单位档案");
    const form = within(panel).getByRole("form", { name: "单位档案新增表单" });

    changeField(form, "单位名称", "新分包单位");
    changeField(form, "统一社会信用代码", "91310000MA1K999999");
    changeField(form, "联系人", "新联系人");
    fireEvent.click(within(form).getByRole("button", { name: "新增单位档案" }));

    await waitFor(() => {
      expect(apiMocks.createSubcontractParty).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({
          name: "新分包单位",
          credit_code: "91310000MA1K999999",
          contact: "新联系人",
        }),
      );
    });
    await waitForReload(apiMocks.listSubcontractParties, before);
    expect(await screen.findByText("单位档案已创建")).toBeTruthy();
  });

  it("单位停用有二次确认，取消不发请求而确认调用停用接口", async () => {
    await renderLoaded();
    const panel = openTab("单位档案");
    const disableButton = actionButton(panel, "停用", "party-1");

    fireEvent.click(disableButton);
    fireEvent.click(
      within(screen.getByTestId("confirm-dialog")).getByRole("button", { name: "取消" }),
    );
    expect(apiMocks.disableSubcontractParty).not.toHaveBeenCalled();

    fireEvent.click(disableButton);
    confirmDialog("确认执行");

    await waitFor(() => {
      expect(apiMocks.disableSubcontractParty).toHaveBeenCalledWith("p1", "party-1", {
        note: "停用分包单位",
      });
    });
  });

  it("资质创建与核验分别调用对应接口且参数正确", async () => {
    const before = callCount(apiMocks.listSubcontractCertificates);
    await renderLoaded();
    const panel = openTab("资质证照");
    const form = within(panel).getByRole("form", { name: "资质证照新增表单" });

    changeField(form, "分包单位", "party-1");
    changeField(form, "证照名称", "新增资质");
    changeField(form, "证照编号", "CERT-002");
    changeField(form, "发证日期", "2026-01-01");
    changeField(form, "有效期至", "2028-01-01");
    fireEvent.click(within(form).getByRole("button", { name: "新增资质证照" }));

    await waitFor(() => {
      expect(apiMocks.createSubcontractCertificate).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({
          party_id: "party-1",
          name: "新增资质",
          certificate_no: "CERT-002",
          issued_at: "2026-01-01",
          expires_at: "2028-01-01",
        }),
      );
    });
    await waitForReload(apiMocks.listSubcontractCertificates, before);

    const certificatePanel = openTab("资质证照");
    fireEvent.click(actionButton(certificatePanel, "核验通过", "cert-1"));
    confirmDialog();

    await waitFor(() => {
      expect(apiMocks.verifySubcontractCertificate).toHaveBeenCalledWith("p1", "cert-1", {
        result: "verified",
        verifier: "当前用户",
        note: "证照核验通过",
      });
    });
  });

  it("合同创建、生效和归档请求参数正确", async () => {
    const before = callCount(apiMocks.listSubcontractContracts);
    await renderLoaded();
    const panel = openTab("合同管理");
    const form = within(panel).getByRole("form", { name: "合同管理新增表单" });

    changeField(form, "合同名称", "新增分包合同");
    changeField(form, "税率", "0.09");
    changeField(form, "不含税金额", "200000");
    fireEvent.click(within(form).getByRole("button", { name: "新增合同管理" }));

    await waitFor(() => {
      expect(apiMocks.createSubcontractContract).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({
          party_id: "party-1",
          name: "新增分包合同",
          pricing_method: "unit_price",
          tax_rate: "0.09",
          amount_ex_tax: "200000",
        }),
      );
    });
    await waitForReload(apiMocks.listSubcontractContracts, before);

    let contractPanel = openTab("合同管理");
    let beforeAction = callCount(apiMocks.listSubcontractContracts);
    fireEvent.click(actionButton(contractPanel, "生效", "contract-1"));
    confirmDialog();
    await waitFor(() => {
      expect(apiMocks.activateSubcontractContract).toHaveBeenCalledWith("p1", "contract-1", {
        note: "合同生效",
      });
    });
    await waitForReload(apiMocks.listSubcontractContracts, beforeAction);

    contractPanel = openTab("合同管理");
    beforeAction = callCount(apiMocks.listSubcontractContracts);
    fireEvent.click(actionButton(contractPanel, "归档", "contract-1"));
    confirmDialog("确认执行");
    await waitFor(() => {
      expect(apiMocks.archiveSubcontractContract).toHaveBeenCalledWith("p1", "contract-1", {
        note: "合同归档",
      });
    });
    await waitForReload(apiMocks.listSubcontractContracts, beforeAction);
  });

  it("清单创建携带 contract_id，删除有二次确认", async () => {
    const before = callCount(apiMocks.listSubcontractItems);
    await renderLoaded();
    const panel = openTab("清单管理");
    const form = within(panel).getByRole("form", { name: "清单管理新增表单" });

    changeField(form, "清单名称", "新增清单");
    changeField(form, "单位", "m³");
    changeField(form, "清单数量", "12");
    changeField(form, "综合单价", "320");
    fireEvent.click(within(form).getByRole("button", { name: "新增清单管理" }));

    await waitFor(() => {
      expect(apiMocks.createSubcontractItem).toHaveBeenCalledWith(
        "p1",
        "contract-1",
        expect.objectContaining({
          name: "新增清单",
          unit: "m³",
          quantity: "12",
          unit_price: "320",
        }),
      );
    });
    await waitForReload(apiMocks.listSubcontractItems, before);

    const itemPanel = openTab("清单管理");
    fireEvent.click(actionButton(itemPanel, "删除", "item-1"));
    confirmDialog("确认执行");

    await waitFor(() => {
      expect(apiMocks.deleteSubcontractItem).toHaveBeenCalledWith("p1", "contract-1", "item-1");
    });
  });

  it("变更创建与审批请求参数正确", async () => {
    const before = callCount(apiMocks.listSubcontractChanges);
    await renderLoaded();
    const panel = openTab("变更与补充协议");
    const form = within(panel).getByRole("form", { name: "变更与补充协议新增表单" });

    changeField(form, "变更标题", "新增变更");
    changeField(form, "不含税金额增减", "1000");
    fireEvent.click(within(form).getByRole("button", { name: "新增变更与补充协议" }));

    await waitFor(() => {
      expect(apiMocks.createSubcontractChange).toHaveBeenCalledWith(
        "p1",
        "contract-1",
        expect.objectContaining({
          kind: "variation",
          title: "新增变更",
          amount_delta_ex_tax: "1000",
        }),
      );
    });
    await waitForReload(apiMocks.listSubcontractChanges, before);

    const changePanel = openTab("变更与补充协议");
    fireEvent.click(actionButton(changePanel, "批准", "change-1"));
    confirmDialog();

    await waitFor(() => {
      expect(apiMocks.reviewSubcontractChange).toHaveBeenCalledWith("p1", "change-1", {
        action: "approve",
        comment: "变更已批准",
        reviewer: "当前用户",
      });
    });
  });

  it("进退场与履约范围分区的进场、退场和关联请求参数正确", async () => {
    let before = callCount(apiMocks.listSubcontractEntries);
    await renderLoaded();
    const panel = openTab("进退场与履约范围");
    const entryRegion = within(panel).getByRole("region", { name: "人员进场" });
    const entryForm = within(entryRegion).getByRole("form", { name: "人员进场新增表单" });

    changeField(entryForm, "进场人数", "12");
    fireEvent.click(within(entryForm).getByRole("button", { name: "新增进场记录" }));
    await waitFor(() => {
      expect(apiMocks.createSubcontractEntry).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({
          party_id: "party-1",
          contract_id: "contract-1",
          person_count: 12,
          entry_date: expect.any(String),
        }),
      );
    });
    await waitForReload(apiMocks.listSubcontractEntries, before);

    before = callCount(apiMocks.listSubcontractEntries);
    const entryPanel = openTab("进退场与履约范围");
    const entry = within(entryPanel).getByRole("region", { name: "人员进场" });
    fireEvent.click(actionButton(entry, "确认进场", "entry-1"));
    confirmDialog();
    await waitFor(() => {
      expect(apiMocks.actionSubcontractEntry).toHaveBeenCalledWith(
        "p1",
        "entry-1",
        expect.objectContaining({ action: "confirm", note: "确认进场进场记录" }),
      );
    });
    await waitForReload(apiMocks.listSubcontractEntries, before);

    before = callCount(apiMocks.listSubcontractExits);
    const exitPanel = openTab("进退场与履约范围");
    const exit = within(exitPanel).getByRole("region", { name: "人员退场" });
    fireEvent.click(actionButton(exit, "批准", "exit-1"));
    confirmDialog();
    await waitFor(() => {
      expect(apiMocks.actionSubcontractExit).toHaveBeenCalledWith(
        "p1",
        "exit-1",
        expect.objectContaining({ action: "approve" }),
      );
    });
    await waitForReload(apiMocks.listSubcontractExits, before);

    before = callCount(apiMocks.listSubcontractRelations);
    const relationPanel = openTab("进退场与履约范围");
    const relation = within(relationPanel).getByRole("region", { name: "履约范围关联" });
    const relationForm = within(relation).getByRole("form", { name: "履约范围关联新增表单" });
    changeField(relationForm, "WBS 任务 ID", "wbs-2");
    changeField(relationForm, "计划完成率", "30");
    fireEvent.click(within(relationForm).getByRole("button", { name: "新增履约范围" }));
    await waitFor(() => {
      expect(apiMocks.createSubcontractRelation).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({
          contract_id: "contract-1",
          wbs_task_id: "wbs-2",
          planned_percent: 30,
        }),
      );
    });
    await waitForReload(apiMocks.listSubcontractRelations, before);
  });

  it("工程量申报、审核、确认与更正请求参数正确", async () => {
    let before = callCount(apiMocks.listSubcontractMeasurements);
    await renderLoaded();
    const declarePanel = openTab("工程量申报");
    const form = within(declarePanel).getByRole("form", { name: "工程量申报新增表单" });

    changeField(form, "清单条目", "item-1");
    changeField(form, "申报工程量", "10");
    fireEvent.click(within(form).getByRole("button", { name: "新增工程量申报" }));

    await waitFor(() => {
      expect(apiMocks.createSubcontractMeasurement).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({
          contract_id: "contract-1",
          item_id: "item-1",
          declared_quantity: "10",
          period: expect.any(String),
        }),
      );
    });
    await waitForReload(apiMocks.listSubcontractMeasurements, before);

    before = callCount(apiMocks.listSubcontractMeasurements);
    let reviewPanel = openTab("审核与计量");
    fireEvent.click(actionButton(reviewPanel, "审核", "measure-1"));
    let dialog = screen.getByTestId("confirm-dialog");
    changeField(dialog, "审核工程量", "9");
    changeField(dialog, "审核意见", "复核完成");
    confirmDialog();
    await waitFor(() => {
      expect(apiMocks.reviewSubcontractMeasurement).toHaveBeenCalledWith(
        "p1",
        "measure-1",
        expect.objectContaining({
          action: "review",
          reviewed_quantity: "9",
          reviewer: "当前用户",
          comment: "复核完成",
        }),
      );
    });
    await waitForReload(apiMocks.listSubcontractMeasurements, before);

    before = callCount(apiMocks.listSubcontractMeasurements);
    reviewPanel = openTab("审核与计量");
    fireEvent.click(actionButton(reviewPanel, "确认计量", "measure-1"));
    dialog = screen.getByTestId("confirm-dialog");
    changeField(dialog, "确认工程量", "9.5");
    changeField(dialog, "确认意见", "同意计量");
    confirmDialog();
    await waitFor(() => {
      expect(apiMocks.reviewSubcontractMeasurement).toHaveBeenCalledWith(
        "p1",
        "measure-1",
        expect.objectContaining({
          action: "confirm",
          reviewed_quantity: "9.5",
          comment: "同意计量",
        }),
      );
    });
    await waitForReload(apiMocks.listSubcontractMeasurements, before);

    before = callCount(apiMocks.listSubcontractMeasurements);
    reviewPanel = openTab("审核与计量");
    fireEvent.click(actionButton(reviewPanel, "更正", "measure-1"));
    dialog = screen.getByTestId("confirm-dialog");
    changeField(dialog, "更正后工程量", "8.5");
    changeField(dialog, "更正原因", "现场修正");
    confirmDialog("确认执行");
    await waitFor(() => {
      expect(apiMocks.correctSubcontractMeasurement).toHaveBeenCalledWith("p1", "measure-1", {
        correction_quantity: "8.5",
        reason: "现场修正",
        operator: "当前用户",
      });
    });
    await waitForReload(apiMocks.listSubcontractMeasurements, before);
  });

  it("付款申请创建与审批请求参数正确，并展示应付金额", async () => {
    const before = callCount(apiMocks.listSubcontractPayments);
    await renderLoaded();
    let panel = openTab("付款申请与应付台账");
    expect(within(panel).getByText(/当前项目应付金额：98765\.43/)).toBeTruthy();
    const form = within(panel).getByRole("form", { name: "付款申请与应付台账新增表单" });

    changeField(form, "付款条款", "进度款");
    changeField(form, "申请金额", "60000");
    fireEvent.click(within(form).getByRole("button", { name: "新增付款申请" }));

    await waitFor(() => {
      expect(apiMocks.createSubcontractPayment).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({
          contract_id: "contract-1",
          term_name: "进度款",
          amount: "60000",
        }),
      );
    });
    await waitForReload(apiMocks.listSubcontractPayments, before);

    panel = openTab("付款申请与应付台账");
    fireEvent.click(actionButton(panel, "批准", "payment-1"));
    confirmDialog();

    await waitFor(() => {
      expect(apiMocks.reviewSubcontractPayment).toHaveBeenCalledWith("p1", "payment-1", {
        action: "approve",
        comment: "",
        reference: undefined,
        operator: "当前用户",
      });
    });
  });

  it("履约评价、问题关联、劳务关联与档案读取通过组件触发正确请求", async () => {
    let before = callCount(apiMocks.listSubcontractEvaluations);
    await renderLoaded();
    let panel = openTab("履约评价与档案");
    expect(apiMocks.getSubcontractArchive).toHaveBeenCalledWith("p1", "party-1");
    const form = within(panel).getByRole("form", { name: "履约评价新增表单" });

    changeField(form, "质量得分", "90");
    changeField(form, "进度得分", "88");
    changeField(form, "安全得分", "92");
    changeField(form, "配合得分", "86");
    fireEvent.click(within(form).getByRole("button", { name: "新增履约评价" }));

    await waitFor(() => {
      expect(apiMocks.createSubcontractEvaluation).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({
          party_id: "party-1",
          contract_id: "contract-1",
          quality_score: 90,
          schedule_score: 88,
          safety_score: 92,
          cooperation_score: 86,
        }),
      );
    });
    await waitForReload(apiMocks.listSubcontractEvaluations, before);

    before = callCount(apiMocks.listSubcontractEvaluations);
    panel = openTab("履约评价与档案");
    fireEvent.click(actionButton(panel, "批准", "eval-1"));
    confirmDialog();
    await waitFor(() => {
      expect(apiMocks.actionSubcontractEvaluation).toHaveBeenCalledWith("p1", "eval-1", {
        action: "approve",
        reviewer: "当前用户",
        comment: "批准履约评价",
      });
    });
    await waitForReload(apiMocks.listSubcontractEvaluations, before);

    before = callCount(apiMocks.listSubcontractIssueLinks);
    panel = openTab("履约预警与问题关联");
    const issueRegion = within(panel).getByRole("region", { name: "质量问题关联" });
    const issueForm = within(issueRegion).getByRole("form", { name: "质量问题关联新增表单" });
    changeField(issueForm, "问题 ID", "ISSUE-2");
    fireEvent.click(within(issueForm).getByRole("button", { name: "新增问题关联" }));
    await waitFor(() => {
      expect(apiMocks.createSubcontractIssueLink).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({
          contract_id: "contract-1",
          issue_kind: "quality",
          issue_id: "ISSUE-2",
        }),
      );
    });
    await waitForReload(apiMocks.listSubcontractIssueLinks, before);

    before = callCount(apiMocks.listSubcontractLaborLinks);
    panel = openTab("履约预警与问题关联");
    const laborRegion = within(panel).getByRole("region", { name: "劳务关联" });
    const laborForm = within(laborRegion).getByRole("form", { name: "劳务关联新增表单" });
    changeField(laborForm, "劳务班组 ID", "team-2");
    changeField(laborForm, "劳务人员 ID", "person-2");
    fireEvent.click(within(laborForm).getByRole("button", { name: "新增劳务关联" }));
    await waitFor(() => {
      expect(apiMocks.createSubcontractLaborLink).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({
          contract_id: "contract-1",
          labor_team_id: "team-2",
          labor_person_id: "person-2",
        }),
      );
    });
    await waitForReload(apiMocks.listSubcontractLaborLinks, before);

    panel = openTab("履约评价与档案");
    fireEvent.change(within(panel).getByLabelText("选择档案单位"), {
      target: { value: "party-2" },
    });
    await waitFor(() => {
      expect(apiMocks.getSubcontractArchive).toHaveBeenCalledWith("p1", "party-2");
    });
  });

  it("写操作提交中禁用按钮且重复点击只发送一次请求", async () => {
    apiMocks.createSubcontractParty.mockImplementation(() => new Promise<never>(() => {}));
    await renderLoaded();
    const panel = openTab("单位档案");
    const form = within(panel).getByRole("form", { name: "单位档案新增表单" });

    changeField(form, "单位名称", "重复提交单位");
    const submitButton = within(form).getByRole("button", { name: "新增单位档案" });
    fireEvent.click(submitButton);
    fireEvent.click(submitButton);

    expect(apiMocks.createSubcontractParty).toHaveBeenCalledTimes(1);
    expect(submitButton).toBeDisabled();
    expect(submitButton.textContent).toContain("提交中…");
  });
});
