"""P1-INTEGRATION-026：综合实际成本月度趋势专项测试。

全部通过真实 FastAPI TestClient + InMemory Repository 验证：材料归集 / 冲正、人工费分摊、
来源变更、成本支出来源日期均走真实业务接口，趋势接口只做只读归月统计。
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
from tests.test_actual_cost_alerts import _ForeignLaborSource
from tests.test_budget_comparison import (
    BASE,
    LOG_BASE,
    UNIT_NAME,
    _alloc,
    _amount,
    _aurl,
    _curl,
    _data,
    _murl,
    _procurement_chain,
    _project,
    _purl,
    _reverse,
    _task,
    _turl,
)


@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    get_settings.cache_clear()
    with TestClient(create_app()) as test_client:
        yield test_client
    get_settings.cache_clear()


def _trend_url(project_id: str) -> str:
    return f"{BASE}/{project_id}/actual-costs/trend"


def _trend(
    client: TestClient, project_id: str, start: str | None = None, end: str | None = None
) -> dict[str, Any]:
    params = {}
    if start is not None:
        params["start_month"] = start
    if end is not None:
        params["end_month"] = end
    return dict(_data(client.get(_trend_url(project_id), params=params)))


def _months(data: dict[str, Any]) -> list[str]:
    return [item["month"] for item in data["monthly_items"]]


def _month(data: dict[str, Any], month: str) -> dict[str, Any]:
    return dict(next(item for item in data["monthly_items"] if item["month"] == month))


# -- 日期可控的业务数据构造 ------------------------------------------------


def _labor_ctx(client: TestClient, spent_on: str, amount: str = "100000.00") -> dict[str, Any]:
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
                "name": "人工费-李四 工资",
                "amount": amount,
                "spent_on": spent_on,
            },
        ),
        201,
    )
    expense = _data(client.post(f"{BASE}/{project_id}/cost/expenses/{expense['id']}/confirm"))
    return {"project": project_id, "subject": subject, "expense": dict(expense)}


def _material_setup(client: TestClient, project_id: str) -> dict[str, Any]:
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


def _material_record_on(
    client: TestClient,
    project_id: str,
    *,
    log_date: str,
    task_id: str | None,
    received: str = "10",
    unit_price: str = "100",
) -> dict[str, Any]:
    """按指定施工日志日期构造一条材料成本归集记录。"""
    setup = _material_setup(client, project_id)
    material_id = setup["material"]["id"]
    warehouse_id = setup["warehouse"]["id"]
    receipt = _data(
        client.post(
            _murl(project_id, "/receipts"),
            json={
                "warehouse_id": warehouse_id,
                "date": "2026-01-05",
                "supplier": "自有供货",
                "operator": "张三",
                "lines": [{"material_id": material_id, "quantity": received}],
            },
        ),
        201,
    )
    receipt = _data(client.post(_murl(project_id, f"/receipts/{receipt['id']}/confirm")))
    inbound = _data(
        client.get(
            _murl(project_id, "/movements"),
            params={"document_type": "receipt", "document_id": receipt["id"]},
        )
    )[0]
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
                "date": log_date,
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
                "log_date": log_date,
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
    record = _data(
        client.post(
            _curl(project_id, "/allocations"),
            json={
                "site_log_id": log["id"],
                "usage_record_id": usage_id,
                "movement_id": movement["id"],
                "allocation_id": source["sources"][0]["allocation_id"],
                "request_id": uuid4().hex,
            },
        ),
        201,
    )["record"]
    return dict(record)


# ==================== 1. 多月份材料成本 ====================


def test_material_across_months(client: TestClient) -> None:
    project = _project(client)
    task = _task(client, project)
    _material_record_on(client, project, log_date="2026-02-10", task_id=task["id"])
    _material_record_on(
        client, project, log_date="2026-04-12", task_id=task["id"], unit_price="150"
    )
    data = _trend(client, project, "2026-01", "2026-05")
    assert _months(data) == ["2026-01", "2026-02", "2026-03", "2026-04", "2026-05"]
    assert _amount(_month(data, "2026-02")["material_cost"]) == Decimal("1000.00")
    assert _month(data, "2026-02")["material_record_count"] == 1
    assert _amount(_month(data, "2026-04")["material_cost"]) == Decimal("1500.00")
    assert _amount(_month(data, "2026-03")["material_cost"]) == Decimal("0.00")
    assert _amount(data["material_total"]) == Decimal("2500.00")
    assert _amount(data["labor_total"]) == Decimal("0.00")
    assert data["currency"] == "CNY"


# ==================== 2. 多月份人工费（来源支出日期归月） ====================


def test_labor_across_months(client: TestClient) -> None:
    ctx = _labor_ctx(client, "2026-03-31")
    project = str(ctx["project"])
    task = _task(client, project)
    _alloc(client, ctx, task["id"], "800.00")
    _alloc(client, ctx, task["id"], "200.00")
    data = _trend(client, project, "2026-02", "2026-04")
    assert _amount(_month(data, "2026-03")["labor_cost"]) == Decimal("1000.00")
    assert _month(data, "2026-03")["labor_record_count"] == 2
    assert _amount(data["labor_total"]) == Decimal("1000.00")
    assert _amount(data["material_total"]) == Decimal("0.00")


def test_labor_uses_expense_spent_on_not_allocation_created_at(client: TestClient) -> None:
    """人工费按来源支出 spent_on 归月；分摊登记时间（created_at，今天）不冒充业务日期。"""
    ctx = _labor_ctx(client, "2025-11-30")
    project = str(ctx["project"])
    task = _task(client, project)
    _alloc(client, ctx, task["id"], "400.00")
    data = _trend(client, project, "2025-11", "2025-12")
    assert _amount(_month(data, "2025-11")["labor_cost"]) == Decimal("400.00")
    assert _amount(_month(data, "2025-12")["labor_cost"]) == Decimal("0.00")
    assert "spent_on" in data["date_semantics"]
    assert "created_at" in data["date_semantics"]


# ==================== 3. 材料与人工费合并 ====================


def _expense_for(client: TestClient, project_id: str, spent_on: str) -> dict[str, Any]:
    subject = next(
        item
        for item in _data(client.get(f"{BASE}/{project_id}/cost/subjects"))
        if item["subject_type"] == "labor"
    )
    expense = _data(
        client.post(
            f"{BASE}/{project_id}/cost/expenses",
            json={
                "subject_id": subject["id"],
                "name": "人工费-李四 工资",
                "amount": "100000.00",
                "spent_on": spent_on,
            },
        ),
        201,
    )
    return dict(_data(client.post(f"{BASE}/{project_id}/cost/expenses/{expense['id']}/confirm")))


def test_material_and_labor_combined(client: TestClient) -> None:
    project = _project(client)
    task = _task(client, project)
    _material_record_on(client, project, log_date="2026-06-08", task_id=task["id"])
    expense = _expense_for(client, project, "2026-06-30")
    _alloc(client, {"project": project, "expense": expense}, task["id"], "500.00")
    data = _trend(client, project, "2026-06", "2026-06")
    item = _month(data, "2026-06")
    assert _amount(item["material_cost"]) == Decimal("1000.00")
    assert _amount(item["labor_cost"]) == Decimal("500.00")
    assert _amount(item["actual_cost"]) == Decimal("1500.00")
    assert _amount(item["cumulative_actual_cost"]) == Decimal("1500.00")
    assert _amount(data["actual_cost_total"]) == Decimal("1500.00")


# ==================== 4. 材料冲正按原归集日期归月 ====================


def test_reversal_follows_original_log_month(client: TestClient) -> None:
    project = _project(client)
    task = _task(client, project)
    record = _material_record_on(client, project, log_date="2026-02-10", task_id=task["id"])
    _reverse(client, project, record["id"], "4")
    data = _trend(client, project, "2026-01", "2026-03")
    item = _month(data, "2026-02")
    assert _amount(item["material_cost"]) == Decimal("600.00")
    assert _amount(item["material_reversal_amount"]) == Decimal("400.00")
    assert _amount(_month(data, "2026-03")["material_cost"]) == Decimal("0.00")
    assert _amount(data["material_total"]) == Decimal("600.00")
    assert _amount(data["material_reversal_amount"]) == Decimal("400.00")
    # 与 023 树 / 024 对比口径的净额一致，未被重复扣减
    comparison = _data(client.get(f"{BASE}/{project}/actual-costs/budget-comparison"))
    assert _amount(comparison["material_actual_cost"]) == Decimal("600.00")


def test_reversal_partially_outside_range(client: TestClient) -> None:
    project = _project(client)
    task = _task(client, project)
    record = _material_record_on(client, project, log_date="2026-02-10", task_id=task["id"])
    _reverse(client, project, record["id"], "4")
    outside = _trend(client, project, "2026-03", "2026-04")
    assert _amount(outside["material_total"]) == Decimal("0.00")
    assert _amount(outside["outside_range_material_cost"]) == Decimal("600.00")
    inside = _trend(client, project, "2026-02", "2026-02")
    assert _amount(inside["material_total"]) == Decimal("600.00")
    assert _amount(inside["outside_range_material_cost"]) == Decimal("0.00")


# ==================== 5. 来源已变更人工费不进入趋势 ====================


def test_source_changed_labor_excluded(client: TestClient) -> None:
    ctx = _labor_ctx(client, "2026-03-31")
    project = str(ctx["project"])
    task = _task(client, project)
    _alloc(client, ctx, task["id"], "600.00")
    _data(
        client.post(
            f"{BASE}/{project}/cost/expenses/{ctx['expense']['id']}/corrections",
            json={"corrected_amount": "90000.00", "reason": "更正工资金额"},
        )
    )
    data = _trend(client, project, "2026-02", "2026-04")
    assert _amount(_month(data, "2026-03")["labor_cost"]) == Decimal("0.00")
    assert _amount(data["labor_total"]) == Decimal("0.00")
    assert data["excluded_source_changed_labor_count"] == 1
    assert _amount(data["excluded_source_changed_labor_amount"]) == Decimal("600.00")
    assert data["active_month_count"] == 0


# ==================== 6-7. WBS 未分配材料 / 人工费仍进入趋势 ====================


def test_unallocated_material_in_trend(client: TestClient) -> None:
    project = _project(client)
    task = _task(client, project)
    _material_record_on(client, project, log_date="2026-02-10", task_id=task["id"])
    _material_record_on(client, project, log_date="2026-03-10", task_id=None, unit_price="200")
    data = _trend(client, project, "2026-02", "2026-03")
    assert _amount(_month(data, "2026-02")["material_cost"]) == Decimal("1000.00")
    assert _amount(_month(data, "2026-03")["material_cost"]) == Decimal("2000.00")
    assert _amount(data["material_total"]) == Decimal("3000.00")
    comparison = _data(client.get(f"{BASE}/{project}/actual-costs/budget-comparison"))
    assert _amount(comparison["material_actual_cost"]) == Decimal("3000.00")


def test_unallocated_labor_in_trend(client: TestClient) -> None:
    ctx = _labor_ctx(client, "2026-03-31")
    project = str(ctx["project"])
    task = _task(client, project)
    record = _alloc(client, ctx, task["id"], "250.00")
    service = client.app.state.actual_cost_service
    original = service._labor
    service._labor = _ForeignLaborSource(
        original.list_records(project), "not-a-task", {record["id"]}
    )
    try:
        data = _trend(client, project, "2026-02", "2026-04")
    finally:
        service._labor = original
    assert _amount(_month(data, "2026-03")["labor_cost"]) == Decimal("250.00")
    assert _amount(data["labor_total"]) == Decimal("250.00")


# ==================== 8-9. 空月份补零与累计 ====================


def test_empty_months_zero_and_cumulative(client: TestClient) -> None:
    project = _project(client)
    task = _task(client, project)
    _material_record_on(client, project, log_date="2026-02-10", task_id=task["id"])
    _material_record_on(
        client, project, log_date="2026-05-10", task_id=task["id"], unit_price="300"
    )
    data = _trend(client, project, "2026-01", "2026-06")
    expected_cumulative = {
        "2026-01": "0.00",
        "2026-02": "1000.00",
        "2026-03": "1000.00",
        "2026-04": "1000.00",
        "2026-05": "4000.00",
        "2026-06": "4000.00",
    }
    for month, value in expected_cumulative.items():
        item = _month(data, month)
        assert _amount(item["cumulative_actual_cost"]) == Decimal(value), month
        assert _amount(item["cumulative_material_cost"]) == Decimal(value), month
        assert _amount(item["cumulative_labor_cost"]) == Decimal("0.00"), month
    assert _amount(_month(data, "2026-03")["actual_cost"]) == Decimal("0.00")
    assert _month(data, "2026-03")["material_record_count"] == 0
    assert _amount(data["cumulative_total"]) == Decimal("4000.00")
    assert data["peak_month"] == "2026-05"
    assert _amount(data["peak_month_amount"]) == Decimal("3000.00")


def test_cumulative_starts_from_query_start(client: TestClient) -> None:
    project = _project(client)
    task = _task(client, project)
    _material_record_on(client, project, log_date="2026-02-10", task_id=task["id"])
    _material_record_on(client, project, log_date="2026-05-10", task_id=task["id"])
    data = _trend(client, project, "2026-05", "2026-05")
    item = _month(data, "2026-05")
    assert _amount(item["cumulative_actual_cost"]) == Decimal("1000.00")
    assert _amount(data["cumulative_total"]) == Decimal("1000.00")
    assert _amount(data["outside_range_material_cost"]) == Decimal("1000.00")
    assert "查询区间累计" in data["trend_rule"]


# ==================== 10. 查询区间边界 ====================


def test_range_boundary_inclusive(client: TestClient) -> None:
    project = _project(client)
    task = _task(client, project)
    _material_record_on(client, project, log_date="2026-01-31", task_id=task["id"])
    _material_record_on(client, project, log_date="2026-03-31", task_id=task["id"], unit_price="50")
    data = _trend(client, project, "2026-01", "2026-03")
    assert _months(data) == ["2026-01", "2026-02", "2026-03"]
    assert _amount(data["material_total"]) == Decimal("1500.00")
    single = _trend(client, project, "2026-03", "2026-03")
    assert _months(single) == ["2026-03"]
    assert _amount(single["material_total"]) == Decimal("500.00")
    cross_year = _trend(client, project, "2025-12", "2026-01")
    assert _months(cross_year) == ["2025-12", "2026-01"]
    assert _amount(cross_year["material_total"]) == Decimal("1000.00")


# ==================== 11-12. 区间参数校验 ====================


def test_start_after_end_rejected(client: TestClient) -> None:
    project = _project(client)
    response = client.get(
        _trend_url(project), params={"start_month": "2026-05", "end_month": "2026-02"}
    )
    assert response.status_code == 422
    assert "不能晚于" in response.text


@pytest.mark.parametrize("value", ["2026-13", "2026-00", "2026/02", "202602", "26-02", "2026-2"])
def test_invalid_month_rejected(client: TestClient, value: str) -> None:
    project = _project(client)
    response = client.get(_trend_url(project), params={"start_month": value})
    assert response.status_code == 422
    assert "YYYY-MM" in response.text


# ==================== 13-14. 日期缺失与日期语义披露 ====================


def test_missing_business_date_counted_not_invented(client: TestClient) -> None:
    ctx = _labor_ctx(client, "2026-03-31")
    project = str(ctx["project"])
    task = _task(client, project)
    _alloc(client, ctx, task["id"], "300.00")
    service = client.app.state.actual_cost_service
    original = service._costs.get_expense

    def broken_expense(project_id: str, expense_id: str) -> Any:
        return original(project_id, expense_id).model_copy(update={"spent_on": None})

    service._costs.get_expense = broken_expense  # type: ignore[method-assign]
    try:
        data = _trend(client, project, "2026-03", "2026-03")
    finally:
        service._costs.get_expense = original  # type: ignore[method-assign]
    assert _amount(data["labor_total"]) == Decimal("0.00")
    assert _month(data, "2026-03")["labor_record_count"] == 0
    assert data["date_issue_count"] == 1
    assert _amount(data["date_issue_amount"]) == Decimal("300.00")
    assert data["date_issues"][0]["cost_type"] == "labor"
    assert "spent_on" in data["date_issues"][0]["reason"]


def test_date_semantics_disclosed(client: TestClient) -> None:
    project = _project(client)
    data = _trend(client, project, "2026-01", "2026-01")
    assert "log_date" in data["date_semantics"]
    assert "spent_on" in data["date_semantics"]
    assert "冲正" in data["date_semantics"]
    assert data["date_issue_count"] == 0
    assert data["date_issues"] == []
    assert "month_increase" in data["trend_rule"]
    assert "只读" in data["boundary"]


# ==================== 15-16. 上月为零与成本增加提示 ====================


def test_zero_previous_month_growth(client: TestClient) -> None:
    project = _project(client)
    task = _task(client, project)
    _material_record_on(client, project, log_date="2026-02-10", task_id=task["id"])
    _material_record_on(
        client, project, log_date="2026-03-10", task_id=task["id"], unit_price="300"
    )
    data = _trend(client, project, "2026-02", "2026-04")
    march = _month(data, "2026-03")
    # 2 月有成本，因此 3 月不是“上月为零”场景，增幅可计算
    assert march["previous_active_month"] == "2026-02"
    assert _amount(march["increase_amount"]) == Decimal("2000.00")
    assert _amount(march["increase_percent"]) == Decimal("200.00")
    assert march["month_increase"] is True


def test_growth_from_zero_previous_active_month(client: TestClient) -> None:
    """首个有成本月份没有可比上月，不产生增加提示，也不出现除零。"""
    project = _project(client)
    task = _task(client, project)
    _material_record_on(client, project, log_date="2026-02-10", task_id=task["id"])
    data = _trend(client, project, "2026-01", "2026-02")
    assert _month(data, "2026-02")["month_increase"] is False
    assert _month(data, "2026-02")["previous_month_amount"] is None
    assert _month(data, "2026-02")["increase_percent"] is None


def test_month_increase_flag_and_neutral_note(client: TestClient) -> None:
    project = _project(client)
    task = _task(client, project)
    _material_record_on(client, project, log_date="2026-02-10", task_id=task["id"])
    _material_record_on(
        client, project, log_date="2026-04-10", task_id=task["id"], unit_price="200"
    )
    _material_record_on(
        client, project, log_date="2026-05-10", task_id=task["id"], unit_price="120"
    )
    data = _trend(client, project, "2026-02", "2026-05")
    assert _month(data, "2026-04")["month_increase"] is True
    assert _month(data, "2026-05")["month_increase"] is False
    assert data["increase_months"] == ["2026-04"]
    note = _month(data, "2026-04")["increase_note"]
    assert "建议核查" in note
    assert "违规" not in note
    assert "异常" not in note


# ==================== 17-20. 隔离、404、只读与稳定性 ====================


def test_project_isolation(client: TestClient) -> None:
    first = _project(client)
    second = _project(client)
    _material_record_on(client, first, log_date="2026-02-10", task_id=_task(client, first)["id"])
    _material_record_on(
        client, second, log_date="2026-02-10", task_id=_task(client, second)["id"], unit_price="250"
    )
    data_a = _trend(client, first, "2026-02", "2026-02")
    data_b = _trend(client, second, "2026-02", "2026-02")
    assert _amount(data_a["material_total"]) == Decimal("1000.00")
    assert _amount(data_b["material_total"]) == Decimal("2500.00")
    assert data_a["project_id"] == first
    assert data_b["project_id"] == second


def test_unknown_project_404(client: TestClient) -> None:
    assert client.get(_trend_url("no-such-project")).status_code == 404


def test_trend_read_only_and_repeatable(client: TestClient) -> None:
    ctx = _labor_ctx(client, "2026-03-31")
    project = str(ctx["project"])
    task = _task(client, project)
    record = _material_record_on(client, project, log_date="2026-02-10", task_id=task["id"])
    _alloc(client, ctx, task["id"], "850.00")
    _reverse(client, project, record["id"], "2")
    material_before = _data(client.get(_curl(project, "/allocations")))
    labor_before = _data(client.get(f"{BASE}/{project}/labor-cost-allocations/records"))
    expenses_before = _data(client.get(f"{BASE}/{project}/cost/expenses"))
    first = _trend(client, project, "2026-01", "2026-04")
    second = _trend(client, project, "2026-01", "2026-04")
    assert first == second
    assert _data(client.get(_curl(project, "/allocations"))) == material_before
    assert _data(client.get(f"{BASE}/{project}/labor-cost-allocations/records")) == labor_before
    assert _data(client.get(f"{BASE}/{project}/cost/expenses")) == expenses_before
    assert client.post(_trend_url(project)).status_code == 405
    assert client.delete(_trend_url(project)).status_code == 405
