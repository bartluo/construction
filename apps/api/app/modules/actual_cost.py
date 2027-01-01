"""WBS 项目实际成本综合树（P1-INTEGRATION-023 / 043）。

把已经建立的三类**实际**成本按同一项目的 WBS 任务层级统一呈现：

* 材料实际消耗成本：P1-INTEGRATION-018 归集记录（含 P1-INTEGRATION-019 冲正）后的净额，
  即 ``Σ 归集记录金额 − Σ 冲正记录金额``；
* 人工费实际成本：P1-INTEGRATION-021 有效分摊记录（``source_changed=false``）金额合计；
* 专业分包费实际成本（P1-INTEGRATION-043）：成本模块中专业分包费科目（``subject_type
  == "subcontract"``）且 ``status == "confirmed"`` 的成本支出最终有效金额（``amount``，
  更正后即更正后金额），按 ``spent_on`` 归月；draft、cancelled 与其他科目一律不计入。

综合实际成本 = 材料实际成本 + 人工实际成本 + 已确认专业分包费。成本支出本身没有 WBS 字段，
专业分包费的 WBS 归属只来自用户在 P1-INTEGRATION-044 显式提交的归集记录
（``app.modules.subcontract_wbs_allocation``）：有效归集记录指向本项目 WBS 任务时计入该任务
节点，没有有效归集记录时保留为项目级「WBS 未分配专业分包费」。不猜测、不推断、不自动分摊。

业务口径（与代码一致）：

* 所有金额使用 Decimal，两位小数 ROUND_HALF_UP；不使用浮点数累计。
* 材料金额只取已有归集记录的金额，不重新计价、不重新核实来源；来源不可核实的材料
  数量没有归集记录，因此不产生金额，也不按 0 元虚构入账。
* 冲正记录按其原归集记录归属的 WBS 任务扣减（冲正记录本身携带原任务 ID 快照）。
* ``source_changed=true`` 的人工费分摊记录不计入有效成本，只保留在明细中。
* 材料归集记录没有 WBS 任务 ID 时，不猜测、不分配到根任务、不丢弃，单列为
  「WBS 未分配材料成本」，不计入任何任务节点。
* 项目总额直接由三类记录的净额得出，**不**对各节点合计求和，避免父子重复累计。
* 不把材料预算、合同金额、采购金额计入实际成本；成本支出只有专业分包费科目且已确认的金额
  计入专业分包费，其他科目（人工费成本支出、材料费成本支出等）仍不按支出金额计入，避免与
  材料归集、人工费分摊重复累计。

边界：只读查询，不写任何上游仓储；数据仅保存在进程内存，不连接数据库，不含 ORM
或迁移；不生成付款、发票、结算申请或支付记录。
"""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Callable
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Literal, Protocol

from pydantic import BaseModel, Field

from app.core.exceptions import (
    BusinessRuleError,
    DependencyUnavailableError,
    NotFoundError,
)
from app.modules.cost import (
    BUDGET_STATUS_LABELS,
    NEAR_LIMIT_PERCENT,
    OVER_PERCENT,
    AlertLevel,
    Budget,
    CostSummary,
)
from app.modules.labor_cost_allocation import LaborCostAllocationRecord
from app.modules.material_cost_allocation import (
    MaterialCostAllocationRecord,
    MaterialCostReversalRecord,
)
from app.modules.projects import ProjectRepository
from app.modules.subcontract_wbs_allocation import STATUS_LABELS as ALLOCATION_STATUS_LABELS
from app.modules.wbs import TaskRepository, WbsTask
from app.modules.wbs_tree import wbs_hierarchy

ZERO = Decimal("0.00")
CENT = Decimal("0.01")

RecordStatus = Literal["valid", "source_changed"]
# 专业分包费科目类型（成本模块 SubjectType.subcontract），不按科目名称推断
SUBCONTRACT_SUBJECT_TYPE = "subcontract"

TOTAL_RULE = (
    "项目综合实际成本总额 = 材料实际成本净额 + 有效人工费实际成本 + 已确认专业分包费，"
    "三者互不重叠，均直接来自业务记录，不对树中各节点合计求和。"
    "节点口径：直接成本 = 直接归属该任务的"
    "记录净额；后代成本 = 全部后代任务净额合计（不含本任务直接成本）；含下级合计 = 直接成本"
    " + 后代成本。三者不可相加；叶子任务后代成本为 0，无成本任务返回 0.00。"
)
MATERIAL_RULE = (
    "材料实际成本按材料成本归集记录金额减去冲正记录金额计算净额，与项目材料成本汇总"
    "（GET /projects/{project_id}/material-costs）口径一致；冲正金额按其原归集记录的 WBS 任务"
    "扣减。来源不可核实的材料数量没有归集记录，不产生金额，也不按 0 元计入。材料预算、合同"
    "金额与采购金额不属于实际成本，不计入。"
)
LABOR_RULE = (
    "人工费实际成本按人工费 WBS 分摊记录金额合计，仅统计 source_changed=false 的有效记录；"
    "来源已变更的记录保留在节点明细中但不计入成本。工资台账金额与人工费成本支出金额分属不同"
    "口径，不能与本口径相加。"
)
SUBCONTRACT_RULE = (
    "专业分包费实际成本取成本模块中科目类型为专业分包费（subject_type=subcontract）且状态为已确认"
    "（confirmed）的成本支出最终有效金额（Expense.amount；更正后即更正后金额，只统计一次），"
    "按成本支出业务日期 spent_on 归属月份；草稿（draft）、已取消（cancelled）、其他成本科目与"
    "其他项目的支出一律不计入。不另建分包成本确认、更正或取消状态机，完全复用成本模块既有流程。"
    "WBS 归属只来自用户显式提交且经项目归属校验的归集记录，不按合同名称、付款描述、分包单位名称"
    "或成本科目推断。"
)
UNALLOCATED_RULE = (
    "材料归集记录没有 WBS 任务 ID 时，按项目级实际成本保留在项目材料总额中，单列为"
    "「WBS 未分配材料成本」，不猜测所属任务、不自动分配到根任务，也不计入任何 WBS 节点。"
    "专业分包费只有存在有效显式归集记录时才计入对应 WBS 任务，否则按项目级实际成本保留，"
    "单列为「WBS 未分配专业分包费」，不猜测归属、不自动分摊，也不从项目综合实际成本中丢弃。"
    "WBS 已归集 + WBS 未归集始终等于项目已确认专业分包费总额。"
)
BOUNDARY = (
    "本查询只读，不创建、修改或删除任何材料归集记录、冲正记录、人工费分摊记录、"
    "成本支出或 WBS 计划数据，不生成付款、发票或结算记录，不修改成本支出状态，"
    "不生成 WBS 分摊，不修改 WBS 任务进度。数据仅保存在服务进程内存，"
    "重启后丢失；不连接数据库，不含 ORM 或迁移。"
)


def _money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def _money_quantity(value: Decimal) -> Decimal:
    """数量保留三位小数（与材料归集记录数量精度一致）。"""
    return value.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)


def _resolve_business_date(
    raw: Any,
) -> tuple[str, Literal["ok", "empty", "invalid"], str]:
    """解析业务日期（来源支出 ``spent_on`` 的 ISO 文本）。

    返回 ``(business_date, status, note)``。来源缺失或日期不可解析时业务日期留空，
    不用当前日期或分摊登记日期补值，并给出可读原因。
    """
    if raw is None or (isinstance(raw, str) and raw.strip() == ""):
        return "", "empty", "来源支出日期缺失，业务日期不可用"
    text = str(raw).strip()
    try:
        parsed = date.fromisoformat(text[:10])
    except ValueError:
        return "", "invalid", f"来源支出日期不可解析（{text}），业务日期不可用"
    return parsed.isoformat(), "ok", ""


# ---------------------------------------------------------------------------
# 只读数据来源协议：直接复用现有材料成本仓储与人工费分摊仓储
# ---------------------------------------------------------------------------


class MaterialCostSource(Protocol):
    def list_all(self, project_id: str) -> list[MaterialCostAllocationRecord]: ...
    def list_reversals(self, project_id: str) -> list[MaterialCostReversalRecord]: ...


class LaborCostSource(Protocol):
    def list_records(
        self, project_id: str, *, expense_id: str | None = None, wbs_task_id: str | None = None
    ) -> list[LaborCostAllocationRecord]: ...


class SubcontractWbsSource(Protocol):
    """专业分包费显式 WBS 归集记录来源（P1-INTEGRATION-044），只读消费。"""

    def active_records(self, project_id: str) -> list[Any]: ...


# ---------------------------------------------------------------------------
# 明细与响应模型
# ---------------------------------------------------------------------------


class WbsMaterialCostLine(BaseModel):
    """节点直接材料成本明细：保留归集与冲正的完整来源凭据。"""

    allocation_id: str
    site_log_id: str
    log_no: str
    log_date: str
    usage_record_id: str
    movement_id: str
    allocation_source_id: str
    material_id: str
    material_code: str
    material_name: str
    specification: str
    unit: str
    category_name: str
    quantity: Decimal
    unit_price: Decimal
    tax_rate: Decimal
    amount: Decimal
    reversed_quantity: Decimal = ZERO
    reversed_amount: Decimal = ZERO
    net_amount: Decimal = ZERO
    price_source: str
    order_code: str
    order_line_id: str
    receipt_id: str
    procurement_receipt_id: str
    reversal_count: int = 0
    created_at: str


class WbsLaborCostLineOut(BaseModel):
    """节点直接人工费明细：保留成本支出与工资来源凭据及来源异常状态。"""

    allocation_id: str
    expense_id: str
    expense_code: str
    expense_name: str
    subject_code: str
    subject_name: str
    amount: Decimal
    note: str = ""
    wage_id: str | None = None
    wage_code: str | None = None
    labor_conversion_id: str | None = None
    status: RecordStatus = "valid"
    counted: bool = True
    source_changed_reason: str = ""
    created_at: str


class WbsSubcontractCostLineOut(BaseModel):
    """节点直接专业分包费明细：支出凭据 + 显式归集记录（044）。"""

    allocation_id: str
    expense_id: str
    expense_code: str
    expense_name: str
    subject_code: str
    subject_name: str
    amount: Decimal
    spent_on: str = ""
    payee: str = ""
    corrected: bool = False
    allocation_record_id: str
    allocation_operation: Literal["allocate", "reallocate"] = "allocate"
    created_at: str


class ActualCostNode(BaseModel):
    """一个 WBS 任务的综合实际成本节点（材料 + 人工费 + 专业分包费）。"""

    wbs_task_id: str
    wbs_task_code: str
    wbs_task_name: str
    parent_id: str | None = None
    level: int = 1
    # 材料费
    direct_material_cost: Decimal = ZERO
    descendant_material_cost: Decimal = ZERO
    total_material_cost: Decimal = ZERO
    direct_material_count: int = 0
    descendant_material_count: int = 0
    total_material_count: int = 0
    # 人工费
    direct_labor_cost: Decimal = ZERO
    descendant_labor_cost: Decimal = ZERO
    total_labor_cost: Decimal = ZERO
    direct_labor_count: int = 0
    descendant_labor_count: int = 0
    total_labor_count: int = 0
    # 专业分包费（P1-INTEGRATION-044：仅计入显式 WBS 归集的有效已确认支出）
    direct_subcontract_cost: Decimal = ZERO
    descendant_subcontract_cost: Decimal = ZERO
    total_subcontract_cost: Decimal = ZERO
    direct_subcontract_count: int = 0
    descendant_subcontract_count: int = 0
    total_subcontract_count: int = 0
    # 综合
    direct_actual_cost: Decimal = ZERO
    descendant_actual_cost: Decimal = ZERO
    total_actual_cost: Decimal = ZERO
    # 来源已变更（不计入有效成本）
    source_changed_labor_count: int = 0
    source_changed_labor_amount: Decimal = ZERO
    # 直接明细（仅本任务，不含后代）
    material_lines: list[WbsMaterialCostLine] = Field(default_factory=list)
    labor_lines: list[WbsLaborCostLineOut] = Field(default_factory=list)
    subcontract_lines: list[WbsSubcontractCostLineOut] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# WBS 节点综合实际成本明细穿透（P1-INTEGRATION-045）
# ---------------------------------------------------------------------------

BREAKDOWN_RULE = (
    "节点穿透明细只列出**直接归属**该 WBS 任务的三类成本来源记录：材料成本归集记录净额"
    "（归集金额 − 冲正金额）、有效人工费分摊记录（source_changed=false）金额、显式归集到该任务"
    "的已确认专业分包费支出最终有效金额。父节点的后代成本单独展示，不并入直接明细，"
    "避免父子重复累计。未归属任何 WBS 任务的项目级未分配成本不出现在节点明细中。"
    "无法可靠归属的成本不做自动分摊，也不虚构记录。"
)
BREAKDOWN_BOUNDARY = (
    "本查询只读，不创建、修改或删除材料归集、冲正、人工费分摊、成本支出或专业分包费归集记录，"
    "不确认成本、不生成付款/发票/结算，不修改 WBS 进度与施工日志。数据仅保存在服务进程内存。"
)

CostCategory = Literal["material", "labor", "subcontract"]

CATEGORY_LABELS: dict[str, str] = {
    "material": "材料费",
    "labor": "人工费",
    "subcontract": "专业分包费",
}


class WbsCostBreakdownLine(BaseModel):
    """穿透明细的统一行：保留各自业务来源标识，不把不同来源拼成虚构记录。"""

    category: CostCategory
    category_label: str
    business_date: str = ""
    # 业务日期是否可用于排序/核对：ok=正常，empty=来源未提供，invalid=不可解析
    business_date_status: Literal["ok", "empty", "invalid"] = "ok"
    # 分摊登记时间（人工费为人工费分摊记录 created_at；其他来源与业务日期一致时为登记时间）
    allocation_created_at: str | None = None
    source_code: str = ""
    source_name: str = ""
    amount: Decimal = ZERO
    valid_status: str = "valid"
    valid_status_label: str = "有效"
    counted: bool = True
    source_record_id: str = ""
    # 各来源自身的业务凭据（按来源类型只填充对应字段，空值表示该来源无此凭据）
    material_allocation_id: str | None = None
    material_reversed_amount: Decimal | None = None
    material_log_no: str | None = None
    labor_allocation_id: str | None = None
    labor_wage_id: str | None = None
    labor_conversion_id: str | None = None
    subcontract_allocation_record_id: str | None = None
    subcontract_expense_id: str | None = None
    subcontract_operation: str | None = None
    note: str = ""


class WbsCostBreakdownTotals(BaseModel):
    """节点金额核对：直接合计与后代汇总分开，不混入。"""

    direct_material_cost: Decimal = ZERO
    direct_labor_cost: Decimal = ZERO
    direct_subcontract_cost: Decimal = ZERO
    direct_actual_cost: Decimal = ZERO
    descendant_material_cost: Decimal = ZERO
    descendant_labor_cost: Decimal = ZERO
    descendant_subcontract_cost: Decimal = ZERO
    descendant_actual_cost: Decimal = ZERO
    total_material_cost: Decimal = ZERO
    total_labor_cost: Decimal = ZERO
    total_subcontract_cost: Decimal = ZERO
    total_actual_cost: Decimal = ZERO
    direct_line_count: int = 0
    # 直接明细分类金额之和是否等于直接实际成本合计（不修改任何原始金额，只做核对）
    direct_balanced: bool = True


class WbsCostSourceStatus(BaseModel):
    """单一成本来源的可用性；不可用时给出原因，不用 0 元冒充已核对成功。"""

    category: CostCategory
    category_label: str
    available: bool = True
    reason: str = ""
    line_count: int = 0


class WbsCostBreakdown(BaseModel):
    """一个 WBS 节点的综合实际成本穿透明细（材料 / 人工费 / 专业分包费）。"""

    project_id: str
    wbs_task_id: str
    wbs_task_code: str
    wbs_task_name: str
    parent_id: str | None = None
    level: int = 1
    totals: WbsCostBreakdownTotals = Field(default_factory=WbsCostBreakdownTotals)
    lines: list[WbsCostBreakdownLine] = Field(default_factory=list)
    sources: list[WbsCostSourceStatus] = Field(default_factory=list)
    descendants: list[ActualCostNode] = Field(default_factory=list)
    project_material_cost: Decimal = ZERO
    project_labor_cost: Decimal = ZERO
    project_subcontract_cost: Decimal = ZERO
    project_actual_cost: Decimal = ZERO
    project_wbs_allocated_cost: Decimal = ZERO
    project_wbs_unallocated_cost: Decimal = ZERO
    project_consistent: bool = True
    rule: str = BREAKDOWN_RULE
    boundary: str = BREAKDOWN_BOUNDARY


# ---------------------------------------------------------------------------
# 项目级 WBS 未分配实际成本明细穿透（P1-INTEGRATION-047）
# ---------------------------------------------------------------------------

UNALLOCATED_BREAKDOWN_RULE = (
    "项目级未分配实际成本明细只列出**没有有效 WBS 任务归属**的三类来源记录："
    "材料成本归集净额（归集金额 − 冲正金额，按净额计入）、有效人工费分摊记录"
    "（source_changed=false）金额、已确认专业分包费支出最终有效金额。"
    "有有效 WBS 归集的记录不进入未分配列表；未分配成本不做自动分摊，也不虚构归属。"
    "人工费 source_changed=true 的记录保留可追溯信息但单独披露，不计入有效未分配金额。"
)
UNALLOCATED_BREAKDOWN_BOUNDARY = (
    "本查询只读，不创建、修改或删除材料归集、冲正、人工费分摊、成本支出或专业分包费归集记录，"
    "不自动分配或补齐 WBS 归属，不确认成本、不生成付款/发票/结算。数据仅保存在服务进程内存。"
)

UnallocatedCategory = Literal["material", "labor", "subcontract"]
UNALLOCATED_CATEGORY_LABELS: dict[str, str] = {
    "material": "材料费",
    "labor": "人工费",
    "subcontract": "专业分包费",
}

# 稳定的未分配原因代码
UnallocatedReasonCode = Literal[
    "NO_WBS_ALLOCATION",
    "WBS_ALLOCATION_REMOVED",
    "WBS_ALLOCATION_INVALID",
    "SOURCE_CHANGED",
]
UNALLOCATED_REASON_LABELS: dict[str, str] = {
    "NO_WBS_ALLOCATION": "从未建立 WBS 归集关系",
    "WBS_ALLOCATION_REMOVED": "原 WBS 归集关系已撤销或失效",
    "WBS_ALLOCATION_INVALID": "WBS 归集关系不满足当前项目或有效性约束",
    "SOURCE_CHANGED": "来源已变化，保留记录但不计入有效成本",
}


class UnallocatedCostLine(BaseModel):
    """未分配成本明细的统一行：保留各自真实业务凭据，不拼接虚构来源记录。"""

    category: UnallocatedCategory
    category_label: str
    business_date: str = ""
    business_date_status: Literal["ok", "empty", "invalid"] = "ok"
    allocation_created_at: str | None = None
    source_code: str = ""
    source_name: str = ""
    amount: Decimal = ZERO
    valid_status: str = "valid"
    valid_status_label: str = "有效"
    counted: bool = True
    source_record_id: str = ""
    unallocated_reason: str = ""
    unallocated_reason_label: str = ""
    # 材料凭据
    material_allocation_id: str | None = None
    material_log_no: str | None = None
    material_log_date: str | None = None
    material_code: str | None = None
    material_name: str | None = None
    material_specification: str | None = None
    material_quantity: Decimal | None = None
    material_reversed_amount: Decimal | None = None
    # 人工费凭据
    labor_allocation_id: str | None = None
    labor_expense_id: str | None = None
    labor_expense_code: str | None = None
    labor_expense_name: str | None = None
    labor_wage_id: str | None = None
    labor_conversion_id: str | None = None
    labor_source_changed: bool = False
    # 专业分包费凭据
    subcontract_expense_id: str | None = None
    subcontract_expense_code: str | None = None
    subcontract_expense_name: str | None = None
    subcontract_payee: str | None = None
    subcontract_allocation_status: str | None = None
    note: str = ""


class UnallocatedCategorySummary(BaseModel):
    """单一来源的未分配汇总与核对。"""

    category: UnallocatedCategory
    category_label: str
    available: bool = True
    reason: str = ""
    unallocated_cost: Decimal = ZERO
    unallocated_count: int = 0
    project_cost: Decimal = ZERO
    allocated_cost: Decimal = ZERO
    conserved: bool = True
    # 来源已变更（仅人工费）：单独披露，不计入有效未分配金额
    source_changed_cost: Decimal = ZERO
    source_changed_count: int = 0


class UnallocatedCostBreakdown(BaseModel):
    """项目级 WBS 未分配实际成本明细穿透（材料 / 人工费 / 专业分包费）。"""

    project_id: str
    categories: list[UnallocatedCategorySummary] = Field(default_factory=list)
    lines: list[UnallocatedCostLine] = Field(default_factory=list)
    project_material_cost: Decimal = ZERO
    project_labor_cost: Decimal = ZERO
    project_subcontract_cost: Decimal = ZERO
    project_actual_cost: Decimal = ZERO
    project_wbs_allocated_cost: Decimal = ZERO
    project_wbs_unallocated_cost: Decimal = ZERO
    project_consistent: bool = True
    source_changed_labor_cost: Decimal = ZERO
    source_changed_labor_count: int = 0
    rule: str = UNALLOCATED_BREAKDOWN_RULE
    boundary: str = UNALLOCATED_BREAKDOWN_BOUNDARY


# ---------------------------------------------------------------------------
# 项目实际成本综合明细台账（P1-INTEGRATION-048）
# ---------------------------------------------------------------------------

LEDGER_RULE = (
    "项目实际成本综合明细台账统一展示材料费、人工费、专业分包费三类实际成本来源："
    "材料按归集净额（归集金额 − 冲正金额，业务日期取施工日志 log_date）；"
    "人工费按分摊记录金额（业务日期取来源支出 spent_on，登记时间取 allocation_created_at，"
    "source_changed=true 保留但不计入有效成本）；专业分包费仅统计已确认（confirmed）的"
    "subcontract 科目支出（业务日期取 spent_on）。有有效 WBS 任务归属标记为已分配，否则为未分配；"
    "不做自动分摊、不推断归属、不修改任何上游业务数据。"
)
LEDGER_BOUNDARY = (
    "本台账为只读综合查询，不创建、修改或删除材料归集、冲正、人工费分摊、成本支出或专业分包费"
    "归集记录，不自动分配、不确认成本、不生成付款/发票/结算。数据仅保存在服务进程内存。"
)

LedgerCategory = Literal["material", "labor", "subcontract"]
AllocationStatus = Literal["allocated", "unallocated"]
LedgerValidStatus = Literal["valid", "source_changed", "reversed", "corrected"]
LEDGER_CATEGORY_LABELS: dict[str, str] = {
    "material": "材料费",
    "labor": "人工费",
    "subcontract": "专业分包费",
}
LEDGER_ALLOCATION_STATUS_LABELS: dict[str, str] = {
    "allocated": "已分配",
    "unallocated": "未分配",
}
LEDGER_VALID_STATUS_LABELS: dict[str, str] = {
    "valid": "有效",
    "source_changed": "来源已变更",
    "reversed": "已冲正",
    "corrected": "已更正",
}


class ProjectCostLedgerLine(BaseModel):
    """综合台账统一明细行：保留三类来源各自的真实凭据，不拼接虚构来源记录。"""

    category: LedgerCategory
    category_label: str
    business_date: str = ""
    business_date_status: Literal["ok", "empty", "invalid"] = "ok"
    allocation_created_at: str | None = None
    source_code: str = ""
    source_name: str = ""
    amount: Decimal = ZERO
    wbs_task_id: str | None = None
    wbs_task_code: str | None = None
    wbs_task_name: str | None = None
    allocation_status: AllocationStatus = "unallocated"
    allocation_status_label: str = ""
    valid_status: LedgerValidStatus = "valid"
    valid_status_label: str = ""
    counted: bool = True
    source_record_id: str = ""
    source_reference: str = ""
    note: str = ""
    # 材料凭据
    material_allocation_id: str | None = None
    material_log_no: str | None = None
    material_log_date: str | None = None
    material_code: str | None = None
    material_name: str | None = None
    material_specification: str | None = None
    material_quantity: Decimal | None = None
    material_reversed_amount: Decimal | None = None
    # 人工费凭据
    labor_allocation_id: str | None = None
    labor_expense_id: str | None = None
    labor_expense_code: str | None = None
    labor_expense_name: str | None = None
    labor_wage_id: str | None = None
    labor_conversion_id: str | None = None
    labor_source_changed: bool = False
    # 专业分包费凭据
    subcontract_expense_id: str | None = None
    subcontract_expense_code: str | None = None
    subcontract_expense_name: str | None = None
    subcontract_payee: str | None = None
    subcontract_allocation_record_id: str | None = None
    subcontract_allocation_operation: str | None = None


class LedgerCategorySummary(BaseModel):
    """单一来源的台账分类汇总与核对（始终基于完整数据，不受筛选与分页影响）。"""

    category: LedgerCategory
    category_label: str
    available: bool = True
    reason: str = ""
    project_cost: Decimal = ZERO
    allocated_cost: Decimal = ZERO
    unallocated_cost: Decimal = ZERO
    allocated_count: int = 0
    unallocated_count: int = 0
    source_changed_cost: Decimal = ZERO
    source_changed_count: int = 0
    line_count: int = 0
    conserved: bool = True


class ProjectCostLedger(BaseModel):
    """项目实际成本综合明细台账（P1-INTEGRATION-048）。"""
    project_id: str
    categories: list[LedgerCategorySummary] = Field(default_factory=list)
    lines: list[ProjectCostLedgerLine] = Field(default_factory=list)
    total_lines: int = 0
    page: int | None = None
    page_size: int | None = None
    project_material_cost: Decimal = ZERO
    project_labor_cost: Decimal = ZERO
    project_subcontract_cost: Decimal = ZERO
    project_actual_cost: Decimal = ZERO
    allocated_cost: Decimal = ZERO
    unallocated_cost: Decimal = ZERO
    source_changed_labor_cost: Decimal = ZERO
    source_changed_labor_count: int = 0
    reconciled: bool = True
    reconcile_message: str = ""
    rule: str = LEDGER_RULE
    boundary: str = LEDGER_BOUNDARY


# ---- 台账导出（P1-INTEGRATION-050）：只读、全量筛选结果、UTF-8 BOM CSV ----

LEDGER_EXPORT_MAX_ROWS = 20000
LEDGER_EXPORT_FILENAME_PREFIX = "project-cost-ledger"
LEDGER_EXPORT_COLUMNS: tuple[str, ...] = (
    "成本类别",
    "业务日期",
    "来源编号",
    "来源名称",
    "金额",
    "WBS任务编码",
    "WBS任务名称",
    "分配状态",
    "有效状态",
    "是否计入有效成本",
    "原始来源凭据",
    "来源记录ID",
)


class CostLedgerExport(BaseModel):
    """台账导出结果：全部符合筛选条件的明细 + 生成元信息（只读快照）。"""

    project_id: str
    generated_at: str = ""
    filters: dict[str, str] = Field(default_factory=dict)
    total_lines: int = 0
    lines: list[ProjectCostLedgerLine] = Field(default_factory=list)
    unavailable_categories: list[str] = Field(default_factory=list)


def ledger_export_csv(export: CostLedgerExport) -> bytes:
    """生成带 UTF-8 BOM 的 CSV 字节流，金额直接使用后端 Decimal 的两位小数字符串。

    文件顶部以 ``# `` 开头的元信息行标记项目标识、生成时间与当前筛选条件，
    随后是固定表头与明细行；Excel 可直接打开，中文不乱码。
    """
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow(["# 项目标识", export.project_id])
    writer.writerow(["# 生成时间", export.generated_at])
    writer.writerow(["# 筛选条件", _ledger_filter_text(export.filters)])
    writer.writerow(["# 导出记录数", str(export.total_lines)])
    writer.writerow(LEDGER_EXPORT_COLUMNS)
    for line in export.lines:
        writer.writerow(
            [
                line.category_label,
                line.business_date,
                line.source_code,
                line.source_name,
                f"{line.amount:.2f}",
                line.wbs_task_code or "",
                line.wbs_task_name or "",
                line.allocation_status_label,
                line.valid_status_label,
                "是" if line.counted else "否",
                line.source_reference,
                line.source_record_id,
            ]
        )
    return ("\ufeff" + buffer.getvalue()).encode("utf-8")


def _ledger_filter_text(filters: dict[str, str]) -> str:
    """把筛选条件渲染为人类可读文本（未设置项标注为「全部」）。"""
    labels = (
        ("category", "成本类别"),
        ("date_from", "业务日期起"),
        ("date_to", "业务日期止"),
        ("wbs_task_id", "WBS任务"),
        ("allocation_status", "分配状态"),
        ("valid_status", "有效状态"),
        ("keyword", "关键字"),
    )
    parts = [f"{label}={filters.get(key) or '全部'}" for key, label in labels]
    return "；".join(parts)


class ActualCostTree(BaseModel):
    """项目级 WBS 实际成本综合树。"""

    project_id: str
    project_material_cost: Decimal = ZERO
    project_labor_cost: Decimal = ZERO
    project_subcontract_cost: Decimal = ZERO
    project_actual_cost: Decimal = ZERO
    wbs_allocated_subcontract_cost: Decimal = ZERO
    wbs_unallocated_subcontract_cost: Decimal = ZERO
    wbs_unallocated_subcontract_count: int = 0
    wbs_allocated_subcontract_expense_count: int = 0
    confirmed_subcontract_expense_count: int = 0
    subcontract_conserved: bool = True
    wbs_allocated_material_cost: Decimal = ZERO
    wbs_unallocated_material_cost: Decimal = ZERO
    wbs_unallocated_material_count: int = 0
    wbs_allocated_labor_cost: Decimal = ZERO
    wbs_unallocated_labor_cost: Decimal = ZERO
    wbs_unallocated_labor_count: int = 0
    material_allocation_count: int = 0
    material_reversal_count: int = 0
    material_reversed_amount: Decimal = ZERO
    valid_labor_allocation_count: int = 0
    source_changed_labor_count: int = 0
    source_changed_labor_amount: Decimal = ZERO
    nodes: list[ActualCostNode] = Field(default_factory=list)
    total_rule: str = TOTAL_RULE
    material_rule: str = MATERIAL_RULE
    labor_rule: str = LABOR_RULE
    subcontract_rule: str = SUBCONTRACT_RULE
    unallocated_rule: str = UNALLOCATED_RULE
    boundary: str = BOUNDARY


# ---------------------------------------------------------------------------
# 项目预算与综合实际成本执行对比（P1-INTEGRATION-024）
# ---------------------------------------------------------------------------

BudgetStatus = Literal["no_budget", "zero_budget", "under_budget", "on_budget", "over_budget"]

COMPARISON_RULE = (
    "预算总额取现有成本模块项目汇总口径（CostRepository.summary().budget_total：同一项目全部已登记"
    "预算按同一币种合计，与成本工作台预算总额一致，含草稿状态预算）；综合实际成本取 "
    "P1-INTEGRATION-023 综合实际成本树的项目综合实际成本总额（材料净额 + 有效人工费 + 已确认"
    "专业分包费，P1-INTEGRATION-043），不对 WBS 节点合计求和。"
    "预算剩余 = 预算总额 - 综合实际成本；超预算金额 = max(综合实际成本 - 预算总额, 0)；"
    "执行率 = 综合实际成本 / 预算总额 × 100%，Decimal 计算，两位小数 ROUND_HALF_UP。"
    "预算为零或未编制时执行率返回 null，不伪造 0%。合同金额、采购金额不等于预算；成本支出只有"
    "已确认专业分包费计入综合实际成本，草稿与已取消支出不计入。"
)
BUDGET_BOUNDARY = (
    "本查询只读，不创建、修改或删除预算、成本支出、材料归集或人工费分摊记录，"
    "不把科目预算映射到 WBS 节点，不做币种换算。数据仅保存在服务进程内存，重启后丢失。"
)


class BudgetComparison(BaseModel):
    """项目预算与综合实际成本执行对比（只读）。"""

    project_id: str
    currency: str
    budget_status: BudgetStatus
    budget_status_label: str
    budget_total: Decimal = ZERO
    budget_count: int = 0
    actual_cost_total: Decimal = ZERO
    material_actual_cost: Decimal = ZERO
    labor_actual_cost: Decimal = ZERO
    subcontract_actual_cost: Decimal = ZERO
    remaining_budget: Decimal | None = None
    over_budget_amount: Decimal | None = None
    execution_rate: Decimal | None = None
    budget_currency_mismatch: bool = False
    budget_currencies: list[str] = Field(default_factory=list)
    wbs_unallocated_material_cost: Decimal = ZERO
    wbs_unallocated_labor_cost: Decimal = ZERO
    wbs_unallocated_subcontract_cost: Decimal = ZERO
    source_changed_labor_amount: Decimal = ZERO
    comparison_rule: str = COMPARISON_RULE
    boundary: str = BUDGET_BOUNDARY


class BudgetSource(Protocol):
    def list_budgets(self, project_id: str, status: str | None = None) -> list[Budget]: ...
    def summary(self, project_id: str) -> CostSummary: ...
    def get_expense(self, project_id: str, expense_id: str) -> Any: ...
    def list_expenses(self, project_id: str, *, status: str | None = None) -> list[Any]: ...
    def list_subjects(self, project_id: str, include_inactive: bool = True) -> list[Any]: ...


# ---------------------------------------------------------------------------
# 综合实际成本预警（P1-INTEGRATION-025）
# ---------------------------------------------------------------------------

ActualAlertKind = Literal[
    "actual_cost_near_budget",
    "actual_cost_over_budget",
    "unallocated_material_cost",
    "unallocated_labor_cost",
    "unallocated_subcontract_cost",
    "source_changed_labor",
    "budget_not_comparable",
]

ALERT_RULE = (
    f"综合实际成本 = 材料实际成本净额 + 有效人工费实际成本 + 已确认专业分包费"
    "（与 P1-INTEGRATION-024 预算执行对比一致）。"
    f"预算执行率达到 {NEAR_LIMIT_PERCENT}% 且不超过 {OVER_PERCENT}% 提示接近预算上限（warning），"
    f"超过 {OVER_PERCENT}% 标记超预算（danger）；预算未编制、金额为零或币种不一致时不计算执行率，"
    "只给出不可计算说明，不产生接近预算或超预算预警。WBS 未分配材料 / 人工费 / 专业分包费与"
    "来源已变更人工费分别单独提示，不重复累计，也不改变实际成本金额。专业分包费只统计已确认"
    "支出，草稿与已取消支出不触发任何综合实际成本预警。"
)
ALERT_BOUNDARY = (
    "综合实际成本预警与传统成本预警（已确认成本支出与预算、科目预算、合同口径比较）是两套独立指标，"
    "不可互相替代或相加；合同金额、采购金额与工资台账金额不重复计入综合实际成本，成本支出只有"
    "已确认专业分包费计入综合实际成本。"
    "本查询只读，不创建、修改或删除任何预算、成本支出、材料归集、冲正或人工费分摊记录，"
    "不自动分配未归属 WBS 的成本。数据仅保存在服务进程内存，重启后丢失。"
)


class BudgetStatusBreakdown(BaseModel):
    """预算状态组成：用于避免把草稿预算误读为已批准预算。"""

    status: str
    status_label: str
    amount: Decimal = ZERO
    count: int = 0


class ActualCostAlert(BaseModel):
    kind: ActualAlertKind
    level: AlertLevel
    scope: Literal["project", "unallocated", "source"]
    title: str
    message: str
    amount: Decimal | None = None
    count: int | None = None
    execution_rate: Decimal | None = None
    source: str = ""


class ActualCostAlertReport(BaseModel):
    project_id: str
    currency: str
    budget_status: BudgetStatus
    budget_status_label: str
    budget_currency_mismatch: bool = False
    execution_rate: Decimal | None = None
    budget_total: Decimal = ZERO
    actual_cost_total: Decimal = ZERO
    material_actual_cost: Decimal = ZERO
    labor_actual_cost: Decimal = ZERO
    subcontract_actual_cost: Decimal = ZERO
    near_limit_percent: Decimal = NEAR_LIMIT_PERCENT
    over_limit_percent: Decimal = OVER_PERCENT
    budget_status_breakdown: list[BudgetStatusBreakdown] = Field(default_factory=list)
    alerts: list[ActualCostAlert] = Field(default_factory=list)
    alert_count: int = 0
    highest_level: AlertLevel | None = None
    comparable: bool = False
    not_comparable_reason: str = ""
    rule: str = ALERT_RULE
    boundary: str = ALERT_BOUNDARY


# ---------------------------------------------------------------------------
# 只读综合查询服务
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# 综合实际成本月度趋势（P1-INTEGRATION-026）
# ---------------------------------------------------------------------------

MONTH_PATTERN = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
TREND_START_DEFAULT = "2000-01"
TREND_END_DEFAULT = "2099-12"
TREND_GROWTH_PERCENT = Decimal("30")

TREND_RULE = (
    "按自然月升序统计综合实际成本，月度材料成本 = 当月施工日志业务日期（log_date）归集金额"
    " − 该归集记录对应的冲正金额（冲正按其原归集记录的 log_date 归月，避免跨月重复扣减）；"
    "月度人工费 = 当月来源成本支出业务日期（spent_on）上 source_changed=false 的有效分摊金额；"
    "月度专业分包费 = 成本支出 spent_on 落在当月、科目类型为专业分包费且状态为已确认的支出金额"
    "（P1-INTEGRATION-043）。月度综合实际成本 = 材料 + 人工费 + 专业分包费。"
    "冲正与来源已变更记录都不产生独立月份，草稿与已取消的分包支出不进入任何月份。累计金额从查询开始月份起逐月累加（查询区间累计，"
    "不是项目历史全生命周期累计）。查询区间内无成本的月份返回 0.00。"
    f"与上一个有实际成本的月份相比，本月综合实际成本增幅达到 {TREND_GROWTH_PERCENT}% 且增加金额"
    "大于零时标记 month_increase，仅表示成本增加、建议核查，不代表异常或违规结论。"
)
TREND_DATE_SEMANTICS = (
    "材料成本日期字段：材料成本归集记录 log_date（施工日志业务日期），不使用查询时间；"
    "冲正记录没有独立业务日期，按其原归集记录的 log_date 归月。"
    "人工费日期字段：人工费 WBS 分摊记录本身只有 created_at（分摊登记时间），本阶段不使用它冒充"
    "业务发生日期；改为追溯其来源成本支出的业务日期 spent_on 归月，语义为「来源成本支出发生日期」。"
    "专业分包费日期字段：成本支出业务日期 spent_on，不使用确认时间或查询时间。"
    "日期缺失或无法解析的记录不计入任何月份，单独在 date_issue_* 字段中统计数量与金额，不编造月份。"
)
TREND_BOUNDARY = (
    "本查询只读，不创建、修改或删除任何预算、成本支出、材料归集、冲正或人工费分摊记录，"
    "不新增成本登记、分摊、预算或付款业务。项目总额直接由三类业务记录得出，不对 WBS 节点求和后"
    "再累计，WBS 未分配的有效成本仍进入月度趋势。合同金额、采购金额与工资台账金额不重复计入"
    "综合实际成本，成本支出只有已确认专业分包费计入。查询区间累计不等于项目历史全生命周期累计。数据仅保存在服务进程"
    "内存，重启后丢失。"
)


class TrendMonthItem(BaseModel):
    month: str
    material_cost: Decimal = ZERO
    labor_cost: Decimal = ZERO
    subcontract_cost: Decimal = ZERO
    actual_cost: Decimal = ZERO
    cumulative_material_cost: Decimal = ZERO
    cumulative_labor_cost: Decimal = ZERO
    cumulative_subcontract_cost: Decimal = ZERO
    cumulative_actual_cost: Decimal = ZERO
    material_record_count: int = 0
    labor_record_count: int = 0
    subcontract_expense_count: int = 0
    material_reversal_amount: Decimal = ZERO
    month_increase: bool = False
    previous_active_month: str | None = None
    previous_month_amount: Decimal | None = None
    increase_amount: Decimal | None = None
    increase_percent: Decimal | None = None
    increase_note: str = ""


class TrendDateIssue(BaseModel):
    cost_type: Literal["material", "labor", "subcontract"]
    reason: str
    count: int = 0
    amount: Decimal = ZERO


class ActualCostTrend(BaseModel):
    project_id: str
    currency: str
    start_month: str
    end_month: str
    month_count: int = 0
    monthly_items: list[TrendMonthItem] = Field(default_factory=list)
    material_total: Decimal = ZERO
    labor_total: Decimal = ZERO
    subcontract_total: Decimal = ZERO
    actual_cost_total: Decimal = ZERO
    cumulative_total: Decimal = ZERO
    peak_month: str | None = None
    peak_month_amount: Decimal | None = None
    active_month_count: int = 0
    increase_months: list[str] = Field(default_factory=list)
    growth_threshold_percent: Decimal = TREND_GROWTH_PERCENT
    material_record_count: int = 0
    labor_record_count: int = 0
    subcontract_expense_count: int = 0
    material_reversal_amount: Decimal = ZERO
    excluded_source_changed_labor_count: int = 0
    excluded_source_changed_labor_amount: Decimal = ZERO
    excluded_draft_subcontract_count: int = 0
    excluded_draft_subcontract_amount: Decimal = ZERO
    excluded_cancelled_subcontract_count: int = 0
    excluded_cancelled_subcontract_amount: Decimal = ZERO
    date_issues: list[TrendDateIssue] = Field(default_factory=list)
    date_issue_count: int = 0
    date_issue_amount: Decimal = ZERO
    outside_range_material_cost: Decimal = ZERO
    outside_range_labor_cost: Decimal = ZERO
    outside_range_subcontract_cost: Decimal = ZERO
    trend_rule: str = TREND_RULE
    date_semantics: str = TREND_DATE_SEMANTICS
    boundary: str = TREND_BOUNDARY


def _month_of(value: Any) -> str | None:
    """把业务日期解析为 YYYY-MM；空值或无法解析时返回 None（不编造月份）。"""
    if value is None:
        return None
    text = value.isoformat() if hasattr(value, "isoformat") else str(value).strip()
    if len(text) < 7 or text[4] != "-":
        return None
    month = text[:7]
    return month if MONTH_PATTERN.match(month) else None


def _month_range(start: str, end: str) -> list[str]:
    year, month = int(start[:4]), int(start[5:7])
    last = (int(end[:4]), int(end[5:7]))
    months: list[str] = []
    while (year, month) <= last:
        months.append(f"{year:04d}-{month:02d}")
        month += 1
        if month > 12:
            year, month = year + 1, 1
    return months


def _shift_month(month: str, delta: int) -> str:
    year, value = int(month[:4]), int(month[5:7]) + delta
    while value <= 0:
        year, value = year - 1, value + 12
    while value > 12:
        year, value = year + 1, value - 12
    return f"{year:04d}-{value:02d}"


DETAIL_RULE = (
    "月度明细与 P1-INTEGRATION-026 趋势使用完全一致的业务日期口径：材料归集记录按 log_date 归月，"
    "冲正金额按其原归集记录的 log_date 归月（不重复扣减），"
    "有效人工费按其来源成本支出的 spent_on 归月，已确认专业分包费成本支出按 spent_on 归月。"
    "材料净额 = 原归集金额 − 该记录的冲正金额；source_changed=true 的人工费分摊只在异常明细中展示，"
    "不计入有效人工费。WBS 未分配但有效的材料、人工费与专业分包费仍计入月度综合实际成本。"
    "草稿、已取消专业分包费支出单独披露，不计入月度金额。"
    "不对 WBS 父子节点金额求和，不把合同金额、采购金额或工资台账金额重复计入。"
)
DETAIL_BOUNDARY = (
    "本查询只读，不创建、修改或删除任何施工日志、材料归集、冲正、成本支出或人工费分摊记录，"
    "不猜测缺失来源。日期缺失或来源记录不存在的成本金额不丢弃，单列在异常明细中披露。"
    "数据仅保存在服务进程内存，重启后丢失。"
)


class MonthlyMaterialDetail(WbsMaterialCostLine):
    """月度材料成本逐笔明细：附带 WBS 归属与冲正追溯。"""

    wbs_task_id: str | None = None
    wbs_task_code: str = ""
    wbs_task_name: str = ""
    wbs_allocated: bool = False
    reversal_ids: list[str] = Field(default_factory=list)
    reversal_reasons: list[str] = Field(default_factory=list)


class MonthlyLaborDetail(BaseModel):
    """月度人工费逐笔明细：附带来源支出业务日期与 WBS 归属。"""

    allocation_id: str
    expense_id: str
    expense_code: str
    expense_name: str
    spent_on: str = ""
    subject_code: str
    subject_name: str
    amount: Decimal
    wage_id: str | None = None
    wage_code: str | None = None
    labor_conversion_id: str | None = None
    wbs_task_id: str | None = None
    wbs_task_code: str
    wbs_task_name: str
    wbs_allocated: bool
    source_changed: bool = False
    source_changed_reason: str = ""
    counted: bool = True
    created_at: str


class MonthlySubcontractDetail(BaseModel):
    """月度专业分包费逐笔明细：来源成本支出凭据，无 WBS 关联时按项目级未分配展示。"""

    expense_id: str
    expense_code: str
    expense_name: str
    subject_id: str
    subject_code: str
    subject_name: str
    contract_id: str | None = None
    amount: Decimal
    spent_on: str = ""
    payee: str = ""
    confirmed_at: str = ""
    corrected: bool = False
    correction_count: int = 0
    wbs_task_id: str | None = None
    wbs_task_code: str = ""
    wbs_task_name: str = ""
    wbs_allocated: bool = False
    allocation_status: Literal[
        "unallocated", "allocated_draft", "allocated", "allocated_cancelled"
    ] = "unallocated"
    allocation_status_label: str = "待归集 WBS"
    allocation_record_id: str | None = None
    allocation_count: int = 0
    counted: bool = True
    created_at: str


class MonthlyDetailIssue(BaseModel):
    cost_type: Literal["material", "labor", "subcontract"]
    reason: str
    record_id: str
    amount: Decimal = ZERO
    source_id: str = ""
    wbs_task_id: str | None = None


class ActualCostMonthlyDetails(BaseModel):
    project_id: str
    month: str
    currency: str
    material_total: Decimal = ZERO
    labor_total: Decimal = ZERO
    subcontract_total: Decimal = ZERO
    actual_cost_total: Decimal = ZERO
    material_record_count: int = 0
    labor_record_count: int = 0
    subcontract_expense_count: int = 0
    material_original_total: Decimal = ZERO
    material_reversal_total: Decimal = ZERO
    material_reversal_count: int = 0
    unallocated_material_total: Decimal = ZERO
    unallocated_labor_total: Decimal = ZERO
    unallocated_subcontract_total: Decimal = ZERO
    allocated_subcontract_total: Decimal = ZERO
    pending_allocation_subcontract_total: Decimal = ZERO
    pending_allocation_subcontract_count: int = 0
    source_changed_labor_count: int = 0
    source_changed_labor_amount: Decimal = ZERO
    material_details: list[MonthlyMaterialDetail] = Field(default_factory=list)
    labor_details: list[MonthlyLaborDetail] = Field(default_factory=list)
    subcontract_details: list[MonthlySubcontractDetail] = Field(default_factory=list)
    source_changed_labor_details: list[MonthlyLaborDetail] = Field(default_factory=list)
    excluded_subcontract_details: list[MonthlySubcontractDetail] = Field(default_factory=list)
    date_issues: list[MonthlyDetailIssue] = Field(default_factory=list)
    date_issue_count: int = 0
    date_issue_amount: Decimal = ZERO
    trend_consistent: bool = True
    trend_material_cost: Decimal | None = None
    trend_labor_cost: Decimal | None = None
    trend_subcontract_cost: Decimal | None = None
    trend_actual_cost: Decimal | None = None
    detail_rule: str = DETAIL_RULE
    boundary: str = DETAIL_BOUNDARY


class ActualCostService:
    """项目实际成本综合查询：只读组合现有材料归集与人工费分摊记录，不重算成本。"""

    def __init__(
        self,
        *,
        projects: ProjectRepository,
        wbs: TaskRepository,
        materials: MaterialCostSource,
        labor: LaborCostSource,
        costs: BudgetSource,
        subcontract_wbs: SubcontractWbsSource | None = None,
    ) -> None:
        self._projects = projects
        self._wbs = wbs
        self._materials = materials
        self._labor = labor
        self._costs = costs
        self._subcontract_wbs = subcontract_wbs

    def budget_comparison(self, project_id: str) -> BudgetComparison:
        """预算与综合实际成本对比：预算口径复用成本模块汇总，实际成本复用 023 综合树。"""
        tree = self.wbs_tree(project_id)
        base = self._costs.summary(project_id)
        budgets = self._costs.list_budgets(project_id)
        currencies = sorted({item.currency for item in budgets})
        budget_total = _money(base.budget_total)
        actual = _money(tree.project_actual_cost)
        mismatch = len(currencies) > 1
        if mismatch:
            status: BudgetStatus = "zero_budget"
            remaining: Decimal | None = None
            over: Decimal | None = None
            rate: Decimal | None = None
        elif budget_total == ZERO:
            status = "zero_budget" if budgets else "no_budget"
            remaining = None
            over = None
            rate = None
        else:
            remaining = _money(budget_total - actual)
            over = _money(actual - budget_total) if actual > budget_total else ZERO
            rate = (actual / budget_total * 100).quantize(CENT, rounding=ROUND_HALF_UP)
            if over > ZERO:
                status = "over_budget"
            elif actual == budget_total:
                status = "on_budget"
            else:
                status = "under_budget"
        labels = {
            "no_budget": "未编制预算",
            "zero_budget": "预算金额为零",
            "under_budget": "预算内",
            "on_budget": "执行完毕（等于预算）",
            "over_budget": "超预算",
        }
        return BudgetComparison(
            project_id=project_id,
            currency=currencies[0] if len(currencies) == 1 else base.currency,
            budget_status=status,
            budget_status_label=("预算币种不一致，无法计算执行率" if mismatch else labels[status]),
            budget_total=budget_total,
            budget_count=len(budgets),
            actual_cost_total=actual,
            material_actual_cost=_money(tree.project_material_cost),
            labor_actual_cost=_money(tree.project_labor_cost),
            subcontract_actual_cost=_money(tree.project_subcontract_cost),
            remaining_budget=remaining,
            over_budget_amount=over,
            execution_rate=rate,
            budget_currency_mismatch=mismatch,
            budget_currencies=currencies,
            wbs_unallocated_material_cost=_money(tree.wbs_unallocated_material_cost),
            wbs_unallocated_labor_cost=_money(tree.wbs_unallocated_labor_cost),
            wbs_unallocated_subcontract_cost=_money(tree.wbs_unallocated_subcontract_cost),
            source_changed_labor_amount=_money(tree.source_changed_labor_amount),
        )

    def alerts(self, project_id: str) -> ActualCostAlertReport:
        """综合实际成本预警：只读复用 024 预算执行对比与 023 综合实际成本树。"""
        tree = self.wbs_tree(project_id)
        base = self.budget_comparison(project_id)
        budgets = self._costs.list_budgets(project_id)
        breakdown = [
            BudgetStatusBreakdown(
                status=status,
                status_label=BUDGET_STATUS_LABELS[status],
                amount=_money(
                    sum((item.total_amount for item in budgets if item.status == status), ZERO)
                ),
                count=len([item for item in budgets if item.status == status]),
            )
            for status in ("draft", "approved", "closed")
        ]
        alerts: list[ActualCostAlert] = []
        rate = base.execution_rate
        comparable = rate is not None
        reason = ""
        if base.budget_currency_mismatch:
            reason = f"项目预算存在多种币种（{' / '.join(base.budget_currencies)}），不做汇率换算"
        elif base.budget_status == "no_budget":
            reason = "项目尚未编制预算"
        elif base.budget_status == "zero_budget":
            reason = "项目预算金额为零"
        if not comparable:
            alerts.append(
                ActualCostAlert(
                    kind="budget_not_comparable",
                    level="info",
                    scope="project",
                    title="预算执行率不可计算",
                    message=(
                        f"{reason}，无法计算综合实际成本预算执行率，"
                        "不产生接近预算或超预算预警；综合实际成本仍正常展示。"
                    ),
                    amount=base.actual_cost_total,
                    source="P1-INTEGRATION-024 预算执行对比",
                )
            )
        elif rate is not None and rate > OVER_PERCENT:
            alerts.append(
                ActualCostAlert(
                    kind="actual_cost_over_budget",
                    level="danger",
                    scope="project",
                    title="综合实际成本超预算",
                    message=(
                        f"综合实际成本 {base.actual_cost_total} 超过预算总额 "
                        f"{base.budget_total}，执行率 {rate}%，"
                        f"超出 {base.over_budget_amount}。"
                    ),
                    amount=base.over_budget_amount,
                    execution_rate=rate,
                    source="P1-INTEGRATION-023 综合实际成本树 + 项目预算汇总",
                )
            )
        elif rate is not None and rate >= NEAR_LIMIT_PERCENT:
            alerts.append(
                ActualCostAlert(
                    kind="actual_cost_near_budget",
                    level="warning",
                    scope="project",
                    title="综合实际成本接近预算上限",
                    message=(
                        f"综合实际成本预算执行率 {rate}%，已接近预算上限，"
                        f"预算剩余 {base.remaining_budget}。"
                    ),
                    amount=base.remaining_budget,
                    execution_rate=rate,
                    source="P1-INTEGRATION-023 综合实际成本树 + 项目预算汇总",
                )
            )
        unallocated_material = _money(tree.wbs_unallocated_material_cost)
        if unallocated_material > ZERO:
            alerts.append(
                ActualCostAlert(
                    kind="unallocated_material_cost",
                    level="warning",
                    scope="unallocated",
                    title="存在未归属 WBS 的材料实际成本",
                    message=(
                        f"材料实际成本 {unallocated_material} 未归属具体 WBS 任务，"
                        "该金额已计入项目实际成本总额；系统没有自动猜测或分配任务，"
                        "请在施工日志中补充任务归属。"
                    ),
                    amount=unallocated_material,
                    count=tree.wbs_unallocated_material_count,
                    source="材料实际消耗成本归集记录",
                )
            )
        unallocated_labor = _money(tree.wbs_unallocated_labor_cost)
        if unallocated_labor > ZERO:
            alerts.append(
                ActualCostAlert(
                    kind="unallocated_labor_cost",
                    level="warning",
                    scope="unallocated",
                    title="存在未归属 WBS 的人工费实际成本",
                    message=(
                        f"有效人工费 {unallocated_labor} 未归属本项目 WBS 任务，"
                        "该金额已计入项目实际成本总额；系统没有自动猜测或分配任务。"
                    ),
                    amount=unallocated_labor,
                    count=tree.wbs_unallocated_labor_count,
                    source="人工费 WBS 分摊记录",
                )
            )
        unallocated_subcontract = _money(tree.wbs_unallocated_subcontract_cost)
        if unallocated_subcontract > ZERO:
            alerts.append(
                ActualCostAlert(
                    kind="unallocated_subcontract_cost",
                    level="warning",
                    scope="unallocated",
                    title="存在未归属 WBS 的专业分包费实际成本",
                    message=(
                        f"已确认专业分包费 {unallocated_subcontract} 未归属本项目 WBS 任务"
                        f"（{tree.wbs_unallocated_subcontract_count} 笔成本支出），"
                        "该金额已计入项目综合实际成本总额；系统没有按合同名称、付款描述或"
                        "分包单位名称猜测归属，也未自动分摊；如需计入任务成本请在专业分包费"
                        "WBS 归集中显式选择任务。"
                    ),
                    amount=unallocated_subcontract,
                    count=tree.wbs_unallocated_subcontract_count,
                    source="成本模块已确认专业分包费成本支出",
                )
            )
        changed_amount = _money(tree.source_changed_labor_amount)
        if tree.source_changed_labor_count > 0 or changed_amount > ZERO:
            alerts.append(
                ActualCostAlert(
                    kind="source_changed_labor",
                    level="warning",
                    scope="source",
                    title="人工费分摊来源已变更",
                    message=(
                        f"{tree.source_changed_labor_count} 条人工费分摊记录来源已变更，"
                        f"金额 {changed_amount}；这些记录不计入有效人工费实际成本，"
                        "需业务人员核对来源及分摊记录。"
                    ),
                    amount=changed_amount,
                    count=tree.source_changed_labor_count,
                    source="人工费 WBS 分摊记录（source_changed）",
                )
            )
        levels = [item.level for item in alerts]
        highest: AlertLevel | None = None
        for level in ("danger", "warning", "info"):
            if level in levels:
                highest = level
                break
        return ActualCostAlertReport(
            project_id=project_id,
            currency=base.currency,
            budget_status=base.budget_status,
            budget_status_label=base.budget_status_label,
            budget_currency_mismatch=base.budget_currency_mismatch,
            execution_rate=rate,
            budget_total=base.budget_total,
            actual_cost_total=base.actual_cost_total,
            material_actual_cost=base.material_actual_cost,
            labor_actual_cost=base.labor_actual_cost,
            subcontract_actual_cost=base.subcontract_actual_cost,
            budget_status_breakdown=breakdown,
            alerts=alerts,
            alert_count=len(alerts),
            highest_level=highest,
            comparable=comparable,
            not_comparable_reason=reason,
        )

    def monthly_details(self, project_id: str, month: str) -> ActualCostMonthlyDetails:
        """月度明细穿透：与 026 同口径归月，逐笔返回来源凭据，只读。"""
        self._projects.get(project_id)
        if not MONTH_PATTERN.match(month):
            raise BusinessRuleError(f"month 必须为 YYYY-MM 格式（01–12 月），收到：{month}")
        tasks = self._wbs.list_tasks(project_id)
        task_index = {task.id: task for task in tasks}

        def task_fields(task_id: str | None) -> tuple[str | None, str, str, bool]:
            task = task_index.get(task_id or "")
            if task is None:
                return (task_id, "", "", False)
            return (task.id, task.code, task.name, True)

        reversal_by_original: dict[str, list[MaterialCostReversalRecord]] = {}
        for reversal in self._materials.list_reversals(project_id):
            reversal_by_original.setdefault(reversal.original_allocation_id, []).append(reversal)

        material_details: list[MonthlyMaterialDetail] = []
        issues: list[MonthlyDetailIssue] = []
        for record in self._materials.list_all(project_id):
            related = reversal_by_original.get(record.id, [])
            reversed_amount = _money(sum((item.amount for item in related), ZERO))
            net = _money(record.amount - reversed_amount)
            if _month_of(record.log_date) is None:
                issues.append(
                    MonthlyDetailIssue(
                        cost_type="material",
                        reason="材料归集记录缺少有效业务日期（log_date），未计入任何月份",
                        record_id=record.id,
                        amount=net,
                        source_id=record.site_log_id,
                        wbs_task_id=record.wbs_task_id,
                    )
                )
                continue
            if _month_of(record.log_date) != month:
                continue
            line = self._material_line(
                record,
                sum((item.quantity for item in related), Decimal("0.000")),
                reversed_amount,
                net,
            )
            task_id, code, name, allocated = task_fields(record.wbs_task_id)
            material_details.append(
                MonthlyMaterialDetail(
                    **line.model_dump(),
                    wbs_task_id=task_id,
                    wbs_task_code=code,
                    wbs_task_name=name,
                    wbs_allocated=allocated,
                    reversal_ids=[item.id for item in related],
                    reversal_reasons=[item.reason for item in related],
                )
            )

        labor_details: list[MonthlyLaborDetail] = []
        changed_details: list[MonthlyLaborDetail] = []
        expense_cache: dict[str, Any | None] = {}
        for labor_record in self._labor.list_records(project_id):
            if labor_record.expense_id not in expense_cache:
                try:
                    expense_cache[labor_record.expense_id] = self._costs.get_expense(
                        project_id, labor_record.expense_id
                    )
                except NotFoundError:
                    expense_cache[labor_record.expense_id] = None
            expense = expense_cache[labor_record.expense_id]
            spent_on = getattr(expense, "spent_on", None)
            if _month_of(spent_on) is None:
                issues.append(
                    MonthlyDetailIssue(
                        cost_type="labor",
                        reason=(
                            "人工费分摊记录来源成本支出不存在，无法确定业务日期"
                            if expense is None
                            else "来源成本支出缺少有效业务日期（spent_on），未计入任何月份"
                        ),
                        record_id=labor_record.id,
                        amount=labor_record.amount,
                        source_id=labor_record.expense_id,
                        wbs_task_id=labor_record.wbs_task_id,
                    )
                )
                continue
            if _month_of(spent_on) != month:
                continue
            task_id, code, name, allocated = task_fields(labor_record.wbs_task_id)
            detail = MonthlyLaborDetail(
                allocation_id=labor_record.id,
                expense_id=labor_record.expense_id,
                expense_code=labor_record.expense_code,
                expense_name=labor_record.expense_name,
                spent_on=spent_on.isoformat() if spent_on is not None else "",
                subject_code=labor_record.subject_code,
                subject_name=labor_record.subject_name,
                amount=labor_record.amount,
                wage_id=labor_record.wage_id,
                wage_code=labor_record.wage_code,
                labor_conversion_id=labor_record.labor_conversion_id,
                wbs_task_id=task_id,
                wbs_task_code=code,
                wbs_task_name=name,
                wbs_allocated=allocated,
                source_changed=labor_record.source_changed,
                source_changed_reason=(
                    labor_record.source_changed_reason if labor_record.source_changed else ""
                ),
                counted=not labor_record.source_changed,
                created_at=labor_record.created_at.isoformat(),
            )
            if labor_record.source_changed:
                changed_details.append(detail)
            else:
                labor_details.append(detail)

        subcontract_details: list[MonthlySubcontractDetail] = []
        excluded_subcontract: list[MonthlySubcontractDetail] = []
        wbs_index = self._subcontract_wbs_index(project_id, set(task_index))
        for expense, subject in self._subcontract_expenses(project_id):
            if _month_of(expense.spent_on) is None:
                issues.append(
                    MonthlyDetailIssue(
                        cost_type="subcontract",
                        reason="专业分包费成本支出缺少有效业务日期（spent_on），未计入任何月份",
                        record_id=expense.id,
                        amount=expense.amount,
                        source_id=expense.subject_id,
                    )
                )
                continue
            if _month_of(expense.spent_on) != month:
                continue
            entry = wbs_index.get(expense.id)
            subcontract_line = self._subcontract_detail(
                expense,
                subject,
                task=entry[1] if entry is not None else None,
                record=entry[0] if entry is not None else None,
            )
            if expense.status == "confirmed":
                subcontract_details.append(subcontract_line)
            else:
                subcontract_line.counted = False
                excluded_subcontract.append(subcontract_line)

        material_total = _money(sum((item.net_amount for item in material_details), ZERO))
        labor_total = _money(sum((item.amount for item in labor_details), ZERO))
        subcontract_total = _money(sum((item.amount for item in subcontract_details), ZERO))
        trend = self.trend(project_id, month, month)
        trend_item = trend.monthly_items[0]
        return ActualCostMonthlyDetails(
            project_id=project_id,
            month=month,
            currency=trend.currency,
            material_total=material_total,
            labor_total=labor_total,
            subcontract_total=subcontract_total,
            actual_cost_total=_money(material_total + labor_total + subcontract_total),
            material_record_count=len(material_details),
            labor_record_count=len(labor_details),
            subcontract_expense_count=len(subcontract_details),
            material_original_total=_money(sum((item.amount for item in material_details), ZERO)),
            material_reversal_total=_money(
                sum((item.reversed_amount for item in material_details), ZERO)
            ),
            material_reversal_count=sum(len(item.reversal_ids) for item in material_details),
            unallocated_material_total=_money(
                sum((item.net_amount for item in material_details if not item.wbs_allocated), ZERO)
            ),
            unallocated_labor_total=_money(
                sum((item.amount for item in labor_details if not item.wbs_allocated), ZERO)
            ),
            unallocated_subcontract_total=_money(
                sum(
                    (item.amount for item in subcontract_details if not item.wbs_allocated),
                    ZERO,
                )
            ),
            allocated_subcontract_total=_money(
                sum((item.amount for item in subcontract_details if item.wbs_allocated), ZERO)
            ),
            pending_allocation_subcontract_total=_money(
                sum(
                    (
                        item.amount
                        for item in subcontract_details
                        if item.allocation_status == "unallocated"
                    ),
                    ZERO,
                )
            ),
            pending_allocation_subcontract_count=len(
                [item for item in subcontract_details if item.allocation_status == "unallocated"]
            ),
            source_changed_labor_count=len(changed_details),
            source_changed_labor_amount=_money(
                sum((item.amount for item in changed_details), ZERO)
            ),
            material_details=material_details,
            labor_details=labor_details,
            subcontract_details=subcontract_details,
            source_changed_labor_details=changed_details,
            excluded_subcontract_details=excluded_subcontract,
            date_issues=issues,
            date_issue_count=len(issues),
            date_issue_amount=_money(sum((item.amount for item in issues), ZERO)),
            trend_consistent=(
                material_total == trend_item.material_cost
                and labor_total == trend_item.labor_cost
                and subcontract_total == trend_item.subcontract_cost
            ),
            trend_material_cost=trend_item.material_cost,
            trend_labor_cost=trend_item.labor_cost,
            trend_subcontract_cost=trend_item.subcontract_cost,
            trend_actual_cost=trend_item.actual_cost,
        )

    def trend(
        self, project_id: str, start_month: str | None = None, end_month: str | None = None
    ) -> ActualCostTrend:
        """综合实际成本月度趋势：只读复用 023 的有效性规则，按业务日期归月。"""
        self._projects.get(project_id)
        start = start_month or TREND_START_DEFAULT
        end = end_month or TREND_END_DEFAULT
        for name, value in (("start_month", start), ("end_month", end)):
            if not MONTH_PATTERN.match(value):
                raise BusinessRuleError(f"{name} 必须为 YYYY-MM 格式（01–12 月），收到：{value}")
        if start > end:
            raise BusinessRuleError(f"start_month（{start}）不能晚于 end_month（{end}）")

        material_amount: dict[str, Decimal] = {}
        material_reversal: dict[str, Decimal] = {}
        material_count: dict[str, int] = {}
        reversal_by_original: dict[str, list[MaterialCostReversalRecord]] = {}
        for reversal in self._materials.list_reversals(project_id):
            reversal_by_original.setdefault(reversal.original_allocation_id, []).append(reversal)
        material_issues: dict[str, list[Decimal]] = {}
        for material_record in self._materials.list_all(project_id):
            related = reversal_by_original.get(material_record.id, [])
            reversed_amount = _money(sum((item.amount for item in related), ZERO))
            net = _money(material_record.amount - reversed_amount)
            month = _month_of(material_record.log_date)
            if month is None:
                material_issues.setdefault("材料归集记录缺少有效业务日期（log_date）", []).append(
                    net
                )
                continue
            material_amount[month] = _money(
                material_amount.get(month, ZERO) + material_record.amount
            )
            material_reversal[month] = _money(material_reversal.get(month, ZERO) + reversed_amount)
            material_count[month] = material_count.get(month, 0) + 1

        expense_month: dict[str, str | None] = {}
        labor_amount: dict[str, Decimal] = {}
        labor_count: dict[str, int] = {}
        labor_issues: dict[str, list[Decimal]] = {}
        changed_count = 0
        changed_amount = ZERO
        for record in self._labor.list_records(project_id):
            if record.source_changed:
                changed_count += 1
                changed_amount = _money(changed_amount + record.amount)
                continue
            if record.expense_id not in expense_month:
                try:
                    expense = self._costs.get_expense(project_id, record.expense_id)
                    expense_month[record.expense_id] = _month_of(getattr(expense, "spent_on", None))
                except NotFoundError:
                    expense_month[record.expense_id] = None
            month = expense_month[record.expense_id]
            if month is None:
                labor_issues.setdefault(
                    "人工费分摊记录来源成本支出缺少有效业务日期（spent_on）或支出不存在", []
                ).append(record.amount)
                continue
            labor_amount[month] = _money(labor_amount.get(month, ZERO) + record.amount)
            labor_count[month] = labor_count.get(month, 0) + 1

        subcontract_amount: dict[str, Decimal] = {}
        subcontract_count: dict[str, int] = {}
        subcontract_issues: dict[str, list[Decimal]] = {}
        draft_count = 0
        draft_amount = ZERO
        cancelled_count = 0
        cancelled_amount = ZERO
        for expense, _subject in self._subcontract_expenses(project_id):
            if expense.status != "confirmed":
                if expense.status == "draft":
                    draft_count += 1
                    draft_amount = _money(draft_amount + expense.amount)
                else:
                    cancelled_count += 1
                    cancelled_amount = _money(cancelled_amount + expense.amount)
                continue
            month = _month_of(expense.spent_on)
            if month is None:
                subcontract_issues.setdefault(
                    "专业分包费成本支出缺少有效业务日期（spent_on）", []
                ).append(expense.amount)
                continue
            subcontract_amount[month] = _money(subcontract_amount.get(month, ZERO) + expense.amount)
            subcontract_count[month] = subcontract_count.get(month, 0) + 1

        issues: list[TrendDateIssue] = []
        for reason, problem_items in material_issues.items():
            issues.append(
                TrendDateIssue(
                    cost_type="material",
                    reason=reason,
                    count=len(problem_items),
                    amount=_money(sum(problem_items, ZERO)),
                )
            )
        for reason, problem_items in labor_issues.items():
            issues.append(
                TrendDateIssue(
                    cost_type="labor",
                    reason=reason,
                    count=len(problem_items),
                    amount=_money(sum(problem_items, ZERO)),
                )
            )
        for reason, problem_items in subcontract_issues.items():
            issues.append(
                TrendDateIssue(
                    cost_type="subcontract",
                    reason=reason,
                    count=len(problem_items),
                    amount=_money(sum(problem_items, ZERO)),
                )
            )

        # 有业务日期但落在查询区间之外的金额：单独披露，不并入区间累计
        outside_material = _money(
            sum(
                (
                    material_amount[month] - material_reversal[month]
                    for month in material_amount
                    if month < start or month > end
                ),
                ZERO,
            )
        )
        outside_labor = _money(
            sum(
                (labor_amount[month] for month in labor_amount if month < start or month > end),
                ZERO,
            )
        )
        outside_subcontract = _money(
            sum(
                (
                    subcontract_amount[month]
                    for month in subcontract_amount
                    if month < start or month > end
                ),
                ZERO,
            )
        )

        items: list[TrendMonthItem] = []
        cumulative_material = ZERO
        cumulative_labor = ZERO
        cumulative_subcontract = ZERO
        previous: TrendMonthItem | None = None
        for month in _month_range(start, end):
            gross = material_amount.get(month, ZERO)
            reversed_in_month = material_reversal.get(month, ZERO)
            material = _money(gross - reversed_in_month)
            labor = labor_amount.get(month, ZERO)
            subcontract = subcontract_amount.get(month, ZERO)
            actual = _money(material + labor + subcontract)
            cumulative_material = _money(cumulative_material + material)
            cumulative_labor = _money(cumulative_labor + labor)
            cumulative_subcontract = _money(cumulative_subcontract + subcontract)
            item = TrendMonthItem(
                month=month,
                material_cost=material,
                labor_cost=labor,
                subcontract_cost=subcontract,
                actual_cost=actual,
                cumulative_material_cost=cumulative_material,
                cumulative_labor_cost=cumulative_labor,
                cumulative_subcontract_cost=cumulative_subcontract,
                cumulative_actual_cost=_money(
                    cumulative_material + cumulative_labor + cumulative_subcontract
                ),
                material_record_count=material_count.get(month, 0),
                labor_record_count=labor_count.get(month, 0),
                subcontract_expense_count=subcontract_count.get(month, 0),
                material_reversal_amount=reversed_in_month,
            )
            if actual > ZERO and previous is not None:
                increase = _money(actual - previous.actual_cost)
                item.previous_active_month = previous.month
                item.previous_month_amount = previous.actual_cost
                item.increase_amount = increase
                if increase > ZERO:
                    if previous.actual_cost > ZERO:
                        item.increase_percent = (increase / previous.actual_cost * 100).quantize(
                            CENT, ROUND_HALF_UP
                        )
                    if item.increase_percent is None or (
                        item.increase_percent >= TREND_GROWTH_PERCENT
                    ):
                        item.month_increase = True
                        base = (
                            f"上月金额 {previous.actual_cost}，增幅 {item.increase_percent}%"
                            if item.increase_percent is not None
                            else "上月金额为 0.00，无法计算增幅"
                        )
                        item.increase_note = (
                            f"{month} 综合实际成本 {actual} 较上一个有成本的月份 "
                            f"{previous.month}（{base}），成本增加，建议核查当月材料归集、"
                            "人工费分摊与已确认专业分包费支出。"
                        )
            if actual > ZERO:
                previous = item
            items.append(item)

        active = [item for item in items if item.actual_cost > ZERO]
        peak = max(active, key=lambda item: item.actual_cost) if active else None
        material_total = _money(sum((item.material_cost for item in items), ZERO))
        labor_total = _money(sum((item.labor_cost for item in items), ZERO))
        subcontract_total = _money(sum((item.subcontract_cost for item in items), ZERO))
        return ActualCostTrend(
            project_id=project_id,
            currency=self._costs.summary(project_id).currency,
            start_month=start,
            end_month=end,
            month_count=len(items),
            monthly_items=items,
            material_total=material_total,
            labor_total=labor_total,
            subcontract_total=subcontract_total,
            actual_cost_total=_money(material_total + labor_total + subcontract_total),
            cumulative_total=items[-1].cumulative_actual_cost if items else ZERO,
            peak_month=peak.month if peak else None,
            peak_month_amount=peak.actual_cost if peak else None,
            active_month_count=len(active),
            increase_months=[item.month for item in items if item.month_increase],
            material_record_count=sum(item.material_record_count for item in items),
            labor_record_count=sum(item.labor_record_count for item in items),
            subcontract_expense_count=sum(item.subcontract_expense_count for item in items),
            material_reversal_amount=_money(
                sum((item.material_reversal_amount for item in items), ZERO)
            ),
            excluded_source_changed_labor_count=changed_count,
            excluded_source_changed_labor_amount=changed_amount,
            excluded_draft_subcontract_count=draft_count,
            excluded_draft_subcontract_amount=draft_amount,
            excluded_cancelled_subcontract_count=cancelled_count,
            excluded_cancelled_subcontract_amount=cancelled_amount,
            date_issues=issues,
            date_issue_count=sum(item.count for item in issues),
            date_issue_amount=_money(sum((item.amount for item in issues), ZERO)),
            outside_range_material_cost=outside_material,
            outside_range_labor_cost=outside_labor,
            outside_range_subcontract_cost=outside_subcontract,
        )

    def wbs_tree(self, project_id: str) -> ActualCostTree:
        self._projects.get(project_id)
        tasks, _normalized, by_parent = wbs_hierarchy(self._wbs.list_tasks(project_id))
        known = {task.id for task in tasks}

        material_by_task, material_summary = self._material_net(project_id, known)
        labor_by_task, labor_summary = self._labor_valid(project_id, known)
        subcontract_summary = self._subcontract_confirmed(project_id, known)
        subcontract_index = self._subcontract_wbs_index(project_id, known)
        subcontract_by_task: dict[str, list[WbsSubcontractCostLineOut]] = {}
        for expense, subject in self._subcontract_expenses(project_id):
            if expense.status != "confirmed":
                continue
            entry = subcontract_index.get(expense.id)
            if entry is None or entry[1] is None:
                continue
            record, task = entry
            subcontract_by_task.setdefault(task.id, []).append(
                WbsSubcontractCostLineOut(
                    allocation_id=record.id,
                    expense_id=expense.id,
                    expense_code=expense.code,
                    expense_name=expense.name,
                    subject_code=subject.code,
                    subject_name=subject.name,
                    amount=_money(expense.amount),
                    spent_on=expense.spent_on.isoformat(),
                    payee=expense.payee,
                    corrected=expense.corrected_at is not None,
                    allocation_record_id=record.id,
                    allocation_operation=record.operation,
                    created_at=record.created_at.isoformat(),
                )
            )

        nodes: list[ActualCostNode] = []

        def walk(task: WbsTask) -> ActualCostNode:
            children = [walk(child) for child in by_parent.get(task.id, [])]
            node = self._node(
                task,
                material_by_task.get(task.id, []),
                labor_by_task.get(task.id, []),
                subcontract_by_task.get(task.id, []),
            )
            node.descendant_material_cost = _money(
                sum((child.total_material_cost for child in children), ZERO)
            )
            node.descendant_material_count = sum(child.total_material_count for child in children)
            node.descendant_labor_cost = _money(
                sum((child.total_labor_cost for child in children), ZERO)
            )
            node.descendant_labor_count = sum(child.total_labor_count for child in children)
            node.descendant_subcontract_cost = _money(
                sum((child.total_subcontract_cost for child in children), ZERO)
            )
            node.descendant_subcontract_count = sum(
                child.total_subcontract_count for child in children
            )
            node.total_material_cost = _money(
                node.direct_material_cost + node.descendant_material_cost
            )
            node.total_material_count = node.direct_material_count + node.descendant_material_count
            node.total_labor_cost = _money(node.direct_labor_cost + node.descendant_labor_cost)
            node.total_labor_count = node.direct_labor_count + node.descendant_labor_count
            node.total_subcontract_cost = _money(
                node.direct_subcontract_cost + node.descendant_subcontract_cost
            )
            node.total_subcontract_count = (
                node.direct_subcontract_count + node.descendant_subcontract_count
            )
            node.descendant_actual_cost = _money(
                sum((child.total_actual_cost for child in children), ZERO)
            )
            node.total_actual_cost = _money(node.direct_actual_cost + node.descendant_actual_cost)
            nodes.append(node)
            return node

        for root in by_parent.get(None, []):
            walk(root)

        project_material = _money(material_summary["allocated"])
        project_labor = _money(labor_summary["allocated"])
        project_subcontract = _money(subcontract_summary["allocated"])
        return ActualCostTree(
            project_id=project_id,
            project_material_cost=project_material,
            project_labor_cost=project_labor,
            project_subcontract_cost=project_subcontract,
            project_actual_cost=_money(project_material + project_labor + project_subcontract),
            wbs_allocated_subcontract_cost=_money(subcontract_summary["wbs_allocated"]),
            wbs_unallocated_subcontract_cost=_money(subcontract_summary["unallocated"]),
            wbs_unallocated_subcontract_count=subcontract_summary["unallocated_count"],
            wbs_allocated_subcontract_expense_count=subcontract_summary["allocated_count"],
            confirmed_subcontract_expense_count=subcontract_summary["valid_count"],
            subcontract_conserved=subcontract_summary["conserved"],
            wbs_allocated_material_cost=_money(material_summary["wbs_allocated"]),
            wbs_unallocated_material_cost=_money(material_summary["unallocated"]),
            wbs_unallocated_material_count=material_summary["unallocated_count"],
            wbs_allocated_labor_cost=_money(labor_summary["wbs_allocated"]),
            wbs_unallocated_labor_cost=_money(labor_summary["unallocated"]),
            wbs_unallocated_labor_count=labor_summary["unallocated_count"],
            material_allocation_count=material_summary["record_count"],
            material_reversal_count=material_summary["reversal_count"],
            material_reversed_amount=_money(material_summary["reversed_amount"]),
            valid_labor_allocation_count=labor_summary["valid_count"],
            source_changed_labor_count=labor_summary["changed_count"],
            source_changed_labor_amount=_money(labor_summary["changed_amount"]),
            nodes=sorted(nodes, key=lambda node: node.wbs_task_code),
        )

    # -- WBS 节点综合实际成本明细穿透（P1-INTEGRATION-045） ----------------

    def _unavailable_reason(self, project_id: str) -> str:
        """逐来源探测，定位读取失败的成本来源并给出可读原因。"""
        known = {task.id for task in self._wbs.list_tasks(project_id)}
        probes: tuple[tuple[str, Callable[[], object]], ...] = (
            ("material", lambda: self._material_net(project_id, known)),
            ("labor", lambda: self._labor_valid(project_id, known)),
            ("subcontract", lambda: self._subcontract_confirmed(project_id, known)),
        )
        reasons: list[str] = []
        for category, probe in probes:
            try:
                probe()
            except Exception as exc:
                reasons.append(f"{CATEGORY_LABELS[category]}来源不可用：{type(exc).__name__}")
        return "；".join(reasons) or "成本来源不可用：无法确定具体来源"

    def _labor_source_expenses(self, project_id: str, target: ActualCostNode) -> dict[str, Any]:
        """本次请求内建立 ``expense_id → Expense`` 映射，供人工费明细取来源支出业务日期。

        一次性读取本项目成本支出（不逐条查询、不引入全局缓存），仅保留该节点人工费明细
        引用到的支出；已删除或不存在的支出不在映射中，由行构造阶段标记日期不可用。
        """
        expense_ids = {line.expense_id for line in target.labor_lines}
        if not expense_ids:
            return {}
        # 读取失败时不吞异常：由调用方按“人工费来源不可用”处理，避免误判为来源支出不存在
        expenses = self._costs.list_expenses(project_id)
        return {expense.id: expense for expense in expenses if expense.id in expense_ids}

    def _breakdown_lines(
        self, project_id: str, target: ActualCostNode
    ) -> tuple[list[WbsCostBreakdownLine], list[WbsCostSourceStatus]]:
        """按来源分别构造穿透明细行；单一来源失败时标记不可用，其余来源照常返回。"""
        lines: list[WbsCostBreakdownLine] = []
        sources: list[WbsCostSourceStatus] = []

        def collect(
            category: CostCategory,
            build_all: Callable[[], list[WbsCostBreakdownLine]],
        ) -> None:
            label = CATEGORY_LABELS[category]
            try:
                built = build_all()
            except Exception as exc:  # 单一来源明细不可用时，其余来源照常展示
                sources.append(
                    WbsCostSourceStatus(
                        category=category,
                        category_label=label,
                        available=False,
                        reason=f"{label}明细不可用：{type(exc).__name__}",
                    )
                )
                return
            lines.extend(built)
            sources.append(
                WbsCostSourceStatus(
                    category=category,
                    category_label=label,
                    available=True,
                    line_count=len(built),
                )
            )

        collect(
            "material",
            lambda: [self._material_breakdown_line(row) for row in target.material_lines],
        )

        def build_labor() -> list[WbsCostBreakdownLine]:
            # 人工费：本请求内一次性建立来源支出映射，不逐条查询、不引入全局缓存
            expenses = self._labor_source_expenses(project_id, target)
            return [self._labor_breakdown_line(row, expenses) for row in target.labor_lines]

        collect("labor", build_labor)
        collect(
            "subcontract",
            lambda: [self._subcontract_breakdown_line(row) for row in target.subcontract_lines],
        )
        return lines, sources

    def node_breakdown(self, project_id: str, task_id: str) -> WbsCostBreakdown:
        """返回一个 WBS 任务节点的直接成本明细、后代汇总与金额核对。

        直接明细只来自该任务自身的三类来源记录；后代成本单独以 ``descendants`` 与
        ``totals.descendant_*`` 展示，不并入直接明细。项目级未分配成本不出现在明细中。
        单一来源读取失败时标记为不可用并给出原因，其余来源照常展示。
        """
        self._projects.get(project_id)
        try:
            tree = self.wbs_tree(project_id)
        except (NotFoundError, DependencyUnavailableError, BusinessRuleError):
            raise
        except Exception as exc:
            raise DependencyUnavailableError(self._unavailable_reason(project_id)) from exc
        target = next((node for node in tree.nodes if node.wbs_task_id == task_id), None)
        if target is None:
            raise NotFoundError("WBS 任务不存在或不属于当前项目")

        lines, sources = self._breakdown_lines(project_id, target)

        descendant_ids = {
            node.wbs_task_id
            for node in tree.nodes
            if self._is_descendant(tree.nodes, task_id, node.wbs_task_id)
        }
        descendants = [node for node in tree.nodes if node.wbs_task_id in descendant_ids]
        direct_total = _money(
            target.direct_material_cost + target.direct_labor_cost + target.direct_subcontract_cost
        )
        line_total = _money(sum((line.amount for line in lines), ZERO))
        all_available = all(item.available for item in sources)
        totals = WbsCostBreakdownTotals(
            direct_material_cost=target.direct_material_cost,
            direct_labor_cost=target.direct_labor_cost,
            direct_subcontract_cost=target.direct_subcontract_cost,
            direct_actual_cost=target.direct_actual_cost,
            descendant_material_cost=target.descendant_material_cost,
            descendant_labor_cost=target.descendant_labor_cost,
            descendant_subcontract_cost=target.descendant_subcontract_cost,
            descendant_actual_cost=target.descendant_actual_cost,
            total_material_cost=target.total_material_cost,
            total_labor_cost=target.total_labor_cost,
            total_subcontract_cost=target.total_subcontract_cost,
            total_actual_cost=target.total_actual_cost,
            direct_line_count=len(lines),
            # 明细金额之和必须等于节点直接合计，且三类来源均可读，才算核对成立
            direct_balanced=all_available
            and line_total == direct_total == target.direct_actual_cost,
        )
        allocated = _money(
            tree.wbs_allocated_material_cost
            + tree.wbs_allocated_labor_cost
            + tree.wbs_allocated_subcontract_cost
        )
        unallocated = _money(
            tree.wbs_unallocated_material_cost
            + tree.wbs_unallocated_labor_cost
            + tree.wbs_unallocated_subcontract_cost
        )
        return WbsCostBreakdown(
            project_id=project_id,
            wbs_task_id=target.wbs_task_id,
            wbs_task_code=target.wbs_task_code,
            wbs_task_name=target.wbs_task_name,
            parent_id=target.parent_id,
            level=target.level,
            totals=totals,
            lines=sorted(lines, key=lambda line: (line.business_date, line.source_code)),
            sources=sources,
            descendants=sorted(descendants, key=lambda node: node.wbs_task_code),
            project_material_cost=tree.project_material_cost,
            project_labor_cost=tree.project_labor_cost,
            project_subcontract_cost=tree.project_subcontract_cost,
            project_actual_cost=tree.project_actual_cost,
            project_wbs_allocated_cost=allocated,
            project_wbs_unallocated_cost=unallocated,
            project_consistent=_money(allocated + unallocated) == tree.project_actual_cost,
        )

    # -- 项目级 WBS 未分配实际成本明细穿透（P1-INTEGRATION-047） -----------

    def unallocated_breakdown(self, project_id: str) -> UnallocatedCostBreakdown:
        """返回项目级 WBS 未分配实际成本明细、三类分类汇总与金额守恒核对。

        三类来源分别读取，单一来源读取失败时独立标记不可用并给出原因，其余来源照常展示；
        不因明细查询失败而返回看似核对成功的 0 元。只读，不修改任何上游数据。
        """
        self._projects.get(project_id)
        tasks = self._wbs.list_tasks(project_id)
        known = {task.id for task in tasks}

        lines: list[UnallocatedCostLine] = []
        categories: list[UnallocatedCategorySummary] = []
        project_material = ZERO
        project_labor = ZERO
        project_subcontract = ZERO

        def build(
            category: UnallocatedCategory,
            reader: Callable[[], tuple[list[UnallocatedCostLine], UnallocatedCategorySummary]],
        ) -> UnallocatedCategorySummary:
            label = UNALLOCATED_CATEGORY_LABELS[category]
            try:
                built_lines, summary = reader()
            except Exception as exc:  # 单一来源不可用：独立标记，其余来源照常展示
                categories.append(
                    UnallocatedCategorySummary(
                        category=category,
                        category_label=label,
                        available=False,
                        reason=f"{label}未分配明细不可用：{type(exc).__name__}",
                        conserved=False,
                    )
                )
                return categories[-1]
            lines.extend(built_lines)
            categories.append(summary)
            return summary

        def read_material() -> tuple[list[UnallocatedCostLine], UnallocatedCategorySummary]:
            material_lines, material_summary = self._unallocated_material(project_id, known)
            return material_lines, UnallocatedCategorySummary(
                category="material",
                category_label=UNALLOCATED_CATEGORY_LABELS["material"],
                unallocated_cost=_money(material_summary["unallocated"]),
                unallocated_count=material_summary["unallocated_count"],
                project_cost=_money(material_summary["allocated"]),
                allocated_cost=_money(material_summary["wbs_allocated"]),
                conserved=_money(
                    material_summary["wbs_allocated"] + material_summary["unallocated"]
                )
                == _money(material_summary["allocated"]),
            )

        def read_labor() -> tuple[list[UnallocatedCostLine], UnallocatedCategorySummary]:
            labor_lines, labor_summary = self._unallocated_labor(project_id, known)
            return labor_lines, UnallocatedCategorySummary(
                category="labor",
                category_label=UNALLOCATED_CATEGORY_LABELS["labor"],
                unallocated_cost=_money(labor_summary["unallocated"]),
                unallocated_count=labor_summary["unallocated_count"],
                project_cost=_money(labor_summary["allocated"]),
                allocated_cost=_money(labor_summary["wbs_allocated"]),
                conserved=_money(labor_summary["wbs_allocated"] + labor_summary["unallocated"])
                == _money(labor_summary["allocated"]),
                source_changed_cost=_money(labor_summary["changed_amount"]),
                source_changed_count=labor_summary["changed_count"],
            )

        def read_subcontract() -> tuple[list[UnallocatedCostLine], UnallocatedCategorySummary]:
            sub_lines, sub_summary = self._unallocated_subcontract(project_id, known)
            return sub_lines, UnallocatedCategorySummary(
                category="subcontract",
                category_label=UNALLOCATED_CATEGORY_LABELS["subcontract"],
                unallocated_cost=_money(sub_summary["unallocated"]),
                unallocated_count=sub_summary["unallocated_count"],
                project_cost=_money(sub_summary["allocated"]),
                allocated_cost=_money(sub_summary["wbs_allocated"]),
                conserved=_money(sub_summary["wbs_allocated"] + sub_summary["unallocated"])
                == _money(sub_summary["allocated"]),
            )

        material_summary = build("material", read_material)
        labor_summary = build("labor", read_labor)
        subcontract_summary = build("subcontract", read_subcontract)
        project_material = _money(material_summary.project_cost)
        project_labor = _money(labor_summary.project_cost)
        project_subcontract = _money(subcontract_summary.project_cost)

        all_available = all(item.available for item in categories)
        allocated = _money(
            material_summary.allocated_cost
            + labor_summary.allocated_cost
            + subcontract_summary.allocated_cost
        )
        unallocated = _money(
            material_summary.unallocated_cost
            + labor_summary.unallocated_cost
            + subcontract_summary.unallocated_cost
        )
        project_actual = _money(project_material + project_labor + project_subcontract)
        return UnallocatedCostBreakdown(
            project_id=project_id,
            categories=categories,
            lines=sorted(lines, key=lambda line: (line.business_date, line.source_code)),
            project_material_cost=project_material,
            project_labor_cost=project_labor,
            project_subcontract_cost=project_subcontract,
            project_actual_cost=project_actual,
            project_wbs_allocated_cost=allocated,
            project_wbs_unallocated_cost=unallocated,
            project_consistent=all_available and _money(allocated + unallocated) == project_actual,
            source_changed_labor_cost=labor_summary.source_changed_cost,
            source_changed_labor_count=labor_summary.source_changed_count,
        )

    def _unallocated_material(
        self, project_id: str, known: set[str]
    ) -> tuple[list[UnallocatedCostLine], dict[str, Any]]:
        """未分配材料：没有有效 WBS 任务归属的材料成本归集记录净额。"""
        records = self._materials.list_all(project_id)
        reversals = self._materials.list_reversals(project_id)
        by_original: dict[str, list[MaterialCostReversalRecord]] = {}
        for reversal in reversals:
            by_original.setdefault(reversal.original_allocation_id, []).append(reversal)
        lines: list[UnallocatedCostLine] = []
        wbs_allocated = ZERO
        unallocated = ZERO
        unallocated_count = 0
        for record in records:
            related = by_original.get(record.id, [])
            reversed_amount = _money(sum((item.amount for item in related), ZERO))
            reversed_quantity = sum((item.quantity for item in related), Decimal("0.000"))
            net = _money(record.amount - reversed_amount)
            if record.wbs_task_id and record.wbs_task_id in known:
                wbs_allocated = _money(wbs_allocated + net)
                continue
            unallocated = _money(unallocated + net)
            unallocated_count += 1
            lines.append(
                self._unallocated_material_line(record, reversed_amount, reversed_quantity, net)
            )
        return lines, {
            "allocated": _money(wbs_allocated + unallocated),
            "wbs_allocated": wbs_allocated,
            "unallocated": unallocated,
            "unallocated_count": unallocated_count,
        }

    @staticmethod
    def _unallocated_material_line(
        record: MaterialCostAllocationRecord,
        reversed_amount: Decimal,
        reversed_quantity: Decimal,
        net: Decimal,
    ) -> UnallocatedCostLine:
        reversed_ = reversed_amount > ZERO
        if record.wbs_task_id is None:
            reason = "NO_WBS_ALLOCATION"
        else:
            reason = "WBS_ALLOCATION_INVALID"
        note = f"施工日志 {record.log_no}，来源 {record.price_source}".strip("，")
        if reversed_:
            note = f"{note}；已冲正 {reversed_amount}，按净额 {net} 计入"
        return UnallocatedCostLine(
            category="material",
            category_label=UNALLOCATED_CATEGORY_LABELS["material"],
            business_date=record.log_date,
            source_code=record.log_no,
            source_name=f"{record.material_code} {record.material_name}".strip(),
            amount=net,
            valid_status="reversed" if reversed_ else "valid",
            valid_status_label=(f"部分冲正 {reversed_amount}，按净额计入" if reversed_ else "有效"),
            counted=True,
            source_record_id=record.id,
            unallocated_reason=reason,
            unallocated_reason_label=UNALLOCATED_REASON_LABELS[reason],
            material_allocation_id=record.id,
            material_log_no=record.log_no,
            material_log_date=record.log_date,
            material_code=record.material_code,
            material_name=record.material_name,
            material_specification=record.specification,
            material_quantity=_money_quantity(record.quantity - reversed_quantity),
            material_reversed_amount=reversed_amount,
            note=note,
        )

    def _unallocated_labor(
        self, project_id: str, known: set[str]
    ) -> tuple[list[UnallocatedCostLine], dict[str, Any]]:
        """未分配人工费：没有有效 WBS 任务归属的人工费分摊记录。"""
        records = self._labor.list_records(project_id)
        expenses = {expense.id: expense for expense in self._costs.list_expenses(project_id)}
        lines: list[UnallocatedCostLine] = []
        wbs_allocated = ZERO
        unallocated = ZERO
        unallocated_count = 0
        changed = [item for item in records if item.source_changed]
        for record in records:
            if record.source_changed:
                # 来源已变化：保留可追溯信息，但单独披露，不计入有效未分配金额
                lines.append(self._unallocated_labor_line(record, expenses))
                continue
            if record.wbs_task_id in known:
                wbs_allocated = _money(wbs_allocated + record.amount)
                continue
            unallocated = _money(unallocated + record.amount)
            unallocated_count += 1
            lines.append(self._unallocated_labor_line(record, expenses))
        return lines, {
            "allocated": _money(wbs_allocated + unallocated),
            "wbs_allocated": wbs_allocated,
            "unallocated": unallocated,
            "unallocated_count": unallocated_count,
            "changed_count": len(changed),
            "changed_amount": _money(sum((item.amount for item in changed), ZERO)),
        }

    @staticmethod
    def _unallocated_labor_line(
        record: LaborCostAllocationRecord, expenses: dict[str, Any]
    ) -> UnallocatedCostLine:
        """人工费未分配明细：业务日期取来源支出 spent_on，登记时间取 created_at。"""
        expense = expenses.get(record.expense_id)
        spent_on = getattr(expense, "spent_on", None)
        raw_date = spent_on.isoformat() if spent_on is not None else ""
        business_date, date_status, date_note = _resolve_business_date(raw_date)
        if record.source_changed:
            reason = "SOURCE_CHANGED"
            note = record.source_changed_reason or "来源已变化"
        elif record.wbs_task_id is None:
            reason = "NO_WBS_ALLOCATION"
            note = record.note
        else:
            reason = "WBS_ALLOCATION_INVALID"
            note = record.note
        if date_note:
            note = f"{note}；{date_note}" if note else date_note
        return UnallocatedCostLine(
            category="labor",
            category_label=UNALLOCATED_CATEGORY_LABELS["labor"],
            business_date=business_date,
            business_date_status=date_status,
            allocation_created_at=record.created_at.isoformat(),
            source_code=record.expense_code,
            source_name=record.expense_name,
            amount=record.amount,
            valid_status="source_changed" if record.source_changed else "valid",
            valid_status_label=("来源已变更，不计入有效成本" if record.source_changed else "有效"),
            counted=not record.source_changed,
            source_record_id=record.id,
            unallocated_reason=reason,
            unallocated_reason_label=UNALLOCATED_REASON_LABELS[reason],
            labor_allocation_id=record.id,
            labor_expense_id=record.expense_id,
            labor_expense_code=record.expense_code,
            labor_expense_name=record.expense_name,
            labor_wage_id=record.wage_id,
            labor_conversion_id=record.labor_conversion_id,
            labor_source_changed=record.source_changed,
            note=note,
        )

    def _unallocated_subcontract(
        self, project_id: str, known: set[str]
    ) -> tuple[list[UnallocatedCostLine], dict[str, Any]]:
        """未分配专业分包费：已确认但没有有效 WBS 归集记录的专业分包费支出。"""
        index = self._subcontract_wbs_index(project_id, known)
        confirmed = [
            expense
            for expense, _subject in self._subcontract_expenses(project_id)
            if expense.status == "confirmed"
        ]
        # 历史归集记录（含被取代的），用于区分“从未归集”与“归集已撤销/失效”
        history: list[Any] = []
        if self._subcontract_wbs is not None:
            list_records = getattr(self._subcontract_wbs, "list_records", None)
            history = list_records(project_id) if callable(list_records) else []
        history_by_expense: dict[str, list[Any]] = {}
        for item in history:
            history_by_expense.setdefault(item.expense_id, []).append(item)
        lines: list[UnallocatedCostLine] = []
        wbs_allocated = ZERO
        unallocated = ZERO
        unallocated_count = 0
        for expense in confirmed:
            entry = index.get(expense.id)
            task = entry[1] if entry is not None else None
            if task is not None:
                wbs_allocated = _money(wbs_allocated + expense.amount)
                continue
            unallocated = _money(unallocated + expense.amount)
            unallocated_count += 1
            past = history_by_expense.get(expense.id, [])
            if past:
                reason: UnallocatedReasonCode = "WBS_ALLOCATION_REMOVED"
            else:
                reason = "NO_WBS_ALLOCATION"
            lines.append(self._unallocated_subcontract_line(expense, reason))
        return lines, {
            "allocated": _money(wbs_allocated + unallocated),
            "wbs_allocated": wbs_allocated,
            "unallocated": unallocated,
            "unallocated_count": unallocated_count,
        }

    @staticmethod
    def _unallocated_subcontract_line(
        expense: Any, reason: UnallocatedReasonCode
    ) -> UnallocatedCostLine:
        return UnallocatedCostLine(
            category="subcontract",
            category_label=UNALLOCATED_CATEGORY_LABELS["subcontract"],
            business_date=expense.spent_on.isoformat() if expense.spent_on else "",
            source_code=expense.code,
            source_name=expense.name,
            amount=_money(expense.amount),
            valid_status="corrected" if expense.corrected_at is not None else "valid",
            valid_status_label=(
                "支出已更正，按更正后金额" if expense.corrected_at is not None else "有效"
            ),
            counted=True,
            source_record_id=expense.id,
            unallocated_reason=reason,
            unallocated_reason_label=UNALLOCATED_REASON_LABELS[reason],
            subcontract_expense_id=expense.id,
            subcontract_expense_code=expense.code,
            subcontract_expense_name=expense.name,
            subcontract_payee=expense.payee,
            subcontract_allocation_status="unallocated",
            note=expense.payee,
        )

    # -- 项目实际成本综合明细台账（P1-INTEGRATION-048） ---------------------

    def export_cost_ledger(
        self,
        project_id: str,
        *,
        category: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
        wbs_task_id: str | None = None,
        allocation_status: str | None = None,
        valid_status: str | None = None,
        keyword: str | None = None,
    ) -> CostLedgerExport:
        """导出项目实际成本综合明细台账（P1-INTEGRATION-050，只读）。

        复用 :meth:`project_cost_ledger` 的完整筛选逻辑，**不传分页参数**，因此始终得到
        符合当前筛选条件的全部明细（``total_lines`` 与 ``lines`` 等长）。汇总、守恒与
        项目总额沿用原方法返回值，不重新计算。超过导出上限时显式报错，绝不静默截断。
        """
        self._validate_export_dates(date_from, date_to)
        ledger = self.project_cost_ledger(
            project_id,
            category=category,
            date_from=date_from,
            date_to=date_to,
            wbs_task_id=wbs_task_id,
            allocation_status=allocation_status,
            valid_status=valid_status,
            keyword=keyword,
        )
        if ledger.total_lines > LEDGER_EXPORT_MAX_ROWS:
            raise BusinessRuleError(
                f"导出记录数 {ledger.total_lines} 超过导出上限 {LEDGER_EXPORT_MAX_ROWS}，"
                "请缩小筛选条件后重试"
            )
        filters = {
            "category": category or "",
            "date_from": date_from or "",
            "date_to": date_to or "",
            "wbs_task_id": wbs_task_id or "",
            "allocation_status": allocation_status or "",
            "valid_status": valid_status or "",
            "keyword": keyword or "",
        }
        return CostLedgerExport(
            project_id=project_id,
            generated_at=datetime.now(UTC).isoformat(),
            filters=filters,
            total_lines=ledger.total_lines,
            lines=ledger.lines,
            unavailable_categories=[
                item.category_label for item in ledger.categories if not item.available
            ],
        )

    @staticmethod
    def _validate_export_dates(date_from: str | None, date_to: str | None) -> None:
        """导出时拒绝非法日期筛选（只校验参数，不改变查询口径）。"""
        for name, value in (("date_from", date_from), ("date_to", date_to)):
            if not value:
                continue
            try:
                parsed = date.fromisoformat(value)
            except ValueError as exc:
                raise BusinessRuleError(f"{name} 必须是 YYYY-MM-DD 格式的合法日期") from exc
            if parsed.isoformat() != value:
                raise BusinessRuleError(f"{name} 必须是 YYYY-MM-DD 格式的合法日期")

    def project_cost_ledger(
        self,
        project_id: str,
        *,
        category: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
        wbs_task_id: str | None = None,
        allocation_status: str | None = None,
        valid_status: str | None = None,
        keyword: str | None = None,
        page: int | None = None,
        page_size: int | None = None,
    ) -> ProjectCostLedger:
        """项目实际成本综合明细台账：三类来源统一展示 + 汇总核对 + 筛选/分页。

        筛选只改变 ``lines``；``categories`` 汇总与项目总额始终基于完整数据。
        单一来源读取失败时该类标记不可用、``reconciled=false`` 并给出原因，其余来源照常展示。
        """
        self._projects.get(project_id)
        if category and category not in LEDGER_CATEGORY_LABELS:
            raise BusinessRuleError("成本类别只能是 material、labor 或 subcontract")
        if allocation_status and allocation_status not in LEDGER_ALLOCATION_STATUS_LABELS:
            raise BusinessRuleError("分配状态只能是 allocated 或 unallocated")
        if valid_status and valid_status not in LEDGER_VALID_STATUS_LABELS:
            raise BusinessRuleError("有效状态只能是 valid、source_changed、reversed 或 corrected")
        if (page is None) != (page_size is None):
            raise BusinessRuleError("分页参数 page 与 page_size 必须同时提供或同时省略")
        tasks = {task.id: task for task in self._wbs.list_tasks(project_id)}

        lines: list[ProjectCostLedgerLine] = []
        categories: list[LedgerCategorySummary] = []

        def build(
            cat: LedgerCategory,
            reader: Callable[[], tuple[list[ProjectCostLedgerLine], LedgerCategorySummary]],
        ) -> LedgerCategorySummary:
            label = LEDGER_CATEGORY_LABELS[cat]
            try:
                built_lines, summary = reader()
            except Exception as exc:  # 单一来源不可用：独立标记，其余来源照常展示
                categories.append(
                    LedgerCategorySummary(
                        category=cat,
                        category_label=label,
                        available=False,
                        reason=f"{label}台账不可用：{type(exc).__name__}",
                        conserved=False,
                    )
                )
                return categories[-1]
            lines.extend(built_lines)
            categories.append(summary)
            return summary

        def read_material() -> tuple[list[ProjectCostLedgerLine], LedgerCategorySummary]:
            built, allocated, unallocated, allocated_count, unallocated_count = (
                self._ledger_material(project_id, tasks)
            )
            return built, LedgerCategorySummary(
                category="material",
                category_label=LEDGER_CATEGORY_LABELS["material"],
                project_cost=_money(allocated + unallocated),
                allocated_cost=allocated,
                unallocated_cost=unallocated,
                allocated_count=allocated_count,
                unallocated_count=unallocated_count,
                line_count=len(built),
            )

        def read_labor() -> tuple[list[ProjectCostLedgerLine], LedgerCategorySummary]:
            built, allocated, unallocated, changed_amount, changed_count = self._ledger_labor(
                project_id, tasks
            )
            return built, LedgerCategorySummary(
                category="labor",
                category_label=LEDGER_CATEGORY_LABELS["labor"],
                project_cost=_money(allocated + unallocated),
                allocated_cost=allocated,
                unallocated_cost=unallocated,
                allocated_count=sum(
                    1 for line in built if line.allocation_status == "allocated" and line.counted
                ),
                unallocated_count=sum(
                    1 for line in built if line.allocation_status == "unallocated" and line.counted
                ),
                source_changed_cost=changed_amount,
                source_changed_count=changed_count,
                line_count=len(built),
            )

        def read_subcontract() -> tuple[list[ProjectCostLedgerLine], LedgerCategorySummary]:
            built, allocated, unallocated, allocated_count, unallocated_count = (
                self._ledger_subcontract(project_id, tasks)
            )
            return built, LedgerCategorySummary(
                category="subcontract",
                category_label=LEDGER_CATEGORY_LABELS["subcontract"],
                project_cost=_money(allocated + unallocated),
                allocated_cost=allocated,
                unallocated_cost=unallocated,
                allocated_count=allocated_count,
                unallocated_count=unallocated_count,
                line_count=len(built),
            )

        build("material", read_material)
        build("labor", read_labor)
        build("subcontract", read_subcontract)

        project_material = _money(categories[0].project_cost)
        project_labor = _money(categories[1].project_cost)
        project_subcontract = _money(categories[2].project_cost)
        project_actual = _money(project_material + project_labor + project_subcontract)
        allocated_total = _money(sum((item.allocated_cost for item in categories), ZERO))
        unallocated_total = _money(sum((item.unallocated_cost for item in categories), ZERO))
        all_available = all(item.available for item in categories)
        reconciled = all_available and _money(allocated_total + unallocated_total) == project_actual
        # 各类守恒：已分配 + 未分配 必须等于该来源的项目实际成本（分类汇总基于完整数据）
        for item in categories:
            if item.available:
                item.conserved = _money(item.allocated_cost + item.unallocated_cost) == _money(
                    item.project_cost
                )
        changed_amount = categories[1].source_changed_cost
        changed_count = categories[1].source_changed_count

        filtered = self._filter_ledger_lines(
            lines,
            category=category,
            date_from=date_from,
            date_to=date_to,
            wbs_task_id=wbs_task_id,
            allocation_status=allocation_status,
            valid_status=valid_status,
            keyword=keyword,
        )
        ordered = sorted(
            filtered,
            key=lambda line: (
                line.business_date,
                line.source_code,
                line.category,
                line.source_record_id,
            ),
        )
        total_lines = len(ordered)
        paged = ordered
        if page is not None and page_size is not None:
            start = (page - 1) * page_size
            paged = ordered[start : start + page_size]
        return ProjectCostLedger(
            project_id=project_id,
            categories=categories,
            lines=paged,
            total_lines=total_lines,
            page=page,
            page_size=page_size,
            project_material_cost=project_material,
            project_labor_cost=project_labor,
            project_subcontract_cost=project_subcontract,
            project_actual_cost=project_actual,
            allocated_cost=allocated_total,
            unallocated_cost=unallocated_total,
            source_changed_labor_cost=changed_amount,
            source_changed_labor_count=changed_count,
            reconciled=reconciled,
            reconcile_message=("" if reconciled else "来源不可用或金额核对不成立，请查看分类原因"),
        )

    @staticmethod
    def _ledger_task(
        tasks: dict[str, Any], task_id: str | None
    ) -> tuple[bool, str | None, str | None, str | None]:
        """返回 (是否有效分配, task_id, task_code, task_name)。"""
        if task_id and task_id in tasks:
            task = tasks[task_id]
            return True, task_id, task.code, task.name
        return False, None, None, None

    def _ledger_material(
        self, project_id: str, tasks: dict[str, Any]
    ) -> tuple[list[ProjectCostLedgerLine], Decimal, Decimal, int, int]:
        records = self._materials.list_all(project_id)
        reversals = self._materials.list_reversals(project_id)
        by_original: dict[str, list[MaterialCostReversalRecord]] = {}
        for reversal in reversals:
            by_original.setdefault(reversal.original_allocation_id, []).append(reversal)
        lines: list[ProjectCostLedgerLine] = []
        allocated = ZERO
        unallocated = ZERO
        allocated_count = 0
        unallocated_count = 0
        for record in records:
            related = by_original.get(record.id, [])
            reversed_amount = _money(sum((item.amount for item in related), ZERO))
            reversed_quantity = sum((item.quantity for item in related), Decimal("0.000"))
            net = _money(record.amount - reversed_amount)
            is_allocated, task_id, task_code, task_name = self._ledger_task(
                tasks, record.wbs_task_id
            )
            if is_allocated:
                allocated = _money(allocated + net)
                allocated_count += 1
            else:
                unallocated = _money(unallocated + net)
                unallocated_count += 1
            reversed_ = reversed_amount > ZERO
            lines.append(
                ProjectCostLedgerLine(
                    category="material",
                    category_label=LEDGER_CATEGORY_LABELS["material"],
                    business_date=record.log_date,
                    source_code=record.log_no,
                    source_name=f"{record.material_code} {record.material_name}".strip(),
                    amount=net,
                    wbs_task_id=task_id,
                    wbs_task_code=task_code,
                    wbs_task_name=task_name,
                    allocation_status="allocated" if is_allocated else "unallocated",
                    allocation_status_label=LEDGER_ALLOCATION_STATUS_LABELS[
                        "allocated" if is_allocated else "unallocated"
                    ],
                    valid_status="reversed" if reversed_ else "valid",
                    valid_status_label=(
                        f"已冲正 {reversed_amount}，按净额计入" if reversed_ else "有效"
                    ),
                    counted=True,
                    source_record_id=record.id,
                    source_reference=record.log_no,
                    material_allocation_id=record.id,
                    material_log_no=record.log_no,
                    material_log_date=record.log_date,
                    material_code=record.material_code,
                    material_name=record.material_name,
                    material_specification=record.specification,
                    material_quantity=_money_quantity(record.quantity - reversed_quantity),
                    material_reversed_amount=reversed_amount,
                    note=(
                        f"施工日志 {record.log_no}"
                        + (f"；已冲正 {reversed_amount}，按净额 {net} 计入" if reversed_ else "")
                    ),
                )
            )
        return lines, allocated, unallocated, allocated_count, unallocated_count

    def _ledger_labor(
        self, project_id: str, tasks: dict[str, Any]
    ) -> tuple[list[ProjectCostLedgerLine], Decimal, Decimal, Decimal, int]:
        records = self._labor.list_records(project_id)
        expenses = {expense.id: expense for expense in self._costs.list_expenses(project_id)}
        lines: list[ProjectCostLedgerLine] = []
        allocated = ZERO
        unallocated = ZERO
        changed = ZERO
        changed_count = 0
        for record in records:
            expense = expenses.get(record.expense_id)
            spent_on = getattr(expense, "spent_on", None)
            raw_date = spent_on.isoformat() if spent_on is not None else ""
            business_date, date_status, date_note = _resolve_business_date(raw_date)
            is_allocated, task_id, task_code, task_name = self._ledger_task(
                tasks, record.wbs_task_id
            )
            if record.source_changed:
                changed = _money(changed + record.amount)
                changed_count += 1
                counted = False
            else:
                counted = True
                if is_allocated:
                    allocated = _money(allocated + record.amount)
                else:
                    unallocated = _money(unallocated + record.amount)
            note = record.source_changed_reason or record.note
            if date_note:
                note = f"{note}；{date_note}" if note else date_note
            lines.append(
                ProjectCostLedgerLine(
                    category="labor",
                    category_label=LEDGER_CATEGORY_LABELS["labor"],
                    business_date=business_date,
                    business_date_status=date_status,
                    allocation_created_at=record.created_at.isoformat(),
                    source_code=record.expense_code,
                    source_name=record.expense_name,
                    amount=record.amount,
                    wbs_task_id=task_id,
                    wbs_task_code=task_code,
                    wbs_task_name=task_name,
                    allocation_status="allocated" if is_allocated else "unallocated",
                    allocation_status_label=LEDGER_ALLOCATION_STATUS_LABELS[
                        "allocated" if is_allocated else "unallocated"
                    ],
                    valid_status="source_changed" if record.source_changed else "valid",
                    valid_status_label=(
                        "来源已变更，不计入有效成本" if record.source_changed else "有效"
                    ),
                    counted=counted,
                    source_record_id=record.id,
                    source_reference=record.expense_id,
                    labor_allocation_id=record.id,
                    labor_expense_id=record.expense_id,
                    labor_expense_code=record.expense_code,
                    labor_expense_name=record.expense_name,
                    labor_wage_id=record.wage_id,
                    labor_conversion_id=record.labor_conversion_id,
                    labor_source_changed=record.source_changed,
                    note=note,
                )
            )
        return lines, allocated, unallocated, changed, changed_count

    def _ledger_subcontract(
        self, project_id: str, tasks: dict[str, Any]
    ) -> tuple[list[ProjectCostLedgerLine], Decimal, Decimal, int, int]:
        index = self._subcontract_wbs_index(project_id, set(tasks))
        confirmed = [
            expense
            for expense, _subject in self._subcontract_expenses(project_id)
            if expense.status == "confirmed"
        ]
        lines: list[ProjectCostLedgerLine] = []
        allocated = ZERO
        unallocated = ZERO
        allocated_count = 0
        unallocated_count = 0
        for expense in confirmed:
            entry = index.get(expense.id)
            task = entry[1] if entry is not None else None
            record = entry[0] if entry is not None else None
            if task is not None:
                is_allocated = True
                task_id, task_code, task_name = task.id, task.code, task.name
                allocated = _money(allocated + expense.amount)
                allocated_count += 1
            else:
                is_allocated = False
                task_id = task_code = task_name = None
                unallocated = _money(unallocated + expense.amount)
                unallocated_count += 1
            corrected = expense.corrected_at is not None
            lines.append(
                ProjectCostLedgerLine(
                    category="subcontract",
                    category_label=LEDGER_CATEGORY_LABELS["subcontract"],
                    business_date=expense.spent_on.isoformat() if expense.spent_on else "",
                    source_code=expense.code,
                    source_name=expense.name,
                    amount=_money(expense.amount),
                    wbs_task_id=task_id,
                    wbs_task_code=task_code,
                    wbs_task_name=task_name,
                    allocation_status="allocated" if is_allocated else "unallocated",
                    allocation_status_label=LEDGER_ALLOCATION_STATUS_LABELS[
                        "allocated" if is_allocated else "unallocated"
                    ],
                    valid_status="corrected" if corrected else "valid",
                    valid_status_label=("支出已更正，按更正后金额" if corrected else "有效"),
                    counted=True,
                    source_record_id=expense.id,
                    source_reference=(record.id if record is not None else expense.id),
                    subcontract_expense_id=expense.id,
                    subcontract_expense_code=expense.code,
                    subcontract_expense_name=expense.name,
                    subcontract_payee=expense.payee,
                    subcontract_allocation_record_id=(record.id if record is not None else None),
                    subcontract_allocation_operation=(
                        getattr(record, "operation", None) if record is not None else None
                    ),
                    note=expense.payee,
                )
            )
        return lines, allocated, unallocated, allocated_count, unallocated_count

    @staticmethod
    def _filter_ledger_lines(
        lines: list[ProjectCostLedgerLine],
        *,
        category: str | None,
        date_from: str | None,
        date_to: str | None,
        wbs_task_id: str | None,
        allocation_status: str | None,
        valid_status: str | None,
        keyword: str | None,
    ) -> list[ProjectCostLedgerLine]:
        result = list(lines)
        if category:
            result = [line for line in result if line.category == category]
        if date_from:
            result = [
                line
                for line in result
                if line.business_date_status == "ok" and line.business_date >= date_from
            ]
        if date_to:
            result = [
                line
                for line in result
                if line.business_date_status == "ok" and line.business_date <= date_to
            ]
        if wbs_task_id:
            result = [line for line in result if line.wbs_task_id == wbs_task_id]
        if allocation_status:
            result = [line for line in result if line.allocation_status == allocation_status]
        if valid_status:
            result = [line for line in result if line.valid_status == valid_status]
        if keyword:
            needle = keyword.strip().lower()
            result = [
                line
                for line in result
                if needle in (line.source_code or "").lower()
                or needle in (line.source_name or "").lower()
                or needle in (line.source_reference or "").lower()
                or needle in (line.source_record_id or "").lower()
                or needle in (line.note or "").lower()
            ]
        return result

    @staticmethod
    def _is_descendant(nodes: list[ActualCostNode], ancestor_id: str, task_id: str) -> bool:
        """沿 parent 链向上判断 ``task_id`` 是否位于 ``ancestor_id`` 之下。"""
        parents = {node.wbs_task_id: node.parent_id for node in nodes}
        current = parents.get(task_id)
        while current is not None:
            if current == ancestor_id:
                return True
            current = parents.get(current)
        return False

    @staticmethod
    def _material_breakdown_line(line: WbsMaterialCostLine) -> WbsCostBreakdownLine:
        reversed_ = line.reversed_amount > ZERO
        return WbsCostBreakdownLine(
            category="material",
            category_label=CATEGORY_LABELS["material"],
            business_date=line.log_date,
            source_code=line.log_no,
            source_name=f"{line.material_code} {line.material_name}".strip(),
            amount=line.net_amount,
            valid_status="reversed" if reversed_ else "valid",
            valid_status_label=(
                f"部分冲正 {line.reversed_amount}，按净额计入" if reversed_ else "有效"
            ),
            counted=True,
            source_record_id=line.allocation_id,
            material_allocation_id=line.allocation_id,
            material_reversed_amount=line.reversed_amount,
            material_log_no=line.log_no,
            note=f"施工日志 {line.log_no}，来源 {line.price_source}".strip("，"),
        )

    @staticmethod
    def _labor_breakdown_line(
        line: WbsLaborCostLineOut,
        expenses: dict[str, Any] | None = None,
    ) -> WbsCostBreakdownLine:
        """人工费穿透明细：业务日期取来源成本支出的 ``spent_on``，分摊登记时间保留 ``created_at``。

        来源支出不存在、日期缺失或不可解析时，业务日期留空并标记不可用，绝不用当前日期或
        分摊登记日期补值；金额、有效性与 WBS 归属口径不变。
        """
        expense = (expenses or {}).get(line.expense_id)
        spent_on = getattr(expense, "spent_on", None)
        raw_date = spent_on.isoformat() if spent_on is not None else ""
        business_date, date_status, date_note = _resolve_business_date(raw_date)
        note = line.source_changed_reason or line.note
        if date_note:
            note = f"{note}；{date_note}" if note else date_note
        return WbsCostBreakdownLine(
            category="labor",
            category_label=CATEGORY_LABELS["labor"],
            business_date=business_date,
            business_date_status=date_status,
            allocation_created_at=line.created_at,
            source_code=line.expense_code,
            source_name=line.expense_name,
            amount=line.amount,
            valid_status=line.status,
            valid_status_label=(
                "来源已变更，不计入" if line.status == "source_changed" else "有效"
            ),
            counted=line.counted,
            source_record_id=line.allocation_id,
            labor_allocation_id=line.allocation_id,
            labor_wage_id=line.wage_id,
            labor_conversion_id=line.labor_conversion_id,
            note=note,
        )

    @staticmethod
    def _subcontract_breakdown_line(line: WbsSubcontractCostLineOut) -> WbsCostBreakdownLine:
        return WbsCostBreakdownLine(
            category="subcontract",
            category_label=CATEGORY_LABELS["subcontract"],
            business_date=line.spent_on,
            source_code=line.expense_code,
            source_name=line.expense_name,
            amount=line.amount,
            valid_status="corrected" if line.corrected else "valid",
            valid_status_label="支出已更正，按更正后金额" if line.corrected else "有效",
            counted=True,
            source_record_id=line.allocation_record_id,
            subcontract_allocation_record_id=line.allocation_record_id,
            subcontract_expense_id=line.expense_id,
            subcontract_operation=line.allocation_operation,
            note=line.payee,
        )

    # -- 材料净额 ----------------------------------------------------------

    def _material_net(
        self, project_id: str, known: set[str]
    ) -> tuple[dict[str, list[WbsMaterialCostLine]], dict[str, Any]]:
        records = self._materials.list_all(project_id)
        reversals = self._materials.list_reversals(project_id)
        by_original: dict[str, list[MaterialCostReversalRecord]] = {}
        for reversal in reversals:
            by_original.setdefault(reversal.original_allocation_id, []).append(reversal)
        by_task: dict[str, list[WbsMaterialCostLine]] = {}
        wbs_allocated = ZERO
        unallocated = ZERO
        unallocated_count = 0
        for record in records:
            related = by_original.get(record.id, [])
            reversed_amount = _money(sum((item.amount for item in related), ZERO))
            reversed_quantity = sum((item.quantity for item in related), Decimal("0.000"))
            net = _money(record.amount - reversed_amount)
            # 没有 WBS 任务 ID（或不属于本项目任务集合）时保留为项目级未分配成本
            if record.wbs_task_id and record.wbs_task_id in known:
                by_task.setdefault(record.wbs_task_id, []).append(
                    self._material_line(record, reversed_quantity, reversed_amount, net)
                )
                wbs_allocated = _money(wbs_allocated + net)
            else:
                unallocated = _money(unallocated + net)
                unallocated_count += 1
        return by_task, {
            "allocated": _money(wbs_allocated + unallocated),
            "wbs_allocated": wbs_allocated,
            "unallocated": unallocated,
            "unallocated_count": unallocated_count,
            "record_count": len(records),
            "reversal_count": len(reversals),
            "reversed_amount": _money(sum((item.amount for item in reversals), ZERO)),
        }

    def _material_line(
        self,
        record: MaterialCostAllocationRecord,
        reversed_quantity: Decimal,
        reversed_amount: Decimal,
        net: Decimal,
    ) -> WbsMaterialCostLine:
        return WbsMaterialCostLine(
            allocation_id=record.id,
            site_log_id=record.site_log_id,
            log_no=record.log_no,
            log_date=record.log_date,
            usage_record_id=record.usage_record_id,
            movement_id=record.movement_id,
            allocation_source_id=record.allocation_id,
            material_id=record.material_id,
            material_code=record.material_code,
            material_name=record.material_name,
            specification=record.specification,
            unit=record.unit,
            category_name=record.category_name,
            quantity=record.quantity,
            unit_price=record.unit_price,
            tax_rate=record.tax_rate,
            amount=record.amount,
            reversed_quantity=reversed_quantity,
            reversed_amount=reversed_amount,
            net_amount=net,
            price_source=record.price_source,
            order_code=record.order_code,
            order_line_id=record.order_line_id,
            receipt_id=record.receipt_id,
            procurement_receipt_id=record.procurement_receipt_id,
            reversal_count=1 if reversed_amount > ZERO else 0,
            created_at=record.created_at.isoformat(),
        )

    # -- 人工费有效口径 ----------------------------------------------------

    def _labor_valid(
        self, project_id: str, known: set[str]
    ) -> tuple[dict[str, list[WbsLaborCostLineOut]], dict[str, Any]]:
        """按有效 / 来源已变更拆分人工费记录。

        * ``source_changed=false``：计入有效成本；关联本项目任务则进入节点，否则单列为
          WBS 未分配有效人工费（不自动分配到根任务、不丢弃）。
        * ``source_changed=true``：明细保留在关联节点的 ``labor_lines`` 中并标记
          ``counted=false``，不计入任何有效金额，仅按节点与项目分别统计数量和金额。
        """
        records = self._labor.list_records(project_id)
        by_task: dict[str, list[WbsLaborCostLineOut]] = {}
        wbs_allocated = ZERO
        unallocated = ZERO
        unallocated_count = 0
        valid_count = 0
        changed = [item for item in records if item.source_changed]
        for record in records:
            if record.wbs_task_id in known:
                by_task.setdefault(record.wbs_task_id, []).append(self._labor_line(record))
            if record.source_changed:
                continue
            valid_count += 1
            if record.wbs_task_id in known:
                wbs_allocated = _money(wbs_allocated + record.amount)
            else:
                unallocated = _money(unallocated + record.amount)
                unallocated_count += 1
        return by_task, {
            "allocated": _money(wbs_allocated + unallocated),
            "wbs_allocated": wbs_allocated,
            "unallocated": unallocated,
            "unallocated_count": unallocated_count,
            "valid_count": valid_count,
            "changed_count": len(changed),
            "changed_amount": _money(sum((item.amount for item in changed), ZERO)),
        }

    def _labor_line(self, record: LaborCostAllocationRecord) -> WbsLaborCostLineOut:
        changed = record.source_changed
        return WbsLaborCostLineOut(
            allocation_id=record.id,
            expense_id=record.expense_id,
            expense_code=record.expense_code,
            expense_name=record.expense_name,
            subject_code=record.subject_code,
            subject_name=record.subject_name,
            amount=record.amount,
            note=record.note,
            wage_id=record.wage_id,
            wage_code=record.wage_code,
            labor_conversion_id=record.labor_conversion_id,
            status="source_changed" if changed else "valid",
            counted=not changed,
            source_changed_reason=record.source_changed_reason if changed else "",
            created_at=record.created_at.isoformat(),
        )

    # -- 已确认专业分包费（P1-INTEGRATION-043） ----------------------------

    def _subcontract_expenses(self, project_id: str) -> list[tuple[Any, Any]]:
        """读取本项目专业分包费科目的成本支出（含 draft / cancelled），供统计端自行筛选。

        分类条件完全来自成本模块数据：科目 ``subject_type == "subcontract"``；
        统计时再按 ``status == "confirmed"`` 过滤，金额直接取 ``Expense.amount``
        （更正后即为更正后金额，``corrections`` 历史只作凭据，不重复相加）。
        """
        subjects = {
            subject.id: subject
            for subject in self._costs.list_subjects(project_id, include_inactive=True)
            if subject.subject_type == SUBCONTRACT_SUBJECT_TYPE
        }
        return [
            (expense, subjects[expense.subject_id])
            for expense in self._costs.list_expenses(project_id)
            if expense.subject_id in subjects
        ]

    def _subcontract_wbs_index(self, project_id: str, known: set[str]) -> dict[str, Any]:
        """有效归集记录索引：expense_id → (归集记录, 本项目任务或 None)。

        只读取 044 的**有效**归集记录（被更正取代的历史记录不参与）；指向本项目不存在任务的
        记录不猜测归属，按未分配处理。
        """
        if self._subcontract_wbs is None:
            return {}
        tasks = {task.id: task for task in self._wbs.list_tasks(project_id)}
        index: dict[str, Any] = {}
        for record in self._subcontract_wbs.active_records(project_id):
            task = tasks.get(record.wbs_task_id)
            if task is None or task.id not in known:
                task = None
            index[record.expense_id] = (record, task)
        return index

    def _subcontract_confirmed(
        self, project_id: str, known: set[str] | None = None
    ) -> dict[str, Any]:
        """已确认专业分包费：项目级合计 + 显式归集拆分。

        项目总额始终等于全部有效已确认支出金额之和，与是否归集无关；
        WBS 已归集 + WBS 未归集 = 项目总额（守恒）。
        """
        index = self._subcontract_wbs_index(project_id, known or set())
        confirmed = [
            expense
            for expense, _subject in self._subcontract_expenses(project_id)
            if expense.status == "confirmed"
        ]
        total = _money(sum((expense.amount for expense in confirmed), ZERO))
        allocated = ZERO
        unallocated = ZERO
        allocated_count = 0
        unallocated_count = 0
        for expense in confirmed:
            entry = index.get(expense.id)
            task = entry[1] if entry is not None else None
            if task is not None:
                allocated = _money(allocated + expense.amount)
                allocated_count += 1
            else:
                unallocated = _money(unallocated + expense.amount)
                unallocated_count += 1
        return {
            "allocated": total,
            "wbs_allocated": allocated,
            "unallocated": unallocated,
            "unallocated_count": unallocated_count,
            "allocated_count": allocated_count,
            "valid_count": len(confirmed),
            "conserved": _money(allocated + unallocated) == total,
        }

    def _subcontract_detail(
        self,
        expense: Any,
        subject: Any,
        task: WbsTask | None = None,
        record: Any | None = None,
    ) -> MonthlySubcontractDetail:
        status: Literal["unallocated", "allocated_draft", "allocated", "allocated_cancelled"]
        if record is None:
            status = "unallocated"
        elif expense.status == "cancelled":
            status = "allocated_cancelled"
        elif expense.status == "confirmed":
            status = "allocated"
        else:
            status = "allocated_draft"
        return MonthlySubcontractDetail(
            expense_id=expense.id,
            expense_code=expense.code,
            expense_name=expense.name,
            subject_id=expense.subject_id,
            subject_code=subject.code,
            subject_name=subject.name,
            contract_id=expense.contract_id,
            amount=expense.amount,
            spent_on=expense.spent_on.isoformat(),
            payee=expense.payee,
            confirmed_at=(
                expense.confirmed_at.isoformat() if expense.confirmed_at is not None else ""
            ),
            corrected=expense.corrected_at is not None,
            correction_count=len(expense.corrections),
            wbs_task_id=task.id if task is not None else None,
            wbs_task_code=task.code if task is not None else "",
            wbs_task_name=task.name if task is not None else "",
            wbs_allocated=task is not None,
            allocation_status=status,
            allocation_status_label=ALLOCATION_STATUS_LABELS[status],
            allocation_record_id=record.id if record is not None else None,
            allocation_count=1 if record is not None else 0,
            created_at=expense.created_at.isoformat(),
        )

    # -- 节点 --------------------------------------------------------------

    def _node(
        self,
        task: WbsTask,
        material_lines: list[WbsMaterialCostLine],
        labor_lines: list[WbsLaborCostLineOut],
        subcontract_lines: list[WbsSubcontractCostLineOut] | None = None,
    ) -> ActualCostNode:
        material_lines = sorted(material_lines, key=lambda line: line.created_at, reverse=True)
        labor_lines = sorted(labor_lines, key=lambda line: line.created_at, reverse=True)
        subcontract_lines = sorted(
            subcontract_lines or [], key=lambda line: line.created_at, reverse=True
        )
        direct_material = _money(sum((line.net_amount for line in material_lines), ZERO))
        direct_labor = _money(sum((line.amount for line in labor_lines if line.counted), ZERO))
        direct_subcontract = _money(sum((line.amount for line in subcontract_lines), ZERO))
        changed_lines = [line for line in labor_lines if not line.counted]
        changed_count = len(changed_lines)
        changed_amount = _money(sum((line.amount for line in changed_lines), ZERO))
        direct_total = _money(direct_material + direct_labor + direct_subcontract)
        return ActualCostNode(
            wbs_task_id=task.id,
            wbs_task_code=task.code,
            wbs_task_name=task.name,
            parent_id=task.parent_id,
            level=task.level,
            direct_material_cost=direct_material,
            total_material_cost=direct_material,
            direct_material_count=len(material_lines),
            total_material_count=len(material_lines),
            direct_labor_cost=direct_labor,
            total_labor_cost=direct_labor,
            direct_labor_count=len([line for line in labor_lines if line.counted]),
            total_labor_count=len([line for line in labor_lines if line.counted]),
            direct_subcontract_cost=direct_subcontract,
            total_subcontract_cost=direct_subcontract,
            direct_subcontract_count=len(subcontract_lines),
            total_subcontract_count=len(subcontract_lines),
            direct_actual_cost=direct_total,
            total_actual_cost=direct_total,
            source_changed_labor_count=changed_count,
            source_changed_labor_amount=changed_amount,
            material_lines=material_lines,
            labor_lines=labor_lines,
            subcontract_lines=subcontract_lines,
        )
