"""WBS 任务与施工进度：独立 Repository 接口与内存实现。

数据仅在应用进程存活期间保留，重启即丢失；本模块不连接任何数据库，
不包含 ORM 或迁移，也不构成持久化能力。
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime
from threading import RLock
from typing import Any, Literal, Protocol
from uuid import uuid4

from pydantic import BaseModel, Field, ValidationError, model_validator

from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError

TaskStatus = Literal["not_started", "in_progress", "paused", "completed"]
STATUS_LABELS: dict[str, str] = {
    "not_started": "未开始",
    "in_progress": "进行中",
    "paused": "已暂停",
    "completed": "已完成",
}
PERCENT_MIN = 0
PERCENT_MAX = 100


def _percent(value: int | float) -> float:
    return round(float(value), 2)


class _TaskDates(BaseModel):
    planned_start: date | None = None
    planned_end: date | None = None
    actual_start: date | None = None
    actual_end: date | None = None

    @model_validator(mode="after")
    def dates_ordered(self) -> _TaskDates:
        if self.planned_start and self.planned_end and self.planned_end < self.planned_start:
            raise ValueError("计划结束日期不能早于计划开始日期")
        if self.actual_start and self.actual_end and self.actual_end < self.actual_start:
            raise ValueError("实际结束日期不能早于实际开始日期")
        return self


class TaskInput(_TaskDates):
    code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=200)
    parent_id: str | None = None
    planned_start: date | None = None
    planned_end: date | None = None
    actual_start: date | None = None
    actual_end: date | None = None
    planned_percent: float = Field(default=0, ge=PERCENT_MIN, le=PERCENT_MAX)
    actual_percent: float = Field(default=0, ge=PERCENT_MIN, le=PERCENT_MAX)
    status: TaskStatus = "not_started"
    owner: str = Field(default="", max_length=100)
    note: str = Field(default="", max_length=1000)

    @model_validator(mode="after")
    def completion_consistent(self) -> TaskInput:
        if self.status == "completed" and self.actual_percent != PERCENT_MAX:
            raise ValueError("已完成任务的实际完成百分比必须为 100")
        return self


class TaskPatch(_TaskDates):
    code: str | None = Field(default=None, min_length=1, max_length=64)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    parent_id: str | None = None
    planned_start: date | None = None
    planned_end: date | None = None
    actual_start: date | None = None
    actual_end: date | None = None
    planned_percent: float | None = Field(default=None, ge=PERCENT_MIN, le=PERCENT_MAX)
    actual_percent: float | None = Field(default=None, ge=PERCENT_MIN, le=PERCENT_MAX)
    status: TaskStatus | None = None
    owner: str | None = Field(default=None, max_length=100)
    note: str | None = Field(default=None, max_length=1000)


class ProgressInput(_TaskDates):
    """一次进度调整；只提交需要变化的字段。"""

    actual_percent: float | None = Field(default=None, ge=PERCENT_MIN, le=PERCENT_MAX)
    status: TaskStatus | None = None
    actual_start: date | None = None
    actual_end: date | None = None
    note: str = Field(default="", max_length=500)
    # 本次进度填报关联的现场施工日志（只作证据追溯，不参与进度计算）
    site_log_ids: list[str] = Field(default_factory=list)
    # 本次进度填报关联的工程变更 / 现场签证（证据追溯，不代表已批准或已实施）
    change_record_ids: list[str] = Field(default_factory=list)
    visit_record_ids: list[str] = Field(default_factory=list)


class SiteLogEvidenceBrief(BaseModel):
    """施工日志只读证据摘要，用于 WBS 任务详情展示现场记录；不修改施工日志。"""

    id: str
    log_no: str
    log_date: date | None = None
    construction_location: str = ""
    title: str = ""
    overview: str = ""
    status: str = ""


class MaterialUsageBrief(BaseModel):
    """WBS 任务关联的现场物料使用只读摘要（来源施工日志，不修改物料/库存/成本）。"""

    id: str
    material_name: str = ""
    specification: str = ""
    used_quantity: float | None = None
    unit: str = ""
    usage_location: str = ""
    log_no: str = ""
    log_date: date | None = None


class ChangeEvidenceBrief(BaseModel):
    """进度记录关联的工程变更只读摘要（证据追溯，不参与进度计算）。"""

    id: str
    code: str = ""
    title: str = ""
    change_type: str = ""
    status: str = ""


class VisitEvidenceBrief(BaseModel):
    """进度记录关联的现场签证只读摘要（证据追溯，不参与进度计算）。"""

    id: str
    code: str = ""
    event_type: str = ""
    event_description: str = ""
    status: str = ""


class WbsTask(TaskInput):
    id: str
    project_id: str
    parent_id: str | None = None
    level: int = Field(ge=1)
    order_index: int = Field(ge=0)
    site_log_ids: list[str] = Field(default_factory=list)
    site_logs: list[SiteLogEvidenceBrief] = Field(default_factory=list)
    material_usages: list[MaterialUsageBrief] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class ProgressRecord(BaseModel):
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
    # 本次进度变更关联的施工日志证据；不可被后续填报覆盖，仅作历史追溯
    site_log_ids: list[str] = Field(default_factory=list)
    site_logs: list[SiteLogEvidenceBrief] = Field(default_factory=list)
    # 本次进度变更关联的工程变更 / 现场签证证据；不可被后续填报覆盖
    change_record_ids: list[str] = Field(default_factory=list)
    change_records: list[ChangeEvidenceBrief] = Field(default_factory=list)
    visit_record_ids: list[str] = Field(default_factory=list)
    visit_records: list[VisitEvidenceBrief] = Field(default_factory=list)


class ProgressEntry(BaseModel):
    task_id: str
    code: str
    name: str
    parent_id: str | None = None
    level: int
    status: str
    owner: str
    planned_percent: float
    actual_percent: float
    planned_start: date | None = None
    planned_end: date | None = None
    actual_start: date | None = None
    actual_end: date | None = None
    # 汇总后的有效进度：父任务取子任务进度，叶子任务取自身实际进度
    effective_percent: float
    lagging: bool
    variance: float


class TaskProgressSummary(ProgressEntry):
    child_count: int


class ProjectProgress(BaseModel):
    project_id: str
    as_of: date
    total: int
    not_started: int
    in_progress: int
    paused: int
    completed: int
    actual_percent: float
    planned_percent: float
    variance: float
    lagging_count: int
    lagging_tasks: list[ProgressEntry]
    tasks: list[ProgressEntry]
    rule: str = (
        "叶子任务直接取实际完成百分比；父任务进度为其子任务平均值，不重复计入项目总进度；"
        "项目总体进度为全部叶子任务的平均值（未设置权重时采用等权平均）。"
    )


class TaskRepository(Protocol):
    def create(self, project_id: str, data: TaskInput) -> WbsTask: ...
    def get(self, project_id: str, task_id: str) -> WbsTask: ...
    def get_raw(self, project_id: str, task_id: str) -> WbsTask: ...
    def list_tasks(self, project_id: str, parent_id: str | None = None) -> list[WbsTask]: ...
    def list_children(self, project_id: str, parent_id: str) -> list[WbsTask]: ...
    def update(self, project_id: str, task_id: str, patch: TaskPatch) -> WbsTask: ...
    def delete(self, project_id: str, task_id: str) -> int: ...
    def move(self, project_id: str, task_id: str, order_index: int) -> WbsTask: ...
    def record_progress(self, project_id: str, task_id: str, data: ProgressInput) -> WbsTask: ...
    def history(self, project_id: str, task_id: str | None = None) -> list[ProgressRecord]: ...
    def summary(self, project_id: str, today: date | None = None) -> ProjectProgress: ...


def _plan_percent(task: WbsTask, today: date) -> float:
    """按计划起止日期线性折算计划进度；无计划日期时计划进度视为 0。"""
    if task.planned_percent:
        return _percent(task.planned_percent)
    if task.planned_start is None or task.planned_end is None:
        return 0.0
    if today >= task.planned_end:
        return 100.0
    if today <= task.planned_start:
        return 0.0
    span = (task.planned_end - task.planned_start).days
    if span <= 0:
        return 100.0
    return _percent((today - task.planned_start).days / span * PERCENT_MAX)


def _validate_payload(payload: dict[str, Any], message: str) -> TaskInput:
    try:
        return TaskInput.model_validate(payload)
    except ValidationError as exc:
        raise BusinessRuleError(
            message,
            details=[
                {"field": ".".join(map(str, error["loc"])), "message": error["msg"]}
                for error in exc.errors()
            ],
        ) from exc


class InMemoryTaskRepository:
    def __init__(
        self,
        site_logs_lookup: Callable[[str], list] | None = None,
        site_log_lookup: Callable[[str, str], Any] | None = None,
        change_lookup: Callable[[str, str], Any] | None = None,
        visit_lookup: Callable[[str, str], Any] | None = None,
        material_usage_lookup: Callable[[str, str], list] | None = None,
    ) -> None:
        self._tasks: dict[str, dict[str, WbsTask]] = {}
        self._history: dict[str, list[ProgressRecord]] = {}
        self._lock = RLock()
        self._site_logs_lookup = site_logs_lookup
        self._site_log_lookup = site_log_lookup
        self._change_lookup = change_lookup
        self._visit_lookup = visit_lookup
        self._material_usage_lookup = material_usage_lookup

    # ---------- 内部工具 ----------
    def _bucket(self, project_id: str) -> dict[str, WbsTask]:
        return self._tasks.setdefault(project_id, {})

    def _require(self, project_id: str, task_id: str) -> WbsTask:
        task = self._bucket(project_id).get(task_id)
        if task is None:
            raise NotFoundError("WBS 任务不存在")
        return task

    def _check_code(
        self, project_id: str, code: str, exclude: str | None = None,
    ) -> None:
        if any(t.code == code and t.id != exclude for t in self._bucket(project_id).values()):
            raise ConflictError("同一项目内任务编号已存在")

    def _descendants(self, project_id: str, task_id: str) -> list[WbsTask]:
        bucket = self._bucket(project_id)
        found: list[WbsTask] = []
        stack = [task_id]
        while stack:
            current = stack.pop()
            for task in bucket.values():
                if task.parent_id == current:
                    found.append(task)
                    stack.append(task.id)
        return found

    def _siblings(self, project_id: str, parent_id: str | None, exclude: str) -> list[WbsTask]:
        return sorted(
            (
                t for t in self._bucket(project_id).values()
                if t.parent_id == parent_id and t.id != exclude
            ),
            key=lambda t: t.order_index,
        )

    @staticmethod
    def _level_of(bucket: dict[str, WbsTask], parent_id: str | None) -> int:
        if parent_id is None:
            return 1
        parent = bucket[parent_id]
        return parent.level + 1

    def _relevel(self, project_id: str, task: WbsTask) -> None:
        """父任务变更后按新层级重排整棵子树。"""
        bucket = self._bucket(project_id)
        for child in self._descendants(project_id, task.id):
            level = self._level_of(bucket, child.parent_id)
            bucket[child.id] = child.model_copy(update={"level": level})

    def _renumber(self, project_id: str, parent_id: str | None) -> None:
        for index, task in enumerate(self._siblings(project_id, parent_id, exclude="")):
            if task.order_index != index:
                self._bucket(project_id)[task.id] = task.model_copy(update={"order_index": index})

    def _leaf_actual(self, project_id: str, task: WbsTask) -> float:
        children = [t for t in self._bucket(project_id).values() if t.parent_id == task.id]
        if not children:
            return _percent(task.actual_percent)
        total = sum(self._leaf_actual(project_id, child) for child in children)
        return _percent(total / len(children))

    def _with_site_logs(self, task: WbsTask) -> WbsTask:
        if not self._site_logs_lookup:
            return task.model_copy(deep=True)
        logs = self._site_logs_lookup(task.project_id) or []
        related = [
            log
            for log in logs
            if task.id in (getattr(log, "wbs_task_ids", None) or [])
        ]
        related = sorted(
            related,
            key=lambda log: (
                getattr(log, "log_date", None) or date.min,
                getattr(log, "log_no", ""),
            ),
        )
        briefs = [
            SiteLogEvidenceBrief(
                id=getattr(log, "id", ""),
                log_no=getattr(log, "log_no", ""),
                log_date=getattr(log, "log_date", None),
                construction_location=getattr(log, "construction_location", ""),
                title=getattr(log, "title", ""),
                overview=getattr(log, "overview", ""),
                status=getattr(log, "status", ""),
            )
            for log in related
        ]
        return task.model_copy(
            update={"site_log_ids": [log.id for log in related], "site_logs": briefs},
            deep=True,
        )

    def _with_material_usages(self, task: WbsTask) -> WbsTask:
        if not self._material_usage_lookup:
            return task.model_copy(deep=True)
        briefs = self._material_usage_lookup(task.project_id, task.id) or []
        return task.model_copy(update={"material_usages": briefs}, deep=True)

    def _with_evidence(self, task: WbsTask) -> WbsTask:
        """叠加只读证据：施工日志、变更/签证、现场物料使用记录。"""
        return self._with_material_usages(self._with_site_logs(task))

    def _site_log_briefs(self, project_id: str, log_ids: list[str]) -> list[SiteLogEvidenceBrief]:
        if not self._site_log_lookup:
            return []
        briefs: list[SiteLogEvidenceBrief] = []
        for log_id in log_ids:
            log = self._site_log_lookup(project_id, log_id)
            if log is None:
                continue
            briefs.append(
                SiteLogEvidenceBrief(
                    id=getattr(log, "id", log_id),
                    log_no=getattr(log, "log_no", ""),
                    log_date=getattr(log, "log_date", None),
                    construction_location=getattr(log, "construction_location", ""),
                    title=getattr(log, "title", ""),
                    overview=getattr(log, "overview", ""),
                    status=getattr(log, "status", ""),
                )
            )
        return briefs

    def _check_site_logs(self, project_id: str, log_ids: list[str]) -> None:
        """进度填报前校验关联日志：全部存在、同项目、无重复；任一失败即整体拒绝。"""
        if not log_ids:
            return
        if len(set(log_ids)) != len(log_ids):
            raise BusinessRuleError("关联的施工日志存在重复项")
        if not self._site_log_lookup:
            raise BusinessRuleError("施工日志关联能力不可用")
        for log_id in log_ids:
            log = self._site_log_lookup(project_id, log_id)
            if log is None:
                raise NotFoundError("施工日志不存在")
            if getattr(log, "project_id", project_id) != project_id:
                raise BusinessRuleError("不能关联其他项目的施工日志")

    def _change_briefs(self, project_id: str, change_ids: list[str]) -> list[ChangeEvidenceBrief]:
        if not self._change_lookup:
            return []
        briefs: list[ChangeEvidenceBrief] = []
        for cid in change_ids:
            record = self._change_lookup(project_id, cid)
            if record is None:
                continue
            briefs.append(
                ChangeEvidenceBrief(
                    id=getattr(record, "id", cid),
                    code=getattr(record, "code", ""),
                    title=getattr(record, "title", ""),
                    change_type=getattr(record, "change_type", ""),
                    status=getattr(record, "status", ""),
                )
            )
        return briefs

    def _visit_briefs(self, project_id: str, visit_ids: list[str]) -> list[VisitEvidenceBrief]:
        if not self._visit_lookup:
            return []
        briefs: list[VisitEvidenceBrief] = []
        for vid in visit_ids:
            record = self._visit_lookup(project_id, vid)
            if record is None:
                continue
            briefs.append(
                VisitEvidenceBrief(
                    id=getattr(record, "id", vid),
                    code=getattr(record, "code", ""),
                    event_type=getattr(record, "event_type", ""),
                    event_description=getattr(record, "event_description", ""),
                    status=getattr(record, "status", ""),
                )
            )
        return briefs

    def _check_change_evidence(
        self, project_id: str, change_ids: list[str], visit_ids: list[str],
    ) -> None:
        """进度填报前校验工程变更/现场签证：全部存在、同项目、无重复；任一失败整体拒绝。"""
        if change_ids:
            if len(set(change_ids)) != len(change_ids):
                raise BusinessRuleError("关联的工程变更记录存在重复项")
            if not self._change_lookup:
                raise BusinessRuleError("工程变更关联能力不可用")
            for cid in change_ids:
                record = self._change_lookup(project_id, cid)
                if record is None:
                    raise NotFoundError("工程变更记录不存在")
                if getattr(record, "project_id", project_id) != project_id:
                    raise BusinessRuleError("不能关联其他项目的工程变更记录")
        if visit_ids:
            if len(set(visit_ids)) != len(visit_ids):
                raise BusinessRuleError("关联的现场签证记录存在重复项")
            if not self._visit_lookup:
                raise BusinessRuleError("现场签证关联能力不可用")
            for vid in visit_ids:
                record = self._visit_lookup(project_id, vid)
                if record is None:
                    raise NotFoundError("现场签证记录不存在")
                if getattr(record, "project_id", project_id) != project_id:
                    raise BusinessRuleError("不能关联其他项目的现场签证记录")

    # ---------- 查询 ----------
    def create(self, project_id: str, data: TaskInput) -> WbsTask:
        with self._lock:
            bucket = self._bucket(project_id)
            self._check_code(project_id, data.code)
            if data.parent_id is not None and data.parent_id not in bucket:
                raise NotFoundError("父任务不存在")
            now = datetime.now(UTC)
            task = WbsTask(
                **data.model_dump(),
                id=uuid4().hex,
                project_id=project_id,
                level=self._level_of(bucket, data.parent_id),
                order_index=len(self._siblings(project_id, data.parent_id, exclude="")),
                created_at=now,
                updated_at=now,
            )
            bucket[task.id] = task
            return task.model_copy(deep=True)

    def get_raw(self, project_id: str, task_id: str) -> WbsTask:
        with self._lock:
            return self._require(project_id, task_id).model_copy(deep=True)

    def get(self, project_id: str, task_id: str) -> WbsTask:
        with self._lock:
            return self._with_evidence(self._require(project_id, task_id))

    def list_tasks(self, project_id: str, parent_id: str | None = None) -> list[WbsTask]:
        with self._lock:
            tasks = list(self._bucket(project_id).values())
            if parent_id is not None:
                tasks = [t for t in tasks if t.parent_id == parent_id]
            ordered = sorted(tasks, key=lambda t: (t.level, t.order_index, t.created_at))
            return [self._with_evidence(t) for t in ordered]

    def list_children(self, project_id: str, parent_id: str) -> list[WbsTask]:
        with self._lock:
            self._require(project_id, parent_id)
            return [
                self._with_evidence(t)
                for t in self._siblings(project_id, parent_id, exclude="")
            ]

    # ---------- 变更 ----------
    @staticmethod
    def _progress_changed(before: WbsTask, after: WbsTask) -> bool:
        return (
            before.actual_percent != after.actual_percent
            or before.status != after.status
            or before.actual_start != after.actual_start
            or before.actual_end != after.actual_end
        )

    def _append_history(
        self, before: WbsTask, after: WbsTask, note: str = "",
        site_log_ids: list[str] | None = None,
        change_record_ids: list[str] | None = None,
        visit_record_ids: list[str] | None = None,
    ) -> None:
        """PATCH 与 POST progress 共用的唯一历史写入点；仅在实际进度数据变化时记录。"""
        if not self._progress_changed(before, after):
            return
        log_ids = site_log_ids or []
        change_ids = change_record_ids or []
        visit_ids = visit_record_ids or []
        self._history.setdefault(after.project_id, []).append(
            ProgressRecord(
                id=uuid4().hex,
                project_id=after.project_id,
                task_id=after.id,
                task_code=after.code,
                changed_at=after.updated_at,
                before_percent=_percent(before.actual_percent),
                after_percent=_percent(after.actual_percent),
                before_status=before.status,
                after_status=after.status,
                before_actual_start=before.actual_start,
                after_actual_start=after.actual_start,
                before_actual_end=before.actual_end,
                after_actual_end=after.actual_end,
                note=note,
                site_log_ids=log_ids,
                site_logs=self._site_log_briefs(after.project_id, log_ids),
                change_record_ids=change_ids,
                change_records=self._change_briefs(after.project_id, change_ids),
                visit_record_ids=visit_ids,
                visit_records=self._visit_briefs(after.project_id, visit_ids),
            ),
        )

    def update(self, project_id: str, task_id: str, patch: TaskPatch) -> WbsTask:
        with self._lock:
            bucket = self._bucket(project_id)
            old = self._require(project_id, task_id)
            values = patch.model_dump(exclude_unset=True)
            if values.get("code") is not None:
                self._check_code(project_id, values["code"], task_id)
            new_parent = values.get("parent_id", old.parent_id)
            if new_parent is not None:
                if new_parent == task_id:
                    raise BusinessRuleError("任务不能以自身作为父任务")
                if new_parent not in bucket:
                    raise NotFoundError("父任务不存在")
                if any(t.id == new_parent for t in self._descendants(project_id, task_id)):
                    raise BusinessRuleError("不允许形成循环父子关系")
            merged = old.model_dump()
            merged.update(values)
            validated = _validate_payload(merged, "任务数据不合法")
            parent_changed = new_parent != old.parent_id
            updated = WbsTask(
                **validated.model_dump(),
                id=old.id,
                project_id=project_id,
                level=self._level_of(bucket, validated.parent_id),
                order_index=(
                    len(self._siblings(project_id, validated.parent_id, exclude=task_id))
                    if parent_changed else old.order_index
                ),
                created_at=old.created_at,
                updated_at=datetime.now(UTC),
            )
            bucket[task_id] = updated
            self._append_history(old, updated, patch.note or "")
            if parent_changed:
                self._renumber(project_id, old.parent_id)
                self._relevel(project_id, updated)
            return updated.model_copy(deep=True)

    def delete(self, project_id: str, task_id: str) -> int:
        """级联删除任务及其全部子任务，返回删除数量。"""
        with self._lock:
            bucket = self._bucket(project_id)
            old = self._require(project_id, task_id)
            doomed = [old, *self._descendants(project_id, task_id)]
            for task in doomed:
                bucket.pop(task.id, None)
            self._renumber(project_id, old.parent_id)
            return len(doomed)

    def move(self, project_id: str, task_id: str, order_index: int) -> WbsTask:
        with self._lock:
            old = self._require(project_id, task_id)
            siblings = self._siblings(project_id, old.parent_id, exclude=task_id)
            if order_index < 0 or order_index > len(siblings):
                raise BusinessRuleError("排序位置超出同级任务范围")
            siblings.insert(order_index, old)
            for index, task in enumerate(siblings):
                self._bucket(project_id)[task.id] = task.model_copy(
                    update={"order_index": index, "updated_at": datetime.now(UTC)},
                )
            return self._bucket(project_id)[task_id].model_copy(deep=True)

    def record_progress(
        self, project_id: str, task_id: str, data: ProgressInput,
    ) -> WbsTask:
        with self._lock:
            old = self._require(project_id, task_id)
            values: dict[str, Any] = {}
            if data.actual_percent is not None:
                values["actual_percent"] = data.actual_percent
            if data.status is not None:
                values["status"] = data.status
            if data.actual_start is not None:
                values["actual_start"] = data.actual_start
            if data.actual_end is not None:
                values["actual_end"] = data.actual_end
            if not values:
                raise BusinessRuleError("未提交任何进度调整字段")
            # 进度填报关联的施工日志：先完成全部校验，失败则整体拒绝，不产生部分关联
            self._check_site_logs(project_id, data.site_log_ids)
            # 工程变更/现场签证关联：先全部校验，失败整体拒绝，不产生部分进度历史
            self._check_change_evidence(project_id, data.change_record_ids, data.visit_record_ids)
            merged = old.model_dump()
            merged.update(values)
            if merged["status"] == "completed" and merged["actual_percent"] != PERCENT_MAX:
                raise BusinessRuleError("已完成任务的实际完成百分比必须为 100")
            validated = _validate_payload(merged, "进度数据不合法")
            now = datetime.now(UTC)
            updated = WbsTask(
                **validated.model_dump(),
                id=old.id,
                project_id=project_id,
                level=old.level,
                order_index=old.order_index,
                created_at=old.created_at,
                updated_at=now,
            )
            self._bucket(project_id)[task_id] = updated
            self._append_history(
                old, updated, data.note, data.site_log_ids,
                data.change_record_ids, data.visit_record_ids,
            )
            return updated.model_copy(deep=True)

    def history(self, project_id: str, task_id: str | None = None) -> list[ProgressRecord]:
        with self._lock:
            if task_id is not None:
                self._require(project_id, task_id)
            records = [
                r for r in self._history.get(project_id, [])
                if task_id is None or r.task_id == task_id
            ]
            records = sorted(records, key=lambda r: r.changed_at)
            # 保留写入时固化的证据快照；若当时未取到（如单据后置创建），则按当前可读摘要重建
            hydrated = [
                r.model_copy(
                    update={
                        "site_logs": r.site_logs
                        or self._site_log_briefs(r.project_id, r.site_log_ids),
                        "change_records": r.change_records
                        or self._change_briefs(r.project_id, r.change_record_ids),
                        "visit_records": r.visit_records
                        or self._visit_briefs(r.project_id, r.visit_record_ids),
                    },
                    deep=True,
                )
                for r in records
            ]
            return hydrated

    # ---------- 汇总 ----------
    def summary(self, project_id: str, today: date | None = None) -> ProjectProgress:
        with self._lock:
            as_of = today or date.today()
            tasks = [t.model_copy(deep=True) for t in self._bucket(project_id).values()]
            children: dict[str, list[WbsTask]] = {}
            for task in tasks:
                if task.parent_id is not None:
                    children.setdefault(task.parent_id, []).append(task)
            leaves = [t for t in tasks if t.id not in children]
            entries: list[ProgressEntry] = []
            for task in sorted(tasks, key=lambda t: (t.level, t.order_index)):
                effective = self._leaf_actual(project_id, task)
                planned = _plan_percent(task, as_of)
                lagging = task.status != "completed" and effective < planned
                entries.append(
                    ProgressEntry(
                        task_id=task.id,
                        code=task.code,
                        name=task.name,
                        parent_id=task.parent_id,
                        level=task.level,
                        status=task.status,
                        owner=task.owner,
                        planned_percent=planned,
                        actual_percent=_percent(task.actual_percent),
                        planned_start=task.planned_start,
                        planned_end=task.planned_end,
                        actual_start=task.actual_start,
                        actual_end=task.actual_end,
                        effective_percent=effective,
                        lagging=lagging,
                        variance=_percent(effective - planned),
                    ),
                )
            actual = (
                _percent(sum(t.actual_percent for t in leaves) / len(leaves)) if leaves else 0.0
            )
            planned_avg = (
                _percent(sum(_plan_percent(t, as_of) for t in leaves) / len(leaves))
                if leaves else 0.0
            )
            counts = {key: sum(1 for t in tasks if t.status == key) for key in STATUS_LABELS}
            lagging_entries = [e for e in entries if e.lagging]
            return ProjectProgress(
                project_id=project_id,
                as_of=as_of,
                total=len(tasks),
                not_started=counts["not_started"],
                in_progress=counts["in_progress"],
                paused=counts["paused"],
                completed=counts["completed"],
                actual_percent=actual,
                planned_percent=planned_avg,
                variance=_percent(actual - planned_avg),
                lagging_count=len(lagging_entries),
                lagging_tasks=lagging_entries,
                tasks=entries,
            )
