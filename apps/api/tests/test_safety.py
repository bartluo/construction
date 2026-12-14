"""施工安全管理接口测试：通过真实 API 验证内存仓储的业务规则、状态流转、并发与统计。"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app

BASE = "/api/v1/projects"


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
    return _new_project(client, "P-SAF-001")


def _url(project_id: str, suffix: str = "") -> str:
    return f"{BASE}/{project_id}/safety{suffix}"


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


def _iso(moment: datetime) -> str:
    return moment.isoformat()


def _days(offset: int) -> date:
    return (datetime.now(UTC) + timedelta(days=offset)).date()


def _moment(offset_hours: int = 0) -> str:
    return _iso(datetime.now(UTC) + timedelta(hours=offset_hours))


# ---------------- 构造辅助 ----------------
def _risk(client: TestClient, project_id: str, **extra: Any) -> dict[str, Any]:
    payload = {
        "name": "高处坠落风险",
        "category": "fall",
        "description": "外脚手架作业",
        "area": "主体结构",
        "location": "三层外架",
        "consequence": "人员坠落伤亡",
        "responsible_unit": "土建一队",
        "responsible_person": "张三",
        "measures": "设置临边防护与安全带挂点",
        **extra,
    }
    return dict(_data(client.post(_url(project_id, "/risks"), json=payload), 201))


def _hazard(client: TestClient, project_id: str, **extra: Any) -> dict[str, Any]:
    payload = {
        "name": "深基坑边坡",
        "category": "collapse",
        "level": "high",
        "area": "基坑区",
        "location": "东侧边坡",
        "control_unit": "土建一队",
        "control_person": "李四",
        "measures": "分层开挖并设置排水",
        "patrol_frequency": "每日两次",
        **extra,
    }
    return dict(_data(client.post(_url(project_id, "/hazards"), json=payload), 201))


def _inspection(
    client: TestClient,
    project_id: str,
    *,
    items: list[dict[str, Any]] | None = None,
    **extra: Any,
) -> dict[str, Any]:
    payload = {
        "title": "节前安全综合检查",
        "type": "comprehensive",
        "area": "基坑区",
        "location": "东侧边坡",
        "inspector": "王五",
        "inspected_at": _moment(),
        "items": items
        if items is not None
        else [
            {"name": "临边防护", "result": "qualified"},
            {"name": "边坡排水", "result": "unqualified", "note": "排水沟堵塞"},
        ],
        **extra,
    }
    return dict(_data(client.post(_url(project_id, "/inspections"), json=payload), 201))


def _issue(client: TestClient, project_id: str, **extra: Any) -> dict[str, Any]:
    payload = {
        "title": "临边防护缺失",
        "type": "fall",
        "severity": "major",
        "location": "三层临边",
        "description": "防护栏杆缺失一段",
        "responsible_unit": "土建一队",
        "responsible_person": "张三",
        "rectification_deadline": _days(5).isoformat(),
        **extra,
    }
    return dict(_data(client.post(_url(project_id, "/issues"), json=payload), 201))


def _rectification(
    client: TestClient, project_id: str, issue_id: str, **extra: Any
) -> dict[str, Any]:
    payload = {
        "responsible_unit": "土建一队",
        "responsible_person": "张三",
        "deadline": _days(3).isoformat(),
        "requirement": "补齐临边防护栏杆并挂设安全网",
        "measures": "加装 1.2m 高防护栏杆",
        **extra,
    }
    response = client.post(_url(project_id, f"/issues/{issue_id}/rectifications"), json=payload)
    return dict(_data(response, 201))


def _submit(client: TestClient, project_id: str, rectification_id: str) -> dict[str, Any]:
    payload = {
        "operator": "张三",
        "completion_description": "已补齐防护栏杆",
        "completion_result": "符合规范要求",
    }
    return dict(
        _data(
            client.post(
                _url(project_id, f"/rectifications/{rectification_id}/submit"), json=payload
            )
        )
    )


def _review(
    client: TestClient, project_id: str, issue_id: str, result: str, **extra: Any
) -> dict[str, Any]:
    payload = {
        "reviewer": "赵六",
        "reviewed_at": _days(0).isoformat(),
        "result": result,
        "opinion": "复查通过" if result == "passed" else "防护高度不足，退回整改",
        **extra,
    }
    response = client.post(_url(project_id, f"/issues/{issue_id}/reviews"), json=payload)
    return dict(_data(response, 201))


def _closed_issue(client: TestClient, project_id: str, **extra: Any) -> dict[str, Any]:
    issue = _issue(client, project_id, **extra)
    rec = _rectification(client, project_id, str(issue["id"]))
    _submit(client, project_id, str(rec["id"]))
    _review(client, project_id, str(issue["id"]), "passed")
    return dict(_data(client.get(_url(project_id, f"/issues/{issue['id']}"))))


def _scheme(client: TestClient, project_id: str, **extra: Any) -> dict[str, Any]:
    payload = {
        "name": "深基坑专项施工方案",
        "type": "基坑工程",
        "area": "基坑区",
        "preparing_unit": "项目部技术组",
        "preparer": "孙工",
        "version": "V1",
        "prepared_date": _days(-10).isoformat(),
        **extra,
    }
    return dict(_data(client.post(_url(project_id, "/schemes"), json=payload), 201))


def _monitoring(client: TestClient, project_id: str, **extra: Any) -> dict[str, Any]:
    payload = {
        "name": "基坑顶部沉降监测",
        "category": "settlement",
        "engineering_type": "深基坑",
        "area": "基坑区",
        "item": "顶部沉降",
        "frequency": "每日一次",
        "unit": "mm",
        "responsible_unit": "第三方监测单位",
        "responsible_person": "周测",
        "warning_threshold": "20.000",
        "alarm_threshold": "30.000",
        **extra,
    }
    return dict(_data(client.post(_url(project_id, "/monitorings"), json=payload), 201))


def _reading(
    client: TestClient, project_id: str, monitoring_id: str, value: str, **extra: Any
) -> dict[str, Any]:
    payload = {"value": value, "measured_at": _moment(), "operator": "周测", **extra}
    return dict(
        _data(
            client.post(
                _url(project_id, f"/monitorings/{monitoring_id}/readings"), json=payload
            )
        )
    )


def _training(client: TestClient, project_id: str, **extra: Any) -> dict[str, Any]:
    payload = {
        "topic": "高处作业安全培训",
        "type": "special",
        "trained_at": _moment(),
        "location": "项目部会议室",
        "lecturer": "安全员刘",
        "organizer": "项目部安全部",
        "content": "高处作业规范与防护要求",
        "attendees": [
            {"name": "张三", "unit": "土建一队", "result": "passed", "score": "90"},
            {"name": "李四", "unit": "土建一队", "result": "failed", "score": "55"},
            {"name": "王五", "unit": "安装二队", "result": "absent"},
        ],
        **extra,
    }
    return dict(_data(client.post(_url(project_id, "/trainings"), json=payload), 201))


def _drill(client: TestClient, project_id: str, **extra: Any) -> dict[str, Any]:
    payload = {
        "name": "基坑坍塌应急演练",
        "type": "collapse",
        "planned_at": _moment(48),
        "location": "基坑东侧",
        "units": ["项目部", "土建一队"],
        "participants": ["张三", "李四"],
        "plan": "模拟边坡失稳后的应急响应",
        **extra,
    }
    return dict(_data(client.post(_url(project_id, "/drills"), json=payload), 201))


def _event(client: TestClient, project_id: str, **extra: Any) -> dict[str, Any]:
    payload = {
        "title": "落物险情",
        "type": "near_miss",
        "occurred_at": _moment(-2),
        "location": "三层卸料平台",
        "description": "钢管从卸料平台滑落，未造成人员伤害",
        "units": ["土建一队"],
        **extra,
    }
    return dict(_data(client.post(_url(project_id, "/events"), json=payload), 201))


# ---------------- 1. 风险增改与等级调整历史 ----------------
def test_risk_create_and_update(client: TestClient, project_id: str) -> None:
    risk = _risk(client, project_id)
    assert risk["code"].startswith("SRK-")
    assert risk["status"] == "pending_assessment"
    updated = _data(
        client.patch(_url(project_id, f"/risks/{risk['id']}"), json={"location": "四层外架"})
    )
    assert updated["location"] == "四层外架"
    assert updated["name"] == risk["name"]
    listing, page = _page(client.get(_url(project_id, "/risks?keyword=高处")))
    assert len(listing) == 1 and page["total"] == 1


def test_risk_level_rule_and_history(client: TestClient, project_id: str) -> None:
    risk = _risk(client, project_id)
    first = _data(
        client.post(
            _url(project_id, f"/risks/{risk['id']}/assess"),
            json={
                "likelihood": 2,
                "impact": 2,
                "consequence": "轻伤",
                "assessor": "安全员",
            },
        )
    )
    assert first["score"] == 4 and first["level"] == "low" and first["status"] == "assessed"
    second = _data(
        client.post(
            _url(project_id, f"/risks/{risk['id']}/assess"),
            json={
                "likelihood": 5,
                "impact": 5,
                "consequence": "群死群伤",
                "assessor": "安全总监",
            },
        )
    )
    assert second["score"] == 25 and second["level"] == "critical"
    history = _data(client.get(_url(project_id, f"/risks/{risk['id']}/history")))
    assert len(second["level_history"]) == 2
    assert second["level_history"][0]["to_level"] == "low"
    assert second["level_history"][1]["from_level"] == "low"
    assert second["level_history"][1]["to_level"] == "critical"
    assert any(item["category"] == "assessment" for item in history)
    released = _data(
        client.post(
            _url(project_id, f"/risks/{risk['id']}/release"), json={"operator": "安全总监"}
        )
    )
    assert released["status"] == "released"
    _error(client.post(_url(project_id, f"/risks/{risk['id']}/release"), json={}), 409)


# ---------------- 2. 危险源登记、停用与项目隔离 ----------------
def test_hazard_register_and_disable(client: TestClient, project_id: str) -> None:
    risk = _risk(client, project_id)
    hazard = _hazard(client, project_id, risk_id=risk["id"])
    assert hazard["code"].startswith("SHZ-")
    assert hazard["status"] == "active"
    confirmed = _data(
        client.post(
            _url(project_id, f"/hazards/{hazard['id']}/control-records"),
            json={"record_type": "confirmation", "confirmed_by": "李四", "content": "已确认"},
        )
    )
    assert len(confirmed["control_records"]) == 1
    suspended = _data(
        client.post(
            _url(project_id, f"/hazards/{hazard['id']}/status"),
            json={"action": "suspend", "operator": "李四"},
        )
    )
    assert suspended["status"] == "suspended"
    disabled = _data(
        client.post(
            _url(project_id, f"/hazards/{hazard['id']}/status"),
            json={"action": "disable", "operator": "李四", "note": "基坑回填完成"},
        )
    )
    assert disabled["status"] == "disabled"
    assert [event["to_status"] for event in disabled["status_events"]] == [
        "suspended",
        "disabled",
    ]
    _error(
        client.post(
            _url(project_id, f"/hazards/{hazard['id']}/status"), json={"action": "resume"}
        ),
        409,
    )


def test_hazard_project_isolation(client: TestClient, project_id: str) -> None:
    other = _new_project(client, "P-SAF-002")
    hazard = _hazard(client, project_id)
    listing, page = _page(client.get(_url(other, "/hazards")))
    assert listing == [] and page["total"] == 0
    _error(client.get(_url(other, f"/hazards/{hazard['id']}")), 404)
    _error(
        client.post(
            _url(other, f"/hazards/{hazard['id']}/status"), json={"action": "suspend"}
        ),
        404,
    )
    _error(client.get(_url("not-exist", "/hazards")), 404)


# ---------------- 3. 检查记录与逐项结果 ----------------
def test_inspection_items_and_immutable_result(client: TestClient, project_id: str) -> None:
    inspection = _inspection(client, project_id)
    assert inspection["code"].startswith("SIN-")
    assert inspection["result"] == "unqualified"
    assert [item["result"] for item in inspection["items"]] == ["qualified", "unqualified"]
    updated = _data(
        client.patch(
            _url(project_id, f"/inspections/{inspection['id']}"),
            json={"description": "补充说明：排水沟已临时清理"},
        )
    )
    assert updated["description"].startswith("补充说明")
    assert updated["result"] == "unqualified"
    assert updated["items"] == inspection["items"]
    qualified = _inspection(
        client, project_id, items=[{"name": "临时用电", "result": "qualified"}]
    )
    assert qualified["result"] == "qualified"
    listing, _ = _page(client.get(_url(project_id, "/inspections?result=qualified")))
    assert [item["id"] for item in listing] == [qualified["id"]]


# ---------------- 4. 检查转隐患 ----------------
def test_inspection_convert_to_issue(client: TestClient, project_id: str) -> None:
    hazard = _hazard(client, project_id)
    inspection = _inspection(client, project_id, hazard_id=hazard["id"])
    failed_id = next(
        item["id"] for item in inspection["items"] if item["result"] == "unqualified"
    )
    passed_id = next(
        item["id"] for item in inspection["items"] if item["result"] == "qualified"
    )
    _error(
        client.post(
            _url(project_id, f"/inspections/{inspection['id']}/issues"),
            json={
                "title": "非法转换",
                "item_ids": [passed_id],
                "responsible_unit": "土建一队",
                "responsible_person": "张三",
                "rectification_deadline": _days(3).isoformat(),
            },
        ),
        422,
    )
    created = _data(
        client.post(
            _url(project_id, f"/inspections/{inspection['id']}/issues"),
            json={
                "title": "边坡排水隐患",
                "item_ids": [failed_id],
                "type": "collapse",
                "severity": "major",
                "responsible_unit": "土建一队",
                "responsible_person": "张三",
                "rectification_deadline": _days(3).isoformat(),
            },
        )
    )
    assert len(created) == 1
    assert created[0]["inspection_id"] == inspection["id"]
    assert created[0]["hazard_id"] == hazard["id"]
    refreshed = _data(client.get(_url(project_id, f"/inspections/{inspection['id']}")))
    assert refreshed["issue_count"] == 1
    assert _data(client.get(_url(project_id, f"/issues/{created[0]['id']}")))["status"] == (
        "pending_rectification"
    )


# ---------------- 5. 隐患编号唯一 ----------------
def test_issue_code_unique(client: TestClient, project_id: str) -> None:
    codes = {_issue(client, project_id, title=f"隐患{i}")["code"] for i in range(5)}
    assert len(codes) == 5
    assert all(code.startswith("SIS-") for code in codes)


# ---------------- 6. 整改通知生成 ----------------
def test_rectification_notification(client: TestClient, project_id: str) -> None:
    issue = _issue(client, project_id)
    rec = _rectification(client, project_id, str(issue["id"]))
    assert rec["code"].startswith("SRC-")
    assert rec["status"] == "pending"
    detail = _data(client.get(_url(project_id, f"/issues/{issue['id']}")))
    assert detail["status"] == "rectifying"
    assert detail["active_rectification_id"] == rec["id"]


# ---------------- 7. 重复整改保护 ----------------
def test_duplicate_rectification_blocked(client: TestClient, project_id: str) -> None:
    issue = _issue(client, project_id)
    first = _rectification(client, project_id, str(issue["id"]))
    payload = {
        "responsible_unit": "土建一队",
        "responsible_person": "张三",
        "deadline": _days(3).isoformat(),
        "requirement": "重复生成",
    }
    message = _error(
        client.post(_url(project_id, f"/issues/{issue['id']}/rectifications"), json=payload), 409
    )
    assert "进行中的整改任务" in message
    listing, _ = _page(client.get(_url(project_id, f"/rectifications?issue_id={issue['id']}")))
    assert [item["id"] for item in listing] == [first["id"]]


# ---------------- 8. 整改提交与退回 ----------------
def test_rectification_submit_and_return(client: TestClient, project_id: str) -> None:
    issue = _issue(client, project_id)
    rec = _rectification(client, project_id, str(issue["id"]))
    submitted = _submit(client, project_id, str(rec["id"]))
    assert submitted["status"] == "submitted"
    assert submitted["completed_at"] is not None
    _error(
        client.post(
            _url(project_id, f"/rectifications/{rec['id']}/submit"),
            json={
                "operator": "张三",
                "completion_description": "重复提交",
                "completion_result": "无效",
            },
        ),
        409,
    )
    returned = _data(
        client.post(
            _url(project_id, f"/rectifications/{rec['id']}/return"),
            json={"operator": "安全员", "reason": "防护栏杆未挂设安全网"},
        )
    )
    assert returned["status"] == "returned"
    assert returned["returned_count"] == 1
    assert returned["return_reason"] == "防护栏杆未挂设安全网"
    assert [event["action"] for event in returned["events"]] == ["create", "submit", "return"]
    assert _data(client.get(_url(project_id, f"/issues/{issue['id']}")))["status"] == "rectifying"
    resubmitted = _submit(client, project_id, str(rec["id"]))
    assert resubmitted["status"] == "submitted"


# ---------------- 9. 逾期标记 ----------------
def test_overdue_marking(client: TestClient, project_id: str) -> None:
    issue = _issue(client, project_id, rectification_deadline=_days(-3).isoformat())
    rec = _rectification(client, project_id, str(issue["id"]), deadline=_days(-1).isoformat())
    overdue = _data(client.post(_url(project_id, "/rectifications/mark-overdue")))
    assert [item["id"] for item in overdue] == [rec["id"]]
    assert overdue[0]["status"] == "overdue"
    assert overdue[0]["events"][-1]["action"] == "overdue"
    overview = _data(client.get(_url(project_id, "/overview")))
    assert overview["overdue_rectifications"] == 1


# ---------------- 10. 复查通过关闭 ----------------
def test_review_passed_closes_issue(client: TestClient, project_id: str) -> None:
    issue = _issue(client, project_id)
    rec = _rectification(client, project_id, str(issue["id"]))
    _submit(client, project_id, str(rec["id"]))
    review = _review(client, project_id, str(issue["id"]), "passed")
    assert review["code"].startswith("SRV-")
    closed = _data(client.get(_url(project_id, f"/issues/{issue['id']}")))
    assert closed["status"] == "closed"
    assert closed["closed_at"] is not None
    assert closed["active_rectification_id"] is None
    detail = _data(client.get(_url(project_id, f"/rectifications/{rec['id']}")))
    assert detail["status"] == "passed"
    _error(client.delete(_url(project_id, f"/issues/{issue['id']}")), 409)


# ---------------- 11. 复查不通过退回整改 ----------------
def test_review_failed_returns_to_rectification(client: TestClient, project_id: str) -> None:
    issue = _issue(client, project_id)
    rec = _rectification(client, project_id, str(issue["id"]))
    _submit(client, project_id, str(rec["id"]))
    review = _review(client, project_id, str(issue["id"]), "failed")
    assert review["result"] == "failed"
    reopened = _data(client.get(_url(project_id, f"/issues/{issue['id']}")))
    assert reopened["status"] == "rectifying"
    assert reopened["active_rectification_id"] is None
    assert reopened["closed_at"] is None
    _error(
        client.post(
            _url(project_id, f"/issues/{issue['id']}/reviews"),
            json={
                "reviewer": "赵六",
                "reviewed_at": _days(0).isoformat(),
                "result": "passed",
                "opinion": "绕过整改直接关闭",
            },
        ),
        409,
    )


# ---------------- 12. 复查历史不可覆盖 ----------------
def test_review_history_preserved(client: TestClient, project_id: str) -> None:
    issue = _issue(client, project_id)
    first = _rectification(client, project_id, str(issue["id"]))
    _submit(client, project_id, str(first["id"]))
    _review(client, project_id, str(issue["id"]), "failed")
    second = _rectification(client, project_id, str(issue["id"]))
    _submit(client, project_id, str(second["id"]))
    _review(client, project_id, str(issue["id"]), "passed")
    reviews, page = _page(client.get(_url(project_id, f"/reviews?issue_id={issue['id']}")))
    assert page["total"] == 2
    assert {item["result"] for item in reviews} == {"passed", "failed"}
    timeline = _data(client.get(_url(project_id, f"/issues/{issue['id']}/timeline")))
    actions = [item["action"] for item in timeline]
    assert "review_failed" in actions and "review_passed" in actions
    assert [item["created_at"] for item in timeline] == sorted(
        item["created_at"] for item in timeline
    )
    assert len(actions) >= 7


# ---------------- 13. 方案版本管理 ----------------
def test_scheme_version_management(client: TestClient, project_id: str) -> None:
    scheme = _scheme(client, project_id)
    assert scheme["code"].startswith("SSP-")
    assert scheme["status"] == "draft"
    updated = _data(
        client.post(
            _url(project_id, f"/schemes/{scheme['id']}/versions"),
            json={"version": "V2", "change_reason": "补充降水井布置"},
        )
    )
    assert updated["version"] == "V2"
    assert [item["version"] for item in updated["versions"]] == ["V2"]
    assert updated["versions"][0]["change_reason"] == "补充降水井布置"
    _error(
        client.post(
            _url(project_id, f"/schemes/{scheme['id']}/versions"),
            json={"version": "V2", "change_reason": "重复版本"},
        ),
        409,
    )


# ---------------- 14. 方案内部审查状态机 ----------------
def test_scheme_review_state_machine(client: TestClient, project_id: str) -> None:
    scheme = _scheme(client, project_id)
    _error(
        client.post(
            _url(project_id, f"/schemes/{scheme['id']}/status"),
            json={"action": "pass", "operator": "技术负责人"},
        ),
        409,
    )
    submitted = _data(
        client.post(
            _url(project_id, f"/schemes/{scheme['id']}/status"),
            json={"action": "submit", "operator": "孙工"},
        )
    )
    assert submitted["status"] == "pending_review"
    returned = _data(
        client.post(
            _url(project_id, f"/schemes/{scheme['id']}/status"),
            json={"action": "return", "operator": "技术负责人", "note": "缺少验算书"},
        )
    )
    assert returned["status"] == "review_returned"
    assert returned["reviews"][-1]["opinion"] == "缺少验算书"
    revised = _data(
        client.post(
            _url(project_id, f"/schemes/{scheme['id']}/status"),
            json={"action": "revise", "operator": "孙工"},
        )
    )
    assert revised["status"] == "draft"
    _data(
        client.post(
            _url(project_id, f"/schemes/{scheme['id']}/status"),
            json={"action": "submit", "operator": "孙工"},
        )
    )
    passed = _data(
        client.post(
            _url(project_id, f"/schemes/{scheme['id']}/status"),
            json={"action": "pass", "operator": "技术负责人", "note": "内部审查通过"},
        )
    )
    assert passed["status"] == "review_passed"
    archived = _data(
        client.post(
            _url(project_id, f"/schemes/{scheme['id']}/status"),
            json={"action": "archive", "operator": "资料员"},
        )
    )
    assert archived["status"] == "archived"
    _error(
        client.post(
            _url(project_id, f"/schemes/{scheme['id']}/status"),
            json={"action": "submit", "operator": "孙工"},
        ),
        409,
    )
    _error(
        client.post(
            _url(project_id, f"/schemes/{scheme['id']}/versions"),
            json={"version": "V3", "change_reason": "归档后修改"},
        ),
        409,
    )


# ---------------- 15. 监测数据与阈值预警 ----------------
def test_monitoring_thresholds(client: TestClient, project_id: str) -> None:
    _error(
        client.post(
            _url(project_id, "/monitorings"),
            json={
                "name": "非法阈值",
                "category": "settlement",
                "engineering_type": "深基坑",
                "item": "沉降",
                "responsible_unit": "第三方",
                "responsible_person": "周测",
                "warning_threshold": "30.000",
                "alarm_threshold": "20.000",
            },
        ),
        422,
    )
    monitoring = _monitoring(client, project_id)
    normal = _reading(client, project_id, str(monitoring["id"]), "5.000")
    assert normal["status"] == "normal"
    warning = _reading(client, project_id, str(monitoring["id"]), "22.500")
    assert warning["status"] == "warning"
    alarm = _reading(client, project_id, str(monitoring["id"]), "31.000")
    assert alarm["status"] == "alarm"
    assert alarm["anomaly_count"] == 2
    disposed = _data(
        client.post(
            _url(project_id, f"/monitorings/{monitoring['id']}/disposals"),
            json={"operator": "周测", "measures": "加密监测并暂停开挖"},
        )
    )
    assert disposed["disposals"][0]["reading_id"] == alarm["readings"][-1]["id"]
    stopped = _data(
        client.post(
            _url(project_id, f"/monitorings/{monitoring['id']}/stop"),
            json={"operator": "周测", "note": "基坑回填完成"},
        )
    )
    assert stopped["status"] == "stopped"
    _error(
        client.post(
            _url(project_id, f"/monitorings/{monitoring['id']}/readings"),
            json={"value": "1.000", "measured_at": _moment(), "operator": "周测"},
        ),
        409,
    )
    overview = _data(client.get(_url(project_id, "/overview")))
    assert overview["monitoring_total"] == 1
    assert overview["monitoring_anomalies"] == 2


# ---------------- 16. 培训记录与人员统计 ----------------
def test_training_records(client: TestClient, project_id: str) -> None:
    training = _training(client, project_id)
    assert training["code"].startswith("STR-")
    assert training["attendee_count"] == 3
    assert training["passed_count"] == 1
    assert training["failed_count"] == 1
    assert training["absent_count"] == 1
    stats = _data(client.get(_url(project_id, "/statistics")))
    assert stats["by_training_type"] == [
        {"key": "special", "label": "special", "sessions": 1, "participants": 3}
    ]
    overview = _data(client.get(_url(project_id, "/overview")))
    assert overview["training_total"] == 1
    assert overview["training_participants"] == 3


# ---------------- 17. 演练记录 ----------------
def test_drill_records(client: TestClient, project_id: str) -> None:
    drill = _drill(client, project_id)
    assert drill["code"].startswith("SDR-")
    assert drill["status"] == "planned"
    started = _data(
        client.post(
            _url(project_id, f"/drills/{drill['id']}/status"),
            json={"action": "start", "operator": "安全部"},
        )
    )
    assert started["status"] == "in_progress"
    with_process = _data(
        client.post(
            _url(project_id, f"/drills/{drill['id']}/processes"),
            json={
                "process": "预警、撤离、抢险、清点",
                "evaluation": "响应及时",
                "problems": "疏散标识不清",
                "improvements": "补充疏散指示牌",
                "operator": "安全部",
            },
        )
    )
    assert len(with_process["processes"]) == 1
    assert with_process["processes"][0]["follow_up_status"] == "pending"
    followed = _data(
        client.post(
            _url(project_id, f"/drills/{drill['id']}/follow-up"),
            json={"operator": "安全部", "status": "done"},
        )
    )
    assert followed["processes"][0]["follow_up_status"] == "done"
    completed = _data(
        client.post(
            _url(project_id, f"/drills/{drill['id']}/status"),
            json={"action": "complete", "operator": "安全部"},
        )
    )
    assert completed["status"] == "completed"
    _error(
        client.post(
            _url(project_id, f"/drills/{drill['id']}/status"), json={"action": "start"}
        ),
        409,
    )


# ---------------- 18. 事件记录 ----------------
def test_event_records(client: TestClient, project_id: str) -> None:
    event = _event(client, project_id)
    assert event["code"].startswith("SEV-")
    assert event["status"] == "reported"
    investigating = _data(
        client.post(
            _url(project_id, f"/events/{event['id']}/status"),
            json={"action": "investigate", "operator": "安全部", "content": "成立调查组"},
        )
    )
    assert investigating["status"] == "investigating"
    assert investigating["records"][-1]["content"] == "成立调查组"
    _error(
        client.post(
            _url(project_id, f"/events/{event['id']}/status"), json={"action": "close"}
        ),
        409,
    )
    _data(
        client.post(
            _url(project_id, f"/events/{event['id']}/status"),
            json={"action": "rectify", "operator": "土建一队", "content": "加固卸料平台"},
        )
    )
    _error(
        client.post(
            _url(project_id, f"/events/{event['id']}/status"), json={"action": "investigate"}
        ),
        409,
    )
    closed = _data(
        client.post(
            _url(project_id, f"/events/{event['id']}/status"),
            json={"action": "close", "operator": "安全总监", "content": "整改验收完成"},
        )
    )
    assert closed["status"] == "closed"
    assert [record["action"] for record in closed["records"]] == [
        "investigate",
        "rectify",
        "close",
    ]


# ---------------- 19. 项目隔离 ----------------
def test_project_isolation(client: TestClient, project_id: str) -> None:
    other = _new_project(client, "P-SAF-003")
    _risk(client, project_id)
    _issue(client, project_id)
    _training(client, project_id)
    _event(client, project_id)
    for suffix in ("/risks", "/issues", "/trainings", "/events", "/schemes", "/archive"):
        listing, page = _page(client.get(_url(other, suffix)))
        assert listing == [] and page["total"] == 0, suffix
    overview = _data(client.get(_url(other, "/overview")))
    assert overview["risk_total"] == 0 and overview["issue_total"] == 0
    stats = _data(client.get(_url(other, "/statistics")))
    assert stats["by_risk_level"][0]["risks"] == 0


# ---------------- 20. 并发编号唯一 ----------------
def test_concurrent_codes_unique(client: TestClient, project_id: str) -> None:
    def create(index: int) -> str:
        return str(_issue(client, project_id, title=f"并发隐患{index}")["code"])

    with ThreadPoolExecutor(max_workers=8) as pool:
        codes = list(pool.map(create, range(12)))
    assert len(set(codes)) == 12


# ---------------- 21. 失败无部分写入 ----------------
def test_failed_write_leaves_no_partial_data(client: TestClient, project_id: str) -> None:
    other = _new_project(client, "P-SAF-004")
    hazard = _hazard(client, project_id)
    before, _ = _page(client.get(_url(project_id, "/issues")))
    _error(
        client.post(
            _url(other, "/issues"),
            json={
                "title": "跨项目危险源",
                "type": "fall",
                "severity": "minor",
                "location": "三层",
                "responsible_unit": "土建一队",
                "responsible_person": "张三",
                "rectification_deadline": _days(3).isoformat(),
                "hazard_id": hazard["id"],
            },
        ),
        422,
    )
    _error(
        client.post(
            _url(other, "/issues"),
            json={
                "title": "缺字段",
                "type": "fall",
                "severity": "minor",
                "location": "三层",
                "responsible_unit": "土建一队",
                "responsible_person": "张三",
            },
        ),
        422,
    )
    after, page = _page(client.get(_url(other, "/issues")))
    assert after == [] and page["total"] == 0
    _, page = _page(client.get(_url(project_id, "/issues")))
    assert page["total"] == len(before)
    inspection = _inspection(client, project_id)
    failed_id = next(
        item["id"] for item in inspection["items"] if item["result"] == "unqualified"
    )
    _error(
        client.post(
            _url(project_id, f"/inspections/{inspection['id']}/issues"),
            json={
                "title": "缺责任单位",
                "item_ids": [failed_id],
                "rectification_deadline": _days(3).isoformat(),
            },
        ),
        422,
    )
    refreshed = _data(client.get(_url(project_id, f"/inspections/{inspection['id']}")))
    assert refreshed["issue_count"] == 0


# ---------------- 22. 非法跳转保护 ----------------
def test_illegal_transitions_blocked(client: TestClient, project_id: str) -> None:
    issue = _issue(client, project_id)
    _error(
        client.post(
            _url(project_id, f"/issues/{issue['id']}/reviews"),
            json={
                "reviewer": "赵六",
                "reviewed_at": _days(0).isoformat(),
                "result": "passed",
                "opinion": "未整改直接复查",
            },
        ),
        409,
    )
    rec = _rectification(client, project_id, str(issue["id"]))
    _error(
        client.post(
            _url(project_id, f"/rectifications/{rec['id']}/return"),
            json={"operator": "安全员", "reason": "未提交就退回"},
        ),
        409,
    )
    _error(
        client.post(
            _url(project_id, f"/hazards/{_hazard(client, project_id)['id']}/status"),
            json={"action": "unknown"},
        ),
        422,
    )
    _error(
        client.post(
            _url(project_id, f"/issues/{issue['id']}/escalate"), json={"reason": ""}
        ),
        422,
    )


# ---------------- 23. 幂等 ----------------
def test_idempotency_keys(client: TestClient, project_id: str) -> None:
    first = _risk(client, project_id, idempotency_key="risk-key-1")
    second = _risk(client, project_id, idempotency_key="risk-key-1")
    assert first["id"] == second["id"]
    issue = _issue(client, project_id, idempotency_key="issue-key-1")
    duplicate = _issue(client, project_id, idempotency_key="issue-key-1")
    assert duplicate["id"] == issue["id"]
    rec = _rectification(client, project_id, str(issue["id"]), idempotency_key="rec-key-1")
    retried = _rectification(client, project_id, str(issue["id"]), idempotency_key="rec-key-1")
    assert retried["id"] == rec["id"]
    _, page = _page(client.get(_url(project_id, "/issues")))
    assert page["total"] == 1


# ---------------- 24. 统计正确 ----------------
def test_statistics_accuracy(client: TestClient, project_id: str) -> None:
    hazard = _hazard(client, project_id)
    _inspection(client, project_id, hazard_id=hazard["id"])
    _inspection(
        client, project_id, items=[{"name": "临边防护", "result": "qualified"}]
    )
    _issue(client, project_id, hazard_id=hazard["id"], severity="critical")
    _closed_issue(client, project_id)
    overview = _data(client.get(_url(project_id, "/overview")))
    assert overview["hazard_total"] == 1
    assert overview["inspection_total"] == 2
    assert overview["inspection_qualified"] == 1
    assert overview["inspection_unqualified"] == 1
    assert overview["inspection_rate"] == "50.00"
    assert overview["issue_total"] == 2
    assert overview["closed_issues"] == 1
    assert overview["rectification_total"] == 1
    assert overview["rectification_passed"] == 1
    assert overview["rectification_rate"] == "100.00"
    assert overview["review_total"] == 1
    assert overview["review_pass_rate"] == "100.00"
    assert overview["escalated_issues"] == 1
    stats = _data(client.get(_url(project_id, "/statistics")))
    assert stats["inspection_by_type"]["comprehensive"] == 2
    assert stats["issue_by_severity"]["critical"] == 1
    assert stats["issue_by_severity"]["major"] == 1
    assert len(stats["monthly_trend"]) == 6
    assert stats["monthly_trend"][0]["issues"] == 2
    assert stats["by_hazard"][0]["issues"] == 1
    assert stats["by_hazard"][0]["inspections"] == 1
    unit = next(item for item in stats["by_responsible_unit"] if item["key"] == "土建一队")
    assert unit["issues"] == 2 and unit["closed_issues"] == 1
    assert unit["rectifications"] == 1
    _error(client.get(_url(project_id, "/statistics?month=2026-13")), 422)


def test_archive_filters(client: TestClient, project_id: str) -> None:
    hazard = _hazard(client, project_id)
    _issue(client, project_id, hazard_id=hazard["id"])
    _training(client, project_id)
    listing, page = _page(client.get(_url(project_id, "/archive?kind=hazard")))
    assert page["total"] == 1 and listing[0]["id"] == hazard["id"]
    by_hazard, _ = _page(client.get(_url(project_id, f"/archive?hazard_id={hazard['id']}")))
    assert {item["kind"] for item in by_hazard} == {"hazard", "issue"}
    by_unit, _ = _page(client.get(_url(project_id, "/archive?responsible_unit=土建一队")))
    assert all(item["responsible_unit"] == "土建一队" for item in by_unit)
    keyword, _ = _page(client.get(_url(project_id, "/archive?keyword=高处")))
    assert keyword and all("高处" in item["title"] for item in keyword)
