"""P1-INTEGRATION-043：专业分包费纳入综合实际成本分析专项测试。

全部通过真实 ``create_app()`` + ``TestClient`` 调用既有 API，验证：

* 综合实际成本 = 材料实际成本 + 人工实际成本 + 已确认专业分包费；
* 专业分包费只取成本模块中科目类型为 ``subcontract`` 且 ``status == "confirmed"`` 的支出
  最终有效金额，按 ``spent_on`` 归月；draft、cancelled、其他科目、其他项目一律不计入；
* 更正只计更正后金额，取消后从综合实际成本与相关月份移除，来源变更不自动改写历史成本；
* 成本支出没有任何 WBS 关联字段：专业分包费全部保留为项目级「WBS 未分配专业分包费」，
  不按名称、描述或科目猜测归属，也不自动分摊；
* 材料、人工等既有统计口径不受影响，多项目严格隔离，重复查询不产生写入。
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
from tests.test_actual_cost_tree import (
    _alloc,
    _labor_context,
    _material_chain,
    _material_record,
)

BASE = "/api/v1/projects"
LOG_BASE = "/api/v1/site-logs"


# ---------------- 基础夹具与工具 ----------------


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


def _new_project(client: TestClient, code: str | None = None) -> str:
    token = code or uuid4().hex[:8].upper()
    return str(
        _data(client.post(BASE, json={"code": f"P-043-{token}", "name": f"043 {token}"}), 201)["id"]
    )


def _sub_url(project_id: str, suffix: str = "") -> str:
    return f"{BASE}/{project_id}/subcontracts{suffix}"


def _cost_url(project_id: str, suffix: str = "") -> str:
    return f"{BASE}/{project_id}/subcontract-costs{suffix}"


def _cost_module_url(project_id: str, suffix: str = "") -> str:
    return f"{BASE}/{project_id}/cost{suffix}"


def _actual_url(project_id: str, suffix: str = "") -> str:
    return f"{BASE}/{project_id}/actual-costs{suffix}"


def _period() -> str:
    today = datetime.now(UTC).date()
    return f"{today.year:04d}-{today.month:02d}"


def _task(client: TestClient, project_id: str, code: str, name: str) -> dict[str, Any]:
    return dict(
        _data(
            client.post(
                f"{BASE}/{project_id}/wbs",
                json={"code": code, "name": name, "status": "in_progress"},
            ),
            201,
        )
    )


# ---------------- 分包付款与转换造数 ----------------


def _seed_subjects(client: TestClient, project_id: str) -> list[dict[str, Any]]:
    return _data(client.post(_cost_module_url(project_id, "/subjects/seed-defaults")), 201)


def _subject_by_type(client: TestClient, project_id: str, subject_type: str) -> dict[str, Any]:
    subjects = _data(client.get(_cost_module_url(project_id, "/subjects")))
    return next(item for item in subjects if item["subject_type"] == subject_type)


def _paid_payment(
    client: TestClient, project_id: str, *, tag: str = "043", amount: str = "1000.00"
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """建立分包单位 + 合同 + 清单 + 进场确认 + 计量 + 已登记支付付款，返回 (单位, 合同, 付款)。"""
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
    return party, contract, payment


def _convert(client: TestClient, project_id: str, payment_id: str) -> dict[str, Any]:
    result = _data(
        client.post(
            _cost_url(project_id, "/conversions"),
            json={"payment_id": payment_id, "request_id": uuid4().hex},
        ),
        201,
    )
    return dict(result["record"])


def _confirmed_subcontract(
    client: TestClient, project_id: str, *, tag: str = "043", amount: str = "1000.00"
) -> dict[str, Any]:
    """分包付款 → 转换草稿 → 成本模块既有确认接口确认，返回上下文字典。"""
    _seed_subjects(client, project_id)
    party, contract, payment = _paid_payment(client, project_id, tag=tag, amount=amount)
    record = _convert(client, project_id, payment["id"])
    _data(client.post(_cost_module_url(project_id, f"/expenses/{record['expense_id']}/confirm")))
    return {
        "party": party,
        "contract": contract,
        "payment": payment,
        "record": record,
        "month": record["spent_on"][:7],
    }


def _confirm(client: TestClient, project_id: str, expense_id: str) -> dict[str, Any]:
    return _data(client.post(_cost_module_url(project_id, f"/expenses/{expense_id}/confirm")))


def _correct(client: TestClient, project_id: str, expense_id: str, amount: str) -> dict[str, Any]:
    return _data(
        client.post(
            _cost_module_url(project_id, f"/expenses/{expense_id}/corrections"),
            json={"corrected_amount": amount, "reason": "专业分包费结算金额更正"},
        )
    )


def _cancel(client: TestClient, project_id: str, expense_id: str) -> dict[str, Any]:
    return _data(client.post(_cost_module_url(project_id, f"/expenses/{expense_id}/cancel")))


# ---------------- 统计口径读取 ----------------


def _tree(client: TestClient, project_id: str) -> dict[str, Any]:
    return dict(_data(client.get(_actual_url(project_id, "/wbs-tree"))))


def _comparison(client: TestClient, project_id: str) -> dict[str, Any]:
    return dict(_data(client.get(_actual_url(project_id, "/budget-comparison"))))


def _alerts(client: TestClient, project_id: str) -> dict[str, Any]:
    return dict(_data(client.get(_actual_url(project_id, "/alerts"))))


def _trend(client: TestClient, project_id: str, start: str, end: str) -> dict[str, Any]:
    return dict(
        _data(
            client.get(
                _actual_url(project_id, "/trend"),
                params={"start_month": start, "end_month": end},
            )
        )
    )


def _details(client: TestClient, project_id: str, month: str) -> dict[str, Any]:
    return dict(
        _data(client.get(_actual_url(project_id, "/monthly-details"), params={"month": month}))
    )


def _month_item(trend: dict[str, Any], month: str) -> dict[str, Any]:
    return next(item for item in trend["monthly_items"] if item["month"] == month)


def _kinds(report: dict[str, Any]) -> set[str]:
    return {item["kind"] for item in report["alerts"]}


# ==================== 1. 分包付款转换为 draft 后综合实际成本不增加 ====================


def test_draft_subcontract_not_in_actual_cost(client: TestClient) -> None:
    project = _new_project(client)
    _seed_subjects(client, project)
    _party, _contract, payment = _paid_payment(client, project, amount="1000.00")
    record = _convert(client, project, payment["id"])
    month = record["spent_on"][:7]

    tree = _tree(client, project)
    assert _money(tree["project_subcontract_cost"]) == Decimal("0.00")
    assert _money(tree["project_actual_cost"]) == Decimal("0.00")
    assert tree["confirmed_subcontract_expense_count"] == 0
    assert _money(tree["wbs_unallocated_subcontract_cost"]) == Decimal("0.00")

    assert _money(_comparison(client, project)["actual_cost_total"]) == Decimal("0.00")
    trend = _trend(client, project, month, month)
    assert _money(trend["subcontract_total"]) == Decimal("0.00")
    assert _money(trend["actual_cost_total"]) == Decimal("0.00")
    assert trend["excluded_draft_subcontract_count"] == 1
    assert _money(trend["excluded_draft_subcontract_amount"]) == Decimal("1000.00")

    details = _details(client, project, month)
    assert details["subcontract_details"] == []
    assert _money(details["subcontract_total"]) == Decimal("0.00")
    assert len(details["excluded_subcontract_details"]) == 1
    assert details["excluded_subcontract_details"][0]["counted"] is False
    assert _kinds(_alerts(client, project)) <= {"budget_not_comparable"}


# ==================== 2-4. 确认后增加、分类正确、合计 = 三类之和 ====================


def test_confirmed_subcontract_added_with_correct_categories(client: TestClient) -> None:
    ctx = _labor_context(client, amount="5000.00")
    project = ctx["project"]
    task = _task(client, project, "1", "主体结构")
    _alloc(client, ctx, task["id"], "1200.50")
    chain = _material_chain(client, project, task_id=task["id"], unit_price="100")
    _material_record(client, project, chain)

    before = _tree(client, project)
    assert _money(before["project_material_cost"]) == Decimal("1000.00")
    assert _money(before["project_labor_cost"]) == Decimal("1200.50")
    assert _money(before["project_subcontract_cost"]) == Decimal("0.00")

    sub = _confirmed_subcontract(client, project, amount="3000.00")
    tree = _tree(client, project)
    # 3. 分类金额：专业分包费不混入材料或人工
    assert _money(tree["project_material_cost"]) == Decimal("1000.00")
    assert _money(tree["project_labor_cost"]) == Decimal("1200.50")
    assert _money(tree["project_subcontract_cost"]) == Decimal("3000.00")
    # 4. 综合 = 三类有效成本之和
    assert _money(tree["project_actual_cost"]) == (
        _money(tree["project_material_cost"])
        + _money(tree["project_labor_cost"])
        + _money(tree["project_subcontract_cost"])
    )
    assert _money(tree["project_actual_cost"]) == Decimal("5200.50")
    assert tree["confirmed_subcontract_expense_count"] == 1
    node = next(item for item in tree["nodes"] if item["wbs_task_id"] == task["id"])
    assert _money(node["total_material_cost"]) == Decimal("1000.00")
    assert _money(node["total_labor_cost"]) == Decimal("1200.50")

    comparison = _comparison(client, project)
    assert _money(comparison["material_actual_cost"]) == Decimal("1000.00")
    assert _money(comparison["labor_actual_cost"]) == Decimal("1200.50")
    assert _money(comparison["subcontract_actual_cost"]) == Decimal("3000.00")
    assert _money(comparison["actual_cost_total"]) == Decimal("5200.50")
    assert _money(sub["record"]["net_amount"]) == Decimal("3000.00")


def test_other_subjects_not_counted_as_subcontract(client: TestClient) -> None:
    project = _new_project(client)
    _seed_subjects(client, project)
    labor = _subject_by_type(client, project, "labor")
    material = _subject_by_type(client, project, "material")
    for subject, amount in ((labor, "800.00"), (material, "600.00")):
        expense = _data(
            client.post(
                _cost_module_url(project, "/expenses"),
                json={
                    "subject_id": subject["id"],
                    "name": f"其他科目支出-{amount}",
                    "amount": amount,
                    "spent_on": "2026-03-10",
                },
            ),
            201,
        )
        _confirm(client, project, expense["id"])
    tree = _tree(client, project)
    # 其他科目的成本支出不按支出金额计入综合实际成本（材料/人工有各自归集口径）
    assert _money(tree["project_subcontract_cost"]) == Decimal("0.00")
    assert _money(tree["project_actual_cost"]) == Decimal("0.00")
    trend = _trend(client, project, "2026-03", "2026-03")
    assert _money(trend["actual_cost_total"]) == Decimal("0.00")


# ==================== 5. 按 spent_on 进入正确月份 ====================


def test_subcontract_month_follows_spent_on(client: TestClient) -> None:
    ctx = _confirmed_subcontract(client, _new_project(client), amount="1500.00")
    month = ctx["month"]
    trend = _trend(client, ctx["record"]["project_id"], "2000-01", "2099-12")
    item = _month_item(trend, month)
    assert _money(item["subcontract_cost"]) == Decimal("1500.00")
    assert item["subcontract_expense_count"] == 1
    # 其他月份为零
    others = [row for row in trend["monthly_items"] if row["month"] != month]
    assert all(_money(row["subcontract_cost"]) == Decimal("0.00") for row in others)
    details = _details(client, ctx["record"]["project_id"], month)
    assert _money(details["subcontract_total"]) == Decimal("1500.00")
    assert details["subcontract_details"][0]["spent_on"] == ctx["record"]["spent_on"]
    assert details["trend_consistent"] is True


# ==================== 6-7. draft 不进趋势/明细/预警；confirmed 进趋势/明细/预算对比 ==============


def test_draft_and_confirmed_split_across_reports(client: TestClient) -> None:
    project = _new_project(client)
    _seed_subjects(client, project)
    _party, _contract, draft_payment = _paid_payment(client, project, tag="D", amount="700.00")
    draft = _convert(client, project, draft_payment["id"])
    _party2, _contract2, paid_payment = _paid_payment(client, project, tag="C", amount="900.00")
    confirmed = _convert(client, project, paid_payment["id"])
    _confirm(client, project, confirmed["expense_id"])
    month = confirmed["spent_on"][:7]

    trend = _trend(client, project, month, month)
    item = _month_item(trend, month)
    assert _money(item["subcontract_cost"]) == Decimal("900.00")
    assert item["subcontract_expense_count"] == 1
    assert trend["excluded_draft_subcontract_count"] == 1
    assert _money(trend["excluded_draft_subcontract_amount"]) == Decimal("700.00")

    details = _details(client, project, month)
    assert [row["expense_id"] for row in details["subcontract_details"]] == [
        confirmed["expense_id"]
    ]
    assert [row["expense_id"] for row in details["excluded_subcontract_details"]] == [
        draft["expense_id"]
    ]
    assert _money(details["actual_cost_total"]) == Decimal("900.00")

    comparison = _comparison(client, project)
    assert _money(comparison["subcontract_actual_cost"]) == Decimal("900.00")
    assert _money(comparison["actual_cost_total"]) == Decimal("900.00")


# ==================== 8. 专业分包费参与超预算 / 接近预算预警 ====================


def _budget(client: TestClient, project_id: str, amount: str) -> None:
    _data(
        client.post(
            _cost_module_url(project_id, "/budgets"),
            json={
                "code": f"B-{uuid4().hex[:6]}",
                "name": "项目总预算",
                "total_amount": amount,
                "compiled_on": "2026-01-01",
                "status": "approved",
            },
        ),
        201,
    )


def test_subcontract_drives_over_budget_alert(client: TestClient) -> None:
    project = _new_project(client)
    _budget(client, project, "2000.00")
    assert "actual_cost_over_budget" not in _kinds(_alerts(client, project))
    _confirmed_subcontract(client, project, amount="2500.00")

    comparison = _comparison(client, project)
    assert comparison["budget_status"] == "over_budget"
    assert _money(comparison["actual_cost_total"]) == Decimal("2500.00")
    assert _money(comparison["over_budget_amount"]) == Decimal("500.00")
    assert comparison["execution_rate"] == "125.00"
    report = _alerts(client, project)
    assert "actual_cost_over_budget" in _kinds(report)
    assert report["highest_level"] == "danger"


def test_subcontract_drives_near_budget_alert(client: TestClient) -> None:
    project = _new_project(client)
    _budget(client, project, "2000.00")
    _confirmed_subcontract(client, project, amount="1700.00")
    comparison = _comparison(client, project)
    assert comparison["budget_status"] == "under_budget"
    assert comparison["execution_rate"] == "85.00"
    report = _alerts(client, project)
    kinds = _kinds(report)
    assert "actual_cost_near_budget" in kinds
    assert "actual_cost_over_budget" not in kinds


def test_draft_subcontract_does_not_trigger_alert(client: TestClient) -> None:
    project = _new_project(client)
    _budget(client, project, "1000.00")
    _seed_subjects(client, project)
    _party, _contract, payment = _paid_payment(client, project, amount="5000.00")
    _convert(client, project, payment["id"])
    report = _alerts(client, project)
    kinds = _kinds(report)
    assert "actual_cost_over_budget" not in kinds
    assert "actual_cost_near_budget" not in kinds
    assert "unallocated_subcontract_cost" not in kinds


# ==================== 9. 更正后只计更正后金额 ====================


def test_corrected_subcontract_counted_once(client: TestClient) -> None:
    project = _new_project(client)
    ctx = _confirmed_subcontract(client, project, amount="2000.00")
    expense_id = ctx["record"]["expense_id"]
    corrected = _correct(client, project, expense_id, "1600.00")
    assert len(corrected["corrections"]) == 1
    assert _money(corrected["corrections"][0]["before_amount"]) == Decimal("2000.00")
    assert _money(corrected["corrections"][0]["corrected_amount"]) == Decimal("1600.00")

    tree = _tree(client, project)
    assert _money(tree["project_subcontract_cost"]) == Decimal("1600.00")
    assert _money(tree["project_actual_cost"]) == Decimal("1600.00")
    trend = _trend(client, project, ctx["month"], ctx["month"])
    assert _money(_month_item(trend, ctx["month"])["subcontract_cost"]) == Decimal("1600.00")
    assert _money(trend["subcontract_total"]) == Decimal("1600.00")
    details = _details(client, project, ctx["month"])
    assert _money(details["subcontract_total"]) == Decimal("1600.00")
    assert len(details["subcontract_details"]) == 1
    assert details["subcontract_details"][0]["correction_count"] == 1
    assert details["subcontract_details"][0]["corrected"] is True


# ==================== 10. 取消后从综合实际成本与相关月份移除 ====================


def test_cancelled_subcontract_removed(client: TestClient) -> None:
    project = _new_project(client)
    ctx = _confirmed_subcontract(client, project, amount="1800.00")
    month = ctx["month"]
    assert _money(_tree(client, project)["project_subcontract_cost"]) == Decimal("1800.00")

    cancelled = _cancel(client, project, ctx["record"]["expense_id"])
    assert cancelled["status"] == "cancelled"

    tree = _tree(client, project)
    assert _money(tree["project_subcontract_cost"]) == Decimal("0.00")
    assert _money(tree["project_actual_cost"]) == Decimal("0.00")
    assert tree["confirmed_subcontract_expense_count"] == 0
    assert _money(tree["wbs_unallocated_subcontract_cost"]) == Decimal("0.00")
    trend = _trend(client, project, month, month)
    assert _money(_month_item(trend, month)["subcontract_cost"]) == Decimal("0.00")
    assert trend["excluded_cancelled_subcontract_count"] == 1
    assert _money(trend["excluded_cancelled_subcontract_amount"]) == Decimal("1800.00")
    details = _details(client, project, month)
    assert details["subcontract_details"] == []
    assert [row["expense_id"] for row in details["excluded_subcontract_details"]] == [
        ctx["record"]["expense_id"]
    ]
    assert _money(_comparison(client, project)["actual_cost_total"]) == Decimal("0.00")


# ==================== 11. 来源变更不自动改写历史成本、不重复计入 ====================


def test_source_change_does_not_rewrite_cost(client: TestClient) -> None:
    project = _new_project(client)
    ctx = _confirmed_subcontract(client, project, amount="1200.00")
    expense_id = ctx["record"]["expense_id"]
    before = _data(client.get(_cost_module_url(project, f"/expenses/{expense_id}")))

    _data(
        client.patch(
            _sub_url(project, f"/parties/{ctx['party']['id']}"),
            json={"name": "华建分包-更名"},
        )
    )
    _data(
        client.patch(
            _sub_url(project, f"/contracts/{ctx['contract']['id']}"),
            json={"name": "主体施工分包合同-更名"},
        )
    )
    record = next(
        item
        for item in _data(client.get(_cost_url(project, "/conversions")))
        if item["payment_id"] == ctx["payment"]["id"]
    )
    assert record["source_changed"] is True

    after = _data(client.get(_cost_module_url(project, f"/expenses/{expense_id}")))
    assert _money(after["amount"]) == _money(before["amount"])
    assert after["payee"] == before["payee"]
    assert after["spent_on"] == before["spent_on"]
    tree = _tree(client, project)
    assert _money(tree["project_subcontract_cost"]) == Decimal("1200.00")
    assert tree["confirmed_subcontract_expense_count"] == 1
    trend = _trend(client, project, ctx["month"], ctx["month"])
    assert _money(trend["subcontract_total"]) == Decimal("1200.00")


# ==================== 12-13. 无 WBS 关联进入未分配；WBS 关联与跨项目 ====================


def test_subcontract_without_wbs_is_unallocated(client: TestClient) -> None:
    project = _new_project(client)
    task = _task(client, project, "1", "主体结构")
    ctx = _confirmed_subcontract(client, project, amount="2400.00")

    tree = _tree(client, project)
    assert _money(tree["project_subcontract_cost"]) == Decimal("2400.00")
    assert _money(tree["project_actual_cost"]) == Decimal("2400.00")
    # 不按合同名称 / 付款描述 / 分包单位名称 / 科目推断 WBS 任务
    assert _money(tree["wbs_allocated_subcontract_cost"]) == Decimal("0.00")
    assert _money(tree["wbs_unallocated_subcontract_cost"]) == Decimal("2400.00")
    assert tree["wbs_unallocated_subcontract_count"] == 1
    node = next(item for item in tree["nodes"] if item["wbs_task_id"] == task["id"])
    assert _money(node["total_actual_cost"]) == Decimal("0.00")
    assert sum((_money(item["total_actual_cost"]) for item in tree["nodes"]), Decimal()) == (
        Decimal("0.00")
    )
    details = _details(client, project, ctx["month"])
    line = details["subcontract_details"][0]
    assert line["wbs_allocated"] is False
    assert line["wbs_task_id"] is None
    assert _money(details["unallocated_subcontract_total"]) == Decimal("2400.00")
    report = _alerts(client, project)
    alert = next(
        item for item in report["alerts"] if item["kind"] == "unallocated_subcontract_cost"
    )
    assert alert["level"] == "warning"
    assert _money(alert["amount"]) == Decimal("2400.00")
    assert alert["count"] == 1


def test_wbs_allocation_not_inferred_and_cross_project_rejected(client: TestClient) -> None:
    project = _new_project(client)
    other = _new_project(client)
    foreign_task = _task(client, other, "1", "外部项目任务")
    own_task = _task(client, project, "1", "本项目任务")
    _confirmed_subcontract(client, project, amount="900.00")

    # 成本支出没有任何 WBS 字段：API 与模型均不接受 WBS 归属输入
    expenses = _data(client.get(_cost_module_url(project, "/expenses")))
    expense = expenses[0] if isinstance(expenses, list) else expenses["items"][0]
    assert not any("wbs" in key for key in expense)
    response = client.patch(
        _cost_module_url(project, f"/expenses/{expense['id']}"),
        json={"wbs_task_id": own_task["id"]},
    )
    assert response.status_code == 422, response.text
    # 支出仍为已确认，状态与金额未被写入
    unchanged = _data(client.get(_cost_module_url(project, f"/expenses/{expense['id']}")))
    assert unchanged["status"] == "confirmed"
    assert _money(unchanged["amount"]) == Decimal("900.00")

    # 跨项目：外部项目的任务不能接收本项目的分包费；两边各自独立统计
    tree = _tree(client, project)
    assert _money(tree["wbs_allocated_subcontract_cost"]) == Decimal("0.00")
    assert _money(tree["wbs_unallocated_subcontract_cost"]) == Decimal("900.00")
    assert foreign_task["id"] not in {item["wbs_task_id"] for item in tree["nodes"]}
    tree_other = _tree(client, other)
    assert _money(tree_other["project_subcontract_cost"]) == Decimal("0.00")
    assert _money(tree_other["project_actual_cost"]) == Decimal("0.00")


# ==================== 14. 多项目严格隔离 ====================


def test_multi_project_isolation(client: TestClient) -> None:
    project_a = _new_project(client)
    project_b = _new_project(client)
    _confirmed_subcontract(client, project_a, amount="1100.00")
    _confirmed_subcontract(client, project_b, amount="2200.00")

    tree_a = _tree(client, project_a)
    tree_b = _tree(client, project_b)
    assert _money(tree_a["project_subcontract_cost"]) == Decimal("1100.00")
    assert _money(tree_b["project_subcontract_cost"]) == Decimal("2200.00")
    trend_a = _trend(client, project_a, "2000-01", "2099-12")
    assert _money(trend_a["subcontract_total"]) == Decimal("1100.00")
    assert trend_a["subcontract_expense_count"] == 1


# ==================== 15. 其他成本来源统计不受影响 ====================


def test_existing_sources_unaffected(client: TestClient) -> None:
    ctx = _labor_context(client, amount="9000.00")
    project = ctx["project"]
    task = _task(client, project, "1", "装饰")
    chain = _material_chain(client, project, task_id=task["id"], unit_price="50")
    _material_record(client, project, chain)
    _alloc(client, ctx, task["id"], "400.00")
    base_tree = _tree(client, project)
    base_comparison = _comparison(client, project)
    base_trend = _trend(client, project, "2026-02", "2026-03")

    _confirmed_subcontract(client, project, amount="1000.00")
    tree = _tree(client, project)
    assert _money(tree["project_material_cost"]) == _money(base_tree["project_material_cost"])
    assert _money(tree["project_labor_cost"]) == _money(base_tree["project_labor_cost"])
    assert _money(tree["wbs_unallocated_material_cost"]) == _money(
        base_tree["wbs_unallocated_material_cost"]
    )
    node_before = next(i for i in base_tree["nodes"] if i["wbs_task_id"] == task["id"])
    node_after = next(i for i in tree["nodes"] if i["wbs_task_id"] == task["id"])
    assert node_after == node_before
    comparison = _comparison(client, project)
    assert _money(comparison["material_actual_cost"]) == _money(
        base_comparison["material_actual_cost"]
    )
    assert _money(comparison["labor_actual_cost"]) == _money(base_comparison["labor_actual_cost"])
    trend = _trend(client, project, "2026-02", "2026-03")
    for month in ("2026-02", "2026-03"):
        before = _month_item(base_trend, month)
        after = _month_item(trend, month)
        assert _money(after["material_cost"]) == _money(before["material_cost"])
        assert _money(after["labor_cost"]) == _money(before["labor_cost"])
    # 成本模块其他科目支出（人工费科目）仍按自身口径统计，不被当作专业分包费
    assert _money(tree["project_subcontract_cost"]) == Decimal("1000.00")


# ==================== 16. 空月份、零金额与跨月边界 ====================


def test_empty_month_and_month_boundary(client: TestClient) -> None:
    project = _new_project(client)
    _seed_subjects(client, project)
    subject = _subject_by_type(client, project, "subcontract")
    empty_month = "2026-05"
    empty = _trend(client, project, empty_month, empty_month)
    assert _money(empty["subcontract_total"]) == Decimal("0.00")
    assert _money(empty["actual_cost_total"]) == Decimal("0.00")
    assert empty["subcontract_expense_count"] == 0
    empty_details = _details(client, project, empty_month)
    assert empty_details["subcontract_details"] == []
    assert _money(empty_details["actual_cost_total"]) == Decimal("0.00")

    # 月末 / 月初边界：spent_on 落在 3-31 只归 3 月，4-01 只归 4 月
    for spent_on, amount in (("2026-03-31", "300.00"), ("2026-04-01", "400.00")):
        expense = _data(
            client.post(
                _cost_module_url(project, "/expenses"),
                json={
                    "subject_id": subject["id"],
                    "name": f"专业分包费-{spent_on}",
                    "amount": amount,
                    "spent_on": spent_on,
                },
            ),
            201,
        )
        _confirm(client, project, expense["id"])
    trend = _trend(client, project, "2026-03", "2026-04")
    assert _money(_month_item(trend, "2026-03")["subcontract_cost"]) == Decimal("300.00")
    assert _money(_month_item(trend, "2026-04")["subcontract_cost"]) == Decimal("400.00")
    assert _money(_month_item(trend, "2026-04")["cumulative_subcontract_cost"]) == (
        Decimal("700.00")
    )
    outside = _trend(client, project, "2026-04", "2026-04")
    assert _money(outside["outside_range_subcontract_cost"]) == Decimal("300.00")
    assert _money(outside["subcontract_total"]) == Decimal("400.00")


# ==================== 17. 重复查询不产生重复统计或状态写入 ====================


def test_repeated_query_read_only(client: TestClient) -> None:
    project = _new_project(client)
    ctx = _confirmed_subcontract(client, project, amount="1500.00")
    month = ctx["month"]
    expense_before = _data(
        client.get(_cost_module_url(project, f"/expenses/{ctx['record']['expense_id']}"))
    )
    conversions_before = _data(client.get(_cost_url(project, "/conversions")))
    first = _tree(client, project)
    assert _tree(client, project) == first
    assert _comparison(client, project) == _comparison(client, project)
    assert _trend(client, project, month, month) == _trend(client, project, month, month)
    assert _details(client, project, month) == _details(client, project, month)
    assert _alerts(client, project) == _alerts(client, project)
    assert _money(_tree(client, project)["project_subcontract_cost"]) == Decimal("1500.00")
    assert (
        _data(client.get(_cost_module_url(project, f"/expenses/{ctx['record']['expense_id']}")))
        == expense_before
    )
    assert _data(client.get(_cost_url(project, "/conversions"))) == conversions_before
    for path in ("/wbs-tree", "/budget-comparison", "/alerts"):
        assert client.post(_actual_url(project, path)).status_code == 405


def test_project_not_found(client: TestClient) -> None:
    response = client.get(_actual_url("missing-project", "/wbs-tree"))
    assert response.status_code == 404
    _error(response, 404)
