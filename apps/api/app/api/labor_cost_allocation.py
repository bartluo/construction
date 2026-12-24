"""人工费成本支出向 WBS 施工任务分摊 API（P1-INTEGRATION-021）。

写入只有一条：创建人工费 WBS 分摊记录（幂等身份 = 项目 + 成本支出 + request_id，
同一 request_id 参数不同则拒绝）。其余为只读查询：可分摊支出列表、单笔支出分摊情况、
WBS 任务人工费明细与项目人工费分摊汇总。

不确认成本支出、不自动分配未分摊余额、不修改工资台账或 WBS 计划数据。
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, status

from app.api.projects import NOTICE, result
from app.modules.labor_cost_allocation import (
    InMemoryLaborCostAllocationRepository,
    LaborCostAllocationInput,
    LaborCostAllocationService,
)

router = APIRouter(
    prefix="/projects/{project_id}/labor-cost-allocations",
    tags=["labor cost allocation"],
)


def service(request: Request) -> LaborCostAllocationService:
    return request.app.state.labor_cost_allocation_service


def repository(request: Request) -> InMemoryLaborCostAllocationRepository:
    return request.app.state.labor_cost_allocation_repository


ServiceDep = Annotated[LaborCostAllocationService, Depends(service)]
RepositoryDep = Annotated[InMemoryLaborCostAllocationRepository, Depends(repository)]


@router.get("/expenses", description=NOTICE)
def list_allocatable_expenses(project_id: str, svc: ServiceDep) -> dict[str, Any]:
    """人工费科目支出及其金额、已分摊金额、剩余金额与分摊状态。"""
    return result(svc.expenses(project_id))


@router.get("/expenses/{expense_id}", description=NOTICE)
def get_expense_allocations(
    project_id: str, expense_id: str, svc: ServiceDep
) -> dict[str, Any]:
    return result(svc.expense_detail(project_id, expense_id))


@router.get("/tasks/{task_id}", description=NOTICE)
def get_task_labor_cost(project_id: str, task_id: str, svc: ServiceDep) -> dict[str, Any]:
    return result(svc.task_detail(project_id, task_id))


@router.get("/tree", description=NOTICE)
def get_project_labor_cost_tree(project_id: str, svc: ServiceDep) -> dict[str, Any]:
    """项目 WBS 任务人工费成本树形汇总：直接成本、后代成本、含下级合计。"""
    return result(svc.tree(project_id))


@router.get("/summary", description=NOTICE)
def get_project_summary(project_id: str, svc: ServiceDep) -> dict[str, Any]:
    return result(svc.summary(project_id))


@router.get("/records", description=NOTICE)
def list_records(
    project_id: str,
    repo: RepositoryDep,
    expense_id: str | None = None,
    wbs_task_id: str | None = None,
) -> dict[str, Any]:
    return result(repo.list_records(project_id, expense_id=expense_id, wbs_task_id=wbs_task_id))


@router.post("/records", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_allocation(
    project_id: str, data: LaborCostAllocationInput, repo: RepositoryDep
) -> dict[str, Any]:
    return result(repo.allocate(project_id, data))
