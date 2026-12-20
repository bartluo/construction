"""库存出库来源分配（P1-INTEGRATION-017）。

本模块补齐「库存出库流水 → 库存入库流水 → 材料入库单」这一段关系。

材料入库单的入库流水（``document_type="receipt"``）与领料出库流水
（``document_type="issue"`` / ``requisition``）之间在库存模型中没有字段关联：流水只
携带自身单据，领料单不登记来源入库单。因此「这条出库消耗的是哪一批入库材料」只能由
调用方**显式提交** ``outbound_movement_id`` + ``inbound_movement_id`` 建立分配记录，
不存在按材料名称/规格/供应商/数量/时间的推断路径。

有效数量口径（全部按显式流水状态判定，不猜测）：
    出库有效数量 = 出库流水 ``quantity``；只有 ``issue`` / ``requisition`` 出库可分配
    入库有效可分配量 = 入库流水 ``quantity``；只有 ``document_type="receipt"`` 且对应
    材料入库单未冲销（``reversal_id is None``）的入库流水可分配

不可分配流水（返回明确原因，不做假设）：
    冲销流水 ``receipt_reverse``、调拨流水 ``transfer``、盘点流水 ``stocktake``、
    退料入库 ``return``，以及任何其它非 ``receipt`` 入库流水

并发：所有校验与写入在仓储自身 ``RLock`` 内完成，累计量只在该锁内读取与累加，
两个并发请求不会同时读到同一剩余量后各自写入导致超额。

本模块不写库存流水、不写入库单/出库单、不写施工日志，也不做任何数量修正。
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from threading import RLock
from typing import Literal, Protocol
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError
from app.modules.materials import QUANTITY_UNIT, ZERO_QUANTITY, MaterialsRepository, Receipt
from app.modules.materials import Movement as StockMovement
from app.modules.procurement_material_link import ProcurementMaterialLinkService
from app.modules.projects import ProjectRepository
from app.modules.site_log import SiteLogRepository
from app.modules.site_material_trace import UsageLinkRepository
from app.modules.wbs import TaskRepository

AllocationStatus = Literal["active", "source_invalid"]

OUTBOUND_ALLOCATABLE_TYPES = ("issue", "requisition")
INBOUND_ALLOCATABLE_TYPE = "receipt"

REASON_OUTBOUND_MISSING = "出库流水不存在或不属于当前项目"
REASON_INBOUND_MISSING = "入库流水不存在或不属于当前项目"
REASON_OUTBOUND_DIRECTION = "来源分配的出库流水方向必须为出库"
REASON_INBOUND_DIRECTION = "来源分配的入库流水方向必须为入库"
REASON_OUTBOUND_TYPE = "该出库流水类型不能作为库存领用来源"
REASON_INBOUND_TYPE = "该入库流水不是材料入库单流水，不能作为可分配来源"
REASON_INBOUND_REVERSED = "来源材料入库单已冲销，入库流水不再可分配"
REASON_INBOUND_RECEIPT_MISSING = "入库流水无法定位到材料入库单"
REASON_MATERIAL_MISMATCH = "出库流水与入库流水的物料不一致"
REASON_QUANTITY_NON_POSITIVE = "分配数量必须大于零"
REASON_OUTBOUND_EXCEEDED = "累计分配数量超过出库流水的有效出库数量"
REASON_INBOUND_EXCEEDED = "累计分配数量超过入库流水的有效可分配数量"
REASON_DUPLICATE = "该出库流水已分配给此入库流水，不允许重复分配"
REASON_SOURCE_INVALID = "来源入库流水已失效（冲销、调拨、盘点或退料），分配不可追溯"
REASON_ALLOCATION_INACTIVE = "来源分配记录状态不是 active，已标记失效"


def _quantize(value: Decimal) -> Decimal:
    return value.quantize(QUANTITY_UNIT, rounding=ROUND_HALF_UP)


class AllocationInput(BaseModel):
    """出库来源分配登记入参。只接受显式流水 ID 与数量。"""

    model_config = ConfigDict(extra="forbid")

    outbound_movement_id: str = Field(min_length=1, max_length=64)
    inbound_movement_id: str = Field(min_length=1, max_length=64)
    allocated_quantity: Decimal = Field(gt=ZERO_QUANTITY)
    note: str = Field(default="", max_length=500)


class AllocationRecord(BaseModel):
    """一条出库来源分配记录。"""

    id: str
    project_id: str
    outbound_movement_id: str
    outbound_document_type: str
    outbound_document_id: str
    outbound_document_code: str
    inbound_movement_id: str
    inbound_document_code: str
    receipt_id: str
    material_id: str
    material_code: str
    material_name: str
    warehouse_id: str
    warehouse_name: str
    allocated_quantity: Decimal
    status: AllocationStatus = "active"
    note: str = ""
    created_at: datetime


class AllocationRepository(Protocol):
    def create(self, project_id: str, data: AllocationInput) -> AllocationRecord: ...
    def list_all(self, project_id: str) -> list[AllocationRecord]: ...
    def list_by_outbound(self, project_id: str, movement_id: str) -> list[AllocationRecord]: ...
    def list_by_inbound(self, project_id: str, movement_id: str) -> list[AllocationRecord]: ...
    def list_by_receipt(self, project_id: str, receipt_id: str) -> list[AllocationRecord]: ...


class InMemoryInventorySourceAllocationRepository:
    """进程内出库来源分配仓储。

    跨仓储读取（材料仓储）在释放本仓储锁之后完成：先取流水/入库单深拷贝快照，再回到
    本仓储锁内做方向、类型、物料与累计量校验并写入，避免跨仓储锁嵌套。
    """

    def __init__(self, *, materials: MaterialsRepository) -> None:
        self._materials = materials
        self._records: dict[str, list[AllocationRecord]] = {}
        self._lock = RLock()

    def _bucket(self, project_id: str) -> list[AllocationRecord]:
        return self._records.setdefault(project_id, [])

    def create(self, project_id: str, data: AllocationInput) -> AllocationRecord:
        outbound = self._locate(project_id, data.outbound_movement_id, REASON_OUTBOUND_MISSING)
        inbound = self._locate(project_id, data.inbound_movement_id, REASON_INBOUND_MISSING)
        quantity = _quantize(data.allocated_quantity)
        if quantity <= ZERO_QUANTITY:
            raise BusinessRuleError(REASON_QUANTITY_NON_POSITIVE)

        with self._lock:
            if outbound.direction != "out":
                raise BusinessRuleError(REASON_OUTBOUND_DIRECTION)
            if inbound.direction != "in":
                raise BusinessRuleError(REASON_INBOUND_DIRECTION)
            if outbound.document_type not in OUTBOUND_ALLOCATABLE_TYPES:
                raise BusinessRuleError(REASON_OUTBOUND_TYPE)
            if inbound.document_type != INBOUND_ALLOCATABLE_TYPE:
                raise BusinessRuleError(REASON_INBOUND_TYPE)
            if inbound.material_id != outbound.material_id:
                raise BusinessRuleError(REASON_MATERIAL_MISMATCH)
            try:
                receipt = self._materials.get_receipt(project_id, inbound.document_id)
            except NotFoundError as exc:
                raise BusinessRuleError(REASON_INBOUND_RECEIPT_MISSING) from exc
            if receipt.reversal_id is not None:
                raise BusinessRuleError(REASON_INBOUND_REVERSED)

            bucket = self._bucket(project_id)
            if any(
                item.outbound_movement_id == outbound.id and item.inbound_movement_id == inbound.id
                for item in bucket
            ):
                raise ConflictError(REASON_DUPLICATE)

            out_allocated = sum(
                (
                    item.allocated_quantity
                    for item in bucket
                    if item.outbound_movement_id == outbound.id
                ),
                ZERO_QUANTITY,
            )
            in_allocated = sum(
                (
                    item.allocated_quantity
                    for item in bucket
                    if item.inbound_movement_id == inbound.id
                ),
                ZERO_QUANTITY,
            )
            if out_allocated + quantity > outbound.quantity:
                raise BusinessRuleError(
                    f"{REASON_OUTBOUND_EXCEEDED}：有效出库 {outbound.quantity}"
                    f"，已分配 {out_allocated}"
                )
            if in_allocated + quantity > inbound.quantity:
                raise BusinessRuleError(
                    f"{REASON_INBOUND_EXCEEDED}：有效可分配 {inbound.quantity}"
                    f"，已分配 {in_allocated}"
                )

            record = AllocationRecord(
                id=uuid4().hex,
                project_id=project_id,
                outbound_movement_id=outbound.id,
                outbound_document_type=outbound.document_type,
                outbound_document_id=outbound.document_id,
                outbound_document_code=outbound.document_code,
                inbound_movement_id=inbound.id,
                inbound_document_code=inbound.document_code,
                receipt_id=receipt.id,
                material_id=outbound.material_id,
                material_code=outbound.material_code,
                material_name=outbound.material_name,
                warehouse_id=inbound.warehouse_id,
                warehouse_name=inbound.warehouse_name,
                allocated_quantity=quantity,
                note=data.note,
                created_at=datetime.now(UTC),
            )
            bucket.append(record)
            return record.model_copy(deep=True)

    def _locate(self, project_id: str, movement_id: str, message: str) -> StockMovement:
        for movement in self._materials.list_movements(project_id):
            if movement.id == movement_id:
                return movement
        raise NotFoundError(message)

    def list_all(self, project_id: str) -> list[AllocationRecord]:
        with self._lock:
            return [item.model_copy(deep=True) for item in self._bucket(project_id)]

    def list_by_outbound(self, project_id: str, movement_id: str) -> list[AllocationRecord]:
        with self._lock:
            return [
                item.model_copy(deep=True)
                for item in self._bucket(project_id)
                if item.outbound_movement_id == movement_id
            ]

    def list_by_inbound(self, project_id: str, movement_id: str) -> list[AllocationRecord]:
        with self._lock:
            return [
                item.model_copy(deep=True)
                for item in self._bucket(project_id)
                if item.inbound_movement_id == movement_id
            ]

    def list_by_receipt(self, project_id: str, receipt_id: str) -> list[AllocationRecord]:
        with self._lock:
            return [
                item.model_copy(deep=True)
                for item in self._bucket(project_id)
                if item.receipt_id == receipt_id
            ]


# ---------------------------------------------------------------------------
# 只读视图与查询服务
# ---------------------------------------------------------------------------


class MovementBrief(BaseModel):
    """库存流水只读视图。"""

    movement_id: str
    material_id: str
    material_code: str = ""
    material_name: str = ""
    warehouse_id: str
    warehouse_code: str = ""
    warehouse_name: str = ""
    direction: str
    quantity: Decimal
    date: str
    document_type: str
    document_id: str
    document_code: str


class ReceiptBrief(BaseModel):
    """材料入库单只读视图。"""

    receipt_id: str
    code: str = ""
    warehouse_id: str = ""
    warehouse_name: str = ""
    date: str = ""
    supplier: str = ""
    status: str = ""
    reversed: bool = False
    reversal_code: str | None = None
    quantity: Decimal = ZERO_QUANTITY


class ProcurementSourceBrief(BaseModel):
    """采购段只读视图，复用 P1-INTEGRATION-015 采购来源查询。"""

    available: bool = False
    order_id: str = ""
    order_code: str = ""
    supplier_name: str = ""
    procurement_receipt_id: str = ""
    batch_no: int = 0
    received_on: str = ""
    acceptances: list[dict[str, object]] = Field(default_factory=list)
    message: str = ""


class AllocationView(BaseModel):
    """单条分配的只读视图。``traceable`` 仅由显式分配与来源流水状态决定。"""

    id: str
    outbound_movement_id: str
    inbound_movement_id: str
    receipt_id: str
    material_id: str
    material_code: str = ""
    material_name: str = ""
    warehouse_id: str = ""
    warehouse_name: str = ""
    allocated_quantity: Decimal
    status: str
    note: str = ""
    created_at: str = ""
    inbound_movement: MovementBrief | None = None
    receipt: ReceiptBrief | None = None
    procurement: ProcurementSourceBrief = Field(default_factory=ProcurementSourceBrief)
    traceable: bool = False
    untraceable_reason: str = ""


class AllocationTotals(BaseModel):
    """出库/入库流水的累计与剩余数量。

    `allocated_quantity` 为已登记分配总量（含失效来源）；有效与失效来源分别展示，
    不能把登记总量当作有效来源数量。
    """

    total_quantity: Decimal = ZERO_QUANTITY
    allocated_quantity: Decimal = ZERO_QUANTITY
    valid_allocated_quantity: Decimal = ZERO_QUANTITY
    invalid_allocated_quantity: Decimal = ZERO_QUANTITY
    remaining_quantity: Decimal = ZERO_QUANTITY
    allocation_count: int = 0
    status: Literal["unallocated", "partial", "full"] = "unallocated"


class InboundCandidate(BaseModel):
    """可作为出库来源的入库流水候选。只列出同物料、同项目、未冲销的入库流水。"""

    movement_id: str
    document_code: str
    material_id: str
    material_code: str = ""
    material_name: str = ""
    warehouse_id: str
    warehouse_name: str = ""
    date: str
    quantity: Decimal
    allocated_quantity: Decimal = ZERO_QUANTITY
    remaining_quantity: Decimal = ZERO_QUANTITY
    receipt_id: str
    receipt_code: str = ""
    receipt_status: str = ""
    status: Literal["allocatable", "invalid"] = "allocatable"
    invalid_reason: str = ""


class OutboundSources(BaseModel):
    """按出库流水查询其入库来源分配。"""

    outbound_movement: MovementBrief
    totals: AllocationTotals
    allocations: list[AllocationView] = Field(default_factory=list)
    candidates: list[InboundCandidate] = Field(default_factory=list)


class InboundDestinationRow(BaseModel):
    """入库流水的出库去向行。"""

    allocation_id: str
    outbound_movement_id: str
    outbound_document_type: str
    outbound_document_code: str
    material_id: str
    material_code: str = ""
    material_name: str = ""
    allocated_quantity: Decimal = ZERO_QUANTITY
    status: str = "active"
    traceable: bool = False
    untraceable_reason: str = ""


class InboundDestinations(BaseModel):
    """按入库流水查询其出库去向。"""

    inbound_movement: MovementBrief
    receipt: ReceiptBrief | None = None
    procurement: ProcurementSourceBrief = Field(default_factory=ProcurementSourceBrief)
    totals: AllocationTotals
    destinations: list[InboundDestinationRow] = Field(default_factory=list)


class ReceiptAllocationSummary(BaseModel):
    """材料入库单来源分配摘要（供入库单详情反向展示）。"""

    receipt_id: str
    code: str = ""
    reversed: bool = False
    inbound_movements: list[InboundCandidate] = Field(default_factory=list)
    destinations: list[InboundDestinationRow] = Field(default_factory=list)
    allocated_quantity: Decimal = ZERO_QUANTITY
    valid_allocated_quantity: Decimal = ZERO_QUANTITY
    invalid_allocated_quantity: Decimal = ZERO_QUANTITY


class ProjectAllocationSummary(BaseModel):
    """项目级可追溯/不可追溯统计。只统计显式分配记录，不推断。"""

    outbound_movement_count: int = 0
    allocatable_outbound_count: int = 0
    fully_allocated_outbound_count: int = 0
    partially_allocated_outbound_count: int = 0
    unallocated_outbound_count: int = 0
    allocation_count: int = 0
    traceable_allocation_count: int = 0
    invalid_allocation_count: int = 0
    invalid_inbound_movement_count: int = 0
    valid_allocated_quantity: Decimal = ZERO_QUANTITY
    invalid_allocated_quantity: Decimal = ZERO_QUANTITY
    uncovered_outbound_quantity: Decimal = ZERO_QUANTITY


class WbsMaterialSourceRow(BaseModel):
    """WBS 任务的材料来源分配汇总行。`allocated_quantity` 只累计有效来源。"""

    material_id: str
    material_code: str = ""
    material_name: str = ""
    allocated_quantity: Decimal = ZERO_QUANTITY
    invalid_allocated_quantity: Decimal = ZERO_QUANTITY
    receipt_ids: list[str] = Field(default_factory=list)
    order_ids: list[str] = Field(default_factory=list)
    allocation_count: int = 0


class WbsAllocationSummary(BaseModel):
    """按 WBS 任务查询材料来源分配汇总。

    WBS 段依赖「施工日志使用记录 ↔ 出库流水」显式关联与「出库流水 ↔ 入库流水」显式分配，
    两段都由调用方登记；这里只按显式关系聚合，不做任何推断。
    """

    wbs_task_id: str
    wbs_task_code: str = ""
    wbs_task_name: str = ""
    rows: list[WbsMaterialSourceRow] = Field(default_factory=list)
    total_allocated: Decimal = ZERO_QUANTITY
    total_invalid_allocated: Decimal = ZERO_QUANTITY
    invalid_allocation_count: int = 0
    unallocated_outbound_count: int = 0


def _movement_brief(movement: StockMovement) -> MovementBrief:
    return MovementBrief(
        movement_id=movement.id,
        material_id=movement.material_id,
        material_code=movement.material_code,
        material_name=movement.material_name,
        warehouse_id=movement.warehouse_id,
        warehouse_code=movement.warehouse_code,
        warehouse_name=movement.warehouse_name,
        direction=movement.direction,
        quantity=movement.quantity,
        date=movement.date.isoformat(),
        document_type=movement.document_type,
        document_id=movement.document_id,
        document_code=movement.document_code,
    )


def _receipt_brief(receipt: Receipt, material_id: str) -> ReceiptBrief:
    quantity = sum(
        (line.quantity for line in receipt.lines if line.material_id == material_id),
        ZERO_QUANTITY,
    )
    return ReceiptBrief(
        receipt_id=receipt.id,
        code=receipt.code,
        warehouse_id=receipt.warehouse_id,
        warehouse_name=receipt.warehouse_name,
        date=receipt.date.isoformat(),
        supplier=receipt.supplier,
        status=receipt.status,
        reversed=receipt.reversal_id is not None,
        reversal_code=receipt.reversal_code,
        quantity=_quantize(quantity),
    )


def _totals(
    total: Decimal,
    valid: Decimal,
    invalid: Decimal,
    count: int,
) -> AllocationTotals:
    """登记总量 = 有效 + 失效；剩余量按有效来源计算，超额时如实为负。"""
    if valid + invalid <= ZERO_QUANTITY:
        status: Literal["unallocated", "partial", "full"] = "unallocated"
    elif valid >= total and invalid <= ZERO_QUANTITY:
        status = "full"
    else:
        status = "partial"
    return AllocationTotals(
        total_quantity=_quantize(total),
        allocated_quantity=_quantize(valid + invalid),
        valid_allocated_quantity=_quantize(valid),
        invalid_allocated_quantity=_quantize(invalid),
        remaining_quantity=_quantize(total - valid),
        allocation_count=count,
        status=status,
    )


class InventorySourceAllocationService:
    """出库来源分配只读查询服务。不写库存、不写入库单/出库单、不写施工日志。"""

    def __init__(
        self,
        *,
        allocations: AllocationRepository,
        projects: ProjectRepository,
        materials: MaterialsRepository,
        procurement_links: ProcurementMaterialLinkService,
        usage_links: UsageLinkRepository,
        site_logs: SiteLogRepository,
        wbs: TaskRepository,
    ) -> None:
        self._allocations = allocations
        self._projects = projects
        self._materials = materials
        self._procurement_links = procurement_links
        self._usage_links = usage_links
        self._site_logs = site_logs
        self._wbs = wbs

    # -- 内部 ---------------------------------------------------------------

    def _movement(self, project_id: str, movement_id: str) -> StockMovement:
        for movement in self._materials.list_movements(project_id):
            if movement.id == movement_id:
                return movement
        raise NotFoundError("库存流水不存在")

    def _procurement(self, project_id: str, receipt_id: str) -> ProcurementSourceBrief:
        source = self._procurement_links.material_source(project_id, receipt_id)
        if not source.is_procurement:
            return ProcurementSourceBrief(message=source.message or "该入库单未登记采购来源关联")
        return ProcurementSourceBrief(
            available=True,
            order_id=source.order_id,
            order_code=source.order_code,
            supplier_name=source.supplier_name,
            procurement_receipt_id=source.procurement_receipt_id,
            batch_no=source.batch_no,
            received_on=source.received_on,
            acceptances=[item.model_dump(mode="json") for item in source.acceptances],
        )

    def _view(
        self,
        project_id: str,
        record: AllocationRecord,
        inbound: StockMovement | None,
    ) -> AllocationView:
        view = AllocationView(
            id=record.id,
            outbound_movement_id=record.outbound_movement_id,
            inbound_movement_id=record.inbound_movement_id,
            receipt_id=record.receipt_id,
            material_id=record.material_id,
            material_code=record.material_code,
            material_name=record.material_name,
            warehouse_id=record.warehouse_id,
            warehouse_name=record.warehouse_name,
            allocated_quantity=record.allocated_quantity,
            status=record.status,
            note=record.note,
            created_at=record.created_at.isoformat(),
        )
        if record.status != "active":
            view.status = "source_invalid"
            view.untraceable_reason = REASON_ALLOCATION_INACTIVE
            return view
        if inbound is None:
            view.status = "source_invalid"
            view.untraceable_reason = REASON_INBOUND_MISSING
            return view
        view.inbound_movement = _movement_brief(inbound)
        if inbound.document_type != INBOUND_ALLOCATABLE_TYPE or inbound.direction != "in":
            view.status = "source_invalid"
            view.untraceable_reason = REASON_SOURCE_INVALID
            return view
        try:
            receipt = self._materials.get_receipt(project_id, inbound.document_id)
        except NotFoundError:
            view.status = "source_invalid"
            view.untraceable_reason = REASON_INBOUND_RECEIPT_MISSING
            return view
        view.receipt = _receipt_brief(receipt, inbound.material_id)
        view.procurement = self._procurement(project_id, receipt.id)
        if view.receipt.reversed:
            view.status = "source_invalid"
            view.untraceable_reason = REASON_INBOUND_REVERSED
            return view
        view.traceable = True
        return view

    def _candidates(
        self,
        project_id: str,
        outbound: StockMovement,
        movements: list[StockMovement],
        allocations: list[AllocationRecord],
    ) -> list[InboundCandidate]:
        candidates: list[InboundCandidate] = []
        for movement in movements:
            if movement.direction != "in" or movement.material_id != outbound.material_id:
                continue
            allocated = sum(
                (
                    item.allocated_quantity
                    for item in allocations
                    if item.inbound_movement_id == movement.id
                ),
                ZERO_QUANTITY,
            )
            candidate = InboundCandidate(
                movement_id=movement.id,
                document_code=movement.document_code,
                material_id=movement.material_id,
                material_code=movement.material_code,
                material_name=movement.material_name,
                warehouse_id=movement.warehouse_id,
                warehouse_name=movement.warehouse_name,
                date=movement.date.isoformat(),
                quantity=movement.quantity,
                allocated_quantity=_quantize(allocated),
                remaining_quantity=_quantize(movement.quantity - allocated),
                receipt_id=movement.document_id,
            )
            if movement.document_type != INBOUND_ALLOCATABLE_TYPE:
                candidate.status = "invalid"
                candidate.invalid_reason = REASON_SOURCE_INVALID
            else:
                try:
                    receipt = self._materials.get_receipt(project_id, movement.document_id)
                except NotFoundError:
                    candidate.status = "invalid"
                    candidate.invalid_reason = REASON_INBOUND_RECEIPT_MISSING
                else:
                    candidate.receipt_code = receipt.code
                    candidate.receipt_status = receipt.status
                    if receipt.reversal_id is not None:
                        candidate.status = "invalid"
                        candidate.invalid_reason = REASON_INBOUND_REVERSED
            candidates.append(candidate)
        return candidates

    # -- 公共入口 -----------------------------------------------------------

    def outbound_sources(self, project_id: str, movement_id: str) -> OutboundSources:
        self._projects.get(project_id)
        outbound = self._movement(project_id, movement_id)
        if outbound.direction != "out":
            raise BusinessRuleError(REASON_OUTBOUND_DIRECTION)
        movements = self._materials.list_movements(project_id)
        by_id = {item.id: item for item in movements}
        allocations = self._allocations.list_by_outbound(project_id, outbound.id)
        views = [
            self._view(project_id, item, by_id.get(item.inbound_movement_id))
            for item in allocations
        ]
        valid = sum((item.allocated_quantity for item in views if item.traceable), ZERO_QUANTITY)
        invalid = sum(
            (item.allocated_quantity for item in views if not item.traceable), ZERO_QUANTITY
        )
        return OutboundSources(
            outbound_movement=_movement_brief(outbound),
            totals=_totals(outbound.quantity, valid, invalid, len(allocations)),
            allocations=views,
            candidates=self._candidates(project_id, outbound, movements, allocations),
        )

    def inbound_destinations(self, project_id: str, movement_id: str) -> InboundDestinations:
        self._projects.get(project_id)
        inbound = self._movement(project_id, movement_id)
        if inbound.direction != "in":
            raise BusinessRuleError(REASON_INBOUND_DIRECTION)
        receipt: ReceiptBrief | None = None
        procurement = ProcurementSourceBrief()
        if inbound.document_type == INBOUND_ALLOCATABLE_TYPE:
            try:
                receipt = _receipt_brief(
                    self._materials.get_receipt(project_id, inbound.document_id),
                    inbound.material_id,
                )
            except NotFoundError:
                receipt = None
            if receipt is not None:
                procurement = self._procurement(project_id, receipt.receipt_id)
        records = self._allocations.list_by_inbound(project_id, inbound.id)
        rows = [
            InboundDestinationRow(
                allocation_id=item.id,
                outbound_movement_id=item.outbound_movement_id,
                outbound_document_type=item.outbound_document_type,
                outbound_document_code=item.outbound_document_code,
                material_id=item.material_id,
                material_code=item.material_code,
                material_name=item.material_name,
                allocated_quantity=item.allocated_quantity,
                status=item.status,
                traceable=item.status == "active" and receipt is not None and not receipt.reversed,
                untraceable_reason="" if item.status == "active" else REASON_SOURCE_INVALID,
            )
            for item in records
        ]
        valid = sum((item.allocated_quantity for item in rows if item.traceable), ZERO_QUANTITY)
        invalid = sum(
            (item.allocated_quantity for item in rows if not item.traceable), ZERO_QUANTITY
        )
        return InboundDestinations(
            inbound_movement=_movement_brief(inbound),
            receipt=receipt,
            procurement=procurement,
            totals=_totals(inbound.quantity, valid, invalid, len(records)),
            destinations=rows,
        )

    def receipt_summary(self, project_id: str, receipt_id: str) -> ReceiptAllocationSummary:
        self._projects.get(project_id)
        receipt = self._materials.get_receipt(project_id, receipt_id)
        movements = self._materials.list_movements(
            project_id, document_type="receipt", document_id=receipt.id
        )
        all_allocations = self._allocations.list_all(project_id)
        inbound_movements: list[InboundCandidate] = []
        rows: list[InboundDestinationRow] = []
        for movement in movements:
            allocated = sum(
                (
                    item.allocated_quantity
                    for item in all_allocations
                    if item.inbound_movement_id == movement.id
                ),
                ZERO_QUANTITY,
            )
            inbound_movements.append(
                InboundCandidate(
                    movement_id=movement.id,
                    document_code=movement.document_code,
                    material_id=movement.material_id,
                    material_code=movement.material_code,
                    material_name=movement.material_name,
                    warehouse_id=movement.warehouse_id,
                    warehouse_name=movement.warehouse_name,
                    date=movement.date.isoformat(),
                    quantity=movement.quantity,
                    allocated_quantity=_quantize(allocated),
                    remaining_quantity=_quantize(movement.quantity - allocated),
                    receipt_id=receipt.id,
                    receipt_code=receipt.code,
                    receipt_status=receipt.status,
                    status="invalid" if receipt.reversal_id is not None else "allocatable",
                    invalid_reason=(
                        REASON_INBOUND_REVERSED if receipt.reversal_id is not None else ""
                    ),
                )
            )
            for record in self._allocations.list_by_inbound(project_id, movement.id):
                rows.append(
                    InboundDestinationRow(
                        allocation_id=record.id,
                        outbound_movement_id=record.outbound_movement_id,
                        outbound_document_type=record.outbound_document_type,
                        outbound_document_code=record.outbound_document_code,
                        material_id=record.material_id,
                        material_code=record.material_code,
                        material_name=record.material_name,
                        allocated_quantity=record.allocated_quantity,
                        status="source_invalid"
                        if receipt.reversal_id is not None
                        else record.status,
                        traceable=receipt.reversal_id is None and record.status == "active",
                        untraceable_reason=(
                            REASON_INBOUND_REVERSED if receipt.reversal_id is not None else ""
                        ),
                    )
                )
        return ReceiptAllocationSummary(
            receipt_id=receipt.id,
            code=receipt.code,
            reversed=receipt.reversal_id is not None,
            inbound_movements=inbound_movements,
            destinations=rows,
            allocated_quantity=_quantize(
                sum((item.allocated_quantity for item in rows), ZERO_QUANTITY)
            ),
            valid_allocated_quantity=_quantize(
                sum((item.allocated_quantity for item in rows if item.traceable), ZERO_QUANTITY)
            ),
            invalid_allocated_quantity=_quantize(
                sum((item.allocated_quantity for item in rows if not item.traceable), ZERO_QUANTITY)
            ),
        )

    def project_summary(self, project_id: str) -> ProjectAllocationSummary:
        self._projects.get(project_id)
        movements = self._materials.list_movements(project_id)
        records = self._allocations.list_all(project_id)
        by_id = {item.id: item for item in movements}
        outbound = [
            item
            for item in movements
            if item.direction == "out" and item.document_type in OUTBOUND_ALLOCATABLE_TYPES
        ]
        full = partial = unallocated = 0
        uncovered_total = ZERO_QUANTITY
        for movement in outbound:
            views = [
                self._view(project_id, item, by_id.get(item.inbound_movement_id))
                for item in records
                if item.outbound_movement_id == movement.id
            ]
            valid = sum(
                (item.allocated_quantity for item in views if item.traceable), ZERO_QUANTITY
            )
            invalid = sum(
                (item.allocated_quantity for item in views if not item.traceable), ZERO_QUANTITY
            )
            if valid + invalid <= ZERO_QUANTITY:
                unallocated += 1
            elif valid >= movement.quantity and invalid <= ZERO_QUANTITY:
                full += 1
            else:
                partial += 1
            uncovered_total += movement.quantity - valid
        views = [
            self._view(project_id, item, by_id.get(item.inbound_movement_id)) for item in records
        ]
        invalid_inbound = len(
            {
                item.inbound_movement_id
                for item in records
                if (
                    by_id.get(item.inbound_movement_id) is None
                    or by_id[item.inbound_movement_id].document_type != INBOUND_ALLOCATABLE_TYPE
                )
            }
        )
        return ProjectAllocationSummary(
            outbound_movement_count=len(outbound),
            allocatable_outbound_count=len(outbound),
            fully_allocated_outbound_count=full,
            partially_allocated_outbound_count=partial,
            unallocated_outbound_count=unallocated,
            allocation_count=len(records),
            traceable_allocation_count=sum(1 for item in views if item.traceable),
            invalid_allocation_count=sum(1 for item in views if not item.traceable),
            invalid_inbound_movement_count=invalid_inbound,
            valid_allocated_quantity=_quantize(
                sum((item.allocated_quantity for item in views if item.traceable), ZERO_QUANTITY)
            ),
            invalid_allocated_quantity=_quantize(
                sum(
                    (item.allocated_quantity for item in views if not item.traceable),
                    ZERO_QUANTITY,
                )
            ),
            uncovered_outbound_quantity=_quantize(uncovered_total),
        )

    def wbs_summary(self, project_id: str, wbs_task_id: str) -> WbsAllocationSummary:
        self._projects.get(project_id)
        task = self._wbs.get_raw(project_id, wbs_task_id)
        movements = {item.id: item for item in self._materials.list_movements(project_id)}
        all_allocations = self._allocations.list_all(project_id)
        by_outbound: dict[str, list[AllocationRecord]] = {}
        for record in all_allocations:
            by_outbound.setdefault(record.outbound_movement_id, []).append(record)

        # 施工日志使用记录 → 出库流水（显式关联）→ 入库流水（显式分配）
        rows: dict[str, WbsMaterialSourceRow] = {}
        invalid_rows: dict[str, WbsMaterialSourceRow] = {}
        unallocated = 0
        invalid_count = 0
        invalid_total = ZERO_QUANTITY
        seen_outbound: set[str] = set()
        for log in self._site_logs.list_raw_logs(project_id):
            for usage in log.material_records:
                if usage.wbs_task_id != wbs_task_id:
                    continue
                for link in self._usage_links.list_by_usage(project_id, usage.id):
                    if link.movement_id in seen_outbound:
                        continue
                    seen_outbound.add(link.movement_id)
                    records = by_outbound.get(link.movement_id, [])
                    if not records:
                        unallocated += 1
                        continue
                    for record in records:
                        inbound = movements.get(record.inbound_movement_id)
                        view = self._view(project_id, record, inbound)
                        # 失效来源仍单独计数，不进入有效来源汇总
                        if not view.traceable:
                            invalid_count += 1
                            invalid_total += record.allocated_quantity
                            invalid_row = invalid_rows.setdefault(
                                record.material_id,
                                WbsMaterialSourceRow(
                                    material_id=record.material_id,
                                    material_code=record.material_code,
                                    material_name=record.material_name,
                                ),
                            )
                            invalid_row.invalid_allocated_quantity = _quantize(
                                invalid_row.invalid_allocated_quantity + record.allocated_quantity
                            )
                            continue
                        row = rows.setdefault(
                            record.material_id,
                            WbsMaterialSourceRow(
                                material_id=record.material_id,
                                material_code=record.material_code,
                                material_name=record.material_name,
                            ),
                        )
                        row.allocated_quantity = _quantize(
                            row.allocated_quantity + record.allocated_quantity
                        )
                        row.allocation_count += 1
                        if record.receipt_id not in row.receipt_ids:
                            row.receipt_ids.append(record.receipt_id)
                        order_id = view.procurement.order_id if view.procurement.available else ""
                        if order_id and order_id not in row.order_ids:
                            row.order_ids.append(order_id)

        for material_id, invalid_row in invalid_rows.items():
            row = rows.setdefault(
                material_id,
                WbsMaterialSourceRow(
                    material_id=invalid_row.material_id,
                    material_code=invalid_row.material_code,
                    material_name=invalid_row.material_name,
                ),
            )
            row.invalid_allocated_quantity = invalid_row.invalid_allocated_quantity

        result_rows = list(rows.values())
        return WbsAllocationSummary(
            wbs_task_id=task.id,
            wbs_task_code=task.code,
            wbs_task_name=task.name,
            rows=result_rows,
            total_allocated=_quantize(
                sum((item.allocated_quantity for item in result_rows), ZERO_QUANTITY)
            ),
            total_invalid_allocated=_quantize(invalid_total),
            invalid_allocation_count=invalid_count,
            unallocated_outbound_count=unallocated,
        )
