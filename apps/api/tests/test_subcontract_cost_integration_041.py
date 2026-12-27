"""P1-INTEGRATION-041：分包已登记支付转专业分包费成本草稿专项测试。

覆盖：
- 准入规则：paid + 有效 paid_at 允许；draft / submitted / approved / rejected / voided 拒绝；
  缺少 paid_at、net_amount <= 0、专业分包费科目缺失或停用均明确失败；
- 金额与日期：使用 net_amount、扣款仅快照、spent_on = paid_at.date()、Decimal 精度、
  不修改付款原始记录；
- 幂等与并发：重复转换拒绝、request_id 重放、参数不同拒绝、并发不重复创建、
  关联写入失败回滚成本支出（故障注入）；
- 来源变更与隔离：转换后来源变更标记 source_changed、不自动改写成本、不能再次转换、
  跨项目付款 ID 拒绝、项目隔离、来源快照完整。

全部使用真实 create_app()、TestClient 与 InMemory Repository。
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.exceptions import BusinessRuleError
from app.main import create_app
from app.modules.cost import Expense
from app.modules.subcontract import SubcontractContract, SubcontractParty, SubcontractPayment
from app.modules.subcontract_cost import (
    REASON_INACTIVE_SUBJECT,
    REASON_NO_SUBCONTRACT_SUBJECT,
    SubcontractCostConversionInput,
    SubcontractCostConversionRecord,
    source_fingerprint,
)

BASE = "/api/v1/projects"
SUBCONTRACT_SUBJECT = "subcontract"


# ---------------- 基础夹具 ----------------


@pytest.fixture()
def app() -> Any:
    get_settings.cache_clear()
    return create_app()


@pytest.fixture()
def client(app: Any) -> TestClient:
    return TestClient(app)


def _new_project(client: TestClient, code: str) -> str:
    response = client.post(BASE, json={"code": code, "name": f"{code} 项目"})
    assert response.status_code == 201, response.text
    return str(response.json()["data"]["id"])


@pytest.fixture()
def project_id(client: TestClient) -> str:
    return _new_project(client, "P-041-A")


@pytest.fixture()
def other_project_id(client: TestClient) -> str:
    return _new_project(client, "P-041-B")


def _sub_url(project_id: str, suffix: str = "") -> str:
    return f"{BASE}/{project_id}/subcontracts{suffix}"


def _cost_url(project_id: str, suffix: str = "") -> str:
    return f"{BASE}/{project_id}/subcontract-costs{suffix}"


def _cost_module_url(project_id: str, suffix: str = "") -> str:
    return f"{BASE}/{project_id}/cost{suffix}"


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


def _seed_subjects(client: TestClient, project_id: str) -> list[dict[str, Any]]:
    return _data(client.post(_cost_module_url(project_id, "/subjects/seed-defaults")), 201)


def _subject(client: TestClient, project_id: str) -> dict[str, Any]:
    subjects = _data(client.get(_cost_module_url(project_id, "/subjects")))
    return next(item for item in subjects if item["subject_type"] == SUBCONTRACT_SUBJECT)


def _subject_active(client: TestClient, project_id: str) -> bool:
    subjects = _data(client.get(_cost_module_url(project_id, "/subjects")))
    subject = next(item for item in subjects if item["subject_type"] == SUBCONTRACT_SUBJECT)
    return bool(subject["is_active"])


def _setup_contract(
    client: TestClient, project_id: str, *, party_name: str = "华建分包", tag: str = "041"
) -> tuple[dict[str, Any], dict[str, Any]]:
    """建立分包单位 + 合同 + 清单 + 进场确认，返回 (合同, 清单)。"""
    suffix = abs(hash(f"{project_id}-{tag}")) % 10**6
    party = _data(
        client.post(
            _sub_url(project_id, "/parties"),
            json={"name": party_name, "credit_code": f"91310115MA1K{suffix:06d}"},
        ),
        201,
    )
    contract = _data(
        client.post(
            _sub_url(project_id, "/contracts"),
            json={
                "name": "主体施工分包合同",
                "party_id": party["id"],
                "amount_ex_tax": "100000.00",
            },
        ),
        201,
    )
    item = _data(
        client.post(
            _sub_url(project_id, f"/contracts/{contract['id']}/items"),
            json={
                "code": f"BOQ-{tag}",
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
            _sub_url(project_id, "/entries"),
            json={"party_id": party["id"], "contract_id": contract["id"]},
        ),
        201,
    )
    for action in ("submit", "approve", "confirm"):
        _data(
            client.post(
                _sub_url(project_id, f"/entries/{entry['id']}/actions"), json={"action": action}
            )
        )
    # 付款批准要求不超过累计已确认计量金额，因此先登记一条已确认计量作为依据
    _confirmed_measurement(client, project_id, contract["id"], item["id"], "500.000")
    return contract, item


def _confirmed_measurement(
    client: TestClient, project_id: str, contract_id: str, item_id: str, quantity: str
) -> dict[str, Any]:
    measurement = _data(
        client.post(
            _sub_url(project_id, "/measurements"),
            json={
                "contract_id": contract_id,
                "item_id": item_id,
                "period": _period(),
                "declared_quantity": quantity,
            },
        ),
        201,
    )
    result: dict[str, Any] = measurement
    for action in ("review", "approve", "confirm"):
        result = _data(
            client.post(
                _sub_url(project_id, f"/measurements/{measurement['id']}/review"),
                json={"action": action},
            )
        )
    return result


def _payment(
    client: TestClient,
    project_id: str,
    contract_id: str,
    *,
    amount: str = "1000.00",
    retention: str = "0.00",
    bond: str = "0.00",
    advance: str = "0.00",
    other: str = "0.00",
    measurement_ids: list[str] | None = None,
    term_name: str = "进度款",
) -> dict[str, Any]:
    return _data(
        client.post(
            _sub_url(project_id, "/payments"),
            json={
                "contract_id": contract_id,
                "term_name": term_name,
                "amount": amount,
                "measurement_ids": measurement_ids or [],
                "retention_deduction": retention,
                "bond_deduction": bond,
                "advance_deduction": advance,
                "other_deduction": other,
            },
        ),
        201,
    )


def _review_payment(client: TestClient, project_id: str, payment_id: str, action: str) -> Any:
    payload: dict[str, Any] = {"action": action}
    if action == "confirm_payment":
        payload["reference"] = "BANK-REF-001"
    return client.post(_sub_url(project_id, f"/payments/{payment_id}/review"), json=payload)


def _to_status(client: TestClient, project_id: str, payment_id: str, status: str) -> None:
    chain = {
        "draft": [],
        "submitted": ["submit"],
        "approved": ["submit", "approve"],
        "paid": ["submit", "approve", "confirm_payment"],
        "rejected": ["reject"],
    }[status]
    for action in chain:
        _data(_review_payment(client, project_id, payment_id, action))


def _paid_payment(
    client: TestClient, project_id: str, contract_id: str, **kwargs: Any
) -> dict[str, Any]:
    payment = _payment(client, project_id, contract_id, **kwargs)
    for action in ("submit", "approve", "confirm_payment"):
        _data(_review_payment(client, project_id, payment["id"], action))
    return next(item for item in _payments(client, project_id) if item["id"] == payment["id"])


def _convert(
    client: TestClient,
    project_id: str,
    payment_id: str,
    *,
    request_id: str = "req-041-1",
    note: str = "",
) -> Any:
    return client.post(
        _cost_url(project_id, "/conversions"),
        json={"payment_id": payment_id, "request_id": request_id, "note": note},
    )


def _preview(client: TestClient, project_id: str, **params: str) -> dict[str, Any]:
    response = client.get(_cost_url(project_id), params=params)
    return _data(response)


def _row(preview: dict[str, Any], payment_id: str) -> dict[str, Any]:
    return next(item for item in preview["rows"] if item["payment_id"] == payment_id)


def _expenses(client: TestClient, project_id: str) -> list[dict[str, Any]]:
    return _data(client.get(_cost_module_url(project_id, "/expenses")))


def _payments(client: TestClient, project_id: str) -> list[dict[str, Any]]:
    return _data(client.get(_sub_url(project_id, "/payments")))


# ---------------- 1. 准入规则 ----------------


def test_paid_payment_with_paid_at_is_convertible(
    client: TestClient, project_id: str
) -> None:
    _seed_subjects(client, project_id)
    contract, _ = _setup_contract(client, project_id)
    payment = _paid_payment(client, project_id, contract["id"])

    row = _row(_preview(client, project_id), payment["id"])

    assert row["status"] == "convertible"
    assert row["status_label"] == "可转换"
    assert row["convertible"] is True
    assert row["converted"] is False
    assert row["source_changed"] is False
    assert row["payment_status"] == "paid"
    assert row["payment_status_label"] == "已登记支付"
    assert row["reason"] == ""
    assert row["expected_expense_amount"] == "1000.00"
    assert row["subject_code"] == _subject(client, project_id)["code"]


@pytest.mark.parametrize(
    ("status", "label"),
    [
        ("draft", "草稿"),
        ("submitted", "已提交"),
        ("approved", "已批准"),
        ("rejected", "已拒绝"),
    ],
)
def test_non_paid_status_rejected(
    client: TestClient, project_id: str, status: str, label: str
) -> None:
    _seed_subjects(client, project_id)
    contract, _ = _setup_contract(client, project_id)
    payment = _payment(client, project_id, contract["id"])
    _to_status(client, project_id, payment["id"], status)

    row = _row(_preview(client, project_id), payment["id"])
    assert row["status"] == "not_convertible"
    assert label in row["reason"]

    message = _error(_convert(client, project_id, payment["id"]), 422)
    assert label in message
    assert _expenses(client, project_id) == []


def test_voided_payment_rejected(app: Any, client: TestClient, project_id: str) -> None:
    _seed_subjects(client, project_id)
    contract, _ = _setup_contract(client, project_id)
    payment = _paid_payment(client, project_id, contract["id"])

    # 作废不是公开审批动作，直接改仓储状态模拟“来源被撤销”
    repo = app.state.subcontract_repository
    with repo._lock:
        record = repo._pd(project_id).payments[payment["id"]]
        record.status = "voided"

    row = _row(_preview(client, project_id), payment["id"])
    assert row["status"] == "not_convertible"
    assert "已作废" in row["reason"]
    assert _error(_convert(client, project_id, payment["id"]), 422).startswith("付款状态为已作废")
    assert _expenses(client, project_id) == []


def test_missing_paid_at_rejected(app: Any, client: TestClient, project_id: str) -> None:
    _seed_subjects(client, project_id)
    contract, _ = _setup_contract(client, project_id)
    payment = _paid_payment(client, project_id, contract["id"])

    repo = app.state.subcontract_repository
    with repo._lock:
        repo._pd(project_id).payments[payment["id"]].paid_at = None

    row = _row(_preview(client, project_id), payment["id"])
    assert row["status"] == "not_convertible"
    assert "paid_at" in row["reason"]
    assert row["spent_on"] is None

    message = _error(_convert(client, project_id, payment["id"]), 422)
    assert "paid_at" in message
    assert _expenses(client, project_id) == []


def test_non_positive_net_amount_rejected(app: Any, client: TestClient, project_id: str) -> None:
    _seed_subjects(client, project_id)
    contract, _ = _setup_contract(client, project_id)
    payment = _paid_payment(client, project_id, contract["id"])

    repo = app.state.subcontract_repository
    with repo._lock:
        repo._pd(project_id).payments[payment["id"]].net_amount = Decimal("0.00")

    row = _row(_preview(client, project_id), payment["id"])
    assert row["status"] == "not_convertible"
    assert "净额必须大于 0" in row["reason"]
    assert "净额必须大于 0" in _error(_convert(client, project_id, payment["id"]), 422)
    assert _expenses(client, project_id) == []


def test_missing_subcontract_subject_fails(client: TestClient, project_id: str) -> None:
    _data(
        client.post(
            _cost_module_url(project_id, "/subjects"),
            json={"code": "01", "name": "人工费", "subject_type": "labor"},
        ),
        201,
    )
    contract, _ = _setup_contract(client, project_id)
    payment = _paid_payment(client, project_id, contract["id"])

    preview = _preview(client, project_id)
    row = _row(preview, payment["id"])
    assert preview["subcontract_subject_id"] is None
    assert preview["subcontract_subject_missing_reason"] == REASON_NO_SUBCONTRACT_SUBJECT
    assert row["status"] == "not_convertible"
    assert "专业分包费科目" in row["reason"]

    message = _error(_convert(client, project_id, payment["id"]), 422)
    assert "专业分包费科目" in message
    # 不自动创建科目、不改用其他科目
    subjects = _data(client.get(_cost_module_url(project_id, "/subjects")))
    assert [item["subject_type"] for item in subjects] == ["labor"]
    assert _expenses(client, project_id) == []


def test_inactive_subcontract_subject_fails(client: TestClient, project_id: str) -> None:
    _seed_subjects(client, project_id)
    subject = _subject(client, project_id)
    _data(
        client.patch(
            _cost_module_url(project_id, f"/subjects/{subject['id']}"),
            json={"is_active": False},
        )
    )
    assert _subject_active(client, project_id) is False
    contract, _ = _setup_contract(client, project_id)
    payment = _paid_payment(client, project_id, contract["id"])

    preview = _preview(client, project_id)
    assert preview["subcontract_subject_missing_reason"] == REASON_INACTIVE_SUBJECT
    row = _row(preview, payment["id"])
    assert row["status"] == "not_convertible"
    assert "已停用" in row["reason"]
    assert "已停用" in _error(_convert(client, project_id, payment["id"]), 422)
    assert _expenses(client, project_id) == []


# ---------------- 2. 金额与日期 ----------------


def test_uses_net_amount_not_amount(client: TestClient, project_id: str) -> None:
    _seed_subjects(client, project_id)
    contract, _ = _setup_contract(client, project_id)
    payment = _paid_payment(
        client,
        project_id,
        contract["id"],
        amount="1000.00",
        retention="30.00",
        bond="20.00",
        advance="50.00",
        other="10.00",
    )
    assert payment["net_amount"] == "890.00"

    record = _data(_convert(client, project_id, payment["id"]), 201)["record"]

    assert record["amount"] == "1000.00"
    assert record["net_amount"] == "890.00"
    expense = _data(client.get(_cost_module_url(project_id, f"/expenses/{record['expense_id']}")))
    assert expense["amount"] == "890.00"


def test_deductions_kept_as_snapshot_without_double_counting(
    client: TestClient, project_id: str
) -> None:
    _seed_subjects(client, project_id)
    contract, _ = _setup_contract(client, project_id)
    payment = _paid_payment(
        client,
        project_id,
        contract["id"],
        amount="2000.00",
        retention="100.00",
        bond="50.00",
        advance="200.00",
        other="25.00",
    )

    record = _data(_convert(client, project_id, payment["id"]), 201)["record"]

    assert record["retention_deduction"] == "100.00"
    assert record["bond_deduction"] == "50.00"
    assert record["advance_deduction"] == "200.00"
    assert record["other_deduction"] == "25.00"
    # 扣款只作为快照保留：成本金额 = 净额，不再额外扣除或加回
    assert record["net_amount"] == "1625.00"
    expenses = _expenses(client, project_id)
    assert len(expenses) == 1
    assert expenses[0]["amount"] == "1625.00"


def test_spent_on_equals_paid_at_date(app: Any, client: TestClient, project_id: str) -> None:
    _seed_subjects(client, project_id)
    contract, _ = _setup_contract(client, project_id)
    payment = _paid_payment(client, project_id, contract["id"])

    repo = app.state.subcontract_repository
    paid_at = datetime(2026, 3, 15, 23, 45, 10, tzinfo=UTC)
    with repo._lock:
        repo._pd(project_id).payments[payment["id"]].paid_at = paid_at

    record = _data(_convert(client, project_id, payment["id"]), 201)["record"]
    assert record["spent_on"] == "2026-03-15"
    expense = _data(client.get(_cost_module_url(project_id, f"/expenses/{record['expense_id']}")))
    assert expense["spent_on"] == "2026-03-15"


def test_missing_paid_at_never_falls_back_to_apply_date(
    app: Any, client: TestClient, project_id: str
) -> None:
    _seed_subjects(client, project_id)
    contract, _ = _setup_contract(client, project_id)
    payment = _paid_payment(client, project_id, contract["id"])

    repo = app.state.subcontract_repository
    with repo._lock:
        repo._pd(project_id).payments[payment["id"]].paid_at = None

    message = _error(_convert(client, project_id, payment["id"]), 422)
    assert "paid_at" in message
    assert _expenses(client, project_id) == []


def test_decimal_precision_and_round_half_up(app: Any, client: TestClient, project_id: str) -> None:
    _seed_subjects(client, project_id)
    contract, _ = _setup_contract(client, project_id)
    payment = _paid_payment(client, project_id, contract["id"])

    repo = app.state.subcontract_repository
    with repo._lock:
        repo._pd(project_id).payments[payment["id"]].net_amount = Decimal("1234.565")

    record = _data(_convert(client, project_id, payment["id"]), 201)["record"]
    assert record["net_amount"] == str(
        Decimal("1234.565").quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    )
    assert record["net_amount"] == "1234.57"
    assert _expenses(client, project_id)[0]["amount"] == "1234.57"


def test_payment_source_not_modified(client: TestClient, project_id: str) -> None:
    _seed_subjects(client, project_id)
    contract, item = _setup_contract(client, project_id)
    measurement = _confirmed_measurement(client, project_id, contract["id"], item["id"], "10.000")
    payment = _paid_payment(
        client,
        project_id,
        contract["id"],
        retention="10.00",
        measurement_ids=[measurement["id"]],
    )
    before = next(p for p in _payments(client, project_id) if p["id"] == payment["id"])

    _data(_convert(client, project_id, payment["id"]), 201)

    after = next(p for p in _payments(client, project_id) if p["id"] == payment["id"])
    assert after == before
    assert after["status"] == "paid"
    assert after["net_amount"] == "990.00"
    assert after["measurement_ids"] == [measurement["id"]]


# ---------------- 3. 幂等与并发 ----------------


def test_duplicate_conversion_rejected(client: TestClient, project_id: str) -> None:
    _seed_subjects(client, project_id)
    contract, _ = _setup_contract(client, project_id)
    payment = _paid_payment(client, project_id, contract["id"])
    _data(_convert(client, project_id, payment["id"], request_id="req-a"), 201)

    message = _error(_convert(client, project_id, payment["id"], request_id="req-b"), 409)
    assert "不能重复转换" in message
    assert len(_expenses(client, project_id)) == 1


def test_same_request_id_replay_returns_original(client: TestClient, project_id: str) -> None:
    _seed_subjects(client, project_id)
    contract, _ = _setup_contract(client, project_id)
    payment = _paid_payment(client, project_id, contract["id"])

    first = _data(_convert(client, project_id, payment["id"], request_id="req-r"), 201)
    replay = _data(_convert(client, project_id, payment["id"], request_id="req-r"), 201)

    assert first["idempotent_replay"] is False
    assert replay["idempotent_replay"] is True
    assert replay["record"]["id"] == first["record"]["id"]
    assert replay["record"]["expense_id"] == first["record"]["expense_id"]
    assert len(_expenses(client, project_id)) == 1


def test_same_request_id_different_payload_rejected(
    client: TestClient, project_id: str
) -> None:
    _seed_subjects(client, project_id)
    contract, _ = _setup_contract(client, project_id)
    payment = _paid_payment(client, project_id, contract["id"])
    _data(_convert(client, project_id, payment["id"], request_id="req-x", note="首次"), 201)

    message = _error(
        _convert(client, project_id, payment["id"], request_id="req-x", note="改备注"), 422
    )
    assert "request_id 已存在但请求参数不同" in message


def test_concurrent_same_request_id_creates_once(
    app: Any, client: TestClient, project_id: str
) -> None:
    _seed_subjects(client, project_id)
    contract, _ = _setup_contract(client, project_id)
    payment = _paid_payment(client, project_id, contract["id"])
    repo = app.state.subcontract_cost_conversion_repository

    def run(_: int) -> Any:
        return repo.convert(
            project_id,
            _input(payment["id"], request_id="req-concurrent"),
        )

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(run, range(6)))

    assert {item.record.expense_id for item in results} == {results[0].record.expense_id}
    assert sum(1 for item in results if not item.idempotent_replay) == 1
    assert len(_expenses(client, project_id)) == 1


def test_concurrent_different_request_ids_create_once(
    app: Any, client: TestClient, project_id: str
) -> None:
    _seed_subjects(client, project_id)
    contract, _ = _setup_contract(client, project_id)
    payment = _paid_payment(client, project_id, contract["id"])
    repo = app.state.subcontract_cost_conversion_repository

    def run(index: int) -> str:
        try:
            return repo.convert(
                project_id, _input(payment["id"], request_id=f"req-{index}")
            ).record.expense_id
        except Exception as exc:  # 失败必须是明确的重复转换冲突
            return f"{type(exc).__name__}:{exc}"

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(run, range(6)))

    successes = {item for item in results if not item.startswith("ConflictError")}
    failures = [item for item in results if item.startswith("ConflictError")]
    assert len(successes) == 1
    assert all(item.startswith("ConflictError") for item in failures)
    assert len(_expenses(client, project_id)) == 1


def test_failure_appending_record_rolls_back_expense(
    app: Any, client: TestClient, project_id: str
) -> None:
    _seed_subjects(client, project_id)
    contract, _ = _setup_contract(client, project_id)
    payment = _paid_payment(client, project_id, contract["id"])
    repo = app.state.subcontract_cost_conversion_repository

    original_bucket = repo._bucket

    class _BrokenList(list[SubcontractCostConversionRecord]):
        def append(self, item: SubcontractCostConversionRecord) -> None:
            raise RuntimeError("注入故障：关联记录写入失败")

    repo._bucket = lambda pid: (  # type: ignore[method-assign]
        _BrokenList(original_bucket(pid))
        if pid == project_id
        else original_bucket(pid)
    )
    with pytest.raises(RuntimeError, match="注入故障"):
        repo.convert(project_id, _input(payment["id"], request_id="req-fail"))
    repo._bucket = original_bucket  # type: ignore[method-assign]

    # 成本支出已回滚，不留下孤立成本记录；也没有写入关联记录
    assert _expenses(client, project_id) == []
    assert _data(client.get(_cost_url(project_id, "/conversions"))) == []
    row = _row(_preview(client, project_id), payment["id"])
    assert row["status"] == "convertible"

    # 回滚后可正常转换，且只产生一条成本支出
    _data(_convert(client, project_id, payment["id"], request_id="req-retry"), 201)
    assert len(_expenses(client, project_id)) == 1


# ---------------- 4. 来源变更与隔离 ----------------


def _change_payment_source(app: Any, project_id: str, payment_id: str) -> None:
    repo = app.state.subcontract_repository
    with repo._lock:
        repo._pd(project_id).payments[payment_id].net_amount = Decimal("888.00")


def test_source_change_marks_source_changed(app: Any, client: TestClient, project_id: str) -> None:
    _seed_subjects(client, project_id)
    contract, _ = _setup_contract(client, project_id)
    payment = _paid_payment(client, project_id, contract["id"])
    record = _data(_convert(client, project_id, payment["id"]), 201)["record"]
    assert record["source_changed"] is False

    _change_payment_source(app, project_id, payment["id"])

    row = _row(_preview(client, project_id), payment["id"])
    assert row["status"] == "source_changed"
    assert row["status_label"] == "来源已变更"
    assert row["source_changed"] is True
    assert row["converted"] is True
    assert "请通过成本更正流程处理差异" in row["reason"]

    conversions = _data(client.get(_cost_url(project_id, "/conversions")))
    assert conversions[0]["source_changed"] is True


def test_source_change_does_not_touch_expense(
    app: Any, client: TestClient, project_id: str
) -> None:
    _seed_subjects(client, project_id)
    contract, _ = _setup_contract(client, project_id)
    payment = _paid_payment(client, project_id, contract["id"])
    record = _data(_convert(client, project_id, payment["id"]), 201)["record"]
    before = _data(client.get(_cost_module_url(project_id, f"/expenses/{record['expense_id']}")))

    _change_payment_source(app, project_id, payment["id"])
    _preview(client, project_id)
    _data(client.get(_cost_url(project_id, "/conversions")))

    after = _data(client.get(_cost_module_url(project_id, f"/expenses/{record['expense_id']}")))
    assert after == before
    assert after["amount"] == "1000.00"
    assert after["status"] == "draft"
    # 历史转换记录不被删除
    assert len(_data(client.get(_cost_url(project_id, "/conversions")))) == 1


def test_source_change_blocks_reconversion(app: Any, client: TestClient, project_id: str) -> None:
    _seed_subjects(client, project_id)
    contract, _ = _setup_contract(client, project_id)
    payment = _paid_payment(client, project_id, contract["id"])
    _data(_convert(client, project_id, payment["id"]), 201)
    _change_payment_source(app, project_id, payment["id"])

    message = _error(_convert(client, project_id, payment["id"], request_id="req-again"), 409)
    assert "来源已变更" in message
    assert len(_expenses(client, project_id)) == 1


def test_cross_project_payment_rejected(
    client: TestClient, project_id: str, other_project_id: str
) -> None:
    _seed_subjects(client, project_id)
    _seed_subjects(client, other_project_id)
    contract, _ = _setup_contract(client, other_project_id, tag="other")
    payment = _paid_payment(client, other_project_id, contract["id"])

    message = _error(_convert(client, project_id, payment["id"]), 404)
    assert message == "付款申请不存在"
    assert _expenses(client, project_id) == []
    # 跨项目 ID 不会命中其他项目的来源记录
    assert _preview(client, project_id)["rows"] == []


def test_project_isolation(
    client: TestClient, project_id: str, other_project_id: str
) -> None:
    _seed_subjects(client, project_id)
    _seed_subjects(client, other_project_id)
    contract_a, _ = _setup_contract(client, project_id)
    contract_b, _ = _setup_contract(client, other_project_id, tag="b")
    payment_a = _paid_payment(client, project_id, contract_a["id"])
    payment_b = _paid_payment(client, other_project_id, contract_b["id"])
    _data(_convert(client, project_id, payment_a["id"]), 201)

    preview_a = _preview(client, project_id)
    preview_b = _preview(client, other_project_id)
    assert [row["payment_id"] for row in preview_a["rows"]] == [payment_a["id"]]
    assert [row["payment_id"] for row in preview_b["rows"]] == [payment_b["id"]]
    assert preview_a["converted_count"] == 1
    assert preview_b["converted_count"] == 0

    conversions_b = _data(client.get(_cost_url(other_project_id, "/conversions")))
    assert conversions_b == []
    assert len(_data(client.get(_cost_url(project_id, "/conversions")))) == 1


def test_conversion_keeps_full_source_snapshot(
    client: TestClient, project_id: str
) -> None:
    _seed_subjects(client, project_id)
    contract, item = _setup_contract(client, project_id)
    measurement = _confirmed_measurement(client, project_id, contract["id"], item["id"], "20.000")
    payment = _paid_payment(
        client,
        project_id,
        contract["id"],
        amount="1000.00",
        retention="10.00",
        measurement_ids=[measurement["id"]],
    )
    record = _data(_convert(client, project_id, payment["id"], note="首次登记"), 201)["record"]

    assert record["project_id"] == project_id
    assert record["payment_id"] == payment["id"]
    assert record["payment_code"] == payment["code"]
    assert record["payment_status"] == "paid"
    assert record["contract_id"] == contract["id"]
    assert record["contract_code"] == contract["code"]
    assert record["contract_name"] == "主体施工分包合同"
    assert record["party_id"] == contract["party_id"]
    assert record["party_name"] == "华建分包"
    assert record["term_name"] == "进度款"
    assert record["amount"] == "1000.00"
    assert record["net_amount"] == "990.00"
    assert record["retention_deduction"] == "10.00"
    assert record["bond_deduction"] == "0.00"
    assert record["advance_deduction"] == "0.00"
    assert record["other_deduction"] == "0.00"
    assert record["paid_at"] is not None
    assert record["payment_reference"] == "BANK-REF-001"
    assert record["measurement_ids"] == [measurement["id"]]
    assert record["expense_id"]
    assert record["expense_code"].startswith("EXP-")
    assert record["expense_status"] == "draft"
    subject = _subject(client, project_id)
    assert record["subject_id"] == subject["id"]
    assert record["subject_code"] == subject["code"]
    assert record["subject_name"] == subject["name"]
    assert record["source_fingerprint"]
    assert record["note"] == "首次登记"
    assert record["created_at"]


def test_expense_is_draft_and_not_confirmed(client: TestClient, project_id: str) -> None:
    _seed_subjects(client, project_id)
    contract, _ = _setup_contract(client, project_id)
    payment = _paid_payment(client, project_id, contract["id"])
    _data(_convert(client, project_id, payment["id"]), 201)

    expenses = _expenses(client, project_id)
    assert len(expenses) == 1
    assert expenses[0]["status"] == "draft"
    assert expenses[0]["confirmed_at"] is None
    assert expenses[0]["subject_id"] == _subject(client, project_id)["id"]
    assert "登记支付不代表银行实际到账" in expenses[0]["description"]


def test_request_body_rejects_extra_fields(client: TestClient, project_id: str) -> None:
    _seed_subjects(client, project_id)
    contract, _ = _setup_contract(client, project_id)
    payment = _paid_payment(client, project_id, contract["id"])

    response = client.post(
        _cost_url(project_id, "/conversions"),
        json={
            "payment_id": payment["id"],
            "request_id": "req-extra",
            "amount": "1.00",
            "subject_id": "x",
        },
    )
    assert response.status_code == 422
    assert _expenses(client, project_id) == []


def test_preview_filter_by_contract(client: TestClient, project_id: str) -> None:
    _seed_subjects(client, project_id)
    contract_a, _ = _setup_contract(client, project_id)
    contract_b, _ = _setup_contract(client, project_id, party_name="华建分包二", tag="b")
    payment_a = _paid_payment(client, project_id, contract_a["id"])
    payment_b = _paid_payment(client, project_id, contract_b["id"])

    preview = _preview(client, project_id, contract_id=contract_b["id"])
    assert [row["payment_id"] for row in preview["rows"]] == [payment_b["id"]]
    assert preview["convertible_count"] == 1
    assert preview["convertible_amount"] == "1000.00"
    assert payment_a["id"] not in [row["payment_id"] for row in preview["rows"]]


def test_unknown_project_returns_404(client: TestClient) -> None:
    response = client.get(_cost_url("p_unknown"))
    assert response.status_code == 404


def test_missing_contract_rejected(app: Any, client: TestClient, project_id: str) -> None:
    _seed_subjects(client, project_id)
    contract, _ = _setup_contract(client, project_id)
    payment = _paid_payment(client, project_id, contract["id"])

    repo = app.state.subcontract_repository
    with repo._lock:
        repo._pd(project_id).contracts.pop(contract["id"])

    row = _row(_preview(client, project_id), payment["id"])
    assert row["status"] == "not_convertible"
    assert row["reason"] == "付款对应的分包合同不存在，不能转换"
    message = _error(_convert(client, project_id, payment["id"]), 404)
    assert message == "付款对应的分包合同不存在，不能转换"
    assert _expenses(client, project_id) == []


def test_missing_party_rejected(app: Any, client: TestClient, project_id: str) -> None:
    _seed_subjects(client, project_id)
    contract, _ = _setup_contract(client, project_id)
    payment = _paid_payment(client, project_id, contract["id"])

    repo = app.state.subcontract_repository
    with repo._lock:
        repo._pd(project_id).parties.pop(contract["party_id"])

    row = _row(_preview(client, project_id), payment["id"])
    assert row["status"] == "not_convertible"
    assert row["reason"] == "付款对应的分包单位记录不存在，不能转换"
    message = _error(_convert(client, project_id, payment["id"]), 404)
    assert message == "付款对应的分包单位记录不存在，不能转换"
    assert _expenses(client, project_id) == []


# ---------------- 仓储层：指纹与回滚保护 ----------------


def test_fingerprint_ignores_unrelated_fields() -> None:
    now = datetime.now(UTC)
    base = {
        "id": "spy_1",
        "project_id": "p1",
        "contract_id": "sct_1",
        "code": "SPY-0001",
        "amount": Decimal("100.00"),
        "apply_date": now.date(),
        "net_amount": Decimal("100.00"),
        "status": "paid",
        "paid_at": now,
        "created_at": now,
        "updated_at": now,
    }
    payment = SubcontractPayment(**base)
    same = SubcontractPayment(**{**base, "note": "备注变化", "updated_at": now + timedelta(days=1)})
    changed = SubcontractPayment(**{**base, "net_amount": Decimal("99.00")})

    assert source_fingerprint(payment) == source_fingerprint(same)
    assert source_fingerprint(payment) != source_fingerprint(changed)


# ---------------- 5. 合同与分包单位来源变更（FIX-01） ----------------


def _setup_converted(
    client: TestClient, project_id: str
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """建立并转换一条付款，返回 (合同, 付款, 转换记录)。"""
    _seed_subjects(client, project_id)
    contract, _ = _setup_contract(client, project_id)
    payment = _paid_payment(client, project_id, contract["id"])
    record = _data(_convert(client, project_id, payment["id"]), 201)["record"]
    return contract, payment, record


def _contract_state(app: Any, project_id: str, contract_id: str) -> Any:
    return app.state.subcontract_repository._pd(project_id).contracts[contract_id]


def _party_state(app: Any, project_id: str, party_id: str) -> Any:
    return app.state.subcontract_repository._pd(project_id).parties[party_id]


def _assert_source_changed(
    app: Any, client: TestClient, project_id: str, payment_id: str, record: dict[str, Any]
) -> None:
    """来源变更后：预览与转换记录均标记，成本支出与历史快照均不被改写，重转返回 409。"""
    before_expense = _data(
        client.get(_cost_module_url(project_id, f"/expenses/{record['expense_id']}"))
    )

    row = _row(_preview(client, project_id), payment_id)
    assert row["status"] == "source_changed"
    assert row["source_changed"] is True
    assert row["converted"] is True

    conversions = _data(client.get(_cost_url(project_id, "/conversions")))
    assert conversions[0]["source_changed"] is True

    # 不修改已生成成本支出
    after_expense = _data(
        client.get(_cost_module_url(project_id, f"/expenses/{record['expense_id']}"))
    )
    assert after_expense == before_expense
    assert after_expense["amount"] == record["net_amount"]
    assert after_expense["status"] == "draft"

    # 不修改历史转换快照
    assert conversions[0] == {**record, "source_changed": True}

    # 来源变更后不能再次转换
    message = _error(_convert(client, project_id, payment_id, request_id="req-again"), 409)
    assert "来源已变更" in message
    assert len(_expenses(client, project_id)) == 1


def test_contract_name_change_marks_source_changed(
    app: Any, client: TestClient, project_id: str
) -> None:
    contract, payment, record = _setup_converted(client, project_id)
    assert record["source_changed"] is False

    with app.state.subcontract_repository._lock:
        _contract_state(app, project_id, contract["id"]).name = "主体施工分包合同（修订）"

    _assert_source_changed(app, client, project_id, payment["id"], record)


def test_contract_code_change_marks_source_changed(
    app: Any, client: TestClient, project_id: str
) -> None:
    contract, payment, record = _setup_converted(client, project_id)

    with app.state.subcontract_repository._lock:
        _contract_state(app, project_id, contract["id"]).code = "SCT-REVISED"

    _assert_source_changed(app, client, project_id, payment["id"], record)


def test_contract_party_change_marks_source_changed(
    app: Any, client: TestClient, project_id: str
) -> None:
    contract, payment, record = _setup_converted(client, project_id)
    other_party = _data(
        client.post(
            _sub_url(project_id, "/parties"),
            json={"name": "另一分包单位", "credit_code": "91310115MA1K000099"},
        ),
        201,
    )

    with app.state.subcontract_repository._lock:
        _contract_state(app, project_id, contract["id"]).party_id = other_party["id"]

    _assert_source_changed(app, client, project_id, payment["id"], record)


def test_party_name_change_marks_source_changed(
    app: Any, client: TestClient, project_id: str
) -> None:
    contract, payment, record = _setup_converted(client, project_id)

    # 分包单位名称可通过真实 PATCH 接口修改
    _data(
        client.patch(
            _sub_url(project_id, f"/parties/{contract['party_id']}"),
            json={"name": "华建分包（更名）"},
        )
    )

    _assert_source_changed(app, client, project_id, payment["id"], record)


def test_party_code_change_marks_source_changed(
    app: Any, client: TestClient, project_id: str
) -> None:
    contract, payment, record = _setup_converted(client, project_id)

    with app.state.subcontract_repository._lock:
        _party_state(app, project_id, contract["party_id"]).code = "SPU-REVISED"

    _assert_source_changed(app, client, project_id, payment["id"], record)


def test_party_deleted_marks_source_changed(
    app: Any, client: TestClient, project_id: str
) -> None:
    contract, payment, record = _setup_converted(client, project_id)

    with app.state.subcontract_repository._lock:
        app.state.subcontract_repository._pd(project_id).parties.pop(contract["party_id"])

    _assert_source_changed(app, client, project_id, payment["id"], record)


def test_contract_deleted_marks_source_changed(
    app: Any, client: TestClient, project_id: str
) -> None:
    contract, payment, record = _setup_converted(client, project_id)

    with app.state.subcontract_repository._lock:
        app.state.subcontract_repository._pd(project_id).contracts.pop(contract["id"])

    _assert_source_changed(app, client, project_id, payment["id"], record)


def test_unrelated_field_changes_do_not_mark_source_changed(
    app: Any, client: TestClient, project_id: str
) -> None:
    contract, payment, _record = _setup_converted(client, project_id)
    now = datetime.now(UTC)

    with app.state.subcontract_repository._lock:
        _contract_state(app, project_id, contract["id"]).note = "合同备注变化"
        _contract_state(app, project_id, contract["id"]).updated_at = now + timedelta(days=3)
        _party_state(app, project_id, contract["party_id"]).note = "分包单位备注变化"
        _party_state(app, project_id, contract["party_id"]).contact = "新联系人"
        _party_state(app, project_id, contract["party_id"]).updated_at = now + timedelta(days=3)
        repo_pd = app.state.subcontract_repository._pd(project_id)
        repo_pd.payments[payment["id"]].note = "付款备注变化"
        repo_pd.payments[payment["id"]].updated_at = now + timedelta(days=3)

    row = _row(_preview(client, project_id), payment["id"])
    assert row["status"] == "already_converted"
    assert row["source_changed"] is False
    assert _data(client.get(_cost_url(project_id, "/conversions")))[0]["source_changed"] is False


def test_fingerprint_covers_contract_and_party() -> None:
    """单元层：合同与分包单位关键字段变化都改变指纹，备注不改变指纹。"""
    now = datetime.now(UTC)
    contract = SubcontractContract.model_construct(
        id="sct_1", code="SCT-001", name="合同", party_id="spu_1", note="", updated_at=now
    )
    party = SubcontractParty.model_construct(id="spu_1", code="SPU-001", name="分包", note="")
    payment = SubcontractPayment(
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
    base = source_fingerprint(payment, contract, party)

    assert source_fingerprint(payment, contract.model_copy(update={"note": "x"}), party) == base
    assert (
        source_fingerprint(payment, contract, party.model_copy(update={"note": "x"})) == base
    )
    assert source_fingerprint(payment, contract.model_copy(update={"name": "改"}), party) != base
    assert source_fingerprint(payment, contract.model_copy(update={"code": "改"}), party) != base
    assert (
        source_fingerprint(payment, contract.model_copy(update={"party_id": "改"}), party) != base
    )
    assert source_fingerprint(payment, contract, party.model_copy(update={"name": "改"})) != base
    assert source_fingerprint(payment, contract, party.model_copy(update={"code": "改"})) != base
    assert source_fingerprint(payment, None, None) != base
    assert source_fingerprint(payment, contract, None) != base
    assert source_fingerprint(payment, None, party) != base


def test_delete_expense_guard_rejects_confirmed(
    app: Any, client: TestClient, project_id: str
) -> None:
    """补偿回滚只删除草稿；已确认支出必须走更正流程（回滚不会破坏业务规则）。"""
    _seed_subjects(client, project_id)
    contract, _ = _setup_contract(client, project_id)
    payment = _paid_payment(client, project_id, contract["id"])
    record = _data(_convert(client, project_id, payment["id"]), 201)["record"]
    _data(client.post(_cost_module_url(project_id, f"/expenses/{record['expense_id']}/confirm")))

    costs = app.state.cost_repository
    with pytest.raises(BusinessRuleError):
        costs.delete_expense(project_id, record["expense_id"])
    assert isinstance(costs.get_expense(project_id, record["expense_id"]), Expense)


def _input(payment_id: str, *, request_id: str) -> SubcontractCostConversionInput:
    return SubcontractCostConversionInput(payment_id=payment_id, request_id=request_id)
