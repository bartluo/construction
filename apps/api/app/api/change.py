"""工程变更与现场签证 HTTP API：/api/v1/projects/{project_id}/changes。

仅演示用途：无鉴权/权限，数据在进程内存中，重启即丢失，不连接数据库。
变更审批不等同于合同正式补充协议签署；签证审核不等同于法定工程结算确认；
成本模块关联只读，待处理关联仅登记建议，不伪造成本已入账。
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, status

from app.api.projects import paginate, result
from app.api.projects import repository as projects_repository
from app.core.exceptions import NotFoundError
from app.modules.change import (
    AssessmentInput,
    ChangeDetail,
    ChangeInput,
    ChangePatch,
    ChangeRepository,
    ChangeSearchInput,
    CostConfirmInput,
    CostInput,
    CostReviewInput,
    ImpactInput,
    ImplementationCheckInput,
    ImplementationCompleteInput,
    ImplementationInput,
    ImplementationUpdate,
    OperationInput,
    QuantityConfirmInput,
    QuantityInput,
    QuantityReviewInput,
    QuantityVerifyInput,
    VisitInput,
    VisitPatch,
    VisitReviewInput,
    VisitSearchInput,
    VisitVerifyInput,
)

NOTICE = (
    "DEMO ONLY: no authentication or permissions; change and site-visit data is "
    "runtime-only, stored in process memory and lost on restart; no database is used. "
    "Change approval is not a signed contract supplement; site-visit review is not a "
    "statutory settlement confirmation. Cost, schedule and other upstream modules are "
    "read-only here; pending cost links are suggestions and never posted to cost."
)

router = APIRouter(prefix="/projects/{project_id}/changes", tags=["changes"])


def repository(request: Request) -> ChangeRepository:
    return request.app.state.change_repository


RepositoryDep = Annotated[ChangeRepository, Depends(repository)]
Limit = Annotated[int, Query(ge=1, le=100)]
Page = Annotated[int, Query(ge=1)]


def _ensure_project(request: Request, project_id: str) -> None:
    if projects_repository(request).get(project_id) is None:
        raise NotFoundError("项目不存在")


def _page(items: list[Any], *, limit: int, page: int, cursor: str | None) -> dict[str, Any]:
    return paginate(items, limit=limit, page=page, cursor=cursor)


def _money_text(value: Any) -> str:
    return format(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), "f")


def _quantity_text(value: Any) -> str:
    return format(Decimal(str(value)).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP), "f")


def _quantity_payload(record: Any) -> dict[str, Any]:
    body = record.model_dump(mode="json")
    for line in body["lines"]:
        for field in ("quantity", "unit_price", "amount"):
            line[field] = (
                _money_text(line[field]) if field == "unit_price" else _quantity_text(line[field])
            )
        line["amount"] = _money_text(line["amount"])
    for field in ("verified_quantities", "reviewed_quantities", "confirmed_quantities"):
        body[field] = {code: _quantity_text(q) for code, q in body[field].items()}
    body["amount"] = _money_text(body["amount"])
    return body


def _cost_payload(record: Any) -> dict[str, Any]:
    body = record.model_dump(mode="json")
    for field in (
        "contract_before_amount",
        "increase_amount",
        "decrease_amount",
        "visit_amount",
        "net_amount",
        "tax_amount",
        "amount_with_tax",
        "estimated_cost",
    ):
        body[field] = _money_text(body[field])
    for field in ("reviewed_cost", "confirmed_cost"):
        if body[field] is not None:
            body[field] = _money_text(body[field])
    body["tax_rate"] = format(Decimal(str(body["tax_rate"])).quantize(Decimal("0.0001")), "f")
    return body


def _statistics_payload(record: Any) -> dict[str, Any]:
    body = record.model_dump(mode="json")
    for field in (
        "increase_amount",
        "decrease_amount",
        "approved_net_amount",
        "estimated_cost",
        "reviewed_cost",
        "confirmed_cost",
        "confirmed_visit_amount",
    ):
        body[field] = _money_text(body[field])
    body["visits"]["confirmed_amount"] = _money_text(body["visits"]["confirmed_amount"])
    return body


def _detail_payload(detail: Any) -> dict[str, Any]:
    body = detail.model_dump(mode="json")
    body["quantities"] = [_quantity_payload(q) for q in detail.quantities]
    body["costs"] = [_cost_payload(c) for c in detail.costs]
    body["cost_links"] = [
        {**link.model_dump(mode="json"), "amount": _money_text(link.amount)}
        for link in detail.cost_links
    ]
    return body


# ---------------- 统计 / 预警 / 事件（静态路径必须先注册） ----------------


@router.get("/statistics", description=NOTICE)
def change_statistics(project_id: str, request: Request, repo: RepositoryDep) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_statistics_payload(repo.statistics(project_id)))


@router.get("/warnings", description=NOTICE)
def change_warnings(project_id: str, request: Request, repo: RepositoryDep) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.warnings(project_id))


@router.get("/events", description=NOTICE)
def change_events(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    entity_type: str | None = None,
    entity_id: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.list_events(project_id, entity_type=entity_type, entity_id=entity_id))


@router.get("/cost-links", description=NOTICE)
def list_cost_links(project_id: str, request: Request, repo: RepositoryDep) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(
        [{**link.model_dump(mode="json"), "amount": _money_text(link.amount)}
         for link in repo.list_cost_links(project_id)]
    )


# ---------------- 现场签证 ----------------


@router.get("/visits", description=NOTICE)
def list_visits(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(repo.list_visits(project_id), limit=limit, page=page, cursor=cursor)


@router.post("/visits/search", description=NOTICE)
def search_visits(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    data: VisitSearchInput,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(repo.search_visits(project_id, data), limit=limit, page=page, cursor=cursor)


@router.post("/visits", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_visit(
    project_id: str, request: Request, repo: RepositoryDep, data: VisitInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_visit(project_id, data))


@router.get("/visits/{visit_id}", description=NOTICE)
def get_visit(
    project_id: str, visit_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.get_visit(project_id, visit_id))


@router.patch("/visits/{visit_id}", description=NOTICE)
def update_visit(
    project_id: str, visit_id: str, request: Request, repo: RepositoryDep, data: VisitPatch
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.update_visit(project_id, visit_id, data))


@router.post("/visits/{visit_id}/submit", description=NOTICE)
def submit_visit(
    project_id: str, visit_id: str, request: Request, repo: RepositoryDep, data: OperationInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.submit_visit(project_id, visit_id, data))


@router.post("/visits/{visit_id}/verify", description=NOTICE)
def verify_visit(
    project_id: str, visit_id: str, request: Request, repo: RepositoryDep, data: VisitVerifyInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.verify_visit(project_id, visit_id, data))


@router.post("/visits/{visit_id}/review", description=NOTICE)
def review_visit(
    project_id: str, visit_id: str, request: Request, repo: RepositoryDep, data: VisitReviewInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.review_visit(project_id, visit_id, data))


@router.post("/visits/{visit_id}/approve", description=NOTICE)
def approve_visit(
    project_id: str, visit_id: str, request: Request, repo: RepositoryDep, data: OperationInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.approve_visit(project_id, visit_id, data))


@router.post("/visits/{visit_id}/reject", description=NOTICE)
def reject_visit(
    project_id: str, visit_id: str, request: Request, repo: RepositoryDep, data: OperationInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.reject_visit(project_id, visit_id, data))


@router.post("/visits/{visit_id}/withdraw", description=NOTICE)
def withdraw_visit(
    project_id: str, visit_id: str, request: Request, repo: RepositoryDep, data: OperationInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.withdraw_visit(project_id, visit_id, data))


@router.post("/visits/{visit_id}/archive", description=NOTICE)
def archive_visit(
    project_id: str, visit_id: str, request: Request, repo: RepositoryDep, data: OperationInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.archive_visit(project_id, visit_id, data))


# ---------------- 工程量 ----------------


@router.get("/quantities", description=NOTICE)
def list_quantities(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    change_id: str | None = None,
    visit_id: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    items = repo.list_quantities(project_id, change_id=change_id, visit_id=visit_id)
    return _page(
        [_quantity_payload(item) for item in items], limit=limit, page=page, cursor=cursor
    )


@router.post("/quantities", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_quantity(
    project_id: str, request: Request, repo: RepositoryDep, data: QuantityInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_quantity_payload(repo.create_quantity(project_id, data)))


@router.post("/quantities/{quantity_id}/verify", description=NOTICE)
def verify_quantity(
    project_id: str,
    quantity_id: str,
    request: Request,
    repo: RepositoryDep,
    data: QuantityVerifyInput,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_quantity_payload(repo.verify_quantity(project_id, quantity_id, data)))


@router.post("/quantities/{quantity_id}/review", description=NOTICE)
def review_quantity(
    project_id: str,
    quantity_id: str,
    request: Request,
    repo: RepositoryDep,
    data: QuantityReviewInput,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_quantity_payload(repo.review_quantity(project_id, quantity_id, data)))


@router.post("/quantities/{quantity_id}/confirm", description=NOTICE)
def confirm_quantity(
    project_id: str,
    quantity_id: str,
    request: Request,
    repo: RepositoryDep,
    data: QuantityConfirmInput,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_quantity_payload(repo.confirm_quantity(project_id, quantity_id, data)))


# ---------------- 费用测算 ----------------


@router.get("/costs", description=NOTICE)
def list_costs(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    change_id: str | None = None,
    visit_id: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    items = repo.list_costs(project_id, change_id=change_id, visit_id=visit_id)
    return _page([_cost_payload(item) for item in items], limit=limit, page=page, cursor=cursor)


@router.post("/costs", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_cost(
    project_id: str, request: Request, repo: RepositoryDep, data: CostInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_cost_payload(repo.create_cost(project_id, data)))


@router.post("/costs/{cost_id}/review", description=NOTICE)
def review_cost(
    project_id: str, cost_id: str, request: Request, repo: RepositoryDep, data: CostReviewInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_cost_payload(repo.review_cost(project_id, cost_id, data)))


@router.post("/costs/{cost_id}/confirm", description=NOTICE)
def confirm_cost(
    project_id: str, cost_id: str, request: Request, repo: RepositoryDep, data: CostConfirmInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_cost_payload(repo.confirm_cost(project_id, cost_id, data)))


# ---------------- 进度影响 ----------------


@router.get("/impacts", description=NOTICE)
def list_impacts(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    change_id: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    items = repo.list_impacts(project_id, change_id=change_id)
    return _page(items, limit=limit, page=page, cursor=cursor)


@router.post("/impacts", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_impact(
    project_id: str, request: Request, repo: RepositoryDep, data: ImpactInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_impact(project_id, data))


# ---------------- 变更申请 ----------------


@router.get("", description=NOTICE)
def list_changes(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(repo.list_changes(project_id), limit=limit, page=page, cursor=cursor)


@router.post("", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_change(
    project_id: str, request: Request, repo: RepositoryDep, data: ChangeInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_change(project_id, data))


@router.post("/search", description=NOTICE)
def search_changes(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    data: ChangeSearchInput,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(repo.search_changes(project_id, data), limit=limit, page=page, cursor=cursor)


@router.get("/{change_id}", description=NOTICE)
def get_change(
    project_id: str, change_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.get_change(project_id, change_id))


@router.get("/{change_id}/detail", description=NOTICE)
def change_detail(
    project_id: str, change_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    detail: ChangeDetail = repo.change_detail(project_id, change_id)
    return result(_detail_payload(detail))


@router.patch("/{change_id}", description=NOTICE)
def update_change(
    project_id: str, change_id: str, request: Request, repo: RepositoryDep, data: ChangePatch
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.update_change(project_id, change_id, data))


@router.delete("/{change_id}", description=NOTICE)
def delete_change(
    project_id: str, change_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    repo.delete_change(project_id, change_id)
    return result({"deleted": True})


@router.post("/{change_id}/submit", description=NOTICE)
def submit_change(
    project_id: str, change_id: str, request: Request, repo: RepositoryDep, data: OperationInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.submit_change(project_id, change_id, data))


@router.post("/{change_id}/review", description=NOTICE)
def start_review(
    project_id: str, change_id: str, request: Request, repo: RepositoryDep, data: OperationInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.start_review(project_id, change_id, data))


@router.post("/{change_id}/approve", description=NOTICE)
def approve_change(
    project_id: str, change_id: str, request: Request, repo: RepositoryDep, data: OperationInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.approve_change(project_id, change_id, data))


@router.post("/{change_id}/reject", description=NOTICE)
def reject_change(
    project_id: str, change_id: str, request: Request, repo: RepositoryDep, data: OperationInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.reject_change(project_id, change_id, data))


@router.post("/{change_id}/withdraw", description=NOTICE)
def withdraw_change(
    project_id: str, change_id: str, request: Request, repo: RepositoryDep, data: OperationInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.withdraw_change(project_id, change_id, data))


@router.post("/{change_id}/archive", description=NOTICE)
def archive_change(
    project_id: str, change_id: str, request: Request, repo: RepositoryDep, data: OperationInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.archive_change(project_id, change_id, data))


@router.get("/{change_id}/archive-check", description=NOTICE)
def archive_check(
    project_id: str, change_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.archive_check(project_id, change_id))


# ---------------- 技术评估 ----------------


@router.get("/{change_id}/assessments", description=NOTICE)
def list_assessments(
    project_id: str, change_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.list_assessments(project_id, change_id))


@router.post(
    "/{change_id}/assessments", status_code=status.HTTP_201_CREATED, description=NOTICE
)
def create_assessment(
    project_id: str, change_id: str, request: Request, repo: RepositoryDep, data: AssessmentInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_assessment(project_id, change_id, data))


# ---------------- 实施跟踪 ----------------


@router.get("/{change_id}/implementation", description=NOTICE)
def get_implementation(
    project_id: str, change_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.get_implementation(project_id, change_id))


@router.post("/{change_id}/implementation", status_code=status.HTTP_201_CREATED, description=NOTICE)
def start_implementation(
    project_id: str,
    change_id: str,
    request: Request,
    repo: RepositoryDep,
    data: ImplementationInput,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.start_implementation(project_id, change_id, data))


@router.patch("/{change_id}/implementation", description=NOTICE)
def update_implementation(
    project_id: str,
    change_id: str,
    request: Request,
    repo: RepositoryDep,
    data: ImplementationUpdate,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.update_implementation(project_id, change_id, data))


@router.post("/{change_id}/implementation/checks", description=NOTICE)
def add_implementation_check(
    project_id: str,
    change_id: str,
    request: Request,
    repo: RepositoryDep,
    data: ImplementationCheckInput,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.add_implementation_check(project_id, change_id, data))


@router.post("/{change_id}/implementation/complete", description=NOTICE)
def complete_implementation(
    project_id: str,
    change_id: str,
    request: Request,
    repo: RepositoryDep,
    data: ImplementationCompleteInput,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.complete_implementation(project_id, change_id, data))


@router.get("/{change_id}/visits", description=NOTICE)
def list_change_visits(
    project_id: str, change_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.list_visits_of_change(project_id, change_id))


__all__ = ["NOTICE", "repository", "router"]
