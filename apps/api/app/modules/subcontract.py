"""工程分包：分包单位档案、合同与清单、变更、进退场、计量、付款与履约预警。

独立 Repository 接口与进程内存实现。数据仅保存在应用进程内，服务重启即丢失；
不连接数据库、不含 ORM 或迁移。所有写入在单把 RLock 内完成：编号生成、状态机
流转、幂等与超额校验先于写入，失败不留下任何部分数据；历史一律只追加。

金额与工程量精度规则：
- 金额统一 Decimal、两位小数、ROUND_HALF_UP；
- 工程量统一 Decimal、三位小数、ROUND_HALF_UP；
- 税额 = 不含税金额 × 税率（四舍五入两位）；含税金额 = 不含税金额 + 税额，
  二者均由不含税金额推导，避免“含税 ÷ 税率”反推造成的累计舍入误差。

跨模块（WBS / 施工计划 / 质量 / 安全 / 劳务）只通过只读 lookup 读取展示字段，
绝不修改上游模块数据；关联对象必须存在且属于当前项目，否则拒绝绑定。

本模块仅管理付款申请与内部应付台账，不执行真实银行支付、不连接银行、不生成
已到账凭证；资质“核验状态”只是系统内部登记状态，不代表政府或第三方官方核验；
分包内部进度、质量、安全登记不替代 Schedule / Quality / Safety 模块的正式结论。
"""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from threading import RLock
from typing import Any, Literal, Protocol, Self
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_serializer, model_validator

from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError

# ---------------- 枚举 ----------------
PartyStatus = Literal["active", "inactive"]
VerifyStatus = Literal["unverified", "pending", "verified", "rejected", "expired"]
ContractStatus = Literal["draft", "active", "archived"]
PricingMethod = Literal["fixed_total", "unit_price", "provisional", "other"]
PaymentTermKind = Literal["advance", "progress", "completion", "settlement", "warranty", "other"]
ChangeStatus = Literal["draft", "submitted", "approved", "rejected"]
ChangeKind = Literal["variation", "supplementary"]
EntryStatus = Literal["draft", "submitted", "approved", "confirmed", "rejected"]
ExitStatus = Literal["draft", "submitted", "approved", "confirmed", "rejected"]
MeasurementStatus = Literal[
    "submitted", "reviewed", "approved", "confirmed", "returned", "rejected", "voided"
]
PaymentStatus = Literal["draft", "submitted", "approved", "paid", "rejected", "voided"]
EvaluationStatus = Literal["draft", "submitted", "finalized"]
IssueKind = Literal["quality", "safety"]

CODE_PREFIXES = {
    "party": "SPU",
    "certificate": "SCE",
    "contract": "SCT",
    "item": "SCI",
    "change": "SCG",
    "entry": "SEN",
    "exit": "SEX",
    "measurement": "SMS",
    "payment": "SPY",
    "evaluation": "SEV",
    "relation": "SRL",
}

_MONEY_Q = Decimal("0.01")
_QTY_Q = Decimal("0.001")
_RATE_Q = Decimal("0.0001")

_USCC_PATTERN = re.compile(r"^[0-9A-HJ-NPQRTUWXY]{2}\d{6}[0-9A-HJ-NPQRTUWXY]{10}$")

# 显式状态机：业务动作只能沿白名单推进。
_PARTY_TRANSITIONS: dict[str, tuple[str, ...]] = {"active": ("inactive",), "inactive": ()}
_CONTRACT_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "draft": ("active", "archived"),
    "active": ("archived",),
    "archived": (),
}
_CHANGE_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "draft": ("submitted", "rejected"),
    "submitted": ("approved", "rejected"),
    "approved": (),
    "rejected": (),
}
_ENTRY_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "draft": ("submitted", "rejected"),
    "submitted": ("approved", "rejected"),
    "approved": ("confirmed", "rejected"),
    "confirmed": (),
    "rejected": (),
}
_EXIT_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "draft": ("submitted", "rejected"),
    "submitted": ("approved", "rejected"),
    "approved": ("confirmed", "rejected"),
    "confirmed": (),
    "rejected": (),
}
_MEASUREMENT_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "submitted": ("reviewed", "returned", "rejected"),
    "reviewed": ("approved", "returned", "rejected"),
    "approved": ("confirmed", "rejected"),
    "confirmed": ("voided",),
    "returned": ("submitted",),
    "rejected": (),
    "voided": (),
}
_PAYMENT_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "draft": ("submitted", "rejected"),
    "submitted": ("approved", "rejected"),
    "approved": ("paid",),
    "paid": ("voided",),
    "rejected": (),
    "voided": (),
}
_EVALUATION_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "draft": ("submitted",),
    "submitted": ("finalized",),
    "finalized": (),
}

# 预警阈值
CERT_WARNING_DAYS = 30
CONTRACT_EXPIRING_DAYS = 30
AMOUNT_USAGE_WARN_RATIO = Decimal("0.9")
MEASURE_USAGE_WARN_RATIO = Decimal("0.9")
PAYMENT_USAGE_WARN_RATIO = Decimal("0.9")


# ---------------- 通用辅助 ----------------


def _now() -> datetime:
    return datetime.now(UTC)


def _today() -> date:
    return datetime.now(UTC).date()


def _money(value: Decimal | str | int | float, label: str) -> Decimal:
    """金额统一转 Decimal，两位小数，ROUND_HALF_UP；NaN/Infinity 视为非法。"""
    try:
        if isinstance(value, Decimal):
            amount = value
        elif isinstance(value, float):
            amount = Decimal(repr(value))
        elif isinstance(value, int):
            amount = Decimal(value)
        else:
            amount = Decimal(str(value).strip())
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"{label}格式非法") from exc
    if not amount.is_finite():
        raise ValueError(f"{label}格式非法")
    return amount.quantize(_MONEY_Q, rounding=ROUND_HALF_UP)


def _qty(value: Decimal | str | int | float, label: str) -> Decimal:
    """工程量统一转 Decimal，三位小数，ROUND_HALF_UP。"""
    try:
        if isinstance(value, Decimal):
            amount = value
        elif isinstance(value, float):
            amount = Decimal(repr(value))
        elif isinstance(value, int):
            amount = Decimal(value)
        else:
            amount = Decimal(str(value).strip())
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"{label}格式非法") from exc
    if not amount.is_finite():
        raise ValueError(f"{label}格式非法")
    return amount.quantize(_QTY_Q, rounding=ROUND_HALF_UP)


def _rate(value: Decimal | str | int | float) -> Decimal:
    """税率统一四位小数；0~1 之间。"""
    try:
        if isinstance(value, Decimal):
            amount = value
        else:
            amount = Decimal(str(value).strip())
    except (InvalidOperation, ValueError) as exc:
        raise ValueError("税率格式非法") from exc
    if not amount.is_finite():
        raise ValueError("税率格式非法")
    return amount.quantize(_RATE_Q, rounding=ROUND_HALF_UP)


def _round_money(value: Decimal) -> Decimal:
    return value.quantize(_MONEY_Q, rounding=ROUND_HALF_UP)


def _round_qty(value: Decimal) -> Decimal:
    return value.quantize(_QTY_Q, rounding=ROUND_HALF_UP)


def _contains(value: str, needle: str) -> bool:
    return needle.lower() in value.lower()


class _MoneyModel(BaseModel):
    """金额/工程量输入统一转 Decimal，输出统一字符串，保证前后端精度一致。"""

    @field_serializer("amount", when_used="json", check_fields=False)
    def _ser_amount(self, value: Decimal | None) -> str | None:
        return None if value is None else str(_round_money(value))

    @field_serializer("quantity", when_used="json", check_fields=False)
    def _ser_quantity(self, value: Decimal | None) -> str | None:
        return None if value is None else str(_round_qty(value))


# ---------------- 通用模型 ----------------


class StatusEvent(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex)
    action: str
    from_status: str | None = None
    to_status: str
    operator: str = ""
    note: str = ""
    created_at: datetime


class OperationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    operator: str = Field(default="", max_length=100)
    note: str = Field(default="", max_length=1000)
    reason: str = Field(default="", max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=100)


class Attachment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=500)
    url: str = Field(default="", max_length=1000)


# ---------------- 分包单位 ----------------


class PartyInput(BaseModel):
    """分包单位创建输入：严格校验，误传字段直接 422，不静默忽略。"""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=200)
    credit_code: str = Field(default="", max_length=18)
    legal_representative: str | None = Field(default=None, max_length=100)
    party_type: str = Field(default="professional", max_length=50)
    contact: str = Field(default="", max_length=100)
    phone: str = Field(default="", max_length=30)
    address: str = Field(default="", max_length=300)
    note: str = Field(default="", max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=100)


class PartyPatch(BaseModel):
    """分包单位局部更新：exclude_unset 保留未提交字段，误传字段报 422。"""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=200)
    credit_code: str | None = Field(default=None, max_length=18)
    legal_representative: str | None = Field(default=None, max_length=100)
    party_type: str | None = Field(default=None, max_length=50)
    contact: str | None = Field(default=None, max_length=100)
    phone: str | None = Field(default=None, max_length=30)
    address: str | None = Field(default=None, max_length=300)
    note: str | None = Field(default=None, max_length=1000)


class SubcontractParty(BaseModel):
    id: str
    project_id: str
    code: str
    name: str
    credit_code: str = ""
    legal_representative: str | None = None
    party_type: str = "professional"
    contact: str = ""
    phone: str = ""
    address: str = ""
    note: str = ""
    status: PartyStatus = "active"
    status_events: list[StatusEvent] = Field(default_factory=list)
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


class CertificateInput(BaseModel):
    """资质证照创建输入：严格校验误传字段。"""

    model_config = ConfigDict(extra="forbid")

    party_id: str = Field(min_length=1)
    name: str = Field(min_length=1, max_length=200)
    certificate_no: str = Field(min_length=1, max_length=100)
    level: str = Field(default="", max_length=50)
    valid_from: date | None = None
    valid_to: date | None = None
    attachments: list[Attachment] = Field(default_factory=list)
    note: str = Field(default="", max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=100)

    @model_validator(mode="after")
    def _dates(self) -> Self:
        if self.valid_from and self.valid_to and self.valid_to < self.valid_from:
            raise ValueError("证书有效期结束日期不能早于开始日期")
        return self


class CertificatePatch(BaseModel):
    """资质证照局部更新：exclude_unset 保留未提交字段。"""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=200)
    certificate_no: str | None = Field(default=None, min_length=1, max_length=100)
    level: str | None = Field(default=None, max_length=50)
    valid_from: date | None = None
    valid_to: date | None = None
    attachments: list[Attachment] | None = None
    note: str | None = Field(default=None, max_length=1000)


class CertificateVerifyInput(BaseModel):
    """证照核验：只接受系统内部登记状态，不代表官方核验。"""

    model_config = ConfigDict(extra="forbid")

    verify_status: VerifyStatus
    operator: str = Field(default="", max_length=100)
    note: str = Field(default="", max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=100)


class SubcontractCertificate(BaseModel):
    id: str
    project_id: str
    party_id: str
    party_name: str = ""
    code: str
    name: str
    certificate_no: str
    level: str = ""
    valid_from: date | None = None
    valid_to: date | None = None
    attachments: list[Attachment] = Field(default_factory=list)
    verify_status: VerifyStatus = "unverified"
    verify_events: list[StatusEvent] = Field(default_factory=list)
    note: str = ""
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


# ---------------- 合同 ----------------


class PaymentTermInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100)
    kind: PaymentTermKind = "progress"
    ratio: Decimal | None = Field(default=None, ge=0, le=1)
    amount: Decimal | None = Field(default=None, ge=0)
    condition: str = Field(default="", max_length=500)
    due_date: date | None = None


class PaymentTerm(PaymentTermInput):
    pass


class ContractInput(_MoneyModel):
    """分包合同创建输入：严格校验误传字段。"""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=200)
    party_id: str = Field(min_length=1)
    contract_type: str = Field(default="professional", max_length=50)
    scope: str = Field(default="", max_length=2000)
    work_area: str = Field(default="", max_length=300)
    signed_date: date | None = None
    planned_start: date | None = None
    planned_end: date | None = None
    pricing_method: PricingMethod = "unit_price"
    amount_ex_tax: Decimal = Field(ge=0)
    tax_rate: Decimal = Field(default=Decimal("0.09"), ge=0, le=1)
    quality_requirement: str = Field(default="", max_length=2000)
    safety_requirement: str = Field(default="", max_length=2000)
    duration_requirement: str = Field(default="", max_length=1000)
    breach_summary: str = Field(default="", max_length=2000)
    retention_ratio: Decimal = Field(default=Decimal("0.03"), ge=0, le=1)
    performance_bond_amount: Decimal = Field(default=Decimal("0"), ge=0)
    advance_amount: Decimal = Field(default=Decimal("0"), ge=0)
    deduction_rule: str = Field(default="", max_length=1000)
    payment_terms: list[PaymentTermInput] = Field(default_factory=list)
    attachments: list[Attachment] = Field(default_factory=list)
    note: str = Field(default="", max_length=2000)
    idempotency_key: str | None = Field(default=None, max_length=100)

    @model_validator(mode="after")
    def _normalize(self) -> Self:
        if self.planned_start and self.planned_end and self.planned_end < self.planned_start:
            raise ValueError("计划完工日期不能早于计划开工日期")
        object.__setattr__(self, "amount_ex_tax", _money(self.amount_ex_tax, "不含税金额"))
        object.__setattr__(self, "tax_rate", _rate(self.tax_rate))
        object.__setattr__(
            self, "performance_bond_amount", _money(self.performance_bond_amount, "履约保证金")
        )
        object.__setattr__(self, "advance_amount", _money(self.advance_amount, "预付款"))
        object.__setattr__(self, "retention_ratio", _rate(self.retention_ratio))
        return self


class ContractPatch(BaseModel):
    """分包合同局部更新：exclude_unset 保留未提交字段；归档合同由业务层阻断。"""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=200)
    contract_type: str | None = Field(default=None, max_length=50)
    scope: str | None = Field(default=None, max_length=2000)
    work_area: str | None = Field(default=None, max_length=300)
    signed_date: date | None = None
    planned_start: date | None = None
    planned_end: date | None = None
    pricing_method: PricingMethod | None = None
    quality_requirement: str | None = Field(default=None, max_length=2000)
    safety_requirement: str | None = Field(default=None, max_length=2000)
    duration_requirement: str | None = Field(default=None, max_length=1000)
    breach_summary: str | None = Field(default=None, max_length=2000)
    deduction_rule: str | None = Field(default=None, max_length=1000)
    note: str | None = Field(default=None, max_length=2000)
    payment_terms: list[PaymentTermInput] | None = None
    attachments: list[Attachment] | None = None


class ContractTotals(BaseModel):
    """合同金额口径：原合同额不可被变更覆盖，变更只累加有效金额。"""

    amount_ex_tax: Decimal = Decimal("0")
    tax_amount: Decimal = Decimal("0")
    amount_incl_tax: Decimal = Decimal("0")
    approved_change_amount: Decimal = Decimal("0")
    effective_amount_ex_tax: Decimal = Decimal("0")
    effective_tax_amount: Decimal = Decimal("0")
    effective_amount_incl_tax: Decimal = Decimal("0")
    confirmed_measurement_amount: Decimal = Decimal("0")
    approved_payment_amount: Decimal = Decimal("0")
    paid_amount: Decimal = Decimal("0")
    unpaid_amount: Decimal = Decimal("0")
    remaining_payable: Decimal = Decimal("0")
    retention_amount: Decimal = Decimal("0")
    advance_amount: Decimal = Decimal("0")
    payment_usage_ratio: Decimal = Decimal("0")
    amount_usage_ratio: Decimal = Decimal("0")

    @field_serializer("*", when_used="json")
    def _ser(self, value: Any) -> Any:
        if isinstance(value, Decimal):
            return str(_round_money(value))
        return value


class SubcontractContract(BaseModel):
    id: str
    project_id: str
    code: str
    name: str
    party_id: str
    party_name: str = ""
    contract_type: str = "professional"
    scope: str = ""
    work_area: str = ""
    signed_date: date | None = None
    planned_start: date | None = None
    planned_end: date | None = None
    pricing_method: PricingMethod = "unit_price"
    amount_ex_tax: Decimal = Decimal("0")
    tax_rate: Decimal = Decimal("0.09")
    tax_amount: Decimal = Decimal("0")
    amount_incl_tax: Decimal = Decimal("0")
    quality_requirement: str = ""
    safety_requirement: str = ""
    duration_requirement: str = ""
    breach_summary: str = ""
    retention_ratio: Decimal = Decimal("0.03")
    performance_bond_amount: Decimal = Decimal("0")
    advance_amount: Decimal = Decimal("0")
    deduction_rule: str = ""
    note: str = ""
    payment_terms: list[PaymentTerm] = Field(default_factory=list)
    attachments: list[Attachment] = Field(default_factory=list)
    status: ContractStatus = "draft"
    archived_at: datetime | None = None
    status_events: list[StatusEvent] = Field(default_factory=list)
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime

    @field_serializer(
        "amount_ex_tax",
        "tax_rate",
        "tax_amount",
        "amount_incl_tax",
        "retention_ratio",
        "performance_bond_amount",
        "advance_amount",
        when_used="json",
    )
    def _ser_money(self, value: Decimal) -> str:
        return str(value)


# ---------------- 合同清单 ----------------


class ItemInput(_MoneyModel):
    """合同清单创建输入：严格校验误传字段。"""

    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=200)
    unit: str = Field(default="", max_length=20)
    quantity: Decimal = Field(ge=0)
    unit_price: Decimal = Field(ge=0)
    location: str = Field(default="", max_length=300)
    work_area: str = Field(default="", max_length=300)
    scope_description: str = Field(default="", max_length=2000)
    note: str = Field(default="", max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=100)

    @model_validator(mode="after")
    def _normalize(self) -> Self:
        object.__setattr__(self, "quantity", _qty(self.quantity, "合同工程量"))
        object.__setattr__(self, "unit_price", _money(self.unit_price, "综合单价"))
        return self


class ItemPatch(BaseModel):
    """合同清单局部更新：exclude_unset 保留未提交字段，工程量/单价重算。"""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=200)
    unit: str | None = Field(default=None, max_length=20)
    quantity: Decimal | None = Field(default=None, ge=0)
    unit_price: Decimal | None = Field(default=None, ge=0)
    location: str | None = Field(default=None, max_length=300)
    work_area: str | None = Field(default=None, max_length=300)
    scope_description: str | None = Field(default=None, max_length=2000)
    note: str | None = Field(default=None, max_length=1000)


class SubcontractItem(BaseModel):
    id: str
    project_id: str
    contract_id: str
    code: str
    name: str
    unit: str = ""
    quantity: Decimal = Decimal("0")
    unit_price: Decimal = Decimal("0")
    amount: Decimal = Decimal("0")
    location: str = ""
    work_area: str = ""
    scope_description: str = ""
    note: str = ""
    # 有效合同工程量 = 原清单量 + 已批准变更调整量
    approved_quantity_adjustment: Decimal = Decimal("0")
    effective_quantity: Decimal = Decimal("0")
    confirmed_quantity: Decimal = Decimal("0")
    confirmed_amount: Decimal = Decimal("0")
    remaining_quantity: Decimal = Decimal("0")
    over_contract: bool = False
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime

    @field_serializer(
        "quantity",
        "unit_price",
        "amount",
        "approved_quantity_adjustment",
        "effective_quantity",
        "confirmed_quantity",
        "confirmed_amount",
        "remaining_quantity",
        when_used="json",
    )
    def _ser(self, value: Decimal) -> str:
        return str(value)


# ---------------- 合同变更 ----------------


class ItemQuantityAdjustment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_id: str = Field(min_length=1)
    quantity_delta: Decimal


class ChangeInput(_MoneyModel):
    """合同变更创建输入：严格校验误传字段。"""

    model_config = ConfigDict(extra="forbid")

    kind: ChangeKind = "variation"
    reason: str = Field(min_length=1, max_length=2000)
    scope_change: str = Field(default="", max_length=2000)
    amount_delta: Decimal = Field(default=Decimal("0"))
    duration_delta_days: int = Field(default=0, ge=-3650, le=3650)
    item_adjustments: list[ItemQuantityAdjustment] = Field(default_factory=list)
    attachments: list[Attachment] = Field(default_factory=list)
    note: str = Field(default="", max_length=2000)
    operator: str = Field(default="", max_length=100)
    idempotency_key: str | None = Field(default=None, max_length=100)

    @model_validator(mode="after")
    def _normalize(self) -> Self:
        object.__setattr__(self, "amount_delta", _money(self.amount_delta, "金额调整"))
        return self


class ChangeReviewInput(BaseModel):
    """合同变更审批动作输入。"""

    model_config = ConfigDict(extra="forbid")

    action: Literal["submit", "approve", "reject"]
    operator: str = Field(default="", max_length=100)
    comment: str = Field(default="", max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=100)


class SubcontractChange(BaseModel):
    id: str
    project_id: str
    contract_id: str
    code: str
    kind: ChangeKind = "variation"
    reason: str
    scope_change: str = ""
    amount_delta: Decimal = Decimal("0")
    duration_delta_days: int = 0
    item_adjustments: list[ItemQuantityAdjustment] = Field(default_factory=list)
    attachments: list[Attachment] = Field(default_factory=list)
    note: str = ""
    status: ChangeStatus = "draft"
    amount_before_ex_tax: Decimal = Decimal("0")
    amount_after_ex_tax: Decimal = Decimal("0")
    approval_history: list[StatusEvent] = Field(default_factory=list)
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime

    @field_serializer(
        "amount_delta", "amount_before_ex_tax", "amount_after_ex_tax", when_used="json"
    )
    def _ser(self, value: Decimal) -> str:
        return str(value)


# ---------------- 进场与退场 ----------------


class EntryInput(BaseModel):
    """人员进场创建输入：严格校验误传字段。"""

    model_config = ConfigDict(extra="forbid")

    party_id: str = Field(min_length=1)
    contract_id: str | None = None
    planned_date: date | None = None
    work_area: str = Field(default="", max_length=300)
    scope: str = Field(default="", max_length=2000)
    site_manager: str = Field(default="", max_length=100)
    note: str = Field(default="", max_length=1000)
    operator: str = Field(default="", max_length=100)
    idempotency_key: str | None = Field(default=None, max_length=100)


class EntryAcceptInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    actual_date: date | None = None
    operator: str = Field(default="", max_length=100)
    note: str = Field(default="", max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=100)

class EntryActionInput(BaseModel):
    """进场状态动作输入。"""

    model_config = ConfigDict(extra="forbid")

    action: Literal["submit", "approve", "confirm", "reject"]
    operator: str = Field(default="", max_length=100)
    note: str = Field(default="", max_length=1000)
    reason: str = Field(default="", max_length=1000)
    actual_date: date | None = None
    idempotency_key: str | None = Field(default=None, max_length=100)


class SubcontractEntry(BaseModel):
    id: str
    project_id: str
    party_id: str
    party_name: str = ""
    contract_id: str | None = None
    code: str
    planned_date: date | None = None
    actual_date: date | None = None
    work_area: str = ""
    scope: str = ""
    site_manager: str = ""
    note: str = ""
    status: EntryStatus = "draft"
    status_events: list[StatusEvent] = Field(default_factory=list)
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


class ExitInput(BaseModel):
    """人员退场创建输入：严格校验误传字段。"""

    model_config = ConfigDict(extra="forbid")

    party_id: str = Field(min_length=1)
    entry_id: str | None = None
    planned_date: date | None = None
    reason: str = Field(default="", max_length=1000)
    operator: str = Field(default="", max_length=100)
    idempotency_key: str | None = Field(default=None, max_length=100)


class SubcontractExit(BaseModel):
    id: str
    project_id: str
    party_id: str
    party_name: str = ""
    entry_id: str | None = None
    code: str
    planned_date: date | None = None
    actual_date: date | None = None
    reason: str = ""
    status: ExitStatus = "draft"
    status_events: list[StatusEvent] = Field(default_factory=list)
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


# ---------------- 工程量申报与计量 ----------------


class MeasurementInput(_MoneyModel):
    """工程量申报创建输入：严格校验误传字段。"""

    model_config = ConfigDict(extra="forbid")

    contract_id: str = Field(min_length=1)
    item_id: str = Field(min_length=1)
    # 可选显式 WBS 任务关联：不传时保持历史行为，不按名称、部位或日期推断归属。
    wbs_task_id: str | None = Field(default=None, min_length=1, max_length=64)
    period: str = Field(min_length=7, max_length=7)
    declared_date: date | None = None
    declared_quantity: Decimal = Field(gt=0)
    location: str = Field(default="", max_length=300)
    reporter: str = Field(default="", max_length=100)
    attachments: list[Attachment] = Field(default_factory=list)
    note: str = Field(default="", max_length=1000)
    over_contract_exception: bool = False
    exception_reason: str = Field(default="", max_length=1000)
    operator: str = Field(default="", max_length=100)
    idempotency_key: str | None = Field(default=None, max_length=100)

    @model_validator(mode="after")
    def _normalize(self) -> Self:
        if not re.match(r"^\d{4}-(0[1-9]|1[0-2])$", self.period):
            raise ValueError("申报期间格式应为 YYYY-MM")
        object.__setattr__(self, "declared_quantity", _qty(self.declared_quantity, "申报工程量"))
        return self


class MeasurementReviewInput(BaseModel):
    """工程量申报审核动作输入。"""

    model_config = ConfigDict(extra="forbid")

    action: Literal["review", "approve", "confirm", "return", "reject"]
    reviewed_quantity: Decimal | None = None
    operator: str = Field(default="", max_length=100)
    comment: str = Field(default="", max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=100)


class MeasurementCorrectionInput(_MoneyModel):
    """工程量更正输入：严格校验误传字段。"""

    model_config = ConfigDict(extra="forbid")

    correction_quantity: Decimal
    reason: str = Field(min_length=1, max_length=1000)
    operator: str = Field(default="", max_length=100)
    idempotency_key: str | None = Field(default=None, max_length=100)

    @model_validator(mode="after")
    def _normalize(self) -> Self:
        if self.correction_quantity == 0:
            raise ValueError("更正工程量不能为 0")
        object.__setattr__(
            self, "correction_quantity", _qty(self.correction_quantity, "更正工程量")
        )
        return self


class SubcontractMeasurement(BaseModel):
    id: str
    project_id: str
    contract_id: str
    item_id: str
    item_code: str = ""
    item_name: str = ""
    unit: str = ""
    unit_price: Decimal = Decimal("0")
    wbs_task_id: str | None = None
    code: str
    period: str
    declared_date: date
    reporter: str = ""
    location: str = ""
    declared_quantity: Decimal = Decimal("0")
    reviewed_quantity: Decimal = Decimal("0")
    confirmed_quantity: Decimal = Decimal("0")
    confirmed_amount: Decimal = Decimal("0")
    over_contract: bool = False
    over_contract_exception: bool = False
    exception_reason: str = ""
    attachments: list[Attachment] = Field(default_factory=list)
    note: str = ""
    review_comment: str = ""
    reviewer: str = ""
    reviewed_at: datetime | None = None
    status: MeasurementStatus = "submitted"
    correction_of: str | None = None
    status_events: list[StatusEvent] = Field(default_factory=list)
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime

    @field_serializer(
        "unit_price",
        "declared_quantity",
        "reviewed_quantity",
        "confirmed_quantity",
        "confirmed_amount",
        when_used="json",
    )
    def _ser(self, value: Decimal) -> str:
        return str(value)


# ---------------- 付款申请 ----------------


class PaymentInput(_MoneyModel):
    """付款申请创建输入：严格校验误传字段。"""

    model_config = ConfigDict(extra="forbid")

    contract_id: str = Field(min_length=1)
    term_name: str = Field(default="", max_length=100)
    amount: Decimal = Field(gt=0)
    apply_date: date | None = None
    applicant: str = Field(default="", max_length=100)
    measurement_ids: list[str] = Field(default_factory=list)
    retention_deduction: Decimal = Field(default=Decimal("0"), ge=0)
    bond_deduction: Decimal = Field(default=Decimal("0"), ge=0)
    advance_deduction: Decimal = Field(default=Decimal("0"), ge=0)
    other_deduction: Decimal = Field(default=Decimal("0"), ge=0)
    note: str = Field(default="", max_length=1000)
    over_limit_exception: bool = False
    exception_reason: str = Field(default="", max_length=1000)
    operator: str = Field(default="", max_length=100)
    idempotency_key: str | None = Field(default=None, max_length=100)

    @model_validator(mode="after")
    def _normalize(self) -> Self:
        for name in (
            "amount",
            "retention_deduction",
            "bond_deduction",
            "advance_deduction",
            "other_deduction",
        ):
            object.__setattr__(self, name, _money(getattr(self, name), name))
        return self


class PaymentReviewInput(BaseModel):
    """付款审批/确认支付动作输入。"""

    model_config = ConfigDict(extra="forbid")

    action: Literal["submit", "approve", "reject", "confirm_payment"]
    operator: str = Field(default="", max_length=100)
    comment: str = Field(default="", max_length=1000)
    reference: str = Field(default="", max_length=200)
    idempotency_key: str | None = Field(default=None, max_length=100)


class SubcontractPayment(BaseModel):
    id: str
    project_id: str
    contract_id: str
    code: str
    term_name: str = ""
    amount: Decimal = Decimal("0")
    apply_date: date
    applicant: str = ""
    measurement_ids: list[str] = Field(default_factory=list)
    retention_deduction: Decimal = Decimal("0")
    bond_deduction: Decimal = Decimal("0")
    advance_deduction: Decimal = Decimal("0")
    other_deduction: Decimal = Decimal("0")
    net_amount: Decimal = Decimal("0")
    over_limit_exception: bool = False
    exception_reason: str = ""
    note: str = ""
    status: PaymentStatus = "draft"
    review_comment: str = ""
    reviewer: str = ""
    reviewed_at: datetime | None = None
    paid_at: datetime | None = None
    payment_reference: str = ""
    status_events: list[StatusEvent] = Field(default_factory=list)
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime

    @field_serializer(
        "amount",
        "retention_deduction",
        "bond_deduction",
        "advance_deduction",
        "other_deduction",
        "net_amount",
        when_used="json",
    )
    def _ser(self, value: Decimal) -> str:
        return str(value)


# ---------------- 付款证据追溯（只读） ----------------


class PaymentEvidenceMeasurement(BaseModel):
    """付款申请关联的一条分包计量记录只读快照。

    只有 `confirmed` 状态的计量才是有效结算依据；其余状态保留真实状态，
    不得冒充已确认计量；更正记录保留 `correction_of` 关联，不重复累计。
    """

    measurement_id: str
    measurement_code: str
    contract_id: str
    item_id: str
    item_code: str = ""
    item_name: str = ""
    unit: str = ""
    wbs_task_id: str | None = None
    period: str = ""
    declared_date: date | None = None
    declared_quantity: Decimal = Decimal("0")
    reviewed_quantity: Decimal = Decimal("0")
    confirmed_quantity: Decimal = Decimal("0")
    confirmed_amount: Decimal = Decimal("0")
    status: str
    is_confirmed_basis: bool = False
    correction_of: str | None = None
    correction_of_code: str = ""
    is_correction: bool = False
    resolved: bool = True
    note: str = ""

    @field_serializer(
        "declared_quantity",
        "reviewed_quantity",
        "confirmed_quantity",
        "confirmed_amount",
        when_used="json",
    )
    def _ser(self, value: Decimal) -> str:
        return str(value)


class PaymentEvidence(BaseModel):
    """付款申请的证据追溯只读视图：付款 → 计量 → 合同 / 清单 / WBS / 期间。

    本视图不修改任何分包业务记录，不自动确认结算、不自动付款，
    也不以合同、金额或日期推测缺失的关联。
    """

    payment_id: str
    payment_code: str
    project_id: str
    contract_id: str
    contract_code: str = ""
    contract_name: str = ""
    party_name: str = ""
    term_name: str = ""
    amount: Decimal = Decimal("0")
    net_amount: Decimal = Decimal("0")
    status: str
    apply_date: date
    measurement_count: int = 0
    confirmed_basis_count: int = 0
    unresolved_count: int = 0
    correction_count: int = 0
    has_confirmed_basis: bool = False
    source_linked: bool = False
    measurements: list[PaymentEvidenceMeasurement] = Field(default_factory=list)
    traceability: str = ""

    @field_serializer("amount", "net_amount", when_used="json")
    def _ser(self, value: Decimal) -> str:
        return str(value)


# ---------------- 履约关联 / 进度 / 问题 ----------------


class RelationInput(BaseModel):
    """履约范围关联创建输入：严格校验误传字段。"""

    model_config = ConfigDict(extra="forbid")

    contract_id: str = Field(min_length=1)
    wbs_task_id: str | None = None
    schedule_plan_id: str | None = None
    schedule_task_id: str | None = None
    description: str = Field(default="", max_length=2000)
    planned_percent: float = Field(default=0, ge=0, le=100)
    actual_percent: float = Field(default=0, ge=0, le=100)
    site_log_id: str | None = Field(default=None, max_length=64)
    operator: str = Field(default="", max_length=100)
    idempotency_key: str | None = Field(default=None, max_length=100)


class RelationPatch(BaseModel):
    """履约范围关联局部更新；显式传 null 表示解除施工日志关联。"""

    model_config = ConfigDict(extra="forbid")

    description: str | None = Field(default=None, max_length=2000)
    planned_percent: float | None = Field(default=None, ge=0, le=100)
    actual_percent: float | None = Field(default=None, ge=0, le=100)
    site_log_id: str | None = Field(default=None, max_length=64)


class SubcontractRelation(BaseModel):
    """分包工作范围与 WBS/计划任务的对应关系；进度为本模块内部登记，非正式计划实际进度。"""

    id: str
    project_id: str
    contract_id: str
    code: str
    wbs_task_id: str | None = None
    wbs_task_code: str = ""
    wbs_task_name: str = ""
    schedule_plan_id: str | None = None
    schedule_task_id: str | None = None
    schedule_task_code: str = ""
    schedule_task_name: str = ""
    schedule_planned_percent: float = 0.0
    schedule_actual_percent: float = 0.0
    description: str = ""
    planned_percent: float = 0.0
    actual_percent: float = 0.0
    site_log_id: str | None = None
    site_log_no: str | None = None
    site_log_date: date | None = None
    site_log_location: str | None = None
    note: str = ""
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


class SubcontractPerformanceRecord(BaseModel):
    """施工日志 -> 分包履约记录只读摘要；仅按显式 site_log_id 精确关联，不推断。"""

    record_id: str
    code: str
    contract_id: str
    contract_code: str = ""
    party_id: str = ""
    party_name: str = ""
    record_date: date
    description: str = ""
    status: str = ""
    wbs_task_name: str = ""
    schedule_task_name: str = ""
    created_at: datetime


class IssueLinkInput(BaseModel):
    """质量问题/安全问题关联创建输入。"""

    model_config = ConfigDict(extra="forbid")

    contract_id: str = Field(min_length=1)
    issue_kind: IssueKind
    issue_id: str = Field(min_length=1)
    description: str = Field(default="", max_length=2000)
    operator: str = Field(default="", max_length=100)
    idempotency_key: str | None = Field(default=None, max_length=100)


class SubcontractIssueLink(BaseModel):
    """质量问题/安全问题只读关联；上游状态仅展示，不代表分包处理已闭环。"""

    id: str
    project_id: str
    contract_id: str
    code: str
    issue_kind: IssueKind
    issue_id: str
    issue_code: str = ""
    issue_title: str = ""
    issue_severity: str = ""
    issue_status: str = ""
    issue_location: str = ""
    description: str = ""
    note: str = ""
    idempotency_key: str | None = None
    created_at: datetime


class LaborLinkInput(BaseModel):
    """劳务班组/人员关联创建输入。"""

    model_config = ConfigDict(extra="forbid")

    contract_id: str = Field(min_length=1)
    labor_team_id: str | None = None
    labor_person_id: str | None = None
    description: str = Field(default="", max_length=2000)
    operator: str = Field(default="", max_length=100)
    idempotency_key: str | None = Field(default=None, max_length=100)

    @model_validator(mode="after")
    def _one(self) -> Self:
        if not self.labor_team_id and not self.labor_person_id:
            raise ValueError("必须指定劳务班组或劳务人员")
        return self


class SubcontractLaborLink(BaseModel):
    """劳务班组/人员只读引用，不修改劳务模块数据。"""

    id: str
    project_id: str
    contract_id: str
    code: str
    labor_team_id: str | None = None
    labor_team_name: str = ""
    labor_person_id: str | None = None
    labor_person_name: str = ""
    description: str = ""
    note: str = ""
    idempotency_key: str | None = None
    created_at: datetime


# ---------------- 履约评价 ----------------


class EvaluationInput(BaseModel):
    """履约评价创建输入：严格校验误传字段。"""

    model_config = ConfigDict(extra="forbid")

    contract_id: str = Field(min_length=1)
    period: str = Field(default="", max_length=20)
    quality_score: int = Field(default=80, ge=0, le=100)
    safety_score: int = Field(default=80, ge=0, le=100)
    schedule_score: int = Field(default=80, ge=0, le=100)
    management_score: int = Field(default=80, ge=0, le=100)
    comment: str = Field(default="", max_length=2000)
    evaluator: str = Field(default="", max_length=100)
    operator: str = Field(default="", max_length=100)
    idempotency_key: str | None = Field(default=None, max_length=100)


class EvaluationActionInput(BaseModel):
    """履约评价状态动作输入。"""

    model_config = ConfigDict(extra="forbid")

    action: Literal["submit", "finalize"]
    operator: str = Field(default="", max_length=100)
    comment: str = Field(default="", max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=100)


class SubcontractEvaluation(BaseModel):
    id: str
    project_id: str
    contract_id: str
    party_id: str
    party_name: str = ""
    code: str
    period: str = ""
    quality_score: int = 80
    safety_score: int = 80
    schedule_score: int = 80
    management_score: int = 80
    overall_score: int = 80
    comment: str = ""
    evaluator: str = ""
    status: EvaluationStatus = "draft"
    status_events: list[StatusEvent] = Field(default_factory=list)
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


# ---------------- 预警 / 统计 / 总览 ----------------


class SubcontractWarning(BaseModel):
    id: str
    type: str
    level: Literal["info", "warning", "critical"] = "warning"
    message: str
    party_id: str | None = None
    party_code: str = ""
    contract_id: str | None = None
    contract_code: str = ""
    source_type: str = ""
    source_id: str = ""
    source_code: str = ""
    detail: str = ""


class SubcontractOverview(BaseModel):
    party_count: int = 0
    active_party_count: int = 0
    contract_count: int = 0
    active_contract_count: int = 0
    item_count: int = 0
    measurement_count: int = 0
    evaluation_count: int = 0
    on_site_party_count: int = 0
    entry_count: int = 0
    exited_party_count: int = 0
    pending_measurement_count: int = 0
    pending_payment_count: int = 0
    warning_count: int = 0
    certificate_expiring_count: int = 0
    quality_issue_count: int = 0
    safety_issue_count: int = 0
    contract_original_amount: Decimal = Decimal("0")
    approved_change_amount: Decimal = Decimal("0")
    effective_amount: Decimal = Decimal("0")
    confirmed_measurement_amount: Decimal = Decimal("0")
    approved_payment_amount: Decimal = Decimal("0")
    paid_amount: Decimal = Decimal("0")
    unpaid_amount: Decimal = Decimal("0")
    payable_amount: Decimal = Decimal("0")
    confirmed_quantity_total: Decimal = Decimal("0")

    @field_serializer(
        "contract_original_amount",
        "approved_change_amount",
        "effective_amount",
        "confirmed_measurement_amount",
        "approved_payment_amount",
        "paid_amount",
        "unpaid_amount",
        "payable_amount",
        when_used="json",
    )
    def _ser(self, value: Decimal) -> str:
        return str(_round_money(value))

    @field_serializer("confirmed_quantity_total", when_used="json")
    def _ser_qty(self, value: Decimal) -> str:
        return str(_round_qty(value))


class ContractPerformance(BaseModel):
    contract_id: str
    contract_code: str
    party_name: str = ""
    effective_amount: Decimal = Decimal("0")
    confirmed_measurement_amount: Decimal = Decimal("0")
    approved_payment_amount: Decimal = Decimal("0")
    paid_amount: Decimal = Decimal("0")
    quantity_completion_ratio: Decimal = Decimal("0")
    amount_execution_ratio: Decimal = Decimal("0")
    performance_ratio: Decimal = Decimal("0")
    quality_issue_count: int = 0
    safety_issue_count: int = 0
    latest_evaluation_score: int | None = None
    warning_count: int = 0

    @field_serializer(
        "effective_amount",
        "confirmed_measurement_amount",
        "approved_payment_amount",
        "paid_amount",
        "quantity_completion_ratio",
        "amount_execution_ratio",
        "performance_ratio",
        when_used="json",
    )
    def _ser(self, value: Decimal) -> str:
        return str(_round_money(value))


class PartyPerformance(BaseModel):
    party_id: str
    party_code: str
    party_name: str
    contract_count: int = 0
    effective_amount: Decimal = Decimal("0")
    confirmed_measurement_amount: Decimal = Decimal("0")
    paid_amount: Decimal = Decimal("0")
    average_evaluation_score: Decimal = Decimal("0")
    evaluation_count: int = 0
    warning_count: int = 0
    current_status: str = ""

    @field_serializer(
        "effective_amount",
        "confirmed_measurement_amount",
        "paid_amount",
        "average_evaluation_score",
        when_used="json",
    )
    def _ser(self, value: Decimal) -> str:
        return str(_round_money(value))


class SubcontractStatistics(BaseModel):
    month: str | None = None
    contract_summary: dict[str, str] = Field(default_factory=dict)
    measurement_summary: dict[str, str] = Field(default_factory=dict)
    payment_summary: dict[str, str] = Field(default_factory=dict)
    contract_performance: list[ContractPerformance] = Field(default_factory=list)
    party_performance: list[PartyPerformance] = Field(default_factory=list)
    evaluation_summary: dict[str, str] = Field(default_factory=dict)

    @field_serializer("evaluation_summary", when_used="json")
    def _ser(self, value: dict[str, str]) -> dict[str, str]:
        return {key: str(_round_money(Decimal(value[key]))) if value[key] else "" for key in value}

    @field_serializer(
        "contract_summary", "measurement_summary", "payment_summary", when_used="json"
    )
    def _ser_summary(self, value: dict[str, str]) -> dict[str, str]:
        return {key: str(_round_money(Decimal(v))) if v else "" for key, v in value.items()}


class PartyArchive(BaseModel):
    party: SubcontractParty
    contracts: list[SubcontractContract] = Field(default_factory=list)
    certificates: list[SubcontractCertificate] = Field(default_factory=list)
    entries: list[SubcontractEntry] = Field(default_factory=list)
    exits: list[SubcontractExit] = Field(default_factory=list)
    evaluations: list[SubcontractEvaluation] = Field(default_factory=list)
    warnings: list[SubcontractWarning] = Field(default_factory=list)
    timeline: list[StatusEvent] = Field(default_factory=list)
    performance: PartyPerformance | None = None


# ---------------- 只读跨模块关联 ----------------


class WbsLookup(Protocol):
    def __call__(self, project_id: str, task_id: str) -> Any: ...


class SchedulePlanLookup(Protocol):
    def __call__(self, project_id: str, plan_id: str) -> Any: ...


class ScheduleTaskLookup(Protocol):
    def __call__(self, project_id: str, plan_id: str, task_id: str) -> Any: ...


class QualityIssueLookup(Protocol):
    def __call__(self, project_id: str, issue_id: str) -> Any: ...


class SafetyIssueLookup(Protocol):
    def __call__(self, project_id: str, issue_id: str) -> Any: ...


class LaborTeamLookup(Protocol):
    def __call__(self, project_id: str, team_id: str) -> Any: ...


class LaborPersonLookup(Protocol):
    def __call__(self, project_id: str, person_id: str) -> Any: ...


class SiteLogLookup(Protocol):
    def __call__(self, project_id: str, log_id: str) -> Any: ...


class SiteLogPerformanceLookup(Protocol):
    def __call__(
        self, project_id: str, site_log_id: str
    ) -> list[SubcontractPerformanceRecord]: ...


# ---------------- Repository 协议 ----------------


class SubcontractRepository(Protocol):
    def list_parties(
        self, project_id: str, *, status: str | None = None, keyword: str | None = None
    ) -> list[SubcontractParty]: ...
    def create_party(self, project_id: str, data: PartyInput) -> SubcontractParty: ...
    def get_party(self, project_id: str, party_id: str) -> SubcontractParty: ...
    def update_party(
        self, project_id: str, party_id: str, data: PartyPatch
    ) -> SubcontractParty: ...
    def disable_party(
        self, project_id: str, party_id: str, data: OperationInput
    ) -> SubcontractParty: ...

    def list_certificates(
        self,
        project_id: str,
        *,
        party_id: str | None = None,
        verify_status: str | None = None,
        keyword: str | None = None,
    ) -> list[SubcontractCertificate]: ...
    def create_certificate(
        self, project_id: str, data: CertificateInput
    ) -> SubcontractCertificate: ...
    def update_certificate(
        self, project_id: str, certificate_id: str, data: CertificatePatch
    ) -> SubcontractCertificate: ...
    def verify_certificate(
        self, project_id: str, certificate_id: str, data: CertificateVerifyInput
    ) -> SubcontractCertificate: ...

    def list_contracts(
        self,
        project_id: str,
        *,
        status: str | None = None,
        party_id: str | None = None,
        keyword: str | None = None,
    ) -> list[SubcontractContract]: ...
    def create_contract(self, project_id: str, data: ContractInput) -> SubcontractContract: ...
    def get_contract(self, project_id: str, contract_id: str) -> SubcontractContract: ...
    def update_contract(
        self, project_id: str, contract_id: str, data: ContractPatch
    ) -> SubcontractContract: ...
    def activate_contract(
        self, project_id: str, contract_id: str, data: OperationInput
    ) -> SubcontractContract: ...
    def archive_contract(
        self, project_id: str, contract_id: str, data: OperationInput
    ) -> SubcontractContract: ...
    def contract_totals(self, project_id: str, contract_id: str) -> ContractTotals: ...

    def list_items(
        self, project_id: str, contract_id: str, *, keyword: str | None = None
    ) -> list[SubcontractItem]: ...
    def create_item(
        self, project_id: str, contract_id: str, data: ItemInput
    ) -> SubcontractItem: ...
    def update_item(
        self, project_id: str, contract_id: str, item_id: str, data: ItemPatch
    ) -> SubcontractItem: ...
    def delete_item(self, project_id: str, contract_id: str, item_id: str) -> SubcontractItem: ...

    def list_changes(
        self, project_id: str, *, contract_id: str | None = None, status: str | None = None
    ) -> list[SubcontractChange]: ...
    def create_change(
        self, project_id: str, contract_id: str, data: ChangeInput
    ) -> SubcontractChange: ...
    def review_change(
        self, project_id: str, change_id: str, data: ChangeReviewInput
    ) -> SubcontractChange: ...

    def list_entries(
        self, project_id: str, *, status: str | None = None, party_id: str | None = None
    ) -> list[SubcontractEntry]: ...
    def create_entry(self, project_id: str, data: EntryInput) -> SubcontractEntry: ...
    def advance_entry(
        self, project_id: str, entry_id: str, data: EntryActionInput
    ) -> SubcontractEntry: ...
    def list_exits(
        self, project_id: str, *, status: str | None = None, party_id: str | None = None
    ) -> list[SubcontractExit]: ...
    def create_exit(self, project_id: str, data: ExitInput) -> SubcontractExit: ...
    def advance_exit(
        self, project_id: str, exit_id: str, data: EntryActionInput
    ) -> SubcontractExit: ...

    def list_measurements(
        self,
        project_id: str,
        *,
        contract_id: str | None = None,
        item_id: str | None = None,
        status: str | None = None,
        period: str | None = None,
    ) -> list[SubcontractMeasurement]: ...
    def create_measurement(
        self, project_id: str, data: MeasurementInput
    ) -> SubcontractMeasurement: ...
    def review_measurement(
        self, project_id: str, measurement_id: str, data: MeasurementReviewInput
    ) -> SubcontractMeasurement: ...
    def correct_measurement(
        self, project_id: str, measurement_id: str, data: MeasurementCorrectionInput
    ) -> SubcontractMeasurement: ...

    def list_payments(
        self, project_id: str, *, contract_id: str | None = None, status: str | None = None
    ) -> list[SubcontractPayment]: ...
    def payment_source_snapshot(
        self, project_id: str, payment_id: str
    ) -> PaymentSourceSnapshot: ...
    def create_payment(self, project_id: str, data: PaymentInput) -> SubcontractPayment: ...
    def review_payment(
        self, project_id: str, payment_id: str, data: PaymentReviewInput
    ) -> SubcontractPayment: ...
    def payment_evidence(self, project_id: str, payment_id: str) -> PaymentEvidence: ...

    def list_relations(
        self, project_id: str, *, contract_id: str | None = None
    ) -> list[SubcontractRelation]: ...
    def create_relation(self, project_id: str, data: RelationInput) -> SubcontractRelation: ...
    def update_relation(
        self, project_id: str, relation_id: str, data: RelationPatch
    ) -> SubcontractRelation: ...
    def relation(self, project_id: str, relation_id: str) -> SubcontractRelation: ...
    def list_issue_links(
        self, project_id: str, *, contract_id: str | None = None, issue_kind: str | None = None
    ) -> list[SubcontractIssueLink]: ...
    def create_issue_link(self, project_id: str, data: IssueLinkInput) -> SubcontractIssueLink: ...
    def list_labor_links(
        self, project_id: str, *, contract_id: str | None = None
    ) -> list[SubcontractLaborLink]: ...
    def create_labor_link(self, project_id: str, data: LaborLinkInput) -> SubcontractLaborLink: ...

    def list_evaluations(
        self, project_id: str, *, contract_id: str | None = None, party_id: str | None = None
    ) -> list[SubcontractEvaluation]: ...
    def create_evaluation(
        self, project_id: str, data: EvaluationInput
    ) -> SubcontractEvaluation: ...
    def advance_evaluation(
        self, project_id: str, evaluation_id: str, data: EvaluationActionInput
    ) -> SubcontractEvaluation: ...

    def warnings(self, project_id: str) -> list[SubcontractWarning]: ...
    def statistics(self, project_id: str) -> SubcontractStatistics: ...
    def overview(self, project_id: str) -> SubcontractOverview: ...
    def archive(self, project_id: str, party_id: str) -> PartyArchive: ...
    def events(self, project_id: str, *, contract_id: str | None = None) -> list[StatusEvent]: ...


# ---------------- 进程内存实现 ----------------


class ProjectSubcontractData:
    """单个项目的分包数据集合，天然实现项目级隔离。"""

    def __init__(self) -> None:
        self.parties: dict[str, SubcontractParty] = {}
        self.certificates: dict[str, SubcontractCertificate] = {}
        self.contracts: dict[str, SubcontractContract] = {}
        self.items: dict[str, SubcontractItem] = {}
        self.changes: dict[str, SubcontractChange] = {}
        self.entries: dict[str, SubcontractEntry] = {}
        self.exits: dict[str, SubcontractExit] = {}
        self.measurements: dict[str, SubcontractMeasurement] = {}
        self.payments: dict[str, SubcontractPayment] = {}
        self.relations: dict[str, SubcontractRelation] = {}
        self.issue_links: dict[str, SubcontractIssueLink] = {}
        self.labor_links: dict[str, SubcontractLaborLink] = {}
        self.evaluations: dict[str, SubcontractEvaluation] = {}
        self.events: list[StatusEvent] = []
        self.sequences: dict[str, int] = {}
        self.idempotency: dict[str, tuple[str, Any]] = {}


class PaymentSourceSnapshot(BaseModel):
    """付款及其合同、分包单位的一致性只读快照（P1-INTEGRATION-041 FIX-02）。

    三个对象在同一把分包仓储 ``RLock`` 内一次性读取并深拷贝，因此必然来自同一时点，
    不会出现“付款读完后合同被改、再读到新合同”的混合快照。合同或分包单位不存在时
    对应字段为 ``None``，由调用方决定拒绝或标记来源变更。
    """

    payment: SubcontractPayment
    contract: SubcontractContract | None = None
    party: SubcontractParty | None = None


class InMemorySubcontractRepository:
    """分包模块内存实现。

    - 单把 RLock 覆盖校验 + 写入 + 返回，写操作之间不会交错；
    - 所有读取返回 model_copy(deep=True)，外部修改不会影响内部状态；
    - 幂等键按“操作域 + 项目”隔离，重复提交返回首次结果，不产生新记录。
    """

    def __init__(
        self,
        *,
        clock: Callable[[], datetime] = _now,
        wbs_task_lookup: WbsLookup | None = None,
        schedule_plan_lookup: SchedulePlanLookup | None = None,
        schedule_task_lookup: ScheduleTaskLookup | None = None,
        quality_issue_lookup: QualityIssueLookup | None = None,
        safety_issue_lookup: SafetyIssueLookup | None = None,
        labor_team_lookup: LaborTeamLookup | None = None,
        labor_person_lookup: LaborPersonLookup | None = None,
        site_log_lookup: SiteLogLookup | None = None,
    ) -> None:
        self._clock = clock
        self._projects: dict[str, ProjectSubcontractData] = {}
        self._lock = RLock()
        self._wbs = wbs_task_lookup
        self._schedule_plan = schedule_plan_lookup
        self._schedule_task = schedule_task_lookup
        self._quality = quality_issue_lookup
        self._safety = safety_issue_lookup
        self._labor_team = labor_team_lookup
        self._labor_person = labor_person_lookup
        self._site_log = site_log_lookup

    # ---- 内部基础工具 ----

    def _now(self) -> datetime:
        return self._clock()

    def _today(self) -> date:
        return self._clock().date()

    def _pd(self, project_id: str) -> ProjectSubcontractData:
        data = self._projects.get(project_id)
        if data is None:
            data = ProjectSubcontractData()
            self._projects[project_id] = data
        return data

    def _next_code(self, pd: ProjectSubcontractData, kind: str) -> str:
        seq = pd.sequences.get(kind, 0) + 1
        pd.sequences[kind] = seq
        return f"{CODE_PREFIXES[kind]}-{seq:04d}"

    @staticmethod
    def _check_idem(
        pd: ProjectSubcontractData, scope: str, key: str | None
    ) -> tuple[str, Any] | None:
        if not key:
            return None
        return pd.idempotency.get(f"{scope}:{key}")

    @staticmethod
    def _remember(pd: ProjectSubcontractData, scope: str, key: str | None, value: Any) -> None:
        if key:
            pd.idempotency[f"{scope}:{key}"] = (scope, value.model_copy(deep=True))

    @staticmethod
    def _copy[T: BaseModel](model: T) -> T:
        return model.model_copy(deep=True)

    @staticmethod
    def _event(
        action: str,
        to_status: str,
        *,
        from_status: str | None = None,
        operator: str = "",
        note: str = "",
        at: datetime,
    ) -> StatusEvent:
        return StatusEvent(
            action=action,
            from_status=from_status,
            to_status=to_status,
            operator=operator,
            note=note,
            created_at=at,
        )

    def _append_event(self, pd: ProjectSubcontractData, event: StatusEvent) -> None:
        pd.events.append(event)

    def _require_transition(
        self, entity: str, current: str, target: str, transitions: dict[str, tuple[str, ...]]
    ) -> None:
        if target not in transitions.get(current, ()):
            raise BusinessRuleError(f"{entity}状态不允许从 {current} 流转到 {target}")

    def _party_or_404(self, pd: ProjectSubcontractData, party_id: str) -> SubcontractParty:
        record = pd.parties.get(party_id)
        if record is None:
            raise NotFoundError("分包单位不存在")
        return record

    def _contract_or_404(self, pd: ProjectSubcontractData, contract_id: str) -> SubcontractContract:
        record = pd.contracts.get(contract_id)
        if record is None:
            raise NotFoundError("分包合同不存在")
        return record

    def _item_or_404(
        self, pd: ProjectSubcontractData, item_id: str, contract_id: str | None = None
    ) -> SubcontractItem:
        record = pd.items.get(item_id)
        if record is None or (contract_id is not None and record.contract_id != contract_id):
            raise NotFoundError("合同清单项不存在")
        return record

    # ---- 分包单位 ----

    def list_parties(
        self, project_id: str, *, status: str | None = None, keyword: str | None = None
    ) -> list[SubcontractParty]:
        with self._lock:
            items = list(self._pd(project_id).parties.values())
        if status:
            items = [item for item in items if item.status == status]
        if keyword:
            items = [
                item
                for item in items
                if _contains(item.name, keyword)
                or _contains(item.code, keyword)
                or _contains(item.credit_code, keyword)
                or _contains(item.contact, keyword)
            ]
        return [self._copy(item) for item in sorted(items, key=lambda x: x.code)]

    def create_party(self, project_id: str, data: PartyInput) -> SubcontractParty:
        credit_code = data.credit_code.strip().upper()
        if credit_code and not _USCC_PATTERN.match(credit_code):
            raise BusinessRuleError("统一社会信用代码格式不正确")
        with self._lock:
            pd = self._pd(project_id)
            cached = self._check_idem(pd, "party:create", data.idempotency_key)
            if cached is not None:
                return self._copy(cached[1])
            if credit_code and any(
                p.credit_code.upper() == credit_code for p in pd.parties.values()
            ):
                raise ConflictError("该项目已登记相同统一社会信用代码的分包单位")
            now = self._now()
            record = SubcontractParty(
                id=f"spu_{uuid4().hex}",
                project_id=project_id,
                code=self._next_code(pd, "party"),
                name=data.name.strip(),
                credit_code=credit_code,
                legal_representative=data.legal_representative,
                party_type=data.party_type,
                contact=data.contact,
                phone=data.phone,
                address=data.address,
                note=data.note,
                idempotency_key=data.idempotency_key,
                status_events=[self._event("create", "active", note="登记分包单位", at=now)],
                created_at=now,
                updated_at=now,
            )
            pd.parties[record.id] = record
            self._remember(pd, "party:create", data.idempotency_key, record)
            return self._copy(record)

    def get_party(self, project_id: str, party_id: str) -> SubcontractParty:
        with self._lock:
            return self._copy(self._party_or_404(self._pd(project_id), party_id))

    def update_party(self, project_id: str, party_id: str, data: PartyPatch) -> SubcontractParty:
        credit_code = data.credit_code.strip().upper() if data.credit_code is not None else None
        if credit_code and not _USCC_PATTERN.match(credit_code):
            raise BusinessRuleError("统一社会信用代码格式不正确")
        with self._lock:
            pd = self._pd(project_id)
            record = self._party_or_404(pd, party_id)
            if credit_code and any(
                p.id != party_id and p.credit_code.upper() == credit_code
                for p in pd.parties.values()
            ):
                raise ConflictError("该项目已登记相同统一社会信用代码的分包单位")
            patch = data.model_dump(exclude_unset=True)
            for key, value in patch.items():
                setattr(record, key, credit_code if key == "credit_code" else value)
            record.updated_at = self._now()
            return self._copy(record)

    def disable_party(
        self, project_id: str, party_id: str, data: OperationInput
    ) -> SubcontractParty:
        with self._lock:
            pd = self._pd(project_id)
            record = self._party_or_404(pd, party_id)
            cached = self._check_idem(pd, f"party:disable:{party_id}", data.idempotency_key)
            if cached is not None:
                return self._copy(cached[1])
            self._require_transition("分包单位", record.status, "inactive", _PARTY_TRANSITIONS)
            if any(c.party_id == party_id and c.status == "active" for c in pd.contracts.values()):
                raise BusinessRuleError("该分包单位仍有生效合同，需先归档合同后再停用")
            now = self._now()
            record.status = "inactive"
            record.updated_at = now
            event = self._event(
                "disable",
                "inactive",
                from_status="active",
                operator=data.operator,
                note=data.reason or data.note,
                at=now,
            )
            record.status_events.append(event)
            self._append_event(pd, event)
            self._remember(pd, f"party:disable:{party_id}", data.idempotency_key, record)
            return self._copy(record)

    # ---- 资质证照 ----

    def list_certificates(
        self,
        project_id: str,
        *,
        party_id: str | None = None,
        verify_status: str | None = None,
        keyword: str | None = None,
    ) -> list[SubcontractCertificate]:
        with self._lock:
            items = list(self._pd(project_id).certificates.values())
        if party_id:
            items = [item for item in items if item.party_id == party_id]
        if verify_status:
            items = [item for item in items if item.verify_status == verify_status]
        if keyword:
            items = [
                item
                for item in items
                if _contains(item.name, keyword)
                or _contains(item.certificate_no, keyword)
                or _contains(item.party_name, keyword)
            ]
        return [self._copy(item) for item in sorted(items, key=lambda x: x.code)]

    def create_certificate(self, project_id: str, data: CertificateInput) -> SubcontractCertificate:
        with self._lock:
            pd = self._pd(project_id)
            cached = self._check_idem(pd, "certificate:create", data.idempotency_key)
            if cached is not None:
                return self._copy(cached[1])
            party = self._party_or_404(pd, data.party_id)
            if party.status == "inactive":
                raise BusinessRuleError("分包单位已停用，不能新增资质证照")
            duplicate = any(
                c.party_id == data.party_id and c.certificate_no == data.certificate_no
                for c in pd.certificates.values()
            )
            if duplicate:
                raise ConflictError("该分包单位已登记相同编号的证书")
            now = self._now()
            record = SubcontractCertificate(
                id=f"sce_{uuid4().hex}",
                project_id=project_id,
                party_id=party.id,
                party_name=party.name,
                code=self._next_code(pd, "certificate"),
                name=data.name,
                certificate_no=data.certificate_no,
                level=data.level,
                valid_from=data.valid_from,
                valid_to=data.valid_to,
                attachments=list(data.attachments),
                note=data.note,
                verify_events=[
                    self._event("create", "unverified", note="内部登记资质证照", at=now)
                ],
                idempotency_key=data.idempotency_key,
                created_at=now,
                updated_at=now,
            )
            pd.certificates[record.id] = record
            self._remember(pd, "certificate:create", data.idempotency_key, record)
            return self._copy(record)

    def update_certificate(
        self, project_id: str, certificate_id: str, data: CertificatePatch
    ) -> SubcontractCertificate:
        with self._lock:
            pd = self._pd(project_id)
            record = pd.certificates.get(certificate_id)
            if record is None:
                raise NotFoundError("资质证照不存在")
            patch = data.model_dump(exclude_unset=True)
            start = patch.get("valid_from", record.valid_from)
            end = patch.get("valid_to", record.valid_to)
            if start and end and end < start:
                raise BusinessRuleError("证书有效期结束日期不能早于开始日期")
            if "certificate_no" in patch and any(
                c.id != certificate_id
                and c.party_id == record.party_id
                and c.certificate_no == patch["certificate_no"]
                for c in pd.certificates.values()
            ):
                raise ConflictError("该分包单位已登记相同编号的证书")
            for key, value in patch.items():
                setattr(record, key, list(value) if key == "attachments" and value else value)
            record.updated_at = self._now()
            return self._copy(record)

    def verify_certificate(
        self, project_id: str, certificate_id: str, data: CertificateVerifyInput
    ) -> SubcontractCertificate:
        with self._lock:
            pd = self._pd(project_id)
            record = pd.certificates.get(certificate_id)
            if record is None:
                raise NotFoundError("资质证照不存在")
            cached = self._check_idem(
                pd, f"certificate:verify:{certificate_id}", data.idempotency_key
            )
            if cached is not None:
                return self._copy(cached[1])
            now = self._now()
            record.verify_status = data.verify_status
            record.updated_at = now
            event = self._event(
                "verify",
                data.verify_status,
                from_status=None,
                operator=data.operator,
                note=data.note or "系统内部核验登记，非政府官方核验结果",
                at=now,
            )
            record.verify_events.append(event)
            self._append_event(pd, event)
            self._remember(pd, f"certificate:verify:{certificate_id}", data.idempotency_key, record)
            return self._copy(record)

    # ---- 分包合同 ----

    @staticmethod
    def _tax_split(amount_ex_tax: Decimal, tax_rate: Decimal) -> tuple[Decimal, Decimal]:
        """税额 = 不含税额 × 税率；含税额 = 不含税额 + 税额，统一 ROUND_HALF_UP。"""
        tax = _round_money(amount_ex_tax * tax_rate)
        return tax, _round_money(amount_ex_tax + tax)

    def _recalc_items_for(self, pd: ProjectSubcontractData, contract_id: str) -> None:
        """按“已确认计量”重算清单累计量、累计额、剩余量与有效合同量。"""
        for item in pd.items.values():
            if item.contract_id != contract_id:
                continue
            confirmed = sum(
                (
                    m.confirmed_quantity
                    for m in pd.measurements.values()
                    if m.item_id == item.id and m.status == "confirmed"
                ),
                Decimal("0"),
            )
            adjustment = sum(
                (
                    adj.quantity_delta
                    for change in pd.changes.values()
                    if change.contract_id == contract_id and change.status == "approved"
                    for adj in change.item_adjustments
                    if adj.item_id == item.id
                ),
                Decimal("0"),
            )
            item.confirmed_quantity = _round_qty(confirmed)
            item.confirmed_amount = _round_money(item.confirmed_quantity * item.unit_price)
            item.approved_quantity_adjustment = _round_qty(adjustment)
            item.effective_quantity = _round_qty(item.quantity + adjustment)
            item.remaining_quantity = _round_qty(item.effective_quantity - confirmed)
            item.over_contract = confirmed > item.effective_quantity

    def list_contracts(
        self,
        project_id: str,
        *,
        status: str | None = None,
        party_id: str | None = None,
        keyword: str | None = None,
    ) -> list[SubcontractContract]:
        with self._lock:
            items = list(self._pd(project_id).contracts.values())
        if status:
            items = [item for item in items if item.status == status]
        if party_id:
            items = [item for item in items if item.party_id == party_id]
        if keyword:
            items = [
                item
                for item in items
                if _contains(item.name, keyword)
                or _contains(item.code, keyword)
                or _contains(item.party_name, keyword)
                or _contains(item.scope, keyword)
            ]
        return [self._copy(item) for item in sorted(items, key=lambda x: x.code)]

    def create_contract(self, project_id: str, data: ContractInput) -> SubcontractContract:
        with self._lock:
            pd = self._pd(project_id)
            cached = self._check_idem(pd, "contract:create", data.idempotency_key)
            if cached is not None:
                return self._copy(cached[1])
            party = self._party_or_404(pd, data.party_id)
            if party.status == "inactive":
                raise BusinessRuleError("分包单位已停用，不能签订新合同")
            if data.advance_amount > data.amount_ex_tax:
                raise BusinessRuleError("预付款不能超过不含税合同金额")
            tax, incl = self._tax_split(data.amount_ex_tax, data.tax_rate)
            now = self._now()
            record = SubcontractContract(
                id=f"sct_{uuid4().hex}",
                project_id=project_id,
                code=self._next_code(pd, "contract"),
                name=data.name.strip(),
                party_id=party.id,
                party_name=party.name,
                contract_type=data.contract_type,
                scope=data.scope,
                work_area=data.work_area,
                signed_date=data.signed_date,
                planned_start=data.planned_start,
                planned_end=data.planned_end,
                pricing_method=data.pricing_method,
                amount_ex_tax=data.amount_ex_tax,
                tax_rate=data.tax_rate,
                tax_amount=tax,
                amount_incl_tax=incl,
                quality_requirement=data.quality_requirement,
                safety_requirement=data.safety_requirement,
                duration_requirement=data.duration_requirement,
                breach_summary=data.breach_summary,
                retention_ratio=data.retention_ratio,
                performance_bond_amount=data.performance_bond_amount,
                advance_amount=data.advance_amount,
                deduction_rule=data.deduction_rule,
                payment_terms=[PaymentTerm(**t.model_dump()) for t in data.payment_terms],
                attachments=list(data.attachments),
                note=data.note,
                idempotency_key=data.idempotency_key,
                status_events=[
                    self._event(
                        "create",
                        "draft",
                        note="合同登记（原合同金额一经登记不可被变更覆盖）",
                        at=now,
                    )
                ],
                created_at=now,
                updated_at=now,
            )
            pd.contracts[record.id] = record
            self._remember(pd, "contract:create", data.idempotency_key, record)
            return self._copy(record)

    def get_contract(self, project_id: str, contract_id: str) -> SubcontractContract:
        with self._lock:
            return self._copy(self._contract_or_404(self._pd(project_id), contract_id))

    def update_contract(
        self, project_id: str, contract_id: str, data: ContractPatch
    ) -> SubcontractContract:
        with self._lock:
            pd = self._pd(project_id)
            record = self._contract_or_404(pd, contract_id)
            if record.status != "draft":
                raise BusinessRuleError(
                    f"分包合同状态为 {record.status}，仅草稿合同可以编辑"
                )
            patch = data.model_dump(exclude_unset=True)
            if "planned_start" in patch or "planned_end" in patch:
                start = patch.get("planned_start", record.planned_start)
                end = patch.get("planned_end", record.planned_end)
                if start and end and end < start:
                    raise BusinessRuleError("计划完工日期不能早于计划开工日期")
            if "payment_terms" in patch:
                record.payment_terms = [
                    PaymentTerm(**t.model_dump()) for t in (data.payment_terms or [])
                ]
                patch.pop("payment_terms")
            for key, value in patch.items():
                setattr(record, key, list(value) if key == "attachments" and value else value)
            record.updated_at = self._now()
            return self._copy(record)

    def activate_contract(
        self, project_id: str, contract_id: str, data: OperationInput
    ) -> SubcontractContract:
        with self._lock:
            pd = self._pd(project_id)
            record = self._contract_or_404(pd, contract_id)
            cached = self._check_idem(pd, f"contract:activate:{contract_id}", data.idempotency_key)
            if cached is not None:
                return self._copy(cached[1])
            self._require_transition("分包合同", record.status, "active", _CONTRACT_TRANSITIONS)
            now = self._now()
            previous = record.status
            record.status = "active"
            record.updated_at = now
            event = self._event(
                "activate",
                "active",
                from_status=previous,
                operator=data.operator,
                note=data.reason or data.note or "合同生效",
                at=now,
            )
            record.status_events.append(event)
            self._append_event(pd, event)
            self._remember(pd, f"contract:activate:{contract_id}", data.idempotency_key, record)
            return self._copy(record)

    def archive_contract(
        self, project_id: str, contract_id: str, data: OperationInput
    ) -> SubcontractContract:
        with self._lock:
            pd = self._pd(project_id)
            record = self._contract_or_404(pd, contract_id)
            cached = self._check_idem(pd, f"contract:archive:{contract_id}", data.idempotency_key)
            if cached is not None:
                return self._copy(cached[1])
            self._require_transition("分包合同", record.status, "archived", _CONTRACT_TRANSITIONS)
            now = self._now()
            previous = record.status
            record.status = "archived"
            record.archived_at = now
            record.updated_at = now
            event = self._event(
                "archive",
                "archived",
                from_status=previous,
                operator=data.operator,
                note=data.reason or data.note,
                at=now,
            )
            record.status_events.append(event)
            self._append_event(pd, event)
            self._remember(pd, f"contract:archive:{contract_id}", data.idempotency_key, record)
            return self._copy(record)

    def _contract_money(
        self, pd: ProjectSubcontractData, contract: SubcontractContract
    ) -> tuple[Decimal, Decimal, Decimal, Decimal, Decimal]:
        approved_change = sum(
            (
                change.amount_delta
                for change in pd.changes.values()
                if change.contract_id == contract.id and change.status == "approved"
            ),
            Decimal("0"),
        )
        approved_change = _round_money(approved_change)
        effective_ex = _round_money(contract.amount_ex_tax + approved_change)
        if effective_ex < 0:
            raise BusinessRuleError("变更后有效合同金额不能为负数")
        tax, incl = self._tax_split(effective_ex, contract.tax_rate)
        confirmed = sum(
            (
                item.confirmed_amount
                for item in pd.items.values()
                if item.contract_id == contract.id
            ),
            Decimal("0"),
        )
        return approved_change, effective_ex, tax, incl, _round_money(confirmed)

    def contract_totals(self, project_id: str, contract_id: str) -> ContractTotals:
        with self._lock:
            pd = self._pd(project_id)
            contract = self._contract_or_404(pd, contract_id)
            return self._build_totals(pd, contract)

    def _build_totals(
        self, pd: ProjectSubcontractData, contract: SubcontractContract
    ) -> ContractTotals:
        approved_change, effective_ex, tax, incl, confirmed = self._contract_money(pd, contract)
        approved_payments = sum(
            (
                p.amount
                for p in pd.payments.values()
                if p.contract_id == contract.id and p.status in ("approved", "paid")
            ),
            Decimal("0"),
        )
        paid = sum(
            (
                p.amount
                for p in pd.payments.values()
                if p.contract_id == contract.id and p.status == "paid"
            ),
            Decimal("0"),
        )
        retention = _round_money(effective_ex * contract.retention_ratio)
        remaining = _round_money(incl - _round_money(paid) - retention - contract.advance_amount)
        payment_ratio = (
            _round_money(_round_money(paid) / incl * Decimal("100")) if incl > 0 else Decimal("0")
        )
        amount_ratio = (
            _round_money(confirmed / effective_ex * Decimal("100"))
            if effective_ex > 0
            else Decimal("0")
        )
        return ContractTotals(
            amount_ex_tax=contract.amount_ex_tax,
            tax_amount=contract.tax_amount,
            amount_incl_tax=contract.amount_incl_tax,
            approved_change_amount=approved_change,
            effective_amount_ex_tax=effective_ex,
            effective_tax_amount=tax,
            effective_amount_incl_tax=incl,
            confirmed_measurement_amount=confirmed,
            approved_payment_amount=_round_money(approved_payments),
            paid_amount=_round_money(paid),
            unpaid_amount=_round_money(_round_money(approved_payments) - _round_money(paid)),
            remaining_payable=remaining if remaining > 0 else Decimal("0"),
            retention_amount=retention,
            advance_amount=contract.advance_amount,
            payment_usage_ratio=payment_ratio,
            amount_usage_ratio=amount_ratio,
        )

    # ---- 合同清单 ----

    def list_items(
        self, project_id: str, contract_id: str, *, keyword: str | None = None
    ) -> list[SubcontractItem]:
        with self._lock:
            pd = self._pd(project_id)
            self._contract_or_404(pd, contract_id)
            items = [i for i in pd.items.values() if i.contract_id == contract_id]
        if keyword:
            items = [
                item
                for item in items
                if _contains(item.name, keyword)
                or _contains(item.code, keyword)
                or _contains(item.location, keyword)
            ]
        return [self._copy(item) for item in sorted(items, key=lambda x: x.code)]

    def create_item(self, project_id: str, contract_id: str, data: ItemInput) -> SubcontractItem:
        with self._lock:
            pd = self._pd(project_id)
            cached = self._check_idem(pd, f"item:create:{contract_id}", data.idempotency_key)
            if cached is not None:
                return self._copy(cached[1])
            contract = self._contract_or_404(pd, contract_id)
            if contract.status == "archived":
                raise BusinessRuleError("合同已归档，不能再新增清单")
            if any(i.contract_id == contract_id and i.code == data.code for i in pd.items.values()):
                raise ConflictError("该合同下已存在相同清单编码")
            now = self._now()
            record = SubcontractItem(
                id=f"sci_{uuid4().hex}",
                project_id=project_id,
                contract_id=contract_id,
                code=data.code,
                name=data.name,
                unit=data.unit,
                quantity=data.quantity,
                unit_price=data.unit_price,
                amount=_round_money(data.quantity * data.unit_price),
                location=data.location,
                work_area=data.work_area,
                scope_description=data.scope_description,
                note=data.note,
                effective_quantity=data.quantity,
                remaining_quantity=data.quantity,
                idempotency_key=data.idempotency_key,
                created_at=now,
                updated_at=now,
            )
            pd.items[record.id] = record
            self._remember(pd, f"item:create:{contract_id}", data.idempotency_key, record)
            return self._copy(record)

    def update_item(
        self, project_id: str, contract_id: str, item_id: str, data: ItemPatch
    ) -> SubcontractItem:
        with self._lock:
            pd = self._pd(project_id)
            contract = self._contract_or_404(pd, contract_id)
            if contract.status == "archived":
                raise BusinessRuleError("合同已归档，不能再编辑清单")
            record = self._item_or_404(pd, item_id)
            patch = data.model_dump(exclude_unset=True)
            if "quantity" in patch and patch["quantity"] is not None:
                new_quantity = _qty(patch.pop("quantity"), "合同工程量")
                if new_quantity < record.confirmed_quantity:
                    raise BusinessRuleError("清单工程量不能小于已确认计量量，请走合同变更调整")
                record.quantity = new_quantity
            if "unit_price" in patch and patch["unit_price"] is not None:
                record.unit_price = _money(patch.pop("unit_price"), "综合单价")
            for key, value in patch.items():
                setattr(record, key, value)
            record.amount = _round_money(record.quantity * record.unit_price)
            record.effective_quantity = _round_qty(
                record.quantity + record.approved_quantity_adjustment
            )
            record.remaining_quantity = _round_qty(
                record.effective_quantity - record.confirmed_quantity
            )
            record.updated_at = self._now()
            return self._copy(record)

    def delete_item(self, project_id: str, contract_id: str, item_id: str) -> SubcontractItem:
        with self._lock:
            pd = self._pd(project_id)
            contract = self._contract_or_404(pd, contract_id)
            if contract.status == "archived":
                raise BusinessRuleError("合同已归档，不能再删除清单")
            record = self._item_or_404(pd, item_id)
            if record.confirmed_quantity > 0 or any(
                m.item_id == item_id and m.status not in ("voided", "rejected")
                for m in pd.measurements.values()
            ):
                raise BusinessRuleError("清单已存在计量记录，不能删除")
            if any(
                adj.item_id == item_id and change.status == "approved"
                for change in pd.changes.values()
                for adj in change.item_adjustments
            ):
                raise BusinessRuleError("清单已存在已批准变更，不能删除")
            del pd.items[item_id]
            return self._copy(record)

    # ---- 合同变更 ----

    def list_changes(
        self, project_id: str, *, contract_id: str | None = None, status: str | None = None
    ) -> list[SubcontractChange]:
        with self._lock:
            items = list(self._pd(project_id).changes.values())
        if contract_id:
            items = [i for i in items if i.contract_id == contract_id]
        if status:
            items = [i for i in items if i.status == status]
        return [self._copy(item) for item in sorted(items, key=lambda x: x.code)]

    def create_change(
        self, project_id: str, contract_id: str, data: ChangeInput
    ) -> SubcontractChange:
        with self._lock:
            pd = self._pd(project_id)
            cached = self._check_idem(pd, f"change:create:{contract_id}", data.idempotency_key)
            if cached is not None:
                return self._copy(cached[1])
            contract = self._contract_or_404(pd, contract_id)
            if contract.status == "archived":
                raise BusinessRuleError("合同已归档，不能再发起变更")
            for adj in data.item_adjustments:
                item = self._item_or_404(pd, adj.item_id)
                if item.contract_id != contract_id:
                    raise BusinessRuleError("变更调整的清单项不属于该合同")
            _approved, effective_ex, _tax, _incl, _confirmed = self._contract_money(pd, contract)
            after = _round_money(effective_ex + data.amount_delta)
            if after < 0:
                raise BusinessRuleError("变更后有效合同金额不能为负数")
            now = self._now()
            record = SubcontractChange(
                id=f"scg_{uuid4().hex}",
                project_id=project_id,
                contract_id=contract_id,
                code=self._next_code(pd, "change"),
                kind=data.kind,
                reason=data.reason,
                scope_change=data.scope_change,
                amount_delta=data.amount_delta,
                duration_delta_days=data.duration_delta_days,
                item_adjustments=[
                    ItemQuantityAdjustment(
                        item_id=adj.item_id,
                        quantity_delta=_qty(adj.quantity_delta, "工程量调整量"),
                    )
                    for adj in data.item_adjustments
                ],
                attachments=list(data.attachments),
                note=data.note,
                amount_before_ex_tax=effective_ex,
                amount_after_ex_tax=after,
                idempotency_key=data.idempotency_key,
                approval_history=[
                    self._event("create", "draft", operator=data.operator, note=data.reason, at=now)
                ],
                created_at=now,
                updated_at=now,
            )
            pd.changes[record.id] = record
            self._remember(pd, f"change:create:{contract_id}", data.idempotency_key, record)
            return self._copy(record)

    def review_change(
        self, project_id: str, change_id: str, data: ChangeReviewInput
    ) -> SubcontractChange:
        targets: dict[str, ChangeStatus] = {
            "submit": "submitted",
            "approve": "approved",
            "reject": "rejected",
        }
        with self._lock:
            pd = self._pd(project_id)
            record = pd.changes.get(change_id)
            if record is None:
                raise NotFoundError("合同变更不存在")
            cached = self._check_idem(
                pd, f"change:review:{change_id}:{data.action}", data.idempotency_key
            )
            if cached is not None:
                return self._copy(cached[1])
            contract = self._contract_or_404(pd, record.contract_id)
            target = targets[data.action]
            self._require_transition("合同变更", record.status, target, _CHANGE_TRANSITIONS)
            now = self._now()
            previous = record.status
            if target == "approved":
                _approved, effective_ex, _t, _i, _c = self._contract_money(pd, contract)
                if _round_money(effective_ex + record.amount_delta) < 0:
                    raise BusinessRuleError("批准后将导致有效合同金额为负")
                record.amount_before_ex_tax = effective_ex
                record.amount_after_ex_tax = _round_money(effective_ex + record.amount_delta)
            record.status = target
            record.updated_at = now
            event = self._event(
                data.action,
                target,
                from_status=previous,
                operator=data.operator,
                note=data.comment,
                at=now,
            )
            record.approval_history.append(event)
            self._append_event(pd, event)
            if target == "approved":
                self._recalc_items_for(pd, record.contract_id)
            self._remember(
                pd, f"change:review:{change_id}:{data.action}", data.idempotency_key, record
            )
            return self._copy(record)

    # ---- 进场与退场 ----

    @staticmethod
    def _party_is_on_site(pd: ProjectSubcontractData, party_id: str) -> bool:
        """最近一次已确认的进退场事件是否为进场。

        同时比较业务日期与确认时刻，避免同一天先退场后重新进场被误判为仍在场。
        """

        def moment(record: Any) -> tuple[date, datetime]:
            return (record.actual_date or record.created_at.date(), record.created_at)

        confirmed_entries = [
            moment(e)
            for e in pd.entries.values()
            if e.party_id == party_id and e.status == "confirmed"
        ]
        confirmed_exits = [
            moment(x)
            for x in pd.exits.values()
            if x.party_id == party_id and x.status == "confirmed"
        ]
        if not confirmed_entries:
            return False
        if not confirmed_exits:
            return True
        return max(confirmed_entries) >= max(confirmed_exits)

    def list_entries(
        self, project_id: str, *, status: str | None = None, party_id: str | None = None
    ) -> list[SubcontractEntry]:
        with self._lock:
            items = list(self._pd(project_id).entries.values())
        if status:
            items = [i for i in items if i.status == status]
        if party_id:
            items = [i for i in items if i.party_id == party_id]
        return [self._copy(i) for i in sorted(items, key=lambda x: x.code)]

    def create_entry(self, project_id: str, data: EntryInput) -> SubcontractEntry:
        with self._lock:
            pd = self._pd(project_id)
            cached = self._check_idem(pd, "entry:create", data.idempotency_key)
            if cached is not None:
                return self._copy(cached[1])
            party = self._party_or_404(pd, data.party_id)
            if party.status == "inactive":
                raise BusinessRuleError("已停用分包单位不能发起进场")
            if data.contract_id:
                self._contract_or_404(pd, data.contract_id)
            now = self._now()
            record = SubcontractEntry(
                id=f"sen_{uuid4().hex}",
                project_id=project_id,
                party_id=party.id,
                party_name=party.name,
                contract_id=data.contract_id,
                code=self._next_code(pd, "entry"),
                planned_date=data.planned_date,
                work_area=data.work_area,
                scope=data.scope,
                site_manager=data.site_manager,
                note=data.note,
                idempotency_key=data.idempotency_key,
                status_events=[self._event("create", "draft", operator=data.operator, at=now)],
                created_at=now,
                updated_at=now,
            )
            pd.entries[record.id] = record
            self._remember(pd, "entry:create", data.idempotency_key, record)
            return self._copy(record)

    def advance_entry(
        self, project_id: str, entry_id: str, data: EntryActionInput
    ) -> SubcontractEntry:
        targets: dict[str, EntryStatus] = {
            "submit": "submitted",
            "approve": "approved",
            "confirm": "confirmed",
            "reject": "rejected",
        }
        with self._lock:
            pd = self._pd(project_id)
            record = pd.entries.get(entry_id)
            if record is None:
                raise NotFoundError("进场记录不存在")
            cached = self._check_idem(
                pd, f"entry:advance:{entry_id}:{data.action}", data.idempotency_key
            )
            if cached is not None:
                return self._copy(cached[1])
            target = targets[data.action]
            self._require_transition("进场记录", record.status, target, _ENTRY_TRANSITIONS)
            now = self._now()
            previous = record.status
            if target == "confirmed" and data.actual_date:
                record.actual_date = data.actual_date
            record.status = target
            record.updated_at = now
            event = self._event(
                data.action,
                target,
                from_status=previous,
                operator=data.operator,
                note=data.note or data.reason,
                at=now,
            )
            record.status_events.append(event)
            self._append_event(pd, event)
            self._remember(
                pd, f"entry:advance:{entry_id}:{data.action}", data.idempotency_key, record
            )
            return self._copy(record)

    def list_exits(
        self, project_id: str, *, status: str | None = None, party_id: str | None = None
    ) -> list[SubcontractExit]:
        with self._lock:
            items = list(self._pd(project_id).exits.values())
        if status:
            items = [i for i in items if i.status == status]
        if party_id:
            items = [i for i in items if i.party_id == party_id]
        return [self._copy(i) for i in sorted(items, key=lambda x: x.code)]

    def create_exit(self, project_id: str, data: ExitInput) -> SubcontractExit:
        with self._lock:
            pd = self._pd(project_id)
            cached = self._check_idem(pd, "exit:create", data.idempotency_key)
            if cached is not None:
                return self._copy(cached[1])
            party = self._party_or_404(pd, data.party_id)
            if not self._party_is_on_site(pd, party.id):
                raise BusinessRuleError("分包单位当前无有效进场记录，不能发起退场")
            if data.entry_id:
                entry = pd.entries.get(data.entry_id)
                if entry is None or entry.party_id != party.id:
                    raise BusinessRuleError("进场记录不属于该分包单位")
            now = self._now()
            record = SubcontractExit(
                id=f"sex_{uuid4().hex}",
                project_id=project_id,
                party_id=party.id,
                party_name=party.name,
                entry_id=data.entry_id,
                code=self._next_code(pd, "exit"),
                planned_date=data.planned_date,
                reason=data.reason,
                idempotency_key=data.idempotency_key,
                status_events=[self._event("create", "draft", operator=data.operator, at=now)],
                created_at=now,
                updated_at=now,
            )
            pd.exits[record.id] = record
            self._remember(pd, "exit:create", data.idempotency_key, record)
            return self._copy(record)

    def advance_exit(
        self, project_id: str, exit_id: str, data: EntryActionInput
    ) -> SubcontractExit:
        targets: dict[str, ExitStatus] = {
            "submit": "submitted",
            "approve": "approved",
            "confirm": "confirmed",
            "reject": "rejected",
        }
        with self._lock:
            pd = self._pd(project_id)
            record = pd.exits.get(exit_id)
            if record is None:
                raise NotFoundError("退场记录不存在")
            cached = self._check_idem(
                pd, f"exit:advance:{exit_id}:{data.action}", data.idempotency_key
            )
            if cached is not None:
                return self._copy(cached[1])
            target = targets[data.action]
            self._require_transition("退场记录", record.status, target, _EXIT_TRANSITIONS)
            now = self._now()
            previous = record.status
            if target == "confirmed" and data.actual_date:
                record.actual_date = data.actual_date
            record.status = target
            record.updated_at = now
            event = self._event(
                data.action,
                target,
                from_status=previous,
                operator=data.operator,
                note=data.note or data.reason,
                at=now,
            )
            record.status_events.append(event)
            self._append_event(pd, event)
            self._remember(
                pd, f"exit:advance:{exit_id}:{data.action}", data.idempotency_key, record
            )
            return self._copy(record)

    # ---- 工程量申报与计量 ----

    def list_measurements(
        self,
        project_id: str,
        *,
        contract_id: str | None = None,
        item_id: str | None = None,
        status: str | None = None,
        period: str | None = None,
    ) -> list[SubcontractMeasurement]:
        with self._lock:
            items = list(self._pd(project_id).measurements.values())
        if contract_id:
            items = [i for i in items if i.contract_id == contract_id]
        if item_id:
            items = [i for i in items if i.item_id == item_id]
        if status:
            items = [i for i in items if i.status == status]
        if period:
            items = [i for i in items if i.period == period]
        return [self._copy(i) for i in sorted(items, key=lambda x: x.code)]

    def _resolve_measurement_wbs(self, project_id: str, wbs_task_id: str | None) -> str | None:
        """锁外校验计量关联的 WBS 任务归属，返回已校验的任务 ID；必须在 `_lock` 之外调用。

        未传关联时返回 None，保持历史行为；Lookup 未装配时明确拒绝，不静默接受无法
        校验的关联。只做存在性与项目归属校验，不按合同名、清单名、部位或描述推断。
        """
        if not wbs_task_id:
            return None
        if self._wbs is None:
            raise BusinessRuleError("WBS 任务校验不可用，无法关联 WBS 任务")
        wbs = self._lookup_ok(project_id, self._wbs, wbs_task_id)
        wbs_project = self._attr(wbs, "project_id", default=None)
        if wbs_project is not None and wbs_project != project_id:
            raise BusinessRuleError("关联 WBS 任务不属于当前项目")
        return wbs_task_id

    def create_measurement(self, project_id: str, data: MeasurementInput) -> SubcontractMeasurement:
        # 先做跨仓储只读校验（不持锁），再进入临界区完成合同/清单/幂等校验与原子写入。
        wbs_task_id = self._resolve_measurement_wbs(project_id, data.wbs_task_id)
        with self._lock:
            pd = self._pd(project_id)
            cached = self._check_idem(pd, "measurement:create", data.idempotency_key)
            if cached is not None:
                return self._copy(cached[1])
            contract = self._contract_or_404(pd, data.contract_id)
            if contract.status == "archived":
                raise BusinessRuleError("合同已归档，不能再申报工程量")
            if not self._party_is_on_site(pd, contract.party_id):
                raise BusinessRuleError(
                    "分包单位已退场或未进场，不能新增施工申报；请先办理重新进场"
                )
            item = self._item_or_404(pd, data.item_id, data.contract_id)
            declared_date = data.declared_date or self._today()
            # 累计已确认 + 本次申报（即潜在确认量）与有效合同量比较，识别超合同量。
            effective = item.effective_quantity or item.quantity
            potential = _round_qty(item.confirmed_quantity + data.declared_quantity)
            over = potential > effective
            if over and not data.over_contract_exception:
                excess = _round_qty(potential - effective)
                raise BusinessRuleError(
                    f"申报量将超出合同清单有效工程量 {excess}；"
                    "请通过已批准变更调整清单量，或提交明确的超量例外审批"
                )
            if over and not data.exception_reason.strip():
                raise BusinessRuleError("超合同量例外申报必须填写原因")
            now = self._now()
            record = SubcontractMeasurement(
                id=f"sms_{uuid4().hex}",
                project_id=project_id,
                contract_id=contract.id,
                item_id=item.id,
                item_code=item.code,
                item_name=item.name,
                unit=item.unit,
                unit_price=item.unit_price,
                wbs_task_id=wbs_task_id,
                code=self._next_code(pd, "measurement"),
                period=data.period,
                declared_date=declared_date,
                reporter=data.reporter,
                location=data.location,
                declared_quantity=data.declared_quantity,
                over_contract=over,
                over_contract_exception=over,
                exception_reason=data.exception_reason,
                attachments=list(data.attachments),
                note=data.note,
                idempotency_key=data.idempotency_key,
                status_events=[self._event("submit", "submitted", operator=data.operator, at=now)],
                created_at=now,
                updated_at=now,
            )
            pd.measurements[record.id] = record
            self._remember(pd, "measurement:create", data.idempotency_key, record)
            return self._copy(record)

    def review_measurement(
        self, project_id: str, measurement_id: str, data: MeasurementReviewInput
    ) -> SubcontractMeasurement:
        targets: dict[str, MeasurementStatus] = {
            "review": "reviewed",
            "approve": "approved",
            "confirm": "confirmed",
            "return": "returned",
            "reject": "rejected",
        }
        with self._lock:
            pd = self._pd(project_id)
            record = pd.measurements.get(measurement_id)
            if record is None:
                raise NotFoundError("工程量申报不存在")
            cached = self._check_idem(
                pd, f"measurement:review:{measurement_id}:{data.action}", data.idempotency_key
            )
            if cached is not None:
                return self._copy(cached[1])
            target = targets[data.action]
            self._require_transition("工程量申报", record.status, target, _MEASUREMENT_TRANSITIONS)
            now = self._now()
            previous = record.status

            # 审核/批准阶段锁定审核量；确认阶段才真正累加到清单并产生金额。
            reviewed_qty = record.reviewed_quantity or record.declared_quantity
            if data.reviewed_quantity is not None:
                reviewed_qty = _qty(data.reviewed_quantity, "审核工程量")
            if reviewed_qty < 0:
                raise BusinessRuleError("审核工程量不能为负数")

            if target in ("reviewed", "approved"):
                record.reviewed_quantity = reviewed_qty
                record.review_comment = data.comment
                record.reviewer = data.operator
                record.reviewed_at = now
            elif target == "confirmed":
                # 同一申报单不得重复确认（confirmed 已不在可流转到 confirmed 的白名单中）。
                if record.confirmed_quantity > 0 or record.status == "confirmed":
                    raise ConflictError("该申报单已确认，不能重复确认")
                item = self._item_or_404(pd, record.item_id, record.contract_id)
                effective = item.effective_quantity or item.quantity
                prospective = _round_qty(item.confirmed_quantity + reviewed_qty)
                if prospective > effective and not record.over_contract_exception:
                    raise BusinessRuleError(
                        "确认量将超出有效合同工程量，请先批准变更或提交超量例外"
                    )
                record.reviewed_quantity = reviewed_qty
                record.confirmed_quantity = reviewed_qty
                record.confirmed_amount = _round_money(reviewed_qty * record.unit_price)
                record.review_comment = data.comment
                record.reviewer = data.operator
                record.reviewed_at = now
            elif target == "returned":
                record.review_comment = data.comment
                record.reviewed_at = now
            record.status = target
            record.updated_at = now
            event = self._event(
                data.action,
                target,
                from_status=previous,
                operator=data.operator,
                note=data.comment,
                at=now,
            )
            record.status_events.append(event)
            self._append_event(pd, event)
            if target == "confirmed":
                self._recalc_items_for(pd, record.contract_id)
            self._remember(
                pd,
                f"measurement:review:{measurement_id}:{data.action}",
                data.idempotency_key,
                record,
            )
            return self._copy(record)

    def correct_measurement(
        self, project_id: str, measurement_id: str, data: MeasurementCorrectionInput
    ) -> SubcontractMeasurement:
        """已确认计量不得直接覆盖，只能通过更正记录（冲销/补记）调整。"""
        with self._lock:
            pd = self._pd(project_id)
            original = pd.measurements.get(measurement_id)
            if original is None:
                raise NotFoundError("工程量申报不存在")
            cached = self._check_idem(
                pd, f"measurement:correct:{measurement_id}", data.idempotency_key
            )
            if cached is not None:
                return self._copy(cached[1])
            if original.status != "confirmed":
                raise BusinessRuleError("只有已确认的计量记录才能更正")
            now = self._now()
            correction = SubcontractMeasurement(
                id=f"sms_{uuid4().hex}",
                project_id=project_id,
                contract_id=original.contract_id,
                item_id=original.item_id,
                item_code=original.item_code,
                item_name=original.item_name,
                unit=original.unit,
                unit_price=original.unit_price,
                # 更正记录严格继承原记录的 WBS 归属，不允许改挂到其它 WBS 任务。
                wbs_task_id=original.wbs_task_id,
                code=self._next_code(pd, "measurement"),
                period=original.period,
                declared_date=self._today(),
                reporter=data.operator,
                location=original.location,
                declared_quantity=abs(data.correction_quantity),
                reviewed_quantity=data.correction_quantity,
                confirmed_quantity=data.correction_quantity,
                confirmed_amount=_round_money(data.correction_quantity * original.unit_price),
                status="confirmed",
                correction_of=original.id,
                note=data.reason,
                status_events=[
                    self._event(
                        "correct",
                        "confirmed",
                        note=f"更正原计量 {original.code}：{data.reason}",
                        operator=data.operator,
                        at=now,
                    )
                ],
                idempotency_key=data.idempotency_key,
                created_at=now,
                updated_at=now,
            )
            pd.measurements[correction.id] = correction
            self._recalc_items_for(pd, correction.contract_id)
            self._append_event(pd, correction.status_events[0])
            self._remember(
                pd, f"measurement:correct:{measurement_id}", data.idempotency_key, correction
            )
            return self._copy(correction)

    # ---- 付款申请与应付台账 ----

    def list_payments(
        self, project_id: str, *, contract_id: str | None = None, status: str | None = None
    ) -> list[SubcontractPayment]:
        with self._lock:
            items = list(self._pd(project_id).payments.values())
        if contract_id:
            items = [i for i in items if i.contract_id == contract_id]
        if status:
            items = [i for i in items if i.status == status]
        return [self._copy(i) for i in sorted(items, key=lambda x: x.code)]

    def payment_source_snapshot(
        self, project_id: str, payment_id: str
    ) -> PaymentSourceSnapshot:
        """一次读取付款、合同、分包单位的一致性快照。

        全程在本仓储 ``_lock`` 内完成，与付款/合同/分包单位写操作互斥；返回深拷贝，
        调用方后续读取不会看到写入交错造成的混合时点数据。付款不存在抛 404。
        """
        with self._lock:
            pd = self._pd(project_id)
            payment = pd.payments.get(payment_id)
            if payment is None:
                raise NotFoundError("付款申请不存在")
            contract = pd.contracts.get(payment.contract_id)
            party = pd.parties.get(contract.party_id) if contract is not None else None
            return PaymentSourceSnapshot(
                payment=payment.model_copy(deep=True),
                contract=None if contract is None else contract.model_copy(deep=True),
                party=None if party is None else party.model_copy(deep=True),
            )

    def create_payment(self, project_id: str, data: PaymentInput) -> SubcontractPayment:
        with self._lock:
            pd = self._pd(project_id)
            cached = self._check_idem(pd, "payment:create", data.idempotency_key)
            if cached is not None:
                return self._copy(cached[1])
            contract = self._contract_or_404(pd, data.contract_id)
            if contract.status == "archived":
                raise BusinessRuleError("合同已归档，不能再新增付款申请")
            totals = self._build_totals(pd, contract)
            # 关联计量记录必须属于该合同且已确认。
            for mid in data.measurement_ids:
                m = pd.measurements.get(mid)
                if m is None or m.contract_id != contract.id or m.status != "confirmed":
                    raise BusinessRuleError("关联的计量记录不存在、不属于该合同或未确认")
            deductions = _round_money(
                data.retention_deduction
                + data.bond_deduction
                + data.advance_deduction
                + data.other_deduction
            )
            net = _round_money(data.amount - deductions)
            if net <= 0:
                raise BusinessRuleError("扣款后申请净额必须大于 0")
            # 可支付余额上限：有效含税金额 - 已批准/已登记支付。
            available = _round_money(
                totals.effective_amount_incl_tax - totals.approved_payment_amount
            )
            over_limit = data.amount > available
            if over_limit and not data.over_limit_exception:
                raise BusinessRuleError(
                    f"申请金额超过合同可支付余额 {available}；请调整金额或提交明确的超限例外审批"
                )
            if over_limit and not data.exception_reason.strip():
                raise BusinessRuleError("超限例外申请必须填写原因")
            apply_date = data.apply_date or self._today()
            now = self._now()
            record = SubcontractPayment(
                id=f"spy_{uuid4().hex}",
                project_id=project_id,
                contract_id=contract.id,
                code=self._next_code(pd, "payment"),
                term_name=data.term_name,
                amount=data.amount,
                apply_date=apply_date,
                applicant=data.applicant,
                measurement_ids=list(data.measurement_ids),
                retention_deduction=data.retention_deduction,
                bond_deduction=data.bond_deduction,
                advance_deduction=data.advance_deduction,
                other_deduction=data.other_deduction,
                net_amount=net,
                over_limit_exception=over_limit,
                exception_reason=data.exception_reason,
                note=data.note,
                idempotency_key=data.idempotency_key,
                status_events=[
                    self._event(
                        "submit", "draft", operator=data.operator, note="登记付款申请", at=now
                    )
                ],
                created_at=now,
                updated_at=now,
            )
            pd.payments[record.id] = record
            self._remember(pd, "payment:create", data.idempotency_key, record)
            return self._copy(record)

    def review_payment(
        self, project_id: str, payment_id: str, data: PaymentReviewInput
    ) -> SubcontractPayment:
        targets: dict[str, PaymentStatus] = {
            "submit": "submitted",
            "approve": "approved",
            "reject": "rejected",
            "confirm_payment": "paid",
        }
        with self._lock:
            pd = self._pd(project_id)
            record = pd.payments.get(payment_id)
            if record is None:
                raise NotFoundError("付款申请不存在")
            cached = self._check_idem(
                pd, f"payment:review:{payment_id}:{data.action}", data.idempotency_key
            )
            if cached is not None:
                return self._copy(cached[1])
            target = targets[data.action]
            self._require_transition("付款申请", record.status, target, _PAYMENT_TRANSITIONS)
            if target == "approved":
                contract = self._contract_or_404(pd, record.contract_id)
                totals = self._build_totals(pd, contract)
                remaining = _round_money(
                    totals.effective_amount_incl_tax - totals.approved_payment_amount
                )
                if not record.over_limit_exception and record.amount > remaining:
                    raise BusinessRuleError(
                        f"批准后将超合同可支付余额 {remaining}，请调整金额或走例外审批"
                    )
                if (
                    record.amount > totals.confirmed_measurement_amount
                    and not record.over_limit_exception
                ):
                    raise BusinessRuleError("批准金额超过累计已确认计量金额，需走例外审批")
            now = self._now()
            previous = record.status
            record.status = target
            record.updated_at = now
            if target == "paid":
                record.paid_at = now
                record.payment_reference = data.reference
            record.review_comment = data.comment
            record.reviewer = data.operator
            record.reviewed_at = now
            event = self._event(
                data.action,
                target,
                from_status=previous,
                operator=data.operator,
                note=data.comment,
                at=now,
            )
            record.status_events.append(event)
            self._append_event(pd, event)
            self._remember(
                pd, f"payment:review:{payment_id}:{data.action}", data.idempotency_key, record
            )
            return self._copy(record)

    def payment_evidence(self, project_id: str, payment_id: str) -> PaymentEvidence:
        """付款申请 → 关联计量 → 合同 / 清单 / WBS / 期间 的只读证据追溯。

        仅按付款记录中已登记的 `measurement_ids` 精确追溯，不按合同、金额或日期
        推测缺失的关联；缺失或不存在的计量标记为来源未关联 / 无法核实。
        只有 `confirmed` 计量才是有效结算依据；更正记录保留原记录关联，不重复累计。
        本方法只读，不修改付款、计量、合同、清单或 WBS 记录。
        """
        with self._lock:
            pd = self._pd(project_id)
            payment = pd.payments.get(payment_id)
            if payment is None:
                raise NotFoundError("付款申请不存在")
            contract = pd.contracts.get(payment.contract_id)
            contract_code = contract.code if contract is not None else ""
            contract_name = contract.name if contract is not None else ""
            party_name = contract.party_name if contract is not None else ""
            rows: list[PaymentEvidenceMeasurement] = []
            codes: dict[str, str] = {}
            for measurement_id in payment.measurement_ids:
                measurement = pd.measurements.get(measurement_id)
                if measurement is not None:
                    codes[measurement.id] = measurement.code
            for measurement_id in payment.measurement_ids:
                measurement = pd.measurements.get(measurement_id)
                if measurement is None:
                    rows.append(
                        PaymentEvidenceMeasurement(
                            measurement_id=measurement_id,
                            measurement_code="",
                            contract_id=payment.contract_id,
                            item_id="",
                            status="unresolved",
                            resolved=False,
                            note="来源计量记录不存在，无法核实",
                        )
                    )
                    continue
                if (
                    measurement.project_id != project_id
                    or measurement.contract_id != payment.contract_id
                ):
                    rows.append(
                        PaymentEvidenceMeasurement(
                            measurement_id=measurement_id,
                            measurement_code=measurement.code,
                            contract_id=measurement.contract_id,
                            item_id=measurement.item_id,
                            status=measurement.status,
                            resolved=False,
                            note="来源计量记录与当前付款合同不一致，无法核实",
                        )
                    )
                    continue
                is_confirmed = measurement.status == "confirmed"
                rows.append(
                    PaymentEvidenceMeasurement(
                        measurement_id=measurement.id,
                        measurement_code=measurement.code,
                        contract_id=measurement.contract_id,
                        item_id=measurement.item_id,
                        item_code=measurement.item_code,
                        item_name=measurement.item_name,
                        unit=measurement.unit,
                        wbs_task_id=measurement.wbs_task_id,
                        period=measurement.period,
                        declared_date=measurement.declared_date,
                        declared_quantity=measurement.declared_quantity,
                        reviewed_quantity=measurement.reviewed_quantity,
                        confirmed_quantity=measurement.confirmed_quantity,
                        confirmed_amount=measurement.confirmed_amount,
                        status=measurement.status,
                        is_confirmed_basis=is_confirmed,
                        correction_of=measurement.correction_of,
                        correction_of_code=codes.get(measurement.correction_of or "", ""),
                        is_correction=measurement.correction_of is not None,
                        note=measurement.note,
                    )
                )
        confirmed_count = sum(1 for row in rows if row.is_confirmed_basis)
        unresolved = sum(1 for row in rows if not row.resolved)
        corrections = sum(1 for row in rows if row.is_correction)
        if not payment.measurement_ids:
            traceability = (
                "付款申请未登记来源计量记录，来源未关联；缺少关联不代表付款没有计量依据，"
                "不得以合同、金额或日期推测"
            )
        elif confirmed_count == 0:
            traceability = (
                "付款申请已登记来源计量记录，但其中没有已确认计量，"
                "不存在可核实的已确认计量依据"
            )
        else:
            traceability = (
                f"付款申请关联 {len(rows)} 条计量记录，其中 {confirmed_count} 条为已确认计量依据；"
                "未确认、退回、拒绝、作废记录保留真实状态，不作为已确认依据，"
                "更正记录不重复累计"
            )
        if unresolved:
            traceability += f"；存在 {unresolved} 条无法核实来源"
        if corrections:
            traceability += f"；存在 {corrections} 条更正计量记录，需结合原记录核对"
        return PaymentEvidence(
            payment_id=payment.id,
            payment_code=payment.code,
            project_id=payment.project_id,
            contract_id=payment.contract_id,
            contract_code=contract_code,
            contract_name=contract_name,
            party_name=party_name,
            term_name=payment.term_name,
            amount=payment.amount,
            net_amount=payment.net_amount,
            status=payment.status,
            apply_date=payment.apply_date,
            measurement_count=len(rows),
            confirmed_basis_count=confirmed_count,
            unresolved_count=unresolved,
            correction_count=corrections,
            has_confirmed_basis=confirmed_count > 0,
            source_linked=bool(payment.measurement_ids),
            measurements=rows,
            traceability=traceability,
        )

    # ---- 跨模块只读关联 ----

    @staticmethod
    def _attr(obj: Any, *names: str, default: Any = "") -> Any:
        for name in names:
            if hasattr(obj, name):
                return getattr(obj, name)
        return default

    def _lookup_ok(self, project_id: str, lookup: Callable[..., Any] | None, oid: str) -> Any:
        """只读查询跨模块对象，并验证其属于当前项目。"""
        if lookup is None:
            return None
        try:
            obj = lookup(project_id, oid)
        except (NotFoundError, ValueError) as exc:
            raise BusinessRuleError(f"关联对象 {oid} 不存在或不属于当前项目") from exc
        if obj is None:
            raise BusinessRuleError(f"关联对象 {oid} 不存在或不属于当前项目")
        obj_project = self._attr(obj, "project_id", default=None)
        if obj_project is not None and obj_project != project_id:
            raise BusinessRuleError(f"关联对象 {oid} 不属于当前项目")
        return obj

    def list_relations(
        self, project_id: str, *, contract_id: str | None = None
    ) -> list[SubcontractRelation]:
        with self._lock:
            items = list(self._pd(project_id).relations.values())
        if contract_id:
            items = [i for i in items if i.contract_id == contract_id]
        return [self._copy(i) for i in sorted(items, key=lambda x: x.code)]

    def _site_log_brief(self, project_id: str, site_log_id: str | None) -> dict[str, Any]:
        """只读校验施工日志归属并取摘要字段；必须在 `_lock` 之外调用。

        不持有本仓储业务锁，避免与施工日志仓储形成锁嵌套；Lookup 未装配时明确拒绝，
        不静默接受无法校验的关联。仅校验日志存在且属于当前项目，不推断任何业务关系。
        """
        if not site_log_id:
            return {"site_log_no": None, "site_log_date": None, "site_log_location": None}
        if self._site_log is None:
            raise BusinessRuleError("施工日志校验不可用，无法关联施工日志")
        try:
            log = self._site_log(project_id, site_log_id)
        except (NotFoundError, ValueError) as exc:
            raise BusinessRuleError("关联施工日志不存在或不属于当前项目") from exc
        if log is None:
            raise BusinessRuleError("关联施工日志不存在或不属于当前项目")
        log_project = self._attr(log, "project_id", default=None)
        if log_project is not None and log_project != project_id:
            raise BusinessRuleError("关联施工日志不属于当前项目")
        return {
            "site_log_no": str(self._attr(log, "log_no", default="") or "") or None,
            "site_log_date": self._attr(log, "log_date", default=None),
            "site_log_location": str(
                self._attr(log, "construction_location", default="") or ""
            )
            or None,
        }

    def create_relation(self, project_id: str, data: RelationInput) -> SubcontractRelation:
        # 先做跨仓储只读校验（不持锁），再进入临界区完成合同/幂等校验与写入。
        site_log_brief = self._site_log_brief(project_id, data.site_log_id)
        with self._lock:
            pd = self._pd(project_id)
            cached = self._check_idem(pd, "relation:create", data.idempotency_key)
            if cached is not None:
                return self._copy(cached[1])
            contract = self._contract_or_404(pd, data.contract_id)
            if contract.project_id != project_id:
                raise BusinessRuleError("履约记录所属分包合同不属于当前项目")
            if contract.party_id not in pd.parties:
                raise BusinessRuleError("履约记录所属分包单位不存在或不属于当前项目")
            if not (data.wbs_task_id or data.schedule_task_id or data.schedule_plan_id):
                raise BusinessRuleError("至少关联一个 WBS 任务或施工计划任务")
            wbs_code = wbs_name = ""
            if data.wbs_task_id:
                wbs = self._lookup_ok(project_id, self._wbs, data.wbs_task_id)
                if wbs is not None:
                    wbs_code = str(self._attr(wbs, "code", default=""))
                    wbs_name = str(self._attr(wbs, "name", "title", default=""))
            task_code = task_name = ""
            plan_pct = task_pct = 0.0
            if data.schedule_plan_id:
                plan = self._lookup_ok(project_id, self._schedule_plan, data.schedule_plan_id)
                if plan is not None:
                    plan_pct = float(self._attr(plan, "progress_percent", default=0) or 0)
            if data.schedule_task_id:
                task = self._lookup_task_with_plan(
                    project_id, data.schedule_plan_id, data.schedule_task_id
                )
                if task is not None:
                    task_code = str(self._attr(task, "code", default=""))
                    task_name = str(self._attr(task, "name", "title", default=""))
                    task_pct = float(
                        self._attr(task, "actual_percent", "progress_percent", default=0) or 0
                    )
            now = self._now()
            record = SubcontractRelation(
                id=f"srl_{uuid4().hex}",
                project_id=project_id,
                contract_id=contract.id,
                code=self._next_code(pd, "relation"),
                wbs_task_id=data.wbs_task_id,
                wbs_task_code=wbs_code,
                wbs_task_name=wbs_name,
                schedule_plan_id=data.schedule_plan_id,
                schedule_task_id=data.schedule_task_id,
                schedule_task_code=task_code,
                schedule_task_name=task_name,
                schedule_planned_percent=plan_pct,
                schedule_actual_percent=task_pct,
                description=data.description,
                planned_percent=data.planned_percent,
                actual_percent=data.actual_percent,
                site_log_id=data.site_log_id,
                site_log_no=site_log_brief["site_log_no"],
                site_log_date=site_log_brief["site_log_date"],
                site_log_location=site_log_brief["site_log_location"],
                note="进度为分包内部登记，不代表施工计划模块的正式实际进度",
                idempotency_key=data.idempotency_key,
                created_at=now,
                updated_at=now,
            )
            pd.relations[record.id] = record
            self._remember(pd, "relation:create", data.idempotency_key, record)
            return self._copy(record)

    def _lookup_task_with_plan(self, project_id: str, plan_id: str | None, task_id: str) -> Any:
        if self._schedule_task is None:
            return None
        if plan_id:
            try:
                task = self._schedule_task(project_id, plan_id, task_id)
            except (NotFoundError, ValueError) as exc:
                raise BusinessRuleError("施工计划任务不属于该计划或当前项目") from exc
            if task is None:
                raise BusinessRuleError("施工计划任务不存在")
            return task
        return self._lookup_ok(project_id, self._schedule_task, task_id)

    def update_relation(
        self, project_id: str, relation_id: str, data: RelationPatch
    ) -> SubcontractRelation:
        changes = data.model_dump(exclude_unset=True)
        # 仅当显式传入 site_log_id 时才做跨仓储校验；未传保持原关联不变。
        site_log_brief: dict[str, Any] | None = None
        if "site_log_id" in changes:
            site_log_brief = self._site_log_brief(project_id, changes["site_log_id"])
        with self._lock:
            pd = self._pd(project_id)
            record = pd.relations.get(relation_id)
            if record is None:
                raise NotFoundError("关联记录不存在")
            for key, value in changes.items():
                if key == "site_log_id":
                    continue
                setattr(record, key, value)
            if site_log_brief is not None:
                record.site_log_id = changes["site_log_id"]
                record.site_log_no = site_log_brief["site_log_no"]
                record.site_log_date = site_log_brief["site_log_date"]
                record.site_log_location = site_log_brief["site_log_location"]
            record.updated_at = self._now()
            return self._copy(record)

    def relation(self, project_id: str, relation_id: str) -> SubcontractRelation:
        with self._lock:
            record = self._pd(project_id).relations.get(relation_id)
            if record is None:
                raise NotFoundError("关联记录不存在或不属于当前项目")
            return self._copy(record)

    def list_site_log_performance(
        self, project_id: str, site_log_id: str
    ) -> list[SubcontractPerformanceRecord]:
        """施工日志反向只读摘要：仅按显式 site_log_id 精确匹配，严格项目隔离。

        全程在本仓储 `_lock` 内完成纯本地读取与深拷贝，不回调任何其它仓储。
        """
        with self._lock:
            pd = self._projects.get(project_id)
            if pd is None:
                return []
            records: list[SubcontractPerformanceRecord] = []
            for record in sorted(pd.relations.values(), key=lambda item: item.code):
                if record.site_log_id != site_log_id:
                    continue
                contract = pd.contracts.get(record.contract_id)
                party = pd.parties.get(contract.party_id) if contract is not None else None
                record_date = record.site_log_date or record.created_at.date()
                records.append(
                    SubcontractPerformanceRecord(
                        record_id=record.id,
                        code=record.code,
                        contract_id=record.contract_id,
                        contract_code=contract.code if contract is not None else "",
                        party_id=contract.party_id if contract is not None else "",
                        party_name=(
                            contract.party_name
                            if contract is not None and contract.party_name
                            else (party.name if party is not None else "")
                        ),
                        record_date=record_date,
                        description=record.description,
                        # 履约记录本身无独立状态机；取所属分包单位的现有状态，不新增或推进状态。
                        status=party.status if party is not None else "",
                        wbs_task_name=record.wbs_task_name,
                        schedule_task_name=record.schedule_task_name,
                        created_at=record.created_at,
                    )
                )
            return [item.model_copy(deep=True) for item in records]

    def list_issue_links(
        self, project_id: str, *, contract_id: str | None = None, issue_kind: str | None = None
    ) -> list[SubcontractIssueLink]:
        with self._lock:
            items = list(self._pd(project_id).issue_links.values())
        if contract_id:
            items = [i for i in items if i.contract_id == contract_id]
        if issue_kind:
            items = [i for i in items if i.issue_kind == issue_kind]
        return [self._copy(i) for i in sorted(items, key=lambda x: x.code)]

    def create_issue_link(self, project_id: str, data: IssueLinkInput) -> SubcontractIssueLink:
        with self._lock:
            pd = self._pd(project_id)
            cached = self._check_idem(pd, "issue_link:create", data.idempotency_key)
            if cached is not None:
                return self._copy(cached[1])
            contract = self._contract_or_404(pd, data.contract_id)
            lookup = self._quality if data.issue_kind == "quality" else self._safety
            issue = self._lookup_ok(project_id, lookup, data.issue_id)
            now = self._now()
            record = SubcontractIssueLink(
                id=f"sil_{uuid4().hex}",
                project_id=project_id,
                contract_id=contract.id,
                code=self._next_code(pd, "relation"),
                issue_kind=data.issue_kind,
                issue_id=data.issue_id,
                issue_code=str(self._attr(issue, "code", default="")),
                issue_title=str(self._attr(issue, "title", "description", default="")),
                issue_severity=str(self._attr(issue, "severity", "level", default="")),
                issue_status=str(self._attr(issue, "status", default="")),
                issue_location=str(self._attr(issue, "location", default="")),
                description=data.description,
                note="上游问题状态仅展示，不代表分包处理已闭环",
                idempotency_key=data.idempotency_key,
                created_at=now,
            )
            pd.issue_links[record.id] = record
            self._remember(pd, "issue_link:create", data.idempotency_key, record)
            return self._copy(record)

    def list_labor_links(
        self, project_id: str, *, contract_id: str | None = None
    ) -> list[SubcontractLaborLink]:
        with self._lock:
            items = list(self._pd(project_id).labor_links.values())
        if contract_id:
            items = [i for i in items if i.contract_id == contract_id]
        return [self._copy(i) for i in sorted(items, key=lambda x: x.code)]

    def create_labor_link(self, project_id: str, data: LaborLinkInput) -> SubcontractLaborLink:
        with self._lock:
            pd = self._pd(project_id)
            cached = self._check_idem(pd, "labor_link:create", data.idempotency_key)
            if cached is not None:
                return self._copy(cached[1])
            contract = self._contract_or_404(pd, data.contract_id)
            team_name = person_name = ""
            if data.labor_team_id:
                team = self._lookup_ok(project_id, self._labor_team, data.labor_team_id)
                team_name = str(self._attr(team, "name", default=""))
            if data.labor_person_id:
                person = self._lookup_ok(project_id, self._labor_person, data.labor_person_id)
                person_name = str(self._attr(person, "name", default=""))
            now = self._now()
            record = SubcontractLaborLink(
                id=f"sll_{uuid4().hex}",
                project_id=project_id,
                contract_id=contract.id,
                code=self._next_code(pd, "relation"),
                labor_team_id=data.labor_team_id,
                labor_team_name=team_name,
                labor_person_id=data.labor_person_id,
                labor_person_name=person_name,
                description=data.description,
                note="劳务班组/人员只读引用，不修改劳务模块数据",
                idempotency_key=data.idempotency_key,
                created_at=now,
            )
            pd.labor_links[record.id] = record
            self._remember(pd, "labor_link:create", data.idempotency_key, record)
            return self._copy(record)

    # ---- 履约评价 ----

    def list_evaluations(
        self, project_id: str, *, contract_id: str | None = None, party_id: str | None = None
    ) -> list[SubcontractEvaluation]:
        with self._lock:
            items = list(self._pd(project_id).evaluations.values())
        if contract_id:
            items = [i for i in items if i.contract_id == contract_id]
        if party_id:
            items = [i for i in items if i.party_id == party_id]
        return [self._copy(i) for i in sorted(items, key=lambda x: x.code)]

    @staticmethod
    def _score(quality: int, safety: int, schedule: int, management: int) -> int:
        return round((quality + safety + schedule + management) / 4)

    def create_evaluation(self, project_id: str, data: EvaluationInput) -> SubcontractEvaluation:
        with self._lock:
            pd = self._pd(project_id)
            cached = self._check_idem(pd, "evaluation:create", data.idempotency_key)
            if cached is not None:
                return self._copy(cached[1])
            contract = self._contract_or_404(pd, data.contract_id)
            now = self._now()
            record = SubcontractEvaluation(
                id=f"sev_{uuid4().hex}",
                project_id=project_id,
                contract_id=contract.id,
                party_id=contract.party_id,
                party_name=contract.party_name,
                code=self._next_code(pd, "evaluation"),
                period=data.period,
                quality_score=data.quality_score,
                safety_score=data.safety_score,
                schedule_score=data.schedule_score,
                management_score=data.management_score,
                overall_score=self._score(
                    data.quality_score,
                    data.safety_score,
                    data.schedule_score,
                    data.management_score,
                ),
                comment=data.comment,
                evaluator=data.evaluator,
                idempotency_key=data.idempotency_key,
                status_events=[self._event("create", "draft", operator=data.operator, at=now)],
                created_at=now,
                updated_at=now,
            )
            pd.evaluations[record.id] = record
            self._remember(pd, "evaluation:create", data.idempotency_key, record)
            return self._copy(record)

    def advance_evaluation(
        self, project_id: str, evaluation_id: str, data: EvaluationActionInput
    ) -> SubcontractEvaluation:
        targets: dict[str, EvaluationStatus] = {"submit": "submitted", "finalize": "finalized"}
        with self._lock:
            pd = self._pd(project_id)
            record = pd.evaluations.get(evaluation_id)
            if record is None:
                raise NotFoundError("履约评价不存在")
            cached = self._check_idem(
                pd, f"evaluation:advance:{evaluation_id}:{data.action}", data.idempotency_key
            )
            if cached is not None:
                return self._copy(cached[1])
            target = targets[data.action]
            self._require_transition("履约评价", record.status, target, _EVALUATION_TRANSITIONS)
            now = self._now()
            previous = record.status
            record.status = target
            record.updated_at = now
            if data.comment:
                record.comment = data.comment
            event = self._event(
                data.action,
                target,
                from_status=previous,
                operator=data.operator,
                note=data.comment,
                at=now,
            )
            record.status_events.append(event)
            self._append_event(pd, event)
            self._remember(
                pd,
                f"evaluation:advance:{evaluation_id}:{data.action}",
                data.idempotency_key,
                record,
            )
            return self._copy(record)

    # ---- 预警 / 统计 / 总览 / 档案 ----

    def warnings(self, project_id: str) -> list[SubcontractWarning]:
        with self._lock:
            pd = self._pd(project_id)
            today = self._today()
            warnings: list[SubcontractWarning] = []

            def add(
                wtype: str,
                level: str,
                message: str,
                *,
                party: SubcontractParty | None = None,
                contract: SubcontractContract | None = None,
                source_type: str = "business",
                source_id: str = "",
                source_code: str = "",
                detail: str = "",
            ) -> None:
                warnings.append(
                    SubcontractWarning(
                        id=f"warn_{wtype}_{source_id or len(warnings)}",
                        type=wtype,
                        level=level,  # type: ignore[arg-type]
                        message=message,
                        party_id=party.id if party else (contract.party_id if contract else None),
                        party_code=party.code if party else "",
                        contract_id=contract.id if contract else None,
                        contract_code=contract.code if contract else "",
                        source_type=source_type,
                        source_id=source_id,
                        source_code=source_code,
                        detail=detail,
                    )
                )

            # 资质证照到期
            for cert in pd.certificates.values():
                if cert.verify_status != "verified" or not cert.valid_to:
                    continue
                days = (cert.valid_to - today).days
                if days < 0:
                    add(
                        "certificate_expired",
                        "critical",
                        f"资质证照 {cert.name}（{cert.party_name}）已过期 {-days} 天",
                        source_type="certificate",
                        source_id=cert.id,
                        source_code=cert.code,
                        detail=f"有效期至 {cert.valid_to.isoformat()}",
                    )
                elif days <= CERT_WARNING_DAYS:
                    add(
                        "certificate_expiring",
                        "warning",
                        f"资质证照 {cert.name}（{cert.party_name}）将在 {days} 天后到期",
                        source_type="certificate",
                        source_id=cert.id,
                        source_code=cert.code,
                        detail=f"有效期至 {cert.valid_to.isoformat()}",
                    )

            for contract in pd.contracts.values():
                if contract.status != "active":
                    continue
                party = pd.parties.get(contract.party_id)
                totals = self._build_totals(pd, contract)
                # 合同即将到期 / 工期逾期
                if contract.planned_end:
                    days = (contract.planned_end - today).days
                    if days < 0:
                        add(
                            "contract_overdue",
                            "critical",
                            f"合同 {contract.code} 工期已逾期 {-days} 天",
                            party=party,
                            contract=contract,
                            source_type="contract",
                            source_id=contract.id,
                            source_code=contract.code,
                            detail=f"计划完工 {contract.planned_end.isoformat()}",
                        )
                    elif days <= CONTRACT_EXPIRING_DAYS:
                        add(
                            "contract_expiring",
                            "warning",
                            f"合同 {contract.code} 将在 {days} 天后到期",
                            party=party,
                            contract=contract,
                            source_type="contract",
                            source_id=contract.id,
                            source_code=contract.code,
                        )
                # 金额使用率
                ratio = totals.amount_usage_ratio / Decimal("100")
                if ratio >= AMOUNT_USAGE_WARN_RATIO:
                    add(
                        "contract_amount_usage",
                        "warning" if ratio < 1 else "critical",
                        f"合同 {contract.code} 工程量金额执行率达 {totals.amount_usage_ratio}%",
                        party=party,
                        contract=contract,
                        source_type="contract_totals",
                        source_id=contract.id,
                        source_code=contract.code,
                    )
                # 付款超限
                if totals.payment_usage_ratio >= Decimal("90"):
                    add(
                        "payment_limit",
                        "warning",
                        f"合同 {contract.code} 付款使用率达 {totals.payment_usage_ratio}%",
                        party=party,
                        contract=contract,
                        source_type="contract_totals",
                        source_id=contract.id,
                        source_code=contract.code,
                    )
                # 工程量超合同范围
                over_items = [
                    i for i in pd.items.values() if i.contract_id == contract.id and i.over_contract
                ]
                if over_items:
                    add(
                        "quantity_over_contract",
                        "critical",
                        f"合同 {contract.code} 存在 {len(over_items)} 项清单工程量超合同范围",
                        party=party,
                        contract=contract,
                        source_type="item",
                        source_id=over_items[0].id,
                        source_code=over_items[0].code,
                        detail="；".join(i.code for i in over_items[:5]),
                    )
                # 未进场
                if not self._party_is_on_site(pd, contract.party_id):
                    add(
                        "party_not_on_site",
                        "warning",
                        f"分包单位 {contract.party_name} 未进场或无有效进场记录",
                        party=party,
                        contract=contract,
                        source_type="contract",
                        source_id=contract.id,
                        source_code=contract.code,
                    )
            return sorted(warnings, key=lambda w: (w.level != "critical", w.type, w.id))

    def statistics(self, project_id: str) -> SubcontractStatistics:
        with self._lock:
            pd = self._pd(project_id)
            warns = self.warnings(project_id)
            warn_by_contract: dict[str, int] = {}
            warn_by_party: dict[str, int] = {}
            for w in warns:
                if w.contract_id:
                    warn_by_contract[w.contract_id] = warn_by_contract.get(w.contract_id, 0) + 1
                if w.party_id:
                    warn_by_party[w.party_id] = warn_by_party.get(w.party_id, 0) + 1

            contract_perf: list[ContractPerformance] = []
            for contract in pd.contracts.values():
                totals = self._build_totals(pd, contract)
                planned_qty = sum(
                    (
                        i.effective_quantity
                        for i in pd.items.values()
                        if i.contract_id == contract.id
                    ),
                    Decimal("0"),
                )
                confirmed_qty = sum(
                    (
                        i.confirmed_quantity
                        for i in pd.items.values()
                        if i.contract_id == contract.id
                    ),
                    Decimal("0"),
                )
                qty_ratio = (
                    _round_money(confirmed_qty / planned_qty * Decimal("100"))
                    if planned_qty > 0
                    else Decimal("0")
                )
                evals = [
                    e
                    for e in pd.evaluations.values()
                    if e.contract_id == contract.id and e.status == "finalized"
                ]
                latest = max(evals, key=lambda e: e.created_at).overall_score if evals else None
                quality_count = sum(
                    1
                    for link in pd.issue_links.values()
                    if link.contract_id == contract.id and link.issue_kind == "quality"
                )
                safety_count = sum(
                    1
                    for link in pd.issue_links.values()
                    if link.contract_id == contract.id and link.issue_kind == "safety"
                )
                # 履约率：已完成计量金额/有效合同金额。
                perf_ratio = (
                    _round_money(
                        totals.confirmed_measurement_amount
                        / totals.effective_amount_ex_tax
                        * Decimal("100")
                    )
                    if totals.effective_amount_ex_tax > 0
                    else Decimal("0")
                )
                contract_perf.append(
                    ContractPerformance(
                        contract_id=contract.id,
                        contract_code=contract.code,
                        party_name=contract.party_name,
                        effective_amount=totals.effective_amount_incl_tax,
                        confirmed_measurement_amount=totals.confirmed_measurement_amount,
                        approved_payment_amount=totals.approved_payment_amount,
                        paid_amount=totals.paid_amount,
                        quantity_completion_ratio=qty_ratio,
                        amount_execution_ratio=totals.amount_usage_ratio,
                        performance_ratio=perf_ratio,
                        quality_issue_count=quality_count,
                        safety_issue_count=safety_count,
                        latest_evaluation_score=latest,
                        warning_count=warn_by_contract.get(contract.id, 0),
                    )
                )

            party_perf: list[PartyPerformance] = []
            for party in pd.parties.values():
                contracts = [c for c in pd.contracts.values() if c.party_id == party.id]
                effective = sum(
                    (self._build_totals(pd, c).effective_amount_incl_tax for c in contracts),
                    Decimal("0"),
                )
                confirmed = sum(
                    (self._build_totals(pd, c).confirmed_measurement_amount for c in contracts),
                    Decimal("0"),
                )
                paid = sum((self._build_totals(pd, c).paid_amount for c in contracts), Decimal("0"))
                evals = [
                    e
                    for e in pd.evaluations.values()
                    if e.party_id == party.id and e.status == "finalized"
                ]
                avg = (
                    _round_money(Decimal(sum(e.overall_score for e in evals)) / Decimal(len(evals)))
                    if evals
                    else Decimal("0")
                )
                party_perf.append(
                    PartyPerformance(
                        party_id=party.id,
                        party_code=party.code,
                        party_name=party.name,
                        contract_count=len(contracts),
                        effective_amount=effective,
                        confirmed_measurement_amount=confirmed,
                        paid_amount=paid,
                        average_evaluation_score=avg,
                        evaluation_count=len(evals),
                        warning_count=warn_by_party.get(party.id, 0),
                        current_status=party.status,
                    )
                )

            finalized = [e for e in pd.evaluations.values() if e.status == "finalized"]
            eval_summary: dict[str, str] = {
                "count": str(len(finalized)),
                "average_score": (
                    str(
                        _round_money(
                            Decimal(sum(e.overall_score for e in finalized))
                            / Decimal(len(finalized))
                        )
                    )
                    if finalized
                    else "0"
                ),
                "max_score": str(max((e.overall_score for e in finalized), default=0)),
                "min_score": str(min((e.overall_score for e in finalized), default=0)),
            }
            total_items = len(pd.items)
            confirmed_items = sum(
                1 for i in pd.items.values() if i.confirmed_quantity > 0
            )
            contract_original = sum(
                (c.amount_ex_tax for c in pd.contracts.values()), Decimal("0")
            )
            approved_change = sum(
                (self._build_totals(pd, c).approved_change_amount for c in pd.contracts.values()),
                Decimal("0"),
            )
            contract_effective = sum(
                (
                    self._build_totals(pd, c).effective_amount_incl_tax
                    for c in pd.contracts.values()
                ),
                Decimal("0"),
            )
            confirmed_meas_amount = sum(
                (
                    self._build_totals(pd, c).confirmed_measurement_amount
                    for c in pd.contracts.values()
                ),
                Decimal("0"),
            )
            approved_payment = sum(
                (self._build_totals(pd, c).approved_payment_amount for c in pd.contracts.values()),
                Decimal("0"),
            )
            paid_total = sum(
                (self._build_totals(pd, c).paid_amount for c in pd.contracts.values()),
                Decimal("0"),
            )
            pending_meas = sum(
                1
                for m in pd.measurements.values()
                if m.status in ("submitted", "reviewed", "approved")
            )
            month_label = _today().strftime("%Y-%m")
            return SubcontractStatistics(
                month=month_label,
                contract_summary={
                    "contract_count": str(len(pd.contracts)),
                    "active_contract_count": str(
                        sum(1 for c in pd.contracts.values() if c.status == "active")
                    ),
                    "original_amount": str(_round_money(contract_original)),
                    "approved_change_amount": str(_round_money(approved_change)),
                    "effective_amount": str(_round_money(contract_effective)),
                },
                measurement_summary={
                    "measurement_count": str(len(pd.measurements)),
                    "confirmed_quantity": str(
                        _round_qty(
                            sum((i.confirmed_quantity for i in pd.items.values()), Decimal("0"))
                        )
                    ),
                    "confirmed_amount": str(_round_money(confirmed_meas_amount)),
                    "pending_count": str(pending_meas),
                    "item_count": str(total_items),
                    "confirmed_item_count": str(confirmed_items),
                },
                payment_summary={
                    "payment_count": str(len(pd.payments)),
                    "approved_amount": str(_round_money(approved_payment)),
                    "paid_amount": str(_round_money(paid_total)),
                    "unpaid_amount": str(_round_money(approved_payment - paid_total)),
                },
                contract_performance=sorted(contract_perf, key=lambda c: c.contract_code),
                party_performance=sorted(party_perf, key=lambda p: p.party_code),
                evaluation_summary=eval_summary,
            )

    def overview(self, project_id: str) -> SubcontractOverview:
        with self._lock:
            pd = self._pd(project_id)
            warns = self.warnings(project_id)
            cert_expiring = sum(1 for w in warns if w.type.startswith("certificate_expir"))
            confirmed_qty_total = sum(
                (i.confirmed_quantity for i in pd.items.values()), Decimal("0")
            )
            paid_total = sum(
                (p.amount for p in pd.payments.values() if p.status == "paid"), Decimal("0")
            )
            unpaid_total = sum(
                (p.amount for p in pd.payments.values() if p.status in ("approved", "paid")),
                Decimal("0"),
            ) - paid_total
            return SubcontractOverview(
                party_count=len(pd.parties),
                active_party_count=sum(1 for p in pd.parties.values() if p.status == "active"),
                contract_count=len(pd.contracts),
                active_contract_count=sum(1 for c in pd.contracts.values() if c.status == "active"),
                item_count=len(pd.items),
                measurement_count=len(pd.measurements),
                evaluation_count=len(pd.evaluations),
                on_site_party_count=sum(
                    1 for pid in pd.parties if self._party_is_on_site(pd, pid)
                ),
                entry_count=len(pd.entries),
                exited_party_count=sum(
                    1 for pid in pd.parties if not self._party_is_on_site(pd, pid)
                ),
                confirmed_quantity_total=_round_qty(confirmed_qty_total),
                contract_original_amount=_round_money(
                    sum((c.amount_ex_tax for c in pd.contracts.values()), Decimal("0"))
                ),
                approved_change_amount=_round_money(
                    sum(
                        (c.amount_delta for c in pd.changes.values() if c.status == "approved"),
                        Decimal("0"),
                    )
                ),
                effective_amount=_round_money(
                    sum(
                        (
                            self._build_totals(pd, c).effective_amount_incl_tax
                            for c in pd.contracts.values()
                        ),
                        Decimal("0"),
                    )
                ),
                confirmed_measurement_amount=_round_money(
                    sum(
                        (
                            self._build_totals(pd, c).confirmed_measurement_amount
                            for c in pd.contracts.values()
                        ),
                        Decimal("0"),
                    )
                ),
                approved_payment_amount=_round_money(
                    sum(
                        (
                            self._build_totals(pd, c).approved_payment_amount
                            for c in pd.contracts.values()
                        ),
                        Decimal("0"),
                    )
                ),
                paid_amount=_round_money(paid_total),
                unpaid_amount=_round_money(unpaid_total),
                payable_amount=_round_money(unpaid_total),
                pending_measurement_count=sum(
                    1 for m in pd.measurements.values() if m.status in ("submitted", "reviewed")
                ),
                pending_payment_count=sum(
                    1 for p in pd.payments.values() if p.status in ("submitted", "approved")
                ),
                warning_count=len(warns),
                certificate_expiring_count=cert_expiring,
                quality_issue_count=sum(
                    1 for link in pd.issue_links.values() if link.issue_kind == "quality"
                ),
                safety_issue_count=sum(
                    1 for link in pd.issue_links.values() if link.issue_kind == "safety"
                ),
            )

    def archive(self, project_id: str, party_id: str) -> PartyArchive:
        with self._lock:
            pd = self._pd(project_id)
            party = self._party_or_404(pd, party_id)
            contracts = [c for c in pd.contracts.values() if c.party_id == party_id]
            contract_ids = {c.id for c in contracts}
            warnings = [w for w in self.warnings(project_id) if w.party_id == party_id]
            party_warns = [w for w in warnings if w.party_id == party_id]
            stats = self.statistics(project_id)
            perf = next((p for p in stats.party_performance if p.party_id == party_id), None)
            timeline = [
                e
                for e in pd.events
                if e.operator and self._event_related(pd, e, contract_ids, party_id)
            ]
            return PartyArchive(
                party=self._copy(party),
                contracts=[self._copy(c) for c in sorted(contracts, key=lambda x: x.code)],
                certificates=[
                    self._copy(c) for c in pd.certificates.values() if c.party_id == party_id
                ],
                entries=[self._copy(e) for e in pd.entries.values() if e.party_id == party_id],
                exits=[self._copy(e) for e in pd.exits.values() if e.party_id == party_id],
                evaluations=[
                    self._copy(e) for e in pd.evaluations.values() if e.party_id == party_id
                ],
                warnings=party_warns,
                timeline=sorted(timeline, key=lambda e: e.created_at),
                performance=perf,
            )

    @staticmethod
    def _event_related(
        pd: ProjectSubcontractData, event: StatusEvent, contract_ids: set[str], party_id: str
    ) -> bool:
        """事件是否已确定关联到该分包单位（保守策略：只纳入能明确判定的事件）。"""
        for entry in pd.entries.values():
            if entry.party_id == party_id and event in entry.status_events:
                return True
        for contract in pd.contracts.values():
            if contract.id in contract_ids and event in contract.status_events:
                return True
        return False

    def events(self, project_id: str, *, contract_id: str | None = None) -> list[StatusEvent]:
        with self._lock:
            pd = self._pd(project_id)
            items = list(pd.events)
        if contract_id:
            # 只返回能明确判定关联到该合同的事件。
            contract = pd.contracts.get(contract_id)
            related: list[StatusEvent] = []
            for model in pd.__dict__.values():
                if not isinstance(model, dict):
                    continue
                for obj in model.values():
                    if getattr(obj, "contract_id", None) == contract_id:
                        related.extend(getattr(obj, "status_events", []))
                        related.extend(getattr(obj, "approval_history", []))
                        related.extend(getattr(obj, "verify_events", []))
            for item in related:
                if item not in items:
                    items.append(item)
            _ = contract
            return sorted(items, key=lambda e: e.created_at)
        return sorted(items, key=lambda e: e.created_at)
