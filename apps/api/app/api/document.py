"""工程资料与档案管理 HTTP API：/api/v1/projects/{project_id}/documents。

仅演示用途：无鉴权/权限，数据在进程内存中，重启即丢失，不连接数据库。
文件版本真实字节经存储抽象持久化；本模块只记录元数据，不伪造上传成功。
归档完整率与检查结果仅为内部管理指标，不宣称法定档案验收；收发文为内部登记。
"""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, status

from app.api.projects import paginate, result
from app.api.projects import repository as projects_repository
from app.core.exceptions import NotFoundError
from app.modules.document import (
    CategoryInput,
    CategoryPatch,
    DirectoryInput,
    DirectoryPatch,
    DocumentInput,
    DocumentPatch,
    DocumentRepository,
    OperationInput,
)

NOTICE = (
    "DEMO ONLY: no authentication or permissions; document data is runtime-only, "
    "stored in process memory and lost on restart; no database is used. "
    "File bytes are persisted via the storage abstraction; this module records only "
    "metadata and never fakes an upload. Archive completeness and check results are "
    "internal management metrics only, not statutory archive acceptance; incoming/outgoing "
    "registration is internal, not an official e-document system."
)

router = APIRouter(prefix="/projects/{project_id}/documents", tags=["documents"])


def repository(request: Request) -> DocumentRepository:
    return request.app.state.document_repository


RepositoryDep = Annotated[DocumentRepository, Depends(repository)]
Limit = Annotated[int, Query(ge=1, le=100)]
Page = Annotated[int, Query(ge=1)]


def _ensure_project(request: Request, project_id: str) -> None:
    if projects_repository(request).get(project_id) is None:
        raise NotFoundError("项目不存在")


def _page(items: list[Any], *, limit: int, page: int, cursor: str | None) -> dict[str, Any]:
    return paginate(items, limit=limit, page=page, cursor=cursor)


# ---------------- 资料分类 ----------------


@router.get("/categories", description=NOTICE)
def list_categories(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    keyword: str | None = None,
    limit: Limit = 100,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    items = repo.list_categories(project_id, status=status_filter, keyword=keyword)
    return _page(items, limit=limit, page=page, cursor=cursor)


@router.post("/categories", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_category(
    project_id: str, request: Request, repo: RepositoryDep, data: CategoryInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_category(project_id, data))


@router.patch("/categories/{category_id}", description=NOTICE)
def update_category(
    project_id: str,
    category_id: str,
    request: Request,
    repo: RepositoryDep,
    data: CategoryPatch,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.update_category(project_id, category_id, data))


@router.post("/categories/{category_id}/disable", description=NOTICE)
def disable_category(
    project_id: str,
    category_id: str,
    request: Request,
    repo: RepositoryDep,
    data: OperationInput,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.disable_category(project_id, category_id, data))


# ---------------- 资料目录 ----------------


@router.get("/directories", description=NOTICE)
def list_directories(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    category_id: str | None = None,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    keyword: str | None = None,
    limit: Limit = 100,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    items = repo.list_directories(
        project_id, category_id=category_id, status=status_filter, keyword=keyword
    )
    return _page(items, limit=limit, page=page, cursor=cursor)


@router.post("/directories", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_directory(
    project_id: str, request: Request, repo: RepositoryDep, data: DirectoryInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_directory(project_id, data))


@router.patch("/directories/{directory_id}", description=NOTICE)
def update_directory(
    project_id: str,
    directory_id: str,
    request: Request,
    repo: RepositoryDep,
    data: DirectoryPatch,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.update_directory(project_id, directory_id, data))


@router.post("/directories/{directory_id}/disable", description=NOTICE)
def disable_directory(
    project_id: str,
    directory_id: str,
    request: Request,
    repo: RepositoryDep,
    data: OperationInput,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.disable_directory(project_id, directory_id, data))


@router.delete("/directories/{directory_id}", description=NOTICE)
def delete_directory(
    project_id: str, directory_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.delete_directory(project_id, directory_id))


# ---------------- 资料档案 ----------------


@router.get("/events", description=NOTICE)
def events(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    document_id: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.events(project_id, document_id=document_id))


@router.get("", description=NOTICE)
def list_documents(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    category_id: str | None = None,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    keyword: str | None = None,
    responsible_dept: str | None = None,
    doc_date_from: date | None = None,
    doc_date_to: date | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    items = repo.list_documents(
        project_id,
        category_id=category_id,
        status=status_filter,
        keyword=keyword,
        responsible_dept=responsible_dept,
        doc_date_from=doc_date_from,
        doc_date_to=doc_date_to,
    )
    return _page(items, limit=limit, page=page, cursor=cursor)


@router.post("", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_document(
    project_id: str, request: Request, repo: RepositoryDep, data: DocumentInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_document(project_id, data))


@router.get("/{document_id}", description=NOTICE)
def get_document(
    project_id: str, document_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.get_document(project_id, document_id))


@router.patch("/{document_id}", description=NOTICE)
def update_document(
    project_id: str,
    document_id: str,
    request: Request,
    repo: RepositoryDep,
    data: DocumentPatch,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.update_document(project_id, document_id, data))


@router.post("/{document_id}/submit", description=NOTICE)
def submit_document(
    project_id: str, document_id: str, request: Request, repo: RepositoryDep, data: OperationInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.submit_document(project_id, document_id, data))


@router.post("/{document_id}/review", description=NOTICE)
def review_document(
    project_id: str, document_id: str, request: Request, repo: RepositoryDep, data: OperationInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.review_document(project_id, document_id, data))


@router.post("/{document_id}/approve", description=NOTICE)
def approve_document(
    project_id: str, document_id: str, request: Request, repo: RepositoryDep, data: OperationInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.approve_document(project_id, document_id, data))


@router.post("/{document_id}/reject", description=NOTICE)
def reject_document(
    project_id: str, document_id: str, request: Request, repo: RepositoryDep, data: OperationInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.reject_document(project_id, document_id, data))


@router.post("/{document_id}/void", description=NOTICE)
def void_document(
    project_id: str, document_id: str, request: Request, repo: RepositoryDep, data: OperationInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.void_document(project_id, document_id, data))


@router.post("/{document_id}/archive", description=NOTICE)
def archive_document(
    project_id: str, document_id: str, request: Request, repo: RepositoryDep, data: OperationInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.archive_document(project_id, document_id, data))
