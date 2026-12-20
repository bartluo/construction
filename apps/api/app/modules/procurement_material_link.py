"""采购验收与材料入库的双向只读关联。

本模块不持有业务数据，只做两类工作：

1. 关联登记（``InMemoryProcurementMaterialLinkRepository``）：记录「采购验收记录 ↔
   材料入库单」的显式关联。关联必须由调用方显式提交 ``order_line_id`` 与
   ``material_id``，不存在按名称/规格文本猜测的路径。登记时在锁内完成全部业务校验
   （项目归属、验收状态、物料映射、单位一致、可入库数量），校验通过后才写入。
2. 只读汇总（``ProcurementMaterialLinkService``）：在无锁状态下取两侧仓储快照，
   计算验收可入库数量、已入库数量与剩余数量，并生成采购侧/材料侧的摘要。查询不写
   任何库存，不调用冲销或入库接口。

数量口径：
    可入库数量 = 验收合格数量 - 同批次已登记退货数量
    已入库数量 = 关联到该验收明细、且入库单未冲销的有效入库数量（草稿单计入占用）
    剩余可入库 = 可入库数量 - 已入库数量

    入库单明细数量 = 入库单中 material_id 完全一致的明细数量之和
    入库单剩余可关联 = 入库单明细数量 - 该入库单同一材料上全部有效关联数量之和

登记数量必须同时不超过「采购验收剩余可入库」与「入库单明细剩余可关联」。

拒收数量、未验收数量（到货登记量 - 验收量）均不计入可入库数量。

退货口径限制：采购退货 ``ReturnRecord`` 没有状态字段，登记即生效并同步扣减订单合格
数量，因此全部已登记退货都计入扣减；系统中不存在「未生效退货」可区分。
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from threading import RLock
from typing import Literal, Protocol
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError
from app.modules.materials import (
    QUANTITY_UNIT,
    ZERO_QUANTITY,
    DocumentLine,
    Material,
    MaterialsRepository,
)
from app.modules.materials import (
    Receipt as MaterialReceipt,
)
from app.modules.procurement import (
    AcceptanceRecord,
    ProcurementRepository,
    PurchaseOrder,
)
from app.modules.procurement import (
    Receipt as ProcurementReceipt,
)
from app.modules.projects import ProjectRepository

LinkStatus = Literal["active"]

LOOKUP_UNAVAILABLE = "lookup_unavailable"


def _quantity(value: Decimal) -> Decimal:
    return value.quantize(QUANTITY_UNIT, rounding=ROUND_HALF_UP)


def _to_decimal(value: str | Decimal | int) -> Decimal:
    try:
        return _quantity(Decimal(str(value).strip()))
    except (InvalidOperation, ValueError) as exc:
        raise BusinessRuleError(f"验收数量格式非法：{value}") from exc


class LinkInput(BaseModel):
    """关联登记入参。order_line_id 与 material_id 必须显式给出。"""

    model_config = ConfigDict(extra="forbid")

    material_receipt_id: str = Field(min_length=1)
    acceptance_id: str = Field(min_length=1)
    order_line_id: str = Field(min_length=1)
    material_id: str = Field(min_length=1)
    quantity: Decimal = Field(gt=ZERO_QUANTITY)
    note: str = Field(default="", max_length=500)


class LinkRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    project_id: str
    order_id: str
    order_code: str
    procurement_receipt_id: str
    batch_no: int
    acceptance_id: str
    accepted_on: str
    acceptance_result: str
    order_line_id: str
    order_line_no: int
    order_line_name: str
    unit: str
    material_receipt_id: str
    material_id: str
    material_code: str
    material_name: str
    material_unit: str
    quantity: Decimal
    status: LinkStatus = "active"
    note: str = ""
    created_at: datetime


class LinkView(BaseModel):
    """关联明细视图（含实时可入库/剩余数量）。"""

    model_config = ConfigDict(extra="forbid")

    link_id: str
    acceptance_id: str
    accepted_on: str
    acceptance_result: str
    order_id: str
    order_code: str
    order_line_id: str
    order_line_no: int
    order_line_name: str
    unit: str
    procurement_receipt_id: str
    batch_no: int
    material_receipt_id: str
    material_id: str
    material_code: str
    material_name: str
    quantity: Decimal
    accepted_quantity: Decimal
    returned_quantity: Decimal
    available_quantity: Decimal
    consumed_quantity: Decimal
    remaining_quantity: Decimal
    material_receipt_status: str = ""
    material_receipt_reversed: bool = False
    material_receipt_quantity: Decimal = ZERO_QUANTITY
    material_receipt_consumed_quantity: Decimal = ZERO_QUANTITY
    material_receipt_remaining_quantity: Decimal = ZERO_QUANTITY


class AcceptanceSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    acceptance_id: str
    accepted_on: str
    result: str
    lines: list[LinkView] = Field(default_factory=list)


class MaterialReceiptBrief(BaseModel):
    model_config = ConfigDict(extra="forbid")

    receipt_id: str
    code: str = ""
    warehouse_id: str = ""
    warehouse_name: str = ""
    date: str = ""
    status: str = ""
    reversed: bool = False
    reversal_code: str | None = None
    lines: list[dict[str, str]] = Field(default_factory=list)
    links: list[LinkView] = Field(default_factory=list)
    available: bool = True
    error_code: str = ""
    message: str = ""


class ProcurementLinkSummary(BaseModel):
    """采购侧：某到货批次的验收记录及其入库情况。"""

    model_config = ConfigDict(extra="forbid")

    procurement_receipt_id: str
    order_id: str
    order_code: str
    batch_no: int
    receipt_status: str
    received_on: str
    acceptances: list[AcceptanceSummary] = Field(default_factory=list)
    material_receipts: list[MaterialReceiptBrief] = Field(default_factory=list)
    lookup_available: bool = True


class MaterialProcurementSource(BaseModel):
    """材料入库侧：采购来源。非采购来源时 ``is_procurement=False``。"""

    model_config = ConfigDict(extra="forbid")

    material_receipt_id: str
    is_procurement: bool = False
    lookup_available: bool = True
    message: str = ""
    order_id: str = ""
    order_code: str = ""
    supplier_name: str = ""
    procurement_receipt_id: str = ""
    batch_no: int = 0
    received_on: str = ""
    lines: list[dict[str, str]] = Field(default_factory=list)
    acceptances: list[AcceptanceSummary] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# 数量规则（纯函数，登记与只读汇总共用）
# ---------------------------------------------------------------------------


def find_acceptance(receipt: ProcurementReceipt, acceptance_id: str) -> AcceptanceRecord:
    for record in receipt.acceptances:
        if record.id == acceptance_id:
            return record
    raise NotFoundError("验收记录不存在")


def _acceptance_line(record: AcceptanceRecord, order_line_id: str) -> dict[str, str]:
    for item in record.lines:
        if item.get("order_line_id") == order_line_id:
            return item
    raise NotFoundError("验收记录中不存在该采购明细")


def _returned_quantity(receipt: ProcurementReceipt, order_line_id: str) -> Decimal:
    total = sum(
        (
            _to_decimal(item["quantity"])
            for record in receipt.returns
            for item in record.lines
            if item.get("order_line_id") == order_line_id
        ),
        ZERO_QUANTITY,
    )
    return _quantity(total)


def acceptance_quantities(
    receipt: ProcurementReceipt, acceptance_id: str, order_line_id: str
) -> tuple[Decimal, Decimal, Decimal]:
    """返回 (验收合格数量, 已退货数量, 可入库数量)。拒收数量不参与计算。"""
    record = find_acceptance(receipt, acceptance_id)
    line = _acceptance_line(record, order_line_id)
    accepted = _to_decimal(line.get("accepted_quantity", "0"))
    returned = _returned_quantity(receipt, order_line_id)
    available = _quantity(accepted - returned)
    if available < ZERO_QUANTITY:
        available = ZERO_QUANTITY
    return accepted, returned, available


def _active_links(records: list[LinkRecord]) -> list[LinkRecord]:
    return [item for item in records if item.status == "active"]


def _receipt_lines(receipt: MaterialReceipt, material_id: str) -> list[DocumentLine]:
    """返回入库单中 material_id 完全一致的明细（多行时全部返回，不做文本匹配）。"""
    return [line for line in receipt.lines if line.material_id == material_id]


def receipt_material_quantities(
    receipt: MaterialReceipt, material_id: str, records: list[LinkRecord]
) -> tuple[Decimal, Decimal, Decimal]:
    """返回 (入库单该材料明细数量, 已被关联占用数量, 剩余可关联数量)。

    占用按「同一入库单 + 同一材料」累计，不同验收记录关联到同一入库单时合并计算。
    """
    lines = _receipt_lines(receipt, material_id)
    if not lines:
        raise BusinessRuleError(
            f"入库单 {receipt.code} 不包含物料 {material_id}，不能作为该材料的入库凭据"
        )
    total = _quantity(sum((line.quantity for line in lines), ZERO_QUANTITY))
    consumed = _quantity(
        sum(
            (
                item.quantity
                for item in _active_links(records)
                if item.material_receipt_id == receipt.id and item.material_id == material_id
            ),
            ZERO_QUANTITY,
        )
    )
    return total, consumed, _quantity(total - consumed)


def _ensure_receipt_linkable(receipt: MaterialReceipt) -> None:
    """校验入库单可作为有效入库凭据：草稿未入库、已冲销均不可建立新关联。"""
    if receipt.reversal_id is not None:
        raise BusinessRuleError(
            f"入库单 {receipt.code} 已冲销，不能作为采购来源关联的入库凭据"
        )
    if receipt.status != "confirmed":
        raise BusinessRuleError(
            f"入库单 {receipt.code} 尚未确认入库，不能作为采购来源关联的入库凭据"
        )


# ---------------------------------------------------------------------------
# 关联仓储
# ---------------------------------------------------------------------------


class LinkRepository(Protocol):
    def create(self, project_id: str, data: LinkInput) -> LinkRecord: ...
    def list_all(self, project_id: str) -> list[LinkRecord]: ...
    def list_by_material_receipt(self, project_id: str, receipt_id: str) -> list[LinkRecord]: ...
    def list_by_acceptance(self, project_id: str, acceptance_id: str) -> list[LinkRecord]: ...
    def list_by_order(self, project_id: str, order_id: str) -> list[LinkRecord]: ...


class InMemoryProcurementMaterialLinkRepository:
    """关联登记仓储。

    跨仓储调用一律在释放自身锁之后执行：先在采购/材料仓储取得深拷贝快照，再回到
    本仓储锁内做重复判断与数量校验并写入，避免双仓储锁嵌套。
    """

    def __init__(
        self,
        *,
        projects: ProjectRepository,
        procurement: ProcurementRepository,
        materials: MaterialsRepository,
    ) -> None:
        self._projects = projects
        self._procurement = procurement
        self._materials = materials
        self._links: dict[str, list[LinkRecord]] = {}
        self._lock = RLock()

    def _bucket(self, project_id: str) -> list[LinkRecord]:
        return self._links.setdefault(project_id, [])

    def _snapshot(
        self, project_id: str, order_id: str
    ) -> tuple[PurchaseOrder, list[ProcurementReceipt]]:
        return (
            self._procurement.get_order(project_id, order_id),
            self._procurement.list_receipts(project_id, order_id=order_id),
        )

    def _locate_source(self, project_id: str, acceptance_id: str) -> tuple[str, ProcurementReceipt]:
        for receipt in self._procurement.list_receipts(project_id):
            if any(record.id == acceptance_id for record in receipt.acceptances):
                return receipt.order_id, receipt
        raise NotFoundError("验收记录不存在")

    def create(self, project_id: str, data: LinkInput) -> LinkRecord:
        # 依次取快照，每步都在本仓储锁之外完成
        self._projects.get(project_id)
        material_receipt = self._materials.get_receipt(project_id, data.material_receipt_id)
        material = self._materials.get_material(project_id, data.material_id)
        order_id, source = self._locate_source(project_id, data.acceptance_id)
        order, _ = self._snapshot(project_id, order_id)
        if source.project_id != project_id:
            raise NotFoundError("验收记录不存在")
        if material_receipt.project_id != project_id:
            raise NotFoundError("入库单不存在")

        with self._lock:
            bucket = self._bucket(project_id)
            if any(
                item.material_receipt_id == material_receipt.id
                and item.acceptance_id == data.acceptance_id
                and item.order_line_id == data.order_line_id
                for item in bucket
            ):
                raise ConflictError("该入库单已关联此验收明细，不允许重复关联")
            order_line = next((line for line in order.lines if line.id == data.order_line_id), None)
            if order_line is None:
                raise BusinessRuleError("采购明细不属于该采购订单")
            unit_name = self._ensure_unit(order_line.unit, material)
            _ensure_receipt_linkable(material_receipt)
            _, _, available = acceptance_quantities(source, data.acceptance_id, data.order_line_id)
            consumed = _quantity(
                sum(
                    (
                        item.quantity
                        for item in _active_links(bucket)
                        if item.acceptance_id == data.acceptance_id
                        and item.order_line_id == data.order_line_id
                    ),
                    ZERO_QUANTITY,
                )
            )
            remaining = _quantity(available - consumed)
            receipt_total, _, receipt_remaining = receipt_material_quantities(
                material_receipt, data.material_id, bucket
            )
            quantity = _quantity(data.quantity)
            if remaining <= ZERO_QUANTITY:
                raise BusinessRuleError("该验收明细已无可入库数量")
            if quantity > remaining:
                raise BusinessRuleError(f"入库数量 {quantity} 超过剩余可入库数量 {remaining}")
            if receipt_remaining <= ZERO_QUANTITY:
                raise BusinessRuleError(
                    f"入库单 {material_receipt.code} 该材料明细已无可关联数量"
                )
            if quantity > receipt_remaining:
                raise BusinessRuleError(
                    f"入库数量 {quantity} 超过入库单 {material_receipt.code} 该材料明细"
                    f"剩余可关联数量 {receipt_remaining}（明细数量 {receipt_total}）"
                )
            record = find_acceptance(source, data.acceptance_id)
            entry = LinkRecord(
                id=uuid4().hex,
                project_id=project_id,
                order_id=order.id,
                order_code=order.code,
                procurement_receipt_id=source.id,
                batch_no=source.batch_no,
                acceptance_id=record.id,
                accepted_on=record.accepted_on.isoformat(),
                acceptance_result=record.result,
                order_line_id=order_line.id,
                order_line_no=order_line.line_no,
                order_line_name=order_line.name,
                unit=order_line.unit,
                material_receipt_id=material_receipt.id,
                material_id=material.id,
                material_code=material.code,
                material_name=material.name,
                material_unit=unit_name,
                quantity=quantity,
                note=data.note,
                created_at=datetime.now(UTC),
            )
            bucket.append(entry)
        return entry.model_copy(deep=True)

    def _ensure_unit(self, order_unit: str, material: Material) -> str:
        """校验单位一致并返回物料计量单位名称。

        系统没有单位换算能力，因此只接受采购单位文本与物料计量单位名称完全一致的映射。
        物料档案只保存 ``unit_id``，需查计量单位档案取得名称。
        """
        try:
            unit = self._materials.get_unit(material.project_id, material.unit_id)
        except NotFoundError:
            raise BusinessRuleError("物料计量单位不存在，无法校验单位一致性") from None
        if unit.name != order_unit:
            raise BusinessRuleError(
                f"单位不一致：采购单位 {order_unit}，物料单位 {unit.name}，系统不支持单位换算"
            )
        return unit.name

    def list_all(self, project_id: str) -> list[LinkRecord]:
        with self._lock:
            return [item.model_copy(deep=True) for item in self._bucket(project_id)]

    def list_by_material_receipt(self, project_id: str, receipt_id: str) -> list[LinkRecord]:
        return [
            item for item in self.list_all(project_id) if item.material_receipt_id == receipt_id
        ]

    def list_by_acceptance(self, project_id: str, acceptance_id: str) -> list[LinkRecord]:
        return [item for item in self.list_all(project_id) if item.acceptance_id == acceptance_id]

    def list_by_order(self, project_id: str, order_id: str) -> list[LinkRecord]:
        return [item for item in self.list_all(project_id) if item.order_id == order_id]


# ---------------------------------------------------------------------------
# 只读汇总服务
# ---------------------------------------------------------------------------


class ProcurementMaterialLinkService:
    """双向只读查询。所有方法都不写入任何数据，返回深拷贝。"""

    def __init__(
        self,
        *,
        links: LinkRepository,
        procurement: ProcurementRepository,
        materials: MaterialsRepository,
    ) -> None:
        self._links = links
        self._procurement = procurement
        self._materials = materials

    # ---- 采购侧 ----
    def procurement_summaries(self, project_id: str, order_id: str) -> list[ProcurementLinkSummary]:
        order = self._procurement.get_order(project_id, order_id)
        receipts = self._procurement.list_receipts(project_id, order_id=order_id)
        records = _active_links(self._links.list_by_order(project_id, order_id))
        return [self._summary(project_id, order, receipt, records) for receipt in receipts]

    def _summary(
        self,
        project_id: str,
        order: PurchaseOrder,
        receipt: ProcurementReceipt,
        records: list[LinkRecord],
    ) -> ProcurementLinkSummary:
        summaries: list[AcceptanceSummary] = []
        receipt_ids: list[str] = []
        views: list[LinkView] = []
        for record in receipt.acceptances:
            lines: list[LinkView] = []
            for item in record.lines:
                lines.extend(
                    self._views(
                        receipt, record, item["order_line_id"], records, project_id=project_id
                    )
                )
            for view in lines:
                views.append(view)
                if view.material_receipt_id not in receipt_ids:
                    receipt_ids.append(view.material_receipt_id)
            summaries.append(
                AcceptanceSummary(
                    acceptance_id=record.id,
                    accepted_on=record.accepted_on.isoformat(),
                    result=record.result,
                    lines=lines,
                )
            )
        briefs = [self._brief(project_id, receipt_id, views) for receipt_id in receipt_ids]
        return ProcurementLinkSummary(
            procurement_receipt_id=receipt.id,
            order_id=order.id,
            order_code=order.code,
            batch_no=receipt.batch_no,
            receipt_status=receipt.status,
            received_on=receipt.received_on.isoformat(),
            acceptances=summaries,
            material_receipts=briefs,
        )

    def _views(
        self,
        receipt: ProcurementReceipt,
        record: AcceptanceRecord,
        order_line_id: str,
        records: list[LinkRecord],
        *,
        project_id: str,
    ) -> list[LinkView]:
        """每条关联生成一个视图：一张验收记录可对应多张材料入库单。"""
        matching = [
            item
            for item in records
            if item.acceptance_id == record.id and item.order_line_id == order_line_id
        ]
        accepted, returned, available = acceptance_quantities(receipt, record.id, order_line_id)
        consumed = _quantity(sum((item.quantity for item in matching), ZERO_QUANTITY))
        views: list[LinkView] = []
        for item in matching:
            receipt_status, receipt_reversed, receipt_total, receipt_remaining = (
                self._receipt_line_state(project_id, item, records)
            )
            views.append(
                LinkView(
                    link_id=item.id,
                    acceptance_id=record.id,
                    accepted_on=record.accepted_on.isoformat(),
                    acceptance_result=record.result,
                    order_id=item.order_id,
                    order_code=item.order_code,
                    order_line_id=order_line_id,
                    order_line_no=item.order_line_no,
                    order_line_name=item.order_line_name,
                    unit=item.unit,
                    procurement_receipt_id=receipt.id,
                    batch_no=receipt.batch_no,
                    material_receipt_id=item.material_receipt_id,
                    material_id=item.material_id,
                    material_code=item.material_code,
                    material_name=item.material_name,
                    quantity=item.quantity,
                    accepted_quantity=accepted,
                    returned_quantity=returned,
                    available_quantity=available,
                    consumed_quantity=consumed,
                    remaining_quantity=_quantity(available - consumed),
                    material_receipt_status=receipt_status,
                    material_receipt_reversed=receipt_reversed,
                    material_receipt_quantity=receipt_total,
                    material_receipt_consumed_quantity=_quantity(receipt_total - receipt_remaining),
                    material_receipt_remaining_quantity=receipt_remaining,
                )
            )
        return views

    def _receipt_line_state(
        self, project_id: str, item: LinkRecord, records: list[LinkRecord]
    ) -> tuple[str, bool, Decimal, Decimal]:
        """返回关联所在入库单的 (状态, 是否冲销, 该材料明细数量, 剩余可关联数量)。

        入库单不可用时全部返回 0，如实标记为不可用，不猜测数量。
        """
        try:
            material_receipt = self._materials.get_receipt(project_id, item.material_receipt_id)
            if material_receipt.project_id != project_id:
                return "", False, ZERO_QUANTITY, ZERO_QUANTITY
            total, _, remaining = receipt_material_quantities(
                material_receipt, item.material_id, records
            )
        except (NotFoundError, BusinessRuleError):
            return "", False, ZERO_QUANTITY, ZERO_QUANTITY
        return (
            material_receipt.status,
            material_receipt.reversal_id is not None,
            total,
            remaining,
        )

    def _brief(
        self, project_id: str, receipt_id: str, views: list[LinkView]
    ) -> MaterialReceiptBrief:
        links = [
            view.model_copy(deep=True) for view in views if view.material_receipt_id == receipt_id
        ]
        try:
            receipt: MaterialReceipt = self._materials.get_receipt(project_id, receipt_id)
        except NotFoundError:
            return MaterialReceiptBrief(
                receipt_id=receipt_id,
                links=links,
                available=False,
                error_code="not_found",
                message="材料入库单不存在或已被删除",
            )
        if receipt.project_id != project_id:
            return MaterialReceiptBrief(
                receipt_id=receipt_id,
                links=links,
                available=False,
                error_code="project_mismatch",
                message="材料入库单不属于当前项目",
            )
        return MaterialReceiptBrief(
            receipt_id=receipt.id,
            code=receipt.code,
            warehouse_id=receipt.warehouse_id,
            warehouse_name=receipt.warehouse_name,
            date=receipt.date.isoformat(),
            status=receipt.status,
            reversed=receipt.reversal_id is not None,
            reversal_code=receipt.reversal_code,
            lines=[
                {
                    "line_no": str(line.line_no),
                    "material_id": line.material_id,
                    "material_code": line.material_code,
                    "material_name": line.material_name,
                    "quantity": str(line.quantity),
                    "unit_code": line.unit_code,
                }
                for line in receipt.lines
            ],
            links=links,
        )

    # ---- 材料侧 ----
    def material_source(self, project_id: str, receipt_id: str) -> MaterialProcurementSource:
        receipt = self._materials.get_receipt(project_id, receipt_id)
        records = _active_links(self._links.list_by_material_receipt(project_id, receipt.id))
        if not records:
            return MaterialProcurementSource(material_receipt_id=receipt.id)
        first = records[0]
        if first.project_id != project_id:
            raise BusinessRuleError("关联数据不属于当前项目")
        try:
            order = self._procurement.get_order(project_id, first.order_id)
            receipts = self._procurement.list_receipts(project_id, order_id=first.order_id)
        except NotFoundError:
            return MaterialProcurementSource(
                material_receipt_id=receipt.id,
                is_procurement=True,
                lookup_available=False,
                message="采购订单不可用：来源数据不存在",
                order_id=first.order_id,
                order_code=first.order_code,
            )
        source = next((item for item in receipts if item.id == first.procurement_receipt_id), None)
        if source is None or source.project_id != project_id:
            return MaterialProcurementSource(
                material_receipt_id=receipt.id,
                is_procurement=True,
                lookup_available=False,
                message="到货批次不可用：来源数据不存在",
                order_id=order.id,
                order_code=order.code,
                supplier_name=order.supplier_name,
            )
        acceptances = self._source_acceptances(project_id, source, records)
        lines = [
            {
                "line_no": str(line.line_no),
                "order_line_id": line.id,
                "name": line.name,
                "specification": line.specification,
                "unit": line.unit,
                "quantity": str(line.quantity),
                "unit_price": str(line.unit_price),
                "accepted_quantity": str(line.accepted_quantity),
                "rejected_quantity": str(line.rejected_quantity),
            }
            for line in order.lines
        ]
        return MaterialProcurementSource(
            material_receipt_id=receipt.id,
            is_procurement=True,
            order_id=order.id,
            order_code=order.code,
            supplier_name=order.supplier_name,
            procurement_receipt_id=source.id,
            batch_no=source.batch_no,
            received_on=source.received_on.isoformat(),
            lines=lines,
            acceptances=acceptances,
        )

    def _source_acceptances(
        self, project_id: str, source: ProcurementReceipt, records: list[LinkRecord]
    ) -> list[AcceptanceSummary]:
        summaries: list[AcceptanceSummary] = []
        for record in source.acceptances:
            lines: list[LinkView] = []
            for item in record.lines:
                lines.extend(
                    self._views(
                        source, record, item["order_line_id"], records, project_id=project_id
                    )
                )
            summaries.append(
                AcceptanceSummary(
                    acceptance_id=record.id,
                    accepted_on=record.accepted_on.isoformat(),
                    result=record.result,
                    lines=lines,
                )
            )
        return summaries
