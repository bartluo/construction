"""工程质量管理：独立 Repository 接口与进程内存实现。

覆盖质量标准、检验批、质量检查、质量问题、整改通知/处理、复查验收、
材料质量检查、工程质量验收与质量统计。
数据仅保存在应用进程内，重启即丢失；不连接数据库、不含 ORM 或迁移。

编号生成、状态流转和所有写入全部在单把 Repository 锁内完成；业务校验先于写入，
失败不留下部分数据；状态事件与检查/整改/复查历史只追加、不改写、不删除。

与 WBS、物料模块的关联通过只读查询接口完成（由 API 层注入），不直接访问其它模块存储，
也不修改物料库存或采购数据。
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from datetime import UTC, date, datetime, time
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from threading import RLock
from typing import Any, Literal, Protocol, Self
from uuid import uuid4

from pydantic import BaseModel, Field, ValidationError, model_validator

from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError

# ---------------- 枚举 ----------------
Specialty = Literal["building", "structure", "mep", "decoration", "municipal", "other"]
StandardStatus = Literal["active", "disabled"]
ItemCategory = Literal["size", "material", "appearance", "functional", "safety", "other"]
CheckMethod = Literal["measure", "visual", "sample", "test_report", "other"]
InspectionLotStatus = Literal[
    "draft", "pending_inspection", "inspecting", "pending_acceptance", "qualified", "unqualified"
]
CheckType = Literal["daily", "special", "process", "material"]
CheckItemResult = Literal["qualified", "unqualified", "not_applicable"]
IssueType = Literal[
    "workmanship", "material", "size_deviation", "process", "document", "safety", "other"
]
IssueSeverity = Literal["minor", "major", "critical"]
IssueStatus = Literal[
    "pending_rectification", "rectifying", "pending_review", "closed", "escalated"
]
RectificationStatus = Literal[
    "pending", "processing", "submitted", "returned", "overdue", "passed", "failed", "cancelled"
]
ReviewResult = Literal["passed", "failed"]
MaterialCheckResult = Literal["pending", "qualified", "unqualified"]
AcceptanceLevel = Literal["subitem", "subdivision", "unit"]
AcceptanceResult = Literal["qualified", "unqualified"]

CENT = Decimal("0.01")
QUANTITY_UNIT = Decimal("0.001")
ZERO_QUANTITY = Decimal("0.000")
_MONTH_PATTERN = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
_CODE_PREFIXES = {
    "standard": "QST",
    "lot": "QLT",
    "check": "QCK",
    "issue": "QIS",
    "rectification": "QRC",
    "review": "QRV",
    "material_check": "QMC",
    "acceptance": "QAC",
    "archive": "QAR",
}
_QUANTITY_FIELDS = {"quantity"}

# 检验批允许的状态迁移：合法跳转白名单，其余一律拒绝
_LOT_TRANSITIONS: dict[InspectionLotStatus, tuple[InspectionLotStatus, ...]] = {
    "draft": ("pending_inspection",),
    "pending_inspection": ("inspecting",),
    "inspecting": ("pending_acceptance",),
    "pending_acceptance": ("qualified", "unqualified"),
    "qualified": (),
    "unqualified": (),
}
# 已定稿（不可再改原始记录）的检验批状态
_LOT_LOCKED_STATUSES: tuple[InspectionLotStatus, ...] = (
    "pending_acceptance",
    "qualified",
    "unqualified",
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


def _to_decimal(value: Decimal | str | int | float, label: str, unit: Decimal) -> Decimal:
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
    return amount.quantize(unit, rounding=ROUND_HALF_UP)


def _quantity(value: Decimal | str | int | float) -> Decimal:
    """进场数量保留三位小数。"""
    return _to_decimal(value, "数量", QUANTITY_UNIT)


def _money(value: Decimal | str | int | float) -> Decimal:
    """金额/比率保留两位小数。"""
    return _to_decimal(value, "金额", CENT)


def _qsum(values: Iterable[Decimal]) -> Decimal:
    return _quantity(sum(values, ZERO_QUANTITY))


def _now() -> datetime:
    return datetime.now(UTC)


def _aware(value: datetime) -> datetime:
    """统一把无时区输入视为 UTC，保证全部时间为时区感知。"""
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def _today() -> date:
    return datetime.now(UTC).date()


def _end_of(day: date) -> datetime:
    """整改期限按自然日到期，当日 23:59:59 之后视为逾期。"""
    return datetime.combine(day, time(23, 59, 59), tzinfo=UTC)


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


class _NormalizedInput(BaseModel):
    """把入参数量统一转成 Decimal，避免 float 进入累计与存储。"""

    @model_validator(mode="before")
    @classmethod
    def _normalize(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        normalized = dict(data)
        for key, value in data.items():
            if key in _QUANTITY_FIELDS and value is not None and not isinstance(value, Decimal):
                normalized[key] = _quantity(value)
        return normalized


class _TimeAwareModel(BaseModel):
    """无时区 datetime 输入统一按 UTC 处理。"""

    @model_validator(mode="after")
    def _ensure_aware(self) -> Self:
        for name in type(self).model_fields:
            value = getattr(self, name)
            if isinstance(value, datetime) and value.tzinfo is None:
                object.__setattr__(self, name, value.replace(tzinfo=UTC))
        return self


# ---------------- 质量标准 ----------------
class StandardItemInput(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    category: ItemCategory = "other"
    method: CheckMethod = "visual"
    standard: str = Field(min_length=1, max_length=2000)
    acceptance_requirement: str = Field(default="", max_length=2000)
    sort_order: int = Field(default=0, ge=0, le=9999)


class StandardItem(StandardItemInput):
    id: str


class StandardInput(_TimeAwareModel):
    name: str = Field(min_length=1, max_length=200)
    specialty: Specialty
    subdivision: str = Field(default="", max_length=200)
    subitem: str = Field(default="", max_length=200)
    basis: str = Field(default="", max_length=500)
    version: str = Field(default="V1", min_length=1, max_length=32)
    effective_date: date | None = None
    note: str = Field(default="", max_length=1000)
    items: list[StandardItemInput] = Field(default_factory=list)


class StandardPatch(_TimeAwareModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    specialty: Specialty | None = None
    subdivision: str | None = Field(default=None, max_length=200)
    subitem: str | None = Field(default=None, max_length=200)
    basis: str | None = Field(default=None, max_length=500)
    effective_date: date | None = None
    note: str | None = Field(default=None, max_length=1000)
    items: list[StandardItemInput] | None = None


class Standard(BaseModel):
    id: str
    project_id: str
    code: str
    name: str
    specialty: Specialty
    subdivision: str
    subitem: str
    basis: str
    version: str
    effective_date: date | None = None
    note: str
    items: list[StandardItem] = Field(default_factory=list)
    status: StandardStatus
    version_history: list[dict[str, Any]] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class StandardVersionInput(BaseModel):
    """发布新版本：复制当前检查项目（或指定新检查项目），版本号递增。"""

    version: str = Field(min_length=1, max_length=32)
    basis: str = Field(default="", max_length=500)
    note: str = Field(default="", max_length=1000)
    effective_date: date | None = None
    items: list[StandardItemInput] | None = None


# ---------------- 检验批 ----------------
class LotStandardRef(BaseModel):
    """检验批引用标准时的快照：保留编号与版本，标准后续停用/升级不影响历史记录。"""

    standard_id: str
    standard_code: str
    standard_version: str
    standard_name: str


class LotCheckItem(BaseModel):
    """检验批内的检查项目快照（来自引用的质量标准版本）。"""

    id: str
    name: str
    category: ItemCategory
    method: CheckMethod
    standard: str
    acceptance_requirement: str
    sort_order: int


class LotInput(_TimeAwareModel):
    name: str = Field(min_length=1, max_length=200)
    wbs_task_id: str | None = None
    subdivision: str = Field(default="", max_length=200)
    subitem: str = Field(default="", max_length=200)
    specialty: Specialty = "building"
    location: str = Field(default="", max_length=300)
    team: str = Field(default="", max_length=200)
    construction_unit: str = Field(default="", max_length=200)
    supervisor_unit: str = Field(default="", max_length=200)
    construction_date: date
    standard_ids: list[str] = Field(default_factory=list)
    note: str = Field(default="", max_length=1000)


class LotPatch(_TimeAwareModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    wbs_task_id: str | None = None
    subdivision: str | None = Field(default=None, max_length=200)
    subitem: str | None = Field(default=None, max_length=200)
    specialty: Specialty | None = None
    location: str | None = Field(default=None, max_length=300)
    team: str | None = Field(default=None, max_length=200)
    construction_unit: str | None = Field(default=None, max_length=200)
    supervisor_unit: str | None = Field(default=None, max_length=200)
    construction_date: date | None = None
    standard_ids: list[str] | None = None
    note: str | None = Field(default=None, max_length=1000)


class LotStatusEvent(BaseModel):
    action: str
    from_status: InspectionLotStatus | None
    to_status: InspectionLotStatus
    operator: str
    note: str
    created_at: datetime


class InspectionLot(BaseModel):
    id: str
    project_id: str
    code: str
    name: str
    wbs_task_id: str | None = None
    subdivision: str
    subitem: str
    specialty: Specialty
    location: str
    team: str
    construction_unit: str
    supervisor_unit: str
    construction_date: date
    standards: list[LotStandardRef] = Field(default_factory=list)
    check_items: list[LotCheckItem] = Field(default_factory=list)
    status: InspectionLotStatus
    status_events: list[LotStatusEvent] = Field(default_factory=list)
    latest_check_id: str | None = None
    note: str
    created_at: datetime
    updated_at: datetime


class StatusActionInput(BaseModel):
    operator: str = Field(default="", max_length=100)
    note: str = Field(default="", max_length=1000)


# ---------------- 质量检查 ----------------
class CheckItemRecordInput(BaseModel):
    check_item_id: str = Field(min_length=1)
    result: CheckItemResult
    remark: str = Field(default="", max_length=1000)


class CheckItemRecord(BaseModel):
    check_item_id: str
    name: str
    category: ItemCategory
    method: CheckMethod
    standard: str
    acceptance_requirement: str
    result: CheckItemResult
    remark: str


class AttachmentInput(BaseModel):
    """附件接口：仅登记元数据引用，本阶段不落盘、不扩展外部文件系统授权。"""

    name: str = Field(min_length=1, max_length=200)
    url: str = Field(min_length=1, max_length=500)
    note: str = Field(default="", max_length=500)


class Attachment(BaseModel):
    id: str
    name: str
    url: str
    note: str
    created_at: datetime


class CheckInput(_TimeAwareModel):
    lot_id: str = Field(min_length=1)
    type: CheckType = "daily"
    inspector: str = Field(min_length=1, max_length=100)
    checked_at: datetime
    location: str = Field(default="", max_length=300)
    description: str = Field(default="", max_length=2000)
    items: list[CheckItemRecordInput] = Field(default_factory=list)
    attachments: list[AttachmentInput] = Field(default_factory=list)
    idempotency_key: str | None = Field(default=None, max_length=100)


class CheckRecord(BaseModel):
    id: str
    project_id: str
    code: str
    lot_id: str
    lot_code: str
    type: CheckType
    inspector: str
    checked_at: datetime
    location: str
    description: str
    items: list[CheckItemRecord] = Field(default_factory=list)
    attachments: list[Attachment] = Field(default_factory=list)
    result: Literal["qualified", "unqualified"]
    unqualified_count: int
    idempotency_key: str | None = None
    created_at: datetime


# ---------------- 质量问题 ----------------
class IssueInput(_TimeAwareModel):
    title: str = Field(min_length=1, max_length=200)
    type: IssueType = "workmanship"
    severity: IssueSeverity = "minor"
    discovered_at: datetime
    location: str = Field(min_length=1, max_length=300)
    description: str = Field(default="", max_length=2000)
    lot_id: str | None = None
    check_id: str | None = None
    wbs_task_id: str | None = None
    responsible_unit: str = Field(min_length=1, max_length=200)
    responsible_person: str = Field(min_length=1, max_length=100)
    rectification_deadline: date
    attachments: list[AttachmentInput] = Field(default_factory=list)
    idempotency_key: str | None = Field(default=None, max_length=100)


class IssuePatch(_TimeAwareModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    type: IssueType | None = None
    severity: IssueSeverity | None = None
    discovered_at: datetime | None = None
    location: str | None = Field(default=None, min_length=1, max_length=300)
    description: str | None = Field(default=None, max_length=2000)
    wbs_task_id: str | None = None
    responsible_unit: str | None = Field(default=None, min_length=1, max_length=200)
    responsible_person: str | None = Field(default=None, min_length=1, max_length=100)
    rectification_deadline: date | None = None


class IssueStatusEvent(BaseModel):
    action: str
    from_status: IssueStatus
    to_status: IssueStatus
    operator: str
    note: str
    created_at: datetime


class SiteLogBrief(BaseModel):
    """施工日志只读摘要，用于质量问题/整改过程展示；质量模块不修改原始施工日志。"""

    id: str
    log_no: str
    log_date: date
    construction_location: str
    title: str
    overview: str
    status: str


class QualityIssue(BaseModel):
    id: str
    project_id: str
    code: str
    title: str
    type: IssueType
    severity: IssueSeverity
    discovered_at: datetime
    location: str
    description: str
    lot_id: str | None = None
    check_id: str | None = None
    wbs_task_id: str | None = None
    material_check_id: str | None = None
    responsible_unit: str
    responsible_person: str
    rectification_deadline: date
    status: IssueStatus
    status_events: list[IssueStatusEvent] = Field(default_factory=list)
    attachments: list[Attachment] = Field(default_factory=list)
    site_log_ids: list[str] = Field(default_factory=list)
    site_logs: list[SiteLogBrief] = Field(default_factory=list)
    active_rectification_id: str | None = None
    closed_at: datetime | None = None
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


# ---------------- 整改通知与处理 ----------------
class RectificationInput(_TimeAwareModel):
    responsible_unit: str = Field(min_length=1, max_length=200)
    responsible_person: str = Field(min_length=1, max_length=100)
    deadline: date
    requirement: str = Field(min_length=1, max_length=2000)
    measures: str = Field(default="", max_length=2000)
    operator: str = Field(default="", max_length=100)
    idempotency_key: str | None = Field(default=None, max_length=100)


class RectificationSubmitInput(_TimeAwareModel):
    completed_at: datetime
    description: str = Field(min_length=1, max_length=2000)
    result: str = Field(min_length=1, max_length=2000)
    operator: str = Field(default="", max_length=100)
    attachments: list[AttachmentInput] = Field(default_factory=list)


class RectificationReturnInput(BaseModel):
    reason: str = Field(min_length=1, max_length=1000)
    operator: str = Field(default="", max_length=100)


class RectificationEvent(BaseModel):
    action: str
    from_status: RectificationStatus | None
    to_status: RectificationStatus
    operator: str
    note: str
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
    rectification_started_at: datetime | None = None
    rectification_note: str = ""
    rectification_location: str = ""
    site_log_ids: list[str] = Field(default_factory=list)
    site_logs: list[SiteLogBrief] = Field(default_factory=list)
    returned_count: int = 0
    return_reason: str = ""
    attachments: list[Attachment] = Field(default_factory=list)
    events: list[RectificationEvent] = Field(default_factory=list)
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


# ---------------- 复查验收 ----------------
class ReviewInput(BaseModel):
    reviewer: str = Field(min_length=1, max_length=100)
    reviewed_at: date
    result: ReviewResult
    opinion: str = Field(min_length=1, max_length=2000)
    attachments: list[AttachmentInput] = Field(default_factory=list)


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


# ---------------- 材料质量检查 ----------------
class MaterialCheckInput(_NormalizedInput, _TimeAwareModel):
    material_id: str | None = None
    material_name: str = Field(default="", max_length=200)
    specification: str = Field(default="", max_length=200)
    batch_no: str = Field(min_length=1, max_length=100)
    supplier: str = Field(default="", max_length=200)
    supplier_source: str = Field(default="", max_length=300)
    quantity: Decimal = Field(default=ZERO_QUANTITY, ge=ZERO_QUANTITY)
    unit: str = Field(default="", max_length=50)
    arrived_at: date
    certificate_no: str = Field(default="", max_length=200)
    test_report_no: str = Field(default="", max_length=200)
    note: str = Field(default="", max_length=1000)


class MaterialCheckPatch(_NormalizedInput, _TimeAwareModel):
    specification: str | None = Field(default=None, max_length=200)
    batch_no: str | None = Field(default=None, min_length=1, max_length=100)
    supplier: str | None = Field(default=None, max_length=200)
    supplier_source: str | None = Field(default=None, max_length=300)
    quantity: Decimal | None = Field(default=None, ge=ZERO_QUANTITY)
    unit: str | None = Field(default=None, max_length=50)
    arrived_at: date | None = None
    certificate_no: str | None = Field(default=None, max_length=200)
    test_report_no: str | None = Field(default=None, max_length=200)
    note: str | None = Field(default=None, max_length=1000)


class MaterialCheckResultInput(BaseModel):
    result: Literal["qualified", "unqualified"]
    inspector: str = Field(min_length=1, max_length=100)
    inspected_at: datetime
    opinion: str = Field(default="", max_length=2000)
    attachments: list[AttachmentInput] = Field(default_factory=list)


class MaterialCheckConvertInput(BaseModel):
    severity: IssueSeverity = "major"
    responsible_unit: str = Field(min_length=1, max_length=200)
    responsible_person: str = Field(min_length=1, max_length=100)
    rectification_deadline: date
    title: str = Field(default="", max_length=200)


class MaterialCheckEvent(BaseModel):
    action: str
    from_status: MaterialCheckResult
    to_status: MaterialCheckResult
    operator: str
    note: str
    created_at: datetime


class MaterialQualityCheck(BaseModel):
    id: str
    project_id: str
    code: str
    material_id: str | None = None
    material_name: str
    specification: str
    batch_no: str
    supplier: str
    supplier_source: str
    quantity: Decimal
    unit: str
    arrived_at: date
    certificate_no: str
    test_report_no: str
    note: str
    status: MaterialCheckResult
    inspector: str = ""
    inspected_at: datetime | None = None
    opinion: str = ""
    attachments: list[Attachment] = Field(default_factory=list)
    events: list[MaterialCheckEvent] = Field(default_factory=list)
    issue_id: str | None = None
    created_at: datetime
    updated_at: datetime


# ---------------- 工程质量验收 ----------------
class AcceptanceInput(_TimeAwareModel):
    level: AcceptanceLevel
    name: str = Field(min_length=1, max_length=200)
    specialty: Specialty = "building"
    subdivision: str = Field(default="", max_length=200)
    subitem: str = Field(default="", max_length=200)
    lot_ids: list[str] = Field(default_factory=list)
    inspector: str = Field(min_length=1, max_length=100)
    accepted_at: date
    result: AcceptanceResult
    opinion: str = Field(min_length=1, max_length=2000)
    remaining_issues: str = Field(default="", max_length=2000)
    attachments: list[AttachmentInput] = Field(default_factory=list)
    idempotency_key: str | None = Field(default=None, max_length=100)


class Acceptance(BaseModel):
    id: str
    project_id: str
    code: str
    level: AcceptanceLevel
    name: str
    specialty: Specialty
    subdivision: str
    subitem: str
    lot_ids: list[str] = Field(default_factory=list)
    lot_codes: list[str] = Field(default_factory=list)
    inspector: str
    accepted_at: date
    result: AcceptanceResult
    opinion: str
    remaining_issues: str
    related_issue_ids: list[str] = Field(default_factory=list)
    attachments: list[Attachment] = Field(default_factory=list)
    idempotency_key: str | None = None
    created_at: datetime


# ---------------- 质量档案 ----------------
class ArchiveEntry(BaseModel):
    entity: str
    entity_id: str
    code: str
    title: str
    status: str
    happened_at: datetime
    detail: str = ""


# ---------------- 统计 ----------------
class SpecialtyStat(BaseModel):
    key: str
    label: str
    lots: int = 0
    qualified_lots: int = 0
    unqualified_lots: int = 0
    issues: int = 0
    closed_issues: int = 0


class LocationStat(BaseModel):
    key: str
    lots: int = 0
    issues: int = 0
    open_issues: int = 0


class UnitStat(BaseModel):
    key: str
    issues: int = 0
    closed_issues: int = 0
    overdue: int = 0
    rectifications: int = 0


class MonthTrend(BaseModel):
    month: str
    issues: int = 0
    closed_issues: int = 0
    severe_issues: int = 0


class QualityOverview(BaseModel):
    lot_total: int = 0
    lot_qualified: int = 0
    lot_unqualified: int = 0
    lot_pending: int = 0
    check_count: int = 0
    issue_total: int = 0
    pending_rectification: int = 0
    rectifying: int = 0
    pending_review: int = 0
    closed_issues: int = 0
    escalated_issues: int = 0
    overdue_rectifications: int = 0
    rectification_total: int = 0
    rectification_passed: int = 0
    rectification_rate: float = 0.0
    review_total: int = 0
    review_passed: int = 0
    review_pass_rate: float = 0.0
    material_check_total: int = 0
    material_unqualified: int = 0
    acceptance_total: int = 0
    acceptance_qualified: int = 0
    open_issues: int = 0
    quality_rate: float = 0.0
    as_of: date


class QualityStatistics(BaseModel):
    overview: QualityOverview
    by_specialty: list[SpecialtyStat] = Field(default_factory=list)
    by_location: list[LocationStat] = Field(default_factory=list)
    by_responsible_unit: list[UnitStat] = Field(default_factory=list)
    monthly_trend: list[MonthTrend] = Field(default_factory=list)
    specialties: list[SpecialtyStat] = Field(default_factory=list)


SPECIALTY_LABELS: dict[str, str] = {
    "building": "土建",
    "structure": "结构",
    "mep": "机电",
    "decoration": "装饰",
    "municipal": "市政",
    "other": "其他",
}

# 只读关联查询：由 API 层注入，避免质量模块直接依赖 WBS / 物料存储
WbsLookup = Callable[[str, str], Any]
MaterialLookup = Callable[[str, str], Any]
SiteLogLookup = Callable[[str, str], Any]


class QualityRepository(Protocol):
    # 质量标准
    def list_standards(
        self,
        project_id: str,
        *,
        status: str | None = None,
        specialty: str | None = None,
        subdivision: str | None = None,
        subitem: str | None = None,
        search: str | None = None,
    ) -> list[Standard]: ...
    def get_standard(self, project_id: str, standard_id: str) -> Standard: ...
    def create_standard(self, project_id: str, data: StandardInput) -> Standard: ...
    def update_standard(
        self, project_id: str, standard_id: str, patch: StandardPatch
    ) -> Standard: ...
    def disable_standard(self, project_id: str, standard_id: str, note: str = "") -> Standard: ...
    def new_standard_version(
        self, project_id: str, standard_id: str, data: StandardVersionInput
    ) -> Standard: ...
    # 检验批
    def list_lots(
        self,
        project_id: str,
        *,
        status: str | None = None,
        specialty: str | None = None,
        wbs_task_id: str | None = None,
        location: str | None = None,
        search: str | None = None,
    ) -> list[InspectionLot]: ...
    def get_lot(self, project_id: str, lot_id: str) -> InspectionLot: ...
    def create_lot(self, project_id: str, data: LotInput) -> InspectionLot: ...
    def update_lot(self, project_id: str, lot_id: str, patch: LotPatch) -> InspectionLot: ...
    def change_lot_status(
        self, project_id: str, lot_id: str, action: str, data: StatusActionInput
    ) -> InspectionLot: ...
    def delete_lot(self, project_id: str, lot_id: str) -> None: ...
    # 质量检查
    def list_checks(
        self,
        project_id: str,
        *,
        lot_id: str | None = None,
        type: str | None = None,
        result: str | None = None,
        search: str | None = None,
    ) -> list[CheckRecord]: ...
    def get_check(self, project_id: str, check_id: str) -> CheckRecord: ...
    def create_check(self, project_id: str, data: CheckInput) -> CheckRecord: ...
    # 质量问题
    def list_issues(
        self,
        project_id: str,
        *,
        status: str | None = None,
        severity: str | None = None,
        type: str | None = None,
        lot_id: str | None = None,
        wbs_task_id: str | None = None,
        responsible_unit: str | None = None,
        search: str | None = None,
    ) -> list[QualityIssue]: ...
    def get_issue(self, project_id: str, issue_id: str) -> QualityIssue: ...
    def create_issue(self, project_id: str, data: IssueInput) -> QualityIssue: ...
    def update_issue(self, project_id: str, issue_id: str, patch: IssuePatch) -> QualityIssue: ...
    def delete_issue(self, project_id: str, issue_id: str) -> None: ...
    def escalate_issue(
        self, project_id: str, issue_id: str, data: StatusActionInput
    ) -> QualityIssue: ...
    def issue_timeline(self, project_id: str, issue_id: str) -> list[dict[str, Any]]: ...
    # 整改
    def list_rectifications(
        self,
        project_id: str,
        *,
        status: str | None = None,
        issue_id: str | None = None,
        overdue: bool | None = None,
        responsible_unit: str | None = None,
        search: str | None = None,
    ) -> list[Rectification]: ...
    def get_rectification(self, project_id: str, rectification_id: str) -> Rectification: ...
    def create_rectification(
        self, project_id: str, issue_id: str, data: RectificationInput
    ) -> Rectification: ...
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
        self, project_id: str, *, issue_id: str | None = None, result: str | None = None
    ) -> list[Review]: ...
    def create_review(self, project_id: str, issue_id: str, data: ReviewInput) -> Review: ...
    # 质量问题关联施工日志（只读边界）
    def link_site_logs(
        self, project_id: str, issue_id: str, log_ids: list[str]
    ) -> QualityIssue: ...
    def unlink_site_log(self, project_id: str, issue_id: str, log_id: str) -> QualityIssue: ...
    def link_rectification_site_logs(
        self, project_id: str, rectification_id: str, log_ids: list[str]
    ) -> Rectification: ...
    def unlink_rectification_site_log(
        self, project_id: str, rectification_id: str, log_id: str
    ) -> Rectification: ...
    # 材料质量检查
    def list_material_checks(
        self,
        project_id: str,
        *,
        status: str | None = None,
        material_id: str | None = None,
        search: str | None = None,
    ) -> list[MaterialQualityCheck]: ...
    def get_material_check(self, project_id: str, check_id: str) -> MaterialQualityCheck: ...
    def create_material_check(
        self, project_id: str, data: MaterialCheckInput
    ) -> MaterialQualityCheck: ...
    def update_material_check(
        self, project_id: str, check_id: str, patch: MaterialCheckPatch
    ) -> MaterialQualityCheck: ...
    def record_material_result(
        self, project_id: str, check_id: str, data: MaterialCheckResultInput
    ) -> MaterialQualityCheck: ...
    def convert_material_check(
        self, project_id: str, check_id: str, data: MaterialCheckConvertInput
    ) -> QualityIssue: ...
    # 验收
    def list_acceptances(
        self,
        project_id: str,
        *,
        level: str | None = None,
        result: str | None = None,
        search: str | None = None,
    ) -> list[Acceptance]: ...
    def get_acceptance(self, project_id: str, acceptance_id: str) -> Acceptance: ...
    def create_acceptance(self, project_id: str, data: AcceptanceInput) -> Acceptance: ...
    # 档案与统计
    def archive(
        self,
        project_id: str,
        *,
        entity: str | None = None,
        start: date | None = None,
        end: date | None = None,
        search: str | None = None,
    ) -> list[ArchiveEntry]: ...
    def statistics(self, project_id: str, *, month: str | None = None) -> QualityStatistics: ...
    def overview(self, project_id: str) -> QualityOverview: ...


def _rate(numerator: int, denominator: int) -> float:
    if denominator <= 0:
        return 0.0
    return float(_money(Decimal(numerator) * Decimal("100") / Decimal(denominator)))


def _contains(value: str, needle: str) -> bool:
    return needle.lower() in value.lower()


def _push[T](items: list[T], *new: T) -> list[T]:
    """追加式历史：返回包含旧记录与新事件的列表，原列表不被修改。"""
    return [*items, *new]


class InMemoryQualityRepository:
    """进程内质量管理仓储：单锁保护全部读写，先校验后写入，事件只追加。"""

    def __init__(
        self,
        wbs_lookup: WbsLookup | None = None,
        material_lookup: MaterialLookup | None = None,
        site_log_lookup: SiteLogLookup | None = None,
    ) -> None:
        self._standards: dict[str, dict[str, Standard]] = {}
        self._lots: dict[str, dict[str, InspectionLot]] = {}
        self._checks: dict[str, dict[str, CheckRecord]] = {}
        self._issues: dict[str, dict[str, QualityIssue]] = {}
        self._rectifications: dict[str, dict[str, Rectification]] = {}
        self._reviews: dict[str, dict[str, Review]] = {}
        self._material_checks: dict[str, dict[str, MaterialQualityCheck]] = {}
        self._acceptances: dict[str, dict[str, Acceptance]] = {}
        self._sequences: dict[str, dict[str, int]] = {}
        self._lock = RLock()
        self._wbs_lookup = wbs_lookup
        self._material_lookup = material_lookup
        self._site_log_lookup = site_log_lookup

    # ---------- 内部工具 ----------
    def _std(self, project_id: str) -> dict[str, Standard]:
        return self._standards.setdefault(project_id, {})

    def _lot(self, project_id: str) -> dict[str, InspectionLot]:
        return self._lots.setdefault(project_id, {})

    def _chk(self, project_id: str) -> dict[str, CheckRecord]:
        return self._checks.setdefault(project_id, {})

    def _iss(self, project_id: str) -> dict[str, QualityIssue]:
        return self._issues.setdefault(project_id, {})

    def _rec(self, project_id: str) -> dict[str, Rectification]:
        return self._rectifications.setdefault(project_id, {})

    def _rev(self, project_id: str) -> dict[str, Review]:
        return self._reviews.setdefault(project_id, {})

    def _mchk(self, project_id: str) -> dict[str, MaterialQualityCheck]:
        return self._material_checks.setdefault(project_id, {})

    def _acc(self, project_id: str) -> dict[str, Acceptance]:
        return self._acceptances.setdefault(project_id, {})

    def _next_code(self, project_id: str, kind: str) -> str:
        """项目编号按天独立自增；只在锁内调用，删除记录后也不复用。"""
        prefix = _CODE_PREFIXES[kind]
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
    def _find_by_key[T: BaseModel](bucket: dict[str, T], key: str, value: str) -> T | None:
        for record in bucket.values():
            if getattr(record, key, None) == value:
                return record
        return None

    # ---------- 只读关联 ----------
    def _require_wbs(self, project_id: str, task_id: str | None) -> None:
        if not task_id:
            return
        if self._wbs_lookup is None:
            raise BusinessRuleError("WBS 任务校验不可用，请稍后重试")
        try:
            task = self._wbs_lookup(project_id, task_id)
        except NotFoundError as exc:
            raise BusinessRuleError("关联的 WBS 任务不存在或不属于当前项目") from exc
        if task is None:
            raise BusinessRuleError("关联的 WBS 任务不存在或不属于当前项目")

    def _require_material(self, project_id: str, material_id: str | None) -> Any:
        if not material_id:
            return None
        if self._material_lookup is None:
            raise BusinessRuleError("物料档案校验不可用，请稍后重试")
        try:
            material = self._material_lookup(project_id, material_id)
        except NotFoundError as exc:
            raise BusinessRuleError("关联的物料档案不存在或不属于当前项目") from exc
        if material is None:
            raise BusinessRuleError("关联的物料档案不存在或不属于当前项目")
        return material

    def _require_site_log(self, project_id: str, log_id: str) -> Any:
        if self._site_log_lookup is None:
            raise BusinessRuleError("施工日志校验不可用，请稍后重试")
        try:
            log = self._site_log_lookup(project_id, log_id)
        except NotFoundError as exc:
            raise BusinessRuleError("关联的施工日志不存在或不属于当前项目") from exc
        if log is None:
            raise BusinessRuleError("关联的施工日志不存在或不属于当前项目")
        return log

    def _site_log_brief(self, project_id: str, log_id: str) -> SiteLogBrief | None:
        if not self._site_log_lookup:
            return None
        try:
            log = self._site_log_lookup(project_id, log_id)
        except (NotFoundError, Exception):
            return None
        if log is None:
            return None
        raw_date = getattr(log, "log_date", None)
        log_date = raw_date if isinstance(raw_date, date) else date.today()
        return SiteLogBrief(
            id=getattr(log, "id", ""),
            log_no=getattr(log, "log_no", "") or getattr(log, "code", ""),
            log_date=log_date,
            construction_location=getattr(log, "construction_location", ""),
            title=getattr(log, "title", "") or getattr(log, "overview", ""),
            overview=getattr(log, "overview", ""),
            status=getattr(log, "status", ""),
        )

    def _with_site_logs(self, model: BaseModel, project_id: str, log_ids: list[str]) -> BaseModel:
        """在返回前附带施工日志只读摘要；缺失/删除的日志被安全忽略，不破坏数据。"""
        briefs = [b for b in (self._site_log_brief(project_id, lid) for lid in log_ids) if b]
        return model.model_copy(update={"site_logs": briefs})

    @staticmethod
    def _items_from(inputs: list[StandardItemInput]) -> list[StandardItem]:
        seen: set[str] = set()
        items: list[StandardItem] = []
        for raw in inputs:
            name_key = raw.name.strip()
            if name_key in seen:
                raise BusinessRuleError(f"检查项目名称重复：{name_key}")
            seen.add(name_key)
            items.append(StandardItem(id=f"qi-{uuid4().hex[:12]}", **raw.model_dump()))
        return sorted(items, key=lambda item: (item.sort_order, item.name))

    @staticmethod
    def _snapshot_items(items: list[StandardItem]) -> list[LotCheckItem]:
        return [
            LotCheckItem(
                id=item.id,
                name=item.name,
                category=item.category,
                method=item.method,
                standard=item.standard,
                acceptance_requirement=item.acceptance_requirement,
                sort_order=item.sort_order,
            )
            for item in items
        ]

    def _standard_refs(
        self, project_id: str, ids: list[str]
    ) -> tuple[list[LotStandardRef], list[LotCheckItem]]:
        """解析检验批引用的标准：只允许启用状态的标准用于新检查，并保留版本快照。"""
        standards = self._std(project_id)
        refs: list[LotStandardRef] = []
        items: list[LotCheckItem] = []
        seen: set[str] = set()
        for standard_id in ids:
            if standard_id in seen:
                continue
            seen.add(standard_id)
            standard = standards.get(standard_id)
            if standard is None:
                raise BusinessRuleError("引用的质量标准不存在")
            if standard.status != "active":
                raise BusinessRuleError("质量标准已停用，不能用于新的检查")
            if not standard.items:
                raise BusinessRuleError(f"质量标准 {standard.code} 没有检查项目，不能用于检验批")
            refs.append(
                LotStandardRef(
                    standard_id=standard.id,
                    standard_code=standard.code,
                    standard_version=standard.version,
                    standard_name=standard.name,
                )
            )
            items.extend(self._snapshot_items(standard.items))
        return refs, items

    @staticmethod
    def _require_lot_mutable(lot: InspectionLot) -> None:
        if lot.status in _LOT_LOCKED_STATUSES:
            raise BusinessRuleError("检验批已进入待验收或验收阶段，不得直接修改原始记录")

    @staticmethod
    def _attachments(inputs: list[AttachmentInput]) -> list[Attachment]:
        return [
            Attachment(id=f"att-{uuid4().hex[:12]}", created_at=_now(), **raw.model_dump())
            for raw in inputs
        ]

    # ---------- 质量标准 ----------
    def list_standards(
        self,
        project_id: str,
        *,
        status: str | None = None,
        specialty: str | None = None,
        subdivision: str | None = None,
        subitem: str | None = None,
        search: str | None = None,
    ) -> list[Standard]:
        with self._lock:
            rows = list(self._std(project_id).values())
            if status:
                rows = [r for r in rows if r.status == status]
            if specialty:
                rows = [r for r in rows if r.specialty == specialty]
            if subdivision:
                rows = [r for r in rows if _contains(r.subdivision, subdivision)]
            if subitem:
                rows = [r for r in rows if _contains(r.subitem, subitem)]
            if search:
                rows = [
                    r
                    for r in rows
                    if _contains(r.name, search)
                    or _contains(r.code, search)
                    or _contains(r.basis, search)
                ]
            rows.sort(key=lambda r: r.created_at)
            return [self._copy(r) for r in reversed(rows)]

    def get_standard(self, project_id: str, standard_id: str) -> Standard:
        with self._lock:
            standard = self._std(project_id).get(standard_id)
            if standard is None:
                raise NotFoundError("质量标准不存在")
            return self._copy(standard)

    def create_standard(self, project_id: str, data: StandardInput) -> Standard:
        with self._lock:
            items = self._items_from(data.items)
            now = _now()
            code = self._next_code(project_id, "standard")
            standard = Standard(
                id=f"std-{uuid4().hex[:12]}",
                project_id=project_id,
                code=code,
                name=data.name.strip(),
                specialty=data.specialty,
                subdivision=data.subdivision.strip(),
                subitem=data.subitem.strip(),
                basis=data.basis.strip(),
                version=data.version.strip(),
                effective_date=data.effective_date,
                note=data.note,
                items=items,
                status="active",
                version_history=[
                    {
                        "version": data.version.strip(),
                        "at": now.isoformat(),
                        "action": "create",
                        "items": len(items),
                    }
                ],
                created_at=now,
                updated_at=now,
            )
            self._std(project_id)[standard.id] = standard
            return self._copy(standard)

    def update_standard(self, project_id: str, standard_id: str, patch: StandardPatch) -> Standard:
        with self._lock:
            standard = self._std(project_id).get(standard_id)
            if standard is None:
                raise NotFoundError("质量标准不存在")
            changes = patch.model_dump(exclude_unset=True, exclude={"items"})
            for value in changes.values():
                if value is None:
                    raise BusinessRuleError("质量标准字段不可置空")
            items = self._items_from(patch.items) if patch.items is not None else standard.items
            updated = standard.model_copy(update={**changes, "items": items, "updated_at": _now()})
            self._std(project_id)[standard_id] = updated
            return self._copy(updated)

    def disable_standard(self, project_id: str, standard_id: str, note: str = "") -> Standard:
        with self._lock:
            standard = self._std(project_id).get(standard_id)
            if standard is None:
                raise NotFoundError("质量标准不存在")
            if standard.status == "disabled":
                return self._copy(standard)
            updated = standard.model_copy(update={"status": "disabled", "updated_at": _now()})
            self._std(project_id)[standard_id] = updated
            return self._copy(updated)

    def new_standard_version(
        self, project_id: str, standard_id: str, data: StandardVersionInput
    ) -> Standard:
        with self._lock:
            standard = self._std(project_id).get(standard_id)
            if standard is None:
                raise NotFoundError("质量标准不存在")
            version = data.version.strip()
            if version == standard.version:
                raise BusinessRuleError("新版本号不能与当前版本相同")
            if any(h.get("version") == version for h in standard.version_history):
                raise BusinessRuleError("版本号已被历史版本占用")
            items = self._items_from(data.items) if data.items is not None else standard.items
            now = _now()
            history = _push(
                list(standard.version_history),
                {
                    "version": standard.version,
                    "at": now.isoformat(),
                    "action": "superseded",
                    "items": len(standard.items),
                },
                {
                    "version": version,
                    "at": now.isoformat(),
                    "action": "release",
                    "items": len(items),
                },
            )
            updated = standard.model_copy(
                update={
                    "version": version,
                    "basis": data.basis.strip() or standard.basis,
                    "note": data.note or standard.note,
                    "effective_date": data.effective_date or standard.effective_date,
                    "items": items,
                    "version_history": history,
                    "status": "active",
                    "updated_at": now,
                }
            )
            self._std(project_id)[standard_id] = updated
            return self._copy(updated)

    # ---------- 检验批 ----------
    def list_lots(
        self,
        project_id: str,
        *,
        status: str | None = None,
        specialty: str | None = None,
        wbs_task_id: str | None = None,
        location: str | None = None,
        search: str | None = None,
    ) -> list[InspectionLot]:
        with self._lock:
            rows = list(self._lot(project_id).values())
            if status:
                rows = [r for r in rows if r.status == status]
            if specialty:
                rows = [r for r in rows if r.specialty == specialty]
            if wbs_task_id:
                rows = [r for r in rows if r.wbs_task_id == wbs_task_id]
            if location:
                rows = [r for r in rows if _contains(r.location, location)]
            if search:
                rows = [
                    r
                    for r in rows
                    if _contains(r.name, search)
                    or _contains(r.code, search)
                    or _contains(r.team, search)
                    or _contains(r.subitem, search)
                ]
            rows.sort(key=lambda r: r.created_at)
            return [self._copy(r) for r in reversed(rows)]

    def get_lot(self, project_id: str, lot_id: str) -> InspectionLot:
        with self._lock:
            lot = self._lot(project_id).get(lot_id)
            if lot is None:
                raise NotFoundError("检验批不存在")
            return self._copy(lot)

    def create_lot(self, project_id: str, data: LotInput) -> InspectionLot:
        with self._lock:
            self._require_wbs(project_id, data.wbs_task_id)
            refs, items = self._standard_refs(project_id, data.standard_ids)
            now = _now()
            lot = InspectionLot(
                id=f"lot-{uuid4().hex[:12]}",
                project_id=project_id,
                code=self._next_code(project_id, "lot"),
                name=data.name.strip(),
                wbs_task_id=data.wbs_task_id,
                subdivision=data.subdivision.strip(),
                subitem=data.subitem.strip(),
                specialty=data.specialty,
                location=data.location.strip(),
                team=data.team.strip(),
                construction_unit=data.construction_unit.strip(),
                supervisor_unit=data.supervisor_unit.strip(),
                construction_date=data.construction_date,
                standards=refs,
                check_items=items,
                status="draft",
                status_events=[
                    LotStatusEvent(
                        action="create",
                        from_status=None,
                        to_status="draft",
                        operator="",
                        note="",
                        created_at=now,
                    )
                ],
                note=data.note,
                created_at=now,
                updated_at=now,
            )
            self._lot(project_id)[lot.id] = lot
            return self._copy(lot)

    def update_lot(self, project_id: str, lot_id: str, patch: LotPatch) -> InspectionLot:
        with self._lock:
            lot = self._lot(project_id).get(lot_id)
            if lot is None:
                raise NotFoundError("检验批不存在")
            self._require_lot_mutable(lot)
            if lot.status not in ("draft", "pending_inspection"):
                raise BusinessRuleError("只有草稿或待检查状态的检验批可以编辑")
            changes = patch.model_dump(exclude_unset=True, exclude={"standard_ids"})
            if "wbs_task_id" in patch.model_fields_set:
                self._require_wbs(project_id, patch.wbs_task_id)
            for value in changes.values():
                if value is None:
                    raise BusinessRuleError("检验批字段不可置空")
            standards = lot.standards
            items = lot.check_items
            if patch.standard_ids is not None:
                if any(c.lot_id == lot_id for c in self._chk(project_id).values()):
                    raise BusinessRuleError("检验批已有检查记录，不得更换引用的质量标准")
                standards, items = self._standard_refs(project_id, patch.standard_ids)
            updated = lot.model_copy(
                update={
                    **changes,
                    "standards": standards,
                    "check_items": items,
                    "updated_at": _now(),
                }
            )
            self._lot(project_id)[lot_id] = updated
            return self._copy(updated)

    def change_lot_status(
        self, project_id: str, lot_id: str, action: str, data: StatusActionInput
    ) -> InspectionLot:
        with self._lock:
            lot = self._lot(project_id).get(lot_id)
            if lot is None:
                raise NotFoundError("检验批不存在")
            target = {
                "submit": "pending_inspection",
                "start_inspection": "inspecting",
                "submit_for_acceptance": "pending_acceptance",
                "accept": "qualified",
                "reject": "unqualified",
            }.get(action)
            if target is None:
                raise BusinessRuleError("不支持的检验批操作")
            if target not in _LOT_TRANSITIONS[lot.status]:
                raise BusinessRuleError(f"检验批当前状态为 {lot.status}，不能执行 {action} 操作")
            checks = [c for c in self._chk(project_id).values() if c.lot_id == lot_id]
            if target == "pending_acceptance":
                if not lot.check_items:
                    raise BusinessRuleError("检验批没有检查项目，不能提交验收")
                if not checks:
                    raise BusinessRuleError("检验批尚未提交任何质量检查记录，不能提交验收")
                covered = {item.check_item_id for c in checks for item in c.items}
                missing = [i.name for i in lot.check_items if i.id not in covered]
                if missing:
                    raise BusinessRuleError("检验批存在未检查的检查项目：" + "、".join(missing))
            now = _now()
            events = _push(
                list(lot.status_events),
                LotStatusEvent(
                    action=action,
                    from_status=lot.status,
                    to_status=target,
                    operator=data.operator,
                    note=data.note,
                    created_at=now,
                ),
            )
            latest = lot.latest_check_id
            if checks:
                latest = sorted(checks, key=lambda c: c.created_at)[-1].id
            updated = lot.model_copy(
                update={
                    "status": target,
                    "status_events": events,
                    "latest_check_id": latest,
                    "updated_at": now,
                }
            )
            self._lot(project_id)[lot_id] = updated
            return self._copy(updated)

    def delete_lot(self, project_id: str, lot_id: str) -> None:
        with self._lock:
            lot = self._lot(project_id).get(lot_id)
            if lot is None:
                raise NotFoundError("检验批不存在")
            if lot.status != "draft":
                raise BusinessRuleError("只有草稿状态的检验批可以删除")
            if any(c.lot_id == lot_id for c in self._chk(project_id).values()):
                raise BusinessRuleError("检验批已有检查记录，不能删除")
            if any(i.lot_id == lot_id for i in self._iss(project_id).values()):
                raise BusinessRuleError("检验批已关联质量问题，不能删除")
            del self._lot(project_id)[lot_id]

    # ---------- 质量检查 ----------
    def list_checks(
        self,
        project_id: str,
        *,
        lot_id: str | None = None,
        type: str | None = None,
        result: str | None = None,
        search: str | None = None,
    ) -> list[CheckRecord]:
        with self._lock:
            rows = list(self._chk(project_id).values())
            if lot_id:
                rows = [r for r in rows if r.lot_id == lot_id]
            if type:
                rows = [r for r in rows if r.type == type]
            if result:
                rows = [r for r in rows if r.result == result]
            if search:
                rows = [
                    r
                    for r in rows
                    if _contains(r.code, search)
                    or _contains(r.inspector, search)
                    or _contains(r.lot_code, search)
                    or _contains(r.location, search)
                ]
            rows.sort(key=lambda r: r.created_at)
            return [self._copy(r) for r in reversed(rows)]

    def get_check(self, project_id: str, check_id: str) -> CheckRecord:
        with self._lock:
            record = self._chk(project_id).get(check_id)
            if record is None:
                raise NotFoundError("质量检查记录不存在")
            return self._copy(record)

    def create_check(self, project_id: str, data: CheckInput) -> CheckRecord:
        with self._lock:
            lot = self._lot(project_id).get(data.lot_id)
            if lot is None:
                raise BusinessRuleError("关联的检验批不存在")
            self._require_lot_mutable(lot)
            if lot.status not in ("draft", "pending_inspection", "inspecting"):
                raise BusinessRuleError("检验批当前状态不允许提交检查记录")
            if not lot.check_items:
                raise BusinessRuleError("检验批没有检查项目，不能发起质量检查")
            if data.idempotency_key:
                existing = self._find_by_key(
                    self._chk(project_id), "idempotency_key", data.idempotency_key
                )
                if existing is not None:
                    return self._copy(existing)
            by_id = {item.id: item for item in lot.check_items}
            seen: set[str] = set()
            records: list[CheckItemRecord] = []
            for raw in data.items:
                item = by_id.get(raw.check_item_id)
                if item is None:
                    raise BusinessRuleError("检查项目不属于当前检验批")
                if raw.check_item_id in seen:
                    raise BusinessRuleError(f"检查项目重复：{item.name}")
                seen.add(raw.check_item_id)
                records.append(
                    CheckItemRecord(
                        check_item_id=item.id,
                        name=item.name,
                        category=item.category,
                        method=item.method,
                        standard=item.standard,
                        acceptance_requirement=item.acceptance_requirement,
                        result=raw.result,
                        remark=raw.remark,
                    )
                )
            missing = [i.name for i in lot.check_items if i.id not in seen]
            if missing:
                raise BusinessRuleError("检查项目未逐项记录：" + "、".join(missing))
            unqualified = sum(1 for r in records if r.result == "unqualified")
            now = _now()
            record = CheckRecord(
                id=f"chk-{uuid4().hex[:12]}",
                project_id=project_id,
                code=self._next_code(project_id, "check"),
                lot_id=lot.id,
                lot_code=lot.code,
                type=data.type,
                inspector=data.inspector.strip(),
                checked_at=_aware(data.checked_at),
                location=data.location or lot.location,
                description=data.description,
                items=records,
                attachments=self._attachments(data.attachments),
                result="unqualified" if unqualified else "qualified",
                unqualified_count=unqualified,
                idempotency_key=data.idempotency_key,
                created_at=now,
            )
            self._chk(project_id)[record.id] = record
            self._lot(project_id)[lot.id] = lot.model_copy(
                update={"latest_check_id": record.id, "updated_at": now}
            )
            return self._copy(record)

    # ---------- 质量问题 ----------
    def list_issues(
        self,
        project_id: str,
        *,
        status: str | None = None,
        severity: str | None = None,
        type: str | None = None,
        lot_id: str | None = None,
        wbs_task_id: str | None = None,
        responsible_unit: str | None = None,
        search: str | None = None,
    ) -> list[QualityIssue]:
        with self._lock:
            rows = list(self._iss(project_id).values())
            if status:
                rows = [r for r in rows if r.status == status]
            if severity:
                rows = [r for r in rows if r.severity == severity]
            if type:
                rows = [r for r in rows if r.type == type]
            if lot_id:
                rows = [r for r in rows if r.lot_id == lot_id]
            if wbs_task_id:
                rows = [r for r in rows if r.wbs_task_id == wbs_task_id]
            if responsible_unit:
                rows = [r for r in rows if _contains(r.responsible_unit, responsible_unit)]
            if search:
                rows = [
                    r
                    for r in rows
                    if _contains(r.code, search)
                    or _contains(r.title, search)
                    or _contains(r.location, search)
                    or _contains(r.responsible_person, search)
                ]
            rows.sort(key=lambda r: r.created_at)
            return [
                QualityIssue.model_validate(
                    self._with_site_logs(r, project_id, r.site_log_ids).model_dump()
                )
                for r in reversed(rows)
            ]

    def get_issue(self, project_id: str, issue_id: str) -> QualityIssue:
        with self._lock:
            issue = self._iss(project_id).get(issue_id)
            if issue is None:
                raise NotFoundError("质量问题不存在")
            return QualityIssue.model_validate(
                self._with_site_logs(issue, project_id, issue.site_log_ids).model_dump()
            )

    def create_issue(self, project_id: str, data: IssueInput) -> QualityIssue:
        with self._lock:
            if data.idempotency_key:
                existing = self._find_by_key(
                    self._iss(project_id), "idempotency_key", data.idempotency_key
                )
                if existing is not None:
                    return QualityIssue.model_validate(
                        self._with_site_logs(
                            existing, project_id, existing.site_log_ids
                        ).model_dump()
                    )
            if data.lot_id and data.lot_id not in self._lot(project_id):
                raise BusinessRuleError("关联的检验批不存在")
            if data.check_id:
                check = self._chk(project_id).get(data.check_id)
                if check is None:
                    raise BusinessRuleError("关联的质量检查记录不存在")
                if data.lot_id and check.lot_id != data.lot_id:
                    raise BusinessRuleError("检查记录与检验批不匹配")
                data = data.model_copy(update={"lot_id": check.lot_id})
            self._require_wbs(project_id, data.wbs_task_id)
            now = _now()
            issue = QualityIssue(
                id=f"iss-{uuid4().hex[:12]}",
                project_id=project_id,
                code=self._next_code(project_id, "issue"),
                title=data.title.strip(),
                type=data.type,
                severity=data.severity,
                discovered_at=_aware(data.discovered_at),
                location=data.location.strip(),
                description=data.description,
                lot_id=data.lot_id,
                check_id=data.check_id,
                wbs_task_id=data.wbs_task_id,
                responsible_unit=data.responsible_unit.strip(),
                responsible_person=data.responsible_person.strip(),
                rectification_deadline=data.rectification_deadline,
                status="pending_rectification",
                status_events=[
                    IssueStatusEvent(
                        action="register",
                        from_status="pending_rectification",
                        to_status="pending_rectification",
                        operator="",
                        note="质量问题登记",
                        created_at=now,
                    )
                ],
                attachments=self._attachments(data.attachments),
                idempotency_key=data.idempotency_key,
                created_at=now,
                updated_at=now,
            )
            self._iss(project_id)[issue.id] = issue
            return QualityIssue.model_validate(
                self._with_site_logs(issue, project_id, issue.site_log_ids).model_dump()
            )

    def update_issue(self, project_id: str, issue_id: str, patch: IssuePatch) -> QualityIssue:
        with self._lock:
            issue = self._iss(project_id).get(issue_id)
            if issue is None:
                raise NotFoundError("质量问题不存在")
            if issue.status == "closed":
                raise BusinessRuleError("已关闭的质量问题不得修改")
            changes = patch.model_dump(exclude_unset=True)
            if "wbs_task_id" in patch.model_fields_set:
                self._require_wbs(project_id, patch.wbs_task_id)
            for value in changes.values():
                if value is None:
                    raise BusinessRuleError("质量问题字段不可置空")
            if (
                changes.get("severity") not in (None, issue.severity)
                and issue.status == "pending_review"
            ):
                raise BusinessRuleError("待复查的质量问题不得调整等级")
            updated = issue.model_copy(update={**changes, "updated_at": _now()})
            self._iss(project_id)[issue_id] = updated
            return QualityIssue.model_validate(
                self._with_site_logs(updated, project_id, updated.site_log_ids).model_dump()
            )

    def delete_issue(self, project_id: str, issue_id: str) -> None:
        with self._lock:
            issue = self._iss(project_id).get(issue_id)
            if issue is None:
                raise NotFoundError("质量问题不存在")
            if issue.status == "closed":
                raise ConflictError("已关闭的质量问题不得直接删除")
            if issue.active_rectification_id:
                raise ConflictError("质量问题存在进行中的整改任务，不能删除")
            del self._iss(project_id)[issue_id]

    def escalate_issue(
        self, project_id: str, issue_id: str, data: StatusActionInput
    ) -> QualityIssue:
        with self._lock:
            issue = self._iss(project_id).get(issue_id)
            if issue is None:
                raise NotFoundError("质量问题不存在")
            if issue.status in ("closed", "escalated"):
                raise BusinessRuleError("当前质量问题状态不允许升级")
            now = _now()
            events = _push(
                list(issue.status_events),
                IssueStatusEvent(
                    action="escalate",
                    from_status=issue.status,
                    to_status="escalated",
                    operator=data.operator,
                    note=data.note,
                    created_at=now,
                ),
            )
            updated = issue.model_copy(
                update={"status": "escalated", "status_events": events, "updated_at": now}
            )
            self._iss(project_id)[issue_id] = updated
            return QualityIssue.model_validate(
                self._with_site_logs(updated, project_id, updated.site_log_ids).model_dump()
            )

    def issue_timeline(self, project_id: str, issue_id: str) -> list[dict[str, Any]]:
        with self._lock:
            issue = self._iss(project_id).get(issue_id)
            if issue is None:
                raise NotFoundError("质量问题不存在")
            events: list[dict[str, Any]] = [
                {
                    "category": "issue",
                    "action": ev.action,
                    "from_status": ev.from_status,
                    "to_status": ev.to_status,
                    "operator": ev.operator,
                    "note": ev.note,
                    "created_at": ev.created_at,
                }
                for ev in issue.status_events
            ]
            for rec in self._rec(project_id).values():
                if rec.issue_id != issue_id:
                    continue
                for ev in rec.events:
                    events.append(
                        {
                            "category": "rectification",
                            "action": ev.action,
                            "from_status": ev.from_status,
                            "to_status": ev.to_status,
                            "operator": ev.operator,
                            "note": ev.note,
                            "created_at": ev.created_at,
                            "rectification_id": rec.id,
                            "rectification_code": rec.code,
                        }
                    )
            for rev in self._rev(project_id).values():
                if rev.issue_id != issue_id:
                    continue
                events.append(
                    {
                        "category": "review",
                        "action": "review",
                        "from_status": None,
                        "to_status": rev.result,
                        "operator": rev.reviewer,
                        "note": rev.opinion,
                        "created_at": rev.created_at,
                        "review_id": rev.id,
                        "review_code": rev.code,
                    }
                )
            events.sort(key=lambda e: e["created_at"])
            return events

    # ---------- 整改 ----------
    def _sync_overdue(self, project_id: str, as_of: datetime | None = None) -> None:
        """逾期自动标记：超过整改期限仍未提交完成申请的任务标记为 overdue。"""
        moment = _aware(as_of) if as_of else _now()
        issues = self._iss(project_id)
        for rec_id, rec in list(self._rec(project_id).items()):
            if rec.status not in ("pending", "processing", "returned"):
                continue
            if moment <= _end_of(rec.deadline):
                continue
            events = _push(
                list(rec.events),
                RectificationEvent(
                    action="mark_overdue",
                    from_status=rec.status,
                    to_status="overdue",
                    operator="system",
                    note="超过整改期限未提交整改完成申请",
                    created_at=moment,
                ),
            )
            self._rec(project_id)[rec_id] = rec.model_copy(
                update={"status": "overdue", "events": events, "updated_at": moment}
            )
            issue = issues.get(rec.issue_id)
            if issue is not None and issue.status != "escalated":
                issue_events = _push(
                    list(issue.status_events),
                    IssueStatusEvent(
                        action="mark_overdue",
                        from_status=issue.status,
                        to_status="escalated",
                        operator="system",
                        note="整改逾期未完成，质量问题自动升级",
                        created_at=moment,
                    ),
                )
                issues[rec.issue_id] = issue.model_copy(
                    update={
                        "status": "escalated",
                        "status_events": issue_events,
                        "updated_at": moment,
                    }
                )

    def list_rectifications(
        self,
        project_id: str,
        *,
        status: str | None = None,
        issue_id: str | None = None,
        overdue: bool | None = None,
        responsible_unit: str | None = None,
        search: str | None = None,
    ) -> list[Rectification]:
        with self._lock:
            self._sync_overdue(project_id)
            rows = list(self._rec(project_id).values())
            if status:
                rows = [r for r in rows if r.status == status]
            if issue_id:
                rows = [r for r in rows if r.issue_id == issue_id]
            if overdue is True:
                rows = [r for r in rows if r.status == "overdue"]
            elif overdue is False:
                rows = [r for r in rows if r.status != "overdue"]
            if responsible_unit:
                rows = [r for r in rows if _contains(r.responsible_unit, responsible_unit)]
            if search:
                rows = [
                    r
                    for r in rows
                    if _contains(r.code, search)
                    or _contains(r.issue_code, search)
                    or _contains(r.requirement, search)
                ]
            rows.sort(key=lambda r: r.created_at)
            return [
                Rectification.model_validate(
                    self._with_site_logs(r, project_id, r.site_log_ids).model_dump()
                )
                for r in reversed(rows)
            ]

    def get_rectification(self, project_id: str, rectification_id: str) -> Rectification:
        with self._lock:
            self._sync_overdue(project_id)
            rec = self._rec(project_id).get(rectification_id)
            if rec is None:
                raise NotFoundError("整改任务不存在")
            return Rectification.model_validate(
                self._with_site_logs(rec, project_id, rec.site_log_ids).model_dump()
            )

    def create_rectification(
        self, project_id: str, issue_id: str, data: RectificationInput
    ) -> Rectification:
        with self._lock:
            issue = self._iss(project_id).get(issue_id)
            if issue is None:
                raise NotFoundError("质量问题不存在")
            if data.idempotency_key:
                existing = self._find_by_key(
                    self._rec(project_id), "idempotency_key", data.idempotency_key
                )
                if existing is not None:
                    return Rectification.model_validate(
                        self._with_site_logs(
                            existing, project_id, existing.site_log_ids
                        ).model_dump()
                    )
            active = next(
                (
                    r
                    for r in self._rec(project_id).values()
                    if r.issue_id == issue_id and r.status in _ACTIVE_RECTIFICATION_STATUSES
                ),
                None,
            )
            if active is not None:
                raise ConflictError("该质量问题已有进行中的整改任务，不能重复生成")
            if issue.status in ("closed", "pending_review"):
                raise BusinessRuleError("当前质量问题状态不允许生成整改通知")
            now = _now()
            rec = Rectification(
                id=f"rec-{uuid4().hex[:12]}",
                project_id=project_id,
                code=self._next_code(project_id, "rectification"),
                issue_id=issue.id,
                issue_code=issue.code,
                responsible_unit=data.responsible_unit.strip(),
                responsible_person=data.responsible_person.strip(),
                deadline=data.deadline,
                requirement=data.requirement.strip(),
                measures=data.measures,
                status="pending",
                events=[
                    RectificationEvent(
                        action="notify",
                        from_status=None,
                        to_status="pending",
                        operator=data.operator,
                        note=data.requirement,
                        created_at=now,
                    )
                ],
                idempotency_key=data.idempotency_key,
                created_at=now,
                updated_at=now,
            )
            self._rec(project_id)[rec.id] = rec
            events = _push(
                list(issue.status_events),
                IssueStatusEvent(
                    action="notify_rectification",
                    from_status=issue.status,
                    to_status="rectifying",
                    operator=data.operator,
                    note=f"生成整改通知 {rec.code}",
                    created_at=now,
                ),
            )
            self._iss(project_id)[issue.id] = issue.model_copy(
                update={
                    "status": "rectifying",
                    "active_rectification_id": rec.id,
                    "responsible_unit": rec.responsible_unit,
                    "responsible_person": rec.responsible_person,
                    "rectification_deadline": rec.deadline,
                    "status_events": events,
                    "updated_at": now,
                }
            )
            return Rectification.model_validate(
                self._with_site_logs(rec, project_id, rec.site_log_ids).model_dump()
            )

    def submit_rectification(
        self, project_id: str, rectification_id: str, data: RectificationSubmitInput
    ) -> Rectification:
        with self._lock:
            self._sync_overdue(project_id)
            rec = self._rec(project_id).get(rectification_id)
            if rec is None:
                raise NotFoundError("整改任务不存在")
            if rec.status not in ("pending", "processing", "returned", "overdue", "failed"):
                raise BusinessRuleError("当前整改任务状态不允许提交整改完成申请")
            completed_at = _aware(data.completed_at)
            if completed_at < rec.created_at:
                raise BusinessRuleError("整改完成时间不能早于整改通知生成时间")
            now = _now()
            events = _push(
                list(rec.events),
                RectificationEvent(
                    action="submit",
                    from_status=rec.status,
                    to_status="submitted",
                    operator=data.operator,
                    note=data.description,
                    created_at=now,
                ),
            )
            updated = rec.model_copy(
                update={
                    "status": "submitted",
                    "completed_at": completed_at,
                    "completion_description": data.description,
                    "completion_result": data.result,
                    "attachments": rec.attachments + self._attachments(data.attachments),
                    "events": events,
                    "updated_at": now,
                }
            )
            self._rec(project_id)[rectification_id] = updated
            issue = self._iss(project_id)[rec.issue_id]
            issue_events = _push(
                list(issue.status_events),
                IssueStatusEvent(
                    action="submit_rectification",
                    from_status=issue.status,
                    to_status="pending_review",
                    operator=data.operator,
                    note="整改完成申请已提交，等待复查",
                    created_at=now,
                ),
            )
            self._iss(project_id)[rec.issue_id] = issue.model_copy(
                update={
                    "status": "pending_review",
                    "status_events": issue_events,
                    "updated_at": now,
                }
            )
            return Rectification.model_validate(
                self._with_site_logs(updated, project_id, updated.site_log_ids).model_dump()
            )

    def return_rectification(
        self, project_id: str, rectification_id: str, data: RectificationReturnInput
    ) -> Rectification:
        with self._lock:
            self._sync_overdue(project_id)
            rec = self._rec(project_id).get(rectification_id)
            if rec is None:
                raise NotFoundError("整改任务不存在")
            if rec.status != "submitted":
                raise BusinessRuleError("只有已提交整改完成申请的任务可以退回")
            now = _now()
            events = _push(
                list(rec.events),
                RectificationEvent(
                    action="return",
                    from_status=rec.status,
                    to_status="returned",
                    operator=data.operator,
                    note=data.reason,
                    created_at=now,
                ),
            )
            updated = rec.model_copy(
                update={
                    "status": "returned",
                    "returned_count": rec.returned_count + 1,
                    "return_reason": data.reason,
                    "events": events,
                    "updated_at": now,
                }
            )
            self._rec(project_id)[rectification_id] = updated
            issue = self._iss(project_id)[rec.issue_id]
            issue_events = _push(
                list(issue.status_events),
                IssueStatusEvent(
                    action="return_rectification",
                    from_status=issue.status,
                    to_status="rectifying",
                    operator=data.operator,
                    note=f"整改退回：{data.reason}",
                    created_at=now,
                ),
            )
            self._iss(project_id)[rec.issue_id] = issue.model_copy(
                update={
                    "status": "rectifying",
                    "status_events": issue_events,
                    "updated_at": now,
                }
            )
            return Rectification.model_validate(
                self._with_site_logs(updated, project_id, updated.site_log_ids).model_dump()
            )

    def mark_overdue(
        self, project_id: str, *, as_of: datetime | None = None
    ) -> list[Rectification]:
        with self._lock:
            self._sync_overdue(project_id, as_of)
            return [self._copy(r) for r in self._rec(project_id).values() if r.status == "overdue"]

    # ---------- 复查 ----------
    def list_reviews(
        self, project_id: str, *, issue_id: str | None = None, result: str | None = None
    ) -> list[Review]:
        with self._lock:
            rows = list(self._rev(project_id).values())
            if issue_id:
                rows = [r for r in rows if r.issue_id == issue_id]
            if result:
                rows = [r for r in rows if r.result == result]
            rows.sort(key=lambda r: r.created_at)
            return [self._copy(r) for r in reversed(rows)]

    def create_review(self, project_id: str, issue_id: str, data: ReviewInput) -> Review:
        with self._lock:
            self._sync_overdue(project_id)
            issue = self._iss(project_id).get(issue_id)
            if issue is None:
                raise NotFoundError("质量问题不存在")
            if issue.status != "pending_review":
                raise BusinessRuleError("质量问题尚未提交整改复查，不能直接复查或关闭")
            active_id = issue.active_rectification_id
            if not active_id:
                raise BusinessRuleError("质量问题没有对应的整改任务，不允许复查")
            rec = self._rec(project_id).get(active_id)
            if rec is None:
                raise NotFoundError("整改任务不存在")
            if rec.status != "submitted":
                raise BusinessRuleError("整改任务未提交完成申请，不允许复查")
            now = _now()
            review = Review(
                id=f"rev-{uuid4().hex[:12]}",
                project_id=project_id,
                code=self._next_code(project_id, "review"),
                issue_id=issue.id,
                issue_code=issue.code,
                rectification_id=rec.id,
                reviewer=data.reviewer.strip(),
                reviewed_at=data.reviewed_at,
                result=data.result,
                opinion=data.opinion.strip(),
                attachments=self._attachments(data.attachments),
                created_at=now,
            )
            self._rev(project_id)[review.id] = review
            if data.result == "passed":
                self._rec(project_id)[rec.id] = rec.model_copy(
                    update={
                        "status": "passed",
                        "events": _push(
                            list(rec.events),
                            RectificationEvent(
                                action="review_passed",
                                from_status=rec.status,
                                to_status="passed",
                                operator=review.reviewer,
                                note=review.opinion,
                                created_at=now,
                            ),
                        ),
                        "updated_at": now,
                    }
                )
                issue_events = _push(
                    list(issue.status_events),
                    IssueStatusEvent(
                        action="review_passed",
                        from_status=issue.status,
                        to_status="closed",
                        operator=review.reviewer,
                        note=review.opinion,
                        created_at=now,
                    ),
                )
                self._iss(project_id)[issue.id] = issue.model_copy(
                    update={
                        "status": "closed",
                        "closed_at": now,
                        "status_events": issue_events,
                        "updated_at": now,
                    }
                )
            else:
                self._rec(project_id)[rec.id] = rec.model_copy(
                    update={
                        "status": "failed",
                        "events": _push(
                            list(rec.events),
                            RectificationEvent(
                                action="review_failed",
                                from_status=rec.status,
                                to_status="failed",
                                operator=review.reviewer,
                                note=review.opinion,
                                created_at=now,
                            ),
                        ),
                        "updated_at": now,
                    }
                )
                issue_events = _push(
                    list(issue.status_events),
                    IssueStatusEvent(
                        action="review_failed",
                        from_status=issue.status,
                        to_status="rectifying",
                        operator=review.reviewer,
                        note=f"复查不通过，退回整改：{review.opinion}",
                        created_at=now,
                    ),
                )
                self._iss(project_id)[issue.id] = issue.model_copy(
                    update={
                        "status": "rectifying",
                        "active_rectification_id": None,
                        "status_events": issue_events,
                        "updated_at": now,
                    }
                )
            return self._copy(review)

    # ---------- 质量问题/整改关联施工日志（只读边界） ----------
    def link_site_logs(self, project_id: str, issue_id: str, log_ids: list[str]) -> QualityIssue:
        with self._lock:
            issue = self._iss(project_id).get(issue_id)
            if issue is None:
                raise NotFoundError("质量问题不存在")
            if issue.status == "closed":
                raise BusinessRuleError("已关闭质量问题不得再关联施工日志")
            # 校验全部日志（存在 + 同项目），失败不写入
            for log_id in log_ids:
                self._require_site_log(project_id, log_id)
            # 去重：已关联的忽略，本批内重复也去重；重复关联同一日志拒绝
            existing = set(issue.site_log_ids)
            new_ids: list[str] = []
            for log_id in log_ids:
                if log_id in existing:
                    raise BusinessRuleError("该施工日志已关联，请勿重复关联")
                if log_id in new_ids:
                    raise BusinessRuleError("同一施工日志不得重复关联")
                new_ids.append(log_id)
            issue.site_log_ids = sorted(set(issue.site_log_ids) | set(new_ids))
            issue.updated_at = _now()
            return QualityIssue.model_validate(
                self._with_site_logs(issue, project_id, issue.site_log_ids).model_dump()
            )

    def unlink_site_log(self, project_id: str, issue_id: str, log_id: str) -> QualityIssue:
        with self._lock:
            issue = self._iss(project_id).get(issue_id)
            if issue is None:
                raise NotFoundError("质量问题不存在")
            if issue.status == "closed":
                raise BusinessRuleError("已关闭质量问题不得再解除施工日志关联")
            issue.site_log_ids = [lid for lid in issue.site_log_ids if lid != log_id]
            issue.updated_at = _now()
            return QualityIssue.model_validate(
                self._with_site_logs(issue, project_id, issue.site_log_ids).model_dump()
            )

    def link_rectification_site_logs(
        self, project_id: str, rectification_id: str, log_ids: list[str]
    ) -> Rectification:
        with self._lock:
            rec = self._rec(project_id).get(rectification_id)
            if rec is None:
                raise NotFoundError("整改记录不存在")
            if rec.status in ("closed", "returned"):
                raise BusinessRuleError("该整改记录不得再关联施工日志")
            for log_id in log_ids:
                self._require_site_log(project_id, log_id)
            existing = set(rec.site_log_ids)
            new_ids: list[str] = []
            for log_id in log_ids:
                if log_id in existing:
                    raise BusinessRuleError("该施工日志已关联，请勿重复关联")
                if log_id in new_ids:
                    raise BusinessRuleError("同一施工日志不得重复关联")
                new_ids.append(log_id)
            rec.site_log_ids = sorted(set(rec.site_log_ids) | set(new_ids))
            return Rectification.model_validate(
                self._with_site_logs(rec, project_id, rec.site_log_ids).model_dump()
            )

    def unlink_rectification_site_log(
        self, project_id: str, rectification_id: str, log_id: str
    ) -> Rectification:
        with self._lock:
            rec = self._rec(project_id).get(rectification_id)
            if rec is None:
                raise NotFoundError("整改记录不存在")
            if rec.status in ("closed", "returned"):
                raise BusinessRuleError("该整改记录不得再解除施工日志关联")
            rec.site_log_ids = [lid for lid in rec.site_log_ids if lid != log_id]
            return Rectification.model_validate(
                self._with_site_logs(rec, project_id, rec.site_log_ids).model_dump()
            )

    # ---------- 材料质量检查 ----------
    def list_material_checks(
        self,
        project_id: str,
        *,
        status: str | None = None,
        material_id: str | None = None,
        search: str | None = None,
    ) -> list[MaterialQualityCheck]:
        with self._lock:
            rows = list(self._mchk(project_id).values())
            if status:
                rows = [r for r in rows if r.status == status]
            if material_id:
                rows = [r for r in rows if r.material_id == material_id]
            if search:
                rows = [
                    r
                    for r in rows
                    if _contains(r.code, search)
                    or _contains(r.material_name, search)
                    or _contains(r.batch_no, search)
                    or _contains(r.supplier, search)
                ]
            rows.sort(key=lambda r: r.created_at)
            return [self._copy(r) for r in reversed(rows)]

    def get_material_check(self, project_id: str, check_id: str) -> MaterialQualityCheck:
        with self._lock:
            row = self._mchk(project_id).get(check_id)
            if row is None:
                raise NotFoundError("材料质量检查记录不存在")
            return self._copy(row)

    def create_material_check(
        self, project_id: str, data: MaterialCheckInput
    ) -> MaterialQualityCheck:
        with self._lock:
            material = self._require_material(project_id, data.material_id)
            name = data.material_name.strip()
            if not name and material is None:
                raise BusinessRuleError("材料名称或关联物料档案至少填写一项")
            specification = data.specification
            if material is not None:
                if not name:
                    name = str(getattr(material, "name", ""))
                if not specification:
                    specification = str(getattr(material, "specification", "") or "")
            now = _now()
            row = MaterialQualityCheck(
                id=f"mchk-{uuid4().hex[:12]}",
                project_id=project_id,
                code=self._next_code(project_id, "material_check"),
                material_id=data.material_id,
                material_name=name,
                specification=specification,
                batch_no=data.batch_no.strip(),
                supplier=data.supplier.strip(),
                supplier_source=data.supplier_source,
                quantity=data.quantity,
                unit=data.unit,
                arrived_at=data.arrived_at,
                certificate_no=data.certificate_no,
                test_report_no=data.test_report_no,
                note=data.note,
                status="pending",
                created_at=now,
                updated_at=now,
            )
            self._mchk(project_id)[row.id] = row
            return self._copy(row)

    def update_material_check(
        self, project_id: str, check_id: str, patch: MaterialCheckPatch
    ) -> MaterialQualityCheck:
        with self._lock:
            row = self._mchk(project_id).get(check_id)
            if row is None:
                raise NotFoundError("材料质量检查记录不存在")
            if row.status == "qualified":
                raise BusinessRuleError("已验收合格的材料检查记录不得修改")
            changes = patch.model_dump(exclude_unset=True)
            for value in changes.values():
                if value is None:
                    raise BusinessRuleError("材料检查字段不可置空")
            updated = row.model_copy(update={**changes, "updated_at": _now()})
            self._mchk(project_id)[check_id] = updated
            return self._copy(updated)

    def record_material_result(
        self, project_id: str, check_id: str, data: MaterialCheckResultInput
    ) -> MaterialQualityCheck:
        with self._lock:
            row = self._mchk(project_id).get(check_id)
            if row is None:
                raise NotFoundError("材料质量检查记录不存在")
            if row.status != "pending":
                raise BusinessRuleError("材料检查已出具结果，不得重复覆盖")
            if data.result == "qualified" and not (
                row.certificate_no.strip() or row.test_report_no.strip()
            ):
                raise BusinessRuleError("材料验收合格必须提供合格证或检测报告编号")
            now = _now()
            events = _push(
                list(row.events),
                MaterialCheckEvent(
                    action="record_result",
                    from_status=row.status,
                    to_status=data.result,
                    operator=data.inspector,
                    note=data.opinion,
                    created_at=now,
                ),
            )
            updated = row.model_copy(
                update={
                    "status": data.result,
                    "inspector": data.inspector.strip(),
                    "inspected_at": _aware(data.inspected_at),
                    "opinion": data.opinion,
                    "attachments": row.attachments + self._attachments(data.attachments),
                    "events": events,
                    "updated_at": now,
                }
            )
            self._mchk(project_id)[check_id] = updated
            return self._copy(updated)

    def convert_material_check(
        self, project_id: str, check_id: str, data: MaterialCheckConvertInput
    ) -> QualityIssue:
        with self._lock:
            row = self._mchk(project_id).get(check_id)
            if row is None:
                raise NotFoundError("材料质量检查记录不存在")
            if row.status != "unqualified":
                raise BusinessRuleError("只有检验不合格的材料才能转为质量问题")
            if row.issue_id:
                existing = self._iss(project_id).get(row.issue_id)
                if existing is not None:
                    return self._copy(existing)
            now = _now()
            issue = QualityIssue(
                id=f"iss-{uuid4().hex[:12]}",
                project_id=project_id,
                code=self._next_code(project_id, "issue"),
                title=data.title.strip()
                or f"材料进场检验不合格：{row.material_name}（批次 {row.batch_no}）",
                type="material",
                severity=data.severity,
                discovered_at=row.inspected_at or now,
                location=row.supplier_source or "材料进场",
                description=row.opinion or f"批次 {row.batch_no} 进场检验不合格",
                material_check_id=row.id,
                responsible_unit=data.responsible_unit.strip(),
                responsible_person=data.responsible_person.strip(),
                rectification_deadline=data.rectification_deadline,
                status="pending_rectification",
                status_events=[
                    IssueStatusEvent(
                        action="register",
                        from_status="pending_rectification",
                        to_status="pending_rectification",
                        operator=row.inspector,
                        note=f"由材料质量检查 {row.code} 转入",
                        created_at=now,
                    )
                ],
                created_at=now,
                updated_at=now,
            )
            self._iss(project_id)[issue.id] = issue
            self._mchk(project_id)[check_id] = row.model_copy(
                update={"issue_id": issue.id, "updated_at": now}
            )
            return QualityIssue.model_validate(
                self._with_site_logs(issue, project_id, issue.site_log_ids).model_dump()
            )

    # ---------- 工程质量验收 ----------
    def list_acceptances(
        self,
        project_id: str,
        *,
        level: str | None = None,
        result: str | None = None,
        search: str | None = None,
    ) -> list[Acceptance]:
        with self._lock:
            rows = list(self._acc(project_id).values())
            if level:
                rows = [r for r in rows if r.level == level]
            if result:
                rows = [r for r in rows if r.result == result]
            if search:
                rows = [r for r in rows if _contains(r.code, search) or _contains(r.name, search)]
            rows.sort(key=lambda r: r.created_at)
            return [self._copy(r) for r in reversed(rows)]

    def get_acceptance(self, project_id: str, acceptance_id: str) -> Acceptance:
        with self._lock:
            row = self._acc(project_id).get(acceptance_id)
            if row is None:
                raise NotFoundError("质量验收记录不存在")
            return self._copy(row)

    def create_acceptance(self, project_id: str, data: AcceptanceInput) -> Acceptance:
        with self._lock:
            if data.idempotency_key:
                existing = self._find_by_key(
                    self._acc(project_id), "idempotency_key", data.idempotency_key
                )
                if existing is not None:
                    return self._copy(existing)
            if not data.lot_ids:
                raise BusinessRuleError("质量验收必须关联至少一个检验批")
            lots = self._lot(project_id)
            lot_codes: list[str] = []
            related_issues: list[str] = []
            for lot_id in data.lot_ids:
                lot = lots.get(lot_id)
                if lot is None:
                    raise BusinessRuleError("验收关联的检验批不存在")
                lot_codes.append(lot.code)
            if data.result == "qualified":
                blockers = [lots[i].code for i in data.lot_ids if lots[i].status != "qualified"]
                if blockers:
                    raise BusinessRuleError(
                        "以下检验批尚未验收合格，不得验收通过：" + "、".join(blockers)
                    )
            related_issues.extend(
                i.id for i in self._iss(project_id).values() if i.lot_id in data.lot_ids
            )
            now = _now()
            row = Acceptance(
                id=f"acc-{uuid4().hex[:12]}",
                project_id=project_id,
                code=self._next_code(project_id, "acceptance"),
                level=data.level,
                name=data.name.strip(),
                specialty=data.specialty,
                subdivision=data.subdivision,
                subitem=data.subitem,
                lot_ids=list(data.lot_ids),
                lot_codes=lot_codes,
                inspector=data.inspector.strip(),
                accepted_at=data.accepted_at,
                result=data.result,
                opinion=data.opinion.strip(),
                remaining_issues=data.remaining_issues,
                related_issue_ids=related_issues,
                attachments=self._attachments(data.attachments),
                idempotency_key=data.idempotency_key,
                created_at=now,
            )
            self._acc(project_id)[row.id] = row
            return self._copy(row)

    # ---------- 档案与统计 ----------
    def archive(
        self,
        project_id: str,
        *,
        entity: str | None = None,
        start: date | None = None,
        end: date | None = None,
        search: str | None = None,
    ) -> list[ArchiveEntry]:
        with self._lock:
            entries: list[ArchiveEntry] = [
                ArchiveEntry(
                    entity="standard",
                    entity_id=s.id,
                    code=s.code,
                    title=s.name,
                    status=f"{s.version}/{s.status}",
                    happened_at=s.created_at,
                    detail=s.basis,
                )
                for s in self._std(project_id).values()
            ]
            entries += [
                ArchiveEntry(
                    entity="lot",
                    entity_id=lot.id,
                    code=lot.code,
                    title=lot.name,
                    status=lot.status,
                    happened_at=lot.created_at,
                    detail=lot.location,
                )
                for lot in self._lot(project_id).values()
            ]
            entries += [
                ArchiveEntry(
                    entity="check",
                    entity_id=c.id,
                    code=c.code,
                    title=c.lot_code,
                    status=c.result,
                    happened_at=c.created_at,
                    detail=f"{c.inspector} · {len(c.items)} 项",
                )
                for c in self._chk(project_id).values()
            ]
            entries += [
                ArchiveEntry(
                    entity="issue",
                    entity_id=i.id,
                    code=i.code,
                    title=i.title,
                    status=i.status,
                    happened_at=i.created_at,
                    detail=i.responsible_unit,
                )
                for i in self._iss(project_id).values()
            ]
            entries += [
                ArchiveEntry(
                    entity="rectification",
                    entity_id=r.id,
                    code=r.code,
                    title=r.issue_code,
                    status=r.status,
                    happened_at=r.created_at,
                    detail=r.requirement,
                )
                for r in self._rec(project_id).values()
            ]
            entries += [
                ArchiveEntry(
                    entity="review",
                    entity_id=rv.id,
                    code=rv.code,
                    title=rv.issue_code,
                    status=rv.result,
                    happened_at=rv.created_at,
                    detail=rv.opinion,
                )
                for rv in self._rev(project_id).values()
            ]
            entries += [
                ArchiveEntry(
                    entity="material_check",
                    entity_id=m.id,
                    code=m.code,
                    title=f"{m.material_name} 批次 {m.batch_no}",
                    status=m.status,
                    happened_at=m.created_at,
                    detail=m.supplier,
                )
                for m in self._mchk(project_id).values()
            ]
            entries += [
                ArchiveEntry(
                    entity="acceptance",
                    entity_id=a.id,
                    code=a.code,
                    title=a.name,
                    status=a.result,
                    happened_at=a.created_at,
                    detail="、".join(a.lot_codes),
                )
                for a in self._acc(project_id).values()
            ]
            if entity:
                entries = [e for e in entries if e.entity == entity]
            if start:
                entries = [e for e in entries if e.happened_at.date() >= start]
            if end:
                entries = [e for e in entries if e.happened_at.date() <= end]
            if search:
                entries = [
                    e
                    for e in entries
                    if _contains(e.code, search)
                    or _contains(e.title, search)
                    or _contains(e.detail, search)
                ]
            entries.sort(key=lambda e: e.happened_at)
            return [self._copy(e) for e in reversed(entries)]

    def overview(self, project_id: str) -> QualityOverview:
        with self._lock:
            self._sync_overdue(project_id)
            lots = list(self._lot(project_id).values())
            checks = list(self._chk(project_id).values())
            issues = list(self._iss(project_id).values())
            recs = list(self._rec(project_id).values())
            reviews = list(self._rev(project_id).values())
            materials = list(self._mchk(project_id).values())
            acceptances = list(self._acc(project_id).values())
            lot_qualified = sum(1 for lot in lots if lot.status == "qualified")
            lot_unqualified = sum(1 for lot in lots if lot.status == "unqualified")
            passed_recs = sum(1 for r in recs if r.status == "passed")
            passed_reviews = sum(1 for r in reviews if r.result == "passed")
            return QualityOverview(
                lot_total=len(lots),
                lot_qualified=lot_qualified,
                lot_unqualified=lot_unqualified,
                lot_pending=len(lots) - lot_qualified - lot_unqualified,
                check_count=len(checks),
                issue_total=len(issues),
                pending_rectification=sum(1 for i in issues if i.status == "pending_rectification"),
                rectifying=sum(1 for i in issues if i.status == "rectifying"),
                pending_review=sum(1 for i in issues if i.status == "pending_review"),
                closed_issues=sum(1 for i in issues if i.status == "closed"),
                escalated_issues=sum(1 for i in issues if i.status == "escalated"),
                overdue_rectifications=sum(1 for r in recs if r.status == "overdue"),
                rectification_total=len(recs),
                rectification_passed=passed_recs,
                rectification_rate=_rate(passed_recs, len(recs)),
                review_total=len(reviews),
                review_passed=passed_reviews,
                review_pass_rate=_rate(passed_reviews, len(reviews)),
                material_check_total=len(materials),
                material_unqualified=sum(1 for m in materials if m.status == "unqualified"),
                acceptance_total=len(acceptances),
                acceptance_qualified=sum(1 for a in acceptances if a.result == "qualified"),
                open_issues=sum(1 for i in issues if i.status in _OPEN_ISSUE_STATUSES),
                quality_rate=_rate(lot_qualified, len(lots)),
                as_of=_today(),
            )

    def statistics(self, project_id: str, *, month: str | None = None) -> QualityStatistics:
        with self._lock:
            self._sync_overdue(project_id)
            if month is not None and not _MONTH_PATTERN.match(month):
                raise BusinessRuleError("月份格式应为 YYYY-MM")
            lots = list(self._lot(project_id).values())
            issues = list(self._iss(project_id).values())
            recs = list(self._rec(project_id).values())
            lot_by_id = {lot.id: lot for lot in lots}

            by_specialty: list[SpecialtyStat] = []
            for key, label in SPECIALTY_LABELS.items():
                key_lots = [lot for lot in lots if lot.specialty == key]
                key_issues = [
                    i
                    for i in issues
                    if i.lot_id and i.lot_id in lot_by_id and lot_by_id[i.lot_id].specialty == key
                ]
                if not key_lots and not key_issues:
                    continue
                by_specialty.append(
                    SpecialtyStat(
                        key=key,
                        label=label,
                        lots=len(key_lots),
                        qualified_lots=sum(1 for lot in key_lots if lot.status == "qualified"),
                        unqualified_lots=sum(1 for lot in key_lots if lot.status == "unqualified"),
                        issues=len(key_issues),
                        closed_issues=sum(1 for i in key_issues if i.status == "closed"),
                    )
                )

            locations: dict[str, LocationStat] = {}
            for lot in lots:
                key = lot.location or "未填写"
                locations.setdefault(key, LocationStat(key=key)).lots += 1
            for issue in issues:
                key = issue.location or "未填写"
                location_row = locations.setdefault(key, LocationStat(key=key))
                location_row.issues += 1
                if issue.status in _OPEN_ISSUE_STATUSES:
                    location_row.open_issues += 1
            by_location = sorted(locations.values(), key=lambda r: (-r.issues, -r.lots, r.key))

            units: dict[str, UnitStat] = {}
            for issue in issues:
                unit_key = issue.responsible_unit or "未指定"
                unit_row = units.setdefault(unit_key, UnitStat(key=unit_key))
                unit_row.issues += 1
                if issue.status == "closed":
                    unit_row.closed_issues += 1
            for rec in recs:
                unit_key = rec.responsible_unit or "未指定"
                rec_row = units.setdefault(unit_key, UnitStat(key=unit_key))
                rec_row.rectifications += 1
                if rec.status == "overdue":
                    rec_row.overdue += 1
            by_unit = sorted(units.values(), key=lambda r: (-r.issues, r.key))

            trend_months: list[str] = []
            today = _today()
            year, mon = today.year, today.month
            for _ in range(6):
                trend_months.append(f"{year:04d}-{mon:02d}")
                mon -= 1
                if mon == 0:
                    year, mon = year - 1, 12
            trend_months.reverse()
            monthly: list[MonthTrend] = []
            for label in trend_months:
                month_issues = [i for i in issues if i.discovered_at.strftime("%Y-%m") == label]
                monthly.append(
                    MonthTrend(
                        month=label,
                        issues=len(month_issues),
                        closed_issues=sum(1 for i in month_issues if i.status == "closed"),
                        severe_issues=sum(
                            1 for i in month_issues if i.severity in ("major", "critical")
                        ),
                    )
                )
            return QualityStatistics(
                overview=self.overview(project_id),
                by_specialty=by_specialty,
                by_location=by_location,
                by_responsible_unit=by_unit,
                monthly_trend=monthly,
                specialties=[self._copy(row) for row in by_specialty],
            )
