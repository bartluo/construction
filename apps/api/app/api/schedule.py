"""施工计划与关键线路管理端点（InMemory 演示存储，不含认证与 RBAC）。"""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Request, status

from app.api.projects import paginate
from app.api.projects import repository as project_repository
from app.api.projects import result as envelope
from app.core.exceptions import NotFoundError
from app.core.responses import PageInfo
from app.modules.projects import ProjectRepository
from app.modules.schedule import (
    BaselineInput,
    ChangeInput,
    ChangeReviewInput,
    DependencyInput,
    DependencyPatch,
    MilestoneCompleteInput,
    MilestoneInput,
    MilestonePatch,
    OperationInput,
    PlanActionInput,
    PlanCopyInput,
    SchedulePlanInput,
    SchedulePlanPatch,
    ScheduleRepository,
    ScheduleTaskInput,
    ScheduleTaskPatch,
)

NOTICE = (
    "InMemory 演示存储：施工计划数据仅保存在进程内存中，服务重启后丢失；"
    "权限码仅用于前端展示，不代表真实 RBAC。"
)
router = APIRouter(prefix="/projects/{project_id}/schedule", tags=["demo schedule"])


def repository(request: Request) -> ScheduleRepository:
    return request.app.state.schedule_repository


RepositoryDep = Annotated[ScheduleRepository, Depends(repository)]
ProjectRepositoryDep = Annotated[ProjectRepository, Depends(project_repository)]

PlanStatusFilter = Literal[
    "draft", "pending_review", "approved", "rejected", "published", "archived"
]


def result(data: Any, page: PageInfo | None = None) -> dict[str, Any]:
    body = envelope(data, page=page)
    body["notice"] = NOTICE
    return body


def _ensure_project(project_id: str, projects: ProjectRepository) -> None:
    projects.get(project_id)


def _page(
    items: list[Any],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    page: Annotated[int, Query(ge=1)] = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    body = paginate(items, limit, page, cursor)
    body["notice"] = NOTICE
    return body


# ---------- 总览与统计 ----------
@router.get("/overview", description=NOTICE)
def overview(
    project_id: str, repo: RepositoryDep, projects: ProjectRepositoryDep
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.overview(project_id))


@router.get("/statistics", description=NOTICE)
def statistics(
    project_id: str, repo: RepositoryDep, projects: ProjectRepositoryDep
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.statistics(project_id))


@router.get("/warnings", description=NOTICE)
def warnings(
    project_id: str,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
    plan_id: str | None = None,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    if plan_id:
        return result(repo.warnings(project_id, plan_id))
    items = [
        warning
        for plan in repo.list_plans(project_id)
        for warning in repo.warnings(project_id, plan.id)
    ]
    return result(items)


@router.get("/events", description=NOTICE)
def events(
    project_id: str,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
    entity_id: str | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
    page: Annotated[int, Query(ge=1)] = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return _page(repo.events(project_id, entity_id), limit, page, cursor)


# ---------- 计划 ----------
@router.get("/plans", description=NOTICE)
def list_plans(
    project_id: str,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
    search: str | None = None,
    plan_status: Annotated[PlanStatusFilter | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    page: Annotated[int, Query(ge=1)] = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return _page(
        repo.list_plans(project_id, search=search, status=plan_status), limit, page, cursor
    )


@router.post("/plans", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_plan(
    project_id: str,
    data: SchedulePlanInput,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.create_plan(project_id, data))


@router.get("/plans/{plan_id}", description=NOTICE)
def get_plan(
    project_id: str, plan_id: str, repo: RepositoryDep, projects: ProjectRepositoryDep
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.get_plan(project_id, plan_id))


@router.patch("/plans/{plan_id}", description=NOTICE)
def update_plan(
    project_id: str,
    plan_id: str,
    data: SchedulePlanPatch,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.update_plan(project_id, plan_id, data))


@router.post("/plans/{plan_id}/copy", status_code=status.HTTP_201_CREATED, description=NOTICE)
def copy_plan(
    project_id: str,
    plan_id: str,
    data: PlanCopyInput,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.copy_plan(project_id, plan_id, data))


@router.post("/plans/{plan_id}/submit", description=NOTICE)
def submit_plan(
    project_id: str,
    plan_id: str,
    data: PlanActionInput,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.plan_action(project_id, plan_id, "submit", data))


@router.post("/plans/{plan_id}/review", description=NOTICE)
def review_plan(
    project_id: str,
    plan_id: str,
    data: PlanActionInput,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.plan_action(project_id, plan_id, "review", data))


@router.post("/plans/{plan_id}/publish", description=NOTICE)
def publish_plan(
    project_id: str,
    plan_id: str,
    data: PlanActionInput,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.plan_action(project_id, plan_id, "publish", data))


@router.post("/plans/{plan_id}/archive", description=NOTICE)
def archive_plan(
    project_id: str,
    plan_id: str,
    data: PlanActionInput,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.plan_action(project_id, plan_id, "archive", data))


@router.post("/plans/{plan_id}/revise", description=NOTICE)
def revise_plan(
    project_id: str,
    plan_id: str,
    data: PlanActionInput,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.plan_action(project_id, plan_id, "revise", data))


@router.get("/plans/{plan_id}/versions", description=NOTICE)
def plan_versions(
    project_id: str, plan_id: str, repo: RepositoryDep, projects: ProjectRepositoryDep
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return _page(repo.version_history(project_id, plan_id))


# ---------- 计划任务 ----------
@router.get("/plans/{plan_id}/tasks", description=NOTICE)
def list_tasks(
    project_id: str,
    plan_id: str,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
    search: str | None = None,
    status: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    page: Annotated[int, Query(ge=1)] = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    items = repo.list_tasks(project_id, plan_id)
    if search:
        term = search.casefold()
        items = [
            item
            for item in items
            if term in item.code.casefold()
            or term in item.name.casefold()
            or term in item.wbs_task_code.casefold()
        ]
    if status:
        items = [item for item in items if item.status == status]
    return _page(items, limit, page, cursor)


@router.post("/plans/{plan_id}/tasks", status_code=status.HTTP_201_CREATED, description=NOTICE)
def add_task(
    project_id: str,
    plan_id: str,
    data: ScheduleTaskInput,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.add_task(project_id, plan_id, data))


@router.patch("/plans/{plan_id}/tasks/{task_id}", description=NOTICE)
def update_task(
    project_id: str,
    plan_id: str,
    task_id: str,
    data: ScheduleTaskPatch,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.update_task(project_id, plan_id, task_id, data))


@router.delete("/plans/{plan_id}/tasks/{task_id}", description=NOTICE)
def remove_task(
    project_id: str,
    plan_id: str,
    task_id: str,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
    reason: str | None = None,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    repo.remove_task(project_id, plan_id, task_id, reason)
    return result({"deleted": True})


# ---------- 逻辑关系 ----------
@router.get("/plans/{plan_id}/relations", description=NOTICE)
def list_relations(
    project_id: str,
    plan_id: str,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    page: Annotated[int, Query(ge=1)] = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return _page(repo.list_relations(project_id, plan_id), limit, page, cursor)


@router.post(
    "/plans/{plan_id}/relations", status_code=status.HTTP_201_CREATED, description=NOTICE
)
def add_relation(
    project_id: str,
    plan_id: str,
    data: DependencyInput,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.add_relation(project_id, plan_id, data))


@router.patch("/plans/{plan_id}/relations/{relation_id}", description=NOTICE)
def update_relation(
    project_id: str,
    plan_id: str,
    relation_id: str,
    data: DependencyPatch,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.update_relation(project_id, plan_id, relation_id, data))


@router.delete("/plans/{plan_id}/relations/{relation_id}", description=NOTICE)
def remove_relation(
    project_id: str,
    plan_id: str,
    relation_id: str,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
    reason: str | None = None,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    repo.remove_relation(project_id, plan_id, relation_id, reason)
    return result({"deleted": True})


# ---------- 里程碑 ----------
@router.get("/plans/{plan_id}/milestones", description=NOTICE)
def list_milestones(
    project_id: str,
    plan_id: str,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
    status: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    page: Annotated[int, Query(ge=1)] = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    from datetime import UTC, datetime

    items = repo.list_milestones(project_id, plan_id)
    today = datetime.now(UTC).date()
    if status == "upcoming":
        items = [item for item in items if not item.is_completed]
    elif status == "completed":
        items = [item for item in items if item.is_completed]
    elif status == "overdue":
        items = [
            item for item in items if not item.is_completed and item.planned_date < today
        ]
    return _page(items, limit, page, cursor)


@router.post(
    "/plans/{plan_id}/milestones", status_code=status.HTTP_201_CREATED, description=NOTICE
)
def add_milestone(
    project_id: str,
    plan_id: str,
    data: MilestoneInput,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.add_milestone(project_id, plan_id, data))


@router.patch("/plans/{plan_id}/milestones/{milestone_id}", description=NOTICE)
def update_milestone(
    project_id: str,
    plan_id: str,
    milestone_id: str,
    data: MilestonePatch,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.update_milestone(project_id, plan_id, milestone_id, data))


@router.post("/plans/{plan_id}/milestones/{milestone_id}/complete", description=NOTICE)
def complete_milestone(
    project_id: str,
    plan_id: str,
    milestone_id: str,
    data: MilestoneCompleteInput,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.complete_milestone(project_id, plan_id, milestone_id, data))


# ---------- 基准、CPM 与偏差 ----------
@router.get("/plans/{plan_id}/baselines", description=NOTICE)
def list_baselines(
    project_id: str,
    plan_id: str,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    page: Annotated[int, Query(ge=1)] = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return _page(repo.list_baselines(project_id, plan_id), limit, page, cursor)


@router.post(
    "/plans/{plan_id}/baselines", status_code=status.HTTP_201_CREATED, description=NOTICE
)
def create_baseline(
    project_id: str,
    plan_id: str,
    data: BaselineInput,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.create_baseline(project_id, plan_id, data))


@router.get("/plans/{plan_id}/baselines/compare", description=NOTICE)
def compare_baseline_current(
    project_id: str,
    plan_id: str,
    baseline_id: str,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.compare_baselines(project_id, plan_id, baseline_id, None))


@router.get("/plans/{plan_id}/baselines/{baseline_id}/compare", description=NOTICE)
def compare_baseline_versions(
    project_id: str,
    plan_id: str,
    baseline_id: str,
    other_baseline_id: str,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(
        repo.compare_baselines(project_id, plan_id, baseline_id, other_baseline_id)
    )


@router.post("/plans/{plan_id}/cpm/calculate", description=NOTICE)
def calculate_cpm(
    project_id: str,
    plan_id: str,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.calculate(project_id, plan_id))


@router.get("/plans/{plan_id}/cpm", description=NOTICE)
def get_cpm(
    project_id: str, plan_id: str, repo: RepositoryDep, projects: ProjectRepositoryDep
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.cpm_result(project_id, plan_id))


@router.get("/plans/{plan_id}/variance", description=NOTICE)
def plan_variance(
    project_id: str,
    plan_id: str,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
    as_of: str | None = None,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    from datetime import date

    today = date.fromisoformat(as_of) if as_of else None
    return result(repo.variance(project_id, plan_id, today))


@router.get("/plans/{plan_id}/execution-deviation", description=NOTICE)
def plan_execution_deviation(
    project_id: str,
    plan_id: str,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
    as_of: Annotated[date | None, Query(description="分析基准日期，缺省为当前 UTC 日期")] = None,
) -> dict[str, Any]:
    """计划执行偏差分析（只读）：汇总与任务偏差均由后端真实任务数据计算。"""
    _ensure_project(project_id, projects)
    return result(repo.execution_deviation(project_id, plan_id, as_of))


@router.get("/plans/{plan_id}/tasks/{task_id}/execution-evidence", description=NOTICE)
def plan_task_execution_evidence(
    project_id: str,
    plan_id: str,
    task_id: str,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    """计划任务现场执行证据（只读）：按 WBS 任务关联查询施工日志，不修改任何原始数据。"""
    _ensure_project(project_id, projects)
    return result(repo.execution_evidence(project_id, plan_id, task_id))


@router.get("/plans/{plan_id}/warnings", description=NOTICE)
def plan_warnings(
    project_id: str, plan_id: str, repo: RepositoryDep, projects: ProjectRepositoryDep
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.warnings(project_id, plan_id))


# ---------- 变更 ----------
@router.get("/plans/{plan_id}/changes", description=NOTICE)
def list_changes(
    project_id: str,
    plan_id: str,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    page: Annotated[int, Query(ge=1)] = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return _page(repo.list_changes(project_id, plan_id), limit, page, cursor)


@router.post(
    "/plans/{plan_id}/changes", status_code=status.HTTP_201_CREATED, description=NOTICE
)
def add_change(
    project_id: str,
    plan_id: str,
    data: ChangeInput,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.add_change(project_id, plan_id, data))


@router.post("/plans/{plan_id}/changes/{change_id}/review", description=NOTICE)
def review_change(
    project_id: str,
    plan_id: str,
    change_id: str,
    data: ChangeReviewInput,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.review_change(project_id, plan_id, change_id, data))


@router.post("/plans/{plan_id}/changes/{change_id}/execute", description=NOTICE)
def execute_change(
    project_id: str,
    plan_id: str,
    change_id: str,
    data: OperationInput,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.execute_change(project_id, plan_id, change_id, data))


@router.get("/plans/{plan_id}/changes/{change_id}/impact", description=NOTICE)
def change_impact(
    project_id: str,
    plan_id: str,
    change_id: str,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    match = next(
        (item for item in repo.list_changes(project_id, plan_id) if item.id == change_id),
        None,
    )
    if match is None:
        raise NotFoundError("计划变更不存在")
    return result(
        {
            "change": match,
            "before": repo.cpm_result(project_id, plan_id),
            "after": (
                repo.cpm_result(project_id, match.new_plan_id)
                if match.new_plan_id
                else None
            ),
        }
    )


