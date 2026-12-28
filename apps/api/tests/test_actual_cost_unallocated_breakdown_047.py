"""P1-INTEGRATION-047：项目级 WBS 未分配实际成本明细穿透。

全部通过真实 ``create_app()`` + ``TestClient`` 调用：

* ``GET /projects/{id}/actual-costs/wbs-tree/unallocated-breakdown``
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
    _actual,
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


def _unallocated_url(project_id: str) -> str:
    return f"{_actual(project_id)}/unallocated-breakdown"


def _unallocated(
    client: TestClient, project_id: str, category: str | None = None
) -> dict[str, Any]:
    params = {"category": category} if category else None
    return dict(_data(client.get(_unallocated_url(project_id), params=params)))


def _categories(data: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = {"material": [], "labor": [], "subcontract": []}
    for line in data["lines"]:
        grouped[line["category"]].append(line)
    return grouped


def _category(data: dict[str, Any], category: str) -> dict[str, Any]:
    return next(item for item in data["categories"] if item["category"] == category)


# ==================== 1. 未分配材料明细 ====================


def test_unallocated_material_line(client: TestClient) -> None:
    ctx = _labor_context(client)
    project = ctx["project"]
    chain = _material_chain(client, project, task_id=None, unit_price="100")
    record = _material_record(client, project, chain)

    data = _unallocated(client, project)
    lines = _categories(data)["material"]
    assert len(lines) == 1
    line = lines[0]
    assert line["material_allocation_id"] == record["id"]
    assert line["material_log_no"]
    assert isinstance(line["material_log_no"], str)
    assert line["material_log_date"] == "2026-02-10"
    assert line["material_code"]
    assert line["material_name"]
    assert line["material_specification"] is not None
    assert _money(line["amount"]) == Decimal("1000.00")
    assert line["unallocated_reason"] == "NO_WBS_ALLOCATION"
    assert line["unallocated_reason_label"]
    assert line["valid_status"] == "valid"
    assert line["counted"] is True
    assert _money(_category(data, "material")["unallocated_cost"]) == Decimal("1000.00")


# ==================== 2. 材料冲正后未分配净额 ====================


def test_unallocated_material_reversed_net(client: TestClient) -> None:
    ctx = _labor_context(client)
    project = ctx["project"]
    chain = _material_chain(client, project, task_id=None, unit_price="100")
    record = _material_record(client, project, chain)
    _reverse_material(client, project, record["id"], "4")

    data = _unallocated(client, project)
    line = _categories(data)["material"][0]
    assert _money(line["amount"]) == Decimal("600.00")
    assert _money(line["material_reversed_amount"]) == Decimal("400.00")
    assert line["valid_status"] == "reversed"
    assert "冲正" in line["valid_status_label"]
    assert _money(_category(data, "material")["unallocated_cost"]) == Decimal("600.00")


# ==================== 3. 有有效 WBS 归集的材料不进入未分配 ====================


def test_allocated_material_not_in_unallocated(client: TestClient) -> None:
    ctx = _labor_context(client)
    project = ctx["project"]
    task = _task(client, project, "1", "主体结构")
    chain = _material_chain(client, project, task_id=task["id"], unit_price="100")
    _material_record(client, project, chain)

    data = _unallocated(client, project)
    assert _categories(data)["material"] == []
    assert _category(data, "material")["unallocated_cost"] == "0.00"
    assert _category(data, "material")["unallocated_count"] == 0


# ==================== 4. 未分配人工费日期语义 ====================


def test_unallocated_labor_date_semantics(client: TestClient, app: Any) -> None:
    ctx = _labor_context(client, amount="10000.00")
    project = ctx["project"]
    task = _task(client, project, "1", "主体结构")
    _alloc(client, ctx, task["id"], "333.33")
    # 删除 WBS 任务 → 人工费分摊记录失去有效归属，成为未分配
    app.state.task_repository.delete(project, task["id"])

    data = _unallocated(client, project)
    line = _categories(data)["labor"][0]
    assert line["business_date"] == "2026-03-31"
    assert line["business_date_status"] == "ok"
    assert line["allocation_created_at"]
    assert line["allocation_created_at"][:10] != "2026-03-31"
    assert line["labor_allocation_id"]
    assert line["labor_expense_id"] == ctx["expense"]["id"]
    assert line["labor_expense_code"] == ctx["expense"]["code"]
    assert line["labor_expense_name"] == ctx["expense"]["name"]
    assert _money(line["amount"]) == Decimal("333.33")
    assert line["counted"] is True
    assert line["unallocated_reason"] == "WBS_ALLOCATION_INVALID"


# ==================== 5. source_changed 人工费保留但不计入有效未分配金额 ====================


def test_source_changed_labor_not_counted(client: TestClient, app: Any) -> None:
    ctx = _labor_context(client, amount="10000.00")
    project = ctx["project"]
    task = _task(client, project, "1", "主体结构")
    _alloc(client, ctx, task["id"], "200.00")
    # 取消来源支出 → 分摊记录标记 source_changed
    client.post(f"{BASE}/{project}/cost/expenses/{ctx['expense']['id']}/cancel")

    data = _unallocated(client, project)
    line = _categories(data)["labor"][0]
    assert line["valid_status"] == "source_changed"
    assert line["counted"] is False
    assert line["unallocated_reason"] == "SOURCE_CHANGED"
    assert _money(line["amount"]) == Decimal("200.00")
    # 有效未分配金额为 0，单独披露来源已变更金额
    summary = _category(data, "labor")
    assert _money(summary["unallocated_cost"]) == Decimal("0.00")
    assert _money(summary["source_changed_cost"]) == Decimal("200.00")
    assert summary["source_changed_count"] == 1


# ==================== 6. 已确认且未归集的专业分包费 ====================


def test_unallocated_subcontract(client: TestClient) -> None:
    ctx = _labor_context(client)
    project = ctx["project"]
    sub = _subcontract_expense(client, project, tag="UN1", amount="900.00")

    data = _unallocated(client, project)
    line = _categories(data)["subcontract"][0]
    assert line["subcontract_expense_id"] == sub["expense_id"]
    assert line["subcontract_expense_code"]
    assert line["subcontract_expense_name"]
    assert line["business_date"]
    assert _money(line["amount"]) == Decimal("900.00")
    assert line["subcontract_payee"] is not None
    assert line["subcontract_allocation_status"] == "unallocated"
    assert line["unallocated_reason"] == "NO_WBS_ALLOCATION"
    assert _money(_category(data, "subcontract")["unallocated_cost"]) == Decimal("900.00")


# ==================== 7. 已归集专业分包费不进入未分配 ====================


def test_allocated_subcontract_not_in_unallocated(client: TestClient) -> None:
    ctx = _labor_context(client)
    project = ctx["project"]
    task = _task(client, project, "1", "主体结构")
    sub = _subcontract_expense(client, project, tag="AL1", amount="900.00")
    _allocate(client, project, sub["expense_id"], task["id"])

    data = _unallocated(client, project)
    assert _categories(data)["subcontract"] == []
    assert _category(data, "subcontract")["unallocated_cost"] == "0.00"


# ==================== 8. draft / cancelled / 非专业分包科目不进入未分配 ====================


def test_draft_cancelled_and_other_subjects_excluded(client: TestClient) -> None:
    ctx = _labor_context(client)
    project = ctx["project"]
    # draft 分包支出（未确认）
    _seed_subjects(client, project)
    _party, _contract, payment = _paid_payment(client, project, tag="DR2", amount="500.00")
    _convert(client, project, payment["id"])
    # cancelled 分包支出
    cancelled = _subcontract_expense(client, project, tag="CX2", amount="700.00")
    client.post(f"{BASE}/{project}/cost/expenses/{cancelled['expense_id']}/cancel")
    # 人工费科目支出（非专业分包）
    # 人工费 ctx 的支出是 labor 科目且已确认，不应出现在分包未分配中

    data = _unallocated(client, project)
    assert _categories(data)["subcontract"] == []


# ==================== 9. 三类成本守恒 ====================


def test_unallocated_conservation(client: TestClient) -> None:
    ctx = _labor_context(client, amount="10000.00")
    project = ctx["project"]
    task = _task(client, project, "1", "主体结构")
    _alloc(client, ctx, task["id"], "100.00")
    # 已分配材料
    alloc_chain = _material_chain(client, project, task_id=task["id"], unit_price="100")
    _material_record(client, project, alloc_chain)
    # 未分配材料
    unalloc_chain = _material_chain(client, project, task_id=None, unit_price="100")
    _material_record(client, project, unalloc_chain)
    # 已归集分包
    sub_alloc = _subcontract_expense(client, project, tag="CA", amount="600.00")
    _allocate(client, project, sub_alloc["expense_id"], task["id"])
    # 未归集分包
    _subcontract_expense(client, project, tag="CU", amount="400.00")

    data = _unallocated(client, project)
    assert data["project_consistent"] is True
    assert _money(data["project_material_cost"]) == Decimal("2000.00")
    assert _money(data["project_labor_cost"]) == Decimal("100.00")
    assert _money(data["project_subcontract_cost"]) == Decimal("1000.00")
    assert _money(data["project_actual_cost"]) == Decimal("3100.00")
    assert _money(data["project_wbs_allocated_cost"]) + _money(
        data["project_wbs_unallocated_cost"]
    ) == _money(data["project_actual_cost"])
    for summary in data["categories"]:
        assert summary["conserved"] is True
        assert _money(summary["allocated_cost"]) + _money(summary["unallocated_cost"]) == _money(
            summary["project_cost"]
        )


# ==================== 10. 单一来源不可用时其余来源照常返回 ====================


def test_single_source_unavailable(client: TestClient, app: Any) -> None:
    ctx = _labor_context(client)
    project = ctx["project"]
    chain = _material_chain(client, project, task_id=None, unit_price="100")
    _material_record(client, project, chain)
    _subcontract_expense(client, project, tag="UA", amount="300.00")

    service = app.state.actual_cost_service
    original = service._materials.list_all

    def broken(project_id: str) -> Any:
        raise RuntimeError("材料来源暂不可用")

    service._materials.list_all = broken
    try:
        data = _unallocated(client, project)
    finally:
        service._materials.list_all = original

    material = _category(data, "material")
    assert material["available"] is False
    assert "材料费" in material["reason"]
    # 其余来源照常返回
    assert _category(data, "subcontract")["available"] is True
    assert len(_categories(data)["subcontract"]) == 1
    assert data["project_consistent"] is False


# ==================== 11. 查询只读 ====================


def test_unallocated_query_is_read_only(client: TestClient) -> None:
    ctx = _labor_context(client, amount="10000.00")
    project = ctx["project"]
    task = _task(client, project, "1", "主体结构")
    _alloc(client, ctx, task["id"], "88.00")
    chain = _material_chain(client, project, task_id=None, unit_price="100")
    _material_record(client, project, chain)
    _subcontract_expense(client, project, tag="RO1", amount="200.00")

    def snapshot() -> tuple[Any, ...]:
        def body(path: str) -> Any:
            payload = client.get(path).json()
            payload.pop("request_id", None)
            return payload

        return (
            body(f"{BASE}/{project}/cost/expenses"),
            body(f"{BASE}/{project}/labor-cost-allocations/records"),
            body(f"{BASE}/{project}/wbs"),
        )

    before = snapshot()
    for _ in range(3):
        _unallocated(client, project)
    assert snapshot() == before


# ==================== 12. 不逐条查询 ====================


def test_unallocated_no_n_plus_one(client: TestClient, app: Any) -> None:
    ctx = _labor_context(client, amount="10000.00")
    project = ctx["project"]
    task = _task(client, project, "1", "主体结构")
    _alloc(client, ctx, task["id"], "10.00")
    _alloc(client, ctx, task["id"], "20.00")
    app.state.task_repository.delete(project, task["id"])

    service = app.state.actual_cost_service
    calls: list[str] = []
    original = service._labor.list_records

    def counting(project_id: str, **kwargs: Any) -> Any:
        calls.append(project_id)
        return original(project_id, **kwargs)

    service._labor.list_records = counting
    try:
        _unallocated(client, project)
    finally:
        service._labor.list_records = original
    assert len(calls) == 1


# ==================== 分类筛选不影响汇总 ====================


def test_category_filter_keeps_totals(client: TestClient) -> None:
    ctx = _labor_context(client)
    project = ctx["project"]
    chain = _material_chain(client, project, task_id=None, unit_price="100")
    _material_record(client, project, chain)
    _subcontract_expense(client, project, tag="FL", amount="300.00")

    full = _unallocated(client, project)
    filtered = _unallocated(client, project, category="material")
    assert [line["category"] for line in filtered["lines"]] == ["material"]
    assert _money(filtered["project_actual_cost"]) == _money(full["project_actual_cost"])
    assert _money(filtered["project_wbs_unallocated_cost"]) == _money(
        full["project_wbs_unallocated_cost"]
    )
    assert filtered["project_consistent"] is True

    bad = client.get(_unallocated_url(project), params={"category": "unknown"})
    assert bad.status_code >= 400
