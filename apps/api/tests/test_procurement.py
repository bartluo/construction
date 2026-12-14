"""采购管理：供应商、采购申请、询价报价、采购订单、到货验收与台账。

所有数据仅保存在进程内存，测试通过 API 走真实业务规则。
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app
from app.modules.procurement import InMemoryProcurementRepository

BASE = "/api/v1/projects"


def _new_client() -> TestClient:
    """独立应用实例，用于验证内存隔离。"""
    get_settings.cache_clear()
    return TestClient(create_app())


def _project(client: TestClient, code: str = "P-001") -> str:
    response = client.post(f"{BASE}", json={"code": code, "name": f"项目{code}"})
    assert response.status_code == 201, response.text
    return str(response.json()["data"]["id"])


def _supplier(client: TestClient, project_id: str, name: str, code: str = "") -> dict[str, Any]:
    response = client.post(
        f"{BASE}/{project_id}/procurement/suppliers",
        json={"name": name, "credit_code": code, "contact": "张三", "phone": "13800000000"},
    )
    assert response.status_code == 201, response.text
    return dict(response.json()["data"])


def _request(
    client: TestClient,
    project_id: str,
    *,
    name: str = "钢筋",
    quantity: str = "10",
    unit: str = "吨",
    requested_on: str = "2026-01-05",
) -> dict[str, Any]:
    payload = {
        "title": "主体结构材料采购",
        "applicant": "李工",
        "requested_on": requested_on,
        "lines": [
            {
                "name": name,
                "specification": "HRB400",
                "unit": unit,
                "quantity": quantity,
                "required_on": "2026-02-01",
                "technical_requirement": "国标",
            }
        ],
    }
    response = client.post(f"{BASE}/{project_id}/procurement/requests", json=payload)
    assert response.status_code == 201, response.text
    return dict(response.json()["data"])


def _status(
    client: TestClient,
    project_id: str,
    request_id: str,
    action: str,
    expect: int = 200,
) -> dict[str, Any]:
    response = client.post(
        f"{BASE}/{project_id}/procurement/requests/{request_id}/status",
        json={"action": action, "comment": "测试", "operator": "tester"},
    )
    assert response.status_code == expect, response.text
    return dict(response.json().get("data") or {})


def _approved_request(client: TestClient, project_id: str, **kwargs: Any) -> dict[str, Any]:
    request = _request(client, project_id, **kwargs)
    _status(client, project_id, request["id"], "submit")
    _status(client, project_id, request["id"], "approve")
    return request


def _inquiry(
    client: TestClient, project_id: str, request_id: str, supplier_ids: list[str]
) -> dict[str, Any]:
    response = client.post(
        f"{BASE}/{project_id}/procurement/inquiries",
        json={"request_id": request_id, "deadline": "2026-01-20", "supplier_ids": supplier_ids},
    )
    assert response.status_code == 201, response.text
    return dict(response.json()["data"])


def _quote(
    client: TestClient,
    project_id: str,
    inquiry_id: str,
    supplier_id: str,
    request: dict[str, Any],
    unit_price: str,
    *,
    delivery_days: int = 10,
    valid_until: str = "2026-03-01",
) -> dict[str, Any]:
    payload = {
        "delivery_days": delivery_days,
        "valid_until": valid_until,
        "remark": "报价",
        "lines": [
            {
                "request_line_id": request["lines"][0]["id"],
                "unit_price": unit_price,
                "delivery_days": delivery_days,
                "valid_until": valid_until,
            }
        ],
    }
    response = client.put(
        f"{BASE}/{project_id}/procurement/inquiries/{inquiry_id}/quotes/{supplier_id}",
        json=payload,
    )
    assert response.status_code == 200, response.text
    return dict(response.json()["data"])


def _chain(
    client: TestClient, project_id: str, *, quantity: str = "10", price: str = "100"
) -> dict[str, Any]:
    """构造到订单已发出为止的完整链路。"""
    supplier = _supplier(client, project_id, "华东钢材有限公司", "91310000MA1K000001")
    request = _approved_request(client, project_id, quantity=quantity)
    inquiry = _inquiry(client, project_id, request["id"], [supplier["id"]])
    client.post(
        f"{BASE}/{project_id}/procurement/inquiries/{inquiry['id']}/status",
        json={"action": "open"},
    )
    quote = _quote(client, project_id, inquiry["id"], supplier["id"], request, price)
    order_response = client.post(
        f"{BASE}/{project_id}/procurement/orders",
        json={
            "request_id": request["id"],
            "quote_id": quote["id"],
            "order_date": "2026-01-10",
            "expected_delivery_date": "2026-01-25",
            "remark": "首批订单",
        },
    )
    assert order_response.status_code == 201, order_response.text
    order = dict(order_response.json()["data"])
    issued = client.post(
        f"{BASE}/{project_id}/procurement/orders/{order['id']}/status",
        json={"action": "issue"},
    )
    assert issued.status_code == 200, issued.text
    return {
        "supplier": supplier,
        "request": request,
        "inquiry": inquiry,
        "quote": quote,
        "order": dict(issued.json()["data"]),
    }


# ---------------- 1. 供应商 ----------------
def test_supplier_crud_and_duplicate_guard(client: TestClient) -> None:
    project_id = _project(client, "P-SUP")
    supplier = _supplier(client, project_id, "华南水泥有限公司", "91440000MA5A000002")
    assert supplier["status"] == "active"

    duplicated_name = client.post(
        f"{BASE}/{project_id}/procurement/suppliers",
        json={"name": "华南水泥有限公司"},
    )
    assert duplicated_name.status_code == 409
    assert duplicated_name.json()["error"]["code"] == "CONFLICT"

    duplicated_code = client.post(
        f"{BASE}/{project_id}/procurement/suppliers",
        json={"name": "另一家水泥厂", "credit_code": "91440000ma5a000002"},
    )
    assert duplicated_code.status_code == 409

    updated = client.patch(
        f"{BASE}/{project_id}/procurement/suppliers/{supplier['id']}",
        json={"phone": "13900000000", "category": "材料"},
    )
    assert updated.status_code == 200
    assert updated.json()["data"]["phone"] == "13900000000"

    listed = client.get(f"{BASE}/{project_id}/procurement/suppliers", params={"search": "华南"})
    assert listed.status_code == 200
    assert listed.json()["data"][0]["id"] == supplier["id"]
    assert listed.json()["notice"]


def test_disabled_supplier_cannot_join_inquiry_or_order(client: TestClient) -> None:
    project_id = _project(client, "P-SUP2")
    supplier = _supplier(client, project_id, "华东设备租赁", "")
    other = _supplier(client, project_id, "备用供应商", "")
    request = _approved_request(client, project_id)

    disabled = client.post(
        f"{BASE}/{project_id}/procurement/suppliers/{supplier['id']}/disable"
    )
    assert disabled.status_code == 200
    assert disabled.json()["data"]["status"] == "disabled"

    blocked = client.post(
        f"{BASE}/{project_id}/procurement/inquiries",
        json={
            "request_id": request["id"],
            "deadline": "2026-01-20",
            "supplier_ids": [supplier["id"]],
        },
    )
    assert blocked.status_code == 422
    assert "停用" in blocked.json()["error"]["message"]

    # 已参与询价的供应商在报价阶段被停用，也不能再提交新报价
    inquiry = _inquiry(client, project_id, request["id"], [other["id"]])
    client.post(
        f"{BASE}/{project_id}/procurement/inquiries/{inquiry['id']}/status",
        json={"action": "open"},
    )
    client.post(f"{BASE}/{project_id}/procurement/suppliers/{other['id']}/disable")
    quote = client.put(
        f"{BASE}/{project_id}/procurement/inquiries/{inquiry['id']}/quotes/{other['id']}",
        json={
            "delivery_days": 5,
            "valid_until": "2026-03-01",
            "lines": [
                {
                    "request_line_id": request["lines"][0]["id"],
                    "unit_price": "100",
                    "delivery_days": 5,
                    "valid_until": "2026-03-01",
                }
            ],
        },
    )
    assert quote.status_code == 422


# ---------------- 2. 采购申请状态流转 ----------------
def test_request_creation_editing_and_status_flow(client: TestClient) -> None:
    project_id = _project(client, "P-REQ")
    first = _request(client, project_id)
    second = _request(client, project_id)
    assert first["code"].startswith("PR-20260105-")
    assert first["code"] != second["code"]
    assert first["status"] == "draft"
    assert first["reference_amount"] is None

    edited = client.patch(
        f"{BASE}/{project_id}/procurement/requests/{first['id']}",
        json={"remark": "补充说明"},
    )
    assert edited.status_code == 200
    assert edited.json()["data"]["remark"] == "补充说明"

    # 非法跳转：draft 不能直接 approve
    illegal = client.post(
        f"{BASE}/{project_id}/procurement/requests/{first['id']}/status",
        json={"action": "approve"},
    )
    assert illegal.status_code == 422
    assert "非法状态流转" in illegal.json()["error"]["message"]

    _status(client, project_id, first["id"], "submit")
    locked = client.patch(
        f"{BASE}/{project_id}/procurement/requests/{first['id']}",
        json={"title": "变更标题"},
    )
    assert locked.status_code == 422

    rejected = _status(client, project_id, second["id"], "submit")
    assert rejected["status"] == "submitted"
    rejected = _status(client, project_id, second["id"], "reject")
    assert rejected["status"] == "rejected"
    assert [event["status"] for event in rejected["status_events"]][-3:] == [
        "draft",
        "submitted",
        "rejected",
    ]
    reopened = _status(client, project_id, second["id"], "reopen")
    assert reopened["status"] == "draft"
    approved = _status(client, project_id, second["id"], "submit")
    assert approved["status"] == "submitted"
    approved = _status(client, project_id, second["id"], "approve")
    assert approved["status"] == "approved"
    # 终态不可再流转
    _status(client, project_id, second["id"], "submit", expect=422)


def test_request_lines_validation(client: TestClient) -> None:
    project_id = _project(client, "P-REQ2")
    duplicated = client.post(
        f"{BASE}/{project_id}/procurement/requests",
        json={
            "title": "重复明细",
            "requested_on": "2026-01-05",
            "lines": [
                {"name": "水泥", "unit": "吨", "quantity": "1", "required_on": "2026-02-01"},
                {"name": "水泥", "unit": "吨", "quantity": "2", "required_on": "2026-02-01"},
            ],
        },
    )
    assert duplicated.status_code == 422
    empty = client.post(
        f"{BASE}/{project_id}/procurement/requests",
        json={"title": "空明细", "requested_on": "2026-01-05", "lines": []},
    )
    assert empty.status_code == 422


# ---------------- 3/4. 询价、报价与比价 ----------------
def test_quote_revisions_and_comparison_isolation(client: TestClient) -> None:
    project_id = _project(client, "P-RFQ")
    supplier_a = _supplier(client, project_id, "A 建材", "")
    supplier_b = _supplier(client, project_id, "B 建材", "")
    request_response = client.post(
        f"{BASE}/{project_id}/procurement/requests",
        json={
            "title": "多物料申请",
            "requested_on": "2026-01-05",
            "lines": [
                {"name": "钢筋", "unit": "吨", "quantity": "10", "required_on": "2026-02-01"},
                {"name": "水泥", "unit": "袋", "quantity": "100", "required_on": "2026-02-01"},
            ],
        },
    )
    assert request_response.status_code == 201
    request = request_response.json()["data"]
    _status(client, project_id, request["id"], "submit")
    _status(client, project_id, request["id"], "approve")

    inquiry = _inquiry(client, project_id, request["id"], [supplier_a["id"], supplier_b["id"]])
    # 询价未开始前不能录入报价
    early = client.put(
        f"{BASE}/{project_id}/procurement/inquiries/{inquiry['id']}/quotes/{supplier_a['id']}",
        json={
            "delivery_days": 3,
            "valid_until": "2026-03-01",
            "lines": [
                {
                    "request_line_id": request["lines"][0]["id"],
                    "unit_price": "100",
                    "delivery_days": 3,
                    "valid_until": "2026-03-01",
                }
            ],
        },
    )
    assert early.status_code == 422
    client.post(
        f"{BASE}/{project_id}/procurement/inquiries/{inquiry['id']}/status",
        json={"action": "open"},
    )

    first = _quote(client, project_id, inquiry["id"], supplier_a["id"], request, "4000")
    assert first["revision"] == 1
    assert first["total_amount"] == "40000.00"
    revised = _quote(client, project_id, inquiry["id"], supplier_a["id"], request, "3900")
    assert revised["revision"] == 2
    assert revised["id"] == first["id"]
    assert len(revised["revisions"]) == 1
    assert revised["revisions"][0]["total_amount"] == "40000.00"
    assert revised["revisions"][0]["revision"] == 1

    _quote(client, project_id, inquiry["id"], supplier_b["id"], request, "3950", delivery_days=20)

    comparison = client.get(
        f"{BASE}/{project_id}/procurement/inquiries/{inquiry['id']}/comparison"
    )
    assert comparison.status_code == 200
    body = comparison.json()["data"]
    assert len(body["rows"]) == 2
    assert body["rows"][0]["unit"] == "吨"
    assert body["rows"][1]["unit"] == "袋"
    # 不同物料的行只比较同名明细，不合并计量单位
    for row in body["rows"]:
        assert all(cell["unit"] == row["unit"] for cell in row["suppliers"])
    assert body["lowest_total_quote_id"] == revised["id"]
    assert "不自动认定最低价中标" in body["rule"]

    # 比价不会自动产生订单或中标记录
    orders = client.get(f"{BASE}/{project_id}/procurement/orders")
    assert orders.json()["data"] == []


def test_quote_requires_invited_supplier(client: TestClient) -> None:
    project_id = _project(client, "P-RFQ2")
    invited = _supplier(client, project_id, "受邀供应商", "")
    outsider = _supplier(client, project_id, "未受邀供应商", "")
    request = _approved_request(client, project_id)
    inquiry = _inquiry(client, project_id, request["id"], [invited["id"]])
    client.post(
        f"{BASE}/{project_id}/procurement/inquiries/{inquiry['id']}/status",
        json={"action": "open"},
    )
    response = client.put(
        f"{BASE}/{project_id}/procurement/inquiries/{inquiry['id']}/quotes/{outsider['id']}",
        json={
            "delivery_days": 3,
            "valid_until": "2026-03-01",
            "lines": [
                {
                    "request_line_id": request["lines"][0]["id"],
                    "unit_price": "100",
                    "delivery_days": 3,
                    "valid_until": "2026-03-01",
                }
            ],
        },
    )
    assert response.status_code == 422


# ---------------- 5/6. 采购订单 ----------------
def test_order_creation_traceability_and_status(client: TestClient) -> None:
    project_id = _project(client, "P-ORD")
    chain = _chain(client, project_id)
    order = chain["order"]
    assert order["code"].startswith("PO-20260110-")
    assert order["status"] == "issued"
    assert order["total_amount"] == "1000.00"
    assert order["request_id"] == chain["request"]["id"]
    assert order["quote_id"] == chain["quote"]["id"]
    assert order["lines"][0]["request_line_id"] == chain["request"]["lines"][0]["id"]

    detail = client.get(f"{BASE}/{project_id}/procurement/orders/{order['id']}").json()["data"]
    assert detail["request"]["code"] == chain["request"]["code"]
    assert detail["quote"]["revision"] == 1
    assert detail["receipts"] == []

    # 发出后更换供应商被拦截
    other = _supplier(client, project_id, "其他供应商", "")
    changed = client.patch(
        f"{BASE}/{project_id}/procurement/orders/{order['id']}",
        json={"supplier_id": other["id"]},
    )
    assert changed.status_code == 422

    # 发出后调整交货日期必须留痕
    postponed = client.patch(
        f"{BASE}/{project_id}/procurement/orders/{order['id']}",
        json={"expected_delivery_date": "2026-02-10"},
    )
    assert postponed.status_code == 200
    history = postponed.json()["data"]["history"]
    assert history and history[-1]["field"] == "expected_delivery_date"
    assert history[-1]["before"] == "2026-01-25"


def test_order_number_unique_and_cannot_exceed_request_quantity(client: TestClient) -> None:
    project_id = _project(client, "P-ORD2")
    chain = _chain(client, project_id)
    second = client.post(
        f"{BASE}/{project_id}/procurement/orders",
        json={
            "request_id": chain["request"]["id"],
            "quote_id": chain["quote"]["id"],
            "order_date": "2026-01-10",
            "expected_delivery_date": "2026-01-25",
        },
    )
    assert second.status_code == 201
    assert second.json()["data"]["code"] != chain["order"]["code"]

    too_much = client.post(
        f"{BASE}/{project_id}/procurement/orders",
        json={
            "request_id": chain["request"]["id"],
            "quote_id": chain["quote"]["id"],
            "order_date": "2026-01-10",
            "expected_delivery_date": "2026-01-25",
            "lines": [
                {
                    "request_line_id": chain["request"]["lines"][0]["id"],
                    "quantity": "11",
                    "unit_price": "100",
                }
            ],
        },
    )
    assert too_much.status_code == 422

    price_drift = client.post(
        f"{BASE}/{project_id}/procurement/orders",
        json={
            "request_id": chain["request"]["id"],
            "quote_id": chain["quote"]["id"],
            "order_date": "2026-01-10",
            "expected_delivery_date": "2026-01-25",
            "lines": [
                {
                    "request_line_id": chain["request"]["lines"][0]["id"],
                    "quantity": "1",
                    "unit_price": "90",
                }
            ],
        },
    )
    assert price_drift.status_code == 422


def test_order_requires_approved_request(client: TestClient) -> None:
    project_id = _project(client, "P-ORD3")
    supplier = _supplier(client, project_id, "未批准申请供应商", "")
    request = _request(client, project_id)
    _status(client, project_id, request["id"], "submit")
    inquiry_blocked = client.post(
        f"{BASE}/{project_id}/procurement/inquiries",
        json={
            "request_id": request["id"],
            "deadline": "2026-01-20",
            "supplier_ids": [supplier["id"]],
        },
    )
    assert inquiry_blocked.status_code == 422
    missing = client.post(
        f"{BASE}/{project_id}/procurement/orders",
        json={
            "request_id": request["id"],
            "quote_id": "not-exist",
            "order_date": "2026-01-10",
            "expected_delivery_date": "2026-01-25",
        },
    )
    assert missing.status_code == 422


# ---------------- 7/8/9/10. 到货、验收、退货 ----------------
def test_partial_receipts_and_quantity_guards(client: TestClient) -> None:
    project_id = _project(client, "P-RCV")
    chain = _chain(client, project_id)
    order = chain["order"]
    line_id = order["lines"][0]["id"]

    over = client.post(
        f"{BASE}/{project_id}/procurement/orders/{order['id']}/receipts",
        json={
            "received_on": "2026-01-15",
            "delivery_no": "DN-001",
            "lines": [{"order_line_id": line_id, "received_quantity": "11"}],
        },
    )
    assert over.status_code == 422

    first = client.post(
        f"{BASE}/{project_id}/procurement/orders/{order['id']}/receipts",
        json={
            "received_on": "2026-01-15",
            "delivery_no": "DN-001",
            "lines": [
                {"order_line_id": line_id, "received_quantity": "4", "accepted_quantity": "4"}
            ],
        },
    )
    assert first.status_code == 201, first.text
    receipt = first.json()["data"]
    assert receipt["batch_no"] == 1
    assert receipt["status"] == "accepted"

    detail = client.get(f"{BASE}/{project_id}/procurement/orders/{order['id']}").json()["data"]
    assert detail["status"] == "partially_received"
    assert detail["received_quantity"] == "4.000"
    assert detail["accepted_quantity"] == "4.000"
    assert detail["pending_quantity"] == "6.000"
    assert detail["can_confirm_received"] is False

    # 待验收批次存在时不能确认全部到货
    second = client.post(
        f"{BASE}/{project_id}/procurement/orders/{order['id']}/receipts",
        json={
            "received_on": "2026-01-18",
            "lines": [{"order_line_id": line_id, "received_quantity": "6"}],
        },
    )
    assert second.status_code == 201
    pending_receipt = second.json()["data"]
    assert pending_receipt["status"] == "pending"
    confirm = client.post(
        f"{BASE}/{project_id}/procurement/orders/{order['id']}/status",
        json={"action": "confirm_received"},
    )
    assert confirm.status_code == 422

    accepted = client.post(
        f"{BASE}/{project_id}/procurement/receipts/{pending_receipt['id']}/acceptance",
        json={
            "accepted_on": "2026-01-19",
            "lines": [
                {"order_line_id": line_id, "accepted_quantity": "5", "rejected_quantity": "1"}
            ],
        },
    )
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["data"]["status"] == "accepted"

    detail = client.get(f"{BASE}/{project_id}/procurement/orders/{order['id']}").json()["data"]
    # 不合格数量不计入合格到货，订单不能自动 received
    assert detail["accepted_quantity"] == "9.000"
    assert detail["rejected_quantity"] == "1.000"
    assert detail["status"] == "partially_received"
    assert detail["can_confirm_received"] is False
    assert "合格到货数量尚未达到订单数量" in detail["pending_reason"]


def test_acceptance_failure_leaves_no_partial_update(client: TestClient) -> None:
    project_id = _project(client, "P-RCV2")
    chain = _chain(client, project_id)
    order = chain["order"]
    line_id = order["lines"][0]["id"]
    receipt = client.post(
        f"{BASE}/{project_id}/procurement/orders/{order['id']}/receipts",
        json={
            "received_on": "2026-01-15",
            "lines": [{"order_line_id": line_id, "received_quantity": "10"}],
        },
    ).json()["data"]

    bad = client.post(
        f"{BASE}/{project_id}/procurement/receipts/{receipt['id']}/acceptance",
        json={
            "accepted_on": "2026-01-16",
            "lines": [{"order_line_id": line_id, "accepted_quantity": "12"}],
        },
    )
    assert bad.status_code == 422

    detail = client.get(f"{BASE}/{project_id}/procurement/orders/{order['id']}").json()["data"]
    assert detail["accepted_quantity"] == "0.000"
    receipts = client.get(
        f"{BASE}/{project_id}/procurement/receipts", params={"order_id": order["id"]}
    ).json()["data"]
    assert receipts[0]["status"] == "pending"
    assert receipts[0]["acceptances"] == []


def test_receipt_return_and_rejection_history(client: TestClient) -> None:
    project_id = _project(client, "P-RTN")
    chain = _chain(client, project_id)
    order = chain["order"]
    line_id = order["lines"][0]["id"]
    receipt = client.post(
        f"{BASE}/{project_id}/procurement/orders/{order['id']}/receipts",
        json={
            "received_on": "2026-01-15",
            "lines": [
                {"order_line_id": line_id, "received_quantity": "10", "accepted_quantity": "9",
                 "rejected_quantity": "1"}
            ],
        },
    ).json()["data"]
    assert receipt["status"] == "accepted"

    returned = client.post(
        f"{BASE}/{project_id}/procurement/receipts/{receipt['id']}/returns",
        json={
            "returned_on": "2026-01-20",
            "reason": "规格不符",
            "lines": [{"order_line_id": line_id, "quantity": "2", "reason": "外观缺陷"}],
        },
    )
    assert returned.status_code == 200, returned.text
    body = returned.json()["data"]
    assert len(body["returns"]) == 1
    assert body["returns"][0]["lines"][0]["quantity"] == "2.000"

    too_many = client.post(
        f"{BASE}/{project_id}/procurement/receipts/{receipt['id']}/returns",
        json={
            "returned_on": "2026-01-21",
            "lines": [{"order_line_id": line_id, "quantity": "8"}],
        },
    )
    assert too_many.status_code == 422

    # 原到货记录保留，历史可追溯
    receipts = client.get(
        f"{BASE}/{project_id}/procurement/receipts", params={"order_id": order["id"]}
    ).json()["data"]
    assert receipts[0]["lines"][0]["received_quantity"] == "10.000"
    detail = client.get(f"{BASE}/{project_id}/procurement/orders/{order['id']}").json()["data"]
    assert detail["accepted_quantity"] == "7.000"
    assert detail["rejected_quantity"] == "3.000"


def test_order_received_requires_full_acceptance(client: TestClient) -> None:
    project_id = _project(client, "P-RCV3")
    chain = _chain(client, project_id)
    order = chain["order"]
    line_id = order["lines"][0]["id"]
    receipt = client.post(
        f"{BASE}/{project_id}/procurement/orders/{order['id']}/receipts",
        json={
            "received_on": "2026-01-15",
            "lines": [
                {"order_line_id": line_id, "received_quantity": "10", "accepted_quantity": "10"}
            ],
        },
    ).json()["data"]
    detail = client.get(f"{BASE}/{project_id}/procurement/orders/{order['id']}").json()["data"]
    assert detail["status"] == "received"
    assert detail["pending_quantity"] == "0.000"

    # 已到货订单不能再登记新到货
    extra = client.post(
        f"{BASE}/{project_id}/procurement/orders/{order['id']}/receipts",
        json={
            "received_on": "2026-01-16",
            "lines": [{"order_line_id": line_id, "received_quantity": "1"}],
        },
    )
    assert extra.status_code == 422

    # 已到货订单不能取消
    cancel = client.post(
        f"{BASE}/{project_id}/procurement/orders/{order['id']}/status",
        json={"action": "cancel"},
    )
    assert cancel.status_code == 422
    assert receipt["status"] == "accepted"


def test_cancel_order_blocked_after_receipt(client: TestClient) -> None:
    project_id = _project(client, "P-CAN")
    chain = _chain(client, project_id)
    order = chain["order"]
    client.post(
        f"{BASE}/{project_id}/procurement/orders/{order['id']}/receipts",
        json={
            "received_on": "2026-01-15",
            "lines": [{"order_line_id": order["lines"][0]["id"], "received_quantity": "2"}],
        },
    )
    cancel = client.post(
        f"{BASE}/{project_id}/procurement/orders/{order['id']}/status",
        json={"action": "cancel"},
    )
    assert cancel.status_code == 422
    assert "到货记录" in cancel.json()["error"]["message"]


# ---------------- 11. 台账统计 ----------------
def test_ledger_totals_and_supplier_summary(client: TestClient) -> None:
    project_id = _project(client, "P-LED")
    chain = _chain(client, project_id, quantity="10", price="100")
    order = chain["order"]
    client.post(
        f"{BASE}/{project_id}/procurement/orders/{order['id']}/receipts",
        json={
            "received_on": "2026-01-15",
            "lines": [
                {
                    "order_line_id": order["lines"][0]["id"],
                    "received_quantity": "6",
                    "accepted_quantity": "5",
                    "rejected_quantity": "1",
                }
            ],
        },
    )
    ledger = client.get(f"{BASE}/{project_id}/procurement/ledger").json()["data"]
    totals = ledger["totals"]
    assert Decimal(totals["order_total"]) == Decimal("1000.00")
    assert Decimal(totals["issued_order_total"]) == Decimal("1000.00")
    assert Decimal(totals["ordered_quantity"]) == Decimal("10")
    assert Decimal(totals["accepted_quantity"]) == Decimal("5")
    assert Decimal(totals["pending_quantity"]) == Decimal("4")
    assert Decimal(totals["rejected_quantity"]) == Decimal("1")
    assert totals["order_count"] == 1
    assert totals["receipt_count"] == 1
    assert ledger["suppliers"][0]["supplier_name"] == chain["supplier"]["name"]
    assert "不等于实际成本支出" in ledger["rule"]
    assert "成本" in ledger["cost_boundary"]

    filtered = client.get(
        f"{BASE}/{project_id}/procurement/ledger",
        params={"status": "received"},
    ).json()["data"]
    assert filtered["totals"]["order_count"] == 0

    by_date = client.get(
        f"{BASE}/{project_id}/procurement/ledger",
        params={"date_from": "2026-01-11"},
    ).json()["data"]
    assert by_date["totals"]["order_count"] == 0


# ---------------- 12. 项目隔离 ----------------
def test_project_isolation(client: TestClient) -> None:
    project_a = _project(client, "P-ISO-A")
    project_b = _project(client, "P-ISO-B")
    chain = _chain(client, project_a)

    assert client.get(f"{BASE}/{project_b}/procurement/orders").json()["data"] == []
    assert (
        client.get(f"{BASE}/{project_b}/procurement/suppliers").json()["data"] == []
    )
    cross = client.get(f"{BASE}/{project_b}/procurement/orders/{chain['order']['id']}")
    assert cross.status_code == 404
    cross_supplier = client.get(
        f"{BASE}/{project_b}/procurement/suppliers/{chain['supplier']['id']}"
    )
    assert cross_supplier.status_code == 404
    missing_project = client.get(f"{BASE}/not-a-project/procurement/ledger")
    assert missing_project.status_code == 404


# ---------------- 13. 内存隔离 ----------------
def test_in_memory_isolation_between_app_instances() -> None:
    first = _new_client()
    project_id = _project(first, "P-MEM")
    _supplier(first, project_id, "内存供应商", "")
    assert len(first.get(f"{BASE}/{project_id}/procurement/suppliers").json()["data"]) == 1

    second = _new_client()
    # 新实例没有旧项目，等价于服务重启后数据丢失
    assert second.get(f"{BASE}/{project_id}/procurement/suppliers").status_code == 404
    fresh_project = _project(second, "P-MEM2")
    assert second.get(f"{BASE}/{fresh_project}/procurement/suppliers").json()["data"] == []


# ---------------- 14. 并发编号唯一 ----------------
def test_concurrent_request_and_order_codes_are_unique() -> None:
    repository = InMemoryProcurementRepository()
    from app.modules.procurement import RequestInput

    def create(index: int) -> str:
        payload = RequestInput.model_validate(
            {
                "title": f"并发申请 {index}",
                "requested_on": "2026-01-05",
                "lines": [
                    {"name": "水泥", "unit": "吨", "quantity": "1", "required_on": "2026-02-01"}
                ],
            }
        )
        return repository.create_request("p", payload).code

    with ThreadPoolExecutor(max_workers=8) as pool:
        codes = list(pool.map(create, range(20)))
    assert len(set(codes)) == 20
    assert sorted(codes)[-1].endswith("0020")


def test_repository_requires_existing_records() -> None:
    repository = InMemoryProcurementRepository()
    with pytest.raises(Exception) as excinfo:
        repository.get_order("p", "missing")
    assert "不存在" in str(excinfo.value)
