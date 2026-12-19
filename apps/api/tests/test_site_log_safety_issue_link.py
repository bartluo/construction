"""P1-INTEGRATION-011：施工日志 -> 安全检查 -> 隐患 -> 整改/复查只读联动专项测试。"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from typing import Any

from fastapi.testclient import TestClient

from app.modules.safety import InMemorySafetyRepository
from app.modules.site_log import InMemorySiteLogRepository

BASE = "/api/v1"
_LOOKUP_TIMEOUT = 10


def _project(client: TestClient, code: str) -> str:
    response = client.post(f"{BASE}/projects", json={"code": code, "name": f"项目 {code}"})
    assert response.status_code == 201, response.text
    return response.json()["data"]["id"]


def _log(client: TestClient, pid: str, title: str) -> str:
    response = client.post(
        f"{BASE}/site-logs/{pid}/logs",
        json={
            "log_date": "2026-12-20",
            "weather": "晴",
            "construction_location": "3# 楼二层",
            "construction_team": "钢筋一班",
            "title": title,
            "overview": "正常施工",
            "supervisor_note": "现场记录",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]["id"]


def _inspection(
    client: TestClient,
    pid: str,
    *,
    site_log_id: str | None,
    title: str = "临边防护专项检查",
    location: str = "3# 楼二层东侧",
    item_count: int = 4,
) -> dict[str, Any]:
    response = client.post(
        f"{BASE}/projects/{pid}/safety/inspections",
        json={
            "title": title,
            "type": "daily",
            "area": "主体结构区",
            "location": location,
            "inspector": "王安全员",
            "inspected_at": "2026-12-20T09:00:00Z",
            "site_log_id": site_log_id,
            "items": [
                {"name": f"检查项{i + 1}", "result": "unqualified"}
                for i in range(item_count)
            ],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _issue(
    client: TestClient,
    pid: str,
    inspection: dict[str, Any],
    *,
    item_index: int = 0,
    title: str = "临边防护缺失",
    location: str = "3# 楼二层东侧临边",
    deadline: str = "2026-12-30",
) -> dict[str, Any]:
    item = inspection["items"][item_index]
    response = client.post(
        f"{BASE}/projects/{pid}/safety/inspections/{inspection['id']}/issues",
        json={
            "title": title,
            "item_ids": [item["id"]],
            "responsible_unit": "第一项目部",
            "responsible_person": "李工长",
            "rectification_deadline": deadline,
            "location": location,
        },
    )
    assert response.status_code == 200, response.text
    return response.json()["data"][0]


def _detail(client: TestClient, pid: str, log_id: str) -> dict[str, Any]:
    response = client.get(f"{BASE}/site-logs/{pid}/logs/{log_id}")
    assert response.status_code == 200, response.text
    return response.json()["data"]


def _issue_summary(detail: dict[str, Any], issue_id: str) -> dict[str, Any]:
    matches = [item for item in detail["safety_issues"] if item["issue_id"] == issue_id]
    assert len(matches) == 1, matches
    return matches[0]


def _get_issue(client: TestClient, pid: str, issue_id: str) -> dict[str, Any]:
    response = client.get(f"{BASE}/projects/{pid}/safety/issues/{issue_id}")
    assert response.status_code == 200, response.text
    return response.json()["data"]


def _rectification(client: TestClient, pid: str, issue: dict[str, Any]) -> dict[str, Any]:
    response = client.post(
        f"{BASE}/projects/{pid}/safety/issues/{issue['id']}/rectifications",
        json={
            "responsible_unit": "第一项目部",
            "responsible_person": "李工长",
            "deadline": "2026-12-29",
            "requirement": "按规范补齐防护栏杆并挂设安全网",
            "measures": "加装防护栏杆",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _get_rectification(client: TestClient, pid: str, rectification_id: str) -> dict[str, Any]:
    response = client.get(f"{BASE}/projects/{pid}/safety/rectifications/{rectification_id}")
    assert response.status_code == 200, response.text
    return response.json()["data"]


def _submit_rectification(client: TestClient, pid: str, rectification_id: str) -> None:
    response = client.post(
        f"{BASE}/projects/{pid}/safety/rectifications/{rectification_id}/submit",
        json={
            "operator": "李工长",
            "completed_at": "2026-12-21T10:00:00Z",
            "completion_description": "防护栏杆已补齐，安全网已挂设",
            "completion_result": "整改完成",
            "attachments": [],
        },
    )
    assert response.status_code == 200, response.text


def _review(
    client: TestClient, pid: str, issue_id: str, result: str = "passed"
) -> dict[str, Any]:
    response = client.post(
        f"{BASE}/projects/{pid}/safety/issues/{issue_id}/reviews",
        json={
            "reviewer": "赵监理",
            "reviewed_at": "2026-12-22",
            "result": result,
            "opinion": "现场复核符合要求" if result == "passed" else "仍不符合要求，继续整改",
            "attachments": [],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _get_review(client: TestClient, pid: str, review_id: str) -> dict[str, Any]:
    response = client.get(f"{BASE}/projects/{pid}/safety/reviews")
    assert response.status_code == 200, response.text
    match = next(
        (item for item in response.json()["data"] if item["id"] == review_id), None
    )
    assert match is not None
    return match


def test_real_repositories_and_read_only_snapshots_are_wired(client: TestClient) -> None:
    assert isinstance(client.app.state.site_log_repository, InMemorySiteLogRepository)
    assert isinstance(client.app.state.safety_repository, InMemorySafetyRepository)
    assert callable(client.app.state.site_log_repository._site_log_safety_issue_lookup)
    safety = client.app.state.safety_repository
    assert callable(safety.list_raw_issues)
    assert callable(safety.list_raw_rectifications)
    assert callable(safety.list_raw_reviews)


def test_linked_inspection_issue_appears_in_site_log_detail(client: TestClient) -> None:
    pid = _project(client, "P11-LINK-001")
    log_id = _log(client, pid, "单条隐患日志")
    inspection = _inspection(client, pid, site_log_id=log_id)
    issue = _issue(client, pid, inspection)

    detail = _detail(client, pid, log_id)
    summary = _issue_summary(detail, issue["id"])
    assert summary["code"] == issue["code"]
    assert summary["title"] == issue["title"]
    assert summary["inspection_id"] == inspection["id"]
    assert summary["inspection_code"] == inspection["code"]
    assert summary["status"] == "pending_rectification"
    assert [item["inspection_id"] for item in detail["safety_inspections"]] == [inspection["id"]]


def test_multiple_inspections_and_multiple_issues_are_all_present(client: TestClient) -> None:
    pid = _project(client, "P11-LINK-002")
    log_id = _log(client, pid, "多条隐患日志")
    first = _inspection(client, pid, site_log_id=log_id, title="第一次检查")
    second = _inspection(client, pid, site_log_id=log_id, title="第二次检查")
    first_issues = [
        _issue(client, pid, first, item_index=0, title="隐患A"),
        _issue(client, pid, first, item_index=1, title="隐患B"),
    ]
    second_issue = _issue(client, pid, second, item_index=0, title="隐患C")

    detail = _detail(client, pid, log_id)
    assert {item["issue_id"] for item in detail["safety_issues"]} == {
        first_issues[0]["id"],
        first_issues[1]["id"],
        second_issue["id"],
    }
    assert len(detail["safety_inspections"]) == 2


def test_duplicate_lookup_entries_are_deduplicated_by_issue_id(client: TestClient) -> None:
    pid = _project(client, "P11-LINK-003")
    log_id = _log(client, pid, "去重日志")
    inspection = _inspection(client, pid, site_log_id=log_id)
    issue = _issue(client, pid, inspection)
    repo = client.app.state.site_log_repository
    original = repo._site_log_safety_issue_lookup
    duplicated = original(pid, log_id) + original(pid, log_id)
    repo._site_log_safety_issue_lookup = lambda project_id, site_log_id: duplicated
    try:
        detail = _detail(client, pid, log_id)
        assert len(detail["safety_issues"]) == 1
        assert detail["safety_issues"][0]["issue_id"] == issue["id"]
    finally:
        repo._site_log_safety_issue_lookup = original


def test_issues_from_unlinked_inspections_are_excluded(client: TestClient) -> None:
    pid = _project(client, "P11-LINK-004")
    log_id = _log(client, pid, "未关联检查日志")
    linked = _inspection(client, pid, site_log_id=log_id, title="已关联检查")
    unlinked = _inspection(client, pid, site_log_id=None, title="未关联检查")
    linked_issue = _issue(client, pid, linked, item_index=0, title="应出现")
    unlinked_issue = _issue(client, pid, unlinked, item_index=0, title="不应出现")

    detail = _detail(client, pid, log_id)
    ids = {item["issue_id"] for item in detail["safety_issues"]}
    assert linked_issue["id"] in ids
    assert unlinked_issue["id"] not in ids


def test_issues_from_other_project_are_isolated(client: TestClient) -> None:
    p1 = _project(client, "P11-LINK-005A")
    p2 = _project(client, "P11-LINK-005B")
    log1 = _log(client, p1, "项目一日志")
    log2 = _log(client, p2, "项目二日志")
    inspection1 = _inspection(client, p1, site_log_id=log1, title="项目一检查")
    inspection2 = _inspection(client, p2, site_log_id=log2, title="项目二检查")
    issue1 = _issue(client, p1, inspection1, item_index=0, title="项目一隐患")
    issue2 = _issue(client, p2, inspection2, item_index=0, title="项目二隐患")

    assert {item["issue_id"] for item in _detail(client, p1, log1)["safety_issues"]} == {
        issue1["id"]
    }
    assert {item["issue_id"] for item in _detail(client, p2, log2)["safety_issues"]} == {
        issue2["id"]
    }


def test_unlinking_inspection_removes_issue_summary(client: TestClient) -> None:
    pid = _project(client, "P11-LINK-006")
    log_id = _log(client, pid, "解除关联日志")
    inspection = _inspection(client, pid, site_log_id=log_id)
    issue = _issue(client, pid, inspection)
    assert _issue_summary(_detail(client, pid, log_id), issue["id"])

    response = client.patch(
        f"{BASE}/projects/{pid}/safety/inspections/{inspection['id']}",
        json={"site_log_id": None},
    )
    assert response.status_code == 200, response.text
    detail = _detail(client, pid, log_id)
    assert issue["id"] not in {item["issue_id"] for item in detail["safety_issues"]}
    assert detail["safety_inspections"] == []


def test_issue_status_change_is_reflected_immediately(client: TestClient) -> None:
    pid = _project(client, "P11-LINK-007")
    log_id = _log(client, pid, "隐患状态日志")
    inspection = _inspection(client, pid, site_log_id=log_id)
    issue = _issue(client, pid, inspection)
    assert _issue_summary(_detail(client, pid, log_id), issue["id"])["status"] == (
        "pending_rectification"
    )

    response = client.post(
        f"{BASE}/projects/{pid}/safety/issues/{issue['id']}/escalate",
        json={"reason": "逾期未整改，升级处理"},
    )
    assert response.status_code == 200, response.text
    assert _issue_summary(_detail(client, pid, log_id), issue["id"])["status"] == "escalated"


def test_rectification_progress_change_is_reflected_immediately(client: TestClient) -> None:
    pid = _project(client, "P11-LINK-008")
    log_id = _log(client, pid, "整改进展日志")
    inspection = _inspection(client, pid, site_log_id=log_id)
    issue = _issue(client, pid, inspection)
    rectification = _rectification(client, pid, issue)

    before = _issue_summary(_detail(client, pid, log_id), issue["id"])
    assert before["rectification_id"] == rectification["id"]
    assert before["rectification_code"] == rectification["code"]
    assert before["rectification_status"] == "pending"

    _submit_rectification(client, pid, rectification["id"])
    after = _issue_summary(_detail(client, pid, log_id), issue["id"])
    assert after["rectification_status"] == "submitted"
    assert after["rectification_completed_at"] is not None
    assert after["rectification_completion_description"] == "防护栏杆已补齐，安全网已挂设"


def test_review_result_change_is_reflected_immediately(client: TestClient) -> None:
    pid = _project(client, "P11-LINK-009")
    log_id = _log(client, pid, "复查结果日志")
    inspection = _inspection(client, pid, site_log_id=log_id)
    issue = _issue(client, pid, inspection)
    rectification = _rectification(client, pid, issue)
    _submit_rectification(client, pid, rectification["id"])
    review = _review(client, pid, issue["id"], result="failed")

    summary = _issue_summary(_detail(client, pid, log_id), issue["id"])
    assert summary["review_id"] == review["id"]
    assert summary["review_code"] == review["code"]
    assert summary["review_result"] == "failed"
    assert summary["review_opinion"] == "仍不符合要求，继续整改"


def test_lookup_does_not_mutate_original_issue(client: TestClient) -> None:
    pid = _project(client, "P11-LINK-010")
    log_id = _log(client, pid, "隐患只读日志")
    inspection = _inspection(client, pid, site_log_id=log_id)
    issue = _issue(client, pid, inspection, deadline="2026-01-01")

    before = _get_issue(client, pid, issue["id"])
    assert before["status"] == "pending_rectification"
    _detail(client, pid, log_id)
    assert _get_issue(client, pid, issue["id"]) == before


def test_lookup_does_not_mutate_rectification_or_review_records(client: TestClient) -> None:
    pid = _project(client, "P11-LINK-011")
    log_id = _log(client, pid, "整改复查只读日志")
    inspection = _inspection(client, pid, site_log_id=log_id)
    issue = _issue(client, pid, inspection, deadline="2026-01-01")
    rectification = _rectification(client, pid, issue)
    _submit_rectification(client, pid, rectification["id"])
    review = _review(client, pid, issue["id"])

    rect_before = _get_rectification(client, pid, rectification["id"])
    review_before = _get_review(client, pid, review["id"])
    _detail(client, pid, log_id)
    assert _get_rectification(client, pid, rectification["id"]) == rect_before
    assert _get_review(client, pid, review["id"]) == review_before


def test_summary_is_deep_copied_from_repository(client: TestClient) -> None:
    pid = _project(client, "P11-LINK-012")
    log_id = _log(client, pid, "深拷贝日志")
    inspection = _inspection(client, pid, site_log_id=log_id)
    issue = _issue(client, pid, inspection)

    detail = _detail(client, pid, log_id)
    detail["safety_issues"][0]["title"] = "被外部篡改"
    detail["safety_issues"][0]["status"] = "tampered"
    refreshed = _issue_summary(_detail(client, pid, log_id), issue["id"])
    assert refreshed["title"] == issue["title"]
    assert refreshed["status"] == "pending_rectification"


def test_no_inference_from_date_location_or_free_text(client: TestClient) -> None:
    pid = _project(client, "P11-LINK-013A")
    other = _project(client, "P11-LINK-013B")
    log_id = _log(client, pid, "禁止推断日志")
    linked = _inspection(
        client, pid, site_log_id=log_id, title="同日期同地点检查", location="3# 楼二层东侧"
    )
    expected = _issue(
        client,
        pid,
        linked,
        item_index=0,
        title="明确关联隐患",
        location="3# 楼二层东侧临边",
    )
    other_log = _log(client, other, "其他项目日志")
    other_inspection = _inspection(
        client,
        other,
        site_log_id=other_log,
        title="同日期同地点检查",
        location="3# 楼二层东侧",
    )
    _issue(
        client,
        other,
        other_inspection,
        item_index=0,
        title="同日期同地点同标题隐患",
        location="3# 楼二层东侧临边",
    )

    ids = {item["issue_id"] for item in _detail(client, pid, log_id)["safety_issues"]}
    assert ids == {expected["id"]}


def test_concurrent_log_reads_and_safety_updates_do_not_deadlock(client: TestClient) -> None:
    pid = _project(client, "P11-LINK-014")
    log_id = _log(client, pid, "并发日志")
    inspection = _inspection(client, pid, site_log_id=log_id)
    issues = [
        _issue(client, pid, inspection, item_index=i, title=f"并发隐患{i}")
        for i in range(4)
    ]
    barrier = Barrier(8)

    def read_log() -> None:
        barrier.wait(timeout=_LOOKUP_TIMEOUT)
        assert _detail(client, pid, log_id)["safety_issues"]

    def update_issue(issue_id: str) -> None:
        barrier.wait(timeout=_LOOKUP_TIMEOUT)
        response = client.post(
            f"{BASE}/projects/{pid}/safety/issues/{issue_id}/escalate",
            json={"reason": "并发升级"},
        )
        assert response.status_code == 200, response.text

    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(read_log) for _ in range(4)]
        futures += [pool.submit(update_issue, issue["id"]) for issue in issues]
        for future in futures:
            future.result(timeout=15)


def test_unavailable_lookup_returns_empty_without_wrong_association(client: TestClient) -> None:
    pid = _project(client, "P11-LINK-015")
    log_id = _log(client, pid, "Lookup 缺失日志")
    inspection = _inspection(client, pid, site_log_id=log_id)
    _issue(client, pid, inspection)
    repo = client.app.state.site_log_repository
    original = repo._site_log_safety_issue_lookup
    repo._site_log_safety_issue_lookup = None
    try:
        detail = _detail(client, pid, log_id)
        assert detail["safety_issues"] == []
        assert detail["safety_inspections"][0]["inspection_id"] == inspection["id"]
    finally:
        repo._site_log_safety_issue_lookup = original
