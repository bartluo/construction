"""成本管理：预算、科目、合同、支出、统计与预警均基于运行时内存仓储，不连接数据库。"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.modules.cost import InMemoryCostRepository, SubjectInput

BASE = "/api/v1/projects"


def _project(client: TestClient, code: str | None = None) -> str:
    # 共享 session 级 client 时项目编号必须唯一，默认生成随机编号
    payload = {"code": code or f"CP-{uuid4().hex[:10]}", "name": "成本项目"}
    response = client.post(BASE, json=payload)
    assert response.status_code == 201, response.json()
    return response.json()["data"]["id"]


def _cost(project_id: str) -> str:
    return f"{BASE}/{project_id}/cost"


def _budget(client: TestClient, project_id: str, **payload: object) -> dict:
    body = {
        "name": "总预算",
        "code": "BUD-001",
        "total_amount": "1000000.00",
        "compiled_on": "2026-01-01",
    }
    body.update(payload)
    response = client.post(f"{_cost(project_id)}/budgets", json=body)
    assert response.status_code == 201, response.json()
    return response.json()["data"]


def _subject(client: TestClient, project_id: str, **payload: object) -> dict:
    body = {"code": "01", "name": "人工费", "subject_type": "labor"}
    body.update(payload)
    response = client.post(f"{_cost(project_id)}/subjects", json=body)
    assert response.status_code == 201, response.json()
    return response.json()["data"]


def _contract(client: TestClient, project_id: str, **payload: object) -> dict:
    body = {
        "code": "HT-001",
        "name": "土建总承包合同",
        "contract_type": "施工总承包",
        "counterparty": "某建工集团",
        "original_amount": "500000.00",
        "signed_on": "2026-01-10",
    }
    body.update(payload)
    response = client.post(f"{_cost(project_id)}/contracts", json=body)
    assert response.status_code == 201, response.json()
    return response.json()["data"]


def _expense(client: TestClient, project_id: str, subject_id: str, **payload: object) -> dict:
    body = {
        "subject_id": subject_id,
        "name": "钢筋采购",
        "amount": "10000.00",
        "spent_on": "2026-02-15",
    }
    body.update(payload)
    response = client.post(f"{_cost(project_id)}/expenses", json=body)
    assert response.status_code == 201, response.json()
    return response.json()["data"]


def _changes(client: TestClient, project_id: str, contract_id: str) -> list[dict]:
    response = client.get(f"{_cost(project_id)}/contracts/{contract_id}/changes")
    assert response.status_code == 200, response.json()
    return response.json()["data"]


def _confirm(client: TestClient, project_id: str, expense_id: str) -> dict:
    response = client.post(f"{_cost(project_id)}/expenses/{expense_id}/confirm")
    assert response.status_code == 200, response.json()
    return response.json()["data"]


# 1. 预算创建、查询、编辑
def test_budget_create_get_update(client: TestClient) -> None:
    project_id = _project(client)
    created = _budget(client, project_id)
    assert created["total_amount"] == "1000000.00"
    assert created["currency"] == "CNY"
    assert created["status"] == "draft"

    listed = client.get(f"{_cost(project_id)}/budgets").json()
    assert [item["id"] for item in listed["data"]] == [created["id"]]
    assert listed["notice"].startswith("DEMO ONLY")

    detail = client.get(f"{_cost(project_id)}/budgets/{created['id']}").json()["data"]
    assert detail["code"] == "BUD-001"

    updated = client.patch(
        f"{_cost(project_id)}/budgets/{created['id']}",
        json={"total_amount": "1200000.50", "status": "approved", "description": "调整后预算"},
    )
    assert updated.status_code == 200, updated.json()
    data = updated.json()["data"]
    assert data["total_amount"] == "1200000.50"
    assert data["status"] == "approved"
    assert data["description"] == "调整后预算"


# 2. 预算编号唯一性
def test_budget_code_unique_within_project(client: TestClient) -> None:
    project_id = _project(client)
    _budget(client, project_id)
    duplicate = client.post(
        f"{_cost(project_id)}/budgets",
        json={
            "name": "重复预算",
            "code": "BUD-001",
            "total_amount": "1.00",
            "compiled_on": "2026-01-01",
        },
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "CONFLICT"

    other_project = _project(client)
    assert client.post(
        f"{_cost(other_project)}/budgets",
        json={
            "name": "另一项目预算",
            "code": "BUD-001",
            "total_amount": "1.00",
            "compiled_on": "2026-01-01",
        },
    ).status_code == 201


def test_budget_rejects_negative_amount(client: TestClient) -> None:
    project_id = _project(client)
    response = client.post(
        f"{_cost(project_id)}/budgets",
        json={
            "name": "非法预算",
            "code": "BUD-X",
            "total_amount": "-1.00",
            "compiled_on": "2026-01-01",
        },
    )
    assert response.status_code == 422


# 3. 成本科目多级结构
def test_subject_multi_level_tree_and_defaults(client: TestClient) -> None:
    project_id = _project(client)
    seeded = client.post(f"{_cost(project_id)}/subjects/seed-defaults").json()["data"]
    assert [item["name"] for item in seeded] == [
        "人工费",
        "材料费",
        "机械使用费",
        "专业分包费",
        "劳务分包费",
        "措施费",
        "管理费",
        "其他费用",
    ]
    # 重复补齐不重复创建
    assert client.post(f"{_cost(project_id)}/subjects/seed-defaults").json()["data"] == []

    labor = next(item for item in seeded if item["code"] == "01")
    child = _subject(client, project_id, code="0101", name="钢筋工", parent_id=labor["id"])
    grand = _subject(
        client, project_id, code="010101", name="绑扎", parent_id=child["id"],
    )
    assert (labor["level"], child["level"], grand["level"]) == (1, 2, 3)

    tree = client.get(f"{_cost(project_id)}/subjects", params={"tree": True}).json()["data"]
    labor_node = next(node for node in tree if node["id"] == labor["id"])
    assert labor_node["children"][0]["id"] == child["id"]
    assert labor_node["children"][0]["children"][0]["id"] == grand["id"]


# 4. 成本科目循环父子拦截
def test_subject_cycle_rejected(client: TestClient) -> None:
    project_id = _project(client)
    root = _subject(client, project_id, code="01")
    child = _subject(client, project_id, code="0101", parent_id=root["id"])

    self_parent = client.patch(
        f"{_cost(project_id)}/subjects/{root['id']}", json={"parent_id": root["id"]},
    )
    assert self_parent.status_code == 422

    cycle = client.patch(
        f"{_cost(project_id)}/subjects/{root['id']}", json={"parent_id": child["id"]},
    )
    assert cycle.status_code == 422
    assert "循环" in cycle.json()["error"]["message"]

    after = client.get(f"{_cost(project_id)}/subjects/{root['id']}").json()["data"]
    assert after["parent_id"] is None
    assert after["level"] == 1

    duplicate_code = client.post(
        f"{_cost(project_id)}/subjects",
        json={"code": "01", "name": "重复", "subject_type": "other"},
    )
    assert duplicate_code.status_code == 409


def test_subject_toggle_active(client: TestClient) -> None:
    project_id = _project(client)
    subject = _subject(client, project_id)
    disabled = client.patch(
        f"{_cost(project_id)}/subjects/{subject['id']}", json={"is_active": False},
    )
    assert disabled.json()["data"]["is_active"] is False
    active_only = client.get(
        f"{_cost(project_id)}/subjects", params={"include_inactive": False},
    ).json()["data"]
    assert active_only == []


# 5. 合同登记和金额计算
def test_contract_registration_and_amount(client: TestClient) -> None:
    project_id = _project(client)
    contract = _contract(client, project_id)
    assert contract["original_amount"] == "500000.00"
    assert contract["confirmed_change_amount"] == "0.00"
    assert contract["current_amount"] == "500000.00"

    listed = client.get(f"{_cost(project_id)}/contracts").json()["data"]
    assert [item["code"] for item in listed] == ["HT-001"]
    detail = client.get(f"{_cost(project_id)}/contracts/{contract['id']}").json()["data"]
    assert detail["name"] == "土建总承包合同"

    edited = client.patch(
        f"{_cost(project_id)}/contracts/{contract['id']}",
        json={"original_amount": "600000.00", "status": "active"},
    ).json()["data"]
    assert edited["current_amount"] == "600000.00"


# 6. 合同变更记录
def test_contract_change_record(client: TestClient) -> None:
    project_id = _project(client)
    contract = _contract(client, project_id)
    response = client.post(
        f"{_cost(project_id)}/contracts/{contract['id']}/changes",
        json={"amount": "50000.00", "changed_on": "2026-03-01", "description": "增加土方量"},
    )
    assert response.status_code == 201, response.json()
    change = response.json()["data"]
    assert change["before_amount"] == "500000.00"
    assert change["change_amount"] == "50000.00"
    assert change["after_amount"] == "550000.00"
    assert change["description"] == "增加土方量"
    assert change["confirmed"] is True

    updated = client.get(f"{_cost(project_id)}/contracts/{contract['id']}").json()["data"]
    assert updated["confirmed_change_amount"] == "50000.00"
    assert updated["current_amount"] == "550000.00"

    history = _changes(client, project_id, contract["id"])
    assert [item["id"] for item in history] == [change["id"]]


# 7. 未确认合同变更不计入合同当前金额
def test_unconfirmed_change_excluded(client: TestClient) -> None:
    project_id = _project(client)
    contract = _contract(client, project_id)
    client.post(
        f"{_cost(project_id)}/contracts/{contract['id']}/changes",
        json={"amount": "80000.00", "changed_on": "2026-03-01", "confirmed": False},
    )
    detail = client.get(f"{_cost(project_id)}/contracts/{contract['id']}").json()["data"]
    assert detail["confirmed_change_amount"] == "0.00"
    assert detail["current_amount"] == "500000.00"
    history = _changes(client, project_id, contract["id"])
    assert len(history) == 1
    assert history[0]["confirmed"] is False


# 8. 实际支出新增、查询和筛选
def test_expense_create_list_and_filter(client: TestClient) -> None:
    project_id = _project(client)
    material = _subject(client, project_id, code="02", name="材料费", subject_type="material")
    labor = _subject(client, project_id, code="01", name="人工费")
    contract = _contract(client, project_id)
    first = _expense(
        client, project_id, material["id"], amount="1000.00", spent_on="2026-02-01",
    )
    second = _expense(
        client, project_id, labor["id"], name="工资", amount="2000.00",
        spent_on="2026-03-01", contract_id=contract["id"],
    )
    third = _expense(
        client, project_id, material["id"], amount="3000.00", spent_on="2026-04-01",
    )
    _confirm(client, project_id, third["id"])

    assert first["code"] == "EXP-20260201-001"
    assert first["status"] == "draft"
    assert second["code"] == "EXP-20260301-001"

    by_subject = client.get(
        f"{_cost(project_id)}/expenses", params={"subject_id": material["id"]},
    ).json()["data"]
    assert {item["id"] for item in by_subject} == {first["id"], third["id"]}

    by_contract = client.get(
        f"{_cost(project_id)}/expenses", params={"contract_id": contract["id"]},
    ).json()["data"]
    assert [item["id"] for item in by_contract] == [second["id"]]

    by_date = client.get(
        f"{_cost(project_id)}/expenses",
        params={"date_from": "2026-02-15", "date_to": "2026-03-31"},
    ).json()["data"]
    assert [item["id"] for item in by_date] == [second["id"]]

    by_status = client.get(
        f"{_cost(project_id)}/expenses", params={"status": "confirmed"},
    ).json()["data"]
    assert [item["id"] for item in by_status] == [third["id"]]

    detail = client.get(f"{_cost(project_id)}/expenses/{first['id']}").json()["data"]
    assert detail["amount"] == "1000.00"

    bad_range = client.get(
        f"{_cost(project_id)}/expenses",
        params={"date_from": "2026-05-01", "date_to": "2026-04-01"},
    )
    assert bad_range.status_code == 422


def test_draft_expense_editable_and_deletable(client: TestClient) -> None:
    project_id = _project(client)
    subject = _subject(client, project_id)
    expense = _expense(client, project_id, subject["id"])
    updated = client.patch(
        f"{_cost(project_id)}/expenses/{expense['id']}",
        json={"amount": "12000.00", "payee": "某钢材公司"},
    )
    assert updated.status_code == 200, updated.json()
    assert updated.json()["data"]["amount"] == "12000.00"
    assert updated.json()["data"]["payee"] == "某钢材公司"

    deleted = client.delete(f"{_cost(project_id)}/expenses/{expense['id']}")
    assert deleted.status_code == 200
    assert client.get(f"{_cost(project_id)}/expenses").json()["data"] == []
    assert client.get(f"{_cost(project_id)}/expenses/{expense['id']}").status_code == 404


# 9. 草稿支出不计入实际成本
def test_draft_expense_not_in_statistics(client: TestClient) -> None:
    project_id = _project(client)
    _budget(client, project_id)
    subject = _subject(client, project_id)
    _expense(client, project_id, subject["id"], amount="10000.00")
    summary = client.get(f"{_cost(project_id)}/summary").json()["data"]
    assert summary["confirmed_expense_total"] == "0.00"
    assert summary["unconfirmed_expense_total"] == "10000.00"
    assert summary["remaining_budget"] == "1000000.00"
    assert summary["execution_rate"] == "0.00"


# 10. 已确认支出计入预算执行统计
def test_confirmed_expense_counted(client: TestClient) -> None:
    project_id = _project(client)
    _budget(client, project_id)
    subject = _subject(client, project_id)
    expense = _expense(client, project_id, subject["id"], amount="10000.00")
    confirmed = _confirm(client, project_id, expense["id"])
    assert confirmed["status"] == "confirmed"
    assert confirmed["confirmed_at"] is not None

    summary = client.get(f"{_cost(project_id)}/summary").json()["data"]
    assert summary["confirmed_expense_total"] == "10000.00"
    assert summary["unconfirmed_expense_total"] == "0.00"
    assert summary["remaining_budget"] == "990000.00"

    again = client.post(f"{_cost(project_id)}/expenses/{expense['id']}/confirm")
    assert again.status_code == 422


# 11. 已确认支出不能普通修改金额
def test_confirmed_expense_cannot_be_edited_normally(client: TestClient) -> None:
    project_id = _project(client)
    subject = _subject(client, project_id)
    expense = _expense(client, project_id, subject["id"], amount="10000.00")
    _confirm(client, project_id, expense["id"])

    response = client.patch(
        f"{_cost(project_id)}/expenses/{expense['id']}", json={"amount": "9000.00"},
    )
    assert response.status_code == 422
    assert "更正" in response.json()["error"]["message"]

    detail = client.get(f"{_cost(project_id)}/expenses/{expense['id']}").json()["data"]
    assert detail["amount"] == "10000.00"

    delete = client.delete(f"{_cost(project_id)}/expenses/{expense['id']}")
    assert delete.status_code == 422


# 12. 支出更正保留历史
def test_expense_correction_keeps_history(client: TestClient) -> None:
    project_id = _project(client)
    _budget(client, project_id)
    subject = _subject(client, project_id)
    expense = _expense(client, project_id, subject["id"], amount="10000.00")
    _confirm(client, project_id, expense["id"])

    response = client.post(
        f"{_cost(project_id)}/expenses/{expense['id']}/corrections",
        json={"corrected_amount": "8500.00", "reason": "重复计量冲减"},
    )
    assert response.status_code == 200, response.json()
    data = response.json()["data"]
    assert data["amount"] == "8500.00"
    assert len(data["corrections"]) == 1
    correction = data["corrections"][0]
    assert correction["before_amount"] == "10000.00"
    assert correction["corrected_amount"] == "8500.00"
    assert correction["reason"] == "重复计量冲减"

    summary = client.get(f"{_cost(project_id)}/summary").json()["data"]
    assert summary["confirmed_expense_total"] == "8500.00"

    same = client.post(
        f"{_cost(project_id)}/expenses/{expense['id']}/corrections",
        json={"corrected_amount": "8500.00", "reason": "重复提交"},
    )
    assert same.status_code == 422


# 13. 预算执行率计算
def test_execution_rate_calculation(client: TestClient) -> None:
    project_id = _project(client)
    _budget(client, project_id, total_amount="1000.00")
    subject = _subject(client, project_id)
    first = _expense(client, project_id, subject["id"], amount="333.33")
    second = _expense(client, project_id, subject["id"], amount="200.00")
    _confirm(client, project_id, first["id"])
    _confirm(client, project_id, second["id"])
    summary = client.get(f"{_cost(project_id)}/summary").json()["data"]
    assert summary["confirmed_expense_total"] == "533.33"
    assert summary["remaining_budget"] == "466.67"
    assert summary["execution_rate"] == "53.33"


# 14. 零预算除零保护
def test_zero_budget_no_division_error(client: TestClient) -> None:
    project_id = _project(client)
    subject = _subject(client, project_id)
    summary = client.get(f"{_cost(project_id)}/summary").json()["data"]
    assert summary["execution_rate"] == "0.00"
    assert summary["budget_total"] == "0.00"

    expense = _expense(client, project_id, subject["id"], amount="500.00")
    _confirm(client, project_id, expense["id"])
    summary = client.get(f"{_cost(project_id)}/summary").json()["data"]
    assert summary["execution_rate"] == "0.00"
    assert summary["remaining_budget"] == "-500.00"
    alerts = client.get(f"{_cost(project_id)}/alerts").json()["data"]["alerts"]
    assert [item["kind"] for item in alerts] == ["budget_missing"]

    zero_budget = _budget(client, project_id, total_amount="0.00")
    assert zero_budget["total_amount"] == "0.00"
    summary = client.get(f"{_cost(project_id)}/summary").json()["data"]
    assert summary["execution_rate"] == "0.00"


# 15. 按科目统计
def test_analysis_by_subject(client: TestClient) -> None:
    project_id = _project(client)
    material = _subject(
        client, project_id, code="02", name="材料费", subject_type="material",
        budget_amount="20000.00",
    )
    labor = _subject(
        client, project_id, code="01", name="人工费", budget_amount="5000.00",
    )
    confirmed = _expense(client, project_id, material["id"], amount="15000.00")
    _confirm(client, project_id, confirmed["id"])
    draft = _expense(client, project_id, material["id"], amount="2000.00")
    over = _expense(client, project_id, labor["id"], amount="6000.00")
    _confirm(client, project_id, over["id"])

    analysis = client.get(f"{_cost(project_id)}/analysis").json()["data"]
    by_code = {row["subject_code"]: row for row in analysis["by_subject"]}
    assert by_code["02"]["confirmed_amount"] == "15000.00"
    assert by_code["02"]["draft_amount"] == "2000.00"
    assert by_code["02"]["budget_amount"] == "20000.00"
    assert by_code["02"]["variance"] == "5000.00"
    assert by_code["02"]["over_budget"] is False
    assert by_code["01"]["confirmed_amount"] == "6000.00"
    assert by_code["01"]["over_budget"] is True
    assert draft["status"] == "draft"
    assert analysis["subject_budget_total"] == "25000.00"


# 16. 按合同统计
def test_analysis_by_contract(client: TestClient) -> None:
    project_id = _project(client)
    subject = _subject(client, project_id)
    contract = _contract(client, project_id, original_amount="10000.00")
    expense = _expense(
        client, project_id, subject["id"], amount="12000.00", contract_id=contract["id"],
    )
    _confirm(client, project_id, expense["id"])

    analysis = client.get(f"{_cost(project_id)}/analysis").json()["data"]
    row = analysis["by_contract"][0]
    assert row["contract_id"] == contract["id"]
    assert row["current_amount"] == "10000.00"
    assert row["confirmed_amount"] == "12000.00"
    assert row["remaining_amount"] == "-2000.00"
    assert row["over_contract"] is True
    assert analysis["contract_current_total"] == "10000.00"
    # 合同金额不等于实际支出
    assert analysis["confirmed_expense_total"] == "12000.00"


# 17. 按月份统计
def test_analysis_by_month(client: TestClient) -> None:
    project_id = _project(client)
    subject = _subject(client, project_id)
    jan = _expense(client, project_id, subject["id"], amount="1000.00", spent_on="2026-01-05")
    feb = _expense(client, project_id, subject["id"], amount="2500.50", spent_on="2026-02-20")
    feb_draft = _expense(
        client, project_id, subject["id"], amount="400.00", spent_on="2026-02-25",
    )
    _confirm(client, project_id, jan["id"])
    _confirm(client, project_id, feb["id"])

    analysis = client.get(f"{_cost(project_id)}/analysis").json()["data"]
    assert analysis["by_month"] == [
        {"month": "2026-01", "confirmed_amount": "1000.00", "draft_amount": "0.00"},
        {"month": "2026-02", "confirmed_amount": "2500.50", "draft_amount": "400.00"},
    ]
    assert feb_draft["status"] == "draft"


# 18. 接近预算预警
def test_near_budget_alert(client: TestClient) -> None:
    project_id = _project(client)
    _budget(client, project_id, total_amount="10000.00")
    subject = _subject(client, project_id, budget_amount="20000.00")
    expense = _expense(client, project_id, subject["id"], amount="8000.00")
    _confirm(client, project_id, expense["id"])

    report = client.get(f"{_cost(project_id)}/alerts").json()["data"]
    assert [item["kind"] for item in report["alerts"]] == ["near_budget"]
    assert report["alerts"][0]["level"] == "warning"
    assert report["alerts"][0]["execution_rate"] == "80.00"


# 19. 超预算预警
def test_over_budget_alert(client: TestClient) -> None:
    project_id = _project(client)
    _budget(client, project_id, total_amount="10000.00")
    subject = _subject(client, project_id, budget_amount="20000.00")
    expense = _expense(client, project_id, subject["id"], amount="10500.00")
    _confirm(client, project_id, expense["id"])

    report = client.get(f"{_cost(project_id)}/alerts").json()["data"]
    kinds = [item["kind"] for item in report["alerts"]]
    assert kinds == ["over_budget"]
    assert report["alerts"][0]["level"] == "danger"

    low = client.get(f"{_cost(project_id)}/summary").json()["data"]
    assert low["execution_rate"] == "105.00"


def test_subject_over_budget_alert(client: TestClient) -> None:
    project_id = _project(client)
    _budget(client, project_id, total_amount="1000000.00")
    subject = _subject(client, project_id, budget_amount="500.00")
    expense = _expense(client, project_id, subject["id"], amount="600.00")
    _confirm(client, project_id, expense["id"])
    report = client.get(f"{_cost(project_id)}/alerts").json()["data"]
    assert [item["kind"] for item in report["alerts"]] == ["subject_over_budget"]
    assert report["alerts"][0]["target_id"] == subject["id"]


def test_subject_without_budget_not_flagged(client: TestClient) -> None:
    project_id = _project(client)
    _budget(client, project_id, total_amount="1000000.00")
    subject = _subject(client, project_id)  # 未编制科目预算
    expense = _expense(client, project_id, subject["id"], amount="600.00")
    _confirm(client, project_id, expense["id"])
    assert client.get(f"{_cost(project_id)}/alerts").json()["data"]["alerts"] == []
    analysis = client.get(f"{_cost(project_id)}/analysis").json()["data"]
    assert analysis["by_subject"][0]["over_budget"] is False


# 20. 合同超支预警
def test_contract_overrun_alert(client: TestClient) -> None:
    project_id = _project(client)
    _budget(client, project_id, total_amount="1000000.00")
    subject = _subject(client, project_id, budget_amount="20000.00")
    contract = _contract(client, project_id, original_amount="5000.00")
    expense = _expense(
        client, project_id, subject["id"], amount="6000.00", contract_id=contract["id"],
    )
    _confirm(client, project_id, expense["id"])
    report = client.get(f"{_cost(project_id)}/alerts").json()["data"]
    assert [item["kind"] for item in report["alerts"]] == ["contract_overrun"]
    assert report["alerts"][0]["target_id"] == contract["id"]

    # 未确认变更不计入，因此仍超支；确认变更后预警解除
    change = client.post(
        f"{_cost(project_id)}/contracts/{contract['id']}/changes",
        json={"amount": "2000.00", "changed_on": "2026-03-01", "confirmed": False},
    )
    assert change.status_code == 201
    assert [
        item["kind"]
        for item in client.get(f"{_cost(project_id)}/alerts").json()["data"]["alerts"]
    ] == ["contract_overrun"]


# 21. 不存在项目、预算、科目、合同和支出的错误处理
def test_not_found_handling(client: TestClient) -> None:
    project_id = _project(client)
    missing_project = "does-not-exist"
    assert client.get(f"{_cost(missing_project)}/budgets").status_code == 404
    assert client.get(f"{_cost(missing_project)}/summary").status_code == 404
    assert client.get(f"{_cost(missing_project)}/alerts").status_code == 404

    missing = "00000000000000000000000000000000"
    assert client.get(f"{_cost(project_id)}/budgets/{missing}").status_code == 404
    assert client.patch(
        f"{_cost(project_id)}/budgets/{missing}", json={"name": "x"},
    ).status_code == 404
    assert client.get(f"{_cost(project_id)}/subjects/{missing}").status_code == 404
    assert client.get(f"{_cost(project_id)}/contracts/{missing}").status_code == 404
    assert client.get(f"{_cost(project_id)}/expenses/{missing}").status_code == 404
    assert client.post(f"{_cost(project_id)}/expenses/{missing}/confirm").status_code == 404
    assert client.delete(f"{_cost(project_id)}/expenses/{missing}").status_code == 404

    orphan_parent = client.post(
        f"{_cost(project_id)}/subjects",
        json={"code": "99", "name": "孤立", "subject_type": "other", "parent_id": missing},
    )
    assert orphan_parent.status_code == 404

    contract = _contract(client, project_id)
    unknown_subject = client.post(
        f"{_cost(project_id)}/expenses",
        json={
            "subject_id": missing,
            "name": "无科目支出",
            "amount": "1.00",
            "spent_on": "2026-01-01",
        },
    )
    assert unknown_subject.status_code == 404
    unknown_contract = client.post(
        f"{_cost(project_id)}/expenses",
        json={
            "subject_id": _subject(client, project_id)["id"],
            "contract_id": missing,
            "name": "无合同支出",
            "amount": "1.00",
            "spent_on": "2026-01-01",
        },
    )
    assert unknown_contract.status_code == 404
    assert client.get(
        f"{_cost(project_id)}/contracts/{missing}/changes",
    ).status_code == 404
    assert client.post(
        f"{_cost(project_id)}/contracts/{contract['id']}/changes",
        json={"amount": "1.00", "changed_on": "2026-01-01"},
    ).status_code == 201


# 22. 不同应用实例之间数据隔离
def test_app_instances_isolated(client: TestClient) -> None:
    # 不进入 lifespan：TestClient 退出会 dispose 共享 engine，影响后续 readiness 探针
    first = create_app()
    second = create_app()
    assert first.state.cost_repository is not second.state.cost_repository

    first_repo: InMemoryCostRepository = first.state.cost_repository
    second_repo: InMemoryCostRepository = second.state.cost_repository
    first_repo.seed_default_subjects("p")
    assert second_repo.list_subjects("p") == []
    assert len(first_repo.list_subjects("p")) == 8
    assert first_repo.seed_default_subjects("p") == []

    repo_a = InMemoryCostRepository()
    repo_b = InMemoryCostRepository()
    repo_a.seed_default_subjects("p")
    assert repo_b.list_subjects("p") == []


# 23. 金额精度和边界值
def test_amount_precision_and_bounds(client: TestClient) -> None:
    project_id = _project(client)
    subject = _subject(client, project_id)
    amounts = ["0.01", "0.02", "0.10", "0.20"]
    ids = []
    for index, amount in enumerate(amounts):
        expense = _expense(
            client, project_id, subject["id"], amount=amount, spent_on=f"2026-01-0{index + 1}",
        )
        assert Decimal(expense["amount"]) == Decimal(amount)
        ids.append(_confirm(client, project_id, expense["id"])["id"])
    assert len(ids) == 4

    # 0.01 + 0.02 + 0.10 + 0.20 必须精确等于 0.33（浮点会得到 0.33000000000000002）
    summary = client.get(f"{_cost(project_id)}/summary").json()["data"]
    assert summary["confirmed_expense_total"] == "0.33"

    # 超过两位小数的金额按四舍五入保留两位
    rounded = _expense(client, project_id, subject["id"], amount="1.005")
    assert rounded["amount"] == "1.01"
    _confirm(client, project_id, rounded["id"])
    summary = client.get(f"{_cost(project_id)}/summary").json()["data"]
    assert summary["confirmed_expense_total"] == "1.34"

    zero = client.post(
        f"{_cost(project_id)}/expenses",
        json={
            "subject_id": subject["id"],
            "name": "零金额",
            "amount": "0.00",
            "spent_on": "2026-01-01",
        },
    )
    assert zero.status_code == 422
    negative = client.post(
        f"{_cost(project_id)}/expenses",
        json={
            "subject_id": subject["id"],
            "name": "负金额",
            "amount": "-1.00",
            "spent_on": "2026-01-01",
        },
    )
    assert negative.status_code == 422


def test_contract_change_rejects_zero_and_negative_result(client: TestClient) -> None:
    project_id = _project(client)
    contract = _contract(client, project_id, original_amount="100.00")
    zero = client.post(
        f"{_cost(project_id)}/contracts/{contract['id']}/changes",
        json={"amount": "0.00", "changed_on": "2026-01-01"},
    )
    assert zero.status_code == 422
    too_much = client.post(
        f"{_cost(project_id)}/contracts/{contract['id']}/changes",
        json={"amount": "-150.00", "changed_on": "2026-01-01"},
    )
    assert too_much.status_code == 422
    detail = client.get(f"{_cost(project_id)}/contracts/{contract['id']}").json()["data"]
    assert detail["current_amount"] == "100.00"


# 24. 取消支出后统计正确变化
def test_cancel_expense_updates_statistics(client: TestClient) -> None:
    project_id = _project(client)
    _budget(client, project_id, total_amount="1000.00")
    subject = _subject(client, project_id)
    expense = _expense(client, project_id, subject["id"], amount="300.00")
    _confirm(client, project_id, expense["id"])
    before = client.get(f"{_cost(project_id)}/summary").json()["data"]
    assert before["confirmed_expense_total"] == "300.00"

    cancelled = client.post(f"{_cost(project_id)}/expenses/{expense['id']}/cancel")
    assert cancelled.status_code == 200, cancelled.json()
    assert cancelled.json()["data"]["status"] == "cancelled"
    assert client.post(
        f"{_cost(project_id)}/expenses/{expense['id']}/cancel",
    ).status_code == 422
    assert client.post(
        f"{_cost(project_id)}/expenses/{expense['id']}/confirm",
    ).status_code == 422

    after = client.get(f"{_cost(project_id)}/summary").json()["data"]
    assert after["confirmed_expense_total"] == "0.00"
    assert after["unconfirmed_expense_total"] == "0.00"
    assert after["remaining_budget"] == "1000.00"
    assert after["execution_rate"] == "0.00"
    analysis = client.get(f"{_cost(project_id)}/analysis").json()["data"]
    assert analysis["by_subject"][0]["confirmed_amount"] == "0.00"
    assert analysis["by_month"] == []


def test_expense_requires_active_subject(client: TestClient) -> None:
    project_id = _project(client)
    subject = _subject(client, project_id)
    client.patch(f"{_cost(project_id)}/subjects/{subject['id']}", json={"is_active": False})
    response = client.post(
        f"{_cost(project_id)}/expenses",
        json={
            "subject_id": subject["id"],
            "name": "停用科目支出",
            "amount": "1.00",
            "spent_on": "2026-01-01",
        },
    )
    assert response.status_code == 422


def test_repository_seed_returns_subjects() -> None:
    repo = InMemoryCostRepository()
    created = repo.seed_default_subjects("p1")
    assert len(created) == 8
    assert repo.create_subject(
        "p1", SubjectInput(code="09", name="税金", subject_type="other"),
    ).code == "09"
    assert [node.code for node in repo.subject_tree("p1")][:2] == ["01", "02"]


@pytest.mark.parametrize("status_value", ["draft", "approved", "closed"])
def test_budget_status_filter(client: TestClient, status_value: str) -> None:
    project_id = _project(client)
    for index, status in enumerate(["draft", "approved", "closed"]):
        _budget(
            client,
            project_id,
            code=f"BUD-{index}",
            status=status,
            compiled_on=f"2026-0{index + 1}-01",
        )
    filtered = client.get(
        f"{_cost(project_id)}/budgets", params={"status": status_value},
    ).json()["data"]
    assert [item["status"] for item in filtered] == [status_value]


def test_project_isolation_between_projects(client: TestClient) -> None:
    first = _project(client)
    second = _project(client)
    _budget(client, first)
    _subject(client, first)
    assert client.get(f"{_cost(second)}/budgets").json()["data"] == []
    assert client.get(f"{_cost(second)}/subjects").json()["data"] == []
    assert client.get(f"{_cost(second)}/summary").json()["data"]["budget_total"] == "0.00"


def test_expense_spent_on_date_type(client: TestClient) -> None:
    project_id = _project(client)
    subject = _subject(client, project_id)
    expense = _expense(client, project_id, subject["id"], spent_on="2026-06-30")
    assert expense["spent_on"] == date(2026, 6, 30).isoformat()
