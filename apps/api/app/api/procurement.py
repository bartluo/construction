"""采购管理端点：运行时内存数据，不构成持久化或正式授权能力。"""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, status

from app.api.projects import NOTICE, paginate, result
from app.api.projects import repository as project_repository
from app.core.exceptions import BusinessRuleError
from app.modules.procurement import (
    AcceptanceInput,
    InquiryInput,
    OrderInput,
    OrderPatch,
    ProcurementRepository,
    QuoteInput,
    ReceiptInput,
    RequestInput,
    RequestPatch,
    ReturnInput,
    StatusInput,
    SupplierInput,
    SupplierPatch,
)
from app.modules.procurement_material_link import (
    LinkInput,
    LinkRepository,
    ProcurementMaterialLinkService,
)
from app.modules.projects import ProjectRepository

router = APIRouter(prefix="/projects/{project_id}/procurement", tags=["demo procurement"])


def repository(request: Request) -> ProcurementRepository:
    return request.app.state.procurement_repository


def link_service(request: Request) -> ProcurementMaterialLinkService:
    return request.app.state.procurement_material_link_service


def link_repository(request: Request) -> LinkRepository:
    return request.app.state.procurement_material_link_repository


RepositoryDep = Annotated[ProcurementRepository, Depends(repository)]
ProjectRepositoryDep = Annotated[ProjectRepository, Depends(project_repository)]
LinkServiceDep = Annotated[ProcurementMaterialLinkService, Depends(link_service)]
LinkRepositoryDep = Annotated[LinkRepository, Depends(link_repository)]


def _ensure_project(project_id: str, projects: ProjectRepository) -> None:
    projects.get(project_id)


# ---------------- 供应商 ----------------
@router.get("/suppliers", description=NOTICE)
def list_suppliers(
    project_id: str,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
    supplier_status: Annotated[str | None, Query(alias="status")] = None,
    search: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    page: Annotated[int, Query(ge=1)] = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    items = repo.list_suppliers(project_id, status=supplier_status, search=search)
    return paginate(items, limit, page, cursor)


@router.post("/suppliers", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_supplier(
    project_id: str,
    data: SupplierInput,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.create_supplier(project_id, data))


@router.get("/suppliers/{supplier_id}", description=NOTICE)
def get_supplier(
    project_id: str,
    supplier_id: str,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.get_supplier(project_id, supplier_id))


@router.patch("/suppliers/{supplier_id}", description=NOTICE)
def update_supplier(
    project_id: str,
    supplier_id: str,
    data: SupplierPatch,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.update_supplier(project_id, supplier_id, data))


@router.post("/suppliers/{supplier_id}/enable", description=NOTICE)
def enable_supplier(
    project_id: str,
    supplier_id: str,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.set_supplier_status(project_id, supplier_id, "active"))


@router.post("/suppliers/{supplier_id}/disable", description=NOTICE)
def disable_supplier(
    project_id: str,
    supplier_id: str,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.set_supplier_status(project_id, supplier_id, "disabled"))


# ---------------- 采购申请 ----------------
@router.get("/requests", description=NOTICE)
def list_requests(
    project_id: str,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
    request_status: Annotated[str | None, Query(alias="status")] = None,
    search: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    page: Annotated[int, Query(ge=1)] = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    items = repo.list_requests(project_id, status=request_status, search=search)
    return paginate(items, limit, page, cursor)


@router.post("/requests", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_request(
    project_id: str,
    data: RequestInput,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.create_request(project_id, data))


@router.get("/requests/{request_id}", description=NOTICE)
def get_request(
    project_id: str,
    request_id: str,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.get_request(project_id, request_id))


@router.patch("/requests/{request_id}", description=NOTICE)
def update_request(
    project_id: str,
    request_id: str,
    data: RequestPatch,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.update_request(project_id, request_id, data))


@router.post("/requests/{request_id}/status", description=NOTICE)
def change_request_status(
    project_id: str,
    request_id: str,
    data: StatusInput,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.change_request_status(project_id, request_id, data))


# ---------------- 询价与报价 ----------------
@router.get("/inquiries", description=NOTICE)
def list_inquiries(
    project_id: str,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
    inquiry_status: Annotated[str | None, Query(alias="status")] = None,
    request_id: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    page: Annotated[int, Query(ge=1)] = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    items = repo.list_inquiries(project_id, status=inquiry_status, request_id=request_id)
    return paginate(items, limit, page, cursor)


@router.post("/inquiries", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_inquiry(
    project_id: str,
    data: InquiryInput,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.create_inquiry(project_id, data))


@router.get("/inquiries/{inquiry_id}", description=NOTICE)
def get_inquiry(
    project_id: str,
    inquiry_id: str,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.get_inquiry(project_id, inquiry_id))


@router.post("/inquiries/{inquiry_id}/status", description=NOTICE)
def change_inquiry_status(
    project_id: str,
    inquiry_id: str,
    data: StatusInput,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.change_inquiry_status(project_id, inquiry_id, data))


@router.get("/inquiries/{inquiry_id}/quotes", description=NOTICE)
def list_quotes(
    project_id: str,
    inquiry_id: str,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    page: Annotated[int, Query(ge=1)] = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return paginate(repo.list_quotes(project_id, inquiry_id), limit, page, cursor)


@router.put("/inquiries/{inquiry_id}/quotes/{supplier_id}", description=NOTICE)
def submit_quote(
    project_id: str,
    inquiry_id: str,
    supplier_id: str,
    data: QuoteInput,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.submit_quote(project_id, inquiry_id, supplier_id, data))


@router.get("/inquiries/{inquiry_id}/comparison", description=NOTICE)
def compare_quotes(
    project_id: str,
    inquiry_id: str,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.compare_quotes(project_id, inquiry_id))


# ---------------- 采购订单 ----------------
@router.get("/orders", description=NOTICE)
def list_orders(
    project_id: str,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
    order_status: Annotated[str | None, Query(alias="status")] = None,
    supplier_id: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    page: Annotated[int, Query(ge=1)] = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    if date_from and date_to and date_to < date_from:
        raise BusinessRuleError("结束日期不能早于开始日期")
    items = repo.list_orders(
        project_id,
        status=order_status,
        supplier_id=supplier_id,
        date_from=date_from,
        date_to=date_to,
    )
    return paginate(items, limit, page, cursor)


@router.post("/orders", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_order(
    project_id: str,
    data: OrderInput,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.create_order(project_id, data))


@router.get("/orders/{order_id}", description=NOTICE)
def get_order(
    project_id: str,
    order_id: str,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.get_order(project_id, order_id))


@router.patch("/orders/{order_id}", description=NOTICE)
def update_order(
    project_id: str,
    order_id: str,
    data: OrderPatch,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.update_order(project_id, order_id, data))


@router.post("/orders/{order_id}/status", description=NOTICE)
def change_order_status(
    project_id: str,
    order_id: str,
    data: StatusInput,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.change_order_status(project_id, order_id, data))


# ---------------- 到货与验收 ----------------
@router.get("/receipts", description=NOTICE)
def list_receipts(
    project_id: str,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
    order_id: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    page: Annotated[int, Query(ge=1)] = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return paginate(repo.list_receipts(project_id, order_id=order_id), limit, page, cursor)


@router.post("/orders/{order_id}/receipts", status_code=status.HTTP_201_CREATED, description=NOTICE)
def register_receipt(
    project_id: str,
    order_id: str,
    data: ReceiptInput,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.register_receipt(project_id, order_id, data))


@router.post("/receipts/{receipt_id}/acceptance", description=NOTICE)
def accept_receipt(
    project_id: str,
    receipt_id: str,
    data: AcceptanceInput,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.accept_receipt(project_id, receipt_id, data))


@router.post("/receipts/{receipt_id}/returns", description=NOTICE)
def register_return(
    project_id: str,
    receipt_id: str,
    data: ReturnInput,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.register_return(project_id, receipt_id, data))


@router.get("/orders/{order_id}/material-links", description=NOTICE)
def list_order_material_links(
    project_id: str,
    order_id: str,
    service: LinkServiceDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    """采购侧只读查询：该订单每个到货批次的验收记录及对应材料入库单。"""
    _ensure_project(project_id, projects)
    return result(service.procurement_summaries(project_id, order_id))


@router.post("/material-links", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_material_link(
    project_id: str,
    data: LinkInput,
    links: LinkRepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    """登记验收明细与材料入库单的关联。写入前完成项目、映射、单位与数量校验。"""
    _ensure_project(project_id, projects)
    return result(links.create(project_id, data))


# ---------------- 采购台账 ----------------
@router.get("/ledger", description=NOTICE)
def get_ledger(
    project_id: str,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
    supplier_id: str | None = None,
    order_status: Annotated[str | None, Query(alias="status")] = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    if date_from and date_to and date_to < date_from:
        raise BusinessRuleError("结束日期不能早于开始日期")
    return result(
        repo.ledger(
            project_id,
            supplier_id=supplier_id,
            status=order_status,
            date_from=date_from,
            date_to=date_to,
        )
    )
