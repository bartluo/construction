"""施工劳务与人员管理 HTTP 接口；运行时内存数据，无鉴权与持久化。"""

from __future__ import annotations

import re
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, status

from app.api.projects import paginate, result
from app.api.projects import repository as projects_repository
from app.core.exceptions import BusinessRuleError, NotFoundError
from app.modules.labor import (
    AttendanceCorrectionInput,
    AttendanceInput,
    CertificateInput,
    CertificatePatch,
    CertificateVerifyInput,
    CompanyInput,
    CompanyPatch,
    EntryAcceptInput,
    EntryInput,
    ExitAcceptInput,
    ExitInput,
    LaborRepository,
    LeaderChangeInput,
    LeaveApproveInput,
    LeaveInput,
    PersonDisableInput,
    PersonInput,
    PersonPatch,
    StatusActionInput,
    TeamAssignInput,
    TeamInput,
    TeamPatch,
    TrainingPlanInput,
    TrainingRecordInput,
    WageActionInput,
    WageCorrectionInput,
    WageInput,
    WagePatch,
)

NOTICE = (
    "DEMO ONLY: no authentication or permissions; labor data is runtime-only, "
    "stored in process memory and lost on restart; no database is used. "
    "ID/phone are masked; certificate verification is internal only; "
    "no real platform verification, attendance device or payment integration."
)

router = APIRouter(prefix="/projects/{project_id}/labor", tags=["labor"])


def repository(request: Request) -> LaborRepository:
    return request.app.state.labor_repository


RepositoryDep = Annotated[LaborRepository, Depends(repository)]
Limit = Annotated[int, Query(ge=1, le=100)]
Page = Annotated[int, Query(ge=1)]

_MONTH_PATTERN = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def _ensure_project(request: Request, project_id: str) -> None:
    if projects_repository(request).get(project_id) is None:
        raise NotFoundError("项目不存在")


def _page(items: list[Any], *, limit: int, page: int, cursor: str | None) -> dict[str, Any]:
    return paginate(items, limit=limit, page=page, cursor=cursor)


def _ensure_month(month: str | None) -> None:
    if month is not None and not _MONTH_PATTERN.match(month):
        raise BusinessRuleError("统计月份格式应为 YYYY-MM")


# ---------------- 总览与统计 ----------------
@router.get("/overview", description=NOTICE)
def overview(project_id: str, request: Request, repo: RepositoryDep) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.overview(project_id))


@router.get("/statistics", description=NOTICE)
def statistics(
    project_id: str, request: Request, repo: RepositoryDep, month: str | None = None
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    _ensure_month(month)
    return result(repo.statistics(project_id, month=month))


@router.get("/warnings", description=NOTICE)
def warnings(project_id: str, request: Request, repo: RepositoryDep) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.warnings(project_id))


@router.get("/archive/{person_id}", description=NOTICE)
def archive(
    project_id: str, person_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.archive(project_id, person_id))


# ---------------- 劳务公司 ----------------
@router.get("/companies", description=NOTICE)
def list_companies(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    keyword: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        repo.list_companies(project_id, status=status_filter, keyword=keyword),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/companies", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_company(
    project_id: str, request: Request, data: CompanyInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_company(project_id, data))


@router.get("/companies/{company_id}", description=NOTICE)
def get_company(
    project_id: str, company_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.get_company(project_id, company_id))


@router.patch("/companies/{company_id}", description=NOTICE)
def update_company(
    project_id: str,
    company_id: str,
    request: Request,
    data: CompanyPatch,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.update_company(project_id, company_id, data))


@router.post("/companies/{company_id}/disable", description=NOTICE)
def disable_company(
    project_id: str,
    company_id: str,
    request: Request,
    data: StatusActionInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.disable_company(project_id, company_id, data))


# ---------------- 班组 ----------------
@router.get("/teams", description=NOTICE)
def list_teams(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    company_id: str | None = None,
    keyword: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        repo.list_teams(project_id, status=status_filter, company_id=company_id, keyword=keyword),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/teams", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_team(
    project_id: str, request: Request, data: TeamInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_team(project_id, data))


@router.get("/teams/{team_id}", description=NOTICE)
def get_team(
    project_id: str, team_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.get_team(project_id, team_id))


@router.patch("/teams/{team_id}", description=NOTICE)
def update_team(
    project_id: str, team_id: str, request: Request, data: TeamPatch, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.update_team(project_id, team_id, data))


@router.post("/teams/{team_id}/members", status_code=status.HTTP_201_CREATED, description=NOTICE)
def assign_person(
    project_id: str,
    team_id: str,
    request: Request,
    data: TeamAssignInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.assign_person(project_id, team_id, data))


@router.get("/teams/{team_id}/members", description=NOTICE)
def team_members(
    project_id: str, team_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.team_members(project_id, team_id))


@router.post("/teams/{team_id}/transfer-out", description=NOTICE)
def transfer_out(
    project_id: str,
    team_id: str,
    request: Request,
    data: TeamAssignInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.transfer_out(project_id, team_id, data))


@router.post("/teams/{team_id}/leader", description=NOTICE)
def change_leader(
    project_id: str,
    team_id: str,
    request: Request,
    data: LeaderChangeInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.change_leader(project_id, team_id, data))


@router.get("/teams/{team_id}/history", description=NOTICE)
def team_history(
    project_id: str, team_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.team_history(project_id, team_id))


# ---------------- 人员档案 ----------------
@router.get("/persons", description=NOTICE)
def list_persons(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    company_id: str | None = None,
    team_id: str | None = None,
    trade: str | None = None,
    keyword: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        repo.list_persons(
            project_id,
            status=status_filter,
            company_id=company_id,
            team_id=team_id,
            trade=trade,
            keyword=keyword,
        ),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/persons", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_person(
    project_id: str, request: Request, data: PersonInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_person(project_id, data))


@router.get("/persons/{person_id}", description=NOTICE)
def get_person(
    project_id: str, person_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.get_person(project_id, person_id))


@router.patch("/persons/{person_id}", description=NOTICE)
def update_person(
    project_id: str, person_id: str, request: Request, data: PersonPatch, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.update_person(project_id, person_id, data))


@router.post("/persons/{person_id}/disable", description=NOTICE)
def disable_person(
    project_id: str,
    person_id: str,
    request: Request,
    data: PersonDisableInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.disable_person(project_id, person_id, data))


# ---------------- 进退场 ----------------
@router.get("/entries", description=NOTICE)
def list_entries(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    result_filter: Annotated[str | None, Query(alias="result")] = None,
    person_id: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        repo.list_entries(project_id, result=result_filter, person_id=person_id),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/entries", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_entry(
    project_id: str, request: Request, data: EntryInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_entry(project_id, data))


@router.post("/entries/{entry_id}/accept", description=NOTICE)
def accept_entry(
    project_id: str,
    entry_id: str,
    request: Request,
    data: EntryAcceptInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.accept_entry(project_id, entry_id, data))


@router.get("/exits", description=NOTICE)
def list_exits(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    result_filter: Annotated[str | None, Query(alias="result")] = None,
    person_id: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        repo.list_exits(project_id, result=result_filter, person_id=person_id),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/exits", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_exit(
    project_id: str, request: Request, data: ExitInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_exit(project_id, data))


@router.post("/exits/{exit_id}/accept", description=NOTICE)
def accept_exit(
    project_id: str,
    exit_id: str,
    request: Request,
    data: ExitAcceptInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.accept_exit(project_id, exit_id, data))


# ---------------- 证书 ----------------
@router.get("/certificates", description=NOTICE)
def list_certificates(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    person_id: str | None = None,
    verify_status: str | None = None,
    warning: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        repo.list_certificates(
            project_id, person_id=person_id, verify_status=verify_status, warning=warning
        ),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/certificates", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_certificate(
    project_id: str, request: Request, data: CertificateInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_certificate(project_id, data))


@router.get("/certificates/{certificate_id}", description=NOTICE)
def get_certificate(
    project_id: str, certificate_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.get_certificate(project_id, certificate_id))


@router.patch("/certificates/{certificate_id}", description=NOTICE)
def update_certificate(
    project_id: str,
    certificate_id: str,
    request: Request,
    data: CertificatePatch,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.update_certificate(project_id, certificate_id, data))


@router.post("/certificates/{certificate_id}/verify", description=NOTICE)
def verify_certificate(
    project_id: str,
    certificate_id: str,
    request: Request,
    data: CertificateVerifyInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.verify_certificate(project_id, certificate_id, data))


# ---------------- 考勤 ----------------
@router.get("/attendance", description=NOTICE)
def list_attendance(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    attendance_date: str | None = None,
    person_id: str | None = None,
    team_id: str | None = None,
    trade: str | None = None,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    month: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    _ensure_month(month)
    from datetime import date as _date

    parsed_date = None
    if attendance_date:
        try:
            parsed_date = _date.fromisoformat(attendance_date)
        except ValueError as exc:
            raise BusinessRuleError("考勤日期格式应为 YYYY-MM-DD") from exc
    return _page(
        repo.list_attendance(
            project_id,
            attendance_date=parsed_date,
            person_id=person_id,
            team_id=team_id,
            trade=trade,
            status=status_filter,
            month=month,
        ),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/attendance", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_attendance(
    project_id: str, request: Request, data: AttendanceInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_attendance(project_id, data))


@router.post("/attendance/{attendance_id}/correct", description=NOTICE)
def correct_attendance(
    project_id: str,
    attendance_id: str,
    request: Request,
    data: AttendanceCorrectionInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.correct_attendance(project_id, attendance_id, data))


# ---------------- 请假 ----------------
@router.get("/leaves", description=NOTICE)
def list_leaves(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    person_id: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        repo.list_leaves(project_id, status=status_filter, person_id=person_id),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/leaves", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_leave(
    project_id: str, request: Request, data: LeaveInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_leave(project_id, data))


@router.post("/leaves/{leave_id}/approve", description=NOTICE)
def approve_leave(
    project_id: str,
    leave_id: str,
    request: Request,
    data: LeaveApproveInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.approve_leave(project_id, leave_id, data))


# ---------------- 培训与交底 ----------------
@router.get("/trainings", description=NOTICE)
def list_trainings(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    type_filter: Annotated[str | None, Query(alias="type")] = None,
    person_id: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        repo.list_trainings(project_id, type=type_filter, person_id=person_id),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/trainings", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_training(
    project_id: str, request: Request, data: TrainingPlanInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_training(project_id, data))


@router.post("/trainings/{training_id}/record", description=NOTICE)
def record_training(
    project_id: str,
    training_id: str,
    request: Request,
    data: TrainingRecordInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.record_training(project_id, training_id, data))


# ---------------- 工资台账 ----------------
@router.get("/wages", description=NOTICE)
def list_wages(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    month: str | None = None,
    person_id: str | None = None,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    _ensure_month(month)
    return _page(
        repo.list_wages(project_id, month=month, person_id=person_id, status=status_filter),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/wages", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_wage(
    project_id: str, request: Request, data: WageInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_wage(project_id, data))


@router.patch("/wages/{wage_id}", description=NOTICE)
def update_wage(
    project_id: str, wage_id: str, request: Request, data: WagePatch, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.update_wage(project_id, wage_id, data))


@router.post("/wages/{wage_id}/correct", description=NOTICE)
def correct_wage(
    project_id: str,
    wage_id: str,
    request: Request,
    data: WageCorrectionInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.correct_wage(project_id, wage_id, data))


@router.post("/wages/{wage_id}/{action}", description=NOTICE)
def advance_wage(
    project_id: str,
    wage_id: str,
    action: str,
    request: Request,
    data: WageActionInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.advance_wage(project_id, wage_id, action, data))


@router.delete("/wages/{wage_id}", description=NOTICE)
def delete_wage(
    project_id: str, wage_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.delete_wage(project_id, wage_id))
