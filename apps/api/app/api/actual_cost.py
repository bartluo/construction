"""WBS 项目实际成本综合树 API（P1-INTEGRATION-023 / 043）。

单条只读查询：把材料实际消耗成本净额（P1-INTEGRATION-018/019）、有效人工费实际成本
（P1-INTEGRATION-021）与已确认专业分包费（P1-INTEGRATION-043，成本模块专业分包费科目且
已确认的支出）按同一项目的 WBS 任务层级统一返回，并单列 WBS 未分配材料 / 人工费 /
专业分包费成本。本路由不提供任何写入入口，不创建或修改成本记录，不确认支出。
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request

from app.api.projects import NOTICE, result
from app.core.exceptions import BusinessRuleError
from app.modules.actual_cost import UNALLOCATED_CATEGORY_LABELS, ActualCostService

router = APIRouter(prefix="/projects/{project_id}/actual-costs", tags=["actual cost"])


def service(request: Request) -> ActualCostService:
    return request.app.state.actual_cost_service


ServiceDep = Annotated[ActualCostService, Depends(service)]


@router.get("/wbs-tree", description=NOTICE)
def get_wbs_tree(project_id: str, svc: ServiceDep) -> dict[str, Any]:
    return result(svc.wbs_tree(project_id))


@router.get("/wbs-tree/nodes/{task_id}/breakdown", description=NOTICE)
def get_wbs_node_breakdown(project_id: str, task_id: str, svc: ServiceDep) -> dict[str, Any]:
    """WBS 节点综合实际成本明细穿透：直接明细 + 后代汇总 + 金额核对（只读）。"""
    return result(svc.node_breakdown(project_id, task_id))


@router.get("/wbs-tree/unallocated-breakdown", description=NOTICE)
def get_wbs_unallocated_breakdown(
    project_id: str,
    svc: ServiceDep,
    category: str | None = Query(
        default=None,
        description="按成本类别筛选：material / labor / subcontract",
    ),
) -> dict[str, Any]:
    """项目级 WBS 未分配实际成本明细穿透：三类未分配明细、分类汇总与金额守恒核对（只读）。

    ``category`` 仅筛选返回的 ``lines``；分类汇总与项目总额始终基于完整数据，不受筛选影响。
    """
    data = svc.unallocated_breakdown(project_id)
    if category:
        if category not in UNALLOCATED_CATEGORY_LABELS:
            raise BusinessRuleError("成本类别只能是 material、labor 或 subcontract")
        data = data.model_copy(
            update={
                "lines": [line for line in data.lines if line.category == category],
            }
        )
    return result(data)


@router.get("/budget-comparison", description=NOTICE)
def get_budget_comparison(project_id: str, svc: ServiceDep) -> dict[str, Any]:
    return result(svc.budget_comparison(project_id))


@router.get("/alerts", description=NOTICE)
def get_actual_cost_alerts(project_id: str, svc: ServiceDep) -> dict[str, Any]:
    return result(svc.alerts(project_id))


@router.get("/trend", description=NOTICE)
def get_actual_cost_trend(
    project_id: str,
    svc: ServiceDep,
    start_month: str | None = Query(default=None, description="开始月份 YYYY-MM"),
    end_month: str | None = Query(default=None, description="结束月份 YYYY-MM"),
) -> dict[str, Any]:
    return result(svc.trend(project_id, start_month, end_month))


@router.get("/monthly-details", description=NOTICE)
def get_actual_cost_monthly_details(
    project_id: str,
    svc: ServiceDep,
    month: str = Query(description="月份 YYYY-MM"),
) -> dict[str, Any]:
    return result(svc.monthly_details(project_id, month))
