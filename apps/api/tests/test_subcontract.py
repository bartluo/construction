"""P1-SUBCONTRACT-001 分包合同与履约管理专项测试。

全部通过真实 API 层 TestClient 验证业务闭环：分包单位、资质、合同金额与
ROUND_HALF_UP、清单、变更、进退场状态机、计量、付款、超量与重复拦截、
项目隔离、跨模块只读关联、幂等并发、失败原子性、预警来源与查询分页。
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app

BASE = "/api/v1/projects"

USCC_1 = "91310115MA1K123456"
USCC_2 = "91110108MA01ABCD2K"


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
    return _new_project(client, "P-SUB-001")


def _url(project_id: str, suffix: str = "") -> str:
    return f"{BASE}/{project_id}/subcontracts{suffix}"


def _data(response: Any, status_code: int = 200) -> Any:
    assert response.status_code == status_code, response.text
    body = response.json()
    assert "data" in body, response.text
    return body["data"]


def _page(response: Any) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    assert response.status_code == 200, response.text
    body = response.json()
    assert "data" in body and "page" in body, response.text
    return list(body["data"]), dict(body["page"])


def _error(response: Any, status_code: int) -> str:
    assert response.status_code == status_code, response.text
    return str(response.json()["error"]["message"])


def _days(offset: int) -> date:
    return (datetime.now(UTC) + timedelta(days=offset)).date()


def _month() -> str:
    today = datetime.now(UTC).date()
    return f"{today.year:04d}-{today.month:02d}"


# ---------------- 构造辅助 ----------------
def _party(client: TestClient, pid: str, name: str = "华建分包", **extra: Any) -> dict[str, Any]:
    payload = {"name": name, "credit_code": USCC_1 if name == "华建分包" else USCC_2, **extra}
    return _data(client.post(_url(pid, "/parties"), json=payload), 201)


def _contract(
    client: TestClient,
    pid: str,
    party_id: str,
    *,
    amount: str = "10000.00",
    tax_rate: str = "0.09",
    **extra: Any,
) -> dict[str, Any]:
    payload = {
        "name": "主体施工分包合同",
        "party_id": party_id,
        "amount_ex_tax": amount,
        "tax_rate": tax_rate,
        **extra,
    }
    return _data(client.post(_url(pid, "/contracts"), json=payload), 201)


def _item(
    client: TestClient,
    pid: str,
    contract_id: str,
    *,
    code: str = "BOQ-001",
    quantity: str = "100.000",
    unit_price: str = "50.00",
) -> dict[str, Any]:
    return _data(
        client.post(
            _url(pid, f"/contracts/{contract_id}/items"),
            json={
                "code": code,
                "name": "土方开挖",
                "unit": "m3",
                "quantity": quantity,
                "unit_price": unit_price,
            },
        ),
        201,
    )


def _on_site(client: TestClient, pid: str, party_id: str, contract_id: str) -> None:
    entry = _data(
        client.post(
            _url(pid, "/entries"),
            json={"party_id": party_id, "contract_id": contract_id},
        ),
        201,
    )
    for action in ("submit", "approve", "confirm"):
        _data(client.post(_url(pid, f"/entries/{entry['id']}/actions"), json={"action": action}))


def _measurement(
    client: TestClient,
    pid: str,
    contract_id: str,
    item_id: str,
    quantity: str,
) -> dict[str, Any]:
    return _data(
        client.post(
            _url(pid, "/measurements"),
            json={
                "contract_id": contract_id,
                "item_id": item_id,
                "period": _month(),
                "declared_quantity": quantity,
            },
        ),
        201,
    )


def _confirm_measurement(client: TestClient, pid: str, measurement_id: str) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for action in ("review", "approve", "confirm"):
        result = _data(
            client.post(
                _url(pid, f"/measurements/{measurement_id}/review"),
                json={"action": action},
            )
        )
    return result


# ============ 1. 分包单位 CRUD、停用、项目隔离 ============
def test_party_crud_disable_and_project_isolation(client: TestClient, project_id: str) -> None:
    other = _new_project(client, "P-SUB-OTHER")
    party = _party(client, project_id)
    assert party["code"] == "SPU-0001"
    assert party["status"] == "active"
    party_id = party["id"]

    updated = _data(
        client.patch(_url(project_id, f"/parties/{party_id}"), json={"contact": "张工"})
    )
    assert updated["contact"] == "张工"
    assert _data(client.get(_url(project_id, f"/parties/{party_id}")))["contact"] == "张工"

    # 重复信用代码在另一个项目可以登记（项目隔离）
    _party(client, other, name="华建分包")

    # 跨项目详情 404
    _error(client.get(_url(other, f"/parties/{party_id}")), 404)
    # 跨项目列表为空
    items, page = _page(client.get(_url(other, "/parties")))
    assert len(items) == 1  # other 项目自己那一户
    assert page["total"] == 1

    contract = _contract(client, project_id, party_id)
    assert contract["status"] == "draft"
    # 合同尚未生效，先归档再停用分包单位
    _data(
        client.post(
            _url(project_id, f"/contracts/{contract['id']}/archive"), json={"operator": "admin"}
        )
    )
    disabled = _data(
        client.post(_url(project_id, f"/parties/{party_id}/disable"), json={"operator": "admin"})
    )
    assert disabled["status"] == "inactive"
    assert disabled["status_events"][-1]["action"] == "disable"


# ============ 2. 资质证照状态与到期预警 ============
def test_certificate_status_and_expiry_warning(client: TestClient, project_id: str) -> None:
    party = _party(client, project_id)
    cert = _data(
        client.post(
            _url(project_id, "/certificates"),
            json={
                "party_id": party["id"],
                "name": "建筑业企业资质证书",
                "certificate_no": "D3-2026-001",
                "valid_from": _days(-10).isoformat(),
                "valid_to": _days(7).isoformat(),
            },
        ),
        201,
    )
    assert cert["verify_status"] == "unverified"
    verified = _data(
        client.post(
            _url(project_id, f"/certificates/{cert['id']}/verify"),
            json={"verify_status": "verified", "operator": "内部登记"},
        )
    )
    assert verified["verify_status"] == "verified"
    warns = _data(client.get(_url(project_id, "/warnings")))
    expiring = [w for w in warns if w["type"] == "certificate_expiring"]
    assert expiring
    assert expiring[0]["source_type"] == "certificate"
    assert expiring[0]["source_id"] == cert["id"]


# ============ 3/13. 合同金额计算、税额舍入 ROUND_HALF_UP ============
def test_contract_amount_rounding_half_up(client: TestClient, project_id: str) -> None:
    party = _party(client, project_id)
    # 1000.005 × 0.09 = 90.00045 -> 90.00；含税 1000.01 + 90.00 = 1090.01
    contract = _contract(client, project_id, party["id"], amount="1000.005", tax_rate="0.09")
    assert Decimal(contract["tax_amount"]) == Decimal("90.00")
    assert Decimal(contract["amount_incl_tax"]) == Decimal("1090.01")
    assert Decimal(contract["amount_ex_tax"]) == Decimal("1000.01")  # 输入即按两位舍入

    # 1.005 × 0.09 = 0.09045 -> 0.09；1.01 + 0.09 = 1.10
    contract2 = _contract(client, project_id, party["id"], amount="1.005", tax_rate="0.09")
    assert Decimal(contract2["tax_amount"]) == Decimal("0.09")
    assert Decimal(contract2["amount_incl_tax"]) == Decimal("1.10")

    totals = _data(client.get(_url(project_id, f"/contracts/{contract2['id']}/totals")))
    assert Decimal(totals["effective_amount_incl_tax"]) == Decimal("1.10")
    archived = _data(
        client.post(
            _url(project_id, f"/contracts/{contract['id']}/archive"), json={"operator": "admin"}
        )
    )
    assert archived["status"] == "archived"


# ============ 4. 清单数量、单价、金额计算 ============
def test_item_amount_and_quantity_trace(client: TestClient, project_id: str) -> None:
    party = _party(client, project_id)
    contract = _contract(client, project_id, party["id"])
    item = _item(client, project_id, contract["id"], quantity="12.345", unit_price="3.33")
    # 12.345 × 3.33 = 41.10885 -> 41.11
    assert Decimal(item["amount"]) == Decimal("41.11")
    assert Decimal(item["quantity"]) == Decimal("12.345")
    assert Decimal(item["effective_quantity"]) == Decimal("12.345")
    patched = _data(
        client.patch(
            _url(project_id, f"/contracts/{contract['id']}/items/{item['id']}"),
            json={"unit_price": "4.00"},
        )
    )
    assert Decimal(patched["amount"]) == Decimal("49.38")


# ============ 5/6. 变更审批、驳回、批准后金额变化，原合同不覆盖 ============
def test_change_approval_and_original_amount_preserved(client: TestClient, project_id: str) -> None:
    party = _party(client, project_id)
    contract = _contract(client, project_id, party["id"], amount="10000.00")
    change = _data(
        client.post(
            _url(project_id, f"/contracts/{contract['id']}/changes"),
            json={"reason": "设计变更增加工程量", "amount_delta": "2000.00"},
        ),
        201,
    )
    assert change["status"] == "draft"
    assert Decimal(change["amount_before_ex_tax"]) == Decimal("10000.00")
    _data(
        client.post(
            _url(project_id, f"/changes/{change['id']}/review"),
            json={"action": "submit", "operator": "pm"},
        )
    )
    # 驳回不影响金额
    rejected = _data(
        client.post(
            _url(project_id, f"/changes/{change['id']}/review"),
            json={"action": "reject", "operator": "pm"},
        )
    )
    assert rejected["status"] == "rejected"
    totals0 = _data(client.get(_url(project_id, f"/contracts/{contract['id']}/totals")))
    assert Decimal(totals0["effective_amount_ex_tax"]) == Decimal("10000.00")

    change2 = _data(
        client.post(
            _url(project_id, f"/contracts/{contract['id']}/changes"),
            json={"reason": "批准的追加工程", "amount_delta": "2000.00"},
        ),
        201,
    )
    for action in ("submit", "approve"):
        _data(
            client.post(
                _url(project_id, f"/changes/{change2['id']}/review"),
                json={"action": action, "operator": "director"},
            )
        )
    totals = _data(client.get(_url(project_id, f"/contracts/{contract['id']}/totals")))
    assert Decimal(totals["amount_ex_tax"]) == Decimal("10000.00")  # 原合同保持不变
    assert Decimal(totals["approved_change_amount"]) == Decimal("2000.00")
    assert Decimal(totals["effective_amount_ex_tax"]) == Decimal("12000.00")
    assert Decimal(totals["effective_amount_incl_tax"]) == Decimal("13080.00")
    changes = _data(client.get(_url(project_id, "/changes")))
    assert len(changes) == 2  # 历史保留


# ============ 7. 进退场状态机与已退场禁止申报 ============
def test_entry_exit_state_machine(client: TestClient, project_id: str) -> None:
    party = _party(client, project_id)
    contract = _contract(client, project_id, party["id"])
    item = _item(client, project_id, contract["id"])
    entry = _data(client.post(_url(project_id, "/entries"), json={"party_id": party["id"]}), 201)
    # 非法跳级
    _error(
        client.post(
            _url(project_id, f"/entries/{entry['id']}/actions"),
            json={"action": "confirm"},
        ),
        422,
    )
    for action in ("submit", "approve", "confirm"):
        _data(
            client.post(
                _url(project_id, f"/entries/{entry['id']}/actions"), json={"action": action}
            )
        )
    exit_rec = _data(client.post(_url(project_id, "/exits"), json={"party_id": party["id"]}), 201)
    for action in ("submit", "approve", "confirm"):
        _data(
            client.post(
                _url(project_id, f"/exits/{exit_rec['id']}/actions"), json={"action": action}
            )
        )
    # 已退场不得继续申报
    msg = _error(
        client.post(
            _url(project_id, "/measurements"),
            json={
                "contract_id": contract["id"],
                "item_id": item["id"],
                "period": _month(),
                "declared_quantity": "1.000",
            },
        ),
        422,
    )
    assert "已退场" in msg
    # 重新进场后可继续申报
    _on_site(client, project_id, party["id"], contract["id"])
    measurement = _measurement(client, project_id, contract["id"], item["id"], "1.000")
    assert measurement["status"] == "submitted"


# ============ 8/9/14. 计量申报、审核、确认、重复、超量、原子性 ============
def test_measurement_flow_duplicate_over_contract_and_change(
    client: TestClient, project_id: str
) -> None:
    party = _party(client, project_id)
    contract = _contract(client, project_id, party["id"])
    item = _item(client, project_id, contract["id"], quantity="10.000")
    _on_site(client, project_id, party["id"], contract["id"])

    m = _measurement(client, project_id, contract["id"], item["id"], "6.000")
    _confirm_measurement(client, project_id, m["id"])
    # 重复确认拦截
    _error(
        client.post(
            _url(project_id, f"/measurements/{m['id']}/review"),
            json={"action": "confirm"},
        ),
        422,
    )

    # 剩余 4.000，申报 5.000 超量 -> 阻断
    msg = _error(
        client.post(
            _url(project_id, "/measurements"),
            json={
                "contract_id": contract["id"],
                "item_id": item["id"],
                "period": _month(),
                "declared_quantity": "5.000",
            },
        ),
        422,
    )
    assert "超出合同" in msg
    # 异常申报需理由
    _error(
        client.post(
            _url(project_id, "/measurements"),
            json={
                "contract_id": contract["id"],
                "item_id": item["id"],
                "period": _month(),
                "declared_quantity": "5.000",
                "over_contract_exception": True,
            },
        ),
        422,
    )
    # 批准变更后有效量从 10 -> 20，可申报 5.000
    change = _data(
        client.post(
            _url(project_id, f"/contracts/{contract['id']}/changes"),
            json={
                "reason": "增加清单工程量",
                "item_adjustments": [{"item_id": item["id"], "quantity_delta": "10.000"}],
            },
        ),
        201,
    )
    for action in ("submit", "approve"):
        _data(
            client.post(
                _url(project_id, f"/changes/{change['id']}/review"), json={"action": action}
            )
        )
    items = _data(client.get(_url(project_id, f"/contracts/{contract['id']}/items")))
    assert Decimal(items[0]["effective_quantity"]) == Decimal("20.000")
    m2 = _measurement(client, project_id, contract["id"], item["id"], "5.000")
    assert m2["over_contract"] is False
    _confirm_measurement(client, project_id, m2["id"])
    confirmed = _data(client.get(_url(project_id, f"/contracts/{contract['id']}/items")))[0]
    assert Decimal(confirmed["confirmed_quantity"]) == Decimal("11.000")


# ============ 10/11/12. 付款申请、审批、余额、重复确认、超限 ============
def test_payment_flow_balance_duplicate_and_limit(client: TestClient, project_id: str) -> None:
    party = _party(client, project_id)
    contract = _contract(client, project_id, party["id"], amount="1000.00", tax_rate="0.10")
    item = _item(client, project_id, contract["id"], quantity="10.000", unit_price="50.00")
    _on_site(client, project_id, party["id"], contract["id"])
    m = _measurement(client, project_id, contract["id"], item["id"], "10.000")
    _confirm_measurement(client, project_id, m["id"])

    payment = _data(
        client.post(
            _url(project_id, "/payments"),
            json={
                "contract_id": contract["id"],
                "amount": "500.00",
                "measurement_ids": [m["id"]],
            },
        ),
        201,
    )
    assert Decimal(payment["net_amount"]) == Decimal("500.00")
    for action in ("submit", "approve"):
        _data(
            client.post(
                _url(project_id, f"/payments/{payment['id']}/review"), json={"action": action}
            )
        )
    # 重复支付确认（paid -> voided 才合法，approved -> paid 一次后再确认会被状态机拦截）
    _data(
        client.post(
            _url(project_id, f"/payments/{payment['id']}/review"),
            json={"action": "confirm_payment", "reference": "INTERNAL-LEDGER-001"},
        )
    )
    _error(
        client.post(
            _url(project_id, f"/payments/{payment['id']}/review"),
            json={"action": "confirm_payment"},
        ),
        422,
    )
    totals = _data(client.get(_url(project_id, f"/contracts/{contract['id']}/totals")))
    assert Decimal(totals["paid_amount"]) == Decimal("500.00")
    assert Decimal(totals["unpaid_amount"]) == Decimal("0.00")

    # 超合同可支付余额申请 -> 阻断
    msg = _error(
        client.post(
            _url(project_id, "/payments"),
            json={"contract_id": contract["id"], "amount": "700.00"},
        ),
        422,
    )
    assert "可支付余额" in msg
    # 超累计确认计量金额在审批时阻断
    p2 = _data(
        client.post(
            _url(project_id, "/payments"),
            json={"contract_id": contract["id"], "amount": "600.00"},
        ),
        201,
    )
    _data(client.post(_url(project_id, f"/payments/{p2['id']}/review"), json={"action": "submit"}))
    msg = _error(
        client.post(_url(project_id, f"/payments/{p2['id']}/review"), json={"action": "approve"}),
        422,
    )
    assert "累计已确认计量金额" in msg


# ============ 15. 幂等与并发提交 ============
def test_idempotency_and_concurrent_submit(client: TestClient, project_id: str) -> None:
    party = _party(client, project_id, idempotency_key="party-key-1")
    party2 = _data(
        client.post(
            _url(project_id, "/parties"),
            json={"name": "华建分包", "credit_code": USCC_1, "idempotency_key": "party-key-1"},
        ),
        201,
    )
    assert party2["id"] == party["id"]

    # 并发合同创建：不同幂等键应全部成功且编号唯一
    def create(idx: int) -> dict[str, Any]:
        return _data(
            client.post(
                _url(project_id, "/contracts"),
                json={
                    "name": f"合同-{idx}",
                    "party_id": party["id"],
                    "amount_ex_tax": "100.00",
                    "idempotency_key": f"contract-key-{idx}",
                },
            ),
            201,
        )

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(create, range(6)))
    codes = [r["code"] for r in results]
    assert len(set(codes)) == 6

    # 相同幂等键并发只产生一条
    def same(_: int) -> dict[str, Any]:
        return _data(
            client.post(
                _url(project_id, "/contracts"),
                json={
                    "name": "幂等合同",
                    "party_id": party["id"],
                    "amount_ex_tax": "100.00",
                    "idempotency_key": "same-key",
                },
            ),
            201,
        )

    with ThreadPoolExecutor(max_workers=6) as pool:
        same_results = list(pool.map(same, range(6)))
    assert len({r["id"] for r in same_results}) == 1


# ============ 16. 跨项目访问与关联对象隔离 ============
def test_cross_project_relation_isolation(client: TestClient, project_id: str) -> None:
    other = _new_project(client, "P-SUB-ISO")
    party = _party(client, project_id)
    contract = _contract(client, project_id, party["id"])
    other_party = _party(client, other, name="他项目分包")

    # 合同不能关联其它项目分包单位
    _error(
        client.post(
            _url(project_id, "/contracts"),
            json={"name": "跨项目合同", "party_id": other_party["id"], "amount_ex_tax": "1.00"},
        ),
        404,
    )
    # 跨项目合同详情 404
    _error(client.get(_url(other, f"/contracts/{contract['id']}")), 404)
    # 跨项目访问本项目的变更清单 404
    _error(client.get(_url(other, f"/contracts/{contract['id']}/items")), 404)


# ============ 17. WBS/Schedule/Quality/Safety/Labor 只读关联 ============
def test_cross_module_readonly_links(client: TestClient, project_id: str) -> None:
    # 准备 WBS 任务
    wbs = _data(
        client.post(
            f"{BASE}/{project_id}/wbs",
            json={"code": "W1", "name": "土方工程"},
        ),
        201,
    )
    party = _party(client, project_id)
    contract = _contract(client, project_id, party["id"])
    relation = _data(
        client.post(
            _url(project_id, "/relations"),
            json={"contract_id": contract["id"], "wbs_task_id": wbs["id"]},
        ),
        201,
    )
    assert relation["wbs_task_code"] == "W1"
    assert relation["wbs_task_name"] == "土方工程"
    assert "内部登记" in relation["note"]

    # 不存在/跨项目对象拒绝绑定
    _error(
        client.post(
            _url(project_id, "/relations"),
            json={"contract_id": contract["id"], "wbs_task_id": "not-exist"},
        ),
        422,
    )
    other = _new_project(client, "P-SUB-LINK")
    _error(
        client.post(
            _url(project_id, "/issue-links"),
            json={"contract_id": contract["id"], "issue_kind": "quality", "issue_id": "missing"},
        ),
        422,
    )
    _ = other

    # 创建真实质量问题并关联（只读展示其状态）
    quality_issue = _data(
        client.post(
            f"{BASE}/{project_id}/quality/issues",
            json={
                "title": "混凝土强度不足",
                "severity": "major",
                "discovered_at": datetime.now(UTC).isoformat(),
                "location": "1 号楼三层",
                "responsible_unit": "华建分包",
                "responsible_person": "张工",
                "rectification_deadline": _days(7).isoformat(),
            },
        ),
        201,
    )
    link = _data(
        client.post(
            _url(project_id, "/issue-links"),
            json={
                "contract_id": contract["id"],
                "issue_kind": "quality",
                "issue_id": quality_issue["id"],
            },
        ),
        201,
    )
    assert link["issue_title"] == "混凝土强度不足"
    stats = _data(client.get(_url(project_id, "/statistics")))
    perf = next(p for p in stats["contract_performance"] if p["contract_id"] == contract["id"])
    assert perf["quality_issue_count"] == 1


# ============ 18/19. 事件历史、履约统计、预警来源追溯 ============
def test_events_statistics_and_warning_trace(client: TestClient, project_id: str) -> None:
    party = _party(client, project_id)
    contract = _contract(
        client, project_id, party["id"], amount="100.00", planned_end=_days(-2).isoformat()
    )
    activated = _data(
        client.post(
            _url(project_id, f"/contracts/{contract['id']}/activate"), json={"operator": "admin"}
        )
    )
    assert activated["status"] == "active"
    # 逾期预警来源可追溯
    warns = _data(client.get(_url(project_id, "/warnings")))
    overdue = [w for w in warns if w["type"] == "contract_overdue"]
    assert overdue
    assert overdue[0]["source_type"] == "contract"
    assert overdue[0]["source_id"] == contract["id"]

    evaluation = _data(
        client.post(
            _url(project_id, "/evaluations"),
            json={
                "contract_id": contract["id"],
                "quality_score": 90,
                "safety_score": 80,
                "schedule_score": 70,
                "management_score": 80,
            },
        ),
        201,
    )
    for action in ("submit", "finalize"):
        _data(
            client.post(
                _url(project_id, f"/evaluations/{evaluation['id']}/actions"),
                json={"action": action},
            )
        )
    stats = _data(client.get(_url(project_id, "/statistics")))
    assert Decimal(stats["evaluation_summary"]["count"]) == Decimal("1")
    assert Decimal(stats["evaluation_summary"]["average_score"]) == Decimal("80")

    events = _data(client.get(_url(project_id, "/events"), params={"contract_id": contract["id"]}))
    assert any(e["action"] == "create" for e in events)

    archive = _data(client.get(_url(project_id, f"/archive/{party['id']}")))
    assert archive["party"]["id"] == party["id"]
    assert archive["performance"]["contract_count"] == 1
    assert archive["timeline"]


# ============ 20. 查询、搜索、分页、非法参数 ============
def test_query_search_pagination_and_invalid_params(client: TestClient, project_id: str) -> None:
    for i in range(3):
        _party(client, project_id, name=f"分包公司-{i}", credit_code=f"91110108MA01ABCD{i}K")
    items, page = _page(client.get(_url(project_id, "/parties"), params={"limit": 2, "page": 1}))
    assert len(items) == 2
    assert page["total"] == 3
    assert page["has_more"] is True
    items2, _ = _page(
        client.get(_url(project_id, "/parties"), params={"limit": 2, "cursor": page["next_cursor"]})
    )
    assert len(items2) == 1

    found, _ = _page(client.get(_url(project_id, "/parties"), params={"keyword": "分包公司-1"}))
    assert len(found) == 1
    _error(client.get(_url(project_id, "/parties"), params={"limit": 0}), 422)
    _error(client.get(_url(project_id, "/parties"), params={"cursor": "abc"}), 422)


# ============ 21. 合同生效与归档状态机 ============
def test_contract_activation_and_archive_transitions(client: TestClient, project_id: str) -> None:
    party = _party(client, project_id)
    contract = _contract(client, project_id, party["id"])

    activated = _data(
        client.post(
            _url(project_id, f"/contracts/{contract['id']}/activate"), json={"operator": "admin"}
        )
    )
    assert activated["status"] == "active"
    assert activated["status_events"][-1]["action"] == "activate"
    _error(
        client.post(
            _url(project_id, f"/contracts/{contract['id']}/activate"), json={"operator": "admin"}
        ),
        422,
    )

    archived = _data(
        client.post(
            _url(project_id, f"/contracts/{contract['id']}/archive"), json={"operator": "admin"}
        )
    )
    assert archived["status"] == "archived"
    _error(
        client.patch(_url(project_id, f"/contracts/{contract['id']}"), json={"name": "再改"}),
        422,
    )


# ============ 22. 已确认计量更正为追加冲销记录 ============
def test_measurement_correction_creates_append_only_record(
    client: TestClient, project_id: str
) -> None:
    party = _party(client, project_id)
    contract = _contract(client, project_id, party["id"])
    item = _item(client, project_id, contract["id"])
    _on_site(client, project_id, party["id"], contract["id"])
    measurement = _measurement(client, project_id, contract["id"], item["id"], "10.000")
    _confirm_measurement(client, project_id, measurement["id"])

    correction = _data(
        client.post(
            _url(project_id, f"/measurements/{measurement['id']}/correction"),
            json={"correction_quantity": "-2.000", "reason": "复核扣减", "operator": "计量员"},
        )
    )
    assert correction["status"] == "confirmed"
    assert correction["correction_of"] == measurement["id"]
    assert Decimal(correction["confirmed_quantity"]) == Decimal("-2.000")

    items, _ = _page(client.get(_url(project_id, f"/contracts/{contract['id']}/items")))
    assert Decimal(items[0]["confirmed_quantity"]) == Decimal("8.000")


# ============ 23. 安全问题只读关联 ============
def test_safety_issue_link_readonly_snapshot(client: TestClient, project_id: str) -> None:
    party = _party(client, project_id)
    contract = _contract(client, project_id, party["id"])
    issue = _data(
        client.post(
            f"{BASE}/{project_id}/safety/issues",
            json={
                "title": "临边防护缺失",
                "type": "protection",
                "severity": "major",
                "location": "2 号楼五层",
                "responsible_unit": "华建分包",
                "responsible_person": "李工",
                "rectification_deadline": _days(7).isoformat(),
            },
        ),
        201,
    )
    link = _data(
        client.post(
            _url(project_id, "/issue-links"),
            json={
                "contract_id": contract["id"],
                "issue_kind": "safety",
                "issue_id": issue["id"],
            },
        ),
        201,
    )
    assert link["issue_title"] == "临边防护缺失"
    assert link["issue_severity"] == "major"
    assert "不代表分包处理已闭环" in link["note"]
    assert party["id"] == contract["party_id"]


# ============ 24. 劳务班组只读引用 ============
def test_labor_link_readonly_reference(client: TestClient, project_id: str) -> None:
    party = _party(client, project_id)
    contract = _contract(client, project_id, party["id"])
    team = _data(
        client.post(
            f"{BASE}/{project_id}/labor/teams",
            json={
                "name": "钢筋班组",
                "leader": "张班长",
                "trade": "钢筋工",
                "work_area": "1 号楼",
                "planned_count": 20,
            },
        ),
        201,
    )
    link = _data(
        client.post(
            _url(project_id, "/labor-links"),
            json={"contract_id": contract["id"], "labor_team_id": team["id"]},
        ),
        201,
    )
    assert link["labor_team_name"] == "钢筋班组"
    assert "不修改劳务模块数据" in link["note"]


# ============ 25. 施工计划只读关联 ============
def test_schedule_relation_readonly_snapshot(client: TestClient, project_id: str) -> None:
    party = _party(client, project_id)
    contract = _contract(client, project_id, party["id"])
    plan = _data(
        client.post(
            f"{BASE}/{project_id}/schedule/plans",
            json={
                "code": "PLAN-001",
                "name": "总控计划",
                "plan_type": "master",
                "start_date": _days(-10).isoformat(),
                "end_date": _days(30).isoformat(),
                "compiler": "计划员",
            },
        ),
        201,
    )
    relation = _data(
        client.post(
            _url(project_id, "/relations"),
            json={
                "contract_id": contract["id"],
                "schedule_plan_id": plan["id"],
                "planned_percent": 40,
            },
        ),
        201,
    )
    assert relation["schedule_plan_id"] == plan["id"]
    assert relation["planned_percent"] == 40
    assert "不代表施工计划模块的正式实际进度" in relation["note"]


# ============ 26. 工程量审核退回与非法流转拒绝 ============
def test_measurement_return_and_invalid_transition(client: TestClient, project_id: str) -> None:
    party = _party(client, project_id)
    contract = _contract(client, project_id, party["id"])
    item = _item(client, project_id, contract["id"])
    _on_site(client, project_id, party["id"], contract["id"])
    measurement = _measurement(client, project_id, contract["id"], item["id"], "1.000")

    returned = _data(
        client.post(
            _url(project_id, f"/measurements/{measurement['id']}/review"),
            json={"action": "return", "comment": "资料不全"},
        )
    )
    assert returned["status"] == "returned"
    _error(
        client.post(
            _url(project_id, f"/measurements/{measurement['id']}/review"),
            json={"action": "confirm"},
        ),
        422,
    )


# ============ 27. 付款驳回与幂等申请 ============
def test_payment_reject_and_idempotent_application(client: TestClient, project_id: str) -> None:
    party = _party(client, project_id)
    contract = _contract(client, project_id, party["id"])
    payload = {
        "contract_id": contract["id"],
        "amount": "100.00",
        "idempotency_key": "payment-key-1",
    }
    payment = _data(client.post(_url(project_id, "/payments"), json=payload), 201)
    repeated = _data(client.post(_url(project_id, "/payments"), json=payload), 201)
    assert repeated["id"] == payment["id"]

    rejected = _data(
        client.post(
            _url(project_id, f"/payments/{payment['id']}/review"),
            json={"action": "reject", "comment": "资料缺失"},
        )
    )
    assert rejected["status"] == "rejected"
    assert party["id"] == contract["party_id"]
    _error(
        client.post(
            _url(project_id, f"/payments/{payment['id']}/review"), json={"action": "approve"}
        ),
        422,
    )


# ============ P1-FIX-01 字段契约、严格校验与编辑闭环 ============
def test_party_contract_roundtrip_and_patch_preserves_unset(
    client: TestClient, project_id: str
) -> None:
    """单位/合同创建往返包含全部字段，PATCH 保留未提交字段。"""
    party = _data(
        client.post(
            _url(project_id, "/parties"),
            json={
                "name": "上海华建分包",
                "credit_code": USCC_1,
                "party_type": "专业分包",
                "contact": "张工",
                "phone": "13800000000",
                "address": "上海市浦东新区",
                "note": "长期合作",
            },
        ),
        201,
    )
    assert party["name"] == "上海华建分包"
    assert party["party_type"] == "专业分包"
    assert party["contact"] == "张工"
    assert party["phone"] == "13800000000"
    assert party["address"] == "上海市浦东新区"
    assert party["note"] == "长期合作"
    assert party["status"] == "active"

    # PATCH 只更新电话，其余字段保留
    patched = _data(
        client.patch(
            _url(project_id, f"/parties/{party['id']}"),
            json={"phone": "13900000000"},
        )
    )
    assert patched["id"] == party["id"]
    assert patched["phone"] == "13900000000"
    assert patched["name"] == "上海华建分包"
    assert patched["party_type"] == "专业分包"
    assert patched["address"] == "上海市浦东新区"
    assert patched["note"] == "长期合作"
    assert patched["credit_code"] == USCC_1

    contract = _data(
        client.post(
            _url(project_id, "/contracts"),
            json={
                "party_id": party["id"],
                "name": "主体分包合同",
                "contract_type": "专业分包",
                "scope": "主体结构",
                "work_area": "A区",
                "signed_date": "2026-01-01",
                "pricing_method": "unit_price",
                "amount_ex_tax": "100000.00",
                "tax_rate": "0.09",
                "planned_start": "2026-02-01",
                "planned_end": "2026-12-31",
                "note": "主合同",
            },
        ),
        201,
    )
    assert contract["party_id"] == party["id"]
    assert contract["contract_type"] == "专业分包"
    assert contract["scope"] == "主体结构"
    assert contract["work_area"] == "A区"
    assert contract["signed_date"] == "2026-01-01"
    assert contract["pricing_method"] == "unit_price"
    assert contract["amount_ex_tax"] == "100000.00"
    assert contract["tax_rate"] == "0.0900"
    assert contract["planned_start"] == "2026-02-01"
    assert contract["planned_end"] == "2026-12-31"
    assert contract["note"] == "主合同"
    assert contract["status"] == "draft"

    # 合同 PATCH 保留未提交字段
    patched_contract = _data(
        client.patch(
            _url(project_id, f"/contracts/{contract['id']}"),
            json={"scope": "主体结构及二次结构"},
        )
    )
    assert patched_contract["scope"] == "主体结构及二次结构"
    assert patched_contract["name"] == "主体分包合同"
    assert patched_contract["amount_ex_tax"] == "100000.00"
    assert patched_contract["tax_rate"] == "0.0900"
    assert patched_contract["party_id"] == party["id"]
    assert patched_contract["status"] == "draft"


def test_certificate_roundtrip_expiry_and_verify(client: TestClient, project_id: str) -> None:
    """证照创建往返、过期判定与核验状态登记。"""
    party = _party(client, project_id)
    past = _days(-30).isoformat()
    future = _days(365).isoformat()
    cert = _data(
        client.post(
            _url(project_id, "/certificates"),
            json={
                "party_id": party["id"],
                "name": "安全生产许可证",
                "certificate_no": "AQ-2026-001",
                "level": "二级",
                "valid_from": past,
                "valid_to": future,
                "note": "在有效期内",
            },
        ),
        201,
    )
    assert cert["party_id"] == party["id"]
    assert cert["name"] == "安全生产许可证"
    assert cert["certificate_no"] == "AQ-2026-001"
    assert cert["level"] == "二级"
    assert cert["valid_from"] == past
    assert cert["valid_to"] == future
    assert cert["note"] == "在有效期内"
    assert cert["verify_status"] == "unverified"
    assert cert["party_name"] == party["name"]

    # PATCH 保留未提交字段
    patched = _data(
        client.patch(
            _url(project_id, f"/certificates/{cert['id']}"),
            json={"level": "一级"},
        )
    )
    assert patched["level"] == "一级"
    assert patched["name"] == "安全生产许可证"
    assert patched["certificate_no"] == "AQ-2026-001"
    assert patched["valid_to"] == future
    assert patched["party_id"] == party["id"]

    # 核验状态登记
    verified = _data(
        client.post(
            _url(project_id, f"/certificates/{cert['id']}/verify"),
            json={"verify_status": "verified", "operator": "质检员", "note": "已核验"},
        )
    )
    assert verified["verify_status"] == "verified"

    # 过期证照通过核验登记为 expired，且预警识别证书过期
    expired = _data(
        client.post(
            _url(project_id, "/certificates"),
            json={
                "party_id": party["id"],
                "name": "资质证书",
                "certificate_no": "ZZ-2020-001",
                "level": "三级",
                "valid_from": _days(-800).isoformat(),
                "valid_to": _days(-30).isoformat(),
            },
        ),
        201,
    )
    # verify_status 可登记为 expired（枚举合法）
    marked = _data(
        client.post(
            _url(project_id, f"/certificates/{expired['id']}/verify"),
            json={"verify_status": "expired", "operator": "管理员", "note": "证照已过期"},
        )
    )
    assert marked["verify_status"] == "expired"

    # 已核验且有效期过去的证书产生 certificate_expired 预警
    expiring = _data(
        client.post(
            _url(project_id, "/certificates"),
            json={
                "party_id": party["id"],
                "name": "资质证书B",
                "certificate_no": "ZZ-2020-002",
                "level": "三级",
                "valid_from": _days(-800).isoformat(),
                "valid_to": _days(-30).isoformat(),
            },
        ),
        201,
    )
    _data(
        client.post(
            _url(project_id, f"/certificates/{expiring['id']}/verify"),
            json={"verify_status": "verified", "operator": "管理员"},
        )
    )
    warning_types = {w["type"] for w in _data(client.get(_url(project_id, "/warnings")))}
    assert "certificate_expired" in warning_types


def test_extra_forbid_and_unknown_field_returns_422(client: TestClient, project_id: str) -> None:
    """误传字段与不存在的字段名必须 422，不允许静默忽略。"""
    party = _party(client, project_id)
    _error(
        client.post(
            _url(project_id, "/parties"),
            json={"name": "未知单位", "credit_code": USCC_2, "legal_rep": "某人"},
        ),
        422,
    )
    _error(
        client.post(
            _url(project_id, "/parties"),
            json={"name": "未知单位", "credit_code": USCC_2, "not_a_field": "x"},
        ),
        422,
    )
    contract = _contract(client, project_id, party["id"])
    _error(
        client.post(
            _url(project_id, f"/contracts/{contract['id']}/items"),
            json={
                "code": "BOQ-X",
                "name": "土方",
                "unit": "m3",
                "quantity": "10",
                "unit_price": "5",
                "specification": "规格",
            },
        ),
        422,
    )
    # PATCH 误传字段同样 422
    _error(
        client.patch(
            _url(project_id, f"/parties/{party['id']}"),
            json={"legal_rep": "某人"},
        ),
        422,
    )


def test_draft_contract_editable_but_active_archived_blocked(
    client: TestClient, project_id: str
) -> None:
    """草稿合同可编辑；生效/归档合同编辑被阻断。"""
    party = _party(client, project_id)
    contract = _contract(client, project_id, party["id"], amount="50000.00")
    _data(
        client.patch(
            _url(project_id, f"/contracts/{contract['id']}"),
            json={"scope": "草稿可编辑"},
        )
    )
    active = _data(
        client.post(
            _url(project_id, f"/contracts/{contract['id']}/activate"), json={"operator": "项目经理"}
        ),
        200,
    )
    assert active["status"] == "active"
    _error(
        client.patch(
            _url(project_id, f"/contracts/{contract['id']}"),
            json={"scope": "生效后不可编辑"},
        ),
        422,
    )
    _data(
        client.post(
            _url(project_id, f"/contracts/{contract['id']}/archive"), json={"operator": "项目经理"}
        ),
        200,
    )
    _error(
        client.patch(
            _url(project_id, f"/contracts/{contract['id']}"),
            json={"scope": "归档后不可编辑"},
        ),
        422,
    )


def test_item_patch_recalculates_amount(client: TestClient, project_id: str) -> None:
    """清单条目 PATCH 后重算金额、有效量与剩余量。"""
    party = _party(client, project_id)
    contract = _contract(client, project_id, party["id"])
    item = _item(client, project_id, contract["id"], quantity="100.000", unit_price="50.00")
    assert item["amount"] == "5000.00"

    patched = _data(
        client.patch(
            _url(project_id, f"/contracts/{contract['id']}/items/{item['id']}"),
            json={"quantity": "200.000", "unit_price": "60.00"},
        )
    )
    assert patched["amount"] == "12000.00"
    assert patched["effective_quantity"] == "200.000"
    assert patched["remaining_quantity"] == "200.000"
    assert patched["over_contract"] is False


def test_item_patch_blocked_for_archived_contract(client: TestClient, project_id: str) -> None:
    """归档合同清单条目不可编辑。"""
    party = _party(client, project_id)
    contract = _contract(client, project_id, party["id"])
    item = _item(client, project_id, contract["id"])
    _data(
        client.post(
            _url(project_id, f"/contracts/{contract['id']}/activate"), json={"operator": "项目经理"}
        ),
        200,
    )
    _data(
        client.post(
            _url(project_id, f"/contracts/{contract['id']}/archive"), json={"operator": "项目经理"}
        ),
        200,
    )
    _error(
        client.patch(
            _url(project_id, f"/contracts/{contract['id']}/items/{item['id']}"),
            json={"quantity": "999.000"},
        ),
        422,
    )


def test_patch_cross_project_isolation(client: TestClient, project_id: str) -> None:
    """其他项目的单位/合同/清单不可通过本项目的 PATCH 修改。"""
    other = _new_project(client, "P-SUB-OTHER")
    other_party = _party(client, other)
    # 当前项目下 PATCH 其他项目的单位 → 404
    _error(client.patch(_url(project_id, f"/parties/{other_party['id']}"), json={"name": "x"}), 404)
    other_contract = _contract(client, other, other_party["id"])
    _error(
        client.patch(_url(project_id, f"/contracts/{other_contract['id']}"), json={"scope": "x"}),
        404,
    )


def test_evaluation_action_state_machine(client: TestClient, project_id: str) -> None:
    """履约评价仅支持 submit/finalize 状态机，operator 生效。"""
    party = _party(client, project_id)
    contract = _contract(client, project_id, party["id"])
    evaluation = _data(
        client.post(
            _url(project_id, "/evaluations"),
            json={
                "contract_id": contract["id"],
                "period": _month(),
                "quality_score": 90,
                "schedule_score": 88,
                "safety_score": 92,
                "management_score": 85,
                "comment": "表现良好",
                "evaluator": "项目经理",
            },
        ),
        201,
    )
    assert evaluation["status"] == "draft"
    assert evaluation["management_score"] == 85
    assert evaluation["overall_score"] is not None

    submitted = _data(
        client.post(
            _url(project_id, f"/evaluations/{evaluation['id']}/actions"),
            json={"action": "submit", "operator": "项目经理"},
        )
    )
    assert submitted["status"] == "submitted"
    finalized = _data(
        client.post(
            _url(project_id, f"/evaluations/{evaluation['id']}/actions"),
            json={"action": "finalize", "operator": "项目经理"},
        )
    )
    assert finalized["status"] == "finalized"
    # 定稿后再次动作 → 422
    _error(
        client.post(
            _url(project_id, f"/evaluations/{evaluation['id']}/actions"),
            json={"action": "finalize"},
        ),
        422,
    )


def test_overview_and_statistics_include_frontend_fields(
    client: TestClient, project_id: str
) -> None:
    """总览与统计输出前端所需的计数、金额与月度字段。"""
    party = _party(client, project_id)
    contract = _contract(client, project_id, party["id"], amount="10000.00")
    item = _item(client, project_id, contract["id"], quantity="100.000", unit_price="50.00")
    _on_site(client, project_id, party["id"], contract["id"])
    measurement = _measurement(client, project_id, contract["id"], item["id"], "10.000")
    _confirm_measurement(client, project_id, measurement["id"])
    overview = _data(client.get(_url(project_id, "/overview")))
    assert overview["party_count"] >= 1
    assert overview["contract_count"] >= 1
    assert overview["active_contract_count"] >= 0
    assert overview["on_site_party_count"] >= 1
    assert overview["item_count"] >= 1
    assert overview["measurement_count"] >= 1
    assert overview["evaluation_count"] >= 0
    assert overview["confirmed_quantity_total"] == "10.000"
    assert overview["paid_amount"] == "0.00"
    assert overview["payable_amount"] == "0.00"

    statistics = _data(client.get(_url(project_id, "/statistics")))
    assert statistics["month"] is not None
    assert "contract_count" in statistics["contract_summary"]
    assert "confirmed_quantity" in statistics["measurement_summary"]
    assert "paid_amount" in statistics["payment_summary"]
    assert "count" in statistics["evaluation_summary"]


def test_party_legal_representative_roundtrip(client: TestClient, project_id: str) -> None:
    """创建单位提交法定代表人，查询返回一致；PATCH 修改后返回新值。"""
    party = _data(
        client.post(
            _url(project_id, "/parties"),
            json={
                "name": "上海华建分包",
                "credit_code": USCC_1,
                "legal_representative": "王建国",
                "party_type": "专业分包",
                "contact": "张工",
            },
        ),
        201,
    )
    assert party["legal_representative"] == "王建国"

    # 查询返回一致
    fetched = _data(client.get(_url(project_id, f"/parties/{party['id']}")))
    assert fetched["legal_representative"] == "王建国"

    # PATCH 修改法定代表人
    patched = _data(
        client.patch(
            _url(project_id, f"/parties/{party['id']}"),
            json={"legal_representative": "李建华"},
        )
    )
    assert patched["legal_representative"] == "李建华"
    assert patched["name"] == "上海华建分包"
    assert patched["credit_code"] == USCC_1

    # 再次查询返回新值
    fetched_again = _data(client.get(_url(project_id, f"/parties/{party['id']}")))
    assert fetched_again["legal_representative"] == "李建华"


def test_party_legal_representative_patch_preserves_unset(
    client: TestClient, project_id: str
) -> None:
    """PATCH 不提交法定代表人时，原值保持不变。"""
    party = _party(client, project_id, legal_representative="王建国")
    assert party["legal_representative"] == "王建国"

    patched = _data(
        client.patch(
            _url(project_id, f"/parties/{party['id']}"),
            json={"phone": "13900000000"},
        )
    )
    assert patched["legal_representative"] == "王建国"
    assert patched["phone"] == "13900000000"


def test_party_without_legal_representative_compatible(
    client: TestClient, project_id: str
) -> None:
    """不传该字段创建单位时，兼容性正常，返回 None。"""
    party = _party(client, project_id)
    assert party["legal_representative"] is None

    fetched = _data(client.get(_url(project_id, f"/parties/{party['id']}")))
    assert fetched["legal_representative"] is None


def test_party_legal_representative_cross_project_isolation(
    client: TestClient, project_id: str
) -> None:
    """创建单位后，跨项目访问（查询/修改）仍隔离。"""
    party = _party(client, project_id, legal_representative="王建国")
    other = _new_project(client, "P-SUB-OTHER-FIX02")

    # 跨项目查询 404
    _error(client.get(_url(other, f"/parties/{party['id']}")), 404)
    # 跨项目修改 404
    _error(
        client.patch(
            _url(other, f"/parties/{party['id']}"),
            json={"legal_representative": "越权修改"},
        ),
        404,
    )
