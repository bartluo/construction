"""P1-INTEGRATION-050：项目实际成本综合明细台账导出。

全部通过真实 ``create_app()`` + ``TestClient`` 调用：

* ``GET /projects/{id}/actual-costs/cost-ledger/export``
"""

from __future__ import annotations

import csv
import io
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app
from app.modules.actual_cost import LEDGER_EXPORT_MAX_ROWS
from tests.test_actual_cost_ledger_048 import (
    BASE,
    _ledger,
    _mixed_project,
)
from tests.test_actual_cost_subcontract_wbs_044 import _allocate
from tests.test_actual_cost_tree import (
    _alloc,
    _labor_context,
    _material_chain,
    _material_record,
    _reverse_material,
    _task,
)
from tests.test_actual_cost_wbs_breakdown_045 import _subcontract_expense

EXPORT_HEADER = [
    "成本类别",
    "业务日期",
    "来源编号",
    "来源名称",
    "金额",
    "WBS任务编码",
    "WBS任务名称",
    "分配状态",
    "有效状态",
    "是否计入有效成本",
    "原始来源凭据",
    "来源记录ID",
]


@pytest.fixture()
def app() -> Any:
    get_settings.cache_clear()
    return create_app()


@pytest.fixture()
def client(app: Any) -> TestClient:
    return TestClient(app)


def _export_url(project_id: str) -> str:
    return f"{BASE}/{project_id}/actual-costs/cost-ledger/export"


def _export(client: TestClient, project_id: str, **params: Any) -> Any:
    query = {key: value for key, value in params.items() if value is not None}
    return client.get(_export_url(project_id), params=query or None)


def _rows(response: Any) -> list[list[str]]:
    """解析 CSV 响应体为行列表（跳过 BOM）。"""
    text = response.content.decode("utf-8-sig")
    return list(csv.reader(io.StringIO(text)))


def _meta(response: Any) -> dict[str, str]:
    """顶部 ``# `` 元信息行（项目标识 / 生成时间 / 筛选条件 / 导出记录数）。"""
    meta: dict[str, str] = {}
    for row in _rows(response):
        if row and row[0].startswith("# "):
            meta[row[0][2:]] = row[1] if len(row) > 1 else ""
    return meta


def _header(response: Any) -> list[str]:
    return next(row for row in _rows(response) if row and not row[0].startswith("# "))


def _body(response: Any) -> list[list[str]]:
    rows = _rows(response)
    header_index = next(
        index for index, row in enumerate(rows) if row and not row[0].startswith("# ")
    )
    return rows[header_index + 1 :]


def _by_category(response: Any) -> dict[str, list[list[str]]]:
    grouped: dict[str, list[list[str]]] = {"材料费": [], "人工费": [], "专业分包费": []}
    for row in _body(response):
        grouped[row[0]].append(row)
    return grouped


# ==================== 1. 三类成本均能正确导出 ====================


def test_export_contains_three_categories(client: TestClient) -> None:
    fx = _mixed_project(client)
    response = _export(client, fx["project"])
    assert response.status_code == 200
    assert _header(response) == EXPORT_HEADER
    grouped = _by_category(response)
    assert len(grouped["材料费"]) == 2
    assert len(grouped["人工费"]) == 1
    assert len(grouped["专业分包费"]) == 2
    assert len(_body(response)) == 5
    assert response.headers["X-Export-Row-Count"] == "5"


# ==================== 2. 多页数据完整导出 ====================


def test_export_includes_all_pages(client: TestClient) -> None:
    fx = _mixed_project(client)
    full = _ledger(client, fx["project"])
    assert full["total_lines"] == 5
    response = _export(client, fx["project"])
    body = _body(response)
    assert len(body) == 5
    exported_ids = {row[11] for row in body}
    assert exported_ids == {line["source_record_id"] for line in full["lines"]}
    # 导出结果顺序与台账全量一致
    assert [row[11] for row in body] == [line["source_record_id"] for line in full["lines"]]


def test_export_ignores_pagination_params(client: TestClient) -> None:
    fx = _mixed_project(client)
    response = _export(client, fx["project"], page=1, page_size=2)
    assert response.status_code == 200
    assert len(_body(response)) == 5


# ==================== 3. 所有筛选参数正确生效 ====================


def test_export_applies_all_filters(client: TestClient) -> None:
    fx = _mixed_project(client)
    only_feb = _export(
        client, fx["project"], date_from="2026-02-01", date_to="2026-02-28"
    )
    assert all(row[1] == "2026-02-10" for row in _body(only_feb))

    only_material = _export(client, fx["project"], category="material")
    assert all(row[0] == "材料费" for row in _body(only_material))

    only_labor = _export(client, fx["project"], category="labor")
    assert all(row[0] == "人工费" for row in _body(only_labor))

    only_sub = _export(client, fx["project"], category="subcontract")
    assert all(row[0] == "专业分包费" for row in _body(only_sub))

    allocated = _export(client, fx["project"], allocation_status="allocated")
    assert all(row[7] == "已分配" for row in _body(allocated))

    unallocated = _export(client, fx["project"], allocation_status="unallocated")
    assert all(row[7] == "未分配" for row in _body(unallocated))

    by_keyword = _export(client, fx["project"], keyword="人工费")
    assert len(_body(by_keyword)) == 1
    assert _body(by_keyword)[0][0] == "人工费"


# ==================== 4. WBS 任务筛选正确 ====================


def test_export_wbs_task_filter(client: TestClient) -> None:
    fx = _mixed_project(client)
    response = _export(client, fx["project"], wbs_task_id=fx["task"]["id"])
    body = _body(response)
    assert len(body) == 3
    assert all(row[7] == "已分配" for row in body)
    assert all(row[5] == fx["task"]["code"] for row in body)


# ==================== 5. 已分配与未分配记录正确 ====================


def test_export_allocated_and_unallocated(client: TestClient) -> None:
    fx = _mixed_project(client)
    response = _export(client, fx["project"])
    body = _body(response)
    allocated = [row for row in body if row[7] == "已分配"]
    unallocated = [row for row in body if row[7] == "未分配"]
    assert len(allocated) == 3
    assert len(unallocated) == 2
    assert all(row[5] for row in allocated)
    assert all(row[5] == "" for row in unallocated)


# ==================== 6. 来源已变更记录状态正确 ====================


def test_export_source_changed_status(client: TestClient) -> None:
    ctx = _labor_context(client, amount="10000.00")
    project = ctx["project"]
    task = _task(client, project, "1", "主体结构")
    _alloc(client, ctx, task["id"], "200.00")
    client.post(f"{BASE}/{project}/cost/expenses/{ctx['expense']['id']}/cancel")

    response = _export(client, project)
    row = _body(response)[0]
    assert row[0] == "人工费"
    assert row[8] == "来源已变更，不计入有效成本"
    assert row[9] == "否"
    assert row[4] == "200.00"


# ==================== 7. 已冲正与已更正记录状态正确 ====================


def test_export_reversed_and_corrected_status(client: TestClient) -> None:
    ctx = _labor_context(client)
    project = ctx["project"]
    chain = _material_chain(client, project, task_id=None, unit_price="100")
    record = _material_record(client, project, chain)
    _reverse_material(client, project, record["id"], "4")

    task = _task(client, project, "1", "主体结构")
    corrected = _subcontract_expense(client, project, tag="CO", amount="800.00")
    _allocate(client, project, corrected["expense_id"], task["id"])
    client.post(
        f"{BASE}/{project}/cost/expenses/{corrected['expense_id']}/corrections",
        json={"corrected_amount": "600.00", "reason": "结算调整"},
    )

    body = _body(_export(client, project))
    material_row = next(row for row in body if row[0] == "材料费")
    assert material_row[8].startswith("已冲正")
    assert material_row[4] == "600.00"
    assert material_row[9] == "是"

    sub_row = next(row for row in body if row[0] == "专业分包费")
    assert sub_row[8] == "支出已更正，按更正后金额"
    assert sub_row[4] == "600.00"
    assert sub_row[9] == "是"


# ==================== 8. 金额精度不丢失 ====================


def test_export_amount_precision(client: TestClient) -> None:
    ctx = _labor_context(client, amount="10000.00")
    project = ctx["project"]
    task = _task(client, project, "1", "主体结构")
    _alloc(client, ctx, task["id"], "333.33")
    chain = _material_chain(client, project, task_id=task["id"], unit_price="100")
    _material_record(client, project, chain)
    sub = _subcontract_expense(client, project, tag="PR", amount="600.00")
    _allocate(client, project, sub["expense_id"], task["id"])

    body = _body(_export(client, project))
    amounts = {row[0]: row[4] for row in body}
    assert amounts["人工费"] == "333.33"
    assert amounts["材料费"] == "1000.00"
    assert amounts["专业分包费"] == "600.00"
    for row in body:
        assert Decimal(row[4]) == Decimal(row[4]).quantize(Decimal("0.01"))


# ==================== 9. 中文 CSV 使用正确编码 ====================


def test_export_utf8_bom_and_filename(client: TestClient) -> None:
    fx = _mixed_project(client)
    response = _export(client, fx["project"])
    assert response.content.startswith(b"\xef\xbb\xbf")
    assert "text/csv" in response.headers["content-type"]
    assert "charset=utf-8" in response.headers["content-type"]
    disposition = response.headers["content-disposition"]
    assert "attachment" in disposition
    assert fx["project"] in disposition
    assert disposition.endswith('.csv"')
    assert "材料费" in response.content.decode("utf-8-sig")


def test_export_marks_project_generated_at_and_filters(client: TestClient) -> None:
    fx = _mixed_project(client)
    response = _export(
        client,
        fx["project"],
        category="material",
        date_from="2026-02-01",
        allocation_status="allocated",
    )
    meta = _meta(response)
    assert meta["项目标识"] == fx["project"]
    assert meta["生成时间"]
    assert meta["导出记录数"] == "1"
    filters_text = meta["筛选条件"]
    assert "成本类别=material" in filters_text
    assert "业务日期起=2026-02-01" in filters_text
    assert "分配状态=allocated" in filters_text
    assert "有效状态=全部" in filters_text


# ==================== 10. 空结果导出行为明确 ====================


def test_export_empty_result(client: TestClient) -> None:
    fx = _mixed_project(client)
    response = _export(client, fx["project"], keyword="不存在的关键字")
    assert response.status_code == 200
    assert _header(response) == EXPORT_HEADER
    assert _body(response) == []
    assert response.headers["X-Export-Row-Count"] == "0"


# ==================== 11. 非法筛选参数正确拒绝 ====================


@pytest.mark.parametrize(
    "params",
    [
        {"category": "unknown"},
        {"allocation_status": "unknown"},
        {"valid_status": "unknown"},
        {"date_from": "not-a-date"},
    ],
)
def test_export_invalid_filter_rejected(client: TestClient, params: dict[str, Any]) -> None:
    fx = _mixed_project(client)
    response = _export(client, fx["project"], **params)
    assert 400 <= response.status_code < 500


# ==================== 12. 导出操作不修改业务数据 ====================


def test_export_is_read_only(client: TestClient) -> None:
    fx = _mixed_project(client)
    before = _ledger(client, fx["project"])
    response = _export(client, fx["project"])
    assert response.status_code == 200
    after = _ledger(client, fx["project"])
    for key in (
        "total_lines",
        "project_material_cost",
        "project_labor_cost",
        "project_subcontract_cost",
        "project_actual_cost",
        "allocated_cost",
        "unallocated_cost",
        "reconciled",
    ):
        assert before[key] == after[key]
    assert [line["source_record_id"] for line in before["lines"]] == [
        line["source_record_id"] for line in after["lines"]
    ]


# ==================== 13. 超过导出上限时明确报错 ====================


def test_export_over_limit_rejected(client: TestClient, app: Any) -> None:
    fx = _mixed_project(client)
    svc = app.state.actual_cost_service
    original = svc.project_cost_ledger

    def over_limit(*args: Any, **kwargs: Any) -> Any:
        data = original(*args, **kwargs)
        return data.model_copy(update={"total_lines": LEDGER_EXPORT_MAX_ROWS + 1})

    svc.project_cost_ledger = over_limit  # type: ignore[method-assign]
    response = _export(client, fx["project"])
    assert response.status_code == 422
    body = response.json()
    assert "超过导出上限" in body["error"]["message"]
    assert response.headers["content-type"].startswith("application/json")
