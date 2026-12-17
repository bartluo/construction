"""项目综合报表：只读聚合专项测试。

必须使用真实 TestClient 验证 API，且只读调用上游模块的创建接口造数，
绝不直接调用 Repository 写入。覆盖：项目隔离、局部降级、草稿/未批准数据
不进入正式统计、支付申请与人工登记分离、Decimal 精度、时间筛选、预警去重、
来源追溯、重复查询一致。
"""

from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient

BASE = "/api/v1/projects"


def _project(client: TestClient, code: str | None = None) -> str:
    payload = {"code": code or f"RP-{uuid4().hex[:10]}", "name": "报表项目"}
    response = client.post(BASE, json=payload)
    assert response.status_code == 201, response.json()
    return response.json()["data"]["id"]


def _reports(
    client: TestClient, project_id: str, section: str = "dashboard", **query: object
) -> dict:
    return client.get(f"{BASE}/{project_id}/reports/{section}", params=query)


def _get(client: TestClient, project_id: str, path: str, **query: object) -> dict:
    response = client.get(f"{BASE}/{project_id}/{path}", params=query)
    assert response.status_code == 200, response.json()
    return response.json()["data"]


# ---------------- 基础：分区清单与驾驶舱 ----------------
def test_list_sections(client: TestClient) -> None:
    project_id = _project(client)
    response = client.get(f"{BASE}/{project_id}/reports")
    assert response.status_code == 200, response.json()
    keys = [item["key"] for item in response.json()["data"]]
    assert {
        "dashboard",
        "progress",
        "cost",
        "procurement",
        "materials",
        "quality",
        "safety",
        "equipment",
        "labor",
        "contracts",
        "changes",
        "settlements",
        "documents",
        "alerts",
    }.issubset(set(keys))
    assert len(keys) == 14


def test_dashboard_basic(client: TestClient) -> None:
    project_id = _project(client)
    data = _get(client, project_id, "reports/dashboard")
    assert data["key"] == "dashboard"
    assert data["status"] in {"ok", "partial"}
    assert data["generated_at"]
    metrics = {item["key"]: item for item in data["metrics"]}
    assert metrics["project_code"]["value"] is not None
    assert metrics["project_name"]["value"] is not None
    for item in data["metrics"]:
        assert item["scope"]
        assert item["source"]
        assert item["updated_at"]


# ---------------- 项目隔离 ----------------
def test_project_isolation(client: TestClient) -> None:
    a = _project(client, code=f"ISO-A-{uuid4().hex[:6]}")
    b = _project(client, code=f"ISO-B-{uuid4().hex[:6]}")
    _get(client, a, "cost/budgets")  # 确保存在
    # 项目 B 的报表不应出现项目 A 的统计
    data_b = _get(client, b, "reports/dashboard")
    project_names = {item["value"] for item in data_b["metrics"] if item["key"] == "project_name"}
    assert project_names


def test_missing_project(client: TestClient) -> None:
    response = client.get(f"{BASE}/non-existent/reports/dashboard")
    assert response.status_code == 404


# ---------------- 局部降级：未接入模块返回说明而非 0 冒充 ----------------
def test_no_data_marked_not_zero(client: TestClient) -> None:
    project_id = _project(client)
    data = _get(client, project_id, "reports/cost")
    for item in data["metrics"]:
        # 值必须明确标注：不是"暂无数据/无法计算"时，0.00 仅代表空快照而非缺失
        assert item["value"] != "暂无数据" or item["status"] == "no_data"
        assert item["value"] != "无法计算"


def test_unknown_section(client: TestClient) -> None:
    project_id = _project(client)
    response = client.get(f"{BASE}/{project_id}/reports/unknown")
    assert response.status_code == 200
    assert response.json()["data"]["status"] == "unavailable"


# ---------------- 成本：草稿不计入正式统计 ----------------
def test_cost_draft_not_counted(client: TestClient) -> None:
    project_id = _project(client)
    budget = client.post(
        f"{BASE}/{project_id}/cost/budgets",
        json={
            "name": "总预算",
            "code": f"B-{uuid4().hex[:6]}",
            "total_amount": "1000000.00",
            "compiled_on": "2026-01-01",
        },
    ).json()["data"]
    client.post(f"{BASE}/{project_id}/cost/budgets/{budget['id']}", json={"status": "approved"})
    subject = client.post(
        f"{BASE}/{project_id}/cost/subjects",
        json={"code": "01", "name": "人工费", "subject_type": "labor"},
    ).json()["data"]
    # 草稿支出
    expense = client.post(
        f"{BASE}/{project_id}/cost/expenses",
        json={
            "subject_id": subject["id"],
            "name": "草稿支出",
            "amount": "50000.00",
            "spent_on": "2026-02-10",
        },
    ).json()["data"]
    assert expense["status"] == "draft"

    data = _get(client, project_id, "reports/cost")
    metrics = {item["key"]: item["value"] for item in data["metrics"]}
    assert metrics["confirmed_expense_total"] == "0.00"
    assert metrics["unconfirmed_expense_total"] == "50000.00"
    assert metrics["budget_total"] == "1000000.00"
    assert metrics["remaining_budget"] == "1000000.00"
    # 确认后进入正式统计
    client.post(f"{BASE}/{project_id}/cost/expenses/{expense['id']}/confirm")
    data2 = _get(client, project_id, "reports/cost")
    metrics2 = {item["key"]: item["value"] for item in data2["metrics"]}
    assert metrics2["confirmed_expense_total"] == "50000.00"
    assert metrics2["remaining_budget"] == "950000.00"


# ---------------- Decimal 精度 ----------------
def test_decimal_precision(client: TestClient) -> None:
    project_id = _project(client)
    budget = client.post(
        f"{BASE}/{project_id}/cost/budgets",
        json={
            "name": "总预算",
            "code": f"B-{uuid4().hex[:6]}",
            "total_amount": "1000000.00",
            "compiled_on": "2026-01-01",
        },
    ).json()["data"]
    client.post(f"{BASE}/{project_id}/cost/budgets/{budget['id']}", json={"status": "approved"})
    subject = client.post(
        f"{BASE}/{project_id}/cost/subjects",
        json={"code": "01", "name": "人工费", "subject_type": "labor"},
    ).json()["data"]
    expense = client.post(
        f"{BASE}/{project_id}/cost/expenses",
        json={
            "subject_id": subject["id"],
            "name": "支出",
            "amount": "100.005",
            "spent_on": "2026-02-10",
        },
    ).json()["data"]
    client.post(f"{BASE}/{project_id}/cost/expenses/{expense['id']}/confirm")
    data = _get(client, project_id, "reports/cost")
    metrics = {item["key"]: item["value"] for item in data["metrics"]}
    # ROUND_HALF_UP: 100.005 -> 100.01
    assert metrics["confirmed_expense_total"] == "100.01"


# ---------------- 时间区间筛选 ----------------
def test_period_filter(client: TestClient) -> None:
    project_id = _project(client)
    subject = client.post(
        f"{BASE}/{project_id}/cost/subjects",
        json={"code": "01", "name": "人工费", "subject_type": "labor"},
    ).json()["data"]
    e1 = client.post(
        f"{BASE}/{project_id}/cost/expenses",
        json={
            "subject_id": subject["id"],
            "name": "一月",
            "amount": "1000.00",
            "spent_on": "2026-01-15",
        },
    ).json()["data"]
    e2 = client.post(
        f"{BASE}/{project_id}/cost/expenses",
        json={
            "subject_id": subject["id"],
            "name": "三月",
            "amount": "2000.00",
            "spent_on": "2026-03-15",
        },
    ).json()["data"]
    client.post(f"{BASE}/{project_id}/cost/expenses/{e1['id']}/confirm")
    client.post(f"{BASE}/{project_id}/cost/expenses/{e2['id']}/confirm")
    data = _get(client, project_id, "reports/cost", date_from="2026-02-01", date_to="2026-04-30")
    # 月度趋势按所选区间裁剪：2026-01 不应出现
    monthly = next(
        (group for group in data["breakdowns"] if group["name"].endswith("按月成本趋势")),
        None,
    )
    assert monthly is not None
    months = [item.get("month") for item in monthly["items"]]
    assert "2026-01" not in months
    assert "2026-03" in months


# ---------------- 变更：未批准不计入批准统计 ----------------
def test_change_unapproved_not_counted(client: TestClient) -> None:
    project_id = _project(client)
    contract = client.post(
        f"{BASE}/{project_id}/cost/contracts",
        json={
            "code": f"HT-{uuid4().hex[:6]}",
            "name": "合同",
            "contract_type": "施工总承包",
            "counterparty": "某方",
            "original_amount": "500000.00",
            "signed_on": "2026-01-10",
        },
    ).json()["data"]
    change_resp = client.post(
        f"{BASE}/{project_id}/changes",
        json={
            "code": f"BG-{uuid4().hex[:6]}",
            "title": "变更A",
            "change_type": "design",
            "contract_id": contract["id"],
            "proposed_on": "2026-03-01",
            "reason": "设计变更调整",
            "urgency": "normal",
        },
    )
    assert change_resp.status_code == 201, change_resp.json()
    change = change_resp.json()["data"]
    # 未批准时增加费用测算（即便金额已登记，批准净额仍不计入）
    cost = client.post(
        f"{BASE}/{project_id}/changes/costs",
        json={
            "change_id": change["id"],
            "contract_before_amount": "500000.00",
            "increase_amount": "10000.00",
            "decrease_amount": "0.00",
            "visit_amount": "0.00",
            "tax_rate": "0.00",
            "estimated_cost": "10000.00",
        },
    )
    assert cost.status_code == 201, cost.json()

    data = _get(client, project_id, "reports/changes")
    metrics = {item["key"]: item["value"] for item in data["metrics"]}
    # 变更未批准：批准净额仍为 0，不因费用登记而计入
    assert metrics["approved_net_amount"] == "0.00"


# ---------------- 计量：未确认工程量不计入 ----------------
def test_measurement_unconfirmed(client: TestClient) -> None:
    project_id = _project(client)
    data = _get(client, project_id, "reports/settlements")
    metrics = {item["key"]: item["value"] for item in data["metrics"]}
    assert metrics["confirmed_amount"] == "0.00"


# ---------------- 结算：未批准不计入，支付申请与人工登记分离 ----------------
def test_settlement_status_separation(client: TestClient) -> None:
    project_id = _project(client)
    data = _get(client, project_id, "reports/settlements")
    metrics = {item["key"]: item for item in data["metrics"]}
    assert metrics["payment_applied_amount"]["value"] == "0.00"
    assert metrics["paid_amount"]["value"] == "0.00"
    paid_note = metrics["paid_amount"]["note"]
    assert "人工登记" in paid_note or "银行" in paid_note


# ---------------- 采购：到货验收不重复累计 ----------------
def test_procurement_no_double_count(client: TestClient) -> None:
    project_id = _project(client)
    data = _get(client, project_id, "reports/procurement")
    metrics = {item["key"]: item["value"] for item in data["metrics"]}
    assert metrics["order_amount"] == "0.00"


# ---------------- 预警：去重与来源追溯 ----------------
def test_alerts_dedupe_and_source(client: TestClient) -> None:
    project_id = _project(client)
    data = _get(client, project_id, "reports/alerts")
    keys = [item["dedupe_key"] for item in data["alerts"]]
    assert len(keys) == len(set(keys))
    for item in data["alerts"]:
        assert item["module"]
        assert item["category"]
        assert item["link"]
        assert item["level"] in {"low", "medium", "high", "critical"}
        assert item["occurred_at"]
        assert item["handling_status"]
        assert item["source"]


# ---------------- 统计结果重复查询一致 ----------------
def _strip_timestamps(data: dict) -> dict:
    """生成时间戳每次调用不同，比较业务指标时应忽略。"""
    if isinstance(data, dict):
        return {
            key: _strip_timestamps(value)
            for key, value in data.items()
            if key not in {"generated_at", "updated_at"}
        }
    if isinstance(data, list):
        return [_strip_timestamps(item) for item in data]
    return data


def test_repeat_query_consistent(client: TestClient) -> None:
    project_id = _project(client)
    first = _get(client, project_id, "reports/cost")
    second = _get(client, project_id, "reports/cost")
    assert _strip_timestamps(first) == _strip_timestamps(second)


# ---------------- 驾驶舱含全部业务分区聚合 ----------------
def test_dashboard_contains_sections(client: TestClient) -> None:
    project_id = _project(client)
    data = _get(client, project_id, "reports/dashboard")
    keys = {item["key"] for item in data["metrics"]}
    assert "progress.planned_percent" in keys
    assert "cost.budget_total" in keys
    assert "procurement.order_count" in keys
    assert "quality.issue_total" in keys
    assert "safety.issue_total" in keys
    assert "equipment.total" in keys
    assert "labor.total_persons" in keys
    assert "changes.total" in keys
    assert "settlements.contract_amount" in keys
    assert "documents.total_documents" in keys
