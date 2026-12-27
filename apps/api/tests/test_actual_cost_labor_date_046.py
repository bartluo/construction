"""P1-INTEGRATION-046：人工费 WBS 明细业务日期语义修正。

人工费穿透明细的 ``business_date`` 改为来源成本支出的 ``spent_on``（业务发生日期），
``allocation_created_at`` 保留人工费分摊登记时间。全部通过真实 ``create_app()`` + ``TestClient``。
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app
from tests.test_actual_cost_subcontract_wbs_044 import _allocate
from tests.test_actual_cost_tree import (
    _alloc,
    _data,
    _labor_context,
    _material_chain,
    _material_record,
    _task,
)
from tests.test_actual_cost_wbs_breakdown_045 import (
    _breakdown,
    _categories,
    _money,
    _subcontract_expense,
)

BASE = "/api/v1/projects"


@pytest.fixture()
def app() -> Any:
    get_settings.cache_clear()
    return create_app()


@pytest.fixture()
def client(app: Any) -> TestClient:
    return TestClient(app)


def _labor_lines(breakdown: dict[str, Any]) -> list[dict[str, Any]]:
    return _categories(breakdown)["labor"]


# ==================== 1-2. 业务日期取 spent_on，登记时间保留 created_at ====================


def test_labor_business_date_uses_source_expense_spent_on(client: TestClient) -> None:
    ctx = _labor_context(client, amount="10000.00")
    project = ctx["project"]
    task = _task(client, project, "1", "主体结构")
    _alloc(client, ctx, task["id"], "333.33")

    breakdown = _breakdown(client, project, task["id"])
    line = _labor_lines(breakdown)[0]

    # 业务日期 = 来源支出 spent_on（2026-03-31），不是分摊登记日期
    assert line["business_date"] == "2026-03-31"
    assert line["business_date_status"] == "ok"
    assert line["business_date"] != line["allocation_created_at"][:10]

    # 分摊登记时间保留，且为分摊记录 created_at 的完整 ISO 时间（与来源支出日期不同）
    assert line["allocation_created_at"]
    assert line["allocation_created_at"][:10] != "2026-03-31"
    created_at = _alloc_record_created_at(client, project, task["id"])
    assert line["allocation_created_at"].replace("+00:00", "Z") == created_at
    # 金额与有效性口径不变
    assert _money(line["amount"]) == Decimal("333.33")
    assert line["valid_status"] == "valid"
    assert line["counted"] is True


def _alloc_record_created_at(client: TestClient, project_id: str, task_id: str) -> str:
    rows = _data(
        client.get(f"{BASE}/{project_id}/labor-cost-allocations/records?wbs_task_id={task_id}")
    )
    return str(rows[0]["created_at"])


# ==================== 3. 多条分摊关联同一支出时业务日期一致 ====================


def test_multiple_allocations_same_expense_share_business_date(client: TestClient) -> None:
    ctx = _labor_context(client, amount="10000.00")
    project = ctx["project"]
    first = _task(client, project, "1", "主体结构")
    second = _task(client, project, "2", "装饰装修")
    _alloc(client, ctx, first["id"], "100.00")
    _alloc(client, ctx, second["id"], "200.00")

    first_line = _labor_lines(_breakdown(client, project, first["id"]))[0]
    second_line = _labor_lines(_breakdown(client, project, second["id"]))[0]
    assert first_line["business_date"] == second_line["business_date"] == "2026-03-31"


# ==================== 4-5. 来源支出不存在 / 日期不可用 ====================


def test_missing_source_expense_does_not_fake_business_date(client: TestClient) -> None:
    ctx = _labor_context(client, amount="10000.00")
    project = ctx["project"]
    task = _task(client, project, "1", "主体结构")
    _alloc(client, ctx, task["id"], "150.00")

    # 删除来源支出：分摊记录保留，但业务日期不得伪造
    service = client.app.state.actual_cost_service  # type: ignore[attr-defined]
    expenses = service._costs._expense_bucket(project)
    expenses.pop(ctx["expense"]["id"], None)

    breakdown = _breakdown(client, project, task["id"])
    line = _labor_lines(breakdown)[0]
    assert line["business_date"] == ""
    assert line["business_date_status"] == "empty"
    assert "日期不可用" in line["note"] or "缺失" in line["note"]
    assert line["allocation_created_at"]
    # 金额口径不变：来源支出已不存在 → 按既有规则标记 source_changed、不计入有效成本
    assert line["valid_status"] == "source_changed"
    assert line["counted"] is False
    assert _money(breakdown["totals"]["direct_labor_cost"]) == Decimal("0.00")


def test_unparseable_source_date_marked_unavailable() -> None:
    """日期解析函数对不可解析 / 缺失输入的明确标记（API 数据源 spent_on 为 date 类型，
    不可解析场景通过函数级验证；来源支出不存在场景由上方 API 用例覆盖）。"""
    from app.modules.actual_cost import _resolve_business_date

    assert _resolve_business_date("not-a-date") == (
        "",
        "invalid",
        "来源支出日期不可解析（not-a-date），业务日期不可用",
    )
    assert _resolve_business_date(None) == ("", "empty", "来源支出日期缺失，业务日期不可用")
    assert _resolve_business_date("") == ("", "empty", "来源支出日期缺失，业务日期不可用")
    assert _resolve_business_date("2026-03-31") == ("2026-03-31", "ok", "")


def test_breakdown_line_marks_missing_expense_date(client: TestClient, app: Any) -> None:
    """来源支出对象缺少 spent_on 时，明细行业务日期留空并标记不可用（不经 API 写路径伪造）。"""
    ctx = _labor_context(client, amount="10000.00")
    project = ctx["project"]
    task = _task(client, project, "1", "主体结构")
    _alloc(client, ctx, task["id"], "150.00")

    service = app.state.actual_cost_service
    tree = service.wbs_tree(project)
    target = next(node for node in tree.nodes if node.wbs_task_id == task["id"])
    rows = list(target.labor_lines)
    expenses = service._labor_source_expenses(project, target)

    class _NoDate:
        pass

    mapped = {**expenses, rows[0].expense_id: _NoDate()}
    line = service._labor_breakdown_line(rows[0], mapped)
    assert line.business_date == ""
    assert line.business_date_status == "empty"
    assert "日期不可用" in line.note
    assert line.allocation_created_at == rows[0].created_at
    # 金额与有效性口径不变
    assert line.amount == rows[0].amount
    assert line.valid_status == rows[0].status


# ==================== 6. source_changed 保留来源日期与异常状态 ====================


def test_source_changed_labor_keeps_date_and_status(client: TestClient) -> None:
    ctx = _labor_context(client, amount="10000.00")
    project = ctx["project"]
    task = _task(client, project, "1", "主体结构")
    _alloc(client, ctx, task["id"], "150.00")
    client.post(f"{BASE}/{project}/cost/expenses/{ctx['expense']['id']}/cancel")

    breakdown = _breakdown(client, project, task["id"])
    line = _labor_lines(breakdown)[0]
    assert line["valid_status"] == "source_changed"
    assert line["counted"] is False
    assert line["business_date"] == "2026-03-31"
    assert line["allocation_created_at"]
    assert _money(breakdown["totals"]["direct_labor_cost"]) == Decimal("0.00")


# ==================== 7. 材料与专业分包费日期口径不变 ====================


def test_material_and_subcontract_dates_unchanged(client: TestClient) -> None:
    ctx = _labor_context(client, amount="10000.00")
    project = ctx["project"]
    task = _task(client, project, "1", "主体结构")
    _alloc(client, ctx, task["id"], "100.00")
    chain = _material_chain(client, project, task_id=task["id"], unit_price="100")
    _material_record(client, project, chain)
    sub = _subcontract_expense(client, project, tag="DT", amount="600.00")
    _allocate(client, project, sub["expense_id"], task["id"])

    breakdown = _breakdown(client, project, task["id"])
    grouped = _categories(breakdown)
    assert grouped["material"][0]["business_date"] == "2026-02-10"
    assert grouped["material"][0]["business_date_status"] == "ok"
    assert grouped["subcontract"][0]["business_date"]
    assert grouped["subcontract"][0]["business_date_status"] == "ok"
    assert grouped["labor"][0]["business_date"] == "2026-03-31"


# ==================== 8. 查询只读 ====================


def test_labor_date_query_is_read_only(client: TestClient) -> None:
    ctx = _labor_context(client, amount="10000.00")
    project = ctx["project"]
    task = _task(client, project, "1", "主体结构")
    _alloc(client, ctx, task["id"], "88.00")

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
        line = _labor_lines(_breakdown(client, project, task["id"]))[0]
        assert line["business_date"] == "2026-03-31"
    assert snapshot() == before


# ==================== 请求内映射：不逐条查询 ====================


def test_expense_lookup_built_once_per_request(client: TestClient, app: Any) -> None:
    ctx = _labor_context(client, amount="10000.00")
    project = ctx["project"]
    task = _task(client, project, "1", "主体结构")
    _alloc(client, ctx, task["id"], "10.00")
    _alloc(client, ctx, task["id"], "20.00")

    service = app.state.actual_cost_service
    calls: list[str] = []
    original = service._labor_source_expenses

    def counting(project_id: str, target: Any) -> Any:
        calls.append(project_id)
        return original(project_id, target)

    service._labor_source_expenses = counting
    try:
        _breakdown(client, project, task["id"])
    finally:
        service._labor_source_expenses = original
    # 多条人工费分摊只在本次请求内建立一次来源支出映射
    assert len(calls) == 1
