"""材料实际消耗成本归集 API（P1-INTEGRATION-018）。

一条写入：由用户显式发起单次来源分配归集操作。幂等身份 = 项目 + 使用记录 + 出库流水 +
来源分配 + request_id，同一来源分配允许不同 request_id 分批归集。
其余为只读查询：预览、项目汇总、明细、WBS 汇总与归集记录列表。
不修改施工日志、库存流水、入库单、出库单或来源分配记录，不创建付款、发票或结算记录。
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request

from app.api.projects import NOTICE, result
from app.modules.material_cost_allocation import (
    InMemoryMaterialCostAllocationRepository,
    MaterialCostAllocationInput,
    MaterialCostService,
)

router = APIRouter(prefix="/projects/{project_id}/material-costs", tags=["material cost"])


def service(request: Request) -> MaterialCostService:
    return request.app.state.material_cost_service


def repository(request: Request) -> InMemoryMaterialCostAllocationRepository:
    return request.app.state.material_cost_allocation_repository


ServiceDep = Annotated[MaterialCostService, Depends(service)]
RepositoryDep = Annotated[InMemoryMaterialCostAllocationRepository, Depends(repository)]


@router.get("", description=NOTICE)
def get_project_summary(project_id: str, svc: ServiceDep) -> dict[str, Any]:
    return result(svc.project_summary(project_id))


@router.get("/detail", description=NOTICE)
def get_project_detail(project_id: str, svc: ServiceDep) -> dict[str, Any]:
    return result(svc.project_detail(project_id))


@router.get("/wbs/{wbs_task_id}", description=NOTICE)
def get_wbs_summary(project_id: str, wbs_task_id: str, svc: ServiceDep) -> dict[str, Any]:
    return result(svc.wbs_summary(project_id, wbs_task_id))


@router.get("/previews/{site_log_id}", description=NOTICE)
def get_site_log_preview(
    project_id: str, site_log_id: str, svc: ServiceDep
) -> dict[str, Any]:
    return result(svc.site_log_preview(project_id, site_log_id))


@router.get(
    "/previews/{site_log_id}/usages/{usage_record_id}",
    description=NOTICE,
)
def get_usage_preview(
    project_id: str, site_log_id: str, usage_record_id: str, svc: ServiceDep
) -> dict[str, Any]:
    return result(svc.usage_preview(project_id, site_log_id, usage_record_id))


@router.get("/allocations", description=NOTICE)
def list_records(project_id: str, repo: RepositoryDep) -> dict[str, Any]:
    return result(repo.list_all(project_id))


@router.post("/allocations", status_code=201, description=NOTICE)
def create_allocation(
    project_id: str, data: MaterialCostAllocationInput, repo: RepositoryDep
) -> dict[str, Any]:
    outcome = repo.allocate(project_id, data)
    return result(outcome)
