"""工程试验与检测管理 API。

DEMO 环境：无正式身份授权，操作人由模块统一标注「未建立身份」；
本模块不替代第三方检测机构，不伪造检测报告、检测人员签名或法定检测结论。
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field

from app.core.responses import PageInfo, build_envelope
from app.modules.testing import (
    NonconformityInput,
    NonconformityPatch,
    NonconformityStatus,
    OrderStatus,
    PlanStatus,
    ReportConclusion,
    SampleInput,
    SamplePatch,
    SampleStatus,
    StandardCategoryInput,
    StandardCategoryPatch,
    SubmitOrderInput,
    SubmitOrderPatch,
    TestingPlanInput,
    TestingPlanPatch,
    TestingService,
    TestReportInput,
    TestReportPatch,
    TestStandardInput,
    TestStandardPatch,
)

NOTICE = "DEMO ONLY: no authentication or permissions; runtime-only data, lost on restart."
router = APIRouter(prefix="/testing", tags=["testing"])


class OperationComment(BaseModel):
    """状态流转操作说明；操作人由模块统一标注「未建立身份」，不接收伪造身份字段。"""

    comment: str = Field(default="", max_length=1000)


def service(request: Request) -> TestingService:
    return request.app.state.testing_service


ServiceDep = Annotated[TestingService, Depends(service)]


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


# ---------------------------------------------------------------------------
# 试验检测总览与统计
# ---------------------------------------------------------------------------


@router.get("/{project_id}/statistics")
def statistics(project_id: str, svc: ServiceDep) -> dict[str, Any]:
    return result(svc.statistics(project_id))


# ---------------------------------------------------------------------------
# 检测计划
# ---------------------------------------------------------------------------


@router.get("/{project_id}/plans")
def list_plans(
    project_id: str,
    svc: ServiceDep,
    test_category: str | None = Query(default=None, max_length=100),
    status: PlanStatus | None = None,
    search: str | None = Query(default=None, max_length=200),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
) -> dict[str, Any]:
    items = svc.list_plans(project_id, test_category=test_category, status=status, search=search)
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


@router.post("/{project_id}/plans", status_code=201)
def create_plan(project_id: str, svc: ServiceDep, data: TestingPlanInput) -> dict[str, Any]:
    return result(svc.create_plan(project_id, data))


@router.get("/{project_id}/plans/{plan_id}")
def get_plan(project_id: str, plan_id: str, svc: ServiceDep) -> dict[str, Any]:
    return result(svc.get_plan(project_id, plan_id))


@router.patch("/{project_id}/plans/{plan_id}")
def update_plan(
    project_id: str, plan_id: str, svc: ServiceDep, data: TestingPlanPatch
) -> dict[str, Any]:
    return result(svc.update_plan(project_id, plan_id, data))


@router.post("/{project_id}/plans/{plan_id}/cancel")
def cancel_plan(
    project_id: str, plan_id: str, svc: ServiceDep, data: OperationComment
) -> dict[str, Any]:
    return result(svc.cancel_plan(project_id, plan_id, data.comment))


# ---------------------------------------------------------------------------
# 检测项目分类
# ---------------------------------------------------------------------------


@router.get("/{project_id}/categories")
def list_categories(
    project_id: str,
    svc: ServiceDep,
    search: str | None = Query(default=None, max_length=200),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    items = svc.list_categories(project_id, search=search)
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


@router.post("/{project_id}/categories", status_code=201)
def create_category(
    project_id: str, svc: ServiceDep, data: StandardCategoryInput
) -> dict[str, Any]:
    return result(svc.create_category(project_id, data))


@router.patch("/{project_id}/categories/{category_id}")
def update_category(
    project_id: str, category_id: str, svc: ServiceDep, data: StandardCategoryPatch
) -> dict[str, Any]:
    return result(svc.update_category(project_id, category_id, data))


# ---------------------------------------------------------------------------
# 检测项目与检测标准
# ---------------------------------------------------------------------------


@router.get("/{project_id}/standards")
def list_standards(
    project_id: str,
    svc: ServiceDep,
    category_id: str | None = Query(default=None, max_length=64),
    enabled: bool | None = None,
    search: str | None = Query(default=None, max_length=200),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    items = svc.list_standards(project_id, category_id=category_id, enabled=enabled, search=search)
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


@router.post("/{project_id}/standards", status_code=201)
def create_standard(project_id: str, svc: ServiceDep, data: TestStandardInput) -> dict[str, Any]:
    return result(svc.create_standard(project_id, data))


@router.patch("/{project_id}/standards/{standard_id}")
def update_standard(
    project_id: str, standard_id: str, svc: ServiceDep, data: TestStandardPatch
) -> dict[str, Any]:
    return result(svc.update_standard(project_id, standard_id, data))


# ---------------------------------------------------------------------------
# 取样管理
# ---------------------------------------------------------------------------


@router.get("/{project_id}/samples")
def list_samples(
    project_id: str,
    svc: ServiceDep,
    status: SampleStatus | None = None,
    search: str | None = Query(default=None, max_length=200),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
) -> dict[str, Any]:
    items = svc.list_samples(project_id, status=status, search=search)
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


@router.post("/{project_id}/samples", status_code=201)
def create_sample(project_id: str, svc: ServiceDep, data: SampleInput) -> dict[str, Any]:
    return result(svc.create_sample(project_id, data))


@router.get("/{project_id}/samples/{sample_id}")
def get_sample(project_id: str, sample_id: str, svc: ServiceDep) -> dict[str, Any]:
    return result(svc.get_sample(project_id, sample_id))


@router.patch("/{project_id}/samples/{sample_id}")
def update_sample(
    project_id: str, sample_id: str, svc: ServiceDep, data: SamplePatch
) -> dict[str, Any]:
    return result(svc.update_sample(project_id, sample_id, data))


@router.post("/{project_id}/samples/{sample_id}/advance")
def advance_sample(
    project_id: str,
    sample_id: str,
    svc: ServiceDep,
    data: OperationComment,
    target: SampleStatus,
) -> dict[str, Any]:
    return result(svc.advance_sample(project_id, sample_id, target, data.comment))


# ---------------------------------------------------------------------------
# 送检委托
# ---------------------------------------------------------------------------


@router.get("/{project_id}/orders")
def list_orders(
    project_id: str,
    svc: ServiceDep,
    status: OrderStatus | None = None,
    search: str | None = Query(default=None, max_length=200),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
) -> dict[str, Any]:
    items = svc.list_orders(project_id, status=status, search=search)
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


@router.post("/{project_id}/orders", status_code=201)
def create_order(project_id: str, svc: ServiceDep, data: SubmitOrderInput) -> dict[str, Any]:
    return result(svc.create_order(project_id, data))


@router.get("/{project_id}/orders/{order_id}")
def get_order(project_id: str, order_id: str, svc: ServiceDep) -> dict[str, Any]:
    return result(svc.get_order(project_id, order_id))


@router.patch("/{project_id}/orders/{order_id}")
def update_order(
    project_id: str, order_id: str, svc: ServiceDep, data: SubmitOrderPatch
) -> dict[str, Any]:
    return result(svc.update_order(project_id, order_id, data))


@router.post("/{project_id}/orders/{order_id}/advance")
def advance_order(
    project_id: str,
    order_id: str,
    svc: ServiceDep,
    data: OperationComment,
    target: OrderStatus,
) -> dict[str, Any]:
    return result(svc.advance_order(project_id, order_id, target, data.comment))


# ---------------------------------------------------------------------------
# 检测报告
# ---------------------------------------------------------------------------


@router.get("/{project_id}/reports")
def list_reports(
    project_id: str,
    svc: ServiceDep,
    conclusion: ReportConclusion | None = None,
    search: str | None = Query(default=None, max_length=200),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
) -> dict[str, Any]:
    items = svc.list_reports(project_id, conclusion=conclusion, search=search)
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


@router.post("/{project_id}/reports", status_code=201)
def create_report(project_id: str, svc: ServiceDep, data: TestReportInput) -> dict[str, Any]:
    return result(svc.create_report(project_id, data))


@router.get("/{project_id}/reports/{report_id}")
def get_report(project_id: str, report_id: str, svc: ServiceDep) -> dict[str, Any]:
    return result(svc.get_report(project_id, report_id))


@router.patch("/{project_id}/reports/{report_id}")
def update_report(
    project_id: str, report_id: str, svc: ServiceDep, data: TestReportPatch
) -> dict[str, Any]:
    return result(svc.update_report(project_id, report_id, data))


# ---------------------------------------------------------------------------
# 不合格检测处理
# ---------------------------------------------------------------------------


@router.get("/{project_id}/nonconformities")
def list_nonconformities(
    project_id: str,
    svc: ServiceDep,
    status: NonconformityStatus | None = None,
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
) -> dict[str, Any]:
    items = svc.list_nonconformities(project_id, status=status)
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


@router.post("/{project_id}/nonconformities", status_code=201)
def create_nonconformity(
    project_id: str, svc: ServiceDep, data: NonconformityInput
) -> dict[str, Any]:
    return result(svc.create_nonconformity(project_id, data))


@router.get("/{project_id}/nonconformities/{nc_id}")
def get_nonconformity(project_id: str, nc_id: str, svc: ServiceDep) -> dict[str, Any]:
    return result(svc.get_nonconformity(project_id, nc_id))


@router.patch("/{project_id}/nonconformities/{nc_id}")
def update_nonconformity(
    project_id: str, nc_id: str, svc: ServiceDep, data: NonconformityPatch
) -> dict[str, Any]:
    return result(svc.update_nonconformity(project_id, nc_id, data))


@router.post("/{project_id}/nonconformities/{nc_id}/start-recheck")
def start_recheck(
    project_id: str, nc_id: str, svc: ServiceDep, data: OperationComment
) -> dict[str, Any]:
    return result(svc.start_recheck(project_id, nc_id, data.comment))


@router.post("/{project_id}/nonconformities/{nc_id}/close")
def close_nonconformity(
    project_id: str, nc_id: str, svc: ServiceDep, data: OperationComment
) -> dict[str, Any]:
    return result(svc.close_nonconformity(project_id, nc_id, data.comment))
