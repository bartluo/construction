import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";

import { ChangeWorkspace } from "@/app/(app)/changes/changes-workspace";

const changeMocks = vi.hoisted(() => ({
  changeAction: vi.fn(),
  completeImplementation: vi.fn(),
  costAction: vi.fn(),
  createAssessment: vi.fn(),
  createChangeRecord: vi.fn(),
  createCost: vi.fn(),
  createImpact: vi.fn(),
  createQuantity: vi.fn(),
  createVisitRecord: vi.fn(),
  getArchiveCheck: vi.fn(),
  getChangeDetail: vi.fn(),
  getChangeStatistics: vi.fn(),
  getChangeWarnings: vi.fn(),
  getImplementation: vi.fn(),
  listAssessments: vi.fn(),
  listChangeEvents: vi.fn(),
  listChangeRecords: vi.fn(),
  listCostLinks: vi.fn(),
  listCosts: vi.fn(),
  listImpacts: vi.fn(),
  listQuantities: vi.fn(),
  listVisitRecords: vi.fn(),
  quantityAction: vi.fn(),
  startImplementation: vi.fn(),
  updateChangeRecord: vi.fn(),
  updateImplementation: vi.fn(),
  updateVisitRecord: vi.fn(),
  visitAction: vi.fn(),
}));

const apiMocks = vi.hoisted(() => ({ listProjects: vi.fn() }));

vi.mock("@/lib/change-api", () => ({
  ...changeMocks,
  CHANGE_TYPE_OPTIONS: [{ value: "design", label: "设计变更" }],
  CHANGE_STATUS_OPTIONS: [{ value: "draft", label: "草稿" }],
  VISIT_STATUS_OPTIONS: [{ value: "draft", label: "草稿" }],
  URGENCY_OPTIONS: [
    { value: "normal", label: "一般" },
    { value: "urgent", label: "紧急" },
  ],
  RISK_OPTIONS: [{ value: "low", label: "低" }],
  ASSESSMENT_TYPE_OPTIONS: [{ value: "technical", label: "技术评估" }],
  EVENT_TYPE_OPTIONS: [{ value: "delay", label: "工期延误" }],
}));

vi.mock("@/lib/api-client", () => ({
  ...apiMocks,
  describeApiError: (error: unknown) => ({
    title: "请求失败",
    description: error instanceof Error ? error.message : "未知错误",
  }),
}));

const SECTION_NAMES = [
  "变更总览",
  "变更申请",
  "技术评估",
  "变更审批",
  "现场签证",
  "现场核实",
  "工程量确认",
  "费用测算",
  "进度影响",
  "变更实施",
  "关联资料与归档",
  "统计与预警",
] as const;

function envelope<T>(data: T) {
  return { data };
}

function changeRecord(projectId: string, overrides: Record<string, unknown> = {}) {
  const isSecond = projectId === "p2";
  return {
    id: isSecond ? "chg-2" : "chg-1",
    project_id: projectId,
    code: isSecond ? "BG-P2-001" : "BG-P1-001",
    title: isSecond ? "幕墙节点调整" : "桩基入岩深度调整",
    change_type: "design",
    wbs_task_id: null,
    wbs_task_code: "",
    wbs_task_name: "",
    schedule_plan_id: null,
    schedule_plan_code: "",
    contract_id: null,
    contract_code: "",
    subcontract_party_id: null,
    subcontract_party_code: "",
    subcontract_party_name: "",
    proposed_by_org: "设计院",
    proposer: "张工",
    proposed_on: "2026-12-01",
    reason: "地质条件变化",
    original_design: "原设计",
    revised_design: "新设计",
    scope: "桩基",
    affected_area: "A 区",
    planned_start_date: null,
    urgency: "normal",
    attachments: [],
    note: "",
    status: "draft",
    assessments: [],
    implemented: false,
    archived_at: null,
    created_at: "2026-12-01 10:00:00",
    updated_at: "2026-12-01 10:00:00",
    ...overrides,
  };
}

function visitRecord(projectId: string, overrides: Record<string, unknown> = {}) {
  const isSecond = projectId === "p2";
  return {
    id: isSecond ? "vis-2" : "vis-1",
    project_id: projectId,
    code: isSecond ? "QZ-P2-001" : "QZ-P1-001",
    event_date: "2026-12-02",
    event_location: isSecond ? "B 区" : "A 区基坑",
    event_type: "delay",
    event_description: "地下障碍物",
    responsible_party: "业主",
    change_id: null,
    change_code: "",
    contract_id: null,
    contract_code: "",
    subcontract_party_id: null,
    subcontract_party_code: "",
    subcontract_party_name: "",
    wbs_task_id: null,
    wbs_task_code: "",
    attachments: [{ document_id: "doc-1", document_code: "ZL-001", note: "现场照片" }],
    applicant_org: "总包",
    applicant: "李工",
    applied_on: "2026-12-02",
    verify_opinion: "",
    verifier: "",
    verified_on: null,
    review_opinion: "",
    reviewed_by: "",
    reviewed_at: null,
    status: "draft",
    archived_at: null,
    note: "",
    created_at: "2026-12-02 10:00:00",
    updated_at: "2026-12-02 10:00:00",
    ...overrides,
  };
}

function statistics() {
  return {
    total: 1,
    draft: 1,
    pending_approval: 0,
    approved: 0,
    implemented: 0,
    archived: 0,
    rejected: 0,
    increase_amount: "1000.00",
    decrease_amount: "0.00",
    approved_net_amount: "0.00",
    estimated_cost: "950.00",
    reviewed_cost: "0.00",
    confirmed_cost: "0.00",
    confirmed_visit_amount: "0.00",
    delay_days: 3,
    critical_path_count: 1,
    by_type: { design: 1 },
    by_contract: {},
    by_responsible_party: {},
    by_month: { "2026-12": 1 },
    visits: {
      total: 1,
      pending_verify: 0,
      pending_review: 0,
      pending_approval: 0,
      approved: 0,
      archived: 0,
      confirmed_amount: "0.00",
    },
  };
}

/** 按项目返回聚合数据，供项目切换断言使用。 */
function mockProjectData(projectId: string) {
  changeMocks.listChangeRecords.mockResolvedValue(envelope([changeRecord(projectId)]));
  // 关联工程资料摘要来自变更详情；默认无关联，专项测试单独注入。
  changeMocks.getChangeDetail.mockImplementation((_pid: string, changeId: string) =>
    Promise.resolve(
      envelope({
        change: { id: changeId },
        visits: [],
        assessments: [],
        quantities: [],
        costs: [],
        impacts: [],
        implementation: null,
        links: [],
        events: [],
        cost_links: [],
        documents: [],
      }),
    ),
  );
  changeMocks.listVisitRecords.mockResolvedValue(envelope([visitRecord(projectId)]));
  changeMocks.listQuantities.mockResolvedValue(envelope([]));
  changeMocks.listCosts.mockResolvedValue(envelope([]));
  changeMocks.listImpacts.mockResolvedValue(envelope([]));
  changeMocks.listChangeEvents.mockResolvedValue(
    envelope([
      {
        id: "ev-1",
        seq: 1,
        entity_type: "change",
        entity_id: projectId === "p2" ? "chg-2" : "chg-1",
        action: "create",
        from_status: null,
        to_status: "draft",
        operator: "演示用户",
        note: "",
        reason: "",
        created_at: "2026-12-01 10:00:00",
      },
    ]),
  );
  changeMocks.listCostLinks.mockResolvedValue(envelope([]));
  changeMocks.getChangeWarnings.mockResolvedValue(
    envelope([
      {
        kind: "missing_attachment",
        entity_type: "change",
        entity_id: projectId === "p2" ? "chg-2" : "chg-1",
        code: projectId === "p2" ? "BG-P2-001" : "BG-P1-001",
        title: "缺少附件",
        status: "draft",
        detail: "未关联设计变更文件",
        days_overdue: 0,
      },
    ]),
  );
  changeMocks.listAssessments.mockResolvedValue(
    envelope([
      {
        id: "asm-1",
        project_id: projectId,
        change_id: projectId === "p2" ? "chg-2" : "chg-1",
        assessment_type: "technical",
        conclusion: "可行",
        impact_description: "",
        risk_level: "low",
        recommendation: "",
        assessor: "王工",
        assessed_at: "2026-12-02 09:00:00",
        attachments: [],
        created_at: "2026-12-02 09:00:00",
      },
    ]),
  );
  changeMocks.getImplementation.mockResolvedValue(envelope(null));
  changeMocks.getChangeStatistics.mockResolvedValue(envelope(statistics()));
  changeMocks.getArchiveCheck.mockResolvedValue(
    envelope({
      change_id: "chg-1",
      ready: false,
      items: [{ key: "design", label: "设计变更文件", present: false, documents: [] }],
    }),
  );
}

async function renderWorkspace() {
  render(<ChangeWorkspace />);
  await screen.findByRole("tablist", { name: "变更签证管理分区" });
  await waitFor(() => expect(screen.queryByText("正在加载变更数据…")).toBeNull());
}

async function openSection(name: string) {
  fireEvent.click(screen.getByRole("tab", { name }));
  await waitFor(() =>
    expect(screen.getByRole("tab", { name })).toHaveAttribute("aria-selected", "true"),
  );
}

beforeEach(() => {
  Object.values(changeMocks).forEach((mock) => mock.mockReset());
  apiMocks.listProjects.mockReset();
  apiMocks.listProjects.mockResolvedValue(
    envelope([
      { id: "p1", name: "一号项目", code: "P1" },
      { id: "p2", name: "二号项目", code: "P2" },
    ]),
  );
  mockProjectData("p1");
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe("变更签证工作台", () => {
  it("渲染 12 个分区并默认展示变更总览", async () => {
    await renderWorkspace();
    const tabs = screen.getAllByRole("tab");
    expect(tabs.map((tab) => tab.textContent)).toEqual([...SECTION_NAMES]);
    expect(screen.getByRole("tab", { name: "变更总览" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    const panel = screen.getByRole("tabpanel");
    expect(within(panel).getByText(/变更 1 项/)).toBeTruthy();
    expect(within(panel).getByText("BG-P1-001")).toBeTruthy();
  });

  it("切换项目后清空并重新加载对应项目数据", async () => {
    await renderWorkspace();
    mockProjectData("p2");
    fireEvent.change(screen.getByLabelText("选择项目"), { target: { value: "p2" } });
    await waitFor(() => expect(screen.getByText("BG-P2-001")).toBeTruthy());
    expect(screen.queryByText("BG-P1-001")).toBeNull();
    expect(changeMocks.listChangeRecords).toHaveBeenCalledWith("p2", {
      page: 1,
      limit: 100,
    });
  });

  it("加载失败时展示错误并可重试", async () => {
    changeMocks.listChangeRecords.mockRejectedValueOnce(new Error("网络中断"));
    render(<ChangeWorkspace />);
    const alert = await screen.findByText(/变更数据加载失败/);
    expect(alert.textContent).toContain("网络中断");
    mockProjectData("p1");
    fireEvent.click(within(alert).getByRole("button", { name: "重试" }));
    await waitFor(() => expect(screen.getByText("BG-P1-001")).toBeTruthy());
  });

  it("新增变更成功后刷新数据且防重复提交", async () => {
    await renderWorkspace();
    await openSection("变更申请");

    let resolveCreate: (value: unknown) => void = () => undefined;
    changeMocks.createChangeRecord.mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveCreate = resolve;
        }),
    );

    fireEvent.change(screen.getByLabelText("变更编号"), { target: { value: "BG-P1-002" } });
    fireEvent.change(screen.getByLabelText("变更标题"), { target: { value: "新增变更" } });
    fireEvent.change(screen.getByLabelText("变更类型"), { target: { value: "design" } });
    fireEvent.change(screen.getByLabelText("提出日期"), { target: { value: "2026-12-05" } });
    fireEvent.change(screen.getByLabelText("变更原因"), { target: { value: "设计缺漏" } });

    const form = screen.getByRole("form", { name: "变更申请新增表单" });
    fireEvent.submit(form);
    fireEvent.submit(form);

    expect(changeMocks.createChangeRecord).toHaveBeenCalledTimes(1);
    expect(changeMocks.createChangeRecord).toHaveBeenCalledWith(
      "p1",
      expect.objectContaining({ code: "BG-P1-002", change_type: "design" }),
    );

    resolveCreate(envelope(changeRecord("p1")));
    await waitFor(() =>
      expect(changeMocks.listChangeRecords).toHaveBeenCalledTimes(2),
    );
  });

  it("草稿变更可编辑回填；非草稿不可编辑", async () => {
    changeMocks.listChangeRecords.mockResolvedValue(
      envelope([
        changeRecord("p1"),
        changeRecord("p1", { id: "chg-9", code: "BG-P1-009", status: "reviewing" }),
      ]),
    );
    await renderWorkspace();
    await openSection("变更申请");

    fireEvent.click(screen.getByRole("button", { name: "编辑-chg-1" }));
    expect(screen.getByRole("form", { name: "变更申请编辑表单" })).toBeTruthy();
    expect((screen.getByLabelText("变更编号") as HTMLInputElement).value).toBe("BG-P1-001");

    fireEvent.change(screen.getByLabelText("变更标题"), { target: { value: "标题已改" } });
    changeMocks.updateChangeRecord.mockResolvedValue(envelope(changeRecord("p1")));
    fireEvent.submit(screen.getByRole("form", { name: "变更申请编辑表单" }));
    await waitFor(() =>
      expect(changeMocks.updateChangeRecord).toHaveBeenCalledWith(
        "p1",
        "chg-1",
        expect.objectContaining({ title: "标题已改" }),
      ),
    );

    expect(screen.getByRole("button", { name: "编辑-chg-9" })).toBeDisabled();
  });

  it("变更审批提交动作校验意见并调用后端状态机", async () => {
    changeMocks.listChangeRecords.mockResolvedValue(
      envelope([changeRecord("p1", { status: "submitted" })]),
    );
    await renderWorkspace();
    await openSection("变更审批");

    fireEvent.click(screen.getByRole("button", { name: "退回-chg-1" }));
    const dialog = screen.getByRole("alertdialog");
    fireEvent.click(within(dialog).getByRole("button", { name: "确认" }));
    expect(within(dialog).getByRole("alert").textContent).toContain("请填写退回意见");
    expect(changeMocks.changeAction).not.toHaveBeenCalled();

    fireEvent.change(within(dialog).getByLabelText("退回意见"), { target: { value: "资料不全" } });
    fireEvent.change(within(dialog).getByLabelText("退回原因"), { target: { value: "评估缺失" } });
    changeMocks.changeAction.mockResolvedValue(envelope(changeRecord("p1")));
    fireEvent.click(within(dialog).getByRole("button", { name: "确认" }));
    await waitFor(() =>
      expect(changeMocks.changeAction).toHaveBeenCalledWith("p1", "chg-1", "reject", {
        note: "资料不全",
        reason: "评估缺失",
      }),
    );
  });

  it("撤回原因必填，填写后提交撤回动作", async () => {
    changeMocks.listChangeRecords.mockResolvedValue(
      envelope([changeRecord("p1", { status: "submitted" })]),
    );
    await renderWorkspace();
    await openSection("变更审批");

    fireEvent.click(screen.getByRole("button", { name: "撤回-chg-1" }));
    const dialog = screen.getByRole("alertdialog");
    fireEvent.click(within(dialog).getByRole("button", { name: "确认执行" }));
    expect(within(dialog).getByRole("alert").textContent).toContain("请填写撤回原因");

    fireEvent.change(within(dialog).getByLabelText("撤回原因"), {
      target: { value: "重复提出" },
    });
    changeMocks.changeAction.mockResolvedValue(envelope(changeRecord("p1")));
    fireEvent.click(within(dialog).getByRole("button", { name: "确认执行" }));
    await waitFor(() =>
      expect(changeMocks.changeAction).toHaveBeenCalledWith("p1", "chg-1", "withdraw", {
        reason: "重复提出",
      }),
    );
  });

  it("技术评估展示只追加的评估记录", async () => {
    await renderWorkspace();
    await openSection("技术评估");
    const panel = screen.getByRole("tabpanel");
    expect(within(panel).getByText("BG-P1-001")).toBeTruthy();
    expect(within(panel).getByText("可行")).toBeTruthy();
    expect(within(panel).getByText("王工")).toBeTruthy();
  });

  it("现场签证新增要求关联现场资料", async () => {
    await renderWorkspace();
    await openSection("现场签证");

    changeMocks.createVisitRecord.mockResolvedValue(envelope(visitRecord("p1")));
    fireEvent.change(screen.getByLabelText("签证编号"), { target: { value: "QZ-P1-002" } });
    fireEvent.change(screen.getByLabelText("现场事件日期"), { target: { value: "2026-12-03" } });
    fireEvent.change(screen.getByLabelText("事件发生地点"), { target: { value: "C 区" } });
    fireEvent.change(screen.getByLabelText("事件类型"), { target: { value: "delay" } });
    fireEvent.change(screen.getByLabelText("事件描述"), { target: { value: "停水停电" } });
    fireEvent.change(screen.getByLabelText("责任单位"), { target: { value: "业主" } });
    fireEvent.change(screen.getByLabelText("现场照片资料编号"), {
      target: { value: "doc-2" },
    });

    fireEvent.submit(screen.getByRole("form", { name: "现场签证新增表单" }));
    await waitFor(() =>
      expect(changeMocks.createVisitRecord).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({
          code: "QZ-P1-002",
          attachments: [{ document_id: "doc-2", note: "现场照片" }],
        }),
      ),
    );
  });

  it("现场核实填写核实意见后调用核实动作", async () => {
    changeMocks.listVisitRecords.mockResolvedValue(
      envelope([visitRecord("p1", { status: "submitted" })]),
    );
    await renderWorkspace();
    await openSection("现场核实");

    fireEvent.click(screen.getByRole("button", { name: "现场核实-vis-1" }));
    const dialog = screen.getByRole("alertdialog");
    fireEvent.change(within(dialog).getByLabelText("现场核实意见"), {
      target: { value: "情况属实" },
    });
    fireEvent.change(within(dialog).getByLabelText("核实人员"), { target: { value: "赵工" } });
    changeMocks.visitAction.mockResolvedValue(envelope(visitRecord("p1")));
    fireEvent.click(within(dialog).getByRole("button", { name: "确认" }));
    await waitFor(() =>
      expect(changeMocks.visitAction).toHaveBeenCalledWith("p1", "vis-1", "verify", {
        verify_opinion: "情况属实",
        verifier: "赵工",
        verified_on: "",
      }),
    );
  });

  it("工程量按明细文本登记，合价由后端计算", async () => {
    await renderWorkspace();
    await openSection("工程量确认");

    changeMocks.createQuantity.mockResolvedValue(envelope({}));
    fireEvent.change(screen.getByLabelText("关联变更 ID（与签证二选一）"), {
      target: { value: "chg-1" },
    });
    fireEvent.change(screen.getByLabelText("工程量明细（编码|名称|单位|数量|单价）"), {
      target: { value: "Q1|土方开挖|m3|12.345|520.50" },
    });
    fireEvent.submit(screen.getByRole("form", { name: "工程量确认新增表单" }));
    await waitFor(() =>
      expect(changeMocks.createQuantity).toHaveBeenCalledWith("p1", {
        change_id: "chg-1",
        visit_id: null,
        lines: [{ code: "Q1", name: "土方开挖", unit: "m3", quantity: "12.345", unit_price: "520.50" }],
      }),
    );
  });

  it("费用测算未审批提示与税额说明展示", async () => {
    await renderWorkspace();
    await openSection("费用测算");
    const panel = screen.getByRole("tabpanel");
    expect(within(panel).getByRole("note").textContent).toContain("成本模块只读");

    changeMocks.createCost.mockResolvedValue(envelope({}));
    fireEvent.change(screen.getByLabelText("变更前合同金额"), { target: { value: "100000.00" } });
    fireEvent.change(screen.getByLabelText("变更增加金额"), { target: { value: "1200.00" } });
    fireEvent.change(screen.getByLabelText("税率（0~1）"), { target: { value: "0.09" } });
    fireEvent.change(screen.getByLabelText("预计费用"), { target: { value: "950.00" } });
    fireEvent.submit(screen.getByRole("form", { name: "费用测算新增表单" }));
    await waitFor(() =>
      expect(changeMocks.createCost).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({ tax_rate: "0.09", increase_amount: "1200.00" }),
      ),
    );
  });

  it("进度影响登记时提交日期区间", async () => {
    await renderWorkspace();
    await openSection("进度影响");

    changeMocks.createImpact.mockResolvedValue(envelope({}));
    fireEvent.change(screen.getByLabelText("影响变更 ID"), { target: { value: "chg-1" } });
    fireEvent.change(screen.getByLabelText("影响 WBS 任务 ID"), { target: { value: "wbs-1" } });
    fireEvent.change(screen.getByLabelText("原计划开始日期"), { target: { value: "2026-12-01" } });
    fireEvent.change(screen.getByLabelText("原计划完成日期"), { target: { value: "2026-12-10" } });
    fireEvent.change(screen.getByLabelText("调整后计划开始日期"), {
      target: { value: "2026-12-04" },
    });
    fireEvent.change(screen.getByLabelText("调整后计划完成日期"), {
      target: { value: "2026-12-13" },
    });
    fireEvent.change(screen.getByLabelText("关键线路影响"), { target: { value: "true" } });
    fireEvent.submit(screen.getByRole("form", { name: "进度影响新增表单" }));
    await waitFor(() =>
      expect(changeMocks.createImpact).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({
          change_id: "chg-1",
          wbs_task_id: "wbs-1",
          critical_path: true,
        }),
      ),
    );
  });

  it("变更实施完成确认独立于审批状态", async () => {
    changeMocks.listChangeRecords.mockResolvedValue(
      envelope([changeRecord("p1", { status: "approved" })]),
    );
    changeMocks.getImplementation.mockResolvedValue(
      envelope({
        id: "imp-1",
        project_id: "p1",
        code: "SS-0001",
        change_id: "chg-1",
        owner: "刘工",
        start_date: "2026-12-05",
        finish_date: null,
        progress: 40,
        status: "in_progress",
        description: "",
        attachments: [],
        checks: [],
        created_at: "2026-12-05 10:00:00",
        updated_at: "2026-12-05 10:00:00",
      }),
    );
    await renderWorkspace();
    await openSection("变更实施");
    const panel = screen.getByRole("tabpanel");
    expect(within(panel).getByText("40%")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "完成确认-imp-1" }));
    const dialog = screen.getByRole("alertdialog");
    fireEvent.change(within(dialog).getByLabelText("实施完成日期"), {
      target: { value: "2026-12-20" },
    });
    changeMocks.completeImplementation.mockResolvedValue(envelope({}));
    fireEvent.click(within(dialog).getByRole("button", { name: "确认" }));
    await waitFor(() =>
      expect(changeMocks.completeImplementation).toHaveBeenCalledWith("p1", "chg-1", {
        finish_date: "2026-12-20",
        description: "",
      }),
    );
  });

  it("归档分区展示资料清单、事件历史与成本待处理关联", async () => {
    await renderWorkspace();
    await openSection("关联资料与归档");
    const panel = screen.getByRole("tabpanel");
    expect(within(panel).getByRole("region", { name: "事件历史" })).toBeTruthy();
    expect(within(panel).getByRole("region", { name: "成本待处理关联" })).toBeTruthy();
    expect(within(panel).getByText("暂无待处理关联")).toBeTruthy();

    fireEvent.change(screen.getByLabelText("归档检查变更 ID"), { target: { value: "chg-1" } });
    fireEvent.click(screen.getByRole("button", { name: "检查" }));
    await waitFor(() =>
      expect(screen.getByText("资料不完整，暂不可归档")).toBeTruthy(),
    );
  });

  it("统计与预警分区按实际记录展示统计与预警", async () => {
    await renderWorkspace();
    await openSection("统计与预警");
    fireEvent.click(screen.getByRole("button", { name: "刷新统计" }));
    await waitFor(() => expect(screen.getByText("1000.00")).toBeTruthy());
    expect(screen.getByText("950.00")).toBeTruthy();
    expect(screen.getByText("缺少附件")).toBeTruthy();
    expect(changeMocks.getChangeStatistics).toHaveBeenCalledWith("p1");
  });

  it("写操作失败时展示错误提示", async () => {
    await renderWorkspace();
    await openSection("变更申请");
    changeMocks.createChangeRecord.mockRejectedValue(new Error("编号已存在"));
    fireEvent.change(screen.getByLabelText("变更编号"), { target: { value: "BG-P1-001" } });
    fireEvent.change(screen.getByLabelText("变更标题"), { target: { value: "重复" } });
    fireEvent.change(screen.getByLabelText("变更类型"), { target: { value: "design" } });
    fireEvent.change(screen.getByLabelText("提出日期"), { target: { value: "2026-12-05" } });
    fireEvent.change(screen.getByLabelText("变更原因"), { target: { value: "重复" } });
    fireEvent.submit(screen.getByRole("form", { name: "变更申请新增表单" }));
    await waitFor(() => expect(screen.getByText(/操作失败：编号已存在/)).toBeTruthy());
  });
});
