"""P1-INTEGRATION-025：综合实际成本预警专项测试。

全部通过真实 FastAPI TestClient + InMemory Repository 验证：预算走成本模块真实预算接口，
实际成本走 023 综合实际成本树、执行率走 024 预算执行对比。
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
from tests.test_budget_comparison import (
    BASE,
    _alloc,
    _amount,
    _budget,
    _comparison,
    _curl,
    _data,
    _labor_context,
    _material_chain,
    _material_record,
    _project,
    _reverse,
    _task,
)

LEGACY_ALERTS = "/api/v1/projects/{project}/cost/alerts"


@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    get_settings.cache_clear()
    with TestClient(create_app()) as test_client:
        yield test_client
    get_settings.cache_clear()


def _alerts_url(project_id: str) -> str:
    return f"{BASE}/{project_id}/actual-costs/alerts"


def _alerts(client: TestClient, project_id: str) -> dict[str, Any]:
    return dict(_data(client.get(_alerts_url(project_id))))


def _kinds(data: dict[str, Any]) -> list[str]:
    return [item["kind"] for item in data["alerts"]]


def _alert(data: dict[str, Any], kind: str) -> dict[str, Any]:
    return dict(next(item for item in data["alerts"] if item["kind"] == kind))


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


def _labor_case(client: TestClient, budget: str, amount: str) -> tuple[str, dict[str, Any]]:
    ctx = _labor_context(client)
    _budget(client, ctx["project"], budget)
    task = _task(client, ctx["project"])
    _alloc(client, ctx, task["id"], amount)
    return str(ctx["project"]), ctx


# ==================== 1. 执行率低于 80%：无临界预警 ====================


def test_below_near_limit_no_percent_alert(client: TestClient) -> None:
    project, _ = _labor_case(client, "1000.00", "790.00")
    data = _alerts(client, project)
    assert _amount(data["execution_rate"]) == Decimal("79.00")
    assert _kinds(data) == []
    assert data["alert_count"] == 0
    assert data["highest_level"] is None
    assert data["comparable"] is True


# ==================== 2. 执行率恰好 80%：接近预算 ====================


def test_exactly_near_limit(client: TestClient) -> None:
    project, _ = _labor_case(client, "1000.00", "800.00")
    data = _alerts(client, project)
    assert _amount(data["execution_rate"]) == Decimal("80.00")
    assert _kinds(data) == ["actual_cost_near_budget"]
    alert = _alert(data, "actual_cost_near_budget")
    assert alert["level"] == "warning"
    assert alert["scope"] == "project"
    assert _amount(alert["execution_rate"]) == Decimal("80.00")
    assert _amount(alert["amount"]) == Decimal("200.00")
    assert data["highest_level"] == "warning"


# ==================== 3. 80%~100% 之间：接近预算 ====================


def test_between_near_and_over(client: TestClient) -> None:
    project, _ = _labor_case(client, "1000.00", "999.99")
    data = _alerts(client, project)
    assert _kinds(data) == ["actual_cost_near_budget"]
    assert data["highest_level"] == "warning"


# ==================== 4. 执行率恰好 100%：不误报超预算 ====================


def test_exactly_on_budget_not_over(client: TestClient) -> None:
    project, _ = _labor_case(client, "1000.00", "1000.00")
    data = _alerts(client, project)
    assert _amount(data["execution_rate"]) == Decimal("100.00")
    assert _kinds(data) == ["actual_cost_near_budget"]
    assert "actual_cost_over_budget" not in _kinds(data)


# ==================== 5. 超过 100%：超预算 ====================


def test_over_budget(client: TestClient) -> None:
    project, _ = _labor_case(client, "1000.00", "1200.00")
    data = _alerts(client, project)
    assert _amount(data["execution_rate"]) == Decimal("120.00")
    assert _kinds(data) == ["actual_cost_over_budget"]
    alert = _alert(data, "actual_cost_over_budget")
    assert alert["level"] == "danger"
    assert _amount(alert["amount"]) == Decimal("200.00")
    assert data["highest_level"] == "danger"


# ==================== 6-8. 无预算 / 零预算 / 币种不一致 ====================


def test_no_budget_not_comparable(client: TestClient) -> None:
    project, _ = _labor_case(client, "0.00", "100.00")
    data = _alerts(client, project)
    assert data["budget_status"] in {"no_budget", "zero_budget"}
    assert data["execution_rate"] is None
    assert data["comparable"] is False
    assert _kinds(data) == ["budget_not_comparable"]
    assert _alert(data, "budget_not_comparable")["level"] == "info"
    assert data["not_comparable_reason"]
    assert "actual_cost_near_budget" not in _kinds(data)
    assert "actual_cost_over_budget" not in _kinds(data)


def test_no_budget_without_any_budget(client: TestClient) -> None:
    project = _project(client)
    data = _alerts(client, project)
    assert data["budget_status"] == "no_budget"
    assert data["execution_rate"] is None
    assert data["not_comparable_reason"] == "项目尚未编制预算"
    assert _kinds(data) == ["budget_not_comparable"]


def test_zero_budget_not_comparable(client: TestClient) -> None:
    project = _project(client)
    _budget(client, project, "0.00")
    data = _alerts(client, project)
    assert data["budget_status"] == "zero_budget"
    assert data["execution_rate"] is None
    assert data["not_comparable_reason"] == "项目预算金额为零"
    assert _kinds(data) == ["budget_not_comparable"]


def test_currency_mismatch_not_comparable(client: TestClient) -> None:
    project = _project(client)
    _budget(client, project, "1000.00")
    repo = client.app.state.cost_repository
    bucket = repo._budget_bucket(project)
    second = next(iter(bucket.values())).model_copy(
        update={"id": f"bud-{uuid4().hex[:8]}", "code": f"BUD-{uuid4().hex[:6]}", "currency": "USD"}
    )
    bucket[second.id] = second
    data = _alerts(client, project)
    assert data["budget_currency_mismatch"] is True
    assert data["execution_rate"] is None
    assert data["comparable"] is False
    assert "币种" in data["not_comparable_reason"]
    assert _kinds(data) == ["budget_not_comparable"]
    assert "actual_cost_over_budget" not in _kinds(data)


# ==================== 9-10. 未分配材料 / 人工费 ====================


def test_unallocated_material_alert(client: TestClient) -> None:
    project = _project(client)
    _budget(client, project, "10000.00")
    _material_record(client, project, _material_chain(client, project, task_id=None))
    data = _alerts(client, project)
    assert _kinds(data) == ["unallocated_material_cost"]
    alert = _alert(data, "unallocated_material_cost")
    assert alert["level"] == "warning"
    assert alert["scope"] == "unallocated"
    assert _amount(alert["amount"]) == Decimal("1000.00")
    assert alert["count"] == 1
    assert _amount(data["actual_cost_total"]) == Decimal("1000.00")
    assert data["highest_level"] == "warning"


def test_unallocated_labor_alert(client: TestClient) -> None:
    ctx = _labor_context(client)
    project = str(ctx["project"])
    _budget(client, project, "10000.00")
    task = _task(client, project)
    record = _alloc(client, ctx, task["id"], "250.00")
    service = client.app.state.actual_cost_service
    original = service._labor
    service._labor = _ForeignLaborSource(
        original.list_records(project), "not-a-task", {record["id"]}
    )
    try:
        data = _alerts(client, project)
    finally:
        service._labor = original
    assert _kinds(data) == ["unallocated_labor_cost"]
    alert = _alert(data, "unallocated_labor_cost")
    assert _amount(alert["amount"]) == Decimal("250.00")
    assert alert["count"] == 1
    assert _amount(data["actual_cost_total"]) == Decimal("250.00")


# ==================== 11-12. 来源已变更人工费 ====================


def test_source_changed_labor_alert(client: TestClient) -> None:
    ctx = _labor_context(client)
    project = str(ctx["project"])
    _budget(client, project, "10000.00")
    task = _task(client, project)
    _alloc(client, ctx, task["id"], "600.00")
    _data(
        client.post(
            f"{BASE}/{project}/cost/expenses/{ctx['expense']['id']}/corrections",
            json={"corrected_amount": "90000.00", "reason": "更正工资金额"},
        )
    )
    data = _alerts(client, project)
    assert _kinds(data) == ["source_changed_labor"]
    alert = _alert(data, "source_changed_labor")
    assert alert["level"] == "warning"
    assert alert["scope"] == "source"
    assert alert["count"] == 1
    assert _amount(alert["amount"]) == Decimal("600.00")
    assert _amount(data["labor_actual_cost"]) == Decimal("0.00")
    assert _amount(data["actual_cost_total"]) == Decimal("0.00")
    assert _amount(data["execution_rate"]) == Decimal("0.00")
    assert "actual_cost_near_budget" not in _kinds(data)


# ==================== 13. 多种预警同时存在 ====================


def test_multiple_alerts(client: TestClient) -> None:
    ctx = _labor_context(client)
    project = str(ctx["project"])
    _budget(client, project, "1000.00")
    task = _task(client, project)
    _alloc(client, ctx, task["id"], "700.00")
    _material_record(client, project, _material_chain(client, project, task_id=None))
    _data(
        client.post(
            f"{BASE}/{project}/cost/expenses/{ctx['expense']['id']}/corrections",
            json={"corrected_amount": "90000.00", "reason": "更正工资金额"},
        )
    )
    data = _alerts(client, project)
    kinds = _kinds(data)
    assert "unallocated_material_cost" in kinds
    assert "source_changed_labor" in kinds
    assert data["alert_count"] == len(kinds)
    assert data["highest_level"] == "warning"
    amounts = {item["kind"]: item["amount"] for item in data["alerts"]}
    assert amounts["unallocated_material_cost"] == "1000.00"
    assert amounts["source_changed_labor"] == "700.00"


def test_multiple_alerts_with_over_budget(client: TestClient) -> None:
    ctx = _labor_context(client)
    project = str(ctx["project"])
    _budget(client, project, "100.00")
    task = _task(client, project)
    _alloc(client, ctx, task["id"], "500.00")
    _material_record(client, project, _material_chain(client, project, task_id=None))
    data = _alerts(client, project)
    kinds = _kinds(data)
    assert kinds == ["actual_cost_over_budget", "unallocated_material_cost"]
    assert data["highest_level"] == "danger"
    over = _alert(data, "actual_cost_over_budget")
    assert _amount(over["amount"]) == Decimal("1400.00")


# ==================== 14. 预算状态组成统计 ====================


def test_budget_status_breakdown(client: TestClient) -> None:
    project = _project(client)
    _budget(client, project, "1000.00", status="approved")
    _budget(client, project, "500.00", status="draft")
    _budget(client, project, "250.00", status="closed")
    data = _alerts(client, project)
    breakdown = {item["status"]: item for item in data["budget_status_breakdown"]}
    assert set(breakdown) == {"draft", "approved", "closed"}
    assert breakdown["draft"]["status_label"] == "草稿"
    assert breakdown["approved"]["status_label"] == "已批准"
    assert breakdown["closed"]["status_label"] == "已关闭"
    assert _amount(breakdown["draft"]["amount"]) == Decimal("500.00")
    assert _amount(breakdown["approved"]["amount"]) == Decimal("1000.00")
    assert _amount(breakdown["closed"]["amount"]) == Decimal("250.00")
    assert all(item["count"] == 1 for item in breakdown.values())
    # 预算总额与 024 返回值一致（含全部状态）
    comparison = dict(_data(client.get(_comparison(project))))
    assert data["budget_total"] == comparison["budget_total"]
    assert _amount(data["budget_total"]) == Decimal("1750.00")


# ==================== 15. 预算变动后预警即时变化 ====================


def test_alerts_follow_budget_change(client: TestClient) -> None:
    project, _ = _labor_case(client, "1000.00", "850.00")
    assert _kinds(_alerts(client, project)) == ["actual_cost_near_budget"]
    budget = _data(client.get(f"{BASE}/{project}/cost/budgets"))[0]
    _data(
        client.patch(
            f"{BASE}/{project}/cost/budgets/{budget['id']}", json={"total_amount": "800.00"}
        )
    )
    after = _alerts(client, project)
    assert _amount(after["execution_rate"]) == Decimal("106.25")
    assert _kinds(after) == ["actual_cost_over_budget"]


# ==================== 16. 材料冲正后预警使用净额 ====================


def test_alerts_use_net_material_after_reversal(client: TestClient) -> None:
    project = _project(client)
    _budget(client, project, "1000.00")
    task = _task(client, project)
    record = _material_record(client, project, _material_chain(client, project, task_id=task["id"]))
    before = _alerts(client, project)
    assert _amount(before["material_actual_cost"]) == Decimal("1000.00")
    assert _kinds(before) == ["actual_cost_near_budget"]
    _reverse(client, project, record["id"], "6")
    after = _alerts(client, project)
    assert _amount(after["material_actual_cost"]) == Decimal("400.00")
    assert _amount(after["actual_cost_total"]) == Decimal("400.00")
    assert _kinds(after) == []


# ==================== 17. 项目隔离 ====================


def test_project_isolation(client: TestClient) -> None:
    first, _ = _labor_case(client, "1000.00", "900.00")
    second, _ = _labor_case(client, "1000.00", "100.00")
    data_a = _alerts(client, first)
    data_b = _alerts(client, second)
    assert _kinds(data_a) == ["actual_cost_near_budget"]
    assert _kinds(data_b) == []
    assert data_a["project_id"] == first
    assert data_b["project_id"] == second


# ==================== 18. GET 无写入副作用 ====================


def test_read_only_no_side_effect(client: TestClient) -> None:
    ctx = _labor_context(client)
    project = str(ctx["project"])
    _budget(client, project, "1000.00")
    task = _task(client, project)
    _alloc(client, ctx, task["id"], "850.00")
    budgets_before = _data(client.get(f"{BASE}/{project}/cost/budgets"))
    allocations_before = _data(client.get(_curl(project, "/allocations")))
    labor_before = _data(client.get(f"{BASE}/{project}/labor-cost-allocations/records"))
    expenses_before = _data(client.get(f"{BASE}/{project}/cost/expenses"))
    first = _alerts(client, project)
    second = _alerts(client, project)
    assert first == second
    assert _data(client.get(f"{BASE}/{project}/cost/budgets")) == budgets_before
    assert _data(client.get(_curl(project, "/allocations"))) == allocations_before
    assert _data(client.get(f"{BASE}/{project}/labor-cost-allocations/records")) == labor_before
    assert _data(client.get(f"{BASE}/{project}/cost/expenses")) == expenses_before
    assert client.post(_alerts_url(project)).status_code == 405
    assert client.delete(_alerts_url(project)).status_code == 405


def test_alerts_not_legacy_alerts(client: TestClient) -> None:
    """综合实际成本预警独立于传统成本预警，不替换原接口。"""
    ctx = _labor_context(client)
    project = str(ctx["project"])
    _budget(client, project, "1000.00")
    task = _task(client, project)
    _alloc(client, ctx, task["id"], "850.00")
    legacy = dict(_data(client.get(LEGACY_ALERTS.format(project=project))))
    actual = _alerts(client, project)
    assert "confirmed_expense_total" in legacy or legacy.get("alerts") is not None
    assert {item["kind"] for item in legacy["alerts"]} & {
        "actual_cost_near_budget",
        "unallocated_material_cost",
    } == set()
    assert _kinds(actual) == ["actual_cost_near_budget"]


# ==================== 19. 不存在项目返回 404 ====================


def test_unknown_project_404(client: TestClient) -> None:
    assert client.get(_alerts_url("no-such-project")).status_code == 404
