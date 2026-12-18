"""工程质量管理接口测试：通过真实 API 验证内存仓储的业务规则、状态流转与统计。"""

from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app

# 后端逾期与时限判定统一按 UTC 时间比较，测试日期基准同样取 UTC 当日，
# 避免在 UTC+8 等时区跨日窗口内出现"本地日期比 UTC 日期晚一天"的误判。
_TODAY = datetime.now(UTC).date()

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
    return _new_project(client, "P-QLT-001")


def _url(project_id: str, suffix: str = "") -> str:
    return f"{BASE}/{project_id}/quality{suffix}"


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


def _standard(
    client: TestClient,
    project_id: str,
    name: str = "钢筋隐蔽工程验收标准",
    items: list[dict[str, Any]] | None = None,
    **extra: Any,
) -> dict[str, Any]:
    payload = {
        "name": name,
        "specialty": "structure",
        "subdivision": "主体结构",
        "subitem": "钢筋工程",
        "basis": "GB 50204",
        "version": "V1",
        "items": items
        if items is not None
        else [
            {
                "name": "钢筋规格",
                "category": "material",
                "method": "test_report",
                "standard": "符合设计要求",
                "acceptance_requirement": "规格型号与设计一致",
            },
            {
                "name": "保护层厚度",
                "category": "size",
                "method": "measure",
                "standard": "允许偏差 ±5mm",
                "acceptance_requirement": "抽检合格率 ≥ 90%",
            },
        ],
        **extra,
    }
    return dict(_data(client.post(_url(project_id, "/standards"), json=payload), 201))


def _lot(
    client: TestClient,
    project_id: str,
    standard_ids: list[str],
    name: str = "三层柱钢筋检验批",
    wbs_task_id: str | None = None,
    **extra: Any,
) -> dict[str, Any]:
    payload = {
        "name": name,
        "specialty": "structure",
        "subdivision": "主体结构",
        "subitem": "钢筋工程",
        "location": "3 号楼 三层",
        "team": "钢筋班",
        "construction_unit": "第一施工队",
        "supervisor_unit": "监理公司",
        "construction_date": "2026-03-01",
        "standard_ids": standard_ids,
        "wbs_task_id": wbs_task_id,
        **extra,
    }
    return dict(_data(client.post(_url(project_id, "/lots"), json=payload), 201))


def _pass_all(
    client: TestClient, project_id: str, lot: dict[str, Any], **extra: Any
) -> dict[str, Any]:
    payload = {
        "lot_id": lot["id"],
        "type": "process",
        "inspector": "张三",
        "checked_at": _iso(datetime(2026, 3, 2, 9, 0, tzinfo=UTC)),
        "location": lot["location"],
        "description": "工序检查",
        "items": [
            {"check_item_id": item["id"], "result": "qualified"} for item in lot["check_items"]
        ],
        **extra,
    }
    return dict(_data(client.post(_url(project_id, "/checks"), json=payload), 201))


def _advance(client: TestClient, project_id: str, lot_id: str, action: str) -> dict[str, Any]:
    return dict(
        _data(
            client.post(
                _url(project_id, f"/lots/{lot_id}/status"),
                json={"action": action, "operator": "监理", "note": ""},
            )
        )
    )


def _qualified_lot(
    client: TestClient, project_id: str, name: str = "验收用检验批"
) -> dict[str, Any]:
    standard = _standard(client, project_id, name=f"{name}标准")
    lot = _lot(client, project_id, [standard["id"]], name=name)
    _advance(client, project_id, lot["id"], "submit")
    _pass_all(client, project_id, lot)
    _advance(client, project_id, lot["id"], "start_inspection")
    _advance(client, project_id, lot["id"], "submit_for_acceptance")
    return _advance(client, project_id, lot["id"], "accept")


def _issue(
    client: TestClient,
    project_id: str,
    lot: dict[str, Any] | None = None,
    severity: str = "major",
    deadline: str | None = None,
    **extra: Any,
) -> dict[str, Any]:
    payload = {
        "title": "柱钢筋保护层不足",
        "type": "workmanship",
        "severity": severity,
        "discovered_at": _iso(datetime(2026, 3, 5, 10, 0, tzinfo=UTC)),
        "location": "3 号楼 三层",
        "description": "现场实测保护层偏小",
        "responsible_unit": "钢筋班",
        "responsible_person": "李四",
        "rectification_deadline": deadline or (_TODAY + timedelta(days=7)).isoformat(),
        **extra,
    }
    if lot is not None:
        payload["lot_id"] = lot["id"]
    return dict(_data(client.post(_url(project_id, "/issues"), json=payload), 201))


def _rectification(
    client: TestClient, project_id: str, issue: dict[str, Any], **extra: Any
) -> dict[str, Any]:
    payload = {
        "responsible_unit": "钢筋班",
        "responsible_person": "李四",
        "deadline": (_TODAY + timedelta(days=5)).isoformat(),
        "requirement": "增加保护层垫块并复测",
        "measures": "补加垫块、重新绑扎",
        "operator": "质检员",
        **extra,
    }
    return dict(
        _data(
            client.post(_url(project_id, f"/issues/{issue['id']}/rectifications"), json=payload),
            201,
        )
    )


def _submit(client: TestClient, project_id: str, rec: dict[str, Any]) -> dict[str, Any]:
    return dict(
        _data(
            client.post(
                _url(project_id, f"/rectifications/{rec['id']}/submit"),
                json={
                    "completed_at": _iso(datetime.now(UTC)),
                    "description": "已补加垫块并复测",
                    "result": "复测合格",
                    "operator": "李四",
                },
            )
        )
    )


def _review(
    client: TestClient,
    project_id: str,
    issue: dict[str, Any],
    result: str = "passed",
    opinion: str = "复测合格，同意关闭",
) -> dict[str, Any]:
    return dict(
        _data(
            client.post(
                _url(project_id, f"/issues/{issue['id']}/reviews"),
                json={
                    "reviewer": "王监理",
                    "reviewed_at": _TODAY.isoformat(),
                    "result": result,
                    "opinion": opinion,
                },
            ),
            201,
        )
    )


def _material(client: TestClient, project_id: str, **extra: Any) -> dict[str, Any]:
    """通过既有物料模块创建档案，质量模块只读引用其编号与名称。"""
    category = client.post(
        f"{BASE}/{project_id}/materials/categories",
        json={"code": f"C-{uuid4().hex[:6]}", "name": "钢筋"},
    )
    assert category.status_code == 201, category.text
    unit = client.post(
        f"{BASE}/{project_id}/materials/units",
        json={"code": f"U-{uuid4().hex[:6]}", "name": "吨"},
    )
    assert unit.status_code == 201, unit.text
    response = client.post(
        f"{BASE}/{project_id}/materials/materials",
        json={
            "name": "HRB400 钢筋",
            "category_id": category.json()["data"]["id"],
            "unit_id": unit.json()["data"]["id"],
            "specification": "Φ20",
            "note": "",
            **extra,
        },
    )
    assert response.status_code == 201, response.text
    return dict(response.json()["data"])


def _wbs_task(client: TestClient, project_id: str) -> dict[str, Any]:
    """通过既有 WBS 模块创建任务，质量模块只读引用其编号与名称。"""
    response = client.post(
        f"{BASE}/{project_id}/wbs",
        json={
            "code": f"WBS-{uuid4().hex[:6]}",
            "name": "三层柱钢筋绑扎",
            "planned_start": "2026-03-01",
            "planned_end": "2026-03-10",
        },
    )
    assert response.status_code == 201, response.text
    return dict(response.json()["data"])


# ---------------- 1. 质量标准 ----------------
def test_standard_crud_disable_and_version(client: TestClient, project_id: str) -> None:
    standard = _standard(client, project_id)
    assert re.fullmatch(r"QST-\d{8}-\d{4}", standard["code"])
    assert standard["status"] == "active"
    assert standard["version"] == "V1"
    assert len(standard["items"]) == 2

    updated = _data(
        client.patch(
            _url(project_id, f"/standards/{standard['id']}"),
            json={"basis": "GB 50204", "note": "2026 版"},
        )
    )
    assert updated["basis"] == "GB 50204"

    versioned = _data(
        client.post(
            _url(project_id, f"/standards/{standard['id']}/versions"),
            json={"version": "V2", "basis": "GB 50204-2026"},
        )
    )
    assert versioned["version"] == "V2"
    assert len(versioned["version_history"]) == 3
    assert _error(
        client.post(
            _url(project_id, f"/standards/{standard['id']}/versions"),
            json={"version": "V2"},
        ),
        422,
    )

    disabled = _data(client.post(_url(project_id, f"/standards/{standard['id']}/disable")))
    assert disabled["status"] == "disabled"
    assert (
        _error(
            client.post(
                _url(project_id, "/lots"),
                json={
                    "name": "停用标准检验批",
                    "specialty": "structure",
                    "construction_date": "2026-03-01",
                    "standard_ids": [standard["id"]],
                },
            ),
            422,
        )
        == "质量标准已停用，不能用于新的检查"
    )

    items, _ = _page(client.get(_url(project_id, "/standards"), params={"status": "active"}))
    assert all(row["status"] == "active" for row in items)


def test_standard_duplicate_item_rejected(client: TestClient, project_id: str) -> None:
    duplicated = [
        {"name": "保护层厚度", "category": "size", "method": "measure", "standard": "±5mm"},
        {"name": "保护层厚度", "category": "size", "method": "measure", "standard": "±8mm"},
    ]
    message = _error(
        client.post(
            _url(project_id, "/standards"),
            json={
                "name": "重复项标准",
                "specialty": "structure",
                "items": duplicated,
            },
        ),
        422,
    )
    assert "重复" in message
    items, _ = _page(client.get(_url(project_id, "/standards")))
    assert items == []


# ---------------- 2-3. 检验批 ----------------
def test_lot_create_update_code_unique_and_snapshot(client: TestClient, project_id: str) -> None:
    standard = _standard(client, project_id)
    first = _lot(client, project_id, [standard["id"]])
    second = _lot(client, project_id, [standard["id"]], name="四层柱钢筋检验批")
    assert re.fullmatch(r"QLT-\d{8}-\d{4}", first["code"])
    assert first["code"] != second["code"]
    assert first["status"] == "draft"
    assert first["standards"][0]["standard_version"] == "V1"
    assert len(first["check_items"]) == 2

    updated = _data(
        client.patch(_url(project_id, f"/lots/{first['id']}"), json={"team": "钢筋二班"})
    )
    assert updated["team"] == "钢筋二班"

    # 标准升级后，已有检验批仍保留原版本快照
    _data(
        client.post(
            _url(project_id, f"/standards/{standard['id']}/versions"),
            json={"version": "V2"},
        )
    )
    reloaded = _data(client.get(_url(project_id, f"/lots/{first['id']}")))
    assert reloaded["standards"][0]["standard_version"] == "V1"


def test_check_requires_all_items(client: TestClient, project_id: str) -> None:
    standard = _standard(client, project_id)
    lot = _lot(client, project_id, [standard["id"]])
    _advance(client, project_id, lot["id"], "submit")
    payload = {
        "lot_id": lot["id"],
        "type": "process",
        "inspector": "张三",
        "checked_at": _iso(datetime(2026, 3, 2, tzinfo=UTC)),
        "items": [{"check_item_id": lot["check_items"][0]["id"], "result": "qualified"}],
    }
    message = _error(client.post(_url(project_id, "/checks"), json=payload), 422)
    assert "未逐项记录" in message
    checks, _ = _page(client.get(_url(project_id, "/checks")))
    assert checks == []


# ---------------- 4-5. 质量检查 ----------------
def test_check_records_results_and_immutable_history(client: TestClient, project_id: str) -> None:
    standard = _standard(client, project_id)
    lot = _lot(client, project_id, [standard["id"]])
    _advance(client, project_id, lot["id"], "submit")
    record = _pass_all(client, project_id, lot)
    assert record["result"] == "qualified"
    assert record["unqualified_count"] == 0
    assert record["lot_code"] == lot["code"]
    assert all(item["name"] for item in record["items"])

    failing = _pass_all(
        client,
        project_id,
        lot,
        items=[
            {"check_item_id": lot["check_items"][0]["id"], "result": "unqualified"},
            {"check_item_id": lot["check_items"][1]["id"], "result": "not_applicable"},
        ],
    )
    assert failing["result"] == "unqualified"
    assert failing["unqualified_count"] == 1

    # 历史记录保留：两次检查均存在且内容未被覆盖
    checks, page = _page(client.get(_url(project_id, "/checks"), params={"lot_id": lot["id"]}))
    assert page["total"] == 2
    assert {c["id"] for c in checks} == {record["id"], failing["id"]}
    assert client.get(_url(project_id, f"/checks/{record['id']}")).json()["data"]["result"] == (
        "qualified"
    )


def test_check_idempotency_and_lot_lock(client: TestClient, project_id: str) -> None:
    standard = _standard(client, project_id)
    lot = _lot(client, project_id, [standard["id"]])
    _advance(client, project_id, lot["id"], "submit")
    first = _pass_all(client, project_id, lot, idempotency_key="ck-1")
    again = _pass_all(client, project_id, lot, idempotency_key="ck-1")
    assert again["id"] == first["id"]

    _advance(client, project_id, lot["id"], "start_inspection")
    _advance(client, project_id, lot["id"], "submit_for_acceptance")
    locked = _data(client.get(_url(project_id, f"/lots/{lot['id']}")))
    assert locked["status"] == "pending_acceptance"
    assert _error(
        client.patch(_url(project_id, f"/lots/{lot['id']}"), json={"team": "新班组"}), 422
    )
    assert _error(
        client.post(
            _url(project_id, "/checks"),
            json={
                "lot_id": lot["id"],
                "type": "daily",
                "inspector": "张三",
                "checked_at": _iso(datetime(2026, 3, 3, tzinfo=UTC)),
                "items": [
                    {"check_item_id": i["id"], "result": "qualified"} for i in lot["check_items"]
                ],
            },
        ),
        422,
    )


# ---------------- 6-7. 质量问题 ----------------
def test_issue_registration_and_severity_validation(client: TestClient, project_id: str) -> None:
    issue = _issue(client, project_id)
    assert re.fullmatch(r"QIS-\d{8}-\d{4}", issue["code"])
    assert issue["severity"] == "major"
    assert issue["status"] == "pending_rectification"
    assert _error(
        client.post(
            _url(project_id, "/issues"),
            json={
                "title": "等级非法",
                "type": "workmanship",
                "severity": "urgent",
                "discovered_at": _iso(datetime(2026, 3, 5, tzinfo=UTC)),
                "location": "现场",
                "responsible_unit": "钢筋班",
                "responsible_person": "李四",
                "rectification_deadline": (_TODAY + timedelta(days=3)).isoformat(),
            },
        ),
        422,
    )


def test_issue_links_wbs_task(client: TestClient, project_id: str) -> None:
    task = _wbs_task(client, project_id)
    issue = _issue(client, project_id, wbs_task_id=task["id"])
    assert issue["wbs_task_id"] == task["id"]
    linked, _ = _page(client.get(_url(project_id, "/issues"), params={"wbs_task_id": task["id"]}))
    assert [row["id"] for row in linked] == [issue["id"]]
    assert (
        _error(
            client.post(
                _url(project_id, "/issues"),
                json={
                    "title": "WBS 非法",
                    "type": "workmanship",
                    "severity": "minor",
                    "discovered_at": _iso(datetime(2026, 3, 5, tzinfo=UTC)),
                    "location": "现场",
                    "responsible_unit": "钢筋班",
                    "responsible_person": "李四",
                    "rectification_deadline": (_TODAY + timedelta(days=7)).isoformat(),
                    "wbs_task_id": "task-not-exist",
                },
            ),
            422,
        )
        == "关联的 WBS 任务不存在或不属于当前项目"
    )


# ---------------- 8-10. 整改 ----------------
def test_rectification_notice_and_duplicate_protection(client: TestClient, project_id: str) -> None:
    issue = _issue(client, project_id)
    rec = _rectification(client, project_id, issue)
    assert re.fullmatch(r"QRC-\d{8}-\d{4}", rec["code"])
    assert rec["status"] == "pending"
    current = _data(client.get(_url(project_id, f"/issues/{issue['id']}")))
    assert current["status"] == "rectifying"
    assert current["active_rectification_id"] == rec["id"]
    assert (
        _error(
            client.post(
                _url(project_id, f"/issues/{issue['id']}/rectifications"),
                json={
                    "responsible_unit": "钢筋班",
                    "responsible_person": "李四",
                    "deadline": (_TODAY + timedelta(days=5)).isoformat(),
                    "requirement": "增加保护层垫块并复测",
                    "measures": "补加垫块、重新绑扎",
                    "operator": "质检员",
                },
            ),
            409,
        )
        == "该质量问题已有进行中的整改任务，不能重复生成"
    )


def test_rectification_submit_and_return(client: TestClient, project_id: str) -> None:
    issue = _issue(client, project_id)
    rec = _rectification(client, project_id, issue)
    submitted = _submit(client, project_id, rec)
    assert submitted["status"] == "submitted"
    assert submitted["completion_result"] == "复测合格"
    assert _data(client.get(_url(project_id, f"/issues/{issue['id']}")))["status"] == (
        "pending_review"
    )

    returned = _data(
        client.post(
            _url(project_id, f"/rectifications/{rec['id']}/return"),
            json={"reason": "复测数据缺失", "operator": "王监理"},
        )
    )
    assert returned["status"] == "returned"
    assert returned["returned_count"] == 1
    assert returned["return_reason"] == "复测数据缺失"
    assert _data(client.get(_url(project_id, f"/issues/{issue['id']}")))["status"] == "rectifying"

    resubmitted = _submit(client, project_id, returned)
    assert resubmitted["status"] == "submitted"
    # 历史事件全部保留：notify -> submit -> return -> submit
    actions = [ev["action"] for ev in resubmitted["events"]]
    assert actions == ["notify", "submit", "return", "submit"]


def test_rectification_overdue_marking(client: TestClient, project_id: str) -> None:
    issue = _issue(
        client, project_id, deadline=(_TODAY - timedelta(days=3)).isoformat()
    )
    rec = _rectification(
        client, project_id, issue, deadline=(_TODAY - timedelta(days=1)).isoformat()
    )
    overdue = _data(client.post(_url(project_id, "/rectifications/mark-overdue")))
    assert [row["id"] for row in overdue] == [rec["id"]]
    assert overdue[0]["status"] == "overdue"
    escalated = _data(client.get(_url(project_id, f"/issues/{issue['id']}")))
    assert escalated["status"] == "escalated"

    rows, _ = _page(client.get(_url(project_id, "/rectifications"), params={"overdue": True}))
    assert [row["id"] for row in rows] == [rec["id"]]


# ---------------- 11-14. 复查 ----------------
def test_review_pass_closes_issue(client: TestClient, project_id: str) -> None:
    issue = _issue(client, project_id)
    rec = _rectification(client, project_id, issue)
    _submit(client, project_id, rec)
    review = _review(client, project_id, issue)
    assert review["result"] == "passed"
    closed = _data(client.get(_url(project_id, f"/issues/{issue['id']}")))
    assert closed["status"] == "closed"
    assert closed["closed_at"]
    assert _error(client.delete(_url(project_id, f"/issues/{issue['id']}")), 409) == (
        "已关闭的质量问题不得直接删除"
    )


def test_review_fail_returns_to_rectification(client: TestClient, project_id: str) -> None:
    issue = _issue(client, project_id)
    rec = _rectification(client, project_id, issue)
    _submit(client, project_id, rec)
    review = _review(client, project_id, issue, result="failed", opinion="垫块数量仍不足")
    assert review["result"] == "failed"
    current = _data(client.get(_url(project_id, f"/issues/{issue['id']}")))
    assert current["status"] == "rectifying"
    assert current["active_rectification_id"] is None
    assert _data(client.get(_url(project_id, f"/rectifications/{rec['id']}")))["status"] == "failed"
    # 复查不通过后允许重新生成整改任务
    again = _rectification(client, project_id, issue)
    assert again["id"] != rec["id"]


def test_review_history_not_overwritten(client: TestClient, project_id: str) -> None:
    issue = _issue(client, project_id)
    rec = _rectification(client, project_id, issue)
    _submit(client, project_id, rec)
    first = _review(client, project_id, issue, result="failed", opinion="不通过：整改不到位")
    # 已退回整改，再次复查必须失败，历史不被覆盖
    message = _error(
        client.post(
            _url(project_id, f"/issues/{issue['id']}/reviews"),
            json={
                "reviewer": "王监理",
                "reviewed_at": _TODAY.isoformat(),
                "result": "passed",
                "opinion": "复查通过",
            },
        ),
        422,
    )
    assert "尚未提交整改复查" in message
    reviews, _ = _page(client.get(_url(project_id, "/reviews"), params={"issue_id": issue["id"]}))
    assert [row["id"] for row in reviews] == [first["id"]]
    assert reviews[0]["opinion"] == "不通过：整改不到位"


def test_review_requires_opinion_and_rectification(client: TestClient, project_id: str) -> None:
    issue = _issue(client, project_id)
    # 未整改直接复查必须失败
    assert "尚未提交整改复查" in _error(
        client.post(
            _url(project_id, f"/issues/{issue['id']}/reviews"),
            json={
                "reviewer": "王监理",
                "reviewed_at": _TODAY.isoformat(),
                "result": "passed",
                "opinion": "同意关闭",
            },
        ),
        422,
    )
    rec = _rectification(client, project_id, issue)
    _submit(client, project_id, rec)
    assert _error(
        client.post(
            _url(project_id, f"/issues/{issue['id']}/reviews"),
            json={
                "reviewer": "王监理",
                "reviewed_at": _TODAY.isoformat(),
                "result": "passed",
                "opinion": "",
            },
        ),
        422,
    )


# ---------------- 15-16. 材料质量检查 ----------------
def test_material_check_flow(client: TestClient, project_id: str) -> None:
    material = _material(client, project_id)
    created = dict(
        _data(
            client.post(
                _url(project_id, "/material-checks"),
                json={
                    "material_id": material["id"],
                    "material_name": "",
                    "specification": "",
                    "batch_no": "B20260301",
                    "supplier": "某钢厂",
                    "supplier_source": "河北",
                    "quantity": "12.5",
                    "unit": "t",
                    "arrived_at": "2026-03-01",
                    "certificate_no": "C-0001",
                    "test_report_no": "T-0001",
                },
            ),
            201,
        )
    )
    assert created["material_name"] == material["name"]
    assert created["specification"] == material["specification"]
    assert created["status"] == "pending"
    assert re.fullmatch(r"QMC-\d{8}-\d{4}", created["code"])

    qualified = _data(
        client.post(
            _url(project_id, f"/material-checks/{created['id']}/result"),
            json={
                "result": "qualified",
                "inspector": "质检员",
                "inspected_at": _iso(datetime(2026, 3, 2, tzinfo=UTC)),
                "opinion": "合格证与检测报告齐全",
            },
        )
    )
    assert qualified["status"] == "qualified"
    # 结果一经出具不得覆盖
    assert "不得重复覆盖" in _error(
        client.post(
            _url(project_id, f"/material-checks/{created['id']}/result"),
            json={
                "result": "unqualified",
                "inspector": "质检员",
                "inspected_at": _iso(datetime(2026, 3, 2, tzinfo=UTC)),
            },
        ),
        422,
    )


def test_material_unqualified_requires_documents_and_converts(
    client: TestClient, project_id: str
) -> None:
    material = _material(client, project_id, name="防水卷材", specification="SBS-3mm")
    created = dict(
        _data(
            client.post(
                _url(project_id, "/material-checks"),
                json={
                    "material_id": material["id"],
                    "material_name": "防水卷材",
                    "batch_no": "B0002",
                    "quantity": "800",
                    "unit": "㎡",
                    "arrived_at": "2026-03-03",
                },
            ),
            201,
        )
    )
    # 无合格证/检测报告不得验收合格
    assert "合格证或检测报告" in _error(
        client.post(
            _url(project_id, f"/material-checks/{created['id']}/result"),
            json={
                "result": "qualified",
                "inspector": "质检员",
                "inspected_at": _iso(datetime(2026, 3, 3, tzinfo=UTC)),
            },
        ),
        422,
    )
    unqualified = _data(
        client.post(
            _url(project_id, f"/material-checks/{created['id']}/result"),
            json={
                "result": "unqualified",
                "inspector": "质检员",
                "inspected_at": _iso(datetime(2026, 3, 3, tzinfo=UTC)),
                "opinion": "厚度不达标",
            },
        )
    )
    assert unqualified["status"] == "unqualified"

    issue = dict(
        _data(
            client.post(
                _url(project_id, f"/material-checks/{created['id']}/convert"),
                json={
                    "severity": "critical",
                    "responsible_unit": "供应商",
                    "responsible_person": "供应商代表",
                    "rectification_deadline": (_TODAY + timedelta(days=5)).isoformat(),
                },
            ),
            201,
        )
    )
    assert issue["type"] == "material"
    assert issue["material_check_id"] == created["id"]
    again = dict(
        _data(
            client.post(
                _url(project_id, f"/material-checks/{created['id']}/convert"),
                json={
                    "severity": "critical",
                    "responsible_unit": "供应商",
                    "responsible_person": "供应商代表",
                    "rectification_deadline": (_TODAY + timedelta(days=5)).isoformat(),
                },
            ),
            201,
        )
    )
    assert again["id"] == issue["id"]
    # 物料模块库存未被修改
    stored = _data(client.get(f"{BASE}/{project_id}/materials/materials/{material['id']}"))
    assert stored["id"] == material["id"]


# ---------------- 17. 质量验收 ----------------
def test_acceptance_precondition(client: TestClient, project_id: str) -> None:
    standard = _standard(client, project_id)
    lot = _lot(client, project_id, [standard["id"]])
    payload = {
        "level": "subitem",
        "name": "钢筋分项工程验收",
        "specialty": "structure",
        "lot_ids": [lot["id"]],
        "inspector": "王监理",
        "accepted_at": "2026-03-10",
        "result": "qualified",
        "opinion": "符合要求",
    }
    message = _error(client.post(_url(project_id, "/acceptances"), json=payload), 422)
    assert "尚未验收合格" in message
    rows, _ = _page(client.get(_url(project_id, "/acceptances")))
    assert rows == []

    qualified = _qualified_lot(client, project_id, name="验收合格批")
    payload["lot_ids"] = [qualified["id"]]
    record = dict(_data(client.post(_url(project_id, "/acceptances"), json=payload), 201))
    assert record["result"] == "qualified"
    assert record["lot_codes"] == [qualified["code"]]

    # 不合格验收保留问题与整改关联
    issue = _issue(client, project_id, lot=qualified)
    unqualified = dict(
        _data(
            client.post(
                _url(project_id, "/acceptances"),
                json={**payload, "result": "unqualified", "remaining_issues": "保护层返工"},
            ),
            201,
        )
    )
    assert issue["id"] in unqualified["related_issue_ids"]


def test_lot_status_machine_blocks_illegal_jumps(client: TestClient, project_id: str) -> None:
    standard = _standard(client, project_id)
    lot = _lot(client, project_id, [standard["id"]])
    # 草稿不能直接进入验收
    assert "不能执行 accept" in _error(
        client.post(
            _url(project_id, f"/lots/{lot['id']}/status"),
            json={"action": "accept"},
        ),
        422,
    )
    _advance(client, project_id, lot["id"], "submit")
    _advance(client, project_id, lot["id"], "start_inspection")
    # 未提交检查记录不能提交验收
    assert "尚未提交任何质量检查记录" in _error(
        client.post(
            _url(project_id, f"/lots/{lot['id']}/status"),
            json={"action": "submit_for_acceptance"},
        ),
        422,
    )
    _pass_all(client, project_id, lot)
    _advance(client, project_id, lot["id"], "submit_for_acceptance")
    _advance(client, project_id, lot["id"], "accept")
    assert "不能执行" in _error(
        client.post(
            _url(project_id, f"/lots/{lot['id']}/status"),
            json={"action": "reject"},
        ),
        422,
    )


# ---------------- 18. 统计 ----------------
def test_statistics_are_computed_by_backend(client: TestClient, project_id: str) -> None:
    empty = _data(client.get(_url(project_id, "/statistics")))
    assert empty["overview"]["lot_total"] == 0
    assert empty["overview"]["rectification_rate"] == 0.0
    assert len(empty["monthly_trend"]) == 6

    _qualified_lot(client, project_id, name="合格批")
    standard = _standard(client, project_id, name="不合格批标准")
    bad_lot = _lot(client, project_id, [standard["id"]], name="不合格批", location="4 号楼")
    _advance(client, project_id, bad_lot["id"], "submit")
    _pass_all(
        client,
        project_id,
        bad_lot,
        items=[
            {"check_item_id": bad_lot["check_items"][0]["id"], "result": "unqualified"},
            {"check_item_id": bad_lot["check_items"][1]["id"], "result": "qualified"},
        ],
    )
    _advance(client, project_id, bad_lot["id"], "start_inspection")
    _advance(client, project_id, bad_lot["id"], "submit_for_acceptance")
    _advance(client, project_id, bad_lot["id"], "reject")

    issue = _issue(client, project_id, lot=bad_lot, severity="critical")
    rec = _rectification(client, project_id, issue)
    _submit(client, project_id, rec)
    _review(client, project_id, issue)

    stats = _data(client.get(_url(project_id, "/statistics")))
    overview = stats["overview"]
    assert overview["lot_total"] == 2
    assert overview["lot_qualified"] == 1
    assert overview["lot_unqualified"] == 1
    assert overview["check_count"] == 2
    assert overview["issue_total"] == 1
    assert overview["closed_issues"] == 1
    assert overview["rectification_total"] == 1
    assert overview["rectification_rate"] == 100.0
    assert overview["review_pass_rate"] == 100.0
    assert overview["quality_rate"] == 50.0
    assert stats["by_specialty"][0]["key"] == "structure"
    assert stats["by_responsible_unit"][0]["key"] == "钢筋班"
    assert any(row["key"] == "4 号楼" for row in stats["by_location"])
    assert sum(row["issues"] for row in stats["monthly_trend"]) >= 0
    assert len(stats["monthly_trend"]) == 6

    assert "月份格式" in _error(
        client.get(_url(project_id, "/statistics"), params={"month": "2026-13"}), 422
    )


# ---------------- 19. 项目隔离 ----------------
def test_project_isolation(client: TestClient, project_id: str) -> None:
    other = _new_project(client, "P-QLT-002")
    standard = _standard(client, project_id)
    lot = _lot(client, project_id, [standard["id"]])
    issue = _issue(client, project_id)

    rows, _ = _page(client.get(_url(other, "/standards")))
    assert rows == []
    assert client.get(_url(other, f"/standards/{standard['id']}")).status_code == 404
    assert client.get(_url(other, f"/lots/{lot['id']}")).status_code == 404
    assert client.get(_url(other, f"/issues/{issue['id']}")).status_code == 404
    assert _data(client.get(_url(other, "/overview")))["lot_total"] == 0
    # 不能跨项目引用其它项目的标准
    assert "不存在" in _error(
        client.post(
            _url(other, "/lots"),
            json={
                "name": "跨项目检验批",
                "specialty": "structure",
                "construction_date": "2026-03-01",
                "standard_ids": [standard["id"]],
            },
        ),
        422,
    )


# ---------------- 20. 并发编号唯一 ----------------
def test_concurrent_codes_unique(client: TestClient, project_id: str) -> None:
    standard = _standard(client, project_id)

    def create(index: int) -> str:
        lot = _lot(client, project_id, [standard["id"]], name=f"并发检验批 {index}")
        return str(lot["code"])

    with ThreadPoolExecutor(max_workers=8) as pool:
        codes = list(pool.map(create, range(16)))
    assert len(set(codes)) == 16

    def raise_issue(index: int) -> str:
        return str(_issue(client, project_id, severity="minor")["code"])

    with ThreadPoolExecutor(max_workers=8) as pool:
        issue_codes = list(pool.map(raise_issue, range(16)))
    assert len(set(issue_codes)) == 16


# ---------------- 21. 失败操作无部分写入 ----------------
def test_failed_operation_leaves_no_partial_data(client: TestClient, project_id: str) -> None:
    standard = _standard(client, project_id)
    lot = _lot(client, project_id, [standard["id"]])
    _advance(client, project_id, lot["id"], "submit")
    before = _data(client.get(_url(project_id, f"/lots/{lot['id']}")))
    _error(
        client.post(
            _url(project_id, "/checks"),
            json={
                "lot_id": lot["id"],
                "type": "process",
                "inspector": "张三",
                "checked_at": _iso(datetime(2026, 3, 2, tzinfo=UTC)),
                "items": [{"check_item_id": lot["check_items"][0]["id"], "result": "qualified"}],
            },
        ),
        422,
    )
    checks, _ = _page(client.get(_url(project_id, "/checks")))
    assert checks == []
    after = _data(client.get(_url(project_id, f"/lots/{lot['id']}")))
    assert after["latest_check_id"] is None
    assert after["status"] == before["status"]

    issue = _issue(client, project_id)
    _error(
        client.post(
            _url(project_id, f"/issues/{issue['id']}/rectifications"),
            json={
                "responsible_unit": "",
                "responsible_person": "李四",
                "deadline": _TODAY.isoformat(),
                "requirement": "整改",
            },
        ),
        422,
    )
    recs, _ = _page(client.get(_url(project_id, "/rectifications")))
    assert recs == []
    assert _data(client.get(_url(project_id, f"/issues/{issue['id']}")))["status"] == (
        "pending_rectification"
    )


# ---------------- 22. 状态机非法跳转 ----------------
def test_illegal_transitions_protected(client: TestClient, project_id: str) -> None:
    issue = _issue(client, project_id)
    rec = _rectification(client, project_id, issue)
    # 未提交整改不得退回
    assert "只有已提交" in _error(
        client.post(
            _url(project_id, f"/rectifications/{rec['id']}/return"), json={"reason": "退回"}
        ),
        422,
    )
    submitted = _submit(client, project_id, rec)
    # 已提交不得重复提交
    assert "不允许提交" in _error(
        client.post(
            _url(project_id, f"/rectifications/{rec['id']}/submit"),
            json={
                "completed_at": _iso(datetime.now(UTC)),
                "description": "再次提交",
                "result": "完成",
            },
        ),
        422,
    )
    assert submitted["status"] == "submitted"
    # 已关闭问题不允许升级
    _review(client, project_id, issue)
    assert "不允许升级" in _error(
        client.post(_url(project_id, f"/issues/{issue['id']}/escalate"), json={"note": "升级"}),
        422,
    )


# ---------------- 档案与时间线 ----------------
def test_issue_timeline_and_archive(client: TestClient, project_id: str) -> None:
    issue = _issue(client, project_id)
    rec = _rectification(client, project_id, issue)
    _submit(client, project_id, rec)
    _review(client, project_id, issue)
    timeline = _data(client.get(_url(project_id, f"/issues/{issue['id']}/timeline")))
    categories = [entry["category"] for entry in timeline]
    assert categories[0] == "issue"
    assert "rectification" in categories
    assert categories[-1] == "review"

    entries, page = _page(client.get(_url(project_id, "/archive")))
    entities = {row["entity"] for row in entries}
    assert {"issue", "rectification", "review"} <= entities
    assert page["total"] >= 3


# ===========================================================================
# P1-INTEGRATION-002：质量问题关联施工日志（只读边界 + 状态约束）
# ===========================================================================
SLOG = "/api/v1/site-logs"


def _site_log(client: TestClient, project_id: str, **extra: Any) -> dict[str, Any]:
    payload = {
        "log_date": "2026-01-05",
        "weather": "晴",
        "construction_location": "3 号楼 三层",
        "construction_team": "钢筋一班",
        "title": "三层钢筋施工日志",
        "overview": "柱钢筋绑扎与验收",
        "supervisor_note": "现场记录",
        **extra,
    }
    resp = client.post(f"{SLOG}/{project_id}/logs", json=payload)
    assert resp.status_code == 201, resp.text
    return dict(resp.json()["data"])


def _link_logs(
    client: TestClient, project_id: str, issue_id: str, log_ids: list[str], expected: int = 200
) -> Any:
    resp = client.post(
        _url(project_id, f"/issues/{issue_id}/site-logs"), json={"log_ids": log_ids}
    )
    return _data(resp, expected) if expected == 200 else _error(resp, expected)


def _link_rec_logs(
    client: TestClient,
    project_id: str,
    rec_id: str,
    log_ids: list[str],
    expected: int = 200,
) -> Any:
    resp = client.post(
        _url(project_id, f"/rectifications/{rec_id}/site-logs"),
        json={"log_ids": log_ids},
    )
    return _data(resp, expected) if expected == 200 else _error(resp, expected)


def _unlink_log(
    client: TestClient, project_id: str, issue_id: str, log_id: str, expected: int = 200
) -> Any:
    resp = client.delete(_url(project_id, f"/issues/{issue_id}/site-logs/{log_id}"))
    return _data(resp, expected) if expected == 200 else _error(resp, expected)


# ---------------- 23. 同项目关联成功 + 摘要展示 ----------------
def test_link_site_log_success_with_summary(client: TestClient, project_id: str) -> None:
    issue = _issue(client, project_id)
    log = _site_log(client, project_id, log_date="2026-01-05", construction_location="3 号楼 三层")
    linked = _link_logs(client, project_id, issue["id"], [log["id"]])
    assert linked["site_log_ids"] == [log["id"]]
    briefs = linked["site_logs"]
    assert len(briefs) == 1
    assert briefs[0]["id"] == log["id"]
    assert briefs[0]["log_no"] == log["log_no"]
    assert briefs[0]["log_date"] == "2026-01-05"
    assert briefs[0]["construction_location"] == "3 号楼 三层"
    assert briefs[0]["title"]
    # 持久化后 get_issue 也携带摘要
    detail = _data(client.get(_url(project_id, f"/issues/{issue['id']}")))
    assert detail["site_log_ids"] == [log["id"]]
    assert detail["site_logs"][0]["id"] == log["id"]


# ---------------- 24. 跨项目日志关联拒绝 ----------------
def test_cross_project_site_log_rejected(client: TestClient, project_id: str) -> None:
    other = _new_project(client, "P-QLT-OTHER")
    issue = _issue(client, project_id)
    log = _site_log(client, other, title="其他项目日志")
    assert "不存在或不属于当前项目" in _link_logs(
        client, project_id, issue["id"], [log["id"]], expected=422
    )
    # 原质量问题未发生任何变化
    detail = _data(client.get(_url(project_id, f"/issues/{issue['id']}")))
    assert detail["site_log_ids"] == []


# ---------------- 25. 不存在的日志关联拒绝 ----------------
def test_missing_site_log_rejected(client: TestClient, project_id: str) -> None:
    issue = _issue(client, project_id)
    assert "不存在或不属于当前项目" in _link_logs(
        client, project_id, issue["id"], ["log-missing-123"], expected=422
    )
    assert _data(client.get(_url(project_id, f"/issues/{issue['id']}")))["site_log_ids"] == []


# ---------------- 26. 重复关联拒绝 ----------------
def test_duplicate_site_log_rejected(client: TestClient, project_id: str) -> None:
    issue = _issue(client, project_id)
    log = _site_log(client, project_id)
    _link_logs(client, project_id, issue["id"], [log["id"]])
    assert "已关联" in _link_logs(
        client, project_id, issue["id"], [log["id"]], expected=422
    )


# ---------------- 27. 一个质量问题关联多条日志 ----------------
def test_multiple_site_logs_linked(client: TestClient, project_id: str) -> None:
    issue = _issue(client, project_id)
    log_a = _site_log(client, project_id, log_date="2026-01-05", title="发现日志")
    log_b = _site_log(client, project_id, log_date="2026-01-06", title="整改过程日志")
    log_c = _site_log(client, project_id, log_date="2026-01-07", title="复查验收日志")
    linked = _link_logs(client, project_id, issue["id"], [log_a["id"], log_b["id"], log_c["id"]])
    assert set(linked["site_log_ids"]) == {log_a["id"], log_b["id"], log_c["id"]}
    assert len(linked["site_logs"]) == 3


# ---------------- 28. 解除关联不影响原始施工日志 ----------------
def test_unlink_does_not_touch_original_log(client: TestClient, project_id: str) -> None:
    issue = _issue(client, project_id)
    log = _site_log(client, project_id)
    _link_logs(client, project_id, issue["id"], [log["id"]])
    detail = _unlink_log(client, project_id, issue["id"], log["id"])
    assert detail["site_log_ids"] == []
    assert detail["site_logs"] == []
    # 原始施工日志仍然完整存在
    raw = client.get(f"{SLOG}/{project_id}/logs/{log['id']}")
    assert raw.status_code == 200, raw.text
    assert raw.json()["data"]["id"] == log["id"]
    assert raw.json()["data"]["overview"]
    # 已解除后原日志可被重新关联
    _link_logs(client, project_id, issue["id"], [log["id"]])


# ---------------- 29. 施工日志正文不能被质量模块修改 ----------------
def test_quality_module_never_mutates_site_log(client: TestClient, project_id: str) -> None:
    issue = _issue(client, project_id)
    log = _site_log(client, project_id, overview="原始施工日志正文")
    before = client.get(f"{SLOG}/{project_id}/logs/{log['id']}").json()["data"]
    # 关联 / 解除 / 关联多轮
    _link_logs(client, project_id, issue["id"], [log["id"]])
    _unlink_log(client, project_id, issue["id"], log["id"])
    _link_logs(client, project_id, issue["id"], [log["id"]])
    after = client.get(f"{SLOG}/{project_id}/logs/{log['id']}").json()["data"]
    assert before["overview"] == after["overview"]
    assert before["log_date"] == after["log_date"]
    assert before["construction_location"] == after["construction_location"]
    assert before["status"] == after["status"]


# ---------------- 30. 未整改不得提交复查 ----------------
def test_cannot_review_before_rectification(client: TestClient, project_id: str) -> None:
    issue = _issue(client, project_id)
    # 未生成整改直接复查
    resp = client.post(
        _url(project_id, f"/issues/{issue['id']}/reviews"),
        json={"reviewer": "王监理", "reviewed_at": _TODAY.isoformat(), "result": "passed"},
    )
    assert resp.status_code in (409, 422), resp.text


# ---------------- 31. 复查通过允许关闭 + 追溯 ----------------
def test_review_pass_allows_close_with_trace(client: TestClient, project_id: str) -> None:
    issue = _issue(client, project_id)
    rec = _rectification(client, project_id, issue)
    # 整改过程关联施工日志
    log = _site_log(client, project_id)
    _link_rec_logs(client, project_id, rec["id"], [log["id"]])
    _submit(client, project_id, rec)
    review = _review(client, project_id, issue, result="passed")
    assert review["result"] == "passed"
    closed = _data(client.get(_url(project_id, f"/issues/{issue['id']}")))
    assert closed["status"] == "closed"
    # 关闭后仍可完整追溯整改历史（时间线 + 事件）
    timeline = _data(client.get(_url(project_id, f"/issues/{issue['id']}/timeline")))
    actions = [e["action"] for e in timeline]
    assert "notify_rectification" in actions
    assert "submit_rectification" in actions
    assert "review" in actions
    # 整改记录仍保留施工日志摘要
    rec_detail = _data(client.get(_url(project_id, f"/rectifications/{rec['id']}")))
    assert rec_detail["site_log_ids"] == [log["id"]]
    assert rec_detail["site_logs"][0]["id"] == log["id"]


# ---------------- 32. 复查不通过退回整改 ----------------
def test_review_fail_returns_to_rectifying(client: TestClient, project_id: str) -> None:
    issue = _issue(client, project_id)
    rec = _rectification(client, project_id, issue)
    _submit(client, project_id, rec)
    _review(client, project_id, issue, result="failed", opinion="复查未通过，退回整改")
    after = _data(client.get(_url(project_id, f"/issues/{issue['id']}")))
    assert after["status"] == "rectifying"
    rec_after = _data(client.get(_url(project_id, f"/rectifications/{rec['id']}")))
    assert rec_after["status"] == "failed"
    # 退回后重新生成整改并走完闭环
    rec2 = _rectification(client, project_id, issue)
    _submit(client, project_id, rec2)
    _review(client, project_id, issue, result="passed")
    assert _data(client.get(_url(project_id, f"/issues/{issue['id']}")))["status"] == "closed"


# ---------------- 33. 已关闭问题不得普通 PATCH 修改 ----------------
def test_closed_issue_rejects_patch(client: TestClient, project_id: str) -> None:
    issue = _issue(client, project_id)
    rec = _rectification(client, project_id, issue)
    _submit(client, project_id, rec)
    _review(client, project_id, issue, result="passed")
    resp = client.patch(
        _url(project_id, f"/issues/{issue['id']}"), json={"title": "试图篡改"}
    )
    assert "不得修改" in _error(resp, 422)
    # 关闭后也不得再关联施工日志
    log = _site_log(client, project_id)
    assert "已关闭" in _link_logs(client, project_id, issue["id"], [log["id"]], expected=422)


# ---------------- 34. 非法流转失败后原记录与事件不变 ----------------
def test_illegal_transition_leaves_state_and_events_unchanged(
    client: TestClient, project_id: str
) -> None:
    issue = _issue(client, project_id)
    rec = _rectification(client, project_id, issue)
    before = _data(client.get(_url(project_id, f"/issues/{issue['id']}")))
    before_events = len(before["status_events"])
    # 未提交整改直接退回 -> 拒绝
    _error(
        client.post(_url(project_id, f"/rectifications/{rec['id']}/return"), json={"reason": "x"}),
        422,
    )
    after = _data(client.get(_url(project_id, f"/issues/{issue['id']}")))
    assert after["status"] == before["status"]
    assert len(after["status_events"]) == before_events
    # 未整改直接复查 -> 拒绝，事件数不变
    client.post(
        _url(project_id, f"/issues/{issue['id']}/reviews"),
        json={"reviewer": "王监理", "reviewed_at": _TODAY.isoformat(), "result": "passed"},
    )
    after2 = _data(client.get(_url(project_id, f"/issues/{issue['id']}")))
    assert after2["status"] == before["status"]
    assert len(after2["status_events"]) == before_events


# ---------------- 35. 项目数据完全隔离 ----------------
def test_project_isolation_for_site_log_links(client: TestClient, project_id: str) -> None:
    other = _new_project(client, "P-QLT-ISO")
    issue = _issue(client, project_id)
    log = _site_log(client, project_id)
    _link_logs(client, project_id, issue["id"], [log["id"]])
    # 其它项目看不到该质量问题（项目隔离）
    assert client.get(_url(other, f"/issues/{issue['id']}")).status_code == 404
    # 用其它项目查询该日志 -> 404
    assert client.get(f"{SLOG}/{other}/logs/{log['id']}").status_code == 404


# ---------------- 36. 并发关联不产生重复 ---------------
def test_concurrent_link_no_duplicate(client: TestClient, project_id: str) -> None:
    issue = _issue(client, project_id)
    logs = [_site_log(client, project_id, log_date=f"2026-01-{d:02d}") for d in range(1, 6)]
    ids = [item["id"] for item in logs]

    def link(index: int) -> None:
        # 并发下重复关联被拒绝(422)是预期行为；不产生重复记录即可
        resp = client.post(
            _url(project_id, f"/issues/{issue['id']}/site-logs"),
            json={"log_ids": [ids[index % len(ids)]]},
        )
        assert resp.status_code in (200, 422), resp.text

    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(link, range(12)))
    detail = _data(client.get(_url(project_id, f"/issues/{issue['id']}")))
    assert len(detail["site_log_ids"]) == len(set(detail["site_log_ids"]))
    assert set(detail["site_log_ids"]) == set(ids)

