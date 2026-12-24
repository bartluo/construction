"""P1-INTEGRATION-020：劳务工资台账转人工费成本专项测试。

全部通过真实 FastAPI TestClient + InMemory Repository 业务链路验证：
- 工资状态准入（confirmed / pending_payment / paid 允许；draft / pending_confirm /
  cancelled 拒绝）；
- 成本金额使用 gross_amount 而非 net_amount，归属日期为工资月份最后一天；
- 关联项目现有人工费科目，不新建科目；无人工费科目时明确失败；
- 同一工资记录唯一转换、request_id 幂等重放与参数不一致拒绝；
- 并发相同 / 不同 request_id 均不重复创建成本支出；
- 跨项目拒绝、生成后保持 draft、成本汇总仅在确认后计入；
- 工资修正后检测 source_changed，工资原始记录不被转换修改。
"""

from __future__ import annotations

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app
from app.modules.labor_cost import month_last_day, source_fingerprint

BASE = "/api/v1/projects"
USCC_1 = "91110108MA01ABCD2K"
USCC_2 = "91310101MA1FL2XY3P"
ID_1 = "110101199001011237"
ID_2 = "110101199002021234"


@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    get_settings.cache_clear()
    with TestClient(create_app()) as test_client:
        yield test_client
    get_settings.cache_clear()


def _url(project_id: str, suffix: str = "") -> str:
    return f"{BASE}/{project_id}/labor-costs{suffix}"


def _labor(project_id: str, suffix: str = "") -> str:
    return f"{BASE}/{project_id}/labor{suffix}"


def _cost(project_id: str, suffix: str = "") -> str:
    return f"{BASE}/{project_id}/cost{suffix}"


def _data(response: Any, status_code: int = 200) -> Any:
    assert response.status_code == status_code, response.text
    return response.json()["data"]


def _error(response: Any, status_code: int) -> str:
    assert response.status_code == status_code, response.text
    return str(response.json()["error"]["message"])


def _project(client: TestClient, tag: str = "") -> str:
    token = uuid4().hex[:8]
    response = client.post(
        BASE, json={"code": f"P-LC-{token}{tag}", "name": f"工资转成本{token}"}
    )
    return str(_data(response, 201)["id"])


def _seed_subjects(client: TestClient, project_id: str) -> dict[str, str]:
    items = _data(client.post(_cost(project_id, "/subjects/seed-defaults")), 201)
    return {item["subject_type"]: item["id"] for item in items}


def _labor_subject(client: TestClient, project_id: str) -> dict[str, Any]:
    subjects = _data(client.get(_cost(project_id, "/subjects?include_inactive=false")))
    return next(item for item in subjects if item["subject_type"] == "labor")


def _company(client: TestClient, project_id: str, uscc: str = USCC_1) -> dict[str, Any]:
    return dict(
        _data(
            client.post(
                _labor(project_id, "/companies"),
                json={"name": "华建劳务公司", "credit_code": uscc, "phone": "13800138000"},
            ),
            201,
        )
    )


def _team(
    client: TestClient, project_id: str, company_id: str, name: str = "钢筋班组"
) -> dict[str, Any]:
    return dict(
        _data(
            client.post(
                _labor(project_id, "/teams"), json={"name": name, "company_id": company_id}
            ),
            201,
        )
    )


def _person(
    client: TestClient,
    project_id: str,
    *,
    name: str = "张三",
    id_number: str = ID_1,
    company_id: str | None = None,
    team_id: str | None = None,
) -> dict[str, Any]:
    return dict(
        _data(
            client.post(
                _labor(project_id, "/persons"),
                json={
                    "name": name,
                    "phone": "13812345678",
                    "id_number": id_number,
                    "company_id": company_id,
                    "team_id": team_id,
                },
            ),
            201,
        )
    )


def _wage(
    client: TestClient,
    project_id: str,
    person_id: str,
    *,
    month: str = "2026-02",
    base: str = "8000",
    overtime: str = "500",
    bonus: str = "300",
    deduction: str = "1200",
) -> dict[str, Any]:
    return dict(
        _data(
            client.post(
                _labor(project_id, "/wages"),
                json={
                    "person_id": person_id,
                    "month": month,
                    "base_amount": base,
                    "overtime_amount": overtime,
                    "bonus": bonus,
                    "deduction": deduction,
                },
            ),
            201,
        )
    )


def _advance(client: TestClient, project_id: str, wage_id: str, action: str) -> dict[str, Any]:
    return dict(_data(client.post(_labor(project_id, f"/wages/{wage_id}/{action}"), json={})))


def _to_status(
    client: TestClient, project_id: str, wage_id: str, target: str
) -> dict[str, Any]:
    steps = {
        "draft": [],
        "pending_confirm": ["submit"],
        "confirmed": ["submit", "confirm"],
        "pending_payment": ["submit", "confirm", "request_payment"],
        "paid": ["submit", "confirm", "request_payment", "pay"],
        "cancelled": ["cancel"],
    }
    wage: dict[str, Any] = {}
    for action in steps[target]:
        wage = _advance(client, project_id, wage_id, action)
    return wage


def _preview(client: TestClient, project_id: str, **params: str) -> dict[str, Any]:
    return dict(_data(client.get(_url(project_id), params=params)))


def _row(preview: dict[str, Any], wage_id: str) -> dict[str, Any]:
    return next(item for item in preview["rows"] if item["wage_id"] == wage_id)


def _convert(
    client: TestClient,
    project_id: str,
    wage_id: str,
    *,
    request_id: str | None = None,
    note: str = "",
) -> Any:
    return client.post(
        _url(project_id, "/conversions"),
        json={"wage_id": wage_id, "request_id": request_id or uuid4().hex, "note": note},
    )


def _conversions(client: TestClient, project_id: str) -> list[dict[str, Any]]:
    return list(_data(client.get(_url(project_id, "/conversions"))))


def _expenses(client: TestClient, project_id: str) -> list[dict[str, Any]]:
    return list(_data(client.get(_cost(project_id, "/expenses?limit=100"))))


def _context(client: TestClient, *, status: str = "confirmed", **wage: Any) -> dict[str, Any]:
    """构造：默认科目 + 劳务公司 + 班组 + 人员 + 指定状态工资记录。"""
    project_id = _project(client)
    _seed_subjects(client, project_id)
    company = _company(client, project_id)
    team = _team(client, project_id, company["id"])
    person = _person(
        client, project_id, company_id=company["id"], team_id=team["id"], **wage.pop("person", {})
    )
    record = _wage(client, project_id, person["id"], **wage)
    _to_status(client, project_id, record["id"], status)
    return {
        "project": project_id,
        "company": company,
        "team": team,
        "person": person,
        "wage": record,
        "subject": _labor_subject(client, project_id),
    }


# ==================== 1. 状态准入 ====================
@pytest.mark.parametrize("status", ["confirmed", "pending_payment", "paid"])
def test_convertible_statuses_allowed(client: TestClient, status: str) -> None:
    ctx = _context(client, status=status)
    preview = _preview(client, ctx["project"])
    row = _row(preview, ctx["wage"]["id"])
    assert row["wage_status"] == status
    assert row["status"] == "convertible"
    assert row["convertible"] is True
    assert Decimal(row["expected_expense_amount"]) == Decimal("8800.00")

    result = _data(_convert(client, ctx["project"], ctx["wage"]["id"]), 201)
    assert result["idempotent_replay"] is False
    record = result["record"]
    assert record["wage_id"] == ctx["wage"]["id"]
    assert record["wage_code"] == ctx["wage"]["code"]
    assert record["wage_status"] == status
    assert Decimal(record["gross_amount"]) == Decimal("8800.00")
    assert record["subject_id"] == ctx["subject"]["id"]
    assert record["subject_name"] == "人工费"
    assert record["spent_on"] == "2026-02-28"
    assert record["expense_status"] == "draft"

    expenses = _expenses(client, ctx["project"])
    assert len(expenses) == 1
    assert expenses[0]["status"] == "draft"
    assert expenses[0]["subject_id"] == ctx["subject"]["id"]
    assert expenses[0]["spent_on"] == "2026-02-28"
    assert Decimal(expenses[0]["amount"]) == Decimal("8800.00")


@pytest.mark.parametrize("status", ["draft", "pending_confirm", "cancelled"])
def test_inconvertible_statuses_rejected(client: TestClient, status: str) -> None:
    ctx = _context(client, status=status)
    row = _row(_preview(client, ctx["project"]), ctx["wage"]["id"])
    assert row["status"] == "not_convertible"
    assert row["convertible"] is False
    assert row["reason"]
    message = _error(_convert(client, ctx["project"], ctx["wage"]["id"]), 409)
    assert "只有已确认、待支付或已支付" in message
    assert _expenses(client, ctx["project"]) == []
    assert _conversions(client, ctx["project"]) == []


# ==================== 2. 金额与日期口径 ====================
def test_amount_uses_gross_not_net(client: TestClient) -> None:
    ctx = _context(
        client, status="confirmed", base="8000", overtime="500", bonus="300", deduction="1200"
    )
    wage = ctx["wage"]
    assert Decimal(wage["gross_amount"]) == Decimal("8800.00")
    assert Decimal(wage["net_amount"]) == Decimal("7600.00")
    record = _data(_convert(client, ctx["project"], wage["id"]), 201)["record"]
    assert Decimal(record["gross_amount"]) == Decimal("8800.00")
    assert Decimal(record["net_amount_snapshot"]) == Decimal("7600.00")
    assert Decimal(record["deduction_snapshot"]) == Decimal("1200.00")
    expense = _expenses(client, ctx["project"])[0]
    assert Decimal(expense["amount"]) == Decimal("8800.00")


def test_month_last_day_rule(client: TestClient) -> None:
    assert month_last_day("2026-02").isoformat() == "2026-02-28"
    assert month_last_day("2024-02").isoformat() == "2024-02-29"
    assert month_last_day("2026-04").isoformat() == "2026-04-30"
    assert month_last_day("2026-12").isoformat() == "2026-12-31"

    ctx = _context(client, status="confirmed", month="2024-02")
    record = _data(_convert(client, ctx["project"], ctx["wage"]["id"]), 201)["record"]
    assert record["spent_on"] == "2024-02-29"
    assert _expenses(client, ctx["project"])[0]["spent_on"] == "2024-02-29"
    assert _error(client.get(_url(ctx["project"]), params={"month": "2026-13"}), 422)


# ==================== 3. 科目关联 ====================
def test_subject_links_existing_labor_subject_without_creating(client: TestClient) -> None:
    ctx = _context(client, status="confirmed")
    before = _data(client.get(_cost(ctx["project"], "/subjects")))
    record = _data(_convert(client, ctx["project"], ctx["wage"]["id"]), 201)["record"]
    after = _data(client.get(_cost(ctx["project"], "/subjects")))
    assert len(after) == len(before)
    assert record["subject_id"] == ctx["subject"]["id"]
    assert record["subject_code"] == "01"


def test_missing_labor_subject_fails_explicitly(client: TestClient) -> None:
    project_id = _project(client)
    company = _company(client, project_id)
    person = _person(client, project_id, company_id=company["id"])
    wage = _wage(client, project_id, person["id"])
    _to_status(client, project_id, wage["id"], "confirmed")
    # 只建材料费科目：不得错误关联其他科目，也不得自动新建人工费科目
    _data(
        client.post(
            _cost(project_id, "/subjects"),
            json={"code": "02", "name": "材料费", "subject_type": "material"},
        ),
        201,
    )
    preview = _preview(client, project_id)
    row = _row(preview, wage["id"])
    assert row["status"] == "not_convertible"
    assert "人工费科目" in row["reason"]
    assert preview["labor_subject_id"] is None
    message = _error(_convert(client, project_id, wage["id"]), 422)
    assert "人工费科目" in message
    subjects = _data(client.get(_cost(project_id, "/subjects")))
    assert [item["subject_type"] for item in subjects] == ["material"]
    assert _expenses(client, project_id) == []


def test_inactive_labor_subject_fails(client: TestClient) -> None:
    project_id = _project(client)
    subject = _data(
        client.post(
            _cost(project_id, "/subjects"),
            json={"code": "01", "name": "人工费", "subject_type": "labor"},
        ),
        201,
    )
    _data(client.patch(_cost(project_id, f"/subjects/{subject['id']}"), json={"is_active": False}))
    company = _company(client, project_id)
    person = _person(client, project_id, company_id=company["id"])
    wage = _wage(client, project_id, person["id"])
    _to_status(client, project_id, wage["id"], "confirmed")
    message = _error(_convert(client, project_id, wage["id"]), 422)
    assert "人工费科目" in message
    assert _expenses(client, project_id) == []


# ==================== 4. 幂等与并发 ====================
def test_duplicate_conversion_creates_single_expense(client: TestClient) -> None:
    ctx = _context(client, status="confirmed")
    first = _data(_convert(client, ctx["project"], ctx["wage"]["id"]), 201)
    message = _error(_convert(client, ctx["project"], ctx["wage"]["id"]), 409)
    assert "已转换为人工费成本支出" in message
    assert len(_expenses(client, ctx["project"])) == 1
    assert len(_conversions(client, ctx["project"])) == 1
    row = _row(_preview(client, ctx["project"]), ctx["wage"]["id"])
    assert row["status"] == "already_converted"
    assert row["expense_code"] == first["record"]["expense_code"]
    assert row["expense_id"] == first["record"]["expense_id"]


def test_request_id_replay_returns_original(client: TestClient) -> None:
    ctx = _context(client, status="confirmed")
    request_id = uuid4().hex
    first = _data(_convert(client, ctx["project"], ctx["wage"]["id"], request_id=request_id), 201)
    replay = _data(_convert(client, ctx["project"], ctx["wage"]["id"], request_id=request_id), 201)
    assert replay["idempotent_replay"] is True
    assert replay["record"]["id"] == first["record"]["id"]
    assert replay["record"]["expense_id"] == first["record"]["expense_id"]
    assert len(_expenses(client, ctx["project"])) == 1


def test_request_id_conflict_rejected(client: TestClient) -> None:
    ctx = _context(client, status="confirmed")
    request_id = uuid4().hex
    _data(_convert(client, ctx["project"], ctx["wage"]["id"], request_id=request_id, note="A"), 201)
    message = _error(
        _convert(client, ctx["project"], ctx["wage"]["id"], request_id=request_id, note="B"), 422
    )
    assert "request_id 已存在但请求参数不同" in message
    assert len(_expenses(client, ctx["project"])) == 1


def test_concurrent_same_request_id_single_expense(client: TestClient) -> None:
    ctx = _context(client, status="confirmed")
    request_id = uuid4().hex

    def attempt(_: int) -> int:
        return _convert(
            client, ctx["project"], ctx["wage"]["id"], request_id=request_id
        ).status_code

    with ThreadPoolExecutor(max_workers=8) as pool:
        codes = list(pool.map(attempt, range(8)))
    assert set(codes) == {201}, codes
    assert len(_expenses(client, ctx["project"])) == 1
    assert len(_conversions(client, ctx["project"])) == 1


def test_concurrent_different_request_id_single_expense(client: TestClient) -> None:
    ctx = _context(client, status="confirmed")

    def attempt(_: int) -> int:
        return _convert(client, ctx["project"], ctx["wage"]["id"]).status_code

    with ThreadPoolExecutor(max_workers=8) as pool:
        codes = list(pool.map(attempt, range(8)))
    assert codes.count(201) == 1, codes
    assert codes.count(409) == 7, codes
    assert len(_expenses(client, ctx["project"])) == 1
    assert len(_conversions(client, ctx["project"])) == 1


def test_different_wages_convert_independently(client: TestClient) -> None:
    ctx = _context(client, status="confirmed")
    other = _person(
        client,
        ctx["project"],
        name="李四",
        id_number=ID_2,
        company_id=ctx["company"]["id"],
        team_id=ctx["team"]["id"],
    )
    second = _wage(
        client,
        ctx["project"],
        other["id"],
        month="2026-03",
        base="5000",
        overtime="0",
        bonus="0",
        deduction="0",
    )
    _to_status(client, ctx["project"], second["id"], "paid")
    _data(_convert(client, ctx["project"], ctx["wage"]["id"]), 201)
    _data(_convert(client, ctx["project"], second["id"]), 201)
    expenses = _expenses(client, ctx["project"])
    assert len(expenses) == 2
    amounts = {Decimal(item["amount"]) for item in expenses}
    assert amounts == {Decimal("8800.00"), Decimal("5000.00")}


# ==================== 5. 项目隔离 ====================
def test_cross_project_conversion_rejected(client: TestClient) -> None:
    ctx = _context(client, status="confirmed")
    other = _project(client)
    _seed_subjects(client, other)
    message = _error(_convert(client, other, ctx["wage"]["id"]), 404)
    assert "工资记录不存在" in message
    assert _expenses(client, other) == []
    assert _expenses(client, ctx["project"]) == []


def test_cross_project_subject_never_reused(client: TestClient) -> None:
    ctx = _context(client, status="confirmed")
    other = _project(client)
    _seed_subjects(client, other)
    record = _data(_convert(client, ctx["project"], ctx["wage"]["id"]), 201)["record"]
    other_subject = _labor_subject(client, other)
    assert record["subject_id"] != other_subject["id"]
    assert record["project_id"] == ctx["project"]


# ==================== 6. 草稿不自动确认 ====================
def test_expense_stays_draft_and_summary(client: TestClient) -> None:
    ctx = _context(client, status="paid")
    record = _data(_convert(client, ctx["project"], ctx["wage"]["id"]), 201)["record"]
    expense = _expenses(client, ctx["project"])[0]
    assert expense["status"] == "draft"
    assert expense["confirmed_at"] is None
    summary = _data(client.get(_cost(ctx["project"], "/summary")))
    assert Decimal(summary["confirmed_expense_total"]) == Decimal("0.00")
    assert Decimal(summary["unconfirmed_expense_total"]) == Decimal("8800.00")

    _data(client.post(_cost(ctx["project"], f"/expenses/{record['expense_id']}/confirm")))
    summary = _data(client.get(_cost(ctx["project"], "/summary")))
    assert Decimal(summary["confirmed_expense_total"]) == Decimal("8800.00")
    analysis = _data(client.get(_cost(ctx["project"], "/analysis")))
    labor_row = next(
        item for item in analysis["by_subject"] if item["subject_id"] == ctx["subject"]["id"]
    )
    assert Decimal(labor_row["confirmed_amount"]) == Decimal("8800.00")


# ==================== 7. 来源修正检测 ====================
def test_source_change_detected_and_expense_untouched(client: TestClient) -> None:
    ctx = _context(client, status="confirmed")
    result = _data(_convert(client, ctx["project"], ctx["wage"]["id"]), 201)
    record = result["record"]
    before_expense = _expenses(client, ctx["project"])[0]
    before_wage = _data(client.get(_labor(ctx["project"], "/wages?limit=100")))
    wage_before = next(item for item in before_wage if item["id"] == ctx["wage"]["id"])

    _data(
        client.post(
            _labor(ctx["project"], f"/wages/{ctx['wage']['id']}/correct"),
            json={"reason": "应发金额更正", "operator": "财务", "patch": {"bonus": "1500"}},
        )
    )
    row = _row(_preview(client, ctx["project"]), ctx["wage"]["id"])
    assert row["status"] == "source_changed"
    assert row["source_changed"] is True
    assert row["converted"] is True
    assert "已被修正" in row["reason"]
    assert row["expense_code"] == record["expense_code"]
    assert Decimal(row["expected_expense_amount"]) == Decimal("8800.00")

    after_expense = _expenses(client, ctx["project"])[0]
    assert after_expense["amount"] == before_expense["amount"]
    assert after_expense["status"] == "draft"
    message = _error(_convert(client, ctx["project"], ctx["wage"]["id"]), 409)
    assert "来源已变更" in message
    assert len(_expenses(client, ctx["project"])) == 1

    conversions = _conversions(client, ctx["project"])
    assert len(conversions) == 1
    assert conversions[0]["source_changed"] is True
    assert Decimal(conversions[0]["gross_amount"]) == Decimal("8800.00")

    after_wage = _data(client.get(_labor(ctx["project"], "/wages?limit=100")))
    wage_after = next(item for item in after_wage if item["id"] == ctx["wage"]["id"])
    assert wage_after["status"] == "pending_confirm"
    assert Decimal(wage_after["gross_amount"]) == Decimal("10000.00")
    assert wage_before["corrections"] == []
    assert len(wage_after["corrections"]) == 1
    assert source_fingerprint is not None


def test_wage_record_not_modified_by_conversion(client: TestClient) -> None:
    ctx = _context(client, status="confirmed")
    before = next(
        item
        for item in _data(client.get(_labor(ctx["project"], "/wages?limit=100")))
        if item["id"] == ctx["wage"]["id"]
    )
    _data(_convert(client, ctx["project"], ctx["wage"]["id"]), 201)
    after = next(
        item
        for item in _data(client.get(_labor(ctx["project"], "/wages?limit=100")))
        if item["id"] == ctx["wage"]["id"]
    )
    for field in (
        "status",
        "gross_amount",
        "net_amount",
        "deduction",
        "corrections",
        "status_events",
        "updated_at",
        "paid_date",
    ):
        assert after[field] == before[field], field


# ==================== 8. 预览筛选与脱敏 ====================
def test_preview_filters_and_no_sensitive_data(client: TestClient) -> None:
    ctx = _context(client, status="confirmed", month="2026-02")
    other = _person(
        client,
        ctx["project"],
        name="李四",
        id_number=ID_2,
        company_id=ctx["company"]["id"],
        team_id=ctx["team"]["id"],
    )
    march = _wage(
        client,
        ctx["project"],
        other["id"],
        month="2026-03",
        base="5000",
        overtime="0",
        bonus="0",
        deduction="0",
    )
    _to_status(client, ctx["project"], march["id"], "pending_confirm")

    february = _preview(client, ctx["project"], month="2026-02")
    assert [item["wage_id"] for item in february["rows"]] == [ctx["wage"]["id"]]
    assert february["convertible_count"] == 1
    assert Decimal(february["convertible_amount"]) == Decimal("8800.00")
    assert february["labor_subject_name"] == "人工费"

    team_rows = _preview(client, ctx["project"], team_id=ctx["team"]["id"])
    assert len(team_rows["rows"]) == 2
    status_rows = _preview(client, ctx["project"], wage_status="pending_confirm")
    assert [item["wage_id"] for item in status_rows["rows"]] == [march["id"]]
    assert status_rows["not_convertible_count"] == 1

    body = str(_preview(client, ctx["project"]))
    assert ID_1 not in body and ID_2 not in body
    assert "13812345678" not in body
    assert "id_number" not in body and "phone" not in body

    single = _data(client.get(_url(ctx["project"], f"/wages/{ctx['wage']['id']}")))
    assert single["wage_id"] == ctx["wage"]["id"]
    assert single["status"] == "convertible"
    assert _error(client.get(_url(ctx["project"], f"/wages/{uuid4().hex}")), 404)


def test_project_switch_does_not_leak_conversions(client: TestClient) -> None:
    first = _context(client, status="confirmed")
    second = _context(client, status="confirmed")
    _data(_convert(client, first["project"], first["wage"]["id"]), 201)
    assert _conversions(client, second["project"]) == []
    row = _row(_preview(client, second["project"]), second["wage"]["id"])
    assert row["status"] == "convertible"
    assert row["conversion_id"] is None


def test_conversion_record_created_at_is_iso(client: TestClient) -> None:
    ctx = _context(client, status="confirmed")
    record = _data(_convert(client, ctx["project"], ctx["wage"]["id"]), 201)["record"]
    datetime.fromisoformat(record["created_at"])
    assert record["request_id"]
    assert len(record["source_fingerprint"]) == 64
