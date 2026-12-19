"""施工日志设备投入 ↔ 设备档案双向只读联动专项测试（P1-INTEGRATION-008）。

全部通过真实 InMemoryRepository 与真实 create_app() 装配验证，不依赖 Mock。
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from decimal import Decimal
from typing import Any

from fastapi.testclient import TestClient

BASE = "/api/v1"
DEADLOCK_TIMEOUT = 20.0


def _num(value: object) -> Decimal:
    return Decimal(str(value))


def _headers() -> dict[str, str]:
    return {}


def _make_project(client: TestClient, code: str, name: str) -> str:
    r = client.post(f"{BASE}/projects", json={"code": code, "name": name}, headers=_headers())
    assert r.status_code == 201, r.text
    return r.json()["data"]["id"]


def _make_equipment(client: TestClient, project_id: str, name: str) -> str:
    r = client.post(
        f"{BASE}/projects/{project_id}/equipment/equipment",
        json={"name": name, "category": "机械"},
        headers=_headers(),
    )
    assert r.status_code == 201, r.text
    return r.json()["data"]["id"]


def _make_log(client: TestClient, project_id: str, **overrides: object) -> str:
    payload = {
        "log_date": "2026-01-05",
        "weather": "晴",
        "construction_location": "A区",
        "construction_team": "设备班",
        "title": "设备联动日志",
        "overview": "正常施工",
        "supervisor_note": "现场记录",
        **overrides,
    }
    r = client.post(f"{BASE}/site-logs/{project_id}/logs", json=payload, headers=_headers())
    assert r.status_code == 201, r.text
    return r.json()["data"]["id"]


def _set_records(
    client: TestClient, project_id: str, log_id: str, items: list[dict[str, Any]]
) -> Any:
    return client.put(
        f"{BASE}/site-logs/{project_id}/logs/{log_id}/equipment-records",
        json=items,
        headers=_headers(),
    )


def _item(equipment_id: str | None = None, **overrides: object) -> dict[str, Any]:
    return {
        "equipment_id": equipment_id,
        "equipment_name": "塔吊1号",
        "equipment_no": "EQ-001",
        "usage_location": "A区",
        "machine_shift": "2",
        "usage_hours": "8",
        "work_status": "正常",
        "fault_status": "无",
        "remark": "现场快照",
        **overrides,
    }


def _detail(client: TestClient, project_id: str, equipment_id: str) -> dict[str, Any]:
    r = client.get(
        f"{BASE}/projects/{project_id}/equipment/equipment/{equipment_id}", headers=_headers()
    )
    assert r.status_code == 200, r.text
    return r.json()["data"]


def _archive(client: TestClient, project_id: str, equipment_id: str) -> dict[str, Any]:
    r = client.get(
        f"{BASE}/projects/{project_id}/equipment/equipment/{equipment_id}/archive",
        headers=_headers(),
    )
    assert r.status_code == 200, r.text
    return r.json()["data"]


def _list(client: TestClient, project_id: str, suffix: str) -> list[dict[str, Any]]:
    r = client.get(f"{BASE}/projects/{project_id}/equipment/{suffix}", headers=_headers())
    assert r.status_code == 200, r.text
    return r.json()["data"]


def test_link_same_project_equipment(client: TestClient) -> None:
    p = _make_project(client, "EQSL01", "联动项目01")
    equipment = _make_equipment(client, p, "塔吊1号")
    log = _make_log(client, p)
    r = _set_records(client, p, log, [_item(equipment)])
    assert r.status_code == 200, r.text
    assert r.json()["data"]["equipment_records"][0]["equipment_id"] == equipment


def test_equipment_detail_reverse_lookup(client: TestClient) -> None:
    p = _make_project(client, "EQSL02", "联动项目02")
    equipment = _make_equipment(client, p, "挖掘机1号")
    log = _make_log(client, p, construction_location="B区")
    log_no = client.get(
        f"{BASE}/site-logs/{p}/logs/{log}", headers=_headers()
    ).json()["data"]["log_no"]
    _set_records(client, p, log, [_item(equipment, equipment_name="挖掘机1号")])
    usage = _detail(client, p, equipment)["site_log_usages"][0]
    assert usage["site_log_id"] == log
    assert usage["log_no"] == log_no
    assert usage["construction_location"] == "B区"
    assert usage["equipment_id"] == equipment
    assert usage["equipment_name"] == "挖掘机1号"
    assert _num(usage["machine_shift"]) == Decimal("2")
    assert _num(usage["usage_hours"]) == Decimal("8")
    assert usage["work_status"] == "正常"
    assert usage["fault_status"] == "无"
    assert usage["remark"] == "现场快照"
    assert _archive(client, p, equipment)["equipment"]["site_log_usages"] == [usage]


def test_multiple_logs_same_equipment(client: TestClient) -> None:
    p = _make_project(client, "EQSL03", "联动项目03")
    equipment = _make_equipment(client, p, "泵车1号")
    log1 = _make_log(client, p, log_no="LOG-EQ-003A")
    log2 = _make_log(client, p, log_no="LOG-EQ-003B")
    _set_records(client, p, log1, [_item(equipment, machine_shift="1")])
    _set_records(client, p, log2, [_item(equipment, machine_shift="3")])
    usages = _detail(client, p, equipment)["site_log_usages"]
    assert {u["site_log_id"] for u in usages} == {log1, log2}
    assert {_num(u["machine_shift"]) for u in usages} == {Decimal("1"), Decimal("3")}


def test_multiple_equipment_not_mixed(client: TestClient) -> None:
    p = _make_project(client, "EQSL04", "联动项目04")
    eq1 = _make_equipment(client, p, "设备甲")
    eq2 = _make_equipment(client, p, "设备乙")
    log = _make_log(client, p)
    _set_records(
        client,
        p,
        log,
        [_item(eq1, equipment_name="设备甲"), _item(eq2, equipment_name="设备乙")],
    )
    assert [u["equipment_id"] for u in _detail(client, p, eq1)["site_log_usages"]] == [eq1]
    assert [u["equipment_id"] for u in _detail(client, p, eq2)["site_log_usages"]] == [eq2]


def test_free_text_not_attributed(client: TestClient) -> None:
    p = _make_project(client, "EQSL05", "联动项目05")
    equipment = _make_equipment(client, p, "文本设备")
    log = _make_log(client, p)
    r = _set_records(
        client,
        p,
        log,
        [_item(None, equipment_name="文本设备", equipment_no="EQ-001")],
    )
    assert r.status_code == 200, r.text
    assert _detail(client, p, equipment)["site_log_usages"] == []


def test_project_isolation(client: TestClient) -> None:
    p1 = _make_project(client, "EQSL06A", "日志项目06")
    p2 = _make_project(client, "EQSL06B", "设备项目06")
    eq1 = _make_equipment(client, p1, "项目甲设备")
    eq2 = _make_equipment(client, p2, "项目乙设备")
    log1 = _make_log(client, p1)
    log2 = _make_log(client, p2)
    _set_records(client, p1, log1, [_item(eq1)])
    _set_records(client, p2, log2, [_item(eq2)])
    usages = _detail(client, p1, eq1)["site_log_usages"]
    assert {u["site_log_id"] for u in usages} == {log1}
    r = client.get(
        f"{BASE}/projects/{p1}/equipment/equipment/{eq2}", headers=_headers()
    )
    assert r.status_code == 404, r.text


def test_update_record_refreshes_summary(client: TestClient) -> None:
    p = _make_project(client, "EQSL07", "联动项目07")
    equipment = _make_equipment(client, p, "更新设备")
    log = _make_log(client, p)
    _set_records(client, p, log, [_item(equipment, machine_shift="2", remark="旧备注")])
    assert _detail(client, p, equipment)["site_log_usages"][0]["remark"] == "旧备注"
    _set_records(client, p, log, [_item(equipment, machine_shift="4", remark="新备注")])
    usages = _detail(client, p, equipment)["site_log_usages"]
    assert len(usages) == 1
    assert _num(usages[0]["machine_shift"]) == Decimal("4")
    assert usages[0]["remark"] == "新备注"


def test_unlink_removes_summary(client: TestClient) -> None:
    p = _make_project(client, "EQSL08", "联动项目08")
    equipment = _make_equipment(client, p, "解除设备")
    log = _make_log(client, p)
    _set_records(client, p, log, [_item(equipment)])
    assert len(_detail(client, p, equipment)["site_log_usages"]) == 1
    r = _set_records(client, p, log, [_item(None, equipment_name="自由文本")])
    assert r.status_code == 200, r.text
    assert _detail(client, p, equipment)["site_log_usages"] == []


def test_does_not_touch_formal_usage_ledger(client: TestClient) -> None:
    p = _make_project(client, "EQSL09", "联动项目09")
    equipment = _make_equipment(client, p, "台账设备")
    before = _list(client, p, "usages")
    log = _make_log(client, p)
    _set_records(client, p, log, [_item(equipment, machine_shift="5", usage_hours="10")])
    assert _list(client, p, "usages") == before


def test_does_not_touch_profile_maintenance_or_costs(client: TestClient) -> None:
    p = _make_project(client, "EQSL10", "联动项目10")
    equipment = _make_equipment(client, p, "档案设备")
    profile_before = _detail(client, p, equipment)
    archive_before = _archive(client, p, equipment)
    log = _make_log(client, p)
    _set_records(client, p, log, [_item(equipment)])
    profile_after = _detail(client, p, equipment)
    archive_after = _archive(client, p, equipment)
    assert profile_after.pop("site_log_usages") != profile_before.pop("site_log_usages")
    assert profile_after == profile_before
    after_usages = archive_after["equipment"].pop("site_log_usages")
    before_usages = archive_before["equipment"].pop("site_log_usages")
    assert before_usages == []
    assert len(after_usages) == 1
    assert after_usages[0]["site_log_id"] == log
    for key in ("usages", "maintenances", "costs", "total_cost"):
        assert archive_after[key] == archive_before[key]


def test_concurrent_write_and_detail_no_deadlock(client: TestClient) -> None:
    p = _make_project(client, "EQSL11", "联动项目11")
    equipment = _make_equipment(client, p, "并发设备")
    log = _make_log(client, p)

    def write() -> None:
        r = _set_records(client, p, log, [_item(equipment, machine_shift="2")])
        assert r.status_code == 200, r.text

    def read() -> None:
        r = client.get(
            f"{BASE}/projects/{p}/equipment/equipment/{equipment}", headers=_headers()
        )
        assert r.status_code == 200, r.text

    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(write if i % 2 else read) for i in range(24)]
        for future in futures:
            try:
                future.result(timeout=DEADLOCK_TIMEOUT)
            except FutureTimeout as exc:
                raise AssertionError("并发读写发生死锁或超时") from exc


def test_returned_summary_is_deep_copy(client: TestClient) -> None:
    p = _make_project(client, "EQSL12", "联动项目12")
    equipment = _make_equipment(client, p, "深拷贝设备")
    log = _make_log(client, p)
    _set_records(client, p, log, [_item(equipment, remark="原始备注")])
    first = _detail(client, p, equipment)["site_log_usages"]
    first[0]["remark"] = "被外部篡改"
    first[0]["machine_shift"] = "999"
    second = _detail(client, p, equipment)["site_log_usages"]
    assert second[0]["remark"] == "原始备注"
    assert _num(second[0]["machine_shift"]) == Decimal("2")
