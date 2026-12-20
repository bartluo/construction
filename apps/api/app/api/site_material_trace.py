"""现场物料消耗全链路追溯 API（P1-INTEGRATION-016）。

全部为只读查询：不写库存、不写施工日志、不自动对账、不修改任何业务记录。
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request

from app.api.projects import NOTICE, result
from app.modules.site_material_trace import (
    InMemoryMaterialUsageLinkRepository,
    SiteMaterialTraceService,
    UsageLinkInput,
)

router = APIRouter(prefix="/projects/{project_id}/material-trace", tags=["material trace"])


def service(request: Request) -> SiteMaterialTraceService:
    return request.app.state.site_material_trace_service


def links(request: Request) -> InMemoryMaterialUsageLinkRepository:
    return request.app.state.site_material_usage_link_repository


ServiceDep = Annotated[SiteMaterialTraceService, Depends(service)]
LinksDep = Annotated[InMemoryMaterialUsageLinkRepository, Depends(links)]


@router.get("", description=NOTICE)
def get_project_summary(project_id: str, svc: ServiceDep) -> dict[str, Any]:
    return result(svc.project_summary(project_id))


@router.get("/site-logs/{site_log_id}", description=NOTICE)
def get_site_log_trace(project_id: str, site_log_id: str, svc: ServiceDep) -> dict[str, Any]:
    return result(svc.site_log_trace(project_id, site_log_id))


@router.get("/site-logs/{site_log_id}/usages/{usage_record_id}", description=NOTICE)
def get_usage_trace(
    project_id: str, site_log_id: str, usage_record_id: str, svc: ServiceDep
) -> dict[str, Any]:
    return result(svc.usage_trace(project_id, site_log_id, usage_record_id))


@router.get("/wbs/{wbs_task_id}", description=NOTICE)
def get_wbs_summary(project_id: str, wbs_task_id: str, svc: ServiceDep) -> dict[str, Any]:
    return result(svc.wbs_summary(project_id, wbs_task_id))


@router.get("/receipts/{receipt_id}", description=NOTICE)
def get_receipt_destinations(project_id: str, receipt_id: str, svc: ServiceDep) -> dict[str, Any]:
    return result(svc.receipt_destinations(project_id, receipt_id))


@router.get("/links", description=NOTICE)
def list_links(project_id: str, repo: LinksDep) -> dict[str, Any]:
    return result(repo.list_all(project_id))


@router.post("/links", status_code=201, description=NOTICE)
def create_link(project_id: str, data: UsageLinkInput, repo: LinksDep) -> dict[str, Any]:
    return result(repo.create(project_id, data))
