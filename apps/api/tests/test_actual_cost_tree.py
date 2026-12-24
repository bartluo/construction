"""P1-INTEGRATION-023：WBS 项目实际成本综合树专项测试。

全部通过真实 FastAPI TestClient + InMemory Repository 验证：材料成本走 018/019 的
真实归集与冲正链路（采购 → 入库 → 出库 → 施工日志 → 使用-出库关联 → 来源分配 →
归集 → 冲正），人工费走 021 的真实分摊链路，综合树只读查询。
"""

from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app
from app.modules.wbs_tree import REASON_TREE_CYCLE

BASE = "/api/v1/projects"
LOG_BASE = "/api/v1/site-logs"
UNIT_NAME = "吨"


@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    get_settings.cache_clear()
    with TestClient(create_app()) as test_client:
        yield test_client
    get_settings.cache_clear()


def _data(response: Any, status_code: int = 200) -> Any:
    assert response.status_code == status_code, response.text
    return response.json()["data"]


def _error(response: Any, status_code: int) -> str:
    assert response.status_code == status_code, response.text
    return str(response.json()["error"]["message"])


def _purl(project_id: str, suffix: str) -> str:
    return f"{BASE}/{project_id}/procurement{suffix}"


def _murl(project_id: str, suffix: str) -> str:
    return f"{BASE}/{project_id}/materials{suffix}"


def _turl(project_id: str, suffix: str) -> str:
    return f"{BASE}/{project_id}/material-trace{suffix}"


def _curl(project_id: str, suffix: str) -> str:
    return f"{BASE}/{project_id}/material-costs{suffix}"


def _aurl(project_id: str, suffix: str) -> str:
    return f"{BASE}/{project_id}/inventory-allocations{suffix}"


def _actual(project_id: str) -> str:
    return f"{BASE}/{project_id}/actual-costs/wbs-tree"


# ---------------------------------------------------------------------------
# 真实数据构造：WBS、材料链路、人工费分摊
# ---------------------------------------------------------------------------


def _project(client: TestClient) -> str:
    token = uuid4().hex[:8]
    return str(
        _data(client.post(BASE, json={"code": f"P-AC-{token}", "name": f"综合成本{token}"}), 201)[
            "id"
        ]
    )


def _task(
    client: TestClient, project_id: str, code: str, name: str, parent_id: str | None = None
) -> dict[str, Any]:
    payload: dict[str, Any] = {"code": code, "name": name, "status": "in_progress"}
    if parent_id is not None:
        payload["parent_id"] = parent_id
    return dict(_data(client.post(f"{BASE}/{project_id}/wbs", json=payload), 201))


def _labor_context(client: TestClient, amount: str = "100000.00") -> dict[str, Any]:
    project_id = _project(client)
    subject = _data(
        client.post(
            f"{BASE}/{project_id}/cost/subjects",
            json={"code": "01", "name": "人工费", "subject_type": "labor"},
        ),
        201,
    )
    expense = _data(
        client.post(
            f"{BASE}/{project_id}/cost/expenses",
            json={
                "subject_id": subject["id"],
                "name": "人工费-李四-2026-03 工资",
                "amount": amount,
                "spent_on": "2026-03-31",
            },
        ),
        201,
    )
    expense = _data(client.post(f"{BASE}/{project_id}/cost/expenses/{expense['id']}/confirm"))
    return {"project": project_id, "subject": subject, "expense": dict(expense)}


def _alloc(client: TestClient, ctx: dict[str, Any], task_id: str, amount: str) -> dict[str, Any]:
    return dict(
        _data(
            client.post(
                f"{BASE}/{ctx['project']}/labor-cost-allocations/records",
                json={
                    "expense_id": ctx["expense"]["id"],
                    "wbs_task_id": task_id,
                    "amount": amount,
                    "request_id": uuid4().hex,
                    "note": "综合成本树测试",
                },
            ),
            201,
        )
    )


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
    return {"material": material, "warehouse": warehouse}


def _receipt(
    client: TestClient, project_id: str, warehouse_id: str, material_id: str, quantity: str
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
    return dict(_data(client.post(_murl(project_id, f"/receipts/{document['id']}/confirm"))))


def _receipt_movement(client: TestClient, project_id: str, receipt_id: str) -> dict[str, Any]:
    return dict(
        _data(
            client.get(
                _murl(project_id, "/movements"),
                params={"document_type": "receipt", "document_id": receipt_id},
            )
        )[0]
    )


def _procurement_chain(
    client: TestClient, project_id: str, *, quantity: str, unit_price: str
) -> dict[str, Any]:
    """真实采购链路（与 P1-INTEGRATION-018 专项测试一致的已验证调用序列）。"""
    token = uuid4().hex[:6]
    supplier = _data(
        client.post(
            _purl(project_id, "/suppliers"),
            json={"name": f"华东钢材-{token}", "credit_code": f"9131{token.upper()}0000"},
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
) -> None:
    _data(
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


def _material_chain(
    client: TestClient,
    project_id: str,
    *,
    task_id: str | None,
    received: str = "10",
    unit_price: str = "100",
    date: str = "2026-02-10",
    with_procurement: bool = True,
) -> dict[str, Any]:
    """建立一条完整材料链路并返回归集所需的显式 ID；``task_id=None`` 表示无 WBS 任务。"""
    setup = _materials(client, project_id)
    material_id = setup["material"]["id"]
    warehouse_id = setup["warehouse"]["id"]
    receipt = _receipt(client, project_id, warehouse_id, material_id, received)
    inbound = _receipt_movement(client, project_id, receipt["id"])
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
                "lines": [{"material_id": material_id, "quantity": received}],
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
    if task_id is not None:
        _data(
            client.post(
                f"{LOG_BASE}/{project_id}/logs/{log['id']}/wbs-tasks",
                json={"task_ids": [task_id]},
            )
        )
    detail = _data(
        client.put(
            f"{LOG_BASE}/{project_id}/logs/{log['id']}/material-records",
            json=[
                {
                    "material_id": material_id,
                    "material_name": "钢筋",
                    "specification": "HRB400",
                    "used_quantity": received,
                    "unit": UNIT_NAME,
                    "usage_location": "A区",
                    "wbs_task_id": task_id,
                }
            ],
        )
    )
    usage_id = str(detail["material_records"][0]["id"])
    _data(
        client.post(
            _turl(project_id, "/links"),
            json={
                "site_log_id": log["id"],
                "usage_record_id": usage_id,
                "movement_id": movement["id"],
            },
        ),
        201,
    )
    _data(
        client.post(
            _aurl(project_id, "/allocations"),
            json={
                "outbound_movement_id": movement["id"],
                "inbound_movement_id": inbound["id"],
                "allocated_quantity": received,
            },
        ),
        201,
    )
    trace = _data(
        client.get(_turl(project_id, f"/site-logs/{log['id']}/usages/{usage_id}"))
    )
    source = next(item for item in trace["links"] if item["movement_id"] == movement["id"])
    return {
        "site_log_id": str(log["id"]),
        "usage_id": usage_id,
        "movement_id": str(movement["id"]),
        "allocation_id": str(source["sources"][0]["allocation_id"]),
        "order": chain.get("order"),
    }


def _material_allocate(client: TestClient, project_id: str, chain: dict[str, Any]) -> Any:
    return client.post(
        _curl(project_id, "/allocations"),
        json={
            "site_log_id": chain["site_log_id"],
            "usage_record_id": chain["usage_id"],
            "movement_id": chain["movement_id"],
            "allocation_id": chain["allocation_id"],
            "request_id": uuid4().hex,
        },
    )


def _material_record(client: TestClient, project_id: str, chain: dict[str, Any]) -> dict[str, Any]:
    record = dict(_data(_material_allocate(client, project_id, chain), 201)["record"])
    return record


def _reverse_material(
    client: TestClient, project_id: str, record_id: str, quantity: str
) -> dict[str, Any]:
    return dict(
        _data(
            client.post(
                _curl(project_id, "/reversals"),
                json={
                    "original_allocation_id": record_id,
                    "request_id": uuid4().hex,
                    "quantity": quantity,
                    "reason": "现场退回",
                },
            ),
            201,
        )["record"]
    )


def _tree(client: TestClient, project_id: str) -> dict[str, Any]:
    return dict(_data(client.get(_actual(project_id))))


def _node(tree: dict[str, Any], task_id: str) -> dict[str, Any]:
    return next(item for item in tree["nodes"] if item["wbs_task_id"] == task_id)


def _amount(value: str | Decimal) -> Decimal:
    return Decimal(str(value))


# ==================== 1. 只有材料成本的项目 ====================


def test_material_only_project(client: TestClient) -> None:
    project = _project(client)
    task = _task(client, project, "1", "基础工程")
    chain = _material_chain(client, project, task_id=task["id"])
    _material_record(client, project, chain)

    tree = _tree(client, project)
    assert _amount(tree["project_material_cost"]) == Decimal("1000.00")
    assert _amount(tree["project_labor_cost"]) == Decimal("0.00")
    assert _amount(tree["project_actual_cost"]) == Decimal("1000.00")
    node = _node(tree, task["id"])
    assert _amount(node["direct_material_cost"]) == Decimal("1000.00")
    assert _amount(node["direct_labor_cost"]) == Decimal("0.00")
    assert _amount(node["total_actual_cost"]) == Decimal("1000.00")
    assert node["direct_material_count"] == 1
    assert node["direct_labor_count"] == 0


# ==================== 2. 只有人工费成本的项目 ====================


def test_labor_only_project(client: TestClient) -> None:
    ctx = _labor_context(client)
    task = _task(client, ctx["project"], "1", "主体结构")
    _alloc(client, ctx, task["id"], "1200.50")

    tree = _tree(client, ctx["project"])
    assert _amount(tree["project_material_cost"]) == Decimal("0.00")
    assert _amount(tree["project_labor_cost"]) == Decimal("1200.50")
    assert _amount(tree["project_actual_cost"]) == Decimal("1200.50")
    node = _node(tree, task["id"])
    assert _amount(node["direct_labor_cost"]) == Decimal("1200.50")
    assert _amount(node["direct_material_cost"]) == Decimal("0.00")


# ==================== 3. 同一任务同时存在材料费与人工费 ====================


def test_same_task_has_material_and_labor(client: TestClient) -> None:
    ctx = _labor_context(client)
    task = _task(client, ctx["project"], "1", "屋面工程")
    chain = _material_chain(client, ctx["project"], task_id=task["id"], unit_price="80")
    _material_record(client, ctx["project"], chain)
    _alloc(client, ctx, task["id"], "333.33")

    tree = _tree(client, ctx["project"])
    node = _node(tree, task["id"])
    assert _amount(node["direct_material_cost"]) == Decimal("800.00")
    assert _amount(node["direct_labor_cost"]) == Decimal("333.33")
    assert _amount(node["direct_actual_cost"]) == Decimal("1133.33")
    assert _amount(node["total_actual_cost"]) == Decimal("1133.33")
    assert node["direct_material_count"] == 1
    assert node["direct_labor_count"] == 1
    assert _amount(tree["project_actual_cost"]) == Decimal("1133.33")


# ==================== 4-6. 多层向上汇总 ====================


def test_multi_level_material_rolls_up(client: TestClient) -> None:
    project = _project(client)
    parent = _task(client, project, "1", "地基")
    mid = _task(client, project, "1.1", "桩基", parent["id"])
    leaf = _task(client, project, "1.1.1", "灌注桩", mid["id"])
    for task, price in ((parent, "10"), (leaf, "20")):
        chain = _material_chain(
            client, project, task_id=task["id"], received="10", unit_price=price
        )
        _material_record(client, project, chain)

    tree = _tree(client, project)
    assert _amount(_node(tree, leaf["id"])["total_material_cost"]) == Decimal("200.00")
    mid_node = _node(tree, mid["id"])
    assert _amount(mid_node["direct_material_cost"]) == Decimal("0.00")
    assert _amount(mid_node["descendant_material_cost"]) == Decimal("200.00")
    assert _amount(mid_node["total_material_cost"]) == Decimal("200.00")
    parent_node = _node(tree, parent["id"])
    assert _amount(parent_node["direct_material_cost"]) == Decimal("100.00")
    assert _amount(parent_node["descendant_material_cost"]) == Decimal("200.00")
    assert _amount(parent_node["total_material_cost"]) == Decimal("300.00")
    assert _amount(tree["project_material_cost"]) == Decimal("300.00")


def test_multi_level_labor_rolls_up(client: TestClient) -> None:
    ctx = _labor_context(client)
    parent = _task(client, ctx["project"], "1", "结构")
    mid = _task(client, ctx["project"], "1.1", "梁板", parent["id"])
    leaf = _task(client, ctx["project"], "1.1.1", "楼板", mid["id"])
    _alloc(client, ctx, parent["id"], "100.00")
    _alloc(client, ctx, mid["id"], "200.00")
    _alloc(client, ctx, leaf["id"], "300.00")

    tree = _tree(client, ctx["project"])
    parent_node = _node(tree, parent["id"])
    assert _amount(parent_node["direct_labor_cost"]) == Decimal("100.00")
    assert _amount(parent_node["descendant_labor_cost"]) == Decimal("500.00")
    assert _amount(parent_node["total_labor_cost"]) == Decimal("600.00")
    assert parent_node["total_labor_count"] == 3
    assert _amount(tree["project_labor_cost"]) == Decimal("600.00")


def test_multi_level_actual_cost_rolls_up(client: TestClient) -> None:
    ctx = _labor_context(client)
    parent = _task(client, ctx["project"], "1", "装饰")
    child = _task(client, ctx["project"], "1.1", "涂料", parent["id"])
    chain = _material_chain(client, ctx["project"], task_id=child["id"], unit_price="50")
    _material_record(client, ctx["project"], chain)
    _alloc(client, ctx, parent["id"], "70.00")
    _alloc(client, ctx, child["id"], "30.00")

    tree = _tree(client, ctx["project"])
    node = _node(tree, parent["id"])
    assert _amount(node["direct_actual_cost"]) == Decimal("70.00")
    assert _amount(node["descendant_actual_cost"]) == Decimal("530.00")
    assert _amount(node["total_actual_cost"]) == Decimal("600.00")
    assert _amount(tree["project_actual_cost"]) == Decimal("600.00")


# ==================== 7-9. 父任务无直接成本 / 叶子 / 无成本任务 ====================


def test_parent_without_direct_but_has_descendant(client: TestClient) -> None:
    ctx = _labor_context(client)
    parent = _task(client, ctx["project"], "1", "总包")
    child = _task(client, ctx["project"], "1.1", "分包", parent["id"])
    _alloc(client, ctx, child["id"], "450.00")
    node = _node(_tree(client, ctx["project"]), parent["id"])
    assert _amount(node["direct_actual_cost"]) == Decimal("0.00")
    assert _amount(node["descendant_actual_cost"]) == Decimal("450.00")
    assert _amount(node["total_actual_cost"]) == Decimal("450.00")


def test_leaf_descendant_is_zero(client: TestClient) -> None:
    ctx = _labor_context(client)
    leaf = _task(client, ctx["project"], "1", "独立任务")
    _alloc(client, ctx, leaf["id"], "10.00")
    node = _node(_tree(client, ctx["project"]), leaf["id"])
    assert _amount(node["descendant_actual_cost"]) == Decimal("0.00")
    assert _amount(node["descendant_material_cost"]) == Decimal("0.00")
    assert _amount(node["descendant_labor_cost"]) == Decimal("0.00")
    assert _amount(node["total_actual_cost"]) == Decimal("10.00")


def test_task_without_cost_returns_zero(client: TestClient) -> None:
    ctx = _labor_context(client)
    _task(client, ctx["project"], "1", "有成本")
    empty = _task(client, ctx["project"], "2", "无成本")
    node = _node(_tree(client, ctx["project"]), empty["id"])
    assert _amount(node["direct_actual_cost"]) == Decimal("0.00")
    assert _amount(node["total_actual_cost"]) == Decimal("0.00")
    assert node["total_material_count"] == 0
    assert node["total_labor_count"] == 0
    assert node["material_lines"] == []
    assert node["labor_lines"] == []


# ==================== 10. 材料冲正后按净额 ====================


def test_material_reversal_uses_net_amount(client: TestClient) -> None:
    project = _project(client)
    task = _task(client, project, "1", "钢筋工程")
    chain = _material_chain(client, project, task_id=task["id"], unit_price="100")
    record = _material_record(client, project, chain)
    assert _amount(record["amount"]) == Decimal("1000.00")
    reversal = _reverse_material(client, project, str(record["id"]), "4")
    assert _amount(reversal["amount"]) == Decimal("400.00")

    tree = _tree(client, project)
    node = _node(tree, task["id"])
    assert _amount(node["direct_material_cost"]) == Decimal("600.00")
    assert _amount(tree["project_material_cost"]) == Decimal("600.00")
    assert _amount(tree["material_reversed_amount"]) == Decimal("400.00")
    assert tree["material_reversal_count"] == 1
    line = node["material_lines"][0]
    assert _amount(line["amount"]) == Decimal("1000.00")
    assert _amount(line["reversed_amount"]) == Decimal("400.00")
    assert _amount(line["net_amount"]) == Decimal("600.00")


# ==================== 11-12. 无 WBS 任务的材料成本 ====================


def test_unassigned_material_kept_in_project_total(client: TestClient) -> None:
    project = _project(client)
    task = _task(client, project, "1", "A 区")
    assigned = _material_chain(client, project, task_id=task["id"], unit_price="100")
    _material_record(client, project, assigned)
    unassigned = _material_chain(
        client, project, task_id=None, unit_price="250", date="2026-02-12"
    )
    _material_record(client, project, unassigned)

    tree = _tree(client, project)
    assert _amount(tree["project_material_cost"]) == Decimal("3500.00")
    assert _amount(tree["wbs_allocated_material_cost"]) == Decimal("1000.00")
    assert _amount(tree["wbs_unallocated_material_cost"]) == Decimal("2500.00")
    assert tree["wbs_unallocated_material_count"] == 1
    assert _amount(tree["project_actual_cost"]) == Decimal("3500.00")


def test_unassigned_material_not_in_any_node(client: TestClient) -> None:
    project = _project(client)
    task = _task(client, project, "1", "B 区")
    unassigned = _material_chain(client, project, task_id=None, unit_price="300")
    _material_record(client, project, unassigned)

    tree = _tree(client, project)
    node = _node(tree, task["id"])
    assert _amount(node["total_material_cost"]) == Decimal("0.00")
    assert node["material_lines"] == []
    assert _amount(tree["wbs_unallocated_material_cost"]) == Decimal("3000.00")
    assert _amount(tree["project_material_cost"]) == Decimal("3000.00")
    assert sum((_amount(item["total_material_cost"]) for item in tree["nodes"]), Decimal()) == (
        Decimal("0.00")
    )


# ==================== 13. 来源不可核实不虚构金额 ====================


def test_unverifiable_material_not_fabricated(client: TestClient) -> None:
    project = _project(client)
    task = _task(client, project, "1", "C 区")
    chain = _material_chain(client, project, task_id=task["id"], with_procurement=False)
    preview_path = (
        f"{_curl(project, '/previews')}/{chain['site_log_id']}/usages/{chain['usage_id']}"
    )
    preview = _data(client.get(preview_path))
    assert preview["amount_status"] == "amount_unverifiable"
    assert preview["preview_amount"] is None
    response = _material_allocate(client, project, chain)
    assert response.status_code in (400, 422), response.text
    assert _data(client.get(_curl(project, "/allocations"))) == []

    tree = _tree(client, project)
    node = _node(tree, task["id"])
    assert _amount(node["direct_material_cost"]) == Decimal("0.00")
    assert _amount(tree["project_material_cost"]) == Decimal("0.00")
    assert tree["material_allocation_count"] == 0


# ==================== 14. source_changed 人工费不计入 ====================


def test_source_changed_labor_excluded(client: TestClient) -> None:
    ctx = _labor_context(client)
    task = _task(client, ctx["project"], "1", "D 区")
    other = _task(client, ctx["project"], "2", "D 区-有效")
    _alloc(client, ctx, task["id"], "900.00")
    _alloc(client, ctx, other["id"], "150.00")
    _data(
        client.post(
            f"{BASE}/{ctx['project']}/cost/expenses/{ctx['expense']['id']}/corrections",
            json={"corrected_amount": "95000.00", "reason": "更正工资金额"},
        )
    )
    tree = _tree(client, ctx["project"])
    node = _node(tree, task["id"])
    # FIX-01：来源已变更记录保留在节点直接明细中，标记 source_changed 且不计入成本
    assert node["direct_labor_cost"] == "0.00"
    assert node["total_labor_cost"] == "0.00"
    assert node["total_actual_cost"] == "0.00"
    assert len(node["labor_lines"]) == 1
    line = node["labor_lines"][0]
    assert line["status"] == "source_changed"
    assert line["counted"] is False
    assert line["source_changed_reason"]
    assert _amount(line["amount"]) == Decimal("900.00")
    assert node["source_changed_labor_count"] == 1
    assert _amount(node["source_changed_labor_amount"]) == Decimal("900.00")
    # 节点级来源变更不计入有效分摊记录数
    assert node["direct_labor_count"] == 0
    assert node["total_labor_count"] == 0
    assert _amount(tree["project_labor_cost"]) == Decimal("0.00")
    assert tree["source_changed_labor_count"] == 2
    assert _amount(tree["source_changed_labor_amount"]) == Decimal("1050.00")
    assert _amount(tree["project_actual_cost"]) == Decimal("0.00")


def test_labor_unassigned_task_not_in_any_node(client: TestClient) -> None:
    """有效人工费关联不属于本项目的任务 ID：不进入节点、不分配根任务、不丢弃。"""
    ctx = _labor_context(client)
    task = _task(client, ctx["project"], "1", "G 区")
    assigned = _alloc(client, ctx, task["id"], "100.00")
    foreign = _task(client, _project(client), "1", "外部任务")
    service = client.app.state.actual_cost_service
    original = service._labor
    records = original.list_records(ctx["project"])
    service._labor = _ForeignLaborSource(records, foreign["id"], {assigned["record"]["id"]})
    try:
        tree = _tree(client, ctx["project"])
    finally:
        service._labor = original
    node = _node(tree, task["id"])
    assert _amount(node["total_labor_cost"]) == Decimal("0.00")
    assert node["labor_lines"] == []
    assert {item["wbs_task_id"] for item in tree["nodes"]} == {task["id"]}
    assert _amount(tree["wbs_allocated_labor_cost"]) == Decimal("0.00")
    assert _amount(tree["wbs_unallocated_labor_cost"]) == Decimal("100.00")
    assert tree["wbs_unallocated_labor_count"] == 1
    assert _amount(tree["project_labor_cost"]) == Decimal("100.00")
    assert _amount(tree["project_actual_cost"]) == Decimal("100.00")
    assert _amount(tree["project_labor_cost"]) == (
        _amount(tree["wbs_allocated_labor_cost"])
        + _amount(tree["wbs_unallocated_labor_cost"])
    )
    assert assigned["record"]["wbs_task_id"] == task["id"]


class _ForeignLaborSource:
    """测试替身：把指定分摊记录的任务 ID 替换为不属于本项目的任务。"""

    def __init__(self, records: list[Any], foreign_task_id: str, targets: set[str]) -> None:
        self._records = records
        self._foreign = foreign_task_id
        self._targets = targets

    def list_records(
        self, project_id: str, *, expense_id: str | None = None, wbs_task_id: str | None = None
    ) -> list[Any]:
        items = [item for item in self._records if item.project_id == project_id]
        if expense_id is not None:
            items = [item for item in items if item.expense_id == expense_id]
        if wbs_task_id is not None:
            items = [item for item in items if item.wbs_task_id == wbs_task_id]
        return [
            item.model_copy(update={"wbs_task_id": self._foreign})
            if item.id in self._targets
            else item
            for item in items
        ]


def test_mixed_assigned_unassigned_changed_labor(client: TestClient) -> None:
    """已分配、未分配与来源已变更人工费并存时各项金额核对（FIX-01）。"""
    ctx = _labor_context(client)
    task = _task(client, ctx["project"], "1", "H 区")
    _alloc(client, ctx, task["id"], "120.00")
    unassigned = _alloc(client, ctx, task["id"], "300.00")
    service = client.app.state.actual_cost_service
    original = service._labor
    records = original.list_records(ctx["project"])
    service._labor = _ForeignLaborSource(
        records, "not-a-project-task", {unassigned["record"]["id"]}
    )
    try:
        tree = _tree(client, ctx["project"])
    finally:
        service._labor = original
    node = _node(tree, task["id"])
    assert _amount(node["direct_labor_cost"]) == Decimal("120.00")
    assert _amount(node["total_labor_cost"]) == Decimal("120.00")
    assert _amount(tree["wbs_allocated_labor_cost"]) == Decimal("120.00")
    assert _amount(tree["wbs_unallocated_labor_cost"]) == Decimal("300.00")
    assert tree["wbs_unallocated_labor_count"] == 1
    assert _amount(tree["project_labor_cost"]) == Decimal("420.00")
    assert _amount(tree["project_actual_cost"]) == Decimal("420.00")

    _data(
        client.post(
            f"{BASE}/{ctx['project']}/cost/expenses/{ctx['expense']['id']}/corrections",
            json={"corrected_amount": "88000.00", "reason": "更正工资金额"},
        )
    )
    tree = _tree(client, ctx["project"])
    assert _amount(tree["project_labor_cost"]) == Decimal("0.00")
    assert _amount(tree["wbs_allocated_labor_cost"]) == Decimal("0.00")
    assert _amount(tree["wbs_unallocated_labor_cost"]) == Decimal("0.00")
    assert tree["wbs_unallocated_labor_count"] == 0
    assert _amount(tree["project_actual_cost"]) == Decimal("0.00")
    assert tree["source_changed_labor_count"] == 2
    assert _amount(tree["source_changed_labor_amount"]) == Decimal("420.00")
    changed_node = _node(tree, task["id"])
    assert changed_node["source_changed_labor_count"] == 2
    assert _amount(changed_node["source_changed_labor_amount"]) == Decimal("420.00")
    assert all(line["counted"] is False for line in changed_node["labor_lines"])
    assert _amount(changed_node["direct_labor_cost"]) == Decimal("0.00")
    assert _amount(changed_node["total_actual_cost"]) == Decimal("0.00")


# ==================== 15. 项目总额与净额一致 ====================


def test_project_total_matches_net_amounts(client: TestClient) -> None:
    ctx = _labor_context(client)
    task = _task(client, ctx["project"], "1", "E 区")
    chain = _material_chain(client, ctx["project"], task_id=task["id"], unit_price="100")
    record = _material_record(client, ctx["project"], chain)
    _reverse_material(client, ctx["project"], str(record["id"]), "2.5")
    _alloc(client, ctx, task["id"], "123.45")

    tree = _tree(client, ctx["project"])
    records = _data(client.get(_curl(ctx["project"], "/allocations")))
    material_net = sum((_amount(item["amount"]) for item in records), Decimal())
    assert _amount(tree["project_material_cost"]) == Decimal("750.00")
    assert _amount(tree["project_material_cost"]) == (
        Decimal("1000.00") - _amount(tree["material_reversed_amount"])
    )
    assert material_net == Decimal("1000.00")
    assert _amount(tree["project_actual_cost"]) == (
        _amount(tree["project_material_cost"]) + _amount(tree["project_labor_cost"])
    )
    assert _amount(tree["project_actual_cost"]) == Decimal("873.45")


# ==================== 16. 项目总额不因树形重复汇总 ====================


def test_project_total_not_double_counted(client: TestClient) -> None:
    ctx = _labor_context(client)
    root = _task(client, ctx["project"], "1", "根")
    mid = _task(client, ctx["project"], "1.1", "中间", root["id"])
    leaf = _task(client, ctx["project"], "1.1.1", "叶", mid["id"])
    _alloc(client, ctx, leaf["id"], "100.00")
    tree = _tree(client, ctx["project"])
    node_sum = sum((_amount(item["total_actual_cost"]) for item in tree["nodes"]), Decimal())
    assert node_sum == Decimal("300.00")
    assert _amount(tree["project_actual_cost"]) == Decimal("100.00")


# ==================== 17. 跨项目隔离 ====================


def test_cross_project_isolation(client: TestClient) -> None:
    first = _labor_context(client)
    second = _labor_context(client)
    task_a = _task(client, first["project"], "1", "项目 A 任务")
    task_b = _task(client, second["project"], "1", "项目 B 任务")
    _alloc(client, first, task_a["id"], "111.00")
    _alloc(client, second, task_b["id"], "222.00")
    chain = _material_chain(client, first["project"], task_id=task_a["id"])
    _material_record(client, first["project"], chain)

    tree_a = _tree(client, first["project"])
    tree_b = _tree(client, second["project"])
    assert _amount(tree_a["project_labor_cost"]) == Decimal("111.00")
    assert _amount(tree_b["project_labor_cost"]) == Decimal("222.00")
    assert _amount(tree_a["project_material_cost"]) == Decimal("1000.00")
    assert _amount(tree_b["project_material_cost"]) == Decimal("0.00")
    assert {item["wbs_task_id"] for item in tree_b["nodes"]} == {task_b["id"]}


# ==================== 18-19. 循环层级与悬空父 ID ====================


class _CyclicTaskRepository:
    """测试替身：在受控任务数据上覆盖 parent_id，用于构造正常 API 无法写入的异常层级。"""

    def __init__(self, original: Any, overrides: dict[str, str | None]) -> None:
        self._original = original
        self._overrides = overrides

    def list_tasks(self, project_id: str, parent_id: str | None = None) -> Any:
        tasks = self._original.list_tasks(project_id)
        if parent_id is not None:
            return [task for task in tasks if task.parent_id == parent_id]
        return [
            task.model_copy(update={"parent_id": self._overrides[task.id]})
            if task.id in self._overrides
            else task
            for task in tasks
        ]

    def __getattr__(self, name: str) -> Any:
        return getattr(self._original, name)


def _assert_cycle_rejected(
    client: TestClient, project_id: str, overrides: dict[str, str | None]
) -> None:
    service = client.app.state.actual_cost_service
    original = service._wbs
    service._wbs = _CyclicTaskRepository(original, overrides)
    try:
        response = client.get(_actual(project_id))
    finally:
        service._wbs = original
    assert response.status_code == 422, response.text
    assert REASON_TREE_CYCLE in _error(response, 422)
    assert _tree(client, project_id)["project_id"] == project_id


@pytest.mark.parametrize("shape", ["self", "two", "three", "root_plus_cycle"])
def test_cycle_rejected(client: TestClient, shape: str) -> None:
    project = _project(client)
    root = _task(client, project, "1", "根")
    if shape == "self":
        a = _task(client, project, "2", "A")
        overrides = {a["id"]: a["id"]}
    elif shape == "two":
        a = _task(client, project, "2", "A")
        b = _task(client, project, "2.1", "B", a["id"])
        overrides = {a["id"]: b["id"], b["id"]: a["id"]}
    else:
        a = _task(client, project, "2", "A")
        b = _task(client, project, "2.1", "B", a["id"])
        c = _task(client, project, "2.1.1", "C", b["id"])
        overrides = {a["id"]: c["id"], b["id"]: a["id"], c["id"]: b["id"]}
        if shape == "root_plus_cycle":
            overrides[root["id"]] = None
    _assert_cycle_rejected(client, project, overrides)


def test_dangling_parent_treated_as_top_level(client: TestClient) -> None:
    ctx = _labor_context(client)
    task = _task(client, ctx["project"], "1", "悬空父")
    _alloc(client, ctx, task["id"], "88.00")
    service = client.app.state.actual_cost_service
    original = service._wbs
    service._wbs = _CyclicTaskRepository(original, {task["id"]: "not-exist-task"})
    try:
        tree = _tree(client, ctx["project"])
    finally:
        service._wbs = original
    node = _node(tree, task["id"])
    assert node["parent_id"] == "not-exist-task"
    assert _amount(node["total_actual_cost"]) == Decimal("88.00")


def test_cross_project_parent_id_not_mixed(client: TestClient) -> None:
    first = _project(client)
    second = _project(client)
    foreign = _task(client, second, "1", "外部项目任务")
    task = _task(client, first, "2", "本项目任务")
    service = client.app.state.actual_cost_service
    original = service._wbs
    service._wbs = _CyclicTaskRepository(original, {task["id"]: foreign["id"]})
    try:
        tree = _tree(client, first)
    finally:
        service._wbs = original
    node = _node(tree, task["id"])
    assert node["parent_id"] == foreign["id"]
    assert {item["wbs_task_id"] for item in tree["nodes"]} == {task["id"]}
    assert foreign["id"] not in {item["wbs_task_id"] for item in tree["nodes"]}


# ==================== 20. 查询稳定且不产生写入 ====================


def test_repeated_query_stable_and_read_only(client: TestClient) -> None:
    ctx = _labor_context(client)
    task = _task(client, ctx["project"], "1", "F 区")
    chain = _material_chain(client, ctx["project"], task_id=task["id"])
    _material_record(client, ctx["project"], chain)
    _alloc(client, ctx, task["id"], "66.00")
    allocations_before = _data(client.get(_curl(ctx["project"], "/allocations")))
    reversals_before = _data(client.get(_curl(ctx["project"], "/reversals")))
    labor_before = _data(
        client.get(f"{BASE}/{ctx['project']}/labor-cost-allocations/records")
    )
    first = _tree(client, ctx["project"])
    second = _tree(client, ctx["project"])
    assert first == second
    assert _data(client.get(_curl(ctx["project"], "/allocations"))) == allocations_before
    assert _data(client.get(_curl(ctx["project"], "/reversals"))) == reversals_before
    assert (
        _data(client.get(f"{BASE}/{ctx['project']}/labor-cost-allocations/records"))
        == labor_before
    )
    assert client.post(_actual(ctx["project"])).status_code == 405
    assert client.delete(_actual(ctx["project"])).status_code == 405
