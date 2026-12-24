"""劳务工资台账与人工费成本联动（P1-INTEGRATION-020）。

把已经审核确认的工资台账（``app.modules.labor.Wage``）转换为可追溯的人工费成本
支出草稿（``app.modules.cost.Expense``）。转换必须由用户显式发起，只追加转换关联
记录，不修改工资原始台账。

业务口径（与代码一致，可直接对照）：

* 状态准入：只允许 ``confirmed`` / ``pending_payment`` / ``paid`` 的工资记录转换；
  ``draft`` / ``pending_confirm`` / ``cancelled`` 一律拒绝。
* 金额口径：人工费成本金额 = 工资记录 ``gross_amount``（应发 = 基础 + 加班 + 奖金，
  已在劳务模块四舍五入到分），**不使用** ``net_amount``（实发 = 应发 − 扣款）。
* 日期口径：``spent_on`` = 工资月份最后一个自然日（如 ``2026-02`` → ``2026-02-28``，
  闰年 ``2024-02`` → ``2024-02-29``）。项目内没有其他工资月份转成本的日期规则，
  故统一采用月末归属日，避免跨月归属歧义。
* 科目口径：只关联项目现有人工费科目（``subject_type == "labor"`` 且启用），
  按 (层级, 科目编码) 取第一条；不存在或已停用时明确失败，绝不新建科目，
  也绝不回退到劳务分包费等其他科目。
* 状态口径：生成的成本支出固定为 ``draft``；本模块不确认支出、不生成付款或支付记录、
  不写 WBS 分摊、不按人数或考勤折算任何金额。

幂等与并发：

* 同一工资记录只允许成功转换一次（工资记录唯一约束）。
* 同一 ``request_id`` 重放返回原转换结果；同 ``request_id`` 参数不同则拒绝。
* 唯一性判断、成本支出创建、关联记录追加在同一个 ``RLock`` 临界区内完成；
  任一步失败回滚已写入的成本支出，不留下半条关联或重复支出。

来源快照与修正检测：

* 转换时保存工资月份、人员、班组、劳务公司、``gross_amount``、工资状态等快照，
  并计算来源指纹 ``source_fingerprint``。
* 查询时按工资记录当前状态重新计算指纹，不一致即标记 ``source_changed``，
  返回明确的业务冲突原因，但**不修改**已生成的成本支出与历史快照。

边界：数据仅保存在进程内存，服务重启即丢失；不连接任何数据库、不含 ORM 或迁移。
"""

from __future__ import annotations

import calendar
import hashlib
import json
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal
from threading import RLock
from typing import Literal, Protocol
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError
from app.modules.cost import CENT, CostRepository, CostSubject, ExpenseInput
from app.modules.labor import LaborRepository, Wage
from app.modules.projects import ProjectRepository

CONVERTIBLE_WAGE_STATUSES: tuple[str, ...] = ("confirmed", "pending_payment", "paid")
WAGE_STATUS_LABELS: dict[str, str] = {
    "draft": "草稿",
    "pending_confirm": "待确认",
    "confirmed": "已确认",
    "pending_payment": "待支付",
    "paid": "已支付",
    "cancelled": "已取消",
}
CONVERT_STATUS_LABELS: dict[str, str] = {
    "convertible": "可转换",
    "already_converted": "已转换",
    "source_changed": "来源已变更",
    "not_convertible": "不可转换",
}

ConversionStatus = Literal[
    "convertible", "already_converted", "source_changed", "not_convertible"
]

REASON_NOT_CONVERTIBLE = "工资状态为{status}，只有已确认、待支付或已支付的工资可以转换人工费成本"
REASON_ALREADY_CONVERTED = "该工资记录已转换为人工费成本支出，不能重复转换"
REASON_SOURCE_CHANGED = (
    "工资记录在转换后已被修正，来源快照与当前工资不一致；"
    "已生成的成本支出不会被自动改写，请通过成本更正流程处理差异"
)
REASON_ALREADY_CONVERTED_AFTER_CHANGE = (
    "该工资记录已转换且来源已变更，不能再次转换；请通过成本更正流程处理差异"
)
REASON_NO_LABOR_SUBJECT = (
    "项目不存在启用的劳务人工费科目（subject_type=labor），无法转换；"
    "本功能不会新建科目，也不会改用其他科目"
)
REASON_INACTIVE_SUBJECT = "项目人工费科目已停用，不能登记支出"

DATE_RULE = (
    "成本归属日期 spent_on = 工资月份最后一个自然日（如 2026-02 → 2026-02-28，"
    "闰年 2024-02 → 2024-02-29）"
)
AMOUNT_RULE = "人工费成本金额 = 工资应发金额 gross_amount，不使用实发金额 net_amount"
BOUNDARY = (
    "转换只生成成本支出草稿（draft），不自动确认支出、不生成付款或支付记录、"
    "不写 WBS 分摊金额、不按人数或考勤数量折算成本；工资原始记录不被修改。"
)

# 参与来源指纹的工资字段：金额、月份、人员、班组、劳务公司
_FINGERPRINT_FIELDS: tuple[str, ...] = (
    "month",
    "person_id",
    "person_name",
    "company_id",
    "company_name",
    "team_id",
    "team_name",
    "gross_amount",
    "status",
)


def month_last_day(month: str) -> date:
    """工资月份（YYYY-MM）最后一个自然日；格式非法直接拒绝。"""
    try:
        year_text, month_text = month.split("-")
        year, month_no = int(year_text), int(month_text)
    except (ValueError, AttributeError) as exc:
        raise BusinessRuleError("工资月份格式应为 YYYY-MM", details=[{"field": "month"}]) from exc
    if len(year_text) != 4 or len(month_text) != 2 or not 1 <= month_no <= 12:
        raise BusinessRuleError("工资月份格式应为 YYYY-MM", details=[{"field": "month"}])
    return date(year, month_no, calendar.monthrange(year, month_no)[1])


def source_fingerprint(wage: Wage) -> str:
    """工资来源指纹：只覆盖影响人工成本事实的关键字段，金额按分规范化。"""
    payload = {
        name: (str(getattr(wage, name)) if name == "gross_amount" else getattr(wage, name))
        for name in _FINGERPRINT_FIELDS
    }
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# 入参与记录
# ---------------------------------------------------------------------------


class LaborCostConversionInput(BaseModel):
    """单条工资转换入参：只接受显式工资记录 ID 与操作幂等 ID。"""

    model_config = ConfigDict(extra="forbid")

    wage_id: str = Field(min_length=1, max_length=64)
    request_id: str = Field(min_length=1, max_length=64)
    note: str = Field(default="", max_length=500)


class LaborCostConversionRecord(BaseModel):
    """一次工资转人工费成本操作的不可变关联快照。"""

    model_config = ConfigDict(extra="forbid")

    id: str
    project_id: str
    request_id: str
    wage_id: str
    wage_code: str
    wage_month: str
    wage_status: str
    person_id: str
    person_code: str
    person_name: str
    company_id: str | None = None
    company_name: str = ""
    team_id: str | None = None
    team_name: str = ""
    gross_amount: Decimal
    net_amount_snapshot: Decimal
    deduction_snapshot: Decimal
    spent_on: date
    expense_id: str
    expense_code: str
    expense_status: str
    subject_id: str
    subject_code: str
    subject_name: str
    source_fingerprint: str
    source_changed: bool = False
    note: str = ""
    created_at: datetime


class ConversionResult(BaseModel):
    record: LaborCostConversionRecord
    idempotent_replay: bool = False


class LaborCostPreviewRow(BaseModel):
    """转换预览行：不含身份证号、手机号等敏感信息。"""

    wage_id: str
    wage_code: str
    person_id: str
    person_code: str = ""
    person_name: str
    company_id: str | None = None
    company_name: str = ""
    team_id: str | None = None
    team_name: str = ""
    wage_month: str
    wage_status: str
    wage_status_label: str
    gross_amount: Decimal
    net_amount: Decimal
    deduction: Decimal
    status: ConversionStatus
    status_label: str
    convertible: bool
    converted: bool
    source_changed: bool = False
    reason: str = ""
    expected_expense_amount: Decimal = Decimal("0.00")
    conversion_id: str | None = None
    expense_id: str | None = None
    expense_code: str | None = None
    expense_status: str | None = None
    subject_id: str | None = None
    subject_code: str | None = None
    subject_name: str | None = None
    spent_on: date
    converted_at: datetime | None = None


class LaborCostConversionSummary(BaseModel):
    rows: list[LaborCostPreviewRow]
    convertible_count: int = 0
    converted_count: int = 0
    source_changed_count: int = 0
    not_convertible_count: int = 0
    convertible_amount: Decimal = Decimal("0.00")
    labor_subject_id: str | None = None
    labor_subject_code: str | None = None
    labor_subject_name: str | None = None
    labor_subject_missing_reason: str = ""
    amount_rule: str = AMOUNT_RULE
    date_rule: str = DATE_RULE
    boundary: str = BOUNDARY


# ---------------------------------------------------------------------------
# 仓储
# ---------------------------------------------------------------------------


class LaborCostConversionRepository(Protocol):
    def convert(self, project_id: str, data: LaborCostConversionInput) -> ConversionResult: ...
    def list_conversions(self, project_id: str) -> list[LaborCostConversionRecord]: ...
    def get_by_wage(self, project_id: str, wage_id: str) -> LaborCostConversionRecord | None: ...


class InMemoryLaborCostConversionRepository:
    """进程内转换关联仓储：工资与成本跨仓储读取全部在自身锁内完成。

    调用链固定为 项目 → 劳务工资 → 成本科目/支出，不反向调用劳务模块，
    避免与劳务仓储形成锁环。
    """

    def __init__(
        self,
        *,
        projects: ProjectRepository,
        labor: LaborRepository,
        costs: CostRepository,
    ) -> None:
        self._projects = projects
        self._labor = labor
        self._costs = costs
        self._records: dict[str, list[LaborCostConversionRecord]] = {}
        self._request_fingerprints: dict[str, dict[str, tuple[str, str]]] = {}
        self._lock = RLock()

    def _bucket(self, project_id: str) -> list[LaborCostConversionRecord]:
        return self._records.setdefault(project_id, [])

    @staticmethod
    def _fingerprint(data: LaborCostConversionInput) -> tuple[str, str]:
        return (data.wage_id, data.note)

    def _replay_if_matching(
        self, project_id: str, data: LaborCostConversionInput
    ) -> ConversionResult | None:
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
            raise BusinessRuleError("request_id 对应的转换记录不可用")
        return ConversionResult(record=self._view(existing), idempotent_replay=True)

    def convert(self, project_id: str, data: LaborCostConversionInput) -> ConversionResult:
        """唯一性判断、成本支出创建与关联追加在同一锁内原子完成。"""
        self._projects.get(project_id)
        with self._lock:
            replay = self._replay_if_matching(project_id, data)
            if replay is not None:
                return replay
            wage = self._wage_or_404(project_id, data.wage_id)
            subject = self._labor_subject(project_id)
            existing = self.get_by_wage(project_id, wage.id)
            if existing is not None:
                if source_fingerprint(wage) != existing.source_fingerprint:
                    raise ConflictError(REASON_ALREADY_CONVERTED_AFTER_CHANGE)
                raise ConflictError(REASON_ALREADY_CONVERTED)
            if wage.status not in CONVERTIBLE_WAGE_STATUSES:
                raise ConflictError(
                    REASON_NOT_CONVERTIBLE.format(
                        status=WAGE_STATUS_LABELS.get(wage.status, wage.status)
                    )
                )
            if wage.gross_amount <= Decimal("0.00"):
                raise BusinessRuleError("应发工资必须大于 0 才能转换人工费成本")
            spent_on = month_last_day(wage.month)
            fingerprint = source_fingerprint(wage)
            expense = self._costs.create_expense(
                project_id,
                ExpenseInput(
                    subject_id=subject.id,
                    name=f"人工费-{wage.person_name}-{wage.month} 工资",
                    amount=wage.gross_amount.quantize(CENT, rounding=ROUND_HALF_UP),
                    spent_on=spent_on,
                    payee=wage.company_name or wage.person_name,
                    description=(
                        f"由工资台账 {wage.code} 转换的人工费成本草稿；"
                        f"工资月份 {wage.month}，人员 {wage.person_name}，"
                        f"班组 {wage.team_name or '未分班组'}；"
                        "草稿不代表付款，确认后才计入已确认实际支出"
                    ),
                    status="draft",
                ),
            )
            record = LaborCostConversionRecord(
                id=uuid4().hex,
                project_id=project_id,
                request_id=data.request_id,
                wage_id=wage.id,
                wage_code=wage.code,
                wage_month=wage.month,
                wage_status=wage.status,
                person_id=wage.person_id,
                person_code=wage.person_code,
                person_name=wage.person_name,
                company_id=wage.company_id,
                company_name=wage.company_name,
                team_id=wage.team_id,
                team_name=wage.team_name,
                gross_amount=expense.amount,
                net_amount_snapshot=wage.net_amount,
                deduction_snapshot=wage.deduction,
                spent_on=spent_on,
                expense_id=expense.id,
                expense_code=expense.code,
                expense_status=expense.status,
                subject_id=subject.id,
                subject_code=subject.code,
                subject_name=subject.name,
                source_fingerprint=fingerprint,
                note=data.note,
                created_at=datetime.now(UTC),
            )
            try:
                self._bucket(project_id).append(record)
                self._request_fingerprints.setdefault(project_id, {})[
                    data.request_id
                ] = self._fingerprint(data)
            except Exception:
                # 关联写入失败时撤销本次刚创建的成本支出，避免留下孤立的成本事实
                self._costs.delete_expense(project_id, expense.id)
                raise
            return ConversionResult(record=self._view(record))

    def list_conversions(self, project_id: str) -> list[LaborCostConversionRecord]:
        with self._lock:
            items = list(self._bucket(project_id))
            return [self._view(item) for item in reversed(items)]

    def get_by_wage(self, project_id: str, wage_id: str) -> LaborCostConversionRecord | None:
        with self._lock:
            item = next(
                (row for row in self._bucket(project_id) if row.wage_id == wage_id), None
            )
            return None if item is None else self._view(item)

    def get_by_expense(
        self, project_id: str, expense_id: str
    ) -> LaborCostConversionRecord | None:
        """按成本支出反查工资转换记录，供下游人工费分摊保留来源追溯。"""
        with self._lock:
            item = next(
                (row for row in self._bucket(project_id) if row.expense_id == expense_id), None
            )
            return None if item is None else self._view(item)

    def _view(self, record: LaborCostConversionRecord) -> LaborCostConversionRecord:
        """当前快照 + 来源变更标记；不修改历史快照，也不修改成本支出。"""
        wage = self._labor.list_wages(record.project_id)
        current = next((item for item in wage if item.id == record.wage_id), None)
        changed = current is None or source_fingerprint(current) != record.source_fingerprint
        return record.model_copy(update={"source_changed": changed}, deep=True)

    def _wage_or_404(self, project_id: str, wage_id: str) -> Wage:
        wage = next(
            (item for item in self._labor.list_wages(project_id) if item.id == wage_id), None
        )
        if wage is None:
            raise NotFoundError("工资记录不存在")
        return wage

    def _labor_subject(self, project_id: str) -> CostSubject:
        """只取项目现有启用的人工费科目；不存在或停用时明确失败，不新建、不改用其他科目。"""
        subjects = self._costs.list_subjects(project_id, include_inactive=True)
        labor = [item for item in subjects if item.subject_type == "labor"]
        if not labor:
            raise BusinessRuleError(REASON_NO_LABOR_SUBJECT)
        active = sorted(
            (item for item in labor if item.is_active), key=lambda item: (item.level, item.code)
        )
        if not active:
            raise BusinessRuleError(REASON_INACTIVE_SUBJECT)
        return active[0]


# ---------------------------------------------------------------------------
# 查询服务
# ---------------------------------------------------------------------------


class LaborCostService:
    """转换预览与汇总查询；全部只读，不写工资台账、不确认成本支出。"""

    def __init__(
        self,
        *,
        projects: ProjectRepository,
        labor: LaborRepository,
        costs: CostRepository,
        conversions: InMemoryLaborCostConversionRepository,
    ) -> None:
        self._projects = projects
        self._labor = labor
        self._costs = costs
        self._conversions = conversions

    def preview(
        self,
        project_id: str,
        *,
        month: str | None = None,
        team_id: str | None = None,
        status: str | None = None,
    ) -> LaborCostConversionSummary:
        self._projects.get(project_id)
        if month is not None:
            month_last_day(month)
        subjects = self._costs.list_subjects(project_id, include_inactive=True)
        labor = sorted(
            (item for item in subjects if item.subject_type == "labor" and item.is_active),
            key=lambda item: (item.level, item.code),
        )
        subject = labor[0] if labor else None
        wages = self._labor.list_wages(
            project_id, month=month, status=status if status else None
        )
        if team_id:
            wages = [item for item in wages if item.team_id == team_id]
        converted = {item.wage_id: item for item in self._conversions.list_conversions(project_id)}
        rows = [self._row(project_id, wage, converted.get(wage.id), subject) for wage in wages]
        rows.sort(key=lambda row: (row.wage_month, row.wage_code), reverse=True)
        return LaborCostConversionSummary(
            rows=rows,
            convertible_count=sum(1 for row in rows if row.status == "convertible"),
            converted_count=sum(1 for row in rows if row.converted),
            source_changed_count=sum(1 for row in rows if row.source_changed),
            not_convertible_count=sum(
                1 for row in rows if row.status == "not_convertible"
            ),
            convertible_amount=sum(
                (row.expected_expense_amount for row in rows if row.status == "convertible"),
                Decimal("0.00"),
            ).quantize(CENT, rounding=ROUND_HALF_UP),
            labor_subject_id=subject.id if subject else None,
            labor_subject_code=subject.code if subject else None,
            labor_subject_name=subject.name if subject else None,
            labor_subject_missing_reason="" if subject else REASON_NO_LABOR_SUBJECT,
        )

    def preview_wage(self, project_id: str, wage_id: str) -> LaborCostPreviewRow:
        summary = self.preview(project_id)
        row = next((item for item in summary.rows if item.wage_id == wage_id), None)
        if row is None:
            raise NotFoundError("工资记录不存在")
        return row

    def _row(
        self,
        project_id: str,
        wage: Wage,
        conversion: LaborCostConversionRecord | None,
        subject: CostSubject | None,
    ) -> LaborCostPreviewRow:
        spent_on = month_last_day(wage.month)
        base = LaborCostPreviewRow(
            wage_id=wage.id,
            wage_code=wage.code,
            person_id=wage.person_id,
            person_code=wage.person_code,
            person_name=wage.person_name,
            company_id=wage.company_id,
            company_name=wage.company_name,
            team_id=wage.team_id,
            team_name=wage.team_name,
            wage_month=wage.month,
            wage_status=wage.status,
            wage_status_label=WAGE_STATUS_LABELS.get(wage.status, wage.status),
            gross_amount=wage.gross_amount,
            net_amount=wage.net_amount,
            deduction=wage.deduction,
            status="not_convertible",
            status_label=CONVERT_STATUS_LABELS["not_convertible"],
            convertible=False,
            converted=False,
            spent_on=spent_on,
        )
        if conversion is not None:
            expense = self._expense_status(project_id, conversion)
            status: ConversionStatus = (
                "source_changed" if conversion.source_changed else "already_converted"
            )
            return base.model_copy(
                update={
                    "status": status,
                    "status_label": CONVERT_STATUS_LABELS[status],
                    "converted": True,
                    "source_changed": conversion.source_changed,
                    "reason": (
                        REASON_SOURCE_CHANGED
                        if conversion.source_changed
                        else REASON_ALREADY_CONVERTED
                    ),
                    "expected_expense_amount": conversion.gross_amount,
                    "conversion_id": conversion.id,
                    "expense_id": conversion.expense_id,
                    "expense_code": conversion.expense_code,
                    "expense_status": expense,
                    "subject_id": conversion.subject_id,
                    "subject_code": conversion.subject_code,
                    "subject_name": conversion.subject_name,
                    "spent_on": conversion.spent_on,
                    "converted_at": conversion.created_at,
                }
            )
        if wage.status not in CONVERTIBLE_WAGE_STATUSES:
            reason = REASON_NOT_CONVERTIBLE.format(
                status=WAGE_STATUS_LABELS.get(wage.status, wage.status)
            )
        elif wage.gross_amount <= Decimal("0.00"):
            reason = "应发工资必须大于 0 才能转换人工费成本"
        elif subject is None:
            reason = REASON_NO_LABOR_SUBJECT
        else:
            return base.model_copy(
                update={
                    "status": "convertible",
                    "status_label": CONVERT_STATUS_LABELS["convertible"],
                    "convertible": True,
                    "expected_expense_amount": wage.gross_amount,
                    "subject_id": subject.id,
                    "subject_code": subject.code,
                    "subject_name": subject.name,
                }
            )
        return base.model_copy(update={"reason": reason})

    def _expense_status(
        self, project_id: str, conversion: LaborCostConversionRecord
    ) -> str | None:
        try:
            return self._costs.get_expense(project_id, conversion.expense_id).status
        except NotFoundError:
            return None
