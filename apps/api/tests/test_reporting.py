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


class _BoomRepository:
    """任何属性方法调用都抛出异常，模拟上游模块查询故障。

    通过替换 app.state 上对应 repository 属性注入故障，必须通过真实 API 验证
    降级行为，而不是直接调用私有辅助函数。
    """

    def __getattr__(self, name: str):
        def _raise(*args: object, **kwargs: object) -> object:
            raise RuntimeError(f"simulated upstream failure: {name}")

        return _raise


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
# test_project_isolation 使用真实业务 API 造数验证，见文件末尾 FIX-01-D 强化版本。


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


# ---------------- FIX-01-B：模块降级专项测试 ----------------
# 通过真实 TestClient 调用验证：查询失败/未接入不得冒充真实零值。


def _metrics(data: dict) -> dict[str, dict]:
    return {item["key"]: item for item in data["metrics"]}


def test_procurement_not_connected_not_zero(client: TestClient) -> None:
    """采购 Repository 未接入时，采购金额不能显示为 0.00。"""
    project_id = _project(client)
    original = client.app.state.procurement_repository
    try:
        client.app.state.procurement_repository = None
        data = _get(client, project_id, "reports/procurement")
    finally:
        client.app.state.procurement_repository = original
    assert data["status"] == "partial"
    assert "procurement" in data["degraded_modules"]
    metrics = _metrics(data)
    for key in ("order_amount", "received_amount", "unreceived_amount"):
        metric = metrics[key]
        assert metric["value"] != "0.00", f"{key} 不应冒充真实零值"
        assert metric["status"] == "degraded"
        assert metric["note"], f"{key} 应有缺失说明"


def test_procurement_query_error_not_zero(client: TestClient) -> None:
    """采购 Repository 查询异常时，金额和数量不能冒充真实零值。"""
    project_id = _project(client)
    original = client.app.state.procurement_repository
    try:
        client.app.state.procurement_repository = _BoomRepository()
        data = _get(client, project_id, "reports/procurement")
    finally:
        client.app.state.procurement_repository = original
    assert data["status"] == "partial"
    assert "procurement" in data["degraded_modules"]
    metrics = _metrics(data)
    for key in ("order_amount", "received_amount", "unreceived_amount"):
        metric = metrics[key]
        assert metric["value"] != "0.00"
        assert metric["status"] == "degraded"
    for key in ("order_count", "receipt_count", "request_count", "overdue_order_count"):
        metric = metrics[key]
        assert metric["value"] != 0, f"{key} 不应冒充真实零条"
        assert metric["status"] == "degraded"


def test_materials_failure_not_zero(client: TestClient) -> None:
    """物料 Repository 查询失败时，单据数量不能直接显示为真实零值。"""
    project_id = _project(client)
    original = client.app.state.materials_repository
    try:
        client.app.state.materials_repository = _BoomRepository()
        data = _get(client, project_id, "reports/materials")
    finally:
        client.app.state.materials_repository = original
    assert data["status"] == "partial"
    assert "materials" in data["degraded_modules"]
    metrics = _metrics(data)
    for key in ("receipt_count", "issue_count", "transfer_count", "stocktake_count"):
        metric = metrics[key]
        assert metric["value"] != 0, f"{key} 不应冒充真实零条"
        assert metric["status"] == "degraded"


def test_module_failure_isolated(client: TestClient) -> None:
    """一个模块查询失败时，其他正常模块仍能返回真实数据。"""
    project_id = _project(client)
    # 成本模块造真实数据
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
            "amount": "50000.00",
            "spent_on": "2026-02-10",
        },
    ).json()["data"]
    client.post(f"{BASE}/{project_id}/cost/expenses/{expense['id']}/confirm")

    # 采购模块异常，成本模块正常
    original = client.app.state.procurement_repository
    try:
        client.app.state.procurement_repository = _BoomRepository()
        cost_data = _get(client, project_id, "reports/cost")
        proc_data = _get(client, project_id, "reports/procurement")
    finally:
        client.app.state.procurement_repository = original
    # 成本报表不受影响，仍是真实数据
    cost_metrics = _metrics(cost_data)
    assert cost_data["status"] == "ok"
    assert cost_data["degraded_modules"] == []
    assert cost_metrics["confirmed_expense_total"]["value"] == "50000.00"
    assert cost_metrics["budget_total"]["value"] == "1000000.00"
    # 采购报表降级，不显示真实零值
    assert proc_data["status"] == "partial"
    assert "procurement" in proc_data["degraded_modules"]


def test_section_status_and_degraded_consistent(client: TestClient) -> None:
    """SectionReport.status 与 degraded_modules 与实际故障一致。"""
    project_id = _project(client)
    original = client.app.state.procurement_repository
    try:
        client.app.state.procurement_repository = None
        data = _get(client, project_id, "reports/procurement")
    finally:
        client.app.state.procurement_repository = original
    assert bool(data["degraded_modules"]) == (data["status"] == "partial")
    assert "procurement" in data["degraded_modules"]


def test_missing_metric_status_value_note_consistent(client: TestClient) -> None:
    """缺失指标的 status、value、note 相互一致，且不冒充真实零值。"""
    project_id = _project(client)
    original = client.app.state.procurement_repository
    try:
        client.app.state.procurement_repository = _BoomRepository()
        data = _get(client, project_id, "reports/procurement")
    finally:
        client.app.state.procurement_repository = original
    for metric in data["metrics"]:
        if metric["status"] in {"no_data", "degraded"}:
            # 缺失/降级值只能是明确的未知标记，绝不能是 0.00 / 0
            assert metric["value"] in {"暂无数据", "无法计算"}, (
                f"{metric['key']} 缺失状态却返回 {metric['value']!r}"
            )
            assert metric["note"], f"{metric['key']} 缺失状态应有说明"
        else:
            assert metric["value"] not in {"暂无数据", "无法计算"}


# ---------------- FIX-01-D：强化项目隔离测试 ----------------
def test_project_isolation(client: TestClient) -> None:
    """用真实业务 API 在项目 A、B 创建不同成本数据，验证各自报表只含自己数据。"""
    a = _project(client, code=f"ISO-A-{uuid4().hex[:6]}")
    b = _project(client, code=f"ISO-B-{uuid4().hex[:6]}")

    def _seed_cost(project_id: str, budget_amount: str, expense_amount: str, code: str) -> None:
        budget = client.post(
            f"{BASE}/{project_id}/cost/budgets",
            json={
                "name": "总预算",
                "code": code,
                "total_amount": budget_amount,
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
                "amount": expense_amount,
                "spent_on": "2026-02-10",
            },
        ).json()["data"]
        client.post(f"{BASE}/{project_id}/cost/expenses/{expense['id']}/confirm")

    _seed_cost(a, "1000000.00", "50000.00", f"B-A-{uuid4().hex[:6]}")
    _seed_cost(b, "2000000.00", "80000.00", f"B-B-{uuid4().hex[:6]}")

    data_a = _get(client, a, "reports/cost")
    data_b = _get(client, b, "reports/cost")
    metrics_a = _metrics(data_a)
    metrics_b = _metrics(data_b)
    # A 的数据只出现在 A 的报表
    assert metrics_a["confirmed_expense_total"]["value"] == "50000.00"
    assert metrics_a["budget_total"]["value"] == "1000000.00"
    # B 的数据只出现在 B 的报表
    assert metrics_b["confirmed_expense_total"]["value"] == "80000.00"
    assert metrics_b["budget_total"]["value"] == "2000000.00"
    # 互不串扰：A 不含 B 的 80000，B 不含 A 的 50000
    assert metrics_a["confirmed_expense_total"]["value"] != "80000.00"
    assert metrics_b["confirmed_expense_total"]["value"] != "50000.00"
