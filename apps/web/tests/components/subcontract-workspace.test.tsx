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
  convertSubcontractPaymentToCost: vi.fn(),
  listSubcontractCostConversions: vi.fn(),
  listSubcontractCostPreview: vi.fn(),
  deleteSubcontractItem: vi.fn(),
  disableSubcontractParty: vi.fn(),
  getSubcontractArchive: vi.fn(),
  getSubcontractContractTotals: vi.fn(),
  getSubcontractPaymentEvidence: vi.fn(),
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
  // 来源施工日志下拉框：随项目加载，默认空列表。
  listSiteLogs: vi.fn(),
  listSubcontractWarnings: vi.fn(),
  listSubcontractContracts: vi.fn(),
  reviewSubcontractChange: vi.fn(),
  reviewSubcontractMeasurement: vi.fn(),
  reviewSubcontractPayment: vi.fn(),
  updateSubcontractParty: vi.fn(),
  verifySubcontractCertificate: vi.fn(),
}));

vi.mock("@/lib/api-client", () => ({
  ...apiMocks,
  describeApiError: (error: unknown) => ({
    title: "请求失败",
    description: error instanceof Error ? error.message : "未知错误",
  }),
}));

// 履约范围分区的「来源施工日志」下拉框通过 site-log-api 加载当前项目日志，
// 本文件不验证该联动，这里返回空列表即可。
vi.mock("@/lib/site-log-api", () => ({
  // 履约范围分区的「来源施工日志」下拉框数据源；本文件不验证联动，统一返回空列表。
  listSiteLogs: apiMocks.listSiteLogs,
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

/** 付款计量依据追溯默认夹具：一条已确认计量作为依据。 */
function paymentEvidence(
  paymentId: string,
  override: Record<string, unknown> = {},
) {
  return {
    payment_id: paymentId,
    payment_code: "SUB-PAY-001",
    project_id: "p1",
    contract_id: "contract-1",
    contract_code: "SUB-C-001",
    contract_name: "主体施工分包合同",
    party_name: "华建分包",
    term_name: "进度款",
    amount: "50000.00",
    net_amount: "48000.00",
    status: "draft",
    apply_date: "2026-12-01",
    measurement_count: 1,
    confirmed_basis_count: 1,
    unresolved_count: 0,
    correction_count: 0,
    has_confirmed_basis: true,
    source_linked: true,
    measurements: [
      {
        measurement_id: "measurement-1",
        measurement_code: "SUB-M-001",
        contract_id: "contract-1",
        item_id: "item-1",
        item_code: "BOQ-001",
        item_name: "土方开挖",
        unit: "m3",
        wbs_task_id: "wbs-1",
        period: "2026-11",
        declared_date: "2026-11-30",
        declared_quantity: "100.000",
        reviewed_quantity: "100.000",
        confirmed_quantity: "100.000",
        confirmed_amount: "50000.00",
        status: "confirmed",
        is_confirmed_basis: true,
        correction_of: null,
        correction_of_code: "",
        is_correction: false,
        resolved: true,
        note: "",
      },
    ],
    traceability: "付款申请关联 1 条计量记录，其中 1 条为已确认计量依据",
    ...override,
  };
}

function createdEntity() {
  return { id: "created-1", code: "CREATED-001", status: "active", deleted: true };
}

/** 分包付款转成本预览行：默认一条可转换的已登记支付付款。 */
function costPreviewRow(
  paymentId: string,
  override: Record<string, unknown> = {},
) {
  return {
    payment_id: paymentId,
    payment_code: `SUB-PAY-${paymentId}`,
    contract_id: "contract-1",
    contract_code: "SUB-C-001",
    contract_name: "主体施工分包合同",
    party_name: "华建分包",
    term_name: "进度款",
    payment_amount: "50000.00",
    retention_deduction: "2000.00",
    bond_deduction: "0.00",
    advance_deduction: "0.00",
    other_deduction: "0.00",
    deduction_total: "2000.00",
    net_amount: "48000.00",
    payment_status: "paid",
    payment_status_label: "已登记支付",
    paid_at: "2026-12-10T08:00:00+00:00",
    spent_on: "2026-12-10",
    status: "convertible",
    status_label: "可转换",
    convertible: true,
    converted: false,
    source_changed: false,
    reason: "",
    expected_expense_amount: "48000.00",
    conversion_id: null,
    expense_id: null,
    expense_code: null,
    expense_status: null,
    subject_id: "subject-subcontract",
    subject_code: "05",
    subject_name: "专业分包费",
    converted_at: null,
    ...override,
  };
}

function costConversionSummary(
  rows: Record<string, unknown>[],
  override: Record<string, unknown> = {},
) {
  return {
    rows,
    convertible_count: rows.filter((row) => row.status === "convertible").length,
    converted_count: rows.filter((row) => row.converted).length,
    source_changed_count: rows.filter((row) => row.source_changed).length,
    not_convertible_count: rows.filter((row) => row.status === "not_convertible").length,
    convertible_amount: "48000.00",
    subcontract_subject_id: "subject-subcontract",
    subcontract_subject_code: "05",
    subcontract_subject_name: "专业分包费",
    subcontract_subject_missing_reason: "",
    amount_rule: "专业分包费成本草稿金额 = 付款登记支付净额 net_amount",
    date_rule: "成本归属日期 spent_on = paid_at.date()",
    boundary: "paid 仅为系统内部登记支付状态，不代表银行实际到账",
    ...override,
  };
}

function costConversionRecord(
  paymentId: string,
  override: Record<string, unknown> = {},
) {
  return {
    id: `conversion-${paymentId}`,
    project_id: "p1",
    request_id: "request-1",
    payment_id: paymentId,
    payment_code: `SUB-PAY-${paymentId}`,
    payment_status: "paid",
    contract_id: "contract-1",
    contract_code: "SUB-C-001",
    contract_name: "主体施工分包合同",
    party_id: "party-1",
    party_name: "华建分包",
    term_name: "进度款",
    amount: "50000.00",
    retention_deduction: "2000.00",
    bond_deduction: "0.00",
    advance_deduction: "0.00",
    other_deduction: "0.00",
    net_amount: "48000.00",
    paid_at: "2026-12-10T08:00:00+00:00",
    payment_reference: "BANK-REF-001",
    measurement_ids: ["measurement-1"],
    spent_on: "2026-12-10",
    expense_id: "expense-1",
    expense_code: "EXP-20261210-0001",
    expense_status: "draft",
    subject_id: "subject-subcontract",
    subject_code: "05",
    subject_name: "专业分包费",
    source_fingerprint: "fingerprint-1",
    source_changed: false,
    note: "",
    created_at: "2026-12-10T09:00:00+00:00",
    ...override,
  };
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
      legal_representative: "王建国",
      party_type: "专业分包",
      contact: "联系人甲",
      phone: "13800000001",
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
      legal_representative: "李建华",
      party_type: "劳务分包",
      contact: "联系人乙",
      phone: "13800000002",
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
      contract_type: "专业分包",
      scope: "主体施工",
      work_area: "一标段",
      pricing_method: "unit_price",
      status: "draft",
      signed_date: "2026-11-01",
      tax_rate: "0.09",
      amount_ex_tax: "1000000.00",
      tax_amount: "90000.00",
      amount_incl_tax: "1090000.00",
      planned_start: "2026-12-01",
      planned_end: "2027-06-30",
      payment_terms: [],
      quality_requirement: "",
      safety_requirement: "",
      duration_requirement: "",
      retention_ratio: "0.05",
      note: "",
      status_events: [],
      created_at: "2026-12-01 10:00:00",
      updated_at: "2026-12-01 10:00:00",
    },
  ];

  const measurements = [
    {
      id: "measure-1",
      project_id: projectId,
      contract_id: "contract-1",
      item_id: "item-1",
      item_code: "SUB-I-001",
      item_name: "混凝土浇筑",
      code: "SUB-M-001",
      period: "2026-12",
      declared_quantity: "10",
      reviewed_quantity: "0",
      confirmed_quantity: "0",
      unit: "m³",
      unit_price: "320.00",
      declared_date: "2026-12-01",
      reporter: "申报人甲",
      confirmed_amount: "0.00",
      status: "submitted",
      correction_of: null,
      over_contract: false,
      note: "",
      reviewer: "",
      review_comment: "",
      reviewed_at: null,
      status_events: [],
      created_at: "2026-12-01 10:00:00",
      updated_at: "2026-12-01 10:00:00",
    },
    {
      id: "measure-2",
      project_id: projectId,
      contract_id: "contract-1",
      item_id: "item-1",
      item_code: "SUB-I-001",
      item_name: "混凝土浇筑",
      code: "SUB-M-002",
      period: "2026-12",
      declared_quantity: "8",
      reviewed_quantity: "8",
      confirmed_quantity: "8",
      unit: "m³",
      unit_price: "320.00",
      declared_date: "2026-12-02",
      reporter: "申报人甲",
      confirmed_amount: "2560.00",
      status: "confirmed",
      correction_of: null,
      over_contract: false,
      note: "",
      reviewer: "审核人",
      review_comment: "",
      reviewed_at: "2026-12-03 10:00:00",
      status_events: [],
      created_at: "2026-12-02 10:00:00",
      updated_at: "2026-12-03 10:00:00",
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
        type: "contract_amount",
        level: "warning",
        message: "合同金额接近上限",
        party_code: "SUB-P-001",
        contract_code: "SUB-C-001",
        source_type: "contract",
        source_id: "contract-1",
        source_code: "SUB-C-001",
        detail: {},
      },
    ],
    events: [statusEvent("event-1")],
    parties,
    certificates: [
      {
        id: "cert-1",
        project_id: projectId,
        party_id: "party-1",
        party_name: partyName,
        code: "SUB-CERT-001",
        name: "施工资质证照",
        certificate_no: "CERT-001",
        level: "一级",
        valid_from: "2025-01-01",
        valid_to: "2027-12-31",
        verify_status: "unverified",
        verify_events: [],
        note: "",
        idempotency_key: null,
        status_events: [],
        created_at: "2026-12-01 10:00:00",
        updated_at: "2026-12-01 10:00:00",
      },
    ],
    contracts,
    totals: {
      contract_id: "contract-1",
      amount_ex_tax: "1000000.00",
      tax_amount: "90000.00",
      amount_incl_tax: "1090000.00",
      approved_change_amount: "0.00",
      effective_amount_ex_tax: "1000000.00",
      effective_tax_amount: "90000.00",
      effective_amount_incl_tax: "1090000.00",
      confirmed_measurement_amount: "3200.00",
      approved_payment_amount: "1000.00",
      paid_amount: "1000.00",
      unpaid_amount: "2200.00",
      remaining_payable: "996800.00",
      retention_amount: "0.00",
      advance_amount: "0.00",
      payment_usage_ratio: "0.00",
      amount_usage_ratio: "0.00",
    },
    items: [
      {
        id: "item-1",
        project_id: projectId,
        contract_id: "contract-1",
        code: "SUB-I-001",
        name: "混凝土浇筑",
        unit: "m³",
        quantity: "100",
        unit_price: "320.00",
        amount: "32000.00",
        location: "一层",
        work_area: "一标段",
        scope_description: "结构浇筑",
        confirmed_quantity: "10",
        confirmed_amount: "3200.00",
        approved_quantity_adjustment: "0",
        effective_quantity: "100",
        remaining_quantity: "90",
        over_contract: false,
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
        reason: "设计调整",
        scope_change: "增加二层",
        amount_delta: "10000.00",
        amount_before_ex_tax: "1000000.00",
        amount_after_ex_tax: "1010000.00",
        status: "submitted",
        approval_history: [],
        idempotency_key: null,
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
        party_name: partyName,
        contract_id: "contract-1",
        code: "SUB-E-001",
        planned_date: "2026-12-01",
        actual_date: null,
        work_area: "一标段",
        scope: "主体施工",
        site_manager: "现场经理甲",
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
        party_name: partyName,
        entry_id: "entry-1",
        code: "SUB-X-001",
        planned_date: "2026-12-20",
        actual_date: null,
        reason: "阶段完工",
        status: "draft",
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
        amount: "50000.00",
        requested_date: "2026-12-01",
        status: "draft",
        payment_reference: "",
        note: "",
        review_comment: "",
        reviewer: "",
        reviewed_at: null,
        status_events: [],
        created_at: "2026-12-01 10:00:00",
        updated_at: "2026-12-01 10:00:00",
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
        schedule_task_code: "TASK-1",
        schedule_task_name: "一层结构",
        schedule_planned_percent: "20.00",
        schedule_actual_percent: "10.00",
        description: "主体结构施工",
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
        contract_id: "contract-1",
        party_name: partyName,
        code: "SUB-EV-001",
        period: "2026-12",
        quality_score: 90,
        schedule_score: 88,
        safety_score: 92,
        management_score: 86,
        overall_score: "89.00",
        evaluator: "项目经理甲",
        status: "draft",
        comment: "",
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
  apiMocks.listSiteLogs.mockResolvedValue(envelope({ items: [] }));
  apiMocks.listProjects.mockResolvedValue(
    envelope([
      { id: "p1", code: "PRJ-001", name: "示例项目", status: "active" },
      { id: "p2", code: "PRJ-002", name: "第二个项目", status: "active" },
    ]),
  );
  setProjectReadData("p1");
  apiMocks.getSubcontractPaymentEvidence.mockResolvedValue(envelope(paymentEvidence("payment-1")));
  apiMocks.listSubcontractCostPreview.mockResolvedValue(envelope(costConversionSummary([])));
  apiMocks.listSubcontractCostConversions.mockResolvedValue(envelope([]));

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
    expect(within(overview).getByText("合同金额接近上限")).toBeTruthy();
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
    changeField(form, "法定代表人", "王建国");
    changeField(form, "联系人", "新联系人");
    fireEvent.click(within(form).getByRole("button", { name: "新增单位档案" }));

    await waitFor(() => {
      expect(apiMocks.createSubcontractParty).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({
          name: "新分包单位",
          credit_code: "91310000MA1K999999",
          legal_representative: "王建国",
          contact: "新联系人",
        }),
      );
    });
    await waitForReload(apiMocks.listSubcontractParties, before);
    expect(await screen.findByText("单位档案已创建")).toBeTruthy();
  });

  it("单位编辑表单回填法定代表人，保存后重新加载显示更新值", async () => {
    const data = mockSubcontractData("p1");
    const updatedParty = { ...data.parties[0], legal_representative: "王建国改" };
    // 首次（初始加载）返回原数据；编辑保存触发的重载返回更新后的法定代表人
    apiMocks.listSubcontractParties
      .mockResolvedValueOnce(envelope(data.parties))
      .mockResolvedValue(envelope([updatedParty, data.parties[1]]));
    apiMocks.updateSubcontractParty.mockResolvedValue(createdEntity());

    await renderLoaded();
    const panel = openTab("单位档案");

    // 列表展示法定代表人
    expect(within(panel).getByText("王建国")).toBeTruthy();

    // 点击编辑，表单回填原值
    fireEvent.click(within(panel).getByRole("button", { name: "编辑-party-1" }));
    const editForm = within(panel).getByRole("form", { name: "单位档案编辑表单" });
    expect(within(editForm).getByLabelText("法定代表人")).toHaveValue("王建国");

    // 修改并保存
    changeField(editForm, "法定代表人", "王建国改");
    fireEvent.click(within(editForm).getByRole("button", { name: "保存修改" }));

    await waitFor(() => {
      expect(apiMocks.updateSubcontractParty).toHaveBeenCalledWith(
        "p1",
        "party-1",
        expect.objectContaining({ legal_representative: "王建国改" }),
      );
    });

    // 保存成功后重新加载并显示更新值
    await waitFor(() => {
      expect(within(screen.getByRole("tabpanel")).getByText("王建国改")).toBeTruthy();
    });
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
    changeField(form, "有效期自", "2026-01-01");
    changeField(form, "有效期至", "2028-01-01");
    fireEvent.click(within(form).getByRole("button", { name: "新增资质证照" }));

    await waitFor(() => {
      expect(apiMocks.createSubcontractCertificate).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({
          party_id: "party-1",
          name: "新增资质",
          certificate_no: "CERT-002",
          valid_from: "2026-01-01",
          valid_to: "2028-01-01",
        }),
      );
    });
    await waitForReload(apiMocks.listSubcontractCertificates, before);

    const certificatePanel = openTab("资质证照");
    fireEvent.click(actionButton(certificatePanel, "核验通过", "cert-1"));
    confirmDialog();

    await waitFor(() => {
      expect(apiMocks.verifySubcontractCertificate).toHaveBeenCalledWith("p1", "cert-1", {
        verify_status: "verified",
        operator: "当前用户",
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

    changeField(form, "变更原因", "新增变更");
    changeField(form, "不含税金额增减", "1000");
    fireEvent.click(within(form).getByRole("button", { name: "新增变更与补充协议" }));

    await waitFor(() => {
      expect(apiMocks.createSubcontractChange).toHaveBeenCalledWith(
        "p1",
        "contract-1",
        expect.objectContaining({
          kind: "variation",
          reason: "新增变更",
          amount_delta: "1000",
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
        operator: "当前用户",
      });
    });
  });

  it("进退场与履约范围分区的进场、退场和关联请求参数正确", async () => {
    let before = callCount(apiMocks.listSubcontractEntries);
    await renderLoaded();
    const panel = openTab("进退场与履约范围");
    const entryRegion = within(panel).getByRole("region", { name: "人员进场" });
    const entryForm = within(entryRegion).getByRole("form", { name: "人员进场新增表单" });

    changeField(entryForm, "计划进场日期", "2026-12-05");
    fireEvent.click(within(entryForm).getByRole("button", { name: "新增进场记录" }));
    await waitFor(() => {
      expect(apiMocks.createSubcontractEntry).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({
          party_id: "party-1",
          contract_id: "contract-1",
          planned_date: "2026-12-05",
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
    fireEvent.click(within(relationForm).getByRole("button", { name: "新增履约范围" }));
    await waitFor(() => {
      expect(apiMocks.createSubcontractRelation).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({
          contract_id: "contract-1",
          wbs_task_id: "wbs-2",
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
          operator: "当前用户",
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
    changeField(form, "管理得分", "86");
    fireEvent.click(within(form).getByRole("button", { name: "新增履约评价" }));

    await waitFor(() => {
      expect(apiMocks.createSubcontractEvaluation).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({
          contract_id: "contract-1",
          quality_score: 90,
          schedule_score: 88,
          safety_score: 92,
          management_score: 86,
        }),
      );
    });
    await waitForReload(apiMocks.listSubcontractEvaluations, before);

    before = callCount(apiMocks.listSubcontractEvaluations);
    panel = openTab("履约评价与档案");
    fireEvent.click(actionButton(panel, "提交", "eval-1"));
    confirmDialog();
    await waitFor(() => {
      expect(apiMocks.actionSubcontractEvaluation).toHaveBeenCalledWith("p1", "eval-1", {
        action: "submit",
        operator: "当前用户",
        comment: "提交履约评价",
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

  it("选择付款申请后展示计量依据追溯（合同、清单、WBS、期间、已确认）", async () => {
    await renderLoaded();
    const panel = openTab("付款申请与应付台账");
    const select = within(panel).getByLabelText("选择付款申请");
    fireEvent.change(select, { target: { value: "payment-1" } });

    const region = within(panel).getByRole("region", { name: "付款计量依据追溯" });
    await waitFor(() =>
      expect(region.textContent ?? "").toContain("SUB-M-001"),
    );
    const text = region.textContent ?? "";
    expect(text).toContain("SUB-C-001");
    expect(text).toContain("主体施工分包合同");
    expect(text).toContain("华建分包");
    expect(text).toContain("BOQ-001");
    expect(text).toContain("土方开挖");
    expect(text).toContain("wbs-1");
    expect(text).toContain("2026-11");
    expect(text).toContain("50000.00");
    expect(text).toContain("已确认计量依据");
    expect(apiMocks.getSubcontractPaymentEvidence).toHaveBeenCalledWith("p1", "payment-1");
  });

  it("付款计量依据追溯只读，不提供编辑或审批入口", async () => {
    await renderLoaded();
    const panel = openTab("付款申请与应付台账");
    fireEvent.change(within(panel).getByLabelText("选择付款申请"), {
      target: { value: "payment-1" },
    });
    const region = within(panel).getByRole("region", { name: "付款计量依据追溯" });
    await waitFor(() => expect(region.textContent ?? "").toContain("SUB-M-001"));
    expect(within(region).queryByRole("button", { name: /批准|驳回|确认支付/ })).toBeNull();
    expect(within(region).queryByRole("form")).toBeNull();
  });

  it("未关联来源时展示“来源未关联”", async () => {
    apiMocks.getSubcontractPaymentEvidence.mockResolvedValue(
      envelope(
        paymentEvidence("payment-1", {
          measurement_count: 0,
          confirmed_basis_count: 0,
          has_confirmed_basis: false,
          source_linked: false,
          measurements: [],
          traceability: "付款申请未登记来源计量记录，来源未关联",
        }),
      ),
    );
    await renderLoaded();
    const panel = openTab("付款申请与应付台账");
    fireEvent.change(within(panel).getByLabelText("选择付款申请"), {
      target: { value: "payment-1" },
    });
    const region = within(panel).getByRole("region", { name: "付款计量依据追溯" });
    await waitFor(() => expect(region.textContent ?? "").toContain("来源未关联"));
  });

  it("计量未确认时展示为非已确认依据", async () => {
    apiMocks.getSubcontractPaymentEvidence.mockResolvedValue(
      envelope(
        paymentEvidence("payment-1", {
          confirmed_basis_count: 0,
          has_confirmed_basis: false,
          traceability: "付款申请已登记来源计量记录，但其中没有已确认计量",
          measurements: [
            {
              ...paymentEvidence("payment-1").measurements[0],
              status: "submitted",
              is_confirmed_basis: false,
              confirmed_quantity: "0.000",
              confirmed_amount: "0.00",
            },
          ],
        }),
      ),
    );
    await renderLoaded();
    const panel = openTab("付款申请与应付台账");
    fireEvent.change(within(panel).getByLabelText("选择付款申请"), {
      target: { value: "payment-1" },
    });
    const region = within(panel).getByRole("region", { name: "付款计量依据追溯" });
    await waitFor(() => expect(region.textContent ?? "").toContain("SUB-M-001"));
    const text = region.textContent ?? "";
    expect(text).toContain("非已确认依据");
    expect(text).toContain("未确认");
    expect(text).toContain("尚无已确认计量");
  });

  it("更正计量展示来源关联", async () => {
    apiMocks.getSubcontractPaymentEvidence.mockResolvedValue(
      envelope(
        paymentEvidence("payment-1", {
          measurement_count: 2,
          correction_count: 1,
          traceability: "存在 1 条更正计量记录，需结合原记录核对",
          measurements: [
            ...paymentEvidence("payment-1").measurements,
            {
              ...paymentEvidence("payment-1").measurements[0],
              measurement_id: "measurement-2",
              measurement_code: "SUB-M-002",
              is_correction: true,
              correction_of: "measurement-1",
              correction_of_code: "SUB-M-001",
            },
          ],
        }),
      ),
    );
    await renderLoaded();
    const panel = openTab("付款申请与应付台账");
    fireEvent.change(within(panel).getByLabelText("选择付款申请"), {
      target: { value: "payment-1" },
    });
    const region = within(panel).getByRole("region", { name: "付款计量依据追溯" });
    await waitFor(() => expect(region.textContent ?? "").toContain("SUB-M-002"));
    expect(region.textContent ?? "").toContain("更正｜来源 SUB-M-001");
  });

  it("无法核实来源时明确标记", async () => {
    apiMocks.getSubcontractPaymentEvidence.mockResolvedValue(
      envelope(
        paymentEvidence("payment-1", {
          unresolved_count: 1,
          measurements: [
            {
              ...paymentEvidence("payment-1").measurements[0],
              measurement_id: "sms_missing",
              measurement_code: "",
              status: "unresolved",
              is_confirmed_basis: false,
              resolved: false,
              note: "来源计量记录不存在，无法核实",
            },
          ],
        }),
      ),
    );
    await renderLoaded();
    const panel = openTab("付款申请与应付台账");
    fireEvent.change(within(panel).getByLabelText("选择付款申请"), {
      target: { value: "payment-1" },
    });
    const region = within(panel).getByRole("region", { name: "付款计量依据追溯" });
    await waitFor(() => expect(region.textContent ?? "").toContain("无法核实"));
    expect(region.textContent ?? "").toContain("来源计量记录不存在");
  });

  it("未选择付款申请时提示选择", async () => {
    await renderLoaded();
    const panel = openTab("付款申请与应付台账");
    const region = within(panel).getByRole("region", { name: "付款计量依据追溯" });
    expect(region.textContent ?? "").toContain("请选择付款申请查看计量依据追溯");
  });

  it("查询失败时展示错误与重试，重试后成功", async () => {
    apiMocks.getSubcontractPaymentEvidence.mockRejectedValueOnce(new Error("追溯查询失败"));
    await renderLoaded();
    const panel = openTab("付款申请与应付台账");
    fireEvent.change(within(panel).getByLabelText("选择付款申请"), {
      target: { value: "payment-1" },
    });
    const region = within(panel).getByRole("region", { name: "付款计量依据追溯" });
    expect(await within(region).findByText(/追溯查询失败/)).toBeInTheDocument();

    apiMocks.getSubcontractPaymentEvidence.mockResolvedValue(
      envelope(paymentEvidence("payment-1")),
    );
    fireEvent.click(within(region).getByRole("button", { name: "重试查询付款计量依据" }));
    await waitFor(() => expect(region.textContent ?? "").toContain("SUB-M-001"));
  });

  it("付款切换时迟到响应不覆盖当前选择", async () => {
    // 第一次查询挂起，第二次立即返回；释放第一次后不应覆盖第二次结果
    const data = setProjectReadData("p1");
    apiMocks.listSubcontractPayments.mockResolvedValue(
      envelope([
        ...data.payments,
        {
          ...data.payments[0],
          id: "payment-2",
          code: "SUB-PAY-002",
        },
      ]),
    );
    let releaseFirst: (() => void) | undefined;
    apiMocks.getSubcontractPaymentEvidence
      .mockImplementationOnce(
        () =>
          new Promise((resolve) => {
            releaseFirst = () =>
              resolve(envelope(paymentEvidence("payment-1")));
          }),
      )
      .mockResolvedValueOnce(
        envelope(
          paymentEvidence("payment-2", {
            payment_id: "payment-2",
            measurement_count: 0,
            confirmed_basis_count: 0,
            has_confirmed_basis: false,
            source_linked: false,
            measurements: [],
            traceability: "付款申请未登记来源计量记录，来源未关联",
          }),
        ),
      );
    await renderLoaded();
    const panel = openTab("付款申请与应付台账");
    const select = within(panel).getByLabelText("选择付款申请");
    fireEvent.change(select, { target: { value: "payment-1" } });
    fireEvent.change(select, { target: { value: "payment-2" } });
    const region = within(panel).getByRole("region", { name: "付款计量依据追溯" });
    await waitFor(() => expect(region.textContent ?? "").toContain("来源未关联"));
    releaseFirst?.();
    await waitFor(() => expect(region.textContent ?? "").not.toContain("SUB-M-001"));
  });

  it("项目切换时清空付款计量依据选择", async () => {
    await renderLoaded();
    const panel = openTab("付款申请与应付台账");
    fireEvent.change(within(panel).getByLabelText("选择付款申请"), {
      target: { value: "payment-1" },
    });
    const region = within(panel).getByRole("region", { name: "付款计量依据追溯" });
    await waitFor(() => expect(region.textContent ?? "").toContain("SUB-M-001"));

    setProjectReadData("p2");
    fireEvent.change(screen.getByLabelText("选择项目"), { target: { value: "p2" } });
    await waitFor(() => expect(apiMocks.getSubcontractOverview).toHaveBeenCalledWith("p2"));
    const nextPanel = openTab("付款申请与应付台账");
    const next = within(nextPanel).getByRole("region", { name: "付款计量依据追溯" });
    expect(next.textContent ?? "").not.toContain("SUB-M-001");
    expect(next.textContent ?? "").toContain("请选择付款申请查看计量依据追溯");
  });

  it("付款表单只展示当前合同下已确认计量，未确认记录不可选", async () => {
    await renderLoaded();
    const panel = openTab("付款申请与应付台账");
    const form = within(panel).getByRole("form", { name: "付款申请与应付台账新增表单" });
    const fieldset = within(form).getByRole("group", { name: "计量依据（本合同已确认计量）" });
    expect(within(fieldset).getByLabelText("计量依据-SUB-M-002")).toBeInTheDocument();
    expect(within(fieldset).queryByLabelText("计量依据-SUB-M-001")).toBeNull();
  });

  it("支持选择多条计量依据并随创建请求传递 measurement_ids", async () => {
    const data = setProjectReadData("p1");
    apiMocks.listSubcontractMeasurements.mockResolvedValue(
      envelope([
        ...data.measurements,
        { ...data.measurements[1], id: "measure-3", code: "SUB-M-003" },
      ]),
    );
    await renderLoaded();
    const panel = openTab("付款申请与应付台账");
    const form = within(panel).getByRole("form", { name: "付款申请与应付台账新增表单" });
    const fieldset = within(form).getByRole("group", { name: "计量依据（本合同已确认计量）" });

    fireEvent.click(within(fieldset).getByLabelText("计量依据-SUB-M-002"));
    fireEvent.click(within(fieldset).getByLabelText("计量依据-SUB-M-003"));
    changeField(form, "付款条款", "进度款");
    changeField(form, "申请金额", "5000");
    fireEvent.click(within(form).getByRole("button", { name: "新增付款申请" }));

    await waitFor(() =>
      expect(apiMocks.createSubcontractPayment).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({
          contract_id: "contract-1",
          measurement_ids: ["measure-2", "measure-3"],
        }),
      ),
    );
  });

  it("未选择计量时仍可创建，并提示来源未关联", async () => {
    await renderLoaded();
    const panel = openTab("付款申请与应付台账");
    const form = within(panel).getByRole("form", { name: "付款申请与应付台账新增表单" });
    const fieldset = within(form).getByRole("group", { name: "计量依据（本合同已确认计量）" });
    expect(within(fieldset).getByText(/不会登记计量来源/)).toBeInTheDocument();

    changeField(form, "付款条款", "进度款");
    changeField(form, "申请金额", "3000");
    fireEvent.click(within(form).getByRole("button", { name: "新增付款申请" }));

    await waitFor(() =>
      expect(apiMocks.createSubcontractPayment).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({ measurement_ids: [] }),
      ),
    );
  });

  it("合同切换后清空不属于新合同的已选计量", async () => {
    const data = setProjectReadData("p1");
    const secondContract = {
      ...data.contracts[0],
      id: "contract-2",
      code: "SUB-C-002",
      name: "机电分包合同",
    };
    apiMocks.listSubcontractContracts.mockResolvedValue(
      envelope([...data.contracts, secondContract]),
    );
    await renderLoaded();
    const panel = openTab("付款申请与应付台账");
    const form = within(panel).getByRole("form", { name: "付款申请与应付台账新增表单" });
    fireEvent.click(within(form).getByLabelText("计量依据-SUB-M-002"));

    changeField(form, "合同", "contract-2");
    expect(
      within(form).queryByRole("checkbox", { name: "计量依据-SUB-M-002" }),
    ).toBeNull();
    changeField(form, "付款条款", "进度款");
    changeField(form, "申请金额", "1000");
    fireEvent.click(within(form).getByRole("button", { name: "新增付款申请" }));
    await waitFor(() =>
      expect(apiMocks.createSubcontractPayment).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({ contract_id: "contract-2", measurement_ids: [] }),
      ),
    );
  });

  it("合同切换后立即清空原合同选择，切回不恢复", async () => {
    const data = setProjectReadData("p1");
    const secondContract = {
      ...data.contracts[0],
      id: "contract-2",
      code: "SUB-C-002",
      name: "机电分包合同",
    };
    apiMocks.listSubcontractContracts.mockResolvedValue(
      envelope([...data.contracts, secondContract]),
    );
    apiMocks.listSubcontractMeasurements.mockResolvedValue(
      envelope([
        ...data.measurements,
        {
          ...data.measurements[1],
          id: "measure-b",
          contract_id: "contract-2",
          code: "SUB-M-B01",
        },
      ]),
    );
    await renderLoaded();
    const panel = openTab("付款申请与应付台账");
    const form = within(panel).getByRole("form", { name: "付款申请与应付台账新增表单" });

    fireEvent.click(within(form).getByLabelText("计量依据-SUB-M-002"));
    expect(within(form).getByLabelText("计量依据-SUB-M-002")).toBeChecked();

    changeField(form, "合同", "contract-2");
    expect(within(form).queryByLabelText("计量依据-SUB-M-002")).toBeNull();

    changeField(form, "合同", "contract-1");
    expect(within(form).getByLabelText("计量依据-SUB-M-002")).not.toBeChecked();
    expect(within(form).getByText(/不会登记计量来源/)).toBeInTheDocument();
  });

  it("合同 B 重新选择后提交只包含 B 的计量 ID", async () => {
    const data = setProjectReadData("p1");
    const secondContract = {
      ...data.contracts[0],
      id: "contract-2",
      code: "SUB-C-002",
      name: "机电分包合同",
    };
    apiMocks.listSubcontractContracts.mockResolvedValue(
      envelope([...data.contracts, secondContract]),
    );
    apiMocks.listSubcontractMeasurements.mockResolvedValue(
      envelope([
        ...data.measurements,
        {
          ...data.measurements[1],
          id: "measure-b",
          contract_id: "contract-2",
          code: "SUB-M-B01",
        },
      ]),
    );
    await renderLoaded();
    const panel = openTab("付款申请与应付台账");
    const form = within(panel).getByRole("form", { name: "付款申请与应付台账新增表单" });

    fireEvent.click(within(form).getByLabelText("计量依据-SUB-M-002"));
    changeField(form, "合同", "contract-2");
    const fieldset = within(form).getByRole("group", { name: "计量依据（本合同已确认计量）" });
    expect(within(fieldset).queryByLabelText("计量依据-SUB-M-002")).toBeNull();
    expect(within(fieldset).getByLabelText("计量依据-SUB-M-B01")).not.toBeChecked();

    fireEvent.click(within(fieldset).getByLabelText("计量依据-SUB-M-B01"));
    changeField(form, "付款条款", "进度款");
    changeField(form, "申请金额", "2560");
    fireEvent.click(within(form).getByRole("button", { name: "新增付款申请" }));

    await waitFor(() =>
      expect(apiMocks.createSubcontractPayment).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({ contract_id: "contract-2", measurement_ids: ["measure-b"] }),
      ),
    );
  });

  it("项目切换后清空付款表单已选计量依据", async () => {
    await renderLoaded();
    const panel = openTab("付款申请与应付台账");
    const form = within(panel).getByRole("form", { name: "付款申请与应付台账新增表单" });
    fireEvent.click(within(form).getByLabelText("计量依据-SUB-M-002"));
    expect(within(form).getByLabelText("计量依据-SUB-M-002")).toBeChecked();

    setProjectReadData("p2");
    apiMocks.getSubcontractOverview.mockClear();
    fireEvent.change(screen.getByLabelText("选择项目"), { target: { value: "p2" } });
    await waitFor(() => expect(apiMocks.getSubcontractOverview).toHaveBeenCalledWith("p2"));
    const nextPanel = openTab("付款申请与应付台账");
    const nextForm = within(nextPanel).getByRole("form", {
      name: "付款申请与应付台账新增表单",
    });
    // 新项目表单重新挂载：同编号计量不再处于已选状态，不会跨项目残留
    expect(within(nextForm).getByLabelText("计量依据-SUB-M-002")).not.toBeChecked();
    expect(within(nextForm).getByText(/不会登记计量来源/)).toBeInTheDocument();
  });

  it("创建成功后追溯面板展示所选计量记录", async () => {
    apiMocks.getSubcontractPaymentEvidence.mockResolvedValue(
      envelope(
        paymentEvidence("payment-1", {
          measurements: [
            {
              ...paymentEvidence("payment-1").measurements[0],
              measurement_id: "measure-2",
              measurement_code: "SUB-M-002",
              confirmed_amount: "2560.00",
            },
          ],
        }),
      ),
    );
    await renderLoaded();
    const panel = openTab("付款申请与应付台账");
    const form = within(panel).getByRole("form", { name: "付款申请与应付台账新增表单" });
    fireEvent.click(within(form).getByLabelText("计量依据-SUB-M-002"));
    changeField(form, "付款条款", "进度款");
    changeField(form, "申请金额", "2560");
    fireEvent.click(within(form).getByRole("button", { name: "新增付款申请" }));
    await waitFor(() =>
      expect(apiMocks.createSubcontractPayment).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({ measurement_ids: ["measure-2"] }),
      ),
    );

    fireEvent.change(within(panel).getByLabelText("选择付款申请"), {
      target: { value: "payment-1" },
    });
    const region = within(panel).getByRole("region", { name: "付款计量依据追溯" });
    await waitFor(() => expect(region.textContent ?? "").toContain("SUB-M-002"));
    expect(region.textContent ?? "").toContain("已确认计量依据");
  });

  it("分包付款转成本：只有 convertible 付款显示转为成本草稿按钮", async () => {
    apiMocks.listSubcontractCostPreview.mockResolvedValue(
      envelope(
        costConversionSummary([
          costPreviewRow("payment-1"),
          costPreviewRow("payment-2", {
            status: "not_convertible",
            status_label: "不可转换",
            convertible: false,
            payment_status: "approved",
            payment_status_label: "已批准",
            reason: "付款状态为已批准，只有已登记支付（paid）的付款可以转换专业分包费成本",
          }),
        ]),
      ),
    );
    await renderLoaded();
    const panel = openTab("付款申请与应付台账");
    const region = within(panel).getByRole("region", { name: "分包付款转成本" });
    await waitFor(() => expect(region.textContent ?? "").toContain("SUB-PAY-payment-1"));

    expect(within(region).getByRole("button", { name: "转为成本草稿-payment-1" })).toBeInTheDocument();
    expect(within(region).queryByRole("button", { name: "转为成本草稿-payment-2" })).toBeNull();
    expect(region.textContent ?? "").toContain(
      "只有已登记支付（paid）的付款可以转换专业分包费成本",
    );
    expect(region.textContent ?? "").toContain("不代表银行实际到账");
  });

  it("分包付款转成本：确认后请求只提交 payment_id、request_id、note", async () => {
    apiMocks.listSubcontractCostPreview.mockResolvedValue(
      envelope(costConversionSummary([costPreviewRow("payment-1")])),
    );
    apiMocks.convertSubcontractPaymentToCost.mockResolvedValue({
      record: costConversionRecord("payment-1"),
      idempotent_replay: false,
    });
    await renderLoaded();
    const panel = openTab("付款申请与应付台账");
    const region = within(panel).getByRole("region", { name: "分包付款转成本" });
    await waitFor(() => expect(region.textContent ?? "").toContain("SUB-PAY-payment-1"));

    fireEvent.click(within(region).getByRole("button", { name: "转为成本草稿-payment-1" }));
    const dialog = screen.getByTestId("confirm-dialog");
    const text = dialog.textContent ?? "";
    expect(text).toContain("SUB-PAY-payment-1");
    expect(text).toContain("48000.00");
    expect(text).toContain("专业分包费");
    expect(text).toContain("2026-12-10");
    expect(text).toContain("draft");
    expect(text).toContain("不代表银行到账");
    expect(text).toContain("不会自动确认");
    expect(apiMocks.convertSubcontractPaymentToCost).not.toHaveBeenCalled();

    confirmDialog("生成成本草稿");
    await waitFor(() => expect(apiMocks.convertSubcontractPaymentToCost).toHaveBeenCalledTimes(1));
    const [projectId, payload] = apiMocks.convertSubcontractPaymentToCost.mock.calls[0] as [
      string,
      Record<string, unknown>,
    ];
    expect(projectId).toBe("p1");
    expect(Object.keys(payload).sort()).toEqual(["payment_id", "request_id"]);
    expect(payload.payment_id).toBe("payment-1");
    expect(String(payload.request_id).length).toBeGreaterThan(0);
  });

  it("分包付款转成本：成功后展示成本草稿编号并刷新预览", async () => {
    const previewCalls = callCount(apiMocks.listSubcontractCostPreview);
    apiMocks.listSubcontractCostPreview.mockResolvedValueOnce(
      envelope(costConversionSummary([costPreviewRow("payment-1")])),
    );
    apiMocks.convertSubcontractPaymentToCost.mockResolvedValue({
      record: costConversionRecord("payment-1"),
      idempotent_replay: false,
    });
    apiMocks.listSubcontractCostPreview.mockResolvedValue(
      envelope(
        costConversionSummary([
          costPreviewRow("payment-1", {
            status: "already_converted",
            status_label: "已转换",
            convertible: false,
            converted: true,
            expense_code: "EXP-20261210-0001",
            expense_status: "draft",
          }),
        ]),
      ),
    );
    apiMocks.listSubcontractCostConversions.mockResolvedValue(
      envelope([costConversionRecord("payment-1")]),
    );
    await renderLoaded();
    const panel = openTab("付款申请与应付台账");
    const region = within(panel).getByRole("region", { name: "分包付款转成本" });
    await waitFor(() => expect(region.textContent ?? "").toContain("SUB-PAY-payment-1"));

    fireEvent.click(within(region).getByRole("button", { name: "转为成本草稿-payment-1" }));
    confirmDialog("生成成本草稿");

    await waitFor(() =>
      expect(callCount(apiMocks.listSubcontractCostPreview)).toBeGreaterThan(previewCalls),
    );
    await waitFor(() => expect(region.textContent ?? "").toContain("EXP-20261210-0001"));
    expect(region.textContent ?? "").toContain("需在成本模块确认");
    expect(within(region).queryByRole("button", { name: "转为成本草稿-payment-1" })).toBeNull();
  });

  it("分包付款转成本：转换提交中禁用按钮，重复点击只发送一次", async () => {
    apiMocks.listSubcontractCostPreview.mockResolvedValue(
      envelope(costConversionSummary([costPreviewRow("payment-1")])),
    );
    apiMocks.convertSubcontractPaymentToCost.mockImplementation(
      () => new Promise(() => undefined),
    );
    await renderLoaded();
    const panel = openTab("付款申请与应付台账");
    const region = within(panel).getByRole("region", { name: "分包付款转成本" });
    await waitFor(() => expect(region.textContent ?? "").toContain("SUB-PAY-payment-1"));

    fireEvent.click(within(region).getByRole("button", { name: "转为成本草稿-payment-1" }));
    confirmDialog("生成成本草稿");
    await waitFor(() => expect(apiMocks.convertSubcontractPaymentToCost).toHaveBeenCalledTimes(1));

    const button = within(region).getByRole("button", { name: "转为成本草稿-payment-1" });
    expect(button).toBeDisabled();
    fireEvent.click(button);
    expect(apiMocks.convertSubcontractPaymentToCost).toHaveBeenCalledTimes(1);
    expect(within(region).getByRole("button", { name: "转为成本草稿-payment-1" })).toHaveTextContent(
      "转换中…",
    );
  });

  it("分包付款转成本：转换失败展示错误，重试复用同一 request_id", async () => {
    apiMocks.listSubcontractCostPreview.mockResolvedValue(
      envelope(costConversionSummary([costPreviewRow("payment-1")])),
    );
    apiMocks.convertSubcontractPaymentToCost.mockRejectedValueOnce(
      new Error("网络中断"),
    );
    await renderLoaded();
    const panel = openTab("付款申请与应付台账");
    const region = within(panel).getByRole("region", { name: "分包付款转成本" });
    await waitFor(() => expect(region.textContent ?? "").toContain("SUB-PAY-payment-1"));

    fireEvent.click(within(region).getByRole("button", { name: "转为成本草稿-payment-1" }));
    confirmDialog("生成成本草稿");
    await waitFor(() => expect(within(region).getByText(/转换失败/)).toBeInTheDocument());

    apiMocks.convertSubcontractPaymentToCost.mockResolvedValue({
      record: costConversionRecord("payment-1"),
      idempotent_replay: false,
    });
    // 失败后确认弹窗保持打开，直接在同一弹窗上重试
    confirmDialog("生成成本草稿");
    await waitFor(() => expect(apiMocks.convertSubcontractPaymentToCost).toHaveBeenCalledTimes(2));
    const first = apiMocks.convertSubcontractPaymentToCost.mock.calls[0] as [string, { request_id: string }];
    const second = apiMocks.convertSubcontractPaymentToCost.mock.calls[1] as [string, { request_id: string }];
    expect(second[1].request_id).toBe(first[1].request_id);
  });

  it("分包付款转成本：来源已变更展示警告且不可再次转换", async () => {
    apiMocks.listSubcontractCostPreview.mockResolvedValue(
      envelope(
        costConversionSummary([
          costPreviewRow("payment-1", {
            status: "source_changed",
            status_label: "来源已变更",
            convertible: false,
            converted: true,
            source_changed: true,
            reason: "付款来源在转换后已被修改或撤销，请通过成本更正流程处理差异",
            expense_code: "EXP-20261210-0001",
          }),
        ]),
      ),
    );
    apiMocks.listSubcontractCostConversions.mockResolvedValue(
      envelope([costConversionRecord("payment-1", { source_changed: true })]),
    );
    await renderLoaded();
    const panel = openTab("付款申请与应付台账");
    const region = within(panel).getByRole("region", { name: "分包付款转成本" });
    await waitFor(() => expect(region.textContent ?? "").toContain("来源已变更"));

    expect(region.textContent ?? "").toContain("请通过成本更正流程处理差异");
    expect(region.textContent ?? "").toContain("来源已变更：1 条");
    expect(within(region).queryByRole("button", { name: "转为成本草稿-payment-1" })).toBeNull();
    expect(within(region).getByRole("note").textContent ?? "").toContain("不会被自动改写");
  });

  it("分包付款转成本：没有专业分包费科目时明确展示阻断原因", async () => {
    apiMocks.listSubcontractCostPreview.mockResolvedValue(
      envelope(
        costConversionSummary(
          [
            costPreviewRow("payment-1", {
              status: "not_convertible",
              status_label: "不可转换",
              convertible: false,
              reason: "项目尚未配置专业分包费科目（subject_type=subcontract），无法转换",
              subject_id: null,
              subject_code: null,
              subject_name: null,
            }),
          ],
          {
            subcontract_subject_id: null,
            subcontract_subject_code: null,
            subcontract_subject_name: null,
            subcontract_subject_missing_reason:
              "项目尚未配置专业分包费科目（subject_type=subcontract），无法转换",
          },
        ),
      ),
    );
    await renderLoaded();
    const panel = openTab("付款申请与应付台账");
    const region = within(panel).getByRole("region", { name: "分包付款转成本" });
    await waitFor(() => expect(region.textContent ?? "").toContain("已阻断"));

    expect(within(region).getByRole("alert").textContent ?? "").toContain(
      "项目尚未配置专业分包费科目",
    );
    expect(within(region).queryByRole("button", { name: "转为成本草稿-payment-1" })).toBeNull();
  });

  it("分包付款转成本：查询失败展示错误并可重试", async () => {
    apiMocks.listSubcontractCostPreview.mockRejectedValueOnce(new Error("预览接口异常"));
    await renderLoaded();
    const panel = openTab("付款申请与应付台账");
    const region = within(panel).getByRole("region", { name: "分包付款转成本" });
    await waitFor(() => expect(region.textContent ?? "").toContain("转换预览加载失败"));

    apiMocks.listSubcontractCostPreview.mockResolvedValue(
      envelope(costConversionSummary([costPreviewRow("payment-1")])),
    );
    fireEvent.click(within(region).getByRole("button", { name: "重试查询转换预览" }));
    await waitFor(() => expect(region.textContent ?? "").toContain("SUB-PAY-payment-1"));
    expect(within(region).queryByRole("alert")).toBeNull();
  });

  it("分包付款转成本：空状态提示无已登记支付付款", async () => {
    await renderLoaded();
    const panel = openTab("付款申请与应付台账");
    const region = within(panel).getByRole("region", { name: "分包付款转成本" });
    await waitFor(() =>
      expect(region.textContent ?? "").toContain("当前项目暂无可转换的分包付款"),
    );
  });

  it("分包付款转成本：项目切换清空旧数据，迟到响应不污染新项目", async () => {
    let resolveOld: (value: unknown) => void = () => undefined;
    apiMocks.listSubcontractCostPreview.mockImplementationOnce(
      () => new Promise((resolve) => (resolveOld = resolve)),
    );
    await renderLoaded();
    openTab("付款申请与应付台账");

    apiMocks.listSubcontractCostPreview.mockResolvedValue(
      envelope(
        costConversionSummary([
          costPreviewRow("payment-p2", { payment_code: "SUB-PAY-P2" }),
        ]),
      ),
    );
    fireEvent.change(screen.getByLabelText("选择项目"), { target: { value: "p2" } });
    await waitFor(() => expect(apiMocks.getSubcontractOverview).toHaveBeenCalledWith("p2"));
    const nextPanel = openTab("付款申请与应付台账");
    const next = within(nextPanel).getByRole("region", { name: "分包付款转成本" });
    await waitFor(() => expect(next.textContent ?? "").toContain("SUB-PAY-P2"));

    // p1 的迟到响应晚于 p2 返回，不得污染当前项目
    resolveOld(envelope(costConversionSummary([costPreviewRow("payment-p1", {
      payment_code: "SUB-PAY-P1",
    })])));
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(next.textContent ?? "").not.toContain("SUB-PAY-P1");
    expect(next.textContent ?? "").toContain("SUB-PAY-P2");
  });
});
