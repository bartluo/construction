"""专业分包费成本支出的显式 WBS 归集（P1-INTEGRATION-044）。

在 P1-INTEGRATION-043「已确认专业分包费计入项目综合实际成本」的基础上，增加**由用户显式
发起**的 WBS 归集能力，让专业分包费能够进入具体 WBS 任务成本节点。

业务口径（与代码一致，可直接对照）：

* 归集对象：只接受本项目科目类型为专业分包费（``subject_type == "subcontract"``）的成本支出；
  其他科目一律拒绝，不按名称、金额或描述猜测科目。
* 归属来源：WBS 任务必须由用户显式提交（支出 ID + WBS 任务 ID + 项目上下文），任务必须
  存在于当前项目；不存在的任务 404，其他项目的任务 422（跨项目归集拒绝）。
* 不推断：不按合同名称、分包单位、付款说明、成本科目或金额推断 WBS 任务，不自动分摊。
* 幂等：请求映射 ``request_id → (参数指纹, 归集记录 ID)`` 与归集历史分开保存。同一 ``request_id``
  重放返回其当初接受的记录；同 ``request_id`` 参数不同则拒绝；不同 ``request_id`` 对同一支出
  同一任务重复提交时绑定到同一有效记录并视为幂等重放，不新增历史；更换归属后旧 ``request_id``
  重放只返回原历史记录，不会把旧归属重新激活。
* 更换归属：必须通过显式更正（提交新的 WBS 任务）完成，原记录标记为已被取代并保留完整
  历史，可追溯；同一支出最多只有一条有效归集记录。
* 生命周期：归集记录只表达归属，不改变成本支出状态；draft 支出可归集但不计入实际成本，
  confirmed 支出才计入，cancelled 支出不得出现在有效 WBS 成本中；金额始终取支出最终有效
  金额（更正后即更正后金额），归集记录不保存金额，因此不会重复累计。
* 来源变更：分包付款来源变化（041 ``source_changed``）只影响来源状态，不自动改写 WBS 归属。

边界：数据仅保存在进程内存，服务重启即丢失；不连接数据库、不含 ORM 或迁移；不确认成本、
不生成付款、发票或结算，不修改 WBS 任务进度与施工日志。
"""

from __future__ import annotations

from datetime import UTC, datetime
from threading import RLock
from typing import Any, Literal, Protocol
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from app.core.exceptions import BusinessRuleError, NotFoundError
from app.modules.cost import CostRepository, Expense
from app.modules.projects import ProjectRepository
from app.modules.wbs import TaskRepository, WbsTask

SUBCONTRACT_SUBJECT_TYPE = "subcontract"

STATUS_LABELS: dict[str, str] = {
    "unallocated": "待归集 WBS",
    "allocated_draft": "已归集（草稿支出，不计入实际成本）",
    "allocated": "已归集",
    "allocated_cancelled": "已归集但支出已取消（不计入实际成本）",
}
AllocationStatus = Literal["unallocated", "allocated_draft", "allocated", "allocated_cancelled"]

REASON_EXPENSE_NOT_FOUND = "成本支出不存在"
REASON_NOT_SUBCONTRACT_SUBJECT = (
    "只有科目类型为专业分包费（subject_type=subcontract）的成本支出可以归集 WBS"
)
REASON_TASK_NOT_FOUND = "WBS 任务不存在或不属于当前项目"
REASON_TASK_CROSS_PROJECT = "WBS 任务不属于该成本支出所在项目，不允许跨项目归集"

ALLOCATION_RULE = (
    "WBS 归属只由用户显式提交的支出 ID 与 WBS 任务 ID 决定，系统不按合同名称、分包单位、"
    "付款说明、成本科目或金额推断归属，也不自动分摊；归集记录只表达归属，不改变成本支出"
    "状态与金额，金额始终取支出最终有效金额（更正后即更正后金额），不会重复累计。"
)
LIFECYCLE_RULE = (
    "draft 支出可保存归集信息但不计入实际成本；confirmed 支出才计入对应 WBS 任务成本；"
    "cancelled 支出不进入有效 WBS 成本；更换归属必须通过显式更正完成，原归集记录保留为历史。"
)
BOUNDARY = (
    "归集不确认成本、不生成付款、发票或结算，不修改 WBS 任务进度与施工日志，"
    "不修改成本支出金额与状态。数据仅保存在服务进程内存，重启后丢失；不连接数据库。"
)


# ---------------------------------------------------------------------------
# 入参、记录与结果
# ---------------------------------------------------------------------------


class SubcontractWbsAllocationInput(BaseModel):
    """一次显式 WBS 归集 / 更正请求；支出与 WBS 任务全部由用户指定。"""

    model_config = ConfigDict(extra="forbid")

    expense_id: str = Field(min_length=1, max_length=64)
    wbs_task_id: str = Field(min_length=1, max_length=64)
    request_id: str = Field(min_length=1, max_length=64)
    note: str = Field(default="", max_length=500)


class SubcontractWbsAllocationRecord(BaseModel):
    """一条不可变归集记录（归集或更正）；被更正的记录 ``superseded`` 后仅作历史追溯。"""

    model_config = ConfigDict(extra="forbid")

    id: str
    project_id: str
    request_id: str
    expense_id: str
    expense_code: str
    expense_name: str
    expense_status: str
    subject_id: str
    subject_code: str
    subject_name: str
    wbs_task_id: str
    wbs_task_code: str
    wbs_task_name: str
    previous_wbs_task_id: str | None = None
    previous_wbs_task_code: str = ""
    previous_wbs_task_name: str = ""
    previous_record_id: str | None = None
    operation: Literal["allocate", "reallocate"]
    superseded: bool = False
    superseded_by_record_id: str | None = None
    note: str = ""
    created_at: datetime


class SubcontractWbsAllocationResult(BaseModel):
    record: SubcontractWbsAllocationRecord
    idempotent_replay: bool = False


class SubcontractAllocationRow(BaseModel):
    """一笔专业分包费成本支出当前的归集状态。"""

    expense_id: str
    expense_code: str
    expense_name: str
    expense_status: str
    subject_id: str
    subject_code: str
    subject_name: str
    amount: str
    spent_on: str
    payee: str = ""
    status: AllocationStatus
    status_label: str
    wbs_allocated: bool
    wbs_task_id: str | None = None
    wbs_task_code: str = ""
    wbs_task_name: str = ""
    counted: bool
    record_id: str | None = None
    allocation_count: int = 0
    history_count: int = 0


# ---------------------------------------------------------------------------
# 仓储协议
# ---------------------------------------------------------------------------


class SubcontractWbsAllocationRepository(Protocol):
    def allocate(
        self, project_id: str, data: SubcontractWbsAllocationInput
    ) -> SubcontractWbsAllocationResult: ...
    def list_records(
        self, project_id: str, *, expense_id: str | None = None
    ) -> list[SubcontractWbsAllocationRecord]: ...
    def active_records(self, project_id: str) -> list[SubcontractWbsAllocationRecord]: ...


# ---------------------------------------------------------------------------
# 内存实现
# ---------------------------------------------------------------------------


class InMemorySubcontractWbsAllocationRepository:
    """进程内归集仓储：支出、科目与 WBS 任务读取全部在本仓储锁内完成。

    锁顺序：本仓储 ``RLock`` → 成本仓储锁（读支出 / 科目）→ WBS 仓储锁（读任务）。
    成本与 WBS 仓储只被只读调用且不会回调本仓储，因此不存在锁反转；唯一性判断与
    归集记录追加在同一临界区内完成，并发提交同一支出最多产生一条有效记录。
    """

    def __init__(
        self,
        *,
        projects: ProjectRepository,
        costs: CostRepository,
        wbs: TaskRepository,
    ) -> None:
        self._projects = projects
        self._costs = costs
        self._wbs = wbs
        self._records: dict[str, list[SubcontractWbsAllocationRecord]] = {}
        # 请求幂等映射：project_id → request_id → (参数指纹, 归集记录 ID)
        self._request_fingerprints: dict[str, dict[str, tuple[tuple[str, str, str], str]]] = {}
        self._lock = RLock()

    def _bucket(self, project_id: str) -> list[SubcontractWbsAllocationRecord]:
        return self._records.setdefault(project_id, [])

    @staticmethod
    def _fingerprint(data: SubcontractWbsAllocationInput) -> tuple[str, str, str]:
        return (data.expense_id, data.wbs_task_id, data.note)

    def allocate(
        self, project_id: str, data: SubcontractWbsAllocationInput
    ) -> SubcontractWbsAllocationResult:
        self._projects.get(project_id)
        with self._lock:
            replay = self._replay_if_matching(project_id, data)
            if replay is not None:
                return replay
            expense = self._expense_or_reject(project_id, data.expense_id)
            subject = self._subcontract_subject(project_id, expense)
            task = self._task_or_reject(project_id, data.wbs_task_id)
            active = self._active(project_id, expense.id)
            if active is not None and active.wbs_task_id == task.id:
                # 同一支出同一任务重复提交：视为幂等重放，不新增记录；
                # 新 request_id 也绑定到这条有效记录，保证其后续重放可稳定返回
                self._bind_request(project_id, data, active.id)
                return SubcontractWbsAllocationResult(
                    record=active.model_copy(deep=True), idempotent_replay=True
                )
            now = datetime.now(UTC)
            record = SubcontractWbsAllocationRecord(
                id=uuid4().hex,
                project_id=project_id,
                request_id=data.request_id,
                expense_id=expense.id,
                expense_code=expense.code,
                expense_name=expense.name,
                expense_status=expense.status,
                subject_id=subject.id,
                subject_code=subject.code,
                subject_name=subject.name,
                wbs_task_id=task.id,
                wbs_task_code=task.code,
                wbs_task_name=task.name,
                previous_wbs_task_id=active.wbs_task_id if active is not None else None,
                previous_wbs_task_code=active.wbs_task_code if active is not None else "",
                previous_wbs_task_name=active.wbs_task_name if active is not None else "",
                previous_record_id=active.id if active is not None else None,
                operation="reallocate" if active is not None else "allocate",
                note=data.note,
                created_at=now,
            )
            bucket = self._bucket(project_id)
            if active is not None:
                index = bucket.index(active)
                bucket[index] = active.model_copy(
                    update={"superseded": True, "superseded_by_record_id": record.id}
                )
            bucket.append(record)
            self._bind_request(project_id, data, record.id)
            return SubcontractWbsAllocationResult(record=record.model_copy(deep=True))

    def list_records(
        self, project_id: str, *, expense_id: str | None = None
    ) -> list[SubcontractWbsAllocationRecord]:
        self._projects.get(project_id)
        with self._lock:
            items = [
                item
                for item in self._bucket(project_id)
                if expense_id is None or item.expense_id == expense_id
            ]
            return [item.model_copy(deep=True) for item in reversed(items)]

    def active_records(self, project_id: str) -> list[SubcontractWbsAllocationRecord]:
        """当前有效归集记录（不含已被更正取代的历史记录）。"""
        self._projects.get(project_id)
        with self._lock:
            return [
                item.model_copy(deep=True)
                for item in self._bucket(project_id)
                if not item.superseded
            ]

    # -- 内部 --------------------------------------------------------------

    def _bind_request(
        self, project_id: str, data: SubcontractWbsAllocationInput, record_id: str
    ) -> None:
        """登记请求幂等映射：request_id → (参数指纹, 归集记录 ID)。"""
        self._request_fingerprints.setdefault(project_id, {})[data.request_id] = (
            self._fingerprint(data),
            record_id,
        )

    def _replay_if_matching(
        self, project_id: str, data: SubcontractWbsAllocationInput
    ) -> SubcontractWbsAllocationResult | None:
        """按请求映射重放：返回该 request_id 当初接受的归集记录（可能是已被取代的历史记录）。"""
        known = self._request_fingerprints.setdefault(project_id, {}).get(data.request_id)
        if known is None:
            return None
        fingerprint, record_id = known
        if fingerprint != self._fingerprint(data):
            raise BusinessRuleError("request_id 已存在但请求参数不同，不能作为幂等重试")
        existing = next((item for item in self._bucket(project_id) if item.id == record_id), None)
        if existing is None:
            raise BusinessRuleError("request_id 对应的归集记录不可用")
        return SubcontractWbsAllocationResult(
            record=existing.model_copy(deep=True), idempotent_replay=True
        )

    def _active(self, project_id: str, expense_id: str) -> SubcontractWbsAllocationRecord | None:
        return next(
            (
                item
                for item in self._bucket(project_id)
                if item.expense_id == expense_id and not item.superseded
            ),
            None,
        )

    def _expense_or_reject(self, project_id: str, expense_id: str) -> Expense:
        try:
            return self._costs.get_expense(project_id, expense_id)
        except NotFoundError as exc:
            raise NotFoundError(REASON_EXPENSE_NOT_FOUND) from exc

    def _subcontract_subject(self, project_id: str, expense: Expense) -> Any:
        subject = self._costs.get_subject(project_id, expense.subject_id)
        if subject.subject_type != SUBCONTRACT_SUBJECT_TYPE:
            raise BusinessRuleError(REASON_NOT_SUBCONTRACT_SUBJECT)
        return subject

    def _task_or_reject(self, project_id: str, task_id: str) -> WbsTask:
        """任务必须属于当前项目；跨项目任务明确拒绝，不存在则 404。"""
        for task in self._wbs.list_tasks(project_id):
            if task.id == task_id:
                return task
        # 本项目查不到时，区分「任务属于其他项目」与「任务不存在」
        for project in self._projects.search(None, None):
            if project.id == project_id:
                continue
            for task in self._wbs.list_tasks(project.id):
                if task.id == task_id:
                    raise BusinessRuleError(REASON_TASK_CROSS_PROJECT)
        raise NotFoundError(REASON_TASK_NOT_FOUND)


# ---------------------------------------------------------------------------
# 查询服务
# ---------------------------------------------------------------------------


class SubcontractWbsAllocationService:
    """专业分包费归集状态只读视图：状态完全由成本支出状态与有效归集记录派生。"""

    def __init__(
        self,
        *,
        projects: ProjectRepository,
        costs: CostRepository,
        wbs: TaskRepository,
        allocations: SubcontractWbsAllocationRepository,
    ) -> None:
        self._projects = projects
        self._costs = costs
        self._wbs = wbs
        self._allocations = allocations

    def rows(self, project_id: str) -> list[SubcontractAllocationRow]:
        self._projects.get(project_id)
        subjects = {
            item.id: item
            for item in self._costs.list_subjects(project_id, include_inactive=True)
            if item.subject_type == SUBCONTRACT_SUBJECT_TYPE
        }
        expenses = [
            item for item in self._costs.list_expenses(project_id) if item.subject_id in subjects
        ]
        records = self._allocations.list_records(project_id)
        by_expense: dict[str, list[SubcontractWbsAllocationRecord]] = {}
        for record in records:
            by_expense.setdefault(record.expense_id, []).append(record)
        rows: list[SubcontractAllocationRow] = []
        for expense in sorted(expenses, key=lambda item: (item.spent_on, item.code), reverse=True):
            subject = subjects[expense.subject_id]
            history = by_expense.get(expense.id, [])
            active = next((item for item in history if not item.superseded), None)
            if active is None:
                status: AllocationStatus = "unallocated"
            elif expense.status == "cancelled":
                status = "allocated_cancelled"
            elif expense.status == "confirmed":
                status = "allocated"
            else:
                status = "allocated_draft"
            rows.append(
                SubcontractAllocationRow(
                    expense_id=expense.id,
                    expense_code=expense.code,
                    expense_name=expense.name,
                    expense_status=expense.status,
                    subject_id=subject.id,
                    subject_code=subject.code,
                    subject_name=subject.name,
                    amount=str(expense.amount),
                    spent_on=expense.spent_on.isoformat(),
                    payee=expense.payee,
                    status=status,
                    status_label=STATUS_LABELS[status],
                    wbs_allocated=active is not None,
                    wbs_task_id=active.wbs_task_id if active is not None else None,
                    wbs_task_code=active.wbs_task_code if active is not None else "",
                    wbs_task_name=active.wbs_task_name if active is not None else "",
                    counted=status == "allocated",
                    record_id=active.id if active is not None else None,
                    allocation_count=1 if active is not None else 0,
                    history_count=len(history),
                )
            )
        return rows

    def detail(self, project_id: str, expense_id: str) -> dict[str, Any]:
        row = next((item for item in self.rows(project_id) if item.expense_id == expense_id), None)
        if row is None:
            raise NotFoundError("专业分包费成本支出不存在")
        return {
            "row": row.model_dump(),
            "records": [
                item.model_dump(mode="json")
                for item in self._allocations.list_records(project_id, expense_id=expense_id)
            ],
            "allocation_rule": ALLOCATION_RULE,
            "lifecycle_rule": LIFECYCLE_RULE,
            "boundary": BOUNDARY,
        }
