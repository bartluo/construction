"""P1-INTEGRATION-021：人工费成本支出向 WBS 任务分摊专项测试。

全部通过真实 FastAPI TestClient + InMemory Repository 业务链路验证：准入、金额精度与上限、
累计与并发上限、幂等与参数冲突、多任务金额、WBS / 项目汇总、来源追溯、失败不留孤立记录，
以及原成本支出与工资原始记录不被修改。
"""

from __future__ import annotations

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app

BASE = "/api/v1/projects"
USCC = "91110108MA01ABCD2K"
ID_1 = "110101199001011237"


@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    get_settings.cache_clear()
    with TestClient(create_app()) as test_client:
        yield test_client
    get_settings.cache_clear()


def _data(response: Any, status_code: int = 200) -> Any:
    assert response.status_code == status_code, response.text
    return response.json()["data"]


def _error(response: Any, status_code: int) -> str:
    assert response.status_code == status_code, response.text
    return str(response.json()["error"]["message"])


def _project(client: TestClient) -> str:
    token = uuid4().hex[:8]
    return str(
        _data(client.post(BASE, json={"code": f"P-LA-{token}", "name": f"人工费分摊{token}"}), 201)[
            "id"
        ]
    )


def _task(
    client: TestClient,
    project_id: str,
    code: str = "1.1",
    name: str = "钢筋工程",
    *,
    status: str = "not_started",
    parent_id: str | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {"code": code, "name": name, "status": status}
    if status == "completed":
        payload["actual_percent"] = 100
    if parent_id is not None:
        payload["parent_id"] = parent_id
    return dict(_data(client.post(f"{BASE}/{project_id}/wbs", json=payload), 201))


def _subject(client: TestClient, project_id: str, subject_type: str = "labor") -> dict[str, Any]:
    code = "01" if subject_type == "labor" else "02"
    name = "人工费" if subject_type == "labor" else "材料费"
    return dict(
        _data(
            client.post(
                f"{BASE}/{project_id}/cost/subjects",
                json={"code": code, "name": name, "subject_type": subject_type},
            ),
            201,
        )
    )


def _expense(
    client: TestClient,
    project_id: str,
    subject_id: str,
    *,
    amount: str = "10000.00",
    name: str = "人工费-张三-2026-02 工资",
    confirm: bool = True,
) -> dict[str, Any]:
    expense = _data(
        client.post(
            f"{BASE}/{project_id}/cost/expenses",
            json={
                "subject_id": subject_id,
                "name": name,
                "amount": amount,
                "spent_on": "2026-02-28",
            },
        ),
        201,
    )
    if confirm:
        expense = _data(
            client.post(f"{BASE}/{project_id}/cost/expenses/{expense['id']}/confirm")
        )
    return dict(expense)


def _alloc(
    client: TestClient,
    project_id: str,
    expense_id: str,
    task_id: str,
    amount: str,
    *,
    request_id: str | None = None,
    note: str = "",
) -> Any:
    return client.post(
        f"{BASE}/{project_id}/labor-cost-allocations/records",
        json={
            "expense_id": expense_id,
            "wbs_task_id": task_id,
            "amount": amount,
            "request_id": request_id or uuid4().hex,
            "note": note,
        },
    )


def _alloc_ctx(client: TestClient, ctx: dict[str, Any], amount: str, **kwargs: Any) -> Any:
    """以测试上下文便捷发起分摊：默认使用 ctx 中的支出与第一个 WBS 任务。"""
    return _alloc(
        client,
        ctx["project"],
        ctx.get("expense_id") or ctx["expense"]["id"],
        ctx["task"]["id"],
        amount,
        **kwargs,
    )


def _expense_row(client: TestClient, project_id: str, expense_id: str) -> dict[str, Any]:
    rows = _data(client.get(f"{BASE}/{project_id}/labor-cost-allocations/expenses"))
    return next(item for item in rows if item["expense_id"] == expense_id)


def _ctx(
    client: TestClient, *, amount: str = "10000.00", subject_type: str = "labor"
) -> dict[str, Any]:
    project_id = _project(client)
    subject = _subject(client, project_id, subject_type)
    expense = _expense(client, project_id, subject["id"], amount=amount)
    task = _task(client, project_id)
    return {"project": project_id, "subject": subject, "expense": expense, "task": task}


# ==================== 准入 ====================
def test_confirmed_labor_expense_allocatable(client: TestClient) -> None:
    ctx = _ctx(client)
    row = _expense_row(client, ctx["project"], ctx["expense"]["id"])
    assert row["status"] == "allocatable"
    assert Decimal(row["expense_amount"]) == Decimal("10000.00")
    assert Decimal(row["allocated_amount"]) == Decimal("0.00")
    assert Decimal(row["remaining_amount"]) == Decimal("10000.00")
    result = _data(_alloc_ctx(client, ctx, "3000.00"), 201)
    record = result["record"]
    assert Decimal(record["amount"]) == Decimal("3000.00")
    assert record["wbs_task_code"] == "1.1"
    assert record["wbs_task_name"] == "钢筋工程"
    assert record["subject_name"] == "人工费"
    assert record["expense_code"] == ctx["expense"]["code"]
    assert record["request_id"]


def test_draft_expense_rejected(client: TestClient) -> None:
    ctx = _ctx(client)
    draft = _expense(client, ctx["project"], ctx["subject"]["id"], name="草稿支出", confirm=False)
    row = _expense_row(client, ctx["project"], draft["id"])
    assert row["allocatable"] is False
    assert row["status"] == "not_allocatable"
    assert "确认" in row["reason"]
    draft_message = _error(
        _alloc(client, ctx["project"], draft["id"], ctx["task"]["id"], "1.00"), 422
    )
    assert "草稿" in draft_message


def test_non_labor_subject_rejected(client: TestClient) -> None:
    project_id = _project(client)
    subject = _subject(client, project_id, "material")
    expense = _expense(client, project_id, subject["id"])
    task = _task(client, project_id)
    rows = _data(client.get(f"{BASE}/{project_id}/labor-cost-allocations/expenses"))
    assert all(item["expense_id"] != expense["id"] for item in rows)
    message = _error(_alloc(client, project_id, expense["id"], task["id"], "1.00"), 422)
    assert "人工费科目" in message
    detail = _data(
        client.get(f"{BASE}/{project_id}/labor-cost-allocations/expenses/{expense['id']}")
    )
    assert detail["expense"]["allocatable"] is False
    assert "人工费科目" in detail["expense"]["reason"]


def test_cancelled_expense_rejected(client: TestClient) -> None:
    ctx = _ctx(client)
    _data(client.post(f"{BASE}/{ctx['project']}/cost/expenses/{ctx['expense']['id']}/cancel"))
    message = _error(
        _alloc(client, ctx["project"], ctx["expense"]["id"], ctx["task"]["id"], "1.00"), 422
    )
    assert "取消" in message


def test_missing_expense_or_task_rejected(client: TestClient) -> None:
    ctx = _ctx(client)
    assert "不存在" in _error(
        _alloc(client, ctx["project"], uuid4().hex, ctx["task"]["id"], "1.00"), 404
    )
    assert "WBS 任务不存在" in _error(
        _alloc(client, ctx["project"], ctx["expense"]["id"], uuid4().hex, "1.00"), 404
    )


def test_completed_task_rejected(client: TestClient) -> None:
    ctx = _ctx(client)
    done = _task(client, ctx["project"], code="1.2", name="已完成任务", status="completed")
    message = _error(
        _alloc(client, ctx["project"], ctx["expense"]["id"], done["id"], "1.00"), 422
    )
    assert "已完成" in message


def test_cross_project_rejected(client: TestClient) -> None:
    first = _ctx(client)
    second_project = _project(client)
    other_task = _task(client, second_project)
    assert _error(
        _alloc(client, first["project"], first["expense"]["id"], other_task["id"], "1.00"), 404
    ) != ""
    assert _error(
        _alloc(client, second_project, first["expense"]["id"], other_task["id"], "1.00"), 404
    ) != ""
    assert _data(client.get(f"{BASE}/{first['project']}/labor-cost-allocations/records")) == []


# ==================== 金额 ====================
def test_amount_precision_round_half_up(client: TestClient) -> None:
    ctx = _ctx(client)
    record = _data(
        _alloc(client, ctx["project"], ctx["expense"]["id"], ctx["task"]["id"], "10.005"), 201
    )["record"]
    assert record["amount"] == "10.01"
    record = _data(
        _alloc(client, ctx["project"], ctx["expense"]["id"], ctx["task"]["id"], "10.004"), 201
    )["record"]
    assert record["amount"] == "10.00"


@pytest.mark.parametrize("amount", ["0", "-1.00"])
def test_non_positive_amount_rejected(client: TestClient, amount: str) -> None:
    ctx = _ctx(client)
    response = _alloc(client, ctx["project"], ctx["expense"]["id"], ctx["task"]["id"], amount)
    assert response.status_code in (400, 422), response.text
    assert _data(client.get(f"{BASE}/{ctx['project']}/labor-cost-allocations/records")) == []


def test_single_allocation_over_limit_rejected(client: TestClient) -> None:
    ctx = _ctx(client, amount="5000.00")
    message = _error(
        _alloc(client, ctx["project"], ctx["expense"]["id"], ctx["task"]["id"], "5000.01"), 422
    )
    assert "剩余可分摊金额" in message


def test_cumulative_limit_enforced(client: TestClient) -> None:
    ctx = _ctx(client, amount="1000.00")
    _data(_alloc(client, ctx["project"], ctx["expense"]["id"], ctx["task"]["id"], "600.00"), 201)
    _data(_alloc(client, ctx["project"], ctx["expense"]["id"], ctx["task"]["id"], "400.00"), 201)
    message = _error(
        _alloc(client, ctx["project"], ctx["expense"]["id"], ctx["task"]["id"], "0.01"), 422
    )
    assert "剩余可分摊金额" in message
    row = _expense_row(client, ctx["project"], ctx["expense"]["id"])
    assert Decimal(row["allocated_amount"]) == Decimal("1000.00")
    assert Decimal(row["remaining_amount"]) == Decimal("0.00")
    assert row["status"] == "fully_allocated"


def test_concurrent_allocations_never_exceed_limit(client: TestClient) -> None:
    ctx = _ctx(client, amount="1000.00")

    def attempt(_: int) -> int:
        return _alloc(
            client, ctx["project"], ctx["expense"]["id"], ctx["task"]["id"], "300.00"
        ).status_code

    with ThreadPoolExecutor(max_workers=8) as pool:
        codes = list(pool.map(attempt, range(8)))
    assert codes.count(201) == 3, codes
    assert codes.count(422) == 5, codes
    rows = _data(client.get(f"{BASE}/{ctx['project']}/labor-cost-allocations/records"))
    assert len(rows) == 3
    assert sum(Decimal(item["amount"]) for item in rows) == Decimal("900.00")


# ==================== 幂等 ====================
def test_request_id_idempotent_replay(client: TestClient) -> None:
    ctx = _ctx(client)
    request_id = uuid4().hex
    first = _data(
        _alloc(
            client, ctx["project"], ctx["expense"]["id"], ctx["task"]["id"], "100.00",
            request_id=request_id,
        ),
        201,
    )
    replay = _data(
        _alloc(
            client, ctx["project"], ctx["expense"]["id"], ctx["task"]["id"], "100.00",
            request_id=request_id,
        ),
        201,
    )
    assert replay["idempotent_replay"] is True
    assert replay["record"]["id"] == first["record"]["id"]
    assert len(_data(client.get(f"{BASE}/{ctx['project']}/labor-cost-allocations/records"))) == 1


def test_request_id_conflict_rejected(client: TestClient) -> None:
    ctx = _ctx(client)
    request_id = uuid4().hex
    _data(
        _alloc(
            client, ctx["project"], ctx["expense"]["id"], ctx["task"]["id"], "100.00",
            request_id=request_id,
        ),
        201,
    )
    message = _error(
        _alloc(
            client, ctx["project"], ctx["expense"]["id"], ctx["task"]["id"], "200.00",
            request_id=request_id,
        ),
        422,
    )
    assert "request_id 已存在但请求参数不同" in message


def test_batch_lines_with_distinct_request_ids(client: TestClient) -> None:
    """FIX-01：同一批次每行独立 request_id，各任务独立成功，失败行用原 request_id 重试。"""
    ctx = _ctx(client)
    task_b = _task(client, ctx["project"], code="1.2", name="模板工程")
    first_id, second_id = uuid4().hex, uuid4().hex
    first = _data(
        _alloc(
            client, ctx["project"], ctx["expense"]["id"], ctx["task"]["id"], "3000.00",
            request_id=first_id, note="首层钢筋",
        ),
        201,
    )
    assert first["record"]["wbs_task_id"] == ctx["task"]["id"]
    # 第二行首次失败：任务属于其他项目，不留下记录
    other_project = _project(client)
    _error(
        _alloc(
            client, ctx["project"], ctx["expense"]["id"], other_project, "1500.50",
            request_id=second_id, note="模板",
        ),
        404,
    )
    # 用原 request_id 与正确任务重试失败行成功
    second = _data(
        _alloc(
            client, ctx["project"], ctx["expense"]["id"], task_b["id"], "1500.50",
            request_id=second_id, note="模板",
        ),
        201,
    )
    assert second["idempotent_replay"] is False
    # 同 request_id 改金额仍被指纹校验拒绝
    message = _error(
        _alloc(
            client, ctx["project"], ctx["expense"]["id"], task_b["id"], "1600.00",
            request_id=second_id, note="模板",
        ),
        422,
    )
    assert "request_id 已存在但请求参数不同" in message
    # 已成功行以原 request_id 幂等返回原记录，不重复创建
    replay = _data(
        _alloc(
            client, ctx["project"], ctx["expense"]["id"], ctx["task"]["id"], "3000.00",
            request_id=first_id, note="首层钢筋",
        ),
        201,
    )
    assert replay["idempotent_replay"] is True
    assert replay["record"]["id"] == first["record"]["id"]
    records = _data(client.get(f"{BASE}/{ctx['project']}/labor-cost-allocations/records"))
    assert len(records) == 2
    assert {item["wbs_task_id"] for item in records} == {ctx["task"]["id"], task_b["id"]}
    assert Decimal(second["record"]["amount"]) == Decimal("1500.50")
    row = _expense_row(client, ctx["project"], ctx["expense"]["id"])
    assert Decimal(row["allocated_amount"]) == Decimal("4500.50")
    assert Decimal(row["remaining_amount"]) == Decimal("5499.50")


def test_concurrent_same_request_id_single_record(client: TestClient) -> None:
    ctx = _ctx(client)
    request_id = uuid4().hex

    def attempt(_: int) -> int:
        return _alloc(
            client, ctx["project"], ctx["expense"]["id"], ctx["task"]["id"], "100.00",
            request_id=request_id,
        ).status_code

    with ThreadPoolExecutor(max_workers=8) as pool:
        codes = list(pool.map(attempt, range(8)))
    assert set(codes) == {201}, codes
    records = _data(client.get(f"{BASE}/{ctx['project']}/labor-cost-allocations/records"))
    assert len(records) == 1


# ==================== 汇总 ====================
def test_multi_task_allocation_and_summaries(client: TestClient) -> None:
    ctx = _ctx(client, amount="10000.00")
    second = _task(client, ctx["project"], code="1.2", name="模板工程")
    _data(_alloc(client, ctx["project"], ctx["expense"]["id"], ctx["task"]["id"], "6000.00"), 201)
    _data(_alloc(client, ctx["project"], ctx["expense"]["id"], second["id"], "2500.50"), 201)

    row = _expense_row(client, ctx["project"], ctx["expense"]["id"])
    assert Decimal(row["allocated_amount"]) == Decimal("8500.50")
    assert Decimal(row["remaining_amount"]) == Decimal("1499.50")
    assert row["status"] == "partial"
    assert row["allocation_count"] == 2

    first_task = _data(
        client.get(f"{BASE}/{ctx['project']}/labor-cost-allocations/tasks/{ctx['task']['id']}")
    )
    assert Decimal(first_task["actual_labor_cost"]) == Decimal("6000.00")
    assert first_task["line_count"] == 1
    assert first_task["lines"][0]["expense_code"] == ctx["expense"]["code"]

    second_task = _data(
        client.get(f"{BASE}/{ctx['project']}/labor-cost-allocations/tasks/{second['id']}")
    )
    assert Decimal(second_task["actual_labor_cost"]) == Decimal("2500.50")

    summary = _data(client.get(f"{BASE}/{ctx['project']}/labor-cost-allocations/summary"))
    assert Decimal(summary["confirmed_labor_expense_amount"]) == Decimal("10000.00")
    assert Decimal(summary["allocated_amount"]) == Decimal("8500.50")
    assert Decimal(summary["unallocated_amount"]) == Decimal("1499.50")
    assert summary["allocation_count"] == 2
    assert len(summary["tasks"]) == 2

    # 成本汇总：分摊不改变已确认实际支出
    cost_summary = _data(client.get(f"{BASE}/{ctx['project']}/cost/summary"))
    assert Decimal(cost_summary["confirmed_expense_total"]) == Decimal("10000.00")


def test_draft_expense_not_in_task_cost(client: TestClient) -> None:
    ctx = _ctx(client)
    draft = _expense(client, ctx["project"], ctx["subject"]["id"], name="草稿支出", confirm=False)
    task = _data(
        client.get(f"{BASE}/{ctx['project']}/labor-cost-allocations/tasks/{ctx['task']['id']}")
    )
    assert Decimal(task["actual_labor_cost"]) == Decimal("0.00")
    assert _expense_row(client, ctx["project"], draft["id"])["allocatable"] is False


def test_expense_detail_history(client: TestClient) -> None:
    ctx = _ctx(client)
    _data(
        _alloc(
            client, ctx["project"], ctx["expense"]["id"], ctx["task"]["id"], "100.00",
            note="首层钢筋",
        ),
        201,
    )
    detail = _data(
        client.get(f"{BASE}/{ctx['project']}/labor-cost-allocations/expenses/{ctx['expense']['id']}")
    )
    assert detail["expense"]["expense_id"] == ctx["expense"]["id"]
    assert len(detail["records"]) == 1
    assert detail["records"][0]["note"] == "首层钢筋"
    assert detail["amount_rule"]
    assert detail["boundary"]


# ==================== 来源追溯 ====================
def _labor_context(client: TestClient) -> dict[str, Any]:
    """通过 P1-INTEGRATION-020 链路生成人工费支出草稿并确认，再建 WBS 任务。"""
    project_id = _project(client)
    subject = _data(
        client.post(
            f"{BASE}/{project_id}/cost/subjects/seed-defaults", json={}
        ),
        201,
    )
    labor_subject = next(item for item in subject if item["subject_type"] == "labor")
    company = _data(
        client.post(
            f"{BASE}/{project_id}/labor/companies",
            json={"name": "华建劳务公司", "credit_code": USCC},
        ),
        201,
    )
    person = _data(
        client.post(
            f"{BASE}/{project_id}/labor/persons",
            json={
                "name": "张三",
                "phone": "13812345678",
                "id_number": ID_1,
                "company_id": company["id"],
            },
        ),
        201,
    )
    wage = _data(
        client.post(
            f"{BASE}/{project_id}/labor/wages",
            json={
                "person_id": person["id"],
                "month": "2026-02",
                "base_amount": "8000",
                "overtime_amount": "0",
                "bonus": "0",
                "deduction": "0",
            },
        ),
        201,
    )
    for action in ("submit", "confirm"):
        _data(client.post(f"{BASE}/{project_id}/labor/wages/{wage['id']}/{action}", json={}))
    conversion = _data(
        client.post(
            f"{BASE}/{project_id}/labor-costs/conversions",
            json={"wage_id": wage["id"], "request_id": uuid4().hex},
        ),
        201,
    )["record"]
    _data(client.post(f"{BASE}/{project_id}/cost/expenses/{conversion['expense_id']}/confirm"))
    task = _task(client, project_id)
    return {
        "project": project_id,
        "wage": wage,
        "conversion": conversion,
        "expense_id": conversion["expense_id"],
        "labor_subject": labor_subject,
        "task": task,
    }


def test_source_trace_from_wage_conversion(client: TestClient) -> None:
    ctx = _labor_context(client)
    record = _data(
        _alloc(client, ctx["project"], ctx["expense_id"], ctx["task"]["id"], "8000.00"), 201
    )["record"]
    assert record["labor_conversion_id"] == ctx["conversion"]["id"]
    assert record["wage_id"] == ctx["wage"]["id"]
    assert record["wage_code"] == ctx["wage"]["code"]
    task = _data(
        client.get(f"{BASE}/{ctx['project']}/labor-cost-allocations/tasks/{ctx['task']['id']}")
    )
    assert task["lines"][0]["wage_code"] == ctx["wage"]["code"]
    row = _expense_row(client, ctx["project"], ctx["expense_id"])
    assert row["wage_id"] == ctx["wage"]["id"]
    assert row["source_changed"] is False


def test_expense_amount_change_marks_source_changed(client: TestClient) -> None:
    ctx = _labor_context(client)
    _data(_alloc(client, ctx["project"], ctx["expense_id"], ctx["task"]["id"], "5000.00"), 201)
    _data(
        client.post(
            f"{BASE}/{ctx['project']}/cost/expenses/{ctx['expense_id']}/corrections",
            json={"corrected_amount": "4000.00", "reason": "应发金额更正"},
        )
    )
    records = _data(client.get(f"{BASE}/{ctx['project']}/labor-cost-allocations/records"))
    assert records[0]["source_changed"] is True
    assert "成本支出金额" in records[0]["source_changed_reason"]
    assert Decimal(records[0]["amount"]) == Decimal("5000.00")
    task = _data(
        client.get(f"{BASE}/{ctx['project']}/labor-cost-allocations/tasks/{ctx['task']['id']}")
    )
    assert Decimal(task["actual_labor_cost"]) == Decimal("0.00")
    assert task["lines"][0]["source_changed"] is True


def test_wage_correction_marks_source_changed(client: TestClient) -> None:
    ctx = _labor_context(client)
    _data(_alloc(client, ctx["project"], ctx["expense_id"], ctx["task"]["id"], "8000.00"), 201)
    # 更正应发金额（bonus 由 0 变为 500），工资来源指纹随 gross_amount 变化
    _data(
        client.post(
            f"{BASE}/{ctx['project']}/labor/wages/{ctx['wage']['id']}/correct",
            json={"reason": "奖金更正", "operator": "财务", "patch": {"bonus": "500"}},
        )
    )
    wages = _data(client.get(f"{BASE}/{ctx['project']}/labor/wages?limit=100"))
    corrected = next(item for item in wages if item["id"] == ctx["wage"]["id"])
    assert Decimal(corrected["gross_amount"]) == Decimal("8500.00")
    row = _expense_row(client, ctx["project"], ctx["expense_id"])
    assert row["source_changed"] is True
    assert row["source_changed_reason"]
    task = _data(
        client.get(f"{BASE}/{ctx['project']}/labor-cost-allocations/tasks/{ctx['task']['id']}")
    )
    assert task["lines"][0]["source_changed"] is True
    assert Decimal(task["actual_labor_cost"]) == Decimal("0.00")


# ==================== 原记录不被修改 ====================
def test_origin_records_untouched(client: TestClient) -> None:
    ctx = _labor_context(client)
    expense_before = _data(client.get(f"{BASE}/{ctx['project']}/cost/expenses?limit=100"))
    wage_before = _data(client.get(f"{BASE}/{ctx['project']}/labor/wages?limit=100"))
    task_before = _data(client.get(f"{BASE}/{ctx['project']}/wbs/{ctx['task']['id']}"))
    _data(_alloc(client, ctx["project"], ctx["expense_id"], ctx["task"]["id"], "8000.00"), 201)
    assert _data(client.get(f"{BASE}/{ctx['project']}/cost/expenses?limit=100")) == expense_before
    assert _data(client.get(f"{BASE}/{ctx['project']}/labor/wages?limit=100")) == wage_before
    task_after = _data(client.get(f"{BASE}/{ctx['project']}/wbs/{ctx['task']['id']}"))
    for field in ("status", "actual_percent", "planned_start", "planned_end", "updated_at"):
        assert task_after[field] == task_before[field], field


def test_failed_allocation_leaves_no_record(client: TestClient) -> None:
    ctx = _ctx(client, amount="100.00")
    assert _alloc_ctx(client, ctx, "100.01").status_code == 422
    assert _data(client.get(f"{BASE}/{ctx['project']}/labor-cost-allocations/records")) == []
    assert _data(client.get(f"{BASE}/{ctx['project']}/labor-cost-allocations/summary"))[
        "allocation_count"
    ] == 0
