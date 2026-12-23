"""材料实际消耗成本归集（P1-INTEGRATION-018）业务规则测试。

全部通过真实 FastAPI TestClient 与进程内仓储验证：预览、归集、失效来源、
未覆盖数量、价格缺失、幂等与并发、跨项目隔离、Decimal 精度与只读约束。
"""

from __future__ import annotations

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app
from app.modules.material_cost_allocation import tax_inclusive_amount

BASE = "/api/v1/projects"
LOG_BASE = "/api/v1/site-logs"
UNIT_NAME = "吨"
PRICE = "100"


@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    get_settings.cache_clear()
    with TestClient(create_app()) as test_client:
        yield test_client
    get_settings.cache_clear()


def _project(client: TestClient, code: str) -> str:
    response = client.post(BASE, json={"code": code, "name": f"项目{code}"})
    assert response.status_code == 201, response.text
    return str(response.json()["data"]["id"])


def _purl(project_id: str, suffix: str) -> str:
    return f"{BASE}/{project_id}/procurement{suffix}"


def _murl(project_id: str, suffix: str) -> str:
    return f"{BASE}/{project_id}/materials{suffix}"


def _turl(project_id: str, suffix: str = "") -> str:
    return f"{BASE}/{project_id}/material-trace{suffix}"


def _curl(project_id: str, suffix: str = "") -> str:
    return f"{BASE}/{project_id}/material-costs{suffix}"


def _aurl(project_id: str, suffix: str = "") -> str:
    return f"{BASE}/{project_id}/inventory-allocations{suffix}"


def _data(response: Any, status_code: int = 200) -> Any:
    assert response.status_code == status_code, response.text
    return response.json()["data"]


def _materials(client: TestClient, project_id: str) -> dict[str, Any]:
    token = uuid4().hex[:8]
    category = _data(
        client.post(_murl(project_id, "/categories"), json={"code": f"C-{token}", "name": "主体"}),
        201,
    )
    unit = _data(
        client.post(_murl(project_id, "/units"), json={"code": f"U-{token}", "name": UNIT_NAME}),
        201,
    )
    material = _data(
        client.post(
            _murl(project_id, "/materials"),
            json={
                "name": "钢筋",
                "category_id": category["id"],
                "unit_id": unit["id"],
                "specification": "HRB400",
            },
        ),
        201,
    )
    warehouse = _data(
        client.post(
            _murl(project_id, "/warehouses"),
            json={"code": f"WH-{token}", "name": "一号库", "address": "现场", "manager": "王工"},
        ),
        201,
    )
    return {"material": material, "warehouse": warehouse, "category": category, "unit": unit}


def _receipt(
    client: TestClient,
    project_id: str,
    warehouse_id: str,
    material_id: str,
    quantity: str,
) -> dict[str, Any]:
    document = _data(
        client.post(
            _murl(project_id, "/receipts"),
            json={
                "warehouse_id": warehouse_id,
                "date": "2026-02-01",
                "supplier": "自有供货",
                "operator": "张三",
                "lines": [{"material_id": material_id, "quantity": quantity}],
            },
        ),
        201,
    )
    return _data(client.post(_murl(project_id, f"/receipts/{document['id']}/confirm")))


def _receipt_movements(
    client: TestClient, project_id: str, receipt_id: str
) -> list[dict[str, Any]]:
    return _data(
        client.get(
            _murl(project_id, "/movements"),
            params={"document_type": "receipt", "document_id": receipt_id},
        )
    )


def _procurement_chain(
    client: TestClient, project_id: str, *, quantity: str = "10", unit_price: str = PRICE
) -> dict[str, Any]:
    token = uuid4().hex[:6]
    supplier = _data(
        client.post(
            _purl(project_id, "/suppliers"),
            json={
                "name": f"华东钢材-{token}",
                "credit_code": f"9131{token.upper()}0000",
                "contact": "张三",
            },
        ),
        201,
    )
    request = _data(
        client.post(
            _purl(project_id, "/requests"),
            json={
                "title": "主体材料采购",
                "applicant": "李工",
                "requested_on": "2026-01-05",
                "lines": [
                    {
                        "name": "钢筋",
                        "specification": "HRB400",
                        "unit": UNIT_NAME,
                        "quantity": quantity,
                        "required_on": "2026-02-01",
                        "technical_requirement": "国标",
                    }
                ],
            },
        ),
        201,
    )
    for action in ("submit", "approve"):
        _data(
            client.post(
                _purl(project_id, f"/requests/{request['id']}/status"),
                json={"action": action, "comment": "测试", "operator": "tester"},
            )
        )
    inquiry = _data(
        client.post(
            _purl(project_id, "/inquiries"),
            json={
                "request_id": request["id"],
                "deadline": "2026-01-20",
                "supplier_ids": [supplier["id"]],
            },
        ),
        201,
    )
    _data(
        client.post(
            _purl(project_id, f"/inquiries/{inquiry['id']}/status"), json={"action": "open"}
        )
    )
    quote = _data(
        client.put(
            _purl(project_id, f"/inquiries/{inquiry['id']}/quotes/{supplier['id']}"),
            json={
                "delivery_days": 10,
                "valid_until": "2026-03-01",
                "lines": [
                    {
                        "request_line_id": request["lines"][0]["id"],
                        "unit_price": unit_price,
                        "delivery_days": 10,
                        "valid_until": "2026-03-01",
                    }
                ],
            },
        )
    )
    order = _data(
        client.post(
            _purl(project_id, "/orders"),
            json={
                "request_id": request["id"],
                "quote_id": quote["id"],
                "order_date": "2026-01-10",
                "expected_delivery_date": "2026-01-25",
            },
        ),
        201,
    )
    order = _data(
        client.post(_purl(project_id, f"/orders/{order['id']}/status"), json={"action": "issue"})
    )
    order_line_id = order["lines"][0]["id"]
    procurement_receipt = _data(
        client.post(
            _purl(project_id, f"/orders/{order['id']}/receipts"),
            json={
                "received_on": "2026-01-15",
                "delivery_no": f"DN-{token}",
                "lines": [{"order_line_id": order_line_id, "received_quantity": quantity}],
            },
        ),
        201,
    )
    procurement_receipt = _data(
        client.post(
            _purl(project_id, f"/receipts/{procurement_receipt['id']}/acceptance"),
            json={
                "accepted_on": "2026-01-16",
                "lines": [
                    {
                        "order_line_id": order_line_id,
                        "accepted_quantity": quantity,
                        "rejected_quantity": "0",
                    }
                ],
            },
        )
    )
    return {
        "order": order,
        "order_line_id": order_line_id,
        "acceptance_id": procurement_receipt["acceptances"][0]["id"],
    }


def _procurement_link(
    client: TestClient,
    project_id: str,
    *,
    material_receipt_id: str,
    acceptance_id: str,
    order_line_id: str,
    material_id: str,
    quantity: str,
) -> dict[str, Any]:
    return _data(
        client.post(
            _purl(project_id, "/material-links"),
            json={
                "material_receipt_id": material_receipt_id,
                "acceptance_id": acceptance_id,
                "order_line_id": order_line_id,
                "material_id": material_id,
                "quantity": quantity,
            },
        ),
        201,
    )


def _wbs(client: TestClient, project_id: str, code: str | None = None) -> dict[str, Any]:
    return _data(
        client.post(
            f"{BASE}/{project_id}/wbs",
            json={"code": code or f"WBS-{uuid4().hex[:6]}", "name": "主体结构施工"},
        ),
        201,
    )


def _log(
    client: TestClient, project_id: str, *, wbs_task_id: str | None = None, date: str = "2026-02-10"
) -> str:
    log = _data(
        client.post(
            f"{LOG_BASE}/{project_id}/logs",
            json={
                "log_date": date,
                "weather": "晴",
                "construction_location": "A区",
                "title": "施工日志",
            },
        ),
        201,
    )
    if wbs_task_id:
        _data(
            client.post(
                f"{LOG_BASE}/{project_id}/logs/{log['id']}/wbs-tasks",
                json={"task_ids": [wbs_task_id]},
            )
        )
    return str(log["id"])


def _usage(
    client: TestClient,
    project_id: str,
    log_id: str,
    *,
    material_id: str | None,
    quantity: str,
    wbs_task_id: str | None = None,
) -> str:
    detail = _data(
        client.put(
            f"{LOG_BASE}/{project_id}/logs/{log_id}/material-records",
            json=[
                {
                    "material_id": material_id,
                    "material_name": "钢筋",
                    "specification": "HRB400",
                    "used_quantity": quantity,
                    "unit": UNIT_NAME,
                    "usage_location": "A区",
                    "wbs_task_id": wbs_task_id,
                }
            ],
        )
    )
    return str(detail["material_records"][0]["id"])


def _issue(
    client: TestClient, project_id: str, warehouse_id: str, material_id: str, quantity: str
) -> dict[str, Any]:
    document = _data(
        client.post(
            _murl(project_id, "/issues"),
            json={
                "warehouse_id": warehouse_id,
                "date": "2026-02-05",
                "requester": "李工",
                "department": "施工部",
                "use_location": "A区",
                "purpose": "主体施工",
                "lines": [{"material_id": material_id, "quantity": quantity}],
            },
        ),
        201,
    )
    document = _data(client.post(_murl(project_id, f"/issues/{document['id']}/confirm")))
    movement = _data(
        client.get(
            _murl(project_id, "/movements"),
            params={"document_type": "issue", "document_id": document["id"]},
        )
    )[0]
    return {"issue": document, "movement": movement}


def _link_usage(
    client: TestClient,
    project_id: str,
    *,
    site_log_id: str,
    usage_record_id: str,
    movement_id: str,
) -> dict[str, Any]:
    return _data(
        client.post(
            _turl(project_id, "/links"),
            json={
                "site_log_id": site_log_id,
                "usage_record_id": usage_record_id,
                "movement_id": movement_id,
            },
        ),
        201,
    )


def _allocate_issue(
    client: TestClient,
    project_id: str,
    *,
    outbound_movement_id: str,
    inbound_movement_id: str,
    quantity: str,
) -> dict[str, Any]:
    return _data(
        client.post(
            _aurl(project_id, "/allocations"),
            json={
                "outbound_movement_id": outbound_movement_id,
                "inbound_movement_id": inbound_movement_id,
                "allocated_quantity": quantity,
            },
        ),
        201,
    )


def _allocation_id(
    client: TestClient,
    project_id: str,
    *,
    site_log_id: str,
    usage_record_id: str,
    movement_id: str,
) -> str:
    trace = _data(
        client.get(
            _turl(project_id, f"/site-logs/{site_log_id}/usages/{usage_record_id}")
        )
    )
    link = next(item for item in trace["links"] if item["movement_id"] == movement_id)
    return str(link["sources"][0]["allocation_id"])


def _allocate_cost(
    client: TestClient,
    project_id: str,
    *,
    site_log_id: str,
    usage_record_id: str,
    movement_id: str,
    allocation_id: str | None = None,
    quantity: str | None = None,
    request_id: str | None = None,
) -> Any:
    payload: dict[str, Any] = {
        "site_log_id": site_log_id,
        "usage_record_id": usage_record_id,
        "movement_id": movement_id,
        "allocation_id": allocation_id
        or _allocation_id(
            client,
            project_id,
            site_log_id=site_log_id,
            usage_record_id=usage_record_id,
            movement_id=movement_id,
        ),
        "request_id": request_id or uuid4().hex,
    }
    if quantity is not None:
        payload["quantity"] = quantity
    return client.post(_curl(project_id, "/allocations"), json=payload)


def _chain(
    client: TestClient,
    project_id: str,
    *,
    received: str = "10",
    used: str | None = None,
    issue_qty: str | None = None,
    allocate: str | None = None,
    with_procurement: bool = True,
    unit_price: str = PRICE,
) -> dict[str, Any]:
    """构建：采购（可选）→ 材料入库单 → 领料出库 → 施工日志使用 → 使用-出库关联 → 来源分配。"""
    setup = _materials(client, project_id)
    material_id = setup["material"]["id"]
    warehouse_id = setup["warehouse"]["id"]
    receipt = _receipt(client, project_id, warehouse_id, material_id, received)
    inbound = _receipt_movements(client, project_id, receipt["id"])[0]
    chain: dict[str, Any] = {}
    if with_procurement:
        chain = _procurement_chain(client, project_id, quantity=received, unit_price=unit_price)
        _procurement_link(
            client,
            project_id,
            material_receipt_id=receipt["id"],
            acceptance_id=chain["acceptance_id"],
            order_line_id=chain["order_line_id"],
            material_id=material_id,
            quantity=received,
        )
    issue = _issue(client, project_id, warehouse_id, material_id, issue_qty or received)
    task = _wbs(client, project_id)
    log_id = _log(client, project_id, wbs_task_id=task["id"])
    usage_id = _usage(
        client,
        project_id,
        log_id,
        material_id=material_id,
        quantity=used or received,
        wbs_task_id=task["id"],
    )
    _link_usage(
        client,
        project_id,
        site_log_id=log_id,
        usage_record_id=usage_id,
        movement_id=issue["movement"]["id"],
    )
    if allocate is not None:
        _allocate_issue(
            client,
            project_id,
            outbound_movement_id=issue["movement"]["id"],
            inbound_movement_id=inbound["id"],
            quantity=allocate,
        )
    return {
        **setup,
        **chain,
        "material_id": material_id,
        "warehouse_id": warehouse_id,
        "receipt": receipt,
        "inbound": inbound,
        "issue": issue["issue"],
        "movement": issue["movement"],
        "wbs": task,
        "log_id": log_id,
        "usage_id": usage_id,
    }


def _reverse_receipt(client: TestClient, project_id: str, receipt_id: str) -> None:
    response = client.post(_murl(project_id, f"/receipts/{receipt_id}/reverse"))
    assert response.status_code in (200, 201), response.text


def _invalidate_inbound(client: TestClient, project_id: str, receipt_id: str) -> None:
    """入库单已确认时先冲销入库单；冲销后来源分配失效，但已发生的出库与使用记录保留。"""
    _reverse_receipt(client, project_id, receipt_id)


def _preview(client: TestClient, project_id: str, setup: dict[str, Any]) -> dict[str, Any]:
    return _data(
        client.get(_curl(project_id, f"/previews/{setup['log_id']}/usages/{setup['usage_id']}"))
    )


def _summary(client: TestClient, project_id: str) -> dict[str, Any]:
    return _data(client.get(_curl(project_id)))


# ---------------------------------------------------------------------------
# 1-2. 有效完整来源：可预览、可归集
# ---------------------------------------------------------------------------


def test_full_source_preview_has_verified_quantity_and_amount(client: TestClient) -> None:
    project = _project(client, f"MC-{uuid4().hex[:6]}")
    setup = _chain(client, project, received="10", used="10", allocate="10")
    preview = _preview(client, project, setup)
    assert preview["status"] == "partial"
    assert preview["amount_status"] == "verifiable"
    assert Decimal(preview["verified_quantity"]) == Decimal("10.000")
    assert Decimal(preview["invalid_source_quantity"]) == Decimal("0")
    assert Decimal(preview["uncovered_quantity"]) == Decimal("0")
    assert Decimal(preview["preview_amount"]) == Decimal("1000.00")
    source = preview["sources"][0]
    assert Decimal(source["unit_price"]) == Decimal("100.00")
    assert source["order_id"] == setup["order"]["id"]
    assert source["receipt_id"] == setup["receipt"]["id"]
    assert "采购订单明细单价" in source["price_source"]


def test_full_source_can_be_allocated(client: TestClient) -> None:
    project = _project(client, f"MC-{uuid4().hex[:6]}")
    setup = _chain(client, project, received="10", used="10", allocate="10")
    payload = _data(
        _allocate_cost(
            client,
            project,
            site_log_id=setup["log_id"],
            usage_record_id=setup["usage_id"],
            movement_id=setup["movement"]["id"],
        ),
        201,
    )
    record = payload["record"]
    assert Decimal(record["quantity"]) == Decimal("10.000")
    assert Decimal(record["amount"]) == Decimal("1000.00")
    assert record["subject_code"] == "02"
    assert record["order_id"] == setup["order"]["id"]
    assert record["order_line_id"] == setup["order_line_id"]
    assert record["receipt_id"] == setup["receipt"]["id"]
    assert record["usage_record_id"] == setup["usage_id"]
    assert record["movement_id"] == setup["movement"]["id"]
    assert payload["idempotent_replay"] is False
    preview = _preview(client, project, setup)
    assert preview["status"] == "allocated"


# ---------------------------------------------------------------------------
# 3-6. 无出库关联 / 失效来源 / 混合 / 未覆盖
# ---------------------------------------------------------------------------


def test_usage_without_issue_link_cannot_be_allocated(client: TestClient) -> None:
    project = _project(client, f"MC-{uuid4().hex[:6]}")
    setup = _chain(client, project, allocate="10")
    log_id = _log(client, project)
    usage_id = _usage(
        client, project, log_id, material_id=setup["material_id"], quantity="5"
    )
    preview = _data(client.get(_curl(project, f"/previews/{log_id}/usages/{usage_id}")))
    assert preview["status"] == "not_allocatable"
    assert preview["amount_status"] == "amount_unverifiable"
    assert Decimal(preview["verified_quantity"]) == Decimal("0")
    assert preview["preview_amount"] is None
    response = _allocate_cost(
        client,
        project,
        site_log_id=log_id,
        usage_record_id=usage_id,
        movement_id=setup["movement"]["id"],
        allocation_id=_allocation_id(
            client,
            project,
            site_log_id=setup["log_id"],
            usage_record_id=setup["usage_id"],
            movement_id=setup["movement"]["id"],
        ),
    )
    assert response.status_code in (400, 404, 409, 422), response.text


def test_invalid_source_is_not_counted_as_verified(client: TestClient) -> None:
    project = _project(client, f"MC-{uuid4().hex[:6]}")
    setup = _materials(client, project)
    material_id = setup["material"]["id"]
    warehouse_id = setup["warehouse"]["id"]
    receipt = _receipt(client, project, warehouse_id, material_id, "10")
    chain = _procurement_chain(client, project, quantity="10")
    _procurement_link(
        client,
        project,
        material_receipt_id=receipt["id"],
        acceptance_id=chain["acceptance_id"],
        order_line_id=chain["order_line_id"],
        material_id=material_id,
        quantity="10",
    )
    issue = _issue(client, project, warehouse_id, material_id, "10")
    inbound = _receipt_movements(client, project, receipt["id"])[0]
    task = _wbs(client, project)
    log_id = _log(client, project, wbs_task_id=task["id"])
    usage_id = _usage(
        client, project, log_id, material_id=material_id, quantity="10", wbs_task_id=task["id"]
    )
    _link_usage(
        client,
        project,
        site_log_id=log_id,
        usage_record_id=usage_id,
        movement_id=issue["movement"]["id"],
    )
    _allocate_issue(
        client,
        project,
        outbound_movement_id=issue["movement"]["id"],
        inbound_movement_id=inbound["id"],
        quantity="10",
    )
    # 入库冲销需要库存仍在账上：先补足库存再冲销原入库单，来源随之失效
    _receipt(client, project, warehouse_id, material_id, "10")
    _reverse_receipt(client, project, receipt["id"])
    preview = _data(client.get(_curl(project, f"/previews/{log_id}/usages/{usage_id}")))
    assert Decimal(preview["verified_quantity"]) == Decimal("0")
    assert Decimal(preview["invalid_source_quantity"]) == Decimal("10")
    assert preview["amount_status"] == "amount_unverifiable"
    assert preview["preview_amount"] is None
    response = _allocate_cost(
        client,
        project,
        site_log_id=log_id,
        usage_record_id=usage_id,
        movement_id=issue["movement"]["id"],
    )
    assert response.status_code in (400, 409, 422), response.text


def test_mixed_valid_and_invalid_sources_only_valid_quantity(client: TestClient) -> None:
    project = _project(client, f"MC-{uuid4().hex[:6]}")
    setup = _materials(client, project)
    material_id = setup["material"]["id"]
    warehouse_id = setup["warehouse"]["id"]
    first = _receipt(client, project, warehouse_id, material_id, "6")
    second = _receipt(client, project, warehouse_id, material_id, "4")
    chain = _procurement_chain(client, project, quantity="10")
    _procurement_link(
        client,
        project,
        material_receipt_id=first["id"],
        acceptance_id=chain["acceptance_id"],
        order_line_id=chain["order_line_id"],
        material_id=material_id,
        quantity="6",
    )
    _procurement_link(
        client,
        project,
        material_receipt_id=second["id"],
        acceptance_id=chain["acceptance_id"],
        order_line_id=chain["order_line_id"],
        material_id=material_id,
        quantity="4",
    )
    issue = _issue(client, project, warehouse_id, material_id, "10")
    inbound_first = _receipt_movements(client, project, first["id"])[0]
    inbound_second = _receipt_movements(client, project, second["id"])[0]
    task = _wbs(client, project)
    log_id = _log(client, project, wbs_task_id=task["id"])
    usage_id = _usage(
        client, project, log_id, material_id=material_id, quantity="10", wbs_task_id=task["id"]
    )
    _link_usage(
        client,
        project,
        site_log_id=log_id,
        usage_record_id=usage_id,
        movement_id=issue["movement"]["id"],
    )
    _allocate_issue(
        client,
        project,
        outbound_movement_id=issue["movement"]["id"],
        inbound_movement_id=inbound_first["id"],
        quantity="6",
    )
    _allocate_issue(
        client,
        project,
        outbound_movement_id=issue["movement"]["id"],
        inbound_movement_id=inbound_second["id"],
        quantity="4",
    )
    # 入库冲销需要库存仍在账上：先补足库存再冲销第二张入库单，仅第二来源失效
    _receipt(client, project, warehouse_id, material_id, "4")
    _reverse_receipt(client, project, second["id"])
    preview = _data(client.get(_curl(project, f"/previews/{log_id}/usages/{usage_id}")))
    assert Decimal(preview["verified_quantity"]) == Decimal("6.000")
    assert Decimal(preview["invalid_source_quantity"]) == Decimal("4.000")
    assert preview["amount_status"] == "verifiable"
    assert Decimal(preview["preview_amount"]) == Decimal("600.00")
    response = _allocate_cost(
        client,
        project,
        site_log_id=log_id,
        usage_record_id=usage_id,
        movement_id=issue["movement"]["id"],
        quantity="10",
    )
    assert response.status_code in (400, 422), response.text
    record = _data(
        _allocate_cost(
            client,
            project,
            site_log_id=log_id,
            usage_record_id=usage_id,
            movement_id=issue["movement"]["id"],
            quantity="6",
        ),
        201,
    )["record"]
    assert Decimal(record["quantity"]) == Decimal("6.000")
    assert Decimal(record["amount"]) == Decimal("600.00")


def test_uncovered_quantity_not_counted(client: TestClient) -> None:
    project = _project(client, f"MC-{uuid4().hex[:6]}")
    setup = _chain(client, project, received="10", used="10", allocate="6")
    preview = _preview(client, project, setup)
    assert Decimal(preview["verified_quantity"]) == Decimal("6.000")
    assert Decimal(preview["uncovered_quantity"]) == Decimal("4.000")
    response = _allocate_cost(
        client,
        project,
        site_log_id=setup["log_id"],
        usage_record_id=setup["usage_id"],
        movement_id=setup["movement"]["id"],
        quantity="10",
    )
    assert response.status_code in (400, 422), response.text
    record = _data(
        _allocate_cost(
            client,
            project,
            site_log_id=setup["log_id"],
            usage_record_id=setup["usage_id"],
            movement_id=setup["movement"]["id"],
            quantity="6",
        ),
        201,
    )["record"]
    assert Decimal(record["amount"]) == Decimal("600.00")
    summary = _summary(client, project)
    assert Decimal(summary["uncovered_quantity"]) == Decimal("4.000")


# ---------------------------------------------------------------------------
# 7-9. 价格来源缺失 / 采购来源展示 / 不混用
# ---------------------------------------------------------------------------


def test_missing_price_source_produces_no_amount(client: TestClient) -> None:
    project = _project(client, f"MC-{uuid4().hex[:6]}")
    setup = _chain(client, project, received="10", used="10", allocate="10", with_procurement=False)
    preview = _preview(client, project, setup)
    assert preview["amount_status"] == "amount_unverifiable"
    assert preview["preview_amount"] is None
    assert Decimal(preview["verified_quantity"]) == Decimal("10.000")
    assert preview["amount_unverifiable_reason"]
    response = _allocate_cost(
        client,
        project,
        site_log_id=setup["log_id"],
        usage_record_id=setup["usage_id"],
        movement_id=setup["movement"]["id"],
    )
    assert response.status_code in (400, 422), response.text
    assert _data(client.get(_curl(project, "/allocations"))) == []


def test_procurement_source_price_is_displayed(client: TestClient) -> None:
    project = _project(client, f"MC-{uuid4().hex[:6]}")
    setup = _chain(client, project, received="10", used="10", allocate="10", unit_price="250.5")
    preview = _preview(client, project, setup)
    source = preview["sources"][0]
    assert source["order_code"]
    assert source["order_line_id"] == setup["order_line_id"]
    assert Decimal(source["unit_price"]) == Decimal("250.50")
    assert Decimal(preview["preview_amount"]) == Decimal("2505.00")
    assert "采购订单明细单价" in source["price_source"]


def test_price_sources_are_not_mixed(client: TestClient) -> None:
    """同一物料的两个来源若单价不同，归集金额按各自来源单价计算，不取平均值或最小值。"""
    project = _project(client, f"MC-{uuid4().hex[:6]}")
    setup = _materials(client, project)
    material_id = setup["material"]["id"]
    warehouse_id = setup["warehouse"]["id"]
    receipt_a = _receipt(client, project, warehouse_id, material_id, "5")
    receipt_b = _receipt(client, project, warehouse_id, material_id, "5")
    chain_a = _procurement_chain(client, project, quantity="5", unit_price="100")
    chain_b = _procurement_chain(client, project, quantity="5", unit_price="200")
    _procurement_link(
        client,
        project,
        material_receipt_id=receipt_a["id"],
        acceptance_id=chain_a["acceptance_id"],
        order_line_id=chain_a["order_line_id"],
        material_id=material_id,
        quantity="5",
    )
    _procurement_link(
        client,
        project,
        material_receipt_id=receipt_b["id"],
        acceptance_id=chain_b["acceptance_id"],
        order_line_id=chain_b["order_line_id"],
        material_id=material_id,
        quantity="5",
    )
    issue_a = _issue(client, project, warehouse_id, material_id, "5")
    issue_b = _issue(client, project, warehouse_id, material_id, "5")
    task = _wbs(client, project)
    log_a = _log(client, project, wbs_task_id=task["id"])
    log_b = _log(client, project, wbs_task_id=task["id"], date="2026-02-11")
    usage_a = _usage(
        client, project, log_a, material_id=material_id, quantity="5", wbs_task_id=task["id"]
    )
    usage_b = _usage(
        client, project, log_b, material_id=material_id, quantity="5", wbs_task_id=task["id"]
    )
    _link_usage(
        client,
        project,
        site_log_id=log_a,
        usage_record_id=usage_a,
        movement_id=issue_a["movement"]["id"],
    )
    _link_usage(
        client,
        project,
        site_log_id=log_b,
        usage_record_id=usage_b,
        movement_id=issue_b["movement"]["id"],
    )
    _allocate_issue(
        client,
        project,
        outbound_movement_id=issue_a["movement"]["id"],
        inbound_movement_id=_receipt_movements(client, project, receipt_a["id"])[0]["id"],
        quantity="5",
    )
    _allocate_issue(
        client,
        project,
        outbound_movement_id=issue_b["movement"]["id"],
        inbound_movement_id=_receipt_movements(client, project, receipt_b["id"])[0]["id"],
        quantity="5",
    )
    record_a = _data(
        _allocate_cost(
            client,
            project,
            site_log_id=log_a,
            usage_record_id=usage_a,
            movement_id=issue_a["movement"]["id"],
        ),
        201,
    )["record"]
    record_b = _data(
        _allocate_cost(
            client,
            project,
            site_log_id=log_b,
            usage_record_id=usage_b,
            movement_id=issue_b["movement"]["id"],
        ),
        201,
    )["record"]
    assert Decimal(record_a["unit_price"]) == Decimal("100.00")
    assert Decimal(record_b["unit_price"]) == Decimal("200.00")
    assert Decimal(record_a["amount"]) == Decimal("500.00")
    assert Decimal(record_b["amount"]) == Decimal("1000.00")
    assert record_a["order_line_id"] != record_b["order_line_id"]
    summary = _summary(client, project)
    assert Decimal(summary["allocated_amount"]) == Decimal("1500.00")


# ---------------------------------------------------------------------------
# 10-12. 重复、并发、跨项目
# ---------------------------------------------------------------------------


def test_duplicate_allocation_is_idempotent(client: TestClient) -> None:
    project = _project(client, f"MC-{uuid4().hex[:6]}")
    setup = _chain(client, project, received="10", used="10", allocate="10")
    request_id = uuid4().hex
    first = _data(
        _allocate_cost(
            client,
            project,
            site_log_id=setup["log_id"],
            usage_record_id=setup["usage_id"],
            movement_id=setup["movement"]["id"],
            request_id=request_id,
        ),
        201,
    )
    second = _data(
        _allocate_cost(
            client,
            project,
            site_log_id=setup["log_id"],
            usage_record_id=setup["usage_id"],
            movement_id=setup["movement"]["id"],
            request_id=request_id,
        ),
        201,
    )
    assert second["idempotent_replay"] is True
    assert second["record"]["id"] == first["record"]["id"]
    records = _data(client.get(_curl(project, "/allocations")))
    assert len(records) == 1
    summary = _summary(client, project)
    assert Decimal(summary["allocated_amount"]) == Decimal("1000.00")


def test_concurrent_allocation_posts_once(client: TestClient) -> None:
    project = _project(client, f"MC-{uuid4().hex[:6]}")
    setup = _chain(client, project, received="10", used="10", allocate="10")
    request_id = uuid4().hex

    def submit(_: int) -> int:
        return _allocate_cost(
            client,
            project,
            site_log_id=setup["log_id"],
            usage_record_id=setup["usage_id"],
            movement_id=setup["movement"]["id"],
            request_id=request_id,
        ).status_code

    with ThreadPoolExecutor(max_workers=6) as pool:
        statuses = list(pool.map(submit, range(6)))
    assert all(status == 201 for status in statuses), statuses
    records = _data(client.get(_curl(project, "/allocations")))
    assert len(records) == 1
    summary = _summary(client, project)
    assert Decimal(summary["allocated_amount"]) == Decimal("1000.00")


def test_cross_project_usage_cannot_be_allocated(client: TestClient) -> None:
    project_a = _project(client, f"MC-{uuid4().hex[:6]}")
    project_b = _project(client, f"MC-{uuid4().hex[:6]}")
    setup = _chain(client, project_a, received="10", used="10", allocate="10")
    response = _allocate_cost(
        client,
        project_b,
        site_log_id=setup["log_id"],
        usage_record_id=setup["usage_id"],
        movement_id=setup["movement"]["id"],
        allocation_id=_allocation_id(
            client,
            project_a,
            site_log_id=setup["log_id"],
            usage_record_id=setup["usage_id"],
            movement_id=setup["movement"]["id"],
        ),
    )
    assert response.status_code in (400, 404, 422), response.text
    assert _data(client.get(_curl(project_b, "/allocations"))) == []


# ---------------------------------------------------------------------------
# 13-14. WBS 汇总与项目明细一致性
# ---------------------------------------------------------------------------


def test_wbs_summary_only_contains_valid_allocations(client: TestClient) -> None:
    project = _project(client, f"MC-{uuid4().hex[:6]}")
    setup = _chain(client, project, received="10", used="10", allocate="10")
    other = _chain(client, project, received="10", used="10", allocate="10", with_procurement=False)
    _data(
        _allocate_cost(
            client,
            project,
            site_log_id=setup["log_id"],
            usage_record_id=setup["usage_id"],
            movement_id=setup["movement"]["id"],
        ),
        201,
    )
    summary = _data(client.get(_curl(project, f"/wbs/{setup['wbs']['id']}")))
    assert Decimal(summary["allocated_amount"]) == Decimal("1000.00")
    assert Decimal(summary["allocated_quantity"]) == Decimal("10.000")
    assert summary["allocation_count"] == 1
    assert all(row["key"] != other["material_id"] or row["allocated_amount"] == "0.00"
               for row in summary["rows"])


def test_project_summary_matches_detail(client: TestClient) -> None:
    project = _project(client, f"MC-{uuid4().hex[:6]}")
    setup = _chain(client, project, received="10", used="10", allocate="10")
    _data(
        _allocate_cost(
            client,
            project,
            site_log_id=setup["log_id"],
            usage_record_id=setup["usage_id"],
            movement_id=setup["movement"]["id"],
            quantity="4",
        ),
        201,
    )
    detail = _data(client.get(_curl(project, "/detail")))
    total = sum((Decimal(item["amount"]) for item in detail["records"]), Decimal("0"))
    assert Decimal(detail["summary"]["allocated_amount"]) == total
    assert Decimal(detail["summary"]["allocated_amount"]) == Decimal("400.00")
    assert Decimal(detail["summary"]["allocated_quantity"]) == Decimal("4.000")
    by_wbs = sum(
        (Decimal(row["allocated_amount"]) for row in detail["summary"]["by_wbs"]), Decimal("0")
    )
    by_material = sum(
        (Decimal(row["allocated_amount"]) for row in detail["summary"]["by_material"]),
        Decimal("0"),
    )
    assert by_wbs == by_material == total


# ---------------------------------------------------------------------------
# 15-18. 精度、失败无残留、只读、项目切换
# ---------------------------------------------------------------------------


def test_decimal_precision_and_rounding(client: TestClient) -> None:
    assert tax_inclusive_amount(Decimal("1.000"), Decimal("0.335"), Decimal("0")) == Decimal(
        "0.34"
    )
    assert tax_inclusive_amount(Decimal("1.000"), Decimal("100.00"), Decimal("13")) == Decimal(
        "113.00"
    )
    assert tax_inclusive_amount(Decimal("2.500"), Decimal("10.00"), Decimal("6")) == Decimal(
        "26.50"
    )
    project = _project(client, f"MC-{uuid4().hex[:6]}")
    setup = _chain(client, project, received="10", used="2.555", allocate="2.555")
    preview = _preview(client, project, setup)
    assert Decimal(preview["verified_quantity"]) == Decimal("2.555")
    assert Decimal(preview["preview_amount"]) == Decimal("255.50")
    record = _data(
        _allocate_cost(
            client,
            project,
            site_log_id=setup["log_id"],
            usage_record_id=setup["usage_id"],
            movement_id=setup["movement"]["id"],
        ),
        201,
    )["record"]
    assert record["amount"] == "255.50"
    assert record["quantity"] == "2.555"


def test_failed_allocation_leaves_no_partial_record(client: TestClient) -> None:
    project = _project(client, f"MC-{uuid4().hex[:6]}")
    setup = _chain(client, project, received="10", used="10", allocate="10")
    over = _allocate_cost(
        client,
        project,
        site_log_id=setup["log_id"],
        usage_record_id=setup["usage_id"],
        movement_id=setup["movement"]["id"],
        quantity="11",
    )
    assert over.status_code in (400, 422), over.text
    zero = _allocate_cost(
        client,
        project,
        site_log_id=setup["log_id"],
        usage_record_id=setup["usage_id"],
        movement_id=setup["movement"]["id"],
        quantity="0",
    )
    assert zero.status_code in (400, 422), zero.text
    assert _data(client.get(_curl(project, "/allocations"))) == []
    assert Decimal(_summary(client, project)["allocated_amount"]) == Decimal("0")


def test_queries_do_not_mutate_upstream(client: TestClient) -> None:
    project = _project(client, f"MC-{uuid4().hex[:6]}")
    setup = _chain(client, project, received="10", used="10", allocate="10")

    def snapshot() -> tuple[Any, Any, Any, Any]:
        movements = _data(client.get(_murl(project, "/movements")))
        logs = _data(client.get(f"{LOG_BASE}/{project}/logs/{setup['log_id']}"))
        allocations = _data(client.get(_aurl(project, "/allocations")))
        receipts = _data(client.get(_murl(project, "/receipts")))
        return movements, logs, allocations, receipts

    before = snapshot()
    _preview(client, project, setup)
    _summary(client, project)
    _data(client.get(_curl(project, "/detail")))
    _data(client.get(_curl(project, f"/wbs/{setup['wbs']['id']}")))
    after = snapshot()
    assert before == after


def test_project_switch_does_not_show_old_records(client: TestClient) -> None:
    project_a = _project(client, f"MC-{uuid4().hex[:6]}")
    project_b = _project(client, f"MC-{uuid4().hex[:6]}")
    setup = _chain(client, project_a, received="10", used="10", allocate="10")
    _data(
        _allocate_cost(
            client,
            project_a,
            site_log_id=setup["log_id"],
            usage_record_id=setup["usage_id"],
            movement_id=setup["movement"]["id"],
        ),
        201,
    )
    summary_a = _summary(client, project_a)
    summary_b = _summary(client, project_b)
    assert Decimal(summary_a["allocated_amount"]) == Decimal("1000.00")
    assert Decimal(summary_b["allocated_amount"]) == Decimal("0")
    assert summary_b["allocation_count"] == 0
    assert _data(client.get(_curl(project_b, "/allocations"))) == []
    detail_b = _data(client.get(_curl(project_b, "/detail")))
    assert detail_b["records"] == []

