"""P1-INTEGRATION-027：综合实际成本月度明细穿透专项测试。

全部通过真实 FastAPI TestClient + InMemory Repository 验证，并与 026 趋势逐月金额比对。
"""

from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app
from tests.test_actual_cost_alerts import _ForeignLaborSource
from tests.test_actual_cost_trend import (
    _amount,
    _expense_for,
    _labor_ctx,
    _material_record_on,
    _month,
    _trend,
)
from tests.test_budget_comparison import BASE, _alloc, _data, _project, _reverse, _task


@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    get_settings.cache_clear()
    with TestClient(create_app()) as test_client:
        yield test_client
    get_settings.cache_clear()


def _url(project_id: str) -> str:
    return f"{BASE}/{project_id}/actual-costs/monthly-details"


def _details(client: TestClient, project_id: str, month: str) -> dict[str, Any]:
    return dict(_data(client.get(_url(project_id), params={"month": month})))


def _material_case(
    client: TestClient, *, log_date: str = "2026-02-10", unit_price: str = "100", task: bool = True
) -> tuple[str, str, dict[str, Any]]:
    project = _project(client)
    task_id = _task(client, project)["id"] if task else None
    record = _material_record_on(
        client, project, log_date=log_date, task_id=task_id, unit_price=unit_price
    )
    return project, str(task_id), record


# ==================== 1-2. 逐笔明细 ====================


def test_material_detail_fields(client: TestClient) -> None:
    project, task_id, record = _material_case(client)
    data = _details(client, project, "2026-02")
    assert data["project_id"] == project
    assert data["month"] == "2026-02"
    assert data["currency"] == "CNY"
    assert data["material_record_count"] == 1
    detail = data["material_details"][0]
    assert detail["allocation_id"] == record["id"]
    assert detail["site_log_id"] == record["site_log_id"]
    assert detail["log_no"] == record["log_no"]
    assert detail["log_date"] == "2026-02-10"
    assert detail["material_name"] == "钢筋"
    assert detail["specification"] == "HRB400"
    assert Decimal(detail["quantity"]) == Decimal("10")
    assert _amount(detail["unit_price"]) == Decimal("100")
    assert _amount(detail["amount"]) == Decimal("1000.00")
    assert _amount(detail["net_amount"]) == Decimal("1000.00")
    assert detail["wbs_task_id"] == task_id
    assert detail["wbs_allocated"] is True
    assert detail["reversal_ids"] == []


def test_labor_detail_fields(client: TestClient) -> None:
    ctx = _labor_ctx(client, "2026-03-31")
    project = str(ctx["project"])
    task = _task(client, project)
    record = _alloc(client, ctx, task["id"], "500.00")
    data = _details(client, project, "2026-03")
    assert data["labor_record_count"] == 1
    detail = data["labor_details"][0]
    assert detail["allocation_id"] == record["id"]
    assert detail["expense_id"] == ctx["expense"]["id"]
    assert detail["expense_code"] == ctx["expense"]["code"]
    assert detail["spent_on"] == "2026-03-31"
    assert detail["subject_name"] == "人工费"
    assert _amount(detail["amount"]) == Decimal("500.00")
    assert detail["wbs_task_id"] == task["id"]
    assert detail["source_changed"] is False
    assert detail["counted"] is True
    assert _amount(data["labor_total"]) == Decimal("500.00")


# ==================== 3-5. 冲正明细、关联与净额 ====================


def test_material_reversal_detail(client: TestClient) -> None:
    project, _task_id, record = _material_case(client)
    reversal = _reverse(client, project, record["id"], "3")
    data = _details(client, project, "2026-02")
    detail = data["material_details"][0]
    assert detail["reversal_ids"] == [reversal["id"]]
    assert detail["reversal_reasons"] == ["现场退回"]
    assert _amount(detail["reversed_amount"]) == Decimal("300.00")
    assert _amount(detail["net_amount"]) == Decimal("700.00")
    assert _amount(data["material_total"]) == Decimal("700.00")
    assert _amount(data["material_original_total"]) == Decimal("1000.00")
    assert _amount(data["material_reversal_total"]) == Decimal("300.00")
    assert data["material_reversal_count"] == 1


def test_reversal_linked_to_original_only(client: TestClient) -> None:
    project, _task_id, record = _material_case(client)
    _reverse(client, project, record["id"], "2")
    _reverse(client, project, record["id"], "1")
    data = _details(client, project, "2026-02")
    assert data["material_record_count"] == 1
    assert len(data["material_details"][0]["reversal_ids"]) == 2
    assert _amount(data["material_details"][0]["reversed_amount"]) == Decimal("300.00")
    assert _amount(data["material_details"][0]["net_amount"]) == Decimal("700.00")


def test_reversal_month_follows_original_log_date(client: TestClient) -> None:
    project, _task_id, record = _material_case(client)
    _reverse(client, project, record["id"], "4")
    march = _details(client, project, "2026-03")
    assert march["material_record_count"] == 0
    assert _amount(march["material_total"]) == Decimal("0.00")
    assert _amount(march["material_reversal_total"]) == Decimal("0.00")


# ==================== 6. 人工费按 spent_on 归月 ====================


def test_labor_bucketed_by_spent_on(client: TestClient) -> None:
    ctx = _labor_ctx(client, "2025-12-20")
    project = str(ctx["project"])
    task = _task(client, project)
    _alloc(client, ctx, task["id"], "300.00")
    assert _details(client, project, "2025-12")["labor_record_count"] == 1
    other = _details(client, project, "2026-01")
    assert other["labor_record_count"] == 0
    assert _amount(other["labor_total"]) == Decimal("0.00")


# ==================== 7. 来源已变更展示但不计入 ====================


def test_source_changed_labor_shown_not_counted(client: TestClient) -> None:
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
    data = _details(client, project, "2026-03")
    assert data["labor_record_count"] == 0
    assert _amount(data["labor_total"]) == Decimal("0.00")
    assert data["source_changed_labor_count"] == 1
    assert _amount(data["source_changed_labor_amount"]) == Decimal("600.00")
    changed = data["source_changed_labor_details"][0]
    assert changed["source_changed"] is True
    assert changed["counted"] is False
    assert changed["source_changed_reason"]


# ==================== 8-9. 未分配 WBS 明细 ====================


def test_unallocated_material_detail(client: TestClient) -> None:
    project, _task_id, _record = _material_case(client, task=False)
    data = _details(client, project, "2026-02")
    detail = data["material_details"][0]
    assert detail["wbs_allocated"] is False
    assert detail["wbs_task_id"] is None
    assert _amount(data["unallocated_material_total"]) == Decimal("1000.00")
    assert _amount(data["material_total"]) == Decimal("1000.00")


def test_unallocated_labor_detail(client: TestClient) -> None:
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
        data = _details(client, project, "2026-03")
    finally:
        service._labor = original
    detail = data["labor_details"][0]
    assert detail["wbs_allocated"] is False
    assert _amount(data["unallocated_labor_total"]) == Decimal("250.00")
    assert _amount(data["labor_total"]) == Decimal("250.00")


# ==================== 10-12. WBS 任务、施工日志与支出凭据 ====================


def test_wbs_task_info(client: TestClient) -> None:
    project = _project(client)
    task = _task(client, project, code="3.2")
    _material_record_on(client, project, log_date="2026-02-10", task_id=task["id"])
    detail = _details(client, project, "2026-02")["material_details"][0]
    assert detail["wbs_task_id"] == task["id"]
    assert detail["wbs_task_code"] == "3.2"
    assert detail["wbs_task_name"] == task["name"]


def test_site_log_source_traceable(client: TestClient) -> None:
    project, _task_id, record = _material_case(client, log_date="2026-02-10")
    detail = _details(client, project, "2026-02")["material_details"][0]
    log = _data(client.get(f"/api/v1/site-logs/{project}/logs/{record['site_log_id']}"))
    assert log["log_date"] == detail["log_date"]
    assert log["id"] == detail["site_log_id"]
    assert detail["movement_id"]
    assert detail["usage_record_id"]


def test_expense_source_traceable(client: TestClient) -> None:
    ctx = _labor_ctx(client, "2026-03-31")
    project = str(ctx["project"])
    task = _task(client, project)
    _alloc(client, ctx, task["id"], "500.00")
    detail = _details(client, project, "2026-03")["labor_details"][0]
    expense = _data(client.get(f"{BASE}/{project}/cost/expenses/{ctx['expense']['id']}"))
    assert expense["spent_on"] == detail["spent_on"]
    assert expense["code"] == detail["expense_code"]
    assert expense["name"] == detail["expense_name"]


# ==================== 13-14. 日期缺失与来源不存在 ====================


def test_missing_labor_date_disclosed(client: TestClient) -> None:
    ctx = _labor_ctx(client, "2026-03-31")
    project = str(ctx["project"])
    task = _task(client, project)
    _alloc(client, ctx, task["id"], "300.00")
    service = client.app.state.actual_cost_service
    original = service._costs.get_expense

    def broken(project_id: str, expense_id: str) -> Any:
        return original(project_id, expense_id).model_copy(update={"spent_on": None})

    service._costs.get_expense = broken  # type: ignore[method-assign]
    try:
        data = _details(client, project, "2026-03")
    finally:
        service._costs.get_expense = original  # type: ignore[method-assign]
    assert data["date_issue_count"] == 1
    assert _amount(data["date_issue_amount"]) == Decimal("300.00")
    issue = data["date_issues"][0]
    assert issue["cost_type"] == "labor"
    assert "spent_on" in issue["reason"]
    assert _amount(data["labor_total"]) == Decimal("0.00")


def test_missing_expense_source_disclosed(client: TestClient) -> None:
    ctx = _labor_ctx(client, "2026-03-31")
    project = str(ctx["project"])
    task = _task(client, project)
    _alloc(client, ctx, task["id"], "300.00")
    service = client.app.state.actual_cost_service
    original = service._costs.get_expense
    from app.core.exceptions import NotFoundError

    def missing(project_id: str, expense_id: str) -> Any:
        raise NotFoundError("成本支出不存在")

    service._costs.get_expense = missing  # type: ignore[method-assign]
    try:
        data = _details(client, project, "2026-03")
    finally:
        service._costs.get_expense = original  # type: ignore[method-assign]
    issue = data["date_issues"][0]
    assert "不存在" in issue["reason"]
    assert issue["source_id"] == ctx["expense"]["id"]
    assert _amount(issue["amount"]) == Decimal("300.00")


# ==================== 15. 与 026 趋势一致 ====================


def test_summary_consistent_with_trend(client: TestClient) -> None:
    project = _project(client)
    task = _task(client, project)
    record = _material_record_on(client, project, log_date="2026-02-10", task_id=task["id"])
    _material_record_on(client, project, log_date="2026-02-20", task_id=None, unit_price="200")
    _reverse(client, project, record["id"], "5")
    expense = _expense_for(client, project, "2026-02-28")
    _alloc(client, {"project": project, "expense": expense}, task["id"], "750.00")
    data = _details(client, project, "2026-02")
    trend_month = _month(_trend(client, project, "2026-01", "2026-03"), "2026-02")
    assert data["trend_consistent"] is True
    assert _amount(data["material_total"]) == _amount(trend_month["material_cost"])
    assert _amount(data["labor_total"]) == _amount(trend_month["labor_cost"])
    assert _amount(data["actual_cost_total"]) == _amount(trend_month["actual_cost"])
    assert data["material_record_count"] == trend_month["material_record_count"]
    assert data["labor_record_count"] == trend_month["labor_record_count"]


def test_consistent_across_months(client: TestClient) -> None:
    project = _project(client)
    task = _task(client, project)
    _material_record_on(client, project, log_date="2026-02-10", task_id=task["id"])
    _material_record_on(
        client, project, log_date="2026-04-10", task_id=task["id"], unit_price="300"
    )
    trend = _trend(client, project, "2026-01", "2026-05")
    for item in trend["monthly_items"]:
        data = _details(client, project, item["month"])
        assert data["trend_consistent"] is True
        assert _amount(data["actual_cost_total"]) == _amount(item["actual_cost"]), item["month"]


# ==================== 16. 多条记录不重复 ====================


def test_multiple_records_not_duplicated(client: TestClient) -> None:
    project = _project(client)
    task = _task(client, project)
    first = _material_record_on(client, project, log_date="2026-02-10", task_id=task["id"])
    _material_record_on(client, project, log_date="2026-02-11", task_id=task["id"])
    _reverse(client, project, first["id"], "1")
    expense = _expense_for(client, project, "2026-02-28")
    ctx = {"project": project, "expense": expense}
    _alloc(client, ctx, task["id"], "100.00")
    _alloc(client, ctx, task["id"], "200.00")
    data = _details(client, project, "2026-02")
    assert data["material_record_count"] == 2
    assert data["labor_record_count"] == 2
    ids = [item["allocation_id"] for item in data["material_details"]]
    assert len(set(ids)) == 2
    assert _amount(data["material_total"]) == Decimal("1900.00")
    assert _amount(data["labor_total"]) == Decimal("300.00")


# ==================== 17-20. 隔离、参数、只读 ====================


def test_project_isolation(client: TestClient) -> None:
    first, _t1, _r1 = _material_case(client)
    second, _t2, _r2 = _material_case(client, unit_price="250")
    data_a = _details(client, first, "2026-02")
    data_b = _details(client, second, "2026-02")
    assert data_a["project_id"] == first
    assert _amount(data_a["material_total"]) == Decimal("1000.00")
    assert _amount(data_b["material_total"]) == Decimal("2500.00")


@pytest.mark.parametrize("value", ["2026-13", "2026/02", "202602", ""])
def test_invalid_month_rejected(client: TestClient, value: str) -> None:
    project = _project(client)
    assert client.get(_url(project), params={"month": value}).status_code == 422


def test_missing_month_param_rejected(client: TestClient) -> None:
    project = _project(client)
    assert client.get(_url(project)).status_code == 422


def test_unknown_project_404(client: TestClient) -> None:
    assert client.get(_url("no-such-project"), params={"month": "2026-02"}).status_code == 404


def test_read_only_no_side_effect(client: TestClient) -> None:
    project, _task_id, record = _material_case(client)
    _reverse(client, project, record["id"], "2")
    material_before = _data(client.get(f"{BASE}/{project}/material-costs/allocations"))
    reversals_before = _data(client.get(f"{BASE}/{project}/material-costs/reversals"))
    expenses_before = _data(client.get(f"{BASE}/{project}/cost/expenses"))
    first = _details(client, project, "2026-02")
    second = _details(client, project, "2026-02")
    assert first == second
    assert _data(client.get(f"{BASE}/{project}/material-costs/allocations")) == material_before
    assert _data(client.get(f"{BASE}/{project}/material-costs/reversals")) == reversals_before
    assert _data(client.get(f"{BASE}/{project}/cost/expenses")) == expenses_before
    assert client.post(_url(project), params={"month": "2026-02"}).status_code == 405
    assert client.delete(_url(project), params={"month": "2026-02"}).status_code == 405


def test_empty_month_returns_zero(client: TestClient) -> None:
    project, _task_id, _record = _material_case(client)
    data = _details(client, project, "2026-07")
    assert data["material_details"] == []
    assert data["labor_details"] == []
    assert _amount(data["actual_cost_total"]) == Decimal("0.00")
    assert data["trend_consistent"] is True
