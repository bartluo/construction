"""后勤管理接口测试：通过真实 API 验证内存仓储的业务规则与状态流转。"""

from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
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
    return _new_project(client, "P-LOG-001")


def _url(project_id: str, suffix: str = "") -> str:
    return f"{BASE}/{project_id}/logistics{suffix}"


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


def _iso(moment: datetime) -> str:
    return moment.isoformat()


def _resource(
    client: TestClient, project_id: str, name: str = "办公桌椅", **extra: Any
) -> dict[str, Any]:
    payload = {
        "name": name,
        "category": "office_facility",
        "specification": "1.2m",
        "quantity": "10.5",
        "unit": "套",
        "location": "办公区 A",
        "owner": "张三",
        "activation_date": "2026-01-01",
        "note": "",
        **extra,
    }
    return dict(_data(client.post(_url(project_id, "/resources"), json=payload), 201))


def _facility(
    client: TestClient, project_id: str, name: str = "一号宿舍", **extra: Any
) -> dict[str, Any]:
    payload = {
        "name": name,
        "type": "dormitory",
        "location": "生活区",
        "area": "120.5",
        "capacity": 40,
        "owner": "李四",
        **extra,
    }
    return dict(_data(client.post(_url(project_id, "/facilities"), json=payload), 201))


def _request(
    client: TestClient,
    project_id: str,
    content: str = "宿舍漏水需要维修",
    submit: bool = True,
) -> dict[str, Any]:
    payload = {
        "type": "facility_repair",
        "applicant": "王五",
        "department": "工程部",
        "requested_at": _iso(datetime(2026, 3, 1, 9, 0, tzinfo=UTC)),
        "content": content,
        "location": "生活区",
        "urgency": "urgent",
    }
    created = dict(_data(client.post(_url(project_id, "/requests"), json=payload), 201))
    if submit:
        created = dict(_data(client.post(_url(project_id, f"/requests/{created['id']}/submit"))))
    return created


def _task(
    client: TestClient,
    project_id: str,
    request_id: str,
    planned: datetime | None = None,
) -> dict[str, Any]:
    payload = {
        "request_id": request_id,
        "assignee": "赵六",
        "department": "后勤部",
        "planned_completion_at": _iso(planned or datetime.now(UTC) + timedelta(days=3)),
        "note": "尽快处理",
    }
    return dict(_data(client.post(_url(project_id, "/tasks"), json=payload), 201))


# ---------------- 1. 后勤资源 ----------------
def test_resource_crud_status_and_code_unique(client: TestClient, project_id: str) -> None:
    first = _resource(client, project_id)
    assert re.fullmatch(r"LRS-\d{8}-\d{4}", first["code"])
    assert first["status"] == "normal"
    assert Decimal(str(first["quantity"])) == Decimal("10.500")

    second = _resource(client, project_id, name="饮水机", category="logistics_equipment")
    assert second["code"] != first["code"]

    updated = _data(
        client.patch(
            _url(project_id, f"/resources/{first['id']}"),
            json={"name": "办公桌椅（新）", "quantity": "12.3456"},
        )
    )
    assert updated["name"] == "办公桌椅（新）"
    assert Decimal(str(updated["quantity"])) == Decimal("12.346")

    disabled = _data(client.post(_url(project_id, f"/resources/{first['id']}/disable")))
    assert disabled["status"] == "disabled"
    assert client.post(_url(project_id, f"/resources/{first['id']}/repair")).status_code == 422
    assert (
        client.patch(_url(project_id, f"/resources/{first['id']}"), json={"owner": "李四"}).json()[
            "data"
        ]["status"]
        == "disabled"
    )

    items, page = _page(client.get(_url(project_id, "/resources"), params={"status": "disabled"}))
    assert [item["id"] for item in items] == [first["id"]]
    assert page["total"] == 1
    filtered, _ = _page(
        client.get(_url(project_id, "/resources"), params={"category": "logistics_equipment"})
    )
    assert [item["id"] for item in filtered] == [second["id"]]

    assert client.get(_url(project_id, "/resources/not-exists")).status_code == 404
    assert (
        client.post(
            _url(project_id, "/resources"), json={"name": "", "category": "office_facility"}
        ).status_code
        == 422
    )


def test_resource_repair_normalize_scrap_and_delete_guard(
    client: TestClient, project_id: str
) -> None:
    resource = _resource(client, project_id)
    repairing = _data(client.post(_url(project_id, f"/resources/{resource['id']}/repair")))
    assert repairing["status"] == "repairing"
    normal = _data(client.post(_url(project_id, f"/resources/{resource['id']}/normalize")))
    assert normal["status"] == "normal"
    scrapped = _data(client.post(_url(project_id, f"/resources/{resource['id']}/scrap")))
    assert scrapped["status"] == "scrapped"

    plain = _resource(client, project_id, name="备用床铺")
    assert client.delete(_url(project_id, f"/resources/{plain['id']}")).status_code == 200
    assert client.get(_url(project_id, f"/resources/{plain['id']}")).status_code == 404

    facility = _facility(client, project_id)
    maintenance = _data(
        client.post(
            _url(project_id, "/maintenances"),
            json={
                "facility_id": facility["id"],
                "resource_id": resource["id"],
                "issue_description": "床铺断裂",
            },
        ),
        201,
    )
    assert maintenance["facility_name"] == facility["name"]
    conflict = client.delete(_url(project_id, f"/resources/{resource['id']}"))
    assert conflict.status_code == 409, conflict.text
    assert client.delete(_url(project_id, f"/facilities/{facility['id']}")).status_code == 409


# ---------------- 2. 临建设施 ----------------
def test_facility_crud_status_and_history(client: TestClient, project_id: str) -> None:
    facility = _facility(client, project_id)
    assert re.fullmatch(r"FAC-\d{8}-\d{4}", facility["code"])
    assert facility["status"] == "active"
    assert Decimal(str(facility["area"])) == Decimal("120.50")

    other = _facility(client, project_id, name="二号食堂", type="canteen", location="生活区 B")
    updated = _data(
        client.patch(_url(project_id, f"/facilities/{facility['id']}"), json={"capacity": 60})
    )
    assert updated["capacity"] == 60

    repair = _data(
        client.post(
            _url(project_id, f"/facilities/{facility['id']}/status"),
            json={"action": "repair", "operator": "后勤", "note": "线路老化"},
        )
    )
    assert repair["status"] == "repairing"
    disabled = _data(
        client.post(
            _url(project_id, f"/facilities/{facility['id']}/status"),
            json={"action": "disable", "operator": "后勤", "note": "停用"},
        )
    )
    assert disabled["status"] == "disabled"
    enabled = _data(
        client.post(
            _url(project_id, f"/facilities/{facility['id']}/status"),
            json={"action": "enable", "operator": "后勤", "note": "恢复"},
        )
    )
    assert enabled["status"] == "active"
    scrapped = _data(
        client.post(
            _url(project_id, f"/facilities/{facility['id']}/status"),
            json={"action": "scrap", "operator": "后勤", "note": "报废"},
        )
    )
    assert scrapped["status"] == "scrapped"
    assert (
        client.post(
            _url(project_id, f"/facilities/{facility['id']}/status"),
            json={"action": "enable"},
        ).status_code
        == 422
    )

    history = _data(client.get(_url(project_id, f"/facilities/{facility['id']}/history")))
    assert [event["to_status"] for event in history] == [
        "active",
        "repairing",
        "disabled",
        "active",
        "scrapped",
    ]

    by_type, _ = _page(client.get(_url(project_id, "/facilities"), params={"type": "canteen"}))
    assert [item["id"] for item in by_type] == [other["id"]]
    by_location, _ = _page(
        client.get(_url(project_id, "/facilities"), params={"location": "生活区 B"})
    )
    assert [item["id"] for item in by_location] == [other["id"]]
    by_status, _ = _page(client.get(_url(project_id, "/facilities"), params={"status": "scrapped"}))
    assert [item["id"] for item in by_status] == [facility["id"]]

    deletable = _facility(client, project_id, name="临时仓储", type="temporary_warehouse")
    assert client.delete(_url(project_id, f"/facilities/{deletable['id']}")).status_code == 200
    assert client.get(_url(project_id, f"/facilities/{deletable['id']}")).status_code == 404


# ---------------- 3. 服务申请 ----------------
def test_request_draft_submit_withdraw_and_immutable(client: TestClient, project_id: str) -> None:
    draft = _request(client, project_id, content="申请 3 间宿舍", submit=False)
    assert draft["status"] == "draft"
    assert re.fullmatch(r"SRQ-\d{8}-\d{4}", draft["code"])

    edited = _data(
        client.patch(
            _url(project_id, f"/requests/{draft['id']}"),
            json={"content": "申请 4 间宿舍", "urgency": "normal"},
        )
    )
    assert edited["content"] == "申请 4 间宿舍"

    submitted = _data(client.post(_url(project_id, f"/requests/{draft['id']}/submit")))
    assert submitted["status"] == "submitted"
    overwritten = client.patch(
        _url(project_id, f"/requests/{draft['id']}"), json={"content": "覆盖历史"}
    )
    assert overwritten.status_code == 422, overwritten.text

    withdrawn = _data(
        client.post(
            _url(project_id, f"/requests/{draft['id']}/withdraw"),
            json={"reason": "需求已取消"},
        )
    )
    assert withdrawn["status"] == "withdrawn"
    assert withdrawn["status_events"][-1]["note"] == "需求已取消"

    items, page = _page(client.get(_url(project_id, "/requests"), params={"status": "withdrawn"}))
    assert [item["id"] for item in items] == [draft["id"]]
    assert page["total"] == 1
    searched, _ = _page(client.get(_url(project_id, "/requests"), params={"search": "4 间"}))
    assert [item["id"] for item in searched] == [draft["id"]]


# ---------------- 4/5/6. 任务派发、流转、退回、重复完成 ----------------
def test_task_dispatch_and_full_lifecycle(client: TestClient, project_id: str) -> None:
    request = _request(client, project_id)
    task = _task(client, project_id, request["id"])
    assert task["status"] == "pending"
    assert task["request_code"] == request["code"]
    assert [event["action"] for event in task["events"]] == ["dispatch"]
    converted = _data(client.get(_url(project_id, f"/requests/{request['id']}")))
    assert converted["status"] == "converted"

    duplicate = client.post(
        _url(project_id, "/tasks"),
        json={
            "request_id": request["id"],
            "assignee": "赵六",
            "planned_completion_at": _iso(datetime.now(UTC)),
        },
    )
    assert duplicate.status_code == 422, duplicate.text

    processing = _data(
        client.post(_url(project_id, f"/tasks/{task['id']}/start"), json={"operator": "赵六"})
    )
    assert processing["status"] == "processing"
    assert processing["started_at"]
    completed = _data(
        client.post(
            _url(project_id, f"/tasks/{task['id']}/complete"),
            json={"operator": "赵六", "note": "已更换水龙头"},
        )
    )
    assert completed["status"] == "pending_acceptance"
    accepted = _data(
        client.post(_url(project_id, f"/tasks/{task['id']}/accept"), json={"operator": "后勤主管"})
    )
    assert accepted["status"] == "completed"
    assert accepted["accepted_at"]

    again = _data(
        client.post(_url(project_id, f"/tasks/{task['id']}/accept"), json={"operator": "后勤主管"})
    )
    assert again["status"] == "completed"
    assert len(again["events"]) == len(accepted["events"]) == 4
    assert [event["action"] for event in again["events"]] == [
        "dispatch",
        "start",
        "complete",
        "accept",
    ]
    assert client.post(_url(project_id, f"/tasks/{task['id']}/start"), json={}).status_code == 422
    assert (
        client.post(
            _url(project_id, f"/tasks/{task['id']}/cancel"), json={"reason": "取消"}
        ).status_code
        == 422
    )


def test_task_return_and_rework(client: TestClient, project_id: str) -> None:
    request = _request(client, project_id, content="食堂下水道堵塞")
    task = _task(client, project_id, request["id"])
    _data(client.post(_url(project_id, f"/tasks/{task['id']}/start"), json={}))
    _data(client.post(_url(project_id, f"/tasks/{task['id']}/complete"), json={"note": "已疏通"}))
    returned = _data(
        client.post(
            _url(project_id, f"/tasks/{task['id']}/return"),
            json={"reason": "疏通不彻底", "operator": "后勤主管"},
        )
    )
    assert returned["status"] == "pending"
    assert returned["return_reason"] == "疏通不彻底"
    assert returned["events"][-1]["action"] == "return"

    _data(client.post(_url(project_id, f"/tasks/{task['id']}/start"), json={}))
    _data(client.post(_url(project_id, f"/tasks/{task['id']}/complete"), json={"note": "重新疏通"}))
    accepted = _data(client.post(_url(project_id, f"/tasks/{task['id']}/accept"), json={}))
    assert accepted["status"] == "completed"
    assert [event["action"] for event in accepted["events"]] == [
        "dispatch",
        "start",
        "complete",
        "return",
        "start",
        "complete",
        "accept",
    ]

    other_request = _request(client, project_id, content="公共区域保洁")
    cancelled_task = _task(client, project_id, other_request["id"])
    cancelled = _data(
        client.post(
            _url(project_id, f"/tasks/{cancelled_task['id']}/cancel"), json={"reason": "重复申请"}
        )
    )
    assert cancelled["status"] == "cancelled"
    assert cancelled["cancelled_at"]


def test_task_filters_and_overdue(client: TestClient, project_id: str) -> None:
    overdue_request = _request(client, project_id, content="逾期任务")
    overdue_task = _task(
        client, project_id, overdue_request["id"], planned=datetime.now(UTC) - timedelta(days=1)
    )
    future_request = _request(client, project_id, content="正常任务")
    future_task = _task(client, project_id, future_request["id"])

    items, _ = _page(client.get(_url(project_id, "/tasks"), params={"overdue": "true"}))
    assert [item["id"] for item in items] == [overdue_task["id"]]
    by_assignee, _ = _page(client.get(_url(project_id, "/tasks"), params={"assignee": "赵六"}))
    assert len(by_assignee) == 2
    by_department, _ = _page(
        client.get(_url(project_id, "/tasks"), params={"department": "后勤部"})
    )
    assert len(by_department) == 2
    assert future_task["status"] == "pending"


# ---------------- 7/8. 维修维护 ----------------
def test_maintenance_flow_and_duplicate_guard(client: TestClient, project_id: str) -> None:
    facility = _facility(client, project_id)
    created = _data(
        client.post(
            _url(project_id, "/maintenances"),
            json={"facility_id": facility["id"], "issue_description": "空调不制冷", "cost": "0"},
        ),
        201,
    )
    assert re.fullmatch(r"MNT-\d{8}-\d{4}", created["code"])
    assert created["status"] == "pending"

    duplicate = client.post(
        _url(project_id, "/maintenances"),
        json={"facility_id": facility["id"], "issue_description": "空调不制冷"},
    )
    assert duplicate.status_code == 409, duplicate.text
    assert "进行中的维修单" in duplicate.json()["error"]["message"]

    dispatched = _data(
        client.post(
            _url(project_id, f"/maintenances/{created['id']}/dispatch"),
            json={"assignee": "维修工甲", "operator": "后勤主管"},
        )
    )
    assert dispatched["assignee"] == "维修工甲"
    assert dispatched["status"] == "pending"

    processing = _data(
        client.post(
            _url(project_id, f"/maintenances/{created['id']}/start"), json={"operator": "维修工甲"}
        )
    )
    assert processing["status"] == "processing"
    assert processing["before_status"] == "active"
    facility_after_start = _data(client.get(_url(project_id, f"/facilities/{facility['id']}")))
    assert facility_after_start["status"] == "repairing"

    completed = _data(
        client.post(
            _url(project_id, f"/maintenances/{created['id']}/complete"),
            json={
                "repair_materials": "压缩机 1 台",
                "cost": "1234.567",
                "result": "更换压缩机，恢复正常",
                "after_status": "active",
                "operator": "维修工甲",
            },
        )
    )
    assert completed["status"] == "completed"
    assert Decimal(str(completed["cost"])) == Decimal("1234.57")
    assert completed["after_status"] == "active"
    assert completed["start_at"] and completed["complete_at"]

    accepted = _data(
        client.post(
            _url(project_id, f"/maintenances/{created['id']}/accept"),
            json={"acceptance_note": "验收合格", "operator": "后勤主管"},
        )
    )
    assert accepted["status"] == "accepted"
    assert accepted["acceptance_note"] == "验收合格"

    history, page = _page(
        client.get(_url(project_id, "/maintenances"), params={"facility_id": facility["id"]})
    )
    assert [item["id"] for item in history] == [created["id"]]
    assert page["total"] == 1
    assert [event["action"] for event in history[0]["events"]] == [
        "dispatch",
        "start",
        "complete",
        "accept",
    ]

    second = _data(
        client.post(
            _url(project_id, "/maintenances"),
            json={"facility_id": facility["id"], "issue_description": "空调异响"},
        ),
        201,
    )
    assert second["code"] != created["code"]


# ---------------- 9/10. 巡检 ----------------
def test_inspection_plan_record_and_convert(client: TestClient, project_id: str) -> None:
    facility = _facility(client, project_id)
    inspection = _data(
        client.post(
            _url(project_id, "/inspections"),
            json={
                "title": "宿舍月度巡检",
                "facility_id": facility["id"],
                "area": "生活区",
                "planned_date": "2026-03-10",
                "inspector": "巡检员甲",
                "items": [
                    {"id": "I-01", "line_no": 1, "name": "消防通道"},
                    {"id": "I-02", "line_no": 2, "name": "门窗完好"},
                ],
            },
        ),
        201,
    )
    assert inspection["status"] == "draft"
    assert re.fullmatch(r"INS-\d{8}-\d{4}", inspection["code"])

    scheduled = _data(client.post(_url(project_id, f"/inspections/{inspection['id']}/schedule")))
    assert scheduled["status"] == "scheduled"
    assert scheduled["scheduled_at"]

    convert_before = client.post(
        _url(project_id, f"/inspections/{inspection['id']}/convert-maintenance"),
        json={"facility_id": facility["id"], "issue_description": "转维修"},
    )
    assert convert_before.status_code == 422

    completed = _data(
        client.post(
            _url(project_id, f"/inspections/{inspection['id']}/complete"),
            json={
                "inspection_date": "2026-03-10",
                "operator": "巡检员甲",
                "items": [
                    {
                        "id": "I-01",
                        "line_no": 1,
                        "name": "消防通道",
                        "result": "needs_repair",
                        "problem_description": "通道堆放杂物",
                    },
                    {"id": "I-02", "line_no": 2, "name": "门窗完好", "result": "normal"},
                ],
            },
        )
    )
    assert completed["status"] == "completed"
    assert completed["items"][0]["result"] == "needs_repair"

    overwrite = client.patch(
        _url(project_id, f"/inspections/{inspection['id']}"), json={"title": "覆盖"}
    )
    assert overwrite.status_code == 422
    repeat = _data(
        client.post(
            _url(project_id, f"/inspections/{inspection['id']}/complete"),
            json={
                "inspection_date": "2026-03-11",
                "items": [{"id": "I-01", "line_no": 1, "name": "覆盖", "result": "normal"}],
            },
        )
    )
    assert repeat["items"][0]["name"] == "消防通道"

    maintenance = _data(
        client.post(
            _url(project_id, f"/inspections/{inspection['id']}/convert-maintenance"),
            json={
                "facility_id": facility["id"],
                "issue_description": "消防通道整改",
                "assignee": "维修工乙",
            },
        ),
        201,
    )
    assert maintenance["linked_inspection_id"] == inspection["id"]
    assert inspection["code"] in maintenance["issue_description"]
    refreshed = _data(client.get(_url(project_id, f"/inspections/{inspection['id']}")))
    assert refreshed["converted_maintenance_ids"] == [maintenance["id"]]

    again = client.post(
        _url(project_id, f"/inspections/{inspection['id']}/convert-maintenance"),
        json={"facility_id": facility["id"], "issue_description": "重复转换"},
    )
    assert again.status_code == 409

    other = _facility(client, project_id, name="二号宿舍")
    normal_inspection = _data(
        client.post(
            _url(project_id, "/inspections"),
            json={"title": "无异常巡检", "facility_id": other["id"], "planned_date": "2026-03-12"},
        ),
        201,
    )
    _data(client.post(_url(project_id, f"/inspections/{normal_inspection['id']}/schedule")))
    _data(
        client.post(
            _url(project_id, f"/inspections/{normal_inspection['id']}/complete"),
            json={
                "inspection_date": "2026-03-12",
                "items": [{"id": "I-01", "line_no": 1, "name": "外观", "result": "normal"}],
            },
        )
    )
    assert (
        client.post(
            _url(project_id, f"/inspections/{normal_inspection['id']}/convert-maintenance"),
            json={"facility_id": other["id"], "issue_description": "无异常"},
        ).status_code
        == 422
    )
    by_area, _ = _page(client.get(_url(project_id, "/inspections"), params={"area": "生活区"}))
    assert [item["id"] for item in by_area] == [inspection["id"]]


# ---------------- 11/12. 费用 ----------------
def test_expense_precision_confirm_and_adjust(client: TestClient, project_id: str) -> None:
    facility = _facility(client, project_id)
    first = _data(
        client.post(
            _url(project_id, "/expenses"),
            json={
                "category": "water",
                "amount": "1234.567",
                "occurred_on": "2026-03-05",
                "supplier": "自来水公司",
                "description": "3 月水费",
                "facility_id": facility["id"],
                "department": "后勤部",
                "operator": "会计甲",
            },
        ),
        201,
    )
    assert Decimal(str(first["amount"])) == Decimal("1234.57")
    assert first["status"] == "draft"
    second = _data(
        client.post(
            _url(project_id, "/expenses"),
            json={
                "category": "electricity",
                "amount": "0.1",
                "occurred_on": "2026-03-06",
                "department": "后勤部",
            },
        ),
        201,
    )
    third = _data(
        client.post(
            _url(project_id, "/expenses"),
            json={"category": "electricity", "amount": "0.2", "occurred_on": "2026-04-06"},
        ),
        201,
    )
    _data(client.post(_url(project_id, f"/expenses/{first['id']}/confirm")))
    _data(client.post(_url(project_id, f"/expenses/{second['id']}/confirm")))
    _data(client.post(_url(project_id, f"/expenses/{third['id']}/confirm")))

    summary = _data(client.get(_url(project_id, "/expenses/summary")))
    assert summary["total_count"] == 3
    assert Decimal(str(summary["total_amount"])) == Decimal("1234.87")
    march = _data(client.get(_url(project_id, "/expenses/summary"), params={"month": "2026-03"}))
    assert march["total_count"] == 2
    assert Decimal(str(march["total_amount"])) == Decimal("1234.67")
    electricity = next(row for row in summary["by_category"] if row["category"] == "electricity")
    assert Decimal(str(electricity["amount"])) == Decimal("0.30")
    assert Decimal(str(electricity["amount"])) == Decimal("0.1") + Decimal("0.2")

    assert (
        client.patch(_url(project_id, f"/expenses/{first['id']}"), json={"amount": "1"}).status_code
        == 422
    )
    assert (
        client.get(_url(project_id, "/expenses/summary"), params={"month": "2026-13"}).status_code
        == 422
    )

    adjustment = _data(
        client.post(
            _url(project_id, f"/expenses/{first['id']}/adjust"),
            json={
                "amount": "-34.57",
                "reason": "抄表错误",
                "occurred_on": "2026-03-31",
                "operator": "会计甲",
            },
        ),
        201,
    )
    assert adjustment["adjustment_of_id"] == first["id"]
    assert adjustment["status"] == "confirmed"
    assert Decimal(str(adjustment["amount"])) == Decimal("-34.57")
    original = _data(client.get(_url(project_id, f"/expenses/{first['id']}")))
    assert original["status"] == "adjusted"
    assert Decimal(str(original["amount"])) == Decimal("1234.57")

    adjusted_summary = _data(
        client.get(_url(project_id, "/expenses/summary"), params={"month": "2026-03"})
    )
    assert Decimal(str(adjusted_summary["total_amount"])) == Decimal("1200.10")

    draft = _data(
        client.post(
            _url(project_id, "/expenses"),
            json={"category": "other", "amount": "1", "occurred_on": "2026-03-01"},
        ),
        201,
    )
    assert (
        client.post(
            _url(project_id, f"/expenses/{draft['id']}/adjust"),
            json={"amount": "1", "reason": "未确认", "occurred_on": "2026-03-01"},
        ).status_code
        == 422
    )
    by_department, _ = _page(
        client.get(_url(project_id, "/expenses"), params={"department": "后勤部"})
    )
    assert len(by_department) == 3


# ---------------- 13. 服务评价 ----------------
def test_evaluation_only_once_for_completed_task(client: TestClient, project_id: str) -> None:
    request = _request(client, project_id)
    task = _task(client, project_id, request["id"])
    payload = {
        "task_id": task["id"],
        "evaluator": "王五",
        "score": 5,
        "content": "响应及时",
        "evaluated_at": _iso(datetime(2026, 3, 5, 10, 0, tzinfo=UTC)),
    }
    not_done = client.post(_url(project_id, "/evaluations"), json=payload)
    assert not_done.status_code == 422

    _data(client.post(_url(project_id, f"/tasks/{task['id']}/start"), json={}))
    _data(client.post(_url(project_id, f"/tasks/{task['id']}/complete"), json={}))
    _data(client.post(_url(project_id, f"/tasks/{task['id']}/accept"), json={}))

    evaluation = _data(client.post(_url(project_id, "/evaluations"), json=payload), 201)
    assert evaluation["score"] == 5
    assert re.fullmatch(r"EVL-\d{8}-\d{4}", evaluation["code"])
    duplicate = client.post(_url(project_id, "/evaluations"), json=payload)
    assert duplicate.status_code == 409, duplicate.text

    second_request = _request(client, project_id, content="办公区保洁")
    second_task = _task(client, project_id, second_request["id"])
    _data(client.post(_url(project_id, f"/tasks/{second_task['id']}/start"), json={}))
    _data(client.post(_url(project_id, f"/tasks/{second_task['id']}/complete"), json={}))
    _data(client.post(_url(project_id, f"/tasks/{second_task['id']}/accept"), json={}))
    _data(
        client.post(
            _url(project_id, "/evaluations"),
            json={**payload, "task_id": second_task["id"], "score": 3},
        ),
        201,
    )
    summary = _data(client.get(_url(project_id, "/evaluations/summary")))
    assert summary["count"] == 2
    assert Decimal(str(summary["average_score"])) == Decimal("4.00")
    assert summary["distribution"]["5"] == 1
    assert summary["distribution"]["3"] == 1
    items, _ = _page(client.get(_url(project_id, "/evaluations")))
    assert len(items) == 2


# ---------------- 14. 总览统计 ----------------
def test_overview_statistics(client: TestClient, project_id: str) -> None:
    empty = _data(client.get(_url(project_id, "/overview")))
    assert empty["resource_count"] == 0
    assert empty["maintenance_completion_rate"] == "0.00"
    assert empty["inspection_completion_rate"] == "0.00"

    resource = _resource(client, project_id)
    _resource(client, project_id, name="微波炉")
    _data(client.post(_url(project_id, f"/resources/{resource['id']}/disable")))
    facility = _facility(client, project_id)

    _request(client, project_id, content="待处理申请")
    overdue_request = _request(client, project_id, content="逾期任务申请")
    overdue_task = _task(
        client, project_id, overdue_request["id"], planned=datetime.now(UTC) - timedelta(days=2)
    )
    _data(client.post(_url(project_id, f"/tasks/{overdue_task['id']}/start"), json={}))

    processing_request = _request(client, project_id, content="待验收任务申请")
    processing_task = _task(client, project_id, processing_request["id"])
    _data(client.post(_url(project_id, f"/tasks/{processing_task['id']}/start"), json={}))
    _data(client.post(_url(project_id, f"/tasks/{processing_task['id']}/complete"), json={}))

    maintenance = _data(
        client.post(
            _url(project_id, "/maintenances"),
            json={"facility_id": facility["id"], "issue_description": "灯具损坏"},
        ),
        201,
    )
    _data(client.post(_url(project_id, f"/maintenances/{maintenance['id']}/start"), json={}))
    _data(
        client.post(
            _url(project_id, f"/maintenances/{maintenance['id']}/complete"),
            json={"result": "已更换灯具", "after_status": "active"},
        )
    )
    other_facility = _facility(client, project_id, name="二号宿舍")
    _data(
        client.post(
            _url(project_id, "/maintenances"),
            json={"facility_id": other_facility["id"], "issue_description": "门锁损坏"},
        ),
        201,
    )

    inspection = _data(
        client.post(
            _url(project_id, "/inspections"),
            json={
                "title": "巡检",
                "facility_id": other_facility["id"],
                "planned_date": "2026-03-01",
            },
        ),
        201,
    )
    _data(client.post(_url(project_id, f"/inspections/{inspection['id']}/schedule")))
    _data(
        client.post(
            _url(project_id, f"/inspections/{inspection['id']}/complete"),
            json={
                "inspection_date": "2026-03-01",
                "items": [
                    {"id": "I-01", "line_no": 1, "name": "门锁", "result": "abnormal"},
                    {"id": "I-02", "line_no": 2, "name": "照明", "result": "normal"},
                ],
            },
        )
    )
    _data(
        client.post(
            _url(project_id, "/inspections"),
            json={"title": "未排期巡检", "planned_date": "2026-03-02"},
        ),
        201,
    )

    today = date.today()
    expense = _data(
        client.post(
            _url(project_id, "/expenses"),
            json={"category": "gas", "amount": "100.5", "occurred_on": today.isoformat()},
        ),
        201,
    )
    _data(client.post(_url(project_id, f"/expenses/{expense['id']}/confirm")))

    _data(client.post(_url(project_id, f"/tasks/{processing_task['id']}/accept"), json={}))
    _data(
        client.post(
            _url(project_id, "/evaluations"),
            json={
                "task_id": processing_task["id"],
                "score": 4,
                "evaluated_at": _iso(datetime.now(UTC)),
            },
        ),
        201,
    )

    overview = _data(client.get(_url(project_id, "/overview")))
    assert overview["resource_count"] == 2
    assert overview["resources_by_status"] == {"normal": 1, "disabled": 1}
    assert overview["facility_count"] == 2
    assert overview["facilities_by_status"]["active"] == 2
    assert overview["pending_request_count"] == 1
    assert overview["processing_task_count"] == 1
    assert overview["pending_acceptance_task_count"] == 0
    assert overview["overdue_task_count"] == 1
    assert overview["maintenance_total"] == 2
    assert overview["maintenance_completed"] == 1
    assert Decimal(str(overview["maintenance_completion_rate"])) == Decimal("50.00")
    assert overview["inspection_total"] == 2
    assert overview["inspection_completed"] == 1
    assert Decimal(str(overview["inspection_completion_rate"])) == Decimal("50.00")
    assert overview["inspection_abnormal_count"] == 1
    assert Decimal(str(overview["expense_current_month_total"])) == Decimal("100.50")
    assert overview["evaluation_count"] == 1
    assert Decimal(str(overview["evaluation_average_score"])) == Decimal("4.00")

    stats = _data(client.get(_url(project_id, "/stats")))
    assert stats["overview"]["resource_count"] == 2
    assert stats["expenses"]["total_count"] == 1
    assert stats["evaluations"]["count"] == 1


# ---------------- 15. 项目隔离 ----------------
def test_project_isolation(client: TestClient, project_id: str) -> None:
    other_project = _new_project(client, "P-LOG-002")
    facility = _facility(client, project_id)
    resource = _resource(client, project_id)
    request = _request(client, project_id)
    task = _task(client, project_id, request["id"])
    expense = _data(
        client.post(
            _url(project_id, "/expenses"),
            json={"category": "water", "amount": "1", "occurred_on": "2026-03-01"},
        ),
        201,
    )

    for suffix in (
        "/resources",
        "/facilities",
        "/requests",
        "/tasks",
        "/maintenances",
        "/inspections",
        "/expenses",
        "/evaluations",
    ):
        items, page = _page(client.get(_url(other_project, suffix)))
        assert items == [], suffix
        assert page["total"] == 0, suffix
    overview = _data(client.get(_url(other_project, "/overview")))
    assert overview["resource_count"] == 0

    for suffix, identifier in (
        ("/resources", resource["id"]),
        ("/facilities", facility["id"]),
        ("/requests", request["id"]),
        ("/tasks", task["id"]),
        ("/expenses", expense["id"]),
    ):
        assert client.get(_url(other_project, f"{suffix}/{identifier}")).status_code == 404
    assert (
        client.post(_url(other_project, f"/tasks/{task['id']}/start"), json={}).status_code == 404
    )
    assert client.get(_url("missing-project", "/overview")).status_code == 404


# ---------------- 16. 并发编号唯一 ----------------
def test_concurrent_code_generation(client: TestClient, project_id: str) -> None:
    def create(index: int) -> str:
        response = client.post(
            _url(project_id, "/resources"),
            json={"name": f"并发资源 {index}", "category": "public_facility"},
        )
        assert response.status_code == 201, response.text
        return str(response.json()["data"]["code"])

    with ThreadPoolExecutor(max_workers=8) as pool:
        codes = list(pool.map(create, range(20)))
    assert len(codes) == len(set(codes)) == 20
    assert all(re.fullmatch(r"LRS-\d{8}-\d{4}", code) for code in codes)

    items, page = _page(client.get(_url(project_id, "/resources"), params={"limit": 100}))
    assert page["total"] == 20
    assert len({item["id"] for item in items}) == 20


# ---------------- 17. 失败操作无部分写入 ----------------
def test_failed_operations_leave_no_partial_state(client: TestClient, project_id: str) -> None:
    request = _request(client, project_id, content="待派发申请")
    missing_planned = client.post(
        _url(project_id, "/tasks"),
        json={"request_id": request["id"], "assignee": "赵六", "planned_completion_at": "bad"},
    )
    assert missing_planned.status_code == 422
    unchanged = _data(client.get(_url(project_id, f"/requests/{request['id']}")))
    assert unchanged["status"] == "submitted"
    items, _ = _page(client.get(_url(project_id, "/tasks")))
    assert items == []

    draft_request = _request(client, project_id, content="草稿申请", submit=False)
    rejected = client.post(
        _url(project_id, "/tasks"),
        json={
            "request_id": draft_request["id"],
            "assignee": "赵六",
            "planned_completion_at": _iso(datetime.now(UTC)),
        },
    )
    assert rejected.status_code == 422
    assert (
        _data(client.get(_url(project_id, f"/requests/{draft_request['id']}")))["status"] == "draft"
    )

    facility = _facility(client, project_id)
    bad_maintenance = client.post(
        _url(project_id, "/maintenances"),
        json={"facility_id": "not-exists", "issue_description": "坏设施"},
    )
    assert bad_maintenance.status_code == 404
    maintenances, _ = _page(client.get(_url(project_id, "/maintenances")))
    assert maintenances == []

    bad_resource = client.post(
        _url(project_id, "/maintenances"),
        json={
            "facility_id": facility["id"],
            "resource_id": "not-exists",
            "issue_description": "坏资源",
        },
    )
    assert bad_resource.status_code == 404
    facility_state = _data(client.get(_url(project_id, f"/facilities/{facility['id']}")))
    assert facility_state["status"] == "active"

    failed_complete = client.post(
        _url(project_id, "/maintenances/not-exists/complete"),
        json={"result": "x", "after_status": "active"},
    )
    assert failed_complete.status_code == 404
    assert (
        _data(client.get(_url(project_id, f"/facilities/{facility['id']}")))["status"] == "active"
    )
