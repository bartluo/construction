"""工程计量、结算与支付申请：计量清单、计量申报、现场核实与确认、进度款申请、
预付款、质量保证金、发票登记、结算审核、支付申请与支付登记、统计与预警。

独立 Repository 接口与进程内存实现。数据仅保存在应用进程内，服务重启即丢失；
不连接数据库、不含 ORM 或迁移。所有写入在单把 RLock 内完成：编号生成、状态机
流转、幂等与金额校验先于写入，失败不留下任何部分数据；事件历史一律只追加。

金额与工程量一律使用 Decimal，禁止 float：
- 金额两位小数、工程量三位小数，统一 ROUND_HALF_UP；
- 清单金额 = 工程量 × 合同单价（先乘后舍入）；税额 = 不含税金额 × 税率；
- 本期申请净额 = 本期完成产值 - 预付款扣回 - 质保金扣留 - 其他扣款 + 税额；
- 所有金额由后端计算，前端提交的计算值不被采信。

本模块不执行真实银行支付、不连接银行、不生成回单；支付登记只是内部台账记录，
不代表银行已扣款；发票"核验状态"只是系统内部登记状态，不代表税务认证。
跨模块（项目 / 成本合同 / 分包合同与清单 / 工程变更 / 现场签证 / 工程资料 /
WBS 与施工进度）只通过只读 lookup 读取展示字段，绝不修改上游模块数据。
未批准的变更、未确认的签证不得作为正式结算依据。
"""

from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from itertools import pairwise
from threading import RLock
from typing import Any, Literal, Protocol
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError

# ---------------- 枚举 ----------------
MeasurementStatus = Literal[
    "draft", "submitted", "verifying", "reviewed", "confirmed", "rejected", "withdrawn"
]
SettlementStatus = Literal[
    "draft", "submitted", "reviewing", "reviewed", "approved", "rejected", "withdrawn"
]
PaymentStatus = Literal[
    "draft", "submitted", "reviewed", "approved", "payment_pending", "paid", "rejected", "withdrawn"
]
InvoiceVerifyStatus = Literal["registered", "verified", "mismatch", "rejected"]
RetentionReleaseStatus = Literal["draft", "submitted", "approved", "rejected", "released"]
DeductionKind = Literal[
    "advance_recovery", "quality_retention", "material", "labor", "penalty", "other"
]
DeductionKindSet: tuple[str, ...] = (
    "advance_recovery",
    "quality_retention",
    "material",
    "labor",
    "penalty",
    "other",
)
DEDUCTION_LABELS: dict[str, str] = {
    "advance_recovery": "预付款扣回",
    "quality_retention": "质量保证金扣留",
    "material": "甲供材料扣款",
    "labor": "劳务代付扣款",
    "penalty": "违约金/罚款",
    "other": "其他约定扣款",
}
LinkModule = Literal["change", "visit", "document", "subcontract_item", "wbs", "schedule"]
LINK_MODULE_LABELS: dict[str, str] = {
    "change": "工程变更",
    "visit": "现场签证",
    "document": "工程资料",
    "subcontract_item": "分包合同清单",
    "wbs": "WBS 任务",
    "schedule": "施工计划",
}

# 显式状态机：业务动作只能沿白名单推进。
_MEASUREMENT_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "draft": ("submitted",),
    "submitted": ("verifying", "rejected", "withdrawn"),
    "verifying": ("reviewed", "rejected"),
    "reviewed": ("confirmed", "rejected"),
    "rejected": ("draft",),
    "confirmed": (),
    "withdrawn": ("draft",),
}
_SETTLEMENT_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "draft": ("submitted",),
    "submitted": ("reviewing", "rejected", "withdrawn"),
    "reviewing": ("reviewed", "rejected"),
    "reviewed": ("approved", "rejected"),
    "approved": (),
    "rejected": ("draft",),
    "withdrawn": ("draft",),
}
_PAYMENT_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "draft": ("submitted",),
    "submitted": ("reviewed", "rejected", "withdrawn"),
    "reviewed": ("approved", "rejected"),
    "approved": ("payment_pending", "withdrawn"),
    "payment_pending": ("paid",),
    "paid": (),
    "rejected": ("draft",),
    "withdrawn": ("draft",),
}
_RETENTION_RELEASE_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "draft": ("submitted",),
    "submitted": ("approved", "rejected"),
    "approved": ("released",),
    "rejected": ("draft",),
    "released": (),
}

# 可编辑集合：草稿与退回状态可改原始申请，提交后只能通过状态机动作推进。
_MEASUREMENT_EDITABLE = frozenset({"draft"})
_SETTLEMENT_EDITABLE = frozenset({"draft"})
_PAYMENT_EDITABLE = frozenset({"draft"})
_RETENTION_RELEASE_EDITABLE = frozenset({"draft"})

# 预警阈值
SETTLEMENT_OVERDUE_DAYS = 14
PAYMENT_DUPLICATE_WINDOW_DAYS = 30
INVOICE_DIFF_TOLERANCE = Decimal("0.01")

_TWO_PLACES = Decimal("0.01")
_THREE_PLACES = Decimal("0.001")
_RATE_PLACES = Decimal("0.0001")

CODE_PREFIXES = {
    "item": "MSI",
    "measurement": "MSM",
    "settlement": "MST",
    "advance": "MSA",
    "retention": "MSR",
    "release": "MSL",
    "invoice": "MIN",
    "payment": "MPY",
}


# ---------------- 通用辅助 ----------------
def _now() -> datetime:
    return datetime.now(UTC)


def _today() -> date:
    return datetime.now(UTC).date()


def _contains(value: str, needle: str) -> bool:
    return needle.lower() in value.lower()


def _strip(value: str | None) -> str:
    return (value or "").strip()


def _dec(value: Decimal | str | int | float | None, label: str) -> Decimal:
    """统一转 Decimal；NaN/Infinity/空串视为非法。"""
    if value is None or (isinstance(value, str) and not value.strip()):
        return Decimal("0")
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
        raise BusinessRuleError(f"{label}格式非法") from exc
    if not amount.is_finite():
        raise BusinessRuleError(f"{label}格式非法")
    return amount


def _money(value: Decimal | str | int | float | None) -> Decimal:
    return _dec(value, "金额").quantize(_TWO_PLACES, rounding=ROUND_HALF_UP)


def _qty(value: Decimal | str | int | float | None) -> Decimal:
    return _dec(value, "工程量").quantize(_THREE_PLACES, rounding=ROUND_HALF_UP)


def _rate(value: Decimal | str | int | float | None) -> Decimal:
    return _dec(value, "比例").quantize(_RATE_PLACES, rounding=ROUND_HALF_UP)


def _money_text(value: Decimal) -> str:
    return format(_money(value), "f")


def _qty_text(value: Decimal) -> str:
    return format(_qty(value), "f")


# ---------------- 通用模型 ----------------
class OperationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    operator: str = Field(default="", max_length=100)
    note: str = Field(default="", max_length=1000)
    reason: str = Field(default="", max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=100)


class StatusEvent(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex)
    seq: int = 1
    entity_type: str
    entity_id: str
    action: str
    from_status: str | None = None
    to_status: str
    operator: str = ""
    note: str = ""
    reason: str = ""
    created_at: datetime


class AttachmentInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: str = Field(min_length=1)
    note: str = Field(default="", max_length=500)


class AttachmentRef(BaseModel):
    document_id: str
    document_code: str = ""
    document_name: str = ""
    note: str = ""


class DeductionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: DeductionKind
    amount: Decimal = Field(ge=0, max_digits=16, decimal_places=2)
    basis: str = Field(min_length=1, max_length=200)
    note: str = Field(default="", max_length=500)


class DeductionLine(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex)
    kind: str
    label: str = ""
    amount: Decimal = Decimal("0")
    basis: str = ""
    note: str = ""


class SourceLineInput(BaseModel):
    """正式结算依据：只允许引用已批准变更 / 已确认签证。"""

    model_config = ConfigDict(extra="forbid")

    module: LinkModule
    record_id: str = Field(min_length=1)
    amount: Decimal = Field(ge=0, max_digits=16, decimal_places=2)
    quantity: Decimal = Field(default=Decimal("0"), ge=0, max_digits=16, decimal_places=3)
    note: str = Field(default="", max_length=500)


class SourceLine(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex)
    module: str
    record_id: str
    record_code: str = ""
    record_name: str = ""
    status: str = ""
    amount: Decimal = Decimal("0")
    quantity: Decimal = Decimal("0")
    note: str = ""


# ---------------- 计量清单 ----------------
class MeasurementItemInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=200)
    features: str = Field(default="", max_length=2000)
    unit: str = Field(min_length=1, max_length=20)
    cost_contract_id: str | None = None
    subcontract_contract_id: str | None = None
    subcontract_item_id: str | None = None
    contract_quantity: Decimal = Field(ge=0, max_digits=16, decimal_places=3)
    contract_unit_price: Decimal = Field(ge=0, max_digits=16, decimal_places=2)
    note: str = Field(default="", max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=100)


class MeasurementItemPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=200)
    features: str | None = Field(default=None, max_length=2000)
    unit: str | None = Field(default=None, min_length=1, max_length=20)
    contract_quantity: Decimal | None = Field(default=None, ge=0, max_digits=16, decimal_places=3)
    contract_unit_price: Decimal | None = Field(default=None, ge=0, max_digits=16, decimal_places=2)
    note: str | None = Field(default=None, max_length=1000)


class MeasurementItem(BaseModel):
    id: str
    project_id: str
    code: str
    name: str
    features: str = ""
    unit: str
    cost_contract_id: str | None = None
    cost_contract_code: str = ""
    subcontract_contract_id: str | None = None
    subcontract_contract_code: str = ""
    subcontract_item_id: str | None = None
    subcontract_item_code: str = ""
    contract_quantity: Decimal = Decimal("0")
    contract_unit_price: Decimal = Decimal("0")
    contract_amount: Decimal = Decimal("0")
    cumulative_claimed_quantity: Decimal = Decimal("0")
    cumulative_confirmed_quantity: Decimal = Decimal("0")
    cumulative_claimed_amount: Decimal = Decimal("0")
    cumulative_confirmed_amount: Decimal = Decimal("0")
    remaining_quantity: Decimal = Decimal("0")
    over_contract: bool = False
    note: str = ""
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


# ---------------- 计量申报 ----------------
class ClaimLineInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_id: str = Field(min_length=1)
    location: str = Field(default="", max_length=200)
    claimed_quantity: Decimal = Field(gt=0, max_digits=16, decimal_places=3)
    note: str = Field(default="", max_length=500)


class ClaimLinePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_id: str | None = Field(default=None, min_length=1)
    location: str | None = Field(default=None, max_length=200)
    claimed_quantity: Decimal | None = Field(default=None, gt=0, max_digits=16, decimal_places=3)
    note: str | None = Field(default=None, max_length=500)


class ClaimLine(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex)
    seq: int = 1
    item_id: str
    item_code: str = ""
    item_name: str = ""
    unit: str = ""
    location: str = ""
    contract_quantity: Decimal = Decimal("0")
    contract_unit_price: Decimal = Decimal("0")
    claimed_quantity: Decimal = Decimal("0")
    claimed_amount: Decimal = Decimal("0")
    verified_quantity: Decimal = Decimal("0")
    verified_amount: Decimal = Decimal("0")
    confirmed_quantity: Decimal = Decimal("0")
    confirmed_amount: Decimal = Decimal("0")
    over_contract: bool = False
    note: str = ""


class VerifyLineInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    line_id: str = Field(min_length=1)
    verified_quantity: Decimal = Field(ge=0, max_digits=16, decimal_places=3)
    note: str = Field(default="", max_length=500)


class MeasurementCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    period_start: date
    period_end: date
    claim_date: date | None = None
    subcontract_contract_id: str | None = None
    location: str = Field(default="", max_length=200)
    declarant: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=2000)
    lines: list[ClaimLineInput] = Field(min_length=1)
    attachments: list[AttachmentInput] = Field(default_factory=list)
    note: str = Field(default="", max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=100)

    @model_validator(mode="after")
    def _check_period(self) -> MeasurementCreate:
        if self.period_end < self.period_start:
            raise ValueError("计量周期结束日期不得早于开始日期")
        ids = [line.item_id for line in self.lines]
        if len(ids) != len(set(ids)):
            raise ValueError("同一计量批次不得重复申报同一清单项目")
        return self


class MeasurementPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    period_start: date | None = None
    period_end: date | None = None
    claim_date: date | None = None
    location: str | None = Field(default=None, max_length=200)
    declarant: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=2000)
    lines: list[ClaimLineInput] | None = Field(default=None, min_length=1)
    attachments: list[AttachmentInput] | None = None
    note: str | None = Field(default=None, max_length=1000)


class VerifyInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    verifier: str = Field(min_length=1, max_length=100)
    opinion: str = Field(min_length=1, max_length=2000)
    verified_on: date | None = None
    lines: list[VerifyLineInput] = Field(default_factory=list)
    attachments: list[AttachmentInput] = Field(default_factory=list)
    note: str = Field(default="", max_length=1000)


class ReviewInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reviewer: str = Field(min_length=1, max_length=100)
    opinion: str = Field(min_length=1, max_length=2000)
    reviewed_on: date | None = None
    note: str = Field(default="", max_length=1000)


class MeasurementVersion(BaseModel):
    """提交后的申报快照：修订只追加版本，原始申报数据不被静默覆盖。"""

    version: int = 1
    action: str
    status: str
    declarant: str = ""
    period_start: date
    period_end: date
    lines: list[ClaimLine] = Field(default_factory=list)
    total_claimed_quantity: Decimal = Decimal("0")
    total_claimed_amount: Decimal = Decimal("0")
    created_at: datetime


class VerificationRecord(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex)
    verifier: str
    opinion: str
    verified_on: date
    lines: list[ClaimLine] = Field(default_factory=list)
    total_verified_quantity: Decimal = Decimal("0")
    total_verified_amount: Decimal = Decimal("0")
    attachments: list[AttachmentRef] = Field(default_factory=list)
    note: str = ""
    created_at: datetime


class ReviewRecord(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex)
    reviewer: str
    opinion: str
    reviewed_on: date
    note: str = ""
    created_at: datetime


class Measurement(BaseModel):
    id: str
    project_id: str
    code: str
    batch_no: int = 1
    period_start: date
    period_end: date
    claim_date: date
    subcontract_contract_id: str | None = None
    subcontract_contract_code: str = ""
    location: str = ""
    declarant: str
    description: str = ""
    status: MeasurementStatus = "draft"
    version: int = 1
    lines: list[ClaimLine] = Field(default_factory=list)
    attachments: list[AttachmentRef] = Field(default_factory=list)
    versions: list[MeasurementVersion] = Field(default_factory=list)
    verification: VerificationRecord | None = None
    review: ReviewRecord | None = None
    confirm_operator: str = ""
    confirmed_on: date | None = None
    confirm_opinion: str = ""
    total_claimed_quantity: Decimal = Decimal("0")
    total_claimed_amount: Decimal = Decimal("0")
    total_verified_quantity: Decimal = Decimal("0")
    total_verified_amount: Decimal = Decimal("0")
    total_confirmed_quantity: Decimal = Decimal("0")
    total_confirmed_amount: Decimal = Decimal("0")
    returned_reason: str = ""
    settlement_id: str | None = None
    note: str = ""
    events: list[StatusEvent] = Field(default_factory=list)
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


# ---------------- 预付款 ----------------
class AdvanceInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subcontract_contract_id: str = Field(min_length=1)
    amount: Decimal = Field(gt=0, max_digits=16, decimal_places=2)
    recovery_ratio: Decimal = Field(
        default=Decimal("0"), ge=0, le=1, max_digits=8, decimal_places=4
    )
    recovery_rule: str = Field(default="", max_length=1000)
    paid_on: date | None = None
    note: str = Field(default="", max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=100)


class AdvancePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    recovery_ratio: Decimal | None = Field(default=None, ge=0, le=1, max_digits=8, decimal_places=4)
    recovery_rule: str | None = Field(default=None, max_length=1000)
    paid_on: date | None = None
    note: str | None = Field(default=None, max_length=1000)


class AdvanceRecoveryRecord(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex)
    settlement_id: str
    settlement_code: str = ""
    amount: Decimal = Decimal("0")
    recovered_on: date
    operator: str = ""
    created_at: datetime


class Advance(BaseModel):
    id: str
    project_id: str
    code: str
    subcontract_contract_id: str
    subcontract_contract_code: str = ""
    amount: Decimal = Decimal("0")
    recovered_amount: Decimal = Decimal("0")
    remaining_amount: Decimal = Decimal("0")
    current_period_recovery: Decimal = Decimal("0")
    recovery_ratio: Decimal = Decimal("0")
    recovery_rule: str = ""
    paid_on: date | None = None
    records: list[AdvanceRecoveryRecord] = Field(default_factory=list)
    note: str = ""
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


# ---------------- 质量保证金 ----------------
class RetentionPolicyInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subcontract_contract_id: str = Field(min_length=1)
    ratio: Decimal = Field(gt=0, le=1, max_digits=8, decimal_places=4)
    cap_amount: Decimal = Field(gt=0, max_digits=16, decimal_places=2)
    note: str = Field(default="", max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=100)


class RetentionRetainRecord(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex)
    settlement_id: str
    settlement_code: str = ""
    amount: Decimal = Decimal("0")
    retained_on: date
    operator: str = ""
    created_at: datetime


class ReleaseInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    amount: Decimal = Field(gt=0, max_digits=16, decimal_places=2)
    reason: str = Field(min_length=1, max_length=1000)
    requested_on: date | None = None
    attachments: list[AttachmentInput] = Field(default_factory=list)
    note: str = Field(default="", max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=100)


class RetentionRelease(BaseModel):
    id: str
    project_id: str
    code: str
    policy_id: str
    amount: Decimal = Decimal("0")
    reason: str
    requested_on: date
    status: RetentionReleaseStatus = "draft"
    applicant: str = ""
    reviewer: str = ""
    review_opinion: str = ""
    reviewed_on: date | None = None
    released_on: date | None = None
    release_operator: str = ""
    release_note: str = ""
    attachments: list[AttachmentRef] = Field(default_factory=list)
    note: str = ""
    events: list[StatusEvent] = Field(default_factory=list)
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


class RetentionPolicy(BaseModel):
    id: str
    project_id: str
    code: str
    subcontract_contract_id: str
    subcontract_contract_code: str = ""
    ratio: Decimal = Decimal("0")
    cap_amount: Decimal = Decimal("0")
    cumulative_retained: Decimal = Decimal("0")
    current_period_retained: Decimal = Decimal("0")
    cumulative_released: Decimal = Decimal("0")
    balance: Decimal = Decimal("0")
    retain_records: list[RetentionRetainRecord] = Field(default_factory=list)
    note: str = ""
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


# ---------------- 进度款 / 结算申请 ----------------
class SettlementCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subcontract_contract_id: str = Field(min_length=1)
    period_no: int = Field(ge=1, le=999)
    period_start: date
    period_end: date
    measurement_ids: list[str] = Field(default_factory=list)
    declared_amount: Decimal = Field(default=Decimal("0"), ge=0, max_digits=16, decimal_places=2)
    tax_rate: Decimal | None = Field(default=None, ge=0, le=1, max_digits=8, decimal_places=4)
    advance_recovery_amount: Decimal = Field(
        default=Decimal("0"), ge=0, max_digits=16, decimal_places=2
    )
    retention_amount: Decimal = Field(default=Decimal("0"), ge=0, max_digits=16, decimal_places=2)
    deductions: list[DeductionInput] = Field(default_factory=list)
    sources: list[SourceLineInput] = Field(default_factory=list)
    description: str = Field(default="", max_length=2000)
    attachments: list[AttachmentInput] = Field(default_factory=list)
    note: str = Field(default="", max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=100)

    @model_validator(mode="after")
    def _check(self) -> SettlementCreate:
        if self.period_end < self.period_start:
            raise ValueError("申请期次结束日期不得早于开始日期")
        if len(self.measurement_ids) != len(set(self.measurement_ids)):
            raise ValueError("同一结算申请不得重复关联同一计量批次")
        kinds = [d.kind for d in self.deductions]
        if kinds.count("advance_recovery") > 1 or kinds.count("quality_retention") > 1:
            raise ValueError("预付款扣回与质量保证金扣留各只能有一条")
        return self


class SettlementPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    period_start: date | None = None
    period_end: date | None = None
    measurement_ids: list[str] | None = None
    declared_amount: Decimal | None = Field(default=None, ge=0, max_digits=16, decimal_places=2)
    tax_rate: Decimal | None = Field(default=None, ge=0, le=1, max_digits=8, decimal_places=4)
    advance_recovery_amount: Decimal | None = Field(
        default=None, ge=0, max_digits=16, decimal_places=2
    )
    retention_amount: Decimal | None = Field(default=None, ge=0, max_digits=16, decimal_places=2)
    deductions: list[DeductionInput] | None = None
    sources: list[SourceLineInput] | None = None
    description: str | None = Field(default=None, max_length=2000)
    attachments: list[AttachmentInput] | None = None
    note: str | None = Field(default=None, max_length=1000)


class SettlementApproval(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex)
    stage: str
    operator: str
    opinion: str = ""
    approved_on: date
    created_at: datetime


class SettlementReviewInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    stage: Literal["initial", "review", "approve"]
    operator: str = Field(min_length=1, max_length=100)
    opinion: str = Field(min_length=1, max_length=2000)
    approved_on: date | None = None
    approved_amount: Decimal | None = Field(default=None, ge=0, max_digits=16, decimal_places=2)


class Settlement(BaseModel):
    id: str
    project_id: str
    code: str
    subcontract_contract_id: str
    subcontract_contract_code: str = ""
    subcontract_contract_name: str = ""
    party_name: str = ""
    period_no: int = 1
    period_start: date
    period_end: date
    status: SettlementStatus = "draft"
    measurement_ids: list[str] = Field(default_factory=list)
    measurement_codes: list[str] = Field(default_factory=list)
    sources: list[SourceLine] = Field(default_factory=list)
    declared_amount: Decimal = Decimal("0")
    measured_amount: Decimal = Decimal("0")
    period_output_amount: Decimal = Decimal("0")
    cumulative_output_amount: Decimal = Decimal("0")
    tax_rate: Decimal = Decimal("0")
    tax_amount: Decimal = Decimal("0")
    advance_recovery_amount: Decimal = Decimal("0")
    retention_amount: Decimal = Decimal("0")
    deduction_lines: list[DeductionLine] = Field(default_factory=list)
    other_deduction_amount: Decimal = Decimal("0")
    net_amount: Decimal = Decimal("0")
    approved_amount: Decimal = Decimal("0")
    cumulative_settled_amount: Decimal = Decimal("0")
    contract_amount: Decimal = Decimal("0")
    remaining_contract_amount: Decimal = Decimal("0")
    cumulative_approved_amount: Decimal = Decimal("0")
    cumulative_applied_amount: Decimal = Decimal("0")
    cumulative_paid_amount: Decimal = Decimal("0")
    description: str = ""
    attachments: list[AttachmentRef] = Field(default_factory=list)
    approvals: list[SettlementApproval] = Field(default_factory=list)
    returned_reason: str = ""
    note: str = ""
    events: list[StatusEvent] = Field(default_factory=list)
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


# ---------------- 发票 ----------------
InvoiceType = Literal["vat_special", "vat_normal", "electronic", "other"]


class InvoiceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    invoice_no: str = Field(min_length=1, max_length=50)
    invoice_code: str = Field(default="", max_length=50)
    invoice_type: InvoiceType = "vat_special"
    issued_on: date
    amount_ex_tax: Decimal = Field(gt=0, max_digits=16, decimal_places=2)
    tax_rate: Decimal = Field(ge=0, le=1, max_digits=8, decimal_places=4)
    tax_amount: Decimal | None = Field(default=None, ge=0, max_digits=16, decimal_places=2)
    amount_incl_tax: Decimal | None = Field(default=None, ge=0, max_digits=16, decimal_places=2)
    issuer: str = Field(min_length=1, max_length=200)
    receiver: str = Field(min_length=1, max_length=200)
    settlement_id: str | None = None
    attachments: list[AttachmentInput] = Field(default_factory=list)
    note: str = Field(default="", max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=100)


class InvoiceVerifyInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["verified", "mismatch", "rejected"]
    verifier: str = Field(min_length=1, max_length=100)
    opinion: str = Field(min_length=1, max_length=1000)


class Invoice(BaseModel):
    id: str
    project_id: str
    invoice_no: str
    invoice_code: str = ""
    invoice_type: str = "vat_special"
    issued_on: date
    amount_ex_tax: Decimal = Decimal("0")
    tax_rate: Decimal = Decimal("0")
    tax_amount: Decimal = Decimal("0")
    amount_incl_tax: Decimal = Decimal("0")
    issuer: str
    receiver: str
    settlement_id: str | None = None
    settlement_code: str = ""
    settlement_amount: Decimal = Decimal("0")
    amount_difference: Decimal = Decimal("0")
    verify_status: InvoiceVerifyStatus = "registered"
    verifier: str = ""
    verify_opinion: str = ""
    verified_at: datetime | None = None
    attachments: list[AttachmentRef] = Field(default_factory=list)
    note: str = ""
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


# ---------------- 支付申请 ----------------
class PaymentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    settlement_id: str = Field(min_length=1)
    payee_name: str = Field(min_length=1, max_length=200)
    payee_account_name: str = Field(default="", max_length=200)
    payee_bank: str = Field(default="", max_length=200)
    payee_account_no: str = Field(default="", max_length=64)
    apply_amount: Decimal = Field(gt=0, max_digits=16, decimal_places=2)
    description: str = Field(default="", max_length=2000)
    attachments: list[AttachmentInput] = Field(default_factory=list)
    note: str = Field(default="", max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=100)


class PaymentPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    payee_name: str | None = Field(default=None, min_length=1, max_length=200)
    payee_account_name: str | None = Field(default=None, max_length=200)
    payee_bank: str | None = Field(default=None, max_length=200)
    payee_account_no: str | None = Field(default=None, max_length=64)
    apply_amount: Decimal | None = Field(default=None, gt=0, max_digits=16, decimal_places=2)
    description: str | None = Field(default=None, max_length=2000)
    attachments: list[AttachmentInput] | None = None
    note: str | None = Field(default=None, max_length=1000)


class PaymentReviewInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    stage: Literal["review", "approve"]
    operator: str = Field(min_length=1, max_length=100)
    opinion: str = Field(min_length=1, max_length=2000)
    approved_on: date | None = None
    approved_amount: Decimal | None = Field(default=None, ge=0, max_digits=16, decimal_places=2)


class PaymentRecordInput(BaseModel):
    """人工支付结果登记：必须由人工录入，不代表银行已验证，不执行任何转账。"""

    model_config = ConfigDict(extra="forbid")

    paid_on: date
    operator: str = Field(min_length=1, max_length=100)
    paid_amount: Decimal | None = Field(default=None, gt=0, max_digits=16, decimal_places=2)
    voucher_no: str = Field(default="", max_length=100)
    voucher_attachments: list[AttachmentInput] = Field(default_factory=list)
    note: str = Field(default="", max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=100)

    @model_validator(mode="after")
    def _check(self) -> PaymentRecordInput:
        has_text = self.voucher_no.strip() or len(self.note.strip()) >= 10
        if not self.voucher_attachments and not has_text:
            raise ValueError("支付登记须提供付款凭证或不少于 10 字的说明")
        return self


class PaymentApproval(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex)
    stage: str
    operator: str
    opinion: str = ""
    approved_on: date
    created_at: datetime


class PaymentApplication(BaseModel):
    id: str
    project_id: str
    code: str
    settlement_id: str
    settlement_code: str = ""
    settlement_approved_amount: Decimal = Decimal("0")
    payee_name: str
    payee_account_name: str = ""
    payee_bank: str = ""
    payee_account_no: str = ""
    apply_amount: Decimal = Decimal("0")
    approved_amount: Decimal = Decimal("0")
    status: PaymentStatus = "draft"
    approvals: list[PaymentApproval] = Field(default_factory=list)
    paid_on: date | None = None
    paid_amount: Decimal = Decimal("0")
    paid_operator: str = ""
    voucher_no: str = ""
    voucher_attachments: list[AttachmentRef] = Field(default_factory=list)
    description: str = ""
    attachments: list[AttachmentRef] = Field(default_factory=list)
    returned_reason: str = ""
    note: str = ""
    events: list[StatusEvent] = Field(default_factory=list)
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


# ---------------- 统计与预警 ----------------
class SettlementStatistics(BaseModel):
    project_id: str
    contract_amount: Decimal = Decimal("0")
    cumulative_claimed_quantity: Decimal = Decimal("0")
    cumulative_confirmed_quantity: Decimal = Decimal("0")
    cumulative_claimed_amount: Decimal = Decimal("0")
    cumulative_confirmed_amount: Decimal = Decimal("0")
    cumulative_applied_amount: Decimal = Decimal("0")
    cumulative_approved_amount: Decimal = Decimal("0")
    cumulative_payment_applied_amount: Decimal = Decimal("0")
    cumulative_paid_amount: Decimal = Decimal("0")
    unpaid_balance: Decimal = Decimal("0")
    advance_total_amount: Decimal = Decimal("0")
    advance_recovered_amount: Decimal = Decimal("0")
    advance_balance: Decimal = Decimal("0")
    retention_retained_amount: Decimal = Decimal("0")
    retention_released_amount: Decimal = Decimal("0")
    retention_balance: Decimal = Decimal("0")
    over_contract_item_count: int = 0
    invoice_total_amount: Decimal = Decimal("0")
    invoice_difference_amount: Decimal = Decimal("0")
    item_count: int = 0
    measurement_count: int = 0
    settlement_count: int = 0
    payment_count: int = 0


class SettlementWarning(BaseModel):
    kind: Literal[
        "over_contract",
        "settlement_overdue",
        "invoice_difference",
        "duplicate_payment",
        "measurement_mismatch",
    ]
    level: Literal["low", "medium", "high"] = "medium"
    entity_type: str
    entity_id: str
    code: str = ""
    message: str


# ---------------- Repository 接口 ----------------
class SettlementRepository(Protocol):
    def list_items(
        self,
        project_id: str,
        *,
        keyword: str | None = None,
        contract_id: str | None = None,
        over_contract: bool | None = None,
    ) -> list[MeasurementItem]: ...

    def get_item(self, project_id: str, item_id: str) -> MeasurementItem: ...

    def create_item(self, project_id: str, data: MeasurementItemInput) -> MeasurementItem: ...

    def update_item(
        self, project_id: str, item_id: str, data: MeasurementItemPatch
    ) -> MeasurementItem: ...

    def delete_item(self, project_id: str, item_id: str) -> None: ...

    def list_measurements(
        self,
        project_id: str,
        *,
        status: str | None = None,
        contract_id: str | None = None,
        keyword: str | None = None,
    ) -> list[Measurement]: ...

    def get_measurement(self, project_id: str, measurement_id: str) -> Measurement: ...

    def create_measurement(self, project_id: str, data: MeasurementCreate) -> Measurement: ...

    def update_measurement(
        self, project_id: str, measurement_id: str, data: MeasurementPatch
    ) -> Measurement: ...

    def delete_measurement(self, project_id: str, measurement_id: str) -> None: ...

    def submit_measurement(
        self, project_id: str, measurement_id: str, data: OperationInput
    ) -> Measurement: ...

    def start_verifying(
        self, project_id: str, measurement_id: str, data: OperationInput
    ) -> Measurement: ...

    def verify_measurement(
        self, project_id: str, measurement_id: str, data: VerifyInput
    ) -> Measurement: ...

    def review_measurement(
        self, project_id: str, measurement_id: str, data: ReviewInput
    ) -> Measurement: ...

    def confirm_measurement(
        self, project_id: str, measurement_id: str, data: ReviewInput
    ) -> Measurement: ...

    def reject_measurement(
        self, project_id: str, measurement_id: str, data: OperationInput
    ) -> Measurement: ...

    def withdraw_measurement(
        self, project_id: str, measurement_id: str, data: OperationInput
    ) -> Measurement: ...

    def list_advances(
        self, project_id: str, *, contract_id: str | None = None
    ) -> list[Advance]: ...

    def get_advance(self, project_id: str, advance_id: str) -> Advance: ...

    def create_advance(self, project_id: str, data: AdvanceInput) -> Advance: ...

    def update_advance(self, project_id: str, advance_id: str, data: AdvancePatch) -> Advance: ...

    def list_retentions(
        self, project_id: str, *, contract_id: str | None = None
    ) -> list[RetentionPolicy]: ...

    def get_retention(self, project_id: str, policy_id: str) -> RetentionPolicy: ...

    def create_retention(self, project_id: str, data: RetentionPolicyInput) -> RetentionPolicy: ...

    def list_releases(
        self, project_id: str, *, policy_id: str | None = None
    ) -> list[RetentionRelease]: ...

    def get_release(self, project_id: str, release_id: str) -> RetentionRelease: ...

    def create_release(
        self, project_id: str, policy_id: str, data: ReleaseInput, operator: str = ""
    ) -> RetentionRelease: ...

    def submit_release(
        self, project_id: str, release_id: str, data: OperationInput
    ) -> RetentionRelease: ...

    def review_release(
        self, project_id: str, release_id: str, data: ReviewInput
    ) -> RetentionRelease: ...

    def reject_release(
        self, project_id: str, release_id: str, data: ReviewInput
    ) -> RetentionRelease: ...

    def mark_release_released(
        self, project_id: str, release_id: str, data: OperationInput
    ) -> RetentionRelease: ...

    def list_settlements(
        self,
        project_id: str,
        *,
        status: str | None = None,
        contract_id: str | None = None,
        keyword: str | None = None,
    ) -> list[Settlement]: ...

    def get_settlement(self, project_id: str, settlement_id: str) -> Settlement: ...

    def create_settlement(self, project_id: str, data: SettlementCreate) -> Settlement: ...

    def update_settlement(
        self, project_id: str, settlement_id: str, data: SettlementPatch
    ) -> Settlement: ...

    def delete_settlement(self, project_id: str, settlement_id: str) -> None: ...

    def submit_settlement(
        self, project_id: str, settlement_id: str, data: OperationInput
    ) -> Settlement: ...

    def review_settlement(
        self, project_id: str, settlement_id: str, data: SettlementReviewInput
    ) -> Settlement: ...

    def reject_settlement(
        self, project_id: str, settlement_id: str, data: OperationInput
    ) -> Settlement: ...

    def withdraw_settlement(
        self, project_id: str, settlement_id: str, data: OperationInput
    ) -> Settlement: ...

    def list_invoices(
        self, project_id: str, *, settlement_id: str | None = None
    ) -> list[Invoice]: ...

    def get_invoice(self, project_id: str, invoice_id: str) -> Invoice: ...

    def create_invoice(self, project_id: str, data: InvoiceCreate) -> Invoice: ...

    def verify_invoice(
        self, project_id: str, invoice_id: str, data: InvoiceVerifyInput
    ) -> Invoice: ...

    def delete_invoice(self, project_id: str, invoice_id: str) -> None: ...

    def list_payments(
        self, project_id: str, *, status: str | None = None, settlement_id: str | None = None
    ) -> list[PaymentApplication]: ...

    def get_payment(self, project_id: str, payment_id: str) -> PaymentApplication: ...

    def create_payment(self, project_id: str, data: PaymentCreate) -> PaymentApplication: ...

    def update_payment(
        self, project_id: str, payment_id: str, data: PaymentPatch
    ) -> PaymentApplication: ...

    def delete_payment(self, project_id: str, payment_id: str) -> None: ...

    def submit_payment(
        self, project_id: str, payment_id: str, data: OperationInput
    ) -> PaymentApplication: ...

    def review_payment(
        self, project_id: str, payment_id: str, data: PaymentReviewInput
    ) -> PaymentApplication: ...

    def start_payment(
        self, project_id: str, payment_id: str, data: OperationInput
    ) -> PaymentApplication: ...

    def record_paid(
        self, project_id: str, payment_id: str, data: PaymentRecordInput
    ) -> PaymentApplication: ...

    def reject_payment(
        self, project_id: str, payment_id: str, data: OperationInput
    ) -> PaymentApplication: ...

    def withdraw_payment(
        self, project_id: str, payment_id: str, data: OperationInput
    ) -> PaymentApplication: ...

    def statistics(self, project_id: str) -> SettlementStatistics: ...

    def warnings(self, project_id: str) -> list[SettlementWarning]: ...

    def list_events(
        self, project_id: str, *, entity_type: str | None = None, entity_id: str | None = None
    ) -> list[StatusEvent]: ...


# ---------------- 上游只读查询签名 ----------------
class UpstreamContract(BaseModel):
    """成本合同 / 分包合同的只读视图。"""

    id: str
    code: str
    name: str
    amount: Decimal = Decimal("0")
    party_name: str = ""
    tax_rate: Decimal = Decimal("0")
    retention_ratio: Decimal = Decimal("0")
    advance_amount: Decimal = Decimal("0")


class UpstreamItem(BaseModel):
    """分包合同清单的只读视图。"""

    id: str
    code: str
    name: str
    unit: str = ""
    quantity: Decimal = Decimal("0")
    unit_price: Decimal = Decimal("0")
    contract_id: str = ""
    contract_code: str = ""


class UpstreamRecord(BaseModel):
    id: str
    code: str
    name: str
    status: str = ""


class _ProjectData:
    """单项目数据容器：所有实体均按项目隔离存放。"""

    def __init__(self) -> None:
        self.items: dict[str, MeasurementItem] = {}
        self.measurements: dict[str, Measurement] = {}
        self.advances: dict[str, Advance] = {}
        self.retentions: dict[str, RetentionPolicy] = {}
        self.releases: dict[str, RetentionRelease] = {}
        self.settlements: dict[str, Settlement] = {}
        self.invoices: dict[str, Invoice] = {}
        self.payments: dict[str, PaymentApplication] = {}
        self.events: list[StatusEvent] = []
        self.seq: dict[str, int] = {}
        self.idem: dict[str, Any] = {}
        self.measure_seq: int = 0


class InMemorySettlementRepository:
    """进程内存实现：单把 RLock 保护全部读写，失败不留下部分写入。"""

    def __init__(
        self,
        *,
        clock: Callable[[], datetime] = _now,
        cost_contract_lookup: Callable[[str, str], UpstreamContract | None] | None = None,
        subcontract_contract_lookup: Callable[[str, str], UpstreamContract | None] | None = None,
        subcontract_item_lookup: Callable[[str, str], UpstreamItem | None] | None = None,
        subcontract_items_lookup: Callable[[str, str], list[UpstreamItem]] | None = None,
        change_lookup: Callable[[str, str], UpstreamRecord | None] | None = None,
        visit_lookup: Callable[[str, str], UpstreamRecord | None] | None = None,
        document_lookup: Callable[[str, str], UpstreamRecord | None] | None = None,
        project_exists: Callable[[str], bool] | None = None,
    ) -> None:
        self._lock = RLock()
        self._clock = clock
        self._cost_contract_lookup = cost_contract_lookup
        self._subcontract_contract_lookup = subcontract_contract_lookup
        self._subcontract_item_lookup = subcontract_item_lookup
        self._subcontract_items_lookup = subcontract_items_lookup
        self._change_lookup = change_lookup
        self._visit_lookup = visit_lookup
        self._document_lookup = document_lookup
        self._project_exists = project_exists
        self._projects: dict[str, _ProjectData] = {}

    # ---- 基础辅助 ----
    def _now(self) -> datetime:
        return self._clock()

    def _pd(self, project_id: str) -> _ProjectData:
        if self._project_exists is not None and not self._project_exists(project_id):
            raise NotFoundError("项目不存在")
        return self._projects.setdefault(project_id, _ProjectData())

    @staticmethod
    def _copy(model: Any) -> Any:
        if isinstance(model, BaseModel):
            return model.model_copy(deep=True)
        return deepcopy(model)

    def _next_code(self, pd: _ProjectData, kind: str) -> str:
        seq = pd.seq.get(kind, 0) + 1
        pd.seq[kind] = seq
        return f"{CODE_PREFIXES[kind]}-{seq:04d}"

    def _check_idem(self, pd: _ProjectData, scope: str, key: str | None) -> Any | None:
        if not key:
            return None
        return pd.idem.get(f"{scope}:{key}")

    def _remember(self, pd: _ProjectData, scope: str, key: str | None, value: Any) -> None:
        if key:
            pd.idem[f"{scope}:{key}"] = value

    def _event(
        self,
        pd: _ProjectData,
        *,
        entity_type: str,
        entity_id: str,
        action: str,
        from_status: str | None,
        to_status: str,
        operator: str = "",
        note: str = "",
        reason: str = "",
    ) -> StatusEvent:
        seq = len([e for e in pd.events if e.entity_id == entity_id]) + 1
        event = StatusEvent(
            seq=seq,
            entity_type=entity_type,
            entity_id=entity_id,
            action=action,
            from_status=from_status,
            to_status=to_status,
            operator=operator,
            note=note,
            reason=reason,
            created_at=self._now(),
        )
        pd.events.append(event)
        return event

    @staticmethod
    def _require_transition(
        entity: str, current: str, target: str, transitions: dict[str, tuple[str, ...]]
    ) -> None:
        if target not in transitions.get(current, ()):
            raise ConflictError(f"{entity}当前状态 {current} 不允许变更为 {target}")

    @staticmethod
    def _require_reason(entity: str, reason: str) -> str:
        text = _strip(reason)
        if not text:
            raise BusinessRuleError(f"{entity}必须填写原因或意见")
        return text

    # ---- 上游只读查询 ----
    def _cost_contract(self, project_id: str, contract_id: str | None) -> UpstreamContract | None:
        if not contract_id:
            return None
        if self._cost_contract_lookup is None:
            raise BusinessRuleError("未配置成本合同只读查询，无法校验合同关联")
        contract = self._cost_contract_lookup(project_id, contract_id)
        if contract is None:
            raise NotFoundError(f"成本合同 {contract_id} 不存在或不属于当前项目")
        return contract

    def _sub_contract(self, project_id: str, contract_id: str | None) -> UpstreamContract | None:
        if not contract_id:
            return None
        if self._subcontract_contract_lookup is None:
            raise BusinessRuleError("未配置分包合同只读查询，无法校验合同关联")
        contract = self._subcontract_contract_lookup(project_id, contract_id)
        if contract is None:
            raise NotFoundError(f"分包合同 {contract_id} 不存在或不属于当前项目")
        return contract

    def _sub_item(self, project_id: str, item_id: str | None) -> UpstreamItem | None:
        if not item_id:
            return None
        if self._subcontract_item_lookup is None:
            raise BusinessRuleError("未配置分包清单只读查询，无法校验清单关联")
        item = self._subcontract_item_lookup(project_id, item_id)
        if item is None:
            raise NotFoundError(f"分包合同清单 {item_id} 不存在或不属于当前项目")
        return item

    def _sub_items(self, project_id: str, contract_id: str) -> list[UpstreamItem]:
        if self._subcontract_items_lookup is None:
            return []
        return self._subcontract_items_lookup(project_id, contract_id)

    def _document_refs(self, project_id: str, items: list[AttachmentInput]) -> list[AttachmentRef]:
        if not items:
            return []
        if self._document_lookup is None:
            raise BusinessRuleError("未配置工程资料只读查询，无法校验附件关联")
        seen: set[str] = set()
        refs: list[AttachmentRef] = []
        for item in items:
            if item.document_id in seen:
                raise BusinessRuleError("同一资料不得重复引用")
            seen.add(item.document_id)
            document = self._document_lookup(project_id, item.document_id)
            if document is None:
                raise NotFoundError(f"工程资料 {item.document_id} 不存在或不属于当前项目")
            refs.append(
                AttachmentRef(
                    document_id=document.id,
                    document_code=document.code,
                    document_name=document.name,
                    note=item.note,
                )
            )
        return refs

    def _sources(self, project_id: str, items: list[SourceLineInput]) -> list[SourceLine]:
        """正式结算依据只允许已批准变更 / 已确认签证。"""
        seen: set[tuple[str, str]] = set()
        lines: list[SourceLine] = []
        for item in items:
            key = (item.module, item.record_id)
            if key in seen:
                raise BusinessRuleError("同一变更或签证不得重复计入结算依据")
            seen.add(key)
            if item.module == "change":
                if self._change_lookup is None:
                    raise BusinessRuleError("未配置工程变更只读查询，无法校验结算依据")
                record = self._change_lookup(project_id, item.record_id)
                if record is None:
                    raise NotFoundError(f"工程变更 {item.record_id} 不存在或不属于当前项目")
                if record.status not in {"approved", "implemented", "archived"}:
                    raise BusinessRuleError("未批准的工程变更不得作为正式结算依据")
            elif item.module == "visit":
                if self._visit_lookup is None:
                    raise BusinessRuleError("未配置现场签证只读查询，无法校验结算依据")
                record = self._visit_lookup(project_id, item.record_id)
                if record is None:
                    raise NotFoundError(f"现场签证 {item.record_id} 不存在或不属于当前项目")
                if record.status not in {"approved", "archived"}:
                    raise BusinessRuleError("未确认的现场签证不得作为正式结算依据")
            else:
                raise BusinessRuleError("结算依据仅支持已批准工程变更或已确认现场签证")
            lines.append(
                SourceLine(
                    module=item.module,
                    record_id=record.id,
                    record_code=record.code,
                    record_name=record.name,
                    status=record.status,
                    amount=_money(item.amount),
                    quantity=_qty(item.quantity),
                    note=item.note,
                )
            )
        return lines

    # ---- 通用仓储辅助 ----
    @staticmethod
    def _entity(store: dict[str, Any], entity_id: str, label: str) -> Any:
        try:
            return store[entity_id]
        except KeyError:
            raise NotFoundError(f"{label} {entity_id} 不存在或不属于当前项目") from None

    @staticmethod
    def _require_operator(operator: str, label: str = "操作人") -> str:
        text = _strip(operator)
        if not text:
            raise BusinessRuleError(f"必须填写{label}")
        return text

    @staticmethod
    def _editable(current: str, allowed: frozenset[str], label: str) -> None:
        if current not in allowed:
            raise ConflictError(f"{label}当前状态 {current} 不允许修改")

    def _recompute_item_totals(self, pd: _ProjectData, item_ids: set[str] | None = None) -> None:
        """按当前计量申报重算清单累计量价；驳回与撤回不计入累计。"""
        targets = set(pd.items) if item_ids is None else set(item_ids)
        for item_id in targets:
            item = pd.items.get(item_id)
            if item is None:
                continue
            claimed_qty = Decimal("0")
            claimed_amount = Decimal("0")
            confirmed_qty = Decimal("0")
            confirmed_amount = Decimal("0")
            for measurement in pd.measurements.values():
                if measurement.status in {"rejected", "withdrawn"}:
                    continue
                for line in measurement.lines:
                    if line.item_id != item_id:
                        continue
                    claimed_qty += line.claimed_quantity
                    claimed_amount += line.claimed_amount
                    if measurement.status == "confirmed":
                        confirmed_qty += line.confirmed_quantity
                        confirmed_amount += line.confirmed_amount
            item.cumulative_claimed_quantity = _qty(claimed_qty)
            item.cumulative_claimed_amount = _money(claimed_amount)
            item.cumulative_confirmed_quantity = _qty(confirmed_qty)
            item.cumulative_confirmed_amount = _money(confirmed_amount)
            item.remaining_quantity = _qty(item.contract_quantity - confirmed_qty)
            item.over_contract = (
                confirmed_qty > item.contract_quantity or claimed_qty > item.contract_quantity
            )

    # ---- 计量清单 ----
    def list_items(
        self,
        project_id: str,
        *,
        keyword: str | None = None,
        contract_id: str | None = None,
        over_contract: bool | None = None,
    ) -> list[MeasurementItem]:
        with self._lock:
            pd = self._pd(project_id)
            items = list(pd.items.values())
            if keyword:
                items = [
                    item
                    for item in items
                    if any(
                        _contains(value, keyword)
                        for value in (item.code, item.name, item.features, item.note)
                    )
                ]
            if contract_id:
                items = [
                    item
                    for item in items
                    if item.cost_contract_id == contract_id
                    or item.subcontract_contract_id == contract_id
                ]
            if over_contract is not None:
                items = [item for item in items if item.over_contract is over_contract]
            items.sort(key=lambda item: item.code)
            return [self._copy(item) for item in items]

    def get_item(self, project_id: str, item_id: str) -> MeasurementItem:
        with self._lock:
            pd = self._pd(project_id)
            return self._copy(self._entity(pd.items, item_id, "计量清单"))

    def create_item(self, project_id: str, data: MeasurementItemInput) -> MeasurementItem:
        with self._lock:
            pd = self._pd(project_id)
            cached = self._check_idem(pd, "item", data.idempotency_key)
            if cached is not None:
                return self._copy(cached)
            code = _strip(data.code)
            if not code:
                raise BusinessRuleError("计量清单编码不得为空")
            if any(item.code == code for item in pd.items.values()):
                raise ConflictError(f"计量清单编码 {code} 已存在")
            cost_contract = self._cost_contract(project_id, data.cost_contract_id)
            sub_contract = self._sub_contract(project_id, data.subcontract_contract_id)
            contract_quantity = _qty(data.contract_quantity)
            unit_price = _money(data.contract_unit_price)
            sub_item_code = ""
            if data.subcontract_item_id:
                if not data.subcontract_contract_id:
                    raise BusinessRuleError("关联分包合同清单时须同时指定分包合同")
                upstream = self._sub_item(project_id, data.subcontract_item_id)
                if upstream is None:
                    raise BusinessRuleError("分包合同清单不存在")
                if upstream.contract_id and upstream.contract_id != data.subcontract_contract_id:
                    raise BusinessRuleError("分包合同清单不属于所选分包合同")
                sub_item_code = upstream.code
                if upstream.quantity > 0:
                    contract_quantity = _qty(upstream.quantity)
                if upstream.unit_price > 0:
                    unit_price = _money(upstream.unit_price)
            now = self._now()
            item = MeasurementItem(
                id=uuid4().hex,
                project_id=project_id,
                code=code,
                name=_strip(data.name),
                features=_strip(data.features),
                unit=_strip(data.unit),
                cost_contract_id=cost_contract.id if cost_contract else None,
                cost_contract_code=cost_contract.code if cost_contract else "",
                subcontract_contract_id=sub_contract.id if sub_contract else None,
                subcontract_contract_code=sub_contract.code if sub_contract else "",
                subcontract_item_id=data.subcontract_item_id,
                subcontract_item_code=sub_item_code,
                contract_quantity=contract_quantity,
                contract_unit_price=unit_price,
                contract_amount=_money(contract_quantity * unit_price),
                remaining_quantity=contract_quantity,
                note=_strip(data.note),
                idempotency_key=data.idempotency_key,
                created_at=now,
                updated_at=now,
            )
            pd.items[item.id] = item
            self._remember(pd, "item", data.idempotency_key, item)
            return self._copy(item)

    def update_item(
        self, project_id: str, item_id: str, data: MeasurementItemPatch
    ) -> MeasurementItem:
        with self._lock:
            pd = self._pd(project_id)
            item = self._entity(pd.items, item_id, "计量清单")
            confirmed = Decimal("0")
            for measurement in pd.measurements.values():
                if measurement.status != "confirmed":
                    continue
                confirmed += sum(
                    (
                        line.confirmed_quantity
                        for line in measurement.lines
                        if line.item_id == item_id
                    ),
                    Decimal("0"),
                )
            updates = data.model_dump(exclude_unset=True)
            if "contract_quantity" in updates and updates["contract_quantity"] is not None:
                quantity = _qty(updates["contract_quantity"])
                if quantity < _qty(confirmed):
                    raise BusinessRuleError("合同工程量不得低于已确认工程量")
                item.contract_quantity = quantity
            if "contract_unit_price" in updates and updates["contract_unit_price"] is not None:
                item.contract_unit_price = _money(updates["contract_unit_price"])
            for field in ("name", "features", "unit", "note"):
                if field in updates and updates[field] is not None:
                    setattr(item, field, _strip(updates[field]))
            item.contract_amount = _money(item.contract_quantity * item.contract_unit_price)
            self._recompute_item_totals(pd, {item_id})
            item.updated_at = self._now()
            return self._copy(item)

    def delete_item(self, project_id: str, item_id: str) -> None:
        with self._lock:
            pd = self._pd(project_id)
            self._entity(pd.items, item_id, "计量清单")
            for measurement in pd.measurements.values():
                if any(line.item_id == item_id for line in measurement.lines):
                    raise ConflictError("该清单已被计量申报引用，不得删除")
            del pd.items[item_id]

    # ---- 计量申报 ----
    def _claim_lines(self, pd: _ProjectData, lines: list[ClaimLineInput]) -> list[ClaimLine]:
        seen: set[str] = set()
        built: list[ClaimLine] = []
        for seq, line in enumerate(lines, start=1):
            if line.item_id in seen:
                raise BusinessRuleError("同一计量批次不得重复申报同一清单项目")
            seen.add(line.item_id)
            item = self._entity(pd.items, line.item_id, "计量清单")
            quantity = _qty(line.claimed_quantity)
            built.append(
                ClaimLine(
                    seq=seq,
                    item_id=item.id,
                    item_code=item.code,
                    item_name=item.name,
                    unit=item.unit,
                    contract_quantity=item.contract_quantity,
                    contract_unit_price=item.contract_unit_price,
                    claimed_quantity=quantity,
                    claimed_amount=_money(quantity * item.contract_unit_price),
                    location=_strip(line.location),
                    note=_strip(line.note),
                )
            )
        return built

    @staticmethod
    def _line_totals(lines: list[ClaimLine]) -> tuple[Decimal, Decimal]:
        return (
            _qty(sum((line.claimed_quantity for line in lines), Decimal("0"))),
            _money(sum((line.claimed_amount for line in lines), Decimal("0"))),
        )

    def list_measurements(
        self,
        project_id: str,
        *,
        status: str | None = None,
        contract_id: str | None = None,
        keyword: str | None = None,
    ) -> list[Measurement]:
        with self._lock:
            pd = self._pd(project_id)
            records = list(pd.measurements.values())
            if status:
                records = [record for record in records if record.status == status]
            if contract_id:
                records = [
                    record
                    for record in records
                    if record.subcontract_contract_id == contract_id
                    or any(
                        self._entity(pd.items, line.item_id, "计量清单").subcontract_contract_id
                        == contract_id
                        for line in record.lines
                    )
                ]
            if keyword:
                records = [
                    record
                    for record in records
                    if any(
                        _contains(value, keyword)
                        for value in (
                            record.code,
                            record.location,
                            record.declarant,
                            record.description,
                            record.note,
                        )
                    )
                    or any(_contains(line.item_name, keyword) for line in record.lines)
                ]
            records.sort(key=lambda record: record.batch_no)
            return [self._copy(record) for record in records]

    def get_measurement(self, project_id: str, measurement_id: str) -> Measurement:
        with self._lock:
            pd = self._pd(project_id)
            return self._copy(self._entity(pd.measurements, measurement_id, "计量申报"))

    def create_measurement(self, project_id: str, data: MeasurementCreate) -> Measurement:
        with self._lock:
            pd = self._pd(project_id)
            cached = self._check_idem(pd, "measurement", data.idempotency_key)
            if cached is not None:
                return self._copy(cached)
            lines = self._claim_lines(pd, data.lines)
            total_qty, total_amount = self._line_totals(lines)
            contract = self._sub_contract(project_id, data.subcontract_contract_id)
            attachments = self._document_refs(project_id, data.attachments)
            pd.measure_seq += 1
            now = self._now()
            measurement = Measurement(
                id=uuid4().hex,
                project_id=project_id,
                code=self._next_code(pd, "measurement"),
                batch_no=pd.measure_seq,
                period_start=data.period_start,
                period_end=data.period_end,
                claim_date=data.claim_date or data.period_end,
                subcontract_contract_id=contract.id if contract else None,
                subcontract_contract_code=contract.code if contract else "",
                location=_strip(data.location),
                declarant=_strip(data.declarant),
                description=_strip(data.description),
                lines=lines,
                attachments=attachments,
                total_claimed_quantity=total_qty,
                total_claimed_amount=total_amount,
                note=_strip(data.note),
                idempotency_key=data.idempotency_key,
                created_at=now,
                updated_at=now,
            )
            pd.measurements[measurement.id] = measurement
            self._event(
                pd,
                entity_type="measurement",
                entity_id=measurement.id,
                action="create",
                from_status=None,
                to_status="draft",
                operator=measurement.declarant,
                note="创建计量申报",
            )
            self._recompute_item_totals(pd, {line.item_id for line in lines})
            self._remember(pd, "measurement", data.idempotency_key, measurement)
            return self._copy(measurement)

    def update_measurement(
        self, project_id: str, measurement_id: str, data: MeasurementPatch
    ) -> Measurement:
        with self._lock:
            pd = self._pd(project_id)
            measurement = self._entity(pd.measurements, measurement_id, "计量申报")
            self._editable(measurement.status, _MEASUREMENT_EDITABLE, "计量申报")
            updates = data.model_dump(exclude_unset=True)
            period_start = updates.get("period_start") or measurement.period_start
            period_end = updates.get("period_end") or measurement.period_end
            if period_end < period_start:
                raise BusinessRuleError("计量周期结束日期不得早于开始日期")
            if "lines" in updates and updates["lines"] is not None:
                lines = self._claim_lines(pd, updates["lines"])
                measurement.lines = lines
                measurement.total_claimed_quantity, measurement.total_claimed_amount = (
                    self._line_totals(lines)
                )
            if "attachments" in updates and updates["attachments"] is not None:
                measurement.attachments = self._document_refs(project_id, updates["attachments"])
            for field in (
                "period_start",
                "period_end",
                "claim_date",
                "location",
                "description",
                "note",
            ):
                if field in updates:
                    setattr(measurement, field, updates[field])
            if "declarant" in updates and updates["declarant"] is not None:
                measurement.declarant = _strip(updates["declarant"])
            measurement.updated_at = self._now()
            self._recompute_item_totals(pd, {line.item_id for line in measurement.lines})
            return self._copy(measurement)

    def delete_measurement(self, project_id: str, measurement_id: str) -> None:
        with self._lock:
            pd = self._pd(project_id)
            measurement = self._entity(pd.measurements, measurement_id, "计量申报")
            self._editable(measurement.status, _MEASUREMENT_EDITABLE, "计量申报")
            for settlement in pd.settlements.values():
                if measurement_id in settlement.measurement_ids:
                    raise ConflictError("该计量批次已被结算申请引用，不得删除")
            item_ids = {line.item_id for line in measurement.lines}
            del pd.measurements[measurement_id]
            self._recompute_item_totals(pd, item_ids)

    def _snapshot(self, measurement: Measurement, action: str, status: str) -> MeasurementVersion:
        return MeasurementVersion(
            version=measurement.version,
            action=action,
            status=status,
            declarant=measurement.declarant,
            period_start=measurement.period_start,
            period_end=measurement.period_end,
            lines=self._copy(measurement.lines),
            total_claimed_quantity=measurement.total_claimed_quantity,
            total_claimed_amount=measurement.total_claimed_amount,
            created_at=self._now(),
        )

    def _require_complete_verification(
        self, measurement: Measurement, action: str
    ) -> VerificationRecord:
        """校验现场核实记录完整且有效；所有检查均不修改实体。"""
        record = measurement.verification
        if record is None:
            raise BusinessRuleError(f"未完成现场核实，不得{action}")
        current_lines = {line.id: line for line in measurement.lines}
        seen: set[str] = set()
        computed_quantity = Decimal("0")
        computed_amount = Decimal("0")
        for verified_line in record.lines:
            if verified_line.id in seen:
                raise BusinessRuleError("现场核实记录不得重复提交同一计量行")
            seen.add(verified_line.id)
            current_line = current_lines.get(verified_line.id)
            if current_line is None:
                raise BusinessRuleError("现场核实记录包含不属于当前计量申报的计量行")
            quantity = _qty(verified_line.verified_quantity)
            if quantity < 0:
                raise BusinessRuleError("核实数量不得为负数")
            expected_amount = _money(quantity * current_line.contract_unit_price)
            if _money(verified_line.verified_amount) != expected_amount:
                raise BusinessRuleError("现场核实金额与合同单价不一致")
            if (
                current_line.verified_quantity != quantity
                or current_line.verified_amount != expected_amount
            ):
                raise BusinessRuleError("现场核实记录与计量行不一致")
            computed_quantity += quantity
            computed_amount += expected_amount
        missing = [line.id for line in measurement.lines if line.id not in seen]
        if missing:
            raise BusinessRuleError(f"现场核实记录未覆盖全部计量行，缺少 {len(missing)} 行")
        if record.total_verified_quantity != _qty(computed_quantity):
            raise BusinessRuleError("现场核实记录数量合计不一致")
        if record.total_verified_amount != _money(computed_amount):
            raise BusinessRuleError("现场核实记录金额合计不一致")
        return record

    def _transition_measurement(
        self,
        pd: _ProjectData,
        measurement: Measurement,
        *,
        target: str,
        action: str,
        data: OperationInput,
    ) -> None:
        self._require_operator(data.operator)
        self._require_transition("计量申报", measurement.status, target, _MEASUREMENT_TRANSITIONS)
        from_status = measurement.status
        measurement.status = target  # type: ignore[assignment]
        measurement.updated_at = self._now()
        self._event(
            pd,
            entity_type="measurement",
            entity_id=measurement.id,
            action=action,
            from_status=from_status,
            to_status=target,
            operator=_strip(data.operator),
            note=_strip(data.note),
            reason=_strip(data.reason),
        )

    def submit_measurement(
        self, project_id: str, measurement_id: str, data: OperationInput
    ) -> Measurement:
        with self._lock:
            pd = self._pd(project_id)
            measurement = self._entity(pd.measurements, measurement_id, "计量申报")
            if not measurement.lines:
                raise BusinessRuleError("计量申报至少须包含一条清单")
            measurement.versions.append(self._snapshot(measurement, "submit", "submitted"))
            self._transition_measurement(
                pd, measurement, target="submitted", action="submit", data=data
            )
            return self._copy(measurement)

    def start_verifying(
        self, project_id: str, measurement_id: str, data: OperationInput
    ) -> Measurement:
        with self._lock:
            pd = self._pd(project_id)
            measurement = self._entity(pd.measurements, measurement_id, "计量申报")
            self._transition_measurement(
                pd, measurement, target="verifying", action="start_verifying", data=data
            )
            return self._copy(measurement)

    def verify_measurement(
        self, project_id: str, measurement_id: str, data: VerifyInput
    ) -> Measurement:
        with self._lock:
            pd = self._pd(project_id)
            measurement = self._entity(pd.measurements, measurement_id, "计量申报")
            if measurement.status != "verifying":
                raise ConflictError("仅现场核实中的计量申报可登记核实记录")
            operator = self._require_operator(data.verifier, "核实人")
            line_map = {line.id: line for line in measurement.lines}
            seen: set[str] = set()
            prepared: dict[str, tuple[Decimal, str]] = {}
            for item in data.lines:
                if item.line_id in seen:
                    raise BusinessRuleError("同一计量行不得重复核实")
                seen.add(item.line_id)
                if item.line_id not in line_map:
                    raise NotFoundError(f"计量行 {item.line_id} 不存在")
                quantity = _qty(item.verified_quantity)
                if quantity < 0:
                    raise BusinessRuleError("核实数量不得为负数")
                prepared[item.line_id] = (quantity, _strip(item.note))
            missing = [line.id for line in measurement.lines if line.id not in seen]
            if missing:
                raise BusinessRuleError(f"现场核实必须覆盖全部计量行，缺少 {len(missing)} 行")
            verified_lines = self._copy(measurement.lines)
            for line in verified_lines:
                quantity, note = prepared[line.id]
                line.verified_quantity = quantity
                line.verified_amount = _money(quantity * line.contract_unit_price)
                if note:
                    line.note = note
            attachments = self._document_refs(project_id, data.attachments)
            record = VerificationRecord(
                verifier=operator,
                opinion=_strip(data.opinion),
                verified_on=data.verified_on or _today(),
                lines=self._copy(verified_lines),
                total_verified_quantity=_qty(
                    sum((line.verified_quantity for line in verified_lines), Decimal("0"))
                ),
                total_verified_amount=_money(
                    sum((line.verified_amount for line in verified_lines), Decimal("0"))
                ),
                attachments=attachments,
                note=_strip(data.note),
                created_at=self._now(),
            )
            measurement.lines = verified_lines
            measurement.verification = record
            measurement.total_verified_quantity = record.total_verified_quantity
            measurement.total_verified_amount = record.total_verified_amount
            measurement.updated_at = self._now()
            self._event(
                pd,
                entity_type="measurement",
                entity_id=measurement.id,
                action="verify",
                from_status="verifying",
                to_status="verifying",
                operator=operator,
                note=_strip(data.note),
            )
            return self._copy(measurement)

    def review_measurement(
        self, project_id: str, measurement_id: str, data: ReviewInput
    ) -> Measurement:
        with self._lock:
            pd = self._pd(project_id)
            measurement = self._entity(pd.measurements, measurement_id, "计量申报")
            operator = self._require_operator(data.reviewer, "审核人")
            opinion = self._require_reason("计量审核意见", data.opinion)
            self._require_transition(
                "计量申报", measurement.status, "reviewed", _MEASUREMENT_TRANSITIONS
            )
            self._require_complete_verification(measurement, "进入复核")
            from_status = measurement.status
            record = ReviewRecord(
                reviewer=operator,
                opinion=opinion,
                reviewed_on=data.reviewed_on or _today(),
                note=_strip(data.note),
                created_at=self._now(),
            )
            measurement.review = record
            measurement.status = "reviewed"
            measurement.updated_at = self._now()
            self._event(
                pd,
                entity_type="measurement",
                entity_id=measurement.id,
                action="review",
                from_status=from_status,
                to_status="reviewed",
                operator=operator,
                note=_strip(data.note),
            )
            return self._copy(measurement)

    def confirm_measurement(
        self, project_id: str, measurement_id: str, data: ReviewInput
    ) -> Measurement:
        with self._lock:
            pd = self._pd(project_id)
            measurement = self._entity(pd.measurements, measurement_id, "计量申报")
            operator = self._require_operator(data.reviewer, "确认人")
            opinion = self._require_reason("计量确认意见", data.opinion)
            self._require_transition(
                "计量申报", measurement.status, "confirmed", _MEASUREMENT_TRANSITIONS
            )
            verification = self._require_complete_verification(measurement, "确认工程量")
            verified_quantities = {line.id: line.verified_quantity for line in verification.lines}
            confirmed_lines = self._copy(measurement.lines)
            for line in confirmed_lines:
                quantity = _qty(verified_quantities[line.id])
                line.confirmed_quantity = quantity
                line.confirmed_amount = _money(quantity * line.contract_unit_price)
            measurement.lines = confirmed_lines
            measurement.total_confirmed_quantity = _qty(
                sum((line.confirmed_quantity for line in confirmed_lines), Decimal("0"))
            )
            measurement.total_confirmed_amount = _money(
                sum((line.confirmed_amount for line in confirmed_lines), Decimal("0"))
            )
            measurement.confirm_operator = operator
            measurement.confirmed_on = data.reviewed_on or _today()
            measurement.confirm_opinion = opinion
            measurement.status = "confirmed"
            measurement.updated_at = self._now()
            self._event(
                pd,
                entity_type="measurement",
                entity_id=measurement.id,
                action="confirm",
                from_status="reviewed",
                to_status="confirmed",
                operator=operator,
                note=_strip(data.note),
            )
            self._recompute_item_totals(pd, {line.item_id for line in measurement.lines})
            return self._copy(measurement)

    def reject_measurement(
        self, project_id: str, measurement_id: str, data: OperationInput
    ) -> Measurement:
        with self._lock:
            pd = self._pd(project_id)
            measurement = self._entity(pd.measurements, measurement_id, "计量申报")
            operator = self._require_operator(data.operator)
            reason = self._require_reason("计量申报驳回原因", data.reason)
            self._require_transition(
                "计量申报", measurement.status, "rejected", _MEASUREMENT_TRANSITIONS
            )
            from_status = measurement.status
            measurement.status = "rejected"
            measurement.returned_reason = reason
            measurement.updated_at = self._now()
            self._event(
                pd,
                entity_type="measurement",
                entity_id=measurement.id,
                action="reject",
                from_status=from_status,
                to_status="rejected",
                operator=operator,
                note=_strip(data.note),
                reason=reason,
            )
            self._recompute_item_totals(pd, {line.item_id for line in measurement.lines})
            return self._copy(measurement)

    def withdraw_measurement(
        self, project_id: str, measurement_id: str, data: OperationInput
    ) -> Measurement:
        with self._lock:
            pd = self._pd(project_id)
            measurement = self._entity(pd.measurements, measurement_id, "计量申报")
            operator = self._require_operator(data.operator)
            self._require_transition(
                "计量申报", measurement.status, "withdrawn", _MEASUREMENT_TRANSITIONS
            )
            from_status = measurement.status
            measurement.status = "withdrawn"
            measurement.returned_reason = _strip(data.reason) or "申报人主动撤回"
            measurement.updated_at = self._now()
            self._event(
                pd,
                entity_type="measurement",
                entity_id=measurement.id,
                action="withdraw",
                from_status=from_status,
                to_status="withdrawn",
                operator=operator,
                note=_strip(data.note),
                reason=measurement.returned_reason,
            )
            self._recompute_item_totals(pd, {line.item_id for line in measurement.lines})
            return self._copy(measurement)

    # ---- 预付款 ----
    def list_advances(self, project_id: str, *, contract_id: str | None = None) -> list[Advance]:
        with self._lock:
            pd = self._pd(project_id)
            records = list(pd.advances.values())
            if contract_id:
                records = [
                    record for record in records if record.subcontract_contract_id == contract_id
                ]
            records.sort(key=lambda record: record.code)
            return [self._copy(record) for record in records]

    def get_advance(self, project_id: str, advance_id: str) -> Advance:
        with self._lock:
            pd = self._pd(project_id)
            return self._copy(self._entity(pd.advances, advance_id, "预付款"))

    def create_advance(self, project_id: str, data: AdvanceInput) -> Advance:
        with self._lock:
            pd = self._pd(project_id)
            cached = self._check_idem(pd, "advance", data.idempotency_key)
            if cached is not None:
                return self._copy(cached)
            contract = self._sub_contract(project_id, data.subcontract_contract_id)
            if contract is None:
                raise BusinessRuleError("预付款必须关联分包合同")
            if any(
                record.subcontract_contract_id == contract.id for record in pd.advances.values()
            ):
                raise ConflictError("同一分包合同只能登记一笔预付款")
            amount = _money(data.amount)
            now = self._now()
            advance = Advance(
                id=uuid4().hex,
                project_id=project_id,
                code=self._next_code(pd, "advance"),
                subcontract_contract_id=contract.id,
                subcontract_contract_code=contract.code,
                amount=amount,
                remaining_amount=amount,
                recovery_ratio=_rate(data.recovery_ratio),
                recovery_rule=_strip(data.recovery_rule),
                paid_on=data.paid_on,
                note=_strip(data.note),
                idempotency_key=data.idempotency_key,
                created_at=now,
                updated_at=now,
            )
            pd.advances[advance.id] = advance
            self._event(
                pd,
                entity_type="advance",
                entity_id=advance.id,
                action="create",
                from_status=None,
                to_status="registered",
                note="登记预付款",
            )
            self._remember(pd, "advance", data.idempotency_key, advance)
            return self._copy(advance)

    def update_advance(self, project_id: str, advance_id: str, data: AdvancePatch) -> Advance:
        with self._lock:
            pd = self._pd(project_id)
            advance = self._entity(pd.advances, advance_id, "预付款")
            if advance.records:
                raise ConflictError("已发生扣回的预付款不得修改")
            updates = data.model_dump(exclude_unset=True)
            if "recovery_ratio" in updates and updates["recovery_ratio"] is not None:
                advance.recovery_ratio = _rate(updates["recovery_ratio"])
            for field in ("recovery_rule", "paid_on", "note"):
                if field in updates:
                    setattr(advance, field, updates[field])
            advance.updated_at = self._now()
            return self._copy(advance)

    # ---- 质量保证金 ----
    def list_retentions(
        self, project_id: str, *, contract_id: str | None = None
    ) -> list[RetentionPolicy]:
        with self._lock:
            pd = self._pd(project_id)
            records = list(pd.retentions.values())
            if contract_id:
                records = [
                    record for record in records if record.subcontract_contract_id == contract_id
                ]
            records.sort(key=lambda record: record.code)
            return [self._copy(record) for record in records]

    def get_retention(self, project_id: str, policy_id: str) -> RetentionPolicy:
        with self._lock:
            pd = self._pd(project_id)
            return self._copy(self._entity(pd.retentions, policy_id, "质量保证金政策"))

    def create_retention(self, project_id: str, data: RetentionPolicyInput) -> RetentionPolicy:
        with self._lock:
            pd = self._pd(project_id)
            cached = self._check_idem(pd, "retention", data.idempotency_key)
            if cached is not None:
                return self._copy(cached)
            contract = self._sub_contract(project_id, data.subcontract_contract_id)
            if contract is None:
                raise BusinessRuleError("质量保证金政策必须关联分包合同")
            if any(
                record.subcontract_contract_id == contract.id for record in pd.retentions.values()
            ):
                raise ConflictError("同一分包合同已存在质量保证金政策")
            cap_amount = _money(data.cap_amount)
            now = self._now()
            policy = RetentionPolicy(
                id=uuid4().hex,
                project_id=project_id,
                code=self._next_code(pd, "retention"),
                subcontract_contract_id=contract.id,
                subcontract_contract_code=contract.code,
                ratio=_rate(data.ratio),
                cap_amount=cap_amount,
                balance=cap_amount,
                note=_strip(data.note),
                idempotency_key=data.idempotency_key,
                created_at=now,
                updated_at=now,
            )
            pd.retentions[policy.id] = policy
            self._event(
                pd,
                entity_type="retention",
                entity_id=policy.id,
                action="create",
                from_status=None,
                to_status="registered",
                note="登记质量保证金政策",
            )
            self._remember(pd, "retention", data.idempotency_key, policy)
            return self._copy(policy)

    def list_releases(
        self, project_id: str, *, policy_id: str | None = None
    ) -> list[RetentionRelease]:
        with self._lock:
            pd = self._pd(project_id)
            records = list(pd.releases.values())
            if policy_id:
                records = [record for record in records if record.policy_id == policy_id]
            records.sort(key=lambda record: record.code)
            return [self._copy(record) for record in records]

    def get_release(self, project_id: str, release_id: str) -> RetentionRelease:
        with self._lock:
            pd = self._pd(project_id)
            return self._copy(self._entity(pd.releases, release_id, "保证金返还申请"))

    def create_release(
        self, project_id: str, policy_id: str, data: ReleaseInput, operator: str = ""
    ) -> RetentionRelease:
        with self._lock:
            pd = self._pd(project_id)
            cached = self._check_idem(pd, "release", data.idempotency_key)
            if cached is not None:
                return self._copy(cached)
            policy = self._entity(pd.retentions, policy_id, "质量保证金政策")
            amount = _money(data.amount)
            if amount > policy.balance:
                raise BusinessRuleError("返还金额不得超过质量保证金余额")
            now = self._now()
            release = RetentionRelease(
                id=uuid4().hex,
                project_id=project_id,
                code=self._next_code(pd, "release"),
                policy_id=policy.id,
                amount=amount,
                reason=_strip(data.reason),
                requested_on=data.requested_on or _today(),
                applicant=_strip(operator),
                attachments=self._document_refs(project_id, data.attachments),
                note=_strip(data.note),
                idempotency_key=data.idempotency_key,
                created_at=now,
                updated_at=now,
            )
            pd.releases[release.id] = release
            self._event(
                pd,
                entity_type="release",
                entity_id=release.id,
                action="create",
                from_status=None,
                to_status="draft",
                operator=_strip(operator),
                note="创建保证金返还申请",
            )
            self._remember(pd, "release", data.idempotency_key, release)
            return self._copy(release)

    def _transition_release(
        self,
        pd: _ProjectData,
        release: RetentionRelease,
        *,
        target: str,
        action: str,
        operator: str,
        note: str = "",
        reason: str = "",
    ) -> None:
        self._require_operator(operator)
        self._require_transition(
            "保证金返还申请", release.status, target, _RETENTION_RELEASE_TRANSITIONS
        )
        from_status = release.status
        release.status = target  # type: ignore[assignment]
        release.updated_at = self._now()
        self._event(
            pd,
            entity_type="release",
            entity_id=release.id,
            action=action,
            from_status=from_status,
            to_status=target,
            operator=_strip(operator),
            note=_strip(note),
            reason=_strip(reason),
        )

    def submit_release(
        self, project_id: str, release_id: str, data: OperationInput
    ) -> RetentionRelease:
        with self._lock:
            pd = self._pd(project_id)
            release = self._entity(pd.releases, release_id, "保证金返还申请")
            self._transition_release(
                pd,
                release,
                target="submitted",
                action="submit",
                operator=data.operator,
                note=data.note,
            )
            return self._copy(release)

    def review_release(
        self, project_id: str, release_id: str, data: ReviewInput
    ) -> RetentionRelease:
        with self._lock:
            pd = self._pd(project_id)
            release = self._entity(pd.releases, release_id, "保证金返还申请")
            operator = self._require_operator(data.reviewer, "审核人")
            opinion = self._require_reason("返还审核意见", data.opinion)
            self._transition_release(
                pd,
                release,
                target="approved",
                action="review",
                operator=operator,
                note=data.note,
            )
            release.reviewer = operator
            release.review_opinion = opinion
            release.reviewed_on = data.reviewed_on or _today()
            return self._copy(release)

    def reject_release(
        self, project_id: str, release_id: str, data: ReviewInput
    ) -> RetentionRelease:
        with self._lock:
            pd = self._pd(project_id)
            release = self._entity(pd.releases, release_id, "保证金返还申请")
            operator = self._require_operator(data.reviewer, "审核人")
            reason = self._require_reason("返还驳回原因", data.opinion)
            self._transition_release(
                pd,
                release,
                target="rejected",
                action="reject",
                operator=operator,
                note=data.note,
                reason=reason,
            )
            return self._copy(release)

    def mark_release_released(
        self, project_id: str, release_id: str, data: OperationInput
    ) -> RetentionRelease:
        with self._lock:
            pd = self._pd(project_id)
            release = self._entity(pd.releases, release_id, "保证金返还申请")
            operator = self._require_operator(data.operator)
            policy = self._entity(pd.retentions, release.policy_id, "质量保证金政策")
            if release.amount > policy.balance:
                raise BusinessRuleError("返还金额超过质量保证金余额")
            self._transition_release(
                pd,
                release,
                target="released",
                action="release",
                operator=operator,
                note=data.note,
                reason=data.reason,
            )
            release.released_on = self._now().date()
            release.release_operator = operator
            release.release_note = _strip(data.note)
            policy.cumulative_released = _money(policy.cumulative_released + release.amount)
            policy.balance = _money(policy.balance - release.amount)
            policy.updated_at = self._now()
            return self._copy(release)

    # ---- 进度款 / 结算申请 ----
    @staticmethod
    def _find_advance(pd: _ProjectData, contract_id: str) -> Advance | None:
        return next(
            (item for item in pd.advances.values() if item.subcontract_contract_id == contract_id),
            None,
        )

    @staticmethod
    def _find_retention(pd: _ProjectData, contract_id: str) -> RetentionPolicy | None:
        return next(
            (
                item
                for item in pd.retentions.values()
                if item.subcontract_contract_id == contract_id
            ),
            None,
        )

    def _build_deductions(self, data: DeductionInput | list[DeductionInput]) -> list[DeductionLine]:
        items = data if isinstance(data, list) else [data]
        return [
            DeductionLine(
                kind=item.kind,
                label=DEDUCTION_LABELS.get(item.kind, item.kind),
                amount=_money(item.amount),
                basis=_strip(item.basis),
                note=_strip(item.note),
            )
            for item in items
            if item.kind not in {"advance_recovery", "quality_retention"}
        ]

    def _settlement_calc(
        self,
        pd: _ProjectData,
        contract: UpstreamContract,
        *,
        measurement_ids: list[str],
        sources: list[SourceLine],
        declared_amount: Decimal,
        tax_rate: Decimal | None,
        advance_amount: Decimal,
        retention_amount: Decimal,
        deductions: list[DeductionInput],
    ) -> dict[str, Any]:
        measured_amount = Decimal("0")
        for measurement_id in measurement_ids:
            measurement = self._entity(pd.measurements, measurement_id, "计量申报")
            if measurement.status != "confirmed":
                raise BusinessRuleError("只有已确认的计量批次可计入正式结算")
            if (
                measurement.subcontract_contract_id
                and measurement.subcontract_contract_id != contract.id
            ):
                raise BusinessRuleError("计量批次所属分包合同与结算申请不一致")
            measured_amount += measurement.total_confirmed_amount
        source_amount = sum((line.amount for line in sources), Decimal("0"))
        output_amount = (
            _money(declared_amount) + _money(source_amount)
            if _money(declared_amount) > 0
            else _money(measured_amount) + _money(source_amount)
        )
        effective_tax_rate = _rate(tax_rate if tax_rate is not None else contract.tax_rate)
        tax_amount = _money(output_amount * effective_tax_rate)
        deduction_lines = self._build_deductions(deductions)
        other_deduction = _money(sum((line.amount for line in deduction_lines), Decimal("0")))
        advance = _money(advance_amount)
        retention = _money(retention_amount)
        net_amount = _money(output_amount - advance - retention - other_deduction + tax_amount)
        return {
            "measured_amount": _money(measured_amount),
            "period_output_amount": output_amount,
            "tax_rate": effective_tax_rate,
            "tax_amount": tax_amount,
            "advance_recovery_amount": advance,
            "retention_amount": retention,
            "deduction_lines": deduction_lines,
            "other_deduction_amount": other_deduction,
            "net_amount": net_amount,
        }

    def _validate_advance_retention(
        self,
        pd: _ProjectData,
        contract_id: str,
        *,
        advance_amount: Decimal,
        retention_amount: Decimal,
    ) -> None:
        advance = _money(advance_amount)
        retention = _money(retention_amount)
        if advance > 0:
            record = self._find_advance(pd, contract_id)
            if record is None:
                raise BusinessRuleError("未登记预付款，不得填写预付款扣回")
            if advance > record.remaining_amount:
                raise BusinessRuleError("预付款扣回不得超过未扣回余额")
        if retention > 0:
            policy = self._find_retention(pd, contract_id)
            if policy is None:
                raise BusinessRuleError("未登记质量保证金政策，不得填写质保金扣留")
            if retention > policy.balance:
                raise BusinessRuleError("质保金扣留不得超过质量保证金余额")

    def _check_period_no(
        self, pd: _ProjectData, contract_id: str, period_no: int, exclude_id: str | None = None
    ) -> None:
        for settlement in pd.settlements.values():
            if settlement.id == exclude_id:
                continue
            if (
                settlement.subcontract_contract_id == contract_id
                and settlement.period_no == period_no
                and settlement.status not in {"rejected", "withdrawn"}
            ):
                raise ConflictError(f"分包合同第 {period_no} 期结算申请已存在")

    def _sync_measurement_links(self, pd: _ProjectData, settlement: Settlement) -> None:
        linked = set(settlement.measurement_ids)
        for measurement in pd.measurements.values():
            if measurement.id in linked:
                if measurement.settlement_id and measurement.settlement_id != settlement.id:
                    raise ConflictError(f"计量批次 {measurement.code} 已关联其它结算申请")
                measurement.settlement_id = settlement.id
            elif measurement.settlement_id == settlement.id:
                measurement.settlement_id = None

    def _clear_measurement_links(self, pd: _ProjectData, settlement: Settlement) -> None:
        for measurement in pd.measurements.values():
            if measurement.settlement_id == settlement.id:
                measurement.settlement_id = None

    def _refresh_settlement_amounts(self, pd: _ProjectData, contract: UpstreamContract) -> None:
        related = [
            item for item in pd.settlements.values() if item.subcontract_contract_id == contract.id
        ]
        approved = [item for item in related if item.status == "approved"]
        approved_total = _money(sum((item.approved_amount for item in approved), Decimal("0")))
        output_total = _money(sum((item.period_output_amount for item in approved), Decimal("0")))
        contract_amount = _money(contract.amount)
        for settlement in related:
            payments = [
                item
                for item in pd.payments.values()
                if item.settlement_id == settlement.id
                and item.status not in {"rejected", "withdrawn"}
            ]
            paid = [item for item in payments if item.status == "paid"]
            settlement.contract_amount = contract_amount
            settlement.cumulative_settled_amount = approved_total
            settlement.cumulative_approved_amount = approved_total
            settlement.cumulative_output_amount = output_total
            settlement.remaining_contract_amount = _money(contract_amount - approved_total)
            settlement.cumulative_applied_amount = _money(
                sum((item.apply_amount for item in payments), Decimal("0"))
            )
            settlement.cumulative_paid_amount = _money(
                sum((item.paid_amount for item in paid), Decimal("0"))
            )

    def list_settlements(
        self,
        project_id: str,
        *,
        status: str | None = None,
        contract_id: str | None = None,
        keyword: str | None = None,
    ) -> list[Settlement]:
        with self._lock:
            pd = self._pd(project_id)
            records = list(pd.settlements.values())
            if status:
                records = [record for record in records if record.status == status]
            if contract_id:
                records = [
                    record for record in records if record.subcontract_contract_id == contract_id
                ]
            if keyword:
                records = [
                    record
                    for record in records
                    if any(
                        _contains(value, keyword)
                        for value in (
                            record.code,
                            record.subcontract_contract_code,
                            record.subcontract_contract_name,
                            record.party_name,
                            record.description,
                            record.note,
                        )
                    )
                ]
            records.sort(key=lambda record: (record.subcontract_contract_code, record.period_no))
            return [self._copy(record) for record in records]

    def get_settlement(self, project_id: str, settlement_id: str) -> Settlement:
        with self._lock:
            pd = self._pd(project_id)
            return self._copy(self._entity(pd.settlements, settlement_id, "结算申请"))

    def create_settlement(self, project_id: str, data: SettlementCreate) -> Settlement:
        with self._lock:
            pd = self._pd(project_id)
            cached = self._check_idem(pd, "settlement", data.idempotency_key)
            if cached is not None:
                return self._copy(cached)
            contract = self._sub_contract(project_id, data.subcontract_contract_id)
            if contract is None:
                raise BusinessRuleError("结算申请必须关联分包合同")
            self._check_period_no(pd, contract.id, data.period_no)
            sources = self._sources(project_id, data.sources)
            self._validate_advance_retention(
                pd,
                contract.id,
                advance_amount=data.advance_recovery_amount,
                retention_amount=data.retention_amount,
            )
            amounts = self._settlement_calc(
                pd,
                contract,
                measurement_ids=data.measurement_ids,
                sources=sources,
                declared_amount=data.declared_amount,
                tax_rate=data.tax_rate,
                advance_amount=data.advance_recovery_amount,
                retention_amount=data.retention_amount,
                deductions=data.deductions,
            )
            measurements = [
                self._entity(pd.measurements, item_id, "计量申报")
                for item_id in data.measurement_ids
            ]
            now = self._now()
            settlement = Settlement(
                id=uuid4().hex,
                project_id=project_id,
                code=self._next_code(pd, "settlement"),
                subcontract_contract_id=contract.id,
                subcontract_contract_code=contract.code,
                subcontract_contract_name=contract.name,
                party_name=contract.party_name,
                period_no=data.period_no,
                period_start=data.period_start,
                period_end=data.period_end,
                measurement_ids=list(data.measurement_ids),
                measurement_codes=[item.code for item in measurements],
                sources=sources,
                description=_strip(data.description),
                attachments=self._document_refs(project_id, data.attachments),
                note=_strip(data.note),
                idempotency_key=data.idempotency_key,
                created_at=now,
                updated_at=now,
                **amounts,
            )
            self._sync_measurement_links(pd, settlement)
            pd.settlements[settlement.id] = settlement
            self._refresh_settlement_amounts(pd, contract)
            self._event(
                pd,
                entity_type="settlement",
                entity_id=settlement.id,
                action="create",
                from_status=None,
                to_status="draft",
                operator="",
                note="创建结算申请",
            )
            self._remember(pd, "settlement", data.idempotency_key, settlement)
            return self._copy(settlement)

    def update_settlement(
        self, project_id: str, settlement_id: str, data: SettlementPatch
    ) -> Settlement:
        with self._lock:
            pd = self._pd(project_id)
            settlement = self._entity(pd.settlements, settlement_id, "结算申请")
            self._editable(settlement.status, _SETTLEMENT_EDITABLE, "结算申请")
            contract = self._sub_contract(project_id, settlement.subcontract_contract_id)
            if contract is None:
                raise BusinessRuleError("结算申请必须关联分包合同")
            updates = data.model_dump(exclude_unset=True)
            period_start = updates.get("period_start") or settlement.period_start
            period_end = updates.get("period_end") or settlement.period_end
            if period_end < period_start:
                raise BusinessRuleError("申请期次结束日期不得早于开始日期")
            measurement_ids = updates.get("measurement_ids") or settlement.measurement_ids
            sources_payload = updates.get("sources")
            sources = (
                self._sources(project_id, sources_payload)
                if sources_payload is not None
                else settlement.sources
            )
            advance_amount = updates.get(
                "advance_recovery_amount", settlement.advance_recovery_amount
            )
            retention_amount = updates.get("retention_amount", settlement.retention_amount)
            deductions = updates.get("deductions") or []
            self._validate_advance_retention(
                pd,
                contract.id,
                advance_amount=advance_amount,
                retention_amount=retention_amount,
            )
            amounts = self._settlement_calc(
                pd,
                contract,
                measurement_ids=measurement_ids,
                sources=sources,
                declared_amount=updates.get("declared_amount", settlement.declared_amount),
                tax_rate=updates.get("tax_rate", settlement.tax_rate),
                advance_amount=advance_amount,
                retention_amount=retention_amount,
                deductions=deductions,
            )
            self._check_period_no(pd, contract.id, settlement.period_no, settlement.id)
            for key, value in amounts.items():
                setattr(settlement, key, value)
            if "period_start" in updates:
                settlement.period_start = updates["period_start"]
            if "period_end" in updates:
                settlement.period_end = updates["period_end"]
            if "measurement_ids" in updates:
                measurements = [
                    self._entity(pd.measurements, item_id, "计量申报")
                    for item_id in measurement_ids
                ]
                settlement.measurement_ids = list(measurement_ids)
                settlement.measurement_codes = [item.code for item in measurements]
                self._sync_measurement_links(pd, settlement)
            if "sources" in updates:
                settlement.sources = sources
            if "attachments" in updates and updates["attachments"] is not None:
                settlement.attachments = self._document_refs(project_id, updates["attachments"])
            if "description" in updates and updates["description"] is not None:
                settlement.description = _strip(updates["description"])
            if "note" in updates and updates["note"] is not None:
                settlement.note = _strip(updates["note"])
            settlement.declared_amount = _money(
                updates.get("declared_amount", settlement.declared_amount)
            )
            settlement.tax_rate = _rate(updates.get("tax_rate", settlement.tax_rate))
            settlement.updated_at = self._now()
            self._refresh_settlement_amounts(pd, contract)
            return self._copy(settlement)

    def delete_settlement(self, project_id: str, settlement_id: str) -> None:
        with self._lock:
            pd = self._pd(project_id)
            settlement = self._entity(pd.settlements, settlement_id, "结算申请")
            self._editable(settlement.status, _SETTLEMENT_EDITABLE, "结算申请")
            if any(item.settlement_id == settlement_id for item in pd.invoices.values()):
                raise ConflictError("该结算申请已有发票登记，不得删除")
            if any(item.settlement_id == settlement_id for item in pd.payments.values()):
                raise ConflictError("该结算申请已有支付申请，不得删除")
            self._clear_measurement_links(pd, settlement)
            contract = self._sub_contract(project_id, settlement.subcontract_contract_id)
            del pd.settlements[settlement_id]
            if contract is not None:
                self._refresh_settlement_amounts(pd, contract)

    def _apply_settlement_financials(
        self, pd: _ProjectData, settlement: Settlement, contract: UpstreamContract
    ) -> None:
        today = self._now().date()
        advance = _money(settlement.advance_recovery_amount)
        if advance > 0:
            record = self._find_advance(pd, contract.id)
            if record is None:
                raise BusinessRuleError("未登记预付款，无法执行预付款扣回")
            if advance > record.remaining_amount:
                raise BusinessRuleError("预付款扣回金额超过未扣回余额")
            record.records.append(
                AdvanceRecoveryRecord(
                    settlement_id=settlement.id,
                    settlement_code=settlement.code,
                    amount=advance,
                    recovered_on=today,
                    operator="",
                    created_at=self._now(),
                )
            )
            record.recovered_amount = _money(
                sum((item.amount for item in record.records), Decimal("0"))
            )
            record.remaining_amount = _money(record.amount - record.recovered_amount)
            record.current_period_recovery = advance
            record.updated_at = self._now()
        retention = _money(settlement.retention_amount)
        if retention > 0:
            policy = self._find_retention(pd, contract.id)
            if policy is None:
                raise BusinessRuleError("未登记质量保证金政策，无法执行质保金扣留")
            if retention > policy.balance:
                raise BusinessRuleError("质保金扣留金额超过保证金余额")
            policy.retain_records.append(
                RetentionRetainRecord(
                    settlement_id=settlement.id,
                    settlement_code=settlement.code,
                    amount=retention,
                    retained_on=today,
                    operator="",
                    created_at=self._now(),
                )
            )
            policy.cumulative_retained = _money(
                sum((item.amount for item in policy.retain_records), Decimal("0"))
            )
            policy.current_period_retained = retention
            policy.balance = _money(policy.cap_amount - policy.cumulative_retained)
            policy.updated_at = self._now()

    def _transition_settlement(
        self,
        pd: _ProjectData,
        settlement: Settlement,
        *,
        target: str,
        action: str,
        operator: str,
        note: str = "",
        reason: str = "",
    ) -> None:
        self._require_operator(operator)
        self._require_transition("结算申请", settlement.status, target, _SETTLEMENT_TRANSITIONS)
        from_status = settlement.status
        settlement.status = target  # type: ignore[assignment]
        settlement.updated_at = self._now()
        self._event(
            pd,
            entity_type="settlement",
            entity_id=settlement.id,
            action=action,
            from_status=from_status,
            to_status=target,
            operator=_strip(operator),
            note=_strip(note),
            reason=_strip(reason),
        )

    def submit_settlement(
        self, project_id: str, settlement_id: str, data: OperationInput
    ) -> Settlement:
        with self._lock:
            pd = self._pd(project_id)
            settlement = self._entity(pd.settlements, settlement_id, "结算申请")
            self._transition_settlement(
                pd,
                settlement,
                target="submitted",
                action="submit",
                operator=data.operator,
                note=data.note,
            )
            return self._copy(settlement)

    def review_settlement(
        self, project_id: str, settlement_id: str, data: SettlementReviewInput
    ) -> Settlement:
        with self._lock:
            pd = self._pd(project_id)
            settlement = self._entity(pd.settlements, settlement_id, "结算申请")
            operator = self._require_operator(data.operator, "审核人")
            opinion = self._require_reason("结算审核意见", data.opinion)
            targets = {"initial": "reviewing", "review": "reviewed", "approve": "approved"}
            target = targets[data.stage]
            self._require_transition("结算申请", settlement.status, target, _SETTLEMENT_TRANSITIONS)
            contract = self._sub_contract(project_id, settlement.subcontract_contract_id)
            if contract is None:
                raise BusinessRuleError("结算申请必须关联分包合同")
            approved_amount = None
            if data.stage == "approve":
                approved_amount = _money(
                    data.approved_amount
                    if data.approved_amount is not None
                    else settlement.net_amount
                )
                if approved_amount <= 0:
                    raise BusinessRuleError("结算批准金额须大于零")
                other_approved = _money(
                    sum(
                        (
                            item.approved_amount
                            for item in pd.settlements.values()
                            if item.id != settlement.id
                            and item.subcontract_contract_id == contract.id
                            and item.status == "approved"
                        ),
                        Decimal("0"),
                    )
                )
                if contract.amount > 0 and approved_amount > _money(
                    contract.amount - other_approved
                ):
                    raise BusinessRuleError("累计批准结算金额不得超过分包合同金额")
                self._apply_settlement_financials(pd, settlement, contract)
            from_status = settlement.status
            settlement.approvals.append(
                SettlementApproval(
                    stage=data.stage,
                    operator=operator,
                    opinion=opinion,
                    approved_on=data.approved_on or _today(),
                    created_at=self._now(),
                )
            )
            settlement.status = target
            if approved_amount is not None:
                settlement.approved_amount = approved_amount
            settlement.updated_at = self._now()
            self._event(
                pd,
                entity_type="settlement",
                entity_id=settlement.id,
                action=f"review_{data.stage}",
                from_status=from_status,
                to_status=target,
                operator=operator,
                note=_strip(data.opinion),
            )
            self._refresh_settlement_amounts(pd, contract)
            return self._copy(settlement)

    def reject_settlement(
        self, project_id: str, settlement_id: str, data: OperationInput
    ) -> Settlement:
        with self._lock:
            pd = self._pd(project_id)
            settlement = self._entity(pd.settlements, settlement_id, "结算申请")
            operator = self._require_operator(data.operator)
            reason = self._require_reason("结算驳回原因", data.reason)
            self._require_transition(
                "结算申请", settlement.status, "rejected", _SETTLEMENT_TRANSITIONS
            )
            from_status = settlement.status
            settlement.status = "rejected"
            settlement.returned_reason = reason
            settlement.updated_at = self._now()
            self._event(
                pd,
                entity_type="settlement",
                entity_id=settlement.id,
                action="reject",
                from_status=from_status,
                to_status="rejected",
                operator=operator,
                note=_strip(data.note),
                reason=reason,
            )
            self._clear_measurement_links(pd, settlement)
            return self._copy(settlement)

    def withdraw_settlement(
        self, project_id: str, settlement_id: str, data: OperationInput
    ) -> Settlement:
        with self._lock:
            pd = self._pd(project_id)
            settlement = self._entity(pd.settlements, settlement_id, "结算申请")
            operator = self._require_operator(data.operator)
            self._require_transition(
                "结算申请", settlement.status, "withdrawn", _SETTLEMENT_TRANSITIONS
            )
            from_status = settlement.status
            settlement.status = "withdrawn"
            settlement.returned_reason = _strip(data.reason) or "申报人主动撤回"
            settlement.updated_at = self._now()
            self._event(
                pd,
                entity_type="settlement",
                entity_id=settlement.id,
                action="withdraw",
                from_status=from_status,
                to_status="withdrawn",
                operator=operator,
                note=_strip(data.note),
                reason=settlement.returned_reason,
            )
            self._clear_measurement_links(pd, settlement)
            return self._copy(settlement)

    # ---- 发票 ----
    def list_invoices(self, project_id: str, *, settlement_id: str | None = None) -> list[Invoice]:
        with self._lock:
            pd = self._pd(project_id)
            records = list(pd.invoices.values())
            if settlement_id:
                records = [record for record in records if record.settlement_id == settlement_id]
            records.sort(key=lambda record: (record.issued_on, record.invoice_no))
            return [self._copy(record) for record in records]

    def get_invoice(self, project_id: str, invoice_id: str) -> Invoice:
        with self._lock:
            pd = self._pd(project_id)
            return self._copy(self._entity(pd.invoices, invoice_id, "发票登记"))

    def create_invoice(self, project_id: str, data: InvoiceCreate) -> Invoice:
        with self._lock:
            pd = self._pd(project_id)
            cached = self._check_idem(pd, "invoice", data.idempotency_key)
            if cached is not None:
                return self._copy(cached)
            invoice_no = _strip(data.invoice_no)
            if any(item.invoice_no == invoice_no for item in pd.invoices.values()):
                raise ConflictError(f"发票号码 {invoice_no} 已登记")
            rate = _rate(data.tax_rate)
            tax_amount = (
                _money(data.tax_amount)
                if data.tax_amount is not None
                else _money(data.amount_ex_tax * rate)
            )
            incl_tax = (
                _money(data.amount_incl_tax)
                if data.amount_incl_tax is not None
                else _money(data.amount_ex_tax + tax_amount)
            )
            if abs(_money(data.amount_ex_tax * rate) - tax_amount) > INVOICE_DIFF_TOLERANCE:
                raise BusinessRuleError("发票税额与税率计算不一致")
            if abs(_money(data.amount_ex_tax + tax_amount) - incl_tax) > INVOICE_DIFF_TOLERANCE:
                raise BusinessRuleError("发票价税合计与金额、税额不一致")
            settlement = None
            if data.settlement_id:
                settlement = self._entity(pd.settlements, data.settlement_id, "结算申请")
            settlement_amount = (
                settlement.approved_amount
                if settlement is not None and settlement.status == "approved"
                else Decimal("0")
            )
            now = self._now()
            invoice = Invoice(
                id=uuid4().hex,
                project_id=project_id,
                invoice_no=invoice_no,
                invoice_code=_strip(data.invoice_code),
                invoice_type=data.invoice_type,
                issued_on=data.issued_on,
                amount_ex_tax=_money(data.amount_ex_tax),
                tax_rate=rate,
                tax_amount=tax_amount,
                amount_incl_tax=incl_tax,
                issuer=_strip(data.issuer),
                receiver=_strip(data.receiver),
                settlement_id=settlement.id if settlement else None,
                settlement_code=settlement.code if settlement else "",
                settlement_amount=_money(settlement_amount),
                amount_difference=_money(abs(incl_tax - settlement_amount)),
                attachments=self._document_refs(project_id, data.attachments),
                note=_strip(data.note),
                idempotency_key=data.idempotency_key,
                created_at=now,
                updated_at=now,
            )
            pd.invoices[invoice.id] = invoice
            self._event(
                pd,
                entity_type="invoice",
                entity_id=invoice.id,
                action="create",
                from_status=None,
                to_status="registered",
                note="登记发票",
            )
            self._remember(pd, "invoice", data.idempotency_key, invoice)
            return self._copy(invoice)

    def verify_invoice(self, project_id: str, invoice_id: str, data: InvoiceVerifyInput) -> Invoice:
        with self._lock:
            pd = self._pd(project_id)
            invoice = self._entity(pd.invoices, invoice_id, "发票登记")
            operator = self._require_operator(data.verifier, "核验人")
            opinion = self._require_reason("发票核验意见", data.opinion)
            previous = invoice.verify_status
            invoice.verify_status = data.status
            invoice.verifier = operator
            invoice.verify_opinion = opinion
            invoice.verified_at = self._now()
            invoice.updated_at = self._now()
            self._event(
                pd,
                entity_type="invoice",
                entity_id=invoice.id,
                action="verify",
                from_status=previous,
                to_status=data.status,
                operator=operator,
                note=opinion,
            )
            return self._copy(invoice)

    def delete_invoice(self, project_id: str, invoice_id: str) -> None:
        with self._lock:
            pd = self._pd(project_id)
            invoice = self._entity(pd.invoices, invoice_id, "发票登记")
            if invoice.verify_status != "registered":
                raise ConflictError("已核验发票不得删除")
            del pd.invoices[invoice_id]

    # ---- 支付申请 ----
    def _payment_remaining(
        self, pd: _ProjectData, settlement: Settlement, exclude_id: str = ""
    ) -> Decimal:
        applied = sum(
            (
                item.apply_amount
                for item in pd.payments.values()
                if item.settlement_id == settlement.id
                and item.id != exclude_id
                and item.status not in {"rejected", "withdrawn"}
            ),
            Decimal("0"),
        )
        return _money(settlement.approved_amount - applied)

    def _refresh_settlement_amounts_for(
        self, pd: _ProjectData, project_id: str, settlement: Settlement
    ) -> None:
        contract = self._sub_contract(project_id, settlement.subcontract_contract_id)
        if contract is not None:
            self._refresh_settlement_amounts(pd, contract)

    def list_payments(
        self, project_id: str, *, status: str | None = None, settlement_id: str | None = None
    ) -> list[PaymentApplication]:
        with self._lock:
            pd = self._pd(project_id)
            records = list(pd.payments.values())
            if status:
                records = [record for record in records if record.status == status]
            if settlement_id:
                records = [record for record in records if record.settlement_id == settlement_id]
            records.sort(key=lambda record: record.code)
            return [self._copy(record) for record in records]

    def get_payment(self, project_id: str, payment_id: str) -> PaymentApplication:
        with self._lock:
            pd = self._pd(project_id)
            return self._copy(self._entity(pd.payments, payment_id, "支付申请"))

    def create_payment(self, project_id: str, data: PaymentCreate) -> PaymentApplication:
        with self._lock:
            pd = self._pd(project_id)
            cached = self._check_idem(pd, "payment", data.idempotency_key)
            if cached is not None:
                return self._copy(cached)
            settlement = self._entity(pd.settlements, data.settlement_id, "结算申请")
            if settlement.status != "approved":
                raise BusinessRuleError("只有已批准的结算申请可发起支付申请")
            amount = _money(data.apply_amount)
            if amount > self._payment_remaining(pd, settlement):
                raise BusinessRuleError("支付申请金额超过结算批准金额未申请余额")
            now = self._now()
            payment = PaymentApplication(
                id=uuid4().hex,
                project_id=project_id,
                code=self._next_code(pd, "payment"),
                settlement_id=settlement.id,
                settlement_code=settlement.code,
                settlement_approved_amount=settlement.approved_amount,
                payee_name=_strip(data.payee_name),
                payee_account_name=_strip(data.payee_account_name),
                payee_bank=_strip(data.payee_bank),
                payee_account_no=_strip(data.payee_account_no),
                apply_amount=amount,
                description=_strip(data.description),
                attachments=self._document_refs(project_id, data.attachments),
                note=_strip(data.note),
                idempotency_key=data.idempotency_key,
                created_at=now,
                updated_at=now,
            )
            pd.payments[payment.id] = payment
            self._event(
                pd,
                entity_type="payment",
                entity_id=payment.id,
                action="create",
                from_status=None,
                to_status="draft",
                note="创建支付申请",
            )
            self._refresh_settlement_amounts_for(pd, project_id, settlement)
            self._remember(pd, "payment", data.idempotency_key, payment)
            return self._copy(payment)

    def update_payment(
        self, project_id: str, payment_id: str, data: PaymentPatch
    ) -> PaymentApplication:
        with self._lock:
            pd = self._pd(project_id)
            payment = self._entity(pd.payments, payment_id, "支付申请")
            self._editable(payment.status, _PAYMENT_EDITABLE, "支付申请")
            settlement = self._entity(pd.settlements, payment.settlement_id, "结算申请")
            updates = data.model_dump(exclude_unset=True)
            if "apply_amount" in updates and updates["apply_amount"] is not None:
                amount = _money(updates["apply_amount"])
                if amount > self._payment_remaining(pd, settlement, payment.id):
                    raise BusinessRuleError("支付申请金额超过结算批准金额未申请余额")
                payment.apply_amount = amount
            for field in (
                "payee_name",
                "payee_account_name",
                "payee_bank",
                "payee_account_no",
                "description",
                "note",
            ):
                if field in updates and updates[field] is not None:
                    setattr(payment, field, _strip(updates[field]))
            if "attachments" in updates and updates["attachments"] is not None:
                payment.attachments = self._document_refs(project_id, updates["attachments"])
            payment.updated_at = self._now()
            self._refresh_settlement_amounts_for(pd, project_id, settlement)
            return self._copy(payment)

    def delete_payment(self, project_id: str, payment_id: str) -> None:
        with self._lock:
            pd = self._pd(project_id)
            payment = self._entity(pd.payments, payment_id, "支付申请")
            self._editable(payment.status, _PAYMENT_EDITABLE, "支付申请")
            settlement = self._entity(pd.settlements, payment.settlement_id, "结算申请")
            del pd.payments[payment_id]
            self._refresh_settlement_amounts_for(pd, project_id, settlement)

    def _transition_payment(
        self,
        pd: _ProjectData,
        payment: PaymentApplication,
        *,
        target: str,
        action: str,
        operator: str,
        note: str = "",
        reason: str = "",
    ) -> None:
        self._require_operator(operator)
        self._require_transition("支付申请", payment.status, target, _PAYMENT_TRANSITIONS)
        from_status = payment.status
        payment.status = target  # type: ignore[assignment]
        payment.updated_at = self._now()
        self._event(
            pd,
            entity_type="payment",
            entity_id=payment.id,
            action=action,
            from_status=from_status,
            to_status=target,
            operator=_strip(operator),
            note=_strip(note),
            reason=_strip(reason),
        )

    def submit_payment(
        self, project_id: str, payment_id: str, data: OperationInput
    ) -> PaymentApplication:
        with self._lock:
            pd = self._pd(project_id)
            payment = self._entity(pd.payments, payment_id, "支付申请")
            self._transition_payment(
                pd,
                payment,
                target="submitted",
                action="submit",
                operator=data.operator,
                note=data.note,
            )
            return self._copy(payment)

    def review_payment(
        self, project_id: str, payment_id: str, data: PaymentReviewInput
    ) -> PaymentApplication:
        with self._lock:
            pd = self._pd(project_id)
            payment = self._entity(pd.payments, payment_id, "支付申请")
            operator = self._require_operator(data.operator, "审核人")
            opinion = self._require_reason("支付审核意见", data.opinion)
            target = "reviewed" if data.stage == "review" else "approved"
            self._require_transition("支付申请", payment.status, target, _PAYMENT_TRANSITIONS)
            settlement = self._entity(pd.settlements, payment.settlement_id, "结算申请")
            approved_amount = None
            if data.stage == "approve":
                approved_amount = _money(
                    data.approved_amount
                    if data.approved_amount is not None
                    else payment.apply_amount
                )
                if approved_amount <= 0:
                    raise BusinessRuleError("支付批准金额须大于零")
                if approved_amount > self._payment_remaining(pd, settlement, payment.id):
                    raise BusinessRuleError("累计批准支付金额超过结算批准金额")
            from_status = payment.status
            payment.approvals.append(
                PaymentApproval(
                    stage=data.stage,
                    operator=operator,
                    opinion=opinion,
                    approved_on=data.approved_on or _today(),
                    created_at=self._now(),
                )
            )
            payment.status = target
            if approved_amount is not None:
                payment.approved_amount = approved_amount
            payment.updated_at = self._now()
            self._event(
                pd,
                entity_type="payment",
                entity_id=payment.id,
                action=f"review_{data.stage}",
                from_status=from_status,
                to_status=target,
                operator=operator,
                note=opinion,
            )
            self._refresh_settlement_amounts_for(pd, project_id, settlement)
            return self._copy(payment)

    def start_payment(
        self, project_id: str, payment_id: str, data: OperationInput
    ) -> PaymentApplication:
        with self._lock:
            pd = self._pd(project_id)
            payment = self._entity(pd.payments, payment_id, "支付申请")
            if not _strip(payment.payee_name) or not _strip(payment.payee_account_no):
                raise BusinessRuleError("请补全收款人名称与收款账号后再提交支付")
            self._transition_payment(
                pd,
                payment,
                target="payment_pending",
                action="start_payment",
                operator=data.operator,
                note=data.note,
            )
            return self._copy(payment)

    def record_paid(
        self, project_id: str, payment_id: str, data: PaymentRecordInput
    ) -> PaymentApplication:
        with self._lock:
            pd = self._pd(project_id)
            payment = self._entity(pd.payments, payment_id, "支付申请")
            paid_amount = _money(
                payment.approved_amount if data.paid_amount is None else data.paid_amount
            )
            if paid_amount <= 0:
                raise BusinessRuleError("实付金额须大于零")
            if paid_amount > payment.approved_amount + INVOICE_DIFF_TOLERANCE:
                raise BusinessRuleError("实付金额不得超过批准支付金额")
            self._transition_payment(
                pd,
                payment,
                target="paid",
                action="record_paid",
                operator=data.operator,
                note=data.note,
            )
            payment.paid_on = data.paid_on
            payment.paid_amount = paid_amount
            payment.paid_operator = _strip(data.operator)
            payment.voucher_no = _strip(data.voucher_no)
            payment.voucher_attachments = self._document_refs(project_id, data.voucher_attachments)
            payment.updated_at = self._now()
            settlement = self._entity(pd.settlements, payment.settlement_id, "结算申请")
            self._refresh_settlement_amounts_for(pd, project_id, settlement)
            return self._copy(payment)

    def reject_payment(
        self, project_id: str, payment_id: str, data: OperationInput
    ) -> PaymentApplication:
        with self._lock:
            pd = self._pd(project_id)
            payment = self._entity(pd.payments, payment_id, "支付申请")
            operator = self._require_operator(data.operator)
            reason = self._require_reason("支付驳回原因", data.reason)
            self._require_transition("支付申请", payment.status, "rejected", _PAYMENT_TRANSITIONS)
            from_status = payment.status
            payment.status = "rejected"
            payment.returned_reason = reason
            payment.updated_at = self._now()
            self._event(
                pd,
                entity_type="payment",
                entity_id=payment.id,
                action="reject",
                from_status=from_status,
                to_status="rejected",
                operator=operator,
                note=_strip(data.note),
                reason=reason,
            )
            settlement = self._entity(pd.settlements, payment.settlement_id, "结算申请")
            self._refresh_settlement_amounts_for(pd, project_id, settlement)
            return self._copy(payment)

    def withdraw_payment(
        self, project_id: str, payment_id: str, data: OperationInput
    ) -> PaymentApplication:
        with self._lock:
            pd = self._pd(project_id)
            payment = self._entity(pd.payments, payment_id, "支付申请")
            operator = self._require_operator(data.operator)
            self._require_transition("支付申请", payment.status, "withdrawn", _PAYMENT_TRANSITIONS)
            from_status = payment.status
            payment.status = "withdrawn"
            payment.returned_reason = _strip(data.reason) or "申请人主动撤回"
            payment.updated_at = self._now()
            self._event(
                pd,
                entity_type="payment",
                entity_id=payment.id,
                action="withdraw",
                from_status=from_status,
                to_status="withdrawn",
                operator=operator,
                note=_strip(data.note),
                reason=payment.returned_reason,
            )
            settlement = self._entity(pd.settlements, payment.settlement_id, "结算申请")
            self._refresh_settlement_amounts_for(pd, project_id, settlement)
            return self._copy(payment)

    # ---- 统计 / 预警 / 事件 ----
    def statistics(self, project_id: str) -> SettlementStatistics:
        with self._lock:
            pd = self._pd(project_id)
            active_settlements = [
                item
                for item in pd.settlements.values()
                if item.status not in {"rejected", "withdrawn"}
            ]
            approved_settlements = [
                item for item in pd.settlements.values() if item.status == "approved"
            ]
            active_payments = [
                item
                for item in pd.payments.values()
                if item.status not in {"rejected", "withdrawn"}
            ]
            paid_payments = [item for item in pd.payments.values() if item.status == "paid"]
            contract_amounts: dict[str, Decimal] = {}
            for settlement in pd.settlements.values():
                if settlement.contract_amount > 0:
                    contract_amounts[settlement.subcontract_contract_id] = (
                        settlement.contract_amount
                    )
            approved_amount = _money(
                sum((item.approved_amount for item in approved_settlements), Decimal("0"))
            )
            paid_amount = _money(sum((item.paid_amount for item in paid_payments), Decimal("0")))
            return SettlementStatistics(
                project_id=project_id,
                contract_amount=_money(sum(contract_amounts.values(), Decimal("0"))),
                cumulative_claimed_quantity=_qty(
                    sum(
                        (item.cumulative_claimed_quantity for item in pd.items.values()),
                        Decimal("0"),
                    )
                ),
                cumulative_confirmed_quantity=_qty(
                    sum(
                        (item.cumulative_confirmed_quantity for item in pd.items.values()),
                        Decimal("0"),
                    )
                ),
                cumulative_claimed_amount=_money(
                    sum(
                        (item.cumulative_claimed_amount for item in pd.items.values()), Decimal("0")
                    )
                ),
                cumulative_confirmed_amount=_money(
                    sum(
                        (item.cumulative_confirmed_amount for item in pd.items.values()),
                        Decimal("0"),
                    )
                ),
                cumulative_applied_amount=_money(
                    sum((item.net_amount for item in active_settlements), Decimal("0"))
                ),
                cumulative_approved_amount=approved_amount,
                cumulative_payment_applied_amount=_money(
                    sum((item.apply_amount for item in active_payments), Decimal("0"))
                ),
                cumulative_paid_amount=paid_amount,
                unpaid_balance=_money(approved_amount - paid_amount),
                advance_total_amount=_money(
                    sum((item.amount for item in pd.advances.values()), Decimal("0"))
                ),
                advance_recovered_amount=_money(
                    sum((item.recovered_amount for item in pd.advances.values()), Decimal("0"))
                ),
                advance_balance=_money(
                    sum((item.remaining_amount for item in pd.advances.values()), Decimal("0"))
                ),
                retention_retained_amount=_money(
                    sum((item.cumulative_retained for item in pd.retentions.values()), Decimal("0"))
                ),
                retention_released_amount=_money(
                    sum((item.cumulative_released for item in pd.retentions.values()), Decimal("0"))
                ),
                retention_balance=_money(
                    sum((item.balance for item in pd.retentions.values()), Decimal("0"))
                ),
                over_contract_item_count=sum(1 for item in pd.items.values() if item.over_contract),
                invoice_total_amount=_money(
                    sum((item.amount_incl_tax for item in pd.invoices.values()), Decimal("0"))
                ),
                invoice_difference_amount=_money(
                    sum((item.amount_difference for item in pd.invoices.values()), Decimal("0"))
                ),
                item_count=len(pd.items),
                measurement_count=len(pd.measurements),
                settlement_count=len(pd.settlements),
                payment_count=len(pd.payments),
            )

    def warnings(self, project_id: str) -> list[SettlementWarning]:
        with self._lock:
            pd = self._pd(project_id)
            warnings: list[SettlementWarning] = []
            for item in pd.items.values():
                if not item.over_contract:
                    continue
                warnings.append(
                    SettlementWarning(
                        kind="over_contract",
                        level="high",
                        entity_type="measurement_item",
                        entity_id=item.id,
                        code=item.code,
                        message=(
                            f"清单 {item.code} 累计申报或确认工程量超过合同工程量 "
                            f"{_qty_text(item.remaining_quantity)}"
                        ),
                    )
                )
            threshold = self._now() - timedelta(days=SETTLEMENT_OVERDUE_DAYS)
            for settlement in pd.settlements.values():
                if settlement.status not in {"submitted", "reviewing", "reviewed"}:
                    continue
                if settlement.created_at > threshold:
                    continue
                warnings.append(
                    SettlementWarning(
                        kind="settlement_overdue",
                        level="medium",
                        entity_type="settlement",
                        entity_id=settlement.id,
                        code=settlement.code,
                        message=(
                            f"结算申请 {settlement.code} 已提交超过 "
                            f"{SETTLEMENT_OVERDUE_DAYS} 天仍未批准"
                        ),
                    )
                )
            for invoice in pd.invoices.values():
                if invoice.amount_difference <= INVOICE_DIFF_TOLERANCE:
                    continue
                warnings.append(
                    SettlementWarning(
                        kind="invoice_difference",
                        level="high",
                        entity_type="invoice",
                        entity_id=invoice.id,
                        code=invoice.invoice_no,
                        message=(
                            f"发票 {invoice.invoice_no} 价税合计与结算批准金额差异 "
                            f"{_money_text(invoice.amount_difference)}"
                        ),
                    )
                )
            groups: dict[tuple[str, Decimal], list[PaymentApplication]] = {}
            for payment in pd.payments.values():
                if payment.status in {"rejected", "withdrawn"}:
                    continue
                groups.setdefault((payment.payee_name, payment.apply_amount), []).append(payment)
            for (payee, amount), payments in groups.items():
                if len(payments) < 2:
                    continue
                payments.sort(key=lambda item: item.created_at)
                for previous, current in pairwise(payments):
                    if current.created_at - previous.created_at > timedelta(
                        days=PAYMENT_DUPLICATE_WINDOW_DAYS
                    ):
                        continue
                    warnings.append(
                        SettlementWarning(
                            kind="duplicate_payment",
                            level="high",
                            entity_type="payment",
                            entity_id=current.id,
                            code=current.code,
                            message=(
                                f"收款人 {payee} 在 {PAYMENT_DUPLICATE_WINDOW_DAYS} 天内"
                                f"存在金额为 {_money_text(amount)} 的重复支付申请"
                            ),
                        )
                    )
            for measurement in pd.measurements.values():
                if measurement.status != "confirmed":
                    continue
                expected = (
                    measurement.total_verified_quantity
                    if measurement.verification is not None
                    else measurement.total_claimed_quantity
                )
                if abs(measurement.total_confirmed_quantity - expected) <= _THREE_PLACES:
                    continue
                warnings.append(
                    SettlementWarning(
                        kind="measurement_mismatch",
                        level="medium",
                        entity_type="measurement",
                        entity_id=measurement.id,
                        code=measurement.code,
                        message=(f"计量批次 {measurement.code} 确认工程量与核实/申报工程量不一致"),
                    )
                )
            warnings.sort(key=lambda item: (item.kind, item.code, item.entity_id))
            return warnings

    def list_events(
        self,
        project_id: str,
        *,
        entity_type: str | None = None,
        entity_id: str | None = None,
    ) -> list[StatusEvent]:
        with self._lock:
            pd = self._pd(project_id)
            events = pd.events
            if entity_type:
                events = [event for event in events if event.entity_type == entity_type]
            if entity_id:
                events = [event for event in events if event.entity_id == entity_id]
            events.sort(key=lambda event: (event.created_at, event.seq))
            return [self._copy(event) for event in events]
