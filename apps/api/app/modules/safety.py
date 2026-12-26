"""施工安全管理：独立 Repository 接口与进程内存实现。

覆盖安全风险辨识、危险源台账、安全检查、安全隐患、整改通知与处理、复查验收、
专项施工方案台账、危大工程监测台账、安全教育培训、应急演练、安全事件、档案与统计。

数据仅保存在应用进程内，重启即丢失；不连接数据库、不含 ORM 或迁移。
编号生成、状态流转和所有写入全部在单把 Repository 锁内完成；业务校验先于写入，
失败不留下部分数据；状态事件与整改/复查/审查/处置历史只追加、不改写、不删除。

与 WBS、质量模块的关联只通过只读查询接口完成（由 API 层注入），不修改上游模块记录。

本模块为内部业务台账：内部审查、监测预警与事件登记均不替代法定审批、专家论证、
主管部门审查、专业监测或法定事故报告流程。
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, time
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from threading import RLock
from typing import Any, Literal, Protocol, Self
from uuid import uuid4

from pydantic import BaseModel, Field, ValidationError, model_validator

from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError

# ---------------- 枚举 ----------------
RiskCategory = Literal[
    "fall", "collapse", "lifting", "electric", "fire", "chemical", "mechanical", "other"
]
RiskStatus = Literal["pending_assessment", "assessed", "controlled", "released"]
RiskLevel = Literal["low", "medium", "high", "critical"]
Likelihood = Literal[1, 2, 3, 4, 5]
Impact = Literal[1, 2, 3, 4, 5]
HazardStatus = Literal["active", "suspended", "disabled"]
InspectionType = Literal["daily", "special", "comprehensive", "pre_holiday", "resume"]
CheckItemResult = Literal["qualified", "unqualified", "not_applicable"]
HazardIssueType = Literal[
    "fall", "collapse", "lifting", "electric", "fire", "protection", "document", "other"
]
IssueSeverity = Literal["minor", "major", "critical"]
IssueStatus = Literal[
    "pending_rectification", "rectifying", "pending_review", "closed", "escalated"
]
RectificationStatus = Literal[
    "pending", "processing", "submitted", "returned", "overdue", "passed", "failed"
]
ReviewResult = Literal["passed", "failed"]
SchemeStatus = Literal[
    "draft", "pending_review", "review_passed", "review_returned", "archived"
]
MonitoringStatus = Literal["normal", "warning", "alarm", "stopped"]
EventType = Literal[
    "injury", "near_miss", "property_damage", "fire", "collapse", "other"
]
EventStatus = Literal["reported", "investigating", "rectifying", "closed"]
DrillStatus = Literal["planned", "in_progress", "completed", "cancelled"]

MONITORING_CATEGORIES: tuple[str, ...] = (
    "settlement",
    "displacement",
    "stress",
    "crack",
    "vibration",
    "groundwater",
    "other",
)
TRAINING_TYPES: tuple[str, ...] = (
    "induction",
    "special",
    "technical",
    "emergency",
    "refresher",
    "other",
)
DRILL_TYPES: tuple[str, ...] = (
    "fire",
    "collapse",
    "flood",
    "electric",
    "chemical",
    "injury",
    "other",
)

CODE_PREFIXES = {
    "risk": "SRK",
    "hazard": "SHZ",
    "inspection": "SIN",
    "issue": "SIS",
    "rectification": "SRC",
    "review": "SRV",
    "scheme": "SSP",
    "monitoring": "SMN",
    "training": "STR",
    "drill": "SDR",
    "event": "SEV",
}

_MONTH_PATTERN = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")

# 风险等级规则：可能性 × 影响 = 风险分值，分值区间固定映射到等级。
_RISK_SCORE_LEVELS: tuple[tuple[int, RiskLevel], ...] = (
    (4, "low"),
    (9, "medium"),
    (15, "high"),
    (25, "critical"),
)

_OPEN_ISSUE_STATUSES: tuple[IssueStatus, ...] = (
    "pending_rectification",
    "rectifying",
    "pending_review",
    "escalated",
)
_ACTIVE_RECTIFICATION_STATUSES: tuple[RectificationStatus, ...] = (
    "pending",
    "processing",
    "submitted",
    "returned",
    "overdue",
)
_SCHEME_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "draft": ("pending_review", "archived"),
    "pending_review": ("review_passed", "review_returned", "draft"),
    "review_passed": ("archived",),
    "review_returned": ("draft", "archived"),
    "archived": (),
}
_EVENT_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "reported": ("investigating", "rectifying"),
    "investigating": ("rectifying",),
    "rectifying": ("closed",),
    "closed": (),
}
_DRILL_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "planned": ("in_progress", "cancelled"),
    "in_progress": ("completed", "cancelled"),
    "completed": (),
    "cancelled": (),
}


def _now() -> datetime:
    return datetime.now(UTC)


def _today() -> date:
    return datetime.now(UTC).date()


def _aware(value: datetime) -> datetime:
    """统一把无时区输入视为 UTC，保证全部时间为时区感知。"""
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def _end_of(day: date) -> datetime:
    """整改期限按自然日到期，当日 23:59:59 之后视为逾期。"""
    return datetime.combine(day, time(23, 59, 59), tzinfo=UTC)


def _rate(numerator: int, denominator: int) -> Decimal:
    if denominator <= 0:
        return Decimal("0.00")
    value = Decimal(numerator) / Decimal(denominator) * Decimal(100)
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _num(value: Decimal | str | int | float, label: str) -> Decimal:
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
        raise ValueError(f"{label}格式非法") from exc
    if not amount.is_finite():
        raise ValueError(f"{label}格式非法")
    return amount.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)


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


def risk_level_of(likelihood: int, impact: int) -> RiskLevel:
    """风险等级规则：分值 = 可能性 × 影响；≤4 低、≤9 中、≤15 高、其余重大。"""
    score = likelihood * impact
    for threshold, level in _RISK_SCORE_LEVELS:
        if score <= threshold:
            return level
    return "critical"


class _TimeAwareModel(BaseModel):
    """无时区 datetime 输入统一按 UTC 处理。"""

    @model_validator(mode="after")
    def _ensure_aware(self) -> Self:
        for name in type(self).model_fields:
            value = getattr(self, name)
            if isinstance(value, datetime) and value.tzinfo is None:
                object.__setattr__(self, name, value.replace(tzinfo=UTC))
        return self


class _NumericModel(BaseModel):
    """把数值型测量值统一转成 Decimal，避免 float 进入阈值比较与存储。"""

    @model_validator(mode="before")
    @classmethod
    def _normalize(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        normalized = dict(data)
        for key in ("value", "warning_threshold", "alarm_threshold"):
            raw = data.get(key)
            if raw is not None and not isinstance(raw, Decimal):
                normalized[key] = _num(raw, "监测值")
        return normalized


# ---------------- 通用 ----------------


class Attachment(BaseModel):
    """附件元数据：只保存描述信息，不接对象存储或外部文件系统。"""

    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=500)
    url: str = Field(default="", max_length=1000)


class StatusActionInput(_TimeAwareModel):
    operator: str = Field(default="", max_length=100)
    note: str = Field(default="", max_length=1000)
    attachments: list[Attachment] = Field(default_factory=list)


class StatusEvent(BaseModel):
    action: str
    from_status: str | None = None
    to_status: str
    operator: str
    note: str = ""
    created_at: datetime


# ---------------- 安全风险 ----------------
class RiskAssessmentInput(BaseModel):
    likelihood: Likelihood
    impact: Impact
    consequence: str = Field(min_length=1, max_length=2000)
    measures: str = Field(default="", max_length=2000)
    assessor: str = Field(min_length=1, max_length=100)
    assessed_at: datetime | None = None
    note: str = Field(default="", max_length=1000)


class RiskAssessment(BaseModel):
    likelihood: int
    impact: int
    score: int
    level: RiskLevel
    consequence: str
    measures: str
    assessor: str
    assessed_at: datetime
    note: str = ""


class RiskInput(_TimeAwareModel):
    name: str = Field(min_length=1, max_length=200)
    category: RiskCategory
    description: str = Field(default="", max_length=2000)
    area: str = Field(default="", max_length=200)
    location: str = Field(default="", max_length=300)
    consequence: str = Field(default="", max_length=2000)
    responsible_unit: str = Field(default="", max_length=200)
    responsible_person: str = Field(default="", max_length=100)
    measures: str = Field(default="", max_length=2000)
    wbs_task_id: str | None = None
    note: str = Field(default="", max_length=1000)
    assessment: RiskAssessmentInput | None = None
    idempotency_key: str | None = Field(default=None, max_length=100)


class RiskPatch(_TimeAwareModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    category: RiskCategory | None = None
    description: str | None = Field(default=None, max_length=2000)
    area: str | None = Field(default=None, max_length=200)
    location: str | None = Field(default=None, max_length=300)
    consequence: str | None = Field(default=None, max_length=2000)
    responsible_unit: str | None = Field(default=None, max_length=200)
    responsible_person: str | None = Field(default=None, max_length=100)
    measures: str | None = Field(default=None, max_length=2000)
    wbs_task_id: str | None = None
    note: str | None = Field(default=None, max_length=1000)


class Risk(BaseModel):
    id: str
    project_id: str
    code: str
    name: str
    category: RiskCategory
    description: str
    area: str
    location: str
    consequence: str
    responsible_unit: str
    responsible_person: str
    measures: str
    wbs_task_id: str | None = None
    status: RiskStatus
    level: RiskLevel | None = None
    likelihood: int | None = None
    impact: int | None = None
    score: int | None = None
    assessments: list[RiskAssessment] = Field(default_factory=list)
    level_history: list[dict[str, Any]] = Field(default_factory=list)
    status_events: list[StatusEvent] = Field(default_factory=list)
    note: str = ""
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


# ---------------- 危险源台账 ----------------
class HazardInput(_TimeAwareModel):
    name: str = Field(min_length=1, max_length=200)
    category: RiskCategory
    level: RiskLevel = "medium"
    area: str = Field(default="", max_length=200)
    location: str = Field(default="", max_length=300)
    wbs_task_id: str | None = None
    risk_id: str | None = None
    control_unit: str = Field(default="", max_length=200)
    control_person: str = Field(default="", max_length=100)
    measures: str = Field(default="", max_length=2000)
    patrol_frequency: str = Field(default="", max_length=100)
    note: str = Field(default="", max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=100)


class HazardPatch(_TimeAwareModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    category: RiskCategory | None = None
    level: RiskLevel | None = None
    area: str | None = Field(default=None, max_length=200)
    location: str | None = Field(default=None, max_length=300)
    wbs_task_id: str | None = None
    risk_id: str | None = None
    control_unit: str | None = Field(default=None, max_length=200)
    control_person: str | None = Field(default=None, max_length=100)
    measures: str | None = Field(default=None, max_length=2000)
    patrol_frequency: str | None = Field(default=None, max_length=100)
    note: str | None = Field(default=None, max_length=1000)


class HazardStatusInput(StatusActionInput):
    """危险源状态操作：suspend / resume / disable。"""

    action: str = Field(min_length=1, max_length=50)


class ControlRecordInput(StatusActionInput):
    """管控记录：责任人确认或日常巡查记录。"""

    record_type: Literal["confirmation", "patrol"] = "confirmation"
    content: str = Field(default="", max_length=2000)
    confirmed_by: str = Field(min_length=1, max_length=100)
    recorded_at: datetime | None = None


class ControlRecord(BaseModel):
    id: str
    record_type: str
    content: str
    confirmed_by: str
    note: str
    recorded_at: datetime


class Hazard(BaseModel):
    id: str
    project_id: str
    code: str
    name: str
    category: RiskCategory
    level: RiskLevel
    area: str
    location: str
    wbs_task_id: str | None = None
    risk_id: str | None = None
    control_unit: str
    control_person: str
    measures: str
    patrol_frequency: str
    status: HazardStatus
    status_events: list[StatusEvent] = Field(default_factory=list)
    control_records: list[ControlRecord] = Field(default_factory=list)
    note: str = ""
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


# ---------------- 安全检查 ----------------
class InspectionItemInput(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    result: CheckItemResult
    standard: str = Field(default="", max_length=2000)
    note: str = Field(default="", max_length=1000)


class InspectionItem(InspectionItemInput):
    id: str


class InspectionInput(_TimeAwareModel):
    title: str = Field(min_length=1, max_length=200)
    type: InspectionType
    area: str = Field(default="", max_length=200)
    location: str = Field(default="", max_length=300)
    hazard_id: str | None = None
    wbs_task_id: str | None = None
    site_log_id: str | None = None
    inspector: str = Field(min_length=1, max_length=100)
    inspected_at: datetime
    items: list[InspectionItemInput] = Field(min_length=1)
    description: str = Field(default="", max_length=2000)
    attachments: list[Attachment] = Field(default_factory=list)
    idempotency_key: str | None = Field(default=None, max_length=100)


class InspectionPatch(_TimeAwareModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    area: str | None = Field(default=None, max_length=200)
    location: str | None = Field(default=None, max_length=300)
    description: str | None = Field(default=None, max_length=2000)
    attachments: list[Attachment] | None = None
    site_log_id: str | None = None


class Inspection(BaseModel):
    id: str
    project_id: str
    code: str
    title: str
    type: InspectionType
    area: str
    location: str
    hazard_id: str | None = None
    wbs_task_id: str | None = None
    site_log_id: str | None = None
    inspector: str
    inspected_at: datetime
    items: list[InspectionItem] = Field(default_factory=list)
    result: Literal["qualified", "unqualified"]
    description: str
    attachments: list[Attachment] = Field(default_factory=list)
    issue_count: int = 0
    note: str = ""
    idempotency_key: str | None = None
    created_at: datetime


class InspectionPlanInput(_TimeAwareModel):
    title: str = Field(min_length=1, max_length=200)
    type: InspectionType
    area: str = Field(default="", max_length=200)
    planned_date: date
    inspector: str = Field(default="", max_length=100)
    note: str = Field(default="", max_length=1000)


class InspectionPlan(InspectionPlanInput):
    id: str
    project_id: str
    code: str
    executed_count: int = 0
    created_at: datetime


class InspectionConvertInput(_TimeAwareModel):
    """把检查发现的不合格项转为安全隐患。"""

    title: str = Field(min_length=1, max_length=200)
    item_ids: list[str] = Field(min_length=1)
    type: HazardIssueType = "other"
    severity: IssueSeverity = "minor"
    location: str = Field(default="", max_length=300)
    responsible_unit: str = Field(min_length=1, max_length=200)
    responsible_person: str = Field(min_length=1, max_length=100)
    rectification_deadline: date
    description: str = Field(default="", max_length=2000)
    hazard_id: str | None = None
    wbs_task_id: str | None = None
    idempotency_key: str | None = Field(default=None, max_length=100)


# ---------------- 安全隐患 ----------------
class IssueInput(_TimeAwareModel):
    title: str = Field(min_length=1, max_length=200)
    type: HazardIssueType
    severity: IssueSeverity
    location: str = Field(min_length=1, max_length=300)
    description: str = Field(default="", max_length=2000)
    hazard_id: str | None = None
    inspection_id: str | None = None
    wbs_task_id: str | None = None
    responsible_unit: str = Field(min_length=1, max_length=200)
    responsible_person: str = Field(min_length=1, max_length=100)
    rectification_deadline: date
    discovered_at: date | None = None
    attachments: list[Attachment] = Field(default_factory=list)
    note: str = Field(default="", max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=100)


class IssuePatch(_TimeAwareModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    type: HazardIssueType | None = None
    severity: IssueSeverity | None = None
    location: str | None = Field(default=None, min_length=1, max_length=300)
    description: str | None = Field(default=None, max_length=2000)
    responsible_unit: str | None = Field(default=None, min_length=1, max_length=200)
    responsible_person: str | None = Field(default=None, min_length=1, max_length=100)
    rectification_deadline: date | None = None
    attachments: list[Attachment] | None = None
    note: str | None = Field(default=None, max_length=1000)


class IssueEscalateInput(StatusActionInput):
    reason: str = Field(min_length=1, max_length=1000)


class SafetyIssue(BaseModel):
    id: str
    project_id: str
    code: str
    title: str
    type: HazardIssueType
    severity: IssueSeverity
    location: str
    description: str
    hazard_id: str | None = None
    inspection_id: str | None = None
    wbs_task_id: str | None = None
    responsible_unit: str
    responsible_person: str
    rectification_deadline: date
    discovered_at: date
    status: IssueStatus
    escalated: bool = False
    escalate_reason: str = ""
    status_events: list[StatusEvent] = Field(default_factory=list)
    attachments: list[Attachment] = Field(default_factory=list)
    active_rectification_id: str | None = None
    closed_at: datetime | None = None
    note: str = ""
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


# ---------------- 整改 ----------------
class RectificationInput(_TimeAwareModel):
    responsible_unit: str = Field(min_length=1, max_length=200)
    responsible_person: str = Field(min_length=1, max_length=100)
    deadline: date
    requirement: str = Field(min_length=1, max_length=2000)
    measures: str = Field(default="", max_length=2000)
    note: str = Field(default="", max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=100)


class RectificationSubmitInput(_TimeAwareModel):
    operator: str = Field(min_length=1, max_length=100)
    completion_description: str = Field(min_length=1, max_length=2000)
    completion_result: str = Field(min_length=1, max_length=1000)
    completed_at: datetime | None = None
    attachments: list[Attachment] = Field(default_factory=list)
    note: str = Field(default="", max_length=1000)


class RectificationReturnInput(_TimeAwareModel):
    operator: str = Field(min_length=1, max_length=100)
    reason: str = Field(min_length=1, max_length=1000)


class RectificationEvent(BaseModel):
    action: str
    operator: str
    note: str = ""
    created_at: datetime


class Rectification(BaseModel):
    id: str
    project_id: str
    code: str
    issue_id: str
    issue_code: str
    responsible_unit: str
    responsible_person: str
    deadline: date
    requirement: str
    measures: str
    status: RectificationStatus
    completed_at: datetime | None = None
    completion_description: str = ""
    completion_result: str = ""
    returned_count: int = 0
    return_reason: str = ""
    attachments: list[Attachment] = Field(default_factory=list)
    events: list[RectificationEvent] = Field(default_factory=list)
    note: str = ""
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


# ---------------- 复查 ----------------
class ReviewInput(_TimeAwareModel):
    reviewer: str = Field(min_length=1, max_length=100)
    reviewed_at: date
    result: ReviewResult
    opinion: str = Field(min_length=1, max_length=2000)
    attachments: list[Attachment] = Field(default_factory=list)


class Review(BaseModel):
    id: str
    project_id: str
    code: str
    issue_id: str
    issue_code: str
    rectification_id: str
    reviewer: str
    reviewed_at: date
    result: ReviewResult
    opinion: str
    attachments: list[Attachment] = Field(default_factory=list)
    created_at: datetime


class TimelineEvent(BaseModel):
    category: str
    action: str
    from_status: str | None = None
    to_status: str
    operator: str
    note: str = ""
    rectification_id: str | None = None
    rectification_code: str | None = None
    review_code: str | None = None
    created_at: datetime


# ---------------- 专项施工方案 ----------------
class SchemeInput(_TimeAwareModel):
    name: str = Field(min_length=1, max_length=200)
    type: str = Field(min_length=1, max_length=100)
    area: str = Field(default="", max_length=200)
    preparing_unit: str = Field(min_length=1, max_length=200)
    preparer: str = Field(min_length=1, max_length=100)
    version: str = Field(default="V1", min_length=1, max_length=32)
    prepared_date: date
    planned_start: date | None = None
    attachments: list[Attachment] = Field(default_factory=list)
    note: str = Field(default="", max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=100)


class SchemeVersionInput(_TimeAwareModel):
    version: str = Field(min_length=1, max_length=32)
    change_reason: str = Field(min_length=1, max_length=1000)
    prepared_date: date | None = None
    attachments: list[Attachment] = Field(default_factory=list)
    note: str = Field(default="", max_length=1000)


class SchemeActionInput(StatusActionInput):
    """方案状态操作：submit / pass / return / archive。"""

    action: str = Field(min_length=1, max_length=50)


class SchemeVersion(BaseModel):
    version: str
    change_reason: str
    prepared_date: date | None = None
    attachments: list[Attachment] = Field(default_factory=list)
    note: str = ""
    created_at: datetime


class SchemeReview(BaseModel):
    action: str
    from_status: str
    to_status: str
    reviewer: str
    opinion: str
    created_at: datetime


class Scheme(BaseModel):
    """专项施工方案台账。internal_status 仅为内部审查记录，不是法定审批结论。"""

    id: str
    project_id: str
    code: str
    name: str
    type: str
    area: str
    preparing_unit: str
    preparer: str
    version: str
    prepared_date: date
    planned_start: date | None = None
    attachments: list[Attachment] = Field(default_factory=list)
    status: SchemeStatus
    status_events: list[StatusEvent] = Field(default_factory=list)
    reviews: list[SchemeReview] = Field(default_factory=list)
    versions: list[SchemeVersion] = Field(default_factory=list)
    note: str = ""
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


# ---------------- 危大工程监测 ----------------
class MonitoringInput(_TimeAwareModel):
    name: str = Field(min_length=1, max_length=200)
    category: Literal[
        "settlement", "displacement", "stress", "crack", "vibration", "groundwater", "other"
    ]
    engineering_type: str = Field(min_length=1, max_length=100)
    area: str = Field(default="", max_length=200)
    hazard_id: str | None = None
    item: str = Field(min_length=1, max_length=200)
    frequency: str = Field(default="", max_length=100)
    unit: str = Field(default="", max_length=50)
    responsible_unit: str = Field(min_length=1, max_length=200)
    responsible_person: str = Field(min_length=1, max_length=100)
    warning_threshold: Decimal = Field(ge=0)
    alarm_threshold: Decimal | None = Field(default=None, ge=0)
    note: str = Field(default="", max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=100)

    @model_validator(mode="after")
    def _check_thresholds(self) -> Self:
        if self.alarm_threshold is not None and self.alarm_threshold <= self.warning_threshold:
            raise ValueError("报警阈值必须大于预警阈值，或留空")
        return self


class MonitoringPatch(_TimeAwareModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    item: str | None = Field(default=None, min_length=1, max_length=200)
    frequency: str | None = Field(default=None, max_length=100)
    unit: str | None = Field(default=None, max_length=50)
    responsible_unit: str | None = Field(default=None, min_length=1, max_length=200)
    responsible_person: str | None = Field(default=None, min_length=1, max_length=100)
    note: str | None = Field(default=None, max_length=1000)


class MonitoringReadingInput(_NumericModel, _TimeAwareModel):
    value: Decimal
    measured_at: datetime
    operator: str = Field(min_length=1, max_length=100)
    note: str = Field(default="", max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=100)


class MonitoringReading(BaseModel):
    id: str
    value: Decimal
    measured_at: datetime
    status: MonitoringStatus
    operator: str
    note: str = ""
    created_at: datetime


class MonitoringDisposalInput(_TimeAwareModel):
    operator: str = Field(min_length=1, max_length=100)
    measures: str = Field(min_length=1, max_length=2000)
    handled_at: datetime | None = None
    note: str = Field(default="", max_length=1000)


class MonitoringDisposal(BaseModel):
    id: str
    reading_id: str | None = None
    operator: str
    measures: str
    handled_at: datetime
    note: str = ""
    created_at: datetime


class Monitoring(BaseModel):
    """危大工程监测台账：阈值由项目参数确定，不声称替代专业监测单位或法定监测。"""

    id: str
    project_id: str
    code: str
    name: str
    category: str
    engineering_type: str
    area: str
    hazard_id: str | None = None
    item: str
    frequency: str
    unit: str
    responsible_unit: str
    responsible_person: str
    warning_threshold: Decimal
    alarm_threshold: Decimal | None = None
    status: MonitoringStatus
    readings: list[MonitoringReading] = Field(default_factory=list)
    disposals: list[MonitoringDisposal] = Field(default_factory=list)
    anomaly_count: int = 0
    note: str = ""
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


class MonitoringStopInput(StatusActionInput):
    pass


# ---------------- 安全教育培训 ----------------
class AttendeeInput(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    unit: str = Field(default="", max_length=200)
    result: Literal["passed", "failed", "absent"] = "passed"
    score: Decimal | None = Field(default=None, ge=0, le=100)
    note: str = Field(default="", max_length=500)


class Attendee(AttendeeInput):
    id: str


class TrainingInput(_TimeAwareModel):
    topic: str = Field(min_length=1, max_length=200)
    type: Literal[
        "induction", "special", "technical", "emergency", "refresher", "other"
    ]
    trained_at: datetime
    location: str = Field(default="", max_length=300)
    lecturer: str = Field(min_length=1, max_length=100)
    organizer: str = Field(default="", max_length=200)
    content: str = Field(default="", max_length=4000)
    attendees: list[AttendeeInput] = Field(min_length=1)
    attachments: list[Attachment] = Field(default_factory=list)
    note: str = Field(default="", max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=100)


class Training(BaseModel):
    id: str
    project_id: str
    code: str
    topic: str
    type: str
    trained_at: datetime
    location: str
    lecturer: str
    organizer: str
    content: str
    attendees: list[Attendee] = Field(default_factory=list)
    attendee_count: int = 0
    passed_count: int = 0
    failed_count: int = 0
    absent_count: int = 0
    attachments: list[Attachment] = Field(default_factory=list)
    note: str = ""
    idempotency_key: str | None = None
    created_at: datetime


# ---------------- 应急演练 ----------------
class DrillInput(_TimeAwareModel):
    name: str = Field(min_length=1, max_length=200)
    type: Literal["fire", "collapse", "flood", "electric", "chemical", "injury", "other"]
    planned_at: datetime
    location: str = Field(default="", max_length=300)
    units: list[str] = Field(default_factory=list)
    participants: list[str] = Field(default_factory=list)
    plan: str = Field(default="", max_length=4000)
    note: str = Field(default="", max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=100)


class DrillProcessInput(_TimeAwareModel):
    process: str = Field(min_length=1, max_length=4000)
    evaluation: str = Field(default="", max_length=2000)
    problems: str = Field(default="", max_length=2000)
    improvements: str = Field(default="", max_length=2000)
    operator: str = Field(min_length=1, max_length=100)
    completed_at: datetime | None = None
    follow_up_deadline: date | None = None


class DrillFollowUpInput(_TimeAwareModel):
    operator: str = Field(min_length=1, max_length=100)
    status: Literal["pending", "in_progress", "done"] = "in_progress"
    note: str = Field(default="", max_length=1000)


class DrillProcess(BaseModel):
    process: str
    evaluation: str
    problems: str
    improvements: str
    operator: str
    completed_at: datetime | None = None
    follow_up_status: Literal["pending", "in_progress", "done"] = "pending"
    follow_up_deadline: date | None = None
    created_at: datetime


class Drill(BaseModel):
    id: str
    project_id: str
    code: str
    name: str
    type: str
    planned_at: datetime
    location: str
    units: list[str] = Field(default_factory=list)
    participants: list[str] = Field(default_factory=list)
    plan: str
    status: DrillStatus
    processes: list[DrillProcess] = Field(default_factory=list)
    status_events: list[StatusEvent] = Field(default_factory=list)
    note: str = ""
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


class DrillActionInput(StatusActionInput):
    """演练状态操作：start / complete / cancel。"""

    action: str = Field(min_length=1, max_length=50)


# ---------------- 安全事件 ----------------
class EventInput(_TimeAwareModel):
    title: str = Field(min_length=1, max_length=200)
    type: EventType
    occurred_at: datetime
    location: str = Field(min_length=1, max_length=300)
    description: str = Field(min_length=1, max_length=4000)
    units: list[str] = Field(default_factory=list)
    hazard_id: str | None = None
    wbs_task_id: str | None = None
    attachments: list[Attachment] = Field(default_factory=list)
    note: str = Field(default="", max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=100)


class EventActionInput(StatusActionInput):
    """事件状态操作：investigate / rectify / close。"""

    action: str = Field(min_length=1, max_length=50)
    content: str = Field(default="", max_length=4000)


class EventRecord(BaseModel):
    action: str
    from_status: str
    to_status: str
    operator: str
    content: str
    created_at: datetime


class SafetyEvent(BaseModel):
    """内部安全事件登记，不是法定事故上报系统，也不替代法定报告与调查。"""

    id: str
    project_id: str
    code: str
    title: str
    type: EventType
    occurred_at: datetime
    location: str
    description: str
    units: list[str] = Field(default_factory=list)
    hazard_id: str | None = None
    wbs_task_id: str | None = None
    status: EventStatus
    records: list[EventRecord] = Field(default_factory=list)
    status_events: list[StatusEvent] = Field(default_factory=list)
    attachments: list[Attachment] = Field(default_factory=list)
    note: str = ""
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


# ---------------- 统计与档案 ----------------
class SafetyOverview(BaseModel):
    risk_total: int
    risk_by_level: dict[str, int]
    risk_controlled: int
    risk_pending_assessment: int
    hazard_total: int
    hazard_active: int
    hazard_disabled: int
    inspection_total: int
    inspection_qualified: int
    inspection_unqualified: int
    inspection_rate: Decimal
    issue_total: int
    pending_rectification: int
    rectifying: int
    pending_review: int
    closed_issues: int
    escalated_issues: int
    overdue_rectifications: int
    rectification_total: int
    rectification_passed: int
    rectification_rate: Decimal
    review_total: int
    review_passed: int
    review_pass_rate: Decimal
    scheme_total: int
    scheme_review_pending: int
    monitoring_total: int
    monitoring_warning: int
    monitoring_alarm: int
    monitoring_anomalies: int
    training_total: int
    training_participants: int
    drill_total: int
    drill_completed: int
    event_total: int
    event_open: int
    as_of: date


class RiskLevelStat(BaseModel):
    key: str
    label: str
    risks: int
    hazards: int
    issues: int


class AreaStat(BaseModel):
    key: str
    inspections: int
    issues: int
    open_issues: int


class UnitStat(BaseModel):
    key: str
    issues: int
    closed_issues: int
    rectifications: int
    overdue: int


class HazardStat(BaseModel):
    hazard_id: str
    hazard_code: str
    hazard_name: str
    inspections: int
    issues: int
    open_issues: int


class MonthTrend(BaseModel):
    month: str
    risks: int
    issues: int
    closed_issues: int
    inspections: int


class TrainingTypeStat(BaseModel):
    key: str
    label: str
    sessions: int
    participants: int


class SafetyStatistics(BaseModel):
    overview: SafetyOverview
    by_risk_level: list[RiskLevelStat]
    by_area: list[AreaStat]
    by_responsible_unit: list[UnitStat]
    by_hazard: list[HazardStat]
    monthly_trend: list[MonthTrend]
    by_training_type: list[TrainingTypeStat]
    risk_trend: list[MonthTrend]
    inspection_by_type: dict[str, int]
    issue_by_severity: dict[str, int]
    event_by_type: dict[str, int]
    monitoring_warnings: list[MonitoringWarningStat]


class MonitoringWarningStat(BaseModel):
    monitoring_id: str
    monitoring_code: str
    name: str
    status: str
    warnings: int
    alarms: int


class ArchiveEntry(BaseModel):
    kind: str
    id: str
    code: str
    title: str
    status: str
    area: str
    responsible_unit: str
    hazard_id: str | None = None
    occurred_on: date
    detail: dict[str, Any] = Field(default_factory=dict)


# ---------------- Repository ----------------


class SafetyRepository(Protocol):
    """施工安全数据仓储接口：按项目隔离，编号与状态流转线程安全。"""

    def overview(self, project_id: str) -> SafetyOverview: ...

    def statistics(self, project_id: str, *, month: str | None = None) -> SafetyStatistics: ...

    def archive(
        self,
        project_id: str,
        *,
        kind: str | None = None,
        keyword: str | None = None,
        area: str | None = None,
        responsible_unit: str | None = None,
        hazard_id: str | None = None,
    ) -> list[ArchiveEntry]: ...

    # 安全风险
    def list_risks(
        self,
        project_id: str,
        *,
        status: str | None = None,
        level: str | None = None,
        category: str | None = None,
        keyword: str | None = None,
    ) -> list[Risk]: ...

    def create_risk(self, project_id: str, data: RiskInput) -> Risk: ...

    def get_risk(self, project_id: str, risk_id: str) -> Risk: ...

    def update_risk(self, project_id: str, risk_id: str, data: RiskPatch) -> Risk: ...

    def assess_risk(self, project_id: str, risk_id: str, data: RiskAssessmentInput) -> Risk: ...

    def release_risk(self, project_id: str, risk_id: str, data: StatusActionInput) -> Risk: ...

    def risk_history(self, project_id: str, risk_id: str) -> list[dict[str, Any]]: ...

    # 危险源台账
    def list_hazards(
        self,
        project_id: str,
        *,
        status: str | None = None,
        level: str | None = None,
        category: str | None = None,
        area: str | None = None,
        keyword: str | None = None,
    ) -> list[Hazard]: ...

    def create_hazard(self, project_id: str, data: HazardInput) -> Hazard: ...

    def get_hazard(self, project_id: str, hazard_id: str) -> Hazard: ...

    def update_hazard(self, project_id: str, hazard_id: str, data: HazardPatch) -> Hazard: ...

    def change_hazard_status(
        self, project_id: str, hazard_id: str, data: HazardStatusInput
    ) -> Hazard: ...

    def add_control_record(
        self, project_id: str, hazard_id: str, data: ControlRecordInput
    ) -> Hazard: ...

    # 安全检查
    def list_inspections(
        self,
        project_id: str,
        *,
        type: str | None = None,
        result: str | None = None,
        hazard_id: str | None = None,
        area: str | None = None,
        keyword: str | None = None,
    ) -> list[Inspection]: ...

    def create_inspection(self, project_id: str, data: InspectionInput) -> Inspection: ...

    def get_inspection(self, project_id: str, inspection_id: str) -> Inspection: ...

    def update_inspection(
        self, project_id: str, inspection_id: str, data: InspectionPatch
    ) -> Inspection: ...

    def convert_inspection(
        self, project_id: str, inspection_id: str, data: InspectionConvertInput
    ) -> list[SafetyIssue]: ...

    def list_inspection_plans(self, project_id: str) -> list[InspectionPlan]: ...

    def create_inspection_plan(
        self, project_id: str, data: InspectionPlanInput
    ) -> InspectionPlan: ...

    # 安全隐患
    def list_issues(
        self,
        project_id: str,
        *,
        status: str | None = None,
        severity: str | None = None,
        type: str | None = None,
        hazard_id: str | None = None,
        responsible_unit: str | None = None,
        keyword: str | None = None,
    ) -> list[SafetyIssue]: ...

    def create_issue(self, project_id: str, data: IssueInput) -> SafetyIssue: ...

    def get_issue(self, project_id: str, issue_id: str) -> SafetyIssue: ...

    def update_issue(self, project_id: str, issue_id: str, data: IssuePatch) -> SafetyIssue: ...

    def delete_issue(self, project_id: str, issue_id: str) -> None: ...

    def escalate_issue(
        self, project_id: str, issue_id: str, data: IssueEscalateInput
    ) -> SafetyIssue: ...

    def issue_timeline(self, project_id: str, issue_id: str) -> list[TimelineEvent]: ...

    # 整改
    def list_rectifications(
        self, project_id: str, *, status: str | None = None, issue_id: str | None = None
    ) -> list[Rectification]: ...

    def create_rectification(
        self, project_id: str, issue_id: str, data: RectificationInput
    ) -> Rectification: ...

    def get_rectification(self, project_id: str, rectification_id: str) -> Rectification: ...

    def submit_rectification(
        self, project_id: str, rectification_id: str, data: RectificationSubmitInput
    ) -> Rectification: ...

    def return_rectification(
        self, project_id: str, rectification_id: str, data: RectificationReturnInput
    ) -> Rectification: ...

    def mark_overdue(
        self, project_id: str, *, as_of: datetime | None = None
    ) -> list[Rectification]: ...

    # 复查
    def list_reviews(
        self, project_id: str, *, issue_id: str | None = None
    ) -> list[Review]: ...

    def list_raw_inspections(self, project_id: str) -> list[Inspection]: ...

    def list_raw_issues(self, project_id: str) -> list[SafetyIssue]: ...

    def list_raw_rectifications(self, project_id: str) -> list[Rectification]: ...

    def list_raw_reviews(self, project_id: str) -> list[Review]: ...

    def create_review(self, project_id: str, issue_id: str, data: ReviewInput) -> Review: ...

    # 专项施工方案
    def list_schemes(
        self,
        project_id: str,
        *,
        status: str | None = None,
        type: str | None = None,
        keyword: str | None = None,
    ) -> list[Scheme]: ...

    def create_scheme(self, project_id: str, data: SchemeInput) -> Scheme: ...

    def get_scheme(self, project_id: str, scheme_id: str) -> Scheme: ...

    def add_scheme_version(
        self, project_id: str, scheme_id: str, data: SchemeVersionInput
    ) -> Scheme: ...

    def change_scheme_status(
        self, project_id: str, scheme_id: str, data: SchemeActionInput
    ) -> Scheme: ...

    # 危大工程监测
    def list_monitorings(
        self, project_id: str, *, status: str | None = None, hazard_id: str | None = None
    ) -> list[Monitoring]: ...

    def create_monitoring(self, project_id: str, data: MonitoringInput) -> Monitoring: ...

    def get_monitoring(self, project_id: str, monitoring_id: str) -> Monitoring: ...

    def update_monitoring(
        self, project_id: str, monitoring_id: str, data: MonitoringPatch
    ) -> Monitoring: ...

    def add_reading(
        self, project_id: str, monitoring_id: str, data: MonitoringReadingInput
    ) -> Monitoring: ...

    def add_disposal(
        self, project_id: str, monitoring_id: str, data: MonitoringDisposalInput
    ) -> Monitoring: ...

    def stop_monitoring(
        self, project_id: str, monitoring_id: str, data: MonitoringStopInput
    ) -> Monitoring: ...

    # 安全教育培训
    def list_trainings(
        self,
        project_id: str,
        *,
        type: str | None = None,
        keyword: str | None = None,
    ) -> list[Training]: ...

    def create_training(self, project_id: str, data: TrainingInput) -> Training: ...

    def get_training(self, project_id: str, training_id: str) -> Training: ...

    # 应急演练
    def list_drills(
        self, project_id: str, *, status: str | None = None, type: str | None = None
    ) -> list[Drill]: ...

    def create_drill(self, project_id: str, data: DrillInput) -> Drill: ...

    def get_drill(self, project_id: str, drill_id: str) -> Drill: ...

    def change_drill_status(
        self, project_id: str, drill_id: str, data: DrillActionInput
    ) -> Drill: ...

    def add_drill_process(
        self, project_id: str, drill_id: str, data: DrillProcessInput
    ) -> Drill: ...

    def update_drill_follow_up(
        self, project_id: str, drill_id: str, data: DrillFollowUpInput
    ) -> Drill: ...

    # 安全事件
    def list_events(
        self,
        project_id: str,
        *,
        status: str | None = None,
        type: str | None = None,
        keyword: str | None = None,
    ) -> list[SafetyEvent]: ...

    def create_event(self, project_id: str, data: EventInput) -> SafetyEvent: ...

    def get_event(self, project_id: str, event_id: str) -> SafetyEvent: ...

    def change_event_status(
        self, project_id: str, event_id: str, data: EventActionInput
    ) -> SafetyEvent: ...


# ---------------- 只读关联查询 ----------------
class WbsLookup(Protocol):
    """WBS 任务只读查询：由 API 层注入，不修改 WBS 模块数据。"""

    def __call__(self, project_id: str, task_id: str) -> Any: ...


class SiteLogLookup(Protocol):
    """施工日志原始快照只读查询：由 API 层注入，不触发施工日志详情回调。"""

    def __call__(self, project_id: str, site_log_id: str) -> Any: ...


def _contains(value: str, needle: str) -> bool:
    return needle.lower() in value.lower()


class InMemorySafetyRepository:
    """进程内施工安全仓储：单锁保护全部读写，先校验后写入，历史只追加。"""

    def __init__(
        self,
        wbs_lookup: WbsLookup | None = None,
        site_log_lookup: SiteLogLookup | None = None,
    ) -> None:
        self._risks: dict[str, dict[str, Risk]] = {}
        self._hazards: dict[str, dict[str, Hazard]] = {}
        self._inspections: dict[str, dict[str, Inspection]] = {}
        self._plans: dict[str, dict[str, InspectionPlan]] = {}
        self._issues: dict[str, dict[str, SafetyIssue]] = {}
        self._rectifications: dict[str, dict[str, Rectification]] = {}
        self._reviews: dict[str, dict[str, Review]] = {}
        self._schemes: dict[str, dict[str, Scheme]] = {}
        self._monitorings: dict[str, dict[str, Monitoring]] = {}
        self._trainings: dict[str, dict[str, Training]] = {}
        self._drills: dict[str, dict[str, Drill]] = {}
        self._events: dict[str, dict[str, SafetyEvent]] = {}
        self._sequences: dict[str, dict[str, int]] = {}
        self._lock = RLock()
        self._wbs_lookup = wbs_lookup
        self._site_log_lookup = site_log_lookup

    # ---------- 内部工具 ----------
    def _rk(self, project_id: str) -> dict[str, Risk]:
        return self._risks.setdefault(project_id, {})

    def _hz(self, project_id: str) -> dict[str, Hazard]:
        return self._hazards.setdefault(project_id, {})

    def _ins(self, project_id: str) -> dict[str, Inspection]:
        return self._inspections.setdefault(project_id, {})

    def _pln(self, project_id: str) -> dict[str, InspectionPlan]:
        return self._plans.setdefault(project_id, {})

    def _iss(self, project_id: str) -> dict[str, SafetyIssue]:
        return self._issues.setdefault(project_id, {})

    def _rec(self, project_id: str) -> dict[str, Rectification]:
        return self._rectifications.setdefault(project_id, {})

    def _rev(self, project_id: str) -> dict[str, Review]:
        return self._reviews.setdefault(project_id, {})

    def _scm(self, project_id: str) -> dict[str, Scheme]:
        return self._schemes.setdefault(project_id, {})

    def _mon(self, project_id: str) -> dict[str, Monitoring]:
        return self._monitorings.setdefault(project_id, {})

    def _trn(self, project_id: str) -> dict[str, Training]:
        return self._trainings.setdefault(project_id, {})

    def _drl(self, project_id: str) -> dict[str, Drill]:
        return self._drills.setdefault(project_id, {})

    def _evt(self, project_id: str) -> dict[str, SafetyEvent]:
        return self._events.setdefault(project_id, {})

    def _next_code(self, project_id: str, kind: str) -> str:
        """项目编号按天独立自增；只在锁内调用，删除记录后也不复用。"""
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
        """按显式传入的字段更新模型；未传字段保持原值。"""
        changes = {name: value for name, value in patch.model_dump(exclude_unset=True).items()}
        return model.model_copy(update=changes) if changes else model

    def _resolve_wbs(self, project_id: str, task_id: str | None) -> str | None:
        """WBS 关联只读校验：必须在仓储锁外调用，返回已校验的关联结果。

        返回 `None` 表示未关联 WBS（或未注入 lookup）；返回任务 ID 表示该任务
        已在当前项目中确认存在。校验结果只能由本方法产生，调用方不能自造。
        """
        if not task_id or self._wbs_lookup is None:
            return None
        self._require_wbs(project_id, task_id)
        return task_id

    def _require_wbs(self, project_id: str, task_id: str | None) -> None:
        """WBS 关联只读校验：任务不存在时报业务错误，不写入任何数据。"""
        if not task_id or self._wbs_lookup is None:
            return
        if self._wbs_lookup(project_id, task_id) is None:
            raise BusinessRuleError("关联的 WBS 任务不存在", details=[{"field": "wbs_task_id"}])

    def _require_site_log(self, project_id: str, site_log_id: str | None) -> None:
        """施工日志关联只读校验：必须在仓储锁外调用，避免锁嵌套。"""
        if not site_log_id:
            return
        if self._site_log_lookup is None:
            raise BusinessRuleError(
                "施工日志校验不可用，无法关联施工日志",
                details=[{"field": "site_log_id"}],
            )
        try:
            log = self._site_log_lookup(project_id, site_log_id)
        except NotFoundError as exc:
            raise BusinessRuleError(
                "关联的施工日志不存在或不属于当前项目",
                details=[{"field": "site_log_id"}],
            ) from exc
        if log is None or getattr(log, "project_id", project_id) != project_id:
            raise BusinessRuleError(
                "关联的施工日志不存在或不属于当前项目",
                details=[{"field": "site_log_id"}],
            )

    def _risk_or_404(self, project_id: str, risk_id: str) -> Risk:
        risk = self._rk(project_id).get(risk_id)
        if risk is None:
            raise NotFoundError("安全风险不存在")
        return risk

    def _hazard_or_404(self, project_id: str, hazard_id: str) -> Hazard:
        hazard = self._hz(project_id).get(hazard_id)
        if hazard is None:
            raise NotFoundError("危险源不存在")
        return hazard

    def _check_hazard_ref(self, project_id: str, hazard_id: str | None) -> None:
        if hazard_id and hazard_id not in self._hz(project_id):
            raise BusinessRuleError("关联的危险源不存在", details=[{"field": "hazard_id"}])

    def _check_risk_ref(self, project_id: str, risk_id: str | None) -> None:
        if risk_id and risk_id not in self._rk(project_id):
            raise BusinessRuleError("关联的安全风险不存在", details=[{"field": "risk_id"}])

    def _issue_or_404(self, project_id: str, issue_id: str) -> SafetyIssue:
        issue = self._iss(project_id).get(issue_id)
        if issue is None:
            raise NotFoundError("安全隐患不存在")
        return issue

    def _inspection_or_404(self, project_id: str, inspection_id: str) -> Inspection:
        inspection = self._ins(project_id).get(inspection_id)
        if inspection is None:
            raise NotFoundError("安全检查记录不存在")
        return inspection

    def _rectification_or_404(self, project_id: str, rectification_id: str) -> Rectification:
        rectification = self._rec(project_id).get(rectification_id)
        if rectification is None:
            raise NotFoundError("整改任务不存在")
        return rectification

    def _scheme_or_404(self, project_id: str, scheme_id: str) -> Scheme:
        scheme = self._scm(project_id).get(scheme_id)
        if scheme is None:
            raise NotFoundError("专项施工方案不存在")
        return scheme

    def _monitoring_or_404(self, project_id: str, monitoring_id: str) -> Monitoring:
        monitoring = self._mon(project_id).get(monitoring_id)
        if monitoring is None:
            raise NotFoundError("监测台账不存在")
        return monitoring

    def _drill_or_404(self, project_id: str, drill_id: str) -> Drill:
        drill = self._drl(project_id).get(drill_id)
        if drill is None:
            raise NotFoundError("应急演练不存在")
        return drill

    def _event_or_404(self, project_id: str, event_id: str) -> SafetyEvent:
        event = self._evt(project_id).get(event_id)
        if event is None:
            raise NotFoundError("安全事件不存在")
        return event

    def _training_or_404(self, project_id: str, training_id: str) -> Training:
        training = self._trn(project_id).get(training_id)
        if training is None:
            raise NotFoundError("培训记录不存在")
        return training

    def _transition(
        self,
        table: dict[str, tuple[str, ...]],
        current: str,
        target: str,
        label: str,
    ) -> None:
        """显式状态机：只允许白名单内的跳转，其余一律拒绝。"""
        allowed = table.get(current, ())
        if target not in allowed:
            raise ConflictError(f"{label}不允许从 {current} 变更为 {target}")

    def _touch_issue(
        self, issue: SafetyIssue, *, action: str, to_status: str, operator: str, note: str
    ) -> SafetyIssue:
        event = StatusEvent(
            action=action,
            from_status=issue.status,
            to_status=to_status,
            operator=operator,
            note=note,
            created_at=_now(),
        )
        return issue.model_copy(
            update={
                "status": to_status,
                "status_events": _push(issue.status_events, event),
                "updated_at": _now(),
            }
        )

    # ---------- 安全风险 ----------
    def list_risks(
        self,
        project_id: str,
        *,
        status: str | None = None,
        level: str | None = None,
        category: str | None = None,
        keyword: str | None = None,
    ) -> list[Risk]:
        with self._lock:
            items = list(self._rk(project_id).values())
        if status:
            items = [item for item in items if item.status == status]
        if level:
            items = [item for item in items if item.level == level]
        if category:
            items = [item for item in items if item.category == category]
        if keyword:
            items = [
                item
                for item in items
                if _contains(item.name, keyword)
                or _contains(item.code, keyword)
                or _contains(item.location, keyword)
                or _contains(item.area, keyword)
            ]
        return [self._copy(item) for item in reversed(items)]

    def create_risk(self, project_id: str, data: RiskInput) -> Risk:
        self._require_wbs(project_id, data.wbs_task_id)
        assessment = (
            _validate(RiskAssessmentInput, data.assessment, "风险评估参数不合法")
            if data.assessment is not None
            else None
        )
        with self._lock:
            bucket = self._rk(project_id)
            existing = self._find_by_key(bucket, "idempotency_key", data.idempotency_key)
            if existing is not None:
                return self._copy(existing)
            moment = _now()
            record = Risk(
                id=str(uuid4()),
                project_id=project_id,
                code=self._next_code(project_id, "risk"),
                name=data.name,
                category=data.category,
                description=data.description,
                area=data.area,
                location=data.location,
                consequence=data.consequence,
                responsible_unit=data.responsible_unit,
                responsible_person=data.responsible_person,
                measures=data.measures,
                wbs_task_id=data.wbs_task_id,
                status="pending_assessment",
                note=data.note,
                idempotency_key=data.idempotency_key,
                created_at=moment,
                updated_at=moment,
            )
            if assessment is not None:
                record = self._apply_assessment(record, assessment)
            bucket[record.id] = record
            return self._copy(record)

    @staticmethod
    def _apply_assessment(risk: Risk, data: RiskAssessmentInput) -> Risk:
        level = risk_level_of(data.likelihood, data.impact)
        moment = _aware(data.assessed_at) if data.assessed_at else _now()
        entry = RiskAssessment(
            likelihood=data.likelihood,
            impact=data.impact,
            score=data.likelihood * data.impact,
            level=level,
            consequence=data.consequence,
            measures=data.measures,
            assessor=data.assessor,
            assessed_at=moment,
            note=data.note,
        )
        history = _push(
            risk.level_history,
            {
                "from_level": risk.level,
                "to_level": level,
                "score": entry.score,
                "likelihood": entry.likelihood,
                "impact": entry.impact,
                "assessor": entry.assessor,
                "assessed_at": moment.isoformat(),
            },
        )
        to_status = "controlled" if risk.status == "controlled" else "assessed"
        event = StatusEvent(
            action="assess",
            from_status=risk.status,
            to_status=to_status,
            operator=data.assessor,
            note=data.note,
            created_at=_now(),
        )
        return risk.model_copy(
            update={
                "level": level,
                "likelihood": entry.likelihood,
                "impact": entry.impact,
                "score": entry.score,
                "consequence": entry.consequence or risk.consequence,
                "measures": entry.measures or risk.measures,
                "status": to_status,
                "assessments": _push(risk.assessments, entry),
                "level_history": history,
                "status_events": _push(risk.status_events, event),
                "updated_at": _now(),
            }
        )

    def get_risk(self, project_id: str, risk_id: str) -> Risk:
        with self._lock:
            return self._copy(self._risk_or_404(project_id, risk_id))

    def update_risk(self, project_id: str, risk_id: str, data: RiskPatch) -> Risk:
        if data.wbs_task_id is not None:
            self._require_wbs(project_id, data.wbs_task_id)
        with self._lock:
            risk = self._risk_or_404(project_id, risk_id)
            if risk.status == "released":
                raise ConflictError("已解除的安全风险不能再修改，请重新登记")
            updated = self._patched(risk, data).model_copy(update={"updated_at": _now()})
            self._rk(project_id)[risk_id] = updated
            return self._copy(updated)

    def assess_risk(self, project_id: str, risk_id: str, data: RiskAssessmentInput) -> Risk:
        payload = _validate(RiskAssessmentInput, data, "风险评估参数不合法")
        with self._lock:
            risk = self._risk_or_404(project_id, risk_id)
            if risk.status == "released":
                raise ConflictError("已解除的安全风险不能再评估")
            updated = self._apply_assessment(risk, payload)
            self._rk(project_id)[risk_id] = updated
            return self._copy(updated)

    def release_risk(self, project_id: str, risk_id: str, data: StatusActionInput) -> Risk:
        with self._lock:
            risk = self._risk_or_404(project_id, risk_id)
            if risk.status == "released":
                raise ConflictError("安全风险已解除，不能重复解除")
            moment = _now()
            event = StatusEvent(
                action="release",
                from_status=risk.status,
                to_status="released",
                operator=data.operator,
                note=data.note,
                created_at=moment,
            )
            updated = risk.model_copy(
                update={
                    "status": "released",
                    "status_events": _push(risk.status_events, event),
                    "updated_at": moment,
                }
            )
            self._rk(project_id)[risk_id] = updated
            return self._copy(updated)

    def risk_history(self, project_id: str, risk_id: str) -> list[dict[str, Any]]:
        with self._lock:
            risk = self._risk_or_404(project_id, risk_id)
            history = [
                {
                    "category": "assessment",
                    "assessed_at": entry.assessed_at,
                    "likelihood": entry.likelihood,
                    "impact": entry.impact,
                    "score": entry.score,
                    "level": entry.level,
                    "assessor": entry.assessor,
                    "note": entry.note,
                }
                for entry in risk.assessments
            ]
            history.extend(
                {"category": "status", **event.model_dump()} for event in risk.status_events
            )
        history.sort(key=lambda item: item.get("created_at") or item["assessed_at"])
        return history

    # ---------- 危险源台账 ----------
    def list_hazards(
        self,
        project_id: str,
        *,
        status: str | None = None,
        level: str | None = None,
        category: str | None = None,
        area: str | None = None,
        keyword: str | None = None,
    ) -> list[Hazard]:
        with self._lock:
            items = list(self._hz(project_id).values())
        if status:
            items = [item for item in items if item.status == status]
        if level:
            items = [item for item in items if item.level == level]
        if category:
            items = [item for item in items if item.category == category]
        if area:
            items = [item for item in items if item.area == area]
        if keyword:
            items = [
                item
                for item in items
                if _contains(item.name, keyword)
                or _contains(item.code, keyword)
                or _contains(item.location, keyword)
            ]
        return [self._copy(item) for item in reversed(items)]

    def create_hazard(self, project_id: str, data: HazardInput) -> Hazard:
        self._require_wbs(project_id, data.wbs_task_id)
        with self._lock:
            self._check_risk_ref(project_id, data.risk_id)
            bucket = self._hz(project_id)
            existing = self._find_by_key(bucket, "idempotency_key", data.idempotency_key)
            if existing is not None:
                return self._copy(existing)
            moment = _now()
            record = Hazard(
                id=str(uuid4()),
                project_id=project_id,
                code=self._next_code(project_id, "hazard"),
                name=data.name,
                category=data.category,
                level=data.level,
                area=data.area,
                location=data.location,
                wbs_task_id=data.wbs_task_id,
                risk_id=data.risk_id,
                control_unit=data.control_unit,
                control_person=data.control_person,
                measures=data.measures,
                patrol_frequency=data.patrol_frequency,
                status="active",
                note=data.note,
                idempotency_key=data.idempotency_key,
                created_at=moment,
                updated_at=moment,
            )
            bucket[record.id] = record
            return self._copy(record)

    def get_hazard(self, project_id: str, hazard_id: str) -> Hazard:
        with self._lock:
            return self._copy(self._hazard_or_404(project_id, hazard_id))

    def update_hazard(self, project_id: str, hazard_id: str, data: HazardPatch) -> Hazard:
        if data.wbs_task_id is not None:
            self._require_wbs(project_id, data.wbs_task_id)
        with self._lock:
            hazard = self._hazard_or_404(project_id, hazard_id)
            if data.risk_id is not None:
                self._check_risk_ref(project_id, data.risk_id)
            if hazard.status == "disabled" and data.level is not None:
                raise ConflictError("已停用的危险源不能调整等级")
            updated = self._patched(hazard, data).model_copy(update={"updated_at": _now()})
            self._hz(project_id)[hazard_id] = updated
            return self._copy(updated)

    def change_hazard_status(
        self, project_id: str, hazard_id: str, data: HazardStatusInput
    ) -> Hazard:
        targets = {"suspend": "suspended", "resume": "active", "disable": "disabled"}
        target = targets.get(data.action)
        if target is None:
            raise BusinessRuleError("危险源状态操作仅支持 suspend / resume / disable")
        with self._lock:
            hazard = self._hazard_or_404(project_id, hazard_id)
            allowed = {
                "active": ("suspended", "disabled"),
                "suspended": ("active", "disabled"),
                "disabled": (),
            }
            self._transition(allowed, hazard.status, target, "危险源状态")
            moment = _now()
            event = StatusEvent(
                action=data.action,
                from_status=hazard.status,
                to_status=target,
                operator=data.operator,
                note=data.note,
                created_at=moment,
            )
            updated = hazard.model_copy(
                update={
                    "status": target,
                    "status_events": _push(hazard.status_events, event),
                    "updated_at": moment,
                }
            )
            self._hz(project_id)[hazard_id] = updated
            return self._copy(updated)

    def add_control_record(
        self, project_id: str, hazard_id: str, data: ControlRecordInput
    ) -> Hazard:
        with self._lock:
            hazard = self._hazard_or_404(project_id, hazard_id)
            if hazard.status == "disabled":
                raise ConflictError("已停用的危险源不能新增管控记录")
            record = ControlRecord(
                id=str(uuid4()),
                record_type=data.record_type,
                content=data.content,
                confirmed_by=data.confirmed_by,
                note=data.note,
                recorded_at=_aware(data.recorded_at) if data.recorded_at else _now(),
            )
            updated = hazard.model_copy(
                update={
                    "control_records": _push(hazard.control_records, record),
                    "updated_at": _now(),
                }
            )
            self._hz(project_id)[hazard_id] = updated
            return self._copy(updated)

    # ---------- 安全检查 ----------
    def list_inspections(
        self,
        project_id: str,
        *,
        type: str | None = None,
        result: str | None = None,
        hazard_id: str | None = None,
        area: str | None = None,
        keyword: str | None = None,
    ) -> list[Inspection]:
        with self._lock:
            items = list(self._ins(project_id).values())
        if type:
            items = [item for item in items if item.type == type]
        if result:
            items = [item for item in items if item.result == result]
        if hazard_id:
            items = [item for item in items if item.hazard_id == hazard_id]
        if area:
            items = [item for item in items if item.area == area]
        if keyword:
            items = [
                item
                for item in items
                if _contains(item.title, keyword)
                or _contains(item.code, keyword)
                or _contains(item.location, keyword)
            ]
        return [self._copy(item) for item in reversed(items)]

    def create_inspection(self, project_id: str, data: InspectionInput) -> Inspection:
        self._require_wbs(project_id, data.wbs_task_id)
        self._require_site_log(project_id, data.site_log_id)
        with self._lock:
            self._check_hazard_ref(project_id, data.hazard_id)
            bucket = self._ins(project_id)
            existing = self._find_by_key(bucket, "idempotency_key", data.idempotency_key)
            if existing is not None:
                return self._copy(existing)
            items = [
                InspectionItem(id=str(uuid4()), **item.model_dump()) for item in data.items
            ]
            result: Literal["qualified", "unqualified"] = (
                "unqualified"
                if any(item.result == "unqualified" for item in items)
                else "qualified"
            )
            moment = _now()
            record = Inspection(
                id=str(uuid4()),
                project_id=project_id,
                code=self._next_code(project_id, "inspection"),
                title=data.title,
                type=data.type,
                area=data.area,
                location=data.location,
                hazard_id=data.hazard_id,
                wbs_task_id=data.wbs_task_id,
                site_log_id=data.site_log_id,
                inspector=data.inspector,
                inspected_at=_aware(data.inspected_at),
                items=items,
                result=result,
                description=data.description,
                attachments=data.attachments,
                idempotency_key=data.idempotency_key,
                created_at=moment,
            )
            bucket[record.id] = record
            return self._copy(record)

    def get_inspection(self, project_id: str, inspection_id: str) -> Inspection:
        with self._lock:
            return self._copy(self._inspection_or_404(project_id, inspection_id))

    def update_inspection(
        self, project_id: str, inspection_id: str, data: InspectionPatch
    ) -> Inspection:
        if "site_log_id" in data.model_fields_set:
            self._require_site_log(project_id, data.site_log_id)
        with self._lock:
            inspection = self._inspection_or_404(project_id, inspection_id)
            updated = self._patched(inspection, data)
            self._ins(project_id)[inspection_id] = updated
            return self._copy(updated)

    def convert_inspection(
        self, project_id: str, inspection_id: str, data: InspectionConvertInput
    ) -> list[SafetyIssue]:
        # 第一阶段（锁外）：读取检查记录快照，确认本次转换使用的 WBS 任务并完成只读校验
        with self._lock:
            snapshot = self._inspection_or_404(project_id, inspection_id)
        wbs_task_id = self._resolve_wbs(
            project_id, data.wbs_task_id or snapshot.wbs_task_id
        )
        # 第二阶段（锁内）：重新校验检查记录仍存在、仍属当前项目且允许转换后原子写入
        with self._lock:
            inspection = self._inspection_or_404(project_id, inspection_id)
            if inspection.project_id != project_id:
                raise NotFoundError("安全检查记录不存在")
            failed = {
                item.id: item
                for item in inspection.items
                if item.result == "unqualified"
            }
            unknown = [item_id for item_id in data.item_ids if item_id not in failed]
            if unknown:
                raise BusinessRuleError(
                    "只能把本次检查中不合格的项目转为隐患",
                    details=[{"field": "item_ids", "message": ", ".join(unknown)}],
                )
            hazard_id = data.hazard_id or inspection.hazard_id
            self._check_hazard_ref(project_id, hazard_id)
            # 转换期间检查记录被重新关联时，已校验的 WBS 任务不再适用，必须拒绝而非静默改写
            if inspection.wbs_task_id != snapshot.wbs_task_id:
                raise ConflictError(
                    "安全检查记录的 WBS 关联已被修改，请重新发起隐患转换",
                    details=[{"field": "wbs_task_id"}],
                )
            created: list[SafetyIssue] = []
            key = data.idempotency_key
            for item_id in data.item_ids:
                item = failed[item_id]
                idempotency = f"{key}:{item_id}" if key else None
                title = (
                    data.title
                    if len(data.item_ids) == 1
                    else f"{data.title}-{item.name}"
                )
                issue = self._create_issue_locked(
                    project_id,
                    IssueInput(
                        title=title,
                        type=data.type,
                        severity=data.severity,
                        location=data.location or inspection.location,
                        description=data.description or item.note,
                        hazard_id=hazard_id,
                        inspection_id=inspection.id,
                        wbs_task_id=wbs_task_id,
                        responsible_unit=data.responsible_unit,
                        responsible_person=data.responsible_person,
                        rectification_deadline=data.rectification_deadline,
                        discovered_at=inspection.inspected_at.date(),
                        idempotency_key=idempotency,
                    ),
                    created_at=_now(),
                    wbs_checked=True,
                )
                created.append(issue)
            self._ins(project_id)[inspection_id] = inspection.model_copy(
                update={"issue_count": inspection.issue_count + len(created)}
            )
            return [self._copy(issue) for issue in created]

    def list_inspection_plans(self, project_id: str) -> list[InspectionPlan]:
        with self._lock:
            items = list(self._pln(project_id).values())
        return [self._copy(item) for item in reversed(items)]

    def create_inspection_plan(self, project_id: str, data: InspectionPlanInput) -> InspectionPlan:
        with self._lock:
            record = InspectionPlan(
                id=str(uuid4()),
                project_id=project_id,
                code=self._next_code(project_id, "inspection"),
                **data.model_dump(),
                created_at=_now(),
            )
            self._pln(project_id)[record.id] = record
            return self._copy(record)

    # ---------- 安全隐患 ----------
    def list_issues(
        self,
        project_id: str,
        *,
        status: str | None = None,
        severity: str | None = None,
        type: str | None = None,
        hazard_id: str | None = None,
        responsible_unit: str | None = None,
        keyword: str | None = None,
    ) -> list[SafetyIssue]:
        self._sync_overdue(project_id)
        with self._lock:
            items = list(self._iss(project_id).values())
        if status:
            items = [item for item in items if item.status == status]
        if severity:
            items = [item for item in items if item.severity == severity]
        if type:
            items = [item for item in items if item.type == type]
        if hazard_id:
            items = [item for item in items if item.hazard_id == hazard_id]
        if responsible_unit:
            items = [item for item in items if item.responsible_unit == responsible_unit]
        if keyword:
            items = [
                item
                for item in items
                if _contains(item.title, keyword)
                or _contains(item.code, keyword)
                or _contains(item.location, keyword)
            ]
        return [self._copy(item) for item in reversed(items)]

    def _create_issue_locked(
        self,
        project_id: str,
        data: IssueInput,
        *,
        created_at: datetime | None = None,
        wbs_checked: bool = False,
    ) -> SafetyIssue:
        """隐患登记的锁内实现；调用方负责持有锁并完成前置校验。

        锁内不执行任何外部 WBS lookup：`wbs_checked=True` 表示调用方已在锁外
        通过 `_resolve_wbs` 完成校验；否则拒绝写入，避免绕过 WBS 校验。
        """
        if not wbs_checked:
            raise BusinessRuleError(
                "WBS 关联校验必须在仓储锁外完成",
                details=[{"field": "wbs_task_id"}],
            )
        self._check_hazard_ref(project_id, data.hazard_id)
        if data.inspection_id and data.inspection_id not in self._ins(project_id):
            raise BusinessRuleError(
                "关联的安全检查记录不存在", details=[{"field": "inspection_id"}]
            )
        bucket = self._iss(project_id)
        existing = self._find_by_key(bucket, "idempotency_key", data.idempotency_key)
        if existing is not None:
            return existing
        moment = created_at or _now()
        discovered = data.discovered_at or moment.date()
        event = StatusEvent(
            action="register",
            from_status=None,
            to_status="pending_rectification",
            operator=data.responsible_person,
            note=data.note,
            created_at=moment,
        )
        record = SafetyIssue(
            id=str(uuid4()),
            project_id=project_id,
            code=self._next_code(project_id, "issue"),
            title=data.title,
            type=data.type,
            severity=data.severity,
            location=data.location,
            description=data.description,
            hazard_id=data.hazard_id,
            inspection_id=data.inspection_id,
            wbs_task_id=data.wbs_task_id,
            responsible_unit=data.responsible_unit,
            responsible_person=data.responsible_person,
            rectification_deadline=data.rectification_deadline,
            discovered_at=discovered,
            status="pending_rectification",
            escalated=data.severity == "critical",
            escalate_reason="重大隐患自动标记升级" if data.severity == "critical" else "",
            status_events=[event],
            attachments=data.attachments,
            note=data.note,
            idempotency_key=data.idempotency_key,
            created_at=moment,
            updated_at=moment,
        )
        bucket[record.id] = record
        return record

    def create_issue(self, project_id: str, data: IssueInput) -> SafetyIssue:
        # WBS 关联校验必须在仓储锁外执行
        self._resolve_wbs(project_id, data.wbs_task_id)
        with self._lock:
            return self._copy(self._create_issue_locked(project_id, data, wbs_checked=True))

    def get_issue(self, project_id: str, issue_id: str) -> SafetyIssue:
        self._sync_overdue(project_id)
        with self._lock:
            return self._copy(self._issue_or_404(project_id, issue_id))

    def update_issue(self, project_id: str, issue_id: str, data: IssuePatch) -> SafetyIssue:
        with self._lock:
            issue = self._issue_or_404(project_id, issue_id)
            if issue.status == "closed":
                raise ConflictError("已关闭的安全隐患不能再修改")
            if data.severity == "critical" and not issue.escalated:
                event = StatusEvent(
                    action="escalate",
                    from_status=issue.status,
                    to_status="escalated",
                    operator=issue.responsible_person,
                    note="严重程度调整为重大，自动升级",
                    created_at=_now(),
                )
                escalated = issue.model_copy(
                    update={
                        "escalated": True,
                        "escalate_reason": "严重程度调整为重大",
                        "status_events": _push(issue.status_events, event),
                    }
                )
                issue = escalated
            updated = self._patched(issue, data).model_copy(update={"updated_at": _now()})
            self._iss(project_id)[issue_id] = updated
            return self._copy(updated)

    def delete_issue(self, project_id: str, issue_id: str) -> None:
        with self._lock:
            issue = self._issue_or_404(project_id, issue_id)
            if issue.status == "closed":
                raise ConflictError("已关闭的安全隐患不能删除")
            if issue.active_rectification_id is not None:
                raise ConflictError("该安全隐患存在进行中的整改任务，不能删除")
            del self._iss(project_id)[issue_id]

    def escalate_issue(
        self, project_id: str, issue_id: str, data: IssueEscalateInput
    ) -> SafetyIssue:
        with self._lock:
            issue = self._issue_or_404(project_id, issue_id)
            if issue.status == "closed":
                raise ConflictError("已关闭的安全隐患不能升级")
            if issue.escalated:
                raise ConflictError("该安全隐患已标记升级")
            event = StatusEvent(
                action="escalate",
                from_status=issue.status,
                to_status="escalated",
                operator=data.operator,
                note=data.reason,
                created_at=_now(),
            )
            updated = issue.model_copy(
                update={
                    "status": "escalated",
                    "escalated": True,
                    "escalate_reason": data.reason,
                    "status_events": _push(issue.status_events, event),
                    "updated_at": _now(),
                }
            )
            self._iss(project_id)[issue_id] = updated
            return self._copy(updated)

    def issue_timeline(self, project_id: str, issue_id: str) -> list[TimelineEvent]:
        self._sync_overdue(project_id)
        with self._lock:
            issue = self._issue_or_404(project_id, issue_id)
            rectifications = [
                rec for rec in self._rec(project_id).values() if rec.issue_id == issue_id
            ]
            reviews = [
                review for review in self._rev(project_id).values() if review.issue_id == issue_id
            ]
            events: list[TimelineEvent] = [
                TimelineEvent(
                    category="issue",
                    action=event.action,
                    from_status=event.from_status,
                    to_status=event.to_status,
                    operator=event.operator,
                    note=event.note,
                    created_at=event.created_at,
                )
                for event in issue.status_events
            ]
            for rec in rectifications:
                events.extend(
                    TimelineEvent(
                        category="rectification",
                        action=event.action,
                        to_status=rec.status,
                        operator=event.operator,
                        note=event.note,
                        rectification_id=rec.id,
                        rectification_code=rec.code,
                        created_at=event.created_at,
                    )
                    for event in rec.events
                )
            events.extend(
                TimelineEvent(
                    category="review",
                    action=f"review_{review.result}",
                    to_status=review.result,
                    operator=review.reviewer,
                    note=review.opinion,
                    rectification_id=review.rectification_id,
                    review_code=review.code,
                    created_at=review.created_at,
                )
                for review in reviews
            )
        events.sort(key=lambda item: item.created_at)
        return events

    # ---------- 整改通知与处理 ----------
    def list_rectifications(
        self, project_id: str, *, status: str | None = None, issue_id: str | None = None
    ) -> list[Rectification]:
        self._sync_overdue(project_id)
        with self._lock:
            items = list(self._rec(project_id).values())
        if status:
            items = [item for item in items if item.status == status]
        if issue_id:
            items = [item for item in items if item.issue_id == issue_id]
        return [self._copy(item) for item in reversed(items)]

    def create_rectification(
        self, project_id: str, issue_id: str, data: RectificationInput
    ) -> Rectification:
        with self._lock:
            issue = self._issue_or_404(project_id, issue_id)
            bucket = self._rec(project_id)
            existing = self._find_by_key(bucket, "idempotency_key", data.idempotency_key)
            if existing is not None:
                return self._copy(existing)
            if issue.status == "closed":
                raise ConflictError("已关闭的安全隐患不能生成整改通知")
            if issue.active_rectification_id is not None:
                raise ConflictError("该安全隐患已有进行中的整改任务，不能重复生成")
            moment = _now()
            record = Rectification(
                id=str(uuid4()),
                project_id=project_id,
                code=self._next_code(project_id, "rectification"),
                issue_id=issue.id,
                issue_code=issue.code,
                responsible_unit=data.responsible_unit,
                responsible_person=data.responsible_person,
                deadline=data.deadline,
                requirement=data.requirement,
                measures=data.measures,
                status="pending",
                note=data.note,
                idempotency_key=data.idempotency_key,
                events=[
                    RectificationEvent(
                        action="create",
                        operator=data.responsible_person,
                        note=data.note,
                        created_at=moment,
                    )
                ],
                created_at=moment,
                updated_at=moment,
            )
            bucket[record.id] = record
            event = StatusEvent(
                action="notify",
                from_status=issue.status,
                to_status="rectifying",
                operator=data.responsible_person,
                note=f"生成整改通知 {record.code}",
                created_at=moment,
            )
            self._iss(project_id)[issue_id] = issue.model_copy(
                update={
                    "status": "rectifying",
                    "active_rectification_id": record.id,
                    "status_events": _push(issue.status_events, event),
                    "updated_at": moment,
                }
            )
            return self._copy(record)

    def get_rectification(self, project_id: str, rectification_id: str) -> Rectification:
        self._sync_overdue(project_id)
        with self._lock:
            return self._copy(self._rectification_or_404(project_id, rectification_id))

    def submit_rectification(
        self, project_id: str, rectification_id: str, data: RectificationSubmitInput
    ) -> Rectification:
        with self._lock:
            rec = self._rectification_or_404(project_id, rectification_id)
            if rec.status not in ("pending", "processing", "returned", "overdue"):
                raise ConflictError(f"整改任务当前状态为 {rec.status}，不能提交整改结果")
            issue = self._issue_or_404(project_id, rec.issue_id)
            moment = _now()
            event = RectificationEvent(
                action="submit",
                operator=data.operator,
                note=data.note or data.completion_description,
                created_at=moment,
            )
            updated = rec.model_copy(
                update={
                    "status": "submitted",
                    "completion_description": data.completion_description,
                    "completion_result": data.completion_result,
                    "completed_at": _aware(data.completed_at) if data.completed_at else moment,
                    "attachments": data.attachments or rec.attachments,
                    "events": _push(rec.events, event),
                    "updated_at": moment,
                }
            )
            self._rec(project_id)[rectification_id] = updated
            issue_event = StatusEvent(
                action="rectify",
                from_status=issue.status,
                to_status="pending_review",
                operator=data.operator,
                note=f"整改任务 {rec.code} 提交完成申请",
                created_at=moment,
            )
            self._iss(project_id)[rec.issue_id] = issue.model_copy(
                update={
                    "status": "pending_review",
                    "status_events": _push(issue.status_events, issue_event),
                    "updated_at": moment,
                }
            )
            return self._copy(updated)

    def return_rectification(
        self, project_id: str, rectification_id: str, data: RectificationReturnInput
    ) -> Rectification:
        with self._lock:
            rec = self._rectification_or_404(project_id, rectification_id)
            if rec.status != "submitted":
                raise ConflictError("只有已提交的整改任务才能退回")
            issue = self._issue_or_404(project_id, rec.issue_id)
            moment = _now()
            event = RectificationEvent(
                action="return",
                operator=data.operator,
                note=data.reason,
                created_at=moment,
            )
            updated = rec.model_copy(
                update={
                    "status": "returned",
                    "returned_count": rec.returned_count + 1,
                    "return_reason": data.reason,
                    "events": _push(rec.events, event),
                    "updated_at": moment,
                }
            )
            self._rec(project_id)[rectification_id] = updated
            issue_event = StatusEvent(
                action="return",
                from_status=issue.status,
                to_status="rectifying",
                operator=data.operator,
                note=data.reason,
                created_at=moment,
            )
            self._iss(project_id)[rec.issue_id] = issue.model_copy(
                update={
                    "status": "rectifying",
                    "status_events": _push(issue.status_events, issue_event),
                    "updated_at": moment,
                }
            )
            return self._copy(updated)

    def mark_overdue(
        self, project_id: str, *, as_of: datetime | None = None
    ) -> list[Rectification]:
        self._sync_overdue(project_id, as_of)
        with self._lock:
            items = [
                self._copy(item)
                for item in self._rec(project_id).values()
                if item.status == "overdue"
            ]
        return items

    def _sync_overdue(self, project_id: str, as_of: datetime | None = None) -> None:
        """逾期自动标记：超过整改期限仍未提交完成申请的整改任务标记为 overdue。"""
        moment = _aware(as_of) if as_of else _now()
        with self._lock:
            for rec_id, rec in list(self._rec(project_id).items()):
                if rec.status not in ("pending", "processing", "returned"):
                    continue
                if moment <= _end_of(rec.deadline):
                    continue
                event = RectificationEvent(
                    action="overdue",
                    operator="system",
                    note=f"超过整改期限 {rec.deadline.isoformat()} 仍未提交整改结果",
                    created_at=moment,
                )
                self._rec(project_id)[rec_id] = rec.model_copy(
                    update={
                        "status": "overdue",
                        "events": _push(rec.events, event),
                        "updated_at": moment,
                    }
                )

    # ---------- 复查验收 ----------
    def list_reviews(self, project_id: str, *, issue_id: str | None = None) -> list[Review]:
        with self._lock:
            items = list(self._rev(project_id).values())
        if issue_id:
            items = [item for item in items if item.issue_id == issue_id]
        return [self._copy(item) for item in reversed(items)]

    def list_raw_inspections(self, project_id: str) -> list[Inspection]:
        """跨模块只读快照：不修改任何安全检查记录。"""
        with self._lock:
            return [self._copy(item) for item in self._ins(project_id).values()]

    def list_raw_issues(self, project_id: str) -> list[SafetyIssue]:
        """跨模块只读快照：不触发逾期同步，不修改任何隐患记录。"""
        with self._lock:
            return [self._copy(item) for item in self._iss(project_id).values()]

    def list_raw_rectifications(self, project_id: str) -> list[Rectification]:
        """跨模块只读快照：不触发逾期同步，不修改任何整改记录。"""
        with self._lock:
            return [self._copy(item) for item in self._rec(project_id).values()]

    def list_raw_reviews(self, project_id: str) -> list[Review]:
        """跨模块只读快照：不修改任何复查记录。"""
        with self._lock:
            return [self._copy(item) for item in self._rev(project_id).values()]

    def create_review(self, project_id: str, issue_id: str, data: ReviewInput) -> Review:
        with self._lock:
            issue = self._issue_or_404(project_id, issue_id)
            if issue.status != "pending_review":
                raise ConflictError("只有已提交整改结果且待复查的安全隐患才能复查")
            rectification_id = issue.active_rectification_id
            if rectification_id is None:
                raise ConflictError("该安全隐患没有待复查的整改任务")
            rec = self._rectification_or_404(project_id, rectification_id)
            if rec.status != "submitted":
                raise ConflictError("整改任务尚未提交完成申请，不能复查")
            moment = _now()
            review = Review(
                id=str(uuid4()),
                project_id=project_id,
                code=self._next_code(project_id, "review"),
                issue_id=issue.id,
                issue_code=issue.code,
                rectification_id=rec.id,
                reviewer=data.reviewer,
                reviewed_at=data.reviewed_at,
                result=data.result,
                opinion=data.opinion,
                attachments=data.attachments,
                created_at=moment,
            )
            self._rev(project_id)[review.id] = review
            rec_event = RectificationEvent(
                action=f"review_{data.result}",
                operator=data.reviewer,
                note=data.opinion,
                created_at=moment,
            )
            self._rec(project_id)[rec.id] = rec.model_copy(
                update={
                    "status": data.result,
                    "events": _push(rec.events, rec_event),
                    "updated_at": moment,
                }
            )
            if data.result == "passed":
                issue_event = StatusEvent(
                    action="review_passed",
                    from_status=issue.status,
                    to_status="closed",
                    operator=data.reviewer,
                    note=f"复查 {review.code} 通过：{data.opinion}",
                    created_at=moment,
                )
                self._iss(project_id)[issue_id] = issue.model_copy(
                    update={
                        "status": "closed",
                        "active_rectification_id": None,
                        "closed_at": moment,
                        "status_events": _push(issue.status_events, issue_event),
                        "updated_at": moment,
                    }
                )
            else:
                issue_event = StatusEvent(
                    action="review_failed",
                    from_status=issue.status,
                    to_status="rectifying",
                    operator=data.reviewer,
                    note=f"复查 {review.code} 不通过：{data.opinion}",
                    created_at=moment,
                )
                self._iss(project_id)[issue_id] = issue.model_copy(
                    update={
                        "status": "rectifying",
                        "active_rectification_id": None,
                        "status_events": _push(issue.status_events, issue_event),
                        "updated_at": moment,
                    }
                )
            return self._copy(review)

    # ---------- 专项施工方案 ----------
    def list_schemes(
        self,
        project_id: str,
        *,
        status: str | None = None,
        type: str | None = None,
        keyword: str | None = None,
    ) -> list[Scheme]:
        with self._lock:
            items = list(self._scm(project_id).values())
        if status:
            items = [item for item in items if item.status == status]
        if type:
            items = [item for item in items if item.type == type]
        if keyword:
            items = [
                item
                for item in items
                if _contains(item.name, keyword)
                or _contains(item.code, keyword)
                or _contains(item.area, keyword)
            ]
        return [self._copy(item) for item in reversed(items)]

    def create_scheme(self, project_id: str, data: SchemeInput) -> Scheme:
        with self._lock:
            bucket = self._scm(project_id)
            existing = self._find_by_key(bucket, "idempotency_key", data.idempotency_key)
            if existing is not None:
                return self._copy(existing)
            moment = _now()
            record = Scheme(
                id=str(uuid4()),
                project_id=project_id,
                code=self._next_code(project_id, "scheme"),
                name=data.name,
                type=data.type,
                area=data.area,
                preparing_unit=data.preparing_unit,
                preparer=data.preparer,
                version=data.version,
                prepared_date=data.prepared_date,
                planned_start=data.planned_start,
                attachments=data.attachments,
                status="draft",
                note=data.note,
                idempotency_key=data.idempotency_key,
                created_at=moment,
                updated_at=moment,
            )
            bucket[record.id] = record
            return self._copy(record)

    def get_scheme(self, project_id: str, scheme_id: str) -> Scheme:
        with self._lock:
            return self._copy(self._scheme_or_404(project_id, scheme_id))

    def add_scheme_version(
        self, project_id: str, scheme_id: str, data: SchemeVersionInput
    ) -> Scheme:
        with self._lock:
            scheme = self._scheme_or_404(project_id, scheme_id)
            if scheme.status == "archived":
                raise ConflictError("已归档的专项施工方案不能新增版本")
            if data.version == scheme.version:
                raise ConflictError("新版本号不能与当前版本相同")
            if any(entry.version == data.version for entry in scheme.versions):
                raise ConflictError(f"版本 {data.version} 已存在")
            moment = _now()
            version = SchemeVersion(
                version=data.version,
                change_reason=data.change_reason,
                prepared_date=data.prepared_date,
                attachments=data.attachments,
                note=data.note,
                created_at=moment,
            )
            updated = scheme.model_copy(
                update={
                    "version": data.version,
                    "prepared_date": data.prepared_date or scheme.prepared_date,
                    "versions": _push(scheme.versions, version),
                    "updated_at": moment,
                }
            )
            self._scm(project_id)[scheme_id] = updated
            return self._copy(updated)

    def change_scheme_status(
        self, project_id: str, scheme_id: str, data: SchemeActionInput
    ) -> Scheme:
        targets = {
            "submit": "pending_review",
            "pass": "review_passed",
            "return": "review_returned",
            "archive": "archived",
            "revise": "draft",
        }
        target = targets.get(data.action)
        if target is None:
            raise BusinessRuleError(
                "方案状态操作仅支持 submit / pass / return / archive / revise"
            )
        with self._lock:
            scheme = self._scheme_or_404(project_id, scheme_id)
            self._transition(_SCHEME_TRANSITIONS, scheme.status, target, "专项施工方案内部审查状态")
            moment = _now()
            event = StatusEvent(
                action=data.action,
                from_status=scheme.status,
                to_status=target,
                operator=data.operator,
                note=data.note,
                created_at=moment,
            )
            reviews = scheme.reviews
            if data.action in ("pass", "return"):
                reviews = _push(
                    reviews,
                    SchemeReview(
                        action=data.action,
                        from_status=scheme.status,
                        to_status=target,
                        reviewer=data.operator,
                        opinion=data.note,
                        created_at=moment,
                    ),
                )
            updated = scheme.model_copy(
                update={
                    "status": target,
                    "status_events": _push(scheme.status_events, event),
                    "reviews": reviews,
                    "updated_at": moment,
                }
            )
            self._scm(project_id)[scheme_id] = updated
            return self._copy(updated)

    # ---------- 危大工程监测 ----------
    def list_monitorings(
        self, project_id: str, *, status: str | None = None, hazard_id: str | None = None
    ) -> list[Monitoring]:
        with self._lock:
            items = list(self._mon(project_id).values())
        if status:
            items = [item for item in items if item.status == status]
        if hazard_id:
            items = [item for item in items if item.hazard_id == hazard_id]
        return [self._copy(item) for item in reversed(items)]

    def create_monitoring(self, project_id: str, data: MonitoringInput) -> Monitoring:
        with self._lock:
            self._check_hazard_ref(project_id, data.hazard_id)
            bucket = self._mon(project_id)
            existing = self._find_by_key(bucket, "idempotency_key", data.idempotency_key)
            if existing is not None:
                return self._copy(existing)
            moment = _now()
            record = Monitoring(
                id=str(uuid4()),
                project_id=project_id,
                code=self._next_code(project_id, "monitoring"),
                name=data.name,
                category=data.category,
                engineering_type=data.engineering_type,
                area=data.area,
                hazard_id=data.hazard_id,
                item=data.item,
                frequency=data.frequency,
                unit=data.unit,
                responsible_unit=data.responsible_unit,
                responsible_person=data.responsible_person,
                warning_threshold=data.warning_threshold,
                alarm_threshold=data.alarm_threshold,
                status="normal",
                note=data.note,
                idempotency_key=data.idempotency_key,
                created_at=moment,
                updated_at=moment,
            )
            bucket[record.id] = record
            return self._copy(record)

    def get_monitoring(self, project_id: str, monitoring_id: str) -> Monitoring:
        with self._lock:
            return self._copy(self._monitoring_or_404(project_id, monitoring_id))

    def update_monitoring(
        self, project_id: str, monitoring_id: str, data: MonitoringPatch
    ) -> Monitoring:
        with self._lock:
            monitoring = self._monitoring_or_404(project_id, monitoring_id)
            if monitoring.status == "stopped":
                raise ConflictError("已停止的监测台账不能修改")
            updated = self._patched(monitoring, data).model_copy(update={"updated_at": _now()})
            self._mon(project_id)[monitoring_id] = updated
            return self._copy(updated)

    @staticmethod
    def _reading_status(monitoring: Monitoring, value: Decimal) -> MonitoringStatus:
        magnitude = abs(value)
        if monitoring.alarm_threshold is not None and magnitude >= monitoring.alarm_threshold:
            return "alarm"
        if magnitude >= monitoring.warning_threshold:
            return "warning"
        return "normal"

    def add_reading(
        self, project_id: str, monitoring_id: str, data: MonitoringReadingInput
    ) -> Monitoring:
        with self._lock:
            monitoring = self._monitoring_or_404(project_id, monitoring_id)
            if monitoring.status == "stopped":
                raise ConflictError("已停止的监测台账不能录入数据")
            if data.idempotency_key and any(
                reading.id == data.idempotency_key for reading in monitoring.readings
            ):
                return self._copy(monitoring)
            status = self._reading_status(monitoring, data.value)
            moment = _now()
            reading = MonitoringReading(
                id=data.idempotency_key or str(uuid4()),
                value=data.value,
                measured_at=_aware(data.measured_at),
                status=status,
                operator=data.operator,
                note=data.note,
                created_at=moment,
            )
            anomaly = monitoring.anomaly_count + (1 if status != "normal" else 0)
            updated = monitoring.model_copy(
                update={
                    "readings": _push(monitoring.readings, reading),
                    "status": status,
                    "anomaly_count": anomaly,
                    "updated_at": moment,
                }
            )
            self._mon(project_id)[monitoring_id] = updated
            return self._copy(updated)

    def add_disposal(
        self, project_id: str, monitoring_id: str, data: MonitoringDisposalInput
    ) -> Monitoring:
        with self._lock:
            monitoring = self._monitoring_or_404(project_id, monitoring_id)
            last_anomaly = next(
                (
                    reading
                    for reading in reversed(monitoring.readings)
                    if reading.status != "normal"
                ),
                None,
            )
            disposal = MonitoringDisposal(
                id=str(uuid4()),
                reading_id=last_anomaly.id if last_anomaly else None,
                operator=data.operator,
                measures=data.measures,
                handled_at=_aware(data.handled_at) if data.handled_at else _now(),
                note=data.note,
                created_at=_now(),
            )
            updated = monitoring.model_copy(
                update={
                    "disposals": _push(monitoring.disposals, disposal),
                    "updated_at": _now(),
                }
            )
            self._mon(project_id)[monitoring_id] = updated
            return self._copy(updated)

    def stop_monitoring(
        self, project_id: str, monitoring_id: str, data: MonitoringStopInput
    ) -> Monitoring:
        with self._lock:
            monitoring = self._monitoring_or_404(project_id, monitoring_id)
            if monitoring.status == "stopped":
                raise ConflictError("监测台账已停止")
            updated = monitoring.model_copy(
                update={
                    "status": "stopped",
                    "note": data.note or monitoring.note,
                    "updated_at": _now(),
                }
            )
            self._mon(project_id)[monitoring_id] = updated
            return self._copy(updated)

    # ---------- 安全教育培训 ----------
    def list_trainings(
        self, project_id: str, *, type: str | None = None, keyword: str | None = None
    ) -> list[Training]:
        with self._lock:
            items = list(self._trn(project_id).values())
        if type:
            items = [item for item in items if item.type == type]
        if keyword:
            items = [
                item
                for item in items
                if _contains(item.topic, keyword)
                or _contains(item.code, keyword)
                or _contains(item.lecturer, keyword)
            ]
        return [self._copy(item) for item in reversed(items)]

    def create_training(self, project_id: str, data: TrainingInput) -> Training:
        with self._lock:
            bucket = self._trn(project_id)
            existing = self._find_by_key(bucket, "idempotency_key", data.idempotency_key)
            if existing is not None:
                return self._copy(existing)
            attendees = [Attendee(id=str(uuid4()), **item.model_dump()) for item in data.attendees]
            moment = _now()
            record = Training(
                id=str(uuid4()),
                project_id=project_id,
                code=self._next_code(project_id, "training"),
                topic=data.topic,
                type=data.type,
                trained_at=_aware(data.trained_at),
                location=data.location,
                lecturer=data.lecturer,
                organizer=data.organizer,
                content=data.content,
                attendees=attendees,
                attendee_count=len(attendees),
                passed_count=sum(1 for item in attendees if item.result == "passed"),
                failed_count=sum(1 for item in attendees if item.result == "failed"),
                absent_count=sum(1 for item in attendees if item.result == "absent"),
                attachments=data.attachments,
                note=data.note,
                idempotency_key=data.idempotency_key,
                created_at=moment,
            )
            bucket[record.id] = record
            return self._copy(record)

    def get_training(self, project_id: str, training_id: str) -> Training:
        with self._lock:
            return self._copy(self._training_or_404(project_id, training_id))

    # ---------- 应急演练 ----------
    def list_drills(
        self, project_id: str, *, status: str | None = None, type: str | None = None
    ) -> list[Drill]:
        with self._lock:
            items = list(self._drl(project_id).values())
        if status:
            items = [item for item in items if item.status == status]
        if type:
            items = [item for item in items if item.type == type]
        return [self._copy(item) for item in reversed(items)]

    def create_drill(self, project_id: str, data: DrillInput) -> Drill:
        with self._lock:
            bucket = self._drl(project_id)
            existing = self._find_by_key(bucket, "idempotency_key", data.idempotency_key)
            if existing is not None:
                return self._copy(existing)
            moment = _now()
            record = Drill(
                id=str(uuid4()),
                project_id=project_id,
                code=self._next_code(project_id, "drill"),
                name=data.name,
                type=data.type,
                planned_at=_aware(data.planned_at),
                location=data.location,
                units=data.units,
                participants=data.participants,
                plan=data.plan,
                status="planned",
                note=data.note,
                idempotency_key=data.idempotency_key,
                created_at=moment,
                updated_at=moment,
            )
            bucket[record.id] = record
            return self._copy(record)

    def get_drill(self, project_id: str, drill_id: str) -> Drill:
        with self._lock:
            return self._copy(self._drill_or_404(project_id, drill_id))

    def change_drill_status(
        self, project_id: str, drill_id: str, data: DrillActionInput
    ) -> Drill:
        targets = {"start": "in_progress", "complete": "completed", "cancel": "cancelled"}
        target = targets.get(data.action)
        if target is None:
            raise BusinessRuleError("演练状态操作仅支持 start / complete / cancel")
        with self._lock:
            drill = self._drill_or_404(project_id, drill_id)
            self._transition(_DRILL_TRANSITIONS, drill.status, target, "应急演练状态")
            moment = _now()
            event = StatusEvent(
                action=data.action,
                from_status=drill.status,
                to_status=target,
                operator=data.operator,
                note=data.note,
                created_at=moment,
            )
            updated = drill.model_copy(
                update={
                    "status": target,
                    "status_events": _push(drill.status_events, event),
                    "updated_at": moment,
                }
            )
            self._drl(project_id)[drill_id] = updated
            return self._copy(updated)

    def add_drill_process(
        self, project_id: str, drill_id: str, data: DrillProcessInput
    ) -> Drill:
        with self._lock:
            drill = self._drill_or_404(project_id, drill_id)
            if drill.status in ("completed", "cancelled"):
                raise ConflictError("已完成或已取消的演练不能再补充过程记录")
            process = DrillProcess(
                process=data.process,
                evaluation=data.evaluation,
                problems=data.problems,
                improvements=data.improvements,
                operator=data.operator,
                completed_at=_aware(data.completed_at) if data.completed_at else None,
                follow_up_status="pending",
                follow_up_deadline=data.follow_up_deadline,
                created_at=_now(),
            )
            updated = drill.model_copy(
                update={"processes": _push(drill.processes, process), "updated_at": _now()}
            )
            self._drl(project_id)[drill_id] = updated
            return self._copy(updated)

    def update_drill_follow_up(
        self, project_id: str, drill_id: str, data: DrillFollowUpInput
    ) -> Drill:
        with self._lock:
            drill = self._drill_or_404(project_id, drill_id)
            if not drill.processes:
                raise ConflictError("该演练还没有过程记录，无法更新整改跟踪")
            processes = _push(
                drill.processes[:-1],
                drill.processes[-1].model_copy(
                    update={"follow_up_status": data.status, "operator": data.operator}
                ),
            )
            updated = drill.model_copy(update={"processes": processes, "updated_at": _now()})
            self._drl(project_id)[drill_id] = updated
            return self._copy(updated)

    # ---------- 安全事件 ----------
    def list_events(
        self,
        project_id: str,
        *,
        status: str | None = None,
        type: str | None = None,
        keyword: str | None = None,
    ) -> list[SafetyEvent]:
        with self._lock:
            items = list(self._evt(project_id).values())
        if status:
            items = [item for item in items if item.status == status]
        if type:
            items = [item for item in items if item.type == type]
        if keyword:
            items = [
                item
                for item in items
                if _contains(item.title, keyword)
                or _contains(item.code, keyword)
                or _contains(item.location, keyword)
            ]
        return [self._copy(item) for item in reversed(items)]

    def create_event(self, project_id: str, data: EventInput) -> SafetyEvent:
        self._require_wbs(project_id, data.wbs_task_id)
        with self._lock:
            self._check_hazard_ref(project_id, data.hazard_id)
            bucket = self._evt(project_id)
            existing = self._find_by_key(bucket, "idempotency_key", data.idempotency_key)
            if existing is not None:
                return self._copy(existing)
            moment = _now()
            record = SafetyEvent(
                id=str(uuid4()),
                project_id=project_id,
                code=self._next_code(project_id, "event"),
                title=data.title,
                type=data.type,
                occurred_at=_aware(data.occurred_at),
                location=data.location,
                description=data.description,
                units=data.units,
                hazard_id=data.hazard_id,
                wbs_task_id=data.wbs_task_id,
                status="reported",
                attachments=data.attachments,
                note=data.note,
                idempotency_key=data.idempotency_key,
                created_at=moment,
                updated_at=moment,
            )
            bucket[record.id] = record
            return self._copy(record)

    def get_event(self, project_id: str, event_id: str) -> SafetyEvent:
        with self._lock:
            return self._copy(self._event_or_404(project_id, event_id))

    def change_event_status(
        self, project_id: str, event_id: str, data: EventActionInput
    ) -> SafetyEvent:
        targets = {"investigate": "investigating", "rectify": "rectifying", "close": "closed"}
        target = targets.get(data.action)
        if target is None:
            raise BusinessRuleError("事件状态操作仅支持 investigate / rectify / close")
        with self._lock:
            event_record = self._event_or_404(project_id, event_id)
            self._transition(_EVENT_TRANSITIONS, event_record.status, target, "安全事件状态")
            moment = _now()
            record = EventRecord(
                action=data.action,
                from_status=event_record.status,
                to_status=target,
                operator=data.operator,
                content=data.content or data.note,
                created_at=moment,
            )
            status_event = StatusEvent(
                action=data.action,
                from_status=event_record.status,
                to_status=target,
                operator=data.operator,
                note=data.note,
                created_at=moment,
            )
            updated = event_record.model_copy(
                update={
                    "status": target,
                    "records": _push(event_record.records, record),
                    "status_events": _push(event_record.status_events, status_event),
                    "updated_at": moment,
                }
            )
            self._evt(project_id)[event_id] = updated
            return self._copy(updated)

    # ---------- 总览 / 统计 / 档案 ----------
    def _snapshot(self, project_id: str) -> dict[str, list[Any]]:
        """锁内快照：保证总览、统计与档案读到一致的数据集合。"""
        with self._lock:
            return {
                "risks": list(self._rk(project_id).values()),
                "hazards": list(self._hz(project_id).values()),
                "inspections": list(self._ins(project_id).values()),
                "issues": list(self._iss(project_id).values()),
                "rectifications": list(self._rec(project_id).values()),
                "reviews": list(self._rev(project_id).values()),
                "schemes": list(self._scm(project_id).values()),
                "monitorings": list(self._mon(project_id).values()),
                "trainings": list(self._trn(project_id).values()),
                "drills": list(self._drl(project_id).values()),
                "events": list(self._evt(project_id).values()),
            }

    @staticmethod
    def _overview_of(data: dict[str, list[Any]]) -> SafetyOverview:
        risks: list[Risk] = data["risks"]
        hazards: list[Hazard] = data["hazards"]
        inspections: list[Inspection] = data["inspections"]
        issues: list[SafetyIssue] = data["issues"]
        rectifications: list[Rectification] = data["rectifications"]
        reviews: list[Review] = data["reviews"]
        schemes: list[Scheme] = data["schemes"]
        monitorings: list[Monitoring] = data["monitorings"]
        trainings: list[Training] = data["trainings"]
        drills: list[Drill] = data["drills"]
        events: list[SafetyEvent] = data["events"]

        by_level = {level: 0 for level in ("low", "medium", "high", "critical")}
        for risk in risks:
            if risk.level:
                by_level[risk.level] += 1

        def count_issue(*statuses: IssueStatus) -> int:
            return sum(1 for issue in issues if issue.status in statuses)

        passed_reviews = sum(1 for review in reviews if review.result == "passed")
        qualified = sum(1 for item in inspections if item.result == "qualified")
        return SafetyOverview(
            risk_total=len(risks),
            risk_by_level=by_level,
            risk_controlled=sum(1 for risk in risks if risk.status == "controlled"),
            risk_pending_assessment=sum(
                1 for risk in risks if risk.status == "pending_assessment"
            ),
            hazard_total=len(hazards),
            hazard_active=sum(1 for item in hazards if item.status == "active"),
            hazard_disabled=sum(1 for item in hazards if item.status == "disabled"),
            inspection_total=len(inspections),
            inspection_qualified=qualified,
            inspection_unqualified=len(inspections) - qualified,
            inspection_rate=_rate(qualified, len(inspections)),
            issue_total=len(issues),
            pending_rectification=count_issue("pending_rectification"),
            rectifying=count_issue("rectifying"),
            pending_review=count_issue("pending_review"),
            closed_issues=count_issue("closed"),
            escalated_issues=sum(1 for issue in issues if issue.escalated),
            overdue_rectifications=sum(
                1 for rec in rectifications if rec.status == "overdue"
            ),
            rectification_total=len(rectifications),
            rectification_passed=sum(1 for rec in rectifications if rec.status == "passed"),
            rectification_rate=_rate(
                sum(1 for rec in rectifications if rec.status == "passed"), len(rectifications)
            ),
            review_total=len(reviews),
            review_passed=passed_reviews,
            review_pass_rate=_rate(passed_reviews, len(reviews)),
            scheme_total=len(schemes),
            scheme_review_pending=sum(1 for item in schemes if item.status == "pending_review"),
            monitoring_total=len(monitorings),
            monitoring_warning=sum(1 for item in monitorings if item.status == "warning"),
            monitoring_alarm=sum(1 for item in monitorings if item.status == "alarm"),
            monitoring_anomalies=sum(item.anomaly_count for item in monitorings),
            training_total=len(trainings),
            training_participants=sum(item.attendee_count for item in trainings),
            drill_total=len(drills),
            drill_completed=sum(1 for item in drills if item.status == "completed"),
            event_total=len(events),
            event_open=sum(1 for item in events if item.status != "closed"),
            as_of=_today(),
        )

    def overview(self, project_id: str) -> SafetyOverview:
        self._sync_overdue(project_id)
        return self._overview_of(self._snapshot(project_id))

    def statistics(self, project_id: str, *, month: str | None = None) -> SafetyStatistics:
        if month is not None and not _MONTH_PATTERN.match(month):
            raise BusinessRuleError("统计月份格式应为 YYYY-MM")
        self._sync_overdue(project_id)
        data = self._snapshot(project_id)
        risks: list[Risk] = data["risks"]
        hazards: list[Hazard] = data["hazards"]
        inspections: list[Inspection] = data["inspections"]
        issues: list[SafetyIssue] = data["issues"]
        rectifications: list[Rectification] = data["rectifications"]
        trainings: list[Training] = data["trainings"]
        monitorings: list[Monitoring] = data["monitorings"]
        events: list[SafetyEvent] = data["events"]

        hazard_names = {item.id: item for item in hazards}
        risk_levels = {risk.id: risk.level for risk in risks}
        hazard_levels = {
            item.id: item.level
            or (risk_levels.get(item.risk_id or "") if item.risk_id else None)
            for item in hazards
        }
        by_risk_level = []
        for key, label in (
            ("low", "低"),
            ("medium", "中"),
            ("high", "高"),
            ("critical", "重大"),
        ):
            related = {hazard_id for hazard_id, level in hazard_levels.items() if level == key}
            by_risk_level.append(
                RiskLevelStat(
                    key=key,
                    label=label,
                    risks=sum(1 for level in risk_levels.values() if level == key),
                    hazards=len(related),
                    issues=sum(1 for issue in issues if issue.hazard_id in related),
                )
            )

        areas: dict[str, AreaStat] = {}
        for inspection in inspections:
            key = inspection.area or "未分区"
            stat = areas.setdefault(key, AreaStat(key=key, inspections=0, issues=0, open_issues=0))
            stat.inspections += 1
        for issue in issues:
            hazard = hazard_names.get(issue.hazard_id or "")
            key = (hazard.area if hazard else "") or "未分区"
            stat = areas.setdefault(key, AreaStat(key=key, inspections=0, issues=0, open_issues=0))
            stat.issues += 1
            if issue.status in _OPEN_ISSUE_STATUSES:
                stat.open_issues += 1

        units: dict[str, UnitStat] = {}
        for issue in issues:
            key = issue.responsible_unit
            unit_stat = units.setdefault(
                key, UnitStat(key=key, issues=0, closed_issues=0, rectifications=0, overdue=0)
            )
            unit_stat.issues += 1
            if issue.status == "closed":
                unit_stat.closed_issues += 1
        issue_units = {issue.id: issue.responsible_unit for issue in issues}
        for rec in rectifications:
            unit = issue_units.get(rec.issue_id)
            if unit is None:
                continue
            unit_stat = units.setdefault(
                unit, UnitStat(key=unit, issues=0, closed_issues=0, rectifications=0, overdue=0)
            )
            unit_stat.rectifications += 1
            if rec.status == "overdue":
                unit_stat.overdue += 1

        by_hazard = [
            HazardStat(
                hazard_id=hazard.id,
                hazard_code=hazard.code,
                hazard_name=hazard.name,
                inspections=sum(1 for item in inspections if item.hazard_id == hazard.id),
                issues=sum(1 for item in issues if item.hazard_id == hazard.id),
                open_issues=sum(
                    1
                    for item in issues
                    if item.hazard_id == hazard.id and item.status in _OPEN_ISSUE_STATUSES
                ),
            )
            for hazard in sorted(hazards, key=lambda item: item.code)
        ]

        anchor_date = _today()
        if month:
            year, month_no = (int(part) for part in month.split("-"))
            anchor_date = date(year, month_no, 1)
        month_keys = _month_range(anchor_date)

        monthly_trend = [
            MonthTrend(
                month=key,
                risks=sum(1 for risk in risks if risk.created_at.strftime("%Y-%m") == key),
                issues=sum(
                    1 for issue in issues if issue.discovered_at.strftime("%Y-%m") == key
                ),
                closed_issues=sum(
                    1
                    for issue in issues
                    if issue.closed_at is not None
                    and issue.closed_at.strftime("%Y-%m") == key
                ),
                inspections=sum(
                    1 for item in inspections if item.inspected_at.strftime("%Y-%m") == key
                ),
            )
            for key in month_keys
        ]

        training_types: dict[str, TrainingTypeStat] = {}
        for training in trainings:
            type_stat = training_types.setdefault(
                training.type,
                TrainingTypeStat(
                    key=training.type, label=training.type, sessions=0, participants=0
                ),
            )
            type_stat.sessions += 1
            type_stat.participants += training.attendee_count

        inspection_by_type = {
            key: 0 for key in ("daily", "special", "comprehensive", "pre_holiday", "resume")
        }
        for inspection in inspections:
            inspection_by_type[inspection.type] = inspection_by_type.get(inspection.type, 0) + 1
        issue_by_severity = {key: 0 for key in ("minor", "major", "critical")}
        for issue in issues:
            issue_by_severity[issue.severity] = issue_by_severity.get(issue.severity, 0) + 1
        event_by_type = {
            key: 0
            for key in ("injury", "near_miss", "property_damage", "fire", "collapse", "other")
        }
        for event in events:
            event_by_type[event.type] = event_by_type.get(event.type, 0) + 1

        warnings = [
            MonitoringWarningStat(
                monitoring_id=item.id,
                monitoring_code=item.code,
                name=item.name,
                status=item.status,
                warnings=sum(1 for reading in item.readings if reading.status == "warning"),
                alarms=sum(1 for reading in item.readings if reading.status == "alarm"),
            )
            for item in monitorings
            if any(reading.status != "normal" for reading in item.readings)
        ]

        return SafetyStatistics(
            overview=self._overview_of(data),
            by_risk_level=by_risk_level,
            by_area=sorted(areas.values(), key=lambda item: item.key),
            by_responsible_unit=sorted(units.values(), key=lambda item: item.key),
            by_hazard=by_hazard,
            monthly_trend=monthly_trend,
            by_training_type=sorted(training_types.values(), key=lambda item: item.key),
            risk_trend=monthly_trend,
            inspection_by_type=inspection_by_type,
            issue_by_severity=issue_by_severity,
            event_by_type=event_by_type,
            monitoring_warnings=warnings,
        )

    def archive(
        self,
        project_id: str,
        *,
        kind: str | None = None,
        keyword: str | None = None,
        area: str | None = None,
        responsible_unit: str | None = None,
        hazard_id: str | None = None,
    ) -> list[ArchiveEntry]:
        self._sync_overdue(project_id)
        data = self._snapshot(project_id)
        hazard_names = {item.id: item for item in data["hazards"]}
        entries: list[ArchiveEntry] = []

        def add(entry: ArchiveEntry) -> None:
            if kind and entry.kind != kind:
                return
            if area and entry.area != area:
                return
            if responsible_unit and entry.responsible_unit != responsible_unit:
                return
            if hazard_id and entry.hazard_id != hazard_id:
                return
            if keyword and not (
                _contains(entry.title, keyword)
                or _contains(entry.code, keyword)
                or _contains(entry.status, keyword)
            ):
                return
            entries.append(entry)

        for risk in data["risks"]:
            add(ArchiveEntry(
                kind="risk", id=risk.id, code=risk.code, title=risk.name, status=risk.status,
                area=risk.area, responsible_unit=risk.responsible_unit,
                occurred_on=risk.created_at.date(),
                detail={"level": risk.level, "category": risk.category},
            ))
        for hazard in data["hazards"]:
            add(ArchiveEntry(
                kind="hazard", id=hazard.id, code=hazard.code, title=hazard.name,
                status=hazard.status, area=hazard.area,
                responsible_unit=hazard.control_unit, hazard_id=hazard.id,
                occurred_on=hazard.created_at.date(),
                detail={"level": hazard.level, "category": hazard.category},
            ))
        for inspection in data["inspections"]:
            add(ArchiveEntry(
                kind="inspection", id=inspection.id, code=inspection.code,
                title=inspection.title, status=inspection.result, area=inspection.area,
                responsible_unit="", hazard_id=inspection.hazard_id,
                occurred_on=inspection.inspected_at.date(),
                detail={"type": inspection.type, "issue_count": inspection.issue_count},
            ))
        for issue in data["issues"]:
            hazard = hazard_names.get(issue.hazard_id or "")
            add(ArchiveEntry(
                kind="issue", id=issue.id, code=issue.code, title=issue.title,
                status=issue.status, area=hazard.area if hazard else "",
                responsible_unit=issue.responsible_unit, hazard_id=issue.hazard_id,
                occurred_on=issue.discovered_at,
                detail={"severity": issue.severity, "type": issue.type},
            ))
        for rec in data["rectifications"]:
            add(ArchiveEntry(
                kind="rectification", id=rec.id, code=rec.code, title=rec.issue_code,
                status=rec.status, area="", responsible_unit=rec.responsible_unit,
                occurred_on=rec.created_at.date(),
                detail={"issue_id": rec.issue_id, "deadline": rec.deadline.isoformat()},
            ))
        for review in data["reviews"]:
            add(ArchiveEntry(
                kind="review", id=review.id, code=review.code, title=review.issue_code,
                status=review.result, area="", responsible_unit="",
                occurred_on=review.reviewed_at,
                detail={"issue_id": review.issue_id, "reviewer": review.reviewer},
            ))
        for scheme in data["schemes"]:
            add(ArchiveEntry(
                kind="scheme", id=scheme.id, code=scheme.code, title=scheme.name,
                status=scheme.status, area=scheme.area,
                responsible_unit=scheme.preparing_unit, occurred_on=scheme.prepared_date,
                detail={"version": scheme.version, "type": scheme.type},
            ))
        for monitoring in data["monitorings"]:
            add(ArchiveEntry(
                kind="monitoring", id=monitoring.id, code=monitoring.code,
                title=monitoring.name, status=monitoring.status, area=monitoring.area,
                responsible_unit=monitoring.responsible_unit,
                hazard_id=monitoring.hazard_id, occurred_on=monitoring.created_at.date(),
                detail={"item": monitoring.item, "anomaly_count": monitoring.anomaly_count},
            ))
        for training in data["trainings"]:
            add(ArchiveEntry(
                kind="training", id=training.id, code=training.code, title=training.topic,
                status=training.type, area=training.location,
                responsible_unit=training.organizer, occurred_on=training.trained_at.date(),
                detail={"attendees": training.attendee_count, "passed": training.passed_count},
            ))
        for drill in data["drills"]:
            add(ArchiveEntry(
                kind="drill", id=drill.id, code=drill.code, title=drill.name,
                status=drill.status, area=drill.location, responsible_unit="",
                occurred_on=drill.planned_at.date(),
                detail={"type": drill.type, "processes": len(drill.processes)},
            ))
        for event in data["events"]:
            add(ArchiveEntry(
                kind="event", id=event.id, code=event.code, title=event.title,
                status=event.status, area=event.location, responsible_unit="",
                hazard_id=event.hazard_id, occurred_on=event.occurred_at.date(),
                detail={"type": event.type},
            ))
        entries.sort(key=lambda item: (item.occurred_on, item.code), reverse=True)
        return entries


def _month_range(anchor: date, count: int = 6) -> list[str]:
    """生成以 anchor 所在月份为起点、向前连续 count 个月的月份键。"""
    months: list[str] = []
    year, month = anchor.year, anchor.month
    for _ in range(count):
        months.append(f"{year:04d}-{month:02d}")
        month -= 1
        if month == 0:
            year, month = year - 1, 12
    return months
