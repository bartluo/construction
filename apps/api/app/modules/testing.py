"""工程试验与检测管理模块（运行时内存数据，不构成持久化或正式授权能力）。

业务口径：
- 本模块是工程项目内部试验检测业务管理工具，**不替代**具有资质的第三方检测机构。
- 不伪造检测报告、检测人员签名或法定检测结论；检测结果必须由用户录入或来自委托机构。
- 检测结果数值采用 Decimal，不使用浮点数计算；未录入的报告不得视为合格。
- 关联 WBS / 物料 / 采购批次 / 施工日志 / 质量问题 / 资料档案仅**只读校验项目归属**。
- 取样**不自动**扣减库存、检测报告**不自动**改变物料库存状态或采购验收结果、
  **不自动**关闭质量问题、**不自动**修改 WBS 进度、**不自动**生成正式验收结论。
- 检测机构资质仅记录用户提供的信息，不自动声称已完成官方核验。
- 状态机：draft → sampled → submitted → testing → reported；另有 cancelled / returned。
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

# ---------------------------------------------------------------------------
# 数值与校验辅助
# ---------------------------------------------------------------------------

RESULT_PLACES = 3
QUANTITY_PLACES = 2


def _decimal(value: Any, *, places: int = RESULT_PLACES, field: str = "") -> Decimal:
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


def _result(value: Any, *, field: str = "") -> Decimal:
    return _decimal(value, places=RESULT_PLACES, field=field)


def _quantity(value: Any, *, field: str = "") -> Decimal:
    return _decimal(value, places=QUANTITY_PLACES, field=field)


def _normalize_no(value: str) -> str:
    """统一编号比较规则：去除首尾空格后按不区分大小写比较。"""
    return value.strip().lower()


def _now() -> datetime:
    return datetime.now(UTC)


def _operator_label() -> str:
    """当前无正式身份上下文，明确标注未建立身份，不虚构人员身份。"""
    return "未建立身份"


def _new_id(prefix: str) -> str:
    """生成带业务前缀的 UUID4，保证进程内与跨进程唯一。"""
    return f"{prefix}-{uuid4()}"


def _next_code(existing: list[str], width: int = 4) -> str:
    """从已有编号中提取尾部数字并递增，保证项目内编号唯一。"""
    nums: list[int] = []
    for code in existing:
        digits = "".join(ch for ch in code if ch.isdigit())
        if digits:
            nums.append(int(digits))
    return str(max(nums, default=0) + 1).zfill(width)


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


class AttachmentInput(_NormalizedInput):
    """附件元数据（文件内容存 storage，不放进业务记录）。"""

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


class TestingPlanInput(_NormalizedInput):
    """试验检测计划。"""

    plan_no: str = Field(default="", max_length=64)
    project_id: str = Field(default="", max_length=64)
    wbs_task_id: str | None = Field(default=None, max_length=64)
    test_category: str = Field(min_length=1, max_length=100)
    test_item: str = Field(min_length=1, max_length=200)
    material_name: str = Field(default="", max_length=200)
    component: str = Field(default="", max_length=200)
    location: str = Field(default="", max_length=200)
    planned_sample_date: date | None = None
    planned_submit_date: date | None = None
    frequency: str = Field(default="", max_length=200)
    sample_quantity: Decimal | None = None
    responsible_team: str = Field(default="", max_length=200)
    responsible_unit: str = Field(default="", max_length=200)
    remark: str = Field(default="", max_length=2000)

    @model_validator(mode="after")
    def _quantity(self) -> TestingPlanInput:
        if self.sample_quantity is not None:
            self.sample_quantity = _quantity(self.sample_quantity, field="检测频次/数量")
        return self


class TestingPlanPatch(_NormalizedInput):
    plan_no: str | None = Field(default=None, min_length=1, max_length=64)
    wbs_task_id: str | None = Field(default=None, max_length=64)
    test_category: str | None = Field(default=None, min_length=1, max_length=100)
    test_item: str | None = Field(default=None, min_length=1, max_length=200)
    material_name: str | None = Field(default=None, max_length=200)
    component: str | None = Field(default=None, max_length=200)
    location: str | None = Field(default=None, max_length=200)
    planned_sample_date: date | None = None
    planned_submit_date: date | None = None
    frequency: str | None = Field(default=None, max_length=200)
    sample_quantity: Decimal | None = None
    responsible_team: str | None = Field(default=None, max_length=200)
    responsible_unit: str | None = Field(default=None, max_length=200)
    remark: str | None = Field(default=None, max_length=2000)


class StandardCategoryInput(_NormalizedInput):
    """检测项目分类。"""

    code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=1000)


class StandardCategoryPatch(_NormalizedInput):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=1000)


class TestStandardInput(_NormalizedInput):
    """检测标准。"""

    code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=200)
    category_id: str | None = Field(default=None, max_length=64)
    parameters: str = Field(default="", max_length=1000)
    unit: str = Field(default="", max_length=20)
    standard_desc: str = Field(default="", max_length=1000)
    standard_no: str = Field(default="", max_length=100)
    standard_version: str = Field(default="", max_length=50)
    applicable_material: str = Field(default="", max_length=200)
    applicable_category: str = Field(default="", max_length=200)
    enabled: bool = True


class TestStandardPatch(_NormalizedInput):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    category_id: str | None = Field(default=None, max_length=64)
    parameters: str | None = Field(default=None, max_length=1000)
    unit: str | None = Field(default=None, max_length=20)
    standard_desc: str | None = Field(default=None, max_length=1000)
    standard_no: str | None = Field(default=None, max_length=100)
    standard_version: str | None = Field(default=None, max_length=50)
    applicable_material: str | None = Field(default=None, max_length=200)
    applicable_category: str | None = Field(default=None, max_length=200)
    enabled: bool | None = None


class SampleInput(_NormalizedInput):
    """取样管理。"""

    sample_no: str = Field(default="", max_length=64)
    plan_id: str | None = Field(default=None, max_length=64)
    sample_date: date
    sample_location: str = Field(default="", max_length=200)
    sample_name: str = Field(min_length=1, max_length=200)
    specification: str = Field(default="", max_length=100)
    batch_no: str = Field(default="", max_length=100)
    sample_quantity: Decimal | None = None
    unit: str = Field(default="", max_length=20)
    material_id: str | None = Field(default=None, max_length=64)
    procurement_order_id: str | None = Field(default=None, max_length=64)
    site_log_id: str | None = Field(default=None, max_length=64)
    sample_note: str = Field(default="", max_length=2000)
    attachments: list[AttachmentInput] = Field(default_factory=list)

    @model_validator(mode="after")
    def _quantity(self) -> SampleInput:
        if self.sample_quantity is not None:
            self.sample_quantity = _quantity(self.sample_quantity, field="取样数量")
        return self


class SamplePatch(_NormalizedInput):
    sample_no: str | None = Field(default=None, min_length=1, max_length=64)
    plan_id: str | None = Field(default=None, max_length=64)
    sample_date: date | None = None
    sample_location: str | None = Field(default=None, max_length=200)
    sample_name: str | None = Field(default=None, min_length=1, max_length=200)
    specification: str | None = Field(default=None, max_length=100)
    batch_no: str | None = Field(default=None, max_length=100)
    sample_quantity: Decimal | None = None
    unit: str | None = Field(default=None, max_length=20)
    material_id: str | None = Field(default=None, max_length=64)
    procurement_order_id: str | None = Field(default=None, max_length=64)
    site_log_id: str | None = Field(default=None, max_length=64)
    sample_note: str | None = Field(default=None, max_length=2000)


class SampleItemInput(_NormalizedInput):
    """委托样品清单条目。"""

    sample_id: str = Field(min_length=1, max_length=64)
    sample_name: str = Field(default="", max_length=200)
    specification: str = Field(default="", max_length=100)
    batch_no: str = Field(default="", max_length=100)
    sample_quantity: Decimal | None = None
    unit: str = Field(default="", max_length=20)


class SubmitOrderInput(_NormalizedInput):
    """送检委托。"""

    order_no: str = Field(default="", max_length=64)
    agency_name: str = Field(min_length=1, max_length=200)
    agency_qualification: str = Field(default="", max_length=1000)
    order_date: date
    items: list[SampleItemInput] = Field(default_factory=list)
    test_items: str = Field(default="", max_length=2000)
    test_parameters: str = Field(default="", max_length=2000)
    submit_quantity: Decimal | None = None
    handler_name: str = Field(default="", max_length=100)
    handler_phone: str = Field(default="", max_length=50)
    submit_date: date | None = None
    expected_report_date: date | None = None
    remark: str = Field(default="", max_length=2000)
    attachments: list[AttachmentInput] = Field(default_factory=list)

    @model_validator(mode="after")
    def _quantity(self) -> SubmitOrderInput:
        if self.submit_quantity is not None:
            self.submit_quantity = _quantity(self.submit_quantity, field="委托数量")
        return self


class SubmitOrderPatch(_NormalizedInput):
    agency_name: str | None = Field(default=None, min_length=1, max_length=200)
    agency_qualification: str | None = Field(default=None, max_length=1000)
    order_date: date | None = None
    test_items: str | None = Field(default=None, max_length=2000)
    test_parameters: str | None = Field(default=None, max_length=2000)
    submit_quantity: Decimal | None = None
    handler_name: str | None = Field(default=None, max_length=100)
    handler_phone: str | None = Field(default=None, max_length=50)
    submit_date: date | None = None
    expected_report_date: date | None = None
    remark: str | None = Field(default=None, max_length=2000)


class ReportParameterInput(_NormalizedInput):
    """检测参数及结果。"""

    parameter: str = Field(min_length=1, max_length=200)
    result_value: Decimal | None = None
    unit: str = Field(default="", max_length=50)
    standard_desc: str = Field(default="", max_length=2000)
    conclusion: Literal["pass", "fail", "undetermined"] = "undetermined"

    @model_validator(mode="after")
    def _quantity(self) -> ReportParameterInput:
        if self.result_value is not None:
            self.result_value = _result(self.result_value, field="检测结果")
        return self


class TestReportInput(_NormalizedInput):
    """检测报告。"""

    report_no: str = Field(default="", max_length=64)
    order_id: str = Field(min_length=1, max_length=64)
    sample_id: str = Field(min_length=1, max_length=64)
    agency_name: str = Field(default="", max_length=200)
    report_date: date
    test_item: str = Field(default="", max_length=200)
    parameters: list[ReportParameterInput] = Field(default_factory=list)
    conclusion: Literal["pass", "fail", "undetermined"] = "undetermined"
    report_file: AttachmentInput | None = None
    review_status: Literal["pending", "reviewed"] = "pending"
    remark: str = Field(default="", max_length=2000)
    attachments: list[AttachmentInput] = Field(default_factory=list)


class TestReportPatch(_NormalizedInput):
    report_no: str | None = Field(default=None, min_length=1, max_length=64)
    agency_name: str | None = Field(default=None, max_length=200)
    report_date: date | None = None
    test_item: str | None = Field(default=None, max_length=200)
    parameters: list[ReportParameterInput] | None = None
    conclusion: Literal["pass", "fail", "undetermined"] | None = None
    report_file: AttachmentInput | None = None
    review_status: Literal["pending", "reviewed"] | None = None
    remark: str | None = Field(default=None, max_length=2000)


class NonconformityInput(_NormalizedInput):
    """不合格检测处理。"""

    report_id: str = Field(min_length=1, max_length=64)
    reason: str = Field(min_length=1, max_length=2000)
    material_name: str = Field(default="", max_length=200)
    location: str = Field(default="", max_length=200)
    quality_issue_id: str | None = Field(default=None, max_length=64)
    responsible_unit: str = Field(default="", max_length=200)
    measure: str = Field(default="", max_length=4000)
    recheck_plan: str = Field(default="", max_length=2000)
    recheck_result: str = Field(default="", max_length=2000)
    recheck_conclusion: Literal["pass", "fail", ""] = ""


class NonconformityPatch(_NormalizedInput):
    reason: str | None = Field(default=None, min_length=1, max_length=2000)
    material_name: str | None = Field(default=None, max_length=200)
    location: str | None = Field(default=None, max_length=200)
    quality_issue_id: str | None = Field(default=None, max_length=64)
    responsible_unit: str | None = Field(default=None, max_length=200)
    measure: str | None = Field(default=None, max_length=4000)
    recheck_plan: str | None = Field(default=None, max_length=2000)
    recheck_result: str | None = Field(default=None, max_length=2000)
    recheck_conclusion: Literal["pass", "fail", ""] | None = Field(default=None)


# ---------------------------------------------------------------------------
# 持久化模型
# ---------------------------------------------------------------------------

PlanStatus = Literal["active", "cancelled"]
SampleStatus = Literal[
    "draft", "sampled", "submitted", "testing", "reported", "cancelled", "returned"
]
OrderStatus = Literal["draft", "submitted", "testing", "reported", "cancelled", "returned"]
ReportConclusion = Literal["pass", "fail", "undetermined"]
NonconformityStatus = Literal["open", "rechecking", "closed"]


class StatusEvent(BaseModel):
    """通用状态事件（取样、委托、报告共用结构）。"""

    id: str
    action: str
    from_status: str | None = None
    to_status: str
    comment: str = ""
    operator: str
    created_at: datetime


class TestingPlan(BaseModel):
    id: str
    project_id: str
    plan_no: str
    wbs_task_id: str | None = None
    test_category: str
    test_item: str
    material_name: str = ""
    component: str = ""
    location: str = ""
    planned_sample_date: date | None = None
    planned_submit_date: date | None = None
    frequency: str = ""
    sample_quantity: Decimal | None = None
    responsible_team: str = ""
    responsible_unit: str = ""
    remark: str = ""
    status: PlanStatus = "active"
    created_at: datetime
    updated_at: datetime


class StandardCategory(BaseModel):
    id: str
    project_id: str
    code: str
    name: str
    description: str = ""
    created_at: datetime
    updated_at: datetime


class TestStandard(BaseModel):
    id: str
    project_id: str
    code: str
    name: str
    category_id: str | None = None
    parameters: str = ""
    unit: str = ""
    standard_desc: str = ""
    standard_no: str = ""
    standard_version: str = ""
    applicable_material: str = ""
    applicable_category: str = ""
    enabled: bool = True
    created_at: datetime
    updated_at: datetime


class SampleAttachment(BaseModel):
    id: str
    file: FileMeta
    note: str = ""
    created_at: datetime


class Sample(BaseModel):
    id: str
    project_id: str
    sample_no: str
    plan_id: str | None = None
    sample_date: date
    sample_location: str = ""
    sample_name: str
    specification: str = ""
    batch_no: str = ""
    sample_quantity: Decimal | None = None
    unit: str = ""
    material_id: str | None = None
    procurement_order_id: str | None = None
    site_log_id: str | None = None
    sample_note: str = ""
    status: SampleStatus = "draft"
    attachments: list[SampleAttachment] = Field(default_factory=list)
    events: list[StatusEvent] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class OrderSampleItem(BaseModel):
    id: str
    sample_id: str
    sample_name: str = ""
    specification: str = ""
    batch_no: str = ""
    sample_quantity: Decimal | None = None
    unit: str = ""


class SubmitOrder(BaseModel):
    id: str
    project_id: str
    order_no: str
    agency_name: str
    agency_qualification: str = ""
    order_date: date
    items: list[OrderSampleItem] = Field(default_factory=list)
    test_items: str = ""
    test_parameters: str = ""
    submit_quantity: Decimal | None = None
    handler_name: str = ""
    handler_phone: str = ""
    submit_date: date | None = None
    expected_report_date: date | None = None
    remark: str = ""
    status: OrderStatus = "draft"
    attachments: list[SampleAttachment] = Field(default_factory=list)
    events: list[StatusEvent] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class ReportParameter(BaseModel):
    id: str
    parameter: str
    result_value: Decimal | None = None
    unit: str = ""
    standard_desc: str = ""
    conclusion: ReportConclusion = "undetermined"


class TestReport(BaseModel):
    id: str
    project_id: str
    report_no: str
    order_id: str
    sample_id: str
    agency_name: str = ""
    report_date: date
    test_item: str = ""
    parameters: list[ReportParameter] = Field(default_factory=list)
    conclusion: ReportConclusion = "undetermined"
    report_file: FileMeta | None = None
    review_status: Literal["pending", "reviewed"] = "pending"
    remark: str = ""
    attachments: list[SampleAttachment] = Field(default_factory=list)
    events: list[StatusEvent] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class NonconformityEvent(BaseModel):
    id: str
    action: str
    status: NonconformityStatus
    comment: str = ""
    operator: str
    created_at: datetime


class QualityIssueBrief(BaseModel):
    """关联质量问题只读摘要，用于检测模块展示，不提供修改质量问题状态的能力。"""

    id: str
    code: str
    title: str
    status: str


class Nonconformity(BaseModel):
    id: str
    project_id: str
    report_id: str
    reason: str
    material_name: str = ""
    location: str = ""
    quality_issue_id: str | None = None
    quality_issue: QualityIssueBrief | None = None
    responsible_unit: str = ""
    measure: str = ""
    recheck_plan: str = ""
    recheck_result: str = ""
    recheck_conclusion: Literal["pass", "fail", ""] = ""
    status: NonconformityStatus = "open"
    events: list[NonconformityEvent] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------------------
# 统计模型
# ---------------------------------------------------------------------------

# 统计必须区分：没有数据、未检测、检测中、检测失败（未出报告）。
# 这些口径来自真实记录，缺失数据不得用零值伪装。
TestStage = Literal["no_data", "planned", "sampled", "submitted", "testing", "reported", "failed"]


class CategoryCount(BaseModel):
    name: str
    total: int
    pass_count: int
    fail_count: int
    undetermined_count: int


class AgencyCount(BaseModel):
    name: str
    total: int
    pass_count: int
    fail_count: int


class MaterialCount(BaseModel):
    name: str
    total: int
    pass_count: int
    fail_count: int


class LocationCount(BaseModel):
    name: str
    total: int
    pass_count: int
    fail_count: int


class TimeCount(BaseModel):
    period: str
    total: int
    pass_count: int
    fail_count: int


class TestingStatistics(BaseModel):
    plan_count: int
    pending_sample: int
    pending_submit: int
    testing_count: int
    reported_count: int
    pass_count: int
    fail_count: int
    overdue_count: int
    open_nonconformity_count: int
    by_category: list[CategoryCount]
    by_agency: list[AgencyCount]
    by_material: list[MaterialCount]
    by_location: list[LocationCount]
    by_time: list[TimeCount]
    pass_rate: Decimal | None
    fail_rate: Decimal | None
    overdue: list[TestingPlan]
    unreported: list[SubmitOrder]
    nonconformity_open: list[Nonconformity]


# ---------------------------------------------------------------------------
# 关联 Lookup（只读，用于校验项目归属）
# ---------------------------------------------------------------------------


class ProjectExists(Protocol):
    def __call__(self, project_id: str) -> bool: ...


class WbsLookup(Protocol):
    def __call__(self, project_id: str, task_id: str) -> Any: ...


class MaterialLookup(Protocol):
    def __call__(self, project_id: str, material_id: str) -> Any: ...


class ProcurementOrderLookup(Protocol):
    def __call__(self, project_id: str, order_id: str) -> Any: ...


class SiteLogLookup(Protocol):
    def __call__(self, project_id: str, log_id: str) -> Any: ...


class QualityIssueLookup(Protocol):
    def __call__(self, project_id: str, issue_id: str) -> Any: ...


class TestingRepository(Protocol):
    """检测模块仓库协议：计划、标准、取样、委托、报告、不合格与统计。"""

    def list_plans(
        self,
        project_id: str,
        *,
        test_category: str | None = None,
        status: PlanStatus | None = None,
        search: str | None = None,
    ) -> list[TestingPlan]: ...
    def get_plan(self, project_id: str, plan_id: str) -> TestingPlan: ...
    def create_plan(self, project_id: str, data: TestingPlanInput) -> TestingPlan: ...
    def update_plan(self, project_id: str, plan_id: str, data: TestingPlanPatch) -> TestingPlan: ...
    def cancel_plan(self, project_id: str, plan_id: str, comment: str) -> TestingPlan: ...

    def list_categories(
        self, project_id: str, *, search: str | None = None
    ) -> list[StandardCategory]: ...
    def get_category(self, project_id: str, category_id: str) -> StandardCategory: ...
    def create_category(self, project_id: str, data: StandardCategoryInput) -> StandardCategory: ...
    def update_category(
        self, project_id: str, category_id: str, data: StandardCategoryPatch
    ) -> StandardCategory: ...

    def list_standards(
        self,
        project_id: str,
        *,
        category_id: str | None = None,
        enabled: bool | None = None,
        search: str | None = None,
    ) -> list[TestStandard]: ...
    def get_standard(self, project_id: str, standard_id: str) -> TestStandard: ...
    def create_standard(self, project_id: str, data: TestStandardInput) -> TestStandard: ...
    def update_standard(
        self, project_id: str, standard_id: str, data: TestStandardPatch
    ) -> TestStandard: ...

    def list_samples(
        self,
        project_id: str,
        *,
        status: SampleStatus | None = None,
        search: str | None = None,
    ) -> list[Sample]: ...
    def get_sample(self, project_id: str, sample_id: str) -> Sample: ...
    def create_sample(self, project_id: str, data: SampleInput) -> Sample: ...
    def update_sample(self, project_id: str, sample_id: str, data: SamplePatch) -> Sample: ...
    def advance_sample(
        self, project_id: str, sample_id: str, target: SampleStatus, comment: str
    ) -> Sample: ...

    def list_orders(
        self,
        project_id: str,
        *,
        status: OrderStatus | None = None,
        search: str | None = None,
    ) -> list[SubmitOrder]: ...
    def get_order(self, project_id: str, order_id: str) -> SubmitOrder: ...
    def create_order(self, project_id: str, data: SubmitOrderInput) -> SubmitOrder: ...
    def update_order(
        self, project_id: str, order_id: str, data: SubmitOrderPatch
    ) -> SubmitOrder: ...
    def advance_order(
        self, project_id: str, order_id: str, target: OrderStatus, comment: str
    ) -> SubmitOrder: ...

    def list_reports(
        self,
        project_id: str,
        *,
        conclusion: ReportConclusion | None = None,
        search: str | None = None,
    ) -> list[TestReport]: ...
    def get_report(self, project_id: str, report_id: str) -> TestReport: ...
    def create_report(self, project_id: str, data: TestReportInput) -> TestReport: ...
    def update_report(
        self, project_id: str, report_id: str, data: TestReportPatch
    ) -> TestReport: ...

    def list_nonconformities(
        self, project_id: str, *, status: NonconformityStatus | None = None
    ) -> list[Nonconformity]: ...
    def get_nonconformity(self, project_id: str, nc_id: str) -> Nonconformity: ...
    def create_nonconformity(self, project_id: str, data: NonconformityInput) -> Nonconformity: ...
    def update_nonconformity(
        self, project_id: str, nc_id: str, data: NonconformityPatch
    ) -> Nonconformity: ...
    def start_recheck(self, project_id: str, nc_id: str, comment: str) -> Nonconformity: ...
    def close_nonconformity(self, project_id: str, nc_id: str, comment: str) -> Nonconformity: ...

    def statistics(self, project_id: str) -> TestingStatistics: ...


# ---------------------------------------------------------------------------
# 状态机辅助
# ---------------------------------------------------------------------------

# 合法流转表：from -> set(to)
_SAMPLE_TRANSITIONS: dict[SampleStatus, set[SampleStatus]] = {
    "draft": {"sampled", "cancelled"},
    "sampled": {"submitted", "cancelled"},
    "submitted": {"testing", "returned", "cancelled"},
    "testing": {"reported", "returned", "cancelled"},
    "reported": set(),
    "cancelled": set(),
    "returned": {"submitted", "cancelled"},
}

_ORDER_TRANSITIONS: dict[OrderStatus, set[OrderStatus]] = {
    "draft": {"submitted", "cancelled"},
    "submitted": {"testing", "returned", "cancelled"},
    "testing": {"reported", "returned", "cancelled"},
    "reported": set(),
    "cancelled": set(),
    "returned": {"submitted", "cancelled"},
}


def _validate_transition(
    status: str, target: str, table: dict[Any, Any], *, entity: str
) -> None:
    """校验合法流转；重复目标（已在目标态）抛冲突，非法流转抛业务规则。"""
    if status == target:
        raise ConflictError(f"{entity}已处于{target}状态，禁止重复操作")
    allowed = table.get(status, set())
    if target not in allowed:
        raise BusinessRuleError(f"当前状态 {status} 不允许流转到 {target}")


def _make_event(
    action: str,
    from_status: str | None,
    to_status: str,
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


def _stage_of_sample(status: SampleStatus) -> TestStage:
    """把取样状态映射为统计阶段；已报告由报告结论决定，失败单独标记。"""
    if status == "draft":
        return "planned"
    if status == "sampled":
        return "sampled"
    if status == "submitted":
        return "submitted"
    if status == "testing":
        return "testing"
    if status == "reported":
        return "reported"
    return "failed"


def _stage_of_order(status: OrderStatus) -> TestStage:
    if status == "draft":
        return "planned"
    if status == "submitted":
        return "submitted"
    if status == "testing":
        return "testing"
    if status == "reported":
        return "reported"
    return "failed"


# ---------------------------------------------------------------------------
# InMemory Repository
# ---------------------------------------------------------------------------


class InMemoryTestingRepository:
    """试验检测内存仓库。

    - 每个项目一个 bucket，严格 project_id 隔离。
    - 关联数据仅通过只读 lookup 校验项目归属，不修改上游。
    - 实例持有 RLock，所有读写与编号生成/写入、状态检查/更新/事件追加均在同一临界区内。
    - 对外返回 Pydantic 深拷贝，不暴露内部可变对象。
    """

    def __init__(
        self,
        *,
        project_exists: ProjectExists,
        wbs_lookup: WbsLookup | None = None,
        material_lookup: MaterialLookup | None = None,
        procurement_lookup: ProcurementOrderLookup | None = None,
        site_log_lookup: SiteLogLookup | None = None,
        quality_lookup: QualityIssueLookup | None = None,
    ) -> None:
        self._lock = RLock()
        self._plans: dict[str, dict[str, TestingPlan]] = {}
        self._categories: dict[str, dict[str, StandardCategory]] = {}
        self._standards: dict[str, dict[str, TestStandard]] = {}
        self._samples: dict[str, dict[str, Sample]] = {}
        self._orders: dict[str, dict[str, SubmitOrder]] = {}
        self._reports: dict[str, dict[str, TestReport]] = {}
        self._nonconformities: dict[str, dict[str, Nonconformity]] = {}
        self._project_exists = project_exists
        self._wbs_lookup = wbs_lookup
        self._material_lookup = material_lookup
        self._procurement_lookup = procurement_lookup
        self._site_log_lookup = site_log_lookup
        self._quality_lookup = quality_lookup

    # ---- bucket helpers ----
    def _bucket(self, store: dict[str, dict[str, Any]], project_id: str) -> dict[str, Any]:
        return store.setdefault(project_id, {})

    def _require_project(self, project_id: str) -> None:
        if not self._project_exists(project_id):
            raise NotFoundError("项目不存在")

    def _require(
        self, store: dict[str, dict[str, Any]], project_id: str, record_id: str, label: str
    ) -> Any:
        bucket = self._bucket(store, project_id)
        record = bucket.get(record_id)
        if record is None:
            raise NotFoundError(f"{label}不存在或不属于当前项目")
        return record

    # ---- 关联项目归属校验（只读） ----
    def _check_wbs(self, project_id: str, task_id: str | None) -> None:
        if task_id and self._wbs_lookup:
            try:
                self._wbs_lookup(project_id, task_id)
            except NotFoundError as exc:
                raise BusinessRuleError("关联 WBS 任务不存在或不属于当前项目") from exc

    def _check_material(self, project_id: str, material_id: str | None) -> None:
        if material_id and self._material_lookup:
            try:
                self._material_lookup(project_id, material_id)
            except NotFoundError as exc:
                raise BusinessRuleError("关联物料不存在或不属于当前项目") from exc

    def _check_procurement(self, project_id: str, order_id: str | None) -> None:
        if order_id and self._procurement_lookup:
            try:
                self._procurement_lookup(project_id, order_id)
            except NotFoundError as exc:
                raise BusinessRuleError("关联采购批次不存在或不属于当前项目") from exc

    def _check_site_log(self, project_id: str, log_id: str | None) -> None:
        if not log_id:
            return
        if not self._site_log_lookup:
            # 无法校验施工日志存在性与项目归属时明确失败，不得静默接受非法关联
            raise BusinessRuleError("施工日志校验不可用，无法关联施工日志")
        try:
            self._site_log_lookup(project_id, log_id)
        except NotFoundError as exc:
            raise BusinessRuleError("关联施工日志不存在或不属于当前项目") from exc

    def _check_quality(self, project_id: str, issue_id: str | None) -> None:
        if issue_id and self._quality_lookup:
            try:
                self._quality_lookup(project_id, issue_id)
            except NotFoundError as exc:
                raise BusinessRuleError("关联质量问题不存在或不属于当前项目") from exc

    def _with_quality_issue(self, nc: Nonconformity, project_id: str) -> Nonconformity:
        """在返回给调用方前，附带关联质量问题的只读摘要（编号、标题、状态）。

        仅用于展示，不提供任何修改质量问题状态的能力；质量问题归属由 _check_quality 保证。
        """
        if not nc.quality_issue_id or not self._quality_lookup:
            return nc
        try:
            issue = self._quality_lookup(project_id, nc.quality_issue_id)
        except NotFoundError:
            return nc
        brief = QualityIssueBrief(
            id=getattr(issue, "id", ""),
            code=getattr(issue, "code", ""),
            title=getattr(issue, "title", ""),
            status=getattr(issue, "status", ""),
        )
        return nc.model_copy(update={"quality_issue": brief})

    def _check_category(self, project_id: str, category_id: str | None) -> None:
        if category_id:
            self._require(self._categories, project_id, category_id, "检测项目分类")

    def _check_plan(self, project_id: str, plan_id: str | None) -> None:
        if plan_id:
            self._require(self._plans, project_id, plan_id, "检测计划")

    def _check_sample(self, project_id: str, sample_id: str) -> Sample:
        return self._require(self._samples, project_id, sample_id, "样品")

    def _check_order(self, project_id: str, order_id: str) -> SubmitOrder:
        return self._require(self._orders, project_id, order_id, "送检委托")

    def _check_report(self, project_id: str, report_id: str) -> TestReport:
        return self._require(self._reports, project_id, report_id, "检测报告")

    # ---- 编号生成（项目内唯一，临界区内调用） ----
    def _next_no(self, bucket: dict[str, Any], prefix: str, attr: str = "plan_no") -> str:
        existing = [getattr(record, attr) for record in bucket.values()]
        return f"{prefix}-{_next_code(existing)}"

    def _ensure_unique_no(
        self, bucket: dict[str, Any], attr: str, no: str, *, exclude_id: str | None = None
    ) -> None:
        """校验编号在项目内唯一（去首尾空格、不区分大小写），冲突抛 ConflictError。

        必须在持有 RLock 的临界区内调用，与写入共享同一把锁，避免并发竞态。
        """
        normalized = _normalize_no(no)
        for record in bucket.values():
            if record.id == exclude_id:
                continue
            if _normalize_no(getattr(record, attr)) == normalized:
                raise ConflictError(f"{attr} 编号 {no} 在当前项目内已存在")

    def _validate_report_consistency(
        self, parameters: list[ReportParameter], conclusion: str
    ) -> None:
        """整体判定与参数判定保持一致。

        - 只要任一参数结论为 fail，整体结论必须为 fail。
        - 整体 pass 必须：参数非空、每个参数有有效数值、每个参数结论均为 pass。
        - 存在 undetermined / 缺失数值 / 空参数列表时不得整体 pass。
        """
        has_fail = any(item.conclusion == "fail" for item in parameters)
        if has_fail and conclusion != "fail":
            raise BusinessRuleError("存在不合格参数，整体结论必须为不合格")
        if conclusion != "pass":
            return
        if not parameters:
            raise BusinessRuleError("整体判定为合格必须有检测参数")
        for item in parameters:
            if item.result_value is None:
                raise BusinessRuleError(f"参数「{item.parameter}」缺失检测数值，不得判定整体合格")
            if item.conclusion != "pass":
                raise BusinessRuleError(
                    f"参数「{item.parameter}」结论为 {item.conclusion}，不得判定整体合格"
                )

    # ---- 检测计划 CRUD ----
    def list_plans(
        self,
        project_id: str,
        *,
        test_category: str | None = None,
        status: PlanStatus | None = None,
        search: str | None = None,
    ) -> list[TestingPlan]:
        with self._lock:
            self._require_project(project_id)
            items = list(self._bucket(self._plans, project_id).values())
            if test_category is not None:
                items = [item for item in items if item.test_category == test_category]
            if status is not None:
                items = [item for item in items if item.status == status]
            if search:
                needle = search.lower()
                items = [
                    item
                    for item in items
                    if needle in item.plan_no.lower()
                    or needle in item.test_item.lower()
                    or needle in item.material_name.lower()
                    or needle in item.location.lower()
                    or needle in item.responsible_team.lower()
                ]
            items = sorted(items, key=lambda item: item.created_at, reverse=True)
            return [TestingPlan.model_validate(item.model_dump()) for item in items]

    def get_plan(self, project_id: str, plan_id: str) -> TestingPlan:
        with self._lock:
            self._require_project(project_id)
            return TestingPlan.model_validate(
                self._require(self._plans, project_id, plan_id, "检测计划").model_dump()
            )

    def create_plan(self, project_id: str, data: TestingPlanInput) -> TestingPlan:
        if data.project_id and data.project_id != project_id:
            raise BusinessRuleError("请求项目与计划项目不一致")
        with self._lock:
            self._require_project(project_id)
            bucket = self._bucket(self._plans, project_id)
            self._check_wbs(project_id, data.wbs_task_id)
            now = _now()
            plan_no = data.plan_no or self._next_no(bucket, "PLAN")
            if data.plan_no:
                self._ensure_unique_no(bucket, "plan_no", plan_no)
            plan = TestingPlan(
                id=_new_id("plan"),
                project_id=project_id,
                plan_no=plan_no,
                wbs_task_id=data.wbs_task_id,
                test_category=data.test_category,
                test_item=data.test_item,
                material_name=data.material_name,
                component=data.component,
                location=data.location,
                planned_sample_date=data.planned_sample_date,
                planned_submit_date=data.planned_submit_date,
                frequency=data.frequency,
                sample_quantity=data.sample_quantity,
                responsible_team=data.responsible_team,
                responsible_unit=data.responsible_unit,
                remark=data.remark,
                status="active",
                created_at=now,
                updated_at=now,
            )
            bucket[plan.id] = plan
            return TestingPlan.model_validate(plan.model_dump())

    def update_plan(self, project_id: str, plan_id: str, data: TestingPlanPatch) -> TestingPlan:
        with self._lock:
            self._require_project(project_id)
            plan = self._require(self._plans, project_id, plan_id, "检测计划")
            if plan.status == "cancelled":
                raise BusinessRuleError("已取消检测计划禁止编辑")
            patch = data.model_dump(exclude_unset=True)
            if "wbs_task_id" in patch:
                self._check_wbs(project_id, patch["wbs_task_id"])
            if "sample_quantity" in patch and patch["sample_quantity"] is not None:
                patch["sample_quantity"] = _quantity(
                    patch["sample_quantity"], field="检测频次/数量"
                )
            if "plan_no" in patch and patch["plan_no"] is not None:
                self._ensure_unique_no(
                    self._bucket(self._plans, project_id), "plan_no", patch["plan_no"],
                    exclude_id=plan.id,
                )
            for field, value in patch.items():
                setattr(plan, field, value)
            plan.updated_at = _now()
            return TestingPlan.model_validate(plan.model_dump())

    def cancel_plan(self, project_id: str, plan_id: str, comment: str) -> TestingPlan:
        with self._lock:
            self._require_project(project_id)
            plan = self._require(self._plans, project_id, plan_id, "检测计划")
            if plan.status == "cancelled":
                raise ConflictError("检测计划已取消，禁止重复操作")
            plan.status = "cancelled"
            plan.updated_at = _now()
            return TestingPlan.model_validate(plan.model_dump())

    # ---- 检测项目分类 ----
    def list_categories(
        self, project_id: str, *, search: str | None = None
    ) -> list[StandardCategory]:
        with self._lock:
            self._require_project(project_id)
            items = list(self._bucket(self._categories, project_id).values())
            if search:
                needle = search.lower()
                items = [
                    item
                    for item in items
                    if needle in item.code.lower() or needle in item.name.lower()
                ]
            items = sorted(items, key=lambda item: item.code)
            return [StandardCategory.model_validate(item.model_dump()) for item in items]

    def get_category(self, project_id: str, category_id: str) -> StandardCategory:
        with self._lock:
            self._require_project(project_id)
            return StandardCategory.model_validate(
                self._require(
                    self._categories, project_id, category_id, "检测项目分类"
                ).model_dump()
            )

    def create_category(self, project_id: str, data: StandardCategoryInput) -> StandardCategory:
        with self._lock:
            self._require_project(project_id)
            bucket = self._bucket(self._categories, project_id)
            for existing in bucket.values():
                if existing.code == data.code:
                    raise ConflictError("检测项目分类编码已存在")
            now = _now()
            category = StandardCategory(
                id=_new_id("cat"),
                project_id=project_id,
                code=data.code,
                name=data.name,
                description=data.description,
                created_at=now,
                updated_at=now,
            )
            bucket[category.id] = category
            return StandardCategory.model_validate(category.model_dump())

    def update_category(
        self, project_id: str, category_id: str, data: StandardCategoryPatch
    ) -> StandardCategory:
        with self._lock:
            self._require_project(project_id)
            category = self._require(self._categories, project_id, category_id, "检测项目分类")
            patch = data.model_dump(exclude_unset=True)
            for field, value in patch.items():
                setattr(category, field, value)
            category.updated_at = _now()
            return StandardCategory.model_validate(category.model_dump())

    # ---- 检测项目与检测标准 ----
    def list_standards(
        self,
        project_id: str,
        *,
        category_id: str | None = None,
        enabled: bool | None = None,
        search: str | None = None,
    ) -> list[TestStandard]:
        with self._lock:
            self._require_project(project_id)
            items = list(self._bucket(self._standards, project_id).values())
            if category_id is not None:
                items = [item for item in items if item.category_id == category_id]
            if enabled is not None:
                items = [item for item in items if item.enabled is enabled]
            if search:
                needle = search.lower()
                items = [
                    item
                    for item in items
                    if needle in item.code.lower()
                    or needle in item.name.lower()
                    or needle in item.standard_no.lower()
                ]
            items = sorted(items, key=lambda item: (item.code, item.name))
            return [TestStandard.model_validate(item.model_dump()) for item in items]

    def get_standard(self, project_id: str, standard_id: str) -> TestStandard:
        with self._lock:
            self._require_project(project_id)
            return TestStandard.model_validate(
                self._require(self._standards, project_id, standard_id, "检测标准").model_dump()
            )

    def create_standard(self, project_id: str, data: TestStandardInput) -> TestStandard:
        with self._lock:
            self._require_project(project_id)
            bucket = self._bucket(self._standards, project_id)
            for existing in bucket.values():
                if existing.code == data.code:
                    raise ConflictError("检测标准编码已存在")
            self._check_category(project_id, data.category_id)
            now = _now()
            standard = TestStandard(
                id=_new_id("std"),
                project_id=project_id,
                code=data.code,
                name=data.name,
                category_id=data.category_id,
                parameters=data.parameters,
                unit=data.unit,
                standard_desc=data.standard_desc,
                standard_no=data.standard_no,
                standard_version=data.standard_version,
                applicable_material=data.applicable_material,
                applicable_category=data.applicable_category,
                enabled=data.enabled,
                created_at=now,
                updated_at=now,
            )
            bucket[standard.id] = standard
            return TestStandard.model_validate(standard.model_dump())

    def update_standard(
        self, project_id: str, standard_id: str, data: TestStandardPatch
    ) -> TestStandard:
        with self._lock:
            self._require_project(project_id)
            standard = self._require(self._standards, project_id, standard_id, "检测标准")
            patch = data.model_dump(exclude_unset=True)
            if "category_id" in patch:
                self._check_category(project_id, patch["category_id"])
            for field, value in patch.items():
                setattr(standard, field, value)
            standard.updated_at = _now()
            return TestStandard.model_validate(standard.model_dump())

    # ---- 取样管理 ----
    def list_samples(
        self,
        project_id: str,
        *,
        status: SampleStatus | None = None,
        search: str | None = None,
    ) -> list[Sample]:
        with self._lock:
            self._require_project(project_id)
            items = list(self._bucket(self._samples, project_id).values())
            if status is not None:
                items = [item for item in items if item.status == status]
            if search:
                needle = search.lower()
                items = [
                    item
                    for item in items
                    if needle in item.sample_no.lower()
                    or needle in item.sample_name.lower()
                    or needle in item.batch_no.lower()
                    or needle in item.sample_location.lower()
                ]
            items = sorted(items, key=lambda item: (item.sample_date, item.sample_no), reverse=True)
            return [Sample.model_validate(item.model_dump()) for item in items]

    def get_sample(self, project_id: str, sample_id: str) -> Sample:
        with self._lock:
            self._require_project(project_id)
            return Sample.model_validate(
                self._require(self._samples, project_id, sample_id, "样品").model_dump()
            )

    def create_sample(self, project_id: str, data: SampleInput) -> Sample:
        with self._lock:
            self._require_project(project_id)
            bucket = self._bucket(self._samples, project_id)
            self._check_plan(project_id, data.plan_id)
            self._check_material(project_id, data.material_id)
            self._check_procurement(project_id, data.procurement_order_id)
            self._check_site_log(project_id, data.site_log_id)
            sample_no = data.sample_no or self._next_no(bucket, "SMP", "sample_no")
            if data.sample_no:
                self._ensure_unique_no(bucket, "sample_no", sample_no)
            now = _now()
            attachments = [
                SampleAttachment(
                    id=_new_id("att"),
                    file=FileMeta(
                        name=att.file_name,
                        content_type=att.content_type,
                        storage_key=att.storage_key,
                        size=att.size,
                    ),
                    note=att.note,
                    created_at=now,
                )
                for att in data.attachments
            ]
            sample = Sample(
                id=_new_id("smp"),
                project_id=project_id,
                sample_no=sample_no,
                plan_id=data.plan_id,
                sample_date=data.sample_date,
                sample_location=data.sample_location,
                sample_name=data.sample_name,
                specification=data.specification,
                batch_no=data.batch_no,
                sample_quantity=data.sample_quantity,
                unit=data.unit,
                material_id=data.material_id,
                procurement_order_id=data.procurement_order_id,
                site_log_id=data.site_log_id,
                sample_note=data.sample_note,
                status="draft",
                attachments=attachments,
                events=[_make_event("create", None, "draft", "创建取样记录", created_at=now)],
                created_at=now,
                updated_at=now,
            )
            bucket[sample.id] = sample
            return Sample.model_validate(sample.model_dump())

    def update_sample(self, project_id: str, sample_id: str, data: SamplePatch) -> Sample:
        with self._lock:
            self._require_project(project_id)
            sample = self._require(self._samples, project_id, sample_id, "样品")
            if sample.status not in ("draft", "returned"):
                raise BusinessRuleError("仅草稿或退回样品可编辑")
            patch = data.model_dump(exclude_unset=True)
            for ref_field, checker in (
                ("plan_id", self._check_plan),
                ("material_id", self._check_material),
                ("procurement_order_id", self._check_procurement),
                ("site_log_id", self._check_site_log),
            ):
                if ref_field in patch:
                    checker(project_id, patch[ref_field])
            if "sample_quantity" in patch and patch["sample_quantity"] is not None:
                patch["sample_quantity"] = _quantity(patch["sample_quantity"], field="取样数量")
            if "sample_no" in patch and patch["sample_no"] is not None:
                self._ensure_unique_no(
                    self._bucket(self._samples, project_id), "sample_no", patch["sample_no"],
                    exclude_id=sample.id,
                )
            for field, value in patch.items():
                setattr(sample, field, value)
            sample.updated_at = _now()
            return Sample.model_validate(sample.model_dump())

    # ---- 送检委托 ----
    def list_orders(
        self,
        project_id: str,
        *,
        status: OrderStatus | None = None,
        search: str | None = None,
    ) -> list[SubmitOrder]:
        with self._lock:
            self._require_project(project_id)
            items = list(self._bucket(self._orders, project_id).values())
            if status is not None:
                items = [item for item in items if item.status == status]
            if search:
                needle = search.lower()
                items = [
                    item
                    for item in items
                    if needle in item.order_no.lower()
                    or needle in item.agency_name.lower()
                    or needle in item.test_items.lower()
                    or needle in item.handler_name.lower()
                ]
            items = sorted(items, key=lambda item: (item.order_date, item.order_no), reverse=True)
            return [SubmitOrder.model_validate(item.model_dump()) for item in items]

    def get_order(self, project_id: str, order_id: str) -> SubmitOrder:
        with self._lock:
            self._require_project(project_id)
            return SubmitOrder.model_validate(
                self._require(self._orders, project_id, order_id, "送检委托").model_dump()
            )

    def create_order(self, project_id: str, data: SubmitOrderInput) -> SubmitOrder:
        with self._lock:
            self._require_project(project_id)
            bucket = self._bucket(self._orders, project_id)
            for item in data.items:
                sample = self._check_sample(project_id, item.sample_id)
                if sample.status in ("cancelled",):
                    raise BusinessRuleError("已取消样品不能委托送检")
            now = _now()
            order_no = data.order_no or self._next_no(bucket, "ORD", "order_no")
            if data.order_no:
                self._ensure_unique_no(bucket, "order_no", order_no)
            order_items = [
                OrderSampleItem(
                    id=_new_id("osi"),
                    sample_id=item.sample_id,
                    sample_name=item.sample_name,
                    specification=item.specification,
                    batch_no=item.batch_no,
                    sample_quantity=item.sample_quantity,
                    unit=item.unit,
                )
                for item in data.items
            ]
            attachments = [
                SampleAttachment(
                    id=_new_id("att"),
                    file=FileMeta(
                        name=att.file_name,
                        content_type=att.content_type,
                        storage_key=att.storage_key,
                        size=att.size,
                    ),
                    note=att.note,
                    created_at=now,
                )
                for att in data.attachments
            ]
            order = SubmitOrder(
                id=_new_id("ord"),
                project_id=project_id,
                order_no=order_no,
                agency_name=data.agency_name,
                agency_qualification=data.agency_qualification,
                order_date=data.order_date,
                items=order_items,
                test_items=data.test_items,
                test_parameters=data.test_parameters,
                submit_quantity=data.submit_quantity,
                handler_name=data.handler_name,
                handler_phone=data.handler_phone,
                submit_date=data.submit_date,
                expected_report_date=data.expected_report_date,
                remark=data.remark,
                status="draft",
                attachments=attachments,
                events=[_make_event("create", None, "draft", "创建送检委托", created_at=now)],
                created_at=now,
                updated_at=now,
            )
            bucket[order.id] = order
            return SubmitOrder.model_validate(order.model_dump())

    def update_order(self, project_id: str, order_id: str, data: SubmitOrderPatch) -> SubmitOrder:
        with self._lock:
            self._require_project(project_id)
            order = self._require(self._orders, project_id, order_id, "送检委托")
            if order.status not in ("draft", "returned"):
                raise BusinessRuleError("仅草稿或退回委托可编辑")
            patch = data.model_dump(exclude_unset=True)
            if "submit_quantity" in patch and patch["submit_quantity"] is not None:
                patch["submit_quantity"] = _quantity(patch["submit_quantity"], field="委托数量")
            if "order_no" in patch and patch["order_no"] is not None:
                self._ensure_unique_no(
                    self._bucket(self._orders, project_id), "order_no", patch["order_no"],
                    exclude_id=order.id,
                )
            for field, value in patch.items():
                setattr(order, field, value)
            order.updated_at = _now()
            return SubmitOrder.model_validate(order.model_dump())

    # ---- 检测报告 ----
    def list_reports(
        self,
        project_id: str,
        *,
        conclusion: ReportConclusion | None = None,
        search: str | None = None,
    ) -> list[TestReport]:
        with self._lock:
            self._require_project(project_id)
            items = list(self._bucket(self._reports, project_id).values())
            if conclusion is not None:
                items = [item for item in items if item.conclusion == conclusion]
            if search:
                needle = search.lower()
                items = [
                    item
                    for item in items
                    if needle in item.report_no.lower()
                    or needle in item.agency_name.lower()
                    or needle in item.test_item.lower()
                ]
            items = sorted(items, key=lambda item: (item.report_date, item.report_no), reverse=True)
            return [TestReport.model_validate(item.model_dump()) for item in items]

    def get_report(self, project_id: str, report_id: str) -> TestReport:
        with self._lock:
            self._require_project(project_id)
            return TestReport.model_validate(
                self._require(self._reports, project_id, report_id, "检测报告").model_dump()
            )

    def create_report(self, project_id: str, data: TestReportInput) -> TestReport:
        with self._lock:
            self._require_project(project_id)
            bucket = self._bucket(self._reports, project_id)
            order = self._check_order(project_id, data.order_id)
            sample = self._check_sample(project_id, data.sample_id)
            if order.status == "cancelled":
                raise BusinessRuleError("已取消委托不能登记报告")
            if sample.status == "cancelled":
                raise BusinessRuleError("已取消样品不能登记报告")
            if data.review_status == "reviewed":
                raise BusinessRuleError("普通登记报告不得直接标记为已复核")
            now = _now()
            report_no = data.report_no or self._next_no(bucket, "RPT", "report_no")
            if data.report_no:
                self._ensure_unique_no(bucket, "report_no", report_no)
            report_file = (
                FileMeta(
                    name=data.report_file.file_name,
                    content_type=data.report_file.content_type,
                    storage_key=data.report_file.storage_key,
                    size=data.report_file.size,
                )
                if data.report_file
                else None
            )
            parameters = [
                ReportParameter(
                    id=_new_id("rp"),
                    parameter=item.parameter,
                    result_value=item.result_value,
                    unit=item.unit,
                    standard_desc=item.standard_desc,
                    conclusion=item.conclusion,
                )
                for item in data.parameters
            ]
            attachments = [
                SampleAttachment(
                    id=_new_id("att"),
                    file=FileMeta(
                        name=att.file_name,
                        content_type=att.content_type,
                        storage_key=att.storage_key,
                        size=att.size,
                    ),
                    note=att.note,
                    created_at=now,
                )
                for att in data.attachments
            ]
            self._validate_report_consistency(parameters, data.conclusion)
            report = TestReport(
                id=_new_id("rpt"),
                project_id=project_id,
                report_no=report_no,
                order_id=data.order_id,
                sample_id=data.sample_id,
                agency_name=data.agency_name or order.agency_name,
                report_date=data.report_date,
                test_item=data.test_item,
                parameters=parameters,
                conclusion=data.conclusion,
                report_file=report_file,
                review_status=data.review_status,
                remark=data.remark,
                attachments=attachments,
                events=[_make_event("create", None, "reported", "登记检测报告", created_at=now)],
                created_at=now,
                updated_at=now,
            )
            bucket[report.id] = report
            return TestReport.model_validate(report.model_dump())

    def update_report(self, project_id: str, report_id: str, data: TestReportPatch) -> TestReport:
        with self._lock:
            self._require_project(project_id)
            report = self._require(self._reports, project_id, report_id, "检测报告")
            if report.review_status == "reviewed":
                raise BusinessRuleError("已复核报告禁止修改")
            patch = data.model_dump(exclude_unset=True)
            if "review_status" in patch:
                raise BusinessRuleError("普通编辑不得修改报告复核状态")
            if "parameters" in patch and patch["parameters"] is not None:
                normalized_params: list[ReportParameter] = []
                for item in patch["parameters"]:
                    if isinstance(item, dict):
                        item = ReportParameterInput(**item)
                    normalized_params.append(
                        ReportParameter(
                            id=_new_id("rp"),
                            parameter=item.parameter,
                            result_value=item.result_value,
                            unit=item.unit,
                            standard_desc=item.standard_desc,
                            conclusion=item.conclusion,
                        )
                    )
                patch["parameters"] = normalized_params
            if "report_file" in patch and patch["report_file"] is not None:
                patch["report_file"] = FileMeta(
                    name=patch["report_file"].file_name,
                    content_type=patch["report_file"].content_type,
                    storage_key=patch["report_file"].storage_key,
                    size=patch["report_file"].size,
                )
            if "report_no" in patch and patch["report_no"] is not None:
                self._ensure_unique_no(
                    self._bucket(self._reports, project_id), "report_no", patch["report_no"],
                    exclude_id=report.id,
                )
            merged_parameters = patch.get("parameters", report.parameters)
            merged_conclusion = patch.get("conclusion", report.conclusion)
            self._validate_report_consistency(merged_parameters, merged_conclusion)
            for field, value in patch.items():
                setattr(report, field, value)
            report.updated_at = _now()
            return TestReport.model_validate(report.model_dump())

    # ---- 不合格检测处理 ----
    def list_nonconformities(
        self, project_id: str, *, status: NonconformityStatus | None = None
    ) -> list[Nonconformity]:
        with self._lock:
            self._require_project(project_id)
            items = list(self._bucket(self._nonconformities, project_id).values())
            if status is not None:
                items = [item for item in items if item.status == status]
            items = sorted(items, key=lambda item: item.created_at, reverse=True)
            return [
                Nonconformity.model_validate(
                    self._with_quality_issue(item, project_id).model_dump()
                )
                for item in items
            ]

    def get_nonconformity(self, project_id: str, nc_id: str) -> Nonconformity:
        with self._lock:
            self._require_project(project_id)
            nc = self._require(self._nonconformities, project_id, nc_id, "不合格处理")
            return Nonconformity.model_validate(
                self._with_quality_issue(nc, project_id).model_dump()
            )

    def create_nonconformity(self, project_id: str, data: NonconformityInput) -> Nonconformity:
        with self._lock:
            self._require_project(project_id)
            bucket = self._bucket(self._nonconformities, project_id)
            report = self._check_report(project_id, data.report_id)
            if report.conclusion != "fail":
                raise BusinessRuleError("仅不合格报告可登记不合格处理")
            self._check_quality(project_id, data.quality_issue_id)
            now = _now()
            nc = Nonconformity(
                id=_new_id("nc"),
                project_id=project_id,
                report_id=data.report_id,
                reason=data.reason,
                material_name=data.material_name or report.test_item,
                location=data.location,
                quality_issue_id=data.quality_issue_id,
                responsible_unit=data.responsible_unit,
                measure=data.measure,
                recheck_plan=data.recheck_plan,
                recheck_result=data.recheck_result,
                recheck_conclusion=data.recheck_conclusion,
                status="open",
                events=[
                    NonconformityEvent(
                        id=_new_id("ncr"),
                        action="open",
                        status="open",
                        comment="登记不合格处理",
                        operator=_operator_label(),
                        created_at=now,
                    )
                ],
                created_at=now,
                updated_at=now,
            )
            bucket[nc.id] = nc
            return Nonconformity.model_validate(
                self._with_quality_issue(nc, project_id).model_dump()
            )

    def update_nonconformity(
        self, project_id: str, nc_id: str, data: NonconformityPatch
    ) -> Nonconformity:
        with self._lock:
            self._require_project(project_id)
            nc = self._require(self._nonconformities, project_id, nc_id, "不合格处理")
            if nc.status == "closed":
                raise BusinessRuleError("已关闭不合格处理禁止编辑")
            patch = data.model_dump(exclude_unset=True)
            if "quality_issue_id" in patch:
                self._check_quality(project_id, patch["quality_issue_id"])
            for field, value in patch.items():
                setattr(nc, field, value)
            nc.updated_at = _now()
            return Nonconformity.model_validate(
                self._with_quality_issue(nc, project_id).model_dump()
            )

    def start_recheck(self, project_id: str, nc_id: str, comment: str) -> Nonconformity:
        with self._lock:
            self._require_project(project_id)
            nc = self._require(self._nonconformities, project_id, nc_id, "不合格处理")
            _validate_transition(
                nc.status, "rechecking", {"open": {"rechecking"}}, entity="不合格处理"
            )
            nc.status = "rechecking"
            nc.events.append(
                NonconformityEvent(
                    id=_new_id("ncr"),
                    action="start_recheck",
                    status="rechecking",
                    comment=comment,
                    operator=_operator_label(),
                    created_at=_now(),
                )
            )
            nc.updated_at = _now()
            return Nonconformity.model_validate(
                self._with_quality_issue(nc, project_id).model_dump()
            )

    def close_nonconformity(self, project_id: str, nc_id: str, comment: str) -> Nonconformity:
        with self._lock:
            self._require_project(project_id)
            nc = self._require(self._nonconformities, project_id, nc_id, "不合格处理")
            if nc.recheck_conclusion != "pass":
                raise BusinessRuleError("复检未通过，不得关闭不合格处理")
            _validate_transition(
                nc.status, "closed", {"rechecking": {"closed"}}, entity="不合格处理"
            )
            nc.status = "closed"
            nc.events.append(
                NonconformityEvent(
                    id=_new_id("ncr"),
                    action="close",
                    status="closed",
                    comment=comment,
                    operator=_operator_label(),
                    created_at=_now(),
                )
            )
            nc.updated_at = _now()
            return Nonconformity.model_validate(
                self._with_quality_issue(nc, project_id).model_dump()
            )

    # ---- 状态流转：取样 ----
    def advance_sample(
        self, project_id: str, sample_id: str, target: SampleStatus, comment: str
    ) -> Sample:
        with self._lock:
            self._require_project(project_id)
            sample = self._require(self._samples, project_id, sample_id, "样品")
            _validate_transition(sample.status, target, _SAMPLE_TRANSITIONS, entity="样品")
            from_status = sample.status
            sample.status = target
            sample.events.append(
                _make_event("advance", from_status, target, comment or f"流转到{target}")
            )
            sample.updated_at = _now()
            return Sample.model_validate(sample.model_dump())

    # ---- 状态流转：委托 ----
    def advance_order(
        self, project_id: str, order_id: str, target: OrderStatus, comment: str
    ) -> SubmitOrder:
        with self._lock:
            self._require_project(project_id)
            order = self._require(self._orders, project_id, order_id, "送检委托")
            _validate_transition(order.status, target, _ORDER_TRANSITIONS, entity="送检委托")
            from_status = order.status
            order.status = target
            order.events.append(
                _make_event("advance", from_status, target, comment or f"流转到{target}")
            )
            order.updated_at = _now()
            return SubmitOrder.model_validate(order.model_dump())

    # ---- 统计（真实记录，区分 no_data / 未检测 / 检测中 / 检测失败） ----
    def statistics(self, project_id: str) -> TestingStatistics:
        with self._lock:
            self._require_project(project_id)
            plans = list(self._bucket(self._plans, project_id).values())
            samples = list(self._bucket(self._samples, project_id).values())
            orders = list(self._bucket(self._orders, project_id).values())
            reports = list(self._bucket(self._reports, project_id).values())
            nonconformities = list(self._bucket(self._nonconformities, project_id).values())

            today = _now().date()

            pass_count = sum(1 for r in reports if r.conclusion == "pass")
            fail_count = sum(1 for r in reports if r.conclusion == "fail")

            # 逾期：计划取样/送检日期已过但取样仍处草稿，或送检日期已过但委托未提交
            overdue = [
                plan
                for plan in plans
                if plan.status == "active"
                and plan.planned_sample_date is not None
                and plan.planned_sample_date < today
                and not any(
                    s.plan_id == plan.id and s.status not in ("cancelled", "reported")
                    for s in samples
                )
            ]

            # 未出报告真实口径：已进入检测流程（testing/reported）但尚无对应报告
            unreported_orders = [
                order
                for order in orders
                if order.status in ("testing",) and not any(r.order_id == order.id for r in reports)
            ]

            category_map: dict[str, CategoryCount] = {}
            for report in reports:
                key = report.test_item or "未分类"
                cat_entry = category_map.setdefault(
                    key,
                    CategoryCount(
                        name=key, total=0, pass_count=0, fail_count=0, undetermined_count=0
                    ),
                )
                cat_entry.total += 1
                if report.conclusion == "pass":
                    cat_entry.pass_count += 1
                elif report.conclusion == "fail":
                    cat_entry.fail_count += 1
                else:
                    cat_entry.undetermined_count += 1

            agency_map: dict[str, AgencyCount] = {}
            for report in reports:
                key = report.agency_name or "未填写机构"
                agency_entry = agency_map.setdefault(
                    key, AgencyCount(name=key, total=0, pass_count=0, fail_count=0)
                )
                agency_entry.total += 1
                if report.conclusion == "pass":
                    agency_entry.pass_count += 1
                elif report.conclusion == "fail":
                    agency_entry.fail_count += 1

            material_map: dict[str, MaterialCount] = {}
            for report in reports:
                sample = next((s for s in samples if s.id == report.sample_id), None)
                key = (sample.sample_name if sample else "") or "未填写材料"
                material_entry = material_map.setdefault(
                    key, MaterialCount(name=key, total=0, pass_count=0, fail_count=0)
                )
                material_entry.total += 1
                if report.conclusion == "pass":
                    material_entry.pass_count += 1
                elif report.conclusion == "fail":
                    material_entry.fail_count += 1

            location_map: dict[str, LocationCount] = {}
            for report in reports:
                sample = next((s for s in samples if s.id == report.sample_id), None)
                key = (sample.sample_location if sample else "") or "未填写部位"
                location_entry = location_map.setdefault(
                    key, LocationCount(name=key, total=0, pass_count=0, fail_count=0)
                )
                location_entry.total += 1
                if report.conclusion == "pass":
                    location_entry.pass_count += 1
                elif report.conclusion == "fail":
                    location_entry.fail_count += 1

            time_map: dict[str, TimeCount] = {}
            for report in reports:
                key = report.report_date.isoformat()
                time_entry = time_map.setdefault(
                    key, TimeCount(period=key, total=0, pass_count=0, fail_count=0)
                )
                time_entry.total += 1
                if report.conclusion == "pass":
                    time_entry.pass_count += 1
                elif report.conclusion == "fail":
                    time_entry.fail_count += 1

            decided = pass_count + fail_count
            pass_rate = (
                (Decimal(pass_count) / Decimal(decided) * 100).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
                if decided
                else None
            )
            fail_rate = (
                (Decimal(fail_count) / Decimal(decided) * 100).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
                if decided
                else None
            )

            return TestingStatistics(
                plan_count=len(plans),
                pending_sample=sum(1 for p in plans if p.status == "active"),
                pending_submit=sum(1 for s in samples if s.status in ("sampled", "draft")),
                testing_count=sum(1 for o in orders if o.status == "testing"),
                reported_count=len(reports),
                pass_count=pass_count,
                fail_count=fail_count,
                overdue_count=len(overdue),
                open_nonconformity_count=sum(1 for nc in nonconformities if nc.status != "closed"),
                by_category=[
                    CategoryCount(
                        name=e.name,
                        total=e.total,
                        pass_count=e.pass_count,
                        fail_count=e.fail_count,
                        undetermined_count=e.undetermined_count,
                    )
                    for e in sorted(category_map.values(), key=lambda x: (-x.total, x.name))
                ],
                by_agency=[
                    AgencyCount(
                        name=e.name, total=e.total, pass_count=e.pass_count, fail_count=e.fail_count
                    )
                    for e in sorted(agency_map.values(), key=lambda x: (-x.total, x.name))
                ],
                by_material=[
                    MaterialCount(
                        name=e.name, total=e.total, pass_count=e.pass_count, fail_count=e.fail_count
                    )
                    for e in sorted(material_map.values(), key=lambda x: (-x.total, x.name))
                ],
                by_location=[
                    LocationCount(
                        name=e.name, total=e.total, pass_count=e.pass_count, fail_count=e.fail_count
                    )
                    for e in sorted(location_map.values(), key=lambda x: (-x.total, x.name))
                ],
                by_time=[
                    TimeCount(
                        period=e.period,
                        total=e.total,
                        pass_count=e.pass_count,
                        fail_count=e.fail_count,
                    )
                    for e in sorted(time_map.values(), key=lambda x: x.period, reverse=True)
                ],
                pass_rate=pass_rate,
                fail_rate=fail_rate,
                overdue=[
                    TestingPlan.model_validate(plan.model_dump())
                    for plan in sorted(overdue, key=lambda x: x.plan_no)
                ],
                unreported=[
                    SubmitOrder.model_validate(order.model_dump())
                    for order in sorted(unreported_orders, key=lambda x: x.order_no)
                ],
                nonconformity_open=[
                    Nonconformity.model_validate(nc.model_dump())
                    for nc in sorted(nonconformities, key=lambda x: x.created_at, reverse=True)
                    if nc.status != "closed"
                ],
            )


# ---------------------------------------------------------------------------
# Service（薄委托层，统一封装仓库）
# ---------------------------------------------------------------------------


class TestingService:
    """试验检测业务服务：封装仓库，统一项目隔离、状态机与统计口径。"""

    def __init__(self, repository: TestingRepository) -> None:
        self._repo = repository

    @property
    def repository(self) -> TestingRepository:
        return self._repo

    # 检测计划
    def list_plans(
        self,
        project_id: str,
        *,
        test_category: str | None = None,
        status: PlanStatus | None = None,
        search: str | None = None,
    ) -> list[TestingPlan]:
        return self._repo.list_plans(
            project_id, test_category=test_category, status=status, search=search
        )

    def get_plan(self, project_id: str, plan_id: str) -> TestingPlan:
        return self._repo.get_plan(project_id, plan_id)

    def create_plan(self, project_id: str, data: TestingPlanInput) -> TestingPlan:
        return self._repo.create_plan(project_id, data)

    def update_plan(self, project_id: str, plan_id: str, data: TestingPlanPatch) -> TestingPlan:
        return self._repo.update_plan(project_id, plan_id, data)

    def cancel_plan(self, project_id: str, plan_id: str, comment: str) -> TestingPlan:
        return self._repo.cancel_plan(project_id, plan_id, comment)

    # 检测项目分类
    def list_categories(
        self, project_id: str, *, search: str | None = None
    ) -> list[StandardCategory]:
        return self._repo.list_categories(project_id, search=search)

    def get_category(self, project_id: str, category_id: str) -> StandardCategory:
        return self._repo.get_category(project_id, category_id)

    def create_category(self, project_id: str, data: StandardCategoryInput) -> StandardCategory:
        return self._repo.create_category(project_id, data)

    def update_category(
        self, project_id: str, category_id: str, data: StandardCategoryPatch
    ) -> StandardCategory:
        return self._repo.update_category(project_id, category_id, data)

    # 检测标准
    def list_standards(
        self,
        project_id: str,
        *,
        category_id: str | None = None,
        enabled: bool | None = None,
        search: str | None = None,
    ) -> list[TestStandard]:
        return self._repo.list_standards(
            project_id, category_id=category_id, enabled=enabled, search=search
        )

    def get_standard(self, project_id: str, standard_id: str) -> TestStandard:
        return self._repo.get_standard(project_id, standard_id)

    def create_standard(self, project_id: str, data: TestStandardInput) -> TestStandard:
        return self._repo.create_standard(project_id, data)

    def update_standard(
        self, project_id: str, standard_id: str, data: TestStandardPatch
    ) -> TestStandard:
        return self._repo.update_standard(project_id, standard_id, data)

    # 取样
    def list_samples(
        self,
        project_id: str,
        *,
        status: SampleStatus | None = None,
        search: str | None = None,
    ) -> list[Sample]:
        return self._repo.list_samples(project_id, status=status, search=search)

    def get_sample(self, project_id: str, sample_id: str) -> Sample:
        return self._repo.get_sample(project_id, sample_id)

    def create_sample(self, project_id: str, data: SampleInput) -> Sample:
        return self._repo.create_sample(project_id, data)

    def update_sample(self, project_id: str, sample_id: str, data: SamplePatch) -> Sample:
        return self._repo.update_sample(project_id, sample_id, data)

    def advance_sample(
        self, project_id: str, sample_id: str, target: SampleStatus, comment: str
    ) -> Sample:
        return self._repo.advance_sample(project_id, sample_id, target, comment)

    # 委托
    def list_orders(
        self,
        project_id: str,
        *,
        status: OrderStatus | None = None,
        search: str | None = None,
    ) -> list[SubmitOrder]:
        return self._repo.list_orders(project_id, status=status, search=search)

    def get_order(self, project_id: str, order_id: str) -> SubmitOrder:
        return self._repo.get_order(project_id, order_id)

    def create_order(self, project_id: str, data: SubmitOrderInput) -> SubmitOrder:
        return self._repo.create_order(project_id, data)

    def update_order(self, project_id: str, order_id: str, data: SubmitOrderPatch) -> SubmitOrder:
        return self._repo.update_order(project_id, order_id, data)

    def advance_order(
        self, project_id: str, order_id: str, target: OrderStatus, comment: str
    ) -> SubmitOrder:
        return self._repo.advance_order(project_id, order_id, target, comment)

    # 报告
    def list_reports(
        self,
        project_id: str,
        *,
        conclusion: ReportConclusion | None = None,
        search: str | None = None,
    ) -> list[TestReport]:
        return self._repo.list_reports(project_id, conclusion=conclusion, search=search)

    def get_report(self, project_id: str, report_id: str) -> TestReport:
        return self._repo.get_report(project_id, report_id)

    def create_report(self, project_id: str, data: TestReportInput) -> TestReport:
        return self._repo.create_report(project_id, data)

    def update_report(self, project_id: str, report_id: str, data: TestReportPatch) -> TestReport:
        return self._repo.update_report(project_id, report_id, data)

    # 不合格处理
    def list_nonconformities(
        self, project_id: str, *, status: NonconformityStatus | None = None
    ) -> list[Nonconformity]:
        return self._repo.list_nonconformities(project_id, status=status)

    def get_nonconformity(self, project_id: str, nc_id: str) -> Nonconformity:
        return self._repo.get_nonconformity(project_id, nc_id)

    def create_nonconformity(self, project_id: str, data: NonconformityInput) -> Nonconformity:
        return self._repo.create_nonconformity(project_id, data)

    def update_nonconformity(
        self, project_id: str, nc_id: str, data: NonconformityPatch
    ) -> Nonconformity:
        return self._repo.update_nonconformity(project_id, nc_id, data)

    def start_recheck(self, project_id: str, nc_id: str, comment: str) -> Nonconformity:
        return self._repo.start_recheck(project_id, nc_id, comment)

    def close_nonconformity(self, project_id: str, nc_id: str, comment: str) -> Nonconformity:
        return self._repo.close_nonconformity(project_id, nc_id, comment)

    # 统计
    def statistics(self, project_id: str) -> TestingStatistics:
        return self._repo.statistics(project_id)
