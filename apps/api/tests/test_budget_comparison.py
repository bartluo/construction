"""P1-INTEGRATION-024：项目预算与综合实际成本执行对比专项测试。

全部通过真实 FastAPI TestClient + InMemory Repository 验证：预算走成本模块真实预算接口，
实际成本走 023 综合实际成本树（材料归集 / 冲正、人工费分摊 / 来源变更）。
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


def _comparison(project_id: str) -> str:
    return f"{BASE}/{project_id}/actual-costs/budget-comparison"


def _amount(value: Any) -> Decimal:
    return Decimal(str(value))


def _project(client: TestClient) -> str:
    token = uuid4().hex[:8]
    return str(
        _data(client.post(BASE, json={"code": f"P-BC-{token}", "name": f"预算对比{token}"}), 201)[
            "id"
        ]
    )


def _budget(
    client: TestClient,
    project_id: str,
    amount: str,
    *,
    status: str = "approved",
    currency: str = "CNY",
) -> dict[str, Any]:
    token = uuid4().hex[:6]
    return dict(
        _data(
            client.post(
                f"{BASE}/{project_id}/cost/budgets",
                json={
                    "name": f"项目预算-{token}",
                    "code": f"BUD-{token}",
                    "total_amount": amount,
                    "currency": currency,
                    "compiled_on": "2026-01-05",
                    "description": "预算对比测试",
                    "status": status,
                },
            ),
            201,
        )
    )


def _task(client: TestClient, project_id: str, code: str = "1") -> dict[str, Any]:
    return dict(
        _data(
            client.post(
                f"{BASE}/{project_id}/wbs",
                json={"code": code, "name": f"任务 {code}", "status": "in_progress"},
            ),
            201,
        )
    )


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
                    "note": "预算对比测试",
                },
            ),
            201,
        )["record"]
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
    receipt = _data(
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
    receipt = _data(
        client.post(
            _purl(project_id, f"/receipts/{receipt['id']}/acceptance"),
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
        "acceptance_id": receipt["acceptances"][0]["id"],
    }


def _material_chain(
    client: TestClient,
    project_id: str,
    *,
    task_id: str | None,
    received: str = "10",
    unit_price: str = "100",
) -> dict[str, Any]:
    setup = _materials(client, project_id)
    material_id = setup["material"]["id"]
    warehouse_id = setup["warehouse"]["id"]
    receipt = _receipt(client, project_id, warehouse_id, material_id, received)
    inbound = _receipt_movement(client, project_id, receipt["id"])
    chain = _procurement_chain(client, project_id, quantity=received, unit_price=unit_price)
    _data(
        client.post(
            _purl(project_id, "/material-links"),
            json={
                "material_receipt_id": receipt["id"],
                "acceptance_id": chain["acceptance_id"],
                "order_line_id": chain["order_line_id"],
                "material_id": material_id,
                "quantity": received,
            },
        ),
        201,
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
                "log_date": "2026-02-10",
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
    trace = _data(client.get(_turl(project_id, f"/site-logs/{log['id']}/usages/{usage_id}")))
    source = next(item for item in trace["links"] if item["movement_id"] == movement["id"])
    return {
        "site_log_id": str(log["id"]),
        "usage_id": usage_id,
        "movement_id": str(movement["id"]),
        "allocation_id": str(source["sources"][0]["allocation_id"]),
    }


def _material_record(client: TestClient, project_id: str, chain: dict[str, Any]) -> dict[str, Any]:
    return dict(
        _data(
            client.post(
                _curl(project_id, "/allocations"),
                json={
                    "site_log_id": chain["site_log_id"],
                    "usage_record_id": chain["usage_id"],
                    "movement_id": chain["movement_id"],
                    "allocation_id": chain["allocation_id"],
                    "request_id": uuid4().hex,
                },
            ),
            201,
        )["record"]
    )


def _reverse(client: TestClient, project_id: str, record_id: str, quantity: str) -> dict[str, Any]:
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


def _cmp(client: TestClient, project_id: str) -> dict[str, Any]:
    return dict(_data(client.get(_comparison(project_id))))


# ==================== 1. 有预算、无实际成本 ====================


def test_budget_without_actual_cost(client: TestClient) -> None:
    project = _project(client)
    _budget(client, project, "10000.00")
    data = _cmp(client, project)
    assert data["project_id"] == project
    assert data["currency"] == "CNY"
    assert data["budget_status"] == "under_budget"
    assert _amount(data["budget_total"]) == Decimal("10000.00")
    assert data["budget_count"] == 1
    assert _amount(data["actual_cost_total"]) == Decimal("0.00")
    assert _amount(data["material_actual_cost"]) == Decimal("0.00")
    assert _amount(data["labor_actual_cost"]) == Decimal("0.00")
    assert _amount(data["remaining_budget"]) == Decimal("10000.00")
    assert _amount(data["over_budget_amount"]) == Decimal("0.00")
    assert _amount(data["execution_rate"]) == Decimal("0.00")


# ==================== 2. 有预算、有材料实际成本 ====================


def test_budget_with_material_cost(client: TestClient) -> None:
    project = _project(client)
    _budget(client, project, "5000.00")
    task = _task(client, project)
    _material_record(client, project, _material_chain(client, project, task_id=task["id"]))
    data = _cmp(client, project)
    assert _amount(data["material_actual_cost"]) == Decimal("1000.00")
    assert _amount(data["labor_actual_cost"]) == Decimal("0.00")
    assert _amount(data["actual_cost_total"]) == Decimal("1000.00")
    assert _amount(data["remaining_budget"]) == Decimal("4000.00")
    assert _amount(data["execution_rate"]) == Decimal("20.00")
    assert data["budget_status"] == "under_budget"


# ==================== 3. 有预算、有人工费实际成本 ====================


def test_budget_with_labor_cost(client: TestClient) -> None:
    ctx = _labor_context(client)
    _budget(client, ctx["project"], "2000.00")
    task = _task(client, ctx["project"])
    _alloc(client, ctx, task["id"], "1500.00")
    data = _cmp(client, ctx["project"])
    assert _amount(data["labor_actual_cost"]) == Decimal("1500.00")
    assert _amount(data["material_actual_cost"]) == Decimal("0.00")
    assert _amount(data["execution_rate"]) == Decimal("75.00")


# ==================== 4. 材料与人工费同时存在 ====================


def test_budget_with_material_and_labor(client: TestClient) -> None:
    ctx = _labor_context(client)
    _budget(client, ctx["project"], "4000.00")
    task = _task(client, ctx["project"])
    _material_record(
        client, ctx["project"], _material_chain(client, ctx["project"], task_id=task["id"])
    )
    _alloc(client, ctx, task["id"], "1000.00")
    data = _cmp(client, ctx["project"])
    assert _amount(data["material_actual_cost"]) == Decimal("1000.00")
    assert _amount(data["labor_actual_cost"]) == Decimal("1000.00")
    assert _amount(data["actual_cost_total"]) == Decimal("2000.00")
    assert _amount(data["execution_rate"]) == Decimal("50.00")


# ==================== 5-7. 低于 / 等于 / 超过预算 ====================


def test_actual_below_budget(client: TestClient) -> None:
    ctx = _labor_context(client)
    _budget(client, ctx["project"], "1000.00")
    task = _task(client, ctx["project"])
    _alloc(client, ctx, task["id"], "400.00")
    data = _cmp(client, ctx["project"])
    assert data["budget_status"] == "under_budget"
    assert _amount(data["remaining_budget"]) == Decimal("600.00")
    assert _amount(data["over_budget_amount"]) == Decimal("0.00")
    assert _amount(data["execution_rate"]) == Decimal("40.00")


def test_actual_equals_budget(client: TestClient) -> None:
    ctx = _labor_context(client)
    _budget(client, ctx["project"], "800.00")
    task = _task(client, ctx["project"])
    _alloc(client, ctx, task["id"], "800.00")
    data = _cmp(client, ctx["project"])
    assert data["budget_status"] == "on_budget"
    assert _amount(data["remaining_budget"]) == Decimal("0.00")
    assert _amount(data["over_budget_amount"]) == Decimal("0.00")
    assert _amount(data["execution_rate"]) == Decimal("100.00")


def test_actual_over_budget(client: TestClient) -> None:
    ctx = _labor_context(client)
    _budget(client, ctx["project"], "500.00")
    task = _task(client, ctx["project"])
    _alloc(client, ctx, task["id"], "750.25")
    data = _cmp(client, ctx["project"])
    assert data["budget_status"] == "over_budget"
    assert _amount(data["over_budget_amount"]) == Decimal("250.25")
    assert _amount(data["remaining_budget"]) == Decimal("-250.25")
    assert _amount(data["execution_rate"]) == Decimal("150.05")


# ==================== 8-9. 无预算 / 零预算 ====================


def test_no_budget(client: TestClient) -> None:
    ctx = _labor_context(client)
    task = _task(client, ctx["project"])
    _alloc(client, ctx, task["id"], "120.00")
    data = _cmp(client, ctx["project"])
    assert data["budget_status"] == "no_budget"
    assert data["budget_status_label"] == "未编制预算"
    assert data["budget_count"] == 0
    assert _amount(data["budget_total"]) == Decimal("0.00")
    assert data["execution_rate"] is None
    assert data["remaining_budget"] is None
    assert data["over_budget_amount"] is None
    assert _amount(data["actual_cost_total"]) == Decimal("120.00")
    assert _amount(data["labor_actual_cost"]) == Decimal("120.00")


def test_zero_budget(client: TestClient) -> None:
    project = _project(client)
    _budget(client, project, "0.00")
    data = _cmp(client, project)
    assert data["budget_status"] == "zero_budget"
    assert data["budget_status_label"] == "预算金额为零"
    assert data["budget_count"] == 1
    assert data["execution_rate"] is None
    assert data["remaining_budget"] is None
    assert data["over_budget_amount"] is None


# ==================== 10. 草稿预算口径 ====================


def test_draft_budget_follows_existing_summary_rule(client: TestClient) -> None:
    project = _project(client)
    _budget(client, project, "3000.00", status="draft")
    summary = _data(client.get(f"{BASE}/{project}/cost/summary"))
    data = _cmp(client, project)
    assert data["budget_status"] == "under_budget"
    assert _amount(data["budget_total"]) == _amount(summary["budget_total"])
    assert _amount(data["budget_total"]) == Decimal("3000.00")
    assert _amount(data["execution_rate"]) == Decimal("0.00")


# ==================== 11. 多份预算按现有汇总规则 ====================


def test_multiple_budgets_follow_summary(client: TestClient) -> None:
    project = _project(client)
    _budget(client, project, "1000.00", status="approved")
    _budget(client, project, "2500.50", status="closed")
    summary = _data(client.get(f"{BASE}/{project}/cost/summary"))
    data = _cmp(client, project)
    assert data["budget_count"] == 2
    assert _amount(data["budget_total"]) == _amount(summary["budget_total"])
    assert _amount(data["budget_total"]) == Decimal("3500.50")
    assert _amount(data["remaining_budget"]) == Decimal("3500.50")


# ==================== 12. 币种不一致 ====================


def test_currency_mismatch_rejected(client: TestClient) -> None:
    project = _project(client)
    _budget(client, project, "1000.00", currency="CNY")
    repo = client.app.state.cost_repository
    with repo._lock:
        bucket = repo._budget_bucket(project)
        second = next(iter(bucket.values())).model_copy(
            update={
                "id": f"bud-{uuid4().hex[:8]}",
                "code": f"BUD-{uuid4().hex[:6]}",
                "currency": "USD",
            }
        )
        bucket[second.id] = second
    data = _cmp(client, project)
    assert data["budget_currency_mismatch"] is True
    assert data["execution_rate"] is None
    assert data["remaining_budget"] is None
    assert data["over_budget_amount"] is None
    assert data["budget_currencies"] == ["CNY", "USD"]
    assert "币种不一致" in data["budget_status_label"]


# ==================== 13. 冲正后使用净额 ====================


def test_reversal_uses_net_amount(client: TestClient) -> None:
    project = _project(client)
    _budget(client, project, "2000.00")
    task = _task(client, project)
    record = _material_record(
        client, project, _material_chain(client, project, task_id=task["id"], unit_price="100")
    )
    _reverse(client, project, str(record["id"]), "3")
    data = _cmp(client, project)
    assert _amount(data["material_actual_cost"]) == Decimal("700.00")
    assert _amount(data["actual_cost_total"]) == Decimal("700.00")
    assert _amount(data["remaining_budget"]) == Decimal("1300.00")


# ==================== 14. 来源已变更人工费不计入 ====================


def test_source_changed_labor_excluded(client: TestClient) -> None:
    ctx = _labor_context(client)
    _budget(client, ctx["project"], "1000.00")
    task = _task(client, ctx["project"])
    _alloc(client, ctx, task["id"], "600.00")
    _data(
        client.post(
            f"{BASE}/{ctx['project']}/cost/expenses/{ctx['expense']['id']}/corrections",
            json={"corrected_amount": "90000.00", "reason": "更正工资金额"},
        )
    )
    data = _cmp(client, ctx["project"])
    assert _amount(data["labor_actual_cost"]) == Decimal("0.00")
    assert _amount(data["actual_cost_total"]) == Decimal("0.00")
    assert _amount(data["source_changed_labor_amount"]) == Decimal("600.00")
    assert _amount(data["remaining_budget"]) == Decimal("1000.00")


# ==================== 15-16. WBS 未分配成本仍进入项目实际成本 ====================


def test_unassigned_material_included(client: TestClient) -> None:
    project = _project(client)
    _budget(client, project, "5000.00")
    task = _task(client, project)
    _material_record(client, project, _material_chain(client, project, task_id=task["id"]))
    unassigned = _material_chain(client, project, task_id=None, unit_price="200")
    _material_record(client, project, unassigned)
    data = _cmp(client, project)
    assert _amount(data["material_actual_cost"]) == Decimal("3000.00")
    assert _amount(data["wbs_unallocated_material_cost"]) == Decimal("2000.00")
    assert _amount(data["actual_cost_total"]) == Decimal("3000.00")


def test_unassigned_labor_included(client: TestClient) -> None:
    ctx = _labor_context(client)
    _budget(client, ctx["project"], "5000.00")
    task = _task(client, ctx["project"])
    record = _alloc(client, ctx, task["id"], "250.00")
    service = client.app.state.actual_cost_service
    original = service._labor
    records = original.list_records(ctx["project"])
    service._labor = _ForeignLaborSource(records, "not-a-project-task", {record["id"]})
    try:
        data = _cmp(client, ctx["project"])
    finally:
        service._labor = original
    assert _amount(data["labor_actual_cost"]) == Decimal("250.00")
    assert _amount(data["wbs_unallocated_labor_cost"]) == Decimal("250.00")
    assert _amount(data["actual_cost_total"]) == Decimal("250.00")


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


# ==================== 17. 项目隔离 ====================


def test_project_isolation(client: TestClient) -> None:
    first = _labor_context(client)
    second = _labor_context(client)
    _budget(client, first["project"], "1000.00")
    _budget(client, second["project"], "9000.00")
    task_a = _task(client, first["project"])
    task_b = _task(client, second["project"])
    _alloc(client, first, task_a["id"], "100.00")
    _alloc(client, second, task_b["id"], "200.00")
    data_a = _cmp(client, first["project"])
    data_b = _cmp(client, second["project"])
    assert _amount(data_a["budget_total"]) == Decimal("1000.00")
    assert _amount(data_a["actual_cost_total"]) == Decimal("100.00")
    assert _amount(data_b["budget_total"]) == Decimal("9000.00")
    assert _amount(data_b["actual_cost_total"]) == Decimal("200.00")


# ==================== 18. 查询稳定且无写入副作用 ====================


def test_repeated_query_stable_and_read_only(client: TestClient) -> None:
    ctx = _labor_context(client)
    _budget(client, ctx["project"], "3000.00")
    task = _task(client, ctx["project"])
    _material_record(
        client, ctx["project"], _material_chain(client, ctx["project"], task_id=task["id"])
    )
    _alloc(client, ctx, task["id"], "200.00")
    budgets_before = _data(client.get(f"{BASE}/{ctx['project']}/cost/budgets"))
    allocations_before = _data(client.get(_curl(ctx["project"], "/allocations")))
    labor_before = _data(client.get(f"{BASE}/{ctx['project']}/labor-cost-allocations/records"))
    first = _cmp(client, ctx["project"])
    second = _cmp(client, ctx["project"])
    assert first == second
    assert _data(client.get(f"{BASE}/{ctx['project']}/cost/budgets")) == budgets_before
    assert _data(client.get(_curl(ctx["project"], "/allocations"))) == allocations_before
    assert (
        _data(client.get(f"{BASE}/{ctx['project']}/labor-cost-allocations/records"))
        == labor_before
    )
    assert client.post(_comparison(ctx["project"])).status_code == 405
    assert client.delete(_comparison(ctx["project"])).status_code == 405


def test_unknown_project_returns_404(client: TestClient) -> None:
    response = client.get(_comparison("not-exist-project"))
    assert response.status_code == 404, response.text
