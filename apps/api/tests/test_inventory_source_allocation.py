"""P1-INTEGRATION-017 专项测试：库存出库与材料入库来源分配及采购来源闭环。

全部测试走真实业务规则与真实 InMemory 仓储：先用材料/采购/施工日志接口生成真实
业务记录，再用显式 ID 登记「出库流水 → 入库流水」来源分配，最后验证查询结果。
来源关系只依据显式 ID 与分配记录建立，不存在按名称/规格/供应商/数量/时间推断的路径。
"""

from __future__ import annotations

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app
from app.modules.inventory_source_allocation import (
    REASON_INBOUND_EXCEEDED,
    REASON_INBOUND_REVERSED,
    REASON_INBOUND_TYPE,
    REASON_MATERIAL_MISMATCH,
    REASON_OUTBOUND_EXCEEDED,
)
from app.modules.site_material_trace import (
    REASON_ALLOCATION_INACTIVE as REASON_TRACE_ALLOCATION_INACTIVE,
)
from app.modules.site_material_trace import (
    REASON_ISSUE_NO_INBOUND,
    REASON_ISSUE_PARTIAL_INVALID,
    REASON_RECEIPT_REVERSED,
)

BASE = "/api/v1/projects"
LOG_BASE = "/api/v1/site-logs"
UNIT_NAME = "吨"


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


def _aurl(project_id: str, suffix: str = "") -> str:
    return f"{BASE}/{project_id}/inventory-allocations{suffix}"


def _data(response: Any, status_code: int = 200) -> Any:
    assert response.status_code == status_code, response.text
    return response.json()["data"]


# ---------------------------------------------------------------------------
# 夹具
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
    return {"material": material, "warehouse": warehouse, "unit": unit, "category": category}


def _second_material(client: TestClient, project_id: str, setup: dict[str, Any]) -> dict[str, Any]:
    return _data(
        client.post(
            _murl(project_id, "/materials"),
            json={
                "name": "水泥",
                "category_id": setup["category"]["id"],
                "unit_id": setup["unit"]["id"],
            },
        ),
        201,
    )


def _receipt(
    client: TestClient,
    project_id: str,
    warehouse_id: str,
    material_id: str,
    quantity: str,
    *,
    confirm: bool = True,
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
    if confirm:
        document = _data(client.post(_murl(project_id, f"/receipts/{document['id']}/confirm")))
    return document


def _receipt_movement(client: TestClient, project_id: str, receipt_id: str) -> dict[str, Any]:
    return _data(
        client.get(
            _murl(project_id, "/movements"),
            params={"document_type": "receipt", "document_id": receipt_id},
        )
    )[0]


def _issue(
    client: TestClient,
    project_id: str,
    *,
    warehouse_id: str,
    material_id: str,
    quantity: str,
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


def _allocate(
    client: TestClient,
    project_id: str,
    *,
    outbound_movement_id: str,
    inbound_movement_id: str,
    quantity: str,
    note: str = "",
) -> dict[str, Any]:
    return _data(
        client.post(
            _aurl(project_id, "/allocations"),
            json={
                "outbound_movement_id": outbound_movement_id,
                "inbound_movement_id": inbound_movement_id,
                "allocated_quantity": quantity,
                "note": note,
            },
        ),
        201,
    )


def _procurement_chain(
    client: TestClient, project_id: str, *, quantity: str = "10"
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


def _wbs(client: TestClient, project_id: str, code: str = "WBS-01") -> dict[str, Any]:
    return _data(
        client.post(f"{BASE}/{project_id}/wbs", json={"code": code, "name": "主体结构施工"}), 201
    )


def _log(client: TestClient, project_id: str, *, wbs_task_id: str | None = None) -> str:
    created = _data(
        client.post(
            f"{LOG_BASE}/{project_id}/logs",
            json={
                "log_date": "2026-02-10",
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
                f"{LOG_BASE}/{project_id}/logs/{created['id']}/wbs-tasks",
                json={"task_ids": [wbs_task_id]},
            )
        )
    return str(created["id"])


def _usage(
    client: TestClient,
    project_id: str,
    log_id: str,
    *,
    material_id: str,
    quantity: str,
    wbs_task_id: str | None = None,
) -> str:
    records = _data(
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
    )["material_records"]
    return str(records[0]["id"])


def _link_usage(
    client: TestClient, project_id: str, *, site_log_id: str, usage_record_id: str, movement_id: str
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


def _scenario(
    client: TestClient, project_id: str, *, received: str = "10", issued: str = "6"
) -> dict[str, Any]:
    """入库 → 领料出库，返回出入库流水与单号。"""
    setup = _materials(client, project_id)
    receipt = _receipt(
        client, project_id, setup["warehouse"]["id"], setup["material"]["id"], received
    )
    inbound = _receipt_movement(client, project_id, receipt["id"])
    outbound = _issue(
        client,
        project_id,
        warehouse_id=setup["warehouse"]["id"],
        material_id=setup["material"]["id"],
        quantity=issued,
    )
    return {**setup, "receipt": receipt, "inbound": inbound, **outbound}


def _movement_count(client: TestClient, project_id: str) -> int:
    return len(_data(client.get(_murl(project_id, "/movements"))))


# ---------------------------------------------------------------------------
# 1. 正常分配与查询
# ---------------------------------------------------------------------------


def test_single_allocation_success(client: TestClient) -> None:
    project_id = _project(client, "AL01")
    ctx = _scenario(client, project_id)
    record = _allocate(
        client,
        project_id,
        outbound_movement_id=ctx["movement"]["id"],
        inbound_movement_id=ctx["inbound"]["id"],
        quantity="6",
    )
    assert record["receipt_id"] == ctx["receipt"]["id"]
    assert record["material_id"] == ctx["material"]["id"]
    assert record["allocated_quantity"] == "6.000"
    assert record["status"] == "active"
    sources = _data(client.get(_aurl(project_id, f"/outbounds/{ctx['movement']['id']}")))
    assert sources["totals"]["allocated_quantity"] == "6.000"
    assert sources["totals"]["remaining_quantity"] == "0.000"
    assert sources["totals"]["status"] == "full"
    assert len(sources["allocations"]) == 1
    assert sources["allocations"][0]["traceable"] is True


def test_one_outbound_multiple_inbounds(client: TestClient) -> None:
    project_id = _project(client, "AL02")
    setup = _materials(client, project_id)
    first = _receipt(client, project_id, setup["warehouse"]["id"], setup["material"]["id"], "4")
    second = _receipt(client, project_id, setup["warehouse"]["id"], setup["material"]["id"], "6")
    outbound = _issue(
        client,
        project_id,
        warehouse_id=setup["warehouse"]["id"],
        material_id=setup["material"]["id"],
        quantity="10",
    )
    _allocate(
        client,
        project_id,
        outbound_movement_id=outbound["movement"]["id"],
        inbound_movement_id=_receipt_movement(client, project_id, first["id"])["id"],
        quantity="4",
    )
    _allocate(
        client,
        project_id,
        outbound_movement_id=outbound["movement"]["id"],
        inbound_movement_id=_receipt_movement(client, project_id, second["id"])["id"],
        quantity="6",
    )
    sources = _data(client.get(_aurl(project_id, f"/outbounds/{outbound['movement']['id']}")))
    assert len(sources["allocations"]) == 2
    assert sources["totals"]["status"] == "full"


def test_one_inbound_multiple_outbounds(client: TestClient) -> None:
    project_id = _project(client, "AL03")
    setup = _materials(client, project_id)
    receipt = _receipt(client, project_id, setup["warehouse"]["id"], setup["material"]["id"], "10")
    inbound = _receipt_movement(client, project_id, receipt["id"])
    first = _issue(
        client,
        project_id,
        warehouse_id=setup["warehouse"]["id"],
        material_id=setup["material"]["id"],
        quantity="5",
    )
    second = _issue(
        client,
        project_id,
        warehouse_id=setup["warehouse"]["id"],
        material_id=setup["material"]["id"],
        quantity="5",
    )
    for outbound in (first, second):
        _allocate(
            client,
            project_id,
            outbound_movement_id=outbound["movement"]["id"],
            inbound_movement_id=inbound["id"],
            quantity="5",
        )
    destinations = _data(client.get(_aurl(project_id, f"/inbounds/{inbound['id']}")))
    assert len(destinations["destinations"]) == 2
    assert destinations["totals"]["status"] == "full"


def test_inbound_reverse_destinations_query(client: TestClient) -> None:
    project_id = _project(client, "AL04")
    ctx = _scenario(client, project_id)
    _allocate(
        client,
        project_id,
        outbound_movement_id=ctx["movement"]["id"],
        inbound_movement_id=ctx["inbound"]["id"],
        quantity="6",
    )
    destinations = _data(client.get(_aurl(project_id, f"/inbounds/{ctx['inbound']['id']}")))
    assert destinations["receipt"]["receipt_id"] == ctx["receipt"]["id"]
    assert destinations["destinations"][0]["outbound_movement_id"] == ctx["movement"]["id"]
    assert destinations["destinations"][0]["traceable"] is True


# ---------------------------------------------------------------------------
# 2. 拒绝路径
# ---------------------------------------------------------------------------


def test_different_material_rejected(client: TestClient) -> None:
    project_id = _project(client, "AL05")
    ctx = _scenario(client, project_id)
    other = _second_material(client, project_id, ctx)
    other_receipt = _receipt(client, project_id, ctx["warehouse"]["id"], other["id"], "5")
    response = client.post(
        _aurl(project_id, "/allocations"),
        json={
            "outbound_movement_id": ctx["movement"]["id"],
            "inbound_movement_id": _receipt_movement(client, project_id, other_receipt["id"])["id"],
            "allocated_quantity": "1",
        },
    )
    assert response.status_code == 422
    assert REASON_MATERIAL_MISMATCH in response.text


def test_different_project_rejected(client: TestClient) -> None:
    project_a = _project(client, "AL06A")
    project_b = _project(client, "AL06B")
    ctx = _scenario(client, project_a)
    other_setup = _materials(client, project_b)
    other_receipt = _receipt(
        client, project_b, other_setup["warehouse"]["id"], other_setup["material"]["id"], "5"
    )
    response = client.post(
        _aurl(project_a, "/allocations"),
        json={
            "outbound_movement_id": ctx["movement"]["id"],
            "inbound_movement_id": _receipt_movement(client, project_b, other_receipt["id"])["id"],
            "allocated_quantity": "1",
        },
    )
    assert response.status_code == 404


def test_missing_outbound_rejected(client: TestClient) -> None:
    project_id = _project(client, "AL07")
    ctx = _scenario(client, project_id)
    response = client.post(
        _aurl(project_id, "/allocations"),
        json={
            "outbound_movement_id": "not-exist",
            "inbound_movement_id": ctx["inbound"]["id"],
            "allocated_quantity": "1",
        },
    )
    assert response.status_code == 404


def test_missing_inbound_rejected(client: TestClient) -> None:
    project_id = _project(client, "AL08")
    ctx = _scenario(client, project_id)
    response = client.post(
        _aurl(project_id, "/allocations"),
        json={
            "outbound_movement_id": ctx["movement"]["id"],
            "inbound_movement_id": "not-exist",
            "allocated_quantity": "1",
        },
    )
    assert response.status_code == 404


def test_wrong_direction_rejected(client: TestClient) -> None:
    project_id = _project(client, "AL09")
    ctx = _scenario(client, project_id)
    # 把入库流水当作 outbound 使用 → 方向错误
    response = client.post(
        _aurl(project_id, "/allocations"),
        json={
            "outbound_movement_id": ctx["inbound"]["id"],
            "inbound_movement_id": ctx["movement"]["id"],
            "allocated_quantity": "1",
        },
    )
    assert response.status_code == 422


def test_reversed_movement_rejected(client: TestClient) -> None:
    project_id = _project(client, "AL10")
    setup = _materials(client, project_id)
    receipt = _receipt(client, project_id, setup["warehouse"]["id"], setup["material"]["id"], "10")
    # 第二张入库单提供库存，用于领料出库
    _receipt(client, project_id, setup["warehouse"]["id"], setup["material"]["id"], "10")
    _data(client.post(_murl(project_id, f"/receipts/{receipt['id']}/reverse")))
    reverse_movement = _data(
        client.get(
            _murl(project_id, "/movements"),
            params={"document_type": "receipt_reverse"},
        )
    )[0]
    outbound = _issue(
        client,
        project_id,
        warehouse_id=setup["warehouse"]["id"],
        material_id=setup["material"]["id"],
        quantity="1",
    )
    response = client.post(
        _aurl(project_id, "/allocations"),
        json={
            "outbound_movement_id": outbound["movement"]["id"],
            "inbound_movement_id": reverse_movement["id"],
            "allocated_quantity": "1",
        },
    )
    assert response.status_code == 422
    assert "方向必须为入库" in response.text


def test_transfer_movement_rejected(client: TestClient) -> None:
    project_id = _project(client, "AL11")
    ctx = _scenario(client, project_id, received="10", issued="2")
    second_warehouse = _data(
        client.post(
            _murl(project_id, "/warehouses"),
            json={"code": f"WH2-{uuid4().hex[:6]}", "name": "二号库"},
        ),
        201,
    )
    transfer = _data(
        client.post(
            _murl(project_id, "/transfers"),
            json={
                "from_warehouse_id": ctx["warehouse"]["id"],
                "to_warehouse_id": second_warehouse["id"],
                "date": "2026-02-06",
                "lines": [{"material_id": ctx["material"]["id"], "quantity": "2"}],
            },
        ),
        201,
    )
    _data(client.post(_murl(project_id, f"/transfers/{transfer['id']}/confirm")))
    _data(client.post(_murl(project_id, f"/transfers/{transfer['id']}/complete")))
    transfer_movements = _data(
        client.get(_murl(project_id, "/movements"), params={"document_type": "transfer"})
    )
    transfer_in = next(item for item in transfer_movements if item["direction"] == "in")
    response = client.post(
        _aurl(project_id, "/allocations"),
        json={
            "outbound_movement_id": ctx["movement"]["id"],
            "inbound_movement_id": transfer_in["id"],
            "allocated_quantity": "1",
        },
    )
    assert response.status_code == 422
    assert REASON_INBOUND_TYPE in response.text


def test_zero_quantity_rejected(client: TestClient) -> None:
    project_id = _project(client, "AL12")
    ctx = _scenario(client, project_id)
    response = client.post(
        _aurl(project_id, "/allocations"),
        json={
            "outbound_movement_id": ctx["movement"]["id"],
            "inbound_movement_id": ctx["inbound"]["id"],
            "allocated_quantity": "0",
        },
    )
    assert response.status_code == 422


def test_negative_quantity_rejected(client: TestClient) -> None:
    project_id = _project(client, "AL13")
    ctx = _scenario(client, project_id)
    response = client.post(
        _aurl(project_id, "/allocations"),
        json={
            "outbound_movement_id": ctx["movement"]["id"],
            "inbound_movement_id": ctx["inbound"]["id"],
            "allocated_quantity": "-1",
        },
    )
    assert response.status_code == 422


def test_outbound_cumulative_exceeded_rejected(client: TestClient) -> None:
    project_id = _project(client, "AL14")
    ctx = _scenario(client, project_id, received="20", issued="6")
    _allocate(
        client,
        project_id,
        outbound_movement_id=ctx["movement"]["id"],
        inbound_movement_id=ctx["inbound"]["id"],
        quantity="4",
    )
    second_receipt = _receipt(
        client, project_id, ctx["warehouse"]["id"], ctx["material"]["id"], "10"
    )
    response = client.post(
        _aurl(project_id, "/allocations"),
        json={
            "outbound_movement_id": ctx["movement"]["id"],
            "inbound_movement_id": _receipt_movement(client, project_id, second_receipt["id"])[
                "id"
            ],
            "allocated_quantity": "3",
        },
    )
    assert response.status_code == 422
    assert REASON_OUTBOUND_EXCEEDED in response.text


def test_inbound_cumulative_exceeded_rejected(client: TestClient) -> None:
    project_id = _project(client, "AL15")
    setup = _materials(client, project_id)
    receipt = _receipt(client, project_id, setup["warehouse"]["id"], setup["material"]["id"], "3")
    _receipt(client, project_id, setup["warehouse"]["id"], setup["material"]["id"], "5")
    inbound = _receipt_movement(client, project_id, receipt["id"])
    first = _issue(
        client,
        project_id,
        warehouse_id=setup["warehouse"]["id"],
        material_id=setup["material"]["id"],
        quantity="2",
    )
    second = _issue(
        client,
        project_id,
        warehouse_id=setup["warehouse"]["id"],
        material_id=setup["material"]["id"],
        quantity="2",
    )
    _allocate(
        client,
        project_id,
        outbound_movement_id=first["movement"]["id"],
        inbound_movement_id=inbound["id"],
        quantity="2",
    )
    response = client.post(
        _aurl(project_id, "/allocations"),
        json={
            "outbound_movement_id": second["movement"]["id"],
            "inbound_movement_id": inbound["id"],
            "allocated_quantity": "2",
        },
    )
    assert response.status_code == 422
    assert REASON_INBOUND_EXCEEDED in response.text


def test_duplicate_allocation_conflict(client: TestClient) -> None:
    project_id = _project(client, "AL16")
    ctx = _scenario(client, project_id)
    payload = {
        "outbound_movement_id": ctx["movement"]["id"],
        "inbound_movement_id": ctx["inbound"]["id"],
        "allocated_quantity": "1",
    }
    _data(client.post(_aurl(project_id, "/allocations"), json=payload), 201)
    response = client.post(_aurl(project_id, "/allocations"), json=payload)
    assert response.status_code == 409


def test_outbound_type_rejected(client: TestClient) -> None:
    """receipt 入库流水不能作为出库来源：出库方向校验先拒绝。"""
    project_id = _project(client, "AL17")
    ctx = _scenario(client, project_id)
    second_receipt = _receipt(
        client, project_id, ctx["warehouse"]["id"], ctx["material"]["id"], "5"
    )
    response = client.post(
        _aurl(project_id, "/allocations"),
        json={
            "outbound_movement_id": ctx["inbound"]["id"],
            "inbound_movement_id": _receipt_movement(client, project_id, second_receipt["id"])[
                "id"
            ],
            "allocated_quantity": "1",
        },
    )
    assert response.status_code == 422
    assert "方向必须为出库" in response.text


def test_allocate_to_reversed_receipt_rejected(client: TestClient) -> None:
    project_id = _project(client, "AL18")
    setup = _materials(client, project_id)
    receipt = _receipt(client, project_id, setup["warehouse"]["id"], setup["material"]["id"], "5")
    # 另一张入库单提供库存用于领料出库；待分配来源入库单随后冲销
    _receipt(client, project_id, setup["warehouse"]["id"], setup["material"]["id"], "5")
    outbound = _issue(
        client,
        project_id,
        warehouse_id=setup["warehouse"]["id"],
        material_id=setup["material"]["id"],
        quantity="2",
    )
    _data(client.post(_murl(project_id, f"/receipts/{receipt['id']}/reverse")))
    inbound = _receipt_movement(client, project_id, receipt["id"])
    response = client.post(
        _aurl(project_id, "/allocations"),
        json={
            "outbound_movement_id": outbound["movement"]["id"],
            "inbound_movement_id": inbound["id"],
            "allocated_quantity": "1",
        },
    )
    assert response.status_code == 422
    assert REASON_INBOUND_REVERSED in response.text


# ---------------------------------------------------------------------------
# 3. 并发
# ---------------------------------------------------------------------------


def test_concurrent_allocation_does_not_overallocate(client: TestClient) -> None:
    project_id = _project(client, "AL19")
    setup = _materials(client, project_id)
    receipt = _receipt(client, project_id, setup["warehouse"]["id"], setup["material"]["id"], "5")
    inbound = _receipt_movement(client, project_id, receipt["id"])
    outbound = _issue(
        client,
        project_id,
        warehouse_id=setup["warehouse"]["id"],
        material_id=setup["material"]["id"],
        quantity="5",
    )

    def attempt() -> int:
        response = client.post(
            _aurl(project_id, "/allocations"),
            json={
                "outbound_movement_id": outbound["movement"]["id"],
                "inbound_movement_id": inbound["id"],
                "allocated_quantity": "3",
            },
        )
        return response.status_code

    with ThreadPoolExecutor(max_workers=6) as pool:
        codes = list(pool.map(lambda _: attempt(), range(6)))
    assert codes.count(201) == 1
    assert all(code in (409, 422) for code in codes if code != 201)
    sources = _data(client.get(_aurl(project_id, f"/outbounds/{outbound['movement']['id']}")))
    assert sources["totals"]["allocated_quantity"] == "3.000"
    assert float(sources["totals"]["allocated_quantity"]) <= float(outbound["movement"]["quantity"])


def test_query_is_deep_copy_and_concurrent_read(client: TestClient) -> None:
    project_id = _project(client, "AL20")
    ctx = _scenario(client, project_id)
    _allocate(
        client,
        project_id,
        outbound_movement_id=ctx["movement"]["id"],
        inbound_movement_id=ctx["inbound"]["id"],
        quantity="2",
    )

    def read() -> str:
        return _data(client.get(_aurl(project_id, f"/outbounds/{ctx['movement']['id']}")))[
            "totals"
        ]["allocated_quantity"]

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: read(), range(8)))
    assert all(value == "2.000" for value in results)


# ---------------------------------------------------------------------------
# 4. 追溯链与采购来源
# ---------------------------------------------------------------------------


def test_allocation_completes_procurement_chain(client: TestClient) -> None:
    """显式分配后，施工日志 → 出库 → 分配 → 入库单 → 采购订单完整可追溯。"""
    project_id = _project(client, "AL21")
    setup = _materials(client, project_id)
    chain = _procurement_chain(client, project_id, quantity="10")
    receipt = _receipt(client, project_id, setup["warehouse"]["id"], setup["material"]["id"], "10")
    _procurement_link(
        client,
        project_id,
        material_receipt_id=receipt["id"],
        acceptance_id=chain["acceptance_id"],
        order_line_id=chain["order_line_id"],
        material_id=setup["material"]["id"],
        quantity="10",
    )
    inbound = _receipt_movement(client, project_id, receipt["id"])
    outbound = _issue(
        client,
        project_id,
        warehouse_id=setup["warehouse"]["id"],
        material_id=setup["material"]["id"],
        quantity="10",
    )
    task = _wbs(client, project_id)
    log_id = _log(client, project_id, wbs_task_id=task["id"])
    usage_id = _usage(
        client,
        project_id,
        log_id,
        material_id=setup["material"]["id"],
        quantity="10",
        wbs_task_id=task["id"],
    )
    _link_usage(
        client,
        project_id,
        site_log_id=log_id,
        usage_record_id=usage_id,
        movement_id=outbound["movement"]["id"],
    )
    _allocate(
        client,
        project_id,
        outbound_movement_id=outbound["movement"]["id"],
        inbound_movement_id=inbound["id"],
        quantity="10",
    )
    trace = _data(client.get(_turl(project_id, f"/site-logs/{log_id}")))
    usage = trace["usages"][0]
    assert usage["traceable"] is True
    link = usage["links"][0]
    assert link["allocation_status"] == "full"
    assert link["receipt"]["receipt_id"] == receipt["id"]
    assert link["procurement"]["available"] is True
    assert link["procurement"]["order_id"] == chain["order"]["id"]
    assert link["sources"][0]["traceable"] is True


def test_unallocated_issue_stays_untraceable(client: TestClient) -> None:
    project_id = _project(client, "AL22")
    ctx = _scenario(client, project_id)
    task = _wbs(client, project_id)
    log_id = _log(client, project_id, wbs_task_id=task["id"])
    usage_id = _usage(client, project_id, log_id, material_id=ctx["material"]["id"], quantity="6")
    _link_usage(
        client,
        project_id,
        site_log_id=log_id,
        usage_record_id=usage_id,
        movement_id=ctx["movement"]["id"],
    )
    trace = _data(client.get(_turl(project_id, f"/site-logs/{log_id}")))
    assert trace["usages"][0]["traceable"] is False
    assert trace["usages"][0]["untraceable_reason"] == REASON_ISSUE_NO_INBOUND


def test_partial_allocation_not_traceable(client: TestClient) -> None:
    project_id = _project(client, "AL23")
    ctx = _scenario(client, project_id, received="10", issued="6")
    task = _wbs(client, project_id)
    log_id = _log(client, project_id, wbs_task_id=task["id"])
    usage_id = _usage(client, project_id, log_id, material_id=ctx["material"]["id"], quantity="6")
    _link_usage(
        client,
        project_id,
        site_log_id=log_id,
        usage_record_id=usage_id,
        movement_id=ctx["movement"]["id"],
    )
    _allocate(
        client,
        project_id,
        outbound_movement_id=ctx["movement"]["id"],
        inbound_movement_id=ctx["inbound"]["id"],
        quantity="3",
    )
    trace = _data(client.get(_turl(project_id, f"/site-logs/{log_id}")))
    usage = trace["usages"][0]
    assert usage["traceable"] is False
    assert usage["links"][0]["allocation_status"] == "partial"


def test_reversed_receipt_invalidates_source(client: TestClient) -> None:
    project_id = _project(client, "AL24")
    setup = _materials(client, project_id)
    # 来源入库单（将被冲销）与提供库存的出库单分开
    source_receipt = _receipt(
        client, project_id, setup["warehouse"]["id"], setup["material"]["id"], "6"
    )
    _receipt(client, project_id, setup["warehouse"]["id"], setup["material"]["id"], "6")
    source_inbound = _receipt_movement(client, project_id, source_receipt["id"])
    outbound = _issue(
        client,
        project_id,
        warehouse_id=setup["warehouse"]["id"],
        material_id=setup["material"]["id"],
        quantity="6",
    )
    task = _wbs(client, project_id)
    log_id = _log(client, project_id, wbs_task_id=task["id"])
    usage_id = _usage(client, project_id, log_id, material_id=setup["material"]["id"], quantity="6")
    _link_usage(
        client,
        project_id,
        site_log_id=log_id,
        usage_record_id=usage_id,
        movement_id=outbound["movement"]["id"],
    )
    _allocate(
        client,
        project_id,
        outbound_movement_id=outbound["movement"]["id"],
        inbound_movement_id=source_inbound["id"],
        quantity="6",
    )
    assert (
        _data(client.get(_turl(project_id, f"/site-logs/{log_id}")))["usages"][0]["traceable"]
        is True
    )
    _data(client.post(_murl(project_id, f"/receipts/{source_receipt['id']}/reverse")))
    trace = _data(client.get(_turl(project_id, f"/site-logs/{log_id}")))
    link = trace["usages"][0]["links"][0]
    assert trace["usages"][0]["traceable"] is False
    assert link["allocation_status"] == "invalid"
    assert link["sources"][0]["untraceable_reason"] == REASON_RECEIPT_REVERSED


def test_wbs_allocation_summary(client: TestClient) -> None:
    project_id = _project(client, "AL25")
    ctx = _scenario(client, project_id)
    task = _wbs(client, project_id)
    log_id = _log(client, project_id, wbs_task_id=task["id"])
    usage_id = _usage(
        client,
        project_id,
        log_id,
        material_id=ctx["material"]["id"],
        quantity="6",
        wbs_task_id=task["id"],
    )
    _link_usage(
        client,
        project_id,
        site_log_id=log_id,
        usage_record_id=usage_id,
        movement_id=ctx["movement"]["id"],
    )
    _allocate(
        client,
        project_id,
        outbound_movement_id=ctx["movement"]["id"],
        inbound_movement_id=ctx["inbound"]["id"],
        quantity="6",
    )
    summary = _data(client.get(_aurl(project_id, f"/wbs/{task['id']}")))
    assert summary["rows"][0]["allocated_quantity"] == "6.000"
    assert summary["rows"][0]["receipt_ids"] == [ctx["receipt"]["id"]]


def test_project_summary_statistics(client: TestClient) -> None:
    project_id = _project(client, "AL26")
    setup = _materials(client, project_id)
    receipt = _receipt(client, project_id, setup["warehouse"]["id"], setup["material"]["id"], "10")
    inbound = _receipt_movement(client, project_id, receipt["id"])
    allocated = _issue(
        client,
        project_id,
        warehouse_id=setup["warehouse"]["id"],
        material_id=setup["material"]["id"],
        quantity="5",
    )
    unallocated = _issue(
        client,
        project_id,
        warehouse_id=setup["warehouse"]["id"],
        material_id=setup["material"]["id"],
        quantity="5",
    )
    _allocate(
        client,
        project_id,
        outbound_movement_id=allocated["movement"]["id"],
        inbound_movement_id=inbound["id"],
        quantity="5",
    )
    summary = _data(client.get(_aurl(project_id)))
    assert summary["outbound_movement_count"] == 2
    assert summary["fully_allocated_outbound_count"] == 1
    assert summary["unallocated_outbound_count"] == 1
    assert summary["allocation_count"] == 1
    assert unallocated["movement"]["id"] != allocated["movement"]["id"]


def test_query_does_not_change_stock_or_movements(client: TestClient) -> None:
    project_id = _project(client, "AL27")
    ctx = _scenario(client, project_id)
    _allocate(
        client,
        project_id,
        outbound_movement_id=ctx["movement"]["id"],
        inbound_movement_id=ctx["inbound"]["id"],
        quantity="6",
    )
    before = _movement_count(client, project_id)
    stock_before = _data(
        client.get(_murl(project_id, f"/stocks/{ctx['material']['id']}/{ctx['warehouse']['id']}"))
    )
    _data(client.get(_aurl(project_id, f"/outbounds/{ctx['movement']['id']}")))
    _data(client.get(_aurl(project_id, f"/inbounds/{ctx['inbound']['id']}")))
    _data(client.get(_aurl(project_id, f"/receipts/{ctx['receipt']['id']}")))
    assert _movement_count(client, project_id) == before
    stock_after = _data(
        client.get(_murl(project_id, f"/stocks/{ctx['material']['id']}/{ctx['warehouse']['id']}"))
    )
    assert stock_after["quantity"] == stock_before["quantity"]


def test_project_isolation(client: TestClient) -> None:
    project_a = _project(client, "AL28A")
    project_b = _project(client, "AL28B")
    ctx_a = _scenario(client, project_a)
    _allocate(
        client,
        project_a,
        outbound_movement_id=ctx_a["movement"]["id"],
        inbound_movement_id=ctx_a["inbound"]["id"],
        quantity="6",
    )
    summary_b = _data(client.get(_aurl(project_b)))
    assert summary_b["allocation_count"] == 0
    assert summary_b["outbound_movement_count"] == 0


def test_receipt_summary_reverse_destinations(client: TestClient) -> None:
    project_id = _project(client, "AL29")
    ctx = _scenario(client, project_id)
    _allocate(
        client,
        project_id,
        outbound_movement_id=ctx["movement"]["id"],
        inbound_movement_id=ctx["inbound"]["id"],
        quantity="6",
    )
    summary = _data(client.get(_aurl(project_id, f"/receipts/{ctx['receipt']['id']}")))
    assert summary["allocated_quantity"] == "6.000"
    assert summary["destinations"][0]["outbound_movement_id"] == ctx["movement"]["id"]
    assert summary["inbound_movements"][0]["status"] == "allocatable"


def test_inbound_destinations_missing_rejected(client: TestClient) -> None:
    project_id = _project(client, "AL30")
    response = client.get(_aurl(project_id, "/inbounds/not-exist"))
    assert response.status_code == 404


# ---------------------------------------------------------------------------
# FIX-01：失效来源分配不得计入完整追溯数量
# ---------------------------------------------------------------------------


def _fix01_scenario(
    client: TestClient, project_id: str, *, issued: str = "10"
) -> dict[str, Any]:
    """两条入库单各 5 吨提供库存，领料 10 吨，返回两条入库流水。

    另备一张 10 吨入库单专供冲销占用库存，避免冲销因可用库存不足被拒。
    """
    setup = _materials(client, project_id)
    receipt_a = _receipt(
        client, project_id, setup["warehouse"]["id"], setup["material"]["id"], "5"
    )
    receipt_b = _receipt(
        client, project_id, setup["warehouse"]["id"], setup["material"]["id"], "5"
    )
    _receipt(client, project_id, setup["warehouse"]["id"], setup["material"]["id"], "10")
    outbound = _issue(
        client,
        project_id,
        warehouse_id=setup["warehouse"]["id"],
        material_id=setup["material"]["id"],
        quantity=issued,
    )
    return {
        **setup,
        "receipt_a": receipt_a,
        "receipt_b": receipt_b,
        "inbound_a": _receipt_movement(client, project_id, receipt_a["id"]),
        "inbound_b": _receipt_movement(client, project_id, receipt_b["id"]),
        **outbound,
    }


def _trace_link(
    client: TestClient, project_id: str, *, material_id: str, movement_id: str, quantity: str
) -> tuple[dict[str, Any], str, str]:
    task = _wbs(client, project_id)
    log_id = _log(client, project_id, wbs_task_id=task["id"])
    usage_id = _usage(
        client,
        project_id,
        log_id,
        material_id=material_id,
        quantity=quantity,
        wbs_task_id=task["id"],
    )
    _link_usage(
        client,
        project_id,
        site_log_id=log_id,
        usage_record_id=usage_id,
        movement_id=movement_id,
    )
    trace = _data(client.get(_turl(project_id, f"/site-logs/{log_id}")))
    return trace["usages"][0]["links"][0], task["id"], log_id


def test_fix01_full_coverage_traceable(client: TestClient) -> None:
    project_id = _project(client, "FX01")
    ctx = _fix01_scenario(client, project_id)
    for inbound, quantity in ((ctx["inbound_a"], "5"), (ctx["inbound_b"], "5")):
        _allocate(
            client,
            project_id,
            outbound_movement_id=ctx["movement"]["id"],
            inbound_movement_id=inbound["id"],
            quantity=quantity,
        )
    link, _, _ = _trace_link(
        client,
        project_id,
        material_id=ctx["material"]["id"],
        movement_id=ctx["movement"]["id"],
        quantity="10",
    )
    assert link["allocation_status"] == "full"
    assert link["traceable"] is True
    assert link["valid_allocated_quantity"] == "10.000"
    assert link["invalid_allocated_quantity"] == "0.000"
    assert link["uncovered_quantity"] == "0.000"


def test_fix01_partial_coverage_not_full(client: TestClient) -> None:
    project_id = _project(client, "FX02")
    ctx = _fix01_scenario(client, project_id)
    _allocate(
        client,
        project_id,
        outbound_movement_id=ctx["movement"]["id"],
        inbound_movement_id=ctx["inbound_a"]["id"],
        quantity="5",
    )
    link, _, _ = _trace_link(
        client,
        project_id,
        material_id=ctx["material"]["id"],
        movement_id=ctx["movement"]["id"],
        quantity="10",
    )
    assert link["allocation_status"] == "partial"
    assert link["traceable"] is False
    assert link["valid_allocated_quantity"] == "5.000"
    assert link["uncovered_quantity"] == "5.000"


def test_fix01_valid_five_invalid_five_not_traceable(client: TestClient) -> None:
    """回归：有效 5 + 失效 5（出库 10）不得被判定为完整可追溯。"""
    project_id = _project(client, "FX03")
    ctx = _fix01_scenario(client, project_id)
    for inbound in (ctx["inbound_a"], ctx["inbound_b"]):
        _allocate(
            client,
            project_id,
            outbound_movement_id=ctx["movement"]["id"],
            inbound_movement_id=inbound["id"],
            quantity="5",
        )
    _data(client.post(_murl(project_id, f"/receipts/{ctx['receipt_b']['id']}/reverse")))
    link, _, _ = _trace_link(
        client,
        project_id,
        material_id=ctx["material"]["id"],
        movement_id=ctx["movement"]["id"],
        quantity="10",
    )
    assert link["valid_allocated_quantity"] == "5.000"
    assert link["invalid_allocated_quantity"] == "5.000"
    assert link["total_allocated_quantity"] == "10.000"
    assert link["uncovered_quantity"] == "5.000"
    assert link["allocation_status"] == "partial"
    assert link["traceable"] is False


def test_fix01_valid_full_with_extra_invalid_ignored(client: TestClient) -> None:
    """有效 10 已覆盖自身份额，但存在额外失效 5：不得忽略失效来源判定完整追溯。"""
    project_id = _project(client, "FX04")
    setup = _materials(client, project_id)
    receipt_a = _receipt(
        client, project_id, setup["warehouse"]["id"], setup["material"]["id"], "15"
    )
    receipt_b = _receipt(
        client, project_id, setup["warehouse"]["id"], setup["material"]["id"], "10"
    )
    outbound = _issue(
        client,
        project_id,
        warehouse_id=setup["warehouse"]["id"],
        material_id=setup["material"]["id"],
        quantity="15",
    )
    inbound_a = _receipt_movement(client, project_id, receipt_a["id"])
    inbound_b = _receipt_movement(client, project_id, receipt_b["id"])
    for inbound, quantity in ((inbound_a, "10"), (inbound_b, "5")):
        _allocate(
            client,
            project_id,
            outbound_movement_id=outbound["movement"]["id"],
            inbound_movement_id=inbound["id"],
            quantity=quantity,
        )
    _data(client.post(_murl(project_id, f"/receipts/{receipt_b['id']}/reverse")))
    link, _, _ = _trace_link(
        client,
        project_id,
        material_id=setup["material"]["id"],
        movement_id=outbound["movement"]["id"],
        quantity="15",
    )
    assert link["total_allocated_quantity"] == "15.000"
    assert link["valid_allocated_quantity"] == "10.000"
    assert link["invalid_allocated_quantity"] == "5.000"
    assert link["uncovered_quantity"] == "5.000"
    assert link["allocation_status"] == "partial"
    assert link["traceable"] is False
    assert [source["traceable"] for source in link["sources"]].count(False) == 1


def test_fix01_all_sources_invalid(client: TestClient) -> None:
    project_id = _project(client, "FX05")
    ctx = _fix01_scenario(client, project_id)
    _allocate(
        client,
        project_id,
        outbound_movement_id=ctx["movement"]["id"],
        inbound_movement_id=ctx["inbound_a"]["id"],
        quantity="5",
    )
    _data(client.post(_murl(project_id, f"/receipts/{ctx['receipt_a']['id']}/reverse")))
    link, _, _ = _trace_link(
        client,
        project_id,
        material_id=ctx["material"]["id"],
        movement_id=ctx["movement"]["id"],
        quantity="10",
    )
    assert link["allocation_status"] == "invalid"
    assert link["traceable"] is False
    assert link["valid_allocated_quantity"] == "0.000"
    assert link["invalid_allocated_quantity"] == "5.000"


def test_fix01_reversed_receipt_keeps_allocation(client: TestClient) -> None:
    project_id = _project(client, "FX06")
    ctx = _fix01_scenario(client, project_id)
    _allocate(
        client,
        project_id,
        outbound_movement_id=ctx["movement"]["id"],
        inbound_movement_id=ctx["inbound_a"]["id"],
        quantity="5",
    )
    _data(client.post(_murl(project_id, f"/receipts/{ctx['receipt_a']['id']}/reverse")))
    records = _data(client.get(_aurl(project_id, "/allocations")))
    assert len(records) == 1
    assert records[0]["allocated_quantity"] == "5.000"
    sources = _data(client.get(_aurl(project_id, f"/outbounds/{ctx['movement']['id']}")))
    assert sources["allocations"][0]["status"] == "source_invalid"


def test_fix01_mixed_quantities_accurate(client: TestClient) -> None:
    project_id = _project(client, "FX07")
    ctx = _fix01_scenario(client, project_id)
    for inbound in (ctx["inbound_a"], ctx["inbound_b"]):
        _allocate(
            client,
            project_id,
            outbound_movement_id=ctx["movement"]["id"],
            inbound_movement_id=inbound["id"],
            quantity="5",
        )
    _data(client.post(_murl(project_id, f"/receipts/{ctx['receipt_b']['id']}/reverse")))
    sources = _data(client.get(_aurl(project_id, f"/outbounds/{ctx['movement']['id']}")))
    totals = sources["totals"]
    assert totals["allocated_quantity"] == "10.000"
    assert totals["valid_allocated_quantity"] == "5.000"
    assert totals["invalid_allocated_quantity"] == "5.000"
    assert totals["remaining_quantity"] == "5.000"
    assert totals["status"] == "partial"


def test_fix01_project_isolation(client: TestClient) -> None:
    project_a = _project(client, "FX08A")
    project_b = _project(client, "FX08B")
    ctx_a = _fix01_scenario(client, project_a)
    _allocate(
        client,
        project_a,
        outbound_movement_id=ctx_a["movement"]["id"],
        inbound_movement_id=ctx_a["inbound_a"]["id"],
        quantity="5",
    )
    _data(client.post(_murl(project_a, f"/receipts/{ctx_a['receipt_a']['id']}/reverse")))
    summary_b = _data(client.get(_aurl(project_b)))
    assert summary_b["allocation_count"] == 0
    assert summary_b["valid_allocated_quantity"] == "0.000"


def test_fix01_query_keeps_allocations_and_movements(client: TestClient) -> None:
    project_id = _project(client, "FX09")
    ctx = _fix01_scenario(client, project_id)
    for inbound in (ctx["inbound_a"], ctx["inbound_b"]):
        _allocate(
            client,
            project_id,
            outbound_movement_id=ctx["movement"]["id"],
            inbound_movement_id=inbound["id"],
            quantity="5",
        )
    _data(client.post(_murl(project_id, f"/receipts/{ctx['receipt_b']['id']}/reverse")))
    before_movements = _movement_count(client, project_id)
    before_allocations = _data(client.get(_aurl(project_id, "/allocations")))
    _data(client.get(_aurl(project_id, f"/outbounds/{ctx['movement']['id']}")))
    _data(client.get(_aurl(project_id)))
    after_allocations = _data(client.get(_aurl(project_id, "/allocations")))
    assert _movement_count(client, project_id) == before_movements
    assert after_allocations == before_allocations


def test_fix01_wbs_summary_excludes_invalid(client: TestClient) -> None:
    project_id = _project(client, "FX10")
    ctx = _fix01_scenario(client, project_id)
    for inbound in (ctx["inbound_a"], ctx["inbound_b"]):
        _allocate(
            client,
            project_id,
            outbound_movement_id=ctx["movement"]["id"],
            inbound_movement_id=inbound["id"],
            quantity="5",
        )
    _data(client.post(_murl(project_id, f"/receipts/{ctx['receipt_b']['id']}/reverse")))
    _, task_id, _ = _trace_link(
        client,
        project_id,
        material_id=ctx["material"]["id"],
        movement_id=ctx["movement"]["id"],
        quantity="10",
    )
    summary = _data(client.get(_aurl(project_id, f"/wbs/{task_id}")))
    assert summary["total_allocated"] == "5.000"
    assert summary["total_invalid_allocated"] == "5.000"
    assert summary["rows"][0]["allocated_quantity"] == "5.000"
    assert summary["rows"][0]["invalid_allocated_quantity"] == "5.000"


def test_fix01_project_summary_excludes_invalid(client: TestClient) -> None:
    project_id = _project(client, "FX11")
    ctx = _fix01_scenario(client, project_id)
    for inbound in (ctx["inbound_a"], ctx["inbound_b"]):
        _allocate(
            client,
            project_id,
            outbound_movement_id=ctx["movement"]["id"],
            inbound_movement_id=inbound["id"],
            quantity="5",
        )
    _data(client.post(_murl(project_id, f"/receipts/{ctx['receipt_b']['id']}/reverse")))
    summary = _data(client.get(_aurl(project_id)))
    assert summary["valid_allocated_quantity"] == "5.000"
    assert summary["invalid_allocated_quantity"] == "5.000"
    assert summary["fully_allocated_outbound_count"] == 0
    assert summary["partially_allocated_outbound_count"] == 1
    assert summary["uncovered_outbound_quantity"] == "5.000"


def test_fix01_receipt_summary_marks_invalid(client: TestClient) -> None:
    project_id = _project(client, "FX12")
    ctx = _fix01_scenario(client, project_id)
    for inbound in (ctx["inbound_a"], ctx["inbound_b"]):
        _allocate(
            client,
            project_id,
            outbound_movement_id=ctx["movement"]["id"],
            inbound_movement_id=inbound["id"],
            quantity="5",
        )
    _data(client.post(_murl(project_id, f"/receipts/{ctx['receipt_b']['id']}/reverse")))
    summary = _data(client.get(_aurl(project_id, f"/receipts/{ctx['receipt_b']['id']}")))
    assert summary["allocated_quantity"] == "5.000"
    assert summary["valid_allocated_quantity"] == "0.000"
    assert summary["invalid_allocated_quantity"] == "5.000"
    assert summary["destinations"][0]["traceable"] is False


def test_fix01_regression_valid_then_reverse(client: TestClient) -> None:
    """回归：出库 10，有效分配 5，另一笔已分配 5 的入库单冲销。"""
    project_id = _project(client, "FX13")
    ctx = _fix01_scenario(client, project_id)
    _allocate(
        client,
        project_id,
        outbound_movement_id=ctx["movement"]["id"],
        inbound_movement_id=ctx["inbound_a"]["id"],
        quantity="5",
    )
    _allocate(
        client,
        project_id,
        outbound_movement_id=ctx["movement"]["id"],
        inbound_movement_id=ctx["inbound_b"]["id"],
        quantity="5",
    )
    _data(client.post(_murl(project_id, f"/receipts/{ctx['receipt_b']['id']}/reverse")))
    link, _, _ = _trace_link(
        client,
        project_id,
        material_id=ctx["material"]["id"],
        movement_id=ctx["movement"]["id"],
        quantity="10",
    )
    assert link["valid_allocated_quantity"] == "5.000"
    assert link["invalid_allocated_quantity"] == "5.000"
    assert link["uncovered_quantity"] == "5.000"
    assert link["allocation_status"] != "full"
    assert link["traceable"] is False


def _mark_source_invalid(client: TestClient, project_id: str, allocation_id: str) -> None:
    """直接把已登记分配记录置为 source_invalid，模拟历史失效数据（仅测试使用）。"""
    repo = client.app.state.inventory_source_allocation_repository
    bucket = repo._records[project_id]
    for index, record in enumerate(bucket):
        if record.id == allocation_id:
            bucket[index] = record.model_copy(update={"status": "source_invalid"})
            return
    raise AssertionError(f"未找到分配记录 {allocation_id}")


def _fix02_scenario(client: TestClient, project_id: str) -> dict[str, Any]:
    ctx = _fix01_scenario(client, project_id)
    ctx["allocation_a"] = _allocate(
        client,
        project_id,
        outbound_movement_id=ctx["movement"]["id"],
        inbound_movement_id=ctx["inbound_a"]["id"],
        quantity="5",
    )
    ctx["allocation_b"] = _allocate(
        client,
        project_id,
        outbound_movement_id=ctx["movement"]["id"],
        inbound_movement_id=ctx["inbound_b"]["id"],
        quantity="5",
    )
    return ctx


def test_fix02_active_source_is_traceable(client: TestClient) -> None:
    """active + 有效入库流水 + 未冲销入库单：有效来源。"""
    project_id = _project(client, "FY01")
    ctx = _fix02_scenario(client, project_id)
    link, _, _ = _trace_link(
        client,
        project_id,
        material_id=ctx["material"]["id"],
        movement_id=ctx["movement"]["id"],
        quantity="10",
    )
    assert all(source["traceable"] for source in link["sources"])
    assert link["valid_allocated_quantity"] == "10.000"
    assert link["allocation_status"] == "full"
    assert link["traceable"] is True


def test_fix02_source_invalid_record_rejected(client: TestClient) -> None:
    """source_invalid + 其他条件全部有效：仍然必须是失效来源并给出原因。"""
    project_id = _project(client, "FY02")
    ctx = _fix02_scenario(client, project_id)
    _mark_source_invalid(client, project_id, ctx["allocation_b"]["id"])
    link, _, _ = _trace_link(
        client,
        project_id,
        material_id=ctx["material"]["id"],
        movement_id=ctx["movement"]["id"],
        quantity="10",
    )
    invalid_source = next(
        source for source in link["sources"] if source["allocation_id"] == ctx["allocation_b"]["id"]
    )
    assert invalid_source["traceable"] is False
    assert invalid_source["status"] == "source_invalid"
    assert invalid_source["untraceable_reason"] == REASON_TRACE_ALLOCATION_INACTIVE
    assert all(source["traceable"] for source in link["sources"] if source is not invalid_source)


def test_fix02_source_invalid_excluded_from_valid_quantity(client: TestClient) -> None:
    project_id = _project(client, "FY03")
    ctx = _fix02_scenario(client, project_id)
    _mark_source_invalid(client, project_id, ctx["allocation_b"]["id"])
    link, _, _ = _trace_link(
        client,
        project_id,
        material_id=ctx["material"]["id"],
        movement_id=ctx["movement"]["id"],
        quantity="10",
    )
    assert link["valid_allocated_quantity"] == "5.000"
    assert link["total_allocated_quantity"] == "10.000"


def test_fix02_source_invalid_counted_as_invalid_quantity(client: TestClient) -> None:
    project_id = _project(client, "FY04")
    ctx = _fix02_scenario(client, project_id)
    _mark_source_invalid(client, project_id, ctx["allocation_b"]["id"])
    link, _, _ = _trace_link(
        client,
        project_id,
        material_id=ctx["material"]["id"],
        movement_id=ctx["movement"]["id"],
        quantity="10",
    )
    assert link["invalid_allocated_quantity"] == "5.000"
    assert link["uncovered_quantity"] == "5.000"
    assert link["total_allocated_quantity"] == "10.000"


def test_fix02_source_invalid_blocks_full_status(client: TestClient) -> None:
    project_id = _project(client, "FY05")
    ctx = _fix02_scenario(client, project_id)
    _mark_source_invalid(client, project_id, ctx["allocation_b"]["id"])
    sources = _data(client.get(_aurl(project_id, f"/outbounds/{ctx['movement']['id']}")))
    assert sources["totals"]["status"] == "partial"
    assert sources["totals"]["valid_allocated_quantity"] == "5.000"
    assert sources["totals"]["invalid_allocated_quantity"] == "5.000"
    assert sources["totals"]["remaining_quantity"] == "5.000"
    invalid_row = next(
        item for item in sources["allocations"] if item["id"] == ctx["allocation_b"]["id"]
    )
    assert invalid_row["status"] == "source_invalid"
    assert invalid_row["traceable"] is False


def test_fix02_source_invalid_blocks_traceability(client: TestClient) -> None:
    project_id = _project(client, "FY06")
    ctx = _fix02_scenario(client, project_id)
    _mark_source_invalid(client, project_id, ctx["allocation_b"]["id"])
    link, _, _ = _trace_link(
        client,
        project_id,
        material_id=ctx["material"]["id"],
        movement_id=ctx["movement"]["id"],
        quantity="10",
    )
    assert link["traceable"] is False
    assert link["allocation_status"] == "partial"
    assert link["untraceable_reason"] == REASON_ISSUE_PARTIAL_INVALID


def test_fix02_project_summary_excludes_source_invalid(client: TestClient) -> None:
    project_id = _project(client, "FY07")
    ctx = _fix02_scenario(client, project_id)
    _mark_source_invalid(client, project_id, ctx["allocation_b"]["id"])
    summary = _data(client.get(_aurl(project_id)))
    assert summary["valid_allocated_quantity"] == "5.000"
    assert summary["invalid_allocated_quantity"] == "5.000"
    assert summary["fully_allocated_outbound_count"] == 0
    assert summary["uncovered_outbound_quantity"] == "5.000"


def test_fix02_wbs_summary_excludes_source_invalid(client: TestClient) -> None:
    project_id = _project(client, "FY08")
    ctx = _fix02_scenario(client, project_id)
    _mark_source_invalid(client, project_id, ctx["allocation_b"]["id"])
    _, task_id, _ = _trace_link(
        client,
        project_id,
        material_id=ctx["material"]["id"],
        movement_id=ctx["movement"]["id"],
        quantity="10",
    )
    summary = _data(client.get(_aurl(project_id, f"/wbs/{task_id}")))
    assert summary["total_allocated"] == "5.000"
    assert summary["total_invalid_allocated"] == "5.000"
    assert summary["rows"][0]["allocated_quantity"] == "5.000"
    assert summary["rows"][0]["invalid_allocated_quantity"] == "5.000"


def test_fix02_receipt_summary_marks_source_invalid(client: TestClient) -> None:
    project_id = _project(client, "FY09")
    ctx = _fix02_scenario(client, project_id)
    _mark_source_invalid(client, project_id, ctx["allocation_b"]["id"])
    summary = _data(client.get(_aurl(project_id, f"/receipts/{ctx['receipt_b']['id']}")))
    assert summary["allocated_quantity"] == "5.000"
    assert summary["valid_allocated_quantity"] == "0.000"
    assert summary["invalid_allocated_quantity"] == "5.000"
    assert summary["destinations"][0]["status"] == "source_invalid"
    assert summary["destinations"][0]["traceable"] is False


def test_fix02_query_keeps_original_records(client: TestClient) -> None:
    project_id = _project(client, "FY10")
    ctx = _fix02_scenario(client, project_id)
    _mark_source_invalid(client, project_id, ctx["allocation_b"]["id"])
    before_allocations = _data(client.get(_aurl(project_id, "/allocations")))
    before_movements = _movement_count(client, project_id)
    before_receipt = _data(client.get(_murl(project_id, f"/receipts/{ctx['receipt_b']['id']}")))
    _data(client.get(_aurl(project_id, f"/outbounds/{ctx['movement']['id']}")))
    _data(client.get(_aurl(project_id, f"/inbounds/{ctx['inbound_b']['id']}")))
    _data(client.get(_aurl(project_id)))
    after_allocations = _data(client.get(_aurl(project_id, "/allocations")))
    after_receipt = _data(client.get(_murl(project_id, f"/receipts/{ctx['receipt_b']['id']}")))
    assert after_allocations == before_allocations
    assert _movement_count(client, project_id) == before_movements
    assert after_receipt == before_receipt
