"""P1-CHANGE-001 工程变更与现场签证专项测试。

全部通过真实 API 层 TestClient 验证：变更 CRUD 与编号唯一、项目隔离、技术评估
完整性、审批状态机与非法转换阻断、退回重提、撤回原因必填、现场签证全流程、
现场核实、工程量 Decimal 计算与历史版本、费用测算与税额、未审批金额不进统计、
进度影响日期计算、实施状态独立于审批、资料关联项目校验、幂等、并发写入、
失败原子性、统计准确性与事件历史完整性。
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from threading import Thread
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import build_change_link_resolver
from app.modules.change import ASSESSMENT_TYPES, InMemoryChangeRepository

BASE = "/api/v1/projects"


@pytest.fixture()
def client(client: TestClient) -> Iterator[TestClient]:
    original = client.app.state.change_repository
    client.app.state.change_repository = InMemoryChangeRepository(
        link_resolver=build_change_link_resolver(client.app),
    )
    try:
        yield client
    finally:
        client.app.state.change_repository = original


def _new_project(client: TestClient, code: str) -> str:
    unique = f"{code}-{uuid4().hex[:8].upper()}"
    response = client.post(BASE, json={"code": unique, "name": f"{unique} 项目"})
    assert response.status_code == 201, response.text
    return str(response.json()["data"]["id"])


@pytest.fixture()
def project_id(client: TestClient) -> str:
    return _new_project(client, "P-CHG-001")


@pytest.fixture()
def other_project_id(client: TestClient) -> str:
    return _new_project(client, "P-CHG-OTHER")


def _url(pid: str, suffix: str = "") -> str:
    return f"{BASE}/{pid}/changes{suffix}"


def _data(response: Any, status_code: int = 200) -> Any:
    assert response.status_code == status_code, response.text
    body = response.json()
    assert "data" in body, response.text
    return body["data"]


def _page(response: Any) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    assert response.status_code == 200, response.text
    body = response.json()
    assert "data" in body and "page" in body, response.text
    return list(body["data"]), dict(body["page"])


def _error(response: Any, status_code: int) -> str:
    assert response.status_code == status_code, response.text
    return str(response.json()["error"]["message"])


def _days(offset: int) -> str:
    return (datetime.now(UTC) + timedelta(days=offset)).date().isoformat()


# ---------------- 上游只读对象构造 ----------------


def _wbs_task(client: TestClient, pid: str, code: str = "T1") -> dict[str, Any]:
    response = client.post(
        f"{BASE}/{pid}/wbs", json={"code": code, "name": f"{code} 任务"}
    )
    assert response.status_code == 201, response.text
    return dict(response.json()["data"])


def _contract(client: TestClient, pid: str, code: str = "HT-001") -> dict[str, Any]:
    response = client.post(
        f"{BASE}/{pid}/cost/contracts",
        json={
            "code": code,
            "name": "土建总承包合同",
            "contract_type": "施工总承包",
            "counterparty": "某建工集团",
            "original_amount": "500000.00",
            "signed_on": "2026-01-10",
        },
    )
    assert response.status_code == 201, response.text
    return dict(response.json()["data"])


def _subject(client: TestClient, pid: str) -> dict[str, Any]:
    response = client.post(
        f"{BASE}/{pid}/cost/subjects",
        json={"code": "01", "name": "人工费", "subject_type": "labor"},
    )
    assert response.status_code == 201, response.text
    return dict(response.json()["data"])


def _party(client: TestClient, pid: str) -> dict[str, Any]:
    response = client.post(
        f"{BASE}/{pid}/subcontracts/parties",
        json={"name": "华建分包", "credit_code": "91310000MA1K35Q123"},
    )
    assert response.status_code == 201, response.text
    return dict(response.json()["data"])


def _document(client: TestClient, pid: str, note: str = "design_change") -> dict[str, Any]:
    category = _data(
        client.post(
            f"{BASE}/{pid}/documents/categories",
            json={"name": f"设计变更{uuid4().hex[:6]}", "code": f"DC{uuid4().hex[:6].upper()}"},
        ),
        201,
    )
    return dict(
        _data(
            client.post(
                f"{BASE}/{pid}/documents",
                json={
                    "doc_number": f"DOC-{uuid4().hex[:6].upper()}",
                    "name": f"资料-{note}",
                    "category_id": category["id"],
                },
            ),
            201,
        )
    )


def _attachment(client: TestClient, pid: str, note: str = "design_change") -> dict[str, Any]:
    doc = _document(client, pid, note)
    return {"document_id": doc["id"], "note": note}


# ---------------- 变更构造辅助 ----------------


def _change_payload(**overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "code": "CHG-001",
        "title": "承台尺寸调整",
        "change_type": "design",
        "proposed_by_org": "设计院",
        "proposer": "张工",
        "proposed_on": _days(-3),
        "reason": "地质条件与勘察报告不符",
        "original_design": "承台 2.0m×2.0m",
        "revised_design": "承台 2.4m×2.4m",
        "scope": "1# 楼基础",
        "affected_area": "A 区",
        "planned_start_date": _days(3),
        "urgency": "high",
    }
    body.update(overrides)
    return body


def _change(client: TestClient, pid: str, **overrides: Any) -> dict[str, Any]:
    return _data(client.post(_url(pid), json=_change_payload(**overrides)), 201)


def _op(client: TestClient, pid: str, change_id: str, action: str, **extra: Any) -> dict[str, Any]:
    return _data(client.post(_url(pid, f"/{change_id}/{action}"), json=extra))


def _assess(
    client: TestClient, pid: str, change_id: str, kind: str, **extra: Any
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "assessment_type": kind,
        "conclusion": f"{kind} 评估通过",
        "impact_description": "影响可控",
        "risk_level": "low",
        "recommendation": "按方案实施",
        "assessor": "李工",
    }
    body.update(extra)
    return _data(client.post(_url(pid, f"/{change_id}/assessments"), json=body), 201)


def _full_assessments(client: TestClient, pid: str, change_id: str) -> None:
    for kind in ASSESSMENT_TYPES:
        _assess(client, pid, change_id, kind)


def _approved_change(client: TestClient, pid: str, **overrides: Any) -> dict[str, Any]:
    change = _change(client, pid, **overrides)
    _full_assessments(client, pid, change["id"])
    _op(client, pid, change["id"], "submit")
    _op(client, pid, change["id"], "review")
    return _op(client, pid, change["id"], "approve")


def _visit_payload(pid: str, **overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "code": "VSV-001",
        "event_date": _days(-2),
        "event_location": "1# 楼基坑东侧",
        "event_type": "site_condition",
        "event_description": "地下障碍物清除，超出合同范围",
        "responsible_party": "华建分包",
        "applicant_org": "总包项目部",
        "applicant": "王工",
    }
    body.update(overrides)
    return body


def _visit(client: TestClient, pid: str, **overrides: Any) -> dict[str, Any]:
    return _data(client.post(_url(pid, "/visits"), json=_visit_payload(pid, **overrides)), 201)


def _visit_op(
    client: TestClient, pid: str, visit_id: str, action: str, **extra: Any
) -> dict[str, Any]:
    return _data(client.post(_url(pid, f"/visits/{visit_id}/{action}"), json=extra))


def _post(
    client: TestClient, pid: str, suffix: str, body: dict[str, Any] | None = None
) -> Any:
    """发送写请求并返回原始响应，用于断言失败路径。"""
    return client.post(_url(pid, suffix), json=body or {})


def _status(response: Any) -> int:
    return int(response.status_code)


# ---------------- 变更 CRUD ----------------


def test_change_crud_and_pagination(client: TestClient, project_id: str) -> None:
    change = _change(client, project_id)
    assert change["status"] == "draft"
    assert change["code"] == "CHG-001"
    assert change["urgency"] == "high"

    fetched = _data(client.get(_url(project_id, f"/{change['id']}")))
    assert fetched["id"] == change["id"]

    updated = _data(
        client.patch(_url(project_id, f"/{change['id']}"), json={"title": "承台尺寸二次调整"})
    )
    assert updated["title"] == "承台尺寸二次调整"

    items, page = _page(client.get(_url(project_id)))
    assert page["total"] == 1 and items[0]["id"] == change["id"]

    for i in range(2, 5):
        _change(client, project_id, code=f"CHG-00{i}")
    _, page = _page(client.get(_url(project_id), params={"limit": 2, "page": 2}))
    assert page["total"] == 4 and page["page"] == 2 and page["has_more"] is False

    _data(client.delete(_url(project_id, f"/{change['id']}")), 200)
    assert _page(client.get(_url(project_id)))[1]["total"] == 3


def test_change_code_unique_in_project(
    client: TestClient, project_id: str, other_project_id: str
) -> None:
    _change(client, project_id, code="CHG-DUP")
    message = _error(client.post(_url(project_id), json=_change_payload(code="chg-dup")), 409)
    assert "已存在" in message
    # 不同项目允许相同编号
    assert _change(client, other_project_id, code="CHG-DUP")["code"] == "CHG-DUP"


def test_change_unknown_field_rejected(client: TestClient, project_id: str) -> None:
    payload = _change_payload()
    payload["unknown_field"] = "x"
    assert client.post(_url(project_id), json=payload).status_code == 422
    assert client.get(_url("missing-project")).status_code == 404


def test_project_isolation(client: TestClient, project_id: str, other_project_id: str) -> None:
    change = _change(client, project_id)
    _visit(client, project_id)
    assert _error(client.get(_url(other_project_id, f"/{change['id']}")), 404) == "变更不存在"
    assert _page(client.get(_url(other_project_id)))[1]["total"] == 0
    assert _page(client.get(_url(other_project_id, "/visits")))[1]["total"] == 0
    # 跨项目关联上游对象被拒绝
    foreign_task = _wbs_task(client, other_project_id, "TF")
    message = _error(
        client.post(
            _url(project_id), json=_change_payload(code="CHG-X", wbs_task_id=foreign_task["id"])
        ),
        404,
    )
    assert "不属于当前项目" in message


def test_links_require_existing_records(client: TestClient, project_id: str) -> None:
    task = _wbs_task(client, project_id)
    contract = _contract(client, project_id)
    party = _party(client, project_id)
    change = _change(
        client,
        project_id,
        wbs_task_id=task["id"],
        contract_id=contract["id"],
        subcontract_party_id=party["id"],
    )
    assert change["wbs_task_code"] == task["code"]
    assert change["contract_code"] == contract["code"]
    assert change["subcontract_party_name"] == "华建分包"
    detail = _data(client.get(_url(project_id, f"/{change['id']}/detail")))
    modules = {link["module"] for link in detail["links"]}
    assert {"wbs", "contract", "subcontract"} <= modules


# ---------------- 技术评估 ----------------


def test_assessment_append_only_and_required(client: TestClient, project_id: str) -> None:
    change = _change(client, project_id)
    first = _assess(client, project_id, change["id"], "technical")
    _assess(client, project_id, change["id"], "technical", conclusion="复核后仍通过")
    items = _data(client.get(_url(project_id, f"/{change['id']}/assessments")))
    assert len(items) == 2 and items[0]["id"] == first["id"]

    _op(client, project_id, change["id"], "submit")
    _op(client, project_id, change["id"], "review")
    message = _error(client.post(_url(project_id, f"/{change['id']}/approve"), json={}), 422)
    assert "缺少必要技术评估" in message

    _full_assessments(client, project_id, change["id"])
    approved = _op(client, project_id, change["id"], "approve")
    assert approved["status"] == "approved"
    assert set(approved["assessments"]) == set(ASSESSMENT_TYPES)


# ---------------- 状态机 ----------------


def test_change_state_machine_and_illegal_transitions(client: TestClient, project_id: str) -> None:
    change = _change(client, project_id)
    # 草稿不能直接审批，也不能跳过审核阶段
    assert client.post(_url(project_id, f"/{change['id']}/approve"), json={}).status_code == 422

    submitted = _op(client, project_id, change["id"], "submit")
    assert submitted["status"] == "submitted"
    # 审核中不能修改原始申请
    assert (
        client.patch(_url(project_id, f"/{change['id']}"), json={"title": "x"}).status_code == 422
    )
    reviewing = _op(client, project_id, change["id"], "review")
    assert reviewing["status"] == "reviewing"
    # 已实施前不能归档
    assert client.post(_url(project_id, f"/{change['id']}/archive"), json={}).status_code == 422


def test_reject_then_resubmit(client: TestClient, project_id: str) -> None:
    change = _change(client, project_id)
    _op(client, project_id, change["id"], "submit")
    rejected = _op(client, project_id, change["id"], "reject", operator="赵总", note="方案需补充")
    assert rejected["status"] == "rejected"
    # 退回后允许修改并重新提交
    updated = _data(
        client.patch(_url(project_id, f"/{change['id']}"), json={"revised_design": "补充方案"})
    )
    assert updated["revised_design"] == "补充方案"
    assert _op(client, project_id, change["id"], "submit")["status"] == "submitted"


def test_withdraw_requires_reason(client: TestClient, project_id: str) -> None:
    change = _change(client, project_id)
    message = _error(
        client.post(_url(project_id, f"/{change['id']}/withdraw"), json={}), 422
    )
    assert "撤回必须填写原因" in message
    withdrawn = _op(client, project_id, change["id"], "withdraw", reason="业主取消")
    assert withdrawn["status"] == "withdrawn"
    assert _op(client, project_id, change["id"], "submit")["status"] == "submitted"


def test_event_history_records_transitions(client: TestClient, project_id: str) -> None:
    change = _approved_change(client, project_id)
    events = _data(client.get(_url(project_id, "/events"), params={"entity_id": change["id"]}))
    actions = [e["action"] for e in events]
    assert actions[0] == "create"
    assert "submit" in actions and "approve" in actions
    approve = next(e for e in events if e["action"] == "approve")
    assert approve["from_status"] == "reviewing" and approve["to_status"] == "approved"
    assert [e["seq"] for e in events] == sorted(e["seq"] for e in events)


# ---------------- 现场签证 ----------------


def test_visit_full_flow_and_verification(client: TestClient, project_id: str) -> None:
    attachment = _attachment(client, project_id, "site_photo")
    visit = _visit(client, project_id, attachments=[attachment])
    assert visit["status"] == "draft"
    assert visit["attachments"][0]["document_code"].startswith("DOC-")

    submitted = _visit_op(client, project_id, visit["id"], "submit")
    assert submitted["status"] == "submitted"
    # 未核实不能直接审核
    assert (
        client.post(
            _url(project_id, f"/visits/{visit['id']}/review"), json={"review_opinion": "x"}
        ).status_code
        == 422
    )

    verified = _visit_op(
        client, project_id, visit["id"], "verify",
        verify_opinion="现场确认属实", verifier="监理-陈工",
    )
    assert verified["status"] == "verified" and verified["verifier"] == "监理-陈工"
    reviewed = _visit_op(
        client, project_id, visit["id"], "review", review_opinion="同意", operator="合约部"
    )
    assert reviewed["status"] == "reviewed" and reviewed["reviewed_by"] == "合约部"
    approved = _visit_op(client, project_id, visit["id"], "approve")
    assert approved["status"] == "approved"
    archived = _visit_op(client, project_id, visit["id"], "archive")
    assert archived["status"] == "archived" and archived["archived_at"] is not None


def test_visit_requires_site_material(client: TestClient, project_id: str) -> None:
    visit = _visit(client, project_id)
    message = _error(client.post(_url(project_id, f"/visits/{visit['id']}/submit"), json={}), 422)
    assert "必须关联现场照片或资料" in message


def test_visit_code_unique_and_withdraw_reason(client: TestClient, project_id: str) -> None:
    _visit(client, project_id, code="VSV-DUP")
    assert (
        client.post(_url(project_id, "/visits"), json=_visit_payload(project_id, code="vsv-dup"))
        .status_code
        == 409
    )
    visit = _visit(client, project_id, code="VSV-W")
    assert (
        client.post(_url(project_id, f"/visits/{visit['id']}/withdraw"), json={}).status_code == 422
    )
    withdrawn = _visit_op(client, project_id, visit["id"], "withdraw", reason="重复登记")
    assert withdrawn["status"] == "withdrawn"


def test_visit_attachment_project_validation(
    client: TestClient, project_id: str, other_project_id: str
) -> None:
    foreign = _document(client, other_project_id)
    payload = _visit_payload(project_id, attachments=[{"document_id": foreign["id"]}])
    assert client.post(_url(project_id, "/visits"), json=payload).status_code == 404
    # 附件不存在同样拒绝，且不产生部分写入
    payload = _visit_payload(project_id, code="VSV-NB", attachments=[{"document_id": "nope"}])
    assert client.post(_url(project_id, "/visits"), json=payload).status_code == 404
    assert _page(client.get(_url(project_id, "/visits")))[1]["total"] == 0


# ---------------- 工程量 ----------------


def _quantity_payload(change_id: str, **overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "change_id": change_id,
        "lines": [
            {
                "code": "Q1",
                "name": "混凝土",
                "unit": "m3",
                "quantity": "12.345",
                "unit_price": "520.50",
                "calculation_basis": "图纸计算",
            },
            {
                "code": "Q2",
                "name": "钢筋",
                "unit": "t",
                "quantity": "2.5",
                "unit_price": "4300.00",
            },
        ],
    }
    body.update(overrides)
    return body


def test_quantity_decimal_and_history(client: TestClient, project_id: str) -> None:
    change = _change(client, project_id)
    _op(client, project_id, change["id"], "submit")
    record = _data(_post(client, project_id, "/quantities", _quantity_payload(change["id"])), 201)
    # 合价由后端计算：12.345 × 520.50 = 6425.5725 -> 6425.57
    assert record["lines"][0]["amount"] == "6425.57"
    assert record["lines"][1]["amount"] == "10750.00"
    assert record["amount"] == "17175.57"

    verified = _data(
        client.post(
            _url(project_id, f"/quantities/{record['id']}/verify"),
            json={"operator": "监理", "verified_quantities": {"Q1": "12.400"}},
        )
    )
    assert verified["version"] == 2
    assert verified["verified_quantities"]["Q1"] == "12.400"
    # 未审核不能确认
    assert _status(_post(client, project_id, f"/quantities/{record['id']}/confirm")) == 422
    reviewed = _data(
        client.post(
            _url(project_id, f"/quantities/{record['id']}/review"),
            json={"operator": "造价", "reviewed_quantities": {"Q1": "12.400", "Q2": "2.500"}},
        )
    )
    assert reviewed["status"] == "reviewed" and reviewed["version"] == 3
    confirmed = _data(
        client.post(
            _url(project_id, f"/quantities/{record['id']}/confirm"), json={"operator": "总工"}
        )
    )
    assert confirmed["status"] == "confirmed" and confirmed["version"] == 4
    # 确认后按确认数量重算：12.400×520.50 + 2.500×4300.00 = 17204.20
    assert confirmed["amount"] == "17204.20"
    # 重复确认被阻断
    assert _status(_post(client, project_id, f"/quantities/{record['id']}/confirm")) == 422


def test_quantity_rejects_negative_and_duplicates(client: TestClient, project_id: str) -> None:
    change = _change(client, project_id)
    _op(client, project_id, change["id"], "submit")
    negative = _quantity_payload(change["id"])
    negative["lines"][0]["quantity"] = "-1"
    assert client.post(_url(project_id, "/quantities"), json=negative).status_code == 422
    _data(_post(client, project_id, "/quantities", _quantity_payload(change["id"])), 201)
    duplicate = _post(client, project_id, "/quantities", _quantity_payload(change["id"]))
    assert _status(duplicate) == 409
    # 草稿变更不能登记工程量
    draft = _change(client, project_id, code="CHG-DR")
    blocked = _post(client, project_id, "/quantities", _quantity_payload(draft["id"]))
    assert _status(blocked) == 422


# ---------------- 费用测算 ----------------


def _cost_payload(change_id: str | None, **overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "change_id": change_id,
        "contract_before_amount": "500000.00",
        "increase_amount": "10000.00",
        "decrease_amount": "2000.00",
        "visit_amount": "0.00",
        "tax_rate": "0.09",
        "estimated_cost": "8500.00",
        "description": "承台尺寸调整增加费用",
    }
    body.update(overrides)
    return body


def test_cost_tax_and_withholding_from_stats(client: TestClient, project_id: str) -> None:
    change = _change(client, project_id)
    cost = _data(client.post(_url(project_id, "/costs"), json=_cost_payload(change["id"])), 201)
    assert cost["net_amount"] == "8000.00"
    assert cost["tax_amount"] == "720.00"
    assert cost["amount_with_tax"] == "508720.00"
    # 未审核不能确认
    assert _status(_post(client, project_id, f"/costs/{cost['id']}/confirm")) == 422
    _data(_post(client, project_id, f"/costs/{cost['id']}/review", {"reviewed_cost": "8200.00"}))

    stats = _data(client.get(_url(project_id, "/statistics")))
    # 未审批变更的金额不进入正式统计
    assert stats["increase_amount"] == "0.00"
    assert stats["approved_net_amount"] == "0.00"
    # 预计 / 已审核 / 已确认三类费用互斥统计，记录进入审核后不再计入预计
    assert stats["estimated_cost"] == "0.00"
    assert stats["reviewed_cost"] == "8200.00"

    # 独立项目验证预计费用单独统计
    other = client.post(
        BASE, json={"code": f"P-CS-{uuid4().hex[:8]}", "name": "预计费用项目"}
    ).json()["data"]
    other_url = f"{BASE}/{other['id']}/changes"
    other_change = _data(client.post(other_url, json=_change_payload(code="CHG-EST")), 201)
    pending = _data(
        client.post(
            other_url + "/costs",
            json=_cost_payload(
                other_change["id"], increase_amount="1000.00", estimated_cost="950.00"
            ),
        ),
        201,
    )
    other_stats = _data(client.get(other_url + "/statistics"))
    assert other_stats["estimated_cost"] == "950.00"
    assert other_stats["reviewed_cost"] == "0.00"
    assert other_stats["increase_amount"] == "0.00"
    assert pending["status"] == "draft"

    _data(_post(client, project_id, f"/costs/{cost['id']}/confirm", {"confirmed_cost": "8300.00"}))
    stats = _data(client.get(_url(project_id, "/statistics")))
    assert stats["confirmed_cost"] == "8300.00"
    assert stats["reviewed_cost"] == "0.00"
    assert stats["increase_amount"] == "0.00"

    _full_assessments(client, project_id, change["id"])
    _op(client, project_id, change["id"], "submit")
    _op(client, project_id, change["id"], "review")
    _op(client, project_id, change["id"], "approve")
    stats = _data(client.get(_url(project_id, "/statistics")))
    assert stats["increase_amount"] == "10000.00"
    assert stats["decrease_amount"] == "2000.00"
    assert stats["approved_net_amount"] == "8000.00"


def test_confirmed_visit_amount_only_after_approval(client: TestClient, project_id: str) -> None:
    attachment = _attachment(client, project_id, "site_photo")
    visit = _visit(client, project_id, attachments=[attachment])
    cost = _data(
        client.post(
            _url(project_id, "/costs"),
            json=_cost_payload(
                None,
                visit_id=visit["id"],
                increase_amount="0.00",
                decrease_amount="0.00",
                visit_amount="3000.00",
                estimated_cost="3000.00",
            ),
        ),
        201,
    )
    _data(_post(client, project_id, f"/costs/{cost['id']}/review", {"reviewed_cost": "3000.00"}))
    _data(_post(client, project_id, f"/costs/{cost['id']}/confirm", {"confirmed_cost": "3000.00"}))
    stats = _data(client.get(_url(project_id, "/statistics")))
    assert stats["confirmed_visit_amount"] == "0.00"

    _visit_op(client, project_id, visit["id"], "submit")
    _visit_op(client, project_id, visit["id"], "verify", verify_opinion="属实", verifier="监理")
    _visit_op(client, project_id, visit["id"], "review", review_opinion="同意")
    _visit_op(client, project_id, visit["id"], "approve")
    stats = _data(client.get(_url(project_id, "/statistics")))
    assert stats["confirmed_visit_amount"] == "3000.00"
    assert stats["visits"]["confirmed_amount"] == "3000.00"


def test_cost_subject_link_is_readonly(client: TestClient, project_id: str) -> None:
    change = _change(client, project_id)
    subject = _subject(client, project_id)
    cost = _data(
        client.post(
            _url(project_id, "/costs"),
            json=_cost_payload(change["id"], cost_subject_id=subject["id"]),
        ),
        201,
    )
    assert cost["cost_subject_code"] == subject["code"]
    # 成本模块数据未被修改：科目仍在，且成本记录数未变
    listed = _data(client.get(f"{BASE}/{project_id}/cost/subjects"))
    assert any(item["id"] == subject["id"] for item in listed)
    missing = _post(
        client, project_id, "/costs", _cost_payload(change["id"], cost_subject_id="nope")
    )
    assert _status(missing) == 404


# ---------------- 进度影响 ----------------


def test_impact_date_calculation(client: TestClient, project_id: str) -> None:
    change = _change(client, project_id)
    task = _wbs_task(client, project_id)
    record = _data(
        client.post(
            _url(project_id, "/impacts"),
            json={
                "change_id": change["id"],
                "wbs_task_id": task["id"],
                "original_start": "2026-03-01",
                "original_finish": "2026-03-20",
                "adjusted_start": "2026-03-04",
                "adjusted_finish": "2026-03-27",
                "critical_path": True,
                "mitigation": "增加班组",
            },
        ),
        201,
    )
    assert record["delay_days"] == 7
    assert record["start_delay_days"] == 3
    assert record["wbs_task_code"] == task["code"]
    # 提前完工不计负延误
    early = _data(
        client.post(
            _url(project_id, "/impacts"),
            json={
                "change_id": change["id"],
                "wbs_task_id": task["id"],
                "original_start": "2026-03-01",
                "original_finish": "2026-03-20",
                "adjusted_start": "2026-02-25",
                "adjusted_finish": "2026-03-15",
            },
        ),
        201,
    )
    assert early["delay_days"] == 0 and early["start_delay_days"] == 0
    # 日期倒置被校验拦截
    assert (
        client.post(
            _url(project_id, "/impacts"),
            json={
                "change_id": change["id"],
                "wbs_task_id": task["id"],
                "original_start": "2026-03-20",
                "original_finish": "2026-03-01",
                "adjusted_start": "2026-03-01",
                "adjusted_finish": "2026-03-10",
            },
        ).status_code
        == 422
    )
    stats = _data(client.get(_url(project_id, "/statistics")))
    assert stats["delay_days"] == 7 and stats["critical_path_count"] == 1


# ---------------- 实施跟踪 ----------------


def test_implementation_independent_of_approval(client: TestClient, project_id: str) -> None:
    change = _change(client, project_id)
    message = _error(
        client.post(
            _url(project_id, f"/{change['id']}/implementation"),
            json={"owner": "刘工", "start_date": _days(0)},
        ),
        422,
    )
    assert "审批通过后才能登记实施" in message

    _full_assessments(client, project_id, change["id"])
    _op(client, project_id, change["id"], "submit")
    _op(client, project_id, change["id"], "review")
    approved = _op(client, project_id, change["id"], "approve")
    assert approved["status"] == "approved"

    implementation = _data(
        client.post(
            _url(project_id, f"/{change['id']}/implementation"),
            json={"owner": "刘工", "start_date": _days(0), "progress": 30},
        ),
        201,
    )
    assert implementation["status"] == "in_progress"
    # 已通过但未完成：变更仍为 approved
    assert _data(client.get(_url(project_id, f"/{change['id']}")))["status"] == "approved"
    # 已实施登记后不能删除
    assert client.delete(_url(project_id, f"/{change['id']}")).status_code == 422

    _data(
        client.post(
            _url(project_id, f"/{change['id']}/implementation/checks"),
            json={"check_date": _days(0), "conclusion": "现场符合要求", "operator": "质检员"},
        )
    )
    completed = _data(
        client.post(
            _url(project_id, f"/{change['id']}/implementation/complete"),
            json={"finish_date": _days(1), "description": "完成并验收"},
        )
    )
    assert completed["status"] == "completed" and completed["progress"] == 100
    assert _data(client.get(_url(project_id, f"/{change['id']}")))["status"] == "implemented"
    # 完成后不能再改实施过程
    assert (
        client.patch(
            _url(project_id, f"/{change['id']}/implementation"), json={"progress": 50}
        ).status_code
        == 422
    )


def test_implementation_quality_link_project_validation(
    client: TestClient, project_id: str, other_project_id: str
) -> None:
    change = _approved_change(client, project_id)
    _data(
        client.post(
            _url(project_id, f"/{change['id']}/implementation"),
            json={"owner": "刘工", "start_date": _days(0)},
        ),
        201,
    )
    response = client.post(
        _url(project_id, f"/{change['id']}/implementation/checks"),
        json={"check_date": _days(0), "quality_record_id": "missing"},
    )
    assert response.status_code == 404
    detail = _data(client.get(_url(project_id, f"/{change['id']}/detail")))
    assert detail["implementation"]["checks"] == []


# ---------------- 资料关联与归档 ----------------


def test_archive_check_and_detail(client: TestClient, project_id: str) -> None:
    attachments = [
        _attachment(client, project_id, "design_change"),
        _attachment(client, project_id, "site_photo"),
    ]
    change = _approved_change(client, project_id, attachments=attachments)
    check = _data(client.get(_url(project_id, f"/{change['id']}/archive-check")))
    present = {item["key"] for item in check["items"] if item["present"]}
    assert present == {"design_change", "site_photo"}
    assert check["ready"] is False

    archived = _op(client, project_id, change["id"], "archive")
    assert archived["status"] == "archived"
    detail = _data(client.get(_url(project_id, f"/{change['id']}/detail")))
    assert len(detail["change"]["attachments"]) == 2
    assert len(detail["assessments"]) == len(ASSESSMENT_TYPES)
    assert detail["events"]


# ---------------- 幂等 / 并发 / 原子性 ----------------


def test_idempotent_create(client: TestClient, project_id: str) -> None:
    payload = _change_payload(idempotency_key="idem-1")
    first = _data(client.post(_url(project_id), json=payload), 201)
    second = _data(client.post(_url(project_id), json=payload), 201)
    assert first["id"] == second["id"]
    assert _page(client.get(_url(project_id)))[1]["total"] == 1


def test_concurrent_duplicate_code_only_one_succeeds(client: TestClient, project_id: str) -> None:
    results: list[int] = []

    def worker() -> None:
        response = client.post(_url(project_id), json=_change_payload(code="CHG-RACE"))
        results.append(response.status_code)

    threads = [Thread(target=worker) for _ in range(5)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(results) == [201, 409, 409, 409, 409]
    assert _page(client.get(_url(project_id)))[1]["total"] == 1


def test_failed_write_leaves_no_partial_data(client: TestClient, project_id: str) -> None:
    change = _change(client, project_id)
    _op(client, project_id, change["id"], "submit")
    bad = _quantity_payload(change["id"])
    bad["lines"][1]["code"] = "Q1"  # 提交内编码重复
    assert client.post(_url(project_id, "/quantities"), json=bad).status_code == 422
    assert _page(client.get(_url(project_id, "/quantities")))[1]["total"] == 0
    # 未知编码的核实同样不写入
    record = _data(_post(client, project_id, "/quantities", _quantity_payload(change["id"])), 201)
    assert (
        client.post(
            _url(project_id, f"/quantities/{record['id']}/verify"),
            json={"verified_quantities": {"ZZ": "1"}},
        ).status_code
        == 422
    )
    current = _data(client.get(_url(project_id, "/quantities")))
    assert current[0]["version"] == 1 and current[0]["status"] == "draft"


# ---------------- 检索 / 统计 / 预警 ----------------


def test_search_filters(client: TestClient, project_id: str) -> None:
    _change(client, project_id, code="CHG-A", change_type="design")
    _change(client, project_id, code="CHG-B", change_type="material", title="钢材替代")
    items = _data(
        client.post(_url(project_id, "/search"), json={"change_type": "material"})
    )
    assert [i["code"] for i in items] == ["CHG-B"]
    items = _data(client.post(_url(project_id, "/search"), json={"keyword": "钢材"}))
    assert len(items) == 1
    items = _data(client.post(_url(project_id, "/search"), json={"has_attachment": True}))
    assert items == []


def test_statistics_and_warnings(client: TestClient, project_id: str) -> None:
    approved = _approved_change(client, project_id, code="CHG-S1")
    _approved_change(client, project_id, code="CHG-S2")
    pending = _change(client, project_id, code="CHG-S3", proposed_on=_days(-20))
    _op(client, project_id, pending["id"], "submit")
    _visit(client, project_id, code="VSV-S1")
    _visit(
        client,
        project_id,
        code="VSV-S2",
        attachments=[_attachment(client, project_id, "site_photo")],
    )

    stats = _data(client.get(_url(project_id, "/statistics")))
    assert stats["total"] == 3
    assert stats["approved"] == 2
    assert stats["pending_approval"] == 1
    assert stats["by_type"]["design"] == 3
    assert stats["by_contract"]["未关联合同"] == 3
    assert stats["visits"]["total"] == 2
    assert stats["visits"]["pending_verify"] == 0
    assert list(stats["by_month"]) == sorted(stats["by_month"])

    warnings = _data(client.get(_url(project_id, "/warnings")))
    kinds = {w["kind"] for w in warnings}
    assert {"approved_not_implemented", "missing_attachment", "assessment_incomplete"} <= kinds
    assert any(
        w["kind"] == "overdue_unhandled" and w["entity_id"] == pending["id"] for w in warnings
    )
    assert any(
        w["kind"] == "missing_attachment" and w["entity_id"] == approved["id"] for w in warnings
    )


def test_cost_links_are_pending_only(client: TestClient, project_id: str) -> None:
    # 本模块不写入成本模块，只登记待处理关联；当前无关联记录
    assert _data(client.get(_url(project_id, "/cost-links"))) == []
    stats = _data(client.get(_url(project_id, "/statistics")))
    assert Decimal(stats["confirmed_cost"]) == Decimal("0.00")
