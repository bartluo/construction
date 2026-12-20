"""库存出库来源分配 API（P1-INTEGRATION-017）。

只读查询 + 一条写入：登记「出库流水 → 入库流水」的显式来源分配。
不修改库存流水、材料入库单、出库单或施工日志。
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request

from app.api.projects import NOTICE, result
from app.modules.inventory_source_allocation import (
    AllocationInput,
    InMemoryInventorySourceAllocationRepository,
    InventorySourceAllocationService,
)

router = APIRouter(
    prefix="/projects/{project_id}/inventory-allocations",
    tags=["inventory source allocation"],
)


def service(request: Request) -> InventorySourceAllocationService:
    return request.app.state.inventory_source_allocation_service


def repository(request: Request) -> InMemoryInventorySourceAllocationRepository:
    return request.app.state.inventory_source_allocation_repository


ServiceDep = Annotated[InventorySourceAllocationService, Depends(service)]
RepositoryDep = Annotated[InMemoryInventorySourceAllocationRepository, Depends(repository)]


@router.get("", description=NOTICE)
def get_project_summary(project_id: str, svc: ServiceDep) -> dict[str, Any]:
    return result(svc.project_summary(project_id))


@router.get("/outbounds/{movement_id}", description=NOTICE)
def get_outbound_sources(project_id: str, movement_id: str, svc: ServiceDep) -> dict[str, Any]:
    return result(svc.outbound_sources(project_id, movement_id))


@router.get("/inbounds/{movement_id}", description=NOTICE)
def get_inbound_destinations(project_id: str, movement_id: str, svc: ServiceDep) -> dict[str, Any]:
    return result(svc.inbound_destinations(project_id, movement_id))


@router.get("/receipts/{receipt_id}", description=NOTICE)
def get_receipt_summary(project_id: str, receipt_id: str, svc: ServiceDep) -> dict[str, Any]:
    return result(svc.receipt_summary(project_id, receipt_id))


@router.get("/wbs/{wbs_task_id}", description=NOTICE)
def get_wbs_summary(project_id: str, wbs_task_id: str, svc: ServiceDep) -> dict[str, Any]:
    return result(svc.wbs_summary(project_id, wbs_task_id))


@router.get("/allocations", description=NOTICE)
def list_allocations(project_id: str, repo: RepositoryDep) -> dict[str, Any]:
    return result(repo.list_all(project_id))


@router.post("/allocations", status_code=201, description=NOTICE)
def create_allocation(
    project_id: str, data: AllocationInput, repo: RepositoryDep
) -> dict[str, Any]:
    return result(repo.create(project_id, data))
