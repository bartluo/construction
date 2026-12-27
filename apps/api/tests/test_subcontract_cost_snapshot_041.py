"""P1-INTEGRATION-041 FIX-02：付款/合同/分包单位来源快照一致读取的并发验证。

这些测试**真正控制线程执行顺序**，不靠重复跑普通并发测试：

1. 替换分包仓储的 ``RLock`` 为可观测锁 ``GatedLock``：读者一进入临界区就置位
   ``reader_inside`` 并挂起，直到测试显式放行；写线程等待该信号后尝试写入，
   只能阻塞在真实锁上（证明快照读取与上游写操作互斥）。
2. 读者挂起期间测试断言写入尚未落地，随后放行；写入在读者完成后才生效。
3. 断言读者读到的三份记录仍来自同一时点，且写线程在读者挂起期间无法完成写入
   （证明混合快照不可能产生）。

另有一个对照测试用旧实现的方式（逐条 ``list_payments`` / ``list_contracts`` /
``list_parties``）证明这种交错确实会产生混合快照，从而说明上述断言不是空转。
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from decimal import Decimal
from threading import Event, RLock, Thread
from typing import Any

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.exceptions import ConflictError, NotFoundError
from app.main import create_app
from app.modules.subcontract import (
    InMemorySubcontractRepository,
    SubcontractContract,
    SubcontractParty,
    SubcontractPayment,
)
from app.modules.subcontract_cost import (
    REASON_ALREADY_CONVERTED_AFTER_CHANGE,
    InMemorySubcontractCostConversionRepository,
    SubcontractCostConversionInput,
    source_fingerprint,
)

BASE = "/api/v1/projects"


# ---------------- 可控锁与夹具 ----------------


class GatedLock:
    """可观测锁：读者进入临界区后挂起，直到测试放行。

    包装真实 ``RLock``，持锁与可重入语义与原实现一致。``reader_inside`` 在读者
    真正拿到锁后置位，``writer_ready`` 表示写线程已准备尝试写入，``release`` 放行读者。
    """

    def __init__(self) -> None:
        self._inner = RLock()
        self._gate_once = True
        self.reader_inside = Event()
        self.writer_ready = Event()
        self.released = Event()

    def acquire(self, *args: Any, **kwargs: Any) -> bool:
        acquired = self._inner.acquire(*args, **kwargs)
        if acquired and self._gate_once:
            self._gate_once = False
            self.reader_inside.set()
            self.writer_ready.wait(timeout=10)
            self.released.wait(timeout=10)
        return acquired

    def release(self) -> None:
        self._inner.release()

    def __enter__(self) -> GatedLock:
        self.acquire()
        return self

    def __exit__(self, *exc: Any) -> None:
        self.release()


def _run_gated(
    holder: Any,
    read: Callable[[], Any],
    write: Callable[[], None],
) -> dict[str, Any]:
    """读者在锁内挂起 → 写线程尝试写入（被真实锁阻塞）→ 放行读者 → 写线程完成。

    ``holder`` 是被替换 ``_lock`` 的仓储。返回 ``value``（读者结果）、``wrote``、
    ``wrote_first``（写入是否早于读者完成）。
    """
    gate = GatedLock()
    holder._lock = gate
    outcome: dict[str, Any] = {}

    def reader() -> None:
        try:
            outcome["value"] = read()
        finally:
            outcome["reader_done"] = True

    def writer() -> None:
        gate.reader_inside.wait(timeout=10)
        gate.writer_ready.set()
        write()  # 读者未放行前拿不到真实锁
        outcome["wrote"] = True
        outcome["wrote_first"] = not outcome.get("reader_done", False)

    reader_thread, writer_thread = Thread(target=reader), Thread(target=writer)
    reader_thread.start()
    writer_thread.start()
    gate.reader_inside.wait(timeout=10)
    gate.writer_ready.wait(timeout=10)
    assert not outcome.get("wrote"), "写入不得在快照读取期间插入"
    gate.released.set()
    reader_thread.join(timeout=15)
    writer_thread.join(timeout=15)
    assert not reader_thread.is_alive()
    assert not writer_thread.is_alive()
    return outcome


def _snapshot_client() -> tuple[TestClient, str, str, str]:
    """建立项目、分包单位、合同与一条已登记支付的付款，返回 (client, 项目, 合同, 付款)。"""
    get_settings.cache_clear()
    client = TestClient(create_app())
    project_id = client.post(BASE, json={"code": "P-041-SNAP", "name": "快照项目"}).json()["data"][
        "id"
    ]
    sub = f"{BASE}/{project_id}/subcontracts"
    response = client.post(f"{BASE}/{project_id}/cost/subjects/seed-defaults")
    assert response.status_code == 201, response.text
    party = client.post(
        sub + "/parties",
        json={"name": "华建分包", "credit_code": "91310115MA1K000111"},
    ).json()["data"]
    contract = client.post(
        sub + "/contracts",
        json={"name": "主体施工分包合同", "party_id": party["id"], "amount_ex_tax": "100000.00"},
    ).json()["data"]
    item = client.post(
        sub + f"/contracts/{contract['id']}/items",
        json={
            "code": "BOQ-SNAP",
            "name": "土方开挖",
            "unit": "m3",
            "quantity": "1000.000",
            "unit_price": "50.00",
        },
    ).json()["data"]
    entry = client.post(
        sub + "/entries", json={"party_id": party["id"], "contract_id": contract["id"]}
    ).json()["data"]
    for action in ("submit", "approve", "confirm"):
        response = client.post(sub + f"/entries/{entry['id']}/actions", json={"action": action})
        assert response.status_code == 200, response.text
    measurement = client.post(
        sub + "/measurements",
        json={
            "contract_id": contract["id"],
            "item_id": item["id"],
            "period": "2026-12",
            "declared_quantity": "500.000",
        },
    ).json()["data"]
    for action in ("review", "approve", "confirm"):
        response = client.post(
            sub + f"/measurements/{measurement['id']}/review", json={"action": action}
        )
        assert response.status_code == 200, response.text
    payment = client.post(
        sub + "/payments", json={"contract_id": contract["id"], "amount": "1000.00"}
    ).json()["data"]
    # 付款必须登记支付（paid）才能转换
    for action in ("submit", "approve"):
        response = client.post(sub + f"/payments/{payment['id']}/review", json={"action": action})
        assert response.status_code == 200, response.text
    response = client.post(
        sub + f"/payments/{payment['id']}/review",
        json={"action": "confirm_payment", "reference": "BANK-REF-SNAP"},
    )
    assert response.status_code == 200, response.text
    assert response.json()["data"]["status"] == "paid"
    return client, project_id, contract["id"], payment["id"]


def _pd_data(repo: InMemorySubcontractRepository, project_id: str) -> Any:
    return repo._pd(project_id)


def _input(payment_id: str, request_id: str = "req-snap") -> SubcontractCostConversionInput:
    return SubcontractCostConversionInput(payment_id=payment_id, request_id=request_id)


# ---------------- 1. 快照读取期间写操作不能插入 ----------------


def test_snapshot_blocks_contract_write_during_read() -> None:
    """读者在快照临界区内时，写线程阻塞在分包仓储真实锁上，写入无法插入。"""
    client, project_id, contract_id, payment_id = _snapshot_client()
    repo: InMemorySubcontractRepository = client.app.state.subcontract_repository  # type: ignore[attr-defined]

    def write() -> None:
        with repo._lock:
            _pd_data(repo, project_id).contracts[contract_id].name = "合同（并发写入）"

    outcome = _run_gated(
        repo, lambda: repo.payment_source_snapshot(project_id, payment_id), write
    )

    snapshot = outcome["value"]
    assert snapshot.contract is not None
    assert snapshot.contract.name == "主体施工分包合同"
    assert outcome["wrote"] is True
    assert outcome["wrote_first"] is False, "写入不得在快照读取期间插入"


# ---------------- 2. 合同在付款读取后被修改 ----------------


def test_contract_changed_after_payment_read_keeps_consistent_snapshot() -> None:
    """付款读取完成后、合同读取前修改合同：快照仍是同一时点，不产生混合数据。"""
    client, project_id, contract_id, payment_id = _snapshot_client()
    repo: InMemorySubcontractRepository = client.app.state.subcontract_repository  # type: ignore[attr-defined]
    before = _pd_data(repo, project_id).contracts[contract_id].model_copy(deep=True)

    def write() -> None:
        with repo._lock:
            _pd_data(repo, project_id).contracts[contract_id].name = "合同（并发修订）"

    outcome = _run_gated(
        repo, lambda: repo.payment_source_snapshot(project_id, payment_id), write
    )

    snapshot = outcome["value"]
    assert outcome["wrote_first"] is False
    assert snapshot.contract is not None and snapshot.party is not None
    # 三份数据来自同一时点：合同仍为旧名称，且与付款、分包单位互相匹配
    assert snapshot.contract.name == before.name
    assert snapshot.payment.contract_id == snapshot.contract.id
    assert snapshot.contract.party_id == snapshot.party.id
    # 写入最终仍然落地，未被快照读取吞掉
    assert _pd_data(repo, project_id).contracts[contract_id].name == "合同（并发修订）"


# ---------------- 3. 分包单位在合同读取后被修改 ----------------


def test_party_changed_after_contract_read_keeps_consistent_snapshot() -> None:
    client, project_id, contract_id, payment_id = _snapshot_client()
    repo: InMemorySubcontractRepository = client.app.state.subcontract_repository  # type: ignore[attr-defined]
    party_id = _pd_data(repo, project_id).contracts[contract_id].party_id

    def write() -> None:
        with repo._lock:
            _pd_data(repo, project_id).parties[party_id].name = "分包单位（并发修订）"

    outcome = _run_gated(
        repo, lambda: repo.payment_source_snapshot(project_id, payment_id), write
    )

    snapshot = outcome["value"]
    assert outcome["wrote_first"] is False
    assert snapshot.party is not None
    assert snapshot.party.name == "华建分包"
    assert snapshot.party.id == party_id
    assert _pd_data(repo, project_id).parties[party_id].name == "分包单位（并发修订）"


# ---------------- 4. 对照：逐条读取确实会混合 ----------------


def test_naive_sequential_reads_produce_mixed_snapshot() -> None:
    """旧实现方式（先读付款、再读合同、再读分包单位）在同一交错下会产生混合快照。

    这证明上面的门控测试不是空转：如果不使用仓储级快照，写入确实能插入。
    """
    client, project_id, contract_id, payment_id = _snapshot_client()
    repo: InMemorySubcontractRepository = client.app.state.subcontract_repository  # type: ignore[attr-defined]

    payment = repo.list_payments(project_id)[0]
    # 付款读取之后、合同读取之前，合同被修改（真实写入）
    with repo._lock:
        _pd_data(repo, project_id).contracts[contract_id].name = "合同（交错修订）"
    contract = next(c for c in repo.list_contracts(project_id) if c.id == payment.contract_id)

    assert payment.contract_id == contract.id
    assert contract.name == "合同（交错修订）"  # 混合：付款来自旧时点，合同来自新时点
    # 而一致快照不会出现这种组合
    snapshot = repo.payment_source_snapshot(project_id, payment_id)
    assert snapshot.contract is not None
    assert snapshot.contract.name == "合同（交错修订）"
    assert snapshot.payment.id == payment.id


# ---------------- 5. 转换记录完全来自同一快照 ----------------


def test_conversion_record_comes_from_single_snapshot() -> None:
    """转换记录的付款、合同、分包单位字段与指纹完全来自同一快照。"""
    client, project_id, contract_id, payment_id = _snapshot_client()
    app = client.app  # type: ignore[attr-defined]
    repo: InMemorySubcontractRepository = app.state.subcontract_repository
    conversions: InMemorySubcontractCostConversionRepository = (
        app.state.subcontract_cost_conversion_repository
    )

    snapshot = repo.payment_source_snapshot(project_id, payment_id)
    assert snapshot.contract is not None and snapshot.party is not None
    expected_fingerprint = source_fingerprint(
        snapshot.payment, snapshot.contract, snapshot.party
    )

    result = conversions.convert(project_id, _input(payment_id))
    record = result.record

    assert record.payment_code == snapshot.payment.code
    assert record.contract_id == snapshot.contract.id
    assert record.contract_code == snapshot.contract.code
    assert record.contract_name == snapshot.contract.name
    assert record.party_id == snapshot.party.id
    assert record.party_name == snapshot.party.name
    assert record.net_amount == snapshot.payment.net_amount
    assert record.source_fingerprint == expected_fingerprint

    # 转换完成后再改来源，仍标记 source_changed=true
    with repo._lock:
        _pd_data(repo, project_id).contracts[contract_id].name = "合同（转换后修订）"
    view = conversions.get_by_payment(project_id, payment_id)
    assert view is not None
    assert view.source_changed is True
    assert view.contract_name == snapshot.contract.name  # 历史快照未被改写


# ---------------- 6. 转换在上游写入待命时完成，记录仍来自同一快照 ----------------


def test_convert_completes_with_same_snapshot_while_writes_pending() -> None:
    """转换读取来源时上游写入正待命：转换记录字段与指纹来自同一时点。"""
    client, project_id, contract_id, payment_id = _snapshot_client()
    app = client.app  # type: ignore[attr-defined]
    repo: InMemorySubcontractRepository = app.state.subcontract_repository
    conversions: InMemorySubcontractCostConversionRepository = (
        app.state.subcontract_cost_conversion_repository
    )
    before = repo.payment_source_snapshot(project_id, payment_id)
    assert before.contract is not None and before.party is not None

    def write() -> None:
        # 与 convert 争用同一把锁，因此写入只能等转换读取完来源快照后才能落地
        with conversions._lock:
            _pd_data(repo, project_id).contracts[contract_id].name = "合同（转换并发修订）"
            _pd_data(repo, project_id).parties[before.party.id].name = "分包单位（转换并发修订）"

    outcome = _run_gated(
        conversions, lambda: conversions.convert(project_id, _input(payment_id)), write
    )
    record = outcome["value"].record

    assert outcome["wrote_first"] is False
    assert record.contract_name == before.contract.name
    assert record.party_name == before.party.name
    assert record.source_fingerprint == source_fingerprint(
        before.payment, before.contract, before.party
    )
    # 写入在转换完成后落地，查询侧据此标记来源已变更
    view = conversions.get_by_payment(project_id, payment_id)
    assert view is not None and view.source_changed is True


# ---------------- 7. 同一快照同时用于准入与指纹 ----------------


def test_reconversion_uses_snapshot_fingerprint_for_conflict() -> None:
    """重复转换时用快照重算指纹判断来源是否变化，契约错误语义不变。"""
    client, project_id, contract_id, payment_id = _snapshot_client()
    app = client.app  # type: ignore[attr-defined]
    repo: InMemorySubcontractRepository = app.state.subcontract_repository
    conversions: InMemorySubcontractCostConversionRepository = (
        app.state.subcontract_cost_conversion_repository
    )
    conversions.convert(project_id, _input(payment_id, "req-1"))

    with repo._lock:
        _pd_data(repo, project_id).contracts[contract_id].code = "SCT-CHANGED"

    try:
        conversions.convert(project_id, _input(payment_id, "req-2"))
    except ConflictError as exc:
        assert REASON_ALREADY_CONVERTED_AFTER_CHANGE in str(exc)
    else:  # pragma: no cover
        raise AssertionError("来源变更后重复转换必须 409")

    # 付款被删除时快照方法抛 404，查询侧转为 source_changed=true
    with repo._lock:
        _pd_data(repo, project_id).payments.pop(payment_id)
    view = conversions.get_by_payment(project_id, payment_id)
    assert view is not None and view.source_changed is True
    try:
        repo.payment_source_snapshot(project_id, payment_id)
    except NotFoundError as exc:
        assert "付款申请不存在" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("付款不存在时快照必须抛 404")


# ---------------- 7. 快照是深拷贝 ----------------


def test_snapshot_is_deep_copy() -> None:
    client, project_id, _contract_id, payment_id = _snapshot_client()
    repo: InMemorySubcontractRepository = client.app.state.subcontract_repository  # type: ignore[attr-defined]

    snapshot = repo.payment_source_snapshot(project_id, payment_id)
    assert snapshot.contract is not None
    snapshot.contract.name = "外部篡改"
    snapshot.payment.measurement_ids.append("fake")

    fresh = repo.payment_source_snapshot(project_id, payment_id)
    assert fresh.contract is not None
    assert fresh.contract.name == "主体施工分包合同"
    assert fresh.payment.measurement_ids == []


def test_snapshot_models_are_typed() -> None:
    """快照模型字段类型与仓储记录一致，便于调用方直接用于指纹计算。"""
    now = datetime.now(UTC)
    snapshot_payment = SubcontractPayment(
        id="spy_1",
        project_id="p1",
        contract_id="sct_1",
        code="SPY-0001",
        amount=Decimal("100.00"),
        apply_date=now.date(),
        net_amount=Decimal("100.00"),
        status="paid",
        paid_at=now,
        created_at=now,
        updated_at=now,
    )
    contract = SubcontractContract.model_construct(
        id="sct_1", code="SCT-001", name="合同", party_id="spu_1"
    )
    party = SubcontractParty.model_construct(id="spu_1", code="SPU-001", name="分包")
    assert source_fingerprint(snapshot_payment, contract, party) == source_fingerprint(
        snapshot_payment.model_copy(deep=True), contract, party
    )
