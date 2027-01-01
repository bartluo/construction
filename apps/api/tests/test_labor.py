"""P1-LABOR-001 施工劳务与人员管理专项测试。

通过 HTTP 接口验证完整业务闭环：人员档案/脱敏、劳务公司、班组、进退场、
证书预警、考勤更正、请假审批、培训、工资 Decimal 与状态机、项目隔离、
幂等、并发唯一、失败原子性与总览统计。
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app

BASE = "/api/v1/projects"

ID_1 = "110101199001011237"
ID_2 = "110101199002021234"
ID_3 = "110101198503041239"

USCC_1 = "91110108MA01ABCD2K"
USCC_2 = "91310101MA1FL2XY3P"


@pytest.fixture()
def client() -> TestClient:
    get_settings.cache_clear()
    return TestClient(create_app())


def _new_project(client: TestClient, code: str) -> str:
    response = client.post(BASE, json={"code": code, "name": f"{code} 项目"})
    assert response.status_code == 201, response.text
    return str(response.json()["data"]["id"])


@pytest.fixture()
def project_id(client: TestClient) -> str:
    return _new_project(client, "P-LABOR-001")


def _url(project_id: str, suffix: str = "") -> str:
    return f"{BASE}/{project_id}/labor{suffix}"


def _data(response: Any, status_code: int = 200) -> Any:
    assert response.status_code == status_code, response.text
    body = response.json()
    assert "data" in body, response.text
    assert body.get("notice"), response.text
    return body["data"]


def _page(response: Any) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    assert response.status_code == 200, response.text
    body = response.json()
    assert "data" in body and "page" in body, response.text
    return list(body["data"]), dict(body["page"])


def _error(response: Any, status_code: int) -> str:
    assert response.status_code == status_code, response.text
    return str(response.json()["error"]["message"])


def _days(offset: int) -> date:
    return (datetime.now(UTC) + timedelta(days=offset)).date()


def _month(offset: int = 0) -> str:
    today = datetime.now(UTC).date()
    year, month = today.year, today.month + offset
    while month <= 0:
        year, month = year - 1, month + 12
    while month >= 13:
        year, month = year + 1, month - 12
    return f"{year:04d}-{month:02d}"


# ---------------- 构造辅助 ----------------
def _company(client: TestClient, project_id: str, **extra: Any) -> dict[str, Any]:
    payload = {
        "name": "华建劳务公司",
        "credit_code": USCC_1,
        "legal_representative": "王总",
        "contact": "李经理",
        "phone": "13800138000",
        "qualification_level": "一级",
        "qualification_expiry": _days(365).isoformat(),
        **extra,
    }
    return dict(_data(client.post(_url(project_id, "/companies"), json=payload), 201))


def _team(client: TestClient, project_id: str, **extra: Any) -> dict[str, Any]:
    payload = {
        "name": "钢筋班组",
        "leader": "张班长",
        "trade": "钢筋工",
        "work_area": "1 号楼",
        "planned_count": 20,
        **extra,
    }
    return dict(_data(client.post(_url(project_id, "/teams"), json=payload), 201))


def _person(client: TestClient, project_id: str, **extra: Any) -> dict[str, Any]:
    payload = {
        "name": "张三",
        "gender": "male",
        "phone": "13812345678",
        "id_number": ID_1,
        "unit": "总包单位",
        "trade": "钢筋工",
        "position": "钢筋工",
        "skill_level": "中级",
        "emergency_phone": "13900001111",
        **extra,
    }
    return dict(_data(client.post(_url(project_id, "/persons"), json=payload), 201))


def _active_person(client: TestClient, project_id: str, **extra: Any) -> dict[str, Any]:
    """建档并通过进场审核，得到在场人员。"""
    person = _person(client, project_id, **extra)
    entry = dict(
        _data(
            client.post(
                _url(project_id, "/entries"),
                json={
                    "person_id": person["id"],
                    "entry_date": _days(-10).isoformat(),
                    "id_checked": True,
                    "safety_education": "completed",
                    "certificate_check": "passed",
                },
            ),
            201,
        )
    )
    _data(
        client.post(
            _url(project_id, f"/entries/{entry['id']}/accept"),
            json={"result": "passed", "acceptor": "安全员"},
        )
    )
    return person


# ==================== 1. 人员档案新增/修改/查询 ====================
def test_person_create_update_query(client: TestClient, project_id: str) -> None:
    person = _person(client, project_id)
    assert person["code"].startswith("PRS-")
    assert person["status"] == "registered"
    updated = _data(
        client.patch(
            _url(project_id, f"/persons/{person['id']}"),
            json={"position": "班组长", "skill_level": "高级"},
        )
    )
    assert updated["position"] == "班组长"
    assert updated["skill_level"] == "高级"
    items, _ = _page(client.get(_url(project_id, "/persons"), params={"keyword": "张三"}))
    assert len(items) == 1
    assert items[0]["id"] == person["id"]
    detail = _data(client.get(_url(project_id, f"/persons/{person['id']}")))
    assert detail["position"] == "班组长"


# ==================== 2. 身份证号与手机号脱敏 ====================
def test_person_sensitive_masked(client: TestClient, project_id: str) -> None:
    person = _person(client, project_id)
    for view in (
        person,
        _data(client.get(_url(project_id, f"/persons/{person['id']}"))),
        _page(client.get(_url(project_id, "/persons")))[0][0],
    ):
        assert ID_1 not in str(view)
        assert "13812345678" not in str(view)
        assert view["id_number"].startswith("110101")
        assert view["id_number"].endswith("1237")
        assert "*" in view["id_number"]
        assert view["phone"].startswith("138")
        assert "*" in view["phone"]
        assert view["emergency_phone"].startswith("139")


# ==================== 3. 人员编号并发唯一 ====================
def test_person_code_unique_under_concurrency(client: TestClient) -> None:
    project_id = _new_project(client, "P-LABOR-CONC")

    def create(idx: int) -> str:
        response = client.post(
            _url(project_id, "/persons"),
            json={"name": f"并发人员{idx}", "phone": f"1380000{idx:04d}"},
        )
        assert response.status_code == 201, response.text
        return str(response.json()["data"]["code"])

    with ThreadPoolExecutor(max_workers=12) as pool:
        codes = list(pool.map(create, range(12)))
    assert len(set(codes)) == 12, codes


# ==================== 4. 劳务公司管理 ====================
def test_company_crud_and_disable(client: TestClient, project_id: str) -> None:
    company = _company(client, project_id)
    assert company["code"].startswith("LCO-")
    assert company["status"] == "active"
    updated = _data(
        client.patch(
            _url(project_id, f"/companies/{company['id']}"),
            json={"contact": "新联系人", "qualification_level": "二级"},
        )
    )
    assert updated["contact"] == "新联系人"
    disabled = _data(
        client.post(
            _url(project_id, f"/companies/{company['id']}/disable"),
            json={"operator": "管理员", "note": "合作终止"},
        )
    )
    assert disabled["status"] == "inactive"
    assert disabled["status_events"][-1]["action"] == "disable"
    assert _error(
        client.patch(_url(project_id, f"/companies/{company['id']}"), json={"contact": "再改"}),
        409,
    )


def test_company_credit_code_validation(client: TestClient, project_id: str) -> None:
    msg = _error(
        client.post(
            _url(project_id, "/companies"),
            json={"name": "非法公司", "credit_code": "BADCODE"},
        ),
        422,
    )
    assert msg
    # 合法格式但重复
    _company(client, project_id)
    msg = _error(
        client.post(
            _url(project_id, "/companies"),
            json={"name": "另一公司", "credit_code": USCC_1},
        ),
        409,
    )
    assert "统一社会信用代码" in msg


# ==================== 5. 班组创建与人员分配 ====================
def test_team_assign_and_members(client: TestClient, project_id: str) -> None:
    team = _team(client, project_id)
    person = _person(client, project_id)
    assignment = _data(
        client.post(
            _url(project_id, f"/teams/{team['id']}/members"),
            json={"person_id": person["id"], "operator": "管理员"},
        ),
        201,
    )
    assert assignment["change_type"] == "assign"
    members = _data(client.get(_url(project_id, f"/teams/{team['id']}/members")))
    assert len(members) == 1 and members[0]["id"] == person["id"]
    detail = _data(client.get(_url(project_id, f"/teams/{team['id']}")))
    assert detail["current_count"] == 1


# ==================== 6/7. 同一人员不能同时属于两个有效班组 + 调整历史 ====================
def test_team_single_active_membership_and_history(client: TestClient, project_id: str) -> None:
    team_a = _team(client, project_id, name="班组A")
    team_b = _team(client, project_id, name="班组B")
    person = _person(client, project_id)
    _data(
        client.post(
            _url(project_id, f"/teams/{team_a['id']}/members"),
            json={"person_id": person["id"], "operator": "管理员"},
        ),
        201,
    )
    # 分配到另一班组：原班组自动调出，人员只属于一个有效班组
    _data(
        client.post(
            _url(project_id, f"/teams/{team_b['id']}/members"),
            json={"person_id": person["id"], "operator": "管理员", "note": "调岗"},
        ),
        201,
    )
    members_a = _data(client.get(_url(project_id, f"/teams/{team_a['id']}/members")))
    members_b = _data(client.get(_url(project_id, f"/teams/{team_b['id']}/members")))
    assert len(members_a) == 0 and len(members_b) == 1
    detail = _data(client.get(_url(project_id, f"/persons/{person['id']}")))
    assert detail["team_id"] == team_b["id"]
    history = _data(client.get(_url(project_id, f"/teams/{team_b['id']}/history")))
    assert any(item["change_type"] == "transfer_in" for item in history)
    assert any(item["from_team_id"] == team_a["id"] for item in history)


def test_team_leader_change_history(client: TestClient, project_id: str) -> None:
    team = _team(client, project_id)
    change = _data(
        client.post(
            _url(project_id, f"/teams/{team['id']}/leader"),
            json={"leader": "新班长", "operator": "管理员"},
        )
    )
    assert change["change_type"] == "leader_change"
    detail = _data(client.get(_url(project_id, f"/teams/{team['id']}")))
    assert detail["leader"] == "新班长"
    assert any(e["action"] == "leader_change" for e in detail["status_events"])


# ==================== 8. 进场登记与审核 ====================
def test_entry_flow(client: TestClient, project_id: str) -> None:
    person = _person(client, project_id)
    entry = dict(
        _data(
            client.post(
                _url(project_id, "/entries"),
                json={"person_id": person["id"], "entry_date": _days(-1).isoformat()},
            ),
            201,
        )
    )
    assert entry["result"] == "pending"
    assert entry["code"].startswith("LEN-")
    pending = _data(client.get(_url(project_id, "/entries"), params={"result": "pending"}))
    assert len(pending) == 1
    accepted = _data(
        client.post(
            _url(project_id, f"/entries/{entry['id']}/accept"),
            json={"result": "passed", "acceptor": "安全员", "opinion": "资料齐全"},
        )
    )
    assert accepted["result"] == "passed"
    person_detail = _data(client.get(_url(project_id, f"/persons/{person['id']}")))
    assert person_detail["status"] == "active"
    assert _error(
        client.post(
            _url(project_id, f"/entries/{entry['id']}/accept"),
            json={"result": "passed", "acceptor": "安全员"},
        ),
        409,
    )


# ==================== 9. 未审核人员不能正常考勤 ====================
def test_unapproved_person_cannot_attend(client: TestClient, project_id: str) -> None:
    person = _person(client, project_id)
    # 未提交进场，状态 registered
    msg = _error(
        client.post(
            _url(project_id, "/attendance"),
            json={
                "person_id": person["id"],
                "attendance_date": _days(0).isoformat(),
                "status": "normal",
            },
        ),
        409,
    )
    assert "未在场" in msg


# ==================== 10/11. 退场后禁止新增考勤 + 进退场历史保留 ====================
def test_exit_blocks_attendance_and_keeps_history(client: TestClient, project_id: str) -> None:
    person = _active_person(client, project_id)
    exit_record = dict(
        _data(
            client.post(
                _url(project_id, "/exits"),
                json={
                    "person_id": person["id"],
                    "exit_date": _days(0).isoformat(),
                    "reason": "完工",
                },
            ),
            201,
        )
    )
    _data(
        client.post(
            _url(project_id, f"/exits/{exit_record['id']}/accept"),
            json={"result": "passed", "acceptor": "安全员"},
        )
    )
    msg = _error(
        client.post(
            _url(project_id, "/attendance"),
            json={
                "person_id": person["id"],
                "attendance_date": _days(-2).isoformat(),
                "status": "normal",
            },
        ),
        409,
    )
    assert "退场" in msg
    detail = _data(client.get(_url(project_id, f"/persons/{person['id']}")))
    assert detail["status"] == "exited"
    # 进退场历史都在
    entries = _data(client.get(_url(project_id, "/entries"), params={"person_id": person["id"]}))
    exits = _data(client.get(_url(project_id, "/exits"), params={"person_id": person["id"]}))
    assert len(entries) == 1 and len(exits) == 1


# ==================== 12/13/14. 证书有效期/到期预警/核验状态区分 ====================
def test_certificate_expiry_warning_and_verify(client: TestClient, project_id: str) -> None:
    person = _person(client, project_id)
    # 已过期证书：有效期早于今天，应被拒绝录入
    msg = _error(
        client.post(
            _url(project_id, "/certificates"),
            json={
                "person_id": person["id"],
                "name": "过期证书",
                "number": "C-001",
                "expiry_date": _days(-1).isoformat(),
            },
        ),
        422,
    )
    assert msg
    # 即将到期证书
    cert = dict(
        _data(
            client.post(
                _url(project_id, "/certificates"),
                json={
                    "person_id": person["id"],
                    "name": "特种作业操作证",
                    "number": "C-002",
                    "type": "special_operation",
                    "issued_date": _days(-360).isoformat(),
                    "expiry_date": _days(10).isoformat(),
                },
            ),
            201,
        )
    )
    assert cert["verify_status"] == "unverified"
    assert cert["code"].startswith("CER-")
    warnings = _data(client.get(_url(project_id, "/warnings")))
    kinds = {w["type"] for w in warnings}
    assert "cert_expiring" in kinds
    assert "cert_unverified" in kinds
    # 核验后区分已录入与已核验
    verified = _data(
        client.post(
            _url(project_id, f"/certificates/{cert['id']}/verify"),
            json={"status": "verified", "verifier": "核验员"},
        )
    )
    assert verified["verify_status"] == "verified"
    warnings2 = _data(client.get(_url(project_id, "/warnings")))
    assert not any(
        w["target_id"] == cert["id"] and w["type"] == "cert_unverified" for w in warnings2
    )
    assert _error(
        client.post(
            _url(project_id, f"/certificates/{cert['id']}/verify"),
            json={"status": "rejected", "verifier": "核验员"},
        ),
        409,
    )


# ==================== 15/16/17. 考勤重复/时间逻辑/更正历史 ====================
def test_attendance_duplicate_time_and_correction(client: TestClient, project_id: str) -> None:
    person = _active_person(client, project_id)
    day = _days(-3).isoformat()
    att = dict(
        _data(
            client.post(
                _url(project_id, "/attendance"),
                json={
                    "person_id": person["id"],
                    "attendance_date": day,
                    "status": "normal",
                    "check_in": f"{day}T09:00:00+00:00",
                    "check_out": f"{day}T18:00:00+00:00",
                    "overtime_hours": "1.5",
                },
            ),
            201,
        )
    )
    assert att["code"].startswith("ATD-")
    # 重复
    msg = _error(
        client.post(
            _url(project_id, "/attendance"),
            json={"person_id": person["id"], "attendance_date": day, "status": "normal"},
        ),
        409,
    )
    assert "已存在有效考勤" in msg
    # 时间逻辑错误（更正时下班早于上班）
    msg = _error(
        client.post(
            _url(project_id, f"/attendance/{att['id']}/correct"),
            json={
                "check_in": f"{day}T18:00:00+00:00",
                "check_out": f"{day}T09:00:00+00:00",
                "reason": "录入错误",
            },
        ),
        422,
    )
    assert "下班时间" in msg
    # 合法更正保留历史
    corrected = _data(
        client.post(
            _url(project_id, f"/attendance/{att['id']}/correct"),
            json={"status": "late", "late": True, "reason": "核对打卡记录", "operator": "考勤员"},
        )
    )
    assert corrected["status"] == "late" and corrected["late"] is True
    assert len(corrected["corrections"]) == 1
    assert corrected["corrections"][0]["reason"] == "核对打卡记录"
    assert corrected["corrections"][0]["before"]["status"] == "normal"


def test_attendance_time_logic_on_create(client: TestClient, project_id: str) -> None:
    person = _active_person(client, project_id)
    day = _days(-4).isoformat()
    msg = _error(
        client.post(
            _url(project_id, "/attendance"),
            json={
                "person_id": person["id"],
                "attendance_date": day,
                "status": "normal",
                "check_in": f"{day}T18:00:00+00:00",
                "check_out": f"{day}T09:00:00+00:00",
            },
        ),
        422,
    )
    assert "下班时间" in msg


# ==================== 18. 请假审批与考勤统计 ====================
def test_leave_approval_and_statistics(
    client: TestClient, project_id: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 冻结测试时钟：请假日期与统计月份都基于同一固定日期，避免跨月/跨年导致统计过滤失效
    fixed = datetime(2026, 6, 30, tzinfo=UTC)
    import app.modules.labor as labor_module

    monkeypatch.setattr(labor_module, "_today", lambda: fixed.date())
    monkeypatch.setattr(labor_module, "_now", lambda: fixed)

    person = _active_person(client, project_id)
    leave = dict(
        _data(
            client.post(
                _url(project_id, "/leaves"),
                json={
                    "person_id": person["id"],
                    "leave_type": "sick",
                    "start_date": "2026-06-28",
                    "end_date": "2026-06-29",
                    "hours": "16",
                    "reason": "生病",
                },
            ),
            201,
        )
    )
    assert leave["status"] == "pending"
    # 未审批时统计不含请假
    stats = _data(client.get(_url(project_id, "/statistics"), params={"month": "2026-06"}))
    assert stats["leave_count"] == 0
    _data(
        client.post(
            _url(project_id, f"/leaves/{leave['id']}/approve"),
            json={"result": "approved", "approver": "项目经理"},
        )
    )
    stats = _data(client.get(_url(project_id, "/statistics"), params={"month": "2026-06"}))
    assert stats["leave_count"] == 2
    # 请假日期可创建请假考勤
    _data(
        client.post(
            _url(project_id, "/attendance"),
            json={
                "person_id": person["id"],
                "attendance_date": "2026-06-28",
                "status": "leave",
            },
        ),
        201,
    )
    # 重复审批拦截
    assert _error(
        client.post(
            _url(project_id, f"/leaves/{leave['id']}/approve"),
            json={"result": "approved", "approver": "项目经理"},
        ),
        409,
    )


# ==================== 19/20. 培训计划与参加人员登记 + 完成统计 ====================
def test_training_plan_record_and_completion(client: TestClient, project_id: str) -> None:
    p1 = _active_person(client, project_id)
    p2 = _active_person(client, project_id, name="李四", id_number=ID_2, phone="13877778888")
    training = dict(
        _data(
            client.post(
                _url(project_id, "/trainings"),
                json={
                    "name": "安全教育",
                    "type": "safety",
                    "content": "入场三级教育",
                    "training_date": _days(-5).isoformat(),
                    "lecturer": "安全员",
                    "duration_hours": "2",
                },
            ),
            201,
        )
    )
    assert training["result"] == "pending"
    recorded = _data(
        client.post(
            _url(project_id, f"/trainings/{training['id']}/record"),
            json={
                "participants": [
                    {"person_id": p1["id"], "attended": True, "passed": True},
                    {"person_id": p2["id"], "attended": False, "passed": None},
                ]
            },
        )
    )
    assert recorded["result"] == "failed"
    assert len(recorded["participants"]) == 2
    warnings = _data(client.get(_url(project_id, "/warnings")))
    assert any(w["type"] == "training_incomplete" for w in warnings)
    # 全员完成 -> completed
    done = _data(
        client.post(
            _url(project_id, f"/trainings/{training['id']}/record"),
            json={
                "participants": [
                    {"person_id": p1["id"], "attended": True, "passed": True},
                    {"person_id": p2["id"], "attended": True, "passed": True},
                ]
            },
        )
    )
    assert done["result"] == "completed"


def _wage(client: TestClient, project_id: str, person_id: str, **extra: Any) -> dict[str, Any]:
    payload = {
        "person_id": person_id,
        "month": _month(),
        "method": "monthly",
        "work_days": "21.5",
        "hours": "172",
        "quantity": "1",
        "base_amount": "8000",
        "overtime_amount": "500",
        "bonus": "300",
        "deduction": "200",
        **extra,
    }
    return dict(_data(client.post(_url(project_id, "/wages"), json=payload), 201))


def _advance_wage(client: TestClient, project_id: str, wage_id: str, action: str) -> dict[str, Any]:
    return dict(_data(client.post(_url(project_id, f"/wages/{wage_id}/{action}"), json={})))


# ==================== 21. 工资 Decimal 精确计算与边界校验 ====================
def test_wage_decimal_calculation_and_validation(client: TestClient, project_id: str) -> None:
    person = _active_person(client, project_id)
    wage = _wage(
        client,
        project_id,
        person["id"],
        base_amount="3000.505",
        overtime_amount="120.25",
        bonus="80.25",
        deduction="200.75",
    )
    assert wage["base_amount"] == "3000.51"
    assert wage["gross_amount"] == "3201.01"
    assert wage["net_amount"] == "3000.26"
    assert wage["attendance_summary"]["month"] == _month()

    msg = _error(
        client.post(
            _url(project_id, "/wages"),
            json={
                "person_id": person["id"],
                "month": _month(1),
                "base_amount": "-1",
            },
        ),
        422,
    )
    assert "不能为负数" in msg
    msg = _error(
        client.post(
            _url(project_id, "/wages"),
            json={
                "person_id": person["id"],
                "month": _month(2),
                "base_amount": "100",
                "deduction": "200",
            },
        ),
        422,
    )
    assert "实发金额不能小于 0" in msg


# ==================== 22. 工资月份唯一性与月份格式 ====================
def test_wage_month_unique_and_month_format(client: TestClient, project_id: str) -> None:
    person = _active_person(client, project_id)
    _wage(client, project_id, person["id"])
    msg = _error(
        client.post(
            _url(project_id, "/wages"),
            json={
                "person_id": person["id"],
                "month": _month(),
                "base_amount": "9000",
                "idempotency_key": "wage-month-duplicate",
            },
        ),
        409,
    )
    assert "同一人员同一工资月份" in msg
    second = _wage(client, project_id, person["id"], month=_month(1))
    assert second["month"] == _month(1)
    msg = _error(
        client.post(
            _url(project_id, "/wages"),
            json={"person_id": person["id"], "month": "2026-13"},
        ),
        422,
    )
    assert "工资月份格式" in msg


# ==================== 23. 已确认工资不能直接覆盖 ====================
def test_confirmed_wage_cannot_patch_directly(client: TestClient, project_id: str) -> None:
    person = _active_person(client, project_id)
    wage = _wage(client, project_id, person["id"])
    _advance_wage(client, project_id, wage["id"], "submit")
    confirmed = _advance_wage(client, project_id, wage["id"], "confirm")
    assert confirmed["status"] == "confirmed"

    msg = _error(
        client.patch(
            _url(project_id, f"/wages/{wage['id']}"),
            json={"base_amount": "9999"},
        ),
        409,
    )
    assert "只有草稿状态" in msg
    detail = _data(client.get(_url(project_id, "/wages"), params={"person_id": person["id"]}))[0]
    assert detail["base_amount"] == wage["base_amount"]

    corrected = _data(
        client.post(
            _url(project_id, f"/wages/{wage['id']}/correct"),
            json={
                "reason": "考勤复核后更正",
                "operator": "劳资员",
                "patch": {"base_amount": "8200"},
            },
        )
    )
    assert corrected["status"] == "pending_confirm"
    assert corrected["base_amount"] == "8200.00"
    assert corrected["corrections"][0]["before"]["base_amount"] == wage["base_amount"]


# ==================== 24. 已支付工资不可删除 ====================
def test_paid_wage_cannot_delete(client: TestClient, project_id: str) -> None:
    person = _active_person(client, project_id)
    wage = _wage(client, project_id, person["id"])
    for action in ("submit", "confirm", "request_payment", "pay"):
        wage = _advance_wage(client, project_id, wage["id"], action)
    assert wage["status"] == "paid"
    assert wage["paid_date"] is not None
    assert [event["action"] for event in wage["status_events"]] == [
        "create",
        "submit",
        "confirm",
        "request_payment",
        "pay",
    ]
    msg = _error(client.delete(_url(project_id, f"/wages/{wage['id']}")), 409)
    assert "已支付工资记录不能删除" in msg


# ==================== 25. 工资状态机非法跳转拦截 ====================
def test_wage_invalid_transition_blocked(client: TestClient, project_id: str) -> None:
    person = _active_person(client, project_id)
    wage = _wage(client, project_id, person["id"])
    msg = _error(client.post(_url(project_id, f"/wages/{wage['id']}/pay"), json={}), 409)
    assert "pay 动作要求状态为 pending_payment" in msg
    msg = _error(client.post(_url(project_id, f"/wages/{wage['id']}/confirm"), json={}), 409)
    assert "confirm 动作要求状态为 pending_confirm" in msg
    detail = _data(client.get(_url(project_id, "/wages"), params={"person_id": person["id"]}))[0]
    assert detail["status"] == "draft"


# ==================== 26. 人员档案聚合 ====================
def test_person_archive_aggregation(client: TestClient, project_id: str) -> None:
    company = _company(client, project_id)
    team = _team(client, project_id)
    person = _active_person(client, project_id, company_id=company["id"])
    _data(
        client.post(
            _url(project_id, f"/teams/{team['id']}/members"),
            json={"person_id": person["id"], "operator": "管理员"},
        ),
        201,
    )
    cert = dict(
        _data(
            client.post(
                _url(project_id, "/certificates"),
                json={
                    "person_id": person["id"],
                    "name": "岗位证书",
                    "number": "C-ARCHIVE",
                    "expiry_date": _days(60).isoformat(),
                },
            ),
            201,
        )
    )
    leave = dict(
        _data(
            client.post(
                _url(project_id, "/leaves"),
                json={
                    "person_id": person["id"],
                    "leave_type": "personal",
                    "start_date": _days(-1).isoformat(),
                    "end_date": _days(0).isoformat(),
                    "hours": "8",
                    "reason": "私事",
                },
            ),
            201,
        )
    )
    _data(
        client.post(
            _url(project_id, f"/leaves/{leave['id']}/approve"),
            json={"result": "approved", "approver": "项目经理"},
        )
    )
    training = dict(
        _data(
            client.post(
                _url(project_id, "/trainings"),
                json={
                    "name": "入场教育",
                    "type": "safety",
                    "training_date": _days(-2).isoformat(),
                    "content": "安全教育",
                },
            ),
            201,
        )
    )
    _data(
        client.post(
            _url(project_id, f"/trainings/{training['id']}/record"),
            json={"participants": [{"person_id": person["id"], "attended": True, "passed": True}]},
        )
    )
    wage = _wage(client, project_id, person["id"])

    archive = _data(client.get(_url(project_id, f"/archive/{person['id']}")))
    assert archive["person"]["id"] == person["id"]
    assert ID_1 not in str(archive["person"])
    assert archive["company"]["id"] == company["id"]
    assert archive["team_history"][0]["team_id"] == team["id"]
    assert len(archive["entries"]) == 1
    assert len(archive["leaves"]) == 1
    assert len(archive["certificates"]) == 1
    assert len(archive["trainings"]) == 1
    assert archive["trainings"][0]["result"] == "completed"
    assert archive["wages"][0]["id"] == wage["id"]
    assert any(w["target_id"] == cert["id"] for w in archive["warnings"])
    actions = {event["action"] for event in archive["events"]}
    assert {"create", "accept", "team_assign"} <= actions


# ==================== 27. 项目隔离 ====================
def test_project_isolation(client: TestClient, project_id: str) -> None:
    other_project = _new_project(client, "P-LABOR-ISOLATION")
    person = _person(client, project_id)

    assert _error(client.get(_url(other_project, f"/persons/{person['id']}")), 404)
    items, page = _page(client.get(_url(other_project, "/persons")))
    assert items == [] and page["total"] == 0
    msg = _error(
        client.post(
            _url(other_project, "/attendance"),
            json={"person_id": person["id"], "attendance_date": _days(0).isoformat()},
        ),
        404,
    )
    assert "人员档案不存在" in msg
    msg = _error(
        client.post(
            _url(other_project, "/wages"),
            json={"person_id": person["id"], "month": _month()},
        ),
        404,
    )
    assert "人员档案不存在" in msg


# ==================== 28. 幂等键重复请求返回同一记录 ====================
def test_idempotent_create_reuses_record(client: TestClient, project_id: str) -> None:
    payload = {
        "name": "幂等人员",
        "phone": "13812345678",
        "id_number": ID_1,
        "idempotency_key": "person-idempotency-1",
    }
    first = _data(client.post(_url(project_id, "/persons"), json=payload), 201)
    second = _data(
        client.post(_url(project_id, "/persons"), json={**payload, "name": "不应生效"}),
        201,
    )
    assert second["id"] == first["id"]
    assert second["code"] == first["code"]
    assert second["name"] == "幂等人员"
    items, page = _page(client.get(_url(project_id, "/persons")))
    assert page["total"] == 1 and items[0]["id"] == first["id"]


# ==================== 29. 并发写入只有一条有效考勤 ====================
def test_concurrent_attendance_create_only_one_success(client: TestClient, project_id: str) -> None:
    person = _active_person(client, project_id)
    day = _days(-7).isoformat()

    def create(index: int) -> Any:
        return client.post(
            _url(project_id, "/attendance"),
            json={
                "person_id": person["id"],
                "attendance_date": day,
                "status": "normal",
                "note": f"并发-{index}",
            },
        )

    with ThreadPoolExecutor(max_workers=8) as pool:
        responses = list(pool.map(create, range(8)))
    assert sum(response.status_code == 201 for response in responses) == 1
    assert sum(response.status_code == 409 for response in responses) == 7
    items, page = _page(
        client.get(
            _url(project_id, "/attendance"),
            params={"person_id": person["id"], "attendance_date": day},
        )
    )
    assert page["total"] == 1 and len(items) == 1


# ==================== 30. 失败请求不产生部分写入 ====================
def test_failed_training_record_has_no_partial_write(client: TestClient, project_id: str) -> None:
    person = _person(client, project_id)
    training = dict(
        _data(
            client.post(
                _url(project_id, "/trainings"),
                json={
                    "name": "交底培训",
                    "type": "disclosure",
                    "training_date": _days(-1).isoformat(),
                    "content": "安全交底",
                },
            ),
            201,
        )
    )
    msg = _error(
        client.post(
            _url(project_id, f"/trainings/{training['id']}/record"),
            json={
                "participants": [
                    {"person_id": person["id"], "attended": True, "passed": True},
                    {"person_id": "missing-person", "attended": True, "passed": True},
                ]
            },
        ),
        404,
    )
    assert "人员档案不存在" in msg
    items, _ = _page(client.get(_url(project_id, "/trainings")))
    stored = next(item for item in items if item["id"] == training["id"])
    assert stored["result"] == "pending"
    assert stored["participants"] == []


# ==================== 31. 总览与统计 ====================
def test_overview_counts_and_distribution(client: TestClient, project_id: str) -> None:
    active = _active_person(client, project_id)
    _person(client, project_id, name="李四", id_number=ID_2, phone="13877778888")
    team = _team(client, project_id)
    _data(
        client.post(
            _url(project_id, f"/teams/{team['id']}/members"),
            json={"person_id": active["id"], "operator": "管理员"},
        ),
        201,
    )
    today = _days(0).isoformat()
    _data(
        client.post(
            _url(project_id, "/attendance"),
            json={
                "person_id": active["id"],
                "attendance_date": today,
                "status": "late",
                "late": True,
                "check_in": f"{today}T09:30:00+00:00",
                "check_out": f"{today}T18:00:00+00:00",
            },
        ),
        201,
    )
    _data(
        client.post(
            _url(project_id, "/certificates"),
            json={
                "person_id": active["id"],
                "name": "临期证书",
                "number": "C-SOON",
                "expiry_date": _days(10).isoformat(),
            },
        ),
        201,
    )
    wage = _wage(client, project_id, active["id"])
    _advance_wage(client, project_id, wage["id"], "submit")

    overview = _data(client.get(_url(project_id, "/overview")))
    assert overview["total_persons"] == 2
    assert overview["active_persons"] == 1
    assert overview["team_count"] == 1
    assert overview["today_attendance"] == 1
    assert overview["late_count"] == 1
    assert overview["cert_expiring_count"] == 1
    assert overview["wage_total_amount"] == wage["net_amount"]
    assert overview["wage_pending_count"] == 1
    assert any(
        item["name"] == team["name"] and item["count"] == 1
        for item in overview["team_distribution"]
    )
    assert sum(item["entries"] for item in overview["entry_exit_trend"]) == 1

    stats = _data(client.get(_url(project_id, "/statistics"), params={"month": _month()}))
    assert stats["month"] == _month()
    assert stats["attendance_total"] == 1
    assert stats["late_count"] == 1
    assert any(item["name"] == team["name"] for item in stats["by_team"])
    msg = _error(client.get(_url(project_id, "/statistics"), params={"month": "2026-13"}), 422)
    assert "月份格式" in msg


# ==================== 32. 预警可追溯到来源记录 ====================
def test_warning_traceable_to_source_record(client: TestClient, project_id: str) -> None:
    person = _active_person(client, project_id)
    cert = dict(
        _data(
            client.post(
                _url(project_id, "/certificates"),
                json={
                    "person_id": person["id"],
                    "name": "待核验证书",
                    "number": "C-WARN",
                    "expiry_date": _days(20).isoformat(),
                },
            ),
            201,
        )
    )
    wage = _wage(client, project_id, person["id"])
    _advance_wage(client, project_id, wage["id"], "submit")
    training = dict(
        _data(
            client.post(
                _url(project_id, "/trainings"),
                json={
                    "name": "未完成培训",
                    "type": "skill",
                    "training_date": _days(-1).isoformat(),
                    "content": "待补训",
                },
            ),
            201,
        )
    )
    _data(
        client.post(
            _url(project_id, f"/trainings/{training['id']}/record"),
            json={"participants": [{"person_id": person["id"], "attended": False}]},
        )
    )

    warnings = _data(client.get(_url(project_id, "/warnings")))
    cert_expiring = next(
        w for w in warnings if w["type"] == "cert_expiring" and w["target_id"] == cert["id"]
    )
    assert cert_expiring["person_id"] == person["id"]
    assert cert_expiring["due_date"] == _days(20).isoformat()
    assert any(w["type"] == "cert_unverified" and w["target_id"] == cert["id"] for w in warnings)
    wage_warning = next(
        w for w in warnings if w["type"] == "wage_unconfirmed" and w["target_id"] == wage["id"]
    )
    assert wage_warning["person_id"] == person["id"]
    assert wage["net_amount"] in wage_warning["detail"]
    training_warning = next(
        w
        for w in warnings
        if w["type"] == "training_incomplete" and w["target_id"] == training["id"]
    )
    assert "1 人" in training_warning["detail"]


# ==================== 33. 人员停用与组合筛选 ====================
def test_person_disable_and_query_filters(client: TestClient, project_id: str) -> None:
    company = _company(client, project_id)
    person = _active_person(
        client, project_id, company_id=company["id"], trade="混凝土工", name="张三"
    )
    disabled = _data(
        client.post(
            _url(project_id, f"/persons/{person['id']}/disable"),
            json={"reason": "离场后停用"},
        )
    )
    assert disabled["status"] == "disabled"
    assert disabled["status_events"][-1]["action"] == "disable"

    msg = _error(
        client.post(
            _url(project_id, "/attendance"),
            json={"person_id": person["id"], "attendance_date": _days(0).isoformat()},
        ),
        409,
    )
    assert "已退场或停用人员不能新增考勤记录" in msg

    items, page = _page(
        client.get(
            _url(project_id, "/persons"),
            params={
                "status": "disabled",
                "trade": "混凝土工",
                "company_id": company["id"],
                "keyword": "张三",
            },
        )
    )
    assert page["total"] == 1 and items[0]["id"] == person["id"]
    active, active_page = _page(
        client.get(_url(project_id, "/persons"), params={"status": "active"})
    )
    assert active_page["total"] == 0 and active == []


# ==================== 34. 进场驳回后允许重新申请 ====================
def test_entry_rejected_allows_reapply(client: TestClient, project_id: str) -> None:
    person = _person(client, project_id)
    first = dict(
        _data(
            client.post(
                _url(project_id, "/entries"),
                json={
                    "person_id": person["id"],
                    "entry_date": _days(-5).isoformat(),
                    "id_checked": False,
                    "safety_education": "pending",
                },
            ),
            201,
        )
    )
    rejected = _data(
        client.post(
            _url(project_id, f"/entries/{first['id']}/accept"),
            json={"result": "rejected", "acceptor": "安全员", "reason": "证件资料不齐"},
        )
    )
    assert rejected["result"] == "rejected"
    assert rejected["reason"] == "证件资料不齐"
    assert _data(client.get(_url(project_id, f"/persons/{person['id']}")))["status"] == "registered"

    second = dict(
        _data(
            client.post(
                _url(project_id, "/entries"),
                json={
                    "person_id": person["id"],
                    "entry_date": _days(-4).isoformat(),
                    "id_checked": True,
                    "safety_education": "completed",
                    "certificate_check": "passed",
                    "idempotency_key": "entry-reapply-1",
                },
            ),
            201,
        )
    )
    assert second["id"] != first["id"]
    accepted = _data(
        client.post(
            _url(project_id, f"/entries/{second['id']}/accept"),
            json={"result": "passed", "acceptor": "安全员"},
        )
    )
    assert accepted["result"] == "passed"
    assert _data(client.get(_url(project_id, f"/persons/{person['id']}")))["status"] == "active"


# ==================== 35. 请假驳回与证书预警筛选 ====================
def test_leave_rejected_and_certificate_warning_filter(client: TestClient, project_id: str) -> None:
    person = _active_person(client, project_id)
    leave = dict(
        _data(
            client.post(
                _url(project_id, "/leaves"),
                json={
                    "person_id": person["id"],
                    "leave_type": "sick",
                    "start_date": _days(-2).isoformat(),
                    "end_date": _days(-1).isoformat(),
                    "hours": "16",
                    "reason": "就医",
                },
            ),
            201,
        )
    )
    rejected = _data(
        client.post(
            _url(project_id, f"/leaves/{leave['id']}/approve"),
            json={"result": "rejected", "approver": "项目经理", "reason": "证明材料缺失"},
        )
    )
    assert rejected["status"] == "rejected"
    assert rejected["approver"] == "项目经理"

    cert = dict(
        _data(
            client.post(
                _url(project_id, "/certificates"),
                json={
                    "person_id": person["id"],
                    "name": "临期特种证",
                    "number": "C-FILTER",
                    "expiry_date": _days(5).isoformat(),
                },
            ),
            201,
        )
    )
    expiring = _data(client.get(_url(project_id, "/certificates"), params={"warning": "expiring"}))
    unverified = _data(
        client.get(_url(project_id, "/certificates"), params={"warning": "unverified"})
    )
    assert [item["id"] for item in expiring] == [cert["id"]]
    assert [item["id"] for item in unverified] == [cert["id"]]
    assert all(item["verify_status"] == "unverified" for item in unverified)


# ==================== 36. 工资幂等创建与草稿作废 ====================
def test_wage_idempotent_create_and_cancel(client: TestClient, project_id: str) -> None:
    person = _active_person(client, project_id)
    payload = {
        "person_id": person["id"],
        "month": _month(),
        "base_amount": "7500",
        "bonus": "500",
        "idempotency_key": "wage-idempotent-1",
    }
    first = _data(client.post(_url(project_id, "/wages"), json=payload), 201)
    second = _data(
        client.post(_url(project_id, "/wages"), json={**payload, "base_amount": "9999"}),
        201,
    )
    assert second["id"] == first["id"]
    assert second["base_amount"] == "7500.00"

    cancelled = _data(
        client.post(
            _url(project_id, f"/wages/{first['id']}/cancel"),
            json={"operator": "劳资员", "note": "人员信息更正，重新生成"},
        )
    )
    assert cancelled["status"] == "cancelled"
    assert cancelled["status_events"][-1]["action"] == "cancel"
    items, page = _page(client.get(_url(project_id, "/wages"), params={"status": "cancelled"}))
    assert page["total"] == 1 and items[0]["id"] == first["id"]
