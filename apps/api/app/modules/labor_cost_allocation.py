"""人工费成本支出向 WBS 施工任务的成本分摊（P1-INTEGRATION-021）。

把**已确认**的人工费成本支出（``app.modules.cost.Expense``）按用户显式填写的金额分摊到
一个或多个 WBS 施工任务（``app.modules.wbs.WbsTask``），形成可追溯的任务人工费实际成本。

业务口径（与代码一致）：

* 准入：仅 ``status == "confirmed"`` 且科目 ``subject_type == "labor"`` 的支出可分摊；
  ``draft`` / ``cancelled`` 支出、非人工费科目、不存在或跨项目的支出与任务一律拒绝。
* 任务状态：WBS 任务必须存在且不属于 ``completed``（已完成任务不再承接新成本）；
  ``not_started`` / ``in_progress`` / ``paused`` 允许。以现有 ``wbs.STATUS_LABELS`` 为准。
* 金额：Decimal 计算，两位小数 ROUND_HALF_UP；单笔分摊金额 > 0；同一支出的累计分摊金额
  （含本次）不得超过支出已确认金额（``Expense.amount``，更正后为更正金额）。
* 不推算：不按人数、工时、考勤或工程量计算金额，金额只由用户显式填写。
* 追溯：若该支出由 P1-INTEGRATION-020 的工资转换产生，则保留转换记录 ID、工资记录 ID
  与工资编号快照；上游支出金额或工资来源发生变化时在查询结果中标记 ``source_changed``，
  不重算、不改写已生成的分摊记录。

幂等与并发：

* 幂等身份 = (project_id, expense_id, request_id)；同 request_id 同参数返回原记录，
  参数不同则拒绝。
* 锁顺序固定：分摊仓储自身 RLock → 成本仓储锁 → WBS 仓储锁，且每次外呼都在本仓储锁内
  同步完成，不存在反向调用；因此不会形成跨仓储锁环。
* 累计金额校验、记录追加在同一临界区内完成，失败不留下半条记录。

边界：数据仅保存在进程内存，服务重启即丢失；不连接数据库、不含 ORM 或迁移。
不修改工资原始记录、不修改已确认支出金额、不修改 WBS 任务计划数据，
不自动确认支出、不自动分配未分摊余额、不触发任何付款。
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from threading import RLock
from typing import Any, Literal, Protocol
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.exceptions import BusinessRuleError, NotFoundError
from app.modules.cost import CostRepository, CostSubject, Expense
from app.modules.labor_cost import LaborCostConversionRecord
from app.modules.projects import ProjectRepository
from app.modules.wbs import STATUS_LABELS as TASK_STATUS_LABELS
from app.modules.wbs import TaskRepository, WbsTask

ZERO = Decimal("0.00")
CENT = Decimal("0.01")
LABOR_SUBJECT_TYPE = "labor"
ALLOCATABLE_TASK_STATUSES: tuple[str, ...] = ("not_started", "in_progress", "paused")

AllocationStatus = Literal["allocatable", "partial", "fully_allocated", "not_allocatable"]

AMOUNT_RULE = (
    "分摊金额由用户逐条显式填写，使用 Decimal 计算并四舍五入保留两位小数（ROUND_HALF_UP）；"
    "单笔分摊金额必须大于 0；同一成本支出的累计分摊金额不得超过该支出已确认金额；"
    "不按人数、工时、考勤或工程量推算任何金额，也不自动分配未分摊余额。"
)
STATUS_RULE = (
    "只有已确认（confirmed）的人工费科目支出可以分摊；草稿、已取消支出不可分摊；"
    "WBS 任务必须存在且未标记为已完成；已完成任务不再承接新的成本分摊。"
)
BOUNDARY = (
    "分摊记录只追加、不可修改或删除；本模块不确认成本支出、不生成付款或支付记录、"
    "不写 WBS 计划数据、不改写工资原始记录。数据仅保存在服务进程内存，重启后丢失。"
)

REASON_EXPENSE_NOT_FOUND = "成本支出不存在或不属于该项目"
REASON_EXPENSE_DRAFT = "草稿支出不能分摊人工费成本，请先在成本工作台确认支出"
REASON_EXPENSE_CANCELLED = "已取消的支出不能分摊人工费成本"
REASON_NOT_LABOR_SUBJECT = "该成本支出科目不是人工费科目，不能进入人工费分摊流程"
REASON_TASK_NOT_FOUND = "WBS 任务不存在或不属于该项目"
REASON_TASK_COMPLETED = "WBS 任务已完成，不再承接新的人工费成本分摊"
REASON_AMOUNT_INVALID = "分摊金额必须大于 0.00"
REASON_OVER_LIMIT = "累计分摊金额超过该成本支出已确认金额"
REASON_TREE_CYCLE = "WBS 任务层级存在循环引用，无法计算人工费成本树形汇总"

TOTAL_RULE = (
    "直接成本 = 直接分摊到该任务的有效人工费分摊记录金额；后代成本 = 全部后代任务的有效成本合计"
    "（不含本任务直接成本）；含下级合计 = 直接成本 + 后代成本。三者不可相加，项目人工费成本"
    "以有效分摊记录合计为唯一依据，不能对各节点含下级合计求和，否则会重复计入子任务。"
    "来源已变更（source_changed）的记录不计入有效成本，仅保留在明细中。"
)


def _money(value: Decimal | str | int | float) -> Decimal:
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
        raise ValueError("金额格式非法") from exc
    if not amount.is_finite():
        raise ValueError("金额格式非法")
    return amount.quantize(CENT, rounding=ROUND_HALF_UP)


def _reject_cycles(parents: dict[str, str | None]) -> None:
    """对本项目全部任务的父指针关系做三色 DFS 循环检测，覆盖每个连通分量。

    父指针已归一化（跨项目或悬空父 ID 视为 None，即顶层任务），因此只需沿 parent 方向
    逐链上溯：链路上遇到当前遍历栈内的节点即为循环（含自引用），整体 O(n)。
    没有顶层入口的独立循环链同样会被检测到，不会被当作无后代任务返回。
    """
    # 0=未访问 1=当前链路上 2=已确认可达顶层
    state: dict[str, int] = {}

    def resolve(task_id: str) -> None:
        chain: list[str] = []
        current: str | None = task_id
        while current is not None and state.get(current, 0) == 0:
            state[current] = 1
            chain.append(current)
            current = parents.get(current)
        if current is not None and state.get(current) == 1:
            raise BusinessRuleError(REASON_TREE_CYCLE)
        for node in chain:
            state[node] = 2

    for task_id in parents:
        if state.get(task_id, 0) == 0:
            resolve(task_id)


# ---------------------------------------------------------------------------
# 入参与记录
# ---------------------------------------------------------------------------


class LaborCostAllocationInput(BaseModel):
    """单条分摊入参：支出、WBS 任务与金额全部由用户显式指定。"""

    model_config = ConfigDict(extra="forbid")

    expense_id: str = Field(min_length=1, max_length=64)
    wbs_task_id: str = Field(min_length=1, max_length=64)
    amount: Decimal
    request_id: str = Field(min_length=1, max_length=64)
    note: str = Field(default="", max_length=500)

    @field_validator("amount", mode="before")
    @classmethod
    def _normalize_amount(cls, value: Any) -> Any:
        if value is None or isinstance(value, Decimal):
            return value
        return _money(value)


class LaborCostAllocationRecord(BaseModel):
    """一条不可变的人工费 WBS 分摊记录。"""

    model_config = ConfigDict(extra="forbid")

    id: str
    project_id: str
    request_id: str
    expense_id: str
    expense_code: str
    expense_name: str
    expense_amount: Decimal
    subject_id: str
    subject_code: str
    subject_name: str
    wbs_task_id: str
    wbs_task_code: str
    wbs_task_name: str
    amount: Decimal
    note: str = ""
    labor_conversion_id: str | None = None
    wage_id: str | None = None
    wage_code: str | None = None
    source_fingerprint: str
    source_changed: bool = False
    source_changed_reason: str = ""
    created_at: datetime


class AllocationResult(BaseModel):
    record: LaborCostAllocationRecord
    idempotent_replay: bool = False


class ExpenseAllocationRow(BaseModel):
    """可分摊支出列表行。"""

    expense_id: str
    expense_code: str
    expense_name: str
    subject_id: str
    subject_code: str
    subject_name: str
    expense_amount: Decimal
    allocated_amount: Decimal
    remaining_amount: Decimal
    allocation_count: int
    status: AllocationStatus
    status_label: str
    allocatable: bool
    reason: str = ""
    spent_on: str
    labor_conversion_id: str | None = None
    wage_id: str | None = None
    wage_code: str | None = None
    source_changed: bool = False
    source_changed_reason: str = ""


class ExpenseAllocationDetail(BaseModel):
    expense: ExpenseAllocationRow
    records: list[LaborCostAllocationRecord]
    amount_rule: str = AMOUNT_RULE
    status_rule: str = STATUS_RULE
    boundary: str = BOUNDARY


class WbsLaborCostLine(BaseModel):
    allocation_id: str
    expense_id: str
    expense_code: str
    expense_name: str
    subject_id: str
    subject_code: str
    subject_name: str
    amount: Decimal
    note: str = ""
    wage_id: str | None = None
    wage_code: str | None = None
    labor_conversion_id: str | None = None
    source_changed: bool = False
    created_at: datetime


class WbsLaborCostSummary(BaseModel):
    project_id: str
    wbs_task_id: str
    wbs_task_code: str
    wbs_task_name: str
    actual_labor_cost: Decimal = ZERO
    line_count: int = 0
    lines: list[WbsLaborCostLine] = Field(default_factory=list)
    # 树形汇总口径（P1-INTEGRATION-022）：直接成本、后代成本、总成本严格区分
    parent_id: str | None = None
    level: int = 1
    direct_labor_cost: Decimal = ZERO
    descendant_labor_cost: Decimal = ZERO
    total_labor_cost: Decimal = ZERO
    direct_allocation_count: int = 0
    descendant_allocation_count: int = 0
    total_allocation_count: int = 0
    amount_rule: str = AMOUNT_RULE
    boundary: str = BOUNDARY


class WbsLaborCostTree(BaseModel):
    """项目 WBS 任务人工费成本树：节点按编号顺序排列，父任务在后代任务之前。"""

    project_id: str
    nodes: list[WbsLaborCostSummary] = Field(default_factory=list)
    project_labor_cost: Decimal = ZERO
    valid_allocation_count: int = 0
    source_changed_amount: Decimal = ZERO
    source_changed_count: int = 0
    total_rule: str = TOTAL_RULE
    amount_rule: str = AMOUNT_RULE
    boundary: str = BOUNDARY


class ProjectLaborAllocationSummary(BaseModel):
    project_id: str
    confirmed_labor_expense_amount: Decimal = ZERO
    allocated_amount: Decimal = ZERO
    unallocated_amount: Decimal = ZERO
    allocation_count: int = 0
    expenses: list[ExpenseAllocationRow] = Field(default_factory=list)
    tasks: list[WbsLaborCostSummary] = Field(default_factory=list)
    amount_rule: str = AMOUNT_RULE
    status_rule: str = STATUS_RULE
    boundary: str = BOUNDARY


# ---------------------------------------------------------------------------
# 仓储
# ---------------------------------------------------------------------------


class ConversionLookup(Protocol):
    """只读的工资转换来源查询：按成本支出 ID 反查 P1-INTEGRATION-020 的转换记录。"""

    def get_by_expense(
        self, project_id: str, expense_id: str
    ) -> LaborCostConversionRecord | None: ...


class LaborCostAllocationRepository(Protocol):
    def allocate(self, project_id: str, data: LaborCostAllocationInput) -> AllocationResult: ...
    def list_records(
        self, project_id: str, *, expense_id: str | None = None, wbs_task_id: str | None = None
    ) -> list[LaborCostAllocationRecord]: ...


def _expense_fingerprint(expense: Expense, conversion: LaborCostConversionRecord | None) -> str:
    """支出侧来源指纹：金额、科目与工资转换关联；用于识别上游变化。"""
    parts = [
        expense.id,
        expense.code,
        str(expense.amount),
        expense.subject_id,
        expense.status,
        conversion.id if conversion else "",
        conversion.source_fingerprint if conversion else "",
    ]
    return "|".join(parts)


class InMemoryLaborCostAllocationRepository:
    """进程内人工费 WBS 分摊仓储。

    锁顺序：本仓储 RLock → 成本仓储锁 → WBS 仓储锁（只读调用，不回调本仓储）。
    """

    def __init__(
        self,
        *,
        projects: ProjectRepository,
        costs: CostRepository,
        wbs: TaskRepository,
        conversions: ConversionLookup,
    ) -> None:
        self._projects = projects
        self._costs = costs
        self._wbs = wbs
        self._conversions = conversions
        self._records: dict[str, list[LaborCostAllocationRecord]] = {}
        self._request_fingerprints: dict[str, dict[str, tuple[str, str, str, str]]] = {}
        self._lock = RLock()

    def _bucket(self, project_id: str) -> list[LaborCostAllocationRecord]:
        return self._records.setdefault(project_id, [])

    @staticmethod
    def _fingerprint(data: LaborCostAllocationInput) -> tuple[str, str, str, str]:
        return (data.expense_id, data.wbs_task_id, str(data.amount), data.note)

    def _replay_if_matching(
        self, project_id: str, data: LaborCostAllocationInput
    ) -> AllocationResult | None:
        known = self._request_fingerprints.setdefault(project_id, {}).get(data.request_id)
        if known is None:
            return None
        if known != self._fingerprint(data):
            raise BusinessRuleError("request_id 已存在但请求参数不同，不能作为幂等重试")
        existing = next(
            (item for item in self._bucket(project_id) if item.request_id == data.request_id),
            None,
        )
        if existing is None:
            raise BusinessRuleError("request_id 对应的分摊记录不可用")
        return AllocationResult(record=self._view(project_id, existing), idempotent_replay=True)

    def allocate(self, project_id: str, data: LaborCostAllocationInput) -> AllocationResult:
        self._projects.get(project_id)
        amount = _money(data.amount)
        if amount <= ZERO:
            raise BusinessRuleError(REASON_AMOUNT_INVALID)
        with self._lock:
            replay = self._replay_if_matching(project_id, data)
            if replay is not None:
                return replay
            expense = self._expense_or_reject(project_id, data.expense_id)
            subject = self._costs.get_subject(project_id, expense.subject_id)
            if subject.subject_type != LABOR_SUBJECT_TYPE:
                raise BusinessRuleError(REASON_NOT_LABOR_SUBJECT)
            task = self._task_or_reject(project_id, data.wbs_task_id)
            bucket = self._bucket(project_id)
            allocated = sum(
                (item.amount for item in bucket if item.expense_id == expense.id), ZERO
            )
            remaining = _money(expense.amount - allocated)
            if amount > remaining:
                raise BusinessRuleError(
                    f"本次分摊 {amount} 超过该支出剩余可分摊金额 {remaining}，{REASON_OVER_LIMIT}"
                )
            conversion = self._conversion(project_id, expense.id)
            record = LaborCostAllocationRecord(
                id=uuid4().hex,
                project_id=project_id,
                request_id=data.request_id,
                expense_id=expense.id,
                expense_code=expense.code,
                expense_name=expense.name,
                expense_amount=expense.amount,
                subject_id=subject.id,
                subject_code=subject.code,
                subject_name=subject.name,
                wbs_task_id=task.id,
                wbs_task_code=task.code,
                wbs_task_name=task.name,
                amount=amount,
                note=data.note,
                labor_conversion_id=conversion.id if conversion else None,
                wage_id=conversion.wage_id if conversion else None,
                wage_code=conversion.wage_code if conversion else None,
                source_fingerprint=_expense_fingerprint(expense, conversion),
                created_at=datetime.now(UTC),
            )
            bucket.append(record)
            self._request_fingerprints.setdefault(project_id, {})[
                data.request_id
            ] = self._fingerprint(data)
            return AllocationResult(record=self._view(project_id, record))

    def list_records(
        self, project_id: str, *, expense_id: str | None = None, wbs_task_id: str | None = None
    ) -> list[LaborCostAllocationRecord]:
        with self._lock:
            items = [
                item
                for item in self._bucket(project_id)
                if (expense_id is None or item.expense_id == expense_id)
                and (wbs_task_id is None or item.wbs_task_id == wbs_task_id)
            ]
            return [self._view(project_id, item) for item in reversed(items)]

    def _view(
        self, project_id: str, record: LaborCostAllocationRecord
    ) -> LaborCostAllocationRecord:
        """按上游当前状态重算来源标记，不改写历史快照。"""
        try:
            expense = self._costs.get_expense(project_id, record.expense_id)
        except NotFoundError:
            return record.model_copy(
                update={
                    "source_changed": True,
                    "source_changed_reason": "成本支出已不存在，分摊记录保留但不再计入任务成本",
                },
                deep=True,
            )
        conversion = self._conversion(project_id, record.expense_id)
        if _expense_fingerprint(expense, conversion) == record.source_fingerprint:
            if conversion is not None and conversion.source_changed:
                return record.model_copy(
                    update={
                        "source_changed": True,
                        "source_changed_reason": (
                            "工资记录在转换后被修正，来源快照已变化；"
                            "已生成的分摊记录不会被自动改写，暂不计入任务人工费实际成本"
                        ),
                    },
                    deep=True,
                )
            return record.model_copy(deep=True)
        reasons: list[str] = []
        if expense.amount != record.expense_amount:
            reasons.append(f"成本支出金额已由 {record.expense_amount} 变为 {expense.amount}")
        if expense.status != "confirmed":
            reasons.append("成本支出已不再处于已确认状态")
        if record.labor_conversion_id is not None:
            if conversion is None:
                reasons.append("工资转换来源已不可用")
            elif conversion.id != record.labor_conversion_id:
                reasons.append("成本支出关联的工资转换来源已变化")
            elif record.wage_id is not None and conversion.wage_id != record.wage_id:
                reasons.append("工资记录已变化")
        if not reasons:
            reasons.append("成本支出或工资来源信息已变化")
        return record.model_copy(
            update={
                "source_changed": True,
                "source_changed_reason": "；".join(reasons) + "，已生成的分摊记录不会被自动改写",
            },
            deep=True,
        )

    def _expense_or_reject(self, project_id: str, expense_id: str) -> Expense:
        try:
            expense = self._costs.get_expense(project_id, expense_id)
        except NotFoundError as exc:
            raise NotFoundError(REASON_EXPENSE_NOT_FOUND) from exc
        if expense.status == "draft":
            raise BusinessRuleError(REASON_EXPENSE_DRAFT)
        if expense.status != "confirmed":
            raise BusinessRuleError(REASON_EXPENSE_CANCELLED)
        return expense

    def _task_or_reject(self, project_id: str, task_id: str) -> WbsTask:
        try:
            task = self._wbs.get(project_id, task_id)
        except NotFoundError as exc:
            raise NotFoundError(REASON_TASK_NOT_FOUND) from exc
        if task.status not in ALLOCATABLE_TASK_STATUSES:
            label = TASK_STATUS_LABELS.get(task.status, task.status)
            raise BusinessRuleError(f"{REASON_TASK_COMPLETED}（当前状态：{label}）")
        return task

    def _conversion(
        self, project_id: str, expense_id: str
    ) -> LaborCostConversionRecord | None:
        return self._conversions.get_by_expense(project_id, expense_id)


# ---------------------------------------------------------------------------
# 查询服务
# ---------------------------------------------------------------------------

STATUS_LABELS: dict[str, str] = {
    "allocatable": "可分摊",
    "partial": "部分已分摊",
    "fully_allocated": "已全部分摊",
    "not_allocatable": "不可分摊",
}


class LaborCostAllocationService:
    """人工费 WBS 分摊的只读查询服务：不写任何上游仓储。"""

    def __init__(
        self,
        *,
        projects: ProjectRepository,
        costs: CostRepository,
        wbs: TaskRepository,
        records: InMemoryLaborCostAllocationRepository,
        conversions: ConversionLookup,
    ) -> None:
        self._projects = projects
        self._costs = costs
        self._wbs = wbs
        self._records = records
        self._conversions = conversions

    def expenses(self, project_id: str) -> list[ExpenseAllocationRow]:
        """项目内所有人工费科目支出及其分摊状态。"""
        self._projects.get(project_id)
        subjects = {
            item.id: item
            for item in self._costs.list_subjects(project_id, include_inactive=True)
        }
        records = self._records.list_records(project_id)
        rows = [
            self._row(expense, subjects.get(expense.subject_id), records)
            for expense in self._costs.list_expenses(project_id)
            if subjects.get(expense.subject_id) is not None
            and subjects[expense.subject_id].subject_type == LABOR_SUBJECT_TYPE
        ]
        return rows

    def expense_detail(self, project_id: str, expense_id: str) -> ExpenseAllocationDetail:
        expense = self._expense(project_id, expense_id)
        subject = self._costs.get_subject(project_id, expense.subject_id)
        records = self._records.list_records(project_id, expense_id=expense_id)
        return ExpenseAllocationDetail(
            expense=self._row(expense, subject, records), records=records
        )

    def task_detail(self, project_id: str, task_id: str) -> WbsLaborCostSummary:
        self._projects.get(project_id)
        try:
            self._wbs.get(project_id, task_id)
        except NotFoundError as exc:
            raise NotFoundError(REASON_TASK_NOT_FOUND) from exc
        records = self._records.list_records(project_id)
        for node in self._tree_nodes(project_id, records):
            if node.wbs_task_id == task_id:
                return node
        raise NotFoundError(REASON_TASK_NOT_FOUND)

    def summary(self, project_id: str) -> ProjectLaborAllocationSummary:
        rows = self.expenses(project_id)
        records = self._records.list_records(project_id)
        confirmed = [item for item in rows if item.allocatable or item.allocated_amount > ZERO]
        tasks = self._task_summaries(project_id, records)
        return ProjectLaborAllocationSummary(
            project_id=project_id,
            confirmed_labor_expense_amount=sum(
                (item.expense_amount for item in confirmed), ZERO
            ),
            allocated_amount=sum((item.amount for item in records), ZERO),
            unallocated_amount=sum((item.remaining_amount for item in confirmed), ZERO),
            allocation_count=len(records),
            expenses=rows,
            tasks=tasks,
        )

    def tree(self, project_id: str) -> WbsLaborCostTree:
        """项目 WBS 任务人工费成本树形汇总（含无成本任务，金额为零）。"""
        self._projects.get(project_id)
        records = self._records.list_records(project_id)
        nodes = self._tree_nodes(project_id, records)
        valid = [item for item in records if not item.source_changed]
        changed = [item for item in records if item.source_changed]
        return WbsLaborCostTree(
            project_id=project_id,
            nodes=nodes,
            project_labor_cost=sum((item.amount for item in valid), ZERO),
            valid_allocation_count=len(valid),
            source_changed_amount=sum((item.amount for item in changed), ZERO),
            source_changed_count=len(changed),
        )

    def _tree_nodes(
        self, project_id: str, records: list[LaborCostAllocationRecord]
    ) -> list[WbsLaborCostSummary]:
        """按 parent_id 一次遍历构建后代关系并自底向上汇总，避免重复累计与循环死循环。"""
        tasks = sorted(
            self._wbs.list_tasks(project_id),
            key=lambda task: (task.level, task.order_index, task.code),
        )
        by_parent: dict[str | None, list[WbsTask]] = {}
        known = {task.id for task in tasks}
        normalized: dict[str, str | None] = {}
        for task in tasks:
            # 跨项目或悬空的父任务 ID 不会出现在本项目任务集合中，按顶层任务处理
            parent = task.parent_id if task.parent_id in known else None
            normalized[task.id] = parent
            by_parent.setdefault(parent, []).append(task)
        # 全量循环检测必须在遍历前完成：没有顶层入口的独立循环链也须被拒绝
        _reject_cycles(normalized)
        direct: dict[str, list[LaborCostAllocationRecord]] = {}
        for record in records:
            if record.wbs_task_id in known:
                direct.setdefault(record.wbs_task_id, []).append(record)

        nodes: list[WbsLaborCostSummary] = []

        def walk(task: WbsTask) -> WbsLaborCostSummary:
            descendants = by_parent.get(task.id, [])
            children = [walk(child) for child in descendants]
            node = self._task_summary(project_id, task, direct.get(task.id, []))
            node.descendant_labor_cost = sum(
                (child.total_labor_cost for child in children), ZERO
            )
            node.descendant_allocation_count = sum(
                child.total_allocation_count for child in children
            )
            node.total_labor_cost = node.direct_labor_cost + node.descendant_labor_cost
            node.total_allocation_count = (
                node.direct_allocation_count + node.descendant_allocation_count
            )
            nodes.append(node)
            return node

        for root in by_parent.get(None, []):
            walk(root)
        return sorted(nodes, key=lambda node: node.wbs_task_code)

    def _task_summaries(
        self, project_id: str, records: list[LaborCostAllocationRecord]
    ) -> list[WbsLaborCostSummary]:
        return [
            node for node in self._tree_nodes(project_id, records) if node.line_count > 0
        ]

    def _task_summary(
        self, project_id: str, task: WbsTask, records: list[LaborCostAllocationRecord]
    ) -> WbsLaborCostSummary:
        lines = [
            WbsLaborCostLine(
                allocation_id=item.id,
                expense_id=item.expense_id,
                expense_code=item.expense_code,
                expense_name=item.expense_name,
                subject_id=item.subject_id,
                subject_code=item.subject_code,
                subject_name=item.subject_name,
                amount=item.amount,
                note=item.note,
                wage_id=item.wage_id,
                wage_code=item.wage_code,
                labor_conversion_id=item.labor_conversion_id,
                source_changed=item.source_changed,
                created_at=item.created_at,
            )
            for item in records
            if item.wbs_task_id == task.id
        ]
        valid = [item for item in lines if not item.source_changed]
        cost = sum((item.amount for item in valid), ZERO)
        return WbsLaborCostSummary(
            project_id=project_id,
            wbs_task_id=task.id,
            wbs_task_code=task.code,
            wbs_task_name=task.name,
            actual_labor_cost=cost,
            line_count=len(lines),
            lines=sorted(lines, key=lambda item: item.created_at, reverse=True),
            parent_id=task.parent_id,
            level=task.level,
            direct_labor_cost=cost,
            descendant_labor_cost=ZERO,
            total_labor_cost=cost,
            direct_allocation_count=len(valid),
            descendant_allocation_count=0,
            total_allocation_count=len(valid),
        )

    def _expense(self, project_id: str, expense_id: str) -> Expense:
        try:
            return self._costs.get_expense(project_id, expense_id)
        except NotFoundError as exc:
            raise NotFoundError(REASON_EXPENSE_NOT_FOUND) from exc

    def _row(
        self,
        expense: Expense,
        subject: CostSubject | None,
        records: list[LaborCostAllocationRecord],
    ) -> ExpenseAllocationRow:
        scope = [item for item in records if item.expense_id == expense.id]
        allocated = sum((item.amount for item in scope), ZERO)
        remaining = expense.amount - allocated
        conversion = self._conversions.get_by_expense(expense.project_id, expense.id)
        conversion_changed = bool(conversion is not None and conversion.source_changed)
        changed = [item for item in scope if item.source_changed]
        if expense.status != "confirmed":
            status: AllocationStatus = "not_allocatable"
            reason = REASON_EXPENSE_DRAFT if expense.status == "draft" else REASON_EXPENSE_CANCELLED
        elif subject is None or subject.subject_type != LABOR_SUBJECT_TYPE:
            status, reason = "not_allocatable", REASON_NOT_LABOR_SUBJECT
        elif remaining <= ZERO:
            status, reason = "fully_allocated", "该成本支出已全部分摊"
        else:
            status, reason = ("partial" if scope else "allocatable"), ""
        return ExpenseAllocationRow(
            expense_id=expense.id,
            expense_code=expense.code,
            expense_name=expense.name,
            subject_id=expense.subject_id,
            subject_code=subject.code if subject else "",
            subject_name=expense.subject_name,
            expense_amount=expense.amount,
            allocated_amount=allocated,
            remaining_amount=remaining,
            allocation_count=len(scope),
            status=status,
            status_label=STATUS_LABELS[status],
            allocatable=status in {"allocatable", "partial"},
            reason=reason,
            spent_on=expense.spent_on.isoformat(),
            labor_conversion_id=conversion.id if conversion else None,
            wage_id=conversion.wage_id if conversion else None,
            wage_code=conversion.wage_code if conversion else None,
            source_changed=bool(changed) or conversion_changed,
            source_changed_reason=(
                changed[0].source_changed_reason
                if changed
                else (
                    "工资来源已在转换后被修正，已生成的分摊记录不会被自动改写"
                    if conversion_changed
                    else ""
                )
            ),
        )
