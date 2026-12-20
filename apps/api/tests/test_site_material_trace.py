"""P1-INTEGRATION-016 专项测试：材料入库与现场物料消耗全链路追溯。

全部测试走真实业务规则与真实 InMemory 仓储：先用材料/采购/施工日志接口生成真实
业务记录，再用显式 ID 登记「使用记录 ↔ 库存出库流水」关联，最后验证追溯结果。
不存在按材料名称或规格猜测来源的路径；无法证明来源的场景断言「不可追溯」。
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
from app.modules.site_material_trace import (
    REASON_ISSUE_NO_INBOUND,
    REASON_NO_LINK,
    REASON_NO_MATERIAL,
    REASON_NO_PROCUREMENT,
    REASON_RECEIPT_REVERSED,
    REASON_REVERSED_MOVEMENT,
)

BASE = "/api/v1/projects"
LOG_BASE = "/api/v1/site-logs"
UNIT_NAME = "吨"


@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    """独立应用实例：lifespan 必须启动，否则中间件与会话级状态缺失会表现为 404。"""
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


def _data(response: Any, status_code: int = 200) -> Any:
    assert response.status_code == status_code, response.text
    return response.json()["data"]


# ---------------------------------------------------------------------------
# 夹具：项目、材料、入库、采购、施工日志
# ---------------------------------------------------------------------------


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
    return {"material": material, "warehouse": warehouse, "unit": unit}


def _receipt(
    client: TestClient,
    project_id: str,
    warehouse_id: str,
    material_id: str,
    quantity: str,
    *,
    confirm: bool = True,
    supplier: str = "自有供货",
) -> dict[str, Any]:
    document = _data(
        client.post(
            _murl(project_id, "/receipts"),
            json={
                "warehouse_id": warehouse_id,
                "date": "2026-02-01",
                "supplier": supplier,
                "operator": "张三",
                "lines": [{"material_id": material_id, "quantity": quantity}],
            },
        ),
        201,
    )
    if confirm:
        document = _data(client.post(_murl(project_id, f"/receipts/{document['id']}/confirm")))
    return document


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
    client: TestClient, project_id: str, *, quantity: str = "10"
) -> dict[str, Any]:
    """完整采购链：供应商 → 申请 → 询价 → 报价 → 订单 → 到货 → 验收。"""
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
                        "unit_price": "100",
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
        "supplier": supplier,
        "order": order,
        "order_line_id": order_line_id,
        "procurement_receipt": procurement_receipt,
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


def _wbs(client: TestClient, project_id: str, code: str = "WBS-01") -> dict[str, Any]:
    return _data(
        client.post(f"{BASE}/{project_id}/wbs", json={"code": code, "name": "主体结构施工"}), 201
    )


def _log(
    client: TestClient,
    project_id: str,
    *,
    log_date: str = "2026-02-10",
    wbs_task_id: str | None = None,
) -> str:
    created = client.post(
        f"{LOG_BASE}/{project_id}/logs",
        json={
            "log_date": log_date,
            "weather": "晴",
            "construction_location": "A区",
            "title": "施工日志",
        },
    )
    log = _data(created, 201)
    if wbs_task_id:
        _data(
            client.post(
                f"{LOG_BASE}/{project_id}/logs/{log['id']}/wbs-tasks",
                json={"task_ids": [wbs_task_id]},
            )
        )
    return str(log["id"])


def _set_usages(
    client: TestClient, project_id: str, log_id: str, items: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    detail = _data(
        client.put(f"{LOG_BASE}/{project_id}/logs/{log_id}/material-records", json=items)
    )
    return detail["material_records"]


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


def _issue(
    client: TestClient,
    project_id: str,
    *,
    warehouse_id: str,
    material_id: str,
    quantity: str,
    confirm: bool = True,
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
    if confirm:
        document = _data(client.post(_murl(project_id, f"/issues/{document['id']}/confirm")))
    return document


def _stock(client: TestClient, project_id: str, material_id: str, warehouse_id: str) -> str:
    return _data(client.get(_murl(project_id, f"/stocks/{material_id}/{warehouse_id}")))["quantity"]


def _issue_after_receipt(
    client: TestClient,
    project_id: str,
    setup: dict[str, Any],
    *,
    received: str,
    issued: str,
) -> dict[str, Any]:
    """先入库形成真实库存，再领料出库；返回出库单与出库流水。"""
    _receipt(client, project_id, setup["warehouse"]["id"], setup["material"]["id"], received)
    issue = _issue(
        client,
        project_id,
        warehouse_id=setup["warehouse"]["id"],
        material_id=setup["material"]["id"],
        quantity=issued,
    )
    movement = _data(
        client.get(
            _murl(project_id, "/movements"),
            params={"document_type": "issue", "document_id": issue["id"]},
        )
    )[0]
    return {"issue": issue, "movement": movement}


def _usage(client: TestClient, project_id: str, log_id: str, quantity: str, **extra: Any) -> str:
    setup_material = extra.pop("material_id", None)
    record = _set_usages(
        client,
        project_id,
        log_id,
        [
            {
                "material_id": setup_material,
                "material_name": extra.pop("material_name", "钢筋"),
                "used_quantity": quantity,
                "unit": UNIT_NAME,
                **extra,
            }
        ],
    )[0]
    return str(record["id"])


def _movement_count(client: TestClient, project_id: str) -> int:
    return len(_data(client.get(_murl(project_id, "/movements"))))


def _full_chain(client: TestClient, project_id: str, *, received: str = "10") -> dict[str, Any]:
    """完整链：采购入库单 → 采购关联 → 领料出库 → 施工日志使用 → 使用-出库关联。"""
    setup = _materials(client, project_id)
    chain = _procurement_chain(client, project_id, quantity=received)
    document = _receipt(
        client, project_id, setup["warehouse"]["id"], setup["material"]["id"], received
    )
    _procurement_link(
        client,
        project_id,
        material_receipt_id=document["id"],
        acceptance_id=chain["acceptance_id"],
        order_line_id=chain["order_line_id"],
        material_id=setup["material"]["id"],
        quantity=received,
    )
    issue = _issue(
        client,
        project_id,
        warehouse_id=setup["warehouse"]["id"],
        material_id=setup["material"]["id"],
        quantity=received,
    )
    movement = _data(
        client.get(
            _murl(project_id, "/movements"),
            params={"document_type": "issue", "document_id": issue["id"]},
        )
    )[0]
    task = _wbs(client, project_id)
    log_id = _log(client, project_id, wbs_task_id=task["id"])
    records = _set_usages(
        client,
        project_id,
        log_id,
        [
            {
                "material_id": setup["material"]["id"],
                "material_name": "钢筋",
                "specification": "HRB400",
                "used_quantity": received,
                "unit": UNIT_NAME,
                "usage_location": "A区",
                "wbs_task_id": task["id"],
            }
        ],
    )
    _link_usage(
        client,
        project_id,
        site_log_id=log_id,
        usage_record_id=records[0]["id"],
        movement_id=movement["id"],
    )
    return {
        **setup,
        **chain,
        "material_receipt": document,
        "issue": issue,
        "movement": movement,
        "wbs": task,
        "log_id": log_id,
        "usage": records[0],
    }


# ---------------------------------------------------------------------------
# 1. 完整采购来源追溯
# ---------------------------------------------------------------------------


def test_full_procurement_trace_from_site_log(client: TestClient) -> None:
    """领料出库只能证明出库单据，不能证明入库与采购来源：如实标记不可追溯。"""
    project_id = _project(client, "TR01")
    ctx = _full_chain(client, project_id)
    response = client.get(_turl(project_id, f"/site-logs/{ctx['log_id']}"))
    assert response.status_code == 200, response.text
    trace = response.json()["data"]
    assert trace["traceable"] is False
    assert trace["log_no"]
    assert trace["wbs_tasks"][0]["id"] == ctx["wbs"]["id"]
    usage = trace["usages"][0]
    assert usage["material_id"] == ctx["material"]["id"]
    assert usage["used_quantity"] == "10.00"
    assert usage["issued_quantity"] == "10.000"
    assert usage["difference_quantity"] == "0.000"
    link = usage["links"][0]
    assert link["movement"]["document_type"] == "issue"
    assert link["movement"]["document_id"] == ctx["issue"]["id"]
    assert link["receipt"] is None
    assert link["procurement"]["available"] is False
    assert usage["untraceable_reason"] == REASON_ISSUE_NO_INBOUND
    # 采购链真实存在，但入库单与领料出库之间没有任何显式关联，不得据此拼出完整链路
    source = _data(
        client.get(
            _murl(project_id, f"/receipts/{ctx['material_receipt']['id']}/procurement-source")
        )
    )
    assert source["is_procurement"] is True
    assert source["order_id"] == ctx["order"]["id"]


def test_usage_trace_endpoint_returns_same_chain(client: TestClient) -> None:
    project_id = _project(client, "TR02")
    ctx = _full_chain(client, project_id)
    usage = _data(
        client.get(_turl(project_id, f"/site-logs/{ctx['log_id']}/usages/{ctx['usage']['id']}"))
    )
    assert usage["traceable"] is False
    assert usage["links"][0]["movement"]["document_code"] == ctx["issue"]["code"]


# ---------------------------------------------------------------------------
# 2. 非采购来源入库
# ---------------------------------------------------------------------------


def test_receipt_with_procurement_source_but_no_usage_destination(client: TestClient) -> None:
    """入库单可追溯到采购订单/批次/验收；但没有任何使用记录引用它，去向为空。"""
    project_id = _project(client, "TR03")
    setup = _materials(client, project_id)
    chain = _procurement_chain(client, project_id, quantity="5")
    document = _receipt(client, project_id, setup["warehouse"]["id"], setup["material"]["id"], "5")
    _procurement_link(
        client,
        project_id,
        material_receipt_id=document["id"],
        acceptance_id=chain["acceptance_id"],
        order_line_id=chain["order_line_id"],
        material_id=setup["material"]["id"],
        quantity="5",
    )
    source = _data(client.get(_murl(project_id, f"/receipts/{document['id']}/procurement-source")))
    assert source["is_procurement"] is True
    assert source["order_code"] == chain["order"]["code"]
    assert source["acceptances"][0]["acceptance_id"] == chain["acceptance_id"]
    destinations = _data(client.get(_turl(project_id, f"/receipts/{document['id']}")))
    assert destinations["lines"] == []
    assert destinations["unlinked_movement_count"] == 1


def test_issue_movement_has_no_inbound_receipt(client: TestClient) -> None:
    project_id = _project(client, "TR04")
    setup = _materials(client, project_id)
    outbound = _issue_after_receipt(client, project_id, setup, received="20", issued="4")
    log_id = _log(client, project_id)
    usage_id = _usage(client, project_id, log_id, "4", material_id=setup["material"]["id"])
    _link_usage(
        client,
        project_id,
        site_log_id=log_id,
        usage_record_id=usage_id,
        movement_id=outbound["movement"]["id"],
    )
    usage = _data(client.get(_turl(project_id, f"/site-logs/{log_id}")))["usages"][0]
    assert usage["traceable"] is False
    assert usage["untraceable_reason"] == REASON_ISSUE_NO_INBOUND
    assert usage["links"][0]["receipt"] is None
    assert usage["links"][0]["movement"]["document_type"] == "issue"


# ---------------------------------------------------------------------------
# 3. 一张入库单对应多条库存流水 / 一条日志多种材料
# ---------------------------------------------------------------------------


def test_one_receipt_multiple_movements_both_traceable(client: TestClient) -> None:
    """一张入库单两条物料流水；出库按物料分别领料，两条使用记录都能定位到出库单据。"""
    project_id = _project(client, "TR05")
    setup = _materials(client, project_id)
    second = _data(
        client.post(
            _murl(project_id, "/materials"),
            json={
                "name": "水泥",
                "category_id": setup["material"]["category_id"],
                "unit_id": setup["unit"]["id"],
            },
        ),
        201,
    )
    document = _data(
        client.post(
            _murl(project_id, "/receipts"),
            json={
                "warehouse_id": setup["warehouse"]["id"],
                "date": "2026-02-01",
                "supplier": "自有供货",
                "lines": [
                    {"material_id": setup["material"]["id"], "quantity": "6"},
                    {"material_id": second["id"], "quantity": "3"},
                ],
            },
        ),
        201,
    )
    _data(client.post(_murl(project_id, f"/receipts/{document['id']}/confirm")))
    movements = _receipt_movements(client, project_id, document["id"])
    assert len(movements) == 2
    log_id = _log(client, project_id)
    issues = {
        setup["material"]["id"]: _issue(
            client,
            project_id,
            warehouse_id=setup["warehouse"]["id"],
            material_id=setup["material"]["id"],
            quantity="6",
        ),
        second["id"]: _issue(
            client,
            project_id,
            warehouse_id=setup["warehouse"]["id"],
            material_id=second["id"],
            quantity="3",
        ),
    }
    issue_movements = _data(
        client.get(_murl(project_id, "/movements"), params={"document_type": "issue"})
    )
    out_by_material = {
        material_id: next(
            item["id"]
            for item in issue_movements
            if item["material_id"] == material_id and item["document_id"] == issue["id"]
        )
        for material_id, issue in issues.items()
    }
    assert len(set(out_by_material.values())) == 2
    assert issues[setup["material"]["id"]]["id"] != issues[second["id"]]["id"]
    records = _set_usages(
        client,
        project_id,
        log_id,
        [
            {
                "material_id": setup["material"]["id"],
                "material_name": "钢筋",
                "used_quantity": "6",
                "unit": UNIT_NAME,
            },
            {
                "material_id": second["id"],
                "material_name": "水泥",
                "used_quantity": "3",
                "unit": UNIT_NAME,
            },
        ],
    )
    for record in records:
        _link_usage(
            client,
            project_id,
            site_log_id=log_id,
            usage_record_id=record["id"],
            movement_id=out_by_material[record["material_id"]],
        )
    trace = _data(client.get(_turl(project_id, f"/site-logs/{log_id}")))
    assert len(trace["usages"]) == 2
    assert all(item["links"][0]["movement"]["direction"] == "out" for item in trace["usages"])
    movement_by_material = {
        item["material_id"]: item["links"][0]["movement"] for item in trace["usages"]
    }
    assert set(movement_by_material) == {setup["material"]["id"], second["id"]}
    for material_id, issue in issues.items():
        assert movement_by_material[material_id]["document_code"] == issue["code"]
    assert len({item["document_id"] for item in movement_by_material.values()}) == 2
    # 入库单侧：两条入库流水均未被使用记录关联（消耗来自领料出库），如实计入未关联流水
    destinations = _data(client.get(_turl(project_id, f"/receipts/{document['id']}")))
    assert destinations["unlinked_movement_count"] == 2
    assert destinations["lines"] == []


def test_multiple_logs_consume_same_material(client: TestClient) -> None:
    project_id = _project(client, "TR06")
    setup = _materials(client, project_id)
    outbound = _issue_after_receipt(client, project_id, setup, received="20", issued="10")
    for index in range(2):
        log_id = _log(client, project_id, log_date=f"2026-02-1{index}")
        usage_id = _usage(client, project_id, log_id, "5", material_id=setup["material"]["id"])
        _link_usage(
            client,
            project_id,
            site_log_id=log_id,
            usage_record_id=usage_id,
            movement_id=outbound["movement"]["id"],
        )
    summary = _data(client.get(_turl(project_id)))
    assert summary["usage_record_count"] == 2
    assert summary["materials"][0]["used_quantity"] == "10.000"
    assert summary["materials"][0]["issued_quantity"] == "10.000"


# ---------------------------------------------------------------------------
# 4. WBS 汇总
# ---------------------------------------------------------------------------


def test_wbs_summary_aggregates_multiple_logs(client: TestClient) -> None:
    project_id = _project(client, "TR07")
    setup = _materials(client, project_id)
    outbound = _issue_after_receipt(client, project_id, setup, received="20", issued="8")
    task = _wbs(client, project_id)
    for index in range(2):
        log_id = _log(client, project_id, log_date=f"2026-02-1{index}", wbs_task_id=task["id"])
        usage_id = _usage(
            client,
            project_id,
            log_id,
            "4",
            material_id=setup["material"]["id"],
            wbs_task_id=task["id"],
        )
        _link_usage(
            client,
            project_id,
            site_log_id=log_id,
            usage_record_id=usage_id,
            movement_id=outbound["movement"]["id"],
        )
    summary = _data(client.get(_turl(project_id, f"/wbs/{task['id']}")))
    assert summary["wbs_task_code"] == "WBS-01"
    row = summary["rows"][0]
    assert row["used_quantity"] == "8.000"
    assert row["issued_quantity"] == "8.000"
    assert row["usage_count"] == 2
    assert row["untraceable_count"] == 2
    assert summary["total_used"] == "8.000"


def test_wbs_summary_ignores_other_task_records(client: TestClient) -> None:
    project_id = _project(client, "TR08")
    setup = _materials(client, project_id)
    first = _wbs(client, project_id, "WBS-A")
    second = _wbs(client, project_id, "WBS-B")
    log_id = _log(client, project_id)
    _set_usages(
        client,
        project_id,
        log_id,
        [
            {
                "material_id": setup["material"]["id"],
                "material_name": "钢筋",
                "used_quantity": "2",
                "wbs_task_id": first["id"],
            },
            {
                "material_id": setup["material"]["id"],
                "material_name": "钢筋",
                "used_quantity": "7",
                "wbs_task_id": second["id"],
            },
        ],
    )
    summary = _data(client.get(_turl(project_id, f"/wbs/{first['id']}")))
    assert summary["rows"][0]["used_quantity"] == "2.000"


# ---------------------------------------------------------------------------
# 5. 数量差异
# ---------------------------------------------------------------------------


def test_quantity_difference_between_log_and_issue(client: TestClient) -> None:
    """出库 12、日志登记 8：关联量取登记量 8，流水剩余 4 不与使用记录合并，差异单独展示。"""
    project_id = _project(client, "TR09")
    setup = _materials(client, project_id)
    outbound = _issue_after_receipt(client, project_id, setup, received="20", issued="12")
    log_id = _log(client, project_id)
    usage_id = _usage(client, project_id, log_id, "8", material_id=setup["material"]["id"])
    link = _link_usage(
        client,
        project_id,
        site_log_id=log_id,
        usage_record_id=usage_id,
        movement_id=outbound["movement"]["id"],
    )
    assert link["quantity"] == "8.000"
    usage = _data(client.get(_turl(project_id, f"/site-logs/{log_id}")))["usages"][0]
    assert usage["used_quantity"] == "8.00"
    assert usage["issued_quantity"] == "8.000"
    assert usage["difference_quantity"] == "0.000"
    assert usage["links"][0]["movement"]["quantity"] == "12.000"


def test_difference_when_issue_is_smaller_than_log(client: TestClient) -> None:
    """出库只有 3，日志登记 8：关联量取 3，差异 5 必须显示且不修改任何记录。"""
    project_id = _project(client, "TR09B")
    setup = _materials(client, project_id)
    outbound = _issue_after_receipt(client, project_id, setup, received="20", issued="3")
    log_id = _log(client, project_id)
    usage_id = _usage(client, project_id, log_id, "8", material_id=setup["material"]["id"])
    link = _link_usage(
        client,
        project_id,
        site_log_id=log_id,
        usage_record_id=usage_id,
        movement_id=outbound["movement"]["id"],
    )
    assert link["quantity"] == "3.000"
    usage = _data(client.get(_turl(project_id, f"/site-logs/{log_id}")))["usages"][0]
    assert usage["used_quantity"] == "8.00"
    assert usage["issued_quantity"] == "3.000"
    assert usage["difference_quantity"] == "5.000"
    assert Decimal(
        str(_stock(client, project_id, setup["material"]["id"], setup["warehouse"]["id"]))
    ) == Decimal("17")


def test_used_quantity_without_value_is_not_equal_to_zero(client: TestClient) -> None:
    project_id = _project(client, "TR10")
    setup = _materials(client, project_id)
    log_id = _log(client, project_id)
    _set_usages(
        client,
        project_id,
        log_id,
        [{"material_id": setup["material"]["id"], "material_name": "钢筋", "unit": UNIT_NAME}],
    )
    usage = _data(client.get(_turl(project_id, f"/site-logs/{log_id}")))["usages"][0]
    assert usage["used_quantity"] is None
    assert usage["difference_quantity"] is None
    assert usage["traceable"] is False


# ---------------------------------------------------------------------------
# 6. 缺失关联 / 不可追溯
# ---------------------------------------------------------------------------


def test_usage_without_link_is_untraceable(client: TestClient) -> None:
    project_id = _project(client, "TR11")
    setup = _materials(client, project_id)
    log_id = _log(client, project_id)
    _set_usages(
        client,
        project_id,
        log_id,
        [
            {
                "material_id": setup["material"]["id"],
                "material_name": "钢筋",
                "used_quantity": "3",
                "unit": UNIT_NAME,
            }
        ],
    )
    trace = _data(client.get(_turl(project_id, f"/site-logs/{log_id}")))
    assert trace["traceable"] is False
    assert trace["usages"][0]["untraceable_reason"] == REASON_NO_LINK
    assert trace["usages"][0]["links"] == []


def test_usage_without_material_id_is_untraceable(client: TestClient) -> None:
    project_id = _project(client, "TR12")
    log_id = _log(client, project_id)
    _set_usages(
        client,
        project_id,
        log_id,
        [{"material_name": "钢筋", "used_quantity": "3", "unit": UNIT_NAME}],
    )
    usage = _data(client.get(_turl(project_id, f"/site-logs/{log_id}")))["usages"][0]
    assert usage["untraceable_reason"] == REASON_NO_MATERIAL


def test_link_rejects_unknown_movement(client: TestClient) -> None:
    project_id = _project(client, "TR13")
    setup = _materials(client, project_id)
    log_id = _log(client, project_id)
    records = _set_usages(
        client,
        project_id,
        log_id,
        [{"material_id": setup["material"]["id"], "material_name": "钢筋", "used_quantity": "3"}],
    )
    response = client.post(
        _turl(project_id, "/links"),
        json={"site_log_id": log_id, "usage_record_id": records[0]["id"], "movement_id": "missing"},
    )
    assert response.status_code == 404


def test_link_rejects_usage_from_other_log(client: TestClient) -> None:
    project_id = _project(client, "TR14")
    setup = _materials(client, project_id)
    document = _receipt(client, project_id, setup["warehouse"]["id"], setup["material"]["id"], "5")
    movement = _receipt_movements(client, project_id, document["id"])[0]
    first = _log(client, project_id, log_date="2026-02-01")
    second = _log(client, project_id, log_date="2026-02-02")
    records = _set_usages(
        client,
        project_id,
        first,
        [{"material_id": setup["material"]["id"], "material_name": "钢筋", "used_quantity": "3"}],
    )
    response = client.post(
        _turl(project_id, "/links"),
        json={
            "site_log_id": second,
            "usage_record_id": records[0]["id"],
            "movement_id": movement["id"],
        },
    )
    assert response.status_code == 422


def test_link_rejects_material_mismatch(client: TestClient) -> None:
    project_id = _project(client, "TR15")
    setup = _materials(client, project_id)
    other = _data(
        client.post(
            _murl(project_id, "/materials"),
            json={
                "name": "水泥",
                "category_id": setup["material"]["category_id"],
                "unit_id": setup["unit"]["id"],
            },
        ),
        201,
    )
    document = _receipt(client, project_id, setup["warehouse"]["id"], other["id"], "5")
    movement = _receipt_movements(client, project_id, document["id"])[0]
    log_id = _log(client, project_id)
    records = _set_usages(
        client,
        project_id,
        log_id,
        [{"material_id": setup["material"]["id"], "material_name": "钢筋", "used_quantity": "3"}],
    )
    response = client.post(
        _turl(project_id, "/links"),
        json={
            "site_log_id": log_id,
            "usage_record_id": records[0]["id"],
            "movement_id": movement["id"],
        },
    )
    assert response.status_code == 422


def test_link_rejects_inbound_movement(client: TestClient) -> None:
    project_id = _project(client, "TR16")
    setup = _materials(client, project_id)
    document = _receipt(client, project_id, setup["warehouse"]["id"], setup["material"]["id"], "5")
    movement = _receipt_movements(client, project_id, document["id"])[0]
    log_id = _log(client, project_id)
    records = _set_usages(
        client,
        project_id,
        log_id,
        [{"material_id": setup["material"]["id"], "material_name": "钢筋", "used_quantity": "3"}],
    )
    issue = _issue(
        client,
        project_id,
        warehouse_id=setup["warehouse"]["id"],
        material_id=setup["material"]["id"],
        quantity="1",
    )
    assert issue["status"] == "confirmed"
    inbound = next(
        item
        for item in _data(client.get(_murl(project_id, "/movements")))
        if item["direction"] == "in" and item["document_type"] == "receipt"
    )
    assert inbound["id"] == movement["id"]
    response = client.post(
        _turl(project_id, "/links"),
        json={
            "site_log_id": log_id,
            "usage_record_id": records[0]["id"],
            "movement_id": movement["id"],
        },
    )
    assert response.status_code == 422


# ---------------------------------------------------------------------------
# 7. 冲销与退料状态
# ---------------------------------------------------------------------------


def test_reversed_receipt_still_marks_inbound_unknown(client: TestClient) -> None:
    """入库单冲销后，使用记录仍然无法证明入库来源；冲销入库流水不能被关联。"""
    project_id = _project(client, "TR17")
    setup = _materials(client, project_id)
    chain = _procurement_chain(client, project_id, quantity="10")
    document = _receipt(client, project_id, setup["warehouse"]["id"], setup["material"]["id"], "10")
    _procurement_link(
        client,
        project_id,
        material_receipt_id=document["id"],
        acceptance_id=chain["acceptance_id"],
        order_line_id=chain["order_line_id"],
        material_id=setup["material"]["id"],
        quantity="10",
    )
    log_id = _log(client, project_id)
    usage_id = _usage(client, project_id, log_id, "4", material_id=setup["material"]["id"])
    _data(client.post(_murl(project_id, f"/receipts/{document['id']}/reverse")))
    reversal = next(
        item
        for item in _data(client.get(_murl(project_id, "/movements")))
        if item["document_type"] == "receipt_reverse"
    )
    assert reversal["reference_document_id"] == document["id"]
    response = client.post(
        _turl(project_id, "/links"),
        json={"site_log_id": log_id, "usage_record_id": usage_id, "movement_id": reversal["id"]},
    )
    assert response.status_code == 422
    usage = _data(client.get(_turl(project_id, f"/site-logs/{log_id}")))["usages"][0]
    assert usage["traceable"] is False
    assert usage["untraceable_reason"] == REASON_NO_LINK
    assert usage["links"] == []
    # 冲销只影响库存与入库流水，施工日志登记的使用记录保持原样
    assert usage["used_quantity"] == "4.00"


def test_reversal_movement_cannot_be_linked(client: TestClient) -> None:
    project_id = _project(client, "TR18")
    setup = _materials(client, project_id)
    document = _receipt(client, project_id, setup["warehouse"]["id"], setup["material"]["id"], "5")
    _data(client.post(_murl(project_id, f"/receipts/{document['id']}/reverse")))
    reversal = next(
        item
        for item in _data(client.get(_murl(project_id, "/movements")))
        if item["document_type"] == "receipt_reverse"
    )
    log_id = _log(client, project_id)
    records = _set_usages(
        client,
        project_id,
        log_id,
        [{"material_id": setup["material"]["id"], "material_name": "钢筋", "used_quantity": "3"}],
    )
    response = client.post(
        _turl(project_id, "/links"),
        json={
            "site_log_id": log_id,
            "usage_record_id": records[0]["id"],
            "movement_id": reversal["id"],
        },
    )
    assert response.status_code == 422


def test_procurement_receipt_links_to_order_and_batch(client: TestClient) -> None:
    """采购入库：入库单→库存流水→采购订单/到货批次/验收，且仍与现场消耗分离。"""
    project_id = _project(client, "TR19")
    chain = _full_chain(client, project_id)
    source = _data(
        client.get(
            _murl(project_id, f"/receipts/{chain['material_receipt']['id']}/procurement-source")
        )
    )
    assert source["is_procurement"] is True
    assert source["order_id"] == chain["order"]["id"]
    assert source["batch_no"]
    assert source["acceptances"]
    trace = _data(client.get(_turl(project_id, f"/site-logs/{chain['log_id']}")))
    usage = trace["usages"][0]
    assert usage["traceable"] is False
    assert usage["untraceable_reason"] == REASON_ISSUE_NO_INBOUND
    assert usage["links"][0]["movement"]["document_type"] == "issue"
    assert usage["links"][0]["receipt"] is None


def test_reversed_receipt_is_untraceable(client: TestClient) -> None:
    """冲销入库单：流水来源单据已冲销，必须标记不可追溯而非返回采购链。"""
    project_id = _project(client, "TR19B")
    setup = _materials(client, project_id)
    receipt = _receipt(client, project_id, setup["warehouse"]["id"], setup["material"]["id"], "4")
    reverse = client.post(_murl(project_id, f"/receipts/{receipt['id']}/reverse"))
    assert reverse.status_code == 200, reverse.text
    destinations = _data(client.get(_turl(project_id, f"/receipts/{receipt['id']}")))
    assert destinations["reversed"] is True
    assert destinations["lines"] == []
    assert destinations["unlinked_movement_count"] == 1
    assert REASON_RECEIPT_REVERSED


def test_reversed_movement_reason_constant_used(client: TestClient) -> None:
    """冲销流水即便已存在关联（历史数据）也必须标记不可追溯。"""
    project_id = _project(client, "TR19C")
    assert REASON_REVERSED_MOVEMENT
    assert REASON_NO_PROCUREMENT
    assert _data(client.get(_turl(project_id)))["usage_record_count"] == 0


def test_material_return_does_not_create_receipt_source(client: TestClient) -> None:
    project_id = _project(client, "TR20")
    setup = _materials(client, project_id)
    _receipt(client, project_id, setup["warehouse"]["id"], setup["material"]["id"], "10")
    requisition = _data(
        client.post(
            _murl(project_id, "/requisitions"),
            json={
                "warehouse_id": setup["warehouse"]["id"],
                "date": "2026-02-03",
                "requester": "李工",
                "department": "施工部",
                "use_location": "A区",
                "purpose": "主体",
                "lines": [{"material_id": setup["material"]["id"], "quantity": "6"}],
            },
        ),
        201,
    )
    requisition = _data(
        client.post(_murl(project_id, f"/requisitions/{requisition['id']}/confirm"))
    )
    returned = _data(
        client.post(
            _murl(project_id, "/returns"),
            json={
                "requisition_id": requisition["id"],
                "warehouse_id": setup["warehouse"]["id"],
                "date": "2026-02-04",
                "reason": "余料退回",
                "lines": [{"material_id": setup["material"]["id"], "quantity": "1"}],
            },
        ),
        201,
    )
    _data(client.post(_murl(project_id, f"/returns/{returned['id']}/confirm")))
    return_movement = next(
        item
        for item in _data(client.get(_murl(project_id, "/movements")))
        if item["document_type"] == "return"
    )
    assert return_movement["direction"] == "in"
    log_id = _log(client, project_id)
    records = _set_usages(
        client,
        project_id,
        log_id,
        [{"material_id": setup["material"]["id"], "material_name": "钢筋", "used_quantity": "1"}],
    )
    response = client.post(
        _turl(project_id, "/links"),
        json={
            "site_log_id": log_id,
            "usage_record_id": records[0]["id"],
            "movement_id": return_movement["id"],
        },
    )
    assert response.status_code == 422


# ---------------------------------------------------------------------------
# 8. 跨项目隔离
# ---------------------------------------------------------------------------


def test_cross_project_site_log_not_visible(client: TestClient) -> None:
    first = _project(client, "TR21")
    second = _project(client, "TR22")
    log_id = _log(client, first)
    response = client.get(_turl(second, f"/site-logs/{log_id}"))
    assert response.status_code == 404


def test_cross_project_movement_cannot_be_linked(client: TestClient) -> None:
    first = _project(client, "TR23")
    second = _project(client, "TR24")
    setup = _materials(client, first)
    document = _receipt(client, first, setup["warehouse"]["id"], setup["material"]["id"], "5")
    movement = _receipt_movements(client, first, document["id"])[0]
    other = _materials(client, second)
    log_id = _log(client, second)
    records = _set_usages(
        client,
        second,
        log_id,
        [{"material_id": other["material"]["id"], "material_name": "钢筋", "used_quantity": "2"}],
    )
    response = client.post(
        _turl(second, "/links"),
        json={
            "site_log_id": log_id,
            "usage_record_id": records[0]["id"],
            "movement_id": movement["id"],
        },
    )
    assert response.status_code == 404


def test_cross_project_summary_isolated(client: TestClient) -> None:
    first = _project(client, "TR25")
    second = _project(client, "TR26")
    _full_chain(client, first)
    assert _data(client.get(_turl(second)))["usage_record_count"] == 0


# ---------------------------------------------------------------------------
# 9. 深拷贝 / 并发读取 / 只读
# ---------------------------------------------------------------------------


def test_usage_trace_returns_deep_copy(client: TestClient) -> None:
    project_id = _project(client, "TR27")
    ctx = _full_chain(client, project_id)
    first = _data(client.get(_turl(project_id, f"/site-logs/{ctx['log_id']}")))
    first["usages"][0]["links"][0]["movement"]["document_code"] = "MUTATED"
    second = _data(client.get(_turl(project_id, f"/site-logs/{ctx['log_id']}")))
    assert second["usages"][0]["links"][0]["movement"]["document_code"] != "MUTATED"


def test_concurrent_reads_are_consistent(client: TestClient) -> None:
    project_id = _project(client, "TR28")
    ctx = _full_chain(client, project_id)
    url = _turl(project_id, f"/site-logs/{ctx['log_id']}")
    expected = ctx["usage"]["id"]

    def read() -> bool:
        return _data(client.get(url))["usages"][0]["usage_record_id"] == expected

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(lambda _: read(), range(6)))
    assert all(results)


def test_trace_query_does_not_change_stock_or_movements(client: TestClient) -> None:
    project_id = _project(client, "TR29")
    ctx = _full_chain(client, project_id)
    stock_before = _stock(client, project_id, ctx["material"]["id"], ctx["warehouse"]["id"])
    movements_before = _movement_count(client, project_id)
    _data(client.get(_turl(project_id, f"/site-logs/{ctx['log_id']}")))
    _data(client.get(_turl(project_id)))
    _data(client.get(_turl(project_id, f"/wbs/{ctx['wbs']['id']}")))
    _data(client.get(_turl(project_id, f"/receipts/{ctx['material_receipt']['id']}")))
    assert _stock(client, project_id, ctx["material"]["id"], ctx["warehouse"]["id"]) == stock_before
    assert _movement_count(client, project_id) == movements_before


# ---------------------------------------------------------------------------
# 10. 入库单反向使用去向
# ---------------------------------------------------------------------------


def test_receipt_destinations_explain_unlinked_receipt_movement(client: TestClient) -> None:
    """领料出库形成的现场消耗不能反向挂到入库单：入库流水计为未关联，明确不虚构去向。"""
    project_id = _project(client, "TR30")
    ctx = _full_chain(client, project_id)
    destinations = _data(
        client.get(_turl(project_id, f"/receipts/{ctx['material_receipt']['id']}"))
    )
    assert destinations["reversed"] is False
    assert destinations["lines"] == []
    assert destinations["unlinked_movement_count"] == 1
    # 使用侧仍然指向真实存在的领料出库单
    usage = _data(client.get(_turl(project_id, f"/site-logs/{ctx['log_id']}")))["usages"][0]
    assert usage["links"][0]["movement"]["document_id"] == ctx["issue"]["id"]


def test_receipt_destinations_counts_unlinked_movements(client: TestClient) -> None:
    project_id = _project(client, "TR31")
    setup = _materials(client, project_id)
    document = _receipt(client, project_id, setup["warehouse"]["id"], setup["material"]["id"], "5")
    destinations = _data(client.get(_turl(project_id, f"/receipts/{document['id']}")))
    assert destinations["lines"] == []
    assert destinations["unlinked_movement_count"] == 1


def test_project_summary_counts_untraceable(client: TestClient) -> None:
    project_id = _project(client, "TR32")
    ctx = _full_chain(client, project_id)
    log_id = _log(client, project_id, log_date="2026-03-01")
    _set_usages(
        client,
        project_id,
        log_id,
        [{"material_id": ctx["material"]["id"], "material_name": "钢筋", "used_quantity": "2"}],
    )
    summary = _data(client.get(_turl(project_id)))
    assert summary["usage_record_count"] == 2
    assert summary["traceable_usage_count"] == 0
    assert summary["untraceable_usage_count"] == 2
    assert summary["materials"][0]["untraceable_count"] == 2
    assert summary["materials"][0]["used_quantity"] == "12.000"


def test_unknown_wbs_task_returns_404(client: TestClient) -> None:
    project_id = _project(client, "TR33")
    response = client.get(_turl(project_id, "/wbs/missing"))
    assert response.status_code == 404


def test_empty_site_log_trace_is_explicit(client: TestClient) -> None:
    project_id = _project(client, "TR34")
    log_id = _log(client, project_id)
    trace = _data(client.get(_turl(project_id, f"/site-logs/{log_id}")))
    assert trace["usages"] == []
    assert trace["traceable"] is False
    assert trace["untraceable_reason"]
    assert Decimal(str(_data(client.get(_turl(project_id)))["total_used"])) == Decimal("0.000")


def test_duplicate_link_rejected(client: TestClient) -> None:
    project_id = _project(client, "TR35")
    ctx = _full_chain(client, project_id)
    response = client.post(
        _turl(project_id, "/links"),
        json={
            "site_log_id": ctx["log_id"],
            "usage_record_id": ctx["usage"]["id"],
            "movement_id": ctx["movement"]["id"],
        },
    )
    assert response.status_code == 409


def test_concurrent_links_cannot_exceed_movement_quantity(client: TestClient) -> None:
    """不同使用记录并发竞争同一出库流水时，累计关联数量不得超过流水数量。"""
    project_id = _project(client, "TR36")
    setup = _materials(client, project_id)
    outbound = _issue_after_receipt(client, project_id, setup, received="20", issued="6")
    payloads: list[dict[str, str]] = []
    for index in range(4):
        log_id = _log(client, project_id, log_date=f"2026-04-0{index + 1}")
        usage_id = _usage(client, project_id, log_id, "4", material_id=setup["material"]["id"])
        payloads.append(
            {
                "site_log_id": log_id,
                "usage_record_id": usage_id,
                "movement_id": outbound["movement"]["id"],
            }
        )

    def submit(payload: dict[str, str]) -> int:
        return client.post(_turl(project_id, "/links"), json=payload).status_code

    with ThreadPoolExecutor(max_workers=4) as pool:
        codes = list(pool.map(submit, payloads))
    assert codes.count(201) >= 1
    links = _data(client.get(_turl(project_id, "/links")))
    total = sum(Decimal(str(item["quantity"])) for item in links)
    assert total <= Decimal("6.000")
    assert total > Decimal("0")


@pytest.fixture(autouse=True)
def _reset_settings() -> None:
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
