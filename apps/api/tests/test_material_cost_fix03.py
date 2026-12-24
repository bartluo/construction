"""P1-INTEGRATION-019：材料实际消耗成本归集冲正专项测试。

复用 FIX-01/FIX-02 的真实 InMemory 链路构造器，验证：
- 冲正记录只追加，不修改或删除原归集记录；
- 全额冲正、部分冲正、同一原记录多次冲正与超量拒绝；
- request_id 幂等（同参数重放、不同参数/原记录/原因拒绝）与锁内并发原子性；
- 冲正金额 Decimal ROUND_HALF_UP 且作为成本冲减；
- 项目汇总、WBS 汇总、材料分类/材料汇总净额一致；
- 来源分配预览释放冲正数量并允许重新归集；
- 跨项目冲正拒绝。
"""

from __future__ import annotations

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app
from app.modules.material_cost_allocation import tax_inclusive_amount
from tests.test_material_cost_fix01 import (
    _allocate_cost,
    _curl,
    _data,
    _detail,
    _issue_with_two_sources,
    _preview,
    _project,
    _summary,
    _wbs_cost,
)

REASON = "归集数量登记错误"


@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    get_settings.cache_clear()
    with TestClient(create_app()) as test_client:
        yield test_client
    get_settings.cache_clear()


def _post(
    client: TestClient,
    ctx: dict[str, Any],
    *,
    quantity: str | None = None,
    request_id: str | None = None,
    index: int = 0,
) -> Any:
    return _allocate_cost(
        client,
        ctx["project"],
        site_log_id=ctx["log_id"],
        usage_record_id=ctx["usage_id"],
        movement_id=ctx["movement"],
        allocation_id=ctx["sources"][index]["allocation_id"],
        quantity=quantity,
        request_id=request_id or uuid4().hex,
    )


def _reverse(
    client: TestClient,
    project_id: str,
    original_allocation_id: str,
    *,
    quantity: str = "1",
    request_id: str | None = None,
    reason: str = REASON,
) -> Any:
    return client.post(
        _curl(project_id, "/reversals"),
        json={
            "original_allocation_id": original_allocation_id,
            "request_id": request_id or uuid4().hex,
            "quantity": quantity,
            "reason": reason,
        },
    )


def _rev(
    client: TestClient,
    ctx: dict[str, Any],
    original_allocation_id: str,
    **kwargs: Any,
) -> Any:
    return _reverse(client, ctx["project"], original_allocation_id, **kwargs)


def _reversals(client: TestClient, project_id: str) -> list[dict[str, Any]]:
    return _data(client.get(_curl(project_id, "/reversals")))


def _preview_of(client: TestClient, ctx: dict[str, Any]) -> dict[str, Any]:
    return _preview(client, ctx["project"], ctx["log_id"], ctx["usage_id"])


def _line(ctx: dict[str, Any], preview: dict[str, Any], index: int = 0) -> dict[str, Any]:
    target = ctx["sources"][index]["allocation_id"]
    return next(item for item in preview["sources"] if item["allocation_id"] == target)


def _history(ctx: dict[str, Any], preview: dict[str, Any], record_id: str) -> dict[str, Any]:
    for source in preview["sources"]:
        for entry in source["history"]:
            if entry["record"]["id"] == record_id:
                return entry
    raise AssertionError(f"预览中找不到原归集记录 {record_id}")


def _allocated(
    client: TestClient,
    ctx: dict[str, Any],
    quantity: str,
    index: int = 0,
) -> dict[str, Any]:
    return _data(_post(client, ctx, quantity=quantity, index=index), 201)["record"]


def test_full_reversal(client: TestClient) -> None:
    """场景 1：原归集记录全额冲正，冲正金额等于原金额。"""
    ctx = _issue_with_two_sources(client)
    original = _allocated(client, ctx, "2")
    result = _data(_rev(client, ctx, original["id"], quantity="2"), 201)
    reversal = result["record"]
    assert result["idempotent_replay"] is False
    assert Decimal(reversal["quantity"]) == Decimal("2.000")
    assert Decimal(reversal["amount"]) == Decimal("200.00")
    assert reversal["original_allocation_id"] == original["id"]
    assert reversal["reason"] == REASON
    assert reversal["order_line_id"] == original["order_line_id"]
    assert reversal["unit_price"] == original["unit_price"]
    assert reversal["tax_rate"] == original["tax_rate"]

    history = _history(ctx, _preview_of(client, ctx), original["id"])
    assert Decimal(history["reversed_quantity"]) == Decimal("2.000")
    assert Decimal(history["reversed_amount"]) == Decimal("200.00")
    assert Decimal(history["remaining_quantity"]) == Decimal("0.000")
    assert Decimal(history["remaining_amount"]) == Decimal("0.00")
    assert len(history["reversals"]) == 1


def test_partial_reversal(client: TestClient) -> None:
    """场景 2：部分冲正只冲减对应数量与金额，原记录保留。"""
    ctx = _issue_with_two_sources(client)
    original = _allocated(client, ctx, "4")
    _data(_rev(client, ctx, original["id"], quantity="1.5"), 201)
    history = _history(ctx, _preview_of(client, ctx), original["id"])
    assert Decimal(history["record"]["quantity"]) == Decimal("4.000")
    assert Decimal(history["record"]["amount"]) == Decimal("400.00")
    assert Decimal(history["reversed_quantity"]) == Decimal("1.500")
    assert Decimal(history["reversed_amount"]) == Decimal("150.00")
    assert Decimal(history["remaining_quantity"]) == Decimal("2.500")
    assert Decimal(history["remaining_amount"]) == Decimal("250.00")


def test_multiple_reversals_same_original(client: TestClient) -> None:
    """场景 3：同一原记录分多次冲正，累计数量不超过原记录数量。"""
    ctx = _issue_with_two_sources(client)
    original = _allocated(client, ctx, "3")
    for quantity in ("1", "0.5", "1.5"):
        _data(_rev(client, ctx, original["id"], quantity=quantity), 201)
    history = _history(ctx, _preview_of(client, ctx), original["id"])
    assert len(history["reversals"]) == 3
    assert Decimal(history["reversed_quantity"]) == Decimal("3.000")
    assert Decimal(history["remaining_quantity"]) == Decimal("0.000")


def test_reversal_exceeding_remaining_rejected(client: TestClient) -> None:
    """场景 4：冲正数量超过原记录剩余可冲正数量时拒绝，且不留下记录。"""
    ctx = _issue_with_two_sources(client)
    original = _allocated(client, ctx, "2")
    _data(_rev(client, ctx, original["id"], quantity="1"), 201)
    response = _rev(client, ctx, original["id"], quantity="1.5")
    assert response.status_code == 422, response.text
    assert len(_reversals(client, ctx["project"])) == 1


def test_reversal_after_full_rejected(client: TestClient) -> None:
    """场景 5：已全部冲正后再次冲正拒绝。"""
    ctx = _issue_with_two_sources(client)
    original = _allocated(client, ctx, "1")
    _data(_rev(client, ctx, original["id"], quantity="1"), 201)
    response = _rev(client, ctx, original["id"], quantity="1")
    assert response.status_code == 422, response.text


def test_same_request_id_replay(client: TestClient) -> None:
    """场景 6：同一 request_id 相同参数重放返回原冲正记录。"""
    ctx = _issue_with_two_sources(client)
    original = _allocated(client, ctx, "2")
    request_id = uuid4().hex
    first = _data(_rev(client, ctx, original["id"], request_id=request_id), 201)
    assert first["idempotent_replay"] is False
    again = _data(_rev(client, ctx, original["id"], request_id=request_id), 201)
    assert again["idempotent_replay"] is True
    assert again["record"]["id"] == first["record"]["id"]
    assert len(_reversals(client, ctx["project"])) == 1


def test_same_request_id_different_quantity_rejected(client: TestClient) -> None:
    """场景 7：同一 request_id 不同数量重放拒绝。"""
    ctx = _issue_with_two_sources(client)
    original = _allocated(client, ctx, "3")
    request_id = uuid4().hex
    _data(_rev(client, ctx, original["id"], request_id=request_id, quantity="1"), 201)
    response = _rev(client, ctx, original["id"], request_id=request_id, quantity="2")
    assert response.status_code == 422, response.text


def test_same_request_id_different_original_rejected(client: TestClient) -> None:
    """场景 8：同一 request_id 不同原记录重放拒绝。"""
    ctx = _issue_with_two_sources(client)
    first_original = _allocated(client, ctx, "1", index=0)
    second_original = _allocated(client, ctx, "1", index=1)
    request_id = uuid4().hex
    _data(_rev(client, ctx, first_original["id"], request_id=request_id), 201)
    response = _rev(client, ctx, second_original["id"], request_id=request_id)
    assert response.status_code == 422, response.text


def test_same_request_id_different_reason_rejected(client: TestClient) -> None:
    """场景 9：同一 request_id 不同原因重放拒绝。"""
    ctx = _issue_with_two_sources(client)
    original = _allocated(client, ctx, "2")
    request_id = uuid4().hex
    _data(_rev(client, ctx, original["id"], request_id=request_id, reason="数量登记错误"), 201)
    response = _rev(client, ctx, original["id"], request_id=request_id, reason="单位录入错误")
    assert response.status_code == 422, response.text


def test_concurrent_different_requests_never_exceed(client: TestClient) -> None:
    """场景 10：不同 request_id 并发冲正，累计数量不得超限。"""
    ctx = _issue_with_two_sources(client)
    original = _allocated(client, ctx, "3")

    def submit(_: int) -> int:
        return int(_rev(client, ctx, original["id"], quantity="1").status_code)

    with ThreadPoolExecutor(max_workers=4) as pool:
        codes = list(pool.map(submit, range(4)))
    assert codes.count(201) == 3
    assert codes.count(422) == 1
    total = sum(
        Decimal(item["quantity"])
        for item in _reversals(client, ctx["project"])
        if item["original_allocation_id"] == original["id"]
    )
    assert total == Decimal("3.000")


def test_concurrent_same_request_id_single_record(client: TestClient) -> None:
    """场景 11：相同 request_id 并发提交，只生成一条冲正记录。"""
    ctx = _issue_with_two_sources(client)
    original = _allocated(client, ctx, "2")
    request_id = uuid4().hex

    def submit(_: int) -> int:
        return int(_rev(client, ctx, original["id"], request_id=request_id).status_code)

    with ThreadPoolExecutor(max_workers=4) as pool:
        codes = list(pool.map(submit, range(4)))
    assert set(codes) == {201}
    assert len(_reversals(client, ctx["project"])) == 1


def test_failed_reversal_leaves_no_partial_record(client: TestClient) -> None:
    """场景 12：冲正失败不留下部分记录，原记录与汇总不变。"""
    ctx = _issue_with_two_sources(client)
    original = _allocated(client, ctx, "2")
    before = _summary(client, ctx["project"])
    response = _rev(client, ctx, original["id"], quantity="0")
    assert response.status_code == 422, response.text
    assert _reversals(client, ctx["project"]) == []
    after = _summary(client, ctx["project"])
    assert after["allocated_amount"] == before["allocated_amount"]
    assert after["allocated_quantity"] == before["allocated_quantity"]


def test_reversal_amount_round_half_up(client: TestClient) -> None:
    """场景 13：冲正金额按原单价、税率与数量 Decimal ROUND_HALF_UP 计算。"""
    ctx = _issue_with_two_sources(client)
    original = _allocated(client, ctx, "2")
    records = _detail(client, ctx["project"])["records"]
    target = next(item for item in records if item["id"] == original["id"])
    expected = tax_inclusive_amount(
        Decimal("0.333"), Decimal(target["unit_price"]), Decimal(target["tax_rate"])
    )
    reversal = _data(_rev(client, ctx, original["id"], quantity="0.333"), 201)["record"]
    assert Decimal(reversal["amount"]) == expected
    assert len(reversal["amount"].split(".")[-1]) == 2


def test_project_summary_deducts_reversal(client: TestClient) -> None:
    """场景 14：项目汇总正确扣减冲正金额与数量。"""
    ctx = _issue_with_two_sources(client)
    original = _allocated(client, ctx, "4")
    before = _summary(client, ctx["project"])
    _data(_rev(client, ctx, original["id"], quantity="1.5"), 201)
    after = _summary(client, ctx["project"])
    amount_gap = Decimal(before["allocated_amount"]) - Decimal(after["allocated_amount"])
    quantity_gap = Decimal(before["allocated_quantity"]) - Decimal(after["allocated_quantity"])
    assert amount_gap == Decimal("150.00")
    assert quantity_gap == Decimal("1.500")
    assert Decimal(after["reversed_amount"]) == Decimal("150.00")
    assert Decimal(after["reversed_quantity"]) == Decimal("1.500")
    assert after["reversal_count"] == 1


def test_wbs_summary_deducts_reversal(client: TestClient) -> None:
    """场景 15：WBS 汇总正确扣减冲正金额与数量。"""
    ctx = _issue_with_two_sources(client)
    original = _allocated(client, ctx, "4")
    before = _wbs_cost(client, ctx["project"], ctx["task"]["id"])
    _data(_rev(client, ctx, original["id"], quantity="2"), 201)
    after = _wbs_cost(client, ctx["project"], ctx["task"]["id"])
    amount_gap = Decimal(before["allocated_amount"]) - Decimal(after["allocated_amount"])
    quantity_gap = Decimal(before["allocated_quantity"]) - Decimal(after["allocated_quantity"])
    assert amount_gap == Decimal("200.00")
    assert quantity_gap == Decimal("2.000")
    assert Decimal(after["reversed_amount"]) == Decimal("200.00")
    assert after["reversal_count"] == 1
    project = _summary(client, ctx["project"])
    assert project["allocated_amount"] == after["allocated_amount"]
    assert project["allocated_quantity"] == after["allocated_quantity"]


def test_category_and_material_summary_deduct(client: TestClient) -> None:
    """场景 16：材料分类与材料汇总正确扣减冲正金额。"""
    ctx = _issue_with_two_sources(client)
    original = _allocated(client, ctx, "4")
    before = _summary(client, ctx["project"])
    _data(_rev(client, ctx, original["id"], quantity="1"), 201)
    after = _summary(client, ctx["project"])
    for group in ("by_category", "by_material", "by_wbs"):
        before_row = sum(Decimal(item["allocated_amount"]) for item in before[group])
        after_row = sum(Decimal(item["allocated_amount"]) for item in after[group])
        assert before_row - after_row == Decimal("100.00"), group
        reversed_row = sum(Decimal(item["reversed_amount"]) for item in after[group])
        assert reversed_row == Decimal("100.00"), group


def test_preview_releases_reversed_quantity(client: TestClient) -> None:
    """场景 17：来源分配预览按净额计算已归集与剩余可归集数量。"""
    ctx = _issue_with_two_sources(client)
    original = _allocated(client, ctx, "4")
    _data(_rev(client, ctx, original["id"], quantity="1.5"), 201)
    preview = _preview_of(client, ctx)
    line = _line(ctx, preview)
    assert Decimal(line["already_allocated_quantity"]) == Decimal("2.500")
    assert Decimal(line["reversed_quantity"]) == Decimal("1.500")
    assert Decimal(line["remaining_quantity"]) == Decimal("3.500")
    assert Decimal(preview["already_allocated_quantity"]) == Decimal("2.500")
    assert Decimal(preview["remaining_allocatable_quantity"]) == Decimal("7.500")


def test_released_quantity_can_be_reallocated(client: TestClient) -> None:
    """场景 18：冲正释放的数量允许重新归集，且不突破来源有效数量上限。"""
    ctx = _issue_with_two_sources(client)
    original = _allocated(client, ctx, "6")
    _data(_rev(client, ctx, original["id"], quantity="2"), 201)
    reallocated = _allocated(client, ctx, "2")
    preview = _preview_of(client, ctx)
    line = _line(ctx, preview)
    assert Decimal(line["already_allocated_quantity"]) == Decimal("6.000")
    assert Decimal(line["remaining_quantity"]) == Decimal("0.000")
    over = _post(client, ctx, quantity="1")
    assert over.status_code == 422, over.text
    assert reallocated["allocation_id"] == ctx["sources"][0]["allocation_id"]


def test_reverse_again_after_reallocation(client: TestClient) -> None:
    """场景 19：重新归集后再次冲正仍然正确。"""
    ctx = _issue_with_two_sources(client)
    original = _allocated(client, ctx, "6")
    _data(_rev(client, ctx, original["id"], quantity="3"), 201)
    reallocated = _allocated(client, ctx, "3")
    _data(_rev(client, ctx, reallocated["id"], quantity="1"), 201)
    preview = _preview_of(client, ctx)
    line = _line(ctx, preview)
    assert Decimal(line["already_allocated_quantity"]) == Decimal("5.000")
    assert Decimal(line["remaining_quantity"]) == Decimal("1.000")
    history = _history(ctx, preview, reallocated["id"])
    assert Decimal(history["remaining_quantity"]) == Decimal("2.000")


def test_cross_project_reversal_rejected(client: TestClient) -> None:
    """场景 20：不允许冲正其他项目的归集记录。"""
    owner = _issue_with_two_sources(client)
    original = _allocated(client, owner, "2")
    other = _project(client)
    response = _reverse(client, other, original["id"], quantity="1")
    assert response.status_code == 404, response.text
    assert _reversals(client, other) == []


def test_query_does_not_modify_original(client: TestClient) -> None:
    """场景 21：查询冲正记录与预览不修改原归集记录。"""
    ctx = _issue_with_two_sources(client)
    original = _allocated(client, ctx, "3")
    snapshot = next(
        item for item in _detail(client, ctx["project"])["records"] if item["id"] == original["id"]
    )
    _data(_rev(client, ctx, original["id"], quantity="1"), 201)
    _reversals(client, ctx["project"])
    _preview_of(client, ctx)
    _detail(client, ctx["project"])
    after = next(
        item for item in _detail(client, ctx["project"])["records"] if item["id"] == original["id"]
    )
    assert after == snapshot


def test_reversal_history_immutable(client: TestClient) -> None:
    """场景 22：历史冲正记录不可修改或删除。"""
    ctx = _issue_with_two_sources(client)
    original = _allocated(client, ctx, "2")
    reversal = _data(_rev(client, ctx, original["id"], quantity="1"), 201)["record"]
    path = _curl(ctx["project"], f"/reversals/{reversal['id']}")
    assert client.put(path, json={"quantity": "2"}).status_code in (404, 405)
    assert client.patch(path, json={"reason": "改写"}).status_code in (404, 405)
    assert client.delete(path).status_code in (404, 405)
    stored = _reversals(client, ctx["project"])
    assert [item["id"] for item in stored] == [reversal["id"]]
    assert stored[0]["reason"] == reversal["reason"]
