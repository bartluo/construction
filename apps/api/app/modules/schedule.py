"""施工计划与关键线路管理模块（InMemory 演示存储，不使用数据库）。

本模块独立管理计划、计划任务、逻辑关系、里程碑、基准、变更与 CPM 结果；
对 WBS 仅通过只读 lookup 做存在性与项目归属校验，不修改 WBS Repository。
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from copy import deepcopy
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from threading import RLock
from typing import Any, Literal, Protocol
from uuid import uuid4

from pydantic import BaseModel, Field, ValidationError, field_serializer, model_validator

from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError
from app.modules.wbs import WbsTask

PLAN_TYPES = (
    "master",
    "level1",
    "level2",
    "level3",
    "monthly",
    "weekly",
    "special",
)
PLAN_STATUS = ("draft", "pending_review", "approved", "rejected", "published", "archived")
TASK_STATUS = ("not_started", "in_progress", "completed", "blocked")
RELATION_TYPES = ("FS", "SS", "FF", "SF")
MILESTONE_TYPES = ("milestone", "handover", "inspection", "opening", "closing", "other")
IMPORTANCE_LEVELS = ("low", "medium", "high", "critical")
CHANGE_STATUS = ("pending", "approved", "rejected", "executed")
RISK_LEVELS = ("low", "medium", "high", "critical")

STATUS_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "draft": ("pending_review",),
    "pending_review": ("approved", "rejected"),
    "approved": ("published", "draft"),
    "rejected": ("draft",),
    "published": ("archived",),
    "archived": (),
}

WbsLookup = Callable[[str, str], WbsTask]


class OperationInput(BaseModel):
    """写操作通用字段：操作人、原因、幂等键。"""

    operator: str | None = Field(default=None, max_length=100)
    reason: str | None = Field(default=None, max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=128)


class SchedulePlanInput(OperationInput):
    code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=200)
    plan_type: Literal["master", "level1", "level2", "level3", "monthly", "weekly", "special"]
    start_date: date
    end_date: date
    compiler: str = Field(min_length=1, max_length=100)
    compiled_date: date | None = None
    description: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def _validate_dates(self) -> SchedulePlanInput:
        if self.end_date < self.start_date:
            raise ValueError("计划完成日期不得早于开始日期")
        return self


class SchedulePlanPatch(OperationInput):
    name: str | None = Field(default=None, max_length=200)
    plan_type: (
        Literal["master", "level1", "level2", "level3", "monthly", "weekly", "special"] | None
    ) = None
    start_date: date | None = None
    end_date: date | None = None
    compiler: str | None = Field(default=None, max_length=100)
    compiled_date: date | None = None
    description: str | None = Field(default=None, max_length=2000)


class PlanCopyInput(OperationInput):
    code: str = Field(min_length=1, max_length=64)
    name: str | None = Field(default=None, max_length=200)
    start_date: date | None = None
    end_date: date | None = None


class PlanActionInput(OperationInput):
    result: Literal["approved", "rejected"] | None = None
    comment: str | None = Field(default=None, max_length=1000)


class StatusEvent(BaseModel):
    seq: int
    entity_type: str
    entity_id: str
    action: str
    from_status: str | None = None
    to_status: str | None = None
    actor: str | None = None
    reason: str | None = None
    at: datetime


class SchedulePlan(BaseModel):
    id: str
    project_id: str
    root_plan_id: str
    code: str
    name: str
    plan_type: str
    version: int
    start_date: date
    end_date: date
    compiler: str
    compiled_date: date | None = None
    description: str | None = None
    status: str
    predecessor_plan_id: str | None = None
    task_count: int = 0
    milestone_count: int = 0
    critical_duration: int | None = None
    current_variance: float = 0.0
    created_at: datetime
    updated_at: datetime


class ScheduleTaskInput(OperationInput):
    code: str = Field(min_length=1, max_length=64)
    wbs_task_id: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=200)
    parent_id: str | None = None
    start_date: date
    end_date: date
    duration_days: int | None = Field(default=None, ge=0)
    status: Literal["not_started", "in_progress", "completed", "blocked"] = "not_started"
    is_milestone: bool = False
    responsible_unit: str | None = Field(default=None, max_length=200)
    note: str | None = Field(default=None, max_length=1000)
    actual_start: date | None = None
    actual_end: date | None = None
    actual_percent: float = Field(default=0.0, ge=0, le=100)

    @model_validator(mode="after")
    def _validate_dates(self) -> ScheduleTaskInput:
        if self.end_date < self.start_date:
            raise ValueError("任务完成日期不得早于开始日期")
        if self.is_milestone and self.start_date != self.end_date:
            raise ValueError("里程碑开始日期与完成日期必须相同且工期为零")
        return self


class ScheduleTaskPatch(OperationInput):
    name: str | None = Field(default=None, max_length=200)
    parent_id: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    duration_days: int | None = Field(default=None, ge=0)
    status: Literal["not_started", "in_progress", "completed", "blocked"] | None = None
    is_milestone: bool | None = None
    responsible_unit: str | None = Field(default=None, max_length=200)
    note: str | None = Field(default=None, max_length=1000)
    actual_start: date | None = None
    actual_end: date | None = None
    actual_percent: float | None = Field(default=None, ge=0, le=100)


class ScheduleTask(BaseModel):
    id: str
    project_id: str
    plan_id: str
    code: str
    wbs_task_id: str
    wbs_task_code: str
    wbs_task_name: str
    name: str
    parent_id: str | None = None
    start_date: date
    end_date: date
    duration_days: int
    actual_start: date | None = None
    actual_end: date | None = None
    planned_percent: float = 0.0
    actual_percent: float = 0.0
    status: str
    is_milestone: bool
    is_critical: bool = False
    responsible_unit: str | None = None
    note: str | None = None
    created_at: datetime
    updated_at: datetime


class DependencyInput(OperationInput):
    predecessor_id: str = Field(min_length=1, max_length=64)
    successor_id: str = Field(min_length=1, max_length=64)
    relation_type: Literal["FS", "SS", "FF", "SF"]
    lag_days: int = Field(default=0, ge=-365, le=365)
    lead_days: int = Field(default=0, ge=-365, le=365)

    @model_validator(mode="after")
    def _validate_shift(self) -> DependencyInput:
        if self.lag_days > 0 and self.lead_days > 0:
            raise ValueError("同一关系不得同时设置正的 Lag 与 Lead")
        return self


class DependencyPatch(OperationInput):
    relation_type: Literal["FS", "SS", "FF", "SF"] | None = None
    lag_days: int | None = Field(default=None, ge=-365, le=365)
    lead_days: int | None = Field(default=None, ge=-365, le=365)


class Dependency(BaseModel):
    id: str
    project_id: str
    plan_id: str
    predecessor_id: str
    successor_id: str
    relation_type: str
    lag_days: int
    lead_days: int
    created_at: datetime
    updated_at: datetime
    reason: str | None = None


class MilestoneInput(OperationInput):
    name: str = Field(min_length=1, max_length=200)
    task_id: str | None = None
    planned_date: date
    milestone_type: Literal[
        "milestone", "handover", "inspection", "opening", "closing", "other"
    ] = "milestone"
    importance: Literal["low", "medium", "high", "critical"] = "medium"
    responsible_unit: str | None = Field(default=None, max_length=200)
    note: str | None = Field(default=None, max_length=1000)


class MilestonePatch(OperationInput):
    name: str | None = Field(default=None, max_length=200)
    task_id: str | None = None
    planned_date: date | None = None
    milestone_type: Literal[
        "milestone", "handover", "inspection", "opening", "closing", "other"
    ] | None = None
    importance: Literal["low", "medium", "high", "critical"] | None = None
    responsible_unit: str | None = Field(default=None, max_length=200)
    note: str | None = Field(default=None, max_length=1000)


class MilestoneCompleteInput(OperationInput):
    actual_date: date
    result: Literal["completed", "reopened"] = "completed"


class Milestone(BaseModel):
    id: str
    project_id: str
    plan_id: str
    code: str
    name: str
    task_id: str | None = None
    planned_date: date
    actual_date: date | None = None
    milestone_type: str
    importance: str
    responsible_unit: str | None = None
    note: str | None = None
    is_completed: bool = False
    variance_days: int | None = None
    created_at: datetime
    updated_at: datetime


class BaselineTask(BaseModel):
    task_id: str
    code: str
    name: str
    wbs_task_id: str
    parent_id: str | None = None
    start_date: date
    end_date: date
    duration_days: int
    is_milestone: bool
    responsible_unit: str | None = None


class BaselineInput(OperationInput):
    name: str = Field(min_length=1, max_length=200)
    effective_date: date
    description: str | None = Field(default=None, max_length=2000)


class BaselineSnapshot(BaseModel):
    id: str
    project_id: str
    plan_id: str
    root_plan_id: str
    version: int
    name: str
    effective_date: date
    description: str | None = None
    created_at: datetime
    operator: str | None = None
    task_count: int
    duration_days: int
    digest: str
    tasks: list[BaselineTask]
    relations: list[dict[str, Any]]
    milestones: list[dict[str, Any]]


class ChangeInput(OperationInput):
    task_id: str = Field(min_length=1, max_length=64)
    reason: str = Field(min_length=1, max_length=1000)
    impact_analysis: str | None = Field(default=None, max_length=2000)
    new_start_date: date | None = None
    new_end_date: date | None = None
    new_duration_days: int | None = Field(default=None, ge=0)


class ChangeReviewInput(OperationInput):
    result: Literal["approved", "rejected"]
    opinion: str | None = Field(default=None, max_length=1000)


class ChangeRecord(BaseModel):
    id: str
    project_id: str
    plan_id: str
    code: str
    task_id: str
    before_start_date: date
    before_end_date: date
    before_duration_days: int
    after_start_date: date | None = None
    after_end_date: date | None = None
    after_duration_days: int | None = None
    reason: str
    impact_analysis: str | None = None
    applied_at: datetime
    status: str = "pending"
    reviewer: str | None = None
    opinion: str | None = None
    reviewed_at: datetime | None = None
    executed_at: datetime | None = None
    new_plan_id: str | None = None
    cpm_before_digest: str | None = None
    cpm_after_digest: str | None = None
    result: str | None = None


class ScheduleEvent(BaseModel):
    seq: int
    project_id: str
    entity_type: str
    entity_id: str
    action: str
    from_status: str | None = None
    to_status: str | None = None
    actor: str | None = None
    reason: str | None = None
    at: datetime


class CpmTaskResult(BaseModel):
    task_id: str
    code: str
    name: str
    duration_days: int
    es: int
    ef: int
    ls: int
    lf: int
    total_float: int
    free_float: int
    is_critical: bool
    start_date: date
    end_date: date


class CpmResult(BaseModel):
    plan_id: str
    project_id: str
    version: int
    calculated_at: datetime
    input_digest: str
    total_duration_days: int
    project_start: date
    project_finish: date
    critical_tasks: list[str]
    critical_paths: list[list[str]]
    tasks: list[CpmTaskResult]
    unsupported_relations: list[str] = Field(default_factory=list)
    algorithm: str = "CPM forward/backward pass with FS/SS/FF/SF and lag/lead"


class VarianceTask(BaseModel):
    task_id: str
    code: str
    name: str
    planned_start_date: date
    planned_end_date: date
    actual_start_date: date | None = None
    actual_end_date: date | None = None
    planned_percent: float
    actual_percent: float
    progress_variance: float
    start_variance_days: int | None = None
    finish_variance_days: int | None = None
    total_float: int | None = None
    is_critical: bool
    is_overdue: bool
    risk_reason: str | None = None
    forecast_end_date: date | None = None


class VarianceMilestone(BaseModel):
    milestone_id: str
    name: str
    planned_date: date
    actual_date: date | None
    variance_days: int
    is_overdue: bool
    importance: str
    responsible_unit: str | None = None


class ScheduleVariance(BaseModel):
    plan_id: str
    project_id: str
    as_of: date
    planned_percent: float
    actual_percent: float
    progress_variance: float
    planned_finish_date: date
    forecast_finish_date: date
    finish_variance_days: int
    overdue_task_ids: list[str]
    due_7_days_task_ids: list[str]
    due_30_days_task_ids: list[str]
    critical_delay_task_ids: list[str]
    tasks: list[VarianceTask]
    milestones: list[VarianceMilestone]


class ScheduleWarning(BaseModel):
    code: str
    level: str
    target_type: str
    target_id: str
    target_name: str
    plan_id: str
    detail: str
    due_date: date | None = None


class ScheduleStatistics(BaseModel):
    project_id: str
    plan_count: int
    published_plan_count: int
    task_count: int
    completed_task_count: int
    in_progress_task_count: int
    overdue_task_count: int
    critical_task_count: int
    critical_overdue_task_count: int
    milestone_total: int
    milestone_completed: int
    milestone_completion_rate: float
    overall_variance: float
    forecast_finish_date: date | None = None
    risk_level: str
    generated_at: datetime


VARIANCE_TYPES = (
    "start_delay",
    "overdue_unfinished",
    "progress_behind",
    "late_completion",
    "critical_delay",
)


class ExecutionDeviationTask(BaseModel):
    """单条任务的执行偏差事实（P1-INTEGRATION-031），全部由后端任务数据计算。"""

    plan_id: str
    task_id: str
    wbs_task_id: str
    wbs_task_code: str
    wbs_task_name: str
    code: str
    name: str
    planned_start_date: date
    planned_end_date: date
    actual_start_date: date | None = None
    actual_end_date: date | None = None
    planned_percent: float | None = None
    actual_percent: float | None = None
    progress_variance: float | None = None
    status: str
    is_critical: bool
    is_lagged: bool
    is_critical_delay: bool
    deviation_types: list[str] = Field(default_factory=list)
    max_lag_days: int | None = None
    lag_days_by_type: dict[str, int] = Field(default_factory=dict)
    is_data_insufficient: bool = False
    data_insufficient_reasons: list[str] = Field(default_factory=list)
    basis: list[str] = Field(default_factory=list)


class ExecutionDeviationSummary(BaseModel):
    """项目/计划汇总。任务数按任务去重，同一任务多个偏差只计一次。"""

    task_count: int
    not_started_task_count: int
    normal_task_count: int
    lagged_task_count: int
    overdue_unfinished_task_count: int
    late_completion_task_count: int
    critical_delay_task_count: int
    data_insufficient_task_count: int
    start_delay_task_count: int
    progress_behind_task_count: int
    planned_percent: float
    actual_percent: float
    progress_variance: float
    as_of: date
    detail_rule: str


class ExecutionDeviation(BaseModel):
    project_id: str
    plan_id: str
    plan_code: str
    plan_name: str
    plan_status: str
    as_of: date
    applicable: bool
    not_applicable_reason: str | None = None
    summary: ExecutionDeviationSummary
    deviation_counts: dict[str, int]
    tasks: list[ExecutionDeviationTask]
    detail_rule: str


class SiteLogEvidence(BaseModel):
    """施工日志只读快照：仅承载计划任务执行证据所需的真实字段，不推断进度。"""

    id: str
    project_id: str
    log_no: str
    log_date: date
    weekday: str = ""
    title: str
    overview: str = ""
    status: str
    weather: str
    construction_location: str
    construction_team: str = ""
    wbs_task_ids: list[str] = Field(default_factory=list)
    recorder: str | None = None
    created_at: datetime


SiteLogEvidenceLookup = Callable[[str], list[SiteLogEvidence]]
"""按项目读取施工日志只读快照；不修改施工日志，不产生写入事件。"""


class ExecutionEvidenceLog(BaseModel):
    log_id: str
    log_no: str
    log_date: date
    weekday: str = ""
    title: str
    overview: str = ""
    status: str
    weather: str
    construction_location: str
    construction_team: str = ""
    recorder: str | None = None


class ExecutionEvidenceBriefLog(BaseModel):
    """进度记录关联的施工日志只读摘要。"""

    id: str
    log_no: str
    log_date: date | None = None
    construction_location: str = ""
    title: str = ""
    overview: str = ""
    status: str = ""


class ExecutionEvidenceBriefChange(BaseModel):
    """进度记录关联的工程变更只读摘要。"""

    id: str
    code: str = ""
    title: str = ""
    change_type: str = ""
    status: str = ""


class ExecutionEvidenceBriefVisit(BaseModel):
    """进度记录关联的现场签证只读摘要。"""

    id: str
    code: str = ""
    event_type: str = ""
    event_description: str = ""
    status: str = ""


class ExecutionEvidenceProgress(BaseModel):
    """WBS 任务进度填报历史的一条只读快照，不参与计划任务进度计算。"""

    record_id: str
    wbs_task_id: str
    wbs_task_code: str
    changed_at: datetime
    before_percent: float
    after_percent: float
    before_status: str
    after_status: str
    before_actual_start: date | None = None
    after_actual_start: date | None = None
    before_actual_end: date | None = None
    after_actual_end: date | None = None
    note: str = ""
    site_log_ids: list[str] = Field(default_factory=list)
    site_logs: list[ExecutionEvidenceBriefLog] = Field(default_factory=list)
    change_record_ids: list[str] = Field(default_factory=list)
    change_records: list[ExecutionEvidenceBriefChange] = Field(default_factory=list)
    visit_record_ids: list[str] = Field(default_factory=list)
    visit_records: list[ExecutionEvidenceBriefVisit] = Field(default_factory=list)


class WbsProgressEvidence(BaseModel):
    """WBS 进度历史只读快照：字段与 WBS ProgressRecord 一致，不修改 WBS 数据。"""

    id: str
    project_id: str
    task_id: str
    task_code: str
    changed_at: datetime
    before_percent: float
    after_percent: float
    before_status: str
    after_status: str
    before_actual_start: date | None = None
    after_actual_start: date | None = None
    before_actual_end: date | None = None
    after_actual_end: date | None = None
    note: str = ""
    site_log_ids: list[str] = Field(default_factory=list)
    change_record_ids: list[str] = Field(default_factory=list)
    visit_record_ids: list[str] = Field(default_factory=list)
    site_logs: list[ExecutionEvidenceBriefLog] = Field(default_factory=list)
    change_records: list[ExecutionEvidenceBriefChange] = Field(default_factory=list)
    visit_records: list[ExecutionEvidenceBriefVisit] = Field(default_factory=list)


WbsHistoryLookup = Callable[[str, str], list[WbsProgressEvidence]]
"""按项目与 WBS 任务读取进度填报历史只读快照；不修改 WBS 历史。"""


class TestingEvidenceParameter(BaseModel):
    """检测报告参数只读快照：Decimal 原值保留，不参与任何进度计算。"""

    parameter: str
    result_value: Decimal | None = None
    unit: str = ""
    standard_desc: str = ""
    conclusion: str


class TestingEvidenceReport(BaseModel):
    report_id: str
    report_no: str
    sample_id: str
    order_id: str
    agency_name: str
    report_date: date
    test_item: str
    parameters: list[TestingEvidenceParameter] = Field(default_factory=list)
    conclusion: str
    review_status: str
    remark: str


class TestingEvidenceOrder(BaseModel):
    order_id: str
    order_no: str
    agency_name: str
    order_date: date
    submit_date: date | None = None
    expected_report_date: date | None = None
    status: str
    sample_ids: list[str] = Field(default_factory=list)
    reports: list[TestingEvidenceReport] = Field(default_factory=list)


class TestingEvidenceSample(BaseModel):
    sample_id: str
    sample_no: str
    plan_id: str
    sample_date: date
    sample_name: str
    specification: str
    batch_no: str
    sample_quantity: Decimal | None = None
    unit: str
    status: str
    site_log_id: str | None = None
    orders: list[TestingEvidenceOrder] = Field(default_factory=list)
    reports: list[TestingEvidenceReport] = Field(default_factory=list)


class TestingEvidencePlan(BaseModel):
    plan_id: str
    plan_no: str
    test_category: str
    test_item: str
    material_name: str
    component: str
    location: str
    planned_sample_date: date | None = None
    planned_submit_date: date | None = None
    status: str
    samples: list[TestingEvidenceSample] = Field(default_factory=list)


class TestingEvidence(BaseModel):
    """WBS 任务的工程试验检测证据只读快照：仅按显式关联字段串联，不推断归属。"""

    plan_count: int
    sample_count: int
    order_count: int
    report_count: int
    plans: list[TestingEvidencePlan]
    traceability: str = ""


TestingEvidenceLookup = Callable[[str, str], list[TestingEvidencePlan]]
"""按项目与 WBS 任务读取检测计划及其取样/委托/报告只读快照。"""


class MaterialEvidenceAllocationSource(BaseModel):
    """一条来源分配只读快照：出库流水 → 入库流水 → 入库单 → 采购订单明细。"""

    allocation_id: str
    inbound_movement_id: str
    receipt_id: str
    allocated_quantity: Decimal
    status: str
    order_id: str = ""
    order_code: str = ""
    order_line_id: str = ""
    procurement_receipt_id: str = ""
    traceable: bool
    untraceable_reason: str = ""


class MaterialEvidenceMovement(BaseModel):
    """一条库存出库流水只读快照及其来源分配明细。"""

    movement_id: str
    movement_document_id: str = ""
    movement_document_code: str = ""
    warehouse_id: str = ""
    warehouse_name: str = ""
    quantity: Decimal
    date: str = ""
    linked_quantity: Decimal = Decimal("0")
    allocation_status: str = "unallocated"
    traceable: bool
    untraceable_reason: str = ""
    sources: list[MaterialEvidenceAllocationSource] = Field(default_factory=list)


class MaterialEvidenceUsage(BaseModel):
    """一条施工日志物料使用记录只读快照。"""

    usage_record_id: str
    material_id: str | None = None
    material_code: str = ""
    material_name: str = ""
    specification: str = ""
    unit: str = ""
    usage_location: str = ""
    used_quantity: Decimal | None = None
    issued_quantity: Decimal = Decimal("0")
    difference_quantity: Decimal | None = None
    traceable: bool
    untraceable_reason: str = ""
    movements: list[MaterialEvidenceMovement] = Field(default_factory=list)


class MaterialEvidenceLog(BaseModel):
    """按施工日志分组的物料使用记录。"""

    site_log_id: str
    log_no: str = ""
    log_date: str = ""
    status: str = ""
    title: str = ""
    construction_location: str = ""
    usages: list[MaterialEvidenceUsage] = Field(default_factory=list)


class MaterialEvidenceReversal(BaseModel):
    """不可变冲正记录只读快照：数量与金额均为正数冲减额。"""

    reversal_id: str
    quantity: Decimal
    amount: Decimal
    reason: str
    unit_price: Decimal
    tax_rate: Decimal
    created_at: datetime


class MaterialEvidenceAllocation(BaseModel):
    """一条材料实际消耗成本归集记录及其冲正与剩余有效口径。"""

    record_id: str
    site_log_id: str
    log_no: str
    log_date: str
    usage_record_id: str
    movement_id: str
    movement_document_id: str
    movement_document_code: str
    allocation_id: str
    request_id: str
    requested_quantity: Decimal
    material_id: str
    material_code: str
    material_name: str
    specification: str
    unit: str
    wbs_task_id: str | None = None
    wbs_task_code: str = ""
    wbs_task_name: str = ""
    inbound_movement_id: str
    warehouse_id: str
    warehouse_name: str
    quantity: Decimal
    unit_price: Decimal
    tax_rate: Decimal
    amount: Decimal
    price_source: str
    subject_id: str
    subject_code: str
    subject_name: str
    order_id: str
    order_code: str
    order_line_id: str
    procurement_receipt_id: str
    receipt_id: str
    note: str
    created_at: datetime
    reversed_quantity: Decimal
    remaining_quantity: Decimal
    reversed_amount: Decimal
    remaining_amount: Decimal
    reversals: list[MaterialEvidenceReversal] = Field(default_factory=list)


class MaterialEvidence(BaseModel):
    """WBS 任务的现场材料实际消耗证据只读快照。"""

    site_log_count: int
    usage_count: int
    movement_count: int
    allocation_source_count: int
    allocation_count: int
    reversal_count: int
    registered_usage_quantity: Decimal
    issued_quantity: Decimal
    verified_source_quantity: Decimal
    allocated_quantity: Decimal
    reversed_quantity: Decimal
    remaining_effective_quantity: Decimal
    untraceable_quantity: Decimal
    unverifiable_amount_quantity: Decimal
    logs: list[MaterialEvidenceLog]
    allocations: list[MaterialEvidenceAllocation]
    traceability: str = ""


MaterialEvidenceLookup = Callable[[str, str], MaterialEvidence]
"""按项目与 WBS 任务读取材料实际消耗证据只读快照。"""


class EquipmentEvidenceProfile(BaseModel):
    """设备档案只读摘要：仅用于证据展示，不改变设备状态机。"""

    equipment_id: str
    code: str = ""
    name: str = ""
    category: str = ""
    model: str = ""
    specification: str = ""
    unit: str = ""
    status: str = ""
    location: str = ""
    ownership: str = ""
    owner_unit: str = ""


class EquipmentEvidenceRecord(BaseModel):
    """一条施工日志设备投入记录只读快照。"""

    usage_record_id: str
    site_log_id: str
    log_no: str
    log_date: date
    log_title: str
    equipment_id: str | None = None
    equipment_name: str = ""
    equipment_no: str = ""
    usage_location: str = ""
    machine_shift: Decimal | None = None
    usage_hours: Decimal | None = None
    work_status: str = ""
    fault_status: str = ""
    remark: str = ""
    profile_status: str
    profile_unavailable_reason: str = ""
    profile: EquipmentEvidenceProfile | None = None


class EquipmentEvidence(BaseModel):
    """WBS 任务的设备实际投入证据只读快照。"""

    log_count: int
    record_count: int
    equipment_count: int
    linked_profile_count: int
    unlinked_profile_count: int
    unavailable_profile_count: int
    total_machine_shift: Decimal
    total_usage_hours: Decimal
    records: list[EquipmentEvidenceRecord]
    traceability: str = ""


EquipmentEvidenceLookup = Callable[[str, str], EquipmentEvidence]
"""按项目与 WBS 任务读取设备实际投入证据只读快照。"""


class LaborEvidenceCompany(BaseModel):
    """劳务公司只读摘要：仅用于证据展示，不改变劳务公司档案。"""

    company_id: str
    code: str = ""
    name: str = ""
    credit_code: str = ""
    qualification_level: str = ""
    status: str = ""


class LaborEvidenceTeam(BaseModel):
    """劳务班组只读摘要：仅用于证据展示，不改变班组档案。"""

    team_id: str
    code: str = ""
    name: str = ""
    company_id: str | None = None
    leader: str = ""
    trade: str = ""
    work_area: str = ""
    status: str = ""


class LaborEvidenceRecord(BaseModel):
    """一条施工日志人员投入记录只读快照。"""

    usage_record_id: str
    site_log_id: str
    log_no: str
    log_date: date
    log_title: str
    company_id: str | None = None
    labor_company: str = ""
    team_id: str | None = None
    team: str = ""
    trade: str = ""
    attendance_count: int = 0
    working_count: int = 0
    absence_count: int = 0
    work_content: str = ""
    remark: str = ""
    company_profile_status: str
    company_unavailable_reason: str = ""
    company_profile: LaborEvidenceCompany | None = None
    team_profile_status: str
    team_unavailable_reason: str = ""
    team_profile: LaborEvidenceTeam | None = None


class LaborEvidence(BaseModel):
    """WBS 任务的劳务实际投入证据只读快照。"""

    log_count: int
    record_count: int
    company_count: int
    team_count: int
    trade_count: int
    total_attendance_count: int
    total_working_count: int
    total_absence_count: int
    linked_company_count: int
    unlinked_company_count: int
    unavailable_company_count: int
    linked_team_count: int
    unlinked_team_count: int
    unavailable_team_count: int
    records: list[LaborEvidenceRecord]
    traceability: str = ""


LaborEvidenceLookup = Callable[[str, str], LaborEvidence]
"""按项目与 WBS 任务读取劳务实际投入证据只读快照。"""


class SafetyEvidenceInspection(BaseModel):
    """一条安全检查记录只读快照：仅用于证据追溯，不改变检查结论或状态。"""

    inspection_id: str
    inspection_code: str
    title: str
    inspection_type: str
    area: str
    location: str
    inspector: str
    inspected_at: datetime
    content: str
    item_count: int
    unqualified_item_count: int
    result: str
    issue_count: int
    site_log_id: str | None = None
    hazard_id: str | None = None


class SafetyEvidenceRectification(BaseModel):
    """一条安全隐患整改记录只读快照：提交整改不等同于复查通过。"""

    rectification_id: str
    rectification_code: str
    responsible_unit: str
    responsible_person: str
    requirement: str
    measures: str
    deadline: date
    status: str
    completed_at: datetime | None = None
    completion_description: str = ""
    completion_result: str = ""
    returned_count: int = 0
    return_reason: str = ""


class SafetyEvidenceReview(BaseModel):
    """一条安全隐患复查记录只读快照：复查结论仅作原始记录展示。"""

    review_id: str
    review_code: str
    rectification_id: str
    reviewer: str
    reviewed_at: date
    result: str
    opinion: str


class SafetyEvidenceIssue(BaseModel):
    """一条安全隐患及其整改、复查记录只读快照。

    隐患、整改与复查分别独立展示：检查结论合格不代表隐患已整改，
    提交整改不代表复查通过，只有复查通过的整改才标记为已闭环。
    """

    issue_id: str
    issue_code: str
    title: str
    issue_type: str
    description: str
    severity: str
    location: str
    status: str
    responsible_unit: str
    responsible_person: str
    rectification_deadline: date
    discovered_at: date
    inspection_id: str | None = None
    inspection_code: str = ""
    hazard_id: str | None = None
    closed_at: datetime | None = None
    closed_by_review: bool = False
    rectifications: list[SafetyEvidenceRectification]
    reviews: list[SafetyEvidenceReview]


class SafetyEvidence(BaseModel):
    """WBS 任务的安全检查与隐患整改证据只读快照。"""

    inspection_count: int
    unqualified_inspection_count: int
    issue_count: int
    closed_issue_count: int
    open_issue_count: int
    rectification_count: int
    submitted_rectification_count: int
    passed_rectification_count: int
    review_count: int
    passed_review_count: int
    inspections: list[SafetyEvidenceInspection]
    issues: list[SafetyEvidenceIssue]
    traceability: str = ""


SafetyEvidenceLookup = Callable[[str, str], SafetyEvidence]
"""按项目与 WBS 任务读取安全检查与隐患整改证据只读快照。"""


class SubcontractMeasurementEvidenceRecord(BaseModel):
    """一条分包工程量申报与计量记录只读快照。

    仅作现场计量履约证据展示：只有 `confirmed` 状态记录的确认工程量与确认金额
    才标记为已确认数据；`submitted`、`reviewed`、`approved` 不是已确认计量，
    `returned`、`rejected`、`voided` 保留真实状态且不作为有效确认量。
    """

    measurement_id: str
    measurement_code: str
    contract_id: str
    contract_code: str
    contract_name: str
    party_id: str = ""
    party_name: str = ""
    item_id: str
    item_code: str
    item_name: str
    unit: str
    wbs_task_id: str
    period: str
    declared_date: date
    declared_quantity: Decimal
    reviewed_quantity: Decimal
    confirmed_quantity: Decimal
    confirmed_amount: Decimal
    status: str
    is_confirmed: bool
    correction_of: str | None = None
    correction_of_code: str = ""
    is_correction: bool = False
    created_at: datetime

    @field_serializer(
        "declared_quantity",
        "reviewed_quantity",
        "confirmed_quantity",
        "confirmed_amount",
        when_used="json",
    )
    def _ser(self, value: Decimal) -> str:
        return str(value)


class SubcontractMeasurementEvidence(BaseModel):
    """WBS 任务的分包工程量申报与计量证据只读快照。"""

    measurement_count: int
    confirmed_count: int
    pending_count: int
    returned_count: int
    rejected_count: int
    voided_count: int
    correction_count: int
    records: list[SubcontractMeasurementEvidenceRecord]
    traceability: str = ""


SubcontractMeasurementEvidenceLookup = Callable[[str, str], SubcontractMeasurementEvidence]
"""按项目与 WBS 任务读取分包计量证据只读快照。"""


class ExecutionEvidence(BaseModel):
    """计划任务的现场执行证据：施工日志、WBS 进度历史与工程试验检测，仅作追溯展示。"""

    project_id: str
    plan_id: str
    plan_code: str
    plan_name: str
    plan_status: str
    task_id: str
    task_code: str
    task_name: str
    task_status: str
    wbs_task_id: str
    wbs_task_code: str
    wbs_task_name: str
    log_count: int
    has_logs: bool
    logs: list[ExecutionEvidenceLog]
    progress_record_count: int
    progress_records: list[ExecutionEvidenceProgress]
    progress_traceability: str
    testing_plan_count: int
    testing_sample_count: int
    testing_order_count: int
    testing_report_count: int
    testing_plans: list[TestingEvidencePlan]
    testing_traceability: str
    material_site_log_count: int
    material_usage_count: int
    material_movement_count: int
    material_allocation_count: int
    material_reversal_count: int
    material_registered_usage_quantity: Decimal
    material_issued_quantity: Decimal
    material_verified_source_quantity: Decimal
    material_allocated_quantity: Decimal
    material_reversed_quantity: Decimal
    material_remaining_effective_quantity: Decimal
    material_untraceable_quantity: Decimal
    material_unverifiable_amount_quantity: Decimal
    material_logs: list[MaterialEvidenceLog]
    material_allocations: list[MaterialEvidenceAllocation]
    material_traceability: str
    equipment_log_count: int
    equipment_record_count: int
    equipment_count: int
    equipment_linked_profile_count: int
    equipment_unlinked_profile_count: int
    equipment_unavailable_profile_count: int
    equipment_total_machine_shift: Decimal
    equipment_total_usage_hours: Decimal
    equipment_records: list[EquipmentEvidenceRecord]
    equipment_traceability: str
    labor_log_count: int
    labor_record_count: int
    labor_company_count: int
    labor_team_count: int
    labor_trade_count: int
    labor_total_attendance_count: int
    labor_total_working_count: int
    labor_total_absence_count: int
    labor_linked_company_count: int
    labor_unlinked_company_count: int
    labor_unavailable_company_count: int
    labor_linked_team_count: int
    labor_unlinked_team_count: int
    labor_unavailable_team_count: int
    labor_records: list[LaborEvidenceRecord]
    labor_traceability: str
    safety_inspection_count: int
    safety_unqualified_inspection_count: int
    safety_issue_count: int
    safety_closed_issue_count: int
    safety_open_issue_count: int
    safety_rectification_count: int
    safety_submitted_rectification_count: int
    safety_passed_rectification_count: int
    safety_review_count: int
    safety_passed_review_count: int
    safety_inspections: list[SafetyEvidenceInspection]
    safety_issues: list[SafetyEvidenceIssue]
    safety_traceability: str
    subcontract_measurement_count: int
    subcontract_confirmed_measurement_count: int
    subcontract_pending_measurement_count: int
    subcontract_returned_measurement_count: int
    subcontract_rejected_measurement_count: int
    subcontract_voided_measurement_count: int
    subcontract_correction_count: int
    subcontract_measurements: list[SubcontractMeasurementEvidenceRecord]
    subcontract_traceability: str
    traceability: str
    detail_rule: str


class VersionDiffItem(BaseModel):
    task_id: str
    code: str
    name: str
    field: str
    before: Any
    after: Any


class VersionDiff(BaseModel):
    project_id: str
    plan_id: str
    from_version_id: str
    from_version_name: str
    to_version_id: str
    to_version_name: str
    changes: list[VersionDiffItem]


class CpmCalculationError(BusinessRuleError):
    """依赖图不可计算时抛出，保留统一 422 错误格式。"""


def _duration(task: ScheduleTask) -> int:
    if task.is_milestone:
        return 0
    return (task.end_date - task.start_date).days + 1


def _shift(relation: Dependency) -> int:
    return relation.lag_days - relation.lead_days


def _offset(relation: Dependency, predecessors: dict[str, ScheduleTask]) -> int:
    """把四种关系统一为 successor.ES >= predecessor.ES + offset。"""
    shift = _shift(relation)
    predecessor = predecessors[relation.predecessor_id]
    predecessor_duration = _duration(predecessor)
    if relation.relation_type == "SS":
        return shift
    if relation.relation_type == "FS":
        return predecessor_duration + shift
    successor_duration = _duration(predecessors[relation.successor_id])
    if relation.relation_type == "FF":
        return predecessor_duration - successor_duration + shift
    return shift - successor_duration + 1


def _digest(tasks: list[ScheduleTask], relations: list[Dependency]) -> str:
    payload = {
        "tasks": [
            {
                "id": task.id,
                "start": task.start_date.isoformat(),
                "end": task.end_date.isoformat(),
                "milestone": task.is_milestone,
                "status": task.status,
            }
            for task in sorted(tasks, key=lambda item: item.id)
        ],
        "relations": [
            {
                "id": relation.id,
                "predecessor": relation.predecessor_id,
                "successor": relation.successor_id,
                "type": relation.relation_type,
                "lag": relation.lag_days,
                "lead": relation.lead_days,
            }
            for relation in sorted(relations, key=lambda item: item.id)
        ],
    }
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def calculate_cpm(
    plan_id: str,
    project_id: str,
    tasks: list[ScheduleTask],
    relations: list[Dependency],
    version: int,
) -> CpmResult:
    """独立 CPM 服务：正向、反向、总时差/自由时差与关键线路枚举。"""
    if not tasks:
        return CpmResult(
            plan_id=plan_id,
            project_id=project_id,
            version=version,
            calculated_at=datetime.now(UTC),
            input_digest=_digest([], []),
            total_duration_days=0,
            project_start=date.min,
            project_finish=date.min,
            critical_tasks=[],
            critical_paths=[],
            tasks=[],
        )

    by_id = {task.id: task for task in tasks}
    offsets: dict[str, list[tuple[str, int, Dependency]]] = {task.id: [] for task in tasks}
    indegree = {task.id: 0 for task in tasks}
    for relation in relations:
        if relation.predecessor_id not in by_id or relation.successor_id not in by_id:
            raise CpmCalculationError("逻辑关系引用了不存在的计划任务")
        offset = _offset(relation, by_id)
        offsets[relation.predecessor_id].append(
            (relation.successor_id, offset, relation)
        )
        indegree[relation.successor_id] += 1

    origin = min(task.start_date for task in tasks)
    release = {task.id: (task.start_date - origin).days for task in tasks}
    es = dict(release)
    queue = [task.id for task in tasks if indegree[task.id] == 0]
    order: list[str] = []
    while queue:
        current = queue.pop(0)
        order.append(current)
        for successor, offset, _ in offsets[current]:
            es[successor] = max(es[successor], es[current] + offset)
            indegree[successor] -= 1
            if indegree[successor] == 0:
                queue.append(successor)
    if len(order) != len(tasks):
        remaining = [task.code for task in tasks if indegree[task.id] > 0]
        raise CpmCalculationError(f"计划逻辑关系存在循环依赖，涉及任务：{', '.join(remaining)}")

    ef = {
        task_id: es[task_id] + max(_duration(by_id[task_id]) - 1, 0)
        for task_id in es
    }
    project_finish_index = max(ef.values())
    latest = {
        task_id: project_finish_index - max(_duration(by_id[task_id]) - 1, 0)
        for task_id in es
    }
    for task_id in reversed(order):
        for successor, offset, _ in offsets[task_id]:
            latest[task_id] = min(latest[task_id], latest[successor] - offset)

    results: list[CpmTaskResult] = []
    float_by_id: dict[str, int] = {}
    for task in tasks:
        total_float = latest[task.id] - es[task.id]
        float_by_id[task.id] = total_float
        free_float = total_float
        for successor, offset, _ in offsets[task.id]:
            free_float = min(free_float, es[successor] - es[task.id] - offset)
        results.append(
            CpmTaskResult(
                task_id=task.id,
                code=task.code,
                name=task.name,
                duration_days=_duration(task),
                es=es[task.id],
                ef=ef[task.id],
                ls=latest[task.id],
                lf=ef[task.id] + total_float,
                total_float=total_float,
                free_float=max(free_float, 0),
                is_critical=total_float == 0,
                start_date=origin + timedelta(days=es[task.id]),
                end_date=origin + timedelta(days=ef[task.id]),
            )
        )
    results.sort(key=lambda item: (item.es, item.code))

    tight_edges: dict[str, list[str]] = {task.id: [] for task in tasks}
    has_incoming_tight: set[str] = set()
    for relation in relations:
        offset = _offset(relation, by_id)
        slack = es[relation.successor_id] - es[relation.predecessor_id] - offset
        if (
            slack == 0
            and float_by_id[relation.predecessor_id] == 0
            and float_by_id[relation.successor_id] == 0
        ):
            tight_edges[relation.predecessor_id].append(relation.successor_id)
            has_incoming_tight.add(relation.successor_id)

    critical_ids = [item.task_id for item in results if item.is_critical]
    paths: list[list[str]] = []
    if critical_ids:
        roots = [
            task_id for task_id in critical_ids if task_id not in has_incoming_tight
        ]
        for root in roots:
            stack: list[tuple[str, list[str]]] = [(root, [root])]
            while stack:
                current, path = stack.pop()
                successors = [s for s in tight_edges[current] if s not in path]
                if not successors:
                    paths.append(path)
                    continue
                for successor in successors:
                    stack.append((successor, [*path, successor]))
        if not paths:
            paths = [[task_id] for task_id in critical_ids]
    paths.sort(key=lambda path: [by_id[task_id].code for task_id in path])

    paths_by_id = {item.task_id: item for item in results}
    project_start = min(item.start_date for item in results)
    project_end = max(item.end_date for item in results)
    return CpmResult(
        plan_id=plan_id,
        project_id=project_id,
        version=version,
        calculated_at=datetime.now(UTC),
        input_digest=_digest(tasks, relations),
        total_duration_days=(project_end - project_start).days + 1,
        project_start=project_start,
        project_finish=project_end,
        critical_tasks=critical_ids,
        critical_paths=[[paths_by_id[task_id].code for task_id in path] for path in paths],
        tasks=results,
    )


class ScheduleRepository(Protocol):
    def create_plan(self, project_id: str, data: SchedulePlanInput) -> SchedulePlan: ...
    def overview(self, project_id: str) -> dict[str, Any]: ...
    def list_plans(
        self,
        project_id: str,
        *,
        search: str | None = None,
        status: str | None = None,
    ) -> list[SchedulePlan]: ...
    def get_plan(self, project_id: str, plan_id: str) -> SchedulePlan: ...
    def update_plan(
        self, project_id: str, plan_id: str, data: SchedulePlanPatch
    ) -> SchedulePlan: ...
    def copy_plan(self, project_id: str, plan_id: str, data: PlanCopyInput) -> SchedulePlan: ...
    def plan_action(
        self, project_id: str, plan_id: str, action: str, data: PlanActionInput
    ) -> SchedulePlan: ...
    def version_history(self, project_id: str, plan_id: str) -> list[SchedulePlan]: ...
    def list_tasks(self, project_id: str, plan_id: str) -> list[ScheduleTask]: ...
    def add_task(self, project_id: str, plan_id: str, data: ScheduleTaskInput) -> ScheduleTask: ...
    def update_task(
        self, project_id: str, plan_id: str, task_id: str, data: ScheduleTaskPatch
    ) -> ScheduleTask: ...
    def remove_task(
        self, project_id: str, plan_id: str, task_id: str, reason: str | None
    ) -> None: ...
    def list_relations(self, project_id: str, plan_id: str) -> list[Dependency]: ...
    def add_relation(
        self, project_id: str, plan_id: str, data: DependencyInput
    ) -> Dependency: ...
    def update_relation(
        self,
        project_id: str,
        plan_id: str,
        relation_id: str,
        data: DependencyPatch,
    ) -> Dependency: ...
    def remove_relation(
        self, project_id: str, plan_id: str, relation_id: str, reason: str | None
    ) -> None: ...
    def list_milestones(self, project_id: str, plan_id: str) -> list[Milestone]: ...
    def add_milestone(
        self, project_id: str, plan_id: str, data: MilestoneInput
    ) -> Milestone: ...
    def update_milestone(
        self,
        project_id: str,
        plan_id: str,
        milestone_id: str,
        data: MilestonePatch,
    ) -> Milestone: ...
    def complete_milestone(
        self,
        project_id: str,
        plan_id: str,
        milestone_id: str,
        data: MilestoneCompleteInput,
    ) -> Milestone: ...
    def create_baseline(
        self, project_id: str, plan_id: str, data: BaselineInput
    ) -> BaselineSnapshot: ...
    def list_baselines(self, project_id: str, plan_id: str) -> list[BaselineSnapshot]: ...
    def compare_baselines(
        self,
        project_id: str,
        plan_id: str,
        baseline_id: str,
        other_baseline_id: str | None,
    ) -> VersionDiff: ...
    def calculate(self, project_id: str, plan_id: str) -> CpmResult: ...
    def cpm_result(self, project_id: str, plan_id: str) -> CpmResult: ...
    def variance(self, project_id: str, plan_id: str, today: date | None) -> ScheduleVariance: ...
    def execution_deviation(
        self, project_id: str, plan_id: str, today: date | None = None
    ) -> ExecutionDeviation: ...
    def execution_evidence(self, project_id: str, plan_id: str, task_id: str) -> ExecutionEvidence:
        ...
    def warnings(self, project_id: str, plan_id: str) -> list[ScheduleWarning]: ...
    def statistics(self, project_id: str) -> ScheduleStatistics: ...
    def list_changes(self, project_id: str, plan_id: str) -> list[ChangeRecord]: ...
    def add_change(self, project_id: str, plan_id: str, data: ChangeInput) -> ChangeRecord: ...
    def review_change(
        self,
        project_id: str,
        plan_id: str,
        change_id: str,
        data: ChangeReviewInput,
    ) -> ChangeRecord: ...
    def execute_change(
        self, project_id: str, plan_id: str, change_id: str, data: OperationInput
    ) -> dict[str, Any]: ...
    def events(self, project_id: str, entity_id: str | None) -> list[ScheduleEvent]: ...


class InMemoryScheduleRepository:
    """进程内计划仓储：写操作加锁，校验与写入在同一临界区内完成。"""

    def __init__(
        self,
        *,
        wbs_lookup: WbsLookup,
        site_log_lookup: SiteLogEvidenceLookup | None = None,
        wbs_history_lookup: WbsHistoryLookup | None = None,
        testing_lookup: TestingEvidenceLookup | None = None,
        material_lookup: MaterialEvidenceLookup | None = None,
        equipment_lookup: EquipmentEvidenceLookup | None = None,
        labor_lookup: LaborEvidenceLookup | None = None,
        safety_lookup: SafetyEvidenceLookup | None = None,
        subcontract_lookup: SubcontractMeasurementEvidenceLookup | None = None,
    ) -> None:
        self._wbs_lookup = wbs_lookup
        self._site_log_lookup = site_log_lookup
        self._wbs_history_lookup = wbs_history_lookup
        self._testing_lookup = testing_lookup
        self._material_lookup = material_lookup
        self._equipment_lookup = equipment_lookup
        self._labor_lookup = labor_lookup
        self._safety_lookup = safety_lookup
        self._subcontract_lookup = subcontract_lookup
        self._plans: dict[str, dict[str, SchedulePlan]] = {}
        self._tasks: dict[str, dict[str, dict[str, ScheduleTask]]] = {}
        self._relations: dict[str, dict[str, dict[str, Dependency]]] = {}
        self._milestones: dict[str, dict[str, dict[str, Milestone]]] = {}
        self._baselines: dict[str, dict[str, dict[str, BaselineSnapshot]]] = {}
        self._changes: dict[str, dict[str, dict[str, ChangeRecord]]] = {}
        self._cpm: dict[str, dict[str, dict[str, CpmResult]]] = {}
        self._events: dict[str, list[ScheduleEvent]] = {}
        self._counters: dict[str, dict[str, int]] = {}
        self._idempotency: dict[str, dict[str, Any]] = {}
        self._lock = RLock()

    # ---------- 内部工具 ----------
    def _state(self, project_id: str) -> tuple[Any, ...]:
        return (
            self._plans.get(project_id, {}),
            self._tasks.get(project_id, {}),
            self._relations.get(project_id, {}),
            self._milestones.get(project_id, {}),
            self._baselines.get(project_id, {}),
            self._changes.get(project_id, {}),
            self._cpm.get(project_id, {}),
            list(self._events.get(project_id, [])),
            dict(self._counters.get(project_id, {})),
            dict(self._idempotency.get(project_id, {})),
        )

    @contextmanager
    def _atomic(self, project_id: str) -> Iterator[None]:
        with self._lock:
            snapshot = deepcopy(self._state(project_id))
            try:
                yield
            except Exception:
                (
                    self._plans[project_id],
                    self._tasks[project_id],
                    self._relations[project_id],
                    self._milestones[project_id],
                    self._baselines[project_id],
                    self._changes[project_id],
                    self._cpm[project_id],
                    self._events[project_id],
                    self._counters[project_id],
                    self._idempotency[project_id],
                ) = snapshot
                raise

    def _plans_for(self, project_id: str) -> dict[str, SchedulePlan]:
        return self._plans.setdefault(project_id, {})

    def _tasks_for(self, project_id: str, plan_id: str) -> dict[str, ScheduleTask]:
        return self._tasks.setdefault(project_id, {}).setdefault(plan_id, {})

    def _relations_for(self, project_id: str, plan_id: str) -> dict[str, Dependency]:
        return self._relations.setdefault(project_id, {}).setdefault(plan_id, {})

    def _milestones_for(self, project_id: str, plan_id: str) -> dict[str, Milestone]:
        return self._milestones.setdefault(project_id, {}).setdefault(plan_id, {})

    def _baselines_for(self, project_id: str, plan_id: str) -> dict[str, BaselineSnapshot]:
        return self._baselines.setdefault(project_id, {}).setdefault(plan_id, {})

    def _changes_for(self, project_id: str, plan_id: str) -> dict[str, ChangeRecord]:
        return self._changes.setdefault(project_id, {}).setdefault(plan_id, {})

    def _cpm_for(self, project_id: str, plan_id: str) -> dict[str, CpmResult]:
        return self._cpm.setdefault(project_id, {}).setdefault(plan_id, {})

    def _counter(self, project_id: str, name: str) -> int:
        counters = self._counters.setdefault(project_id, {})
        counters[name] = counters.get(name, 0) + 1
        return counters[name]

    def _idem_key(self, project_id: str, operation: str, key: str | None) -> str | None:
        return f"{operation}:{key}" if key else None

    def _check_idem(
        self, project_id: str, operation: str, key: str | None
    ) -> tuple[str | None, Any]:
        normalized = self._idem_key(project_id, operation, key)
        if normalized is None:
            return None, None
        stored = self._idempotency.setdefault(project_id, {}).get(normalized)
        return (normalized, stored) if stored is not None else (normalized, None)

    def _remember(self, project_id: str, key: str | None, value: Any) -> None:
        if key is not None:
            self._idempotency.setdefault(project_id, {})[key] = value

    def _event(
        self,
        project_id: str,
        entity_type: str,
        entity_id: str,
        action: str,
        *,
        from_status: str | None = None,
        to_status: str | None = None,
        actor: str | None = None,
        reason: str | None = None,
    ) -> None:
        events = self._events.setdefault(project_id, [])
        events.append(
            ScheduleEvent(
                seq=len(events) + 1,
                project_id=project_id,
                entity_type=entity_type,
                entity_id=entity_id,
                action=action,
                from_status=from_status,
                to_status=to_status,
                actor=actor,
                reason=reason,
                at=datetime.now(UTC),
            )
        )

    def _require_plan(self, project_id: str, plan_id: str) -> SchedulePlan:
        plan = self._plans_for(project_id).get(plan_id)
        if plan is None:
            raise NotFoundError("施工计划不存在")
        return plan

    def _require_task(self, project_id: str, plan_id: str, task_id: str) -> ScheduleTask:
        task = self._tasks_for(project_id, plan_id).get(task_id)
        if task is None:
            raise NotFoundError("计划任务不存在")
        return task

    def _require_relation(
        self, project_id: str, plan_id: str, relation_id: str
    ) -> Dependency:
        relation = self._relations_for(project_id, plan_id).get(relation_id)
        if relation is None:
            raise NotFoundError("任务逻辑关系不存在")
        return relation

    def _require_milestone(
        self, project_id: str, plan_id: str, milestone_id: str
    ) -> Milestone:
        milestone = self._milestones_for(project_id, plan_id).get(milestone_id)
        if milestone is None:
            raise NotFoundError("里程碑不存在")
        return milestone

    def _require_change(self, project_id: str, plan_id: str, change_id: str) -> ChangeRecord:
        change = self._changes_for(project_id, plan_id).get(change_id)
        if change is None:
            raise NotFoundError("计划变更不存在")
        return change

    def _editable(self, plan: SchedulePlan) -> None:
        if plan.status in {"published", "archived"}:
            raise BusinessRuleError("已发布或已归档计划不得直接修改，请创建新版本或提交计划变更")

    def _ensure_code(self, project_id: str, code: str, exclude: str | None = None) -> None:
        if any(
            plan.code == code and plan.id != exclude
            for plan in self._plans_for(project_id).values()
        ):
            raise ConflictError("同一项目内计划编号已存在")

    def _ensure_task_code(
        self, project_id: str, plan_id: str, code: str, exclude: str | None = None
    ) -> None:
        if any(
            task.code == code and task.id != exclude
            for task in self._tasks_for(project_id, plan_id).values()
        ):
            raise ConflictError("同一计划内计划任务编号已存在")

    def _validate_model(self, data: BaseModel, message: str) -> None:
        try:
            data.model_validate(data.model_dump())
        except ValidationError as exc:
            raise BusinessRuleError(
                message,
                details=[
                    {"field": ".".join(map(str, error["loc"])), "message": error["msg"]}
                    for error in exc.errors()
                ],
            ) from exc

    def _recalculate(self, project_id: str, plan_id: str) -> CpmResult:
        plan = self._require_plan(project_id, plan_id)
        tasks = list(self._tasks_for(project_id, plan_id).values())
        relations = list(self._relations_for(project_id, plan_id).values())
        result = calculate_cpm(plan_id, project_id, tasks, relations, plan.version)
        critical = set(result.critical_tasks)
        tasks_for = self._tasks_for(project_id, plan_id)
        for task_id, task in list(tasks_for.items()):
            tasks_for[task_id] = task.model_copy(update={"is_critical": task_id in critical})
        self._cpm_for(project_id, plan_id)[str(plan.version)] = result
        self._refresh_plan_stats(project_id, plan_id)
        return result

    def _refresh_plan_stats(self, project_id: str, plan_id: str) -> None:
        plans = self._plans_for(project_id)
        plan = plans.get(plan_id)
        if plan is None:
            return
        tasks = self._tasks_for(project_id, plan_id)
        milestones = self._milestones_for(project_id, plan_id)
        cpm = self._cpm_for(project_id, plan_id).get(str(plan.version))
        plans[plan_id] = plan.model_copy(
            update={
                "task_count": len(tasks),
                "milestone_count": len(milestones),
                "critical_duration": cpm.total_duration_days if cpm else None,
                "updated_at": datetime.now(UTC),
            }
        )

    def _descendants(self, project_id: str, plan_id: str, task_id: str) -> list[str]:
        tasks = self._tasks_for(project_id, plan_id)
        found: list[str] = []
        stack = [task_id]
        while stack:
            current = stack.pop()
            for candidate_id, candidate in tasks.items():
                if candidate.parent_id == current and candidate_id not in found:
                    found.append(candidate_id)
                    stack.append(candidate_id)
        return found

    # ---------- 计划 ----------
    def create_plan(self, project_id: str, data: SchedulePlanInput) -> SchedulePlan:
        key, cached = self._check_idem(project_id, "create_plan", data.idempotency_key)
        if cached is not None:
            return cached
        with self._atomic(project_id):
            with self._lock:
                self._ensure_code(project_id, data.code)
                now = datetime.now(UTC)
                plan_id = uuid4().hex
                plan = SchedulePlan(
                    id=plan_id,
                    project_id=project_id,
                    root_plan_id=plan_id,
                    code=data.code,
                    name=data.name,
                    plan_type=data.plan_type,
                    version=1,
                    start_date=data.start_date,
                    end_date=data.end_date,
                    compiler=data.compiler,
                    compiled_date=data.compiled_date or now.date(),
                    description=data.description,
                    status="draft",
                    created_at=now,
                    updated_at=now,
                )
                self._plans_for(project_id)[plan_id] = plan
                self._event(
                    project_id,
                    "schedule_plan",
                    plan_id,
                    "create",
                    to_status="draft",
                    actor=data.operator,
                    reason=data.reason,
                )
                self._remember(project_id, key, plan)
                return plan

    def list_plans(
        self,
        project_id: str,
        *,
        search: str | None = None,
        status: str | None = None,
    ) -> list[SchedulePlan]:
        with self._lock:
            term = search.casefold() if search else None
            plans = [
                plan.model_copy(deep=True)
                for plan in self._plans_for(project_id).values()
                if (
                    not term
                    or term in plan.code.casefold()
                    or term in plan.name.casefold()
                    or term in plan.plan_type.casefold()
                )
                and (status is None or plan.status == status)
            ]
            return sorted(plans, key=lambda plan: (plan.code, plan.version))

    def get_plan(self, project_id: str, plan_id: str) -> SchedulePlan:
        with self._lock:
            return self._require_plan(project_id, plan_id).model_copy(deep=True)

    def update_plan(
        self, project_id: str, plan_id: str, data: SchedulePlanPatch
    ) -> SchedulePlan:
        key, cached = self._check_idem(project_id, f"update_plan:{plan_id}", data.idempotency_key)
        if cached is not None:
            return cached
        with self._atomic(project_id):
            with self._lock:
                plan = self._require_plan(project_id, plan_id)
                self._editable(plan)
                updated = plan.model_copy(
                    update={
                        "name": data.name if data.name is not None else plan.name,
                        "plan_type": data.plan_type or plan.plan_type,
                        "start_date": data.start_date or plan.start_date,
                        "end_date": data.end_date or plan.end_date,
                        "compiler": data.compiler or plan.compiler,
                        "compiled_date": data.compiled_date or plan.compiled_date,
                        "description": data.description or plan.description,
                        "updated_at": datetime.now(UTC),
                    }
                )
                if updated.end_date < updated.start_date:
                    raise BusinessRuleError("计划完成日期不得早于开始日期")
                self._plans_for(project_id)[plan_id] = updated
                self._event(
                    project_id,
                    "schedule_plan",
                    plan_id,
                    "update",
                    actor=data.operator,
                    reason=data.reason,
                )
                self._remember(project_id, key, updated)
                return updated

    def plan_action(
        self, project_id: str, plan_id: str, action: str, data: PlanActionInput
    ) -> SchedulePlan:
        key, cached = self._check_idem(
            project_id, f"plan_action:{plan_id}:{action}", data.idempotency_key
        )
        if cached is not None:
            return cached
        with self._atomic(project_id):
            with self._lock:
                plan = self._require_plan(project_id, plan_id)
                current = plan.status
                if action == "review":
                    target_status: str | None = data.result
                    if target_status not in STATUS_TRANSITIONS.get(current, ()):
                        raise BusinessRuleError(
                            f"计划状态 {current} 不允许审核为 {target_status or '空结果'}"
                        )
                elif action in {"submit", "publish", "archive", "revise"}:
                    targets = {
                        "submit": "pending_review",
                        "publish": "published",
                        "archive": "archived",
                        "revise": "draft",
                    }
                    target_status = targets[action]
                    if target_status not in STATUS_TRANSITIONS.get(current, ()):
                        raise BusinessRuleError(
                            f"计划状态 {current} 不允许执行 {action} 操作"
                        )
                else:
                    raise BusinessRuleError(f"未知计划操作：{action}")
                now = datetime.now(UTC)
                updated = plan.model_copy(
                    update={"status": target_status, "updated_at": now}
                )
                self._plans_for(project_id)[plan_id] = updated
                self._event(
                    project_id,
                    "schedule_plan",
                    plan_id,
                    action,
                    from_status=current,
                    to_status=target_status,
                    actor=data.operator,
                    reason=data.comment or data.reason,
                )
                self._remember(project_id, key, updated)
                return updated

    def version_history(self, project_id: str, plan_id: str) -> list[SchedulePlan]:
        with self._lock:
            plan = self._require_plan(project_id, plan_id)
            versions = [
                item.model_copy(deep=True)
                for item in self._plans_for(project_id).values()
                if item.root_plan_id == plan.root_plan_id
            ]
            return sorted(versions, key=lambda item: item.version)

    def copy_plan(self, project_id: str, plan_id: str, data: PlanCopyInput) -> SchedulePlan:
        key, cached = self._check_idem(project_id, f"copy_plan:{plan_id}", data.idempotency_key)
        if cached is not None:
            return cached
        with self._atomic(project_id):
            with self._lock:
                source = self._require_plan(project_id, plan_id)
                self._ensure_code(project_id, data.code)
                now = datetime.now(UTC)
                new_id = uuid4().hex
                history = self.version_history(project_id, plan_id)
                new_plan = SchedulePlan(
                    id=new_id,
                    project_id=project_id,
                    root_plan_id=source.root_plan_id,
                    code=data.code,
                    name=data.name or source.name,
                    plan_type=source.plan_type,
                    version=max((item.version for item in history), default=0) + 1,
                    start_date=data.start_date or source.start_date,
                    end_date=data.end_date or source.end_date,
                    compiler=source.compiler,
                    compiled_date=now.date(),
                    description=source.description,
                    status="draft",
                    predecessor_plan_id=source.id,
                    created_at=now,
                    updated_at=now,
                )
                if new_plan.end_date < new_plan.start_date:
                    raise BusinessRuleError("复制后的计划完成日期不得早于开始日期")
                self._plans_for(project_id)[new_id] = new_plan
                task_map: dict[str, str] = {}
                for task in self._tasks_for(project_id, plan_id).values():
                    task_id = uuid4().hex
                    task_map[task.id] = task_id
                    copied = task.model_copy(
                        update={
                            "id": task_id,
                            "plan_id": new_id,
                            "parent_id": None,
                            "is_critical": False,
                            "created_at": now,
                            "updated_at": now,
                        }
                    )
                    self._tasks_for(project_id, new_id)[task_id] = copied
                for task in self._tasks_for(project_id, plan_id).values():
                    if task.parent_id and task.id in task_map:
                        new_task_id = task_map[task.id]
                        current = self._tasks_for(project_id, new_id)[new_task_id]
                        self._tasks_for(project_id, new_id)[new_task_id] = current.model_copy(
                            update={"parent_id": task_map.get(task.parent_id)}
                        )
                for relation in self._relations_for(project_id, plan_id).values():
                    relation_id = uuid4().hex
                    self._relations_for(project_id, new_id)[relation_id] = relation.model_copy(
                        update={
                            "id": relation_id,
                            "plan_id": new_id,
                            "predecessor_id": task_map[relation.predecessor_id],
                            "successor_id": task_map[relation.successor_id],
                            "created_at": now,
                            "updated_at": now,
                        }
                    )
                for milestone in self._milestones_for(project_id, plan_id).values():
                    milestone_id = uuid4().hex
                    self._milestones_for(project_id, new_id)[milestone_id] = milestone.model_copy(
                        update={
                            "id": milestone_id,
                            "plan_id": new_id,
                            "code": f"{milestone.code}-V{new_plan.version}",
                            "task_id": task_map.get(milestone.task_id)
                            if milestone.task_id
                            else None,
                            "created_at": now,
                            "updated_at": now,
                        }
                    )
                self._recalculate(project_id, new_id)
                self._refresh_plan_stats(project_id, new_id)
                self._event(
                    project_id,
                    "schedule_plan",
                    new_id,
                    "copy",
                    from_status=source.status,
                    to_status="draft",
                    actor=data.operator,
                    reason=data.reason,
                )
                copied_plan = self._plans_for(project_id)[new_id]
                self._remember(project_id, key, copied_plan)
                return copied_plan


    # ---------- 计划任务 ----------
    def list_tasks(self, project_id: str, plan_id: str) -> list[ScheduleTask]:
        with self._lock:
            self._require_plan(project_id, plan_id)
            tasks = [
                task.model_copy(deep=True)
                for task in self._tasks_for(project_id, plan_id).values()
            ]
            return sorted(tasks, key=lambda task: (task.start_date, task.code))

    def _wbs_task(self, project_id: str, wbs_task_id: str) -> WbsTask:
        try:
            task = self._wbs_lookup(project_id, wbs_task_id)
        except NotFoundError as exc:
            raise BusinessRuleError("WBS 任务不存在或不属于当前项目") from exc
        if task is None or task.project_id != project_id:
            raise BusinessRuleError("WBS 任务不存在或不属于当前项目")
        return task

    def _validate_task_dates(
        self,
        *,
        start_date: date,
        end_date: date,
        is_milestone: bool,
        duration_days: int | None,
    ) -> int:
        if end_date < start_date:
            raise BusinessRuleError("任务完成日期不得早于开始日期")
        computed = 0 if is_milestone else (end_date - start_date).days + 1
        if is_milestone and start_date != end_date:
            raise BusinessRuleError("里程碑工期必须为零，开始日期与完成日期必须相同")
        if duration_days is not None and duration_days != computed:
            raise BusinessRuleError("任务工期与计划起止日期不一致")
        return computed

    def add_task(self, project_id: str, plan_id: str, data: ScheduleTaskInput) -> ScheduleTask:
        key, cached = self._check_idem(project_id, f"add_task:{plan_id}", data.idempotency_key)
        if cached is not None:
            return cached
        with self._atomic(project_id):
            with self._lock:
                plan = self._require_plan(project_id, plan_id)
                self._editable(plan)
                tasks = self._tasks_for(project_id, plan_id)
                self._ensure_task_code(project_id, plan_id, data.code)
                if any(task.wbs_task_id == data.wbs_task_id for task in tasks.values()):
                    raise ConflictError("同一计划内不得重复关联同一 WBS 任务")
                if data.parent_id and data.parent_id not in tasks:
                    raise NotFoundError("父计划任务不存在")
                wbs_task = self._wbs_task(project_id, data.wbs_task_id)
                duration = self._validate_task_dates(
                    start_date=data.start_date,
                    end_date=data.end_date,
                    is_milestone=data.is_milestone,
                    duration_days=data.duration_days,
                )
                if data.parent_id:
                    parent = tasks[data.parent_id]
                    if data.start_date < parent.start_date or data.end_date > parent.end_date:
                        raise BusinessRuleError("子任务日期范围必须包含在父任务日期范围内")
                if data.status == "completed" and data.actual_percent < 100:
                    raise BusinessRuleError("已完成任务的实际完成百分比必须为 100")
                now = datetime.now(UTC)
                task = ScheduleTask(
                    id=uuid4().hex,
                    project_id=project_id,
                    plan_id=plan_id,
                    code=data.code,
                    wbs_task_id=data.wbs_task_id,
                    wbs_task_code=wbs_task.code,
                    wbs_task_name=wbs_task.name,
                    name=data.name,
                    parent_id=data.parent_id,
                    start_date=data.start_date,
                    end_date=data.end_date,
                    duration_days=duration,
                    actual_start=data.actual_start,
                    actual_end=data.actual_end,
                    actual_percent=data.actual_percent,
                    status=data.status,
                    is_milestone=data.is_milestone,
                    responsible_unit=data.responsible_unit,
                    note=data.note,
                    created_at=now,
                    updated_at=now,
                )
                tasks[task.id] = task
                self._recalculate(project_id, plan_id)
                self._event(
                    project_id,
                    "schedule_task",
                    task.id,
                    "create",
                    to_status=task.status,
                    actor=data.operator,
                    reason=data.reason,
                )
                created = tasks[task.id]
                self._remember(project_id, key, created)
                return created

    def update_task(
        self, project_id: str, plan_id: str, task_id: str, data: ScheduleTaskPatch
    ) -> ScheduleTask:
        key, cached = self._check_idem(project_id, f"update_task:{task_id}", data.idempotency_key)
        if cached is not None:
            return cached
        with self._atomic(project_id):
            with self._lock:
                plan = self._require_plan(project_id, plan_id)
                self._editable(plan)
                tasks = self._tasks_for(project_id, plan_id)
                task = self._require_task(project_id, plan_id, task_id)
                if data.parent_id:
                    descendants = self._descendants(project_id, plan_id, task_id)
                    if data.parent_id in descendants or data.parent_id == task_id:
                        raise BusinessRuleError("父任务不能是自身或自己的后代")
                    if data.parent_id not in tasks:
                        raise NotFoundError("父计划任务不存在")
                start_date = data.start_date or task.start_date
                end_date = data.end_date or task.end_date
                is_milestone = task.is_milestone if data.is_milestone is None else data.is_milestone
                duration = self._validate_task_dates(
                    start_date=start_date,
                    end_date=end_date,
                    is_milestone=is_milestone,
                    duration_days=data.duration_days,
                )
                new_status = data.status or task.status
                new_percent = (
                    task.actual_percent if data.actual_percent is None else data.actual_percent
                )
                if task.status == "completed" and new_status != "completed" and not data.reason:
                    raise BusinessRuleError("已完成任务重新打开必须填写原因")
                if new_status == "completed" and new_percent < 100:
                    raise BusinessRuleError("已完成任务的实际完成百分比必须为 100")
                if data.parent_id:
                    parent = tasks[data.parent_id]
                    if start_date < parent.start_date or end_date > parent.end_date:
                        raise BusinessRuleError("子任务日期范围必须包含在父任务日期范围内")
                updated = task.model_copy(
                    update={
                        "name": data.name or task.name,
                        "parent_id": data.parent_id,
                        "start_date": start_date,
                        "end_date": end_date,
                        "duration_days": duration,
                        "status": new_status,
                        "is_milestone": is_milestone,
                        "actual_start": data.actual_start or task.actual_start,
                        "actual_end": data.actual_end or task.actual_end,
                        "actual_percent": new_percent,
                        "responsible_unit": data.responsible_unit or task.responsible_unit,
                        "note": data.note or task.note,
                        "updated_at": datetime.now(UTC),
                    }
                )
                tasks[task_id] = updated
                self._recalculate(project_id, plan_id)
                self._event(
                    project_id,
                    "schedule_task",
                    task_id,
                    "update",
                    from_status=task.status,
                    to_status=updated.status,
                    actor=data.operator,
                    reason=data.reason,
                )
                result = tasks[task_id]
                self._remember(project_id, key, result)
                return result

    def remove_task(
        self, project_id: str, plan_id: str, task_id: str, reason: str | None
    ) -> None:
        with self._atomic(project_id):
            with self._lock:
                plan = self._require_plan(project_id, plan_id)
                self._editable(plan)
                tasks = self._tasks_for(project_id, plan_id)
                task = self._require_task(project_id, plan_id, task_id)
                affected = {task_id, *self._descendants(project_id, plan_id, task_id)}
                relations = self._relations_for(project_id, plan_id)
                for relation_id, relation in list(relations.items()):
                    if relation.predecessor_id in affected or relation.successor_id in affected:
                        del relations[relation_id]
                        self._event(
                            project_id,
                            "dependency",
                            relation_id,
                            "delete_cascade",
                            actor=reason,
                            reason=reason,
                        )
                milestones = self._milestones_for(project_id, plan_id)
                for milestone_id, milestone in list(milestones.items()):
                    if milestone.task_id in affected:
                        milestones[milestone_id] = milestone.model_copy(
                            update={"task_id": None, "updated_at": datetime.now(UTC)}
                        )
                for affected_id in affected:
                    tasks.pop(affected_id, None)
                self._recalculate(project_id, plan_id)
                self._event(
                    project_id,
                    "schedule_task",
                    task_id,
                    "delete",
                    from_status=task.status,
                    actor=reason,
                    reason=reason,
                )

        # ---------- 任务逻辑关系 ----------
    def list_relations(self, project_id: str, plan_id: str) -> list[Dependency]:
        with self._lock:
            self._require_plan(project_id, plan_id)
            return [
                relation.model_copy(deep=True)
                for relation in self._relations_for(project_id, plan_id).values()
            ]

    def _validate_relations(
        self,
        project_id: str,
        plan_id: str,
        relations: list[Dependency],
    ) -> None:
        tasks = list(self._tasks_for(project_id, plan_id).values())
        version = self._require_plan(project_id, plan_id).version
        calculate_cpm(plan_id, project_id, tasks, relations, version)

    def add_relation(
        self, project_id: str, plan_id: str, data: DependencyInput
    ) -> Dependency:
        key, cached = self._check_idem(project_id, f"add_relation:{plan_id}", data.idempotency_key)
        if cached is not None:
            return cached
        with self._atomic(project_id):
            with self._lock:
                plan = self._require_plan(project_id, plan_id)
                self._editable(plan)
                tasks = self._tasks_for(project_id, plan_id)
                if data.predecessor_id == data.successor_id:
                    raise BusinessRuleError("任务不得依赖自身")
                if data.predecessor_id not in tasks or data.successor_id not in tasks:
                    raise NotFoundError("逻辑关系引用的计划任务不存在")
                relations = self._relations_for(project_id, plan_id)
                if any(
                    relation.predecessor_id == data.predecessor_id
                    and relation.successor_id == data.successor_id
                    and relation.relation_type == data.relation_type
                    for relation in relations.values()
                ):
                    raise ConflictError("相同依赖关系已存在")
                now = datetime.now(UTC)
                relation = Dependency(
                    id=uuid4().hex,
                    project_id=project_id,
                    plan_id=plan_id,
                    predecessor_id=data.predecessor_id,
                    successor_id=data.successor_id,
                    relation_type=data.relation_type,
                    lag_days=data.lag_days,
                    lead_days=data.lead_days,
                    created_at=now,
                    updated_at=now,
                    reason=data.reason,
                )
                tentative = [*relations.values(), relation]
                self._validate_relations(project_id, plan_id, tentative)
                relations[relation.id] = relation
                self._recalculate(project_id, plan_id)
                self._event(
                    project_id,
                    "dependency",
                    relation.id,
                    "create",
                    actor=data.operator,
                    reason=data.reason,
                )
                self._remember(project_id, key, relation)
                return relation

    def update_relation(
        self,
        project_id: str,
        plan_id: str,
        relation_id: str,
        data: DependencyPatch,
    ) -> Dependency:
        key, cached = self._check_idem(
            project_id, f"update_relation:{relation_id}", data.idempotency_key
        )
        if cached is not None:
            return cached
        with self._atomic(project_id):
            with self._lock:
                plan = self._require_plan(project_id, plan_id)
                self._editable(plan)
                relations = self._relations_for(project_id, plan_id)
                relation = self._require_relation(project_id, plan_id, relation_id)
                updated = relation.model_copy(
                    update={
                        "relation_type": data.relation_type or relation.relation_type,
                        "lag_days": relation.lag_days if data.lag_days is None else data.lag_days,
                        "lead_days": (
                            relation.lead_days if data.lead_days is None else data.lead_days
                        ),
                        "updated_at": datetime.now(UTC),
                        "reason": data.reason or relation.reason,
                    }
                )
                if updated.lag_days > 0 and updated.lead_days > 0:
                    raise BusinessRuleError("同一关系不得同时设置正的 Lag 与 Lead")
                tentative = [
                    updated if item.id == relation_id else item
                    for item in relations.values()
                ]
                self._validate_relations(project_id, plan_id, tentative)
                relations[relation_id] = updated
                self._recalculate(project_id, plan_id)
                self._event(
                    project_id,
                    "dependency",
                    relation_id,
                    "update",
                    actor=data.operator,
                    reason=data.reason,
                )
                self._remember(project_id, key, updated)
                return updated

    def remove_relation(
        self, project_id: str, plan_id: str, relation_id: str, reason: str | None
    ) -> None:
        with self._atomic(project_id):
            with self._lock:
                plan = self._require_plan(project_id, plan_id)
                self._editable(plan)
                relations = self._relations_for(project_id, plan_id)
                self._require_relation(project_id, plan_id, relation_id)
                del relations[relation_id]
                self._recalculate(project_id, plan_id)
                self._event(
                    project_id,
                    "dependency",
                    relation_id,
                    "delete",
                    actor=reason,
                    reason=reason,
                )

    # ---------- 里程碑 ----------
    def list_milestones(self, project_id: str, plan_id: str) -> list[Milestone]:
        with self._lock:
            self._require_plan(project_id, plan_id)
            items = [
                item.model_copy(deep=True)
                for item in self._milestones_for(project_id, plan_id).values()
            ]
            return sorted(items, key=lambda item: (item.planned_date, item.code))

    def add_milestone(
        self, project_id: str, plan_id: str, data: MilestoneInput
    ) -> Milestone:
        key, cached = self._check_idem(project_id, f"add_milestone:{plan_id}", data.idempotency_key)
        if cached is not None:
            return cached
        with self._atomic(project_id):
            with self._lock:
                plan = self._require_plan(project_id, plan_id)
                self._editable(plan)
                tasks = self._tasks_for(project_id, plan_id)
                if data.task_id:
                    if data.task_id not in tasks:
                        raise NotFoundError("里程碑关联任务不存在")
                    linked = tasks[data.task_id]
                    if not linked.is_milestone:
                        raise BusinessRuleError("里程碑必须关联标记为里程碑的计划任务")
                    if linked.start_date != data.planned_date:
                        raise BusinessRuleError("里程碑计划日期必须与关联任务日期一致")
                now = datetime.now(UTC)
                milestone = Milestone(
                    id=uuid4().hex,
                    project_id=project_id,
                    plan_id=plan_id,
                    code=f"MS-{self._counter(project_id, f'milestone:{plan_id}'):04d}",
                    name=data.name,
                    task_id=data.task_id,
                    planned_date=data.planned_date,
                    milestone_type=data.milestone_type,
                    importance=data.importance,
                    responsible_unit=data.responsible_unit,
                    note=data.note,
                    variance_days=0,
                    created_at=now,
                    updated_at=now,
                )
                milestones = self._milestones_for(project_id, plan_id)
                milestones[milestone.id] = milestone
                self._refresh_plan_stats(project_id, plan_id)
                self._event(
                    project_id,
                    "milestone",
                    milestone.id,
                    "create",
                    actor=data.operator,
                    reason=data.reason,
                )
                self._remember(project_id, key, milestone)
                return milestone

    def update_milestone(
        self,
        project_id: str,
        plan_id: str,
        milestone_id: str,
        data: MilestonePatch,
    ) -> Milestone:
        key, cached = self._check_idem(
            project_id, f"update_milestone:{milestone_id}", data.idempotency_key
        )
        if cached is not None:
            return cached
        with self._atomic(project_id):
            with self._lock:
                plan = self._require_plan(project_id, plan_id)
                self._editable(plan)
                milestones = self._milestones_for(project_id, plan_id)
                milestone = self._require_milestone(project_id, plan_id, milestone_id)
                task_id = milestone.task_id if data.task_id is None else data.task_id
                planned_date = data.planned_date or milestone.planned_date
                if task_id:
                    task = self._require_task(project_id, plan_id, task_id)
                    if not task.is_milestone:
                        raise BusinessRuleError("里程碑必须关联标记为里程碑的计划任务")
                    if task.start_date != planned_date:
                        raise BusinessRuleError("里程碑计划日期必须与关联任务日期一致")
                updated = milestone.model_copy(
                    update={
                        "name": data.name or milestone.name,
                        "task_id": task_id,
                        "planned_date": planned_date,
                        "milestone_type": data.milestone_type or milestone.milestone_type,
                        "importance": data.importance or milestone.importance,
                        "responsible_unit": data.responsible_unit or milestone.responsible_unit,
                        "note": data.note or milestone.note,
                        "updated_at": datetime.now(UTC),
                    }
                )
                milestones[milestone_id] = updated
                self._event(
                    project_id,
                    "milestone",
                    milestone_id,
                    "update",
                    actor=data.operator,
                    reason=data.reason,
                )
                self._remember(project_id, key, updated)
                return updated

    def complete_milestone(
        self,
        project_id: str,
        plan_id: str,
        milestone_id: str,
        data: MilestoneCompleteInput,
    ) -> Milestone:
        key, cached = self._check_idem(
            project_id, f"complete_milestone:{milestone_id}", data.idempotency_key
        )
        if cached is not None:
            return cached
        with self._atomic(project_id):
            with self._lock:
                plan = self._require_plan(project_id, plan_id)
                self._editable(plan)
                milestones = self._milestones_for(project_id, plan_id)
                milestone = self._require_milestone(project_id, plan_id, milestone_id)
                if data.result == "reopened":
                    if not milestone.is_completed and not data.reason:
                        raise BusinessRuleError("撤销里程碑完成状态必须填写原因")
                    actual_date = None
                    completed = False
                else:
                    actual_date = data.actual_date
                    completed = True
                updated = milestone.model_copy(
                    update={
                        "actual_date": actual_date,
                        "is_completed": completed,
                        "variance_days": (
                            (actual_date - milestone.planned_date).days
                            if actual_date
                            else None
                        ),
                        "updated_at": datetime.now(UTC),
                    }
                )
                milestones[milestone_id] = updated
                self._event(
                    project_id,
                    "milestone",
                    milestone_id,
                    "complete" if completed else "reopen",
                    from_status="completed" if milestone.is_completed else "open",
                    to_status="completed" if completed else "open",
                    actor=data.operator,
                    reason=data.reason,
                )
                self._remember(project_id, key, updated)
                return updated


    # ---------- 基准与版本 ----------
    def create_baseline(
        self, project_id: str, plan_id: str, data: BaselineInput
    ) -> BaselineSnapshot:
        key, cached = self._check_idem(project_id, f"baseline:{plan_id}", data.idempotency_key)
        if cached is not None:
            return cached
        with self._atomic(project_id):
            with self._lock:
                plan = self._require_plan(project_id, plan_id)
                baselines = self._baselines_for(project_id, plan_id)
                tasks = list(self._tasks_for(project_id, plan_id).values())
                relations = list(self._relations_for(project_id, plan_id).values())
                milestones = list(self._milestones_for(project_id, plan_id).values())
                if not tasks:
                    raise BusinessRuleError("计划任务为空，不能创建基准")
                version = max((item.version for item in baselines.values()), default=0) + 1
                snapshot_tasks = [
                    BaselineTask(
                        task_id=task.id,
                        code=task.code,
                        name=task.name,
                        wbs_task_id=task.wbs_task_id,
                        parent_id=task.parent_id,
                        start_date=task.start_date,
                        end_date=task.end_date,
                        duration_days=task.duration_days,
                        is_milestone=task.is_milestone,
                        responsible_unit=task.responsible_unit,
                    )
                    for task in sorted(tasks, key=lambda item: item.code)
                ]
                snapshot_relations = [
                    {
                        "id": relation.id,
                        "predecessor_id": relation.predecessor_id,
                        "successor_id": relation.successor_id,
                        "relation_type": relation.relation_type,
                        "lag_days": relation.lag_days,
                        "lead_days": relation.lead_days,
                    }
                    for relation in sorted(relations, key=lambda item: item.id)
                ]
                snapshot_milestones = [
                    {
                        "id": item.id,
                        "code": item.code,
                        "name": item.name,
                        "task_id": item.task_id,
                        "planned_date": item.planned_date.isoformat(),
                        "importance": item.importance,
                        "responsible_unit": item.responsible_unit,
                    }
                    for item in sorted(milestones, key=lambda item: item.code)
                ]
                digest_source = {
                    "tasks": [item.model_dump(mode="json") for item in snapshot_tasks],
                    "relations": snapshot_relations,
                    "milestones": snapshot_milestones,
                }
                digest_raw = json.dumps(
                    digest_source, ensure_ascii=False, sort_keys=True, separators=(",", ":")
                )
                cpm = self._cpm_for(project_id, plan_id).get(str(plan.version))
                if cpm is None:
                    cpm = calculate_cpm(
                        plan_id, project_id, tasks, relations, plan.version
                    )
                    self._cpm_for(project_id, plan_id)[str(plan.version)] = cpm
                now = datetime.now(UTC)
                baseline = BaselineSnapshot(
                    id=uuid4().hex,
                    project_id=project_id,
                    plan_id=plan_id,
                    root_plan_id=plan.root_plan_id,
                    version=version,
                    name=data.name,
                    effective_date=data.effective_date,
                    description=data.description,
                    created_at=now,
                    operator=data.operator,
                    task_count=len(snapshot_tasks),
                    duration_days=cpm.total_duration_days,
                    digest=hashlib.sha256(digest_raw.encode("utf-8")).hexdigest(),
                    tasks=snapshot_tasks,
                    relations=snapshot_relations,
                    milestones=snapshot_milestones,
                )
                baselines[baseline.id] = baseline
                self._event(
                    project_id,
                    "baseline",
                    baseline.id,
                    "create",
                    actor=data.operator,
                    reason=data.reason,
                )
                self._remember(project_id, key, baseline)
                return baseline

    def list_baselines(self, project_id: str, plan_id: str) -> list[BaselineSnapshot]:
        with self._lock:
            self._require_plan(project_id, plan_id)
            items = [
                item.model_copy(deep=True)
                for item in self._baselines_for(project_id, plan_id).values()
            ]
            return sorted(items, key=lambda item: item.version)

    def compare_baselines(
        self,
        project_id: str,
        plan_id: str,
        baseline_id: str,
        other_baseline_id: str | None,
    ) -> VersionDiff:
        with self._lock:
            self._require_plan(project_id, plan_id)
            baselines = self._baselines_for(project_id, plan_id)
            before = baselines.get(baseline_id)
            if before is None:
                raise NotFoundError("基准版本不存在")
            after = (
                baselines.get(other_baseline_id)
                if other_baseline_id
                else self._current_baseline_view(project_id, plan_id)
            )
            if after is None:
                raise NotFoundError("用于比较的基准或当前计划不存在")
            changes: list[VersionDiffItem] = []
            before_tasks = {item.task_id: item for item in before.tasks}
            after_tasks = {item.task_id: item for item in after.tasks}
            for task_id in sorted(set(before_tasks) | set(after_tasks)):
                old = before_tasks.get(task_id)
                new = after_tasks.get(task_id)
                if old is None or new is None:
                    label = new if new is not None else old
                    assert label is not None
                    changes.append(
                        VersionDiffItem(
                            task_id=task_id,
                            code=label.code,
                            name=label.name,
                            field="existence",
                            before="present" if old else "absent",
                            after="present" if new else "absent",
                        )
                    )
                    continue
                fields = (
                    "start_date",
                    "end_date",
                    "duration_days",
                    "is_milestone",
                    "responsible_unit",
                )
                for field in fields:
                    old_value = getattr(old, field)
                    new_value = getattr(new, field)
                    if old_value != new_value:
                        changes.append(
                            VersionDiffItem(
                                task_id=task_id,
                                code=new.code,
                                name=new.name,
                                field=field,
                                before=old_value,
                                after=new_value,
                            )
                        )
            return VersionDiff(
                project_id=project_id,
                plan_id=plan_id,
                from_version_id=before.id,
                from_version_name=before.name,
                to_version_id=after.id,
                to_version_name=after.name,
                changes=changes,
            )

    def _current_baseline_view(
        self, project_id: str, plan_id: str
    ) -> BaselineSnapshot | None:
        plan = self._require_plan(project_id, plan_id)
        tasks = list(self._tasks_for(project_id, plan_id).values())
        if not tasks:
            return None
        cpm = self._cpm_for(project_id, plan_id).get(str(plan.version))
        return BaselineSnapshot(
            id=f"current-{plan.id}",
            project_id=project_id,
            plan_id=plan_id,
            root_plan_id=plan.root_plan_id,
            version=plan.version,
            name="当前计划",
            effective_date=datetime.now(UTC).date(),
            created_at=datetime.now(UTC),
            task_count=len(tasks),
            duration_days=cpm.total_duration_days if cpm else 0,
            digest=cpm.input_digest if cpm else "",
            tasks=[
                BaselineTask(
                    task_id=task.id,
                    code=task.code,
                    name=task.name,
                    wbs_task_id=task.wbs_task_id,
                    parent_id=task.parent_id,
                    start_date=task.start_date,
                    end_date=task.end_date,
                    duration_days=task.duration_days,
                    is_milestone=task.is_milestone,
                    responsible_unit=task.responsible_unit,
                )
                for task in tasks
            ],
            relations=[],
            milestones=[],
        )

    def calculate(self, project_id: str, plan_id: str) -> CpmResult:
        with self._atomic(project_id):
            with self._lock:
                return self._recalculate(project_id, plan_id)

    def cpm_result(self, project_id: str, plan_id: str) -> CpmResult:
        with self._lock:
            plan = self._require_plan(project_id, plan_id)
            result = self._cpm_for(project_id, plan_id).get(str(plan.version))
            if result is None:
                return calculate_cpm(
                    plan_id,
                    project_id,
                    list(self._tasks_for(project_id, plan_id).values()),
                    list(self._relations_for(project_id, plan_id).values()),
                    plan.version,
                )
            return result


    # ---------- 偏差、预警与统计 ----------
    @staticmethod
    def _planned_percent(task: ScheduleTask, today: date) -> float:
        if task.is_milestone:
            return 100.0 if today >= task.start_date else 0.0
        if today <= task.start_date:
            return 0.0
        if today >= task.end_date:
            return 100.0
        span = (task.end_date - task.start_date).days
        return round((today - task.start_date).days / span * 100, 2) if span > 0 else 100.0

    def _variance_unlocked(self, project_id: str, plan_id: str, today: date) -> ScheduleVariance:
        plan = self._require_plan(project_id, plan_id)
        tasks = list(self._tasks_for(project_id, plan_id).values())
        milestones = list(self._milestones_for(project_id, plan_id).values())
        cpm = self._cpm_for(project_id, plan_id).get(str(plan.version))
        cpm_by_id = {item.task_id: item for item in cpm.tasks} if cpm else {}
        task_rows: list[VarianceTask] = []
        for task in sorted(tasks, key=lambda item: (item.start_date, item.code)):
            planned_percent = self._planned_percent(task, today)
            variance = round(task.actual_percent - planned_percent, 2)
            start_variance = (
                (task.actual_start - task.start_date).days if task.actual_start else None
            )
            if task.actual_end:
                forecast_end = task.actual_end
            elif task.actual_start:
                remaining = max(0, 100 - task.actual_percent)
                span = max(_duration(task), 1)
                forecast_end = task.actual_start + timedelta(
                    days=round(span * remaining / 100)
                )
            else:
                forecast_end = task.end_date
            finish_variance = (forecast_end - task.end_date).days
            is_critical = task.id in cpm_by_id and cpm_by_id[task.id].is_critical
            is_overdue = today > task.end_date and task.actual_percent < 100
            risk_reason = None
            if is_overdue and is_critical:
                risk_reason = "关键任务已逾期"
            elif is_overdue:
                risk_reason = "任务已逾期"
            elif is_critical and finish_variance > 0:
                risk_reason = "关键任务预测延期"
            task_rows.append(
                VarianceTask(
                    task_id=task.id,
                    code=task.code,
                    name=task.name,
                    planned_start_date=task.start_date,
                    planned_end_date=task.end_date,
                    actual_start_date=task.actual_start,
                    actual_end_date=task.actual_end,
                    planned_percent=planned_percent,
                    actual_percent=task.actual_percent,
                    progress_variance=variance,
                    start_variance_days=start_variance,
                    finish_variance_days=finish_variance,
                    total_float=cpm_by_id[task.id].total_float if task.id in cpm_by_id else None,
                    is_critical=is_critical,
                    is_overdue=is_overdue,
                    risk_reason=risk_reason,
                    forecast_end_date=forecast_end,
                )
            )
        milestone_rows: list[VarianceMilestone] = []
        for milestone in milestones:
            actual_date = milestone.actual_date
            variance_days = (
                (actual_date - milestone.planned_date).days
                if actual_date
                else (today - milestone.planned_date).days
            )
            milestone_rows.append(
                VarianceMilestone(
                    milestone_id=milestone.id,
                    name=milestone.name,
                    planned_date=milestone.planned_date,
                    actual_date=actual_date,
                    variance_days=variance_days,
                    is_overdue=milestone.planned_date < today and not milestone.is_completed,
                    importance=milestone.importance,
                    responsible_unit=milestone.responsible_unit,
                )
            )
        overdue = [row.task_id for row in task_rows if row.is_overdue]
        due_7 = [
            row.task_id
            for row in task_rows
            if row.actual_percent < 100
            and today <= row.planned_end_date <= today + timedelta(days=7)
        ]
        due_30 = [
            row.task_id
            for row in task_rows
            if row.actual_percent < 100
            and today <= row.planned_end_date <= today + timedelta(days=30)
        ]
        critical_delay = [
            row.task_id
            for row in task_rows
            if row.is_critical and (row.is_overdue or (row.finish_variance_days or 0) > 0)
        ]
        planned_percent = (
            round(sum(row.planned_percent for row in task_rows) / len(task_rows), 2)
            if task_rows
            else 0.0
        )
        actual_percent = (
            round(sum(row.actual_percent for row in task_rows) / len(task_rows), 2)
            if task_rows
            else 0.0
        )
        forecast_finish = max(
            (row.forecast_end_date for row in task_rows if row.forecast_end_date),
            default=plan.end_date,
        )
        return ScheduleVariance(
            plan_id=plan_id,
            project_id=project_id,
            as_of=today,
            planned_percent=planned_percent,
            actual_percent=actual_percent,
            progress_variance=round(actual_percent - planned_percent, 2),
            planned_finish_date=plan.end_date,
            forecast_finish_date=forecast_finish,
            finish_variance_days=(forecast_finish - plan.end_date).days,
            overdue_task_ids=overdue,
            due_7_days_task_ids=due_7,
            due_30_days_task_ids=due_30,
            critical_delay_task_ids=critical_delay,
            tasks=task_rows,
            milestones=milestone_rows,
        )

    def variance(
        self, project_id: str, plan_id: str, today: date | None = None
    ) -> ScheduleVariance:
        with self._lock:
            self._require_plan(project_id, plan_id)
            return self._variance_unlocked(project_id, plan_id, today or datetime.now(UTC).date())

    def execution_deviation(
        self, project_id: str, plan_id: str, today: date | None = None
    ) -> ExecutionDeviation:
        """只读的执行偏差分析：复用计划任务与 CPM 结果，不修改任何原始数据。"""
        with self._lock:
            plan = self._require_plan(project_id, plan_id)
            as_of = today or datetime.now(UTC).date()
            tasks = list(self._tasks_for(project_id, plan_id).values())
            cpm = self._cpm_for(project_id, plan_id).get(str(plan.version))
            critical_ids = (
                {item.task_id for item in cpm.tasks if item.is_critical} if cpm else set()
            )
            applicable = plan.status in APPLICABLE_PLAN_STATUS
            rows = [
                _execution_deviation_row(
                    task,
                    as_of,
                    task.id in critical_ids,
                    self._planned_percent(task, as_of),
                    applicable,
                )
                for task in sorted(tasks, key=lambda item: (item.start_date, item.code))
            ]
            summary = _execution_deviation_summary(rows, as_of)
            counts = {
                deviation_type: sum(1 for row in rows if deviation_type in row.deviation_types)
                for deviation_type in VARIANCE_TYPES
            }
            return ExecutionDeviation(
                project_id=project_id,
                plan_id=plan_id,
                plan_code=plan.code,
                plan_name=plan.name,
                plan_status=plan.status,
                as_of=as_of,
                applicable=applicable,
                not_applicable_reason=(
                    None if applicable else f"计划状态为 {plan.status}，未发布计划不做执行偏差判定"
                ),
                summary=summary,
                deviation_counts=counts,
                tasks=rows,
                detail_rule=EXECUTION_DEVIATION_RULE,
            )

    def execution_evidence(
        self, project_id: str, plan_id: str, task_id: str
    ) -> ExecutionEvidence:
        """只读的现场执行证据：按计划任务的 WBS 任务关联查询施工日志。

        只在计划锁内读取计划与任务快照，释放后再查询施工日志仓储，避免计划锁与
        施工日志锁嵌套。日志仅作为现场记录展示，不推断任务是否开工或完成。
        """
        with self._lock:
            plan = self._require_plan(project_id, plan_id)
            task = self._require_task(project_id, plan_id, task_id)
            plan_code, plan_name, plan_status = plan.code, plan.name, plan.status
            snapshot = task.model_copy(deep=True)
        logs = self._site_log_lookup(project_id) if self._site_log_lookup else []
        matched = sorted(
            (
                log
                for log in logs
                if log.project_id == project_id and snapshot.wbs_task_id in log.wbs_task_ids
            ),
            key=lambda item: (item.log_date, item.log_no),
            reverse=True,
        )
        if self._site_log_lookup is None:
            traceability = "施工日志查询能力未接入，无法追溯现场执行证据"
        elif not snapshot.wbs_task_id:
            traceability = "计划任务未关联 WBS 任务，无法追溯施工日志"
        elif not matched:
            traceability = (
                f"未找到关联 WBS 任务 {snapshot.wbs_task_code} 的施工日志；"
                "施工日志仅作现场记录证据，不代表任务已开工或已完成"
            )
        else:
            traceability = "施工日志按关联 WBS 任务匹配，仅作现场记录证据，不代表任务已开工或已完成"
        records, progress_traceability = self._progress_evidence(project_id, snapshot)
        testing, testing_traceability = self._testing_evidence(project_id, snapshot)
        material, material_traceability = self._material_evidence(project_id, snapshot)
        equipment, equipment_traceability = self._equipment_evidence(project_id, snapshot)
        labor, labor_traceability = self._labor_evidence(project_id, snapshot)
        safety, safety_traceability = self._safety_evidence(project_id, snapshot)
        subcontract, subcontract_traceability = self._subcontract_measurements_evidence(
            project_id, snapshot
        )
        return ExecutionEvidence(
            project_id=project_id,
            plan_id=plan_id,
            plan_code=plan_code,
            plan_name=plan_name,
            plan_status=plan_status,
            task_id=snapshot.id,
            task_code=snapshot.code,
            task_name=snapshot.name,
            task_status=snapshot.status,
            wbs_task_id=snapshot.wbs_task_id,
            wbs_task_code=snapshot.wbs_task_code,
            wbs_task_name=snapshot.wbs_task_name,
            log_count=len(matched),
            has_logs=bool(matched),
            logs=[
                ExecutionEvidenceLog(
                    log_id=log.id,
                    log_no=log.log_no,
                    log_date=log.log_date,
                    weekday=log.weekday,
                    title=log.title,
                    overview=log.overview,
                    status=log.status,
                    weather=log.weather,
                    construction_location=log.construction_location,
                    construction_team=log.construction_team,
                    recorder=log.recorder,
                )
                for log in matched
            ],
            progress_record_count=len(records),
            progress_records=records,
            progress_traceability=progress_traceability,
            testing_plan_count=testing.plan_count,
            testing_sample_count=testing.sample_count,
            testing_order_count=testing.order_count,
            testing_report_count=testing.report_count,
            testing_plans=testing.plans,
            testing_traceability=testing_traceability,
            material_site_log_count=material.site_log_count,
            material_usage_count=material.usage_count,
            material_movement_count=material.movement_count,
            material_allocation_count=material.allocation_count,
            material_reversal_count=material.reversal_count,
            material_registered_usage_quantity=material.registered_usage_quantity,
            material_issued_quantity=material.issued_quantity,
            material_verified_source_quantity=material.verified_source_quantity,
            material_allocated_quantity=material.allocated_quantity,
            material_reversed_quantity=material.reversed_quantity,
            material_remaining_effective_quantity=material.remaining_effective_quantity,
            material_untraceable_quantity=material.untraceable_quantity,
            material_unverifiable_amount_quantity=material.unverifiable_amount_quantity,
            material_logs=material.logs,
            material_allocations=material.allocations,
            material_traceability=material_traceability,
            equipment_log_count=equipment.log_count,
            equipment_record_count=equipment.record_count,
            equipment_count=equipment.equipment_count,
            equipment_linked_profile_count=equipment.linked_profile_count,
            equipment_unlinked_profile_count=equipment.unlinked_profile_count,
            equipment_unavailable_profile_count=equipment.unavailable_profile_count,
            equipment_total_machine_shift=equipment.total_machine_shift,
            equipment_total_usage_hours=equipment.total_usage_hours,
            equipment_records=equipment.records,
            equipment_traceability=equipment_traceability,
            labor_log_count=labor.log_count,
            labor_record_count=labor.record_count,
            labor_company_count=labor.company_count,
            labor_team_count=labor.team_count,
            labor_trade_count=labor.trade_count,
            labor_total_attendance_count=labor.total_attendance_count,
            labor_total_working_count=labor.total_working_count,
            labor_total_absence_count=labor.total_absence_count,
            labor_linked_company_count=labor.linked_company_count,
            labor_unlinked_company_count=labor.unlinked_company_count,
            labor_unavailable_company_count=labor.unavailable_company_count,
            labor_linked_team_count=labor.linked_team_count,
            labor_unlinked_team_count=labor.unlinked_team_count,
            labor_unavailable_team_count=labor.unavailable_team_count,
            labor_records=labor.records,
            labor_traceability=labor_traceability,
            safety_inspection_count=safety.inspection_count,
            safety_unqualified_inspection_count=safety.unqualified_inspection_count,
            safety_issue_count=safety.issue_count,
            safety_closed_issue_count=safety.closed_issue_count,
            safety_open_issue_count=safety.open_issue_count,
            safety_rectification_count=safety.rectification_count,
            safety_submitted_rectification_count=safety.submitted_rectification_count,
            safety_passed_rectification_count=safety.passed_rectification_count,
            safety_review_count=safety.review_count,
            safety_passed_review_count=safety.passed_review_count,
            safety_inspections=safety.inspections,
            safety_issues=safety.issues,
            safety_traceability=safety_traceability,
            subcontract_measurement_count=subcontract.measurement_count,
            subcontract_confirmed_measurement_count=subcontract.confirmed_count,
            subcontract_pending_measurement_count=subcontract.pending_count,
            subcontract_returned_measurement_count=subcontract.returned_count,
            subcontract_rejected_measurement_count=subcontract.rejected_count,
            subcontract_voided_measurement_count=subcontract.voided_count,
            subcontract_correction_count=subcontract.correction_count,
            subcontract_measurements=subcontract.records,
            subcontract_traceability=subcontract_traceability,
            traceability=traceability,
            detail_rule=EXECUTION_EVIDENCE_RULE,
        )

    def _progress_evidence(
        self, project_id: str, task: ScheduleTask
    ) -> tuple[list[ExecutionEvidenceProgress], str]:
        """按 WBS 任务读取进度填报历史快照，按 changed_at 倒序返回；不修改 WBS 数据。

        在计划锁之外调用，避免计划锁与 WBS 历史锁嵌套；查询异常直接向上抛出，
        不伪造历史记录，也不伪装成“无历史”。
        """
        if self._wbs_history_lookup is None:
            return [], "WBS 进度历史查询能力未接入，无法追溯进度填报历史"
        if not task.wbs_task_id:
            return [], "计划任务未关联 WBS 任务，无法追溯进度填报历史"
        raw = self._wbs_history_lookup(project_id, task.wbs_task_id)
        matched = sorted(
            (
                item
                for item in raw
                if item.project_id == project_id and item.task_id == task.wbs_task_id
            ),
            key=lambda item: item.changed_at,
            reverse=True,
        )
        records = [
            ExecutionEvidenceProgress(
                record_id=item.id,
                wbs_task_id=item.task_id,
                wbs_task_code=item.task_code,
                changed_at=item.changed_at,
                before_percent=item.before_percent,
                after_percent=item.after_percent,
                before_status=item.before_status,
                after_status=item.after_status,
                before_actual_start=item.before_actual_start,
                after_actual_start=item.after_actual_start,
                before_actual_end=item.before_actual_end,
                after_actual_end=item.after_actual_end,
                note=item.note,
                site_log_ids=item.site_log_ids,
                change_record_ids=item.change_record_ids,
                visit_record_ids=item.visit_record_ids,
                site_logs=[
                    ExecutionEvidenceBriefLog(
                        id=brief.id,
                        log_no=brief.log_no,
                        log_date=brief.log_date,
                        construction_location=brief.construction_location,
                        title=brief.title,
                        overview=brief.overview,
                        status=brief.status,
                    )
                    for brief in item.site_logs
                ],
                change_records=[
                    ExecutionEvidenceBriefChange(
                        id=brief.id,
                        code=brief.code,
                        title=brief.title,
                        change_type=brief.change_type,
                        status=brief.status,
                    )
                    for brief in item.change_records
                ],
                visit_records=[
                    ExecutionEvidenceBriefVisit(
                        id=brief.id,
                        code=brief.code,
                        event_type=brief.event_type,
                        event_description=brief.event_description,
                        status=brief.status,
                    )
                    for brief in item.visit_records
                ],
            )
            for item in matched
        ]
        if not records:
            traceability = (
                f"关联 WBS 任务 {task.wbs_task_code} 暂无进度填报历史；"
                "进度历史仅作填报追溯，不代表计划任务的实际进度"
            )
        else:
            traceability = "进度填报历史按关联 WBS 任务匹配，仅作填报追溯，不覆盖计划任务实际进度"
        return records, traceability

    def _testing_evidence(
        self, project_id: str, task: ScheduleTask
    ) -> tuple[TestingEvidence, str]:
        """按 WBS 任务读取试验检测证据快照；在计划锁之外调用，避免跨仓储锁嵌套。

        关联链路仅使用显式字段：检测计划 wbs_task_id → 取样 plan_id → 委托
        items[].sample_id → 报告 sample_id + order_id。查询异常直接向上抛出，
        不伪装成“没有检测记录”。
        """
        empty = TestingEvidence(
            plan_count=0, sample_count=0, order_count=0, report_count=0, plans=[]
        )
        if self._testing_lookup is None:
            return empty, "工程试验检测查询能力未接入，无法追溯检测证据"
        if not task.wbs_task_id:
            return empty, "计划任务未关联 WBS 任务，无法追溯工程试验检测证据"
        plans = sorted(
            self._testing_lookup(project_id, task.wbs_task_id),
            key=lambda item: (item.plan_no, item.plan_id),
        )
        if not plans:
            return empty, (
                f"未找到关联 WBS 任务 {task.wbs_task_code} 的工程试验检测计划；"
                "检测报告仅作试验检测证据，不等同于项目正式验收结论"
            )
        sample_count = sum(len(item.samples) for item in plans)
        order_count = sum(len(sample.orders) for item in plans for sample in item.samples)
        report_count = len(
            {
                report.report_id
                for item in plans
                for sample in item.samples
                for report in [
                    *sample.reports,
                    *(report for order in sample.orders for report in order.reports),
                ]
            }
        )
        evidence = TestingEvidence(
            plan_count=len(plans),
            sample_count=sample_count,
            order_count=order_count,
            report_count=report_count,
            plans=plans,
        )
        if not sample_count:
            traceability = (
                "检测计划暂无取样记录；检测报告仅作试验检测证据，不等同于项目正式验收结论"
            )
        elif not report_count:
            traceability = (
                "取样记录尚未出具检测报告；检测报告仅作试验检测证据，不等同于项目正式验收结论"
            )
        else:
            traceability = (
                "工程试验检测按 WBS 任务显式关联匹配；检测报告结论仅作原始记录展示，"
                "不等同于项目正式验收结论，也不自动改变任务进度或质量状态"
            )
        return evidence, traceability

    def _material_evidence(
        self, project_id: str, task: ScheduleTask
    ) -> tuple[MaterialEvidence, str]:
        """按 WBS 任务读取现场材料实际消耗证据；在计划锁之外调用。

        关联入口仅使用显式字段：材料成本归集记录与冲正记录的 wbs_task_id 与当前任务
        精确相等。查询异常直接向上抛出，不伪装成“没有材料消耗记录”。
        """
        empty = MaterialEvidence(
            site_log_count=0,
            usage_count=0,
            movement_count=0,
            allocation_source_count=0,
            allocation_count=0,
            reversal_count=0,
            registered_usage_quantity=Decimal("0"),
            issued_quantity=Decimal("0"),
            verified_source_quantity=Decimal("0"),
            allocated_quantity=Decimal("0"),
            reversed_quantity=Decimal("0"),
            remaining_effective_quantity=Decimal("0"),
            untraceable_quantity=Decimal("0"),
            unverifiable_amount_quantity=Decimal("0"),
            logs=[],
            allocations=[],
        )
        if self._material_lookup is None:
            return empty, "材料实际消耗查询能力未接入，无法追溯材料消耗证据"
        if not task.wbs_task_id:
            return empty, "计划任务未关联 WBS 任务，无法追溯材料实际消耗证据"
        evidence = self._material_lookup(project_id, task.wbs_task_id)
        if not evidence.allocation_count and not evidence.usage_count:
            return evidence, (
                f"未找到关联 WBS 任务 {task.wbs_task_code} 的材料实际消耗归集记录；"
                "材料消耗数量不作为工程量或完成率依据"
            )
        traceability = (
            "材料实际消耗按 WBS 任务显式关联匹配；登记使用数量、库存出库数量、"
            "已核实来源数量与已归集数量口径不同，不可互相替代，也不推断工程完成率"
        )
        if evidence.reversal_count:
            traceability += "；存在冲正记录，冲正金额为成本冲减，不重复扣减"
        if evidence.untraceable_quantity > 0:
            traceability += "；存在来源不可追溯的使用数量"
        if evidence.unverifiable_amount_quantity > 0:
            traceability += "；存在金额不可核实的数量，未按材料目录价推算"
        return evidence, traceability

    def _equipment_evidence(
        self, project_id: str, task: ScheduleTask
    ) -> tuple[EquipmentEvidence, str]:
        """按 WBS 任务读取设备实际投入证据；在计划锁之外调用。

        关联仅使用施工日志设备投入记录的显式 wbs_task_id 与当前任务精确匹配，
        不按设备编号、名称、地点或日期推断归属；查询异常直接向上抛出。
        """
        empty = EquipmentEvidence(
            log_count=0,
            record_count=0,
            equipment_count=0,
            linked_profile_count=0,
            unlinked_profile_count=0,
            unavailable_profile_count=0,
            total_machine_shift=Decimal("0"),
            total_usage_hours=Decimal("0"),
            records=[],
        )
        if self._equipment_lookup is None:
            return empty, "设备投入证据查询能力未接入，无法追溯设备实际投入"
        if not task.wbs_task_id:
            return empty, "计划任务未关联 WBS 任务，无法追溯设备实际投入证据"
        evidence = self._equipment_lookup(project_id, task.wbs_task_id)
        if not evidence.record_count:
            return evidence, (
                f"未找到关联 WBS 任务 {task.wbs_task_code} 的设备投入记录；"
                "设备投入台班与时长不作为工程量或完成率依据"
            )
        traceability = (
            "设备实际投入按施工日志设备投入记录的显式 WBS 任务关联匹配；"
            "台班与使用时长仅为现场记录，不作为工程量、完成率或费用依据"
        )
        if evidence.unlinked_profile_count:
            traceability += "；存在未关联设备档案的投入记录"
        if evidence.unavailable_profile_count:
            traceability += "；存在设备档案暂不可查询的投入记录"
        return evidence, traceability

    def _labor_evidence(self, project_id: str, task: ScheduleTask) -> tuple[LaborEvidence, str]:
        """按 WBS 任务读取劳务实际投入证据；在计划锁之外调用。

        关联仅使用施工日志人员投入记录的显式 wbs_task_id 与当前任务精确匹配，
        不按班组名称、工种、人数或地点推断归属；查询异常直接向上抛出。
        """
        empty = LaborEvidence(
            log_count=0,
            record_count=0,
            company_count=0,
            team_count=0,
            trade_count=0,
            total_attendance_count=0,
            total_working_count=0,
            total_absence_count=0,
            linked_company_count=0,
            unlinked_company_count=0,
            unavailable_company_count=0,
            linked_team_count=0,
            unlinked_team_count=0,
            unavailable_team_count=0,
            records=[],
        )
        if self._labor_lookup is None:
            return empty, "劳务投入证据查询能力未接入，无法追溯劳务实际投入"
        if not task.wbs_task_id:
            return empty, "计划任务未关联 WBS 任务，无法追溯劳务实际投入证据"
        evidence = self._labor_lookup(project_id, task.wbs_task_id)
        if not evidence.record_count:
            return evidence, (
                f"未找到关联 WBS 任务 {task.wbs_task_code} 的劳务投入记录；"
                "施工日志人数不作为正式考勤或工资结算依据"
            )
        traceability = (
            "劳务实际投入按施工日志人员投入记录的显式 WBS 任务关联匹配；"
            "出勤、在岗与缺勤人数仅为现场记录，不等同于正式考勤、工资结算人数或人工费"
        )
        if evidence.unlinked_company_count or evidence.unlinked_team_count:
            traceability += "；存在未关联劳务组织档案的投入记录"
        if evidence.unavailable_company_count or evidence.unavailable_team_count:
            traceability += "；存在劳务组织档案暂不可查询的投入记录"
        return evidence, traceability

    def _safety_evidence(self, project_id: str, task: ScheduleTask) -> tuple[SafetyEvidence, str]:
        """按 WBS 任务读取安全检查与隐患整改证据；在计划锁之外调用。

        关联仅使用安全检查、安全隐患记录的显式 wbs_task_id 与当前任务精确匹配，
        不按检查名称、隐患描述、责任班组或区域推断归属；查询异常直接向上抛出，
        不伪装为空记录，也不视为安全检查通过。
        """
        empty = SafetyEvidence(
            inspection_count=0,
            unqualified_inspection_count=0,
            issue_count=0,
            closed_issue_count=0,
            open_issue_count=0,
            rectification_count=0,
            submitted_rectification_count=0,
            passed_rectification_count=0,
            review_count=0,
            passed_review_count=0,
            inspections=[],
            issues=[],
        )
        if self._safety_lookup is None:
            return empty, "安全检查与隐患整改证据查询能力未接入，无法追溯安全检查记录"
        if not task.wbs_task_id:
            return empty, "计划任务未关联 WBS 任务，无法追溯安全检查与隐患整改证据"
        evidence = self._safety_lookup(project_id, task.wbs_task_id)
        if not evidence.inspection_count and not evidence.issue_count:
            return evidence, (
                f"未找到关联 WBS 任务 {task.wbs_task_code} 的安全检查与安全隐患记录；"
                "缺少记录不代表该任务安全合格"
            )
        traceability = (
            "安全检查与安全隐患按显式 WBS 任务关联匹配；检查结论仅作原始记录展示，"
            "检查通过不代表隐患已整改，提交整改不代表复查通过，缺少记录不作为安全合格依据"
        )
        if evidence.open_issue_count:
            traceability += f"；存在 {evidence.open_issue_count} 条未闭环隐患"
        if evidence.unqualified_inspection_count:
            traceability += f"；存在 {evidence.unqualified_inspection_count} 条不合格安全检查记录"
        return evidence, traceability

    def _subcontract_measurements_evidence(
        self, project_id: str, task: ScheduleTask
    ) -> tuple[SubcontractMeasurementEvidence, str]:
        """按 WBS 任务读取分包工程量申报与计量证据；在计划锁之外调用。

        关联仅使用计量记录的显式 wbs_task_id 与当前任务精确匹配，不按合同、清单、
        名称、部位或描述推断归属；查询异常直接向上抛出，不伪装为空记录。
        计量记录只作证据展示，不回写任务实际进度或实际起止日期。
        """
        empty = SubcontractMeasurementEvidence(
            measurement_count=0,
            confirmed_count=0,
            pending_count=0,
            returned_count=0,
            rejected_count=0,
            voided_count=0,
            correction_count=0,
            records=[],
        )
        if self._subcontract_lookup is None:
            return empty, "分包计量记录查询能力未接入，无法追溯分包计量履约证据"
        if not task.wbs_task_id:
            return empty, "计划任务未关联 WBS 任务，无法追溯分包计量记录"
        evidence = self._subcontract_lookup(project_id, task.wbs_task_id)
        if not evidence.measurement_count:
            return evidence, (
                f"未找到关联 WBS 任务 {task.wbs_task_code} 的分包计量记录；"
                "缺少计量记录不代表该任务没有分包履约"
            )
        traceability = (
            "分包计量记录按显式 WBS 任务关联匹配；只有已确认计量的确认工程量与确认金额"
            "视为已确认数据，申报、审核、批准不是已确认计量，更正记录不重复累计，"
            "计量数量不转换为计划任务实际完成量或实际进度"
        )
        if evidence.pending_count:
            traceability += f"；存在 {evidence.pending_count} 条处理中计量记录"
        if evidence.returned_count or evidence.rejected_count or evidence.voided_count:
            traceability += "；存在已退回、已拒绝或已作废计量记录"
        if evidence.correction_count:
            traceability += f"；存在 {evidence.correction_count} 条更正记录，需结合原记录核对"
        return evidence, traceability

    def warnings(self, project_id: str, plan_id: str) -> list[ScheduleWarning]:
        with self._lock:
            self._require_plan(project_id, plan_id)
            today = datetime.now(UTC).date()
            variance = self._variance_unlocked(project_id, plan_id, today)
            result: list[ScheduleWarning] = []
            for row in variance.tasks:
                if row.risk_reason:
                    level = "critical" if row.is_critical and row.is_overdue else "high"
                    result.append(
                        ScheduleWarning(
                            code="TASK_DELAY",
                            level=level,
                            target_type="task",
                            target_id=row.task_id,
                            target_name=row.name,
                            plan_id=plan_id,
                            detail=row.risk_reason,
                            due_date=row.planned_end_date,
                        )
                    )
            for milestone_row in variance.milestones:
                if milestone_row.is_overdue:
                    result.append(
                        ScheduleWarning(
                            code="MILESTONE_OVERDUE",
                            level=(
                                "critical"
                                if milestone_row.importance == "critical"
                                else "high"
                            ),
                            target_type="milestone",
                            target_id=milestone_row.milestone_id,
                            target_name=milestone_row.name,
                            plan_id=plan_id,
                            detail=f"里程碑逾期 {milestone_row.variance_days} 天",
                            due_date=milestone_row.planned_date,
                        )
                    )
            result.sort(key=lambda item: (item.due_date or date.max, item.target_id))
            return result

    def statistics(self, project_id: str) -> ScheduleStatistics:
        with self._lock:
            plans = list(self._plans_for(project_id).values())
            variances = [
                self._variance_unlocked(project_id, plan.id, datetime.now(UTC).date())
                for plan in plans
            ]
            tasks = [
                task
                for plan in plans
                for task in self._tasks_for(project_id, plan.id).values()
            ]
            milestones = [
                milestone
                for plan in plans
                for milestone in self._milestones_for(project_id, plan.id).values()
            ]
            overdue = {task_id for variance in variances for task_id in variance.overdue_task_ids}
            critical_delay = {
                task_id for variance in variances for task_id in variance.critical_delay_task_ids
            }
            warning_count = sum(len(self.warnings(project_id, plan.id)) for plan in plans)
            completed = sum(1 for task in tasks if task.actual_percent >= 100)
            in_progress = sum(1 for task in tasks if 0 < task.actual_percent < 100)
            critical = sum(1 for task in tasks if task.is_critical)
            milestone_completed = sum(1 for item in milestones if item.is_completed)
            rate = round(milestone_completed / len(milestones) * 100, 2) if milestones else 0.0
            variance_value = (
                round(sum(item.progress_variance for item in variances) / len(variances), 2)
                if variances
                else 0.0
            )
            if critical_delay or warning_count >= 5:
                level = "critical"
            elif overdue or warning_count > 0:
                level = "high"
            elif variance_value < -10:
                level = "medium"
            else:
                level = "low"
            return ScheduleStatistics(
                project_id=project_id,
                plan_count=len(plans),
                published_plan_count=sum(1 for plan in plans if plan.status == "published"),
                task_count=len(tasks),
                completed_task_count=completed,
                in_progress_task_count=in_progress,
                overdue_task_count=len(overdue),
                critical_task_count=critical,
                critical_overdue_task_count=len(critical_delay),
                milestone_total=len(milestones),
                milestone_completed=milestone_completed,
                milestone_completion_rate=rate,
                overall_variance=variance_value,
                forecast_finish_date=max(
                    (item.forecast_finish_date for item in variances), default=None
                ),
                risk_level=level,
                generated_at=datetime.now(UTC),
            )


    def overview(self, project_id: str) -> dict[str, Any]:
        with self._lock:
            plans = sorted(
                (plan.model_copy(deep=True) for plan in self._plans_for(project_id).values()),
                key=lambda plan: (plan.code, plan.version),
            )
            return {
                "project_id": project_id,
                "statistics": self.statistics(project_id),
                "plans": plans,
                "notice": "InMemory 演示存储：计划数据仅保存在进程内存中，服务重启后丢失。",
            }

    # ---------- 计划变更 ----------
    def list_changes(self, project_id: str, plan_id: str) -> list[ChangeRecord]:
        with self._lock:
            self._require_plan(project_id, plan_id)
            return [
                item.model_copy(deep=True)
                for item in self._changes_for(project_id, plan_id).values()
            ]

    def add_change(self, project_id: str, plan_id: str, data: ChangeInput) -> ChangeRecord:
        key, cached = self._check_idem(project_id, f"change:{plan_id}", data.idempotency_key)
        if cached is not None:
            return cached
        with self._atomic(project_id):
            with self._lock:
                self._require_plan(project_id, plan_id)
                task = self._require_task(project_id, plan_id, data.task_id)
                start_date = data.new_start_date or task.start_date
                end_date = data.new_end_date or task.end_date
                if end_date < start_date:
                    raise BusinessRuleError("变更后完成日期不得早于开始日期")
                computed = 0 if task.is_milestone else (end_date - start_date).days + 1
                if data.new_duration_days is not None and data.new_duration_days != computed:
                    raise BusinessRuleError("变更后工期与起止日期不一致")
                now = datetime.now(UTC)
                change = ChangeRecord(
                    id=uuid4().hex,
                    project_id=project_id,
                    plan_id=plan_id,
                    code=f"CHG-{self._counter(project_id, f'change:{plan_id}'):04d}",
                    task_id=data.task_id,
                    before_start_date=task.start_date,
                    before_end_date=task.end_date,
                    before_duration_days=task.duration_days,
                    after_start_date=start_date,
                    after_end_date=end_date,
                    after_duration_days=computed,
                    reason=data.reason,
                    impact_analysis=data.impact_analysis,
                    applied_at=now,
                    cpm_before_digest=self.cpm_result(project_id, plan_id).input_digest,
                )
                self._changes_for(project_id, plan_id)[change.id] = change
                self._event(
                    project_id,
                    "schedule_change",
                    change.id,
                    "create",
                    actor=data.operator,
                    reason=data.reason,
                )
                self._remember(project_id, key, change)
                return change

    def review_change(
        self,
        project_id: str,
        plan_id: str,
        change_id: str,
        data: ChangeReviewInput,
    ) -> ChangeRecord:
        key, cached = self._check_idem(
            project_id, f"review_change:{change_id}", data.idempotency_key
        )
        if cached is not None:
            return cached
        with self._atomic(project_id):
            with self._lock:
                self._require_plan(project_id, plan_id)
                changes = self._changes_for(project_id, plan_id)
                change = self._require_change(project_id, plan_id, change_id)
                if change.status != "pending":
                    raise BusinessRuleError("只有待审核的变更可以审核")
                updated = change.model_copy(
                    update={
                        "status": data.result,
                        "reviewer": data.operator,
                        "opinion": data.opinion,
                        "reviewed_at": datetime.now(UTC),
                    }
                )
                changes[change_id] = updated
                self._event(
                    project_id,
                    "schedule_change",
                    change_id,
                    "review",
                    from_status="pending",
                    to_status=data.result,
                    actor=data.operator,
                    reason=data.opinion,
                )
                self._remember(project_id, key, updated)
                return updated

    def execute_change(
        self, project_id: str, plan_id: str, change_id: str, data: OperationInput
    ) -> dict[str, Any]:
        key, cached = self._check_idem(
            project_id, f"execute_change:{change_id}", data.idempotency_key
        )
        if cached is not None:
            return cached
        with self._atomic(project_id):
            with self._lock:
                plan = self._require_plan(project_id, plan_id)
                changes = self._changes_for(project_id, plan_id)
                change = self._require_change(project_id, plan_id, change_id)
                if change.status != "approved":
                    raise BusinessRuleError("只有审核通过的变更可以执行")
                before_cpm = self.cpm_result(project_id, plan_id)
                suffix = f"-CHG-{change.code[-4:]}"
                new_code = f"{plan.code}{suffix}"[:64]
                new_plan = self.copy_plan(
                    project_id,
                    plan_id,
                    PlanCopyInput(
                        code=new_code,
                        name=f"{plan.name}（变更 {change.code}）"[:200],
                        reason=change.reason,
                        operator=data.operator,
                    ),
                )
                old_task = self._require_task(project_id, plan_id, change.task_id)
                candidates = [
                    task
                    for task in self._tasks_for(project_id, new_plan.id).values()
                    if task.wbs_task_id == old_task.wbs_task_id
                ]
                if len(candidates) != 1:
                    raise BusinessRuleError("变更任务在新版本中无法唯一定位")
                target = candidates[0]
                after_start = change.after_start_date or target.start_date
                after_end = change.after_end_date or target.end_date
                duration = 0 if target.is_milestone else (after_end - after_start).days + 1
                self._tasks_for(project_id, new_plan.id)[target.id] = target.model_copy(
                    update={
                        "start_date": after_start,
                        "end_date": after_end,
                        "duration_days": duration,
                        "updated_at": datetime.now(UTC),
                    }
                )
                after_cpm = self._recalculate(project_id, new_plan.id)
                updated_change = change.model_copy(
                    update={
                        "status": "executed",
                        "executed_at": datetime.now(UTC),
                        "new_plan_id": new_plan.id,
                        "cpm_after_digest": after_cpm.input_digest,
                        "result": "applied",
                    }
                )
                changes[change_id] = updated_change
                self._event(
                    project_id,
                    "schedule_change",
                    change_id,
                    "execute",
                    from_status="approved",
                    to_status="executed",
                    actor=data.operator,
                    reason=change.reason,
                )
                payload = {
                    "change": updated_change,
                    "source_plan": self.get_plan(project_id, plan_id),
                    "new_plan": self.get_plan(project_id, new_plan.id),
                    "cpm_before": {
                        "version": before_cpm.version,
                        "digest": before_cpm.input_digest,
                        "total_duration_days": before_cpm.total_duration_days,
                        "critical_paths": before_cpm.critical_paths,
                    },
                    "cpm_after": {
                        "version": after_cpm.version,
                        "digest": after_cpm.input_digest,
                        "total_duration_days": after_cpm.total_duration_days,
                        "critical_paths": after_cpm.critical_paths,
                    },
                    "total_duration_change_days": (
                        after_cpm.total_duration_days - before_cpm.total_duration_days
                    ),
                }
                self._remember(project_id, key, payload)
                return payload

    def events(self, project_id: str, entity_id: str | None = None) -> list[ScheduleEvent]:
        with self._lock:
            items = self._events.get(project_id, [])
            return [
                item.model_copy(deep=True)
                for item in items
                if entity_id is None
                or item.entity_id == entity_id
                or item.entity_id.startswith(f"{entity_id}:")
            ]


APPLICABLE_PLAN_STATUS = frozenset({"published", "in_progress", "active"})

EXECUTION_DEVIATION_RULE = (
    "以分析基准日期为判定时点，仅使用任务计划日期、实际日期与完成率；"
    "开始滞后=未开始且基准日期晚于计划开始日期；"
    "逾期未完成=未完成且基准日期晚于计划完成日期；"
    "进度落后=实际完成率低于同一时点的计划完成率（计划线性完成率按计划工期折算，"
    "不超过 100%，基准日期未到计划开始日期时不判定）；"
    "逾期完成=已完成且实际完成日期晚于计划完成日期；"
    "关键线路滞后=关键线路任务存在上述任一滞后事实；"
    "滞后天数按“基准日期或实际日期 - 计划日期”的自然日计算，负数不显示为正数；"
    "缺少计划日期或完成率时标记数据不足，不按 0 参与判定；"
    "同一任务可同时存在多个偏差事实，汇总任务数按任务去重。"
)

EXECUTION_EVIDENCE_RULE = (
    "现场执行证据按计划任务的 WBS 任务关联匹配施工日志，仅展示施工日志真实字段；"
    "日志数量不作为完成率、实际工程量或开工/完工依据；"
    "同一项目内按 wbs_task_id 精确匹配，不混入其他 WBS 任务或其他项目的日志。"
)

STATUS_DONE = frozenset({"completed", "done", "finished"})
STATUS_RUNNING = frozenset({"in_progress", "active", "started", "running"})


def _execution_deviation_row(
    task: ScheduleTask,
    as_of: date,
    is_critical: bool,
    planned_percent: float,
    applicable: bool,
) -> ExecutionDeviationTask:
    actual_percent = task.actual_percent
    is_done = task.status in STATUS_DONE
    # 有实际开始日期即视为已开始；状态为受阻时开始情况无法确认，不能当作未开始。
    has_actual_start = task.actual_start is not None
    is_start_unknown = task.status == "blocked" and not has_actual_start and not is_done
    reasons: list[str] = []
    basis: list[str] = []
    lag_days: dict[str, int] = {}
    deviation_types: list[str] = []

    if applicable:
        if task.status == "not_started" and not has_actual_start and as_of > task.start_date:
            deviation_types.append("start_delay")
            lag_days["start_delay"] = (as_of - task.start_date).days
            basis.append(f"未开始，基准日期 {as_of} 晚于计划开始日期 {task.start_date}")
        elif is_start_unknown:
            reasons.append("任务状态为受阻且缺少实际开始日期，无法确认是否已开始")
        if not is_done and as_of > task.end_date:
            deviation_types.append("overdue_unfinished")
            lag_days["overdue_unfinished"] = (as_of - task.end_date).days
            basis.append(f"未完成，基准日期 {as_of} 晚于计划完成日期 {task.end_date}")
        if planned_percent > 0 and actual_percent < planned_percent:
            deviation_types.append("progress_behind")
            lag_days["progress_behind"] = 0
            basis.append(
                f"实际完成率 {actual_percent}% 低于基准日期计划完成率 {planned_percent}%"
            )
        if is_done and task.actual_end is not None and task.actual_end > task.end_date:
            deviation_types.append("late_completion")
            lag_days["late_completion"] = (task.actual_end - task.end_date).days
            basis.append(f"实际完成日期 {task.actual_end} 晚于计划完成日期 {task.end_date}")
        if is_done and task.actual_end is None:
            reasons.append("缺少实际完成日期，无法判定逾期完成")
        if not is_done and task.actual_start is None and task.status != "not_started":
            reasons.append("缺少实际开始日期，无法确认开始偏差")
        if is_critical and deviation_types:
            deviation_types.append("critical_delay")
            lag_days["critical_delay"] = max(lag_days.values())
            basis.append("关键线路任务存在滞后事实")

    progress_variance = round(actual_percent - planned_percent, 2)
    return ExecutionDeviationTask(
        plan_id=task.plan_id,
        task_id=task.id,
        wbs_task_id=task.wbs_task_id,
        wbs_task_code=task.wbs_task_code,
        wbs_task_name=task.wbs_task_name,
        code=task.code,
        name=task.name,
        planned_start_date=task.start_date,
        planned_end_date=task.end_date,
        actual_start_date=task.actual_start,
        actual_end_date=task.actual_end,
        planned_percent=planned_percent,
        actual_percent=actual_percent,
        progress_variance=progress_variance,
        status=task.status,
        is_critical=is_critical,
        is_lagged=bool(deviation_types),
        is_critical_delay="critical_delay" in deviation_types,
        deviation_types=deviation_types,
        max_lag_days=max(lag_days.values()) if lag_days else None,
        lag_days_by_type=lag_days,
        is_data_insufficient=bool(reasons),
        data_insufficient_reasons=reasons,
        basis=basis,
    )


def _execution_deviation_summary(
    rows: list[ExecutionDeviationTask], as_of: date
) -> ExecutionDeviationSummary:
    def has(row: ExecutionDeviationTask, deviation_type: str) -> bool:
        return deviation_type in row.deviation_types

    planned = [row.planned_percent for row in rows if row.planned_percent is not None]
    actual = [row.actual_percent for row in rows if row.actual_percent is not None]
    planned_avg = round(sum(planned) / len(planned), 2) if planned else 0.0
    actual_avg = round(sum(actual) / len(actual), 2) if actual else 0.0
    return ExecutionDeviationSummary(
        task_count=len(rows),
        not_started_task_count=sum(1 for row in rows if row.status == "not_started"),
        normal_task_count=sum(
            1 for row in rows if not row.is_lagged and not row.is_data_insufficient
        ),
        lagged_task_count=sum(1 for row in rows if row.is_lagged),
        overdue_unfinished_task_count=sum(1 for row in rows if has(row, "overdue_unfinished")),
        late_completion_task_count=sum(1 for row in rows if has(row, "late_completion")),
        critical_delay_task_count=sum(1 for row in rows if row.is_critical_delay),
        data_insufficient_task_count=sum(1 for row in rows if row.is_data_insufficient),
        start_delay_task_count=sum(1 for row in rows if has(row, "start_delay")),
        progress_behind_task_count=sum(1 for row in rows if has(row, "progress_behind")),
        planned_percent=planned_avg,
        actual_percent=actual_avg,
        progress_variance=round(actual_avg - planned_avg, 2),
        as_of=as_of,
        detail_rule=EXECUTION_DEVIATION_RULE,
    )







