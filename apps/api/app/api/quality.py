"""工程质量管理 HTTP 接口；运行时内存数据，无鉴权与持久化。"""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel, Field

from app.api.projects import paginate, result
from app.api.projects import repository as projects_repository
from app.core.exceptions import NotFoundError
from app.modules.quality import (
    AcceptanceInput,
    CheckInput,
    IssueInput,
    IssuePatch,
    LotInput,
    LotPatch,
    MaterialCheckConvertInput,
    MaterialCheckInput,
    MaterialCheckPatch,
    MaterialCheckResultInput,
    QualityRepository,
    RectificationInput,
    RectificationReturnInput,
    RectificationSubmitInput,
    ReviewInput,
    StandardInput,
    StandardPatch,
    StandardVersionInput,
    StatusActionInput,
)

NOTICE = (
    "DEMO ONLY: no authentication or permissions; quality data is runtime-only, "
    "stored in process memory and lost on restart; no database is used."
)


class LotStatusActionInput(StatusActionInput):
    """检验批状态操作：submit / start_inspection / submit_for_acceptance / accept / reject。"""

    action: str = Field(min_length=1, max_length=50)


class LinkSiteLogsInput(BaseModel):
    """质量问题/整改过程关联施工日志。"""

    log_ids: list[str] = Field(default_factory=list)


router = APIRouter(prefix="/projects/{project_id}/quality", tags=["quality"])


def repository(request: Request) -> QualityRepository:
    return request.app.state.quality_repository


RepositoryDep = Annotated[QualityRepository, Depends(repository)]
Limit = Annotated[int, Query(ge=1, le=100)]
Page = Annotated[int, Query(ge=1)]


def _ensure_project(request: Request, project_id: str) -> None:
    if projects_repository(request).get(project_id) is None:
        raise NotFoundError("项目不存在")


def _page(items: list[Any], *, limit: int, page: int, cursor: str | None) -> dict[str, Any]:
    return paginate(items, limit=limit, page=page, cursor=cursor)


# ---------------- 总览与统计 ----------------
@router.get("/overview", description=NOTICE)
def overview(project_id: str, request: Request, repo: RepositoryDep) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.overview(project_id))


@router.get("/statistics", description=NOTICE)
def statistics(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    month: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.statistics(project_id, month=month))


@router.get("/archive", description=NOTICE)
def archive(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    entity: str | None = None,
    start: date | None = None,
    end: date | None = None,
    search: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        repo.archive(project_id, entity=entity, start=start, end=end, search=search),
        limit=limit,
        page=page,
        cursor=cursor,
    )


# ---------------- 质量标准 ----------------
@router.get("/standards", description=NOTICE)
def list_standards(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    specialty: str | None = None,
    subdivision: str | None = None,
    subitem: str | None = None,
    search: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        repo.list_standards(
            project_id,
            status=status_filter,
            specialty=specialty,
            subdivision=subdivision,
            subitem=subitem,
            search=search,
        ),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/standards", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_standard(
    project_id: str, request: Request, data: StandardInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_standard(project_id, data))


@router.get("/standards/{standard_id}", description=NOTICE)
def get_standard(
    project_id: str, standard_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.get_standard(project_id, standard_id))


@router.patch("/standards/{standard_id}", description=NOTICE)
def update_standard(
    project_id: str,
    standard_id: str,
    request: Request,
    data: StandardPatch,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.update_standard(project_id, standard_id, data))


@router.post("/standards/{standard_id}/disable", description=NOTICE)
def disable_standard(
    project_id: str, standard_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.disable_standard(project_id, standard_id))


@router.post("/standards/{standard_id}/versions", description=NOTICE)
def new_standard_version(
    project_id: str,
    standard_id: str,
    request: Request,
    data: StandardVersionInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.new_standard_version(project_id, standard_id, data))


# ---------------- 检验批 ----------------
@router.get("/lots", description=NOTICE)
def list_lots(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    specialty: str | None = None,
    wbs_task_id: str | None = None,
    location: str | None = None,
    search: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        repo.list_lots(
            project_id,
            status=status_filter,
            specialty=specialty,
            wbs_task_id=wbs_task_id,
            location=location,
            search=search,
        ),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/lots", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_lot(
    project_id: str, request: Request, data: LotInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_lot(project_id, data))


@router.get("/lots/{lot_id}", description=NOTICE)
def get_lot(project_id: str, lot_id: str, request: Request, repo: RepositoryDep) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.get_lot(project_id, lot_id))


@router.patch("/lots/{lot_id}", description=NOTICE)
def update_lot(
    project_id: str, lot_id: str, request: Request, data: LotPatch, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.update_lot(project_id, lot_id, data))


@router.post("/lots/{lot_id}/status", description=NOTICE)
def change_lot_status(
    project_id: str,
    lot_id: str,
    request: Request,
    data: LotStatusActionInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(
        repo.change_lot_status(
            project_id,
            lot_id,
            data.action,
            StatusActionInput(operator=data.operator, note=data.note),
        )
    )


@router.delete("/lots/{lot_id}", description=NOTICE)
def delete_lot(
    project_id: str, lot_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    repo.delete_lot(project_id, lot_id)
    return result(None)


# ---------------- 质量检查 ----------------
@router.get("/checks", description=NOTICE)
def list_checks(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    lot_id: str | None = None,
    type_filter: Annotated[str | None, Query(alias="type")] = None,
    result_filter: Annotated[str | None, Query(alias="result")] = None,
    search: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        repo.list_checks(
            project_id, lot_id=lot_id, type=type_filter, result=result_filter, search=search
        ),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/checks", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_check(
    project_id: str, request: Request, data: CheckInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_check(project_id, data))


@router.get("/checks/{check_id}", description=NOTICE)
def get_check(
    project_id: str, check_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.get_check(project_id, check_id))


# ---------------- 质量问题 ----------------
@router.get("/issues", description=NOTICE)
def list_issues(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    severity: str | None = None,
    type_filter: Annotated[str | None, Query(alias="type")] = None,
    lot_id: str | None = None,
    wbs_task_id: str | None = None,
    responsible_unit: str | None = None,
    search: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        repo.list_issues(
            project_id,
            status=status_filter,
            severity=severity,
            type=type_filter,
            lot_id=lot_id,
            wbs_task_id=wbs_task_id,
            responsible_unit=responsible_unit,
            search=search,
        ),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/issues", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_issue(
    project_id: str, request: Request, data: IssueInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_issue(project_id, data))


@router.get("/issues/{issue_id}", description=NOTICE)
def get_issue(
    project_id: str, issue_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.get_issue(project_id, issue_id))


@router.patch("/issues/{issue_id}", description=NOTICE)
def update_issue(
    project_id: str, issue_id: str, request: Request, data: IssuePatch, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.update_issue(project_id, issue_id, data))


@router.delete("/issues/{issue_id}", description=NOTICE)
def delete_issue(
    project_id: str, issue_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    repo.delete_issue(project_id, issue_id)
    return result(None)


@router.post("/issues/{issue_id}/escalate", description=NOTICE)
def escalate_issue(
    project_id: str,
    issue_id: str,
    request: Request,
    data: StatusActionInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.escalate_issue(project_id, issue_id, data))


@router.get("/issues/{issue_id}/timeline", description=NOTICE)
def issue_timeline(
    project_id: str, issue_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.issue_timeline(project_id, issue_id))


@router.post(
    "/issues/{issue_id}/rectifications",
    status_code=status.HTTP_201_CREATED,
    description=NOTICE,
)
def create_rectification(
    project_id: str,
    issue_id: str,
    request: Request,
    data: RectificationInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_rectification(project_id, issue_id, data))


@router.post("/issues/{issue_id}/reviews", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_review(
    project_id: str,
    issue_id: str,
    request: Request,
    data: ReviewInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_review(project_id, issue_id, data))


# ---------------- 整改 ----------------
@router.get("/rectifications", description=NOTICE)
def list_rectifications(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    issue_id: str | None = None,
    overdue: bool | None = None,
    responsible_unit: str | None = None,
    search: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        repo.list_rectifications(
            project_id,
            status=status_filter,
            issue_id=issue_id,
            overdue=overdue,
            responsible_unit=responsible_unit,
            search=search,
        ),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/rectifications/mark-overdue", description=NOTICE)
def mark_overdue(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    as_of: datetime | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.mark_overdue(project_id, as_of=as_of))


@router.get("/rectifications/{rectification_id}", description=NOTICE)
def get_rectification(
    project_id: str, rectification_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.get_rectification(project_id, rectification_id))


@router.post("/rectifications/{rectification_id}/submit", description=NOTICE)
def submit_rectification(
    project_id: str,
    rectification_id: str,
    request: Request,
    data: RectificationSubmitInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.submit_rectification(project_id, rectification_id, data))


@router.post("/rectifications/{rectification_id}/return", description=NOTICE)
def return_rectification(
    project_id: str,
    rectification_id: str,
    request: Request,
    data: RectificationReturnInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.return_rectification(project_id, rectification_id, data))


# ---------------- 质量问题/整改关联施工日志（只读边界） ----------------
@router.post("/issues/{issue_id}/site-logs", description=NOTICE)
def link_issue_site_logs(
    project_id: str,
    issue_id: str,
    request: Request,
    data: LinkSiteLogsInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.link_site_logs(project_id, issue_id, data.log_ids))


@router.delete("/issues/{issue_id}/site-logs/{log_id}", description=NOTICE)
def unlink_issue_site_log(
    project_id: str,
    issue_id: str,
    log_id: str,
    request: Request,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.unlink_site_log(project_id, issue_id, log_id))


@router.post("/rectifications/{rectification_id}/site-logs", description=NOTICE)
def link_rectification_site_logs(
    project_id: str,
    rectification_id: str,
    request: Request,
    data: LinkSiteLogsInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.link_rectification_site_logs(project_id, rectification_id, data.log_ids))


@router.delete("/rectifications/{rectification_id}/site-logs/{log_id}", description=NOTICE)
def unlink_rectification_site_log(
    project_id: str,
    rectification_id: str,
    log_id: str,
    request: Request,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.unlink_rectification_site_log(project_id, rectification_id, log_id))


# ---------------- 复查 ----------------
@router.get("/reviews", description=NOTICE)
def list_reviews(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    issue_id: str | None = None,
    result_filter: Annotated[str | None, Query(alias="result")] = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        repo.list_reviews(project_id, issue_id=issue_id, result=result_filter),
        limit=limit,
        page=page,
        cursor=cursor,
    )


# ---------------- 材料质量检查 ----------------
@router.get("/material-checks", description=NOTICE)
def list_material_checks(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    material_id: str | None = None,
    search: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        repo.list_material_checks(
            project_id, status=status_filter, material_id=material_id, search=search
        ),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/material-checks", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_material_check(
    project_id: str, request: Request, data: MaterialCheckInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_material_check(project_id, data))


@router.get("/material-checks/{check_id}", description=NOTICE)
def get_material_check(
    project_id: str, check_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.get_material_check(project_id, check_id))


@router.patch("/material-checks/{check_id}", description=NOTICE)
def update_material_check(
    project_id: str,
    check_id: str,
    request: Request,
    data: MaterialCheckPatch,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.update_material_check(project_id, check_id, data))


@router.post("/material-checks/{check_id}/result", description=NOTICE)
def record_material_result(
    project_id: str,
    check_id: str,
    request: Request,
    data: MaterialCheckResultInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.record_material_result(project_id, check_id, data))


@router.post(
    "/material-checks/{check_id}/convert",
    status_code=status.HTTP_201_CREATED,
    description=NOTICE,
)
def convert_material_check(
    project_id: str,
    check_id: str,
    request: Request,
    data: MaterialCheckConvertInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.convert_material_check(project_id, check_id, data))


# ---------------- 工程质量验收 ----------------
@router.get("/acceptances", description=NOTICE)
def list_acceptances(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    level: str | None = None,
    result_filter: Annotated[str | None, Query(alias="result")] = None,
    search: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        repo.list_acceptances(project_id, level=level, result=result_filter, search=search),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/acceptances", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_acceptance(
    project_id: str, request: Request, data: AcceptanceInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_acceptance(project_id, data))


@router.get("/acceptances/{acceptance_id}", description=NOTICE)
def get_acceptance(
    project_id: str, acceptance_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.get_acceptance(project_id, acceptance_id))
