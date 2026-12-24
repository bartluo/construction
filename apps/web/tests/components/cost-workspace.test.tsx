import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { CostWorkspace, flattenSubjectTree, formatMoney } from "@/app/(app)/cost/cost-workspace";
import * as api from "@/lib/api-client";

vi.mock("@/lib/api-client", async (importOriginal) => {
  const original = await importOriginal<typeof import("@/lib/api-client")>();
  return {
    ...original,
    listProjects: vi.fn(),
    listCostBudgets: vi.fn(),
    createCostBudget: vi.fn(),
    updateCostBudget: vi.fn(),
    listCostSubjects: vi.fn(),
    createCostSubject: vi.fn(),
    updateCostSubject: vi.fn(),
    seedDefaultCostSubjects: vi.fn(),
    listCostContracts: vi.fn(),
    createCostContract: vi.fn(),
    listCostContractChanges: vi.fn(),
    createCostContractChange: vi.fn(),
    listCostExpenses: vi.fn(),
    createCostExpense: vi.fn(),
    confirmCostExpense: vi.fn(),
    cancelCostExpense: vi.fn(),
    correctCostExpense: vi.fn(),
    getCostSummary: vi.fn(),
    getCostAnalysis: vi.fn(),
    getCostAlerts: vi.fn(),
    getMaterialCostSummary: vi.fn(),
    getSiteLogCostPreview: vi.fn(),
    createMaterialCostAllocation: vi.fn(),
  };
});

const emptyMaterialCostSummary: api.MaterialCostSummary = {
  project_id: "p1",
  currency: "CNY",
  allocated_amount: "0.00",
  allocated_quantity: "0.000",
  reversed_amount: "0.00",
  reversed_quantity: "0.000",
  reversal_count: 0,
  allocation_count: 0,
  verified_quantity: "0.000",
  invalid_source_quantity: "0.000",
  uncovered_quantity: "0.000",
  registered_quantity: "0.000",
  pending_quantity: "0.000",
  unverifiable_quantity: "0.000",
  pending_amount: "0.00",
  amount_unverifiable_quantity: "0.000",
  blocked_usage_count: 0,
  pending_usage_count: 0,
  amount_unverifiable_source_count: 0,
  subject_id: "s2",
  subject_code: "02",
  subject_name: "材料费",
  budget_amount: "500000.00",
  contract_amount: "650000.00",
  confirmed_expense_amount: "0.00",
  rule: "已核实归集成本 = 可核实来源数量 × 采购订单明细不含税单价 × (1 + 税率/100)",
  boundary: "材料实际消耗成本归集不自动创建付款、发票、结算申请或支付记录。",
  by_wbs: [],
  by_category: [],
  by_material: [],
  pending_rows: [],
};

const project: api.Project = {
  id: "p1",
  code: "A1",
  name: "示例项目",
  status: "active",
  start_date: null,
  end_date: null,
  description: null,
};

const budget: api.CostBudget = {
  id: "b1",
  project_id: "p1",
  name: "总预算",
  code: "B-001",
  total_amount: "1000000.00",
  currency: "CNY",
  compiled_on: "2026-01-01",
  description: "年度预算",
  status: "approved",
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
};

const laborSubject: api.CostSubjectNode = {
  id: "s1",
  project_id: "p1",
  code: "01",
  name: "人工费",
  subject_type: "labor",
  parent_id: null,
  level: 1,
  description: "",
  is_active: true,
  budget_amount: "300000.00",
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
  children: [
    {
      id: "s11",
      project_id: "p1",
      code: "0101",
      name: "模板工",
      subject_type: "labor",
      parent_id: "s1",
      level: 2,
      description: "",
      is_active: true,
      budget_amount: "120000.00",
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z",
      children: [],
    },
  ],
};

const materialSubject: api.CostSubjectNode = {
  ...laborSubject,
  id: "s2",
  code: "02",
  name: "材料费",
  subject_type: "material",
  budget_amount: "500000.00",
  children: [],
};

const contract: api.CostContract = {
  id: "c1",
  project_id: "p1",
  code: "HT-001",
  name: "主体施工合同",
  contract_type: "施工",
  counterparty: "某建设公司",
  original_amount: "600000.00",
  confirmed_change_amount: "50000.00",
  current_amount: "650000.00",
  signed_on: "2026-01-10",
  status: "active",
  note: "",
  created_at: "2026-01-10T00:00:00Z",
  updated_at: "2026-01-10T00:00:00Z",
};

const change: api.CostContractChange = {
  id: "ch1",
  project_id: "p1",
  contract_id: "c1",
  contract_code: "HT-001",
  before_amount: "600000.00",
  change_amount: "50000.00",
  after_amount: "650000.00",
  changed_on: "2026-02-01",
  description: "增补工程量",
  confirmed: true,
  created_at: "2026-02-01T00:00:00Z",
};

const expense: api.CostExpense = {
  id: "e1",
  project_id: "p1",
  code: "EXP-20260201-001",
  subject_id: "s1",
  subject_name: "人工费",
  contract_id: "c1",
  name: "一月人工费",
  amount: "120000.00",
  spent_on: "2026-02-01",
  payee: "某劳务公司",
  handler: "张三",
  description: "",
  status: "draft",
  confirmed_at: null,
  corrected_at: null,
  created_at: "2026-02-01T00:00:00Z",
  updated_at: "2026-02-01T00:00:00Z",
  corrections: [],
};

const summary: api.CostSummary = {
  project_id: "p1",
  currency: "CNY",
  budget_total: "1000000.00",
  subject_budget_total: "800000.00",
  contract_current_total: "650000.00",
  confirmed_expense_total: "850000.00",
  unconfirmed_expense_total: "120000.00",
  remaining_budget: "150000.00",
  execution_rate: "85.00",
  budget_count: 1,
  contract_count: 1,
  expense_count: 2,
  rule: "预算执行率 = 已确认实际支出总额 / 预算总额 × 100%。",
};

const analysis: api.CostAnalysis = {
  ...summary,
  by_subject: [
    {
      subject_id: "s1",
      subject_code: "01",
      subject_name: "人工费",
      budget_amount: "300000.00",
      confirmed_amount: "850000.00",
      draft_amount: "120000.00",
      variance: "-550000.00",
      over_budget: true,
    },
  ],
  by_contract: [
    {
      contract_id: "c1",
      contract_code: "HT-001",
      contract_name: "主体施工合同",
      current_amount: "650000.00",
      confirmed_amount: "700000.00",
      remaining_amount: "-50000.00",
      over_contract: true,
    },
  ],
  by_month: [{ month: "2026-02", confirmed_amount: "850000.00", draft_amount: "120000.00" }],
};

const alertReport: api.CostAlertReport = {
  project_id: "p1",
  near_limit_percent: "80.00",
  alerts: [
    {
      kind: "near_budget",
      level: "warning",
      scope: "project",
      target_id: null,
      message: "预算执行率 85.00% 已接近预算上限",
      execution_rate: "85.00",
    },
    {
      kind: "contract_overrun",
      level: "danger",
      scope: "contract",
      target_id: "c1",
      message: "合同 HT-001 已确认支出超过合同当前金额",
      execution_rate: null,
    },
  ],
  rule: "执行率达到 80% 提示接近上限，超过 100% 标记超预算。",
};

function defaultMocks() {
  vi.mocked(api.listProjects).mockResolvedValue({ data: [project] });
  vi.mocked(api.listCostBudgets).mockResolvedValue({ data: [budget] });
  vi.mocked(api.listCostSubjects).mockResolvedValue({ data: [laborSubject, materialSubject] });
  vi.mocked(api.listCostContracts).mockResolvedValue({ data: [contract] });
  vi.mocked(api.listCostContractChanges).mockResolvedValue({ data: [change] });
  vi.mocked(api.listCostExpenses).mockResolvedValue({ data: [expense] });
  vi.mocked(api.getCostSummary).mockResolvedValue({ data: summary });
  vi.mocked(api.getCostAnalysis).mockResolvedValue({ data: analysis });
  vi.mocked(api.getCostAlerts).mockResolvedValue({ data: alertReport });
  vi.mocked(api.createCostBudget).mockResolvedValue(budget);
  vi.mocked(api.updateCostBudget).mockResolvedValue(budget);
  vi.mocked(api.createCostSubject).mockResolvedValue(materialSubject);
  vi.mocked(api.updateCostSubject).mockResolvedValue(materialSubject);
  vi.mocked(api.seedDefaultCostSubjects).mockResolvedValue([]);
  vi.mocked(api.createCostContract).mockResolvedValue(contract);
  vi.mocked(api.createCostContractChange).mockResolvedValue(change);
  vi.mocked(api.createCostExpense).mockResolvedValue(expense);
  vi.mocked(api.confirmCostExpense).mockResolvedValue({
    ...expense,
    status: "confirmed",
    confirmed_at: "2026-02-02T00:00:00Z",
  });
  vi.mocked(api.cancelCostExpense).mockResolvedValue({ ...expense, status: "cancelled" });
  vi.mocked(api.correctCostExpense).mockResolvedValue(expense);
  vi.mocked(api.getMaterialCostSummary).mockResolvedValue({ data: emptyMaterialCostSummary });
}

beforeEach(() => {
  vi.clearAllMocks();
  defaultMocks();
});

describe("成本工作区工具函数", () => {
  it("金额统一保留两位小数", () => {
    expect(formatMoney("1234567.5")).toBe("1,234,567.50");
    expect(formatMoney("0")).toBe("0.00");
    expect(formatMoney(null)).toBe("0.00");
  });

  it("科目树按层级展开", () => {
    const rows = flattenSubjectTree([laborSubject, materialSubject]);
    expect(rows.map((row) => [row.subject.code, row.depth])).toEqual([
      ["01", 0],
      ["0101", 1],
      ["02", 0],
    ]);
  });
});

describe("成本工作区", () => {
  it("加载成本总览与内存提示", async () => {
    render(<CostWorkspace />);
    const overview = await screen.findByRole("region", { name: "成本总览" });
    expect(await within(overview).findByText("1,000,000.00")).toBeInTheDocument();
    expect(within(overview).getByText("650,000.00")).toBeInTheDocument();
    expect(within(overview).getByText("850,000.00")).toBeInTheDocument();
    expect(within(overview).getByText("150,000.00")).toBeInTheDocument();
    expect(within(overview).getByText("85.00%")).toBeInTheDocument();
    expect(screen.getByRole("note")).toHaveTextContent("服务重启后全部丢失");
    expect(api.getCostSummary).toHaveBeenCalledWith("p1");
  });

  it("展示后端计算的成本预警", async () => {
    render(<CostWorkspace />);
    const alerts = await screen.findByRole("region", { name: "成本预警" });
    expect(await within(alerts).findByText(/已接近预算上限/)).toBeInTheDocument();
    expect(within(alerts).getByText(/超过合同当前金额/)).toBeInTheDocument();
    expect(within(alerts).getAllByText("超限")).toHaveLength(1);
  });

  it("展示多级科目树", async () => {
    render(<CostWorkspace />);
    const subjects = await screen.findByRole("region", { name: "成本科目" });
    expect(await within(subjects).findByText("模板工")).toBeInTheDocument();
    expect(within(subjects).getByText("第 2 级")).toBeInTheDocument();
    expect(within(subjects).getAllByText("材料费").length).toBeGreaterThan(0);
  });

  it("创建预算并做金额校验", async () => {
    render(<CostWorkspace />);
    const section = await screen.findByRole("region", { name: "预算管理" });
    fireEvent.click(within(section).getByRole("button", { name: "新建预算" }));
    const form = within(section).getByRole("form", { name: "预算表单" });
    fireEvent.change(within(form).getByLabelText("预算编号"), { target: { value: "B-002" } });
    fireEvent.change(within(form).getByLabelText("预算名称"), { target: { value: "分包预算" } });
    fireEvent.change(within(form).getByLabelText("预算总金额"), { target: { value: "1.005" } });
    fireEvent.change(within(form).getByLabelText("编制日期"), { target: { value: "2026-03-01" } });
    fireEvent.submit(form);
    expect(await screen.findByText(/操作失败：预算总金额必须为非负金额/)).toBeInTheDocument();
    expect(api.createCostBudget).not.toHaveBeenCalled();

    fireEvent.change(within(form).getByLabelText("预算总金额"), { target: { value: "-5" } });
    fireEvent.submit(form);
    expect(await screen.findByText(/操作失败：预算总金额必须为非负金额/)).toBeInTheDocument();
    expect(api.createCostBudget).not.toHaveBeenCalled();

    fireEvent.change(within(form).getByLabelText("预算总金额"), { target: { value: "200000.50" } });
    fireEvent.submit(form);
    await waitFor(() => expect(api.createCostBudget).toHaveBeenCalledTimes(1));
    expect(api.createCostBudget).toHaveBeenCalledWith(
      "p1",
      expect.objectContaining({ code: "B-002", total_amount: "200000.50" }),
    );
  });

  it("预算表单展示币种规则并沿用项目币种", async () => {
    vi.mocked(api.listCostBudgets).mockResolvedValue({
      data: [{ ...budget, currency: "USD" }],
    });
    render(<CostWorkspace />);
    const section = await screen.findByRole("region", { name: "预算管理" });
    fireEvent.click(within(section).getByRole("button", { name: "新建预算" }));
    const form = within(section).getByRole("form", { name: "预算表单" });
    expect(within(form).getByText(/同一项目只允许一种预算币种/)).toBeInTheDocument();
    expect(within(form).getByText(/当前项目预算币种：USD/)).toBeInTheDocument();
    expect(within(form).getByLabelText("预算币种")).toHaveValue("USD");

    fireEvent.change(within(form).getByLabelText("预算编号"), { target: { value: "B-003" } });
    fireEvent.change(within(form).getByLabelText("预算名称"), { target: { value: "美元预算" } });
    fireEvent.change(within(form).getByLabelText("预算总金额"), { target: { value: "100.00" } });
    fireEvent.change(within(form).getByLabelText("编制日期"), { target: { value: "2026-04-01" } });
    fireEvent.change(within(form).getByLabelText("预算币种"), { target: { value: "usd" } });
    fireEvent.submit(form);
    await waitFor(() => expect(api.createCostBudget).toHaveBeenCalledTimes(1));
    expect(api.createCostBudget).toHaveBeenCalledWith(
      "p1",
      expect.objectContaining({ code: "B-003", currency: "USD" }),
    );
  });

  it("币种冲突时展示后端业务错误", async () => {
    vi.mocked(api.createCostBudget).mockRejectedValueOnce(
      new api.ApiClientError(
        422,
        "BUSINESS_RULE_VIOLATED",
        "同一项目预算币种必须一致：项目已有预算币种为 CNY，不接受 USD",
      ),
    );
    render(<CostWorkspace />);
    const section = await screen.findByRole("region", { name: "预算管理" });
    fireEvent.click(within(section).getByRole("button", { name: "新建预算" }));
    const form = within(section).getByRole("form", { name: "预算表单" });
    fireEvent.change(within(form).getByLabelText("预算编号"), { target: { value: "B-004" } });
    fireEvent.change(within(form).getByLabelText("预算名称"), { target: { value: "美元预算" } });
    fireEvent.change(within(form).getByLabelText("预算总金额"), { target: { value: "100.00" } });
    fireEvent.change(within(form).getByLabelText("编制日期"), { target: { value: "2026-04-01" } });
    fireEvent.change(within(form).getByLabelText("预算币种"), { target: { value: "USD" } });
    fireEvent.submit(form);
    expect(await screen.findByText(/项目已有预算币种为 CNY/)).toBeInTheDocument();
  });

  it("编辑已有预算", async () => {
    render(<CostWorkspace />);
    const section = await screen.findByRole("region", { name: "预算管理" });
    fireEvent.click(await within(section).findByRole("button", { name: "编辑" }));
    const form = within(section).getByRole("form", { name: "预算表单" });
    fireEvent.change(within(form).getByLabelText("预算总金额"), { target: { value: "900000.00" } });
    fireEvent.submit(form);
    await waitFor(() => expect(api.updateCostBudget).toHaveBeenCalledTimes(1));
    expect(api.updateCostBudget).toHaveBeenCalledWith(
      "p1",
      "b1",
      expect.objectContaining({ total_amount: "900000.00" }),
    );
  });

  it("登记合同并展示变更记录", async () => {
    render(<CostWorkspace />);
    const section = await screen.findByRole("region", { name: "合同管理" });
    fireEvent.click(within(section).getByRole("button", { name: "登记合同" }));
    const form = within(section).getByRole("form", { name: "合同表单" });
    fireEvent.change(within(form).getByLabelText("合同编号"), { target: { value: "HT-002" } });
    fireEvent.change(within(form).getByLabelText("合同名称"), { target: { value: "材料合同" } });
    fireEvent.change(within(form).getByLabelText("合同类型"), { target: { value: "采购" } });
    fireEvent.change(within(form).getByLabelText("合同原金额"), { target: { value: "300000.00" } });
    fireEvent.change(within(form).getByLabelText("签订日期"), { target: { value: "2026-03-01" } });
    fireEvent.submit(form);
    await waitFor(() => expect(api.createCostContract).toHaveBeenCalledTimes(1));

    fireEvent.click(await within(section).findByRole("button", { name: "查看变更" }));
    expect(await within(section).findByText("增补工程量")).toBeInTheDocument();
    expect(api.listCostContractChanges).toHaveBeenCalledWith("p1", "c1");
    expect(within(section).getAllByText("650,000.00").length).toBeGreaterThan(0);
  });

  it("登记支出并通过确认对话框确认", async () => {
    render(<CostWorkspace />);
    const section = await screen.findByRole("region", { name: "实际支出" });
    fireEvent.click(within(section).getByRole("button", { name: "登记支出" }));
    const form = within(section).getByRole("form", { name: "支出表单" });
    fireEvent.change(within(form).getByLabelText("支出名称"), { target: { value: "二月人工费" } });
    fireEvent.change(within(form).getByLabelText("支出成本科目"), { target: { value: "s1" } });
    fireEvent.change(within(form).getByLabelText("支出金额"), { target: { value: "50000.00" } });
    fireEvent.change(within(form).getByLabelText("支出日期"), { target: { value: "2026-03-02" } });
    fireEvent.submit(form);
    await waitFor(() => expect(api.createCostExpense).toHaveBeenCalledTimes(1));
    expect(api.createCostExpense).toHaveBeenCalledWith(
      "p1",
      expect.objectContaining({ subject_id: "s1", amount: "50000.00", contract_id: null }),
    );

    fireEvent.click(await within(section).findByRole("button", { name: "确认" }));
    const dialog = await screen.findByRole("alertdialog");
    expect(dialog).toHaveTextContent("将计入预算执行统计");
    fireEvent.click(within(dialog).getByRole("button", { name: "确认支出" }));
    await waitFor(() => expect(api.confirmCostExpense).toHaveBeenCalledWith("p1", "e1"));
  });

  it("按状态筛选支出", async () => {
    render(<CostWorkspace />);
    const section = await screen.findByRole("region", { name: "实际支出" });
    fireEvent.change(await within(section).findByLabelText("支出状态筛选"), {
      target: { value: "confirmed" },
    });
    await waitFor(() =>
      expect(api.listCostExpenses).toHaveBeenCalledWith("p1", expect.objectContaining({ status: "confirmed" })),
    );
    fireEvent.click(within(section).getByRole("button", { name: "清除筛选" }));
    await waitFor(() =>
      expect(api.listCostExpenses).toHaveBeenLastCalledWith("p1", {}),
    );
  });

  it("已确认支出通过更正机制保留原记录", async () => {
    vi.mocked(api.listCostExpenses).mockResolvedValue({
      data: [{ ...expense, status: "confirmed", confirmed_at: "2026-02-02T00:00:00Z" }],
    });
    render(<CostWorkspace />);
    const section = await screen.findByRole("region", { name: "实际支出" });
    fireEvent.click(await within(section).findByRole("button", { name: "更正" }));
    const form = within(section).getByRole("form", { name: "支出更正表单" });
    expect(form).toHaveTextContent("原金额 120,000.00");
    fireEvent.submit(form);
    expect(await screen.findByText(/操作失败：请填写更正原因/)).toBeInTheDocument();
    expect(api.correctCostExpense).not.toHaveBeenCalled();

    fireEvent.change(within(form).getByLabelText("更正后金额"), { target: { value: "100000.00" } });
    fireEvent.change(within(form).getByLabelText("更正原因"), { target: { value: "工程量复核" } });
    fireEvent.submit(form);
    await waitFor(() => expect(api.correctCostExpense).toHaveBeenCalledTimes(1));
    expect(api.correctCostExpense).toHaveBeenCalledWith("p1", "e1", {
      corrected_amount: "100000.00",
      reason: "工程量复核",
    });
  });

  it("取消支出需要确认后调用 API", async () => {
    render(<CostWorkspace />);
    const section = await screen.findByRole("region", { name: "实际支出" });
    fireEvent.click(await within(section).findByRole("button", { name: "取消" }));
    const dialog = await screen.findByRole("alertdialog");
    expect(dialog).toHaveTextContent("将不再计入实际成本统计");
    fireEvent.click(within(dialog).getByRole("button", { name: "确认取消" }));
    await waitFor(() => expect(api.cancelCostExpense).toHaveBeenCalledWith("p1", "e1"));
  });

  it("展示按科目、合同与月份的成本统计", async () => {
    render(<CostWorkspace />);
    const section = await screen.findByRole("region", { name: "成本分析" });
    expect(await within(section).findByText("2026-02")).toBeInTheDocument();
    expect(within(section).getByText("主体施工合同")).toBeInTheDocument();
    expect(within(section).getByText("-550,000.00")).toBeInTheDocument();
    expect(within(section).getByText("超支")).toBeInTheDocument();
  });

  it("总览接口失败时展示错误并重试", async () => {
    vi.mocked(api.getCostSummary).mockRejectedValueOnce(
      new api.ApiClientError(500, "INTERNAL_ERROR", "服务异常"),
    );
    render(<CostWorkspace />);
    const overview = await screen.findByRole("region", { name: "成本总览" });
    expect(await within(overview).findByText(/成本总览加载失败/)).toBeInTheDocument();
    fireEvent.click(within(overview).getByRole("button", { name: "重试" }));
    await waitFor(() => expect(api.getCostSummary).toHaveBeenCalledTimes(2));
    expect(await within(overview).findByText("85.00%")).toBeInTheDocument();
  });

  it("预算列表接口失败时展示错误状态并可重试", async () => {
    vi.mocked(api.listCostBudgets).mockRejectedValueOnce(
      new api.ApiClientError(502, "NETWORK_ERROR", "无法连接 API 服务"),
    );
    render(<CostWorkspace />);
    const section = await screen.findByRole("region", { name: "预算管理" });
    expect(await within(section).findByText("无法连接服务")).toBeInTheDocument();
    fireEvent.click(within(section).getByRole("button", { name: /重试/ }));
    expect(await within(section).findByText("B-001")).toBeInTheDocument();
  });

  it("没有项目时提示先创建项目", async () => {
    vi.mocked(api.listProjects).mockResolvedValue({ data: [] });
    render(<CostWorkspace />);
    expect(await screen.findByText("暂无项目，请先在项目管理中创建项目。")).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "成本总览" })).not.toBeInTheDocument();
    expect(api.getCostSummary).not.toHaveBeenCalled();
  });

  it("项目无成本数据时展示空状态", async () => {
    vi.mocked(api.listCostBudgets).mockResolvedValue({ data: [] });
    vi.mocked(api.listCostSubjects).mockResolvedValue({ data: [] });
    vi.mocked(api.listCostContracts).mockResolvedValue({ data: [] });
    vi.mocked(api.listCostExpenses).mockResolvedValue({ data: [] });
    vi.mocked(api.getCostAlerts).mockResolvedValue({
      data: { ...alertReport, alerts: [] },
    });
    render(<CostWorkspace />);
    const budgets = await screen.findByRole("region", { name: "预算管理" });
    expect(await within(budgets).findByText("暂无预算")).toBeInTheDocument();
    const subjects = screen.getByRole("region", { name: "成本科目" });
    expect(await within(subjects).findByText("暂无成本科目")).toBeInTheDocument();
    const contracts = screen.getByRole("region", { name: "合同管理" });
    expect(await within(contracts).findByText("暂无合同")).toBeInTheDocument();
    const expenses = screen.getByRole("region", { name: "实际支出" });
    expect(await within(expenses).findByText("暂无支出记录")).toBeInTheDocument();
    const alerts = screen.getByRole("region", { name: "成本预警" });
    expect(await within(alerts).findByText("当前没有预算或合同预警。")).toBeInTheDocument();
  });
});
