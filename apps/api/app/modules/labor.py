"""施工劳务与人员管理：独立 Repository 接口与进程内存实现。

覆盖劳务公司、班组、人员档案、进退场、工种与证书、考勤、请假、培训、
工资台账、个人档案聚合与总览预警。数据仅保存在应用进程内，重启即丢失；
不连接数据库、不含 ORM 或迁移。

所有写入在单把 Repository 锁内完成：编号生成、状态流转、唯一性校验先于
写入，失败不留下部分数据。身份证号与手机号仅用于内部校验，对外一律脱敏，
且不写入日志或异常信息。历史只追加、不改写、不删除。金额一律使用 Decimal。

与项目、WBS、安全模块的关联只通过只读查询接口完成，不修改上游模块数据。
本模块不接入实名制监管平台、不核验官方证书真伪、不执行真实工资支付，
也不替代法定培训与考核程序。
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from threading import RLock
from typing import Any, ClassVar, Literal, Protocol, Self
from uuid import uuid4

from pydantic import BaseModel, Field, ValidationError, field_serializer, model_validator

from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError

# ---------------- 枚举 ----------------
PersonStatus = Literal["registered", "pending_entry", "active", "exited", "disabled"]
Gender = Literal["male", "female", "other"]
CompanyStatus = Literal["active", "inactive"]
TeamStatus = Literal["active", "inactive"]
EntryResult = Literal["pending", "passed", "rejected"]
ExitResult = Literal["pending", "passed", "rejected"]
VerifyStatus = Literal["unverified", "pending", "verified", "rejected"]
CertificateType = Literal["special_operation", "vocational", "position", "other"]
AttendanceStatus = Literal[
    "normal", "late", "early_leave", "late_and_early", "absent", "leave", "rest", "overtime"
]
AttendanceSource = Literal["manual", "import"]
LeaveType = Literal["personal", "sick", "annual", "marriage", "bereavement", "other"]
ApprovalStatus = Literal["pending", "approved", "rejected"]
TrainingType = Literal["safety", "pre_shift", "disclosure", "skill", "other"]
TrainingResult = Literal["pending", "completed", "failed"]
WageMethod = Literal["daily", "monthly", "piece", "other"]
WageStatus = Literal[
    "draft", "pending_confirm", "confirmed", "pending_payment", "paid", "cancelled"
]
WarningType = Literal[
    "cert_expiring", "cert_expired", "cert_unverified", "training_incomplete", "wage_unconfirmed"
]

CODE_PREFIXES = {
    "company": "LCO",
    "team": "TEA",
    "person": "PRS",
    "entry": "LEN",
    "exit": "LEX",
    "certificate": "CER",
    "attendance": "ATD",
    "leave": "LEV",
    "training": "TRN",
    "wage": "WAG",
}

_MONTH_PATTERN = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
_ID_PATTERN = re.compile(r"^\d{17}[\dXx]$")
_PHONE_PATTERN = re.compile(r"^1[3-9]\d{9}$")
_USCC_PATTERN = re.compile(r"^[0-9A-HJ-NPQRTUWXY]{2}\d{6}[0-9A-HJ-NPQRTUWXY]{10}$")

# 显式状态机：业务动作只能沿白名单推进。
_PERSON_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "registered": ("pending_entry", "disabled"),
    "pending_entry": ("registered", "active", "disabled"),
    "active": ("exited", "disabled"),
    "exited": ("disabled",),
    "disabled": (),
}
_ENTRY_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "pending": ("passed", "rejected"),
    "passed": (),
    "rejected": (),
}
_EXIT_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "pending": ("passed", "rejected"),
    "passed": (),
    "rejected": (),
}
_LEAVE_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "pending": ("approved", "rejected"),
    "approved": (),
    "rejected": (),
}
_VERIFY_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "unverified": ("pending", "verified", "rejected"),
    "pending": ("verified", "rejected"),
    "verified": (),
    "rejected": (),
}
_WAGE_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "draft": ("pending_confirm", "cancelled"),
    "pending_confirm": ("confirmed", "cancelled"),
    "confirmed": ("pending_payment",),
    "pending_payment": ("paid",),
    "paid": (),
    "cancelled": (),
}

_CERT_WARNING_DAYS = 30

# ---------------- 通用辅助 ----------------


def _now() -> datetime:
    return datetime.now(UTC)


def _today() -> date:
    return datetime.now(UTC).date()


def _days(count: int) -> timedelta:
    return timedelta(days=count)


def _money(value: Decimal | str | int | float, label: str) -> Decimal:
    """金额统一转 Decimal 并保留两位小数；NaN/Infinity 视为非法。"""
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
    return amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _push[T](items: list[T], *new: T) -> list[T]:
    """追加式历史：返回新列表，永不就地改写或删除既有条目。"""
    return [*items, *new]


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


def _contains(value: str, needle: str) -> bool:
    return needle.lower() in value.lower()


def _mask_id_number(value: str) -> str:
    """身份证脱敏：保留前 6 位地址码与后 4 位，其余以星号替代。"""
    if len(value) <= 10:
        return "*" * len(value)
    return f"{value[:6]}{'*' * (len(value) - 10)}{value[-4:]}"


def _mask_phone(value: str) -> str:
    """手机号脱敏：保留前 3 位与后 4 位。"""
    if len(value) <= 7:
        return "*" * len(value)
    return f"{value[:3]}{'*' * (len(value) - 7)}{value[-4:]}"


def _valid_id_number(value: str) -> bool:
    """身份证基本格式校验：18 位，前 17 位数字，末位数字或 X，并校验校验位。"""
    if not _ID_PATTERN.match(value):
        return False
    weights = (7, 9, 10, 5, 8, 4, 2, 1, 6, 3, 7, 9, 10, 5, 8, 4, 2)
    codes = "10X98765432"
    total = sum(int(value[i]) * weights[i] for i in range(17))
    return codes[total % 11] == value[17].upper()


class _TimeAwareModel(BaseModel):
    """无时区 datetime 输入统一按 UTC 处理。"""

    @model_validator(mode="after")
    def _ensure_aware(self) -> Self:
        for name in type(self).model_fields:
            value = getattr(self, name)
            if isinstance(value, datetime) and value.tzinfo is None:
                object.__setattr__(self, name, value.replace(tzinfo=UTC))
        return self


class _MoneyModel(BaseModel):
    """把金额类输入统一转成 Decimal，输出统一两位小数字符串。"""

    _MONEY_FIELDS: ClassVar[tuple[str, ...]] = (
        "base_amount",
        "overtime_amount",
        "bonus",
        "deduction",
        "gross_amount",
        "net_amount",
        "hours",
        "overtime_hours",
        "quantity",
    )

    @model_validator(mode="before")
    @classmethod
    def _normalize(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        normalized = dict(data)
        for key in cls._MONEY_FIELDS:
            raw = data.get(key)
            if raw is not None and not isinstance(raw, Decimal):
                try:
                    normalized[key] = _money(raw, key)
                except ValueError:
                    pass
        return normalized

    @field_serializer(*_MONEY_FIELDS, when_used="json", check_fields=False)
    def _serialize_money(self, value: Decimal | None) -> str | None:
        if value is None:
            return None
        return str(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


# ---------------- 通用模型 ----------------


class Attachment(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=500)
    url: str = Field(default="", max_length=1000)


class CheckItem(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    result: str = Field(default="", max_length=200)
    note: str = Field(default="", max_length=500)


class StatusEvent(BaseModel):
    action: str
    from_status: str | None = None
    to_status: str
    operator: str = ""
    note: str = ""
    created_at: datetime


class StatusActionInput(_TimeAwareModel):
    operator: str = Field(default="", max_length=100)
    note: str = Field(default="", max_length=1000)


# ---------------- 劳务公司 ----------------


class CompanyInput(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    credit_code: str = Field(min_length=18, max_length=18)
    legal_representative: str = Field(default="", max_length=100)
    contact: str = Field(default="", max_length=100)
    phone: str = Field(default="", max_length=20)
    qualification_level: str = Field(default="", max_length=100)
    qualification_expiry: date | None = None
    note: str = Field(default="", max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=100)


class CompanyPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    legal_representative: str | None = Field(default=None, max_length=100)
    contact: str | None = Field(default=None, max_length=100)
    phone: str | None = Field(default=None, max_length=20)
    qualification_level: str | None = Field(default=None, max_length=100)
    qualification_expiry: date | None = None
    note: str | None = Field(default=None, max_length=1000)


class LaborCompany(BaseModel):
    id: str
    project_id: str
    code: str
    name: str
    credit_code: str
    legal_representative: str = ""
    contact: str = ""
    phone: str = ""
    qualification_level: str = ""
    qualification_expiry: date | None = None
    status: CompanyStatus = "active"
    note: str = ""
    status_events: list[StatusEvent] = Field(default_factory=list)
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


# ---------------- 班组 ----------------


class TeamInput(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    company_id: str | None = None
    leader: str = Field(default="", max_length=100)
    trade: str = Field(default="", max_length=100)
    work_area: str = Field(default="", max_length=300)
    planned_count: int = Field(default=0, ge=0)
    note: str = Field(default="", max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=100)


class TeamPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    company_id: str | None = None
    leader: str | None = Field(default=None, max_length=100)
    trade: str | None = Field(default=None, max_length=100)
    work_area: str | None = Field(default=None, max_length=300)
    planned_count: int | None = Field(default=None, ge=0)
    note: str | None = Field(default=None, max_length=1000)


class SiteLogLaborUsage(BaseModel):
    """班组关联的现场施工日志人员投入只读摘要（来源施工日志，不修改考勤/工资/人员档案）。"""

    log_id: str
    log_no: str = ""
    log_date: date | None = None
    construction_location: str = ""
    team: str = ""
    trade: str = ""
    attendance_count: int = 0
    working_count: int = 0
    absence_count: int = 0
    work_content: str = ""
    remark: str = ""


class Team(BaseModel):
    id: str
    project_id: str
    code: str
    name: str
    company_id: str | None = None
    company_name: str = ""
    leader: str = ""
    trade: str = ""
    work_area: str = ""
    planned_count: int = 0
    current_count: int = 0
    status: TeamStatus = "active"
    note: str = ""
    status_events: list[StatusEvent] = Field(default_factory=list)
    site_log_usages: list[SiteLogLaborUsage] = Field(default_factory=list)
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


class TeamAssignment(BaseModel):
    """班组人员调整历史：每一条记录人员的一次归属变更，只追加。"""

    id: str
    project_id: str
    person_id: str
    person_name: str
    team_id: str
    team_name: str
    change_type: Literal["assign", "transfer_in", "transfer_out", "leader_change"]
    from_team_id: str | None = None
    from_team_name: str = ""
    operator: str = ""
    note: str = ""
    created_at: datetime


class TeamAssignInput(_TimeAwareModel):
    person_id: str = Field(min_length=1)
    operator: str = Field(default="", max_length=100)
    note: str = Field(default="", max_length=1000)


class LeaderChangeInput(_TimeAwareModel):
    leader: str = Field(min_length=1, max_length=100)
    operator: str = Field(default="", max_length=100)
    note: str = Field(default="", max_length=1000)


# ---------------- 人员档案 ----------------


class PersonInput(BaseModel):
    """新增人员档案：敏感字段仅在内部存储，输出一律脱敏。"""

    name: str = Field(min_length=1, max_length=100)
    gender: Gender = "other"
    phone: str = Field(default="", max_length=20)
    id_number: str = Field(default="", max_length=18)
    unit: str = Field(default="", max_length=200)
    company_id: str | None = None
    team_id: str | None = None
    trade: str = Field(default="", max_length=100)
    position: str = Field(default="", max_length=100)
    skill_level: str = Field(default="", max_length=100)
    contact: str = Field(default="", max_length=100)
    emergency_phone: str = Field(default="", max_length=20)
    note: str = Field(default="", max_length=1000)
    attachments: list[Attachment] = Field(default_factory=list)
    idempotency_key: str | None = Field(default=None, max_length=100)


class PersonPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    gender: Gender | None = None
    phone: str | None = Field(default=None, max_length=20)
    id_number: str | None = Field(default=None, max_length=18)
    unit: str | None = Field(default=None, max_length=200)
    company_id: str | None = None
    trade: str | None = Field(default=None, max_length=100)
    position: str | None = Field(default=None, max_length=100)
    skill_level: str | None = Field(default=None, max_length=100)
    contact: str | None = Field(default=None, max_length=100)
    emergency_phone: str | None = Field(default=None, max_length=20)
    note: str | None = Field(default=None, max_length=1000)


class Person(BaseModel):
    """内部人员档案：含完整敏感字段，仅仓储内部持有，绝不直接序列化输出。"""

    id: str
    project_id: str
    code: str
    name: str
    gender: Gender = "other"
    phone: str = ""
    id_number: str = ""
    unit: str = ""
    company_id: str | None = None
    company_name: str = ""
    team_id: str | None = None
    team_name: str = ""
    trade: str = ""
    position: str = ""
    skill_level: str = ""
    contact: str = ""
    emergency_phone: str = ""
    status: PersonStatus = "registered"
    note: str = ""
    attachments: list[Attachment] = Field(default_factory=list)
    status_events: list[StatusEvent] = Field(default_factory=list)
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


class PersonView(BaseModel):
    """对外人员视图：身份证号与手机号一律脱敏，不返回完整值。"""

    id: str
    project_id: str
    code: str
    name: str
    gender: Gender = "other"
    phone: str = ""
    id_number: str = ""
    unit: str = ""
    company_id: str | None = None
    company_name: str = ""
    team_id: str | None = None
    team_name: str = ""
    trade: str = ""
    position: str = ""
    skill_level: str = ""
    contact: str = ""
    emergency_phone: str = ""
    status: PersonStatus = "registered"
    note: str = ""
    attachments: list[Attachment] = Field(default_factory=list)
    status_events: list[StatusEvent] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class PersonDisableInput(_TimeAwareModel):
    operator: str = Field(default="", max_length=100)
    note: str = Field(default="", max_length=1000)


# ---------------- 进退场 ----------------


class EntryInput(_TimeAwareModel):
    person_id: str = Field(min_length=1)
    company_id: str | None = None
    team_id: str | None = None
    trade: str = Field(default="", max_length=100)
    position: str = Field(default="", max_length=100)
    entry_date: date
    id_checked: bool = False
    id_check_status: str = Field(default="unchecked", max_length=50)
    materials: list[CheckItem] = Field(default_factory=list)
    safety_education: str = Field(default="pending", max_length=50)
    certificate_check: str = Field(default="pending", max_length=50)
    note: str = Field(default="", max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=100)


class EntryAcceptInput(_TimeAwareModel):
    result: EntryResult
    acceptor: str = Field(min_length=1, max_length=100)
    opinion: str = Field(default="", max_length=1000)
    reason: str = Field(default="", max_length=1000)
    accepted_at: datetime | None = None


class LaborEntry(BaseModel):
    id: str
    project_id: str
    code: str
    person_id: str
    person_code: str = ""
    person_name: str = ""
    company_id: str | None = None
    company_name: str = ""
    team_id: str | None = None
    team_name: str = ""
    trade: str = ""
    position: str = ""
    entry_date: date
    id_checked: bool = False
    id_check_status: str = "unchecked"
    materials: list[CheckItem] = Field(default_factory=list)
    safety_education: str = "pending"
    certificate_check: str = "pending"
    result: EntryResult = "pending"
    acceptor: str = ""
    opinion: str = ""
    reason: str = ""
    accepted_at: datetime | None = None
    status_events: list[StatusEvent] = Field(default_factory=list)
    note: str = ""
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


class ExitInput(_TimeAwareModel):
    person_id: str = Field(min_length=1)
    exit_date: date
    reason: str = Field(default="", max_length=1000)
    team_handling: str = Field(default="", max_length=200)
    materials: list[CheckItem] = Field(default_factory=list)
    note: str = Field(default="", max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=100)


class ExitAcceptInput(_TimeAwareModel):
    result: ExitResult
    acceptor: str = Field(min_length=1, max_length=100)
    opinion: str = Field(default="", max_length=1000)
    reason: str = Field(default="", max_length=1000)
    accepted_at: datetime | None = None


class LaborExit(BaseModel):
    id: str
    project_id: str
    code: str
    person_id: str
    person_code: str = ""
    person_name: str = ""
    exit_date: date
    reason: str = ""
    team_handling: str = ""
    materials: list[CheckItem] = Field(default_factory=list)
    unpaid_wage_count: int = 0
    pending_attendance_count: int = 0
    result: ExitResult = "pending"
    acceptor: str = ""
    opinion: str = ""
    reason_rejected: str = ""
    accepted_at: datetime | None = None
    status_events: list[StatusEvent] = Field(default_factory=list)
    note: str = ""
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


# ---------------- 证书 ----------------


class CertificateInput(_TimeAwareModel):
    person_id: str = Field(min_length=1)
    name: str = Field(min_length=1, max_length=200)
    number: str = Field(min_length=1, max_length=100)
    issuer: str = Field(default="", max_length=200)
    type: CertificateType = "other"
    level: str = Field(default="", max_length=100)
    issued_date: date | None = None
    expiry_date: date
    note: str = Field(default="", max_length=1000)
    attachments: list[Attachment] = Field(default_factory=list)
    idempotency_key: str | None = Field(default=None, max_length=100)


class CertificatePatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    issuer: str | None = Field(default=None, max_length=200)
    level: str | None = Field(default=None, max_length=100)
    issued_date: date | None = None
    expiry_date: date | None = None
    note: str | None = Field(default=None, max_length=1000)


class CertificateVerifyInput(_TimeAwareModel):
    status: VerifyStatus
    verifier: str = Field(default="", max_length=100)
    note: str = Field(default="", max_length=1000)


class Certificate(BaseModel):
    id: str
    project_id: str
    code: str
    person_id: str
    person_code: str = ""
    person_name: str = ""
    name: str
    number: str
    issuer: str = ""
    type: CertificateType = "other"
    level: str = ""
    issued_date: date | None = None
    expiry_date: date
    verify_status: VerifyStatus = "unverified"
    verifier: str = ""
    note: str = ""
    attachments: list[Attachment] = Field(default_factory=list)
    status_events: list[StatusEvent] = Field(default_factory=list)
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


# ---------------- 考勤 ----------------


class AttendanceInput(_TimeAwareModel):
    person_id: str = Field(min_length=1)
    attendance_date: date
    status: AttendanceStatus = "normal"
    check_in: datetime | None = None
    check_out: datetime | None = None
    late: bool = False
    early_leave: bool = False
    absent: bool = False
    overtime_hours: Decimal = Decimal("0")
    source: AttendanceSource = "manual"
    note: str = Field(default="", max_length=1000)


class AttendanceCorrectionInput(_TimeAwareModel):
    status: AttendanceStatus | None = None
    check_in: datetime | None = None
    check_out: datetime | None = None
    late: bool | None = None
    early_leave: bool | None = None
    absent: bool | None = None
    overtime_hours: Decimal | None = None
    reason: str = Field(min_length=1, max_length=500)
    operator: str = Field(default="", max_length=100)


class AttendanceCorrection(BaseModel):
    before: dict[str, Any]
    after: dict[str, Any]
    reason: str
    operator: str
    created_at: datetime


class Attendance(BaseModel):
    id: str
    project_id: str
    code: str
    person_id: str
    person_code: str = ""
    person_name: str = ""
    team_id: str | None = None
    team_name: str = ""
    trade: str = ""
    attendance_date: date
    status: AttendanceStatus
    check_in: datetime | None = None
    check_out: datetime | None = None
    late: bool = False
    early_leave: bool = False
    absent: bool = False
    overtime_hours: Decimal = Decimal("0")
    source: AttendanceSource = "manual"
    note: str = ""
    corrections: list[AttendanceCorrection] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


# ---------------- 请假 ----------------


class LeaveInput(_TimeAwareModel):
    person_id: str = Field(min_length=1)
    leave_type: LeaveType = "personal"
    start_date: date
    end_date: date
    hours: Decimal = Decimal("0")
    reason: str = Field(default="", max_length=1000)
    apply_date: date | None = None
    idempotency_key: str | None = Field(default=None, max_length=100)


class LeaveApproveInput(_TimeAwareModel):
    result: ApprovalStatus
    approver: str = Field(default="", max_length=100)
    opinion: str = Field(default="", max_length=1000)
    approved_at: datetime | None = None


class Leave(BaseModel):
    id: str
    project_id: str
    code: str
    person_id: str
    person_code: str = ""
    person_name: str = ""
    leave_type: LeaveType = "personal"
    start_date: date
    end_date: date
    hours: Decimal = Decimal("0")
    reason: str = ""
    apply_date: date | None = None
    status: ApprovalStatus = "pending"
    approver: str = ""
    opinion: str = ""
    approved_at: datetime | None = None
    status_events: list[StatusEvent] = Field(default_factory=list)
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


# ---------------- 培训 ----------------


class ParticipantInput(BaseModel):
    person_id: str = Field(min_length=1)
    attended: bool = False
    passed: bool | None = None
    result: str = Field(default="", max_length=200)


class TrainingPlanInput(_TimeAwareModel):
    name: str = Field(min_length=1, max_length=200)
    type: TrainingType = "safety"
    content: str = Field(default="", max_length=2000)
    location: str = Field(default="", max_length=300)
    training_date: date | None = None
    lecturer: str = Field(default="", max_length=100)
    duration_hours: Decimal = Decimal("0")
    wbs_task_id: str | None = None
    safety_training_id: str | None = None
    note: str = Field(default="", max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=100)


class TrainingRecordInput(_TimeAwareModel):
    training_date: date | None = None
    lecturer: str | None = Field(default=None, max_length=100)
    duration_hours: Decimal | None = None
    content: str | None = Field(default=None, max_length=2000)
    participants: list[ParticipantInput] | None = None
    attachments: list[Attachment] | None = None
    note: str | None = Field(default=None, max_length=1000)


class TrainingParticipant(BaseModel):
    person_id: str
    person_code: str = ""
    person_name: str = ""
    attended: bool = False
    passed: bool | None = None
    result: str = ""


class Training(BaseModel):
    id: str
    project_id: str
    code: str
    name: str
    type: TrainingType = "safety"
    content: str = ""
    location: str = ""
    training_date: date | None = None
    lecturer: str = ""
    duration_hours: Decimal = Decimal("0")
    wbs_task_id: str | None = None
    wbs_task_code: str = ""
    wbs_task_name: str = ""
    safety_training_id: str | None = None
    safety_training_name: str = ""
    result: TrainingResult = "pending"
    participants: list[TrainingParticipant] = Field(default_factory=list)
    attachments: list[Attachment] = Field(default_factory=list)
    status_events: list[StatusEvent] = Field(default_factory=list)
    note: str = ""
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


# ---------------- 工资台账 ----------------


class WageInput(_MoneyModel, _TimeAwareModel):
    person_id: str = Field(min_length=1)
    month: str = Field(min_length=7, max_length=7)
    method: WageMethod = "monthly"
    work_days: Decimal = Decimal("0")
    hours: Decimal = Decimal("0")
    quantity: Decimal = Decimal("0")
    base_amount: Decimal = Decimal("0")
    overtime_amount: Decimal = Decimal("0")
    bonus: Decimal = Decimal("0")
    deduction: Decimal = Decimal("0")
    note: str = Field(default="", max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=100)


class WagePatch(_MoneyModel, _TimeAwareModel):
    method: WageMethod | None = None
    work_days: Decimal | None = None
    hours: Decimal | None = None
    quantity: Decimal | None = None
    base_amount: Decimal | None = None
    overtime_amount: Decimal | None = None
    bonus: Decimal | None = None
    deduction: Decimal | None = None
    note: str | None = Field(default=None, max_length=1000)


class WageActionInput(_TimeAwareModel):
    operator: str = Field(default="", max_length=100)
    note: str = Field(default="", max_length=1000)
    paid_date: date | None = None


class WageCorrection(BaseModel):
    before: dict[str, Any]
    after: dict[str, Any]
    reason: str
    operator: str
    created_at: datetime


class WageCorrectionInput(_TimeAwareModel):
    reason: str = Field(min_length=1, max_length=500)
    operator: str = Field(default="", max_length=100)
    patch: WagePatch = Field(default_factory=WagePatch)


class Wage(BaseModel):
    id: str
    project_id: str
    code: str
    person_id: str
    person_code: str = ""
    person_name: str = ""
    company_id: str | None = None
    company_name: str = ""
    team_id: str | None = None
    team_name: str = ""
    month: str
    method: WageMethod = "monthly"
    work_days: Decimal = Decimal("0")
    hours: Decimal = Decimal("0")
    quantity: Decimal = Decimal("0")
    base_amount: Decimal = Decimal("0")
    overtime_amount: Decimal = Decimal("0")
    bonus: Decimal = Decimal("0")
    deduction: Decimal = Decimal("0")
    gross_amount: Decimal = Decimal("0")
    net_amount: Decimal = Decimal("0")
    attendance_summary: dict[str, Any] = Field(default_factory=dict)
    status: WageStatus = "draft"
    paid_date: date | None = None
    note: str = ""
    corrections: list[WageCorrection] = Field(default_factory=list)
    status_events: list[StatusEvent] = Field(default_factory=list)
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


# ---------------- 统计与预警 ----------------


class NameCount(BaseModel):
    name: str
    count: int


class MonthTrend(BaseModel):
    month: str
    entries: int = 0
    exits: int = 0


class LaborOverview(BaseModel):
    total_persons: int = 0
    active_persons: int = 0
    exited_persons: int = 0
    pending_entry_persons: int = 0
    team_count: int = 0
    today_attendance: int = 0
    absent_count: int = 0
    late_count: int = 0
    early_leave_count: int = 0
    cert_expiring_count: int = 0
    cert_expired_count: int = 0
    training_pending_count: int = 0
    wage_total_amount: Decimal = Decimal("0")
    wage_pending_count: int = 0
    trade_distribution: list[NameCount] = Field(default_factory=list)
    team_distribution: list[NameCount] = Field(default_factory=list)
    entry_exit_trend: list[MonthTrend] = Field(default_factory=list)


class LaborStatistics(BaseModel):
    month: str
    attendance_total: int = 0
    normal_count: int = 0
    late_count: int = 0
    early_leave_count: int = 0
    absent_count: int = 0
    leave_count: int = 0
    overtime_count: int = 0
    by_team: list[NameCount] = Field(default_factory=list)
    by_trade: list[NameCount] = Field(default_factory=list)


class LaborWarning(BaseModel):
    type: WarningType
    target_id: str
    target_name: str
    person_id: str | None = None
    person_name: str = ""
    detail: str = ""
    due_date: date | None = None


class PersonArchive(BaseModel):
    person: PersonView
    company: LaborCompany | None = None
    team_history: list[TeamAssignment] = Field(default_factory=list)
    entries: list[LaborEntry] = Field(default_factory=list)
    exits: list[LaborExit] = Field(default_factory=list)
    attendance: list[Attendance] = Field(default_factory=list)
    leaves: list[Leave] = Field(default_factory=list)
    certificates: list[Certificate] = Field(default_factory=list)
    trainings: list[Training] = Field(default_factory=list)
    wages: list[Wage] = Field(default_factory=list)
    warnings: list[LaborWarning] = Field(default_factory=list)
    events: list[StatusEvent] = Field(default_factory=list)


# ---------------- 只读关联 ----------------


class WbsLookup(Protocol):
    def __call__(self, project_id: str, task_id: str) -> Any: ...


class SafetyTrainingLookup(Protocol):
    def __call__(self, project_id: str, training_id: str) -> Any: ...


class SiteLogLaborUsageLookup(Protocol):
    def __call__(self, project_id: str, team_id: str) -> list[SiteLogLaborUsage]: ...


# ---------------- Repository 协议 ----------------


class LaborRepository(Protocol):
    def list_companies(
        self, project_id: str, *, status: str | None = None, keyword: str | None = None
    ) -> list[LaborCompany]: ...
    def create_company(self, project_id: str, data: CompanyInput) -> LaborCompany: ...
    def get_company(self, project_id: str, company_id: str) -> LaborCompany: ...
    def update_company(
        self, project_id: str, company_id: str, data: CompanyPatch
    ) -> LaborCompany: ...
    def disable_company(
        self, project_id: str, company_id: str, data: StatusActionInput
    ) -> LaborCompany: ...

    def list_teams(
        self,
        project_id: str,
        *,
        status: str | None = None,
        company_id: str | None = None,
        keyword: str | None = None,
    ) -> list[Team]: ...
    def create_team(self, project_id: str, data: TeamInput) -> Team: ...
    def get_team(self, project_id: str, team_id: str) -> Team: ...
    def update_team(self, project_id: str, team_id: str, data: TeamPatch) -> Team: ...
    def assign_person(
        self, project_id: str, team_id: str, data: TeamAssignInput
    ) -> TeamAssignment: ...
    def transfer_out(
        self, project_id: str, team_id: str, data: TeamAssignInput
    ) -> TeamAssignment: ...
    def change_leader(
        self, project_id: str, team_id: str, data: LeaderChangeInput
    ) -> TeamAssignment: ...
    def team_members(self, project_id: str, team_id: str) -> list[PersonView]: ...
    def team_history(self, project_id: str, team_id: str) -> list[TeamAssignment]: ...

    def list_persons(
        self,
        project_id: str,
        *,
        status: str | None = None,
        company_id: str | None = None,
        team_id: str | None = None,
        trade: str | None = None,
        keyword: str | None = None,
    ) -> list[PersonView]: ...
    def create_person(self, project_id: str, data: PersonInput) -> PersonView: ...
    def get_person(self, project_id: str, person_id: str) -> PersonView: ...
    def update_person(self, project_id: str, person_id: str, data: PersonPatch) -> PersonView: ...
    def disable_person(
        self, project_id: str, person_id: str, data: PersonDisableInput
    ) -> PersonView: ...

    def list_entries(
        self, project_id: str, *, result: str | None = None, person_id: str | None = None
    ) -> list[LaborEntry]: ...
    def create_entry(self, project_id: str, data: EntryInput) -> LaborEntry: ...
    def accept_entry(
        self, project_id: str, entry_id: str, data: EntryAcceptInput
    ) -> LaborEntry: ...
    def list_exits(
        self, project_id: str, *, result: str | None = None, person_id: str | None = None
    ) -> list[LaborExit]: ...
    def create_exit(self, project_id: str, data: ExitInput) -> LaborExit: ...
    def accept_exit(self, project_id: str, exit_id: str, data: ExitAcceptInput) -> LaborExit: ...

    def list_certificates(
        self,
        project_id: str,
        *,
        person_id: str | None = None,
        verify_status: str | None = None,
        warning: str | None = None,
    ) -> list[Certificate]: ...
    def create_certificate(self, project_id: str, data: CertificateInput) -> Certificate: ...
    def get_certificate(self, project_id: str, certificate_id: str) -> Certificate: ...
    def update_certificate(
        self, project_id: str, certificate_id: str, data: CertificatePatch
    ) -> Certificate: ...
    def verify_certificate(
        self, project_id: str, certificate_id: str, data: CertificateVerifyInput
    ) -> Certificate: ...

    def list_attendance(
        self,
        project_id: str,
        *,
        attendance_date: date | None = None,
        person_id: str | None = None,
        team_id: str | None = None,
        trade: str | None = None,
        status: str | None = None,
        month: str | None = None,
    ) -> list[Attendance]: ...
    def create_attendance(self, project_id: str, data: AttendanceInput) -> Attendance: ...
    def correct_attendance(
        self, project_id: str, attendance_id: str, data: AttendanceCorrectionInput
    ) -> Attendance: ...

    def list_leaves(
        self,
        project_id: str,
        *,
        status: str | None = None,
        person_id: str | None = None,
    ) -> list[Leave]: ...
    def create_leave(self, project_id: str, data: LeaveInput) -> Leave: ...
    def approve_leave(self, project_id: str, leave_id: str, data: LeaveApproveInput) -> Leave: ...

    def list_trainings(
        self, project_id: str, *, type: str | None = None, person_id: str | None = None
    ) -> list[Training]: ...
    def create_training(self, project_id: str, data: TrainingPlanInput) -> Training: ...
    def record_training(
        self, project_id: str, training_id: str, data: TrainingRecordInput
    ) -> Training: ...

    def list_wages(
        self,
        project_id: str,
        *,
        month: str | None = None,
        person_id: str | None = None,
        status: str | None = None,
    ) -> list[Wage]: ...
    def create_wage(self, project_id: str, data: WageInput) -> Wage: ...
    def update_wage(self, project_id: str, wage_id: str, data: WagePatch) -> Wage: ...
    def correct_wage(self, project_id: str, wage_id: str, data: WageCorrectionInput) -> Wage: ...
    def advance_wage(
        self, project_id: str, wage_id: str, action: str, data: WageActionInput
    ) -> Wage: ...
    def delete_wage(self, project_id: str, wage_id: str) -> dict[str, bool]: ...

    def overview(self, project_id: str) -> LaborOverview: ...
    def statistics(self, project_id: str, *, month: str | None = None) -> LaborStatistics: ...
    def warnings(self, project_id: str) -> list[LaborWarning]: ...
    def archive(self, project_id: str, person_id: str) -> PersonArchive: ...


class InMemoryLaborRepository:
    """进程内施工劳务仓储：单锁保护全部读写，先校验后写入，历史只追加。"""

    def __init__(
        self,
        wbs_lookup: WbsLookup | None = None,
        safety_training_lookup: SafetyTrainingLookup | None = None,
        site_log_labor_usage_lookup: SiteLogLaborUsageLookup | None = None,
    ) -> None:
        self._companies: dict[str, dict[str, LaborCompany]] = {}
        self._teams: dict[str, dict[str, Team]] = {}
        self._persons: dict[str, dict[str, Person]] = {}
        self._assignments: dict[str, list[TeamAssignment]] = {}
        self._entries: dict[str, dict[str, LaborEntry]] = {}
        self._exits: dict[str, dict[str, LaborExit]] = {}
        self._certificates: dict[str, dict[str, Certificate]] = {}
        self._attendances: dict[str, dict[str, Attendance]] = {}
        self._leaves: dict[str, dict[str, Leave]] = {}
        self._trainings: dict[str, dict[str, Training]] = {}
        self._wages: dict[str, dict[str, Wage]] = {}
        self._sequences: dict[str, dict[str, int]] = {}
        self._lock = RLock()
        self._wbs_lookup = wbs_lookup
        self._safety_training_lookup = safety_training_lookup
        self._site_log_labor_usage_lookup = site_log_labor_usage_lookup

    # ---------- 内部工具 ----------
    def _co(self, project_id: str) -> dict[str, LaborCompany]:
        return self._companies.setdefault(project_id, {})

    def _tm(self, project_id: str) -> dict[str, Team]:
        return self._teams.setdefault(project_id, {})

    def _pe(self, project_id: str) -> dict[str, Person]:
        return self._persons.setdefault(project_id, {})

    def _as(self, project_id: str) -> list[TeamAssignment]:
        return self._assignments.setdefault(project_id, [])

    def _en(self, project_id: str) -> dict[str, LaborEntry]:
        return self._entries.setdefault(project_id, {})

    def _ex(self, project_id: str) -> dict[str, LaborExit]:
        return self._exits.setdefault(project_id, {})

    def _ce(self, project_id: str) -> dict[str, Certificate]:
        return self._certificates.setdefault(project_id, {})

    def _at(self, project_id: str) -> dict[str, Attendance]:
        return self._attendances.setdefault(project_id, {})

    def _lv(self, project_id: str) -> dict[str, Leave]:
        return self._leaves.setdefault(project_id, {})

    def _tr(self, project_id: str) -> dict[str, Training]:
        return self._trainings.setdefault(project_id, {})

    def _wa(self, project_id: str) -> dict[str, Wage]:
        return self._wages.setdefault(project_id, {})

    def _next_code(self, project_id: str, kind: str) -> str:
        """编号按项目+天数独立自增；只在锁内调用，删除记录后也不复用。"""
        prefix = CODE_PREFIXES[kind]
        day = _today().strftime("%Y%m%d")
        key = f"{prefix}-{day}"
        counters = self._sequences.setdefault(project_id, {})
        sequence = counters.get(key, 0) + 1
        counters[key] = sequence
        return f"{key}-{sequence:04d}"

    @staticmethod
    def _copy[T: BaseModel](model: T) -> T:
        return model.model_copy(deep=True)

    @staticmethod
    def _find_by_key[T: BaseModel](bucket: dict[str, T], key: str, value: str | None) -> T | None:
        if not value:
            return None
        for record in bucket.values():
            if getattr(record, key, None) == value:
                return record
        return None

    @staticmethod
    def _patched[T: BaseModel](model: T, patch: BaseModel) -> T:
        changes = {name: value for name, value in patch.model_dump(exclude_unset=True).items()}
        return model.model_copy(update=changes) if changes else model

    @staticmethod
    def _transition(
        table: dict[str, tuple[str, ...]], current: str, target: str, label: str
    ) -> None:
        allowed = table.get(current, ())
        if target not in allowed:
            raise ConflictError(f"{label}不允许从 {current} 变更为 {target}")

    @staticmethod
    def _event(
        action: str,
        to_status: str,
        *,
        from_status: str | None = None,
        operator: str = "",
        note: str = "",
        at: datetime | None = None,
    ) -> StatusEvent:
        return StatusEvent(
            action=action,
            from_status=from_status,
            to_status=to_status,
            operator=operator,
            note=note,
            created_at=at or _now(),
        )

    def _person_view(self, person: Person) -> PersonView:
        """把内部人员档案转换成对外脱敏视图，敏感字段一律掩码。"""
        return PersonView(
            id=person.id,
            project_id=person.project_id,
            code=person.code,
            name=person.name,
            gender=person.gender,
            phone=_mask_phone(person.phone) if person.phone else "",
            id_number=_mask_id_number(person.id_number) if person.id_number else "",
            unit=person.unit,
            company_id=person.company_id,
            company_name=person.company_name,
            team_id=person.team_id,
            team_name=person.team_name,
            trade=person.trade,
            position=person.position,
            skill_level=person.skill_level,
            contact=person.contact,
            emergency_phone=(_mask_phone(person.emergency_phone) if person.emergency_phone else ""),
            status=person.status,
            note=person.note,
            attachments=list(person.attachments),
            status_events=list(person.status_events),
            created_at=person.created_at,
            updated_at=person.updated_at,
        )

    def _company_or_404(self, project_id: str, company_id: str) -> LaborCompany:
        record = self._co(project_id).get(company_id)
        if record is None:
            raise NotFoundError("劳务公司不存在")
        return record

    def _team_or_404(self, project_id: str, team_id: str) -> Team:
        record = self._tm(project_id).get(team_id)
        if record is None:
            raise NotFoundError("班组不存在")
        return record

    def _person_or_404(self, project_id: str, person_id: str) -> Person:
        record = self._pe(project_id).get(person_id)
        if record is None:
            raise NotFoundError("人员档案不存在")
        return record

    def _entry_or_404(self, project_id: str, entry_id: str) -> LaborEntry:
        record = self._en(project_id).get(entry_id)
        if record is None:
            raise NotFoundError("进场记录不存在")
        return record

    def _exit_or_404(self, project_id: str, exit_id: str) -> LaborExit:
        record = self._ex(project_id).get(exit_id)
        if record is None:
            raise NotFoundError("退场记录不存在")
        return record

    def _cert_or_404(self, project_id: str, certificate_id: str) -> Certificate:
        record = self._ce(project_id).get(certificate_id)
        if record is None:
            raise NotFoundError("证书档案不存在")
        return record

    def _att_or_404(self, project_id: str, attendance_id: str) -> Attendance:
        record = self._at(project_id).get(attendance_id)
        if record is None:
            raise NotFoundError("考勤记录不存在")
        return record

    def _leave_or_404(self, project_id: str, leave_id: str) -> Leave:
        record = self._lv(project_id).get(leave_id)
        if record is None:
            raise NotFoundError("请假记录不存在")
        return record

    def _training_or_404(self, project_id: str, training_id: str) -> Training:
        record = self._tr(project_id).get(training_id)
        if record is None:
            raise NotFoundError("培训记录不存在")
        return record

    def _wage_or_404(self, project_id: str, wage_id: str) -> Wage:
        record = self._wa(project_id).get(wage_id)
        if record is None:
            raise NotFoundError("工资台账不存在")
        return record

    def _company_name(self, project_id: str, company_id: str | None) -> str:
        if not company_id:
            return ""
        company = self._co(project_id).get(company_id)
        return company.name if company is not None else ""

    def _team_name(self, project_id: str, team_id: str | None) -> str:
        if not team_id:
            return ""
        team = self._tm(project_id).get(team_id)
        return team.name if team is not None else ""

    @staticmethod
    def _require_phone(value: str, field: str) -> None:
        if value and not _PHONE_PATTERN.match(value):
            raise BusinessRuleError(f"{field}格式不正确", details=[{"field": field}])

    @staticmethod
    def _validate_id_number(value: str, field: str = "id_number") -> None:
        if value and not _valid_id_number(value):
            raise BusinessRuleError("身份证号码格式或校验位不正确", details=[{"field": field}])

    def _require_wbs(self, project_id: str, task_id: str | None) -> tuple[str, str]:
        if not task_id or self._wbs_lookup is None:
            return "", ""
        task = self._wbs_lookup(project_id, task_id)
        if task is None:
            raise BusinessRuleError("关联的 WBS 任务不存在", details=[{"field": "wbs_task_id"}])
        return str(getattr(task, "code", "")), str(getattr(task, "name", ""))

    def _require_safety_training(self, project_id: str, training_id: str | None) -> tuple[str, str]:
        """安全培训只读关联：只读取展示字段，绝不修改安全模块记录。"""
        if not training_id or self._safety_training_lookup is None:
            return "", ""
        record = self._safety_training_lookup(project_id, training_id)
        if record is None:
            raise BusinessRuleError(
                "关联的安全培训记录不存在", details=[{"field": "safety_training_id"}]
            )
        name = str(
            getattr(record, "topic", "")
            or getattr(record, "title", "")
            or getattr(record, "name", "")
            or getattr(record, "theme", "")
        )
        return str(getattr(record, "id", training_id)), name

    # ---------- 劳务公司 ----------
    def list_companies(
        self, project_id: str, *, status: str | None = None, keyword: str | None = None
    ) -> list[LaborCompany]:
        with self._lock:
            items = list(self._co(project_id).values())
        if status:
            items = [item for item in items if item.status == status]
        if keyword:
            items = [
                item
                for item in items
                if _contains(item.name, keyword)
                or _contains(item.credit_code, keyword)
                or _contains(item.contact, keyword)
            ]
        return [self._copy(item) for item in reversed(items)]

    def create_company(self, project_id: str, data: CompanyInput) -> LaborCompany:
        if not _USCC_PATTERN.match(data.credit_code):
            raise BusinessRuleError(
                "统一社会信用代码格式不正确", details=[{"field": "credit_code"}]
            )
        self._require_phone(data.phone, "phone")
        with self._lock:
            bucket = self._co(project_id)
            existing = self._find_by_key(bucket, "idempotency_key", data.idempotency_key)
            if existing is not None:
                return self._copy(existing)
            for item in bucket.values():
                if item.credit_code == data.credit_code:
                    raise ConflictError("统一社会信用代码已存在")
            moment = _now()
            record = LaborCompany(
                id=str(uuid4()),
                project_id=project_id,
                code=self._next_code(project_id, "company"),
                name=data.name,
                credit_code=data.credit_code,
                legal_representative=data.legal_representative,
                contact=data.contact,
                phone=data.phone,
                qualification_level=data.qualification_level,
                qualification_expiry=data.qualification_expiry,
                status="active",
                note=data.note,
                idempotency_key=data.idempotency_key,
                created_at=moment,
                updated_at=moment,
            )
            record.status_events = [
                self._event("create", "active", operator="", note="劳务公司建档")
            ]
            bucket[record.id] = record
            return self._copy(record)

    def get_company(self, project_id: str, company_id: str) -> LaborCompany:
        with self._lock:
            return self._copy(self._company_or_404(project_id, company_id))

    def update_company(self, project_id: str, company_id: str, data: CompanyPatch) -> LaborCompany:
        if data.phone is not None:
            self._require_phone(data.phone, "phone")
        with self._lock:
            bucket = self._co(project_id)
            record = self._company_or_404(project_id, company_id)
            if record.status == "inactive":
                raise ConflictError("已停用的劳务公司不能修改")
            updated = self._patched(record, data).model_copy(update={"updated_at": _now()})
            bucket[company_id] = updated
            return self._copy(updated)

    def disable_company(
        self, project_id: str, company_id: str, data: StatusActionInput
    ) -> LaborCompany:
        with self._lock:
            bucket = self._co(project_id)
            record = self._company_or_404(project_id, company_id)
            if record.status == "inactive":
                raise ConflictError("劳务公司已停用，不能重复停用")
            updated = record.model_copy(
                update={
                    "status": "inactive",
                    "updated_at": _now(),
                    "status_events": _push(
                        record.status_events,
                        self._event(
                            "disable",
                            "inactive",
                            from_status=record.status,
                            operator=data.operator,
                            note=data.note,
                        ),
                    ),
                }
            )
            bucket[company_id] = updated
            return self._copy(updated)

    # ---------- 班组 ----------
    def list_teams(
        self,
        project_id: str,
        *,
        status: str | None = None,
        company_id: str | None = None,
        keyword: str | None = None,
    ) -> list[Team]:
        with self._lock:
            items = list(self._tm(project_id).values())
        if status:
            items = [item for item in items if item.status == status]
        if company_id:
            items = [item for item in items if item.company_id == company_id]
        if keyword:
            items = [
                item
                for item in items
                if _contains(item.name, keyword)
                or _contains(item.code, keyword)
                or _contains(item.leader, keyword)
                or _contains(item.trade, keyword)
            ]
        return [self._copy(item) for item in reversed(items)]

    def create_team(self, project_id: str, data: TeamInput) -> Team:
        with self._lock:
            bucket = self._tm(project_id)
            existing = self._find_by_key(bucket, "idempotency_key", data.idempotency_key)
            if existing is not None:
                return self._copy(existing)
            for item in bucket.values():
                if item.name == data.name:
                    raise ConflictError("班组名称已存在")
            moment = _now()
            record = Team(
                id=str(uuid4()),
                project_id=project_id,
                code=self._next_code(project_id, "team"),
                name=data.name,
                company_id=data.company_id,
                company_name=self._company_name(project_id, data.company_id),
                leader=data.leader,
                trade=data.trade,
                work_area=data.work_area,
                planned_count=data.planned_count,
                current_count=0,
                status="active",
                note=data.note,
                idempotency_key=data.idempotency_key,
                created_at=moment,
                updated_at=moment,
            )
            record.status_events = [self._event("create", "active", note="班组建档")]
            bucket[record.id] = record
            return self._copy(record)

    def get_team(self, project_id: str, team_id: str) -> Team:
        with self._lock:
            team = self._copy(self._team_or_404(project_id, team_id))
        # 跨仓储反向查询在 Labor 锁释放后执行，避免 Labor 锁 → SiteLog 锁反转；
        # 摘要由 Lookup 从施工日志原始只读快照构建，不回调劳务仓储，防止递归。
        usages = (
            self._site_log_labor_usage_lookup(project_id, team_id)
            if self._site_log_labor_usage_lookup
            else []
        )
        return team.model_copy(update={"site_log_usages": usages}, deep=True)

    def update_team(self, project_id: str, team_id: str, data: TeamPatch) -> Team:
        with self._lock:
            bucket = self._tm(project_id)
            record = self._team_or_404(project_id, team_id)
            if record.status == "inactive":
                raise ConflictError("已停用的班组不能修改")
            if data.company_id is not None:
                data = data.model_copy(
                    update={"company_name": self._company_name(project_id, data.company_id)}
                )
            updated = self._patched(record, data).model_copy(update={"updated_at": _now()})
            bucket[team_id] = updated
            return self._copy(updated)

    def _active_team_person(self, project_id: str, person_id: str) -> Team | None:
        person = self._person_or_404(project_id, person_id)
        if not person.team_id:
            return None
        return self._tm(project_id).get(person.team_id)

    def _sync_team_count(self, project_id: str, team_id: str) -> None:
        team = self._tm(project_id).get(team_id)
        if team is None:
            return
        count = sum(1 for p in self._pe(project_id).values() if p.team_id == team_id)
        self._tm(project_id)[team_id] = team.model_copy(
            update={"current_count": count, "updated_at": _now()}
        )

    def assign_person(self, project_id: str, team_id: str, data: TeamAssignInput) -> TeamAssignment:
        """人员分配至班组。同一项目内一人只能属于一个有效班组，调整保留历史。"""
        with self._lock:
            team = self._team_or_404(project_id, team_id)
            if team.status == "inactive":
                raise ConflictError("不能向已停用班组分配人员")
            person = self._person_or_404(project_id, data.person_id)
            if person.status == "disabled":
                raise ConflictError("已停用人员不能分配到班组")
            if person.team_id == team_id:
                raise ConflictError("人员已在该班组中")
            previous = self._active_team_person(project_id, data.person_id)
            now = _now()
            updated_person = person.model_copy(
                update={
                    "team_id": team_id,
                    "team_name": team.name,
                    "updated_at": now,
                    "status_events": _push(
                        person.status_events,
                        self._event(
                            "team_assign",
                            person.status,
                            from_status=person.status,
                            operator=data.operator,
                            note=data.note,
                            at=now,
                        ),
                    ),
                }
            )
            self._pe(project_id)[data.person_id] = updated_person
            if previous is not None:
                self._sync_team_count(project_id, previous.id)
            self._sync_team_count(project_id, team_id)
            assignment = TeamAssignment(
                id=str(uuid4()),
                project_id=project_id,
                person_id=person.id,
                person_name=person.name,
                team_id=team_id,
                team_name=team.name,
                change_type="assign" if previous is None else "transfer_in",
                from_team_id=previous.id if previous is not None else None,
                from_team_name=previous.name if previous is not None else "",
                operator=data.operator,
                note=data.note,
                created_at=now,
            )
            self._as(project_id).append(assignment)
            return self._copy(assignment)

    def transfer_out(self, project_id: str, team_id: str, data: TeamAssignInput) -> TeamAssignment:
        """人员调出班组：仅清理当前归属，保留全部历史。"""
        with self._lock:
            team = self._team_or_404(project_id, team_id)
            person = self._person_or_404(project_id, data.person_id)
            if person.team_id != team_id:
                raise ConflictError("人员不在该班组中，不能调出")
            now = _now()
            updated_person = person.model_copy(
                update={
                    "team_id": None,
                    "team_name": "",
                    "updated_at": now,
                    "status_events": _push(
                        person.status_events,
                        self._event(
                            "team_transfer_out",
                            person.status,
                            from_status=person.status,
                            operator=data.operator,
                            note=data.note,
                            at=now,
                        ),
                    ),
                }
            )
            self._pe(project_id)[data.person_id] = updated_person
            self._sync_team_count(project_id, team_id)
            assignment = TeamAssignment(
                id=str(uuid4()),
                project_id=project_id,
                person_id=person.id,
                person_name=person.name,
                team_id=team_id,
                team_name=team.name,
                change_type="transfer_out",
                from_team_id=team_id,
                from_team_name=team.name,
                operator=data.operator,
                note=data.note,
                created_at=now,
            )
            self._as(project_id).append(assignment)
            return self._copy(assignment)

    def change_leader(
        self, project_id: str, team_id: str, data: LeaderChangeInput
    ) -> TeamAssignment:
        with self._lock:
            bucket = self._tm(project_id)
            team = self._team_or_404(project_id, team_id)
            if team.status == "inactive":
                raise ConflictError("已停用班组不能变更班组长")
            old_leader = team.leader
            leader_note = f"班组长由 {old_leader or '未设置'} 变更为 {data.leader}；{data.note}"
            now = _now()
            updated = team.model_copy(
                update={
                    "leader": data.leader,
                    "updated_at": now,
                    "status_events": _push(
                        team.status_events,
                        self._event(
                            "leader_change",
                            team.status,
                            from_status=team.status,
                            operator=data.operator,
                            note=leader_note,
                            at=now,
                        ),
                    ),
                }
            )
            bucket[team_id] = updated
            assignment = TeamAssignment(
                id=str(uuid4()),
                project_id=project_id,
                person_id="",
                person_name=data.leader,
                team_id=team_id,
                team_name=team.name,
                change_type="leader_change",
                operator=data.operator,
                note=data.note,
                created_at=now,
            )
            self._as(project_id).append(assignment)
            return self._copy(assignment)

    def team_members(self, project_id: str, team_id: str) -> list[PersonView]:
        with self._lock:
            self._team_or_404(project_id, team_id)
            items = [p for p in self._pe(project_id).values() if p.team_id == team_id]
        return [self._person_view(item) for item in items]

    def team_history(self, project_id: str, team_id: str) -> list[TeamAssignment]:
        with self._lock:
            self._team_or_404(project_id, team_id)
            items = [
                item
                for item in self._as(project_id)
                if item.team_id == team_id or item.from_team_id == team_id
            ]
        return [self._copy(item) for item in items]

    # ---------- 人员档案 ----------
    def list_persons(
        self,
        project_id: str,
        *,
        status: str | None = None,
        company_id: str | None = None,
        team_id: str | None = None,
        trade: str | None = None,
        keyword: str | None = None,
    ) -> list[PersonView]:
        with self._lock:
            items = list(self._pe(project_id).values())
        if status:
            items = [item for item in items if item.status == status]
        if company_id:
            items = [item for item in items if item.company_id == company_id]
        if team_id:
            items = [item for item in items if item.team_id == team_id]
        if trade:
            items = [item for item in items if item.trade == trade]
        if keyword:
            items = [
                item
                for item in items
                if _contains(item.name, keyword)
                or _contains(item.code, keyword)
                or _contains(item.unit, keyword)
                or _contains(item.trade, keyword)
                or _contains(item.position, keyword)
            ]
        items.sort(key=lambda item: item.created_at, reverse=True)
        return [self._person_view(item) for item in items]

    def create_person(self, project_id: str, data: PersonInput) -> PersonView:
        self._validate_id_number(data.id_number)
        self._require_phone(data.phone, "phone")
        self._require_phone(data.emergency_phone, "emergency_phone")
        with self._lock:
            bucket = self._pe(project_id)
            existing = self._find_by_key(bucket, "idempotency_key", data.idempotency_key)
            if existing is not None:
                return self._person_view(existing)
            if data.company_id:
                self._company_or_404(project_id, data.company_id)
            if data.team_id:
                self._team_or_404(project_id, data.team_id)
            moment = _now()
            record = Person(
                id=str(uuid4()),
                project_id=project_id,
                code=self._next_code(project_id, "person"),
                name=data.name,
                gender=data.gender,
                phone=data.phone,
                id_number=data.id_number,
                unit=data.unit,
                company_id=data.company_id,
                company_name=self._company_name(project_id, data.company_id),
                team_id=data.team_id,
                team_name=self._team_name(project_id, data.team_id),
                trade=data.trade,
                position=data.position,
                skill_level=data.skill_level,
                contact=data.contact,
                emergency_phone=data.emergency_phone,
                status="registered",
                note=data.note,
                attachments=list(data.attachments),
                idempotency_key=data.idempotency_key,
                created_at=moment,
                updated_at=moment,
            )
            record.status_events = [self._event("create", "registered", note="人员档案建档")]
            if data.team_id:
                record.status_events.append(
                    self._event("team_assign", "registered", note="建档时分配班组")
                )
                self._sync_team_count(project_id, data.team_id)
            bucket[record.id] = record
            return self._person_view(record)

    def get_person(self, project_id: str, person_id: str) -> PersonView:
        with self._lock:
            return self._person_view(self._person_or_404(project_id, person_id))

    def update_person(self, project_id: str, person_id: str, data: PersonPatch) -> PersonView:
        if data.id_number is not None:
            self._validate_id_number(data.id_number)
        if data.phone is not None:
            self._require_phone(data.phone, "phone")
        if data.emergency_phone is not None:
            self._require_phone(data.emergency_phone, "emergency_phone")
        with self._lock:
            bucket = self._pe(project_id)
            record = self._person_or_404(project_id, person_id)
            if record.status == "disabled":
                raise ConflictError("已停用人员档案不能修改")
            if data.company_id is not None and data.company_id:
                self._company_or_404(project_id, data.company_id)
                data = data.model_copy(
                    update={"company_name": self._company_name(project_id, data.company_id)}
                )
            updated = self._patched(record, data).model_copy(update={"updated_at": _now()})
            bucket[person_id] = updated
            return self._person_view(updated)

    def disable_person(
        self, project_id: str, person_id: str, data: PersonDisableInput
    ) -> PersonView:
        with self._lock:
            bucket = self._pe(project_id)
            person = self._person_or_404(project_id, person_id)
            if person.status == "disabled":
                raise ConflictError("人员已停用，不能重复停用")
            updated = person.model_copy(
                update={
                    "status": "disabled",
                    "updated_at": _now(),
                    "status_events": _push(
                        person.status_events,
                        self._event(
                            "disable",
                            "disabled",
                            from_status=person.status,
                            operator=data.operator,
                            note=data.note,
                        ),
                    ),
                }
            )
            bucket[person_id] = updated
            return self._person_view(updated)

    # ---------- 进场 ----------
    def list_entries(
        self, project_id: str, *, result: str | None = None, person_id: str | None = None
    ) -> list[LaborEntry]:
        with self._lock:
            items = list(self._en(project_id).values())
        if result == "pending":
            items = [item for item in items if item.result == "pending"]
        elif result:
            items = [item for item in items if item.result == result]
        if person_id:
            items = [item for item in items if item.person_id == person_id]
        return [self._copy(item) for item in reversed(items)]

    def create_entry(self, project_id: str, data: EntryInput) -> LaborEntry:
        with self._lock:
            bucket = self._en(project_id)
            existing = self._find_by_key(bucket, "idempotency_key", data.idempotency_key)
            if existing is not None:
                return self._copy(existing)
            person = self._person_or_404(project_id, data.person_id)
            if person.status == "disabled":
                raise ConflictError("已停用人员不能发起进场申请")
            if person.status in ("active", "pending_entry"):
                raise ConflictError("人员已在场或存在待审核进场申请，不能重复申请进场")
            moment = _now()
            record = LaborEntry(
                id=str(uuid4()),
                project_id=project_id,
                code=self._next_code(project_id, "entry"),
                person_id=person.id,
                person_code=person.code,
                person_name=person.name,
                company_id=data.company_id or person.company_id,
                company_name=self._company_name(project_id, data.company_id or person.company_id),
                team_id=data.team_id or person.team_id,
                team_name=self._team_name(project_id, data.team_id or person.team_id),
                trade=data.trade or person.trade,
                position=data.position or person.position,
                entry_date=data.entry_date,
                id_checked=data.id_checked,
                id_check_status=data.id_check_status,
                materials=list(data.materials),
                safety_education=data.safety_education,
                certificate_check=data.certificate_check,
                result="pending",
                note=data.note,
                idempotency_key=data.idempotency_key,
                created_at=moment,
                updated_at=moment,
            )
            record.status_events = [self._event("submit", "pending", note="进场申请提交")]
            bucket[record.id] = record
            # 人员进入待审核状态
            self._pe(project_id)[person.id] = person.model_copy(
                update={
                    "status": "pending_entry",
                    "updated_at": moment,
                    "status_events": _push(
                        person.status_events,
                        self._event("entry_submit", "pending_entry", from_status=person.status),
                    ),
                }
            )
            return self._copy(record)

    def accept_entry(self, project_id: str, entry_id: str, data: EntryAcceptInput) -> LaborEntry:
        with self._lock:
            bucket = self._en(project_id)
            entry = self._entry_or_404(project_id, entry_id)
            if entry.result != "pending":
                raise ConflictError("进场申请已审核，不能重复审核")
            self._transition(_ENTRY_TRANSITIONS, entry.result, data.result, "进场审核")
            if data.result == "passed":
                person = self._person_or_404(project_id, entry.person_id)
                if person.status == "disabled":
                    raise ConflictError("人员已停用，不能审核通过进场")
                self._pe(project_id)[person.id] = person.model_copy(
                    update={
                        "status": "active",
                        "company_id": entry.company_id or person.company_id,
                        "company_name": entry.company_name or person.company_name,
                        "team_id": entry.team_id or person.team_id,
                        "team_name": entry.team_name or person.team_name,
                        "trade": entry.trade or person.trade,
                        "position": entry.position or person.position,
                        "updated_at": _now(),
                        "status_events": _push(
                            person.status_events,
                            self._event(
                                "entry_passed",
                                "active",
                                from_status=person.status,
                                operator=data.acceptor,
                                note=data.opinion,
                                at=data.accepted_at,
                            ),
                        ),
                    }
                )
                if entry.team_id:
                    self._sync_team_count(project_id, entry.team_id)
            else:
                person = self._person_or_404(project_id, entry.person_id)
                self._pe(project_id)[person.id] = person.model_copy(
                    update={
                        "status": "registered",
                        "updated_at": _now(),
                        "status_events": _push(
                            person.status_events,
                            self._event(
                                "entry_rejected",
                                "registered",
                                from_status=person.status,
                                operator=data.acceptor,
                                note=data.reason,
                                at=data.accepted_at,
                            ),
                        ),
                    }
                )
            updated = entry.model_copy(
                update={
                    "result": data.result,
                    "acceptor": data.acceptor,
                    "opinion": data.opinion,
                    "reason": data.reason,
                    "accepted_at": data.accepted_at or _now(),
                    "updated_at": _now(),
                    "status_events": _push(
                        entry.status_events,
                        self._event(
                            "accept",
                            data.result,
                            from_status="pending",
                            operator=data.acceptor,
                            note=data.opinion or data.reason,
                            at=data.accepted_at,
                        ),
                    ),
                }
            )
            bucket[entry_id] = updated
            return self._copy(updated)

    # ---------- 退场 ----------
    def list_exits(
        self, project_id: str, *, result: str | None = None, person_id: str | None = None
    ) -> list[LaborExit]:
        with self._lock:
            items = list(self._ex(project_id).values())
        if result == "pending":
            items = [item for item in items if item.result == "pending"]
        elif result:
            items = [item for item in items if item.result == result]
        if person_id:
            items = [item for item in items if item.person_id == person_id]
        return [self._copy(item) for item in reversed(items)]

    def create_exit(self, project_id: str, data: ExitInput) -> LaborExit:
        with self._lock:
            bucket = self._ex(project_id)
            existing = self._find_by_key(bucket, "idempotency_key", data.idempotency_key)
            if existing is not None:
                return self._copy(existing)
            person = self._person_or_404(project_id, data.person_id)
            if person.status != "active":
                raise ConflictError("只有在场人员才能发起退场申请")
            for item in bucket.values():
                if item.person_id == person.id and item.result == "pending":
                    raise ConflictError("人员已存在待审核退场申请")
            unpaid = sum(
                1
                for wage in self._wa(project_id).values()
                if wage.person_id == person.id and wage.status not in ("paid", "cancelled")
            )
            pending_attendance = sum(
                1
                for record in self._at(project_id).values()
                if record.person_id == person.id and record.attendance_date >= data.exit_date
            )
            moment = _now()
            record = LaborExit(
                id=str(uuid4()),
                project_id=project_id,
                code=self._next_code(project_id, "exit"),
                person_id=person.id,
                person_code=person.code,
                person_name=person.name,
                exit_date=data.exit_date,
                reason=data.reason,
                team_handling=data.team_handling,
                materials=list(data.materials),
                unpaid_wage_count=unpaid,
                pending_attendance_count=pending_attendance,
                result="pending",
                note=data.note,
                idempotency_key=data.idempotency_key,
                created_at=moment,
                updated_at=moment,
            )
            record.status_events = [self._event("submit", "pending", note="退场申请提交")]
            bucket[record.id] = record
            return self._copy(record)

    def accept_exit(self, project_id: str, exit_id: str, data: ExitAcceptInput) -> LaborExit:
        with self._lock:
            bucket = self._ex(project_id)
            exit_record = self._exit_or_404(project_id, exit_id)
            if exit_record.result != "pending":
                raise ConflictError("退场申请已审核，不能重复审核")
            self._transition(_EXIT_TRANSITIONS, exit_record.result, data.result, "退场审核")
            if data.result == "passed":
                person = self._person_or_404(project_id, exit_record.person_id)
                previous_team = person.team_id
                self._pe(project_id)[person.id] = person.model_copy(
                    update={
                        "status": "exited",
                        "team_id": None,
                        "team_name": "",
                        "updated_at": _now(),
                        "status_events": _push(
                            person.status_events,
                            self._event(
                                "exit_passed",
                                "exited",
                                from_status=person.status,
                                operator=data.acceptor,
                                note=data.opinion,
                                at=data.accepted_at,
                            ),
                        ),
                    }
                )
                if previous_team:
                    self._sync_team_count(project_id, previous_team)
                # 记录班组处理历史
                self._as(project_id).append(
                    TeamAssignment(
                        id=str(uuid4()),
                        project_id=project_id,
                        person_id=person.id,
                        person_name=person.name,
                        team_id=previous_team or "",
                        team_name=exit_record.team_handling or "退场处理",
                        change_type="transfer_out",
                        from_team_id=previous_team,
                        from_team_name=person.team_name,
                        operator=data.acceptor,
                        note=f"退场审核通过；{exit_record.team_handling}",
                        created_at=data.accepted_at or _now(),
                    )
                )
            updated = exit_record.model_copy(
                update={
                    "result": data.result,
                    "acceptor": data.acceptor,
                    "opinion": data.opinion,
                    "reason_rejected": data.reason,
                    "accepted_at": data.accepted_at or _now(),
                    "updated_at": _now(),
                    "status_events": _push(
                        exit_record.status_events,
                        self._event(
                            "accept",
                            data.result,
                            from_status="pending",
                            operator=data.acceptor,
                            note=data.opinion or data.reason,
                            at=data.accepted_at,
                        ),
                    ),
                }
            )
            bucket[exit_id] = updated
            return self._copy(updated)

    # ---------- 证书 ----------
    def list_certificates(
        self,
        project_id: str,
        *,
        person_id: str | None = None,
        verify_status: str | None = None,
        warning: str | None = None,
    ) -> list[Certificate]:
        with self._lock:
            items = list(self._ce(project_id).values())
        if person_id:
            items = [item for item in items if item.person_id == person_id]
        if verify_status:
            items = [item for item in items if item.verify_status == verify_status]
        if warning:
            items = [item for item in items if warning in self._cert_warning_kinds(item)]
        return [self._copy(item) for item in reversed(items)]

    @staticmethod
    def _cert_warning_kinds(cert: Certificate) -> set[str]:
        """一张证书可以同时存在核验与有效期两类预警，互不掩盖。"""
        kinds: set[str] = set()
        if cert.verify_status == "unverified":
            kinds.add("unverified")
        elif cert.verify_status == "rejected":
            kinds.add("rejected")
        today = _today()
        if cert.expiry_date < today:
            kinds.add("expired")
        elif cert.expiry_date - today <= timedelta(days=_CERT_WARNING_DAYS):
            kinds.add("expiring")
        return kinds

    @staticmethod
    def _cert_warning_of(cert: Certificate) -> str | None:
        """列表筛选使用单一主预警：有效期优先于核验状态。"""
        kinds = InMemoryLaborRepository._cert_warning_kinds(cert)
        for kind in ("expired", "expiring", "rejected", "unverified"):
            if kind in kinds:
                return kind
        return None

    def create_certificate(self, project_id: str, data: CertificateInput) -> Certificate:
        if data.expiry_date < _today():
            raise BusinessRuleError("证书有效期不能早于今天", details=[{"field": "expiry_date"}])
        if data.issued_date and data.issued_date > data.expiry_date:
            raise BusinessRuleError("发证日期不能晚于有效期", details=[{"field": "issued_date"}])
        with self._lock:
            bucket = self._ce(project_id)
            existing = self._find_by_key(bucket, "idempotency_key", data.idempotency_key)
            if existing is not None:
                return self._copy(existing)
            person = self._person_or_404(project_id, data.person_id)
            for item in bucket.values():
                if item.person_id == person.id and item.number == data.number:
                    raise ConflictError("该人员的证书编号已存在")
            moment = _now()
            record = Certificate(
                id=str(uuid4()),
                project_id=project_id,
                code=self._next_code(project_id, "certificate"),
                person_id=person.id,
                person_code=person.code,
                person_name=person.name,
                name=data.name,
                number=data.number,
                issuer=data.issuer,
                type=data.type,
                level=data.level,
                issued_date=data.issued_date,
                expiry_date=data.expiry_date,
                verify_status="unverified",
                note=data.note,
                attachments=list(data.attachments),
                idempotency_key=data.idempotency_key,
                created_at=moment,
                updated_at=moment,
            )
            record.status_events = [self._event("create", "unverified", note="证书录入（未核验）")]
            bucket[record.id] = record
            return self._copy(record)

    def get_certificate(self, project_id: str, certificate_id: str) -> Certificate:
        with self._lock:
            return self._copy(self._cert_or_404(project_id, certificate_id))

    def update_certificate(
        self, project_id: str, certificate_id: str, data: CertificatePatch
    ) -> Certificate:
        with self._lock:
            bucket = self._ce(project_id)
            cert = self._cert_or_404(project_id, certificate_id)
            if data.expiry_date is not None:
                if data.expiry_date < _today():
                    raise BusinessRuleError(
                        "证书有效期不能早于今天", details=[{"field": "expiry_date"}]
                    )
                issued = data.issued_date if data.issued_date is not None else cert.issued_date
                if issued and issued > data.expiry_date:
                    raise BusinessRuleError(
                        "发证日期不能晚于有效期", details=[{"field": "issued_date"}]
                    )
            updated = self._patched(cert, data).model_copy(update={"updated_at": _now()})
            bucket[certificate_id] = updated
            return self._copy(updated)

    def verify_certificate(
        self, project_id: str, certificate_id: str, data: CertificateVerifyInput
    ) -> Certificate:
        """证书核验：仅记录内部核验状态，不代表政府监管平台或官方真伪验证。"""
        with self._lock:
            bucket = self._ce(project_id)
            cert = self._cert_or_404(project_id, certificate_id)
            if cert.verify_status in ("verified", "rejected"):
                raise ConflictError("证书已核验，不能重复改变终态")
            self._transition(_VERIFY_TRANSITIONS, cert.verify_status, data.status, "证书核验状态")
            updated = cert.model_copy(
                update={
                    "verify_status": data.status,
                    "verifier": data.verifier,
                    "updated_at": _now(),
                    "status_events": _push(
                        cert.status_events,
                        self._event(
                            "verify",
                            data.status,
                            from_status=cert.verify_status,
                            operator=data.verifier,
                            note=(data.note + "（内部核验，非官方平台验证）").strip(),
                        ),
                    ),
                }
            )
            bucket[certificate_id] = updated
            return self._copy(updated)

    # ---------- 考勤 ----------
    def _valid_attendance_time(self, check_in: datetime | None, check_out: datetime | None) -> bool:
        if check_in is None and check_out is None:
            return True
        if check_in is None or check_out is None:
            return True
        return check_out >= check_in

    def list_attendance(
        self,
        project_id: str,
        *,
        attendance_date: date | None = None,
        person_id: str | None = None,
        team_id: str | None = None,
        trade: str | None = None,
        status: str | None = None,
        month: str | None = None,
    ) -> list[Attendance]:
        with self._lock:
            items = list(self._at(project_id).values())
        if attendance_date:
            items = [item for item in items if item.attendance_date == attendance_date]
        if person_id:
            items = [item for item in items if item.person_id == person_id]
        if team_id:
            items = [item for item in items if item.team_id == team_id]
        if trade:
            items = [item for item in items if item.trade == trade]
        if status:
            items = [item for item in items if item.status == status]
        if month:
            if not _MONTH_PATTERN.match(month):
                raise BusinessRuleError("月份格式不正确", details=[{"field": "month"}])
            items = [item for item in items if item.attendance_date.strftime("%Y-%m") == month]
        return [self._copy(item) for item in reversed(items)]

    def create_attendance(self, project_id: str, data: AttendanceInput) -> Attendance:
        if not self._valid_attendance_time(data.check_in, data.check_out):
            raise BusinessRuleError("下班时间不能早于上班时间", details=[{"field": "check_out"}])
        with self._lock:
            bucket = self._at(project_id)
            person = self._person_or_404(project_id, data.person_id)
            if person.status in ("disabled", "exited"):
                raise ConflictError("已退场或停用人员不能新增考勤记录")
            if person.status != "active":
                raise ConflictError("未在场人员不能新增正常考勤记录")
            if data.status == "leave":
                approved = [
                    leave
                    for leave in self._lv(project_id).values()
                    if leave.person_id == person.id
                    and leave.status == "approved"
                    and leave.start_date <= data.attendance_date <= leave.end_date
                ]
                if not approved:
                    raise ConflictError("该日期无已审批通过的请假记录，不能创建请假考勤")
            else:
                for item in bucket.values():
                    if (
                        item.person_id == person.id
                        and item.attendance_date == data.attendance_date
                        and item.status != "leave"
                    ):
                        raise ConflictError("同一人员同一日期已存在有效考勤记录")
            moment = _now()
            record = Attendance(
                id=str(uuid4()),
                project_id=project_id,
                code=self._next_code(project_id, "attendance"),
                person_id=person.id,
                person_code=person.code,
                person_name=person.name,
                team_id=person.team_id,
                team_name=person.team_name,
                trade=person.trade,
                attendance_date=data.attendance_date,
                status=data.status,
                check_in=data.check_in,
                check_out=data.check_out,
                late=data.late,
                early_leave=data.early_leave,
                absent=data.absent,
                overtime_hours=data.overtime_hours,
                source=data.source,
                note=data.note,
                created_at=moment,
                updated_at=moment,
            )
            bucket[record.id] = record
            return self._copy(record)

    def correct_attendance(
        self, project_id: str, attendance_id: str, data: AttendanceCorrectionInput
    ) -> Attendance:
        with self._lock:
            bucket = self._at(project_id)
            record = self._att_or_404(project_id, attendance_id)
            check_in = data.check_in if data.check_in is not None else record.check_in
            check_out = data.check_out if data.check_out is not None else record.check_out
            if not self._valid_attendance_time(check_in, check_out):
                raise BusinessRuleError(
                    "下班时间不能早于上班时间", details=[{"field": "check_out"}]
                )
            changes: dict[str, Any] = {}
            for name in (
                "status",
                "check_in",
                "check_out",
                "late",
                "early_leave",
                "absent",
                "overtime_hours",
            ):
                value = getattr(data, name)
                if value is not None:
                    changes[name] = value
            before = {name: getattr(record, name) for name in changes}
            corrected = record.model_copy(
                update={
                    **changes,
                    "updated_at": _now(),
                    "corrections": _push(
                        record.corrections,
                        AttendanceCorrection(
                            before=before,
                            after=changes,
                            reason=data.reason,
                            operator=data.operator,
                            created_at=_now(),
                        ),
                    ),
                }
            )
            bucket[attendance_id] = corrected
            return self._copy(corrected)

    # ---------- 请假 ----------
    def list_leaves(
        self, project_id: str, *, status: str | None = None, person_id: str | None = None
    ) -> list[Leave]:
        with self._lock:
            items = list(self._lv(project_id).values())
        if status:
            items = [item for item in items if item.status == status]
        if person_id:
            items = [item for item in items if item.person_id == person_id]
        return [self._copy(item) for item in reversed(items)]

    def create_leave(self, project_id: str, data: LeaveInput) -> Leave:
        if data.end_date < data.start_date:
            raise BusinessRuleError("请假结束日期不能早于开始日期", details=[{"field": "end_date"}])
        with self._lock:
            bucket = self._lv(project_id)
            existing = self._find_by_key(bucket, "idempotency_key", data.idempotency_key)
            if existing is not None:
                return self._copy(existing)
            person = self._person_or_404(project_id, data.person_id)
            if person.status == "disabled":
                raise ConflictError("已停用人员不能发起请假申请")
            moment = _now()
            record = Leave(
                id=str(uuid4()),
                project_id=project_id,
                code=self._next_code(project_id, "leave"),
                person_id=person.id,
                person_code=person.code,
                person_name=person.name,
                leave_type=data.leave_type,
                start_date=data.start_date,
                end_date=data.end_date,
                hours=data.hours,
                reason=data.reason,
                apply_date=data.apply_date or moment.date(),
                status="pending",
                idempotency_key=data.idempotency_key,
                created_at=moment,
                updated_at=moment,
            )
            record.status_events = [self._event("submit", "pending", note="请假申请提交")]
            bucket[record.id] = record
            return self._copy(record)

    def approve_leave(self, project_id: str, leave_id: str, data: LeaveApproveInput) -> Leave:
        with self._lock:
            bucket = self._lv(project_id)
            leave = self._leave_or_404(project_id, leave_id)
            if leave.status != "pending":
                raise ConflictError("请假申请已审批，不能重复审批")
            self._transition(_LEAVE_TRANSITIONS, leave.status, data.result, "请假审批")
            updated = leave.model_copy(
                update={
                    "status": data.result,
                    "approver": data.approver,
                    "opinion": data.opinion,
                    "approved_at": data.approved_at or _now(),
                    "updated_at": _now(),
                    "status_events": _push(
                        leave.status_events,
                        self._event(
                            "approve",
                            data.result,
                            from_status="pending",
                            operator=data.approver,
                            note=data.opinion,
                            at=data.approved_at,
                        ),
                    ),
                }
            )
            bucket[leave_id] = updated
            return self._copy(updated)

    # ---------- 培训 ----------
    def list_trainings(
        self, project_id: str, *, type: str | None = None, person_id: str | None = None
    ) -> list[Training]:
        with self._lock:
            items = list(self._tr(project_id).values())
        if type:
            items = [item for item in items if item.type == type]
        if person_id:
            items = [
                item for item in items if any(p.person_id == person_id for p in item.participants)
            ]
        return [self._copy(item) for item in reversed(items)]

    def create_training(self, project_id: str, data: TrainingPlanInput) -> Training:
        with self._lock:
            bucket = self._tr(project_id)
            existing = self._find_by_key(bucket, "idempotency_key", data.idempotency_key)
            if existing is not None:
                return self._copy(existing)
            wbs_code, wbs_name = self._require_wbs(project_id, data.wbs_task_id)
            safety_name = self._require_safety_training(project_id, data.safety_training_id)[1]
            moment = _now()
            record = Training(
                id=str(uuid4()),
                project_id=project_id,
                code=self._next_code(project_id, "training"),
                name=data.name,
                type=data.type,
                content=data.content,
                location=data.location,
                training_date=data.training_date,
                lecturer=data.lecturer,
                duration_hours=data.duration_hours,
                wbs_task_id=data.wbs_task_id,
                wbs_task_code=wbs_code,
                wbs_task_name=wbs_name,
                safety_training_id=data.safety_training_id,
                safety_training_name=safety_name,
                result="pending",
                note=data.note,
                idempotency_key=data.idempotency_key,
                created_at=moment,
                updated_at=moment,
            )
            record.status_events = [self._event("plan", "pending", note="培训计划创建")]
            bucket[record.id] = record
            return self._copy(record)

    def record_training(
        self, project_id: str, training_id: str, data: TrainingRecordInput
    ) -> Training:
        with self._lock:
            bucket = self._tr(project_id)
            training = self._training_or_404(project_id, training_id)
            participants: list[TrainingParticipant] = []
            if data.participants is not None:
                for item in data.participants:
                    person = self._person_or_404(project_id, item.person_id)
                    participants.append(
                        TrainingParticipant(
                            person_id=person.id,
                            person_code=person.code,
                            person_name=person.name,
                            attended=item.attended,
                            passed=item.passed,
                            result=item.result,
                        )
                    )
            changes: dict[str, Any] = {}
            if data.training_date is not None:
                changes["training_date"] = data.training_date
            if data.lecturer is not None:
                changes["lecturer"] = data.lecturer
            if data.duration_hours is not None:
                changes["duration_hours"] = data.duration_hours
            if data.content is not None:
                changes["content"] = data.content
            if data.participants is not None:
                changes["participants"] = participants
            if data.attachments is not None:
                changes["attachments"] = list(data.attachments)
            if data.note is not None:
                changes["note"] = data.note
            result = "pending"
            if participants:
                if all(p.attended and p.passed is not False for p in participants):
                    result = "completed"
                elif any(not p.attended or p.passed is False for p in participants):
                    result = "failed"
            changes["result"] = result
            updated = training.model_copy(
                update={
                    **changes,
                    "updated_at": _now(),
                    "status_events": _push(
                        training.status_events,
                        self._event(
                            "record",
                            result,
                            from_status=training.result,
                            note="培训登记完成；不替代法定培训与签字程序",
                        ),
                    ),
                }
            )
            bucket[training_id] = updated
            return self._copy(updated)

    # ---------- 工资台账 ----------
    @staticmethod
    def _calc_wage_amounts(
        base: Decimal, overtime: Decimal, bonus: Decimal, deduction: Decimal
    ) -> tuple[Decimal, Decimal]:
        """应发=基础+加班+奖金；实发=应发-扣款；金额均为 Decimal，边界为实发不小于 0。"""
        base = _money(base, "base_amount")
        overtime = _money(overtime, "overtime_amount")
        bonus = _money(bonus, "bonus")
        deduction = _money(deduction, "deduction")
        for value, label in (
            (base, "base_amount"),
            (overtime, "overtime_amount"),
            (bonus, "bonus"),
            (deduction, "deduction"),
        ):
            if value < Decimal("0"):
                raise BusinessRuleError(f"{label}不能为负数", details=[{"field": label}])
        gross = (base + overtime + bonus).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        net = (gross - deduction).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if net < Decimal("0"):
            raise BusinessRuleError("实发金额不能小于 0", details=[{"field": "deduction"}])
        return gross, net

    def _attendance_summary(self, project_id: str, person_id: str, month: str) -> dict[str, Any]:
        """只做只读汇总，生成工资台账的考勤快照，绝不自动覆盖人工确认的明细。"""
        records = [
            item
            for item in self._at(project_id).values()
            if item.person_id == person_id and item.attendance_date.strftime("%Y-%m") == month
        ]
        return {
            "month": month,
            "days": len(records),
            "normal": sum(1 for item in records if item.status == "normal"),
            "late": sum(1 for item in records if item.status in ("late", "late_and_early")),
            "early_leave": sum(
                1 for item in records if item.status in ("early_leave", "late_and_early")
            ),
            "absent": sum(1 for item in records if item.status == "absent"),
            "leave": sum(1 for item in records if item.status == "leave"),
            "overtime_hours": str(
                sum((item.overtime_hours for item in records), Decimal("0")).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
            ),
        }

    def list_wages(
        self,
        project_id: str,
        *,
        month: str | None = None,
        person_id: str | None = None,
        status: str | None = None,
    ) -> list[Wage]:
        with self._lock:
            items = list(self._wa(project_id).values())
        if month:
            items = [item for item in items if item.month == month]
        if person_id:
            items = [item for item in items if item.person_id == person_id]
        if status:
            items = [item for item in items if item.status == status]
        return [self._copy(item) for item in reversed(items)]

    def create_wage(self, project_id: str, data: WageInput) -> Wage:
        if not _MONTH_PATTERN.match(data.month):
            raise BusinessRuleError("工资月份格式不正确", details=[{"field": "month"}])
        gross, net = self._calc_wage_amounts(
            data.base_amount, data.overtime_amount, data.bonus, data.deduction
        )
        with self._lock:
            bucket = self._wa(project_id)
            existing = self._find_by_key(bucket, "idempotency_key", data.idempotency_key)
            if existing is not None:
                return self._copy(existing)
            person = self._person_or_404(project_id, data.person_id)
            for item in bucket.values():
                if item.person_id == person.id and item.month == data.month:
                    raise ConflictError("同一人员同一工资月份已存在台账")
            moment = _now()
            record = Wage(
                id=str(uuid4()),
                project_id=project_id,
                code=self._next_code(project_id, "wage"),
                person_id=person.id,
                person_code=person.code,
                person_name=person.name,
                company_id=person.company_id,
                company_name=person.company_name,
                team_id=person.team_id,
                team_name=person.team_name,
                month=data.month,
                method=data.method,
                work_days=data.work_days,
                hours=data.hours,
                quantity=data.quantity,
                base_amount=data.base_amount,
                overtime_amount=data.overtime_amount,
                bonus=data.bonus,
                deduction=data.deduction,
                gross_amount=gross,
                net_amount=net,
                attendance_summary=self._attendance_summary(project_id, person.id, data.month),
                status="draft",
                note=data.note,
                idempotency_key=data.idempotency_key,
                created_at=moment,
                updated_at=moment,
            )
            record.status_events = [self._event("create", "draft", note="工资台账创建（草稿）")]
            bucket[record.id] = record
            return self._copy(record)

    def update_wage(self, project_id: str, wage_id: str, data: WagePatch) -> Wage:
        with self._lock:
            bucket = self._wa(project_id)
            wage = self._wage_or_404(project_id, wage_id)
            if wage.status != "draft":
                raise ConflictError("只有草稿状态的工资台账可以直接修改，请先发起更正")
            changes: dict[str, Any] = {}
            for name in (
                "method",
                "work_days",
                "hours",
                "quantity",
                "base_amount",
                "overtime_amount",
                "bonus",
                "deduction",
                "note",
            ):
                value = getattr(data, name)
                if value is not None:
                    changes[name] = value
            base = changes.get("base_amount", wage.base_amount)
            overtime = changes.get("overtime_amount", wage.overtime_amount)
            bonus = changes.get("bonus", wage.bonus)
            deduction = changes.get("deduction", wage.deduction)
            gross, net = self._calc_wage_amounts(base, overtime, bonus, deduction)
            changes["gross_amount"] = gross
            changes["net_amount"] = net
            updated = wage.model_copy(update={**changes, "updated_at": _now()})
            bucket[wage_id] = updated
            return self._copy(updated)

    def correct_wage(self, project_id: str, wage_id: str, data: WageCorrectionInput) -> Wage:
        """已确认及以后状态的工资更正：保留原始记录与更正理由，不直接覆盖。"""
        with self._lock:
            bucket = self._wa(project_id)
            wage = self._wage_or_404(project_id, wage_id)
            if wage.status in ("paid", "cancelled"):
                raise ConflictError("已支付或已取消的工资台账不能更正")
            if wage.status in ("draft", "pending_confirm"):
                raise ConflictError("草稿或待确认台账请直接修改，无需更正")
            changes: dict[str, Any] = {}
            for name in (
                "method",
                "work_days",
                "hours",
                "quantity",
                "base_amount",
                "overtime_amount",
                "bonus",
                "deduction",
                "note",
            ):
                value = getattr(data.patch, name)
                if value is not None:
                    changes[name] = value
            base = changes.get("base_amount", wage.base_amount)
            overtime = changes.get("overtime_amount", wage.overtime_amount)
            bonus = changes.get("bonus", wage.bonus)
            deduction = changes.get("deduction", wage.deduction)
            gross, net = self._calc_wage_amounts(base, overtime, bonus, deduction)
            changes["gross_amount"] = gross
            changes["net_amount"] = net
            before = {name: getattr(wage, name) for name in changes}
            status_after = "pending_confirm" if wage.status == "confirmed" else wage.status
            updated = wage.model_copy(
                update={
                    **changes,
                    "status": status_after,
                    "updated_at": _now(),
                    "corrections": _push(
                        wage.corrections,
                        WageCorrection(
                            before=before,
                            after=changes,
                            reason=data.reason,
                            operator=data.operator,
                            created_at=_now(),
                        ),
                    ),
                    "status_events": _push(
                        wage.status_events,
                        self._event(
                            "correct",
                            status_after,
                            from_status=wage.status,
                            operator=data.operator,
                            note=data.reason,
                        ),
                    ),
                }
            )
            bucket[wage_id] = updated
            return self._copy(updated)

    def advance_wage(
        self, project_id: str, wage_id: str, action: str, data: WageActionInput
    ) -> Wage:
        """工资状态只能通过业务动作推进，非法跳转一律拦截。"""
        target_map = {
            "submit": ("draft", "pending_confirm"),
            "confirm": ("pending_confirm", "confirmed"),
            "request_payment": ("confirmed", "pending_payment"),
            "pay": ("pending_payment", "paid"),
            "cancel": (None, "cancelled"),
        }
        if action not in target_map:
            raise BusinessRuleError("不支持的工资业务动作", details=[{"field": "action"}])
        expected_from, target = target_map[action]
        with self._lock:
            bucket = self._wa(project_id)
            wage = self._wage_or_404(project_id, wage_id)
            if wage.status in ("paid", "cancelled"):
                raise ConflictError("工资台账已终结，不能继续推进状态")
            if action == "cancel":
                if wage.status not in ("draft", "pending_confirm"):
                    raise ConflictError("已确认及以后的工资台账不能直接取消")
            else:
                if expected_from is not None and wage.status != expected_from:
                    raise ConflictError(
                        f"{action} 动作要求状态为 {expected_from}，当前为 {wage.status}"
                    )
                self._transition(_WAGE_TRANSITIONS, wage.status, target, "工资状态")
            changes: dict[str, Any] = {
                "status": target,
                "updated_at": _now(),
                "status_events": _push(
                    wage.status_events,
                    self._event(
                        action,
                        target,
                        from_status=wage.status,
                        operator=data.operator,
                        note=data.note,
                    ),
                ),
            }
            if action == "pay":
                changes["paid_date"] = data.paid_date or _today()
            updated = wage.model_copy(update=changes)
            bucket[wage_id] = updated
            return self._copy(updated)

    def delete_wage(self, project_id: str, wage_id: str) -> dict[str, bool]:
        with self._lock:
            bucket = self._wa(project_id)
            wage = self._wage_or_404(project_id, wage_id)
            if wage.status == "paid":
                raise ConflictError("已支付工资记录不能删除")
            if wage.status in ("confirmed", "pending_payment"):
                raise ConflictError("已确认及以后的工资台账不能删除，请先取消")
            del bucket[wage_id]
            return {"deleted": True}

    # ---------- 总览 / 统计 / 预警 / 档案 ----------
    def overview(self, project_id: str) -> LaborOverview:
        today = _today()
        with self._lock:
            persons = list(self._pe(project_id).values())
            teams = list(self._tm(project_id).values())
            attendance = list(self._at(project_id).values())
            certificates = list(self._ce(project_id).values())
            trainings = list(self._tr(project_id).values())
            wages = list(self._wa(project_id).values())
            entries = list(self._en(project_id).values())
            exits = list(self._ex(project_id).values())

        today_records = [item for item in attendance if item.attendance_date == today]
        trade_map: dict[str, int] = {}
        for person in persons:
            trade = person.trade or "未分类"
            trade_map[trade] = trade_map.get(trade, 0) + 1
        team_map: dict[str, int] = {}
        for team in teams:
            team_map[team.name] = sum(1 for p in persons if p.team_id == team.id)
        trend_map: dict[str, dict[str, int]] = {}
        for entry in entries:
            month = entry.entry_date.strftime("%Y-%m")
            trend_map.setdefault(month, {"entries": 0, "exits": 0})["entries"] += 1
        for exit_record in exits:
            month = exit_record.exit_date.strftime("%Y-%m")
            trend_map.setdefault(month, {"entries": 0, "exits": 0})["exits"] += 1

        active_wages = [item for item in wages if item.status not in ("cancelled",)]
        total_amount = sum((item.net_amount for item in active_wages), Decimal("0")).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )

        expiring = sum(1 for cert in certificates if "expiring" in self._cert_warning_kinds(cert))
        expired = sum(1 for cert in certificates if cert.expiry_date < today)
        pending_training_persons = {
            p.person_id
            for training in trainings
            if training.result != "completed"
            for p in training.participants
            if not p.attended or p.passed is False
        }

        return LaborOverview(
            total_persons=len(persons),
            active_persons=sum(1 for p in persons if p.status == "active"),
            exited_persons=sum(1 for p in persons if p.status == "exited"),
            pending_entry_persons=sum(1 for p in persons if p.status == "pending_entry"),
            team_count=len(teams),
            today_attendance=len(today_records),
            absent_count=sum(1 for item in today_records if item.status == "absent"),
            late_count=sum(
                1 for item in today_records if item.status in ("late", "late_and_early")
            ),
            early_leave_count=sum(
                1 for item in today_records if item.status in ("early_leave", "late_and_early")
            ),
            cert_expiring_count=expiring,
            cert_expired_count=expired,
            training_pending_count=len(pending_training_persons),
            wage_total_amount=total_amount,
            wage_pending_count=sum(1 for item in wages if item.status == "pending_confirm"),
            trade_distribution=[
                NameCount(name=name, count=count)
                for name, count in sorted(trade_map.items(), key=lambda x: (-x[1], x[0]))
            ],
            team_distribution=[
                NameCount(name=name, count=count)
                for name, count in sorted(team_map.items(), key=lambda x: (-x[1], x[0]))
            ],
            entry_exit_trend=[
                MonthTrend(month=month, entries=value["entries"], exits=value["exits"])
                for month, value in sorted(trend_map.items())
            ],
        )

    def statistics(self, project_id: str, *, month: str | None = None) -> LaborStatistics:
        target = month or _today().strftime("%Y-%m")
        if not _MONTH_PATTERN.match(target):
            raise BusinessRuleError("月份格式不正确", details=[{"field": "month"}])
        with self._lock:
            records = [
                item
                for item in self._at(project_id).values()
                if item.attendance_date.strftime("%Y-%m") == target
            ]
            approved_leaves = [
                leave
                for leave in self._lv(project_id).values()
                if leave.status == "approved"
                and leave.start_date.strftime("%Y-%m") <= target <= leave.end_date.strftime("%Y-%m")
            ]
        leave_dates: set[tuple[str, date]] = set()
        for leave in approved_leaves:
            day = leave.start_date
            while day <= leave.end_date:
                if day.strftime("%Y-%m") == target:
                    leave_dates.add((leave.person_id, day))
                day += _days(1)
        leave_count = len(leave_dates)
        team_map: dict[str, int] = {}
        trade_map: dict[str, int] = {}
        for item in records:
            team = item.team_name or "未分组"
            trade = item.trade or "未分类"
            team_map[team] = team_map.get(team, 0) + 1
            trade_map[trade] = trade_map.get(trade, 0) + 1
        return LaborStatistics(
            month=target,
            attendance_total=len(records) + leave_count,
            normal_count=sum(1 for item in records if item.status == "normal"),
            late_count=sum(1 for item in records if item.status in ("late", "late_and_early")),
            early_leave_count=sum(
                1 for item in records if item.status in ("early_leave", "late_and_early")
            ),
            absent_count=sum(1 for item in records if item.status == "absent"),
            leave_count=leave_count,
            overtime_count=sum(1 for item in records if item.status == "overtime"),
            by_team=[
                NameCount(name=name, count=count)
                for name, count in sorted(team_map.items(), key=lambda x: (-x[1], x[0]))
            ],
            by_trade=[
                NameCount(name=name, count=count)
                for name, count in sorted(trade_map.items(), key=lambda x: (-x[1], x[0]))
            ],
        )

    def warnings(self, project_id: str) -> list[LaborWarning]:
        result: list[LaborWarning] = []
        with self._lock:
            certificates = list(self._ce(project_id).values())
            trainings = list(self._tr(project_id).values())
            wages = list(self._wa(project_id).values())
        for cert in certificates:
            kinds = self._cert_warning_kinds(cert)
            if "expired" in kinds:
                result.append(
                    LaborWarning(
                        type="cert_expired",
                        target_id=cert.id,
                        target_name=cert.name,
                        person_id=cert.person_id,
                        person_name=cert.person_name,
                        detail=f"证书 {cert.number} 已于 {cert.expiry_date.isoformat()} 过期",
                        due_date=cert.expiry_date,
                    )
                )
            if "expiring" in kinds:
                result.append(
                    LaborWarning(
                        type="cert_expiring",
                        target_id=cert.id,
                        target_name=cert.name,
                        person_id=cert.person_id,
                        person_name=cert.person_name,
                        detail=f"证书 {cert.number} 将于 {cert.expiry_date.isoformat()} 到期",
                        due_date=cert.expiry_date,
                    )
                )
            if "unverified" in kinds:
                result.append(
                    LaborWarning(
                        type="cert_unverified",
                        target_id=cert.id,
                        target_name=cert.name,
                        person_id=cert.person_id,
                        person_name=cert.person_name,
                        detail="证书已录入但尚未核验，不代表官方验证通过",
                        due_date=cert.expiry_date,
                    )
                )
        for training in trainings:
            missing = [p for p in training.participants if not p.attended or p.passed is False]
            if missing:
                result.append(
                    LaborWarning(
                        type="training_incomplete",
                        target_id=training.id,
                        target_name=training.name,
                        detail=f"尚有 {len(missing)} 人未完成培训或未通过考核",
                    )
                )
        for wage in wages:
            if wage.status == "pending_confirm":
                result.append(
                    LaborWarning(
                        type="wage_unconfirmed",
                        target_id=wage.id,
                        target_name=f"{wage.person_name} {wage.month}",
                        person_id=wage.person_id,
                        person_name=wage.person_name,
                        detail=f"工资台账待确认，应发 {wage.gross_amount}，实发 {wage.net_amount}",
                    )
                )
        return result

    def archive(self, project_id: str, person_id: str) -> PersonArchive:
        with self._lock:
            person = self._person_or_404(project_id, person_id)
            company = self._co(project_id).get(person.company_id) if person.company_id else None
            entries = [
                item for item in self._en(project_id).values() if item.person_id == person_id
            ]
            exits = [item for item in self._ex(project_id).values() if item.person_id == person_id]
            attendance = [
                item for item in self._at(project_id).values() if item.person_id == person_id
            ]
            leaves = [item for item in self._lv(project_id).values() if item.person_id == person_id]
            certificates = [
                item for item in self._ce(project_id).values() if item.person_id == person_id
            ]
            trainings = [
                item
                for item in self._tr(project_id).values()
                if any(p.person_id == person_id for p in item.participants)
            ]
            wages = [item for item in self._wa(project_id).values() if item.person_id == person_id]
            assignments = [item for item in self._as(project_id) if item.person_id == person_id]
        all_warnings = self.warnings(project_id)
        person_warnings = [warning for warning in all_warnings if warning.person_id == person_id]
        events = list(person.status_events)
        for entry in entries:
            events.extend(entry.status_events)
        for exit_record in exits:
            events.extend(exit_record.status_events)
        events.sort(key=lambda event: event.created_at)
        return PersonArchive(
            person=self._person_view(person),
            company=self._copy(company) if company else None,
            team_history=[self._copy(item) for item in assignments],
            entries=[self._copy(item) for item in entries],
            exits=[self._copy(item) for item in exits],
            attendance=[self._copy(item) for item in attendance],
            leaves=[self._copy(item) for item in leaves],
            certificates=[self._copy(item) for item in certificates],
            trainings=[self._copy(item) for item in trainings],
            wages=[self._copy(item) for item in wages],
            warnings=person_warnings,
            events=events,
        )
