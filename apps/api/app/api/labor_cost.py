"""劳务工资转人工费成本 API（P1-INTEGRATION-020）。

写入只有一条：单条工资记录转换人工费成本草稿（幂等身份 = 项目 + 工资记录 + request_id，
同一工资记录只允许成功转换一次）。其余为只读查询：转换预览与汇总、转换关联记录。

不修改工资台账原始记录，不确认成本支出，不生成付款或支付记录，不写 WBS 分摊。
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, status

from app.api.projects import NOTICE, paginate, result
from app.modules.labor_cost import (
    InMemoryLaborCostConversionRepository,
    LaborCostConversionInput,
    LaborCostService,
)

router = APIRouter(prefix="/projects/{project_id}/labor-costs", tags=["labor cost"])


def service(request: Request) -> LaborCostService:
    return request.app.state.labor_cost_service


def repository(request: Request) -> InMemoryLaborCostConversionRepository:
    return request.app.state.labor_cost_conversion_repository


ServiceDep = Annotated[LaborCostService, Depends(service)]
RepositoryDep = Annotated[InMemoryLaborCostConversionRepository, Depends(repository)]


@router.get("", description=NOTICE)
def get_conversion_preview(
    project_id: str,
    svc: ServiceDep,
    month: str | None = None,
    team_id: str | None = None,
    wage_status: str | None = None,
) -> dict[str, Any]:
    return result(svc.preview(project_id, month=month, team_id=team_id, status=wage_status))


@router.get("/wages/{wage_id}", description=NOTICE)
def get_wage_preview(project_id: str, wage_id: str, svc: ServiceDep) -> dict[str, Any]:
    return result(svc.preview_wage(project_id, wage_id))


@router.get("/conversions", description=NOTICE)
def list_conversions(
    project_id: str,
    repo: RepositoryDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    page: Annotated[int, Query(ge=1)] = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    return paginate(repo.list_conversions(project_id), limit, page, cursor)


@router.post(
    "/conversions", status_code=status.HTTP_201_CREATED, description=NOTICE
)
def create_conversion(
    project_id: str, data: LaborCostConversionInput, repo: RepositoryDep
) -> dict[str, Any]:
    return result(repo.convert(project_id, data))
