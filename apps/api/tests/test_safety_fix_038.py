"""P1-INTEGRATION-038-FIX-01：安全检查转隐患的 WBS 锁外校验专项测试。

用可观测的锁探针（WBS lookup 回调内由独立线程非阻塞获取仓储锁）与真实并发，验证
`convert_inspection()` 与 `create_issue()` 的 WBS lookup 在仓储锁外执行。
"""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError
from app.main import create_app
from app.modules.safety import (
    InMemorySafetyRepository,
    InspectionConvertInput,
    InspectionInput,
    InspectionItemInput,
    IssueInput,
)

BASE = "/api/v1/projects"


@pytest.fixture()
def client() -> TestClient:
    get_settings.cache_clear()
    return TestClient(create_app())


def _data(response: Any, status_code: int = 200) -> Any:
    assert response.status_code == status_code, response.text
    body = response.json()
    assert "data" in body, response.text
    return body["data"]


def _days(offset: int) -> date:
    return (datetime.now(UTC) + timedelta(days=offset)).date()


class _WbsTask:
    def __init__(self, task_id: str, project_id: str) -> None:
        self.id = task_id
        self.project_id = project_id


class _LockProbeRepository(InMemorySafetyRepository):
    """锁探针仓储：记录每次 WBS lookup 时仓储锁是否可被独立线程获取。

    仓储使用 `threading.RLock`，同线程可重入获取，因此在 lookup 回调中由当前
    线程获取锁无法区分锁内/锁外。探针改为另起独立线程，用 `acquire(blocking=False)`
    尝试获取仓储锁：若 lookup 在锁内执行，持锁线程无法被抢占，独立线程获取失败，
    `in_lock` 为 True；锁外执行时独立线程立即可得锁，`in_lock` 为 False。
    独立线程取得锁后立即释放，不修改任何仓储数据。
    """

    def __init__(self, tasks: dict[str, str]) -> None:
        self.calls: list[tuple[str, str, bool]] = []
        self._tasks = tasks
        self._raise_error = False
        super().__init__(wbs_lookup=self._probe_lookup)

    def probe_lock_from_other_thread(self) -> bool:
        """由独立线程非阻塞探测仓储锁：返回 True 表示锁被占用。"""
        result: dict[str, bool] = {}

        def probe() -> None:
            acquired = self._lock.acquire(blocking=False)
            result["acquired"] = acquired
            if acquired:
                self._lock.release()

        thread = threading.Thread(target=probe, name="safety-lock-probe")
        thread.start()
        thread.join(timeout=5)
        assert not thread.is_alive(), "锁探针线程未能在 5 秒内结束"
        return not result["acquired"]

    def _probe_lookup(self, project_id: str, task_id: str) -> Any:
        in_lock = self.probe_lock_from_other_thread()
        self.calls.append((project_id, task_id, in_lock))
        if self._raise_error:
            raise RuntimeError("WBS 仓储不可用")
        owner = self._tasks.get(task_id)
        if owner is None or owner != project_id:
            raise NotFoundError("WBS 任务不存在")
        return _WbsTask(task_id, owner)


def test_probe_detects_lock_held_inside_repository_lock() -> None:
    """探针自检：在仓储锁内调用探针时必须识别锁被占用，证明探针有效。"""
    repo = _LockProbeRepository({"wbs-1": "p1"})
    # 锁外：独立线程可取得锁
    assert repo.probe_lock_from_other_thread() is False
    with repo._lock:
        # 锁内：持锁线程是当前线程，RLock 同线程可重入，独立线程必须获取失败
        assert repo.probe_lock_from_other_thread() is True
    assert repo.probe_lock_from_other_thread() is False


def test_probe_flags_lookup_inside_lock() -> None:
    """探针自检：人为在仓储锁内触发 lookup 时，记录必须标记为锁内执行。"""
    repo = _LockProbeRepository({"wbs-1": "p1"})
    with repo._lock:
        repo._probe_lookup("p1", "wbs-1")
    assert repo.calls == [("p1", "wbs-1", True)]


def _inspection_input(**extra: Any) -> InspectionInput:
    payload: dict[str, Any] = {
        "title": "锁外校验专项检查",
        "type": "comprehensive",
        "area": "基坑区",
        "location": "东侧边坡",
        "inspector": "王五",
        "inspected_at": datetime.now(UTC),
        "items": [
            InspectionItemInput(name="临边防护", result="unqualified", note="防护缺失"),
            InspectionItemInput(name="边坡排水", result="unqualified", note="排水沟堵塞"),
        ],
    }
    payload.update(extra)
    return InspectionInput(**payload)


def _convert_input(item_ids: list[str], **extra: Any) -> InspectionConvertInput:
    payload: dict[str, Any] = {
        "title": "转换隐患",
        "item_ids": item_ids,
        "type": "fall",
        "severity": "major",
        "responsible_unit": "土建一队",
        "responsible_person": "张三",
        "rectification_deadline": _days(3),
    }
    payload.update(extra)
    return InspectionConvertInput(**payload)


def _issue_count(repo: InMemorySafetyRepository, project_id: str) -> int:
    return len(repo.list_issues(project_id))


def test_convert_wbs_lookup_runs_outside_lock() -> None:
    """锁探针证明转换流程的 WBS lookup 在仓储锁外执行。"""
    repo = _LockProbeRepository({"wbs-1": "p1"})
    inspection = repo.create_inspection("p1", _inspection_input(wbs_task_id="wbs-1"))
    failed = [item.id for item in inspection.items if item.result == "unqualified"]
    repo.convert_inspection("p1", inspection.id, _convert_input(failed[:1]))
    assert repo.calls, "WBS lookup 未被调用"
    assert all(not in_lock for _, _, in_lock in repo.calls), repo.calls
    assert repo.calls[-1][:2] == ("p1", "wbs-1")


def test_create_issue_wbs_lookup_runs_outside_lock() -> None:
    """隐患登记的 WBS lookup 同样在仓储锁外执行。"""
    repo = _LockProbeRepository({"wbs-1": "p1"})
    repo.create_issue(
        "p1",
        IssueInput(
            title="直接登记隐患",
            type="fall",
            severity="minor",
            location="三层",
            responsible_unit="土建一队",
            responsible_person="张三",
            rectification_deadline=_days(3),
            wbs_task_id="wbs-1",
        ),
    )
    assert repo.calls and all(not in_lock for _, _, in_lock in repo.calls)


def test_convert_rejects_missing_wbs() -> None:
    """不存在的 WBS 任务拒绝转换，且不产生隐患。"""
    repo = _LockProbeRepository({"wbs-1": "p1"})
    inspection = repo.create_inspection("p1", _inspection_input(wbs_task_id="wbs-1"))
    failed = [item.id for item in inspection.items if item.result == "unqualified"]
    before = _issue_count(repo, "p1")
    with pytest.raises(NotFoundError):
        repo.convert_inspection(
            "p1", inspection.id, _convert_input(failed[:1], wbs_task_id="wbs-missing")
        )
    assert _issue_count(repo, "p1") == before
    assert repo.get_inspection("p1", inspection.id).issue_count == 0


def test_convert_rejects_cross_project_wbs() -> None:
    """跨项目 WBS 任务拒绝转换，且不产生隐患。"""
    repo = _LockProbeRepository({"wbs-1": "p1", "wbs-2": "p2"})
    inspection = repo.create_inspection("p1", _inspection_input(wbs_task_id="wbs-1"))
    failed = [item.id for item in inspection.items if item.result == "unqualified"]
    with pytest.raises(NotFoundError):
        repo.convert_inspection(
            "p1", inspection.id, _convert_input(failed[:1], wbs_task_id="wbs-2")
        )
    assert _issue_count(repo, "p1") == 0
    assert repo.calls[-1][:2] == ("p1", "wbs-2")


def test_convert_wbs_lookup_error_writes_nothing() -> None:
    """WBS lookup 异常时不产生隐患记录，异常直接向上抛出。"""
    repo = _LockProbeRepository({"wbs-1": "p1"})
    inspection = repo.create_inspection("p1", _inspection_input(wbs_task_id="wbs-1"))
    failed = [item.id for item in inspection.items if item.result == "unqualified"]
    repo._raise_error = True
    with pytest.raises(RuntimeError, match="WBS 仓储不可用"):
        repo.convert_inspection("p1", inspection.id, _convert_input(failed))
    assert _issue_count(repo, "p1") == 0
    assert repo.get_inspection("p1", inspection.id).issue_count == 0


def test_convert_failure_leaves_no_partial_write() -> None:
    """多检查项转换失败时不产生部分隐患与部分计数。"""
    repo = _LockProbeRepository({"wbs-1": "p1"})
    inspection = repo.create_inspection("p1", _inspection_input(wbs_task_id="wbs-1"))
    failed = [item.id for item in inspection.items if item.result == "unqualified"]
    with pytest.raises(BusinessRuleError):
        repo.convert_inspection(
            "p1",
            inspection.id,
            _convert_input(failed, hazard_id="hazard-missing"),
        )
    assert _issue_count(repo, "p1") == 0
    assert repo.get_inspection("p1", inspection.id).issue_count == 0


def test_convert_concurrent_no_duplicate_issues() -> None:
    """并发重复转换（同幂等键）不产生重复隐患。"""
    repo = _LockProbeRepository({"wbs-1": "p1"})
    inspection = repo.create_inspection("p1", _inspection_input(wbs_task_id="wbs-1"))
    failed = [item.id for item in inspection.items if item.result == "unqualified"]

    def convert(_: int) -> int:
        created = repo.convert_inspection(
            "p1", inspection.id, _convert_input(failed, idempotency_key="conv-key")
        )
        return len(created)

    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(convert, range(6)))
    issues = repo.list_issues("p1")
    assert len(issues) == len(failed)
    assert all(not in_lock for _, _, in_lock in repo.calls)


def test_convert_rejects_wbs_rebound_between_lock_phases() -> None:
    """锁外校验后检查记录 WBS 关联被改写时拒绝转换，不静默使用旧结果。"""
    repo = _LockProbeRepository({"wbs-1": "p1", "wbs-9": "p1"})
    inspection = repo.create_inspection("p1", _inspection_input(wbs_task_id="wbs-1"))
    failed = [item.id for item in inspection.items if item.result == "unqualified"]

    original = repo._resolve_wbs

    def resolve_then_rebind(project_id: str, task_id: str | None) -> str | None:
        resolved = original(project_id, task_id)
        with repo._lock:
            current = repo.get_inspection(project_id, inspection.id)
            repo._ins(project_id)[inspection.id] = current.model_copy(
                update={"wbs_task_id": "wbs-9"}
            )
        return resolved

    repo._resolve_wbs = resolve_then_rebind  # type: ignore[method-assign]
    with pytest.raises(ConflictError):
        repo.convert_inspection("p1", inspection.id, _convert_input(failed))
    assert _issue_count(repo, "p1") == 0


def test_convert_keeps_inspection_wbs_when_not_overridden() -> None:
    """转换未显式指定 WBS 时，隐患保留原检查记录的 WBS 关联。"""
    repo = _LockProbeRepository({"wbs-1": "p1"})
    inspection = repo.create_inspection("p1", _inspection_input(wbs_task_id="wbs-1"))
    failed = [item.id for item in inspection.items if item.result == "unqualified"]
    created = repo.convert_inspection("p1", inspection.id, _convert_input(failed))
    assert len(created) == len(failed)
    assert {row.wbs_task_id for row in created} == {"wbs-1"}


def test_convert_legacy_inspection_without_wbs() -> None:
    """旧检查记录未关联 WBS 时转换兼容，隐患 wbs_task_id 为空且不调用 lookup。"""
    repo = _LockProbeRepository({"wbs-1": "p1"})
    inspection = repo.create_inspection("p1", _inspection_input())
    failed = [item.id for item in inspection.items if item.result == "unqualified"]
    created = repo.convert_inspection("p1", inspection.id, _convert_input(failed))
    assert {row.wbs_task_id for row in created} == {None}
    assert repo.calls == []


def test_create_issue_locked_rejects_unverified_wbs() -> None:
    """锁内实现拒绝未经锁外校验的写入，防止调用方伪造已校验状态。"""
    repo = _LockProbeRepository({"wbs-1": "p1"})
    with pytest.raises(BusinessRuleError, match="仓储锁外"):
        with repo._lock:
            repo._create_issue_locked(
                "p1",
                IssueInput(
                    title="绕过校验",
                    type="fall",
                    severity="minor",
                    location="三层",
                    responsible_unit="土建一队",
                    responsible_person="张三",
                    rectification_deadline=_days(3),
                    wbs_task_id="wbs-1",
                ),
            )
    assert _issue_count(repo, "p1") == 0


def test_convert_through_api_keeps_wbs_link(client: TestClient) -> None:
    """真实 TestClient 校验转换流程保持兼容，生成的隐患保留原检查的 WBS 关联。"""
    project = str(
        _data(client.post(BASE, json={"code": "P-SAF-FIX-038", "name": "FIX-038 项目"}), 201)["id"]
    )
    wbs = _data(
        client.post(
            f"{BASE}/{project}/wbs",
            json={
                "code": "WBS-FIX-038",
                "name": "FIX-038 WBS",
                "planned_start": _days(0).isoformat(),
                "planned_end": _days(10).isoformat(),
            },
        ),
        201,
    )
    inspection = _data(
        client.post(
            f"{BASE}/{project}/safety/inspections",
            json={
                "title": "锁外校验转换检查",
                "type": "comprehensive",
                "area": "基坑区",
                "location": "东侧边坡",
                "inspector": "王五",
                "inspected_at": datetime.now(UTC).isoformat(),
                "items": [
                    {"name": "临边防护", "result": "unqualified", "note": "防护缺失"},
                    {"name": "边坡排水", "result": "unqualified", "note": "排水沟堵塞"},
                ],
                "wbs_task_id": wbs["id"],
            },
        ),
        201,
    )
    failed = [item["id"] for item in inspection["items"] if item["result"] == "unqualified"]
    created = _data(
        client.post(
            f"{BASE}/{project}/safety/inspections/{inspection['id']}/issues",
            json={
                "title": "转换隐患",
                "item_ids": failed,
                "type": "fall",
                "severity": "major",
                "responsible_unit": "土建一队",
                "responsible_person": "张三",
                "rectification_deadline": _days(3).isoformat(),
                "idempotency_key": "api-conv-038",
            },
        )
    )
    assert len(created) == 2
    assert {row["wbs_task_id"] for row in created} == {wbs["id"]}
    assert {row["inspection_id"] for row in created} == {inspection["id"]}
    assert {row["status"] for row in created} == {"pending_rectification"}
    refreshed = _data(client.get(f"{BASE}/{project}/safety/inspections/{inspection['id']}"))
    assert refreshed["issue_count"] == 2
    # 重复提交同幂等键不新增隐患
    again = _data(
        client.post(
            f"{BASE}/{project}/safety/inspections/{inspection['id']}/issues",
            json={
                "title": "转换隐患",
                "item_ids": failed,
                "type": "fall",
                "severity": "major",
                "responsible_unit": "土建一队",
                "responsible_person": "张三",
                "rectification_deadline": _days(3).isoformat(),
                "idempotency_key": "api-conv-038",
            },
        )
    )
    assert {row["id"] for row in again} == {row["id"] for row in created}
    listing = _data(client.get(f"{BASE}/{project}/safety/issues", params={"limit": 100}))
    assert len(listing) == 2
    # 不存在的 WBS 任务拒绝转换
    rejected = client.post(
        f"{BASE}/{project}/safety/inspections/{inspection['id']}/issues",
        json={
            "title": "非法转换",
            "item_ids": failed[:1],
            "type": "fall",
            "severity": "major",
            "responsible_unit": "土建一队",
            "responsible_person": "张三",
            "rectification_deadline": _days(3).isoformat(),
            "wbs_task_id": "wbs-not-exist-038",
        },
    )
    assert rejected.status_code == 404, rejected.text
    assert len(_data(client.get(f"{BASE}/{project}/safety/issues", params={"limit": 100}))) == 2
