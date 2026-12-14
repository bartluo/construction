"""施工安全管理 HTTP 接口；运行时内存数据，无鉴权与持久化。"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, status

from app.api.projects import paginate, result
from app.api.projects import repository as projects_repository
from app.core.exceptions import NotFoundError
from app.modules.safety import (
    ControlRecordInput,
    DrillActionInput,
    DrillFollowUpInput,
    DrillInput,
    DrillProcessInput,
    EventActionInput,
    EventInput,
    HazardInput,
    HazardPatch,
    HazardStatusInput,
    InspectionConvertInput,
    InspectionInput,
    InspectionPatch,
    InspectionPlanInput,
    IssueEscalateInput,
    IssueInput,
    IssuePatch,
    MonitoringDisposalInput,
    MonitoringInput,
    MonitoringPatch,
    MonitoringReadingInput,
    MonitoringStopInput,
    RectificationInput,
    RectificationReturnInput,
    RectificationSubmitInput,
    ReviewInput,
    RiskAssessmentInput,
    RiskInput,
    RiskPatch,
    SafetyRepository,
    SchemeActionInput,
    SchemeInput,
    SchemeVersionInput,
    StatusActionInput,
    TrainingInput,
)

NOTICE = (
    "DEMO ONLY: no authentication or permissions; safety data is runtime-only, "
    "stored in process memory and lost on restart; no database is used. "
    "Internal records do not replace statutory approval, expert review, "
    "professional monitoring or legal accident reporting."
)

router = APIRouter(prefix="/projects/{project_id}/safety", tags=["safety"])


def repository(request: Request) -> SafetyRepository:
    return request.app.state.safety_repository


RepositoryDep = Annotated[SafetyRepository, Depends(repository)]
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
    project_id: str, request: Request, repo: RepositoryDep, month: str | None = None
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.statistics(project_id, month=month))


@router.get("/archive", description=NOTICE)
def archive(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    kind: str | None = None,
    keyword: str | None = None,
    area: str | None = None,
    responsible_unit: str | None = None,
    hazard_id: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        repo.archive(
            project_id,
            kind=kind,
            keyword=keyword,
            area=area,
            responsible_unit=responsible_unit,
            hazard_id=hazard_id,
        ),
        limit=limit,
        page=page,
        cursor=cursor,
    )


# ---------------- 安全风险 ----------------
@router.get("/risks", description=NOTICE)
def list_risks(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    level: str | None = None,
    category: str | None = None,
    keyword: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        repo.list_risks(
            project_id, status=status_filter, level=level, category=category, keyword=keyword
        ),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/risks", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_risk(
    project_id: str, request: Request, data: RiskInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_risk(project_id, data))


@router.get("/risks/{risk_id}", description=NOTICE)
def get_risk(
    project_id: str, risk_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.get_risk(project_id, risk_id))


@router.patch("/risks/{risk_id}", description=NOTICE)
def update_risk(
    project_id: str, risk_id: str, request: Request, data: RiskPatch, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.update_risk(project_id, risk_id, data))


@router.post("/risks/{risk_id}/assess", description=NOTICE)
def assess_risk(
    project_id: str,
    risk_id: str,
    request: Request,
    data: RiskAssessmentInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.assess_risk(project_id, risk_id, data))


@router.post("/risks/{risk_id}/release", description=NOTICE)
def release_risk(
    project_id: str,
    risk_id: str,
    request: Request,
    data: StatusActionInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.release_risk(project_id, risk_id, data))


@router.get("/risks/{risk_id}/history", description=NOTICE)
def risk_history(
    project_id: str, risk_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.risk_history(project_id, risk_id))


# ---------------- 危险源台账 ----------------
@router.get("/hazards", description=NOTICE)
def list_hazards(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    level: str | None = None,
    category: str | None = None,
    area: str | None = None,
    keyword: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        repo.list_hazards(
            project_id,
            status=status_filter,
            level=level,
            category=category,
            area=area,
            keyword=keyword,
        ),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/hazards", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_hazard(
    project_id: str, request: Request, data: HazardInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_hazard(project_id, data))


@router.get("/hazards/{hazard_id}", description=NOTICE)
def get_hazard(
    project_id: str, hazard_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.get_hazard(project_id, hazard_id))


@router.patch("/hazards/{hazard_id}", description=NOTICE)
def update_hazard(
    project_id: str, hazard_id: str, request: Request, data: HazardPatch, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.update_hazard(project_id, hazard_id, data))


@router.post("/hazards/{hazard_id}/status", description=NOTICE)
def change_hazard_status(
    project_id: str,
    hazard_id: str,
    request: Request,
    data: HazardStatusInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.change_hazard_status(project_id, hazard_id, data))


@router.post("/hazards/{hazard_id}/control-records", description=NOTICE)
def add_control_record(
    project_id: str,
    hazard_id: str,
    request: Request,
    data: ControlRecordInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.add_control_record(project_id, hazard_id, data))


# ---------------- 安全检查 ----------------
@router.get("/inspections", description=NOTICE)
def list_inspections(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    type: str | None = None,
    result_filter: Annotated[str | None, Query(alias="result")] = None,
    hazard_id: str | None = None,
    area: str | None = None,
    keyword: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        repo.list_inspections(
            project_id,
            type=type,
            result=result_filter,
            hazard_id=hazard_id,
            area=area,
            keyword=keyword,
        ),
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


@router.post("/inspections/{inspection_id}/issues", description=NOTICE)
def convert_inspection(
    project_id: str,
    inspection_id: str,
    request: Request,
    data: InspectionConvertInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.convert_inspection(project_id, inspection_id, data))


@router.get("/inspection-plans", description=NOTICE)
def list_inspection_plans(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        repo.list_inspection_plans(project_id), limit=limit, page=page, cursor=cursor
    )


@router.post("/inspection-plans", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_inspection_plan(
    project_id: str, request: Request, data: InspectionPlanInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_inspection_plan(project_id, data))


# ---------------- 安全隐患 ----------------
@router.get("/issues", description=NOTICE)
def list_issues(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    severity: str | None = None,
    type: str | None = None,
    hazard_id: str | None = None,
    responsible_unit: str | None = None,
    keyword: str | None = None,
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
            type=type,
            hazard_id=hazard_id,
            responsible_unit=responsible_unit,
            keyword=keyword,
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


@router.delete("/issues/{issue_id}", status_code=status.HTTP_204_NO_CONTENT, description=NOTICE)
def delete_issue(project_id: str, issue_id: str, request: Request, repo: RepositoryDep) -> None:
    _ensure_project(request, project_id)
    repo.delete_issue(project_id, issue_id)


@router.post("/issues/{issue_id}/escalate", description=NOTICE)
def escalate_issue(
    project_id: str,
    issue_id: str,
    request: Request,
    data: IssueEscalateInput,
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


# ---------------- 整改通知与处理 ----------------
@router.get("/rectifications", description=NOTICE)
def list_rectifications(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    issue_id: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        repo.list_rectifications(project_id, status=status_filter, issue_id=issue_id),
        limit=limit,
        page=page,
        cursor=cursor,
    )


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


@router.post("/rectifications/mark-overdue", description=NOTICE)
def mark_overdue(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    as_of: datetime | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.mark_overdue(project_id, as_of=as_of))


# ---------------- 复查验收 ----------------
@router.get("/reviews", description=NOTICE)
def list_reviews(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    issue_id: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        repo.list_reviews(project_id, issue_id=issue_id), limit=limit, page=page, cursor=cursor
    )


@router.post(
    "/issues/{issue_id}/reviews", status_code=status.HTTP_201_CREATED, description=NOTICE
)
def create_review(
    project_id: str,
    issue_id: str,
    request: Request,
    data: ReviewInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_review(project_id, issue_id, data))


# ---------------- 专项施工方案 ----------------
@router.get("/schemes", description=NOTICE)
def list_schemes(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    type: str | None = None,
    keyword: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        repo.list_schemes(project_id, status=status_filter, type=type, keyword=keyword),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/schemes", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_scheme(
    project_id: str, request: Request, data: SchemeInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_scheme(project_id, data))


@router.get("/schemes/{scheme_id}", description=NOTICE)
def get_scheme(
    project_id: str, scheme_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.get_scheme(project_id, scheme_id))


@router.post("/schemes/{scheme_id}/versions", description=NOTICE)
def add_scheme_version(
    project_id: str,
    scheme_id: str,
    request: Request,
    data: SchemeVersionInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.add_scheme_version(project_id, scheme_id, data))


@router.post("/schemes/{scheme_id}/status", description=NOTICE)
def change_scheme_status(
    project_id: str,
    scheme_id: str,
    request: Request,
    data: SchemeActionInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.change_scheme_status(project_id, scheme_id, data))


# ---------------- 危大工程监测 ----------------
@router.get("/monitorings", description=NOTICE)
def list_monitorings(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    hazard_id: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        repo.list_monitorings(project_id, status=status_filter, hazard_id=hazard_id),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/monitorings", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_monitoring(
    project_id: str, request: Request, data: MonitoringInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_monitoring(project_id, data))


@router.get("/monitorings/{monitoring_id}", description=NOTICE)
def get_monitoring(
    project_id: str, monitoring_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.get_monitoring(project_id, monitoring_id))


@router.patch("/monitorings/{monitoring_id}", description=NOTICE)
def update_monitoring(
    project_id: str,
    monitoring_id: str,
    request: Request,
    data: MonitoringPatch,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.update_monitoring(project_id, monitoring_id, data))


@router.post("/monitorings/{monitoring_id}/readings", description=NOTICE)
def add_reading(
    project_id: str,
    monitoring_id: str,
    request: Request,
    data: MonitoringReadingInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.add_reading(project_id, monitoring_id, data))


@router.post("/monitorings/{monitoring_id}/disposals", description=NOTICE)
def add_disposal(
    project_id: str,
    monitoring_id: str,
    request: Request,
    data: MonitoringDisposalInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.add_disposal(project_id, monitoring_id, data))


@router.post("/monitorings/{monitoring_id}/stop", description=NOTICE)
def stop_monitoring(
    project_id: str,
    monitoring_id: str,
    request: Request,
    data: MonitoringStopInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.stop_monitoring(project_id, monitoring_id, data))


# ---------------- 安全教育培训 ----------------
@router.get("/trainings", description=NOTICE)
def list_trainings(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    type: str | None = None,
    keyword: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        repo.list_trainings(project_id, type=type, keyword=keyword),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/trainings", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_training(
    project_id: str, request: Request, data: TrainingInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_training(project_id, data))


@router.get("/trainings/{training_id}", description=NOTICE)
def get_training(
    project_id: str, training_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.get_training(project_id, training_id))


# ---------------- 应急演练 ----------------
@router.get("/drills", description=NOTICE)
def list_drills(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    type: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        repo.list_drills(project_id, status=status_filter, type=type),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/drills", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_drill(
    project_id: str, request: Request, data: DrillInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_drill(project_id, data))


@router.get("/drills/{drill_id}", description=NOTICE)
def get_drill(
    project_id: str, drill_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.get_drill(project_id, drill_id))


@router.post("/drills/{drill_id}/status", description=NOTICE)
def change_drill_status(
    project_id: str,
    drill_id: str,
    request: Request,
    data: DrillActionInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.change_drill_status(project_id, drill_id, data))


@router.post("/drills/{drill_id}/processes", description=NOTICE)
def add_drill_process(
    project_id: str,
    drill_id: str,
    request: Request,
    data: DrillProcessInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.add_drill_process(project_id, drill_id, data))


@router.post("/drills/{drill_id}/follow-up", description=NOTICE)
def update_drill_follow_up(
    project_id: str,
    drill_id: str,
    request: Request,
    data: DrillFollowUpInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.update_drill_follow_up(project_id, drill_id, data))


# ---------------- 安全事件 ----------------
@router.get("/events", description=NOTICE)
def list_events(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    type: str | None = None,
    keyword: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return _page(
        repo.list_events(project_id, status=status_filter, type=type, keyword=keyword),
        limit=limit,
        page=page,
        cursor=cursor,
    )


@router.post("/events", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_event(
    project_id: str, request: Request, data: EventInput, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_event(project_id, data))


@router.get("/events/{event_id}", description=NOTICE)
def get_event(
    project_id: str, event_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.get_event(project_id, event_id))


@router.post("/events/{event_id}/status", description=NOTICE)
def change_event_status(
    project_id: str,
    event_id: str,
    request: Request,
    data: EventActionInput,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.change_event_status(project_id, event_id, data))
