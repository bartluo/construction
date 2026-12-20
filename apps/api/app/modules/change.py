"""工程变更与现场签证管理：变更申请、技术评估、审批、现场签证、工程量确认、
费用测算、进度影响、实施跟踪、资料关联与归档、统计预警。

独立 Repository 接口与进程内存实现。数据仅保存在应用进程内，服务重启即丢失；
不连接数据库、不含 ORM 或迁移。所有写入在单把 RLock 内完成：编号生成、状态机
流转、幂等与校验先于写入，失败不留下任何部分数据；事件历史一律只追加。

金额与数量一律使用 Decimal，统一 ROUND_HALF_UP。税额与含税金额由后端计算，
前端提交的税额/合价/含税金额不被采信。

跨模块（项目 / WBS / 施工计划 / 成本合同 / 分包 / 质量 / 安全 / 采购 / 物料 /
设备 / 劳务 / 工程资料）只通过只读 lookup 读取展示字段，绝不修改上游模块数据；
关联对象必须存在且属于当前项目，否则拒绝绑定。变更审批不等于合同正式补充协议
签署，签证审核不等于法定工程结算确认，成本模块只记录"待处理关联"，不伪造成本
已入账。
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal
from threading import RLock
from typing import Any, Literal, Protocol
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError
from app.modules.document import DocumentRecord

# ---------------- 枚举 ----------------
ChangeType = Literal[
    "design", "technical", "scope", "material", "process", "condition", "owner", "other"
]
Urgency = Literal["low", "normal", "high", "urgent"]
ChangeStatus = Literal[
    "draft",
    "submitted",
    "reviewing",
    "approved",
    "rejected",
    "withdrawn",
    "implemented",
    "archived",
]
AssessmentType = Literal[
    "technical", "construction", "quality", "safety", "progress", "cost", "material", "contract"
]
RiskLevel = Literal["low", "medium", "high"]
VisitStatus = Literal[
    "draft", "submitted", "verified", "reviewed", "approved", "rejected", "withdrawn", "archived"
]
EventType = Literal[
    "delay", "site_condition", "owner_instruction", "design_gap", "third_party", "other"
]
LinkModule = Literal[
    "wbs",
    "schedule",
    "contract",
    "cost_subject",
    "subcontract",
    "procurement",
    "quality",
    "safety",
    "equipment",
    "labor",
    "document",
]
MaterialStatus = Literal["draft", "verified", "reviewed", "confirmed"]
CostStatus = Literal["draft", "estimated", "reviewed", "confirmed"]
LinkStatus = Literal["pending"]

CHANGE_TYPES: tuple[str, ...] = (
    "design",
    "technical",
    "scope",
    "material",
    "process",
    "condition",
    "owner",
    "other",
)
CHANGE_TYPE_LABELS: dict[str, str] = {
    "design": "设计变更",
    "technical": "技术变更",
    "scope": "工程范围变更",
    "material": "材料替代",
    "process": "工艺变更",
    "condition": "施工条件变化",
    "owner": "业主指令",
    "other": "其他",
}

ASSESSMENT_TYPES: tuple[str, ...] = (
    "technical",
    "construction",
    "quality",
    "safety",
    "progress",
    "cost",
    "material",
    "contract",
)
ASSESSMENT_LABELS: dict[str, str] = {
    "technical": "技术评估",
    "construction": "施工组织影响",
    "quality": "质量影响",
    "safety": "安全影响",
    "progress": "进度影响",
    "cost": "成本影响",
    "material": "材料设备影响",
    "contract": "合同影响",
}

LINK_MODULE_LABELS: dict[str, str] = {
    "wbs": "WBS 任务",
    "schedule": "施工计划",
    "contract": "合同",
    "cost_subject": "成本科目",
    "subcontract": "分包单位",
    "procurement": "采购订单",
    "quality": "质量问题",
    "safety": "安全问题",
    "equipment": "设备",
    "labor": "劳务人员",
    "document": "工程资料",
}

# 显式状态机：业务动作只能沿白名单推进。
_CHANGE_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "draft": ("submitted", "withdrawn"),
    "submitted": ("reviewing", "rejected", "withdrawn"),
    "reviewing": ("approved", "rejected"),
    "rejected": ("submitted", "withdrawn"),
    "approved": ("implemented", "archived"),
    "withdrawn": ("submitted",),
    "implemented": ("archived",),
    "archived": (),
}

_VISIT_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "draft": ("submitted", "withdrawn"),
    "submitted": ("verified", "rejected", "withdrawn"),
    "verified": ("reviewed", "rejected"),
    "reviewed": ("approved", "rejected"),
    "rejected": ("submitted", "withdrawn"),
    "approved": ("archived",),
    "withdrawn": ("submitted",),
    "archived": (),
}

# 草稿可编辑；其余状态锁定原始申请，只能通过状态机动作推进。
_CHANGE_EDITABLE = frozenset({"draft", "rejected", "withdrawn"})
# 签证：草稿与退回可编辑申请内容；核实/审核意见在对应阶段单独登记。
_VISIT_EDITABLE = frozenset({"draft", "rejected", "withdrawn"})

_TWO_PLACES = Decimal("0.01")
_THREE_PLACES = Decimal("0.001")


def _now() -> datetime:
    return datetime.now(UTC)


def _today() -> date:
    return datetime.now(UTC).date()


def _contains(value: str, needle: str) -> bool:
    return needle.lower() in value.lower()


def _strip(value: str | None) -> str:
    return (value or "").strip()


def _money(value: Decimal | None) -> Decimal:
    return (value or Decimal("0")).quantize(_TWO_PLACES, rounding=ROUND_HALF_UP)


def _qty(value: Decimal | None) -> Decimal:
    return (value or Decimal("0")).quantize(_THREE_PLACES, rounding=ROUND_HALF_UP)


# ---------------- 通用模型 ----------------
class OperationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    operator: str = Field(default="", max_length=100)
    note: str = Field(default="", max_length=1000)
    reason: str = Field(default="", max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=100)


class StatusEvent(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex)
    seq: int = 0
    entity_type: Literal["change", "visit", "quantity", "cost", "impact", "implementation"]
    entity_id: str = ""
    action: str
    from_status: str | None = None
    to_status: str = ""
    operator: str = ""
    note: str = ""
    reason: str = ""
    created_at: datetime


class AttachmentInput(BaseModel):
    """附件元数据引用：只登记资料模块中真实存在的档案，不复制文件内容。"""

    model_config = ConfigDict(extra="forbid")

    document_id: str = Field(min_length=1, max_length=100)
    note: str = Field(default="", max_length=500)


class AttachmentRef(BaseModel):
    document_id: str
    document_code: str = ""
    document_name: str = ""
    note: str = ""


class QuantityLineInput(BaseModel):
    """工程量明细：合价由后端按数量×单价计算，前端提交值被忽略。"""

    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=200)
    specification: str = Field(default="", max_length=200)
    unit: str = Field(min_length=1, max_length=20)
    quantity: Decimal = Field(ge=0, max_digits=16, decimal_places=3)
    unit_price: Decimal = Field(ge=0, max_digits=16, decimal_places=2)
    calculation_basis: str = Field(default="", max_length=1000)
    location: str = Field(default="", max_length=200)
    work_date: date | None = None
    contract_item_code: str = Field(default="", max_length=64)


class QuantityInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # 关联对象：变更或签证必须且只能指定其一
    change_id: str | None = Field(default=None, max_length=100)
    visit_id: str | None = Field(default=None, max_length=100)
    lines: list[QuantityLineInput] = Field(min_length=1, max_length=200)
    operator: str = Field(default="", max_length=100)
    idempotency_key: str | None = Field(default=None, max_length=100)

    @model_validator(mode="after")
    def _exactly_one_parent(self) -> QuantityInput:
        if bool(self.change_id) == bool(self.visit_id):
            raise ValueError("工程量必须且只能关联一个变更或签证")
        codes = [line.code for line in self.lines]
        if len(set(codes)) != len(codes):
            raise ValueError("工程量编码在本次提交中重复")
        return self


class QuantityLine(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex)
    code: str
    name: str
    specification: str = ""
    unit: str
    quantity: Decimal
    unit_price: Decimal
    amount: Decimal
    calculation_basis: str = ""
    location: str = ""
    work_date: date | None = None
    contract_item_code: str = ""


class QuantityVerifyInput(OperationInput):
    """现场核实数量：只登记现场实测值，不改变原始申报数量。"""

    model_config = ConfigDict(extra="forbid")

    verified_quantities: dict[str, Decimal] = Field(default_factory=dict, max_length=200)


class QuantityReviewInput(OperationInput):
    """审核数量：审核动作完成后才允许确认工程量。"""

    model_config = ConfigDict(extra="forbid")

    reviewed_quantities: dict[str, Decimal] = Field(default_factory=dict, max_length=200)


class QuantityConfirmInput(OperationInput):
    model_config = ConfigDict(extra="forbid")

    confirmed_quantities: dict[str, Decimal] = Field(default_factory=dict, max_length=200)


class QuantityRecord(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex)
    project_id: str
    code: str
    version: int = 1
    change_id: str | None = None
    visit_id: str | None = None
    status: MaterialStatus = "draft"
    lines: list[QuantityLine] = Field(default_factory=list)
    verified_quantities: dict[str, Decimal] = Field(default_factory=dict)
    reviewed_quantities: dict[str, Decimal] = Field(default_factory=dict)
    confirmed_quantities: dict[str, Decimal] = Field(default_factory=dict)
    review_note: str = ""
    verified_by: str = ""
    verified_at: datetime | None = None
    reviewed_by: str = ""
    reviewed_at: datetime | None = None
    confirmed_by: str = ""
    confirmed_at: datetime | None = None
    amount: Decimal = Decimal("0")
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


class CostInput(BaseModel):
    """费用测算：税额与含税金额由后端计算，提交的税额/含税金额不被采信。"""

    model_config = ConfigDict(extra="forbid")

    change_id: str | None = Field(default=None, max_length=100)
    visit_id: str | None = Field(default=None, max_length=100)
    contract_before_amount: Decimal = Field(ge=0, max_digits=16, decimal_places=2)
    increase_amount: Decimal = Field(ge=0, max_digits=16, decimal_places=2)
    decrease_amount: Decimal = Field(ge=0, max_digits=16, decimal_places=2)
    visit_amount: Decimal = Field(ge=0, max_digits=16, decimal_places=2)
    tax_rate: Decimal = Field(ge=0, le=1, max_digits=6, decimal_places=4)
    estimated_cost: Decimal = Field(ge=0, max_digits=16, decimal_places=2)
    cost_subject_id: str | None = Field(default=None, max_length=100)
    description: str = Field(default="", max_length=1000)
    calculation_basis: str = Field(default="", max_length=1000)
    operator: str = Field(default="", max_length=100)
    idempotency_key: str | None = Field(default=None, max_length=100)

    @model_validator(mode="after")
    def _exactly_one_parent(self) -> CostInput:
        if bool(self.change_id) == bool(self.visit_id):
            raise ValueError("费用测算必须且只能关联一个变更或签证")
        return self


class CostReviewInput(OperationInput):
    model_config = ConfigDict(extra="forbid")

    reviewed_cost: Decimal = Field(ge=0, max_digits=16, decimal_places=2)


class CostConfirmInput(OperationInput):
    model_config = ConfigDict(extra="forbid")

    confirmed_cost: Decimal = Field(ge=0, max_digits=16, decimal_places=2)


class CostRecord(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex)
    project_id: str
    code: str
    version: int = 1
    change_id: str | None = None
    visit_id: str | None = None
    status: CostStatus = "draft"
    contract_before_amount: Decimal
    increase_amount: Decimal
    decrease_amount: Decimal
    visit_amount: Decimal
    net_amount: Decimal
    tax_rate: Decimal
    tax_amount: Decimal
    amount_with_tax: Decimal
    estimated_cost: Decimal
    reviewed_cost: Decimal | None = None
    confirmed_cost: Decimal | None = None
    cost_subject_id: str | None = None
    cost_subject_code: str = ""
    description: str = ""
    calculation_basis: str = ""
    reviewed_by: str = ""
    reviewed_at: datetime | None = None
    confirmed_by: str = ""
    confirmed_at: datetime | None = None
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


class ImpactInput(BaseModel):
    """进度影响分析：只记录影响与建议，不修改施工计划模块数据。"""

    model_config = ConfigDict(extra="forbid")

    change_id: str
    wbs_task_id: str = Field(min_length=1, max_length=100)
    original_start: date
    original_finish: date
    adjusted_start: date
    adjusted_finish: date
    critical_path: bool = False
    description: str = Field(default="", max_length=1000)
    mitigation: str = Field(default="", max_length=1000)
    operator: str = Field(default="", max_length=100)
    idempotency_key: str | None = Field(default=None, max_length=100)

    @model_validator(mode="after")
    def _dates_ordered(self) -> ImpactInput:
        if self.original_finish < self.original_start:
            raise ValueError("原计划完成日期不能早于开始日期")
        if self.adjusted_finish < self.adjusted_start:
            raise ValueError("调整后完成日期不能早于开始日期")
        return self


class ImpactRecord(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex)
    project_id: str
    code: str
    change_id: str
    wbs_task_id: str
    wbs_task_code: str = ""
    wbs_task_name: str = ""
    original_start: date
    original_finish: date
    adjusted_start: date
    adjusted_finish: date
    delay_days: int
    start_delay_days: int
    critical_path: bool = False
    description: str = ""
    mitigation: str = ""
    operator: str = ""
    idempotency_key: str | None = None
    created_at: datetime


class ImplementationInput(OperationInput):
    """实施登记：审批通过后才允许登记，通过不等于完成。"""

    model_config = ConfigDict(extra="forbid")

    owner: str = Field(min_length=1, max_length=100)
    start_date: date
    progress: int = Field(default=0, ge=0, le=100)
    description: str = Field(default="", max_length=1000)
    attachments: list[AttachmentInput] = Field(default_factory=list, max_length=50)


class ImplementationUpdate(OperationInput):
    model_config = ConfigDict(extra="forbid")

    owner: str | None = Field(default=None, max_length=100)
    start_date: date | None = None
    progress: int | None = Field(default=None, ge=0, le=100)
    description: str | None = Field(default=None, max_length=1000)
    attachments: list[AttachmentInput] | None = Field(default=None, max_length=50)


class ImplementationCheckInput(OperationInput):
    model_config = ConfigDict(extra="forbid")

    check_date: date
    quality_record_id: str | None = Field(default=None, max_length=100)
    safety_record_id: str | None = Field(default=None, max_length=100)
    conclusion: str = Field(default="", max_length=1000)


class ImplementationCompleteInput(OperationInput):
    model_config = ConfigDict(extra="forbid")

    finish_date: date
    description: str = Field(default="", max_length=1000)


class ImplementationRecord(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex)
    project_id: str
    code: str
    change_id: str
    owner: str
    start_date: date
    finish_date: date | None = None
    progress: int = 0
    status: Literal["in_progress", "completed"] = "in_progress"
    description: str = ""
    attachments: list[AttachmentRef] = Field(default_factory=list)
    checks: list[dict[str, Any]] = Field(default_factory=list)
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


# ---------------- 变更申请 ----------------
class ChangeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=1, max_length=200)
    change_type: ChangeType
    wbs_task_id: str | None = Field(default=None, max_length=100)
    schedule_plan_id: str | None = Field(default=None, max_length=100)
    contract_id: str | None = Field(default=None, max_length=100)
    subcontract_party_id: str | None = Field(default=None, max_length=100)
    proposed_by_org: str = Field(default="", max_length=200)
    proposer: str = Field(default="", max_length=100)
    proposed_on: date
    reason: str = Field(min_length=1, max_length=2000)
    original_design: str = Field(default="", max_length=4000)
    revised_design: str = Field(default="", max_length=4000)
    scope: str = Field(default="", max_length=2000)
    affected_area: str = Field(default="", max_length=200)
    planned_start_date: date | None = None
    urgency: Urgency = "normal"
    attachments: list[AttachmentInput] = Field(default_factory=list, max_length=50)
    note: str = Field(default="", max_length=1000)
    operator: str = Field(default="", max_length=100)
    idempotency_key: str | None = Field(default=None, max_length=100)

    @field_validator("code", "title")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("不能为空")
        return value.strip()


class ChangePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=200)
    change_type: ChangeType | None = None
    wbs_task_id: str | None = Field(default=None, max_length=100)
    schedule_plan_id: str | None = Field(default=None, max_length=100)
    contract_id: str | None = Field(default=None, max_length=100)
    subcontract_party_id: str | None = Field(default=None, max_length=100)
    proposed_by_org: str | None = Field(default=None, max_length=200)
    proposer: str | None = Field(default=None, max_length=100)
    proposed_on: date | None = None
    reason: str | None = Field(default=None, min_length=1, max_length=2000)
    original_design: str | None = Field(default=None, max_length=4000)
    revised_design: str | None = Field(default=None, max_length=4000)
    scope: str | None = Field(default=None, max_length=2000)
    affected_area: str | None = Field(default=None, max_length=200)
    planned_start_date: date | None = None
    urgency: Urgency | None = None
    attachments: list[AttachmentInput] | None = Field(default=None, max_length=50)
    note: str | None = Field(default=None, max_length=1000)
    operator: str = Field(default="", max_length=100)


class ChangeRecord(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex)
    project_id: str
    code: str
    title: str
    change_type: ChangeType
    wbs_task_id: str | None = None
    wbs_task_code: str = ""
    wbs_task_name: str = ""
    schedule_plan_id: str | None = None
    schedule_plan_code: str = ""
    contract_id: str | None = None
    contract_code: str = ""
    subcontract_party_id: str | None = None
    subcontract_party_code: str = ""
    subcontract_party_name: str = ""
    proposed_by_org: str = ""
    proposer: str = ""
    proposed_on: date
    reason: str
    original_design: str = ""
    revised_design: str = ""
    scope: str = ""
    affected_area: str = ""
    planned_start_date: date | None = None
    urgency: Urgency = "normal"
    attachments: list[AttachmentRef] = Field(default_factory=list)
    note: str = ""
    status: ChangeStatus = "draft"
    assessments: list[str] = Field(default_factory=list)
    implemented: bool = False
    archived_at: datetime | None = None
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


# ---------------- 技术评估 ----------------
class AssessmentInput(BaseModel):
    """技术评估记录：只追加，不覆盖历史。"""

    model_config = ConfigDict(extra="forbid")

    assessment_type: AssessmentType
    conclusion: str = Field(min_length=1, max_length=2000)
    impact_description: str = Field(default="", max_length=2000)
    risk_level: RiskLevel = "low"
    recommendation: str = Field(default="", max_length=2000)
    assessor: str = Field(default="", max_length=100)
    assessed_at: datetime | None = None
    attachments: list[AttachmentInput] = Field(default_factory=list, max_length=50)
    idempotency_key: str | None = Field(default=None, max_length=100)


class AssessmentRecord(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex)
    project_id: str
    change_id: str
    assessment_type: AssessmentType
    conclusion: str
    impact_description: str = ""
    risk_level: RiskLevel = "low"
    recommendation: str = ""
    assessor: str = ""
    assessed_at: datetime
    attachments: list[AttachmentRef] = Field(default_factory=list)
    idempotency_key: str | None = None
    created_at: datetime


# ---------------- 现场签证 ----------------
class VisitInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=64)
    event_date: date
    event_location: str = Field(min_length=1, max_length=200)
    event_type: EventType
    event_description: str = Field(min_length=1, max_length=4000)
    responsible_party: str = Field(min_length=1, max_length=200)
    change_id: str | None = Field(default=None, max_length=100)
    contract_id: str | None = Field(default=None, max_length=100)
    subcontract_party_id: str | None = Field(default=None, max_length=100)
    wbs_task_id: str | None = Field(default=None, max_length=100)
    attachments: list[AttachmentInput] = Field(default_factory=list, max_length=50)
    applicant_org: str = Field(default="", max_length=200)
    applicant: str = Field(default="", max_length=100)
    applied_on: date | None = None
    note: str = Field(default="", max_length=1000)
    operator: str = Field(default="", max_length=100)
    idempotency_key: str | None = Field(default=None, max_length=100)

    @field_validator("code")
    @classmethod
    def _code_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("不能为空")
        return value.strip()


class VisitPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_date: date | None = None
    event_location: str | None = Field(default=None, min_length=1, max_length=200)
    event_type: EventType | None = None
    event_description: str | None = Field(default=None, min_length=1, max_length=4000)
    responsible_party: str | None = Field(default=None, min_length=1, max_length=200)
    change_id: str | None = Field(default=None, max_length=100)
    contract_id: str | None = Field(default=None, max_length=100)
    subcontract_party_id: str | None = Field(default=None, max_length=100)
    wbs_task_id: str | None = Field(default=None, max_length=100)
    attachments: list[AttachmentInput] | None = Field(default=None, max_length=50)
    applicant_org: str | None = Field(default=None, max_length=200)
    applicant: str | None = Field(default=None, max_length=100)
    applied_on: date | None = None
    note: str | None = Field(default=None, max_length=1000)
    operator: str = Field(default="", max_length=100)


class VisitVerifyInput(OperationInput):
    """现场核实：核实意见与核实人员为留痕文本。"""

    model_config = ConfigDict(extra="forbid")

    verify_opinion: str = Field(min_length=1, max_length=2000)
    verifier: str = Field(min_length=1, max_length=100)
    verified_on: date | None = None


class VisitReviewInput(OperationInput):
    model_config = ConfigDict(extra="forbid")

    review_opinion: str = Field(min_length=1, max_length=2000)


class VisitRecord(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex)
    project_id: str
    code: str
    event_date: date
    event_location: str
    event_type: EventType
    event_description: str
    responsible_party: str
    change_id: str | None = None
    change_code: str = ""
    contract_id: str | None = None
    contract_code: str = ""
    subcontract_party_id: str | None = None
    subcontract_party_code: str = ""
    subcontract_party_name: str = ""
    wbs_task_id: str | None = None
    wbs_task_code: str = ""
    attachments: list[AttachmentRef] = Field(default_factory=list)
    applicant_org: str = ""
    applicant: str = ""
    applied_on: date | None = None
    verify_opinion: str = ""
    verifier: str = ""
    verified_on: date | None = None
    review_opinion: str = ""
    reviewed_by: str = ""
    reviewed_at: datetime | None = None
    status: VisitStatus = "draft"
    archived_at: datetime | None = None
    note: str = ""
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


# ---------------- 成本关联（只读边界） ----------------
class CostLinkRecord(BaseModel):
    """待处理成本关联：只登记"建议同步"，绝不写入成本模块。"""

    id: str = Field(default_factory=lambda: uuid4().hex)
    project_id: str
    code: str
    source_type: Literal["change", "visit"]
    source_id: str
    source_code: str
    contract_id: str | None = None
    amount: Decimal
    cost_subject_id: str | None = None
    status: LinkStatus = "pending"
    note: str = ""
    created_at: datetime


# ---------------- 归档清单与统计 ----------------
ARCHIVE_REQUIRED_DOCS: tuple[tuple[str, str], ...] = (
    ("design_change", "设计变更文件"),
    ("technical_approval", "技术核定单"),
    ("site_photo", "现场照片"),
    ("meeting_minutes", "会议纪要"),
    ("quantity_sheet", "工程量计算书"),
    ("approval_record", "审批记录"),
)


class ArchiveItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str
    label: str
    present: bool
    documents: list[AttachmentRef] = Field(default_factory=list)


class ArchiveCheck(BaseModel):
    change_id: str
    ready: bool
    items: list[ArchiveItem] = Field(default_factory=list)


class ChangeSearchInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    keyword: str = Field(default="", max_length=200)
    change_type: ChangeType | None = None
    status: ChangeStatus | None = None
    urgency: Urgency | None = None
    contract_id: str | None = Field(default=None, max_length=100)
    subcontract_party_id: str | None = Field(default=None, max_length=100)
    has_attachment: bool | None = None
    proposed_from: date | None = None
    proposed_to: date | None = None


class VisitSearchInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    keyword: str = Field(default="", max_length=200)
    status: VisitStatus | None = None
    event_type: EventType | None = None
    responsible_party: str | None = Field(default=None, max_length=200)
    has_attachment: bool | None = None
    event_from: date | None = None
    event_to: date | None = None


class VisitStatistics(BaseModel):
    total: int = 0
    pending_verify: int = 0
    pending_review: int = 0
    pending_approval: int = 0
    approved: int = 0
    archived: int = 0
    confirmed_amount: Decimal = Decimal("0")


class ChangeStatistics(BaseModel):
    total: int = 0
    draft: int = 0
    pending_approval: int = 0
    approved: int = 0
    implemented: int = 0
    archived: int = 0
    rejected: int = 0
    increase_amount: Decimal = Decimal("0")
    decrease_amount: Decimal = Decimal("0")
    approved_net_amount: Decimal = Decimal("0")
    estimated_cost: Decimal = Decimal("0")
    reviewed_cost: Decimal = Decimal("0")
    confirmed_cost: Decimal = Decimal("0")
    confirmed_visit_amount: Decimal = Decimal("0")
    delay_days: int = 0
    critical_path_count: int = 0
    by_type: dict[str, int] = Field(default_factory=dict)
    by_contract: dict[str, int] = Field(default_factory=dict)
    by_responsible_party: dict[str, int] = Field(default_factory=dict)
    by_month: dict[str, int] = Field(default_factory=dict)
    visits: VisitStatistics = Field(default_factory=VisitStatistics)


class ChangeWarning(BaseModel):
    kind: Literal[
        "overdue_unhandled",
        "missing_attachment",
        "approved_not_implemented",
        "assessment_incomplete",
        "missing_quantity",
        "pending_cost_link",
    ]
    entity_type: Literal["change", "visit"]
    entity_id: str
    code: str
    title: str
    status: str
    detail: str
    days_overdue: int = 0


class DocumentAttachmentSummary(BaseModel):
    """工程变更详情回显的关联工程资料只读摘要。

    字段全部来自资料档案与变更已保存的 AttachmentRef；资料已被删除或不再
    属于当前项目时以 available=False 明确标记，不保留旧编号/名称冒充真实资料。
    """

    model_config = ConfigDict(extra="forbid")

    document_id: str
    document_code: str = ""
    document_name: str = ""
    category_name: str = ""
    status: str = ""
    archived: bool = False
    archived_date: date | None = None
    attachment_count: int = 0
    note: str = ""
    available: bool = True


class DocumentChangeBrief(BaseModel):
    """资料详情反向只读摘要中的一条工程变更；不修改工程变更任何字段。"""

    model_config = ConfigDict(extra="forbid")

    change_id: str
    code: str = ""
    title: str = ""
    change_type: str = ""
    status: str = ""
    proposed_on: date | None = None
    project_id: str = ""


class DocumentRecordLookup(Protocol):
    """资料模块只读查询：返回资料档案只读快照或 None，不得回调工程变更详情组装。"""

    def __call__(self, project_id: str, document_id: str) -> DocumentRecord | None: ...


class ChangeLink(BaseModel):
    """跨模块只读关联：只回显上游名称，不修改上游模块数据。"""

    model_config = ConfigDict(extra="forbid")

    module: LinkModule
    module_label: str
    record_id: str
    record_code: str = ""
    record_name: str = ""


class ChangeDetail(BaseModel):
    """详情：完整资料清单与只追加的事件历史。"""

    change: ChangeRecord
    visits: list[VisitRecord] = Field(default_factory=list)
    assessments: list[AssessmentRecord] = Field(default_factory=list)
    quantities: list[QuantityRecord] = Field(default_factory=list)
    costs: list[CostRecord] = Field(default_factory=list)
    impacts: list[ImpactRecord] = Field(default_factory=list)
    implementation: ImplementationRecord | None = None
    links: list[ChangeLink] = Field(default_factory=list)
    events: list[StatusEvent] = Field(default_factory=list)
    cost_links: list[CostLinkRecord] = Field(default_factory=list)
    documents: list[DocumentAttachmentSummary] = Field(default_factory=list)


# ---------------- 内部存储 ----------------
class _ProjectChangeData:
    def __init__(self) -> None:
        self.changes: dict[str, ChangeRecord] = {}
        self.visits: dict[str, VisitRecord] = {}
        self.assessments: dict[str, list[AssessmentRecord]] = {}
        self.quantities: dict[str, list[QuantityRecord]] = {}
        self.costs: dict[str, list[CostRecord]] = {}
        self.impacts: dict[str, list[ImpactRecord]] = {}
        self.implementations: dict[str, ImplementationRecord] = {}
        self.events: list[StatusEvent] = []
        self.cost_links: dict[str, CostLinkRecord] = {}
        self.sequence: dict[str, int] = {}
        self.idempotency: dict[str, Any] = {}


class ChangeRepository(Protocol):
    def list_changes(self, project_id: str) -> list[ChangeRecord]: ...
    def get_change(self, project_id: str, change_id: str) -> ChangeRecord: ...
    def create_change(self, project_id: str, data: ChangeInput) -> ChangeRecord: ...
    def update_change(self, project_id: str, change_id: str, data: ChangePatch) -> ChangeRecord: ...
    def delete_change(self, project_id: str, change_id: str) -> None: ...
    def change_detail(self, project_id: str, change_id: str) -> ChangeDetail: ...
    def submit_change(
        self, project_id: str, change_id: str, data: OperationInput
    ) -> ChangeRecord: ...
    def start_review(
        self, project_id: str, change_id: str, data: OperationInput
    ) -> ChangeRecord: ...
    def approve_change(
        self, project_id: str, change_id: str, data: OperationInput
    ) -> ChangeRecord: ...
    def reject_change(
        self, project_id: str, change_id: str, data: OperationInput
    ) -> ChangeRecord: ...
    def withdraw_change(
        self, project_id: str, change_id: str, data: OperationInput
    ) -> ChangeRecord: ...
    def archive_change(
        self, project_id: str, change_id: str, data: OperationInput
    ) -> ChangeRecord: ...
    def create_assessment(
        self, project_id: str, change_id: str, data: AssessmentInput
    ) -> AssessmentRecord: ...
    def list_assessments(self, project_id: str, change_id: str) -> list[AssessmentRecord]: ...
    def list_visits(self, project_id: str) -> list[VisitRecord]: ...
    def get_visit(self, project_id: str, visit_id: str) -> VisitRecord: ...
    def create_visit(self, project_id: str, data: VisitInput) -> VisitRecord: ...
    def update_visit(self, project_id: str, visit_id: str, data: VisitPatch) -> VisitRecord: ...
    def submit_visit(self, project_id: str, visit_id: str, data: OperationInput) -> VisitRecord: ...
    def verify_visit(
        self, project_id: str, visit_id: str, data: VisitVerifyInput
    ) -> VisitRecord: ...
    def review_visit(
        self, project_id: str, visit_id: str, data: VisitReviewInput
    ) -> VisitRecord: ...
    def approve_visit(
        self, project_id: str, visit_id: str, data: OperationInput
    ) -> VisitRecord: ...
    def reject_visit(
        self, project_id: str, visit_id: str, data: OperationInput
    ) -> VisitRecord: ...
    def withdraw_visit(
        self, project_id: str, visit_id: str, data: OperationInput
    ) -> VisitRecord: ...
    def archive_visit(
        self, project_id: str, visit_id: str, data: OperationInput
    ) -> VisitRecord: ...
    def create_quantity(
        self, project_id: str, data: QuantityInput
    ) -> QuantityRecord: ...
    def list_quantities(
        self, project_id: str, *, change_id: str | None = None, visit_id: str | None = None
    ) -> list[QuantityRecord]: ...
    def verify_quantity(
        self, project_id: str, quantity_id: str, data: QuantityVerifyInput
    ) -> QuantityRecord: ...
    def review_quantity(
        self, project_id: str, quantity_id: str, data: QuantityReviewInput
    ) -> QuantityRecord: ...
    def confirm_quantity(
        self, project_id: str, quantity_id: str, data: QuantityConfirmInput
    ) -> QuantityRecord: ...
    def create_cost(self, project_id: str, data: CostInput) -> CostRecord: ...
    def list_costs(
        self, project_id: str, *, change_id: str | None = None, visit_id: str | None = None
    ) -> list[CostRecord]: ...
    def review_cost(
        self, project_id: str, cost_id: str, data: CostReviewInput
    ) -> CostRecord: ...
    def confirm_cost(
        self, project_id: str, cost_id: str, data: CostConfirmInput
    ) -> CostRecord: ...
    def create_impact(self, project_id: str, data: ImpactInput) -> ImpactRecord: ...
    def list_impacts(
        self, project_id: str, *, change_id: str | None = None
    ) -> list[ImpactRecord]: ...
    def start_implementation(
        self, project_id: str, change_id: str, data: ImplementationInput
    ) -> ImplementationRecord: ...
    def update_implementation(
        self, project_id: str, change_id: str, data: ImplementationUpdate
    ) -> ImplementationRecord: ...
    def add_implementation_check(
        self, project_id: str, change_id: str, data: ImplementationCheckInput
    ) -> ImplementationRecord: ...
    def complete_implementation(
        self, project_id: str, change_id: str, data: ImplementationCompleteInput
    ) -> ImplementationRecord: ...
    def get_implementation(self, project_id: str, change_id: str) -> ImplementationRecord: ...
    def archive_check(self, project_id: str, change_id: str) -> ArchiveCheck: ...
    def search_changes(self, project_id: str, data: ChangeSearchInput) -> list[ChangeRecord]: ...
    def search_visits(self, project_id: str, data: VisitSearchInput) -> list[VisitRecord]: ...
    def statistics(self, project_id: str) -> ChangeStatistics: ...
    def warnings(self, project_id: str, *, today: date | None = None) -> list[ChangeWarning]: ...
    def list_events(
        self, project_id: str, *, entity_type: str | None = None, entity_id: str | None = None
    ) -> list[StatusEvent]: ...
    def list_visits_of_change(self, project_id: str, change_id: str) -> list[VisitRecord]: ...
    def list_cost_links(self, project_id: str) -> list[CostLinkRecord]: ...
    def list_document_change_briefs(
        self, project_id: str, document_id: str
    ) -> list[DocumentChangeBrief]: ...


# 关联字段 → 上游模块（用于只读校验与详情回显）
_CHANGE_LINKS: tuple[tuple[str, str, str], ...] = (
    ("wbs_task_id", "wbs", "wbs_task_code"),
    ("schedule_plan_id", "schedule", "schedule_plan_code"),
    ("contract_id", "contract", "contract_code"),
    ("subcontract_party_id", "subcontract", "subcontract_party_code"),
)
_VISIT_LINKS: tuple[tuple[str, str, str], ...] = (
    ("wbs_task_id", "wbs", "wbs_task_code"),
    ("contract_id", "contract", "contract_code"),
    ("subcontract_party_id", "subcontract", "subcontract_party_code"),
)

CODE_PREFIXES = {
    "change": "CHG",
    "visit": "VSV",
    "assessment": "CAS",
    "quantity": "CQY",
    "cost": "CCT",
    "impact": "CIM",
    "implementation": "CIM",
    "cost_link": "CLK",
}


class InMemoryChangeRepository:
    """进程内存实现：单把 RLock 保护，校验与写入同锁完成。"""

    def __init__(
        self,
        *,
        clock: Callable[[], datetime] = _now,
        link_resolver: Callable[[str, str, str], tuple[str, str] | None] | None = None,
        document_lookup: DocumentRecordLookup | None = None,
    ) -> None:
        self._lock = RLock()
        self._data: dict[str, _ProjectChangeData] = {}
        self._clock = clock
        self._link_resolver = link_resolver
        # 关联工程资料摘要只读查询：在业务锁之外调用，未装配时按不可用处理
        self._document_lookup = document_lookup

    # ---------------- 内部辅助 ----------------
    def _pd(self, project_id: str) -> _ProjectChangeData:
        data = self._data.get(project_id)
        if data is None:
            data = _ProjectChangeData()
            self._data[project_id] = data
        return data

    def _copy(self, model: Any) -> Any:
        return model.model_copy(deep=True)

    def _next_code(self, pd: _ProjectChangeData, kind: str) -> str:
        prefix = CODE_PREFIXES[kind]
        seq = pd.sequence.get(prefix, 0) + 1
        pd.sequence[prefix] = seq
        return f"{prefix}-{seq:04d}"

    def _check_idem(self, pd: _ProjectChangeData, scope: str, key: str | None) -> Any | None:
        if not key:
            return None
        stored = pd.idempotency.get(f"{scope}:{key}")
        return self._copy(stored) if stored is not None else None

    def _remember(self, pd: _ProjectChangeData, scope: str, key: str | None, value: Any) -> None:
        if key:
            pd.idempotency[f"{scope}:{key}"] = self._copy(value)

    def _event(
        self,
        pd: _ProjectChangeData,
        *,
        entity_type: str,
        entity_id: str,
        action: str,
        from_status: str | None,
        to_status: str,
        operator: str = "",
        note: str = "",
        reason: str = "",
    ) -> None:
        pd.events.append(
            StatusEvent(
                seq=len(pd.events) + 1,
                entity_type=entity_type,  # type: ignore[arg-type]
                entity_id=entity_id,
                action=action,
                from_status=from_status,
                to_status=to_status,
                operator=operator,
                note=note,
                reason=reason,
                created_at=self._clock(),
            )
        )

    def _require_transition(
        self, entity: str, current: str, target: str, transitions: dict[str, tuple[str, ...]]
    ) -> None:
        if target not in transitions.get(current, ()):
            raise BusinessRuleError(f"{entity}状态不允许从 {current} 流转到 {target}")

    def _resolve_link(self, project_id: str, module: str, record_id: str) -> tuple[str, str]:
        if self._link_resolver is None:
            raise BusinessRuleError(
                f"未配置{LINK_MODULE_LABELS.get(module, module)}关联校验，不能登记跨模块关联"
            )
        resolved = self._link_resolver(project_id, module, record_id)
        if resolved is None:
            label = LINK_MODULE_LABELS.get(module, module)
            raise NotFoundError(f"{label} {record_id} 不存在或不属于当前项目")
        return resolved

    def _check_links(
        self, project_id: str, fields: tuple[tuple[str, str, str], ...], data: Any
    ) -> None:
        for attr, module, _ in fields:
            record_id = getattr(data, attr, None)
            if record_id:
                self._resolve_link(project_id, module, record_id)

    def _attachments(self, project_id: str, items: list[AttachmentInput]) -> list[AttachmentRef]:
        """附件只引用资料模块中真实存在的档案；重复引用被拒绝。"""
        refs: list[AttachmentRef] = []
        seen: set[str] = set()
        for item in items:
            if item.document_id in seen:
                raise BusinessRuleError(f"附件 {item.document_id} 重复引用")
            seen.add(item.document_id)
            code, name = self._resolve_link(project_id, "document", item.document_id)
            refs.append(
                AttachmentRef(
                    document_id=item.document_id,
                    document_code=code,
                    document_name=name,
                    note=item.note,
                )
            )
        return refs

    def _change_or_404(self, pd: _ProjectChangeData, change_id: str) -> ChangeRecord:
        change = pd.changes.get(change_id)
        if change is None:
            raise NotFoundError("变更不存在")
        return change

    def _visit_or_404(self, pd: _ProjectChangeData, visit_id: str) -> VisitRecord:
        visit = pd.visits.get(visit_id)
        if visit is None:
            raise NotFoundError("现场签证不存在")
        return visit

    def _fill_change_links(self, project_id: str, change: ChangeRecord) -> None:
        if change.wbs_task_id:
            code, name = self._resolve_link(project_id, "wbs", change.wbs_task_id)
            change.wbs_task_code, change.wbs_task_name = code, name
        if change.schedule_plan_id:
            change.schedule_plan_code = self._resolve_link(
                project_id, "schedule", change.schedule_plan_id
            )[0]
        if change.contract_id:
            change.contract_code = self._resolve_link(project_id, "contract", change.contract_id)[0]
        if change.subcontract_party_id:
            code, name = self._resolve_link(
                project_id, "subcontract", change.subcontract_party_id
            )
            change.subcontract_party_code, change.subcontract_party_name = code, name

    def _fill_visit_links(self, project_id: str, visit: VisitRecord) -> None:
        if visit.wbs_task_id:
            visit.wbs_task_code = self._resolve_link(project_id, "wbs", visit.wbs_task_id)[0]
        if visit.contract_id:
            visit.contract_code = self._resolve_link(project_id, "contract", visit.contract_id)[0]
        if visit.subcontract_party_id:
            code, name = self._resolve_link(
                project_id, "subcontract", visit.subcontract_party_id
            )
            visit.subcontract_party_code, visit.subcontract_party_name = code, name

    # ---------------- 变更申请 ----------------
    def list_changes(self, project_id: str) -> list[ChangeRecord]:
        with self._lock:
            items = list(self._pd(project_id).changes.values())
            return [self._copy(i) for i in sorted(items, key=lambda x: (x.proposed_on, x.code))]

    def get_change(self, project_id: str, change_id: str) -> ChangeRecord:
        with self._lock:
            return self._copy(self._change_or_404(self._pd(project_id), change_id))

    def create_change(self, project_id: str, data: ChangeInput) -> ChangeRecord:
        with self._lock:
            pd = self._pd(project_id)
            existing = self._check_idem(pd, "change.create", data.idempotency_key)
            if existing is not None:
                return existing
            code = data.code.upper()
            if any(c.code.upper() == code for c in pd.changes.values()):
                raise ConflictError(f"变更编号 {code} 已存在")
            self._check_links(project_id, _CHANGE_LINKS, data)
            attachments = self._attachments(project_id, data.attachments)
            now = self._clock()
            change = ChangeRecord(
                project_id=project_id,
                code=code,
                title=data.title,
                change_type=data.change_type,
                wbs_task_id=data.wbs_task_id,
                schedule_plan_id=data.schedule_plan_id,
                contract_id=data.contract_id,
                subcontract_party_id=data.subcontract_party_id,
                proposed_by_org=data.proposed_by_org,
                proposer=data.proposer,
                proposed_on=data.proposed_on,
                reason=data.reason,
                original_design=data.original_design,
                revised_design=data.revised_design,
                scope=data.scope,
                affected_area=data.affected_area,
                planned_start_date=data.planned_start_date,
                urgency=data.urgency,
                attachments=attachments,
                note=data.note,
                idempotency_key=data.idempotency_key,
                created_at=now,
                updated_at=now,
            )
            self._fill_change_links(project_id, change)
            pd.changes[change.id] = change
            self._event(
                pd,
                entity_type="change",
                entity_id=change.id,
                action="create",
                from_status=None,
                to_status="draft",
                operator=data.operator,
            )
            self._remember(pd, "change.create", data.idempotency_key, change)
            return self._copy(change)

    def update_change(self, project_id: str, change_id: str, data: ChangePatch) -> ChangeRecord:
        with self._lock:
            pd = self._pd(project_id)
            change = self._change_or_404(pd, change_id)
            if change.status not in _CHANGE_EDITABLE:
                raise BusinessRuleError(f"变更状态 {change.status} 不允许修改原始申请")
            patch = data.model_dump(exclude_none=True, exclude={"operator"})
            self._check_links(project_id, _CHANGE_LINKS, data)
            if data.attachments is not None:
                patch["attachments"] = self._attachments(project_id, data.attachments)
            updated = change.model_copy(update=patch)
            self._fill_change_links(project_id, updated)
            updated.updated_at = self._clock()
            pd.changes[change_id] = updated
            self._event(
                pd,
                entity_type="change",
                entity_id=change_id,
                action="update",
                from_status=change.status,
                to_status=updated.status,
                operator=data.operator,
            )
            return self._copy(updated)

    def delete_change(self, project_id: str, change_id: str) -> None:
        with self._lock:
            pd = self._pd(project_id)
            change = self._change_or_404(pd, change_id)
            if change.status in {"implemented", "archived"} or change.implemented:
                raise BusinessRuleError("已实施或已归档的变更不能删除")
            if pd.implementations.get(change_id) is not None:
                raise BusinessRuleError("已登记实施的变更不能删除")
            del pd.changes[change_id]
            pd.assessments.pop(change_id, None)
            pd.quantities.pop(change_id, None)
            pd.costs.pop(change_id, None)
            pd.impacts.pop(change_id, None)
            self._event(
                pd,
                entity_type="change",
                entity_id=change_id,
                action="delete",
                from_status=change.status,
                to_status="deleted",
            )

    def _transition(
        self,
        project_id: str,
        change_id: str,
        data: OperationInput,
        target: str,
        action: str,
        *,
        require_reason: bool = False,
        require_assessments: bool = False,
    ) -> ChangeRecord:
        pd = self._pd(project_id)
        change = self._change_or_404(pd, change_id)
        self._require_transition("变更", change.status, target, _CHANGE_TRANSITIONS)
        if require_reason and not _strip(data.reason):
            raise BusinessRuleError("撤回必须填写原因")
        if require_assessments:
            missing = [t for t in ASSESSMENT_TYPES if t not in change.assessments]
            if missing:
                labels = "、".join(ASSESSMENT_LABELS[t] for t in missing)
                raise BusinessRuleError(f"缺少必要技术评估，不能审批通过：{labels}")
        previous = change.status
        updated = change.model_copy(update={"status": target, "updated_at": self._clock()})
        if target == "approved" and updated.planned_start_date is None:
            updated.planned_start_date = change.planned_start_date
        pd.changes[change_id] = updated
        self._event(
            pd,
            entity_type="change",
            entity_id=change_id,
            action=action,
            from_status=previous,
            to_status=target,
            operator=data.operator,
            note=data.note,
            reason=data.reason,
        )
        return self._copy(updated)

    def submit_change(self, project_id: str, change_id: str, data: OperationInput) -> ChangeRecord:
        with self._lock:
            return self._transition(project_id, change_id, data, "submitted", "submit")

    def start_review(self, project_id: str, change_id: str, data: OperationInput) -> ChangeRecord:
        with self._lock:
            return self._transition(project_id, change_id, data, "reviewing", "start_review")

    def approve_change(self, project_id: str, change_id: str, data: OperationInput) -> ChangeRecord:
        with self._lock:
            return self._transition(
                project_id, change_id, data, "approved", "approve", require_assessments=True
            )

    def reject_change(self, project_id: str, change_id: str, data: OperationInput) -> ChangeRecord:
        with self._lock:
            return self._transition(project_id, change_id, data, "rejected", "reject")

    def withdraw_change(
        self, project_id: str, change_id: str, data: OperationInput
    ) -> ChangeRecord:
        with self._lock:
            return self._transition(
                project_id, change_id, data, "withdrawn", "withdraw", require_reason=True
            )

    def archive_change(
        self, project_id: str, change_id: str, data: OperationInput
    ) -> ChangeRecord:
        with self._lock:
            self._transition(project_id, change_id, data, "archived", "archive")
            pd = self._pd(project_id)
            stored = pd.changes[change_id]
            stored.archived_at = stored.updated_at
            return self._copy(stored)

    # ---------------- 技术评估 ----------------
    def create_assessment(
        self, project_id: str, change_id: str, data: AssessmentInput
    ) -> AssessmentRecord:
        with self._lock:
            pd = self._pd(project_id)
            change = self._change_or_404(pd, change_id)
            existing = self._check_idem(pd, "assessment.create", data.idempotency_key)
            if existing is not None:
                return existing
            if change.status in {"archived", "implemented"}:
                raise BusinessRuleError("已实施或已归档的变更不能新增评估")
            attachments = self._attachments(project_id, data.attachments)
            now = self._clock()
            record = AssessmentRecord(
                project_id=project_id,
                change_id=change_id,
                assessment_type=data.assessment_type,
                conclusion=data.conclusion,
                impact_description=data.impact_description,
                risk_level=data.risk_level,
                recommendation=data.recommendation,
                assessor=data.assessor,
                assessed_at=data.assessed_at or now,
                attachments=attachments,
                idempotency_key=data.idempotency_key,
                created_at=now,
            )
            pd.assessments.setdefault(change_id, []).append(record)
            if data.assessment_type not in change.assessments:
                change.assessments = [*change.assessments, data.assessment_type]
                change.updated_at = now
            self._event(
                pd,
                entity_type="change",
                entity_id=change_id,
                action=f"assessment:{data.assessment_type}",
                from_status=change.status,
                to_status=change.status,
                operator=data.assessor,
                note=data.conclusion[:200],
            )
            self._remember(pd, "assessment.create", data.idempotency_key, record)
            return self._copy(record)

    def list_assessments(self, project_id: str, change_id: str) -> list[AssessmentRecord]:
        with self._lock:
            pd = self._pd(project_id)
            self._change_or_404(pd, change_id)
            return [self._copy(i) for i in pd.assessments.get(change_id, [])]

    # ---------------- 现场签证 ----------------
    def list_visits(self, project_id: str) -> list[VisitRecord]:
        with self._lock:
            items = list(self._pd(project_id).visits.values())
            return [self._copy(i) for i in sorted(items, key=lambda x: (x.event_date, x.code))]

    def get_visit(self, project_id: str, visit_id: str) -> VisitRecord:
        with self._lock:
            return self._copy(self._visit_or_404(self._pd(project_id), visit_id))

    def create_visit(self, project_id: str, data: VisitInput) -> VisitRecord:
        with self._lock:
            pd = self._pd(project_id)
            existing = self._check_idem(pd, "visit.create", data.idempotency_key)
            if existing is not None:
                return existing
            code = data.code.upper()
            if any(v.code.upper() == code for v in pd.visits.values()):
                raise ConflictError(f"签证编号 {code} 已存在")
            self._check_links(project_id, _VISIT_LINKS, data)
            if data.change_id:
                self._change_or_404(pd, data.change_id)
            attachments = self._attachments(project_id, data.attachments)
            now = self._clock()
            visit = VisitRecord(
                project_id=project_id,
                code=code,
                event_date=data.event_date,
                event_location=data.event_location,
                event_type=data.event_type,
                event_description=data.event_description,
                responsible_party=data.responsible_party,
                change_id=data.change_id,
                contract_id=data.contract_id,
                subcontract_party_id=data.subcontract_party_id,
                wbs_task_id=data.wbs_task_id,
                attachments=attachments,
                applicant_org=data.applicant_org,
                applicant=data.applicant,
                applied_on=data.applied_on,
                note=data.note,
                idempotency_key=data.idempotency_key,
                created_at=now,
                updated_at=now,
            )
            self._fill_visit_links(project_id, visit)
            if visit.change_id:
                visit.change_code = pd.changes[visit.change_id].code
            pd.visits[visit.id] = visit
            self._event(
                pd,
                entity_type="visit",
                entity_id=visit.id,
                action="create",
                from_status=None,
                to_status="draft",
                operator=data.operator,
            )
            self._remember(pd, "visit.create", data.idempotency_key, visit)
            return self._copy(visit)

    def update_visit(self, project_id: str, visit_id: str, data: VisitPatch) -> VisitRecord:
        with self._lock:
            pd = self._pd(project_id)
            visit = self._visit_or_404(pd, visit_id)
            if visit.status not in _VISIT_EDITABLE:
                raise BusinessRuleError(f"签证状态 {visit.status} 不允许修改申请内容")
            patch = data.model_dump(exclude_none=True, exclude={"operator"})
            self._check_links(project_id, _VISIT_LINKS, data)
            if data.change_id:
                self._change_or_404(pd, data.change_id)
            if data.attachments is not None:
                patch["attachments"] = self._attachments(project_id, data.attachments)
            updated = visit.model_copy(update=patch)
            self._fill_visit_links(project_id, updated)
            updated.change_code = (
                pd.changes[updated.change_id].code if updated.change_id else ""
            )
            updated.updated_at = self._clock()
            pd.visits[visit_id] = updated
            self._event(
                pd,
                entity_type="visit",
                entity_id=visit_id,
                action="update",
                from_status=visit.status,
                to_status=updated.status,
                operator=data.operator,
            )
            return self._copy(updated)

    def _visit_transition(
        self,
        project_id: str,
        visit_id: str,
        data: OperationInput,
        target: str,
        action: str,
        *,
        require_reason: bool = False,
        require_attachments: bool = False,
    ) -> VisitRecord:
        pd = self._pd(project_id)
        visit = self._visit_or_404(pd, visit_id)
        self._require_transition("现场签证", visit.status, target, _VISIT_TRANSITIONS)
        if require_reason and not _strip(data.reason):
            raise BusinessRuleError("撤回必须填写原因")
        if require_attachments and not visit.attachments:
            raise BusinessRuleError("现场签证必须关联现场照片或资料后才能提交")
        previous = visit.status
        updated = visit.model_copy(update={"status": target, "updated_at": self._clock()})
        pd.visits[visit_id] = updated
        self._event(
            pd,
            entity_type="visit",
            entity_id=visit_id,
            action=action,
            from_status=previous,
            to_status=target,
            operator=data.operator,
            note=data.note,
            reason=data.reason,
        )
        return self._copy(updated)

    def submit_visit(self, project_id: str, visit_id: str, data: OperationInput) -> VisitRecord:
        with self._lock:
            return self._visit_transition(
                project_id, visit_id, data, "submitted", "submit", require_attachments=True
            )

    def verify_visit(
        self, project_id: str, visit_id: str, data: VisitVerifyInput
    ) -> VisitRecord:
        with self._lock:
            pd = self._pd(project_id)
            visit = self._visit_or_404(pd, visit_id)
            self._require_transition("现场签证", visit.status, "verified", _VISIT_TRANSITIONS)
            previous = visit.status
            updated = visit.model_copy(
                update={
                    "status": "verified",
                    "verify_opinion": data.verify_opinion,
                    "verifier": data.verifier,
                    "verified_on": data.verified_on or self._clock().date(),
                    "updated_at": self._clock(),
                }
            )
            pd.visits[visit_id] = updated
            self._event(
                pd,
                entity_type="visit",
                entity_id=visit_id,
                action="verify",
                from_status=previous,
                to_status="verified",
                operator=data.verifier,
                note=data.verify_opinion,
            )
            return self._copy(updated)

    def review_visit(
        self, project_id: str, visit_id: str, data: VisitReviewInput
    ) -> VisitRecord:
        with self._lock:
            pd = self._pd(project_id)
            visit = self._visit_or_404(pd, visit_id)
            self._require_transition("现场签证", visit.status, "reviewed", _VISIT_TRANSITIONS)
            now = self._clock()
            previous = visit.status
            updated = visit.model_copy(
                update={
                    "status": "reviewed",
                    "review_opinion": data.review_opinion,
                    "reviewed_by": data.operator,
                    "reviewed_at": now,
                    "updated_at": now,
                }
            )
            pd.visits[visit_id] = updated
            self._event(
                pd,
                entity_type="visit",
                entity_id=visit_id,
                action="review",
                from_status=previous,
                to_status="reviewed",
                operator=data.operator,
                note=data.review_opinion,
            )
            return self._copy(updated)

    def approve_visit(self, project_id: str, visit_id: str, data: OperationInput) -> VisitRecord:
        with self._lock:
            return self._visit_transition(project_id, visit_id, data, "approved", "approve")

    def reject_visit(self, project_id: str, visit_id: str, data: OperationInput) -> VisitRecord:
        with self._lock:
            return self._visit_transition(project_id, visit_id, data, "rejected", "reject")

    def withdraw_visit(self, project_id: str, visit_id: str, data: OperationInput) -> VisitRecord:
        with self._lock:
            return self._visit_transition(
                project_id, visit_id, data, "withdrawn", "withdraw", require_reason=True
            )

    def archive_visit(self, project_id: str, visit_id: str, data: OperationInput) -> VisitRecord:
        with self._lock:
            self._visit_transition(project_id, visit_id, data, "archived", "archive")
            pd = self._pd(project_id)
            stored = pd.visits[visit_id]
            stored.archived_at = stored.updated_at
            return self._copy(stored)

    def list_visits_of_change(self, project_id: str, change_id: str) -> list[VisitRecord]:
        with self._lock:
            pd = self._pd(project_id)
            self._change_or_404(pd, change_id)
            items = [v for v in pd.visits.values() if v.change_id == change_id]
            return [self._copy(i) for i in sorted(items, key=lambda x: x.code)]

    # ---------------- 工程量 ----------------
    def _quantity_bucket(
        self, pd: _ProjectChangeData, data: QuantityInput | None, record: QuantityRecord | None
    ) -> str:
        change_id = data.change_id if data else record.change_id  # type: ignore[union-attr]
        visit_id = data.visit_id if data else record.visit_id  # type: ignore[union-attr]
        return change_id or visit_id or ""

    def _quantity_or_404(
        self, pd: _ProjectChangeData, quantity_id: str
    ) -> tuple[str, QuantityRecord]:
        for key, items in pd.quantities.items():
            for record in items:
                if record.id == quantity_id:
                    return key, record
        raise NotFoundError("工程量记录不存在")

    def create_quantity(self, project_id: str, data: QuantityInput) -> QuantityRecord:
        with self._lock:
            pd = self._pd(project_id)
            existing = self._check_idem(pd, "quantity.create", data.idempotency_key)
            if existing is not None:
                return existing
            if data.change_id:
                change = self._change_or_404(pd, data.change_id)
                if change.status in {"draft", "withdrawn"}:
                    raise BusinessRuleError("变更未提交，不能登记工程量")
            else:
                visit = self._visit_or_404(pd, data.visit_id or "")
                if visit.status in {"draft", "withdrawn"}:
                    raise BusinessRuleError("签证未提交，不能登记工程量")
            key = data.change_id or data.visit_id or ""
            bucket = pd.quantities.setdefault(key, [])
            codes = {line.code.upper() for record in bucket for line in record.lines}
            duplicates = [line.code for line in data.lines if line.code.upper() in codes]
            if duplicates:
                raise ConflictError(f"工程量编码已存在：{'、'.join(duplicates)}")
            lines = [
                QuantityLine(
                    code=line.code.strip().upper(),
                    name=line.name,
                    specification=line.specification,
                    unit=line.unit,
                    quantity=_qty(line.quantity),
                    unit_price=_money(line.unit_price),
                    amount=_money(_qty(line.quantity) * _money(line.unit_price)),
                    calculation_basis=line.calculation_basis,
                    location=line.location,
                    work_date=line.work_date,
                    contract_item_code=line.contract_item_code,
                )
                for line in data.lines
            ]
            now = self._clock()
            record = QuantityRecord(
                project_id=project_id,
                code=self._next_code(pd, "quantity"),
                change_id=data.change_id,
                visit_id=data.visit_id,
                lines=lines,
                amount=_money(sum((line.amount for line in lines), Decimal("0"))),
                idempotency_key=data.idempotency_key,
                created_at=now,
                updated_at=now,
            )
            bucket.append(record)
            self._event(
                pd,
                entity_type="quantity",
                entity_id=record.id,
                action="create",
                from_status=None,
                to_status="draft",
                operator=data.operator,
            )
            self._remember(pd, "quantity.create", data.idempotency_key, record)
            return self._copy(record)

    def list_quantities(
        self, project_id: str, *, change_id: str | None = None, visit_id: str | None = None
    ) -> list[QuantityRecord]:
        with self._lock:
            pd = self._pd(project_id)
            keys = [change_id or visit_id] if (change_id or visit_id) else list(pd.quantities)
            items: list[QuantityRecord] = []
            for key in keys:
                items.extend(pd.quantities.get(key or "", []))
            return [self._copy(i) for i in sorted(items, key=lambda x: (x.code, x.version))]

    def _apply_quantities(
        self, record: QuantityRecord, values: dict[str, Decimal], label: str
    ) -> dict[str, Decimal]:
        known = {line.code: line for line in record.lines}
        unknown = [code for code in values if code not in known]
        if unknown:
            raise BusinessRuleError(f"{label}包含不存在的工程量编码：{'、'.join(unknown)}")
        return {code: _qty(value) for code, value in values.items()}

    def _new_quantity_version(
        self, pd: _ProjectChangeData, record: QuantityRecord, *, operator: str, action: str
    ) -> QuantityRecord:
        key, _ = self._quantity_or_404(pd, record.id)
        bucket = pd.quantities[key]
        bucket.remove(record)
        now = self._clock()
        version = record.model_copy(
            update={"version": record.version + 1, "updated_at": now}
        )
        bucket.append(version)
        self._event(
            pd,
            entity_type="quantity",
            entity_id=version.id,
            action=action,
            from_status=record.status,
            to_status=version.status,
            operator=operator,
        )
        return version

    def verify_quantity(
        self, project_id: str, quantity_id: str, data: QuantityVerifyInput
    ) -> QuantityRecord:
        with self._lock:
            pd = self._pd(project_id)
            _, record = self._quantity_or_404(pd, quantity_id)
            self._require_transition(
                "工程量", record.status, "verified",
                {"draft": ("verified",), "verified": (), "reviewed": (), "confirmed": ()},
            )
            values = self._apply_quantities(record, data.verified_quantities, "核实数量")
            now = self._clock()
            stored = self._new_quantity_version(pd, record, operator=data.operator, action="verify")
            stored.status = "verified"
            stored.verified_quantities = {**record.verified_quantities, **values}
            stored.verified_by = data.operator
            stored.verified_at = now
            return self._copy(stored)

    def review_quantity(
        self, project_id: str, quantity_id: str, data: QuantityReviewInput
    ) -> QuantityRecord:
        with self._lock:
            pd = self._pd(project_id)
            _, record = self._quantity_or_404(pd, quantity_id)
            self._require_transition(
                "工程量", record.status, "reviewed",
                {"verified": ("reviewed",), "draft": (), "reviewed": (), "confirmed": ()},
            )
            values = self._apply_quantities(record, data.reviewed_quantities, "审核数量")
            now = self._clock()
            stored = self._new_quantity_version(pd, record, operator=data.operator, action="review")
            stored.status = "reviewed"
            stored.reviewed_quantities = {**record.reviewed_quantities, **values}
            stored.review_note = data.note
            stored.reviewed_by = data.operator
            stored.reviewed_at = now
            return self._copy(stored)

    def confirm_quantity(
        self, project_id: str, quantity_id: str, data: QuantityConfirmInput
    ) -> QuantityRecord:
        with self._lock:
            pd = self._pd(project_id)
            _, record = self._quantity_or_404(pd, quantity_id)
            if record.status == "confirmed":
                if data.idempotency_key and record.idempotency_key == data.idempotency_key:
                    return self._copy(record)
                raise BusinessRuleError("工程量已确认，不能重复确认")
            self._require_transition(
                "工程量", record.status, "confirmed",
                {"reviewed": ("confirmed",), "draft": (), "verified": (), "confirmed": ()},
            )
            values = data.confirmed_quantities or record.reviewed_quantities
            if not values:
                raise BusinessRuleError("确认数量不能为空，须先完成审核数量登记")
            values = self._apply_quantities(record, values, "确认数量")
            now = self._clock()
            stored = self._new_quantity_version(
                pd, record, operator=data.operator, action="confirm"
            )
            stored.status = "confirmed"
            stored.confirmed_quantities = values
            stored.confirmed_by = data.operator
            stored.confirmed_at = now
            prices = {line.code: line.unit_price for line in record.lines}
            # 合价统一按 2 位 ROUND_HALF_UP 汇总：逐行先乘再整体量化，避免多次舍入偏差
            total = sum((prices[code] * qty for code, qty in values.items()), Decimal("0"))
            stored.amount = _money(total)
            return self._copy(stored)

    # ---------------- 费用测算 ----------------
    def _cost_or_404(self, pd: _ProjectChangeData, cost_id: str) -> tuple[str, CostRecord]:
        for key, items in pd.costs.items():
            for record in items:
                if record.id == cost_id:
                    return key, record
        raise NotFoundError("费用测算记录不存在")

    def _compute_cost(
        self,
        *,
        contract_before_amount: Decimal,
        increase_amount: Decimal,
        decrease_amount: Decimal,
        visit_amount: Decimal,
        tax_rate: Decimal,
    ) -> tuple[Decimal, Decimal, Decimal]:
        before = _money(contract_before_amount)
        increase = _money(increase_amount)
        decrease = _money(decrease_amount)
        visit = _money(visit_amount)
        net = _money(increase - decrease + visit)
        tax = _money(net * tax_rate)
        return net, tax, _money(before + net + tax)

    def create_cost(self, project_id: str, data: CostInput) -> CostRecord:
        with self._lock:
            pd = self._pd(project_id)
            existing = self._check_idem(pd, "cost.create", data.idempotency_key)
            if existing is not None:
                return existing
            if data.change_id:
                self._change_or_404(pd, data.change_id)
            else:
                self._visit_or_404(pd, data.visit_id or "")
            subject_code = ""
            if data.cost_subject_id:
                subject_code = self._resolve_link(
                    project_id, "cost_subject", data.cost_subject_id
                )[0]
            net, tax, with_tax = self._compute_cost(
                contract_before_amount=data.contract_before_amount,
                increase_amount=data.increase_amount,
                decrease_amount=data.decrease_amount,
                visit_amount=data.visit_amount,
                tax_rate=data.tax_rate,
            )
            key = data.change_id or data.visit_id or ""
            bucket = pd.costs.setdefault(key, [])
            now = self._clock()
            record = CostRecord(
                project_id=project_id,
                code=self._next_code(pd, "cost"),
                version=len(bucket) + 1,
                change_id=data.change_id,
                visit_id=data.visit_id,
                contract_before_amount=_money(data.contract_before_amount),
                increase_amount=_money(data.increase_amount),
                decrease_amount=_money(data.decrease_amount),
                visit_amount=_money(data.visit_amount),
                net_amount=net,
                tax_rate=data.tax_rate,
                tax_amount=tax,
                amount_with_tax=with_tax,
                estimated_cost=_money(data.estimated_cost),
                cost_subject_id=data.cost_subject_id,
                cost_subject_code=subject_code,
                description=data.description,
                calculation_basis=data.calculation_basis,
                idempotency_key=data.idempotency_key,
                created_at=now,
                updated_at=now,
            )
            bucket.append(record)
            self._event(
                pd,
                entity_type="cost",
                entity_id=record.id,
                action="create",
                from_status=None,
                to_status="draft",
                operator=data.operator,
            )
            self._remember(pd, "cost.create", data.idempotency_key, record)
            return self._copy(record)

    def list_costs(
        self, project_id: str, *, change_id: str | None = None, visit_id: str | None = None
    ) -> list[CostRecord]:
        with self._lock:
            pd = self._pd(project_id)
            keys = [change_id or visit_id] if (change_id or visit_id) else list(pd.costs)
            items: list[CostRecord] = []
            for key in keys:
                items.extend(pd.costs.get(key or "", []))
            return [self._copy(i) for i in sorted(items, key=lambda x: (x.code, x.version))]

    def _latest_cost(self, items: list[CostRecord]) -> CostRecord | None:
        if not items:
            return None
        return max(items, key=lambda x: x.version)

    def review_cost(self, project_id: str, cost_id: str, data: CostReviewInput) -> CostRecord:
        with self._lock:
            pd = self._pd(project_id)
            key, record = self._cost_or_404(pd, cost_id)
            latest = self._latest_cost(pd.costs[key])
            if latest is None or latest.id != record.id:
                raise BusinessRuleError("只能审核最新版本的费用测算")
            if record.status not in {"draft", "estimated"}:
                raise BusinessRuleError(f"费用测算状态 {record.status} 不允许审核")
            now = self._clock()
            updated = record.model_copy(
                update={
                    "status": "reviewed",
                    "reviewed_cost": _money(data.reviewed_cost),
                    "reviewed_by": data.operator,
                    "reviewed_at": now,
                    "updated_at": now,
                }
            )
            pd.costs[key] = [updated if i.id == record.id else i for i in pd.costs[key]]
            self._event(
                pd,
                entity_type="cost",
                entity_id=record.id,
                action="review",
                from_status=record.status,
                to_status="reviewed",
                operator=data.operator,
                note=data.note,
            )
            return self._copy(updated)

    def confirm_cost(self, project_id: str, cost_id: str, data: CostConfirmInput) -> CostRecord:
        with self._lock:
            pd = self._pd(project_id)
            key, record = self._cost_or_404(pd, cost_id)
            if record.status == "confirmed":
                raise BusinessRuleError("费用测算已确认，不能重复确认")
            if record.status != "reviewed":
                raise BusinessRuleError("费用测算须先完成审核才能确认")
            now = self._clock()
            updated = record.model_copy(
                update={
                    "status": "confirmed",
                    "confirmed_cost": _money(data.confirmed_cost),
                    "confirmed_by": data.operator,
                    "confirmed_at": now,
                    "updated_at": now,
                }
            )
            pd.costs[key] = [updated if i.id == record.id else i for i in pd.costs[key]]
            self._event(
                pd,
                entity_type="cost",
                entity_id=record.id,
                action="confirm",
                from_status=record.status,
                to_status="confirmed",
                operator=data.operator,
                note=data.note,
            )
            return self._copy(updated)

    def list_cost_links(self, project_id: str) -> list[CostLinkRecord]:
        with self._lock:
            return [self._copy(i) for i in self._pd(project_id).cost_links.values()]

    # ---------------- 进度影响 ----------------
    def create_impact(self, project_id: str, data: ImpactInput) -> ImpactRecord:
        with self._lock:
            pd = self._pd(project_id)
            existing = self._check_idem(pd, "impact.create", data.idempotency_key)
            if existing is not None:
                return existing
            change = self._change_or_404(pd, data.change_id)
            code, name = self._resolve_link(project_id, "wbs", data.wbs_task_id)
            delay = max((data.adjusted_finish - data.original_finish).days, 0)
            start_delay = max((data.adjusted_start - data.original_start).days, 0)
            now = self._clock()
            record = ImpactRecord(
                project_id=project_id,
                code=self._next_code(pd, "impact"),
                change_id=data.change_id,
                wbs_task_id=data.wbs_task_id,
                wbs_task_code=code,
                wbs_task_name=name,
                original_start=data.original_start,
                original_finish=data.original_finish,
                adjusted_start=data.adjusted_start,
                adjusted_finish=data.adjusted_finish,
                delay_days=delay,
                start_delay_days=start_delay,
                critical_path=data.critical_path,
                description=data.description,
                mitigation=data.mitigation,
                operator=data.operator,
                idempotency_key=data.idempotency_key,
                created_at=now,
            )
            pd.impacts.setdefault(data.change_id, []).append(record)
            self._event(
                pd,
                entity_type="impact",
                entity_id=record.id,
                action="create",
                from_status=None,
                to_status=change.status,
                operator=data.operator,
                note=f"延误 {delay} 天",
            )
            self._remember(pd, "impact.create", data.idempotency_key, record)
            return self._copy(record)

    def list_impacts(
        self, project_id: str, *, change_id: str | None = None
    ) -> list[ImpactRecord]:
        with self._lock:
            pd = self._pd(project_id)
            keys = [change_id] if change_id else list(pd.impacts)
            items: list[ImpactRecord] = []
            for key in keys:
                items.extend(pd.impacts.get(key or "", []))
            return [self._copy(i) for i in sorted(items, key=lambda x: x.code)]

    # ---------------- 实施跟踪 ----------------
    def start_implementation(
        self, project_id: str, change_id: str, data: ImplementationInput
    ) -> ImplementationRecord:
        with self._lock:
            pd = self._pd(project_id)
            change = self._change_or_404(pd, change_id)
            existing = self._check_idem(pd, "implementation.start", data.idempotency_key)
            if existing is not None:
                return existing
            if change.status != "approved":
                raise BusinessRuleError("变更审批通过后才能登记实施")
            if change_id in pd.implementations:
                raise ConflictError("变更已登记实施，不能重复登记")
            attachments = self._attachments(project_id, data.attachments)
            now = self._clock()
            record = ImplementationRecord(
                project_id=project_id,
                code=self._next_code(pd, "implementation"),
                change_id=change_id,
                owner=data.owner,
                start_date=data.start_date,
                progress=data.progress,
                description=data.description,
                attachments=attachments,
                idempotency_key=data.idempotency_key,
                created_at=now,
                updated_at=now,
            )
            pd.implementations[change_id] = record
            self._event(
                pd,
                entity_type="implementation",
                entity_id=record.id,
                action="start",
                from_status=change.status,
                to_status="in_progress",
                operator=data.operator,
                note=data.description,
            )
            self._remember(pd, "implementation.start", data.idempotency_key, record)
            return self._copy(record)

    def get_implementation(self, project_id: str, change_id: str) -> ImplementationRecord:
        with self._lock:
            pd = self._pd(project_id)
            self._change_or_404(pd, change_id)
            record = pd.implementations.get(change_id)
            if record is None:
                raise NotFoundError("变更尚未登记实施")
            return self._copy(record)

    def _require_open_implementation(
        self, pd: _ProjectChangeData, change_id: str
    ) -> ImplementationRecord:
        record = pd.implementations.get(change_id)
        if record is None:
            raise BusinessRuleError("变更尚未登记实施")
        if record.status == "completed":
            raise BusinessRuleError("实施已完成，不能再修改实施过程")
        return record

    def update_implementation(
        self, project_id: str, change_id: str, data: ImplementationUpdate
    ) -> ImplementationRecord:
        with self._lock:
            pd = self._pd(project_id)
            record = self._require_open_implementation(pd, change_id)
            patch = data.model_dump(exclude_none=True, exclude={"operator"})
            if data.attachments is not None:
                patch["attachments"] = self._attachments(project_id, data.attachments)
            updated = record.model_copy(update={**patch, "updated_at": self._clock()})
            pd.implementations[change_id] = updated
            self._event(
                pd,
                entity_type="implementation",
                entity_id=record.id,
                action="update",
                from_status=record.status,
                to_status=updated.status,
                operator=data.operator,
                note=data.description or data.note,
            )
            return self._copy(updated)

    def add_implementation_check(
        self, project_id: str, change_id: str, data: ImplementationCheckInput
    ) -> ImplementationRecord:
        with self._lock:
            pd = self._pd(project_id)
            record = self._require_open_implementation(pd, change_id)
            check: dict[str, Any] = {
                "check_date": data.check_date.isoformat(),
                "conclusion": data.conclusion,
                "operator": data.operator,
                "note": data.note,
                "quality_record_id": data.quality_record_id,
                "safety_record_id": data.safety_record_id,
                "created_at": self._clock().isoformat(),
            }
            for module, record_id in (
                ("quality", data.quality_record_id),
                ("safety", data.safety_record_id),
            ):
                if record_id:
                    self._resolve_link(project_id, module, record_id)
            updated = record.model_copy(
                update={"checks": [*record.checks, check], "updated_at": self._clock()}
            )
            pd.implementations[change_id] = updated
            self._event(
                pd,
                entity_type="implementation",
                entity_id=record.id,
                action="check",
                from_status=record.status,
                to_status=updated.status,
                operator=data.operator,
                note=data.conclusion,
            )
            return self._copy(updated)

    def complete_implementation(
        self, project_id: str, change_id: str, data: ImplementationCompleteInput
    ) -> ImplementationRecord:
        with self._lock:
            pd = self._pd(project_id)
            change = self._change_or_404(pd, change_id)
            record = self._require_open_implementation(pd, change_id)
            if data.finish_date < record.start_date:
                raise BusinessRuleError("实施完成日期不能早于实施开始日期")
            now = self._clock()
            updated = record.model_copy(
                update={
                    "status": "completed",
                    "finish_date": data.finish_date,
                    "progress": 100,
                    "description": data.description or record.description,
                    "updated_at": now,
                }
            )
            pd.implementations[change_id] = updated
            # 审批通过不代表实施完成：完成单独登记后才进入 implemented
            self._require_transition("变更", change.status, "implemented", _CHANGE_TRANSITIONS)
            change.status = "implemented"
            change.implemented = True
            change.updated_at = now
            self._event(
                pd,
                entity_type="implementation",
                entity_id=record.id,
                action="complete",
                from_status=record.status,
                to_status="completed",
                operator=data.operator,
                note=data.description,
            )
            self._event(
                pd,
                entity_type="change",
                entity_id=change_id,
                action="implementation_completed",
                from_status="approved",
                to_status="implemented",
                operator=data.operator,
                note=data.description,
            )
            return self._copy(updated)

    # ---------------- 归档检查 ----------------
    def archive_check(self, project_id: str, change_id: str) -> ArchiveCheck:
        with self._lock:
            pd = self._pd(project_id)
            change = self._change_or_404(pd, change_id)
            attachments = list(change.attachments)
            for visit in pd.visits.values():
                if visit.change_id == change_id:
                    attachments.extend(visit.attachments)
            for record in pd.assessments.get(change_id, []):
                attachments.extend(record.attachments)
            items: list[ArchiveItem] = []
            for key, label in ARCHIVE_REQUIRED_DOCS:
                matched = [
                    ref for ref in attachments if key in _strip(ref.note).lower()
                ]
                items.append(
                    ArchiveItem(key=key, label=label, present=bool(matched), documents=matched)
                )
            return ArchiveCheck(
                change_id=change_id,
                ready=all(item.present for item in items),
                items=items,
            )

    # ---------------- 检索 ----------------
    def search_changes(self, project_id: str, data: ChangeSearchInput) -> list[ChangeRecord]:
        with self._lock:
            items = list(self._pd(project_id).changes.values())

        def match(record: ChangeRecord) -> bool:
            if data.change_type and record.change_type != data.change_type:
                return False
            if data.status and record.status != data.status:
                return False
            if data.urgency and record.urgency != data.urgency:
                return False
            if data.contract_id and record.contract_id != data.contract_id:
                return False
            if data.subcontract_party_id and (
                record.subcontract_party_id != data.subcontract_party_id
            ):
                return False
            if data.has_attachment is not None and bool(record.attachments) != data.has_attachment:
                return False
            if data.proposed_from and record.proposed_on < data.proposed_from:
                return False
            if data.proposed_to and record.proposed_on > data.proposed_to:
                return False
            if data.keyword:
                haystack = " ".join(
                    [record.code, record.title, record.reason, record.original_design,
                     record.revised_design, record.proposer, record.proposed_by_org]
                )
                if not _contains(haystack, data.keyword):
                    return False
            return True

        return [self._copy(i) for i in sorted(filter(match, items), key=lambda x: x.code)]

    def search_visits(self, project_id: str, data: VisitSearchInput) -> list[VisitRecord]:
        with self._lock:
            items = list(self._pd(project_id).visits.values())

        def match(record: VisitRecord) -> bool:
            if data.status and record.status != data.status:
                return False
            if data.event_type and record.event_type != data.event_type:
                return False
            if data.responsible_party and record.responsible_party != data.responsible_party:
                return False
            if data.has_attachment is not None and bool(record.attachments) != data.has_attachment:
                return False
            if data.event_from and record.event_date < data.event_from:
                return False
            if data.event_to and record.event_date > data.event_to:
                return False
            if data.keyword:
                haystack = " ".join(
                    [record.code, record.event_location, record.event_description,
                     record.responsible_party, record.change_code]
                )
                if not _contains(haystack, data.keyword):
                    return False
            return True

        return [self._copy(i) for i in sorted(filter(match, items), key=lambda x: x.code)]

    # ---------------- 统计与预警 ----------------
    def statistics(self, project_id: str) -> ChangeStatistics:
        with self._lock:
            pd = self._pd(project_id)
            changes = list(pd.changes.values())
            visits = list(pd.visits.values())
            costs = [c for items in pd.costs.values() for c in items]
            impacts = [i for items in pd.impacts.values() for i in items]

        stats = ChangeStatistics(total=len(changes))
        by_type: dict[str, int] = {}
        by_contract: dict[str, int] = {}
        by_party: dict[str, int] = {}
        by_month: dict[str, int] = {}
        for change in changes:
            by_type[change.change_type] = by_type.get(change.change_type, 0) + 1
            contract_key = change.contract_code or "未关联合同"
            by_contract[contract_key] = by_contract.get(contract_key, 0) + 1
            by_month[change.proposed_on.strftime("%Y-%m")] = (
                by_month.get(change.proposed_on.strftime("%Y-%m"), 0) + 1
            )
            if change.status == "draft":
                stats.draft += 1
            elif change.status in {"submitted", "reviewing"}:
                stats.pending_approval += 1
            elif change.status == "approved":
                stats.approved += 1
            elif change.status == "implemented":
                stats.implemented += 1
            elif change.status == "archived":
                stats.archived += 1
            elif change.status == "rejected":
                stats.rejected += 1
        for visit in visits:
            by_party[visit.responsible_party] = by_party.get(visit.responsible_party, 0) + 1

        # 只有审批通过的变更才计入正式变更金额；未审批一律排除。
        approved_ids = {
            c.id for c in changes if c.status in {"approved", "implemented", "archived"}
        }
        confirmed_visit_ids = {
            v.id
            for v in visits
            if v.status in {"approved", "archived"}
            and self._visit_cost_confirmed(pd, v.id)
        }
        for record in costs:
            # 三类费用按状态互斥统计：已确认 / 已审核待确认 / 预计。
            if record.status == "confirmed":
                stats.confirmed_cost += record.confirmed_cost or Decimal("0")
                if record.change_id and record.change_id in approved_ids:
                    stats.increase_amount += record.increase_amount
                    stats.decrease_amount += record.decrease_amount
                    stats.approved_net_amount += record.net_amount
                elif (
                    record.visit_id
                    and record.visit_id in confirmed_visit_ids
                ):
                    stats.confirmed_visit_amount += record.visit_amount
            elif record.status == "reviewed":
                stats.reviewed_cost += record.reviewed_cost or Decimal("0")
            else:
                stats.estimated_cost += record.estimated_cost

        stats.by_type = by_type
        stats.by_contract = by_contract
        stats.by_responsible_party = by_party
        stats.by_month = dict(sorted(by_month.items()))
        stats.delay_days = sum(i.delay_days for i in impacts)
        stats.critical_path_count = sum(1 for i in impacts if i.critical_path)

        visit_stats = VisitStatistics(total=len(visits))
        for visit in visits:
            if visit.status == "submitted":
                visit_stats.pending_verify += 1
            elif visit.status == "verified":
                visit_stats.pending_review += 1
            elif visit.status == "reviewed":
                visit_stats.pending_approval += 1
            elif visit.status == "approved":
                visit_stats.approved += 1
            elif visit.status == "archived":
                visit_stats.archived += 1
        visit_stats.confirmed_amount = stats.confirmed_visit_amount
        stats.visits = visit_stats
        return stats.model_copy(deep=True)

    def _visit_cost_confirmed(self, pd: _ProjectChangeData, visit_id: str) -> bool:
        return any(
            record.status == "confirmed" for record in pd.costs.get(visit_id, [])
        )

    def warnings(self, project_id: str, *, today: date | None = None) -> list[ChangeWarning]:
        with self._lock:
            pd = self._pd(project_id)
            changes = [self._copy(i) for i in pd.changes.values()]
            visits = [self._copy(i) for i in pd.visits.values()]
            quantities_keys = {
                key for key, items in pd.quantities.items() if items
            }
            pending_links = {
                link.source_id for link in pd.cost_links.values() if link.status == "pending"
            }
        reference = today or _today()
        result: list[ChangeWarning] = []
        for change in changes:
            if change.status in {"submitted", "reviewing"}:
                overdue = (reference - change.proposed_on).days
                if overdue > 7:
                    result.append(
                        ChangeWarning(
                            kind="overdue_unhandled",
                            entity_type="change",
                            entity_id=change.id,
                            code=change.code,
                            title=change.title,
                            status=change.status,
                            detail=f"提交后 {overdue} 天仍未完成审批",
                            days_overdue=overdue - 7,
                        )
                    )
            if not change.attachments:
                result.append(
                    ChangeWarning(
                        kind="missing_attachment",
                        entity_type="change",
                        entity_id=change.id,
                        code=change.code,
                        title=change.title,
                        status=change.status,
                        detail="变更缺少附件与关联资料",
                    )
                )
            if change.status == "approved":
                result.append(
                    ChangeWarning(
                        kind="approved_not_implemented",
                        entity_type="change",
                        entity_id=change.id,
                        code=change.code,
                        title=change.title,
                        status=change.status,
                        detail="已审批通过但尚未登记实施",
                    )
                )
            if change.status in {"submitted", "reviewing"}:
                missing = [t for t in ASSESSMENT_TYPES if t not in change.assessments]
                if missing:
                    result.append(
                        ChangeWarning(
                            kind="assessment_incomplete",
                            entity_type="change",
                            entity_id=change.id,
                            code=change.code,
                            title=change.title,
                            status=change.status,
                            detail="缺少评估：" + "、".join(ASSESSMENT_LABELS[t] for t in missing),
                        )
                    )
            if change.status == "approved" and change.id not in quantities_keys:
                result.append(
                    ChangeWarning(
                        kind="missing_quantity",
                        entity_type="change",
                        entity_id=change.id,
                        code=change.code,
                        title=change.title,
                        status=change.status,
                        detail="已审批通过但尚未登记工程量",
                    )
                )
            if change.id in pending_links:
                result.append(
                    ChangeWarning(
                        kind="pending_cost_link",
                        entity_type="change",
                        entity_id=change.id,
                        code=change.code,
                        title=change.title,
                        status=change.status,
                        detail="存在待处理的成本关联记录，成本模块未入账",
                    )
                )
        for visit in visits:
            if visit.status == "submitted":
                overdue = (reference - visit.event_date).days
                if overdue > 7:
                    result.append(
                        ChangeWarning(
                            kind="overdue_unhandled",
                            entity_type="visit",
                            entity_id=visit.id,
                            code=visit.code,
                            title=visit.event_location,
                            status=visit.status,
                            detail=f"签证提交后 {overdue} 天仍未完成现场核实",
                            days_overdue=overdue - 7,
                        )
                    )
            if not visit.attachments:
                result.append(
                    ChangeWarning(
                        kind="missing_attachment",
                        entity_type="visit",
                        entity_id=visit.id,
                        code=visit.code,
                        title=visit.event_location,
                        status=visit.status,
                        detail="签证缺少现场照片与资料",
                    )
                )
        return result

    def list_events(
        self, project_id: str, *, entity_type: str | None = None, entity_id: str | None = None
    ) -> list[StatusEvent]:
        with self._lock:
            events = list(self._pd(project_id).events)
        if entity_type:
            events = [e for e in events if e.entity_type == entity_type]
        if entity_id:
            events = [e for e in events if e.entity_id == entity_id]
        return [self._copy(e) for e in events]

    # ---------------- 详情 ----------------
    def change_detail(self, project_id: str, change_id: str) -> ChangeDetail:
        # 锁内只取变更数据快照并释放锁，跨模块资料查询在锁外执行，避免双仓储锁嵌套。
        with self._lock:
            pd = self._pd(project_id)
            change = self._change_or_404(pd, change_id)
            change_copy = self._copy(change)
            visits = [
                self._copy(v) for v in pd.visits.values() if v.change_id == change_id
            ]
            assessments = [self._copy(a) for a in pd.assessments.get(change_id, [])]
            quantities = [self._copy(q) for q in pd.quantities.get(change_id, [])]
            costs = [self._copy(c) for c in pd.costs.get(change_id, [])]
            impacts = [self._copy(i) for i in pd.impacts.get(change_id, [])]
            implementation = pd.implementations.get(change_id)
            entity_ids = {change_id} | {v.id for v in visits}
            entity_ids |= {a.id for a in assessments}
            entity_ids |= {q.id for q in quantities}
            entity_ids |= {c.id for c in costs}
            entity_ids |= {i.id for i in impacts}
            if implementation is not None:
                entity_ids.add(implementation.id)
            events = [self._copy(e) for e in pd.events if e.entity_id in entity_ids]
            cost_links = [
                self._copy(link) for link in pd.cost_links.values() if link.source_id in entity_ids
            ]
        links = self._change_links(change_copy)
        documents = self._document_summaries(project_id, change_copy.attachments)
        return ChangeDetail(
            change=change_copy,
            visits=visits,
            assessments=assessments,
            quantities=quantities,
            costs=costs,
            impacts=impacts,
            implementation=self._copy(implementation) if implementation else None,
            links=links,
            events=events,
            cost_links=cost_links,
            documents=documents,
        )

    def _change_links(self, change: ChangeRecord) -> list[ChangeLink]:
        links: list[ChangeLink] = []
        pairs = (
            ("wbs", change.wbs_task_id, change.wbs_task_code, change.wbs_task_name),
            ("schedule", change.schedule_plan_id, change.schedule_plan_code, ""),
            ("contract", change.contract_id, change.contract_code, ""),
            (
                "subcontract",
                change.subcontract_party_id,
                change.subcontract_party_code,
                change.subcontract_party_name,
            ),
        )
        for module, record_id, code, name in pairs:
            if record_id:
                links.append(
                    ChangeLink(
                        module=module,  # type: ignore[arg-type]
                        module_label=LINK_MODULE_LABELS[module],
                        record_id=record_id,
                        record_code=code,
                        record_name=name,
                    )
                )
        for ref in change.attachments:
            links.append(
                ChangeLink(
                    module="document",
                    module_label=LINK_MODULE_LABELS["document"],
                    record_id=ref.document_id,
                    record_code=ref.document_code,
                    record_name=ref.document_name,
                )
            )
        return links

    def _document_summaries(
        self, project_id: str, attachments: list[AttachmentRef]
    ) -> list[DocumentAttachmentSummary]:
        """关联工程资料摘要：只按附件中显式 document_id 查询，不按文本推断关联。

        锁内已持有附件快照；此处逐个调用资料模块只读查询，只读且不修改资料档案。
        未装配查询或资料不可读取时标记 available=False 并保留已登记的引用标识，
        不伪造分类、状态与附件数量。
        """
        summaries: list[DocumentAttachmentSummary] = []
        for ref in attachments:
            record: DocumentRecord | None = None
            if self._document_lookup is not None:
                record = self._document_lookup(project_id, ref.document_id)
            if record is None or record.project_id != project_id:
                summaries.append(
                    DocumentAttachmentSummary(
                        document_id=ref.document_id,
                        document_code=ref.document_code,
                        document_name=ref.document_name,
                        note=ref.note,
                        available=False,
                    )
                )
                continue
            summaries.append(
                DocumentAttachmentSummary(
                    document_id=record.id,
                    document_code=record.code,
                    document_name=record.name,
                    category_name=record.category_name,
                    status=record.status,
                    archived=record.archived_date is not None or record.status == "archived",
                    archived_date=record.archived_date,
                    attachment_count=len(record.attachments),
                    note=ref.note,
                    available=True,
                )
            )
        return [item.model_copy(deep=True) for item in summaries]

    def list_document_change_briefs(
        self, project_id: str, document_id: str
    ) -> list[DocumentChangeBrief]:
        """资料侧反向只读摘要：按 attachments 中的 document_id 精确匹配当前项目变更。

        纯本地读取，不调用任何外部 Lookup，也不修改工程变更记录；返回深拷贝。
        """
        if not document_id:
            return []
        with self._lock:
            summaries = [
                DocumentChangeBrief(
                    change_id=change.id,
                    code=change.code,
                    title=change.title,
                    change_type=change.change_type,
                    status=change.status,
                    proposed_on=change.proposed_on,
                    project_id=change.project_id,
                )
                for change in self._pd(project_id).changes.values()
                if change.project_id == project_id
                and any(ref.document_id == document_id for ref in change.attachments)
            ]
        summaries.sort(key=lambda item: (item.proposed_on or date.min, item.code))
        return [item.model_copy(deep=True) for item in summaries]
