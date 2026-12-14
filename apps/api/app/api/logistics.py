"""后勤管理 HTTP 接口；运行时内存数据，无鉴权与持久化。"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, status

from app.api.projects import paginate, result
from app.api.projects import repository as projects_repository
from app.core.exceptions import NotFoundError
from app.modules.logistics import (
    EvaluationInput,
    ExpenseAdjustInput,
    ExpenseInput,
    ExpensePatch,
    FacilityInput,
    FacilityPatch,
    FacilityStatusChangeInput,
    InspectionCompleteInput,
    InspectionConvertInput,
    InspectionInput,
    InspectionPatch,
    LogisticsRepository,
    MaintenanceAcceptInput,
    MaintenanceCompleteInput,
    MaintenanceDispatchInput,
    MaintenanceInput,
    ResourceInput,
    ResourcePatch,
    ServiceRequestInput,
    ServiceRequestPatch,
    TaskDispatchInput,
    TaskNoteInput,
    TaskReasonInput,
    WithdrawInput,
)

NOTICE = "DEMO ONLY: no authentication or permissions; data is runtime-only and lost on restart."

router = APIRouter(prefix="/projects/{project_id}/logistics", tags=["logistics"])


def repository(request: Request) -> LogisticsRepository:
    return request.app.state.logistics_repository


RepositoryDep = Annotated[LogisticsRepository, Depends(repository)]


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


@router.get("/stats", description=NOTICE)
def stats(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    month: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(
        {
            "overview": repo.overview(project_id),
            "expenses": repo.expense_summary(project_id, month=month),
            "evaluations": repo.evaluation_summary(project_id),
        }
    )


# ---------------- 后勤资源 ----------------
@router.get("/resources", description=NOTICE)
def list_resources(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    category: str | None = None,
    search: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    page: Annotated[int, Query(ge=1)] = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        request,
        repo.list_resources(project_id, status=status_filter, category=category, search=search),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/resources", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_resource(
    project_id: str, request: Request, data: ResourceInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_resource(project_id, data))


@router.get("/resources/{resource_id}", description=NOTICE)
def get_resource(
    project_id: str, resource_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.get_resource(project_id, resource_id))


@router.patch("/resources/{resource_id}", description=NOTICE)
def update_resource(
    project_id: str,
    resource_id: str,
    request: Request,
    data: ResourcePatch,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.update_resource(project_id, resource_id, data))


@router.post("/resources/{resource_id}/disable", description=NOTICE)
def disable_resource(
    project_id: str, resource_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.disable_resource(project_id, resource_id))


@router.post("/resources/{resource_id}/repair", description=NOTICE)
def repair_resource(
    project_id: str, resource_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.repair_resource(project_id, resource_id))


@router.post("/resources/{resource_id}/normalize", description=NOTICE)
def normalize_resource(
    project_id: str, resource_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.normalize_resource(project_id, resource_id))


@router.post("/resources/{resource_id}/scrap", description=NOTICE)
def scrap_resource(
    project_id: str, resource_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.scrap_resource(project_id, resource_id))


@router.delete("/resources/{resource_id}", description=NOTICE)
def delete_resource(
    project_id: str, resource_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    repo.delete_resource(project_id, resource_id)
    return result(None)


# ---------------- 临建设施 ----------------
@router.get("/facilities", description=NOTICE)
def list_facilities(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    type_filter: Annotated[str | None, Query(alias="type")] = None,
    location: str | None = None,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    search: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    page: Annotated[int, Query(ge=1)] = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        request,
        repo.list_facilities(
            project_id, type=type_filter, location=location, status=status_filter, search=search
        ),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/facilities", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_facility(
    project_id: str, request: Request, data: FacilityInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_facility(project_id, data))


@router.get("/facilities/{facility_id}", description=NOTICE)
def get_facility(
    project_id: str, facility_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.get_facility(project_id, facility_id))


@router.patch("/facilities/{facility_id}", description=NOTICE)
def update_facility(
    project_id: str,
    facility_id: str,
    request: Request,
    data: FacilityPatch,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.update_facility(project_id, facility_id, data))


@router.post("/facilities/{facility_id}/status", description=NOTICE)
def change_facility_status(
    project_id: str,
    facility_id: str,
    request: Request,
    data: FacilityStatusChangeInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.change_facility_status(project_id, facility_id, data))


@router.get("/facilities/{facility_id}/history", description=NOTICE)
def facility_history(
    project_id: str, facility_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(
        [event.model_dump(mode="json") for event in repo.facility_history(project_id, facility_id)]
    )


@router.delete("/facilities/{facility_id}", description=NOTICE)
def delete_facility(
    project_id: str, facility_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    repo.delete_facility(project_id, facility_id)
    return result(None)


# ---------------- 服务申请 ----------------
@router.get("/requests", description=NOTICE)
def list_requests(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    type_filter: Annotated[str | None, Query(alias="type")] = None,
    urgency: str | None = None,
    search: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    page: Annotated[int, Query(ge=1)] = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        request,
        repo.list_requests(
            project_id, status=status_filter, type=type_filter, urgency=urgency, search=search
        ),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/requests", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_request(
    project_id: str, request: Request, data: ServiceRequestInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_request(project_id, data))


@router.get("/requests/{request_id}", description=NOTICE)
def get_request(
    project_id: str, request_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.get_request(project_id, request_id))


@router.patch("/requests/{request_id}", description=NOTICE)
def update_request(
    project_id: str,
    request_id: str,
    request: Request,
    data: ServiceRequestPatch,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.update_request(project_id, request_id, data))


@router.post("/requests/{request_id}/submit", description=NOTICE)
def submit_request(
    project_id: str, request_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.submit_request(project_id, request_id))


@router.post("/requests/{request_id}/withdraw", description=NOTICE)
def withdraw_request(
    project_id: str,
    request_id: str,
    request: Request,
    data: WithdrawInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.withdraw_request(project_id, request_id, data.reason))


# ---------------- 后勤任务 ----------------
@router.get("/tasks", description=NOTICE)
def list_tasks(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    assignee: str | None = None,
    department: str | None = None,
    overdue: bool | None = None,
    search: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    page: Annotated[int, Query(ge=1)] = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        request,
        repo.list_tasks(
            project_id,
            status=status_filter,
            assignee=assignee,
            department=department,
            overdue=overdue,
            search=search,
        ),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/tasks", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_task(
    project_id: str, request: Request, data: TaskDispatchInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_task(project_id, data))


@router.get("/tasks/{task_id}", description=NOTICE)
def get_task(
    project_id: str, task_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.get_task(project_id, task_id))


@router.post("/tasks/{task_id}/start", description=NOTICE)
def start_task(
    project_id: str,
    task_id: str,
    request: Request,
    data: TaskNoteInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.start_task(project_id, task_id, data))


@router.post("/tasks/{task_id}/complete", description=NOTICE)
def complete_task(
    project_id: str,
    task_id: str,
    request: Request,
    data: TaskNoteInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.complete_task(project_id, task_id, data))


@router.post("/tasks/{task_id}/accept", description=NOTICE)
def accept_task(
    project_id: str,
    task_id: str,
    request: Request,
    data: TaskNoteInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.accept_task(project_id, task_id, data))


@router.post("/tasks/{task_id}/return", description=NOTICE)
def return_task(
    project_id: str,
    task_id: str,
    request: Request,
    data: TaskReasonInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.return_task(project_id, task_id, data))


@router.post("/tasks/{task_id}/cancel", description=NOTICE)
def cancel_task(
    project_id: str,
    task_id: str,
    request: Request,
    data: TaskReasonInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.cancel_task(project_id, task_id, data))


# ---------------- 维修维护 ----------------
@router.get("/maintenances", description=NOTICE)
def list_maintenances(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    facility_id: str | None = None,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    search: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    page: Annotated[int, Query(ge=1)] = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        request,
        repo.list_maintenances(
            project_id, facility_id=facility_id, status=status_filter, search=search
        ),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/maintenances", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_maintenance(
    project_id: str, request: Request, data: MaintenanceInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_maintenance(project_id, data))


@router.get("/maintenances/{maintenance_id}", description=NOTICE)
def get_maintenance(
    project_id: str, maintenance_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.get_maintenance(project_id, maintenance_id))


@router.post("/maintenances/{maintenance_id}/dispatch", description=NOTICE)
def dispatch_maintenance(
    project_id: str,
    maintenance_id: str,
    request: Request,
    data: MaintenanceDispatchInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.dispatch_maintenance(project_id, maintenance_id, data))


@router.post("/maintenances/{maintenance_id}/start", description=NOTICE)
def start_maintenance(
    project_id: str,
    maintenance_id: str,
    request: Request,
    data: TaskNoteInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.start_maintenance(project_id, maintenance_id, data))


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


@router.post("/maintenances/{maintenance_id}/accept", description=NOTICE)
def accept_maintenance(
    project_id: str,
    maintenance_id: str,
    request: Request,
    data: MaintenanceAcceptInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.accept_maintenance(project_id, maintenance_id, data))


# ---------------- 巡检 ----------------
@router.get("/inspections", description=NOTICE)
def list_inspections(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    facility_id: str | None = None,
    area: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    page: Annotated[int, Query(ge=1)] = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        request,
        repo.list_inspections(project_id, status=status_filter, facility_id=facility_id, area=area),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/inspections", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_inspection(
    project_id: str, request: Request, data: InspectionInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_inspection(project_id, data))


@router.get("/inspections/{inspection_id}", description=NOTICE)
def get_inspection(
    project_id: str, inspection_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.get_inspection(project_id, inspection_id))


@router.patch("/inspections/{inspection_id}", description=NOTICE)
def update_inspection(
    project_id: str,
    inspection_id: str,
    request: Request,
    data: InspectionPatch,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.update_inspection(project_id, inspection_id, data))


@router.post("/inspections/{inspection_id}/schedule", description=NOTICE)
def schedule_inspection(
    project_id: str, inspection_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.schedule_inspection(project_id, inspection_id))


@router.post("/inspections/{inspection_id}/complete", description=NOTICE)
def complete_inspection(
    project_id: str,
    inspection_id: str,
    request: Request,
    data: InspectionCompleteInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.complete_inspection(project_id, inspection_id, data))


@router.post(
    "/inspections/{inspection_id}/convert-maintenance",
    status_code=status.HTTP_201_CREATED,
    description=NOTICE,
)
def convert_inspection(
    project_id: str,
    inspection_id: str,
    request: Request,
    data: InspectionConvertInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.convert_inspection_maintenance(project_id, inspection_id, data))


# ---------------- 后勤费用 ----------------
@router.get("/expenses", description=NOTICE)
def list_expenses(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    month: str | None = None,
    category: str | None = None,
    facility_id: str | None = None,
    department: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    page: Annotated[int, Query(ge=1)] = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        request,
        repo.list_expenses(
            project_id,
            month=month,
            category=category,
            facility_id=facility_id,
            department=department,
        ),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.get("/expenses/summary", description=NOTICE)
def expense_summary(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    month: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.expense_summary(project_id, month=month))


@router.post("/expenses", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_expense(
    project_id: str, request: Request, data: ExpenseInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_expense(project_id, data))


@router.get("/expenses/{expense_id}", description=NOTICE)
def get_expense(
    project_id: str, expense_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.get_expense(project_id, expense_id))


@router.patch("/expenses/{expense_id}", description=NOTICE)
def update_expense(
    project_id: str,
    expense_id: str,
    request: Request,
    data: ExpensePatch,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.update_expense(project_id, expense_id, data))


@router.post("/expenses/{expense_id}/confirm", description=NOTICE)
def confirm_expense(
    project_id: str, expense_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.confirm_expense(project_id, expense_id))


@router.post(
    "/expenses/{expense_id}/adjust",
    status_code=status.HTTP_201_CREATED,
    description=NOTICE,
)
def adjust_expense(
    project_id: str,
    expense_id: str,
    request: Request,
    data: ExpenseAdjustInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.adjust_expense(project_id, expense_id, data))


# ---------------- 服务评价 ----------------
@router.get("/evaluations", description=NOTICE)
def list_evaluations(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    page: Annotated[int, Query(ge=1)] = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(request, repo.list_evaluations(project_id), limit=limit, page=page, cursor=cursor)


@router.get("/evaluations/summary", description=NOTICE)
def evaluation_summary(project_id: str, request: Request, repo: RepositoryDep) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.evaluation_summary(project_id))


@router.post("/evaluations", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_evaluation(
    project_id: str, request: Request, data: EvaluationInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_evaluation(project_id, data))
