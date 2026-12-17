"""工程计量、结算与支付申请 HTTP API：/api/v1/projects/{project_id}/settlements。

仅演示用途：无鉴权/权限，数据在进程内存中，重启即丢失，不连接数据库。
批准结算不等于已付款；支付登记只是内部台账，不代表银行已扣款；发票核验状态
只是系统内部登记状态，不代表税务认证。所有金额与工程量由后端按 Decimal 计算。
"""

from __future__ import annotations

from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, Response, status
from pydantic import BaseModel

from app.api.projects import paginate, result
from app.api.projects import repository as projects_repository
from app.core.exceptions import NotFoundError
from app.modules.settlement import (
    AdvanceInput,
    AdvancePatch,
    InvoiceCreate,
    InvoiceVerifyInput,
    MeasurementCreate,
    MeasurementItemInput,
    MeasurementItemPatch,
    MeasurementPatch,
    OperationInput,
    PaymentCreate,
    PaymentPatch,
    PaymentRecordInput,
    PaymentReviewInput,
    ReleaseInput,
    RetentionPolicyInput,
    ReviewInput,
    SettlementCreate,
    SettlementPatch,
    SettlementRepository,
    SettlementReviewInput,
    VerifyInput,
)

NOTICE = (
    "DEMO ONLY: no authentication or permissions; settlement data is runtime-only, "
    "stored in process memory and lost on restart; no database is used. Approved "
    "settlement is not a bank payment; payment records are internal ledger entries "
    "only and do not prove any bank transfer; invoice verification is an internal "
    "registration status, not a tax authority certification. All amounts and "
    "quantities are calculated by the backend with Decimal."
)

router = APIRouter(prefix="/projects/{project_id}/settlements", tags=["settlement"])


def repository(request: Request) -> SettlementRepository:
    return request.app.state.settlement_repository


RepositoryDep = Annotated[SettlementRepository, Depends(repository)]
Limit = Annotated[int, Query(ge=1, le=100)]
Page = Annotated[int, Query(ge=1)]


def _ensure_project(request: Request, project_id: str) -> None:
    if projects_repository(request).get(project_id) is None:
        raise NotFoundError("项目不存在")


def _page(items: list[Any], *, limit: int, page: int, cursor: str | None) -> dict[str, Any]:
    return paginate(items, limit=limit, page=page, cursor=cursor)


def _money_text(value: Decimal) -> str:
    return format(value.quantize(Decimal("0.01")), "f")


def _quantity_text(value: Decimal) -> str:
    return format(value.quantize(Decimal("0.001")), "f")


def _rate_text(value: Decimal) -> str:
    return format(value.quantize(Decimal("0.0001")), "f")


def _normalize(value: Any, key: str = "") -> Any:
    if isinstance(value, Decimal):
        lowered = key.lower()
        if "quantity" in lowered:
            return _quantity_text(value)
        if "rate" in lowered or "ratio" in lowered:
            return _rate_text(value)
        return _money_text(value)
    if isinstance(value, BaseModel):
        return _normalize(value.model_dump(mode="python"))
    if isinstance(value, dict):
        return {field: _normalize(item, field) for field, item in value.items()}
    if isinstance(value, list):
        return [_normalize(item, key) for item in value]
    if isinstance(value, tuple):
        return [_normalize(item, key) for item in value]
    return value


def _payload(record: Any) -> dict[str, Any]:
    return _normalize(record)


def _list_payload(records: list[Any]) -> list[dict[str, Any]]:
    return [_payload(record) for record in records]


# ---------------- 统计 / 预警 / 事件（静态路由先注册） ----------------


@router.get("/statistics", description=NOTICE)
def settlement_statistics(project_id: str, request: Request, repo: RepositoryDep) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_payload(repo.statistics(project_id)))


@router.get("/warnings", description=NOTICE)
def settlement_warnings(project_id: str, request: Request, repo: RepositoryDep) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_list_payload(repo.warnings(project_id)))


@router.get("/events", description=NOTICE)
def settlement_events(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    entity_type: str | None = None,
    entity_id: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    events = repo.list_events(project_id, entity_type=entity_type, entity_id=entity_id)
    return _page(_list_payload(events), limit=limit, page=page, cursor=cursor)


# ---------------- 计量清单 ----------------


@router.post("/items", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_item(
    project_id: str, data: MeasurementItemInput, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_payload(repo.create_item(project_id, data)))


@router.get("/items", description=NOTICE)
def list_items(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    keyword: str | None = None,
    contract_id: str | None = None,
    over_contract: bool | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    items = repo.list_items(
        project_id, keyword=keyword, contract_id=contract_id, over_contract=over_contract
    )
    return _page(_list_payload(items), limit=limit, page=page, cursor=cursor)


@router.get("/items/{item_id}", description=NOTICE)
def get_item(
    project_id: str, item_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_payload(repo.get_item(project_id, item_id)))


@router.patch("/items/{item_id}", description=NOTICE)
def update_item(
    project_id: str, item_id: str, data: MeasurementItemPatch, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_payload(repo.update_item(project_id, item_id, data)))


@router.delete("/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT, description=NOTICE)
def delete_item(project_id: str, item_id: str, request: Request, repo: RepositoryDep) -> Response:
    _ensure_project(request, project_id)
    repo.delete_item(project_id, item_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------- 计量申报 ----------------


@router.post("/measurements", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_measurement(
    project_id: str, data: MeasurementCreate, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_payload(repo.create_measurement(project_id, data)))


@router.get("/measurements", description=NOTICE)
def list_measurements(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    contract_id: str | None = None,
    keyword: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    records = repo.list_measurements(
        project_id, status=status_filter, contract_id=contract_id, keyword=keyword
    )
    return _page(_list_payload(records), limit=limit, page=page, cursor=cursor)


@router.get("/measurements/{measurement_id}", description=NOTICE)
def get_measurement(
    project_id: str, measurement_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_payload(repo.get_measurement(project_id, measurement_id)))


@router.patch("/measurements/{measurement_id}", description=NOTICE)
def update_measurement(
    project_id: str,
    measurement_id: str,
    data: MeasurementPatch,
    request: Request,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_payload(repo.update_measurement(project_id, measurement_id, data)))


@router.delete(
    "/measurements/{measurement_id}", status_code=status.HTTP_204_NO_CONTENT, description=NOTICE
)
def delete_measurement(
    project_id: str, measurement_id: str, request: Request, repo: RepositoryDep
) -> Response:
    _ensure_project(request, project_id)
    repo.delete_measurement(project_id, measurement_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/measurements/{measurement_id}/submit", description=NOTICE)
def submit_measurement(
    project_id: str,
    measurement_id: str,
    data: OperationInput,
    request: Request,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_payload(repo.submit_measurement(project_id, measurement_id, data)))


@router.post("/measurements/{measurement_id}/verify-start", description=NOTICE)
def start_verifying(
    project_id: str,
    measurement_id: str,
    data: OperationInput,
    request: Request,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_payload(repo.start_verifying(project_id, measurement_id, data)))


@router.post("/measurements/{measurement_id}/verify", description=NOTICE)
def verify_measurement(
    project_id: str, measurement_id: str, data: VerifyInput, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_payload(repo.verify_measurement(project_id, measurement_id, data)))


@router.post("/measurements/{measurement_id}/review", description=NOTICE)
def review_measurement(
    project_id: str, measurement_id: str, data: ReviewInput, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_payload(repo.review_measurement(project_id, measurement_id, data)))


@router.post("/measurements/{measurement_id}/confirm", description=NOTICE)
def confirm_measurement(
    project_id: str, measurement_id: str, data: ReviewInput, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_payload(repo.confirm_measurement(project_id, measurement_id, data)))


@router.post("/measurements/{measurement_id}/reject", description=NOTICE)
def reject_measurement(
    project_id: str,
    measurement_id: str,
    data: OperationInput,
    request: Request,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_payload(repo.reject_measurement(project_id, measurement_id, data)))


@router.post("/measurements/{measurement_id}/withdraw", description=NOTICE)
def withdraw_measurement(
    project_id: str,
    measurement_id: str,
    data: OperationInput,
    request: Request,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_payload(repo.withdraw_measurement(project_id, measurement_id, data)))


# ---------------- 预付款 ----------------


@router.post("/advances", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_advance(
    project_id: str, data: AdvanceInput, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_payload(repo.create_advance(project_id, data)))


@router.get("/advances", description=NOTICE)
def list_advances(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    contract_id: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    records = repo.list_advances(project_id, contract_id=contract_id)
    return _page(_list_payload(records), limit=limit, page=page, cursor=cursor)


@router.get("/advances/{advance_id}", description=NOTICE)
def get_advance(
    project_id: str, advance_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_payload(repo.get_advance(project_id, advance_id)))


@router.patch("/advances/{advance_id}", description=NOTICE)
def update_advance(
    project_id: str, advance_id: str, data: AdvancePatch, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_payload(repo.update_advance(project_id, advance_id, data)))


# ---------------- 质量保证金与返还 ----------------


@router.get("/retentions", description=NOTICE)
def list_retentions(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    contract_id: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    records = repo.list_retentions(project_id, contract_id=contract_id)
    return _page(_list_payload(records), limit=limit, page=page, cursor=cursor)


@router.post("/retentions", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_retention(
    project_id: str,
    data: RetentionPolicyInput,
    request: Request,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_payload(repo.create_retention(project_id, data)))


@router.get("/retentions/{policy_id}", description=NOTICE)
def get_retention(
    project_id: str, policy_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_payload(repo.get_retention(project_id, policy_id)))


@router.post(
    "/retentions/{policy_id}/releases",
    status_code=status.HTTP_201_CREATED,
    description=NOTICE,
)
def create_release(
    project_id: str,
    policy_id: str,
    data: ReleaseInput,
    request: Request,
    repo: RepositoryDep,
    operator: str = "",
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_payload(repo.create_release(project_id, policy_id, data, operator)))


@router.get("/retentions/{policy_id}/releases", description=NOTICE)
def list_releases(
    project_id: str,
    policy_id: str,
    request: Request,
    repo: RepositoryDep,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    repo.get_retention(project_id, policy_id)
    records = repo.list_releases(project_id, policy_id=policy_id)
    return _page(_list_payload(records), limit=limit, page=page, cursor=cursor)


@router.get("/releases/{release_id}", description=NOTICE)
def get_release(
    project_id: str, release_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_payload(repo.get_release(project_id, release_id)))


@router.post("/releases/{release_id}/submit", description=NOTICE)
def submit_release(
    project_id: str, release_id: str, data: OperationInput, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_payload(repo.submit_release(project_id, release_id, data)))


@router.post("/releases/{release_id}/review", description=NOTICE)
def review_release(
    project_id: str, release_id: str, data: ReviewInput, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_payload(repo.review_release(project_id, release_id, data)))


@router.post("/releases/{release_id}/reject", description=NOTICE)
def reject_release(
    project_id: str, release_id: str, data: ReviewInput, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_payload(repo.reject_release(project_id, release_id, data)))


@router.post("/releases/{release_id}/release", description=NOTICE)
def mark_release_released(
    project_id: str, release_id: str, data: OperationInput, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_payload(repo.mark_release_released(project_id, release_id, data)))


# ---------------- 结算申请 ----------------


@router.post("/settlements", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_settlement(
    project_id: str, data: SettlementCreate, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_payload(repo.create_settlement(project_id, data)))


@router.get("/settlements", description=NOTICE)
def list_settlements(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    contract_id: str | None = None,
    keyword: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    records = repo.list_settlements(
        project_id, status=status_filter, contract_id=contract_id, keyword=keyword
    )
    return _page(_list_payload(records), limit=limit, page=page, cursor=cursor)


@router.get("/settlements/{settlement_id}", description=NOTICE)
def get_settlement(
    project_id: str, settlement_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_payload(repo.get_settlement(project_id, settlement_id)))


@router.patch("/settlements/{settlement_id}", description=NOTICE)
def update_settlement(
    project_id: str,
    settlement_id: str,
    data: SettlementPatch,
    request: Request,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_payload(repo.update_settlement(project_id, settlement_id, data)))


@router.delete(
    "/settlements/{settlement_id}", status_code=status.HTTP_204_NO_CONTENT, description=NOTICE
)
def delete_settlement(
    project_id: str, settlement_id: str, request: Request, repo: RepositoryDep
) -> Response:
    _ensure_project(request, project_id)
    repo.delete_settlement(project_id, settlement_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/settlements/{settlement_id}/submit", description=NOTICE)
def submit_settlement(
    project_id: str, settlement_id: str, data: OperationInput, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_payload(repo.submit_settlement(project_id, settlement_id, data)))


@router.post("/settlements/{settlement_id}/review", description=NOTICE)
def review_settlement(
    project_id: str,
    settlement_id: str,
    data: SettlementReviewInput,
    request: Request,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_payload(repo.review_settlement(project_id, settlement_id, data)))


@router.post("/settlements/{settlement_id}/reject", description=NOTICE)
def reject_settlement(
    project_id: str, settlement_id: str, data: OperationInput, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_payload(repo.reject_settlement(project_id, settlement_id, data)))


@router.post("/settlements/{settlement_id}/withdraw", description=NOTICE)
def withdraw_settlement(
    project_id: str, settlement_id: str, data: OperationInput, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_payload(repo.withdraw_settlement(project_id, settlement_id, data)))


# ---------------- 发票 ----------------


@router.post("/invoices", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_invoice(
    project_id: str, data: InvoiceCreate, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_payload(repo.create_invoice(project_id, data)))


@router.get("/invoices", description=NOTICE)
def list_invoices(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    settlement_id: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    records = repo.list_invoices(project_id, settlement_id=settlement_id)
    return _page(_list_payload(records), limit=limit, page=page, cursor=cursor)


@router.get("/invoices/{invoice_id}", description=NOTICE)
def get_invoice(
    project_id: str, invoice_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_payload(repo.get_invoice(project_id, invoice_id)))


@router.post("/invoices/{invoice_id}/verify", description=NOTICE)
def verify_invoice(
    project_id: str,
    invoice_id: str,
    data: InvoiceVerifyInput,
    request: Request,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_payload(repo.verify_invoice(project_id, invoice_id, data)))


@router.delete("/invoices/{invoice_id}", status_code=status.HTTP_204_NO_CONTENT, description=NOTICE)
def delete_invoice(
    project_id: str, invoice_id: str, request: Request, repo: RepositoryDep
) -> Response:
    _ensure_project(request, project_id)
    repo.delete_invoice(project_id, invoice_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------- 支付申请 ----------------


@router.post("/payments", status_code=status.HTTP_201_CREATED, description=NOTICE)
def create_payment(
    project_id: str, data: PaymentCreate, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_payload(repo.create_payment(project_id, data)))


@router.get("/payments", description=NOTICE)
def list_payments(
    project_id: str,
    request: Request,
    repo: RepositoryDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    settlement_id: str | None = None,
    limit: Limit = 50,
    page: Page = 1,
    cursor: str | None = None,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    records = repo.list_payments(project_id, status=status_filter, settlement_id=settlement_id)
    return _page(_list_payload(records), limit=limit, page=page, cursor=cursor)


@router.get("/payments/{payment_id}", description=NOTICE)
def get_payment(
    project_id: str, payment_id: str, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_payload(repo.get_payment(project_id, payment_id)))


@router.patch("/payments/{payment_id}", description=NOTICE)
def update_payment(
    project_id: str,
    payment_id: str,
    data: PaymentPatch,
    request: Request,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_payload(repo.update_payment(project_id, payment_id, data)))


@router.delete("/payments/{payment_id}", status_code=status.HTTP_204_NO_CONTENT, description=NOTICE)
def delete_payment(
    project_id: str, payment_id: str, request: Request, repo: RepositoryDep
) -> Response:
    _ensure_project(request, project_id)
    repo.delete_payment(project_id, payment_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/payments/{payment_id}/submit", description=NOTICE)
def submit_payment(
    project_id: str, payment_id: str, data: OperationInput, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_payload(repo.submit_payment(project_id, payment_id, data)))


@router.post("/payments/{payment_id}/review", description=NOTICE)
def review_payment(
    project_id: str,
    payment_id: str,
    data: PaymentReviewInput,
    request: Request,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_payload(repo.review_payment(project_id, payment_id, data)))


@router.post("/payments/{payment_id}/start", description=NOTICE)
def start_payment(
    project_id: str, payment_id: str, data: OperationInput, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_payload(repo.start_payment(project_id, payment_id, data)))


@router.post("/payments/{payment_id}/paid", description=NOTICE)
def record_paid(
    project_id: str,
    payment_id: str,
    data: PaymentRecordInput,
    request: Request,
    repo: RepositoryDep,
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_payload(repo.record_paid(project_id, payment_id, data)))


@router.post("/payments/{payment_id}/reject", description=NOTICE)
def reject_payment(
    project_id: str, payment_id: str, data: OperationInput, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_payload(repo.reject_payment(project_id, payment_id, data)))


@router.post("/payments/{payment_id}/withdraw", description=NOTICE)
def withdraw_payment(
    project_id: str, payment_id: str, data: OperationInput, request: Request, repo: RepositoryDep
) -> dict[str, Any]:
    _ensure_project(request, project_id)
    return result(_payload(repo.withdraw_payment(project_id, payment_id, data)))
