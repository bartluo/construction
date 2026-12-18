"""施工日志与现场日报管理 API。

DEMO 环境：无正式身份授权，操作人由模块统一标注「未建立身份」。
"""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field

from app.core.responses import PageInfo, build_envelope
from app.modules.site_log import (
    AttachmentInput,
    CoordinationInput,
    EquipmentInput,
    LaborInput,
    LogStatus,
    MaterialUseInput,
    QualitySafetyInput,
    SiteLogInput,
    SiteLogPatch,
    SiteLogService,
    WorkItemInput,
)

NOTICE = "DEMO ONLY: no authentication or permissions; runtime-only data, lost on restart."
router = APIRouter(prefix="/site-logs", tags=["site logs"])


class OperationComment(BaseModel):
    """状态流转操作说明；操作人由模块统一标注「未建立身份」，不接收伪造身份字段。"""

    comment: str = Field(default="", max_length=1000)


def service(request: Request) -> SiteLogService:
    return request.app.state.site_log_service


ServiceDep = Annotated[SiteLogService, Depends(service)]


def result(data: Any, page: PageInfo | None = None) -> dict[str, Any]:
    body = build_envelope(data, page=page)
    body["notice"] = NOTICE
    return body


def _paginate(items: list[Any], limit: int, page: int) -> dict[str, Any]:
    start = (page - 1) * limit
    chunk = items[start : start + limit]
    total = len(items)
    total_pages = (total + limit - 1) // limit
    return {
        "items": chunk,
        "page": page,
        "limit": limit,
        "total": total,
        "total_pages": total_pages,
        "has_more": start + len(chunk) < total,
    }


@router.get("/{project_id}/logs")
def list_logs(
    project_id: str,
    svc: ServiceDep,
    log_date: date | None = None,
    status: LogStatus | None = None,
    search: str | None = Query(default=None, max_length=200),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
) -> dict[str, Any]:
    items = svc.list_logs(project_id, log_date=log_date, status=status, search=search)
    body = _paginate(items, limit, page)
    page_info = PageInfo(
        page=page,
        limit=limit,
        total=body["total"],
        total_pages=body["total_pages"],
        has_more=body["has_more"],
        next_cursor=str(page + 1) if body["has_more"] else None,
    )
    return result({"items": body["items"]}, page=page_info)


@router.post("/{project_id}/logs", status_code=201)
def create_log(project_id: str, svc: ServiceDep, data: SiteLogInput) -> dict[str, Any]:
    return result(svc.create_log(project_id, data))


@router.get("/{project_id}/logs/{log_id}")
def get_log(project_id: str, log_id: str, svc: ServiceDep) -> dict[str, Any]:
    return result(svc.get_log(project_id, log_id))


@router.patch("/{project_id}/logs/{log_id}")
def update_log(project_id: str, log_id: str, svc: ServiceDep, data: SiteLogPatch) -> dict[str, Any]:
    return result(svc.update_log(project_id, log_id, data))


class WbsLinkInput(BaseModel):
    """关联 WBS 任务请求体；task_ids 非空且去重后有效。"""

    task_ids: list[str] = Field(min_length=1)


@router.post("/{project_id}/logs/{log_id}/wbs-tasks")
def link_wbs_tasks(
    project_id: str, log_id: str, svc: ServiceDep, data: WbsLinkInput
) -> dict[str, Any]:
    return result(svc.link_wbs_tasks(project_id, log_id, data.task_ids))


@router.delete("/{project_id}/logs/{log_id}/wbs-tasks/{task_id}")
def unlink_wbs_task(
    project_id: str, log_id: str, task_id: str, svc: ServiceDep
) -> dict[str, Any]:
    return result(svc.unlink_wbs_task(project_id, log_id, task_id))


@router.post("/{project_id}/logs/{log_id}/submit")
def submit_log(
    project_id: str, log_id: str, svc: ServiceDep, data: OperationComment
) -> dict[str, Any]:
    return result(svc.submit_log(project_id, log_id, data.comment))


@router.post("/{project_id}/logs/{log_id}/return")
def return_log(
    project_id: str, log_id: str, svc: ServiceDep, data: OperationComment
) -> dict[str, Any]:
    return result(svc.return_log(project_id, log_id, data.comment))


@router.post("/{project_id}/logs/{log_id}/archive")
def archive_log(
    project_id: str, log_id: str, svc: ServiceDep, data: OperationComment
) -> dict[str, Any]:
    return result(svc.archive_log(project_id, log_id, data.comment))


@router.post("/{project_id}/logs/{log_id}/work-items", status_code=201)
def add_work_item(
    project_id: str, log_id: str, svc: ServiceDep, data: WorkItemInput
) -> dict[str, Any]:
    return result(svc.add_work_item(project_id, log_id, data))


@router.delete("/{project_id}/logs/{log_id}/work-items/{item_id}")
def remove_work_item(project_id: str, log_id: str, item_id: str, svc: ServiceDep) -> dict[str, Any]:
    return result(svc.remove_work_item(project_id, log_id, item_id))


@router.put("/{project_id}/logs/{log_id}/labor-records")
def set_labor_records(
    project_id: str, log_id: str, svc: ServiceDep, data: list[LaborInput]
) -> dict[str, Any]:
    return result(svc.set_labor_records(project_id, log_id, data))


@router.put("/{project_id}/logs/{log_id}/equipment-records")
def set_equipment_records(
    project_id: str, log_id: str, svc: ServiceDep, data: list[EquipmentInput]
) -> dict[str, Any]:
    return result(svc.set_equipment_records(project_id, log_id, data))


@router.put("/{project_id}/logs/{log_id}/material-records")
def set_material_records(
    project_id: str, log_id: str, svc: ServiceDep, data: list[MaterialUseInput]
) -> dict[str, Any]:
    return result(svc.set_material_records(project_id, log_id, data))


@router.put("/{project_id}/logs/{log_id}/quality-safety")
def set_quality_safety(
    project_id: str, log_id: str, svc: ServiceDep, data: QualitySafetyInput
) -> dict[str, Any]:
    return result(svc.set_quality_safety(project_id, log_id, data))


@router.put("/{project_id}/logs/{log_id}/coordination")
def set_coordination(
    project_id: str, log_id: str, svc: ServiceDep, data: CoordinationInput
) -> dict[str, Any]:
    return result(svc.set_coordination(project_id, log_id, data))


@router.post("/{project_id}/logs/{log_id}/attachments", status_code=201)
def add_attachment(
    project_id: str, log_id: str, svc: ServiceDep, data: AttachmentInput
) -> dict[str, Any]:
    return result(svc.add_attachment(project_id, log_id, data))


@router.delete("/{project_id}/logs/{log_id}/attachments/{attachment_id}")
def remove_attachment(
    project_id: str, log_id: str, attachment_id: str, svc: ServiceDep
) -> dict[str, Any]:
    return result(svc.remove_attachment(project_id, log_id, attachment_id))


@router.get("/{project_id}/statistics")
def statistics(project_id: str, svc: ServiceDep) -> dict[str, Any]:
    return result(svc.statistics(project_id))
