"""FastAPI 应用工厂与生命周期管理。"""

from __future__ import annotations

import logging
import re
import time
from collections.abc import Callable
from contextlib import asynccontextmanager
from decimal import Decimal
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api.actual_cost import router as actual_cost_router
from app.api.change import router as change_router
from app.api.cost import router as cost_router
from app.api.document import router as document_router
from app.api.equipment import router as equipment_router
from app.api.health import router as health_router
from app.api.inventory_source_allocation import router as inventory_source_allocation_router
from app.api.labor import router as labor_router
from app.api.labor_cost import router as labor_cost_router
from app.api.labor_cost_allocation import router as labor_cost_allocation_router
from app.api.logistics import router as logistics_router
from app.api.material_cost_allocation import router as material_cost_allocation_router
from app.api.materials import router as materials_router
from app.api.procurement import router as procurement_router
from app.api.projects import router as projects_router
from app.api.quality import router as quality_router
from app.api.reporting import router as reporting_router
from app.api.safety import router as safety_router
from app.api.schedule import router as schedule_router
from app.api.settlement import router as settlement_router
from app.api.site_log import router as site_log_router
from app.api.site_material_trace import router as site_material_trace_router
from app.api.subcontract import router as subcontract_router
from app.api.subcontract_cost import router as subcontract_cost_router
from app.api.subcontract_wbs_allocation import router as subcontract_wbs_allocation_router
from app.api.testing import router as testing_router
from app.api.wbs import router as wbs_router
from app.core.config import Settings, get_settings
from app.core.exceptions import NotFoundError, register_exception_handlers
from app.core.logging import configure_logging
from app.core.request_context import new_request_id, set_request_id
from app.core.state import AppState, state_holder
from app.infrastructure.db import create_engine, create_session_factory
from app.infrastructure.redis_client import create_redis_client
from app.infrastructure.storage import build_storage
from app.modules.actual_cost import ActualCostService
from app.modules.change import (
    DocumentChangeBrief,
    DocumentRecordLookup,
    InMemoryChangeRepository,
)
from app.modules.cost import InMemoryCostRepository
from app.modules.document import (
    DocumentChangeLink,
    DocumentChangeLookup,
    DocumentRecord,
    DocumentSiteLogBrief,
    InMemoryDocumentRepository,
    SiteLogBriefLookup,
    SiteLogDocumentLink,
)
from app.modules.equipment import (
    InMemoryEquipmentRepository,
    SiteLogEquipmentUsage,
    SiteLogEquipmentUsageLookup,
)
from app.modules.inventory_source_allocation import (
    InMemoryInventorySourceAllocationRepository,
    InventorySourceAllocationService,
)
from app.modules.labor import (
    InMemoryLaborRepository,
    SiteLogLaborUsage,
    SiteLogLaborUsageLookup,
)
from app.modules.labor_cost import (
    InMemoryLaborCostConversionRepository,
    LaborCostService,
)
from app.modules.labor_cost_allocation import (
    InMemoryLaborCostAllocationRepository,
    LaborCostAllocationService,
)
from app.modules.logistics import InMemoryLogisticsRepository
from app.modules.material_cost_allocation import (
    InMemoryMaterialCostAllocationRepository,
    MaterialCostPricer,
    MaterialCostService,
)
from app.modules.materials import InMemoryMaterialsRepository
from app.modules.procurement import InMemoryProcurementRepository
from app.modules.procurement_material_link import (
    InMemoryProcurementMaterialLinkRepository,
    ProcurementMaterialLinkService,
)
from app.modules.projects import InMemoryProjectRepository
from app.modules.quality import InMemoryQualityRepository
from app.modules.safety import InMemorySafetyRepository
from app.modules.schedule import (
    EquipmentEvidence,
    EquipmentEvidenceProfile,
    EquipmentEvidenceRecord,
    ExecutionEvidenceBriefChange,
    ExecutionEvidenceBriefLog,
    ExecutionEvidenceBriefVisit,
    InMemoryScheduleRepository,
    LaborEvidence,
    LaborEvidenceCompany,
    LaborEvidenceRecord,
    LaborEvidenceTeam,
    MaterialEvidence,
    MaterialEvidenceAllocation,
    MaterialEvidenceAllocationSource,
    MaterialEvidenceLog,
    MaterialEvidenceMovement,
    MaterialEvidenceReversal,
    MaterialEvidenceUsage,
    SafetyEvidence,
    SafetyEvidenceInspection,
    SafetyEvidenceIssue,
    SafetyEvidenceRectification,
    SafetyEvidenceReview,
    SiteLogEvidence,
    SubcontractMeasurementEvidence,
    SubcontractMeasurementEvidenceRecord,
    TestingEvidenceOrder,
    TestingEvidenceParameter,
    TestingEvidencePlan,
    TestingEvidenceReport,
    TestingEvidenceSample,
    WbsProgressEvidence,
)
from app.modules.settlement import (
    InMemorySettlementRepository,
    UpstreamContract,
    UpstreamItem,
    UpstreamRecord,
)
from app.modules.site_log import (
    DocumentSummaryLookup,
    InMemorySiteLogRepository,
    SafetyInspectionLookup,
    SiteLog,
    SiteLogSafetyInspection,
    SiteLogSafetyIssue,
    SiteLogSafetyIssueLookup,
    SiteLogService,
    SiteLogSubcontractRecord,
    SiteLogTestingSample,
    SubcontractRecordLookup,
    TestingSampleLookup,
)
from app.modules.site_material_trace import (
    InMemoryMaterialUsageLinkRepository,
    SiteMaterialTraceService,
)
from app.modules.subcontract import InMemorySubcontractRepository, SiteLogLookup
from app.modules.subcontract_cost import (
    InMemorySubcontractCostConversionRepository,
    SubcontractCostService,
)
from app.modules.subcontract_wbs_allocation import (
    InMemorySubcontractWbsAllocationRepository,
    SubcontractWbsAllocationService,
)
from app.modules.testing import InMemoryTestingRepository, TestingService
from app.modules.wbs import InMemoryTaskRepository, MaterialUsageBrief

# 客户端可透传的 request id 白名单：防止换行/控制字符注入日志
_REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def _resolve_request_id(header_value: str | None) -> str:
    if header_value and _REQUEST_ID_PATTERN.match(header_value):
        return header_value
    return new_request_id()


def build_labor_usage_lookup(app: FastAPI) -> SiteLogLaborUsageLookup:
    """劳务班组详情 → 施工日志人员投入只读摘要。

    只访问施工日志原始只读快照（list_raw_logs），不附加 WBS 证据、不回调劳务仓储，
    只统计当前项目且显式关联到该 team_id 的记录；自由文本记录不参与。
    """

    def lookup(project_id: str, team_id: str) -> list[SiteLogLaborUsage]:
        repo = getattr(app.state, "site_log_repository", None)
        if repo is None:
            return []
        return [
            SiteLogLaborUsage(
                log_id=getattr(log, "id", ""),
                log_no=getattr(log, "log_no", ""),
                log_date=getattr(log, "log_date", None),
                construction_location=getattr(log, "construction_location", ""),
                team=getattr(record, "team", ""),
                trade=getattr(record, "trade", ""),
                attendance_count=getattr(record, "attendance_count", 0),
                working_count=getattr(record, "working_count", 0),
                absence_count=getattr(record, "absence_count", 0),
                work_content=getattr(record, "work_content", ""),
                remark=getattr(record, "remark", ""),
            )
            for log in repo.list_raw_logs(project_id)
            for record in (getattr(log, "labor_records", None) or [])
            if getattr(record, "team_id", None) == team_id
        ]

    return lookup


def build_equipment_usage_lookup(app: FastAPI) -> SiteLogEquipmentUsageLookup:
    """设备档案详情 → 施工日志设备投入只读摘要。

    只访问施工日志原始只读快照（list_raw_logs），按 equipment_id 精确匹配；
    自由文本记录不参与，不写施工日志或设备台账，也不生成正式使用/费用数据。
    """

    def lookup(project_id: str, equipment_id: str) -> list[SiteLogEquipmentUsage]:
        repo = getattr(app.state, "site_log_repository", None)
        if repo is None:
            return []
        return [
            SiteLogEquipmentUsage(
                site_log_id=getattr(log, "id", ""),
                log_no=getattr(log, "log_no", ""),
                log_date=getattr(log, "log_date", None),
                construction_location=getattr(log, "construction_location", ""),
                equipment_id=getattr(record, "equipment_id", ""),
                equipment_name=getattr(record, "equipment_name", ""),
                equipment_no=getattr(record, "equipment_no", ""),
                machine_shift=getattr(record, "machine_shift", None),
                usage_hours=getattr(record, "usage_hours", None),
                work_status=getattr(record, "work_status", ""),
                fault_status=getattr(record, "fault_status", ""),
                remark=getattr(record, "remark", ""),
            )
            for log in repo.list_raw_logs(project_id)
            for record in (getattr(log, "equipment_records", None) or [])
            if getattr(record, "equipment_id", None) == equipment_id
        ]

    return lookup


def build_testing_sample_lookup(app: FastAPI) -> TestingSampleLookup:
    """施工日志详情 → 试验检测取样只读摘要。

    只读取当前项目取样记录，严格按显式 site_log_id 精确匹配；不按日期、地点、
    材料名等自由文本猜测，不修改样品/委托/报告/不合格记录，也不生成检测结论。
    """

    def lookup(project_id: str, site_log_id: str) -> list[SiteLogTestingSample]:
        repo = getattr(app.state, "testing_repository", None)
        if repo is None:
            return []
        summaries = [
            SiteLogTestingSample(
                sample_id=sample.id,
                sample_no=sample.sample_no,
                sample_date=sample.sample_date,
                sample_name=sample.sample_name,
                specification=sample.specification,
                batch_no=sample.batch_no,
                sample_quantity=sample.sample_quantity,
                unit=sample.unit,
                sample_location=sample.sample_location,
                material_id=sample.material_id,
                procurement_order_id=sample.procurement_order_id,
                status=sample.status,
                sample_note=sample.sample_note,
            )
            for sample in repo.list_samples(project_id)
            if getattr(sample, "site_log_id", None) == site_log_id
        ]
        return [item.model_copy(deep=True) for item in summaries]

    return lookup


def build_safety_inspection_lookup(app: FastAPI) -> SafetyInspectionLookup:
    """施工日志详情 → 安全检查只读摘要。

    只调用安全仓储现有只读列表接口，严格按显式 site_log_id 匹配；不调用任何详情回调，
    不修改检查、隐患或整改记录，也不按日期、地点、检查人等字段推断关联。
    """

    def lookup(project_id: str, site_log_id: str) -> list[SiteLogSafetyInspection]:
        repo = getattr(app.state, "safety_repository", None)
        if repo is None:
            return []
        summaries = [
            SiteLogSafetyInspection(
                inspection_id=inspection.id,
                code=inspection.code,
                type=inspection.type,
                title=inspection.title,
                inspected_at=inspection.inspected_at,
                location=inspection.location,
                result=inspection.result,
                status=getattr(inspection, "status", None),
                inspector=inspection.inspector,
                issue_count=inspection.issue_count,
            )
            for inspection in repo.list_inspections(project_id)
            if getattr(inspection, "site_log_id", None) == site_log_id
        ]
        return [item.model_copy(deep=True) for item in summaries]

    return lookup


def build_site_log_safety_issue_lookup(
    app: FastAPI,
) -> SiteLogSafetyIssueLookup:
    """施工日志 -> 安全检查 -> 隐患 -> 整改/复查只读摘要装配。

    仅调用安全仓储的 raw 快照接口，避免触发逾期同步或详情回调；摘要按显式
    ``inspection.site_log_id`` 与 ``issue.inspection_id`` 精确关联，并严格按项目隔离。
    """

    def lookup(project_id: str, site_log_id: str) -> list[SiteLogSafetyIssue]:
        repo = app.state.safety_repository
        if repo is None:
            return []
        inspections = [
            item
            for item in repo.list_inspections(project_id)
            if getattr(item, "site_log_id", None) == site_log_id
        ]
        if not inspections:
            return []
        inspection_codes = {item.id: item.code for item in inspections}
        linked_inspection_ids = set(inspection_codes)

        issues = [
            item
            for item in repo.list_raw_issues(project_id)
            if item.inspection_id in linked_inspection_ids
        ]
        if not issues:
            return []
        issue_ids = {item.id for item in issues}

        latest_rectifications: dict[str, Any] = {}
        for item in repo.list_raw_rectifications(project_id):
            if item.issue_id not in issue_ids:
                continue
            current = latest_rectifications.get(item.issue_id)
            if current is None or (item.created_at, item.id) > (current.created_at, current.id):
                latest_rectifications[item.issue_id] = item

        latest_reviews: dict[str, Any] = {}
        for item in repo.list_raw_reviews(project_id):
            if item.issue_id not in issue_ids:
                continue
            current = latest_reviews.get(item.issue_id)
            if current is None or (item.created_at, item.id) > (current.created_at, current.id):
                latest_reviews[item.issue_id] = item

        summaries: list[SiteLogSafetyIssue] = []
        seen: set[str] = set()
        for issue in issues:
            if issue.id in seen:
                continue
            seen.add(issue.id)
            rectification = latest_rectifications.get(issue.id)
            review = latest_reviews.get(issue.id)
            summaries.append(
                SiteLogSafetyIssue(
                    issue_id=issue.id,
                    code=issue.code,
                    title=issue.title,
                    type=issue.type,
                    severity=issue.severity,
                    location=issue.location,
                    responsible_unit=issue.responsible_unit,
                    responsible_person=issue.responsible_person,
                    rectification_deadline=issue.rectification_deadline,
                    status=issue.status,
                    inspection_id=issue.inspection_id,
                    inspection_code=(
                        inspection_codes.get(issue.inspection_id) if issue.inspection_id else None
                    ),
                    rectification_id=rectification.id if rectification else None,
                    rectification_code=rectification.code if rectification else None,
                    rectification_status=rectification.status if rectification else None,
                    rectification_completed_at=(
                        rectification.completed_at if rectification else None
                    ),
                    rectification_completion_description=(
                        rectification.completion_description if rectification else None
                    ),
                    review_id=review.id if review else None,
                    review_code=review.code if review else None,
                    review_result=review.result if review else None,
                    review_reviewed_at=review.reviewed_at if review else None,
                    review_opinion=review.opinion if review else None,
                )
            )
        return [item.model_copy(deep=True) for item in summaries]

    return lookup


def _site_log_raw_lookup(app: FastAPI) -> SiteLogLookup:
    """分包模块只读校验施工日志：取原始只读快照，不回调本模块详情组装。"""

    def lookup(project_id: str, log_id: str) -> SiteLog | None:
        for item in app.state.site_log_repository.list_raw_logs(project_id):
            if item.id == log_id:
                return item.model_copy(deep=True)
        return None

    return lookup


def build_subcontract_record_lookup(app: FastAPI) -> SubcontractRecordLookup:
    """施工日志反向只读摘要：调用分包仓储的纯本地只读快照，不持有施工日志业务锁。"""

    def lookup(project_id: str, site_log_id: str) -> list[SiteLogSubcontractRecord]:
        records = app.state.subcontract_repository.list_site_log_performance(
            project_id, site_log_id
        )
        summaries = [
            SiteLogSubcontractRecord(
                record_id=item.record_id,
                code=item.code,
                contract_id=item.contract_id,
                contract_code=item.contract_code,
                party_id=item.party_id,
                party_name=item.party_name,
                record_date=item.record_date,
                description=item.description,
                status=item.status,
                wbs_task_name=item.wbs_task_name,
                schedule_task_name=item.schedule_task_name,
                created_at=item.created_at,
            )
            for item in records
        ]
        return [item.model_copy(deep=True) for item in summaries]

    return lookup


def build_document_site_log_lookup(app: FastAPI) -> SiteLogBriefLookup:
    """资料模块只读校验施工日志：取原始只读快照，不回调施工日志详情组装。"""

    def lookup(project_id: str, site_log_id: str) -> DocumentSiteLogBrief | None:
        for item in app.state.site_log_repository.list_raw_logs(project_id):
            if item.id != site_log_id:
                continue
            if item.project_id != project_id:
                return None
            return DocumentSiteLogBrief(
                log_id=item.id,
                log_no=item.log_no,
                log_date=item.log_date,
                construction_location=item.construction_location,
                content_summary=_site_log_content_summary(item),
                project_id=item.project_id,
            )
        return None

    return lookup


def _site_log_content_summary(log: SiteLog) -> str:
    """施工内容摘要：优先取日志概述，其次取首条工序内容，只读拼接已有字段。"""
    overview = (log.overview or "").strip()
    if overview:
        return overview[:200]
    for item in log.work_items:
        content = (item.content or "").strip()
        if content:
            return content[:200]
    return ""


def build_site_log_document_lookup(app: FastAPI) -> DocumentSummaryLookup:
    """施工日志反向只读摘要：调用资料仓储的纯本地只读快照，不持有施工日志业务锁。"""

    def lookup(project_id: str, site_log_id: str) -> list[SiteLogDocumentLink]:
        return app.state.document_repository.list_site_log_documents(project_id, site_log_id)

    return lookup


def build_change_document_lookup(app: FastAPI) -> DocumentRecordLookup:
    """工程变更关联资料摘要：取资料档案只读快照，不回调资料详情组装与关联解析。"""

    def lookup(project_id: str, document_id: str) -> DocumentRecord | None:
        try:
            return app.state.document_repository.get_document(project_id, document_id)
        except NotFoundError:
            return None

    return lookup


def build_document_change_lookup(app: FastAPI) -> DocumentChangeLookup:
    """资料反向关联工程变更：调用变更仓储的纯本地只读快照，不持有资料业务锁。"""

    def lookup(project_id: str, document_id: str) -> list[DocumentChangeLink]:
        briefs: list[DocumentChangeBrief] = app.state.change_repository.list_document_change_briefs(
            project_id, document_id
        )
        summaries = [
            DocumentChangeLink(
                change_id=item.change_id,
                code=item.code,
                title=item.title,
                change_type=item.change_type,
                status=item.status,
                proposed_on=item.proposed_on,
                project_id=item.project_id,
            )
            for item in briefs
        ]
        return [item.model_copy(deep=True) for item in summaries]

    return lookup


def build_document_link_resolver(
    app: FastAPI,
) -> Callable[[str, str, str], tuple[str, str] | None]:
    """资料模块跨模块关联的只读解析器：(project_id, module, record_id) -> (code, name)。

    只调用其它模块的 get 查询，不写入上游存储；记录不存在或不属于当前项目返回 None。
    """

    def resolver(project_id: str, module: str, record_id: str) -> tuple[str, str] | None:
        try:
            if module == "wbs":
                task = app.state.task_repository.get(project_id, record_id)
                return (task.code, task.name)
            if module == "subcontract":
                party = app.state.subcontract_repository.get_party(project_id, record_id)
                return (party.code, party.name)
            if module == "quality":
                issue = app.state.quality_repository.get_issue(project_id, record_id)
                return (issue.code, issue.title)
            if module == "safety":
                issue = app.state.safety_repository.get_issue(project_id, record_id)
                return (issue.code, issue.title)
            if module == "equipment":
                equipment = app.state.equipment_repository.get_equipment(project_id, record_id)
                return (equipment.code, equipment.name)
            if module == "labor":
                person = app.state.labor_repository.get_person(project_id, record_id)
                return (person.code, person.name)
            if module == "procurement":
                order = app.state.procurement_repository.get_order(project_id, record_id)
                return (order.code, order.request_code)
        except NotFoundError:
            return None
        return None

    return resolver


def build_change_link_resolver(
    app: FastAPI,
) -> Callable[[str, str, str], tuple[str, str] | None]:
    """变更模块跨模块关联的只读解析器：(project_id, module, record_id) -> (code, name)。

    只调用其它模块的 get 查询，不写入上游存储；记录不存在或不属于当前项目返回 None。
    施工计划任务需要 plan_id，变更模块只关联计划本身。
    """

    def resolver(project_id: str, module: str, record_id: str) -> tuple[str, str] | None:
        try:
            if module == "wbs":
                task = app.state.task_repository.get(project_id, record_id)
                return (task.code, task.name)
            if module == "schedule":
                plan = app.state.schedule_repository.get_plan(project_id, record_id)
                return (plan.code, plan.name)
            if module == "contract":
                contract = app.state.cost_repository.get_contract(project_id, record_id)
                return (contract.code, contract.name)
            if module == "cost_subject":
                subject = app.state.cost_repository.get_subject(project_id, record_id)
                return (subject.code, subject.name)
            if module == "subcontract":
                party = app.state.subcontract_repository.get_party(project_id, record_id)
                return (party.code, party.name)
            if module == "procurement":
                order = app.state.procurement_repository.get_order(project_id, record_id)
                return (order.code, order.request_code)
            if module == "quality":
                issue = app.state.quality_repository.get_issue(project_id, record_id)
                return (issue.code, issue.title)
            if module == "safety":
                issue = app.state.safety_repository.get_issue(project_id, record_id)
                return (issue.code, issue.title)
            if module == "equipment":
                equipment = app.state.equipment_repository.get_equipment(project_id, record_id)
                return (equipment.code, equipment.name)
            if module == "labor":
                person = app.state.labor_repository.get_person(project_id, record_id)
                return (person.code, person.name)
            if module == "document":
                document = app.state.document_repository.get_document(project_id, record_id)
                return (document.code, document.name)
        except NotFoundError:
            return None
        return None

    return resolver


def create_app(settings: Settings | None = None) -> FastAPI:
    """应用工厂。测试可传入独立 Settings 构造应用。"""
    effective_settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        configure_logging(effective_settings.log_level)
        logger = logging.getLogger("construction_pm")
        engine = create_engine(effective_settings.database_url)
        session_factory = create_session_factory(engine)
        redis_client = create_redis_client(effective_settings.redis_url)
        storage = build_storage(effective_settings.storage_backend, effective_settings.storage_root)
        state_holder.current = AppState(
            settings=effective_settings,
            engine=engine,
            session_factory=session_factory,
            redis=redis_client,
            storage=storage,
        )
        app.state.logger = logger
        # 路由层通过 request.app.state.storage 复用同一存储抽象
        app.state.storage = storage
        logger.info("api startup complete env=%s", effective_settings.app_env)
        try:
            yield
        finally:
            await redis_client.aclose()
            await engine.dispose()
            state_holder.current = None
            logger.info("api shutdown complete")

    app = FastAPI(
        title="Construction PM API",
        version=__version__,
        lifespan=lifespan,
        docs_url="/docs",
        openapi_url="/api/v1/openapi.json",
    )
    app.state.settings = effective_settings
    app.state.project_repository = InMemoryProjectRepository()
    app.state.task_repository = InMemoryTaskRepository(
        # 只读反向查询：WBS 任务详情需展示关联的现场施工日志证据。
        # 使用原始快照 list_raw_logs（不附加 WBS 证据、不回调本仓储），避免
        # WBS 持锁 → SiteLog 持锁 → WBS 的递归与锁顺序反转。
        site_logs_lookup=lambda project_id: (
            app.state.site_log_repository.list_raw_logs(project_id)
            if hasattr(app.state, "site_log_repository")
            else []
        ),
        # 进度填报关联日志：只读单条原始快照（不附加 WBS 证据、不回调 WBS），
        # 用于校验存在/同项目与生成证据摘要
        site_log_lookup=lambda project_id, log_id: (
            app.state.site_log_repository.get_raw_log(project_id, log_id)
            if hasattr(app.state, "site_log_repository")
            else None
        ),
        # 进度填报关联工程变更 / 现场签证：只读单条查询，校验存在/同项目与生成证据摘要
        change_lookup=lambda project_id, change_id: (
            app.state.change_repository.get_change(project_id, change_id)
            if hasattr(app.state, "change_repository")
            else None
        ),
        visit_lookup=lambda project_id, visit_id: (
            app.state.change_repository.get_visit(project_id, visit_id)
            if hasattr(app.state, "change_repository")
            else None
        ),
        # WBS 任务详情反向查询现场物料使用记录：遍历当前项目施工日志的原始只读快照，
        # 收集每条 MaterialUseRecord.wbs_task_id == task_id 的记录。
        # 使用 list_raw_logs 而非 list_logs：后者会附加 WBS 证据并回调本仓储，
        # 在 WBS 持锁期间形成递归调用与双仓储锁顺序冲突。
        material_usage_lookup=lambda project_id, task_id: (
            [
                MaterialUsageBrief(
                    id=getattr(record, "id", ""),
                    material_name=getattr(record, "material_name", ""),
                    specification=getattr(record, "specification", ""),
                    used_quantity=(
                        float(record.used_quantity)
                        if getattr(record, "used_quantity", None) is not None
                        else None
                    ),
                    unit=getattr(record, "unit", ""),
                    usage_location=getattr(record, "usage_location", ""),
                    log_no=getattr(log, "log_no", ""),
                    log_date=getattr(log, "log_date", None),
                )
                for log in (
                    app.state.site_log_repository.list_raw_logs(project_id)
                    if hasattr(app.state, "site_log_repository")
                    else []
                )
                for record in (getattr(log, "material_records", None) or [])
                if getattr(record, "wbs_task_id", None) == task_id
            ]
            if hasattr(app.state, "site_log_repository")
            else []
        ),
    )
    app.state.cost_repository = InMemoryCostRepository()
    app.state.procurement_repository = InMemoryProcurementRepository()
    app.state.materials_repository = InMemoryMaterialsRepository()
    # 采购验收与材料入库关联只保存关联登记，双向查询全部只读，不改变库存或采购状态
    app.state.procurement_material_link_repository = InMemoryProcurementMaterialLinkRepository(
        projects=app.state.project_repository,
        procurement=app.state.procurement_repository,
        materials=app.state.materials_repository,
    )
    app.state.procurement_material_link_service = ProcurementMaterialLinkService(
        links=app.state.procurement_material_link_repository,
        procurement=app.state.procurement_repository,
        materials=app.state.materials_repository,
    )
    app.state.logistics_repository = InMemoryLogisticsRepository()
    # 质量模块只通过只读查询关联 WBS 任务与物料档案，不写入其它模块存储
    app.state.quality_repository = InMemoryQualityRepository(
        wbs_lookup=lambda project_id, task_id: app.state.task_repository.get(project_id, task_id),
        material_lookup=lambda project_id, material_id: app.state.materials_repository.get_material(
            project_id, material_id
        ),
        site_log_lookup=lambda project_id, log_id: app.state.site_log_repository.get_log(
            project_id, log_id
        ),
    )
    # 安全模块只通过只读查询关联 WBS 任务与施工日志，不写入其它模块存储
    app.state.safety_repository = InMemorySafetyRepository(
        wbs_lookup=lambda project_id, task_id: app.state.task_repository.get(project_id, task_id),
        # 施工日志校验使用原始快照，避免施工日志详情回调 Safety Lookup 形成锁环
        site_log_lookup=lambda project_id, log_id: app.state.site_log_repository.get_raw_log(
            project_id, log_id
        ),
    )
    # 设备模块只通过只读查询关联 WBS、物料、后勤、安全数据，不写入其它模块存储
    app.state.equipment_repository = InMemoryEquipmentRepository(
        wbs_lookup=lambda project_id, task_id: app.state.task_repository.get(project_id, task_id),
        material_lookup=lambda project_id, material_id: app.state.materials_repository.get_material(
            project_id, material_id
        ),
        facility_lookup=lambda project_id, facility_id: app.state.logistics_repository.get_facility(
            project_id, facility_id
        ),
        resource_lookup=lambda project_id, resource_id: app.state.logistics_repository.get_resource(
            project_id, resource_id
        ),
        safety_inspection_lookup=lambda project_id, inspection_id: (
            app.state.safety_repository.get_inspection(project_id, inspection_id)
        ),
        safety_hazard_lookup=lambda project_id, hazard_id: app.state.safety_repository.get_hazard(
            project_id, hazard_id
        ),
        site_log_equipment_usage_lookup=build_equipment_usage_lookup(app),
    )
    # 劳务模块只通过只读查询关联 WBS 任务与安全培训记录，不写入其它模块存储
    app.state.labor_repository = InMemoryLaborRepository(
        wbs_lookup=lambda project_id, task_id: app.state.task_repository.get(project_id, task_id),
        safety_training_lookup=lambda project_id, training_id: (
            app.state.safety_repository.get_training(project_id, training_id)
        ),
        site_log_labor_usage_lookup=build_labor_usage_lookup(app),
    )
    # 计划模块只通过只读查询关联 WBS 任务，不修改 WBS 或其它模块存储
    # 施工日志证据查询为惰性闭包：施工日志仓储在计划仓储之后装配，调用时才解析
    def _site_log_evidence(project_id: str) -> list[SiteLogEvidence]:
        return [
            SiteLogEvidence(
                id=log.id,
                project_id=log.project_id,
                log_no=log.log_no,
                log_date=log.log_date,
                weekday=log.weekday,
                title=log.title,
                overview=log.overview,
                status=log.status,
                weather=log.weather,
                construction_location=log.construction_location,
                construction_team=log.construction_team,
                wbs_task_ids=list(log.wbs_task_ids),
                recorder=log.events[0].operator if log.events else None,
                created_at=log.created_at,
            )
            for log in app.state.site_log_repository.list_raw_logs(project_id)
        ]

    # WBS 进度历史证据查询同样为惰性闭包：复用 TaskRepository.history 只读能力，
    # 仅拷贝真实字段，不修改 WBS 历史
    def _wbs_progress_evidence(project_id: str, task_id: str) -> list[WbsProgressEvidence]:
        return [
            WbsProgressEvidence(
                id=record.id,
                project_id=record.project_id,
                task_id=record.task_id,
                task_code=record.task_code,
                changed_at=record.changed_at,
                before_percent=record.before_percent,
                after_percent=record.after_percent,
                before_status=record.before_status,
                after_status=record.after_status,
                before_actual_start=record.before_actual_start,
                after_actual_start=record.after_actual_start,
                before_actual_end=record.before_actual_end,
                after_actual_end=record.after_actual_end,
                note=record.note,
                site_log_ids=record.site_log_ids,
                change_record_ids=record.change_record_ids,
                visit_record_ids=record.visit_record_ids,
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
                    for brief in record.site_logs
                ],
                change_records=[
                    ExecutionEvidenceBriefChange(
                        id=brief.id,
                        code=brief.code,
                        title=brief.title,
                        change_type=brief.change_type,
                        status=brief.status,
                    )
                    for brief in record.change_records
                ],
                visit_records=[
                    ExecutionEvidenceBriefVisit(
                        id=brief.id,
                        code=brief.code,
                        event_type=brief.event_type,
                        event_description=brief.event_description,
                        status=brief.status,
                    )
                    for brief in record.visit_records
                ],
            )
            for record in app.state.task_repository.history(project_id, task_id)
        ]

    def _testing_report_evidence(report: Any) -> TestingEvidenceReport:
        return TestingEvidenceReport(
            report_id=report.id,
            report_no=report.report_no,
            sample_id=report.sample_id,
            order_id=report.order_id,
            agency_name=report.agency_name,
            report_date=report.report_date,
            test_item=report.test_item,
            parameters=[
                TestingEvidenceParameter(
                    parameter=item.parameter,
                    result_value=item.result_value,
                    unit=item.unit,
                    standard_desc=item.standard_desc,
                    conclusion=item.conclusion,
                )
                for item in report.parameters
            ],
            conclusion=report.conclusion,
            review_status=report.review_status,
            remark=report.remark,
        )

    # 工程试验检测证据：仅使用显式关联字段（计划 wbs_task_id → 取样 plan_id →
    # 委托 items[].sample_id → 报告 sample_id + order_id），只读拷贝，不修改检测数据
    def _testing_evidence(project_id: str, wbs_task_id: str) -> list[Any]:
        repo = app.state.testing_repository
        samples = repo.list_samples(project_id)
        orders = repo.list_orders(project_id)
        reports = repo.list_reports(project_id)
        plan_evidence = []
        for plan in repo.list_plans(project_id):
            if plan.project_id != project_id or plan.wbs_task_id != wbs_task_id:
                continue
            plan_samples = []
            for sample in samples:
                if sample.project_id != project_id or sample.plan_id != plan.id:
                    continue
                sample_orders = []
                for order in sorted(orders, key=lambda row: (row.order_no, row.id)):
                    if order.project_id != project_id:
                        continue
                    if sample.id not in {item.sample_id for item in order.items}:
                        continue
                    order_reports = [
                        _testing_report_evidence(report)
                        for report in sorted(
                            reports, key=lambda row: (row.report_no, row.id)
                        )
                        if report.project_id == project_id
                        and report.order_id == order.id
                        and report.sample_id == sample.id
                    ]
                    sample_orders.append(
                        TestingEvidenceOrder(
                            order_id=order.id,
                            order_no=order.order_no,
                            agency_name=order.agency_name,
                            order_date=order.order_date,
                            submit_date=order.submit_date,
                            expected_report_date=order.expected_report_date,
                            status=order.status,
                            sample_ids=[item.sample_id for item in order.items],
                            reports=order_reports,
                        )
                    )
                plan_samples.append(
                    TestingEvidenceSample(
                        sample_id=sample.id,
                        sample_no=sample.sample_no,
                        plan_id=plan.id,
                        sample_date=sample.sample_date,
                        sample_name=sample.sample_name,
                        specification=sample.specification,
                        batch_no=sample.batch_no,
                        sample_quantity=sample.sample_quantity,
                        unit=sample.unit,
                        status=sample.status,
                        site_log_id=sample.site_log_id,
                        orders=sample_orders,
                        reports=[
                            _testing_report_evidence(report)
                            for report in sorted(
                                reports, key=lambda row: (row.report_no, row.id)
                            )
                            if report.project_id == project_id
                            and report.sample_id == sample.id
                        ],
                    )
                )
            plan_evidence.append(
                TestingEvidencePlan(
                    plan_id=plan.id,
                    plan_no=plan.plan_no,
                    test_category=plan.test_category,
                    test_item=plan.test_item,
                    material_name=plan.material_name,
                    component=plan.component,
                    location=plan.location,
                    planned_sample_date=plan.planned_sample_date,
                    planned_submit_date=plan.planned_submit_date,
                    status=plan.status,
                    samples=plan_samples,
                )
            )
        return plan_evidence

    # 材料实际消耗证据：归集记录与冲正记录仅按 wbs_task_id 精确匹配当前任务，
    # 复用现场物料追溯与材料成本归集只读查询，不写任何库存、采购或归集数据
    def _material_evidence(project_id: str, wbs_task_id: str) -> Any:
        cost_service = app.state.material_cost_service
        trace_service = app.state.site_material_trace_service
        records = [
            record
            for record in cost_service.list_records(project_id)
            if record.project_id == project_id and record.wbs_task_id == wbs_task_id
        ]
        reversals = [
            reversal
            for reversal in cost_service.list_reversals(project_id)
            if reversal.project_id == project_id and reversal.wbs_task_id == wbs_task_id
        ]
        reversals_by_record: dict[str, list[Any]] = {}
        for reversal in reversals:
            reversals_by_record.setdefault(reversal.original_allocation_id, []).append(reversal)
        logs: dict[str, MaterialEvidenceLog] = {}
        site_log_repository = app.state.site_log_repository
        wbs_log_ids = {
            log.id
            for log in site_log_repository.list_raw_logs(project_id)
            if log.project_id == project_id
            and any(record.wbs_task_id == wbs_task_id for record in log.material_records)
        }
        for site_log_id in sorted(wbs_log_ids):
            log_trace = trace_service.site_log_trace(project_id, site_log_id)
            usages = [
                MaterialEvidenceUsage(
                    usage_record_id=usage.usage_record_id,
                    material_id=usage.material_id,
                    material_code=usage.material_code,
                    material_name=usage.material_name,
                    specification=usage.specification,
                    unit=usage.unit,
                    usage_location=usage.usage_location,
                    used_quantity=usage.used_quantity,
                    issued_quantity=usage.issued_quantity,
                    difference_quantity=usage.difference_quantity,
                    traceable=usage.traceable,
                    untraceable_reason=usage.untraceable_reason,
                    movements=[
                        MaterialEvidenceMovement(
                            movement_id=link.movement_id,
                            movement_document_id=(
                                link.movement.document_id if link.movement else ""
                            ),
                            movement_document_code=(
                                link.movement.document_code if link.movement else ""
                            ),
                            warehouse_id=link.warehouse_id,
                            warehouse_name=link.warehouse_name,
                            quantity=link.movement.quantity if link.movement else Decimal("0"),
                            date=link.movement.date if link.movement else "",
                            linked_quantity=link.linked_quantity,
                            allocation_status=link.allocation_status,
                            traceable=link.traceable,
                            untraceable_reason=link.untraceable_reason,
                            sources=[
                                MaterialEvidenceAllocationSource(
                                    allocation_id=source.allocation_id,
                                    inbound_movement_id=source.inbound_movement_id,
                                    receipt_id=source.receipt_id,
                                    allocated_quantity=source.allocated_quantity,
                                    status=source.status,
                                    order_id=source.procurement.order_id,
                                    order_code=source.procurement.order_code,
                                    order_line_id="",
                                    procurement_receipt_id=(
                                        source.procurement.procurement_receipt_id
                                    ),
                                    traceable=source.traceable,
                                    untraceable_reason=source.untraceable_reason,
                                )
                                for source in link.sources
                            ],
                        )
                        for link in usage.links
                    ],
                )
                for usage in log_trace.usages
                if usage.wbs_task_id == wbs_task_id
            ]
            if not usages:
                continue
            logs[log_trace.site_log_id] = MaterialEvidenceLog(
                site_log_id=log_trace.site_log_id,
                log_no=log_trace.log_no,
                log_date=log_trace.log_date,
                status=log_trace.status,
                title=log_trace.title,
                construction_location=log_trace.construction_location,
                usages=usages,
            )
        allocations = []
        for record in sorted(records, key=lambda item: (item.log_date, item.created_at, item.id)):
            record_reversals = sorted(
                reversals_by_record.get(record.id, []), key=lambda item: item.created_at
            )
            reversed_quantity = sum(
                (item.quantity for item in record_reversals), Decimal("0")
            )
            reversed_amount = sum((item.amount for item in record_reversals), Decimal("0"))
            allocations.append(
                MaterialEvidenceAllocation(
                    record_id=record.id,
                    site_log_id=record.site_log_id,
                    log_no=record.log_no,
                    log_date=record.log_date,
                    usage_record_id=record.usage_record_id,
                    movement_id=record.movement_id,
                    movement_document_id=record.movement_document_id,
                    movement_document_code=record.movement_document_code,
                    allocation_id=record.allocation_id,
                    request_id=record.request_id,
                    requested_quantity=record.requested_quantity,
                    material_id=record.material_id,
                    material_code=record.material_code,
                    material_name=record.material_name,
                    specification=record.specification,
                    unit=record.unit,
                    wbs_task_id=record.wbs_task_id,
                    wbs_task_code=record.wbs_task_code,
                    wbs_task_name=record.wbs_task_name,
                    inbound_movement_id=record.inbound_movement_id,
                    warehouse_id=record.warehouse_id,
                    warehouse_name=record.warehouse_name,
                    quantity=record.quantity,
                    unit_price=record.unit_price,
                    tax_rate=record.tax_rate,
                    amount=record.amount,
                    price_source=record.price_source,
                    subject_id=record.subject_id,
                    subject_code=record.subject_code,
                    subject_name=record.subject_name,
                    order_id=record.order_id,
                    order_code=record.order_code,
                    order_line_id=record.order_line_id,
                    procurement_receipt_id=record.procurement_receipt_id,
                    receipt_id=record.receipt_id,
                    note=record.note,
                    created_at=record.created_at,
                    reversed_quantity=reversed_quantity,
                    remaining_quantity=record.quantity - reversed_quantity,
                    reversed_amount=reversed_amount,
                    remaining_amount=record.amount - reversed_amount,
                    reversals=[
                        MaterialEvidenceReversal(
                            reversal_id=item.id,
                            quantity=item.quantity,
                            amount=item.amount,
                            reason=item.reason,
                            unit_price=item.unit_price,
                            tax_rate=item.tax_rate,
                            created_at=item.created_at,
                        )
                        for item in record_reversals
                    ],
                )
            )
        usage_rows = [usage for log in logs.values() for usage in log.usages]
        return MaterialEvidence(
            site_log_count=len(logs),
            usage_count=len(usage_rows),
            movement_count=sum(len(usage.movements) for usage in usage_rows),
            allocation_source_count=sum(
                len(movement.sources) for usage in usage_rows for movement in usage.movements
            ),
            allocation_count=len(allocations),
            reversal_count=len(reversals),
            registered_usage_quantity=sum(
                (usage.used_quantity or Decimal("0") for usage in usage_rows), Decimal("0")
            ),
            issued_quantity=sum((usage.issued_quantity for usage in usage_rows), Decimal("0")),
            verified_source_quantity=sum(
                (
                    source.allocated_quantity
                    for usage in usage_rows
                    for movement in usage.movements
                    for source in movement.sources
                    if source.traceable
                ),
                Decimal("0"),
            ),
            allocated_quantity=sum((row.quantity for row in allocations), Decimal("0")),
            reversed_quantity=sum((row.reversed_quantity for row in allocations), Decimal("0")),
            remaining_effective_quantity=sum(
                (row.remaining_quantity for row in allocations), Decimal("0")
            ),
            untraceable_quantity=sum(
                (
                    usage.used_quantity or Decimal("0")
                    for usage in usage_rows
                    if not usage.traceable
                ),
                Decimal("0"),
            ),
            unverifiable_amount_quantity=sum(
                (
                    row.quantity
                    for row in allocations
                    if not row.price_source or row.price_source == "unavailable"
                ),
                Decimal("0"),
            ),
            logs=sorted(logs.values(), key=lambda item: (item.log_date, item.log_no), reverse=True),
            allocations=allocations,
        )

    # 设备实际投入证据：仅按施工日志设备投入记录的显式 wbs_task_id 匹配当前任务，
    # 设备档案通过设备仓储只读查询，不改变设备状态、分配、维修或费用
    def _equipment_evidence(project_id: str, wbs_task_id: str) -> EquipmentEvidence:
        equipment_repository = app.state.equipment_repository
        records: list[EquipmentEvidenceRecord] = []
        log_ids: set[str] = set()
        for log in app.state.site_log_repository.list_raw_logs(project_id):
            if log.project_id != project_id:
                continue
            for item in log.equipment_records:
                if item.wbs_task_id != wbs_task_id:
                    continue
                log_ids.add(log.id)
                profile_status = "unlinked"
                reason = ""
                profile: EquipmentEvidenceProfile | None = None
                if item.equipment_id:
                    try:
                        asset = equipment_repository.get_equipment(project_id, item.equipment_id)
                    except NotFoundError:
                        profile_status = "unlinked"
                        reason = "设备档案不存在或不属于当前项目"
                    except Exception as exc:
                        profile_status = "unavailable"
                        reason = f"设备档案暂不可查询：{exc}"
                    else:
                        profile_status = "linked"
                        profile = EquipmentEvidenceProfile(
                            equipment_id=asset.id,
                            code=asset.code,
                            name=asset.name,
                            category=asset.category,
                            model=asset.model,
                            specification=asset.specification,
                            unit=asset.unit,
                            status=asset.status,
                            location=asset.current_location,
                            ownership=asset.source,
                            owner_unit=asset.owner_unit,
                        )
                else:
                    reason = "投入记录未关联设备档案"
                records.append(
                    EquipmentEvidenceRecord(
                        usage_record_id=item.id,
                        site_log_id=log.id,
                        log_no=log.log_no,
                        log_date=log.log_date,
                        log_title=log.title,
                        equipment_id=item.equipment_id,
                        equipment_name=item.equipment_name,
                        equipment_no=item.equipment_no,
                        usage_location=item.usage_location,
                        machine_shift=item.machine_shift,
                        usage_hours=item.usage_hours,
                        work_status=item.work_status,
                        fault_status=item.fault_status,
                        remark=item.remark,
                        profile_status=profile_status,
                        profile_unavailable_reason=reason,
                        profile=profile,
                    )
                )
        records.sort(key=lambda row: (row.log_date, row.log_no, row.usage_record_id), reverse=True)
        return EquipmentEvidence(
            log_count=len(log_ids),
            record_count=len(records),
            equipment_count=len(
                {row.equipment_id for row in records if row.equipment_id}
            ),
            linked_profile_count=sum(1 for row in records if row.profile_status == "linked"),
            unlinked_profile_count=sum(1 for row in records if row.profile_status == "unlinked"),
            unavailable_profile_count=sum(
                1 for row in records if row.profile_status == "unavailable"
            ),
            total_machine_shift=sum(
                (row.machine_shift or Decimal("0") for row in records), Decimal("0")
            ),
            total_usage_hours=sum(
                (row.usage_hours or Decimal("0") for row in records), Decimal("0")
            ),
            records=records,
        )

    # 劳务实际投入证据：仅按施工日志人员投入记录的显式 wbs_task_id 匹配当前任务，
    # 劳务公司与班组档案通过劳务仓储只读查询，不改变考勤、工资、人工费或组织档案
    def _labor_evidence(project_id: str, wbs_task_id: str) -> LaborEvidence:
        labor_repository = app.state.labor_repository
        records: list[LaborEvidenceRecord] = []
        log_ids: set[str] = set()
        for log in app.state.site_log_repository.list_raw_logs(project_id):
            if log.project_id != project_id:
                continue
            for item in log.labor_records:
                if item.wbs_task_id != wbs_task_id:
                    continue
                log_ids.add(log.id)
                company_status = "unlinked"
                company_reason = ""
                company: LaborEvidenceCompany | None = None
                if item.company_id:
                    try:
                        obj = labor_repository.get_company(project_id, item.company_id)
                    except NotFoundError:
                        company_reason = "劳务公司档案不存在或不属于当前项目"
                    except Exception as exc:
                        company_status = "unavailable"
                        company_reason = f"劳务公司档案暂不可查询：{exc}"
                    else:
                        company_status = "linked"
                        company = LaborEvidenceCompany(
                            company_id=obj.id,
                            code=obj.code,
                            name=obj.name,
                            credit_code=obj.credit_code,
                            qualification_level=obj.qualification_level,
                            status=obj.status,
                        )
                else:
                    company_reason = "投入记录未关联劳务公司档案"
                team_status = "unlinked"
                team_reason = ""
                team: LaborEvidenceTeam | None = None
                if item.team_id:
                    try:
                        team_obj = labor_repository.get_team(project_id, item.team_id)
                    except NotFoundError:
                        team_reason = "劳务班组档案不存在或不属于当前项目"
                    except Exception as exc:
                        team_status = "unavailable"
                        team_reason = f"劳务班组档案暂不可查询：{exc}"
                    else:
                        team_status = "linked"
                        team = LaborEvidenceTeam(
                            team_id=team_obj.id,
                            code=team_obj.code,
                            name=team_obj.name,
                            company_id=team_obj.company_id,
                            leader=team_obj.leader,
                            trade=team_obj.trade,
                            work_area=team_obj.work_area,
                            status=team_obj.status,
                        )
                else:
                    team_reason = "投入记录未关联劳务班组档案"
                records.append(
                    LaborEvidenceRecord(
                        usage_record_id=item.id,
                        site_log_id=log.id,
                        log_no=log.log_no,
                        log_date=log.log_date,
                        log_title=log.title,
                        company_id=item.company_id,
                        labor_company=item.labor_company,
                        team_id=item.team_id,
                        team=item.team,
                        trade=item.trade,
                        attendance_count=item.attendance_count,
                        working_count=item.working_count,
                        absence_count=item.absence_count,
                        work_content=item.work_content,
                        remark=item.remark,
                        company_profile_status=company_status,
                        company_unavailable_reason=company_reason,
                        company_profile=company,
                        team_profile_status=team_status,
                        team_unavailable_reason=team_reason,
                        team_profile=team,
                    )
                )
        records.sort(key=lambda row: (row.log_date, row.log_no, row.usage_record_id), reverse=True)
        return LaborEvidence(
            log_count=len(log_ids),
            record_count=len(records),
            company_count=len({row.company_id for row in records if row.company_id}),
            team_count=len({row.team_id for row in records if row.team_id}),
            trade_count=len({row.trade for row in records if row.trade}),
            total_attendance_count=sum(row.attendance_count for row in records),
            total_working_count=sum(row.working_count for row in records),
            total_absence_count=sum(row.absence_count for row in records),
            linked_company_count=sum(
                1 for row in records if row.company_profile_status == "linked"
            ),
            unlinked_company_count=sum(
                1 for row in records if row.company_profile_status == "unlinked"
            ),
            unavailable_company_count=sum(
                1 for row in records if row.company_profile_status == "unavailable"
            ),
            linked_team_count=sum(1 for row in records if row.team_profile_status == "linked"),
            unlinked_team_count=sum(1 for row in records if row.team_profile_status == "unlinked"),
            unavailable_team_count=sum(
                1 for row in records if row.team_profile_status == "unavailable"
            ),
            records=records,
        )

    # 安全检查与隐患整改证据：仅按安全检查、安全隐患记录的显式 wbs_task_id 匹配当前任务，
    # 全部读取安全仓储只读快照，不改变检查结论、隐患状态、整改或复查记录
    def _safety_evidence(project_id: str, wbs_task_id: str) -> SafetyEvidence:
        safety_repository = app.state.safety_repository
        inspections: list[SafetyEvidenceInspection] = []
        for item in safety_repository.list_raw_inspections(project_id):
            if item.project_id != project_id or item.wbs_task_id != wbs_task_id:
                continue
            inspections.append(
                SafetyEvidenceInspection(
                    inspection_id=item.id,
                    inspection_code=item.code,
                    title=item.title,
                    inspection_type=item.type,
                    area=item.area,
                    location=item.location,
                    inspector=item.inspector,
                    inspected_at=item.inspected_at,
                    content="；".join(
                        part
                        for part in (
                            item.description,
                            "；".join(
                                f"{row.name}：{row.result}"
                                + (f"（{row.note}）" if row.note else "")
                                for row in item.items
                            ),
                        )
                        if part
                    ),
                    item_count=len(item.items),
                    unqualified_item_count=sum(
                        1 for row in item.items if row.result == "unqualified"
                    ),
                    result=item.result,
                    issue_count=item.issue_count,
                    site_log_id=item.site_log_id,
                    hazard_id=item.hazard_id,
                )
            )
        issues = [
            item
            for item in safety_repository.list_raw_issues(project_id)
            if item.project_id == project_id and item.wbs_task_id == wbs_task_id
        ]
        rectifications = safety_repository.list_raw_rectifications(project_id)
        reviews = safety_repository.list_raw_reviews(project_id)
        inspection_codes = {row.inspection_id: row.inspection_code for row in inspections}
        issue_rows: list[SafetyEvidenceIssue] = []
        for issue in issues:
            issue_reviews = sorted(
                (row for row in reviews if row.issue_id == issue.id),
                key=lambda row: (row.reviewed_at, row.code),
                reverse=True,
            )
            rectification_rows = sorted(
                (
                    SafetyEvidenceRectification(
                        rectification_id=row.id,
                        rectification_code=row.code,
                        responsible_unit=row.responsible_unit,
                        responsible_person=row.responsible_person,
                        requirement=row.requirement,
                        measures=row.measures,
                        deadline=row.deadline,
                        status=row.status,
                        completed_at=row.completed_at,
                        completion_description=row.completion_description,
                        completion_result=row.completion_result,
                        returned_count=row.returned_count,
                        return_reason=row.return_reason,
                    )
                    for row in rectifications
                    if row.project_id == project_id and row.issue_id == issue.id
                ),
                key=lambda row: row.rectification_code,
                reverse=True,
            )
            issue_rows.append(
                SafetyEvidenceIssue(
                    issue_id=issue.id,
                    issue_code=issue.code,
                    title=issue.title,
                    issue_type=issue.type,
                    description=issue.description,
                    severity=issue.severity,
                    location=issue.location,
                    status=issue.status,
                    responsible_unit=issue.responsible_unit,
                    responsible_person=issue.responsible_person,
                    rectification_deadline=issue.rectification_deadline,
                    discovered_at=issue.discovered_at,
                    inspection_id=issue.inspection_id,
                    inspection_code=inspection_codes.get(issue.inspection_id or "", ""),
                    hazard_id=issue.hazard_id,
                    closed_at=issue.closed_at,
                    # 只有复查通过的隐患才算闭环，隐患状态关闭但无复查记录时不标记
                    closed_by_review=any(row.result == "passed" for row in issue_reviews),
                    rectifications=rectification_rows,
                    reviews=[
                        SafetyEvidenceReview(
                            review_id=row.id,
                            review_code=row.code,
                            rectification_id=row.rectification_id,
                            reviewer=row.reviewer,
                            reviewed_at=row.reviewed_at,
                            result=row.result,
                            opinion=row.opinion,
                        )
                        for row in issue_reviews
                    ],
                )
            )
        inspections.sort(key=lambda row: (row.inspected_at, row.inspection_code), reverse=True)
        issue_rows.sort(key=lambda row: (row.discovered_at, row.issue_code), reverse=True)
        rectification_statuses = [
            row.status for issue in issue_rows for row in issue.rectifications
        ]
        return SafetyEvidence(
            inspection_count=len(inspections),
            unqualified_inspection_count=sum(
                1 for row in inspections if row.result == "unqualified"
            ),
            issue_count=len(issue_rows),
            closed_issue_count=sum(1 for row in issue_rows if row.status == "closed"),
            open_issue_count=sum(1 for row in issue_rows if row.status != "closed"),
            rectification_count=len(rectification_statuses),
            submitted_rectification_count=sum(
                1 for row in rectification_statuses if row == "submitted"
            ),
            passed_rectification_count=sum(
                1 for row in rectification_statuses if row == "passed"
            ),
            review_count=sum(len(row.reviews) for row in issue_rows),
            passed_review_count=sum(
                1 for row in issue_rows for review in row.reviews if review.result == "passed"
            ),
            inspections=inspections,
            issues=issue_rows,
        )

    def _subcontract_measurement_evidence(
        project_id: str, wbs_task_id: str
    ) -> SubcontractMeasurementEvidence:
        """按 WBS 任务读取分包工程量申报与计量记录只读快照。

        严格按 measurement.project_id 与显式 measurement.wbs_task_id 精确匹配，
        不按合同、清单、名称、部位或日期推断归属；只读取原始计量记录，不确认、
        不更正、不改变任何计量或计划任务数据。
        """
        repository = getattr(app.state, "subcontract_repository", None)
        records: list[SubcontractMeasurementEvidenceRecord] = []
        codes: dict[str, str] = {}
        if repository is not None:
            measurements = [
                item
                for item in repository.list_measurements(project_id)
                if item.project_id == project_id and item.wbs_task_id == wbs_task_id
            ]
            codes = {item.id: item.code for item in measurements}
            contracts = {
                item.id: item for item in repository.list_contracts(project_id)
            }
            parties = {
                item.id: item for item in repository.list_parties(project_id, status=None)
            }
            for item in measurements:
                contract = contracts.get(item.contract_id)
                party_id = contract.party_id if contract is not None else ""
                party = parties.get(party_id)
                if party is not None:
                    party_name = party.name
                else:
                    party_name = contract.party_name if contract is not None else ""
                status = item.status
                records.append(
                    SubcontractMeasurementEvidenceRecord(
                        measurement_id=item.id,
                        measurement_code=item.code,
                        contract_id=item.contract_id,
                        contract_code=contract.code if contract is not None else "",
                        contract_name=contract.name if contract is not None else "",
                        party_id=party_id,
                        party_name=party_name,
                        item_id=item.item_id,
                        item_code=item.item_code,
                        item_name=item.item_name,
                        unit=item.unit,
                        wbs_task_id=item.wbs_task_id or "",
                        period=item.period,
                        declared_date=item.declared_date,
                        declared_quantity=item.declared_quantity,
                        reviewed_quantity=item.reviewed_quantity,
                        confirmed_quantity=item.confirmed_quantity,
                        confirmed_amount=item.confirmed_amount,
                        status=status,
                        is_confirmed=status == "confirmed",
                        correction_of=item.correction_of,
                        correction_of_code=codes.get(item.correction_of or "", ""),
                        is_correction=item.correction_of is not None,
                        created_at=item.created_at,
                    )
                )
        records.sort(key=lambda row: (row.created_at, row.measurement_code), reverse=True)
        statuses = [row.status for row in records]
        return SubcontractMeasurementEvidence(
            measurement_count=len(records),
            confirmed_count=sum(1 for status in statuses if status == "confirmed"),
            pending_count=sum(
                1 for status in statuses if status in ("submitted", "reviewed", "approved")
            ),
            returned_count=sum(1 for status in statuses if status == "returned"),
            rejected_count=sum(1 for status in statuses if status == "rejected"),
            voided_count=sum(1 for status in statuses if status == "voided"),
            correction_count=sum(1 for row in records if row.is_correction),
            records=records,
        )

    app.state.schedule_repository = InMemoryScheduleRepository(
        wbs_lookup=lambda project_id, task_id: app.state.task_repository.get(project_id, task_id),
        site_log_lookup=_site_log_evidence,
        wbs_history_lookup=_wbs_progress_evidence,
        testing_lookup=_testing_evidence,
        material_lookup=_material_evidence,
        equipment_lookup=_equipment_evidence,
        labor_lookup=_labor_evidence,
        safety_lookup=_safety_evidence,
        subcontract_lookup=_subcontract_measurement_evidence,
    )

    # 分包模块只通过只读查询关联 WBS、施工计划、质量、安全、劳务数据，不修改其它模块存储
    def _schedule_task_lookup(project_id: str, plan_id: str, task_id: str) -> Any:
        for task in app.state.schedule_repository.list_tasks(project_id, plan_id):
            if task.id == task_id:
                return task
        raise NotFoundError("施工计划任务不存在")

    app.state.subcontract_repository = InMemorySubcontractRepository(
        wbs_task_lookup=lambda project_id, task_id: app.state.task_repository.get(
            project_id, task_id
        ),
        schedule_plan_lookup=lambda project_id, plan_id: app.state.schedule_repository.get_plan(
            project_id, plan_id
        ),
        schedule_task_lookup=_schedule_task_lookup,
        quality_issue_lookup=lambda project_id, issue_id: app.state.quality_repository.get_issue(
            project_id, issue_id
        ),
        safety_issue_lookup=lambda project_id, issue_id: app.state.safety_repository.get_issue(
            project_id, issue_id
        ),
        labor_team_lookup=lambda project_id, team_id: app.state.labor_repository.get_team(
            project_id, team_id
        ),
        labor_person_lookup=lambda project_id, person_id: app.state.labor_repository.get_person(
            project_id, person_id
        ),
        # 施工日志只读校验：取原始快照，不触发施工日志详情组装与 WBS 证据回调，避免锁嵌套
        site_log_lookup=_site_log_raw_lookup(app),
    )

    # 资料模块：跨模块关联只通过只读查询校验项目归属，不修改其它模块存储
    app.state.document_repository = InMemoryDocumentRepository(
        link_resolver=build_document_link_resolver(app),
        site_log_lookup=build_document_site_log_lookup(app),
        change_lookup=build_document_change_lookup(app),
    )
    # 变更模块：WBS / 计划 / 合同 / 成本科目 / 分包 / 资料 均只读校验
    # 资料摘要只读取资料仓储快照，不触发资料模块的反向变更查询，避免锁嵌套
    app.state.change_repository = InMemoryChangeRepository(
        link_resolver=build_change_link_resolver(app),
        document_lookup=build_change_document_lookup(app),
    )

    # 结算模块只读取上游展示字段与状态，不修改任何上游模块数据
    def _settlement_cost_contract(project_id: str, contract_id: str) -> UpstreamContract | None:
        try:
            contract = app.state.cost_repository.get_contract(project_id, contract_id)
        except NotFoundError:
            return None
        return UpstreamContract(
            id=contract.id,
            code=contract.code,
            name=contract.name,
            amount=contract.current_amount,
            tax_rate=contract.tax_rate,
        )

    def _settlement_subcontract_contract(
        project_id: str, contract_id: str
    ) -> UpstreamContract | None:
        try:
            contract = app.state.subcontract_repository.get_contract(project_id, contract_id)
        except NotFoundError:
            return None
        party_name = ""
        if contract.party_id:
            try:
                party_name = app.state.subcontract_repository.get_party(
                    project_id, contract.party_id
                ).name
            except NotFoundError:
                pass
        return UpstreamContract(
            id=contract.id,
            code=contract.code,
            name=contract.name,
            amount=contract.amount_incl_tax,
            party_name=party_name,
            tax_rate=contract.tax_rate,
        )

    def _settlement_upstream_item(item: Any, contract_code: str) -> UpstreamItem:
        return UpstreamItem(
            id=item.id,
            code=item.code,
            name=item.name,
            unit=item.unit,
            quantity=item.quantity,
            unit_price=item.unit_price,
            contract_id=item.contract_id,
            contract_code=contract_code,
        )

    def _settlement_subcontract_item(project_id: str, item_id: str) -> UpstreamItem | None:
        for contract in app.state.subcontract_repository.list_contracts(project_id):
            for item in app.state.subcontract_repository.list_items(project_id, contract.id):
                if item.id == item_id:
                    return _settlement_upstream_item(item, contract.code)
        return None

    def _settlement_subcontract_items(project_id: str, contract_id: str) -> list[UpstreamItem]:
        try:
            contract = app.state.subcontract_repository.get_contract(project_id, contract_id)
            items = app.state.subcontract_repository.list_items(project_id, contract_id)
        except NotFoundError:
            return []
        return [_settlement_upstream_item(item, contract.code) for item in items]

    def _settlement_change(project_id: str, record_id: str) -> UpstreamRecord | None:
        try:
            record = app.state.change_repository.get_change(project_id, record_id)
        except NotFoundError:
            return None
        return UpstreamRecord(
            id=record.id, code=record.code, name=record.title, status=record.status
        )

    def _settlement_visit(project_id: str, record_id: str) -> UpstreamRecord | None:
        try:
            record = app.state.change_repository.get_visit(project_id, record_id)
        except NotFoundError:
            return None
        return UpstreamRecord(
            id=record.id,
            code=record.code,
            name=record.event_location or record.event_description,
            status=record.status,
        )

    def _settlement_document(project_id: str, record_id: str) -> UpstreamRecord | None:
        try:
            record = app.state.document_repository.get_document(project_id, record_id)
        except NotFoundError:
            return None
        return UpstreamRecord(
            id=record.id, code=record.code, name=record.name, status=record.status
        )

    app.state.settlement_repository = InMemorySettlementRepository(
        cost_contract_lookup=_settlement_cost_contract,
        subcontract_contract_lookup=_settlement_subcontract_contract,
        subcontract_item_lookup=_settlement_subcontract_item,
        subcontract_items_lookup=_settlement_subcontract_items,
        change_lookup=_settlement_change,
        visit_lookup=_settlement_visit,
        document_lookup=_settlement_document,
        project_exists=lambda project_id: app.state.project_repository.get(project_id) is not None,
    )

    # 施工日志：关联上游数据仅只读校验项目归属，不修改任何上游台账
    app.state.site_log_repository = InMemorySiteLogRepository(
        project_exists=lambda project_id: app.state.project_repository.get(project_id) is not None,
        wbs_lookup=lambda project_id, task_id: app.state.task_repository.get_raw(
            project_id, task_id
        ),
        labor_lookup=lambda project_id, person_id: app.state.labor_repository.get_person(
            project_id, person_id
        ),
        labor_company_lookup=lambda project_id, company_id: app.state.labor_repository.get_company(
            project_id, company_id
        ),
        labor_team_lookup=lambda project_id, team_id: app.state.labor_repository.get_team(
            project_id, team_id
        ),
        equipment_lookup=lambda project_id, equipment_id: (
            app.state.equipment_repository.get_equipment(project_id, equipment_id)
        ),
        material_lookup=lambda project_id, material_id: app.state.materials_repository.get_material(
            project_id, material_id
        ),
        quality_issue_lookup=lambda project_id, issue_id: app.state.quality_repository.get_issue(
            project_id, issue_id
        ),
        safety_issue_lookup=lambda project_id, issue_id: app.state.safety_repository.get_issue(
            project_id, issue_id
        ),
        testing_sample_lookup=build_testing_sample_lookup(app),
        safety_inspection_lookup=build_safety_inspection_lookup(app),
        site_log_safety_issue_lookup=build_site_log_safety_issue_lookup(app),
        subcontract_record_lookup=build_subcontract_record_lookup(app),
        document_lookup=build_site_log_document_lookup(app),
    )
    app.state.site_log_service = SiteLogService(app.state.site_log_repository)

    # 现场物料消耗全链路追溯：只保存「使用记录 ↔ 库存出库流水」的显式关联登记，
    # 追溯查询全部只读，不改变库存、施工日志或采购状态
    app.state.site_material_usage_link_repository = InMemoryMaterialUsageLinkRepository(
        projects=app.state.project_repository,
        site_logs=app.state.site_log_repository,
        materials=app.state.materials_repository,
    )
    # 库存出库来源分配（P1-INTEGRATION-017）：显式登记「出库流水 → 入库流水」关系，
    # 查询只读；不写库存流水、入库单、出库单或施工日志
    app.state.inventory_source_allocation_repository = (
        InMemoryInventorySourceAllocationRepository(materials=app.state.materials_repository)
    )
    app.state.inventory_source_allocation_service = InventorySourceAllocationService(
        allocations=app.state.inventory_source_allocation_repository,
        projects=app.state.project_repository,
        materials=app.state.materials_repository,
        procurement_links=app.state.procurement_material_link_service,
        usage_links=app.state.site_material_usage_link_repository,
        site_logs=app.state.site_log_repository,
        wbs=app.state.task_repository,
    )
    app.state.site_material_trace_service = SiteMaterialTraceService(
        links=app.state.site_material_usage_link_repository,
        projects=app.state.project_repository,
        site_logs=app.state.site_log_repository,
        materials=app.state.materials_repository,
        procurement=app.state.procurement_repository,
        wbs=app.state.task_repository,
        procurement_links=app.state.procurement_material_link_service,
        allocations=app.state.inventory_source_allocation_repository,
    )
    # 材料实际消耗成本归集（P1-INTEGRATION-018）：只保存用户显式发起的归集记录，
    # 复用既有成本科目与采购订单单价；查询只读，不写库存、采购或施工日志
    app.state.material_cost_pricer = MaterialCostPricer(
        procurement=app.state.procurement_repository,
        link_records=app.state.procurement_material_link_repository,
    )
    app.state.material_cost_allocation_repository = InMemoryMaterialCostAllocationRepository(
        projects=app.state.project_repository,
        site_logs=app.state.site_log_repository,
        materials=app.state.materials_repository,
        wbs=app.state.task_repository,
        costs=app.state.cost_repository,
        pricer=app.state.material_cost_pricer,
        trace=app.state.site_material_trace_service,
    )
    app.state.material_cost_service = MaterialCostService(
        records=app.state.material_cost_allocation_repository,
        projects=app.state.project_repository,
        site_logs=app.state.site_log_repository,
        materials=app.state.materials_repository,
        wbs=app.state.task_repository,
        costs=app.state.cost_repository,
        pricer=app.state.material_cost_pricer,
        trace=app.state.site_material_trace_service,
    )

    # 劳务工资转人工费成本（P1-INTEGRATION-020）：只把用户显式发起的已确认工资记录转换为
    # 人工费成本草稿，复用既有 labor 科目；不修改工资台账、不自动确认支出或生成付款
    app.state.labor_cost_conversion_repository = InMemoryLaborCostConversionRepository(
        projects=app.state.project_repository,
        labor=app.state.labor_repository,
        costs=app.state.cost_repository,
    )
    app.state.labor_cost_service = LaborCostService(
        projects=app.state.project_repository,
        labor=app.state.labor_repository,
        costs=app.state.cost_repository,
        conversions=app.state.labor_cost_conversion_repository,
    )

    # 人工费成本支出向 WBS 任务分摊（P1-INTEGRATION-021）：只保存用户显式填写金额的分摊记录，
    # 复用既有成本支出与 WBS 任务；不确认支出、不自动分配余额、不改写工资或 WBS 计划数据
    app.state.labor_cost_allocation_repository = InMemoryLaborCostAllocationRepository(
        projects=app.state.project_repository,
        costs=app.state.cost_repository,
        wbs=app.state.task_repository,
        conversions=app.state.labor_cost_conversion_repository,
    )
    app.state.labor_cost_allocation_service = LaborCostAllocationService(
        projects=app.state.project_repository,
        costs=app.state.cost_repository,
        wbs=app.state.task_repository,
        records=app.state.labor_cost_allocation_repository,
        conversions=app.state.labor_cost_conversion_repository,
    )

    # 分包已登记支付转专业分包费成本（P1-INTEGRATION-041）：只把用户显式发起的已登记支付
    # 付款转换为专业分包费成本草稿，复用既有 subcontract 科目；不修改付款、计量与合同台账，
    # 不自动确认支出、不生成银行支付或到账凭证、不写 WBS 分摊
    app.state.subcontract_cost_conversion_repository = InMemorySubcontractCostConversionRepository(
        projects=app.state.project_repository,
        subcontracts=app.state.subcontract_repository,
        costs=app.state.cost_repository,
    )
    app.state.subcontract_cost_service = SubcontractCostService(
        projects=app.state.project_repository,
        subcontracts=app.state.subcontract_repository,
        costs=app.state.cost_repository,
        conversions=app.state.subcontract_cost_conversion_repository,
    )

    # 专业分包费成本支出显式 WBS 归集（P1-INTEGRATION-044）：只记录用户显式提交的归属，
    # 不推断、不自动分摊、不确认成本、不修改 WBS 进度与施工日志
    app.state.subcontract_wbs_allocation_repository = (
        InMemorySubcontractWbsAllocationRepository(
            projects=app.state.project_repository,
            costs=app.state.cost_repository,
            wbs=app.state.task_repository,
        )
    )
    app.state.subcontract_wbs_allocation_service = SubcontractWbsAllocationService(
        projects=app.state.project_repository,
        costs=app.state.cost_repository,
        wbs=app.state.task_repository,
        allocations=app.state.subcontract_wbs_allocation_repository,
    )

    # WBS 项目实际成本综合树（P1-INTEGRATION-023）：只读组合材料成本净额与有效人工费成本，
    # 复用既有归集/冲正/分摊记录，不重算成本、不写任何仓储
    app.state.actual_cost_service = ActualCostService(
        projects=app.state.project_repository,
        wbs=app.state.task_repository,
        materials=app.state.material_cost_allocation_repository,
        labor=app.state.labor_cost_allocation_repository,
        costs=app.state.cost_repository,
        subcontract_wbs=app.state.subcontract_wbs_allocation_repository,
    )

    # 试验与检测：关联上游数据仅只读校验项目归属，不修改任何上游台账；
    # 不替代第三方检测机构，不伪造检测报告，不自动扣减库存或修改验收结果
    app.state.testing_repository = InMemoryTestingRepository(
        project_exists=lambda project_id: app.state.project_repository.get(project_id) is not None,
        wbs_lookup=lambda project_id, task_id: app.state.task_repository.get(project_id, task_id),
        material_lookup=lambda project_id, material_id: app.state.materials_repository.get_material(
            project_id, material_id
        ),
        procurement_lookup=lambda project_id, order_id: app.state.procurement_repository.get_order(
            project_id, order_id
        ),
        # 取样关联校验使用原始日志快照，避免施工日志详情回调 Testing Lookup 形成锁环
        site_log_lookup=lambda project_id, log_id: app.state.site_log_repository.get_raw_log(
            project_id, log_id
        ),
        quality_lookup=lambda project_id, issue_id: app.state.quality_repository.get_issue(
            project_id, issue_id
        ),
    )
    app.state.testing_service = TestingService(app.state.testing_repository)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=effective_settings.cors_allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID"],
    )

    @app.middleware("http")
    async def request_context_middleware(request: Request, call_next):
        request_id = _resolve_request_id(request.headers.get("X-Request-ID"))
        set_request_id(request_id)
        started = time.perf_counter()
        response = await call_next(request)
        duration_ms = round((time.perf_counter() - started) * 1000, 2)
        response.headers["X-Request-ID"] = request_id
        logging.getLogger("construction_pm.request").info(
            "request completed method=%s path=%s status=%s duration_ms=%s",
            request.method,
            request.url.path,
            response.status_code,
            duration_ms,
        )
        return response

    register_exception_handlers(app)
    app.include_router(health_router, prefix="/api/v1")
    app.include_router(projects_router, prefix="/api/v1")
    app.include_router(wbs_router, prefix="/api/v1")
    app.include_router(cost_router, prefix="/api/v1")
    app.include_router(procurement_router, prefix="/api/v1")
    app.include_router(materials_router, prefix="/api/v1")
    app.include_router(logistics_router, prefix="/api/v1")
    app.include_router(quality_router, prefix="/api/v1")
    app.include_router(safety_router, prefix="/api/v1")
    app.include_router(equipment_router, prefix="/api/v1")
    app.include_router(labor_router, prefix="/api/v1")
    app.include_router(schedule_router, prefix="/api/v1")
    app.include_router(subcontract_router, prefix="/api/v1")
    app.include_router(subcontract_cost_router, prefix="/api/v1")
    app.include_router(subcontract_wbs_allocation_router, prefix="/api/v1")
    app.include_router(document_router, prefix="/api/v1")
    app.include_router(change_router, prefix="/api/v1")
    app.include_router(settlement_router, prefix="/api/v1")
    app.include_router(reporting_router, prefix="/api/v1")
    app.include_router(site_log_router, prefix="/api/v1")
    app.include_router(site_material_trace_router, prefix="/api/v1")
    app.include_router(inventory_source_allocation_router, prefix="/api/v1")
    app.include_router(material_cost_allocation_router, prefix="/api/v1")
    app.include_router(labor_cost_router, prefix="/api/v1")
    app.include_router(labor_cost_allocation_router, prefix="/api/v1")
    app.include_router(actual_cost_router, prefix="/api/v1")
    app.include_router(testing_router, prefix="/api/v1")
    return app


app = create_app()
