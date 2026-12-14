"""Unauthenticated demo endpoints. Runtime-only data; never use for real project access."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, status

from app.core.exceptions import BusinessRuleError
from app.core.responses import PageInfo, build_envelope
from app.modules.projects import (
    MemberInput,
    MemberPatch,
    ProjectInput,
    ProjectPatch,
    ProjectRepository,
)

NOTICE = "DEMO ONLY: no authentication or permissions; data is runtime-only and lost on restart."
router = APIRouter(prefix="/projects", tags=["demo projects"])


def repository(request: Request) -> ProjectRepository:
    return request.app.state.project_repository


RepositoryDep = Annotated[ProjectRepository, Depends(repository)]


def result(data: Any, page: PageInfo | None = None) -> dict[str, Any]:
    body = build_envelope(data, page=page)
    body["notice"] = NOTICE
    return body


def paginate(items: list[Any], limit: int, page: int, cursor: str | None) -> dict[str, Any]:
    if cursor is not None:
        try:
            offset = int(cursor)
            if offset < 0 or str(offset) != cursor:
                raise ValueError
        except ValueError as exc:
            raise BusinessRuleError("无效分页游标") from exc
    else:
        offset = (page - 1) * limit
    total = len(items)
    chunk = items[offset:offset + limit]
    next_offset = offset + len(chunk)
    return result(
        chunk,
        PageInfo(
            limit=limit, has_more=next_offset < total,
            next_cursor=str(next_offset) if next_offset < total else None,
            page=offset // limit + 1 if cursor is not None else page,
            total=total, total_pages=(total + limit - 1) // limit,
        ),
    )


@router.post("", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_project(data: ProjectInput, repo: RepositoryDep) -> dict[str, Any]:
    return result(repo.create(data))


@router.get("", description=NOTICE)
def list_projects(
    repo: RepositoryDep,
    search: str | None = None,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    page: Annotated[int, Query(ge=1)] = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    return paginate(repo.search(search, status_filter), limit, page, cursor)


@router.get("/{project_id}", description=NOTICE)
def get_project(project_id: str, repo: RepositoryDep) -> dict[str, Any]:
    return result(repo.get(project_id))


@router.patch("/{project_id}", description=NOTICE)
def update_project(
    project_id: str, data: ProjectPatch, repo: RepositoryDep,
) -> dict[str, Any]:
    return result(repo.update(project_id, data))


@router.delete("/{project_id}", description=NOTICE)
def delete_project(project_id: str, repo: RepositoryDep) -> dict[str, Any]:
    repo.delete(project_id)
    return result({"deleted": True})


@router.get("/{project_id}/members", description=NOTICE)
def list_members(
    project_id: str, repo: RepositoryDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    page: Annotated[int, Query(ge=1)] = 1,
    cursor: str | None = None,
    search: str | None = None,
) -> dict[str, Any]:
    return paginate(repo.list_members(project_id, search), limit, page, cursor)


@router.post("/{project_id}/members", status_code=status.HTTP_201_CREATED, description=NOTICE)
def add_member(
    project_id: str, data: MemberInput, repo: RepositoryDep,
) -> dict[str, Any]:
    return result(repo.add_member(project_id, data))


@router.patch("/{project_id}/members/{member_id}", description=NOTICE)
def update_member(
    project_id: str, member_id: str, data: MemberPatch, repo: RepositoryDep,
) -> dict[str, Any]:
    return result(repo.update_member(project_id, member_id, data))


@router.delete("/{project_id}/members/{member_id}", description=NOTICE)
def remove_member(
    project_id: str, member_id: str, repo: RepositoryDep,
) -> dict[str, Any]:
    repo.remove_member(project_id, member_id)
    return result({"deleted": True})
