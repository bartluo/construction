"""P1-SCHEDULE-001 施工计划与关键线路管理专项测试。

覆盖计划状态机、WBS 只读关联、四种依赖关系、CPM 计算、基准、偏差、
变更、预警、统计、项目隔离、幂等、并发与失败原子性。
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app
from app.modules.schedule import (
    CpmCalculationError,
    Dependency,
    ScheduleTask,
    calculate_cpm,
)

BASE = "/api/v1/projects"
START = date(2026, 1, 1)
BASE_DATE = "2026-01-01"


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
    return _new_project(client, "P-SCHEDULE-001")


@pytest.fixture()
def other_project_id(client: TestClient) -> str:
    return _new_project(client, "P-SCHEDULE-002")


def _url(project_id: str, suffix: str = "") -> str:
    return f"{BASE}/{project_id}/schedule{suffix}"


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


def _day(offset: int) -> date:
    return START + timedelta(days=offset)


def _iso(offset: int) -> str:
    return _day(offset).isoformat()


def _plan(
    client: TestClient,
    project_id: str,
    code: str = "PLAN-1",
    **extra: Any,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "code": code,
        "name": f"{code} 施工计划",
        "plan_type": "master",
        "start_date": _iso(0),
        "end_date": _iso(30),
        "compiler": "计划工程师",
        "compiled_date": _iso(0),
        "description": "专项测试计划",
    }
    payload.update(extra)
    return _data(client.post(_url(project_id, "/plans"), json=payload), 201)


def _plan_in_status(
    client: TestClient,
    project_id: str,
    code: str,
    target: str,
    **extra: Any,
) -> dict[str, Any]:
    plan = _plan(client, project_id, code, **extra)
    plan_id = plan["id"]
    if target == "draft":
        return plan
    submitted = _data(client.post(_url(project_id, f"/plans/{plan_id}/submit"), json={}))
    if target == "pending_review":
        return submitted
    decision = "rejected" if target == "rejected" else "approved"
    reviewed = _data(
        client.post(
            _url(project_id, f"/plans/{plan_id}/review"),
            json={"result": decision},
        )
    )
    if target in {"approved", "rejected"}:
        return reviewed
    if target == "published":
        return _data(client.post(_url(project_id, f"/plans/{plan_id}/publish"), json={}))
    if target == "archived":
        return _data(client.post(_url(project_id, f"/plans/{plan_id}/archive"), json={}))
    raise AssertionError(f"unsupported plan status: {target}")


def _wbs(client: TestClient, project_id: str, code: str) -> dict[str, Any]:
    return _data(
        client.post(
            f"{BASE}/{project_id}/wbs",
            json={
                "code": code,
                "name": f"WBS {code}",
                "planned_start": _iso(0),
                "planned_end": _iso(10),
            },
        ),
        201,
    )


def _task(
    client: TestClient,
    project_id: str,
    plan_id: str,
    code: str,
    wbs_task_id: str,
    *,
    start: int = 0,
    end: int = 2,
    is_milestone: bool = False,
    **extra: Any,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "code": code,
        "wbs_task_id": wbs_task_id,
        "name": f"任务 {code}",
        "start_date": _iso(start),
        "end_date": _iso(start if is_milestone else end),
        "is_milestone": is_milestone,
        "responsible_unit": "一公司",
    }
    payload.update(extra)
    return _data(
        client.post(_url(project_id, f"/plans/{plan_id}/tasks"), json=payload),
        201,
    )


def _cpm_task(
    task_id: str,
    code: str,
    start_offset: int,
    duration: int,
    *,
    is_milestone: bool = False,
) -> ScheduleTask:
    duration_days = 0 if is_milestone else duration
    now = datetime.now(UTC)
    return ScheduleTask(
        id=task_id,
        project_id="P-SCHEDULE-001",
        plan_id="PLAN-1",
        code=code,
        wbs_task_id=f"WBS-{code}",
        wbs_task_code=f"WBS-{code}",
        wbs_task_name=f"WBS {code}",
        name=code,
        start_date=_day(start_offset),
        end_date=_day(start_offset if is_milestone else start_offset + duration - 1),
        duration_days=duration_days,
        status="not_started",
        is_milestone=is_milestone,
        created_at=now,
        updated_at=now,
    )


def _relation(
    predecessor: str,
    successor: str,
    relation_type: str,
    *,
    lag_days: int = 0,
    lead_days: int = 0,
) -> Dependency:
    now = datetime.now(UTC)
    return Dependency(
        id=f"{predecessor}-{successor}-{relation_type}",
        project_id="P-SCHEDULE-001",
        plan_id="PLAN-1",
        predecessor_id=predecessor,
        successor_id=successor,
        relation_type=relation_type,
        lag_days=lag_days,
        lead_days=lead_days,
        created_at=now,
        updated_at=now,
    )


def _cpm(tasks: list[ScheduleTask], relations: list[Dependency]):
    return calculate_cpm("PLAN-1", "P-SCHEDULE-001", tasks, relations, 1)


# ---------------- 计划、状态机与任务 ----------------
def test_plan_crud(client: TestClient, project_id: str) -> None:
    created = _plan(client, project_id)
    plan_id = created["id"]
    assert created["status"] == "draft"
    fetched = _data(client.get(_url(project_id, f"/plans/{plan_id}")))
    assert fetched["code"] == "PLAN-1"
    updated = _data(
        client.patch(
            _url(project_id, f"/plans/{plan_id}"), json={"name": "总控计划（修订）"}
        )
    )
    assert updated["name"] == "总控计划（修订）"
    items, page = _page(client.get(_url(project_id, "/plans?search=PLAN")))
    assert len(items) == 1 and page["total"] == 1


def test_plan_status_filter_via_api(
    client: TestClient, project_id: str, other_project_id: str
) -> None:
    draft = _plan_in_status(client, project_id, "PLAN-D", "draft", name="核心草稿计划")
    pending = _plan_in_status(
        client, project_id, "PLAN-P", "pending_review", name="核心待审计划"
    )
    approved = _plan_in_status(
        client, project_id, "PLAN-A", "approved", name="核心批准计划"
    )
    published = _plan_in_status(
        client, project_id, "PLAN-S", "published", name="核心发布计划"
    )
    _plan_in_status(
        client, other_project_id, "PLAN-FOREIGN", "published", name="核心发布计划"
    )

    items, page = _page(client.get(_url(project_id, "/plans")))
    assert {item["id"] for item in items} == {
        draft["id"],
        pending["id"],
        approved["id"],
        published["id"],
    }
    assert page["total"] == 4

    items, page = _page(client.get(_url(project_id, "/plans?status=draft")))
    assert [item["id"] for item in items] == [draft["id"]]
    assert page["total"] == 1

    items, page = _page(client.get(_url(project_id, "/plans?status=published")))
    assert [item["id"] for item in items] == [published["id"]]
    assert page["total"] == 1

    items, page = _page(
        client.get(_url(project_id, "/plans?status=published&search=发布"))
    )
    assert [item["id"] for item in items] == [published["id"]]
    assert page["total"] == 1

    items, page = _page(
        client.get(_url(project_id, "/plans?status=published&search=不存在"))
    )
    assert items == [] and page["total"] == 0

    invalid = client.get(_url(project_id, "/plans?status=unknown"))
    assert invalid.status_code == 422
    invalid_body = invalid.json()
    assert invalid_body["error"]["code"] == "VALIDATION_ERROR"
    assert invalid_body["error"]["details"][0]["field"] == "query.status"
    assert "draft" in invalid_body["error"]["details"][0]["message"]

    items, page = _page(client.get(_url(project_id, "/plans?status=approved")))
    assert [item["id"] for item in items] == [approved["id"]]
    assert page["total"] == 1


def test_plan_status_filter_with_pagination_via_api(
    client: TestClient, project_id: str
) -> None:
    for index in range(1, 4):
        _plan_in_status(client, project_id, f"PLAN-D{index}", "draft")
    _plan_in_status(client, project_id, "PLAN-S", "published")

    first_items, first_page = _page(
        client.get(_url(project_id, "/plans?status=draft&limit=2&page=1"))
    )
    assert [item["code"] for item in first_items] == ["PLAN-D1", "PLAN-D2"]
    assert first_page["total"] == 3 and first_page["total_pages"] == 2
    assert first_page["page"] == 1 and first_page["has_more"] is True

    second_items, second_page = _page(
        client.get(_url(project_id, "/plans?status=draft&limit=2&page=2"))
    )
    assert [item["code"] for item in second_items] == ["PLAN-D3"]
    assert second_page["total"] == 3 and second_page["total_pages"] == 2
    assert second_page["page"] == 2 and second_page["has_more"] is False


def test_plan_state_machine(client: TestClient, project_id: str) -> None:
    plan_id = _plan(client, project_id)["id"]
    assert _data(client.post(_url(project_id, f"/plans/{plan_id}/submit"), json={}))[
        "status"
    ] == "pending_review"
    assert _data(
        client.post(
            _url(project_id, f"/plans/{plan_id}/review"),
            json={"result": "approved"},
        )
    )["status"] == "approved"
    assert _data(client.post(_url(project_id, f"/plans/{plan_id}/publish"), json={}))[
        "status"
    ] == "published"
    error = _error(
        client.post(_url(project_id, f"/plans/{plan_id}/submit"), json={}), 422
    )
    assert "不允许" in error
    assert _data(client.post(_url(project_id, f"/plans/{plan_id}/archive"), json={}))[
        "status"
    ] == "archived"


def test_published_plan_cannot_be_edited(client: TestClient, project_id: str) -> None:
    plan_id = _plan(client, project_id)["id"]
    _data(client.post(_url(project_id, f"/plans/{plan_id}/submit"), json={}))
    _data(
        client.post(
            _url(project_id, f"/plans/{plan_id}/review"), json={"result": "approved"}
        )
    )
    _data(client.post(_url(project_id, f"/plans/{plan_id}/publish"), json={}))
    error = _error(
        client.patch(
            _url(project_id, f"/plans/{plan_id}"), json={"name": "不得覆盖"}
        ),
        422,
    )
    assert "不得直接修改" in error


def test_plan_copy_and_version_history(client: TestClient, project_id: str) -> None:
    plan_id = _plan(client, project_id)["id"]
    copied = _data(
        client.post(
            _url(project_id, f"/plans/{plan_id}/copy"),
            json={"code": "PLAN-1-V2", "name": "第二版"},
        ),
        201,
    )
    assert copied["version"] == 2 and copied["predecessor_plan_id"] == plan_id
    versions, _ = _page(client.get(_url(project_id, f"/plans/{plan_id}/versions")))
    assert [item["version"] for item in versions] == [1, 2]


def test_plan_idempotency(client: TestClient, project_id: str) -> None:
    payload = {
        "code": "PLAN-IDEM",
        "name": "幂等计划",
        "plan_type": "monthly",
        "start_date": _iso(0),
        "end_date": _iso(10),
        "compiler": "计划员",
        "idempotency_key": "plan-create-001",
    }
    first = _data(client.post(_url(project_id, "/plans"), json=payload), 201)
    second = _data(client.post(_url(project_id, "/plans"), json=payload), 201)
    assert first["id"] == second["id"]


def test_task_wbs_link_readonly(client: TestClient, project_id: str) -> None:
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-T1")
    task = _task(client, project_id, plan_id, "TASK-1", wbs["id"])
    assert task["wbs_task_code"] == "WBS-T1"
    wbs_after = _data(client.get(f"{BASE}/{project_id}/wbs/{wbs['id']}"))
    assert wbs_after["code"] == "WBS-T1"


def test_cross_project_wbs_rejected(
    client: TestClient, project_id: str, other_project_id: str
) -> None:
    plan_id = _plan(client, project_id)["id"]
    foreign_wbs = _wbs(client, other_project_id, "WBS-FOREIGN")
    error = _error(
        client.post(
            _url(project_id, f"/plans/{plan_id}/tasks"),
            json={
                "code": "TASK-X",
                "wbs_task_id": foreign_wbs["id"],
                "name": "跨项目任务",
                "start_date": _iso(0),
                "end_date": _iso(2),
            },
        ),
        422,
    )
    assert "不属于当前项目" in error


def test_duplicate_wbs_link_rejected(client: TestClient, project_id: str) -> None:
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-DUP")
    _task(client, project_id, plan_id, "TASK-1", wbs["id"])
    error = _error(
        client.post(
            _url(project_id, f"/plans/{plan_id}/tasks"),
            json={
                "code": "TASK-2",
                "wbs_task_id": wbs["id"],
                "name": "重复关联",
                "start_date": _iso(0),
                "end_date": _iso(2),
            },
        ),
        409,
    )
    assert "重复关联" in error


def test_task_date_duration_consistency(client: TestClient, project_id: str) -> None:
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-DATE")
    error = _error(
        client.post(
            _url(project_id, f"/plans/{plan_id}/tasks"),
            json={
                "code": "TASK-DATE",
                "wbs_task_id": wbs["id"],
                "name": "工期不一致",
                "start_date": _iso(0),
                "end_date": _iso(3),
                "duration_days": 2,
            },
        ),
        422,
    )
    assert "工期与计划起止日期不一致" in error


def test_milestone_task_zero_duration(client: TestClient, project_id: str) -> None:
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-MS")
    task = _task(
        client,
        project_id,
        plan_id,
        "TASK-MS",
        wbs["id"],
        start=5,
        end=5,
        is_milestone=True,
    )
    assert task["duration_days"] == 0
    error = _error(
        client.post(
            _url(project_id, f"/plans/{plan_id}/tasks"),
            json={
                "code": "TASK-BAD-MS",
                "wbs_task_id": wbs["id"],
                "name": "错误里程碑",
                "start_date": _iso(5),
                "end_date": _iso(6),
                "is_milestone": True,
            },
        ),
        422,
    )
    assert error == "请求参数校验失败"


def test_task_complete_requires_reason_to_reopen(
    client: TestClient, project_id: str
) -> None:
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-REOPEN")
    task = _task(
        client,
        project_id,
        plan_id,
        "TASK-REOPEN",
        wbs["id"],
        status="completed",
        actual_percent=100,
    )
    error = _error(
        client.patch(
            _url(project_id, f"/plans/{plan_id}/tasks/{task['id']}"),
            json={"status": "in_progress"},
        ),
        422,
    )
    assert "必须填写原因" in error
    reopened = _data(
        client.patch(
            _url(project_id, f"/plans/{plan_id}/tasks/{task['id']}"),
            json={"status": "in_progress", "reason": "现场条件变化"},
        )
    )
    assert reopened["status"] == "in_progress"


def _publish_plan(client: TestClient, project_id: str, plan_id: str) -> None:
    _data(client.post(_url(project_id, f"/plans/{plan_id}/submit"), json={"operator": "测试"}))
    _data(
        client.post(
            _url(project_id, f"/plans/{plan_id}/review"),
            json={"result": "approved", "operator": "测试"},
        )
    )
    _data(client.post(_url(project_id, f"/plans/{plan_id}/publish"), json={"operator": "测试"}))


def _add_relation(
    client: TestClient,
    project_id: str,
    plan_id: str,
    predecessor_id: str,
    successor_id: str,
    relation_type: str = "FS",
    **extra: Any,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "predecessor_id": predecessor_id,
        "successor_id": successor_id,
        "relation_type": relation_type,
        "operator": "计划工程师",
    }
    payload.update(extra)
    return _data(
        client.post(_url(project_id, f"/plans/{plan_id}/relations"), json=payload), 201
    )


def _cpm_row(result: Any, code: str) -> dict[str, Any]:
    return next(item for item in result["tasks"] if item["code"] == code)


# ---------------- CPM 与逻辑关系 ----------------
def test_cpm_fs_relation_with_lag() -> None:
    first = _cpm_task("a", "A", 0, 3)
    second = _cpm_task("b", "B", 0, 2)
    result = _cpm([first, second], [_relation("a", "b", "FS", lag_days=1)])
    rows = {item.code: item for item in result.tasks}
    assert (rows["A"].es, rows["A"].ef, rows["A"].ls, rows["A"].lf) == (0, 2, 0, 2)
    assert (rows["B"].es, rows["B"].ef, rows["B"].ls, rows["B"].lf) == (4, 5, 4, 5)
    assert rows["A"].total_float == rows["B"].total_float == 0
    assert result.total_duration_days == 6
    assert result.critical_paths == [["A", "B"]]


def test_cpm_ss_relation() -> None:
    first = _cpm_task("a", "A", 0, 3)
    second = _cpm_task("b", "B", 0, 2)
    result = _cpm([first, second], [_relation("a", "b", "SS", lag_days=2)])
    rows = {item.code: item for item in result.tasks}
    assert rows["B"].es == 2 and rows["B"].ef == 3
    assert rows["A"].total_float == rows["B"].total_float == 0
    assert result.critical_paths == [["A", "B"]]


def test_cpm_ff_relation() -> None:
    first = _cpm_task("a", "A", 0, 3)
    second = _cpm_task("b", "B", 0, 2)
    result = _cpm([first, second], [_relation("a", "b", "FF", lag_days=1)])
    rows = {item.code: item for item in result.tasks}
    assert rows["B"].es == 2 and rows["B"].ef == 3
    assert rows["A"].total_float == rows["B"].total_float == 0


def test_cpm_sf_relation() -> None:
    first = _cpm_task("a", "A", 0, 3)
    second = _cpm_task("b", "B", 0, 2)
    result = _cpm([first, second], [_relation("a", "b", "SF", lag_days=3)])
    rows = {item.code: item for item in result.tasks}
    assert rows["B"].es == 2 and rows["B"].ef == 3
    assert rows["A"].total_float == rows["B"].total_float == 0


def test_cpm_lead_reduces_relation_offset() -> None:
    first = _cpm_task("a", "A", 0, 3)
    second = _cpm_task("b", "B", 0, 2)
    with_lag = _cpm([first, second], [_relation("a", "b", "FS", lag_days=2)])
    with_lead = _cpm(
        [first, second], [_relation("a", "b", "FS", lag_days=2, lead_days=1)]
    )
    assert _cpm_row(with_lag.model_dump(mode="json"), "B")["es"] == 5
    assert _cpm_row(with_lead.model_dump(mode="json"), "B")["es"] == 4


def test_cpm_rejects_self_dependency_via_api(client: TestClient, project_id: str) -> None:
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-SELF")
    task = _task(client, project_id, plan_id, "TASK-SELF", wbs["id"])
    error = _error(
        client.post(
            _url(project_id, f"/plans/{plan_id}/relations"),
            json={
                "predecessor_id": task["id"],
                "successor_id": task["id"],
                "relation_type": "FS",
            },
        ),
        422,
    )
    assert "不得依赖自身" in error


def test_cpm_rejects_duplicate_relation_via_api(client: TestClient, project_id: str) -> None:
    plan_id = _plan(client, project_id)["id"]
    first = _task(
        client, project_id, plan_id, "TASK-A", _wbs(client, project_id, "WBS-DR-A")["id"]
    )
    second = _task(
        client, project_id, plan_id, "TASK-B", _wbs(client, project_id, "WBS-DR-B")["id"]
    )
    _add_relation(client, project_id, plan_id, first["id"], second["id"], "FS")
    error = _error(
        client.post(
            _url(project_id, f"/plans/{plan_id}/relations"),
            json={
                "predecessor_id": first["id"],
                "successor_id": second["id"],
                "relation_type": "FS",
            },
        ),
        409,
    )
    assert "相同依赖关系已存在" in error


def test_cpm_rejects_cycle_via_api_and_keeps_state(
    client: TestClient, project_id: str
) -> None:
    plan_id = _plan(client, project_id)["id"]
    first = _task(
        client, project_id, plan_id, "TASK-A", _wbs(client, project_id, "WBS-CY-A")["id"]
    )
    second = _task(
        client, project_id, plan_id, "TASK-B", _wbs(client, project_id, "WBS-CY-B")["id"]
    )
    _add_relation(client, project_id, plan_id, first["id"], second["id"], "FS")
    before = _data(client.post(_url(project_id, f"/plans/{plan_id}/cpm/calculate")))
    error = _error(
        client.post(
            _url(project_id, f"/plans/{plan_id}/relations"),
            json={
                "predecessor_id": second["id"],
                "successor_id": first["id"],
                "relation_type": "FS",
            },
        ),
        422,
    )
    assert "循环依赖" in error
    relations, _ = _page(client.get(_url(project_id, f"/plans/{plan_id}/relations")))
    assert len(relations) == 1
    after = _data(client.post(_url(project_id, f"/plans/{plan_id}/cpm/calculate")))
    assert after["input_digest"] == before["input_digest"]


def test_cpm_multiple_critical_paths() -> None:
    tasks = [
        _cpm_task("a", "A", 0, 3),
        _cpm_task("b", "B", 0, 2),
        _cpm_task("c", "C", 0, 3),
        _cpm_task("d", "D", 0, 2),
    ]
    relations = [
        _relation("a", "b", "FS"),
        _relation("c", "d", "FS"),
    ]
    result = _cpm(tasks, relations)
    assert result.critical_paths == [["A", "B"], ["C", "D"]]
    assert set(result.critical_tasks) == {"a", "b", "c", "d"}


def test_cpm_es_ef_ls_lf_and_total_float() -> None:
    tasks = [
        _cpm_task("a", "A", 0, 3),
        _cpm_task("b", "B", 0, 2),
        _cpm_task("c", "C", 0, 1),
    ]
    result = _cpm(tasks, [_relation("a", "b", "FS")]).model_dump(mode="json")
    first = _cpm_row(result, "A")
    second = _cpm_row(result, "B")
    floating = _cpm_row(result, "C")
    assert (first["es"], first["ef"], first["ls"], first["lf"]) == (0, 2, 0, 2)
    assert (second["es"], second["ef"], second["ls"], second["lf"]) == (3, 4, 3, 4)
    assert floating["total_float"] == 4 and floating["lf"] == 4
    assert floating["is_critical"] is False


def test_cpm_free_float_from_loose_relation() -> None:
    tasks = [_cpm_task("a", "A", 0, 2), _cpm_task("b", "B", 5, 2)]
    result = _cpm(tasks, [_relation("a", "b", "FS")]).model_dump(mode="json")
    first = _cpm_row(result, "A")
    assert first["total_float"] == 3
    assert first["free_float"] == 3


def test_cpm_zero_duration_milestone() -> None:
    tasks = [
        _cpm_task("a", "A", 0, 2),
        _cpm_task("m", "M", 2, 0, is_milestone=True),
    ]
    result = _cpm(tasks, [_relation("a", "m", "FS")]).model_dump(mode="json")
    milestone = _cpm_row(result, "M")
    assert milestone["duration_days"] == 0
    assert milestone["es"] == milestone["ef"] == 2
    assert result["critical_paths"] == [["A", "M"]]


def test_cpm_without_dependencies() -> None:
    tasks = [_cpm_task("a", "A", 0, 2), _cpm_task("b", "B", 5, 1)]
    result = _cpm(tasks, []).model_dump(mode="json")
    assert _cpm_row(result, "A")["total_float"] == 4
    assert _cpm_row(result, "B")["total_float"] == 0
    assert result["critical_tasks"] == ["b"]


def test_cpm_rejects_cycle_directly() -> None:
    tasks = [_cpm_task("a", "A", 0, 2), _cpm_task("b", "B", 0, 2)]
    relations = [_relation("a", "b", "FS"), _relation("b", "a", "FS")]
    with pytest.raises(CpmCalculationError, match="循环依赖"):
        _cpm(tasks, relations)


def test_cpm_digest_stable_and_traceable(client: TestClient, project_id: str) -> None:
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-DIGEST")
    task = _task(client, project_id, plan_id, "TASK-A", wbs["id"])
    first = _data(client.post(_url(project_id, f"/plans/{plan_id}/cpm/calculate")))
    second = _data(client.post(_url(project_id, f"/plans/{plan_id}/cpm/calculate")))
    assert len(first["input_digest"]) == 64
    assert first["input_digest"] == second["input_digest"]
    _data(
        client.patch(
            _url(project_id, f"/plans/{plan_id}/tasks/{task['id']}"),
            json={"start_date": _iso(1), "end_date": _iso(3)},
        )
    )
    changed = _data(client.post(_url(project_id, f"/plans/{plan_id}/cpm/calculate")))
    assert changed["input_digest"] != first["input_digest"]


# ---------------- 里程碑、基准与偏差 ----------------
def test_milestone_create_update_complete_and_reopen(
    client: TestClient, project_id: str
) -> None:
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-MS-LIFE")
    task = _task(
        client, project_id, plan_id, "TASK-MS", wbs["id"], start=5, end=5, is_milestone=True
    )
    milestone = _data(
        client.post(
            _url(project_id, f"/plans/{plan_id}/milestones"),
            json={
                "name": "主体结构封顶",
                "task_id": task["id"],
                "planned_date": _iso(5),
                "importance": "critical",
                "operator": "计划员",
            },
        ),
        201,
    )
    assert milestone["code"].startswith("MS-") and milestone["variance_days"] == 0
    updated = _data(
        client.patch(
            _url(project_id, f"/plans/{plan_id}/milestones/{milestone['id']}"),
            json={"name": "主体封顶验收", "importance": "high"},
        )
    )
    assert updated["name"] == "主体封顶验收" and updated["importance"] == "high"
    completed = _data(
        client.post(
            _url(project_id, f"/plans/{plan_id}/milestones/{milestone['id']}/complete"),
            json={"actual_date": _iso(6), "operator": "计划员"},
        )
    )
    assert completed["is_completed"] is True and completed["variance_days"] == 1
    reopened = _data(
        client.post(
            _url(project_id, f"/plans/{plan_id}/milestones/{milestone['id']}/complete"),
            json={
                "result": "reopened",
                "actual_date": _iso(6),
                "reason": "验收资料不全",
                "operator": "计划员",
            },
        )
    )
    assert reopened["is_completed"] is False and reopened["actual_date"] is None


def test_milestone_must_link_milestone_task(client: TestClient, project_id: str) -> None:
    plan_id = _plan(client, project_id)["id"]
    normal = _task(
        client,
        project_id,
        plan_id,
        "TASK-NORMAL",
        _wbs(client, project_id, "WBS-MS-NORMAL")["id"],
        start=5,
        end=6,
    )
    error = _error(
        client.post(
            _url(project_id, f"/plans/{plan_id}/milestones"),
            json={
                "name": "错误关联",
                "task_id": normal["id"],
                "planned_date": _iso(5),
            },
        ),
        422,
    )
    assert "必须关联标记为里程碑的计划任务" in error
    milestone_task = _task(
        client,
        project_id,
        plan_id,
        "TASK-MS-ONLY",
        _wbs(client, project_id, "WBS-MS-ONLY")["id"],
        start=8,
        end=8,
        is_milestone=True,
    )
    error = _error(
        client.post(
            _url(project_id, f"/plans/{plan_id}/milestones"),
            json={
                "name": "日期不一致",
                "task_id": milestone_task["id"],
                "planned_date": _iso(9),
            },
        ),
        422,
    )
    assert "计划日期必须与关联任务日期一致" in error


def test_baseline_snapshot_immutable_and_compare(
    client: TestClient, project_id: str
) -> None:
    plan_id = _plan(client, project_id)["id"]
    task = _task(
        client,
        project_id,
        plan_id,
        "TASK-BASE",
        _wbs(client, project_id, "WBS-BASE")["id"],
    )
    baseline = _data(
        client.post(
            _url(project_id, f"/plans/{plan_id}/baselines"),
            json={"name": "批准基准", "effective_date": _iso(0), "operator": "计划员"},
        ),
        201,
    )
    assert baseline["version"] == 1 and len(baseline["digest"]) == 64
    assert baseline["tasks"][0]["start_date"] == _iso(0)
    _data(
        client.patch(
            _url(project_id, f"/plans/{plan_id}/tasks/{task['id']}"),
            json={"start_date": _iso(2), "end_date": _iso(4)},
        )
    )
    response = client.patch(
        _url(project_id, f"/plans/{plan_id}/baselines/{baseline['id']}"),
        json={"name": "不得修改"},
    )
    assert response.status_code in (404, 405)
    stored, _ = _page(client.get(_url(project_id, f"/plans/{plan_id}/baselines")))
    assert stored[0]["tasks"][0]["start_date"] == _iso(0)
    diff = _data(
        client.get(
            _url(project_id, f"/plans/{plan_id}/baselines/compare"),
            params={"baseline_id": baseline["id"]},
        )
    )
    changed = [item for item in diff["changes"] if item["field"] == "start_date"]
    assert len(changed) == 1 and changed[0]["after"] == _iso(2)


def test_baseline_compare_between_versions(client: TestClient, project_id: str) -> None:
    plan_id = _plan(client, project_id)["id"]
    task = _task(
        client,
        project_id,
        plan_id,
        "TASK-BASE-V",
        _wbs(client, project_id, "WBS-BASE-V")["id"],
    )
    first = _data(
        client.post(
            _url(project_id, f"/plans/{plan_id}/baselines"),
            json={"name": "基准 V1", "effective_date": _iso(0)},
        ),
        201,
    )
    _data(
        client.patch(
            _url(project_id, f"/plans/{plan_id}/tasks/{task['id']}"),
            json={"start_date": _iso(3), "end_date": _iso(5)},
        )
    )
    second = _data(
        client.post(
            _url(project_id, f"/plans/{plan_id}/baselines"),
            json={"name": "基准 V2", "effective_date": _iso(3)},
        ),
        201,
    )
    assert second["version"] == 2 and second["digest"] != first["digest"]
    diff = _data(
        client.get(
            _url(project_id, f"/plans/{plan_id}/baselines/{first['id']}/compare"),
            params={"other_baseline_id": second["id"]},
        )
    )
    assert diff["from_version_name"] == "基准 V1"
    assert diff["to_version_name"] == "基准 V2"
    assert any(item["field"] == "start_date" for item in diff["changes"])


def test_baseline_requires_tasks(client: TestClient, project_id: str) -> None:
    plan_id = _plan(client, project_id)["id"]
    error = _error(
        client.post(
            _url(project_id, f"/plans/{plan_id}/baselines"),
            json={"name": "空计划基准", "effective_date": _iso(0)},
        ),
        422,
    )
    assert "计划任务为空" in error


def test_variance_progress_and_forecast(client: TestClient, project_id: str) -> None:
    plan_id = _plan(client, project_id)["id"]
    delayed = _task(
        client,
        project_id,
        plan_id,
        "TASK-DELAY",
        _wbs(client, project_id, "WBS-VAR-A")["id"],
        actual_start=_iso(0),
        actual_percent=10,
    )
    _task(
        client,
        project_id,
        plan_id,
        "TASK-DONE",
        _wbs(client, project_id, "WBS-VAR-B")["id"],
        actual_percent=100,
    )
    variance = _data(
        client.get(
            _url(project_id, f"/plans/{plan_id}/variance"), params={"as_of": _iso(1)}
        )
    )
    row = next(item for item in variance["tasks"] if item["task_id"] == delayed["id"])
    assert row["planned_percent"] == 50
    assert row["progress_variance"] == -40
    assert row["forecast_end_date"] == _iso(3)
    assert row["finish_variance_days"] == 1
    assert variance["planned_percent"] == 50 and variance["actual_percent"] == 55
    assert variance["progress_variance"] == 5
    assert variance["forecast_finish_date"] == _iso(3)


def test_variance_due_windows_and_critical_delay(
    client: TestClient, project_id: str
) -> None:
    plan_id = _plan(client, project_id)["id"]
    first = _task(
        client,
        project_id,
        plan_id,
        "TASK-CRIT",
        _wbs(client, project_id, "WBS-VW-A")["id"],
        actual_start=_iso(0),
        actual_percent=10,
    )
    second = _task(
        client,
        project_id,
        plan_id,
        "TASK-FOLLOW",
        _wbs(client, project_id, "WBS-VW-B")["id"],
        start=3,
        end=5,
    )
    overdue = _task(
        client,
        project_id,
        plan_id,
        "TASK-OVERDUE",
        _wbs(client, project_id, "WBS-VW-C")["id"],
        start=-10,
        end=-1,
        actual_percent=50,
    )
    _add_relation(client, project_id, plan_id, first["id"], second["id"], "FS")
    variance = _data(
        client.get(
            _url(project_id, f"/plans/{plan_id}/variance"), params={"as_of": _iso(0)}
        )
    )
    assert overdue["id"] in variance["overdue_task_ids"]
    assert first["id"] in variance["due_7_days_task_ids"]
    assert first["id"] in variance["due_30_days_task_ids"]
    assert first["id"] in variance["critical_delay_task_ids"]
    row = next(item for item in variance["tasks"] if item["task_id"] == first["id"])
    assert row["risk_reason"] == "关键任务预测延期"


def test_warnings_trace_to_task_and_milestone(
    client: TestClient, project_id: str
) -> None:
    plan_id = _plan(client, project_id)["id"]
    first = _task(
        client,
        project_id,
        plan_id,
        "TASK-WARN-A",
        _wbs(client, project_id, "WBS-WARN-A")["id"],
        actual_percent=50,
    )
    second = _task(
        client,
        project_id,
        plan_id,
        "TASK-WARN-B",
        _wbs(client, project_id, "WBS-WARN-B")["id"],
        start=3,
        end=5,
        actual_percent=50,
    )
    _add_relation(client, project_id, plan_id, first["id"], second["id"], "FS")
    milestone = _data(
        client.post(
            _url(project_id, f"/plans/{plan_id}/milestones"),
            json={"name": "逾期验收", "planned_date": _iso(5), "importance": "critical"},
        ),
        201,
    )
    warnings = _data(client.get(_url(project_id, "/warnings"), params={"plan_id": plan_id}))
    task_warning = next(
        item for item in warnings if item["target_id"] == first["id"]
    )
    milestone_warning = next(
        item for item in warnings if item["target_id"] == milestone["id"]
    )
    assert task_warning["code"] == "TASK_DELAY"
    assert task_warning["level"] == "critical"
    assert milestone_warning["code"] == "MILESTONE_OVERDUE"
    assert milestone_warning["target_type"] == "milestone"


def test_statistics_counts_and_risk(client: TestClient, project_id: str) -> None:
    plan_id = _plan(client, project_id)["id"]
    _task(
        client,
        project_id,
        plan_id,
        "TASK-STAT-A",
        _wbs(client, project_id, "WBS-STAT-A")["id"],
        actual_percent=100,
        status="completed",
    )
    _task(
        client,
        project_id,
        plan_id,
        "TASK-STAT-B",
        _wbs(client, project_id, "WBS-STAT-B")["id"],
        actual_percent=50,
        status="in_progress",
    )
    milestone = _data(
        client.post(
            _url(project_id, f"/plans/{plan_id}/milestones"),
            json={"name": "统计里程碑", "planned_date": _iso(3)},
        ),
        201,
    )
    _data(
        client.post(
            _url(project_id, f"/plans/{plan_id}/milestones/{milestone['id']}/complete"),
            json={"actual_date": _iso(3)},
        )
    )
    stats = _data(client.get(_url(project_id, "/statistics")))
    assert stats["plan_count"] == 1
    assert stats["task_count"] == 2
    assert stats["completed_task_count"] == 1
    assert stats["in_progress_task_count"] == 1
    assert stats["milestone_total"] == 1 and stats["milestone_completed"] == 1
    assert stats["milestone_completion_rate"] == 100
    assert stats["risk_level"] in {"low", "medium", "high", "critical"}


# ---------------- 变更、隔离与事件 ----------------
def test_change_review_execute_and_impact(client: TestClient, project_id: str) -> None:
    plan_id = _plan(client, project_id)["id"]
    first = _task(
        client,
        project_id,
        plan_id,
        "TASK-CHG-A",
        _wbs(client, project_id, "WBS-CHG-A")["id"],
    )
    second = _task(
        client,
        project_id,
        plan_id,
        "TASK-CHG-B",
        _wbs(client, project_id, "WBS-CHG-B")["id"],
        start=3,
        end=5,
    )
    _add_relation(client, project_id, plan_id, first["id"], second["id"], "FS")
    change = _data(
        client.post(
            _url(project_id, f"/plans/{plan_id}/changes"),
            json={
                "task_id": second["id"],
                "reason": "设计变更导致工期顺延",
                "impact_analysis": "关键线路延长 3 天",
                "new_start_date": _iso(6),
                "new_end_date": _iso(8),
                "new_duration_days": 3,
            },
        ),
        201,
    )
    assert change["status"] == "pending" and change["before_start_date"] == _iso(3)
    _data(
        client.post(
            _url(project_id, f"/plans/{plan_id}/changes/{change['id']}/review"),
            json={"result": "approved", "opinion": "同意", "operator": "审批人"},
        )
    )
    executed = _data(
        client.post(
            _url(project_id, f"/plans/{plan_id}/changes/{change['id']}/execute"),
            json={"operator": "计划员"},
        )
    )
    new_plan = executed["new_plan"]
    assert new_plan["id"] != plan_id and new_plan["version"] == 2
    assert executed["cpm_before"]["digest"] != executed["cpm_after"]["digest"]
    assert executed["total_duration_change_days"] == 3
    tasks, _ = _page(
        client.get(
            _url(project_id, f"/plans/{new_plan['id']}/tasks"), params={"search": "CHG-B"}
        )
    )
    assert tasks[0]["start_date"] == _iso(6) and tasks[0]["end_date"] == _iso(8)
    impact = _data(
        client.get(
            _url(project_id, f"/plans/{plan_id}/changes/{change['id']}/impact")
        )
    )
    assert impact["change"]["status"] == "executed"
    assert impact["after"]["input_digest"] == executed["cpm_after"]["digest"]


def test_change_execute_requires_approval(client: TestClient, project_id: str) -> None:
    plan_id = _plan(client, project_id)["id"]
    task = _task(
        client,
        project_id,
        plan_id,
        "TASK-CHG-REV",
        _wbs(client, project_id, "WBS-CHG-REV")["id"],
    )
    change = _data(
        client.post(
            _url(project_id, f"/plans/{plan_id}/changes"),
            json={"task_id": task["id"], "reason": "等待审批"},
        ),
        201,
    )
    error = _error(
        client.post(
            _url(project_id, f"/plans/{plan_id}/changes/{change['id']}/execute"),
            json={},
        ),
        422,
    )
    assert "审核通过" in error
    _data(
        client.post(
            _url(project_id, f"/plans/{plan_id}/changes/{change['id']}/review"),
            json={"result": "rejected"},
        )
    )
    error = _error(
        client.post(
            _url(project_id, f"/plans/{plan_id}/changes/{change['id']}/execute"),
            json={},
        ),
        422,
    )
    assert "审核通过" in error


def test_plan_code_unique_under_concurrency(client: TestClient) -> None:
    project_id = _new_project(client, "P-SCHEDULE-CONC")
    payload = {
        "code": "PLAN-CONC",
        "name": "并发唯一计划",
        "plan_type": "weekly",
        "start_date": BASE_DATE,
        "end_date": "2026-01-07",
        "compiler": "计划员",
    }

    def create() -> int:
        return client.post(_url(project_id, "/plans"), json=payload).status_code

    with ThreadPoolExecutor(max_workers=8) as pool:
        statuses = list(pool.map(lambda _: create(), range(8)))
    assert statuses.count(201) == 1
    assert statuses.count(409) == 7


def test_project_isolation_for_schedule_resources(
    client: TestClient, project_id: str, other_project_id: str
) -> None:
    plan_id = _plan(client, project_id)["id"]
    task = _task(
        client,
        project_id,
        plan_id,
        "TASK-ISO",
        _wbs(client, project_id, "WBS-ISO")["id"],
    )
    assert client.get(_url(other_project_id, f"/plans/{plan_id}")).status_code == 404
    assert client.get(_url(other_project_id, f"/plans/{plan_id}/tasks")).status_code == 404
    assert (
        client.patch(
            _url(other_project_id, f"/plans/{plan_id}/tasks/{task['id']}"),
            json={"name": "跨项目修改"},
        ).status_code
        == 404
    )
    assert (
        client.post(_url(other_project_id, f"/plans/{plan_id}/cpm/calculate")).status_code
        == 404
    )


def test_task_delete_cascades_relations_and_milestone_link(
    client: TestClient, project_id: str
) -> None:
    plan_id = _plan(client, project_id)["id"]
    milestone_task = _task(
        client,
        project_id,
        plan_id,
        "TASK-MS-CASCADE",
        _wbs(client, project_id, "WBS-CASCADE-A")["id"],
        start=0,
        end=0,
        is_milestone=True,
    )
    successor = _task(
        client,
        project_id,
        plan_id,
        "TASK-CASCADE-B",
        _wbs(client, project_id, "WBS-CASCADE-B")["id"],
        start=1,
        end=3,
    )
    _add_relation(
        client, project_id, plan_id, milestone_task["id"], successor["id"], "FS"
    )
    milestone = _data(
        client.post(
            _url(project_id, f"/plans/{plan_id}/milestones"),
            json={
                "name": "级联里程碑",
                "task_id": milestone_task["id"],
                "planned_date": _iso(0),
            },
        ),
        201,
    )
    client.delete(
        _url(project_id, f"/plans/{plan_id}/tasks/{milestone_task['id']}"),
        params={"reason": "任务取消"},
    )
    relations, _ = _page(client.get(_url(project_id, f"/plans/{plan_id}/relations")))
    milestones, _ = _page(client.get(_url(project_id, f"/plans/{plan_id}/milestones")))
    tasks, _ = _page(client.get(_url(project_id, f"/plans/{plan_id}/tasks")))
    assert relations == []
    assert milestones[0]["id"] == milestone["id"]
    assert milestones[0]["task_id"] is None
    assert [item["id"] for item in tasks] == [successor["id"]]


def test_events_history_and_filters(client: TestClient, project_id: str) -> None:
    plan_id = _plan(client, project_id)["id"]
    _data(client.post(_url(project_id, f"/plans/{plan_id}/submit"), json={}))
    _data(
        client.post(
            _url(project_id, f"/plans/{plan_id}/review"), json={"result": "approved"}
        )
    )
    events, _ = _page(client.get(_url(project_id, "/events")))
    actions = [item["action"] for item in events]
    assert {"create", "submit", "review"}.issubset(set(actions))
    filtered, _ = _page(
        client.get(_url(project_id, "/events"), params={"entity_id": plan_id})
    )
    assert filtered and all(item["entity_id"] == plan_id for item in filtered)
    assert [item["seq"] for item in events] == sorted(item["seq"] for item in events)


def test_task_search_status_and_pagination(client: TestClient, project_id: str) -> None:
    plan_id = _plan(client, project_id)["id"]
    cases = (
        ("TASK-A", "not_started"),
        ("TASK-B", "completed"),
        ("TASK-C", "not_started"),
    )
    for code, status in cases:
        _task(
            client,
            project_id,
            plan_id,
            code,
            _wbs(client, project_id, f"WBS-{code}")["id"],
            status=status,
            actual_percent=100 if status == "completed" else 0,
        )
    found, _ = _page(
        client.get(_url(project_id, f"/plans/{plan_id}/tasks"), params={"search": "task-a"})
    )
    assert len(found) == 1 and found[0]["code"] == "TASK-A"
    done, _ = _page(
        client.get(
            _url(project_id, f"/plans/{plan_id}/tasks"), params={"status": "completed"}
        )
    )
    assert len(done) == 1 and done[0]["code"] == "TASK-B"
    items, page = _page(
        client.get(
            _url(project_id, f"/plans/{plan_id}/tasks"), params={"limit": 1, "page": 2}
        )
    )
    assert len(items) == 1 and page["total"] == 3


def test_overview_and_api_notices(client: TestClient, project_id: str) -> None:
    plan_id = _plan(client, project_id)["id"]
    _task(
        client,
        project_id,
        plan_id,
        "TASK-OVERVIEW",
        _wbs(client, project_id, "WBS-OVERVIEW")["id"],
    )
    overview = _data(client.get(_url(project_id, "/overview")))
    assert overview["project_id"] == project_id
    assert overview["plans"][0]["id"] == plan_id
    assert overview["statistics"]["task_count"] == 1
    assert "InMemory" in overview["notice"]
    stats_response = client.get(_url(project_id, "/statistics"))
    assert stats_response.status_code == 200
    assert "InMemory" in stats_response.json()["notice"]
    events, _ = _page(client.get(_url(project_id, "/events")))
    assert events


def test_published_plan_blocks_task_and_relation_writes(
    client: TestClient, project_id: str
) -> None:
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-LOCK")
    first = _task(client, project_id, plan_id, "TASK-LOCK-A", wbs["id"])
    second_wbs = _data(
        client.post(
            f"{BASE}/{project_id}/wbs",
            json={
                "code": "WBS-LOCK-B",
                "name": "WBS-LOCK-B",
                "planned_start": BASE_DATE,
                "planned_end": "2026-01-10",
            },
        ),
        201,
    )
    second = _task(client, project_id, plan_id, "TASK-LOCK-B", second_wbs["id"])
    _publish_plan(client, project_id, plan_id)
    error = _error(
        client.post(
            _url(project_id, f"/plans/{plan_id}/tasks"),
            json={
                "code": "TASK-LOCK-C",
                "wbs_task_id": wbs["id"],
                "name": "发布后新增",
                "start_date": BASE_DATE,
                "end_date": "2026-01-02",
            },
        ),
        422,
    )
    assert "不得直接修改" in error
    error = _error(
        client.post(
            _url(project_id, f"/plans/{plan_id}/relations"),
            json={
                "predecessor_id": first["id"],
                "successor_id": second["id"],
                "relation_type": "FS",
            },
        ),
        422,
    )
    assert "不得直接修改" in error
    error = _error(
        client.patch(
            _url(project_id, f"/plans/{plan_id}/tasks/{first['id']}"),
            json={"name": "发布后修改"},
        ),
        422,
    )
    assert "不得直接修改" in error


# ---------------- 执行偏差分析（P1-INTEGRATION-031） ----------------
def _deviation(
    client: TestClient,
    project_id: str,
    plan_id: str,
    as_of: int,
) -> dict[str, Any]:
    return dict(
        _data(
            client.get(
                _url(project_id, f"/plans/{plan_id}/execution-deviation"),
                params={"as_of": _iso(as_of)},
            )
        )
    )


def _deviation_row(payload: dict[str, Any], task_id: str) -> dict[str, Any]:
    return next(item for item in payload["tasks"] if item["task_id"] == task_id)


def _publish_plan(client: TestClient, project_id: str, plan_id: str) -> None:
    """发布计划：执行偏差判定只对已发布计划生效，任务需在发布前建好。"""
    _data(client.post(_url(project_id, f"/plans/{plan_id}/submit"), json={}))
    _data(
        client.post(
            _url(project_id, f"/plans/{plan_id}/review"),
            json={"result": "approved"},
        )
    )
    published = _data(client.post(_url(project_id, f"/plans/{plan_id}/publish"), json={}))
    assert published["status"] == "published"


def test_execution_deviation_normal_tasks(client: TestClient, project_id: str) -> None:
    plan_id = _plan(client, project_id)["id"]
    running = _task(
        client,
        project_id,
        plan_id,
        "ED-NORMAL-RUN",
        _wbs(client, project_id, "WBS-ED-A")["id"],
        start=0,
        end=10,
        actual_start=_iso(0),
        actual_percent=50,
        status="in_progress",
    )
    done = _task(
        client,
        project_id,
        plan_id,
        "ED-NORMAL-DONE",
        _wbs(client, project_id, "WBS-ED-B")["id"],
        start=0,
        end=5,
        actual_start=_iso(0),
        actual_end=_iso(5),
        actual_percent=100,
        status="completed",
    )
    _publish_plan(client, project_id, plan_id)
    payload = _deviation(client, project_id, plan_id, 5)
    for task_id in (running["id"], done["id"]):
        row = _deviation_row(payload, task_id)
        assert row["is_lagged"] is False
        assert row["deviation_types"] == []
        assert row["max_lag_days"] is None
    summary = payload["summary"]
    assert summary["task_count"] == 2
    assert summary["normal_task_count"] == 2
    assert summary["lagged_task_count"] == 0
    assert summary["overdue_unfinished_task_count"] == 0
    assert summary["late_completion_task_count"] == 0
    assert summary["as_of"] == _iso(5)
    assert payload["applicable"] is True


def test_execution_deviation_start_delay(client: TestClient, project_id: str) -> None:
    plan_id = _plan(client, project_id)["id"]
    task = _task(
        client,
        project_id,
        plan_id,
        "ED-START-DELAY",
        _wbs(client, project_id, "WBS-ED-C")["id"],
        start=0,
        end=10,
        status="not_started",
    )
    _publish_plan(client, project_id, plan_id)
    payload = _deviation(client, project_id, plan_id, 4)
    row = _deviation_row(payload, task["id"])
    assert "start_delay" in row["deviation_types"]
    assert "overdue_unfinished" not in row["deviation_types"]
    assert row["lag_days_by_type"]["start_delay"] == 4
    assert row["max_lag_days"] == 4
    assert "晚于计划开始日期" in row["basis"][0]
    assert payload["summary"]["start_delay_task_count"] == 1
    assert payload["summary"]["lagged_task_count"] == 1
    assert payload["deviation_counts"]["start_delay"] == 1


def test_execution_deviation_boundary_day_not_overdue(client: TestClient, project_id: str) -> None:
    plan_id = _plan(client, project_id)["id"]
    task = _task(
        client,
        project_id,
        plan_id,
        "ED-BOUNDARY",
        _wbs(client, project_id, "WBS-ED-D")["id"],
        start=0,
        end=10,
        status="not_started",
    )
    _publish_plan(client, project_id, plan_id)
    on_start = _deviation(client, project_id, plan_id, 0)
    assert "start_delay" not in _deviation_row(on_start, task["id"])["deviation_types"]
    on_end = _deviation(client, project_id, plan_id, 10)
    assert "overdue_unfinished" not in _deviation_row(on_end, task["id"])["deviation_types"]
    after_end = _deviation(client, project_id, plan_id, 11)
    row = _deviation_row(after_end, task["id"])
    assert "overdue_unfinished" in row["deviation_types"]
    assert row["lag_days_by_type"]["overdue_unfinished"] == 1


def test_execution_deviation_progress_behind_not_judged_by_100(
    client: TestClient, project_id: str
) -> None:
    plan_id = _plan(client, project_id)["id"]
    on_track = _task(
        client,
        project_id,
        plan_id,
        "ED-ON-TRACK",
        _wbs(client, project_id, "WBS-ED-E")["id"],
        start=0,
        end=10,
        actual_start=_iso(0),
        actual_percent=50,
        status="in_progress",
    )
    behind = _task(
        client,
        project_id,
        plan_id,
        "ED-BEHIND",
        _wbs(client, project_id, "WBS-ED-F")["id"],
        start=0,
        end=10,
        actual_start=_iso(0),
        actual_percent=20,
        status="in_progress",
    )
    _publish_plan(client, project_id, plan_id)
    payload = _deviation(client, project_id, plan_id, 5)
    track_row = _deviation_row(payload, on_track["id"])
    assert track_row["deviation_types"] == []
    assert track_row["planned_percent"] == 50
    assert track_row["progress_variance"] == 0
    behind_row = _deviation_row(payload, behind["id"])
    assert "progress_behind" in behind_row["deviation_types"]
    assert "start_delay" not in behind_row["deviation_types"]
    assert behind_row["progress_variance"] == -30
    assert "低于基准日期计划完成率" in behind_row["basis"][0]
    assert payload["summary"]["progress_behind_task_count"] == 1


def test_execution_deviation_late_completion(client: TestClient, project_id: str) -> None:
    plan_id = _plan(client, project_id)["id"]
    task = _task(
        client,
        project_id,
        plan_id,
        "ED-LATE-DONE",
        _wbs(client, project_id, "WBS-ED-G")["id"],
        start=0,
        end=5,
        actual_start=_iso(0),
        actual_end=_iso(8),
        actual_percent=100,
        status="completed",
    )
    _publish_plan(client, project_id, plan_id)
    payload = _deviation(client, project_id, plan_id, 10)
    row = _deviation_row(payload, task["id"])
    assert "late_completion" in row["deviation_types"]
    assert row["lag_days_by_type"]["late_completion"] == 3
    assert row["max_lag_days"] == 3
    assert payload["summary"]["late_completion_task_count"] == 1
    assert payload["summary"]["overdue_unfinished_task_count"] == 0


def test_execution_deviation_critical_path_delay(client: TestClient, project_id: str) -> None:
    plan_id = _plan(client, project_id)["id"]
    first = _task(
        client,
        project_id,
        plan_id,
        "ED-CRIT-A",
        _wbs(client, project_id, "WBS-ED-H")["id"],
        start=0,
        end=4,
        status="not_started",
    )
    second = _task(
        client,
        project_id,
        plan_id,
        "ED-CRIT-B",
        _wbs(client, project_id, "WBS-ED-I")["id"],
        start=5,
        end=9,
        status="not_started",
    )
    _add_relation(client, project_id, plan_id, first["id"], second["id"], "FS")
    _publish_plan(client, project_id, plan_id)
    _data(client.post(_url(project_id, f"/plans/{plan_id}/cpm/calculate")))
    payload = _deviation(client, project_id, plan_id, 6)
    row = _deviation_row(payload, first["id"])
    assert row["is_critical"] is True
    assert row["is_critical_delay"] is True
    assert "critical_delay" in row["deviation_types"]
    assert "关键线路任务存在滞后事实" in row["basis"]
    assert payload["summary"]["critical_delay_task_count"] >= 1
    assert payload["deviation_counts"]["critical_delay"] >= 1


def test_execution_deviation_multiple_facts_dedup_summary(
    client: TestClient, project_id: str
) -> None:
    plan_id = _plan(client, project_id)["id"]
    task = _task(
        client,
        project_id,
        plan_id,
        "ED-MULTI",
        _wbs(client, project_id, "WBS-ED-J")["id"],
        start=0,
        end=4,
        actual_start=_iso(0),
        actual_percent=10,
        status="in_progress",
    )
    _publish_plan(client, project_id, plan_id)
    payload = _deviation(client, project_id, plan_id, 10)
    row = _deviation_row(payload, task["id"])
    assert {"overdue_unfinished", "progress_behind"} <= set(row["deviation_types"])
    summary = payload["summary"]
    assert summary["task_count"] == 1
    assert summary["lagged_task_count"] == 1
    assert summary["overdue_unfinished_task_count"] == 1
    assert summary["progress_behind_task_count"] == 1
    assert row["max_lag_days"] == 6


def test_execution_deviation_missing_data_reported(client: TestClient, project_id: str) -> None:
    plan_id = _plan(client, project_id)["id"]
    task = _task(
        client,
        project_id,
        plan_id,
        "ED-NO-DATA",
        _wbs(client, project_id, "WBS-ED-K")["id"],
        start=0,
        end=5,
        actual_percent=100,
        status="completed",
    )
    _publish_plan(client, project_id, plan_id)
    payload = _deviation(client, project_id, plan_id, 10)
    row = _deviation_row(payload, task["id"])
    assert row["is_data_insufficient"] is True
    assert any("缺少实际完成日期" in reason for reason in row["data_insufficient_reasons"])
    assert payload["summary"]["data_insufficient_task_count"] == 1


def test_execution_deviation_plan_status_not_applicable(
    client: TestClient, project_id: str
) -> None:
    plan = _plan_in_status(client, project_id, "ED-DRAFT", "draft")
    _task(
        client,
        project_id,
        plan["id"],
        "ED-DRAFT-TASK",
        _wbs(client, project_id, "WBS-ED-L")["id"],
        start=0,
        end=5,
        status="not_started",
    )
    payload = _deviation(client, project_id, plan["id"], 20)
    assert payload["applicable"] is False
    assert payload["plan_status"] == "draft"
    assert payload["not_applicable_reason"]
    assert payload["summary"]["lagged_task_count"] == 0
    assert payload["deviation_counts"]["overdue_unfinished"] == 0


def test_execution_deviation_project_isolation(
    client: TestClient, project_id: str, other_project_id: str
) -> None:
    plan_id = _plan(client, project_id)["id"]
    _task(
        client,
        project_id,
        plan_id,
        "ED-ISO",
        _wbs(client, project_id, "WBS-ED-M")["id"],
        start=0,
        end=5,
        status="not_started",
    )
    response = client.get(
        _url(other_project_id, f"/plans/{plan_id}/execution-deviation"),
        params={"as_of": _iso(10)},
    )
    assert response.status_code == 404
    other_plan_id = _plan(client, other_project_id, "PLAN-ISO")["id"]
    other_payload = _deviation(client, other_project_id, other_plan_id, 10)
    assert other_payload["project_id"] == other_project_id
    assert other_payload["tasks"] == []


def test_execution_deviation_read_only(client: TestClient, project_id: str) -> None:
    plan_id = _plan(client, project_id)["id"]
    task = _task(
        client,
        project_id,
        plan_id,
        "ED-READONLY",
        _wbs(client, project_id, "WBS-ED-N")["id"],
        start=0,
        end=5,
        actual_start=_iso(0),
        actual_percent=20,
        status="in_progress",
    )
    _publish_plan(client, project_id, plan_id)
    before = _data(client.get(_url(project_id, f"/plans/{plan_id}/tasks")))
    events_before = _data(client.get(_url(project_id, "/events")))
    payload = _deviation(client, project_id, plan_id, 10)
    assert payload["tasks"]
    after = _data(client.get(_url(project_id, f"/plans/{plan_id}/tasks")))
    events_after = _data(client.get(_url(project_id, "/events")))
    assert before == after
    assert len(events_before) == len(events_after)
    assert _deviation_row(payload, task["id"])["actual_percent"] == 20


def test_execution_deviation_blocked_with_actual_start(client: TestClient, project_id: str) -> None:
    """受阻任务已有实际开始日期，视为已开始，不得产生开始滞后。"""
    plan_id = _plan(client, project_id)["id"]
    task = _task(
        client,
        project_id,
        plan_id,
        "ED-BLOCKED-STARTED",
        _wbs(client, project_id, "WBS-ED-F1")["id"],
        start=0,
        end=10,
        actual_start=_iso(1),
        status="blocked",
    )
    _publish_plan(client, project_id, plan_id)
    payload = _deviation(client, project_id, plan_id, 4)
    row = _deviation_row(payload, task["id"])
    assert "start_delay" not in row["deviation_types"]
    assert row["status"] == "blocked"
    assert payload["summary"]["start_delay_task_count"] == 0
    assert payload["deviation_counts"]["start_delay"] == 0


def test_execution_deviation_blocked_without_actual_start(
    client: TestClient, project_id: str
) -> None:
    """受阻且无实际开始日期时无法确认开始状态，只披露数据不足原因。"""
    plan_id = _plan(client, project_id)["id"]
    task = _task(
        client,
        project_id,
        plan_id,
        "ED-BLOCKED-UNKNOWN",
        _wbs(client, project_id, "WBS-ED-F2")["id"],
        start=0,
        end=10,
        status="blocked",
    )
    _publish_plan(client, project_id, plan_id)
    payload = _deviation(client, project_id, plan_id, 4)
    row = _deviation_row(payload, task["id"])
    assert "start_delay" not in row["deviation_types"]
    assert row["is_data_insufficient"] is True
    assert any("受阻" in reason for reason in row["data_insufficient_reasons"])
    assert payload["summary"]["start_delay_task_count"] == 0
    assert payload["summary"]["data_insufficient_task_count"] == 1


def test_execution_deviation_not_started_without_actual_start(
    client: TestClient, project_id: str
) -> None:
    """明确未开始且无实际开始日期，超过计划开始日期仍判定开始滞后。"""
    plan_id = _plan(client, project_id)["id"]
    task = _task(
        client,
        project_id,
        plan_id,
        "ED-NOT-STARTED",
        _wbs(client, project_id, "WBS-ED-F3")["id"],
        start=0,
        end=10,
        status="not_started",
    )
    _publish_plan(client, project_id, plan_id)
    payload = _deviation(client, project_id, plan_id, 4)
    row = _deviation_row(payload, task["id"])
    assert "start_delay" in row["deviation_types"]
    assert row["lag_days_by_type"]["start_delay"] == 4
    assert row["is_data_insufficient"] is False
    assert payload["summary"]["start_delay_task_count"] == 1


def test_execution_deviation_in_progress_with_actual_start(
    client: TestClient, project_id: str
) -> None:
    """进行中且已有实际开始日期，保持原判定行为：不产生开始滞后。"""
    plan_id = _plan(client, project_id)["id"]
    task = _task(
        client,
        project_id,
        plan_id,
        "ED-IN-PROGRESS",
        _wbs(client, project_id, "WBS-ED-F4")["id"],
        start=0,
        end=10,
        actual_start=_iso(0),
        actual_percent=50,
        status="in_progress",
    )
    _publish_plan(client, project_id, plan_id)
    payload = _deviation(client, project_id, plan_id, 5)
    row = _deviation_row(payload, task["id"])
    assert "start_delay" not in row["deviation_types"]
    assert "overdue_unfinished" not in row["deviation_types"]
    assert row["is_data_insufficient"] is False


def test_execution_deviation_as_of_valid(client: TestClient, project_id: str) -> None:
    plan_id = _plan(client, project_id)["id"]
    _publish_plan(client, project_id, plan_id)
    payload = _deviation(client, project_id, plan_id, 3)
    assert payload["as_of"] == _iso(3)
    assert payload["summary"]["as_of"] == _iso(3)


def test_execution_deviation_as_of_invalid_format(client: TestClient, project_id: str) -> None:
    plan_id = _plan(client, project_id)["id"]
    _publish_plan(client, project_id, plan_id)
    response = client.get(
        _url(project_id, f"/plans/{plan_id}/execution-deviation"),
        params={"as_of": "not-a-date"},
    )
    assert response.status_code == 422


def test_execution_deviation_as_of_nonexistent_date(client: TestClient, project_id: str) -> None:
    plan_id = _plan(client, project_id)["id"]
    _publish_plan(client, project_id, plan_id)
    response = client.get(
        _url(project_id, f"/plans/{plan_id}/execution-deviation"),
        params={"as_of": "2026-02-30"},
    )
    assert response.status_code == 422


def test_execution_deviation_as_of_omitted(client: TestClient, project_id: str) -> None:
    plan_id = _plan(client, project_id)["id"]
    _publish_plan(client, project_id, plan_id)
    payload = _data(client.get(_url(project_id, f"/plans/{plan_id}/execution-deviation")))
    assert payload["as_of"]
    assert payload["summary"]["as_of"] == payload["as_of"]


SITE_LOG_BASE = "/api/v1/site-logs"


def _site_log(client: TestClient, project_id: str, title: str, log_date: str) -> dict[str, Any]:
    return dict(
        _data(
            client.post(
                f"{SITE_LOG_BASE}/{project_id}/logs",
                json={
                    "log_date": log_date,
                    "weather": "多云",
                    "construction_location": "A区二层",
                    "construction_team": "模板一班",
                    "title": title,
                    "overview": f"{title} 现场记录",
                },
            ),
            201,
        )
    )


def _link_site_log(client: TestClient, project_id: str, log_id: str, task_ids: list[str]) -> None:
    _data(
        client.post(
            f"{SITE_LOG_BASE}/{project_id}/logs/{log_id}/wbs-tasks",
            json={"task_ids": task_ids},
        )
    )


def _evidence(client: TestClient, project_id: str, plan_id: str, task_id: str) -> Any:
    return client.get(_url(project_id, f"/plans/{plan_id}/tasks/{task_id}/execution-evidence"))


def test_execution_evidence_with_logs(client: TestClient, project_id: str) -> None:
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-EV-A")
    task = _task(
        client, project_id, plan_id, "EV-A", wbs["id"], start=0, end=10, status="not_started"
    )
    log = _site_log(client, project_id, "EV-A 施工日志", "2026-01-03")
    _link_site_log(client, project_id, log["id"], [wbs["id"]])
    payload = _data(_evidence(client, project_id, plan_id, task["id"]))
    assert payload["project_id"] == project_id
    assert payload["plan_id"] == plan_id
    assert payload["task_id"] == task["id"]
    assert payload["task_code"] == "EV-A"
    assert payload["wbs_task_id"] == wbs["id"]
    assert payload["wbs_task_code"] == "WBS-EV-A"
    assert payload["log_count"] == 1
    assert payload["has_logs"] is True
    assert payload["logs"][0]["log_id"] == log["id"]
    assert payload["logs"][0]["log_no"] == log["log_no"]
    assert payload["logs"][0]["log_date"] == "2026-01-03"
    assert payload["logs"][0]["title"] == "EV-A 施工日志"
    assert payload["logs"][0]["overview"] == "EV-A 施工日志 现场记录"
    assert payload["logs"][0]["recorder"]
    assert "不代表任务已开工或已完成" in payload["traceability"]


def test_execution_evidence_multiple_logs(client: TestClient, project_id: str) -> None:
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-EV-B")
    task = _task(client, project_id, plan_id, "EV-B", wbs["id"], start=0, end=10)
    first = _site_log(client, project_id, "EV-B 日志一", "2026-01-02")
    second = _site_log(client, project_id, "EV-B 日志二", "2026-01-05")
    _link_site_log(client, project_id, first["id"], [wbs["id"]])
    _link_site_log(client, project_id, second["id"], [wbs["id"]])
    payload = _data(_evidence(client, project_id, plan_id, task["id"]))
    assert payload["log_count"] == 2
    assert [item["log_date"] for item in payload["logs"]] == ["2026-01-05", "2026-01-02"]
    assert payload["task_status"] == "not_started"


def test_execution_evidence_without_logs(client: TestClient, project_id: str) -> None:
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-EV-C")
    task = _task(client, project_id, plan_id, "EV-C", wbs["id"], start=0, end=10)
    payload = _data(_evidence(client, project_id, plan_id, task["id"]))
    assert payload["log_count"] == 0
    assert payload["has_logs"] is False
    assert payload["logs"] == []
    assert "未找到关联 WBS 任务" in payload["traceability"]


def test_execution_evidence_wbs_isolation(client: TestClient, project_id: str) -> None:
    plan_id = _plan(client, project_id)["id"]
    wbs_a = _wbs(client, project_id, "WBS-EV-D1")
    wbs_b = _wbs(client, project_id, "WBS-EV-D2")
    task_a = _task(client, project_id, plan_id, "EV-D1", wbs_a["id"], start=0, end=10)
    task_b = _task(client, project_id, plan_id, "EV-D2", wbs_b["id"], start=0, end=10)
    log_b = _site_log(client, project_id, "EV-D2 专属日志", "2026-01-04")
    _link_site_log(client, project_id, log_b["id"], [wbs_b["id"]])
    payload_a = _data(_evidence(client, project_id, plan_id, task_a["id"]))
    payload_b = _data(_evidence(client, project_id, plan_id, task_b["id"]))
    assert payload_a["log_count"] == 0
    assert payload_b["log_count"] == 1
    assert payload_b["logs"][0]["title"] == "EV-D2 专属日志"


def test_execution_evidence_project_isolation(
    client: TestClient, project_id: str, other_project_id: str
) -> None:
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-EV-E")
    task = _task(client, project_id, plan_id, "EV-E", wbs["id"], start=0, end=10)
    other_wbs = _wbs(client, other_project_id, "WBS-EV-E")
    other_log = _site_log(client, other_project_id, "其他项目日志", "2026-01-06")
    _link_site_log(client, other_project_id, other_log["id"], [other_wbs["id"]])
    payload = _data(_evidence(client, project_id, plan_id, task["id"]))
    assert payload["log_count"] == 0
    cross = _evidence(client, other_project_id, plan_id, task["id"])
    assert cross.status_code == 404


def test_execution_evidence_plan_not_found(client: TestClient, project_id: str) -> None:
    wbs = _wbs(client, project_id, "WBS-EV-F")
    response = _evidence(client, project_id, "missing-plan", wbs["id"])
    assert response.status_code == 404


def test_execution_evidence_task_not_found(client: TestClient, project_id: str) -> None:
    plan_id = _plan(client, project_id)["id"]
    response = _evidence(client, project_id, plan_id, "missing-task")
    assert response.status_code == 404


def test_execution_evidence_read_only(client: TestClient, project_id: str) -> None:
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-EV-G")
    task = _task(
        client,
        project_id,
        plan_id,
        "EV-G",
        wbs["id"],
        start=0,
        end=10,
        actual_start=_iso(0),
        actual_percent=40,
        status="in_progress",
    )
    log = _site_log(client, project_id, "EV-G 日志", "2026-01-02")
    _link_site_log(client, project_id, log["id"], [wbs["id"]])
    tasks_before = _data(client.get(_url(project_id, f"/plans/{plan_id}/tasks")))
    logs_before = _data(client.get(f"{SITE_LOG_BASE}/{project_id}/logs"))
    events_before = _data(client.get(_url(project_id, "/events")))
    payload = _data(_evidence(client, project_id, plan_id, task["id"]))
    tasks_after = _data(client.get(_url(project_id, f"/plans/{plan_id}/tasks")))
    logs_after = _data(client.get(f"{SITE_LOG_BASE}/{project_id}/logs"))
    events_after = _data(client.get(_url(project_id, "/events")))
    assert payload["task_status"] == "in_progress"
    assert tasks_before == tasks_after
    assert logs_before == logs_after
    assert len(events_before) == len(events_after)


def _progress(client: TestClient, project_id: str, wbs_task_id: str, **payload: Any) -> Any:
    return _data(
        client.post(f"{BASE}/{project_id}/wbs/{wbs_task_id}/progress", json=payload)
    )


def _change_record(client: TestClient, project_id: str, code: str) -> str:
    return str(
        _data(
            client.post(
                f"{BASE}/{project_id}/changes",
                json={
                    "code": code,
                    "title": "结构变更",
                    "change_type": "technical",
                    "proposed_on": "2026-02-01",
                    "reason": "现场条件变化",
                },
            ),
            201,
        )["id"]
    )


def _visit_record(client: TestClient, project_id: str, code: str) -> str:
    return str(
        _data(
            client.post(
                f"{BASE}/{project_id}/changes/visits",
                json={
                    "code": code,
                    "event_date": "2026-02-05",
                    "event_location": "C区",
                    "event_type": "site_condition",
                    "event_description": "现场签证事件",
                    "responsible_party": "施工二队",
                },
            ),
            201,
        )["id"]
    )


def test_execution_evidence_progress_history(client: TestClient, project_id: str) -> None:
    """一个 WBS 任务多条进度历史：倒序、完成率、状态、实际日期与填报说明。"""
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-PH-A")
    task = _task(client, project_id, plan_id, "PH-A", wbs["id"], start=0, end=10)
    _progress(
        client,
        project_id,
        wbs["id"],
        actual_percent=30,
        actual_start=_iso(1),
        note="首次填报",
    )
    _progress(client, project_id, wbs["id"], actual_percent=60, actual_end=_iso(6), note="二次填报")
    payload = _data(_evidence(client, project_id, plan_id, task["id"]))
    records = payload["progress_records"]
    assert payload["progress_record_count"] == 2
    assert [item["after_percent"] for item in records] == [60, 30]
    assert [item["note"] for item in records] == ["二次填报", "首次填报"]
    assert records[1]["before_percent"] == 0
    assert records[0]["before_percent"] == 30
    assert records[0]["before_status"] == records[1]["after_status"]
    assert records[0]["after_status"]
    assert records[1]["after_status"] in {"not_started", "in_progress", "completed", "blocked"}
    assert records[1]["before_actual_start"] is None
    assert records[1]["after_actual_start"] == _iso(1)
    assert records[0]["before_actual_end"] is None
    assert records[0]["after_actual_end"] == _iso(6)
    assert records[0]["wbs_task_id"] == wbs["id"]
    assert records[0]["wbs_task_code"] == "WBS-PH-A"
    assert "仅作填报追溯" in payload["progress_traceability"]
    assert payload["task_status"] == "not_started"


def test_execution_evidence_progress_evidence_links(
    client: TestClient, project_id: str
) -> None:
    """进度历史保留本次填报关联的施工日志、工程变更与现场签证证据。"""
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-PH-B")
    task = _task(client, project_id, plan_id, "PH-B", wbs["id"], start=0, end=10)
    log = _site_log(client, project_id, "PH-B 证据日志", "2026-01-03")
    change_id = _change_record(client, project_id, "BG-PH-001")
    visit_id = _visit_record(client, project_id, "QZ-PH-001")
    _progress(
        client,
        project_id,
        wbs["id"],
        actual_percent=40,
        site_log_ids=[log["id"]],
        change_record_ids=[change_id],
        visit_record_ids=[visit_id],
    )
    payload = _data(_evidence(client, project_id, plan_id, task["id"]))
    record = payload["progress_records"][0]
    assert [item["id"] for item in record["site_logs"]] == [log["id"]]
    assert record["site_logs"][0]["log_no"] == log["log_no"]
    assert [item["id"] for item in record["change_records"]] == [change_id]
    assert record["change_records"][0]["title"] == "结构变更"
    assert [item["id"] for item in record["visit_records"]] == [visit_id]
    assert record["visit_records"][0]["event_description"] == "现场签证事件"


def test_execution_evidence_progress_empty(client: TestClient, project_id: str) -> None:
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-PH-C")
    task = _task(client, project_id, plan_id, "PH-C", wbs["id"], start=0, end=10)
    payload = _data(_evidence(client, project_id, plan_id, task["id"]))
    assert payload["progress_record_count"] == 0
    assert payload["progress_records"] == []
    assert "暂无进度填报历史" in payload["progress_traceability"]


def test_execution_evidence_progress_wbs_isolation(client: TestClient, project_id: str) -> None:
    plan_id = _plan(client, project_id)["id"]
    wbs_a = _wbs(client, project_id, "WBS-PH-D1")
    wbs_b = _wbs(client, project_id, "WBS-PH-D2")
    task_a = _task(client, project_id, plan_id, "PH-D1", wbs_a["id"], start=0, end=10)
    task_b = _task(client, project_id, plan_id, "PH-D2", wbs_b["id"], start=0, end=10)
    _progress(client, project_id, wbs_b["id"], actual_percent=50, note="B 任务填报")
    payload_a = _data(_evidence(client, project_id, plan_id, task_a["id"]))
    payload_b = _data(_evidence(client, project_id, plan_id, task_b["id"]))
    assert payload_a["progress_record_count"] == 0
    assert payload_b["progress_record_count"] == 1
    assert payload_b["progress_records"][0]["note"] == "B 任务填报"


def test_execution_evidence_progress_project_isolation(
    client: TestClient, project_id: str, other_project_id: str
) -> None:
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-PH-E")
    task = _task(client, project_id, plan_id, "PH-E", wbs["id"], start=0, end=10)
    other_wbs = _wbs(client, other_project_id, "WBS-PH-E")
    _progress(client, other_project_id, other_wbs["id"], actual_percent=70, note="其他项目填报")
    payload = _data(_evidence(client, project_id, plan_id, task["id"]))
    assert payload["progress_record_count"] == 0
    assert _evidence(client, other_project_id, plan_id, task["id"]).status_code == 404


def test_execution_evidence_progress_plan_not_found(client: TestClient, project_id: str) -> None:
    wbs = _wbs(client, project_id, "WBS-PH-F")
    assert _evidence(client, project_id, "missing-plan", wbs["id"]).status_code == 404


def test_execution_evidence_progress_task_not_found(client: TestClient, project_id: str) -> None:
    plan_id = _plan(client, project_id)["id"]
    assert _evidence(client, project_id, plan_id, "missing-task").status_code == 404


def test_execution_evidence_progress_read_only(client: TestClient, project_id: str) -> None:
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-PH-G")
    task = _task(client, project_id, plan_id, "PH-G", wbs["id"], start=0, end=10)
    _progress(client, project_id, wbs["id"], actual_percent=40)
    wbs_before = _data(client.get(f"{BASE}/{project_id}/wbs/{wbs['id']}"))
    history_before = _data(client.get(f"{BASE}/{project_id}/progress/history"))
    tasks_before = _data(client.get(_url(project_id, f"/plans/{plan_id}/tasks")))
    events_before = _data(client.get(_url(project_id, "/events")))
    payload = _data(_evidence(client, project_id, plan_id, task["id"]))
    assert payload["progress_record_count"] == 1
    assert _data(client.get(f"{BASE}/{project_id}/wbs/{wbs['id']}")) == wbs_before
    assert _data(client.get(f"{BASE}/{project_id}/progress/history")) == history_before
    assert _data(client.get(_url(project_id, f"/plans/{plan_id}/tasks"))) == tasks_before
    assert len(_data(client.get(_url(project_id, "/events")))) == len(events_before)
    assert _deviation_row(_deviation(client, project_id, plan_id, 5), task["id"])[
        "actual_percent"
    ] == 0


def test_execution_evidence_progress_lookup_failure_not_faked(project_id: str) -> None:
    """WBS 历史查询异常时向上抛出，不返回伪造历史，也不伪装成无历史。"""
    from app.modules.schedule import (
        InMemoryScheduleRepository,
        SchedulePlanInput,
        ScheduleTaskInput,
    )
    from app.modules.wbs import WbsTask

    def _broken_history(project: str, task_id: str) -> Any:
        raise RuntimeError("WBS 历史不可用")

    wbs_task = WbsTask(
        id="wbs-x",
        project_id=project_id,
        code="X",
        name="异常 WBS",
        level=1,
        order_index=0,
        status="in_progress",
        owner="项目经理",
        planned_percent=0,
        actual_percent=0,
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
        updated_at=datetime(2026, 1, 1, tzinfo=UTC),
    )
    repo = InMemoryScheduleRepository(
        wbs_lookup=lambda project, task_id: wbs_task,
        wbs_history_lookup=_broken_history,
    )
    plan = repo.create_plan(
        project_id,
        SchedulePlanInput.model_validate(
            {
                "code": "PLAN-FAIL",
                "name": "异常计划",
                "plan_type": "level1",
                "start_date": _iso(0),
                "end_date": _iso(10),
                "compiler": "计划工程师",
            }
        ),
    )
    task = repo.add_task(
        project_id,
        plan.id,
        ScheduleTaskInput.model_validate(
            {
                "code": "PH-H",
                "wbs_task_id": "wbs-x",
                "name": "异常任务",
                "start_date": _iso(0),
                "end_date": _iso(10),
            }
        ),
    )
    with pytest.raises(RuntimeError):
        repo.execution_evidence(project_id, plan.id, task.id)


def _linked_progress(
    client: TestClient, project_id: str, wbs_id: str, code: str, **payload: Any
) -> tuple[str, str, str]:
    """创建三类证据并按原始 ID 关联到一次进度填报，返回 (log_id, change_id, visit_id)。"""
    log = _site_log(client, project_id, f"{code} 证据日志", "2026-01-03")
    change_id = _change_record(client, project_id, f"BG-{code}")
    visit_id = _visit_record(client, project_id, f"QZ-{code}")
    _progress(
        client,
        project_id,
        wbs_id,
        actual_percent=40,
        site_log_ids=[log["id"]],
        change_record_ids=[change_id],
        visit_record_ids=[visit_id],
        **payload,
    )
    return str(log["id"]), change_id, visit_id


def test_execution_evidence_progress_source_ids(client: TestClient, project_id: str) -> None:
    """三类原始关联 ID 与原始顺序完整传递至 API，并与 brief 一一对应。"""
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-F1-A")
    task = _task(client, project_id, plan_id, "F1-A", wbs["id"], start=0, end=10)
    log_a = _site_log(client, project_id, "F1-A 日志一", "2026-01-02")
    log_b = _site_log(client, project_id, "F1-A 日志二", "2026-01-03")
    change_id = _change_record(client, project_id, "BG-F1-1")
    visit_id = _visit_record(client, project_id, "QZ-F1-1")
    _progress(
        client,
        project_id,
        wbs["id"],
        actual_percent=40,
        site_log_ids=[log_b["id"], log_a["id"]],
        change_record_ids=[change_id],
        visit_record_ids=[visit_id],
    )
    payload = _data(_evidence(client, project_id, plan_id, task["id"]))
    record = payload["progress_records"][0]
    assert record["site_log_ids"] == [log_b["id"], log_a["id"]]
    assert record["change_record_ids"] == [change_id]
    assert record["visit_record_ids"] == [visit_id]
    assert {item["id"] for item in record["site_logs"]} == {log_a["id"], log_b["id"]}
    assert [item["id"] for item in record["change_records"]] == [change_id]
    assert [item["id"] for item in record["visit_records"]] == [visit_id]


def test_execution_evidence_progress_source_ids_survive_deletion(
    client: TestClient, project_id: str
) -> None:
    """关联业务记录已不可查询时，原始关联 ID 仍完整保留，brief 为空也不丢 ID。"""
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-F1-B")
    task = _task(client, project_id, plan_id, "F1-B", wbs["id"], start=0, end=10)
    log_id, change_id, visit_id = _linked_progress(client, project_id, wbs["id"], "F1B")
    # 删除关联工程变更后，WBS 历史中的原始 ID 仍须保留
    assert _data(client.delete(f"{BASE}/{project_id}/changes/{change_id}")) == {"deleted": True}
    payload = _data(_evidence(client, project_id, plan_id, task["id"]))
    record = payload["progress_records"][0]
    assert record["site_log_ids"] == [log_id]
    assert record["change_record_ids"] == [change_id]
    assert record["visit_record_ids"] == [visit_id]
    assert [item["id"] for item in record["site_logs"]] == [log_id]
    assert [item["id"] for item in record["visit_records"]] == [visit_id]


def test_execution_evidence_progress_ids_wbs_isolation(client: TestClient, project_id: str) -> None:
    """其他 WBS 任务的历史关联 ID 不得串入当前任务。"""
    plan_id = _plan(client, project_id)["id"]
    wbs_a = _wbs(client, project_id, "WBS-F1-C1")
    wbs_b = _wbs(client, project_id, "WBS-F1-C2")
    task_a = _task(client, project_id, plan_id, "F1-C1", wbs_a["id"], start=0, end=10)
    _linked_progress(client, project_id, wbs_b["id"], "F1C2")
    payload = _data(_evidence(client, project_id, plan_id, task_a["id"]))
    assert payload["progress_records"] == []
    assert payload["progress_record_count"] == 0


def test_execution_evidence_progress_ids_project_isolation(
    client: TestClient, project_id: str, other_project_id: str
) -> None:
    """其他项目的历史关联 ID 不得串入当前项目。"""
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-F1-D")
    task = _task(client, project_id, plan_id, "F1-D", wbs["id"], start=0, end=10)
    other_wbs = _wbs(client, other_project_id, "WBS-F1-D")
    _linked_progress(client, other_project_id, other_wbs["id"], "F1D")
    payload = _data(_evidence(client, project_id, plan_id, task["id"]))
    assert payload["progress_records"] == []


def test_execution_evidence_progress_ids_read_only(client: TestClient, project_id: str) -> None:
    """带原始关联 ID 的查询仍然只读：WBS 历史、计划任务与事件均不变。"""
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-F1-E")
    task = _task(client, project_id, plan_id, "F1-E", wbs["id"], start=0, end=10)
    _linked_progress(client, project_id, wbs["id"], "F1E")
    history_before = _data(client.get(f"{BASE}/{project_id}/progress/history"))
    tasks_before = _data(client.get(_url(project_id, f"/plans/{plan_id}/tasks")))
    events_before = _data(client.get(_url(project_id, "/events")))
    payload = _data(_evidence(client, project_id, plan_id, task["id"]))
    assert payload["progress_records"][0]["site_log_ids"]
    assert _data(client.get(f"{BASE}/{project_id}/progress/history")) == history_before
    assert _data(client.get(_url(project_id, f"/plans/{plan_id}/tasks"))) == tasks_before
    assert len(_data(client.get(_url(project_id, "/events")))) == len(events_before)


# ---------------------------------------------------------------------------
# P1-INTEGRATION-034：工程试验检测证据联动
# ---------------------------------------------------------------------------

TESTING_BASE = "/api/v1/testing"


def _testing_plan(
    client: TestClient, project_id: str, plan_no: str, wbs_task_id: str | None
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "plan_no": plan_no,
        "test_category": "混凝土",
        "test_item": "抗压强度",
        "material_name": "C30 混凝土",
        "component": "二层柱",
        "location": "A区二层",
        "planned_sample_date": "2026-01-06",
        "planned_submit_date": "2026-01-07",
    }
    if wbs_task_id is not None:
        body["wbs_task_id"] = wbs_task_id
    return dict(_data(client.post(f"{TESTING_BASE}/{project_id}/plans", json=body), 201))


def _testing_sample(
    client: TestClient,
    project_id: str,
    sample_no: str,
    plan_id: str | None,
    status: str | None = None,
    site_log_id: str | None = None,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "sample_no": sample_no,
        "sample_date": "2026-01-06",
        "sample_name": "C30 混凝土试块",
        "specification": "150mm",
        "batch_no": "B-001",
        "sample_quantity": "3",
        "unit": "组",
    }
    if plan_id is not None:
        body["plan_id"] = plan_id
    if site_log_id is not None:
        body["site_log_id"] = site_log_id
    sample = dict(_data(client.post(f"{TESTING_BASE}/{project_id}/samples", json=body), 201))
    if status:
        _data(
            client.post(
                f"{TESTING_BASE}/{project_id}/samples/{sample['id']}/advance",
                params={"target": status},
                json={"comment": "状态推进"},
            )
        )
    return sample


def _testing_order(
    client: TestClient,
    project_id: str,
    order_no: str,
    sample_ids: list[str],
    status: str | None = None,
) -> dict[str, Any]:
    order = dict(
        _data(
            client.post(
                f"{TESTING_BASE}/{project_id}/orders",
                json={
                    "order_no": order_no,
                    "agency_name": "第三方检测中心",
                    "order_date": "2026-01-07",
                    "items": [{"sample_id": sample_id} for sample_id in sample_ids],
                    "test_items": "抗压强度",
                },
            ),
            201,
        )
    )
    if status:
        _data(
            client.post(
                f"{TESTING_BASE}/{project_id}/orders/{order['id']}/advance",
                params={"target": status},
                json={"comment": "状态推进"},
            )
        )
    return order


def _testing_report(
    client: TestClient,
    project_id: str,
    report_no: str,
    sample_id: str,
    order_id: str,
    conclusion: str = "pass",
    review_status: str = "pending",
) -> dict[str, Any]:
    return dict(
        _data(
            client.post(
                f"{TESTING_BASE}/{project_id}/reports",
                json={
                    "report_no": report_no,
                    "order_id": order_id,
                    "sample_id": sample_id,
                    "agency_name": "第三方检测中心",
                    "report_date": "2026-01-10",
                    "test_item": "抗压强度",
                    "parameters": [
                        {
                            "parameter": "28d 抗压强度",
                            "result_value": "38.25",
                            "unit": "MPa",
                            "conclusion": conclusion,
                        }
                    ],
                    "conclusion": conclusion,
                    "review_status": review_status,
                    "remark": "第三方检测原始记录",
                },
            ),
            201,
        )
    )


def _testing_snapshot(client: TestClient, project_id: str) -> dict[str, Any]:
    return {
        name: _data(client.get(f"{TESTING_BASE}/{project_id}/{name}"))["items"]
        for name in ("plans", "samples", "orders", "reports")
    }


def test_execution_evidence_testing_chain(client: TestClient, project_id: str) -> None:
    """检测计划 → 取样 → 委托 → 报告按显式字段串联，报告参数保留 Decimal 原值。"""
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-TST-A")
    task = _task(client, project_id, plan_id, "TST-A", wbs["id"], start=0, end=10)
    testing_plan = _testing_plan(client, project_id, "TP-034-A", wbs["id"])
    site_log = _site_log(client, project_id, "TST-A 取样日志", "2026-01-06")
    sample = _testing_sample(
        client, project_id, "S-034-A", testing_plan["id"], site_log_id=site_log["id"]
    )
    order = _testing_order(client, project_id, "ORD-034-A", [sample["id"]])
    report = _testing_report(client, project_id, "RPT-034-A", sample["id"], order["id"])

    payload = _data(_evidence(client, project_id, plan_id, task["id"]))
    assert payload["testing_plan_count"] == 1
    assert payload["testing_sample_count"] == 1
    assert payload["testing_order_count"] == 1
    assert payload["testing_report_count"] == 1
    plan_row = payload["testing_plans"][0]
    assert plan_row["plan_id"] == testing_plan["id"]
    assert plan_row["plan_no"] == "TP-034-A"
    assert plan_row["test_category"] == "混凝土"
    assert plan_row["test_item"] == "抗压强度"
    assert plan_row["material_name"] == "C30 混凝土"
    assert plan_row["component"] == "二层柱"
    assert plan_row["location"] == "A区二层"
    assert plan_row["planned_sample_date"] == "2026-01-06"
    assert plan_row["planned_submit_date"] == "2026-01-07"
    assert plan_row["status"] == "active"
    sample_row = plan_row["samples"][0]
    assert sample_row["sample_id"] == sample["id"]
    assert sample_row["plan_id"] == testing_plan["id"]
    assert sample_row["sample_date"] == "2026-01-06"
    assert sample_row["sample_name"] == "C30 混凝土试块"
    assert sample_row["specification"] == "150mm"
    assert sample_row["batch_no"] == "B-001"
    assert sample_row["sample_quantity"] == "3.00"
    assert sample_row["unit"] == "组"
    assert sample_row["site_log_id"] == site_log["id"]
    order_row = sample_row["orders"][0]
    assert order_row["order_id"] == order["id"]
    assert order_row["agency_name"] == "第三方检测中心"
    assert order_row["order_date"] == "2026-01-07"
    assert order_row["sample_ids"] == [sample["id"]]
    report_row = order_row["reports"][0]
    assert report_row["report_id"] == report["id"]
    assert report_row["sample_id"] == sample["id"]
    assert report_row["order_id"] == order["id"]
    assert report_row["report_date"] == "2026-01-10"
    assert report_row["test_item"] == "抗压强度"
    assert report_row["conclusion"] == "pass"
    assert report_row["review_status"] == "pending"
    assert report_row["parameters"][0]["result_value"] == "38.250"
    assert "不等同于项目正式验收结论" in payload["testing_traceability"]


def test_execution_evidence_testing_multiple_plans_samples_reports(
    client: TestClient, project_id: str
) -> None:
    """一个 WBS 任务多个检测计划；一个计划多取样；一个样品多委托多报告完整表达。"""
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-TST-B")
    task = _task(client, project_id, plan_id, "TST-B", wbs["id"], start=0, end=10)
    plan_b1 = _testing_plan(client, project_id, "TP-034-B1", wbs["id"])
    _testing_plan(client, project_id, "TP-034-B2", wbs["id"])
    sample_1 = _testing_sample(client, project_id, "S-034-B1", plan_b1["id"])
    sample_2 = _testing_sample(client, project_id, "S-034-B2", plan_b1["id"])
    order_1 = _testing_order(client, project_id, "ORD-034-B1", [sample_1["id"]])
    order_2 = _testing_order(client, project_id, "ORD-034-B2", [sample_1["id"]])
    report_1 = _testing_report(
        client, project_id, "RPT-034-B1", sample_1["id"], order_1["id"], conclusion="pass"
    )
    report_2 = _testing_report(
        client, project_id, "RPT-034-B2", sample_1["id"], order_2["id"], conclusion="fail"
    )

    payload = _data(_evidence(client, project_id, plan_id, task["id"]))
    assert payload["testing_plan_count"] == 2
    assert payload["testing_sample_count"] == 2
    assert payload["testing_order_count"] == 2
    assert payload["testing_report_count"] == 2
    assert [row["plan_no"] for row in payload["testing_plans"]] == ["TP-034-B1", "TP-034-B2"]
    first_plan = payload["testing_plans"][0]
    assert {row["sample_id"] for row in first_plan["samples"]} == {sample_1["id"], sample_2["id"]}
    sample_row = next(
        row for row in first_plan["samples"] if row["sample_id"] == sample_1["id"]
    )
    assert [row["order_id"] for row in sample_row["orders"]] == [order_1["id"], order_2["id"]]
    assert {row["report_id"] for row in sample_row["reports"]} == {
        report_1["id"],
        report_2["id"],
    }
    by_order = {row["order_id"]: row for row in sample_row["orders"]}
    assert [row["report_id"] for row in by_order[order_1["id"]]["reports"]] == [report_1["id"]]
    assert [row["report_id"] for row in by_order[order_2["id"]]["reports"]] == [report_2["id"]]
    assert payload["testing_plans"][1]["samples"] == []


def test_execution_evidence_testing_conclusions_and_review_status(
    client: TestClient, project_id: str
) -> None:
    """pass/fail/undetermined 原始结论与待审核状态如实保留，不转成质量结论。"""
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-TST-C")
    task = _task(client, project_id, plan_id, "TST-C", wbs["id"], start=0, end=10)
    testing_plan = _testing_plan(client, project_id, "TP-034-C", wbs["id"])
    sample = _testing_sample(client, project_id, "S-034-C", testing_plan["id"])
    order = _testing_order(client, project_id, "ORD-034-C", [sample["id"]])
    _testing_report(client, project_id, "RPT-034-C1", sample["id"], order["id"], "pass")
    _testing_report(client, project_id, "RPT-034-C2", sample["id"], order["id"], "fail")
    _testing_report(client, project_id, "RPT-034-C3", sample["id"], order["id"], "undetermined")

    payload = _data(_evidence(client, project_id, plan_id, task["id"]))
    reports = payload["testing_plans"][0]["samples"][0]["reports"]
    assert [row["conclusion"] for row in reports] == ["pass", "fail", "undetermined"]
    assert {row["review_status"] for row in reports} == {"pending"}
    assert payload["task_status"] == "not_started"
    assert "不等同于项目正式验收结论" in payload["testing_traceability"]
    assert "自动改变任务进度" in payload["testing_traceability"]


def test_execution_evidence_testing_cancelled_and_returned(
    client: TestClient, project_id: str
) -> None:
    """已取消计划、已退回取样、已取消委托按真实状态展示。"""
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-TST-D")
    task = _task(client, project_id, plan_id, "TST-D", wbs["id"], start=0, end=10)
    cancelled_plan = _testing_plan(client, project_id, "TP-034-D1", wbs["id"])
    _data(
        client.post(
            f"{TESTING_BASE}/{project_id}/plans/{cancelled_plan['id']}/cancel",
            json={"comment": "计划取消"},
        )
    )
    returned_sample = _testing_sample(client, project_id, "S-034-D2", cancelled_plan["id"])
    _testing_sample(
        client, project_id, "S-034-D1", cancelled_plan["id"], status="cancelled"
    )
    cancelled_order = _testing_order(
        client, project_id, "ORD-034-D1", [returned_sample["id"]], status="cancelled"
    )

    payload = _data(_evidence(client, project_id, plan_id, task["id"]))
    plan_row = payload["testing_plans"][0]
    assert plan_row["plan_id"] == cancelled_plan["id"]
    assert plan_row["status"] == "cancelled"
    statuses = {row["sample_no"]: row["status"] for row in plan_row["samples"]}
    assert statuses["S-034-D1"] == "cancelled"
    assert statuses["S-034-D2"] == "draft"
    sample_row = next(
        row for row in plan_row["samples"] if row["sample_id"] == returned_sample["id"]
    )
    assert [row["order_id"] for row in sample_row["orders"]] == [cancelled_order["id"]]
    assert sample_row["orders"][0]["status"] == "cancelled"


def test_execution_evidence_testing_returned_sample_status(
    client: TestClient, project_id: str
) -> None:
    """取样退回状态如实展示。"""
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-TST-E")
    task = _task(client, project_id, plan_id, "TST-E", wbs["id"], start=0, end=10)
    testing_plan = _testing_plan(client, project_id, "TP-034-E", wbs["id"])
    sample = _testing_sample(client, project_id, "S-034-E", testing_plan["id"])
    for target in ("sampled", "submitted", "returned"):
        _data(
            client.post(
                f"{TESTING_BASE}/{project_id}/samples/{sample['id']}/advance",
                params={"target": target},
                json={"comment": f"推进至 {target}"},
            )
        )
    payload = _data(_evidence(client, project_id, plan_id, task["id"]))
    assert payload["testing_plans"][0]["samples"][0]["status"] == "returned"


def test_execution_evidence_testing_requires_explicit_wbs_link(
    client: TestClient, project_id: str
) -> None:
    """未关联 WBS 的检测计划不按名称或材料推测归属。"""
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-TST-F")
    task = _task(client, project_id, plan_id, "TST-F", wbs["id"], start=0, end=10)
    unlinked = _testing_plan(client, project_id, "TP-034-F", None)
    sample = _testing_sample(client, project_id, "S-034-F", unlinked["id"])
    order = _testing_order(client, project_id, "ORD-034-F", [sample["id"]])
    _testing_report(client, project_id, "RPT-034-F", sample["id"], order["id"])

    payload = _data(_evidence(client, project_id, plan_id, task["id"]))
    assert payload["testing_plan_count"] == 0
    assert payload["testing_plans"] == []
    assert "未找到关联 WBS 任务" in payload["testing_traceability"]


def test_execution_evidence_testing_wbs_isolation(client: TestClient, project_id: str) -> None:
    """其他 WBS 任务的检测计划不混入当前任务。"""
    plan_id = _plan(client, project_id)["id"]
    wbs_a = _wbs(client, project_id, "WBS-TST-G1")
    wbs_b = _wbs(client, project_id, "WBS-TST-G2")
    task_a = _task(client, project_id, plan_id, "TST-G1", wbs_a["id"], start=0, end=10)
    task_b = _task(client, project_id, plan_id, "TST-G2", wbs_b["id"], start=0, end=10)
    plan_b = _testing_plan(client, project_id, "TP-034-G2", wbs_b["id"])
    _testing_sample(client, project_id, "S-034-G2", plan_b["id"])

    payload_a = _data(_evidence(client, project_id, plan_id, task_a["id"]))
    payload_b = _data(_evidence(client, project_id, plan_id, task_b["id"]))
    assert payload_a["testing_plan_count"] == 0
    assert payload_b["testing_plan_count"] == 1
    assert payload_b["testing_plans"][0]["plan_id"] == plan_b["id"]


def test_execution_evidence_testing_project_isolation(
    client: TestClient, project_id: str, other_project_id: str
) -> None:
    """其他项目的检测记录不混入当前项目。"""
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-TST-H")
    task = _task(client, project_id, plan_id, "TST-H", wbs["id"], start=0, end=10)
    other_wbs = _wbs(client, other_project_id, "WBS-TST-H")
    other_plan = _testing_plan(client, other_project_id, "TP-034-H", other_wbs["id"])
    _testing_sample(client, other_project_id, "S-034-H", other_plan["id"])

    payload = _data(_evidence(client, project_id, plan_id, task["id"]))
    assert payload["testing_plan_count"] == 0
    assert payload["testing_plans"] == []


def test_execution_evidence_testing_read_only(client: TestClient, project_id: str) -> None:
    """查询前后检测计划、取样、委托、报告与计划任务进度、WBS 历史均不变。"""
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-TST-I")
    task = _task(client, project_id, plan_id, "TST-I", wbs["id"], start=0, end=10)
    testing_plan = _testing_plan(client, project_id, "TP-034-I", wbs["id"])
    sample = _testing_sample(client, project_id, "S-034-I", testing_plan["id"])
    order = _testing_order(client, project_id, "ORD-034-I", [sample["id"]])
    _testing_report(client, project_id, "RPT-034-I", sample["id"], order["id"])
    _progress(client, project_id, wbs["id"], actual_percent=40, note="已推进")

    testing_before = _testing_snapshot(client, project_id)
    history_before = _data(client.get(f"{BASE}/{project_id}/progress/history"))
    tasks_before = _data(client.get(_url(project_id, f"/plans/{plan_id}/tasks")))
    events_before = _data(client.get(_url(project_id, "/events")))
    payload = _data(_evidence(client, project_id, plan_id, task["id"]))
    assert payload["testing_plan_count"] == 1
    assert _testing_snapshot(client, project_id) == testing_before
    assert _data(client.get(f"{BASE}/{project_id}/progress/history")) == history_before
    assert _data(client.get(_url(project_id, f"/plans/{plan_id}/tasks"))) == tasks_before
    assert len(_data(client.get(_url(project_id, "/events")))) == len(events_before)


def _testing_repo(project_id: str, **lookups: Any) -> Any:
    from app.modules.schedule import (
        InMemoryScheduleRepository,
        SchedulePlanInput,
        ScheduleTaskInput,
    )
    from app.modules.wbs import WbsTask

    wbs_task = WbsTask(
        id="wbs-034-x",
        project_id=project_id,
        code="WBS-034-X",
        name="试验检测异常 WBS",
        level=1,
        order_index=0,
        status="in_progress",
        owner="项目经理",
        planned_percent=0,
        actual_percent=0,
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
        updated_at=datetime(2026, 1, 1, tzinfo=UTC),
    )
    repo = InMemoryScheduleRepository(
        wbs_lookup=lambda project, task_id: wbs_task, **lookups
    )
    plan = repo.create_plan(
        project_id,
        SchedulePlanInput.model_validate(
            {
                "code": "PLAN-034-X",
                "name": "试验检测异常计划",
                "plan_type": "level1",
                "start_date": _iso(0),
                "end_date": _iso(10),
                "compiler": "计划工程师",
            }
        ),
    )
    task = repo.add_task(
        project_id,
        plan.id,
        ScheduleTaskInput.model_validate(
            {
                "code": "T-034-X",
                "name": "试验检测异常任务",
                "wbs_task_id": wbs_task.id,
                "start_date": _iso(0),
                "end_date": _iso(5),
            }
        ),
    )
    return repo, plan.id, task.id


def test_execution_evidence_testing_lookup_failure_not_faked(project_id: str) -> None:
    """试验检测查询异常时向上抛出，不返回伪造空数据，也不伪装成没有检测记录。"""

    def _broken_testing(project: str, wbs_task_id: str) -> Any:
        raise RuntimeError("试验检测仓储不可用")

    repo, plan_id, task_id = _testing_repo(project_id, testing_lookup=_broken_testing)
    with pytest.raises(RuntimeError, match="试验检测仓储不可用"):
        repo.execution_evidence(project_id, plan_id, task_id)


def test_execution_evidence_testing_capability_missing(project_id: str) -> None:
    """查询能力未接入时明确说明，不伪装成“没有检测记录”。"""
    repo, plan_id, task_id = _testing_repo(project_id)
    evidence = repo.execution_evidence(project_id, plan_id, task_id)
    assert evidence.testing_plan_count == 0
    assert evidence.testing_plans == []
    assert "查询能力未接入" in evidence.testing_traceability


# ---------------------------------------------------------------------------
# P1-INTEGRATION-035：材料实际消耗证据联动
# ---------------------------------------------------------------------------

from tests.test_material_cost_fix01 import (  # noqa: E402
    _allocate_cost,
    _allocate_issue,
    _curl,
    _issue,
    _link_usage,
    _setup_source,
)
from tests.test_material_cost_fix01 import _data as _mc_data  # noqa: E402
from tests.test_material_cost_fix01 import _log as _mc_log  # noqa: E402
from tests.test_material_cost_fix01 import _materials as _mc_materials  # noqa: E402
from tests.test_material_cost_fix01 import _usage as _mc_usage  # noqa: E402
from tests.test_material_cost_fix01 import _wbs as _mc_wbs  # noqa: E402


def _schedule_task_for(
    client: TestClient, project_id: str, plan_id: str, code: str, wbs_task_id: str
) -> dict[str, Any]:
    return _task(client, project_id, plan_id, code, wbs_task_id, start=0, end=10)


def _material_chain(
    client: TestClient,
    project_id: str,
    *,
    usage_quantity: str = "5",
    unit_price: str = "100",
    with_procurement: bool = True,
) -> dict[str, Any]:
    """建立 采购→入库→来源分配→出库→日志物料使用→使用关联→成本归集 完整链路。"""
    materials = _mc_materials(client, project_id)
    source = _setup_source(
        client,
        project_id,
        materials,
        quantity=usage_quantity,
        unit_price=unit_price,
        with_procurement=with_procurement,
    )
    issue = _issue(
        client, project_id, materials["warehouse_id"], materials["material_id"], usage_quantity
    )
    allocation = _allocate_issue(
        client,
        project_id,
        outbound_movement_id=issue["movement"]["id"],
        inbound_movement_id=source["inbound"]["id"],
        quantity=usage_quantity,
    )
    wbs = _mc_wbs(client, project_id)
    log_id = _mc_log(client, project_id, wbs["id"], "2026-03-10")
    usage_id = _mc_usage(
        client,
        project_id,
        log_id,
        material_id=materials["material_id"],
        quantity=usage_quantity,
        wbs_task_id=wbs["id"],
    )
    _link_usage(
        client,
        project_id,
        site_log_id=log_id,
        usage_record_id=usage_id,
        movement_id=issue["movement"]["id"],
    )
    record = _mc_data(
        _allocate_cost(
            client,
            project_id,
            site_log_id=log_id,
            usage_record_id=usage_id,
            movement_id=issue["movement"]["id"],
            allocation_id=allocation["id"],
        ),
        201,
    )["record"]
    return {
        "materials": materials,
        "source": source,
        "issue": issue,
        "allocation": allocation,
        "wbs": wbs,
        "log_id": log_id,
        "usage_id": usage_id,
        "record": record,
    }


def _material_evidence(client: TestClient, project_id: str, plan_id: str, task_id: str) -> Any:
    return _data(_evidence(client, project_id, plan_id, task_id))


def test_execution_evidence_material_allocation_chain(
    client: TestClient, project_id: str
) -> None:
    """当前 WBS 任务可查询材料归集记录，链路字段完整且来自真实模型。"""
    plan_id = _plan(client, project_id)["id"]
    ctx = _material_chain(client, project_id)
    task = _schedule_task_for(client, project_id, plan_id, "MAT-A", ctx["wbs"]["id"])
    payload = _material_evidence(client, project_id, plan_id, task["id"])
    assert payload["material_site_log_count"] == 1
    assert payload["material_usage_count"] == 1
    assert payload["material_movement_count"] == 1
    assert payload["material_allocation_count"] == 1
    assert payload["material_reversal_count"] == 0
    row = payload["material_allocations"][0]
    record = ctx["record"]
    assert row["record_id"] == record["id"]
    assert row["site_log_id"] == ctx["log_id"]
    assert row["log_no"] == record["log_no"]
    assert row["log_date"] == record["log_date"]
    assert row["usage_record_id"] == ctx["usage_id"]
    assert row["movement_id"] == ctx["issue"]["movement"]["id"]
    assert row["movement_document_code"] == record["movement_document_code"]
    assert row["allocation_id"] == ctx["allocation"]["id"]
    assert row["material_id"] == ctx["materials"]["material_id"]
    assert row["material_name"] == record["material_name"]
    assert row["wbs_task_id"] == ctx["wbs"]["id"]
    assert row["inbound_movement_id"] == ctx["source"]["inbound"]["id"]
    assert row["quantity"] == record["quantity"]
    assert row["unit_price"] == record["unit_price"]
    assert row["tax_rate"] == record["tax_rate"]
    assert row["amount"] == record["amount"]
    assert row["price_source"] == record["price_source"]
    assert row["order_id"] == record["order_id"]
    assert row["order_line_id"] == record["order_line_id"]
    assert row["receipt_id"] == record["receipt_id"]
    assert row["procurement_receipt_id"] == record["procurement_receipt_id"]
    assert row["reversed_quantity"] == "0"
    assert row["remaining_quantity"] == row["quantity"]
    log_row = payload["material_logs"][0]
    assert log_row["site_log_id"] == ctx["log_id"]
    usage_row = log_row["usages"][0]
    assert usage_row["usage_record_id"] == ctx["usage_id"]
    assert usage_row["used_quantity"] == "5.00"
    movement_row = usage_row["movements"][0]
    assert movement_row["movement_id"] == ctx["issue"]["movement"]["id"]
    assert movement_row["traceable"] is True
    assert movement_row["sources"][0]["allocation_id"] == ctx["allocation"]["id"]
    assert movement_row["sources"][0]["inbound_movement_id"] == ctx["source"]["inbound"]["id"]
    assert movement_row["sources"][0]["order_id"] == record["order_id"]


def test_execution_evidence_material_wbs_isolation(client: TestClient, project_id: str) -> None:
    """其他 WBS 任务的归集记录不混入当前任务。"""
    plan_id = _plan(client, project_id)["id"]
    ctx = _material_chain(client, project_id)
    other_wbs = _mc_wbs(client, project_id)
    task_other = _schedule_task_for(client, project_id, plan_id, "MAT-B2", other_wbs["id"])
    task_own = _schedule_task_for(client, project_id, plan_id, "MAT-B1", ctx["wbs"]["id"])
    payload_other = _material_evidence(client, project_id, plan_id, task_other["id"])
    payload_own = _material_evidence(client, project_id, plan_id, task_own["id"])
    assert payload_other["material_allocation_count"] == 0
    assert payload_other["material_allocations"] == []
    assert payload_own["material_allocation_count"] >= 1


def test_execution_evidence_material_project_isolation(
    client: TestClient, project_id: str, other_project_id: str
) -> None:
    """其他项目的材料归集记录不混入当前项目。"""
    plan_id = _plan(client, project_id)["id"]
    other_ctx = _material_chain(client, other_project_id)
    own_wbs = _mc_wbs(client, project_id)
    task = _schedule_task_for(client, project_id, plan_id, "MAT-C", own_wbs["id"])
    payload = _material_evidence(client, project_id, plan_id, task["id"])
    assert payload["material_allocation_count"] == 0
    assert payload["material_logs"] == []
    assert payload["material_allocated_quantity"] == "0"
    assert other_ctx["record"]["wbs_task_id"] != own_wbs["id"]


def test_execution_evidence_material_multi_usages_same_log(
    client: TestClient, project_id: str
) -> None:
    """同一施工日志多条材料使用记录完整展示。"""
    plan_id = _plan(client, project_id)["id"]
    ctx = _material_chain(client, project_id)
    log_detail = _data(
        client.put(
            f"/api/v1/site-logs/{project_id}/logs/{ctx['log_id']}/material-records",
            json=[
                {
                    "material_id": ctx["materials"]["material_id"],
                    "material_name": "钢筋",
                    "specification": "HRB400",
                    "used_quantity": "5",
                    "unit": "吨",
                    "usage_location": "A区",
                    "wbs_task_id": ctx["wbs"]["id"],
                },
                {
                    "material_id": ctx["materials"]["material_id"],
                    "material_name": "钢板",
                    "specification": "Q235",
                    "used_quantity": "2",
                    "unit": "吨",
                    "usage_location": "A区",
                    "wbs_task_id": ctx["wbs"]["id"],
                },
            ],
        )
    )
    assert len(log_detail["material_records"]) == 2
    task = _schedule_task_for(client, project_id, plan_id, "MAT-D", ctx["wbs"]["id"])
    payload = _material_evidence(client, project_id, plan_id, task["id"])
    assert payload["material_site_log_count"] == 1
    assert payload["material_usage_count"] == 2
    names = {row["material_name"] for row in payload["material_logs"][0]["usages"]}
    assert names == {"钢筋", "钢板"}


def test_execution_evidence_material_multi_movements(client: TestClient, project_id: str) -> None:
    """同一使用记录关联多条出库流水逐条保留。"""
    plan_id = _plan(client, project_id)["id"]
    materials = _mc_materials(client, project_id)
    src_a = _setup_source(client, project_id, materials, quantity="5", unit_price="100")
    src_b = _setup_source(client, project_id, materials, quantity="3", unit_price="200")
    issue_a = _issue(client, project_id, materials["warehouse_id"], materials["material_id"], "5")
    issue_b = _issue(client, project_id, materials["warehouse_id"], materials["material_id"], "3")
    for issue, src, qty in ((issue_a, src_a, "5"), (issue_b, src_b, "3")):
        _allocate_issue(
            client,
            project_id,
            outbound_movement_id=issue["movement"]["id"],
            inbound_movement_id=src["inbound"]["id"],
            quantity=qty,
        )
    wbs = _mc_wbs(client, project_id)
    log_id = _mc_log(client, project_id, wbs["id"], "2026-03-11")
    usage_id = _mc_usage(
        client,
        project_id,
        log_id,
        material_id=materials["material_id"],
        quantity="8",
        wbs_task_id=wbs["id"],
    )
    for movement in (issue_a["movement"]["id"], issue_b["movement"]["id"]):
        _link_usage(
            client,
            project_id,
            site_log_id=log_id,
            usage_record_id=usage_id,
            movement_id=movement,
        )
    task = _schedule_task_for(client, project_id, plan_id, "MAT-E", wbs["id"])
    payload = _material_evidence(client, project_id, plan_id, task["id"])
    usage_row = payload["material_logs"][0]["usages"][0]
    assert len(usage_row["movements"]) == 2
    assert {row["movement_id"] for row in usage_row["movements"]} == {
        issue_a["movement"]["id"],
        issue_b["movement"]["id"],
    }
    assert payload["material_movement_count"] == 2


def test_execution_evidence_material_multi_sources(client: TestClient, project_id: str) -> None:
    """同一出库流水多条来源分配时逐条保留，不合并为单一采购来源。"""
    plan_id = _plan(client, project_id)["id"]
    materials = _mc_materials(client, project_id)
    src_a = _setup_source(client, project_id, materials, quantity="3", unit_price="100")
    src_b = _setup_source(client, project_id, materials, quantity="2", unit_price="300")
    issue = _issue(client, project_id, materials["warehouse_id"], materials["material_id"], "5")
    for src, qty in ((src_a, "3"), (src_b, "2")):
        _allocate_issue(
            client,
            project_id,
            outbound_movement_id=issue["movement"]["id"],
            inbound_movement_id=src["inbound"]["id"],
            quantity=qty,
        )
    wbs = _mc_wbs(client, project_id)
    log_id = _mc_log(client, project_id, wbs["id"], "2026-03-12")
    usage_id = _mc_usage(
        client,
        project_id,
        log_id,
        material_id=materials["material_id"],
        quantity="5",
        wbs_task_id=wbs["id"],
    )
    _link_usage(
        client,
        project_id,
        site_log_id=log_id,
        usage_record_id=usage_id,
        movement_id=issue["movement"]["id"],
    )
    task = _schedule_task_for(client, project_id, plan_id, "MAT-F", wbs["id"])
    payload = _material_evidence(client, project_id, plan_id, task["id"])
    movement_row = payload["material_logs"][0]["usages"][0]["movements"][0]
    assert len(movement_row["sources"]) == 2
    inbound_ids = {row["inbound_movement_id"] for row in movement_row["sources"]}
    assert inbound_ids == {src_a["inbound"]["id"], src_b["inbound"]["id"]}
    order_ids = {row["order_id"] for row in movement_row["sources"]}
    assert len(order_ids) == 2
    assert all(row["traceable"] for row in movement_row["sources"])


def test_execution_evidence_material_multiple_procurement_sources(
    client: TestClient, project_id: str
) -> None:
    """多个采购来源的完整追溯：不同订单、不同单价分别保留。"""
    plan_id = _plan(client, project_id)["id"]
    materials = _mc_materials(client, project_id)
    src_a = _setup_source(client, project_id, materials, quantity="2", unit_price="100")
    src_b = _setup_source(client, project_id, materials, quantity="2", unit_price="400")
    assert src_a["order"]["id"] != src_b["order"]["id"]
    issue = _issue(client, project_id, materials["warehouse_id"], materials["material_id"], "4")
    for src in (src_a, src_b):
        _allocate_issue(
            client,
            project_id,
            outbound_movement_id=issue["movement"]["id"],
            inbound_movement_id=src["inbound"]["id"],
            quantity="2",
        )
    wbs = _mc_wbs(client, project_id)
    log_id = _mc_log(client, project_id, wbs["id"], "2026-03-13")
    usage_id = _mc_usage(
        client,
        project_id,
        log_id,
        material_id=materials["material_id"],
        quantity="4",
        wbs_task_id=wbs["id"],
    )
    _link_usage(
        client,
        project_id,
        site_log_id=log_id,
        usage_record_id=usage_id,
        movement_id=issue["movement"]["id"],
    )
    task = _schedule_task_for(client, project_id, plan_id, "MAT-G", wbs["id"])
    payload = _material_evidence(client, project_id, plan_id, task["id"])
    sources = payload["material_logs"][0]["usages"][0]["movements"][0]["sources"]
    by_inbound = {row["inbound_movement_id"]: row for row in sources}
    assert by_inbound[src_a["inbound"]["id"]]["order_id"] == src_a["order"]["id"]
    assert by_inbound[src_b["inbound"]["id"]]["order_id"] == src_b["order"]["id"]
    assert by_inbound[src_a["inbound"]["id"]]["allocated_quantity"] == "2.000"


def test_execution_evidence_material_unpriced_not_zero(
    client: TestClient, project_id: str
) -> None:
    """采购来源缺失时来源不可追溯，归集金额不显示为 0 元，不得按目录价推算。"""
    plan_id = _plan(client, project_id)["id"]
    materials = _mc_materials(client, project_id)
    src = _setup_source(
        client, project_id, materials, quantity="5", unit_price="100", with_procurement=False
    )
    issue = _issue(client, project_id, materials["warehouse_id"], materials["material_id"], "5")
    allocation = _allocate_issue(
        client,
        project_id,
        outbound_movement_id=issue["movement"]["id"],
        inbound_movement_id=src["inbound"]["id"],
        quantity="5",
    )
    wbs = _mc_wbs(client, project_id)
    log_id = _mc_log(client, project_id, wbs["id"], "2026-03-14")
    usage_id = _mc_usage(
        client,
        project_id,
        log_id,
        material_id=materials["material_id"],
        quantity="5",
        wbs_task_id=wbs["id"],
    )
    _link_usage(
        client,
        project_id,
        site_log_id=log_id,
        usage_record_id=usage_id,
        movement_id=issue["movement"]["id"],
    )
    response = _allocate_cost(
        client,
        project_id,
        site_log_id=log_id,
        usage_record_id=usage_id,
        movement_id=issue["movement"]["id"],
        allocation_id=allocation["id"],
    )
    assert response.status_code in (400, 409, 422), response.text
    task = _schedule_task_for(client, project_id, plan_id, "MAT-H", wbs["id"])
    payload = _material_evidence(client, project_id, plan_id, task["id"])
    assert payload["material_allocation_count"] == 0
    movement_row = payload["material_logs"][0]["usages"][0]["movements"][0]
    source_row = movement_row["sources"][0]
    assert source_row["inbound_movement_id"] == src["inbound"]["id"]
    assert source_row["order_id"] == ""
    assert source_row["order_code"] == ""
    assert payload["material_allocated_quantity"] == "0"


def test_execution_evidence_material_partial_reversal(
    client: TestClient, project_id: str
) -> None:
    """部分冲正：原归集保留，剩余有效数量与金额按正数冲减计算。"""
    plan_id = _plan(client, project_id)["id"]
    ctx = _material_chain(client, project_id, usage_quantity="5")
    record = ctx["record"]
    reversal = _data(
        client.post(
            _curl(project_id, "/reversals"),
            json={
                "original_allocation_id": record["id"],
                "request_id": "rev-partial-1",
                "quantity": "2",
                "reason": "现场退料",
            },
        ),
        201,
    )["record"]
    task = _schedule_task_for(client, project_id, plan_id, "MAT-I", ctx["wbs"]["id"])
    payload = _material_evidence(client, project_id, plan_id, task["id"])
    assert payload["material_reversal_count"] == 1
    row = payload["material_allocations"][0]
    assert row["record_id"] == record["id"]
    assert row["quantity"] == record["quantity"]
    assert row["amount"] == record["amount"]
    assert row["reversed_quantity"] == reversal["quantity"]
    assert row["reversed_amount"] == reversal["amount"]
    assert Decimal(row["remaining_quantity"]) == Decimal(record["quantity"]) - Decimal(
        reversal["quantity"]
    )
    assert Decimal(row["remaining_amount"]) == Decimal(record["amount"]) - Decimal(
        reversal["amount"]
    )
    assert row["reversals"][0]["reversal_id"] == reversal["id"]
    assert row["reversals"][0]["reason"] == "现场退料"
    assert payload["material_reversed_quantity"] == reversal["quantity"]


def test_execution_evidence_material_full_reversal(
    client: TestClient, project_id: str
) -> None:
    """全部冲正后剩余数量与金额为零，原归集记录仍保留。"""
    plan_id = _plan(client, project_id)["id"]
    ctx = _material_chain(client, project_id, usage_quantity="5")
    record = ctx["record"]
    _data(
        client.post(
            _curl(project_id, "/reversals"),
            json={
                "original_allocation_id": record["id"],
                "request_id": "rev-full-1",
                "quantity": record["quantity"],
                "reason": "全部退回",
            },
        ),
        201,
    )
    task = _schedule_task_for(client, project_id, plan_id, "MAT-J", ctx["wbs"]["id"])
    payload = _material_evidence(client, project_id, plan_id, task["id"])
    row = payload["material_allocations"][0]
    assert row["record_id"] == record["id"]
    assert Decimal(row["remaining_quantity"]) == 0
    assert Decimal(row["remaining_amount"]) == 0
    assert Decimal(payload["material_remaining_effective_quantity"]) == 0
    assert payload["material_allocated_quantity"] == record["quantity"]


def test_execution_evidence_material_reversal_not_double_counted(
    client: TestClient, project_id: str
) -> None:
    """多次冲正不重复扣减：冲正金额只按冲正记录各计一次。"""
    plan_id = _plan(client, project_id)["id"]
    ctx = _material_chain(client, project_id, usage_quantity="6")
    record = ctx["record"]
    first = _data(
        client.post(
            _curl(project_id, "/reversals"),
            json={
                "original_allocation_id": record["id"],
                "request_id": "rev-twice-1",
                "quantity": "2",
                "reason": "第一次冲正",
            },
        ),
        201,
    )["record"]
    second = _data(
        client.post(
            _curl(project_id, "/reversals"),
            json={
                "original_allocation_id": record["id"],
                "request_id": "rev-twice-2",
                "quantity": "1",
                "reason": "第二次冲正",
            },
        ),
        201,
    )["record"]
    task = _schedule_task_for(client, project_id, plan_id, "MAT-K", ctx["wbs"]["id"])
    payload = _material_evidence(client, project_id, plan_id, task["id"])
    row = payload["material_allocations"][0]
    assert len(row["reversals"]) == 2
    expected_quantity = Decimal(first["quantity"]) + Decimal(second["quantity"])
    expected_amount = Decimal(first["amount"]) + Decimal(second["amount"])
    assert Decimal(row["reversed_quantity"]) == expected_quantity
    assert Decimal(row["reversed_amount"]) == expected_amount
    assert Decimal(row["remaining_quantity"]) == Decimal(record["quantity"]) - expected_quantity
    assert Decimal(row["remaining_amount"]) == Decimal(record["amount"]) - expected_amount
    assert payload["material_reversed_quantity"] == str(expected_quantity)


def test_execution_evidence_material_read_only(client: TestClient, project_id: str) -> None:
    """查询前后材料、库存、采购、施工日志、归集与冲正数据均不变。"""
    plan_id = _plan(client, project_id)["id"]
    ctx = _material_chain(client, project_id)
    _data(
        client.post(
            _curl(project_id, "/reversals"),
            json={
                "original_allocation_id": ctx["record"]["id"],
                "request_id": "rev-readonly-1",
                "quantity": "1",
                "reason": "只读校验",
            },
        ),
        201,
    )
    task = _schedule_task_for(client, project_id, plan_id, "MAT-L", ctx["wbs"]["id"])
    before = {
        "records": _data(client.get(_curl(project_id, "/allocations"))),
        "reversals": _data(client.get(_curl(project_id, "/reversals"))),
        "log": _data(
            client.get(f"/api/v1/site-logs/{project_id}/logs/{ctx['log_id']}")
        ),
        "movements": _data(client.get(f"/api/v1/projects/{project_id}/materials/movements")),
        "tasks": _data(client.get(_url(project_id, f"/plans/{plan_id}/tasks"))),
    }
    payload = _material_evidence(client, project_id, plan_id, task["id"])
    assert payload["material_allocation_count"] == 1
    assert _data(client.get(_curl(project_id, "/allocations"))) == before["records"]
    assert _data(client.get(_curl(project_id, "/reversals"))) == before["reversals"]
    assert (
        _data(client.get(f"/api/v1/site-logs/{project_id}/logs/{ctx['log_id']}"))
        == before["log"]
    )
    assert (
        _data(client.get(f"/api/v1/projects/{project_id}/materials/movements"))
        == before["movements"]
    )
    assert _data(client.get(_url(project_id, f"/plans/{plan_id}/tasks"))) == before["tasks"]


def test_execution_evidence_material_lookup_failure_not_faked(project_id: str) -> None:
    """材料消耗查询异常时向上抛出，不伪装成没有材料消耗记录。"""

    def _broken_material(project: str, wbs_task_id: str) -> Any:
        raise RuntimeError("材料消耗仓储不可用")

    repo, plan_id, task_id = _testing_repo(project_id, material_lookup=_broken_material)
    with pytest.raises(RuntimeError, match="材料消耗仓储不可用"):
        repo.execution_evidence(project_id, plan_id, task_id)


def test_execution_evidence_material_capability_missing(project_id: str) -> None:
    """材料消耗查询能力未接入时明确说明。"""
    repo, plan_id, task_id = _testing_repo(project_id)
    evidence = repo.execution_evidence(project_id, plan_id, task_id)
    assert evidence.material_allocation_count == 0
    assert evidence.material_allocations == []
    assert "查询能力未接入" in evidence.material_traceability


def test_execution_evidence_material_without_wbs_link(project_id: str) -> None:
    """计划任务未关联 WBS 任务时明确说明，不按名称或数量推测归属。"""
    from app.modules.schedule import ScheduleTask

    repo, plan_id, task_id = _testing_repo(
        project_id,
        material_lookup=lambda project, wbs_task_id: pytest.fail("未关联 WBS 时不应查询材料"),
    )
    task = ScheduleTask(
        id=task_id,
        project_id=project_id,
        plan_id=plan_id,
        code="T-035-X",
        name="无 WBS 关联任务",
        wbs_task_id="",
        wbs_task_code="",
        wbs_task_name="",
        duration_days=1,
        start_date=date(2026, 1, 1),
        end_date=date(2026, 1, 1),
        status="not_started",
        is_milestone=False,
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
        updated_at=datetime(2026, 1, 1, tzinfo=UTC),
    )
    evidence, traceability = repo._material_evidence(project_id, task)
    assert evidence.allocation_count == 0
    assert evidence.logs == []
    assert "未关联 WBS 任务" in traceability


# ---------------------------------------------------------------------------
# P1-INTEGRATION-036：设备实际投入证据联动
# ---------------------------------------------------------------------------


def _equipment_asset(
    client: TestClient, project_id: str, name: str, **overrides: Any
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "name": name,
        "category": "起重机械",
        "model": "QTZ80",
        "specification": "80t·m",
        "unit": "台",
        "source": "owned",
        "owner_unit": "自有",
    }
    body.update(overrides)
    return dict(
        _data(client.post(f"/api/v1/projects/{project_id}/equipment/equipment", json=body), 201)
    )


def _equipment_records(
    client: TestClient, project_id: str, log_id: str, items: list[dict[str, Any]]
) -> dict[str, Any]:
    return _data(
        client.put(
            f"/api/v1/site-logs/{project_id}/logs/{log_id}/equipment-records",
            json=items,
        )
    )


def _equipment_evidence(
    client: TestClient, project_id: str, plan_id: str, task_id: str
) -> dict[str, Any]:
    return _data(_evidence(client, project_id, plan_id, task_id))


def _equipment_item(
    asset: dict[str, Any] | None = None,
    *,
    wbs_task_id: str | None = None,
    machine_shift: str = "1.5",
    usage_hours: str = "12.50",
    **overrides: Any,
) -> dict[str, Any]:
    item: dict[str, Any] = {
        "equipment_name": asset["name"] if asset else "塔吊",
        "equipment_no": asset["code"] if asset else "EQ-NO-1",
        "usage_location": "A区",
        "machine_shift": machine_shift,
        "usage_hours": usage_hours,
        "work_status": "正常作业",
        "fault_status": "无故障",
        "remark": "现场投入",
    }
    if asset:
        item["equipment_id"] = asset["id"]
    if wbs_task_id:
        item["wbs_task_id"] = wbs_task_id
    item.update(overrides)
    return item


def test_execution_evidence_equipment_explicit_link(client: TestClient, project_id: str) -> None:
    """显式 WBS 关联的设备投入记录通过执行证据 API 返回，字段来自真实模型。"""
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-EQ-A")
    task = _task(client, project_id, plan_id, "EQ-A", wbs["id"], start=0, end=10)
    log = _site_log(client, project_id, "EQ-A 施工日志", "2026-02-03")
    asset = _equipment_asset(client, project_id, "塔吊 A")
    _equipment_records(
        client, project_id, log["id"], [_equipment_item(asset, wbs_task_id=wbs["id"])]
    )

    payload = _equipment_evidence(client, project_id, plan_id, task["id"])
    assert payload["equipment_log_count"] == 1
    assert payload["equipment_record_count"] == 1
    assert payload["equipment_count"] == 1
    assert payload["equipment_linked_profile_count"] == 1
    row = payload["equipment_records"][0]
    assert row["site_log_id"] == log["id"]
    assert row["log_no"] == log["log_no"]
    assert row["log_date"] == "2026-02-03"
    assert row["log_title"] == "EQ-A 施工日志"
    assert row["equipment_id"] == asset["id"]
    assert row["equipment_name"] == "塔吊 A"
    assert row["equipment_no"] == asset["code"]
    assert row["usage_location"] == "A区"
    assert row["machine_shift"] == "1.50"
    assert row["usage_hours"] == "12.50"
    assert row["work_status"] == "正常作业"
    assert row["fault_status"] == "无故障"
    assert row["remark"] == "现场投入"
    assert row["profile_status"] == "linked"
    assert row["profile"]["equipment_id"] == asset["id"]
    assert row["profile"]["code"] == asset["code"]
    assert row["profile"]["name"] == "塔吊 A"
    assert row["profile"]["category"] == "起重机械"
    assert row["profile"]["status"] == asset["status"]
    assert "不作为工程量" in payload["equipment_traceability"]


def test_execution_evidence_equipment_multi_assets_same_log(
    client: TestClient, project_id: str
) -> None:
    """同一施工日志多台设备投入记录均保留。"""
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-EQ-B")
    task = _task(client, project_id, plan_id, "EQ-B", wbs["id"], start=0, end=10)
    log = _site_log(client, project_id, "EQ-B 施工日志", "2026-02-04")
    first = _equipment_asset(client, project_id, "塔吊 B1")
    second = _equipment_asset(client, project_id, "挖掘机 B2", category="土方机械")
    _equipment_records(
        client,
        project_id,
        log["id"],
        [
            _equipment_item(first, wbs_task_id=wbs["id"]),
            _equipment_item(second, wbs_task_id=wbs["id"], machine_shift="0.5", usage_hours="4"),
        ],
    )
    payload = _equipment_evidence(client, project_id, plan_id, task["id"])
    assert payload["equipment_log_count"] == 1
    assert payload["equipment_record_count"] == 2
    assert payload["equipment_count"] == 2
    assert {row["equipment_name"] for row in payload["equipment_records"]} == {
        "塔吊 B1",
        "挖掘机 B2",
    }


def test_execution_evidence_equipment_multi_logs(client: TestClient, project_id: str) -> None:
    """同一设备在多条施工日志的多条投入记录均保留。"""
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-EQ-C")
    task = _task(client, project_id, plan_id, "EQ-C", wbs["id"], start=0, end=10)
    asset = _equipment_asset(client, project_id, "塔吊 C")
    first = _site_log(client, project_id, "EQ-C 日志一", "2026-02-05")
    second = _site_log(client, project_id, "EQ-C 日志二", "2026-02-06")
    _equipment_records(
        client, project_id, first["id"], [_equipment_item(asset, wbs_task_id=wbs["id"])]
    )
    _equipment_records(
        client,
        project_id,
        second["id"],
        [_equipment_item(asset, wbs_task_id=wbs["id"], machine_shift="2", usage_hours="16")],
    )
    payload = _equipment_evidence(client, project_id, plan_id, task["id"])
    assert payload["equipment_log_count"] == 2
    assert payload["equipment_record_count"] == 2
    assert payload["equipment_count"] == 1
    assert Decimal(payload["equipment_total_machine_shift"]) == Decimal("3.5")
    assert Decimal(payload["equipment_total_usage_hours"]) == Decimal("28.5")


def test_execution_evidence_equipment_wbs_isolation(client: TestClient, project_id: str) -> None:
    """不同 WBS 任务的设备投入记录隔离。"""
    plan_id = _plan(client, project_id)["id"]
    wbs_a = _wbs(client, project_id, "WBS-EQ-D1")
    wbs_b = _wbs(client, project_id, "WBS-EQ-D2")
    task_a = _task(client, project_id, plan_id, "EQ-D1", wbs_a["id"], start=0, end=10)
    task_b = _task(client, project_id, plan_id, "EQ-D2", wbs_b["id"], start=0, end=10)
    log = _site_log(client, project_id, "EQ-D 施工日志", "2026-02-07")
    _equipment_records(client, project_id, log["id"], [_equipment_item(wbs_task_id=wbs_b["id"])])
    assert (
        _equipment_evidence(client, project_id, plan_id, task_a["id"])["equipment_record_count"]
        == 0
    )
    assert (
        _equipment_evidence(client, project_id, plan_id, task_b["id"])["equipment_record_count"]
        == 1
    )


def test_execution_evidence_equipment_project_isolation(
    client: TestClient, project_id: str, other_project_id: str
) -> None:
    """不同项目的设备投入记录隔离。"""
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-EQ-E")
    task = _task(client, project_id, plan_id, "EQ-E", wbs["id"], start=0, end=10)
    other_wbs = _wbs(client, other_project_id, "WBS-EQ-E2")
    other_log = _site_log(client, other_project_id, "其他项目设备日志", "2026-02-08")
    _equipment_records(
        client, other_project_id, other_log["id"], [_equipment_item(wbs_task_id=other_wbs["id"])]
    )
    payload = _equipment_evidence(client, project_id, plan_id, task["id"])
    assert payload["equipment_record_count"] == 0
    assert payload["equipment_records"] == []


def test_equipment_records_reject_missing_wbs(client: TestClient, project_id: str) -> None:
    """不存在的 WBS 任务拒绝关联。"""
    log = _site_log(client, project_id, "EQ-F 施工日志", "2026-02-09")
    response = client.put(
        f"/api/v1/site-logs/{project_id}/logs/{log['id']}/equipment-records",
        json=[_equipment_item(wbs_task_id="wbs-not-exist-036")],
    )
    assert response.status_code == 422
    assert "WBS 任务不存在" in response.text


def test_equipment_records_reject_cross_project_wbs(
    client: TestClient, project_id: str, other_project_id: str
) -> None:
    """跨项目 WBS 任务拒绝关联。"""
    other_wbs = _wbs(client, other_project_id, "WBS-EQ-G2")
    log = _site_log(client, project_id, "EQ-G 施工日志", "2026-02-10")
    response = client.put(
        f"/api/v1/site-logs/{project_id}/logs/{log['id']}/equipment-records",
        json=[_equipment_item(wbs_task_id=other_wbs["id"])],
    )
    assert response.status_code == 422
    assert "不属于当前项目" in response.text


def test_equipment_records_legacy_without_wbs(client: TestClient, project_id: str) -> None:
    """未填写 WBS 的旧请求仍兼容，且不会被归入任何计划任务。"""
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-EQ-H")
    task = _task(client, project_id, plan_id, "EQ-H", wbs["id"], start=0, end=10)
    log = _site_log(client, project_id, "EQ-H 施工日志", "2026-02-11")
    detail = _equipment_records(client, project_id, log["id"], [_equipment_item()])
    assert detail["equipment_records"][0]["wbs_task_id"] is None
    payload = _equipment_evidence(client, project_id, plan_id, task["id"])
    assert payload["equipment_record_count"] == 0


def test_equipment_records_other_wbs_not_attributed(client: TestClient, project_id: str) -> None:
    """未关联 WBS 的设备投入不被按设备编号或名称错误归属。"""
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-EQ-I")
    task = _task(client, project_id, plan_id, "EQ-I", wbs["id"], start=0, end=10)
    log = _site_log(client, project_id, "EQ-I 施工日志", "2026-02-12")
    _equipment_records(
        client,
        project_id,
        log["id"],
        [_equipment_item(equipment_no="EQ-SHARED-1", usage_location="A区")],
    )
    payload = _equipment_evidence(client, project_id, plan_id, task["id"])
    assert payload["equipment_record_count"] == 0
    assert "未找到关联 WBS 任务" in payload["equipment_traceability"]


def test_execution_evidence_equipment_profile_missing(
    client: TestClient, project_id: str
) -> None:
    """设备档案不存在时明确标记未关联设备档案。"""
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-EQ-J")
    task = _task(client, project_id, plan_id, "EQ-J", wbs["id"], start=0, end=10)
    log = _site_log(client, project_id, "EQ-J 施工日志", "2026-02-13")
    _equipment_records(
        client,
        project_id,
        log["id"],
        [_equipment_item(wbs_task_id=wbs["id"], equipment_no="EQ-ORPHAN-1")],
    )
    payload = _equipment_evidence(client, project_id, plan_id, task["id"])
    row = payload["equipment_records"][0]
    assert row["profile_status"] == "unlinked"
    assert row["profile"] is None
    assert "未关联设备档案" in row["profile_unavailable_reason"]
    assert payload["equipment_unlinked_profile_count"] == 1


def test_execution_evidence_equipment_profile_unavailable(
    client: TestClient, project_id: str
) -> None:
    """设备档案查询异常时标记不可查询，不伪装为未关联或空记录。"""
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-EQ-U")
    task = _task(client, project_id, plan_id, "EQ-U", wbs["id"], start=0, end=10)
    log = _site_log(client, project_id, "EQ-U 施工日志", "2026-02-14")
    asset = _equipment_asset(client, project_id, "塔吊 U")
    _equipment_records(
        client, project_id, log["id"], [_equipment_item(asset, wbs_task_id=wbs["id"])]
    )
    repository = client.app.state.equipment_repository

    def _broken(project: str, equipment_id: str) -> Any:
        raise RuntimeError("设备仓储不可用")

    repository.get_equipment = _broken  # type: ignore[method-assign]
    payload = _equipment_evidence(client, project_id, plan_id, task["id"])
    row = payload["equipment_records"][0]
    assert row["profile_status"] == "unavailable"
    assert row["profile"] is None
    assert "设备档案暂不可查询" in row["profile_unavailable_reason"]
    assert payload["equipment_unavailable_profile_count"] == 1
    assert payload["equipment_linked_profile_count"] == 0
    assert "设备档案暂不可查询" in payload["equipment_traceability"]


def test_execution_evidence_equipment_lookup_failure_not_faked(project_id: str) -> None:
    """设备投入查询异常时向上抛出，不伪装为空记录。"""

    def _broken(project: str, wbs_task_id: str) -> Any:
        raise RuntimeError("设备投入查询不可用")

    repo, plan_id, task_id = _testing_repo(project_id, equipment_lookup=_broken)
    with pytest.raises(RuntimeError, match="设备投入查询不可用"):
        repo.execution_evidence(project_id, plan_id, task_id)


def test_execution_evidence_equipment_decimal_precision(
    client: TestClient, project_id: str
) -> None:
    """台班与使用时长保持 Decimal 原精度，不转浮点。"""
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-EQ-K")
    task = _task(client, project_id, plan_id, "EQ-K", wbs["id"], start=0, end=10)
    log = _site_log(client, project_id, "EQ-K 施工日志", "2026-02-15")
    _equipment_records(
        client,
        project_id,
        log["id"],
        [
            _equipment_item(wbs_task_id=wbs["id"], machine_shift="0.75", usage_hours="7.25"),
            _equipment_item(wbs_task_id=wbs["id"], machine_shift="1.25", usage_hours="2.75"),
        ],
    )
    payload = _equipment_evidence(client, project_id, plan_id, task["id"])
    shifts = [row["machine_shift"] for row in payload["equipment_records"]]
    hours = [row["usage_hours"] for row in payload["equipment_records"]]
    assert all(isinstance(value, str) for value in shifts + hours)
    assert Decimal(payload["equipment_total_machine_shift"]) == Decimal("2.000")
    assert Decimal(payload["equipment_total_usage_hours"]) == Decimal("10.000")


def test_execution_evidence_equipment_read_only(client: TestClient, project_id: str) -> None:
    """查询前后设备档案、设备管理记录与施工日志均不变。"""
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-EQ-L")
    task = _task(client, project_id, plan_id, "EQ-L", wbs["id"], start=0, end=10)
    log = _site_log(client, project_id, "EQ-L 施工日志", "2026-02-16")
    asset = _equipment_asset(client, project_id, "塔吊 L")
    _equipment_records(
        client, project_id, log["id"], [_equipment_item(asset, wbs_task_id=wbs["id"])]
    )
    equipment_before = _data(client.get(f"/api/v1/projects/{project_id}/equipment/equipment"))
    log_before = _data(client.get(f"/api/v1/site-logs/{project_id}/logs/{log['id']}"))
    tasks_before = _data(client.get(_url(project_id, f"/plans/{plan_id}/tasks")))
    payload = _equipment_evidence(client, project_id, plan_id, task["id"])
    assert payload["equipment_record_count"] == 1
    equipment_after = _data(client.get(f"/api/v1/projects/{project_id}/equipment/equipment"))
    assert equipment_after == equipment_before
    assert _data(client.get(f"/api/v1/site-logs/{project_id}/logs/{log['id']}")) == log_before
    assert _data(client.get(_url(project_id, f"/plans/{plan_id}/tasks"))) == tasks_before


def test_execution_evidence_equipment_capability_missing(project_id: str) -> None:
    """设备投入证据查询能力未接入时明确说明原因。"""
    repo, plan_id, task_id = _testing_repo(project_id)
    evidence = repo.execution_evidence(project_id, plan_id, task_id)
    assert evidence.equipment_record_count == 0
    assert evidence.equipment_records == []
    assert "查询能力未接入" in evidence.equipment_traceability


def test_execution_evidence_equipment_without_wbs_link(project_id: str) -> None:
    """计划任务未关联 WBS 任务时明确说明，不按设备编号推断归属。"""
    from app.modules.schedule import InMemoryScheduleRepository, ScheduleTask

    repo = InMemoryScheduleRepository(
        wbs_lookup=lambda project, task_id: pytest.fail("未关联 WBS 时不应校验 WBS"),
        equipment_lookup=lambda project, wbs_task_id: pytest.fail("未关联 WBS 时不应查询设备"),
    )
    task = ScheduleTask(
        id="task-036-n",
        project_id=project_id,
        plan_id="plan-036-n",
        code="T-036-N",
        name="未关联 WBS 任务",
        wbs_task_id="",
        wbs_task_code="",
        wbs_task_name="",
        duration_days=1,
        start_date=date(2026, 1, 1),
        end_date=date(2026, 1, 1),
        status="not_started",
        is_milestone=False,
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
        updated_at=datetime(2026, 1, 1, tzinfo=UTC),
    )
    evidence, traceability = repo._equipment_evidence(project_id, task)
    assert evidence.record_count == 0
    assert evidence.records == []
    assert "未关联 WBS 任务" in traceability


# ---------------------------------------------------------------------------
# P1-INTEGRATION-037：劳务实际投入证据联动
# ---------------------------------------------------------------------------


def _labor_company(client: TestClient, project_id: str, name: str) -> dict[str, Any]:
    body = {
        "name": name,
        "credit_code": f"91000000{abs(hash((project_id, name))) % 10**10:010d}",
        "legal_representative": "法定代表人",
        "contact": "联系人",
        "phone": "13800000000",
        "qualification_level": "劳务分包一级",
    }
    created = client.post(f"/api/v1/projects/{project_id}/labor/companies", json=body)
    return dict(_data(created, 201))


def _labor_team(
    client: TestClient, project_id: str, name: str, company_id: str | None = None, **overrides: Any
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "name": name,
        "leader": "班组长",
        "trade": "钢筋工",
        "work_area": "A区",
        "planned_count": 20,
    }
    if company_id:
        body["company_id"] = company_id
    body.update(overrides)
    return dict(_data(client.post(f"/api/v1/projects/{project_id}/labor/teams", json=body), 201))


def _labor_records(
    client: TestClient, project_id: str, log_id: str, items: list[dict[str, Any]]
) -> dict[str, Any]:
    return _data(
        client.put(f"/api/v1/site-logs/{project_id}/logs/{log_id}/labor-records", json=items)
    )


def _labor_evidence(
    client: TestClient, project_id: str, plan_id: str, task_id: str
) -> dict[str, Any]:
    return _data(_evidence(client, project_id, plan_id, task_id))


def _labor_item(
    *,
    company: dict[str, Any] | None = None,
    team: dict[str, Any] | None = None,
    wbs_task_id: str | None = None,
    attendance: int = 12,
    working: int = 10,
    absence: int = 2,
    **overrides: Any,
) -> dict[str, Any]:
    item: dict[str, Any] = {
        "labor_company": company["name"] if company else "某劳务公司",
        "team": team["name"] if isinstance(team, dict) else (team or "钢筋一班"),
        "trade": "钢筋工",
        "attendance_count": attendance,
        "working_count": working,
        "absence_count": absence,
        "work_content": "三层梁板钢筋绑扎",
        "remark": "现场记录",
    }
    if company:
        item["company_id"] = company["id"]
    if isinstance(team, dict):
        item["team_id"] = team["id"]
    if wbs_task_id:
        item["wbs_task_id"] = wbs_task_id
    item.update(overrides)
    return item


def test_execution_evidence_labor_explicit_link(client: TestClient, project_id: str) -> None:
    """显式 WBS 关联的劳务投入记录通过执行证据 API 返回真实字段。"""
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-LB-A")
    task = _task(client, project_id, plan_id, "LB-A", wbs["id"], start=0, end=10)
    log = _site_log(client, project_id, "LB-A 施工日志", "2026-05-03")
    company = _labor_company(client, project_id, "宏建劳务")
    team = _labor_team(client, project_id, "钢筋一班", company["id"])
    _labor_records(
        client,
        project_id,
        log["id"],
        [_labor_item(company=company, team=team, wbs_task_id=wbs["id"])],
    )
    payload = _labor_evidence(client, project_id, plan_id, task["id"])
    assert payload["labor_log_count"] == 1
    assert payload["labor_record_count"] == 1
    assert payload["labor_company_count"] == 1
    assert payload["labor_team_count"] == 1
    assert payload["labor_trade_count"] == 1
    row = payload["labor_records"][0]
    assert row["site_log_id"] == log["id"]
    assert row["log_no"] == log["log_no"]
    assert row["log_date"] == "2026-05-03"
    assert row["log_title"] == "LB-A 施工日志"
    assert row["company_id"] == company["id"]
    assert row["labor_company"] == "宏建劳务"
    assert row["team_id"] == team["id"]
    assert row["team"] == "钢筋一班"
    assert row["trade"] == "钢筋工"
    assert row["attendance_count"] == 12
    assert row["working_count"] == 10
    assert row["absence_count"] == 2
    assert row["work_content"] == "三层梁板钢筋绑扎"
    assert row["remark"] == "现场记录"
    assert row["company_profile_status"] == "linked"
    assert row["company_profile"]["company_id"] == company["id"]
    assert row["company_profile"]["code"] == company["code"]
    assert row["company_profile"]["name"] == "宏建劳务"
    assert row["team_profile_status"] == "linked"
    assert row["team_profile"]["team_id"] == team["id"]
    assert row["team_profile"]["code"] == team["code"]
    assert row["team_profile"]["leader"] == "班组长"
    assert "不等同于正式考勤" in payload["labor_traceability"]


def test_execution_evidence_labor_multi_teams_same_log(
    client: TestClient, project_id: str
) -> None:
    """同一施工日志多班组、多工种记录逐条保留。"""
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-LB-B")
    task = _task(client, project_id, plan_id, "LB-B", wbs["id"], start=0, end=10)
    log = _site_log(client, project_id, "LB-B 施工日志", "2026-05-04")
    company = _labor_company(client, project_id, "宏建劳务")
    first = _labor_team(client, project_id, "钢筋一班", company["id"])
    second = _labor_team(client, project_id, "木工一班", company["id"], trade="木工")
    _labor_records(
        client,
        project_id,
        log["id"],
        [
            _labor_item(company=company, team=first, wbs_task_id=wbs["id"]),
            _labor_item(
                company=company,
                team=second,
                wbs_task_id=wbs["id"],
                trade="木工",
                attendance=8,
                working=7,
                absence=1,
            ),
        ],
    )
    payload = _labor_evidence(client, project_id, plan_id, task["id"])
    assert payload["labor_log_count"] == 1
    assert payload["labor_record_count"] == 2
    assert payload["labor_team_count"] == 2
    assert payload["labor_trade_count"] == 2
    assert payload["labor_total_attendance_count"] == 20
    assert payload["labor_total_working_count"] == 17
    assert payload["labor_total_absence_count"] == 3
    assert {row["team"] for row in payload["labor_records"]} == {"钢筋一班", "木工一班"}


def test_execution_evidence_labor_multi_logs_same_team(
    client: TestClient, project_id: str
) -> None:
    """同一班组在多条日志的多条投入记录均保留。"""
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-LB-C")
    task = _task(client, project_id, plan_id, "LB-C", wbs["id"], start=0, end=10)
    company = _labor_company(client, project_id, "宏建劳务")
    team = _labor_team(client, project_id, "钢筋一班", company["id"])
    first = _site_log(client, project_id, "LB-C 日志一", "2026-05-05")
    second = _site_log(client, project_id, "LB-C 日志二", "2026-05-06")
    _labor_records(
        client,
        project_id,
        first["id"],
        [_labor_item(company=company, team=team, wbs_task_id=wbs["id"])],
    )
    _labor_records(
        client,
        project_id,
        second["id"],
        [
            _labor_item(
                company=company,
                team=team,
                wbs_task_id=wbs["id"],
                attendance=15,
                working=14,
                absence=1,
            )
        ],
    )
    payload = _labor_evidence(client, project_id, plan_id, task["id"])
    assert payload["labor_log_count"] == 2
    assert payload["labor_record_count"] == 2
    assert payload["labor_team_count"] == 1
    assert payload["labor_total_attendance_count"] == 27


def test_execution_evidence_labor_wbs_isolation(client: TestClient, project_id: str) -> None:
    """同一班组参与多个 WBS 任务时只展示当前任务显式关联记录。"""
    plan_id = _plan(client, project_id)["id"]
    wbs_a = _wbs(client, project_id, "WBS-LB-D1")
    wbs_b = _wbs(client, project_id, "WBS-LB-D2")
    task_a = _task(client, project_id, plan_id, "LB-D1", wbs_a["id"], start=0, end=10)
    task_b = _task(client, project_id, plan_id, "LB-D2", wbs_b["id"], start=0, end=10)
    company = _labor_company(client, project_id, "宏建劳务")
    team = _labor_team(client, project_id, "钢筋一班", company["id"])
    log_a = _site_log(client, project_id, "LB-D 日志一", "2026-05-07")
    log_b = _site_log(client, project_id, "LB-D 日志二", "2026-05-08")
    _labor_records(
        client,
        project_id,
        log_a["id"],
        [_labor_item(company=company, team=team, wbs_task_id=wbs_a["id"])],
    )
    _labor_records(
        client,
        project_id,
        log_b["id"],
        [_labor_item(company=company, team=team, wbs_task_id=wbs_b["id"])],
    )
    payload_a = _labor_evidence(client, project_id, plan_id, task_a["id"])
    payload_b = _labor_evidence(client, project_id, plan_id, task_b["id"])
    assert payload_a["labor_record_count"] == 1
    assert payload_a["labor_records"][0]["site_log_id"] == log_a["id"]
    assert payload_b["labor_record_count"] == 1
    assert payload_b["labor_records"][0]["site_log_id"] == log_b["id"]


def test_execution_evidence_labor_project_isolation(
    client: TestClient, project_id: str, other_project_id: str
) -> None:
    """不同项目的劳务投入记录隔离。"""
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-LB-E")
    task = _task(client, project_id, plan_id, "LB-E", wbs["id"], start=0, end=10)
    other_wbs = _wbs(client, other_project_id, "WBS-LB-E2")
    other_log = _site_log(client, other_project_id, "其他项目劳务日志", "2026-05-09")
    _labor_records(
        client, other_project_id, other_log["id"], [_labor_item(wbs_task_id=other_wbs["id"])]
    )
    payload = _labor_evidence(client, project_id, plan_id, task["id"])
    assert payload["labor_record_count"] == 0
    assert payload["labor_records"] == []


def test_labor_records_reject_missing_wbs(client: TestClient, project_id: str) -> None:
    """不存在的 WBS 任务拒绝关联，且不留下部分记录。"""
    log = _site_log(client, project_id, "LB-F 施工日志", "2026-05-10")
    response = client.put(
        f"/api/v1/site-logs/{project_id}/logs/{log['id']}/labor-records",
        json=[
            _labor_item(),
            _labor_item(wbs_task_id="wbs-not-exist-037", team="木工一班"),
        ],
    )
    assert response.status_code == 422
    assert "WBS 任务不存在" in response.text
    detail = _data(client.get(f"/api/v1/site-logs/{project_id}/logs/{log['id']}"))
    assert detail["labor_records"] == []


def test_labor_records_reject_cross_project_wbs(
    client: TestClient, project_id: str, other_project_id: str
) -> None:
    """跨项目 WBS 任务拒绝关联。"""
    other_wbs = _wbs(client, other_project_id, "WBS-LB-G2")
    log = _site_log(client, project_id, "LB-G 施工日志", "2026-05-11")
    response = client.put(
        f"/api/v1/site-logs/{project_id}/logs/{log['id']}/labor-records",
        json=[_labor_item(wbs_task_id=other_wbs["id"])],
    )
    assert response.status_code == 422
    assert "不属于当前项目" in response.text


def test_labor_records_legacy_without_wbs(client: TestClient, project_id: str) -> None:
    """旧请求未填写 WBS 时兼容，且不归入任何计划任务。"""
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-LB-H")
    task = _task(client, project_id, plan_id, "LB-H", wbs["id"], start=0, end=10)
    log = _site_log(client, project_id, "LB-H 施工日志", "2026-05-12")
    detail = _labor_records(client, project_id, log["id"], [_labor_item()])
    assert detail["labor_records"][0]["wbs_task_id"] is None
    payload = _labor_evidence(client, project_id, plan_id, task["id"])
    assert payload["labor_record_count"] == 0


def test_labor_records_unlinked_not_attributed(client: TestClient, project_id: str) -> None:
    """未关联 WBS 的劳务投入不按班组、工种、人数或地点错误归属。"""
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-LB-I")
    task = _task(client, project_id, plan_id, "LB-I", wbs["id"], start=0, end=10)
    log = _site_log(client, project_id, "LB-I 施工日志", "2026-05-13")
    company = _labor_company(client, project_id, "宏建劳务")
    team = _labor_team(client, project_id, "钢筋一班", company["id"])
    _labor_records(
        client,
        project_id,
        log["id"],
        [_labor_item(company=company, team=team, attendance=12)],
    )
    payload = _labor_evidence(client, project_id, plan_id, task["id"])
    assert payload["labor_record_count"] == 0
    assert "未找到关联 WBS 任务" in payload["labor_traceability"]


def test_execution_evidence_labor_company_missing(client: TestClient, project_id: str) -> None:
    """劳务公司档案缺失时明确标记，班组仍可正常展示。

    写入层会拒绝不存在的公司关联，因此此处直接以只读快照模拟历史记录中的失效公司引用。
    """
    from app.modules.schedule import (
        LaborEvidence,
        LaborEvidenceRecord,
        LaborEvidenceTeam,
    )

    log = _site_log(client, project_id, "LB-J 施工日志", "2026-05-14")
    team_snapshot = LaborEvidenceTeam(
        team_id="team-j",
        code="TEAM-J",
        name="钢筋一班",
        leader="班组长",
        trade="钢筋工",
        status="active",
    )
    record = LaborEvidenceRecord(
        usage_record_id="lb-j",
        site_log_id=log["id"],
        log_no=log["log_no"],
        log_date=date(2026, 5, 14),
        log_title="LB-J 施工日志",
        company_id="company-not-exist-037",
        labor_company="历史劳务公司",
        team_id="team-j",
        team="钢筋一班",
        attendance_count=12,
        working_count=10,
        absence_count=2,
        company_profile_status="unlinked",
        company_unavailable_reason="劳务公司档案不存在或不属于当前项目",
        team_profile_status="linked",
        team_profile=team_snapshot,
    )
    evidence = LaborEvidence(
        log_count=1,
        record_count=1,
        company_count=1,
        team_count=1,
        trade_count=0,
        total_attendance_count=12,
        total_working_count=10,
        total_absence_count=2,
        linked_company_count=0,
        unlinked_company_count=1,
        unavailable_company_count=0,
        linked_team_count=1,
        unlinked_team_count=0,
        unavailable_team_count=0,
        records=[record],
    )
    repo, plan_id, task_id = _testing_repo(
        project_id, labor_lookup=lambda project, wbs_task_id: evidence
    )
    payload = repo.execution_evidence(project_id, plan_id, task_id)
    row = payload.labor_records[0]
    assert row.company_profile_status == "unlinked"
    assert row.company_profile is None
    assert "劳务公司档案不存在" in row.company_unavailable_reason
    assert row.labor_company == "历史劳务公司"
    assert row.team_profile_status == "linked"
    assert payload.labor_unlinked_company_count == 1
    assert payload.labor_linked_team_count == 1


def test_execution_evidence_labor_team_missing(client: TestClient, project_id: str) -> None:
    """班组档案缺失时明确标记，不伪装为未关联。

    写入层会拒绝不存在的班组关联，因此以只读快照模拟历史记录中的失效班组引用。
    """
    from app.modules.schedule import LaborEvidence, LaborEvidenceRecord

    company = _labor_company(client, project_id, "宏建劳务")
    record = LaborEvidenceRecord(
        usage_record_id="lb-k",
        site_log_id="log-k",
        log_no="LOG-K",
        log_date=date(2026, 5, 15),
        log_title="LB-K 施工日志",
        company_id=company["id"],
        labor_company="宏建劳务",
        team_id="team-not-exist-037",
        team="历史班组",
        attendance_count=6,
        working_count=6,
        absence_count=0,
        company_profile_status="linked",
        team_profile_status="unlinked",
        team_unavailable_reason="劳务班组档案不存在或不属于当前项目",
    )
    evidence = LaborEvidence(
        log_count=1,
        record_count=1,
        company_count=1,
        team_count=1,
        trade_count=0,
        total_attendance_count=6,
        total_working_count=6,
        total_absence_count=0,
        linked_company_count=1,
        unlinked_company_count=0,
        unavailable_company_count=0,
        linked_team_count=0,
        unlinked_team_count=1,
        unavailable_team_count=0,
        records=[record],
    )
    repo, plan_id, task_id = _testing_repo(
        project_id, labor_lookup=lambda project, wbs_task_id: evidence
    )
    payload = repo.execution_evidence(project_id, plan_id, task_id)
    row = payload.labor_records[0]
    assert row.team_profile_status == "unlinked"
    assert row.team_profile is None
    assert "劳务班组档案不存在" in row.team_unavailable_reason
    assert row.team == "历史班组"
    assert payload.labor_unlinked_team_count == 1


def test_execution_evidence_labor_org_unavailable(client: TestClient, project_id: str) -> None:
    """劳务组织查询异常标记为不可查询，不伪装为未关联或空记录。"""
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-LB-U")
    task = _task(client, project_id, plan_id, "LB-U", wbs["id"], start=0, end=10)
    log = _site_log(client, project_id, "LB-U 施工日志", "2026-05-16")
    company = _labor_company(client, project_id, "宏建劳务")
    team = _labor_team(client, project_id, "钢筋一班", company["id"])
    _labor_records(
        client,
        project_id,
        log["id"],
        [_labor_item(company=company, team=team, wbs_task_id=wbs["id"])],
    )
    repository = client.app.state.labor_repository

    def _broken_company(project: str, company_id: str) -> Any:
        raise RuntimeError("劳务公司仓储不可用")

    def _broken_team(project: str, team_id: str) -> Any:
        raise RuntimeError("劳务班组仓储不可用")

    repository.get_company = _broken_company  # type: ignore[method-assign]
    repository.get_team = _broken_team  # type: ignore[method-assign]
    payload = _labor_evidence(client, project_id, plan_id, task["id"])
    row = payload["labor_records"][0]
    assert row["company_profile_status"] == "unavailable"
    assert row["team_profile_status"] == "unavailable"
    assert row["company_profile"] is None
    assert row["team_profile"] is None
    assert "劳务公司档案暂不可查询" in row["company_unavailable_reason"]
    assert "劳务班组档案暂不可查询" in row["team_unavailable_reason"]
    assert payload["labor_unavailable_company_count"] == 1
    assert payload["labor_unavailable_team_count"] == 1
    assert payload["labor_record_count"] == 1
    assert "劳务组织档案暂不可查询" in payload["labor_traceability"]


def test_execution_evidence_labor_lookup_failure_not_faked(project_id: str) -> None:
    """劳务投入查询异常时向上抛出，不伪装为空记录。"""

    def _broken(project: str, wbs_task_id: str) -> Any:
        raise RuntimeError("劳务投入查询不可用")

    repo, plan_id, task_id = _testing_repo(project_id, labor_lookup=_broken)
    with pytest.raises(RuntimeError, match="劳务投入查询不可用"):
        repo.execution_evidence(project_id, plan_id, task_id)


def test_execution_evidence_labor_counts_accurate(client: TestClient, project_id: str) -> None:
    """出勤、在岗、缺勤人数保持原始整数，不做换算。"""
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-LB-M")
    task = _task(client, project_id, plan_id, "LB-M", wbs["id"], start=0, end=10)
    log = _site_log(client, project_id, "LB-M 施工日志", "2026-05-17")
    _labor_records(
        client,
        project_id,
        log["id"],
        [
            _labor_item(wbs_task_id=wbs["id"], attendance=17, working=15, absence=2),
            _labor_item(
                wbs_task_id=wbs["id"],
                team="木工一班",
                trade="木工",
                attendance=0,
                working=0,
                absence=0,
            ),
        ],
    )
    payload = _labor_evidence(client, project_id, plan_id, task["id"])
    counts = [
        (row["attendance_count"], row["working_count"], row["absence_count"])
        for row in payload["labor_records"]
    ]
    assert sorted(counts) == [(0, 0, 0), (17, 15, 2)]
    assert payload["labor_total_attendance_count"] == 17
    assert payload["labor_total_working_count"] == 15
    assert payload["labor_total_absence_count"] == 2


def test_execution_evidence_labor_read_only(client: TestClient, project_id: str) -> None:
    """查询前后劳务组织、考勤、工资与成本记录、施工日志均不变。"""
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-LB-L")
    task = _task(client, project_id, plan_id, "LB-L", wbs["id"], start=0, end=10)
    log = _site_log(client, project_id, "LB-L 施工日志", "2026-05-18")
    company = _labor_company(client, project_id, "宏建劳务")
    team = _labor_team(client, project_id, "钢筋一班", company["id"])
    _labor_records(
        client,
        project_id,
        log["id"],
        [_labor_item(company=company, team=team, wbs_task_id=wbs["id"])],
    )
    base = f"/api/v1/projects/{project_id}/labor"
    companies_before = _data(client.get(f"{base}/companies"))
    teams_before = _data(client.get(f"{base}/teams"))
    log_before = _data(client.get(f"/api/v1/site-logs/{project_id}/logs/{log['id']}"))
    payload = _labor_evidence(client, project_id, plan_id, task["id"])
    assert payload["labor_record_count"] == 1
    assert _data(client.get(f"{base}/companies")) == companies_before
    assert _data(client.get(f"{base}/teams")) == teams_before
    assert _data(client.get(f"/api/v1/site-logs/{project_id}/logs/{log['id']}")) == log_before


def test_execution_evidence_labor_capability_missing(project_id: str) -> None:
    """劳务投入证据查询能力未接入时明确说明原因。"""
    repo, plan_id, task_id = _testing_repo(project_id)
    evidence = repo.execution_evidence(project_id, plan_id, task_id)
    assert evidence.labor_record_count == 0
    assert evidence.labor_records == []
    assert "查询能力未接入" in evidence.labor_traceability


# ---------------------------------------------------------------------------
# P1-INTEGRATION-038：安全检查与隐患整改证据联动
# ---------------------------------------------------------------------------

SAFETY_BASE = "/api/v1/projects"


def _safety_url(project_id: str, suffix: str = "") -> str:
    return f"{SAFETY_BASE}/{project_id}/safety{suffix}"


def _safety_inspection(
    client: TestClient, project_id: str, *, items: list[dict[str, Any]] | None = None, **extra: Any
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "title": "主体结构安全综合检查",
        "type": "comprehensive",
        "area": "主体结构区",
        "location": "三层东侧",
        "inspector": "安全员王五",
        "inspected_at": datetime(2026, 6, 1, 9, tzinfo=UTC).isoformat(),
        "items": items
        if items is not None
        else [
            {"name": "临边防护", "result": "qualified"},
            {"name": "安全网挂设", "result": "unqualified", "note": "破损未更换"},
        ],
        "description": "节前安全综合检查",
        **extra,
    }
    return dict(_data(client.post(_safety_url(project_id, "/inspections"), json=payload), 201))


def _safety_issue(client: TestClient, project_id: str, **extra: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "title": "临边防护栏杆缺失",
        "type": "fall",
        "severity": "major",
        "location": "三层临边",
        "description": "防护栏杆缺失一段，安全网破损",
        "responsible_unit": "土建一队",
        "responsible_person": "张三",
        "rectification_deadline": "2026-06-20",
        "discovered_at": "2026-06-01",
        **extra,
    }
    return dict(_data(client.post(_safety_url(project_id, "/issues"), json=payload), 201))


def _safety_rectification(
    client: TestClient, project_id: str, issue_id: str, **extra: Any
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "responsible_unit": "土建一队",
        "responsible_person": "张三",
        "deadline": "2026-06-18",
        "requirement": "补齐临边防护栏杆并更换破损安全网",
        "measures": "加装 1.2m 高防护栏杆",
        **extra,
    }
    response = client.post(
        _safety_url(project_id, f"/issues/{issue_id}/rectifications"), json=payload
    )
    return dict(_data(response, 201))


def _safety_submit(client: TestClient, project_id: str, rectification_id: str) -> dict[str, Any]:
    payload = {
        "operator": "张三",
        "completion_description": "已补齐防护栏杆并更换安全网",
        "completion_result": "符合规范要求",
        "completed_at": datetime(2026, 6, 10, 10, tzinfo=UTC).isoformat(),
    }
    return dict(
        _data(
            client.post(
                _safety_url(project_id, f"/rectifications/{rectification_id}/submit"), json=payload
            )
        )
    )


def _safety_review(
    client: TestClient, project_id: str, issue_id: str, result: str = "passed", **extra: Any
) -> dict[str, Any]:
    payload = {
        "reviewer": "复查员赵六",
        "reviewed_at": "2026-06-12",
        "result": result,
        "opinion": "复查通过" if result == "passed" else "防护高度不足，退回整改",
        **extra,
    }
    response = client.post(_safety_url(project_id, f"/issues/{issue_id}/reviews"), json=payload)
    return dict(_data(response, 201))


def _safety_evidence(
    client: TestClient, project_id: str, plan_id: str, task_id: str
) -> dict[str, Any]:
    return dict(_data(_evidence(client, project_id, plan_id, task_id)))


def _safety_snapshot(client: TestClient, project_id: str) -> dict[str, Any]:
    return {
        name: list(
            _data(client.get(_safety_url(project_id, f"/{name}"), params={"limit": 100}))
        )
        for name in ("inspections", "issues", "rectifications", "reviews")
    }


def test_execution_evidence_safety_inspection_explicit_link(
    client: TestClient, project_id: str
) -> None:
    """显式 WBS 关联的安全检查记录通过执行证据接口返回真实字段。"""
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-SF-A")
    task = _task(client, project_id, plan_id, "SF-A", wbs["id"], start=0, end=10)
    inspection = _safety_inspection(client, project_id, wbs_task_id=wbs["id"])
    payload = _safety_evidence(client, project_id, plan_id, task["id"])
    assert payload["safety_inspection_count"] == 1
    assert payload["safety_issue_count"] == 0
    row = payload["safety_inspections"][0]
    assert row["inspection_id"] == inspection["id"]
    assert row["inspection_code"] == inspection["code"]
    assert row["title"] == "主体结构安全综合检查"
    assert row["inspection_type"] == "comprehensive"
    assert row["area"] == "主体结构区"
    assert row["location"] == "三层东侧"
    assert row["inspector"] == "安全员王五"
    assert row["result"] == "unqualified"
    assert row["item_count"] == 2
    assert row["unqualified_item_count"] == 1
    assert "安全网挂设：unqualified" in row["content"]
    assert payload["safety_unqualified_inspection_count"] == 1
    assert "检查通过不代表隐患已整改" in payload["safety_traceability"]


def test_execution_evidence_safety_issue_explicit_link(client: TestClient, project_id: str) -> None:
    """显式 WBS 关联的隐患及其整改、复查记录通过执行证据接口返回。"""
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-SF-B")
    task = _task(client, project_id, plan_id, "SF-B", wbs["id"], start=0, end=10)
    inspection = _safety_inspection(client, project_id, wbs_task_id=wbs["id"])
    issue = _safety_issue(
        client, project_id, wbs_task_id=wbs["id"], inspection_id=inspection["id"]
    )
    rectification = _safety_rectification(client, project_id, issue["id"])
    payload = _safety_evidence(client, project_id, plan_id, task["id"])
    assert payload["safety_issue_count"] == 1
    row = payload["safety_issues"][0]
    assert row["issue_id"] == issue["id"]
    assert row["issue_code"] == issue["code"]
    assert row["title"] == "临边防护栏杆缺失"
    assert row["description"] == "防护栏杆缺失一段，安全网破损"
    assert row["severity"] == "major"
    assert row["location"] == "三层临边"
    assert row["status"] == "rectifying"
    assert row["responsible_unit"] == "土建一队"
    assert row["responsible_person"] == "张三"
    assert row["rectification_deadline"] == "2026-06-20"
    assert row["inspection_id"] == inspection["id"]
    assert row["inspection_code"] == inspection["code"]
    assert row["closed_by_review"] is False
    assert len(row["rectifications"]) == 1
    rec = row["rectifications"][0]
    assert rec["rectification_id"] == rectification["id"]
    assert rec["rectification_code"] == rectification["code"]
    assert rec["responsible_unit"] == "土建一队"
    assert rec["requirement"] == "补齐临边防护栏杆并更换破损安全网"
    assert rec["deadline"] == "2026-06-18"
    assert rec["status"] == "pending"
    assert row["reviews"] == []
    assert payload["safety_rectification_count"] == 1
    assert payload["safety_open_issue_count"] == 1
    assert payload["safety_closed_issue_count"] == 0
    assert "未闭环隐患" in payload["safety_traceability"]


def test_execution_evidence_safety_multi_inspections(client: TestClient, project_id: str) -> None:
    """同一任务多条安全检查记录逐条保留，不合并。"""
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-SF-C")
    task = _task(client, project_id, plan_id, "SF-C", wbs["id"], start=0, end=10)
    first = _safety_inspection(
        client,
        project_id,
        wbs_task_id=wbs["id"],
        title="日常巡查",
        type="daily",
        inspected_at=datetime(2026, 6, 1, 8, tzinfo=UTC).isoformat(),
        items=[{"name": "临边防护", "result": "qualified"}],
    )
    second = _safety_inspection(
        client,
        project_id,
        wbs_task_id=wbs["id"],
        title="专项检查",
        type="special",
        inspected_at=datetime(2026, 6, 2, 8, tzinfo=UTC).isoformat(),
        items=[{"name": "安全网", "result": "unqualified", "note": "破损"}],
    )
    payload = _safety_evidence(client, project_id, plan_id, task["id"])
    assert payload["safety_inspection_count"] == 2
    codes = [row["inspection_code"] for row in payload["safety_inspections"]]
    assert set(codes) == {first["code"], second["code"]}
    # 按检查时间倒序，最新在前
    assert codes[0] == second["code"]
    results = {row["inspection_code"]: row["result"] for row in payload["safety_inspections"]}
    assert results[first["code"]] == "qualified"
    assert results[second["code"]] == "unqualified"
    assert payload["safety_unqualified_inspection_count"] == 1


def test_execution_evidence_safety_multi_issues(client: TestClient, project_id: str) -> None:
    """同一任务多个隐患记录及其整改逐条保留。"""
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-SF-D")
    task = _task(client, project_id, plan_id, "SF-D", wbs["id"], start=0, end=10)
    first = _safety_issue(client, project_id, wbs_task_id=wbs["id"], title="临边防护缺失")
    second = _safety_issue(
        client,
        project_id,
        wbs_task_id=wbs["id"],
        title="配电箱未上锁",
        type="electric",
        severity="critical",
        location="二层配电间",
    )
    _safety_rectification(client, project_id, first["id"])
    _safety_rectification(
        client,
        project_id,
        second["id"],
        requirement="配电箱加锁并设置警示标识",
        responsible_unit="机电队",
    )
    payload = _safety_evidence(client, project_id, plan_id, task["id"])
    assert payload["safety_issue_count"] == 2
    titles = {row["title"] for row in payload["safety_issues"]}
    assert titles == {"临边防护缺失", "配电箱未上锁"}
    by_title = {row["title"]: row for row in payload["safety_issues"]}
    assert by_title["配电箱未上锁"]["severity"] == "critical"
    assert by_title["配电箱未上锁"]["location"] == "二层配电间"
    assert len(by_title["临边防护缺失"]["rectifications"]) == 1
    assert len(by_title["配电箱未上锁"]["rectifications"]) == 1
    assert payload["safety_rectification_count"] == 2
    assert payload["safety_open_issue_count"] == 2


def test_execution_evidence_safety_rectification_and_review_separate(
    client: TestClient, project_id: str
) -> None:
    """整改状态与复查结果分别展示：提交整改不等同复查通过。"""
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-SF-E")
    task = _task(client, project_id, plan_id, "SF-E", wbs["id"], start=0, end=10)
    submitted_issue = _safety_issue(client, project_id, wbs_task_id=wbs["id"], title="已提交未复查")
    rec = _safety_rectification(client, project_id, submitted_issue["id"])
    _safety_submit(client, project_id, rec["id"])
    closed_issue = _safety_issue(client, project_id, wbs_task_id=wbs["id"], title="已复查通过")
    closed_rec = _safety_rectification(client, project_id, closed_issue["id"])
    _safety_submit(client, project_id, closed_rec["id"])
    review = _safety_review(client, project_id, closed_issue["id"], "passed")
    payload = _safety_evidence(client, project_id, plan_id, task["id"])
    assert payload["safety_issue_count"] == 2
    assert payload["safety_submitted_rectification_count"] == 1
    assert payload["safety_passed_rectification_count"] == 1
    assert payload["safety_review_count"] == 1
    assert payload["safety_passed_review_count"] == 1
    assert payload["safety_closed_issue_count"] == 1
    assert payload["safety_open_issue_count"] == 1
    by_title = {row["title"]: row for row in payload["safety_issues"]}
    submitted_row = by_title["已提交未复查"]
    assert submitted_row["status"] == "pending_review"
    assert submitted_row["rectifications"][0]["status"] == "submitted"
    assert submitted_row["reviews"] == []
    assert submitted_row["closed_by_review"] is False
    closed_row = by_title["已复查通过"]
    assert closed_row["status"] == "closed"
    assert closed_row["rectifications"][0]["status"] == "passed"
    assert closed_row["rectifications"][0]["completed_at"] is not None
    assert len(closed_row["reviews"]) == 1
    assert closed_row["reviews"][0]["review_id"] == review["id"]
    assert closed_row["reviews"][0]["review_code"] == review["code"]
    assert closed_row["reviews"][0]["result"] == "passed"
    assert closed_row["reviews"][0]["opinion"] == "复查通过"
    assert closed_row["closed_by_review"] is True


def test_execution_evidence_safety_failed_review_not_closed(
    client: TestClient, project_id: str
) -> None:
    """复查不通过的隐患不显示为闭环。"""
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-SF-F")
    task = _task(client, project_id, plan_id, "SF-F", wbs["id"], start=0, end=10)
    issue = _safety_issue(client, project_id, wbs_task_id=wbs["id"])
    rec = _safety_rectification(client, project_id, issue["id"])
    _safety_submit(client, project_id, rec["id"])
    _safety_review(client, project_id, issue["id"], "failed")
    payload = _safety_evidence(client, project_id, plan_id, task["id"])
    row = payload["safety_issues"][0]
    assert row["status"] != "closed"
    assert row["closed_by_review"] is False
    assert row["reviews"][0]["result"] == "failed"
    assert payload["safety_passed_review_count"] == 0
    assert payload["safety_closed_issue_count"] == 0
    assert payload["safety_open_issue_count"] == 1


def test_execution_evidence_safety_wbs_isolation(client: TestClient, project_id: str) -> None:
    """同一项目不同 WBS 任务的安全记录互相隔离。"""
    plan_id = _plan(client, project_id)["id"]
    wbs_a = _wbs(client, project_id, "WBS-SF-G1")
    wbs_b = _wbs(client, project_id, "WBS-SF-G2")
    task_a = _task(client, project_id, plan_id, "SF-G1", wbs_a["id"], start=0, end=10)
    task_b = _task(client, project_id, plan_id, "SF-G2", wbs_b["id"], start=0, end=10)
    inspection_a = _safety_inspection(
        client, project_id, wbs_task_id=wbs_a["id"], title="A 任务检查"
    )
    inspection_b = _safety_inspection(
        client, project_id, wbs_task_id=wbs_b["id"], title="B 任务检查"
    )
    _safety_issue(client, project_id, wbs_task_id=wbs_a["id"], title="A 任务隐患")
    _safety_issue(client, project_id, wbs_task_id=wbs_b["id"], title="B 任务隐患")
    payload_a = _safety_evidence(client, project_id, plan_id, task_a["id"])
    payload_b = _safety_evidence(client, project_id, plan_id, task_b["id"])
    assert [row["inspection_code"] for row in payload_a["safety_inspections"]] == [
        inspection_a["code"]
    ]
    assert [row["title"] for row in payload_a["safety_issues"]] == ["A 任务隐患"]
    assert [row["inspection_code"] for row in payload_b["safety_inspections"]] == [
        inspection_b["code"]
    ]
    assert [row["title"] for row in payload_b["safety_issues"]] == ["B 任务隐患"]


def test_execution_evidence_safety_project_isolation(
    client: TestClient, project_id: str, other_project_id: str
) -> None:
    """不同项目的安全记录互相隔离。"""
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-SF-H")
    task = _task(client, project_id, plan_id, "SF-H", wbs["id"], start=0, end=10)
    other_wbs = _wbs(client, other_project_id, "WBS-SF-H2")
    _safety_inspection(client, other_project_id, wbs_task_id=other_wbs["id"])
    _safety_issue(client, other_project_id, wbs_task_id=other_wbs["id"])
    payload = _safety_evidence(client, project_id, plan_id, task["id"])
    assert payload["safety_inspection_count"] == 0
    assert payload["safety_issue_count"] == 0
    assert payload["safety_inspections"] == []
    assert payload["safety_issues"] == []
    assert "未找到关联 WBS 任务" in payload["safety_traceability"]
    # 其他项目任务不可通过本项目计划访问
    response = client.get(
        _url(project_id, f"/plans/{plan_id}/tasks/{task['id']}/execution-evidence")
    )
    assert response.status_code == 200
    assert response.json()["data"]["project_id"] == project_id


def test_safety_inspection_reject_missing_wbs(client: TestClient, project_id: str) -> None:
    """不存在的 WBS 任务拒绝安全检查关联，且不留下部分记录。"""
    before = _safety_snapshot(client, project_id)
    response = client.post(
        _safety_url(project_id, "/inspections"),
        json={
            "title": "非法关联检查",
            "type": "daily",
            "inspector": "安全员",
            "inspected_at": datetime(2026, 6, 1, 9, tzinfo=UTC).isoformat(),
            "items": [{"name": "临边防护", "result": "qualified"}],
            "wbs_task_id": "wbs-not-exist-038",
        },
    )
    # WBS 只读校验经 task_repository.get 抛出 NotFoundError，API 统一返回 404
    assert response.status_code == 404
    assert "WBS" in response.text
    assert _safety_snapshot(client, project_id) == before


def test_safety_issue_reject_missing_wbs(client: TestClient, project_id: str) -> None:
    """不存在的 WBS 任务拒绝隐患关联，且不留下部分记录。"""
    before = _safety_snapshot(client, project_id)
    response = client.post(
        _safety_url(project_id, "/issues"),
        json={
            "title": "非法关联隐患",
            "type": "fall",
            "severity": "minor",
            "location": "三层",
            "responsible_unit": "土建一队",
            "responsible_person": "张三",
            "rectification_deadline": "2026-06-20",
            "wbs_task_id": "wbs-not-exist-038",
        },
    )
    # WBS 只读校验经 task_repository.get 抛出 NotFoundError，API 统一返回 404
    assert response.status_code == 404
    assert "WBS" in response.text
    assert _safety_snapshot(client, project_id) == before


def test_safety_records_reject_cross_project_wbs(
    client: TestClient, project_id: str, other_project_id: str
) -> None:
    """跨项目 WBS 任务拒绝安全检查与隐患关联。"""
    other_wbs = _wbs(client, other_project_id, "WBS-SF-I2")
    inspection = client.post(
        _safety_url(project_id, "/inspections"),
        json={
            "title": "跨项目检查",
            "type": "daily",
            "inspector": "安全员",
            "inspected_at": datetime(2026, 6, 1, 9, tzinfo=UTC).isoformat(),
            "items": [{"name": "临边防护", "result": "qualified"}],
            "wbs_task_id": other_wbs["id"],
        },
    )
    assert inspection.status_code == 404
    assert "WBS" in inspection.text
    issue = client.post(
        _safety_url(project_id, "/issues"),
        json={
            "title": "跨项目隐患",
            "type": "fall",
            "severity": "minor",
            "location": "三层",
            "responsible_unit": "土建一队",
            "responsible_person": "张三",
            "rectification_deadline": "2026-06-20",
            "wbs_task_id": other_wbs["id"],
        },
    )
    assert issue.status_code == 404
    assert "WBS" in issue.text
    assert _safety_snapshot(client, project_id)["inspections"] == []
    assert _safety_snapshot(client, project_id)["issues"] == []


def test_execution_evidence_safety_legacy_without_wbs(client: TestClient, project_id: str) -> None:
    """旧记录未填写 WBS 时兼容，且不归入任何计划任务。"""
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-SF-J")
    task = _task(client, project_id, plan_id, "SF-J", wbs["id"], start=0, end=10)
    inspection = _safety_inspection(client, project_id)
    issue = _safety_issue(client, project_id)
    assert inspection["wbs_task_id"] is None
    assert issue["wbs_task_id"] is None
    payload = _safety_evidence(client, project_id, plan_id, task["id"])
    assert payload["safety_inspection_count"] == 0
    assert payload["safety_issue_count"] == 0


def test_execution_evidence_safety_unlinked_not_attributed(
    client: TestClient, project_id: str
) -> None:
    """未关联 WBS 的记录不按检查名称、隐患描述、责任班组或区域错误归属。"""
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-SF-K")
    task = _task(client, project_id, plan_id, "SF-K", wbs["id"], start=0, end=10)
    _safety_inspection(
        client,
        project_id,
        title="主体结构安全综合检查",
        area="主体结构区",
        location="三层东侧",
    )
    _safety_issue(
        client,
        project_id,
        title="临边防护栏杆缺失",
        location="三层临边",
        responsible_unit="一公司",
    )
    payload = _safety_evidence(client, project_id, plan_id, task["id"])
    assert payload["safety_inspection_count"] == 0
    assert payload["safety_issue_count"] == 0
    assert "缺少记录不代表该任务安全合格" in payload["safety_traceability"]


def test_execution_evidence_safety_lookup_failure_not_faked(project_id: str) -> None:
    """安全检查与隐患整改查询异常时向上抛出，不伪装为空记录或检查通过。"""

    def _broken(project: str, wbs_task_id: str) -> Any:
        raise RuntimeError("安全仓储不可用")

    repo, plan_id, task_id = _testing_repo(project_id, safety_lookup=_broken)
    with pytest.raises(RuntimeError, match="安全仓储不可用"):
        repo.execution_evidence(project_id, plan_id, task_id)


def test_execution_evidence_safety_capability_missing(project_id: str) -> None:
    """安全检查证据查询能力未接入时明确说明原因。"""
    repo, plan_id, task_id = _testing_repo(project_id)
    evidence = repo.execution_evidence(project_id, plan_id, task_id)
    assert evidence.safety_inspection_count == 0
    assert evidence.safety_issues == []
    assert "查询能力未接入" in evidence.safety_traceability


def test_execution_evidence_safety_read_only(client: TestClient, project_id: str) -> None:
    """查询前后安全检查、隐患、整改与复查记录均不变。"""
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-SF-L")
    task = _task(client, project_id, plan_id, "SF-L", wbs["id"], start=0, end=10)
    _safety_inspection(client, project_id, wbs_task_id=wbs["id"])
    issue = _safety_issue(client, project_id, wbs_task_id=wbs["id"])
    rec = _safety_rectification(client, project_id, issue["id"])
    _safety_submit(client, project_id, rec["id"])
    before = _safety_snapshot(client, project_id)
    payload = _safety_evidence(client, project_id, plan_id, task["id"])
    assert payload["safety_inspection_count"] == 1
    assert payload["safety_issue_count"] == 1
    after = _safety_snapshot(client, project_id)
    assert after == before
    # 隐患仍处于待复查，未被查询自动关闭
    issue_after = _data(client.get(_safety_url(project_id, f"/issues/{issue['id']}")))
    assert issue_after["status"] == "pending_review"


def test_execution_evidence_safety_open_issue_not_closed(
    client: TestClient, project_id: str
) -> None:
    """未整改完成的隐患不显示为已闭环，也不计入已复查通过。"""
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-SF-M")
    task = _task(client, project_id, plan_id, "SF-M", wbs["id"], start=0, end=10)
    issue = _safety_issue(client, project_id, wbs_task_id=wbs["id"])
    _safety_rectification(client, project_id, issue["id"])
    payload = _safety_evidence(client, project_id, plan_id, task["id"])
    row = payload["safety_issues"][0]
    assert row["status"] == "rectifying"
    assert row["closed_at"] is None
    assert row["closed_by_review"] is False
    assert row["rectifications"][0]["status"] == "pending"
    assert row["rectifications"][0]["completed_at"] is None
    assert payload["safety_closed_issue_count"] == 0
    assert payload["safety_passed_review_count"] == 0


def test_execution_evidence_safety_json_response(client: TestClient, project_id: str) -> None:
    """真实 TestClient 调用执行证据接口，校验最终 JSON 中的安全证据分区。"""
    plan_id = _plan(client, project_id)["id"]
    wbs = _wbs(client, project_id, "WBS-SF-N")
    task = _task(client, project_id, plan_id, "SF-N", wbs["id"], start=0, end=10)
    inspection = _safety_inspection(client, project_id, wbs_task_id=wbs["id"])
    issue = _safety_issue(
        client, project_id, wbs_task_id=wbs["id"], inspection_id=inspection["id"]
    )
    rec = _safety_rectification(client, project_id, issue["id"])
    _safety_submit(client, project_id, rec["id"])
    _safety_review(client, project_id, issue["id"], "passed")
    response = _evidence(client, project_id, plan_id, task["id"])
    assert response.status_code == 200
    body = response.json()
    assert body["notice"]
    data = body["data"]
    assert data["project_id"] == project_id
    assert data["plan_id"] == plan_id
    assert data["task_id"] == task["id"]
    assert data["safety_inspection_count"] == 1
    assert data["safety_issue_count"] == 1
    assert data["safety_closed_issue_count"] == 1
    assert data["safety_review_count"] == 1
    assert data["safety_passed_review_count"] == 1
    inspection_json = data["safety_inspections"][0]
    assert inspection_json["inspection_code"] == inspection["code"]
    issue_json = data["safety_issues"][0]
    assert issue_json["issue_code"] == issue["code"]
    assert issue_json["rectifications"][0]["rectification_code"] == rec["code"]
    assert issue_json["reviews"][0]["result"] == "passed"
    assert issue_json["closed_by_review"] is True
    assert "safety_traceability" in data
    # 既有 032—037 分区字段保持存在
    for key in (
        "logs",
        "progress_records",
        "testing_plans",
        "material_logs",
        "equipment_records",
        "labor_records",
    ):
        assert key in data
