"""工程项目成本管理：独立 Repository 接口与内存实现。

数据仅在应用进程存活期间保留，重启即丢失；本模块不连接任何数据库，
不包含 ORM 或迁移，也不构成持久化能力。

金额统一使用 ``Decimal`` 计算与累计，不使用浮点数。
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from threading import RLock
from typing import Any, Literal, Protocol
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError

BudgetStatus = Literal["draft", "approved", "closed"]
ContractStatus = Literal["draft", "active", "completed", "terminated"]
ExpenseStatus = Literal["draft", "confirmed", "cancelled"]
SubjectType = Literal[
    "labor", "material", "machine", "subcontract", "labor_service", "measure", "overhead", "other"
]

BUDGET_STATUS_LABELS: dict[str, str] = {"draft": "草稿", "approved": "已批准", "closed": "已关闭"}
CONTRACT_STATUS_LABELS: dict[str, str] = {
    "draft": "草稿",
    "active": "履行中",
    "completed": "已完成",
    "terminated": "已终止",
}
EXPENSE_STATUS_LABELS: dict[str, str] = {
    "draft": "草稿",
    "confirmed": "已确认",
    "cancelled": "已取消",
}
SUBJECT_TYPE_LABELS: dict[str, str] = {
    "labor": "人工费",
    "material": "材料费",
    "machine": "机械使用费",
    "subcontract": "专业分包费",
    "labor_service": "劳务分包费",
    "measure": "措施费",
    "overhead": "管理费",
    "other": "其他费用",
}

ZERO = Decimal("0.00")
CENT = Decimal("0.01")
NEAR_LIMIT_PERCENT = Decimal("80")
OVER_PERCENT = Decimal("100")
# 项目无预算时汇总展示的默认币种；不涉及汇率换算
DEFAULT_CURRENCY = "CNY"
CURRENCY_RULE = "同一项目只允许一种预算币种，统计与总览统一采用该币种，不做汇率换算。"

ALERT_RULE = (
    "预算执行率 = 已确认实际支出总额 / 预算总额 × 100%；"
    "预算剩余金额 = 预算总额 - 已确认实际支出总额；"
    "预算总额为 0 时执行率记 0 并提示预算未编制。仅 confirmed 状态支出计入统计，"
    "draft/cancelled 支出不计入；合同金额属于合同口径，不等于实际支出。"
)


def _money(value: Decimal | str | int | float) -> Decimal:
    """统一保留两位小数（四舍五入），非法值直接抛错，不做静默截断。

    float 先按最短往返表示转成字符串再解析，避免 ``Decimal(str(1.005))``
    这类二次截断；同时禁止把 float 直接传入 ``Decimal`` 引入二进制误差。
    """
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


def _ratio(numerator: Decimal, denominator: Decimal) -> Decimal:
    if denominator == ZERO:
        return ZERO
    return (numerator / denominator * 100).quantize(CENT)


class _MoneyInput(BaseModel):
    model_config = ConfigDict(ser_json_timedelta="iso8601")

    @model_validator(mode="before")
    @classmethod
    def _normalize_money(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        normalized = dict(data)
        for key, value in data.items():
            if key in _MONEY_FIELDS and value is not None and not isinstance(value, Decimal):
                normalized[key] = _money(value)
        return normalized


_MONEY_FIELDS = {
    "total_amount",
    "original_amount",
    "confirmed_change_amount",
    "amount",
    "corrected_amount",
}


# ---------------- 预算 ----------------
class BudgetInput(_MoneyInput):
    name: str = Field(min_length=1, max_length=200)
    code: str = Field(min_length=1, max_length=64)
    total_amount: Decimal = Field(ge=ZERO)
    currency: str = Field(default="CNY", min_length=1, max_length=8)
    compiled_on: date
    description: str = Field(default="", max_length=1000)
    status: BudgetStatus = "draft"


class BudgetPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    code: str | None = Field(default=None, min_length=1, max_length=64)
    total_amount: Decimal | None = None
    currency: str | None = Field(default=None, min_length=1, max_length=8)
    compiled_on: date | None = None
    description: str | None = Field(default=None, max_length=1000)
    status: BudgetStatus | None = None


class Budget(BaseModel):
    id: str
    project_id: str
    name: str
    code: str
    total_amount: Decimal
    currency: str
    compiled_on: date
    description: str
    status: BudgetStatus
    created_at: datetime
    updated_at: datetime


# ---------------- 成本科目 ----------------
class SubjectInput(BaseModel):
    code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=200)
    subject_type: SubjectType
    parent_id: str | None = None
    description: str = Field(default="", max_length=1000)
    is_active: bool = True
    budget_amount: Decimal = ZERO

    @model_validator(mode="before")
    @classmethod
    def _money(cls, data: Any) -> Any:
        if isinstance(data, dict) and data.get("budget_amount") is not None:
            normalized = dict(data)
            normalized["budget_amount"] = _money(data["budget_amount"])
            return normalized
        return data


class SubjectPatch(BaseModel):
    code: str | None = Field(default=None, min_length=1, max_length=64)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    subject_type: SubjectType | None = None
    parent_id: str | None = None
    description: str | None = Field(default=None, max_length=1000)
    is_active: bool | None = None
    budget_amount: Decimal | None = None


class CostSubject(BaseModel):
    id: str
    project_id: str
    code: str
    name: str
    subject_type: SubjectType
    parent_id: str | None = None
    level: int
    description: str
    is_active: bool
    budget_amount: Decimal
    created_at: datetime
    updated_at: datetime


class SubjectTreeNode(CostSubject):
    children: list[SubjectTreeNode] = []


# ---------------- 合同 ----------------
class ContractInput(_MoneyInput):
    code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=200)
    contract_type: str = Field(min_length=1, max_length=64)
    counterparty: str = Field(default="", max_length=200)
    original_amount: Decimal = Field(ge=ZERO)
    signed_on: date
    status: ContractStatus = "draft"
    note: str = Field(default="", max_length=1000)


class ContractPatch(BaseModel):
    code: str | None = Field(default=None, min_length=1, max_length=64)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    contract_type: str | None = Field(default=None, min_length=1, max_length=64)
    counterparty: str | None = Field(default=None, max_length=200)
    original_amount: Decimal | None = None
    signed_on: date | None = None
    status: ContractStatus | None = None
    note: str | None = Field(default=None, max_length=1000)


class ContractChangeInput(_MoneyInput):
    amount: Decimal
    changed_on: date
    description: str = Field(default="", max_length=1000)
    confirmed: bool = True


class Contract(BaseModel):
    id: str
    project_id: str
    code: str
    name: str
    contract_type: str
    counterparty: str
    original_amount: Decimal
    confirmed_change_amount: Decimal
    current_amount: Decimal
    signed_on: date
    status: ContractStatus
    note: str
    created_at: datetime
    updated_at: datetime


class ContractChange(BaseModel):
    id: str
    project_id: str
    contract_id: str
    contract_code: str
    before_amount: Decimal
    change_amount: Decimal
    after_amount: Decimal
    changed_on: date
    description: str
    confirmed: bool
    created_at: datetime


# ---------------- 实际支出 ----------------
class ExpenseInput(_MoneyInput):
    code: str | None = Field(default=None, max_length=64)
    subject_id: str = Field(min_length=1)
    contract_id: str | None = None
    name: str = Field(min_length=1, max_length=200)
    amount: Decimal = Field(gt=ZERO)
    spent_on: date
    payee: str = Field(default="", max_length=200)
    handler: str = Field(default="", max_length=100)
    description: str = Field(default="", max_length=1000)
    status: Literal["draft"] = "draft"


class ExpensePatch(BaseModel):
    subject_id: str | None = None
    contract_id: str | None = None
    name: str | None = Field(default=None, min_length=1, max_length=200)
    amount: Decimal | None = None
    spent_on: date | None = None
    payee: str | None = Field(default=None, max_length=200)
    handler: str | None = Field(default=None, max_length=100)
    description: str | None = Field(default=None, max_length=1000)


class ExpenseCorrectionInput(BaseModel):
    corrected_amount: Decimal
    reason: str = Field(min_length=1, max_length=1000)

    @model_validator(mode="before")
    @classmethod
    def _money(cls, data: Any) -> Any:
        if isinstance(data, dict) and data.get("corrected_amount") is not None:
            normalized = dict(data)
            normalized["corrected_amount"] = _money(data["corrected_amount"])
            return normalized
        return data


class ExpenseCorrection(BaseModel):
    id: str
    project_id: str
    expense_id: str
    expense_code: str
    before_amount: Decimal
    corrected_amount: Decimal
    reason: str
    corrected_at: datetime


class Expense(BaseModel):
    id: str
    project_id: str
    code: str
    subject_id: str
    subject_name: str
    contract_id: str | None = None
    name: str
    amount: Decimal
    spent_on: date
    payee: str
    handler: str
    description: str
    status: ExpenseStatus
    confirmed_at: datetime | None = None
    corrected_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    corrections: list[ExpenseCorrection] = []


# ---------------- 统计与预警 ----------------
class SubjectBreakdown(BaseModel):
    subject_id: str
    subject_code: str
    subject_name: str
    budget_amount: Decimal
    confirmed_amount: Decimal
    draft_amount: Decimal
    variance: Decimal
    over_budget: bool


class ContractBreakdown(BaseModel):
    contract_id: str
    contract_code: str
    contract_name: str
    current_amount: Decimal
    confirmed_amount: Decimal
    remaining_amount: Decimal
    over_contract: bool


class MonthBreakdown(BaseModel):
    month: str
    confirmed_amount: Decimal
    draft_amount: Decimal


class CostSummary(BaseModel):
    project_id: str
    currency: str
    budget_total: Decimal
    subject_budget_total: Decimal
    contract_current_total: Decimal
    confirmed_expense_total: Decimal
    unconfirmed_expense_total: Decimal
    remaining_budget: Decimal
    execution_rate: Decimal
    budget_count: int
    contract_count: int
    expense_count: int
    rule: str = ALERT_RULE
    currency_rule: str = CURRENCY_RULE


class CostAnalysis(CostSummary):
    by_subject: list[SubjectBreakdown]
    by_contract: list[ContractBreakdown]
    by_month: list[MonthBreakdown]


AlertLevel = Literal["info", "warning", "danger"]
AlertKind = Literal[
    "near_budget", "over_budget", "subject_over_budget", "contract_overrun", "budget_missing"
]


class CostAlert(BaseModel):
    kind: AlertKind
    level: AlertLevel
    scope: str
    target_id: str | None = None
    message: str
    execution_rate: Decimal | None = None


class AlertReport(BaseModel):
    project_id: str
    near_limit_percent: Decimal = NEAR_LIMIT_PERCENT
    alerts: list[CostAlert]
    rule: str = (
        f"执行率达到 {NEAR_LIMIT_PERCENT}% 提示接近预算上限；超过 {OVER_PERCENT}% 标记超预算；"
        "科目预算与实际支出、合同当前金额与合同口径已确认支出分别比较。"
    )


class CostRepository(Protocol):
    def list_budgets(self, project_id: str, status: str | None = None) -> list[Budget]: ...
    def get_budget(self, project_id: str, budget_id: str) -> Budget: ...
    def create_budget(self, project_id: str, data: BudgetInput) -> Budget: ...
    def update_budget(self, project_id: str, budget_id: str, patch: BudgetPatch) -> Budget: ...

    def list_subjects(
        self, project_id: str, include_inactive: bool = True
    ) -> list[CostSubject]: ...
    def subject_tree(self, project_id: str) -> list[SubjectTreeNode]: ...
    def get_subject(self, project_id: str, subject_id: str) -> CostSubject: ...
    def create_subject(self, project_id: str, data: SubjectInput) -> CostSubject: ...
    def update_subject(
        self, project_id: str, subject_id: str, patch: SubjectPatch
    ) -> CostSubject: ...
    def seed_default_subjects(self, project_id: str) -> list[CostSubject]: ...

    def list_contracts(self, project_id: str, status: str | None = None) -> list[Contract]: ...
    def get_contract(self, project_id: str, contract_id: str) -> Contract: ...
    def create_contract(self, project_id: str, data: ContractInput) -> Contract: ...
    def update_contract(
        self, project_id: str, contract_id: str, patch: ContractPatch
    ) -> Contract: ...
    def add_contract_change(
        self,
        project_id: str,
        contract_id: str,
        data: ContractChangeInput,
    ) -> ContractChange: ...
    def list_contract_changes(self, project_id: str, contract_id: str) -> list[ContractChange]: ...

    def list_expenses(
        self,
        project_id: str,
        *,
        status: str | None = None,
        subject_id: str | None = None,
        contract_id: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> list[Expense]: ...
    def get_expense(self, project_id: str, expense_id: str) -> Expense: ...
    def create_expense(self, project_id: str, data: ExpenseInput) -> Expense: ...
    def update_expense(self, project_id: str, expense_id: str, patch: ExpensePatch) -> Expense: ...
    def confirm_expense(self, project_id: str, expense_id: str) -> Expense: ...
    def cancel_expense(self, project_id: str, expense_id: str) -> Expense: ...
    def correct_expense(
        self,
        project_id: str,
        expense_id: str,
        data: ExpenseCorrectionInput,
    ) -> Expense: ...
    def delete_expense(self, project_id: str, expense_id: str) -> None: ...

    def summary(self, project_id: str) -> CostSummary: ...
    def analysis(self, project_id: str) -> CostAnalysis: ...
    def alerts(self, project_id: str) -> AlertReport: ...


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


DEFAULT_SUBJECTS: list[tuple[str, str, SubjectType]] = [
    ("01", "人工费", "labor"),
    ("02", "材料费", "material"),
    ("03", "机械使用费", "machine"),
    ("04", "专业分包费", "subcontract"),
    ("05", "劳务分包费", "labor_service"),
    ("06", "措施费", "measure"),
    ("07", "管理费", "overhead"),
    ("08", "其他费用", "other"),
]


class InMemoryCostRepository:
    """进程内存成本仓储；不写数据库、不做持久化。"""

    def __init__(self) -> None:
        self._budgets: dict[str, dict[str, Budget]] = {}
        self._subjects: dict[str, dict[str, CostSubject]] = {}
        self._contracts: dict[str, dict[str, Contract]] = {}
        self._changes: dict[str, dict[str, list[ContractChange]]] = {}
        self._expenses: dict[str, dict[str, Expense]] = {}
        self._lock = RLock()

    # ---------- 内部工具 ----------
    def _budget_bucket(self, project_id: str) -> dict[str, Budget]:
        return self._budgets.setdefault(project_id, {})

    def _subject_bucket(self, project_id: str) -> dict[str, CostSubject]:
        return self._subjects.setdefault(project_id, {})

    def _contract_bucket(self, project_id: str) -> dict[str, Contract]:
        return self._contracts.setdefault(project_id, {})

    def _expense_bucket(self, project_id: str) -> dict[str, Expense]:
        return self._expenses.setdefault(project_id, {})

    def _require_subject(self, project_id: str, subject_id: str) -> CostSubject:
        subject = self._subject_bucket(project_id).get(subject_id)
        if subject is None:
            raise NotFoundError("成本科目不存在")
        return subject

    def _require_contract(self, project_id: str, contract_id: str) -> Contract:
        contract = self._contract_bucket(project_id).get(contract_id)
        if contract is None:
            raise NotFoundError("合同不存在")
        return contract

    def _confirmed_by_subject(self, project_id: str) -> dict[str, Decimal]:
        totals: dict[str, Decimal] = {}
        for expense in self._expense_bucket(project_id).values():
            if expense.status != "confirmed":
                continue
            totals[expense.subject_id] = totals.get(expense.subject_id, ZERO) + expense.amount
        return totals

    def _confirmed_by_contract(self, project_id: str) -> dict[str, Decimal]:
        totals: dict[str, Decimal] = {}
        for expense in self._expense_bucket(project_id).values():
            if expense.status != "confirmed" or expense.contract_id is None:
                continue
            totals[expense.contract_id] = totals.get(expense.contract_id, ZERO) + expense.amount
        return totals

    # ---------- 预算 ----------
    def list_budgets(self, project_id: str, status: str | None = None) -> list[Budget]:
        with self._lock:
            items = list(self._budget_bucket(project_id).values())
        if status:
            items = [item for item in items if item.status == status]
        return sorted(items, key=lambda item: (item.compiled_on, item.code), reverse=True)

    def get_budget(self, project_id: str, budget_id: str) -> Budget:
        with self._lock:
            budget = self._budget_bucket(project_id).get(budget_id)
            if budget is None:
                raise NotFoundError("预算不存在")
            return budget.model_copy(deep=True)

    def _ensure_budget_currency(
        self,
        project_id: str,
        currency: str,
        exclude: str | None = None,
    ) -> None:
        """同一项目只允许一种预算币种，不做汇率换算，冲突直接拒绝。"""
        bucket = self._budget_bucket(project_id)
        for item in bucket.values():
            if item.id != exclude and item.currency != currency:
                raise BusinessRuleError(
                    f"同一项目预算币种必须一致：项目已有预算币种为 {item.currency}，"
                    f"不接受 {currency}",
                    details=[
                        {
                            "field": "currency",
                            "message": f"项目已有预算币种为 {item.currency}",
                        }
                    ],
                )

    def create_budget(self, project_id: str, data: BudgetInput) -> Budget:
        with self._lock:
            bucket = self._budget_bucket(project_id)
            if any(item.code == data.code for item in bucket.values()):
                raise ConflictError("同一项目内预算编号已存在")
            self._ensure_budget_currency(project_id, data.currency)
            now = datetime.now(UTC)
            budget = Budget(
                **data.model_dump(),
                id=uuid4().hex,
                project_id=project_id,
                created_at=now,
                updated_at=now,
            )
            bucket[budget.id] = budget
            return budget.model_copy(deep=True)

    def update_budget(self, project_id: str, budget_id: str, patch: BudgetPatch) -> Budget:
        with self._lock:
            bucket = self._budget_bucket(project_id)
            budget = bucket.get(budget_id)
            if budget is None:
                raise NotFoundError("预算不存在")
            changes = patch.model_dump(exclude_unset=True)
            if changes.get("code") is not None:
                if any(
                    item.code == changes["code"] and item.id != budget_id
                    for item in bucket.values()
                ):
                    raise ConflictError("同一项目内预算编号已存在")
            if changes.get("currency") is not None:
                self._ensure_budget_currency(
                    project_id,
                    changes["currency"],
                    exclude=budget_id,
                )
            if "total_amount" in changes and changes["total_amount"] is not None:
                if changes["total_amount"] < ZERO:
                    raise BusinessRuleError("预算总金额不能为负数")
                changes["total_amount"] = _money(changes["total_amount"])
            updated = budget.model_copy(update={**changes, "updated_at": datetime.now(UTC)})
            updated = _validate(Budget, updated.model_dump(), "预算数据校验失败")
            bucket[budget_id] = updated
            return updated.model_copy(deep=True)

    # ---------- 成本科目 ----------
    def list_subjects(self, project_id: str, include_inactive: bool = True) -> list[CostSubject]:
        with self._lock:
            items = list(self._subject_bucket(project_id).values())
        if not include_inactive:
            items = [item for item in items if item.is_active]
        return sorted(items, key=lambda item: (item.level, item.code))

    def get_subject(self, project_id: str, subject_id: str) -> CostSubject:
        with self._lock:
            return self._require_subject(project_id, subject_id).model_copy(deep=True)

    def subject_tree(self, project_id: str) -> list[SubjectTreeNode]:
        with self._lock:
            items = sorted(
                self._subject_bucket(project_id).values(),
                key=lambda item: (item.level, item.code),
            )
        nodes = {item.id: SubjectTreeNode(**item.model_dump(), children=[]) for item in items}
        roots: list[SubjectTreeNode] = []
        for item in items:
            node = nodes[item.id]
            parent = nodes.get(item.parent_id or "")
            if parent is None:
                roots.append(node)
            else:
                parent.children.append(node)
        return roots

    def _descendants(self, project_id: str, subject_id: str) -> set[str]:
        bucket = self._subject_bucket(project_id)
        found: set[str] = set()
        stack = [subject_id]
        while stack:
            current = stack.pop()
            for item in bucket.values():
                if item.parent_id == current and item.id not in found:
                    found.add(item.id)
                    stack.append(item.id)
        return found

    def _check_subject_code(self, project_id: str, code: str, exclude: str | None = None) -> None:
        if any(
            item.code == code and item.id != exclude
            for item in self._subject_bucket(project_id).values()
        ):
            raise ConflictError("同一项目内科目编码已存在")

    def create_subject(self, project_id: str, data: SubjectInput) -> CostSubject:
        with self._lock:
            bucket = self._subject_bucket(project_id)
            self._check_subject_code(project_id, data.code)
            level = 1
            if data.parent_id is not None:
                parent = bucket.get(data.parent_id)
                if parent is None:
                    raise NotFoundError("父级科目不存在")
                level = parent.level + 1
            if data.budget_amount < ZERO:
                raise BusinessRuleError("科目预算金额不能为负数")
            now = datetime.now(UTC)
            subject = CostSubject(
                **data.model_dump(),
                id=uuid4().hex,
                project_id=project_id,
                level=level,
                created_at=now,
                updated_at=now,
            )
            bucket[subject.id] = subject
            return subject.model_copy(deep=True)

    def update_subject(self, project_id: str, subject_id: str, patch: SubjectPatch) -> CostSubject:
        with self._lock:
            bucket = self._subject_bucket(project_id)
            subject = bucket.get(subject_id)
            if subject is None:
                raise NotFoundError("成本科目不存在")
            changes = patch.model_dump(exclude_unset=True)
            if changes.get("code") is not None:
                self._check_subject_code(project_id, changes["code"], exclude=subject_id)
            if "parent_id" in changes and changes["parent_id"] is not None:
                parent_id = changes["parent_id"]
                if parent_id == subject_id:
                    raise BusinessRuleError("科目不能以自身作为父级")
                if parent_id not in bucket:
                    raise NotFoundError("父级科目不存在")
                if parent_id in self._descendants(project_id, subject_id):
                    raise BusinessRuleError("科目父子关系不能形成循环")
            if "budget_amount" in changes and changes["budget_amount"] is not None:
                if changes["budget_amount"] < ZERO:
                    raise BusinessRuleError("科目预算金额不能为负数")
                changes["budget_amount"] = _money(changes["budget_amount"])
            now = datetime.now(UTC)
            updated = subject.model_copy(update={**changes, "updated_at": now})
            updated = _validate(CostSubject, updated.model_dump(), "成本科目数据校验失败")
            # 父级变化后按 BFS 顺序（父先子后）确定性重算整棵受影响子树，
            # 全部算完再一次性写回，校验或计算失败不会留下部分更新的树。
            if "parent_id" in changes:
                parent_id = changes["parent_id"]
                updated = updated.model_copy(
                    update={"level": 1 if parent_id is None else bucket[parent_id].level + 1}
                )
                recalculated = self._recalculate_subtree_levels(bucket, updated, now)
                bucket.update(recalculated)
            else:
                bucket[subject_id] = updated
            return bucket[subject_id].model_copy(deep=True)

    def _recalculate_subtree_levels(
        self,
        bucket: dict[str, CostSubject],
        root: CostSubject,
        touched_at: datetime | None,
    ) -> dict[str, CostSubject]:
        """以 root 为起点自顶向下重算子树层级。

        子节点顺序按 (code, id) 排序，保证同一数据多次计算结果一致；
        父节点在入队时已确定层级，因此任意深度的科目都能一次算对。
        """
        children: dict[str, list[CostSubject]] = {}
        for item in bucket.values():
            if item.parent_id is not None and item.id != root.id:
                children.setdefault(item.parent_id, []).append(item)
        result: dict[str, CostSubject] = {root.id: root}
        queue: list[CostSubject] = [root]
        while queue:
            current = queue.pop(0)
            ordered = sorted(
                children.get(current.id, []),
                key=lambda item: (item.code, item.id),
            )
            for child in ordered:
                if child.id in result:
                    continue
                level = current.level + 1
                update: dict[str, object] = {"level": level}
                if touched_at is not None:
                    update["updated_at"] = touched_at
                moved = child.model_copy(update=update)
                result[moved.id] = moved
                queue.append(moved)
        return result

    def seed_default_subjects(self, project_id: str) -> list[CostSubject]:
        """为项目补齐 8 类初始科目；已存在的科目编码跳过，可重复调用。"""
        created: list[CostSubject] = []
        with self._lock:
            existing = {item.code for item in self._subject_bucket(project_id).values()}
            for code, name, subject_type in DEFAULT_SUBJECTS:
                if code in existing:
                    continue
                created.append(
                    self.create_subject(
                        project_id,
                        SubjectInput(code=code, name=name, subject_type=subject_type),
                    )
                )
        return created

    # ---------- 合同 ----------
    def list_contracts(self, project_id: str, status: str | None = None) -> list[Contract]:
        with self._lock:
            items = list(self._contract_bucket(project_id).values())
        if status:
            items = [item for item in items if item.status == status]
        return sorted(items, key=lambda item: (item.signed_on, item.code), reverse=True)

    def get_contract(self, project_id: str, contract_id: str) -> Contract:
        with self._lock:
            return self._require_contract(project_id, contract_id).model_copy(deep=True)

    def _check_contract_code(self, project_id: str, code: str, exclude: str | None = None) -> None:
        if any(
            item.code == code and item.id != exclude
            for item in self._contract_bucket(project_id).values()
        ):
            raise ConflictError("同一项目内合同编号已存在")

    def create_contract(self, project_id: str, data: ContractInput) -> Contract:
        with self._lock:
            self._check_contract_code(project_id, data.code)
            now = datetime.now(UTC)
            contract = Contract(
                **data.model_dump(),
                id=uuid4().hex,
                project_id=project_id,
                confirmed_change_amount=ZERO,
                current_amount=_money(data.original_amount),
                created_at=now,
                updated_at=now,
            )
            self._contract_bucket(project_id)[contract.id] = contract
            self._changes.setdefault(project_id, {})[contract.id] = []
            return contract.model_copy(deep=True)

    def update_contract(self, project_id: str, contract_id: str, patch: ContractPatch) -> Contract:
        with self._lock:
            bucket = self._contract_bucket(project_id)
            contract = bucket.get(contract_id)
            if contract is None:
                raise NotFoundError("合同不存在")
            changes = patch.model_dump(exclude_unset=True)
            if changes.get("code") is not None:
                self._check_contract_code(project_id, changes["code"], exclude=contract_id)
            if changes.get("original_amount") is not None:
                amount = _money(changes["original_amount"])
                if amount < ZERO:
                    raise BusinessRuleError("合同原金额不能为负数")
                changes["original_amount"] = amount
            updated = contract.model_copy(update=changes)
            updated = updated.model_copy(
                update={
                    "current_amount": _money(
                        updated.original_amount + updated.confirmed_change_amount
                    ),
                    "updated_at": datetime.now(UTC),
                },
            )
            bucket[contract_id] = updated
            return updated.model_copy(deep=True)

    def add_contract_change(
        self,
        project_id: str,
        contract_id: str,
        data: ContractChangeInput,
    ) -> ContractChange:
        with self._lock:
            contract = self._require_contract(project_id, contract_id)
            if data.amount == ZERO:
                raise BusinessRuleError("变更金额不能为 0")
            before = contract.current_amount
            after = _money(before + data.amount)
            if after < ZERO:
                raise BusinessRuleError("变更后合同金额不能为负数")
            change = ContractChange(
                id=uuid4().hex,
                project_id=project_id,
                contract_id=contract_id,
                contract_code=contract.code,
                before_amount=before,
                change_amount=_money(data.amount),
                after_amount=after,
                changed_on=data.changed_on,
                description=data.description,
                confirmed=data.confirmed,
                created_at=datetime.now(UTC),
            )
            self._changes.setdefault(project_id, {}).setdefault(contract_id, []).append(change)
            if data.confirmed:
                self._contract_bucket(project_id)[contract_id] = contract.model_copy(
                    update={
                        "confirmed_change_amount": _money(
                            contract.confirmed_change_amount + data.amount
                        ),
                        "current_amount": after,
                        "updated_at": datetime.now(UTC),
                    },
                )
            return change.model_copy(deep=True)

    def list_contract_changes(self, project_id: str, contract_id: str) -> list[ContractChange]:
        with self._lock:
            self._require_contract(project_id, contract_id)
            items = list(self._changes.get(project_id, {}).get(contract_id, []))
        return sorted(items, key=lambda item: item.created_at)

    # ---------- 实际支出 ----------
    def list_expenses(
        self,
        project_id: str,
        *,
        status: str | None = None,
        subject_id: str | None = None,
        contract_id: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> list[Expense]:
        with self._lock:
            items = list(self._expense_bucket(project_id).values())
        if status:
            items = [item for item in items if item.status == status]
        if subject_id:
            items = [item for item in items if item.subject_id == subject_id]
        if contract_id:
            items = [item for item in items if item.contract_id == contract_id]
        if date_from:
            items = [item for item in items if item.spent_on >= date_from]
        if date_to:
            items = [item for item in items if item.spent_on <= date_to]
        return sorted(items, key=lambda item: (item.spent_on, item.created_at), reverse=True)

    def get_expense(self, project_id: str, expense_id: str) -> Expense:
        with self._lock:
            expense = self._expense_bucket(project_id).get(expense_id)
            if expense is None:
                raise NotFoundError("支出记录不存在")
            return expense.model_copy(deep=True)

    def _next_expense_code(self, project_id: str, spent_on: date) -> str:
        """按当日前缀现存编号的最大序号 +1 生成，避免删除记录后编号复用。

        调用方必须已持有 self._lock，生成与写入在同一临界区内完成。
        """
        prefix = f"EXP-{spent_on:%Y%m%d}-"
        largest = 0
        for item in self._expense_bucket(project_id).values():
            if not item.code.startswith(prefix):
                continue
            suffix = item.code[len(prefix):]
            if suffix.isdigit():
                largest = max(largest, int(suffix))
        return f"{prefix}{largest + 1:03d}"

    def _resolve_links(
        self,
        project_id: str,
        subject_id: str | None,
        contract_id: str | None,
    ) -> tuple[CostSubject | None, Contract | None]:
        subject = self._require_subject(project_id, subject_id) if subject_id else None
        contract = self._require_contract(project_id, contract_id) if contract_id else None
        return subject, contract

    def create_expense(self, project_id: str, data: ExpenseInput) -> Expense:
        with self._lock:
            subject, _ = self._resolve_links(project_id, data.subject_id, data.contract_id)
            assert subject is not None
            if not subject.is_active:
                raise BusinessRuleError("停用科目不能登记支出")
            code = data.code or self._next_expense_code(project_id, data.spent_on)
            bucket = self._expense_bucket(project_id)
            if any(item.code == code for item in bucket.values()):
                raise ConflictError("同一项目内支出编号已存在")
            now = datetime.now(UTC)
            expense = Expense(
                id=uuid4().hex,
                project_id=project_id,
                code=code,
                subject_id=subject.id,
                subject_name=subject.name,
                contract_id=data.contract_id,
                name=data.name,
                amount=_money(data.amount),
                spent_on=data.spent_on,
                payee=data.payee,
                handler=data.handler,
                description=data.description,
                status="draft",
                created_at=now,
                updated_at=now,
            )
            bucket[expense.id] = expense
            return expense.model_copy(deep=True)

    def update_expense(self, project_id: str, expense_id: str, patch: ExpensePatch) -> Expense:
        with self._lock:
            bucket = self._expense_bucket(project_id)
            expense = bucket.get(expense_id)
            if expense is None:
                raise NotFoundError("支出记录不存在")
            if expense.status != "draft":
                raise BusinessRuleError("仅草稿支出可以直接编辑；已确认支出请使用更正")
            changes = patch.model_dump(exclude_unset=True)
            if changes.get("subject_id"):
                subject = self._require_subject(project_id, changes["subject_id"])
                if not subject.is_active:
                    raise BusinessRuleError("停用科目不能登记支出")
                changes["subject_name"] = subject.name
            if "contract_id" in changes and changes["contract_id"] is not None:
                self._require_contract(project_id, changes["contract_id"])
            if changes.get("amount") is not None:
                amount = _money(changes["amount"])
                if amount <= ZERO:
                    raise BusinessRuleError("支出金额必须大于 0")
                changes["amount"] = amount
            updated = expense.model_copy(update={**changes, "updated_at": datetime.now(UTC)})
            bucket[expense_id] = updated
            return updated.model_copy(deep=True)

    def confirm_expense(self, project_id: str, expense_id: str) -> Expense:
        with self._lock:
            bucket = self._expense_bucket(project_id)
            expense = bucket.get(expense_id)
            if expense is None:
                raise NotFoundError("支出记录不存在")
            if expense.status == "confirmed":
                raise BusinessRuleError("支出已确认，请勿重复确认")
            if expense.status == "cancelled":
                raise BusinessRuleError("已取消的支出不能确认")
            now = datetime.now(UTC)
            updated = expense.model_copy(
                update={"status": "confirmed", "confirmed_at": now, "updated_at": now}
            )
            bucket[expense_id] = updated
            return updated.model_copy(deep=True)

    def cancel_expense(self, project_id: str, expense_id: str) -> Expense:
        with self._lock:
            bucket = self._expense_bucket(project_id)
            expense = bucket.get(expense_id)
            if expense is None:
                raise NotFoundError("支出记录不存在")
            if expense.status == "cancelled":
                raise BusinessRuleError("支出已取消")
            updated = expense.model_copy(
                update={"status": "cancelled", "updated_at": datetime.now(UTC)},
            )
            bucket[expense_id] = updated
            return updated.model_copy(deep=True)

    def correct_expense(
        self,
        project_id: str,
        expense_id: str,
        data: ExpenseCorrectionInput,
    ) -> Expense:
        with self._lock:
            bucket = self._expense_bucket(project_id)
            expense = bucket.get(expense_id)
            if expense is None:
                raise NotFoundError("支出记录不存在")
            if expense.status != "confirmed":
                raise BusinessRuleError("仅已确认支出需要更正；草稿请直接编辑")
            if data.corrected_amount <= ZERO:
                raise BusinessRuleError("更正后金额必须大于 0")
            if data.corrected_amount == expense.amount:
                raise BusinessRuleError("更正金额与原金额相同，无需更正")
            now = datetime.now(UTC)
            correction = ExpenseCorrection(
                id=uuid4().hex,
                project_id=project_id,
                expense_id=expense_id,
                expense_code=expense.code,
                before_amount=expense.amount,
                corrected_amount=_money(data.corrected_amount),
                reason=data.reason,
                corrected_at=now,
            )
            updated = expense.model_copy(
                update={
                    "amount": correction.corrected_amount,
                    "corrected_at": now,
                    "updated_at": now,
                    "corrections": [*expense.corrections, correction],
                },
            )
            bucket[expense_id] = updated
            return updated.model_copy(deep=True)

    def delete_expense(self, project_id: str, expense_id: str) -> None:
        with self._lock:
            bucket = self._expense_bucket(project_id)
            expense = bucket.get(expense_id)
            if expense is None:
                raise NotFoundError("支出记录不存在")
            if expense.status == "confirmed":
                raise BusinessRuleError("已确认支出不能删除；如需冲销请取消或更正")
            del bucket[expense_id]

    # ---------- 统计与预警 ----------
    def summary(self, project_id: str) -> CostSummary:
        with self._lock:
            budgets = list(self._budget_bucket(project_id).values())
            contracts = list(self._contract_bucket(project_id).values())
            expenses = list(self._expense_bucket(project_id).values())
            subjects = list(self._subject_bucket(project_id).values())
        budget_total = sum((item.total_amount for item in budgets), ZERO)
        subject_budget_total = sum((item.budget_amount for item in subjects), ZERO)
        contract_total = sum((item.current_amount for item in contracts), ZERO)
        confirmed = sum((item.amount for item in expenses if item.status == "confirmed"), ZERO)
        unconfirmed = sum((item.amount for item in expenses if item.status == "draft"), ZERO)
        currency = budgets[0].currency if budgets else DEFAULT_CURRENCY
        return CostSummary(
            project_id=project_id,
            currency=currency,
            budget_total=_money(budget_total),
            subject_budget_total=_money(subject_budget_total),
            contract_current_total=_money(contract_total),
            confirmed_expense_total=_money(confirmed),
            unconfirmed_expense_total=_money(unconfirmed),
            remaining_budget=_money(budget_total - confirmed),
            execution_rate=_ratio(confirmed, budget_total),
            budget_count=len(budgets),
            contract_count=len(contracts),
            expense_count=len(expenses),
        )

    def analysis(self, project_id: str) -> CostAnalysis:
        base = self.summary(project_id)
        with self._lock:
            subjects = sorted(
                self._subject_bucket(project_id).values(),
                key=lambda item: (item.level, item.code),
            )
            contracts = sorted(
                self._contract_bucket(project_id).values(),
                key=lambda item: item.code,
            )
            expenses = list(self._expense_bucket(project_id).values())
            by_subject_totals = self._confirmed_by_subject(project_id)
            by_contract_totals = self._confirmed_by_contract(project_id)

        draft_by_subject: dict[str, Decimal] = {}
        for expense in expenses:
            if expense.status == "draft":
                draft_by_subject[expense.subject_id] = (
                    draft_by_subject.get(expense.subject_id, ZERO) + expense.amount
                )

        subject_rows = [
            SubjectBreakdown(
                subject_id=subject.id,
                subject_code=subject.code,
                subject_name=subject.name,
                budget_amount=subject.budget_amount,
                confirmed_amount=_money(by_subject_totals.get(subject.id, ZERO)),
                draft_amount=_money(draft_by_subject.get(subject.id, ZERO)),
                variance=_money(subject.budget_amount - by_subject_totals.get(subject.id, ZERO)),
                over_budget=(
                    subject.budget_amount > ZERO
                    and by_subject_totals.get(subject.id, ZERO) > subject.budget_amount
                ),
            )
            for subject in subjects
        ]
        contract_rows = [
            ContractBreakdown(
                contract_id=contract.id,
                contract_code=contract.code,
                contract_name=contract.name,
                current_amount=contract.current_amount,
                confirmed_amount=_money(by_contract_totals.get(contract.id, ZERO)),
                remaining_amount=_money(
                    contract.current_amount - by_contract_totals.get(contract.id, ZERO)
                ),
                over_contract=by_contract_totals.get(contract.id, ZERO) > contract.current_amount,
            )
            for contract in contracts
        ]
        months: dict[str, dict[str, Decimal]] = {}
        for expense in expenses:
            # 已取消支出不参与任何统计口径，也不产生月度行
            if expense.status == "cancelled":
                continue
            month = f"{expense.spent_on:%Y-%m}"
            slot = months.setdefault(month, {"confirmed": ZERO, "draft": ZERO})
            if expense.status == "confirmed":
                slot["confirmed"] += expense.amount
            elif expense.status == "draft":
                slot["draft"] += expense.amount
        month_rows = [
            MonthBreakdown(
                month=month,
                confirmed_amount=_money(values["confirmed"]),
                draft_amount=_money(values["draft"]),
            )
            for month, values in sorted(months.items())
        ]
        return CostAnalysis(
            **base.model_dump(),
            by_subject=subject_rows,
            by_contract=contract_rows,
            by_month=month_rows,
        )

    def alerts(self, project_id: str) -> AlertReport:
        base = self.summary(project_id)
        analysis = self.analysis(project_id)
        alerts: list[CostAlert] = []
        if base.budget_total == ZERO:
            alerts.append(
                CostAlert(
                    kind="budget_missing",
                    level="warning",
                    scope="project",
                    message="项目尚未编制预算，无法计算预算执行率",
                ),
            )
        elif base.execution_rate > OVER_PERCENT:
            alerts.append(
                CostAlert(
                    kind="over_budget",
                    level="danger",
                    scope="project",
                    message=(
                        f"项目预算已超支：执行率 {base.execution_rate}%，"
                        f"超出 {_money(base.confirmed_expense_total - base.budget_total)}"
                    ),
                    execution_rate=base.execution_rate,
                ),
            )
        elif base.execution_rate >= NEAR_LIMIT_PERCENT:
            alerts.append(
                CostAlert(
                    kind="near_budget",
                    level="warning",
                    scope="project",
                    message=(
                        f"项目预算执行率 {base.execution_rate}%，已接近预算上限，"
                        f"剩余 {base.remaining_budget}"
                    ),
                    execution_rate=base.execution_rate,
                ),
            )
        for subject_row in analysis.by_subject:
            # 未编制科目预算（预算为 0）的科目不参与科目超支判定，避免把"未编预算"误报为超支
            if subject_row.budget_amount > ZERO and subject_row.over_budget:
                alerts.append(
                    CostAlert(
                        kind="subject_over_budget",
                        level="danger",
                        scope="subject",
                        target_id=subject_row.subject_id,
                        message=(
                            f"科目 {subject_row.subject_code} 超科目预算（"
                            f"{subject_row.subject_name}）："
                            f"已确认支出 {subject_row.confirmed_amount} > "
                            f"科目预算 {subject_row.budget_amount}"
                        ),
                    ),
                )
        for contract_row in analysis.by_contract:
            if contract_row.over_contract:
                alerts.append(
                    CostAlert(
                        kind="contract_overrun",
                        level="danger",
                        scope="contract",
                        target_id=contract_row.contract_id,
                        message=(
                            f"合同 {contract_row.contract_code} {contract_row.contract_name} "
                            f"累计已确认支出 {contract_row.confirmed_amount} "
                            f"超过合同当前金额 {contract_row.current_amount}"
                        ),
                    ),
                )
        return AlertReport(project_id=project_id, alerts=alerts)
