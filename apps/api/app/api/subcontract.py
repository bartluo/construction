"""分包业务 HTTP API：/api/v1/projects/{project_id}/subcontracts。

仅演示用途：无鉴权/权限，数据在进程内存中，重启即丢失，不连接数据库。
跨模块关联为只读查询，经过项目范围校验，不修改其它模块数据。
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, status

from app.api.projects import paginate, result
from app.api.projects import repository as projects_repository
from app.core.exceptions import NotFoundError
from app.modules.subcontract import (
    CertificateInput,
    CertificatePatch,
    CertificateVerifyInput,
    ChangeInput,
    ChangeReviewInput,
    ContractInput,
    ContractPatch,
    EntryActionInput,
    EntryInput,
    EvaluationActionInput,
    EvaluationInput,
    ExitInput,
    IssueLinkInput,
    ItemInput,
    ItemPatch,
    LaborLinkInput,
    MeasurementCorrectionInput,
    MeasurementInput,
    MeasurementReviewInput,
    OperationInput,
    PartyInput,
    PartyPatch,
    PaymentInput,
    PaymentReviewInput,
    RelationInput,
    RelationPatch,
    SubcontractRepository,
)

NOTICE = (
    "DEMO ONLY: no authentication or permissions; subcontract data is runtime-only, "
    "stored in process memory and lost on restart; no database is used. "
    "Payment applications are internal ledgers only, no real bank payment is executed; "
    "certificate verification status is internal registration only, not an official "
    "government verification; cross-module links are read-only and project-scoped."
)

router = APIRouter(prefix="/projects/{project_id}/subcontracts", tags=["subcontracts"])


def repository(request: Request) -> SubcontractRepository:
    return request.app.state.subcontract_repository


RepositoryDep = Annotated[SubcontractRepository, Depends(repository)]
Limit = Annotated[int, Query(ge=1, le=100)]
Page = Annotated[int, Query(ge=1)]


def _ensure_project(request: Request, project_id: str) -> None:
    if projects_repository(request).get(project_id) is None:
        raise NotFoundError("项目不存在")


def _page(items: list[Any], *, limit: int, page: int, cursor: str | None) -> dict[str, Any]:
    return paginate(items, limit=limit, page=page, cursor=cursor)


# ---------------- 总览、统计、预警、事件、档案 ----------------


@router.get("/overview", description=NOTICE)
def overview(project_id: str, request: Request, repo: RepositoryDep) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.overview(project_id))


@router.get("/statistics", description=NOTICE)
def statistics(project_id: str, request: Request, repo: RepositoryDep) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.statistics(project_id))


@router.get("/warnings", description=NOTICE)
def warnings(project_id: str, request: Request, repo: RepositoryDep) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.warnings(project_id))


@router.get("/events", description=NOTICE)
def events(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    contract_id: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.events(project_id, contract_id=contract_id))


@router.get("/archive/{party_id}", description=NOTICE)
def archive(
    project_id: str, party_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.archive(project_id, party_id))


# ---------------- 分包单位档案 ----------------


@router.get("/parties", description=NOTICE)
def list_parties(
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
    items = repo.list_parties(project_id, status=status_filter, keyword=keyword)
    return _page(items, limit=limit, page=page, cursor=cursor)


@router.post("/parties", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_party(
    project_id: str, request: Request, repo: RepositoryDep, data: PartyInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_party(project_id, data))


@router.get("/parties/{party_id}", description=NOTICE)
def get_party(
    project_id: str, party_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.get_party(project_id, party_id))


@router.patch("/parties/{party_id}", description=NOTICE)
def update_party(
    project_id: str, party_id: str, request: Request, repo: RepositoryDep, data: PartyPatch
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.update_party(project_id, party_id, data))


@router.post("/parties/{party_id}/disable", description=NOTICE)
def disable_party(
    project_id: str, party_id: str, request: Request, repo: RepositoryDep, data: OperationInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.disable_party(project_id, party_id, data))


# ---------------- 资质证照 ----------------


@router.get("/certificates", description=NOTICE)
def list_certificates(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    party_id: str | None = None,
    verify_status: str | None = None,
    keyword: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    items = repo.list_certificates(
        project_id, party_id=party_id, verify_status=verify_status, keyword=keyword
    )
    return _page(items, limit=limit, page=page, cursor=cursor)


@router.post("/certificates", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_certificate(
    project_id: str, request: Request, repo: RepositoryDep, data: CertificateInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_certificate(project_id, data))


@router.patch("/certificates/{certificate_id}", description=NOTICE)
def update_certificate(
    project_id: str,
    certificate_id: str,
    request: Request,
    repo: RepositoryDep,
    data: CertificatePatch,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.update_certificate(project_id, certificate_id, data))


@router.post("/certificates/{certificate_id}/verify", description=NOTICE)
def verify_certificate(
    project_id: str,
    certificate_id: str,
    request: Request,
    repo: RepositoryDep,
    data: CertificateVerifyInput,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.verify_certificate(project_id, certificate_id, data))


# ---------------- 分包合同 ----------------


@router.get("/contracts", description=NOTICE)
def list_contracts(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    party_id: str | None = None,
    keyword: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    items = repo.list_contracts(
        project_id, status=status_filter, party_id=party_id, keyword=keyword
    )
    return _page(items, limit=limit, page=page, cursor=cursor)


@router.post("/contracts", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_contract(
    project_id: str, request: Request, repo: RepositoryDep, data: ContractInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_contract(project_id, data))


@router.get("/contracts/{contract_id}", description=NOTICE)
def get_contract(
    project_id: str, contract_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.get_contract(project_id, contract_id))


@router.patch("/contracts/{contract_id}", description=NOTICE)
def update_contract(
    project_id: str, contract_id: str, request: Request, repo: RepositoryDep, data: ContractPatch
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.update_contract(project_id, contract_id, data))


@router.post("/contracts/{contract_id}/activate", description=NOTICE)
def activate_contract(
    project_id: str, contract_id: str, request: Request, repo: RepositoryDep, data: OperationInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.activate_contract(project_id, contract_id, data))


@router.post("/contracts/{contract_id}/archive", description=NOTICE)
def archive_contract(
    project_id: str, contract_id: str, request: Request, repo: RepositoryDep, data: OperationInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.archive_contract(project_id, contract_id, data))


@router.get("/contracts/{contract_id}/totals", description=NOTICE)
def contract_totals(
    project_id: str, contract_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.contract_totals(project_id, contract_id))


# ---------------- 合同清单 ----------------


@router.get("/contracts/{contract_id}/items", description=NOTICE)
def list_items(
    project_id: str,
    contract_id: str,
    request: Request,
    repo: RepositoryDep,
    keyword: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    items = repo.list_items(project_id, contract_id, keyword=keyword)
    return _page(items, limit=limit, page=page, cursor=cursor)


@router.post(
    "/contracts/{contract_id}/items", status_code=status.HTTP_201_CREATED, description=NOTICE
)
def create_item(
    project_id: str, contract_id: str, request: Request, repo: RepositoryDep, data: ItemInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_item(project_id, contract_id, data))


@router.patch("/contracts/{contract_id}/items/{item_id}", description=NOTICE)
def update_item(
    project_id: str,
    contract_id: str,
    item_id: str,
    request: Request,
    repo: RepositoryDep,
    data: ItemPatch,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.update_item(project_id, contract_id, item_id, data))


@router.delete("/contracts/{contract_id}/items/{item_id}", description=NOTICE)
def delete_item(
    project_id: str, contract_id: str, item_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.delete_item(project_id, contract_id, item_id))


# ---------------- 合同变更与补充协议 ----------------


@router.get("/changes", description=NOTICE)
def list_changes(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    contract_id: str | None = None,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    items = repo.list_changes(project_id, contract_id=contract_id, status=status_filter)
    return _page(items, limit=limit, page=page, cursor=cursor)


@router.post(
    "/contracts/{contract_id}/changes", status_code=status.HTTP_201_CREATED, description=NOTICE
)
def create_change(
    project_id: str, contract_id: str, request: Request, repo: RepositoryDep, data: ChangeInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_change(project_id, contract_id, data))


@router.post("/changes/{change_id}/review", description=NOTICE)
def review_change(
    project_id: str, change_id: str, request: Request, repo: RepositoryDep, data: ChangeReviewInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.review_change(project_id, change_id, data))


# ---------------- 进场与退场 ----------------


@router.get("/entries", description=NOTICE)
def list_entries(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    party_id: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    items = repo.list_entries(project_id, status=status_filter, party_id=party_id)
    return _page(items, limit=limit, page=page, cursor=cursor)


@router.post("/entries", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_entry(
    project_id: str, request: Request, repo: RepositoryDep, data: EntryInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_entry(project_id, data))


@router.post("/entries/{entry_id}/actions", description=NOTICE)
def advance_entry(
    project_id: str, entry_id: str, request: Request, repo: RepositoryDep, data: EntryActionInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.advance_entry(project_id, entry_id, data))


@router.get("/exits", description=NOTICE)
def list_exits(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    party_id: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    items = repo.list_exits(project_id, status=status_filter, party_id=party_id)
    return _page(items, limit=limit, page=page, cursor=cursor)


@router.post("/exits", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_exit(
    project_id: str, request: Request, repo: RepositoryDep, data: ExitInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_exit(project_id, data))


@router.post("/exits/{exit_id}/actions", description=NOTICE)
def advance_exit(
    project_id: str, exit_id: str, request: Request, repo: RepositoryDep, data: EntryActionInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.advance_exit(project_id, exit_id, data))


# ---------------- 工程量申报与计量 ----------------


@router.get("/measurements", description=NOTICE)
def list_measurements(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    contract_id: str | None = None,
    item_id: str | None = None,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    period: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    items = repo.list_measurements(
        project_id, contract_id=contract_id, item_id=item_id, status=status_filter, period=period
    )
    return _page(items, limit=limit, page=page, cursor=cursor)


@router.post("/measurements", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_measurement(
    project_id: str, request: Request, repo: RepositoryDep, data: MeasurementInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_measurement(project_id, data))


@router.post("/measurements/{measurement_id}/review", description=NOTICE)
def review_measurement(
    project_id: str,
    measurement_id: str,
    request: Request,
    repo: RepositoryDep,
    data: MeasurementReviewInput,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.review_measurement(project_id, measurement_id, data))


@router.post("/measurements/{measurement_id}/correction", description=NOTICE)
def correct_measurement(
    project_id: str,
    measurement_id: str,
    request: Request,
    repo: RepositoryDep,
    data: MeasurementCorrectionInput,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.correct_measurement(project_id, measurement_id, data))


# ---------------- 付款申请与应付台账 ----------------


@router.get("/payments", description=NOTICE)
def list_payments(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    contract_id: str | None = None,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    items = repo.list_payments(project_id, contract_id=contract_id, status=status_filter)
    return _page(items, limit=limit, page=page, cursor=cursor)


@router.post("/payments", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_payment(
    project_id: str, request: Request, repo: RepositoryDep, data: PaymentInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_payment(project_id, data))


@router.post("/payments/{payment_id}/review", description=NOTICE)
def review_payment(
    project_id: str,
    payment_id: str,
    request: Request,
    repo: RepositoryDep,
    data: PaymentReviewInput,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.review_payment(project_id, payment_id, data))


@router.get("/payments/{payment_id}/evidence", description=NOTICE)
def get_payment_evidence(
    project_id: str, payment_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    """付款申请 → 关联计量 → 合同 / 清单 / WBS / 期间 只读证据追溯。"""
    _ensure_project(request, project_id)
    return result(repo.payment_evidence(project_id, payment_id))


# ---------------- 跨模块只读关联 ----------------


@router.get("/relations", description=NOTICE)
def list_relations(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    contract_id: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    items = repo.list_relations(project_id, contract_id=contract_id)
    return _page(items, limit=limit, page=page, cursor=cursor)


@router.post("/relations", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_relation(
    project_id: str, request: Request, repo: RepositoryDep, data: RelationInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_relation(project_id, data))


@router.get("/relations/{relation_id}", description=NOTICE)
def get_relation(
    project_id: str, relation_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.relation(project_id, relation_id))


@router.patch("/relations/{relation_id}", description=NOTICE)
def update_relation(
    project_id: str, relation_id: str, request: Request, repo: RepositoryDep, data: RelationPatch
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.update_relation(project_id, relation_id, data))


@router.get("/issue-links", description=NOTICE)
def list_issue_links(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    contract_id: str | None = None,
    issue_kind: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    items = repo.list_issue_links(project_id, contract_id=contract_id, issue_kind=issue_kind)
    return _page(items, limit=limit, page=page, cursor=cursor)


@router.post("/issue-links", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_issue_link(
    project_id: str, request: Request, repo: RepositoryDep, data: IssueLinkInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_issue_link(project_id, data))


@router.get("/labor-links", description=NOTICE)
def list_labor_links(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    contract_id: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    items = repo.list_labor_links(project_id, contract_id=contract_id)
    return _page(items, limit=limit, page=page, cursor=cursor)


@router.post("/labor-links", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_labor_link(
    project_id: str, request: Request, repo: RepositoryDep, data: LaborLinkInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_labor_link(project_id, data))


# ---------------- 履约评价 ----------------


@router.get("/evaluations", description=NOTICE)
def list_evaluations(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    contract_id: str | None = None,
    party_id: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    items = repo.list_evaluations(project_id, contract_id=contract_id, party_id=party_id)
    return _page(items, limit=limit, page=page, cursor=cursor)


@router.post("/evaluations", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_evaluation(
    project_id: str, request: Request, repo: RepositoryDep, data: EvaluationInput
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.create_evaluation(project_id, data))


@router.post("/evaluations/{evaluation_id}/actions", description=NOTICE)
def advance_evaluation(
    project_id: str,
    evaluation_id: str,
    request: Request,
    repo: RepositoryDep,
    data: EvaluationActionInput,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(repo.advance_evaluation(project_id, evaluation_id, data))
