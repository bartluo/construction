"""P1-INTEGRATION-022：WBS 任务人工费成本树形汇总专项测试。

全部通过真实 FastAPI TestClient + InMemory Repository 业务链路验证：多层 WBS 的直接成本、
后代成本与含下级合计、叶子任务、无直接成本的父任务、来源异常排除、跨项目隔离、
零金额任务、项目总额核对、不生成分摊记录、异常层级不重复累计。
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


@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    get_settings.cache_clear()
    with TestClient(create_app()) as test_client:
        yield test_client
    get_settings.cache_clear()


def _data(response: Any, status_code: int = 200) -> Any:
    assert response.status_code == status_code, response.text
    return response.json()["data"]


def _error(response: Any, status_code: int) -> str:
    assert response.status_code == status_code, response.text
    return str(response.json()["error"]["message"])


def _project(client: TestClient) -> str:
    token = uuid4().hex[:8]
    return str(
        _data(client.post(BASE, json={"code": f"P-TREE-{token}", "name": f"成本树{token}"}), 201)[
            "id"
        ]
    )


def _task(
    client: TestClient,
    project_id: str,
    code: str,
    name: str,
    parent_id: str | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {"code": code, "name": name, "status": "in_progress"}
    if parent_id is not None:
        payload["parent_id"] = parent_id
    return dict(_data(client.post(f"{BASE}/{project_id}/wbs", json=payload), 201))


def _context(client: TestClient, amount: str = "100000.00") -> dict[str, Any]:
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
    expense = _data(
        client.post(f"{BASE}/{project_id}/cost/expenses/{expense['id']}/confirm")
    )
    return {"project": project_id, "subject": subject, "expense": dict(expense)}


def _alloc(client: TestClient, ctx: dict[str, Any], task_id: str, amount: str) -> Any:
    return _data(
        client.post(
            f"{BASE}/{ctx['project']}/labor-cost-allocations/records",
            json={
                "expense_id": ctx["expense"]["id"],
                "wbs_task_id": task_id,
                "amount": amount,
                "request_id": uuid4().hex,
                "note": "树形汇总测试",
            },
        ),
        201,
    )


def _tree(client: TestClient, project_id: str) -> dict[str, Any]:
    return dict(_data(client.get(f"{BASE}/{project_id}/labor-cost-allocations/tree")))


def _node(tree: dict[str, Any], task_id: str) -> dict[str, Any]:
    return next(item for item in tree["nodes"] if item["wbs_task_id"] == task_id)


def _assert_node(
    node: dict[str, Any],
    *,
    direct: str,
    descendant: str,
    total: str,
    direct_count: int,
    descendant_count: int,
) -> None:
    assert Decimal(node["direct_labor_cost"]) == Decimal(direct), node
    assert Decimal(node["descendant_labor_cost"]) == Decimal(descendant), node
    assert Decimal(node["total_labor_cost"]) == Decimal(total), node
    assert Decimal(node["actual_labor_cost"]) == Decimal(direct), node
    assert node["direct_allocation_count"] == direct_count, node
    assert node["descendant_allocation_count"] == descendant_count, node
    assert node["total_allocation_count"] == direct_count + descendant_count, node


# ==================== 汇总口径 ====================


def test_single_level_parent_and_child(client: TestClient) -> None:
    ctx = _context(client)
    parent = _task(client, ctx["project"], "1", "基础工程")
    child = _task(client, ctx["project"], "1.1", "土方开挖", parent["id"])
    _alloc(client, ctx, parent["id"], "1000.00")
    _alloc(client, ctx, child["id"], "2500.50")

    tree = _tree(client, ctx["project"])
    _assert_node(
        _node(tree, parent["id"]),
        direct="1000.00",
        descendant="2500.50",
        total="3500.50",
        direct_count=1,
        descendant_count=1,
    )
    _assert_node(
        _node(tree, child["id"]),
        direct="2500.50",
        descendant="0.00",
        total="2500.50",
        direct_count=1,
        descendant_count=0,
    )


def test_three_level_hierarchy(client: TestClient) -> None:
    ctx = _context(client)
    root = _task(client, ctx["project"], "1", "主体工程")
    mid = _task(client, ctx["project"], "1.1", "结构工程", root["id"])
    leaf = _task(client, ctx["project"], "1.1.1", "钢筋绑扎", mid["id"])
    deep = _task(client, ctx["project"], "1.1.1.1", "一层钢筋", leaf["id"])
    _alloc(client, ctx, root["id"], "100.00")
    _alloc(client, ctx, mid["id"], "200.00")
    _alloc(client, ctx, leaf["id"], "300.00")
    _alloc(client, ctx, deep["id"], "400.00")

    tree = _tree(client, ctx["project"])
    _assert_node(
        _node(tree, root["id"]),
        direct="100.00",
        descendant="900.00",
        total="1000.00",
        direct_count=1,
        descendant_count=3,
    )
    _assert_node(
        _node(tree, mid["id"]),
        direct="200.00",
        descendant="700.00",
        total="900.00",
        direct_count=1,
        descendant_count=2,
    )
    _assert_node(
        _node(tree, leaf["id"]),
        direct="300.00",
        descendant="400.00",
        total="700.00",
        direct_count=1,
        descendant_count=1,
    )
    _assert_node(
        _node(tree, deep["id"]),
        direct="400.00",
        descendant="0.00",
        total="400.00",
        direct_count=1,
        descendant_count=0,
    )
    # 项目总额只统计有效分摊记录一次，不按节点求和
    assert Decimal(tree["project_labor_cost"]) == Decimal("1000.00")
    assert tree["valid_allocation_count"] == 4


def test_parent_without_direct_cost_and_leaf_without_children(client: TestClient) -> None:
    ctx = _context(client)
    parent = _task(client, ctx["project"], "1", "装饰工程")
    child_a = _task(client, ctx["project"], "1.1", "抹灰", parent["id"])
    child_b = _task(client, ctx["project"], "1.2", "涂料", parent["id"])
    _alloc(client, ctx, child_a["id"], "600.00")
    _alloc(client, ctx, child_b["id"], "400.00")

    tree = _tree(client, ctx["project"])
    _assert_node(
        _node(tree, parent["id"]),
        direct="0.00",
        descendant="1000.00",
        total="1000.00",
        direct_count=0,
        descendant_count=2,
    )
    assert Decimal(_node(tree, child_a["id"])["descendant_labor_cost"]) == Decimal("0.00")
    assert _node(tree, child_a["id"])["descendant_allocation_count"] == 0


def test_task_without_cost_returns_zero(client: TestClient) -> None:
    ctx = _context(client)
    parent = _task(client, ctx["project"], "1", "安装工程")
    leaf = _task(client, ctx["project"], "1.1", "桥架", parent["id"])
    tree = _tree(client, ctx["project"])
    for task_id in (parent["id"], leaf["id"]):
        node = _node(tree, task_id)
        _assert_node(
            node,
            direct="0.00",
            descendant="0.00",
            total="0.00",
            direct_count=0,
            descendant_count=0,
        )
        assert node["total_labor_cost"] is not None
        assert node["lines"] == []
    assert Decimal(tree["project_labor_cost"]) == Decimal("0.00")


def test_source_changed_excluded_but_traceable(client: TestClient) -> None:
    ctx = _context(client)
    parent = _task(client, ctx["project"], "1", "暖通工程")
    child = _task(client, ctx["project"], "1.1", "风管", parent["id"])
    _alloc(client, ctx, parent["id"], "500.00")
    _alloc(client, ctx, child["id"], "700.00")
    # 上游更正支出金额 → 已生成分摊记录标记 source_changed
    _data(
        client.post(
            f"{BASE}/{ctx['project']}/cost/expenses/{ctx['expense']['id']}/corrections",
            json={"corrected_amount": "90000.00", "reason": "更正工资金额"},
        )
    )
    tree = _tree(client, ctx["project"])
    _assert_node(
        _node(tree, parent["id"]),
        direct="0.00",
        descendant="0.00",
        total="0.00",
        direct_count=0,
        descendant_count=0,
    )
    node = _node(tree, child["id"])
    assert node["lines"][0]["source_changed"] is True
    assert node["line_count"] == 1
    assert tree["source_changed_count"] == 2
    assert Decimal(tree["source_changed_amount"]) == Decimal("1200.00")
    assert Decimal(tree["project_labor_cost"]) == Decimal("0.00")


def test_task_detail_returns_tree_amounts(client: TestClient) -> None:
    ctx = _context(client)
    parent = _task(client, ctx["project"], "1", "幕墙工程")
    child = _task(client, ctx["project"], "1.1", "玻璃", parent["id"])
    _alloc(client, ctx, child["id"], "888.88")
    detail = _data(
        client.get(
            f"{BASE}/{ctx['project']}/labor-cost-allocations/tasks/{parent['id']}"
        )
    )
    assert Decimal(detail["direct_labor_cost"]) == Decimal("0.00")
    assert Decimal(detail["descendant_labor_cost"]) == Decimal("888.88")
    assert Decimal(detail["total_labor_cost"]) == Decimal("888.88")
    # 父任务明细不包含子任务直接分摊记录
    assert detail["lines"] == []


def test_cross_project_tasks_not_mixed(client: TestClient) -> None:
    ctx_a = _context(client)
    ctx_b = _context(client)
    parent_a = _task(client, ctx_a["project"], "1", "A 项目主体")
    parent_b = _task(client, ctx_b["project"], "1", "B 项目主体")
    _alloc(client, ctx_a, parent_a["id"], "300.00")
    _alloc(client, ctx_b, parent_b["id"], "900.00")

    tree_a = _tree(client, ctx_a["project"])
    tree_b = _tree(client, ctx_b["project"])
    assert Decimal(tree_a["project_labor_cost"]) == Decimal("300.00")
    assert Decimal(tree_b["project_labor_cost"]) == Decimal("900.00")
    assert {item["project_id"] for item in tree_a["nodes"]} == {ctx_a["project"]}
    assert {item["project_id"] for item in tree_b["nodes"]} == {ctx_b["project"]}


def test_project_total_matches_valid_records_and_no_new_records(client: TestClient) -> None:
    ctx = _context(client)
    parent = _task(client, ctx["project"], "1", "市政工程")
    child_a = _task(client, ctx["project"], "1.1", "道路", parent["id"])
    child_b = _task(client, ctx["project"], "1.2", "排水", parent["id"])
    _alloc(client, ctx, child_a["id"], "1200.00")
    _alloc(client, ctx, child_b["id"], "800.00")
    before = _data(
        client.get(f"{BASE}/{ctx['project']}/labor-cost-allocations/records")
    )
    tree = _tree(client, ctx["project"])
    after = _data(
        client.get(f"{BASE}/{ctx['project']}/labor-cost-allocations/records")
    )
    summary = _data(client.get(f"{BASE}/{ctx['project']}/labor-cost-allocations/summary"))
    # 多次查询树形汇总不生成或修改任何分摊记录
    _tree(client, ctx["project"])
    after_again = _data(
        client.get(f"{BASE}/{ctx['project']}/labor-cost-allocations/records")
    )
    assert len(before) == len(after) == len(after_again) == 2
    assert {item["id"] for item in after} == {item["id"] for item in before}
    valid_sum = sum(
        (Decimal(item["amount"]) for item in after if not item["source_changed"]),
        Decimal("0.00"),
    )
    assert Decimal(tree["project_labor_cost"]) == valid_sum == Decimal("2000.00")
    assert Decimal(summary["allocated_amount"]) == Decimal("2000.00")
    # 各节点 total 之和会重复计入子任务，因此不能作为项目总额
    node_sum = sum((Decimal(item["total_labor_cost"]) for item in tree["nodes"]), Decimal("0.00"))
    assert node_sum == Decimal("4000.00")


def test_tree_repeated_calls_stable_and_no_duplicate_accumulation(client: TestClient) -> None:
    ctx = _context(client)
    root = _task(client, ctx["project"], "1", "总包")
    mid = _task(client, ctx["project"], "1.1", "分包一", root["id"])
    leaf = _task(client, ctx["project"], "1.1.1", "班组", mid["id"])
    _alloc(client, ctx, leaf["id"], "333.33")
    first = _tree(client, ctx["project"])
    for _ in range(3):
        again = _tree(client, ctx["project"])
        assert again == first
    assert len(first["nodes"]) == 3
    assert Decimal(_node(first, root["id"])["total_labor_cost"]) == Decimal("333.33")


def test_unknown_project_tree_not_found(client: TestClient) -> None:
    _error(
        client.get(f"{BASE}/{uuid4().hex}/labor-cost-allocations/tree"),
        404,
    )


# ==================== FIX-01：独立循环层级检测 ====================


class _CyclicTaskRepository:
    """测试替身：包装真实 WBS 仓储，仅按指定映射篡改 parent_id，用于构造异常层级。

    正常 WBS API 会阻止形成循环，因此通过受控仓储数据模拟，但树形汇总仍走真实服务与算法。
    """

    def __init__(self, real: Any, overrides: dict[str, str | None]) -> None:
        self._real = real
        self._overrides = overrides

    def list_tasks(self, project_id: str, parent_id: str | None = None) -> list[Any]:
        tasks = self._real.list_tasks(project_id, parent_id)
        patched = []
        for task in tasks:
            if task.id in self._overrides:
                patched.append(task.model_copy(update={"parent_id": self._overrides[task.id]}))
            else:
                patched.append(task)
        return patched

    def __getattr__(self, name: str) -> Any:
        return getattr(self._real, name)


def _with_cycle(client: TestClient, overrides: dict[str, str | None]) -> Any:
    """把分摊服务的 WBS 仓储替换为篡改替身（服务构造时已持有引用，需替换服务字段）。"""
    service = client.app.state.labor_cost_allocation_service  # type: ignore[attr-defined]
    original = service._wbs
    service._wbs = _CyclicTaskRepository(original, overrides)
    return original


def _restore(client: TestClient, original: Any) -> None:
    service = client.app.state.labor_cost_allocation_service  # type: ignore[attr-defined]
    service._wbs = original


def _tree_raw(client: TestClient, project_id: str) -> Any:
    return client.get(f"{BASE}/{project_id}/labor-cost-allocations/tree")


def _assert_cycle_rejected(response: Any) -> None:
    assert response.status_code == 422, response.text
    body = response.json()["error"]
    assert body["code"] == "BUSINESS_RULE_VIOLATED", body
    assert "循环引用" in body["message"], body


def test_self_referencing_task_rejected(client: TestClient) -> None:
    ctx = _context(client)
    task = _task(client, ctx["project"], "1", "自引用")
    real = _with_cycle(client, {task["id"]: task["id"]})
    try:
        _assert_cycle_rejected(_tree_raw(client, ctx["project"]))
        _assert_cycle_rejected(
            client.get(f"{BASE}/{ctx['project']}/labor-cost-allocations/tasks/{task['id']}")
        )
    finally:
        _restore(client, real)


def test_two_node_cycle_rejected(client: TestClient) -> None:
    ctx = _context(client)
    a = _task(client, ctx["project"], "1", "甲")
    b = _task(client, ctx["project"], "2", "乙")
    real = _with_cycle(client, {a["id"]: b["id"], b["id"]: a["id"]})
    try:
        _assert_cycle_rejected(_tree_raw(client, ctx["project"]))
    finally:
        _restore(client, real)


def test_three_node_cycle_rejected(client: TestClient) -> None:
    ctx = _context(client)
    a = _task(client, ctx["project"], "1", "甲")
    b = _task(client, ctx["project"], "2", "乙")
    c = _task(client, ctx["project"], "3", "丙")
    real = _with_cycle(client, {a["id"]: b["id"], b["id"]: c["id"], c["id"]: a["id"]})
    try:
        _assert_cycle_rejected(_tree_raw(client, ctx["project"]))
    finally:
        _restore(client, real)


def test_root_with_detached_cycle_rejected(client: TestClient) -> None:
    ctx = _context(client)
    root = _task(client, ctx["project"], "1", "正常根任务")
    child = _task(client, ctx["project"], "1.1", "正常子任务", root["id"])
    a = _task(client, ctx["project"], "2", "循环甲")
    b = _task(client, ctx["project"], "3", "循环乙")
    real = _with_cycle(client, {a["id"]: b["id"], b["id"]: a["id"]})
    try:
        _assert_cycle_rejected(_tree_raw(client, ctx["project"]))
    finally:
        _restore(client, real)
    # 恢复后正常层级仍可正确汇总，说明循环未破坏既有口径
    _alloc(client, ctx, child["id"], "120.00")
    tree = _tree(client, ctx["project"])
    assert Decimal(_node(tree, root["id"])["total_labor_cost"]) == Decimal("120.00")


def test_normal_multi_level_tree_not_reported(client: TestClient) -> None:
    ctx = _context(client)
    root = _task(client, ctx["project"], "1", "一级")
    mid = _task(client, ctx["project"], "1.1", "二级", root["id"])
    leaf = _task(client, ctx["project"], "1.1.1", "三级", mid["id"])
    sibling = _task(client, ctx["project"], "2", "另一级")
    _alloc(client, ctx, leaf["id"], "50.00")
    _alloc(client, ctx, sibling["id"], "25.00")
    tree = _tree(client, ctx["project"])
    assert len(tree["nodes"]) == 4
    assert Decimal(_node(tree, root["id"])["total_labor_cost"]) == Decimal("50.00")
    assert Decimal(tree["project_labor_cost"]) == Decimal("75.00")


def test_dangling_parent_treated_as_top_level(client: TestClient) -> None:
    ctx = _context(client)
    task = _task(client, ctx["project"], "1", "悬空父")
    ghost = f"ghost-{uuid4().hex}"
    real = _with_cycle(client, {task["id"]: ghost})
    try:
        tree = _tree(client, ctx["project"])
        assert [item["wbs_task_id"] for item in tree["nodes"]] == [task["id"]]
        # 悬空父 ID 不进入本项目任务集合，按顶层任务处理且不报循环
        assert Decimal(_node(tree, task["id"])["total_labor_cost"]) == Decimal("0.00")
    finally:
        _restore(client, real)


def test_cross_project_parent_not_mixed(client: TestClient) -> None:
    ctx_a = _context(client)
    ctx_b = _context(client)
    task_a = _task(client, ctx_a["project"], "1", "A 任务")
    task_b = _task(client, ctx_b["project"], "1", "B 任务")
    _alloc(client, ctx_b, task_b["id"], "66.00")
    # 让 A 任务指向 B 项目的任务：不属于本项目任务集合，按顶层处理，不混入 B 数据
    real = _with_cycle(client, {task_a["id"]: task_b["id"]})
    try:
        tree = _tree(client, ctx_a["project"])
        assert [item["wbs_task_id"] for item in tree["nodes"]] == [task_a["id"]]
        assert Decimal(tree["project_labor_cost"]) == Decimal("0.00")
    finally:
        _restore(client, real)
    assert Decimal(_tree(client, ctx_b["project"])["project_labor_cost"]) == Decimal("66.00")
