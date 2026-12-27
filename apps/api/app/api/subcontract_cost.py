"""分包已登记支付转专业分包费成本草稿 API（P1-INTEGRATION-041）。

写入只有一条：单条付款申请转换专业分包费成本草稿（幂等身份 = 项目 + 付款申请 +
request_id，同一付款申请只允许成功转换一次）。请求只接受 payment_id / request_id / note，
金额、成本科目、成本日期均由后端按来源记录读取计算。

其余为只读查询：转换预览与汇总、转换关联记录。

不修改付款申请与计量原始记录，不确认成本支出，不生成银行支付或到账凭证，不写 WBS 分摊。
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, status

from app.api.projects import NOTICE, paginate, result
from app.modules.subcontract_cost import (
    InMemorySubcontractCostConversionRepository,
    SubcontractCostConversionInput,
    SubcontractCostService,
)

router = APIRouter(prefix="/projects/{project_id}/subcontract-costs", tags=["subcontract cost"])


def service(request: Request) -> SubcontractCostService:
    return request.app.state.subcontract_cost_service


def repository(request: Request) -> InMemorySubcontractCostConversionRepository:
    return request.app.state.subcontract_cost_conversion_repository


ServiceDep = Annotated[SubcontractCostService, Depends(service)]
RepositoryDep = Annotated[InMemorySubcontractCostConversionRepository, Depends(repository)]


@router.get("", description=NOTICE)
def get_conversion_preview(
    project_id: str,
    svc: ServiceDep,
    contract_id: str | None = None,
) -> dict[str, Any]:
    return result(svc.preview(project_id, contract_id=contract_id))


@router.get("/conversions", description=NOTICE)
def list_conversions(
    project_id: str,
    repo: RepositoryDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    page: Annotated[int, Query(ge=1)] = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    return paginate(repo.list_conversions(project_id), limit, page, cursor)


@router.post("/conversions", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_conversion(
    project_id: str, data: SubcontractCostConversionInput, repo: RepositoryDep
) -> dict[str, Any]:
    return result(repo.convert(project_id, data))
