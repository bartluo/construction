"""WBS 项目实际成本综合树 API（P1-INTEGRATION-023 / 043）。

单条只读查询：把材料实际消耗成本净额（P1-INTEGRATION-018/019）、有效人工费实际成本
（P1-INTEGRATION-021）与已确认专业分包费（P1-INTEGRATION-043，成本模块专业分包费科目且
已确认的支出）按同一项目的 WBS 任务层级统一返回，并单列 WBS 未分配材料 / 人工费 /
专业分包费成本。本路由不提供任何写入入口，不创建或修改成本记录，不确认支出。
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, Response

from app.api.projects import NOTICE, result
from app.core.exceptions import BusinessRuleError
from app.modules.actual_cost import (
    LEDGER_EXPORT_FILENAME_PREFIX,
    UNALLOCATED_CATEGORY_LABELS,
    ActualCostService,
    ledger_export_csv,
)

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


@router.get("/cost-ledger", description=NOTICE)
def get_project_cost_ledger(
    project_id: str,
    svc: ServiceDep,
    category: str | None = Query(default=None, description="成本类别：material/labor/subcontract"),
    date_from: str | None = Query(default=None, description="业务日期起（含）YYYY-MM-DD"),
    date_to: str | None = Query(default=None, description="业务日期止（含）YYYY-MM-DD"),
    wbs_task_id: str | None = Query(default=None, description="WBS 任务 ID"),
    allocation_status: str | None = Query(
        default=None, description="分配状态：allocated/unallocated"
    ),
    valid_status: str | None = Query(
        default=None, description="有效状态：valid/source_changed/reversed/corrected"
    ),
    keyword: str | None = Query(default=None, description="来源编号、名称或业务凭据关键字"),
    page: int | None = Query(default=None, ge=1, description="分页页码（从 1 开始）"),
    page_size: int | None = Query(default=None, ge=1, le=500, description="每页条数"),
) -> dict[str, Any]:
    """项目实际成本综合明细台账（材料 / 人工费 / 专业分包费统一只读查询）。

    筛选与分页只影响返回的 ``lines``；分类汇总、项目总额与守恒核对始终基于完整数据。
    """
    return result(
        svc.project_cost_ledger(
            project_id,
            category=category,
            date_from=date_from,
            date_to=date_to,
            wbs_task_id=wbs_task_id,
            allocation_status=allocation_status,
            valid_status=valid_status,
            keyword=keyword,
            page=page,
            page_size=page_size,
        )
    )


@router.get("/cost-ledger/export", description=NOTICE)
def export_project_cost_ledger(
    project_id: str,
    svc: ServiceDep,
    category: str | None = Query(default=None, description="成本类别：material/labor/subcontract"),
    date_from: str | None = Query(default=None, description="业务日期起（含）YYYY-MM-DD"),
    date_to: str | None = Query(default=None, description="业务日期止（含）YYYY-MM-DD"),
    wbs_task_id: str | None = Query(default=None, description="WBS 任务 ID"),
    allocation_status: str | None = Query(
        default=None, description="分配状态：allocated/unallocated"
    ),
    valid_status: str | None = Query(
        default=None, description="有效状态：valid/source_changed/reversed/corrected"
    ),
    keyword: str | None = Query(default=None, description="来源编号、名称或业务凭据关键字"),
) -> Response:
    """导出当前筛选条件下的全部实际成本综合明细台账（只读，UTF-8 BOM CSV）。

    不受分页限制；超过导出上限时返回 422 并明确说明，不生成截断文件。
    """
    export = svc.export_cost_ledger(
        project_id,
        category=category,
        date_from=date_from,
        date_to=date_to,
        wbs_task_id=wbs_task_id,
        allocation_status=allocation_status,
        valid_status=valid_status,
        keyword=keyword,
    )
    body = ledger_export_csv(export)
    filename = f"{LEDGER_EXPORT_FILENAME_PREFIX}-{project_id}.csv"
    return Response(
        content=body,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Export-Row-Count": str(export.total_lines),
            "X-Export-Generated-At": export.generated_at,
        },
    )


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
