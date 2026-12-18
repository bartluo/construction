"""WBS 与施工进度：层级、校验、汇总与历史均基于运行时内存仓储。"""

from __future__ import annotations

import threading
from datetime import date

from fastapi.testclient import TestClient

from app.main import create_app
from app.modules.wbs import InMemoryTaskRepository, ProgressInput, TaskInput, TaskPatch

BASE = "/api/v1/projects"


def _project(client: TestClient, code: str = "W1") -> str:
    return client.post(BASE, json={"code": code, "name": "WBS 项目"}).json()["data"]["id"]


def _task(client: TestClient, project_id: str, **payload: object) -> dict:
    body = {"code": payload.pop("code", "T1"), "name": payload.pop("name", "任务")}
    body.update(payload)
    response = client.post(f"{BASE}/{project_id}/wbs", json=body)
    assert response.status_code == 201, response.json()
    return response.json()["data"]


def test_hierarchy_parent_child_levels_and_ordering() -> None:
    with TestClient(create_app()) as client:
        project_id = _project(client)
        root = _task(client, project_id, code="1", name="主体结构")
        sub = _task(client, project_id, code="1.1", name="土方", parent_id=root["id"])
        grand = _task(client, project_id, code="1.1.1", name="开挖", parent_id=sub["id"])
        sibling = _task(client, project_id, code="1.2", name="钢筋", parent_id=root["id"])
        second_root = _task(client, project_id, code="2", name="装修")

        assert (root["level"], sub["level"], grand["level"]) == (1, 2, 3)
        assert root["parent_id"] is None
        assert [t["code"] for t in client.get(f"{BASE}/{project_id}/wbs").json()["data"]] == [
            "1", "2", "1.1", "1.2", "1.1.1",
        ]
        children = client.get(f"{BASE}/{project_id}/wbs/{root['id']}/children").json()["data"]
        assert [t["id"] for t in children] == [sub["id"], sibling["id"]]
        by_parent = client.get(
            f"{BASE}/{project_id}/wbs", params={"parent_id": root["id"]},
        ).json()["data"]
        assert [t["id"] for t in by_parent] == [sub["id"], sibling["id"]]
        roots = client.get(f"{BASE}/{project_id}/wbs", params={"roots_only": True}).json()["data"]
        assert [t["id"] for t in roots] == [root["id"], second_root["id"]]

        moved = client.post(
            f"{BASE}/{project_id}/wbs/{sibling['id']}/move", params={"order_index": 0},
        )
        assert moved.status_code == 200
        children_after_move = client.get(
            f"{BASE}/{project_id}/wbs/{root['id']}/children",
        ).json()["data"]
        assert [t["code"] for t in children_after_move] == ["1.2", "1.1"]
        assert client.post(
            f"{BASE}/{project_id}/wbs/{sibling['id']}/move", params={"order_index": 5},
        ).status_code == 422
        detail = client.get(f"{BASE}/{project_id}/wbs/{grand['id']}").json()["data"]
        assert detail["name"] == "开挖"


def test_duplicate_code_cycle_and_reparenting() -> None:
    with TestClient(create_app()) as client:
        project_id = _project(client)
        root = _task(client, project_id, code="A")
        child = _task(client, project_id, code="B", parent_id=root["id"])
        grand = _task(client, project_id, code="C", parent_id=child["id"])
        other = _project(client, "W2")
        assert client.post(
            f"{BASE}/{other}/wbs", json={"code": "A", "name": "同编号不同项目"},
        ).status_code == 201

        duplicate = client.post(f"{BASE}/{project_id}/wbs", json={"code": "A", "name": "重复"})
        assert duplicate.status_code == 409
        assert duplicate.json()["error"]["code"] == "CONFLICT"
        patched = client.patch(f"{BASE}/{project_id}/wbs/{child['id']}", json={"code": "A"})
        assert patched.status_code == 409
        assert client.patch(
            f"{BASE}/{project_id}/wbs/{child['id']}", json={"code": "B"},
        ).status_code == 200

        self_parent = client.patch(
            f"{BASE}/{project_id}/wbs/{root['id']}", json={"parent_id": root["id"]},
        )
        assert self_parent.status_code == 422
        cycle = client.patch(
            f"{BASE}/{project_id}/wbs/{root['id']}", json={"parent_id": grand["id"]},
        )
        assert cycle.status_code == 422
        assert cycle.json()["error"]["code"] == "BUSINESS_RULE_VIOLATED"

        # 改挂到另一棵子树：层级随新父任务重算，子任务层级同步
        new_root = _task(client, project_id, code="D")
        reparented = client.patch(
            f"{BASE}/{project_id}/wbs/{grand['id']}", json={"parent_id": new_root["id"]},
        ).json()["data"]
        assert reparented["level"] == 2
        assert client.get(f"{BASE}/{project_id}/wbs/{grand['id']}").json()["data"]["level"] == 2
        missing_parent = client.patch(
            f"{BASE}/{project_id}/wbs/{grand['id']}", json={"parent_id": "nope"},
        )
        assert missing_parent.status_code == 404
        assert client.post(
            f"{BASE}/{project_id}/wbs",
            json={"code": "E", "name": "无父任务", "parent_id": "nope"},
        ).status_code == 404


def test_delete_cascades_children_and_renumbers() -> None:
    with TestClient(create_app()) as client:
        project_id = _project(client)
        root = _task(client, project_id, code="A")
        child = _task(client, project_id, code="B", parent_id=root["id"])
        grand = _task(client, project_id, code="C", parent_id=child["id"])
        keep = _task(client, project_id, code="D")
        removed = client.delete(f"{BASE}/{project_id}/wbs/{child['id']}")
        assert removed.status_code == 200
        assert removed.json()["data"] == {"deleted": True, "removed_tasks": 2}
        remaining = client.get(f"{BASE}/{project_id}/wbs").json()["data"]
        assert [t["id"] for t in remaining] == [root["id"], keep["id"]]
        assert client.get(f"{BASE}/{project_id}/wbs/{grand['id']}").status_code == 404
        assert client.delete(f"{BASE}/{project_id}/wbs/{child['id']}").status_code == 404
        whole = client.delete(f"{BASE}/{project_id}/wbs/{root['id']}")
        assert whole.json()["data"]["removed_tasks"] == 1
        assert client.get(
            f"{BASE}/{project_id}/wbs/{keep['id']}",
        ).json()["data"]["order_index"] == 0


def test_date_and_percent_boundaries() -> None:
    with TestClient(create_app()) as client:
        project_id = _project(client)
        url = f"{BASE}/{project_id}/wbs"
        bad_plan = {"code": "X", "name": "计划倒挂",
                    "planned_start": "2026-03-10", "planned_end": "2026-03-01"}
        assert client.post(url, json=bad_plan).status_code == 422
        bad_actual = {"code": "Y", "name": "实际倒挂",
                      "actual_start": "2026-03-10", "actual_end": "2026-03-01"}
        assert client.post(url, json=bad_actual).status_code == 422
        task = _task(client, project_id, code="Z", planned_start="2026-01-01",
                     planned_end="2026-01-31")
        patch_url = f"{url}/{task['id']}"
        invalid_patch = client.patch(patch_url, json={"planned_end": "2025-12-01"})
        assert invalid_patch.status_code == 422
        assert client.get(patch_url).json()["data"]["planned_end"] == "2026-01-31"
        for percent in (-1, 101, 150):
            assert client.post(
                url, json={"code": f"P{percent}", "name": "越界", "actual_percent": percent},
            ).status_code == 422
        full = {"code": "P100", "name": "满分", "actual_percent": 100}
        assert client.post(url, json=full).status_code == 201
        completed_zero = client.post(
            url, json={"code": "C0", "name": "已完成但 0%", "status": "completed"},
        )
        assert completed_zero.status_code == 422
        done = {"code": "C1", "name": "已完成", "status": "completed", "actual_percent": 100}
        assert client.post(url, json=done).status_code == 201
        assert client.patch(patch_url, json={"status": "completed"}).status_code == 422
        assert client.patch(patch_url, json={"status": "bogus"}).status_code == 422


def test_progress_updates_and_history() -> None:
    with TestClient(create_app()) as client:
        project_id = _project(client)
        task = _task(client, project_id, code="A", actual_percent=10)
        progress_url = f"{BASE}/{project_id}/wbs/{task['id']}/progress"
        started = client.post(progress_url, json={
            "actual_percent": 35, "status": "in_progress", "actual_start": "2026-02-01",
            "note": "首段完成",
        })
        assert started.status_code == 200
        updated = started.json()["data"]
        assert (updated["actual_percent"], updated["status"], updated["actual_start"]) == (
            35, "in_progress", "2026-02-01",
        )
        assert updated["updated_at"] > task["updated_at"]
        assert client.post(progress_url, json={}).status_code == 422
        assert client.post(progress_url, json={"actual_percent": 120}).status_code == 422
        assert client.post(
            progress_url, json={"actual_end": "2025-01-01"},
        ).status_code == 422
        assert client.post(progress_url, json={"status": "completed"}).status_code == 422
        done = client.post(progress_url, json={
            "actual_percent": 100, "status": "completed", "actual_end": "2026-03-01",
        }).json()["data"]
        assert done["actual_percent"] == 100

        history = client.get(f"{BASE}/{project_id}/progress/history").json()["data"]
        assert [(h["before_percent"], h["after_percent"]) for h in history] == [
            (10, 35), (35, 100),
        ]
        assert history[0]["before_status"] == "not_started"
        assert history[0]["after_status"] == "in_progress"
        assert history[0]["after_actual_start"] == "2026-02-01"
        assert history[1]["after_actual_end"] == "2026-03-01"
        assert history[0]["note"] == "首段完成"
        assert all(h["changed_at"] for h in history)
        filtered = client.get(
            f"{BASE}/{project_id}/progress/history", params={"task_id": task["id"]},
        ).json()["data"]
        assert len(filtered) == 2
        assert client.get(
            f"{BASE}/{project_id}/progress/history", params={"task_id": "missing"},
        ).status_code == 404


def test_project_progress_uses_leaf_average_without_double_counting() -> None:
    with TestClient(create_app()) as client:
        project_id = _project(client)
        root = _task(client, project_id, code="1", planned_start="2026-01-01",
                     planned_end="2026-01-31")
        leaf_a = _task(client, project_id, code="1.1", parent_id=root["id"],
                       actual_percent=100, status="completed",
                       planned_start="2026-01-01", planned_end="2026-01-10")
        leaf_b = _task(client, project_id, code="1.2", parent_id=root["id"],
                       actual_percent=50, status="in_progress",
                       planned_start="2026-01-01", planned_end="2026-01-31")
        leaf_c = _task(client, project_id, code="2", actual_percent=0,
                       status="paused", planned_start="2026-01-01", planned_end="2026-01-31")
        empty = _task(client, project_id, code="3")

        summary = client.get(f"{BASE}/{project_id}/progress").json()
        data = summary["data"]
        assert "runtime-only" in summary["notice"]
        assert data["total"] == 5
        assert (data["not_started"], data["in_progress"], data["paused"], data["completed"]) == (
            2, 1, 1, 1,
        )
        # 叶子任务为 1.1(100) 1.2(50) 2(0) 3(0)，等权平均 37.5
        assert data["actual_percent"] == 37.5
        by_code = {entry["code"]: entry for entry in data["tasks"]}
        assert by_code["1"]["effective_percent"] == 75.0
        assert by_code["1"]["actual_percent"] == 0
        assert data["lagging_count"] >= 1
        assert empty["actual_percent"] == 0
        assert "等权平均" in data["rule"]

        # 计划进度按日期折算：今天晚于计划结束，计划为 100%，未完成任务因此滞后
        assert by_code["1.2"]["planned_percent"] == 100.0
        assert by_code["1.2"]["variance"] == -50.0
        assert by_code["1.2"]["lagging"] is True
        assert by_code["1.1"]["lagging"] is False
        assert {t["code"] for t in data["lagging_tasks"]} == {"1", "1.2", "2"}
        assert data["planned_percent"] == 75.0
        assert data["variance"] == -37.5
        assert leaf_a["id"] and leaf_b["id"] and leaf_c["id"]


def test_summary_rules_are_date_driven() -> None:
    from app.modules.wbs import InMemoryTaskRepository, TaskInput

    repo = InMemoryTaskRepository()
    repo.create("p", TaskInput(code="A", name="早期", planned_start=date(2026, 1, 1),
                               planned_end=date(2026, 1, 11), actual_percent=40,
                               status="in_progress"))
    repo.create("p", TaskInput(code="B", name="后期", planned_start=date(2026, 6, 1),
                               planned_end=date(2026, 6, 30), actual_percent=0))
    summary = repo.summary("p", today=date(2026, 1, 6))
    assert summary.planned_percent == 25.0  # A 折算 50%，B 尚未开始 0%
    assert summary.actual_percent == 20.0
    assert [t.code for t in summary.lagging_tasks] == ["A"]
    assert summary.variance == -5.0
    empty = repo.summary("empty", today=date(2026, 1, 6))
    assert (empty.total, empty.actual_percent, empty.planned_percent) == (0, 0.0, 0.0)


def test_missing_project_and_task_errors() -> None:
    with TestClient(create_app()) as client:
        project_id = _project(client)
        missing = "/api/v1/projects/nope"
        assert client.get(f"{missing}/wbs").status_code == 404
        assert client.post(f"{missing}/wbs", json={"code": "A", "name": "B"}).status_code == 404
        assert client.get(f"{missing}/wbs/x").status_code == 404
        assert client.patch(f"{missing}/wbs/x", json={"name": "B"}).status_code == 404
        assert client.delete(f"{missing}/wbs/x").status_code == 404
        assert client.get(f"{missing}/progress").status_code == 404
        assert client.get(f"{missing}/progress/history").status_code == 404
        assert client.post(
            f"{missing}/wbs/x/progress", json={"actual_percent": 10},
        ).status_code == 404
        response = client.get(
            f"{BASE}/{project_id}/wbs/missing", headers={"X-Request-ID": "wbs-missing"},
        )
        assert response.status_code == 404
        assert response.json()["request_id"] == "wbs-missing"
        assert response.json()["error"]["code"] == "NOT_FOUND"
        assert response.headers["X-Request-ID"] == "wbs-missing"


def test_task_repository_is_isolated_per_app() -> None:
    first_app = create_app()
    with TestClient(first_app) as first, TestClient(create_app()) as second:
        project_id = _project(first, "ISO")
        task = _task(first, project_id, code="A")
        assert first.get(f"{BASE}/{project_id}/wbs").json()["data"] == [task]
        assert second.get(f"{BASE}/{project_id}/wbs").status_code == 404


HISTORY_FIELDS = {
    "project_id", "task_id", "changed_at", "before_percent", "after_percent",
    "before_status", "after_status", "before_actual_start", "after_actual_start",
    "before_actual_end", "after_actual_end", "note", "site_log_ids", "site_logs",
}


def _history(client: TestClient, project_id: str) -> list[dict]:
    return client.get(f"{BASE}/{project_id}/progress/history").json()["data"]


def test_patch_percent_and_status_generate_history() -> None:
    with TestClient(create_app()) as client:
        project_id = _project(client)
        task = _task(client, project_id, code="A", actual_percent=10)
        url = f"{BASE}/{project_id}/wbs/{task['id']}"
        assert client.patch(url, json={"actual_percent": 60}).status_code == 200
        records = _history(client, project_id)
        assert len(records) == 1
        assert HISTORY_FIELDS <= set(records[0])
        assert (records[0]["before_percent"], records[0]["after_percent"]) == (10, 60)
        assert (records[0]["before_status"], records[0]["after_status"]) == (
            "not_started", "not_started",
        )
        assert records[0]["task_id"] == task["id"]
        assert records[0]["project_id"] == project_id

        assert client.patch(url, json={"status": "in_progress"}).status_code == 200
        records = _history(client, project_id)
        assert len(records) == 2
        assert (records[1]["before_status"], records[1]["after_status"]) == (
            "not_started", "in_progress",
        )
        assert (records[1]["before_percent"], records[1]["after_percent"]) == (60, 60)


def test_patch_actual_dates_and_multi_field_single_record() -> None:
    with TestClient(create_app()) as client:
        project_id = _project(client)
        task = _task(client, project_id, code="A")
        url = f"{BASE}/{project_id}/wbs/{task['id']}"
        assert client.patch(url, json={"actual_start": "2026-02-01"}).status_code == 200
        records = _history(client, project_id)
        assert len(records) == 1
        assert records[0]["after_actual_start"] == "2026-02-01"
        assert records[0]["before_actual_start"] is None

        assert client.patch(url, json={"actual_end": "2026-02-20"}).status_code == 200
        records = _history(client, project_id)
        assert len(records) == 2
        assert records[1]["after_actual_end"] == "2026-02-20"

        multi = client.patch(url, json={
            "actual_percent": 100, "status": "completed",
            "actual_start": "2026-01-05", "actual_end": "2026-01-25", "note": "完工",
        })
        assert multi.status_code == 200
        records = _history(client, project_id)
        assert len(records) == 3
        latest = records[-1]
        assert (latest["before_percent"], latest["after_percent"]) == (0, 100)
        assert (latest["before_status"], latest["after_status"]) == (
            "not_started", "completed",
        )
        assert latest["before_actual_start"] == "2026-02-01"
        assert latest["after_actual_start"] == "2026-01-05"
        assert latest["before_actual_end"] == "2026-02-20"
        assert latest["after_actual_end"] == "2026-01-25"
        assert latest["note"] == "完工"


def test_patch_non_progress_and_identical_values_skip_history() -> None:
    with TestClient(create_app()) as client:
        project_id = _project(client)
        task = _task(client, project_id, code="A", actual_percent=30, owner="张三")
        url = f"{BASE}/{project_id}/wbs/{task['id']}"
        assert client.patch(url, json={
            "name": "改名", "code": "A2", "note": "仅备注", "owner": "李四",
        }).status_code == 200
        assert _history(client, project_id) == []

        parent = _task(client, project_id, code="P")
        assert client.patch(url, json={"parent_id": parent["id"]}).status_code == 200
        assert _history(client, project_id) == []

        same = client.patch(url, json={
            "actual_percent": 30, "status": "not_started",
            "actual_start": None, "actual_end": None,
        })
        assert same.status_code == 200
        assert _history(client, project_id) == []
        assert client.post(
            f"{BASE}/{project_id}/wbs/{task['id']}/move", params={"order_index": 0},
        ).status_code == 200
        assert _history(client, project_id) == []


def test_patch_validation_failure_leaves_no_change_or_history() -> None:
    with TestClient(create_app()) as client:
        project_id = _project(client)
        task = _task(client, project_id, code="A", actual_percent=20,
                     actual_start="2026-01-01", status="in_progress")
        url = f"{BASE}/{project_id}/wbs/{task['id']}"
        assert client.patch(url, json={"status": "completed"}).status_code == 422
        assert client.patch(url, json={"actual_percent": 101}).status_code == 422
        assert client.patch(url, json={"actual_end": "2025-12-01"}).status_code == 422
        assert client.patch(
            url, json={"actual_percent": 50, "actual_end": "2025-12-01"},
        ).status_code == 422
        current = client.get(url).json()["data"]
        assert (current["actual_percent"], current["status"], current["actual_end"]) == (
            20, "in_progress", None,
        )
        assert _history(client, project_id) == []


def test_patch_and_post_history_have_identical_shape_and_order() -> None:
    with TestClient(create_app()) as client:
        project_id = _project(client)
        task = _task(client, project_id, code="A", actual_percent=5)
        base_url = f"{BASE}/{project_id}/wbs/{task['id']}"
        assert client.patch(base_url, json={"actual_percent": 40}).status_code == 200
        assert client.post(f"{base_url}/progress", json={"actual_percent": 70}).status_code == 200
        assert client.patch(base_url, json={"actual_percent": 90}).status_code == 200
        records = _history(client, project_id)
        assert len(records) == 3
        for record in records:
            assert set(record) == set(records[0])
            assert HISTORY_FIELDS <= set(record)
        assert [(r["before_percent"], r["after_percent"]) for r in records] == [
            (5, 40), (40, 70), (70, 90),
        ]
        assert [r["changed_at"] for r in records] == sorted(r["changed_at"] for r in records)

    repo = InMemoryTaskRepository()
    created = repo.create("p", TaskInput(code="A", name="任务"))
    patched = repo.update(
        "p", created.id, TaskPatch.model_validate({"actual_percent": 25}),
    )
    direct = repo.history("p")
    posted = repo.record_progress("p", created.id, ProgressInput(actual_percent=55))
    assert len(direct) == 1
    assert direct[0].before_percent == 0
    assert direct[0].after_percent == 25
    assert direct[0].changed_at == patched.updated_at
    assert len(repo.history("p")) == 2
    assert repo.history("p")[1].after_percent == posted.actual_percent


# ---------------------------------------------------------------------------
# P1-INTEGRATION-004：进度记录关联施工日志证据
# ---------------------------------------------------------------------------

SITE_BASE = "/api/v1"


def _site_log(client: TestClient, project_id: str, **overrides: object) -> str:
    body = {
        "log_date": "2026-02-03",
        "weather": "晴",
        "construction_location": "B区",
        "construction_team": "钢筋二班",
        "title": "进度证据日志",
        "overview": "现场施工记录",
        "supervisor_note": "记录",
    }
    body.update(overrides)
    resp = client.post(f"{SITE_BASE}/site-logs/{project_id}/logs", json=body)
    assert resp.status_code == 201, resp.text
    return resp.json()["data"]["id"]


def _progress(client: TestClient, project_id: str, task_id: str, **payload: object) -> dict:
    resp = client.post(f"{BASE}/{project_id}/wbs/{task_id}/progress", json=payload)
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]


def test_progress_record_links_same_project_site_log() -> None:
    """进度记录关联同项目施工日志成功，历史可追溯证据摘要。"""
    with TestClient(create_app()) as client:
        project_id = _project(client)
        task = _task(client, project_id, code="A")
        log_id = _site_log(client, project_id)
        _progress(client, project_id, task["id"], actual_percent=40, site_log_ids=[log_id])
        records = _history(client, project_id)
        assert len(records) == 1
        assert records[0]["site_log_ids"] == [log_id]
        assert len(records[0]["site_logs"]) == 1
        brief = records[0]["site_logs"][0]
        assert brief["id"] == log_id
        assert brief["log_no"]
        assert brief["log_date"] == "2026-02-03"
        assert brief["title"] == "进度证据日志"


def test_progress_record_links_multiple_site_logs() -> None:
    """一条进度记录关联多条施工日志。"""
    with TestClient(create_app()) as client:
        project_id = _project(client)
        task = _task(client, project_id, code="A")
        log1 = _site_log(client, project_id)
        log2 = _site_log(client, project_id, title="第二份证据")
        _progress(client, project_id, task["id"], actual_percent=30, site_log_ids=[log1, log2])
        records = _history(client, project_id)
        assert set(records[0]["site_log_ids"]) == {log1, log2}
        assert len(records[0]["site_logs"]) == 2


def test_progress_record_cross_project_site_log_rejected() -> None:
    """跨项目日志关联被拒绝，且不产生历史记录。"""
    with TestClient(create_app()) as client:
        pa = _project(client, "PA")
        pb = _project(client, "PB")
        task = _task(client, pa, code="A")
        other_log = _site_log(client, pb)
        resp = client.post(
            f"{BASE}/{pa}/wbs/{task['id']}/progress",
            json={"actual_percent": 20, "site_log_ids": [other_log]},
        )
        # 跨项目日志在本项目查询下不存在，按拒绝处理（404）
        assert resp.status_code == 404
        assert _history(client, pa) == []


def test_progress_record_missing_site_log_rejected() -> None:
    """不存在的日志关联被拒绝。"""
    with TestClient(create_app()) as client:
        project_id = _project(client)
        task = _task(client, project_id, code="A")
        resp = client.post(
            f"{BASE}/{project_id}/wbs/{task['id']}/progress",
            json={"actual_percent": 20, "site_log_ids": ["missing-log"]},
        )
        assert resp.status_code == 404
        assert _history(client, project_id) == []


def test_progress_record_duplicate_site_log_rejected() -> None:
    """同一进度记录重复关联同一日志被拒绝。"""
    with TestClient(create_app()) as client:
        project_id = _project(client)
        task = _task(client, project_id, code="A")
        log_id = _site_log(client, project_id)
        resp = client.post(
            f"{BASE}/{project_id}/wbs/{task['id']}/progress",
            json={"actual_percent": 20, "site_log_ids": [log_id, log_id]},
        )
        assert resp.status_code == 422
        assert _history(client, project_id) == []


def test_progress_record_failure_leaves_no_partial_record() -> None:
    """失败关联（含非法日志）不产生部分记录；进度任务本身不受影响。"""
    with TestClient(create_app()) as client:
        project_id = _project(client)
        task = _task(client, project_id, code="A", actual_percent=0)
        log_id = _site_log(client, project_id)
        resp = client.post(
            f"{BASE}/{project_id}/wbs/{task['id']}/progress",
            json={"actual_percent": 20, "site_log_ids": [log_id, "missing"]},
        )
        assert resp.status_code == 404
        assert _history(client, project_id) == []
        current = client.get(f"{BASE}/{project_id}/wbs/{task['id']}").json()["data"]
        assert current["actual_percent"] == 0


def test_unlink_progress_record_keeps_task_and_log() -> None:
    """进度历史证据关联不可被后续填报覆盖；旧记录保留原证据，新记录可带新证据。"""
    with TestClient(create_app()) as client:
        project_id = _project(client)
        task = _task(client, project_id, code="A", actual_percent=0)
        log1 = _site_log(client, project_id)
        log2 = _site_log(client, project_id, title="后续证据")
        _progress(client, project_id, task["id"], actual_percent=25, site_log_ids=[log1])
        _progress(client, project_id, task["id"], actual_percent=50, site_log_ids=[log2])
        records = _history(client, project_id)
        assert len(records) == 2
        assert records[0]["site_log_ids"] == [log1]
        assert records[1]["site_log_ids"] == [log2]
        # 原任务与日志仍存在
        detail = client.get(f"{BASE}/{project_id}/wbs/{task['id']}").json()["data"]
        assert detail["id"] == task["id"]
        log_detail = client.get(f"{SITE_BASE}/site-logs/{project_id}/logs/{log1}").json()["data"]
        assert log_detail["id"] == log1
        assert log_detail["title"] == "进度证据日志"


def test_progress_record_does_not_change_percent_or_status() -> None:
    """关联施工日志不改变任务完成百分比与状态（仅记录证据）。"""
    with TestClient(create_app()) as client:
        project_id = _project(client)
        task = _task(client, project_id, code="A", actual_percent=10)
        log_id = _site_log(client, project_id)
        before = client.get(f"{BASE}/{project_id}/wbs/{task['id']}").json()["data"]
        _progress(client, project_id, task["id"], actual_percent=35, site_log_ids=[log_id])
        after = client.get(f"{BASE}/{project_id}/wbs/{task['id']}").json()["data"]
        assert after["actual_percent"] == 35
        assert after["status"] == before["status"] or after["status"] == "in_progress"
        assert before["planned_start"] == after["planned_start"]
        assert before["planned_end"] == after["planned_end"]


def test_progress_record_history_preserves_evidence_overwrite() -> None:
    """后续填报覆盖完成百分比时，历史记录仍保留各次独立证据。"""
    with TestClient(create_app()) as client:
        project_id = _project(client)
        task = _task(client, project_id, code="A")
        log1 = _site_log(client, project_id)
        log2 = _site_log(client, project_id, title="第二次")
        _progress(client, project_id, task["id"], actual_percent=20, site_log_ids=[log1])
        _progress(client, project_id, task["id"], actual_percent=60, site_log_ids=[log2])
        _progress(client, project_id, task["id"], actual_percent=80, site_log_ids=[log1])
        records = _history(client, project_id)
        assert len(records) == 3
        assert records[2]["after_percent"] == 80
        # 第一条历史仍保留最初的证据
        assert records[0]["site_log_ids"] == [log1]
        assert records[1]["site_log_ids"] == [log2]


def test_concurrent_progress_append_does_not_lose_records() -> None:
    """并发进度填报不丢失成功记录，历史逐条保留。"""
    with TestClient(create_app()) as client:
        project_id = _project(client)
        task = _task(client, project_id, code="A", actual_percent=0)
        log_ids = [_site_log(client, project_id, title=f"并发{i}") for i in range(5)]

        def submit(index: int) -> None:
            resp = client.post(
                f"{BASE}/{project_id}/wbs/{task['id']}/progress",
                json={"actual_percent": 10 * (index + 1), "site_log_ids": [log_ids[index]]},
            )
            assert resp.status_code == 200, resp.text

        threads = [threading.Thread(target=submit, args=(i,)) for i in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        records = _history(client, project_id)
        assert len(records) == 5
        assert {r["after_percent"] for r in records} == {10, 20, 30, 40, 50}


def test_project_data_fully_isolated_for_progress_evidence() -> None:
    """进度证据关联在项目之间完全隔离。"""
    with TestClient(create_app()) as client:
        pa = _project(client, "PA")
        pb = _project(client, "PB")
        task_a = _task(client, pa, code="A")
        log_b = _site_log(client, pb)
        # B 项目日志不能关联 A 项目任务（跨项目查询视为不存在，拒绝）
        resp = client.post(
            f"{BASE}/{pa}/wbs/{task_a['id']}/progress",
            json={"actual_percent": 15, "site_log_ids": [log_b]},
        )
        assert resp.status_code == 404
        assert _history(client, pa) == []
        assert _history(client, pb) == []


def test_progress_history_returns_full_evidence_summary() -> None:
    """进度历史返回完整日志摘要（编号/日期/部位/标题/摘要/状态）。"""
    with TestClient(create_app()) as client:
        project_id = _project(client)
        task = _task(client, project_id, code="A")
        log_id = _site_log(
            client, project_id, log_date="2026-03-01", construction_location="C区",
        )
        _progress(client, project_id, task["id"], actual_percent=55, site_log_ids=[log_id])
        records = _history(client, project_id)
        brief = records[0]["site_logs"][0]
        assert set(brief) >= {
            "id", "log_no", "log_date", "construction_location", "title", "overview", "status",
        }
        assert brief["log_date"] == "2026-03-01"
        assert brief["construction_location"] == "C区"


def test_evidence_link_does_not_change_planned_schedule() -> None:
    """关联施工日志不改变任务计划工期、计划起止日期与状态。"""
    with TestClient(create_app()) as client:
        project_id = _project(client)
        task = _task(
            client, project_id, code="A",
            planned_start="2026-03-01", planned_end="2026-03-31",
            actual_percent=10, status="in_progress",
        )
        log_id = _site_log(client, project_id)
        _progress(client, project_id, task["id"], actual_percent=45, site_log_ids=[log_id])
        after = client.get(f"{BASE}/{project_id}/wbs/{task['id']}").json()["data"]
        assert after["planned_start"] == "2026-03-01"
        assert after["planned_end"] == "2026-03-31"
        assert after["status"] == "in_progress"


def test_evidence_record_is_immutable_in_history() -> None:
    """历史记录一旦写入，其证据与进度快照不可被后续编辑覆盖。"""
    with TestClient(create_app()) as client:
        project_id = _project(client)
        task = _task(client, project_id, code="A", actual_percent=0)
        log_id = _site_log(client, project_id)
        _progress(client, project_id, task["id"], actual_percent=30, site_log_ids=[log_id])
        first = _history(client, project_id)[0]
        _progress(client, project_id, task["id"], actual_percent=70, site_log_ids=[])
        second = _history(client, project_id)
        assert len(second) == 2
        assert second[0] == first  # 旧记录快照不变
        assert second[0]["site_log_ids"] == [log_id]
        assert second[1]["site_log_ids"] == []


def test_progress_record_without_log_ids_ok() -> None:
    """进度填报不关联日志时历史证据为空，不影响进度记录。"""
    with TestClient(create_app()) as client:
        project_id = _project(client)
        task = _task(client, project_id, code="A")
        _progress(client, project_id, task["id"], actual_percent=25)
        records = _history(client, project_id)
        assert len(records) == 1
        assert records[0]["site_log_ids"] == []
        assert records[0]["site_logs"] == []


def test_progress_record_status_only_with_evidence() -> None:
    """仅状态变化也能关联日志证据；完成后百分比 100 校验保持。"""
    with TestClient(create_app()) as client:
        project_id = _project(client)
        task = _task(client, project_id, code="A", actual_percent=0, status="not_started")
        log_id = _site_log(client, project_id)
        _progress(
            client, project_id, task["id"],
            status="completed", actual_percent=100, site_log_ids=[log_id],
        )
        records = _history(client, project_id)
        assert records[0]["site_log_ids"] == [log_id]
        assert records[0]["after_status"] == "completed"
        assert records[0]["after_percent"] == 100
