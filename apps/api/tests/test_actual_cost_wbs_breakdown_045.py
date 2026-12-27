"""P1-INTEGRATION-045：WBS 节点综合实际成本明细穿透与跨来源核对。

全部通过真实 ``create_app()`` + ``TestClient`` 调用 API：

* ``GET /projects/{id}/actual-costs/wbs-tree/nodes/{task_id}/breakdown``

覆盖：三类成本分类与金额、直接成本与后代汇总分离、父子不重复计入项目总额、未分配成本不进入
节点明细、draft/cancelled/冲正/更正遵循各模块有效性规则、专业分包费更换归属、同一来源不重复、
查询只读、单一来源不可用时其余照常展示并给出原因。
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app
from tests.test_actual_cost_subcontract_043 import (
    _confirm,
    _convert,
    _paid_payment,
    _seed_subjects,
)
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
    _tree,
)

BASE = "/api/v1/projects"


@pytest.fixture()
def app() -> Any:
    get_settings.cache_clear()
    return create_app()


@pytest.fixture()
def client(app: Any) -> TestClient:
    return TestClient(app)


def _money(value: str | Decimal) -> Decimal:
    return Decimal(str(value))


def _breakdown_url(project_id: str, task_id: str) -> str:
    return f"{_actual(project_id)}/nodes/{task_id}/breakdown"


def _breakdown(client: TestClient, project_id: str, task_id: str) -> dict[str, Any]:
    return dict(_data(client.get(_breakdown_url(project_id, task_id))))


def _categories(breakdown: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = {"material": [], "labor": [], "subcontract": []}
    for line in breakdown["lines"]:
        grouped[line["category"]].append(line)
    return grouped


def _subcontract_expense(
    client: TestClient, project_id: str, *, tag: str, amount: str
) -> dict[str, Any]:
    _seed_subjects(client, project_id)
    _party, _contract, payment = _paid_payment(client, project_id, tag=tag, amount=amount)
    record = _convert(client, project_id, payment["id"])
    _confirm(client, project_id, record["expense_id"])
    return {"expense_id": record["expense_id"], "amount": amount}


# ==================== 1. 三类成本分类与金额 ====================


def test_breakdown_three_categories_with_amounts(client: TestClient) -> None:
    ctx = _labor_context(client, amount="10000.00")
    project = ctx["project"]
    task = _task(client, project, "1", "主体结构")
    _alloc(client, ctx, task["id"], "333.33")
    chain = _material_chain(client, project, task_id=task["id"], unit_price="100")
    _material_record(client, project, chain)
    sub = _subcontract_expense(client, project, tag="BD1", amount="600.00")
    _allocate(client, project, sub["expense_id"], task["id"])

    breakdown = _breakdown(client, project, task["id"])
    grouped = _categories(breakdown)
    assert len(grouped["material"]) == 1
    assert len(grouped["labor"]) == 1
    assert len(grouped["subcontract"]) == 1

    material_line = grouped["material"][0]
    assert material_line["category_label"] == "材料费"
    assert _money(material_line["amount"]) == Decimal("1000.00")
    assert material_line["business_date"] == "2026-02-10"
    assert material_line["source_record_id"]
    assert material_line["material_log_no"]

    labor_line = grouped["labor"][0]
    assert _money(labor_line["amount"]) == Decimal("333.33")
    assert labor_line["source_code"] == ctx["expense"]["code"]
    assert labor_line["valid_status"] == "valid"
    assert labor_line["counted"] is True

    subcontract_line = grouped["subcontract"][0]
    assert _money(subcontract_line["amount"]) == Decimal("600.00")
    assert subcontract_line["business_date"]
    assert subcontract_line["subcontract_expense_id"] == sub["expense_id"]
    assert subcontract_line["subcontract_allocation_record_id"]

    totals = breakdown["totals"]
    assert _money(totals["direct_material_cost"]) == Decimal("1000.00")
    assert _money(totals["direct_labor_cost"]) == Decimal("333.33")
    assert _money(totals["direct_subcontract_cost"]) == Decimal("600.00")
    assert _money(totals["direct_actual_cost"]) == Decimal("1933.33")
    assert totals["direct_balanced"] is True
    assert totals["direct_line_count"] == 3
    # 明细行金额之和与直接合计一致
    assert sum(_money(line["amount"]) for line in breakdown["lines"]) == _money(
        totals["direct_actual_cost"]
    )
    assert breakdown["project_consistent"] is True


# ==================== 2-3. 直接成本与后代汇总分离、父子不重复 ====================


def test_breakdown_direct_vs_descendant(client: TestClient) -> None:
    ctx = _labor_context(client, amount="10000.00")
    project = ctx["project"]
    parent = _task(client, project, "1", "项目")
    child = _task(client, project, "1.1", "主体", parent["id"])
    _alloc(client, ctx, parent["id"], "100.00")
    _alloc(client, ctx, child["id"], "200.00")

    parent_view = _breakdown(client, project, parent["id"])
    assert len(parent_view["lines"]) == 1
    assert _money(parent_view["lines"][0]["amount"]) == Decimal("100.00")
    assert _money(parent_view["totals"]["direct_actual_cost"]) == Decimal("100.00")
    assert _money(parent_view["totals"]["descendant_actual_cost"]) == Decimal("200.00")
    assert _money(parent_view["totals"]["total_actual_cost"]) == Decimal("300.00")
    assert [item["wbs_task_id"] for item in parent_view["descendants"]] == [child["id"]]

    child_view = _breakdown(client, project, child["id"])
    assert _money(child_view["totals"]["direct_actual_cost"]) == Decimal("200.00")
    assert _money(child_view["totals"]["descendant_actual_cost"]) == Decimal("0.00")
    assert child_view["descendants"] == []

    # 项目总额不因父子层级重复累计
    tree = _tree(client, project)
    assert _money(tree["project_actual_cost"]) == Decimal("300.00")
    assert _money(parent_view["project_actual_cost"]) == Decimal("300.00")
    assert parent_view["project_consistent"] is True


# ==================== 4. 未分配成本不进入节点明细 ====================


def test_unallocated_cost_not_in_node_breakdown(client: TestClient) -> None:
    ctx = _labor_context(client, amount="10000.00")
    project = ctx["project"]
    task = _task(client, project, "1", "主体结构")
    _alloc(client, ctx, task["id"], "50.00")
    unassigned = _material_chain(client, project, task_id=None, unit_price="300")
    _material_record(client, project, unassigned)
    extra = _labor_context(client, amount="5000.00")
    # 第二个项目的人工费不计入本项目
    _alloc(client, extra, _task(client, extra["project"], "9", "外部")["id"], "10.00")

    breakdown = _breakdown(client, project, task["id"])
    assert [line["category"] for line in breakdown["lines"]] == ["labor"]
    assert _money(breakdown["totals"]["direct_actual_cost"]) == Decimal("50.00")
    assert _money(breakdown["project_wbs_unallocated_cost"]) > Decimal("0.00")
    assert breakdown["project_consistent"] is True


# ==================== 5. draft / cancelled / 冲正 / 更正 ====================


def test_breakdown_respects_lifecycle_rules(client: TestClient) -> None:
    ctx = _labor_context(client, amount="10000.00")
    project = ctx["project"]
    task = _task(client, project, "1", "主体结构")
    chain = _material_chain(client, project, task_id=task["id"], unit_price="100")
    record = _material_record(client, project, chain)
    _reverse_material(client, project, str(record["id"]), "4")

    sub = _subcontract_expense(client, project, tag="LC", amount="2000.00")
    _allocate(client, project, sub["expense_id"], task["id"])
    client.post(
        f"{BASE}/{project}/cost/expenses/{sub['expense_id']}/corrections",
        json={"corrected_amount": "1600.00", "reason": "结算调整"},
    )

    # draft 支出：未确认前不得出现
    _seed_subjects(client, project)
    _party, _contract, payment = _paid_payment(client, project, tag="DR", amount="900.00")
    draft = _convert(client, project, payment["id"])
    _allocate(client, project, draft["expense_id"], task["id"])

    # cancelled 支出：取消后从明细移除
    cancelled = _subcontract_expense(client, project, tag="CX", amount="700.00")
    _allocate(client, project, cancelled["expense_id"], task["id"])
    client.post(f"{BASE}/{project}/cost/expenses/{cancelled['expense_id']}/cancel")

    breakdown = _breakdown(client, project, task["id"])
    grouped = _categories(breakdown)

    material_line = grouped["material"][0]
    assert _money(material_line["amount"]) == Decimal("600.00")
    assert material_line["valid_status"] == "reversed"
    assert _money(material_line["material_reversed_amount"]) == Decimal("400.00")

    sub_lines = grouped["subcontract"]
    assert len(sub_lines) == 1
    assert _money(sub_lines[0]["amount"]) == Decimal("1600.00")
    assert sub_lines[0]["valid_status"] == "corrected"
    assert sub_lines[0]["subcontract_expense_id"] == sub["expense_id"]

    assert _money(breakdown["totals"]["direct_subcontract_cost"]) == Decimal("1600.00")
    assert _money(breakdown["totals"]["direct_actual_cost"]) == Decimal("2200.00")


# ==================== 6. 专业分包费更换归属 ====================


def test_breakdown_after_reallocate(client: TestClient) -> None:
    ctx = _labor_context(client, amount="10000.00")
    project = ctx["project"]
    first = _task(client, project, "1", "主体结构")
    second = _task(client, project, "2", "装饰装修")
    sub = _subcontract_expense(client, project, tag="MV", amount="3000.00")
    original = _allocate(client, project, sub["expense_id"], first["id"])["record"]
    changed = _allocate(client, project, sub["expense_id"], second["id"], note="归集更正")["record"]

    first_view = _breakdown(client, project, first["id"])
    assert _categories(first_view)["subcontract"] == []
    assert _money(first_view["totals"]["direct_actual_cost"]) == Decimal("0.00")

    second_view = _breakdown(client, project, second["id"])
    assert len(_categories(second_view)["subcontract"]) == 1
    assert _money(second_view["totals"]["direct_subcontract_cost"]) == Decimal("3000.00")
    assert second_view["lines"][0]["subcontract_allocation_record_id"] == changed["id"]
    assert second_view["lines"][0]["subcontract_operation"] == "reallocate"

    history = _data(
        client.get(
            f"{BASE}/{project}/subcontract-wbs-allocations/records?expense_id={sub['expense_id']}"
        )
    )
    assert {item["id"] for item in history} == {original["id"], changed["id"]}
    superseded = next(item for item in history if item["id"] == original["id"])
    assert superseded["superseded"] is True


# ==================== 7. 同一来源不重复 ====================


def test_no_duplicate_source_lines(client: TestClient) -> None:
    ctx = _labor_context(client, amount="10000.00")
    project = ctx["project"]
    task = _task(client, project, "1", "主体结构")
    _alloc(client, ctx, task["id"], "120.00")
    chain = _material_chain(client, project, task_id=task["id"], unit_price="100")
    _material_record(client, project, chain)
    sub = _subcontract_expense(client, project, tag="DP", amount="500.00")
    _allocate(client, project, sub["expense_id"], task["id"])

    breakdown = _breakdown(client, project, task["id"])
    record_ids = [(line["category"], line["source_record_id"]) for line in breakdown["lines"]]
    assert len(record_ids) == len(set(record_ids)) == 3
    # 重复查询不产生额外明细
    again = _breakdown(client, project, task["id"])
    assert [line["source_record_id"] for line in again["lines"]] == [
        line["source_record_id"] for line in breakdown["lines"]
    ]


# ==================== 8. 查询只读 ====================


def test_breakdown_query_is_read_only(client: TestClient) -> None:
    ctx = _labor_context(client, amount="10000.00")
    project = ctx["project"]
    task = _task(client, project, "1", "主体结构")
    _alloc(client, ctx, task["id"], "88.00")
    sub = _subcontract_expense(client, project, tag="RO", amount="400.00")
    _allocate(client, project, sub["expense_id"], task["id"])

    def snapshot() -> tuple[Any, ...]:
        def body(path: str) -> Any:
            payload = client.get(path).json()
            payload.pop("request_id", None)
            return payload

        return (
            body(f"{BASE}/{project}/cost/expenses"),
            body(f"{BASE}/{project}/subcontract-wbs-allocations/records"),
            body(f"{BASE}/{project}/labor-cost-allocations/records"),
            body(f"{BASE}/{project}/wbs"),
        )

    before = snapshot()
    for _ in range(3):
        _breakdown(client, project, task["id"])
    assert snapshot() == before


# ==================== 10. 单一来源不可用时其余照常展示 ====================


class _BrokenLaborSource:
    """模拟人工费来源不可用：其余来源仍应正常返回。"""

    def __init__(self, inner: Any) -> None:
        self._inner = inner

    def list_records(self, *args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("人工费来源暂不可用")

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)


def test_single_source_unavailable_reported(client: TestClient, app: Any) -> None:
    ctx = _labor_context(client, amount="10000.00")
    project = ctx["project"]
    task = _task(client, project, "1", "主体结构")
    _alloc(client, ctx, task["id"], "150.00")
    chain = _material_chain(client, project, task_id=task["id"], unit_price="100")
    _material_record(client, project, chain)
    sub = _subcontract_expense(client, project, tag="UN", amount="250.00")
    _allocate(client, project, sub["expense_id"], task["id"])

    service = app.state.actual_cost_service
    original = service._labor
    service._labor = _BrokenLaborSource(original)
    try:
        response = client.get(_breakdown_url(project, task["id"]))
    finally:
        service._labor = original

    assert response.status_code == 503, response.text
    detail = response.json()["error"]
    assert "人工费" in detail["message"]
    assert "不可用" in detail["message"]

    # 其余来源不受影响：正常请求仍能完整返回三类明细
    breakdown = _breakdown(client, project, task["id"])
    statuses = {item["category"]: item for item in breakdown["sources"]}
    assert statuses["labor"]["available"] is True
    assert statuses["material"]["available"] is True
    assert statuses["subcontract"]["available"] is True
    assert breakdown["totals"]["direct_balanced"] is True


def test_partial_source_failure_keeps_other_lines(client: TestClient, app: Any) -> None:
    """单条人工明细不可解析时：其余来源照常返回，人工费来源标注不可用且不宣称核对成功。"""
    ctx = _labor_context(client, amount="10000.00")
    project = ctx["project"]
    task = _task(client, project, "1", "主体结构")
    _alloc(client, ctx, task["id"], "150.00")
    chain = _material_chain(client, project, task_id=task["id"], unit_price="100")
    _material_record(client, project, chain)
    sub = _subcontract_expense(client, project, tag="PT", amount="250.00")
    _allocate(client, project, sub["expense_id"], task["id"])

    service = app.state.actual_cost_service
    original = service._labor_breakdown_line

    def broken_line(row: Any) -> Any:
        raise ValueError("人工分摊记录缺少必要字段")

    service._labor_breakdown_line = broken_line
    try:
        breakdown = _breakdown(client, project, task["id"])
    finally:
        service._labor_breakdown_line = original

    statuses = {item["category"]: item for item in breakdown["sources"]}
    assert statuses["labor"]["available"] is False
    assert "人工费" in statuses["labor"]["reason"]
    assert statuses["material"]["available"] is True
    assert statuses["subcontract"]["available"] is True

    categories = [line["category"] for line in breakdown["lines"]]
    assert sorted(categories) == ["material", "subcontract"]
    # 人工明细不可用：不宣称核对成立
    assert breakdown["totals"]["direct_balanced"] is False
    assert breakdown["totals"]["direct_line_count"] == 2

    # 恢复后金额完全一致
    restored = _breakdown(client, project, task["id"])
    assert restored["totals"]["direct_balanced"] is True
    assert _money(restored["totals"]["direct_actual_cost"]) == Decimal("1400.00")


# ==================== 不存在的节点 ====================


def test_breakdown_with_all_categories_and_descendant(client: TestClient) -> None:
    ctx = _labor_context(client, amount="10000.00")
    project = ctx["project"]
    parent = _task(client, project, "1", "项目")
    child = _task(client, project, "1.1", "主体", parent["id"])
    _alloc(client, ctx, parent["id"], "400.00")
    _alloc(client, ctx, child["id"], "100.00")
    chain = _material_chain(client, project, task_id=parent["id"], unit_price="50")
    _material_record(client, project, chain)
    child_chain = _material_chain(client, project, task_id=child["id"], unit_price="20")
    _material_record(client, project, child_chain)
    sub = _subcontract_expense(client, project, tag="AL", amount="900.00")
    _allocate(client, project, sub["expense_id"], parent["id"])

    view = _breakdown(client, project, parent["id"])
    totals = view["totals"]
    assert _money(totals["direct_material_cost"]) == Decimal("500.00")
    assert _money(totals["direct_labor_cost"]) == Decimal("400.00")
    assert _money(totals["direct_subcontract_cost"]) == Decimal("900.00")
    assert _money(totals["direct_actual_cost"]) == Decimal("1800.00")
    assert _money(totals["descendant_material_cost"]) == Decimal("200.00")
    assert _money(totals["descendant_labor_cost"]) == Decimal("100.00")
    assert _money(totals["descendant_actual_cost"]) == Decimal("300.00")
    assert _money(totals["total_actual_cost"]) == Decimal("2100.00")
    assert totals["direct_balanced"] is True
    assert _money(view["project_actual_cost"]) == Decimal("2100.00")
    assert view["project_consistent"] is True
    # 直接明细只含本节点自身的 3 条记录
    assert totals["direct_line_count"] == 3


def test_unknown_node_rejected(client: TestClient) -> None:
    ctx = _labor_context(client)
    _error = client.get(f"{_actual(ctx['project'])}/nodes/no-such-task/breakdown")
    assert _error.status_code == 404
    assert "WBS 任务" in _error.json()["error"]["message"]
