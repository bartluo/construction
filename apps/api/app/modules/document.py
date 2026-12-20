"""工程资料与档案管理：分类目录、资料档案、版本、审批、收发文、借阅、归档、移交。

独立 Repository 接口与进程内存实现。数据仅保存在应用进程内，服务重启即丢失；
不连接数据库、不含 ORM 或迁移。所有写入在单把 RLock 内完成：编号生成、状态机
流转、幂等与校验先于写入，失败不留下任何部分数据；历史一律只追加。

文件版本的真实字节由 app.infrastructure.storage 抽象持久化；本模块仅记录文件
元数据（文件名/大小/类型/存储键/哈希）与真实存储分离，绝不伪造上传成功。

跨模块（WBS / 分包 / 质量 / 安全 / 设备 / 劳务 / 合同）只通过只读 lookup 读取
展示字段，绝不修改上游模块数据；关联对象必须存在且属于当前项目，否则拒绝绑定。

本模块为项目内部资料管理工具，归档完整率与检查结果仅为内部管理指标，不宣称
已通过城建档案馆、主管部门或其它法定机构验收；收发文为内部登记，不描述成正式
电子公文系统；操作人字段为演示边界，不代表真实认证用户。
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime
from threading import RLock
from typing import Any, Literal, Protocol
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError

# ---------------- 枚举 ----------------
DocumentStatus = Literal[
    "draft", "submitted", "reviewing", "approved", "rejected", "archived", "voided"
]
Confidentiality = Literal["public", "internal", "confidential", "secret"]
CategoryStatus = Literal["active", "inactive"]
DirectoryStatus = Literal["active", "inactive"]
AttachmentStatus = Literal["stored", "missing"]

# 资料分类（需求列出的 20 类 + 其他）
DEFAULT_CATEGORIES: tuple[str, ...] = (
    "施工组织设计",
    "专项施工方案",
    "施工图纸",
    "设计变更",
    "技术交底",
    "施工日志",
    "工程联系单",
    "工程签证",
    "材料质量证明文件",
    "设备进场资料",
    "检验批与质量验收资料",
    "安全检查与整改资料",
    "施工进度资料",
    "劳务人员资料",
    "分包合同及履约资料",
    "会议纪要",
    "收发文资料",
    "工程影像资料",
    "竣工验收资料",
    "其他资料",
)

CODE_PREFIXES = {
    "category": "DCA",
    "directory": "DDI",
    "document": "DOC",
    "version": "DVR",
    "incoming": "DIN",
    "outgoing": "DOU",
    "borrow": "DBR",
    "archive": "DAR",
    "transfer": "DTR",
}

# 显式状态机：业务动作只能沿白名单推进。
_DOC_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "draft": ("submitted", "voided"),
    "submitted": ("reviewing", "rejected", "voided"),
    "reviewing": ("approved", "rejected"),
    "approved": ("archived", "voided"),
    "rejected": ("submitted", "voided"),
    "archived": (),
    "voided": (),
}

# 分类/目录停用后不能恢复为启用之外的动作已足够
_CATEGORY_TRANSITIONS: dict[str, tuple[str, ...]] = {"active": ("inactive",), "inactive": ()}
_DIRECTORY_TRANSITIONS: dict[str, tuple[str, ...]] = {"active": ("inactive",), "inactive": ()}

# 收文：登记 → 签收；未签收前不可归档。
_INCOMING_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "registered": ("received", "returned"),
    "received": (),
    "returned": (),
}

# 发文：拟稿 → 发出 → 对方签收确认。
_OUTGOING_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "draft": ("issued", "voided"),
    "issued": ("acknowledged", "voided"),
    "acknowledged": (),
    "voided": (),
}

# 借阅：申请 → 审批 → 借出 → 归还；未审批不可借出，已归还不能重复归还。
_BORROW_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "requested": ("approved", "rejected", "cancelled"),
    "approved": ("lent", "cancelled"),
    "lent": ("returned",),
    "returned": (),
    "rejected": (),
    "cancelled": (),
}


# ---------------- 通用辅助 ----------------


def _now() -> datetime:
    return datetime.now(UTC)


def _today() -> date:
    return datetime.now(UTC).date()


def _contains(value: str, needle: str) -> bool:
    return needle.lower() in value.lower()


def _strip(value: str | None) -> str:
    return (value or "").strip()


# ---------------- 通用模型 ----------------


class StatusEvent(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex)
    # 项目级事件流需要资料归属，便于前端把事件关联回具体档案
    document_id: str = ""
    action: str
    from_status: str | None = None
    to_status: str
    operator: str = ""
    note: str = ""
    created_at: datetime


class OperationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    operator: str = Field(default="", max_length=100)
    note: str = Field(default="", max_length=1000)
    reason: str = Field(default="", max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=100)


class FileMeta(BaseModel):
    """文件元数据：与真实字节存储分离，绝不把路径元数据当成已存储成功。"""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=255)
    size: int = Field(ge=0)
    content_type: str = Field(default="application/octet-stream", max_length=100)
    storage_key: str = Field(default="", max_length=1000)
    sha256: str = Field(default="", max_length=64)
    status: AttachmentStatus = "stored"


class DocumentAttachment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    file: FileMeta
    note: str = Field(default="", max_length=500)


# ---------------- 文件版本 ----------------


class FileUploadInput(BaseModel):
    """附件上传元数据：file 必填，storage_key/sha256/status 由服务端写入。"""

    model_config = ConfigDict(extra="forbid")

    file: FileMeta
    note: str = Field(default="", max_length=500)


class UploadInput(BaseModel):
    """上传请求体：以 base64 携带字节，避免新增 multipart 依赖。"""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=255)
    content_type: str = Field(default="application/octet-stream", max_length=100)
    content_base64: str = Field(min_length=1)
    note: str = Field(default="", max_length=500)


class VersionInput(BaseModel):
    """新增资料版本：至少携带一个已真实落盘的附件。"""

    model_config = ConfigDict(extra="forbid")

    attachments: list[FileUploadInput] = Field(default_factory=list)
    change_note: str = Field(default="", max_length=500)
    operator: str = Field(default="", max_length=100)
    idempotency_key: str | None = Field(default=None, max_length=100)


class DocumentVersion(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex)
    project_id: str
    document_id: str
    code: str
    version_no: int = Field(ge=1)
    change_note: str = ""
    operator: str = ""
    attachments: list[DocumentAttachment] = Field(default_factory=list)
    idempotency_key: str | None = None
    created_at: datetime


# ---------------- 收发文 ----------------


class IncomingInput(BaseModel):
    """收文登记：外部来文信息。"""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    sender: str = Field(default="", max_length=200)
    received_date: date
    doc_date: date | None = None
    document_id: str | None = Field(default=None, max_length=100)
    urgent: bool = False
    note: str = Field(default="", max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=100)


class IncomingRecord(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex)
    project_id: str
    code: str
    title: str
    sender: str = ""
    received_date: date
    doc_date: date | None = None
    document_id: str | None = None
    urgent: bool = False
    status: Literal["registered", "received", "returned"] = "registered"
    received_by: str = ""
    received_at: datetime | None = None
    note: str = ""
    status_events: list[StatusEvent] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class OutgoingInput(BaseModel):
    """发文登记：拟稿并登记发出对象。"""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    recipient: str = Field(default="", max_length=200)
    issue_date: date
    document_id: str | None = Field(default=None, max_length=100)
    urgent: bool = False
    note: str = Field(default="", max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=100)


class OutgoingRecord(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex)
    project_id: str
    code: str
    title: str
    recipient: str = ""
    issue_date: date
    document_id: str | None = None
    urgent: bool = False
    status: Literal["draft", "issued", "acknowledged", "voided"] = "draft"
    issued_at: datetime | None = None
    acknowledged_at: datetime | None = None
    acknowledge_note: str = ""
    note: str = ""
    status_events: list[StatusEvent] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


# ---------------- 借阅 ----------------


class BorrowInput(BaseModel):
    """借阅申请：必须指向本项目资料档案。"""

    model_config = ConfigDict(extra="forbid")

    document_id: str = Field(min_length=1, max_length=100)
    borrower: str = Field(min_length=1, max_length=100)
    department: str = Field(default="", max_length=100)
    purpose: str = Field(default="", max_length=500)
    planned_return_date: date | None = None
    note: str = Field(default="", max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=100)


class BorrowRecord(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex)
    project_id: str
    code: str
    document_id: str
    document_code: str = ""
    document_name: str = ""
    borrower: str
    department: str = ""
    purpose: str = ""
    planned_return_date: date | None = None
    status: Literal[
        "requested", "approved", "lent", "returned", "rejected", "cancelled"
    ] = "requested"
    approver: str = ""
    approved_at: datetime | None = None
    approval_comment: str = ""
    lent_at: datetime | None = None
    returned_at: datetime | None = None
    return_note: str = ""
    overdue: bool = False
    note: str = ""
    status_events: list[StatusEvent] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


# ---------------- 归档与移交 ----------------

ArchiveCheckStatus = Literal["pending", "passed", "failed"]
TransferStatus = Literal["draft", "handed_over", "received", "voided"]

_TRANSFER_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "draft": ("handed_over", "voided"),
    "handed_over": ("received",),
    "received": (),
    "voided": (),
}


class ArchiveCheckItem(BaseModel):
    """归档完整性检查单项：缺失项逐条列出，便于补齐后再检查。"""

    model_config = ConfigDict(extra="forbid")

    key: str
    label: str
    passed: bool
    detail: str = ""


class ArchiveInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # 检查项可配置，未提供时使用内置检查规则
    required_keys: list[str] = Field(default_factory=list, max_length=20)
    operator: str = Field(default="", max_length=100)
    note: str = Field(default="", max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=100)


class ArchiveRecord(BaseModel):
    """归档记录：完整性检查结果与归档锁定状态。

    完整率为内部管理指标，不代表法定档案验收结论。
    """

    id: str = Field(default_factory=lambda: uuid4().hex)
    project_id: str
    code: str
    document_id: str
    document_code: str = ""
    document_name: str = ""
    category_name: str = ""
    check_status: ArchiveCheckStatus = "pending"
    items: list[ArchiveCheckItem] = Field(default_factory=list)
    missing_keys: list[str] = Field(default_factory=list)
    completeness_rate: float = 0.0
    locked: bool = False
    checked_by: str = ""
    checked_at: datetime | None = None
    archived_at: datetime | None = None
    note: str = ""
    status_events: list[StatusEvent] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class ArchiveCompleteness(BaseModel):
    """项目级归档完整率：内部管理指标，不宣称通过法定档案验收。"""

    model_config = ConfigDict(extra="forbid")

    total_documents: int = 0
    archived_documents: int = 0
    failed_checks: int = 0
    completeness_rate: float = 0.0


class TransferItem(BaseModel):
    """移交清单条目：登记时的资料快照，后续资料变更不影响清单内容。"""

    model_config = ConfigDict(extra="forbid")

    document_id: str
    document_code: str
    document_name: str
    category_name: str = ""
    version_no: int = 1
    file_count: int = 0
    archive_code: str = ""
    note: str = ""


class TransferInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    recipient: str = Field(min_length=1, max_length=200)
    transfer_date: date
    document_ids: list[str] = Field(min_length=1, max_length=200)
    operator: str = Field(default="", max_length=100)
    note: str = Field(default="", max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=100)


class TransferRecord(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex)
    project_id: str
    code: str
    title: str
    recipient: str
    transfer_date: date
    items: list[TransferItem] = Field(default_factory=list)
    status: TransferStatus = "draft"
    handover_by: str = ""
    handed_over_at: datetime | None = None
    receiver: str = ""
    received_at: datetime | None = None
    note: str = ""
    status_events: list[StatusEvent] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


# ---------------- 资料分类 ----------------


class CategoryInput(BaseModel):
    """资料分类创建输入：严格校验，误传字段直接 422。"""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100)
    code: str = Field(default="", max_length=50)
    parent_id: str | None = Field(default=None, max_length=100)
    description: str = Field(default="", max_length=500)
    idempotency_key: str | None = Field(default=None, max_length=100)


class CategoryPatch(BaseModel):
    """资料分类局部更新：exclude_unset 保留未提交字段。"""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=100)
    code: str | None = Field(default=None, max_length=50)
    parent_id: str | None = Field(default=None, max_length=100)
    description: str | None = Field(default=None, max_length=500)


class DocumentCategory(BaseModel):
    id: str
    project_id: str
    code: str
    name: str
    parent_id: str | None = None
    description: str = ""
    status: CategoryStatus = "active"
    status_events: list[StatusEvent] = Field(default_factory=list)
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


# ---------------- 资料目录 ----------------


class DirectoryInput(BaseModel):
    """资料目录创建输入：严格校验误传字段。"""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=200)
    code: str = Field(default="", max_length=50)
    category_id: str | None = Field(default=None, max_length=100)
    parent_id: str | None = Field(default=None, max_length=100)
    description: str = Field(default="", max_length=500)
    idempotency_key: str | None = Field(default=None, max_length=100)


class DirectoryPatch(BaseModel):
    """资料目录局部更新。"""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=200)
    code: str | None = Field(default=None, max_length=50)
    category_id: str | None = Field(default=None, max_length=100)
    parent_id: str | None = Field(default=None, max_length=100)
    description: str | None = Field(default=None, max_length=500)


class DocumentDirectory(BaseModel):
    id: str
    project_id: str
    code: str
    name: str
    category_id: str | None = None
    category_name: str = ""
    parent_id: str | None = None
    description: str = ""
    status: DirectoryStatus = "active"
    status_events: list[StatusEvent] = Field(default_factory=list)
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


# ---------------- 资料档案 ----------------


class DocumentInput(BaseModel):
    """资料档案创建输入：严格校验误传字段。"""

    model_config = ConfigDict(extra="forbid")

    doc_number: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=300)
    category_id: str = Field(min_length=1, max_length=100)
    directory_id: str | None = Field(default=None, max_length=100)
    description: str = Field(default="", max_length=2000)
    authoring_org: str = Field(default="", max_length=200)
    author: str = Field(default="", max_length=100)
    receiver: str = Field(default="", max_length=100)
    responsible_dept: str = Field(default="", max_length=200)
    doc_date: date | None = None
    received_date: date | None = None
    confidentiality: Confidentiality = "internal"
    keywords: list[str] = Field(default_factory=list, max_length=20)
    wbs_task_id: str | None = Field(default=None, max_length=100)
    contract_id: str | None = Field(default=None, max_length=100)
    subcontract_party_id: str | None = Field(default=None, max_length=100)
    quality_record_id: str | None = Field(default=None, max_length=100)
    safety_record_id: str | None = Field(default=None, max_length=100)
    equipment_record_id: str | None = Field(default=None, max_length=100)
    labor_record_id: str | None = Field(default=None, max_length=100)
    site_log_id: str | None = Field(default=None, max_length=100)
    note: str = Field(default="", max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=100)


class DocumentPatch(BaseModel):
    """资料档案局部更新：draft/rejected 状态允许编辑，其它状态拒绝。"""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=300)
    category_id: str | None = Field(default=None, min_length=1, max_length=100)
    directory_id: str | None = Field(default=None, max_length=100)
    description: str | None = Field(default=None, max_length=2000)
    authoring_org: str | None = Field(default=None, max_length=200)
    author: str | None = Field(default=None, max_length=100)
    receiver: str | None = Field(default=None, max_length=100)
    responsible_dept: str | None = Field(default=None, max_length=200)
    doc_date: date | None = None
    received_date: date | None = None
    confidentiality: Confidentiality | None = None
    keywords: list[str] | None = Field(default=None, max_length=20)
    site_log_id: str | None = Field(default=None, max_length=100)
    note: str | None = Field(default=None, max_length=1000)


class DocumentRecord(BaseModel):
    id: str
    project_id: str
    doc_number: str
    code: str
    name: str
    category_id: str
    category_name: str = ""
    directory_id: str | None = None
    directory_name: str = ""
    description: str = ""
    authoring_org: str = ""
    author: str = ""
    receiver: str = ""
    responsible_dept: str = ""
    doc_date: date | None = None
    received_date: date | None = None
    archived_date: date | None = None
    confidentiality: Confidentiality = "internal"
    keywords: list[str] = Field(default_factory=list)
    wbs_task_id: str | None = None
    contract_id: str | None = None
    subcontract_party_id: str | None = None
    quality_record_id: str | None = None
    safety_record_id: str | None = None
    equipment_record_id: str | None = None
    labor_record_id: str | None = None
    site_log_id: str | None = None
    current_version: int = 1
    status: DocumentStatus = "draft"
    attachments: list[DocumentAttachment] = Field(default_factory=list)
    note: str = ""
    status_events: list[StatusEvent] = Field(default_factory=list)
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime


# ---------------- 检索 / 统计 / 跨模块关联 ----------------

LinkModule = Literal[
    "wbs", "subcontract", "quality", "safety", "equipment", "labor", "procurement"
]

# 资料档案上保存的外键字段与所属模块一一对应
LINK_FIELDS: dict[LinkModule, str] = {
    "wbs": "wbs_task_id",
    "subcontract": "subcontract_party_id",
    "quality": "quality_record_id",
    "safety": "safety_record_id",
    "equipment": "equipment_record_id",
    "labor": "labor_record_id",
    "procurement": "contract_id",
}

MODULE_LABELS: dict[LinkModule, str] = {
    "wbs": "WBS 任务",
    "subcontract": "分包单位",
    "quality": "质量问题",
    "safety": "安全问题",
    "equipment": "设备档案",
    "labor": "劳务人员",
    "procurement": "采购合同",
}


class DocumentSearchInput(BaseModel):
    """资料检索条件：全部可选，多个条件之间为“且”关系。"""

    model_config = ConfigDict(extra="forbid")

    keyword: str = Field(default="", max_length=200)
    category_id: str | None = Field(default=None, max_length=100)
    status: DocumentStatus | None = None
    confidentiality: Confidentiality | None = None
    responsible_dept: str = Field(default="", max_length=200)
    keyword_tag: str = Field(default="", max_length=100)
    doc_date_from: date | None = None
    doc_date_to: date | None = None
    has_link: bool | None = None


class StatusCount(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str
    label: str
    count: int


class DocumentStatistics(BaseModel):
    """项目资料统计：按状态与分类汇总，全部为内部管理口径。"""

    model_config = ConfigDict(extra="forbid")

    total_documents: int = 0
    by_status: list[StatusCount] = Field(default_factory=list)
    by_category: list[StatusCount] = Field(default_factory=list)
    overdue_borrows: int = 0
    pending_incoming: int = 0
    pending_outgoing: int = 0
    pending_archive: int = 0
    version_files: int = 0
    archive_completeness: float = 0.0


class DocumentWarning(BaseModel):
    """预警项：只描述内部管理提醒，不构成法定合规结论。"""

    model_config = ConfigDict(extra="forbid")

    code: str
    level: Literal["info", "warning", "critical"]
    title: str
    detail: str
    count: int
    document_ids: list[str] = Field(default_factory=list)


class DocumentLink(BaseModel):
    """跨模块只读关联：只回显上游名称，不修改上游模块数据。"""

    model_config = ConfigDict(extra="forbid")

    module: LinkModule
    module_label: str
    record_id: str
    name: str
    code: str = ""
    exists: bool = True


class DocumentSiteLogBrief(BaseModel):
    """资料详情回显的来源施工日志只读摘要；不修改施工日志任何字段。"""

    model_config = ConfigDict(extra="forbid")

    log_id: str
    log_no: str = ""
    log_date: date | None = None
    construction_location: str = ""
    content_summary: str = ""
    project_id: str = ""


class SiteLogDocumentLink(BaseModel):
    """施工日志反向只读摘要中的一份工程资料；字段全部来自现有资料档案模型。"""

    model_config = ConfigDict(extra="forbid")

    document_id: str
    code: str = ""
    doc_number: str = ""
    name: str = ""
    category_name: str = ""
    status: str = ""
    attachment_count: int = 0
    attachment_name: str = ""
    archived_date: date | None = None
    created_at: datetime


class SiteLogBriefLookup(Protocol):
    """资料模块只读校验施工日志：返回摘要或 None，不得回调施工日志详情。"""

    def __call__(self, project_id: str, site_log_id: str) -> DocumentSiteLogBrief | None: ...


class DocumentSiteLogLookup(Protocol):
    """施工日志反向只读摘要：按显式 site_log_id 精确匹配当前项目资料。"""

    def __call__(self, project_id: str, site_log_id: str) -> list[SiteLogDocumentLink]: ...


class DocumentChangeLink(BaseModel):
    """资料详情反向只读摘要中的一条工程变更；字段全部来自现有工程变更记录。"""

    model_config = ConfigDict(extra="forbid")

    change_id: str
    code: str = ""
    title: str = ""
    change_type: str = ""
    status: str = ""
    proposed_on: date | None = None
    project_id: str = ""


class DocumentChangeLookup(Protocol):
    """工程变更反向只读摘要：按显式 document_id 精确匹配当前项目变更引用。"""

    def __call__(self, project_id: str, document_id: str) -> list[DocumentChangeLink]: ...


# ---------------- Repository Protocol ----------------


class DocumentRepository(Protocol):
    """工程资料与档案管理仓库协议。"""

    # ---- 分类 ----
    def list_categories(
        self, project_id: str, *, status: str | None = None, keyword: str | None = None
    ) -> list[DocumentCategory]: ...
    def create_category(self, project_id: str, data: CategoryInput) -> DocumentCategory: ...
    def update_category(
        self, project_id: str, category_id: str, data: CategoryPatch
    ) -> DocumentCategory: ...
    def disable_category(
        self, project_id: str, category_id: str, data: OperationInput
    ) -> DocumentCategory: ...

    # ---- 目录 ----
    def list_directories(
        self,
        project_id: str,
        *,
        category_id: str | None = None,
        status: str | None = None,
        keyword: str | None = None,
    ) -> list[DocumentDirectory]: ...
    def create_directory(self, project_id: str, data: DirectoryInput) -> DocumentDirectory: ...
    def update_directory(
        self, project_id: str, directory_id: str, data: DirectoryPatch
    ) -> DocumentDirectory: ...
    def disable_directory(
        self, project_id: str, directory_id: str, data: OperationInput
    ) -> DocumentDirectory: ...
    def delete_directory(self, project_id: str, directory_id: str) -> DocumentDirectory: ...

    # ---- 资料档案 ----
    def list_documents(
        self,
        project_id: str,
        *,
        category_id: str | None = None,
        status: str | None = None,
        keyword: str | None = None,
        responsible_dept: str | None = None,
        doc_date_from: date | None = None,
        doc_date_to: date | None = None,
    ) -> list[DocumentRecord]: ...
    def create_document(self, project_id: str, data: DocumentInput) -> DocumentRecord: ...
    def get_document(self, project_id: str, document_id: str) -> DocumentRecord: ...
    def update_document(
        self, project_id: str, document_id: str, data: DocumentPatch
    ) -> DocumentRecord: ...
    def submit_document(
        self, project_id: str, document_id: str, data: OperationInput
    ) -> DocumentRecord: ...
    def review_document(
        self, project_id: str, document_id: str, data: OperationInput
    ) -> DocumentRecord: ...
    def approve_document(
        self, project_id: str, document_id: str, data: OperationInput
    ) -> DocumentRecord: ...
    def reject_document(
        self, project_id: str, document_id: str, data: OperationInput
    ) -> DocumentRecord: ...
    def void_document(
        self, project_id: str, document_id: str, data: OperationInput
    ) -> DocumentRecord: ...
    def archive_document(
        self, project_id: str, document_id: str, data: OperationInput
    ) -> DocumentRecord: ...
    def events(self, project_id: str, *, document_id: str | None = None) -> list[StatusEvent]: ...

    # ---- 文件版本 ----
    def list_versions(self, project_id: str, document_id: str) -> list[DocumentVersion]: ...
    def add_version(
        self, project_id: str, document_id: str, data: VersionInput
    ) -> DocumentVersion: ...

    # ---- 收发文 ----
    def list_incoming(self, project_id: str) -> list[IncomingRecord]: ...
    def create_incoming(self, project_id: str, data: IncomingInput) -> IncomingRecord: ...
    def receive_incoming(
        self, project_id: str, incoming_id: str, data: OperationInput
    ) -> IncomingRecord: ...
    def list_outgoing(self, project_id: str) -> list[OutgoingRecord]: ...
    def create_outgoing(self, project_id: str, data: OutgoingInput) -> OutgoingRecord: ...
    def issue_outgoing(
        self, project_id: str, outgoing_id: str, data: OperationInput
    ) -> OutgoingRecord: ...
    def acknowledge_outgoing(
        self, project_id: str, outgoing_id: str, data: OperationInput
    ) -> OutgoingRecord: ...

    # ---- 借阅 ----
    def list_borrows(self, project_id: str) -> list[BorrowRecord]: ...
    def create_borrow(self, project_id: str, data: BorrowInput) -> BorrowRecord: ...
    def approve_borrow(
        self, project_id: str, borrow_id: str, data: OperationInput
    ) -> BorrowRecord: ...
    def reject_borrow(
        self, project_id: str, borrow_id: str, data: OperationInput
    ) -> BorrowRecord: ...
    def lend_borrow(
        self, project_id: str, borrow_id: str, data: OperationInput
    ) -> BorrowRecord: ...
    def return_borrow(
        self, project_id: str, borrow_id: str, data: OperationInput
    ) -> BorrowRecord: ...

    # ---- 归档 ----
    def list_archives(self, project_id: str) -> list[ArchiveRecord]: ...
    def get_archive(self, project_id: str, archive_id: str) -> ArchiveRecord: ...
    def check_archive(
        self, project_id: str, document_id: str, data: ArchiveInput
    ) -> ArchiveRecord: ...
    def archive_completeness(self, project_id: str) -> ArchiveCompleteness: ...

    # ---- 移交 ----
    def list_transfers(self, project_id: str) -> list[TransferRecord]: ...
    def create_transfer(self, project_id: str, data: TransferInput) -> TransferRecord: ...
    def hand_over_transfer(
        self, project_id: str, transfer_id: str, data: OperationInput
    ) -> TransferRecord: ...
    def receive_transfer(
        self, project_id: str, transfer_id: str, data: OperationInput
    ) -> TransferRecord: ...

    # ---- 检索 / 统计 / 关联 ----
    def search_documents(
        self, project_id: str, data: DocumentSearchInput
    ) -> list[DocumentRecord]: ...
    def statistics(self, project_id: str) -> DocumentStatistics: ...
    def warnings(self, project_id: str) -> list[DocumentWarning]: ...
    def document_links(self, project_id: str, document_id: str) -> list[DocumentLink]: ...
    def list_site_log_documents(
        self, project_id: str, site_log_id: str
    ) -> list[SiteLogDocumentLink]: ...
    def document_site_log(
        self, project_id: str, document_id: str
    ) -> DocumentSiteLogBrief | None: ...
    def document_change_records(
        self, project_id: str, document_id: str
    ) -> list[DocumentChangeLink]: ...


# ---------------- 进程内存实现 ----------------

# 归档或作废后不允许再新增文件版本，避免与已归档内容不一致；审批通过后仍可补齐归档所需文件。
_VERSION_FROZEN_STATUSES: tuple[str, ...] = ("archived", "voided")


class ProjectDocumentData:
    """单个项目的资料数据集合，天然实现项目级隔离。"""

    def __init__(self) -> None:
        self.categories: dict[str, DocumentCategory] = {}
        self.directories: dict[str, DocumentDirectory] = {}
        self.documents: dict[str, DocumentRecord] = {}
        # 文档 ID -> 版本列表；版本只追加，不覆盖历史版本。
        self.versions: dict[str, list[DocumentVersion]] = {}
        self.incoming: dict[str, IncomingRecord] = {}
        self.outgoing: dict[str, OutgoingRecord] = {}
        self.borrows: dict[str, BorrowRecord] = {}
        self.archives: dict[str, ArchiveRecord] = {}
        self.transfers: dict[str, TransferRecord] = {}
        self.events: list[StatusEvent] = []
        self.sequences: dict[str, int] = {}
        self.idempotency: dict[str, tuple[str, Any]] = {}


class InMemoryDocumentRepository:
    """资料模块内存实现。

    - 单把 RLock 覆盖校验 + 写入 + 返回，写操作之间不会交错；
    - 所有读取返回 model_copy(deep=True)，外部修改不会影响内部状态；
    - 幂等键按“操作域 + 项目”隔离，重复提交返回首次结果，不产生新记录；
    - 状态事件只追加，不覆盖历史。
    """

    def __init__(
        self,
        *,
        clock: Callable[[], datetime] = _now,
        link_resolver: Callable[[str, LinkModule, str], tuple[str, str] | None] | None = None,
        site_log_lookup: SiteLogBriefLookup | None = None,
        change_lookup: DocumentChangeLookup | None = None,
    ) -> None:
        self._clock = clock
        # 跨模块关联只做只读查询：(project_id, module, record_id) -> (code, name) 或 None
        self._link_resolver = link_resolver
        # 施工日志只读校验：在业务锁之外调用，未装配时拒绝登记关联
        self._site_log_lookup = site_log_lookup
        # 工程变更反向只读摘要：在业务锁之外调用，未装配时明确报错
        self._change_lookup = change_lookup
        self._projects: dict[str, ProjectDocumentData] = {}
        self._lock = RLock()

    # ---- 内部基础工具 ----

    def _now(self) -> datetime:
        return self._clock()

    def _today(self) -> date:
        return self._clock().date()

    def _pd(self, project_id: str) -> ProjectDocumentData:
        data = self._projects.get(project_id)
        if data is None:
            data = ProjectDocumentData()
            self._projects[project_id] = data
        return data

    def _next_code(self, pd: ProjectDocumentData, kind: str) -> str:
        seq = pd.sequences.get(kind, 0) + 1
        pd.sequences[kind] = seq
        return f"{CODE_PREFIXES[kind]}-{seq:04d}"

    @staticmethod
    def _check_idem(
        pd: ProjectDocumentData, scope: str, key: str | None
    ) -> tuple[str, Any] | None:
        if not key:
            return None
        return pd.idempotency.get(f"{scope}:{key}")

    @staticmethod
    def _remember(pd: ProjectDocumentData, scope: str, key: str | None, value: Any) -> None:
        if key:
            pd.idempotency[f"{scope}:{key}"] = (scope, value.model_copy(deep=True))

    @staticmethod
    def _copy[T: BaseModel](model: T) -> T:
        return model.model_copy(deep=True)

    @staticmethod
    def _event(
        action: str,
        to_status: str,
        *,
        from_status: str | None = None,
        operator: str = "",
        note: str = "",
        at: datetime,
    ) -> StatusEvent:
        return StatusEvent(
            action=action,
            from_status=from_status,
            to_status=to_status,
            operator=operator,
            note=note,
            created_at=at,
        )

    def _append_event(
        self, pd: ProjectDocumentData, event: StatusEvent, document_id: str = ""
    ) -> None:
        if document_id:
            event.document_id = document_id
        pd.events.append(event)

    def _require_transition(
        self, entity: str, current: str, target: str, transitions: dict[str, tuple[str, ...]]
    ) -> None:
        if target not in transitions.get(current, ()):
            raise BusinessRuleError(f"{entity}状态不允许从 {current} 流转到 {target}")

    def _category_or_404(self, pd: ProjectDocumentData, category_id: str) -> DocumentCategory:
        record = pd.categories.get(category_id)
        if record is None:
            raise NotFoundError("资料分类不存在")
        return record

    def _directory_or_404(self, pd: ProjectDocumentData, directory_id: str) -> DocumentDirectory:
        record = pd.directories.get(directory_id)
        if record is None:
            raise NotFoundError("资料目录不存在")
        return record

    def _document_or_404(self, pd: ProjectDocumentData, document_id: str) -> DocumentRecord:
        record = pd.documents.get(document_id)
        if record is None:
            raise NotFoundError("资料档案不存在")
        return record

    def _category_name(self, pd: ProjectDocumentData, category_id: str | None) -> str:
        if not category_id:
            return ""
        category = pd.categories.get(category_id)
        return category.name if category else ""

    def _directory_name(self, pd: ProjectDocumentData, directory_id: str | None) -> str:
        if not directory_id:
            return ""
        directory = pd.directories.get(directory_id)
        return directory.name if directory else ""

    def _validate_directory(self, pd: ProjectDocumentData, data: DirectoryInput) -> None:
        if data.category_id is not None:
            category = self._category_or_404(pd, data.category_id)
            if category.status == "inactive":
                raise BusinessRuleError("关联分类已停用，不能建立资料目录")
        if data.parent_id is not None:
            parent = self._directory_or_404(pd, data.parent_id)
            if parent.status == "inactive":
                raise BusinessRuleError("上级目录已停用，不能建立子目录")

    # ---- 资料分类 ----

    def list_categories(
        self, project_id: str, *, status: str | None = None, keyword: str | None = None
    ) -> list[DocumentCategory]:
        with self._lock:
            items = list(self._pd(project_id).categories.values())
        if status:
            items = [item for item in items if item.status == status]
        if keyword:
            items = [
                item
                for item in items
                if _contains(item.name, keyword) or _contains(item.code, keyword)
            ]
        return [self._copy(item) for item in sorted(items, key=lambda x: x.code)]

    def create_category(self, project_id: str, data: CategoryInput) -> DocumentCategory:
        name = data.name.strip()
        with self._lock:
            pd = self._pd(project_id)
            cached = self._check_idem(pd, "category:create", data.idempotency_key)
            if cached is not None:
                return self._copy(cached[1])
            if any(
                _contains(c.name, name) or (data.code and _contains(c.code, data.code))
                for c in pd.categories.values()
            ):
                raise ConflictError("该项目已登记相同名称或编码的资料分类")
            now = self._now()
            record = DocumentCategory(
                id=f"dca_{uuid4().hex}",
                project_id=project_id,
                code=self._next_code(pd, "category"),
                name=name,
                parent_id=data.parent_id,
                description=data.description,
                status_events=[self._event("create", "active", note="登记资料分类", at=now)],
                idempotency_key=data.idempotency_key,
                created_at=now,
                updated_at=now,
            )
            pd.categories[record.id] = record
            self._remember(pd, "category:create", data.idempotency_key, record)
            return self._copy(record)

    def update_category(
        self, project_id: str, category_id: str, data: CategoryPatch
    ) -> DocumentCategory:
        with self._lock:
            pd = self._pd(project_id)
            record = self._category_or_404(pd, category_id)
            if record.status == "inactive":
                raise BusinessRuleError("已停用的分类不能修改")
            patch = data.model_dump(exclude_unset=True)
            if "name" in patch:
                name = patch["name"].strip()
                if any(
                    c.id != category_id and _contains(c.name, name)
                    for c in pd.categories.values()
                ):
                    raise ConflictError("该项目已登记相同名称的资料分类")
                patch["name"] = name
            for key, value in patch.items():
                setattr(record, key, value)
            record.updated_at = self._now()
            return self._copy(record)

    def disable_category(
        self, project_id: str, category_id: str, data: OperationInput
    ) -> DocumentCategory:
        with self._lock:
            pd = self._pd(project_id)
            record = self._category_or_404(pd, category_id)
            cached = self._check_idem(pd, f"category:disable:{category_id}", data.idempotency_key)
            if cached is not None:
                return self._copy(cached[1])
            self._require_transition("资料分类", record.status, "inactive", _CATEGORY_TRANSITIONS)
            # 停用分类前检查：不能有启用中的目录依赖
            if any(
                d.category_id == category_id and d.status == "active"
                for d in pd.directories.values()
            ):
                raise BusinessRuleError("该分类仍有关联启用中的资料目录，需先停用目录")
            now = self._now()
            record.status = "inactive"
            record.updated_at = now
            event = self._event(
                "disable",
                "inactive",
                from_status="active",
                operator=data.operator,
                note=data.reason or data.note,
                at=now,
            )
            record.status_events.append(event)
            self._append_event(pd, event)
            self._remember(pd, f"category:disable:{category_id}", data.idempotency_key, record)
            return self._copy(record)

    # ---- 资料目录 ----

    def list_directories(
        self,
        project_id: str,
        *,
        category_id: str | None = None,
        status: str | None = None,
        keyword: str | None = None,
    ) -> list[DocumentDirectory]:
        with self._lock:
            items = list(self._pd(project_id).directories.values())
        if category_id:
            items = [item for item in items if item.category_id == category_id]
        if status:
            items = [item for item in items if item.status == status]
        if keyword:
            items = [
                item
                for item in items
                if _contains(item.name, keyword) or _contains(item.code, keyword)
            ]
        return [self._copy(item) for item in sorted(items, key=lambda x: x.code)]

    def create_directory(self, project_id: str, data: DirectoryInput) -> DocumentDirectory:
        name = data.name.strip()
        with self._lock:
            pd = self._pd(project_id)
            cached = self._check_idem(pd, "directory:create", data.idempotency_key)
            if cached is not None:
                return self._copy(cached[1])
            self._validate_directory(pd, data)
            if any(
                _contains(d.name, name) or (data.code and _contains(d.code, data.code))
                for d in pd.directories.values()
            ):
                raise ConflictError("该项目已登记相同名称或编码的资料目录")
            now = self._now()
            category_name = self._category_name(pd, data.category_id)
            record = DocumentDirectory(
                id=f"ddi_{uuid4().hex}",
                project_id=project_id,
                code=self._next_code(pd, "directory"),
                name=name,
                category_id=data.category_id,
                category_name=category_name,
                parent_id=data.parent_id,
                description=data.description,
                status_events=[self._event("create", "active", note="登记资料目录", at=now)],
                idempotency_key=data.idempotency_key,
                created_at=now,
                updated_at=now,
            )
            pd.directories[record.id] = record
            self._remember(pd, "directory:create", data.idempotency_key, record)
            return self._copy(record)

    def update_directory(
        self, project_id: str, directory_id: str, data: DirectoryPatch
    ) -> DocumentDirectory:
        with self._lock:
            pd = self._pd(project_id)
            record = self._directory_or_404(pd, directory_id)
            if record.status == "inactive":
                raise BusinessRuleError("已停用的目录不能修改")
            patch = data.model_dump(exclude_unset=True)
            if "name" in patch:
                name = patch["name"].strip()
                if any(
                    d.id != directory_id and _contains(d.name, name)
                    for d in pd.directories.values()
                ):
                    raise ConflictError("该项目已登记相同名称的资料目录")
                patch["name"] = name
            if "category_id" in patch:
                category = self._category_or_404(pd, patch["category_id"])
                if category.status == "inactive":
                    raise BusinessRuleError("关联分类已停用")
                patch["category_name"] = category.name
            if "parent_id" in patch and patch["parent_id"] is not None:
                parent = self._directory_or_404(pd, patch["parent_id"])
                if parent.status == "inactive":
                    raise BusinessRuleError("上级目录已停用")
                if parent.id == directory_id:
                    raise BusinessRuleError("目录不能作为自己的上级")
            for key, value in patch.items():
                setattr(record, key, value)
            record.updated_at = self._now()
            return self._copy(record)

    def disable_directory(
        self, project_id: str, directory_id: str, data: OperationInput
    ) -> DocumentDirectory:
        with self._lock:
            pd = self._pd(project_id)
            record = self._directory_or_404(pd, directory_id)
            cached = self._check_idem(pd, f"directory:disable:{directory_id}", data.idempotency_key)
            if cached is not None:
                return self._copy(cached[1])
            self._require_transition("资料目录", record.status, "inactive", _DIRECTORY_TRANSITIONS)
            if any(
                d.parent_id == directory_id and d.status == "active"
                for d in pd.directories.values()
            ):
                raise BusinessRuleError("该目录仍有启用中的子目录，需先停用子目录")
            now = self._now()
            record.status = "inactive"
            record.updated_at = now
            event = self._event(
                "disable",
                "inactive",
                from_status="active",
                operator=data.operator,
                note=data.reason or data.note,
                at=now,
            )
            record.status_events.append(event)
            self._append_event(pd, event)
            self._remember(pd, f"directory:disable:{directory_id}", data.idempotency_key, record)
            return self._copy(record)

    def delete_directory(self, project_id: str, directory_id: str) -> DocumentDirectory:
        with self._lock:
            pd = self._pd(project_id)
            record = self._directory_or_404(pd, directory_id)
            # 不允许删除已有资料正在使用的目录
            if any(d.directory_id == directory_id for d in pd.documents.values()):
                raise BusinessRuleError("该目录已有资料档案使用，不能删除")
            if any(d.parent_id == directory_id for d in pd.directories.values()):
                raise BusinessRuleError("该目录仍有子目录，不能删除")
            del pd.directories[directory_id]
            return self._copy(record)

    # ---- 资料档案 ----

    def list_documents(
        self,
        project_id: str,
        *,
        category_id: str | None = None,
        status: str | None = None,
        keyword: str | None = None,
        responsible_dept: str | None = None,
        doc_date_from: date | None = None,
        doc_date_to: date | None = None,
    ) -> list[DocumentRecord]:
        with self._lock:
            items = list(self._pd(project_id).documents.values())
        if category_id:
            items = [item for item in items if item.category_id == category_id]
        if status:
            items = [item for item in items if item.status == status]
        if responsible_dept:
            items = [item for item in items if _contains(item.responsible_dept, responsible_dept)]
        if doc_date_from:
            items = [item for item in items if item.doc_date and item.doc_date >= doc_date_from]
        if doc_date_to:
            items = [item for item in items if item.doc_date and item.doc_date <= doc_date_to]
        if keyword:
            items = [
                item
                for item in items
                if _contains(item.name, keyword)
                or _contains(item.doc_number, keyword)
                or _contains(item.category_name, keyword)
                or _contains(item.authoring_org, keyword)
                or _contains(item.author, keyword)
            ]
        return [self._copy(item) for item in sorted(items, key=lambda x: x.code)]

    def _validate_document_input(
        self,
        project_id: str,
        pd: ProjectDocumentData,
        data: DocumentInput,
        *,
        exclude_id: str | None = None,
    ) -> None:
        # 资料编号在项目范围内唯一
        if any(
            d.doc_number == data.doc_number and d.id != exclude_id
            for d in pd.documents.values()
        ):
            raise ConflictError("该项目已登记相同编号的资料")
        category = self._category_or_404(pd, data.category_id)
        if category.status == "inactive":
            raise BusinessRuleError("关联分类已停用，不能创建资料档案")
        if data.directory_id is not None:
            directory = self._directory_or_404(pd, data.directory_id)
            if directory.status == "inactive":
                raise BusinessRuleError("关联目录已停用，不能创建资料档案")
        self._validate_links(project_id, data)

    def _validate_links(self, project_id: str, data: DocumentInput) -> None:
        """登记跨模块关联前，只读校验上游记录存在且属于当前项目。"""
        for module, field in LINK_FIELDS.items():
            record_id = getattr(data, field)
            if record_id:
                self._resolve_link(project_id, module, record_id)

    def _site_log_brief(self, project_id: str, site_log_id: str | None) -> None:
        """只读校验施工日志归属；必须在 `_lock` 之外调用。

        不持有本仓储业务锁，避免与施工日志仓储形成锁嵌套；Lookup 未装配时明确拒绝，
        不静默接受无法校验的关联。仅校验日志存在且属于当前项目，不按日期、标题、
        地点或文件名推断任何关联。
        """
        if not site_log_id:
            return
        if self._site_log_lookup is None:
            raise BusinessRuleError("施工日志校验不可用，无法关联施工日志")
        brief = self._site_log_lookup(project_id, site_log_id)
        if brief is None:
            raise BusinessRuleError("关联施工日志不存在或不属于当前项目")
        if brief.project_id and brief.project_id != project_id:
            raise BusinessRuleError("关联施工日志不属于当前项目")

    def create_document(self, project_id: str, data: DocumentInput) -> DocumentRecord:
        doc_number = data.doc_number.strip()
        # 跨仓储只读校验放在临界区之外，避免与施工日志仓储形成锁嵌套。
        self._site_log_brief(project_id, data.site_log_id)
        with self._lock:
            pd = self._pd(project_id)
            cached = self._check_idem(pd, "document:create", data.idempotency_key)
            if cached is not None:
                return self._copy(cached[1])
            self._validate_document_input(project_id, pd, data)
            now = self._now()
            record = DocumentRecord(
                id=f"doc_{uuid4().hex}",
                project_id=project_id,
                doc_number=doc_number,
                code=self._next_code(pd, "document"),
                name=data.name.strip(),
                category_id=data.category_id,
                category_name=self._category_name(pd, data.category_id),
                directory_id=data.directory_id,
                directory_name=self._directory_name(pd, data.directory_id),
                description=data.description,
                authoring_org=data.authoring_org,
                author=data.author,
                receiver=data.receiver,
                responsible_dept=data.responsible_dept,
                doc_date=data.doc_date,
                received_date=data.received_date,
                confidentiality=data.confidentiality,
                keywords=[k.strip() for k in data.keywords if k.strip()],
                wbs_task_id=data.wbs_task_id,
                contract_id=data.contract_id,
                subcontract_party_id=data.subcontract_party_id,
                quality_record_id=data.quality_record_id,
                safety_record_id=data.safety_record_id,
                equipment_record_id=data.equipment_record_id,
                labor_record_id=data.labor_record_id,
                site_log_id=data.site_log_id,
                current_version=1,
                status="draft",
                note=data.note,
                status_events=[self._event("create", "draft", note="登记资料档案", at=now)],
                idempotency_key=data.idempotency_key,
                created_at=now,
                updated_at=now,
            )
            pd.documents[record.id] = record
            self._append_event(pd, record.status_events[0], record.id)
            self._remember(pd, "document:create", data.idempotency_key, record)
            return self._copy(record)

    def get_document(self, project_id: str, document_id: str) -> DocumentRecord:
        with self._lock:
            return self._copy(self._document_or_404(self._pd(project_id), document_id))

    def update_document(
        self, project_id: str, document_id: str, data: DocumentPatch
    ) -> DocumentRecord:
        # 仅在显式提交 site_log_id 时校验（含显式 null 解除关联），未传字段保持原关联。
        if "site_log_id" in data.model_fields_set:
            self._site_log_brief(project_id, data.site_log_id)
        with self._lock:
            pd = self._pd(project_id)
            record = self._document_or_404(pd, document_id)
            # 仅 draft / rejected 允许编辑；审核中、已归档、已作废不可修改
            if record.status not in ("draft", "rejected"):
                raise BusinessRuleError(f"当前状态 {record.status} 不允许修改资料内容")
            patch = data.model_dump(exclude_unset=True)
            if "name" in patch:
                patch["name"] = patch["name"].strip()
            if "category_id" in patch:
                category = self._category_or_404(pd, patch["category_id"])
                if category.status == "inactive":
                    raise BusinessRuleError("关联分类已停用")
                patch["category_name"] = category.name
            if "directory_id" in patch:
                if patch["directory_id"] is not None:
                    directory = self._directory_or_404(pd, patch["directory_id"])
                    if directory.status == "inactive":
                        raise BusinessRuleError("关联目录已停用")
                    patch["directory_name"] = directory.name
                else:
                    patch["directory_name"] = ""
            if "keywords" in patch and patch["keywords"] is not None:
                patch["keywords"] = [k.strip() for k in patch["keywords"] if k.strip()]
            for key, value in patch.items():
                setattr(record, key, value)
            record.updated_at = self._now()
            return self._copy(record)

    # ---- 状态机 ----

    def _transition(
        self,
        project_id: str,
        document_id: str,
        action: str,
        target: DocumentStatus,
        data: OperationInput,
        *,
        require_reason: bool = False,
        scope: str,
    ) -> DocumentRecord:
        with self._lock:
            pd = self._pd(project_id)
            record = self._document_or_404(pd, document_id)
            cached = self._check_idem(pd, f"{scope}:{document_id}", data.idempotency_key)
            if cached is not None:
                return self._copy(cached[1])
            self._require_transition("资料档案", record.status, target, _DOC_TRANSITIONS)
            if require_reason and not data.reason.strip():
                raise BusinessRuleError("作废必须填写原因")
            now = self._now()
            from_status = record.status
            record.status = target
            record.updated_at = now
            if target == "archived":
                record.archived_date = now.date()
            event = self._event(
                action,
                target,
                from_status=from_status,
                operator=data.operator,
                note=data.reason or data.note,
                at=now,
            )
            record.status_events.append(event)
            self._append_event(pd, event, document_id)
            self._remember(pd, f"{scope}:{document_id}", data.idempotency_key, record)
            return self._copy(record)

    def submit_document(
        self, project_id: str, document_id: str, data: OperationInput
    ) -> DocumentRecord:
        return self._transition(
            project_id, document_id, "submit", "submitted", data, scope="document:submit"
        )

    def review_document(
        self, project_id: str, document_id: str, data: OperationInput
    ) -> DocumentRecord:
        return self._transition(
            project_id, document_id, "review", "reviewing", data, scope="document:review"
        )

    def approve_document(
        self, project_id: str, document_id: str, data: OperationInput
    ) -> DocumentRecord:
        return self._transition(
            project_id, document_id, "approve", "approved", data, scope="document:approve"
        )

    def reject_document(
        self, project_id: str, document_id: str, data: OperationInput
    ) -> DocumentRecord:
        return self._transition(
            project_id, document_id, "reject", "rejected", data, scope="document:reject"
        )

    def void_document(
        self, project_id: str, document_id: str, data: OperationInput
    ) -> DocumentRecord:
        return self._transition(
            project_id,
            document_id,
            "void",
            "voided",
            data,
            require_reason=True,
            scope="document:void",
        )

    def archive_document(
        self, project_id: str, document_id: str, data: OperationInput
    ) -> DocumentRecord:
        return self._transition(
            project_id, document_id, "archive", "archived", data, scope="document:archive"
        )

    def events(self, project_id: str, *, document_id: str | None = None) -> list[StatusEvent]:
        with self._lock:
            pd = self._pd(project_id)
            if document_id is not None:
                # 文档级事件：返回该文档自身的 status_events 时间线
                record = self._document_or_404(pd, document_id)
                items = list(record.status_events)
            else:
                items = list(pd.events)
        return [self._copy(item) for item in sorted(items, key=lambda x: x.created_at)]

    # ---- 文件版本 ----

    def list_versions(self, project_id: str, document_id: str) -> list[DocumentVersion]:
        with self._lock:
            pd = self._pd(project_id)
            self._document_or_404(pd, document_id)
            items = list(pd.versions.get(document_id, []))
        return [self._copy(item) for item in sorted(items, key=lambda x: x.version_no)]

    def add_version(
        self, project_id: str, document_id: str, data: VersionInput
    ) -> DocumentVersion:
        with self._lock:
            pd = self._pd(project_id)
            record = self._document_or_404(pd, document_id)
            cached = self._check_idem(
                pd, f"version:add:{document_id}", data.idempotency_key
            )
            if cached is not None:
                return self._copy(cached[1])
            if record.status in _VERSION_FROZEN_STATUSES:
                raise BusinessRuleError(f"资料已{record.status}，不允许新增文件版本")
            if not data.attachments:
                raise BusinessRuleError("新增版本至少需要上传一个文件")
            for upload in data.attachments:
                # 只有真实落盘的附件才能成为版本内容，元数据不能代替字节。
                if not upload.file.storage_key.strip():
                    raise BusinessRuleError("附件尚未完成存储，不能登记为新版本")
                if upload.file.status != "stored":
                    raise BusinessRuleError("附件存储状态异常，不能登记为新版本")
            now = self._now()
            history = pd.versions.setdefault(document_id, [])
            version = DocumentVersion(
                project_id=project_id,
                document_id=document_id,
                code=self._next_code(pd, "version"),
                version_no=record.current_version + 1,
                change_note=data.change_note.strip(),
                operator=data.operator,
                attachments=[
                    DocumentAttachment(file=self._copy(upload.file), note=upload.note)
                    for upload in data.attachments
                ],
                idempotency_key=data.idempotency_key,
                created_at=now,
            )
            # 历史版本保持原样，仅追加新版本并同步档案的当前版本号。
            history.append(version)
            record.current_version = version.version_no
            record.updated_at = now
            event = self._event(
                "version",
                record.status,
                from_status=record.status,
                operator=data.operator,
                note=f"新增版本 V{version.version_no}：{data.change_note.strip()}",
                at=now,
            )
            record.status_events.append(event)
            self._append_event(pd, event, document_id)
            self._remember(pd, f"version:add:{document_id}", data.idempotency_key, version)
            return self._copy(version)

    # ---- 收发文 ----

    def list_incoming(self, project_id: str) -> list[IncomingRecord]:
        with self._lock:
            items = list(self._pd(project_id).incoming.values())
        return [self._copy(item) for item in sorted(items, key=lambda x: x.created_at)]

    def create_incoming(self, project_id: str, data: IncomingInput) -> IncomingRecord:
        with self._lock:
            pd = self._pd(project_id)
            cached = self._check_idem(pd, "incoming:create", data.idempotency_key)
            if cached is not None:
                return self._copy(cached[1])
            if data.document_id:
                # 关联资料必须属于本项目，防止跨项目引用
                self._document_or_404(pd, data.document_id)
            now = self._now()
            record = IncomingRecord(
                project_id=project_id,
                code=self._next_code(pd, "incoming"),
                title=data.title.strip(),
                sender=data.sender.strip(),
                received_date=data.received_date,
                doc_date=data.doc_date,
                document_id=data.document_id,
                urgent=data.urgent,
                note=data.note,
                status_events=[
                    self._event("register", "registered", note="登记收文", at=now)
                ],
                created_at=now,
                updated_at=now,
            )
            pd.incoming[record.id] = record
            self._append_event(pd, record.status_events[0])
            self._remember(pd, "incoming:create", data.idempotency_key, record)
            return self._copy(record)

    def receive_incoming(
        self, project_id: str, incoming_id: str, data: OperationInput
    ) -> IncomingRecord:
        with self._lock:
            pd = self._pd(project_id)
            record = pd.incoming.get(incoming_id)
            if record is None:
                raise NotFoundError("收文记录不存在")
            cached = self._check_idem(pd, f"incoming:receive:{incoming_id}", data.idempotency_key)
            if cached is not None:
                return self._copy(cached[1])
            self._require_transition("收文", record.status, "received", _INCOMING_TRANSITIONS)
            now = self._now()
            from_status = record.status
            record.status = "received"
            record.received_by = data.operator
            record.received_at = now
            record.updated_at = now
            event = self._event(
                "receive",
                "received",
                from_status=from_status,
                operator=data.operator,
                note=data.note,
                at=now,
            )
            record.status_events.append(event)
            self._append_event(pd, event)
            self._remember(pd, f"incoming:receive:{incoming_id}", data.idempotency_key, record)
            return self._copy(record)

    def list_outgoing(self, project_id: str) -> list[OutgoingRecord]:
        with self._lock:
            items = list(self._pd(project_id).outgoing.values())
        return [self._copy(item) for item in sorted(items, key=lambda x: x.created_at)]

    def create_outgoing(self, project_id: str, data: OutgoingInput) -> OutgoingRecord:
        with self._lock:
            pd = self._pd(project_id)
            cached = self._check_idem(pd, "outgoing:create", data.idempotency_key)
            if cached is not None:
                return self._copy(cached[1])
            if data.document_id:
                self._document_or_404(pd, data.document_id)
            now = self._now()
            record = OutgoingRecord(
                project_id=project_id,
                code=self._next_code(pd, "outgoing"),
                title=data.title.strip(),
                recipient=data.recipient.strip(),
                issue_date=data.issue_date,
                document_id=data.document_id,
                urgent=data.urgent,
                note=data.note,
                status_events=[self._event("register", "draft", note="登记发文", at=now)],
                created_at=now,
                updated_at=now,
            )
            pd.outgoing[record.id] = record
            self._append_event(pd, record.status_events[0])
            self._remember(pd, "outgoing:create", data.idempotency_key, record)
            return self._copy(record)

    def _outgoing_transition(
        self,
        project_id: str,
        outgoing_id: str,
        action: str,
        target: Literal["issued", "acknowledged", "voided"],
        data: OperationInput,
    ) -> OutgoingRecord:
        with self._lock:
            pd = self._pd(project_id)
            record = pd.outgoing.get(outgoing_id)
            if record is None:
                raise NotFoundError("发文记录不存在")
            cached = self._check_idem(pd, f"outgoing:{action}:{outgoing_id}", data.idempotency_key)
            if cached is not None:
                return self._copy(cached[1])
            self._require_transition("发文", record.status, target, _OUTGOING_TRANSITIONS)
            if target == "voided" and not data.reason.strip():
                raise BusinessRuleError("作废必须填写原因")
            now = self._now()
            from_status = record.status
            record.status = target
            if target == "issued":
                record.issued_at = now
            elif target == "acknowledged":
                record.acknowledged_at = now
                record.acknowledge_note = data.note
            record.updated_at = now
            event = self._event(
                action,
                target,
                from_status=from_status,
                operator=data.operator,
                note=data.reason or data.note,
                at=now,
            )
            record.status_events.append(event)
            self._append_event(pd, event)
            self._remember(pd, f"outgoing:{action}:{outgoing_id}", data.idempotency_key, record)
            return self._copy(record)

    def issue_outgoing(
        self, project_id: str, outgoing_id: str, data: OperationInput
    ) -> OutgoingRecord:
        return self._outgoing_transition(project_id, outgoing_id, "issue", "issued", data)

    def acknowledge_outgoing(
        self, project_id: str, outgoing_id: str, data: OperationInput
    ) -> OutgoingRecord:
        return self._outgoing_transition(
            project_id, outgoing_id, "acknowledge", "acknowledged", data
        )

    # ---- 借阅 ----

    def _mark_overdue(self, record: BorrowRecord, today: date) -> None:
        # 逾期为派生标记：已借出且超过计划归还日期
        record.overdue = (
            record.status == "lent"
            and record.planned_return_date is not None
            and today > record.planned_return_date
        )

    def list_borrows(self, project_id: str) -> list[BorrowRecord]:
        today = self._today()
        with self._lock:
            items = list(self._pd(project_id).borrows.values())
            for item in items:
                self._mark_overdue(item, today)
        return [self._copy(item) for item in sorted(items, key=lambda x: x.created_at)]

    def create_borrow(self, project_id: str, data: BorrowInput) -> BorrowRecord:
        with self._lock:
            pd = self._pd(project_id)
            cached = self._check_idem(pd, "borrow:create", data.idempotency_key)
            if cached is not None:
                return self._copy(cached[1])
            document = self._document_or_404(pd, data.document_id)
            if document.status == "voided":
                raise BusinessRuleError("已作废资料不可借阅")
            if document.status != "archived":
                raise BusinessRuleError("仅已归档资料可申请借阅")
            today = self._today()
            if data.planned_return_date is not None and data.planned_return_date < today:
                raise BusinessRuleError("计划归还日期不能早于今天")
            now = self._now()
            record = BorrowRecord(
                project_id=project_id,
                code=self._next_code(pd, "borrow"),
                document_id=document.id,
                document_code=document.doc_number,
                document_name=document.name,
                borrower=data.borrower.strip(),
                department=data.department.strip(),
                purpose=data.purpose,
                planned_return_date=data.planned_return_date,
                note=data.note,
                status_events=[
                    self._event("request", "requested", operator=data.borrower, at=now)
                ],
                created_at=now,
                updated_at=now,
            )
            pd.borrows[record.id] = record
            self._append_event(pd, record.status_events[0])
            self._remember(pd, "borrow:create", data.idempotency_key, record)
            return self._copy(record)

    def _borrow_or_404(self, pd: ProjectDocumentData, borrow_id: str) -> BorrowRecord:
        record = pd.borrows.get(borrow_id)
        if record is None:
            raise NotFoundError("借阅记录不存在")
        return record

    def _borrow_transition(
        self,
        project_id: str,
        borrow_id: str,
        action: str,
        target: Literal["approved", "rejected", "lent", "returned", "cancelled"],
        data: OperationInput,
    ) -> BorrowRecord:
        with self._lock:
            pd = self._pd(project_id)
            record = self._borrow_or_404(pd, borrow_id)
            cached = self._check_idem(pd, f"borrow:{action}:{borrow_id}", data.idempotency_key)
            if cached is not None:
                return self._copy(cached[1])
            self._require_transition("借阅", record.status, target, _BORROW_TRANSITIONS)
            now = self._now()
            from_status = record.status
            record.status = target
            if target == "approved":
                record.approver = data.operator
                record.approved_at = now
                record.approval_comment = data.note
            elif target == "rejected":
                record.approver = data.operator
                record.approved_at = now
                record.approval_comment = data.note
            elif target == "lent":
                record.lent_at = now
            elif target == "returned":
                record.returned_at = now
                record.return_note = data.note
                record.overdue = False
            record.updated_at = now
            self._mark_overdue(record, now.date())
            event = self._event(
                action,
                target,
                from_status=from_status,
                operator=data.operator,
                note=data.reason or data.note,
                at=now,
            )
            record.status_events.append(event)
            self._append_event(pd, event)
            self._remember(pd, f"borrow:{action}:{borrow_id}", data.idempotency_key, record)
            return self._copy(record)

    def approve_borrow(
        self, project_id: str, borrow_id: str, data: OperationInput
    ) -> BorrowRecord:
        return self._borrow_transition(project_id, borrow_id, "approve", "approved", data)

    def reject_borrow(
        self, project_id: str, borrow_id: str, data: OperationInput
    ) -> BorrowRecord:
        return self._borrow_transition(project_id, borrow_id, "reject", "rejected", data)

    def lend_borrow(self, project_id: str, borrow_id: str, data: OperationInput) -> BorrowRecord:
        return self._borrow_transition(project_id, borrow_id, "lend", "lent", data)

    def return_borrow(
        self, project_id: str, borrow_id: str, data: OperationInput
    ) -> BorrowRecord:
        return self._borrow_transition(project_id, borrow_id, "return", "returned", data)

    # ---- 归档 ----

    def _archive_or_404(self, pd: ProjectDocumentData, archive_id: str) -> ArchiveRecord:
        record = pd.archives.get(archive_id)
        if record is None:
            raise NotFoundError("归档记录不存在")
        return record

    def _transfer_or_404(self, pd: ProjectDocumentData, transfer_id: str) -> TransferRecord:
        record = pd.transfers.get(transfer_id)
        if record is None:
            raise NotFoundError("移交记录不存在")
        return record

    @staticmethod
    def _build_check_items(
        record: DocumentRecord,
        versions: list[DocumentVersion],
    ) -> list[ArchiveCheckItem]:
        """内置归档完整性检查：全部为内部管理指标，不构成法定验收结论。"""
        latest = max(versions, key=lambda v: v.version_no) if versions else None
        files = sum(len(v.attachments) for v in versions)
        stored = sum(
            1
            for v in versions
            for a in v.attachments
            if a.file.storage_key and a.file.status == "stored"
        )
        approved = record.status in ("approved", "archived")
        items = [
            ArchiveCheckItem(
                key="approved",
                label="资料已审批通过",
                passed=approved,
                detail="" if approved else f"当前状态 {record.status}",
            ),
            ArchiveCheckItem(
                key="version",
                label="存在文件版本",
                passed=latest is not None,
                detail="" if latest is not None else "尚未登记任何文件版本",
            ),
            ArchiveCheckItem(
                key="files",
                label="文件已实际存储",
                passed=files > 0 and stored == files,
                detail=f"共 {files} 个文件，已存储 {stored} 个",
            ),
            ArchiveCheckItem(
                key="category",
                label="已归属资料分类",
                passed=bool(record.category_id),
                detail="" if record.category_id else "未归属资料分类",
            ),
        ]
        return items

    def list_archives(self, project_id: str) -> list[ArchiveRecord]:
        with self._lock:
            items = list(self._pd(project_id).archives.values())
        return [self._copy(item) for item in sorted(items, key=lambda x: x.created_at)]

    def get_archive(self, project_id: str, archive_id: str) -> ArchiveRecord:
        with self._lock:
            return self._copy(self._archive_or_404(self._pd(project_id), archive_id))

    def check_archive(
        self, project_id: str, document_id: str, data: ArchiveInput
    ) -> ArchiveRecord:
        """执行完整性检查；全部通过时同一原子操作内完成归档并锁定。"""
        with self._lock:
            pd = self._pd(project_id)
            record = self._document_or_404(pd, document_id)
            if record.status == "voided":
                raise BusinessRuleError("已作废资料不可归档")
            cached = self._check_idem(
                pd, f"archive:check:{document_id}", data.idempotency_key
            )
            if cached is not None:
                return self._copy(cached[1])
            if record.status not in ("approved", "archived"):
                raise BusinessRuleError(f"当前状态 {record.status} 不允许归档，需先审批通过")

            versions = pd.versions.get(document_id, [])
            items = self._build_check_items(record, versions)
            if data.required_keys:
                known = {item.key for item in items}
                unknown = [key for key in data.required_keys if key not in known]
                if unknown:
                    raise BusinessRuleError(f"未知的归档检查项：{', '.join(unknown)}")
                items = [item for item in items if item.key in data.required_keys]

            missing = [item.key for item in items if not item.passed]
            passed_count = sum(1 for item in items if item.passed)
            rate = round(passed_count / len(items), 4) if items else 0.0
            now = self._now()
            archive = next(
                (a for a in pd.archives.values() if a.document_id == document_id), None
            )
            if archive is None:
                archive = ArchiveRecord(
                    project_id=project_id,
                    code=self._next_code(pd, "archive"),
                    document_id=document_id,
                    document_code=record.doc_number,
                    document_name=record.name,
                    created_at=now,
                    updated_at=now,
                )
                pd.archives[archive.id] = archive
            from_status = archive.check_status
            archive.document_code = record.doc_number
            archive.document_name = record.name
            archive.category_name = record.category_name
            archive.items = items
            archive.missing_keys = missing
            archive.completeness_rate = rate
            archive.checked_by = data.operator
            archive.checked_at = now
            archive.note = data.note
            archive.updated_at = now
            archive.check_status = "failed" if missing else "passed"
            check_event = self._event(
                "archive-check",
                archive.check_status,
                from_status=from_status,
                operator=data.operator,
                note=(
                    f"缺失项：{', '.join(missing)}" if missing else "完整性检查全部通过"
                ),
                at=now,
            )
            archive.status_events.append(check_event)
            self._append_event(pd, check_event, document_id)

            if not missing:
                # 归档与锁定在同一把锁内完成：检查通过即锁定，后续不可再覆盖
                archive.locked = True
                archive.archived_at = now
                if record.status == "approved":
                    doc_event = self._event(
                        "archive",
                        "archived",
                        from_status=record.status,
                        operator=data.operator,
                        note=data.note,
                        at=now,
                    )
                    record.status = "archived"
                    record.archived_date = now.date()
                    record.updated_at = now
                    record.status_events.append(doc_event)
                    self._append_event(pd, doc_event, document_id)
            self._remember(pd, f"archive:check:{document_id}", data.idempotency_key, archive)
            return self._copy(archive)

    def archive_completeness(self, project_id: str) -> ArchiveCompleteness:
        with self._lock:
            pd = self._pd(project_id)
            documents = [
                d for d in pd.documents.values() if d.status != "voided"
            ]
            archived = sum(1 for d in documents if d.status == "archived")
            failed = sum(1 for a in pd.archives.values() if a.check_status == "failed")
        rate = round(archived / len(documents), 4) if documents else 0.0
        return ArchiveCompleteness(
            total_documents=len(documents),
            archived_documents=archived,
            failed_checks=failed,
            completeness_rate=rate,
        )

    # ---- 移交 ----

    def list_transfers(self, project_id: str) -> list[TransferRecord]:
        with self._lock:
            items = list(self._pd(project_id).transfers.values())
        return [self._copy(item) for item in sorted(items, key=lambda x: x.created_at)]

    def create_transfer(self, project_id: str, data: TransferInput) -> TransferRecord:
        """登记移交清单：条目为登记时刻的快照，后续资料变更不影响清单。"""
        with self._lock:
            pd = self._pd(project_id)
            cached = self._check_idem(pd, "transfer:create", data.idempotency_key)
            if cached is not None:
                return self._copy(cached[1])
            ids = list(dict.fromkeys(data.document_ids))
            items: list[TransferItem] = []
            for document_id in ids:
                doc = self._document_or_404(pd, document_id)
                if doc.status != "archived":
                    raise BusinessRuleError(
                        f"资料 {doc.doc_number} 尚未归档，不能纳入移交清单"
                    )
                versions = pd.versions.get(document_id, [])
                archive = next(
                    (a for a in pd.archives.values() if a.document_id == document_id), None
                )
                items.append(
                    TransferItem(
                        document_id=document_id,
                        document_code=doc.doc_number,
                        document_name=doc.name,
                        category_name=doc.category_name,
                        version_no=max((v.version_no for v in versions), default=0),
                        file_count=sum(len(v.attachments) for v in versions),
                        archive_code=archive.code if archive else "",
                    )
                )
            now = self._now()
            record = TransferRecord(
                project_id=project_id,
                code=self._next_code(pd, "transfer"),
                title=data.title.strip(),
                recipient=data.recipient.strip(),
                transfer_date=data.transfer_date,
                items=items,
                handover_by=data.operator,
                note=data.note,
                status_events=[self._event("create", "draft", note="登记移交清单", at=now)],
                created_at=now,
                updated_at=now,
            )
            pd.transfers[record.id] = record
            self._append_event(pd, record.status_events[0])
            self._remember(pd, "transfer:create", data.idempotency_key, record)
            return self._copy(record)

    def _transfer_transition(
        self,
        project_id: str,
        transfer_id: str,
        action: str,
        target: Literal["handed_over", "received"],
        data: OperationInput,
    ) -> TransferRecord:
        with self._lock:
            pd = self._pd(project_id)
            record = self._transfer_or_404(pd, transfer_id)
            cached = self._check_idem(pd, f"transfer:{action}:{transfer_id}", data.idempotency_key)
            if cached is not None:
                return self._copy(cached[1])
            self._require_transition("移交", record.status, target, _TRANSFER_TRANSITIONS)
            now = self._now()
            from_status = record.status
            record.status = target
            if target == "handed_over":
                record.handed_over_at = now
                if data.operator:
                    record.handover_by = data.operator
            else:
                record.received_at = now
                record.receiver = data.operator
            record.updated_at = now
            event = self._event(
                action,
                target,
                from_status=from_status,
                operator=data.operator,
                note=data.note,
                at=now,
            )
            record.status_events.append(event)
            self._append_event(pd, event)
            self._remember(pd, f"transfer:{action}:{transfer_id}", data.idempotency_key, record)
            return self._copy(record)

    def hand_over_transfer(
        self, project_id: str, transfer_id: str, data: OperationInput
    ) -> TransferRecord:
        return self._transfer_transition(project_id, transfer_id, "hand-over", "handed_over", data)

    def receive_transfer(
        self, project_id: str, transfer_id: str, data: OperationInput
    ) -> TransferRecord:
        return self._transfer_transition(project_id, transfer_id, "receive", "received", data)

    # ---- 检索 / 统计 / 预警 / 关联 ----

    def search_documents(
        self, project_id: str, data: DocumentSearchInput
    ) -> list[DocumentRecord]:
        """多条件组合检索；条件之间为“且”，日期区间按资料日期过滤。"""
        with self._lock:
            items = list(self._pd(project_id).documents.values())
        if data.keyword.strip():
            needle = data.keyword.strip()
            items = [
                item
                for item in items
                if _contains(item.name, needle)
                or _contains(item.doc_number, needle)
                or _contains(item.code, needle)
                or _contains(item.description, needle)
            ]
        if data.category_id:
            items = [item for item in items if item.category_id == data.category_id]
        if data.status:
            items = [item for item in items if item.status == data.status]
        if data.confidentiality:
            items = [item for item in items if item.confidentiality == data.confidentiality]
        if data.responsible_dept.strip():
            dept = data.responsible_dept.strip()
            items = [item for item in items if _contains(item.responsible_dept, dept)]
        if data.keyword_tag.strip():
            tag = data.keyword_tag.strip()
            items = [item for item in items if any(_contains(k, tag) for k in item.keywords)]
        if data.doc_date_from:
            start = data.doc_date_from
            items = [item for item in items if item.doc_date and item.doc_date >= start]
        if data.doc_date_to:
            end = data.doc_date_to
            items = [item for item in items if item.doc_date and item.doc_date <= end]
        if data.has_link is not None:
            items = [
                item
                for item in items
                if any(getattr(item, field) for field in LINK_FIELDS.values()) == data.has_link
            ]
        return [self._copy(item) for item in sorted(items, key=lambda x: x.code)]

    def statistics(self, project_id: str) -> DocumentStatistics:
        """按状态与分类汇总，并给出借阅逾期、待签收、待归档等运营口径计数。"""
        today = self._today()
        with self._lock:
            pd = self._pd(project_id)
            documents = list(pd.documents.values())
            borrows = [self._copy(b) for b in pd.borrows.values()]
            versions = {k: list(v) for k, v in pd.versions.items()}
            incoming = list(pd.incoming.values())
            outgoing = list(pd.outgoing.values())
            completeness = self.archive_completeness(project_id)
        status_order: tuple[DocumentStatus, ...] = (
            "draft",
            "submitted",
            "reviewing",
            "approved",
            "rejected",
            "archived",
            "voided",
        )
        status_labels = {
            "draft": "草稿",
            "submitted": "已提交",
            "reviewing": "审核中",
            "approved": "已审批",
            "rejected": "已退回",
            "archived": "已归档",
            "voided": "已作废",
        }
        by_status = [
            StatusCount(
                key=key,
                label=status_labels[key],
                count=sum(1 for d in documents if d.status == key),
            )
            for key in status_order
        ]
        category_counts: dict[str, int] = {}
        for doc in documents:
            category_counts[doc.category_name or doc.category_id] = (
                category_counts.get(doc.category_name or doc.category_id, 0) + 1
            )
        by_category = [
            StatusCount(key=name, label=name, count=count)
            for name, count in sorted(category_counts.items(), key=lambda kv: (-kv[1], kv[0]))
        ]
        overdue = 0
        for borrow in borrows:
            if borrow.status == "lent" and borrow.planned_return_date:
                if borrow.planned_return_date < today:
                    overdue += 1
        return DocumentStatistics(
            total_documents=len(documents),
            by_status=by_status,
            by_category=by_category,
            overdue_borrows=overdue,
            pending_incoming=sum(1 for i in incoming if i.status == "registered"),
            pending_outgoing=sum(1 for o in outgoing if o.status == "issued"),
            pending_archive=sum(1 for d in documents if d.status == "approved"),
            version_files=sum(
                len(v.attachments) for items in versions.values() for v in items
            ),
            archive_completeness=completeness.completeness_rate,
        )

    def warnings(self, project_id: str) -> list[DocumentWarning]:
        """内部预警：逾期借阅、待签收收文、待确认发文、已审批未归档、缺附件。"""
        today = self._today()
        with self._lock:
            pd = self._pd(project_id)
            documents = list(pd.documents.values())
            borrows = [self._copy(b) for b in pd.borrows.values()]
            incoming = list(pd.incoming.values())
            outgoing = list(pd.outgoing.values())
            versions = {k: list(v) for k, v in pd.versions.items()}
        items: list[DocumentWarning] = []

        overdue = [
            b
            for b in borrows
            if b.status == "lent" and b.planned_return_date and b.planned_return_date < today
        ]
        if overdue:
            items.append(
                DocumentWarning(
                    code="borrow_overdue",
                    level="critical",
                    title="借阅逾期未归还",
                    detail="计划归还日期已过且仍处于借出状态的资料借阅。",
                    count=len(overdue),
                    document_ids=sorted({b.document_id for b in overdue}),
                )
            )

        pending_incoming = [i for i in incoming if i.status == "registered"]
        if pending_incoming:
            items.append(
                DocumentWarning(
                    code="incoming_unreceived",
                    level="warning",
                    title="收文待签收",
                    detail="已登记但尚未签收的收文。",
                    count=len(pending_incoming),
                    document_ids=sorted(
                        {i.document_id for i in pending_incoming if i.document_id}
                    ),
                )
            )

        pending_outgoing = [o for o in outgoing if o.status == "issued"]
        if pending_outgoing:
            items.append(
                DocumentWarning(
                    code="outgoing_unacknowledged",
                    level="info",
                    title="发文待确认",
                    detail="已发出但对方尚未确认签收的发文。",
                    count=len(pending_outgoing),
                    document_ids=sorted(
                        {o.document_id for o in pending_outgoing if o.document_id}
                    ),
                )
            )

        unarchived = [d for d in documents if d.status == "approved"]
        if unarchived:
            items.append(
                DocumentWarning(
                    code="approved_unarchived",
                    level="warning",
                    title="已审批未归档",
                    detail="审批通过但尚未完成归档检查的资料。",
                    count=len(unarchived),
                    document_ids=[d.id for d in unarchived],
                )
            )

        without_files = [
            d
            for d in documents
            if d.status not in ("voided",) and not versions.get(d.id)
        ]
        if without_files:
            items.append(
                DocumentWarning(
                    code="document_without_version",
                    level="warning",
                    title="资料缺少文件版本",
                    detail="未作废但尚无任何文件版本的资料档案。",
                    count=len(without_files),
                    document_ids=[d.id for d in without_files],
                )
            )
        return items

    def _resolve_link(
        self, project_id: str, module: LinkModule, record_id: str
    ) -> tuple[str, str]:
        """跨模块只读校验：记录不存在或不属于当前项目一律拒绝，不改上游数据。"""
        if self._link_resolver is None:
            raise BusinessRuleError(
                f"未配置{MODULE_LABELS[module]}关联校验，不能登记跨模块关联"
            )
        resolved = self._link_resolver(project_id, module, record_id)
        if resolved is None:
            raise BusinessRuleError(
                f"{MODULE_LABELS[module]} {record_id} 不存在或不属于当前项目"
            )
        return resolved

    def document_links(self, project_id: str, document_id: str) -> list[DocumentLink]:
        """回显资料已有的跨模块关联；上游已不存在时标记 exists=False，不做删除。"""
        with self._lock:
            record = self._document_or_404(self._pd(project_id), document_id)
        links: list[DocumentLink] = []
        for module, field in LINK_FIELDS.items():
            record_id = getattr(record, field)
            if not record_id:
                continue
            resolved = (
                self._link_resolver(project_id, module, record_id)
                if self._link_resolver is not None
                else None
            )
            code, name = resolved if resolved is not None else ("", "")
            links.append(
                DocumentLink(
                    module=module,
                    module_label=MODULE_LABELS[module],
                    record_id=record_id,
                    code=code,
                    name=name,
                    exists=resolved is not None,
                )
            )
        return links

    def list_site_log_documents(
        self, project_id: str, site_log_id: str
    ) -> list[SiteLogDocumentLink]:
        """施工日志反向只读摘要：仅按显式 site_log_id 精确匹配当前项目资料，不推断关联。

        纯本地读取，不调用任何外部 Lookup，也不修改资料档案；返回深拷贝。
        """
        if not site_log_id:
            return []
        with self._lock:
            records = [
                item
                for item in self._pd(project_id).documents.values()
                if item.project_id == project_id and item.site_log_id == site_log_id
            ]
            summaries = [
                SiteLogDocumentLink(
                    document_id=item.id,
                    code=item.code,
                    doc_number=item.doc_number,
                    name=item.name,
                    category_name=item.category_name,
                    status=item.status,
                    attachment_count=len(item.attachments),
                    attachment_name=item.attachments[-1].file.name if item.attachments else "",
                    archived_date=item.archived_date,
                    created_at=item.created_at,
                )
                for item in records
            ]
        return [item.model_copy(deep=True) for item in summaries]

    def document_site_log(
        self, project_id: str, document_id: str
    ) -> DocumentSiteLogBrief | None:
        """资料详情回显来源施工日志：锁内取资料快照并释放锁，再调用外部 Lookup。"""
        with self._lock:
            record = self._document_or_404(self._pd(project_id), document_id)
            site_log_id = record.site_log_id
        if not site_log_id or self._site_log_lookup is None:
            return None
        brief = self._site_log_lookup(project_id, site_log_id)
        return None if brief is None else brief.model_copy(deep=True)

    def document_change_records(
        self, project_id: str, document_id: str
    ) -> list[DocumentChangeLink]:
        """资料详情反向关联工程变更：锁内校验资料归属并释放锁，再调用变更只读查询。

        反向关系来自工程变更已保存的 AttachmentRef.document_id，本模块不另存
        change_id 字段。未装配查询时明确失败，不伪装成“无关联”。
        """
        with self._lock:
            record = self._document_or_404(self._pd(project_id), document_id)
            resolved_id = record.id
        if self._change_lookup is None:
            raise BusinessRuleError("工程变更反向查询不可用：未装配关联工程变更查询")
        summaries = self._change_lookup(project_id, resolved_id)
        return [
            item.model_copy(deep=True) for item in summaries if item.project_id == project_id
        ]
