"""专业分包费成本支出显式 WBS 归集 API（P1-INTEGRATION-044）。

写入只有一条：显式归集 / 更正归集（幂等身份 = 项目 + request_id；同一 request_id 参数不同
则拒绝；同一支出同一任务重复提交按幂等重放处理）。其余为只读查询：可归集支出列表、
单笔支出归集历史。不确认成本支出、不自动分摊、不修改 WBS 计划与施工日志。
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, status

from app.api.projects import NOTICE, result
from app.modules.subcontract_wbs_allocation import (
    InMemorySubcontractWbsAllocationRepository,
    SubcontractWbsAllocationInput,
    SubcontractWbsAllocationService,
)

router = APIRouter(
    prefix="/projects/{project_id}/subcontract-wbs-allocations",
    tags=["subcontract wbs allocation"],
)


def service(request: Request) -> SubcontractWbsAllocationService:
    return request.app.state.subcontract_wbs_allocation_service


def repository(request: Request) -> InMemorySubcontractWbsAllocationRepository:
    return request.app.state.subcontract_wbs_allocation_repository


ServiceDep = Annotated[SubcontractWbsAllocationService, Depends(service)]
RepositoryDep = Annotated[InMemorySubcontractWbsAllocationRepository, Depends(repository)]


@router.get("/expenses", description=NOTICE)
def list_allocatable_expenses(project_id: str, svc: ServiceDep) -> dict[str, Any]:
    """本项目专业分包费支出及其当前 WBS 归集状态（待归集 / 已归集 / 已取消等）。"""
    return result(svc.rows(project_id))


@router.get("/expenses/{expense_id}", description=NOTICE)
def get_expense_allocations(project_id: str, expense_id: str, svc: ServiceDep) -> dict[str, Any]:
    """单笔支出的归集状态与完整归集 / 更正历史。"""
    return result(svc.detail(project_id, expense_id))


@router.get("/records", description=NOTICE)
def list_records(
    project_id: str, repo: RepositoryDep, expense_id: str | None = None
) -> dict[str, Any]:
    return result(repo.list_records(project_id, expense_id=expense_id))


@router.post("/records", status_code=status.HTTP_201_CREATED, description=NOTICE)
def allocate(
    project_id: str, data: SubcontractWbsAllocationInput, repo: RepositoryDep
) -> dict[str, Any]:
    return result(repo.allocate(project_id, data))
