"""WBS 与施工进度端点：运行时内存数据，不构成持久化或正式授权能力。"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, status

from app.api.projects import NOTICE, paginate, result
from app.api.projects import repository as project_repository
from app.modules.projects import ProjectRepository
from app.modules.wbs import (
    ProgressInput,
    TaskInput,
    TaskPatch,
    TaskRepository,
)

router = APIRouter(prefix="/projects/{project_id}", tags=["demo progress"])


def repository(request: Request) -> TaskRepository:
    return request.app.state.task_repository


RepositoryDep = Annotated[TaskRepository, Depends(repository)]
ProjectRepositoryDep = Annotated[ProjectRepository, Depends(project_repository)]


def _ensure_project(project_id: str, projects: ProjectRepository) -> None:
    projects.get(project_id)


@router.get("/wbs", description=NOTICE)
def list_wbs(
    project_id: str,
    repo: RepositoryDep,
    projects: ProjectRepositoryDep,
    parent_id: str | None = Query(default=None, alias="parent_id"),
    roots_only: bool = False,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    page: Annotated[int, Query(ge=1)] = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    if parent_id is not None:
        tasks = repo.list_children(project_id, parent_id)
    else:
        tasks = repo.list_tasks(project_id)
        if roots_only:
            tasks = [t for t in tasks if t.parent_id is None]
    return paginate(tasks, limit, page, cursor)


@router.post("/wbs", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_task(
    project_id: str, data: TaskInput, repo: RepositoryDep, projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.create(project_id, data))


@router.get("/wbs/{task_id}", description=NOTICE)
def get_task(
    project_id: str, task_id: str, repo: RepositoryDep, projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.get(project_id, task_id))


@router.patch("/wbs/{task_id}", description=NOTICE)
def update_task(
    project_id: str, task_id: str, data: TaskPatch,
    repo: RepositoryDep, projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.update(project_id, task_id, data))


@router.delete("/wbs/{task_id}", description=NOTICE)
def delete_task(
    project_id: str, task_id: str, repo: RepositoryDep, projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    removed = repo.delete(project_id, task_id)
    return result({"deleted": True, "removed_tasks": removed})


@router.get("/wbs/{task_id}/children", description=NOTICE)
def list_children(
    project_id: str, task_id: str, repo: RepositoryDep, projects: ProjectRepositoryDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    page: Annotated[int, Query(ge=1)] = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return paginate(repo.list_children(project_id, task_id), limit, page, cursor)


@router.post("/wbs/{task_id}/progress", description=NOTICE)
def record_progress(
    project_id: str, task_id: str, data: ProgressInput,
    repo: RepositoryDep, projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.record_progress(project_id, task_id, data))


@router.post("/wbs/{task_id}/move", description=NOTICE)
def move_task(
    project_id: str, task_id: str, order_index: Annotated[int, Query(ge=0)],
    repo: RepositoryDep, projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.move(project_id, task_id, order_index))


@router.get("/progress", description=NOTICE)
def project_progress(
    project_id: str, repo: RepositoryDep, projects: ProjectRepositoryDep,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return result(repo.summary(project_id))


@router.get("/progress/history", description=NOTICE)
def progress_history(
    project_id: str, repo: RepositoryDep, projects: ProjectRepositoryDep,
    task_id: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    page: Annotated[int, Query(ge=1)] = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(project_id, projects)
    return paginate(repo.history(project_id, task_id), limit, page, cursor)
