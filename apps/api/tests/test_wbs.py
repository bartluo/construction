"""WBS 与施工进度：层级、校验、汇总与历史均基于运行时内存仓储。"""

from __future__ import annotations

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
    "before_actual_end", "after_actual_end", "note",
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
