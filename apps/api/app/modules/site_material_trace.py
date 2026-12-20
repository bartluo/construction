"""材料入库与现场物料消耗全链路追溯（P1-INTEGRATION-016）。

本模块只做两类工作：

1. 关联登记（``InMemoryMaterialUsageLinkRepository``）：记录「施工日志物料使用记录 ↔
   库存出库流水」的显式关联。使用记录 ``MaterialUseRecord`` 只有 ``material_id`` /
   ``used_quantity`` / ``unit`` / ``wbs_task_id``，本身不携带出库单或库存流水标识；
   领料单 ``Requisition`` 也不携带 ``site_log_id`` / WBS 关联。因此「现场消耗 → 库存
   出库」这一段必须由调用方显式提交 ``site_log_id`` + ``usage_record_id`` +
   ``movement_id`` 才能成立，不存在按材料名称/规格/编码匹配的路径。
2. 只读追溯（``SiteMaterialTraceService``）：在无锁状态下取各仓储深拷贝快照，按显式
   ID 组装「施工日志 → 物料使用 → 库存流水 → 材料入库单 → 采购订单/到货批次/验收」
   链路，以及 WBS 汇总与项目摘要。查询不写库存、不写施工日志、不自动对账。

数量口径：
    使用数量（``used_quantity``）= 施工日志登记数量，原样展示，不做换算或修正
    出库数量（``issued_quantity``）= 关联库存流水（``direction="out"``）数量之和
    数量差异 = 使用数量 - 出库数量；两者分别展示，不认定相等

可追溯性判定（全部基于显式 ID，不做推断）：
    使用记录没有 ``material_id`` → 不可追溯（无法定位物料）
    使用记录没有任何出库关联 → 不可追溯（无出库凭据）
    出库流水为冲销流水（``document_type="receipt_reverse"``）或冲销引用 → 不可追溯
    出库流水 ``document_type="issue"`` → 可追溯到领料单；领料单没有入库凭据，因此
        入库段与采购段如实标记「不可追溯」
    出库流水 ``document_type="receipt"`` → 直接可追溯到材料入库单；若入库单已冲销则
        标记冲销，并继续尝试采购来源
    入库单 → 采购段复用 ``ProcurementMaterialLinkService.material_source``，仅在该入库单
        存在有效采购关联时继续展示采购订单/到货批次/验收，否则标记不可追溯
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from threading import RLock
from typing import Literal, Protocol
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError
from app.modules.materials import (
    QUANTITY_UNIT,
    ZERO_QUANTITY,
    MaterialsRepository,
    Receipt,
)
from app.modules.materials import (
    Movement as StockMovement,
)
from app.modules.procurement import ProcurementRepository
from app.modules.procurement_material_link import (
    MaterialProcurementSource,
    ProcurementMaterialLinkService,
)
from app.modules.projects import ProjectRepository
from app.modules.site_log import MaterialUseRecord, SiteLogRepository
from app.modules.wbs import TaskRepository

LinkStatus = Literal["active"]

REASON_NO_MATERIAL = "使用记录未登记物料ID，无法定位物料来源"
REASON_NO_LINK = "该使用记录未登记任何库存出库关联，无法证明出库来源"
REASON_REVERSED_MOVEMENT = "关联的库存流水为入库冲销流水，不能作为现场消耗来源"
REASON_ISSUE_NO_INBOUND = "出库流水未登记任何入库来源分配，无法追溯到材料入库单"
REASON_ISSUE_SOURCE_INVALID = "出库流水的入库来源分配已失效（来源入库单冲销或来源流水无效）"
REASON_RECEIPT_REVERSED = "材料入库单已冲销，入库凭据不再有效"
REASON_NO_PROCUREMENT = "该入库单未登记采购来源关联，无法追溯到采购订单"
REASON_MOVEMENT_MISSING = "关联的库存流水不存在或不属于当前项目"
REASON_ISSUE_PARTIAL_INVALID = "出库流水的入库来源分配部分失效，失效数量不计入可核实来源"
REASON_ISSUE_UNCOVERED = "出库流水的有效入库来源分配未覆盖全部出库数量"
REASON_ALLOCATION_INACTIVE = "入库来源分配记录状态不是 active，已标记失效"


def _quantize(value: Decimal) -> Decimal:
    return value.quantize(QUANTITY_UNIT, rounding=ROUND_HALF_UP)


# ---------------------------------------------------------------------------
# 出库来源分配（P1-INTEGRATION-017）：仅以结构化协议引用，避免与分配模块循环导入。
# 真实的分配仓储由 ``app.modules.inventory_source_allocation`` 实现，接口保持一致。
# ---------------------------------------------------------------------------


class AllocationRecordLike(Protocol):
    id: str
    project_id: str
    outbound_movement_id: str
    inbound_movement_id: str
    receipt_id: str
    material_id: str
    material_code: str
    material_name: str
    warehouse_id: str
    warehouse_name: str
    allocated_quantity: Decimal
    status: str
    note: str
    created_at: datetime


class AllocationRepositoryLike(Protocol):
    def list_by_outbound(self, project_id: str, movement_id: str) -> list[AllocationRecordLike]: ...


# ---------------------------------------------------------------------------
# 关联登记
# ---------------------------------------------------------------------------


class UsageLinkInput(BaseModel):
    """现场消耗与库存出库的显式关联登记。"""

    model_config = ConfigDict(extra="forbid")

    site_log_id: str = Field(min_length=1, max_length=64)
    usage_record_id: str = Field(min_length=1, max_length=64)
    movement_id: str = Field(min_length=1, max_length=64)
    note: str = Field(default="", max_length=500)


class UsageLinkRecord(BaseModel):
    id: str
    project_id: str
    site_log_id: str
    log_no: str
    log_date: str
    usage_record_id: str
    material_id: str
    material_code: str
    material_name: str
    movement_id: str
    movement_document_type: str
    movement_document_id: str
    movement_document_code: str
    warehouse_id: str
    warehouse_name: str
    quantity: Decimal
    status: LinkStatus = "active"
    note: str = ""
    created_at: datetime


class UsageLinkRepository(Protocol):
    def create(self, project_id: str, data: UsageLinkInput) -> UsageLinkRecord: ...
    def list_all(self, project_id: str) -> list[UsageLinkRecord]: ...
    def list_by_site_log(self, project_id: str, site_log_id: str) -> list[UsageLinkRecord]: ...
    def list_by_usage(self, project_id: str, usage_record_id: str) -> list[UsageLinkRecord]: ...
    def list_by_movement(self, project_id: str, movement_id: str) -> list[UsageLinkRecord]: ...


class InMemoryMaterialUsageLinkRepository:
    """现场消耗 ↔ 库存出库关联登记仓储。

    跨仓储读取（施工日志仓储、材料仓储、项目仓储）一律在释放自身锁之后执行：先取得
    深拷贝快照，再回到本仓储锁内做重复判断、方向判断与数量校验并写入，避免跨仓储锁
    嵌套。
    """

    def __init__(
        self,
        *,
        projects: ProjectRepository,
        site_logs: SiteLogRepository,
        materials: MaterialsRepository,
    ) -> None:
        self._projects = projects
        self._site_logs = site_logs
        self._materials = materials
        self._links: dict[str, list[UsageLinkRecord]] = {}
        self._lock = RLock()

    def _bucket(self, project_id: str) -> list[UsageLinkRecord]:
        return self._links.setdefault(project_id, [])

    def create(self, project_id: str, data: UsageLinkInput) -> UsageLinkRecord:
        # 依次取快照，每步都在本仓储锁之外完成
        self._projects.get(project_id)
        log = self._site_logs.get_raw_log(project_id, data.site_log_id)
        if log.project_id != project_id:
            raise NotFoundError("施工日志不存在")
        record = next(
            (item for item in log.material_records if item.id == data.usage_record_id), None
        )
        if record is None:
            raise BusinessRuleError("物料使用记录不属于该施工日志")
        if not record.material_id:
            raise BusinessRuleError("该物料使用记录未登记物料ID，不能建立出库关联")
        material = self._materials.get_material(project_id, record.material_id)
        movement = self._locate_movement(project_id, data.movement_id)

        with self._lock:
            if movement.direction != "out":
                raise BusinessRuleError("只能关联出库方向的库存流水")
            if movement.document_type in ("receipt_reverse", "transfer"):
                raise BusinessRuleError("该库存流水为冲销或调拨流水，不能作为现场消耗来源")
            if movement.material_id != material.id:
                raise BusinessRuleError("库存流水的物料与使用记录物料不一致")
            bucket = self._bucket(project_id)
            if any(
                item.usage_record_id == record.id and item.movement_id == movement.id
                for item in bucket
            ):
                raise ConflictError("该使用记录已关联此库存流水，不允许重复关联")
            linked = sum(
                (item.quantity for item in bucket if item.movement_id == movement.id),
                ZERO_QUANTITY,
            )
            remaining = _quantize(movement.quantity - linked)
            used = record.used_quantity if record.used_quantity is not None else ZERO_QUANTITY
            quantity = min(_quantize(used), remaining)
            if quantity <= ZERO_QUANTITY:
                raise BusinessRuleError(
                    f"库存流水 {movement.document_code} 已无可关联数量，不能建立新的消耗关联"
                )
            link = UsageLinkRecord(
                id=uuid4().hex,
                project_id=project_id,
                site_log_id=log.id,
                log_no=log.log_no,
                log_date=log.log_date.isoformat(),
                usage_record_id=record.id,
                material_id=material.id,
                material_code=material.code,
                material_name=material.name,
                movement_id=movement.id,
                movement_document_type=movement.document_type,
                movement_document_id=movement.document_id,
                movement_document_code=movement.document_code,
                warehouse_id=movement.warehouse_id,
                warehouse_name=movement.warehouse_name,
                quantity=quantity,
                note=data.note,
                created_at=datetime.now(UTC),
            )
            bucket.append(link)
            return link.model_copy(deep=True)

    def _locate_movement(self, project_id: str, movement_id: str) -> StockMovement:
        for movement in self._materials.list_movements(project_id):
            if movement.id == movement_id:
                return movement
        raise NotFoundError("库存流水不存在")

    def list_all(self, project_id: str) -> list[UsageLinkRecord]:
        with self._lock:
            return [item.model_copy(deep=True) for item in self._bucket(project_id)]

    def list_by_site_log(self, project_id: str, site_log_id: str) -> list[UsageLinkRecord]:
        with self._lock:
            return [
                item.model_copy(deep=True)
                for item in self._bucket(project_id)
                if item.site_log_id == site_log_id
            ]

    def list_by_usage(self, project_id: str, usage_record_id: str) -> list[UsageLinkRecord]:
        with self._lock:
            return [
                item.model_copy(deep=True)
                for item in self._bucket(project_id)
                if item.usage_record_id == usage_record_id
            ]

    def list_by_movement(self, project_id: str, movement_id: str) -> list[UsageLinkRecord]:
        with self._lock:
            return [
                item.model_copy(deep=True)
                for item in self._bucket(project_id)
                if item.movement_id == movement_id
            ]


# ---------------------------------------------------------------------------
# 只读追溯视图
# ---------------------------------------------------------------------------


class MovementTrace(BaseModel):
    """库存流水只读视图（含冲销引用）。"""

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
    reference_document_type: str | None = None
    reference_document_id: str | None = None
    reference_document_code: str | None = None


class ReceiptTrace(BaseModel):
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


class ProcurementTrace(BaseModel):
    """采购段只读视图：订单 / 到货批次 / 验收。"""

    available: bool = False
    order_id: str = ""
    order_code: str = ""
    supplier_name: str = ""
    procurement_receipt_id: str = ""
    batch_no: int = 0
    received_on: str = ""
    acceptances: list[dict[str, object]] = Field(default_factory=list)
    message: str = ""


class AllocationSourceTrace(BaseModel):
    """一条显式「出库流水 ↔ 入库流水」来源分配在追溯链中的视图（P1-INTEGRATION-017）。"""

    allocation_id: str
    outbound_movement_id: str
    inbound_movement_id: str
    receipt_id: str
    material_id: str
    material_code: str = ""
    material_name: str = ""
    warehouse_id: str = ""
    warehouse_name: str = ""
    allocated_quantity: Decimal = ZERO_QUANTITY
    status: str = "active"
    note: str = ""
    created_at: str = ""
    inbound_movement: MovementTrace | None = None
    receipt: ReceiptTrace | None = None
    procurement: ProcurementTrace = Field(default_factory=ProcurementTrace)
    traceable: bool = False
    untraceable_reason: str = ""


class UsageLinkTrace(BaseModel):
    """一条「使用记录 ↔ 库存流水」关联的完整追溯结果。"""

    link_id: str
    usage_record_id: str
    movement_id: str
    material_id: str
    material_code: str = ""
    material_name: str = ""
    warehouse_id: str = ""
    warehouse_name: str = ""
    linked_quantity: Decimal = ZERO_QUANTITY
    movement: MovementTrace | None = None
    receipt: ReceiptTrace | None = None
    procurement: ProcurementTrace = Field(default_factory=ProcurementTrace)
    allocated_quantity: Decimal = ZERO_QUANTITY
    unallocated_quantity: Decimal = ZERO_QUANTITY
    allocation_status: Literal["unallocated", "partial", "full", "invalid"] = "unallocated"
    total_allocated_quantity: Decimal = ZERO_QUANTITY
    valid_allocated_quantity: Decimal = ZERO_QUANTITY
    invalid_allocated_quantity: Decimal = ZERO_QUANTITY
    uncovered_quantity: Decimal = ZERO_QUANTITY
    sources: list[AllocationSourceTrace] = Field(default_factory=list)
    traceable: bool = False
    untraceable_reason: str = ""


class UsageTrace(BaseModel):
    """一条物料使用记录的追溯结果（含全部出库关联与数量差异）。"""

    usage_record_id: str
    material_id: str | None = None
    material_code: str = ""
    material_name: str = ""
    specification: str = ""
    unit: str = ""
    usage_location: str = ""
    wbs_task_id: str | None = None
    used_quantity: Decimal | None = None
    issued_quantity: Decimal = ZERO_QUANTITY
    difference_quantity: Decimal | None = None
    traceable: bool = False
    untraceable_reason: str = ""
    links: list[UsageLinkTrace] = Field(default_factory=list)


class SiteLogTrace(BaseModel):
    """施工日志级追溯：日志与 WBS 信息 + 全部物料使用记录。"""

    site_log_id: str
    log_no: str = ""
    log_date: str = ""
    status: str = ""
    title: str = ""
    construction_location: str = ""
    wbs_tasks: list[dict[str, str]] = Field(default_factory=list)
    usages: list[UsageTrace] = Field(default_factory=list)
    traceable: bool = False
    untraceable_reason: str = ""


class WbsUsageRow(BaseModel):
    """WBS 任务材料汇总行。"""

    material_id: str
    material_code: str = ""
    material_name: str = ""
    unit: str = ""
    used_quantity: Decimal = ZERO_QUANTITY
    issued_quantity: Decimal = ZERO_QUANTITY
    difference_quantity: Decimal = ZERO_QUANTITY
    usage_count: int = 0
    untraceable_count: int = 0


class WbsTraceSummary(BaseModel):
    """WBS 任务材料使用汇总。"""

    wbs_task_id: str
    wbs_task_code: str = ""
    wbs_task_name: str = ""
    rows: list[WbsUsageRow] = Field(default_factory=list)
    total_used: Decimal = ZERO_QUANTITY
    total_issued: Decimal = ZERO_QUANTITY


class ProjectTraceSummary(BaseModel):
    """项目级追溯摘要：使用总量、出库总量、可追溯/不可追溯计数。"""

    usage_record_count: int = 0
    traceable_usage_count: int = 0
    untraceable_usage_count: int = 0
    total_used: Decimal = ZERO_QUANTITY
    total_issued: Decimal = ZERO_QUANTITY
    difference_quantity: Decimal = ZERO_QUANTITY
    materials: list[WbsUsageRow] = Field(default_factory=list)


class ReceiptUsageRow(BaseModel):
    """入库单反向使用去向行：出库流水 → 使用记录 → 施工日志。"""

    movement_id: str
    movement_document_type: str
    movement_document_code: str
    quantity: Decimal = ZERO_QUANTITY
    usage_record_id: str = ""
    site_log_id: str = ""
    log_no: str = ""
    log_date: str = ""
    wbs_task_id: str | None = None
    used_quantity: Decimal | None = None
    link_id: str = ""
    linked_quantity: Decimal = ZERO_QUANTITY


class ReceiptUsageDestinations(BaseModel):
    """材料入库单的使用去向（反向追溯）。"""

    receipt_id: str
    code: str = ""
    material_id: str = ""
    status: str = ""
    reversed: bool = False
    lines: list[ReceiptUsageRow] = Field(default_factory=list)
    unlinked_movement_count: int = 0


# ---------------------------------------------------------------------------
# 只读追溯服务
# ---------------------------------------------------------------------------


class SiteMaterialTraceService:
    """现场物料消耗追溯只读服务。不写任何业务数据。"""

    def __init__(
        self,
        *,
        links: UsageLinkRepository,
        projects: ProjectRepository,
        site_logs: SiteLogRepository,
        materials: MaterialsRepository,
        procurement: ProcurementRepository,
        wbs: TaskRepository,
        procurement_links: ProcurementMaterialLinkService,
        allocations: AllocationRepositoryLike,
    ) -> None:
        self._links = links
        self._projects = projects
        self._site_logs = site_logs
        self._materials = materials
        self._procurement = procurement
        self._wbs = wbs
        self._procurement_links = procurement_links
        self._allocations = allocations

    # -- 公共入口 ----------------------------------------------------------

    def site_log_trace(self, project_id: str, site_log_id: str) -> SiteLogTrace:
        self._projects.get(project_id)
        log = self._site_logs.get_raw_log(project_id, site_log_id)
        if log.project_id != project_id:
            raise NotFoundError("施工日志不存在")
        links = self._links.list_by_site_log(project_id, log.id)
        links_by_usage: dict[str, list[UsageLinkRecord]] = {}
        for link in links:
            links_by_usage.setdefault(link.usage_record_id, []).append(link)
        movements = {item.id: item for item in self._materials.list_movements(project_id)}
        tasks = self._task_briefs(project_id, log.wbs_task_ids)
        usages = [
            self._usage_trace(project_id, record, links_by_usage.get(record.id, []), movements)
            for record in log.material_records
        ]
        traceable = bool(usages) and all(item.traceable for item in usages)
        reason = ""
        if not usages:
            reason = "该施工日志没有登记物料使用记录"
        elif not traceable:
            reason = "存在未建立出库关联或来源不可核实的物料使用记录"
        return SiteLogTrace(
            site_log_id=log.id,
            log_no=log.log_no,
            log_date=log.log_date.isoformat(),
            status=log.status,
            title=log.title,
            construction_location=log.construction_location,
            wbs_tasks=tasks,
            usages=usages,
            traceable=traceable,
            untraceable_reason=reason,
        )

    def usage_trace(self, project_id: str, site_log_id: str, usage_record_id: str) -> UsageTrace:
        self._projects.get(project_id)
        log = self._site_logs.get_raw_log(project_id, site_log_id)
        record = next((item for item in log.material_records if item.id == usage_record_id), None)
        if record is None:
            raise NotFoundError("物料使用记录不存在")
        links = self._links.list_by_usage(project_id, record.id)
        movements = {item.id: item for item in self._materials.list_movements(project_id)}
        return self._usage_trace(project_id, record, links, movements)

    def wbs_summary(self, project_id: str, wbs_task_id: str) -> WbsTraceSummary:
        self._projects.get(project_id)
        task = self._wbs.get_raw(project_id, wbs_task_id)
        rows = self._wbs_rows(project_id, wbs_task_id)
        return WbsTraceSummary(
            wbs_task_id=task.id,
            wbs_task_code=task.code,
            wbs_task_name=task.name,
            rows=rows,
            total_used=sum((row.used_quantity for row in rows), ZERO_QUANTITY),
            total_issued=sum((row.issued_quantity for row in rows), ZERO_QUANTITY),
        )

    def project_summary(self, project_id: str) -> ProjectTraceSummary:
        self._projects.get(project_id)
        all_links = self._links.list_all(project_id)
        movements = {item.id: item for item in self._materials.list_movements(project_id)}
        grouped: dict[str, list[UsageTrace]] = {}
        for log in self._site_logs.list_raw_logs(project_id):
            for record in log.material_records:
                links = [item for item in all_links if item.usage_record_id == record.id]
                trace = self._usage_trace(project_id, record, links, movements)
                grouped.setdefault(trace.material_id or "", []).append(trace)
        rows = [self._aggregate_row(material_id, traces) for material_id, traces in grouped.items()]
        all_traces = [item for traces in grouped.values() for item in traces]
        total_used = sum(
            (item.used_quantity for item in all_traces if item.used_quantity is not None),
            ZERO_QUANTITY,
        )
        total_issued = sum((item.issued_quantity for item in all_traces), ZERO_QUANTITY)
        return ProjectTraceSummary(
            usage_record_count=len(all_traces),
            traceable_usage_count=sum(1 for item in all_traces if item.traceable),
            untraceable_usage_count=sum(1 for item in all_traces if not item.traceable),
            total_used=_quantize(total_used),
            total_issued=_quantize(total_issued),
            difference_quantity=_quantize(total_used - total_issued),
            materials=rows,
        )

    def receipt_destinations(self, project_id: str, receipt_id: str) -> ReceiptUsageDestinations:
        self._projects.get(project_id)
        receipt = self._materials.get_receipt(project_id, receipt_id)
        movements = [
            item
            for item in self._materials.list_movements(
                project_id, document_type="receipt", document_id=receipt.id
            )
        ]
        all_links = self._links.list_all(project_id)
        rows: list[ReceiptUsageRow] = []
        unlinked = 0
        for movement in movements:
            movement_links = [item for item in all_links if item.movement_id == movement.id]
            if not movement_links:
                unlinked += 1
                continue
            for link in movement_links:
                rows.append(
                    ReceiptUsageRow(
                        movement_id=movement.id,
                        movement_document_type=movement.document_type,
                        movement_document_code=movement.document_code,
                        quantity=movement.quantity,
                        usage_record_id=link.usage_record_id,
                        site_log_id=link.site_log_id,
                        log_no=link.log_no,
                        log_date=link.log_date,
                        link_id=link.id,
                        linked_quantity=link.quantity,
                    )
                )
        return ReceiptUsageDestinations(
            receipt_id=receipt.id,
            code=receipt.code,
            status=receipt.status,
            reversed=receipt.reversal_id is not None,
            lines=rows,
            unlinked_movement_count=unlinked,
        )

    # -- 内部实现 ----------------------------------------------------------

    def _task_briefs(self, project_id: str, task_ids: list[str]) -> list[dict[str, str]]:
        briefs: list[dict[str, str]] = []
        for task_id in task_ids:
            try:
                task = self._wbs.get_raw(project_id, task_id)
            except NotFoundError:
                continue
            briefs.append({"id": task.id, "code": task.code, "name": task.name})
        return briefs

    def _usage_trace(
        self,
        project_id: str,
        record: MaterialUseRecord,
        links: list[UsageLinkRecord],
        movements: dict[str, StockMovement],
    ) -> UsageTrace:
        material_code = ""
        if record.material_id:
            try:
                material_code = self._materials.get_material(project_id, record.material_id).code
            except NotFoundError:
                material_code = ""
        link_traces = [self._link_trace(project_id, link, movements) for link in links]
        issued = sum((item.linked_quantity for item in link_traces), ZERO_QUANTITY)
        difference: Decimal | None = None
        if record.used_quantity is not None:
            difference = _quantize(record.used_quantity - issued)
        traceable = bool(link_traces) and all(item.traceable for item in link_traces)
        reason = ""
        if not record.material_id:
            reason = REASON_NO_MATERIAL
        elif not link_traces:
            reason = REASON_NO_LINK
        elif not traceable:
            reason = next(
                (item.untraceable_reason for item in link_traces if item.untraceable_reason),
                "来源不可核实",
            )
        return UsageTrace(
            usage_record_id=record.id,
            material_id=record.material_id,
            material_code=material_code,
            material_name=record.material_name,
            specification=record.specification,
            unit=record.unit,
            usage_location=record.usage_location,
            wbs_task_id=record.wbs_task_id,
            used_quantity=record.used_quantity,
            issued_quantity=_quantize(issued),
            difference_quantity=difference,
            traceable=traceable,
            untraceable_reason=reason,
            links=link_traces,
        )

    def _link_trace(
        self,
        project_id: str,
        link: UsageLinkRecord,
        movements: dict[str, StockMovement],
    ) -> UsageLinkTrace:
        movement = movements.get(link.movement_id)
        base = UsageLinkTrace(
            link_id=link.id,
            usage_record_id=link.usage_record_id,
            movement_id=link.movement_id,
            material_id=link.material_id,
            material_code=link.material_code,
            material_name=link.material_name,
            warehouse_id=link.warehouse_id,
            warehouse_name=link.warehouse_name,
            linked_quantity=link.quantity,
        )
        if movement is None:
            base.untraceable_reason = REASON_MOVEMENT_MISSING
            return base
        base.movement = MovementTrace(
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
            reference_document_type=movement.reference_document_type,
            reference_document_id=movement.reference_document_id,
            reference_document_code=movement.reference_document_code,
        )
        if movement.document_type in ("receipt_reverse", "transfer"):
            base.untraceable_reason = REASON_REVERSED_MOVEMENT
            return base
        if movement.document_type in ("issue", "requisition"):
            return self._issue_link_trace(project_id, base, movement)
        if movement.document_type != "receipt":
            base.untraceable_reason = (
                f"出库流水来源单据类型 {movement.document_type} 不在追溯范围内"
            )
            return base
        try:
            receipt = self._materials.get_receipt(project_id, movement.document_id)
        except NotFoundError:
            base.untraceable_reason = "出库流水引用的材料入库单不存在"
            return base
        base.receipt = self._receipt_trace(receipt, movement.material_id)
        source = self._procurement_links.material_source(project_id, receipt.id)
        base.procurement = self._procurement_trace(source)
        if base.receipt.reversed:
            base.untraceable_reason = REASON_RECEIPT_REVERSED
            return base
        base.traceable = True
        return base

    def _issue_link_trace(
        self,
        project_id: str,
        base: UsageLinkTrace,
        movement: StockMovement,
    ) -> UsageLinkTrace:
        """领料出库流水：来源链只由显式分配记录成立，不做任何猜测。"""
        allocations = self._allocations.list_by_outbound(project_id, movement.id)
        if not allocations:
            base.untraceable_reason = REASON_ISSUE_NO_INBOUND
            return base
        movements = {item.id: item for item in self._materials.list_movements(project_id)}
        sources = [
            self._allocation_source_trace(project_id, item, movements.get(item.inbound_movement_id))
            for item in allocations
        ]
        total_allocated = sum((item.allocated_quantity for item in allocations), ZERO_QUANTITY)
        valid = [item for item in sources if item.traceable]
        invalid = [item for item in sources if not item.traceable]
        valid_allocated = sum((item.allocated_quantity for item in valid), ZERO_QUANTITY)
        invalid_allocated = sum((item.allocated_quantity for item in invalid), ZERO_QUANTITY)
        # 未覆盖量按有效来源计算；为负表示登记总量超出出库数量，如实展示不截断。
        uncovered = movement.quantity - valid_allocated
        base.sources = sources
        base.allocated_quantity = _quantize(valid_allocated)
        base.total_allocated_quantity = _quantize(total_allocated)
        base.valid_allocated_quantity = _quantize(valid_allocated)
        base.invalid_allocated_quantity = _quantize(invalid_allocated)
        base.unallocated_quantity = _quantize(uncovered)
        base.uncovered_quantity = _quantize(uncovered)
        if not valid:
            base.allocation_status = "invalid"
            base.untraceable_reason = REASON_ISSUE_SOURCE_INVALID
            return base
        # 只有「有效来源覆盖全部出库数量」且「不存在失效来源」时才认定完整可追溯。
        if valid_allocated >= movement.quantity and not invalid:
            base.allocation_status = "full"
        else:
            base.allocation_status = "partial"
        base.receipt = next((item.receipt for item in valid if item.receipt is not None), None)
        base.procurement = next(
            (item.procurement for item in valid if item.procurement.available),
            ProcurementTrace(message=REASON_NO_PROCUREMENT),
        )
        if base.allocation_status == "full":
            base.traceable = True
            return base
        base.untraceable_reason = (
            REASON_ISSUE_PARTIAL_INVALID if invalid else REASON_ISSUE_UNCOVERED
        )
        return base

    def _allocation_source_trace(
        self,
        project_id: str,
        record: AllocationRecordLike,
        inbound: StockMovement | None,
    ) -> AllocationSourceTrace:
        trace = AllocationSourceTrace(
            allocation_id=record.id,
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
            trace.status = "source_invalid"
            trace.untraceable_reason = REASON_ALLOCATION_INACTIVE
            return trace
        if inbound is None:
            trace.status = "source_invalid"
            trace.untraceable_reason = REASON_ISSUE_SOURCE_INVALID
            return trace
        if inbound.document_type != "receipt" or inbound.direction != "in":
            trace.status = "source_invalid"
            trace.untraceable_reason = REASON_ISSUE_SOURCE_INVALID
            return trace
        trace.inbound_movement = MovementTrace(
            movement_id=inbound.id,
            material_id=inbound.material_id,
            material_code=inbound.material_code,
            material_name=inbound.material_name,
            warehouse_id=inbound.warehouse_id,
            warehouse_code=inbound.warehouse_code,
            warehouse_name=inbound.warehouse_name,
            direction=inbound.direction,
            quantity=inbound.quantity,
            date=inbound.date.isoformat(),
            document_type=inbound.document_type,
            document_id=inbound.document_id,
            document_code=inbound.document_code,
            reference_document_type=inbound.reference_document_type,
            reference_document_id=inbound.reference_document_id,
            reference_document_code=inbound.reference_document_code,
        )
        try:
            receipt = self._materials.get_receipt(project_id, inbound.document_id)
        except NotFoundError:
            trace.status = "source_invalid"
            trace.untraceable_reason = REASON_ISSUE_SOURCE_INVALID
            return trace
        trace.receipt = self._receipt_trace(receipt, inbound.material_id)
        source = self._procurement_links.material_source(project_id, receipt.id)
        trace.procurement = self._procurement_trace(source)
        if trace.receipt.reversed:
            trace.status = "source_invalid"
            trace.untraceable_reason = REASON_RECEIPT_REVERSED
            return trace
        trace.traceable = True
        return trace

    def _receipt_trace(self, receipt: Receipt, material_id: str) -> ReceiptTrace:
        quantity = sum(
            (line.quantity for line in receipt.lines if line.material_id == material_id),
            ZERO_QUANTITY,
        )
        return ReceiptTrace(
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

    def _procurement_trace(self, source: MaterialProcurementSource) -> ProcurementTrace:
        if not source.is_procurement:
            return ProcurementTrace(message=REASON_NO_PROCUREMENT)
        return ProcurementTrace(
            available=True,
            order_id=source.order_id,
            order_code=source.order_code,
            supplier_name=source.supplier_name,
            procurement_receipt_id=source.procurement_receipt_id,
            batch_no=source.batch_no,
            received_on=source.received_on,
            acceptances=[item.model_dump(mode="json") for item in source.acceptances],
        )

    def _wbs_rows(self, project_id: str, wbs_task_id: str) -> list[WbsUsageRow]:
        all_links = self._links.list_all(project_id)
        movements = {item.id: item for item in self._materials.list_movements(project_id)}
        grouped: dict[str, list[UsageTrace]] = {}
        for log in self._site_logs.list_raw_logs(project_id):
            for record in log.material_records:
                if record.wbs_task_id != wbs_task_id:
                    continue
                links = [item for item in all_links if item.usage_record_id == record.id]
                trace = self._usage_trace(project_id, record, links, movements)
                grouped.setdefault(trace.material_id or "", []).append(trace)
        return [self._aggregate_row(key, value) for key, value in grouped.items()]

    def _aggregate_row(self, material_id: str, traces: list[UsageTrace]) -> WbsUsageRow:
        first = traces[0] if traces else None
        used = sum(
            (item.used_quantity for item in traces if item.used_quantity is not None),
            ZERO_QUANTITY,
        )
        issued = sum((item.issued_quantity for item in traces), ZERO_QUANTITY)
        return WbsUsageRow(
            material_id=material_id,
            material_code=first.material_code if first else "",
            material_name=first.material_name if first else "",
            unit=first.unit if first else "",
            used_quantity=_quantize(used),
            issued_quantity=_quantize(issued),
            difference_quantity=_quantize(used - issued),
            usage_count=len(traces),
            untraceable_count=sum(1 for item in traces if not item.traceable),
        )
