"""施工设备管理：独立 Repository 接口与进程内存实现。

覆盖设备分类字典、设备档案、进场验收、项目分配与使用、设备检查、保养计划与执行、
故障与维修、设备调拨、设备退场、设备费用、设备档案与预警。

数据仅保存在应用进程内，重启即丢失；不连接数据库、不含 ORM 或迁移。
编号生成、状态流转和所有写入全部在单把 Repository 锁内完成；业务校验先于写入，
失败不留下部分数据；状态事件、检查、保养、维修、调拨、退场历史只追加、不改写、不删除。
金额一律使用 Decimal，避免浮点误差。

与项目、WBS、物料、后勤、安全模块的关联只通过只读查询接口完成（由 API 层注入），
不修改上游模块记录。设备检查为内部检查，不替代法定特种设备检验或专业检测结论。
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
EquipmentStatus = Literal[
    "pending_acceptance",
    "idle",
    "in_use",
    "fault",
    "maintenance",
    "returned",
    "disabled",
]
EquipmentSource = Literal["owned", "leased", "subcontractor"]
CheckType = Literal["daily", "periodic", "special", "entry", "exit"]
CheckResult = Literal["qualified", "unqualified", "not_applicable"]
MaintenanceType = Literal["routine", "level_one", "level_two", "overhaul", "special"]
MaintenanceStatus = Literal["planned", "in_progress", "completed", "failed", "cancelled"]
FaultType = Literal["mechanical", "electrical", "hydraulic", "structural", "control", "other"]
FaultSeverity = Literal["minor", "major", "critical"]
RepairStatus = Literal[
    "reported", "assigned", "repairing", "pending_acceptance", "completed", "cancelled", "returned"
]
TransferStatus = Literal["pending", "accepted", "rejected", "cancelled"]
ExitStatus = Literal["pending", "approved", "rejected"]
CostCategory = Literal["lease", "repair", "maintenance", "usage", "other"]
AcceptanceResult = Literal["passed", "rejected"]
UsageStatus = Literal["active", "ended"]
WarningType = Literal[
    "maintenance_overdue", "inspection_overdue", "fault", "repair_overdue", "idle"
]

CODE_PREFIXES = {
    "equipment": "EQP",
    "category": "EQC",
    "entry": "EQE",
    "usage": "EQU",
    "check": "EQK",
    "maintenance": "EQM",
    "fault": "EQF",
    "repair": "EQR",
    "transfer": "EQT",
    "exit": "EQX",
    "cost": "EQZ",
}

_MONTH_PATTERN = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")

# 设备状态机：显式白名单，业务动作只能沿以下路径推进。
_EQUIPMENT_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "pending_acceptance": ("idle", "disabled"),
    "idle": ("in_use", "fault", "maintenance", "returned", "disabled"),
    "in_use": ("idle", "fault", "maintenance"),
    "fault": ("maintenance", "idle", "returned"),
    "maintenance": ("idle", "fault", "returned"),
    "returned": (),
    "disabled": (),
}
_REPAIR_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "reported": ("assigned", "cancelled"),
    "assigned": ("repairing", "cancelled"),
    "repairing": ("pending_acceptance", "cancelled"),
    "pending_acceptance": ("completed", "returned"),
    "returned": ("returned", "assigned", "repairing", "cancelled"),
    "completed": (),
    "cancelled": (),
}
_TRANSFER_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "pending": ("accepted", "rejected", "cancelled"),
    "accepted": (),
    "rejected": (),
    "cancelled": (),
}
_MAINTENANCE_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "planned": ("in_progress", "cancelled"),
    "in_progress": ("completed", "failed", "cancelled"),
    "completed": (),
    "failed": (),
    "cancelled": (),
}

# 允许分配使用的设备状态：未验收、已退场、故障、停用、保养中一律不可分配。
_ASSIGNABLE_STATUSES: tuple[EquipmentStatus, ...] = ("idle", "in_use")
_ACTIVE_USAGE_STATUSES: tuple[UsageStatus, ...] = ("active",)
_OPEN_REPAIR_STATUSES: tuple[RepairStatus, ...] = (
    "reported",
    "assigned",
    "repairing",
    "pending_acceptance",
    "returned",
)
_OPEN_MAINTENANCE_STATUSES: tuple[MaintenanceStatus, ...] = ("planned", "in_progress")

# 分类字典默认项：允许项目继续扩展，字典项停用不影响历史记录引用。
DEFAULT_CATEGORIES: tuple[dict[str, str], ...] = (
    {"kind": "category", "code": "EARTH", "name": "土方机械"},
    {"kind": "category", "code": "LIFT", "name": "起重机械"},
    {"kind": "category", "code": "CONC", "name": "混凝土机械"},
    {"kind": "category", "code": "TRANS", "name": "运输设备"},
    {"kind": "category", "code": "SMALL", "name": "小型机具"},
    {"kind": "category", "code": "SAFE", "name": "安全防护设备"},
    {"kind": "type", "code": "EXCAVATOR", "name": "挖掘机"},
    {"kind": "type", "code": "TOWER_CRANE", "name": "塔式起重机"},
    {"kind": "type", "code": "CONCRETE_PUMP", "name": "混凝土输送泵"},
    {"kind": "usage", "code": "EXCAVATION", "name": "土方开挖"},
    {"kind": "usage", "code": "HOISTING", "name": "吊装作业"},
    {"kind": "usage", "code": "PLACEMENT", "name": "混凝土浇筑"},
    {"kind": "status", "code": "pending_acceptance", "name": "待验收"},
    {"kind": "status", "code": "idle", "name": "闲置"},
    {"kind": "status", "code": "in_use", "name": "使用中"},
    {"kind": "status", "code": "fault", "name": "故障"},
    {"kind": "status", "code": "maintenance", "name": "保养中"},
    {"kind": "status", "code": "returned", "name": "已退场"},
    {"kind": "status", "code": "disabled", "name": "停用"},
    {"kind": "unit", "code": "unit", "name": "台"},
    {"kind": "unit", "code": "set", "name": "套"},
    {"kind": "unit", "code": "shift", "name": "台班"},
    {"kind": "source", "code": "owned", "name": "自有"},
    {"kind": "source", "code": "leased", "name": "租赁"},
    {"kind": "source", "code": "subcontractor", "name": "分包单位提供"},
    {"kind": "check_type", "code": "daily", "name": "日常检查"},
    {"kind": "check_type", "code": "periodic", "name": "定期检查"},
    {"kind": "check_type", "code": "special", "name": "专项检查"},
    {"kind": "check_type", "code": "entry", "name": "进场检查"},
    {"kind": "check_type", "code": "exit", "name": "退场检查"},
    {"kind": "maintenance_type", "code": "routine", "name": "日常保养"},
    {"kind": "maintenance_type", "code": "level_one", "name": "一级保养"},
    {"kind": "maintenance_type", "code": "level_two", "name": "二级保养"},
    {"kind": "maintenance_type", "code": "overhaul", "name": "大修保养"},
    {"kind": "maintenance_type", "code": "special", "name": "专项保养"},
    {"kind": "fault_type", "code": "mechanical", "name": "机械故障"},
    {"kind": "fault_type", "code": "electrical", "name": "电气故障"},
    {"kind": "fault_type", "code": "hydraulic", "name": "液压故障"},
    {"kind": "fault_type", "code": "structural", "name": "结构故障"},
    {"kind": "fault_type", "code": "control", "name": "控制系统故障"},
    {"kind": "fault_type", "code": "other", "name": "其他故障"},
)
DICTIONARY_KINDS: tuple[str, ...] = (
    "category",
    "type",
    "usage",
    "status",
    "unit",
    "source",
    "check_type",
    "maintenance_type",
    "fault_type",
)


def _now() -> datetime:
    return datetime.now(UTC)


def _today() -> date:
    return datetime.now(UTC).date()


def _aware(value: datetime) -> datetime:
    """统一把无时区输入视为 UTC，保证全部时间为时区感知。"""
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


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
    except InvalidOperation as exc:
        raise ValueError(f"{label}格式非法") from exc
    if not amount.is_finite():
        raise ValueError(f"{label}格式非法")
    return amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _rate(numerator: int, denominator: int) -> Decimal:
    if denominator <= 0:
        return Decimal("0.00")
    value = Decimal(numerator) / Decimal(denominator) * Decimal(100)
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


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


def _contains(value: str, needle: str) -> bool:
    return needle.lower() in value.lower()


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
    """把金额类输入统一转成 Decimal，拒绝 float 进入存储与统计。"""

    _MONEY_FIELDS: ClassVar[tuple[str, ...]] = (
        "original_value",
        "amount",
        "cost",
        "labor_cost",
        "parts_cost",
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
                normalized[key] = _money(raw, "金额")
        return normalized

    @field_serializer(*_MONEY_FIELDS, when_used="json", check_fields=False)
    def _serialize_money(self, value: Decimal) -> str:
        """金额对外统一输出两位小数，避免 0.2 与 0.20 两种文本混用。"""
        return str(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


# ---------------- 通用 ----------------


class Attachment(BaseModel):
    """附件元数据：只保存描述信息，不接对象存储或外部文件系统。"""

    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=500)
    url: str = Field(default="", max_length=1000)


class CheckItem(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    result: CheckResult = "qualified"
    note: str = Field(default="", max_length=1000)


class MaintenanceItem(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    result: str = Field(default="", max_length=500)
    note: str = Field(default="", max_length=500)


class PartUsage(BaseModel):
    """维修更换配件：只记录物料编号/名称/数量，不扣减物料库存。"""

    material_id: str | None = None
    material_code: str = Field(default="", max_length=100)
    name: str = Field(min_length=1, max_length=200)
    quantity: Decimal = Field(default=Decimal("1"))
    unit: str = Field(default="", max_length=50)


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


# ---------------- 分类字典 ----------------
class CategoryInput(BaseModel):
    kind: str
    code: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=500)
    idempotency_key: str | None = Field(default=None, max_length=100)


class CategoryPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=500)
    enabled: bool | None = None


class Category(BaseModel):
    id: str
    project_id: str
    kind: str
    code: str
    name: str
    description: str = ""
    enabled: bool = True
    system: bool = False
    created_at: datetime
    updated_at: datetime


# ---------------- 设备档案 ----------------
class EquipmentInput(_MoneyModel, _TimeAwareModel):
    name: str = Field(min_length=1, max_length=200)
    category: str = Field(min_length=1, max_length=100)
    model: str = Field(default="", max_length=200)
    specification: str = Field(default="", max_length=300)
    brand: str = Field(default="", max_length=200)
    manufacturer: str = Field(default="", max_length=200)
    serial_number: str = Field(default="", max_length=200)
    purchase_date: date | None = None
    original_value: Decimal | None = None
    source: EquipmentSource = "owned"
    owner_unit: str = Field(default="", max_length=200)
    responsible_person: str = Field(default="", max_length=100)
    technical_params: str = Field(default="", max_length=2000)
    unit: str = Field(default="台", max_length=50)
    equipment_type: str = Field(default="", max_length=100)
    usage: str = Field(default="", max_length=100)
    note: str = Field(default="", max_length=1000)
    attachments: list[Attachment] = Field(default_factory=list)
    idempotency_key: str | None = Field(default=None, max_length=100)


class EquipmentPatch(_MoneyModel, _TimeAwareModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    category: str | None = Field(default=None, min_length=1, max_length=100)
    model: str | None = Field(default=None, max_length=200)
    specification: str | None = Field(default=None, max_length=300)
    brand: str | None = Field(default=None, max_length=200)
    manufacturer: str | None = Field(default=None, max_length=200)
    serial_number: str | None = Field(default=None, max_length=200)
    purchase_date: date | None = None
    original_value: Decimal | None = None
    source: EquipmentSource | None = None
    owner_unit: str | None = Field(default=None, max_length=200)
    responsible_person: str | None = Field(default=None, max_length=100)
    technical_params: str | None = Field(default=None, max_length=2000)
    unit: str | None = Field(default=None, max_length=50)
    equipment_type: str | None = Field(default=None, max_length=100)
    usage: str | None = Field(default=None, max_length=100)
    note: str | None = Field(default=None, max_length=1000)


class SiteLogEquipmentUsage(BaseModel):
    """施工日志设备投入只读摘要：仅用于追溯，不进入设备正式台账。"""

    site_log_id: str
    log_no: str = ""
    log_date: date | None = None
    construction_location: str = ""
    equipment_id: str
    equipment_name: str = ""
    equipment_no: str = ""
    machine_shift: Decimal | None = None
    usage_hours: Decimal | None = None
    work_status: str = ""
    fault_status: str = ""
    remark: str = ""


class Equipment(BaseModel):
    id: str
    project_id: str
    code: str
    name: str
    category: str
    model: str = ""
    specification: str = ""
    brand: str = ""
    manufacturer: str = ""
    serial_number: str = ""
    purchase_date: date | None = None
    original_value: Decimal | None = None
    source: EquipmentSource = "owned"
    owner_unit: str = ""
    responsible_person: str = ""
    technical_params: str = ""
    unit: str = "台"
    equipment_type: str = ""
    usage: str = ""
    status: EquipmentStatus = "pending_acceptance"
    current_location: str = ""
    current_area: str = ""
    wbs_task_id: str | None = None
    note: str = ""
    attachments: list[Attachment] = Field(default_factory=list)
    status_events: list[StatusEvent] = Field(default_factory=list)
    site_log_usages: list[SiteLogEquipmentUsage] = Field(default_factory=list)
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


# ---------------- 进场 ----------------
class EntryInput(_TimeAwareModel):
    equipment_id: str = Field(min_length=1)
    entry_date: date
    source: EquipmentSource = "owned"
    entry_unit: str = Field(default="", max_length=200)
    location: str = Field(default="", max_length=300)
    quantity: int = Field(default=1, ge=1)
    responsible_person: str = Field(default="", max_length=100)
    items: list[CheckItem] = Field(default_factory=list)
    attachments: list[Attachment] = Field(default_factory=list)
    note: str = Field(default="", max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=100)


class EntryAcceptanceInput(_TimeAwareModel):
    result: AcceptanceResult
    acceptor: str = Field(min_length=1, max_length=100)
    opinion: str = Field(default="", max_length=1000)
    reason: str = Field(default="", max_length=1000)
    items: list[CheckItem] | None = None
    attachments: list[Attachment] = Field(default_factory=list)
    accepted_at: datetime | None = None


class EquipmentEntry(BaseModel):
    id: str
    project_id: str
    code: str
    equipment_id: str
    equipment_code: str
    equipment_name: str
    entry_date: date
    source: EquipmentSource
    entry_unit: str = ""
    location: str = ""
    quantity: int = 1
    responsible_person: str = ""
    items: list[CheckItem] = Field(default_factory=list)
    result: AcceptanceResult | None = None
    acceptor: str = ""
    opinion: str = ""
    reason: str = ""
    accepted_at: datetime | None = None
    attachments: list[Attachment] = Field(default_factory=list)
    note: str = ""
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


# ---------------- 使用与分配 ----------------
class UsageInput(_TimeAwareModel):
    equipment_id: str = Field(min_length=1)
    area: str = Field(default="", max_length=300)
    wbs_task_id: str | None = None
    use_unit: str = Field(default="", max_length=200)
    operator: str = Field(default="", max_length=100)
    start_date: date
    planned_end_date: date | None = None
    note: str = Field(default="", max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=100)


class UsageWorkloadInput(_TimeAwareModel):
    """使用记录追加工作量/台班；只追加，不改写已有记录。"""

    hours: Decimal = Field(default=Decimal("0"))
    shifts: Decimal = Field(default=Decimal("0"))
    workload: str = Field(default="", max_length=500)
    recorded_at: datetime | None = None
    operator: str = Field(default="", max_length=100)
    note: str = Field(default="", max_length=1000)


class UsageWorkload(BaseModel):
    hours: Decimal = Decimal("0")
    shifts: Decimal = Decimal("0")
    workload: str = ""
    recorded_at: datetime
    operator: str = ""
    note: str = ""


class UsageEndInput(_TimeAwareModel):
    end_date: date
    operator: str = Field(default="", max_length=100)
    note: str = Field(default="", max_length=1000)
    suspended: bool = False


class EquipmentUsage(BaseModel):
    id: str
    project_id: str
    code: str
    equipment_id: str
    equipment_code: str
    equipment_name: str
    area: str = ""
    wbs_task_id: str | None = None
    wbs_task_code: str = ""
    wbs_task_name: str = ""
    use_unit: str = ""
    operator: str = ""
    start_date: date
    planned_end_date: date | None = None
    actual_end_date: date | None = None
    status: UsageStatus = "active"
    total_hours: Decimal = Decimal("0")
    total_shifts: Decimal = Decimal("0")
    workloads: list[UsageWorkload] = Field(default_factory=list)
    status_events: list[StatusEvent] = Field(default_factory=list)
    note: str = ""
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


# ---------------- 检查 ----------------
class CheckInput(_TimeAwareModel):
    equipment_id: str = Field(min_length=1)
    type: CheckType = "daily"
    items: list[CheckItem] = Field(min_length=1)
    inspector: str = Field(min_length=1, max_length=100)
    checked_at: datetime | None = None
    opinion: str = Field(default="", max_length=1000)
    issue_description: str = Field(default="", max_length=2000)
    safety_inspection_id: str | None = None
    safety_hazard_id: str | None = None
    attachments: list[Attachment] = Field(default_factory=list)
    idempotency_key: str | None = Field(default=None, max_length=100)


class CheckPlanInput(_TimeAwareModel):
    equipment_id: str = Field(min_length=1)
    type: CheckType = "periodic"
    interval_days: int = Field(default=30, ge=1, le=3650)
    next_due: date
    responsible_person: str = Field(default="", max_length=100)
    note: str = Field(default="", max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=100)


class EquipmentCheck(BaseModel):
    """设备检查记录：内部检查，不替代法定特种设备检验或专业检测。"""

    id: str
    project_id: str
    code: str
    equipment_id: str
    equipment_code: str
    equipment_name: str
    type: CheckType
    items: list[CheckItem] = Field(default_factory=list)
    result: CheckResult = "qualified"
    inspector: str = ""
    checked_at: datetime
    opinion: str = ""
    issue_description: str = ""
    safety_inspection_id: str | None = None
    safety_hazard_id: str | None = None
    fault_id: str | None = None
    repair_id: str | None = None
    attachments: list[Attachment] = Field(default_factory=list)
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


class CheckPlan(BaseModel):
    id: str
    project_id: str
    code: str
    equipment_id: str
    equipment_code: str
    equipment_name: str
    type: CheckType
    interval_days: int
    next_due: date
    responsible_person: str = ""
    active: bool = True
    note: str = ""
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


class CheckConvertInput(_TimeAwareModel):
    """不合格检查转为故障或维修申请；不自动把问题标记为已修复。"""

    target: Literal["fault", "repair"]
    severity: FaultSeverity = "major"
    fault_type: FaultType = "other"
    description: str = Field(default="", max_length=2000)
    reporter: str = Field(default="", max_length=100)
    reporter_note: str = Field(default="", max_length=1000)


# ---------------- 保养 ----------------
class MaintenancePlanInput(_TimeAwareModel):
    equipment_id: str = Field(min_length=1)
    type: MaintenanceType = "routine"
    interval_days: int = Field(default=30, ge=1, le=3650)
    items: list[MaintenanceItem] = Field(default_factory=list)
    planned_date: date
    responsible_person: str = Field(default="", max_length=100)
    maintenance_unit: str = Field(default="", max_length=200)
    note: str = Field(default="", max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=100)


class MaintenanceCompleteInput(_MoneyModel, _TimeAwareModel):
    actual_date: date
    performer: str = Field(min_length=1, max_length=100)
    maintenance_unit: str = Field(default="", max_length=200)
    content: str = Field(default="", max_length=2000)
    result: Literal["qualified", "failed"] = "qualified"
    cost: Decimal = Field(default=Decimal("0"))
    items: list[MaintenanceItem] | None = None
    next_planned_date: date | None = None
    fault_found: bool = False
    attachments: list[Attachment] = Field(default_factory=list)
    note: str = Field(default="", max_length=1000)


class EquipmentMaintenance(BaseModel):
    id: str
    project_id: str
    code: str
    equipment_id: str
    equipment_code: str
    equipment_name: str
    type: MaintenanceType
    interval_days: int
    items: list[MaintenanceItem] = Field(default_factory=list)
    planned_date: date
    actual_date: date | None = None
    responsible_person: str = ""
    maintenance_unit: str = ""
    content: str = ""
    result: str = ""
    cost: Decimal = Decimal("0")
    next_planned_date: date | None = None
    status: MaintenanceStatus = "planned"
    overdue: bool = False
    fault_id: str | None = None
    attachments: list[Attachment] = Field(default_factory=list)
    status_events: list[StatusEvent] = Field(default_factory=list)
    note: str = ""
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


# ---------------- 故障与维修 ----------------
class FaultInput(_TimeAwareModel):
    equipment_id: str = Field(min_length=1)
    type: FaultType = "other"
    description: str = Field(min_length=1, max_length=2000)
    discovered_at: datetime | None = None
    discoverer: str = Field(default="", max_length=100)
    severity: FaultSeverity = "major"
    impact: str = Field(default="", max_length=2000)
    safety_risk: str = Field(default="", max_length=1000)
    suspend_equipment: bool = True
    source_check_id: str | None = None
    safety_hazard_id: str | None = None
    attachments: list[Attachment] = Field(default_factory=list)
    idempotency_key: str | None = Field(default=None, max_length=100)


class Fault(BaseModel):
    id: str
    project_id: str
    code: str
    equipment_id: str
    equipment_code: str
    equipment_name: str
    type: FaultType
    description: str
    discovered_at: datetime
    discoverer: str = ""
    severity: FaultSeverity
    impact: str = ""
    safety_risk: str = ""
    suspended: bool = False
    source_check_id: str | None = None
    safety_hazard_id: str | None = None
    repair_ids: list[str] = Field(default_factory=list)
    attachments: list[Attachment] = Field(default_factory=list)
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


class RepairInput(_TimeAwareModel):
    fault_id: str = Field(min_length=1)
    repair_unit: str = Field(default="", max_length=200)
    note: str = Field(default="", max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=100)


class RepairAssignInput(_TimeAwareModel):
    repair_unit: str = Field(min_length=1, max_length=200)
    repairer: str = Field(default="", max_length=100)
    operator: str = Field(default="", max_length=100)
    note: str = Field(default="", max_length=1000)


class RepairStartInput(_TimeAwareModel):
    repairer: str = Field(default="", max_length=100)
    started_at: datetime | None = None
    operator: str = Field(default="", max_length=100)
    note: str = Field(default="", max_length=1000)


class RepairFinishInput(_MoneyModel, _TimeAwareModel):
    """维修完成提交：进入待验收，不等于维修验收通过。"""

    ended_at: datetime | None = None
    content: str = Field(min_length=1, max_length=2000)
    parts: list[PartUsage] = Field(default_factory=list)
    cost: Decimal = Field(default=Decimal("0"))
    labor_cost: Decimal = Field(default=Decimal("0"))
    parts_cost: Decimal = Field(default=Decimal("0"))
    result: str = Field(default="", max_length=1000)
    operator: str = Field(default="", max_length=100)
    attachments: list[Attachment] = Field(default_factory=list)
    note: str = Field(default="", max_length=1000)


class RepairAcceptInput(_TimeAwareModel):
    result: AcceptanceResult
    acceptor: str = Field(min_length=1, max_length=100)
    opinion: str = Field(default="", max_length=1000)
    reason: str = Field(default="", max_length=1000)
    accepted_at: datetime | None = None
    restore_equipment: bool = True


class Repair(BaseModel):
    id: str
    project_id: str
    code: str
    fault_id: str
    fault_code: str
    equipment_id: str
    equipment_code: str
    equipment_name: str
    status: RepairStatus = "reported"
    repair_unit: str = ""
    repairer: str = ""
    started_at: datetime | None = None
    ended_at: datetime | None = None
    content: str = ""
    parts: list[PartUsage] = Field(default_factory=list)
    cost: Decimal = Decimal("0")
    labor_cost: Decimal = Decimal("0")
    parts_cost: Decimal = Decimal("0")
    result: str = ""
    acceptance_result: AcceptanceResult | None = None
    acceptor: str = ""
    acceptance_opinion: str = ""
    acceptance_reason: str = ""
    accepted_at: datetime | None = None
    restore_requested: bool = False
    attachments: list[Attachment] = Field(default_factory=list)
    status_events: list[StatusEvent] = Field(default_factory=list)
    note: str = ""
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


# ---------------- 调拨 ----------------
class TransferInput(_TimeAwareModel):
    equipment_id: str = Field(min_length=1)
    to_project_id: str = Field(min_length=1)
    reason: str = Field(min_length=1, max_length=1000)
    transfer_date: date
    from_responsible: str = Field(default="", max_length=100)
    to_responsible: str = Field(default="", max_length=100)
    note: str = Field(default="", max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=100)


class TransferAcceptInput(_TimeAwareModel):
    result: AcceptanceResult
    acceptor: str = Field(min_length=1, max_length=100)
    opinion: str = Field(default="", max_length=1000)
    accepted_at: datetime | None = None


class EquipmentTransfer(BaseModel):
    """调拨业务记录：仅在同一 Repository 内登记业务事实，不代表已建立跨租户组织授权。"""

    id: str
    project_id: str
    code: str
    equipment_id: str
    equipment_code: str
    equipment_name: str
    from_project_id: str
    to_project_id: str
    reason: str
    transfer_date: date
    from_responsible: str = ""
    to_responsible: str = ""
    status: TransferStatus = "pending"
    acceptance_result: AcceptanceResult | None = None
    acceptor: str = ""
    acceptance_opinion: str = ""
    accepted_at: datetime | None = None
    status_events: list[StatusEvent] = Field(default_factory=list)
    note: str = ""
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


# ---------------- 退场 ----------------
class ExitInput(_TimeAwareModel):
    equipment_id: str = Field(min_length=1)
    reason: str = Field(min_length=1, max_length=1000)
    exit_date: date
    responsible_person: str = Field(default="", max_length=100)
    items: list[CheckItem] = Field(default_factory=list)
    force_close_pending: bool = False
    pending_note: str = Field(default="", max_length=1000)
    attachments: list[Attachment] = Field(default_factory=list)
    note: str = Field(default="", max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=100)


class ExitAcceptInput(_TimeAwareModel):
    result: AcceptanceResult
    acceptor: str = Field(min_length=1, max_length=100)
    opinion: str = Field(default="", max_length=1000)
    reason: str = Field(default="", max_length=1000)
    accepted_at: datetime | None = None
    items: list[CheckItem] | None = None


class EquipmentExit(BaseModel):
    id: str
    project_id: str
    code: str
    equipment_id: str
    equipment_code: str
    equipment_name: str
    reason: str
    exit_date: date
    responsible_person: str = ""
    status: ExitStatus = "pending"
    result: AcceptanceResult | None = None
    acceptor: str = ""
    opinion: str = ""
    reject_reason: str = ""
    accepted_at: datetime | None = None
    items: list[CheckItem] = Field(default_factory=list)
    force_closed: bool = False
    pending_note: str = ""
    attachments: list[Attachment] = Field(default_factory=list)
    status_events: list[StatusEvent] = Field(default_factory=list)
    note: str = ""
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


# ---------------- 费用 ----------------
class CostInput(_MoneyModel, _TimeAwareModel):
    equipment_id: str = Field(min_length=1)
    category: CostCategory
    amount: Decimal
    occurred_on: date
    source_id: str | None = None
    source_kind: str = Field(default="", max_length=50)
    description: str = Field(default="", max_length=1000)
    unit_name: str = Field(default="", max_length=200)
    idempotency_key: str | None = Field(default=None, max_length=100)


class EquipmentCost(BaseModel):
    id: str
    project_id: str
    code: str
    equipment_id: str
    equipment_code: str
    equipment_name: str
    category: CostCategory
    amount: Decimal
    occurred_on: date
    source_id: str | None = None
    source_kind: str = ""
    description: str = ""
    unit_name: str = ""
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


# ---------------- 总览、统计、档案与预警 ----------------
class EquipmentOverview(BaseModel):
    total: int
    on_site: int
    returned: int
    pending_acceptance: int
    in_use: int
    idle: int
    fault: int
    maintenance: int
    disabled: int
    maintenance_due: int
    maintenance_overdue: int
    pending_repair: int
    utilization_rate: Decimal
    fault_rate: Decimal
    repair_count: int
    repair_cost: Decimal
    maintenance_cost: Decimal
    lease_cost: Decimal
    total_cost: Decimal
    by_status: dict[str, int]
    by_category: list[CategoryCount]
    as_of: date


class CategoryCount(BaseModel):
    key: str
    label: str
    count: int


class EquipmentStatistics(BaseModel):
    overview: EquipmentOverview
    by_category: list[CategoryCount]
    by_status: list[CategoryCount]
    by_source: list[CategoryCount]
    monthly_trend: list[MonthTrend]
    by_equipment: list[EquipmentCostStat]
    by_category_cost: list[CostCategoryStat]
    by_month_cost: list[MonthCostStat]
    by_source_cost: list[SourceCostStat]
    repair_stats: list[RepairStat]
    maintenance_due: list[MaintenanceDue]


class MonthTrend(BaseModel):
    month: str
    entries: int
    exits: int
    in_use: int


class EquipmentCostStat(BaseModel):
    equipment_id: str
    equipment_code: str
    equipment_name: str
    category: str
    repair_cost: Decimal
    maintenance_cost: Decimal
    lease_cost: Decimal
    usage_cost: Decimal
    total_cost: Decimal
    repair_count: int


class CostCategoryStat(BaseModel):
    key: str
    label: str
    amount: Decimal


class MonthCostStat(BaseModel):
    month: str
    amount: Decimal


class SourceCostStat(BaseModel):
    key: str
    label: str
    equipment_count: int
    amount: Decimal


class RepairStat(BaseModel):
    repair_id: str
    repair_code: str
    equipment_code: str
    equipment_name: str
    status: str
    cost: Decimal
    overdue: bool


class MaintenanceDue(BaseModel):
    maintenance_id: str
    maintenance_code: str
    equipment_id: str
    equipment_code: str
    equipment_name: str
    planned_date: date
    overdue_days: int
    overdue: bool


class ArchiveEntry(BaseModel):
    kind: str
    id: str
    code: str
    title: str
    status: str
    equipment_id: str
    equipment_code: str
    occurred_on: date
    detail: dict[str, Any] = Field(default_factory=dict)


class EquipmentWarning(BaseModel):
    """预警必须携带来源：设备、记录编号、触发规则与触发值，禁止只给一个数字。"""

    type: WarningType
    label: str
    equipment_id: str
    equipment_code: str
    equipment_name: str
    source_kind: str
    source_id: str
    source_code: str
    rule: str
    trigger: str
    due_date: date | None = None
    overdue_days: int = 0
    severity: Literal["info", "warning", "critical"] = "warning"


class EquipmentArchive(BaseModel):
    equipment: Equipment
    entries: list[EquipmentEntry]
    usages: list[EquipmentUsage]
    checks: list[EquipmentCheck]
    maintenances: list[EquipmentMaintenance]
    faults: list[Fault]
    repairs: list[Repair]
    transfers: list[EquipmentTransfer]
    exits: list[EquipmentExit]
    costs: list[EquipmentCost]
    warnings: list[EquipmentWarning]
    total_cost: Decimal


# ---------------- 只读关联查询 ----------------


class WbsLookup(Protocol):
    """WBS 任务只读查询：由 API 层注入，不修改 WBS 模块数据。"""

    def __call__(self, project_id: str, task_id: str) -> Any: ...


class MaterialLookup(Protocol):
    """物料档案只读查询：只用于校验配件编号，绝不扣减库存。"""

    def __call__(self, project_id: str, material_id: str) -> Any: ...


class FacilityLookup(Protocol):
    """后勤场地只读查询。"""

    def __call__(self, project_id: str, facility_id: str) -> Any: ...


class ResourceLookup(Protocol):
    """后勤资源只读查询。"""

    def __call__(self, project_id: str, resource_id: str) -> Any: ...


class SafetyInspectionLookup(Protocol):
    """安全检查只读查询：仅建立引用，不修改安全模块历史记录。"""

    def __call__(self, project_id: str, inspection_id: str) -> Any: ...


class SafetyHazardLookup(Protocol):
    """安全隐患只读查询：仅建立引用，不修改安全模块历史记录。"""

    def __call__(self, project_id: str, hazard_id: str) -> Any: ...


class SiteLogEquipmentUsageLookup(Protocol):
    """施工日志设备投入只读摘要查询：不修改施工日志或设备台账。"""

    def __call__(self, project_id: str, equipment_id: str) -> list[SiteLogEquipmentUsage]: ...


# ---------------- Repository ----------------
class EquipmentRepository(Protocol):
    """施工设备数据仓储接口：按项目隔离，编号与状态流转线程安全。"""

    # 分类字典
    def list_categories(
        self, project_id: str, *, kind: str | None = None, keyword: str | None = None
    ) -> list[Category]: ...

    def create_category(self, project_id: str, data: CategoryInput) -> Category: ...

    def update_category(
        self, project_id: str, category_id: str, data: CategoryPatch
    ) -> Category: ...

    def ensure_default_categories(self, project_id: str) -> list[Category]: ...

    # 设备档案
    def list_equipment(
        self,
        project_id: str,
        *,
        status: str | None = None,
        category: str | None = None,
        source: str | None = None,
        keyword: str | None = None,
    ) -> list[Equipment]: ...

    def create_equipment(self, project_id: str, data: EquipmentInput) -> Equipment: ...

    def get_equipment(self, project_id: str, equipment_id: str) -> Equipment: ...

    def update_equipment(
        self, project_id: str, equipment_id: str, data: EquipmentPatch
    ) -> Equipment: ...

    def disable_equipment(
        self, project_id: str, equipment_id: str, data: StatusActionInput
    ) -> Equipment: ...

    # 进场
    def list_entries(
        self,
        project_id: str,
        *,
        result: str | None = None,
        equipment_id: str | None = None,
        keyword: str | None = None,
    ) -> list[EquipmentEntry]: ...

    def create_entry(self, project_id: str, data: EntryInput) -> EquipmentEntry: ...

    def accept_entry(
        self, project_id: str, entry_id: str, data: EntryAcceptanceInput
    ) -> EquipmentEntry: ...

    # 使用
    def list_usages(
        self,
        project_id: str,
        *,
        status: str | None = None,
        equipment_id: str | None = None,
        keyword: str | None = None,
    ) -> list[EquipmentUsage]: ...

    def create_usage(self, project_id: str, data: UsageInput) -> EquipmentUsage: ...

    def add_workload(
        self, project_id: str, usage_id: str, data: UsageWorkloadInput
    ) -> EquipmentUsage: ...

    def end_usage(self, project_id: str, usage_id: str, data: UsageEndInput) -> EquipmentUsage: ...

    # 检查
    def list_checks(
        self,
        project_id: str,
        *,
        type: str | None = None,
        result: str | None = None,
        equipment_id: str | None = None,
        keyword: str | None = None,
    ) -> list[EquipmentCheck]: ...

    def create_check(self, project_id: str, data: CheckInput) -> EquipmentCheck: ...

    def convert_check(
        self, project_id: str, check_id: str, data: CheckConvertInput
    ) -> EquipmentCheck: ...

    def list_check_plans(self, project_id: str) -> list[CheckPlan]: ...

    def create_check_plan(self, project_id: str, data: CheckPlanInput) -> CheckPlan: ...

    # 保养
    def list_maintenances(
        self,
        project_id: str,
        *,
        status: str | None = None,
        equipment_id: str | None = None,
        overdue_only: bool = False,
        keyword: str | None = None,
    ) -> list[EquipmentMaintenance]: ...

    def create_maintenance_plan(
        self, project_id: str, data: MaintenancePlanInput
    ) -> EquipmentMaintenance: ...

    def complete_maintenance(
        self, project_id: str, maintenance_id: str, data: MaintenanceCompleteInput
    ) -> EquipmentMaintenance: ...

    def cancel_maintenance(
        self, project_id: str, maintenance_id: str, data: StatusActionInput
    ) -> EquipmentMaintenance: ...

    # 故障与维修
    def list_faults(
        self,
        project_id: str,
        *,
        severity: str | None = None,
        type: str | None = None,
        equipment_id: str | None = None,
        keyword: str | None = None,
    ) -> list[Fault]: ...

    def create_fault(self, project_id: str, data: FaultInput) -> Fault: ...

    def list_repairs(
        self,
        project_id: str,
        *,
        status: str | None = None,
        equipment_id: str | None = None,
        keyword: str | None = None,
    ) -> list[Repair]: ...

    def create_repair(self, project_id: str, data: RepairInput) -> Repair: ...

    def assign_repair(self, project_id: str, repair_id: str, data: RepairAssignInput) -> Repair: ...

    def start_repair(self, project_id: str, repair_id: str, data: RepairStartInput) -> Repair: ...

    def finish_repair(self, project_id: str, repair_id: str, data: RepairFinishInput) -> Repair: ...

    def accept_repair(self, project_id: str, repair_id: str, data: RepairAcceptInput) -> Repair: ...

    def cancel_repair(self, project_id: str, repair_id: str, data: StatusActionInput) -> Repair: ...

    # 调拨
    def list_transfers(
        self, project_id: str, *, status: str | None = None, equipment_id: str | None = None
    ) -> list[EquipmentTransfer]: ...

    def create_transfer(self, project_id: str, data: TransferInput) -> EquipmentTransfer: ...

    def accept_transfer(
        self, project_id: str, transfer_id: str, data: TransferAcceptInput
    ) -> EquipmentTransfer: ...

    # 退场
    def list_exits(
        self, project_id: str, *, status: str | None = None, equipment_id: str | None = None
    ) -> list[EquipmentExit]: ...

    def create_exit(self, project_id: str, data: ExitInput) -> EquipmentExit: ...

    def accept_exit(
        self, project_id: str, exit_id: str, data: ExitAcceptInput
    ) -> EquipmentExit: ...

    # 费用
    def list_costs(
        self,
        project_id: str,
        *,
        category: str | None = None,
        equipment_id: str | None = None,
        month: str | None = None,
    ) -> list[EquipmentCost]: ...

    def create_cost(self, project_id: str, data: CostInput) -> EquipmentCost: ...

    # 总览与档案
    def overview(self, project_id: str) -> EquipmentOverview: ...

    def statistics(self, project_id: str, *, month: str | None = None) -> EquipmentStatistics: ...

    def warnings(self, project_id: str) -> list[EquipmentWarning]: ...

    def archive(self, project_id: str, equipment_id: str) -> EquipmentArchive: ...

    def search_archive(
        self,
        project_id: str,
        *,
        kind: str | None = None,
        keyword: str | None = None,
        equipment_id: str | None = None,
    ) -> list[ArchiveEntry]: ...


class InMemoryEquipmentRepository:
    """进程内施工设备仓储：单锁保护全部读写，先校验后写入，历史只追加。"""

    def __init__(
        self,
        wbs_lookup: WbsLookup | None = None,
        material_lookup: MaterialLookup | None = None,
        facility_lookup: FacilityLookup | None = None,
        resource_lookup: ResourceLookup | None = None,
        safety_inspection_lookup: SafetyInspectionLookup | None = None,
        safety_hazard_lookup: SafetyHazardLookup | None = None,
        site_log_equipment_usage_lookup: SiteLogEquipmentUsageLookup | None = None,
    ) -> None:
        self._categories: dict[str, dict[str, Category]] = {}
        self._equipment: dict[str, dict[str, Equipment]] = {}
        self._entries: dict[str, dict[str, EquipmentEntry]] = {}
        self._usages: dict[str, dict[str, EquipmentUsage]] = {}
        self._checks: dict[str, dict[str, EquipmentCheck]] = {}
        self._check_plans: dict[str, dict[str, CheckPlan]] = {}
        self._maintenances: dict[str, dict[str, EquipmentMaintenance]] = {}
        self._faults: dict[str, dict[str, Fault]] = {}
        self._repairs: dict[str, dict[str, Repair]] = {}
        self._transfers: dict[str, dict[str, EquipmentTransfer]] = {}
        self._exits: dict[str, dict[str, EquipmentExit]] = {}
        self._costs: dict[str, dict[str, EquipmentCost]] = {}
        self._sequences: dict[str, dict[str, int]] = {}
        self._lock = RLock()
        self._wbs_lookup = wbs_lookup
        self._material_lookup = material_lookup
        self._facility_lookup = facility_lookup
        self._resource_lookup = resource_lookup
        self._safety_inspection_lookup = safety_inspection_lookup
        self._safety_hazard_lookup = safety_hazard_lookup
        self._site_log_equipment_usage_lookup = site_log_equipment_usage_lookup

    # ---------- 内部工具 ----------
    def _cat(self, project_id: str) -> dict[str, Category]:
        return self._categories.setdefault(project_id, {})

    def _eq(self, project_id: str) -> dict[str, Equipment]:
        return self._equipment.setdefault(project_id, {})

    def _ent(self, project_id: str) -> dict[str, EquipmentEntry]:
        return self._entries.setdefault(project_id, {})

    def _use(self, project_id: str) -> dict[str, EquipmentUsage]:
        return self._usages.setdefault(project_id, {})

    def _chk(self, project_id: str) -> dict[str, EquipmentCheck]:
        return self._checks.setdefault(project_id, {})

    def _chp(self, project_id: str) -> dict[str, CheckPlan]:
        return self._check_plans.setdefault(project_id, {})

    def _mnt(self, project_id: str) -> dict[str, EquipmentMaintenance]:
        return self._maintenances.setdefault(project_id, {})

    def _flt(self, project_id: str) -> dict[str, Fault]:
        return self._faults.setdefault(project_id, {})

    def _rep(self, project_id: str) -> dict[str, Repair]:
        return self._repairs.setdefault(project_id, {})

    def _trf(self, project_id: str) -> dict[str, EquipmentTransfer]:
        return self._transfers.setdefault(project_id, {})

    def _ext(self, project_id: str) -> dict[str, EquipmentExit]:
        return self._exits.setdefault(project_id, {})

    def _cst(self, project_id: str) -> dict[str, EquipmentCost]:
        return self._costs.setdefault(project_id, {})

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

    @staticmethod
    def _transition(
        table: dict[str, tuple[str, ...]], current: str, target: str, label: str
    ) -> None:
        """显式状态机：只允许白名单内的跳转，其余一律拒绝。"""
        allowed = table.get(current, ())
        if target not in allowed:
            raise ConflictError(f"{label}不允许从 {current} 变更为 {target}")

    def _require_wbs(self, project_id: str, task_id: str | None) -> None:
        """WBS 关联只读校验：任务不存在时报业务错误，不写入任何数据。"""
        if not task_id or self._wbs_lookup is None:
            return
        if self._wbs_lookup(project_id, task_id) is None:
            raise BusinessRuleError("关联的 WBS 任务不存在", details=[{"field": "wbs_task_id"}])

    def _require_material(self, project_id: str, material_id: str | None) -> None:
        """物料档案只读校验：只确认档案存在，绝不扣减库存。"""
        if not material_id or self._material_lookup is None:
            return
        if self._material_lookup(project_id, material_id) is None:
            raise BusinessRuleError("关联的物料档案不存在", details=[{"field": "material_id"}])

    def _require_safety_inspection(self, project_id: str, inspection_id: str | None) -> None:
        if not inspection_id or self._safety_inspection_lookup is None:
            return
        if self._safety_inspection_lookup(project_id, inspection_id) is None:
            raise BusinessRuleError(
                "关联的安全检查记录不存在", details=[{"field": "safety_inspection_id"}]
            )

    def _require_safety_hazard(self, project_id: str, hazard_id: str | None) -> None:
        if not hazard_id or self._safety_hazard_lookup is None:
            return
        if self._safety_hazard_lookup(project_id, hazard_id) is None:
            raise BusinessRuleError(
                "关联的安全隐患记录不存在", details=[{"field": "safety_hazard_id"}]
            )

    def _wbs_task(self, project_id: str, task_id: str | None) -> tuple[str, str]:
        """WBS 只读展示字段：取不到时留空，不影响设备业务。"""
        if not task_id or self._wbs_lookup is None:
            return "", ""
        task = self._wbs_lookup(project_id, task_id)
        if task is None:
            return "", ""
        return str(getattr(task, "code", "")), str(getattr(task, "name", ""))

    def _category_name(self, project_id: str, code: str) -> str:
        # 统计与档案可能在分类接口被访问前先查询，这里确保默认字典已就绪再取名称。
        self.ensure_default_categories(project_id)
        for item in self._cat(project_id).values():
            if item.kind == "category" and item.code == code:
                return item.name
        return code

    def _equipment_or_404(self, project_id: str, equipment_id: str) -> Equipment:
        record = self._eq(project_id).get(equipment_id)
        if record is None:
            raise NotFoundError("设备档案不存在")
        return record

    def _entry_or_404(self, project_id: str, entry_id: str) -> EquipmentEntry:
        record = self._ent(project_id).get(entry_id)
        if record is None:
            raise NotFoundError("设备进场记录不存在")
        return record

    def _usage_or_404(self, project_id: str, usage_id: str) -> EquipmentUsage:
        record = self._use(project_id).get(usage_id)
        if record is None:
            raise NotFoundError("设备使用记录不存在")
        return record

    def _check_or_404(self, project_id: str, check_id: str) -> EquipmentCheck:
        record = self._chk(project_id).get(check_id)
        if record is None:
            raise NotFoundError("设备检查记录不存在")
        return record

    def _maintenance_or_404(self, project_id: str, maintenance_id: str) -> EquipmentMaintenance:
        record = self._mnt(project_id).get(maintenance_id)
        if record is None:
            raise NotFoundError("设备保养任务不存在")
        return record

    def _fault_or_404(self, project_id: str, fault_id: str) -> Fault:
        record = self._flt(project_id).get(fault_id)
        if record is None:
            raise NotFoundError("设备故障记录不存在")
        return record

    def _repair_or_404(self, project_id: str, repair_id: str) -> Repair:
        record = self._rep(project_id).get(repair_id)
        if record is None:
            raise NotFoundError("设备维修单不存在")
        return record

    def _transfer_or_404(self, project_id: str, transfer_id: str) -> EquipmentTransfer:
        record = self._trf(project_id).get(transfer_id)
        if record is None:
            raise NotFoundError("设备调拨记录不存在")
        return record

    def _exit_or_404(self, project_id: str, exit_id: str) -> EquipmentExit:
        record = self._ext(project_id).get(exit_id)
        if record is None:
            raise NotFoundError("设备退场记录不存在")
        return record

    def _touch_equipment(
        self,
        equipment: Equipment,
        *,
        status: str,
        action: str,
        operator: str,
        note: str,
        extra: dict[str, Any] | None = None,
    ) -> Equipment:
        """设备状态变更统一入口：校验跳转合法后追加状态事件。"""
        if status != equipment.status:
            self._transition(_EQUIPMENT_TRANSITIONS, equipment.status, status, "设备状态")
        moment = _now()
        event = StatusEvent(
            action=action,
            from_status=equipment.status,
            to_status=status,
            operator=operator,
            note=note,
            created_at=moment,
        )
        changes: dict[str, Any] = {
            "status": status,
            "status_events": _push(equipment.status_events, event),
            "updated_at": moment,
        }
        if extra:
            changes.update(extra)
        return equipment.model_copy(update=changes)

    def _active_usage(self, project_id: str, equipment_id: str) -> EquipmentUsage | None:
        for usage in self._use(project_id).values():
            if usage.equipment_id == equipment_id and usage.status in _ACTIVE_USAGE_STATUSES:
                return usage
        return None

    def _open_repairs(self, project_id: str, equipment_id: str) -> list[Repair]:
        return [
            item
            for item in self._rep(project_id).values()
            if item.equipment_id == equipment_id and item.status in _OPEN_REPAIR_STATUSES
        ]

    def _open_maintenances(self, project_id: str, equipment_id: str) -> list[EquipmentMaintenance]:
        return [
            item
            for item in self._mnt(project_id).values()
            if item.equipment_id == equipment_id and item.status in _OPEN_MAINTENANCE_STATUSES
        ]

    def _ensure_assignable(self, equipment: Equipment) -> None:
        """未验收、已退场、故障、停用、保养中的设备一律不可分配。"""
        if equipment.status == "pending_acceptance":
            raise ConflictError("设备尚未完成进场验收，不能分配使用")
        if equipment.status == "returned":
            raise ConflictError("设备已退场，不能分配使用")
        if equipment.status == "fault":
            raise ConflictError("设备处于故障停用状态，不能分配使用")
        if equipment.status == "disabled":
            raise ConflictError("设备已停用，不能分配使用")
        if equipment.status == "maintenance":
            raise ConflictError("设备正在保养，不能分配使用")
        if equipment.status not in _ASSIGNABLE_STATUSES:
            raise ConflictError("设备当前状态不允许分配使用")

    def _add_cost(
        self,
        project_id: str,
        *,
        equipment: Equipment,
        category: str,
        amount: Decimal,
        occurred_on: date,
        source_id: str | None,
        source_kind: str,
        description: str,
        unit_name: str = "",
    ) -> EquipmentCost:
        """业务动作产生的费用自动入账，保证费用台账与业务记录一一对应。"""
        if amount <= 0:
            raise BusinessRuleError("费用金额必须大于 0")
        moment = _now()
        record = EquipmentCost(
            id=str(uuid4()),
            project_id=project_id,
            code=self._next_code(project_id, "cost"),
            equipment_id=equipment.id,
            equipment_code=equipment.code,
            equipment_name=equipment.name,
            category=category,  # type: ignore[arg-type]
            amount=amount,
            occurred_on=occurred_on,
            source_id=source_id,
            source_kind=source_kind,
            description=description,
            unit_name=unit_name,
            created_at=moment,
            updated_at=moment,
        )
        self._cst(project_id)[record.id] = record
        return record

    # ---------- 分类字典 ----------
    def ensure_default_categories(self, project_id: str) -> list[Category]:
        with self._lock:
            bucket = self._cat(project_id)
            existing = {(item.kind, item.code) for item in bucket.values()}
            moment = _now()
            for item in DEFAULT_CATEGORIES:
                if (item["kind"], item["code"]) in existing:
                    continue
                record = Category(
                    id=str(uuid4()),
                    project_id=project_id,
                    kind=item["kind"],
                    code=item["code"],
                    name=item["name"],
                    system=True,
                    created_at=moment,
                    updated_at=moment,
                )
                bucket[record.id] = record
            return [
                self._copy(item) for item in sorted(bucket.values(), key=lambda x: (x.kind, x.code))
            ]

    def list_categories(
        self, project_id: str, *, kind: str | None = None, keyword: str | None = None
    ) -> list[Category]:
        self.ensure_default_categories(project_id)
        with self._lock:
            items = list(self._cat(project_id).values())
        if kind:
            items = [item for item in items if item.kind == kind]
        if keyword:
            items = [
                item
                for item in items
                if _contains(item.name, keyword)
                or _contains(item.code, keyword)
                or _contains(item.description, keyword)
            ]
        items.sort(key=lambda item: (item.kind, item.code))
        return [self._copy(item) for item in items]

    def create_category(self, project_id: str, data: CategoryInput) -> Category:
        if data.kind not in DICTIONARY_KINDS:
            raise BusinessRuleError(
                "字典类型不合法", details=[{"field": "kind", "message": ",".join(DICTIONARY_KINDS)}]
            )
        self.ensure_default_categories(project_id)
        with self._lock:
            bucket = self._cat(project_id)
            existing = self._find_by_key(bucket, "idempotency_key", data.idempotency_key)
            if existing is not None:
                return self._copy(existing)
            for item in bucket.values():
                if item.kind == data.kind and item.code == data.code:
                    raise ConflictError(f"字典项编号 {data.code} 在同类下已存在")
            moment = _now()
            record = Category(
                id=str(uuid4()),
                project_id=project_id,
                kind=data.kind,
                code=data.code,
                name=data.name,
                description=data.description,
                system=False,
                created_at=moment,
                updated_at=moment,
            )
            bucket[record.id] = record
            return self._copy(record)

    def update_category(self, project_id: str, category_id: str, data: CategoryPatch) -> Category:
        with self._lock:
            bucket = self._cat(project_id)
            record = bucket.get(category_id)
            if record is None:
                raise NotFoundError("字典项不存在")
            updated = self._patched(record, data).model_copy(update={"updated_at": _now()})
            bucket[category_id] = updated
            return self._copy(updated)

    # ---------- 设备档案 ----------
    def list_equipment(
        self,
        project_id: str,
        *,
        status: str | None = None,
        category: str | None = None,
        source: str | None = None,
        keyword: str | None = None,
    ) -> list[Equipment]:
        with self._lock:
            items = list(self._eq(project_id).values())
        if status:
            items = [item for item in items if item.status == status]
        if category:
            items = [item for item in items if item.category == category]
        if source:
            items = [item for item in items if item.source == source]
        if keyword:
            items = [
                item
                for item in items
                if _contains(item.name, keyword)
                or _contains(item.code, keyword)
                or _contains(item.model, keyword)
                or _contains(item.serial_number, keyword)
                or _contains(item.brand, keyword)
                or _contains(item.responsible_person, keyword)
            ]
        return [self._copy(item) for item in reversed(items)]

    def create_equipment(self, project_id: str, data: EquipmentInput) -> Equipment:
        with self._lock:
            bucket = self._eq(project_id)
            existing = self._find_by_key(bucket, "idempotency_key", data.idempotency_key)
            if existing is not None:
                return self._copy(existing)
            moment = _now()
            record = Equipment(
                id=str(uuid4()),
                project_id=project_id,
                code=self._next_code(project_id, "equipment"),
                name=data.name,
                category=data.category,
                model=data.model,
                specification=data.specification,
                brand=data.brand,
                manufacturer=data.manufacturer,
                serial_number=data.serial_number,
                purchase_date=data.purchase_date,
                original_value=data.original_value,
                source=data.source,
                owner_unit=data.owner_unit,
                responsible_person=data.responsible_person,
                technical_params=data.technical_params,
                unit=data.unit,
                equipment_type=data.equipment_type,
                usage=data.usage,
                status="pending_acceptance",
                note=data.note,
                attachments=list(data.attachments),
                idempotency_key=data.idempotency_key,
                created_at=moment,
                updated_at=moment,
            )
            bucket[record.id] = record
            return self._copy(record)

    def get_equipment(self, project_id: str, equipment_id: str) -> Equipment:
        with self._lock:
            equipment = self._copy(self._equipment_or_404(project_id, equipment_id))
        usages = (
            self._site_log_equipment_usage_lookup(project_id, equipment_id)
            if self._site_log_equipment_usage_lookup
            else []
        )
        return equipment.model_copy(update={"site_log_usages": usages}, deep=True)

    def update_equipment(
        self, project_id: str, equipment_id: str, data: EquipmentPatch
    ) -> Equipment:
        with self._lock:
            bucket = self._eq(project_id)
            record = self._equipment_or_404(project_id, equipment_id)
            if record.status in ("returned", "disabled"):
                raise ConflictError("已退场或停用的设备档案不能再修改")
            updated = self._patched(record, data).model_copy(update={"updated_at": _now()})
            bucket[equipment_id] = updated
            return self._copy(updated)

    def disable_equipment(
        self, project_id: str, equipment_id: str, data: StatusActionInput
    ) -> Equipment:
        with self._lock:
            bucket = self._eq(project_id)
            record = self._equipment_or_404(project_id, equipment_id)
            if record.status == "disabled":
                raise ConflictError("设备已停用，不能重复停用")
            if self._active_usage(project_id, equipment_id) is not None:
                raise ConflictError("设备存在未结束的使用任务，请先结束使用后再停用")
            if self._open_repairs(project_id, equipment_id):
                raise ConflictError("设备存在未完成的维修单，不能停用")
            updated = self._touch_equipment(
                record,
                status="disabled",
                action="disable",
                operator=data.operator,
                note=data.note,
            )
            bucket[equipment_id] = updated
            return self._copy(updated)

    # ---------- 进场 ----------
    def list_entries(
        self,
        project_id: str,
        *,
        result: str | None = None,
        equipment_id: str | None = None,
        keyword: str | None = None,
    ) -> list[EquipmentEntry]:
        with self._lock:
            items = list(self._ent(project_id).values())
        if result == "pending":
            items = [item for item in items if item.result is None]
        elif result:
            items = [item for item in items if item.result == result]
        if equipment_id:
            items = [item for item in items if item.equipment_id == equipment_id]
        if keyword:
            items = [
                item
                for item in items
                if _contains(item.code, keyword)
                or _contains(item.equipment_code, keyword)
                or _contains(item.equipment_name, keyword)
                or _contains(item.entry_unit, keyword)
            ]
        return [self._copy(item) for item in reversed(items)]

    def create_entry(self, project_id: str, data: EntryInput) -> EquipmentEntry:
        with self._lock:
            bucket = self._ent(project_id)
            existing = self._find_by_key(bucket, "idempotency_key", data.idempotency_key)
            if existing is not None:
                return self._copy(existing)
            equipment = self._equipment_or_404(project_id, data.equipment_id)
            if equipment.status == "returned":
                raise ConflictError("设备已退场，如需重新进场请新建设备档案")
            for item in bucket.values():
                if item.equipment_id == equipment.id and item.result is None:
                    raise ConflictError("该设备已有待验收的进场记录，请先完成验收")
            moment = _now()
            record = EquipmentEntry(
                id=str(uuid4()),
                project_id=project_id,
                code=self._next_code(project_id, "entry"),
                equipment_id=equipment.id,
                equipment_code=equipment.code,
                equipment_name=equipment.name,
                entry_date=data.entry_date,
                source=data.source,
                entry_unit=data.entry_unit,
                location=data.location,
                quantity=data.quantity,
                responsible_person=data.responsible_person,
                items=list(data.items),
                attachments=list(data.attachments),
                note=data.note,
                idempotency_key=data.idempotency_key,
                created_at=moment,
                updated_at=moment,
            )
            bucket[record.id] = record
            return self._copy(record)

    def accept_entry(
        self, project_id: str, entry_id: str, data: EntryAcceptanceInput
    ) -> EquipmentEntry:
        with self._lock:
            bucket = self._ent(project_id)
            entry = self._entry_or_404(project_id, entry_id)
            if entry.result is not None:
                raise ConflictError("该进场记录已完成验收，不能重复验收")
            if data.result == "rejected" and not data.reason.strip():
                raise BusinessRuleError("验收不通过必须记录原因", details=[{"field": "reason"}])
            equipment = self._equipment_or_404(project_id, entry.equipment_id)
            moment = _now()
            accepted_at = _aware(data.accepted_at) if data.accepted_at else moment
            items = list(data.items) if data.items is not None else list(entry.items)
            if data.result == "rejected":
                failed = [item.name for item in items if item.result == "unqualified"]
                if not failed and not entry.items:
                    raise BusinessRuleError("验收不通过时至少需要记录一项检查内容")
            updated_entry = entry.model_copy(
                update={
                    "result": data.result,
                    "acceptor": data.acceptor,
                    "opinion": data.opinion,
                    "reason": data.reason,
                    "accepted_at": accepted_at,
                    "items": items,
                    "attachments": _push(entry.attachments, *data.attachments),
                    "updated_at": moment,
                }
            )
            bucket[entry_id] = updated_entry
            if data.result == "passed":
                self._eq(project_id)[equipment.id] = self._touch_equipment(
                    equipment,
                    status="idle",
                    action="entry_accepted",
                    operator=data.acceptor,
                    note=data.opinion or "进场验收通过",
                    extra={"current_location": entry.location or equipment.current_location},
                )
            return self._copy(updated_entry)

    # ---------- 使用与分配 ----------
    def list_usages(
        self,
        project_id: str,
        *,
        status: str | None = None,
        equipment_id: str | None = None,
        keyword: str | None = None,
    ) -> list[EquipmentUsage]:
        with self._lock:
            items = list(self._use(project_id).values())
        if status:
            items = [item for item in items if item.status == status]
        if equipment_id:
            items = [item for item in items if item.equipment_id == equipment_id]
        if keyword:
            items = [
                item
                for item in items
                if _contains(item.code, keyword)
                or _contains(item.equipment_code, keyword)
                or _contains(item.equipment_name, keyword)
                or _contains(item.area, keyword)
                or _contains(item.use_unit, keyword)
                or _contains(item.operator, keyword)
            ]
        return [self._copy(item) for item in reversed(items)]

    def create_usage(self, project_id: str, data: UsageInput) -> EquipmentUsage:
        self._require_wbs(project_id, data.wbs_task_id)
        if data.planned_end_date is not None and data.planned_end_date < data.start_date:
            raise BusinessRuleError(
                "预计结束日期不能早于使用开始日期", details=[{"field": "planned_end_date"}]
            )
        with self._lock:
            bucket = self._use(project_id)
            existing = self._find_by_key(bucket, "idempotency_key", data.idempotency_key)
            if existing is not None:
                return self._copy(existing)
            equipment = self._equipment_or_404(project_id, data.equipment_id)
            self._ensure_assignable(equipment)
            active = self._active_usage(project_id, equipment.id)
            if active is not None:
                raise ConflictError(
                    f"设备已分配给使用任务 {active.code}，同一设备不能同时分配给两个任务"
                )
            task_code, task_name = self._wbs_task(project_id, data.wbs_task_id)
            moment = _now()
            record = EquipmentUsage(
                id=str(uuid4()),
                project_id=project_id,
                code=self._next_code(project_id, "usage"),
                equipment_id=equipment.id,
                equipment_code=equipment.code,
                equipment_name=equipment.name,
                area=data.area,
                wbs_task_id=data.wbs_task_id,
                wbs_task_code=task_code,
                wbs_task_name=task_name,
                use_unit=data.use_unit,
                operator=data.operator,
                start_date=data.start_date,
                planned_end_date=data.planned_end_date,
                status="active",
                note=data.note,
                idempotency_key=data.idempotency_key,
                created_at=moment,
                updated_at=moment,
            )
            bucket[record.id] = record
            self._eq(project_id)[equipment.id] = self._touch_equipment(
                equipment,
                status="in_use",
                action="assign",
                operator=data.operator,
                note=f"分配给 {data.area or '未指定区域'}",
                extra={
                    "current_area": data.area,
                    "wbs_task_id": data.wbs_task_id or equipment.wbs_task_id,
                },
            )
            return self._copy(record)

    def add_workload(
        self, project_id: str, usage_id: str, data: UsageWorkloadInput
    ) -> EquipmentUsage:
        with self._lock:
            bucket = self._use(project_id)
            usage = self._usage_or_404(project_id, usage_id)
            if usage.status != "active":
                raise ConflictError("已归档的使用记录不能再追加工作量")
            hours = data.hours
            shifts = data.shifts
            if hours < 0 or shifts < 0:
                raise BusinessRuleError("工作量不能为负数")
            moment = _aware(data.recorded_at) if data.recorded_at else _now()
            entry = UsageWorkload(
                hours=hours,
                shifts=shifts,
                workload=data.workload,
                recorded_at=moment,
                operator=data.operator,
                note=data.note,
            )
            updated = usage.model_copy(
                update={
                    "workloads": _push(usage.workloads, entry),
                    "total_hours": (usage.total_hours + hours).quantize(Decimal("0.01")),
                    "total_shifts": (usage.total_shifts + shifts).quantize(Decimal("0.01")),
                    "updated_at": _now(),
                }
            )
            bucket[usage_id] = updated
            return self._copy(updated)

    def end_usage(self, project_id: str, usage_id: str, data: UsageEndInput) -> EquipmentUsage:
        with self._lock:
            bucket = self._use(project_id)
            usage = self._usage_or_404(project_id, usage_id)
            if usage.status != "active":
                raise ConflictError("使用记录已结束并归档，不能再修改")
            if data.end_date < usage.start_date:
                raise BusinessRuleError(
                    "实际结束日期不能早于使用开始日期", details=[{"field": "end_date"}]
                )
            moment = _now()
            to_status = "idle"
            event = StatusEvent(
                action="end",
                from_status=usage.status,
                to_status="ended",
                operator=data.operator,
                note=data.note or ("设备停用" if data.suspended else ""),
                created_at=moment,
            )
            updated = usage.model_copy(
                update={
                    "status": "ended",
                    "actual_end_date": data.end_date,
                    "status_events": _push(usage.status_events, event),
                    "updated_at": moment,
                }
            )
            bucket[usage_id] = updated
            equipment = self._equipment_or_404(project_id, usage.equipment_id)
            self._eq(project_id)[equipment.id] = self._touch_equipment(
                equipment,
                status=to_status,
                action="usage_end",
                operator=data.operator,
                note=data.note,
                extra={"current_area": ""},
            )
            return self._copy(updated)

    # ---------- 检查 ----------
    def list_checks(
        self,
        project_id: str,
        *,
        type: str | None = None,
        result: str | None = None,
        equipment_id: str | None = None,
        keyword: str | None = None,
    ) -> list[EquipmentCheck]:
        with self._lock:
            items = list(self._chk(project_id).values())
        if type:
            items = [item for item in items if item.type == type]
        if result:
            items = [item for item in items if item.result == result]
        if equipment_id:
            items = [item for item in items if item.equipment_id == equipment_id]
        if keyword:
            items = [
                item
                for item in items
                if _contains(item.code, keyword)
                or _contains(item.equipment_code, keyword)
                or _contains(item.equipment_name, keyword)
                or _contains(item.inspector, keyword)
                or _contains(item.issue_description, keyword)
            ]
        return [self._copy(item) for item in reversed(items)]

    @staticmethod
    def _check_result(items: list[CheckItem]) -> CheckResult:
        """检查结论规则：存在不合格项即不合格，全部不适用时记为不适用。"""
        results = [item.result for item in items]
        if any(result == "unqualified" for result in results):
            return "unqualified"
        if results and all(result == "not_applicable" for result in results):
            return "not_applicable"
        return "qualified"

    def create_check(self, project_id: str, data: CheckInput) -> EquipmentCheck:
        self._require_safety_inspection(project_id, data.safety_inspection_id)
        self._require_safety_hazard(project_id, data.safety_hazard_id)
        result = self._check_result(data.items)
        if result == "unqualified" and not data.issue_description.strip():
            failed = [item.name for item in data.items if item.result == "unqualified"]
            raise BusinessRuleError(
                "存在不合格检查项时必须记录问题描述",
                details=[{"field": "issue_description", "message": ",".join(failed)}],
            )
        with self._lock:
            bucket = self._chk(project_id)
            existing = self._find_by_key(bucket, "idempotency_key", data.idempotency_key)
            if existing is not None:
                return self._copy(existing)
            equipment = self._equipment_or_404(project_id, data.equipment_id)
            moment = _now()
            checked_at = _aware(data.checked_at) if data.checked_at else moment
            record = EquipmentCheck(
                id=str(uuid4()),
                project_id=project_id,
                code=self._next_code(project_id, "check"),
                equipment_id=equipment.id,
                equipment_code=equipment.code,
                equipment_name=equipment.name,
                type=data.type,
                items=list(data.items),
                result=result,
                inspector=data.inspector,
                checked_at=checked_at,
                opinion=data.opinion,
                issue_description=data.issue_description,
                safety_inspection_id=data.safety_inspection_id,
                safety_hazard_id=data.safety_hazard_id,
                attachments=list(data.attachments),
                idempotency_key=data.idempotency_key,
                created_at=moment,
                updated_at=moment,
            )
            bucket[record.id] = record
            # 计划检查完成后顺延下次检查日期
            for plan_id, plan in list(self._chp(project_id).items()):
                if plan.equipment_id != equipment.id or not plan.active:
                    continue
                if plan.type != data.type:
                    continue
                self._chp(project_id)[plan_id] = plan.model_copy(
                    update={
                        "next_due": checked_at.date() + _days(plan.interval_days),
                        "updated_at": moment,
                    }
                )
            return self._copy(record)

    def convert_check(
        self, project_id: str, check_id: str, data: CheckConvertInput
    ) -> EquipmentCheck:
        with self._lock:
            bucket = self._chk(project_id)
            check = self._check_or_404(project_id, check_id)
            if check.result != "unqualified":
                raise ConflictError("只有不合格的检查记录才能生成故障或维修申请")
            if check.fault_id is not None:
                raise ConflictError("该检查记录已生成故障记录，不能重复生成")
            if check.repair_id is not None:
                raise ConflictError("该检查记录已生成维修申请，不能重复生成")
            equipment = self._equipment_or_404(project_id, check.equipment_id)
            moment = _now()
            description = data.description or check.issue_description or "检查发现设备问题"
            if data.target == "fault":
                fault = Fault(
                    id=str(uuid4()),
                    project_id=project_id,
                    code=self._next_code(project_id, "fault"),
                    equipment_id=equipment.id,
                    equipment_code=equipment.code,
                    equipment_name=equipment.name,
                    type=data.fault_type,
                    description=description,
                    discovered_at=check.checked_at,
                    discoverer=check.inspector,
                    severity=data.severity,
                    impact="",
                    suspended=False,
                    source_check_id=check.id,
                    safety_hazard_id=check.safety_hazard_id,
                    created_at=moment,
                    updated_at=moment,
                )
                self._flt(project_id)[fault.id] = fault
                updated = check.model_copy(update={"fault_id": fault.id, "updated_at": moment})
            else:
                fault = Fault(
                    id=str(uuid4()),
                    project_id=project_id,
                    code=self._next_code(project_id, "fault"),
                    equipment_id=equipment.id,
                    equipment_code=equipment.code,
                    equipment_name=equipment.name,
                    type=data.fault_type,
                    description=description,
                    discovered_at=check.checked_at,
                    discoverer=check.inspector,
                    severity=data.severity,
                    source_check_id=check.id,
                    safety_hazard_id=check.safety_hazard_id,
                    created_at=moment,
                    updated_at=moment,
                )
                repair = Repair(
                    id=str(uuid4()),
                    project_id=project_id,
                    code=self._next_code(project_id, "repair"),
                    fault_id=fault.id,
                    fault_code=fault.code,
                    equipment_id=equipment.id,
                    equipment_code=equipment.code,
                    equipment_name=equipment.name,
                    status="reported",
                    note=data.reporter_note,
                    created_at=moment,
                    updated_at=moment,
                )
                fault = fault.model_copy(update={"repair_ids": [repair.id]})
                self._flt(project_id)[fault.id] = fault
                self._rep(project_id)[repair.id] = repair
                updated = check.model_copy(
                    update={"fault_id": fault.id, "repair_id": repair.id, "updated_at": moment}
                )
            bucket[check_id] = updated
            return self._copy(updated)

    def list_check_plans(self, project_id: str) -> list[CheckPlan]:
        with self._lock:
            items = list(self._chp(project_id).values())
        return [self._copy(item) for item in reversed(items)]

    def create_check_plan(self, project_id: str, data: CheckPlanInput) -> CheckPlan:
        with self._lock:
            bucket = self._chp(project_id)
            existing = self._find_by_key(bucket, "idempotency_key", data.idempotency_key)
            if existing is not None:
                return self._copy(existing)
            equipment = self._equipment_or_404(project_id, data.equipment_id)
            moment = _now()
            record = CheckPlan(
                id=str(uuid4()),
                project_id=project_id,
                code=self._next_code(project_id, "check"),
                equipment_id=equipment.id,
                equipment_code=equipment.code,
                equipment_name=equipment.name,
                type=data.type,
                interval_days=data.interval_days,
                next_due=data.next_due,
                responsible_person=data.responsible_person,
                note=data.note,
                idempotency_key=data.idempotency_key,
                created_at=moment,
                updated_at=moment,
            )
            bucket[record.id] = record
            return self._copy(record)

    # ---------- 保养 ----------
    def list_maintenances(
        self,
        project_id: str,
        *,
        status: str | None = None,
        equipment_id: str | None = None,
        overdue_only: bool = False,
        keyword: str | None = None,
    ) -> list[EquipmentMaintenance]:
        self._sync_overdue(project_id)
        with self._lock:
            items = list(self._mnt(project_id).values())
        if status:
            items = [item for item in items if item.status == status]
        if equipment_id:
            items = [item for item in items if item.equipment_id == equipment_id]
        if overdue_only:
            items = [item for item in items if item.overdue]
        if keyword:
            items = [
                item
                for item in items
                if _contains(item.code, keyword)
                or _contains(item.equipment_code, keyword)
                or _contains(item.equipment_name, keyword)
                or _contains(item.responsible_person, keyword)
                or _contains(item.maintenance_unit, keyword)
            ]
        return [self._copy(item) for item in reversed(items)]

    def _sync_overdue(self, project_id: str) -> None:
        """逾期自动标记：超过计划保养日期仍未开始的保养任务标记为逾期。

        逾期只由时间推进触发，历史逾期状态一旦记录即不再被改回，避免通过修改
        计划日期掩盖历史逾期记录。
        """
        moment = _now()
        with self._lock:
            for item_id, item in list(self._mnt(project_id).items()):
                if item.status not in _OPEN_MAINTENANCE_STATUSES:
                    continue
                if item.overdue:
                    continue
                if moment.date() <= item.planned_date:
                    continue
                event = StatusEvent(
                    action="overdue",
                    from_status=item.status,
                    to_status=item.status,
                    operator="system",
                    note=f"超过计划保养日期 {item.planned_date.isoformat()} 仍未执行",
                    created_at=moment,
                )
                self._mnt(project_id)[item_id] = item.model_copy(
                    update={
                        "overdue": True,
                        "status_events": _push(item.status_events, event),
                        "updated_at": moment,
                    }
                )

    def create_maintenance_plan(
        self, project_id: str, data: MaintenancePlanInput
    ) -> EquipmentMaintenance:
        with self._lock:
            bucket = self._mnt(project_id)
            existing = self._find_by_key(bucket, "idempotency_key", data.idempotency_key)
            if existing is not None:
                return self._copy(existing)
            equipment = self._equipment_or_404(project_id, data.equipment_id)
            if equipment.status == "returned":
                raise ConflictError("设备已退场，不能创建保养计划")
            for item in bucket.values():
                if item.equipment_id != equipment.id:
                    continue
                if item.status not in _OPEN_MAINTENANCE_STATUSES:
                    continue
                raise ConflictError(
                    f"该设备已有未完成的保养任务 {item.code}，不能重复创建冲突的有效保养任务"
                )
            moment = _now()
            record = EquipmentMaintenance(
                id=str(uuid4()),
                project_id=project_id,
                code=self._next_code(project_id, "maintenance"),
                equipment_id=equipment.id,
                equipment_code=equipment.code,
                equipment_name=equipment.name,
                type=data.type,
                interval_days=data.interval_days,
                items=list(data.items),
                planned_date=data.planned_date,
                responsible_person=data.responsible_person,
                maintenance_unit=data.maintenance_unit,
                status="planned",
                note=data.note,
                idempotency_key=data.idempotency_key,
                created_at=moment,
                updated_at=moment,
            )
            bucket[record.id] = record
            return self._copy(record)

    def complete_maintenance(
        self, project_id: str, maintenance_id: str, data: MaintenanceCompleteInput
    ) -> EquipmentMaintenance:
        with self._lock:
            bucket = self._mnt(project_id)
            item = self._maintenance_or_404(project_id, maintenance_id)
            if item.status in ("completed", "cancelled"):
                raise ConflictError("保养任务已结束并归档，不能重复完成")
            if item.status == "failed":
                raise ConflictError("保养任务已标记失败，请创建新的保养任务")
            if data.actual_date < item.planned_date and data.actual_date > _today():
                raise BusinessRuleError(
                    "实际保养日期不能晚于今天", details=[{"field": "actual_date"}]
                )
            equipment = self._equipment_or_404(project_id, item.equipment_id)
            moment = _now()
            to_status: str = "completed" if data.result == "qualified" else "failed"
            event = StatusEvent(
                action="complete" if to_status == "completed" else "fail",
                from_status=item.status,
                to_status=to_status,
                operator=data.performer,
                note=data.note,
                created_at=moment,
            )
            next_date = data.next_planned_date
            if next_date is None and data.result == "qualified":
                next_date = data.actual_date + _days(item.interval_days)
            fault_id: str | None = None
            if data.fault_found and data.result == "failed":
                fault = Fault(
                    id=str(uuid4()),
                    project_id=project_id,
                    code=self._next_code(project_id, "fault"),
                    equipment_id=equipment.id,
                    equipment_code=equipment.code,
                    equipment_name=equipment.name,
                    type="mechanical",
                    description=f"保养（{item.code}）发现设备故障",
                    discovered_at=moment,
                    discoverer=data.performer,
                    severity="major",
                    suspended=True,
                    created_at=moment,
                    updated_at=moment,
                )
                self._flt(project_id)[fault.id] = fault
                fault_id = fault.id
            updated = item.model_copy(
                update={
                    "status": to_status,
                    "actual_date": data.actual_date,
                    "content": data.content,
                    "maintenance_unit": data.maintenance_unit or item.maintenance_unit,
                    "result": data.result,
                    "cost": data.cost,
                    "items": list(data.items) if data.items is not None else list(item.items),
                    "next_planned_date": next_date,
                    "fault_id": fault_id,
                    "attachments": _push(item.attachments, *data.attachments),
                    "status_events": _push(item.status_events, event),
                    "updated_at": moment,
                }
            )
            bucket[maintenance_id] = updated
            if data.cost > 0:
                self._add_cost(
                    project_id,
                    equipment=equipment,
                    category="maintenance",
                    amount=data.cost,
                    occurred_on=data.actual_date,
                    source_id=item.id,
                    source_kind="maintenance",
                    description=f"保养费用 {item.code}",
                    unit_name=data.maintenance_unit,
                )
            target_status = "idle"
            if data.fault_found and data.result == "failed":
                target_status = "fault"
            self._eq(project_id)[equipment.id] = self._touch_equipment(
                equipment,
                status=target_status,
                action="maintenance_done",
                operator=data.performer,
                note=f"保养任务 {item.code} {to_status}",
            )
            return self._copy(updated)

    def cancel_maintenance(
        self, project_id: str, maintenance_id: str, data: StatusActionInput
    ) -> EquipmentMaintenance:
        with self._lock:
            bucket = self._mnt(project_id)
            item = self._maintenance_or_404(project_id, maintenance_id)
            self._transition(_MAINTENANCE_TRANSITIONS, item.status, "cancelled", "保养任务状态")
            moment = _now()
            event = StatusEvent(
                action="cancel",
                from_status=item.status,
                to_status="cancelled",
                operator=data.operator,
                note=data.note,
                created_at=moment,
            )
            updated = item.model_copy(
                update={
                    "status": "cancelled",
                    "status_events": _push(item.status_events, event),
                    "updated_at": moment,
                }
            )
            bucket[maintenance_id] = updated
            return self._copy(updated)

    # ---------- 故障与维修 ----------
    def list_faults(
        self,
        project_id: str,
        *,
        severity: str | None = None,
        type: str | None = None,
        equipment_id: str | None = None,
        keyword: str | None = None,
    ) -> list[Fault]:
        with self._lock:
            items = list(self._flt(project_id).values())
        if severity:
            items = [item for item in items if item.severity == severity]
        if type:
            items = [item for item in items if item.type == type]
        if equipment_id:
            items = [item for item in items if item.equipment_id == equipment_id]
        if keyword:
            items = [
                item
                for item in items
                if _contains(item.code, keyword)
                or _contains(item.equipment_code, keyword)
                or _contains(item.equipment_name, keyword)
                or _contains(item.description, keyword)
            ]
        return [self._copy(item) for item in reversed(items)]

    def create_fault(self, project_id: str, data: FaultInput) -> Fault:
        self._require_safety_hazard(project_id, data.safety_hazard_id)
        with self._lock:
            bucket = self._flt(project_id)
            existing = self._find_by_key(bucket, "idempotency_key", data.idempotency_key)
            if existing is not None:
                return self._copy(existing)
            equipment = self._equipment_or_404(project_id, data.equipment_id)
            if equipment.status == "returned":
                raise ConflictError("设备已退场，不能登记故障")
            if equipment.status == "disabled":
                raise ConflictError("设备已停用，不能登记故障")
            if data.source_check_id is not None:
                check = self._check_or_404(project_id, data.source_check_id)
                if check.fault_id is not None:
                    raise ConflictError("该检查记录已生成故障记录，不能重复生成")
            moment = _now()
            discovered_at = _aware(data.discovered_at) if data.discovered_at else moment
            record = Fault(
                id=str(uuid4()),
                project_id=project_id,
                code=self._next_code(project_id, "fault"),
                equipment_id=equipment.id,
                equipment_code=equipment.code,
                equipment_name=equipment.name,
                type=data.type,
                description=data.description,
                discovered_at=discovered_at,
                discoverer=data.discoverer,
                severity=data.severity,
                impact=data.impact,
                safety_risk=data.safety_risk,
                suspended=data.suspend_equipment,
                source_check_id=data.source_check_id,
                safety_hazard_id=data.safety_hazard_id,
                attachments=list(data.attachments),
                idempotency_key=data.idempotency_key,
                created_at=moment,
                updated_at=moment,
            )
            bucket[record.id] = record
            if data.source_check_id is not None:
                check = self._chk(project_id)[data.source_check_id]
                self._chk(project_id)[check.id] = check.model_copy(
                    update={"fault_id": record.id, "updated_at": moment}
                )
            if data.suspend_equipment:
                # 故障停用：结束当前使用分配后置为故障状态
                active = self._active_usage(project_id, equipment.id)
                if active is not None:
                    event = StatusEvent(
                        action="suspend_by_fault",
                        from_status=active.status,
                        to_status="ended",
                        operator=data.discoverer,
                        note=f"故障停用 {record.code}",
                        created_at=moment,
                    )
                    self._use(project_id)[active.id] = active.model_copy(
                        update={
                            "status": "ended",
                            "actual_end_date": moment.date(),
                            "status_events": _push(active.status_events, event),
                            "updated_at": moment,
                        }
                    )
                if equipment.status in ("idle", "in_use"):
                    self._eq(project_id)[equipment.id] = self._touch_equipment(
                        equipment,
                        status="fault",
                        action="fault_reported",
                        operator=data.discoverer,
                        note=data.description[:200],
                        extra={"current_area": ""},
                    )
            return self._copy(record)

    def list_repairs(
        self,
        project_id: str,
        *,
        status: str | None = None,
        equipment_id: str | None = None,
        keyword: str | None = None,
    ) -> list[Repair]:
        with self._lock:
            items = list(self._rep(project_id).values())
        if status:
            items = [item for item in items if item.status == status]
        if equipment_id:
            items = [item for item in items if item.equipment_id == equipment_id]
        if keyword:
            items = [
                item
                for item in items
                if _contains(item.code, keyword)
                or _contains(item.fault_code, keyword)
                or _contains(item.equipment_code, keyword)
                or _contains(item.equipment_name, keyword)
                or _contains(item.repair_unit, keyword)
                or _contains(item.content, keyword)
            ]
        return [self._copy(item) for item in reversed(items)]

    def create_repair(self, project_id: str, data: RepairInput) -> Repair:
        with self._lock:
            bucket = self._rep(project_id)
            existing = self._find_by_key(bucket, "idempotency_key", data.idempotency_key)
            if existing is not None:
                return self._copy(existing)
            fault = self._fault_or_404(project_id, data.fault_id)
            for item in bucket.values():
                if item.fault_id == fault.id and item.status in _OPEN_REPAIR_STATUSES:
                    raise ConflictError(f"该故障已有未结束的维修单 {item.code}")
            moment = _now()
            record = Repair(
                id=str(uuid4()),
                project_id=project_id,
                code=self._next_code(project_id, "repair"),
                fault_id=fault.id,
                fault_code=fault.code,
                equipment_id=fault.equipment_id,
                equipment_code=fault.equipment_code,
                equipment_name=fault.equipment_name,
                status="reported",
                repair_unit=data.repair_unit,
                note=data.note,
                idempotency_key=data.idempotency_key,
                created_at=moment,
                updated_at=moment,
            )
            bucket[record.id] = record
            self._flt(project_id)[fault.id] = fault.model_copy(
                update={"repair_ids": _push(fault.repair_ids, record.id), "updated_at": moment}
            )
            return self._copy(record)

    def _touch_repair(
        self,
        repair: Repair,
        *,
        to_status: str,
        action: str,
        operator: str,
        note: str,
        extra: dict[str, Any] | None = None,
    ) -> Repair:
        self._transition(_REPAIR_TRANSITIONS, repair.status, to_status, "维修单状态")
        moment = _now()
        event = StatusEvent(
            action=action,
            from_status=repair.status,
            to_status=to_status,
            operator=operator,
            note=note,
            created_at=moment,
        )
        changes: dict[str, Any] = {
            "status": to_status,
            "status_events": _push(repair.status_events, event),
            "updated_at": moment,
        }
        if extra:
            changes.update(extra)
        return repair.model_copy(update=changes)

    def assign_repair(self, project_id: str, repair_id: str, data: RepairAssignInput) -> Repair:
        with self._lock:
            bucket = self._rep(project_id)
            repair = self._repair_or_404(project_id, repair_id)
            if repair.status == "reported":
                target = "assigned"
            elif repair.status == "returned":
                # 退回后重新指派：保持退回状态并更新维修单位，随后仍须经 start 进入维修中。
                target = "returned"
            else:
                raise ConflictError(f"维修单当前状态 {repair.status} 不能指派维修单位")
            updated = self._touch_repair(
                repair,
                to_status=target,
                action="assign",
                operator=data.operator,
                note=data.note or f"指派 {data.repair_unit}",
                extra={"repair_unit": data.repair_unit, "repairer": data.repairer},
            )
            bucket[repair_id] = updated
            return self._copy(updated)

    def start_repair(self, project_id: str, repair_id: str, data: RepairStartInput) -> Repair:
        with self._lock:
            bucket = self._rep(project_id)
            repair = self._repair_or_404(project_id, repair_id)
            if repair.status not in ("assigned", "returned"):
                raise ConflictError("只有已指派或已退回的维修单才能开始维修")
            equipment = self._equipment_or_404(project_id, repair.equipment_id)
            moment = _now()
            started_at = _aware(data.started_at) if data.started_at else moment
            updated = self._touch_repair(
                repair,
                to_status="repairing",
                action="start",
                operator=data.operator or data.repairer,
                note=data.note,
                extra={
                    "started_at": started_at,
                    "repairer": data.repairer or repair.repairer,
                },
            )
            bucket[repair_id] = updated
            if equipment.status in ("fault", "idle"):
                self._eq(project_id)[equipment.id] = self._touch_equipment(
                    equipment,
                    status="maintenance",
                    action="repair_start",
                    operator=data.operator or data.repairer,
                    note=f"维修单 {repair.code} 开始维修",
                )
            return self._copy(updated)

    def finish_repair(self, project_id: str, repair_id: str, data: RepairFinishInput) -> Repair:
        self._require_material_parts(project_id, data.parts)
        with self._lock:
            bucket = self._rep(project_id)
            repair = self._repair_or_404(project_id, repair_id)
            if repair.status != "repairing":
                raise ConflictError("只有维修中的维修单才能提交维修完成")
            equipment = self._equipment_or_404(project_id, repair.equipment_id)
            moment = _now()
            ended_at = _aware(data.ended_at) if data.ended_at else moment
            if repair.started_at is not None and ended_at < repair.started_at:
                raise BusinessRuleError(
                    "维修结束时间不能早于开始时间", details=[{"field": "ended_at"}]
                )
            total_cost = data.cost
            if data.labor_cost > 0 or data.parts_cost > 0:
                total_cost = (data.labor_cost + data.parts_cost).quantize(Decimal("0.01"))
            updated = self._touch_repair(
                repair,
                to_status="pending_acceptance",
                action="finish",
                operator=data.operator,
                note=data.note or "维修完成，等待验收",
                extra={
                    "ended_at": ended_at,
                    "content": data.content,
                    "parts": list(data.parts),
                    "cost": total_cost,
                    "labor_cost": data.labor_cost,
                    "parts_cost": data.parts_cost,
                    "result": data.result,
                    "attachments": _push(repair.attachments, *data.attachments),
                },
            )
            bucket[repair_id] = updated
            if total_cost > 0:
                self._add_cost(
                    project_id,
                    equipment=equipment,
                    category="repair",
                    amount=total_cost,
                    occurred_on=ended_at.date(),
                    source_id=repair.id,
                    source_kind="repair",
                    description=f"维修费用 {repair.code}",
                    unit_name=repair.repair_unit,
                )
            return self._copy(updated)

    def _require_material_parts(self, project_id: str, parts: list[PartUsage]) -> None:
        for part in parts:
            self._require_material(project_id, part.material_id)

    def accept_repair(self, project_id: str, repair_id: str, data: RepairAcceptInput) -> Repair:
        with self._lock:
            bucket = self._rep(project_id)
            repair = self._repair_or_404(project_id, repair_id)
            if repair.status != "pending_acceptance":
                raise ConflictError("只有待验收的维修单才能验收")
            if data.result == "rejected" and not data.reason.strip():
                raise BusinessRuleError("验收不通过必须记录原因", details=[{"field": "reason"}])
            equipment = self._equipment_or_404(project_id, repair.equipment_id)
            moment = _now()
            accepted_at = _aware(data.accepted_at) if data.accepted_at else moment
            if data.result == "passed":
                updated = self._touch_repair(
                    repair,
                    to_status="completed",
                    action="accept_passed",
                    operator=data.acceptor,
                    note=data.opinion,
                    extra={
                        "acceptance_result": "passed",
                        "acceptor": data.acceptor,
                        "acceptance_opinion": data.opinion,
                        "accepted_at": accepted_at,
                        "restore_requested": data.restore_equipment,
                    },
                )
                bucket[repair_id] = updated
                if data.restore_equipment and equipment.status == "maintenance":
                    self._eq(project_id)[equipment.id] = self._touch_equipment(
                        equipment,
                        status="idle",
                        action="restore_after_repair",
                        operator=data.acceptor,
                        note=f"维修验收通过 {repair.code}",
                    )
                return self._copy(updated)
            updated = self._touch_repair(
                repair,
                to_status="returned",
                action="accept_rejected",
                operator=data.acceptor,
                note=data.reason,
                extra={
                    "acceptance_result": "rejected",
                    "acceptor": data.acceptor,
                    "acceptance_opinion": data.opinion,
                    "acceptance_reason": data.reason,
                    "accepted_at": accepted_at,
                },
            )
            bucket[repair_id] = updated
            return self._copy(updated)

    def cancel_repair(self, project_id: str, repair_id: str, data: StatusActionInput) -> Repair:
        with self._lock:
            bucket = self._rep(project_id)
            repair = self._repair_or_404(project_id, repair_id)
            updated = self._touch_repair(
                repair,
                to_status="cancelled",
                action="cancel",
                operator=data.operator,
                note=data.note,
            )
            bucket[repair_id] = updated
            return self._copy(updated)

    # ---------- 调拨 ----------
    def list_transfers(
        self, project_id: str, *, status: str | None = None, equipment_id: str | None = None
    ) -> list[EquipmentTransfer]:
        with self._lock:
            items = list(self._trf(project_id).values())
        if status:
            items = [item for item in items if item.status == status]
        if equipment_id:
            items = [item for item in items if item.equipment_id == equipment_id]
        return [self._copy(item) for item in reversed(items)]

    def create_transfer(self, project_id: str, data: TransferInput) -> EquipmentTransfer:
        if data.to_project_id == project_id:
            raise BusinessRuleError(
                "调拨目标项目不能与调出项目相同", details=[{"field": "to_project_id"}]
            )
        with self._lock:
            bucket = self._trf(project_id)
            existing = self._find_by_key(bucket, "idempotency_key", data.idempotency_key)
            if existing is not None:
                return self._copy(existing)
            equipment = self._equipment_or_404(project_id, data.equipment_id)
            if self._active_usage(project_id, equipment.id) is not None:
                raise ConflictError("设备存在未结束的使用任务，不能调拨")
            if self._open_repairs(project_id, equipment.id):
                raise ConflictError("设备存在未完成的维修单，不能调拨")
            if equipment.status in ("returned", "disabled"):
                raise ConflictError("已退场或停用的设备不能调拨")
            for item in bucket.values():
                if item.equipment_id == equipment.id and item.status == "pending":
                    raise ConflictError(f"该设备已有待接收的调拨记录 {item.code}")
            moment = _now()
            record = EquipmentTransfer(
                id=str(uuid4()),
                project_id=project_id,
                code=self._next_code(project_id, "transfer"),
                equipment_id=equipment.id,
                equipment_code=equipment.code,
                equipment_name=equipment.name,
                from_project_id=project_id,
                to_project_id=data.to_project_id,
                reason=data.reason,
                transfer_date=data.transfer_date,
                from_responsible=data.from_responsible,
                to_responsible=data.to_responsible,
                status="pending",
                note=data.note,
                idempotency_key=data.idempotency_key,
                created_at=moment,
                updated_at=moment,
            )
            bucket[record.id] = record
            return self._copy(record)

    def accept_transfer(
        self, project_id: str, transfer_id: str, data: TransferAcceptInput
    ) -> EquipmentTransfer:
        with self._lock:
            bucket = self._trf(project_id)
            transfer = self._transfer_or_404(project_id, transfer_id)
            if transfer.status != "pending":
                raise ConflictError("该调拨记录已处理，不能重复接收")
            moment = _now()
            to_status = "accepted" if data.result == "passed" else "rejected"
            event = StatusEvent(
                action="accept" if data.result == "passed" else "reject",
                from_status=transfer.status,
                to_status=to_status,
                operator=data.acceptor,
                note=data.opinion,
                created_at=moment,
            )
            updated = transfer.model_copy(
                update={
                    "status": to_status,
                    "acceptance_result": data.result,
                    "acceptor": data.acceptor,
                    "acceptance_opinion": data.opinion,
                    "accepted_at": _aware(data.accepted_at) if data.accepted_at else moment,
                    "status_events": _push(transfer.status_events, event),
                    "updated_at": moment,
                }
            )
            bucket[transfer_id] = updated
            if data.result == "passed":
                equipment = self._equipment_or_404(project_id, transfer.equipment_id)
                self._eq(project_id)[equipment.id] = self._touch_equipment(
                    equipment,
                    status=equipment.status,
                    action="transfer_out",
                    operator=data.acceptor,
                    note=f"调拨至项目 {transfer.to_project_id}",
                    extra={
                        "responsible_person": transfer.to_responsible
                        or equipment.responsible_person,
                        "current_area": "",
                    },
                )
            return self._copy(updated)

    # ---------- 退场 ----------
    def list_exits(
        self, project_id: str, *, status: str | None = None, equipment_id: str | None = None
    ) -> list[EquipmentExit]:
        with self._lock:
            items = list(self._ext(project_id).values())
        if status:
            items = [item for item in items if item.status == status]
        if equipment_id:
            items = [item for item in items if item.equipment_id == equipment_id]
        return [self._copy(item) for item in reversed(items)]

    def create_exit(self, project_id: str, data: ExitInput) -> EquipmentExit:
        with self._lock:
            bucket = self._ext(project_id)
            existing = self._find_by_key(bucket, "idempotency_key", data.idempotency_key)
            if existing is not None:
                return self._copy(existing)
            equipment = self._equipment_or_404(project_id, data.equipment_id)
            if equipment.status == "returned":
                raise ConflictError("设备已退场，不能重复申请退场")
            if equipment.status == "disabled":
                raise ConflictError("设备已停用，不能申请退场")
            blockers: list[str] = []
            if self._active_usage(project_id, equipment.id) is not None:
                blockers.append("存在未结束的使用任务")
            if self._open_repairs(project_id, equipment.id):
                blockers.append("存在未完成的维修单")
            if self._open_maintenances(project_id, equipment.id):
                blockers.append("存在未完成的保养任务")
            if blockers and not data.force_close_pending:
                raise ConflictError("退场前置条件未满足：" + "；".join(blockers))
            if blockers and not data.pending_note.strip():
                raise BusinessRuleError(
                    "要求强制处理未完成业务时必须说明处理方式",
                    details=[{"field": "pending_note", "message": "；".join(blockers)}],
                )
            moment = _now()
            record = EquipmentExit(
                id=str(uuid4()),
                project_id=project_id,
                code=self._next_code(project_id, "exit"),
                equipment_id=equipment.id,
                equipment_code=equipment.code,
                equipment_name=equipment.name,
                reason=data.reason,
                exit_date=data.exit_date,
                responsible_person=data.responsible_person,
                items=list(data.items),
                force_closed=bool(blockers),
                pending_note=data.pending_note,
                attachments=list(data.attachments),
                note=data.note,
                idempotency_key=data.idempotency_key,
                created_at=moment,
                updated_at=moment,
            )
            bucket[record.id] = record
            return self._copy(record)

    def accept_exit(self, project_id: str, exit_id: str, data: ExitAcceptInput) -> EquipmentExit:
        with self._lock:
            bucket = self._ext(project_id)
            record = self._exit_or_404(project_id, exit_id)
            if record.status != "pending":
                raise ConflictError("该退场记录已处理，不能重复验收")
            if data.result == "rejected" and not data.reason.strip():
                raise BusinessRuleError("退场验收不通过必须记录原因", details=[{"field": "reason"}])
            equipment = self._equipment_or_404(project_id, record.equipment_id)
            moment = _now()
            items = list(data.items) if data.items is not None else list(record.items)
            if data.result == "passed":
                if self._active_usage(project_id, equipment.id) is not None:
                    raise ConflictError("设备存在未结束的使用任务，不能退场")
                to_status = "approved"
                updated_equipment = self._touch_equipment(
                    equipment,
                    status="returned",
                    action="exit",
                    operator=data.acceptor,
                    note=record.reason,
                    extra={"current_area": "", "current_location": ""},
                )
                self._eq(project_id)[equipment.id] = updated_equipment
            else:
                to_status = "rejected"
            event = StatusEvent(
                action="approve" if data.result == "passed" else "reject",
                from_status=record.status,
                to_status=to_status,
                operator=data.acceptor,
                note=data.opinion or data.reason,
                created_at=moment,
            )
            updated = record.model_copy(
                update={
                    "status": to_status,
                    "result": data.result,
                    "acceptor": data.acceptor,
                    "opinion": data.opinion,
                    "reject_reason": data.reason,
                    "accepted_at": _aware(data.accepted_at) if data.accepted_at else moment,
                    "items": items,
                    "status_events": _push(record.status_events, event),
                    "updated_at": moment,
                }
            )
            bucket[exit_id] = updated
            return self._copy(updated)

    # ---------- 费用 ----------
    def list_costs(
        self,
        project_id: str,
        *,
        category: str | None = None,
        equipment_id: str | None = None,
        month: str | None = None,
    ) -> list[EquipmentCost]:
        if month is not None and not _MONTH_PATTERN.match(month):
            raise BusinessRuleError("统计月份格式应为 YYYY-MM")
        with self._lock:
            items = list(self._cst(project_id).values())
        if category:
            items = [item for item in items if item.category == category]
        if equipment_id:
            items = [item for item in items if item.equipment_id == equipment_id]
        if month:
            items = [item for item in items if item.occurred_on.strftime("%Y-%m") == month]
        items.sort(key=lambda item: (item.occurred_on, item.created_at), reverse=True)
        return [self._copy(item) for item in items]

    def create_cost(self, project_id: str, data: CostInput) -> EquipmentCost:
        if data.amount <= 0:
            raise BusinessRuleError("费用金额必须大于 0", details=[{"field": "amount"}])
        with self._lock:
            bucket = self._cst(project_id)
            existing = self._find_by_key(bucket, "idempotency_key", data.idempotency_key)
            if existing is not None:
                return self._copy(existing)
            equipment = self._equipment_or_404(project_id, data.equipment_id)
            moment = _now()
            record = EquipmentCost(
                id=str(uuid4()),
                project_id=project_id,
                code=self._next_code(project_id, "cost"),
                equipment_id=equipment.id,
                equipment_code=equipment.code,
                equipment_name=equipment.name,
                category=data.category,
                amount=data.amount,
                occurred_on=data.occurred_on,
                source_id=data.source_id,
                source_kind=data.source_kind,
                description=data.description,
                unit_name=data.unit_name,
                idempotency_key=data.idempotency_key,
                created_at=moment,
                updated_at=moment,
            )
            bucket[record.id] = record
            return self._copy(record)

    # ---------- 总览、统计、预警与档案 ----------
    def _snapshot(self, project_id: str) -> dict[str, list[Any]]:
        """锁内一次性取全量副本，锁外只读计算，避免统计期间阻塞写入。"""
        with self._lock:
            return {
                "equipment": [self._copy(item) for item in self._eq(project_id).values()],
                "entries": [self._copy(item) for item in self._ent(project_id).values()],
                "usages": [self._copy(item) for item in self._use(project_id).values()],
                "checks": [self._copy(item) for item in self._chk(project_id).values()],
                "plans": [self._copy(item) for item in self._chp(project_id).values()],
                "maintenances": [self._copy(item) for item in self._mnt(project_id).values()],
                "faults": [self._copy(item) for item in self._flt(project_id).values()],
                "repairs": [self._copy(item) for item in self._rep(project_id).values()],
                "transfers": [self._copy(item) for item in self._trf(project_id).values()],
                "exits": [self._copy(item) for item in self._ext(project_id).values()],
                "costs": [self._copy(item) for item in self._cst(project_id).values()],
            }

    def _warnings_of(self, project_id: str, data: dict[str, list[Any]]) -> list[EquipmentWarning]:
        """预警计算：每条预警都带设备、来源记录、触发规则与触发值，可逐条追溯。"""
        today = _today()
        equipment: list[Equipment] = data["equipment"]
        eq_index = {item.id: item for item in equipment}
        warnings: list[EquipmentWarning] = []

        def base(record: Equipment) -> dict[str, Any]:
            return {
                "equipment_id": record.id,
                "equipment_code": record.code,
                "equipment_name": record.name,
            }

        for item in data["maintenances"]:
            record = eq_index.get(item.equipment_id)
            if record is None or item.status not in _OPEN_MAINTENANCE_STATUSES:
                continue
            if today <= item.planned_date:
                continue
            overdue_days = (today - item.planned_date).days
            warnings.append(
                EquipmentWarning(
                    type="maintenance_overdue",
                    label="保养逾期",
                    source_kind="maintenance",
                    source_id=item.id,
                    source_code=item.code,
                    rule="计划保养日期早于今天且保养任务未完成",
                    trigger=f"计划保养日期 {item.planned_date.isoformat()}",
                    due_date=item.planned_date,
                    overdue_days=overdue_days,
                    severity="critical" if overdue_days > 7 else "warning",
                    **base(record),
                )
            )

        for plan in data["plans"]:
            record = eq_index.get(plan.equipment_id)
            if record is None or not plan.active:
                continue
            if today <= plan.next_due:
                continue
            overdue_days = (today - plan.next_due).days
            warnings.append(
                EquipmentWarning(
                    type="inspection_overdue",
                    label="检查逾期",
                    source_kind="check_plan",
                    source_id=plan.id,
                    source_code=plan.code,
                    rule="检查计划的下次检查日期早于今天",
                    trigger=f"下次检查日期 {plan.next_due.isoformat()}",
                    due_date=plan.next_due,
                    overdue_days=overdue_days,
                    severity="warning",
                    **base(record),
                )
            )

        for fault in data["faults"]:
            record = eq_index.get(fault.equipment_id)
            if record is None:
                continue
            open_repair = any(
                item.fault_id == fault.id and item.status in _OPEN_REPAIR_STATUSES
                for item in data["repairs"]
            )
            if not open_repair and record.status != "fault":
                continue
            warnings.append(
                EquipmentWarning(
                    type="fault",
                    label="设备故障",
                    source_kind="fault",
                    source_id=fault.id,
                    source_code=fault.code,
                    rule="故障未通过维修验收闭环或设备仍处于故障状态",
                    trigger=f"故障严重程度 {fault.severity}",
                    due_date=fault.discovered_at.date(),
                    severity="critical" if fault.severity == "critical" else "warning",
                    **base(record),
                )
            )

        for repair in data["repairs"]:
            record = eq_index.get(repair.equipment_id)
            if record is None or repair.status != "pending_acceptance":
                continue
            if repair.ended_at is None:
                continue
            overdue_days = (today - repair.ended_at.date()).days
            if overdue_days <= 7:
                continue
            warnings.append(
                EquipmentWarning(
                    type="repair_overdue",
                    label="维修验收超期",
                    source_kind="repair",
                    source_id=repair.id,
                    source_code=repair.code,
                    rule="维修完成提交验收超过 7 天仍未完成验收",
                    trigger=f"维修完成时间 {repair.ended_at.isoformat()}",
                    due_date=repair.ended_at.date(),
                    overdue_days=overdue_days,
                    severity="warning",
                    **base(record),
                )
            )

        active_usage = {
            item.equipment_id for item in data["usages"] if item.status in _ACTIVE_USAGE_STATUSES
        }
        last_used: dict[str, date] = {}
        for usage in data["usages"]:
            day = usage.actual_end_date or usage.start_date
            if day > last_used.get(usage.equipment_id, date.min):
                last_used[usage.equipment_id] = day
        for record in equipment:
            if record.status != "idle" or record.id in active_usage:
                continue
            reference = last_used.get(record.id)
            if reference is None:
                entry_days = [
                    item.entry_date for item in data["entries"] if item.equipment_id == record.id
                ]
                reference = max(entry_days) if entry_days else record.created_at.date()
            idle_days = (today - reference).days
            if idle_days < 30:
                continue
            warnings.append(
                EquipmentWarning(
                    type="idle",
                    label="设备闲置",
                    source_kind="equipment",
                    source_id=record.id,
                    source_code=record.code,
                    rule="闲置设备连续 30 天没有新的使用记录",
                    trigger=f"最近使用/进场日期 {reference.isoformat()}",
                    due_date=reference,
                    overdue_days=idle_days,
                    severity="info",
                    **base(record),
                )
            )

        order = {"critical": 0, "warning": 1, "info": 2}
        warnings.sort(
            key=lambda item: (order[item.severity], -item.overdue_days, item.equipment_code)
        )
        return warnings

    def warnings(self, project_id: str) -> list[EquipmentWarning]:
        self._sync_overdue(project_id)
        return self._warnings_of(project_id, self._snapshot(project_id))

    def _category_counts(
        self, project_id: str, records: list[Equipment], name_of: Any
    ) -> list[CategoryCount]:
        counts: dict[str, int] = {}
        for record in records:
            counts[record.category] = counts.get(record.category, 0) + 1
        return [
            CategoryCount(key=key, label=name_of(key), count=value)
            for key, value in sorted(counts.items())
        ]

    def _overview_of(self, project_id: str, data: dict[str, list[Any]]) -> EquipmentOverview:
        equipment: list[Equipment] = data["equipment"]
        today = _today()
        by_status = {key: 0 for key in _EQUIPMENT_TRANSITIONS}
        for record in equipment:
            by_status[record.status] = by_status.get(record.status, 0) + 1
        on_site = sum(1 for record in equipment if record.status != "returned")
        open_maintenances = [
            item for item in data["maintenances"] if item.status in _OPEN_MAINTENANCE_STATUSES
        ]
        overdue_maintenances = [item for item in open_maintenances if item.planned_date < today]
        pending_repairs = [item for item in data["repairs"] if item.status in _OPEN_REPAIR_STATUSES]
        completed_repairs = [item for item in data["repairs"] if item.status == "completed"]
        repair_cost = sum(
            (
                item.cost
                for item in data["repairs"]
                if item.status in ("pending_acceptance", "completed")
            ),
            Decimal("0"),
        )
        maintenance_cost = sum(
            (item.cost for item in data["maintenances"] if item.status == "completed"),
            Decimal("0"),
        )
        lease_cost = sum(
            (item.amount for item in data["costs"] if item.category == "lease"), Decimal("0")
        )
        total_cost = sum((item.amount for item in data["costs"]), Decimal("0"))
        return EquipmentOverview(
            total=len(equipment),
            on_site=on_site,
            returned=by_status.get("returned", 0),
            pending_acceptance=by_status.get("pending_acceptance", 0),
            in_use=by_status.get("in_use", 0),
            idle=by_status.get("idle", 0),
            fault=by_status.get("fault", 0),
            maintenance=by_status.get("maintenance", 0),
            disabled=by_status.get("disabled", 0),
            maintenance_due=len(open_maintenances),
            maintenance_overdue=len(overdue_maintenances),
            pending_repair=len(pending_repairs),
            utilization_rate=_rate(by_status.get("in_use", 0), on_site),
            fault_rate=_rate(by_status.get("fault", 0), on_site),
            repair_count=len(completed_repairs),
            repair_cost=repair_cost.quantize(Decimal("0.01")),
            maintenance_cost=maintenance_cost.quantize(Decimal("0.01")),
            lease_cost=lease_cost.quantize(Decimal("0.01")),
            total_cost=total_cost.quantize(Decimal("0.01")),
            by_status=by_status,
            by_category=self._category_counts(
                project_id, equipment, lambda key: self._category_name(project_id, key)
            ),
            as_of=today,
        )

    def overview(self, project_id: str) -> EquipmentOverview:
        self._sync_overdue(project_id)
        return self._overview_of(project_id, self._snapshot(project_id))

    def statistics(self, project_id: str, *, month: str | None = None) -> EquipmentStatistics:
        if month is not None and not _MONTH_PATTERN.match(month):
            raise BusinessRuleError("统计月份格式应为 YYYY-MM")
        self._sync_overdue(project_id)
        data = self._snapshot(project_id)
        equipment: list[Equipment] = data["equipment"]
        costs: list[EquipmentCost] = data["costs"]
        repairs: list[Repair] = data["repairs"]
        name_of = lambda key: self._category_name(project_id, key)  # noqa: E731

        by_status = [
            CategoryCount(key=key, label=key, count=value)
            for key, value in self._overview_of(project_id, data).by_status.items()
        ]
        source_labels = {"owned": "自有", "leased": "租赁", "subcontractor": "分包单位提供"}
        by_source = [
            CategoryCount(
                key=key,
                label=label,
                count=sum(1 for record in equipment if record.source == key),
            )
            for key, label in source_labels.items()
        ]

        anchor = _today()
        if month:
            year, month_no = (int(part) for part in month.split("-"))
            anchor = date(year, month_no, 1)
        month_keys = _month_range(anchor)

        entries: list[EquipmentEntry] = data["entries"]
        exits: list[EquipmentExit] = data["exits"]
        usages: list[EquipmentUsage] = data["usages"]
        monthly_trend = [
            MonthTrend(
                month=key,
                entries=sum(1 for item in entries if item.entry_date.strftime("%Y-%m") == key),
                exits=sum(
                    1
                    for item in exits
                    if item.status == "approved" and item.exit_date.strftime("%Y-%m") == key
                ),
                in_use=sum(
                    1
                    for item in usages
                    if item.start_date.strftime("%Y-%m") <= key
                    and (
                        item.actual_end_date is None
                        or item.actual_end_date.strftime("%Y-%m") >= key
                    )
                ),
            )
            for key in month_keys
        ]

        cost_labels = {
            "lease": "租赁费用",
            "repair": "维修费用",
            "maintenance": "保养费用",
            "usage": "使用费用",
            "other": "其他费用",
        }
        category_totals: dict[str, Decimal] = {key: Decimal("0") for key in cost_labels}
        for item in costs:
            category_totals[item.category] = (
                category_totals.get(item.category, Decimal("0")) + item.amount
            )
        by_category_cost = [
            CostCategoryStat(
                key=key, label=label, amount=category_totals[key].quantize(Decimal("0.01"))
            )
            for key, label in cost_labels.items()
        ]

        month_totals: dict[str, Decimal] = {key: Decimal("0") for key in month_keys}
        for item in costs:
            key = item.occurred_on.strftime("%Y-%m")
            if key in month_totals:
                month_totals[key] += item.amount
        by_month_cost = [
            MonthCostStat(month=key, amount=month_totals[key].quantize(Decimal("0.01")))
            for key in month_keys
        ]

        by_source_cost = []
        for key, label in source_labels.items():
            owned = {record.id for record in equipment if record.source == key}
            amount = sum(
                (item.amount for item in costs if item.equipment_id in owned), Decimal("0")
            )
            by_source_cost.append(
                SourceCostStat(
                    key=key,
                    label=label,
                    equipment_count=len(owned),
                    amount=amount.quantize(Decimal("0.01")),
                )
            )

        by_equipment: list[EquipmentCostStat] = []
        for record in sorted(equipment, key=lambda item: item.code):
            own_costs = [item for item in costs if item.equipment_id == record.id]
            sums: dict[str, Decimal] = {}
            for item in own_costs:
                sums[item.category] = sums.get(item.category, Decimal("0")) + item.amount
            total = sum(sums.values(), Decimal("0"))
            by_equipment.append(
                EquipmentCostStat(
                    equipment_id=record.id,
                    equipment_code=record.code,
                    equipment_name=record.name,
                    category=record.category,
                    repair_cost=sums.get("repair", Decimal("0")).quantize(Decimal("0.01")),
                    maintenance_cost=sums.get("maintenance", Decimal("0")).quantize(
                        Decimal("0.01")
                    ),
                    lease_cost=sums.get("lease", Decimal("0")).quantize(Decimal("0.01")),
                    usage_cost=sums.get("usage", Decimal("0")).quantize(Decimal("0.01")),
                    total_cost=total.quantize(Decimal("0.01")),
                    repair_count=sum(
                        1
                        for item in repairs
                        if item.equipment_id == record.id and item.status == "completed"
                    ),
                )
            )

        today = _today()
        repair_stats = [
            RepairStat(
                repair_id=item.id,
                repair_code=item.code,
                equipment_code=item.equipment_code,
                equipment_name=item.equipment_name,
                status=item.status,
                cost=item.cost,
                overdue=item.status == "pending_acceptance"
                and item.ended_at is not None
                and (today - item.ended_at.date()).days > 7,
            )
            for item in sorted(repairs, key=lambda x: x.code, reverse=True)
        ]

        maintenance_due = [
            MaintenanceDue(
                maintenance_id=item.id,
                maintenance_code=item.code,
                equipment_id=item.equipment_id,
                equipment_code=item.equipment_code,
                equipment_name=item.equipment_name,
                planned_date=item.planned_date,
                overdue_days=max((today - item.planned_date).days, 0),
                overdue=item.planned_date < today,
            )
            for item in data["maintenances"]
            if item.status in _OPEN_MAINTENANCE_STATUSES
        ]
        maintenance_due.sort(key=lambda item: item.planned_date)

        return EquipmentStatistics(
            overview=self._overview_of(project_id, data),
            by_category=self._category_counts(project_id, equipment, name_of),
            by_status=by_status,
            by_source=by_source,
            monthly_trend=monthly_trend,
            by_equipment=by_equipment,
            by_category_cost=by_category_cost,
            by_month_cost=by_month_cost,
            by_source_cost=by_source_cost,
            repair_stats=repair_stats,
            maintenance_due=maintenance_due,
        )

    def archive(self, project_id: str, equipment_id: str) -> EquipmentArchive:
        self._sync_overdue(project_id)
        with self._lock:
            equipment = self._copy(self._equipment_or_404(project_id, equipment_id))
        usages = (
            self._site_log_equipment_usage_lookup(project_id, equipment_id)
            if self._site_log_equipment_usage_lookup
            else []
        )
        equipment = equipment.model_copy(update={"site_log_usages": usages}, deep=True)
        data = self._snapshot(project_id)

        def pick(key: str) -> list[Any]:
            return [item for item in data[key] if item.equipment_id == equipment.id]

        costs = sorted(pick("costs"), key=lambda item: item.occurred_on, reverse=True)
        total = sum((item.amount for item in costs), Decimal("0"))
        warnings = [
            item
            for item in self._warnings_of(project_id, data)
            if item.equipment_id == equipment.id
        ]
        return EquipmentArchive(
            equipment=equipment,
            entries=sorted(pick("entries"), key=lambda item: item.entry_date, reverse=True),
            usages=sorted(pick("usages"), key=lambda item: item.start_date, reverse=True),
            checks=sorted(pick("checks"), key=lambda item: item.checked_at, reverse=True),
            maintenances=sorted(
                pick("maintenances"), key=lambda item: item.planned_date, reverse=True
            ),
            faults=sorted(pick("faults"), key=lambda item: item.discovered_at, reverse=True),
            repairs=sorted(pick("repairs"), key=lambda item: item.created_at, reverse=True),
            transfers=sorted(pick("transfers"), key=lambda item: item.transfer_date, reverse=True),
            exits=sorted(pick("exits"), key=lambda item: item.exit_date, reverse=True),
            costs=costs,
            warnings=warnings,
            total_cost=total.quantize(Decimal("0.01")),
        )

    def search_archive(
        self,
        project_id: str,
        *,
        kind: str | None = None,
        keyword: str | None = None,
        equipment_id: str | None = None,
    ) -> list[ArchiveEntry]:
        self._sync_overdue(project_id)
        data = self._snapshot(project_id)
        entries: list[ArchiveEntry] = []

        def add(entry: ArchiveEntry) -> None:
            if kind and entry.kind != kind:
                return
            if equipment_id and entry.equipment_id != equipment_id:
                return
            if keyword and not (
                _contains(entry.title, keyword)
                or _contains(entry.code, keyword)
                or _contains(entry.status, keyword)
                or _contains(entry.equipment_code, keyword)
            ):
                return
            entries.append(entry)

        for item in data["equipment"]:
            add(
                ArchiveEntry(
                    kind="equipment",
                    id=item.id,
                    code=item.code,
                    title=item.name,
                    status=item.status,
                    equipment_id=item.id,
                    equipment_code=item.code,
                    occurred_on=item.created_at.date(),
                    detail={"category": item.category, "source": item.source},
                )
            )
        for item in data["entries"]:
            add(
                ArchiveEntry(
                    kind="entry",
                    id=item.id,
                    code=item.code,
                    title=f"{item.equipment_name} 进场登记",
                    status=item.result or "pending",
                    equipment_id=item.equipment_id,
                    equipment_code=item.equipment_code,
                    occurred_on=item.entry_date,
                    detail={"acceptor": item.acceptor, "quantity": item.quantity},
                )
            )
        for item in data["usages"]:
            add(
                ArchiveEntry(
                    kind="usage",
                    id=item.id,
                    code=item.code,
                    title=f"{item.equipment_name} 使用记录",
                    status=item.status,
                    equipment_id=item.equipment_id,
                    equipment_code=item.equipment_code,
                    occurred_on=item.start_date,
                    detail={"area": item.area, "shifts": str(item.total_shifts)},
                )
            )
        for item in data["checks"]:
            add(
                ArchiveEntry(
                    kind="check",
                    id=item.id,
                    code=item.code,
                    title=f"{item.equipment_name} {item.type} 检查",
                    status=item.result,
                    equipment_id=item.equipment_id,
                    equipment_code=item.equipment_code,
                    occurred_on=item.checked_at.date(),
                    detail={"inspector": item.inspector},
                )
            )
        for item in data["maintenances"]:
            add(
                ArchiveEntry(
                    kind="maintenance",
                    id=item.id,
                    code=item.code,
                    title=f"{item.equipment_name} 保养任务",
                    status=item.status,
                    equipment_id=item.equipment_id,
                    equipment_code=item.equipment_code,
                    occurred_on=item.actual_date or item.planned_date,
                    detail={
                        "overdue": item.overdue,
                        "cost": str(item.cost),
                        "next": item.next_planned_date.isoformat()
                        if item.next_planned_date
                        else "",
                    },
                )
            )
        for item in data["faults"]:
            add(
                ArchiveEntry(
                    kind="fault",
                    id=item.id,
                    code=item.code,
                    title=f"{item.equipment_name} 故障",
                    status=item.severity,
                    equipment_id=item.equipment_id,
                    equipment_code=item.equipment_code,
                    occurred_on=item.discovered_at.date(),
                    detail={"type": item.type, "suspended": item.suspended},
                )
            )
        for item in data["repairs"]:
            add(
                ArchiveEntry(
                    kind="repair",
                    id=item.id,
                    code=item.code,
                    title=f"{item.equipment_name} 维修单",
                    status=item.status,
                    equipment_id=item.equipment_id,
                    equipment_code=item.equipment_code,
                    occurred_on=(item.ended_at or item.created_at).date(),
                    detail={"cost": str(item.cost), "repair_unit": item.repair_unit},
                )
            )
        for item in data["transfers"]:
            add(
                ArchiveEntry(
                    kind="transfer",
                    id=item.id,
                    code=item.code,
                    title=f"{item.equipment_name} 调拨",
                    status=item.status,
                    equipment_id=item.equipment_id,
                    equipment_code=item.equipment_code,
                    occurred_on=item.transfer_date,
                    detail={"to_project_id": item.to_project_id},
                )
            )
        for item in data["exits"]:
            add(
                ArchiveEntry(
                    kind="exit",
                    id=item.id,
                    code=item.code,
                    title=f"{item.equipment_name} 退场",
                    status=item.status,
                    equipment_id=item.equipment_id,
                    equipment_code=item.equipment_code,
                    occurred_on=item.exit_date,
                    detail={"reason": item.reason},
                )
            )
        for item in data["costs"]:
            add(
                ArchiveEntry(
                    kind="cost",
                    id=item.id,
                    code=item.code,
                    title=f"{item.equipment_name} 费用",
                    status=item.category,
                    equipment_id=item.equipment_id,
                    equipment_code=item.equipment_code,
                    occurred_on=item.occurred_on,
                    detail={"amount": str(item.amount)},
                )
            )
        entries.sort(key=lambda item: (item.occurred_on, item.code), reverse=True)
        return entries
