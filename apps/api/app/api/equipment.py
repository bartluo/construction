"""施工设备管理 HTTP 接口；运行时内存数据，无鉴权与持久化。"""

from __future__ import annotations

import re
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, status

from app.api.projects import paginate, result
from app.api.projects import repository as projects_repository
from app.core.exceptions import BusinessRuleError, NotFoundError
from app.modules.equipment import (
    CategoryInput,
    CategoryPatch,
    CheckConvertInput,
    CheckInput,
    CheckPlanInput,
    CostInput,
    EntryAcceptanceInput,
    EntryInput,
    EquipmentInput,
    EquipmentPatch,
    EquipmentRepository,
    ExitAcceptInput,
    ExitInput,
    FaultInput,
    MaintenanceCompleteInput,
    MaintenancePlanInput,
    RepairAcceptInput,
    RepairAssignInput,
    RepairFinishInput,
    RepairInput,
    RepairStartInput,
    StatusActionInput,
    TransferAcceptInput,
    TransferInput,
    UsageEndInput,
    UsageInput,
    UsageWorkloadInput,
)

NOTICE = (
    "DEMO ONLY: no authentication or permissions; equipment data is runtime-only, "
    "stored in process memory and lost on restart; no database is used. "
    "Internal equipment checks do not replace statutory special-equipment inspection "
    "or professional testing."
)

router = APIRouter(prefix="/projects/{project_id}/equipment", tags=["equipment"])


def repository(request: Request) -> EquipmentRepository:
    return request.app.state.equipment_repository


RepositoryDep = Annotated[EquipmentRepository, Depends(repository)]
Limit = Annotated[int, Query(ge=1, le=100)]
Page = Annotated[int, Query(ge=1)]

_MONTH_PATTERN = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def _ensure_project(request: Request, project_id: str) -> None:
    if projects_repository(request).get(project_id) is None:
        raise NotFoundError("项目不存在")


def _page(items: list[Any], *, limit: int, page: int, cursor: str | None) -> dict[str, Any]:
    return paginate(items, limit=limit, page=page, cursor=cursor)


def _ensure_target_project(request: Request, project_id: str) -> None:
    """调拨目标项目只做存在性校验；跨项目组织授权本阶段未建立。"""
    if projects_repository(request).get(project_id) is None:
        raise NotFoundError("调拨目标项目不存在")


# ---------------- 总览与统计 ----------------
@router.get("/overview", description=NOTICE)
def overview(project_id: str, request: Request, repo: RepositoryDep) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.overview(project_id))


@router.get("/statistics", description=NOTICE)
def statistics(
    project_id: str, request: Request, repo: RepositoryDep, month: str | None = None
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.statistics(project_id, month=month))


@router.get("/warnings", description=NOTICE)
def warnings(project_id: str, request: Request, repo: RepositoryDep) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.warnings(project_id))


@router.get("/archive", description=NOTICE)
def archive(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    kind: str | None = None,
    keyword: str | None = None,
    equipment_id: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        repo.search_archive(project_id, kind=kind, keyword=keyword, equipment_id=equipment_id),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.get("/equipment/{equipment_id}/archive", description=NOTICE)
def equipment_archive(
    project_id: str, equipment_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.archive(project_id, equipment_id))


# ---------------- 分类字典 ----------------
@router.get("/categories", description=NOTICE)
def list_categories(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    kind: str | None = None,
    keyword: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.list_categories(project_id, kind=kind, keyword=keyword))


@router.post("/categories", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_category(
    project_id: str, request: Request, data: CategoryInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_category(project_id, data))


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


# ---------------- 设备档案 ----------------
@router.get("/equipment", description=NOTICE)
def list_equipment(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    category: str | None = None,
    source: str | None = None,
    keyword: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        repo.list_equipment(
            project_id, status=status_filter, category=category, source=source, keyword=keyword
        ),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/equipment", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_equipment(
    project_id: str, request: Request, data: EquipmentInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_equipment(project_id, data))


@router.get("/equipment/{equipment_id}", description=NOTICE)
def get_equipment(
    project_id: str, equipment_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.get_equipment(project_id, equipment_id))


@router.patch("/equipment/{equipment_id}", description=NOTICE)
def update_equipment(
    project_id: str,
    equipment_id: str,
    request: Request,
    data: EquipmentPatch,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.update_equipment(project_id, equipment_id, data))


@router.post("/equipment/{equipment_id}/disable", description=NOTICE)
def disable_equipment(
    project_id: str,
    equipment_id: str,
    request: Request,
    data: StatusActionInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.disable_equipment(project_id, equipment_id, data))


# ---------------- 进场 ----------------
@router.get("/entries", description=NOTICE)
def list_entries(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    result_filter: Annotated[str | None, Query(alias="result")] = None,
    equipment_id: str | None = None,
    keyword: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        repo.list_entries(
            project_id, result=result_filter, equipment_id=equipment_id, keyword=keyword
        ),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/entries", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_entry(
    project_id: str, request: Request, data: EntryInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_entry(project_id, data))


@router.post("/entries/{entry_id}/accept", description=NOTICE)
def accept_entry(
    project_id: str,
    entry_id: str,
    request: Request,
    data: EntryAcceptanceInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.accept_entry(project_id, entry_id, data))


# ---------------- 使用与分配 ----------------
@router.get("/usages", description=NOTICE)
def list_usages(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    equipment_id: str | None = None,
    keyword: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        repo.list_usages(
            project_id, status=status_filter, equipment_id=equipment_id, keyword=keyword
        ),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/usages", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_usage(
    project_id: str, request: Request, data: UsageInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_usage(project_id, data))


@router.post("/usages/{usage_id}/workloads", description=NOTICE)
def add_workload(
    project_id: str,
    usage_id: str,
    request: Request,
    data: UsageWorkloadInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.add_workload(project_id, usage_id, data))


@router.post("/usages/{usage_id}/end", description=NOTICE)
def end_usage(
    project_id: str, usage_id: str, request: Request, data: UsageEndInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.end_usage(project_id, usage_id, data))


# ---------------- 检查 ----------------
@router.get("/checks", description=NOTICE)
def list_checks(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    type: str | None = None,
    result_filter: Annotated[str | None, Query(alias="result")] = None,
    equipment_id: str | None = None,
    keyword: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        repo.list_checks(
            project_id,
            type=type,
            result=result_filter,
            equipment_id=equipment_id,
            keyword=keyword,
        ),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/checks", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_check(
    project_id: str, request: Request, data: CheckInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_check(project_id, data))


@router.post("/checks/{check_id}/convert", description=NOTICE)
def convert_check(
    project_id: str,
    check_id: str,
    request: Request,
    data: CheckConvertInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.convert_check(project_id, check_id, data))


@router.get("/check-plans", description=NOTICE)
def list_check_plans(project_id: str, request: Request, repo: RepositoryDep) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.list_check_plans(project_id))


@router.post("/check-plans", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_check_plan(
    project_id: str, request: Request, data: CheckPlanInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_check_plan(project_id, data))


# ---------------- 保养 ----------------
@router.get("/maintenances", description=NOTICE)
def list_maintenances(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    equipment_id: str | None = None,
    overdue_only: bool = False,
    keyword: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        repo.list_maintenances(
            project_id,
            status=status_filter,
            equipment_id=equipment_id,
            overdue_only=overdue_only,
            keyword=keyword,
        ),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/maintenances", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_maintenance_plan(
    project_id: str, request: Request, data: MaintenancePlanInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_maintenance_plan(project_id, data))


@router.post("/maintenances/{maintenance_id}/complete", description=NOTICE)
def complete_maintenance(
    project_id: str,
    maintenance_id: str,
    request: Request,
    data: MaintenanceCompleteInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.complete_maintenance(project_id, maintenance_id, data))


@router.post("/maintenances/{maintenance_id}/cancel", description=NOTICE)
def cancel_maintenance(
    project_id: str,
    maintenance_id: str,
    request: Request,
    data: StatusActionInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.cancel_maintenance(project_id, maintenance_id, data))


# ---------------- 故障与维修 ----------------
@router.get("/faults", description=NOTICE)
def list_faults(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    severity: str | None = None,
    type: str | None = None,
    equipment_id: str | None = None,
    keyword: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        repo.list_faults(
            project_id, severity=severity, type=type, equipment_id=equipment_id, keyword=keyword
        ),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/faults", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_fault(
    project_id: str, request: Request, data: FaultInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_fault(project_id, data))


@router.get("/repairs", description=NOTICE)
def list_repairs(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    equipment_id: str | None = None,
    keyword: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        repo.list_repairs(
            project_id, status=status_filter, equipment_id=equipment_id, keyword=keyword
        ),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/repairs", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_repair(
    project_id: str, request: Request, data: RepairInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_repair(project_id, data))


@router.post("/repairs/{repair_id}/assign", description=NOTICE)
def assign_repair(
    project_id: str,
    repair_id: str,
    request: Request,
    data: RepairAssignInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.assign_repair(project_id, repair_id, data))


@router.post("/repairs/{repair_id}/start", description=NOTICE)
def start_repair(
    project_id: str, repair_id: str, request: Request, data: RepairStartInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.start_repair(project_id, repair_id, data))


@router.post("/repairs/{repair_id}/finish", description=NOTICE)
def finish_repair(
    project_id: str,
    repair_id: str,
    request: Request,
    data: RepairFinishInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.finish_repair(project_id, repair_id, data))


@router.post("/repairs/{repair_id}/accept", description=NOTICE)
def accept_repair(
    project_id: str,
    repair_id: str,
    request: Request,
    data: RepairAcceptInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.accept_repair(project_id, repair_id, data))


@router.post("/repairs/{repair_id}/cancel", description=NOTICE)
def cancel_repair(
    project_id: str,
    repair_id: str,
    request: Request,
    data: StatusActionInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.cancel_repair(project_id, repair_id, data))


# ---------------- 调拨 ----------------
@router.get("/transfers", description=NOTICE)
def list_transfers(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    equipment_id: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        repo.list_transfers(project_id, status=status_filter, equipment_id=equipment_id),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/transfers", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_transfer(
    project_id: str, request: Request, data: TransferInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    _ensure_target_project(request, data.to_project_id)
    return result(repo.create_transfer(project_id, data))


@router.post("/transfers/{transfer_id}/accept", description=NOTICE)
def accept_transfer(
    project_id: str,
    transfer_id: str,
    request: Request,
    data: TransferAcceptInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.accept_transfer(project_id, transfer_id, data))


# ---------------- 退场 ----------------
@router.get("/exits", description=NOTICE)
def list_exits(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    equipment_id: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        repo.list_exits(project_id, status=status_filter, equipment_id=equipment_id),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/exits", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_exit(
    project_id: str, request: Request, data: ExitInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_exit(project_id, data))


@router.post("/exits/{exit_id}/accept", description=NOTICE)
def accept_exit(
    project_id: str,
    exit_id: str,
    request: Request,
    data: ExitAcceptInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.accept_exit(project_id, exit_id, data))


# ---------------- 费用 ----------------
@router.get("/costs", description=NOTICE)
def list_costs(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    category: str | None = None,
    equipment_id: str | None = None,
    month: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    if month is not None and not _MONTH_PATTERN.match(month):
        raise BusinessRuleError("统计月份格式应为 YYYY-MM")
    return _page(
        repo.list_costs(project_id, category=category, equipment_id=equipment_id, month=month),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/costs", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_cost(
    project_id: str, request: Request, data: CostInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_cost(project_id, data))
