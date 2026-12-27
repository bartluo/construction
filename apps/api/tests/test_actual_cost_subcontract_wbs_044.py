"""P1-INTEGRATION-044：专业分包费显式 WBS 归集专项测试。

全部通过真实 ``create_app()`` + ``TestClient`` 调用 API，验证：

* WBS 归属只来自用户显式提交且经项目归属校验的归集记录，不推断、不自动分摊；
* 项目级综合实际成本总额不因归集而增减，WBS 已归集 + WBS 未归集 = 已确认专业分包费；
* 跨项目任务、不存在的任务、非专业分包费科目一律拒绝；
* draft 可归集但不计入实际成本，confirmed 才计入，cancelled 从有效 WBS 成本移除；
* 更正金额后按最终有效金额只计一次；更换归属后原节点扣除、新节点增加并保留历史；
* 重复请求幂等、并发归集不重复分配、source_changed 不自动改写归属；
* 按 spent_on 归月不受归集影响，父子汇总不重复计算，重复查询不写入任何业务状态；
* 材料、人工统计不受影响，043 既有口径不回退。
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date
from decimal import Decimal
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app
from tests.test_actual_cost_subcontract_043 import (
    _alerts,
    _cancel,
    _comparison,
    _confirm,
    _convert,
    _correct,
    _cost_module_url,
    _details,
    _new_project,
    _paid_payment,
    _seed_subjects,
    _subject_by_type,
    _task,
    _tree,
    _trend,
)

BASE = "/api/v1/projects"


@pytest.fixture()
def app() -> Any:
    get_settings.cache_clear()
    return create_app()


@pytest.fixture()
def client(app: Any) -> TestClient:
    return TestClient(app)


def _data(response: Any, status_code: int = 200) -> Any:
    assert response.status_code == status_code, response.text
    body = response.json()
    assert "data" in body, response.text
    return body["data"]


def _error(response: Any, status_code: int) -> str:
    assert response.status_code == status_code, response.text
    return str(response.json()["error"]["message"])


def _money(value: str | Decimal) -> Decimal:
    return Decimal(str(value))


def _alloc_url(project_id: str, suffix: str = "") -> str:
    return f"{BASE}/{project_id}/subcontract-wbs-allocations{suffix}"


def _child_task(
    client: TestClient, project_id: str, code: str, name: str, parent_id: str
) -> dict[str, Any]:
    return dict(
        _data(
            client.post(
                f"{BASE}/{project_id}/wbs",
                json={
                    "code": code,
                    "name": name,
                    "status": "in_progress",
                    "parent_id": parent_id,
                },
            ),
            201,
        )
    )


def _draft_subcontract(
    client: TestClient, project_id: str, *, tag: str = "044", amount: str = "1000.00"
) -> dict[str, Any]:
    """分包付款 → 转换草稿（不确认），返回 {expense_id, month, ...}。"""
    _seed_subjects(client, project_id)
    _party, contract, payment = _paid_payment(client, project_id, tag=tag, amount=amount)
    record = _convert(client, project_id, payment["id"])
    return {
        "expense_id": record["expense_id"],
        "expense_code": record["expense_code"],
        "amount": amount,
        "month": record["spent_on"][:7],
        "payment": payment,
        "contract_id": contract["id"],
    }


def _plain_expense(
    client: TestClient, project_id: str, subject_type: str, amount: str = "300.00"
) -> dict[str, Any]:
    _seed_subjects(client, project_id)
    subject = _subject_by_type(client, project_id, subject_type)
    return dict(
        _data(
            client.post(
                _cost_module_url(project_id, "/expenses"),
                json={
                    "subject_id": subject["id"],
                    "name": f"{subject_type} 支出",
                    "amount": amount,
                    "spent_on": date.today().isoformat(),
                },
            ),
            201,
        )
    )


def _allocate(
    client: TestClient,
    project_id: str,
    expense_id: str,
    task_id: str,
    *,
    request_id: str | None = None,
    note: str = "",
) -> dict[str, Any]:
    return dict(
        _data(
            client.post(
                _alloc_url(project_id, "/records"),
                json={
                    "expense_id": expense_id,
                    "wbs_task_id": task_id,
                    "request_id": request_id or uuid4().hex,
                    "note": note,
                },
            ),
            201,
        )
    )


def _rows(client: TestClient, project_id: str) -> dict[str, Any]:
    items = _data(client.get(_alloc_url(project_id, "/expenses")))
    return {item["expense_id"]: item for item in items}


def _node(tree: dict[str, Any], task_id: str) -> dict[str, Any]:
    return next(item for item in tree["nodes"] if item["wbs_task_id"] == task_id)


def _assert_conserved(tree: dict[str, Any]) -> None:
    allocated = _money(tree["wbs_allocated_subcontract_cost"])
    unallocated = _money(tree["wbs_unallocated_subcontract_cost"])
    assert allocated + unallocated == _money(tree["project_subcontract_cost"])
    assert tree["subcontract_conserved"] is True


def _snapshot(client: TestClient, project_id: str) -> tuple[Any, ...]:
    """业务状态快照：支出、归集记录、树、WBS 任务（剔除每次响应不同的 request_id）。"""

    def body(path: str) -> Any:
        payload = client.get(path).json()
        payload.pop("request_id", None)
        return payload

    return (
        body(_cost_module_url(project_id, "/expenses")),
        body(_alloc_url(project_id, "/records")),
        body(f"{BASE}/{project_id}/actual-costs/wbs-tree"),
        body(f"{BASE}/{project_id}/wbs"),
    )


# ==================== 1. 未归集专业分包费保留项目级金额 ====================


def test_unallocated_subcontract_kept_at_project_level(client: TestClient) -> None:
    project = _new_project(client)
    task = _task(client, project, "1", "主体结构")
    ctx = _draft_subcontract(client, project, amount="2400.00")
    _confirm(client, project, ctx["expense_id"])

    tree = _tree(client, project)
    assert _money(tree["project_subcontract_cost"]) == Decimal("2400.00")
    assert _money(tree["wbs_allocated_subcontract_cost"]) == Decimal("0.00")
    assert _money(tree["wbs_unallocated_subcontract_cost"]) == Decimal("2400.00")
    assert tree["wbs_unallocated_subcontract_count"] == 1
    assert _money(_node(tree, task["id"])["total_actual_cost"]) == Decimal("0.00")
    _assert_conserved(tree)

    row = _rows(client, project)[ctx["expense_id"]]
    assert row["status"] == "unallocated"
    assert row["status_label"] == "待归集 WBS"
    assert row["wbs_allocated"] is False
    # 未归集支出计入项目级综合实际成本，但不进入任何 WBS 节点
    assert row["counted"] is False


# ==================== 2-4. 显式归集、总额不变、金额守恒 ====================


def test_explicit_allocation_enters_correct_wbs_node(client: TestClient) -> None:
    project = _new_project(client)
    task = _task(client, project, "1", "主体结构")
    other = _task(client, project, "2", "装饰装修")
    ctx = _draft_subcontract(client, project, amount="2400.00")
    _confirm(client, project, ctx["expense_id"])

    before = _tree(client, project)
    result = _allocate(client, project, ctx["expense_id"], task["id"])
    assert result["idempotent_replay"] is False
    record = result["record"]
    assert record["wbs_task_id"] == task["id"]
    assert record["operation"] == "allocate"
    assert record["expense_id"] == ctx["expense_id"]
    assert record["previous_wbs_task_id"] is None

    after = _tree(client, project)
    node = _node(after, task["id"])
    assert _money(node["direct_subcontract_cost"]) == Decimal("2400.00")
    assert _money(node["total_subcontract_cost"]) == Decimal("2400.00")
    assert node["direct_subcontract_count"] == 1
    assert _money(node["total_actual_cost"]) == Decimal("2400.00")
    assert node["subcontract_lines"][0]["expense_code"] == ctx["expense_code"]
    assert _money(_node(after, other["id"])["total_subcontract_cost"]) == Decimal("0.00")
    assert _money(after["wbs_allocated_subcontract_cost"]) == Decimal("2400.00")
    assert _money(after["wbs_unallocated_subcontract_cost"]) == Decimal("0.00")

    # 3. 项目级总额归集前后不变
    assert _money(before["project_actual_cost"]) == _money(after["project_actual_cost"])
    assert _money(before["project_subcontract_cost"]) == _money(after["project_subcontract_cost"])
    # 4. 已归集 + 未归集守恒
    _assert_conserved(after)


def test_conservation_with_multiple_expenses_and_partial_allocation(client: TestClient) -> None:
    project = _new_project(client)
    task = _task(client, project, "1", "主体结构")
    first = _draft_subcontract(client, project, tag="A", amount="1000.00")
    second = _draft_subcontract(client, project, tag="B", amount="1500.00")
    _confirm(client, project, first["expense_id"])
    _confirm(client, project, second["expense_id"])
    _allocate(client, project, first["expense_id"], task["id"])

    tree = _tree(client, project)
    assert _money(tree["project_subcontract_cost"]) == Decimal("2500.00")
    assert _money(tree["wbs_allocated_subcontract_cost"]) == Decimal("1000.00")
    assert _money(tree["wbs_unallocated_subcontract_cost"]) == Decimal("1500.00")
    assert tree["wbs_unallocated_subcontract_count"] == 1
    assert tree["wbs_allocated_subcontract_expense_count"] == 1
    _assert_conserved(tree)
    # 预算对比不因归集改变项目总额
    comparison = _comparison(client, project)
    assert _money(comparison["actual_cost_total"]) == Decimal("2500.00")
    assert _money(comparison["subcontract_actual_cost"]) == Decimal("2500.00")


# ==================== 5-7. 跨项目 / 不存在 / 非分包科目拒绝 ====================


def test_cross_project_task_rejected(client: TestClient) -> None:
    project = _new_project(client)
    other = _new_project(client)
    foreign = _task(client, other, "1", "外部项目任务")
    own = _task(client, project, "1", "本项目任务")
    ctx = _draft_subcontract(client, project, amount="900.00")
    _confirm(client, project, ctx["expense_id"])

    message = _error(
        client.post(
            _alloc_url(project, "/records"),
            json={
                "expense_id": ctx["expense_id"],
                "wbs_task_id": foreign["id"],
                "request_id": uuid4().hex,
            },
        ),
        422,
    )
    assert "跨项目" in message
    tree = _tree(client, project)
    assert _money(tree["wbs_allocated_subcontract_cost"]) == Decimal("0.00")
    assert foreign["id"] not in {item["wbs_task_id"] for item in tree["nodes"]}
    assert _money(_node(tree, own["id"])["total_subcontract_cost"]) == Decimal("0.00")
    assert _rows(client, project)[ctx["expense_id"]]["status"] == "unallocated"
    # 外部项目看不到本项目支出
    assert _rows(client, other) == {}


def test_unknown_task_and_expense_rejected(client: TestClient) -> None:
    project = _new_project(client)
    ctx = _draft_subcontract(client, project, amount="500.00")
    message = _error(
        client.post(
            _alloc_url(project, "/records"),
            json={
                "expense_id": ctx["expense_id"],
                "wbs_task_id": "no-such-task",
                "request_id": uuid4().hex,
            },
        ),
        404,
    )
    assert "WBS 任务" in message
    message = _error(
        client.post(
            _alloc_url(project, "/records"),
            json={
                "expense_id": "no-such-expense",
                "wbs_task_id": _task(client, project, "1", "任务")["id"],
                "request_id": uuid4().hex,
            },
        ),
        404,
    )
    assert "成本支出" in message


@pytest.mark.parametrize("subject_type", ["material", "labor", "machine", "other"])
def test_non_subcontract_subject_rejected(client: TestClient, subject_type: str) -> None:
    project = _new_project(client)
    task = _task(client, project, "1", "任务")
    expense = _plain_expense(client, project, subject_type)
    message = _error(
        client.post(
            _alloc_url(project, "/records"),
            json={
                "expense_id": expense["id"],
                "wbs_task_id": task["id"],
                "request_id": uuid4().hex,
            },
        ),
        422,
    )
    assert "专业分包费" in message
    assert client.get(_alloc_url(project, "/records")).json()["data"] == []


def test_patch_expense_does_not_change_wbs(client: TestClient) -> None:
    project = _new_project(client)
    task = _task(client, project, "1", "任务")
    ctx = _draft_subcontract(client, project, amount="700.00")
    client.patch(
        _cost_module_url(project, f"/expenses/{ctx['expense_id']}"),
        json={"wbs_task_id": task["id"]},
    )
    row = _rows(client, project)[ctx["expense_id"]]
    assert row["status"] == "unallocated"
    assert _money(_node(_tree(client, project), task["id"])["total_subcontract_cost"]) == (
        Decimal("0.00")
    )


# ==================== 8-9. draft 不计入 / confirmed 计入 ====================


def test_draft_allocation_not_counted_then_confirmed(client: TestClient) -> None:
    project = _new_project(client)
    task = _task(client, project, "1", "主体结构")
    ctx = _draft_subcontract(client, project, amount="1800.00")

    result = _allocate(client, project, ctx["expense_id"], task["id"])
    assert result["record"]["expense_status"] == "draft"
    tree = _tree(client, project)
    assert _money(tree["project_subcontract_cost"]) == Decimal("0.00")
    assert _money(tree["project_actual_cost"]) == Decimal("0.00")
    assert _money(_node(tree, task["id"])["total_subcontract_cost"]) == Decimal("0.00")
    row = _rows(client, project)[ctx["expense_id"]]
    assert row["status"] == "allocated_draft"
    assert row["wbs_task_id"] == task["id"]
    assert row["counted"] is False

    _confirm(client, project, ctx["expense_id"])
    tree = _tree(client, project)
    assert _money(tree["project_subcontract_cost"]) == Decimal("1800.00")
    node = _node(tree, task["id"])
    assert _money(node["direct_subcontract_cost"]) == Decimal("1800.00")
    assert _money(node["total_actual_cost"]) == Decimal("1800.00")
    _assert_conserved(tree)
    assert _rows(client, project)[ctx["expense_id"]]["status"] == "allocated"


# ==================== 10. cancelled 从有效 WBS 成本移除 ====================


def test_cancelled_expense_removed_from_wbs(client: TestClient) -> None:
    project = _new_project(client)
    task = _task(client, project, "1", "主体结构")
    ctx = _draft_subcontract(client, project, amount="1200.00")
    _confirm(client, project, ctx["expense_id"])
    _allocate(client, project, ctx["expense_id"], task["id"])
    assert _money(_node(_tree(client, project), task["id"])["total_subcontract_cost"]) == (
        Decimal("1200.00")
    )

    _cancel(client, project, ctx["expense_id"])
    tree = _tree(client, project)
    assert _money(tree["project_subcontract_cost"]) == Decimal("0.00")
    assert _money(tree["wbs_allocated_subcontract_cost"]) == Decimal("0.00")
    assert _money(_node(tree, task["id"])["total_subcontract_cost"]) == Decimal("0.00")
    _assert_conserved(tree)
    row = _rows(client, project)[ctx["expense_id"]]
    assert row["status"] == "allocated_cancelled"
    assert row["counted"] is False
    # 归集历史保留，不因取消而删除
    assert client.get(_alloc_url(project, f"/records?expense_id={ctx['expense_id']}")).json()[
        "data"
    ]


# ==================== 11. 更正金额后只计最终金额 ====================


def test_corrected_amount_counted_once(client: TestClient) -> None:
    project = _new_project(client)
    task = _task(client, project, "1", "主体结构")
    ctx = _draft_subcontract(client, project, amount="2000.00")
    _confirm(client, project, ctx["expense_id"])
    _allocate(client, project, ctx["expense_id"], task["id"])
    _correct(client, project, ctx["expense_id"], "1600.00")

    tree = _tree(client, project)
    node = _node(tree, task["id"])
    assert _money(node["direct_subcontract_cost"]) == Decimal("1600.00")
    assert _money(node["total_subcontract_cost"]) == Decimal("1600.00")
    assert node["direct_subcontract_count"] == 1
    assert _money(tree["project_subcontract_cost"]) == Decimal("1600.00")
    assert _money(tree["project_actual_cost"]) == Decimal("1600.00")
    _assert_conserved(tree)
    line = _details(client, project, ctx["month"])["subcontract_details"][0]
    assert _money(line["amount"]) == Decimal("1600.00")
    assert line["corrected"] is True


# ==================== 12. 更换归属：原节点扣除、新节点增加 ====================


def test_reallocate_moves_amount_between_nodes(client: TestClient) -> None:
    project = _new_project(client)
    first = _task(client, project, "1", "主体结构")
    second = _task(client, project, "2", "装饰装修")
    ctx = _draft_subcontract(client, project, amount="3000.00")
    _confirm(client, project, ctx["expense_id"])
    original = _allocate(client, project, ctx["expense_id"], first["id"])["record"]

    changed = _allocate(client, project, ctx["expense_id"], second["id"], note="归集更正")["record"]
    assert changed["operation"] == "reallocate"
    assert changed["previous_wbs_task_id"] == first["id"]
    assert changed["previous_record_id"] == original["id"]

    tree = _tree(client, project)
    assert _money(_node(tree, first["id"])["total_subcontract_cost"]) == Decimal("0.00")
    assert _money(_node(tree, second["id"])["total_subcontract_cost"]) == Decimal("3000.00")
    assert _money(tree["project_subcontract_cost"]) == Decimal("3000.00")
    _assert_conserved(tree)

    # 可追溯：历史记录保留且标记已被取代
    history = _data(client.get(_alloc_url(project, f"/records?expense_id={ctx['expense_id']}")))
    assert len(history) == 2
    superseded = next(item for item in history if item["id"] == original["id"])
    assert superseded["superseded"] is True
    assert superseded["superseded_by_record_id"] == changed["id"]
    detail = _data(client.get(_alloc_url(project, f"/expenses/{ctx['expense_id']}")))
    assert detail["row"]["wbs_task_id"] == second["id"]
    assert detail["row"]["history_count"] == 2


# ==================== 13-14. 幂等与并发 ====================


def test_repeated_request_idempotent(client: TestClient) -> None:
    project = _new_project(client)
    task = _task(client, project, "1", "主体结构")
    ctx = _draft_subcontract(client, project, amount="800.00")
    _confirm(client, project, ctx["expense_id"])
    request_id = uuid4().hex
    first = _allocate(client, project, ctx["expense_id"], task["id"], request_id=request_id)
    second = _allocate(client, project, ctx["expense_id"], task["id"], request_id=request_id)
    assert second["idempotent_replay"] is True
    assert second["record"]["id"] == first["record"]["id"]

    # 不同 request_id 重复提交同一支出同一任务：仍按幂等重放，不新增记录
    third = _allocate(client, project, ctx["expense_id"], task["id"])
    assert third["idempotent_replay"] is True
    assert third["record"]["id"] == first["record"]["id"]

    # 同 request_id 参数不同：拒绝
    _error(
        client.post(
            _alloc_url(project, "/records"),
            json={
                "expense_id": ctx["expense_id"],
                "wbs_task_id": "another-task",
                "request_id": request_id,
            },
        ),
        422,
    )
    history = _data(client.get(_alloc_url(project, f"/records?expense_id={ctx['expense_id']}")))
    assert len(history) == 1
    assert _money(_node(_tree(client, project), task["id"])["total_subcontract_cost"]) == (
        Decimal("800.00")
    )


def test_concurrent_allocation_no_duplicate(client: TestClient) -> None:
    project = _new_project(client)
    task = _task(client, project, "1", "主体结构")
    ctx = _draft_subcontract(client, project, amount="5000.00")
    _confirm(client, project, ctx["expense_id"])

    def submit(index: int) -> tuple[int, str]:
        response = client.post(
            _alloc_url(project, "/records"),
            json={
                "expense_id": ctx["expense_id"],
                "wbs_task_id": task["id"],
                "request_id": f"concurrent-{index}-{uuid4().hex}",
            },
        )
        return response.status_code, response.text

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(submit, range(12)))
    assert all(code == 201 for code, _text in results), results
    history = _data(client.get(_alloc_url(project, f"/records?expense_id={ctx['expense_id']}")))
    assert len(history) == 1
    node = _node(_tree(client, project), task["id"])
    assert _money(node["direct_subcontract_cost"]) == Decimal("5000.00")
    assert node["direct_subcontract_count"] == 1


# ==================== 15. source_changed 不改写 WBS 归属 ====================


def test_source_changed_does_not_rewrite_wbs(client: TestClient) -> None:
    project = _new_project(client)
    task = _task(client, project, "1", "主体结构")
    other = _task(client, project, "2", "装饰装修")
    ctx = _draft_subcontract(client, project, amount="1000.00")
    _confirm(client, project, ctx["expense_id"])
    _allocate(client, project, ctx["expense_id"], task["id"])

    # 来源付款、合同、分包单位变化（041 口径）：重算来源指纹后 source_changed=true
    _data(
        client.patch(
            f"{BASE}/{project}/subcontracts/contracts/{ctx['contract_id']}",
            json={"name": "主体施工分包合同-更名"},
        )
    )
    conversion = next(
        item
        for item in _data(client.get(f"{BASE}/{project}/subcontract-costs/conversions"))
        if item["payment_id"] == ctx["payment"]["id"]
    )
    assert conversion["source_changed"] is True
    after = _rows(client, project)[ctx["expense_id"]]
    # 归集记录不被自动改写：仍指向原任务，历史条数不变
    assert after["wbs_task_id"] == task["id"]
    assert after["history_count"] == 1
    assert _money(_node(_tree(client, project), other["id"])["total_subcontract_cost"]) == (
        Decimal("0.00")
    )
    assert _money(_node(_tree(client, project), task["id"])["total_subcontract_cost"]) == (
        Decimal("1000.00")
    )


# ==================== 16. 按 spent_on 归月不受归集影响 ====================


def test_month_attribution_unaffected(client: TestClient) -> None:
    project = _new_project(client)
    task = _task(client, project, "1", "主体结构")
    ctx = _draft_subcontract(client, project, amount="1100.00")
    _confirm(client, project, ctx["expense_id"])
    month = ctx["month"]
    before_trend = _trend(client, project, "2000-01", "2099-12")
    before_item = next(item for item in before_trend["monthly_items"] if item["month"] == month)
    _allocate(client, project, ctx["expense_id"], task["id"])
    after_trend = _trend(client, project, "2000-01", "2099-12")
    after_item = next(item for item in after_trend["monthly_items"] if item["month"] == month)
    assert _money(before_item["subcontract_cost"]) == Decimal("1100.00")
    assert _money(after_item["subcontract_cost"]) == Decimal("1100.00")
    assert _money(before_item["actual_cost"]) == _money(after_item["actual_cost"])

    details = _details(client, project, month)
    line = details["subcontract_details"][0]
    assert line["wbs_task_id"] == task["id"]
    assert line["wbs_allocated"] is True
    assert line["allocation_status"] == "allocated"
    assert _money(details["allocated_subcontract_total"]) == Decimal("1100.00")
    assert _money(details["unallocated_subcontract_total"]) == Decimal("0.00")
    assert details["trend_consistent"] is True


# ==================== 17. 空 WBS、根节点、叶子与父子汇总边界 ====================


def test_tree_hierarchy_boundaries(client: TestClient) -> None:
    project = _new_project(client)
    root = _task(client, project, "1", "项目")
    child = _child_task(client, project, "1.1", "主体结构", root["id"])
    leaf = _child_task(client, project, "1.1.1", "土方开挖", child["id"])

    # 空 WBS：项目无任务时归集应拒绝（任务不存在）
    empty_project = _new_project(client)
    empty_ctx = _draft_subcontract(client, empty_project, amount="100.00")
    message = _error(
        client.post(
            _alloc_url(empty_project, "/records"),
            json={
                "expense_id": empty_ctx["expense_id"],
                "wbs_task_id": uuid4().hex,
                "request_id": uuid4().hex,
            },
        ),
        404,
    )
    assert "WBS 任务" in message
    empty_tree = _tree(client, empty_project)
    assert empty_tree["nodes"] == []
    _assert_conserved(empty_tree)

    leaf_ctx = _draft_subcontract(client, project, tag="L", amount="1000.00")
    child_ctx = _draft_subcontract(client, project, tag="C", amount="500.00")
    _confirm(client, project, leaf_ctx["expense_id"])
    _confirm(client, project, child_ctx["expense_id"])
    _allocate(client, project, leaf_ctx["expense_id"], leaf["id"])
    _allocate(client, project, child_ctx["expense_id"], child["id"])

    tree = _tree(client, project)
    leaf_node = _node(tree, leaf["id"])
    child_node = _node(tree, child["id"])
    root_node = _node(tree, root["id"])
    assert _money(leaf_node["direct_subcontract_cost"]) == Decimal("1000.00")
    assert _money(leaf_node["descendant_subcontract_cost"]) == Decimal("0.00")
    assert _money(child_node["direct_subcontract_cost"]) == Decimal("500.00")
    assert _money(child_node["descendant_subcontract_cost"]) == Decimal("1000.00")
    assert _money(child_node["total_subcontract_cost"]) == Decimal("1500.00")
    assert _money(root_node["direct_subcontract_cost"]) == Decimal("0.00")
    assert _money(root_node["total_subcontract_cost"]) == Decimal("1500.00")
    # 父子不重复累计：总额不等于各节点合计之和
    assert _money(tree["project_subcontract_cost"]) == Decimal("1500.00")
    _assert_conserved(tree)


# ==================== 18. 重复查询不写入任何业务状态 ====================


def test_repeated_queries_read_only(client: TestClient) -> None:
    project = _new_project(client)
    task = _task(client, project, "1", "主体结构")
    ctx = _draft_subcontract(client, project, amount="600.00")
    _confirm(client, project, ctx["expense_id"])
    _allocate(client, project, ctx["expense_id"], task["id"])
    before = _snapshot(client, project)
    for _ in range(3):
        client.get(f"{BASE}/{project}/actual-costs/wbs-tree")
        client.get(_alloc_url(project, "/expenses"))
        client.get(_alloc_url(project, f"/expenses/{ctx['expense_id']}"))
        client.get(_alloc_url(project, "/records"))
    assert _snapshot(client, project) == before


# ==================== 19. 材料、人工统计不受影响 ====================


def test_material_and_labor_unaffected(client: TestClient) -> None:
    project = _new_project(client)
    task = _task(client, project, "1", "主体结构")
    ctx = _draft_subcontract(client, project, amount="1400.00")
    _confirm(client, project, ctx["expense_id"])
    before = _tree(client, project)
    _allocate(client, project, ctx["expense_id"], task["id"])
    after = _tree(client, project)
    assert after["project_material_cost"] == before["project_material_cost"]
    assert after["project_labor_cost"] == before["project_labor_cost"]
    assert after["material_allocation_count"] == before["material_allocation_count"]
    assert after["valid_labor_allocation_count"] == before["valid_labor_allocation_count"]
    before_node = _node(before, task["id"])
    after_node = _node(after, task["id"])
    assert after_node["total_material_cost"] == before_node["total_material_cost"]
    assert after_node["total_labor_cost"] == before_node["total_labor_cost"]
    assert _money(after_node["total_actual_cost"]) == _money(
        before_node["total_actual_cost"]
    ) + Decimal("1400.00")


def test_alerts_updated_after_allocation(client: TestClient) -> None:
    project = _new_project(client)
    task = _task(client, project, "1", "主体结构")
    ctx = _draft_subcontract(client, project, amount="950.00")
    _confirm(client, project, ctx["expense_id"])
    kinds = {item["kind"] for item in _alerts(client, project)["alerts"]}
    assert "unallocated_subcontract_cost" in kinds
    _allocate(client, project, ctx["expense_id"], task["id"])
    kinds = {item["kind"] for item in _alerts(client, project)["alerts"]}
    assert "unallocated_subcontract_cost" not in kinds


# ==================== FIX-01：同任务重复归集的幂等重放 ====================


def _replay(
    client: TestClient, project_id: str, expense_id: str, task_id: str, request_id: str
) -> dict[str, Any]:
    return _allocate(client, project_id, expense_id, task_id, request_id=request_id)


def test_fix01_same_task_new_request_ids_replay(client: TestClient) -> None:
    """1-3：首次归集 A；不同 request_id 重复提交返回原记录且不新增历史，且可继续重放。"""
    project = _new_project(client)
    task = _task(client, project, "1", "主体结构")
    ctx = _draft_subcontract(client, project, amount="800.00")
    _confirm(client, project, ctx["expense_id"])

    first_request = uuid4().hex
    first = _replay(client, project, ctx["expense_id"], task["id"], first_request)
    assert first["idempotent_replay"] is False
    record_id = first["record"]["id"]

    # 2. 不同 request_id 再次归集同一支出同一任务：返回原记录，不新增历史
    second_request = uuid4().hex
    second = _replay(client, project, ctx["expense_id"], task["id"], second_request)
    assert second["idempotent_replay"] is True
    assert second["record"]["id"] == record_id
    history = _data(client.get(_alloc_url(project, f"/records?expense_id={ctx['expense_id']}")))
    assert len(history) == 1

    # 3. 第二个 request_id 重放仍成功返回原记录
    replay = _replay(client, project, ctx["expense_id"], task["id"], second_request)
    assert replay["idempotent_replay"] is True
    assert replay["record"]["id"] == record_id

    # 4. 相同 request_id 相同参数重放成功
    same = _replay(client, project, ctx["expense_id"], task["id"], first_request)
    assert same["idempotent_replay"] is True
    assert same["record"]["id"] == record_id

    # 5. 相同 request_id 不同参数拒绝
    _error(
        client.post(
            _alloc_url(project, "/records"),
            json={
                "expense_id": ctx["expense_id"],
                "wbs_task_id": "another-task",
                "request_id": first_request,
            },
        ),
        422,
    )
    node = _node(_tree(client, project), task["id"])
    assert _money(node["direct_subcontract_cost"]) == Decimal("800.00")
    assert node["direct_subcontract_count"] == 1


def test_fix01_old_request_id_not_reactivated_after_reallocate(client: TestClient) -> None:
    """6-7：更换归属后旧 request_id 只返回原历史记录，不恢复任务 A；新 request_id 返回任务 B。"""
    project = _new_project(client)
    first_task = _task(client, project, "1", "主体结构")
    second_task = _task(client, project, "2", "装饰装修")
    ctx = _draft_subcontract(client, project, amount="3000.00")
    _confirm(client, project, ctx["expense_id"])

    request_a = uuid4().hex
    original = _replay(client, project, ctx["expense_id"], first_task["id"], request_a)["record"]

    request_b = uuid4().hex
    changed = _replay(client, project, ctx["expense_id"], second_task["id"], request_b)["record"]
    assert changed["operation"] == "reallocate"
    assert changed["previous_record_id"] == original["id"]

    # 6. 旧 request_id 重放只返回原历史记录，不重新激活任务 A
    old_replay = _replay(client, project, ctx["expense_id"], first_task["id"], request_a)
    assert old_replay["idempotent_replay"] is True
    assert old_replay["record"]["id"] == original["id"]
    assert old_replay["record"]["superseded"] is True
    assert old_replay["record"]["superseded_by_record_id"] == changed["id"]
    tree = _tree(client, project)
    assert _money(_node(tree, first_task["id"])["total_subcontract_cost"]) == Decimal("0.00")
    assert _money(_node(tree, second_task["id"])["total_subcontract_cost"]) == Decimal("3000.00")
    _assert_conserved(tree)

    # 7. 新归集 request_id 重放返回任务 B 的当前记录
    new_replay = _replay(client, project, ctx["expense_id"], second_task["id"], request_b)
    assert new_replay["idempotent_replay"] is True
    assert new_replay["record"]["id"] == changed["id"]
    assert new_replay["record"]["wbs_task_id"] == second_task["id"]
    assert new_replay["record"]["superseded"] is False

    history = _data(client.get(_alloc_url(project, f"/records?expense_id={ctx['expense_id']}")))
    assert len(history) == 2
    assert _rows(client, project)[ctx["expense_id"]]["history_count"] == 2


def test_fix01_concurrent_requests_all_replayable(client: TestClient) -> None:
    """8：并发重复请求后，所有已接受的 request_id 均可重放，且只有一条有效归集记录。"""
    project = _new_project(client)
    task = _task(client, project, "1", "主体结构")
    ctx = _draft_subcontract(client, project, amount="5000.00")
    _confirm(client, project, ctx["expense_id"])
    request_ids = [f"fix01-{index}-{uuid4().hex}" for index in range(10)]

    def submit(request_id: str) -> tuple[int, str, str]:
        response = client.post(
            _alloc_url(project, "/records"),
            json={
                "expense_id": ctx["expense_id"],
                "wbs_task_id": task["id"],
                "request_id": request_id,
            },
        )
        record_id = ""
        if response.status_code == 201:
            record_id = response.json()["data"]["record"]["id"]
        return response.status_code, record_id, request_id

    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(submit, request_ids))
    assert all(code == 201 for code, _rid, _req in results), results
    record_ids = {record_id for _code, record_id, _req in results}
    assert len(record_ids) == 1
    record_id = record_ids.pop()

    history = _data(client.get(_alloc_url(project, f"/records?expense_id={ctx['expense_id']}")))
    assert len(history) == 1
    active = [item for item in history if not item["superseded"]]
    assert len(active) == 1

    for request_id in request_ids:
        replay = _replay(client, project, ctx["expense_id"], task["id"], request_id)
        assert replay["idempotent_replay"] is True
        assert replay["record"]["id"] == record_id

    node = _node(_tree(client, project), task["id"])
    assert _money(node["direct_subcontract_cost"]) == Decimal("5000.00")
    assert node["direct_subcontract_count"] == 1
