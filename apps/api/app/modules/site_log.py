"""施工日志与现场日报管理模块（运行时内存数据，不构成持久化或正式授权能力）。

业务口径：
- 施工日志是每日现场活动的**记录快照**，不是正式出库单、考勤表、设备费用单或工期计划。
- 关联 WBS / 劳务 / 设备 / 物料 / 质量 / 安全数据仅**只读校验项目归属**，不修改上游模块。
- 材料使用、人员投入、设备投入、工期影响均**不自动**写入对应上游正式台账。
- 日志编号在项目范围内唯一；状态机 draft / submitted / returned / archived。
- 系统当前没有正式身份授权，操作人统一标注「未建立身份」，不虚构人员身份。
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal
from threading import RLock
from typing import Any, Literal, Protocol
from uuid import uuid4

from pydantic import BaseModel, Field, model_validator

from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError
from app.modules.document import SiteLogDocumentLink

# ---------------------------------------------------------------------------
# 数值与校验辅助
# ---------------------------------------------------------------------------

MONEY_PLACES = 2
QUANTITY_PLACES = 2

WEEKDAYS = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]


def _decimal(value: Any, *, places: int = QUANTITY_PLACES, field: str = "") -> Decimal:
    """把输入规范化为非负 Decimal，统一四舍五入，禁止浮点直算。"""
    if isinstance(value, Decimal):
        raw = value
    elif isinstance(value, bool):
        raise BusinessRuleError(f"{field}不能为布尔值")
    elif isinstance(value, (int, float, str)):
        raw = Decimal(str(value))
    else:
        raise BusinessRuleError(f"{field}必须为数值")
    quantized = raw.quantize(Decimal(f"1e-{places}"), rounding=ROUND_HALF_UP)
    if quantized < 0:
        raise BusinessRuleError(f"{field}不得为负数")
    return quantized


def _money(value: Any, *, field: str = "") -> Decimal:
    return _decimal(value, places=MONEY_PLACES, field=field)


def _quantity(value: Any, *, field: str = "") -> Decimal:
    return _decimal(value, places=QUANTITY_PLACES, field=field)


def _now() -> datetime:
    return datetime.now(UTC)


def _operator_label() -> str:
    """当前无正式身份上下文，明确标注未建立身份，不虚构人员身份。"""
    return "未建立身份"


def _weekday(day: date) -> str:
    return WEEKDAYS[day.weekday()]


# ---------------------------------------------------------------------------
# 输入模型
# ---------------------------------------------------------------------------


class _NormalizedInput(BaseModel):
    @model_validator(mode="before")
    @classmethod
    def _normalize(cls, data: Any) -> Any:
        if isinstance(data, BaseModel):
            return data.model_dump()
        return data


class SiteLogInput(_NormalizedInput):
    """施工日志基本信息。"""

    log_date: date
    weather: str = Field(min_length=1, max_length=50)
    temperature: str | None = Field(default=None, max_length=30)
    construction_location: str = Field(min_length=1, max_length=200)
    construction_team: str = Field(default="", max_length=200)
    title: str = Field(min_length=1, max_length=200)
    overview: str = Field(default="", max_length=4000)
    supervisor_note: str = Field(default="", max_length=2000)

    @model_validator(mode="after")
    def _valid_date(self) -> SiteLogInput:
        # 施工日期必须有效（不早于项目起始是上层项目约束，这里保证日期可解析）
        if self.log_date is None:
            raise BusinessRuleError("施工日期必须有效")
        return self


class SiteLogPatch(_NormalizedInput):
    log_date: date | None = None
    weather: str | None = Field(default=None, min_length=1, max_length=50)
    temperature: str | None = Field(default=None, max_length=30)
    construction_location: str | None = Field(default=None, min_length=1, max_length=200)
    construction_team: str | None = Field(default=None, max_length=200)
    title: str | None = Field(default=None, min_length=1, max_length=200)
    overview: str | None = Field(default=None, max_length=4000)
    supervisor_note: str | None = Field(default=None, max_length=2000)


class WorkItemInput(_NormalizedInput):
    """当日施工内容。"""

    wbs_task_id: str | None = Field(default=None, max_length=64)
    construction_location: str = Field(default="", max_length=200)
    process: str = Field(default="", max_length=200)
    content: str = Field(default="", max_length=2000)
    planned_quantity: Decimal | None = None
    actual_quantity: Decimal | None = None
    unit: str = Field(default="", max_length=20)
    completion: str = Field(default="", max_length=200)
    construction_team: str = Field(default="", max_length=200)
    remark: str = Field(default="", max_length=2000)

    @model_validator(mode="after")
    def _quantities(self) -> WorkItemInput:
        self.planned_quantity = (
            _quantity(self.planned_quantity, field="计划完成量")
            if self.planned_quantity is not None
            else None
        )
        self.actual_quantity = (
            _quantity(self.actual_quantity, field="实际完成量")
            if self.actual_quantity is not None
            else None
        )
        return self


class LaborInput(_NormalizedInput):
    """人员投入记录（当日现场快照，不修改劳务考勤）。

    company_id / team_id 为可选的劳务组织只读关联；未关联时保留原有自由文本录入。
    """

    labor_company: str = Field(default="", max_length=200)
    team: str = Field(default="", max_length=200)
    company_id: str | None = Field(default=None, max_length=64)
    team_id: str | None = Field(default=None, max_length=64)
    trade: str = Field(default="", max_length=100)
    attendance_count: int = Field(default=0, ge=0)
    working_count: int = Field(default=0, ge=0)
    absence_count: int = Field(default=0, ge=0)
    work_content: str = Field(default="", max_length=1000)
    # 该人员投入记录关联的 WBS 施工任务（证据追溯，不修改任务进度/考勤/工资）
    wbs_task_id: str | None = Field(default=None, max_length=64)
    remark: str = Field(default="", max_length=1000)


class EquipmentInput(_NormalizedInput):
    """机械设备投入记录（只读关联设备，不改变设备状态/费用）。"""

    equipment_id: str | None = Field(default=None, max_length=64)
    equipment_name: str = Field(default="", max_length=200)
    equipment_no: str = Field(default="", max_length=100)
    usage_location: str = Field(default="", max_length=200)
    machine_shift: Decimal | None = None
    usage_hours: Decimal | None = None
    work_status: str = Field(default="", max_length=200)
    fault_status: str = Field(default="", max_length=200)
    # 该设备投入记录关联的 WBS 施工任务（证据追溯，不修改任务进度/设备状态/费用）
    wbs_task_id: str | None = Field(default=None, max_length=64)
    remark: str = Field(default="", max_length=1000)

    @model_validator(mode="after")
    def _quantities(self) -> EquipmentInput:
        self.machine_shift = (
            _quantity(self.machine_shift, field="使用台班")
            if self.machine_shift is not None
            else None
        )
        self.usage_hours = (
            _quantity(self.usage_hours, field="使用时长") if self.usage_hours is not None else None
        )
        return self


class MaterialUseInput(_NormalizedInput):
    """材料使用记录（现场消耗记录，不自动扣减库存、不重复计入出库台账）。"""

    material_id: str | None = Field(default=None, max_length=64)
    material_name: str = Field(default="", max_length=200)
    specification: str = Field(default="", max_length=100)
    used_quantity: Decimal | None = None
    unit: str = Field(default="", max_length=20)
    usage_location: str = Field(default="", max_length=200)
    # 该物料使用记录关联的 WBS 施工任务（证据追溯，不修改任务进度/状态/库存）
    wbs_task_id: str | None = Field(default=None, max_length=64)
    remark: str = Field(default="", max_length=1000)

    @model_validator(mode="after")
    def _quantity(self) -> MaterialUseInput:
        self.used_quantity = (
            _quantity(self.used_quantity, field="使用数量")
            if self.used_quantity is not None
            else None
        )
        return self


class QualitySafetyInput(_NormalizedInput):
    """质量与安全情况。"""

    quality_check: str = Field(default="", max_length=2000)
    quality_issue_desc: str = Field(default="", max_length=2000)
    quality_rectify: str = Field(default="", max_length=2000)
    quality_issue_id: str | None = Field(default=None, max_length=64)
    safety_check: str = Field(default="", max_length=2000)
    safety_hazard_desc: str = Field(default="", max_length=2000)
    safety_rectify: str = Field(default="", max_length=2000)
    safety_issue_id: str | None = Field(default=None, max_length=64)
    emergency_events: str = Field(default="", max_length=2000)


class CoordinationInput(_NormalizedInput):
    """现场协调与异常事项。"""

    coordination_items: str = Field(default="", max_length=2000)
    design_issue: str = Field(default="", max_length=2000)
    construction_obstacle: str = Field(default="", max_length=2000)
    weather_impact: str = Field(default="", max_length=2000)
    work_stop: bool = False
    stop_reason: str = Field(default="", max_length=2000)
    days_affected: Decimal | None = None
    hours_affected: Decimal | None = None
    responsible_unit: str = Field(default="", max_length=200)
    handling_suggestion: str = Field(default="", max_length=2000)
    follow_up_status: str = Field(default="", max_length=100)

    @model_validator(mode="after")
    def _quantities(self) -> CoordinationInput:
        self.days_affected = (
            _quantity(self.days_affected, field="影响工期(天)")
            if self.days_affected is not None
            else None
        )
        self.hours_affected = (
            _quantity(self.hours_affected, field="影响工期(小时)")
            if self.hours_affected is not None
            else None
        )
        return self


class AttachmentInput(_NormalizedInput):
    """附件元数据（文件内容存 storage，不放进业务记录）。"""

    category: Literal["photo", "record", "inspection", "other"] = "other"
    file_name: str = Field(default="", max_length=255)
    content_type: str = Field(default="", max_length=100)
    storage_key: str = Field(default="", max_length=500)
    size: int = Field(default=0, ge=0)
    note: str = Field(default="", max_length=500)


class FileMeta(BaseModel):
    name: str = ""
    content_type: str = ""
    storage_key: str = ""
    size: int = 0


class SiteLogAttachment(BaseModel):
    id: str
    category: Literal["photo", "record", "inspection", "other"]
    file: FileMeta
    note: str = ""
    status: Literal["stored", "missing"] = "stored"
    created_at: datetime


# ---------------------------------------------------------------------------
# 持久化模型
# ---------------------------------------------------------------------------

LogStatus = Literal["draft", "submitted", "returned", "archived"]


class WorkItem(BaseModel):
    id: str
    wbs_task_id: str | None = None
    construction_location: str = ""
    process: str = ""
    content: str = ""
    planned_quantity: Decimal | None = None
    actual_quantity: Decimal | None = None
    unit: str = ""
    completion: str = ""
    construction_team: str = ""
    remark: str = ""


class LaborRecord(BaseModel):
    id: str
    labor_company: str = ""
    team: str = ""
    company_id: str | None = None
    team_id: str | None = None
    trade: str = ""
    attendance_count: int = 0
    working_count: int = 0
    absence_count: int = 0
    work_content: str = ""
    wbs_task_id: str | None = None
    remark: str = ""


class EquipmentRecord(BaseModel):
    id: str
    equipment_id: str | None = None
    equipment_name: str = ""
    equipment_no: str = ""
    usage_location: str = ""
    machine_shift: Decimal | None = None
    usage_hours: Decimal | None = None
    work_status: str = ""
    fault_status: str = ""
    wbs_task_id: str | None = None
    remark: str = ""


class MaterialUseRecord(BaseModel):
    id: str
    material_id: str | None = None
    material_name: str = ""
    specification: str = ""
    used_quantity: Decimal | None = None
    unit: str = ""
    usage_location: str = ""
    wbs_task_id: str | None = None
    remark: str = ""


class QualitySafetyRecord(BaseModel):
    id: str
    quality_check: str = ""
    quality_issue_desc: str = ""
    quality_rectify: str = ""
    quality_issue_id: str | None = None
    safety_check: str = ""
    safety_hazard_desc: str = ""
    safety_rectify: str = ""
    safety_issue_id: str | None = None
    emergency_events: str = ""


class CoordinationRecord(BaseModel):
    id: str
    coordination_items: str = ""
    design_issue: str = ""
    construction_obstacle: str = ""
    weather_impact: str = ""
    work_stop: bool = False
    stop_reason: str = ""
    days_affected: Decimal | None = None
    hours_affected: Decimal | None = None
    responsible_unit: str = ""
    handling_suggestion: str = ""
    follow_up_status: str = ""


class StatusEvent(BaseModel):
    id: str
    action: str
    from_status: LogStatus
    to_status: LogStatus
    comment: str = ""
    operator: str
    created_at: datetime


class WbsTaskBrief(BaseModel):
    """WBS 任务只读摘要，用于施工日志详情展示关联任务；不修改 WBS 业务数据。"""

    id: str
    code: str
    name: str
    level: int = 1
    status: str = ""
    planned_start: date | None = None
    planned_end: date | None = None


class SiteLog(BaseModel):
    id: str
    project_id: str
    log_no: str
    log_date: date
    weekday: str = ""
    weather: str
    temperature: str | None = None
    construction_location: str
    construction_team: str = ""
    title: str
    overview: str = ""
    supervisor_note: str = ""
    status: LogStatus = "draft"
    wbs_task_ids: list[str] = Field(default_factory=list)
    wbs_tasks: list[WbsTaskBrief] = Field(default_factory=list)
    work_items: list[WorkItem] = Field(default_factory=list)
    labor_records: list[LaborRecord] = Field(default_factory=list)
    equipment_records: list[EquipmentRecord] = Field(default_factory=list)
    material_records: list[MaterialUseRecord] = Field(default_factory=list)
    quality_safety: list[QualitySafetyRecord] = Field(default_factory=list)
    coordination: list[CoordinationRecord] = Field(default_factory=list)
    attachments: list[SiteLogAttachment] = Field(default_factory=list)
    events: list[StatusEvent] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class SiteLogTestingSample(BaseModel):
    """施工日志详情中的试验检测取样只读摘要（不表示正式检测报告或结论）。"""

    sample_id: str
    sample_no: str
    sample_date: date
    sample_name: str
    specification: str
    batch_no: str
    sample_quantity: Decimal | None = None
    unit: str
    sample_location: str
    material_id: str | None = None
    procurement_order_id: str | None = None
    status: str
    sample_note: str


class SiteLogSafetyInspection(BaseModel):
    """施工日志详情中的安全检查只读摘要（不改变检查、隐患或整改状态）。"""

    inspection_id: str
    code: str
    type: str
    title: str
    inspected_at: datetime
    location: str
    result: str
    status: str | None = None
    inspector: str
    issue_count: int


class SiteLogSafetyIssue(BaseModel):
    """施工日志关联安全检查所产生的隐患与整改进展只读摘要。"""

    issue_id: str
    code: str
    title: str
    type: str
    severity: str
    location: str
    responsible_unit: str
    responsible_person: str
    rectification_deadline: date
    status: str
    inspection_id: str | None = None
    inspection_code: str | None = None
    rectification_id: str | None = None
    rectification_code: str | None = None
    rectification_status: str | None = None
    rectification_completed_at: datetime | None = None
    rectification_completion_description: str | None = None
    review_id: str | None = None
    review_code: str | None = None
    review_result: str | None = None
    review_reviewed_at: date | None = None
    review_opinion: str | None = None


class SiteLogSubcontractRecord(BaseModel):
    """施工日志关联的分包履约记录只读摘要；仅按显式 site_log_id 精确匹配。"""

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


class SiteLogDetail(SiteLog):
    testing_samples: list[SiteLogTestingSample] = Field(default_factory=list)
    safety_inspections: list[SiteLogSafetyInspection] = Field(default_factory=list)
    safety_issues: list[SiteLogSafetyIssue] = Field(default_factory=list)
    subcontract_records: list[SiteLogSubcontractRecord] = Field(default_factory=list)
    documents: list[SiteLogDocumentLink] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# 统计模型
# ---------------------------------------------------------------------------


class DateCount(BaseModel):
    log_date: date
    count: int


class TeamCount(BaseModel):
    team: str
    count: int


class LocationCount(BaseModel):
    location: str
    count: int


class TrendPoint(BaseModel):
    log_date: date
    value: int


class MaterialSummary(BaseModel):
    material_name: str
    unit: str
    total_quantity: Decimal
    count: int


class SiteLogStatistics(BaseModel):
    total: int
    draft: int
    submitted: int
    returned: int
    archived: int
    by_date: list[DateCount]
    by_team: list[TeamCount]
    by_location: list[LocationCount]
    labor_trend: list[TrendPoint]
    equipment_trend: list[TrendPoint]
    material_summary: list[MaterialSummary]
    stop_count: int
    abnormal_count: int


# ---------------------------------------------------------------------------
# 关联 Lookup（只读，用于校验项目归属）
# ---------------------------------------------------------------------------


class WbsLookup(Protocol):
    def __call__(self, project_id: str, task_id: str) -> Any: ...


class LaborLookup(Protocol):
    def __call__(self, project_id: str, person_id: str) -> Any: ...


class LaborCompanyLookup(Protocol):
    def __call__(self, project_id: str, company_id: str) -> Any: ...


class LaborTeamLookup(Protocol):
    def __call__(self, project_id: str, team_id: str) -> Any: ...


class EquipmentLookup(Protocol):
    def __call__(self, project_id: str, equipment_id: str) -> Any: ...


class MaterialLookup(Protocol):
    def __call__(self, project_id: str, material_id: str) -> Any: ...


class QualityIssueLookup(Protocol):
    def __call__(self, project_id: str, issue_id: str) -> Any: ...


class SafetyIssueLookup(Protocol):
    def __call__(self, project_id: str, issue_id: str) -> Any: ...


class TestingSampleLookup(Protocol):
    def __call__(self, project_id: str, site_log_id: str) -> list[SiteLogTestingSample]: ...


class SafetyInspectionLookup(Protocol):
    def __call__(self, project_id: str, site_log_id: str) -> list[SiteLogSafetyInspection]: ...


class SiteLogSafetyIssueLookup(Protocol):
    def __call__(self, project_id: str, site_log_id: str) -> list[SiteLogSafetyIssue]: ...


class SubcontractRecordLookup(Protocol):
    def __call__(
        self, project_id: str, site_log_id: str
    ) -> list[SiteLogSubcontractRecord]: ...


class DocumentSummaryLookup(Protocol):
    def __call__(self, project_id: str, site_log_id: str) -> list[SiteLogDocumentLink]: ...


class ProjectExists(Protocol):
    def __call__(self, project_id: str) -> bool: ...


class SiteLogRepository(Protocol):
    def list_logs(
        self,
        project_id: str,
        *,
        log_date: date | None = None,
        status: LogStatus | None = None,
        search: str | None = None,
    ) -> list[SiteLog]: ...
    def get_log(self, project_id: str, log_id: str) -> SiteLogDetail: ...
    def list_raw_logs(self, project_id: str) -> list[SiteLog]: ...
    def get_raw_log(self, project_id: str, log_id: str) -> SiteLog: ...
    def create_log(self, project_id: str, data: SiteLogInput) -> SiteLogDetail: ...
    def update_log(self, project_id: str, log_id: str, data: SiteLogPatch) -> SiteLogDetail: ...
    def link_wbs_tasks(
        self, project_id: str, log_id: str, task_ids: list[str]
    ) -> SiteLogDetail: ...
    def unlink_wbs_task(
        self, project_id: str, log_id: str, task_id: str
    ) -> SiteLogDetail: ...
    def submit_log(self, project_id: str, log_id: str, comment: str) -> SiteLogDetail: ...
    def return_log(self, project_id: str, log_id: str, comment: str) -> SiteLogDetail: ...
    def archive_log(self, project_id: str, log_id: str, comment: str) -> SiteLogDetail: ...
    def add_work_item(self, project_id: str, log_id: str, data: WorkItemInput) -> SiteLogDetail: ...
    def remove_work_item(self, project_id: str, log_id: str, item_id: str) -> SiteLogDetail: ...
    def set_labor_records(
        self, project_id: str, log_id: str, items: list[LaborInput]
    ) -> SiteLogDetail: ...
    def set_equipment_records(
        self, project_id: str, log_id: str, items: list[EquipmentInput]
    ) -> SiteLogDetail: ...
    def set_material_records(
        self, project_id: str, log_id: str, items: list[MaterialUseInput]
    ) -> SiteLogDetail: ...
    def set_quality_safety(
        self, project_id: str, log_id: str, data: QualitySafetyInput
    ) -> SiteLogDetail: ...
    def set_coordination(
        self, project_id: str, log_id: str, data: CoordinationInput
    ) -> SiteLogDetail: ...
    def add_attachment(
        self, project_id: str, log_id: str, data: AttachmentInput
    ) -> SiteLogDetail: ...
    def remove_attachment(
        self, project_id: str, log_id: str, attachment_id: str
    ) -> SiteLogDetail: ...
    def statistics(self, project_id: str) -> SiteLogStatistics: ...


# ---------------------------------------------------------------------------
# 工具
# ---------------------------------------------------------------------------


def _new_id(prefix: str) -> str:
    """生成带业务前缀的 UUID4，保证进程内与跨进程唯一。"""
    return f"{prefix}-{uuid4()}"


def _event(
    action: str,
    from_status: LogStatus,
    to_status: LogStatus,
    comment: str,
    *,
    created_at: datetime | None = None,
) -> StatusEvent:
    return StatusEvent(
        id=_new_id("evt"),
        action=action,
        from_status=from_status,
        to_status=to_status,
        comment=comment,
        operator=_operator_label(),
        created_at=created_at or _now(),
    )


def _next_code(existing: list[str], width: int = 4) -> str:
    """从已有编号中提取尾部数字并递增，保证项目内编号唯一。"""
    nums: list[int] = []
    for code in existing:
        digits = "".join(ch for ch in code if ch.isdigit())
        if digits:
            nums.append(int(digits))
    return str(max(nums, default=0) + 1).zfill(width)


# ---------------------------------------------------------------------------
# InMemory Repository
# ---------------------------------------------------------------------------


class InMemorySiteLogRepository:
    """施工日志内存仓库。

    - 每个项目一个 bucket，严格 project_id 隔离。
    - 关联数据仅通过只读 lookup 校验项目归属，不修改上游。
    - 实例持有 RLock，所有读写与编号生成/写入、状态检查/更新/事件追加均在同一临界区内。
    - 对外返回 Pydantic 深拷贝，不暴露内部可变对象。
    - 锁顺序约定：所有跨仓储回调（WBS / 物料 / 设备 / 质量 / 安全 Lookup）一律在
      `_lock` 之外发起；`_lock` 内只做纯本地读写与深拷贝，不回调任何其它仓储。
      因此 WBS 持锁 → 本仓储原始快照（获取 `_lock`）时，不会有人持有 `_lock`
      反向等待 WBS 锁，锁图无环；同时原始快照与业务写入共用 `_lock`，
      读写严格互斥，深拷贝期间对象不会被并发修改。
    """

    def __init__(
        self,
        *,
        project_exists: ProjectExists,
        wbs_lookup: WbsLookup | None = None,
        labor_lookup: LaborLookup | None = None,
        labor_company_lookup: LaborCompanyLookup | None = None,
        labor_team_lookup: LaborTeamLookup | None = None,
        equipment_lookup: EquipmentLookup | None = None,
        material_lookup: MaterialLookup | None = None,
        quality_issue_lookup: QualityIssueLookup | None = None,
        safety_issue_lookup: SafetyIssueLookup | None = None,
        testing_sample_lookup: TestingSampleLookup | None = None,
        safety_inspection_lookup: SafetyInspectionLookup | None = None,
        site_log_safety_issue_lookup: SiteLogSafetyIssueLookup | None = None,
        subcontract_record_lookup: SubcontractRecordLookup | None = None,
        document_lookup: DocumentSummaryLookup | None = None,
    ) -> None:
        self._lock = RLock()
        self._logs: dict[str, dict[str, SiteLog]] = {}
        self._project_exists = project_exists
        self._wbs_lookup = wbs_lookup
        self._labor_lookup = labor_lookup
        self._labor_company_lookup = labor_company_lookup
        self._labor_team_lookup = labor_team_lookup
        self._equipment_lookup = equipment_lookup
        self._material_lookup = material_lookup
        self._quality_issue_lookup = quality_issue_lookup
        self._safety_issue_lookup = safety_issue_lookup
        self._testing_sample_lookup = testing_sample_lookup
        self._safety_inspection_lookup = safety_inspection_lookup
        self._site_log_safety_issue_lookup = site_log_safety_issue_lookup
        self._subcontract_record_lookup = subcontract_record_lookup
        self._document_lookup = document_lookup

    # ---- bucket helpers ----
    def _bucket(self, project_id: str) -> dict[str, SiteLog]:
        return self._logs.setdefault(project_id, {})

    def _require_project(self, project_id: str) -> None:
        if not self._project_exists(project_id):
            raise NotFoundError("项目不存在")

    def _require_log(self, project_id: str, log_id: str) -> SiteLog:
        bucket = self._bucket(project_id)
        log = bucket.get(log_id)
        if log is None:
            raise NotFoundError("施工日志不存在或不属于当前项目")
        return log

    def _writable(self, log: SiteLog) -> None:
        if log.status == "archived":
            raise BusinessRuleError("已归档日志禁止普通编辑，需先通过正规流程处理")
        if log.status == "submitted":
            raise BusinessRuleError("已提交日志禁止直接编辑，请先退回草稿修改")

    # ---- 关联项目归属校验（只读） ----
    def _check_wbs(self, project_id: str, task_id: str | None) -> None:
        if not task_id:
            return
        if not self._wbs_lookup:
            # 无法校验任务存在性与项目归属时明确失败，不得静默接受非法关联
            raise BusinessRuleError("WBS 任务校验不可用，无法关联施工任务")
        try:
            self._wbs_lookup(project_id, task_id)
        except NotFoundError as exc:
            raise BusinessRuleError("关联 WBS 任务不存在或不属于当前项目") from exc

    def _wbs_brief(self, project_id: str, task_id: str) -> WbsTaskBrief | None:
        if not self._wbs_lookup:
            return None
        try:
            task = self._wbs_lookup(project_id, task_id)
        except (NotFoundError, Exception):
            return None
        if task is None:
            return None
        return WbsTaskBrief(
            id=getattr(task, "id", task_id),
            code=getattr(task, "code", ""),
            name=getattr(task, "name", ""),
            level=int(getattr(task, "level", 1) or 1),
            status=getattr(task, "status", ""),
            planned_start=getattr(task, "planned_start", None),
            planned_end=getattr(task, "planned_end", None),
        )

    def _with_wbs_tasks(self, log: SiteLog) -> SiteLog:
        briefs = [
            b
            for b in (self._wbs_brief(log.project_id, tid) for tid in log.wbs_task_ids)
            if b is not None
        ]
        return log.model_copy(update={"wbs_tasks": briefs})

    def _locked(self, project_id: str, log_id: str) -> SiteLog:
        """在 `_lock` 内取日志深拷贝，用于锁外组装响应，避免锁外读到并发修改。"""
        with self._lock:
            self._require_project(project_id)
            return self._require_log(project_id, log_id).model_copy(deep=True)

    def _detail(self, log: SiteLog) -> SiteLogDetail:
        """锁外组装详情响应：此处才回调跨模块 Lookup，不持有本仓储业务锁。"""
        detail = SiteLogDetail.model_validate(self._with_wbs_tasks(log).model_dump())
        if self._testing_sample_lookup is not None:
            samples = self._testing_sample_lookup(log.project_id, log.id)
            detail.testing_samples = [item.model_copy(deep=True) for item in samples]
        if self._safety_inspection_lookup is not None:
            inspections = self._safety_inspection_lookup(log.project_id, log.id)
            detail.safety_inspections = [item.model_copy(deep=True) for item in inspections]
        if self._site_log_safety_issue_lookup is not None:
            issues = self._site_log_safety_issue_lookup(log.project_id, log.id)
            seen_issue_ids: set[str] = set()
            issue_summaries: list[SiteLogSafetyIssue] = []
            for item in issues:
                if item.issue_id in seen_issue_ids:
                    continue
                seen_issue_ids.add(item.issue_id)
                issue_summaries.append(item.model_copy(deep=True))
            detail.safety_issues = issue_summaries
        if self._subcontract_record_lookup is not None:
            records = self._subcontract_record_lookup(log.project_id, log.id)
            seen_record_ids: set[str] = set()
            record_summaries: list[SiteLogSubcontractRecord] = []
            for record in records:
                if record.record_id in seen_record_ids:
                    continue
                seen_record_ids.add(record.record_id)
                record_summaries.append(record.model_copy(deep=True))
            detail.subcontract_records = record_summaries
        if self._document_lookup is not None:
            documents = self._document_lookup(log.project_id, log.id)
            seen_document_ids: set[str] = set()
            document_summaries: list[SiteLogDocumentLink] = []
            for document in documents:
                if document.document_id in seen_document_ids:
                    continue
                seen_document_ids.add(document.document_id)
                document_summaries.append(document.model_copy(deep=True))
            detail.documents = document_summaries
        return detail

    def _check_equipment(self, project_id: str, equipment_id: str | None) -> None:
        if equipment_id and self._equipment_lookup:
            try:
                self._equipment_lookup(project_id, equipment_id)
            except NotFoundError as exc:
                raise BusinessRuleError("关联设备不存在或不属于当前项目") from exc

    def _check_material(self, project_id: str, material_id: str | None) -> None:
        if material_id and self._material_lookup:
            try:
                self._material_lookup(project_id, material_id)
            except NotFoundError as exc:
                raise BusinessRuleError("关联物料不存在或不属于当前项目") from exc

    def _check_quality(self, project_id: str, issue_id: str | None) -> None:
        if issue_id and self._quality_issue_lookup:
            try:
                self._quality_issue_lookup(project_id, issue_id)
            except NotFoundError as exc:
                raise BusinessRuleError("关联质量问题不存在或不属于当前项目") from exc

    def _check_safety(self, project_id: str, issue_id: str | None) -> None:
        if issue_id and self._safety_issue_lookup:
            try:
                self._safety_issue_lookup(project_id, issue_id)
            except NotFoundError as exc:
                raise BusinessRuleError("关联安全隐患不存在或不属于当前项目") from exc

    def _resolve_labor_org(self, project_id: str, item: LaborInput) -> LaborInput:
        """锁外校验劳务组织关联并返回规范化后的输入，不修改劳务模块任何数据。"""
        company_id = item.company_id
        team_id = item.team_id
        labor_company = item.labor_company
        team = item.team
        company = None
        if company_id:
            company = self._resolve_labor_company(project_id, company_id, "关联劳务公司")
            if not labor_company:
                labor_company = getattr(company, "name", "")
        if team_id:
            if not self._labor_team_lookup:
                raise BusinessRuleError("劳务班组校验不可用，无法关联劳务班组")
            try:
                team_obj = self._labor_team_lookup(project_id, team_id)
            except NotFoundError as exc:
                raise BusinessRuleError("关联劳务班组不存在或不属于当前项目") from exc
            if getattr(team_obj, "project_id", project_id) != project_id:
                raise BusinessRuleError("关联劳务班组不属于当前项目")
            if getattr(team_obj, "status", None) != "active":
                raise BusinessRuleError("关联劳务班组已停用，无法建立新的关联")
            team_company_id = getattr(team_obj, "company_id", None)
            if company_id:
                if team_company_id != company_id:
                    raise BusinessRuleError("劳务班组不属于所选劳务公司")
            else:
                company_id = team_company_id
                if company_id:
                    derived_company = self._resolve_labor_company(
                        project_id, company_id, "班组所属劳务公司"
                    )
                    if not labor_company:
                        labor_company = getattr(team_obj, "company_name", "") or getattr(
                            derived_company, "name", ""
                        )
                elif not labor_company:
                    labor_company = getattr(team_obj, "company_name", "")
            if not team:
                team = getattr(team_obj, "name", "")
        return item.model_copy(
            update={
                "company_id": company_id,
                "team_id": team_id,
                "labor_company": labor_company,
                "team": team,
            }
        )

    def _resolve_labor_company(self, project_id: str, company_id: str, label: str) -> Any:
        """锁外校验劳务公司存在、属于当前项目且处于 active 状态。"""
        if not self._labor_company_lookup:
            raise BusinessRuleError("劳务公司校验不可用，无法关联劳务公司")
        try:
            company = self._labor_company_lookup(project_id, company_id)
        except NotFoundError as exc:
            raise BusinessRuleError(f"{label}不存在或不属于当前项目") from exc
        if getattr(company, "project_id", project_id) != project_id:
            raise BusinessRuleError(f"{label}不属于当前项目")
        if getattr(company, "status", None) != "active":
            raise BusinessRuleError(f"{label}已停用，无法建立新的关联")
        return company

    # ---- CRUD ----
    def list_logs(
        self,
        project_id: str,
        *,
        log_date: date | None = None,
        status: LogStatus | None = None,
        search: str | None = None,
    ) -> list[SiteLog]:
        with self._lock:
            self._require_project(project_id)
            items = [item.model_copy(deep=True) for item in self._bucket(project_id).values()]
            if log_date is not None:
                items = [item for item in items if item.log_date == log_date]
            if status is not None:
                items = [item for item in items if item.status == status]
            if search:
                needle = search.lower()
                items = [
                    item
                    for item in items
                    if needle in item.log_no.lower()
                    or needle in item.title.lower()
                    or needle in item.construction_location.lower()
                    or needle in item.construction_team.lower()
                ]
            items = sorted(items, key=lambda item: (item.log_date, item.log_no), reverse=True)
        # WBS 证据在锁外组装，避免持有业务锁时获取 WBS 锁
        return [self._detail(item) for item in items]

    def get_log(self, project_id: str, log_id: str) -> SiteLogDetail:
        return self._detail(self._locked(project_id, log_id))

    def list_raw_logs(self, project_id: str) -> list[SiteLog]:
        """原始只读快照：仅返回当前项目施工日志及其物料记录，不附加 WBS 证据、不回调 WBS。

        供 WBS 侧反向查询物料使用记录使用，避免 WBS 持锁 → 本仓储 → WBS 的递归与锁嵌套。
        返回深拷贝，调用方无法修改仓储内数据。

        并发安全：快照生成与业务写入共用 `_lock`，读写严格互斥，深拷贝期间对象不会被
        并发修改；`_lock` 内只做纯本地读取与深拷贝、不回调 WBS，因此 WBS 持锁调用本方法
        时不会形成锁反转，读取到的每份快照都取自某一时刻的完整业务对象。
        """
        with self._lock:
            self._require_project(project_id)
            items = sorted(
                list(self._bucket(project_id).values()),
                key=lambda item: (item.log_date, item.log_no),
                reverse=True,
            )
            return [item.model_copy(deep=True) for item in items]

    def get_raw_log(self, project_id: str, log_id: str) -> SiteLog:
        """原始只读单条快照：不附加 WBS 证据、不回调 WBS，返回深拷贝；同样持有 `_lock`。"""
        with self._lock:
            self._require_project(project_id)
            return self._require_log(project_id, log_id).model_copy(deep=True)

    def link_wbs_tasks(self, project_id: str, log_id: str, task_ids: list[str]) -> SiteLogDetail:
        # WBS 校验在业务锁之外完成，避免持有 SiteLog 锁时获取 WBS 锁
        with self._lock:
            self._require_project(project_id)
            log = self._require_log(project_id, log_id)
            self._writable(log)
            existing = set(log.wbs_task_ids)
            new_ids: list[str] = []
            for task_id in task_ids:
                if task_id in existing:
                    raise BusinessRuleError("该 WBS 任务已关联，请勿重复关联")
                if task_id in new_ids:
                    raise BusinessRuleError("同一 WBS 任务不得重复关联")
                new_ids.append(task_id)
        # 校验全部任务（存在 + 同项目），失败不写入
        for task_id in new_ids:
            self._check_wbs(project_id, task_id)
        with self._lock:
            self._require_project(project_id)
            log = self._require_log(project_id, log_id)
            self._writable(log)
            for task_id in new_ids:
                if task_id in log.wbs_task_ids:
                    raise BusinessRuleError("该 WBS 任务已关联，请勿重复关联")
            log.wbs_task_ids = sorted(set(log.wbs_task_ids) | set(new_ids))
            log.updated_at = _now()
        return self._detail(self._locked(project_id, log_id))

    def unlink_wbs_task(self, project_id: str, log_id: str, task_id: str) -> SiteLogDetail:
        with self._lock:
            self._require_project(project_id)
            log = self._require_log(project_id, log_id)
            self._writable(log)
            log.wbs_task_ids = [tid for tid in log.wbs_task_ids if tid != task_id]
            log.updated_at = _now()
        return self._detail(self._locked(project_id, log_id))

    def create_log(self, project_id: str, data: SiteLogInput) -> SiteLogDetail:
        with self._lock:
            self._require_project(project_id)
            bucket = self._bucket(project_id)
            existing_nos = [log.log_no for log in bucket.values()]
            log_no = "LOG-" + _next_code(existing_nos)
            now = _now()
            log = SiteLog(
                id=_new_id("sl"),
                project_id=project_id,
                log_no=log_no,
                log_date=data.log_date,
                weekday=_weekday(data.log_date),
                weather=data.weather,
                temperature=data.temperature,
                construction_location=data.construction_location,
                construction_team=data.construction_team,
                title=data.title,
                overview=data.overview,
                supervisor_note=data.supervisor_note,
                status="draft",
                events=[
                    _event(
                        "create", "draft", "draft", "创建草稿", created_at=now
                    )
                ],
                created_at=now,
                updated_at=now,
            )
            bucket[log.id] = log
        return self._detail(self._locked(project_id, log.id))

    def update_log(self, project_id: str, log_id: str, data: SiteLogPatch) -> SiteLogDetail:
        with self._lock:
            self._require_project(project_id)
            log = self._require_log(project_id, log_id)
            self._writable(log)
            patch = data.model_dump(exclude_unset=True)
            for field, value in patch.items():
                setattr(log, field, value)
            if "log_date" in patch:
                log.weekday = _weekday(log.log_date)
            log.updated_at = _now()
        return self._detail(self._locked(project_id, log_id))

    # ---- 状态流转 ----
    def submit_log(self, project_id: str, log_id: str, comment: str) -> SiteLogDetail:
        with self._lock:
            self._require_project(project_id)
            log = self._require_log(project_id, log_id)
            if log.status == "submitted":
                raise ConflictError("日志已提交，禁止重复提交")
            if log.status == "archived":
                raise BusinessRuleError("已归档日志不能提交")
            if log.status not in ("draft", "returned"):
                raise BusinessRuleError("当前状态不允许提交")
            from_status = log.status
            log.status = "submitted"
            log.events.append(_event("submit", from_status, "submitted", comment))
            log.updated_at = _now()
        return self._detail(self._locked(project_id, log_id))

    def return_log(self, project_id: str, log_id: str, comment: str) -> SiteLogDetail:
        with self._lock:
            self._require_project(project_id)
            log = self._require_log(project_id, log_id)
            if log.status != "submitted":
                raise BusinessRuleError("仅已提交日志可退回")
            log.status = "returned"
            log.events.append(_event("return", "submitted", "returned", comment))
            log.updated_at = _now()
        return self._detail(self._locked(project_id, log_id))

    def archive_log(self, project_id: str, log_id: str, comment: str) -> SiteLogDetail:
        with self._lock:
            self._require_project(project_id)
            log = self._require_log(project_id, log_id)
            if log.status != "submitted":
                raise BusinessRuleError("仅已提交日志可归档")
            if log.status == "archived":
                raise ConflictError("日志已归档")
            log.status = "archived"
            log.events.append(_event("archive", "submitted", "archived", comment))
            log.updated_at = _now()
        return self._detail(self._locked(project_id, log_id))

    # ---- 施工内容 ----
    def add_work_item(self, project_id: str, log_id: str, data: WorkItemInput) -> SiteLogDetail:
        with self._lock:
            self._require_project(project_id)
            self._writable(self._require_log(project_id, log_id))
        # WBS 校验在业务锁之外完成
        self._check_wbs(project_id, data.wbs_task_id)
        with self._lock:
            self._require_project(project_id)
            log = self._require_log(project_id, log_id)
            self._writable(log)
            item = WorkItem(id=_new_id("wi"), **data.model_dump())
            log.work_items.append(item)
            log.updated_at = _now()
        return self._detail(self._locked(project_id, log_id))

    def remove_work_item(self, project_id: str, log_id: str, item_id: str) -> SiteLogDetail:
        with self._lock:
            self._require_project(project_id)
            log = self._require_log(project_id, log_id)
            self._writable(log)
            log.work_items = [item for item in log.work_items if item.id != item_id]
            log.updated_at = _now()
        return self._detail(self._locked(project_id, log_id))

    # ---- 人员投入 ----
    def set_labor_records(
        self, project_id: str, log_id: str, items: list[LaborInput]
    ) -> SiteLogDetail:
        # 项目/日志存在性与可写状态在锁内先校验，随后释放锁再调用劳务 Lookup，
        # 严格遵守「不持有 SiteLog 锁调用 Labor」的锁顺序约定；校验全部通过后再原子写入。
        with self._lock:
            self._require_project(project_id)
            self._writable(self._require_log(project_id, log_id))
        resolved = [self._resolve_labor_org(project_id, item) for item in items]
        # 每条人员投入记录可关联一个 WBS 任务，未填写时保持为空；校验在锁外完成
        for item in items:
            self._check_wbs(project_id, item.wbs_task_id)
        with self._lock:
            self._require_project(project_id)
            log = self._require_log(project_id, log_id)
            self._writable(log)
            now = _now()
            log.labor_records = [
                LaborRecord(id=_new_id("lb"), **item.model_dump()) for item in resolved
            ]
            log.updated_at = now
        return self._detail(self._locked(project_id, log_id))

    # ---- 设备投入 ----
    def set_equipment_records(
        self, project_id: str, log_id: str, items: list[EquipmentInput]
    ) -> SiteLogDetail:
        with self._lock:
            self._require_project(project_id)
            self._writable(self._require_log(project_id, log_id))
        for item in items:
            self._check_equipment(project_id, item.equipment_id)
            # 每条设备投入记录可关联一个 WBS 任务，未填写时保持为空
            self._check_wbs(project_id, item.wbs_task_id)
        with self._lock:
            self._require_project(project_id)
            log = self._require_log(project_id, log_id)
            self._writable(log)
            log.equipment_records = [
                EquipmentRecord(id=_new_id("eq"), **item.model_dump()) for item in items
            ]
            log.updated_at = _now()
        return self._detail(self._locked(project_id, log_id))

    # ---- 材料使用 ----
    def set_material_records(
        self, project_id: str, log_id: str, items: list[MaterialUseInput]
    ) -> SiteLogDetail:
        # 第一阶段：锁外只读校验（WBS 任务存在性/项目归属），避免 SiteLog 持锁时获取 WBS 锁
        with self._lock:
            self._require_project(project_id)
            self._writable(self._require_log(project_id, log_id))
        for item in items:
            self._check_material(project_id, item.material_id)
            # 每条物料使用记录可关联一个 WBS 任务
            self._check_wbs(project_id, item.wbs_task_id)
        # 第二阶段：锁内原子写入，全部校验已通过，失败无部分写入
        with self._lock:
            self._require_project(project_id)
            log = self._require_log(project_id, log_id)
            self._writable(log)
            log.material_records = [
                MaterialUseRecord(id=_new_id("mt"), **item.model_dump()) for item in items
            ]
            log.updated_at = _now()
        # 第三阶段：锁外组装响应（读取 WBS 证据），避免 SiteLog 持锁时反向获取 WBS 锁
        return self._detail(self._locked(project_id, log_id))

    # ---- 质量与安全 ----
    def set_quality_safety(
        self, project_id: str, log_id: str, data: QualitySafetyInput
    ) -> SiteLogDetail:
        with self._lock:
            self._require_project(project_id)
            self._writable(self._require_log(project_id, log_id))
        self._check_quality(project_id, data.quality_issue_id)
        self._check_safety(project_id, data.safety_issue_id)
        with self._lock:
            self._require_project(project_id)
            log = self._require_log(project_id, log_id)
            self._writable(log)
            record = QualitySafetyRecord(id=_new_id("qs"), **data.model_dump())
            log.quality_safety = [record]
            log.updated_at = _now()
        return self._detail(self._locked(project_id, log_id))

    # ---- 现场协调 ----
    def set_coordination(
        self, project_id: str, log_id: str, data: CoordinationInput
    ) -> SiteLogDetail:
        with self._lock:
            self._require_project(project_id)
            log = self._require_log(project_id, log_id)
            self._writable(log)
            record = CoordinationRecord(id=_new_id("cd"), **data.model_dump())
            log.coordination = [record]
            log.updated_at = _now()
        return self._detail(self._locked(project_id, log_id))

    # ---- 附件 ----
    def add_attachment(self, project_id: str, log_id: str, data: AttachmentInput) -> SiteLogDetail:
        with self._lock:
            self._require_project(project_id)
            log = self._require_log(project_id, log_id)
            self._writable(log)
            attachment = SiteLogAttachment(
                id=_new_id("att"),
                category=data.category,
                file=FileMeta(
                    name=data.file_name,
                    content_type=data.content_type,
                    storage_key=data.storage_key,
                    size=data.size,
                ),
                note=data.note,
                created_at=_now(),
            )
            log.attachments.append(attachment)
            log.updated_at = _now()
        return self._detail(self._locked(project_id, log_id))

    def remove_attachment(self, project_id: str, log_id: str, attachment_id: str) -> SiteLogDetail:
        with self._lock:
            self._require_project(project_id)
            log = self._require_log(project_id, log_id)
            self._writable(log)
            log.attachments = [item for item in log.attachments if item.id != attachment_id]
            log.updated_at = _now()
        return self._detail(self._locked(project_id, log_id))

    # ---- 统计（真实日志） ----
    def statistics(self, project_id: str) -> SiteLogStatistics:
        with self._lock:
            self._require_project(project_id)
            logs = list(self._bucket(project_id).values())
            total = len(logs)

            def count_status(status: LogStatus) -> int:
                return sum(1 for log in logs if log.status == status)

            by_date_map: dict[date, int] = {}
            by_team_map: dict[str, int] = {}
            by_location_map: dict[str, int] = {}
            labor_trend_map: dict[date, int] = {}
            equipment_trend_map: dict[date, int] = {}
            material_map: dict[tuple[str, str], Decimal] = {}
            material_count_map: dict[tuple[str, str], int] = {}
            stop_count = 0
            abnormal_count = 0

            for log in logs:
                by_date_map[log.log_date] = by_date_map.get(log.log_date, 0) + 1
                by_team_map[log.construction_team] = by_team_map.get(log.construction_team, 0) + 1
                by_location_map[log.construction_location] = (
                    by_location_map.get(log.construction_location, 0) + 1
                )
                labor_trend_map[log.log_date] = labor_trend_map.get(log.log_date, 0) + sum(
                    record.attendance_count for record in log.labor_records
                )
                equipment_trend_map[log.log_date] = equipment_trend_map.get(log.log_date, 0) + len(
                    log.equipment_records
                )
                for record in log.material_records:
                    key = (record.material_name, record.unit)
                    quantity = record.used_quantity or Decimal("0")
                    material_map[key] = material_map.get(key, Decimal("0")) + quantity
                    material_count_map[key] = material_count_map.get(key, 0) + 1
                for coord in log.coordination:
                    if coord.work_stop:
                        stop_count += 1
                    if coord.days_affected or coord.hours_affected or coord.work_stop:
                        abnormal_count += 1

            def trend(mapping: dict[date, int]) -> list[TrendPoint]:
                return [
                    TrendPoint(log_date=key, value=value)
                    for key, value in sorted(mapping.items(), key=lambda pair: pair[0])
                ]

            material_summary = [
                MaterialSummary(
                    material_name=key[0],
                    unit=key[1],
                    total_quantity=value,
                    count=material_count_map.get(key, 0),
                )
                for key, value in sorted(material_map.items(), key=lambda pair: pair[0][0])
            ]

            return SiteLogStatistics(
                total=total,
                draft=count_status("draft"),
                submitted=count_status("submitted"),
                returned=count_status("returned"),
                archived=count_status("archived"),
                by_date=[
                    DateCount(log_date=key, count=value)
                    for key, value in sorted(by_date_map.items(), key=lambda pair: pair[0])
                ],
                by_team=[
                    TeamCount(team=key, count=value)
                    for key, value in sorted(
                        by_team_map.items(), key=lambda pair: (-pair[1], pair[0])
                    )
                ][:20],
                by_location=[
                    LocationCount(location=key, count=value)
                    for key, value in sorted(
                        by_location_map.items(), key=lambda pair: (-pair[1], pair[0])
                    )
                ][:20],
                labor_trend=trend(labor_trend_map),
                equipment_trend=trend(equipment_trend_map),
                material_summary=material_summary,
                stop_count=stop_count,
                abnormal_count=abnormal_count,
            )


# ---------------------------------------------------------------------------
# Service（编排 + 项目隔离）
# ---------------------------------------------------------------------------


class SiteLogService:
    """施工日志业务服务：封装仓库并统一项目隔离、状态机、统计口径。"""

    def __init__(self, repository: SiteLogRepository) -> None:
        self._repo = repository

    @property
    def repository(self) -> SiteLogRepository:
        return self._repo

    def list_logs(
        self,
        project_id: str,
        *,
        log_date: date | None = None,
        status: LogStatus | None = None,
        search: str | None = None,
    ) -> list[SiteLog]:
        return self._repo.list_logs(project_id, log_date=log_date, status=status, search=search)

    def get_log(self, project_id: str, log_id: str) -> SiteLogDetail:
        return self._repo.get_log(project_id, log_id)

    def create_log(self, project_id: str, data: SiteLogInput) -> SiteLogDetail:
        return self._repo.create_log(project_id, data)

    def update_log(self, project_id: str, log_id: str, data: SiteLogPatch) -> SiteLogDetail:
        return self._repo.update_log(project_id, log_id, data)

    def link_wbs_tasks(
        self, project_id: str, log_id: str, task_ids: list[str]
    ) -> SiteLogDetail:
        return self._repo.link_wbs_tasks(project_id, log_id, task_ids)

    def unlink_wbs_task(self, project_id: str, log_id: str, task_id: str) -> SiteLogDetail:
        return self._repo.unlink_wbs_task(project_id, log_id, task_id)

    def submit_log(self, project_id: str, log_id: str, comment: str) -> SiteLogDetail:
        return self._repo.submit_log(project_id, log_id, comment)

    def return_log(self, project_id: str, log_id: str, comment: str) -> SiteLogDetail:
        return self._repo.return_log(project_id, log_id, comment)

    def archive_log(self, project_id: str, log_id: str, comment: str) -> SiteLogDetail:
        return self._repo.archive_log(project_id, log_id, comment)

    def add_work_item(self, project_id: str, log_id: str, data: WorkItemInput) -> SiteLogDetail:
        return self._repo.add_work_item(project_id, log_id, data)

    def remove_work_item(self, project_id: str, log_id: str, item_id: str) -> SiteLogDetail:
        return self._repo.remove_work_item(project_id, log_id, item_id)

    def set_labor_records(
        self, project_id: str, log_id: str, items: list[LaborInput]
    ) -> SiteLogDetail:
        return self._repo.set_labor_records(project_id, log_id, items)

    def set_equipment_records(
        self, project_id: str, log_id: str, items: list[EquipmentInput]
    ) -> SiteLogDetail:
        return self._repo.set_equipment_records(project_id, log_id, items)

    def set_material_records(
        self, project_id: str, log_id: str, items: list[MaterialUseInput]
    ) -> SiteLogDetail:
        return self._repo.set_material_records(project_id, log_id, items)

    def set_quality_safety(
        self, project_id: str, log_id: str, data: QualitySafetyInput
    ) -> SiteLogDetail:
        return self._repo.set_quality_safety(project_id, log_id, data)

    def set_coordination(
        self, project_id: str, log_id: str, data: CoordinationInput
    ) -> SiteLogDetail:
        return self._repo.set_coordination(project_id, log_id, data)

    def add_attachment(self, project_id: str, log_id: str, data: AttachmentInput) -> SiteLogDetail:
        return self._repo.add_attachment(project_id, log_id, data)

    def remove_attachment(self, project_id: str, log_id: str, attachment_id: str) -> SiteLogDetail:
        return self._repo.remove_attachment(project_id, log_id, attachment_id)

    def statistics(self, project_id: str) -> SiteLogStatistics:
        return self._repo.statistics(project_id)


# ---------------------------------------------------------------------------
# 项目隔离适配（每个请求从 app.state 取最新仓库）
# ---------------------------------------------------------------------------


class AppStateSiteLogRepository:
    """把 app.state 上的各关联 lookup 与站点日志仓库桥接为最新只读快照。"""

    def __init__(self, state: Any) -> None:
        self._state = state

    @property
    def repo(self) -> InMemorySiteLogRepository:
        return self._state.site_log_repository

    def __getattr__(self, name: str) -> Any:
        return getattr(self.repo, name)
