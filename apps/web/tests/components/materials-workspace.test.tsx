import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { MaterialsWorkspace } from "@/app/(app)/materials/materials-workspace";
import * as api from "@/lib/api-client";

vi.mock("@/lib/api-client", async (importOriginal) => {
  const original = await importOriginal<typeof import("@/lib/api-client")>();
  return {
    ...original,
    listProjects: vi.fn(),
    getMaterialsOverview: vi.fn(),
    listMaterialCategories: vi.fn(),
    getMaterialCategory: vi.fn(),
    createMaterialCategory: vi.fn(),
    updateMaterialCategory: vi.fn(),
    disableMaterialCategory: vi.fn(),
    deleteMaterialCategory: vi.fn(),
    listMaterialUnits: vi.fn(),
    getMaterialUnit: vi.fn(),
    createMaterialUnit: vi.fn(),
    updateMaterialUnit: vi.fn(),
    disableMaterialUnit: vi.fn(),
    deleteMaterialUnit: vi.fn(),
    listMaterials: vi.fn(),
    getMaterial: vi.fn(),
    createMaterial: vi.fn(),
    updateMaterial: vi.fn(),
    disableMaterial: vi.fn(),
    deleteMaterial: vi.fn(),
    listMaterialWarehouses: vi.fn(),
    getMaterialWarehouse: vi.fn(),
    createMaterialWarehouse: vi.fn(),
    updateMaterialWarehouse: vi.fn(),
    disableMaterialWarehouse: vi.fn(),
    deleteMaterialWarehouse: vi.fn(),
    listStocks: vi.fn(),
    getStock: vi.fn(),
    updateStockMinStock: vi.fn(),
    listStockMovements: vi.fn(),
    listMaterialReceipts: vi.fn(),
    getMaterialReceipt: vi.fn(),
    createMaterialReceipt: vi.fn(),
    updateMaterialReceipt: vi.fn(),
    confirmMaterialReceipt: vi.fn(),
    reverseMaterialReceipt: vi.fn(),
    listMaterialIssues: vi.fn(),
    getMaterialIssue: vi.fn(),
    createMaterialIssue: vi.fn(),
    updateMaterialIssue: vi.fn(),
    confirmMaterialIssue: vi.fn(),
    listMaterialTransfers: vi.fn(),
    getMaterialTransfer: vi.fn(),
    createMaterialTransfer: vi.fn(),
    confirmMaterialTransfer: vi.fn(),
    completeMaterialTransfer: vi.fn(),
    listStocktakes: vi.fn(),
    getStocktake: vi.fn(),
    createStocktake: vi.fn(),
    updateStocktake: vi.fn(),
    submitStocktake: vi.fn(),
    confirmStocktake: vi.fn(),
    listMaterialAlerts: vi.fn(),
    listMaterialRequisitions: vi.fn(),
    getRequisitionSummary: vi.fn(),
    getMaterialRequisition: vi.fn(),
    createMaterialRequisition: vi.fn(),
    updateMaterialRequisition: vi.fn(),
    confirmMaterialRequisition: vi.fn(),
    listMaterialReturns: vi.fn(),
    getMaterialReturn: vi.fn(),
    createMaterialReturn: vi.fn(),
    confirmMaterialReturn: vi.fn(),
  };
});

const createdAt = "2026-03-01T00:00:00Z";
const updatedAt = "2026-03-12T00:00:00Z";

const project: api.Project = {
  id: "p1",
  code: "PRJ-01",
  name: "示例项目",
  status: "active",
  start_date: null,
  end_date: null,
  description: null,
};

const secondProject: api.Project = {
  ...project,
  id: "p2",
  code: "PRJ-02",
  name: "第二个项目",
};

const category: api.MaterialCategory = {
  id: "cat1",
  project_id: "p1",
  code: "CAT-01",
  name: "钢材",
  parent_id: null,
  note: "结构材料",
  sort_order: 0,
  status: "active",
  created_at: createdAt,
  updated_at: createdAt,
};

const unit: api.UnitOfMeasure = {
  id: "unit1",
  project_id: "p1",
  code: "T",
  name: "吨",
  note: "",
  status: "active",
  created_at: createdAt,
  updated_at: createdAt,
};

const material: api.Material = {
  id: "mat1",
  project_id: "p1",
  code: "MAT-001",
  name: "螺纹钢",
  category_id: "cat1",
  unit_id: "unit1",
  specification: "HRB400 Φ20",
  brand: "",
  technical_params: "符合国标",
  note: "",
  min_stock: "10.000",
  status: "active",
  created_at: createdAt,
  updated_at: updatedAt,
};

const secondMaterial: api.Material = {
  ...material,
  id: "mat2",
  code: "MAT-002",
  name: "第二种物料",
};

const warehouse: api.Warehouse = {
  id: "wh1",
  project_id: "p1",
  code: "WH-01",
  name: "中心仓库",
  address: "现场北区",
  manager: "王仓管",
  contact: "13800000000",
  note: "",
  status: "active",
  created_at: createdAt,
  updated_at: createdAt,
};

const stock: api.Stock = {
  id: "stock1",
  project_id: "p1",
  material_id: "mat1",
  material_code: "MAT-001",
  material_name: "螺纹钢",
  warehouse_id: "wh1",
  warehouse_code: "WH-01",
  warehouse_name: "中心仓库",
  quantity: "120.000",
  available_quantity: "110.000",
  locked_quantity: "10.000",
  cumulative_in: "130.000",
  cumulative_out: "10.000",
  min_stock: "10.000",
  last_movement_at: "2026-03-08T09:00:00Z",
};

const line: api.MaterialDocumentLine = {
  id: "line1",
  line_no: 1,
  material_id: "mat1",
  material_code: "MAT-001",
  material_name: "螺纹钢",
  specification: "HRB400 Φ20",
  unit_code: "T",
  unit_name: "吨",
  quantity: "5.000",
  note: "",
};

const stocktakeLine: api.MaterialStocktakeLine = {
  ...line,
  system_quantity: "119.000",
  actual_quantity: "120.000",
  variance: "1.000",
  result: "gain",
};

const movement: api.StockMovement = {
  project_id: "p1",
  id: "mv1",
  material_id: "mat1",
  material_code: "MAT-001",
  material_name: "螺纹钢",
  warehouse_id: "wh1",
  warehouse_code: "WH-01",
  warehouse_name: "中心仓库",
  direction: "in",
  quantity: "5.000",
  before_quantity: "115.000",
  after_quantity: "120.000",
  balance_before: "115.000",
  balance_after: "120.000",
  document_type: "receipt",
  document_id: "rc1",
  document_code: "RC-001",
  date: "2026-03-08",
  operator: "张三",
  reason: "采购入库",
  note: "",
  reference_document_type: null,
  reference_document_id: null,
  reference_document_code: null,
  counterparty_warehouse_id: null,
  counterparty_warehouse_name: null,
  created_at: "2026-03-08T09:00:00Z",
};

const receipt: api.MaterialReceipt = {
  id: "rc1",
  project_id: "p1",
  code: "RC-001",
  warehouse_id: "wh1",
  warehouse_code: "WH-01",
  warehouse_name: "中心仓库",
  date: "2026-03-08",
  supplier: "华东钢材",
  operator: "张三",
  reason: "采购入库",
  note: "",
  lines: [line],
  status: "draft",
  reversal_id: null,
  reversal_code: null,
  reversed_at: null,
  confirmed_at: null,
  created_at: createdAt,
  updated_at: updatedAt,
};

const issue: api.MaterialIssue = {
  id: "is1",
  project_id: "p1",
  code: "IS-001",
  warehouse_id: "wh1",
  warehouse_code: "WH-01",
  warehouse_name: "中心仓库",
  date: "2026-03-09",
  requester: "李四",
  department: "工程部",
  use_location: "3 号楼",
  operator: "王五",
  reason: "主体施工",
  note: "",
  lines: [line],
  status: "draft",
  confirmed_at: null,
  created_at: createdAt,
  updated_at: updatedAt,
};

const transfer: api.MaterialTransfer = {
  id: "tf1",
  project_id: "p1",
  code: "TF-001",
  from_warehouse_id: "wh1",
  from_warehouse_code: "WH-01",
  from_warehouse_name: "中心仓库",
  to_warehouse_id: "wh2",
  to_warehouse_code: "WH-02",
  to_warehouse_name: "二号仓库",
  date: "2026-03-10",
  operator: "赵六",
  reason: "现场调拨",
  note: "",
  lines: [line],
  status: "draft",
  confirmed_at: null,
  completed_at: null,
  created_at: createdAt,
  updated_at: updatedAt,
};

const stocktake: api.MaterialStocktake = {
  id: "st1",
  project_id: "p1",
  code: "ST-001",
  warehouse_id: "wh1",
  warehouse_code: "WH-01",
  warehouse_name: "中心仓库",
  date: "2026-03-11",
  reason: "月度盘点",
  note: "",
  operator: "赵六",
  lines: [stocktakeLine],
  status: "draft",
  gain_quantity: "1.000",
  loss_quantity: "0.000",
  submitted_at: null,
  confirmed_at: null,
  created_at: createdAt,
  updated_at: updatedAt,
};

const alertRow: api.MaterialAlert = {
  project_id: "p1",
  material_id: "mat1",
  material_code: "MAT-001",
  material_name: "螺纹钢",
  category_id: "cat1",
  warehouse_id: "wh1",
  warehouse_code: "WH-01",
  warehouse_name: "中心仓库",
  current_quantity: "8.000",
  threshold: "10.000",
  shortage: "2.000",
  threshold_source: "stock",
};

const requisition: api.MaterialRequisition = {
  id: "rq1",
  project_id: "p1",
  code: "RQ-001",
  warehouse_id: "wh1",
  warehouse_code: "WH-01",
  warehouse_name: "中心仓库",
  date: "2026-03-12",
  requester: "孙七",
  department: "工程部",
  use_location: "2 号楼",
  purpose: "临边防护",
  operator: "周八",
  note: "",
  lines: [line],
  status: "draft",
  confirmed_at: null,
  created_at: createdAt,
  updated_at: updatedAt,
  returned_quantity: "0.000",
};

const returnRow: api.MaterialReturn = {
  id: "rt1",
  project_id: "p1",
  code: "RT-001",
  requisition_id: "rq1",
  requisition_code: "RQ-001",
  warehouse_id: "wh1",
  warehouse_code: "WH-01",
  warehouse_name: "中心仓库",
  date: "2026-03-13",
  reason: "剩余退库",
  operator: "周八",
  note: "",
  lines: [line],
  status: "draft",
  confirmed_at: null,
  created_at: createdAt,
  updated_at: updatedAt,
};

const overview: api.MaterialsOverview = {
  project_id: "p1",
  category_count: 1,
  unit_count: 1,
  material_count: 1,
  warehouse_count: 1,
  stock_record_count: 1,
  movement_count: 1,
  receipt_count: 1,
  issue_count: 1,
  transfer_count: 1,
  stocktake_count: 1,
  requisition_count: 1,
  return_count: 1,
  draft_document_count: 7,
  confirmed_document_count: 0,
  total_quantity: "120.000",
  available_quantity: "110.000",
  locked_quantity: "10.000",
  alert_count: 1,
};

const requisitionSummary: api.RequisitionSummary = {
  project_id: "p1",
  requisition_count: 1,
  confirmed_count: 0,
  draft_count: 1,
  total_quantity: "5.000",
  materials: [
    {
      material_id: "mat1",
      material_code: "MAT-001",
      material_name: "螺纹钢",
      specification: "HRB400 Φ20",
      unit_code: "T",
      unit_name: "吨",
      requisition_count: 1,
      line_count: 1,
      quantity: "5.000",
      confirmed_quantity: "0.000",
      draft_quantity: "5.000",
    },
  ],
};

const envelope = <T,>(data: T): api.ApiEnvelope<T> => ({ data });

function setDefaults() {
  vi.clearAllMocks();
  vi.mocked(api.listProjects).mockResolvedValue(envelope([project, secondProject]));
  vi.mocked(api.getMaterialsOverview).mockResolvedValue(envelope(overview));
  vi.mocked(api.listMaterialCategories).mockResolvedValue(envelope([category]));
  vi.mocked(api.listMaterialUnits).mockResolvedValue(envelope([unit]));
  vi.mocked(api.listMaterials).mockResolvedValue(envelope([material]));
  vi.mocked(api.listMaterialWarehouses).mockResolvedValue(envelope([warehouse]));
  vi.mocked(api.listStocks).mockResolvedValue(envelope([stock]));
  vi.mocked(api.listStockMovements).mockResolvedValue(envelope([movement]));
  vi.mocked(api.listMaterialReceipts).mockResolvedValue(envelope([receipt]));
  vi.mocked(api.listMaterialIssues).mockResolvedValue(envelope([issue]));
  vi.mocked(api.listMaterialTransfers).mockResolvedValue(envelope([transfer]));
  vi.mocked(api.listStocktakes).mockResolvedValue(envelope([stocktake]));
  vi.mocked(api.listMaterialAlerts).mockResolvedValue(envelope([alertRow]));
  vi.mocked(api.listMaterialRequisitions).mockResolvedValue(envelope([requisition]));
  vi.mocked(api.getRequisitionSummary).mockResolvedValue(envelope(requisitionSummary));
  vi.mocked(api.listMaterialReturns).mockResolvedValue(envelope([returnRow]));

  vi.mocked(api.createMaterialCategory).mockResolvedValue(category);
  vi.mocked(api.updateMaterialCategory).mockResolvedValue(category);
  vi.mocked(api.disableMaterialCategory).mockResolvedValue({ ...category, status: "disabled" });
  vi.mocked(api.deleteMaterialCategory).mockResolvedValue(undefined);
  vi.mocked(api.createMaterialUnit).mockResolvedValue(unit);
  vi.mocked(api.updateMaterialUnit).mockResolvedValue(unit);
  vi.mocked(api.disableMaterialUnit).mockResolvedValue({ ...unit, status: "disabled" });
  vi.mocked(api.deleteMaterialUnit).mockResolvedValue(undefined);
  vi.mocked(api.createMaterial).mockResolvedValue(material);
  vi.mocked(api.updateMaterial).mockResolvedValue(material);
  vi.mocked(api.disableMaterial).mockResolvedValue({ ...material, status: "disabled" });
  vi.mocked(api.deleteMaterial).mockResolvedValue(undefined);
  vi.mocked(api.createMaterialWarehouse).mockResolvedValue(warehouse);
  vi.mocked(api.updateMaterialWarehouse).mockResolvedValue(warehouse);
  vi.mocked(api.disableMaterialWarehouse).mockResolvedValue({ ...warehouse, status: "disabled" });
  vi.mocked(api.deleteMaterialWarehouse).mockResolvedValue(undefined);
  vi.mocked(api.updateStockMinStock).mockResolvedValue(stock);
  vi.mocked(api.createMaterialReceipt).mockResolvedValue(receipt);
  vi.mocked(api.updateMaterialReceipt).mockResolvedValue(receipt);
  vi.mocked(api.confirmMaterialReceipt).mockResolvedValue({ ...receipt, status: "confirmed" });
  vi.mocked(api.reverseMaterialReceipt).mockResolvedValue(receipt);
  vi.mocked(api.createMaterialIssue).mockResolvedValue(issue);
  vi.mocked(api.updateMaterialIssue).mockResolvedValue(issue);
  vi.mocked(api.confirmMaterialIssue).mockResolvedValue({ ...issue, status: "confirmed" });
  vi.mocked(api.createMaterialTransfer).mockResolvedValue(transfer);
  vi.mocked(api.confirmMaterialTransfer).mockResolvedValue({ ...transfer, status: "confirmed" });
  vi.mocked(api.completeMaterialTransfer).mockResolvedValue({ ...transfer, status: "completed" });
  vi.mocked(api.createStocktake).mockResolvedValue(stocktake);
  vi.mocked(api.updateStocktake).mockResolvedValue(stocktake);
  vi.mocked(api.submitStocktake).mockResolvedValue({ ...stocktake, status: "submitted" });
  vi.mocked(api.confirmStocktake).mockResolvedValue({ ...stocktake, status: "confirmed" });
  vi.mocked(api.createMaterialRequisition).mockResolvedValue(requisition);
  vi.mocked(api.updateMaterialRequisition).mockResolvedValue(requisition);
  vi.mocked(api.confirmMaterialRequisition).mockResolvedValue({ ...requisition, status: "confirmed" });
  vi.mocked(api.createMaterialReturn).mockResolvedValue(returnRow);
  vi.mocked(api.confirmMaterialReturn).mockResolvedValue({ ...returnRow, status: "confirmed" });
}

function section(name: string) {
  return screen.getByRole("region", { name });
}

function formFor(label: string) {
  const form = screen.getByLabelText(label).closest("form");
  expect(form).not.toBeNull();
  return form as HTMLFormElement;
}

function rowWith(sectionName: string, text: string) {
  const row = within(section(sectionName)).getByText(text).closest("tr");
  expect(row).not.toBeNull();
  return row as HTMLElement;
}

function openTab(name: string) {
  fireEvent.click(screen.getByRole("tab", { name }));
}

function confirmAction(name: string) {
  const dialog = screen.getByTestId("confirm-dialog");
  fireEvent.click(within(dialog).getByRole("button", { name }));
}

async function renderLoaded() {
  render(<MaterialsWorkspace />);
  await waitFor(() => expect(screen.getAllByRole("tab")).toHaveLength(12));
  openTab("物料档案");
  await waitFor(() => expect(within(section("物料档案")).getByText("螺纹钢")).toBeTruthy());
}

describe("MaterialsWorkspace", () => {
  beforeEach(() => {
    setDefaults();
  });

  it("loads real API data and supports twelve navigable sections", async () => {
    render(<MaterialsWorkspace />);
    expect(screen.getByText(/正在加载项目列表/)).toBeTruthy();
    await waitFor(() => expect(screen.getAllByRole("tab")).toHaveLength(12));
    await waitFor(() => expect(screen.getByText("库存总量")).toBeTruthy());
    expect(api.listProjects).toHaveBeenCalledWith({ page: 1, limit: 100 });
    expect(api.getMaterialsOverview).toHaveBeenCalledWith("p1");
    expect(screen.getByText(/服务重启后全部丢失/)).toBeTruthy();

    for (const name of [
      "物料档案",
      "分类与单位",
      "仓库管理",
      "库存查询",
      "入库管理",
      "出库管理",
      "仓库调拨",
      "库存盘点",
      "库存预警",
      "项目领用与退库",
      "库存流水",
    ]) {
      openTab(name);
      expect(screen.getByRole("tab", { name }).getAttribute("aria-selected")).toBe("true");
    }
  });

  it("creates, edits and filters materials with backend field names", async () => {
    await renderLoaded();

    fireEvent.click(screen.getByRole("button", { name: "新增物料" }));
    const form = formFor("物料名称");
    fireEvent.change(within(form).getByLabelText("物料名称"), { target: { value: "水泥" } });
    fireEvent.change(within(form).getByLabelText("物料分类"), { target: { value: "cat1" } });
    fireEvent.change(within(form).getByLabelText("计量单位"), { target: { value: "unit1" } });
    fireEvent.change(within(form).getByLabelText("安全库存"), { target: { value: "5.000" } });
    fireEvent.click(within(form).getByRole("button", { name: "保存物料" }));
    await waitFor(() => expect(api.createMaterial).toHaveBeenCalledTimes(1));
    const createPayload = vi.mocked(api.createMaterial).mock.calls[0][1];
    expect(createPayload).toEqual(
      expect.objectContaining({
        name: "水泥",
        category_id: "cat1",
        unit_id: "unit1",
        min_stock: "5.000",
      }),
    );
    expect(createPayload).not.toHaveProperty("code");

    await waitFor(() => expect(within(section("物料档案")).getByText("螺纹钢")).toBeTruthy());
    fireEvent.click(within(rowWith("物料档案", "螺纹钢")).getByRole("button", { name: "编辑物料" }));
    const editForm = formFor("物料名称");
    fireEvent.change(within(editForm).getByLabelText("物料名称"), { target: { value: "螺纹钢 updated" } });
    fireEvent.click(within(editForm).getByRole("button", { name: "保存物料" }));
    await waitFor(() => expect(api.updateMaterial).toHaveBeenCalledWith("p1", "mat1", expect.objectContaining({ name: "螺纹钢 updated" })));

    await waitFor(() => expect(within(section("物料档案")).getByText("螺纹钢")).toBeTruthy());
    fireEvent.change(within(section("物料档案")).getByLabelText("物料关键词"), { target: { value: "不存在的物料" } });
    fireEvent.click(within(section("物料档案")).getByRole("button", { name: "搜索" }));
    expect(within(section("物料档案")).queryByText("螺纹钢")).toBeNull();
    fireEvent.click(within(section("物料档案")).getByRole("button", { name: "清除筛选" }));
    expect(within(section("物料档案")).getByText("螺纹钢")).toBeTruthy();
  });

  it("supports category and warehouse CRUD with confirmation", async () => {
    await renderLoaded();
    openTab("分类与单位");

    fireEvent.click(screen.getByRole("button", { name: "新增分类" }));
    const categoryForm = formFor("分类编码");
    fireEvent.change(within(categoryForm).getByLabelText("分类编码"), { target: { value: "CAT-02" } });
    fireEvent.change(within(categoryForm).getByLabelText("分类名称"), { target: { value: "混凝土" } });
    fireEvent.click(within(categoryForm).getByRole("button", { name: "保存分类" }));
    await waitFor(() => expect(api.createMaterialCategory).toHaveBeenCalledWith("p1", expect.objectContaining({ code: "CAT-02", name: "混凝土" })));

    await waitFor(() => expect(within(section("分类与单位")).getByText("钢材")).toBeTruthy());
    fireEvent.click(within(rowWith("分类与单位", "钢材")).getByRole("button", { name: "停用分类" }));
    confirmAction("停用");
    await waitFor(() => expect(api.disableMaterialCategory).toHaveBeenCalledWith("p1", "cat1"));

    fireEvent.click(screen.getByRole("button", { name: "新增单位" }));
    const unitForm = formFor("单位编码");
    fireEvent.change(within(unitForm).getByLabelText("单位编码"), { target: { value: "M3" } });
    fireEvent.change(within(unitForm).getByLabelText("单位名称"), { target: { value: "立方米" } });
    fireEvent.click(within(unitForm).getByRole("button", { name: "保存单位" }));
    await waitFor(() => expect(api.createMaterialUnit).toHaveBeenCalledWith("p1", expect.objectContaining({ code: "M3", name: "立方米" })));

    openTab("仓库管理");
    fireEvent.click(screen.getByRole("button", { name: "新增仓库" }));
    const warehouseForm = formFor("仓库编码");
    fireEvent.change(within(warehouseForm).getByLabelText("仓库编码"), { target: { value: "WH-02" } });
    fireEvent.change(within(warehouseForm).getByLabelText("仓库名称"), { target: { value: "北区仓库" } });
    fireEvent.click(within(warehouseForm).getByRole("button", { name: "保存仓库" }));
    await waitFor(() => expect(api.createMaterialWarehouse).toHaveBeenCalledWith("p1", expect.objectContaining({ code: "WH-02", name: "北区仓库" })));

    await waitFor(() => expect(within(section("仓库管理")).getByText("中心仓库")).toBeTruthy());
    fireEvent.click(within(rowWith("仓库管理", "中心仓库")).getByRole("button", { name: "删除仓库" }));
    confirmAction("删除");
    await waitFor(() => expect(api.deleteMaterialWarehouse).toHaveBeenCalledWith("p1", "wh1"));
  });

  it("creates and confirms receipts and issues with backend document fields", async () => {
    await renderLoaded();
    openTab("入库管理");

    fireEvent.click(screen.getByRole("button", { name: "新增入库单" }));
    const receiptForm = formFor("仓库");
    fireEvent.change(within(receiptForm).getByLabelText("仓库"), { target: { value: "wh1" } });
    fireEvent.change(within(receiptForm).getByLabelText("日期"), { target: { value: "2026-03-08" } });
    fireEvent.change(within(receiptForm).getByLabelText("供应商"), { target: { value: "供应商 A" } });
    fireEvent.change(within(receiptForm).getByLabelText("经办人"), { target: { value: "张三" } });
    fireEvent.change(within(receiptForm).getByLabelText("入库原因"), { target: { value: "采购补货" } });
    fireEvent.change(within(receiptForm).getByLabelText("备注"), { target: { value: "入库备注" } });
    fireEvent.change(within(receiptForm).getByLabelText("物料 1"), { target: { value: "mat1" } });
    fireEvent.change(within(receiptForm).getByLabelText("入库数量 1"), { target: { value: "2.000" } });
    fireEvent.change(within(receiptForm).getByLabelText("备注 1"), { target: { value: "明细备注" } });
    fireEvent.click(within(receiptForm).getByRole("button", { name: "保存入库单" }));
    await waitFor(() => expect(api.createMaterialReceipt).toHaveBeenCalledTimes(1));
    const receiptPayload = vi.mocked(api.createMaterialReceipt).mock.calls[0][1];
    expect(receiptPayload).toEqual(
      expect.objectContaining({
        warehouse_id: "wh1",
        date: "2026-03-08",
        supplier: "供应商 A",
        operator: "张三",
        reason: "采购补货",
        note: "入库备注",
        lines: [expect.objectContaining({ material_id: "mat1", quantity: "2.000", note: "明细备注" })],
      }),
    );
    expect(receiptPayload).not.toHaveProperty("source");
    expect(receiptPayload).not.toHaveProperty("receipt_date");

    await waitFor(() => expect(within(section("入库管理")).getByRole("button", { name: "确认入库单" })).toBeTruthy());
    fireEvent.click(within(section("入库管理")).getByRole("button", { name: "确认入库单" }));
    confirmAction("确认入库");
    await waitFor(() => expect(api.confirmMaterialReceipt).toHaveBeenCalledWith("p1", "rc1"));

    openTab("出库管理");
    fireEvent.click(screen.getByRole("button", { name: "新增出库单" }));
    const issueForm = formFor("仓库");
    fireEvent.change(within(issueForm).getByLabelText("仓库"), { target: { value: "wh1" } });
    fireEvent.change(within(issueForm).getByLabelText("日期"), { target: { value: "2026-03-09" } });
    fireEvent.change(within(issueForm).getByLabelText("领用人"), { target: { value: "李四" } });
    fireEvent.change(within(issueForm).getByLabelText("领用部门"), { target: { value: "工程部" } });
    fireEvent.change(within(issueForm).getByLabelText("使用位置"), { target: { value: "1 号楼" } });
    fireEvent.change(within(issueForm).getByLabelText("经办人"), { target: { value: "王五" } });
    fireEvent.change(within(issueForm).getByLabelText("出库原因"), { target: { value: "施工领用" } });
    fireEvent.change(within(issueForm).getByLabelText("备注"), { target: { value: "出库备注" } });
    fireEvent.change(within(issueForm).getByLabelText("物料 1"), { target: { value: "mat1" } });
    fireEvent.change(within(issueForm).getByLabelText("出库数量 1"), { target: { value: "3.000" } });
    fireEvent.click(within(issueForm).getByRole("button", { name: "保存出库单" }));
    await waitFor(() => expect(api.createMaterialIssue).toHaveBeenCalledTimes(1));
    const issuePayload = vi.mocked(api.createMaterialIssue).mock.calls[0][1];
    expect(issuePayload).toEqual(
      expect.objectContaining({
        warehouse_id: "wh1",
        date: "2026-03-09",
        requester: "李四",
        department: "工程部",
        use_location: "1 号楼",
        operator: "王五",
        reason: "施工领用",
        note: "出库备注",
        lines: [expect.objectContaining({ material_id: "mat1", quantity: "3.000" })],
      }),
    );
    expect(issuePayload).not.toHaveProperty("issue_date");

    await waitFor(() => expect(within(section("出库管理")).getByRole("button", { name: "确认出库单" })).toBeTruthy());
    fireEvent.click(within(section("出库管理")).getByRole("button", { name: "确认出库单" }));
    confirmAction("确认出库");
    await waitFor(() => expect(api.confirmMaterialIssue).toHaveBeenCalledWith("p1", "is1"));
  });

  it("handles transfers, stocktakes, alerts, requisitions, returns and movement queries", async () => {
    await renderLoaded();

    openTab("仓库调拨");
    fireEvent.click(within(section("仓库调拨")).getByRole("button", { name: "确认调拨单" }));
    confirmAction("确认调拨");
    await waitFor(() => expect(api.confirmMaterialTransfer).toHaveBeenCalledWith("p1", "tf1"));

    openTab("库存盘点");
    fireEvent.click(screen.getByRole("button", { name: "新增盘点单" }));
    const stocktakeForm = formFor("仓库");
    fireEvent.change(within(stocktakeForm).getByLabelText("仓库"), { target: { value: "wh1" } });
    fireEvent.change(within(stocktakeForm).getByLabelText("日期"), { target: { value: "2026-03-11" } });
    fireEvent.change(within(stocktakeForm).getByLabelText("经办人"), { target: { value: "赵六" } });
    fireEvent.change(within(stocktakeForm).getByLabelText("盘点原因"), { target: { value: "月度盘点" } });
    fireEvent.change(within(stocktakeForm).getByLabelText("备注"), { target: { value: "盘点备注" } });
    fireEvent.change(within(stocktakeForm).getByLabelText("物料 1"), { target: { value: "mat1" } });
    fireEvent.change(within(stocktakeForm).getByLabelText("实盘数量 1"), { target: { value: "121.000" } });
    fireEvent.change(within(stocktakeForm).getByLabelText("备注 1"), { target: { value: "盘盈" } });
    fireEvent.click(within(stocktakeForm).getByRole("button", { name: "保存盘点单" }));
    await waitFor(() => expect(api.createStocktake).toHaveBeenCalledTimes(1));
    const stocktakePayload = vi.mocked(api.createStocktake).mock.calls[0][1];
    expect(stocktakePayload).toEqual(
      expect.objectContaining({
        warehouse_id: "wh1",
        date: "2026-03-11",
        reason: "月度盘点",
        operator: "赵六",
        note: "盘点备注",
        lines: [expect.objectContaining({ material_id: "mat1", actual_quantity: "121.000", note: "盘盈" })],
      }),
    );
    expect(stocktakePayload.lines[0]).not.toHaveProperty("quantity");

    await waitFor(() => expect(within(section("库存盘点")).getByRole("button", { name: "提交盘点单" })).toBeTruthy());
    fireEvent.click(within(section("库存盘点")).getByRole("button", { name: "提交盘点单" }));
    confirmAction("提交盘点");
    await waitFor(() => expect(api.submitStocktake).toHaveBeenCalledWith("p1", "st1"));

    openTab("库存预警");
    expect(within(section("库存预警")).getByText("库存阈值")).toBeTruthy();
    fireEvent.change(within(section("库存预警")).getByLabelText("仓库筛选"), { target: { value: "wh1" } });

    openTab("项目领用与退库");
    fireEvent.click(within(section("项目领用与退库")).getByRole("button", { name: "确认领用单" }));
    confirmAction("确认领用");
    await waitFor(() => expect(api.confirmMaterialRequisition).toHaveBeenCalledWith("p1", "rq1"));

    await waitFor(() => expect(within(section("项目领用与退库")).getByRole("button", { name: "退库单列表" })).toBeTruthy());
    fireEvent.click(within(section("项目领用与退库")).getByRole("button", { name: "退库单列表" }));
    fireEvent.click(screen.getByRole("button", { name: "新增退库单" }));
    const returnForm = formFor("关联领用单");
    fireEvent.change(within(returnForm).getByLabelText("日期"), { target: { value: "2026-03-13" } });
    fireEvent.change(within(returnForm).getByLabelText("经办人"), { target: { value: "周八" } });
    fireEvent.change(within(returnForm).getByLabelText("退库原因"), { target: { value: "剩余退库" } });
    fireEvent.change(within(returnForm).getByLabelText("备注"), { target: { value: "退库备注" } });
    fireEvent.change(within(returnForm).getByLabelText("物料 1"), { target: { value: "mat1" } });
    fireEvent.change(within(returnForm).getByLabelText("退库数量 1"), { target: { value: "1.000" } });
    fireEvent.click(within(returnForm).getByRole("button", { name: "保存退库单" }));
    await waitFor(() => expect(api.createMaterialReturn).toHaveBeenCalledTimes(1));
    const returnPayload = vi.mocked(api.createMaterialReturn).mock.calls[0][1];
    expect(returnPayload).toEqual(
      expect.objectContaining({
        requisition_id: "rq1",
        warehouse_id: "wh1",
        date: "2026-03-13",
        reason: "剩余退库",
        operator: "周八",
        note: "退库备注",
        lines: [expect.objectContaining({ material_id: "mat1", quantity: "1.000" })],
      }),
    );

    await waitFor(() => expect(within(section("项目领用与退库")).getByRole("button", { name: "确认退库单" })).toBeTruthy());
    fireEvent.click(within(section("项目领用与退库")).getByRole("button", { name: "确认退库单" }));
    confirmAction("确认退库");
    await waitFor(() => expect(api.confirmMaterialReturn).toHaveBeenCalledWith("p1", "rt1"));

    openTab("库存流水");
    await waitFor(() => expect(api.listStockMovements).toHaveBeenCalledWith("p1", {}));
    vi.mocked(api.listStockMovements).mockClear();
    fireEvent.change(within(section("库存流水")).getByLabelText("方向筛选"), { target: { value: "in" } });
    fireEvent.change(within(section("库存流水")).getByLabelText("单据类型筛选"), { target: { value: "receipt" } });
    fireEvent.change(within(section("库存流水")).getByLabelText("开始日期"), { target: { value: "2026-03-01" } });
    fireEvent.click(within(section("库存流水")).getByRole("button", { name: "搜索" }));
    await waitFor(() =>
      expect(api.listStockMovements).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({ direction: "in", document_type: "receipt", date_from: "2026-03-01" }),
      ),
    );
  });

  it("shows API errors, retries and empty states", async () => {
    vi.mocked(api.listMaterials).mockRejectedValueOnce(new api.ApiClientError(500, "INTERNAL_ERROR", "服务端失败"));
    render(<MaterialsWorkspace />);
    await waitFor(() => expect(screen.getByText(/物料数据加载失败/)).toBeTruthy());
    const retry = within(screen.getByText(/物料数据加载失败/).parentElement as HTMLElement).getByRole("button", { name: "重试" });
    fireEvent.click(retry);
    await waitFor(() => expect(screen.getByText("库存总量")).toBeTruthy());

    vi.mocked(api.listMaterials).mockResolvedValue(envelope([]));
    vi.mocked(api.listMaterialCategories).mockResolvedValue(envelope([]));
    vi.mocked(api.listMaterialUnits).mockResolvedValue(envelope([]));
    vi.mocked(api.listMaterialWarehouses).mockResolvedValue(envelope([]));
    vi.mocked(api.listStocks).mockResolvedValue(envelope([]));
    vi.mocked(api.listMaterialAlerts).mockResolvedValue(envelope([]));
    vi.mocked(api.listStockMovements).mockResolvedValue(envelope([]));
    fireEvent.click(screen.getByRole("button", { name: "刷新物料数据" }));
    await waitFor(() => expect(api.listMaterials).toHaveBeenCalledTimes(3));
    openTab("物料档案");
    await waitFor(() => expect(screen.getByTestId("empty-state")).toBeTruthy());
  });

  it("isolates project data and resets sections when switching projects", async () => {
    vi.mocked(api.listMaterials).mockImplementation((projectId: string) =>
      projectId === "p2" ? Promise.resolve(envelope([secondMaterial])) : Promise.resolve(envelope([material])),
    );
    vi.mocked(api.listMaterialAlerts).mockImplementation((projectId: string) =>
      projectId === "p2"
        ? Promise.resolve(
            envelope([
              {
                ...alertRow,
                project_id: "p2",
                material_id: "mat2",
                material_code: "MAT-002",
                material_name: "第二种物料",
              },
            ]),
          )
        : Promise.resolve(envelope([alertRow])),
    );
    await renderLoaded();
    expect(within(section("物料档案")).getByText("螺纹钢")).toBeTruthy();

    fireEvent.change(screen.getByLabelText("选择项目"), { target: { value: "p2" } });
    expect(screen.getByRole("tab", { name: "物料总览" }).getAttribute("aria-selected")).toBe("true");
    await waitFor(() => expect(api.listMaterials).toHaveBeenCalledWith("p2"));
    openTab("物料档案");
    await waitFor(() => expect(within(section("物料档案")).getByText("第二种物料")).toBeTruthy());
    expect(within(section("物料档案")).queryByText("螺纹钢")).toBeNull();
  });
});
