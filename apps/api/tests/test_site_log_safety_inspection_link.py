"""P1-INTEGRATION-010：安全检查记录与施工日志双向联动专项测试。

全部通过真实 InMemorySafetyRepository / InMemorySiteLogRepository 与 create_app() 装配验证，
不依赖 Mock 仓储；只验证显式 site_log_id 关联，不修改检查结论、隐患或整改状态。
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from threading import Barrier
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.exceptions import BusinessRuleError
from app.modules.safety import (
    InMemorySafetyRepository,
    InspectionInput,
    InspectionItemInput,
    InspectionPatch,
)
from app.modules.site_log import InMemorySiteLogRepository

pytestmark = pytest.mark.usefixtures("client")

BASE = "/api/v1"
_LOOKUP_TIMEOUT = 10


def _project(client: TestClient, code: str) -> str:
    resp = client.post(f"{BASE}/projects", json={"code": code, "name": f"项目 {code}"})
    assert resp.status_code == 201, resp.text
    return resp.json()["data"]["id"]


def _log(client: TestClient, project_id: str, *, log_date: str, title: str) -> str:
    resp = client.post(
        f"{BASE}/site-logs/{project_id}/logs",
        json={
            "log_date": log_date,
            "weather": "晴",
            "construction_location": "A区",
            "construction_team": "钢筋一班",
            "title": title,
            "overview": "正常施工",
            "supervisor_note": "现场记录",
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["data"]["id"]


def _inspection(
    client: TestClient,
    project_id: str,
    *,
    site_log_id: str | None = None,
    title: str = "日常安全检查",
    inspector: str = "王五",
    location: str = "A区基坑",
    inspected_at: str = "2026-12-20T08:30:00Z",
    result_item: str = "qualified",
) -> dict[str, Any]:
    resp = client.post(
        f"{BASE}/projects/{project_id}/safety/inspections",
        json={
            "title": title,
            "type": "daily",
            "area": "基坑区",
            "location": location,
            "inspector": inspector,
            "inspected_at": inspected_at,
            "site_log_id": site_log_id,
            "items": [
                {"name": "临边防护", "result": result_item},
                {"name": "安全通道", "result": "qualified"},
            ],
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["data"]


def _detail(client: TestClient, project_id: str, log_id: str) -> dict[str, Any]:
    resp = client.get(f"{BASE}/site-logs/{project_id}/logs/{log_id}")
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]


def _inspection_ids(items: list[dict[str, Any]]) -> set[str]:
    return {item["inspection_id"] for item in items}


def _issue(client: TestClient, project_id: str, inspection: dict[str, Any]) -> dict[str, Any]:
    item_ids = [
        item["id"] for item in inspection["items"] if item["result"] == "unqualified"
    ]
    assert item_ids
    resp = client.post(
        f"{BASE}/projects/{project_id}/safety/inspections/{inspection['id']}/issues",
        json={
            "title": "检查发现隐患",
            "item_ids": item_ids,
            "responsible_unit": "土建一队",
            "responsible_person": "张三",
            "rectification_deadline": "2026-12-25",
        },
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["data"][0]


def _rectification(client: TestClient, project_id: str, issue_id: str) -> dict[str, Any]:
    resp = client.post(
        f"{BASE}/projects/{project_id}/safety/issues/{issue_id}/rectifications",
        json={
            "responsible_unit": "土建一队",
            "responsible_person": "张三",
            "deadline": "2026-12-24",
            "requirement": "补齐临边防护",
            "measures": "加装防护栏杆",
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["data"]


def test_real_repositories_are_wired(client: TestClient) -> None:
    assert isinstance(client.app.state.safety_repository, InMemorySafetyRepository)
    assert isinstance(client.app.state.site_log_repository, InMemorySiteLogRepository)


def test_create_inspection_can_link_same_project_log(client: TestClient) -> None:
    pid = _project(client, "P10-LINK-001")
    log_id = _log(client, pid, log_date="2026-12-20", title="同项目日志")
    inspection = _inspection(client, pid, site_log_id=log_id)
    assert inspection["site_log_id"] == log_id


def test_log_detail_reverse_queries_linked_inspection(client: TestClient) -> None:
    pid = _project(client, "P10-LINK-002")
    log_id = _log(client, pid, log_date="2026-12-20", title="反向摘要")
    inspection = _inspection(
        client,
        pid,
        site_log_id=log_id,
        title="基坑专项检查",
        inspector="李四",
        location="东侧边坡",
    )
    detail = _detail(client, pid, log_id)
    assert detail["safety_inspections"] == [
        {
            "inspection_id": inspection["id"],
            "code": inspection["code"],
            "type": "daily",
            "title": "基坑专项检查",
            "inspected_at": inspection["inspected_at"],
            "location": "东侧边坡",
            "result": "qualified",
            "status": None,
            "inspector": "李四",
            "issue_count": 0,
        }
    ]


def test_one_log_returns_multiple_inspections(client: TestClient) -> None:
    pid = _project(client, "P10-LINK-003")
    log_id = _log(client, pid, log_date="2026-12-20", title="多条检查")
    first = _inspection(client, pid, site_log_id=log_id, title="早班检查")
    second = _inspection(client, pid, site_log_id=log_id, title="晚班检查")
    detail = _detail(client, pid, log_id)
    assert _inspection_ids(detail["safety_inspections"]) == {first["id"], second["id"]}
    assert len(detail["safety_inspections"]) == 2


def test_multiple_logs_do_not_mix_inspections(client: TestClient) -> None:
    pid = _project(client, "P10-LINK-004")
    log1 = _log(client, pid, log_date="2026-12-20", title="日志一")
    log2 = _log(client, pid, log_date="2026-12-21", title="日志二")
    first = _inspection(client, pid, site_log_id=log1)
    second = _inspection(client, pid, site_log_id=log2)
    assert _inspection_ids(_detail(client, pid, log1)["safety_inspections"]) == {first["id"]}
    assert _inspection_ids(_detail(client, pid, log2)["safety_inspections"]) == {second["id"]}


def test_unlinked_inspection_is_not_shown(client: TestClient) -> None:
    pid = _project(client, "P10-LINK-005")
    log_id = _log(client, pid, log_date="2026-12-20", title="无关联日志")
    _inspection(client, pid)
    assert _detail(client, pid, log_id)["safety_inspections"] == []


def test_cross_project_log_link_is_rejected(client: TestClient) -> None:
    pid1 = _project(client, "P10-P1-006")
    pid2 = _project(client, "P10-P2-006")
    log_id = _log(client, pid2, log_date="2026-12-20", title="项目二日志")
    resp = client.post(
        f"{BASE}/projects/{pid1}/safety/inspections",
        json={
            "title": "跨项目关联检查",
            "type": "daily",
            "inspector": "王五",
            "inspected_at": "2026-12-20T08:30:00Z",
            "site_log_id": log_id,
            "items": [{"name": "临边防护", "result": "qualified"}],
        },
    )
    assert resp.status_code == 422, resp.text
    assert "不属于当前项目" in resp.json()["error"]["message"]


def test_nonexistent_log_link_is_rejected(client: TestClient) -> None:
    pid = _project(client, "P10-LINK-007")
    resp = client.post(
        f"{BASE}/projects/{pid}/safety/inspections",
        json={
            "title": "不存在日志检查",
            "type": "daily",
            "inspector": "王五",
            "inspected_at": "2026-12-20T08:30:00Z",
            "site_log_id": "missing-log-id",
            "items": [{"name": "临边防护", "result": "qualified"}],
        },
    )
    assert resp.status_code == 422, resp.text
    assert "不存在" in resp.json()["error"]["message"]


def test_relinking_inspection_moves_summary_between_logs(client: TestClient) -> None:
    pid = _project(client, "P10-LINK-008")
    old_log = _log(client, pid, log_date="2026-12-20", title="旧日志")
    new_log = _log(client, pid, log_date="2026-12-21", title="新日志")
    inspection = _inspection(client, pid, site_log_id=old_log)
    assert _inspection_ids(_detail(client, pid, old_log)["safety_inspections"]) == {
        inspection["id"]
    }

    moved = client.patch(
        f"{BASE}/projects/{pid}/safety/inspections/{inspection['id']}",
        json={"site_log_id": new_log},
    )
    assert moved.status_code == 200, moved.text
    assert _detail(client, pid, old_log)["safety_inspections"] == []
    assert _inspection_ids(_detail(client, pid, new_log)["safety_inspections"]) == {
        inspection["id"]
    }


def test_unlinking_inspection_removes_summary(client: TestClient) -> None:
    pid = _project(client, "P10-LINK-009")
    log_id = _log(client, pid, log_date="2026-12-20", title="解除关联")
    inspection = _inspection(client, pid, site_log_id=log_id)
    assert _inspection_ids(_detail(client, pid, log_id)["safety_inspections"]) == {inspection["id"]}

    unlinked = client.patch(
        f"{BASE}/projects/{pid}/safety/inspections/{inspection['id']}",
        json={"site_log_id": None},
    )
    assert unlinked.status_code == 200, unlinked.text
    assert unlinked.json()["data"]["site_log_id"] is None
    assert _detail(client, pid, log_id)["safety_inspections"] == []


def test_updated_inspection_fields_sync_into_summary(client: TestClient) -> None:
    pid = _project(client, "P10-LINK-010")
    log_id = _log(client, pid, log_date="2026-12-20", title="同步更新")
    inspection = _inspection(client, pid, site_log_id=log_id)

    updated = client.patch(
        f"{BASE}/projects/{pid}/safety/inspections/{inspection['id']}",
        json={"title": "更新后检查", "location": "B区楼板", "description": "更新说明"},
    )
    assert updated.status_code == 200, updated.text
    summary = _detail(client, pid, log_id)["safety_inspections"][0]
    assert summary["title"] == "更新后检查"
    assert summary["location"] == "B区楼板"


def test_reverse_lookup_does_not_mutate_inspection_issue_or_rectification(
    client: TestClient,
) -> None:
    pid = _project(client, "P10-LINK-011")
    log_id = _log(client, pid, log_date="2026-12-20", title="只读追溯")
    inspection = _inspection(client, pid, site_log_id=log_id, result_item="unqualified")
    problem = _issue(client, pid, inspection)
    rectification = _rectification(client, pid, problem["id"])
    repo = client.app.state.safety_repository
    before = (
        repo.get_inspection(pid, inspection["id"]).model_dump(),
        repo.get_issue(pid, problem["id"]).model_dump(),
        repo.get_rectification(pid, rectification["id"]).model_dump(),
    )

    detail = _detail(client, pid, log_id)
    after = (
        repo.get_inspection(pid, inspection["id"]).model_dump(),
        repo.get_issue(pid, problem["id"]).model_dump(),
        repo.get_rectification(pid, rectification["id"]).model_dump(),
    )
    assert detail["safety_inspections"][0]["inspection_id"] == inspection["id"]
    assert detail["safety_inspections"][0]["issue_count"] == 1
    assert before == after


def test_concurrent_inspection_updates_and_log_reads_do_not_deadlock(client: TestClient) -> None:
    pid = _project(client, "P10-LINK-012")
    log_id = _log(client, pid, log_date="2026-12-20", title="并发安全")
    inspection = _inspection(client, pid, site_log_id=log_id)
    safety_repo = client.app.state.safety_repository
    site_repo = client.app.state.site_log_repository
    barrier = Barrier(12)

    def write(worker: int) -> None:
        barrier.wait(timeout=_LOOKUP_TIMEOUT)
        for index in range(6):
            safety_repo.update_inspection(
                pid,
                inspection["id"],
                InspectionPatch(title=f"并发-{worker}-{index}"),
            )

    def read() -> None:
        barrier.wait(timeout=_LOOKUP_TIMEOUT)
        for _ in range(6):
            detail = site_repo.get_log(pid, log_id)
            assert {item.inspection_id for item in detail.safety_inspections} == {inspection["id"]}

    with ThreadPoolExecutor(max_workers=12) as pool:
        futures = [pool.submit(write, i) for i in range(6)]
        futures.extend(pool.submit(read) for _ in range(6))
        for future in futures:
            future.result(timeout=_LOOKUP_TIMEOUT)


def test_summaries_are_independent_deep_copies(client: TestClient) -> None:
    pid = _project(client, "P10-LINK-013")
    log_id = _log(client, pid, log_date="2026-12-20", title="深拷贝")
    inspection = _inspection(client, pid, site_log_id=log_id)
    safety_repo = client.app.state.safety_repository
    site_repo = client.app.state.site_log_repository

    first = site_repo.get_log(pid, log_id)
    first.safety_inspections[0].title = "外部污染"
    second = site_repo.get_log(pid, log_id)
    assert second.safety_inspections[0].title == "日常安全检查"
    assert safety_repo.get_inspection(pid, inspection["id"]).title == "日常安全检查"

    listed = safety_repo.list_inspections(pid)
    listed[0].title = "读取副本污染"
    assert site_repo.get_log(pid, log_id).safety_inspections[0].title == "日常安全检查"


def test_site_log_lookup_unavailable_rejects_create_and_update() -> None:
    repo = InMemorySafetyRepository()
    data = InspectionInput(
        title="未校验关联检查",
        type="daily",
        inspector="王五",
        inspected_at=datetime(2026, 12, 20, 8, 30, tzinfo=UTC),
        items=[InspectionItemInput(name="临边防护", result="qualified")],
        site_log_id="log-1",
    )
    with pytest.raises(BusinessRuleError, match="施工日志校验不可用"):
        repo.create_inspection("p1", data)

    created = repo.create_inspection(
        "p1",
        data.model_copy(update={"site_log_id": None}),
    )
    with pytest.raises(BusinessRuleError, match="施工日志校验不可用"):
        repo.update_inspection("p1", created.id, InspectionPatch(site_log_id="log-1"))


def test_missing_dates_and_locations_are_not_used_to_infer_links(client: TestClient) -> None:
    pid = _project(client, "P10-LINK-014")
    log_id = _log(client, pid, log_date="2026-12-20", title="日期地点相同但未关联")
    _inspection(
        client,
        pid,
        inspected_at="2026-12-20T08:30:00Z",
        location="A区基坑",
    )
    assert _detail(client, pid, log_id)["safety_inspections"] == []


def test_reverse_lookup_uses_only_explicit_site_log_id(client: TestClient) -> None:
    pid = _project(client, "P10-LINK-015")
    log_id = _log(client, pid, log_date="2026-12-20", title="显式关联")
    inspection = _inspection(client, pid, site_log_id=log_id, location="完全不同的地点")
    detail = _detail(client, pid, log_id)
    assert _inspection_ids(detail["safety_inspections"]) == {inspection["id"]}

