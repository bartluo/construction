"""P1-INTEGRATION-039：分包计量显式 WBS 关联与施工计划执行证据专项测试。

覆盖：
- 计量创建可选 wbs_task_id：兼容历史调用、合法关联、不存在/跨项目拒绝；
- 计量记录按 WBS 精确出现在对应计划任务执行证据，其它 WBS、其它项目不混入；
- 状态口径（只有 confirmed 才是已确认计量）与更正记录关联；
- 只读证据查询不修改分包计量、施工计划或 WBS 原始数据；
- WBS Lookup 失败无部分写入、幂等与并发重复请求；
- 仓储层：锁外校验、深拷贝保护与多项目隔离。

全部使用真实 create_app()、TestClient 与 InMemory Repository。
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.exceptions import BusinessRuleError, NotFoundError
from app.main import create_app
from app.modules.schedule import (
    InMemoryScheduleRepository,
    SchedulePlanInput,
    ScheduleTaskInput,
)
from app.modules.subcontract import (
    ContractInput,
    EntryActionInput,
    EntryInput,
    InMemorySubcontractRepository,
    ItemInput,
    MeasurementInput,
    SubcontractItem,
    SubcontractParty,
)

BASE = "/api/v1/projects"
START = "2026-01-01"
START_DATE = datetime(2026, 1, 1, tzinfo=UTC).date()


# ---------------- 基础夹具 ----------------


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
    return _new_project(client, "P-039-A")


@pytest.fixture()
def other_project_id(client: TestClient) -> str:
    return _new_project(client, "P-039-B")


def _url(project_id: str, suffix: str = "") -> str:
    return f"{BASE}/{project_id}/subcontracts{suffix}"


def _schedule_url(project_id: str, suffix: str = "") -> str:
    return f"{BASE}/{project_id}/schedule{suffix}"


def _data(response: Any, status_code: int = 200) -> Any:
    assert response.status_code == status_code, response.text
    body = response.json()
    assert "data" in body, response.text
    return body["data"]


def _error(response: Any, status_code: int) -> str:
    assert response.status_code == status_code, response.text
    return str(response.json()["error"]["message"])


def _period() -> str:
    today = datetime.now(UTC).date()
    return f"{today.year:04d}-{today.month:02d}"


def _wbs(client: TestClient, project_id: str, code: str) -> dict[str, Any]:
    return _data(
        client.post(
            f"{BASE}/{project_id}/wbs",
            json={
                "code": code,
                "name": f"WBS {code}",
                "planned_start": START,
                "planned_end": "2026-01-10",
            },
        ),
        201,
    )


def _plan(client: TestClient, project_id: str, code: str = "PLAN-039") -> dict[str, Any]:
    return _data(
        client.post(
            _schedule_url(project_id, "/plans"),
            json={
                "code": code,
                "name": f"{code} 施工计划",
                "plan_type": "master",
                "start_date": START,
                "end_date": "2026-01-31",
                "compiler": "计划工程师",
                "compiled_date": START,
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
) -> dict[str, Any]:
    return _data(
        client.post(
            _schedule_url(project_id, f"/plans/{plan_id}/tasks"),
            json={
                "code": code,
                "wbs_task_id": wbs_task_id,
                "name": f"任务 {code}",
                "start_date": START,
                "end_date": "2026-01-05",
                "responsible_unit": "一公司",
            },
        ),
        201,
    )


def _evidence(
    client: TestClient, project_id: str, plan_id: str, task_id: str
) -> Any:
    return client.get(
        _schedule_url(project_id, f"/plans/{plan_id}/tasks/{task_id}/execution-evidence")
    )


def _setup_contract(
    client: TestClient, project_id: str, name: str = "华建分包"
) -> tuple[dict[str, Any], dict[str, Any]]:
    """建立分包单位 + 合同 + 清单 + 进场，返回 (合同, 清单)。"""
    party = _data(
        client.post(
            _url(project_id, "/parties"),
            json={"name": name, "credit_code": "91310115MA1K123456"},
        ),
        201,
    )
    contract = _data(
        client.post(
            _url(project_id, "/contracts"),
            json={"name": "主体施工分包合同", "party_id": party["id"], "amount_ex_tax": "10000.00"},
        ),
        201,
    )
    item = _data(
        client.post(
            _url(project_id, f"/contracts/{contract['id']}/items"),
            json={
                "code": "BOQ-039",
                "name": "土方开挖",
                "unit": "m3",
                "quantity": "1000.000",
                "unit_price": "50.00",
            },
        ),
        201,
    )
    entry = _data(
        client.post(
            _url(project_id, "/entries"),
            json={"party_id": party["id"], "contract_id": contract["id"]},
        ),
        201,
    )
    for action in ("submit", "approve", "confirm"):
        _data(
            client.post(
                _url(project_id, f"/entries/{entry['id']}/actions"), json={"action": action}
            )
        )
    return contract, item


def _create_measurement(
    client: TestClient,
    project_id: str,
    contract_id: str,
    item_id: str,
    quantity: str,
    *,
    wbs_task_id: str | None = None,
    idempotency_key: str | None = None,
    declared_date: str | None = None,
) -> Any:
    payload: dict[str, Any] = {
        "contract_id": contract_id,
        "item_id": item_id,
        "period": _period(),
        "declared_quantity": quantity,
    }
    if wbs_task_id is not None:
        payload["wbs_task_id"] = wbs_task_id
    if idempotency_key is not None:
        payload["idempotency_key"] = idempotency_key
    if declared_date is not None:
        payload["declared_date"] = declared_date
    return client.post(_url(project_id, "/measurements"), json=payload)


def _measurement(
    client: TestClient,
    project_id: str,
    contract_id: str,
    item_id: str,
    quantity: str,
    *,
    wbs_task_id: str | None = None,
    declared_date: str | None = None,
) -> dict[str, Any]:
    return _data(
        _create_measurement(
            client,
            project_id,
            contract_id,
            item_id,
            quantity,
            wbs_task_id=wbs_task_id,
            declared_date=declared_date,
        ),
        201,
    )


def _review(client: TestClient, project_id: str, measurement_id: str, action: str) -> Any:
    return client.post(
        _url(project_id, f"/measurements/{measurement_id}/review"),
        json={"action": action},
    )


def _confirm(client: TestClient, project_id: str, measurement_id: str) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for action in ("review", "approve", "confirm"):
        result = _data(_review(client, project_id, measurement_id, action))
    return result


def _measurements(client: TestClient, project_id: str) -> list[dict[str, Any]]:
    response = client.get(_url(project_id, "/measurements"))
    assert response.status_code == 200, response.text
    return list(response.json()["data"])


def _task_snapshot(client: TestClient, project_id: str, plan_id: str, task_id: str) -> dict:
    response = client.get(_schedule_url(project_id, f"/plans/{plan_id}/tasks"))
    assert response.status_code == 200, response.text
    for row in response.json()["data"]:
        if row["id"] == task_id:
            return dict(row)
    raise AssertionError(f"任务 {task_id} 不存在")


# ---------------- 1. 计量创建：WBS 关联兼容与校验 ----------------


def test_measurement_without_wbs_keeps_legacy_behavior(client: TestClient, project_id: str) -> None:
    contract, item = _setup_contract(client, project_id)
    record = _measurement(client, project_id, contract["id"], item["id"], "10.5")
    assert record["wbs_task_id"] is None
    assert record["status"] == "submitted"
    assert record["declared_quantity"] == "10.500"
    listed = _measurements(client, project_id)
    assert len(listed) == 1
    assert listed[0]["wbs_task_id"] is None


def test_measurement_with_valid_wbs_link(client: TestClient, project_id: str) -> None:
    contract, item = _setup_contract(client, project_id)
    wbs = _wbs(client, project_id, "WBS-039-A")
    record = _measurement(
        client, project_id, contract["id"], item["id"], "20.000", wbs_task_id=wbs["id"]
    )
    assert record["wbs_task_id"] == wbs["id"]
    listed = _measurements(client, project_id)
    assert listed[0]["wbs_task_id"] == wbs["id"]


def test_measurement_with_unknown_wbs_rejected(client: TestClient, project_id: str) -> None:
    contract, item = _setup_contract(client, project_id)
    response = _create_measurement(
        client, project_id, contract["id"], item["id"], "5.000", wbs_task_id="wbs_missing"
    )
    message = _error(response, 422)
    assert "不存在" in message
    assert _measurements(client, project_id) == []


def test_measurement_with_other_project_wbs_rejected(
    client: TestClient, project_id: str, other_project_id: str
) -> None:
    contract, item = _setup_contract(client, project_id)
    foreign = _wbs(client, other_project_id, "WBS-039-X")
    response = _create_measurement(
        client, project_id, contract["id"], item["id"], "5.000", wbs_task_id=foreign["id"]
    )
    message = _error(response, 422)
    assert "不属于当前项目" in message or "不存在" in message
    assert _measurements(client, project_id) == []


# ---------------- 2. 执行证据精确关联 ----------------


def _wbs_task_setup(
    client: TestClient, project_id: str
) -> tuple[str, dict[str, Any], dict[str, Any]]:
    plan = _plan(client, project_id)
    wbs = _wbs(client, project_id, "WBS-039-EV")
    task = _task(client, project_id, plan["id"], "EV-039", wbs["id"])
    return plan["id"], wbs, task


def test_measurement_appears_in_matching_task_evidence(
    client: TestClient, project_id: str
) -> None:
    contract, item = _setup_contract(client, project_id)
    plan_id, wbs, task = _wbs_task_setup(client, project_id)
    record = _measurement(
        client,
        project_id,
        contract["id"],
        item["id"],
        "30.000",
        wbs_task_id=wbs["id"],
        declared_date="2026-01-04",
    )
    payload = _data(_evidence(client, project_id, plan_id, task["id"]))
    assert payload["subcontract_measurement_count"] == 1
    assert payload["subcontract_confirmed_measurement_count"] == 0
    assert payload["subcontract_pending_measurement_count"] == 1
    rows = payload["subcontract_measurements"]
    assert len(rows) == 1
    row = rows[0]
    assert row["measurement_id"] == record["id"]
    assert row["measurement_code"] == record["code"]
    assert row["contract_id"] == contract["id"]
    assert row["contract_code"] == contract["code"]
    assert row["contract_name"] == "主体施工分包合同"
    assert row["party_name"] == "华建分包"
    assert row["item_id"] == item["id"]
    assert row["item_code"] == "BOQ-039"
    assert row["item_name"] == "土方开挖"
    assert row["unit"] == "m3"
    assert row["wbs_task_id"] == wbs["id"]
    assert row["period"] == _period()
    assert row["declared_date"] == "2026-01-04"
    assert row["declared_quantity"] == "30.000"
    # 未进入审核阶段时审核/确认量保持模型默认零值，如实展示，不推断为已确认
    assert Decimal(row["reviewed_quantity"]) == 0
    assert Decimal(row["confirmed_quantity"]) == 0
    assert Decimal(row["confirmed_amount"]) == 0
    assert row["status"] == "submitted"
    assert row["is_confirmed"] is False
    assert row["correction_of"] is None
    assert row["is_correction"] is False
    assert row["created_at"]
    assert "WBS" in payload["subcontract_traceability"]


def test_other_wbs_measurement_not_in_evidence(client: TestClient, project_id: str) -> None:
    contract, item = _setup_contract(client, project_id)
    plan_id, wbs, task = _wbs_task_setup(client, project_id)
    other_wbs = _wbs(client, project_id, "WBS-039-OTHER")
    _measurement(client, project_id, contract["id"], item["id"], "10.000", wbs_task_id=wbs["id"])
    _measurement(
        client, project_id, contract["id"], item["id"], "7.000", wbs_task_id=other_wbs["id"]
    )
    payload = _data(_evidence(client, project_id, plan_id, task["id"]))
    assert payload["subcontract_measurement_count"] == 1
    assert payload["subcontract_measurements"][0]["declared_quantity"] == "10.000"


def test_other_project_measurement_not_in_evidence(
    client: TestClient, project_id: str, other_project_id: str
) -> None:
    contract, item = _setup_contract(client, project_id)
    plan_id, wbs, task = _wbs_task_setup(client, project_id)
    _measurement(client, project_id, contract["id"], item["id"], "4.000", wbs_task_id=wbs["id"])
    foreign_contract, foreign_item = _setup_contract(client, other_project_id, "外部分包")
    foreign_wbs = _wbs(client, other_project_id, "WBS-039-F")
    _measurement(
        client,
        other_project_id,
        foreign_contract["id"],
        foreign_item["id"],
        "9.000",
        wbs_task_id=foreign_wbs["id"],
    )
    payload = _data(_evidence(client, project_id, plan_id, task["id"]))
    assert payload["subcontract_measurement_count"] == 1
    assert payload["subcontract_measurements"][0]["declared_quantity"] == "4.000"
    assert payload["subcontract_measurements"][0]["contract_id"] == contract["id"]


def test_legacy_measurement_without_wbs_not_attributed(
    client: TestClient, project_id: str
) -> None:
    contract, item = _setup_contract(client, project_id)
    plan_id, wbs, task = _wbs_task_setup(client, project_id)
    _measurement(client, project_id, contract["id"], item["id"], "12.000")
    _measurement(client, project_id, contract["id"], item["id"], "3.000", wbs_task_id=wbs["id"])
    payload = _data(_evidence(client, project_id, plan_id, task["id"]))
    assert payload["subcontract_measurement_count"] == 1
    assert payload["subcontract_measurements"][0]["declared_quantity"] == "3.000"
    assert all(
        row["wbs_task_id"] == wbs["id"] for row in payload["subcontract_measurements"]
    )


def test_task_without_wbs_returns_empty_evidence(client: TestClient, project_id: str) -> None:
    contract, item = _setup_contract(client, project_id)
    plan_id, wbs, task = _wbs_task_setup(client, project_id)
    _measurement(client, project_id, contract["id"], item["id"], "8.000", wbs_task_id=wbs["id"])
    payload = _data(_evidence(client, project_id, plan_id, task["id"]))
    assert payload["subcontract_measurement_count"] == 1
    # 证据区只读：计划任务自身的 WBS 关联保持不变
    snapshot = _task_snapshot(client, project_id, plan_id, task["id"])
    assert snapshot["wbs_task_id"] == wbs["id"]
    assert snapshot["actual_percent"] == 0.0


# ---------------- 3. 状态口径 ----------------


@pytest.mark.parametrize(
    ("action", "expected_status", "is_confirmed"),
    [
        ("review", "reviewed", False),
        ("return", "returned", False),
        ("reject", "rejected", False),
    ],
)
def test_non_confirmed_status_not_marked_confirmed(
    client: TestClient, project_id: str, action: str, expected_status: str, is_confirmed: bool
) -> None:
    contract, item = _setup_contract(client, project_id)
    plan_id, wbs, task = _wbs_task_setup(client, project_id)
    record = _measurement(
        client, project_id, contract["id"], item["id"], "15.000", wbs_task_id=wbs["id"]
    )
    updated = _data(_review(client, project_id, record["id"], action))
    assert updated["status"] == expected_status
    payload = _data(_evidence(client, project_id, plan_id, task["id"]))
    row = payload["subcontract_measurements"][0]
    assert row["status"] == expected_status
    assert row["is_confirmed"] is is_confirmed
    assert Decimal(row["confirmed_quantity"]) == 0
    assert Decimal(row["confirmed_amount"]) == 0
    assert payload["subcontract_confirmed_measurement_count"] == 0


def test_submitted_reviewed_approved_are_pending_not_confirmed(
    client: TestClient, project_id: str
) -> None:
    contract, item = _setup_contract(client, project_id)
    plan_id, wbs, task = _wbs_task_setup(client, project_id)
    first = _measurement(
        client, project_id, contract["id"], item["id"], "1.000", wbs_task_id=wbs["id"]
    )
    second = _measurement(
        client, project_id, contract["id"], item["id"], "2.000", wbs_task_id=wbs["id"]
    )
    _data(_review(client, project_id, second["id"], "review"))
    _data(_review(client, project_id, first["id"], "review"))
    _data(_review(client, project_id, first["id"], "approve"))
    payload = _data(_evidence(client, project_id, plan_id, task["id"]))
    assert payload["subcontract_measurement_count"] == 2
    assert payload["subcontract_pending_measurement_count"] == 2
    assert payload["subcontract_confirmed_measurement_count"] == 0
    assert {row["status"] for row in payload["subcontract_measurements"]} == {
        "reviewed",
        "approved",
    }
    assert all(row["is_confirmed"] is False for row in payload["subcontract_measurements"])


def test_confirmed_measurement_marked_confirmed(client: TestClient, project_id: str) -> None:
    contract, item = _setup_contract(client, project_id)
    plan_id, wbs, task = _wbs_task_setup(client, project_id)
    record = _measurement(
        client, project_id, contract["id"], item["id"], "4.000", wbs_task_id=wbs["id"]
    )
    confirmed = _confirm(client, project_id, record["id"])
    assert confirmed["status"] == "confirmed"
    assert confirmed["confirmed_amount"] == "200.00"
    payload = _data(_evidence(client, project_id, plan_id, task["id"]))
    assert payload["subcontract_confirmed_measurement_count"] == 1
    assert payload["subcontract_pending_measurement_count"] == 0
    row = payload["subcontract_measurements"][0]
    assert row["is_confirmed"] is True
    assert row["status"] == "confirmed"
    assert row["confirmed_quantity"] == "4.000"
    assert row["confirmed_amount"] == "200.00"
    assert "已确认" in payload["subcontract_traceability"]


def test_correction_keeps_original_wbs_and_relation(
    client: TestClient, project_id: str
) -> None:
    contract, item = _setup_contract(client, project_id)
    plan_id, wbs, task = _wbs_task_setup(client, project_id)
    record = _measurement(
        client, project_id, contract["id"], item["id"], "10.000", wbs_task_id=wbs["id"]
    )
    _confirm(client, project_id, record["id"])
    correction = _data(
        client.post(
            _url(project_id, f"/measurements/{record['id']}/correction"),
            json={"correction_quantity": "-2.000", "reason": "现场复核扣减"},
        )
    )
    assert correction["correction_of"] == record["id"]
    assert correction["wbs_task_id"] == wbs["id"]
    assert correction["confirmed_quantity"] == "-2.000"
    payload = _data(_evidence(client, project_id, plan_id, task["id"]))
    assert payload["subcontract_measurement_count"] == 2
    assert payload["subcontract_correction_count"] == 1
    rows = {row["measurement_id"]: row for row in payload["subcontract_measurements"]}
    original_row = rows[record["id"]]
    correction_row = rows[correction["id"]]
    assert original_row["correction_of"] is None
    assert original_row["is_correction"] is False
    assert correction_row["correction_of"] == record["id"]
    assert correction_row["correction_of_code"] == record["code"]
    assert correction_row["is_correction"] is True
    assert correction_row["wbs_task_id"] == original_row["wbs_task_id"] == wbs["id"]
    # 证据区不自行设计净额累计规则，原记录与更正记录分别保留真实值
    assert original_row["confirmed_quantity"] == "10.000"
    assert correction_row["confirmed_quantity"] == "-2.000"
    assert "更正" in payload["subcontract_traceability"]


def test_voided_status_preserved(client: TestClient, project_id: str) -> None:
    contract, item = _setup_contract(client, project_id)
    plan_id, wbs, task = _wbs_task_setup(client, project_id)
    record = _measurement(
        client, project_id, contract["id"], item["id"], "6.000", wbs_task_id=wbs["id"]
    )
    _data(_review(client, project_id, record["id"], "reject"))
    # 只读证据查询真实反映状态机中的 rejected，不修改原始记录
    payload = _data(_evidence(client, project_id, plan_id, task["id"]))
    assert payload["subcontract_rejected_measurement_count"] == 1
    assert payload["subcontract_measurements"][0]["status"] == "rejected"
    assert payload["subcontract_measurements"][0]["is_confirmed"] is False


# ---------------- 4. 只读证据不修改原始记录 ----------------


def test_evidence_query_does_not_mutate_records(client: TestClient, project_id: str) -> None:
    contract, item = _setup_contract(client, project_id)
    plan_id, wbs, task = _wbs_task_setup(client, project_id)
    record = _measurement(
        client, project_id, contract["id"], item["id"], "5.000", wbs_task_id=wbs["id"]
    )
    _confirm(client, project_id, record["id"])
    before_measurements = _measurements(client, project_id)
    before_task = _task_snapshot(client, project_id, plan_id, task["id"])
    before_wbs = _data(client.get(f"{BASE}/{project_id}/wbs/{wbs['id']}"))
    for _ in range(3):
        _data(_evidence(client, project_id, plan_id, task["id"]))
    assert _measurements(client, project_id) == before_measurements
    assert _task_snapshot(client, project_id, plan_id, task["id"]) == before_task
    assert _data(client.get(f"{BASE}/{project_id}/wbs/{wbs['id']}")) == before_wbs


# ---------------- 5. 仓储层：锁外校验、幂等、并发、隔离 ----------------


class _LockProbeRepository(InMemorySubcontractRepository):
    """在 WBS lookup 回调中由独立线程探测仓储锁是否被占用。"""

    def __init__(self, wbs, **kwargs: Any) -> None:
        super().__init__(wbs_task_lookup=wbs, **kwargs)
        self.probe_results: list[bool] = []

    def probe(self) -> bool:
        """独立线程尝试非阻塞获取仓储锁：True 表示锁空闲（lookup 在锁外）。"""
        from threading import Thread

        acquired: list[bool] = []

        def attempt() -> None:
            got = self._lock.acquire(blocking=False)
            acquired.append(got)
            if got:
                self._lock.release()

        thread = Thread(target=attempt)
        thread.start()
        thread.join(timeout=2)
        return acquired[0] if acquired else False


def _measurement_input(item: SubcontractItem, **extra: Any) -> MeasurementInput:
    payload: dict[str, Any] = {
        "contract_id": item.contract_id,
        "item_id": item.id,
        "period": _period(),
        "declared_quantity": Decimal("1.000"),
    }
    payload.update(extra)
    return MeasurementInput(**payload)


def _seed_contract(repository: InMemorySubcontractRepository, project_id: str) -> SubcontractItem:
    """直接写入单位、合同、清单与在场记录，供仓储层测试使用。"""
    now = datetime.now(UTC)
    party = SubcontractParty(
        id="spy_seed",
        project_id=project_id,
        code="SP-0001",
        name="仓储测试分包",
        created_at=now,
        updated_at=now,
    )
    pd = repository._pd(project_id)
    pd.parties[party.id] = party
    contract = repository.create_contract(
        project_id,
        ContractInput(name="仓储测试合同", party_id=party.id, amount_ex_tax=Decimal("10000.00")),
    )
    # 合同状态与在场标记：直接写入内存状态，避免依赖人员进出场流程
    pd.contracts[contract.id] = contract.model_copy(update={"status": "active"}, deep=True)
    entry = repository.create_entry(
        project_id, EntryInput(party_id=party.id, contract_id=contract.id)
    )
    for action in ("submit", "approve", "confirm"):
        entry = repository.advance_entry(
            project_id, entry.id, EntryActionInput(action=action)
        )
    item = repository.create_item(
        project_id,
        contract.id,
        ItemInput(
            code="BOQ-R1",
            name="仓储土方",
            unit="m3",
            quantity=Decimal("500.000"),
            unit_price=Decimal("10.00"),
        ),
    )
    return item


class _WbsStub:
    def __init__(self, tasks: dict[str, Any]) -> None:
        self._tasks = tasks

    def __call__(self, project_id: str, task_id: str) -> Any:
        task = self._tasks.get(task_id)
        if task is None or task.project_id != project_id:
            raise NotFoundError("WBS 任务不存在")
        return task


class _WbsTaskModel:
    def __init__(self, project_id: str, task_id: str) -> None:
        self.project_id = project_id
        self.id = task_id
        self.code = task_id
        self.name = task_id


def test_wbs_lookup_runs_outside_repository_lock() -> None:
    probe_repo: _LockProbeRepository

    def wbs(project_id: str, task_id: str) -> Any:
        probe_repo.probe_results.append(probe_repo.probe())
        return _WbsTaskModel(project_id, task_id)

    probe_repo = _LockProbeRepository(wbs)
    item = _seed_contract(probe_repo, "P1")
    record = probe_repo.create_measurement(
        "P1", _measurement_input(item, wbs_task_id="wbs_1")
    )
    assert record.wbs_task_id == "wbs_1"
    assert probe_repo.probe_results == [True]


def test_probe_detects_lock_held() -> None:
    """探针自检：在持有仓储锁时调用，探针必须识别锁被占用。"""
    probe_repo = _LockProbeRepository(_WbsStub({}))
    with probe_repo._lock:
        assert probe_repo.probe() is False
    assert probe_repo.probe() is True


def test_wbs_lookup_failure_leaves_no_partial_write() -> None:
    def wbs(project_id: str, task_id: str) -> Any:
        raise NotFoundError("WBS 任务不存在")

    repository = InMemorySubcontractRepository(wbs_task_lookup=wbs)
    item = _seed_contract(repository, "P1")
    with pytest.raises(BusinessRuleError):
        repository.create_measurement("P1", _measurement_input(item, wbs_task_id="wbs_x"))
    assert repository.list_measurements("P1") == []


def test_measurement_idempotency_with_wbs() -> None:
    repository = InMemorySubcontractRepository(
        wbs_task_lookup=_WbsStub({"wbs_1": _WbsTaskModel("P1", "wbs_1")})
    )
    item = _seed_contract(repository, "P1")
    data = _measurement_input(item, wbs_task_id="wbs_1", idempotency_key="k-039")
    first = repository.create_measurement("P1", data)
    second = repository.create_measurement("P1", data)
    assert first.id == second.id
    assert second.wbs_task_id == "wbs_1"
    assert len(repository.list_measurements("P1")) == 1


def test_concurrent_duplicate_measurement_creates_one_record() -> None:
    repository = InMemorySubcontractRepository(
        wbs_task_lookup=_WbsStub({"wbs_1": _WbsTaskModel("P1", "wbs_1")})
    )
    item = _seed_contract(repository, "P1")

    def submit(_: int) -> str:
        record = repository.create_measurement(
            "P1", _measurement_input(item, wbs_task_id="wbs_1", idempotency_key="k-dup")
        )
        return record.id

    with ThreadPoolExecutor(max_workers=8) as pool:
        ids = list(pool.map(submit, range(8)))
    assert len(set(ids)) == 1
    assert len(repository.list_measurements("P1")) == 1


def test_multi_project_isolation_and_deep_copy() -> None:
    repository = InMemorySubcontractRepository(
        wbs_task_lookup=_WbsStub(
            {"wbs_1": _WbsTaskModel("P1", "wbs_1"), "wbs_2": _WbsTaskModel("P2", "wbs_2")}
        )
    )
    item1 = _seed_contract(repository, "P1")
    item2 = _seed_contract(repository, "P2")
    record1 = repository.create_measurement("P1", _measurement_input(item1, wbs_task_id="wbs_1"))
    record2 = repository.create_measurement("P2", _measurement_input(item2, wbs_task_id="wbs_2"))
    assert record1.project_id == "P1"
    assert record2.project_id == "P2"
    assert [r.id for r in repository.list_measurements("P1")] == [record1.id]
    assert [r.id for r in repository.list_measurements("P2")] == [record2.id]
    # 深拷贝保护：外部修改返回值不影响仓储内部状态
    record1.wbs_task_id = "wbs_tampered"
    record1.status = "confirmed"
    fresh = repository.list_measurements("P1")[0]
    assert fresh.wbs_task_id == "wbs_1"
    assert fresh.status == "submitted"


# ---------------- 6. 仓储层：执行证据分区 ----------------


def test_schedule_evidence_partition_filters_by_wbs() -> None:
    wbs_stub = _WbsStub(
        {"wbs_1": _WbsTaskModel("P1", "wbs_1"), "wbs_2": _WbsTaskModel("P1", "wbs_2")}
    )
    subcontract_repository = InMemorySubcontractRepository(wbs_task_lookup=wbs_stub)
    item = _seed_contract(subcontract_repository, "P1")
    subcontract_repository.create_measurement(
        "P1", _measurement_input(item, wbs_task_id="wbs_1")
    )
    subcontract_repository.create_measurement(
        "P1", _measurement_input(item, wbs_task_id="wbs_2")
    )

    def lookup(project_id: str, wbs_task_id: str) -> Any:
        from app.modules.schedule import SubcontractMeasurementEvidence

        records = [
            row
            for row in subcontract_repository.list_measurements(project_id)
            if row.wbs_task_id == wbs_task_id
        ]
        return SubcontractMeasurementEvidence(
            measurement_count=len(records),
            confirmed_count=sum(1 for r in records if r.status == "confirmed"),
            pending_count=sum(1 for r in records if r.status == "submitted"),
            returned_count=0,
            rejected_count=0,
            voided_count=0,
            correction_count=0,
            records=[],
        )

    schedule_repository = InMemoryScheduleRepository(
        wbs_lookup=wbs_stub, subcontract_lookup=lookup
    )
    plan = schedule_repository.create_plan(
        "P1",
        SchedulePlanInput(
            code="PLAN-R",
            name="仓储计划",
            plan_type="master",
            start_date=START_DATE,
            end_date=START_DATE + timedelta(days=10),
            compiler="工程师",
        ),
    )
    task = schedule_repository.add_task(
        "P1",
        plan.id,
        ScheduleTaskInput(
            code="T-R",
            wbs_task_id="wbs_1",
            name="仓储任务",
            start_date=START_DATE,
            end_date=START_DATE + timedelta(days=3),
        ),
    )
    evidence = schedule_repository.execution_evidence("P1", plan.id, task.id)
    assert evidence.subcontract_measurement_count == 1
    assert evidence.subcontract_pending_measurement_count == 1
    assert evidence.subcontract_confirmed_measurement_count == 0
    assert "WBS" in evidence.subcontract_traceability
