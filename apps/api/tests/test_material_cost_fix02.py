"""P1-INTEGRATION-018 FIX-02：部分归集、操作幂等与剩余数量闭环专项测试。

复用 FIX-01 的真实 InMemory 链路构造器，验证 source 下多次 request_id 分批归集、
请求重放拒绝、锁内并发原子性、预览剩余数量与汇总一致性。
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
    LOG_BASE,
    _allocate_cost,
    _detail,
    _issue_with_two_sources,
    _murl,
    _preview,
    _project,
    _summary,
    _wbs_cost,
)


@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    get_settings.cache_clear()
    with TestClient(create_app()) as test_client:
        yield test_client
    get_settings.cache_clear()


def _six_unit_source(client: TestClient) -> dict[str, Any]:
    """一条有效数量 6、单价 100 的来源分配（所属来源分配 4、单价 200）。"""
    return _issue_with_two_sources(client, price_a="100", price_b="200")


def _post(
    client: TestClient,
    ctx: dict[str, Any],
    *,
    request_id: str | None = None,
    quantity: str | None = None,
    allocation_id: str | None = None,
    movement_id: str | None = None,
) -> Any:
    return _allocate_cost(
        client,
        ctx["project"],
        site_log_id=ctx["log_id"],
        usage_record_id=ctx["usage_id"],
        movement_id=movement_id or ctx["movement"],
        allocation_id=allocation_id or ctx["sources"][0]["allocation_id"],
        quantity=quantity,
        request_id=request_id or uuid4().hex,
    )


def _source_line(ctx: dict[str, Any], preview: dict[str, Any], index: int = 0) -> dict[str, Any]:
    target = ctx["sources"][index]["allocation_id"]
    return next(item for item in preview["sources"] if item["allocation_id"] == target)


def _records(client: TestClient, ctx: dict[str, Any]) -> list[dict[str, Any]]:
    return _data(client.get(f"/api/v1/projects/{ctx['project']}/material-costs/allocations"))


def _data(response: Any, status_code: int = 200) -> Any:
    assert response.status_code == status_code, response.text
    return response.json()["data"]


def test_partial_three_steps_close_remaining(client: TestClient) -> None:
    """场景 1-3：6 → 2（剩余 4）→ 3（累计 5，剩余 1）→ 1（累计 6，剩余 0）。"""
    ctx = _six_unit_source(client)
    p, log_id, usage_id = ctx["project"], ctx["log_id"], ctx["usage_id"]

    first = _data(_post(client, ctx, quantity="2"), 201)["record"]
    assert Decimal(first["quantity"]) == Decimal("2.000")
    assert Decimal(first["requested_quantity"]) == Decimal("2.000")
    assert Decimal(first["amount"]) == Decimal("200.00")
    preview = _preview(client, p, log_id, usage_id)
    line = _source_line(ctx, preview)
    assert Decimal(line["verified_quantity"]) == Decimal("6.000")
    assert Decimal(line["already_allocated_quantity"]) == Decimal("2.000")
    assert Decimal(line["remaining_quantity"]) == Decimal("4.000")
    assert Decimal(line["preview_amount"]) == Decimal("400.00")
    assert Decimal(preview["remaining_allocatable_quantity"]) == Decimal("8.000")
    assert len(line["records"]) == 1
    assert line["records"][0]["request_id"] == first["request_id"]

    second = _data(_post(client, ctx, quantity="3"), 201)["record"]
    assert Decimal(second["amount"]) == Decimal("300.00")
    preview = _preview(client, p, log_id, usage_id)
    line = _source_line(ctx, preview)
    assert Decimal(line["already_allocated_quantity"]) == Decimal("5.000")
    assert Decimal(line["remaining_quantity"]) == Decimal("1.000")
    assert Decimal(line["preview_amount"]) == Decimal("100.00")

    third = _data(_post(client, ctx, quantity="1"), 201)["record"]
    assert Decimal(third["amount"]) == Decimal("100.00")
    preview = _preview(client, p, log_id, usage_id)
    line = _source_line(ctx, preview)
    assert Decimal(line["already_allocated_quantity"]) == Decimal("6.000")
    assert Decimal(line["remaining_quantity"]) == Decimal("0.000")
    assert line["preview_amount"] is None
    assert Decimal(preview["preview_amount"]) == Decimal("800.00")
    assert len(line["records"]) == 3


def test_full_allocation_rejects_new_request(client: TestClient) -> None:
    """场景 4：全部归集后再提交新 request_id 必须拒绝超量。"""
    ctx = _six_unit_source(client)
    _data(_post(client, ctx, quantity="2"), 201)
    _data(_post(client, ctx, quantity="4"), 201)
    rejected = _post(client, ctx, quantity="1")
    assert rejected.status_code in (400, 409, 422), rejected.text
    assert len(_records(client, ctx)) == 2


def test_same_request_id_replay_returns_existing(client: TestClient) -> None:
    """场景 5：同一 request_id 重复提交返回既有记录，不重复入账。"""
    ctx = _six_unit_source(client)
    request_id = uuid4().hex
    first = _data(_post(client, ctx, request_id=request_id, quantity="2"), 201)
    replay = _data(_post(client, ctx, request_id=request_id, quantity="2"), 201)
    assert replay["idempotent_replay"] is True
    assert replay["record"]["id"] == first["record"]["id"]
    assert Decimal(replay["record"]["amount"]) == Decimal("200.00")
    assert len(_records(client, ctx)) == 1
    assert Decimal(_summary(client, ctx["project"])["allocated_amount"]) == Decimal("200.00")


def test_same_request_id_different_quantity_rejected(client: TestClient) -> None:
    """场景 6：同一 request_id 修改数量后重放必须拒绝。"""
    ctx = _six_unit_source(client)
    request_id = uuid4().hex
    _data(_post(client, ctx, request_id=request_id, quantity="2"), 201)
    for quantity in ("3", "6", "0"):
        response = _post(client, ctx, request_id=request_id, quantity=quantity)
        assert response.status_code in (400, 409, 422), response.text
    assert len(_records(client, ctx)) == 1


def test_same_request_id_different_links_rejected(client: TestClient) -> None:
    """场景 7：同一 request_id 改变 movement_id 或 allocation_id 必须拒绝。"""
    ctx = _six_unit_source(client)
    request_id = uuid4().hex
    _data(_post(client, ctx, request_id=request_id, quantity="2"), 201)
    other = _post(
        client,
        ctx,
        request_id=request_id,
        quantity="2",
        allocation_id=ctx["sources"][1]["allocation_id"],
    )
    assert other.status_code in (400, 409, 422), other.text
    other_movement = _post(
        client, ctx, request_id=request_id, quantity="2", movement_id="mov-other"
    )
    assert other_movement.status_code in (400, 409, 422), other_movement.text
    assert len(_records(client, ctx)) == 1


def test_different_request_ids_partial_same_source(client: TestClient) -> None:
    """场景 8：不同 request_id 可以分别归集同一来源分配。"""
    ctx = _six_unit_source(client)
    first = _data(_post(client, ctx, quantity="2"), 201)["record"]
    second = _data(_post(client, ctx, quantity="4"), 201)["record"]
    assert first["request_id"] != second["request_id"]
    assert first["allocation_id"] == second["allocation_id"] == ctx["sources"][0]["allocation_id"]
    assert len(_records(client, ctx)) == 2
    assert Decimal(_summary(client, ctx["project"])["allocated_amount"]) == Decimal("600.00")


def test_concurrent_different_request_ids_never_exceed_verified(client: TestClient) -> None:
    """场景 9：两个不同 request_id 并发归集，累计数量不能超过来源有效数量。"""
    ctx = _six_unit_source(client)
    requests = [(uuid4().hex, "4"), (uuid4().hex, "4")]

    def submit(item: tuple[str, str]) -> int:
        request_id, quantity = item
        return _post(client, ctx, request_id=request_id, quantity=quantity).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(submit, requests))
    assert statuses.count(201) == 1, statuses
    assert statuses.count(422) == 1, statuses
    records = _records(client, ctx)
    assert len(records) == 1
    assert Decimal(records[0]["quantity"]) <= Decimal("6.000")


def test_concurrent_same_request_id_only_one_record(client: TestClient) -> None:
    """场景 10：同一 request_id 并发重复提交，只生成一条归集记录。"""
    ctx = _six_unit_source(client)
    request_id = uuid4().hex

    def submit(_: int) -> int:
        return _post(client, ctx, request_id=request_id, quantity="2").status_code

    with ThreadPoolExecutor(max_workers=8) as pool:
        statuses = list(pool.map(submit, range(8)))
    assert all(status == 201 for status in statuses), statuses
    records = _records(client, ctx)
    assert len(records) == 1
    assert Decimal(_summary(client, ctx["project"])["allocated_amount"]) == Decimal("200.00")


def test_concurrent_partial_preview_remaining(client: TestClient) -> None:
    """场景 11：并发部分归集后预览剩余数量准确。"""
    ctx = _six_unit_source(client)
    requests = [(uuid4().hex, "2"), (uuid4().hex, "3")]

    def submit(item: tuple[str, str]) -> int:
        request_id, quantity = item
        return _post(client, ctx, request_id=request_id, quantity=quantity).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert all(status == 201 for status in pool.map(submit, requests))
    preview = _preview(client, ctx["project"], ctx["log_id"], ctx["usage_id"])
    line = _source_line(ctx, preview)
    assert Decimal(line["verified_quantity"]) == Decimal("6.000")
    assert Decimal(line["already_allocated_quantity"]) == Decimal("5.000")
    assert Decimal(line["remaining_quantity"]) == Decimal("1.000")
    assert Decimal(line["preview_amount"]) == Decimal("100.00")
    assert len(line["records"]) == 2


@pytest.mark.parametrize("quantity", ["0", "-1", "0.000"])
def test_zero_or_negative_quantity_rejected(client: TestClient, quantity: str) -> None:
    """场景 12：归集数量为 0 或负数必须拒绝。"""
    ctx = _six_unit_source(client)
    response = _post(client, ctx, quantity=quantity)
    assert response.status_code in (400, 422), response.text
    assert _records(client, ctx) == []


def test_quantity_exceeding_remaining_rejected(client: TestClient) -> None:
    """场景 13：归集数量超过剩余数量必须拒绝。"""
    ctx = _six_unit_source(client)
    _data(_post(client, ctx, quantity="4"), 201)
    response = _post(client, ctx, quantity="2.001")
    assert response.status_code in (400, 422), response.text
    assert len(_records(client, ctx)) == 1


def test_per_record_rounding_and_summary_consistency(client: TestClient) -> None:
    """场景 14：金额按每条明细独立舍入，汇总与明细金额之和一致。"""
    ctx = _issue_with_two_sources(client, price_a="100.55", price_b="200")
    p = ctx["project"]
    for quantity in ("0.333", "0.333", "0.334"):
        _data(_post(client, ctx, quantity=quantity), 201)
    records = _records(client, ctx)
    assert len(records) == 3
    for record in records:
        expected = tax_inclusive_amount(
            Decimal(record["quantity"]), Decimal(record["unit_price"]), Decimal(record["tax_rate"])
        )
        assert Decimal(record["amount"]) == expected
    expected_total = sum((Decimal(record["amount"]) for record in records), Decimal("0"))
    assert Decimal(_summary(client, p)["allocated_amount"]) == expected_total


def test_project_wbs_material_summaries_after_partials(client: TestClient) -> None:
    """场景 15：项目汇总、WBS 汇总、材料汇总在多次部分归集后保持一致。"""
    ctx = _six_unit_source(client)
    p = ctx["project"]
    _data(_post(client, ctx, quantity="2"), 201)
    _data(_post(client, ctx, quantity="3"), 201)
    _data(
        _post(
            client,
            ctx,
            quantity="4",
            allocation_id=ctx["sources"][1]["allocation_id"],
        ),
        201,
    )
    detail = _detail(client, p)
    expected = sum((Decimal(r["amount"]) for r in detail["records"]), Decimal("0"))
    assert expected == Decimal("1300.00")
    assert Decimal(detail["summary"]["allocated_amount"]) == expected
    assert sum(
        (Decimal(row["allocated_amount"]) for row in detail["summary"]["by_material"]),
        Decimal("0"),
    ) == expected
    assert sum(
        (Decimal(row["allocated_amount"]) for row in detail["summary"]["by_wbs"]),
        Decimal("0"),
    ) == expected
    assert sum(
        (Decimal(row["allocated_amount"]) for row in detail["summary"]["by_category"]),
        Decimal("0"),
    ) == expected
    wbs = _wbs_cost(client, p, ctx["task"]["id"])
    assert Decimal(wbs["allocated_amount"]) == expected
    assert Decimal(detail["summary"]["allocated_quantity"]) == Decimal("9.000")


def test_unpriced_source_still_rejected(client: TestClient) -> None:
    """场景 16：无可靠采购价格的来源仍不能归集金额。"""
    from tests.test_material_cost_fix01 import (
        _allocate_issue,
        _issue,
        _link_usage,
        _log,
        _materials,
        _receipt,
        _receipt_movements,
        _setup_source,
        _usage,
        _wbs,
    )

    p = _project(client)
    materials = _materials(client, p)
    priced = _setup_source(client, p, materials, quantity="6", unit_price="100")
    unpriced_receipt = _receipt(
        client, p, materials["warehouse_id"], materials["material_id"], "4"
    )
    unpriced_inbound = _receipt_movements(client, p, unpriced_receipt["id"])[0]
    issue = _issue(client, p, materials["warehouse_id"], materials["material_id"], "10")
    _allocate_issue(
        client,
        p,
        outbound_movement_id=issue["movement"]["id"],
        inbound_movement_id=priced["inbound"]["id"],
        quantity="6",
    )
    _allocate_issue(
        client,
        p,
        outbound_movement_id=issue["movement"]["id"],
        inbound_movement_id=unpriced_inbound["id"],
        quantity="4",
    )
    task = _wbs(client, p)
    log_id = _log(client, p, task["id"], "2026-02-10")
    usage_id = _usage(
        client,
        p,
        log_id,
        material_id=materials["material_id"],
        quantity="10",
        wbs_task_id=task["id"],
    )
    _link_usage(
        client,
        p,
        site_log_id=log_id,
        usage_record_id=usage_id,
        movement_id=issue["movement"]["id"],
    )
    preview = _preview(client, p, log_id, usage_id)
    unpriced = next(s for s in preview["sources"] if s["amount_status"] == "amount_unverifiable")
    assert unpriced["preview_amount"] is None
    response = _allocate_cost(
        client,
        p,
        site_log_id=log_id,
        usage_record_id=usage_id,
        movement_id=issue["movement"]["id"],
        allocation_id=unpriced["allocation_id"],
        quantity="1",
    )
    assert response.status_code in (400, 409, 422), response.text
    assert _records(client, {"project": p}) == []


def test_cross_project_request_id_and_source_isolated(client: TestClient) -> None:
    """场景 17：跨项目 request_id 或来源分配不能串用。"""
    ctx = _six_unit_source(client)
    other = _project(client)
    request_id = uuid4().hex
    _data(_post(client, ctx, request_id=request_id, quantity="2"), 201)
    cross = _allocate_cost(
        client,
        other,
        site_log_id=ctx["log_id"],
        usage_record_id=ctx["usage_id"],
        movement_id=ctx["movement"],
        allocation_id=ctx["sources"][0]["allocation_id"],
        quantity="1",
        request_id=request_id,
    )
    assert cross.status_code in (400, 404, 422), cross.text
    assert _data(client.get(f"/api/v1/projects/{other}/material-costs/allocations")) == []
    # 同项目已存在 request_id 不能复用到其他来源
    reuse = _post(
        client,
        ctx,
        request_id=request_id,
        quantity="1",
        allocation_id=ctx["sources"][1]["allocation_id"],
    )
    assert reuse.status_code in (400, 409, 422), reuse.text
    assert len(_records(client, ctx)) == 1


def test_failed_operations_leave_no_partial_records(client: TestClient) -> None:
    """场景 18：失败操作不能留下部分归集记录。"""
    ctx = _six_unit_source(client)
    for quantity in ("0", "-2", "7"):
        response = _post(client, ctx, quantity=quantity)
        assert response.status_code in (400, 409, 422), response.text
    assert _records(client, ctx) == []
    assert Decimal(_summary(client, ctx["project"])["allocated_amount"]) == Decimal("0")
    replay_id = uuid4().hex
    _data(_post(client, ctx, quantity="2", request_id=replay_id), 201)
    mismatch = _post(client, ctx, quantity="3", request_id=replay_id)
    assert mismatch.status_code in (400, 409, 422), mismatch.text
    assert len(_records(client, ctx)) == 1
    assert Decimal(_summary(client, ctx["project"])["allocated_amount"]) == Decimal("200.00")


def test_queries_and_preview_do_not_mutate_upstream(client: TestClient) -> None:
    """场景 19：预览、查询不修改任何上游业务数据。"""
    ctx = _six_unit_source(client)
    p, log_id, usage_id = ctx["project"], ctx["log_id"], ctx["usage_id"]

    def snapshot() -> tuple[Any, Any, Any, Any]:
        return (
            _data(client.get(_murl(p, "/movements"))),
            _data(client.get(f"{LOG_BASE}/{p}/logs/{log_id}")),
            _data(client.get(f"/api/v1/projects/{p}/inventory-allocations/allocations")),
            _data(client.get(_murl(p, "/receipts"))),
        )

    before = snapshot()
    for _ in range(2):
        _preview(client, p, log_id, usage_id)
        _summary(client, p)
        _detail(client, p)
        _wbs_cost(client, p, ctx["task"]["id"])
    assert before == snapshot()
