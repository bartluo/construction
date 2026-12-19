import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { EquipmentWorkspace } from "@/app/(app)/equipment/equipment-workspace";
import * as api from "@/lib/api-client";

vi.mock("@/lib/api-client", async (importOriginal) => {
  const original = await importOriginal<typeof import("@/lib/api-client")>();
  return {
    ...original,
    listProjects: vi.fn(),
    listWbsTasks: vi.fn(),
    getEquipmentOverview: vi.fn(),
    getEquipmentStatistics: vi.fn(),
    listEquipmentWarnings: vi.fn(),
    listEquipmentArchive: vi.fn(),
    getEquipmentArchive: vi.fn(),
    listEquipmentCategories: vi.fn(),
    createEquipmentCategory: vi.fn(),
    updateEquipmentCategory: vi.fn(),
    listEquipment: vi.fn(),
    createEquipment: vi.fn(),
    updateEquipment: vi.fn(),
    disableEquipment: vi.fn(),
    listEquipmentEntries: vi.fn(),
    createEquipmentEntry: vi.fn(),
    acceptEquipmentEntry: vi.fn(),
    listEquipmentUsages: vi.fn(),
    createEquipmentUsage: vi.fn(),
    addEquipmentWorkload: vi.fn(),
    endEquipmentUsage: vi.fn(),
    listEquipmentChecks: vi.fn(),
    createEquipmentCheck: vi.fn(),
    convertEquipmentCheck: vi.fn(),
    listEquipmentCheckPlans: vi.fn(),
    createEquipmentCheckPlan: vi.fn(),
    listEquipmentMaintenances: vi.fn(),
    createEquipmentMaintenancePlan: vi.fn(),
    completeEquipmentMaintenance: vi.fn(),
    cancelEquipmentMaintenance: vi.fn(),
    listEquipmentFaults: vi.fn(),
    createEquipmentFault: vi.fn(),
    listEquipmentRepairs: vi.fn(),
    createEquipmentRepair: vi.fn(),
    assignEquipmentRepair: vi.fn(),
    startEquipmentRepair: vi.fn(),
    finishEquipmentRepair: vi.fn(),
    acceptEquipmentRepair: vi.fn(),
    cancelEquipmentRepair: vi.fn(),
    listEquipmentTransfers: vi.fn(),
    createEquipmentTransfer: vi.fn(),
    acceptEquipmentTransfer: vi.fn(),
    listEquipmentExits: vi.fn(),
    createEquipmentExit: vi.fn(),
    acceptEquipmentExit: vi.fn(),
    listEquipmentCosts: vi.fn(),
    createEquipmentCost: vi.fn(),
  };
});

const timestamp = "2026-12-01T08:00:00Z";

const project: api.Project = {
  id: "p1",
  code: "PRJ-01",
  name: "示例项目",
  status: "active",
  start_date: null,
  end_date: null,
  description: null,
};

const secondProject: api.Project = { ...project, id: "p2", code: "PRJ-02", name: "第二个项目" };

const equipment: api.Equipment = {
  id: "e1",
  project_id: "p1",
  code: "EQP-20261201-0001",
  name: "履带式挖掘机",
  category: "EARTH",
  model: "SY215C",
  specification: "21.5t",
  brand: "三一",
  manufacturer: "三一重工",
  serial_number: "SN-001",
  purchase_date: "2024-03-01",
  original_value: "860000.00",
  source: "owned",
  owner_unit: "土方一队",
  responsible_person: "张三",
  technical_params: "",
  unit: "台",
  equipment_type: "EXCAVATOR",
  usage: "EXCAVATION",
  status: "idle",
  current_location: "1 号门",
  current_area: "东区",
  wbs_task_id: null,
  note: "",
  attachments: [],
  status_events: [],
  site_log_usages: [],
  idempotency_key: null,
  created_at: timestamp,
  updated_at: timestamp,
};

const overview: api.EquipmentOverview = {
  total: 4,
  on_site: 3,
  returned: 1,
  pending_acceptance: 1,
  in_use: 1,
  idle: 1,
  fault: 1,
  maintenance: 0,
  disabled: 0,
  maintenance_due: 1,
  maintenance_overdue: 1,
  pending_repair: 1,
  utilization_rate: "25.00",
  fault_rate: "33.33",
  repair_count: 2,
  repair_cost: "1200.00",
  maintenance_cost: "500.00",
  lease_cost: "8000.00",
  total_cost: "9700.00",
  by_status: { idle: 1, in_use: 1, fault: 1, returned: 1 },
  by_category: [{ key: "EARTH", label: "土方机械", count: 3 }],
  as_of: "2026-12-14",
};

const statistics: api.EquipmentStatistics = {
  overview,
  by_category: overview.by_category,
  by_status: [{ key: "idle", label: "闲置", count: 1 }],
  by_source: [{ key: "owned", label: "自有", count: 3 }],
  monthly_trend: [{ month: "2026-12", entries: 2, exits: 1, in_use: 1 }],
  by_equipment: [
    {
      equipment_id: "e1",
      equipment_code: equipment.code,
      equipment_name: equipment.name,
      category: "EARTH",
      repair_cost: "1200.00",
      maintenance_cost: "500.00",
      lease_cost: "0.00",
      usage_cost: "0.00",
      total_cost: "1700.00",
      repair_count: 2,
    },
  ],
  by_category_cost: [{ key: "repair", label: "维修费用", amount: "1200.00" }],
  by_month_cost: [{ month: "2026-12", amount: "1700.00" }],
  by_source_cost: [{ key: "owned", label: "自有", equipment_count: 3, amount: "1700.00" }],
  repair_stats: [
    {
      repair_id: "r1",
      repair_code: "EQR-20261201-0001",
      equipment_code: equipment.code,
      equipment_name: equipment.name,
      status: "repairing",
      cost: "1200.00",
      overdue: true,
    },
  ],
  maintenance_due: [
    {
      maintenance_id: "m1",
      maintenance_code: "EQM-20261201-0001",
      equipment_id: "e1",
      equipment_code: equipment.code,
      equipment_name: equipment.name,
      planned_date: "2026-12-01",
      overdue_days: 13,
      overdue: true,
    },
  ],
};

const category: api.EquipmentCategory = {
  id: "c1",
  project_id: "p1",
  kind: "category",
  code: "EARTH",
  name: "土方机械",
  description: "",
  enabled: true,
  system: true,
  created_at: timestamp,
  updated_at: timestamp,
};

const entry: api.EquipmentEntry = {
  id: "n1",
  project_id: "p1",
  code: "EQE-20261201-0001",
  equipment_id: "e1",
  equipment_code: equipment.code,
  equipment_name: equipment.name,
  entry_date: "2026-12-01",
  source: "owned",
  entry_unit: "土方一队",
  location: "1 号门",
  quantity: 1,
  responsible_person: "张三",
  items: [],
  result: null,
  acceptor: "",
  opinion: "",
  reason: "",
  accepted_at: null,
  attachments: [],
  note: "",
  idempotency_key: null,
  created_at: timestamp,
  updated_at: timestamp,
};

const usage: api.EquipmentUsage = {
  id: "u1",
  project_id: "p1",
  code: "EQU-20261201-0001",
  equipment_id: "e1",
  equipment_code: equipment.code,
  equipment_name: equipment.name,
  area: "东区",
  wbs_task_id: null,
  wbs_task_code: "",
  wbs_task_name: "",
  use_unit: "土方一队",
  operator: "张三",
  start_date: "2026-12-02",
  planned_end_date: "2026-12-20",
  actual_end_date: null,
  status: "active",
  total_hours: "8.00",
  total_shifts: "1.00",
  workloads: [],
  status_events: [],
  note: "",
  idempotency_key: null,
  created_at: timestamp,
  updated_at: timestamp,
};

const check: api.EquipmentCheck = {
  id: "k1",
  project_id: "p1",
  code: "EQK-20261201-0001",
  equipment_id: "e1",
  equipment_code: equipment.code,
  equipment_name: equipment.name,
  type: "daily",
  items: [{ name: "液压系统", result: "unqualified", note: "渗油" }],
  result: "unqualified",
  inspector: "李四",
  checked_at: timestamp,
  opinion: "",
  issue_description: "液压软管渗油",
  safety_inspection_id: null,
  safety_hazard_id: null,
  fault_id: null,
  repair_id: null,
  attachments: [],
  idempotency_key: null,
  created_at: timestamp,
  updated_at: timestamp,
};

const checkPlan: api.EquipmentCheckPlan = {
  id: "kp1",
  project_id: "p1",
  code: "EQK-20261201-0002",
  equipment_id: "e1",
  equipment_code: equipment.code,
  equipment_name: equipment.name,
  type: "periodic",
  interval_days: 7,
  next_due: "2026-12-08",
  responsible_person: "李四",
  active: true,
  note: "",
  idempotency_key: null,
  created_at: timestamp,
  updated_at: timestamp,
};

const maintenance: api.EquipmentMaintenance = {
  id: "m1",
  project_id: "p1",
  code: "EQM-20261201-0001",
  equipment_id: "e1",
  equipment_code: equipment.code,
  equipment_name: equipment.name,
  type: "routine",
  interval_days: 30,
  items: [],
  planned_date: "2026-12-01",
  actual_date: null,
  responsible_person: "王五",
  maintenance_unit: "机修班",
  content: "",
  result: "",
  cost: "0.00",
  next_planned_date: null,
  status: "planned",
  overdue: true,
  fault_id: null,
  attachments: [],
  status_events: [],
  note: "",
  idempotency_key: null,
  created_at: timestamp,
  updated_at: timestamp,
};

const fault: api.EquipmentFault = {
  id: "f1",
  project_id: "p1",
  code: "EQF-20261201-0001",
  equipment_id: "e1",
  equipment_code: equipment.code,
  equipment_name: equipment.name,
  type: "hydraulic",
  description: "液压软管渗油",
  discovered_at: timestamp,
  discoverer: "李四",
  severity: "major",
  impact: "暂停作业",
  safety_risk: "渗油可能造成滑倒",
  suspended: true,
  source_check_id: "k1",
  safety_hazard_id: null,
  repair_ids: ["r1"],
  attachments: [],
  idempotency_key: null,
  created_at: timestamp,
  updated_at: timestamp,
};

const repair: api.EquipmentRepair = {
  id: "r1",
  project_id: "p1",
  code: "EQR-20261201-0001",
  fault_id: "f1",
  fault_code: fault.code,
  equipment_id: "e1",
  equipment_code: equipment.code,
  equipment_name: equipment.name,
  status: "pending_acceptance",
  repair_unit: "机修班",
  repairer: "赵六",
  started_at: timestamp,
  ended_at: timestamp,
  content: "更换液压软管",
  parts: [{ material_id: null, material_code: "MAT-001", name: "液压软管", quantity: "1.000", unit: "根" }],
  cost: "1200.00",
  labor_cost: "800.00",
  parts_cost: "400.00",
  result: "",
  acceptance_result: null,
  acceptor: "",
  acceptance_opinion: "",
  acceptance_reason: "",
  accepted_at: null,
  restore_requested: false,
  attachments: [],
  status_events: [],
  note: "",
  idempotency_key: null,
  created_at: timestamp,
  updated_at: timestamp,
};

const transfer: api.EquipmentTransfer = {
  id: "t1",
  project_id: "p1",
  code: "EQT-20261201-0001",
  equipment_id: "e1",
  equipment_code: equipment.code,
  equipment_name: equipment.name,
  from_project_id: "p1",
  to_project_id: "p2",
  reason: "项目间调配",
  transfer_date: "2026-12-10",
  from_responsible: "张三",
  to_responsible: "孙七",
  status: "pending",
  acceptance_result: null,
  acceptor: "",
  acceptance_opinion: "",
  accepted_at: null,
  status_events: [],
  note: "",
  idempotency_key: null,
  created_at: timestamp,
  updated_at: timestamp,
};

const exit: api.EquipmentExit = {
  id: "x1",
  project_id: "p1",
  code: "EQX-20261201-0001",
  equipment_id: "e1",
  equipment_code: equipment.code,
  equipment_name: equipment.name,
  reason: "工程完工",
  exit_date: "2026-12-12",
  responsible_person: "张三",
  status: "pending",
  result: null,
  acceptor: "",
  opinion: "",
  reject_reason: "",
  accepted_at: null,
  items: [],
  force_closed: false,
  pending_note: "",
  attachments: [],
  status_events: [],
  note: "",
  idempotency_key: null,
  created_at: timestamp,
  updated_at: timestamp,
};

const cost: api.EquipmentCost = {
  id: "z1",
  project_id: "p1",
  code: "EQZ-20261201-0001",
  equipment_id: "e1",
  equipment_code: equipment.code,
  equipment_name: equipment.name,
  category: "lease",
  amount: "8000.00",
  occurred_on: "2026-12-01",
  source_id: null,
  source_kind: "",
  description: "12 月租赁费",
  unit_name: "租赁公司",
  idempotency_key: null,
  created_at: timestamp,
  updated_at: timestamp,
};

const warnings: api.EquipmentWarning[] = [
  {
    type: "maintenance_overdue",
    label: "保养逾期",
    equipment_id: "e1",
    equipment_code: equipment.code,
    equipment_name: equipment.name,
    source_kind: "maintenance",
    source_id: "m1",
    source_code: maintenance.code,
    rule: "计划保养日期早于今天且未完成",
    trigger: "保养计划到期未完成",
    due_date: "2026-12-01",
    overdue_days: 13,
    severity: "critical",
  },
];

const archiveEntries: api.EquipmentArchiveEntry[] = [
  {
    kind: "entry",
    id: "n1",
    code: entry.code,
    title: "设备进场登记",
    status: "pending_acceptance",
    equipment_id: "e1",
    equipment_code: equipment.code,
    occurred_on: "2026-12-01",
    detail: {},
  },
];

const archive: api.EquipmentArchive = {
  equipment,
  entries: [entry],
  usages: [usage],
  checks: [check],
  maintenances: [maintenance],
  faults: [fault],
  repairs: [repair],
  transfers: [transfer],
  exits: [exit],
  costs: [cost],
  warnings,
  total_cost: "9700.00",
};

const envelope = <T,>(data: T): api.ApiEnvelope<T> => ({ data });

function setDefaults() {
  vi.clearAllMocks();
  vi.mocked(api.listProjects).mockResolvedValue(envelope([project, secondProject]));
  vi.mocked(api.listWbsTasks).mockResolvedValue(envelope([]));
  vi.mocked(api.getEquipmentOverview).mockResolvedValue(envelope(overview));
  vi.mocked(api.getEquipmentStatistics).mockResolvedValue(envelope(statistics));
  vi.mocked(api.listEquipmentWarnings).mockResolvedValue(envelope(warnings));
  vi.mocked(api.listEquipmentArchive).mockResolvedValue(envelope(archiveEntries));
  vi.mocked(api.getEquipmentArchive).mockResolvedValue(envelope(archive));
  vi.mocked(api.listEquipmentCategories).mockResolvedValue(envelope([category]));
  vi.mocked(api.listEquipment).mockResolvedValue(envelope([equipment]));
  vi.mocked(api.listEquipmentEntries).mockResolvedValue(envelope([entry]));
  vi.mocked(api.listEquipmentUsages).mockResolvedValue(envelope([usage]));
  vi.mocked(api.listEquipmentChecks).mockResolvedValue(envelope([check]));
  vi.mocked(api.listEquipmentCheckPlans).mockResolvedValue(envelope([checkPlan]));
  vi.mocked(api.listEquipmentMaintenances).mockResolvedValue(envelope([maintenance]));
  vi.mocked(api.listEquipmentFaults).mockResolvedValue(envelope([fault]));
  vi.mocked(api.listEquipmentRepairs).mockResolvedValue(envelope([repair]));
  vi.mocked(api.listEquipmentTransfers).mockResolvedValue(envelope([transfer]));
  vi.mocked(api.listEquipmentExits).mockResolvedValue(envelope([exit]));
  vi.mocked(api.listEquipmentCosts).mockResolvedValue(envelope([cost]));
}

async function renderLoaded() {
  render(<EquipmentWorkspace />);
  await screen.findByText(/示例项目（PRJ-01）/);
  await waitFor(() => expect(api.listEquipment).toHaveBeenCalledWith("p1"));
  await screen.findByRole("tablist", { name: "设备管理分区" });
}

function openTab(name: string) {
  fireEvent.click(screen.getByRole("tab", { name }));
  return screen.getByRole("tabpanel");
}

function selectOption(select: HTMLElement, value: string) {
  const element = select as HTMLSelectElement;
  const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "value")?.set;
  setter?.call(element, value);
  fireEvent.change(element);
}

function submitRegion(name: string) {
  const region = screen.getByRole("region", { name });
  fireEvent.click(within(region).getByRole("button", { name: "提交验收" }));
  return region;
}

describe("EquipmentWorkspace", () => {
  beforeEach(() => {
    setDefaults();
  });

  it("加载真实接口数据并展示 13 个业务分区", async () => {
    await renderLoaded();

    expect(api.listProjects).toHaveBeenCalledWith({ page: 1, limit: 100 });
    expect(api.getEquipmentOverview).toHaveBeenCalledWith("p1");
    expect(api.listEquipmentWarnings).toHaveBeenCalledWith("p1");
    expect(screen.getByText(/服务进程内存中，服务重启后丢失/)).toBeTruthy();
    expect(screen.getByText(/不代表法定特种设备检验/)).toBeTruthy();

    const tabs = screen.getAllByRole("tab").map((tab) => tab.textContent);
    expect(tabs).toEqual([
      "设备总览",
      "设备档案",
      "设备分类",
      "设备进场",
      "设备使用",
      "设备检查",
      "设备保养",
      "故障管理",
      "维修管理",
      "设备调拨",
      "设备退场",
      "设备费用",
      "设备档案与预警",
    ]);
  });

  it("设备总览展示后端计算的统计与趋势", async () => {
    await renderLoaded();

    expect(screen.getByText("设备总数")).toBeTruthy();
    expect(screen.getByText("逾期未保养")).toBeTruthy();
    expect(screen.getByText("设备利用率")).toBeTruthy();
    expect(screen.getByText("33.33%")).toBeTruthy();
    expect(screen.getAllByText("9,700.00").length).toBeGreaterThan(0);
    expect(screen.getByText("土方机械：3")).toBeTruthy();
    const trend = screen.getByRole("table", { name: "设备进退场趋势" });
    expect(within(trend).getByText("2026-12")).toBeTruthy();
  });

  it("设备档案支持创建、编辑与停用二次确认", async () => {
    await renderLoaded();
    const panel = openTab("设备档案");
    vi.mocked(api.createEquipment).mockResolvedValue({ ...equipment, id: "e2" });

    fireEvent.change(within(panel).getByLabelText("设备名称"), { target: { value: "汽车吊" } });
    selectOption(within(panel).getByLabelText("设备分类"), "EARTH");
    fireEvent.click(within(panel).getByRole("button", { name: "创建设备" }));

    await waitFor(() => expect(api.createEquipment).toHaveBeenCalledTimes(1));
    const payload = vi.mocked(api.createEquipment).mock.calls[0][1];
    expect(payload.name).toBe("汽车吊");
    expect(payload.category).toBe("EARTH");

    await waitFor(() => expect(api.listEquipment).toHaveBeenCalledTimes(2));
    expect(screen.getByText("设备档案已创建")).toBeTruthy();

    fireEvent.click(within(panel).getByRole("button", { name: "编辑" }));
    fireEvent.change(within(panel).getByLabelText("设备名称"), { target: { value: "汽车吊-2" } });
    vi.mocked(api.updateEquipment).mockResolvedValue({ ...equipment, name: "汽车吊-2" });
    fireEvent.click(within(panel).getByRole("button", { name: "保存修改" }));
    await waitFor(() => expect(api.updateEquipment).toHaveBeenCalledWith("p1", "e1", expect.objectContaining({ name: "汽车吊-2" })));

    const confirmSpy = vi.spyOn(window, "confirm").mockReturnValue(true);
    vi.mocked(api.disableEquipment).mockResolvedValue({ ...equipment, status: "disabled" });
    fireEvent.click(within(panel).getByRole("button", { name: "停用" }));
    await waitFor(() => expect(confirmSpy).toHaveBeenCalled());
    await waitFor(() => expect(api.disableEquipment).toHaveBeenCalledWith("p1", "e1", expect.anything()));
    confirmSpy.mockRestore();
  });

  it("设备分类支持新增字典项", async () => {
    await renderLoaded();
    const panel = openTab("设备分类");
    vi.mocked(api.createEquipmentCategory).mockResolvedValue({ ...category, id: "c2", code: "TRUCK", name: "自卸车", system: false });

    fireEvent.change(within(panel).getByLabelText("字典编码"), { target: { value: "TRUCK" } });
    fireEvent.change(within(panel).getByLabelText("字典名称"), { target: { value: "自卸车" } });
    fireEvent.click(within(panel).getByRole("button", { name: "新增字典项" }));

    await waitFor(() =>
      expect(api.createEquipmentCategory).toHaveBeenCalledWith("p1", expect.objectContaining({ kind: "category", code: "TRUCK", name: "自卸车" })),
    );
  });

  it("进场登记与验收：验收不通过必须填写原因", async () => {
    await renderLoaded();
    const panel = openTab("设备进场");
    vi.mocked(api.createEquipmentEntry).mockResolvedValue(entry);

    selectOption(within(panel).getByLabelText("进场设备"), "e1");
    fireEvent.click(within(panel).getByRole("button", { name: "登记进场" }));
    await waitFor(() => expect(api.createEquipmentEntry).toHaveBeenCalledWith("p1", expect.objectContaining({ equipment_id: "e1" })));
    expect(screen.getByText("设备进场已登记，等待验收")).toBeTruthy();

    fireEvent.click(within(panel).getByRole("button", { name: "验收" }));
    const region = screen.getByRole("region", { name: "进场验收" });
    selectOption(within(region).getByLabelText("验收结果"), "rejected");
    fireEvent.change(within(region).getByLabelText("验收人员"), { target: { value: "李四" } });
    fireEvent.click(within(region).getByRole("button", { name: "提交验收" }));
    expect(within(region).getByText(/不通过原因/)).toBeTruthy();
    expect(api.acceptEquipmentEntry).not.toHaveBeenCalled();

    fireEvent.change(within(region).getByLabelText("不通过原因"), { target: { value: "安全装置缺失" } });
    vi.mocked(api.acceptEquipmentEntry).mockResolvedValue({ ...entry, result: "rejected", acceptor: "李四", reason: "安全装置缺失" });
    fireEvent.click(within(region).getByRole("button", { name: "提交验收" }));
    await waitFor(() =>
      expect(api.acceptEquipmentEntry).toHaveBeenCalledWith("p1", "n1", expect.objectContaining({ result: "rejected", reason: "安全装置缺失" })),
    );
  });

  it("设备分配只提供可分配设备并提交使用记录", async () => {
    await renderLoaded();
    const panel = openTab("设备使用");
    vi.mocked(api.createEquipmentUsage).mockResolvedValue(usage);

    const options = within(within(panel).getByLabelText("分配设备")).getAllByRole("option").map((item) => item.getAttribute("value"));
    expect(options).toContain("e1");

    selectOption(within(panel).getByLabelText("分配设备"), "e1");
    fireEvent.change(within(panel).getByLabelText("施工区域"), { target: { value: "东区" } });
    fireEvent.click(within(panel).getByRole("button", { name: "分配使用" }));
    await waitFor(() =>
      expect(api.createEquipmentUsage).toHaveBeenCalledWith("p1", expect.objectContaining({ equipment_id: "e1", area: "东区" })),
    );
  });

  it("检查记录可生成维修申请，检查计划可创建", async () => {
    await renderLoaded();
    const panel = openTab("设备检查");
    vi.mocked(api.convertEquipmentCheck).mockResolvedValue({ ...check, repair_id: "r9" });

    fireEvent.click(within(panel).getByRole("button", { name: "生成维修申请" }));
    await waitFor(() => expect(api.convertEquipmentCheck).toHaveBeenCalledWith("p1", "k1", expect.objectContaining({ target: "repair" })));
    expect(screen.getByText("已生成维修申请")).toBeTruthy();

    vi.mocked(api.createEquipmentCheckPlan).mockResolvedValue(checkPlan);
    selectOption(within(panel).getByLabelText("计划设备"), "e1");
    fireEvent.click(within(panel).getByRole("button", { name: "创建检查计划" }));
    await waitFor(() => expect(api.createEquipmentCheckPlan).toHaveBeenCalledWith("p1", expect.objectContaining({ equipment_id: "e1" })));
  });

  it("保养计划可创建并完成保养回写下次日期", async () => {
    await renderLoaded();
    const panel = openTab("设备保养");
    vi.mocked(api.createEquipmentMaintenancePlan).mockResolvedValue(maintenance);
    expect(within(panel).getAllByText("已逾期").length).toBeGreaterThan(0);

    selectOption(within(panel).getByLabelText("保养设备"), "e1");
    fireEvent.click(within(panel).getByRole("button", { name: "创建保养计划" }));
    await waitFor(() => expect(api.createEquipmentMaintenancePlan).toHaveBeenCalledWith("p1", expect.objectContaining({ equipment_id: "e1" })));

    fireEvent.click(within(panel).getByRole("button", { name: "完成保养" }));
    const region = screen.getByRole("region", { name: "完成保养" });
    fireEvent.change(within(region).getByLabelText("完成保养责任人"), { target: { value: "王五" } });
    fireEvent.change(within(region).getByLabelText("下次保养日期"), { target: { value: "2027-01-15" } });
    vi.mocked(api.completeEquipmentMaintenance).mockResolvedValue({ ...maintenance, status: "completed", next_planned_date: "2027-01-15" });
    fireEvent.click(within(region).getByRole("button", { name: "确认完成" }));
    await waitFor(() =>
      expect(api.completeEquipmentMaintenance).toHaveBeenCalledWith(
        "p1",
        "m1",
        expect.objectContaining({ performer: "王五", next_planned_date: "2027-01-15" }),
      ),
    );
  });

  it("故障登记提交到后端", async () => {
    await renderLoaded();
    const panel = openTab("故障管理");
    vi.mocked(api.createEquipmentFault).mockResolvedValue(fault);

    selectOption(within(panel).getByLabelText("故障设备"), "e1");
    fireEvent.change(within(panel).getByLabelText("故障描述"), { target: { value: "液压软管渗油" } });
    fireEvent.click(within(panel).getByRole("button", { name: "登记故障" }));
    await waitFor(() =>
      expect(api.createEquipmentFault).toHaveBeenCalledWith("p1", expect.objectContaining({ equipment_id: "e1", description: "液压软管渗油" })),
    );
    expect(within(panel).getByText(/渗油可能造成滑倒/)).toBeTruthy();
  });

  it("维修验收通过后提交验收结果", async () => {
    await renderLoaded();
    const panel = openTab("维修管理");
    fireEvent.click(within(panel).getByRole("button", { name: "验收" }));
    const region = screen.getByRole("region", { name: "维修验收" });
    fireEvent.change(within(region).getByLabelText("维修验收人员"), { target: { value: "项目经理" } });
    vi.mocked(api.acceptEquipmentRepair).mockResolvedValue({ ...repair, status: "completed", acceptance_result: "passed" });
    fireEvent.click(within(region).getByRole("button", { name: "提交验收" }));
    await waitFor(() =>
      expect(api.acceptEquipmentRepair).toHaveBeenCalledWith("p1", "r1", expect.objectContaining({ result: "passed", acceptor: "项目经理" })),
    );
  });

  it("设备调拨创建与验收", async () => {
    await renderLoaded();
    const panel = openTab("设备调拨");
    vi.mocked(api.createEquipmentTransfer).mockResolvedValue(transfer);

    selectOption(within(panel).getByLabelText("调拨设备"), "e1");
    selectOption(within(panel).getByLabelText("调入项目"), "p2");
    fireEvent.change(within(panel).getByLabelText("调拨原因"), { target: { value: "项目间调配" } });
    fireEvent.click(within(panel).getByRole("button", { name: "创建调拨单" }));
    await waitFor(() =>
      expect(api.createEquipmentTransfer).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({ equipment_id: "e1", to_project_id: "p2", reason: "项目间调配" }),
      ),
    );

    fireEvent.click(within(panel).getByRole("button", { name: "验收" }));
    const region = screen.getByRole("region", { name: "调拨验收" });
    fireEvent.change(within(region).getByLabelText("调拨验收人员"), { target: { value: "孙七" } });
    vi.mocked(api.acceptEquipmentTransfer).mockResolvedValue({ ...transfer, status: "accepted" });
    fireEvent.click(within(region).getByRole("button", { name: "提交验收" }));
    await waitFor(() => expect(api.acceptEquipmentTransfer).toHaveBeenCalledWith("p1", "t1", expect.objectContaining({ acceptor: "孙七" })));
  });

  it("设备退场申请与退场验收", async () => {
    await renderLoaded();
    const panel = openTab("设备退场");
    vi.mocked(api.createEquipmentExit).mockResolvedValue(exit);

    selectOption(within(panel).getByLabelText("退场设备"), "e1");
    fireEvent.change(within(panel).getByLabelText("退场原因"), { target: { value: "工程完工" } });
    fireEvent.click(within(panel).getByRole("button", { name: "提交退场申请" }));
    await waitFor(() =>
      expect(api.createEquipmentExit).toHaveBeenCalledWith("p1", expect.objectContaining({ equipment_id: "e1", reason: "工程完工" })),
    );

    fireEvent.click(within(panel).getByRole("button", { name: "验收" }));
    const region = screen.getByRole("region", { name: "退场验收" });
    fireEvent.change(within(region).getByLabelText("退场验收人员"), { target: { value: "张三" } });
    vi.mocked(api.acceptEquipmentExit).mockResolvedValue({ ...exit, status: "approved", result: "passed" });
    fireEvent.click(within(region).getByRole("button", { name: "提交验收" }));
    await waitFor(() => expect(api.acceptEquipmentExit).toHaveBeenCalledWith("p1", "x1", expect.objectContaining({ acceptor: "张三" })));
  });

  it("设备费用登记并按来源展示统计", async () => {
    await renderLoaded();
    const panel = openTab("设备费用");
    expect(within(panel).getAllByText(/1,700\.00/).length).toBeGreaterThan(0);

    selectOption(within(panel).getByLabelText("费用设备"), "e1");
    fireEvent.change(within(panel).getByLabelText("费用金额"), { target: { value: "8000" } });
    vi.mocked(api.createEquipmentCost).mockResolvedValue(cost);
    fireEvent.click(within(panel).getByRole("button", { name: "登记费用" }));
    await waitFor(() =>
      expect(api.createEquipmentCost).toHaveBeenCalledWith("p1", expect.objectContaining({ equipment_id: "e1", amount: "8000" })),
    );
  });

  it("设备档案与预警展示预警来源与规则", async () => {
    await renderLoaded();
    const panel = openTab("设备档案与预警");

    expect(within(panel).getAllByText("保养逾期").length).toBeGreaterThan(0);
    expect(within(panel).getByText(/计划保养日期早于今天且未完成/)).toBeTruthy();
    expect(within(panel).getByText(/EQM-20261201-0001/)).toBeTruthy();
    expect(within(panel).getAllByText("13").length).toBeGreaterThan(0);
    await waitFor(() => expect(api.listEquipmentArchive).toHaveBeenCalledWith("p1", { kind: undefined, keyword: undefined }));
  });

  it("切换项目后按新项目重新加载数据", async () => {
    await renderLoaded();

    selectOption(screen.getByLabelText("选择项目"), "p2");

    await waitFor(() => expect(api.listEquipment).toHaveBeenCalledWith("p2"));
    expect(api.getEquipmentOverview).toHaveBeenLastCalledWith("p2");
    expect(api.listEquipmentWarnings).toHaveBeenLastCalledWith("p2");
  });

  it("接口失败时展示错误与重试", async () => {
    vi.mocked(api.listEquipment).mockRejectedValueOnce(new Error("boom"));
    render(<EquipmentWorkspace />);
    await screen.findByText(/设备数据加载失败/);

    fireEvent.click(screen.getByRole("button", { name: "重试" }));
    await waitFor(() => expect(screen.getByRole("tablist", { name: "设备管理分区" })).toBeTruthy());
    expect(api.listEquipment).toHaveBeenCalledTimes(2);
  });

  it("写操作失败时保留后端错误信息", async () => {
    await renderLoaded();
    const panel = openTab("设备分类");
    vi.mocked(api.createEquipmentCategory).mockRejectedValue(new Error("字典编码已存在"));

    fireEvent.change(within(panel).getByLabelText("字典编码"), { target: { value: "EARTH" } });
    fireEvent.change(within(panel).getByLabelText("字典名称"), { target: { value: "土方机械" } });
    fireEvent.click(within(panel).getByRole("button", { name: "新增字典项" }));

    await waitFor(() => expect(screen.getByText(/操作失败/)).toBeTruthy());
  });

  it("提交进行中禁止重复提交", async () => {
    await renderLoaded();
    const panel = openTab("设备分类");
    let release: (value: api.EquipmentCategory) => void = () => {};
    vi.mocked(api.createEquipmentCategory).mockImplementation(
      () => new Promise<api.EquipmentCategory>((resolve) => {
        release = resolve;
      }),
    );

    fireEvent.change(within(panel).getByLabelText("字典编码"), { target: { value: "TRUCK" } });
    fireEvent.change(within(panel).getByLabelText("字典名称"), { target: { value: "自卸车" } });
    const button = within(panel).getByRole("button", { name: "新增字典项" });
    fireEvent.click(button);
    await waitFor(() => expect(within(panel).getByRole("button", { name: "提交中…" })).toBeTruthy());

    fireEvent.click(within(panel).getByRole("button", { name: "提交中…" }));
    expect(api.createEquipmentCategory).toHaveBeenCalledTimes(1);

    release(category);
    await waitFor(() => expect(within(panel).getByRole("button", { name: "新增字典项" })).toBeTruthy());
  });

  const siteLogUsage = (overrides: Partial<api.SiteLogEquipmentUsage> = {}): api.SiteLogEquipmentUsage => ({
    site_log_id: "log-1",
    log_no: "LOG-20260105-001",
    log_date: "2026-01-05",
    construction_location: "A区",
    equipment_id: "e1",
    equipment_name: "履带式挖掘机",
    equipment_no: "EQ-001",
    machine_shift: "2.00",
    usage_hours: "8.00",
    work_status: "正常",
    fault_status: "无",
    remark: "现场快照",
    ...overrides,
  });

  async function openArchiveDetail(usages: api.SiteLogEquipmentUsage[]) {
    vi.mocked(api.getEquipmentArchive).mockResolvedValue(
      envelope({ ...archive, equipment: { ...equipment, site_log_usages: usages } }),
    );
    await renderLoaded();
    const panel = openTab("设备档案");
    fireEvent.click(within(panel).getByRole("button", { name: "完整档案" }));
    await within(panel).findByText("施工日志投入记录");
    return panel;
  }

  it("设备详情展示施工日志投入摘要与来源入口", async () => {
    const panel = await openArchiveDetail([siteLogUsage()]);
    expect(within(panel).getByText("LOG-20260105-001")).toBeTruthy();
    expect(within(panel).getByText("A区")).toBeTruthy();
    expect(within(panel).getAllByText("履带式挖掘机").length).toBeGreaterThan(0);
    expect(within(panel).getByText("EQ-001")).toBeTruthy();
    expect(within(panel).getByText("现场快照")).toBeTruthy();
    const link = within(panel).getByRole("link", { name: "查看来源日志" });
    expect(link.getAttribute("href")).toBe("/site-logs?logId=log-1");
  });

  it("设备详情无关联投入记录时展示明确空状态", async () => {
    const panel = await openArchiveDetail([]);
    expect(within(panel).getByText("暂无关联的施工日志投入记录。")).toBeTruthy();
  });

  it("设备详情加载失败时展示真实错误且不伪造空状态", async () => {
    vi.mocked(api.getEquipmentArchive).mockRejectedValue(new Error("设备档案加载失败：网络异常"));
    await renderLoaded();
    const panel = openTab("设备档案");
    fireEvent.click(within(panel).getByRole("button", { name: "完整档案" }));
    expect(await within(panel).findByText(/设备档案加载失败：网络异常/)).toBeTruthy();
    expect(within(panel).queryByText("暂无关联的施工日志投入记录。")).toBeNull();
  });

  it("设备详情展示多条施工日志投入记录", async () => {
    const panel = await openArchiveDetail([
      siteLogUsage(),
      siteLogUsage({
        site_log_id: "log-2",
        log_no: "LOG-20260106-002",
        log_date: "2026-01-06",
        construction_location: "B区",
        machine_shift: "3.00",
        usage_hours: "12.00",
        fault_status: "轻微故障",
        remark: "第二条",
      }),
    ]);
    expect(within(panel).getByText("LOG-20260105-001")).toBeTruthy();
    expect(within(panel).getByText("LOG-20260106-002")).toBeTruthy();
    expect(within(panel).getByText("轻微故障")).toBeTruthy();
    expect(within(panel).getAllByRole("link", { name: "查看来源日志" })).toHaveLength(2);
  });

  it("设备详情来源日志跳转携带对应日志 ID", async () => {
    const panel = await openArchiveDetail([
      siteLogUsage({ site_log_id: "special log/1", log_no: "LOG-SPECIAL" }),
    ]);
    const link = within(panel).getByRole("link", { name: "查看来源日志" });
    expect(link.getAttribute("href")).toBe("/site-logs?logId=special%20log%2F1");
  });
});
