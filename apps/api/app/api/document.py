"""工程资料与档案管理 HTTP API：/api/v1/projects/{project_id}/documents。

仅演示用途：无鉴权/权限，数据在进程内存中，重启即丢失，不连接数据库。
文件版本真实字节经存储抽象持久化；本模块只记录元数据，不伪造上传成功。
归档完整率与检查结果仅为内部管理指标，不宣称法定档案验收；收发文为内部登记。
"""

from __future__ import annotations

import base64
import binascii
import hashlib
from datetime import date
from typing import Annotated, Any
from urllib.parse import quote
from uuid import uuid4

from fastapi import APIRouter, Depends, Query, Request, Response, status

from app.api.projects import paginate, result
from app.api.projects import repository as projects_repository
from app.core.exceptions import BusinessRuleError, NotFoundError
from app.modules.document import (
    ArchiveInput,
    BorrowInput,
    CategoryInput,
    CategoryPatch,
    DirectoryInput,
    DirectoryPatch,
    DocumentInput,
    DocumentPatch,
    DocumentRepository,
    DocumentSearchInput,
    IncomingInput,
    OperationInput,
    OutgoingInput,
    TransferInput,
    UploadInput,
    VersionInput,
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


# ---------------- 收文 ----------------


@router.get("/incoming", description=NOTICE)
def list_incoming(project_id: str, request: Request, repo: RepositoryDep) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.list_incoming(project_id))


@router.post("/incoming", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_incoming(
    project_id: str, request: Request, repo: RepositoryDep, data: IncomingInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_incoming(project_id, data))


@router.post("/incoming/{incoming_id}/receive", description=NOTICE)
def receive_incoming(
    project_id: str,
    incoming_id: str,
    request: Request,
    repo: RepositoryDep,
    data: OperationInput,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.receive_incoming(project_id, incoming_id, data))


# ---------------- 发文 ----------------


@router.get("/outgoing", description=NOTICE)
def list_outgoing(project_id: str, request: Request, repo: RepositoryDep) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.list_outgoing(project_id))


@router.post("/outgoing", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_outgoing(
    project_id: str, request: Request, repo: RepositoryDep, data: OutgoingInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_outgoing(project_id, data))


@router.post("/outgoing/{outgoing_id}/issue", description=NOTICE)
def issue_outgoing(
    project_id: str,
    outgoing_id: str,
    request: Request,
    repo: RepositoryDep,
    data: OperationInput,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.issue_outgoing(project_id, outgoing_id, data))


@router.post("/outgoing/{outgoing_id}/acknowledge", description=NOTICE)
def acknowledge_outgoing(
    project_id: str,
    outgoing_id: str,
    request: Request,
    repo: RepositoryDep,
    data: OperationInput,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.acknowledge_outgoing(project_id, outgoing_id, data))


# ---------------- 借阅 ----------------


@router.get("/borrows", description=NOTICE)
def list_borrows(project_id: str, request: Request, repo: RepositoryDep) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.list_borrows(project_id))


@router.post("/borrows", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_borrow(
    project_id: str, request: Request, repo: RepositoryDep, data: BorrowInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_borrow(project_id, data))


@router.post("/borrows/{borrow_id}/approve", description=NOTICE)
def approve_borrow(
    project_id: str, borrow_id: str, request: Request, repo: RepositoryDep, data: OperationInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.approve_borrow(project_id, borrow_id, data))


@router.post("/borrows/{borrow_id}/reject", description=NOTICE)
def reject_borrow(
    project_id: str, borrow_id: str, request: Request, repo: RepositoryDep, data: OperationInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.reject_borrow(project_id, borrow_id, data))


@router.post("/borrows/{borrow_id}/lend", description=NOTICE)
def lend_borrow(
    project_id: str, borrow_id: str, request: Request, repo: RepositoryDep, data: OperationInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.lend_borrow(project_id, borrow_id, data))


@router.post("/borrows/{borrow_id}/return", description=NOTICE)
def return_borrow(
    project_id: str, borrow_id: str, request: Request, repo: RepositoryDep, data: OperationInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.return_borrow(project_id, borrow_id, data))


# ---------------- 归档 ----------------


@router.get("/archives", description=NOTICE)
def list_archives(project_id: str, request: Request, repo: RepositoryDep) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.list_archives(project_id))


@router.get("/archives/completeness", description=NOTICE)
def archive_completeness(
    project_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    """归档完整率：仅内部管理指标，不代表法定档案验收。"""
    _ensure_project(request, project_id)
    return result(repo.archive_completeness(project_id))


@router.get("/archives/{archive_id}", description=NOTICE)
def get_archive(
    project_id: str, archive_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.get_archive(project_id, archive_id))


@router.post("/{document_id}/archive-check", description=NOTICE)
def check_archive(
    project_id: str, document_id: str, request: Request, repo: RepositoryDep, data: ArchiveInput
) -> dict[str, Any]:
    """完整性检查；全部通过时同一原子操作内完成归档与锁定。"""
    _ensure_project(request, project_id)
    return result(repo.check_archive(project_id, document_id, data))


# ---------------- 移交 ----------------


@router.get("/transfers", description=NOTICE)
def list_transfers(project_id: str, request: Request, repo: RepositoryDep) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.list_transfers(project_id))


@router.post("/transfers", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_transfer(
    project_id: str, request: Request, repo: RepositoryDep, data: TransferInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_transfer(project_id, data))


@router.post("/transfers/{transfer_id}/hand-over", description=NOTICE)
def hand_over_transfer(
    project_id: str,
    transfer_id: str,
    request: Request,
    repo: RepositoryDep,
    data: OperationInput,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.hand_over_transfer(project_id, transfer_id, data))


@router.post("/transfers/{transfer_id}/receive", description=NOTICE)
def receive_transfer(
    project_id: str,
    transfer_id: str,
    request: Request,
    repo: RepositoryDep,
    data: OperationInput,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.receive_transfer(project_id, transfer_id, data))


# ---------------- 检索 / 统计 / 预警 / 跨模块关联 ----------------


@router.post("/search", description=NOTICE)
def search_documents(
    project_id: str, request: Request, repo: RepositoryDep, data: DocumentSearchInput
) -> dict[str, Any]:
    """检索条件放在请求体，避免长条件拼进 URL；无分页参数时一次返回全部匹配项。"""
    _ensure_project(request, project_id)
    return result(repo.search_documents(project_id, data))


@router.get("/statistics", description=NOTICE)
def statistics(project_id: str, request: Request, repo: RepositoryDep) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.statistics(project_id))


@router.get("/warnings", description=NOTICE)
def warnings(project_id: str, request: Request, repo: RepositoryDep) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.warnings(project_id))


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


@router.get("/{document_id}/links", description=NOTICE)
def document_links(
    project_id: str, document_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.document_links(project_id, document_id))


@router.get("/{document_id}/site-log", description=NOTICE)
def document_site_log(
    project_id: str, document_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.document_site_log(project_id, document_id))


@router.get("/{document_id}/change-records", description=NOTICE)
def document_change_records(
    project_id: str, document_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    """关联工程变更：按工程变更附件中的 document_id 精确反向查询，不推断关联。"""
    _ensure_project(request, project_id)
    return result(repo.document_change_records(project_id, document_id))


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


# ---------------- 文件版本 ----------------


@router.post("/files/upload", status_code=status.HTTP_201_CREATED, description=NOTICE)
async def upload_file(
    project_id: str, request: Request, repo: RepositoryDep, data: UploadInput
) -> dict[str, Any]:
    """附件上传：真实字节写入存储抽象，返回服务端生成的存储键与哈希。

    上传本身不登记版本；只有真实落盘后才能通过新增版本接口引用该存储键。
    """
    _ensure_project(request, project_id)
    try:
        raw = base64.b64decode(data.content_base64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise BusinessRuleError("文件内容不是合法的 base64 编码") from exc
    if not raw:
        raise BusinessRuleError("上传文件内容为空")
    name = data.name.replace("\\", "/").split("/")[-1].strip() or "attachment"
    storage = request.app.state.storage
    storage_key = await storage.save(f"documents/{project_id}/{uuid4().hex}/{name}", raw)
    # 回读确认对象确实存在，避免把失败的写入当成成功。
    if not await storage.exists(storage_key):
        raise BusinessRuleError("附件保存失败，请重试")
    return result(
        {
            "file": {
                "name": name,
                "size": len(raw),
                "content_type": data.content_type,
                "storage_key": storage_key,
                "sha256": hashlib.sha256(raw).hexdigest(),
                "status": "stored",
            },
            "note": data.note,
        }
    )


@router.get("/files/download", description=NOTICE)
async def download_file(project_id: str, request: Request, storage_key: str) -> Response:
    """按存储键下载附件字节；存储键必须属于当前项目的上传目录。"""
    _ensure_project(request, project_id)
    prefix = f"documents/{project_id}/"
    if not storage_key.startswith(prefix):
        raise BusinessRuleError("存储键不属于当前项目")
    storage = request.app.state.storage
    if not await storage.exists(storage_key):
        raise NotFoundError("附件不存在")
    raw = await storage.read(storage_key)
    filename = quote(storage_key.rsplit("/", 1)[-1])
    return Response(
        content=raw,
        media_type="application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{document_id}/versions", description=NOTICE)
def list_versions(
    project_id: str, document_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.list_versions(project_id, document_id))


@router.post("/{document_id}/versions", status_code=status.HTTP_201_CREATED, description=NOTICE)
def add_version(
    project_id: str, document_id: str, request: Request, repo: RepositoryDep, data: VersionInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.add_version(project_id, document_id, data))
