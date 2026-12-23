"""P1-INTEGRATION-018 FIX-01：多出库流水、多采购价格来源的成本归集准确性专项测试。

全部通过真实 FastAPI TestClient + InMemory Repository 验证。覆盖：
指定出库流水计价绑定、同一出库流水多来源分配拆分计价、来源级幂等/并发、
预览剩余数量、Decimal 精度、汇总一致性、跨项目拒绝与只读约束。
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


@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    get_settings.cache_clear()
    with TestClient(create_app()) as test_client:
        yield test_client
    get_settings.cache_clear()


def _project(client: TestClient) -> str:
    token = uuid4().hex[:8]
    response = client.post(BASE, json={"code": f"FIX-{token}", "name": f"修复项目{token}"})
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


def _materials(client: TestClient, project_id: str) -> dict[str, str]:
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
    return {
        "material_id": material["id"],
        "warehouse_id": warehouse["id"],
        "category_id": category["id"],
    }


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


def _reverse_receipt(client: TestClient, project_id: str, receipt_id: str) -> None:
    response = client.post(_murl(project_id, f"/receipts/{receipt_id}/reverse"))
    assert response.status_code in (200, 201), response.text


def _procurement_chain(
    client: TestClient, project_id: str, *, quantity: str, unit_price: str
) -> dict[str, Any]:
    """建立真实采购订单 → 到货批次 → 验收，返回订单与明细/验收 ID。"""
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


def _wbs(client: TestClient, project_id: str) -> dict[str, Any]:
    return _data(
        client.post(
            f"{BASE}/{project_id}/wbs",
            json={"code": f"WBS-{uuid4().hex[:6]}", "name": "主体结构施工"},
        ),
        201,
    )


def _log(client: TestClient, project_id: str, wbs_task_id: str, date: str) -> str:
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
    material_id: str,
    quantity: str,
    wbs_task_id: str,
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


def _allocate_cost(
    client: TestClient,
    project_id: str,
    *,
    site_log_id: str,
    usage_record_id: str,
    movement_id: str,
    allocation_id: str,
    quantity: str | None = None,
    request_id: str | None = None,
) -> Any:
    payload: dict[str, Any] = {
        "site_log_id": site_log_id,
        "usage_record_id": usage_record_id,
        "movement_id": movement_id,
        "allocation_id": allocation_id,
        "request_id": request_id or uuid4().hex,
    }
    if quantity is not None:
        payload["quantity"] = quantity
    return client.post(_curl(project_id, "/allocations"), json=payload)


def _preview(client: TestClient, project_id: str, log_id: str, usage_id: str) -> dict[str, Any]:
    return _data(client.get(_curl(project_id, f"/previews/{log_id}/usages/{usage_id}")))


def _summary(client: TestClient, project_id: str) -> dict[str, Any]:
    return _data(client.get(_curl(project_id)))


def _detail(client: TestClient, project_id: str) -> dict[str, Any]:
    return _data(client.get(_curl(project_id, "/detail")))


def _wbs_cost(client: TestClient, project_id: str, wbs_task_id: str) -> dict[str, Any]:
    return _data(client.get(_curl(project_id, f"/wbs/{wbs_task_id}")))


def _source(
    client: TestClient,
    project_id: str,
    log_id: str,
    usage_id: str,
    movement_id: str,
) -> dict[str, Any]:
    trace = _data(client.get(_turl(project_id, f"/site-logs/{log_id}/usages/{usage_id}")))
    link = next(item for item in trace["links"] if item["movement_id"] == movement_id)
    return str(link["sources"][0]["allocation_id"])


def _setup_source(
    client: TestClient,
    project_id: str,
    materials: dict[str, str],
    *,
    quantity: str,
    unit_price: str,
    with_procurement: bool = True,
) -> dict[str, Any]:
    """建立一条完整可核实来源：采购（可选）→ 入库单 → 来源分配候选入库流水。"""
    receipt = _receipt(
        client, project_id, materials["warehouse_id"], materials["material_id"], quantity
    )
    inbound = _receipt_movements(client, project_id, receipt["id"])[0]
    chain: dict[str, Any] = {}
    if with_procurement:
        chain = _procurement_chain(
            client, project_id, quantity=quantity, unit_price=unit_price
        )
        _procurement_link(
            client,
            project_id,
            material_receipt_id=receipt["id"],
            acceptance_id=chain["acceptance_id"],
            order_line_id=chain["order_line_id"],
            material_id=materials["material_id"],
            quantity=quantity,
        )
    return {"receipt": receipt, "inbound": inbound, **chain}


# ---------------------------------------------------------------------------
# 1-2. 同一使用记录关联两条出库流水，不同采购价格
# ---------------------------------------------------------------------------


def _two_issues_two_prices(client: TestClient) -> dict[str, Any]:
    project = _project(client)
    materials = _materials(client, project)
    src_a = _setup_source(client, project, materials, quantity="5", unit_price="100")
    src_b = _setup_source(client, project, materials, quantity="3", unit_price="200")
    issue_a = _issue(client, project, materials["warehouse_id"], materials["material_id"], "5")
    issue_b = _issue(client, project, materials["warehouse_id"], materials["material_id"], "3")
    _allocate_issue(
        client,
        project,
        outbound_movement_id=issue_a["movement"]["id"],
        inbound_movement_id=src_a["inbound"]["id"],
        quantity="5",
    )
    _allocate_issue(
        client,
        project,
        outbound_movement_id=issue_b["movement"]["id"],
        inbound_movement_id=src_b["inbound"]["id"],
        quantity="3",
    )
    task = _wbs(client, project)
    log_id = _log(client, project, task["id"], "2026-02-10")
    usage_id = _usage(
        client,
        project,
        log_id,
        material_id=materials["material_id"],
        quantity="8",
        wbs_task_id=task["id"],
    )
    for movement in (issue_a["movement"]["id"], issue_b["movement"]["id"]):
        _link_usage(
            client,
            project,
            site_log_id=log_id,
            usage_record_id=usage_id,
            movement_id=movement,
        )
    return {
        "project": project,
        "materials": materials,
        "log_id": log_id,
        "usage_id": usage_id,
        "task": task,
        "issue_a": issue_a["movement"]["id"],
        "issue_b": issue_b["movement"]["id"],
        "alloc_a": _source(client, project, log_id, usage_id, issue_a["movement"]["id"]),
        "alloc_b": _source(client, project, log_id, usage_id, issue_b["movement"]["id"]),
        "src_a": src_a,
        "src_b": src_b,
    }


def test_two_issue_movements_price_independently(client: TestClient) -> None:
    ctx = _two_issues_two_prices(client)
    p, log_id, usage_id = ctx["project"], ctx["log_id"], ctx["usage_id"]
    preview = _preview(client, p, log_id, usage_id)
    by_movement = {s["movement_id"]: s for s in preview["sources"]}
    assert Decimal(by_movement[ctx["issue_a"]]["unit_price"]) == Decimal("100.00")
    assert Decimal(by_movement[ctx["issue_b"]]["unit_price"]) == Decimal("200.00")
    assert Decimal(by_movement[ctx["issue_a"]]["preview_amount"]) == Decimal("500.00")
    assert Decimal(by_movement[ctx["issue_b"]]["preview_amount"]) == Decimal("600.00")
    assert Decimal(preview["preview_amount"]) == Decimal("1100.00")

    rec_a = _data(
        _allocate_cost(
            client,
            p,
            site_log_id=log_id,
            usage_record_id=usage_id,
            movement_id=ctx["issue_a"],
            allocation_id=ctx["alloc_a"],
        ),
        201,
    )["record"]
    rec_b = _data(
        _allocate_cost(
            client,
            p,
            site_log_id=log_id,
            usage_record_id=usage_id,
            movement_id=ctx["issue_b"],
            allocation_id=ctx["alloc_b"],
        ),
        201,
    )["record"]
    assert Decimal(rec_a["amount"]) == Decimal("500.00")
    assert Decimal(rec_b["amount"]) == Decimal("600.00")
    assert rec_a["order_line_id"] == ctx["src_a"]["order_line_id"]
    assert rec_b["order_line_id"] == ctx["src_b"]["order_line_id"]
    assert Decimal(_summary(client, p)["allocated_amount"]) == Decimal("1100.00")


def test_second_movement_never_uses_first_movement_price(client: TestClient) -> None:
    ctx = _two_issues_two_prices(client)
    p, log_id, usage_id = ctx["project"], ctx["log_id"], ctx["usage_id"]
    rec = _data(
        _allocate_cost(
            client,
            p,
            site_log_id=log_id,
            usage_record_id=usage_id,
            movement_id=ctx["issue_b"],
            allocation_id=ctx["alloc_b"],
        ),
        201,
    )["record"]
    assert Decimal(rec["unit_price"]) == Decimal("200.00")
    assert Decimal(rec["amount"]) == Decimal("600.00")
    assert rec["order_id"] == ctx["src_b"]["order"]["id"]
    assert rec["order_line_id"] == ctx["src_b"]["order_line_id"]
    assert rec["receipt_id"] == ctx["src_b"]["receipt"]["id"]


# ---------------------------------------------------------------------------
# 3-6. 同一出库流水多来源分配
# ---------------------------------------------------------------------------


def _issue_with_two_sources(
    client: TestClient, *, price_a: str = "100", price_b: str = "200"
) -> dict[str, Any]:
    project = _project(client)
    materials = _materials(client, project)
    src_a = _setup_source(client, project, materials, quantity="6", unit_price=price_a)
    src_b = _setup_source(client, project, materials, quantity="4", unit_price=price_b)
    issue = _issue(client, project, materials["warehouse_id"], materials["material_id"], "10")
    _allocate_issue(
        client,
        project,
        outbound_movement_id=issue["movement"]["id"],
        inbound_movement_id=src_a["inbound"]["id"],
        quantity="6",
    )
    _allocate_issue(
        client,
        project,
        outbound_movement_id=issue["movement"]["id"],
        inbound_movement_id=src_b["inbound"]["id"],
        quantity="4",
    )
    task = _wbs(client, project)
    log_id = _log(client, project, task["id"], "2026-02-10")
    usage_id = _usage(
        client,
        project,
        log_id,
        material_id=materials["material_id"],
        quantity="10",
        wbs_task_id=task["id"],
    )
    _link_usage(
        client,
        project,
        site_log_id=log_id,
        usage_record_id=usage_id,
        movement_id=issue["movement"]["id"],
    )
    trace = _data(client.get(_turl(project, f"/site-logs/{log_id}/usages/{usage_id}")))
    link = next(item for item in trace["links"] if item["movement_id"] == issue["movement"]["id"])
    return {
        "project": project,
        "materials": materials,
        "log_id": log_id,
        "usage_id": usage_id,
        "task": task,
        "movement": issue["movement"]["id"],
        "sources": link["sources"],
        "src_a": src_a,
        "src_b": src_b,
    }


def test_two_sources_same_movement_different_orders_and_prices(client: TestClient) -> None:
    ctx = _issue_with_two_sources(client)
    p, log_id, usage_id, movement = (
        ctx["project"],
        ctx["log_id"],
        ctx["usage_id"],
        ctx["movement"],
    )
    preview = _preview(client, p, log_id, usage_id)
    assert len(preview["sources"]) == 2
    assert [s["order_line_id"] for s in preview["sources"]] == [
        ctx["src_a"]["order_line_id"],
        ctx["src_b"]["order_line_id"],
    ]
    assert [Decimal(s["unit_price"]) for s in preview["sources"]] == [
        Decimal("100.00"),
        Decimal("200.00"),
    ]
    assert Decimal(preview["preview_amount"]) == Decimal("1400.00")

    for source in preview["sources"]:
        _data(
            _allocate_cost(
                client,
                p,
                site_log_id=log_id,
                usage_record_id=usage_id,
                movement_id=movement,
                allocation_id=source["allocation_id"],
            ),
            201,
        )
    records = _data(client.get(_curl(p, "/allocations")))
    assert len(records) == 2
    assert sum((Decimal(r["amount"]) for r in records), Decimal("0")) == Decimal("1400.00")
    assert sum((Decimal(r["quantity"]) for r in records), Decimal("0")) == Decimal("10.000")


def test_all_sources_cover_full_issue_quantity(client: TestClient) -> None:
    ctx = _issue_with_two_sources(client)
    p, log_id, usage_id, movement = (
        ctx["project"],
        ctx["log_id"],
        ctx["usage_id"],
        ctx["movement"],
    )
    preview = _preview(client, p, log_id, usage_id)
    assert sum(
        (Decimal(s["verified_quantity"]) for s in preview["sources"]), Decimal("0")
    ) == Decimal("10.000")
    assert Decimal(preview["verified_quantity"]) == Decimal("10.000")
    assert Decimal(preview["uncovered_quantity"]) == Decimal("0")
    for source in preview["sources"]:
        _data(
            _allocate_cost(
                client,
                p,
                site_log_id=log_id,
                usage_record_id=usage_id,
                movement_id=movement,
                allocation_id=source["allocation_id"],
            ),
            201,
        )
    after = _preview(client, p, log_id, usage_id)
    assert Decimal(after["already_allocated_quantity"]) == Decimal("10.000")
    assert Decimal(after["remaining_allocatable_quantity"]) == Decimal("0")
    assert after["status"] == "allocated"


def test_one_invalid_source_is_excluded(client: TestClient) -> None:
    ctx = _issue_with_two_sources(client)
    p, log_id, usage_id, movement = (
        ctx["project"],
        ctx["log_id"],
        ctx["usage_id"],
        ctx["movement"],
    )
    # 补足库存后冲销第二来源入库单，使第二来源失效
    _receipt(
        client, p, ctx["materials"]["warehouse_id"], ctx["materials"]["material_id"], "4"
    )
    _reverse_receipt(client, p, ctx["src_b"]["receipt"]["id"])
    preview = _preview(client, p, log_id, usage_id)
    assert Decimal(preview["verified_quantity"]) == Decimal("6.000")
    assert Decimal(preview["invalid_source_quantity"]) == Decimal("4.000")
    assert Decimal(preview["preview_amount"]) == Decimal("600.00")
    assert preview["sources"][1]["amount_status"] == "amount_unverifiable"
    failed = _allocate_cost(
        client,
        p,
        site_log_id=log_id,
        usage_record_id=usage_id,
        movement_id=movement,
        allocation_id=preview["sources"][1]["allocation_id"],
    )
    assert failed.status_code in (400, 409, 422), failed.text
    _data(
        _allocate_cost(
            client,
            p,
            site_log_id=log_id,
            usage_record_id=usage_id,
            movement_id=movement,
            allocation_id=preview["sources"][0]["allocation_id"],
        ),
        201,
    )
    assert Decimal(_summary(client, p)["allocated_amount"]) == Decimal("600.00")


def test_one_source_without_price_stays_unverifiable(client: TestClient) -> None:
    project = _project(client)
    materials = _materials(client, project)
    src_a = _setup_source(client, project, materials, quantity="6", unit_price="100")
    src_b = _setup_source(
        client, project, materials, quantity="4", unit_price="0", with_procurement=False
    )
    issue = _issue(client, project, materials["warehouse_id"], materials["material_id"], "10")
    for src, qty in ((src_a, "6"), (src_b, "4")):
        _allocate_issue(
            client,
            project,
            outbound_movement_id=issue["movement"]["id"],
            inbound_movement_id=src["inbound"]["id"],
            quantity=qty,
        )
    task = _wbs(client, project)
    log_id = _log(client, project, task["id"], "2026-02-10")
    usage_id = _usage(
        client,
        project,
        log_id,
        material_id=materials["material_id"],
        quantity="10",
        wbs_task_id=task["id"],
    )
    _link_usage(
        client,
        project,
        site_log_id=log_id,
        usage_record_id=usage_id,
        movement_id=issue["movement"]["id"],
    )
    preview = _preview(client, project, log_id, usage_id)
    priced = next(s for s in preview["sources"] if s["amount_status"] == "verifiable")
    unpriced = next(s for s in preview["sources"] if s["amount_status"] == "amount_unverifiable")
    assert Decimal(priced["verified_quantity"]) == Decimal("6.000")
    assert Decimal(priced["preview_amount"]) == Decimal("600.00")
    assert Decimal(unpriced["verified_quantity"]) == Decimal("4.000")
    assert unpriced["preview_amount"] is None
    assert unpriced["amount_unverifiable_reason"]
    assert Decimal(preview["amount_unverifiable_quantity"]) == Decimal("4.000")
    assert Decimal(preview["preview_amount"]) == Decimal("600.00")
    rejected = _allocate_cost(
        client,
        project,
        site_log_id=log_id,
        usage_record_id=usage_id,
        movement_id=issue["movement"]["id"],
        allocation_id=unpriced["allocation_id"],
    )
    assert rejected.status_code in (400, 409, 422), rejected.text
    _data(
        _allocate_cost(
            client,
            project,
            site_log_id=log_id,
            usage_record_id=usage_id,
            movement_id=issue["movement"]["id"],
            allocation_id=priced["allocation_id"],
        ),
        201,
    )
    assert Decimal(_summary(client, project)["allocated_amount"]) == Decimal("600.00")


# ---------------------------------------------------------------------------
# 7-12. 来源级幂等、并发与部分归集
# ---------------------------------------------------------------------------


def test_same_source_allocation_duplicate_is_idempotent(client: TestClient) -> None:
    ctx = _issue_with_two_sources(client)
    p, log_id, usage_id, movement = (
        ctx["project"],
        ctx["log_id"],
        ctx["usage_id"],
        ctx["movement"],
    )
    allocation_id = ctx["sources"][0]["allocation_id"]
    request_id = uuid4().hex
    first = _data(
        _allocate_cost(
            client,
            p,
            site_log_id=log_id,
            usage_record_id=usage_id,
            movement_id=movement,
            allocation_id=allocation_id,
            request_id=request_id,
        ),
        201,
    )
    second = _data(
        _allocate_cost(
            client,
            p,
            site_log_id=log_id,
            usage_record_id=usage_id,
            movement_id=movement,
            allocation_id=allocation_id,
            request_id=request_id,
        ),
        201,
    )
    assert second["idempotent_replay"] is True
    assert second["record"]["id"] == first["record"]["id"]
    assert len(_data(client.get(_curl(p, "/allocations")))) == 1


def test_different_source_allocations_can_be_allocated_separately(client: TestClient) -> None:
    ctx = _issue_with_two_sources(client)
    p, log_id, usage_id, movement = (
        ctx["project"],
        ctx["log_id"],
        ctx["usage_id"],
        ctx["movement"],
    )
    first = _data(
        _allocate_cost(
            client,
            p,
            site_log_id=log_id,
            usage_record_id=usage_id,
            movement_id=movement,
            allocation_id=ctx["sources"][0]["allocation_id"],
            quantity="2",
        ),
        201,
    )["record"]
    second = _data(
        _allocate_cost(
            client,
            p,
            site_log_id=log_id,
            usage_record_id=usage_id,
            movement_id=movement,
            allocation_id=ctx["sources"][1]["allocation_id"],
            quantity="3",
        ),
        201,
    )["record"]
    assert first["allocation_id"] == ctx["sources"][0]["allocation_id"]
    assert second["allocation_id"] == ctx["sources"][1]["allocation_id"]
    assert Decimal(first["amount"]) == Decimal("200.00")
    assert Decimal(second["amount"]) == Decimal("600.00")


def test_changing_quantity_cannot_bypass_source_idempotency(client: TestClient) -> None:
    ctx = _issue_with_two_sources(client)
    p, log_id, usage_id, movement = (
        ctx["project"],
        ctx["log_id"],
        ctx["usage_id"],
        ctx["movement"],
    )
    allocation_id = ctx["sources"][0]["allocation_id"]
    request_id = uuid4().hex
    first = _data(
        _allocate_cost(
            client,
            p,
            site_log_id=log_id,
            usage_record_id=usage_id,
            movement_id=movement,
            allocation_id=allocation_id,
            quantity="1",
            request_id=request_id,
        ),
        201,
    )["record"]
    assert Decimal(first["requested_quantity"]) == Decimal("1.000")
    replay = _allocate_cost(
        client,
        p,
        site_log_id=log_id,
        usage_record_id=usage_id,
        movement_id=movement,
        allocation_id=allocation_id,
        quantity="6",
        request_id=request_id,
    )
    assert replay.status_code in (400, 409, 422), replay.text
    assert len(_data(client.get(_curl(p, "/allocations")))) == 1
    assert Decimal(_summary(client, p)["allocated_amount"]) == Decimal("100.00")


def test_partial_allocation_preview_deducts_remaining(client: TestClient) -> None:
    ctx = _issue_with_two_sources(client)
    p, log_id, usage_id, movement = (
        ctx["project"],
        ctx["log_id"],
        ctx["usage_id"],
        ctx["movement"],
    )
    allocation_id = ctx["sources"][0]["allocation_id"]
    _data(
        _allocate_cost(
            client,
            p,
            site_log_id=log_id,
            usage_record_id=usage_id,
            movement_id=movement,
            allocation_id=allocation_id,
            quantity="2",
        ),
        201,
    )
    preview = _preview(client, p, log_id, usage_id)
    first = next(s for s in preview["sources"] if s["allocation_id"] == allocation_id)
    second = next(s for s in preview["sources"] if s["allocation_id"] != allocation_id)
    assert Decimal(first["verified_quantity"]) == Decimal("6.000")
    assert Decimal(first["already_allocated_quantity"]) == Decimal("2.000")
    assert Decimal(first["remaining_quantity"]) == Decimal("4.000")
    assert Decimal(first["preview_amount"]) == Decimal("400.00")
    assert Decimal(second["remaining_quantity"]) == Decimal("4.000")
    assert Decimal(second["preview_amount"]) == Decimal("800.00")
    assert Decimal(preview["preview_amount"]) == Decimal("1200.00")
    assert preview["status"] == "partial"


def test_concurrent_same_source_posts_once(client: TestClient) -> None:
    ctx = _issue_with_two_sources(client)
    p, log_id, usage_id, movement = (
        ctx["project"],
        ctx["log_id"],
        ctx["usage_id"],
        ctx["movement"],
    )
    allocation_id = ctx["sources"][0]["allocation_id"]
    request_id = uuid4().hex

    def submit(_: int) -> int:
        return _allocate_cost(
            client,
            p,
            site_log_id=log_id,
            usage_record_id=usage_id,
            movement_id=movement,
            allocation_id=allocation_id,
            request_id=request_id,
        ).status_code

    with ThreadPoolExecutor(max_workers=6) as pool:
        assert all(status == 201 for status in pool.map(submit, range(6)))
    assert len(_data(client.get(_curl(p, "/allocations")))) == 1
    assert Decimal(_summary(client, p)["allocated_amount"]) == Decimal("600.00")


def test_concurrent_different_sources_both_post(client: TestClient) -> None:
    ctx = _issue_with_two_sources(client)
    p, log_id, usage_id, movement = (
        ctx["project"],
        ctx["log_id"],
        ctx["usage_id"],
        ctx["movement"],
    )
    ids = [s["allocation_id"] for s in ctx["sources"]]

    def submit(allocation_id: str) -> int:
        return _allocate_cost(
            client,
            p,
            site_log_id=log_id,
            usage_record_id=usage_id,
            movement_id=movement,
            allocation_id=allocation_id,
            request_id=f"req-{allocation_id}",
        ).status_code

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert all(status == 201 for status in pool.map(submit, ids * 2))
    records = _data(client.get(_curl(p, "/allocations")))
    assert len(records) == 2
    assert {r["allocation_id"] for r in records} == set(ids)
    assert Decimal(_summary(client, p)["allocated_amount"]) == Decimal("1400.00")


# ---------------------------------------------------------------------------
# 13-20. 数量上限、跨项目、汇总一致、精度、失败原子性、只读、刷新与切换
# ---------------------------------------------------------------------------


def test_quantity_cannot_exceed_source_verified_quantity(client: TestClient) -> None:
    ctx = _issue_with_two_sources(client)
    p, log_id, usage_id, movement = (
        ctx["project"],
        ctx["log_id"],
        ctx["usage_id"],
        ctx["movement"],
    )
    over = _allocate_cost(
        client,
        p,
        site_log_id=log_id,
        usage_record_id=usage_id,
        movement_id=movement,
        allocation_id=ctx["sources"][0]["allocation_id"],
        quantity="6.001",
    )
    assert over.status_code in (400, 422), over.text
    assert _data(client.get(_curl(p, "/allocations"))) == []


def test_cross_project_source_rejected(client: TestClient) -> None:
    ctx = _issue_with_two_sources(client)
    other = _project(client)
    response = _allocate_cost(
        client,
        other,
        site_log_id=ctx["log_id"],
        usage_record_id=ctx["usage_id"],
        movement_id=ctx["movement"],
        allocation_id=ctx["sources"][0]["allocation_id"],
    )
    assert response.status_code in (400, 404, 422), response.text
    assert _data(client.get(_curl(other, "/allocations"))) == []


def test_project_summary_equals_detail_records(client: TestClient) -> None:
    ctx = _two_issues_two_prices(client)
    p, log_id, usage_id = ctx["project"], ctx["log_id"], ctx["usage_id"]
    _data(
        _allocate_cost(
            client,
            p,
            site_log_id=log_id,
            usage_record_id=usage_id,
            movement_id=ctx["issue_a"],
            allocation_id=ctx["alloc_a"],
        ),
        201,
    )
    _data(
        _allocate_cost(
            client,
            p,
            site_log_id=log_id,
            usage_record_id=usage_id,
            movement_id=ctx["issue_b"],
            allocation_id=ctx["alloc_b"],
        ),
        201,
    )
    detail = _detail(client, p)
    expected = sum((Decimal(r["amount"]) for r in detail["records"]), Decimal("0"))
    assert Decimal(detail["summary"]["allocated_amount"]) == expected == Decimal("1100.00")
    assert Decimal(_summary(client, p)["allocated_amount"]) == expected
    assert sum(
        (Decimal(row["allocated_amount"]) for row in detail["summary"]["by_material"]),
        Decimal("0"),
    ) == expected


def test_wbs_summary_equals_corresponding_records(client: TestClient) -> None:
    ctx = _issue_with_two_sources(client)
    p, log_id, usage_id, movement = (
        ctx["project"],
        ctx["log_id"],
        ctx["usage_id"],
        ctx["movement"],
    )
    for source in ctx["sources"]:
        _data(
            _allocate_cost(
                client,
                p,
                site_log_id=log_id,
                usage_record_id=usage_id,
                movement_id=movement,
                allocation_id=source["allocation_id"],
            ),
            201,
        )
    wbs = _wbs_cost(client, p, ctx["task"]["id"])
    records = [
        r for r in _detail(client, p)["records"] if r["wbs_task_id"] == ctx["task"]["id"]
    ]
    expected = sum((Decimal(r["amount"]) for r in records), Decimal("0"))
    assert Decimal(wbs["allocated_amount"]) == expected == Decimal("1400.00")
    assert sum((Decimal(row["allocated_amount"]) for row in wbs["rows"]), Decimal("0")) == expected


def test_decimal_precision_and_rounding_half_up(client: TestClient) -> None:
    assert tax_inclusive_amount(Decimal("1.000"), Decimal("0.005"), Decimal("0")) == Decimal(
        "0.01"
    )
    assert tax_inclusive_amount(Decimal("1.000"), Decimal("100.00"), Decimal("13")) == Decimal(
        "113.00"
    )
    ctx = _issue_with_two_sources(client, price_a="0.335", price_b="200")
    p, log_id, usage_id, movement = (
        ctx["project"],
        ctx["log_id"],
        ctx["usage_id"],
        ctx["movement"],
    )
    rec = _data(
        _allocate_cost(
            client,
            p,
            site_log_id=log_id,
            usage_record_id=usage_id,
            movement_id=movement,
            allocation_id=ctx["sources"][0]["allocation_id"],
            quantity="1.111",
        ),
        201,
    )["record"]
    expected = tax_inclusive_amount(
        Decimal("1.111"), Decimal(rec["unit_price"]), Decimal(rec["tax_rate"])
    )
    assert Decimal(rec["quantity"]) == Decimal("1.111")
    assert Decimal(rec["unit_price"]) == Decimal("0.34")
    assert Decimal(rec["amount"]) == expected == Decimal("0.38")


def test_failed_allocation_leaves_no_partial_records(client: TestClient) -> None:
    ctx = _issue_with_two_sources(client)
    p, log_id, usage_id, movement = (
        ctx["project"],
        ctx["log_id"],
        ctx["usage_id"],
        ctx["movement"],
    )
    for quantity in ("0", "-1", "100", "6.001"):
        response = _allocate_cost(
            client,
            p,
            site_log_id=log_id,
            usage_record_id=usage_id,
            movement_id=movement,
            allocation_id=ctx["sources"][0]["allocation_id"],
            quantity=quantity,
        )
        assert response.status_code in (400, 422), response.text
    assert _data(client.get(_curl(p, "/allocations"))) == []
    assert Decimal(_summary(client, p)["allocated_amount"]) == Decimal("0")


def test_queries_and_preview_do_not_mutate_upstream(client: TestClient) -> None:
    ctx = _issue_with_two_sources(client)
    p, log_id, usage_id = ctx["project"], ctx["log_id"], ctx["usage_id"]

    def snapshot() -> tuple[Any, Any, Any, Any]:
        return (
            _data(client.get(_murl(p, "/movements"))),
            _data(client.get(f"{LOG_BASE}/{p}/logs/{log_id}")),
            _data(client.get(_aurl(p, "/allocations"))),
            _data(client.get(_murl(p, "/receipts"))),
        )

    before = snapshot()
    for _ in range(2):
        _preview(client, p, log_id, usage_id)
        _summary(client, p)
        _detail(client, p)
        _wbs_cost(client, p, ctx["task"]["id"])
    assert before == snapshot()


def test_refresh_and_project_switch_isolate_data(client: TestClient) -> None:
    ctx = _issue_with_two_sources(client)
    p, log_id, usage_id, movement = (
        ctx["project"],
        ctx["log_id"],
        ctx["usage_id"],
        ctx["movement"],
    )
    _data(
        _allocate_cost(
            client,
            p,
            site_log_id=log_id,
            usage_record_id=usage_id,
            movement_id=movement,
            allocation_id=ctx["sources"][0]["allocation_id"],
        ),
        201,
    )
    for _ in range(3):
        assert Decimal(_summary(client, p)["allocated_amount"]) == Decimal("600.00")
    other = _project(client)
    assert Decimal(_summary(client, other)["allocated_amount"]) == Decimal("0")
    assert _detail(client, other)["records"] == []
    assert _data(client.get(_curl(other, "/allocations"))) == []
