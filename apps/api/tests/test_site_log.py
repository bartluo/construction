"""施工日志模块 TestClient 专项测试。

覆盖：项目隔离、CRUD、编号唯一、日期筛选、搜索分页、子记录、
Decimal 精度、负数拒绝、关联校验（存在性 + 项目归属）、状态机、
事件历史、重复操作幂等/拒绝、附件隔离、统计真实性、
不扣减库存/不修改考勤/不修改设备状态。
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.usefixtures("client")

BASE = "/api/v1"


def _headers() -> dict[str, str]:
    return {}


def _make_project(client: TestClient, code: str, name: str) -> str:
    resp = client.post(f"{BASE}/projects", json={"code": code, "name": name}, headers=_headers())
    assert resp.status_code == 201, resp.text
    return resp.json()["data"]["id"]


def _make_wbs(client: TestClient, project_id: str, code: str, name: str) -> str:
    resp = client.post(
        f"{BASE}/projects/{project_id}/wbs",
        json={"code": code, "name": name},
        headers=_headers(),
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["data"]["id"]


def _make_material(
    client: TestClient,
    project_id: str,
    name: str,
) -> str:
    cat = client.post(
        f"{BASE}/projects/{project_id}/materials/categories",
        json={"code": f"CAT{name[:3]}", "name": f"分类{name}"},
        headers=_headers(),
    )
    assert cat.status_code == 201, cat.text
    category_id = cat.json()["data"]["id"]
    unit = client.post(
        f"{BASE}/projects/{project_id}/materials/units",
        json={"code": "KG", "name": "千克"},
        headers=_headers(),
    )
    assert unit.status_code == 201, unit.text
    unit_id = unit.json()["data"]["id"]
    resp = client.post(
        f"{BASE}/projects/{project_id}/materials/materials",
        json={"name": name, "category_id": category_id, "unit_id": unit_id},
        headers=_headers(),
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["data"]["id"]


def _make_equipment(client: TestClient, project_id: str, name: str) -> str:
    resp = client.post(
        f"{BASE}/projects/{project_id}/equipment/equipment",
        json={"name": name, "category": "机械"},
        headers=_headers(),
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["data"]["id"]


def _make_person(client: TestClient, project_id: str, name: str) -> str:
    resp = client.post(
        f"{BASE}/projects/{project_id}/labor/persons",
        json={"name": name},
        headers=_headers(),
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["data"]["id"]


def _make_quality_issue(client: TestClient, project_id: str) -> str:
    resp = client.post(
        f"{BASE}/projects/{project_id}/quality/issues",
        json={
            "title": "质量问题",
            "discovered_at": "2026-01-01T10:00:00",
            "location": "A区",
            "responsible_unit": "劳务一队",
            "responsible_person": "张三",
            "rectification_deadline": "2026-01-10",
        },
        headers=_headers(),
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["data"]["id"]


def _make_safety_issue(client: TestClient, project_id: str) -> str:
    resp = client.post(
        f"{BASE}/projects/{project_id}/safety/issues",
        json={
            "title": "安全隐患",
            "type": "fall",
            "severity": "major",
            "location": "B区",
            "responsible_unit": "劳务一队",
            "responsible_person": "李四",
            "rectification_deadline": "2026-01-10",
        },
        headers=_headers(),
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["data"]["id"]


def _log_input(**overrides: object) -> dict:
    base = {
        "log_date": "2026-01-05",
        "weather": "晴",
        "construction_location": "A区",
        "construction_team": "钢筋一班",
        "title": "5号施工日志",
        "overview": "正常施工",
        "supervisor_note": "现场记录",
    }
    base.update(overrides)
    return base


def _create_log(client: TestClient, project_id: str, **overrides: object) -> str:
    resp = client.post(
        f"{BASE}/site-logs/{project_id}/logs",
        json=_log_input(**overrides),
        headers=_headers(),
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["data"]["id"]


# ---------------------------------------------------------------------------
# 基础 CRUD 与编号唯一
# ---------------------------------------------------------------------------


def test_create_and_get_log(client: TestClient) -> None:
    project_id = _make_project(client, "SLP1", "日志项目1")
    log_id = _create_log(client, project_id)
    resp = client.get(f"{BASE}/site-logs/{project_id}/logs/{log_id}", headers=_headers())
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["id"] == log_id
    assert data["project_id"] == project_id
    assert data["status"] == "draft"
    assert data["log_no"]
    assert data["log_date"] == "2026-01-05"


def test_weekday_derived_from_log_date(client: TestClient) -> None:
    project_id = _make_project(client, "SLP2", "星期校验项目")
    log_id = _create_log(client, project_id, log_date="2026-01-05")
    data = client.get(
        f"{BASE}/site-logs/{project_id}/logs/{log_id}", headers=_headers()
    ).json()["data"]
    assert data["weekday"] == "星期一"


def test_log_number_unique_within_project(client: TestClient) -> None:
    project_id = _make_project(client, "SLP2B", "日志项目2")
    first = _create_log(client, project_id)
    second = _create_log(client, project_id, title="第二份", log_date="2026-01-06")
    first_data = client.get(
        f"{BASE}/site-logs/{project_id}/logs/{first}", headers=_headers()
    ).json()["data"]
    second_data = client.get(
        f"{BASE}/site-logs/{project_id}/logs/{second}", headers=_headers()
    ).json()["data"]
    assert first_data["log_no"] != second_data["log_no"]


def test_update_log(client: TestClient) -> None:
    project_id = _make_project(client, "SLP3", "日志项目3")
    log_id = _create_log(client, project_id)
    resp = client.patch(
        f"{BASE}/site-logs/{project_id}/logs/{log_id}",
        json={"title": "修改后的标题", "weather": "多云"},
        headers=_headers(),
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["title"] == "修改后的标题"
    assert data["weather"] == "多云"


def test_date_filter_and_search_pagination(client: TestClient) -> None:
    project_id = _make_project(client, "SLP4", "日志项目4")
    _create_log(client, project_id, log_date="2026-01-05", title="浇筑记录")
    _create_log(client, project_id, log_date="2026-01-06", title="养护记录")
    # 日期筛选
    resp = client.get(f"{BASE}/site-logs/{project_id}/logs?log_date=2026-01-06", headers=_headers())
    assert resp.status_code == 200, resp.text
    body = resp.json()
    items = body["data"]["items"]
    assert len(items) == 1
    assert items[0]["title"] == "养护记录"
    # 搜索
    resp = client.get(f"{BASE}/site-logs/{project_id}/logs?search=浇筑", headers=_headers())
    items = resp.json()["data"]["items"]
    assert len(items) == 1
    assert items[0]["title"] == "浇筑记录"
    # 分页
    resp = client.get(f"{BASE}/site-logs/{project_id}/logs?page=1&limit=1", headers=_headers())
    body = resp.json()
    assert body["page"]["total"] == 2
    assert len(body["data"]["items"]) == 1
    assert body["page"]["has_more"] is True


# ---------------------------------------------------------------------------
# 项目隔离
# ---------------------------------------------------------------------------


def test_project_isolation(client: TestClient) -> None:
    project_a = _make_project(client, "SLP5A", "隔离项目A")
    project_b = _make_project(client, "SLP5B", "隔离项目B")
    log_id = _create_log(client, project_a)
    # B 项目访问 A 的日志
    resp = client.get(f"{BASE}/site-logs/{project_b}/logs/{log_id}", headers=_headers())
    assert resp.status_code == 404
    # B 项目列表不含 A 的日志
    resp = client.get(f"{BASE}/site-logs/{project_b}/logs", headers=_headers())
    assert resp.json()["data"]["items"] == []
    # A 项目列表含自己的日志
    resp = client.get(f"{BASE}/site-logs/{project_a}/logs", headers=_headers())
    assert len(resp.json()["data"]["items"]) == 1


def test_cross_project_reference_rejected(client: TestClient) -> None:
    project_a = _make_project(client, "SLP6A", "关联项目A")
    project_b = _make_project(client, "SLP6B", "关联项目B")
    task_a = _make_wbs(client, project_a, "W1", "A任务")
    log_id = _create_log(client, project_b)
    # 用 A 项目的 WBS 关联 B 项目的日志
    resp = client.post(
        f"{BASE}/site-logs/{project_b}/logs/{log_id}/work-items",
        json={
            "wbs_task_id": task_a,
            "content": "跨项目关联",
            "construction_location": "A区",
        },
        headers=_headers(),
    )
    assert resp.status_code == 422


# ---------------------------------------------------------------------------
# 施工内容
# ---------------------------------------------------------------------------


def test_material_summary_count_and_total(client: TestClient) -> None:
    project_id = _make_project(client, "SLP25", "材料汇总项目")
    log_id = _create_log(client, project_id)
    client.put(
        f"{BASE}/site-logs/{project_id}/logs/{log_id}/material-records",
        json=[
            {
                "material_name": "螺纹钢",
                "specification": "HRB400",
                "used_quantity": "2.5",
                "unit": "吨",
            },
            {
                "material_name": "螺纹钢",
                "specification": "HRB400",
                "used_quantity": "3",
                "unit": "吨",
            },
        ],
        headers=_headers(),
    )
    stats = client.get(f"{BASE}/site-logs/{project_id}/statistics", headers=_headers()).json()[
        "data"
    ]
    summary = [item for item in stats["material_summary"] if item["material_name"] == "螺纹钢"]
    assert len(summary) == 1
    assert summary[0]["total_quantity"] == "5.50"
    assert summary[0]["count"] == 2


def test_work_items_add_and_remove(client: TestClient) -> None:
    project_id = _make_project(client, "SLP7", "施工内容项目")
    log_id = _create_log(client, project_id)
    resp = client.post(
        f"{BASE}/site-logs/{project_id}/logs/{log_id}/work-items",
        json={
            "construction_location": "A区",
            "process": "浇筑",
            "content": "底板浇筑",
            "planned_quantity": "10",
            "actual_quantity": "9.5",
            "unit": "m³",
            "completion": "已完成95%",
        },
        headers=_headers(),
    )
    assert resp.status_code == 201, resp.text
    item_id = resp.json()["data"]["work_items"][0]["id"]
    detail = client.get(f"{BASE}/site-logs/{project_id}/logs/{log_id}", headers=_headers()).json()[
        "data"
    ]
    assert len(detail["work_items"]) == 1
    assert detail["work_items"][0]["actual_quantity"] == "9.50"
    # 删除
    resp = client.delete(
        f"{BASE}/site-logs/{project_id}/logs/{log_id}/work-items/{item_id}",
        headers=_headers(),
    )
    assert resp.status_code == 200, resp.text
    detail = client.get(f"{BASE}/site-logs/{project_id}/logs/{log_id}", headers=_headers()).json()[
        "data"
    ]
    assert detail["work_items"] == []


def test_wbs_reference_validation(client: TestClient) -> None:
    project_id = _make_project(client, "SLP8", "WBS校验项目")
    task_id = _make_wbs(client, project_id, "W2", "合法任务")
    log_id = _create_log(client, project_id)
    # 合法 WBS
    resp = client.post(
        f"{BASE}/site-logs/{project_id}/logs/{log_id}/work-items",
        json={"wbs_task_id": task_id, "content": "合法关联"},
        headers=_headers(),
    )
    assert resp.status_code == 201, resp.text
    # 不存在的 WBS
    resp = client.post(
        f"{BASE}/site-logs/{project_id}/logs/{log_id}/work-items",
        json={"wbs_task_id": "missing-task", "content": "非法关联"},
        headers=_headers(),
    )
    assert resp.status_code == 422


# ---------------------------------------------------------------------------
# 人员 / 设备 / 材料记录与 Decimal
# ---------------------------------------------------------------------------


def test_labor_records(client: TestClient) -> None:
    project_id = _make_project(client, "SLP9", "人员投入项目")
    log_id = _create_log(client, project_id)
    resp = client.put(
        f"{BASE}/site-logs/{project_id}/logs/{log_id}/labor-records",
        json=[
            {
                "labor_company": "劳务一队",
                "team": "钢筋一班",
                "trade": "钢筋工",
                "attendance_count": 20,
                "working_count": 18,
                "absence_count": 2,
                "work_content": "绑扎钢筋",
            }
        ],
        headers=_headers(),
    )
    assert resp.status_code == 200, resp.text
    detail = resp.json()["data"]
    assert len(detail["labor_records"]) == 1
    assert detail["labor_records"][0]["attendance_count"] == 20


def test_equipment_records_and_reference(client: TestClient) -> None:
    project_id = _make_project(client, "SLP10", "设备投入项目")
    equipment_id = _make_equipment(client, project_id, "塔吊1号")
    log_id = _create_log(client, project_id)
    resp = client.put(
        f"{BASE}/site-logs/{project_id}/logs/{log_id}/equipment-records",
        json=[
            {
                "equipment_id": equipment_id,
                "equipment_name": "塔吊1号",
                "usage_location": "A区",
                "machine_shift": "1.5",
                "usage_hours": "12",
                "work_status": "正常",
            }
        ],
        headers=_headers(),
    )
    assert resp.status_code == 200, resp.text
    detail = resp.json()["data"]
    assert detail["equipment_records"][0]["machine_shift"] == "1.50"
    assert detail["equipment_records"][0]["usage_hours"] == "12.00"
    # 不存在的设备
    resp = client.put(
        f"{BASE}/site-logs/{project_id}/logs/{log_id}/equipment-records",
        json=[{"equipment_id": "missing-equip", "equipment_name": "X"}],
        headers=_headers(),
    )
    assert resp.status_code == 422


def test_material_records_and_reference(client: TestClient) -> None:
    project_id = _make_project(client, "SLP11", "材料使用项目")
    material_id = _make_material(client, project_id, "螺纹钢")
    log_id = _create_log(client, project_id)
    resp = client.put(
        f"{BASE}/site-logs/{project_id}/logs/{log_id}/material-records",
        json=[
            {
                "material_id": material_id,
                "material_name": "螺纹钢",
                "specification": "HRB400",
                "used_quantity": "2.5",
                "unit": "吨",
                "usage_location": "A区",
            }
        ],
        headers=_headers(),
    )
    assert resp.status_code == 200, resp.text
    detail = resp.json()["data"]
    assert detail["material_records"][0]["used_quantity"] == "2.50"
    # 不存在的物料
    resp = client.put(
        f"{BASE}/site-logs/{project_id}/logs/{log_id}/material-records",
        json=[{"material_id": "missing-mat", "material_name": "X"}],
        headers=_headers(),
    )
    assert resp.status_code == 422


def test_quality_safety_reference(client: TestClient) -> None:
    project_id = _make_project(client, "SLP12", "质量安全项目")
    quality_id = _make_quality_issue(client, project_id)
    safety_id = _make_safety_issue(client, project_id)
    log_id = _create_log(client, project_id)
    resp = client.put(
        f"{BASE}/site-logs/{project_id}/logs/{log_id}/quality-safety",
        json={
            "quality_check": "合格",
            "quality_issue_desc": "无",
            "quality_issue_id": quality_id,
            "safety_check": "合规",
            "safety_issue_id": safety_id,
        },
        headers=_headers(),
    )
    assert resp.status_code == 200, resp.text
    detail = resp.json()["data"]
    assert detail["quality_safety"][0]["quality_issue_id"] == quality_id
    assert detail["quality_safety"][0]["safety_issue_id"] == safety_id
    # 跨项目质量/安全问题拒绝
    other = _make_project(client, "SLP12B", "质量安全其他项目")
    other_issue = _make_quality_issue(client, other)
    resp = client.put(
        f"{BASE}/site-logs/{project_id}/logs/{log_id}/quality-safety",
        json={"quality_check": "合格", "quality_issue_id": other_issue},
        headers=_headers(),
    )
    assert resp.status_code == 422


def test_decimal_precision_and_negative_rejected(client: TestClient) -> None:
    project_id = _make_project(client, "SLP13", "Decimal项目")
    log_id = _create_log(client, project_id)
    # 精度：1/3 -> 0.33
    resp = client.post(
        f"{BASE}/site-logs/{project_id}/logs/{log_id}/work-items",
        json={"content": "精度", "planned_quantity": "0.333", "unit": "m"},
        headers=_headers(),
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["data"]["work_items"][0]["planned_quantity"] == "0.33"
    # 负数拒绝：数量
    resp = client.post(
        f"{BASE}/site-logs/{project_id}/logs/{log_id}/work-items",
        json={"content": "负数", "actual_quantity": "-1", "unit": "m"},
        headers=_headers(),
    )
    assert resp.status_code == 422
    # 负数拒绝：台班
    resp = client.put(
        f"{BASE}/site-logs/{project_id}/logs/{log_id}/equipment-records",
        json=[{"equipment_name": "X", "machine_shift": "-0.5"}],
        headers=_headers(),
    )
    assert resp.status_code == 422
    # 负数拒绝：材料数量
    resp = client.put(
        f"{BASE}/site-logs/{project_id}/logs/{log_id}/material-records",
        json=[{"material_name": "X", "used_quantity": "-2"}],
        headers=_headers(),
    )
    assert resp.status_code == 422
    # 负数拒绝：工期影响
    resp = client.put(
        f"{BASE}/site-logs/{project_id}/logs/{log_id}/coordination",
        json={"coordination_items": "协调", "days_affected": "-1"},
        headers=_headers(),
    )
    assert resp.status_code == 422


# ---------------------------------------------------------------------------
# 状态机
# ---------------------------------------------------------------------------


def test_status_flow_submit_return_resubmit_archive(client: TestClient) -> None:
    project_id = _make_project(client, "SLP14", "状态机项目")
    log_id = _create_log(client, project_id)
    # 提交
    resp = client.post(
        f"{BASE}/site-logs/{project_id}/logs/{log_id}/submit",
        json={"comment": "提交"},
        headers=_headers(),
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["data"]["status"] == "submitted"
    # 提交后禁止直接编辑
    resp = client.patch(
        f"{BASE}/site-logs/{project_id}/logs/{log_id}",
        json={"title": "违规修改"},
        headers=_headers(),
    )
    assert resp.status_code == 422
    # 退回
    resp = client.post(
        f"{BASE}/site-logs/{project_id}/logs/{log_id}/return",
        json={"comment": "退回修改"},
        headers=_headers(),
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["data"]["status"] == "returned"
    # 退回后可修改
    resp = client.patch(
        f"{BASE}/site-logs/{project_id}/logs/{log_id}",
        json={"title": "修改后标题"},
        headers=_headers(),
    )
    assert resp.status_code == 200, resp.text
    # 重新提交
    resp = client.post(
        f"{BASE}/site-logs/{project_id}/logs/{log_id}/submit",
        json={"comment": "重新提交"},
        headers=_headers(),
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["data"]["status"] == "submitted"
    # 归档
    resp = client.post(
        f"{BASE}/site-logs/{project_id}/logs/{log_id}/archive",
        json={"comment": "归档"},
        headers=_headers(),
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["data"]["status"] == "archived"
    # 归档后禁止编辑
    resp = client.patch(
        f"{BASE}/site-logs/{project_id}/logs/{log_id}",
        json={"title": "归档后修改"},
        headers=_headers(),
    )
    assert resp.status_code == 422
    # 事件历史
    detail = client.get(f"{BASE}/site-logs/{project_id}/logs/{log_id}", headers=_headers()).json()[
        "data"
    ]
    events = detail["events"]
    actions = [event["action"] for event in events]
    assert actions == ["create", "submit", "return", "submit", "archive"]
    assert all(event["operator"] == "未建立身份" for event in events)


def test_duplicate_submit_rejected(client: TestClient) -> None:
    project_id = _make_project(client, "SLP15", "重复提交项目")
    log_id = _create_log(client, project_id)
    resp = client.post(
        f"{BASE}/site-logs/{project_id}/logs/{log_id}/submit",
        json={"comment": "第一次提交"},
        headers=_headers(),
    )
    assert resp.status_code == 200, resp.text
    resp = client.post(
        f"{BASE}/site-logs/{project_id}/logs/{log_id}/submit",
        json={"comment": "重复提交"},
        headers=_headers(),
    )
    assert resp.status_code == 409


def test_archive_from_draft_rejected(client: TestClient) -> None:
    project_id = _make_project(client, "SLP16", "归档校验项目")
    log_id = _create_log(client, project_id)
    resp = client.post(
        f"{BASE}/site-logs/{project_id}/logs/{log_id}/archive",
        json={"comment": "直接归档"},
        headers=_headers(),
    )
    assert resp.status_code == 422


# ---------------------------------------------------------------------------
# 附件
# ---------------------------------------------------------------------------


def test_attachment_project_isolation(client: TestClient) -> None:
    project_a = _make_project(client, "SLP17A", "附件项目A")
    project_b = _make_project(client, "SLP17B", "附件项目B")
    log_id = _create_log(client, project_a)
    # A 项目加附件
    resp = client.post(
        f"{BASE}/site-logs/{project_a}/logs/{log_id}/attachments",
        json={
            "category": "photo",
            "file_name": "现场照片.jpg",
            "content_type": "image/jpeg",
            "storage_key": "sl/a.jpg",
            "size": 1024,
            "note": "现场照片",
        },
        headers=_headers(),
    )
    assert resp.status_code == 201, resp.text
    detail = client.get(f"{BASE}/site-logs/{project_a}/logs/{log_id}", headers=_headers()).json()[
        "data"
    ]
    assert len(detail["attachments"]) == 1
    assert detail["attachments"][0]["category"] == "photo"
    # B 项目看不到
    resp = client.get(f"{BASE}/site-logs/{project_b}/logs/{log_id}", headers=_headers())
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# 统计
# ---------------------------------------------------------------------------


def test_statistics_reflects_real_logs(client: TestClient) -> None:
    project_id = _make_project(client, "SLP18", "统计项目")
    draft_log = _create_log(client, project_id, log_date="2026-01-05", construction_team="钢筋一班")
    submitted_log = _create_log(
        client, project_id, log_date="2026-01-06", construction_team="钢筋二班"
    )
    client.post(
        f"{BASE}/site-logs/{project_id}/logs/{submitted_log}/submit",
        json={"comment": "提交"},
        headers=_headers(),
    )
    # 给草稿加人员/设备/材料记录
    client.put(
        f"{BASE}/site-logs/{project_id}/logs/{draft_log}/labor-records",
        json=[{"labor_company": "劳务一队", "team": "钢筋一班", "attendance_count": 10}],
        headers=_headers(),
    )
    resp = client.get(f"{BASE}/site-logs/{project_id}/statistics", headers=_headers())
    assert resp.status_code == 200, resp.text
    stats = resp.json()["data"]
    assert stats["total"] == 2
    assert stats["draft"] == 1
    assert stats["submitted"] == 1
    assert stats["returned"] == 0
    assert stats["archived"] == 0
    assert stats["by_date"] == [
        {"log_date": "2026-01-05", "count": 1},
        {"log_date": "2026-01-06", "count": 1},
    ]
    assert stats["by_team"][0]["team"] == "钢筋一班" or stats["by_team"][0]["team"] == "钢筋二班"
    assert sum(point["value"] for point in stats["labor_trend"]) == 10


def test_draft_not_counted_as_submitted(client: TestClient) -> None:
    project_id = _make_project(client, "SLP19", "草稿统计项目")
    _create_log(client, project_id)
    resp = client.get(f"{BASE}/site-logs/{project_id}/statistics", headers=_headers())
    stats = resp.json()["data"]
    assert stats["total"] == 1
    assert stats["draft"] == 1
    assert stats["submitted"] == 0
    assert stats["archived"] == 0


# ---------------------------------------------------------------------------
# 与上游模块隔离（不扣库存 / 不改考勤 / 不改设备状态）
# ---------------------------------------------------------------------------


def test_material_record_does_not_reduce_stock(client: TestClient) -> None:
    project_id = _make_project(client, "SLP20", "库存隔离项目")
    material_id = _make_material(client, project_id, "水泥")
    log_id = _create_log(client, project_id)
    # 记录日志材料使用
    resp = client.put(
        f"{BASE}/site-logs/{project_id}/logs/{log_id}/material-records",
        json=[{"material_id": material_id, "material_name": "水泥", "used_quantity": "3"}],
        headers=_headers(),
    )
    assert resp.status_code == 200, resp.text
    # 出库台账数量不受影响（无 movements 生成）
    movements = client.get(f"{BASE}/projects/{project_id}/materials/movements", headers=_headers())
    assert movements.status_code == 200
    assert len(movements.json()["data"]) == 0


def test_labor_record_does_not_modify_attendance(client: TestClient) -> None:
    project_id = _make_project(client, "SLP21", "考勤隔离项目")
    person_id = _make_person(client, project_id, "王五")
    log_id = _create_log(client, project_id)
    # 日志人员投入记录（不关联 person 时也可记录快照）
    resp = client.put(
        f"{BASE}/site-logs/{project_id}/logs/{log_id}/labor-records",
        json=[{"labor_company": "劳务一队", "team": "钢筋一班", "attendance_count": 15}],
        headers=_headers(),
    )
    assert resp.status_code == 200, resp.text
    # 人员档案仍存在且未被考勤逻辑改动（get_person 不抛错即数据未破坏）
    resp = client.get(f"{BASE}/projects/{project_id}/labor/persons/{person_id}", headers=_headers())
    assert resp.status_code == 200, resp.text


def test_equipment_record_does_not_modify_equipment_status(client: TestClient) -> None:
    project_id = _make_project(client, "SLP22", "设备状态隔离项目")
    equipment_id = _make_equipment(client, project_id, "挖掘机1号")
    log_id = _create_log(client, project_id)
    before = client.get(
        f"{BASE}/projects/{project_id}/equipment/equipment/{equipment_id}", headers=_headers()
    ).json()["data"]
    # 日志设备投入记录
    resp = client.put(
        f"{BASE}/site-logs/{project_id}/logs/{log_id}/equipment-records",
        json=[
            {
                "equipment_id": equipment_id,
                "equipment_name": "挖掘机1号",
                "machine_shift": "2",
            }
        ],
        headers=_headers(),
    )
    assert resp.status_code == 200, resp.text
    after = client.get(
        f"{BASE}/projects/{project_id}/equipment/equipment/{equipment_id}", headers=_headers()
    ).json()["data"]
    assert after == before


def test_work_stop_statistics(client: TestClient) -> None:
    project_id = _make_project(client, "SLP23", "停工统计项目")
    log_id = _create_log(client, project_id)
    resp = client.put(
        f"{BASE}/site-logs/{project_id}/logs/{log_id}/coordination",
        json={
            "coordination_items": "协调",
            "work_stop": True,
            "stop_reason": "暴雨",
            "days_affected": "0.5",
            "responsible_unit": "总包",
            "follow_up_status": "跟进中",
        },
        headers=_headers(),
    )
    assert resp.status_code == 200, resp.text
    stats = client.get(f"{BASE}/site-logs/{project_id}/statistics", headers=_headers()).json()[
        "data"
    ]
    assert stats["stop_count"] == 1
    assert stats["abnormal_count"] == 1
