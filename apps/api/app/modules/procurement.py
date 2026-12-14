"""工程项目采购管理：独立 Repository 接口与内存实现。

覆盖业务链：采购申请 → 供应商 → 询价 → 报价比较 → 采购订单 → 到货登记 → 到货验收 → 采购台账。

数据仅在应用进程存活期间保留，重启即丢失；本模块不连接任何数据库，
不包含 ORM 或迁移，也不构成持久化能力。

金额统一使用 ``Decimal`` 计算与累计，不使用浮点数。自动编号、状态流转与
到货累计等并发敏感操作全部在 Repository 锁内完成，失败时不留下部分写入。
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from threading import RLock
from typing import Any, Literal, Protocol
from uuid import uuid4

from pydantic import BaseModel, Field, ValidationError, model_validator

from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError

SupplierStatus = Literal["active", "disabled"]
RequestStatus = Literal["draft", "submitted", "approved", "rejected", "cancelled"]
InquiryStatus = Literal["draft", "open", "closed", "cancelled"]
QuoteStatus = Literal["draft", "submitted", "revised", "withdrawn"]
OrderStatus = Literal["draft", "issued", "partially_received", "received", "closed", "cancelled"]
ReceiptStatus = Literal["pending", "accepted", "rejected"]
LineResult = Literal["accepted", "rejected", "partial"]

SUPPLIER_STATUS_LABELS: dict[str, str] = {"active": "启用", "disabled": "停用"}
REQUEST_STATUS_LABELS: dict[str, str] = {
    "draft": "草稿",
    "submitted": "已提交",
    "approved": "已批准",
    "rejected": "已驳回",
    "cancelled": "已取消",
}
INQUIRY_STATUS_LABELS: dict[str, str] = {
    "draft": "草稿",
    "open": "询价中",
    "closed": "已结束",
    "cancelled": "已取消",
}
QUOTE_STATUS_LABELS: dict[str, str] = {
    "draft": "草稿",
    "submitted": "已提交",
    "revised": "已修订",
    "withdrawn": "已撤回",
}
ORDER_STATUS_LABELS: dict[str, str] = {
    "draft": "草稿",
    "issued": "已发出",
    "partially_received": "部分到货",
    "received": "已到货",
    "closed": "已关闭",
    "cancelled": "已取消",
}
RECEIPT_STATUS_LABELS: dict[str, str] = {
    "pending": "待验收",
    "accepted": "验收通过",
    "rejected": "验收拒收",
}
LINE_RESULT_LABELS: dict[str, str] = {
    "accepted": "合格",
    "partial": "部分合格",
    "rejected": "不合格",
}

ZERO = Decimal("0.00")
ZERO_QUANTITY = Decimal("0.000")
CENT = Decimal("0.01")

REQUEST_TRANSITIONS: dict[str, set[str]] = {
    "draft": {"submitted", "cancelled"},
    "submitted": {"approved", "rejected", "cancelled"},
    "approved": {"cancelled"},
    "rejected": {"draft", "cancelled"},
    "cancelled": set(),
}
INQUIRY_TRANSITIONS: dict[str, set[str]] = {
    "draft": {"open", "cancelled"},
    "open": {"closed", "cancelled"},
    "closed": set(),
    "cancelled": set(),
}
ORDER_TRANSITIONS: dict[str, set[str]] = {
    "draft": {"issued", "cancelled"},
    "issued": {"closed", "cancelled"},
    "partially_received": {"closed"},
    "received": {"closed"},
    "closed": set(),
    "cancelled": set(),
}

REQUEST_RULE = (
    "采购申请状态：draft → submitted → approved / rejected；approved 仅可取消；"
    "rejected 可退回草稿重新编辑。仅 draft / rejected 可修改明细与关键内容；"
    "状态流转只记录状态与操作时间，不构成真实身份审批或 RBAC 能力。"
)
QUOTE_RULE = (
    "报价按供应商与询价明细逐项对照：总价、分项单价、交货周期、报价有效期。"
    "系统只给出比较结果，不自动认定最低价中标；供应商选择必须由采购订单明确记录。"
)
RECEIPT_RULE = (
    "到货数量累计不得超过订单数量；不合格数量不计入合格到货数量；"
    "累计合格到货等于订单数量且全部批次验收完成时订单才可进入 received。"
)
LEDGER_RULE = (
    "采购订单金额与报价金额均为采购口径，不等于实际成本支出；"
    "采购订单不会自动计入成本模块的已确认支出。"
)


def _money(value: Decimal | str | int | float) -> Decimal:
    """统一保留两位小数（四舍五入），非法值直接抛错，不做静默截断。"""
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


def _quantity(value: Decimal | str | int | float) -> Decimal:
    """数量保留三位小数，满足按米/吨等计量单位的小数需求。"""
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
        raise ValueError("数量格式非法") from exc
    if not amount.is_finite():
        raise ValueError("数量格式非法")
    return amount.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)


def _tax_rate(tax_rate: Decimal | None) -> Decimal:
    """税率按百分比存储；未提供时按 0% 处理。"""
    return ZERO if tax_rate is None else tax_rate


def _tax_inclusive_amount(
    unit_price: Decimal, quantity: Decimal, tax_rate: Decimal | None
) -> Decimal:
    """按不含税单价计算单条明细含税金额，每条明细独立舍入到分。"""
    factor = Decimal("1") + _tax_rate(tax_rate) / Decimal("100")
    return _money(_money(unit_price) * _quantity(quantity) * factor)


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


_MONEY_FIELDS = {"unit_price", "total_amount", "amount"}


class _NormalizedInput(BaseModel):
    """把入参中的金额与数量统一转成 Decimal，避免 float 参与后续累计。"""

    @model_validator(mode="before")
    @classmethod
    def _normalize(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        normalized = dict(data)
        for key, value in data.items():
            if value is None or isinstance(value, (Decimal, dict, list)):
                continue
            if key in _MONEY_FIELDS:
                normalized[key] = _money(value)
            elif key in _QUANTITY_FIELDS:
                normalized[key] = _quantity(value)
        return normalized


_QUANTITY_FIELDS = {"quantity", "accepted_quantity", "rejected_quantity"}


# ---------------- 供应商 ----------------
class SupplierInput(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    credit_code: str = Field(default="", max_length=64)
    contact: str = Field(default="", max_length=100)
    phone: str = Field(default="", max_length=64)
    address: str = Field(default="", max_length=300)
    category: str = Field(default="", max_length=100)
    note: str = Field(default="", max_length=1000)


class SupplierPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    credit_code: str | None = Field(default=None, max_length=64)
    contact: str | None = Field(default=None, max_length=100)
    phone: str | None = Field(default=None, max_length=64)
    address: str | None = Field(default=None, max_length=300)
    category: str | None = Field(default=None, max_length=100)
    note: str | None = Field(default=None, max_length=1000)


class Supplier(BaseModel):
    id: str
    project_id: str
    name: str
    credit_code: str
    contact: str
    phone: str
    address: str
    category: str
    note: str
    status: SupplierStatus
    created_at: datetime
    updated_at: datetime


# ---------------- 采购申请 ----------------
class RequestLineInput(_NormalizedInput):
    name: str = Field(min_length=1, max_length=200)
    specification: str = Field(default="", max_length=200)
    unit: str = Field(min_length=1, max_length=32)
    quantity: Decimal = Field(gt=ZERO)
    required_on: date
    technical_requirement: str = Field(default="", max_length=1000)
    note: str = Field(default="", max_length=1000)


class RequestLine(RequestLineInput):
    id: str
    line_no: int


class RequestInput(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    applicant: str = Field(default="", max_length=100)
    requested_on: date
    remark: str = Field(default="", max_length=1000)
    lines: list[RequestLineInput] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique_lines(self) -> RequestInput:
        keys = [(item.name.strip(), item.unit.strip()) for item in self.lines]
        if len(set(keys)) != len(keys):
            raise ValueError("同一申请中物料名称与单位组合不能重复")
        return self


class RequestPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    applicant: str | None = Field(default=None, max_length=100)
    requested_on: date | None = None
    remark: str | None = Field(default=None, max_length=1000)
    lines: list[RequestLineInput] | None = None


class PurchaseRequest(BaseModel):
    id: str
    project_id: str
    code: str
    title: str
    applicant: str
    requested_on: date
    remark: str
    lines: list[RequestLine]
    status: RequestStatus
    status_events: list[dict[str, str]] = []
    reference_amount: Decimal | None = None
    reference_rule: str = (
        "参考金额来自最近一次已结束询价中各有效报价含税金额的最低值，"
        "仅供参考，不代表中标或承诺金额。"
    )
    created_at: datetime
    updated_at: datetime


class StatusInput(BaseModel):
    action: Literal[
        "submit",
        "approve",
        "reject",
        "cancel",
        "reopen",
        "open",
        "close",
        "issue",
        "confirm_received",
    ]
    comment: str = Field(default="", max_length=500)
    operator: str = Field(default="", max_length=100)


# ---------------- 询价与报价 ----------------
class InquiryInput(BaseModel):
    request_id: str = Field(min_length=1)
    title: str = Field(default="", max_length=200)
    deadline: date
    remark: str = Field(default="", max_length=1000)
    supplier_ids: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique_suppliers(self) -> InquiryInput:
        if len(set(self.supplier_ids)) != len(self.supplier_ids):
            raise ValueError("同一询价不能重复邀请同一供应商")
        return self


class QuoteLineInput(_NormalizedInput):
    request_line_id: str = Field(min_length=1)
    unit_price: Decimal = Field(ge=ZERO)
    quantity: Decimal | None = None
    tax_rate: Decimal | None = Field(default=None, ge=ZERO, le=Decimal("100"))
    delivery_days: int = Field(default=0, ge=0)
    valid_until: date
    note: str = Field(default="", max_length=1000)


class QuoteLine(BaseModel):
    id: str
    line_no: int
    request_line_id: str
    name: str
    specification: str
    unit: str
    quantity: Decimal
    unit_price: Decimal
    tax_rate: Decimal | None = None
    amount: Decimal
    delivery_days: int
    valid_until: date
    note: str


class QuoteRevision(BaseModel):
    revision: int
    total_amount: Decimal
    lines: list[QuoteLine]
    remark: str
    revised_at: datetime


class QuoteInput(BaseModel):
    deadline_override: date | None = None
    delivery_days: int | None = Field(default=None, ge=0)
    valid_until: date | None = None
    remark: str = Field(default="", max_length=1000)
    lines: list[QuoteLineInput] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique_lines(self) -> QuoteInput:
        ids = [item.request_line_id for item in self.lines]
        if len(set(ids)) != len(ids):
            raise ValueError("同一报价中同一询价明细只能报价一次")
        return self


class Quote(BaseModel):
    id: str
    project_id: str
    inquiry_id: str
    supplier_id: str
    supplier_name: str
    revision: int
    total_amount: Decimal
    delivery_days: int
    valid_until: date
    remark: str
    lines: list[QuoteLine]
    status: QuoteStatus
    revisions: list[QuoteRevision] = []
    submitted_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class Inquiry(BaseModel):
    id: str
    project_id: str
    code: str
    request_id: str
    request_code: str
    request_title: str
    title: str
    deadline: date
    remark: str
    supplier_ids: list[str]
    supplier_names: list[str]
    status: InquiryStatus
    status_events: list[dict[str, str]] = []
    created_at: datetime
    updated_at: datetime


class InquiryDetail(Inquiry):
    request: PurchaseRequest
    quotes: list[Quote]


class ComparisonRow(BaseModel):
    request_line_id: str
    line_no: int
    name: str
    specification: str
    unit: str
    quantity: Decimal
    suppliers: list[dict[str, str]]


class ComparisonQuote(BaseModel):
    quote_id: str
    supplier_id: str
    supplier_name: str
    status: QuoteStatus
    revision: int
    total_amount: Decimal
    delivery_days: int
    valid_until: date
    priced_lines: int


class Comparison(BaseModel):
    inquiry_id: str
    inquiry_code: str
    request_id: str
    rows: list[ComparisonRow]
    quotes: list[ComparisonQuote]
    lowest_total_quote_id: str | None = None
    rule: str = QUOTE_RULE


# ---------------- 采购订单 ----------------
class OrderLineInput(BaseModel):
    request_line_id: str = Field(min_length=1)
    quantity: Decimal
    unit_price: Decimal | None = None
    tax_rate: Decimal | None = Field(default=None, ge=ZERO, le=Decimal("100"))
    delivery_days: int = Field(default=0, ge=0)

    @model_validator(mode="before")
    @classmethod
    def _normalize(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        normalized = dict(data)
        for key in ("quantity", "unit_price"):
            value = data.get(key)
            if value is None or isinstance(value, Decimal):
                continue
            normalized[key] = _quantity(value) if key == "quantity" else _money(value)
        return normalized


class OrderLine(BaseModel):
    id: str
    line_no: int
    request_line_id: str
    request_line_no: int
    name: str
    specification: str
    unit: str
    quantity: Decimal
    unit_price: Decimal
    tax_rate: Decimal | None = None
    amount: Decimal
    delivery_days: int
    received_quantity: Decimal = ZERO_QUANTITY
    accepted_quantity: Decimal = ZERO_QUANTITY
    rejected_quantity: Decimal = ZERO_QUANTITY
    pending_quantity: Decimal = ZERO_QUANTITY


class OrderInput(BaseModel):
    request_id: str = Field(min_length=1)
    quote_id: str = Field(min_length=1)
    order_date: date
    expected_delivery_date: date
    remark: str = Field(default="", max_length=1000)
    lines: list[OrderLineInput] | None = None

    @model_validator(mode="after")
    def _dates(self) -> OrderInput:
        if self.expected_delivery_date < self.order_date:
            raise ValueError("预计交货日期不能早于订单日期")
        return self


class OrderPatch(BaseModel):
    expected_delivery_date: date | None = None
    remark: str | None = Field(default=None, max_length=1000)
    supplier_id: str | None = None


class PurchaseOrder(BaseModel):
    id: str
    project_id: str
    code: str
    request_id: str
    request_code: str
    quote_id: str
    quote_revision: int
    inquiry_id: str
    inquiry_code: str
    supplier_id: str
    supplier_name: str
    order_date: date
    expected_delivery_date: date
    total_amount: Decimal
    lines: list[OrderLine]
    remark: str
    status: OrderStatus
    status_events: list[dict[str, str]] = []
    history: list[dict[str, str]] = []
    received_quantity: Decimal = ZERO_QUANTITY
    accepted_quantity: Decimal = ZERO_QUANTITY
    rejected_quantity: Decimal = ZERO_QUANTITY
    pending_quantity: Decimal = ZERO_QUANTITY
    created_at: datetime
    updated_at: datetime


class OrderDetail(PurchaseOrder):
    request: PurchaseRequest
    quote: Quote
    receipts: list[Receipt] = []
    can_confirm_received: bool = False
    pending_reason: str = ""


# ---------------- 到货登记与验收 ----------------
class ReceiptLineInput(_NormalizedInput):
    order_line_id: str = Field(min_length=1)
    received_quantity: Decimal = Field(gt=ZERO)
    accepted_quantity: Decimal = ZERO_QUANTITY
    rejected_quantity: Decimal = ZERO_QUANTITY
    note: str = Field(default="", max_length=1000)

    @model_validator(mode="after")
    def _acceptance_not_allowed(self) -> ReceiptLineInput:
        if self.accepted_quantity != ZERO or self.rejected_quantity != ZERO:
            raise ValueError("到货登记不能写入验收数量，请先登记到货再执行验收")
        return self


class ReceiptInput(BaseModel):
    received_on: date
    delivery_no: str = Field(default="", max_length=100)
    remark: str = Field(default="", max_length=1000)
    lines: list[ReceiptLineInput] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique_lines(self) -> ReceiptInput:
        ids = [item.order_line_id for item in self.lines]
        if len(set(ids)) != len(ids):
            raise ValueError("同一次到货中同一订单明细只能登记一条")
        return self


class AcceptanceLineInput(_NormalizedInput):
    order_line_id: str = Field(min_length=1)
    accepted_quantity: Decimal = Field(ge=ZERO)
    rejected_quantity: Decimal = Field(ge=ZERO)
    issue: str = Field(default="", max_length=1000)


class AcceptanceInput(BaseModel):
    accepted_on: date
    result: LineResult | None = None
    remark: str = Field(default="", max_length=1000)
    lines: list[AcceptanceLineInput] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique_lines(self) -> AcceptanceInput:
        ids = [item.order_line_id for item in self.lines]
        if len(set(ids)) != len(ids):
            raise ValueError("同一次验收中同一订单明细只能出现一次")
        return self


class ReturnLineInput(_NormalizedInput):
    order_line_id: str = Field(min_length=1)
    quantity: Decimal = Field(gt=ZERO)
    reason: str = Field(default="", max_length=1000)


class ReturnInput(BaseModel):
    returned_on: date
    reason: str = Field(default="", max_length=1000)
    lines: list[ReturnLineInput] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique_lines(self) -> ReturnInput:
        ids = [item.order_line_id for item in self.lines]
        if len(set(ids)) != len(ids):
            raise ValueError("同一次退货中同一订单明细只能出现一次")
        return self


class ReceiptLine(BaseModel):
    order_line_id: str
    line_no: int
    name: str
    unit: str
    received_quantity: Decimal
    accepted_quantity: Decimal = ZERO_QUANTITY
    rejected_quantity: Decimal = ZERO_QUANTITY
    note: str = ""


class AcceptanceRecord(BaseModel):
    id: str
    accepted_on: date
    result: LineResult
    remark: str
    lines: list[dict[str, str]] = []
    accepted_at: datetime


class ReturnRecord(BaseModel):
    id: str
    returned_on: date
    reason: str
    lines: list[dict[str, str]] = []
    created_at: datetime


class Receipt(BaseModel):
    id: str
    project_id: str
    order_id: str
    order_code: str
    batch_no: int
    received_on: date
    delivery_no: str
    supplier_id: str
    supplier_name: str
    remark: str
    lines: list[ReceiptLine]
    status: ReceiptStatus
    acceptances: list[AcceptanceRecord] = []
    returns: list[ReturnRecord] = []
    created_at: datetime
    updated_at: datetime


# ---------------- 台账与统计 ----------------
class LedgerTotals(BaseModel):
    order_total: Decimal = ZERO
    issued_order_total: Decimal = ZERO
    received_order_total: Decimal = ZERO
    ordered_quantity: Decimal = ZERO_QUANTITY
    accepted_quantity: Decimal = ZERO_QUANTITY
    pending_quantity: Decimal = ZERO_QUANTITY
    rejected_quantity: Decimal = ZERO_QUANTITY
    receipt_count: int = 0
    request_count: int = 0
    inquiry_count: int = 0
    order_count: int = 0


class SupplierLedger(BaseModel):
    supplier_id: str
    supplier_name: str
    order_count: int
    order_total: Decimal
    issued_order_total: Decimal
    accepted_quantity: Decimal
    rejected_quantity: Decimal
    pending_quantity: Decimal


class OrderLedgerRow(BaseModel):
    order_id: str
    code: str
    supplier_id: str
    supplier_name: str
    request_code: str
    order_date: date
    expected_delivery_date: date
    status: OrderStatus
    total_amount: Decimal
    ordered_quantity: Decimal
    accepted_quantity: Decimal
    pending_quantity: Decimal
    rejected_quantity: Decimal


class ProcurementLedger(BaseModel):
    project_id: str
    date_from: date | None = None
    date_to: date | None = None
    order_status: str | None = None
    supplier_id: str | None = None
    totals: LedgerTotals
    orders: list[OrderLedgerRow]
    suppliers: list[SupplierLedger]
    requests: list[PurchaseRequest]
    inquiries: list[Inquiry]
    receipts: list[Receipt]
    rule: str = LEDGER_RULE
    cost_boundary: str = (
        "采购订单金额不计入成本模块；如需计入实际成本，必须在成本管理中单独登记并确认支出。"
    )


class ProcurementRepository(Protocol):
    # 供应商
    def list_suppliers(
        self, project_id: str, *, status: str | None = None, search: str | None = None
    ) -> list[Supplier]: ...
    def get_supplier(self, project_id: str, supplier_id: str) -> Supplier: ...
    def create_supplier(self, project_id: str, data: SupplierInput) -> Supplier: ...
    def update_supplier(
        self, project_id: str, supplier_id: str, patch: SupplierPatch
    ) -> Supplier: ...
    def set_supplier_status(
        self, project_id: str, supplier_id: str, status: SupplierStatus
    ) -> Supplier: ...

    # 采购申请
    def list_requests(
        self, project_id: str, *, status: str | None = None, search: str | None = None
    ) -> list[PurchaseRequest]: ...
    def get_request(self, project_id: str, request_id: str) -> PurchaseRequest: ...
    def create_request(self, project_id: str, data: RequestInput) -> PurchaseRequest: ...
    def update_request(
        self, project_id: str, request_id: str, patch: RequestPatch
    ) -> PurchaseRequest: ...
    def change_request_status(
        self, project_id: str, request_id: str, data: StatusInput
    ) -> PurchaseRequest: ...

    # 询价与报价
    def list_inquiries(
        self, project_id: str, *, status: str | None = None, request_id: str | None = None
    ) -> list[Inquiry]: ...
    def get_inquiry(self, project_id: str, inquiry_id: str) -> InquiryDetail: ...
    def create_inquiry(self, project_id: str, data: InquiryInput) -> Inquiry: ...
    def change_inquiry_status(
        self, project_id: str, inquiry_id: str, data: StatusInput
    ) -> Inquiry: ...
    def submit_quote(
        self, project_id: str, inquiry_id: str, supplier_id: str, data: QuoteInput
    ) -> Quote: ...
    def list_quotes(self, project_id: str, inquiry_id: str) -> list[Quote]: ...
    def compare_quotes(self, project_id: str, inquiry_id: str) -> Comparison: ...

    # 采购订单
    def list_orders(
        self,
        project_id: str,
        *,
        status: str | None = None,
        supplier_id: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> list[PurchaseOrder]: ...
    def get_order(self, project_id: str, order_id: str) -> OrderDetail: ...
    def create_order(self, project_id: str, data: OrderInput) -> PurchaseOrder: ...
    def update_order(
        self, project_id: str, order_id: str, patch: OrderPatch
    ) -> PurchaseOrder: ...
    def change_order_status(
        self, project_id: str, order_id: str, data: StatusInput
    ) -> PurchaseOrder: ...

    # 到货与验收
    def list_receipts(
        self, project_id: str, *, order_id: str | None = None
    ) -> list[Receipt]: ...
    def register_receipt(
        self, project_id: str, order_id: str, data: ReceiptInput
    ) -> Receipt: ...
    def accept_receipt(
        self, project_id: str, receipt_id: str, data: AcceptanceInput
    ) -> Receipt: ...
    def register_return(
        self, project_id: str, receipt_id: str, data: ReturnInput
    ) -> Receipt: ...

    # 台账
    def ledger(
        self,
        project_id: str,
        *,
        supplier_id: str | None = None,
        status: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> ProcurementLedger: ...


def _event(action: str, status: str, comment: str, operator: str) -> dict[str, str]:
    return {
        "action": action,
        "status": status,
        "comment": comment,
        "operator": operator,
        "at": datetime.now(UTC).isoformat(),
    }


def _next_code(prefix: str, existing: list[str], width: int = 4) -> str:
    """按现存编号最大序号 +1 生成，避免删除或历史记录造成编号复用。"""
    largest = 0
    for code in existing:
        if not code.startswith(prefix):
            continue
        suffix = code[len(prefix):]
        if suffix.isdigit():
            largest = max(largest, int(suffix))
    return f"{prefix}{largest + 1:0{width}d}"


class InMemoryProcurementRepository:
    """进程内存采购仓储；不写数据库、不做持久化。"""

    def __init__(self) -> None:
        self._suppliers: dict[str, dict[str, Supplier]] = {}
        self._requests: dict[str, dict[str, PurchaseRequest]] = {}
        self._inquiries: dict[str, dict[str, Inquiry]] = {}
        self._quotes: dict[str, dict[str, dict[str, Quote]]] = {}
        self._orders: dict[str, dict[str, PurchaseOrder]] = {}
        self._receipts: dict[str, dict[str, Receipt]] = {}
        self._lock = RLock()

    # ---------- 内部工具 ----------
    def _supplier_bucket(self, project_id: str) -> dict[str, Supplier]:
        return self._suppliers.setdefault(project_id, {})

    def _request_bucket(self, project_id: str) -> dict[str, PurchaseRequest]:
        return self._requests.setdefault(project_id, {})

    def _inquiry_bucket(self, project_id: str) -> dict[str, Inquiry]:
        return self._inquiries.setdefault(project_id, {})

    def _quote_bucket(self, project_id: str, inquiry_id: str) -> dict[str, Quote]:
        return self._quotes.setdefault(project_id, {}).setdefault(inquiry_id, {})

    def _order_bucket(self, project_id: str) -> dict[str, PurchaseOrder]:
        return self._orders.setdefault(project_id, {})

    def _receipt_bucket(self, project_id: str) -> dict[str, Receipt]:
        return self._receipts.setdefault(project_id, {})

    def _require_supplier(self, project_id: str, supplier_id: str) -> Supplier:
        supplier = self._supplier_bucket(project_id).get(supplier_id)
        if supplier is None:
            raise NotFoundError("供应商不存在")
        return supplier

    def _require_request(self, project_id: str, request_id: str) -> PurchaseRequest:
        item = self._request_bucket(project_id).get(request_id)
        if item is None:
            raise NotFoundError("采购申请不存在")
        return item

    def _require_inquiry(self, project_id: str, inquiry_id: str) -> Inquiry:
        item = self._inquiry_bucket(project_id).get(inquiry_id)
        if item is None:
            raise NotFoundError("询价不存在")
        return item

    def _require_order(self, project_id: str, order_id: str) -> PurchaseOrder:
        item = self._order_bucket(project_id).get(order_id)
        if item is None:
            raise NotFoundError("采购订单不存在")
        return item

    def _require_receipt(self, project_id: str, receipt_id: str) -> Receipt:
        item = self._receipt_bucket(project_id).get(receipt_id)
        if item is None:
            raise NotFoundError("到货记录不存在")
        return item

    # ---------- 供应商 ----------
    def list_suppliers(
        self, project_id: str, *, status: str | None = None, search: str | None = None
    ) -> list[Supplier]:
        with self._lock:
            items = list(self._supplier_bucket(project_id).values())
        if status:
            items = [item for item in items if item.status == status]
        if search:
            term = search.strip().casefold()
            items = [
                item
                for item in items
                if term in item.name.casefold()
                or term in item.credit_code.casefold()
                or term in item.contact.casefold()
            ]
        return [item.model_copy(deep=True) for item in sorted(items, key=lambda x: x.name)]

    def get_supplier(self, project_id: str, supplier_id: str) -> Supplier:
        with self._lock:
            return self._require_supplier(project_id, supplier_id).model_copy(deep=True)

    def _check_supplier_duplicate(
        self, project_id: str, name: str, credit_code: str, exclude: str | None = None
    ) -> None:
        bucket = self._supplier_bucket(project_id)
        normalized_name = name.strip().casefold()
        normalized_code = credit_code.strip().upper()
        for item in bucket.values():
            if item.id == exclude:
                continue
            if item.name.strip().casefold() == normalized_name:
                raise ConflictError(
                    f"供应商名称已存在：{item.name}",
                    details=[{"field": "name", "message": "供应商名称重复"}],
                )
            if (
                normalized_code
                and item.credit_code.strip()
                and item.credit_code.strip().upper() == normalized_code
            ):
                raise ConflictError(
                    f"统一社会信用代码已存在：{item.credit_code}",
                    details=[{"field": "credit_code", "message": "统一社会信用代码重复"}],
                )

    def create_supplier(self, project_id: str, data: SupplierInput) -> Supplier:
        with self._lock:
            self._check_supplier_duplicate(project_id, data.name, data.credit_code)
            now = datetime.now(UTC)
            supplier = Supplier(
                **data.model_dump(),
                id=uuid4().hex,
                project_id=project_id,
                status="active",
                created_at=now,
                updated_at=now,
            )
            self._supplier_bucket(project_id)[supplier.id] = supplier
            return supplier.model_copy(deep=True)

    def update_supplier(
        self, project_id: str, supplier_id: str, patch: SupplierPatch
    ) -> Supplier:
        with self._lock:
            bucket = self._supplier_bucket(project_id)
            supplier = bucket.get(supplier_id)
            if supplier is None:
                raise NotFoundError("供应商不存在")
            changes = patch.model_dump(exclude_unset=True)
            if any(value is None for value in changes.values()):
                raise BusinessRuleError("供应商字段不可置空；如需清空请提交空字符串")
            self._check_supplier_duplicate(
                project_id,
                changes.get("name", supplier.name),
                changes.get("credit_code", supplier.credit_code),
                exclude=supplier_id,
            )
            updated = supplier.model_copy(
                update={**changes, "updated_at": datetime.now(UTC)},
            )
            bucket[supplier_id] = updated
            return updated.model_copy(deep=True)

    def set_supplier_status(
        self, project_id: str, supplier_id: str, status: SupplierStatus
    ) -> Supplier:
        with self._lock:
            bucket = self._supplier_bucket(project_id)
            supplier = bucket.get(supplier_id)
            if supplier is None:
                raise NotFoundError("供应商不存在")
            if supplier.status == status:
                raise BusinessRuleError("供应商状态未变化")
            updated = supplier.model_copy(
                update={"status": status, "updated_at": datetime.now(UTC)}
            )
            bucket[supplier_id] = updated
            return updated.model_copy(deep=True)

    def _ensure_supplier_active(self, project_id: str, supplier_id: str, scene: str) -> Supplier:
        supplier = self._require_supplier(project_id, supplier_id)
        if supplier.status != "active":
            raise BusinessRuleError(
                f"供应商 {supplier.name} 已停用，不能参与{scene}",
                details=[{"field": "supplier_id", "message": "供应商已停用"}],
            )
        return supplier

    # ---------- 采购申请 ----------
    def list_requests(
        self, project_id: str, *, status: str | None = None, search: str | None = None
    ) -> list[PurchaseRequest]:
        with self._lock:
            items = list(self._request_bucket(project_id).values())
        if status:
            items = [item for item in items if item.status == status]
        if search:
            term = search.strip().casefold()
            items = [
                item
                for item in items
                if term in item.code.casefold() or term in item.title.casefold()
            ]
        return [
            item.model_copy(deep=True)
            for item in sorted(items, key=lambda x: x.code, reverse=True)
        ]

    def get_request(self, project_id: str, request_id: str) -> PurchaseRequest:
        with self._lock:
            return self._require_request(project_id, request_id).model_copy(deep=True)

    def _build_lines(self, lines: list[RequestLineInput]) -> list[RequestLine]:
        return [
            RequestLine(**line.model_dump(), id=uuid4().hex, line_no=index)
            for index, line in enumerate(lines, start=1)
        ]

    def create_request(self, project_id: str, data: RequestInput) -> PurchaseRequest:
        with self._lock:
            bucket = self._request_bucket(project_id)
            prefix = f"PR-{data.requested_on:%Y%m%d}-"
            code = _next_code(prefix, [item.code for item in bucket.values()])
            if any(item.code == code for item in bucket.values()):
                raise ConflictError("采购申请编号已存在")
            now = datetime.now(UTC)
            request = PurchaseRequest(
                id=uuid4().hex,
                project_id=project_id,
                code=code,
                title=data.title,
                applicant=data.applicant,
                requested_on=data.requested_on,
                remark=data.remark,
                lines=self._build_lines(data.lines),
                status="draft",
                status_events=[_event("create", "draft", "创建采购申请", data.applicant)],
                created_at=now,
                updated_at=now,
            )
            bucket[request.id] = request
            return request.model_copy(deep=True)

    def update_request(
        self, project_id: str, request_id: str, patch: RequestPatch
    ) -> PurchaseRequest:
        with self._lock:
            bucket = self._request_bucket(project_id)
            request = bucket.get(request_id)
            if request is None:
                raise NotFoundError("采购申请不存在")
            if request.status not in {"draft", "rejected"}:
                raise BusinessRuleError(
                    f"采购申请当前状态为 {REQUEST_STATUS_LABELS[request.status]}，"
                    "只有草稿或已驳回的申请可以修改"
                )
            changes = patch.model_dump(exclude_unset=True)
            if any(value is None for value in changes.values()):
                raise BusinessRuleError("采购申请字段不可置空；如需清空请提交空字符串")
            if "lines" in changes and changes["lines"] is not None:
                raw_lines = [RequestLineInput.model_validate(item) for item in changes["lines"]]
                keys = [(item.name.strip(), item.unit.strip()) for item in raw_lines]
                if len(set(keys)) != len(keys):
                    raise BusinessRuleError("同一申请中物料名称与单位组合不能重复")
                changes["lines"] = [line.model_dump() for line in self._build_lines(raw_lines)]
            now = datetime.now(UTC)
            merged = request.model_dump()
            merged.update(changes)
            merged["updated_at"] = now
            updated = _validate(PurchaseRequest, merged, "采购申请数据校验失败")
            bucket[request_id] = updated
            return updated.model_copy(deep=True)

    def change_request_status(
        self, project_id: str, request_id: str, data: StatusInput
    ) -> PurchaseRequest:
        with self._lock:
            bucket = self._request_bucket(project_id)
            request = bucket.get(request_id)
            if request is None:
                raise NotFoundError("采购申请不存在")
            target = {
                "submit": "submitted",
                "approve": "approved",
                "reject": "rejected",
                "cancel": "cancelled",
                "reopen": "draft",
            }[data.action]
            allowed = REQUEST_TRANSITIONS[request.status]
            if target not in allowed:
                raise BusinessRuleError(
                    f"非法状态流转：{REQUEST_STATUS_LABELS[request.status]} → "
                    f"{REQUEST_STATUS_LABELS[target]}",
                    details=[
                        {
                            "field": "action",
                            "message": (
                                "允许的动作："
                                + (", ".join(sorted(allowed)) if allowed else "无（终态）")
                            ),
                        }
                    ],
                )
            now = datetime.now(UTC)
            updated = request.model_copy(
                update={
                    "status": target,
                    "status_events": [
                        *request.status_events,
                        _event(data.action, target, data.comment, data.operator),
                    ],
                    "updated_at": now,
                },
            )
            bucket[request_id] = updated
            return updated.model_copy(deep=True)

    # ---------- 询价 ----------
    def list_inquiries(
        self, project_id: str, *, status: str | None = None, request_id: str | None = None
    ) -> list[Inquiry]:
        with self._lock:
            items = list(self._inquiry_bucket(project_id).values())
        if status:
            items = [item for item in items if item.status == status]
        if request_id:
            items = [item for item in items if item.request_id == request_id]
        return [
            item.model_copy(deep=True)
            for item in sorted(items, key=lambda x: x.code, reverse=True)
        ]

    def get_inquiry(self, project_id: str, inquiry_id: str) -> InquiryDetail:
        with self._lock:
            inquiry = self._require_inquiry(project_id, inquiry_id)
            request = self._require_request(project_id, inquiry.request_id)
            quotes = list(self._quote_bucket(project_id, inquiry_id).values())
            return InquiryDetail(
                **inquiry.model_dump(),
                request=request.model_copy(deep=True),
                quotes=[
                    item.model_copy(deep=True)
                    for item in sorted(quotes, key=lambda x: x.created_at)
                ],
            )

    def create_inquiry(self, project_id: str, data: InquiryInput) -> Inquiry:
        with self._lock:
            request = self._require_request(project_id, data.request_id)
            if request.status != "approved":
                raise BusinessRuleError("只有已批准的采购申请才能发起询价")
            supplier_ids: list[str] = []
            supplier_names: list[str] = []
            for supplier_id in data.supplier_ids:
                supplier = self._ensure_supplier_active(project_id, supplier_id, "新的询价")
                supplier_ids.append(supplier.id)
                supplier_names.append(supplier.name)
            bucket = self._inquiry_bucket(project_id)
            code = _next_code(
                f"RFQ-{request.code}-", [item.code for item in bucket.values()], width=2
            )
            now = datetime.now(UTC)
            inquiry = Inquiry(
                id=uuid4().hex,
                project_id=project_id,
                code=code,
                request_id=request.id,
                request_code=request.code,
                request_title=request.title,
                title=data.title or request.title,
                deadline=data.deadline,
                remark=data.remark,
                supplier_ids=supplier_ids,
                supplier_names=supplier_names,
                status="draft",
                status_events=[_event("create", "draft", "创建询价", "")],
                created_at=now,
                updated_at=now,
            )
            bucket[inquiry.id] = inquiry
            self._quote_bucket(project_id, inquiry.id)
            return inquiry.model_copy(deep=True)

    def change_inquiry_status(
        self, project_id: str, inquiry_id: str, data: StatusInput
    ) -> Inquiry:
        with self._lock:
            bucket = self._inquiry_bucket(project_id)
            inquiry = bucket.get(inquiry_id)
            if inquiry is None:
                raise NotFoundError("询价不存在")
            target = {"open": "open", "close": "closed", "cancel": "cancelled"}.get(data.action)
            if target is None:
                raise BusinessRuleError("询价不支持该状态操作")
            if target not in INQUIRY_TRANSITIONS[inquiry.status]:
                raise BusinessRuleError(
                    f"非法状态流转：{INQUIRY_STATUS_LABELS[inquiry.status]} → "
                    f"{INQUIRY_STATUS_LABELS[target]}"
                )
            now = datetime.now(UTC)
            updated = inquiry.model_copy(
                update={
                    "status": target,
                    "status_events": [
                        *inquiry.status_events,
                        _event(data.action, target, data.comment, data.operator),
                    ],
                    "updated_at": now,
                },
            )
            bucket[inquiry_id] = updated
            if target == "closed":
                self._refresh_reference_amount(project_id, inquiry.request_id)
            return updated.model_copy(deep=True)

    def _build_quote_lines(
        self,
        request: PurchaseRequest,
        data: QuoteInput,
        deadline: date,
    ) -> tuple[list[QuoteLine], int, date]:
        lines_by_id = {line.id: line for line in request.lines}
        built: list[QuoteLine] = []
        delivery_days = data.delivery_days if data.delivery_days is not None else 0
        valid_until = data.valid_until or deadline
        for index, raw in enumerate(data.lines, start=1):
            request_line = lines_by_id.get(raw.request_line_id)
            if request_line is None:
                raise BusinessRuleError(
                    f"报价明细引用的申请明细不存在：{raw.request_line_id}"
                )
            quantity = (
                request_line.quantity if raw.quantity is None else _quantity(raw.quantity)
            )
            if quantity != request_line.quantity:
                raise BusinessRuleError(
                    f"报价数量必须与申请数量一致：{request_line.name} 应为 {request_line.quantity}"
                    f"{request_line.unit}"
                )
            unit_price = _money(raw.unit_price)
            amount = _tax_inclusive_amount(unit_price, quantity, raw.tax_rate)
            built.append(
                QuoteLine(
                    id=uuid4().hex,
                    line_no=index,
                    request_line_id=request_line.id,
                    name=request_line.name,
                    specification=request_line.specification,
                    unit=request_line.unit,
                    quantity=quantity,
                    unit_price=unit_price,
                    tax_rate=raw.tax_rate,
                    amount=amount,
                    delivery_days=raw.delivery_days,
                    valid_until=raw.valid_until,
                    note=raw.note,
                ),
            )
            delivery_days = max(delivery_days, raw.delivery_days)
        if data.valid_until is not None:
            valid_until = data.valid_until
        return built, delivery_days, valid_until

    def submit_quote(
        self, project_id: str, inquiry_id: str, supplier_id: str, data: QuoteInput
    ) -> Quote:
        with self._lock:
            inquiry = self._require_inquiry(project_id, inquiry_id)
            if inquiry.status != "open":
                raise BusinessRuleError("询价未处于进行中，不能录入报价")
            if supplier_id not in inquiry.supplier_ids:
                raise BusinessRuleError("该供应商未被邀请参加此询价")
            supplier = self._ensure_supplier_active(project_id, supplier_id, "新的报价")
            request = self._require_request(project_id, inquiry.request_id)
            lines, delivery_days, valid_until = self._build_quote_lines(
                request, data, inquiry.deadline
            )
            total = sum((line.amount for line in lines), ZERO)
            bucket = self._quote_bucket(project_id, inquiry_id)
            existing = bucket.get(supplier_id)
            now = datetime.now(UTC)
            revision = 1 if existing is None else existing.revision + 1
            history: list[QuoteRevision] = [] if existing is None else list(existing.revisions)
            if existing is not None:
                # 保留修改前的完整报价快照，不覆盖历史事实
                history.append(
                    QuoteRevision(
                        revision=existing.revision,
                        total_amount=existing.total_amount,
                        lines=[line.model_copy(deep=True) for line in existing.lines],
                        remark=existing.remark,
                        revised_at=now,
                    )
                )
            quote = Quote(
                id=uuid4().hex if existing is None else existing.id,
                project_id=project_id,
                inquiry_id=inquiry_id,
                supplier_id=supplier.id,
                supplier_name=supplier.name,
                revision=revision,
                total_amount=total,
                delivery_days=delivery_days,
                valid_until=valid_until,
                remark=data.remark,
                lines=lines,
                status="submitted" if existing is None else "revised",
                revisions=history,
                submitted_at=existing.submitted_at if existing else now,
                created_at=existing.created_at if existing else now,
                updated_at=now,
            )
            bucket[supplier_id] = quote
            return quote.model_copy(deep=True)

    def list_quotes(self, project_id: str, inquiry_id: str) -> list[Quote]:
        with self._lock:
            self._require_inquiry(project_id, inquiry_id)
            items = list(self._quote_bucket(project_id, inquiry_id).values())
        return [
            item.model_copy(deep=True)
            for item in sorted(items, key=lambda x: (x.total_amount, x.created_at))
        ]

    def _effective_quotes(self, project_id: str, inquiry_id: str) -> list[Quote]:
        return [
            item
            for item in self._quote_bucket(project_id, inquiry_id).values()
            if item.status in {"submitted", "revised"}
        ]

    def _refresh_reference_amount(self, project_id: str, request_id: str) -> None:
        """按已结束询价中的有效报价最低含税金额回填参考金额；无报价则清空。"""
        totals: list[Decimal] = []
        for inquiry in self._inquiry_bucket(project_id).values():
            if inquiry.request_id != request_id or inquiry.status != "closed":
                continue
            totals.extend(
                quote.total_amount
                for quote in self._effective_quotes(project_id, inquiry.id)
            )
        bucket = self._request_bucket(project_id)
        request = bucket.get(request_id)
        if request is None:
            return
        reference = _money(min(totals)) if totals else None
        bucket[request_id] = request.model_copy(
            update={"reference_amount": reference, "updated_at": datetime.now(UTC)}
        )

    def compare_quotes(self, project_id: str, inquiry_id: str) -> Comparison:
        with self._lock:
            inquiry = self._require_inquiry(project_id, inquiry_id)
            request = self._require_request(project_id, inquiry.request_id)
            quotes = sorted(
                self._effective_quotes(project_id, inquiry_id),
                key=lambda item: (item.total_amount, item.created_at),
            )
            rows: list[ComparisonRow] = []
            for line in request.lines:
                cells: list[dict[str, str]] = []
                for quote in quotes:
                    matched = next(
                        (item for item in quote.lines if item.request_line_id == line.id), None
                    )
                    if matched is None:
                        cells.append(
                            {
                                "quote_id": quote.id,
                                "supplier_id": quote.supplier_id,
                                "supplier_name": quote.supplier_name,
                                "quoted": "false",
                                "unit": line.unit,
                                "unit_price": "",
                                "quantity": "",
                                "amount": "",
                                "delivery_days": "",
                                "valid_until": "",
                            }
                        )
                    else:
                        cells.append(
                            {
                                "quote_id": quote.id,
                                "supplier_id": quote.supplier_id,
                                "supplier_name": quote.supplier_name,
                                "quoted": "true",
                                "unit": matched.unit,
                                "unit_price": str(matched.unit_price),
                                "quantity": str(matched.quantity),
                                "amount": str(matched.amount),
                                "delivery_days": str(matched.delivery_days),
                                "valid_until": matched.valid_until.isoformat(),
                            }
                        )
                rows.append(
                    ComparisonRow(
                        request_line_id=line.id,
                        line_no=line.line_no,
                        name=line.name,
                        specification=line.specification,
                        unit=line.unit,
                        quantity=line.quantity,
                        suppliers=cells,
                    )
                )
            return Comparison(
                inquiry_id=inquiry.id,
                inquiry_code=inquiry.code,
                request_id=request.id,
                rows=rows,
                quotes=[
                    ComparisonQuote(
                        quote_id=quote.id,
                        supplier_id=quote.supplier_id,
                        supplier_name=quote.supplier_name,
                        status=quote.status,
                        revision=quote.revision,
                        total_amount=quote.total_amount,
                        delivery_days=quote.delivery_days,
                        valid_until=quote.valid_until,
                        priced_lines=len(quote.lines),
                    )
                    for quote in quotes
                ],
                lowest_total_quote_id=quotes[0].id if quotes else None,
            )

    # ---------- 采购订单 ----------
    def list_orders(
        self,
        project_id: str,
        *,
        status: str | None = None,
        supplier_id: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> list[PurchaseOrder]:
        with self._lock:
            items = list(self._order_bucket(project_id).values())
        if status:
            items = [item for item in items if item.status == status]
        if supplier_id:
            items = [item for item in items if item.supplier_id == supplier_id]
        if date_from:
            items = [item for item in items if item.order_date >= date_from]
        if date_to:
            items = [item for item in items if item.order_date <= date_to]
        return [
            item.model_copy(deep=True)
            for item in sorted(items, key=lambda x: x.code, reverse=True)
        ]

    def _receipts_for_order(self, project_id: str, order_id: str) -> list[Receipt]:
        items = [
            item
            for item in self._receipt_bucket(project_id).values()
            if item.order_id == order_id
        ]
        return sorted(items, key=lambda x: (x.received_on, x.batch_no))

    def _order_can_receive(self, order: PurchaseOrder) -> tuple[bool, str]:
        if order.status == "cancelled":
            return False, "订单已取消"
        if order.status == "closed":
            return False, "订单已关闭"
        if order.status not in {"issued", "partially_received"}:
            return False, "订单尚未发出或已到货完成，不能登记到货"
        return True, ""

    def get_order(self, project_id: str, order_id: str) -> OrderDetail:
        with self._lock:
            order = self._require_order(project_id, order_id)
            request = self._require_request(project_id, order.request_id)
            quote = self._find_quote(project_id, order.inquiry_id, order.supplier_id)
            receipts = self._receipts_for_order(project_id, order_id)
            can_confirm = order.status == "partially_received"
            reason = ""
            if can_confirm:
                pending_accept = any(item.status == "pending" for item in receipts)
                if pending_accept:
                    can_confirm, reason = False, "存在尚未验收的到货批次"
                elif order.accepted_quantity != self._ordered_quantity(order):
                    can_confirm, reason = False, "合格到货数量尚未达到订单数量"
            return OrderDetail(
                **order.model_dump(),
                request=request.model_copy(deep=True),
                quote=quote.model_copy(deep=True) if quote else None,  # type: ignore[arg-type]
                receipts=[item.model_copy(deep=True) for item in receipts],
                can_confirm_received=can_confirm,
                pending_reason=reason,
            )

    def _find_quote(self, project_id: str, inquiry_id: str, supplier_id: str) -> Quote | None:
        return self._quote_bucket(project_id, inquiry_id).get(supplier_id)

    def _ordered_quantity(self, order: PurchaseOrder) -> Decimal:
        return _quantity(sum((line.quantity for line in order.lines), ZERO))

    def create_order(self, project_id: str, data: OrderInput) -> PurchaseOrder:
        with self._lock:
            request = self._require_request(project_id, data.request_id)
            if request.status != "approved":
                raise BusinessRuleError("只有已批准的采购申请才能创建采购订单")
            inquiry, quote = self._locate_quote(project_id, request.id, data.quote_id)
            if quote.status not in {"submitted", "revised"}:
                raise BusinessRuleError("报价尚未有效提交，不能用于创建订单")
            supplier = self._ensure_supplier_active(project_id, quote.supplier_id, "新的采购订单")
            quote_lines = {line.request_line_id: line for line in quote.lines}
            request_lines = {line.id: line for line in request.lines}
            requested = data.lines or [
                OrderLineInput(
                    request_line_id=line.request_line_id,
                    quantity=line.quantity,
                    delivery_days=line.delivery_days,
                )
                for line in quote.lines
            ]
            seen: set[str] = set()
            lines: list[OrderLine] = []
            for index, raw in enumerate(requested, start=1):
                if raw.request_line_id in seen:
                    raise BusinessRuleError("同一订单中同一申请明细只能出现一次")
                seen.add(raw.request_line_id)
                request_line = request_lines.get(raw.request_line_id)
                if request_line is None:
                    raise BusinessRuleError("订单明细必须来自来源采购申请")
                quote_line = quote_lines.get(raw.request_line_id)
                if quote_line is None:
                    raise BusinessRuleError(
                        f"选定报价未包含该明细：{request_line.name}，不允许虚构单价"
                    )
                quantity = _quantity(raw.quantity)
                if quantity <= ZERO:
                    raise BusinessRuleError("订单数量必须大于 0")
                if quantity > request_line.quantity:
                    raise BusinessRuleError(
                        f"订单数量 {quantity} 超过申请数量 {request_line.quantity}："
                        f"{request_line.name}"
                    )
                if raw.unit_price is not None and _money(raw.unit_price) != quote_line.unit_price:
                    raise BusinessRuleError(
                        f"订单单价必须继承选定报价：{request_line.name}"
                    )
                if (
                    raw.tax_rate is not None
                    and _tax_rate(raw.tax_rate) != _tax_rate(quote_line.tax_rate)
                ):
                    raise BusinessRuleError(
                        f"订单税率必须继承选定报价：{request_line.name}"
                    )
                unit_price = quote_line.unit_price
                tax_rate = quote_line.tax_rate
                lines.append(
                    OrderLine(
                        id=uuid4().hex,
                        line_no=index,
                        request_line_id=request_line.id,
                        request_line_no=request_line.line_no,
                        name=request_line.name,
                        specification=request_line.specification,
                        unit=request_line.unit,
                        quantity=quantity,
                        unit_price=unit_price,
                        tax_rate=tax_rate,
                        amount=_tax_inclusive_amount(unit_price, quantity, tax_rate),
                        delivery_days=raw.delivery_days or quote_line.delivery_days,
                        pending_quantity=ZERO_QUANTITY,
                    ),
                )
            total = sum((line.amount for line in lines), ZERO)
            bucket = self._order_bucket(project_id)
            code = _next_code(
                f"PO-{data.order_date:%Y%m%d}-", [item.code for item in bucket.values()]
            )
            now = datetime.now(UTC)
            order = PurchaseOrder(
                id=uuid4().hex,
                project_id=project_id,
                code=code,
                request_id=request.id,
                request_code=request.code,
                quote_id=quote.id,
                quote_revision=quote.revision,
                inquiry_id=inquiry.id,
                inquiry_code=inquiry.code,
                supplier_id=supplier.id,
                supplier_name=supplier.name,
                order_date=data.order_date,
                expected_delivery_date=data.expected_delivery_date,
                total_amount=total,
                lines=lines,
                remark=data.remark,
                status="draft",
                status_events=[_event("create", "draft", "创建采购订单", "")],
                pending_quantity=ZERO_QUANTITY,
                created_at=now,
                updated_at=now,
            )
            bucket[order.id] = order
            return order.model_copy(deep=True)

    def _locate_quote(
        self, project_id: str, request_id: str, quote_id: str
    ) -> tuple[Inquiry, Quote]:
        for inquiry in self._inquiry_bucket(project_id).values():
            if inquiry.request_id != request_id:
                continue
            for quote in self._quote_bucket(project_id, inquiry.id).values():
                if quote.id == quote_id:
                    return inquiry, quote
        raise NotFoundError("报价不存在")

    def update_order(
        self, project_id: str, order_id: str, patch: OrderPatch
    ) -> PurchaseOrder:
        with self._lock:
            bucket = self._order_bucket(project_id)
            order = bucket.get(order_id)
            if order is None:
                raise NotFoundError("采购订单不存在")
            if order.status in {"cancelled", "closed", "received"}:
                raise BusinessRuleError(
                    f"订单当前状态为 {ORDER_STATUS_LABELS[order.status]}，不允许修改"
                )
            changes = patch.model_dump(exclude_unset=True)
            if any(value is None for value in changes.values()):
                raise BusinessRuleError("订单字段不可置空；如需清空备注请提交空字符串")
            now = datetime.now(UTC)
            history: list[dict[str, str]] = list(order.history)
            new_expected = changes.get("expected_delivery_date")
            if new_expected is not None and new_expected != order.expected_delivery_date:
                if new_expected < order.order_date:
                    raise BusinessRuleError("预计交货日期不能早于订单日期")
                if order.status != "draft":
                    # 订单发出后调整交货日期必须留痕，不能无记录修改
                    history.append(
                        {
                            "field": "expected_delivery_date",
                            "before": order.expected_delivery_date.isoformat(),
                            "after": new_expected.isoformat(),
                            "reason": "发出后调整交货日期",
                            "at": now.isoformat(),
                        }
                    )
                changes["expected_delivery_date"] = new_expected
            if "supplier_id" in changes:
                supplier_id = str(changes.pop("supplier_id"))
                if supplier_id != order.supplier_id:
                    if order.status != "draft":
                        raise BusinessRuleError("订单发出后不允许更换供应商")
                    supplier = self._ensure_supplier_active(project_id, supplier_id, "新的采购订单")
                    changes["supplier_name"] = supplier.name
                    changes["supplier_id"] = supplier.id
            if (
                "remark" in changes
                and changes["remark"] != order.remark
                and order.status != "draft"
            ):
                history.append(
                    {
                        "field": "remark",
                        "before": order.remark,
                        "after": str(changes["remark"]),
                        "reason": "发出后修改备注",
                        "at": now.isoformat(),
                    }
                )
            merged = order.model_dump()
            merged.update(changes)
            merged["history"] = history
            merged["updated_at"] = now
            updated = _validate(PurchaseOrder, merged, "采购订单数据校验失败")
            bucket[order_id] = updated
            return updated.model_copy(deep=True)

    def change_order_status(
        self, project_id: str, order_id: str, data: StatusInput
    ) -> PurchaseOrder:
        with self._lock:
            bucket = self._order_bucket(project_id)
            order = bucket.get(order_id)
            if order is None:
                raise NotFoundError("采购订单不存在")
            target = {
                "issue": "issued",
                "close": "closed",
                "cancel": "cancelled",
                "confirm_received": "received",
            }.get(data.action)
            if target is None:
                raise BusinessRuleError("采购订单不支持该状态操作")
            if target == "received":
                if order.status != "partially_received":
                    raise BusinessRuleError("只有部分到货的订单可以确认全部到货")
                receipts = self._receipts_for_order(project_id, order_id)
                if any(item.status == "pending" for item in receipts):
                    raise BusinessRuleError("存在尚未验收的到货批次，不能确认全部到货")
                if order.accepted_quantity != self._ordered_quantity(order):
                    raise BusinessRuleError(
                        f"合格到货数量 {order.accepted_quantity} 未达到订单数量 "
                        f"{self._ordered_quantity(order)}"
                    )
            elif target == "cancelled":
                # 已有到货记录时先给出更明确的业务原因，再判断状态流转是否合法
                if self._receipts_for_order(project_id, order_id):
                    raise BusinessRuleError("订单已存在到货记录，不能取消；请走退货或关闭流程")
                if target not in ORDER_TRANSITIONS[order.status]:
                    raise BusinessRuleError(
                        f"非法状态流转：{ORDER_STATUS_LABELS[order.status]} → "
                        f"{ORDER_STATUS_LABELS[target]}"
                    )
            elif target not in ORDER_TRANSITIONS[order.status]:
                raise BusinessRuleError(
                    f"非法状态流转：{ORDER_STATUS_LABELS[order.status]} → "
                    f"{ORDER_STATUS_LABELS[target]}"
                )
            if target == "issued":
                self._ensure_supplier_active(project_id, order.supplier_id, "新的采购订单")
            now = datetime.now(UTC)
            updated = order.model_copy(
                update={
                    "status": target,
                    "status_events": [
                        *order.status_events,
                        _event(data.action, target, data.comment, data.operator),
                    ],
                    "updated_at": now,
                },
            )
            bucket[order_id] = updated
            return updated.model_copy(deep=True)

    # ---------- 到货与验收 ----------
    def list_receipts(
        self, project_id: str, *, order_id: str | None = None
    ) -> list[Receipt]:
        with self._lock:
            items = list(self._receipt_bucket(project_id).values())
        if order_id:
            items = [item for item in items if item.order_id == order_id]
        return [
            item.model_copy(deep=True)
            for item in sorted(items, key=lambda x: (x.received_on, x.batch_no), reverse=True)
        ]

    def register_receipt(
        self, project_id: str, order_id: str, data: ReceiptInput
    ) -> Receipt:
        with self._lock:
            order_bucket = self._order_bucket(project_id)
            order = order_bucket.get(order_id)
            if order is None:
                raise NotFoundError("采购订单不存在")
            allowed, reason = self._order_can_receive(order)
            if not allowed:
                raise BusinessRuleError(reason)
            if data.received_on < order.order_date:
                raise BusinessRuleError("到货日期不能早于订单日期")
            lines_by_id = {line.id: line for line in order.lines}
            receipt_lines: list[ReceiptLine] = []
            received: dict[str, Decimal] = {}
            for raw in data.lines:
                line = lines_by_id.get(raw.order_line_id)
                if line is None:
                    raise BusinessRuleError("到货明细必须属于该采购订单")
                batch_remaining = line.quantity - line.received_quantity
                if _quantity(raw.received_quantity) > batch_remaining:
                    raise BusinessRuleError(
                        f"累计到货数量将超过订单数量：{line.name} 订单 {line.quantity}"
                        f"{line.unit}，已到货 {line.received_quantity}{line.unit}，"
                        f"本次最多 {batch_remaining}{line.unit}"
                    )
                received[line.id] = _quantity(raw.received_quantity)
                receipt_lines.append(
                    ReceiptLine(
                        order_line_id=line.id,
                        line_no=line.line_no,
                        name=line.name,
                        unit=line.unit,
                        received_quantity=received[line.id],
                        note=raw.note,
                    ),
                )
            bucket = self._receipt_bucket(project_id)
            batch_no = 1 + max(
                (item.batch_no for item in bucket.values() if item.order_id == order_id),
                default=0,
            )
            now = datetime.now(UTC)
            status: ReceiptStatus = "pending"
            receipt = Receipt(
                id=uuid4().hex,
                project_id=project_id,
                order_id=order.id,
                order_code=order.code,
                batch_no=batch_no,
                received_on=data.received_on,
                delivery_no=data.delivery_no,
                supplier_id=order.supplier_id,
                supplier_name=order.supplier_name,
                remark=data.remark,
                lines=receipt_lines,
                status=status,
                created_at=now,
                updated_at=now,
            )
            # 先全部校验完成，再统一写入：任一步失败不会留下部分记录
            for order_line in order.lines:
                delta = received.get(order_line.id)
                if delta is None:
                    continue
                self._apply_line_totals(
                    order,
                    order_line.id,
                    received_delta=delta,
                )
            bucket[receipt.id] = receipt
            self._refresh_order_receipt_state(project_id, order.id)
            return receipt.model_copy(deep=True)

    def _apply_line_totals(
        self,
        order: PurchaseOrder,
        order_line_id: str,
        *,
        received_delta: Decimal,
    ) -> None:
        new_lines: list[OrderLine] = []
        for line in order.lines:
            if line.id != order_line_id:
                new_lines.append(line)
                continue
            received = _quantity(line.received_quantity + received_delta)
            if received > line.quantity:
                raise BusinessRuleError(f"累计到货数量超过订单数量：{line.name}")
            new_lines.append(
                line.model_copy(
                    update={
                        "received_quantity": received,
                        "pending_quantity": _quantity(line.pending_quantity + received_delta),
                    }
                )
            )
        order.lines = new_lines
        order.received_quantity = _quantity(
            sum((line.received_quantity for line in new_lines), ZERO)
        )
        order.pending_quantity = _quantity(
            sum((line.pending_quantity for line in new_lines), ZERO)
        )

    def _refresh_order_receipt_state(self, project_id: str, order_id: str) -> None:
        bucket = self._order_bucket(project_id)
        order = bucket[order_id]
        if order.status not in {"issued", "partially_received"}:
            return
        receipts = self._receipts_for_order(project_id, order_id)
        target: OrderStatus
        if order.received_quantity > ZERO:
            if (
                order.received_quantity == self._ordered_quantity(order)
                and order.pending_quantity == ZERO
                and not any(item.status == "pending" for item in receipts)
                and order.accepted_quantity == self._ordered_quantity(order)
            ):
                target = "received"
            else:
                target = "partially_received"
        else:
            target = "issued"
        if target != order.status:
            bucket[order_id] = order.model_copy(
                update={
                    "status": target,
                    "status_events": [
                        *order.status_events,
                        _event("auto_receipt", target, "按累计合格到货数量自动更新", ""),
                    ],
                    "updated_at": datetime.now(UTC),
                },
            )

    def accept_receipt(
        self, project_id: str, receipt_id: str, data: AcceptanceInput
    ) -> Receipt:
        with self._lock:
            receipt_bucket = self._receipt_bucket(project_id)
            receipt = receipt_bucket.get(receipt_id)
            if receipt is None:
                raise NotFoundError("到货记录不存在")
            if receipt.status != "pending":
                raise BusinessRuleError("该到货批次已完成验收，不允许重复验收")
            order = self._require_order(project_id, receipt.order_id)
            order_lines = {line.id: line for line in order.lines}
            receipt_lines = {item.order_line_id: item for item in receipt.lines}
            submitted_ids = [item.order_line_id for item in data.lines]
            if len(set(submitted_ids)) != len(submitted_ids):
                raise BusinessRuleError("同一次验收中同一到货明细不能重复提交")
            missing = set(receipt_lines) - set(submitted_ids)
            if missing:
                raise BusinessRuleError(
                    f"验收必须覆盖该到货批次全部明细，缺少 {len(missing)} 条"
                )
            accepted: dict[str, Decimal] = {}
            rejected: dict[str, Decimal] = {}
            for raw in data.lines:
                line = order_lines.get(raw.order_line_id)
                if line is None:
                    raise BusinessRuleError("验收明细必须属于该采购订单")
                receipt_line = receipt_lines.get(raw.order_line_id)
                if receipt_line is None:
                    raise BusinessRuleError(f"验收明细不属于当前到货批次：{line.name}")
                accepted_quantity = _quantity(raw.accepted_quantity)
                rejected_quantity = _quantity(raw.rejected_quantity)
                settled = _quantity(accepted_quantity + rejected_quantity)
                if settled != receipt_line.received_quantity:
                    raise BusinessRuleError(
                        f"合格与不合格数量合计必须等于到货数量：{line.name} "
                        f"到货 {receipt_line.received_quantity}{line.unit}，"
                        f"本次验收 {settled}{line.unit}"
                    )
                accepted[line.id] = accepted_quantity
                rejected[line.id] = rejected_quantity
            batch_accepted = _quantity(sum(accepted.values(), ZERO))
            batch_rejected = _quantity(sum(rejected.values(), ZERO))
            result: LineResult
            if batch_rejected == ZERO:
                result = "accepted"
            elif batch_accepted == ZERO:
                result = "rejected"
            else:
                result = "partial"
            if data.result is not None and data.result != result:
                raise BusinessRuleError(
                    f"验收结果与数量不一致：按数量计算为 {LINE_RESULT_LABELS[result]}"
                )
            now = datetime.now(UTC)
            # 所有校验完成后再统一写入：任何明细失败都不留下部分更新
            new_lines: list[OrderLine] = []
            for line in order.lines:
                if line.id not in accepted:
                    new_lines.append(line)
                    continue
                settled = _quantity(accepted[line.id] + rejected[line.id])
                pending = _quantity(line.pending_quantity - settled)
                if pending < ZERO:
                    raise BusinessRuleError(f"待验收数量不足：{line.name}")
                new_lines.append(
                    line.model_copy(
                        update={
                            "accepted_quantity": _quantity(
                                line.accepted_quantity + accepted[line.id]
                            ),
                            "rejected_quantity": _quantity(
                                line.rejected_quantity + rejected[line.id]
                            ),
                            "pending_quantity": pending,
                        }
                    )
                )
            receipt_updated_lines = [
                item.model_copy(
                    update={
                        "accepted_quantity": accepted[item.order_line_id],
                        "rejected_quantity": rejected[item.order_line_id],
                    }
                )
                for item in receipt.lines
            ]
            issues = {item.order_line_id: item.issue for item in data.lines}
            record = AcceptanceRecord(
                id=uuid4().hex,
                accepted_on=data.accepted_on,
                result=result,
                remark=data.remark,
                lines=[
                    {
                        "order_line_id": item.order_line_id,
                        "name": item.name,
                        "accepted_quantity": str(accepted[item.order_line_id]),
                        "rejected_quantity": str(rejected[item.order_line_id]),
                        "issue": issues.get(item.order_line_id, ""),
                    }
                    for item in receipt.lines
                ],
                accepted_at=now,
            )
            order.lines = new_lines
            order.accepted_quantity = _quantity(
                sum((line.accepted_quantity for line in new_lines), ZERO)
            )
            order.rejected_quantity = _quantity(
                sum((line.rejected_quantity for line in new_lines), ZERO)
            )
            order.pending_quantity = _quantity(
                sum((line.pending_quantity for line in new_lines), ZERO)
            )
            order.updated_at = now
            self._order_bucket(project_id)[order.id] = order
            updated = receipt.model_copy(
                update={
                    "lines": receipt_updated_lines,
                    "status": "rejected" if result == "rejected" else "accepted",
                    "acceptances": [*receipt.acceptances, record],
                    "updated_at": now,
                }
            )
            receipt_bucket[receipt_id] = updated
            self._refresh_order_receipt_state(project_id, order.id)
            return updated.model_copy(deep=True)

    def register_return(
        self, project_id: str, receipt_id: str, data: ReturnInput
    ) -> Receipt:
        with self._lock:
            receipt_bucket = self._receipt_bucket(project_id)
            receipt = receipt_bucket.get(receipt_id)
            if receipt is None:
                raise NotFoundError("到货记录不存在")
            if receipt.status == "pending":
                raise BusinessRuleError("该到货批次尚未验收，不能登记退货")
            order = self._require_order(project_id, receipt.order_id)
            order_lines = {line.id: line for line in order.lines}
            lines_payload: list[dict[str, str]] = []
            new_order_lines: list[OrderLine] = []
            for raw in data.lines:
                line = order_lines.get(raw.order_line_id)
                if line is None:
                    raise BusinessRuleError("退货明细必须属于该采购订单")
                receipt_line = next(
                    (item for item in receipt.lines if item.order_line_id == raw.order_line_id),
                    None,
                )
                if receipt_line is None or receipt_line.accepted_quantity <= ZERO:
                    raise BusinessRuleError(f"该批次无合格到货可退货：{line.name}")
                returned_already = sum(
                    (
                        Decimal(item["quantity"])
                        for record in receipt.returns
                        for item in record.lines
                        if item["order_line_id"] == raw.order_line_id
                    ),
                    ZERO,
                )
                remaining = _quantity(receipt_line.accepted_quantity - returned_already)
                quantity = _quantity(raw.quantity)
                if quantity > remaining:
                    raise BusinessRuleError(
                        f"退货数量 {quantity} 超过该批次剩余合格数量 {remaining}：{line.name}"
                    )
                if quantity > line.accepted_quantity:
                    raise BusinessRuleError(f"退货数量超过订单累计合格数量：{line.name}")
                lines_payload.append(
                    {
                        "order_line_id": line.id,
                        "name": line.name,
                        "quantity": str(quantity),
                        "reason": raw.reason or data.reason,
                    }
                )
                new_order_lines.append(
                    line.model_copy(
                        update={
                            "accepted_quantity": _quantity(line.accepted_quantity - quantity),
                            "rejected_quantity": _quantity(line.rejected_quantity + quantity),
                        }
                    )
                )
            now = datetime.now(UTC)
            record = ReturnRecord(
                id=uuid4().hex,
                returned_on=data.returned_on,
                reason=data.reason,
                lines=lines_payload,
                created_at=now,
            )
            order.lines = new_order_lines
            order.accepted_quantity = _quantity(
                sum((line.accepted_quantity for line in new_order_lines), ZERO)
            )
            order.rejected_quantity = _quantity(
                sum((line.rejected_quantity for line in new_order_lines), ZERO)
            )
            order.updated_at = now
            self._order_bucket(project_id)[order.id] = order
            updated = receipt.model_copy(
                update={"returns": [*receipt.returns, record], "updated_at": now}
            )
            receipt_bucket[receipt_id] = updated
            self._refresh_order_receipt_state(project_id, order.id)
            return updated.model_copy(deep=True)

    # ---------- 台账 ----------
    def ledger(
        self,
        project_id: str,
        *,
        supplier_id: str | None = None,
        status: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> ProcurementLedger:
        with self._lock:
            orders = self.list_orders(
                project_id,
                status=status,
                supplier_id=supplier_id,
                date_from=date_from,
                date_to=date_to,
            )
            requests = list(self._request_bucket(project_id).values())
            inquiries = list(self._inquiry_bucket(project_id).values())
            receipts_all = self._receipts_for_ledger(
                project_id, date_from=date_from, date_to=date_to, supplier_id=supplier_id
            )
        order_ids = {item.id for item in orders}
        receipts = [item for item in receipts_all if item.order_id in order_ids]
        request_ids = {item.request_id for item in orders}
        supplier_rows: dict[str, SupplierLedger] = {}
        totals = LedgerTotals()
        rows: list[OrderLedgerRow] = []
        for order in orders:
            ordered = _quantity(sum((line.quantity for line in order.lines), ZERO))
            totals.order_total += order.total_amount
            if order.status in {"issued", "partially_received", "received", "closed"}:
                totals.issued_order_total += order.total_amount
            if order.status in {"received", "closed"}:
                totals.received_order_total += order.total_amount
            totals.ordered_quantity += ordered
            totals.accepted_quantity += order.accepted_quantity
            totals.pending_quantity += order.pending_quantity
            totals.rejected_quantity += order.rejected_quantity
            rows.append(
                OrderLedgerRow(
                    order_id=order.id,
                    code=order.code,
                    supplier_id=order.supplier_id,
                    supplier_name=order.supplier_name,
                    request_code=order.request_code,
                    order_date=order.order_date,
                    expected_delivery_date=order.expected_delivery_date,
                    status=order.status,
                    total_amount=order.total_amount,
                    ordered_quantity=ordered,
                    accepted_quantity=order.accepted_quantity,
                    pending_quantity=order.pending_quantity,
                    rejected_quantity=order.rejected_quantity,
                )
            )
            row = supplier_rows.setdefault(
                order.supplier_id,
                SupplierLedger(
                    supplier_id=order.supplier_id,
                    supplier_name=order.supplier_name,
                    order_count=0,
                    order_total=ZERO,
                    issued_order_total=ZERO,
                    accepted_quantity=ZERO,
                    rejected_quantity=ZERO,
                    pending_quantity=ZERO_QUANTITY,
                ),
            )
            row.order_count += 1
            row.order_total += order.total_amount
            if order.status in {"issued", "partially_received", "received", "closed"}:
                row.issued_order_total += order.total_amount
            row.accepted_quantity += order.accepted_quantity
            row.rejected_quantity += order.rejected_quantity
            row.pending_quantity += order.pending_quantity
        totals.order_count = len(orders)
        totals.receipt_count = len(receipts)
        totals.request_count = len(
            [item for item in requests if supplier_id is None or item.id in request_ids]
        )
        totals.inquiry_count = len(inquiries)
        return ProcurementLedger(
            project_id=project_id,
            date_from=date_from,
            date_to=date_to,
            order_status=status,
            supplier_id=supplier_id,
            totals=totals,
            orders=rows,
            suppliers=sorted(supplier_rows.values(), key=lambda x: x.supplier_name),
            requests=[
                item.model_copy(deep=True)
                for item in sorted(requests, key=lambda x: x.code, reverse=True)
            ],
            inquiries=[
                item.model_copy(deep=True)
                for item in sorted(inquiries, key=lambda x: x.code, reverse=True)
            ],
            receipts=receipts,
        )

    def _receipts_for_ledger(
        self,
        project_id: str,
        *,
        date_from: date | None,
        date_to: date | None,
        supplier_id: str | None,
    ) -> list[Receipt]:
        items = list(self._receipt_bucket(project_id).values())
        if date_from:
            items = [item for item in items if item.received_on >= date_from]
        if date_to:
            items = [item for item in items if item.received_on <= date_to]
        if supplier_id:
            items = [item for item in items if item.supplier_id == supplier_id]
        return [
            item.model_copy(deep=True)
            for item in sorted(items, key=lambda x: (x.received_on, x.batch_no), reverse=True)
        ]
