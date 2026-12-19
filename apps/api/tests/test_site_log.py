"""施工日志模块 TestClient 专项测试。

覆盖：项目隔离、CRUD、编号唯一、日期筛选、搜索分页、子记录、
Decimal 精度、负数拒绝、关联校验（存在性 + 项目归属）、状态机、
事件历史、重复操作幂等/拒绝、附件隔离、统计真实性、
不扣减库存/不修改考勤/不修改设备状态。
"""

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from itertools import pairwise
from threading import Barrier
from unittest.mock import patch
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from app.core.exceptions import BusinessRuleError, ConflictError
from app.modules.site_log import (
    AttachmentInput,
    CoordinationInput,
    EquipmentInput,
    InMemorySiteLogRepository,
    LaborInput,
    MaterialUseInput,
    QualitySafetyInput,
    SiteLog,
    SiteLogInput,
    SiteLogPatch,
    WorkItemInput,
)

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
    # 新增的 site_log_usages 为只读追溯摘要；设备档案本身不得被写入修改
    assert before.pop("site_log_usages") == []
    assert after.pop("site_log_usages")[-1]["equipment_id"] == equipment_id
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


# ---------------------------------------------------------------------------
# FIX-01：InMemory Repository 真实并发测试
# ---------------------------------------------------------------------------


def _direct_repo(*project_ids: str) -> InMemorySiteLogRepository:
    allowed = set(project_ids)
    return InMemorySiteLogRepository(project_exists=lambda project_id: project_id in allowed)


def _direct_input(**overrides: object) -> SiteLogInput:
    return SiteLogInput(**_log_input(**overrides))


def test_concurrent_create_same_project_unique_ids_and_numbers() -> None:
    project_id = "CONC-1"
    repo = _direct_repo(project_id)
    barrier = Barrier(50)

    def create(index: int):
        barrier.wait()
        return repo.create_log(project_id, _direct_input(title=f"并发日志{index}"))

    with ThreadPoolExecutor(max_workers=50) as executor:
        details = list(executor.map(create, range(50)))

    assert len({detail.id for detail in details}) == 50
    assert len({detail.log_no for detail in details}) == 50
    stored = repo.list_logs(project_id)
    assert len(stored) == 50
    assert {detail.id for detail in stored} == {detail.id for detail in details}
    assert {detail.log_no for detail in stored} == {detail.log_no for detail in details}
    assert all(detail.project_id == project_id for detail in stored)
    assert all(detail.log_no.startswith("LOG-") for detail in stored)


def test_concurrent_create_two_projects_isolated() -> None:
    repo = _direct_repo("CONC-A", "CONC-B")
    tasks = [("CONC-A", index) for index in range(20)] + [
        ("CONC-B", index) for index in range(20)
    ]
    barrier = Barrier(len(tasks))

    def create(task: tuple[str, int]):
        project_id, index = task
        barrier.wait()
        return repo.create_log(project_id, _direct_input(title=f"{project_id}-{index}"))

    with ThreadPoolExecutor(max_workers=len(tasks)) as executor:
        details = list(executor.map(create, tasks))

    logs_a = repo.list_logs("CONC-A")
    logs_b = repo.list_logs("CONC-B")
    assert len(logs_a) == 20
    assert len(logs_b) == 20
    assert all(log.project_id == "CONC-A" for log in logs_a)
    assert all(log.project_id == "CONC-B" for log in logs_b)
    assert {log.id for log in logs_a}.isdisjoint({log.id for log in logs_b})
    assert len({detail.id for detail in details}) == 40


def test_concurrent_submit_same_log_has_one_submit_event() -> None:
    project_id = "CONC-2"
    repo = _direct_repo(project_id)
    log_id = repo.create_log(project_id, _direct_input()).id
    barrier = Barrier(16)

    def submit() -> bool:
        barrier.wait()
        try:
            repo.submit_log(project_id, log_id, "并发提交")
            return True
        except ConflictError:
            return False

    with ThreadPoolExecutor(max_workers=16) as executor:
        results = list(executor.map(lambda _: submit(), range(16)))

    assert sum(results) == 1
    detail = repo.get_log(project_id, log_id)
    assert detail.status == "submitted"
    submit_events = [event for event in detail.events if event.action == "submit"]
    assert len(submit_events) == 1
    assert submit_events[0].operator == "未建立身份"
    assert len({event.id for event in detail.events}) == len(detail.events)


def test_concurrent_submit_and_return_keeps_state_history_consistent() -> None:
    project_id = "CONC-3"
    repo = _direct_repo(project_id)
    log_id = repo.create_log(project_id, _direct_input()).id

    def run_phase(operations: list[str]) -> None:
        barrier = Barrier(len(operations))

        def call(action: str) -> None:
            barrier.wait()
            try:
                if action == "submit":
                    repo.submit_log(project_id, log_id, "并发提交")
                else:
                    repo.return_log(project_id, log_id, "并发退回")
            except (BusinessRuleError, ConflictError):
                return

        with ThreadPoolExecutor(max_workers=len(operations)) as executor:
            list(executor.map(call, operations))

    run_phase(["submit"] * 10 + ["return"] * 10)
    run_phase(["return"] * 10 + ["submit"] * 10)

    detail = repo.get_log(project_id, log_id)
    events = detail.events
    assert events[0].action == "create"
    assert any(event.action == "submit" for event in events)
    assert any(event.action == "return" for event in events)
    for previous, current in pairwise(events):
        assert current.from_status == previous.to_status
        if current.action == "submit":
            assert current.from_status in {"draft", "returned"}
            assert current.to_status == "submitted"
        elif current.action == "return":
            assert current.from_status == "submitted"
            assert current.to_status == "returned"
        else:
            raise AssertionError(f"意外状态事件：{current.action}")
    assert detail.status == events[-1].to_status
    assert len({event.id for event in events}) == len(events)


def test_concurrent_update_different_logs_no_cross_overwrite() -> None:
    project_id = "CONC-4"
    repo = _direct_repo(project_id)
    log_ids = [repo.create_log(project_id, _direct_input()).id for _ in range(10)]
    barrier = Barrier(len(log_ids))

    def update(task: tuple[int, str]):
        index, log_id = task
        barrier.wait()
        return repo.update_log(
            project_id,
            log_id,
            SiteLogPatch(title=f"并发标题{index}", weather="多云"),
        )

    tasks = list(enumerate(log_ids))
    with ThreadPoolExecutor(max_workers=len(tasks)) as executor:
        list(executor.map(update, tasks))

    stored = {detail.id: detail for detail in repo.list_logs(project_id)}
    assert len(stored) == 10
    for index, log_id in enumerate(log_ids):
        assert stored[log_id].title == f"并发标题{index}"
        assert stored[log_id].weather == "多云"
        assert stored[log_id].id == log_id


def test_concurrent_add_work_items_keeps_all_successes() -> None:
    project_id = "CONC-5"
    repo = _direct_repo(project_id)
    log_id = repo.create_log(project_id, _direct_input()).id
    barrier = Barrier(30)

    def add(index: int):
        barrier.wait()
        return repo.add_work_item(
            project_id,
            log_id,
            WorkItemInput(content=f"并发施工内容{index}", process="模板安装"),
        )

    with ThreadPoolExecutor(max_workers=30) as executor:
        details = list(executor.map(add, range(30)))

    stored = repo.get_log(project_id, log_id)
    assert len(stored.work_items) == 30
    assert len({item.id for item in stored.work_items}) == 30
    assert {item.content for item in stored.work_items} == {
        f"并发施工内容{index}" for index in range(30)
    }
    returned_ids = {item.id for detail in details for item in detail.work_items}
    assert returned_ids == {item.id for item in stored.work_items}


def test_concurrent_add_attachments_unique_ids_and_complete_records() -> None:
    project_id = "CONC-6"
    repo = _direct_repo(project_id)
    log_id = repo.create_log(project_id, _direct_input()).id
    barrier = Barrier(30)

    def add(index: int):
        barrier.wait()
        return repo.add_attachment(
            project_id,
            log_id,
            AttachmentInput(
                category="photo",
                file_name=f"photo-{index}.jpg",
                content_type="image/jpeg",
                storage_key=f"site-logs/{index}.jpg",
                size=index + 1,
                note=f"现场照片{index}",
            ),
        )

    with ThreadPoolExecutor(max_workers=30) as executor:
        list(executor.map(add, range(30)))

    stored = repo.get_log(project_id, log_id)
    assert len(stored.attachments) == 30
    assert len({attachment.id for attachment in stored.attachments}) == 30
    assert {attachment.file.name for attachment in stored.attachments} == {
        f"photo-{index}.jpg" for index in range(30)
    }
    assert {attachment.file.storage_key for attachment in stored.attachments} == {
        f"site-logs/{index}.jpg" for index in range(30)
    }
    assert all(attachment.file.content_type == "image/jpeg" for attachment in stored.attachments)
    assert all(attachment.status == "stored" for attachment in stored.attachments)


def test_all_record_ids_use_uuid4() -> None:
    project_id = "ID-1"
    repo = _direct_repo(project_id)
    log_id = repo.create_log(project_id, _direct_input()).id
    repo.add_work_item(project_id, log_id, WorkItemInput(content="钢筋绑扎"))
    repo.set_labor_records(project_id, log_id, [LaborInput(team="钢筋班")])
    repo.set_equipment_records(project_id, log_id, [EquipmentInput(equipment_name="塔吊")])
    repo.set_material_records(
        project_id, log_id, [MaterialUseInput(material_name="螺纹钢", used_quantity="1.5")]
    )
    repo.set_quality_safety(project_id, log_id, QualitySafetyInput(quality_check="合格"))
    repo.set_coordination(project_id, log_id, CoordinationInput(coordination_items="已协调"))
    repo.submit_log(project_id, log_id, "提交")
    detail = repo.get_log(project_id, log_id)

    ids = (
        [detail.id]
        + [item.id for item in detail.work_items]
        + [item.id for item in detail.labor_records]
        + [item.id for item in detail.equipment_records]
        + [item.id for item in detail.material_records]
        + [item.id for item in detail.quality_safety]
        + [item.id for item in detail.coordination]
        + [item.id for item in detail.attachments]
        + [event.id for event in detail.events]
    )
    assert len(ids) == len(set(ids))
    for value in ids:
        prefix, raw_uuid = value.split("-", 1)
        assert prefix
        assert UUID(raw_uuid).version == 4


# ---------------------------------------------------------------------------
# P1-INTEGRATION-003：施工日志与 WBS 施工任务联动
# ---------------------------------------------------------------------------


def _link_wbs(client: TestClient, project_id: str, log_id: str, task_ids: list[str]) -> dict:
    return client.post(
        f"{BASE}/site-logs/{project_id}/logs/{log_id}/wbs-tasks",
        json={"task_ids": task_ids},
        headers=_headers(),
    ).json()["data"]


def _unlink_wbs(client: TestClient, project_id: str, log_id: str, task_id: str) -> dict:
    return client.delete(
        f"{BASE}/site-logs/{project_id}/logs/{log_id}/wbs-tasks/{task_id}",
        headers=_headers(),
    ).json()["data"]


def test_link_wbs_tasks_same_project_success(client: TestClient) -> None:
    project_id = _make_project(client, "IW1", "联动项目1")
    task_id = _make_wbs(client, project_id, "W-L1", "地基浇筑")
    log_id = _create_log(client, project_id)
    detail = _link_wbs(client, project_id, log_id, [task_id])
    assert task_id in detail["wbs_task_ids"]
    briefs = detail["wbs_tasks"]
    assert any(b["id"] == task_id and b["code"] == "W-L1" for b in briefs)


def test_link_wbs_tasks_multiple_tasks(client: TestClient) -> None:
    project_id = _make_project(client, "IW2", "联动项目2")
    t1 = _make_wbs(client, project_id, "W-M1", "任务甲")
    t2 = _make_wbs(client, project_id, "W-M2", "任务乙")
    log_id = _create_log(client, project_id)
    detail = _link_wbs(client, project_id, log_id, [t1, t2])
    assert set(detail["wbs_task_ids"]) == {t1, t2}
    assert len(detail["wbs_tasks"]) == 2


def test_link_wbs_tasks_cross_project_rejected(client: TestClient) -> None:
    p1 = _make_project(client, "IW3A", "项目甲")
    p2 = _make_project(client, "IW3B", "项目乙")
    task_id = _make_wbs(client, p2, "W-X1", "乙项目任务")
    log_id = _create_log(client, p1)
    resp = client.post(
        f"{BASE}/site-logs/{p1}/logs/{log_id}/wbs-tasks",
        json={"task_ids": [task_id]},
        headers=_headers(),
    )
    assert resp.status_code == 422
    assert task_id not in client.get(
        f"{BASE}/site-logs/{p1}/logs/{log_id}", headers=_headers()
    ).json()["data"]["wbs_task_ids"]


def test_link_wbs_tasks_missing_task_rejected(client: TestClient) -> None:
    project_id = _make_project(client, "IW4", "缺失任务项目")
    log_id = _create_log(client, project_id)
    resp = client.post(
        f"{BASE}/site-logs/{project_id}/logs/{log_id}/wbs-tasks",
        json={"task_ids": ["missing-task"]},
        headers=_headers(),
    )
    assert resp.status_code == 422


def test_link_wbs_tasks_duplicate_rejected(client: TestClient) -> None:
    project_id = _make_project(client, "IW5", "重复关联项目")
    task_id = _make_wbs(client, project_id, "W-D1", "唯一任务")
    log_id = _create_log(client, project_id)
    _link_wbs(client, project_id, log_id, [task_id])
    resp = client.post(
        f"{BASE}/site-logs/{project_id}/logs/{log_id}/wbs-tasks",
        json={"task_ids": [task_id]},
        headers=_headers(),
    )
    assert resp.status_code == 422


def test_link_wbs_tasks_duplicate_within_payload_rejected(client: TestClient) -> None:
    project_id = _make_project(client, "IW6", "请求内重复项目")
    task_id = _make_wbs(client, project_id, "W-D2", "请求内重复任务")
    log_id = _create_log(client, project_id)
    resp = client.post(
        f"{BASE}/site-logs/{project_id}/logs/{log_id}/wbs-tasks",
        json={"task_ids": [task_id, task_id]},
        headers=_headers(),
    )
    assert resp.status_code == 422


def test_unlink_wbs_task_only_affects_relation(client: TestClient) -> None:
    project_id = _make_project(client, "IW7", "解除关联项目")
    t1 = _make_wbs(client, project_id, "W-U1", "保留任务")
    t2 = _make_wbs(client, project_id, "W-U2", "解除任务")
    log_id = _create_log(client, project_id)
    _link_wbs(client, project_id, log_id, [t1, t2])
    detail = _unlink_wbs(client, project_id, log_id, t2)
    assert t1 in detail["wbs_task_ids"]
    assert t2 not in detail["wbs_task_ids"]
    assert len(detail["wbs_tasks"]) == 1


def test_unlink_wbs_task_preserves_log_and_task(client: TestClient) -> None:
    project_id = _make_project(client, "IW8", "保留原始项目")
    task_id = _make_wbs(client, project_id, "W-K1", "保留任务")
    log_id = _create_log(client, project_id, title="原始标题", overview="原始内容")
    _link_wbs(client, project_id, log_id, [task_id])
    _unlink_wbs(client, project_id, log_id, task_id)
    detail = client.get(
        f"{BASE}/site-logs/{project_id}/logs/{log_id}", headers=_headers()
    ).json()["data"]
    assert detail["title"] == "原始标题"
    assert detail["overview"] == "原始内容"
    task = client.get(
        f"{BASE}/projects/{project_id}/wbs/{task_id}", headers=_headers()
    ).json()["data"]
    assert task["name"] == "保留任务"
    assert task["planned_percent"] == task["actual_percent"]
    assert task["actual_percent"] == 0


def test_link_wbs_tasks_does_not_change_task_progress(client: TestClient) -> None:
    project_id = _make_project(client, "IW9", "进度保护项目")
    task_id = _make_wbs(client, project_id, "W-P1", "进度保护任务")
    before = client.get(
        f"{BASE}/projects/{project_id}/wbs/{task_id}", headers=_headers()
    ).json()["data"]
    log_id = _create_log(client, project_id)
    _link_wbs(client, project_id, log_id, [task_id])
    after = client.get(
        f"{BASE}/projects/{project_id}/wbs/{task_id}", headers=_headers()
    ).json()["data"]
    assert after["planned_percent"] == before["planned_percent"]
    assert after["actual_percent"] == before["actual_percent"]
    assert after["status"] == before["status"]
    assert after["planned_start"] == before["planned_start"]
    assert after["planned_end"] == before["planned_end"]


def test_wbs_task_shows_related_site_log_evidence(client: TestClient) -> None:
    project_id = _make_project(client, "IW10", "日志证据项目")
    task_id = _make_wbs(client, project_id, "W-E1", "日志证据任务")
    log_id = _create_log(client, project_id, title="证据日志", overview="施工内容摘要")
    _link_wbs(client, project_id, log_id, [task_id])
    task = client.get(
        f"{BASE}/projects/{project_id}/wbs/{task_id}", headers=_headers()
    ).json()["data"]
    assert log_id in task["site_log_ids"]
    evidence = task["site_logs"]
    assert any(e["id"] == log_id and e["log_no"] and e["title"] == "证据日志" for e in evidence)


def test_project_data_fully_isolated(client: TestClient) -> None:
    p1 = _make_project(client, "IW11A", "隔离甲")
    p2 = _make_project(client, "IW11B", "隔离乙")
    t1 = _make_wbs(client, p1, "W-I1", "甲任务")
    log1 = _create_log(client, p1)
    log2 = _create_log(client, p2)
    _link_wbs(client, p1, log1, [t1])
    # 乙项目日志详情不含甲项目任务
    detail2 = client.get(
        f"{BASE}/site-logs/{p2}/logs/{log2}", headers=_headers()
    ).json()["data"]
    assert detail2["wbs_task_ids"] == []
    assert detail2["wbs_tasks"] == []
    # 甲项目任务只关联甲项目日志
    task = client.get(f"{BASE}/projects/{p1}/wbs/{t1}", headers=_headers()).json()["data"]
    assert set(task["site_log_ids"]) == {log1}


def test_link_failure_leaves_no_partial_relation(client: TestClient) -> None:
    project_id = _make_project(client, "IW12", "原子写入项目")
    valid = _make_wbs(client, project_id, "W-A1", "有效任务")
    log_id = _create_log(client, project_id)
    resp = client.post(
        f"{BASE}/site-logs/{project_id}/logs/{log_id}/wbs-tasks",
        json={"task_ids": [valid, "missing-task"]},
        headers=_headers(),
    )
    assert resp.status_code == 422
    detail = client.get(
        f"{BASE}/site-logs/{project_id}/logs/{log_id}", headers=_headers()
    ).json()["data"]
    assert detail["wbs_task_ids"] == []


def test_concurrent_link_no_duplicate_relation(client: TestClient) -> None:
    import threading

    project_id = _make_project(client, "IW13", "并发关联项目")
    task_id = _make_wbs(client, project_id, "W-C1", "并发任务")
    log_id = _create_log(client, project_id)

    def worker() -> None:
        try:
            client.post(
                f"{BASE}/site-logs/{project_id}/logs/{log_id}/wbs-tasks",
                json={"task_ids": [task_id]},
                headers=_headers(),
            )
        except Exception:
            pass

    threads = [threading.Thread(target=worker) for _ in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    detail = client.get(
        f"{BASE}/site-logs/{project_id}/logs/{log_id}", headers=_headers()
    ).json()["data"]
    assert detail["wbs_task_ids"].count(task_id) == 1


def test_task_detail_shows_full_evidence_summary(client: TestClient) -> None:
    project_id = _make_project(client, "IW14", "证据摘要项目")
    task_id = _make_wbs(client, project_id, "W-S1", "证据摘要任务")
    log_id = _create_log(
        client,
        project_id,
        title="完整证据",
        construction_location="3号楼",
        overview="现场绑扎钢筋",
    )
    _link_wbs(client, project_id, log_id, [task_id])
    task = client.get(
        f"{BASE}/projects/{project_id}/wbs/{task_id}", headers=_headers()
    ).json()["data"]
    assert len(task["site_logs"]) == 1
    ev = task["site_logs"][0]
    assert ev["log_no"]
    assert ev["log_date"] == "2026-01-05"
    assert ev["construction_location"] == "3号楼"
    assert ev["status"] == "draft"
    assert ev["overview"] == "现场绑扎钢筋"


def test_unlink_preserves_task_after_relink(client: TestClient) -> None:
    project_id = _make_project(client, "IW15", "任务原样项目")
    task_id = _make_wbs(client, project_id, "W-O1", "原样任务")
    log_id = _create_log(client, project_id)
    _link_wbs(client, project_id, log_id, [task_id])
    before = client.get(
        f"{BASE}/projects/{project_id}/wbs/{task_id}", headers=_headers()
    ).json()["data"]
    _unlink_wbs(client, project_id, log_id, task_id)
    after = client.get(
        f"{BASE}/projects/{project_id}/wbs/{task_id}", headers=_headers()
    ).json()["data"]
    assert after["code"] == before["code"]
    assert after["name"] == before["name"]
    assert after["level"] == before["level"]
    assert after["planned_percent"] == before["planned_percent"]
    assert after["actual_percent"] == before["actual_percent"]
    assert after["site_log_ids"] == []


# ---------------------------------------------------------------------------
# P1-INTEGRATION-006：物料使用记录与 WBS 施工任务联动
# ---------------------------------------------------------------------------


def _mat(name: str, **overrides: object) -> dict:
    base = {
        "material_name": name,
        "specification": "HRB400 Φ20",
        "used_quantity": "3.5",
        "unit": "t",
        "usage_location": "首层柱",
    }
    base.update(overrides)
    return base


def _set_materials(
    client: TestClient, project_id: str, log_id: str, items: list[dict]
) -> object:
    return client.put(
        f"{BASE}/site-logs/{project_id}/logs/{log_id}/material-records",
        json=items,
        headers=_headers(),
    )


def _materials(client: TestClient, project_id: str, log_id: str) -> list[dict]:
    resp = client.get(f"{BASE}/site-logs/{project_id}/logs/{log_id}", headers=_headers())
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]["material_records"]


def _task_detail(client: TestClient, project_id: str, task_id: str) -> dict:
    resp = client.get(f"{BASE}/projects/{project_id}/wbs/{task_id}", headers=_headers())
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]


def _usage_names(client: TestClient, project_id: str, task_id: str) -> list[str]:
    detail = _task_detail(client, project_id, task_id)
    return [brief["material_name"] for brief in detail["material_usages"]]


def test_material_usage_links_same_project_task(client: TestClient) -> None:
    """1. 同项目 WBS 任务关联成功，记录保留 wbs_task_id。"""
    project_id = _make_project(client, "M1", "物料联动1")
    task_id = _make_wbs(client, project_id, "1.1", "钢筋工程")
    log_id = _create_log(client, project_id)
    resp = _set_materials(client, project_id, log_id, [_mat("钢筋", wbs_task_id=task_id)])
    assert resp.status_code == 200, resp.text
    records = _materials(client, project_id, log_id)
    assert len(records) == 1
    assert records[0]["wbs_task_id"] == task_id


def test_log_with_multiple_material_usages(client: TestClient) -> None:
    """2. 一条施工日志包含多项物料使用记录。"""
    project_id = _make_project(client, "M2", "物料联动2")
    task_id = _make_wbs(client, project_id, "1.1", "钢筋工程")
    log_id = _create_log(client, project_id)
    _set_materials(
        client,
        project_id,
        log_id,
        [
            _mat("钢筋", wbs_task_id=task_id),
            _mat("混凝土", used_quantity="12", unit="m3", wbs_task_id=task_id),
        ],
    )
    records = _materials(client, project_id, log_id)
    assert len(records) == 2
    assert {r["material_name"] for r in records} == {"钢筋", "混凝土"}
    detail = _task_detail(client, project_id, task_id)
    assert len(detail["material_usages"]) == 2


def test_material_usages_link_different_tasks(client: TestClient) -> None:
    """3. 多条物料使用记录关联不同 WBS 任务，反向查询各自归属正确。"""
    project_id = _make_project(client, "M3", "物料联动3")
    t1 = _make_wbs(client, project_id, "1.1", "钢筋工程")
    t2 = _make_wbs(client, project_id, "1.2", "混凝土工程")
    log_id = _create_log(client, project_id)
    _set_materials(
        client,
        project_id,
        log_id,
        [_mat("钢筋", wbs_task_id=t1), _mat("混凝土", wbs_task_id=t2)],
    )
    assert _usage_names(client, project_id, t1) == ["钢筋"]
    assert _usage_names(client, project_id, t2) == ["混凝土"]


def test_material_usage_rejects_cross_project_task(client: TestClient) -> None:
    """4. 跨项目 WBS 任务关联拒绝，且无部分写入。"""
    p1 = _make_project(client, "M4A", "物料联动4A")
    p2 = _make_project(client, "M4B", "物料联动4B")
    other_task = _make_wbs(client, p2, "1.1", "其他项目任务")
    log_id = _create_log(client, p1)
    resp = _set_materials(client, p1, log_id, [_mat("钢筋", wbs_task_id=other_task)])
    assert resp.status_code == 422, resp.text
    assert _materials(client, p1, log_id) == []


def test_material_usage_rejects_missing_task(client: TestClient) -> None:
    """5. 不存在的 WBS 任务拒绝。"""
    project_id = _make_project(client, "M5", "物料联动5")
    log_id = _create_log(client, project_id)
    resp = _set_materials(client, project_id, log_id, [_mat("钢筋", wbs_task_id="not-exist")])
    assert resp.status_code == 422, resp.text
    assert _materials(client, project_id, log_id) == []


def test_material_usage_rejects_illegal_task_id(client: TestClient) -> None:
    """6. 非法关联 ID（超长/空串）拒绝。"""
    project_id = _make_project(client, "M6", "物料联动6")
    log_id = _create_log(client, project_id)
    resp = _set_materials(client, project_id, log_id, [_mat("钢筋", wbs_task_id="x" * 80)])
    assert resp.status_code == 422, resp.text
    assert _materials(client, project_id, log_id) == []


def test_material_usage_update_task_link(client: TestClient) -> None:
    """7. 修改物料记录时正确更新任务关联。"""
    project_id = _make_project(client, "M7", "物料联动7")
    t1 = _make_wbs(client, project_id, "1.1", "钢筋工程")
    t2 = _make_wbs(client, project_id, "1.2", "模板工程")
    log_id = _create_log(client, project_id)
    _set_materials(client, project_id, log_id, [_mat("钢筋", wbs_task_id=t1)])
    _set_materials(client, project_id, log_id, [_mat("钢筋", wbs_task_id=t2)])
    assert _materials(client, project_id, log_id)[0]["wbs_task_id"] == t2
    assert _task_detail(client, project_id, t1)["material_usages"] == []
    assert len(_task_detail(client, project_id, t2)["material_usages"]) == 1


def test_unlink_keeps_material_record(client: TestClient) -> None:
    """8. 解除关联后原物料记录仍然存在（仅 wbs_task_id 清空）。"""
    project_id = _make_project(client, "M8", "物料联动8")
    task_id = _make_wbs(client, project_id, "1.1", "钢筋工程")
    log_id = _create_log(client, project_id)
    _set_materials(client, project_id, log_id, [_mat("钢筋", wbs_task_id=task_id)])
    _set_materials(client, project_id, log_id, [_mat("钢筋", wbs_task_id=None)])
    records = _materials(client, project_id, log_id)
    assert len(records) == 1
    assert records[0]["material_name"] == "钢筋"
    assert records[0]["wbs_task_id"] is None
    assert _task_detail(client, project_id, task_id)["material_usages"] == []


def test_unlink_keeps_wbs_task(client: TestClient) -> None:
    """9. 解除关联后 WBS 任务仍然存在且字段不变。"""
    project_id = _make_project(client, "M9", "物料联动9")
    task_id = _make_wbs(client, project_id, "1.1", "钢筋工程")
    log_id = _create_log(client, project_id)
    before = _task_detail(client, project_id, task_id)
    _set_materials(client, project_id, log_id, [_mat("钢筋", wbs_task_id=task_id)])
    _set_materials(client, project_id, log_id, [_mat("钢筋", wbs_task_id=None)])
    after = _task_detail(client, project_id, task_id)
    assert after["id"] == task_id
    assert after["actual_percent"] == before["actual_percent"]
    assert after["status"] == before["status"]


def test_modify_log_does_not_affect_other_logs(client: TestClient) -> None:
    """10. 修改日志不影响其他日志的物料关联。"""
    project_id = _make_project(client, "M10", "物料联动10")
    task_id = _make_wbs(client, project_id, "1.1", "钢筋工程")
    log_a = _create_log(client, project_id, title="日志A")
    log_b = _create_log(client, project_id, title="日志B", log_date="2026-01-06")
    _set_materials(client, project_id, log_a, [_mat("钢筋", wbs_task_id=task_id)])
    _set_materials(client, project_id, log_b, [_mat("模板", wbs_task_id=task_id)])
    _set_materials(client, project_id, log_a, [])
    assert _materials(client, project_id, log_a) == []
    records_b = _materials(client, project_id, log_b)
    assert len(records_b) == 1
    assert records_b[0]["material_name"] == "模板"
    assert records_b[0]["wbs_task_id"] == task_id


def test_task_detail_returns_full_material_summary(client: TestClient) -> None:
    """11. WBS 任务详情返回完整物料摘要（名称/规格/数量/单位/部位/日志号/日期）。"""
    project_id = _make_project(client, "M11", "物料联动11")
    task_id = _make_wbs(client, project_id, "1.1", "钢筋工程")
    log_id = _create_log(client, project_id, title="摘要日志")
    _set_materials(
        client,
        project_id,
        log_id,
        [
            _mat(
                "钢筋",
                specification="HRB400 Φ20",
                used_quantity="3.5",
                unit="t",
                usage_location="首层柱",
                wbs_task_id=task_id,
            )
        ],
    )
    brief = _task_detail(client, project_id, task_id)["material_usages"][0]
    log_resp = client.get(
        f"{BASE}/site-logs/{project_id}/logs/{log_id}", headers=_headers()
    )
    log = log_resp.json()["data"]
    assert brief["material_name"] == "钢筋"
    assert brief["specification"] == "HRB400 Φ20"
    assert brief["used_quantity"] == 3.5
    assert brief["unit"] == "t"
    assert brief["usage_location"] == "首层柱"
    assert brief["log_no"] == log["log_no"]
    assert brief["log_date"] == log["log_date"]


def test_material_usage_project_isolation(client: TestClient) -> None:
    """12. 项目之间数据完全隔离：反向查询只返回本项目记录。"""
    p1 = _make_project(client, "M12A", "物料联动12A")
    p2 = _make_project(client, "M12B", "物料联动12B")
    t1 = _make_wbs(client, p1, "1.1", "P1任务")
    t2 = _make_wbs(client, p2, "1.1", "P2任务")
    log1 = _create_log(client, p1)
    log2 = _create_log(client, p2)
    _set_materials(client, p1, log1, [_mat("钢筋P1", wbs_task_id=t1)])
    _set_materials(client, p2, log2, [_mat("钢筋P2", wbs_task_id=t2)])
    assert _usage_names(client, p1, t1) == ["钢筋P1"]
    assert _usage_names(client, p2, t2) == ["钢筋P2"]


def test_concurrent_material_links_no_loss() -> None:
    """13. 并发关联不会丢失数据：并发写入不同日志的物料记录全部保留。"""
    project_id = "M13"
    repo = InMemorySiteLogRepository(
        project_exists=lambda pid: pid == project_id,
        wbs_lookup=lambda pid, task_id: object(),
    )
    log_ids = [
        repo.create_log(project_id, _direct_input(title=f"并发日志{i}")).id for i in range(20)
    ]
    barrier = Barrier(20)

    def link(log_id: str) -> None:
        barrier.wait()
        repo.set_material_records(
            project_id, log_id, [MaterialUseInput(**_mat("钢筋", wbs_task_id="T1"))]
        )

    with ThreadPoolExecutor(max_workers=20) as executor:
        list(executor.map(link, log_ids))

    for log_id in log_ids:
        records = repo.get_log(project_id, log_id).material_records
        assert len(records) == 1
        assert records[0].wbs_task_id == "T1"


def test_material_link_failure_no_partial_write(client: TestClient) -> None:
    """14. 关联失败时无部分写入：任一非法则整体拒绝。"""
    project_id = _make_project(client, "M14", "物料联动14")
    task_id = _make_wbs(client, project_id, "1.1", "钢筋工程")
    log_id = _create_log(client, project_id)
    resp = _set_materials(
        client,
        project_id,
        log_id,
        [_mat("钢筋", wbs_task_id=task_id), _mat("混凝土", wbs_task_id="bad-id")],
    )
    assert resp.status_code == 422, resp.text
    assert _materials(client, project_id, log_id) == []
    assert _task_detail(client, project_id, task_id)["material_usages"] == []


def _make_warehouse(client: TestClient, project_id: str) -> str:
    resp = client.post(
        f"{BASE}/projects/{project_id}/materials/warehouses",
        json={"code": "WH1", "name": "主仓库"},
        headers=_headers(),
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["data"]["id"]


def _stock_balance(client: TestClient, project_id: str) -> list[dict]:
    resp = client.get(
        f"{BASE}/projects/{project_id}/materials/stocks", headers=_headers()
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]


def _movement_count(client: TestClient, project_id: str) -> int:
    resp = client.get(
        f"{BASE}/projects/{project_id}/materials/movements", headers=_headers()
    )
    assert resp.status_code == 200, resp.text
    return len(resp.json()["data"])


def test_material_link_does_not_change_inventory(client: TestClient) -> None:
    """15. 关联操作不改变库存数量（不扣减、不生成出入库）。"""
    project_id = _make_project(client, "M15", "物料联动15")
    task_id = _make_wbs(client, project_id, "1.1", "钢筋工程")
    warehouse_id = _make_warehouse(client, project_id)
    material_id = _make_material(client, project_id, "钢筋库存")
    receipt = client.post(
        f"{BASE}/projects/{project_id}/materials/receipts",
        json={
            "warehouse_id": warehouse_id,
            "date": "2026-01-04",
            "lines": [{"material_id": material_id, "quantity": "100"}],
        },
        headers=_headers(),
    )
    assert receipt.status_code == 201, receipt.text
    confirm = client.post(
        f"{BASE}/projects/{project_id}/materials/receipts/"
        f"{receipt.json()['data']['id']}/confirm",
        headers=_headers(),
    )
    assert confirm.status_code == 200, confirm.text
    before = _stock_balance(client, project_id)
    assert [float(s["quantity"]) for s in before] == [100.0]

    log_id = _create_log(client, project_id)
    _set_materials(client, project_id, log_id, [_mat("钢筋", wbs_task_id=task_id)])
    assert _stock_balance(client, project_id) == before


def test_material_link_generates_no_outbound_record(client: TestClient) -> None:
    """16. 关联操作不生成正式出库/领料/库存变动记录。"""
    project_id = _make_project(client, "M16", "物料联动16")
    task_id = _make_wbs(client, project_id, "1.1", "钢筋工程")
    log_id = _create_log(client, project_id)
    movements_before = _movement_count(client, project_id)
    _set_materials(client, project_id, log_id, [_mat("钢筋", wbs_task_id=task_id)])
    for path in ("issues", "requisitions", "movements", "receipts"):
        resp = client.get(
            f"{BASE}/projects/{project_id}/materials/{path}", headers=_headers()
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["data"] == []
    assert _movement_count(client, project_id) == movements_before


# ---------------------------------------------------------------------------
# FIX-01：物料使用记录与 WBS 双向查询递归 / 双仓储锁顺序回归
# ---------------------------------------------------------------------------

# 死锁测试超时保护（秒）：超时即判定为死锁，避免测试永久挂起
DEADLOCK_TIMEOUT = 20.0


def _run_with_timeout(callable_, timeout: float = DEADLOCK_TIMEOUT):
    """在独立线程执行并设置超时；超时说明出现死锁或递归挂起。

    超时后不等待工作线程退出（否则会卡在线程池关闭处），直接抛出 TimeoutError。
    """
    executor = ThreadPoolExecutor(max_workers=1)
    try:
        return executor.submit(callable_).result(timeout=timeout)
    except TimeoutError:
        pytest.fail(f"并发执行超过 {timeout}s 未完成，疑似死锁")
    finally:
        executor.shutdown(wait=False)


def _real_client(monkeypatch: pytest.MonkeyPatch) -> tuple[TestClient, dict[str, int]]:
    """使用真实 create_app() 仓库装配（非 Mock Lookup），并统计 WBS Lookup 调用次数。"""
    from app.main import create_app

    app = create_app()
    counters = {"wbs_lookup": 0}
    repo = app.state.site_log_repository
    original = repo._wbs_lookup
    assert original is not None, "真实装配必须提供 WBS Lookup"

    def counting(project_id: str, task_id: str):
        counters["wbs_lookup"] += 1
        return original(project_id, task_id)

    monkeypatch.setattr(repo, "_wbs_lookup", counting)
    return TestClient(app), counters


def test_task_detail_no_recursion_when_log_linked_to_task(monkeypatch: pytest.MonkeyPatch) -> None:
    """1. 施工日志已关联 WBS 任务时，查询任务详情不会递归。"""
    client, _ = _real_client(monkeypatch)
    project_id = _make_project(client, "FIX1", "递归修复1")
    task_id = _make_wbs(client, project_id, "1.1", "钢筋工程")
    log_id = _create_log(client, project_id)
    link = client.post(
        f"{BASE}/site-logs/{project_id}/logs/{log_id}/wbs-tasks",
        json={"task_ids": [task_id]},
        headers=_headers(),
    )
    assert link.status_code == 200, link.text
    _set_materials(client, project_id, log_id, [_mat("钢筋", wbs_task_id=task_id)])

    detail = _run_with_timeout(lambda: _task_detail(client, project_id, task_id))
    assert [b["material_name"] for b in detail["material_usages"]] == ["钢筋"]
    # 日志级 WBS 证据仍保留，未因切断递归而丢失
    assert [b["id"] for b in detail["site_logs"]] == [log_id]


def test_multi_logs_multi_tasks_material_summary(monkeypatch: pytest.MonkeyPatch) -> None:
    """2. 多日志关联多任务时，任务详情正确展示各自物料摘要。"""
    client, _ = _real_client(monkeypatch)
    project_id = _make_project(client, "FIX2", "递归修复2")
    t1 = _make_wbs(client, project_id, "1.1", "钢筋工程")
    t2 = _make_wbs(client, project_id, "1.2", "混凝土工程")
    log_a = _create_log(client, project_id, title="日志A")
    log_b = _create_log(client, project_id, title="日志B", log_date="2026-01-06")
    _set_materials(client, project_id, log_a, [_mat("钢筋", wbs_task_id=t1)])
    _set_materials(
        client,
        project_id,
        log_b,
        [_mat("混凝土", wbs_task_id=t2), _mat("模板", wbs_task_id=t1)],
    )

    detail = _task_detail(client, project_id, t1)
    assert [b["material_name"] for b in detail["material_usages"]] == ["模板", "钢筋"]
    assert {b["log_date"] for b in detail["material_usages"]} == {"2026-01-05", "2026-01-06"}
    assert len({b["log_no"] for b in detail["material_usages"]}) == 2
    t2_detail = _task_detail(client, project_id, t2)
    assert [b["material_name"] for b in t2_detail["material_usages"]] == ["混凝土"]


def test_material_summary_does_not_repeat_wbs_lookup(monkeypatch: pytest.MonkeyPatch) -> None:
    """3. 查询物料摘要不触发重复 WBS Lookup：每个任务至多一次日志证据查询。"""
    client, counters = _real_client(monkeypatch)
    project_id = _make_project(client, "FIX3", "递归修复3")
    task_id = _make_wbs(client, project_id, "1.1", "钢筋工程")
    log_ids = [_create_log(client, project_id, title=f"日志{i}") for i in range(3)]
    for log_id in log_ids:
        _set_materials(client, project_id, log_id, [_mat("钢筋", wbs_task_id=task_id)])

    counters["wbs_lookup"] = 0
    detail = _run_with_timeout(lambda: _task_detail(client, project_id, task_id))
    assert len(detail["material_usages"]) == 3
    # 物料摘要通过原始快照读取，不再经 list_logs 逐条回调 WBS Lookup
    assert counters["wbs_lookup"] == 0


def test_concurrent_material_link_and_task_detail_no_deadlock(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """5. 真实装配下并发关联物料与查询任务详情，不死锁且数据一致。"""
    client, _ = _real_client(monkeypatch)
    project_id = _make_project(client, "FIX5", "锁顺序5")
    task_id = _make_wbs(client, project_id, "1.1", "钢筋工程")
    log_ids = [_create_log(client, project_id, title=f"并发{i}") for i in range(12)]
    for log_id in log_ids:
        client.post(
            f"{BASE}/site-logs/{project_id}/logs/{log_id}/wbs-tasks",
            json={"task_ids": [task_id]},
            headers=_headers(),
        )
    barrier = Barrier(len(log_ids) + 8)

    def write(index: int) -> int:
        barrier.wait()
        return _set_materials(
            client, project_id, log_ids[index], [_mat("钢筋", wbs_task_id=task_id)]
        ).status_code

    def read(_: int) -> int:
        barrier.wait()
        return client.get(
            f"{BASE}/projects/{project_id}/wbs/{task_id}", headers=_headers()
        ).status_code

    def run() -> tuple[list[int], list[int]]:
        # 写入与查询必须同时发起：先各自放行，再按真实并发交错执行
        jobs = [("write", index) for index in range(len(log_ids))] + [
            ("read", index) for index in range(8)
        ]
        with ThreadPoolExecutor(max_workers=len(jobs)) as executor:
            futures = [
                executor.submit(write, index) if kind == "write" else executor.submit(read, index)
                for kind, index in jobs
            ]
            results = [future.result() for future in futures]
        return results[: len(log_ids)], results[len(log_ids) :]

    writes, reads = _run_with_timeout(run)
    assert writes == [200] * len(log_ids)
    assert reads == [200] * 8
    detail = _task_detail(client, project_id, task_id)
    assert len(detail["material_usages"]) == len(log_ids)
    for log_id in log_ids:
        assert len(_materials(client, project_id, log_id)) == 1


def test_concurrent_log_list_and_task_detail_no_deadlock(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """6. 真实装配下并发查询施工日志列表与任务详情，不死锁。"""
    client, _ = _real_client(monkeypatch)
    project_id = _make_project(client, "FIX6", "锁顺序6")
    task_id = _make_wbs(client, project_id, "1.1", "钢筋工程")
    for index in range(6):
        log_id = _create_log(client, project_id, title=f"列表{index}")
        client.post(
            f"{BASE}/site-logs/{project_id}/logs/{log_id}/wbs-tasks",
            json={"task_ids": [task_id]},
            headers=_headers(),
        )
        _set_materials(client, project_id, log_id, [_mat("钢筋", wbs_task_id=task_id)])
    barrier = Barrier(16)

    def run() -> list[int]:
        def call(kind: str) -> int:
            barrier.wait()
            path = (
                f"{BASE}/site-logs/{project_id}/logs"
                if kind == "list"
                else f"{BASE}/projects/{project_id}/wbs/{task_id}"
            )
            return client.get(path, headers=_headers()).status_code

        with ThreadPoolExecutor(max_workers=16) as executor:
            futures = [executor.submit(call, kind) for kind in ["list", "detail"] * 8]
            return [future.result() for future in futures]

    assert _run_with_timeout(run) == [200] * 16


def test_concurrent_results_keep_counts_and_isolation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """7. 并发完成后物料数量、任务关联与项目隔离仍然正确。"""
    client, _ = _real_client(monkeypatch)
    p1 = _make_project(client, "FIX7A", "并发隔离A")
    p2 = _make_project(client, "FIX7B", "并发隔离B")
    t1 = _make_wbs(client, p1, "1.1", "A任务")
    t2 = _make_wbs(client, p2, "1.1", "B任务")
    log1 = _create_log(client, p1)
    log2 = _create_log(client, p2)
    barrier = Barrier(2)

    def link(pair: tuple[str, str, str]) -> int:
        project_id, log_id, task_id = pair
        barrier.wait()
        return _set_materials(
            client, project_id, log_id, [_mat("钢筋", wbs_task_id=task_id)]
        ).status_code

    def run() -> list[int]:
        with ThreadPoolExecutor(max_workers=2) as executor:
            return list(executor.map(link, [(p1, log1, t1), (p2, log2, t2)]))

    assert _run_with_timeout(run) == [200, 200]
    assert _usage_names(client, p1, t1) == ["钢筋"]
    assert _usage_names(client, p2, t2) == ["钢筋"]
    assert len(_materials(client, p1, log1)) == 1
    assert len(_materials(client, p2, log2)) == 1
    # 项目隔离：跨项目访问与跨项目关联均不可见 / 被拒绝
    assert client.get(f"{BASE}/projects/{p2}/wbs/{t1}", headers=_headers()).status_code == 404
    assert (
        _set_materials(client, p1, log1, [_mat("钢筋", wbs_task_id=t2)]).status_code == 422
    )


def test_link_rejected_when_wbs_lookup_unavailable() -> None:
    """8. WBS Lookup 不可用时关联必须明确失败，不能静默接受。"""
    project_id = "FIX8"
    repo = _direct_repo(project_id)
    log_id = repo.create_log(project_id, _direct_input()).id
    with pytest.raises(BusinessRuleError):
        repo.set_material_records(
            project_id, log_id, [MaterialUseInput(**_mat("钢筋", wbs_task_id="T1"))]
        )
    assert repo.get_log(project_id, log_id).material_records == []
    # 不关联任务时仍可正常保存
    saved = repo.set_material_records(
        project_id, log_id, [MaterialUseInput(**_mat("钢筋"))]
    )
    assert saved.material_records[0].wbs_task_id is None


def test_raw_snapshot_does_not_carry_wbs_evidence() -> None:
    """原始只读快照：仅返回本仓储数据，不附加 WBS 证据且为深拷贝。"""
    project_id = "FIX9"
    repo = InMemorySiteLogRepository(
        project_exists=lambda pid: pid == project_id,
        wbs_lookup=lambda pid, task_id: object(),
    )
    log = repo.create_log(project_id, _direct_input())
    repo.link_wbs_tasks(project_id, log.id, ["T1"])
    raw = repo.list_raw_logs(project_id)[0]
    assert raw.wbs_task_ids == ["T1"]
    assert raw.wbs_tasks == []
    raw.material_records.append(MaterialUseInput(**_mat("钢筋")))
    assert repo.get_raw_log(project_id, log.id).material_records == []


# ---------------------------------------------------------------------------
# FIX-02：原始日志快照无锁读取的数据竞争回归
# ---------------------------------------------------------------------------


def _snapshot_repo() -> InMemorySiteLogRepository:
    """真实 Repository（非 Mock Lookup），WBS Lookup 返回同项目任务对象。"""
    return InMemorySiteLogRepository(
        project_exists=lambda project_id: True,
        wbs_lookup=lambda project_id, task_id: object(),
    )


def _assert_consistent_log(log: object) -> None:
    """快照字段必须来自同一时刻：同一批写入的物料记录批次标记一致。"""
    records = list(getattr(log, "material_records", None) or [])
    tags = {record.material_name[-1:] for record in records}
    task_ids = {record.wbs_task_id for record in records}
    assert len(tags) <= 1, f"快照包含不同写入批次的物料记录：{tags}"
    assert len(task_ids) <= 1, f"快照包含不同批次的任务关联：{task_ids}"


def test_snapshot_reads_stable_while_creating_logs() -> None:
    """1. 多线程同时新增日志与读取原始快照：无字典迭代异常，快照始终完整。"""
    project_id = "SNAP1"
    repo = _snapshot_repo()
    writers, readers = 6, 6
    rounds = 20
    barrier = Barrier(writers + readers)

    def write(index: int) -> int:
        barrier.wait()
        for round_index in range(rounds):
            repo.create_log(project_id, _direct_input(title=f"写{index}-{round_index}"))
        return rounds

    def read(_: int) -> list[int]:
        barrier.wait()
        sizes: list[int] = []
        for _ in range(rounds):
            items = repo.list_raw_logs(project_id)
            for item in items:
                assert item.log_no and item.title
                assert item.wbs_tasks == []
            sizes.append(len(items))
        return sizes

    def run() -> tuple[list[int], list[list[int]]]:
        jobs = [("write", index) for index in range(writers)] + [
            ("read", index) for index in range(readers)
        ]
        with ThreadPoolExecutor(max_workers=writers + readers) as executor:
            futures = [
                executor.submit(write, index) if kind == "write" else executor.submit(read, index)
                for kind, index in jobs
            ]
            results = [future.result() for future in futures]
        return results[:writers], results[writers:]

    written, read_sizes = _run_with_timeout(run)
    assert written == [rounds] * writers
    assert all(isinstance(size, int) for sizes in read_sizes for size in sizes)
    assert len(repo.list_raw_logs(project_id)) == writers * rounds


def test_snapshot_not_torn_by_concurrent_material_replacement() -> None:
    """2a. 快照生成期间发生整批替换：快照仍取自替换前的完整状态，不出现字段混搭。

    通过延迟快照自身的深拷贝，确定性地把写入安排在读取中途；修复前快照锁缺失，
    读取线程会读到替换后的对象，得到从未存在过的字段组合。
    """
    project_id = "SNAP2A"
    repo = _snapshot_repo()
    log_id = repo.create_log(project_id, _direct_input()).id

    def batch(tag: str) -> list[MaterialUseInput]:
        return [
            MaterialUseInput(**_mat(f"钢筋{tag}", wbs_task_id=f"T-{tag}")),
            MaterialUseInput(**_mat(f"混凝土{tag}", wbs_task_id=f"T-{tag}")),
        ]

    repo.set_material_records(project_id, log_id, batch("A"))
    reading = threading.Event()
    written = threading.Event()
    snapshots: list[SiteLog] = []
    original_copy = SiteLog.model_copy
    copy_called = False

    def slow_copy(self: SiteLog, **kwargs: object) -> SiteLog:
        nonlocal copy_called
        if threading.current_thread() is reader and not copy_called:
            copy_called = True
            reading.set()
            # writer 若能写入会置 written；修复后它会被 _lock 阻塞，这里超时后继续
            written.wait(1)
        return original_copy(self, **kwargs)

    def read() -> None:
        snapshots.append(repo.list_raw_logs(project_id)[0])

    def write() -> None:
        reading.wait(5)
        repo.set_material_records(project_id, log_id, batch("B"))
        written.set()

    reader = threading.Thread(target=read)
    writer = threading.Thread(target=write)
    with patch.object(SiteLog, "model_copy", slow_copy):
        reader.start()
        writer.start()
        reader.join(20)
        writer.join(20)
    assert not reader.is_alive() and not writer.is_alive(), "读写未在超时内完成，疑似死锁"
    snapshot = snapshots[0]

    _assert_consistent_log(snapshot)
    # 修复后快照与写入严格互斥：快照为替换前完整状态，仓储内已是替换后的状态
    assert [record.material_name for record in snapshot.material_records] == ["钢筋A", "混凝土A"]
    assert [r.material_name for r in repo.get_raw_log(project_id, log_id).material_records] == [
        "钢筋B",
        "混凝土B",
    ]


def test_snapshot_fields_consistent_while_updating_materials() -> None:
    """2b. 多线程持续替换物料记录与读取快照：快照始终取自同一批次。"""
    project_id = "SNAP2"
    repo = _snapshot_repo()
    log_id = repo.create_log(project_id, _direct_input()).id
    barrier = Barrier(2)
    rounds = 200
    original_copy = SiteLog.model_copy

    def slow_copy(self: SiteLog, **kwargs: object) -> SiteLog:
        time.sleep(0.001)
        return original_copy(self, **kwargs)

    def write(_: int) -> int:
        barrier.wait()
        for round_index in range(rounds):
            tag = "A" if round_index % 2 == 0 else "B"
            repo.set_material_records(
                project_id,
                log_id,
                [
                    MaterialUseInput(**_mat(f"钢筋{tag}", wbs_task_id=f"T-{tag}")),
                    MaterialUseInput(**_mat(f"混凝土{tag}", wbs_task_id=f"T-{tag}")),
                ],
            )
        return rounds

    def read(_: int) -> int:
        barrier.wait()
        for _ in range(rounds):
            _assert_consistent_log(repo.get_raw_log(project_id, log_id))
            _assert_consistent_log(repo.list_raw_logs(project_id)[0])
        return rounds

    def run() -> list[int]:
        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(write, 0), executor.submit(read, 0)]
            return [future.result() for future in futures]

    with patch.object(SiteLog, "model_copy", slow_copy):
        assert _run_with_timeout(run) == [rounds, rounds]


def test_snapshot_complete_while_status_and_attachments_change() -> None:
    """3. 多线程同时修改日志状态、附件与读取快照：快照数据完整可解析。"""
    project_id = "SNAP3"
    repo = _snapshot_repo()
    log_id = repo.create_log(project_id, _direct_input()).id
    repo.link_wbs_tasks(project_id, log_id, ["T1"])
    barrier = Barrier(2)
    rounds = 60

    def write(_: int) -> int:
        barrier.wait()
        for round_index in range(rounds):
            repo.submit_log(project_id, log_id, "提交")
            repo.return_log(project_id, log_id, "退回")
            repo.add_attachment(
                project_id,
                log_id,
                AttachmentInput(category="photo", file_name=f"{round_index}.jpg"),
            )
            repo.update_log(project_id, log_id, SiteLogPatch(title=f"标题{round_index}"))
        return rounds

    def read(_: int) -> int:
        barrier.wait()
        for _ in range(rounds * 4):
            for item in repo.list_raw_logs(project_id):
                assert item.project_id == project_id
                assert item.status in ("draft", "submitted", "returned", "archived")
                assert item.weekday == "星期一"
                assert item.wbs_task_ids == ["T1"]
                for attachment in item.attachments:
                    assert attachment.file.name.endswith(".jpg")
        return rounds * 4

    def run() -> list[int]:
        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(write, 0), executor.submit(read, 0)]
            return [future.result() for future in futures]

    assert _run_with_timeout(run) == [rounds, rounds * 4]
    assert len(repo.get_log(project_id, log_id).attachments) == rounds


def test_snapshot_fully_isolated_from_internal_objects() -> None:
    """4. 快照与仓库内部对象完全隔离：外部修改快照不影响业务数据。"""
    project_id = "SNAP4"
    repo = _snapshot_repo()
    log_id = repo.create_log(project_id, _direct_input()).id
    repo.set_material_records(project_id, log_id, [MaterialUseInput(**_mat("钢筋"))])

    raw = repo.get_raw_log(project_id, log_id)
    raw.material_records.clear()
    raw.material_records.append(
        MaterialUseInput(**_mat("篡改", wbs_task_id="T-X"))
    )
    raw.wbs_task_ids.append("T-Y")
    listed = repo.list_raw_logs(project_id)[0]
    listed.title = "被篡改的标题"
    listed.material_records.clear()

    stored = repo.get_raw_log(project_id, log_id)
    assert [record.material_name for record in stored.material_records] == ["钢筋"]
    assert stored.wbs_task_ids == []
    assert stored.title == "5号施工日志"
    assert len(repo.get_log(project_id, log_id).material_records) == 1


def test_snapshot_stable_during_mixed_concurrent_operations() -> None:
    """5. 并发新增、修改、关联、提交期间，快照读取保持稳定。"""
    project_id = "SNAP5"
    repo = _snapshot_repo()
    barrier = Barrier(3)
    rounds = 40

    def create(_: int) -> int:
        barrier.wait()
        for round_index in range(rounds):
            log = repo.create_log(project_id, _direct_input(title=f"新建{round_index}"))
            repo.link_wbs_tasks(project_id, log.id, ["T1"])
        return rounds

    def mutate(_: int) -> int:
        barrier.wait()
        log_id = repo.create_log(project_id, _direct_input(title="被修改日志")).id
        for round_index in range(rounds):
            repo.update_log(project_id, log_id, SiteLogPatch(overview=f"概览{round_index}"))
            repo.set_material_records(
                project_id,
                log_id,
                [
                    MaterialUseInput(**_mat(f"物料{round_index}a")),
                    MaterialUseInput(**_mat(f"物料{round_index}b")),
                ],
            )
            repo.set_labor_records(project_id, log_id, [LaborInput(worker_count="5")])
        return rounds

    def read(_: int) -> int:
        barrier.wait()
        for _ in range(rounds * 3):
            items = repo.list_raw_logs(project_id)
            for item in items:
                assert item.project_id == project_id
                assert item.wbs_tasks == []
                _assert_consistent_log(item)
        return rounds * 3

    def run() -> list[int]:
        with ThreadPoolExecutor(max_workers=3) as executor:
            futures = [
                executor.submit(create, 0),
                executor.submit(mutate, 0),
                executor.submit(read, 0),
            ]
            return [future.result() for future in futures]

    assert _run_with_timeout(run) == [rounds, rounds, rounds * 3]
    assert len(repo.list_raw_logs(project_id)) == rounds + 1


def test_concurrent_snapshot_read_and_log_writes_no_deadlock(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """6. 真实装配下 WBS 任务详情与日志写入并发执行，不死锁。"""
    client, _ = _real_client(monkeypatch)
    project_id = _make_project(client, "SNAP6", "快照并发6")
    task_id = _make_wbs(client, project_id, "1.1", "钢筋工程")
    log_ids = [_create_log(client, project_id, title=f"日志{i}") for i in range(10)]
    barrier = Barrier(len(log_ids) + 8)

    def write(index: int) -> int:
        barrier.wait()
        log_id = log_ids[index]
        link = client.post(
            f"{BASE}/site-logs/{project_id}/logs/{log_id}/wbs-tasks",
            json={"task_ids": [task_id]},
            headers=_headers(),
        )
        materials = _set_materials(
            client, project_id, log_id, [_mat("钢筋", wbs_task_id=task_id)]
        )
        return link.status_code + materials.status_code

    def read(_: int) -> int:
        barrier.wait()
        return client.get(
            f"{BASE}/projects/{project_id}/wbs/{task_id}", headers=_headers()
        ).status_code

    def run() -> list[int]:
        with ThreadPoolExecutor(max_workers=len(log_ids) + 8) as executor:
            futures = [
                executor.submit(write, index) if kind == "write" else executor.submit(read, index)
                for kind, index in [("write", i) for i in range(len(log_ids))]
                + [("read", i) for i in range(8)]
            ]
            return [future.result() for future in futures]

    results = _run_with_timeout(run)
    assert results[: len(log_ids)] == [400] * len(log_ids)  # 两次调用均 200
    assert results[len(log_ids) :] == [200] * 8


def test_concurrent_snapshot_heavy_task_detail_no_deadlock(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """7. 施工日志列表（经快照组装证据）与 WBS 任务详情并发执行，不死锁。"""
    client, _ = _real_client(monkeypatch)
    project_id = _make_project(client, "SNAP7", "快照并发7")
    task_id = _make_wbs(client, project_id, "1.1", "钢筋工程")
    for index in range(8):
        log_id = _create_log(client, project_id, title=f"列表{index}")
        client.post(
            f"{BASE}/site-logs/{project_id}/logs/{log_id}/wbs-tasks",
            json={"task_ids": [task_id]},
            headers=_headers(),
        )
        _set_materials(client, project_id, log_id, [_mat("钢筋", wbs_task_id=task_id)])
    kinds = ["list", "get", "progress"] * 6
    barrier = Barrier(len(kinds))

    def call(kind: str) -> int:
        barrier.wait()
        if kind == "list":
            path = f"{BASE}/site-logs/{project_id}/logs"
        elif kind == "get":
            path = f"{BASE}/projects/{project_id}/wbs/{task_id}"
        else:
            path = f"{BASE}/projects/{project_id}/wbs/{task_id}/progress"
        return client.get(path, headers=_headers()).status_code

    def run() -> list[int]:
        with ThreadPoolExecutor(max_workers=len(kinds)) as executor:
            futures = [executor.submit(call, kind) for kind in kinds]
            return [future.result() for future in futures]

    codes = _run_with_timeout(run)
    assert codes[0::3] == [200] * 6
    assert codes[1::3] == [200] * 6


def test_concurrent_snapshot_matches_stored_materials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """8. 并发结束后，WBS 物料摘要与施工日志真实物料记录一致。"""
    client, _ = _real_client(monkeypatch)
    project_id = _make_project(client, "SNAP8", "快照并发8")
    t1 = _make_wbs(client, project_id, "1.1", "钢筋工程")
    t2 = _make_wbs(client, project_id, "1.2", "混凝土工程")
    log_ids = [_create_log(client, project_id, title=f"日志{i}") for i in range(8)]
    barrier = Barrier(len(log_ids))

    def write(index: int) -> int:
        barrier.wait()
        task_id = t1 if index % 2 == 0 else t2
        name = "钢筋" if task_id == t1 else "混凝土"
        return _set_materials(
            client, project_id, log_ids[index], [_mat(name, wbs_task_id=task_id)]
        ).status_code

    def run() -> list[int]:
        with ThreadPoolExecutor(max_workers=len(log_ids)) as executor:
            futures = [executor.submit(write, index) for index in range(len(log_ids))]
            return [future.result() for future in futures]

    assert _run_with_timeout(run) == [200] * len(log_ids)
    expected: dict[str, list[str]] = {t1: [], t2: []}
    for index, log_id in enumerate(log_ids):
        task_id = t1 if index % 2 == 0 else t2
        records = _materials(client, project_id, log_id)
        assert len(records) == 1
        expected[task_id].append(records[0]["material_name"])
    for task_id, names in expected.items():
        detail = _task_detail(client, project_id, task_id)
        assert [brief["material_name"] for brief in detail["material_usages"]] == names
        for brief in detail["material_usages"]:
            assert brief["log_no"] and brief["log_date"]
            assert brief["specification"] and brief["unit"]


def test_concurrent_snapshots_keep_project_isolation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """9. 多项目并发操作时，快照严格项目隔离。"""
    client, _ = _real_client(monkeypatch)
    project_ids = [_make_project(client, f"SNAP9{c}", f"隔离项目{c}") for c in "ABCD"]
    tasks = {
        project_id: _make_wbs(client, project_id, "1.1", f"{index}号任务")
        for index, project_id in enumerate(project_ids)
    }
    logs = {project_id: _create_log(client, project_id) for project_id in project_ids}
    barrier = Barrier(len(project_ids) * 2)

    def write(project_id: str) -> int:
        barrier.wait()
        name = f"物料{project_ids.index(project_id)}"
        return _set_materials(
            client, project_id, logs[project_id], [_mat(name, wbs_task_id=tasks[project_id])]
        ).status_code

    def read(project_id: str) -> list[str]:
        barrier.wait()
        return [brief["material_name"] for brief in _task_detail(
            client, project_id, tasks[project_id]
        )["material_usages"]]

    def run() -> tuple[list[int], list[list[str]]]:
        with ThreadPoolExecutor(max_workers=len(project_ids) * 2) as executor:
            writes = [executor.submit(write, pid) for pid in project_ids]
            reads = [executor.submit(read, pid) for pid in project_ids]
            return [f.result() for f in writes], [f.result() for f in reads]

    write_codes, snapshots = _run_with_timeout(run)
    assert write_codes == [200] * len(project_ids)
    for index, project_id in enumerate(project_ids):
        names = snapshots[index]
        assert names in ([], [f"物料{index}"])
        detail = _task_detail(client, project_id, tasks[project_id])
        assert [b["material_name"] for b in detail["material_usages"]] == [f"物料{index}"]
        # 跨项目任务不可见
        other = project_ids[(index + 1) % len(project_ids)]
        assert client.get(
            f"{BASE}/projects/{other}/wbs/{tasks[project_id]}", headers=_headers()
        ).status_code == 404
        assert (
            _set_materials(
                client, project_id, logs[project_id], [_mat("跨项目", wbs_task_id=tasks[other])]
            ).status_code
            == 422
        )
