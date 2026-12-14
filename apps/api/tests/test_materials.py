"""工程物料管理接口测试：通过真实 API 验证内存仓储的业务规则。"""

from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app

BASE = "/api/v1/projects"


@pytest.fixture()
def client() -> TestClient:
    get_settings.cache_clear()
    return TestClient(create_app())


@pytest.fixture()
def project_id(client: TestClient) -> str:
    response = client.post(BASE, json={"code": "P-MAT-001", "name": "物料测试项目"})
    assert response.status_code == 201, response.text
    return str(response.json()["data"]["id"])


@pytest.fixture()
def ctx(client: TestClient, project_id: str) -> dict[str, Any]:
    category = _category(client, project_id, "CAT-01", "主体材料")
    unit = _unit(client, project_id, "UNIT-T", "吨")
    material = _material(
        client,
        project_id,
        category["id"],
        unit["id"],
        name="钢筋",
        specification="HRB400",
    )
    material2 = _material(
        client,
        project_id,
        category["id"],
        unit["id"],
        name="水泥",
        specification="P.O 42.5",
    )
    warehouse = _warehouse(client, project_id, "WH-01", "一号库")
    warehouse2 = _warehouse(client, project_id, "WH-02", "二号库")
    return {
        "category": category,
        "unit": unit,
        "material": material,
        "material2": material2,
        "warehouse": warehouse,
        "warehouse2": warehouse2,
    }


def _url(project_id: str, suffix: str = "") -> str:
    return f"{BASE}/{project_id}/materials{suffix}"


def _data(response: Any, status_code: int = 200) -> dict[str, Any]:
    assert response.status_code == status_code, response.text
    body = response.json()
    assert "data" in body, response.text
    assert body.get("notice"), response.text
    return dict(body["data"])


def _page(response: Any) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    assert response.status_code == 200, response.text
    body = response.json()
    assert "data" in body and "page" in body, response.text
    return list(body["data"]), dict(body["page"])


def _post(
    client: TestClient, url: str, payload: dict[str, Any], status_code: int = 201
) -> dict[str, Any]:
    return _data(client.post(url, json=payload), status_code)


def _action(client: TestClient, project_id: str, suffix: str) -> dict[str, Any]:
    return _data(client.post(_url(project_id, suffix)))


def _category(
    client: TestClient, project_id: str, code: str, name: str, parent_id: str | None = None
) -> dict[str, Any]:
    return _post(
        client,
        _url(project_id, "/categories"),
        {"code": code, "name": name, "parent_id": parent_id},
    )


def _unit(client: TestClient, project_id: str, code: str, name: str) -> dict[str, Any]:
    return _post(client, _url(project_id, "/units"), {"code": code, "name": name})


def _material(
    client: TestClient,
    project_id: str,
    category_id: str,
    unit_id: str,
    *,
    name: str = "钢筋",
    specification: str = "HRB400",
    min_stock: str = "0",
) -> dict[str, Any]:
    return _post(
        client,
        _url(project_id, "/materials"),
        {
            "name": name,
            "category_id": category_id,
            "unit_id": unit_id,
            "specification": specification,
            "min_stock": min_stock,
        },
    )


def _warehouse(
    client: TestClient, project_id: str, code: str, name: str
) -> dict[str, Any]:
    return _post(
        client,
        _url(project_id, "/warehouses"),
        {"code": code, "name": name, "address": "现场", "manager": "王工"},
    )


def _lines(*entries: tuple[str, str]) -> list[dict[str, str]]:
    return [{"material_id": material_id, "quantity": quantity} for material_id, quantity in entries]


def _receipt(
    client: TestClient,
    project_id: str,
    warehouse_id: str,
    lines: list[dict[str, str]],
    *,
    confirm: bool = False,
) -> dict[str, Any]:
    document = _post(
        client,
        _url(project_id, "/receipts"),
        {
            "warehouse_id": warehouse_id,
            "date": "2026-01-10",
            "supplier": "华北钢铁",
            "operator": "张三",
            "lines": lines,
        },
    )
    if confirm:
        document = _action(client, project_id, f"/receipts/{document['id']}/confirm")
    return document


def _issue(
    client: TestClient,
    project_id: str,
    warehouse_id: str,
    lines: list[dict[str, str]],
    *,
    confirm: bool = False,
) -> dict[str, Any]:
    document = _post(
        client,
        _url(project_id, "/issues"),
        {
            "warehouse_id": warehouse_id,
            "date": "2026-01-11",
            "requester": "施工队",
            "operator": "李四",
            "lines": lines,
        },
    )
    if confirm:
        document = _action(client, project_id, f"/issues/{document['id']}/confirm")
    return document


def _stock(
    client: TestClient, project_id: str, material_id: str, warehouse_id: str
) -> dict[str, Any]:
    return _data(
        client.get(_url(project_id, f"/stocks/{material_id}/{warehouse_id}"))
    )


def _movements(client: TestClient, project_id: str, **params: str) -> list[dict[str, Any]]:
    items, _ = _page(client.get(_url(project_id, "/movements"), params=params))
    return items


def test_material_add_edit_disable_and_duplicate_code(
    client: TestClient, project_id: str, ctx: dict[str, Any]
) -> None:
    material = ctx["material"]
    assert re.fullmatch(r"MAT-\d{8}-\d{4}", material["code"])
    assert material["min_stock"] == "0.000"
    assert material["specification"] == "HRB400"
    assert material["status"] == "active"

    updated = _data(
        client.patch(
            _url(project_id, f"/materials/{material['id']}"),
            json={"name": "螺纹钢", "min_stock": "3.25", "brand": "首钢"},
        )
    )
    assert updated["name"] == "螺纹钢"
    assert updated["min_stock"] == "3.250"
    assert updated["brand"] == "首钢"

    disabled = _action(client, project_id, f"/materials/{material['id']}/disable")
    assert disabled["status"] == "disabled"

    other = _material(
        client,
        project_id,
        ctx["category"]["id"],
        ctx["unit"]["id"],
        name="独立物料",
    )
    assert other["code"] != material["code"]

    duplicate = client.post(
        _url(project_id, "/categories"),
        json={"code": "CAT-01", "name": "重复编码"},
    )
    assert duplicate.status_code == 409, duplicate.text
    duplicate_unit = client.post(
        _url(project_id, "/units"), json={"code": "UNIT-T", "name": "重复单位"}
    )
    assert duplicate_unit.status_code == 409, duplicate_unit.text


def test_category_hierarchy_and_unit_validation(
    client: TestClient, project_id: str, ctx: dict[str, Any]
) -> None:
    parent = ctx["category"]
    child = _category(client, project_id, "CAT-02", "装饰材料", parent["id"])
    grandchild = _category(client, project_id, "CAT-03", "涂料", child["id"])
    assert grandchild["parent_id"] == child["id"]

    self_cycle = client.patch(
        _url(project_id, f"/categories/{child['id']}"),
        json={"parent_id": child["id"]},
    )
    bad_parent = client.patch(
        _url(project_id, f"/categories/{child['id']}"),
        json={"parent_id": grandchild["id"]},
    )
    assert self_cycle.status_code == 422, self_cycle.text
    assert bad_parent.status_code == 422, bad_parent.text

    items, _ = _page(client.get(_url(project_id, "/categories")))
    assert len(items) == 3
    assert [item["code"] for item in items] == ["CAT-01", "CAT-02", "CAT-03"]

    assert client.delete(_url(project_id, f"/categories/{parent['id']}")).status_code == 409
    assert client.post(
        _url(project_id, f"/categories/{parent['id']}/disable")
    ).status_code == 422

    _action(client, project_id, f"/units/{ctx['unit']['id']}/disable")
    rejected = client.post(
        _url(project_id, "/materials"),
        json={
            "name": "禁用单位物料",
            "category_id": parent["id"],
            "unit_id": ctx["unit"]["id"],
        },
    )
    assert rejected.status_code == 422, rejected.text
    assert client.delete(
        _url(project_id, f"/units/{ctx['unit']['id']}")
    ).status_code == 409


def test_warehouse_add_disable_and_project_isolation(
    client: TestClient, project_id: str, ctx: dict[str, Any]
) -> None:
    other_project = _data(
        client.post(BASE, json={"code": "P-MAT-002", "name": "另一项目"}), 201
    )["id"]
    other_warehouse = _warehouse(client, str(other_project), "WH-01", "另一项目库")
    assert other_warehouse["code"] == "WH-01"
    assert client.get(
        _url(str(other_project), f"/warehouses/{ctx['warehouse']['id']}")
    ).status_code == 404

    disabled = _action(client, project_id, f"/warehouses/{ctx['warehouse']['id']}/disable")
    assert disabled["status"] == "disabled"
    rejected = client.post(
        _url(project_id, "/receipts"),
        json={
            "warehouse_id": ctx["warehouse"]["id"],
            "date": "2026-01-12",
            "lines": _lines((ctx["material"]["id"], "1")),
        },
    )
    assert rejected.status_code == 422, rejected.text


def test_receipt_increases_stock(
    client: TestClient, project_id: str, ctx: dict[str, Any]
) -> None:
    warehouse_id = ctx["warehouse"]["id"]
    material_id = ctx["material"]["id"]
    material2_id = ctx["material2"]["id"]
    document = _receipt(
        client,
        project_id,
        warehouse_id,
        _lines((material_id, "10"), (material2_id, "2.500")),
    )
    assert document["status"] == "draft"
    assert client.get(_url(project_id, f"/stocks/{material_id}/{warehouse_id}")).status_code == 404

    _action(client, project_id, f"/receipts/{document['id']}/confirm")
    stock = _stock(client, project_id, material_id, warehouse_id)
    assert stock["quantity"] == "10.000"
    assert stock["available_quantity"] == "10.000"
    assert stock["locked_quantity"] == "0.000"
    assert stock["cumulative_in"] == "10.000"
    assert stock["cumulative_out"] == "0.000"
    assert _stock(client, project_id, material2_id, warehouse_id)["quantity"] == "2.500"

    movements = _movements(client, project_id, document_type="receipt")
    assert len(movements) == 2
    assert {item["material_id"] for item in movements} == {material_id, material2_id}
    assert all(item["direction"] == "in" for item in movements)


def test_issue_decreases_stock(
    client: TestClient, project_id: str, ctx: dict[str, Any]
) -> None:
    warehouse_id = ctx["warehouse"]["id"]
    material_id = ctx["material"]["id"]
    _receipt(client, project_id, warehouse_id, _lines((material_id, "10")), confirm=True)
    document = _issue(client, project_id, warehouse_id, _lines((material_id, "4")), confirm=True)
    assert document["status"] == "confirmed"

    stock = _stock(client, project_id, material_id, warehouse_id)
    assert stock["quantity"] == "6.000"
    assert stock["available_quantity"] == "6.000"
    assert stock["cumulative_in"] == "10.000"
    assert stock["cumulative_out"] == "4.000"
    out_movements = _movements(client, project_id, document_type="issue")
    assert len(out_movements) == 1
    assert out_movements[0]["before_quantity"] == "10.000"
    assert out_movements[0]["after_quantity"] == "6.000"


def test_insufficient_stock_rejected(
    client: TestClient, project_id: str, ctx: dict[str, Any]
) -> None:
    warehouse_id = ctx["warehouse"]["id"]
    material_id = ctx["material"]["id"]
    _receipt(client, project_id, warehouse_id, _lines((material_id, "5")), confirm=True)
    before = _stock(client, project_id, material_id, warehouse_id)

    document = _issue(client, project_id, warehouse_id, _lines((material_id, "5.001")))
    response = client.post(
        _url(project_id, f"/issues/{document['id']}/confirm")
    )
    assert response.status_code == 422, response.text
    after = _stock(client, project_id, material_id, warehouse_id)
    assert after == before
    assert _movements(client, project_id, document_type="issue") == []


def test_repeated_confirm_no_duplicate_stock_change(
    client: TestClient, project_id: str, ctx: dict[str, Any]
) -> None:
    warehouse_id = ctx["warehouse"]["id"]
    material_id = ctx["material"]["id"]
    _receipt(client, project_id, warehouse_id, _lines((material_id, "10")), confirm=True)
    document = _issue(client, project_id, warehouse_id, _lines((material_id, "4")), confirm=True)

    expected = _stock(client, project_id, material_id, warehouse_id)
    movement_count = len(_movements(client, project_id))
    again = _action(client, project_id, f"/issues/{document['id']}/confirm")
    assert again["status"] == "confirmed"
    assert again["confirmed_at"] == document["confirmed_at"]
    assert _stock(client, project_id, material_id, warehouse_id) == expected
    assert len(_movements(client, project_id)) == movement_count


def test_transfer_atomic_two_side_change(
    client: TestClient, project_id: str, ctx: dict[str, Any]
) -> None:
    source = ctx["warehouse"]["id"]
    target = ctx["warehouse2"]["id"]
    material_id = ctx["material"]["id"]
    _receipt(client, project_id, source, _lines((material_id, "10")), confirm=True)

    transfer = _post(
        client,
        _url(project_id, "/transfers"),
        {
            "from_warehouse_id": source,
            "to_warehouse_id": target,
            "date": "2026-01-12",
            "operator": "王工",
            "lines": _lines((material_id, "4")),
        },
    )
    confirmed = _action(client, project_id, f"/transfers/{transfer['id']}/confirm")
    assert confirmed["status"] == "confirmed"
    locked_source = _stock(client, project_id, material_id, source)
    assert locked_source["quantity"] == "10.000"
    assert locked_source["locked_quantity"] == "4.000"
    assert locked_source["available_quantity"] == "6.000"
    assert client.get(_url(project_id, f"/stocks/{material_id}/{target}")).status_code == 404
    assert _movements(client, project_id, document_type="transfer") == []

    completed = _action(client, project_id, f"/transfers/{transfer['id']}/complete")
    assert completed["status"] == "completed"
    source_stock = _stock(client, project_id, material_id, source)
    target_stock = _stock(client, project_id, material_id, target)
    assert source_stock["quantity"] == "6.000"
    assert source_stock["locked_quantity"] == "0.000"
    assert source_stock["available_quantity"] == "6.000"
    assert source_stock["cumulative_out"] == "4.000"
    assert target_stock["quantity"] == "4.000"
    assert target_stock["cumulative_in"] == "4.000"

    transfer_movements = _movements(client, project_id, document_type="transfer")
    assert len(transfer_movements) == 2
    assert {item["direction"] for item in transfer_movements} == {"in", "out"}
    assert {item["warehouse_id"] for item in transfer_movements} == {source, target}

    again = _action(client, project_id, f"/transfers/{transfer['id']}/complete")
    assert again["completed_at"] == completed["completed_at"]
    assert len(_movements(client, project_id, document_type="transfer")) == 2


def test_transfer_insufficient_stock_no_partial_lock_update(
    client: TestClient, project_id: str, ctx: dict[str, Any]
) -> None:
    source = ctx["warehouse"]["id"]
    target = ctx["warehouse2"]["id"]
    material_id = ctx["material"]["id"]
    _receipt(client, project_id, source, _lines((material_id, "5")), confirm=True)
    before = _stock(client, project_id, material_id, source)
    transfer = _post(
        client,
        _url(project_id, "/transfers"),
        {
            "from_warehouse_id": source,
            "to_warehouse_id": target,
            "date": "2026-01-12",
            "lines": _lines((material_id, "6")),
        },
    )
    response = client.post(
        _url(project_id, f"/transfers/{transfer['id']}/confirm")
    )
    assert response.status_code == 422, response.text
    assert _stock(client, project_id, material_id, source) == before
    assert client.get(_url(project_id, f"/stocks/{material_id}/{target}")).status_code == 404
    assert _movements(client, project_id, document_type="transfer") == []
    assert client.get(
        _url(project_id, f"/transfers/{transfer['id']}")
    ).json()["data"]["status"] == "draft"


def _stocktake(
    client: TestClient,
    project_id: str,
    warehouse_id: str,
    lines: list[dict[str, Any]],
    *,
    reason: str = "期末盘点",
    submit: bool = False,
    confirm: bool = False,
) -> dict[str, Any]:
    document = _post(
        client,
        _url(project_id, "/stocktakes"),
        {
            "warehouse_id": warehouse_id,
            "date": "2026-01-31",
            "reason": reason,
            "operator": "盘点员",
            "lines": lines,
        },
    )
    if submit:
        document = _action(client, project_id, f"/stocktakes/{document['id']}/submit")
    if confirm:
        document = _action(client, project_id, f"/stocktakes/{document['id']}/confirm")
    return document


def test_stocktake_gain_loss_calculation(
    client: TestClient, project_id: str, ctx: dict[str, Any]
) -> None:
    warehouse_id = ctx["warehouse"]["id"]
    first = ctx["material"]["id"]
    second = ctx["material2"]["id"]
    _receipt(
        client,
        project_id,
        warehouse_id,
        _lines((first, "10"), (second, "10")),
        confirm=True,
    )
    document = _stocktake(
        client,
        project_id,
        warehouse_id,
        [
            {"material_id": first, "actual_quantity": "12"},
            {"material_id": second, "actual_quantity": "7.500"},
        ],
        submit=True,
    )
    assert [line["variance"] for line in document["lines"]] == ["2.000", "-2.500"]
    assert [line["result"] for line in document["lines"]] == ["gain", "loss"]
    assert document["gain_quantity"] == "2.000"
    assert document["loss_quantity"] == "2.500"

    confirmed = _action(client, project_id, f"/stocktakes/{document['id']}/confirm")
    assert confirmed["status"] == "confirmed"
    assert _stock(client, project_id, first, warehouse_id)["quantity"] == "12.000"
    assert _stock(client, project_id, second, warehouse_id)["quantity"] == "7.500"
    adjustments = _movements(client, project_id, document_type="stocktake")
    assert len(adjustments) == 2
    assert {item["direction"] for item in adjustments} == {"in", "out"}
    assert {item["quantity"] for item in adjustments} == {"2.000", "2.500"}


def test_stocktake_reason_required_and_repeated_confirm_no_duplicate(
    client: TestClient, project_id: str, ctx: dict[str, Any]
) -> None:
    warehouse_id = ctx["warehouse"]["id"]
    material_id = ctx["material"]["id"]
    _receipt(client, project_id, warehouse_id, _lines((material_id, "10")), confirm=True)
    document = _stocktake(
        client,
        project_id,
        warehouse_id,
        [{"material_id": material_id, "actual_quantity": "11"}],
        reason="",
    )
    assert client.post(
        _url(project_id, f"/stocktakes/{document['id']}/submit")
    ).status_code == 422
    _data(
        client.patch(
            _url(project_id, f"/stocktakes/{document['id']}"),
            json={"reason": "盘盈复核"},
        )
    )

    submitted = _action(client, project_id, f"/stocktakes/{document['id']}/submit")
    assert submitted["status"] == "submitted"
    confirmed = _action(client, project_id, f"/stocktakes/{document['id']}/confirm")
    expected = _stock(client, project_id, material_id, warehouse_id)
    movement_count = len(_movements(client, project_id, document_type="stocktake"))
    again = _action(client, project_id, f"/stocktakes/{document['id']}/confirm")
    assert again["confirmed_at"] == confirmed["confirmed_at"]
    assert _stock(client, project_id, material_id, warehouse_id) == expected
    assert len(_movements(client, project_id, document_type="stocktake")) == movement_count


def test_alert_trigger_and_recovery(
    client: TestClient, project_id: str, ctx: dict[str, Any]
) -> None:
    warehouse_id = ctx["warehouse"]["id"]
    material_id = ctx["material"]["id"]
    _data(
        client.patch(
            _url(project_id, f"/materials/{material_id}"),
            json={"min_stock": "5"},
        )
    )
    _receipt(client, project_id, warehouse_id, _lines((material_id, "5")), confirm=True)

    alerts, page = _page(client.get(_url(project_id, "/alerts")))
    assert page["total"] == 1
    assert alerts[0]["material_id"] == material_id
    assert alerts[0]["current_quantity"] == "5.000"
    assert alerts[0]["shortage"] == "0.000"
    assert alerts[0]["threshold_source"] == "material"

    _receipt(client, project_id, warehouse_id, _lines((material_id, "6")), confirm=True)
    alerts, _ = _page(client.get(_url(project_id, "/alerts")))
    assert alerts == []

    patched = _data(
        client.patch(
            _url(project_id, f"/stocks/{material_id}/{warehouse_id}/min-stock"),
            json={"min_stock": "20"},
        )
    )
    assert patched["min_stock"] == "20.000"
    alerts, _ = _page(
        client.get(
            _url(project_id, "/alerts"),
            params={"warehouse_id": warehouse_id, "category_id": ctx["category"]["id"]},
        )
    )
    assert len(alerts) == 1
    assert alerts[0]["threshold"] == "20.000"
    assert alerts[0]["shortage"] == "9.000"
    assert alerts[0]["threshold_source"] == "stock"


def test_requisition_decreases_stock(
    client: TestClient, project_id: str, ctx: dict[str, Any]
) -> None:
    warehouse_id = ctx["warehouse"]["id"]
    material_id = ctx["material"]["id"]
    _receipt(client, project_id, warehouse_id, _lines((material_id, "10")), confirm=True)
    requisition = _post(
        client,
        _url(project_id, "/requisitions"),
        {
            "warehouse_id": warehouse_id,
            "date": "2026-01-15",
            "requester": "施工队",
            "department": "工程部",
            "use_location": "三层梁板",
            "purpose": "绑扎钢筋",
            "lines": _lines((material_id, "3")),
        },
    )
    confirmed = _action(
        client, project_id, f"/requisitions/{requisition['id']}/confirm"
    )
    assert confirmed["status"] == "confirmed"
    stock = _stock(client, project_id, material_id, warehouse_id)
    assert stock["quantity"] == "7.000"
    assert stock["cumulative_out"] == "3.000"
    assert len(_movements(client, project_id, document_type="requisition")) == 1


def _return(
    client: TestClient,
    project_id: str,
    requisition_id: str,
    warehouse_id: str,
    lines: list[dict[str, str]],
) -> dict[str, Any]:
    document = _post(
        client,
        _url(project_id, "/returns"),
        {
            "requisition_id": requisition_id,
            "warehouse_id": warehouse_id,
            "date": "2026-01-16",
            "reason": "多余退库",
            "operator": "材料员",
            "lines": lines,
        },
    )
    return _action(client, project_id, f"/returns/{document['id']}/confirm")


def test_return_restores_stock(
    client: TestClient, project_id: str, ctx: dict[str, Any]
) -> None:
    warehouse_id = ctx["warehouse"]["id"]
    material_id = ctx["material"]["id"]
    _receipt(client, project_id, warehouse_id, _lines((material_id, "10")), confirm=True)
    requisition = _post(
        client,
        _url(project_id, "/requisitions"),
        {
            "warehouse_id": warehouse_id,
            "date": "2026-01-15",
            "requester": "施工队",
            "lines": _lines((material_id, "3")),
        },
    )
    _action(client, project_id, f"/requisitions/{requisition['id']}/confirm")
    document = _return(
        client, project_id, requisition["id"], warehouse_id, _lines((material_id, "2"))
    )
    assert document["requisition_id"] == requisition["id"]
    assert document["requisition_code"] == requisition["code"]
    assert document["warehouse_id"] == warehouse_id
    assert document["status"] == "confirmed"
    assert _stock(client, project_id, material_id, warehouse_id)["quantity"] == "9.000"
    assert _data(
        client.get(_url(project_id, f"/requisitions/{requisition['id']}"))
    )["returned_quantity"] == "2.000"
    movements = _movements(client, project_id, document_type="return")
    assert len(movements) == 1
    assert movements[0]["direction"] == "in"
    assert movements[0]["reference_document_id"] == requisition["id"]


def test_movement_completeness(
    client: TestClient, project_id: str, ctx: dict[str, Any]
) -> None:
    warehouse_id = ctx["warehouse"]["id"]
    material_id = ctx["material"]["id"]
    _receipt(client, project_id, warehouse_id, _lines((material_id, "10")), confirm=True)
    _issue(client, project_id, warehouse_id, _lines((material_id, "2")), confirm=True)
    _stocktake(
        client,
        project_id,
        warehouse_id,
        [{"material_id": material_id, "actual_quantity": "9"}],
        submit=True,
        confirm=True,
    )
    movements = _movements(client, project_id)
    assert len(movements) == 3
    for item in movements:
        assert item["material_id"] == material_id
        assert item["material_code"] == ctx["material"]["code"]
        assert item["material_name"] == ctx["material"]["name"]
        assert item["warehouse_code"] == ctx["warehouse"]["code"]
        assert item["warehouse_name"] == ctx["warehouse"]["name"]
        assert item["direction"] in {"in", "out"}
        assert item["quantity"] in {"10.000", "2.000", "1.000"}
        assert Decimal(item["before_quantity"]) + (
            Decimal(item["quantity"])
            if item["direction"] == "in"
            else -Decimal(item["quantity"])
        ) == Decimal(item["after_quantity"])
        assert item["balance_before"] == item["before_quantity"]
        assert item["balance_after"] == item["after_quantity"]
        assert item["document_id"] and item["document_code"] and item["document_type"]
        assert item["date"] and item["operator"]

    filtered = _movements(
        client,
        project_id,
        material_id=material_id,
        warehouse_id=warehouse_id,
        direction="out",
        date_from="2026-01-01",
        date_to="2026-01-31",
    )
    assert len(filtered) == 1
    assert filtered[0]["document_type"] == "issue"


def test_concurrent_code_uniqueness(
    client: TestClient, project_id: str, ctx: dict[str, Any]
) -> None:
    def create(_: int) -> str:
        return _material(
            client,
            project_id,
            ctx["category"]["id"],
            ctx["unit"]["id"],
            name="并发物料",
        )["code"]

    with ThreadPoolExecutor(max_workers=12) as pool:
        codes = list(pool.map(create, range(16)))
    assert len(codes) == 16
    assert len(set(codes)) == 16
    assert all(re.fullmatch(r"MAT-\d{8}-\d{4}", code) for code in codes)


def test_concurrent_stock_operations_no_oversell(
    client: TestClient, project_id: str, ctx: dict[str, Any]
) -> None:
    warehouse_id = ctx["warehouse"]["id"]
    material_id = ctx["material"]["id"]
    _receipt(client, project_id, warehouse_id, _lines((material_id, "10")), confirm=True)
    documents = [
        _issue(client, project_id, warehouse_id, _lines((material_id, "1")))
        for _ in range(20)
    ]

    def confirm(document: dict[str, Any]) -> int:
        return client.post(
            _url(project_id, f"/issues/{document['id']}/confirm")
        ).status_code

    with ThreadPoolExecutor(max_workers=16) as pool:
        statuses = list(pool.map(confirm, documents))
    assert statuses.count(200) == 10
    assert statuses.count(422) == 10
    stock = _stock(client, project_id, material_id, warehouse_id)
    assert stock["quantity"] == "0.000"
    assert stock["available_quantity"] == "0.000"
    assert stock["cumulative_out"] == "10.000"
    assert len(_movements(client, project_id, document_type="issue")) == 10


def test_failed_operation_no_partial_writes(
    client: TestClient, project_id: str, ctx: dict[str, Any]
) -> None:
    warehouse_id = ctx["warehouse"]["id"]
    first = ctx["material"]["id"]
    second = ctx["material2"]["id"]
    _receipt(
        client, project_id, warehouse_id, _lines((first, "5"), (second, "5")), confirm=True
    )
    first_before = _stock(client, project_id, first, warehouse_id)
    second_before = _stock(client, project_id, second, warehouse_id)
    document = _issue(
        client,
        project_id,
        warehouse_id,
        _lines((first, "4"), (second, "6")),
    )
    response = client.post(_url(project_id, f"/issues/{document['id']}/confirm"))
    assert response.status_code == 422, response.text
    assert _stock(client, project_id, first, warehouse_id) == first_before
    assert _stock(client, project_id, second, warehouse_id) == second_before
    assert _movements(client, project_id, document_type="issue") == []

    before_categories, _ = _page(client.get(_url(project_id, "/categories")))
    failed = client.post(
        _url(project_id, "/categories"), json={"code": "CAT-01", "name": "重复且不写入"}
    )
    assert failed.status_code == 409
    after_categories, _ = _page(client.get(_url(project_id, "/categories")))
    assert after_categories == before_categories


def test_disabled_material_rejected_in_new_documents(
    client: TestClient, project_id: str, ctx: dict[str, Any]
) -> None:
    warehouse_id = ctx["warehouse"]["id"]
    material_id = ctx["material"]["id"]
    _receipt(client, project_id, warehouse_id, _lines((material_id, "10")), confirm=True)
    _action(client, project_id, f"/materials/{material_id}/disable")
    before = _stock(client, project_id, material_id, warehouse_id)

    receipt_payload = {
        "warehouse_id": warehouse_id,
        "date": "2026-01-20",
        "lines": _lines((material_id, "1")),
    }
    issue_payload = dict(receipt_payload)
    requisition_payload = dict(receipt_payload)
    assert client.post(
        _url(project_id, "/receipts"), json=receipt_payload
    ).status_code == 422
    assert client.post(_url(project_id, "/issues"), json=issue_payload).status_code == 422
    assert client.post(
        _url(project_id, "/requisitions"), json=requisition_payload
    ).status_code == 422
    assert _stock(client, project_id, material_id, warehouse_id) == before


def test_same_warehouse_transfer_rejected(
    client: TestClient, project_id: str, ctx: dict[str, Any]
) -> None:
    warehouse_id = ctx["warehouse"]["id"]
    response = client.post(
        _url(project_id, "/transfers"),
        json={
            "from_warehouse_id": warehouse_id,
            "to_warehouse_id": warehouse_id,
            "date": "2026-01-12",
            "lines": _lines((ctx["material"]["id"], "1")),
        },
    )
    assert response.status_code == 422, response.text
    transfers, _ = _page(client.get(_url(project_id, "/transfers")))
    assert transfers == []


def test_delete_guards(
    client: TestClient, project_id: str, ctx: dict[str, Any]
) -> None:
    warehouse_id = ctx["warehouse"]["id"]
    material_id = ctx["material"]["id"]
    child = _category(client, project_id, "CAT-CHILD", "子分类", ctx["category"]["id"])
    _category(client, project_id, "CAT-GRANDCHILD", "孙分类", child["id"])
    _receipt(client, project_id, warehouse_id, _lines((material_id, "1")), confirm=True)

    assert client.delete(
        _url(project_id, f"/categories/{ctx['category']['id']}")
    ).status_code == 409
    assert client.delete(_url(project_id, f"/categories/{child['id']}")).status_code == 409
    assert client.delete(_url(project_id, f"/units/{ctx['unit']['id']}")).status_code == 409
    assert client.delete(_url(project_id, f"/materials/{material_id}")).status_code == 409
    assert client.delete(_url(project_id, f"/warehouses/{warehouse_id}")).status_code == 409


def test_receipt_reverse_compensates_and_is_idempotent(
    client: TestClient, project_id: str, ctx: dict[str, Any]
) -> None:
    warehouse_id = ctx["warehouse"]["id"]
    material_id = ctx["material"]["id"]
    receipt = _receipt(
        client, project_id, warehouse_id, _lines((material_id, "8")), confirm=True
    )
    reversed_doc = _action(client, project_id, f"/receipts/{receipt['id']}/reverse")
    assert reversed_doc["reversal_code"] and reversed_doc["reversed_at"]
    stock = _stock(client, project_id, material_id, warehouse_id)
    assert stock["quantity"] == "0.000"
    assert stock["cumulative_in"] == "8.000"
    assert stock["cumulative_out"] == "8.000"
    movements = _movements(client, project_id)
    assert len(movements) == 2
    assert {item["document_type"] for item in movements} == {"receipt", "receipt_reverse"}
    reverse_movement = next(
        item for item in movements if item["document_type"] == "receipt_reverse"
    )
    assert reverse_movement["reference_document_id"] == receipt["id"]

    again = _action(client, project_id, f"/receipts/{receipt['id']}/reverse")
    assert again["reversed_at"] == reversed_doc["reversed_at"]
    assert _stock(client, project_id, material_id, warehouse_id) == stock
    assert len(_movements(client, project_id)) == 2


def test_requisition_summary_backend_totals(
    client: TestClient, project_id: str, ctx: dict[str, Any]
) -> None:
    warehouse_id = ctx["warehouse"]["id"]
    material_id = ctx["material"]["id"]
    _receipt(client, project_id, warehouse_id, _lines((material_id, "10")), confirm=True)
    payload = {
        "warehouse_id": warehouse_id,
        "date": "2026-01-18",
        "requester": "施工队",
        "lines": _lines((material_id, "4")),
    }
    confirmed = _post(client, _url(project_id, "/requisitions"), payload)
    _action(client, project_id, f"/requisitions/{confirmed['id']}/confirm")
    _post(
        client,
        _url(project_id, "/requisitions"),
        {**payload, "lines": _lines((material_id, "2"))},
    )

    summary = _data(client.get(_url(project_id, "/requisitions/summary")))
    assert summary["requisition_count"] == 2
    assert summary["confirmed_count"] == 1
    assert summary["draft_count"] == 1
    assert summary["total_quantity"] == "4.000"
    assert len(summary["materials"]) == 1
    row = summary["materials"][0]
    assert row["material_id"] == material_id
    assert row["quantity"] == "4.000"
    assert row["confirmed_quantity"] == "4.000"
    assert row["draft_quantity"] == "2.000"


def test_pagination_and_overview(
    client: TestClient, project_id: str, ctx: dict[str, Any]
) -> None:
    _category(client, project_id, "CAT-02", "第二类")
    _category(client, project_id, "CAT-03", "第三类")
    first, page1 = _page(client.get(_url(project_id, "/categories"), params={"limit": 2}))
    second, page2 = _page(
        client.get(_url(project_id, "/categories"), params={"limit": 2, "page": 2})
    )
    assert len(first) == 2
    assert len(second) == 1
    assert page1["total"] == 3
    assert page1["has_more"] is True
    assert page1["next_cursor"] == "2"
    assert page2["page"] == 2

    cursor_items, _ = _page(
        client.get(
            _url(project_id, "/categories"),
            params={"limit": 2, "cursor": page1["next_cursor"]},
        )
    )
    assert [item["id"] for item in cursor_items] == [item["id"] for item in second]

    overview = _data(client.get(_url(project_id, "/overview")))
    assert overview["project_id"] == project_id
    assert overview["category_count"] == 3
    assert overview["unit_count"] == 1
    assert overview["material_count"] == 2
    assert overview["warehouse_count"] == 2
    assert overview["total_quantity"] == "0.000"
