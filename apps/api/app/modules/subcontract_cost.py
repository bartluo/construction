"""分包已登记支付转专业分包费成本草稿（P1-INTEGRATION-041）。

把已经登记支付的付款申请（``app.modules.subcontract.SubcontractPayment``）显式转换为
可追溯的专业分包费成本支出草稿（``app.modules.cost.Expense``）。转换必须由用户显式
发起，只追加转换关联记录，**不修改**付款申请、计量、合同等分包原始数据。

业务口径（与代码一致，可直接对照）：

* 状态准入：只允许 ``paid`` 的付款申请转换；``draft`` / ``submitted`` / ``approved`` /
  ``rejected`` / ``voided`` 一律拒绝。分包模块的 ``paid`` 只是系统内部登记支付状态，
  不代表银行实际到账，也不代表银行流水已核验。
* 日期准入：必须有有效的 ``paid_at``；``spent_on = paid_at.date()``，缺失即拒绝，
  不回退使用申请日期或当前日期。
* 金额口径：成本草稿金额 = 付款登记支付净额 ``net_amount``（两位小数，ROUND_HALF_UP）；
  ``amount`` 与各项扣款只作为来源快照保留，**不重复计入**成本；
  不使用合同金额、累计计量金额或确认计量金额代替实际登记支付金额。
* 科目口径：只关联项目现有启用的专业分包费科目（``subject_type == "subcontract"``），
  按 (层级, 科目编码) 取第一条；不存在或已停用时明确失败，绝不新建科目，
  也绝不回退到劳务分包费 ``labor_service``、其他费用 ``other`` 等科目。
* 状态口径：生成的成本支出固定为 ``draft``；本模块不确认支出、不生成银行支付、
  不登记付款、不写 WBS 分摊。

幂等与并发：

* 同一付款申请只允许成功转换一次（付款唯一约束）。
* 同一 ``request_id`` 重放返回原转换结果；同 ``request_id`` 参数不同则拒绝。
* 不同 ``request_id`` 并发转换同一付款，最多产生一条成本支出。
* 唯一性判断、成本支出创建、关联记录追加在同一个 ``RLock`` 临界区内完成；
  关联追加失败时回滚（删除）本次刚创建的成本支出，不留下孤立成本记录。
  这是**补偿回滚**而非数据库事务原子性，由故障注入测试证明。

来源快照与变更检测：

* 转换时保存付款、合同、分包单位、期间、金额、扣款、计量关联等不可变快照，
  并计算来源指纹 ``source_fingerprint``。
* 查询时重新读取当前付款并重算指纹，不一致即标记 ``source_changed``，
  返回明确的业务冲突原因，但**不修改**已生成的成本支出、不删除历史转换记录，
  也不允许再次转换同一付款；差异须通过成本模块现有更正流程处理。

边界：数据仅保存在进程内存，服务重启即丢失；不连接数据库、不含 ORM 或迁移。
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal
from threading import RLock
from typing import Literal, Protocol
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_serializer

from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError
from app.modules.cost import CENT, CostRepository, CostSubject, ExpenseInput
from app.modules.projects import ProjectRepository
from app.modules.subcontract import (
    PaymentStatus,
    SubcontractContract,
    SubcontractParty,
    SubcontractPayment,
    SubcontractRepository,
)

CONVERTIBLE_PAYMENT_STATUS = "paid"
PAYMENT_STATUS_LABELS: dict[str, str] = {
    "draft": "草稿",
    "submitted": "已提交",
    "approved": "已批准",
    "paid": "已登记支付",
    "rejected": "已拒绝",
    "voided": "已作废",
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

REASON_NOT_PAID = "付款状态为{status}，只有已登记支付（paid）的付款可以转换专业分包费成本"
REASON_PAID_AT_MISSING = "付款缺少有效登记支付日期 paid_at，不能确定成本归属日期，拒绝转换"
REASON_NET_NOT_POSITIVE = "付款登记支付净额必须大于 0 才能转换专业分包费成本"
REASON_CONTRACT_MISSING = "付款对应的分包合同不存在，不能转换"
REASON_PARTY_MISSING = "付款对应的分包单位记录不存在，不能转换"
REASON_ALREADY_CONVERTED = "该付款已转换为专业分包费成本支出，不能重复转换"
REASON_SOURCE_CHANGED = (
    "付款来源在转换后已被修改或撤销，来源快照与当前付款不一致；"
    "已生成的成本支出不会被自动改写，请通过成本更正流程处理差异"
)
REASON_ALREADY_CONVERTED_AFTER_CHANGE = (
    "该付款已转换且来源已变更，不能再次转换；请通过成本更正流程处理差异"
)
REASON_NO_SUBCONTRACT_SUBJECT = (
    "项目尚未配置专业分包费科目（subject_type=subcontract），无法转换；"
    "本功能不会新建科目，也不会改用劳务分包费或其他科目"
)
REASON_INACTIVE_SUBJECT = "项目专业分包费科目已停用，不能登记支出"

AMOUNT_RULE = (
    "专业分包费成本草稿金额 = 付款登记支付净额 net_amount；申请金额 amount 与"
    "质保金/保证金/预付款/其他扣款仅保留来源快照，不重复计入成本"
)
DATE_RULE = "成本归属日期 spent_on = 付款登记支付日期 paid_at 的自然日 paid_at.date()"
BOUNDARY = (
    "分包模块的 paid 仅为系统内部登记支付状态，不代表银行实际到账或银行流水已核验；"
    "转换只生成成本支出草稿（draft），不自动确认成本、不生成银行支付或到账凭证、"
    "不写 WBS 分摊；付款、计量、合同原始记录不被修改。"
)

# 参与来源指纹的付款字段：状态、金额、扣款、支付日期与引用、计量关联、期间
_FINGERPRINT_FIELDS: tuple[str, ...] = (
    "contract_id",
    "term_name",
    "amount",
    "retention_deduction",
    "bond_deduction",
    "advance_deduction",
    "other_deduction",
    "net_amount",
    "status",
    "paid_at",
    "payment_reference",
    "measurement_ids",
)


def _money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def _parse_paid_on(paid_at: datetime) -> date:
    """登记支付日期的自然日：成本归属日期只由 paid_at 决定。"""
    return paid_at.date()


# 参与来源指纹的合同 / 分包单位字段：只覆盖影响成本事实归属与展示的关键项，
# 备注、更新时间等无关字段不纳入，避免无意义的来源变更告警。
_CONTRACT_FINGERPRINT_FIELDS: tuple[str, ...] = ("id", "code", "name", "party_id")
_PARTY_FINGERPRINT_FIELDS: tuple[str, ...] = ("id", "code", "name")


def _normalize(value: object) -> object:
    if isinstance(value, Decimal):
        return str(_money(value))
    if isinstance(value, datetime):
        return value.isoformat()
    return value


def source_fingerprint(
    payment: SubcontractPayment,
    contract: SubcontractContract | None = None,
    party: SubcontractParty | None = None,
) -> str:
    """来源指纹：覆盖付款、合同、分包单位三处影响成本事实的关键字段。

    付款、合同、分包单位必须在同一时点读取后一起传入；任一对象不存在时对应分组为
    ``null``，因此“来源被删除”同样会改变指纹。金额按分规范化。
    """
    payload: dict[str, object] = {
        "payment": {name: _normalize(getattr(payment, name)) for name in _FINGERPRINT_FIELDS},
        "contract": (
            None
            if contract is None
            else {
                name: _normalize(getattr(contract, name))
                for name in _CONTRACT_FINGERPRINT_FIELDS
            }
        ),
        "party": (
            None
            if party is None
            else {name: _normalize(getattr(party, name)) for name in _PARTY_FINGERPRINT_FIELDS}
        ),
    }
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# 入参与记录
# ---------------------------------------------------------------------------


class SubcontractCostConversionInput(BaseModel):
    """单条付款转换入参：只接受付款 ID、操作幂等 ID 与备注。

    金额、成本科目、成本日期全部由后端按来源记录读取计算，不接受前端指定。
    """

    model_config = ConfigDict(extra="forbid")

    payment_id: str = Field(min_length=1, max_length=64)
    request_id: str = Field(min_length=1, max_length=64)
    note: str = Field(default="", max_length=500)


class SubcontractCostConversionRecord(BaseModel):
    """一次付款转专业分包费成本操作的不可变关联快照。"""

    model_config = ConfigDict(extra="forbid")

    id: str
    project_id: str
    request_id: str
    payment_id: str
    payment_code: str
    payment_status: PaymentStatus
    contract_id: str
    contract_code: str
    contract_name: str
    party_id: str
    party_name: str
    term_name: str = ""
    amount: Decimal = Decimal("0.00")
    retention_deduction: Decimal = Decimal("0.00")
    bond_deduction: Decimal = Decimal("0.00")
    advance_deduction: Decimal = Decimal("0.00")
    other_deduction: Decimal = Decimal("0.00")
    net_amount: Decimal = Decimal("0.00")
    paid_at: datetime
    payment_reference: str = ""
    measurement_ids: list[str] = Field(default_factory=list)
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

    @field_serializer(
        "amount",
        "retention_deduction",
        "bond_deduction",
        "advance_deduction",
        "other_deduction",
        "net_amount",
        when_used="json",
    )
    def _ser_money(self, value: Decimal) -> str:
        return str(_money(value))


class SubcontractCostConversionResult(BaseModel):
    record: SubcontractCostConversionRecord
    idempotent_replay: bool = False


class SubcontractCostPreviewRow(BaseModel):
    """转换预览行：一条分包付款的当前转换状态。"""

    payment_id: str
    payment_code: str
    contract_id: str
    contract_code: str = ""
    contract_name: str = ""
    party_name: str = ""
    term_name: str = ""
    payment_amount: Decimal = Decimal("0.00")
    retention_deduction: Decimal = Decimal("0.00")
    bond_deduction: Decimal = Decimal("0.00")
    advance_deduction: Decimal = Decimal("0.00")
    other_deduction: Decimal = Decimal("0.00")
    deduction_total: Decimal = Decimal("0.00")
    net_amount: Decimal = Decimal("0.00")
    payment_status: str
    payment_status_label: str
    paid_at: datetime | None = None
    spent_on: date | None = None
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
    converted_at: datetime | None = None

    @field_serializer(
        "payment_amount",
        "retention_deduction",
        "bond_deduction",
        "advance_deduction",
        "other_deduction",
        "deduction_total",
        "net_amount",
        "expected_expense_amount",
        when_used="json",
    )
    def _ser_money(self, value: Decimal) -> str:
        return str(_money(value))


class SubcontractCostConversionSummary(BaseModel):
    rows: list[SubcontractCostPreviewRow]
    convertible_count: int = 0
    converted_count: int = 0
    source_changed_count: int = 0
    not_convertible_count: int = 0
    convertible_amount: Decimal = Decimal("0.00")
    subcontract_subject_id: str | None = None
    subcontract_subject_code: str | None = None
    subcontract_subject_name: str | None = None
    subcontract_subject_missing_reason: str = ""
    amount_rule: str = AMOUNT_RULE
    date_rule: str = DATE_RULE
    boundary: str = BOUNDARY

    @field_serializer("convertible_amount", when_used="json")
    def _ser_amount(self, value: Decimal) -> str:
        return str(_money(value))


# ---------------------------------------------------------------------------
# 仓储
# ---------------------------------------------------------------------------


class SubcontractCostConversionRepository(Protocol):
    def convert(
        self, project_id: str, data: SubcontractCostConversionInput
    ) -> SubcontractCostConversionResult: ...
    def list_conversions(self, project_id: str) -> list[SubcontractCostConversionRecord]: ...
    def get_by_payment(
        self, project_id: str, payment_id: str
    ) -> SubcontractCostConversionRecord | None: ...


class InMemorySubcontractCostConversionRepository:
    """进程内转换关联仓储：分包付款与成本跨仓储读取全部在自身锁内完成。

    调用链固定为 项目 → 分包付款 → 成本科目/支出，不反向调用成本或分包仓储的写接口，
    避免与上游仓储形成锁环。
    """

    def __init__(
        self,
        *,
        projects: ProjectRepository,
        subcontracts: SubcontractRepository,
        costs: CostRepository,
    ) -> None:
        self._projects = projects
        self._subcontracts = subcontracts
        self._costs = costs
        self._records: dict[str, list[SubcontractCostConversionRecord]] = {}
        self._request_fingerprints: dict[str, dict[str, tuple[str, str]]] = {}
        self._lock = RLock()

    def _bucket(self, project_id: str) -> list[SubcontractCostConversionRecord]:
        return self._records.setdefault(project_id, [])

    @staticmethod
    def _fingerprint(data: SubcontractCostConversionInput) -> tuple[str, str]:
        return (data.payment_id, data.note)

    def _replay_if_matching(
        self, project_id: str, data: SubcontractCostConversionInput
    ) -> SubcontractCostConversionResult | None:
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
        return SubcontractCostConversionResult(
            record=self._view(project_id, existing), idempotent_replay=True
        )

    def convert(
        self, project_id: str, data: SubcontractCostConversionInput
    ) -> SubcontractCostConversionResult:
        """唯一性判断、成本支出创建与关联追加在同一锁内完成。"""
        self._projects.get(project_id)
        with self._lock:
            replay = self._replay_if_matching(project_id, data)
            if replay is not None:
                return replay
            payment = self._payment_or_404(project_id, data.payment_id)
            existing = self._find_by_payment(project_id, payment.id)
            if existing is not None:
                if self._current_fingerprint(project_id, payment) != existing.source_fingerprint:
                    raise ConflictError(REASON_ALREADY_CONVERTED_AFTER_CHANGE)
                raise ConflictError(REASON_ALREADY_CONVERTED)
            contract, party = self._links(project_id, payment)
            reason = _rejection_reason(payment, contract, party)
            if reason:
                raise BusinessRuleError(reason)
            # 科目缺失或停用时由 _subcontract_subject 抛出明确原因，不新建也不改用其他科目
            subject = self._subcontract_subject(project_id)
            assert payment.paid_at is not None
            spent_on = _parse_paid_on(payment.paid_at)
            fingerprint = source_fingerprint(payment, contract, party)
            expense = self._costs.create_expense(
                project_id,
                ExpenseInput(
                    subject_id=subject.id,
                    name=f"专业分包费-{party.name}-{payment.term_name or '付款'}",
                    amount=_money(payment.net_amount),
                    spent_on=spent_on,
                    payee=party.name,
                    description=(
                        f"由分包付款 {payment.code} 转换的专业分包费成本草稿；"
                        f"合同 {contract.code} {contract.name}，分包单位 {party.name}；"
                        "登记支付不代表银行实际到账，草稿确认后才计入已确认实际支出"
                    ),
                    status="draft",
                ),
            )
            record = SubcontractCostConversionRecord(
                id=uuid4().hex,
                project_id=project_id,
                request_id=data.request_id,
                payment_id=payment.id,
                payment_code=payment.code,
                payment_status=payment.status,
                contract_id=contract.id,
                contract_code=contract.code,
                contract_name=contract.name,
                party_id=party.id,
                party_name=party.name,
                term_name=payment.term_name,
                amount=_money(payment.amount),
                retention_deduction=_money(payment.retention_deduction),
                bond_deduction=_money(payment.bond_deduction),
                advance_deduction=_money(payment.advance_deduction),
                other_deduction=_money(payment.other_deduction),
                net_amount=expense.amount,
                paid_at=payment.paid_at,
                payment_reference=payment.payment_reference,
                measurement_ids=list(payment.measurement_ids),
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
            return SubcontractCostConversionResult(record=self._view(project_id, record))

    def list_conversions(self, project_id: str) -> list[SubcontractCostConversionRecord]:
        self._projects.get(project_id)
        with self._lock:
            items = list(self._bucket(project_id))
            return [self._view(project_id, item) for item in reversed(items)]

    def get_by_payment(
        self, project_id: str, payment_id: str
    ) -> SubcontractCostConversionRecord | None:
        self._projects.get(project_id)
        with self._lock:
            item = self._find_by_payment(project_id, payment_id)
            return None if item is None else self._view(project_id, item)

    def _find_by_payment(
        self, project_id: str, payment_id: str
    ) -> SubcontractCostConversionRecord | None:
        return next(
            (row for row in self._bucket(project_id) if row.payment_id == payment_id), None
        )

    def _view(
        self, project_id: str, record: SubcontractCostConversionRecord
    ) -> SubcontractCostConversionRecord:
        """当前快照 + 来源变更标记；不修改历史快照，也不修改成本支出。"""
        current = next(
            (
                item
                for item in self._subcontracts.list_payments(project_id)
                if item.id == record.payment_id
            ),
            None,
        )
        changed = (
            current is None
            or self._current_fingerprint(project_id, current) != record.source_fingerprint
        )
        return record.model_copy(update={"source_changed": changed}, deep=True)

    def _current_fingerprint(
        self, project_id: str, payment: SubcontractPayment
    ) -> str:
        """重新读取当前合同与分包单位后重算指纹；合同/分包单位缺失时对应分组为 null。"""
        contracts = {item.id: item for item in self._subcontracts.list_contracts(project_id)}
        contract = contracts.get(payment.contract_id)
        party = None
        if contract is not None:
            party = next(
                (
                    item
                    for item in self._subcontracts.list_parties(project_id)
                    if item.id == contract.party_id
                ),
                None,
            )
        return source_fingerprint(payment, contract, party)

    def _payment_or_404(self, project_id: str, payment_id: str) -> SubcontractPayment:
        payment = next(
            (
                item
                for item in self._subcontracts.list_payments(project_id)
                if item.id == payment_id
            ),
            None,
        )
        if payment is None:
            raise NotFoundError("付款申请不存在")
        return payment

    def _links(
        self, project_id: str, payment: SubcontractPayment
    ) -> tuple[SubcontractContract, SubcontractParty]:
        """付款对应的合同与分包单位：必须存在且同属当前项目。"""
        contract = next(
            (
                item
                for item in self._subcontracts.list_contracts(project_id)
                if item.id == payment.contract_id
            ),
            None,
        )
        if contract is None:
            raise NotFoundError(REASON_CONTRACT_MISSING)
        party = next(
            (
                item
                for item in self._subcontracts.list_parties(project_id)
                if item.id == contract.party_id
            ),
            None,
        )
        if party is None:
            raise NotFoundError(REASON_PARTY_MISSING)
        return contract, party

    def _subcontract_subject(self, project_id: str) -> CostSubject:
        """只取项目现有启用的专业分包费科目；不存在或停用时明确失败。"""
        subjects = self._costs.list_subjects(project_id, include_inactive=True)
        matches = [item for item in subjects if item.subject_type == "subcontract"]
        if not matches:
            raise BusinessRuleError(REASON_NO_SUBCONTRACT_SUBJECT)
        active = sorted(
            (item for item in matches if item.is_active), key=lambda item: (item.level, item.code)
        )
        if not active:
            raise BusinessRuleError(REASON_INACTIVE_SUBJECT)
        return active[0]


def _rejection_reason(
    payment: SubcontractPayment,
    contract: SubcontractContract | None,
    party: SubcontractParty | None,
) -> str:
    """来源侧准入校验：返回空串表示来源本身允许转换，否则返回明确原因。

    专业分包费科目是否存在、是否启用由调用方单独判断，以便区分“尚未配置”与“已停用”。
    """
    if payment.status != CONVERTIBLE_PAYMENT_STATUS:
        return REASON_NOT_PAID.format(
            status=PAYMENT_STATUS_LABELS.get(payment.status, payment.status)
        )
    if payment.paid_at is None:
        return REASON_PAID_AT_MISSING
    if _money(payment.net_amount) <= Decimal("0.00"):
        return REASON_NET_NOT_POSITIVE
    if contract is None:
        return REASON_CONTRACT_MISSING
    if party is None:
        return REASON_PARTY_MISSING
    return ""


# ---------------------------------------------------------------------------
# 查询服务
# ---------------------------------------------------------------------------


class SubcontractCostService:
    """转换预览与汇总查询；全部只读，不写付款台账、不确认成本支出。"""

    def __init__(
        self,
        *,
        projects: ProjectRepository,
        subcontracts: SubcontractRepository,
        costs: CostRepository,
        conversions: InMemorySubcontractCostConversionRepository,
    ) -> None:
        self._projects = projects
        self._subcontracts = subcontracts
        self._costs = costs
        self._conversions = conversions

    def preview(
        self, project_id: str, *, contract_id: str | None = None
    ) -> SubcontractCostConversionSummary:
        self._projects.get(project_id)
        subjects = self._costs.list_subjects(project_id, include_inactive=True)
        matches = sorted(
            (item for item in subjects if item.subject_type == "subcontract"),
            key=lambda item: (item.level, item.code),
        )
        subject = next((item for item in matches if item.is_active), None)
        contracts = {item.id: item for item in self._subcontracts.list_contracts(project_id)}
        parties = {item.id: item for item in self._subcontracts.list_parties(project_id)}
        payments = self._subcontracts.list_payments(project_id, contract_id=contract_id)
        converted = {
            item.payment_id: item for item in self._conversions.list_conversions(project_id)
        }
        rows = [
            self._row(
                payment,
                contracts.get(payment.contract_id),
                parties,
                converted,
                subject,
                matches,
            )
            for payment in payments
        ]
        rows.sort(key=lambda row: row.payment_code, reverse=True)
        return SubcontractCostConversionSummary(
            rows=rows,
            convertible_count=sum(1 for row in rows if row.status == "convertible"),
            converted_count=sum(1 for row in rows if row.converted),
            source_changed_count=sum(1 for row in rows if row.source_changed),
            not_convertible_count=sum(1 for row in rows if row.status == "not_convertible"),
            convertible_amount=_money(
                sum(
                    (row.expected_expense_amount for row in rows if row.status == "convertible"),
                    Decimal("0.00"),
                )
            ),
            subcontract_subject_id=subject.id if subject else None,
            subcontract_subject_code=subject.code if subject else None,
            subcontract_subject_name=subject.name if subject else None,
            subcontract_subject_missing_reason="" if subject else (
                REASON_INACTIVE_SUBJECT if matches else REASON_NO_SUBCONTRACT_SUBJECT
            ),
        )

    def _row(
        self,
        payment: SubcontractPayment,
        contract: SubcontractContract | None,
        parties: dict[str, SubcontractParty],
        converted: dict[str, SubcontractCostConversionRecord],
        subject: CostSubject | None,
        subcontract_subjects: list[CostSubject],
    ) -> SubcontractCostPreviewRow:
        party = parties.get(contract.party_id) if contract else None
        conversion = converted.get(payment.id)
        deduction_total = _money(
            payment.retention_deduction
            + payment.bond_deduction
            + payment.advance_deduction
            + payment.other_deduction
        )
        base = SubcontractCostPreviewRow(
            payment_id=payment.id,
            payment_code=payment.code,
            contract_id=payment.contract_id,
            contract_code=contract.code if contract else "",
            contract_name=contract.name if contract else "",
            party_name=party.name if party else "",
            term_name=payment.term_name,
            payment_amount=_money(payment.amount),
            retention_deduction=_money(payment.retention_deduction),
            bond_deduction=_money(payment.bond_deduction),
            advance_deduction=_money(payment.advance_deduction),
            other_deduction=_money(payment.other_deduction),
            deduction_total=deduction_total,
            net_amount=_money(payment.net_amount),
            payment_status=payment.status,
            payment_status_label=PAYMENT_STATUS_LABELS.get(payment.status, payment.status),
            paid_at=payment.paid_at,
            spent_on=None if payment.paid_at is None else _parse_paid_on(payment.paid_at),
            status="not_convertible",
            status_label=CONVERT_STATUS_LABELS["not_convertible"],
            convertible=False,
            converted=False,
        )
        if conversion is not None:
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
                    "expected_expense_amount": conversion.net_amount,
                    "conversion_id": conversion.id,
                    "expense_id": conversion.expense_id,
                    "expense_code": conversion.expense_code,
                    "expense_status": self._expense_status(conversion),
                    "subject_id": conversion.subject_id,
                    "subject_code": conversion.subject_code,
                    "subject_name": conversion.subject_name,
                    "spent_on": conversion.spent_on,
                    "converted_at": conversion.created_at,
                }
            )
        reason = _rejection_reason(payment, contract, party)
        if not reason and subject is None:
            # 专业分包费科目存在但已停用时给出停用原因，不误报“尚未配置”
            reason = (
                REASON_INACTIVE_SUBJECT if subcontract_subjects else REASON_NO_SUBCONTRACT_SUBJECT
            )
        if reason:
            return base.model_copy(update={"reason": reason})
        assert subject is not None
        return base.model_copy(
            update={
                "status": "convertible",
                "status_label": CONVERT_STATUS_LABELS["convertible"],
                "convertible": True,
                "expected_expense_amount": _money(payment.net_amount),
                "subject_id": subject.id,
                "subject_code": subject.code,
                "subject_name": subject.name,
            }
        )

    def _expense_status(self, conversion: SubcontractCostConversionRecord) -> str | None:
        try:
            return self._costs.get_expense(
                conversion.project_id, conversion.expense_id
            ).status
        except NotFoundError:
            return None
