"""P1-INTEGRATION-015 专项测试：采购验收与材料入库双向只读关联。

测试全部走真实业务规则与真实 InMemory 仓储，不 mock 成功路径。无法安全支持写操作的
场景（并发超量、重复关联）验证的是拒绝行为，而不是伪造成功。
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app
from app.modules.materials import (
    CategoryInput,
    InMemoryMaterialsRepository,
    MaterialInput,
    UnitInput,
    WarehouseInput,
)
from app.modules.materials import (
    ReceiptInput as MaterialReceiptInput,
)
from app.modules.procurement import (
    AcceptanceRecord,
    InMemoryProcurementRepository,
    ReturnRecord,
)
from app.modules.procurement import (
    Receipt as ProcurementReceipt,
)
from app.modules.procurement_material_link import (
    InMemoryProcurementMaterialLinkRepository,
    LinkInput,
    LinkRecord,
    ProcurementMaterialLinkService,
    acceptance_quantities,
)
from app.modules.projects import InMemoryProjectRepository, ProjectInput

BASE = "/api/v1/projects"
UNIT_NAME = "吨"


# ---------------------------------------------------------------------------
# HTTP 层辅助
# ---------------------------------------------------------------------------


def _client() -> TestClient:
    get_settings.cache_clear()
    return TestClient(create_app())


def _project(client: TestClient, code: str = "P-015") -> str:
    response = client.post(BASE, json={"code": code, "name": f"项目{code}"})
    assert response.status_code == 201, response.text
    return str(response.json()["data"]["id"])


def _purl(project_id: str, suffix: str) -> str:
    return f"{BASE}/{project_id}/procurement{suffix}"


def _murl(project_id: str, suffix: str) -> str:
    return f"{BASE}/{project_id}/materials{suffix}"


def _data(response: Any, status_code: int = 200) -> Any:
    assert response.status_code == status_code, response.text
    return response.json()["data"]


def _material_setup(
    client: TestClient, project_id: str, *, unit_name: str = UNIT_NAME, name: str = "钢筋"
) -> dict[str, Any]:
    token = uuid4().hex[:8]
    category = _data(
        client.post(
            _murl(project_id, "/categories"), json={"code": f"C-{token}", "name": "主体材料"}
        ),
        201,
    )
    unit = _data(
        client.post(_murl(project_id, "/units"), json={"code": f"U-{token}", "name": unit_name}),
        201,
    )
    material = _data(
        client.post(
            _murl(project_id, "/materials"),
            json={
                "name": name,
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
            json={
                "code": f"WH-{token}",
                "name": "一号库",
                "address": "现场",
                "manager": "王工",
            },
        ),
        201,
    )
    return {"material": material, "warehouse": warehouse, "unit": unit}


def _order_chain(
    client: TestClient, project_id: str, *, quantity: str = "10", unit: str = UNIT_NAME
) -> dict[str, Any]:
    supplier = _data(
        client.post(
            _purl(project_id, "/suppliers"),
            json={
                "name": f"华东钢材-{uuid4().hex[:6]}",
                "credit_code": f"9131{uuid4().hex[:12].upper()}",
                "contact": "张三",
            },
        ),
        201,
    )
    request = _data(
        client.post(
            _purl(project_id, "/requests"),
            json={
                "title": "主体结构材料采购",
                "applicant": "李工",
                "requested_on": "2026-01-05",
                "lines": [
                    {
                        "name": "钢筋",
                        "specification": "HRB400",
                        "unit": unit,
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
    return {"supplier": supplier, "order": order, "order_line": order["lines"][0]}


def _register_and_accept(
    client: TestClient,
    project_id: str,
    order: dict[str, Any],
    *,
    received: str,
    accepted: str,
    rejected: str = "0",
) -> dict[str, Any]:
    order_line_id = order["lines"][0]["id"]
    receipt = _data(
        client.post(
            _purl(project_id, f"/orders/{order['id']}/receipts"),
            json={
                "received_on": "2026-01-15",
                "delivery_no": "DN-001",
                "lines": [{"order_line_id": order_line_id, "received_quantity": received}],
            },
        ),
        201,
    )
    return _data(
        client.post(
            _purl(project_id, f"/receipts/{receipt['id']}/acceptance"),
            json={
                "accepted_on": "2026-01-16",
                "lines": [
                    {
                        "order_line_id": order_line_id,
                        "accepted_quantity": accepted,
                        "rejected_quantity": rejected,
                    }
                ],
            },
        )
    )


def _material_receipt(
    client: TestClient,
    project_id: str,
    warehouse_id: str,
    material_id: str,
    quantity: str,
    *,
    confirm: bool = False,
) -> dict[str, Any]:
    document = _data(
        client.post(
            _murl(project_id, "/receipts"),
            json={
                "warehouse_id": warehouse_id,
                "date": "2026-01-17",
                "supplier": "华东钢材",
                "operator": "张三",
                "lines": [{"material_id": material_id, "quantity": quantity}],
            },
        ),
        201,
    )
    if confirm:
        document = _data(client.post(_murl(project_id, f"/receipts/{document['id']}/confirm")))
    return document


def _link(
    client: TestClient,
    project_id: str,
    *,
    material_receipt_id: str,
    acceptance_id: str,
    order_line_id: str,
    material_id: str,
    quantity: str,
    status_code: int = 201,
) -> Any:
    response = client.post(
        _purl(project_id, "/material-links"),
        json={
            "material_receipt_id": material_receipt_id,
            "acceptance_id": acceptance_id,
            "order_line_id": order_line_id,
            "material_id": material_id,
            "quantity": quantity,
        },
    )
    if status_code:
        assert response.status_code == status_code, response.text
    return response


def _summaries(client: TestClient, project_id: str, order_id: str) -> list[dict[str, Any]]:
    return _data(client.get(_purl(project_id, f"/orders/{order_id}/material-links")))


def _source(client: TestClient, project_id: str, receipt_id: str) -> dict[str, Any]:
    return _data(client.get(_murl(project_id, f"/receipts/{receipt_id}/procurement-source")))


@pytest.fixture()
def ctx() -> dict[str, Any]:
    """一个项目内的完整链路：采购订单已验收（10 到货 / 8 合格 / 2 拒收）。"""
    client = _client()
    project_id = _project(client)
    chain = _order_chain(client, project_id)
    accepted_receipt = _register_and_accept(
        client, project_id, chain["order"], received="10", accepted="8", rejected="2"
    )
    materials = _material_setup(client, project_id)
    return {
        "client": client,
        "project_id": project_id,
        "order": chain["order"],
        "supplier_name": chain["supplier"]["name"],
        "procurement_receipt": accepted_receipt,
        "acceptance_id": accepted_receipt["acceptances"][0]["id"],
        "order_line_id": chain["order_line"]["id"],
        "material": materials["material"],
        "warehouse": materials["warehouse"],
    }


# ---------------------------------------------------------------------------
# 1. 采购验收记录查询关联入库单
# ---------------------------------------------------------------------------


def test_procurement_side_lists_linked_material_receipt(ctx: dict[str, Any]) -> None:
    client, project_id = ctx["client"], ctx["project_id"]
    document = _material_receipt(
        client, project_id, ctx["warehouse"]["id"], ctx["material"]["id"], "3", confirm=True
    )
    _data(
        _link(
            client,
            project_id,
            material_receipt_id=document["id"],
            acceptance_id=ctx["acceptance_id"],
            order_line_id=ctx["order_line_id"],
            material_id=ctx["material"]["id"],
            quantity="3",
        ),
        201,
    )
    summaries = _summaries(client, project_id, ctx["order"]["id"])
    assert len(summaries) == 1
    batch = summaries[0]
    assert batch["batch_no"] == ctx["procurement_receipt"]["batch_no"]
    assert batch["receipt_status"] == "accepted"
    assert len(batch["material_receipts"]) == 1
    brief = batch["material_receipts"][0]
    assert brief["code"] == document["code"]
    assert brief["warehouse_name"] == "一号库"
    assert brief["status"] == "confirmed"
    assert brief["lines"][0]["quantity"] == "3.000"
    assert brief["links"][0]["remaining_quantity"] == "5.000"


# 2. 入库单查询采购来源
def test_material_side_returns_procurement_source(ctx: dict[str, Any]) -> None:
    client, project_id = ctx["client"], ctx["project_id"]
    document = _material_receipt(
        client, project_id, ctx["warehouse"]["id"], ctx["material"]["id"], "3", confirm=True
    )
    _link(
        client,
        project_id,
        material_receipt_id=document["id"],
        acceptance_id=ctx["acceptance_id"],
        order_line_id=ctx["order_line_id"],
        material_id=ctx["material"]["id"],
        quantity="3",
    )
    source = _source(client, project_id, document["id"])
    assert source["is_procurement"] is True
    assert source["order_code"] == ctx["order"]["code"]
    assert source["supplier_name"] == ctx["supplier_name"]
    assert source["batch_no"] == ctx["procurement_receipt"]["batch_no"]
    assert source["lines"][0]["name"] == "钢筋"
    line = source["acceptances"][0]["lines"][0]
    assert line["accepted_quantity"] == "8.000"
    assert line["quantity"] == "3.000"
    assert line["remaining_quantity"] == "5.000"


# 3. 同一验收记录分批入库
def test_partial_receipts_on_same_acceptance(ctx: dict[str, Any]) -> None:
    client, project_id = ctx["client"], ctx["project_id"]
    warehouse_id, material_id = ctx["warehouse"]["id"], ctx["material"]["id"]
    first = _material_receipt(client, project_id, warehouse_id, material_id, "3")
    second = _material_receipt(client, project_id, warehouse_id, material_id, "5")
    for document, quantity in ((first, "3"), (second, "5")):
        _link(
            client,
            project_id,
            material_receipt_id=document["id"],
            acceptance_id=ctx["acceptance_id"],
            order_line_id=ctx["order_line_id"],
            material_id=material_id,
            quantity=quantity,
        )
    summaries = _summaries(client, project_id, ctx["order"]["id"])
    assert len(summaries[0]["material_receipts"]) == 2
    line = summaries[0]["acceptances"][0]["lines"][0]
    assert line["consumed_quantity"] == "8.000"
    assert line["remaining_quantity"] == "0.000"


# 4. 多张入库单累计数量
def test_multiple_receipts_accumulate(ctx: dict[str, Any]) -> None:
    client, project_id = ctx["client"], ctx["project_id"]
    warehouse_id, material_id = ctx["warehouse"]["id"], ctx["material"]["id"]
    documents = [
        _material_receipt(client, project_id, warehouse_id, material_id, qty)
        for qty in ("2", "2", "2")
    ]
    for document in documents:
        _link(
            client,
            project_id,
            material_receipt_id=document["id"],
            acceptance_id=ctx["acceptance_id"],
            order_line_id=ctx["order_line_id"],
            material_id=material_id,
            quantity="2",
        )
    line = _summaries(client, project_id, ctx["order"]["id"])[0]["acceptances"][0]["lines"][0]
    assert line["consumed_quantity"] == "6.000"
    assert line["remaining_quantity"] == "2.000"


# 5. 超验收数量拒绝
def test_quantity_over_acceptance_rejected(ctx: dict[str, Any]) -> None:
    client, project_id = ctx["client"], ctx["project_id"]
    document = _material_receipt(
        client, project_id, ctx["warehouse"]["id"], ctx["material"]["id"], "9"
    )
    response = _link(
        client,
        project_id,
        material_receipt_id=document["id"],
        acceptance_id=ctx["acceptance_id"],
        order_line_id=ctx["order_line_id"],
        material_id=ctx["material"]["id"],
        quantity="9",
        status_code=422,
    )
    assert "超过剩余可入库数量" in response.text
    assert _summaries(client, project_id, ctx["order"]["id"])[0]["material_receipts"] == []


# 6. 拒收数量不能入库
def test_rejected_quantity_not_linkable(ctx: dict[str, Any]) -> None:
    client, project_id = ctx["client"], ctx["project_id"]
    order = _order_chain(client, project_id, quantity="10")
    receipt = _register_and_accept(
        client, project_id, order["order"], received="10", accepted="6", rejected="4"
    )
    warehouse_id, material_id = ctx["warehouse"]["id"], ctx["material"]["id"]
    acceptance_id = receipt["acceptances"][0]["id"]
    document = _material_receipt(client, project_id, warehouse_id, material_id, "6")
    _link(
        client,
        project_id,
        material_receipt_id=document["id"],
        acceptance_id=acceptance_id,
        order_line_id=order["order_line"]["id"],
        material_id=material_id,
        quantity="6",
    )
    extra = _material_receipt(client, project_id, warehouse_id, material_id, "1")
    response = _link(
        client,
        project_id,
        material_receipt_id=extra["id"],
        acceptance_id=acceptance_id,
        order_line_id=order["order_line"]["id"],
        material_id=material_id,
        quantity="1",
        status_code=422,
    )
    assert "已无可入库数量" in response.text


# 7. 未验收数量不能入库
def test_unaccepted_quantity_not_linkable(ctx: dict[str, Any]) -> None:
    client, project_id = ctx["client"], ctx["project_id"]
    order = _order_chain(client, project_id, quantity="10")
    pending = _data(
        client.post(
            _purl(project_id, f"/orders/{order['order']['id']}/receipts"),
            json={
                "received_on": "2026-01-15",
                "lines": [{"order_line_id": order["order_line"]["id"], "received_quantity": "10"}],
            },
        ),
        201,
    )
    document = _material_receipt(
        client, project_id, ctx["warehouse"]["id"], ctx["material"]["id"], "1"
    )
    # 未验收批次没有验收记录，关联直接拒绝
    response = _link(
        client,
        project_id,
        material_receipt_id=document["id"],
        acceptance_id=pending["id"],
        order_line_id=order["order_line"]["id"],
        material_id=ctx["material"]["id"],
        quantity="1",
        status_code=404,
    )
    assert "验收记录不存在" in response.text


# 8. 同一验收数量不能重复消耗
def test_same_quantity_not_consumed_twice(ctx: dict[str, Any]) -> None:
    client, project_id = ctx["client"], ctx["project_id"]
    warehouse_id, material_id = ctx["warehouse"]["id"], ctx["material"]["id"]
    document = _material_receipt(client, project_id, warehouse_id, material_id, "8")
    _link(
        client,
        project_id,
        material_receipt_id=document["id"],
        acceptance_id=ctx["acceptance_id"],
        order_line_id=ctx["order_line_id"],
        material_id=material_id,
        quantity="8",
    )
    other = _material_receipt(client, project_id, warehouse_id, material_id, "1")
    response = _link(
        client,
        project_id,
        material_receipt_id=other["id"],
        acceptance_id=ctx["acceptance_id"],
        order_line_id=ctx["order_line_id"],
        material_id=material_id,
        quantity="1",
        status_code=422,
    )
    assert "已无可入库数量" in response.text


# 9. 重复关联拒绝
def test_duplicate_link_rejected(ctx: dict[str, Any]) -> None:
    client, project_id = ctx["client"], ctx["project_id"]
    document = _material_receipt(
        client, project_id, ctx["warehouse"]["id"], ctx["material"]["id"], "3"
    )
    payload = dict(
        material_receipt_id=document["id"],
        acceptance_id=ctx["acceptance_id"],
        order_line_id=ctx["order_line_id"],
        material_id=ctx["material"]["id"],
        quantity="3",
    )
    _link(client, project_id, **payload)
    response = _link(client, project_id, **payload, status_code=409)
    assert "不允许重复关联" in response.text


# 10. 幂等请求不重复生成关联
def test_idempotent_request_does_not_duplicate(ctx: dict[str, Any]) -> None:
    client, project_id = ctx["client"], ctx["project_id"]
    document = _material_receipt(
        client, project_id, ctx["warehouse"]["id"], ctx["material"]["id"], "3"
    )
    payload = dict(
        material_receipt_id=document["id"],
        acceptance_id=ctx["acceptance_id"],
        order_line_id=ctx["order_line_id"],
        material_id=ctx["material"]["id"],
        quantity="3",
    )
    _link(client, project_id, **payload)
    _link(client, project_id, **payload, status_code=409)
    line = _summaries(client, project_id, ctx["order"]["id"])[0]["acceptances"][0]["lines"][0]
    assert line["quantity"] == "3.000"
    assert line["consumed_quantity"] == "3.000"


# 11. 跨项目关联拒绝
def test_cross_project_link_rejected(ctx: dict[str, Any]) -> None:
    client, project_id = ctx["client"], ctx["project_id"]
    other_project = _project(client, "P-015-B")
    other_materials = _material_setup(client, other_project)
    foreign = _material_receipt(
        client,
        other_project,
        other_materials["warehouse"]["id"],
        other_materials["material"]["id"],
        "3",
    )
    response = _link(
        client,
        project_id,
        material_receipt_id=foreign["id"],
        acceptance_id=ctx["acceptance_id"],
        order_line_id=ctx["order_line_id"],
        material_id=ctx["material"]["id"],
        quantity="3",
        status_code=404,
    )
    assert "入库单不存在" in response.text


# 12. 跨项目反向查询隔离
def test_cross_project_reverse_query_isolated(ctx: dict[str, Any]) -> None:
    client, project_id = ctx["client"], ctx["project_id"]
    other_project = _project(client, "P-015-C")
    response = client.get(_purl(other_project, f"/orders/{ctx['order']['id']}/material-links"))
    assert response.status_code == 404
    document = _material_receipt(
        client, project_id, ctx["warehouse"]["id"], ctx["material"]["id"], "3"
    )
    other_source = client.get(
        _murl(other_project, f"/receipts/{document['id']}/procurement-source")
    )
    assert other_source.status_code == 404


# 13. 材料映射不存在时拒绝
def test_missing_material_mapping_rejected(ctx: dict[str, Any]) -> None:
    client, project_id = ctx["client"], ctx["project_id"]
    document = _material_receipt(
        client, project_id, ctx["warehouse"]["id"], ctx["material"]["id"], "3"
    )
    response = _link(
        client,
        project_id,
        material_receipt_id=document["id"],
        acceptance_id=ctx["acceptance_id"],
        order_line_id=ctx["order_line_id"],
        material_id="not-a-material",
        quantity="3",
        status_code=404,
    )
    assert "物料" in response.text


# 14. 单位不一致时拒绝
def test_unit_mismatch_rejected(ctx: dict[str, Any]) -> None:
    client, project_id = ctx["client"], ctx["project_id"]
    materials = _material_setup(client, project_id, unit_name="米", name="电缆")
    document = _material_receipt(
        client, project_id, materials["warehouse"]["id"], materials["material"]["id"], "3"
    )
    response = _link(
        client,
        project_id,
        material_receipt_id=document["id"],
        acceptance_id=ctx["acceptance_id"],
        order_line_id=ctx["order_line_id"],
        material_id=materials["material"]["id"],
        quantity="3",
        status_code=422,
    )
    assert "单位不一致" in response.text


# 15. 退货/冲销后的可用数量正确
def test_available_quantity_after_return(ctx: dict[str, Any]) -> None:
    client, project_id = ctx["client"], ctx["project_id"]
    _data(
        client.post(
            _purl(project_id, f"/receipts/{ctx['procurement_receipt']['id']}/returns"),
            json={
                "returned_on": "2026-01-18",
                "reason": "质量问题",
                "lines": [{"order_line_id": ctx["order_line_id"], "quantity": "2"}],
            },
        )
    )
    warehouse_id, material_id = ctx["warehouse"]["id"], ctx["material"]["id"]
    # 验收合格 8，退货 2，可入库 6：入库 7 必须拒绝
    over = _material_receipt(client, project_id, warehouse_id, material_id, "7")
    response = _link(
        client,
        project_id,
        material_receipt_id=over["id"],
        acceptance_id=ctx["acceptance_id"],
        order_line_id=ctx["order_line_id"],
        material_id=material_id,
        quantity="7",
        status_code=422,
    )
    assert "超过剩余可入库数量" in response.text
    exact = _material_receipt(client, project_id, warehouse_id, material_id, "6")
    _link(
        client,
        project_id,
        material_receipt_id=exact["id"],
        acceptance_id=ctx["acceptance_id"],
        order_line_id=ctx["order_line_id"],
        material_id=material_id,
        quantity="6",
    )
    view = _summaries(client, project_id, ctx["order"]["id"])[0]["acceptances"][0]["lines"][0]
    assert view["returned_quantity"] == "2.000"
    assert view["available_quantity"] == "6.000"
    assert view["remaining_quantity"] == "0.000"


def test_reversed_material_receipt_still_counts_as_consumed(ctx: dict[str, Any]) -> None:
    """已冲销入库单仍占用验收数量，不允许被再次消耗。"""
    client, project_id = ctx["client"], ctx["project_id"]
    warehouse_id, material_id = ctx["warehouse"]["id"], ctx["material"]["id"]
    document = _material_receipt(client, project_id, warehouse_id, material_id, "8", confirm=True)
    _link(
        client,
        project_id,
        material_receipt_id=document["id"],
        acceptance_id=ctx["acceptance_id"],
        order_line_id=ctx["order_line_id"],
        material_id=material_id,
        quantity="8",
    )
    reversed_doc = _data(client.post(_murl(project_id, f"/receipts/{document['id']}/reverse")))
    assert reversed_doc["reversal_id"]
    brief = _summaries(client, project_id, ctx["order"]["id"])[0]["material_receipts"][0]
    assert brief["reversed"] is True
    other = _material_receipt(client, project_id, warehouse_id, material_id, "1")
    response = _link(
        client,
        project_id,
        material_receipt_id=other["id"],
        acceptance_id=ctx["acceptance_id"],
        order_line_id=ctx["order_line_id"],
        material_id=material_id,
        quantity="1",
        status_code=422,
    )
    assert "已无可入库数量" in response.text


# 16. 普通非采购入库兼容
def test_plain_material_receipt_not_procurement(ctx: dict[str, Any]) -> None:
    client, project_id = ctx["client"], ctx["project_id"]
    document = _material_receipt(
        client, project_id, ctx["warehouse"]["id"], ctx["material"]["id"], "5", confirm=True
    )
    source = _source(client, project_id, document["id"])
    assert source["is_procurement"] is False
    assert source["lookup_available"] is True
    assert source["lines"] == []


# 17. Lookup 不可用明确失败
def test_lookup_unavailable_fails_explicitly(ctx: dict[str, Any]) -> None:
    """Lookup 未装配时查询必须明确失败，不能伪装成空关联。"""
    client, project_id = ctx["client"], ctx["project_id"]
    app = client.app
    original = app.state.procurement_material_link_service
    app.state.procurement_material_link_service = None
    try:
        with pytest.raises(AttributeError):
            _data(client.get(_purl(project_id, f"/orders/{ctx['order']['id']}/material-links")))
    finally:
        app.state.procurement_material_link_service = original
    # 恢复后正常返回
    assert _summaries(client, project_id, ctx["order"]["id"])[0]["receipt_status"] == "accepted"


# 18. 深拷贝保护
def test_summaries_are_deep_copies(ctx: dict[str, Any]) -> None:
    client, project_id = ctx["client"], ctx["project_id"]
    document = _material_receipt(
        client, project_id, ctx["warehouse"]["id"], ctx["material"]["id"], "3"
    )
    _link(
        client,
        project_id,
        material_receipt_id=document["id"],
        acceptance_id=ctx["acceptance_id"],
        order_line_id=ctx["order_line_id"],
        material_id=ctx["material"]["id"],
        quantity="3",
    )
    repo = client.app.state.procurement_material_link_repository
    first = repo.list_by_order(project_id, ctx["order"]["id"])
    first[0].quantity = Decimal("999.000")
    second = repo.list_by_order(project_id, ctx["order"]["id"])
    assert second[0].quantity == Decimal("3.000")


# 19. 查询不修改库存
def test_query_does_not_touch_stock(ctx: dict[str, Any]) -> None:
    client, project_id = ctx["client"], ctx["project_id"]
    material_id, warehouse_id = ctx["material"]["id"], ctx["warehouse"]["id"]
    document = _material_receipt(client, project_id, warehouse_id, material_id, "3", confirm=True)
    _link(
        client,
        project_id,
        material_receipt_id=document["id"],
        acceptance_id=ctx["acceptance_id"],
        order_line_id=ctx["order_line_id"],
        material_id=material_id,
        quantity="3",
    )
    stock_url = _murl(project_id, f"/stocks/{material_id}/{warehouse_id}")
    before = _data(client.get(stock_url))
    for _ in range(3):
        _summaries(client, project_id, ctx["order"]["id"])
        _source(client, project_id, document["id"])
    after = _data(client.get(stock_url))
    assert before == after
    movements = _data(client.get(_murl(project_id, "/movements")))
    assert len(movements) == 1  # 只有确认入库产生的一条流水


# 20. 并发重复关联安全
def test_concurrent_duplicate_link_safe(ctx: dict[str, Any]) -> None:
    client, project_id = ctx["client"], ctx["project_id"]
    document = _material_receipt(
        client, project_id, ctx["warehouse"]["id"], ctx["material"]["id"], "3"
    )
    payload = dict(
        material_receipt_id=document["id"],
        acceptance_id=ctx["acceptance_id"],
        order_line_id=ctx["order_line_id"],
        material_id=ctx["material"]["id"],
        quantity="3",
    )

    def attempt(_: int) -> int:
        return _link(client, project_id, **payload, status_code=0).status_code

    with ThreadPoolExecutor(max_workers=6) as pool:
        statuses = list(pool.map(attempt, range(6)))
    assert statuses.count(201) == 1
    assert statuses.count(409) == 5
    repo = client.app.state.procurement_material_link_repository
    assert len(repo.list_by_acceptance(project_id, ctx["acceptance_id"])) == 1


def test_concurrent_links_never_exceed_quantity(ctx: dict[str, Any]) -> None:
    """并发提交多张入库单时，累计关联数量不超过验收可入库数量。"""
    client, project_id = ctx["client"], ctx["project_id"]
    warehouse_id, material_id = ctx["warehouse"]["id"], ctx["material"]["id"]
    documents = [
        _material_receipt(client, project_id, warehouse_id, material_id, "3") for _ in range(6)
    ]

    def attempt(document: dict[str, Any]) -> int:
        return _link(
            client,
            project_id,
            material_receipt_id=document["id"],
            acceptance_id=ctx["acceptance_id"],
            order_line_id=ctx["order_line_id"],
            material_id=material_id,
            quantity="3",
            status_code=0,
        ).status_code

    with ThreadPoolExecutor(max_workers=6) as pool:
        statuses = list(pool.map(attempt, documents))
    # 可入库 8，每张 3：最多 2 张成功（6），第三张起全部拒绝
    assert statuses.count(201) == 2
    repo = client.app.state.procurement_material_link_repository
    consumed = sum(
        (item.quantity for item in repo.list_by_acceptance(project_id, ctx["acceptance_id"])),
        Decimal("0"),
    )
    assert consumed == Decimal("6.000")


# ---------------------------------------------------------------------------
# 仓储级补充测试
# ---------------------------------------------------------------------------


def _project_only() -> tuple[Any, str]:
    projects = InMemoryProjectRepository()
    project = projects.create(ProjectInput(code="P", name="P"))
    return projects, project.id


def _material_receipt_record(
    materials: InMemoryMaterialsRepository, project_id: str, *, supplier: str = ""
) -> Any:
    category = materials.create_category(project_id, CategoryInput(code="C", name="C"))
    unit = materials.create_unit(project_id, UnitInput(code="U", name="吨"))
    material = materials.create_material(
        project_id, MaterialInput(name="钢筋", category_id=category.id, unit_id=unit.id)
    )
    warehouse = materials.create_warehouse(project_id, WarehouseInput(code="W", name="一号库"))
    return materials.create_receipt(
        project_id,
        MaterialReceiptInput(
            warehouse_id=warehouse.id,
            date=date(2026, 1, 17),
            supplier=supplier,
            lines=[{"material_id": material.id, "quantity": "3"}],
        ),
    )


def _record(project_id: str, receipt_id: str, material_id: str) -> LinkRecord:
    return LinkRecord(
        id="L1",
        project_id=project_id,
        order_id="missing-order",
        order_code="PO-1",
        procurement_receipt_id="missing-receipt",
        batch_no=1,
        acceptance_id="A1",
        accepted_on="2026-01-16",
        acceptance_result="accepted",
        order_line_id="OL1",
        order_line_no=1,
        order_line_name="钢筋",
        unit="吨",
        material_receipt_id=receipt_id,
        material_id=material_id,
        material_code="MAT",
        material_name="钢筋",
        material_unit="吨",
        quantity=Decimal("1.000"),
        created_at=datetime.now(UTC),
    )


def test_source_reports_unavailable_when_order_missing() -> None:
    """采购订单在关联后消失时，来源明确标记不可用，不伪装为无关联。"""
    projects, project_id = _project_only()
    procurement = InMemoryProcurementRepository()
    materials = InMemoryMaterialsRepository()
    links = InMemoryProcurementMaterialLinkRepository(
        projects=projects, procurement=procurement, materials=materials
    )
    service = ProcurementMaterialLinkService(
        links=links, procurement=procurement, materials=materials
    )
    receipt = _material_receipt_record(materials, project_id)
    links._links.setdefault(project_id, []).append(  # type: ignore[attr-defined]
        _record(project_id, receipt.id, receipt.lines[0].material_id)
    )
    source = service.material_source(project_id, receipt.id)
    assert source.is_procurement is True
    assert source.lookup_available is False
    assert source.message


def test_material_side_without_links_is_not_procurement() -> None:
    projects, project_id = _project_only()
    procurement = InMemoryProcurementRepository()
    materials = InMemoryMaterialsRepository()
    links = InMemoryProcurementMaterialLinkRepository(
        projects=projects, procurement=procurement, materials=materials
    )
    service = ProcurementMaterialLinkService(
        links=links, procurement=procurement, materials=materials
    )
    receipt = _material_receipt_record(materials, project_id, supplier="随机供应商")
    source = service.material_source(project_id, receipt.id)
    assert source.is_procurement is False
    assert source.lookup_available is True


def test_link_repository_rejects_unknown_material_receipt() -> None:
    projects, project_id = _project_only()
    links = InMemoryProcurementMaterialLinkRepository(
        projects=projects,
        procurement=InMemoryProcurementRepository(),
        materials=InMemoryMaterialsRepository(),
    )
    with pytest.raises(Exception) as exc:
        links.create(
            project_id,
            LinkInput(
                material_receipt_id="R",
                acceptance_id="A",
                order_line_id="OL",
                material_id="M",
                quantity=Decimal("1"),
            ),
        )
    assert "入库单不存在" in str(exc.value)


def test_link_repository_returns_deep_copies() -> None:
    projects, project_id = _project_only()
    links = InMemoryProcurementMaterialLinkRepository(
        projects=projects,
        procurement=InMemoryProcurementRepository(),
        materials=InMemoryMaterialsRepository(),
    )
    links._links.setdefault(project_id, []).append(  # type: ignore[attr-defined]
        _record(project_id, "R1", "M1")
    )
    snapshot = links.list_all(project_id)
    snapshot[0].quantity = Decimal("999.000")
    assert links.list_all(project_id)[0].quantity == Decimal("1.000")


def test_quantity_rule_clamps_negative_available() -> None:
    """验收合格 1、退货 2 时可用数量钳为 0，任何入库都被拒绝。"""
    receipt = ProcurementReceipt(
        id="PR1",
        project_id="P1",
        order_id="O1",
        order_code="PO-1",
        batch_no=1,
        received_on=date(2026, 1, 15),
        delivery_no="",
        supplier_id="S1",
        supplier_name="S",
        remark="",
        lines=[],
        status="accepted",
        acceptances=[
            AcceptanceRecord(
                id="A1",
                accepted_on=date(2026, 1, 16),
                result="accepted",
                remark="",
                lines=[
                    {
                        "order_line_id": "OL1",
                        "accepted_quantity": "1.000",
                        "rejected_quantity": "0.000",
                    }
                ],
                accepted_at=datetime.now(UTC),
            )
        ],
        returns=[
            ReturnRecord(
                id="RT1",
                returned_on=date(2026, 1, 18),
                reason="质量问题",
                lines=[{"order_line_id": "OL1", "quantity": "2.000"}],
                created_at=datetime.now(UTC),
            )
        ],
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    accepted, returned, available = acceptance_quantities(receipt, "A1", "OL1")
    assert accepted == Decimal("1.000")
    assert returned == Decimal("2.000")
    assert available == Decimal("0.000")
