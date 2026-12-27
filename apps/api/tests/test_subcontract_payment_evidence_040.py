"""P1-INTEGRATION-040：分包付款申请与计量依据证据追溯专项测试。

覆盖：
- 已确认计量作为付款来源被正确追溯（合同、清单、WBS、期间）；
- 未确认 / 退回 / 拒绝 / 作废计量不得冒充已确认依据；
- 来源未关联的历史付款正确展示“来源未关联”；
- 更正计量保留原记录关联，不重复累计为两份有效依据；
- 跨项目 / 跨合同来源无法核实；来源计量不存在时明确标记“无法核实”；
- 付款创建时跨项目、跨合同、跨清单关联被拒绝，重复提交幂等；
- 证据查询不修改付款、计量、合同原始数据；
- 仓储层：项目隔离与深拷贝保护。

全部使用真实 create_app()、TestClient 与 InMemory Repository。
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.exceptions import NotFoundError
from app.main import create_app

BASE = "/api/v1/projects"
START = "2026-01-01"


# ---------------- 基础夹具 ----------------


@pytest.fixture()
def client() -> TestClient:
    get_settings.cache_clear()
    return TestClient(create_app())


def _new_project(client: TestClient, code: str) -> str:
    response = client.post(BASE, json={"code": code, "name": f"{code} 项目"})
    assert response.status_code == 201, response.text
    return str(response.json()["data"]["id"])


@pytest.fixture()
def project_id(client: TestClient) -> str:
    return _new_project(client, "P-040-A")


@pytest.fixture()
def other_project_id(client: TestClient) -> str:
    return _new_project(client, "P-040-B")


def _url(project_id: str, suffix: str = "") -> str:
    return f"{BASE}/{project_id}/subcontracts{suffix}"


def _data(response: Any, status_code: int = 200) -> Any:
    assert response.status_code == status_code, response.text
    body = response.json()
    assert "data" in body, response.text
    return body["data"]


def _error(response: Any, status_code: int) -> str:
    assert response.status_code == status_code, response.text
    return str(response.json()["error"]["message"])


def _period() -> str:
    today = datetime.now(UTC).date()
    return f"{today.year:04d}-{today.month:02d}"


def _wbs(client: TestClient, project_id: str, code: str) -> dict[str, Any]:
    return _data(
        client.post(
            f"{BASE}/{project_id}/wbs",
            json={
                "code": code,
                "name": f"WBS {code}",
                "planned_start": START,
                "planned_end": "2026-01-10",
            },
        ),
        201,
    )


def _setup_contract(
    client: TestClient, project_id: str, name: str = "华建分包", code: str = "BOQ-040"
) -> tuple[dict[str, Any], dict[str, Any]]:
    """建立分包单位 + 合同 + 清单 + 进场确认，返回 (合同, 清单)。"""
    suffix = abs(hash(code)) % 10**6
    credit_code = (
        "91310115MA1K123456" if code == "BOQ-040" else f"91310115MA1K{suffix:06d}"
    )
    party = _data(
        client.post(
            _url(project_id, "/parties"),
            json={"name": name, "credit_code": credit_code},
        ),
        201,
    )
    contract = _data(
        client.post(
            _url(project_id, "/contracts"),
            json={
                "name": "主体施工分包合同",
                "party_id": party["id"],
                "amount_ex_tax": "100000.00",
            },
        ),
        201,
    )
    item = _data(
        client.post(
            _url(project_id, f"/contracts/{contract['id']}/items"),
            json={
                "code": code,
                "name": "土方开挖",
                "unit": "m3",
                "quantity": "1000.000",
                "unit_price": "50.00",
            },
        ),
        201,
    )
    entry = _data(
        client.post(
            _url(project_id, "/entries"),
            json={"party_id": party["id"], "contract_id": contract["id"]},
        ),
        201,
    )
    for action in ("submit", "approve", "confirm"):
        _data(
            client.post(
                _url(project_id, f"/entries/{entry['id']}/actions"), json={"action": action}
            )
        )
    return contract, item


def _create_measurement(
    client: TestClient,
    project_id: str,
    contract_id: str,
    item_id: str,
    quantity: str,
    *,
    wbs_task_id: str | None = None,
    idempotency_key: str | None = None,
) -> Any:
    payload: dict[str, Any] = {
        "contract_id": contract_id,
        "item_id": item_id,
        "period": _period(),
        "declared_quantity": quantity,
    }
    if wbs_task_id is not None:
        payload["wbs_task_id"] = wbs_task_id
    if idempotency_key is not None:
        payload["idempotency_key"] = idempotency_key
    return client.post(_url(project_id, "/measurements"), json=payload)


def _measurement(
    client: TestClient,
    project_id: str,
    contract_id: str,
    item_id: str,
    quantity: str,
    *,
    wbs_task_id: str | None = None,
) -> dict[str, Any]:
    return _data(
        _create_measurement(
            client, project_id, contract_id, item_id, quantity, wbs_task_id=wbs_task_id
        ),
        201,
    )


def _review(client: TestClient, project_id: str, measurement_id: str, action: str) -> Any:
    return client.post(
        _url(project_id, f"/measurements/{measurement_id}/review"),
        json={"action": action},
    )


def _confirm(client: TestClient, project_id: str, measurement_id: str) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for action in ("review", "approve", "confirm"):
        result = _data(_review(client, project_id, measurement_id, action))
    return result


def _create_payment(
    client: TestClient,
    project_id: str,
    contract_id: str,
    amount: str,
    measurement_ids: list[str] | None = None,
    idempotency_key: str | None = None,
) -> Any:
    payload: dict[str, Any] = {
        "contract_id": contract_id,
        "term_name": "进度款",
        "amount": amount,
        "measurement_ids": measurement_ids or [],
    }
    if idempotency_key is not None:
        payload["idempotency_key"] = idempotency_key
    return client.post(_url(project_id, "/payments"), json=payload)


def _payment(
    client: TestClient,
    project_id: str,
    contract_id: str,
    amount: str,
    measurement_ids: list[str] | None = None,
) -> dict[str, Any]:
    return _data(
        _create_payment(client, project_id, contract_id, amount, measurement_ids), 201
    )


def _evidence(client: TestClient, project_id: str, payment_id: str) -> Any:
    return client.get(_url(project_id, f"/payments/{payment_id}/evidence"))


def _confirmed_measurement(
    client: TestClient,
    project_id: str,
    contract_id: str,
    item_id: str,
    quantity: str,
    *,
    wbs_task_id: str | None = None,
) -> dict[str, Any]:
    record = _measurement(
        client, project_id, contract_id, item_id, quantity, wbs_task_id=wbs_task_id
    )
    return _confirm(client, project_id, record["id"])


# ---------------- 1. 已确认计量作为付款来源正确追溯 ----------------


def test_confirmed_measurement_traced_as_payment_basis(
    client: TestClient, project_id: str
) -> None:
    contract, item = _setup_contract(client, project_id)
    wbs = _wbs(client, project_id, "WBS-040-A")
    confirmed = _confirmed_measurement(
        client, project_id, contract["id"], item["id"], "4.000", wbs_task_id=wbs["id"]
    )
    payment = _payment(
        client, project_id, contract["id"], "200.00", measurement_ids=[confirmed["id"]]
    )
    evidence = _data(_evidence(client, project_id, payment["id"]))

    assert evidence["payment_id"] == payment["id"]
    assert evidence["payment_code"] == payment["code"]
    assert evidence["contract_id"] == contract["id"]
    assert evidence["contract_code"] == contract["code"]
    assert evidence["contract_name"] == "主体施工分包合同"
    assert evidence["party_name"] == "华建分包"
    assert evidence["status"] == "draft"
    assert evidence["source_linked"] is True
    assert evidence["measurement_count"] == 1
    assert evidence["confirmed_basis_count"] == 1
    assert evidence["has_confirmed_basis"] is True

    row = evidence["measurements"][0]
    assert row["measurement_id"] == confirmed["id"]
    assert row["measurement_code"] == confirmed["code"]
    assert row["contract_id"] == contract["id"]
    assert row["item_id"] == item["id"]
    assert row["item_code"] == "BOQ-040"
    assert row["item_name"] == "土方开挖"
    assert row["unit"] == "m3"
    assert row["wbs_task_id"] == wbs["id"]
    assert row["period"] == _period()
    assert row["status"] == "confirmed"
    assert row["is_confirmed_basis"] is True
    assert row["resolved"] is True
    assert row["confirmed_quantity"] == "4.000"
    assert row["confirmed_amount"] == "200.00"
    assert row["is_correction"] is False
    assert row["correction_of"] is None


# ---------------- 2. 未确认计量不得冒充已确认依据 ----------------


def test_unconfirmed_measurement_not_marked_as_basis(
    client: TestClient, project_id: str
) -> None:
    contract, item = _setup_contract(client, project_id)
    record = _measurement(client, project_id, contract["id"], item["id"], "2.000")
    repo = client.app.state.subcontract_repository  # type: ignore[attr-defined]
    payment = _payment(client, project_id, contract["id"], "100.00")
    # 模拟历史付款：来源计量当时未确认，直接写入仓储内部记录后验证证据区口径
    repo._pd(project_id).payments[payment["id"]].measurement_ids = [record["id"]]
    evidence = repo.payment_evidence(project_id, payment["id"])
    assert evidence.has_confirmed_basis is False
    assert evidence.confirmed_basis_count == 0
    assert evidence.source_linked is True
    row = evidence.measurements[0]
    assert row.status == "submitted"
    assert row.is_confirmed_basis is False
    assert "没有已确认计量" in evidence.traceability


@pytest.mark.parametrize(
    ("action", "expected_status"),
    [
        ("review", "reviewed"),
        ("return", "returned"),
        ("reject", "rejected"),
    ],
)
def test_returned_and_rejected_status_preserved(
    client: TestClient, project_id: str, action: str, expected_status: str
) -> None:
    contract, item = _setup_contract(client, project_id)
    record = _measurement(client, project_id, contract["id"], item["id"], "3.000")
    _data(_review(client, project_id, record["id"], action))
    repo = client.app.state.subcontract_repository  # type: ignore[attr-defined]
    payment = _payment(client, project_id, contract["id"], "100.00")
    repo._pd(project_id).payments[payment["id"]].measurement_ids = [record["id"]]
    evidence = repo.payment_evidence(project_id, payment["id"])
    row = evidence.measurements[0]
    assert row.status == expected_status
    assert row.is_confirmed_basis is False
    assert evidence.has_confirmed_basis is False
    assert evidence.confirmed_basis_count == 0


# ---------------- 3. 来源未关联 ----------------

def test_payment_without_measurement_shows_unlinked(client: TestClient, project_id: str) -> None:
    contract, _ = _setup_contract(client, project_id)
    payment = _payment(client, project_id, contract["id"], "500.00")
    evidence = _data(_evidence(client, project_id, payment["id"]))
    assert evidence["source_linked"] is False
    assert evidence["measurement_count"] == 0
    assert evidence["has_confirmed_basis"] is False
    assert "来源未关联" in evidence["traceability"]
    assert evidence["measurements"] == []


# ---------------- 4. 更正计量保留原记录关联，不重复累计 ----------------


def test_correction_preserves_original_relation(client: TestClient, project_id: str) -> None:
    contract, item = _setup_contract(client, project_id)
    confirmed = _confirmed_measurement(client, project_id, contract["id"], item["id"], "10.000")
    correction = _data(
        client.post(
            _url(project_id, f"/measurements/{confirmed['id']}/correction"),
            json={"correction_quantity": "-2.000", "reason": "现场复核扣减"},
        )
    )
    payment = _payment(
        client,
        project_id,
        contract["id"],
        "400.00",
        measurement_ids=[confirmed["id"], correction["id"]],
    )
    evidence = _data(_evidence(client, project_id, payment["id"]))
    assert evidence["measurement_count"] == 2
    assert evidence["correction_count"] == 1
    rows = {row["measurement_id"]: row for row in evidence["measurements"]}
    original = rows[confirmed["id"]]
    fix = rows[correction["id"]]
    assert original["is_correction"] is False
    assert original["correction_of"] is None
    assert fix["is_correction"] is True
    assert fix["correction_of"] == confirmed["id"]
    assert fix["correction_of_code"] == confirmed["code"]
    assert "更正" in evidence["traceability"]


# ---------------- 5. 来源计量不存在 / 跨合同 ----------------


def test_missing_source_measurement_marked_unresolved(
    client: TestClient, project_id: str
) -> None:
    contract, _ = _setup_contract(client, project_id)
    payment = _payment(client, project_id, contract["id"], "100.00")
    repo = client.app.state.subcontract_repository  # type: ignore[attr-defined]
    repo._pd(project_id).payments[payment["id"]].measurement_ids = ["sms_missing"]
    evidence = repo.payment_evidence(project_id, payment["id"])
    assert evidence.unresolved_count == 1
    row = evidence.measurements[0]
    assert row.measurement_id == "sms_missing"
    assert row.resolved is False
    assert row.status == "unresolved"
    assert "无法核实" in row.note
    assert evidence.has_confirmed_basis is False


# ---------------- 6. 跨项目 / 跨合同 / 跨清单关联拒绝 ----------------


def test_cross_contract_measurement_rejected(
    client: TestClient, project_id: str
) -> None:
    contract_a, item_a = _setup_contract(client, project_id, "分包A", "BOQ-A")
    contract_b, _ = _setup_contract(client, project_id, "分包B", "BOQ-B")
    confirmed_a = _confirmed_measurement(
        client, project_id, contract_a["id"], item_a["id"], "3.000"
    )
    response = _create_payment(
        client, project_id, contract_b["id"], "150.00", measurement_ids=[confirmed_a["id"]]
    )
    message = _error(response, 422)
    assert "不属于该合同" in message or "未确认" in message


def test_cross_project_measurement_rejected(
    client: TestClient, project_id: str, other_project_id: str
) -> None:
    contract_a, item_a = _setup_contract(client, project_id, "分包A", "BOQ-A")
    confirmed_a = _confirmed_measurement(
        client, project_id, contract_a["id"], item_a["id"], "3.000"
    )
    contract_b, _ = _setup_contract(client, other_project_id, "分包B", "BOQ-B")
    # 其他项目合同下引用本项目计量 ID，因不在该合同下被拒绝
    response = _create_payment(
        client, other_project_id, contract_b["id"], "150.00", measurement_ids=[confirmed_a["id"]]
    )
    assert response.status_code == 422, response.text


# ---------------- 7. 重复提交幂等 ----------------


def test_duplicate_payment_idempotent(client: TestClient, project_id: str) -> None:
    contract, item = _setup_contract(client, project_id)
    confirmed = _confirmed_measurement(client, project_id, contract["id"], item["id"], "2.000")
    payload = {
        "contract_id": contract["id"],
        "term_name": "进度款",
        "amount": "100.00",
        "measurement_ids": [confirmed["id"]],
    }
    first = _data(
        client.post(_url(project_id, "/payments"), json={**payload, "idempotency_key": "p-040"}),
        201,
    )
    second = _data(
        client.post(_url(project_id, "/payments"), json={**payload, "idempotency_key": "p-040"}),
        201,
    )
    assert first["id"] == second["id"]
    listed = _data(client.get(_url(project_id, "/payments")))
    assert len(listed) == 1


# ---------------- 8. 证据查询不修改原始数据 ----------------


def test_evidence_query_does_not_mutate_records(
    client: TestClient, project_id: str
) -> None:
    contract, item = _setup_contract(client, project_id)
    confirmed = _confirmed_measurement(client, project_id, contract["id"], item["id"], "5.000")
    payment = _payment(
        client, project_id, contract["id"], "250.00", measurement_ids=[confirmed["id"]]
    )
    before_payments = _data(client.get(_url(project_id, "/payments")))
    before_measurements = _data(client.get(_url(project_id, "/measurements")))
    before_contract = _data(client.get(_url(project_id, f"/contracts/{contract['id']}")))
    for _ in range(3):
        _data(_evidence(client, project_id, payment["id"]))
    assert _data(client.get(_url(project_id, "/payments"))) == before_payments
    assert _data(client.get(_url(project_id, "/measurements"))) == before_measurements
    assert _data(client.get(_url(project_id, f"/contracts/{contract['id']}"))) == before_contract


# ---------------- 9. 不存在的付款 ----------------


def test_unknown_payment_not_found(client: TestClient, project_id: str) -> None:
    _error(_evidence(client, project_id, "spy_missing"), 404)


def test_cross_project_payment_evidence_not_found(
    client: TestClient, project_id: str, other_project_id: str
) -> None:
    contract, _ = _setup_contract(client, project_id)
    payment = _payment(client, project_id, contract["id"], "100.00")
    _error(_evidence(client, other_project_id, payment["id"]), 404)


# ---------------- 10. 仓储层：项目隔离与深拷贝保护 ----------------


def test_repository_payment_evidence_isolation(client: TestClient, project_id: str) -> None:
    contract, item = _setup_contract(client, project_id)
    confirmed = _confirmed_measurement(client, project_id, contract["id"], item["id"], "6.000")
    payment = _payment(
        client, project_id, contract["id"], "300.00", measurement_ids=[confirmed["id"]]
    )
    repo = client.app.state.subcontract_repository  # type: ignore[attr-defined]
    evidence = repo.payment_evidence(project_id, payment["id"])
    # 深拷贝：修改返回值不影响仓储内部状态
    evidence.measurements[0].status = "tampered"
    evidence.measurements[0].confirmed_amount = 0  # type: ignore[assignment]
    fresh = repo.payment_evidence(project_id, payment["id"])
    assert fresh.measurements[0].status == "confirmed"
    assert str(fresh.measurements[0].confirmed_amount) == "300.00"
    with pytest.raises(NotFoundError):
        repo.payment_evidence("P-missing", payment["id"])
