"""工程物料管理 HTTP 接口；运行时内存数据，无鉴权与持久化。"""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, status

from app.api.projects import paginate, result
from app.api.projects import repository as projects_repository
from app.core.exceptions import NotFoundError
from app.modules.materials import (
    CategoryInput,
    CategoryPatch,
    IssueInput,
    IssuePatch,
    MaterialInput,
    MaterialPatch,
    MaterialsRepository,
    ReceiptInput,
    ReceiptPatch,
    RequisitionInput,
    RequisitionPatch,
    ReturnInput,
    StockMinStockPatch,
    StocktakeInput,
    StocktakePatch,
    TransferInput,
    UnitInput,
    UnitPatch,
    WarehouseInput,
    WarehousePatch,
)
from app.modules.procurement_material_link import ProcurementMaterialLinkService

NOTICE = "DEMO ONLY: no authentication or permissions; data is runtime-only and lost on restart."

router = APIRouter(prefix="/projects/{project_id}/materials", tags=["materials"])


def repository(request: Request) -> MaterialsRepository:
    return request.app.state.materials_repository


RepositoryDep = Annotated[MaterialsRepository, Depends(repository)]


def _ensure_project(request: Request, project_id: str) -> None:
    if projects_repository(request).get(project_id) is None:
        raise NotFoundError("项目不存在")


def _page(
    request: Request,
    items: list[Any],
    *,
    limit: int,
    page: int,
    cursor: str | None,
) -> dict[str, Any]:
    return paginate(items, limit=limit, page=page, cursor=cursor)


@router.get("/overview", description=NOTICE)
def overview(project_id: str, request: Request, repo: RepositoryDep) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.overview(project_id))


# ---------------- 分类 ----------------
@router.get("/categories", description=NOTICE)
def list_categories(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    search: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    page: Annotated[int, Query(ge=1)] = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        request,
        repo.list_categories(project_id, status=status_filter, search=search),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/categories", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_category(
    project_id: str, request: Request, data: CategoryInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_category(project_id, data))


@router.get("/categories/{category_id}", description=NOTICE)
def get_category(
    project_id: str, category_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.get_category(project_id, category_id))


@router.patch("/categories/{category_id}", description=NOTICE)
def update_category(
    project_id: str,
    category_id: str,
    request: Request,
    data: CategoryPatch,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.update_category(project_id, category_id, data))


@router.post("/categories/{category_id}/disable", description=NOTICE)
def disable_category(
    project_id: str, category_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.disable_category(project_id, category_id))


@router.delete("/categories/{category_id}", description=NOTICE)
def delete_category(
    project_id: str, category_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    repo.delete_category(project_id, category_id)
    return result(None)


# ---------------- 计量单位 ----------------
@router.get("/units", description=NOTICE)
def list_units(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    search: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    page: Annotated[int, Query(ge=1)] = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        request,
        repo.list_units(project_id, status=status_filter, search=search),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/units", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_unit(
    project_id: str, request: Request, data: UnitInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_unit(project_id, data))


@router.get("/units/{unit_id}", description=NOTICE)
def get_unit(
    project_id: str, unit_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.get_unit(project_id, unit_id))


@router.patch("/units/{unit_id}", description=NOTICE)
def update_unit(
    project_id: str,
    unit_id: str,
    request: Request,
    data: UnitPatch,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.update_unit(project_id, unit_id, data))


@router.post("/units/{unit_id}/disable", description=NOTICE)
def disable_unit(
    project_id: str, unit_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.disable_unit(project_id, unit_id))


@router.delete("/units/{unit_id}", description=NOTICE)
def delete_unit(
    project_id: str, unit_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    repo.delete_unit(project_id, unit_id)
    return result(None)


# ---------------- 物料主数据 ----------------
@router.get("/materials", description=NOTICE)
def list_materials(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    category_id: str | None = None,
    unit_id: str | None = None,
    search: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    page: Annotated[int, Query(ge=1)] = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        request,
        repo.list_materials(
            project_id,
            status=status_filter,
            category_id=category_id,
            unit_id=unit_id,
            search=search,
        ),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/materials", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_material(
    project_id: str, request: Request, data: MaterialInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_material(project_id, data))


@router.get("/materials/{material_id}", description=NOTICE)
def get_material(
    project_id: str, material_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.get_material(project_id, material_id))


@router.patch("/materials/{material_id}", description=NOTICE)
def update_material(
    project_id: str,
    material_id: str,
    request: Request,
    data: MaterialPatch,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.update_material(project_id, material_id, data))


@router.post("/materials/{material_id}/disable", description=NOTICE)
def disable_material(
    project_id: str, material_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.disable_material(project_id, material_id))


@router.delete("/materials/{material_id}", description=NOTICE)
def delete_material(
    project_id: str, material_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    repo.delete_material(project_id, material_id)
    return result(None)


# ---------------- 仓库 ----------------
@router.get("/warehouses", description=NOTICE)
def list_warehouses(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    search: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    page: Annotated[int, Query(ge=1)] = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        request,
        repo.list_warehouses(project_id, status=status_filter, search=search),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/warehouses", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_warehouse(
    project_id: str, request: Request, data: WarehouseInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_warehouse(project_id, data))


@router.get("/warehouses/{warehouse_id}", description=NOTICE)
def get_warehouse(
    project_id: str, warehouse_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.get_warehouse(project_id, warehouse_id))


@router.patch("/warehouses/{warehouse_id}", description=NOTICE)
def update_warehouse(
    project_id: str,
    warehouse_id: str,
    request: Request,
    data: WarehousePatch,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.update_warehouse(project_id, warehouse_id, data))


@router.post("/warehouses/{warehouse_id}/disable", description=NOTICE)
def disable_warehouse(
    project_id: str, warehouse_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.disable_warehouse(project_id, warehouse_id))


@router.delete("/warehouses/{warehouse_id}", description=NOTICE)
def delete_warehouse(
    project_id: str, warehouse_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    repo.delete_warehouse(project_id, warehouse_id)
    return result(None)


# ---------------- 库存与流水 ----------------
@router.get("/stocks", description=NOTICE)
def list_stocks(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    material_id: str | None = None,
    warehouse_id: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    page: Annotated[int, Query(ge=1)] = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        request,
        repo.list_stocks(project_id, material_id=material_id, warehouse_id=warehouse_id),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.get("/stocks/{material_id}/{warehouse_id}", description=NOTICE)
def get_stock(
    project_id: str,
    material_id: str,
    warehouse_id: str,
    request: Request,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.get_stock(project_id, material_id, warehouse_id))


@router.patch("/stocks/{material_id}/{warehouse_id}/min-stock", description=NOTICE)
def set_stock_min_stock(
    project_id: str,
    material_id: str,
    warehouse_id: str,
    request: Request,
    data: StockMinStockPatch,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.set_stock_min_stock(project_id, material_id, warehouse_id, data))


@router.get("/movements", description=NOTICE)
def list_movements(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    material_id: str | None = None,
    warehouse_id: str | None = None,
    direction: str | None = None,
    document_type: str | None = None,
    document_id: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    page: Annotated[int, Query(ge=1)] = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        request,
        repo.list_movements(
            project_id,
            material_id=material_id,
            warehouse_id=warehouse_id,
            direction=direction,
            document_type=document_type,
            document_id=document_id,
            date_from=date_from,
            date_to=date_to,
        ),
        limit=limit,
        page=page,
        cursor=cursor,
    )


# ---------------- 入库单 ----------------
@router.get("/receipts", description=NOTICE)
def list_receipts(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    warehouse_id: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    page: Annotated[int, Query(ge=1)] = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        request,
        repo.list_receipts(project_id, status=status_filter, warehouse_id=warehouse_id),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/receipts", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_receipt(
    project_id: str, request: Request, data: ReceiptInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_receipt(project_id, data))


@router.get("/receipts/{receipt_id}", description=NOTICE)
def get_receipt(
    project_id: str, receipt_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.get_receipt(project_id, receipt_id))


@router.get("/receipts/{receipt_id}/procurement-source", description=NOTICE)
def get_receipt_procurement_source(
    project_id: str, receipt_id: str, request: Request
) -> dict[str, Any]:
    """材料侧只读查询：入库单的采购来源。非采购来源返回 is_procurement=False。"""
    projects_repository(request).get(project_id)
    service: ProcurementMaterialLinkService = request.app.state.procurement_material_link_service
    return result(service.material_source(project_id, receipt_id))


@router.patch("/receipts/{receipt_id}", description=NOTICE)
def update_receipt(
    project_id: str,
    receipt_id: str,
    request: Request,
    data: ReceiptPatch,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.update_receipt(project_id, receipt_id, data))


@router.post("/receipts/{receipt_id}/confirm", description=NOTICE)
def confirm_receipt(
    project_id: str, receipt_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.confirm_receipt(project_id, receipt_id))


@router.post("/receipts/{receipt_id}/reverse", description=NOTICE)
def reverse_receipt(
    project_id: str, receipt_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.reverse_receipt(project_id, receipt_id))


# ---------------- 出库单 ----------------
@router.get("/issues", description=NOTICE)
def list_issues(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    warehouse_id: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    page: Annotated[int, Query(ge=1)] = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        request,
        repo.list_issues(project_id, status=status_filter, warehouse_id=warehouse_id),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/issues", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_issue(
    project_id: str, request: Request, data: IssueInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_issue(project_id, data))


@router.get("/issues/{issue_id}", description=NOTICE)
def get_issue(
    project_id: str, issue_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.get_issue(project_id, issue_id))


@router.patch("/issues/{issue_id}", description=NOTICE)
def update_issue(
    project_id: str,
    issue_id: str,
    request: Request,
    data: IssuePatch,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.update_issue(project_id, issue_id, data))


@router.post("/issues/{issue_id}/confirm", description=NOTICE)
def confirm_issue(
    project_id: str, issue_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.confirm_issue(project_id, issue_id))


# ---------------- 调拨单 ----------------
@router.get("/transfers", description=NOTICE)
def list_transfers(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    warehouse_id: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    page: Annotated[int, Query(ge=1)] = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        request,
        repo.list_transfers(project_id, status=status_filter, warehouse_id=warehouse_id),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/transfers", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_transfer(
    project_id: str, request: Request, data: TransferInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_transfer(project_id, data))


@router.get("/transfers/{transfer_id}", description=NOTICE)
def get_transfer(
    project_id: str, transfer_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.get_transfer(project_id, transfer_id))


@router.post("/transfers/{transfer_id}/confirm", description=NOTICE)
def confirm_transfer(
    project_id: str, transfer_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.confirm_transfer(project_id, transfer_id))


@router.post("/transfers/{transfer_id}/complete", description=NOTICE)
def complete_transfer(
    project_id: str, transfer_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.complete_transfer(project_id, transfer_id))


# ---------------- 盘点单 ----------------
@router.get("/stocktakes", description=NOTICE)
def list_stocktakes(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    warehouse_id: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    page: Annotated[int, Query(ge=1)] = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        request,
        repo.list_stocktakes(project_id, status=status_filter, warehouse_id=warehouse_id),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/stocktakes", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_stocktake(
    project_id: str, request: Request, data: StocktakeInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_stocktake(project_id, data))


@router.get("/stocktakes/{stocktake_id}", description=NOTICE)
def get_stocktake(
    project_id: str, stocktake_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.get_stocktake(project_id, stocktake_id))


@router.patch("/stocktakes/{stocktake_id}", description=NOTICE)
def update_stocktake(
    project_id: str,
    stocktake_id: str,
    request: Request,
    data: StocktakePatch,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.update_stocktake(project_id, stocktake_id, data))


@router.post("/stocktakes/{stocktake_id}/submit", description=NOTICE)
def submit_stocktake(
    project_id: str, stocktake_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.submit_stocktake(project_id, stocktake_id))


@router.post("/stocktakes/{stocktake_id}/confirm", description=NOTICE)
def confirm_stocktake(
    project_id: str, stocktake_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.confirm_stocktake(project_id, stocktake_id))


# ---------------- 库存预警 ----------------
@router.get("/alerts", description=NOTICE)
def list_alerts(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    warehouse_id: str | None = None,
    category_id: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    page: Annotated[int, Query(ge=1)] = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        request,
        repo.list_alerts(project_id, warehouse_id=warehouse_id, category_id=category_id),
        limit=limit,
        page=page,
        cursor=cursor,
    )


# ---------------- 领料单 ----------------
@router.get("/requisitions", description=NOTICE)
def list_requisitions(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    warehouse_id: str | None = None,
    search: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    page: Annotated[int, Query(ge=1)] = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        request,
        repo.list_requisitions(
            project_id,
            status=status_filter,
            warehouse_id=warehouse_id,
            search=search,
        ),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/requisitions", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_requisition(
    project_id: str, request: Request, data: RequisitionInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_requisition(project_id, data))


@router.get("/requisitions/summary", description=NOTICE)
def requisition_summary(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    warehouse_id: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(
        repo.requisition_summary(
            project_id,
            status=status_filter,
            warehouse_id=warehouse_id,
            date_from=date_from,
            date_to=date_to,
        )
    )


@router.get("/requisitions/{requisition_id}", description=NOTICE)
def get_requisition(
    project_id: str, requisition_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.get_requisition(project_id, requisition_id))


@router.patch("/requisitions/{requisition_id}", description=NOTICE)
def update_requisition(
    project_id: str,
    requisition_id: str,
    request: Request,
    data: RequisitionPatch,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.update_requisition(project_id, requisition_id, data))


@router.post("/requisitions/{requisition_id}/confirm", description=NOTICE)
def confirm_requisition(
    project_id: str, requisition_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.confirm_requisition(project_id, requisition_id))


# ---------------- 退料单 ----------------
@router.get("/returns", description=NOTICE)
def list_returns(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    page: Annotated[int, Query(ge=1)] = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        request,
        repo.list_returns(project_id, status=status_filter),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/returns", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_return(
    project_id: str, request: Request, data: ReturnInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_return(project_id, data))


@router.get("/returns/{return_id}", description=NOTICE)
def get_return(
    project_id: str, return_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.get_return(project_id, return_id))


@router.post("/returns/{return_id}/confirm", description=NOTICE)
def confirm_return(
    project_id: str, return_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.confirm_return(project_id, return_id))
