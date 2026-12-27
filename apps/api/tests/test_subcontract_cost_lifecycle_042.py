"""P1-INTEGRATION-042：分包成本草稿与实际成本统计生命周期闭环专项测试。

全部通过真实 ``create_app()`` + ``TestClient`` 调用既有 API，验证：

- 分包付款转换后成本支出为 draft，且不进入任何「已确认」实际成本口径：
  成本汇总、成本分析月度、成本预警、预算执行对比、综合实际成本预警、
  WBS 实际成本树、月度实际成本明细；
- 只能由成本模块既有确认接口 ``POST /cost/expenses/{id}/confirm`` 确认；
  分包转换接口本身不提供确认，重复确认被拒绝；
- 确认后金额、科目、成本日期与 041 转换快照一致；
- 来源变更不自动改写草稿或已确认成本，也不重复计入；
- 已确认支出按既有更正/取消规则处理，统计不重复累计；
- 跨项目严格隔离，其他成本来源（人工费、材料）统计不受影响。
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app

BASE = "/api/v1/projects"
SUBCONTRACT_SUBJECT = "subcontract"


# ---------------- 基础夹具与工具 ----------------


@pytest.fixture()
def app() -> Any:
    get_settings.cache_clear()
    return create_app()


@pytest.fixture()
def client(app: Any) -> TestClient:
    return TestClient(app)


def _new_project(client: TestClient, code: str) -> str:
    return _data(client.post(BASE, json={"code": code, "name": f"{code} 项目"}), 201)["id"]


@pytest.fixture()
def project_id(client: TestClient) -> str:
    return _new_project(client, "P-042-A")


@pytest.fixture()
def other_project_id(client: TestClient) -> str:
    return _new_project(client, "P-042-B")


def _sub_url(project_id: str, suffix: str = "") -> str:
    return f"{BASE}/{project_id}/subcontracts{suffix}"


def _cost_url(project_id: str, suffix: str = "") -> str:
    return f"{BASE}/{project_id}/subcontract-costs{suffix}"


def _cost_module_url(project_id: str, suffix: str = "") -> str:
    return f"{BASE}/{project_id}/cost{suffix}"


def _actual_url(project_id: str, suffix: str = "") -> str:
    return f"{BASE}/{project_id}/actual-costs{suffix}"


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


def _period() -> str:
    today = datetime.now(UTC).date()
    return f"{today.year:04d}-{today.month:02d}"


def _paid_date() -> str:
    return datetime.now(UTC).date().isoformat()


# ---------------- 分包付款与转换造数 ----------------


def _seed_subjects(client: TestClient, project_id: str) -> list[dict[str, Any]]:
    return _data(client.post(_cost_module_url(project_id, "/subjects/seed-defaults")), 201)


def _subcontract_subject(client: TestClient, project_id: str) -> dict[str, Any]:
    subjects = _data(client.get(_cost_module_url(project_id, "/subjects")))
    return next(item for item in subjects if item["subject_type"] == SUBCONTRACT_SUBJECT)


def _paid_payment(
    client: TestClient,
    project_id: str,
    *,
    tag: str = "042",
    amount: str = "1000.00",
) -> tuple[dict[str, Any], dict[str, Any]]:
    """建立分包单位 + 合同 + 清单 + 进场确认 + 计量 + 已登记支付付款，返回 (合同, 付款)。"""
    suffix = uuid4().hex[:6].upper()
    party = _data(
        client.post(
            _sub_url(project_id, "/parties"),
            json={"name": f"华建分包-{tag}", "credit_code": f"91310115MA1K{suffix}"},
        ),
        201,
    )
    contract = _data(
        client.post(
            _sub_url(project_id, "/contracts"),
            json={
                "name": f"主体施工分包合同-{tag}",
                "party_id": party["id"],
                "amount_ex_tax": "100000.00",
            },
        ),
        201,
    )
    item = _data(
        client.post(
            _sub_url(project_id, f"/contracts/{contract['id']}/items"),
            json={
                "code": f"BOQ-{suffix}",
                "name": "土方开挖",
                "unit": "m3",
                "quantity": "1000.000",
                "unit_price": "50.00",
            },
        ),
        201,
    )
    entry = _data(
        client.post(
            _sub_url(project_id, "/entries"),
            json={"party_id": party["id"], "contract_id": contract["id"]},
        ),
        201,
    )
    for action in ("submit", "approve", "confirm"):
        _data(
            client.post(
                _sub_url(project_id, f"/entries/{entry['id']}/actions"), json={"action": action}
            )
        )
    # 付款批准金额不得超过累计已确认计量，先登记一条已确认计量
    measurement = _data(
        client.post(
            _sub_url(project_id, "/measurements"),
            json={
                "contract_id": contract["id"],
                "item_id": item["id"],
                "period": _period(),
                "declared_quantity": "500.000",
            },
        ),
        201,
    )
    for action in ("review", "approve", "confirm"):
        _data(
            client.post(
                _sub_url(project_id, f"/measurements/{measurement['id']}/review"),
                json={"action": action},
            )
        )
    payment = _data(
        client.post(
            _sub_url(project_id, "/payments"),
            json={"contract_id": contract["id"], "amount": amount},
        ),
        201,
    )
    for action in ("submit", "approve"):
        _data(
            client.post(
                _sub_url(project_id, f"/payments/{payment['id']}/review"), json={"action": action}
            )
        )
    payment = _data(
        client.post(
            _sub_url(project_id, f"/payments/{payment['id']}/review"),
            json={"action": "confirm_payment", "reference": f"BANK-{suffix}"},
        )
    )
    assert payment["status"] == "paid"
    return contract, payment


def _convert(
    client: TestClient, project_id: str, payment_id: str, request_id: str | None = None
) -> dict[str, Any]:
    return _data(
        client.post(
            _cost_url(project_id, "/conversions"),
            json={"payment_id": payment_id, "request_id": request_id or uuid4().hex},
        ),
        201,
    )


def _record(client: TestClient, project_id: str, payment_id: str) -> dict[str, Any]:
    records = _data(client.get(_cost_url(project_id, "/conversions")))
    return next(item for item in records if item["payment_id"] == payment_id)


def _expense(client: TestClient, project_id: str, expense_id: str) -> dict[str, Any]:
    return _data(client.get(_cost_module_url(project_id, f"/expenses/{expense_id}")))


def _convert_paid(
    client: TestClient, project_id: str, *, tag: str = "042", amount: str = "1000.00"
) -> dict[str, Any]:
    """返回转换结果 ``record`` 与付款 ID，便于后续统计断言。"""
    _seed_subjects(client, project_id)
    contract, payment = _paid_payment(client, project_id, tag=tag, amount=amount)
    record = _convert(client, project_id, payment["id"])
    return {"contract": contract, "payment": payment, "record": record["record"]}


# ---------------- 统计口径读取 ----------------


def _cost_summary(client: TestClient, project_id: str) -> dict[str, Any]:
    return _data(client.get(_cost_module_url(project_id, "/summary")))


def _cost_analysis(client: TestClient, project_id: str) -> dict[str, Any]:
    return _data(client.get(_cost_module_url(project_id, "/analysis")))


def _cost_alerts(client: TestClient, project_id: str) -> dict[str, Any]:
    return _data(client.get(_cost_module_url(project_id, "/alerts")))


def _actual_tree(client: TestClient, project_id: str) -> dict[str, Any]:
    return _data(client.get(_actual_url(project_id, "/wbs-tree")))


def _actual_alerts(client: TestClient, project_id: str) -> dict[str, Any]:
    return _data(client.get(_actual_url(project_id, "/alerts")))


def _actual_trend(client: TestClient, project_id: str, month: str) -> dict[str, Any]:
    return _data(
        client.get(
            _actual_url(project_id, "/trend"), params={"start_month": month, "end_month": month}
        )
    )


def _month_row(analysis: dict[str, Any], month: str) -> dict[str, Any]:
    return next(item for item in analysis["by_month"] if item["month"] == month)


# ---------------- 1–2. draft 支出不进入已确认实际成本 ----------------


def test_conversion_creates_draft_expense(client: TestClient, project_id: str) -> None:
    ctx = _convert_paid(client, project_id)
    record = ctx["record"]
    assert record["expense_id"]
    expense = _expense(client, project_id, record["expense_id"])
    assert expense["status"] == "draft"
    assert expense["confirmed_at"] is None
    assert _money(expense["amount"]) == _money(record["net_amount"])


def test_draft_not_in_confirmed_actual_cost(client: TestClient, project_id: str) -> None:
    ctx = _convert_paid(client, project_id, amount="1000.00")
    record = ctx["record"]
    summary = _cost_summary(client, project_id)
    assert _money(summary["confirmed_expense_total"]) == Decimal("0.00")
    assert _money(summary["unconfirmed_expense_total"]) == Decimal("1000.00")
    assert _money(summary["remaining_budget"]) == _money(summary["budget_total"])

    analysis = _cost_analysis(client, project_id)
    subject_row = next(
        item for item in analysis["by_subject"] if item["subject_id"] == record["subject_id"]
    )
    assert _money(subject_row["confirmed_amount"]) == Decimal("0.00")
    assert _money(subject_row["draft_amount"]) == Decimal("1000.00")

    # 项目已确认实际成本树 / 预算执行对比均不含草稿
    tree = _actual_tree(client, project_id)
    assert _money(tree["project_actual_cost"]) == Decimal("0.00")
    comparison = _data(client.get(_actual_url(project_id, "/budget-comparison")))
    assert _money(comparison["actual_cost_total"]) == Decimal("0.00")


# ---------------- 3. draft 不进入月度实际成本趋势 ----------------


def test_draft_not_in_monthly_trend(client: TestClient, project_id: str) -> None:
    ctx = _convert_paid(client, project_id, amount="1000.00")
    spent_on = ctx["payment"]["paid_at"][:10]
    month = spent_on[:7]

    analysis = _cost_analysis(client, project_id)
    row = _month_row(analysis, month)
    assert _money(row["confirmed_amount"]) == Decimal("0.00")
    assert _money(row["draft_amount"]) == Decimal("1000.00")

    trend = _actual_trend(client, project_id, month)
    assert _money(trend["actual_cost_total"]) == Decimal("0.00")
    assert _money(trend["labor_total"]) == Decimal("0.00")
    assert _money(trend["material_total"]) == Decimal("0.00")
    assert trend["labor_record_count"] == 0

    details = _data(
        client.get(_actual_url(project_id, "/monthly-details"), params={"month": month})
    )
    assert _money(details["actual_cost_total"]) == Decimal("0.00")


# ---------------- 4. draft 不触发已确认实际成本口径的成本预警 ----------------


def test_draft_not_trigger_confirmed_cost_alerts(client: TestClient, project_id: str) -> None:
    # 预算 100 元，草稿 1000 元：若误计入会触发超预算 / 接近预算预警
    _data(
        client.post(
            _cost_module_url(project_id, "/budgets"),
            json={
                "code": "B-042",
                "name": "2026 预算",
                "compiled_on": datetime.now(UTC).date().isoformat(),
                "total_amount": "100.00",
                "status": "approved",
            },
        ),
        201,
    )
    _convert_paid(client, project_id, amount="1000.00")

    alerts = _cost_alerts(client, project_id)
    kinds = {item["kind"] for item in alerts["alerts"]}
    assert "over_budget" not in kinds
    assert "near_budget" not in kinds
    summary = _cost_summary(client, project_id)
    assert _money(summary["confirmed_expense_total"]) == Decimal("0.00")
    assert _money(summary["execution_rate"]) == Decimal("0.00")

    actual_alerts = _actual_alerts(client, project_id)
    actual_kinds = {item["kind"] for item in actual_alerts["alerts"]}
    assert "actual_cost_over_budget" not in actual_kinds
    assert "actual_cost_near_budget" not in actual_kinds
    assert _money(actual_alerts["actual_cost_total"]) == Decimal("0.00")


# ---------------- 5. draft 不进入已确认 WBS 实际成本归集 ----------------


def test_draft_not_in_wbs_actual_cost(client: TestClient, project_id: str) -> None:
    _convert_paid(client, project_id)
    tree = _actual_tree(client, project_id)
    assert tree["nodes"] == []
    assert _money(tree["project_actual_cost"]) == Decimal("0.00")
    assert _money(tree["wbs_allocated_labor_cost"]) == Decimal("0.00")
    assert _money(tree["wbs_unallocated_labor_cost"]) == Decimal("0.00")
    # 分包来源不会自动生成 WBS 分摊记录
    allocations = _data(client.get(f"{BASE}/{project_id}/labor-cost-allocations/records"))
    assert allocations == []


# ---------------- 6–7. 成本模块既有确认接口确认后才进入统计，字段与 041 快照一致 ----------------


def test_confirm_via_cost_module_enters_actual_cost(client: TestClient, project_id: str) -> None:
    ctx = _convert_paid(client, project_id, amount="1000.00")
    record, payment = ctx["record"], ctx["payment"]
    expense_id = record["expense_id"]
    subject = _subcontract_subject(client, project_id)
    spent_on = payment["paid_at"][:10]

    # 分包模块不提供确认入口：转换只产出 draft
    assert _expense(client, project_id, expense_id)["status"] == "draft"

    confirmed = _data(client.post(_cost_module_url(project_id, f"/expenses/{expense_id}/confirm")))
    assert confirmed["status"] == "confirmed"
    # 金额、科目、项目、成本日期与 041 转换快照一致
    assert _money(confirmed["amount"]) == _money(record["net_amount"])
    assert confirmed["subject_id"] == subject["id"] == record["subject_id"]
    assert confirmed["project_id"] == project_id
    assert confirmed["spent_on"] == spent_on

    summary = _cost_summary(client, project_id)
    assert _money(summary["confirmed_expense_total"]) == Decimal("1000.00")
    assert _money(summary["unconfirmed_expense_total"]) == Decimal("0.00")

    analysis = _cost_analysis(client, project_id)
    subject_row = next(
        item for item in analysis["by_subject"] if item["subject_id"] == subject["id"]
    )
    assert _money(subject_row["confirmed_amount"]) == Decimal("1000.00")
    assert _money(subject_row["draft_amount"]) == Decimal("0.00")
    row = _month_row(analysis, spent_on[:7])
    assert _money(row["confirmed_amount"]) == Decimal("1000.00")


def test_repeated_confirm_not_double_counted(client: TestClient, project_id: str) -> None:
    ctx = _convert_paid(client, project_id, amount="1000.00")
    expense_id = ctx["record"]["expense_id"]
    _data(client.post(_cost_module_url(project_id, f"/expenses/{expense_id}/confirm")))

    message = _error(
        client.post(_cost_module_url(project_id, f"/expenses/{expense_id}/confirm")), 422
    )
    assert "已确认" in message
    assert _money(_cost_summary(client, project_id)["confirmed_expense_total"]) == Decimal(
        "1000.00"
    )

    # 转换接口不会因成本已确认而再次转换，也不会确认成本
    _error(
        client.post(
            _cost_url(project_id, "/conversions"),
            json={"payment_id": ctx["payment"]["id"], "request_id": uuid4().hex},
        ),
        409,
    )
    assert _money(_cost_summary(client, project_id)["confirmed_expense_total"]) == Decimal(
        "1000.00"
    )


# ---------------- 8. 来源变更不自动改写草稿与已确认成本 ----------------


def test_source_change_does_not_rewrite_costs(client: TestClient, project_id: str) -> None:
    draft_ctx = _convert_paid(client, project_id, tag="draft", amount="1000.00")
    confirmed_ctx = _convert_paid(client, project_id, tag="confirmed", amount="2000.00")
    confirmed_id = confirmed_ctx["record"]["expense_id"]
    _data(client.post(_cost_module_url(project_id, f"/expenses/{confirmed_id}/confirm")))
    draft_before = _expense(client, project_id, draft_ctx["record"]["expense_id"])
    confirmed_before = _expense(client, project_id, confirmed_id)

    # 经真实 PATCH 接口修改合同名称（来源变更）
    _data(
        client.patch(
            _sub_url(project_id, f"/contracts/{draft_ctx['contract']['id']}"),
            json={"name": "主体施工分包合同（修订）"},
        )
    )
    _data(
        client.patch(
            _sub_url(project_id, f"/contracts/{confirmed_ctx['contract']['id']}"),
            json={"name": "主体施工分包合同（修订）"},
        )
    )

    for payment_id in (draft_ctx["payment"]["id"], confirmed_ctx["payment"]["id"]):
        assert _record(client, project_id, payment_id)["source_changed"] is True

    draft_after = _expense(client, project_id, draft_before["id"])
    confirmed_after = _expense(client, project_id, confirmed_id)
    for field in ("amount", "spent_on", "subject_id", "status", "name", "payee"):
        assert draft_after[field] == draft_before[field]
        assert confirmed_after[field] == confirmed_before[field]

    # 已确认部分只统计一次，草稿仍未计入
    summary = _cost_summary(client, project_id)
    assert _money(summary["confirmed_expense_total"]) == Decimal("2000.00")
    assert _money(summary["unconfirmed_expense_total"]) == Decimal("1000.00")


# ---------------- 9. 已确认支出按既有更正 / 取消规则处理 ----------------


def test_correction_keeps_statistics_consistent(client: TestClient, project_id: str) -> None:
    ctx = _convert_paid(client, project_id, amount="1000.00")
    expense_id = ctx["record"]["expense_id"]
    _data(client.post(_cost_module_url(project_id, f"/expenses/{expense_id}/confirm")))

    corrected = _data(
        client.post(
            _cost_module_url(project_id, f"/expenses/{expense_id}/corrections"),
            json={"corrected_amount": "800.00", "reason": "分包计量核减"},
        )
    )
    assert _money(corrected["amount"]) == Decimal("800.00")
    assert _money(corrected["corrections"][0]["before_amount"]) == Decimal("1000.00")
    summary = _cost_summary(client, project_id)
    assert _money(summary["confirmed_expense_total"]) == Decimal("800.00")

    cancelled = _data(client.post(_cost_module_url(project_id, f"/expenses/{expense_id}/cancel")))
    assert cancelled["status"] == "cancelled"
    summary = _cost_summary(client, project_id)
    assert _money(summary["confirmed_expense_total"]) == Decimal("0.00")
    analysis = _cost_analysis(client, project_id)
    spent_on = ctx["payment"]["paid_at"][:10]
    assert all(
        item["month"] != spent_on[:7] or _money(item["confirmed_amount"]) == 0
        for item in analysis["by_month"]
    )


def test_draft_correction_rejected_but_deletable(client: TestClient, project_id: str) -> None:
    ctx = _convert_paid(client, project_id)
    expense_id = ctx["record"]["expense_id"]
    message = _error(
        client.post(
            _cost_module_url(project_id, f"/expenses/{expense_id}/corrections"),
            json={"corrected_amount": "500.00", "reason": "草稿不应更正"},
        ),
        422,
    )
    assert "草稿" in message
    assert _data(client.delete(_cost_module_url(project_id, f"/expenses/{expense_id}"))) is not None


# ---------------- 10. 项目隔离 ----------------


def test_projects_are_isolated(client: TestClient, project_id: str, other_project_id: str) -> None:
    _seed_subjects(client, other_project_id)
    ctx = _convert_paid(client, project_id, amount="1000.00")
    _data(
        client.post(
            _cost_module_url(project_id, f"/expenses/{ctx['record']['expense_id']}/confirm")
        )
    )

    other_summary = _cost_summary(client, other_project_id)
    assert _money(other_summary["confirmed_expense_total"]) == Decimal("0.00")
    assert other_summary["expense_count"] == 0
    assert _data(client.get(_cost_url(other_project_id, "/conversions"))) == []
    assert _money(_actual_tree(client, other_project_id)["project_actual_cost"]) == Decimal("0.00")
    # 跨项目不能确认本项目的分包支出
    _error(
        client.post(
            _cost_module_url(other_project_id, f"/expenses/{ctx['record']['expense_id']}/confirm")
        ),
        404,
    )


# ---------------- 11. 其他成本来源统计不受影响 ----------------


def test_other_sources_unaffected(client: TestClient, project_id: str) -> None:
    task = _data(
        client.post(
            f"{BASE}/{project_id}/wbs",
            json={"code": "W-042", "name": "土方工程"},
        ),
        201,
    )
    labor_subject = _data(
        client.post(
            _cost_module_url(project_id, "/subjects"),
            json={"code": "01", "name": "人工费", "subject_type": "labor"},
        ),
        201,
    )
    labor_expense = _data(
        client.post(
            _cost_module_url(project_id, "/expenses"),
            json={
                "subject_id": labor_subject["id"],
                "name": "人工费-李四-工资",
                "amount": "300.00",
                "spent_on": "2026-03-31",
            },
        ),
        201,
    )
    _data(client.post(_cost_module_url(project_id, f"/expenses/{labor_expense['id']}/confirm")))
    _data(
        client.post(
            f"{BASE}/{project_id}/labor-cost-allocations/records",
            json={
                "expense_id": labor_expense["id"],
                "wbs_task_id": task["id"],
                "amount": "300.00",
                "request_id": uuid4().hex,
                "note": "042 其他来源回归",
            },
        ),
        201,
    )

    ctx = _convert_paid(client, project_id, amount="1000.00")
    summary = _cost_summary(client, project_id)
    assert _money(summary["confirmed_expense_total"]) == Decimal("300.00")

    tree = _actual_tree(client, project_id)
    assert _money(tree["project_labor_cost"]) == Decimal("300.00")
    assert _money(tree["project_material_cost"]) == Decimal("0.00")
    assert _money(tree["project_actual_cost"]) == Decimal("300.00")

    _data(
        client.post(
            _cost_module_url(project_id, f"/expenses/{ctx['record']['expense_id']}/confirm")
        )
    )
    tree_after = _actual_tree(client, project_id)
    # 人工分摊仍为 300，分包已确认支出不会进入人工 / 材料口径；
    # P1-INTEGRATION-043 起已确认专业分包费单独计入综合实际成本
    assert _money(tree_after["project_labor_cost"]) == Decimal("300.00")
    assert _money(tree_after["project_material_cost"]) == Decimal("0.00")
    assert _money(tree_after["project_subcontract_cost"]) == Decimal("1000.00")
    assert _money(tree_after["project_actual_cost"]) == Decimal("1300.00")
    assert _money(_cost_summary(client, project_id)["confirmed_expense_total"]) == Decimal(
        "1300.00"
    )

    labor_rows = _data(client.get(f"{BASE}/{project_id}/labor-cost-allocations/expenses"))
    assert [row["expense_id"] for row in labor_rows] == [labor_expense["id"]]
