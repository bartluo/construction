"""工程物料管理：独立 Repository 接口与进程内存实现。

覆盖分类、计量单位、物料主数据、仓库、库存台账、入库/出库/调拨/盘点、预警、
领料与退料。数据仅保存在应用进程内，重启即丢失；不连接数据库、不含 ORM 或迁移。

数量统一使用 Decimal 并保留三位小数（ROUND_HALF_UP）。编号生成、状态流转和
库存变动全部在 Repository 锁内完成；所有校验先于写入，失败不留下部分数据。
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from datetime import UTC, datetime
from datetime import date as DateType
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from threading import RLock
from typing import Any, Literal, Protocol
from uuid import uuid4

from pydantic import BaseModel, Field, ValidationError, model_validator

from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError

ActiveStatus = Literal["active", "disabled"]
Direction = Literal["in", "out"]
DocumentStatus = Literal["draft", "confirmed"]
TransferStatus = Literal["draft", "confirmed", "completed"]
StocktakeStatus = Literal["draft", "submitted", "confirmed"]
VarianceResult = Literal["gain", "loss", "none"]

ZERO_QUANTITY = Decimal("0.000")
QUANTITY_UNIT = Decimal("0.001")

_QUANTITY_FIELDS = {
    "min_stock",
    "quantity",
    "actual_quantity",
    "system_quantity",
    "variance",
}
_CODE_PREFIXES = {
    "material": "MAT",
    "receipt": "RCV",
    "receipt_reverse": "REV",
    "issue": "ISS",
    "transfer": "TRF",
    "stocktake": "STK",
    "requisition": "REQ",
    "return": "RET",
}


def _quantity(value: Decimal | str | int | float) -> Decimal:
    """数量保留三位小数，非法值直接抛错，不使用浮点数累计。"""
    try:
        if isinstance(value, Decimal):
            amount = value
        elif isinstance(value, float):
            amount = Decimal(repr(value))
        elif isinstance(value, int):
            amount = Decimal(value)
        else:
            amount = Decimal(str(value).strip())
    except InvalidOperation as exc:
        raise ValueError("数量格式非法") from exc
    if not amount.is_finite():
        raise ValueError("数量格式非法")
    return amount.quantize(QUANTITY_UNIT, rounding=ROUND_HALF_UP)


def _qsum(values: Iterable[Decimal]) -> Decimal:
    return _quantity(sum(values, ZERO_QUANTITY))


def _validate(model: type[BaseModel], payload: Any, message: str) -> Any:
    try:
        return model.model_validate(payload)
    except ValidationError as exc:
        raise BusinessRuleError(
            message,
            details=[
                {"field": ".".join(map(str, error["loc"])), "message": error["msg"]}
                for error in exc.errors()
            ],
        ) from exc


class _NormalizedInput(BaseModel):
    """把入参数量统一转成 Decimal，避免 float 进入库存累计。"""

    @model_validator(mode="before")
    @classmethod
    def _normalize(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        normalized = dict(data)
        for key, value in data.items():
            if key in _QUANTITY_FIELDS and value is not None:
                normalized[key] = _quantity(value)
        return normalized


# ---------------- 分类与计量单位 ----------------
class CategoryInput(BaseModel):
    code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=200)
    parent_id: str | None = None
    note: str = Field(default="", max_length=1000)
    sort_order: int = Field(default=0, ge=0, le=9999)


class CategoryPatch(BaseModel):
    code: str | None = Field(default=None, min_length=1, max_length=64)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    parent_id: str | None = None
    note: str | None = Field(default=None, max_length=1000)
    sort_order: int | None = Field(default=None, ge=0, le=9999)


class Category(BaseModel):
    id: str
    project_id: str
    code: str
    name: str
    parent_id: str | None = None
    note: str
    sort_order: int
    status: ActiveStatus
    created_at: datetime
    updated_at: datetime


class UnitInput(BaseModel):
    code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=100)
    note: str = Field(default="", max_length=1000)


class UnitPatch(BaseModel):
    code: str | None = Field(default=None, min_length=1, max_length=64)
    name: str | None = Field(default=None, min_length=1, max_length=100)
    note: str | None = Field(default=None, max_length=1000)


class Unit(BaseModel):
    id: str
    project_id: str
    code: str
    name: str
    note: str
    status: ActiveStatus
    created_at: datetime
    updated_at: datetime


# ---------------- 物料主数据 ----------------
class MaterialInput(_NormalizedInput):
    name: str = Field(min_length=1, max_length=200)
    category_id: str = Field(min_length=1)
    unit_id: str = Field(min_length=1)
    specification: str = Field(default="", max_length=200)
    brand: str = Field(default="", max_length=100)
    technical_params: str = Field(default="", max_length=2000)
    note: str = Field(default="", max_length=1000)
    min_stock: Decimal = Field(default=ZERO_QUANTITY, ge=ZERO_QUANTITY)


class MaterialPatch(_NormalizedInput):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    category_id: str | None = Field(default=None, min_length=1)
    unit_id: str | None = Field(default=None, min_length=1)
    specification: str | None = Field(default=None, max_length=200)
    brand: str | None = Field(default=None, max_length=100)
    technical_params: str | None = Field(default=None, max_length=2000)
    note: str | None = Field(default=None, max_length=1000)
    min_stock: Decimal | None = Field(default=None, ge=ZERO_QUANTITY)


class Material(BaseModel):
    id: str
    project_id: str
    code: str
    name: str
    category_id: str
    unit_id: str
    specification: str
    brand: str
    technical_params: str
    note: str
    min_stock: Decimal
    status: ActiveStatus
    created_at: datetime
    updated_at: datetime


# ---------------- 仓库与库存 ----------------
class WarehouseInput(BaseModel):
    code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=200)
    address: str = Field(default="", max_length=300)
    manager: str = Field(default="", max_length=100)
    contact: str = Field(default="", max_length=100)
    note: str = Field(default="", max_length=1000)


class WarehousePatch(BaseModel):
    code: str | None = Field(default=None, min_length=1, max_length=64)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    address: str | None = Field(default=None, max_length=300)
    manager: str | None = Field(default=None, max_length=100)
    contact: str | None = Field(default=None, max_length=100)
    note: str | None = Field(default=None, max_length=1000)


class Warehouse(BaseModel):
    id: str
    project_id: str
    code: str
    name: str
    address: str
    manager: str
    contact: str
    note: str
    status: ActiveStatus
    created_at: datetime
    updated_at: datetime


class Stock(BaseModel):
    id: str
    project_id: str
    material_id: str
    material_code: str
    material_name: str
    warehouse_id: str
    warehouse_code: str
    warehouse_name: str
    quantity: Decimal
    available_quantity: Decimal
    locked_quantity: Decimal
    cumulative_in: Decimal
    cumulative_out: Decimal
    min_stock: Decimal | None = None
    last_movement_at: datetime | None = None


class StockMinStockPatch(_NormalizedInput):
    min_stock: Decimal = Field(ge=ZERO_QUANTITY)


class Movement(BaseModel):
    id: str
    project_id: str
    material_id: str
    material_code: str
    material_name: str
    warehouse_id: str
    warehouse_code: str
    warehouse_name: str
    direction: Direction
    quantity: Decimal
    before_quantity: Decimal
    after_quantity: Decimal
    balance_before: Decimal
    balance_after: Decimal
    document_type: str
    document_id: str
    document_code: str
    date: DateType
    operator: str
    reason: str
    note: str
    reference_document_type: str | None = None
    reference_document_id: str | None = None
    reference_document_code: str | None = None
    counterparty_warehouse_id: str | None = None
    counterparty_warehouse_name: str | None = None
    created_at: datetime


class Alert(BaseModel):
    project_id: str
    material_id: str
    material_code: str
    material_name: str
    category_id: str
    warehouse_id: str
    warehouse_code: str
    warehouse_name: str
    current_quantity: Decimal
    threshold: Decimal
    shortage: Decimal
    threshold_source: Literal["stock", "material"]


# ---------------- 单据通用模型 ----------------
class DocumentLineInput(_NormalizedInput):
    material_id: str = Field(min_length=1)
    quantity: Decimal = Field(gt=ZERO_QUANTITY)
    note: str = Field(default="", max_length=1000)


class DocumentLine(DocumentLineInput):
    id: str
    line_no: int
    material_code: str
    material_name: str
    specification: str
    unit_code: str
    unit_name: str


class StocktakeLineInput(_NormalizedInput):
    material_id: str = Field(min_length=1)
    actual_quantity: Decimal = Field(ge=ZERO_QUANTITY)
    note: str = Field(default="", max_length=1000)


class StocktakeLine(BaseModel):
    id: str
    line_no: int
    material_id: str
    material_code: str
    material_name: str
    specification: str
    unit_code: str
    unit_name: str
    system_quantity: Decimal
    actual_quantity: Decimal
    variance: Decimal
    result: VarianceResult
    note: str


class ReceiptInput(BaseModel):
    warehouse_id: str = Field(min_length=1)
    date: DateType
    supplier: str = Field(default="", max_length=200)
    operator: str = Field(default="", max_length=100)
    reason: str = Field(default="", max_length=500)
    note: str = Field(default="", max_length=1000)
    lines: list[DocumentLineInput] = Field(min_length=1)


class ReceiptPatch(BaseModel):
    warehouse_id: str | None = Field(default=None, min_length=1)
    date: DateType | None = None
    supplier: str | None = Field(default=None, max_length=200)
    operator: str | None = Field(default=None, max_length=100)
    reason: str | None = Field(default=None, max_length=500)
    note: str | None = Field(default=None, max_length=1000)
    lines: list[DocumentLineInput] | None = None


class Receipt(BaseModel):
    id: str
    project_id: str
    code: str
    warehouse_id: str
    warehouse_code: str
    warehouse_name: str
    date: DateType
    supplier: str
    operator: str
    reason: str
    note: str
    lines: list[DocumentLine]
    status: DocumentStatus
    reversal_id: str | None = None
    reversal_code: str | None = None
    reversed_at: datetime | None = None
    confirmed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class IssueInput(BaseModel):
    warehouse_id: str = Field(min_length=1)
    date: DateType
    requester: str = Field(default="", max_length=100)
    department: str = Field(default="", max_length=100)
    use_location: str = Field(default="", max_length=200)
    operator: str = Field(default="", max_length=100)
    reason: str = Field(default="", max_length=500)
    note: str = Field(default="", max_length=1000)
    lines: list[DocumentLineInput] = Field(min_length=1)


class IssuePatch(BaseModel):
    warehouse_id: str | None = Field(default=None, min_length=1)
    date: DateType | None = None
    requester: str | None = Field(default=None, max_length=100)
    department: str | None = Field(default=None, max_length=100)
    use_location: str | None = Field(default=None, max_length=200)
    operator: str | None = Field(default=None, max_length=100)
    reason: str | None = Field(default=None, max_length=500)
    note: str | None = Field(default=None, max_length=1000)
    lines: list[DocumentLineInput] | None = None


class Issue(BaseModel):
    id: str
    project_id: str
    code: str
    warehouse_id: str
    warehouse_code: str
    warehouse_name: str
    date: DateType
    requester: str
    department: str
    use_location: str
    operator: str
    reason: str
    note: str
    lines: list[DocumentLine]
    status: DocumentStatus
    confirmed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class TransferInput(BaseModel):
    from_warehouse_id: str = Field(min_length=1)
    to_warehouse_id: str = Field(min_length=1)
    date: DateType
    operator: str = Field(default="", max_length=100)
    reason: str = Field(default="", max_length=500)
    note: str = Field(default="", max_length=1000)
    lines: list[DocumentLineInput] = Field(min_length=1)


class TransferPatch(BaseModel):
    from_warehouse_id: str | None = Field(default=None, min_length=1)
    to_warehouse_id: str | None = Field(default=None, min_length=1)
    date: DateType | None = None
    operator: str | None = Field(default=None, max_length=100)
    reason: str | None = Field(default=None, max_length=500)
    note: str | None = Field(default=None, max_length=1000)
    lines: list[DocumentLineInput] | None = None


class Transfer(BaseModel):
    id: str
    project_id: str
    code: str
    from_warehouse_id: str
    from_warehouse_code: str
    from_warehouse_name: str
    to_warehouse_id: str
    to_warehouse_code: str
    to_warehouse_name: str
    date: DateType
    operator: str
    reason: str
    note: str
    lines: list[DocumentLine]
    status: TransferStatus
    confirmed_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class StocktakeInput(BaseModel):
    warehouse_id: str = Field(min_length=1)
    date: DateType
    reason: str = Field(default="", max_length=1000)
    note: str = Field(default="", max_length=1000)
    operator: str = Field(default="", max_length=100)
    lines: list[StocktakeLineInput] = Field(min_length=1)


class StocktakePatch(BaseModel):
    warehouse_id: str | None = Field(default=None, min_length=1)
    date: DateType | None = None
    reason: str | None = Field(default=None, max_length=1000)
    note: str | None = Field(default=None, max_length=1000)
    operator: str | None = Field(default=None, max_length=100)
    lines: list[StocktakeLineInput] | None = None


class Stocktake(BaseModel):
    id: str
    project_id: str
    code: str
    warehouse_id: str
    warehouse_code: str
    warehouse_name: str
    date: DateType
    reason: str
    note: str
    operator: str
    lines: list[StocktakeLine]
    status: StocktakeStatus
    gain_quantity: Decimal
    loss_quantity: Decimal
    submitted_at: datetime | None = None
    confirmed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class RequisitionInput(BaseModel):
    warehouse_id: str = Field(min_length=1)
    date: DateType
    requester: str = Field(default="", max_length=100)
    department: str = Field(default="", max_length=100)
    use_location: str = Field(default="", max_length=200)
    purpose: str = Field(default="", max_length=500)
    operator: str = Field(default="", max_length=100)
    note: str = Field(default="", max_length=1000)
    lines: list[DocumentLineInput] = Field(min_length=1)


class RequisitionPatch(BaseModel):
    warehouse_id: str | None = Field(default=None, min_length=1)
    date: DateType | None = None
    requester: str | None = Field(default=None, max_length=100)
    department: str | None = Field(default=None, max_length=100)
    use_location: str | None = Field(default=None, max_length=200)
    purpose: str | None = Field(default=None, max_length=500)
    operator: str | None = Field(default=None, max_length=100)
    note: str | None = Field(default=None, max_length=1000)
    lines: list[DocumentLineInput] | None = None


class Requisition(BaseModel):
    id: str
    project_id: str
    code: str
    warehouse_id: str
    warehouse_code: str
    warehouse_name: str
    date: DateType
    requester: str
    department: str
    use_location: str
    purpose: str
    operator: str
    note: str
    lines: list[DocumentLine]
    status: DocumentStatus
    confirmed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    returned_quantity: Decimal = ZERO_QUANTITY


class ReturnInput(BaseModel):
    requisition_id: str = Field(min_length=1)
    warehouse_id: str = Field(min_length=1)
    date: DateType
    reason: str = Field(default="", max_length=500)
    operator: str = Field(default="", max_length=100)
    note: str = Field(default="", max_length=1000)
    lines: list[DocumentLineInput] = Field(min_length=1)


class Return(BaseModel):
    id: str
    project_id: str
    code: str
    requisition_id: str
    requisition_code: str
    warehouse_id: str
    warehouse_code: str
    warehouse_name: str
    date: DateType
    reason: str
    operator: str
    note: str
    lines: list[DocumentLine]
    status: DocumentStatus
    confirmed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class RequisitionSummaryRow(BaseModel):
    material_id: str
    material_code: str
    material_name: str
    specification: str
    unit_code: str
    unit_name: str
    requisition_count: int
    line_count: int
    quantity: Decimal
    confirmed_quantity: Decimal
    draft_quantity: Decimal


class RequisitionSummary(BaseModel):
    project_id: str
    requisition_count: int
    confirmed_count: int
    draft_count: int
    total_quantity: Decimal
    materials: list[RequisitionSummaryRow]


class Overview(BaseModel):
    project_id: str
    category_count: int
    unit_count: int
    material_count: int
    warehouse_count: int
    stock_record_count: int
    movement_count: int
    receipt_count: int
    issue_count: int
    transfer_count: int
    stocktake_count: int
    requisition_count: int
    return_count: int
    draft_document_count: int
    confirmed_document_count: int
    total_quantity: Decimal
    available_quantity: Decimal
    locked_quantity: Decimal
    alert_count: int


class MaterialsRepository(Protocol):
    def overview(self, project_id: str) -> Overview: ...
    # 分类
    def list_categories(
        self, project_id: str, *, status: str | None = None, search: str | None = None
    ) -> list[Category]: ...
    def get_category(self, project_id: str, category_id: str) -> Category: ...
    def create_category(self, project_id: str, data: CategoryInput) -> Category: ...
    def update_category(
        self, project_id: str, category_id: str, patch: CategoryPatch
    ) -> Category: ...
    def disable_category(self, project_id: str, category_id: str) -> Category: ...
    def delete_category(self, project_id: str, category_id: str) -> None: ...
    # 计量单位
    def list_units(
        self, project_id: str, *, status: str | None = None, search: str | None = None
    ) -> list[Unit]: ...
    def get_unit(self, project_id: str, unit_id: str) -> Unit: ...
    def create_unit(self, project_id: str, data: UnitInput) -> Unit: ...
    def update_unit(self, project_id: str, unit_id: str, patch: UnitPatch) -> Unit: ...
    def disable_unit(self, project_id: str, unit_id: str) -> Unit: ...
    def delete_unit(self, project_id: str, unit_id: str) -> None: ...
    # 物料
    def list_materials(
        self,
        project_id: str,
        *,
        status: str | None = None,
        category_id: str | None = None,
        unit_id: str | None = None,
        search: str | None = None,
    ) -> list[Material]: ...
    def get_material(self, project_id: str, material_id: str) -> Material: ...
    def create_material(self, project_id: str, data: MaterialInput) -> Material: ...
    def update_material(
        self, project_id: str, material_id: str, patch: MaterialPatch
    ) -> Material: ...
    def disable_material(self, project_id: str, material_id: str) -> Material: ...
    def delete_material(self, project_id: str, material_id: str) -> None: ...
    # 仓库
    def list_warehouses(
        self, project_id: str, *, status: str | None = None, search: str | None = None
    ) -> list[Warehouse]: ...
    def get_warehouse(self, project_id: str, warehouse_id: str) -> Warehouse: ...
    def create_warehouse(self, project_id: str, data: WarehouseInput) -> Warehouse: ...
    def update_warehouse(
        self, project_id: str, warehouse_id: str, patch: WarehousePatch
    ) -> Warehouse: ...
    def disable_warehouse(self, project_id: str, warehouse_id: str) -> Warehouse: ...
    def delete_warehouse(self, project_id: str, warehouse_id: str) -> None: ...
    # 库存与流水
    def list_stocks(
        self,
        project_id: str,
        *,
        material_id: str | None = None,
        warehouse_id: str | None = None,
    ) -> list[Stock]: ...
    def get_stock(self, project_id: str, material_id: str, warehouse_id: str) -> Stock: ...
    def set_stock_min_stock(
        self, project_id: str, material_id: str, warehouse_id: str, data: StockMinStockPatch
    ) -> Stock: ...
    def list_movements(
        self,
        project_id: str,
        *,
        material_id: str | None = None,
        warehouse_id: str | None = None,
        direction: str | None = None,
        document_type: str | None = None,
        document_id: str | None = None,
        date_from: DateType | None = None,
        date_to: DateType | None = None,
    ) -> list[Movement]: ...
    # 入库单
    def list_receipts(
        self, project_id: str, *, status: str | None = None, warehouse_id: str | None = None
    ) -> list[Receipt]: ...
    def get_receipt(self, project_id: str, receipt_id: str) -> Receipt: ...
    def create_receipt(self, project_id: str, data: ReceiptInput) -> Receipt: ...
    def update_receipt(
        self, project_id: str, receipt_id: str, patch: ReceiptPatch
    ) -> Receipt: ...
    def confirm_receipt(self, project_id: str, receipt_id: str) -> Receipt: ...
    def reverse_receipt(self, project_id: str, receipt_id: str) -> Receipt: ...
    # 出库单
    def list_issues(
        self, project_id: str, *, status: str | None = None, warehouse_id: str | None = None
    ) -> list[Issue]: ...
    def get_issue(self, project_id: str, issue_id: str) -> Issue: ...
    def create_issue(self, project_id: str, data: IssueInput) -> Issue: ...
    def update_issue(self, project_id: str, issue_id: str, patch: IssuePatch) -> Issue: ...
    def confirm_issue(self, project_id: str, issue_id: str) -> Issue: ...
    # 调拨单
    def list_transfers(
        self, project_id: str, *, status: str | None = None, warehouse_id: str | None = None
    ) -> list[Transfer]: ...
    def get_transfer(self, project_id: str, transfer_id: str) -> Transfer: ...
    def create_transfer(self, project_id: str, data: TransferInput) -> Transfer: ...
    def update_transfer(
        self, project_id: str, transfer_id: str, patch: TransferPatch
    ) -> Transfer: ...
    def confirm_transfer(self, project_id: str, transfer_id: str) -> Transfer: ...
    def complete_transfer(self, project_id: str, transfer_id: str) -> Transfer: ...
    # 盘点单
    def list_stocktakes(
        self, project_id: str, *, status: str | None = None, warehouse_id: str | None = None
    ) -> list[Stocktake]: ...
    def get_stocktake(self, project_id: str, stocktake_id: str) -> Stocktake: ...
    def create_stocktake(self, project_id: str, data: StocktakeInput) -> Stocktake: ...
    def update_stocktake(
        self, project_id: str, stocktake_id: str, patch: StocktakePatch
    ) -> Stocktake: ...
    def submit_stocktake(self, project_id: str, stocktake_id: str) -> Stocktake: ...
    def confirm_stocktake(self, project_id: str, stocktake_id: str) -> Stocktake: ...
    # 预警
    def list_alerts(
        self,
        project_id: str,
        *,
        warehouse_id: str | None = None,
        category_id: str | None = None,
    ) -> list[Alert]: ...
    # 领料单与退料单
    def list_requisitions(
        self,
        project_id: str,
        *,
        status: str | None = None,
        warehouse_id: str | None = None,
        search: str | None = None,
    ) -> list[Requisition]: ...
    def get_requisition(self, project_id: str, requisition_id: str) -> Requisition: ...
    def create_requisition(
        self, project_id: str, data: RequisitionInput
    ) -> Requisition: ...
    def update_requisition(
        self, project_id: str, requisition_id: str, patch: RequisitionPatch
    ) -> Requisition: ...
    def confirm_requisition(
        self, project_id: str, requisition_id: str
    ) -> Requisition: ...
    def requisition_summary(
        self,
        project_id: str,
        *,
        status: str | None = None,
        warehouse_id: str | None = None,
        date_from: DateType | None = None,
        date_to: DateType | None = None,
    ) -> RequisitionSummary: ...
    def list_returns(
        self, project_id: str, *, status: str | None = None
    ) -> list[Return]: ...
    def get_return(self, project_id: str, return_id: str) -> Return: ...
    def create_return(self, project_id: str, data: ReturnInput) -> Return: ...
    def confirm_return(self, project_id: str, return_id: str) -> Return: ...


class InMemoryMaterialsRepository:
    """进程内物料仓储；不写数据库，不做持久化。"""

    def __init__(self) -> None:
        self._categories: dict[str, dict[str, Category]] = {}
        self._units: dict[str, dict[str, Unit]] = {}
        self._materials: dict[str, dict[str, Material]] = {}
        self._warehouses: dict[str, dict[str, Warehouse]] = {}
        self._stocks: dict[str, dict[tuple[str, str], Stock]] = {}
        self._movements: dict[str, list[Movement]] = {}
        self._receipts: dict[str, dict[str, Receipt]] = {}
        self._issues: dict[str, dict[str, Issue]] = {}
        self._transfers: dict[str, dict[str, Transfer]] = {}
        self._stocktakes: dict[str, dict[str, Stocktake]] = {}
        self._requisitions: dict[str, dict[str, Requisition]] = {}
        self._returns: dict[str, dict[str, Return]] = {}
        self._sequences: dict[str, dict[str, int]] = {}
        self._lock = RLock()

    # ---------- 内部工具 ----------
    def _category_bucket(self, project_id: str) -> dict[str, Category]:
        return self._categories.setdefault(project_id, {})

    def _unit_bucket(self, project_id: str) -> dict[str, Unit]:
        return self._units.setdefault(project_id, {})

    def _material_bucket(self, project_id: str) -> dict[str, Material]:
        return self._materials.setdefault(project_id, {})

    def _warehouse_bucket(self, project_id: str) -> dict[str, Warehouse]:
        return self._warehouses.setdefault(project_id, {})

    def _stock_bucket(self, project_id: str) -> dict[tuple[str, str], Stock]:
        return self._stocks.setdefault(project_id, {})

    def _movement_bucket(self, project_id: str) -> list[Movement]:
        return self._movements.setdefault(project_id, [])

    def _receipt_bucket(self, project_id: str) -> dict[str, Receipt]:
        return self._receipts.setdefault(project_id, {})

    def _issue_bucket(self, project_id: str) -> dict[str, Issue]:
        return self._issues.setdefault(project_id, {})

    def _transfer_bucket(self, project_id: str) -> dict[str, Transfer]:
        return self._transfers.setdefault(project_id, {})

    def _stocktake_bucket(self, project_id: str) -> dict[str, Stocktake]:
        return self._stocktakes.setdefault(project_id, {})

    def _requisition_bucket(self, project_id: str) -> dict[str, Requisition]:
        return self._requisitions.setdefault(project_id, {})

    def _return_bucket(self, project_id: str) -> dict[str, Return]:
        return self._returns.setdefault(project_id, {})

    def _require_category(self, project_id: str, category_id: str) -> Category:
        item = self._category_bucket(project_id).get(category_id)
        if item is None:
            raise NotFoundError("物料分类不存在")
        return item

    def _require_unit(self, project_id: str, unit_id: str) -> Unit:
        item = self._unit_bucket(project_id).get(unit_id)
        if item is None:
            raise NotFoundError("计量单位不存在")
        return item

    def _require_material(self, project_id: str, material_id: str) -> Material:
        item = self._material_bucket(project_id).get(material_id)
        if item is None:
            raise NotFoundError("物料不存在")
        return item

    def _require_warehouse(self, project_id: str, warehouse_id: str) -> Warehouse:
        item = self._warehouse_bucket(project_id).get(warehouse_id)
        if item is None:
            raise NotFoundError("仓库不存在")
        return item

    def _require_receipt(self, project_id: str, receipt_id: str) -> Receipt:
        item = self._receipt_bucket(project_id).get(receipt_id)
        if item is None:
            raise NotFoundError("入库单不存在")
        return item

    def _require_issue(self, project_id: str, issue_id: str) -> Issue:
        item = self._issue_bucket(project_id).get(issue_id)
        if item is None:
            raise NotFoundError("出库单不存在")
        return item

    def _require_transfer(self, project_id: str, transfer_id: str) -> Transfer:
        item = self._transfer_bucket(project_id).get(transfer_id)
        if item is None:
            raise NotFoundError("调拨单不存在")
        return item

    def _require_stocktake(self, project_id: str, stocktake_id: str) -> Stocktake:
        item = self._stocktake_bucket(project_id).get(stocktake_id)
        if item is None:
            raise NotFoundError("盘点单不存在")
        return item

    def _require_requisition(self, project_id: str, requisition_id: str) -> Requisition:
        item = self._requisition_bucket(project_id).get(requisition_id)
        if item is None:
            raise NotFoundError("领料单不存在")
        return item

    def _require_return(self, project_id: str, return_id: str) -> Return:
        item = self._return_bucket(project_id).get(return_id)
        if item is None:
            raise NotFoundError("退料单不存在")
        return item

    @staticmethod
    def _check_code(
        bucket: dict[str, Any], code: str, label: str, exclude: str | None = None
    ) -> None:
        normalized = code.strip().casefold()
        for item in bucket.values():
            if getattr(item, "id", None) == exclude:
                continue
            if item.code.strip().casefold() == normalized:
                raise ConflictError(f"{label}编码已存在：{code}")

    def _next_code(self, project_id: str, kind: str) -> str:
        """项目编号按天独立自增；只在锁内调用，删除记录后也不复用。"""
        prefix = _CODE_PREFIXES[kind]
        day = DateType.today().strftime("%Y%m%d")
        key = f"{prefix}-{day}"
        counters = self._sequences.setdefault(project_id, {})
        sequence = counters.get(key, 0) + 1
        counters[key] = sequence
        return f"{key}-{sequence:04d}"

    @staticmethod
    def _no_none(changes: dict[str, Any], label: str) -> None:
        if any(value is None for key, value in changes.items() if key != "parent_id"):
            raise BusinessRuleError(f"{label}字段不可置空；如需清空请提交空字符串")

    def _descendant_ids(self, project_id: str, category_id: str) -> set[str]:
        bucket = self._category_bucket(project_id)
        descendants: set[str] = set()
        pending = [category_id]
        while pending:
            current = pending.pop()
            for item in bucket.values():
                if item.parent_id == current and item.id not in descendants:
                    descendants.add(item.id)
                    pending.append(item.id)
        return descendants

    def _check_category_parent(
        self, project_id: str, parent_id: str | None, exclude: str | None = None
    ) -> None:
        if parent_id is None:
            return
        parent = self._require_category(project_id, parent_id)
        if parent.status != "active":
            raise BusinessRuleError("父分类已停用，不能作为上级分类")
        if exclude is not None:
            if parent_id == exclude:
                raise BusinessRuleError("父分类不能是分类自身")
            if parent_id in self._descendant_ids(project_id, exclude):
                raise BusinessRuleError("父分类不能是当前分类的下级分类")

    def _ensure_material_active(self, project_id: str, material_id: str) -> Material:
        material = self._require_material(project_id, material_id)
        if material.status != "active":
            raise BusinessRuleError(
                f"物料 {material.name} 已停用，不能用于新单据",
                details=[{"field": "material_id", "message": "物料已停用"}],
            )
        return material

    def _ensure_warehouse_active(self, project_id: str, warehouse_id: str) -> Warehouse:
        warehouse = self._require_warehouse(project_id, warehouse_id)
        if warehouse.status != "active":
            raise BusinessRuleError(
                f"仓库 {warehouse.name} 已停用，不能用于新单据",
                details=[{"field": "warehouse_id", "message": "仓库已停用"}],
            )
        return warehouse

    # ---------- 分类 ----------
    def list_categories(
        self, project_id: str, *, status: str | None = None, search: str | None = None
    ) -> list[Category]:
        with self._lock:
            items = list(self._category_bucket(project_id).values())
        if status:
            items = [item for item in items if item.status == status]
        if search:
            term = search.strip().casefold()
            items = [
                item
                for item in items
                if term in item.code.casefold() or term in item.name.casefold()
            ]
        return [
            item.model_copy(deep=True)
            for item in sorted(items, key=lambda x: (x.sort_order, x.code))
        ]

    def get_category(self, project_id: str, category_id: str) -> Category:
        with self._lock:
            return self._require_category(project_id, category_id).model_copy(deep=True)

    def create_category(self, project_id: str, data: CategoryInput) -> Category:
        with self._lock:
            bucket = self._category_bucket(project_id)
            self._check_code(bucket, data.code, "物料分类")
            self._check_category_parent(project_id, data.parent_id)
            now = datetime.now(UTC)
            category = Category(
                **data.model_dump(),
                id=uuid4().hex,
                project_id=project_id,
                status="active",
                created_at=now,
                updated_at=now,
            )
            bucket[category.id] = category
            return category.model_copy(deep=True)

    def update_category(
        self, project_id: str, category_id: str, patch: CategoryPatch
    ) -> Category:
        with self._lock:
            bucket = self._category_bucket(project_id)
            category = bucket.get(category_id)
            if category is None:
                raise NotFoundError("物料分类不存在")
            changes = patch.model_dump(exclude_unset=True)
            self._no_none(changes, "物料分类")
            if "code" in changes:
                self._check_code(bucket, changes["code"], "物料分类", exclude=category_id)
            if "parent_id" in changes:
                self._check_category_parent(project_id, changes["parent_id"], category_id)
            merged = category.model_dump()
            merged.update(changes)
            merged["updated_at"] = datetime.now(UTC)
            updated = _validate(Category, merged, "物料分类数据校验失败")
            bucket[category_id] = updated
            return updated.model_copy(deep=True)

    def disable_category(self, project_id: str, category_id: str) -> Category:
        with self._lock:
            bucket = self._category_bucket(project_id)
            category = bucket.get(category_id)
            if category is None:
                raise NotFoundError("物料分类不存在")
            if category.status == "disabled":
                return category.model_copy(deep=True)
            if any(
                item.parent_id == category_id and item.status == "active"
                for item in bucket.values()
            ):
                raise BusinessRuleError("当前分类下存在启用中的子分类，不能停用")
            updated = category.model_copy(
                update={"status": "disabled", "updated_at": datetime.now(UTC)}
            )
            bucket[category_id] = updated
            return updated.model_copy(deep=True)

    def delete_category(self, project_id: str, category_id: str) -> None:
        with self._lock:
            bucket = self._category_bucket(project_id)
            if category_id not in bucket:
                raise NotFoundError("物料分类不存在")
            if any(item.parent_id == category_id for item in bucket.values()):
                raise ConflictError("存在子分类，不能删除当前分类")
            if any(
                item.category_id == category_id
                for item in self._material_bucket(project_id).values()
            ):
                raise ConflictError("分类下存在物料，不能删除当前分类")
            del bucket[category_id]

    # ---------- 计量单位 ----------
    def list_units(
        self, project_id: str, *, status: str | None = None, search: str | None = None
    ) -> list[Unit]:
        with self._lock:
            items = list(self._unit_bucket(project_id).values())
        if status:
            items = [item for item in items if item.status == status]
        if search:
            term = search.strip().casefold()
            items = [
                item
                for item in items
                if term in item.code.casefold() or term in item.name.casefold()
            ]
        return [item.model_copy(deep=True) for item in sorted(items, key=lambda x: x.code)]

    def get_unit(self, project_id: str, unit_id: str) -> Unit:
        with self._lock:
            return self._require_unit(project_id, unit_id).model_copy(deep=True)

    def create_unit(self, project_id: str, data: UnitInput) -> Unit:
        with self._lock:
            bucket = self._unit_bucket(project_id)
            self._check_code(bucket, data.code, "计量单位")
            now = datetime.now(UTC)
            unit = Unit(
                **data.model_dump(),
                id=uuid4().hex,
                project_id=project_id,
                status="active",
                created_at=now,
                updated_at=now,
            )
            bucket[unit.id] = unit
            return unit.model_copy(deep=True)

    def update_unit(self, project_id: str, unit_id: str, patch: UnitPatch) -> Unit:
        with self._lock:
            bucket = self._unit_bucket(project_id)
            unit = bucket.get(unit_id)
            if unit is None:
                raise NotFoundError("计量单位不存在")
            changes = patch.model_dump(exclude_unset=True)
            self._no_none(changes, "计量单位")
            if "code" in changes:
                self._check_code(bucket, changes["code"], "计量单位", exclude=unit_id)
            merged = unit.model_dump()
            merged.update(changes)
            merged["updated_at"] = datetime.now(UTC)
            updated = _validate(Unit, merged, "计量单位数据校验失败")
            bucket[unit_id] = updated
            return updated.model_copy(deep=True)

    def disable_unit(self, project_id: str, unit_id: str) -> Unit:
        with self._lock:
            bucket = self._unit_bucket(project_id)
            unit = bucket.get(unit_id)
            if unit is None:
                raise NotFoundError("计量单位不存在")
            if unit.status == "disabled":
                return unit.model_copy(deep=True)
            updated = unit.model_copy(
                update={"status": "disabled", "updated_at": datetime.now(UTC)}
            )
            bucket[unit_id] = updated
            return updated.model_copy(deep=True)

    def delete_unit(self, project_id: str, unit_id: str) -> None:
        with self._lock:
            bucket = self._unit_bucket(project_id)
            if unit_id not in bucket:
                raise NotFoundError("计量单位不存在")
            if any(item.unit_id == unit_id for item in self._material_bucket(project_id).values()):
                raise ConflictError("计量单位已被物料引用，不能删除")
            del bucket[unit_id]

    # ---------- 物料主数据 ----------
    def list_materials(
        self,
        project_id: str,
        *,
        status: str | None = None,
        category_id: str | None = None,
        unit_id: str | None = None,
        search: str | None = None,
    ) -> list[Material]:
        with self._lock:
            items = list(self._material_bucket(project_id).values())
            category_names = {
                item.id: item.name for item in self._category_bucket(project_id).values()
            }
        if status:
            items = [item for item in items if item.status == status]
        if category_id:
            items = [item for item in items if item.category_id == category_id]
        if unit_id:
            items = [item for item in items if item.unit_id == unit_id]
        if search:
            term = search.strip().casefold()
            items = [
                item
                for item in items
                if term in item.code.casefold()
                or term in item.name.casefold()
                or term in item.specification.casefold()
                or term in category_names.get(item.category_id, "").casefold()
            ]
        return [item.model_copy(deep=True) for item in sorted(items, key=lambda x: x.code)]

    def get_material(self, project_id: str, material_id: str) -> Material:
        with self._lock:
            return self._require_material(project_id, material_id).model_copy(deep=True)

    def create_material(self, project_id: str, data: MaterialInput) -> Material:
        with self._lock:
            category = self._require_category(project_id, data.category_id)
            unit = self._require_unit(project_id, data.unit_id)
            if category.status != "active":
                raise BusinessRuleError("物料分类已停用，不能创建物料")
            if unit.status != "active":
                raise BusinessRuleError("计量单位已停用，不能创建物料")
            code = self._next_code(project_id, "material")
            now = datetime.now(UTC)
            material = Material(
                **data.model_dump(),
                id=uuid4().hex,
                project_id=project_id,
                code=code,
                status="active",
                created_at=now,
                updated_at=now,
            )
            self._material_bucket(project_id)[material.id] = material
            return material.model_copy(deep=True)

    def update_material(
        self, project_id: str, material_id: str, patch: MaterialPatch
    ) -> Material:
        with self._lock:
            bucket = self._material_bucket(project_id)
            material = bucket.get(material_id)
            if material is None:
                raise NotFoundError("物料不存在")
            changes = patch.model_dump(exclude_unset=True)
            self._no_none(changes, "物料")
            category_id = changes.get("category_id", material.category_id)
            unit_id = changes.get("unit_id", material.unit_id)
            category = self._require_category(project_id, category_id)
            unit = self._require_unit(project_id, unit_id)
            if category.status != "active":
                raise BusinessRuleError("物料分类已停用，不能使用")
            if unit.status != "active":
                raise BusinessRuleError("计量单位已停用，不能使用")
            merged = material.model_dump()
            merged.update(changes)
            merged["updated_at"] = datetime.now(UTC)
            updated = _validate(Material, merged, "物料数据校验失败")
            bucket[material_id] = updated
            return updated.model_copy(deep=True)

    def disable_material(self, project_id: str, material_id: str) -> Material:
        with self._lock:
            bucket = self._material_bucket(project_id)
            material = bucket.get(material_id)
            if material is None:
                raise NotFoundError("物料不存在")
            if material.status == "disabled":
                return material.model_copy(deep=True)
            updated = material.model_copy(
                update={"status": "disabled", "updated_at": datetime.now(UTC)}
            )
            bucket[material_id] = updated
            return updated.model_copy(deep=True)

    def delete_material(self, project_id: str, material_id: str) -> None:
        with self._lock:
            bucket = self._material_bucket(project_id)
            if material_id not in bucket:
                raise NotFoundError("物料不存在")
            if any(key[0] == material_id for key in self._stock_bucket(project_id)):
                raise ConflictError("物料存在库存记录，不能删除")
            if any(item.material_id == material_id for item in self._movement_bucket(project_id)):
                raise ConflictError("物料存在库存流水，不能删除")
            for documents in (
                self._receipt_bucket(project_id),
                self._issue_bucket(project_id),
                self._transfer_bucket(project_id),
                self._requisition_bucket(project_id),
                self._return_bucket(project_id),
            ):
                if any(
                    line.material_id == material_id
                    for document in documents.values()
                    for line in document.lines
                ):
                    raise ConflictError("物料已被单据引用，不能删除")
            if any(
                line.material_id == material_id
                for document in self._stocktake_bucket(project_id).values()
                for line in document.lines
            ):
                raise ConflictError("物料已被盘点单引用，不能删除")
            del bucket[material_id]

    # ---------- 仓库 ----------
    def list_warehouses(
        self, project_id: str, *, status: str | None = None, search: str | None = None
    ) -> list[Warehouse]:
        with self._lock:
            items = list(self._warehouse_bucket(project_id).values())
        if status:
            items = [item for item in items if item.status == status]
        if search:
            term = search.strip().casefold()
            items = [
                item
                for item in items
                if term in item.code.casefold()
                or term in item.name.casefold()
                or term in item.manager.casefold()
            ]
        return [item.model_copy(deep=True) for item in sorted(items, key=lambda x: x.code)]

    def get_warehouse(self, project_id: str, warehouse_id: str) -> Warehouse:
        with self._lock:
            return self._require_warehouse(project_id, warehouse_id).model_copy(deep=True)

    def create_warehouse(self, project_id: str, data: WarehouseInput) -> Warehouse:
        with self._lock:
            bucket = self._warehouse_bucket(project_id)
            self._check_code(bucket, data.code, "仓库")
            now = datetime.now(UTC)
            warehouse = Warehouse(
                **data.model_dump(),
                id=uuid4().hex,
                project_id=project_id,
                status="active",
                created_at=now,
                updated_at=now,
            )
            bucket[warehouse.id] = warehouse
            return warehouse.model_copy(deep=True)

    def update_warehouse(
        self, project_id: str, warehouse_id: str, patch: WarehousePatch
    ) -> Warehouse:
        with self._lock:
            bucket = self._warehouse_bucket(project_id)
            warehouse = bucket.get(warehouse_id)
            if warehouse is None:
                raise NotFoundError("仓库不存在")
            changes = patch.model_dump(exclude_unset=True)
            self._no_none(changes, "仓库")
            if "code" in changes:
                self._check_code(bucket, changes["code"], "仓库", exclude=warehouse_id)
            merged = warehouse.model_dump()
            merged.update(changes)
            merged["updated_at"] = datetime.now(UTC)
            updated = _validate(Warehouse, merged, "仓库数据校验失败")
            bucket[warehouse_id] = updated
            return updated.model_copy(deep=True)

    def disable_warehouse(self, project_id: str, warehouse_id: str) -> Warehouse:
        with self._lock:
            bucket = self._warehouse_bucket(project_id)
            warehouse = bucket.get(warehouse_id)
            if warehouse is None:
                raise NotFoundError("仓库不存在")
            if warehouse.status == "disabled":
                return warehouse.model_copy(deep=True)
            updated = warehouse.model_copy(
                update={"status": "disabled", "updated_at": datetime.now(UTC)}
            )
            bucket[warehouse_id] = updated
            return updated.model_copy(deep=True)

    def delete_warehouse(self, project_id: str, warehouse_id: str) -> None:
        with self._lock:
            bucket = self._warehouse_bucket(project_id)
            if warehouse_id not in bucket:
                raise NotFoundError("仓库不存在")
            if any(
                key[1] == warehouse_id for key in self._stock_bucket(project_id)
            ):
                raise ConflictError("仓库存在库存记录，不能删除")
            if any(
                item.warehouse_id == warehouse_id for item in self._movement_bucket(project_id)
            ):
                raise ConflictError("仓库存在库存流水，不能删除")
            for documents in (
                self._receipt_bucket(project_id),
                self._issue_bucket(project_id),
                self._requisition_bucket(project_id),
                self._return_bucket(project_id),
            ):
                if any(item.warehouse_id == warehouse_id for item in documents.values()):
                    raise ConflictError("仓库已被单据引用，不能删除")
            if any(
                item.from_warehouse_id == warehouse_id or item.to_warehouse_id == warehouse_id
                for item in self._transfer_bucket(project_id).values()
            ):
                raise ConflictError("仓库已被调拨单引用，不能删除")
            if any(
                item.warehouse_id == warehouse_id
                for item in self._stocktake_bucket(project_id).values()
            ):
                raise ConflictError("仓库已被盘点单引用，不能删除")
            del bucket[warehouse_id]


    # ---------- 库存与流水工具 ----------
    @staticmethod
    def _stock_key(material_id: str, warehouse_id: str) -> tuple[str, str]:
        return material_id, warehouse_id

    def _stock_or_template(
        self, project_id: str, material_id: str, warehouse_id: str
    ) -> Stock:
        existing = self._stock_bucket(project_id).get(self._stock_key(material_id, warehouse_id))
        if existing is not None:
            return existing
        material = self._require_material(project_id, material_id)
        warehouse = self._require_warehouse(project_id, warehouse_id)
        return Stock(
            id=uuid4().hex,
            project_id=project_id,
            material_id=material.id,
            material_code=material.code,
            material_name=material.name,
            warehouse_id=warehouse.id,
            warehouse_code=warehouse.code,
            warehouse_name=warehouse.name,
            quantity=ZERO_QUANTITY,
            available_quantity=ZERO_QUANTITY,
            locked_quantity=ZERO_QUANTITY,
            cumulative_in=ZERO_QUANTITY,
            cumulative_out=ZERO_QUANTITY,
        )

    @staticmethod
    def _apply_delta(
        stock: Stock,
        *,
        quantity_delta: Decimal = ZERO_QUANTITY,
        locked_delta: Decimal = ZERO_QUANTITY,
        in_delta: Decimal = ZERO_QUANTITY,
        out_delta: Decimal = ZERO_QUANTITY,
        now: datetime,
    ) -> Stock:
        quantity = _qsum([stock.quantity, quantity_delta])
        locked = _qsum([stock.locked_quantity, locked_delta])
        if quantity < ZERO_QUANTITY or locked < ZERO_QUANTITY or locked > quantity:
            raise BusinessRuleError(
                f"库存数量不合法：{stock.material_name} / {stock.warehouse_name}"
            )
        available = _qsum([quantity, -locked])
        return stock.model_copy(
            update={
                "quantity": quantity,
                "available_quantity": available,
                "locked_quantity": locked,
                "cumulative_in": _qsum([stock.cumulative_in, in_delta]),
                "cumulative_out": _qsum([stock.cumulative_out, out_delta]),
                "last_movement_at": now,
            }
        )

    @staticmethod
    def _stock_view(stock: Stock) -> Stock:
        return stock.model_copy(
            update={
                "available_quantity": _qsum(
                    [stock.quantity, -stock.locked_quantity]
                )
            }
        ).model_copy(deep=True)

    @staticmethod
    def _make_movement(
        *,
        project_id: str,
        stock: Stock,
        direction: Direction,
        quantity: Decimal,
        before_quantity: Decimal,
        after_quantity: Decimal,
        document_type: str,
        document_id: str,
        document_code: str,
        document_date: DateType,
        operator: str,
        reason: str,
        note: str,
        reference: tuple[str, str, str] | None = None,
        counterparty: tuple[str, str] | None = None,
    ) -> Movement:
        return Movement(
            id=uuid4().hex,
            project_id=project_id,
            material_id=stock.material_id,
            material_code=stock.material_code,
            material_name=stock.material_name,
            warehouse_id=stock.warehouse_id,
            warehouse_code=stock.warehouse_code,
            warehouse_name=stock.warehouse_name,
            direction=direction,
            quantity=quantity,
            before_quantity=before_quantity,
            after_quantity=after_quantity,
            balance_before=before_quantity,
            balance_after=after_quantity,
            document_type=document_type,
            document_id=document_id,
            document_code=document_code,
            date=document_date,
            operator=operator,
            reason=reason,
            note=note,
            reference_document_type=reference[0] if reference else None,
            reference_document_id=reference[1] if reference else None,
            reference_document_code=reference[2] if reference else None,
            counterparty_warehouse_id=counterparty[0] if counterparty else None,
            counterparty_warehouse_name=counterparty[1] if counterparty else None,
            created_at=datetime.now(UTC),
        )

    def _available(self, project_id: str, material_id: str, warehouse_id: str) -> Decimal:
        stock = self._stock_bucket(project_id).get(self._stock_key(material_id, warehouse_id))
        if stock is None:
            return ZERO_QUANTITY
        return _qsum([stock.quantity, -stock.locked_quantity])

    def _check_available(
        self, project_id: str, warehouse_id: str, lines: list[DocumentLine]
    ) -> dict[str, Decimal]:
        required: dict[str, Decimal] = {}
        for line in lines:
            key = line.material_id
            required[key] = _qsum([required.get(key, ZERO_QUANTITY), line.quantity])
        for material_id, quantity in required.items():
            available = self._available(project_id, material_id, warehouse_id)
            if quantity > available:
                material = self._require_material(project_id, material_id)
                raise BusinessRuleError(
                    f"可用库存不足：{material.name} 需要 {quantity}，可用 {available}"
                )
        return required

    def _build_document_lines(
        self, project_id: str, raw_lines: list[DocumentLineInput]
    ) -> list[DocumentLine]:
        lines: list[DocumentLine] = []
        for index, raw in enumerate(raw_lines, start=1):
            material = self._ensure_material_active(project_id, raw.material_id)
            unit = self._require_unit(project_id, material.unit_id)
            lines.append(
                DocumentLine(
                    **raw.model_dump(),
                    id=uuid4().hex,
                    line_no=index,
                    material_code=material.code,
                    material_name=material.name,
                    specification=material.specification,
                    unit_code=unit.code,
                    unit_name=unit.name,
                )
            )
        return lines

    def _build_stocktake_lines(
        self,
        project_id: str,
        warehouse_id: str,
        raw_lines: Sequence[StocktakeLineInput | StocktakeLine],
    ) -> list[StocktakeLine]:
        seen: set[str] = set()
        lines: list[StocktakeLine] = []
        for index, raw in enumerate(raw_lines, start=1):
            material = self._ensure_material_active(project_id, raw.material_id)
            if material.id in seen:
                raise BusinessRuleError("同一盘点单中同一物料只能出现一次")
            seen.add(material.id)
            unit = self._require_unit(project_id, material.unit_id)
            system_quantity = self._available_quantity(project_id, material.id, warehouse_id)
            actual_quantity = _quantity(raw.actual_quantity)
            variance = _qsum([actual_quantity, -system_quantity])
            result: VarianceResult
            if variance > ZERO_QUANTITY:
                result = "gain"
            elif variance < ZERO_QUANTITY:
                result = "loss"
            else:
                result = "none"
            lines.append(
                StocktakeLine(
                    id=uuid4().hex,
                    line_no=index,
                    material_id=material.id,
                    material_code=material.code,
                    material_name=material.name,
                    specification=material.specification,
                    unit_code=unit.code,
                    unit_name=unit.name,
                    system_quantity=system_quantity,
                    actual_quantity=actual_quantity,
                    variance=variance,
                    result=result,
                    note=raw.note,
                )
            )
        return lines

    def _available_quantity(
        self, project_id: str, material_id: str, warehouse_id: str
    ) -> Decimal:
        stock = self._stock_bucket(project_id).get(self._stock_key(material_id, warehouse_id))
        return ZERO_QUANTITY if stock is None else stock.quantity

    @staticmethod
    def _variance_totals(lines: list[StocktakeLine]) -> tuple[Decimal, Decimal]:
        gain = _qsum([line.variance for line in lines if line.variance > ZERO_QUANTITY])
        loss = _qsum([-line.variance for line in lines if line.variance < ZERO_QUANTITY])
        return gain, loss

    def list_stocks(
        self,
        project_id: str,
        *,
        material_id: str | None = None,
        warehouse_id: str | None = None,
    ) -> list[Stock]:
        with self._lock:
            items = list(self._stock_bucket(project_id).values())
        if material_id:
            items = [item for item in items if item.material_id == material_id]
        if warehouse_id:
            items = [item for item in items if item.warehouse_id == warehouse_id]
        return [
            self._stock_view(item)
            for item in sorted(
                items, key=lambda x: (x.material_code, x.warehouse_code)
            )
        ]

    def get_stock(self, project_id: str, material_id: str, warehouse_id: str) -> Stock:
        with self._lock:
            stock = self._stock_bucket(project_id).get(
                self._stock_key(material_id, warehouse_id)
            )
            if stock is None:
                raise NotFoundError("库存记录不存在")
            return self._stock_view(stock)

    def set_stock_min_stock(
        self, project_id: str, material_id: str, warehouse_id: str, data: StockMinStockPatch
    ) -> Stock:
        with self._lock:
            bucket = self._stock_bucket(project_id)
            key = self._stock_key(material_id, warehouse_id)
            stock = bucket.get(key)
            if stock is None:
                raise NotFoundError("库存记录不存在")
            updated = stock.model_copy(update={"min_stock": data.min_stock})
            bucket[key] = updated
            return self._stock_view(updated)

    def list_movements(
        self,
        project_id: str,
        *,
        material_id: str | None = None,
        warehouse_id: str | None = None,
        direction: str | None = None,
        document_type: str | None = None,
        document_id: str | None = None,
        date_from: DateType | None = None,
        date_to: DateType | None = None,
    ) -> list[Movement]:
        if date_from and date_to and date_to < date_from:
            raise BusinessRuleError("结束日期不能早于开始日期")
        with self._lock:
            items = list(self._movement_bucket(project_id))
        if material_id:
            items = [item for item in items if item.material_id == material_id]
        if warehouse_id:
            items = [item for item in items if item.warehouse_id == warehouse_id]
        if direction:
            items = [item for item in items if item.direction == direction]
        if document_type:
            items = [item for item in items if item.document_type == document_type]
        if document_id:
            items = [item for item in items if item.document_id == document_id]
        if date_from:
            items = [item for item in items if item.date >= date_from]
        if date_to:
            items = [item for item in items if item.date <= date_to]
        return [
            item.model_copy(deep=True)
            for item in sorted(items, key=lambda x: (x.date, x.created_at), reverse=True)
        ]

    def list_alerts(
        self,
        project_id: str,
        *,
        warehouse_id: str | None = None,
        category_id: str | None = None,
    ) -> list[Alert]:
        with self._lock:
            stocks = list(self._stock_bucket(project_id).values())
            materials = self._material_bucket(project_id)
            alerts: list[Alert] = []
            for stock in stocks:
                if warehouse_id and stock.warehouse_id != warehouse_id:
                    continue
                material = materials.get(stock.material_id)
                if material is None:
                    continue
                if category_id and material.category_id != category_id:
                    continue
                stock_min = stock.min_stock
                from_stock = stock_min is not None
                threshold = stock_min if stock_min is not None else material.min_stock
                if stock.quantity > threshold:
                    continue
                alerts.append(
                    Alert(
                        project_id=project_id,
                        material_id=material.id,
                        material_code=material.code,
                        material_name=material.name,
                        category_id=material.category_id,
                        warehouse_id=stock.warehouse_id,
                        warehouse_code=stock.warehouse_code,
                        warehouse_name=stock.warehouse_name,
                        current_quantity=stock.quantity,
                        threshold=threshold,
                        shortage=_qsum([threshold, -stock.quantity]),
                        threshold_source="stock" if from_stock else "material",
                    )
                )
        return sorted(alerts, key=lambda x: (x.material_code, x.warehouse_code))

    def overview(self, project_id: str) -> Overview:
        with self._lock:
            stocks = list(self._stock_bucket(project_id).values())
            documents: list[DocumentStatus | TransferStatus | StocktakeStatus] = []
            for bucket in (
                self._receipt_bucket(project_id),
                self._issue_bucket(project_id),
                self._requisition_bucket(project_id),
                self._return_bucket(project_id),
                self._transfer_bucket(project_id),
                self._stocktake_bucket(project_id),
            ):
                documents.extend(item.status for item in bucket.values())
            return Overview(
                project_id=project_id,
                category_count=len(self._category_bucket(project_id)),
                unit_count=len(self._unit_bucket(project_id)),
                material_count=len(self._material_bucket(project_id)),
                warehouse_count=len(self._warehouse_bucket(project_id)),
                stock_record_count=len(stocks),
                movement_count=len(self._movement_bucket(project_id)),
                receipt_count=len(self._receipt_bucket(project_id)),
                issue_count=len(self._issue_bucket(project_id)),
                transfer_count=len(self._transfer_bucket(project_id)),
                stocktake_count=len(self._stocktake_bucket(project_id)),
                requisition_count=len(self._requisition_bucket(project_id)),
                return_count=len(self._return_bucket(project_id)),
                draft_document_count=len([item for item in documents if item == "draft"]),
                confirmed_document_count=len(
                    [
                        item
                        for item in documents
                        if item in {"confirmed", "submitted", "completed"}
                    ]
                ),
                total_quantity=_qsum([item.quantity for item in stocks]),
                available_quantity=_qsum([item.available_quantity for item in stocks]),
                locked_quantity=_qsum([item.locked_quantity for item in stocks]),
                alert_count=len(self.list_alerts(project_id)),
            )


    def _prepare_out(
        self,
        project_id: str,
        warehouse_id: str,
        lines: list[DocumentLine],
        *,
        document_type: str,
        document_id: str,
        document_code: str,
        document_date: DateType,
        operator: str,
        reason: str,
        note: str,
        reference: tuple[str, str, str] | None = None,
        counterparty: tuple[str, str] | None = None,
    ) -> tuple[dict[tuple[str, str], Stock], list[Movement]]:
        self._check_available(project_id, warehouse_id, lines)
        now = datetime.now(UTC)
        changes: dict[tuple[str, str], Stock] = {}
        movements: list[Movement] = []
        for line in lines:
            key = self._stock_key(line.material_id, warehouse_id)
            base = changes.get(key) or self._stock_or_template(
                project_id, line.material_id, warehouse_id
            )
            updated = self._apply_delta(
                base, quantity_delta=-line.quantity, out_delta=line.quantity, now=now
            )
            movements.append(
                self._make_movement(
                    project_id=project_id,
                    stock=base,
                    direction="out",
                    quantity=line.quantity,
                    before_quantity=base.quantity,
                    after_quantity=updated.quantity,
                    document_type=document_type,
                    document_id=document_id,
                    document_code=document_code,
                    document_date=document_date,
                    operator=operator,
                    reason=reason,
                    note=note or line.note,
                    reference=reference,
                    counterparty=counterparty,
                )
            )
            changes[key] = updated
        return changes, movements

    def _prepare_in(
        self,
        project_id: str,
        warehouse_id: str,
        lines: list[DocumentLine],
        *,
        document_type: str,
        document_id: str,
        document_code: str,
        document_date: DateType,
        operator: str,
        reason: str,
        note: str,
        reference: tuple[str, str, str] | None = None,
    ) -> tuple[dict[tuple[str, str], Stock], list[Movement]]:
        now = datetime.now(UTC)
        changes: dict[tuple[str, str], Stock] = {}
        movements: list[Movement] = []
        for line in lines:
            key = self._stock_key(line.material_id, warehouse_id)
            base = changes.get(key) or self._stock_or_template(
                project_id, line.material_id, warehouse_id
            )
            updated = self._apply_delta(
                base, quantity_delta=line.quantity, in_delta=line.quantity, now=now
            )
            movements.append(
                self._make_movement(
                    project_id=project_id,
                    stock=base,
                    direction="in",
                    quantity=line.quantity,
                    before_quantity=base.quantity,
                    after_quantity=updated.quantity,
                    document_type=document_type,
                    document_id=document_id,
                    document_code=document_code,
                    document_date=document_date,
                    operator=operator,
                    reason=reason,
                    note=note or line.note,
                    reference=reference,
                )
            )
            changes[key] = updated
        return changes, movements

    def _commit_stock(
        self,
        project_id: str,
        changes: dict[tuple[str, str], Stock],
        movements: list[Movement],
    ) -> None:
        bucket = self._stock_bucket(project_id)
        for key, stock in changes.items():
            bucket[key] = stock
        self._movement_bucket(project_id).extend(movements)

    # ---------- 入库单 ----------
    def list_receipts(
        self, project_id: str, *, status: str | None = None, warehouse_id: str | None = None
    ) -> list[Receipt]:
        with self._lock:
            items = list(self._receipt_bucket(project_id).values())
        if status:
            items = [item for item in items if item.status == status]
        if warehouse_id:
            items = [item for item in items if item.warehouse_id == warehouse_id]
        return [
            item.model_copy(deep=True)
            for item in sorted(items, key=lambda x: (x.date, x.code), reverse=True)
        ]

    def get_receipt(self, project_id: str, receipt_id: str) -> Receipt:
        with self._lock:
            return self._require_receipt(project_id, receipt_id).model_copy(deep=True)

    def create_receipt(self, project_id: str, data: ReceiptInput) -> Receipt:
        with self._lock:
            warehouse = self._ensure_warehouse_active(project_id, data.warehouse_id)
            lines = self._build_document_lines(project_id, data.lines)
            code = self._next_code(project_id, "receipt")
            now = datetime.now(UTC)
            receipt = Receipt(
                id=uuid4().hex,
                project_id=project_id,
                code=code,
                warehouse_id=warehouse.id,
                warehouse_code=warehouse.code,
                warehouse_name=warehouse.name,
                date=data.date,
                supplier=data.supplier,
                operator=data.operator,
                reason=data.reason,
                note=data.note,
                lines=lines,
                status="draft",
                created_at=now,
                updated_at=now,
            )
            self._receipt_bucket(project_id)[receipt.id] = receipt
            return receipt.model_copy(deep=True)

    def update_receipt(
        self, project_id: str, receipt_id: str, patch: ReceiptPatch
    ) -> Receipt:
        with self._lock:
            bucket = self._receipt_bucket(project_id)
            receipt = bucket.get(receipt_id)
            if receipt is None:
                raise NotFoundError("入库单不存在")
            if receipt.status != "draft":
                raise BusinessRuleError("已确认的入库单不可修改")
            changes = patch.model_dump(exclude_unset=True)
            self._no_none(changes, "入库单")
            if patch.warehouse_id is not None:
                warehouse = self._ensure_warehouse_active(project_id, patch.warehouse_id)
                changes.update(
                    warehouse_id=warehouse.id,
                    warehouse_code=warehouse.code,
                    warehouse_name=warehouse.name,
                )
            if patch.lines is not None:
                changes["lines"] = self._build_document_lines(project_id, patch.lines)
            changes["updated_at"] = datetime.now(UTC)
            updated = _validate(Receipt, {**receipt.model_dump(), **changes}, "入库单数据校验失败")
            bucket[receipt_id] = updated
            return updated.model_copy(deep=True)

    def confirm_receipt(self, project_id: str, receipt_id: str) -> Receipt:
        with self._lock:
            bucket = self._receipt_bucket(project_id)
            receipt = bucket.get(receipt_id)
            if receipt is None:
                raise NotFoundError("入库单不存在")
            if receipt.status == "confirmed":
                return receipt.model_copy(deep=True)
            warehouse = self._ensure_warehouse_active(project_id, receipt.warehouse_id)
            for line in receipt.lines:
                self._ensure_material_active(project_id, line.material_id)
            changes, movements = self._prepare_in(
                project_id,
                warehouse.id,
                receipt.lines,
                document_type="receipt",
                document_id=receipt.id,
                document_code=receipt.code,
                document_date=receipt.date,
                operator=receipt.operator,
                reason=receipt.reason,
                note=receipt.note,
            )
            self._commit_stock(project_id, changes, movements)
            now = datetime.now(UTC)
            updated = receipt.model_copy(
                update={"status": "confirmed", "confirmed_at": now, "updated_at": now}
            )
            bucket[receipt_id] = updated
            return updated.model_copy(deep=True)

    def reverse_receipt(self, project_id: str, receipt_id: str) -> Receipt:
        with self._lock:
            bucket = self._receipt_bucket(project_id)
            receipt = bucket.get(receipt_id)
            if receipt is None:
                raise NotFoundError("入库单不存在")
            if receipt.status != "confirmed":
                raise BusinessRuleError("只有已确认的入库单才能冲销")
            if receipt.reversal_id is not None:
                return receipt.model_copy(deep=True)
            warehouse = self._require_warehouse(project_id, receipt.warehouse_id)
            for line in receipt.lines:
                self._require_material(project_id, line.material_id)
            self._check_available(project_id, warehouse.id, receipt.lines)
            reversal_id = uuid4().hex
            reversal_code = self._next_code(project_id, "receipt_reverse")
            changes, movements = self._prepare_out(
                project_id,
                warehouse.id,
                receipt.lines,
                document_type="receipt_reverse",
                document_id=reversal_id,
                document_code=reversal_code,
                document_date=DateType.today(),
                operator=receipt.operator,
                reason=receipt.reason or "入库冲销",
                note=receipt.note,
                reference=("receipt", receipt.id, receipt.code),
            )
            self._commit_stock(project_id, changes, movements)
            now = datetime.now(UTC)
            updated = receipt.model_copy(
                update={
                    "reversal_id": reversal_id,
                    "reversal_code": reversal_code,
                    "reversed_at": now,
                    "updated_at": now,
                }
            )
            bucket[receipt_id] = updated
            return updated.model_copy(deep=True)

    # ---------- 出库单 ----------
    def list_issues(
        self, project_id: str, *, status: str | None = None, warehouse_id: str | None = None
    ) -> list[Issue]:
        with self._lock:
            items = list(self._issue_bucket(project_id).values())
        if status:
            items = [item for item in items if item.status == status]
        if warehouse_id:
            items = [item for item in items if item.warehouse_id == warehouse_id]
        return [
            item.model_copy(deep=True)
            for item in sorted(items, key=lambda x: (x.date, x.code), reverse=True)
        ]

    def get_issue(self, project_id: str, issue_id: str) -> Issue:
        with self._lock:
            return self._require_issue(project_id, issue_id).model_copy(deep=True)

    def create_issue(self, project_id: str, data: IssueInput) -> Issue:
        with self._lock:
            warehouse = self._ensure_warehouse_active(project_id, data.warehouse_id)
            lines = self._build_document_lines(project_id, data.lines)
            code = self._next_code(project_id, "issue")
            now = datetime.now(UTC)
            issue = Issue(
                id=uuid4().hex,
                project_id=project_id,
                code=code,
                warehouse_id=warehouse.id,
                warehouse_code=warehouse.code,
                warehouse_name=warehouse.name,
                date=data.date,
                requester=data.requester,
                department=data.department,
                use_location=data.use_location,
                operator=data.operator,
                reason=data.reason,
                note=data.note,
                lines=lines,
                status="draft",
                created_at=now,
                updated_at=now,
            )
            self._issue_bucket(project_id)[issue.id] = issue
            return issue.model_copy(deep=True)

    def update_issue(self, project_id: str, issue_id: str, patch: IssuePatch) -> Issue:
        with self._lock:
            bucket = self._issue_bucket(project_id)
            issue = bucket.get(issue_id)
            if issue is None:
                raise NotFoundError("出库单不存在")
            if issue.status != "draft":
                raise BusinessRuleError("已确认的出库单不可修改")
            changes = patch.model_dump(exclude_unset=True)
            self._no_none(changes, "出库单")
            if patch.warehouse_id is not None:
                warehouse = self._ensure_warehouse_active(project_id, patch.warehouse_id)
                changes.update(
                    warehouse_id=warehouse.id,
                    warehouse_code=warehouse.code,
                    warehouse_name=warehouse.name,
                )
            if patch.lines is not None:
                changes["lines"] = self._build_document_lines(project_id, patch.lines)
            changes["updated_at"] = datetime.now(UTC)
            updated = _validate(Issue, {**issue.model_dump(), **changes}, "出库单数据校验失败")
            bucket[issue_id] = updated
            return updated.model_copy(deep=True)

    def confirm_issue(self, project_id: str, issue_id: str) -> Issue:
        with self._lock:
            bucket = self._issue_bucket(project_id)
            issue = bucket.get(issue_id)
            if issue is None:
                raise NotFoundError("出库单不存在")
            if issue.status == "confirmed":
                return issue.model_copy(deep=True)
            warehouse = self._ensure_warehouse_active(project_id, issue.warehouse_id)
            for line in issue.lines:
                self._ensure_material_active(project_id, line.material_id)
            changes, movements = self._prepare_out(
                project_id,
                warehouse.id,
                issue.lines,
                document_type="issue",
                document_id=issue.id,
                document_code=issue.code,
                document_date=issue.date,
                operator=issue.operator,
                reason=issue.reason,
                note=issue.note,
            )
            self._commit_stock(project_id, changes, movements)
            now = datetime.now(UTC)
            updated = issue.model_copy(
                update={"status": "confirmed", "confirmed_at": now, "updated_at": now}
            )
            bucket[issue_id] = updated
            return updated.model_copy(deep=True)

    # ---------- 调拨单 ----------
    def list_transfers(
        self, project_id: str, *, status: str | None = None, warehouse_id: str | None = None
    ) -> list[Transfer]:
        with self._lock:
            items = list(self._transfer_bucket(project_id).values())
        if status:
            items = [item for item in items if item.status == status]
        if warehouse_id:
            items = [
                item
                for item in items
                if item.from_warehouse_id == warehouse_id
                or item.to_warehouse_id == warehouse_id
            ]
        return [
            item.model_copy(deep=True)
            for item in sorted(items, key=lambda x: (x.date, x.code), reverse=True)
        ]

    def get_transfer(self, project_id: str, transfer_id: str) -> Transfer:
        with self._lock:
            return self._require_transfer(project_id, transfer_id).model_copy(deep=True)

    def _validate_transfer_warehouses(
        self, project_id: str, from_id: str, to_id: str
    ) -> tuple[Warehouse, Warehouse]:
        if from_id == to_id:
            raise BusinessRuleError("调出仓库与调入仓库不能相同")
        source = self._ensure_warehouse_active(project_id, from_id)
        target = self._ensure_warehouse_active(project_id, to_id)
        return source, target

    def create_transfer(self, project_id: str, data: TransferInput) -> Transfer:
        with self._lock:
            source, target = self._validate_transfer_warehouses(
                project_id, data.from_warehouse_id, data.to_warehouse_id
            )
            lines = self._build_document_lines(project_id, data.lines)
            code = self._next_code(project_id, "transfer")
            now = datetime.now(UTC)
            transfer = Transfer(
                id=uuid4().hex,
                project_id=project_id,
                code=code,
                from_warehouse_id=source.id,
                from_warehouse_code=source.code,
                from_warehouse_name=source.name,
                to_warehouse_id=target.id,
                to_warehouse_code=target.code,
                to_warehouse_name=target.name,
                date=data.date,
                operator=data.operator,
                reason=data.reason,
                note=data.note,
                lines=lines,
                status="draft",
                created_at=now,
                updated_at=now,
            )
            self._transfer_bucket(project_id)[transfer.id] = transfer
            return transfer.model_copy(deep=True)

    def update_transfer(
        self, project_id: str, transfer_id: str, patch: TransferPatch
    ) -> Transfer:
        with self._lock:
            bucket = self._transfer_bucket(project_id)
            transfer = bucket.get(transfer_id)
            if transfer is None:
                raise NotFoundError("调拨单不存在")
            if transfer.status != "draft":
                raise BusinessRuleError("已确认的调拨单不可修改")
            changes = patch.model_dump(exclude_unset=True)
            self._no_none(changes, "调拨单")
            from_id = patch.from_warehouse_id or transfer.from_warehouse_id
            to_id = patch.to_warehouse_id or transfer.to_warehouse_id
            source, target = self._validate_transfer_warehouses(project_id, from_id, to_id)
            changes.update(
                from_warehouse_id=source.id,
                from_warehouse_code=source.code,
                from_warehouse_name=source.name,
                to_warehouse_id=target.id,
                to_warehouse_code=target.code,
                to_warehouse_name=target.name,
            )
            if patch.lines is not None:
                changes["lines"] = self._build_document_lines(project_id, patch.lines)
            changes["updated_at"] = datetime.now(UTC)
            updated = _validate(
                Transfer, {**transfer.model_dump(), **changes}, "调拨单数据校验失败"
            )
            bucket[transfer_id] = updated
            return updated.model_copy(deep=True)

    def confirm_transfer(self, project_id: str, transfer_id: str) -> Transfer:
        with self._lock:
            bucket = self._transfer_bucket(project_id)
            transfer = bucket.get(transfer_id)
            if transfer is None:
                raise NotFoundError("调拨单不存在")
            if transfer.status != "draft":
                return transfer.model_copy(deep=True)
            source = self._ensure_warehouse_active(project_id, transfer.from_warehouse_id)
            target = self._ensure_warehouse_active(project_id, transfer.to_warehouse_id)
            if source.id == target.id:
                raise BusinessRuleError("调出仓库与调入仓库不能相同")
            for line in transfer.lines:
                self._ensure_material_active(project_id, line.material_id)
            self._check_available(project_id, source.id, transfer.lines)
            now = datetime.now(UTC)
            changes: dict[tuple[str, str], Stock] = {}
            for line in transfer.lines:
                key = self._stock_key(line.material_id, source.id)
                base = changes.get(key) or self._stock_or_template(
                    project_id, line.material_id, source.id
                )
                changes[key] = self._apply_delta(base, locked_delta=line.quantity, now=now)
            self._commit_stock(project_id, changes, [])
            updated = transfer.model_copy(
                update={
                    "status": "confirmed",
                    "confirmed_at": now,
                    "updated_at": now,
                }
            )
            bucket[transfer_id] = updated
            return updated.model_copy(deep=True)

    def complete_transfer(self, project_id: str, transfer_id: str) -> Transfer:
        with self._lock:
            bucket = self._transfer_bucket(project_id)
            transfer = bucket.get(transfer_id)
            if transfer is None:
                raise NotFoundError("调拨单不存在")
            if transfer.status == "completed":
                return transfer.model_copy(deep=True)
            if transfer.status != "confirmed":
                raise BusinessRuleError("调拨单必须先确认才能完成")
            source = self._require_warehouse(project_id, transfer.from_warehouse_id)
            target = self._require_warehouse(project_id, transfer.to_warehouse_id)
            if source.id == target.id:
                raise BusinessRuleError("调出仓库与调入仓库不能相同")
            required: dict[str, Decimal] = {}
            for line in transfer.lines:
                required[line.material_id] = _qsum(
                    [required.get(line.material_id, ZERO_QUANTITY), line.quantity]
                )
            stock_bucket = self._stock_bucket(project_id)
            for material_id, quantity in required.items():
                stock = stock_bucket.get(self._stock_key(material_id, source.id))
                if stock is None or stock.locked_quantity < quantity:
                    raise BusinessRuleError("调出仓库锁定数量不足，无法完成调拨")
            now = datetime.now(UTC)
            changes: dict[tuple[str, str], Stock] = {}
            movements: list[Movement] = []
            for line in transfer.lines:
                source_key = self._stock_key(line.material_id, source.id)
                target_key = self._stock_key(line.material_id, target.id)
                source_base = changes.get(source_key) or self._stock_or_template(
                    project_id, line.material_id, source.id
                )
                target_base = changes.get(target_key) or self._stock_or_template(
                    project_id, line.material_id, target.id
                )
                source_updated = self._apply_delta(
                    source_base,
                    quantity_delta=-line.quantity,
                    locked_delta=-line.quantity,
                    out_delta=line.quantity,
                    now=now,
                )
                target_updated = self._apply_delta(
                    target_base, quantity_delta=line.quantity, in_delta=line.quantity, now=now
                )
                movements.extend(
                    [
                        self._make_movement(
                            project_id=project_id,
                            stock=source_base,
                            direction="out",
                            quantity=line.quantity,
                            before_quantity=source_base.quantity,
                            after_quantity=source_updated.quantity,
                            document_type="transfer",
                            document_id=transfer.id,
                            document_code=transfer.code,
                            document_date=transfer.date,
                            operator=transfer.operator,
                            reason=transfer.reason,
                            note=transfer.note or line.note,
                            counterparty=(target.id, target.name),
                        ),
                        self._make_movement(
                            project_id=project_id,
                            stock=target_base,
                            direction="in",
                            quantity=line.quantity,
                            before_quantity=target_base.quantity,
                            after_quantity=target_updated.quantity,
                            document_type="transfer",
                            document_id=transfer.id,
                            document_code=transfer.code,
                            document_date=transfer.date,
                            operator=transfer.operator,
                            reason=transfer.reason,
                            note=transfer.note or line.note,
                            counterparty=(source.id, source.name),
                        ),
                    ]
                )
                changes[source_key] = source_updated
                changes[target_key] = target_updated
            self._commit_stock(project_id, changes, movements)
            updated = transfer.model_copy(
                update={
                    "status": "completed",
                    "completed_at": now,
                    "updated_at": now,
                }
            )
            bucket[transfer_id] = updated
            return updated.model_copy(deep=True)


    # ---------- 盘点单 ----------
    def list_stocktakes(
        self, project_id: str, *, status: str | None = None, warehouse_id: str | None = None
    ) -> list[Stocktake]:
        with self._lock:
            items = list(self._stocktake_bucket(project_id).values())
        if status:
            items = [item for item in items if item.status == status]
        if warehouse_id:
            items = [item for item in items if item.warehouse_id == warehouse_id]
        return [
            item.model_copy(deep=True)
            for item in sorted(items, key=lambda x: (x.date, x.code), reverse=True)
        ]

    def get_stocktake(self, project_id: str, stocktake_id: str) -> Stocktake:
        with self._lock:
            return self._require_stocktake(project_id, stocktake_id).model_copy(deep=True)

    def create_stocktake(self, project_id: str, data: StocktakeInput) -> Stocktake:
        with self._lock:
            warehouse = self._ensure_warehouse_active(project_id, data.warehouse_id)
            lines = self._build_stocktake_lines(project_id, warehouse.id, data.lines)
            gain, loss = self._variance_totals(lines)
            code = self._next_code(project_id, "stocktake")
            now = datetime.now(UTC)
            stocktake = Stocktake(
                id=uuid4().hex,
                project_id=project_id,
                code=code,
                warehouse_id=warehouse.id,
                warehouse_code=warehouse.code,
                warehouse_name=warehouse.name,
                date=data.date,
                reason=data.reason,
                note=data.note,
                operator=data.operator,
                lines=lines,
                status="draft",
                gain_quantity=gain,
                loss_quantity=loss,
                created_at=now,
                updated_at=now,
            )
            self._stocktake_bucket(project_id)[stocktake.id] = stocktake
            return stocktake.model_copy(deep=True)

    def update_stocktake(
        self, project_id: str, stocktake_id: str, patch: StocktakePatch
    ) -> Stocktake:
        with self._lock:
            bucket = self._stocktake_bucket(project_id)
            stocktake = bucket.get(stocktake_id)
            if stocktake is None:
                raise NotFoundError("盘点单不存在")
            if stocktake.status != "draft":
                raise BusinessRuleError("已提交或已确认的盘点单不可修改")
            changes = patch.model_dump(exclude_unset=True)
            self._no_none(changes, "盘点单")
            warehouse_id = patch.warehouse_id or stocktake.warehouse_id
            warehouse = self._ensure_warehouse_active(project_id, warehouse_id)
            changes.update(
                warehouse_id=warehouse.id,
                warehouse_code=warehouse.code,
                warehouse_name=warehouse.name,
            )
            if patch.lines is not None:
                changes["lines"] = self._build_stocktake_lines(
                    project_id, warehouse.id, patch.lines
                )
            changes["updated_at"] = datetime.now(UTC)
            updated = _validate(
                Stocktake, {**stocktake.model_dump(), **changes}, "盘点单数据校验失败"
            )
            gain, loss = self._variance_totals(updated.lines)
            updated = updated.model_copy(
                update={"gain_quantity": gain, "loss_quantity": loss}
            )
            bucket[stocktake_id] = updated
            return updated.model_copy(deep=True)

    def submit_stocktake(self, project_id: str, stocktake_id: str) -> Stocktake:
        with self._lock:
            bucket = self._stocktake_bucket(project_id)
            stocktake = bucket.get(stocktake_id)
            if stocktake is None:
                raise NotFoundError("盘点单不存在")
            if stocktake.status in {"submitted", "confirmed"}:
                return stocktake.model_copy(deep=True)
            warehouse = self._ensure_warehouse_active(project_id, stocktake.warehouse_id)
            lines = self._build_stocktake_lines(project_id, warehouse.id, stocktake.lines)
            if any(line.variance != ZERO_QUANTITY for line in lines):
                if not stocktake.reason.strip() and any(
                    not line.note.strip() for line in lines if line.variance != ZERO_QUANTITY
                ):
                    raise BusinessRuleError("存在盘盈或盘亏时必须填写原因")
            gain, loss = self._variance_totals(lines)
            now = datetime.now(UTC)
            updated = stocktake.model_copy(
                update={
                    "lines": lines,
                    "gain_quantity": gain,
                    "loss_quantity": loss,
                    "status": "submitted",
                    "submitted_at": now,
                    "updated_at": now,
                }
            )
            bucket[stocktake_id] = updated
            return updated.model_copy(deep=True)

    def confirm_stocktake(self, project_id: str, stocktake_id: str) -> Stocktake:
        with self._lock:
            bucket = self._stocktake_bucket(project_id)
            stocktake = bucket.get(stocktake_id)
            if stocktake is None:
                raise NotFoundError("盘点单不存在")
            if stocktake.status == "confirmed":
                return stocktake.model_copy(deep=True)
            if stocktake.status != "submitted":
                raise BusinessRuleError("盘点单必须先提交才能确认")
            self._require_warehouse(project_id, stocktake.warehouse_id)
            for line in stocktake.lines:
                current = self._available_quantity(
                    project_id, line.material_id, stocktake.warehouse_id
                )
                if current != line.system_quantity:
                    raise BusinessRuleError("盘点期间库存发生变化，请重新提交盘点单")
                if line.variance != ZERO_QUANTITY and not (
                    stocktake.reason.strip() or line.note.strip()
                ):
                    raise BusinessRuleError("存在盘盈或盘亏时必须填写原因")
            now = datetime.now(UTC)
            changes: dict[tuple[str, str], Stock] = {}
            movements: list[Movement] = []
            for line in stocktake.lines:
                if line.variance == ZERO_QUANTITY:
                    continue
                key = self._stock_key(line.material_id, stocktake.warehouse_id)
                base = changes.get(key) or self._stock_or_template(
                    project_id, line.material_id, stocktake.warehouse_id
                )
                amount = abs(line.variance)
                if line.variance > ZERO_QUANTITY:
                    updated = self._apply_delta(
                        base, quantity_delta=amount, in_delta=amount, now=now
                    )
                    direction: Direction = "in"
                else:
                    updated = self._apply_delta(
                        base, quantity_delta=-amount, out_delta=amount, now=now
                    )
                    direction = "out"
                movements.append(
                    self._make_movement(
                        project_id=project_id,
                        stock=base,
                        direction=direction,
                        quantity=amount,
                        before_quantity=base.quantity,
                        after_quantity=updated.quantity,
                        document_type="stocktake",
                        document_id=stocktake.id,
                        document_code=stocktake.code,
                        document_date=stocktake.date,
                        operator=stocktake.operator,
                        reason=stocktake.reason or "库存盘点调整",
                        note=line.note,
                    )
                )
                changes[key] = updated
            self._commit_stock(project_id, changes, movements)
            updated_doc = stocktake.model_copy(
                update={"status": "confirmed", "confirmed_at": now, "updated_at": now}
            )
            bucket[stocktake_id] = updated_doc
            return updated_doc.model_copy(deep=True)

    # ---------- 领料单 ----------
    def list_requisitions(
        self,
        project_id: str,
        *,
        status: str | None = None,
        warehouse_id: str | None = None,
        search: str | None = None,
    ) -> list[Requisition]:
        with self._lock:
            items = list(self._requisition_bucket(project_id).values())
        if status:
            items = [item for item in items if item.status == status]
        if warehouse_id:
            items = [item for item in items if item.warehouse_id == warehouse_id]
        if search:
            term = search.strip().casefold()
            items = [
                item
                for item in items
                if term in item.code.casefold()
                or term in item.requester.casefold()
                or term in item.department.casefold()
                or term in item.purpose.casefold()
            ]
        return [
            item.model_copy(deep=True)
            for item in sorted(items, key=lambda x: (x.date, x.code), reverse=True)
        ]

    def get_requisition(self, project_id: str, requisition_id: str) -> Requisition:
        with self._lock:
            return self._require_requisition(project_id, requisition_id).model_copy(deep=True)

    def create_requisition(self, project_id: str, data: RequisitionInput) -> Requisition:
        with self._lock:
            warehouse = self._ensure_warehouse_active(project_id, data.warehouse_id)
            lines = self._build_document_lines(project_id, data.lines)
            code = self._next_code(project_id, "requisition")
            now = datetime.now(UTC)
            requisition = Requisition(
                id=uuid4().hex,
                project_id=project_id,
                code=code,
                warehouse_id=warehouse.id,
                warehouse_code=warehouse.code,
                warehouse_name=warehouse.name,
                date=data.date,
                requester=data.requester,
                department=data.department,
                use_location=data.use_location,
                purpose=data.purpose,
                operator=data.operator,
                note=data.note,
                lines=lines,
                status="draft",
                created_at=now,
                updated_at=now,
            )
            self._requisition_bucket(project_id)[requisition.id] = requisition
            return requisition.model_copy(deep=True)

    def update_requisition(
        self, project_id: str, requisition_id: str, patch: RequisitionPatch
    ) -> Requisition:
        with self._lock:
            bucket = self._requisition_bucket(project_id)
            requisition = bucket.get(requisition_id)
            if requisition is None:
                raise NotFoundError("领料单不存在")
            if requisition.status != "draft":
                raise BusinessRuleError("已确认的领料单不可修改")
            changes = patch.model_dump(exclude_unset=True)
            self._no_none(changes, "领料单")
            if patch.warehouse_id is not None:
                warehouse = self._ensure_warehouse_active(project_id, patch.warehouse_id)
                changes.update(
                    warehouse_id=warehouse.id,
                    warehouse_code=warehouse.code,
                    warehouse_name=warehouse.name,
                )
            if patch.lines is not None:
                changes["lines"] = self._build_document_lines(project_id, patch.lines)
            changes["updated_at"] = datetime.now(UTC)
            updated = _validate(
                Requisition, {**requisition.model_dump(), **changes}, "领料单数据校验失败"
            )
            bucket[requisition_id] = updated
            return updated.model_copy(deep=True)

    def confirm_requisition(self, project_id: str, requisition_id: str) -> Requisition:
        with self._lock:
            bucket = self._requisition_bucket(project_id)
            requisition = bucket.get(requisition_id)
            if requisition is None:
                raise NotFoundError("领料单不存在")
            if requisition.status == "confirmed":
                return requisition.model_copy(deep=True)
            warehouse = self._ensure_warehouse_active(project_id, requisition.warehouse_id)
            for line in requisition.lines:
                self._ensure_material_active(project_id, line.material_id)
            changes, movements = self._prepare_out(
                project_id,
                warehouse.id,
                requisition.lines,
                document_type="requisition",
                document_id=requisition.id,
                document_code=requisition.code,
                document_date=requisition.date,
                operator=requisition.operator,
                reason=requisition.purpose or "领料出库",
                note=requisition.note,
            )
            self._commit_stock(project_id, changes, movements)
            now = datetime.now(UTC)
            updated = requisition.model_copy(
                update={"status": "confirmed", "confirmed_at": now, "updated_at": now}
            )
            bucket[requisition_id] = updated
            return updated.model_copy(deep=True)

    def requisition_summary(
        self,
        project_id: str,
        *,
        status: str | None = None,
        warehouse_id: str | None = None,
        date_from: DateType | None = None,
        date_to: DateType | None = None,
    ) -> RequisitionSummary:
        if date_from and date_to and date_to < date_from:
            raise BusinessRuleError("结束日期不能早于开始日期")
        with self._lock:
            documents = list(self._requisition_bucket(project_id).values())
        if status:
            documents = [item for item in documents if item.status == status]
        if warehouse_id:
            documents = [item for item in documents if item.warehouse_id == warehouse_id]
        if date_from:
            documents = [item for item in documents if item.date >= date_from]
        if date_to:
            documents = [item for item in documents if item.date <= date_to]
        rows: dict[str, dict[str, Any]] = {}
        for document in documents:
            for line in document.lines:
                row = rows.setdefault(
                    line.material_id,
                    {
                        "material_id": line.material_id,
                        "material_code": line.material_code,
                        "material_name": line.material_name,
                        "specification": line.specification,
                        "unit_code": line.unit_code,
                        "unit_name": line.unit_name,
                        "requisition_ids": set(),
                        "line_count": 0,
                        "confirmed_quantity": ZERO_QUANTITY,
                        "draft_quantity": ZERO_QUANTITY,
                    },
                )
                row["requisition_ids"].add(document.id)
                row["line_count"] += 1
                field = "confirmed_quantity" if document.status == "confirmed" else "draft_quantity"
                row[field] = _qsum([row[field], line.quantity])
        materials: list[RequisitionSummaryRow] = []
        for row in rows.values():
            confirmed = _quantity(row["confirmed_quantity"])
            draft = _quantity(row["draft_quantity"])
            materials.append(
                RequisitionSummaryRow(
                    material_id=row["material_id"],
                    material_code=row["material_code"],
                    material_name=row["material_name"],
                    specification=row["specification"],
                    unit_code=row["unit_code"],
                    unit_name=row["unit_name"],
                    requisition_count=len(row["requisition_ids"]),
                    line_count=row["line_count"],
                    quantity=confirmed,
                    confirmed_quantity=confirmed,
                    draft_quantity=draft,
                )
            )
        materials.sort(key=lambda item: item.material_code)
        return RequisitionSummary(
            project_id=project_id,
            requisition_count=len(documents),
            confirmed_count=len([item for item in documents if item.status == "confirmed"]),
            draft_count=len([item for item in documents if item.status == "draft"]),
            total_quantity=_qsum([item.quantity for item in materials]),
            materials=materials,
        )

    # ---------- 退料单 ----------
    def _validate_return_lines(
        self,
        project_id: str,
        requisition: Requisition,
        lines: list[DocumentLine],
        warehouse_id: str,
    ) -> None:
        if warehouse_id != requisition.warehouse_id:
            raise BusinessRuleError("退料仓库必须与原领料单仓库一致")
        requisition_quantities: dict[str, Decimal] = {}
        for line in requisition.lines:
            requisition_quantities[line.material_id] = _qsum(
                [requisition_quantities.get(line.material_id, ZERO_QUANTITY), line.quantity]
            )
        returned: dict[str, Decimal] = {}
        for document in self._return_bucket(project_id).values():
            if document.requisition_id != requisition.id or document.status != "confirmed":
                continue
            for line in document.lines:
                returned[line.material_id] = _qsum(
                    [returned.get(line.material_id, ZERO_QUANTITY), line.quantity]
                )
        required: dict[str, Decimal] = {}
        for line in lines:
            if line.material_id not in requisition_quantities:
                raise BusinessRuleError("退料物料不属于原领料单")
            required[line.material_id] = _qsum(
                [required.get(line.material_id, ZERO_QUANTITY), line.quantity]
            )
        for material_id, quantity in required.items():
            material = self._require_material(project_id, material_id)
            limit = _qsum(
                [requisition_quantities[material_id], -returned.get(material_id, ZERO_QUANTITY)]
            )
            if quantity > limit:
                raise BusinessRuleError(
                    f"退料数量超出可退数量：{material.name} 最多可退 {limit}"
                )

    def list_returns(self, project_id: str, *, status: str | None = None) -> list[Return]:
        with self._lock:
            items = list(self._return_bucket(project_id).values())
        if status:
            items = [item for item in items if item.status == status]
        return [
            item.model_copy(deep=True)
            for item in sorted(items, key=lambda x: (x.date, x.code), reverse=True)
        ]

    def get_return(self, project_id: str, return_id: str) -> Return:
        with self._lock:
            return self._require_return(project_id, return_id).model_copy(deep=True)

    def create_return(self, project_id: str, data: ReturnInput) -> Return:
        with self._lock:
            requisition = self._require_requisition(project_id, data.requisition_id)
            if requisition.status != "confirmed":
                raise BusinessRuleError("只有已确认的领料单才能退料")
            warehouse = self._ensure_warehouse_active(project_id, data.warehouse_id)
            lines = self._build_document_lines(project_id, data.lines)
            self._validate_return_lines(project_id, requisition, lines, warehouse.id)
            code = self._next_code(project_id, "return")
            now = datetime.now(UTC)
            document = Return(
                id=uuid4().hex,
                project_id=project_id,
                code=code,
                requisition_id=requisition.id,
                requisition_code=requisition.code,
                warehouse_id=warehouse.id,
                warehouse_code=warehouse.code,
                warehouse_name=warehouse.name,
                date=data.date,
                reason=data.reason,
                operator=data.operator,
                note=data.note,
                lines=lines,
                status="draft",
                created_at=now,
                updated_at=now,
            )
            self._return_bucket(project_id)[document.id] = document
            return document.model_copy(deep=True)

    def confirm_return(self, project_id: str, return_id: str) -> Return:
        with self._lock:
            bucket = self._return_bucket(project_id)
            document = bucket.get(return_id)
            if document is None:
                raise NotFoundError("退料单不存在")
            if document.status == "confirmed":
                return document.model_copy(deep=True)
            requisition = self._require_requisition(project_id, document.requisition_id)
            if requisition.status != "confirmed":
                raise BusinessRuleError("原领料单状态异常，不能确认退料")
            warehouse = self._ensure_warehouse_active(project_id, document.warehouse_id)
            self._validate_return_lines(project_id, requisition, document.lines, warehouse.id)
            changes, movements = self._prepare_in(
                project_id,
                warehouse.id,
                document.lines,
                document_type="return",
                document_id=document.id,
                document_code=document.code,
                document_date=document.date,
                operator=document.operator,
                reason=document.reason or "领料退库",
                note=document.note,
                reference=("requisition", requisition.id, requisition.code),
            )
            self._commit_stock(project_id, changes, movements)
            now = datetime.now(UTC)
            updated = document.model_copy(
                update={"status": "confirmed", "confirmed_at": now, "updated_at": now}
            )
            bucket[return_id] = updated
            returned_quantity = _qsum([line.quantity for line in document.lines])
            requisition_bucket = self._requisition_bucket(project_id)
            requisition_bucket[requisition.id] = requisition.model_copy(
                update={
                    "returned_quantity": _qsum(
                        [requisition.returned_quantity, returned_quantity]
                    ),
                    "updated_at": now,
                }
            )
            return updated.model_copy(deep=True)
