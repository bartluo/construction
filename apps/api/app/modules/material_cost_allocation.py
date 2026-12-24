"""现场材料实际消耗成本归集（P1-INTEGRATION-018，FIX-01 来源分配级计价）。

本模块把「施工日志物料使用 → 库存出库流水 → 入库来源分配 → 材料入库单 → 采购来源」
这条已在 P1-INTEGRATION-016/017 建立的显式追溯链，转化为可核实的材料实际成本归集
记录，并为项目 / WBS / 材料分类 / 材料提供汇总查询。

不做的事（边界）：

* 不新建成本系统：成本科目、成本记录（``Expense``）、合同、预算、WBS 全部复用
  ``app.modules.cost`` / ``app.modules.wbs`` 的既有模型与规则。
* 不按材料名称、规格、供应商、数量或时间推断任何业务关联；链路只由显式 ID 成立。
* 不写库存流水、入库单、出库单、施工日志、来源分配记录；查询阶段全部只读。
* 不自动生成付款、发票、结算申请或真实支付记录。
* 不提供历史归集金额的直接修改入口：归集记录不可变（无 update/delete），成本模块的
  冲销/调整只作用于 ``Expense``，不适用于新的归集记录。P1-INTEGRATION-019 通过追加
  不可变冲正记录（``MaterialCostReversalRecord``）实现冲正闭环，不修改原记录。

FIX-01 核心口径：

    计价严格绑定 (usage_record_id, movement_id, allocation_id) 三元组：
    ``MaterialCostPricer.price(project_id, usage, movement_id)`` 只使用指定 movement_id
    对应的 ``UsageLinkTrace``，绝不遍历整条使用记录取第一条来源的价格。该出库流水下的
    每条有效来源分配独立核实数量、独立绑定采购订单明细单价与税率、独立计算含税金额，
    最后按金额求和。不同单价的来源不平均、不互相套用。

    幂等键 = (project_id, usage_record_id, movement_id, allocation_id, request_id)。
    同一来源分配允许不同 request_id 分多次归集；同一 request_id 重试返回既有记录，
    请求参数（含数量、出库流水、来源分配）不同则拒绝；锁内重算剩余数量保证累计不超限。

P1-INTEGRATION-019 冲正口径：

    冲正只追加不可变冲正记录，引用真实原归集记录，不修改或删除历史记录。
    冲正数量 > 0 且 ≤ 原记录尚未冲正数量；冲正金额按原记录单价、税率与本次冲正数量
    独立计算（Decimal / ROUND_HALF_UP），以正数保存并明确标识为成本冲减；汇总按
    (原归集金额合计 − 冲正金额合计) 与 (原归集数量合计 − 冲正数量合计) 净额呈现。
    冲正幂等身份 = (project_id, original_allocation_id, request_id)。

数量口径（严格分开，不互相替代）：

    registered_quantity  施工日志登记使用数量（``MaterialUseRecord.used_quantity``）
    issued_quantity      与库存出库流水显式关联的数量（``UsageLinkRecord.quantity``）
    verified_quantity    有效来源分配的可核实数量合计
    invalid_source_quantity  失效来源数量
    uncovered_quantity   出库流水的有效来源分配未覆盖的出库数量
    uncovered_issue_quantity  已关联出库流水中没有任何来源分配的数量
    blocked_quantity     出库流水尚未建立来源分配前，无法核实来源的已关联数量
    registered_unlinked_quantity  登记使用数量中未建立任何出库关联的数量

金额口径：

    单价来源 = 采购订单明细不含税单价 ``OrderLine.unit_price`` + ``OrderLine.tax_rate``；
    归集金额 = 不含税单价 × 数量 × (1 + 税率/100)，每条归集记录独立四舍五入到分（与采购
    模块 ``_tax_inclusive_amount`` 一致的含税口径）。

    系统内没有其他材料计价规则：材料入库单明细不带价格，库存流水不带价格，材料档案
    不带价格，因此除采购订单明细单价外不存在任何可用的单价来源。没有采购来源时如实
    标记 ``amount_unverifiable``，不生成 0 元金额，也不使用目录参考价或猜测值。
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from threading import RLock
from typing import Literal, Protocol
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from app.core.exceptions import BusinessRuleError, NotFoundError
from app.modules.cost import CostRepository, CostSubject
from app.modules.materials import QUANTITY_UNIT, ZERO_QUANTITY, Material, MaterialsRepository
from app.modules.procurement import ProcurementRepository
from app.modules.procurement_material_link import LinkRepository
from app.modules.projects import ProjectRepository
from app.modules.site_log import SiteLog, SiteLogRepository
from app.modules.site_material_trace import (
    AllocationSourceTrace,
    SiteMaterialTraceService,
    UsageLinkTrace,
    UsageTrace,
)
from app.modules.wbs import TaskRepository

ZERO_MONEY = Decimal("0.00")
CENT = Decimal("0.01")
ZERO_TAX = Decimal("0")

AmountStatus = Literal["verifiable", "amount_unverifiable"]
AllocationStatus = Literal["allocated", "partial", "not_allocatable", "blocked"]
MATERIAL_SUBJECT_CODE = "02"

RULE = (
    "已核实归集成本按来源分配逐条计算：可核实来源数量 × 该来源采购订单明细不含税单价 × "
    "(1 + 对应税率/100)，每条归集记录独立四舍五入到分；数量保留三位小数（四舍五入）。"
    "来源有效性、单价与税率只取显式关联的同一条来源分配；不同采购单价分别计算后按金额求和，"
    "不平均、不互相套用。失效来源、未覆盖数量、无出库关联及无价格依据的数量不计入已归集成本。"
    "预算成本、合同成本、采购金额、材料入库金额与现场实际消耗成本分属不同口径，不可相加。"
)
BOUNDARY_RULE = (
    "材料实际消耗成本归集不自动创建付款、发票、结算申请或支付记录；"
    "归集记录不可修改或删除，冲正通过追加不可变冲正记录实现，不提供历史金额直接改写入口。"
)

PRICE_SOURCE_PROCUREMENT = "采购订单明细单价（不含税，按订单税率换算含税金额）"
PRICE_SOURCE_MISSING = "该入库来源没有采购订单明细单价，系统无其他材料计价规则"
PRICE_SOURCE_LOOKUP_FAILED = "采购来源数据不可用，无法取得采购订单明细单价"
PRICE_SOURCE_NO_INBOUND = "出库流水没有有效入库来源分配，没有可用于计价的入库凭据"

REASON_NO_MATERIAL = "使用记录未登记物料ID，无法归集材料成本"
REASON_NO_LINK = "使用记录未建立库存出库关联，没有出库凭据，不能归集成本"
REASON_NO_ALLOCATION = "出库流水未登记任何入库来源分配，无法追溯到材料入库单"
REASON_SOURCE_INVALID = "出库流水的入库来源分配全部失效，失效数量不计入可核实成本"
REASON_UNCOVERED = "出库流水的有效来源分配未覆盖全部出库数量，未覆盖部分不计入成本"
REASON_PARTIAL_INVALID = "存在失效来源分配，失效数量不计入可核实成本"
REASON_ALREADY_ALLOCATED = "该来源分配的可核实数量已全部归集"


def _quantize_quantity(value: Decimal) -> Decimal:
    return value.quantize(QUANTITY_UNIT, rounding=ROUND_HALF_UP)


def _quantize_money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def tax_inclusive_amount(quantity: Decimal, unit_price: Decimal, tax_rate: Decimal) -> Decimal:
    """与采购模块一致的含税金额：不含税单价 × 数量 × (1 + 税率/100)，舍入到分。"""
    factor = Decimal("1") + tax_rate / Decimal("100")
    return _quantize_money(_quantize_money(unit_price) * quantity * factor)


# ---------------------------------------------------------------------------
# 入参与记录
# ---------------------------------------------------------------------------


class MaterialCostAllocationInput(BaseModel):
    """单次归集操作入参。只接受显式 ID 与可选数量，不做任何推断。

    ``request_id`` 由前端在一次明确归集操作时生成；同一项目内唯一，并与
    (usage_record_id, movement_id, allocation_id) 及请求数量绑定，用于操作级幂等。
    """

    model_config = ConfigDict(extra="forbid")

    site_log_id: str = Field(min_length=1, max_length=64)
    usage_record_id: str = Field(min_length=1, max_length=64)
    movement_id: str = Field(min_length=1, max_length=64)
    allocation_id: str = Field(min_length=1, max_length=64)
    request_id: str = Field(min_length=1, max_length=64)
    quantity: Decimal | None = None
    note: str = Field(default="", max_length=500)


class MaterialCostAllocationRecord(BaseModel):
    """一次归集操作生成的不可变明细快照（绑定唯一来源分配与采购订单明细）。"""

    model_config = ConfigDict(extra="forbid")

    id: str
    project_id: str
    site_log_id: str
    log_no: str
    log_date: str
    usage_record_id: str
    movement_id: str
    allocation_id: str
    request_id: str
    requested_quantity: Decimal
    material_id: str
    material_code: str
    material_name: str
    specification: str
    unit: str
    category_id: str = ""
    category_name: str = ""
    wbs_task_id: str | None = None
    wbs_task_code: str = ""
    wbs_task_name: str = ""
    movement_document_id: str
    movement_document_code: str
    inbound_movement_id: str
    warehouse_id: str
    warehouse_name: str
    quantity: Decimal
    unit_price: Decimal
    tax_rate: Decimal
    amount: Decimal
    price_source: str
    subject_id: str
    subject_code: str
    subject_name: str
    order_id: str
    order_code: str
    order_line_id: str
    procurement_receipt_id: str
    receipt_id: str
    cost_status: Literal["recorded"] = "recorded"
    note: str = ""
    created_at: datetime


class AllocationResult(BaseModel):
    """归集结果：新建或幂等返回既有记录。"""

    record: MaterialCostAllocationRecord
    idempotent_replay: bool = False


class MaterialCostReversalInput(BaseModel):
    """单次冲正操作入参。只接受显式原归集记录 ID、数量、必填原因与操作幂等 ID。"""

    model_config = ConfigDict(extra="forbid")

    original_allocation_id: str = Field(min_length=1, max_length=64)
    request_id: str = Field(min_length=1, max_length=64)
    quantity: Decimal
    reason: str = Field(min_length=1, max_length=500)


class MaterialCostReversalRecord(BaseModel):
    """不可变材料成本冲正记录：只追加、不修改原归集记录。

    ``amount`` 以正数保存并明确标识为成本冲减金额；汇总时从原归集金额中扣除。
    保留原归集记录的价格来源、采购订单明细 ID、来源分配 ID 等完整追溯信息。
    """

    model_config = ConfigDict(extra="forbid")

    id: str
    project_id: str
    original_allocation_id: str
    usage_record_id: str
    movement_id: str
    allocation_id: str
    request_id: str
    quantity: Decimal
    amount: Decimal
    reason: str
    unit_price: Decimal
    tax_rate: Decimal
    price_source: str
    order_id: str
    order_code: str
    order_line_id: str
    procurement_receipt_id: str
    receipt_id: str
    inbound_movement_id: str
    material_id: str
    material_code: str
    material_name: str
    category_id: str
    category_name: str
    wbs_task_id: str | None = None
    wbs_task_code: str = ""
    wbs_task_name: str = ""
    created_at: datetime


class ReversalResult(BaseModel):
    """冲正结果：新建或幂等返回既有冲正记录。"""

    record: MaterialCostReversalRecord
    idempotent_replay: bool = False


class AllocationHistoryLine(BaseModel):
    """来源分配下一条原归集记录及其全部冲正与净额明细。"""

    record: MaterialCostAllocationRecord
    reversed_quantity: Decimal = ZERO_QUANTITY
    reversed_amount: Decimal = ZERO_MONEY
    remaining_quantity: Decimal = ZERO_QUANTITY
    remaining_amount: Decimal = ZERO_MONEY
    reversals: list[MaterialCostReversalRecord] = Field(default_factory=list)


class SourceLine(BaseModel):
    """一条来源分配的预览与计价明细（追溯拆分的核心粒度）。"""

    allocation_id: str
    movement_id: str
    inbound_movement_id: str
    receipt_id: str
    order_id: str = ""
    order_code: str = ""
    order_line_id: str = ""
    procurement_receipt_id: str = ""
    allocated_quantity: Decimal = ZERO_QUANTITY
    verified_quantity: Decimal = ZERO_QUANTITY
    already_allocated_quantity: Decimal = ZERO_QUANTITY
    remaining_quantity: Decimal = ZERO_QUANTITY
    reversed_quantity: Decimal = ZERO_QUANTITY
    reversed_amount: Decimal = ZERO_MONEY
    remaining_amount: Decimal | None = None
    status: str = "active"
    traceable: bool = False
    amount_status: AmountStatus = "amount_unverifiable"
    untraceable_reason: str = ""
    amount_unverifiable_reason: str = ""
    price_source: str = ""
    unit_price: Decimal | None = None
    tax_rate: Decimal | None = None
    preview_amount: Decimal | None = None
    records: list[MaterialCostAllocationRecord] = Field(default_factory=list)
    history: list[AllocationHistoryLine] = Field(default_factory=list)


class UsageCostPreview(BaseModel):
    """单条施工日志材料使用记录的归集预览（含所有出库流水与来源分配拆分）。"""

    site_log_id: str
    log_no: str
    log_date: str
    usage_record_id: str
    material_id: str
    material_code: str = ""
    material_name: str
    specification: str = ""
    unit: str = ""
    category_id: str = ""
    category_name: str = ""
    wbs_task_id: str | None = None
    registered_quantity: Decimal | None = None
    issued_quantity: Decimal = ZERO_QUANTITY
    traceable_quantity: Decimal = ZERO_QUANTITY
    verified_quantity: Decimal = ZERO_QUANTITY
    invalid_source_quantity: Decimal = ZERO_QUANTITY
    uncovered_quantity: Decimal = ZERO_QUANTITY
    uncovered_issue_quantity: Decimal = ZERO_QUANTITY
    blocked_quantity: Decimal = ZERO_QUANTITY
    registered_unlinked_quantity: Decimal = ZERO_QUANTITY
    already_allocated_quantity: Decimal = ZERO_QUANTITY
    remaining_allocatable_quantity: Decimal = ZERO_QUANTITY
    reversed_quantity: Decimal = ZERO_QUANTITY
    reversed_amount: Decimal = ZERO_MONEY
    amount_status: AmountStatus = "amount_unverifiable"
    preview_amount: Decimal | None = None
    amount_unverifiable_quantity: Decimal = ZERO_QUANTITY
    amount_unverifiable_reason: str = ""
    status: AllocationStatus = "not_allocatable"
    reasons: list[str] = Field(default_factory=list)
    sources: list[SourceLine] = Field(default_factory=list)
    rule: str = RULE


class CostRow(BaseModel):
    """汇总行：材料 / 分类 / WBS 维度共用。"""

    key: str
    code: str = ""
    name: str = ""
    unit: str = ""
    category_id: str = ""
    category_name: str = ""
    wbs_task_id: str | None = None
    wbs_task_code: str = ""
    wbs_task_name: str = ""
    allocated_amount: Decimal = ZERO_MONEY
    allocated_quantity: Decimal = ZERO_QUANTITY
    reversed_amount: Decimal = ZERO_MONEY
    reversed_quantity: Decimal = ZERO_QUANTITY
    reversal_count: int = 0
    verified_quantity: Decimal = ZERO_QUANTITY
    invalid_source_quantity: Decimal = ZERO_QUANTITY
    uncovered_quantity: Decimal = ZERO_QUANTITY
    pending_quantity: Decimal = ZERO_QUANTITY
    unverifiable_quantity: Decimal = ZERO_QUANTITY
    pending_amount: Decimal = ZERO_MONEY
    allocation_count: int = 0


class MaterialCostTotals(BaseModel):
    """项目级材料实际消耗成本汇总。"""

    project_id: str
    currency: str = "CNY"
    allocated_amount: Decimal = ZERO_MONEY
    allocated_quantity: Decimal = ZERO_QUANTITY
    reversed_amount: Decimal = ZERO_MONEY
    reversed_quantity: Decimal = ZERO_QUANTITY
    reversal_count: int = 0
    allocation_count: int = 0
    verified_quantity: Decimal = ZERO_QUANTITY
    invalid_source_quantity: Decimal = ZERO_QUANTITY
    uncovered_quantity: Decimal = ZERO_QUANTITY
    registered_quantity: Decimal = ZERO_QUANTITY
    pending_quantity: Decimal = ZERO_QUANTITY
    unverifiable_quantity: Decimal = ZERO_QUANTITY
    pending_amount: Decimal = ZERO_MONEY
    amount_unverifiable_quantity: Decimal = ZERO_QUANTITY
    blocked_usage_count: int = 0
    pending_usage_count: int = 0
    amount_unverifiable_source_count: int = 0
    subject_id: str = ""
    subject_code: str = MATERIAL_SUBJECT_CODE
    subject_name: str = "材料费"
    budget_amount: Decimal | None = None
    contract_amount: Decimal | None = None
    confirmed_expense_amount: Decimal | None = None
    rule: str = RULE
    boundary: str = BOUNDARY_RULE


class MaterialCostSummary(MaterialCostTotals):
    by_wbs: list[CostRow] = Field(default_factory=list)
    by_category: list[CostRow] = Field(default_factory=list)
    by_material: list[CostRow] = Field(default_factory=list)
    pending_rows: list[CostRow] = Field(default_factory=list)


class MaterialCostDetail(BaseModel):
    """汇总口径与明细行：明细金额之和必须等于汇总已归集金额。"""

    summary: MaterialCostSummary
    records: list[MaterialCostAllocationRecord] = Field(default_factory=list)
    reversals: list[MaterialCostReversalRecord] = Field(default_factory=list)


class WbsMaterialCost(BaseModel):
    wbs_task_id: str
    wbs_task_code: str = ""
    wbs_task_name: str = ""
    rows: list[CostRow] = Field(default_factory=list)
    allocated_amount: Decimal = ZERO_MONEY
    allocated_quantity: Decimal = ZERO_QUANTITY
    reversed_amount: Decimal = ZERO_MONEY
    reversed_quantity: Decimal = ZERO_QUANTITY
    reversal_count: int = 0
    verified_quantity: Decimal = ZERO_QUANTITY
    invalid_source_quantity: Decimal = ZERO_QUANTITY
    uncovered_quantity: Decimal = ZERO_QUANTITY
    pending_quantity: Decimal = ZERO_QUANTITY
    unverifiable_quantity: Decimal = ZERO_QUANTITY
    pending_amount: Decimal = ZERO_MONEY
    allocation_count: int = 0
    rule: str = RULE


# ---------------------------------------------------------------------------
# 来源分配级计价器
# ---------------------------------------------------------------------------


class SourcePrice(BaseModel):
    """单条来源分配的计价依据（有效且显式关联成立时存在）。"""

    allocation_id: str
    movement_id: str
    inbound_movement_id: str
    receipt_id: str
    procurement_receipt_id: str
    order_id: str
    order_code: str
    order_line_id: str
    unit_price: Decimal
    tax_rate: Decimal


class MaterialCostPricer:
    """按指定出库流水下的每条来源分配独立取采购订单明细单价。

    只处理 ``movement_id`` 对应的 ``UsageLinkTrace``，不跨出库流水取价；
    每条 ``AllocationSourceTrace`` 独立解析价格，不平均、不套用其他来源单价。
    """

    def __init__(
        self,
        *,
        procurement: ProcurementRepository,
        link_records: LinkRepository,
    ) -> None:
        self._procurement = procurement
        self._link_records = link_records

    def price(
        self, project_id: str, usage: UsageTrace, movement_id: str
    ) -> dict[str, SourcePrice | str]:
        """返回指定出库流水内每条有效来源分配的计价结果。

        值类型为 ``SourcePrice``（价格可核实）或 ``str``（不可核实原因）。
        只遍历 ``movement_id`` 对应的 ``UsageLinkTrace.sources``。
        """
        link = next((item for item in usage.links if item.movement_id == movement_id), None)
        if link is None:
            return {}
        result: dict[str, SourcePrice | str] = {}
        for source in link.sources:
            if not source.traceable:
                result[source.allocation_id] = source.untraceable_reason or REASON_SOURCE_INVALID
                continue
            if not source.procurement.available:
                result[source.allocation_id] = PRICE_SOURCE_MISSING
                continue
            basis = self._source_basis(project_id, link, source)
            result[source.allocation_id] = (
                basis if basis is not None else PRICE_SOURCE_LOOKUP_FAILED
            )
        return result

    def _source_basis(
        self, project_id: str, link: UsageLinkTrace, source: AllocationSourceTrace
    ) -> SourcePrice | None:
        """仅通过显式采购关联与验收 ID 定位同一来源的订单明细。"""
        records = self._link_records.list_by_material_receipt(project_id, source.receipt_id)
        acceptance_ids = {
            str(item["acceptance_id"]) for item in source.procurement.acceptances
        }
        record = next(
            (
                item
                for item in records
                if item.status == "active"
                and item.order_id == source.procurement.order_id
                and item.acceptance_id in acceptance_ids
            ),
            None,
        )
        if record is None:
            return None
        try:
            order = self._procurement.get_order(project_id, record.order_id)
        except NotFoundError:
            return None
        line = next((item for item in order.lines if item.id == record.order_line_id), None)
        if line is None:
            return None
        return SourcePrice(
            allocation_id=source.allocation_id,
            movement_id=link.movement_id,
            inbound_movement_id=source.inbound_movement_id,
            receipt_id=source.receipt_id,
            procurement_receipt_id=source.procurement.procurement_receipt_id,
            order_id=order.id,
            order_code=order.code,
            order_line_id=line.id,
            unit_price=_quantize_money(line.unit_price),
            tax_rate=ZERO_TAX if line.tax_rate is None else line.tax_rate,
        )


# ---------------------------------------------------------------------------
# 归集记录仓储
# ---------------------------------------------------------------------------


class MaterialCostAllocationRepository(Protocol):
    def allocate(
        self, project_id: str, data: MaterialCostAllocationInput
    ) -> AllocationResult: ...
    def reverse(
        self, project_id: str, data: MaterialCostReversalInput
    ) -> ReversalResult: ...
    def list_all(self, project_id: str) -> list[MaterialCostAllocationRecord]: ...
    def list_reversals(self, project_id: str) -> list[MaterialCostReversalRecord]: ...
    def list_by_usage(
        self, project_id: str, usage_record_id: str
    ) -> list[MaterialCostAllocationRecord]: ...


class InMemoryMaterialCostAllocationRepository:
    """进程内归集记录仓储。

    跨仓储读取（施工日志、材料、WBS、成本科目、追溯链）一律在释放自身锁之后完成；
    幂等判断、数量上限校验与追加在锁内原子完成，失败不留部分记录。
    """

    def __init__(
        self,
        *,
        projects: ProjectRepository,
        site_logs: SiteLogRepository,
        materials: MaterialsRepository,
        wbs: TaskRepository,
        costs: CostRepository,
        pricer: MaterialCostPricer,
        trace: SiteMaterialTraceService,
    ) -> None:
        self._projects = projects
        self._site_logs = site_logs
        self._materials = materials
        self._wbs = wbs
        self._costs = costs
        self._pricer = pricer
        self._trace = trace
        self._records: dict[str, list[MaterialCostAllocationRecord]] = {}
        self._reversals: dict[str, list[MaterialCostReversalRecord]] = {}
        self._request_fingerprints_by_project: dict[
            str, dict[str, tuple[str, str, str, str, Decimal | None, str]]
        ] = {}
        self._reversal_fingerprints_by_project: dict[
            str, dict[str, tuple[str, Decimal, str]]
        ] = {}
        self._lock = RLock()

    def _bucket(self, project_id: str) -> list[MaterialCostAllocationRecord]:
        return self._records.setdefault(project_id, [])

    # -- 写入 --------------------------------------------------------------

    def allocate(
        self, project_id: str, data: MaterialCostAllocationInput
    ) -> AllocationResult:
        self._projects.get(project_id)
        # 幂等重放优先于上游校验：同一操作重试返回既有结果，参数不同则拒绝
        with self._lock:
            replay = self._replay_if_matching(project_id, data)
            if replay is not None:
                return replay

        log = self._site_logs.get_raw_log(project_id, data.site_log_id)
        if log.project_id != project_id:
            raise NotFoundError("施工日志不存在")
        record = next(
            (item for item in log.material_records if item.id == data.usage_record_id), None
        )
        if record is None:
            raise BusinessRuleError("物料使用记录不属于该施工日志")
        if not record.material_id:
            raise BusinessRuleError(REASON_NO_MATERIAL)
        trace = self._trace.usage_trace(project_id, log.id, record.id)
        link = next((item for item in trace.links if item.movement_id == data.movement_id), None)
        if link is None:
            raise BusinessRuleError("该使用记录未与所指出库流水建立显式关联，不能归集成本")
        source = next(
            (item for item in link.sources if item.allocation_id == data.allocation_id), None
        )
        if source is None:
            raise BusinessRuleError("所指出库流水不存在该来源分配，不能归集成本")
        if source.outbound_movement_id != link.movement_id:
            raise BusinessRuleError("来源分配与出库流水不匹配")
        # 计价只针对指定 movement_id 下的指定来源分配
        priced = self._pricer.price(project_id, trace, link.movement_id)
        outcome = priced.get(source.allocation_id)
        if outcome is None:
            raise BusinessRuleError("来源分配无法计价")

        with self._lock:
            # 上游读取期间可能有并发请求占用了同一 request_id 或剩余数量，锁内重新判定
            replay = self._replay_if_matching(project_id, data)
            if replay is not None:
                return replay
            if not isinstance(outcome, SourcePrice):
                raise BusinessRuleError(str(outcome) or PRICE_SOURCE_MISSING)
            if not source.traceable:
                raise BusinessRuleError(source.untraceable_reason or REASON_SOURCE_INVALID)
            verified = _quantize_quantity(min(link.linked_quantity, source.allocated_quantity))
            if verified <= ZERO_QUANTITY:
                raise BusinessRuleError(self._not_allocatable_reason(link))
            bucket = self._bucket(project_id)
            scope = [
                item
                for item in bucket
                if item.usage_record_id == record.id
                and item.movement_id == link.movement_id
                and item.allocation_id == source.allocation_id
            ]
            already = _quantize_quantity(sum((item.quantity for item in scope), ZERO_QUANTITY))
            reversed_total = _quantize_quantity(
                sum(
                    (
                        reversal.quantity
                        for reversal in self._reversals.get(project_id, [])
                        if reversal.original_allocation_id in {item.id for item in scope}
                    ),
                    ZERO_QUANTITY,
                )
            )
            # 净归集数量 = 原归集数量 - 已冲正数量；冲正释放的数量可重新归集
            remaining = _quantize_quantity(verified - already + reversed_total)
            if remaining <= ZERO_QUANTITY:
                raise BusinessRuleError(REASON_ALREADY_ALLOCATED)
            quantity = self._requested_quantity(data.quantity, remaining)
            if quantity > remaining:
                raise BusinessRuleError(
                    f"归集数量 {quantity} 超过该来源分配剩余可核实数量 {remaining}，"
                    "失效来源与未覆盖数量不能计入成本归集"
                )
            material = self._materials.get_material(project_id, record.material_id)
            subject = self._material_subject(project_id)
            category_name = self._category_name(project_id, material.category_id)
            wbs_code, wbs_name = self._task_brief(project_id, record.wbs_task_id)
            entry = MaterialCostAllocationRecord(
                id=uuid4().hex,
                project_id=project_id,
                site_log_id=log.id,
                log_no=log.log_no,
                log_date=log.log_date.isoformat(),
                usage_record_id=record.id,
                movement_id=link.movement_id,
                allocation_id=source.allocation_id,
                request_id=data.request_id,
                requested_quantity=quantity,
                material_id=material.id,
                material_code=material.code,
                material_name=material.name,
                specification=record.specification,
                unit=record.unit,
                category_id=material.category_id,
                category_name=category_name,
                wbs_task_id=record.wbs_task_id,
                wbs_task_code=wbs_code,
                wbs_task_name=wbs_name,
                movement_document_id=link.movement.document_id if link.movement else "",
                movement_document_code=link.movement.document_code if link.movement else "",
                inbound_movement_id=outcome.inbound_movement_id,
                warehouse_id=link.warehouse_id,
                warehouse_name=link.warehouse_name,
                quantity=quantity,
                unit_price=outcome.unit_price,
                tax_rate=outcome.tax_rate,
                amount=tax_inclusive_amount(quantity, outcome.unit_price, outcome.tax_rate),
                price_source=PRICE_SOURCE_PROCUREMENT,
                subject_id=subject.id,
                subject_code=subject.code,
                subject_name=subject.name,
                order_id=outcome.order_id,
                order_code=outcome.order_code,
                order_line_id=outcome.order_line_id,
                procurement_receipt_id=outcome.procurement_receipt_id,
                receipt_id=outcome.receipt_id,
                note=data.note,
                created_at=datetime.now(UTC),
            )
            bucket.append(entry)
            self._request_fingerprints(project_id)[data.request_id] = self._fingerprint(data)
            return AllocationResult(record=entry.model_copy(deep=True))

    @staticmethod
    def _fingerprint(
        data: MaterialCostAllocationInput,
    ) -> tuple[str, str, str, str, Decimal | None, str]:
        return (
            data.site_log_id,
            data.usage_record_id,
            data.movement_id,
            data.allocation_id,
            None if data.quantity is None else _quantize_quantity(data.quantity),
            data.note,
        )

    def _request_fingerprints(
        self, project_id: str
    ) -> dict[str, tuple[str, str, str, str, Decimal | None, str]]:
        return self._request_fingerprints_by_project.setdefault(project_id, {})

    def _replay_if_matching(
        self, project_id: str, data: MaterialCostAllocationInput
    ) -> AllocationResult | None:
        known = self._request_fingerprints(project_id).get(data.request_id)
        if known is None:
            return None
        if known != self._fingerprint(data):
            raise BusinessRuleError("request_id 已存在但请求参数不同，不能作为幂等重试")
        existing = next(
            (
                item
                for item in self._bucket(project_id)
                if item.request_id == data.request_id
            ),
            None,
        )
        if existing is None:
            raise BusinessRuleError("request_id 对应的归集记录不可用")
        return AllocationResult(record=existing.model_copy(deep=True), idempotent_replay=True)

    def _requested_quantity(self, requested: Decimal | None, remaining: Decimal) -> Decimal:
        if requested is None:
            return remaining
        quantity = _quantize_quantity(requested)
        if quantity <= ZERO_QUANTITY:
            raise BusinessRuleError("归集数量必须大于 0")
        return quantity

    # -- 只读 --------------------------------------------------------------

    def reverse(
        self, project_id: str, data: MaterialCostReversalInput
    ) -> ReversalResult:
        """追加不可变冲正记录：幂等判定、剩余可冲正数量重算与追加在同一锁内完成。"""
        self._projects.get(project_id)
        with self._lock:
            replay = self._replay_reversal_if_matching(project_id, data)
            if replay is not None:
                return replay
            original = next(
                (
                    item
                    for item in self._bucket(project_id)
                    if item.id == data.original_allocation_id
                ),
                None,
            )
            if original is None:
                raise NotFoundError("原归集记录不存在")
            quantity = _quantize_quantity(data.quantity)
            if quantity <= ZERO_QUANTITY:
                raise BusinessRuleError("冲正数量必须大于 0")
            already_reversed = _quantize_quantity(
                sum(
                    (
                        item.quantity
                        for item in self._reversals.setdefault(project_id, [])
                        if item.original_allocation_id == original.id
                    ),
                    ZERO_QUANTITY,
                )
            )
            remaining = _quantize_quantity(original.quantity - already_reversed)
            if remaining <= ZERO_QUANTITY:
                raise BusinessRuleError("原归集记录已全部冲正，不能继续冲正")
            if quantity > remaining:
                raise BusinessRuleError(
                    f"冲正数量 {quantity} 超过原归集记录剩余可冲正数量 {remaining}"
                )
            # 累计数量舍入差额法：本次金额 = 累计目标金额 - 已冲正金额，
            # 避免分批独立舍入导致累计冲减超过原归集金额；本次金额允许为 0.00
            already_reversed_amount = _quantize_money(
                sum(
                    (
                        item.amount
                        for item in self._reversals.get(project_id, [])
                        if item.original_allocation_id == original.id
                    ),
                    ZERO_MONEY,
                )
            )
            cumulative_quantity = _quantize_quantity(already_reversed + quantity)
            target_amount = tax_inclusive_amount(
                cumulative_quantity, original.unit_price, original.tax_rate
            )
            amount = _quantize_money(target_amount - already_reversed_amount)
            if amount < ZERO_MONEY:
                raise BusinessRuleError("本次冲正金额不能为负数")
            cumulative_amount = _quantize_money(already_reversed_amount + amount)
            original_amount = tax_inclusive_amount(
                original.quantity, original.unit_price, original.tax_rate
            )
            if cumulative_amount > original_amount:
                raise BusinessRuleError("累计冲正金额不能超过原归集金额")
            if _quantize_money(original_amount - cumulative_amount) < ZERO_MONEY:
                raise BusinessRuleError("原归集记录剩余金额不能为负数")
            entry = MaterialCostReversalRecord(
                id=uuid4().hex,
                project_id=project_id,
                original_allocation_id=original.id,
                usage_record_id=original.usage_record_id,
                movement_id=original.movement_id,
                allocation_id=original.allocation_id,
                request_id=data.request_id,
                quantity=quantity,
                amount=amount,
                reason=data.reason,
                unit_price=original.unit_price,
                tax_rate=original.tax_rate,
                price_source=original.price_source,
                order_id=original.order_id,
                order_code=original.order_code,
                order_line_id=original.order_line_id,
                procurement_receipt_id=original.procurement_receipt_id,
                receipt_id=original.receipt_id,
                inbound_movement_id=original.inbound_movement_id,
                material_id=original.material_id,
                material_code=original.material_code,
                material_name=original.material_name,
                category_id=original.category_id,
                category_name=original.category_name,
                wbs_task_id=original.wbs_task_id,
                wbs_task_code=original.wbs_task_code,
                wbs_task_name=original.wbs_task_name,
                created_at=datetime.now(UTC),
            )
            self._reversals.setdefault(project_id, []).append(entry)
            self._reversal_fingerprints(project_id)[data.request_id] = (
                data.original_allocation_id,
                quantity,
                data.reason,
            )
            return ReversalResult(record=entry.model_copy(deep=True))

    @staticmethod
    def _reversal_fingerprint(data: MaterialCostReversalInput) -> tuple[str, Decimal, str]:
        return (data.original_allocation_id, _quantize_quantity(data.quantity), data.reason)

    def _reversal_fingerprints(
        self, project_id: str
    ) -> dict[str, tuple[str, Decimal, str]]:
        return self._reversal_fingerprints_by_project.setdefault(project_id, {})

    def _replay_reversal_if_matching(
        self, project_id: str, data: MaterialCostReversalInput
    ) -> ReversalResult | None:
        known = self._reversal_fingerprints(project_id).get(data.request_id)
        if known is None:
            return None
        expected = self._reversal_fingerprint(data)
        if known != expected:
            raise BusinessRuleError("request_id 已存在但冲正参数不同，不能作为幂等重试")
        existing = next(
            (
                item
                for item in self._reversals.setdefault(project_id, [])
                if item.request_id == data.request_id
            ),
            None,
        )
        if existing is None:
            raise BusinessRuleError("request_id 对应的冲正记录不可用")
        return ReversalResult(record=existing.model_copy(deep=True), idempotent_replay=True)

    def list_all(self, project_id: str) -> list[MaterialCostAllocationRecord]:
        with self._lock:
            return [item.model_copy(deep=True) for item in self._bucket(project_id)]

    def list_reversals(self, project_id: str) -> list[MaterialCostReversalRecord]:
        with self._lock:
            bucket = self._reversals.setdefault(project_id, [])
            return [item.model_copy(deep=True) for item in bucket]

    def list_by_usage(
        self, project_id: str, usage_record_id: str
    ) -> list[MaterialCostAllocationRecord]:
        return [
            item for item in self.list_all(project_id) if item.usage_record_id == usage_record_id
        ]

    def _not_allocatable_reason(self, link: UsageLinkTrace) -> str:
        if not link.sources:
            return REASON_NO_ALLOCATION
        if not any(item.traceable for item in link.sources):
            return REASON_SOURCE_INVALID
        return REASON_UNCOVERED

    def _material_subject(self, project_id: str) -> CostSubject:
        subjects = self._costs.list_subjects(project_id, include_inactive=True)
        subject = next((item for item in subjects if item.code == MATERIAL_SUBJECT_CODE), None)
        if subject is None:
            self._costs.seed_default_subjects(project_id)
            subjects = self._costs.list_subjects(project_id, include_inactive=True)
            subject = next((item for item in subjects if item.code == MATERIAL_SUBJECT_CODE), None)
        if subject is None:
            raise BusinessRuleError(
                f"项目缺少成本科目 {MATERIAL_SUBJECT_CODE}（材料费），无法归集材料实际成本"
            )
        return subject

    def _category_name(self, project_id: str, category_id: str) -> str:
        try:
            return self._materials.get_category(project_id, category_id).name
        except NotFoundError:
            return ""

    def _task_brief(self, project_id: str, task_id: str | None) -> tuple[str, str]:
        if not task_id:
            return "", ""
        try:
            task = self._wbs.get_raw(project_id, task_id)
        except NotFoundError:
            return "", ""
        return task.code, task.name


# ---------------------------------------------------------------------------
# 只读汇总服务
# ---------------------------------------------------------------------------


class MaterialCostService:
    """归集预览与汇总查询。所有方法只读，不写任何业务数据。"""

    def __init__(
        self,
        *,
        records: MaterialCostAllocationRepository,
        projects: ProjectRepository,
        site_logs: SiteLogRepository,
        materials: MaterialsRepository,
        wbs: TaskRepository,
        costs: CostRepository,
        pricer: MaterialCostPricer,
        trace: SiteMaterialTraceService,
    ) -> None:
        self._records = records
        self._projects = projects
        self._site_logs = site_logs
        self._materials = materials
        self._wbs = wbs
        self._costs = costs
        self._pricer = pricer
        self._trace = trace

    # -- 预览 --------------------------------------------------------------

    def site_log_preview(self, project_id: str, site_log_id: str) -> list[UsageCostPreview]:
        self._projects.get(project_id)
        log = self._site_logs.get_raw_log(project_id, site_log_id)
        if log.project_id != project_id:
            raise NotFoundError("施工日志不存在")
        trace = self._trace.site_log_trace(project_id, log.id)
        records = self._records.list_all(project_id)
        reversals = self._records.list_reversals(project_id)
        by_usage: dict[str, list[MaterialCostAllocationRecord]] = {}
        for item in records:
            by_usage.setdefault(item.usage_record_id, []).append(item)
        return [
            self._usage_preview(
                project_id, log, usage, by_usage.get(usage.usage_record_id, []), reversals
            )
            for usage in trace.usages
        ]

    def usage_preview(
        self, project_id: str, site_log_id: str, usage_record_id: str
    ) -> UsageCostPreview:
        self._projects.get(project_id)
        log = self._site_logs.get_raw_log(project_id, site_log_id)
        if log.project_id != project_id:
            raise NotFoundError("施工日志不存在")
        usage = self._trace.usage_trace(project_id, log.id, usage_record_id)
        return self._usage_preview(
            project_id,
            log,
            usage,
            self._records.list_by_usage(project_id, usage_record_id),
            self._records.list_reversals(project_id),
        )

    # -- 汇总 --------------------------------------------------------------

    def project_summary(self, project_id: str) -> MaterialCostSummary:
        self._projects.get(project_id)
        traces = self._all_usages(project_id)
        records = self._records.list_all(project_id)
        reversals = self._records.list_reversals(project_id)
        totals = self._totals(project_id, traces, records, reversals)
        by_material = [
            self._material_row(project_id, key, group, records, reversals)
            for key, group in sorted(
                self._group(traces, lambda item: item.material_id or "").items()
            )
        ]
        by_category_groups = self._group(
            traces, lambda item: self._material_category(project_id, item.material_id)
        )
        return MaterialCostSummary(
            **totals.model_dump(),
            by_wbs=self._rows(
                self._group(traces, lambda item: item.wbs_task_id or ""),
                lambda key, group: self._wbs_row(project_id, key, group, records, reversals),
            ),
            by_category=self._rows(
                by_category_groups,
                lambda key, group: self._category_row(project_id, key, group, records, reversals),
            ),
            by_material=by_material,
            pending_rows=[
                row
                for row in by_material
                if row.allocated_amount == ZERO_MONEY and row.pending_quantity > ZERO_QUANTITY
            ],
        )

    def project_detail(self, project_id: str) -> MaterialCostDetail:
        return MaterialCostDetail(
            summary=self.project_summary(project_id),
            records=self._records.list_all(project_id),
            reversals=self._records.list_reversals(project_id),
        )

    def wbs_summary(self, project_id: str, wbs_task_id: str) -> WbsMaterialCost:
        self._projects.get(project_id)
        task = self._wbs.get_raw(project_id, wbs_task_id)
        records = self._records.list_all(project_id)
        reversals = self._records.list_reversals(project_id)
        traces = [
            item for item in self._all_usages(project_id) if item.wbs_task_id == wbs_task_id
        ]
        rows = self._rows(
            self._group(traces, lambda item: item.material_id or ""),
            lambda key, group: self._material_row(project_id, key, group, records, reversals),
        )
        return WbsMaterialCost(
            wbs_task_id=task.id,
            wbs_task_code=task.code,
            wbs_task_name=task.name,
            rows=rows,
            allocated_amount=sum((row.allocated_amount for row in rows), ZERO_MONEY),
            allocated_quantity=sum((row.allocated_quantity for row in rows), ZERO_QUANTITY),
            reversed_amount=sum((row.reversed_amount for row in rows), ZERO_MONEY),
            reversed_quantity=sum((row.reversed_quantity for row in rows), ZERO_QUANTITY),
            reversal_count=sum(row.reversal_count for row in rows),
            verified_quantity=sum((row.verified_quantity for row in rows), ZERO_QUANTITY),
            invalid_source_quantity=sum(
                (row.invalid_source_quantity for row in rows), ZERO_QUANTITY
            ),
            uncovered_quantity=sum((row.uncovered_quantity for row in rows), ZERO_QUANTITY),
            pending_quantity=sum((row.pending_quantity for row in rows), ZERO_QUANTITY),
            unverifiable_quantity=sum(
                (row.unverifiable_quantity for row in rows), ZERO_QUANTITY
            ),
            pending_amount=sum((row.pending_amount for row in rows), ZERO_MONEY),
            allocation_count=sum(row.allocation_count for row in rows),
        )

    def list_records(self, project_id: str) -> list[MaterialCostAllocationRecord]:
        self._projects.get(project_id)
        return self._records.list_all(project_id)

    def list_reversals(self, project_id: str) -> list[MaterialCostReversalRecord]:
        self._projects.get(project_id)
        return self._records.list_reversals(project_id)

    # -- 预览实现 ----------------------------------------------------------

    def _usage_preview(
        self,
        project_id: str,
        log: SiteLog,
        usage: UsageTrace,
        records: list[MaterialCostAllocationRecord],
        reversals: list[MaterialCostReversalRecord],
    ) -> UsageCostPreview:
        material = self._material(project_id, usage.material_id)
        links = usage.links
        by_original_reversal: dict[str, list[MaterialCostReversalRecord]] = {}
        for rev in reversals:
            by_original_reversal.setdefault(rev.original_allocation_id, []).append(rev)
        sources: list[SourceLine] = []
        for link in links:
            priced = self._pricer.price(project_id, usage, link.movement_id)
            by_allocation: dict[str, list[MaterialCostAllocationRecord]] = {}
            for item in records:
                if item.movement_id == link.movement_id:
                    by_allocation.setdefault(item.allocation_id, []).append(item)
            if not link.sources:
                sources.append(
                    SourceLine(
                        allocation_id="",
                        movement_id=link.movement_id,
                        inbound_movement_id="",
                        receipt_id="",
                        allocated_quantity=link.linked_quantity,
                        verified_quantity=ZERO_QUANTITY,
                        status="unallocated",
                        traceable=False,
                        amount_status="amount_unverifiable",
                        untraceable_reason=REASON_NO_ALLOCATION,
                        amount_unverifiable_reason=REASON_NO_ALLOCATION,
                    )
                )
                continue
            for source in link.sources:
                priced_source = priced.get(source.allocation_id)
                basis = priced_source if isinstance(priced_source, SourcePrice) else None
                reason = (
                    ""
                    if basis is not None
                    else (
                        str(priced_source)
                        if priced_source is not None
                        else (source.untraceable_reason or PRICE_SOURCE_MISSING)
                    )
                )
                verified = (
                    _quantize_quantity(min(link.linked_quantity, source.allocated_quantity))
                    if source.traceable
                    else ZERO_QUANTITY
                )
                already = _quantize_quantity(
                    sum(
                        (
                            item.quantity
                            for item in by_allocation.get(source.allocation_id, [])
                        ),
                        ZERO_QUANTITY,
                    )
                )
                source_records = by_allocation.get(source.allocation_id, [])
                history = _history_lines(source_records, by_original_reversal)
                reversed_qty = _quantize_quantity(
                    sum((item.reversed_quantity for item in history), ZERO_QUANTITY)
                )
                reversed_amount = sum((item.reversed_amount for item in history), ZERO_MONEY)
                net_allocated = _quantize_quantity(already - reversed_qty)
                remaining = _quantize_quantity(max(verified - net_allocated, ZERO_QUANTITY))
                remaining_amount = sum((item.remaining_amount for item in history), ZERO_MONEY)
                sources.append(
                    SourceLine(
                        allocation_id=source.allocation_id,
                        movement_id=link.movement_id,
                        inbound_movement_id=source.inbound_movement_id,
                        receipt_id=source.receipt_id,
                        order_id=basis.order_id if basis else "",
                        order_code=basis.order_code if basis else "",
                        order_line_id=basis.order_line_id if basis else "",
                        procurement_receipt_id=(
                            basis.procurement_receipt_id if basis else ""
                        ),
                        allocated_quantity=source.allocated_quantity,
                        verified_quantity=verified,
                        already_allocated_quantity=net_allocated,
                        remaining_quantity=remaining,
                        reversed_quantity=reversed_qty,
                        reversed_amount=reversed_amount,
                        remaining_amount=remaining_amount if history else None,
                        status=source.status,
                        traceable=source.traceable,
                        amount_status="verifiable" if basis is not None else "amount_unverifiable",
                        untraceable_reason=source.untraceable_reason,
                        amount_unverifiable_reason=reason,
                        price_source=PRICE_SOURCE_PROCUREMENT if basis else "",
                        unit_price=basis.unit_price if basis else None,
                        tax_rate=basis.tax_rate if basis else None,
                        preview_amount=(
                            tax_inclusive_amount(remaining, basis.unit_price, basis.tax_rate)
                            if basis is not None and remaining > ZERO_QUANTITY
                            else None
                        ),
                        records=source_records,
                        history=history,
                    )
                )

        verified_total = _quantize_quantity(
            sum((item.verified_quantity for item in sources), ZERO_QUANTITY)
        )
        already_total = _quantize_quantity(
            sum((item.already_allocated_quantity for item in sources), ZERO_QUANTITY)
        )
        reversed_total = _quantize_quantity(
            sum((item.reversed_quantity for item in sources), ZERO_QUANTITY)
        )
        reversed_amount_total = sum((item.reversed_amount for item in sources), ZERO_MONEY)
        remaining_total = _quantize_quantity(
            sum((item.remaining_quantity for item in sources), ZERO_QUANTITY)
        )
        unverifiable_quantity = _quantize_quantity(
            sum(
                (
                    item.remaining_quantity
                    for item in sources
                    if item.amount_status == "amount_unverifiable"
                ),
                ZERO_QUANTITY,
            )
        )
        preview_amount = sum(
            (item.preview_amount for item in sources if item.preview_amount is not None),
            ZERO_MONEY,
        )
        amount_status: AmountStatus = (
            "verifiable"
            if any(item.amount_status == "verifiable" for item in sources)
            else "amount_unverifiable"
        )
        unverifiable_reasons = list(
            dict.fromkeys(
                item.amount_unverifiable_reason
                for item in sources
                if item.amount_status == "amount_unverifiable" and item.amount_unverifiable_reason
            )
        )
        reasons: list[str] = []
        if not usage.material_id:
            reasons.append(REASON_NO_MATERIAL)
        if not links:
            reasons.append(REASON_NO_LINK)
        elif all(not link.sources for link in links):
            reasons.append(REASON_NO_ALLOCATION)
        invalid = _quantize_quantity(
            sum((item.invalid_allocated_quantity for item in links), ZERO_QUANTITY)
        )
        uncovered = _quantize_quantity(
            sum(
                (max(item.uncovered_quantity, ZERO_QUANTITY) for item in links),
                ZERO_QUANTITY,
            )
        )
        if invalid > ZERO_QUANTITY:
            reasons.append(REASON_PARTIAL_INVALID)
        if uncovered > ZERO_QUANTITY:
            reasons.append(REASON_UNCOVERED)
        reasons.extend(unverifiable_reasons)

        status = self._status(links, verified_total, already_total, amount_status)
        if status == "allocated":
            reasons.append(REASON_ALREADY_ALLOCATED)
        unallocated_issue = _quantize_quantity(
            sum((item.linked_quantity for item in links if not item.sources), ZERO_QUANTITY)
        )
        registered = usage.used_quantity
        issued = usage.issued_quantity
        return UsageCostPreview(
            site_log_id=log.id,
            log_no=log.log_no,
            log_date=log.log_date.isoformat(),
            usage_record_id=usage.usage_record_id,
            material_id=usage.material_id or "",
            material_code=usage.material_code,
            material_name=usage.material_name,
            specification=usage.specification,
            unit=usage.unit,
            category_id=material.category_id if material else "",
            category_name=(
                self._category_name(project_id, material.category_id) if material else ""
            ),
            wbs_task_id=usage.wbs_task_id,
            registered_quantity=registered,
            issued_quantity=issued,
            traceable_quantity=_quantize_quantity(
                sum((item.valid_allocated_quantity for item in links), ZERO_QUANTITY)
            ),
            verified_quantity=verified_total,
            invalid_source_quantity=invalid,
            uncovered_quantity=uncovered,
            uncovered_issue_quantity=unallocated_issue,
            blocked_quantity=_quantize_quantity(min(issued, unallocated_issue)),
            registered_unlinked_quantity=(
                _quantize_quantity(max(registered - issued, ZERO_QUANTITY))
                if registered is not None
                else ZERO_QUANTITY
            ),
            already_allocated_quantity=already_total,
            remaining_allocatable_quantity=remaining_total,
            reversed_quantity=reversed_total,
            reversed_amount=reversed_amount_total,
            amount_status=amount_status,
            preview_amount=preview_amount if preview_amount > ZERO_MONEY else None,
            amount_unverifiable_quantity=unverifiable_quantity,
            amount_unverifiable_reason="；".join(unverifiable_reasons),
            status=status,
            reasons=reasons,
            sources=sources,
        )

    def _status(
        self,
        links: list[UsageLinkTrace],
        verified: Decimal,
        allocated: Decimal,
        amount_status: AmountStatus,
    ) -> AllocationStatus:
        if not links:
            return "not_allocatable"
        if not any(link.sources for link in links):
            return "blocked"
        if verified <= ZERO_QUANTITY:
            return "not_allocatable"
        if allocated >= verified:
            return "allocated"
        if amount_status == "verifiable":
            return "partial"
        return "not_allocatable"

    # -- 汇总实现 ----------------------------------------------------------

    def _all_usages(self, project_id: str) -> list[UsageTrace]:
        usages: list[UsageTrace] = []
        for log in self._site_logs.list_raw_logs(project_id):
            usages.extend(self._trace.site_log_trace(project_id, log.id).usages)
        return usages

    def _totals(
        self,
        project_id: str,
        traces: list[UsageTrace],
        records: list[MaterialCostAllocationRecord],
        reversals: list[MaterialCostReversalRecord],
    ) -> MaterialCostTotals:
        links = [item for trace in traces for item in trace.links]
        sources = [item for link in links for item in link.sources]
        priced_count = sum(
            1
            for trace in traces
            for link in trace.links
            for value in self._pricer.price(project_id, trace, link.movement_id).values()
            if isinstance(value, SourcePrice)
        )
        subject = next(
            (
                item
                for item in self._costs.list_subjects(project_id, include_inactive=True)
                if item.code == MATERIAL_SUBJECT_CODE
            ),
            None,
        )
        cost_summary = self._costs.summary(project_id)
        return MaterialCostTotals(
            project_id=project_id,
            currency=cost_summary.currency,
            allocated_amount=sum((item.amount for item in records), ZERO_MONEY)
            - sum((item.amount for item in reversals), ZERO_MONEY),
            allocated_quantity=_quantize_quantity(
                sum((item.quantity for item in records), ZERO_QUANTITY)
                - sum((item.quantity for item in reversals), ZERO_QUANTITY)
            ),
            reversed_amount=sum((item.amount for item in reversals), ZERO_MONEY),
            reversed_quantity=_quantize_quantity(
                sum((item.quantity for item in reversals), ZERO_QUANTITY)
            ),
            reversal_count=len(reversals),
            allocation_count=len(records),
            verified_quantity=_quantize_quantity(
                sum((item.valid_allocated_quantity for item in links), ZERO_QUANTITY)
            ),
            invalid_source_quantity=_quantize_quantity(
                sum((item.invalid_allocated_quantity for item in links), ZERO_QUANTITY)
            ),
            uncovered_quantity=_quantize_quantity(
                sum(
                    (max(item.uncovered_quantity, ZERO_QUANTITY) for item in links),
                    ZERO_QUANTITY,
                )
            ),
            registered_quantity=_quantize_quantity(
                sum(
                    (item.used_quantity for item in traces if item.used_quantity is not None),
                    ZERO_QUANTITY,
                )
            ),
            pending_quantity=_quantize_quantity(
                sum((_pending(item) for item in links), ZERO_QUANTITY)
            ),
            unverifiable_quantity=_quantize_quantity(
                sum((item.linked_quantity for item in links if not item.sources), ZERO_QUANTITY)
            ),
            amount_unverifiable_quantity=_quantize_quantity(
                sum(
                    (source.allocated_quantity for source in sources if not source.traceable),
                    ZERO_QUANTITY,
                )
            ),
            blocked_usage_count=sum(
                1 for item in traces if item.links and all(not link.sources for link in item.links)
            ),
            pending_usage_count=sum(
                1 for item in traces if any(_pending(link) > ZERO_QUANTITY for link in item.links)
            ),
            amount_unverifiable_source_count=len(sources) - priced_count,
            subject_id=subject.id if subject else "",
            subject_code=subject.code if subject else MATERIAL_SUBJECT_CODE,
            subject_name=subject.name if subject else "材料费",
            budget_amount=cost_summary.budget_total,
            contract_amount=cost_summary.contract_current_total,
            confirmed_expense_amount=cost_summary.confirmed_expense_total,
        )

    def _material_row(
        self,
        project_id: str,
        key: str,
        group: list[UsageTrace],
        records: list[MaterialCostAllocationRecord],
        reversals: list[MaterialCostReversalRecord],
    ) -> CostRow:
        material = self._material(project_id, key)
        first = group[0] if group else None
        matched = [item for item in records if item.material_id == key]
        matched_ids = {item.id for item in matched}
        return self._row(
            key,
            material.code if material else (first.material_code if first else ""),
            material.name if material else (first.material_name if first else ""),
            first.unit if first else "",
            group,
            matched,
            [item for item in reversals if item.original_allocation_id in matched_ids],
            category_id=material.category_id if material else "",
            category_name=(
                self._category_name(project_id, material.category_id) if material else ""
            ),
        )

    def _category_row(
        self,
        project_id: str,
        key: str,
        group: list[UsageTrace],
        records: list[MaterialCostAllocationRecord],
        reversals: list[MaterialCostReversalRecord],
    ) -> CostRow:
        matched = [item for item in records if item.category_id == key]
        matched_ids = {item.id for item in matched}
        return self._row(
            key,
            "",
            self._category_name(project_id, key),
            "",
            group,
            matched,
            [item for item in reversals if item.original_allocation_id in matched_ids],
            category_id=key,
            category_name=self._category_name(project_id, key),
        )

    def _wbs_row(
        self,
        project_id: str,
        key: str,
        group: list[UsageTrace],
        records: list[MaterialCostAllocationRecord],
        reversals: list[MaterialCostReversalRecord],
    ) -> CostRow:
        code, name = "", ""
        if key:
            try:
                task = self._wbs.get_raw(project_id, key)
            except NotFoundError:
                task = None
            if task is not None:
                code, name = task.code, task.name
        matched = [item for item in records if item.wbs_task_id == key]
        matched_ids = {item.id for item in matched}
        return self._row(
            key,
            code,
            name,
            "",
            group,
            matched,
            [item for item in reversals if item.original_allocation_id in matched_ids],
            wbs_task_id=key or None,
            wbs_task_code=code,
            wbs_task_name=name,
        )

    def _row(
        self,
        key: str,
        code: str,
        name: str,
        unit: str,
        group: list[UsageTrace],
        matched: list[MaterialCostAllocationRecord],
        matched_reversals: list[MaterialCostReversalRecord],
        *,
        category_id: str = "",
        category_name: str = "",
        wbs_task_id: str | None = None,
        wbs_task_code: str = "",
        wbs_task_name: str = "",
    ) -> CostRow:
        links = [item for trace in group for item in trace.links]
        return CostRow(
            key=key,
            code=code,
            name=name,
            unit=unit,
            category_id=category_id,
            category_name=category_name,
            wbs_task_id=wbs_task_id,
            wbs_task_code=wbs_task_code,
            wbs_task_name=wbs_task_name,
            allocated_amount=sum((item.amount for item in matched), ZERO_MONEY)
            - sum((item.amount for item in matched_reversals), ZERO_MONEY),
            allocated_quantity=_quantize_quantity(
                sum((item.quantity for item in matched), ZERO_QUANTITY)
                - sum((item.quantity for item in matched_reversals), ZERO_QUANTITY)
            ),
            reversed_amount=sum((item.amount for item in matched_reversals), ZERO_MONEY),
            reversed_quantity=_quantize_quantity(
                sum((item.quantity for item in matched_reversals), ZERO_QUANTITY)
            ),
            reversal_count=len(matched_reversals),
            verified_quantity=_quantize_quantity(
                sum((item.valid_allocated_quantity for item in links), ZERO_QUANTITY)
            ),
            invalid_source_quantity=_quantize_quantity(
                sum((item.invalid_allocated_quantity for item in links), ZERO_QUANTITY)
            ),
            uncovered_quantity=_quantize_quantity(
                sum(
                    (max(item.uncovered_quantity, ZERO_QUANTITY) for item in links),
                    ZERO_QUANTITY,
                )
            ),
            pending_quantity=_quantize_quantity(
                sum((_pending(item) for item in links), ZERO_QUANTITY)
            ),
            unverifiable_quantity=_quantize_quantity(
                sum((item.linked_quantity for item in links if not item.sources), ZERO_QUANTITY)
            ),
            allocation_count=len(matched),
        )

    def _group(
        self,
        traces: list[UsageTrace],
        key_of: Callable[[UsageTrace], str],
    ) -> dict[str, list[UsageTrace]]:
        grouped: dict[str, list[UsageTrace]] = {}
        for trace in traces:
            grouped.setdefault(key_of(trace), []).append(trace)
        return grouped

    def _rows(
        self,
        grouped: dict[str, list[UsageTrace]],
        build: Callable[[str, list[UsageTrace]], CostRow],
    ) -> list[CostRow]:
        return [build(key, group) for key, group in sorted(grouped.items())]

    def _material(self, project_id: str, material_id: str | None) -> Material | None:
        if not material_id:
            return None
        try:
            return self._materials.get_material(project_id, material_id)
        except NotFoundError:
            return None

    def _material_category(self, project_id: str, material_id: str | None) -> str:
        material = self._material(project_id, material_id)
        return material.category_id if material else ""

    def _category_name(self, project_id: str, category_id: str) -> str:
        if not category_id:
            return ""
        try:
            return self._materials.get_category(project_id, category_id).name
        except NotFoundError:
            return ""


def _history_lines(
    records: list[MaterialCostAllocationRecord],
    by_original_reversal: dict[str, list[MaterialCostReversalRecord]],
) -> list[AllocationHistoryLine]:
    """来源分配下的不可变原归集记录与其全部冲正明细及净额。"""
    lines: list[AllocationHistoryLine] = []
    for record in records:
        reversals = by_original_reversal.get(record.id, [])
        reversed_qty = _quantize_quantity(
            sum((item.quantity for item in reversals), ZERO_QUANTITY)
        )
        reversed_amount = sum((item.amount for item in reversals), ZERO_MONEY)
        lines.append(
            AllocationHistoryLine(
                record=record,
                reversed_quantity=reversed_qty,
                reversed_amount=reversed_amount,
                remaining_quantity=_quantize_quantity(record.quantity - reversed_qty),
                remaining_amount=record.amount - reversed_amount,
                reversals=reversals,
            )
        )
    return lines


def _pending(link: UsageLinkTrace) -> Decimal:
    """可核实但尚未归集的数量：已关联出库数量中超出有效来源分配的部分。"""
    if not link.traceable:
        return ZERO_QUANTITY
    remaining = link.linked_quantity - link.valid_allocated_quantity
    return _quantize_quantity(max(remaining, ZERO_QUANTITY))
