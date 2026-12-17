"""项目综合报表与经营驾驶舱：只读聚合各业务模块统计。

不连接数据库、不修改任何上游模块；所有统计由 ReportingService 在服务端完成，
前端只做展示，不自行计算金额、成本执行率或工程量。
"""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request

from app.api.projects import NOTICE, result
from app.api.projects import repository as project_repository
from app.modules.projects import ProjectRepository
from app.modules.reporting import AppStateReportingRepository, PeriodFilter, ReportingService

router = APIRouter(prefix="/projects/{project_id}/reports", tags=["demo reports"])


def reporting_repository(request: Request) -> AppStateReportingRepository:
    return AppStateReportingRepository(request.app.state)


def reporting_service(request: Request) -> ReportingService:
    return ReportingService(AppStateReportingRepository(request.app.state))


ReportingRepositoryDep = Annotated[ReportingService, Depends(reporting_service)]
ProjectRepositoryDep = Annotated[ProjectRepository, Depends(project_repository)]

_SECTIONS = {
    "dashboard": "项目经营驾驶舱",
    "progress": "项目进度分析",
    "cost": "项目成本分析",
    "procurement": "采购分析",
    "materials": "物料库存分析",
    "quality": "质量分析",
    "safety": "安全分析",
    "equipment": "设备分析",
    "labor": "劳务分析",
    "contracts": "合同履约分析",
    "changes": "变更与签证分析",
    "settlements": "计量结算分析",
    "documents": "资料归档分析",
    "alerts": "风险预警中心",
}


def _period(
    date_from: Annotated[date | None, Query(description="统计起始日期，ISO 格式")] = None,
    date_to: Annotated[date | None, Query(description="统计截止日期，ISO 格式")] = None,
) -> PeriodFilter:
    return PeriodFilter(date_from=date_from, date_to=date_to)


def _ensure_project(project_id: str, projects: ProjectRepository) -> None:
    projects.get(project_id)


@router.get("", description=NOTICE)
def list_sections(project_id: str, projects: ProjectRepositoryDep) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result([{"key": key, "title": title} for key, title in _SECTIONS.items()])


@router.get("/{section}", description=NOTICE)
def get_report(
    project_id: str,
    section: str,
    period: Annotated[PeriodFilter, Depends(_period)],
    service: ReportingRepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    if section not in _SECTIONS:
        # 走 FastAPI 默认 404；此处返回空以保持信封结构
        return result({"key": section, "title": "未知分区", "status": "unavailable"})
    builder = getattr(service, section, None)
    if builder is None:
        return result({"key": section, "title": "未知分区", "status": "unavailable"})
    report = builder(project_id, period)
    return result(report.model_dump(mode="json"))
