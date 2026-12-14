"""后勤管理：独立 Repository 接口与进程内存实现。

覆盖后勤资源、临建设施、服务申请、后勤任务、维修维护、巡检、后勤费用与服务评价。
数据仅保存在应用进程内，重启即丢失；不连接数据库、不含 ORM 或迁移。

金额/面积统一使用 Decimal 并保留两位小数（ROUND_HALF_UP），资源数量保留三位小数。
编号生成、状态流转和所有写入全部在单把 Repository 锁内完成；校验先于写入，
失败不留下部分数据；状态事件只追加、不改写、不删除。
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from datetime import UTC, datetime
from datetime import date as DateType
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from threading import RLock
from typing import Any, Literal, Protocol, Self, cast
from uuid import uuid4

from pydantic import BaseModel, Field, ValidationError, model_validator

from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError

ResourceCategory = Literal[
    "office_facility",
    "living_facility",
    "temporary_facility",
    "public_facility",
    "logistics_equipment",
]
ResourceStatus = Literal["normal", "repairing", "disabled", "scrapped"]
FacilityType = Literal[
    "office_area",
    "living_area",
    "dormitory",
    "canteen",
    "sanitation",
    "temporary_warehouse",
    "public_area",
    "other",
]
FacilityStatus = Literal["active", "repairing", "disabled", "scrapped"]
FacilityAction = Literal["enable", "disable", "repair", "scrap"]
ServiceRequestType = Literal[
    "accommodation",
    "office_facility",
    "living_support",
    "environmental_sanitation",
    "water_electricity",
    "facility_repair",
    "other",
]
RequestUrgency = Literal["normal", "urgent", "emergency"]
ServiceRequestStatus = Literal["draft", "submitted", "withdrawn", "converted", "cancelled"]
TaskStatus = Literal[
    "pending_dispatch",
    "pending",
    "processing",
    "pending_acceptance",
    "completed",
    "cancelled",
]
MaintenanceStatus = Literal["pending", "processing", "completed", "accepted", "cancelled"]
InspectionItemResult = Literal["normal", "abnormal", "needs_repair"]
InspectionStatus = Literal["draft", "scheduled", "completed"]
ExpenseCategory = Literal[
    "water",
    "electricity",
    "gas",
    "property",
    "maintenance",
    "cleaning",
    "accommodation",
    "other",
]
ExpenseStatus = Literal["draft", "confirmed", "adjusted"]

CENT = Decimal("0.01")
QUANTITY_UNIT = Decimal("0.001")
ZERO_MONEY = Decimal("0.00")
ZERO_QUANTITY = Decimal("0.000")
_MONTH_PATTERN = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
_TERMINAL_TASK_STATUSES: tuple[TaskStatus, ...] = ("completed", "cancelled")
_ACTIVE_MAINTENANCE_STATUSES: tuple[MaintenanceStatus, ...] = ("pending", "processing")
_CODE_PREFIXES = {
    "resource": "LRS",
    "facility": "FAC",
    "request": "SRQ",
    "task": "LST",
    "maintenance": "MNT",
    "inspection": "INS",
    "expense": "EXP",
    "evaluation": "EVL",
}
_DECIMAL_FIELDS = {"quantity", "area", "cost", "amount", "average_score"}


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


def _money(value: Decimal | str | int | float) -> Decimal:
    """金额/面积/比率保留两位小数，四舍五入，非法值直接抛错。"""
    return _to_decimal(value, "金额", CENT)


def _quantity(value: Decimal | str | int | float) -> Decimal:
    """资源数量保留三位小数。"""
    return _to_decimal(value, "数量", QUANTITY_UNIT)


def _msum(values: Iterable[Decimal]) -> Decimal:
    return _money(sum(values, ZERO_MONEY))


def _now() -> datetime:
    return datetime.now(UTC)


def _aware(value: datetime) -> datetime:
    """统一把无时区输入视为 UTC，保证全部时间为时区感知。"""
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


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
    """把入参 Decimal 字段统一量化，避免 float 进入累计与存储。"""

    @model_validator(mode="before")
    @classmethod
    def _normalize(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        normalized = dict(data)
        for key, value in data.items():
            if key in _DECIMAL_FIELDS and value is not None and not isinstance(value, Decimal):
                normalized[key] = _quantity(value) if key == "quantity" else _money(value)
        return normalized


class _TimeAwareModel(BaseModel):
    """无时区的 datetime 输入统一按 UTC 处理，保证落库时间全部时区感知。"""

    @model_validator(mode="after")
    def _ensure_aware(self) -> Self:
        for name in type(self).model_fields:
            value = getattr(self, name)
            if isinstance(value, datetime) and value.tzinfo is None:
                object.__setattr__(self, name, value.replace(tzinfo=UTC))
        return self


# ---------------- 后勤资源 ----------------
class ResourceInput(_NormalizedInput, _TimeAwareModel):
    name: str = Field(min_length=1, max_length=200)
    category: ResourceCategory
    specification: str = Field(default="", max_length=300)
    quantity: Decimal = Field(default=ZERO_QUANTITY, ge=ZERO_QUANTITY)
    unit: str = Field(default="", max_length=50)
    location: str = Field(default="", max_length=300)
    owner: str = Field(default="", max_length=100)
    activation_date: DateType | None = None
    note: str = Field(default="", max_length=1000)


class ResourcePatch(_NormalizedInput, _TimeAwareModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    category: ResourceCategory | None = None
    specification: str | None = Field(default=None, max_length=300)
    quantity: Decimal | None = Field(default=None, ge=ZERO_QUANTITY)
    unit: str | None = Field(default=None, max_length=50)
    location: str | None = Field(default=None, max_length=300)
    owner: str | None = Field(default=None, max_length=100)
    activation_date: DateType | None = None
    note: str | None = Field(default=None, max_length=1000)


class Resource(BaseModel):
    id: str
    project_id: str
    code: str
    name: str
    category: ResourceCategory
    specification: str
    quantity: Decimal
    unit: str
    location: str
    owner: str
    activation_date: DateType | None = None
    status: ResourceStatus
    note: str
    created_at: datetime
    updated_at: datetime


# ---------------- 临建设施 ----------------
class FacilityStatusEvent(BaseModel):
    from_status: FacilityStatus | None
    to_status: FacilityStatus
    action: str
    operator: str
    note: str
    created_at: datetime


class FacilityInput(_NormalizedInput, _TimeAwareModel):
    name: str = Field(min_length=1, max_length=200)
    type: FacilityType
    location: str = Field(default="", max_length=300)
    area: Decimal = Field(default=ZERO_MONEY, ge=ZERO_MONEY)
    capacity: int = Field(default=0, ge=0)
    owner: str = Field(default="", max_length=100)
    note: str = Field(default="", max_length=1000)


class FacilityPatch(_NormalizedInput, _TimeAwareModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    type: FacilityType | None = None
    location: str | None = Field(default=None, max_length=300)
    area: Decimal | None = Field(default=None, ge=ZERO_MONEY)
    capacity: int | None = Field(default=None, ge=0)
    owner: str | None = Field(default=None, max_length=100)
    note: str | None = Field(default=None, max_length=1000)


class FacilityStatusChangeInput(BaseModel):
    action: FacilityAction
    operator: str = Field(default="", max_length=100)
    note: str = Field(default="", max_length=1000)


class Facility(BaseModel):
    id: str
    project_id: str
    code: str
    name: str
    type: FacilityType
    location: str
    area: Decimal
    capacity: int
    owner: str
    status: FacilityStatus
    note: str
    status_events: list[FacilityStatusEvent] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


# ---------------- 后勤服务申请 ----------------
class ServiceRequestEvent(BaseModel):
    action: str
    from_status: ServiceRequestStatus
    to_status: ServiceRequestStatus
    operator: str
    note: str
    created_at: datetime


class ServiceRequestInput(_NormalizedInput, _TimeAwareModel):
    type: ServiceRequestType
    applicant: str = Field(default="", max_length=100)
    department: str = Field(default="", max_length=100)
    requested_at: datetime
    content: str = Field(min_length=1, max_length=2000)
    location: str = Field(default="", max_length=300)
    urgency: RequestUrgency = "normal"
    note: str = Field(default="", max_length=1000)


class ServiceRequestPatch(_NormalizedInput, _TimeAwareModel):
    type: ServiceRequestType | None = None
    applicant: str | None = Field(default=None, max_length=100)
    department: str | None = Field(default=None, max_length=100)
    requested_at: datetime | None = None
    content: str | None = Field(default=None, min_length=1, max_length=2000)
    location: str | None = Field(default=None, max_length=300)
    urgency: RequestUrgency | None = None
    note: str | None = Field(default=None, max_length=1000)


class WithdrawInput(BaseModel):
    reason: str = Field(min_length=1, max_length=1000)


class ServiceRequest(BaseModel):
    id: str
    project_id: str
    code: str
    type: ServiceRequestType
    applicant: str
    department: str
    requested_at: datetime
    content: str
    location: str
    urgency: RequestUrgency
    status: ServiceRequestStatus
    note: str
    status_events: list[ServiceRequestEvent] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


# ---------------- 后勤任务 ----------------
class TaskEvent(BaseModel):
    action: str
    operator: str
    note: str
    created_at: datetime


class TaskDispatchInput(_TimeAwareModel):
    request_id: str = Field(min_length=1)
    assignee: str = Field(min_length=1, max_length=100)
    department: str = Field(default="", max_length=100)
    planned_completion_at: datetime
    note: str = Field(default="", max_length=1000)


class TaskNoteInput(BaseModel):
    note: str = Field(default="", max_length=1000)
    operator: str = Field(default="", max_length=100)


class TaskReasonInput(BaseModel):
    reason: str = Field(min_length=1, max_length=1000)
    operator: str = Field(default="", max_length=100)


class LogisticsTask(BaseModel):
    id: str
    project_id: str
    code: str
    request_id: str
    request_code: str
    title: str
    description: str
    assignee: str
    department: str
    planned_completion_at: datetime
    status: TaskStatus
    events: list[TaskEvent] = Field(default_factory=list)
    return_reason: str = ""
    dispatched_at: datetime | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    accepted_at: datetime | None = None
    cancelled_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


# ---------------- 维修维护 ----------------
class MaintenanceEvent(BaseModel):
    action: str
    operator: str
    note: str
    created_at: datetime


class MaintenanceInput(_TimeAwareModel):
    facility_id: str = Field(min_length=1)
    resource_id: str | None = None
    applicant: str = Field(default="", max_length=100)
    issue_description: str = Field(min_length=1, max_length=2000)
    assignee: str = Field(default="", max_length=100)
    repair_materials: str = Field(default="", max_length=1000)
    cost: Decimal = Field(default=ZERO_MONEY, ge=ZERO_MONEY)
    linked_task_id: str | None = None
    linked_inspection_id: str | None = None


class MaintenanceDispatchInput(BaseModel):
    assignee: str = Field(min_length=1, max_length=100)
    operator: str = Field(default="", max_length=100)
    note: str = Field(default="", max_length=1000)


class MaintenanceCompleteInput(_NormalizedInput):
    repair_materials: str = Field(default="", max_length=1000)
    cost: Decimal = Field(default=ZERO_MONEY, ge=ZERO_MONEY)
    result: str = Field(min_length=1, max_length=2000)
    after_status: FacilityStatus
    operator: str = Field(default="", max_length=100)


class MaintenanceAcceptInput(BaseModel):
    acceptance_note: str = Field(default="", max_length=1000)
    operator: str = Field(default="", max_length=100)


class Maintenance(BaseModel):
    id: str
    project_id: str
    code: str
    facility_id: str
    facility_name: str
    resource_id: str | None = None
    applicant: str
    issue_description: str
    assignee: str
    repair_materials: str
    cost: Decimal
    start_at: datetime | None = None
    complete_at: datetime | None = None
    before_status: FacilityStatus | None = None
    after_status: FacilityStatus | None = None
    result: str = ""
    acceptance_note: str = ""
    linked_task_id: str | None = None
    linked_inspection_id: str | None = None
    status: MaintenanceStatus
    events: list[MaintenanceEvent] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


# ---------------- 巡检 ----------------
class InspectionItemInput(BaseModel):
    id: str = Field(min_length=1, max_length=100)
    line_no: int = Field(ge=1)
    name: str = Field(min_length=1, max_length=200)
    result: InspectionItemResult | None = None
    problem_description: str = Field(default="", max_length=1000)


class InspectionItem(BaseModel):
    id: str
    line_no: int
    name: str
    result: InspectionItemResult | None = None
    problem_description: str = ""


class InspectionCompleteInput(_TimeAwareModel):
    items: list[InspectionItemInput] = Field(min_length=1)
    inspection_date: DateType
    operator: str = Field(default="", max_length=100)
    note: str = Field(default="", max_length=1000)


class InspectionConvertInput(_TimeAwareModel):
    facility_id: str = Field(min_length=1)
    applicant: str = Field(default="", max_length=100)
    issue_description: str = Field(min_length=1, max_length=2000)
    assignee: str = Field(default="", max_length=100)


class InspectionInput(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    facility_id: str | None = None
    area: str = Field(default="", max_length=300)
    planned_date: DateType
    inspector: str = Field(default="", max_length=100)
    items: list[InspectionItemInput] = Field(default_factory=list)
    note: str = Field(default="", max_length=1000)


class InspectionPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    facility_id: str | None = None
    area: str | None = Field(default=None, max_length=300)
    planned_date: DateType | None = None
    inspector: str | None = Field(default=None, max_length=100)
    items: list[InspectionItemInput] | None = None
    note: str | None = Field(default=None, max_length=1000)


class Inspection(BaseModel):
    id: str
    project_id: str
    code: str
    title: str
    facility_id: str | None = None
    area: str
    planned_date: DateType
    inspection_date: DateType | None = None
    inspector: str
    items: list[InspectionItem] = Field(default_factory=list)
    status: InspectionStatus
    note: str
    converted_maintenance_ids: list[str] = Field(default_factory=list)
    scheduled_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


# ---------------- 后勤费用 ----------------
class ExpenseInput(_NormalizedInput, _TimeAwareModel):
    category: ExpenseCategory
    amount: Decimal = Field(ge=ZERO_MONEY)
    occurred_on: DateType
    supplier: str = Field(default="", max_length=200)
    description: str = Field(default="", max_length=1000)
    facility_id: str | None = None
    department: str = Field(default="", max_length=100)
    operator: str = Field(default="", max_length=100)


class ExpensePatch(_NormalizedInput, _TimeAwareModel):
    category: ExpenseCategory | None = None
    amount: Decimal | None = Field(default=None, ge=ZERO_MONEY)
    occurred_on: DateType | None = None
    supplier: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=1000)
    facility_id: str | None = None
    department: str | None = Field(default=None, max_length=100)
    operator: str | None = Field(default=None, max_length=100)


class ExpenseAdjustInput(_NormalizedInput, _TimeAwareModel):
    amount: Decimal
    reason: str = Field(min_length=1, max_length=1000)
    occurred_on: DateType
    operator: str = Field(default="", max_length=100)


class Expense(BaseModel):
    id: str
    project_id: str
    code: str
    category: ExpenseCategory
    amount: Decimal
    occurred_on: DateType
    supplier: str
    description: str
    facility_id: str | None = None
    department: str
    operator: str
    status: ExpenseStatus
    adjustment_of_id: str | None = None
    adjustment_reason: str | None = None
    confirmed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class ExpenseCategorySummary(BaseModel):
    category: ExpenseCategory
    amount: Decimal
    count: int


class ExpenseMonthSummary(BaseModel):
    month: str
    amount: Decimal
    count: int


class ExpenseSummary(BaseModel):
    project_id: str
    by_category: list[ExpenseCategorySummary]
    by_month: list[ExpenseMonthSummary]
    total_amount: Decimal
    total_count: int


# ---------------- 服务评价 ----------------
class EvaluationInput(_TimeAwareModel):
    task_id: str = Field(min_length=1)
    evaluator: str = Field(default="", max_length=100)
    score: int = Field(ge=1, le=5)
    content: str = Field(default="", max_length=2000)
    evaluated_at: datetime


class Evaluation(BaseModel):
    id: str
    project_id: str
    code: str
    task_id: str
    evaluator: str
    score: int
    content: str
    evaluated_at: datetime
    created_at: datetime
    updated_at: datetime


class EvaluationSummary(BaseModel):
    project_id: str
    count: int
    average_score: Decimal
    distribution: dict[str, int]


class LogisticsOverview(BaseModel):
    project_id: str
    resource_count: int
    resources_by_status: dict[str, int]
    facility_count: int
    facilities_by_status: dict[str, int]
    pending_request_count: int
    processing_task_count: int
    pending_acceptance_task_count: int
    overdue_task_count: int
    maintenance_total: int
    maintenance_completed: int
    maintenance_completion_rate: Decimal
    inspection_total: int
    inspection_completed: int
    inspection_completion_rate: Decimal
    inspection_abnormal_count: int
    expense_current_month_total: Decimal
    evaluation_count: int
    evaluation_average_score: Decimal


class LogisticsRepository(Protocol):
    # 后勤资源
    def list_resources(
        self,
        project_id: str,
        *,
        status: str | None = None,
        category: str | None = None,
        search: str | None = None,
    ) -> list[Resource]: ...
    def create_resource(self, project_id: str, data: ResourceInput) -> Resource: ...
    def get_resource(self, project_id: str, resource_id: str) -> Resource: ...
    def update_resource(
        self, project_id: str, resource_id: str, patch: ResourcePatch
    ) -> Resource: ...
    def disable_resource(self, project_id: str, resource_id: str) -> Resource: ...
    def repair_resource(self, project_id: str, resource_id: str) -> Resource: ...
    def normalize_resource(self, project_id: str, resource_id: str) -> Resource: ...
    def scrap_resource(self, project_id: str, resource_id: str) -> Resource: ...
    def delete_resource(self, project_id: str, resource_id: str) -> None: ...

    # 临建设施
    def list_facilities(
        self,
        project_id: str,
        *,
        type: str | None = None,
        location: str | None = None,
        status: str | None = None,
        search: str | None = None,
    ) -> list[Facility]: ...
    def create_facility(self, project_id: str, data: FacilityInput) -> Facility: ...
    def get_facility(self, project_id: str, facility_id: str) -> Facility: ...
    def update_facility(
        self, project_id: str, facility_id: str, patch: FacilityPatch
    ) -> Facility: ...
    def change_facility_status(
        self, project_id: str, facility_id: str, data: FacilityStatusChangeInput
    ) -> Facility: ...
    def facility_history(self, project_id: str, facility_id: str) -> list[FacilityStatusEvent]: ...
    def delete_facility(self, project_id: str, facility_id: str) -> None: ...

    # 服务申请
    def list_requests(
        self,
        project_id: str,
        *,
        status: str | None = None,
        type: str | None = None,
        urgency: str | None = None,
        search: str | None = None,
    ) -> list[ServiceRequest]: ...
    def create_request(self, project_id: str, data: ServiceRequestInput) -> ServiceRequest: ...
    def get_request(self, project_id: str, request_id: str) -> ServiceRequest: ...
    def update_request(
        self, project_id: str, request_id: str, patch: ServiceRequestPatch
    ) -> ServiceRequest: ...
    def submit_request(self, project_id: str, request_id: str) -> ServiceRequest: ...
    def withdraw_request(self, project_id: str, request_id: str, reason: str) -> ServiceRequest: ...

    # 后勤任务
    def list_tasks(
        self,
        project_id: str,
        *,
        status: str | None = None,
        assignee: str | None = None,
        department: str | None = None,
        overdue: bool | None = None,
        search: str | None = None,
    ) -> list[LogisticsTask]: ...
    def create_task(self, project_id: str, data: TaskDispatchInput) -> LogisticsTask: ...
    def get_task(self, project_id: str, task_id: str) -> LogisticsTask: ...
    def start_task(self, project_id: str, task_id: str, data: TaskNoteInput) -> LogisticsTask: ...
    def complete_task(
        self, project_id: str, task_id: str, data: TaskNoteInput
    ) -> LogisticsTask: ...
    def accept_task(self, project_id: str, task_id: str, data: TaskNoteInput) -> LogisticsTask: ...
    def return_task(
        self, project_id: str, task_id: str, data: TaskReasonInput
    ) -> LogisticsTask: ...
    def cancel_task(
        self, project_id: str, task_id: str, data: TaskReasonInput
    ) -> LogisticsTask: ...

    # 维修维护
    def list_maintenances(
        self,
        project_id: str,
        *,
        facility_id: str | None = None,
        status: str | None = None,
        search: str | None = None,
    ) -> list[Maintenance]: ...
    def create_maintenance(self, project_id: str, data: MaintenanceInput) -> Maintenance: ...
    def get_maintenance(self, project_id: str, maintenance_id: str) -> Maintenance: ...
    def dispatch_maintenance(
        self, project_id: str, maintenance_id: str, data: MaintenanceDispatchInput
    ) -> Maintenance: ...
    def start_maintenance(
        self, project_id: str, maintenance_id: str, data: TaskNoteInput
    ) -> Maintenance: ...
    def complete_maintenance(
        self, project_id: str, maintenance_id: str, data: MaintenanceCompleteInput
    ) -> Maintenance: ...
    def accept_maintenance(
        self, project_id: str, maintenance_id: str, data: MaintenanceAcceptInput
    ) -> Maintenance: ...

    # 巡检
    def list_inspections(
        self,
        project_id: str,
        *,
        status: str | None = None,
        facility_id: str | None = None,
        area: str | None = None,
    ) -> list[Inspection]: ...
    def create_inspection(self, project_id: str, data: InspectionInput) -> Inspection: ...
    def get_inspection(self, project_id: str, inspection_id: str) -> Inspection: ...
    def update_inspection(
        self, project_id: str, inspection_id: str, patch: InspectionPatch
    ) -> Inspection: ...
    def schedule_inspection(self, project_id: str, inspection_id: str) -> Inspection: ...
    def complete_inspection(
        self, project_id: str, inspection_id: str, data: InspectionCompleteInput
    ) -> Inspection: ...
    def convert_inspection_maintenance(
        self, project_id: str, inspection_id: str, data: InspectionConvertInput
    ) -> Maintenance: ...

    # 费用与评价、总览
    def list_expenses(
        self,
        project_id: str,
        *,
        month: str | None = None,
        category: str | None = None,
        facility_id: str | None = None,
        department: str | None = None,
    ) -> list[Expense]: ...
    def create_expense(self, project_id: str, data: ExpenseInput) -> Expense: ...
    def get_expense(self, project_id: str, expense_id: str) -> Expense: ...
    def update_expense(self, project_id: str, expense_id: str, patch: ExpensePatch) -> Expense: ...
    def confirm_expense(self, project_id: str, expense_id: str) -> Expense: ...
    def adjust_expense(
        self, project_id: str, expense_id: str, data: ExpenseAdjustInput
    ) -> Expense: ...
    def expense_summary(self, project_id: str, *, month: str | None = None) -> ExpenseSummary: ...
    def list_evaluations(self, project_id: str) -> list[Evaluation]: ...
    def create_evaluation(self, project_id: str, data: EvaluationInput) -> Evaluation: ...
    def evaluation_summary(self, project_id: str) -> EvaluationSummary: ...
    def overview(self, project_id: str) -> LogisticsOverview: ...


class InMemoryLogisticsRepository:
    """进程内后勤仓储；不写数据库，不做持久化。"""

    def __init__(self) -> None:
        self._resources: dict[str, dict[str, Resource]] = {}
        self._facilities: dict[str, dict[str, Facility]] = {}
        self._requests: dict[str, dict[str, ServiceRequest]] = {}
        self._tasks: dict[str, dict[str, LogisticsTask]] = {}
        self._maintenances: dict[str, dict[str, Maintenance]] = {}
        self._inspections: dict[str, dict[str, Inspection]] = {}
        self._expenses: dict[str, dict[str, Expense]] = {}
        self._evaluations: dict[str, dict[str, Evaluation]] = {}
        self._sequences: dict[str, dict[str, int]] = {}
        self._lock = RLock()

    # ---------- 内部工具 ----------
    def _bucket(self, store: dict[str, dict[str, Any]], project_id: str) -> dict[str, Any]:
        return store.setdefault(project_id, {})

    def _resource_bucket(self, project_id: str) -> dict[str, Resource]:
        return self._bucket(self._resources, project_id)

    def _facility_bucket(self, project_id: str) -> dict[str, Facility]:
        return self._bucket(self._facilities, project_id)

    def _request_bucket(self, project_id: str) -> dict[str, ServiceRequest]:
        return self._bucket(self._requests, project_id)

    def _task_bucket(self, project_id: str) -> dict[str, LogisticsTask]:
        return self._bucket(self._tasks, project_id)

    def _maintenance_bucket(self, project_id: str) -> dict[str, Maintenance]:
        return self._bucket(self._maintenances, project_id)

    def _inspection_bucket(self, project_id: str) -> dict[str, Inspection]:
        return self._bucket(self._inspections, project_id)

    def _expense_bucket(self, project_id: str) -> dict[str, Expense]:
        return self._bucket(self._expenses, project_id)

    def _evaluation_bucket(self, project_id: str) -> dict[str, Evaluation]:
        return self._bucket(self._evaluations, project_id)

    def _require(self, bucket: dict[str, Any], item_id: str, label: str) -> Any:
        item = bucket.get(item_id)
        if item is None:
            raise NotFoundError(f"{label}不存在")
        return item

    def _require_resource(self, project_id: str, resource_id: str) -> Resource:
        return self._require(self._resource_bucket(project_id), resource_id, "后勤资源")

    def _require_facility(self, project_id: str, facility_id: str) -> Facility:
        return self._require(self._facility_bucket(project_id), facility_id, "临建设施")

    def _require_request(self, project_id: str, request_id: str) -> ServiceRequest:
        return self._require(self._request_bucket(project_id), request_id, "后勤服务申请")

    def _require_task(self, project_id: str, task_id: str) -> LogisticsTask:
        return self._require(self._task_bucket(project_id), task_id, "后勤任务")

    def _require_maintenance(self, project_id: str, maintenance_id: str) -> Maintenance:
        return self._require(self._maintenance_bucket(project_id), maintenance_id, "维修维护记录")

    def _require_inspection(self, project_id: str, inspection_id: str) -> Inspection:
        return self._require(self._inspection_bucket(project_id), inspection_id, "巡检记录")

    def _require_expense(self, project_id: str, expense_id: str) -> Expense:
        return self._require(self._expense_bucket(project_id), expense_id, "后勤费用")

    def _next_code(self, project_id: str, kind: str) -> str:
        """项目内编号按天独立自增；只在锁内调用，删除记录后也不复用。"""
        prefix = _CODE_PREFIXES[kind]
        day = DateType.today().strftime("%Y%m%d")
        key = f"{prefix}-{day}"
        counters = self._sequences.setdefault(project_id, {})
        sequence = counters.get(key, 0) + 1
        counters[key] = sequence
        return f"{key}-{sequence:04d}"

    @staticmethod
    def _patch(model: type[BaseModel], current: BaseModel, changes: dict[str, Any]) -> Any:
        merged = current.model_dump()
        merged.update(changes)
        return _validate(model, merged, f"{model.__name__}数据校验失败")

    def _set_facility_status(
        self,
        project_id: str,
        facility: Facility,
        target: FacilityStatus,
        action: str,
        operator: str,
        note: str,
    ) -> Facility:
        """内部设施状态变更：只追加状态事件，不改写历史。"""
        now = _now()
        event = FacilityStatusEvent(
            from_status=facility.status,
            to_status=target,
            action=action,
            operator=operator,
            note=note,
            created_at=now,
        )
        updated = facility.model_copy(
            update={
                "status": target,
                "status_events": [*facility.status_events, event],
                "updated_at": now,
            }
        )
        self._facility_bucket(project_id)[facility.id] = updated
        return updated

    @staticmethod
    def _search_hit(texts: Iterable[str], term: str | None) -> bool:
        if not term:
            return True
        keyword = term.strip().casefold()
        return any(keyword in text.casefold() for text in texts)

    # ---------- 后勤资源 ----------
    def list_resources(
        self,
        project_id: str,
        *,
        status: str | None = None,
        category: str | None = None,
        search: str | None = None,
    ) -> list[Resource]:
        with self._lock:
            items = list(self._resource_bucket(project_id).values())
        if status:
            items = [item for item in items if item.status == status]
        if category:
            items = [item for item in items if item.category == category]
        if search:
            term = search.strip().casefold()
            items = [
                item
                for item in items
                if term in item.code.casefold()
                or term in item.name.casefold()
                or term in item.location.casefold()
                or term in item.specification.casefold()
            ]
        return [item.model_copy(deep=True) for item in sorted(items, key=lambda x: x.code)]

    def create_resource(self, project_id: str, data: ResourceInput) -> Resource:
        with self._lock:
            now = _now()
            resource = Resource(
                **data.model_dump(),
                id=uuid4().hex,
                project_id=project_id,
                code=self._next_code(project_id, "resource"),
                status="normal",
                created_at=now,
                updated_at=now,
            )
            self._resource_bucket(project_id)[resource.id] = resource
            return resource.model_copy(deep=True)

    def get_resource(self, project_id: str, resource_id: str) -> Resource:
        with self._lock:
            return self._require_resource(project_id, resource_id).model_copy(deep=True)

    def update_resource(self, project_id: str, resource_id: str, patch: ResourcePatch) -> Resource:
        with self._lock:
            bucket = self._resource_bucket(project_id)
            resource = self._require_resource(project_id, resource_id)
            changes = patch.model_dump(exclude_unset=True)
            updated = self._patch(Resource, resource, {**changes, "updated_at": _now()})
            bucket[resource_id] = updated
            return updated.model_copy(deep=True)

    def _transition_resource(
        self,
        project_id: str,
        resource_id: str,
        allowed: set[ResourceStatus],
        target: ResourceStatus,
    ) -> Resource:
        with self._lock:
            bucket = self._resource_bucket(project_id)
            resource = self._require_resource(project_id, resource_id)
            if resource.status == target:
                return resource.model_copy(deep=True)
            if resource.status not in allowed:
                raise BusinessRuleError(f"后勤资源当前状态 {resource.status} 不允许变更为 {target}")
            updated = resource.model_copy(update={"status": target, "updated_at": _now()})
            bucket[resource_id] = updated
            return updated.model_copy(deep=True)

    def disable_resource(self, project_id: str, resource_id: str) -> Resource:
        return self._transition_resource(
            project_id, resource_id, {"normal", "repairing"}, "disabled"
        )

    def repair_resource(self, project_id: str, resource_id: str) -> Resource:
        return self._transition_resource(project_id, resource_id, {"normal"}, "repairing")

    def normalize_resource(self, project_id: str, resource_id: str) -> Resource:
        return self._transition_resource(project_id, resource_id, {"repairing"}, "normal")

    def scrap_resource(self, project_id: str, resource_id: str) -> Resource:
        with self._lock:
            bucket = self._resource_bucket(project_id)
            resource = self._require_resource(project_id, resource_id)
            if resource.status == "scrapped":
                return resource.model_copy(deep=True)
            updated = resource.model_copy(update={"status": "scrapped", "updated_at": _now()})
            bucket[resource_id] = updated
            return updated.model_copy(deep=True)

    def delete_resource(self, project_id: str, resource_id: str) -> None:
        with self._lock:
            bucket = self._resource_bucket(project_id)
            if resource_id not in bucket:
                raise NotFoundError("后勤资源不存在")
            if any(
                item.resource_id == resource_id
                for item in self._maintenance_bucket(project_id).values()
            ):
                raise ConflictError("后勤资源存在维修记录，不能删除")
            del bucket[resource_id]

    # ---------- 临建设施 ----------
    def list_facilities(
        self,
        project_id: str,
        *,
        type: str | None = None,
        location: str | None = None,
        status: str | None = None,
        search: str | None = None,
    ) -> list[Facility]:
        with self._lock:
            items = list(self._facility_bucket(project_id).values())
        if type:
            items = [item for item in items if item.type == type]
        if location:
            items = [item for item in items if item.location == location]
        if status:
            items = [item for item in items if item.status == status]
        if search:
            term = search.strip().casefold()
            items = [
                item
                for item in items
                if term in item.code.casefold()
                or term in item.name.casefold()
                or term in item.location.casefold()
            ]
        return [item.model_copy(deep=True) for item in sorted(items, key=lambda x: x.code)]

    def create_facility(self, project_id: str, data: FacilityInput) -> Facility:
        with self._lock:
            now = _now()
            facility = Facility(
                **data.model_dump(),
                id=uuid4().hex,
                project_id=project_id,
                code=self._next_code(project_id, "facility"),
                status="active",
                created_at=now,
                updated_at=now,
            )
            event = FacilityStatusEvent(
                from_status=None,
                to_status="active",
                action="create",
                operator="",
                note="建档启用",
                created_at=now,
            )
            facility = facility.model_copy(update={"status_events": [event]})
            self._facility_bucket(project_id)[facility.id] = facility
            return facility.model_copy(deep=True)

    def get_facility(self, project_id: str, facility_id: str) -> Facility:
        with self._lock:
            return self._require_facility(project_id, facility_id).model_copy(deep=True)

    def update_facility(self, project_id: str, facility_id: str, patch: FacilityPatch) -> Facility:
        with self._lock:
            bucket = self._facility_bucket(project_id)
            facility = self._require_facility(project_id, facility_id)
            changes = patch.model_dump(exclude_unset=True)
            updated = self._patch(Facility, facility, {**changes, "updated_at": _now()})
            bucket[facility_id] = updated
            return updated.model_copy(deep=True)

    def change_facility_status(
        self, project_id: str, facility_id: str, data: FacilityStatusChangeInput
    ) -> Facility:
        transitions: dict[FacilityAction, tuple[set[FacilityStatus], FacilityStatus]] = {
            "enable": ({"disabled"}, "active"),
            "repair": ({"active"}, "repairing"),
            "disable": ({"active", "repairing"}, "disabled"),
            "scrap": ({"active", "repairing", "disabled"}, "scrapped"),
        }
        with self._lock:
            facility = self._require_facility(project_id, facility_id)
            allowed, target = transitions[data.action]
            if facility.status == target:
                return facility.model_copy(deep=True)
            if facility.status not in allowed:
                raise BusinessRuleError(
                    f"设施当前状态 {facility.status} 不允许执行 {data.action} 操作"
                )
            if facility.status == "scrapped":
                raise BusinessRuleError("设施已报废，不能再进行状态变更")
            return self._set_facility_status(
                project_id,
                facility,
                target,
                data.action,
                data.operator,
                data.note,
            ).model_copy(deep=True)

    def facility_history(self, project_id: str, facility_id: str) -> list[FacilityStatusEvent]:
        with self._lock:
            facility = self._require_facility(project_id, facility_id)
            return [event.model_copy(deep=True) for event in facility.status_events]

    def delete_facility(self, project_id: str, facility_id: str) -> None:
        with self._lock:
            bucket = self._facility_bucket(project_id)
            if facility_id not in bucket:
                raise NotFoundError("临建设施不存在")
            if any(
                item.facility_id == facility_id
                for item in self._maintenance_bucket(project_id).values()
            ):
                raise ConflictError("设施存在维修记录，不能删除")
            if any(
                item.facility_id == facility_id
                for item in self._inspection_bucket(project_id).values()
            ):
                raise ConflictError("设施存在巡检记录，不能删除")
            if any(
                item.facility_id == facility_id
                for item in self._expense_bucket(project_id).values()
            ):
                raise ConflictError("设施存在费用记录，不能删除")
            del bucket[facility_id]

    # ---------- 服务申请 ----------
    def list_requests(
        self,
        project_id: str,
        *,
        status: str | None = None,
        type: str | None = None,
        urgency: str | None = None,
        search: str | None = None,
    ) -> list[ServiceRequest]:
        with self._lock:
            items = list(self._request_bucket(project_id).values())
        if status:
            items = [item for item in items if item.status == status]
        if type:
            items = [item for item in items if item.type == type]
        if urgency:
            items = [item for item in items if item.urgency == urgency]
        if search:
            term = search.strip().casefold()
            items = [
                item
                for item in items
                if self._search_hit(
                    (item.code, item.type, item.content, item.location, item.applicant),
                    term,
                )
            ]
        return [item.model_copy(deep=True) for item in sorted(items, key=lambda x: x.code)]

    def create_request(self, project_id: str, data: ServiceRequestInput) -> ServiceRequest:
        with self._lock:
            now = _now()
            request = ServiceRequest(
                **data.model_dump(),
                id=uuid4().hex,
                project_id=project_id,
                code=self._next_code(project_id, "request"),
                status="draft",
                created_at=now,
                updated_at=now,
            )
            self._request_bucket(project_id)[request.id] = request
            return request.model_copy(deep=True)

    def get_request(self, project_id: str, request_id: str) -> ServiceRequest:
        with self._lock:
            return self._require_request(project_id, request_id).model_copy(deep=True)

    def update_request(
        self, project_id: str, request_id: str, patch: ServiceRequestPatch
    ) -> ServiceRequest:
        with self._lock:
            bucket = self._request_bucket(project_id)
            request = self._require_request(project_id, request_id)
            if request.status != "draft":
                raise BusinessRuleError("仅草稿状态的服务申请可以编辑")
            changes = patch.model_dump(exclude_unset=True)
            updated = self._patch(ServiceRequest, request, {**changes, "updated_at": _now()})
            bucket[request_id] = updated
            return updated.model_copy(deep=True)

    def _append_request_event(
        self,
        request: ServiceRequest,
        action: str,
        target: ServiceRequestStatus,
        operator: str,
        note: str,
    ) -> ServiceRequest:
        event = ServiceRequestEvent(
            action=action,
            from_status=request.status,
            to_status=target,
            operator=operator,
            note=note,
            created_at=_now(),
        )
        return request.model_copy(
            update={
                "status": target,
                "status_events": [*request.status_events, event],
                "updated_at": _now(),
            }
        )

    def submit_request(self, project_id: str, request_id: str) -> ServiceRequest:
        with self._lock:
            bucket = self._request_bucket(project_id)
            request = self._require_request(project_id, request_id)
            if request.status == "submitted":
                return request.model_copy(deep=True)
            if request.status != "draft":
                raise BusinessRuleError("仅草稿状态的服务申请可以提交")
            updated = self._append_request_event(request, "submit", "submitted", "", "")
            bucket[request_id] = updated
            return updated.model_copy(deep=True)

    def withdraw_request(self, project_id: str, request_id: str, reason: str) -> ServiceRequest:
        with self._lock:
            bucket = self._request_bucket(project_id)
            request = self._require_request(project_id, request_id)
            if request.status == "withdrawn":
                return request.model_copy(deep=True)
            if request.status != "submitted":
                raise BusinessRuleError("仅已提交的服务申请可以撤回")
            updated = self._append_request_event(request, "withdraw", "withdrawn", "", reason)
            bucket[request_id] = updated
            return updated.model_copy(deep=True)

    # ---------- 后勤任务 ----------
    def list_tasks(
        self,
        project_id: str,
        *,
        status: str | None = None,
        assignee: str | None = None,
        department: str | None = None,
        overdue: bool | None = None,
        search: str | None = None,
    ) -> list[LogisticsTask]:
        now = _now()
        with self._lock:
            items = list(self._task_bucket(project_id).values())

        def is_overdue(item: LogisticsTask) -> bool:
            return item.planned_completion_at < now and item.status not in _TERMINAL_TASK_STATUSES

        if status:
            items = [item for item in items if item.status == status]
        if assignee:
            items = [item for item in items if item.assignee == assignee]
        if department:
            items = [item for item in items if item.department == department]
        if overdue is not None:
            items = [item for item in items if is_overdue(item) == overdue]
        if search:
            term = search.strip().casefold()
            items = [
                item
                for item in items
                if self._search_hit(
                    (item.code, item.title, item.description, item.assignee, item.department),
                    term,
                )
            ]
        return [item.model_copy(deep=True) for item in sorted(items, key=lambda x: x.code)]

    def create_task(self, project_id: str, data: TaskDispatchInput) -> LogisticsTask:
        with self._lock:
            request = self._require_request(project_id, data.request_id)
            if request.status != "submitted":
                raise BusinessRuleError("仅已提交的服务申请可以派发生成任务")
            if any(
                task.request_id == request.id and task.status not in _TERMINAL_TASK_STATUSES
                for task in self._task_bucket(project_id).values()
            ):
                raise ConflictError("该服务申请已存在进行中的后勤任务")
            now = _now()
            task = LogisticsTask(
                id=uuid4().hex,
                project_id=project_id,
                code=self._next_code(project_id, "task"),
                request_id=request.id,
                request_code=request.code,
                title=f"{request.code} 后勤任务",
                description=request.content,
                assignee=data.assignee,
                department=data.department,
                planned_completion_at=_aware(data.planned_completion_at),
                status="pending",
                return_reason="",
                dispatched_at=now,
                created_at=now,
                updated_at=now,
            )
            event = TaskEvent(action="dispatch", operator="", note=data.note, created_at=now)
            task = task.model_copy(update={"events": [event]})
            # 全部校验通过后再写入：任务与申请状态同时落盘，失败不留部分数据
            self._task_bucket(project_id)[task.id] = task
            updated_request = self._append_request_event(
                request, "convert", "converted", "", "派发后勤任务"
            )
            self._request_bucket(project_id)[request.id] = updated_request
            return task.model_copy(deep=True)

    def get_task(self, project_id: str, task_id: str) -> LogisticsTask:
        with self._lock:
            return self._require_task(project_id, task_id).model_copy(deep=True)

    def _update_task(
        self,
        project_id: str,
        task: LogisticsTask,
        *,
        status: TaskStatus,
        action: str,
        operator: str,
        note: str,
        **changes: Any,
    ) -> LogisticsTask:
        event = TaskEvent(action=action, operator=operator, note=note, created_at=_now())
        updated = task.model_copy(
            update={
                "status": status,
                "events": [*task.events, event],
                "updated_at": _now(),
                **changes,
            }
        )
        self._task_bucket(project_id)[task.id] = updated
        return updated

    def start_task(self, project_id: str, task_id: str, data: TaskNoteInput) -> LogisticsTask:
        with self._lock:
            task = self._require_task(project_id, task_id)
            if task.status == "processing":
                return task.model_copy(deep=True)
            if task.status != "pending":
                raise BusinessRuleError("仅待开始(pending)的任务可以开始执行")
            updated = self._update_task(
                project_id,
                task,
                status="processing",
                action="start",
                operator=data.operator,
                note=data.note,
                started_at=_now(),
            )
            return updated.model_copy(deep=True)

    def complete_task(self, project_id: str, task_id: str, data: TaskNoteInput) -> LogisticsTask:
        with self._lock:
            task = self._require_task(project_id, task_id)
            if task.status == "pending_acceptance":
                return task.model_copy(deep=True)
            if task.status != "processing":
                raise BusinessRuleError("仅执行中(processing)的任务可以完成提交")
            updated = self._update_task(
                project_id,
                task,
                status="pending_acceptance",
                action="complete",
                operator=data.operator,
                note=data.note,
                completed_at=_now(),
            )
            return updated.model_copy(deep=True)

    def accept_task(self, project_id: str, task_id: str, data: TaskNoteInput) -> LogisticsTask:
        with self._lock:
            task = self._require_task(project_id, task_id)
            if task.status == "completed":
                # 幂等：重复验收不追加事件、不改变已完成任务
                return task.model_copy(deep=True)
            if task.status != "pending_acceptance":
                raise BusinessRuleError("仅待验收(pending_acceptance)的任务可以验收")
            updated = self._update_task(
                project_id,
                task,
                status="completed",
                action="accept",
                operator=data.operator,
                note=data.note,
                accepted_at=_now(),
            )
            return updated.model_copy(deep=True)

    def return_task(self, project_id: str, task_id: str, data: TaskReasonInput) -> LogisticsTask:
        with self._lock:
            task = self._require_task(project_id, task_id)
            allowed = {"pending", "processing", "pending_acceptance"}
            if task.status == "pending":
                return task.model_copy(deep=True)
            if task.status not in allowed:
                raise BusinessRuleError("当前任务状态不允许退回")
            updated = self._update_task(
                project_id,
                task,
                status="pending",
                action="return",
                operator=data.operator,
                note=data.reason,
                return_reason=data.reason,
            )
            return updated.model_copy(deep=True)

    def cancel_task(self, project_id: str, task_id: str, data: TaskReasonInput) -> LogisticsTask:
        with self._lock:
            task = self._require_task(project_id, task_id)
            if task.status == "cancelled":
                return task.model_copy(deep=True)
            if task.status in _TERMINAL_TASK_STATUSES:
                raise BusinessRuleError("已完成或已取消的任务不能再取消")
            updated = self._update_task(
                project_id,
                task,
                status="cancelled",
                action="cancel",
                operator=data.operator,
                note=data.reason,
                cancelled_at=_now(),
            )
            return updated.model_copy(deep=True)

    # ---------- 维修维护 ----------
    def list_maintenances(
        self,
        project_id: str,
        *,
        facility_id: str | None = None,
        status: str | None = None,
        search: str | None = None,
    ) -> list[Maintenance]:
        with self._lock:
            items = list(self._maintenance_bucket(project_id).values())
        if facility_id:
            items = [item for item in items if item.facility_id == facility_id]
        if status:
            items = [item for item in items if item.status == status]
        if search:
            term = search.strip().casefold()
            items = [
                item
                for item in items
                if self._search_hit(
                    (item.code, item.facility_name, item.issue_description, item.assignee),
                    term,
                )
            ]
        return [item.model_copy(deep=True) for item in sorted(items, key=lambda x: x.code)]

    def create_maintenance(self, project_id: str, data: MaintenanceInput) -> Maintenance:
        with self._lock:
            facility = self._require_facility(project_id, data.facility_id)
            if data.resource_id is not None:
                self._require_resource(project_id, data.resource_id)
            if data.linked_task_id is not None:
                self._require_task(project_id, data.linked_task_id)
            if data.linked_inspection_id is not None:
                self._require_inspection(project_id, data.linked_inspection_id)
            duplicate = next(
                (
                    item
                    for item in self._maintenance_bucket(project_id).values()
                    if item.facility_id == facility.id
                    and item.status in _ACTIVE_MAINTENANCE_STATUSES
                ),
                None,
            )
            if duplicate is not None:
                raise ConflictError(
                    f"设施 {facility.name} 已存在进行中的维修单 {duplicate.code}，"
                    "完成或取消后才能再次报修"
                )
            now = _now()
            maintenance = Maintenance(
                **data.model_dump(),
                id=uuid4().hex,
                project_id=project_id,
                code=self._next_code(project_id, "maintenance"),
                facility_name=facility.name,
                status="pending",
                created_at=now,
                updated_at=now,
            )
            self._maintenance_bucket(project_id)[maintenance.id] = maintenance
            return maintenance.model_copy(deep=True)

    def get_maintenance(self, project_id: str, maintenance_id: str) -> Maintenance:
        with self._lock:
            return self._require_maintenance(project_id, maintenance_id).model_copy(deep=True)

    def _append_maintenance_event(
        self,
        maintenance: Maintenance,
        action: str,
        operator: str,
        note: str,
        **changes: Any,
    ) -> Maintenance:
        event = MaintenanceEvent(action=action, operator=operator, note=note, created_at=_now())
        updated = maintenance.model_copy(
            update={
                "events": [*maintenance.events, event],
                "updated_at": _now(),
                **changes,
            }
        )
        self._maintenance_bucket(maintenance.project_id)[maintenance.id] = updated
        return updated

    def dispatch_maintenance(
        self, project_id: str, maintenance_id: str, data: MaintenanceDispatchInput
    ) -> Maintenance:
        with self._lock:
            maintenance = self._require_maintenance(project_id, maintenance_id)
            if maintenance.status not in {"pending", "processing"}:
                raise BusinessRuleError("仅待处理或处理中的维修单可以派工")
            # 派工只记录负责人，保持待处理状态直到正式开始
            updated = self._append_maintenance_event(
                maintenance,
                "dispatch",
                data.operator,
                data.note,
                assignee=data.assignee,
            )
            return updated.model_copy(deep=True)

    def start_maintenance(
        self, project_id: str, maintenance_id: str, data: TaskNoteInput
    ) -> Maintenance:
        with self._lock:
            maintenance = self._require_maintenance(project_id, maintenance_id)
            if maintenance.status == "processing":
                return maintenance.model_copy(deep=True)
            if maintenance.status != "pending":
                raise BusinessRuleError("仅待处理(pending)的维修单可以开始")
            facility = self._require_facility(project_id, maintenance.facility_id)
            before_status = facility.status
            self._set_facility_status(
                project_id,
                facility,
                "repairing",
                "maintenance_start",
                data.operator,
                f"维修单 {maintenance.code} 开始",
            )
            updated = self._append_maintenance_event(
                maintenance,
                "start",
                data.operator,
                data.note,
                status="processing",
                start_at=_now(),
                before_status=before_status,
            )
            return updated.model_copy(deep=True)

    def complete_maintenance(
        self, project_id: str, maintenance_id: str, data: MaintenanceCompleteInput
    ) -> Maintenance:
        with self._lock:
            maintenance = self._require_maintenance(project_id, maintenance_id)
            if maintenance.status == "completed":
                return maintenance.model_copy(deep=True)
            if maintenance.status != "processing":
                raise BusinessRuleError("仅处理中(processing)的维修单可以完成")
            facility = self._require_facility(project_id, maintenance.facility_id)
            self._set_facility_status(
                project_id,
                facility,
                data.after_status,
                "maintenance_complete",
                data.operator,
                f"维修单 {maintenance.code} 完成",
            )
            updated = self._append_maintenance_event(
                maintenance,
                "complete",
                data.operator,
                data.result,
                status="completed",
                complete_at=_now(),
                repair_materials=data.repair_materials,
                cost=_money(data.cost),
                result=data.result,
                after_status=data.after_status,
            )
            return updated.model_copy(deep=True)

    def accept_maintenance(
        self, project_id: str, maintenance_id: str, data: MaintenanceAcceptInput
    ) -> Maintenance:
        with self._lock:
            maintenance = self._require_maintenance(project_id, maintenance_id)
            if maintenance.status == "accepted":
                return maintenance.model_copy(deep=True)
            if maintenance.status != "completed":
                raise BusinessRuleError("仅已完成(completed)的维修单可以验收")
            updated = self._append_maintenance_event(
                maintenance,
                "accept",
                data.operator,
                data.acceptance_note,
                status="accepted",
                acceptance_note=data.acceptance_note,
            )
            return updated.model_copy(deep=True)

    # ---------- 巡检 ----------
    def list_inspections(
        self,
        project_id: str,
        *,
        status: str | None = None,
        facility_id: str | None = None,
        area: str | None = None,
    ) -> list[Inspection]:
        with self._lock:
            items = list(self._inspection_bucket(project_id).values())
        if status:
            items = [item for item in items if item.status == status]
        if facility_id:
            items = [item for item in items if item.facility_id == facility_id]
        if area:
            items = [item for item in items if item.area == area]
        return [item.model_copy(deep=True) for item in sorted(items, key=lambda x: x.code)]

    def create_inspection(self, project_id: str, data: InspectionInput) -> Inspection:
        with self._lock:
            if data.facility_id is not None:
                self._require_facility(project_id, data.facility_id)
            now = _now()
            inspection = Inspection(
                **data.model_dump(),
                id=uuid4().hex,
                project_id=project_id,
                code=self._next_code(project_id, "inspection"),
                status="draft",
                created_at=now,
                updated_at=now,
            )
            self._inspection_bucket(project_id)[inspection.id] = inspection
            return inspection.model_copy(deep=True)

    def get_inspection(self, project_id: str, inspection_id: str) -> Inspection:
        with self._lock:
            return self._require_inspection(project_id, inspection_id).model_copy(deep=True)

    def update_inspection(
        self, project_id: str, inspection_id: str, patch: InspectionPatch
    ) -> Inspection:
        with self._lock:
            bucket = self._inspection_bucket(project_id)
            inspection = self._require_inspection(project_id, inspection_id)
            if inspection.status not in {"draft", "scheduled"}:
                raise BusinessRuleError("已完成的巡检记录不可编辑")
            changes = patch.model_dump(exclude_unset=True)
            if changes.get("facility_id") is not None:
                self._require_facility(project_id, changes["facility_id"])
            updated = self._patch(Inspection, inspection, {**changes, "updated_at": _now()})
            bucket[inspection_id] = updated
            return updated.model_copy(deep=True)

    def schedule_inspection(self, project_id: str, inspection_id: str) -> Inspection:
        with self._lock:
            bucket = self._inspection_bucket(project_id)
            inspection = self._require_inspection(project_id, inspection_id)
            if inspection.status == "scheduled":
                return inspection.model_copy(deep=True)
            if inspection.status != "draft":
                raise BusinessRuleError("仅草稿状态的巡检可以安排计划")
            updated = inspection.model_copy(
                update={"status": "scheduled", "scheduled_at": _now(), "updated_at": _now()}
            )
            bucket[inspection_id] = updated
            return updated.model_copy(deep=True)

    def complete_inspection(
        self, project_id: str, inspection_id: str, data: InspectionCompleteInput
    ) -> Inspection:
        with self._lock:
            bucket = self._inspection_bucket(project_id)
            inspection = self._require_inspection(project_id, inspection_id)
            if inspection.status == "completed":
                # 幂等：重复提交不覆盖已归档结果
                return inspection.model_copy(deep=True)
            if inspection.status != "scheduled":
                raise BusinessRuleError("仅已排期(scheduled)的巡检可以登记结果")
            line_ids = [item.id for item in data.items]
            if len(line_ids) != len(set(line_ids)):
                raise BusinessRuleError("巡检项编号不能重复")
            items = [InspectionItem(**item.model_dump()) for item in data.items]
            updated = inspection.model_copy(
                update={
                    "status": "completed",
                    "items": items,
                    "inspection_date": data.inspection_date,
                    "completed_at": _now(),
                    "updated_at": _now(),
                    "note": data.note or inspection.note,
                }
            )
            bucket[inspection_id] = updated
            return updated.model_copy(deep=True)

    def convert_inspection_maintenance(
        self, project_id: str, inspection_id: str, data: InspectionConvertInput
    ) -> Maintenance:
        with self._lock:
            inspection = self._require_inspection(project_id, inspection_id)
            if inspection.status != "completed":
                raise BusinessRuleError("仅已完成的巡检可以转换维修单")
            abnormal = [
                item for item in inspection.items if item.result in {"abnormal", "needs_repair"}
            ]
            if not abnormal:
                raise BusinessRuleError("巡检结果没有异常项，不能转换维修单")
            facility = self._require_facility(project_id, data.facility_id)
            duplicate = next(
                (
                    item
                    for item in self._maintenance_bucket(project_id).values()
                    if item.facility_id == facility.id
                    and item.status in _ACTIVE_MAINTENANCE_STATUSES
                ),
                None,
            )
            if duplicate is not None:
                raise ConflictError(f"设施 {facility.name} 已存在进行中的维修单 {duplicate.code}")
            problems = "；".join(
                f"{item.name}: {item.problem_description or item.result}" for item in abnormal
            )
            now = _now()
            maintenance = Maintenance(
                id=uuid4().hex,
                project_id=project_id,
                code=self._next_code(project_id, "maintenance"),
                facility_id=facility.id,
                facility_name=facility.name,
                applicant=data.applicant,
                issue_description=(
                    f"{data.issue_description}（来源巡检 {inspection.code}：{problems}）"
                ),
                assignee=data.assignee,
                repair_materials="",
                cost=ZERO_MONEY,
                status="pending",
                linked_inspection_id=inspection.id,
                created_at=now,
                updated_at=now,
            )
            self._maintenance_bucket(project_id)[maintenance.id] = maintenance
            updated_inspection = inspection.model_copy(
                update={
                    "converted_maintenance_ids": [
                        *inspection.converted_maintenance_ids,
                        maintenance.id,
                    ],
                    "updated_at": now,
                }
            )
            self._inspection_bucket(project_id)[inspection.id] = updated_inspection
            return maintenance.model_copy(deep=True)

    # ---------- 后勤费用 ----------
    @staticmethod
    def _month_of(value: DateType) -> str:
        return value.strftime("%Y-%m")

    def list_expenses(
        self,
        project_id: str,
        *,
        month: str | None = None,
        category: str | None = None,
        facility_id: str | None = None,
        department: str | None = None,
    ) -> list[Expense]:
        if month is not None and not _MONTH_PATTERN.fullmatch(month):
            raise BusinessRuleError("月份格式非法，应为 YYYY-MM")
        with self._lock:
            items = list(self._expense_bucket(project_id).values())
        if month:
            items = [item for item in items if self._month_of(item.occurred_on) == month]
        if category:
            items = [item for item in items if item.category == category]
        if facility_id:
            items = [item for item in items if item.facility_id == facility_id]
        if department:
            items = [item for item in items if item.department == department]
        return [item.model_copy(deep=True) for item in sorted(items, key=lambda x: x.code)]

    def create_expense(self, project_id: str, data: ExpenseInput) -> Expense:
        with self._lock:
            if data.facility_id is not None:
                self._require_facility(project_id, data.facility_id)
            now = _now()
            expense = Expense(
                **data.model_dump(),
                id=uuid4().hex,
                project_id=project_id,
                code=self._next_code(project_id, "expense"),
                status="draft",
                created_at=now,
                updated_at=now,
            )
            self._expense_bucket(project_id)[expense.id] = expense
            return expense.model_copy(deep=True)

    def get_expense(self, project_id: str, expense_id: str) -> Expense:
        with self._lock:
            return self._require_expense(project_id, expense_id).model_copy(deep=True)

    def update_expense(self, project_id: str, expense_id: str, patch: ExpensePatch) -> Expense:
        with self._lock:
            bucket = self._expense_bucket(project_id)
            expense = self._require_expense(project_id, expense_id)
            if expense.status != "draft":
                raise BusinessRuleError("仅草稿状态的费用可以编辑")
            changes = patch.model_dump(exclude_unset=True)
            if changes.get("facility_id") is not None:
                self._require_facility(project_id, changes["facility_id"])
            updated = self._patch(Expense, expense, {**changes, "updated_at": _now()})
            bucket[expense_id] = updated
            return updated.model_copy(deep=True)

    def confirm_expense(self, project_id: str, expense_id: str) -> Expense:
        with self._lock:
            bucket = self._expense_bucket(project_id)
            expense = self._require_expense(project_id, expense_id)
            if expense.status in {"confirmed", "adjusted"}:
                # 幂等：重复确认不改变记录
                return expense.model_copy(deep=True)
            updated = expense.model_copy(
                update={"status": "confirmed", "confirmed_at": _now(), "updated_at": _now()}
            )
            bucket[expense_id] = updated
            return updated.model_copy(deep=True)

    def adjust_expense(self, project_id: str, expense_id: str, data: ExpenseAdjustInput) -> Expense:
        with self._lock:
            bucket = self._expense_bucket(project_id)
            original = self._require_expense(project_id, expense_id)
            if original.status != "confirmed":
                raise BusinessRuleError("仅已确认的原始费用单可以调整")
            now = _now()
            # 调整生成一张全新的已确认费用单（金额为带符号更正额），原单仅状态变更
            adjustment = Expense(
                id=uuid4().hex,
                project_id=project_id,
                code=self._next_code(project_id, "expense"),
                category=original.category,
                amount=_money(data.amount),
                occurred_on=data.occurred_on,
                supplier=original.supplier,
                description=f"调整 {original.code}：{data.reason}",
                facility_id=original.facility_id,
                department=original.department,
                operator=data.operator,
                status="confirmed",
                adjustment_of_id=original.id,
                adjustment_reason=data.reason,
                confirmed_at=now,
                created_at=now,
                updated_at=now,
            )
            marked = original.model_copy(update={"status": "adjusted", "updated_at": now})
            bucket[adjustment.id] = adjustment
            bucket[original.id] = marked
            return adjustment.model_copy(deep=True)

    def expense_summary(self, project_id: str, *, month: str | None = None) -> ExpenseSummary:
        if month is not None and not _MONTH_PATTERN.fullmatch(month):
            raise BusinessRuleError("月份格式非法，应为 YYYY-MM")
        with self._lock:
            items = [
                item
                for item in self._expense_bucket(project_id).values()
                if item.status in {"confirmed", "adjusted"}
            ]
        if month:
            items = [item for item in items if self._month_of(item.occurred_on) == month]
        category_map: dict[str, list[Expense]] = {}
        month_map: dict[str, list[Expense]] = {}
        for item in items:
            category_map.setdefault(item.category, []).append(item)
            month_map.setdefault(self._month_of(item.occurred_on), []).append(item)
        by_category = [
            ExpenseCategorySummary(
                category=cast(ExpenseCategory, key),
                amount=_msum(expense.amount for expense in rows),
                count=len(rows),
            )
            for key, rows in sorted(category_map.items())
        ]
        by_month = [
            ExpenseMonthSummary(
                month=key,
                amount=_msum(expense.amount for expense in rows),
                count=len(rows),
            )
            for key, rows in sorted(month_map.items())
        ]
        return ExpenseSummary(
            project_id=project_id,
            by_category=by_category,
            by_month=by_month,
            total_amount=_msum(item.amount for item in items),
            total_count=len(items),
        )

    # ---------- 服务评价 ----------
    def list_evaluations(self, project_id: str) -> list[Evaluation]:
        with self._lock:
            items = list(self._evaluation_bucket(project_id).values())
        return [item.model_copy(deep=True) for item in sorted(items, key=lambda x: x.code)]

    def create_evaluation(self, project_id: str, data: EvaluationInput) -> Evaluation:
        with self._lock:
            task = self._require_task(project_id, data.task_id)
            if task.status != "completed":
                raise BusinessRuleError("仅已完成的后勤任务可以评价")
            if any(
                item.task_id == task.id for item in self._evaluation_bucket(project_id).values()
            ):
                raise ConflictError("该后勤任务已存在服务评价，不能重复评价")
            now = _now()
            evaluation = Evaluation(
                **data.model_dump(),
                id=uuid4().hex,
                project_id=project_id,
                code=self._next_code(project_id, "evaluation"),
                created_at=now,
                updated_at=now,
            )
            self._evaluation_bucket(project_id)[evaluation.id] = evaluation
            return evaluation.model_copy(deep=True)

    def evaluation_summary(self, project_id: str) -> EvaluationSummary:
        with self._lock:
            items = list(self._evaluation_bucket(project_id).values())
        distribution = {str(score): 0 for score in range(1, 6)}
        for item in items:
            distribution[str(item.score)] += 1
        average = (
            _money(Decimal(sum(item.score for item in items)) / Decimal(len(items)))
            if items
            else ZERO_MONEY
        )
        return EvaluationSummary(
            project_id=project_id,
            count=len(items),
            average_score=average,
            distribution=distribution,
        )

    # ---------- 总览 ----------
    def overview(self, project_id: str) -> LogisticsOverview:
        now = _now()
        current_month = self._month_of(now.date())
        with self._lock:
            resources = list(self._resource_bucket(project_id).values())
            facilities = list(self._facility_bucket(project_id).values())
            requests = list(self._request_bucket(project_id).values())
            tasks = list(self._task_bucket(project_id).values())
            maintenances = list(self._maintenance_bucket(project_id).values())
            inspections = list(self._inspection_bucket(project_id).values())
            expenses = list(self._expense_bucket(project_id).values())
            evaluations = list(self._evaluation_bucket(project_id).values())

        def count_by(items: list[Any], attribute: str) -> dict[str, int]:
            result: dict[str, int] = {}
            for item in items:
                key = str(getattr(item, attribute))
                result[key] = result.get(key, 0) + 1
            return result

        overdue_count = len(
            [
                task
                for task in tasks
                if task.planned_completion_at < now and task.status not in _TERMINAL_TASK_STATUSES
            ]
        )
        maintenance_completed = len(
            [item for item in maintenances if item.status in {"completed", "accepted"}]
        )
        inspection_completed = len([item for item in inspections if item.status == "completed"])
        abnormal_count = len(
            [
                item
                for inspection in inspections
                for item in inspection.items
                if item.result in {"abnormal", "needs_repair"}
            ]
        )
        month_expenses = [
            item
            for item in expenses
            if item.status in {"confirmed", "adjusted"}
            and self._month_of(item.occurred_on) == current_month
        ]
        maintenance_total = len(maintenances)
        inspection_total = len(inspections)

        def completion_rate(part: int, total: int) -> Decimal:
            if total == 0:
                return ZERO_MONEY
            return _money(Decimal(part) * Decimal("100") / Decimal(total))

        return LogisticsOverview(
            project_id=project_id,
            resource_count=len(resources),
            resources_by_status=count_by(resources, "status"),
            facility_count=len(facilities),
            facilities_by_status=count_by(facilities, "status"),
            pending_request_count=len([item for item in requests if item.status == "submitted"]),
            processing_task_count=len([item for item in tasks if item.status == "processing"]),
            pending_acceptance_task_count=len(
                [item for item in tasks if item.status == "pending_acceptance"]
            ),
            overdue_task_count=overdue_count,
            maintenance_total=maintenance_total,
            maintenance_completed=maintenance_completed,
            maintenance_completion_rate=completion_rate(maintenance_completed, maintenance_total),
            inspection_total=inspection_total,
            inspection_completed=inspection_completed,
            inspection_completion_rate=completion_rate(inspection_completed, inspection_total),
            inspection_abnormal_count=abnormal_count,
            expense_current_month_total=_msum(item.amount for item in month_expenses),
            evaluation_count=len(evaluations),
            evaluation_average_score=(
                _money(Decimal(sum(item.score for item in evaluations)) / Decimal(len(evaluations)))
                if evaluations
                else ZERO_MONEY
            ),
        )
