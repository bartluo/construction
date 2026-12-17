"""工程计量、结算与支付申请模块专项测试。

全部通过真实 HTTP 路由验证：计量状态机、Decimal 计算、结算依据校验、
预付款与质保金余额、发票核验、支付登记限制、统计事件与幂等。
"""

from __future__ import annotations

from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.modules.settlement import (
    InMemorySettlementRepository,
    UpstreamContract,
    UpstreamItem,
    UpstreamRecord,
)

BASE = "/api/v1/projects"
CONTRACT_ID = "sc-contract-1"
UPSTREAM_ITEM_ID = "sc-item-1"
CHANGE_ID = "change-approved-1"
VISIT_ID = "visit-approved-1"


@pytest.fixture()
def env() -> dict[str, Any]:
    client = TestClient(create_app())
    code = f"P-SET-{uuid4().hex[:8].upper()}"
    created = client.post(BASE, json={"code": code, "name": f"{code} 项目"})
    assert created.status_code == 201, created.text
    project_id = str(created.json()["data"]["id"])

    flags: dict[str, str] = {"visit_status": "approved"}
    repository = InMemorySettlementRepository(
        cost_contract_lookup=lambda _pid, cid: UpstreamContract(
            id=cid,
            code="COST-HT-001",
            name="成本合同",
            amount="800000.00",
            tax_rate="0.09",
        ),
        subcontract_contract_lookup=lambda _pid, cid: UpstreamContract(
            id=cid,
            code="SC-HT-001",
            name="分包合同",
            amount="1000000.00",
            party_name="甲分包单位",
            tax_rate="0.09",
        ),
        subcontract_item_lookup=lambda _pid, item_id: UpstreamItem(
            id=item_id,
            code="SC-LI-001",
            name="分包清单项",
            unit="m3",
            quantity="100.000",
            unit_price="100.00",
            contract_id=CONTRACT_ID,
            contract_code="SC-HT-001",
        ),
        subcontract_items_lookup=lambda _pid, cid: [
            UpstreamItem(
                id=UPSTREAM_ITEM_ID,
                code="SC-LI-001",
                name="分包清单项",
                unit="m3",
                quantity="100.000",
                unit_price="100.00",
                contract_id=cid,
                contract_code="SC-HT-001",
            )
        ],
        change_lookup=lambda _pid, record_id: UpstreamRecord(
            id=record_id,
            code="CHG-001",
            name="已批准变更",
            status="approved",
        ),
        visit_lookup=lambda _pid, record_id: UpstreamRecord(
            id=record_id,
            code="VIS-001",
            name="已确认签证",
            status=flags["visit_status"],
        ),
        document_lookup=lambda pid, record_id: UpstreamRecord(
            id=record_id,
            code="DOC-001",
            name="工程资料",
            status="archived",
        ),
        project_exists=lambda pid: client.app.state.project_repository.get(pid) is not None,
    )
    client.app.state.settlement_repository = repository
    return {
        "client": client,
        "project_id": project_id,
        "repository": repository,
        "flags": flags,
    }


def _url(env: dict[str, Any], suffix: str = "") -> str:
    return f"{BASE}/{env['project_id']}/settlements{suffix}"


def _data(response: Any, status_code: int = 200) -> dict[str, Any]:
    assert response.status_code == status_code, response.text
    return dict(response.json()["data"])


def _error(response: Any, status_code: int) -> str:
    assert response.status_code == status_code, response.text
    return str(response.json()["error"]["message"])


def _create_item(
    env: dict[str, Any], *, code: str = "MSI-001", quantity: str = "100.000"
) -> dict[str, Any]:
    return _data(
        env["client"].post(
            _url(env, "/items"),
            json={
                "code": code,
                "name": "土方开挖",
                "unit": "m3",
                "subcontract_contract_id": CONTRACT_ID,
                "subcontract_item_id": UPSTREAM_ITEM_ID,
                "contract_quantity": quantity,
                "contract_unit_price": "100.00",
            },
        ),
        201,
    )


def _confirmed_measurement(
    env: dict[str, Any], *, claimed: str = "40.000", verified: str = "40.000"
) -> tuple[dict[str, Any], dict[str, Any]]:
    client = env["client"]
    item = _create_item(env)
    measurement = _data(
        client.post(
            _url(env, "/measurements"),
            json={
                "period_start": "2026-01-01",
                "period_end": "2026-01-31",
                "claim_date": "2026-01-31",
                "subcontract_contract_id": CONTRACT_ID,
                "declarant": "申报人",
                "lines": [{"item_id": item["id"], "claimed_quantity": claimed}],
            },
        ),
        201,
    )
    line_id = measurement["lines"][0]["id"]
    _data(
        client.post(
            _url(env, f"/measurements/{measurement['id']}/submit"),
            json={"operator": "申报人"},
        )
    )
    _data(
        client.post(
            _url(env, f"/measurements/{measurement['id']}/verify-start"),
            json={"operator": "核实人"},
        )
    )
    verified_record = _data(
        client.post(
            _url(env, f"/measurements/{measurement['id']}/verify"),
            json={
                "verifier": "核实人",
                "opinion": "现场核实完成",
                "lines": [{"line_id": line_id, "verified_quantity": verified}],
            },
        )
    )
    assert verified_record["status"] == "verifying"
    _data(
        client.post(
            _url(env, f"/measurements/{measurement['id']}/review"),
            json={"reviewer": "审核人", "opinion": "审核通过"},
        )
    )
    confirmed = _data(
        client.post(
            _url(env, f"/measurements/{measurement['id']}/confirm"),
            json={"reviewer": "确认人", "opinion": "工程量确认"},
        )
    )
    assert confirmed["status"] == "confirmed"
    return item, confirmed


def _settlement_payload(env: dict[str, Any], measurement_id: str, **extra: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "subcontract_contract_id": CONTRACT_ID,
        "period_no": 1,
        "period_start": "2026-01-01",
        "period_end": "2026-01-31",
        "measurement_ids": [measurement_id],
        "tax_rate": "0.09",
        "advance_recovery_amount": "1000.00",
        "retention_amount": "500.00",
        "deductions": [{"kind": "material", "amount": "100.00", "basis": "甲供材料领用"}],
        "sources": [
            {
                "module": "change",
                "record_id": CHANGE_ID,
                "amount": "500.00",
                "quantity": "1.000",
            }
        ],
    }
    payload.update(extra)
    return payload


def _setup_settlement(env: dict[str, Any]) -> dict[str, Any]:
    client = env["client"]
    _data(
        client.post(
            _url(env, "/advances"),
            json={
                "subcontract_contract_id": CONTRACT_ID,
                "amount": "10000.00",
                "recovery_ratio": "0.5000",
            },
        ),
        201,
    )
    _data(
        client.post(
            _url(env, "/retentions"),
            json={
                "subcontract_contract_id": CONTRACT_ID,
                "ratio": "0.0500",
                "cap_amount": "5000.00",
            },
        ),
        201,
    )
    _, measurement = _confirmed_measurement(env)
    settlement = _data(
        client.post(
            _url(env, "/settlements"),
            json=_settlement_payload(env, measurement["id"]),
        ),
        201,
    )
    return {"measurement": measurement, "settlement": settlement}


def _approve_settlement(env: dict[str, Any], settlement_id: str) -> dict[str, Any]:
    client = env["client"]
    _data(
        client.post(
            _url(env, f"/settlements/{settlement_id}/submit"),
            json={"operator": "申报人"},
        )
    )
    _data(
        client.post(
            _url(env, f"/settlements/{settlement_id}/review"),
            json={"stage": "initial", "operator": "初审人", "opinion": "初审通过"},
        )
    )
    _data(
        client.post(
            _url(env, f"/settlements/{settlement_id}/review"),
            json={"stage": "review", "operator": "复审人", "opinion": "复审通过"},
        )
    )
    return _data(
        client.post(
            _url(env, f"/settlements/{settlement_id}/review"),
            json={"stage": "approve", "operator": "批准人", "opinion": "批准结算"},
        )
    )


def test_measurement_state_machine_and_decimal_calculation(env: dict[str, Any]) -> None:
    client = env["client"]
    item = _create_item(env, quantity="100.000")
    assert item["contract_amount"] == "10000.00"

    measurement = _data(
        client.post(
            _url(env, "/measurements"),
            json={
                "period_start": "2026-02-01",
                "period_end": "2026-02-28",
                "declarant": "申报人",
                "lines": [
                    {
                        "item_id": item["id"],
                        "claimed_quantity": "10.005",
                        "note": "四舍五入测试",
                    }
                ],
            },
        ),
        201,
    )
    assert measurement["total_claimed_amount"] == "1000.50"

    illegal = client.post(
        _url(env, f"/measurements/{measurement['id']}/confirm"),
        json={"reviewer": "确认人", "opinion": "不得越级确认"},
    )
    assert "不允许" in _error(illegal, 409)

    line_id = measurement["lines"][0]["id"]
    _data(
        client.post(
            _url(env, f"/measurements/{measurement['id']}/submit"),
            json={"operator": "申报人"},
        )
    )
    _data(
        client.post(
            _url(env, f"/measurements/{measurement['id']}/verify-start"),
            json={"operator": "核实人"},
        )
    )
    verified = _data(
        client.post(
            _url(env, f"/measurements/{measurement['id']}/verify"),
            json={
                "verifier": "核实人",
                "opinion": "核减 0.005",
                "lines": [{"line_id": line_id, "verified_quantity": "10.000"}],
            },
        )
    )
    assert verified["status"] == "verifying"
    assert verified["total_verified_amount"] == "1000.00"

    _data(
        client.post(
            _url(env, f"/measurements/{measurement['id']}/review"),
            json={"reviewer": "审核人", "opinion": "审核通过"},
        )
    )
    confirmed = _data(
        client.post(
            _url(env, f"/measurements/{measurement['id']}/confirm"),
            json={"reviewer": "确认人", "opinion": "确认工程量"},
        )
    )
    assert confirmed["status"] == "confirmed"
    assert confirmed["total_confirmed_quantity"] == "10.000"
    assert confirmed["total_confirmed_amount"] == "1000.00"

    repeat = client.post(
        _url(env, f"/measurements/{measurement['id']}/confirm"),
        json={"reviewer": "确认人", "opinion": "不得重复确认"},
    )
    assert "不允许" in _error(repeat, 409)


def test_settlement_decimal_calculation_and_duplicate_period(env: dict[str, Any]) -> None:
    setup = _setup_settlement(env)
    settlement = setup["settlement"]
    assert settlement["measured_amount"] == "4000.00"
    assert settlement["period_output_amount"] == "4500.00"
    assert settlement["tax_amount"] == "405.00"
    assert settlement["other_deduction_amount"] == "100.00"
    assert settlement["net_amount"] == "3305.00"
    assert settlement["sources"][0]["record_code"] == "CHG-001"

    duplicate = env["client"].post(
        _url(env, "/settlements"),
        json=_settlement_payload(env, setup["measurement"]["id"]),
    )
    assert "已存在" in _error(duplicate, 409)


def test_unapproved_visit_cannot_be_settlement_source(env: dict[str, Any]) -> None:
    env["flags"]["visit_status"] = "draft"
    _, measurement = _confirmed_measurement(env)
    response = env["client"].post(
        _url(env, "/settlements"),
        json=_settlement_payload(
            env,
            measurement["id"],
            sources=[
                {
                    "module": "visit",
                    "record_id": VISIT_ID,
                    "amount": "100.00",
                    "quantity": "1.000",
                }
            ],
        ),
    )
    assert "未确认" in _error(response, 422)


def test_approval_applies_advance_and_retention_balances(env: dict[str, Any]) -> None:
    client = env["client"]
    setup = _setup_settlement(env)
    settlement_id = setup["settlement"]["id"]

    advances = list(client.get(_url(env, "/advances")).json()["data"])
    retentions = list(client.get(_url(env, "/retentions")).json()["data"])
    assert advances[0]["remaining_amount"] == "10000.00"
    assert retentions[0]["balance"] == "5000.00"

    approved = _approve_settlement(env, settlement_id)
    assert approved["status"] == "approved"
    assert approved["approved_amount"] == "3305.00"

    advances = list(client.get(_url(env, "/advances")).json()["data"])
    retentions = list(client.get(_url(env, "/retentions")).json()["data"])
    assert advances[0]["recovered_amount"] == "1000.00"
    assert advances[0]["remaining_amount"] == "9000.00"
    assert len(advances[0]["records"]) == 1
    assert retentions[0]["cumulative_retained"] == "500.00"
    assert retentions[0]["balance"] == "4500.00"


def test_invoice_verification_and_delete_guard(env: dict[str, Any]) -> None:
    client = env["client"]
    setup = _setup_settlement(env)
    settlement = _approve_settlement(env, setup["settlement"]["id"])

    invoice = _data(
        client.post(
            _url(env, "/invoices"),
            json={
                "invoice_no": "INV-202601-001",
                "issued_on": "2026-02-01",
                "amount_ex_tax": "3000.00",
                "tax_rate": "0.0900",
                "tax_amount": "270.00",
                "amount_incl_tax": "3270.00",
                "issuer": "甲分包单位",
                "receiver": "总承包单位",
                "settlement_id": settlement["id"],
            },
        ),
        201,
    )
    assert invoice["amount_difference"] == "35.00"

    verified = _data(
        client.post(
            _url(env, f"/invoices/{invoice['id']}/verify"),
            json={
                "status": "verified",
                "verifier": "税务管理员",
                "opinion": "内部登记完成",
            },
        )
    )
    assert verified["verify_status"] == "verified"

    blocked = client.delete(_url(env, f"/invoices/{invoice['id']}"))
    assert "核验" in _error(blocked, 409)


def test_payment_flow_and_manual_paid_registration(env: dict[str, Any]) -> None:
    client = env["client"]
    setup = _setup_settlement(env)
    settlement = _approve_settlement(env, setup["settlement"]["id"])

    payment = _data(
        client.post(
            _url(env, "/payments"),
            json={
                "settlement_id": settlement["id"],
                "payee_name": "甲分包单位",
                "payee_account_no": "6222021234567890123",
                "apply_amount": "2000.00",
            },
        ),
        201,
    )
    assert payment["status"] == "draft"

    excess = client.post(
        _url(env, "/payments"),
        json={
            "settlement_id": settlement["id"],
            "payee_name": "甲分包单位",
            "payee_account_no": "6222021234567890123",
            "apply_amount": "2000.00",
        },
    )
    assert "超过" in _error(excess, 422)

    _data(
        client.post(
            _url(env, f"/payments/{payment['id']}/submit"),
            json={"operator": "申报人"},
        )
    )
    _data(
        client.post(
            _url(env, f"/payments/{payment['id']}/review"),
            json={"stage": "review", "operator": "审核人", "opinion": "支付审核通过"},
        )
    )
    approved = _data(
        client.post(
            _url(env, f"/payments/{payment['id']}/review"),
            json={"stage": "approve", "operator": "批准人", "opinion": "批准支付"},
        )
    )
    assert approved["approved_amount"] == "2000.00"

    pending = _data(
        client.post(
            _url(env, f"/payments/{payment['id']}/start"),
            json={"operator": "出纳"},
        )
    )
    assert pending["status"] == "payment_pending"

    invalid_record = client.post(
        _url(env, f"/payments/{payment['id']}/paid"),
        json={"paid_on": "2026-02-05", "operator": "出纳", "note": "太短"},
    )
    assert invalid_record.status_code == 422

    paid = _data(
        client.post(
            _url(env, f"/payments/{payment['id']}/paid"),
            json={
                "paid_on": "2026-02-05",
                "operator": "出纳",
                "paid_amount": "2000.00",
                "voucher_no": "PAY-20260205-001",
            },
        )
    )
    assert paid["status"] == "paid"
    assert paid["paid_amount"] == "2000.00"

    refreshed = _data(client.get(_url(env, f"/settlements/{settlement['id']}")))
    statistics = _data(client.get(_url(env, "/statistics")))
    assert refreshed["cumulative_paid_amount"] == "2000.00"
    assert statistics["unpaid_balance"] == "1305.00"


def test_statistics_events_and_project_isolation(env: dict[str, Any]) -> None:
    client = env["client"]
    setup = _setup_settlement(env)
    _approve_settlement(env, setup["settlement"]["id"])

    statistics = _data(client.get(_url(env, "/statistics")))
    assert statistics["settlement_count"] == 1
    assert statistics["cumulative_approved_amount"] == "3305.00"

    events = list(client.get(_url(env, "/events")).json()["data"])
    actions = [event["action"] for event in events]
    assert "confirm" in actions
    assert "review_approve" in actions

    other = client.post(BASE, json={"code": f"P-OTHER-{uuid4().hex[:6]}", "name": "隔离项目"})
    assert other.status_code == 201
    other_id = other.json()["data"]["id"]
    other_list = client.get(f"{BASE}/{other_id}/settlements/settlements")
    assert other_list.status_code == 200, other_list.text
    assert other_list.json()["data"] == []


def test_idempotent_item_creation(env: dict[str, Any]) -> None:
    payload = {
        "code": "MSI-IDEM",
        "name": "幂等清单项",
        "unit": "m2",
        "subcontract_contract_id": CONTRACT_ID,
        "contract_quantity": "20.000",
        "contract_unit_price": "50.00",
        "idempotency_key": "item-idem-001",
    }
    first = _data(env["client"].post(_url(env, "/items"), json=payload), 201)
    second = _data(env["client"].post(_url(env, "/items"), json=payload), 201)
    assert first["id"] == second["id"]


def _new_measurement(
    env: dict[str, Any], items: list[dict[str, Any]], claims: list[str]
) -> dict[str, Any]:
    assert len(items) == len(claims)
    lines = [
        {"item_id": item["id"], "claimed_quantity": quantity}
        for item, quantity in zip(items, claims, strict=True)
    ]
    return _data(
        env["client"].post(
            _url(env, "/measurements"),
            json={
                "period_start": "2026-03-01",
                "period_end": "2026-03-31",
                "declarant": "申报人",
                "lines": lines,
            },
        ),
        201,
    )


def _measurement_line_id(measurement: dict[str, Any], item_id: str) -> str:
    return str(next(line["id"] for line in measurement["lines"] if line["item_id"] == item_id))


def _start_verifying(env: dict[str, Any], measurement: dict[str, Any]) -> dict[str, Any]:
    _data(
        env["client"].post(
            _url(env, f"/measurements/{measurement['id']}/submit"),
            json={"operator": "申报人"},
        )
    )
    return _data(
        env["client"].post(
            _url(env, f"/measurements/{measurement['id']}/verify-start"),
            json={"operator": "核实人"},
        )
    )


def _verify_lines(
    env: dict[str, Any], measurement: dict[str, Any], specs: list[tuple[str, str]]
) -> dict[str, Any]:
    return _data(
        env["client"].post(
            _url(env, f"/measurements/{measurement['id']}/verify"),
            json={
                "verifier": "核实人",
                "opinion": "现场核实完成",
                "lines": [
                    {"line_id": line_id, "verified_quantity": quantity}
                    for line_id, quantity in specs
                ],
            },
        )
    )


def _review(env: dict[str, Any], measurement: dict[str, Any]) -> dict[str, Any]:
    return _data(
        env["client"].post(
            _url(env, f"/measurements/{measurement['id']}/review"),
            json={"reviewer": "审核人", "opinion": "复核通过"},
        )
    )


def _confirm(env: dict[str, Any], measurement: dict[str, Any]) -> dict[str, Any]:
    return _data(
        env["client"].post(
            _url(env, f"/measurements/{measurement['id']}/confirm"),
            json={"reviewer": "确认人", "opinion": "确认工程量"},
        )
    )


def _snapshot(
    env: dict[str, Any], measurement_id: str, item_ids: list[str]
) -> dict[str, Any]:
    client = env["client"]
    events_response = client.get(
        _url(env, f"/events?entity_type=measurement&entity_id={measurement_id}")
    )
    assert events_response.status_code == 200, events_response.text
    return {
        "measurement": _data(client.get(_url(env, f"/measurements/{measurement_id}"))),
        "items": {
            item_id: _data(client.get(_url(env, f"/items/{item_id}"))) for item_id in item_ids
        },
        "events": list(events_response.json()["data"]),
    }


def _actions(snapshot: dict[str, Any]) -> list[str]:
    return [str(event["action"]) for event in snapshot["events"]]


def _force_status(env: dict[str, Any], measurement_id: str, status: str) -> None:
    env["repository"]._pd(env["project_id"]).measurements[measurement_id].status = status


def _drop_verification_line(env: dict[str, Any], measurement_id: str) -> None:
    measurement = env["repository"]._pd(env["project_id"]).measurements[measurement_id]
    assert measurement.verification is not None
    measurement.verification.lines.pop()


def test_review_without_verification_record_rejected(env: dict[str, Any]) -> None:
    client = env["client"]
    item = _create_item(env, code="MSI-REVIEW-NO-VERIFY")
    measurement = _new_measurement(env, [item], ["10.000"])
    _start_verifying(env, measurement)
    before = _snapshot(env, measurement["id"], [item["id"]])

    response = client.post(
        _url(env, f"/measurements/{measurement['id']}/review"),
        json={"reviewer": "审核人", "opinion": "复核通过"},
    )
    assert "未完成现场核实" in _error(response, 422)

    after = _snapshot(env, measurement["id"], [item["id"]])
    assert after == before
    assert after["measurement"]["status"] == "verifying"
    assert after["measurement"]["verification"] is None
    assert after["measurement"]["review"] is None
    assert after["items"][item["id"]]["cumulative_confirmed_quantity"] == "0.000"
    assert after["items"][item["id"]]["cumulative_confirmed_amount"] == "0.00"
    assert "review" not in _actions(after)


def test_confirm_without_verification_record_rejected(env: dict[str, Any]) -> None:
    client = env["client"]
    item = _create_item(env, code="MSI-CONFIRM-NO-VERIFY")
    measurement = _new_measurement(env, [item], ["10.000"])
    _start_verifying(env, measurement)
    _force_status(env, measurement["id"], "reviewed")
    before = _snapshot(env, measurement["id"], [item["id"]])

    response = client.post(
        _url(env, f"/measurements/{measurement['id']}/confirm"),
        json={"reviewer": "确认人", "opinion": "确认工程量"},
    )
    assert "未完成现场核实" in _error(response, 422)

    after = _snapshot(env, measurement["id"], [item["id"]])
    assert after == before
    assert after["measurement"]["status"] == "reviewed"
    assert after["measurement"]["verification"] is None
    assert after["measurement"]["lines"][0]["confirmed_quantity"] == "0.000"
    assert after["items"][item["id"]]["cumulative_confirmed_quantity"] == "0.000"
    assert "confirm" not in _actions(after)


def test_verify_missing_line_rejected_and_state_unchanged(env: dict[str, Any]) -> None:
    client = env["client"]
    first = _create_item(env, code="MSI-MISSING-A")
    second = _create_item(env, code="MSI-MISSING-B")
    measurement = _new_measurement(env, [first, second], ["10.000", "20.000"])
    _start_verifying(env, measurement)
    before = _snapshot(env, measurement["id"], [first["id"], second["id"]])
    first_line_id = _measurement_line_id(measurement, first["id"])

    response = client.post(
        _url(env, f"/measurements/{measurement['id']}/verify"),
        json={
            "verifier": "核实人",
            "opinion": "现场核实完成",
            "lines": [{"line_id": first_line_id, "verified_quantity": "10.000"}],
        },
    )
    assert "覆盖全部计量行" in _error(response, 422)

    after = _snapshot(env, measurement["id"], [first["id"], second["id"]])
    assert after == before
    assert after["measurement"]["verification"] is None
    assert [line["verified_quantity"] for line in after["measurement"]["lines"]] == [
        "0.000",
        "0.000",
    ]
    assert _actions(after) == ["create", "submit", "start_verifying"]


def test_verify_duplicate_line_rejected_and_state_unchanged(env: dict[str, Any]) -> None:
    client = env["client"]
    first = _create_item(env, code="MSI-DUP-A")
    second = _create_item(env, code="MSI-DUP-B")
    measurement = _new_measurement(env, [first, second], ["10.000", "20.000"])
    _start_verifying(env, measurement)
    before = _snapshot(env, measurement["id"], [first["id"], second["id"]])
    first_line_id = _measurement_line_id(measurement, first["id"])

    response = client.post(
        _url(env, f"/measurements/{measurement['id']}/verify"),
        json={
            "verifier": "核实人",
            "opinion": "现场核实完成",
            "lines": [
                {"line_id": first_line_id, "verified_quantity": "10.000"},
                {"line_id": first_line_id, "verified_quantity": "10.000"},
            ],
        },
    )
    assert "重复核实" in _error(response, 422)

    after = _snapshot(env, measurement["id"], [first["id"], second["id"]])
    assert after == before
    assert after["measurement"]["verification"] is None
    assert after["measurement"]["total_verified_quantity"] == "0.000"
    assert "verify" not in _actions(after)


def test_verify_unknown_line_rejected_and_state_unchanged(env: dict[str, Any]) -> None:
    client = env["client"]
    item = _create_item(env, code="MSI-UNKNOWN-LINE")
    measurement = _new_measurement(env, [item], ["10.000"])
    _start_verifying(env, measurement)
    before = _snapshot(env, measurement["id"], [item["id"]])

    response = client.post(
        _url(env, f"/measurements/{measurement['id']}/verify"),
        json={
            "verifier": "核实人",
            "opinion": "现场核实完成",
            "lines": [{"line_id": "unknown-line", "verified_quantity": "1.000"}],
        },
    )
    assert "不存在" in _error(response, 404)

    after = _snapshot(env, measurement["id"], [item["id"]])
    assert after == before
    assert after["measurement"]["verification"] is None
    assert after["measurement"]["lines"][0]["verified_quantity"] == "0.000"
    assert "verify" not in _actions(after)


def test_verify_zero_quantity_is_explicitly_recorded(env: dict[str, Any]) -> None:
    first = _create_item(env, code="MSI-ZERO-A")
    second = _create_item(env, code="MSI-ZERO-B")
    measurement = _new_measurement(env, [first, second], ["10.000", "20.000"])
    _start_verifying(env, measurement)
    first_line_id = _measurement_line_id(measurement, first["id"])
    second_line_id = _measurement_line_id(measurement, second["id"])

    verified = _verify_lines(
        env, measurement, [(first_line_id, "0.000"), (second_line_id, "20.000")]
    )
    record = verified["verification"]
    assert verified["status"] == "verifying"
    assert record is not None
    assert {line["id"]: line["verified_quantity"] for line in record["lines"]} == {
        first_line_id: "0.000",
        second_line_id: "20.000",
    }
    assert {line["id"]: line["verified_amount"] for line in record["lines"]} == {
        first_line_id: "0.00",
        second_line_id: "2000.00",
    }
    assert verified["total_verified_quantity"] == "20.000"
    assert verified["total_verified_amount"] == "2000.00"
    assert [line["verified_quantity"] for line in verified["lines"]] == ["0.000", "20.000"]
    assert verified["total_confirmed_quantity"] == "0.000"

    snapshot = _snapshot(env, measurement["id"], [first["id"], second["id"]])
    assert _actions(snapshot) == ["create", "submit", "start_verifying", "verify"]
    assert snapshot["items"][first["id"]]["cumulative_confirmed_quantity"] == "0.000"
    assert snapshot["items"][second["id"]]["cumulative_confirmed_quantity"] == "0.000"


def test_full_verification_then_review_and_confirm_succeeds(env: dict[str, Any]) -> None:
    first = _create_item(env, code="MSI-FULL-A")
    second = _create_item(env, code="MSI-FULL-B")
    measurement = _new_measurement(env, [first, second], ["10.000", "20.000"])
    _start_verifying(env, measurement)
    first_line_id = _measurement_line_id(measurement, first["id"])
    second_line_id = _measurement_line_id(measurement, second["id"])
    _verify_lines(env, measurement, [(first_line_id, "10.000"), (second_line_id, "20.000")])

    reviewed = _review(env, measurement)
    assert reviewed["status"] == "reviewed"
    assert reviewed["review"]["reviewer"] == "审核人"
    assert reviewed["review"]["opinion"] == "复核通过"

    confirmed = _confirm(env, measurement)
    assert confirmed["status"] == "confirmed"
    assert confirmed["verification"] is not None
    assert len(confirmed["verification"]["lines"]) == 2
    assert confirmed["review"] is not None
    assert [line["confirmed_quantity"] for line in confirmed["lines"]] == ["10.000", "20.000"]
    assert [line["confirmed_amount"] for line in confirmed["lines"]] == ["1000.00", "2000.00"]
    assert confirmed["total_confirmed_quantity"] == "30.000"
    assert confirmed["total_confirmed_amount"] == "3000.00"

    snapshot = _snapshot(env, measurement["id"], [first["id"], second["id"]])
    assert _actions(snapshot) == [
        "create",
        "submit",
        "start_verifying",
        "verify",
        "review",
        "confirm",
    ]
    assert snapshot["items"][first["id"]]["cumulative_confirmed_quantity"] == "10.000"
    assert snapshot["items"][first["id"]]["cumulative_confirmed_amount"] == "1000.00"
    assert snapshot["items"][second["id"]]["cumulative_confirmed_quantity"] == "20.000"
    assert snapshot["items"][second["id"]]["cumulative_confirmed_amount"] == "2000.00"


def test_confirm_quantity_comes_from_verified_quantity(env: dict[str, Any]) -> None:
    first = _create_item(env, code="MSI-VERIFY-A")
    second = _create_item(env, code="MSI-VERIFY-B")
    measurement = _new_measurement(env, [first, second], ["10.000", "20.000"])
    _start_verifying(env, measurement)
    first_line_id = _measurement_line_id(measurement, first["id"])
    second_line_id = _measurement_line_id(measurement, second["id"])
    _verify_lines(env, measurement, [(first_line_id, "8.000"), (second_line_id, "18.000")])
    _review(env, measurement)

    confirmed = _confirm(env, measurement)
    assert [line["claimed_quantity"] for line in confirmed["lines"]] == ["10.000", "20.000"]
    assert [line["verified_quantity"] for line in confirmed["lines"]] == ["8.000", "18.000"]
    assert [line["confirmed_quantity"] for line in confirmed["lines"]] == ["8.000", "18.000"]
    assert [line["confirmed_amount"] for line in confirmed["lines"]] == ["800.00", "1800.00"]
    assert confirmed["total_confirmed_quantity"] == "26.000"
    assert confirmed["total_confirmed_amount"] == "2600.00"

    snapshot = _snapshot(env, measurement["id"], [first["id"], second["id"]])
    assert snapshot["items"][first["id"]]["cumulative_confirmed_quantity"] == "8.000"
    assert snapshot["items"][first["id"]]["cumulative_confirmed_amount"] == "800.00"
    assert snapshot["items"][second["id"]]["cumulative_confirmed_quantity"] == "18.000"
    assert snapshot["items"][second["id"]]["cumulative_confirmed_amount"] == "1800.00"


def test_failed_verification_keeps_measured_and_cumulative_state(env: dict[str, Any]) -> None:
    client = env["client"]
    main_item = _create_item(env, code="MSI-ACC-MAIN")
    base = _new_measurement(env, [main_item], ["5.000"])
    _start_verifying(env, base)
    base_line_id = _measurement_line_id(base, main_item["id"])
    _verify_lines(env, base, [(base_line_id, "5.000")])
    _review(env, base)
    _confirm(env, base)

    other_item = _create_item(env, code="MSI-ACC-OTHER")
    measurement = _new_measurement(env, [main_item, other_item], ["5.000", "3.000"])
    _start_verifying(env, measurement)
    before = _snapshot(env, measurement["id"], [main_item["id"], other_item["id"]])
    other_line_id = _measurement_line_id(measurement, other_item["id"])

    response = client.post(
        _url(env, f"/measurements/{measurement['id']}/verify"),
        json={
            "verifier": "核实人",
            "opinion": "现场核实完成",
            "lines": [{"line_id": other_line_id, "verified_quantity": "3.000"}],
        },
    )
    assert "覆盖全部计量行" in _error(response, 422)

    after = _snapshot(env, measurement["id"], [main_item["id"], other_item["id"]])
    assert after == before
    assert after["measurement"]["status"] == "verifying"
    assert after["measurement"]["verification"] is None
    assert [line["verified_quantity"] for line in after["measurement"]["lines"]] == [
        "0.000",
        "0.000",
    ]
    assert after["items"][main_item["id"]]["cumulative_confirmed_quantity"] == "5.000"
    assert after["items"][main_item["id"]]["cumulative_confirmed_amount"] == "500.00"
    assert after["items"][other_item["id"]]["cumulative_confirmed_quantity"] == "0.000"
    assert _actions(after) == ["create", "submit", "start_verifying"]


def test_duplicate_confirm_rejected_without_double_accumulation(env: dict[str, Any]) -> None:
    client = env["client"]
    item = _create_item(env, code="MSI-DUP-CONFIRM")
    measurement = _new_measurement(env, [item], ["10.000"])
    _start_verifying(env, measurement)
    line_id = _measurement_line_id(measurement, item["id"])
    _verify_lines(env, measurement, [(line_id, "9.000")])
    _review(env, measurement)
    confirmed = _confirm(env, measurement)
    assert confirmed["total_confirmed_quantity"] == "9.000"
    before = _snapshot(env, measurement["id"], [item["id"]])

    response = client.post(
        _url(env, f"/measurements/{measurement['id']}/confirm"),
        json={"reviewer": "确认人", "opinion": "不得重复确认"},
    )
    assert "不允许" in _error(response, 409)

    after = _snapshot(env, measurement["id"], [item["id"]])
    assert after == before
    assert after["measurement"]["status"] == "confirmed"
    assert after["measurement"]["total_confirmed_quantity"] == "9.000"
    assert after["measurement"]["total_confirmed_amount"] == "900.00"
    assert after["items"][item["id"]]["cumulative_confirmed_quantity"] == "9.000"
    assert after["items"][item["id"]]["cumulative_confirmed_amount"] == "900.00"
    assert _actions(after) == [
        "create",
        "submit",
        "start_verifying",
        "verify",
        "review",
        "confirm",
    ]


def test_review_rechecks_verification_coverage(env: dict[str, Any]) -> None:
    client = env["client"]
    first = _create_item(env, code="MSI-RECHECK-A")
    second = _create_item(env, code="MSI-RECHECK-B")
    measurement = _new_measurement(env, [first, second], ["10.000", "20.000"])
    _start_verifying(env, measurement)
    first_line_id = _measurement_line_id(measurement, first["id"])
    second_line_id = _measurement_line_id(measurement, second["id"])
    _verify_lines(env, measurement, [(first_line_id, "10.000"), (second_line_id, "20.000")])
    _drop_verification_line(env, measurement["id"])
    before = _snapshot(env, measurement["id"], [first["id"], second["id"]])

    response = client.post(
        _url(env, f"/measurements/{measurement['id']}/review"),
        json={"reviewer": "审核人", "opinion": "复核通过"},
    )
    assert "覆盖全部计量行" in _error(response, 422)

    after = _snapshot(env, measurement["id"], [first["id"], second["id"]])
    assert after == before
    assert after["measurement"]["status"] == "verifying"
    assert after["measurement"]["review"] is None
    assert len(after["measurement"]["verification"]["lines"]) == 1
    assert "review" not in _actions(after)


def test_confirm_rechecks_verification_coverage(env: dict[str, Any]) -> None:
    client = env["client"]
    first = _create_item(env, code="MSI-CONFIRM-CHECK-A")
    second = _create_item(env, code="MSI-CONFIRM-CHECK-B")
    measurement = _new_measurement(env, [first, second], ["10.000", "20.000"])
    _start_verifying(env, measurement)
    first_line_id = _measurement_line_id(measurement, first["id"])
    second_line_id = _measurement_line_id(measurement, second["id"])
    _verify_lines(env, measurement, [(first_line_id, "10.000"), (second_line_id, "20.000")])
    _force_status(env, measurement["id"], "reviewed")
    _drop_verification_line(env, measurement["id"])
    before = _snapshot(env, measurement["id"], [first["id"], second["id"]])

    response = client.post(
        _url(env, f"/measurements/{measurement['id']}/confirm"),
        json={"reviewer": "确认人", "opinion": "确认工程量"},
    )
    assert "覆盖全部计量行" in _error(response, 422)

    after = _snapshot(env, measurement["id"], [first["id"], second["id"]])
    assert after == before
    assert after["measurement"]["status"] == "reviewed"
    assert after["measurement"]["total_confirmed_quantity"] == "0.000"
    assert [line["confirmed_quantity"] for line in after["measurement"]["lines"]] == [
        "0.000",
        "0.000",
    ]
    assert after["items"][first["id"]]["cumulative_confirmed_quantity"] == "0.000"
    assert after["items"][second["id"]]["cumulative_confirmed_quantity"] == "0.000"
    assert "confirm" not in _actions(after)


def _duplicate_verification_line(env: dict[str, Any], measurement_id: str) -> None:
    measurement = env["repository"]._pd(env["project_id"]).measurements[measurement_id]
    assert measurement.verification is not None
    assert measurement.verification.lines
    measurement.verification.lines.append(measurement.verification.lines[0])


def _replace_verification_line_id(env: dict[str, Any], measurement_id: str) -> None:
    measurement = env["repository"]._pd(env["project_id"]).measurements[measurement_id]
    assert measurement.verification is not None
    assert measurement.verification.lines
    measurement.verification.lines[0].id = "unknown-record-line"


def _create_priced_item(
    env: dict[str, Any], *, item_id: str, code: str, unit_price: str
) -> dict[str, Any]:
    env["repository"]._subcontract_item_lookup = lambda _pid, passed_id: UpstreamItem(
        id=passed_id,
        code=code,
        name="舍入测试清单项",
        unit="m3",
        quantity="100.000",
        unit_price=unit_price,
        contract_id=CONTRACT_ID,
        contract_code="SC-HT-001",
    )
    return _data(
        env["client"].post(
            _url(env, "/items"),
            json={
                "code": code,
                "name": "舍入测试清单项",
                "unit": "m3",
                "subcontract_contract_id": CONTRACT_ID,
                "subcontract_item_id": item_id,
                "contract_quantity": "100.000",
                "contract_unit_price": unit_price,
            },
        ),
        201,
    )


def test_verify_negative_quantity_rejected_and_state_unchanged(env: dict[str, Any]) -> None:
    client = env["client"]
    item = _create_item(env, code="MSI-NEGATIVE-VERIFY")
    measurement = _new_measurement(env, [item], ["10.000"])
    _start_verifying(env, measurement)
    before = _snapshot(env, measurement["id"], [item["id"]])
    line_id = _measurement_line_id(measurement, item["id"])

    response = client.post(
        _url(env, f"/measurements/{measurement['id']}/verify"),
        json={
            "verifier": "核实人",
            "opinion": "现场核实完成",
            "lines": [{"line_id": line_id, "verified_quantity": "-0.001"}],
        },
    )
    assert response.status_code == 422, response.text

    after = _snapshot(env, measurement["id"], [item["id"]])
    assert after == before
    assert after["measurement"]["verification"] is None
    assert after["measurement"]["lines"][0]["verified_quantity"] == "0.000"
    assert after["items"][item["id"]]["cumulative_confirmed_quantity"] == "0.000"
    assert "verify" not in _actions(after)


def test_review_rejects_duplicate_verification_record_line(env: dict[str, Any]) -> None:
    client = env["client"]
    item = _create_item(env, code="MSI-DUP-RECORD")
    measurement = _new_measurement(env, [item], ["10.000"])
    _start_verifying(env, measurement)
    line_id = _measurement_line_id(measurement, item["id"])
    _verify_lines(env, measurement, [(line_id, "10.000")])
    _duplicate_verification_line(env, measurement["id"])
    before = _snapshot(env, measurement["id"], [item["id"]])

    response = client.post(
        _url(env, f"/measurements/{measurement['id']}/review"),
        json={"reviewer": "审核人", "opinion": "复核通过"},
    )
    assert "重复" in _error(response, 422)

    after = _snapshot(env, measurement["id"], [item["id"]])
    assert after == before
    assert after["measurement"]["status"] == "verifying"
    assert after["measurement"]["review"] is None
    assert len(after["measurement"]["verification"]["lines"]) == 2
    assert "review" not in _actions(after)


def test_confirm_rejects_unknown_verification_record_line(env: dict[str, Any]) -> None:
    client = env["client"]
    item = _create_item(env, code="MSI-UNKNOWN-RECORD")
    measurement = _new_measurement(env, [item], ["10.000"])
    _start_verifying(env, measurement)
    line_id = _measurement_line_id(measurement, item["id"])
    _verify_lines(env, measurement, [(line_id, "10.000")])
    _force_status(env, measurement["id"], "reviewed")
    _replace_verification_line_id(env, measurement["id"])
    before = _snapshot(env, measurement["id"], [item["id"]])

    response = client.post(
        _url(env, f"/measurements/{measurement['id']}/confirm"),
        json={"reviewer": "确认人", "opinion": "确认工程量"},
    )
    assert "不属于当前计量申报" in _error(response, 422)

    after = _snapshot(env, measurement["id"], [item["id"]])
    assert after == before
    assert after["measurement"]["status"] == "reviewed"
    assert after["measurement"]["total_confirmed_quantity"] == "0.000"
    assert after["items"][item["id"]]["cumulative_confirmed_quantity"] == "0.000"
    assert "confirm" not in _actions(after)


def test_verification_and_confirmation_amounts_use_round_half_up(env: dict[str, Any]) -> None:
    item = _create_priced_item(
        env, item_id="round-half-up-item", code="MSI-ROUND-HALF-UP", unit_price="0.10"
    )
    assert item["contract_unit_price"] == "0.10"
    measurement = _new_measurement(env, [item], ["1.250"])
    _start_verifying(env, measurement)
    line_id = _measurement_line_id(measurement, item["id"])

    verified = _verify_lines(env, measurement, [(line_id, "1.250")])
    assert verified["lines"][0]["verified_amount"] == "0.13"
    assert verified["verification"]["lines"][0]["verified_amount"] == "0.13"
    assert verified["verification"]["total_verified_amount"] == "0.13"

    _review(env, measurement)
    confirmed = _confirm(env, measurement)
    assert confirmed["lines"][0]["confirmed_amount"] == "0.13"
    assert confirmed["total_confirmed_amount"] == "0.13"

    snapshot = _snapshot(env, measurement["id"], [item["id"]])
    assert snapshot["items"][item["id"]]["cumulative_confirmed_quantity"] == "1.250"
    assert snapshot["items"][item["id"]]["cumulative_confirmed_amount"] == "0.13"
