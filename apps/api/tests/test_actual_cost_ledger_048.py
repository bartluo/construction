"""P1-INTEGRATION-048：项目实际成本综合明细台账。

全部通过真实 ``create_app()`` + ``TestClient`` 调用：

* ``GET /projects/{id}/actual-costs/cost-ledger``
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app
from tests.test_actual_cost_subcontract_043 import _convert, _paid_payment, _seed_subjects
from tests.test_actual_cost_subcontract_wbs_044 import _allocate
from tests.test_actual_cost_tree import (
    _alloc,
    _data,
    _labor_context,
    _material_chain,
    _material_record,
    _reverse_material,
    _task,
)
from tests.test_actual_cost_wbs_breakdown_045 import _money, _subcontract_expense

BASE = "/api/v1/projects"


@pytest.fixture()
def app() -> Any:
    get_settings.cache_clear()
    return create_app()


@pytest.fixture()
def client(app: Any) -> TestClient:
    return TestClient(app)


def _ledger_url(project_id: str) -> str:
    return f"{BASE}/{project_id}/actual-costs/cost-ledger"


def _ledger(client: TestClient, project_id: str, **params: Any) -> dict[str, Any]:
    query = {key: value for key, value in params.items() if value is not None}
    return dict(_data(client.get(_ledger_url(project_id), params=query or None)))


def _by_category(data: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = {"material": [], "labor": [], "subcontract": []}
    for line in data["lines"]:
        grouped[line["category"]].append(line)
    return grouped


def _summary(data: dict[str, Any], category: str) -> dict[str, Any]:
    return next(item for item in data["categories"] if item["category"] == category)


def _mixed_project(client: TestClient) -> dict[str, Any]:
    """构造：已分配材料、未分配材料、已分配人工费、已分配分包、未分配分包。"""
    ctx = _labor_context(client, amount="10000.00")
    project = ctx["project"]
    task = _task(client, project, "1", "主体结构")
    _alloc(client, ctx, task["id"], "100.00")
    alloc_chain = _material_chain(client, project, task_id=task["id"], unit_price="100")
    _material_record(client, project, alloc_chain)
    unalloc_chain = _material_chain(client, project, task_id=None, unit_price="100")
    _material_record(client, project, unalloc_chain)
    sub_alloc = _subcontract_expense(client, project, tag="AL", amount="600.00")
    _allocate(client, project, sub_alloc["expense_id"], task["id"])
    sub_unalloc = _subcontract_expense(client, project, tag="UN", amount="400.00")
    return {
        "project": project,
        "task": task,
        "ctx": ctx,
        "sub_alloc": sub_alloc,
        "sub_unalloc": sub_unalloc,
    }


# ==================== 1. 三类成本统一进入台账 ====================


def test_ledger_contains_three_categories(client: TestClient) -> None:
    fx = _mixed_project(client)
    data = _ledger(client, fx["project"])
    grouped = _by_category(data)
    assert len(grouped["material"]) == 2
    assert len(grouped["labor"]) == 1
    assert len(grouped["subcontract"]) == 2
    assert data["total_lines"] == 5
    assert {item["category"] for item in data["categories"]} == {
        "material",
        "labor",
        "subcontract",
    }
    # 统一字段齐全
    line = grouped["material"][0]
    for field in (
        "category",
        "business_date",
        "business_date_status",
        "source_code",
        "source_name",
        "amount",
        "wbs_task_id",
        "wbs_task_code",
        "wbs_task_name",
        "allocation_status",
        "valid_status",
        "counted",
        "source_record_id",
        "source_reference",
        "note",
    ):
        assert field in line


# ==================== 2. 已分配与未分配区分 ====================


def test_ledger_allocated_vs_unallocated(client: TestClient) -> None:
    fx = _mixed_project(client)
    data = _ledger(client, fx["project"])
    grouped = _by_category(data)

    alloc_material = next(
        line for line in grouped["material"] if line["allocation_status"] == "allocated"
    )
    assert alloc_material["wbs_task_id"] == fx["task"]["id"]
    assert alloc_material["wbs_task_code"] == fx["task"]["code"]
    assert alloc_material["wbs_task_name"] == fx["task"]["name"]

    unalloc_material = next(
        line for line in grouped["material"] if line["allocation_status"] == "unallocated"
    )
    assert unalloc_material["wbs_task_id"] is None
    assert unalloc_material["allocation_status_label"] == "未分配"

    assert _summary(data, "material")["allocated_cost"] == "1000.00"
    assert _summary(data, "material")["unallocated_cost"] == "1000.00"
    assert _summary(data, "subcontract")["allocated_cost"] == "600.00"
    assert _summary(data, "subcontract")["unallocated_cost"] == "400.00"


# ==================== 3. 材料冲正后只展示正确净额 ====================


def test_ledger_material_reversed_net(client: TestClient) -> None:
    ctx = _labor_context(client)
    project = ctx["project"]
    chain = _material_chain(client, project, task_id=None, unit_price="100")
    record = _material_record(client, project, chain)
    _reverse_material(client, project, record["id"], "4")

    data = _ledger(client, project)
    line = _by_category(data)["material"][0]
    assert _money(line["amount"]) == Decimal("600.00")
    assert _money(line["material_reversed_amount"]) == Decimal("400.00")
    assert line["valid_status"] == "reversed"
    assert "冲正" in line["valid_status_label"]
    # 冲正记录不重复计入
    assert _summary(data, "material")["project_cost"] == "600.00"


# ==================== 4. 人工费业务日期与登记时间分别保留 ====================


def test_ledger_labor_dates(client: TestClient) -> None:
    fx = _mixed_project(client)
    data = _ledger(client, fx["project"])
    line = _by_category(data)["labor"][0]
    assert line["business_date"] == "2026-03-31"
    assert line["business_date_status"] == "ok"
    assert line["allocation_created_at"]
    assert line["allocation_created_at"][:10] != "2026-03-31"
    assert line["labor_allocation_id"]
    assert line["labor_expense_id"] == fx["ctx"]["expense"]["id"]


# ==================== 5. source_changed 不计入有效成本 ====================


def test_ledger_source_changed_not_counted(client: TestClient) -> None:
    ctx = _labor_context(client, amount="10000.00")
    project = ctx["project"]
    task = _task(client, project, "1", "主体结构")
    _alloc(client, ctx, task["id"], "200.00")
    client.post(f"{BASE}/{project}/cost/expenses/{ctx['expense']['id']}/cancel")

    data = _ledger(client, project)
    line = _by_category(data)["labor"][0]
    assert line["valid_status"] == "source_changed"
    assert line["counted"] is False
    assert line["valid_status_label"] == "来源已变更，不计入有效成本"
    assert _money(line["amount"]) == Decimal("200.00")
    summary = _summary(data, "labor")
    assert summary["project_cost"] == "0.00"
    assert summary["source_changed_cost"] == "200.00"
    assert summary["source_changed_count"] == 1
    assert data["source_changed_labor_cost"] == "200.00"
    assert data["source_changed_labor_count"] == 1


# ==================== 6. 专业分包费只统计已确认科目 ====================


def test_ledger_subcontract_confirmed_only(client: TestClient) -> None:
    fx = _mixed_project(client)
    data = _ledger(client, fx["project"])
    sub_lines = _by_category(data)["subcontract"]
    assert len(sub_lines) == 2
    for line in sub_lines:
        assert line["subcontract_expense_id"]
        assert line["business_date"]
        assert line["subcontract_payee"] is not None
    assert _summary(data, "subcontract")["project_cost"] == "1000.00"


# ==================== 7. draft、cancelled 和其他科目被排除 ====================


def test_ledger_excludes_draft_cancelled_and_other_subjects(client: TestClient) -> None:
    ctx = _labor_context(client)
    project = ctx["project"]
    # 人工费科目已确认支出（非专业分包），不进入分包台账
    _alloc(client, ctx, _task(client, project, "1", "主体")["id"], "100.00")
    _seed_subjects(client, project)
    _party, _contract, payment = _paid_payment(client, project, tag="DR", amount="500.00")
    _convert(client, project, payment["id"])  # draft
    cancelled = _subcontract_expense(client, project, tag="CX", amount="700.00")
    client.post(f"{BASE}/{project}/cost/expenses/{cancelled['expense_id']}/cancel")

    data = _ledger(client, project)
    sub_lines = _by_category(data)["subcontract"]
    assert sub_lines == []
    assert _summary(data, "subcontract")["project_cost"] == "0.00"
    # 人工费仍单独展示
    assert len(_by_category(data)["labor"]) == 1


# ==================== 8. WBS 任务归属正确 ====================


def test_ledger_wbs_task_attribution(client: TestClient) -> None:
    fx = _mixed_project(client)
    data = _ledger(client, fx["project"], wbs_task_id=fx["task"]["id"])
    assert all(line["wbs_task_id"] == fx["task"]["id"] for line in data["lines"])
    assert {line["allocation_status"] for line in data["lines"]} == {"allocated"}
    assert len(data["lines"]) == 3  # 材料 + 人工 + 分包


# ==================== 9. 日期筛选正确 ====================


def test_ledger_date_filter(client: TestClient) -> None:
    fx = _mixed_project(client)
    full = _ledger(client, fx["project"])
    assert len(full["lines"]) == 5

    # 材料 log_date 2026-02-10；人工 2026-03-31；分包 spent_on
    only_feb = _ledger(client, fx["project"], date_from="2026-02-01", date_to="2026-02-28")
    assert only_feb["lines"]
    assert all(line["business_date"] == "2026-02-10" for line in only_feb["lines"])

    only_mar = _ledger(client, fx["project"], date_from="2026-03-01", date_to="2026-03-31")
    assert only_mar["lines"]
    assert all(line["business_date"] == "2026-03-31" for line in only_mar["lines"])


# ==================== 10-11. 类别 / WBS 筛选不改变项目汇总 ====================


def test_ledger_filters_keep_project_totals(client: TestClient) -> None:
    fx = _mixed_project(client)
    full = _ledger(client, fx["project"])
    for params in (
        {"category": "material"},
        {"wbs_task_id": fx["task"]["id"]},
        {"allocation_status": "allocated"},
        {"allocation_status": "unallocated"},
        {"valid_status": "valid"},
        {"keyword": fx["ctx"]["expense"]["code"]},
    ):
        filtered = _ledger(client, fx["project"], **params)
        for key in (
            "project_material_cost",
            "project_labor_cost",
            "project_subcontract_cost",
            "project_actual_cost",
            "allocated_cost",
            "unallocated_cost",
            "source_changed_labor_cost",
            "reconciled",
        ):
            assert filtered[key] == full[key], f"{params} -> {key}"


# ==================== 12. 来源不可用时核对状态不成立 ====================


def test_ledger_source_unavailable(client: TestClient, app: Any) -> None:
    fx = _mixed_project(client)
    service = app.state.actual_cost_service
    original = service._materials.list_all

    def broken(project_id: str) -> Any:
        raise RuntimeError("材料来源暂不可用")

    service._materials.list_all = broken
    try:
        data = _ledger(client, fx["project"])
    finally:
        service._materials.list_all = original

    material = _summary(data, "material")
    assert material["available"] is False
    assert "材料费" in material["reason"]
    assert data["reconciled"] is False
    # 其他来源仍可独立展示
    assert _summary(data, "labor")["available"] is True
    assert _summary(data, "subcontract")["available"] is True
    assert _by_category(data)["subcontract"]


# ==================== 13. 查询前后上游数据快照一致 ====================


def test_ledger_query_is_read_only(client: TestClient) -> None:
    fx = _mixed_project(client)
    project = fx["project"]

    def snapshot() -> tuple[Any, ...]:
        def body(path: str) -> Any:
            payload = client.get(path).json()
            payload.pop("request_id", None)
            return payload

        return (
            body(f"{BASE}/{project}/cost/expenses"),
            body(f"{BASE}/{project}/labor-cost-allocations/records"),
            body(f"{BASE}/{project}/subcontract-wbs-allocations/records"),
            body(f"{BASE}/{project}/wbs"),
        )

    before = snapshot()
    for _ in range(3):
        _ledger(client, project)
    assert snapshot() == before


# ==================== 14. 多记录查询不存在 N+1 仓储访问 ====================


def test_ledger_no_n_plus_one(client: TestClient, app: Any) -> None:
    fx = _mixed_project(client)
    service = app.state.actual_cost_service
    calls: list[str] = []
    original = service._costs.list_expenses

    def counting(project_id: str, **kwargs: Any) -> Any:
        calls.append(project_id)
        return original(project_id, **kwargs)

    service._costs.list_expenses = counting
    try:
        _ledger(client, fx["project"])
    finally:
        service._costs.list_expenses = original
    # 人工费与专业分包各读取一次支出列表（按来源分组，不逐条查询）
    assert len(calls) <= 2


# ==================== 15. 分页无重复、无遗漏，完整汇总不受分页影响 ====================


def test_ledger_pagination_stable_and_complete(client: TestClient) -> None:
    fx = _mixed_project(client)
    full = _ledger(client, fx["project"])
    assert full["total_lines"] == 5

    pages = []
    for page in range(1, 4):
        chunk = _ledger(client, fx["project"], page=page, page_size=2)
        assert chunk["total_lines"] == 5
        assert chunk["page"] == page
        assert chunk["page_size"] == 2
        for key in (
            "project_actual_cost",
            "allocated_cost",
            "unallocated_cost",
            "reconciled",
        ):
            assert chunk[key] == full[key]
        pages.append(chunk["lines"])

    ids = [line["source_record_id"] for chunk in pages for line in chunk]
    assert len(ids) == len(set(ids)) == 5
    assert ids == [line["source_record_id"] for line in full["lines"]]


# ==================== 金额守恒 ====================


def test_ledger_reconciliation(client: TestClient) -> None:
    fx = _mixed_project(client)
    data = _ledger(client, fx["project"])
    assert data["reconciled"] is True
    assert _money(data["project_material_cost"]) == Decimal("2000.00")
    assert _money(data["project_labor_cost"]) == Decimal("100.00")
    assert _money(data["project_subcontract_cost"]) == Decimal("1000.00")
    assert _money(data["project_actual_cost"]) == Decimal("3100.00")
    assert _money(data["allocated_cost"]) + _money(data["unallocated_cost"]) == _money(
        data["project_actual_cost"]
    )
    assert _money(data["allocated_cost"]) == Decimal("1700.00")
    assert _money(data["unallocated_cost"]) == Decimal("1400.00")


def test_ledger_invalid_filter_rejected(client: TestClient) -> None:
    fx = _mixed_project(client)
    bad = client.get(_ledger_url(fx["project"]), params={"category": "unknown"})
    assert bad.status_code >= 400


# ==================== 048-FIX-01：分页参数契约 ====================


def test_ledger_pagination_params_omitted_returns_full(client: TestClient) -> None:
    fx = _mixed_project(client)
    data = _ledger(client, fx["project"])
    assert data["page"] is None
    assert data["page_size"] is None
    assert data["total_lines"] == 5
    assert len(data["lines"]) == 5


def test_ledger_pagination_both_params_ok(client: TestClient) -> None:
    fx = _mixed_project(client)
    data = _ledger(client, fx["project"], page=2, page_size=2)
    assert data["page"] == 2
    assert data["page_size"] == 2
    assert data["total_lines"] == 5
    assert len(data["lines"]) == 2


@pytest.mark.parametrize("params", [{"page": 1}, {"page_size": 2}])
def test_ledger_pagination_partial_params_rejected(
    client: TestClient, params: dict[str, Any]
) -> None:
    fx = _mixed_project(client)
    response = client.get(_ledger_url(fx["project"]), params=params)
    assert 400 <= response.status_code < 500
    body = response.json()
    assert "同时提供" in str(body) or "同时省略" in str(body)


def test_ledger_pagination_keeps_summary_consistent(client: TestClient) -> None:
    fx = _mixed_project(client)
    full = _ledger(client, fx["project"])
    chunk = _ledger(client, fx["project"], page=1, page_size=2)
    for key in (
        "categories",
        "total_lines",
        "project_material_cost",
        "project_labor_cost",
        "project_subcontract_cost",
        "project_actual_cost",
        "allocated_cost",
        "unallocated_cost",
        "source_changed_labor_cost",
        "reconciled",
    ):
        assert chunk[key] == full[key]
    assert _money(chunk["allocated_cost"]) + _money(chunk["unallocated_cost"]) == _money(
        chunk["project_actual_cost"]
    )


def test_ledger_valid_status_corrected_filters_only_corrected(client: TestClient) -> None:
    ctx = _labor_context(client)
    project = ctx["project"]
    task = _task(client, project, "1", "主体结构")
    corrected = _subcontract_expense(client, project, tag="CO", amount="800.00")
    _allocate(client, project, corrected["expense_id"], task["id"])
    client.post(
        f"{BASE}/{project}/cost/expenses/{corrected['expense_id']}/corrections",
        json={"corrected_amount": "600.00", "reason": "结算调整"},
    )
    plain = _subcontract_expense(client, project, tag="PL", amount="300.00")
    _allocate(client, project, plain["expense_id"], task["id"])

    data = _ledger(client, project, valid_status="corrected")
    assert len(data["lines"]) == 1
    assert data["lines"][0]["valid_status"] == "corrected"
    assert data["lines"][0]["source_record_id"] == corrected["expense_id"]
    assert _money(data["lines"][0]["amount"]) == Decimal("600.00")

    reversed_only = _ledger(client, project, valid_status="reversed")
    assert reversed_only["lines"] == []
