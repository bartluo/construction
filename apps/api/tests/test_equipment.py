"""施工设备管理接口测试：通过真实 API 验证内存仓储的业务规则、状态流转、并发与统计。"""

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
    return _new_project(client, "P-EQP-001")


def _url(project_id: str, suffix: str = "") -> str:
    return f"{BASE}/{project_id}/equipment{suffix}"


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


def _moment(offset_hours: int = 0) -> str:
    return (datetime.now(UTC) + timedelta(hours=offset_hours)).isoformat()


# ---------------- 构造辅助 ----------------
def _equipment(client: TestClient, project_id: str, **extra: Any) -> dict[str, Any]:
    payload = {
        "name": "履带式挖掘机",
        "category": "EARTH",
        "model": "PC200-8",
        "specification": "斗容 1.0m³",
        "brand": "小松",
        "manufacturer": "小松制作所",
        "serial_number": "KMTPC20081234",
        "purchase_date": _days(-400).isoformat(),
        "original_value": "1280000.50",
        "source": "owned",
        "owner_unit": "土方一队",
        "responsible_person": "张三",
        "technical_params": "额定功率 110kW",
        "unit": "台",
        **extra,
    }
    return dict(_data(client.post(_url(project_id, "/equipment"), json=payload), 201))


def _entry(client: TestClient, project_id: str, equipment_id: str, **extra: Any) -> dict[str, Any]:
    payload = {
        "equipment_id": equipment_id,
        "entry_date": _days(-1).isoformat(),
        "source": "owned",
        "entry_unit": "土方一队",
        "location": "1 号门",
        "quantity": 1,
        "responsible_person": "张三",
        "items": [{"name": "外观检查", "result": "qualified"}],
        **extra,
    }
    return dict(_data(client.post(_url(project_id, "/entries"), json=payload), 201))


def _accept_entry(
    client: TestClient, project_id: str, entry_id: str, result: str = "passed", **extra: Any
) -> dict[str, Any]:
    payload = {
        "result": result,
        "acceptor": "李四",
        "opinion": "进场验收通过" if result == "passed" else "",
        "reason": "" if result == "passed" else "制动系统不符合要求",
        **extra,
    }
    return dict(_data(client.post(_url(project_id, f"/entries/{entry_id}/accept"), json=payload)))


def _ready_equipment(client: TestClient, project_id: str, **extra: Any) -> dict[str, Any]:
    """创建并完成进场验收的设备，进入闲置可用状态。"""
    equipment = _equipment(client, project_id, **extra)
    entry = _entry(client, project_id, equipment["id"])
    _accept_entry(client, project_id, entry["id"])
    return equipment


def _usage(client: TestClient, project_id: str, equipment_id: str, **extra: Any) -> dict[str, Any]:
    payload = {
        "equipment_id": equipment_id,
        "area": "主体结构 A 区",
        "use_unit": "土方一队",
        "operator": "王五",
        "start_date": _days(-1).isoformat(),
        "planned_end_date": _days(10).isoformat(),
        **extra,
    }
    return dict(_data(client.post(_url(project_id, "/usages"), json=payload), 201))


def _fault(client: TestClient, project_id: str, equipment_id: str, **extra: Any) -> dict[str, Any]:
    payload = {
        "equipment_id": equipment_id,
        "type": "hydraulic",
        "description": "液压油缸渗油，动臂动作迟缓",
        "discovered_at": _moment(-2),
        "discoverer": "张三",
        "severity": "major",
        "impact": "影响土方开挖进度",
        "suspend_equipment": True,
        **extra,
    }
    return dict(_data(client.post(_url(project_id, "/faults"), json=payload), 201))


def _repair(client: TestClient, project_id: str, fault_id: str, **extra: Any) -> dict[str, Any]:
    payload = {"fault_id": fault_id, "repair_unit": "", **extra}
    return dict(_data(client.post(_url(project_id, "/repairs"), json=payload), 201))


def _repair_to_pending(client: TestClient, project_id: str, fault_id: str) -> dict[str, Any]:
    repair = _repair(client, project_id, fault_id)
    _data(
        client.post(
            _url(project_id, f"/repairs/{repair['id']}/assign"),
            json={"repair_unit": "设备维修中心", "repairer": "赵六", "operator": "李四"},
        )
    )
    _data(
        client.post(
            _url(project_id, f"/repairs/{repair['id']}/start"),
            json={"repairer": "赵六", "started_at": _moment(-1), "operator": "李四"},
        )
    )
    return dict(
        _data(
            client.post(
                _url(project_id, f"/repairs/{repair['id']}/finish"),
                json={
                    "ended_at": _moment(),
                    "content": "更换液压油缸密封件",
                    "cost": "8600.50",
                    "operator": "赵六",
                },
            )
        )
    )


# ---------------- 1-3 设备档案 ----------------
def test_equipment_create_update_and_query(client: TestClient, project_id: str) -> None:
    created = _equipment(client, project_id)
    assert created["code"].startswith("EQP-")
    assert created["status"] == "pending_acceptance"
    assert created["original_value"] == "1280000.50"

    updated = _data(
        client.patch(
            _url(project_id, f"/equipment/{created['id']}"),
            json={"responsible_person": "王五", "note": "调至主体结构"},
        )
    )
    assert updated["responsible_person"] == "王五"
    assert updated["note"] == "调至主体结构"
    assert updated["name"] == created["name"]

    fetched = _data(client.get(_url(project_id, f"/equipment/{created['id']}")))
    assert fetched["responsible_person"] == "王五"

    items, page = _page(client.get(_url(project_id, "/equipment"), params={"keyword": "挖掘"}))
    assert [item["id"] for item in items] == [created["id"]]
    assert page["total"] == 1


def test_equipment_code_unique_and_concurrent(client: TestClient, project_id: str) -> None:
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(
            pool.map(
                lambda index: client.post(
                    _url(project_id, "/equipment"),
                    json={"name": f"设备-{index}", "category": "SMALL"},
                ),
                range(20),
            )
        )
    codes = {response.json()["data"]["code"] for response in results}
    assert len(codes) == 20
    items, page = _page(client.get(_url(project_id, "/equipment"), params={"limit": 100}))
    assert page["total"] == 20
    assert len({item["code"] for item in items}) == 20


def test_category_management_and_defaults(client: TestClient, project_id: str) -> None:
    defaults = _data(client.get(_url(project_id, "/categories")))
    kinds = {item["kind"] for item in defaults}
    assert {"category", "type", "usage", "status", "unit", "source", "check_type"} <= kinds
    assert {"maintenance_type", "fault_type"} <= kinds
    assert all(item["system"] for item in defaults)

    created = _data(
        client.post(
            _url(project_id, "/categories"),
            json={"kind": "category", "code": "PUMP", "name": "泵送设备"},
        ),
        201,
    )
    assert created["system"] is False
    duplicate = client.post(
        _url(project_id, "/categories"),
        json={"kind": "category", "code": "PUMP", "name": "重复"},
    )
    _error(duplicate, 409)

    updated = _data(
        client.patch(_url(project_id, f"/categories/{created['id']}"), json={"enabled": False})
    )
    assert updated["enabled"] is False
    filtered = _data(client.get(_url(project_id, "/categories"), params={"kind": "fault_type"}))
    assert filtered and all(item["kind"] == "fault_type" for item in filtered)


# ---------------- 4-7 进场与验收 ----------------
def test_entry_registration_and_acceptance_passed(client: TestClient, project_id: str) -> None:
    equipment = _equipment(client, project_id)
    entry = _entry(client, project_id, equipment["id"])
    assert entry["result"] is None
    assert entry["code"].startswith("EQE-")
    pending = _data(client.get(_url(project_id, f"/equipment/{equipment['id']}")))
    assert pending["status"] == "pending_acceptance"

    accepted = _accept_entry(client, project_id, entry["id"])
    assert accepted["result"] == "passed"
    assert accepted["acceptor"] == "李四"
    ready = _data(client.get(_url(project_id, f"/equipment/{equipment['id']}")))
    assert ready["status"] == "idle"
    assert ready["status_events"][-1]["action"] == "entry_accepted"

    again = client.post(
        _url(project_id, f"/entries/{entry['id']}/accept"),
        json={"result": "passed", "acceptor": "李四"},
    )
    _error(again, 409)


def test_entry_acceptance_rejected_requires_reason(client: TestClient, project_id: str) -> None:
    equipment = _equipment(client, project_id)
    entry = _entry(client, project_id, equipment["id"])
    missing = client.post(
        _url(project_id, f"/entries/{entry['id']}/accept"),
        json={"result": "rejected", "acceptor": "李四", "reason": ""},
    )
    _error(missing, 422)

    rejected = _accept_entry(client, project_id, entry["id"], result="rejected")
    assert rejected["result"] == "rejected"
    assert rejected["reason"]
    still = _data(client.get(_url(project_id, f"/equipment/{equipment['id']}")))
    assert still["status"] == "pending_acceptance"


def test_unaccepted_equipment_cannot_be_assigned(client: TestClient, project_id: str) -> None:
    equipment = _equipment(client, project_id)
    response = client.post(
        _url(project_id, "/usages"),
        json={"equipment_id": equipment["id"], "start_date": _days(0).isoformat()},
    )
    _error(response, 409)
    items, page = _page(client.get(_url(project_id, "/usages")))
    assert page["total"] == 0 and items == []


# ---------------- 8-10 分配与使用 ----------------
def test_usage_assignment_and_conflict(client: TestClient, project_id: str) -> None:
    equipment = _ready_equipment(client, project_id)
    usage = _usage(client, project_id, equipment["id"])
    assert usage["status"] == "active"
    assert usage["code"].startswith("EQU-")
    in_use = _data(client.get(_url(project_id, f"/equipment/{equipment['id']}")))
    assert in_use["status"] == "in_use"

    conflict = client.post(
        _url(project_id, "/usages"),
        json={"equipment_id": equipment["id"], "start_date": _days(0).isoformat()},
    )
    message = _error(conflict, 409)
    assert usage["code"] in message


def test_usage_records_workload_and_archive(client: TestClient, project_id: str) -> None:
    equipment = _ready_equipment(client, project_id)
    usage = _usage(client, project_id, equipment["id"])
    _data(
        client.post(
            _url(project_id, f"/usages/{usage['id']}/workloads"),
            json={"hours": "8.5", "shifts": "1", "workload": "开挖 320m³", "operator": "王五"},
        )
    )
    updated = _data(
        client.post(
            _url(project_id, f"/usages/{usage['id']}/workloads"),
            json={"hours": "7.5", "shifts": "1", "workload": "开挖 280m³", "operator": "王五"},
        )
    )
    assert updated["total_hours"] == "16.00"
    assert updated["total_shifts"] == "2.00"
    assert len(updated["workloads"]) == 2

    ended = _data(
        client.post(
            _url(project_id, f"/usages/{usage['id']}/end"),
            json={"end_date": _days(0).isoformat(), "operator": "王五"},
        )
    )
    assert ended["status"] == "ended"
    frozen = client.post(
        _url(project_id, f"/usages/{usage['id']}/workloads"),
        json={"hours": "1", "shifts": "1"},
    )
    _error(frozen, 409)
    idle = _data(client.get(_url(project_id, f"/equipment/{equipment['id']}")))
    assert idle["status"] == "idle"


# ---------------- 11-12 检查 ----------------
def test_check_records_and_results(client: TestClient, project_id: str) -> None:
    equipment = _ready_equipment(client, project_id)
    qualified = _data(
        client.post(
            _url(project_id, "/checks"),
            json={
                "equipment_id": equipment["id"],
                "type": "daily",
                "items": [
                    {"name": "油位", "result": "qualified"},
                    {"name": "仪表", "result": "not_applicable"},
                ],
                "inspector": "张三",
            },
        ),
        201,
    )
    assert qualified["result"] == "qualified"

    missing_issue = client.post(
        _url(project_id, "/checks"),
        json={
            "equipment_id": equipment["id"],
            "type": "special",
            "items": [{"name": "制动", "result": "unqualified"}],
            "inspector": "张三",
        },
    )
    _error(missing_issue, 422)

    unqualified = _data(
        client.post(
            _url(project_id, "/checks"),
            json={
                "equipment_id": equipment["id"],
                "type": "special",
                "items": [{"name": "制动", "result": "unqualified"}],
                "inspector": "张三",
                "issue_description": "制动片磨损超限",
            },
        ),
        201,
    )
    assert unqualified["result"] == "unqualified"
    items, page = _page(client.get(_url(project_id, "/checks"), params={"result": "unqualified"}))
    assert page["total"] == 1 and items[0]["id"] == unqualified["id"]


def test_unqualified_check_generates_repair_request(client: TestClient, project_id: str) -> None:
    equipment = _ready_equipment(client, project_id)
    check = _data(
        client.post(
            _url(project_id, "/checks"),
            json={
                "equipment_id": equipment["id"],
                "type": "periodic",
                "items": [{"name": "液压系统", "result": "unqualified"}],
                "inspector": "张三",
                "issue_description": "液压管接头渗油",
            },
        ),
        201,
    )
    qualified = _data(
        client.post(
            _url(project_id, "/checks"),
            json={
                "equipment_id": equipment["id"],
                "type": "daily",
                "items": [{"name": "油位", "result": "qualified"}],
                "inspector": "张三",
            },
        ),
        201,
    )
    blocked = client.post(
        _url(project_id, f"/checks/{qualified['id']}/convert"),
        json={"target": "fault"},
    )
    _error(blocked, 409)

    converted = _data(
        client.post(
            _url(project_id, f"/checks/{check['id']}/convert"),
            json={"target": "repair", "severity": "major", "fault_type": "hydraulic"},
        )
    )
    assert converted["fault_id"] and converted["repair_id"]
    repairs, page = _page(client.get(_url(project_id, "/repairs")))
    assert page["total"] == 1
    assert repairs[0]["status"] == "reported"
    assert repairs[0]["acceptance_result"] is None
    again = client.post(
        _url(project_id, f"/checks/{check['id']}/convert"), json={"target": "fault"}
    )
    _error(again, 409)


# ---------------- 13-16 保养 ----------------
def test_maintenance_plan_create_and_overdue(client: TestClient, project_id: str) -> None:
    equipment = _ready_equipment(client, project_id)
    plan = _data(
        client.post(
            _url(project_id, "/maintenances"),
            json={
                "equipment_id": equipment["id"],
                "type": "routine",
                "interval_days": 30,
                "planned_date": _days(-5).isoformat(),
                "responsible_person": "张三",
                "items": [{"name": "更换机油"}],
            },
        ),
        201,
    )
    assert plan["status"] == "planned"
    overdue, page = _page(
        client.get(_url(project_id, "/maintenances"), params={"overdue_only": True})
    )
    assert page["total"] == 1
    assert overdue[0]["id"] == plan["id"]
    assert overdue[0]["overdue"] is True
    assert overdue[0]["status_events"][-1]["action"] == "overdue"

    overview = _data(client.get(_url(project_id, "/overview")))
    assert overview["maintenance_due"] == 1
    assert overview["maintenance_overdue"] == 1


def test_maintenance_complete_updates_next_date(client: TestClient, project_id: str) -> None:
    equipment = _ready_equipment(client, project_id)
    plan = _data(
        client.post(
            _url(project_id, "/maintenances"),
            json={
                "equipment_id": equipment["id"],
                "type": "level_one",
                "interval_days": 15,
                "planned_date": _days(-1).isoformat(),
            },
        ),
        201,
    )
    completed = _data(
        client.post(
            _url(project_id, f"/maintenances/{plan['id']}/complete"),
            json={
                "actual_date": _days(0).isoformat(),
                "performer": "赵六",
                "content": "一级保养全项",
                "result": "qualified",
                "cost": "1250.75",
            },
        )
    )
    assert completed["status"] == "completed"
    assert completed["next_planned_date"] == (_days(0) + timedelta(days=15)).isoformat()
    assert completed["cost"] == "1250.75"

    costs, page = _page(client.get(_url(project_id, "/costs"), params={"category": "maintenance"}))
    assert page["total"] == 1
    assert costs[0]["amount"] == "1250.75"


def test_duplicate_maintenance_plan_blocked(client: TestClient, project_id: str) -> None:
    equipment = _ready_equipment(client, project_id)
    payload = {
        "equipment_id": equipment["id"],
        "type": "routine",
        "interval_days": 30,
        "planned_date": _days(5).isoformat(),
    }
    _data(client.post(_url(project_id, "/maintenances"), json=payload), 201)
    _error(client.post(_url(project_id, "/maintenances"), json=payload), 409)


def test_overdue_not_masked_by_plan_date_edit(client: TestClient, project_id: str) -> None:
    equipment = _ready_equipment(client, project_id)
    plan = _data(
        client.post(
            _url(project_id, "/maintenances"),
            json={
                "equipment_id": equipment["id"],
                "type": "routine",
                "interval_days": 30,
                "planned_date": _days(-10).isoformat(),
            },
        ),
        201,
    )
    _page(client.get(_url(project_id, "/maintenances")))
    first = _data(client.get(_url(project_id, f"/equipment/{equipment['id']}/archive")))
    assert first["maintenances"][0]["overdue"] is True
    overdue_events = [
        event for event in first["maintenances"][0]["status_events"] if event["action"] == "overdue"
    ]
    assert len(overdue_events) == 1
    assert overdue_events[0]["note"].startswith("超过计划保养日期")
    assert plan["planned_date"] == _days(-10).isoformat()

    _data(
        client.post(
            _url(project_id, f"/maintenances/{plan['id']}/cancel"),
            json={"operator": "张三", "note": "设备闲置，暂缓保养"},
        )
    )
    warnings = _data(client.get(_url(project_id, "/warnings")))
    assert all(item["source_id"] != plan["id"] for item in warnings)


# ---------------- 17-21 故障与维修 ----------------
def test_fault_registration_and_suspend(client: TestClient, project_id: str) -> None:
    equipment = _ready_equipment(client, project_id)
    usage = _usage(client, project_id, equipment["id"])
    fault = _fault(client, project_id, equipment["id"])
    assert fault["code"].startswith("EQF-")
    assert fault["suspended"] is True

    record = _data(client.get(_url(project_id, f"/equipment/{equipment['id']}")))
    assert record["status"] == "fault"
    usages, _ = _page(client.get(_url(project_id, "/usages")))
    assert usages[0]["status"] == "ended"
    assert usages[0]["id"] == usage["id"]


def test_fault_equipment_cannot_be_assigned(client: TestClient, project_id: str) -> None:
    equipment = _ready_equipment(client, project_id)
    _fault(client, project_id, equipment["id"])
    blocked = client.post(
        _url(project_id, "/usages"),
        json={"equipment_id": equipment["id"], "start_date": _days(0).isoformat()},
    )
    _error(blocked, 409)


def test_repair_state_machine_and_illegal_jump(client: TestClient, project_id: str) -> None:
    equipment = _ready_equipment(client, project_id)
    fault = _fault(client, project_id, equipment["id"])
    repair = _repair(client, project_id, fault["id"])
    assert repair["status"] == "reported"

    skip = client.post(
        _url(project_id, f"/repairs/{repair['id']}/finish"),
        json={"content": "直接完成", "cost": "100"},
    )
    _error(skip, 409)

    assigned = _data(
        client.post(
            _url(project_id, f"/repairs/{repair['id']}/assign"),
            json={"repair_unit": "设备维修中心", "operator": "李四"},
        )
    )
    assert assigned["status"] == "assigned"
    started = _data(
        client.post(
            _url(project_id, f"/repairs/{repair['id']}/start"),
            json={"repairer": "赵六", "operator": "李四"},
        )
    )
    assert started["status"] == "repairing"
    started_eq = _data(client.get(_url(project_id, f"/equipment/{equipment['id']}")))
    assert started_eq["status"] == "maintenance"

    finished = _data(
        client.post(
            _url(project_id, f"/repairs/{repair['id']}/finish"),
            json={"content": "更换密封件", "cost": "8600.50", "operator": "赵六"},
        )
    )
    assert finished["status"] == "pending_acceptance"
    assert finished["cost"] == "8600.50"
    assert [event["to_status"] for event in finished["status_events"]] == [
        "assigned",
        "repairing",
        "pending_acceptance",
    ]


def test_repair_acceptance_passed_and_rejected(client: TestClient, project_id: str) -> None:
    equipment = _ready_equipment(client, project_id)
    fault = _fault(client, project_id, equipment["id"])
    pending = _repair_to_pending(client, project_id, fault["id"])

    no_reason = client.post(
        _url(project_id, f"/repairs/{pending['id']}/accept"),
        json={"result": "rejected", "acceptor": "李四"},
    )
    _error(no_reason, 422)

    rejected = _data(
        client.post(
            _url(project_id, f"/repairs/{pending['id']}/accept"),
            json={"result": "rejected", "acceptor": "李四", "reason": "试运行仍有异响"},
        )
    )
    assert rejected["status"] == "returned"
    still = _data(client.get(_url(project_id, f"/equipment/{equipment['id']}")))
    assert still["status"] == "maintenance"

    _data(
        client.post(
            _url(project_id, f"/repairs/{pending['id']}/assign"),
            json={"repair_unit": "设备维修中心", "operator": "李四"},
        )
    )
    _data(
        client.post(
            _url(project_id, f"/repairs/{pending['id']}/start"),
            json={"repairer": "赵六", "operator": "李四"},
        )
    )
    _data(
        client.post(
            _url(project_id, f"/repairs/{pending['id']}/finish"),
            json={"content": "二次处理", "cost": "500.00", "operator": "赵六"},
        )
    )
    passed = _data(
        client.post(
            _url(project_id, f"/repairs/{pending['id']}/accept"),
            json={"result": "passed", "acceptor": "李四", "opinion": "试运行正常"},
        )
    )
    assert passed["status"] == "completed"
    restored = _data(client.get(_url(project_id, f"/equipment/{equipment['id']}")))
    assert restored["status"] == "idle"
    assert [event["action"] for event in passed["status_events"]].count("finish") == 2


def test_unaccepted_repair_cannot_restore_usage(client: TestClient, project_id: str) -> None:
    equipment = _ready_equipment(client, project_id)
    fault = _fault(client, project_id, equipment["id"])
    _repair_to_pending(client, project_id, fault["id"])
    blocked = client.post(
        _url(project_id, "/usages"),
        json={"equipment_id": equipment["id"], "start_date": _days(0).isoformat()},
    )
    _error(blocked, 409)


# ---------------- 22-24 调拨与退场 ----------------
def test_transfer_record(client: TestClient, project_id: str) -> None:
    other = _new_project(client, "P-EQP-002")
    equipment = _ready_equipment(client, project_id)
    transfer = _data(
        client.post(
            _url(project_id, "/transfers"),
            json={
                "equipment_id": equipment["id"],
                "to_project_id": other,
                "reason": "支援二期土方",
                "transfer_date": _days(0).isoformat(),
                "from_responsible": "张三",
                "to_responsible": "孙七",
            },
        ),
        201,
    )
    assert transfer["status"] == "pending"
    assert transfer["code"].startswith("EQT-")

    accepted = _data(
        client.post(
            _url(project_id, f"/transfers/{transfer['id']}/accept"),
            json={"result": "passed", "acceptor": "孙七", "opinion": "设备状态良好"},
        )
    )
    assert accepted["status"] == "accepted"
    record = _data(client.get(_url(project_id, f"/equipment/{equipment['id']}")))
    assert record["responsible_person"] == "孙七"
    assert record["status_events"][-1]["action"] == "transfer_out"


def test_transfer_blocked_by_active_usage(client: TestClient, project_id: str) -> None:
    other = _new_project(client, "P-EQP-003")
    equipment = _ready_equipment(client, project_id)
    _usage(client, project_id, equipment["id"])
    blocked = client.post(
        _url(project_id, "/transfers"),
        json={
            "equipment_id": equipment["id"],
            "to_project_id": other,
            "reason": "调拨",
            "transfer_date": _days(0).isoformat(),
        },
    )
    _error(blocked, 409)


def test_exit_preconditions_and_after_exit_blocked(client: TestClient, project_id: str) -> None:
    equipment = _ready_equipment(client, project_id)
    usage = _usage(client, project_id, equipment["id"])
    blocked = client.post(
        _url(project_id, "/exits"),
        json={
            "equipment_id": equipment["id"],
            "reason": "工程完工",
            "exit_date": _days(0).isoformat(),
        },
    )
    _error(blocked, 409)
    _data(
        client.post(
            _url(project_id, f"/usages/{usage['id']}/end"),
            json={"end_date": _days(0).isoformat(), "operator": "王五"},
        )
    )
    exit_record = _data(
        client.post(
            _url(project_id, "/exits"),
            json={
                "equipment_id": equipment["id"],
                "reason": "工程完工",
                "exit_date": _days(0).isoformat(),
                "responsible_person": "张三",
                "items": [{"name": "退场检查", "result": "qualified"}],
            },
        ),
        201,
    )
    assert exit_record["status"] == "pending"
    approved = _data(
        client.post(
            _url(project_id, f"/exits/{exit_record['id']}/accept"),
            json={"result": "passed", "acceptor": "李四", "opinion": "资料齐全"},
        )
    )
    assert approved["status"] == "approved"
    returned = _data(client.get(_url(project_id, f"/equipment/{equipment['id']}")))
    assert returned["status"] == "returned"

    assign = client.post(
        _url(project_id, "/usages"),
        json={"equipment_id": equipment["id"], "start_date": _days(0).isoformat()},
    )
    _error(assign, 409)
    edit = client.patch(_url(project_id, f"/equipment/{equipment['id']}"), json={"name": "改名"})
    _error(edit, 409)
    archive = _data(client.get(_url(project_id, f"/equipment/{equipment['id']}/archive")))
    assert archive["equipment"]["status"] == "returned"
    assert archive["exits"][0]["status"] == "approved"
    assert len(archive["usages"]) == 1


# ---------------- 25-26 金额与统计 ----------------
def test_decimal_money_calculation(client: TestClient, project_id: str) -> None:
    equipment = _ready_equipment(client, project_id, original_value="0.1")
    for amount in ("0.1", "0.2"):
        _data(
            client.post(
                _url(project_id, "/costs"),
                json={
                    "equipment_id": equipment["id"],
                    "category": "lease",
                    "amount": amount,
                    "occurred_on": _days(-1).isoformat(),
                },
            ),
            201,
        )
    costs = _data(client.get(_url(project_id, "/costs"), params={"category": "lease"}))
    assert [item["amount"] for item in costs] == ["0.20", "0.10"]
    stats = _data(client.get(_url(project_id, "/statistics")))
    assert stats["by_category_cost"][0]["amount"] == "0.30"
    assert stats["overview"]["total_cost"] == "0.30"

    invalid = client.post(
        _url(project_id, "/costs"),
        json={
            "equipment_id": equipment["id"],
            "category": "lease",
            "amount": "0",
            "occurred_on": _days(0).isoformat(),
        },
    )
    _error(invalid, 422)


def test_cost_statistics(client: TestClient, project_id: str) -> None:
    owned = _ready_equipment(client, project_id)
    leased = _ready_equipment(client, project_id, name="租赁塔吊", category="LIFT", source="leased")
    _data(
        client.post(
            _url(project_id, "/costs"),
            json={
                "equipment_id": leased["id"],
                "category": "lease",
                "amount": "32000.00",
                "occurred_on": _days(-3).isoformat(),
            },
        ),
        201,
    )
    fault = _fault(client, project_id, owned["id"])
    _repair_to_pending(client, project_id, fault["id"])

    stats = _data(client.get(_url(project_id, "/statistics")))
    categories = {item["key"]: item["amount"] for item in stats["by_category_cost"]}
    assert categories["lease"] == "32000.00"
    assert categories["repair"] == "8600.50"
    sources = {item["key"]: item["amount"] for item in stats["by_source_cost"]}
    assert sources["leased"] == "32000.00"
    assert sources["owned"] == "8600.50"
    by_equipment = {item["equipment_id"]: item for item in stats["by_equipment"]}
    assert by_equipment[owned["id"]]["repair_cost"] == "8600.50"
    assert by_equipment[leased["id"]]["lease_cost"] == "32000.00"
    assert len(stats["monthly_trend"]) == 6
    assert stats["overview"]["repair_cost"] == "8600.50"


# ---------------- 27 档案历史 ----------------
def test_equipment_archive_history(client: TestClient, project_id: str) -> None:
    equipment = _ready_equipment(client, project_id)
    usage = _usage(client, project_id, equipment["id"])
    _data(
        client.post(
            _url(project_id, f"/usages/{usage['id']}/end"),
            json={"end_date": _days(0).isoformat(), "operator": "王五"},
        )
    )
    _data(
        client.post(
            _url(project_id, "/checks"),
            json={
                "equipment_id": equipment["id"],
                "type": "daily",
                "items": [{"name": "油位", "result": "qualified"}],
                "inspector": "张三",
            },
        ),
        201,
    )
    archive = _data(client.get(_url(project_id, f"/equipment/{equipment['id']}/archive")))
    assert archive["equipment"]["id"] == equipment["id"]
    assert len(archive["entries"]) == 1
    assert len(archive["usages"]) == 1
    assert len(archive["checks"]) == 1
    assert archive["total_cost"] == "0.00"
    assert [event["action"] for event in archive["equipment"]["status_events"]] == [
        "entry_accepted",
        "assign",
        "usage_end",
    ]

    entries, page = _page(client.get(_url(project_id, "/archive"), params={"kind": "check"}))
    assert page["total"] == 1 and entries[0]["kind"] == "check"


# ---------------- 28 项目隔离 ----------------
def test_project_isolation(client: TestClient, project_id: str) -> None:
    other = _new_project(client, "P-EQP-004")
    equipment = _ready_equipment(client, project_id)
    items, page = _page(client.get(_url(other, "/equipment")))
    assert page["total"] == 0 and items == []
    missing = client.get(_url(other, f"/equipment/{equipment['id']}"))
    _error(missing, 404)
    cross = client.post(
        _url(other, "/usages"),
        json={"equipment_id": equipment["id"], "start_date": _days(0).isoformat()},
    )
    _error(cross, 404)
    unknown = client.get(f"{BASE}/not-a-project/equipment/overview")
    _error(unknown, 404)


# ---------------- 30 幂等键 ----------------
def test_idempotency_keys(client: TestClient, project_id: str) -> None:
    payload = {"name": "汽车吊", "category": "LIFT", "idempotency_key": "eqp-idem-1"}
    first = _data(client.post(_url(project_id, "/equipment"), json=payload), 201)
    second = _data(client.post(_url(project_id, "/equipment"), json=payload), 201)
    assert first["id"] == second["id"]
    _items, page = _page(client.get(_url(project_id, "/equipment")))
    assert page["total"] == 1

    entry_payload = {
        "equipment_id": first["id"],
        "entry_date": _days(0).isoformat(),
        "idempotency_key": "entry-idem-1",
    }
    entry_a = _data(client.post(_url(project_id, "/entries"), json=entry_payload), 201)
    entry_b = _data(client.post(_url(project_id, "/entries"), json=entry_payload), 201)
    assert entry_a["id"] == entry_b["id"]


# ---------------- 32 失败无部分写入 ----------------
def test_failed_write_leaves_no_partial_state(client: TestClient, project_id: str) -> None:
    equipment = _ready_equipment(client, project_id)
    blocked = client.post(
        _url(project_id, "/maintenances"),
        json={
            "equipment_id": equipment["id"],
            "type": "routine",
            "interval_days": 30,
            "planned_date": _days(3).isoformat(),
        },
    )
    _data(blocked, 201)
    failed = client.post(
        _url(project_id, "/maintenances"),
        json={
            "equipment_id": equipment["id"],
            "type": "level_two",
            "interval_days": 60,
            "planned_date": _days(9).isoformat(),
        },
    )
    _error(failed, 409)
    items, page = _page(client.get(_url(project_id, "/maintenances")))
    assert page["total"] == 1
    assert items[0]["type"] == "routine"

    bad_usage = client.post(
        _url(project_id, "/usages"),
        json={
            "equipment_id": equipment["id"],
            "start_date": _days(0).isoformat(),
            "planned_end_date": _days(-5).isoformat(),
        },
    )
    _error(bad_usage, 422)
    record = _data(client.get(_url(project_id, f"/equipment/{equipment['id']}")))
    assert record["status"] == "idle"
    assert len(record["status_events"]) == 1


# ---------------- 33 预警可追溯 ----------------
def test_warnings_are_traceable(client: TestClient, project_id: str) -> None:
    overdue = _ready_equipment(client, project_id)
    _data(
        client.post(
            _url(project_id, "/maintenances"),
            json={
                "equipment_id": overdue["id"],
                "type": "routine",
                "interval_days": 30,
                "planned_date": _days(-3).isoformat(),
            },
        ),
        201,
    )
    _data(
        client.post(
            _url(project_id, "/check-plans"),
            json={
                "equipment_id": overdue["id"],
                "type": "periodic",
                "interval_days": 7,
                "next_due": _days(-2).isoformat(),
            },
        ),
        201,
    )
    faulted = _ready_equipment(client, project_id, name="故障挖机")
    _fault(client, project_id, faulted["id"])

    warnings = _data(client.get(_url(project_id, "/warnings")))
    types = {item["type"] for item in warnings}
    assert {"maintenance_overdue", "inspection_overdue", "fault"} <= types
    for item in warnings:
        assert item["rule"] and item["trigger"]
        assert item["source_kind"] and item["source_id"] and item["source_code"]
        assert item["equipment_id"] and item["equipment_code"]
    maintenance = next(item for item in warnings if item["type"] == "maintenance_overdue")
    assert maintenance["overdue_days"] == 3
    assert maintenance["source_code"].startswith("EQM-")
    assert maintenance["due_date"] == _days(-3).isoformat()


def test_overview_statistics_fields(client: TestClient, project_id: str) -> None:
    in_use = _ready_equipment(client, project_id)
    _usage(client, project_id, in_use["id"])
    _ready_equipment(client, project_id, name="闲置压路机", category="EARTH")
    _equipment(client, project_id, name="待验收装载机", category="EARTH")

    overview = _data(client.get(_url(project_id, "/overview")))
    assert overview["total"] == 3
    assert overview["on_site"] == 3
    assert overview["in_use"] == 1
    assert overview["idle"] == 1
    assert overview["pending_acceptance"] == 1
    assert overview["utilization_rate"] == "33.33"
    assert overview["fault_rate"] == "0.00"
    assert overview["by_status"]["in_use"] == 1
    categories = {item["key"]: item for item in overview["by_category"]}
    assert categories["EARTH"]["label"] == "土方机械"
    assert categories["EARTH"]["count"] == 3
    assert overview["as_of"] == _days(0).isoformat()
