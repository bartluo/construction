"""P1-COST-001-FIX-01 回归测试：预算币种一致性、科目树层级重算、自动支出编号。"""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.modules.cost import InMemoryCostRepository, SubjectInput

BASE = "/api/v1/projects"


def _project(client: TestClient, code: str | None = None) -> str:
    from uuid import uuid4

    payload = {"code": code or f"FX-{uuid4().hex[:10]}", "name": "修复回归项目"}
    response = client.post(BASE, json=payload)
    assert response.status_code == 201, response.json()
    return response.json()["data"]["id"]


def _cost(project_id: str) -> str:
    return f"{BASE}/{project_id}/cost"


def _create_budget(
    client: TestClient,
    project_id: str,
    code: str,
    currency: str | None = None,
    total: str = "1000.00",
):
    body: dict[str, object] = {
        "name": f"预算 {code}",
        "code": code,
        "total_amount": total,
        "compiled_on": "2026-01-01",
    }
    if currency is not None:
        body["currency"] = currency
    return client.post(f"{_cost(project_id)}/budgets", json=body)


def _subject(
    client: TestClient,
    project_id: str,
    code: str,
    name: str,
    parent_id: str | None = None,
) -> dict:
    body: dict[str, object] = {"code": code, "name": name, "subject_type": "labor"}
    if parent_id is not None:
        body["parent_id"] = parent_id
    response = client.post(f"{_cost(project_id)}/subjects", json=body)
    assert response.status_code == 201, response.json()
    return response.json()["data"]


def _move_subject(client: TestClient, project_id: str, subject_id: str, parent_id: str | None):
    return client.patch(
        f"{_cost(project_id)}/subjects/{subject_id}",
        json={"parent_id": parent_id},
    )


def _levels(client: TestClient, project_id: str) -> dict[str, int]:
    response = client.get(f"{_cost(project_id)}/subjects")
    assert response.status_code == 200, response.json()
    return {item["code"]: item["level"] for item in response.json()["data"]}


# ---------- 一、多币种预算汇总 ----------


def test_same_currency_budget_created(client: TestClient) -> None:
    project_id = _project(client)
    first = _create_budget(client, project_id, "BC-1", currency="USD")
    second = _create_budget(client, project_id, "BC-2", currency="USD")
    assert first.status_code == 201, first.json()
    assert second.status_code == 201, second.json()
    assert second.json()["data"]["currency"] == "USD"


def test_different_currency_budget_rejected(client: TestClient) -> None:
    project_id = _project(client)
    assert _create_budget(client, project_id, "BC-1", currency="USD").status_code == 201
    conflict = _create_budget(client, project_id, "BC-2", currency="CNY")
    assert conflict.status_code == 422, conflict.json()
    body = conflict.json()
    assert body["error"]["code"] == "BUSINESS_RULE_VIOLATED"
    assert "USD" in body["error"]["message"]
    assert body["error"]["details"][0]["field"] == "currency"
    # 冲突时不得落库
    listed = client.get(f"{_cost(project_id)}/budgets").json()["data"]
    assert [item["code"] for item in listed] == ["BC-1"]


def test_update_budget_currency_conflict(client: TestClient) -> None:
    project_id = _project(client)
    first = _create_budget(client, project_id, "BC-1", currency="CNY").json()["data"]
    _create_budget(client, project_id, "BC-2", currency="CNY")
    response = client.patch(
        f"{_cost(project_id)}/budgets/{first['id']}",
        json={"currency": "EUR"},
    )
    assert response.status_code == 422, response.json()
    # 失败后原币种保持不变
    detail = client.get(f"{_cost(project_id)}/budgets/{first['id']}").json()["data"]
    assert detail["currency"] == "CNY"


def test_single_budget_currency_change_allowed(client: TestClient) -> None:
    project_id = _project(client)
    only = _create_budget(client, project_id, "BC-1", currency="CNY").json()["data"]
    response = client.patch(
        f"{_cost(project_id)}/budgets/{only['id']}",
        json={"currency": "EUR"},
    )
    assert response.status_code == 200, response.json()
    assert response.json()["data"]["currency"] == "EUR"
    assert client.get(f"{_cost(project_id)}/summary").json()["data"]["currency"] == "EUR"


def test_any_currency_allowed_without_budget(client: TestClient) -> None:
    project_id = _project(client)
    response = _create_budget(client, project_id, "BC-1", currency="JPY")
    assert response.status_code == 201, response.json()
    assert response.json()["data"]["currency"] == "JPY"


def test_summary_currency_matches_budget(client: TestClient) -> None:
    project_id = _project(client)
    _create_budget(client, project_id, "BC-1", currency="HKD", total="100.00")
    _create_budget(client, project_id, "BC-2", currency="HKD", total="200.00")
    summary = client.get(f"{_cost(project_id)}/summary").json()["data"]
    assert summary["currency"] == "HKD"
    assert summary["budget_total"] == "300.00"
    assert summary["currency_rule"]
    analysis = client.get(f"{_cost(project_id)}/analysis").json()["data"]
    assert analysis["currency"] == "HKD"


def test_summary_default_currency_without_budget(client: TestClient) -> None:
    project_id = _project(client)
    summary = client.get(f"{_cost(project_id)}/summary").json()["data"]
    assert summary["currency"] == "CNY"
    assert summary["budget_count"] == 0


# ---------- 二、科目树层级重算 ----------


def test_three_level_subtree_move(client: TestClient) -> None:
    project_id = _project(client)
    root_a = _subject(client, project_id, "1", "一级A")
    mid = _subject(client, project_id, "1.1", "二级", root_a["id"])
    leaf = _subject(client, project_id, "1.1.1", "三级", mid["id"])
    deep = _subject(client, project_id, "1.1.1.1", "四级", leaf["id"])
    root_b = _subject(client, project_id, "2", "一级B")

    response = _move_subject(client, project_id, root_a["id"], root_b["id"])
    assert response.status_code == 200, response.json()
    assert response.json()["data"]["level"] == 2
    assert _levels(client, project_id) == {
        "1": 2,
        "1.1": 3,
        "1.1.1": 4,
        "1.1.1.1": 5,
        "2": 1,
    }
    assert deep["level"] == 4


def test_subtree_move_to_root_recomputes_descendants(client: TestClient) -> None:
    project_id = _project(client)
    root = _subject(client, project_id, "1", "一级")
    mid = _subject(client, project_id, "1.1", "二级", root["id"])
    leaf = _subject(client, project_id, "1.1.1", "三级", mid["id"])
    deep = _subject(client, project_id, "1.1.1.1", "四级", leaf["id"])

    response = _move_subject(client, project_id, mid["id"], None)
    assert response.status_code == 200, response.json()
    assert response.json()["data"]["level"] == 1
    assert _levels(client, project_id) == {"1": 1, "1.1": 1, "1.1.1": 2, "1.1.1.1": 3}
    assert deep["level"] == 4


def test_cycle_still_rejected_after_fix(client: TestClient) -> None:
    project_id = _project(client)
    root = _subject(client, project_id, "1", "一级")
    child = _subject(client, project_id, "1.1", "二级", root["id"])
    grandchild = _subject(client, project_id, "1.1.1", "三级", child["id"])

    self_parent = _move_subject(client, project_id, root["id"], root["id"])
    assert self_parent.status_code == 422, self_parent.json()
    cycle = _move_subject(client, project_id, root["id"], grandchild["id"])
    assert cycle.status_code == 422, cycle.json()
    assert "循环" in cycle.json()["error"]["message"]


def test_failed_move_keeps_tree_unchanged(client: TestClient) -> None:
    project_id = _project(client)
    root = _subject(client, project_id, "1", "一级")
    child = _subject(client, project_id, "1.1", "二级", root["id"])
    grandchild = _subject(client, project_id, "1.1.1", "三级", child["id"])
    before = _levels(client, project_id)

    assert _move_subject(client, project_id, root["id"], grandchild["id"]).status_code == 422
    assert _move_subject(client, project_id, root["id"], "no-such-parent").status_code == 404
    assert _levels(client, project_id) == before

    tree = client.get(f"{_cost(project_id)}/subjects?tree=true").json()["data"]
    assert [node["code"] for node in tree] == ["1"]
    assert [node["code"] for node in tree[0]["children"]] == ["1.1"]
    assert [node["code"] for node in tree[0]["children"][0]["children"]] == ["1.1.1"]


# ---------- 三、自动支出编号 ----------


def _repo_with_subject() -> tuple[InMemoryCostRepository, str]:
    repo = InMemoryCostRepository()
    subject = repo.create_subject(
        "p1",
        SubjectInput(code="01", name="人工费", subject_type="labor"),
    )
    return repo, subject.id


def _make(repo: InMemoryCostRepository, subject_id: str, spent_on: str = "2026-03-01"):
    from app.modules.cost import ExpenseInput

    return repo.create_expense(
        "p1",
        ExpenseInput(subject_id=subject_id, name="支出", amount="1.00", spent_on=spent_on),  # type: ignore[arg-type]
    )


def test_expense_code_sequential(client: TestClient) -> None:
    project_id = _project(client)
    subject = _subject(client, project_id, "01", "人工费")
    codes = [
        client.post(
            f"{_cost(project_id)}/expenses",
            json={
                "subject_id": subject["id"],
                "name": "支出",
                "amount": "1.00",
                "spent_on": "2026-03-01",
            },
        ).json()["data"]["code"]
        for _ in range(3)
    ]
    assert codes == ["EXP-20260301-001", "EXP-20260301-002", "EXP-20260301-003"]


def test_expense_code_after_deleting_first(client: TestClient) -> None:
    project_id = _project(client)
    subject = _subject(client, project_id, "01", "人工费")
    first = client.post(
        f"{_cost(project_id)}/expenses",
        json={"subject_id": subject["id"], "name": "a", "amount": "1.00", "spent_on": "2026-03-02"},
    ).json()["data"]
    second = client.post(
        f"{_cost(project_id)}/expenses",
        json={"subject_id": subject["id"], "name": "b", "amount": "1.00", "spent_on": "2026-03-02"},
    ).json()["data"]
    assert client.delete(f"{_cost(project_id)}/expenses/{first['id']}").status_code == 200
    third = client.post(
        f"{_cost(project_id)}/expenses",
        json={"subject_id": subject["id"], "name": "c", "amount": "1.00", "spent_on": "2026-03-02"},
    ).json()["data"]
    assert third["code"] == "EXP-20260302-003"
    assert third["code"] != second["code"]


def test_expense_code_after_deleting_middle(client: TestClient) -> None:
    project_id = _project(client)
    subject = _subject(client, project_id, "01", "人工费")
    created = [
        client.post(
            f"{_cost(project_id)}/expenses",
            json={
                "subject_id": subject["id"],
                "name": str(i),
                "amount": "1.00",
                "spent_on": "2026-03-03",
            },
        ).json()["data"]
        for i in range(3)
    ]
    assert client.delete(f"{_cost(project_id)}/expenses/{created[1]['id']}").status_code == 200
    next_one = client.post(
        f"{_cost(project_id)}/expenses",
        json={"subject_id": subject["id"], "name": "n", "amount": "1.00", "spent_on": "2026-03-03"},
    ).json()["data"]
    assert next_one["code"] == "EXP-20260303-004"
    listed = client.get(f"{_cost(project_id)}/expenses").json()["data"]
    codes = [item["code"] for item in listed]
    assert sorted(codes) == ["EXP-20260303-001", "EXP-20260303-003", "EXP-20260303-004"]


def test_expense_code_isolated_by_date(client: TestClient) -> None:
    project_id = _project(client)
    subject = _subject(client, project_id, "01", "人工费")
    first = client.post(
        f"{_cost(project_id)}/expenses",
        json={"subject_id": subject["id"], "name": "a", "amount": "1.00", "spent_on": "2026-03-04"},
    ).json()["data"]
    second = client.post(
        f"{_cost(project_id)}/expenses",
        json={"subject_id": subject["id"], "name": "b", "amount": "1.00", "spent_on": "2026-03-05"},
    ).json()["data"]
    assert first["code"] == "EXP-20260304-001"
    assert second["code"] == "EXP-20260305-001"


def test_expense_code_increments_from_largest(client: TestClient) -> None:
    project_id = _project(client)
    subject = _subject(client, project_id, "01", "人工费")
    manual = client.post(
        f"{_cost(project_id)}/expenses",
        json={
            "code": "EXP-20260306-007",
            "subject_id": subject["id"],
            "name": "手工编号",
            "amount": "1.00",
            "spent_on": "2026-03-06",
        },
    ).json()["data"]
    assert manual["code"] == "EXP-20260306-007"
    auto = client.post(
        f"{_cost(project_id)}/expenses",
        json={
            "subject_id": subject["id"],
            "name": "自动",
            "amount": "1.00",
            "spent_on": "2026-03-06",
        },
    ).json()["data"]
    assert auto["code"] == "EXP-20260306-008"


def test_expense_code_no_duplicates_in_repository() -> None:
    repo, subject_id = _repo_with_subject()
    created = [_make(repo, subject_id) for _ in range(20)]
    assert len({item.code for item in created}) == 20
    assert created[-1].code == "EXP-20260301-020"
    repo.delete_expense("p1", created[0].id)
    assert _make(repo, subject_id).code == "EXP-20260301-021"
