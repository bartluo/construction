"""P1-DOCUMENT-001 工程资料与档案管理专项测试（D1 分类/目录/档案/状态机）。

全部通过真实 API 层 TestClient 验证：分类与目录 CRUD、资料档案创建/查询/修改、
项目隔离、资料编号唯一性、审批状态机、非法状态转换阻断、作废原因必填、
事件历史完整性。后续子阶段（版本/收发文/借阅/归档/移交/统计）在各自阶段补充。
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app

BASE = "/api/v1/projects"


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
    return _new_project(client, "P-DOC-001")


@pytest.fixture()
def other_project_id(client: TestClient) -> str:
    return _new_project(client, "P-DOC-OTHER")


def _url(project_id: str, suffix: str = "") -> str:
    return f"{BASE}/{project_id}/documents{suffix}"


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


# ---------------- 构造辅助 ----------------


def _category(
    client: TestClient, pid: str, name: str = "施工组织设计", **extra: Any
) -> dict[str, Any]:
    return _data(client.post(_url(pid, "/categories"), json={"name": name, **extra}), 201)


def _directory(
    client: TestClient,
    pid: str,
    category_id: str,
    name: str = "主体结构目录",
    **extra: Any,
) -> dict[str, Any]:
    return _data(
        client.post(
            _url(pid, "/directories"),
            json={"name": name, "category_id": category_id, **extra},
        ),
        201,
    )


def _document(
    client: TestClient,
    pid: str,
    category_id: str,
    *,
    doc_number: str = "ZL-001",
    name: str = "施工组织设计文件",
    **extra: Any,
) -> dict[str, Any]:
    return _data(
        client.post(
            _url(pid),
            json={"doc_number": doc_number, "name": name, "category_id": category_id, **extra},
        ),
        201,
    )


def _op(client: TestClient, pid: str, doc_id: str, action: str, **extra: Any) -> dict[str, Any]:
    return _data(client.post(_url(pid, f"/{doc_id}/{action}"), json=extra))


# ---------------- 分类 CRUD ----------------


def test_category_crud(client: TestClient, project_id: str) -> None:
    cat = _category(client, project_id, "专项施工方案", code="ZX")
    assert cat["code"].startswith("DCA-")
    assert cat["status"] == "active"
    assert len(cat["status_events"]) == 1

    # 列表与筛选
    items, page = _page(client.get(_url(project_id, "/categories")))
    assert len(items) == 1
    assert page["total"] == 1
    filtered, _ = _page(client.get(_url(project_id, "/categories"), params={"status": "active"}))
    assert len(filtered) == 1
    no_match, _ = _page(client.get(_url(project_id, "/categories"), params={"status": "inactive"}))
    assert len(no_match) == 0
    by_kw, _ = _page(client.get(_url(project_id, "/categories"), params={"keyword": "专项"}))
    assert len(by_kw) == 1

    # 更新
    updated = _data(
        client.patch(_url(project_id, f"/categories/{cat['id']}"), json={"name": "施工方案"})
    )
    assert updated["name"] == "施工方案"

    # 停用
    disabled = _data(client.post(_url(project_id, f"/categories/{cat['id']}/disable"), json={"reason": "分类调整"}))
    assert disabled["status"] == "inactive"
    assert disabled["status_events"][-1]["action"] == "disable"


def test_category_duplicate_conflict(client: TestClient, project_id: str) -> None:
    _category(client, project_id, "施工组织设计")
    response = client.post(_url(project_id, "/categories"), json={"name": "施工组织设计"})
    assert "已登记相同名称" in _error(response, 409)


def test_category_disable_with_active_directory_blocked(client: TestClient, project_id: str) -> None:
    cat = _category(client, project_id)
    _directory(client, project_id, cat["id"])
    response = client.post(_url(project_id, f"/categories/{cat['id']}/disable"), json={"reason": "停用"})
    assert "关联启用中的资料目录" in _error(response, 422)


# ---------------- 目录 CRUD ----------------


def test_directory_crud(client: TestClient, project_id: str) -> None:
    cat = _category(client, project_id)
    d = _directory(client, project_id, cat["id"])
    assert d["category_name"] == cat["name"]
    assert d["code"].startswith("DDI-")

    items, _ = _page(client.get(_url(project_id, "/directories"), params={"category_id": cat["id"]}))
    assert len(items) == 1

    updated = _data(
        client.patch(_url(project_id, f"/directories/{d['id']}"), json={"name": "主体目录"})
    )
    assert updated["name"] == "主体目录"

    disabled = _data(client.post(_url(project_id, f"/directories/{d['id']}/disable"), json={"reason": "目录停用"}))
    assert disabled["status"] == "inactive"


def test_directory_delete_blocked_when_in_use(client: TestClient, project_id: str) -> None:
    cat = _category(client, project_id)
    d = _directory(client, project_id, cat["id"])
    _document(client, project_id, cat["id"], directory_id=d["id"])
    response = client.delete(_url(project_id, f"/directories/{d['id']}"))
    assert "已有资料档案使用" in _error(response, 422)


def test_directory_delete_ok_when_unused(client: TestClient, project_id: str) -> None:
    cat = _category(client, project_id)
    d = _directory(client, project_id, cat["id"])
    _data(client.delete(_url(project_id, f"/directories/{d['id']}")))
    items, _ = _page(client.get(_url(project_id, "/directories")))
    assert len(items) == 0


# ---------------- 资料档案 CRUD ----------------


def test_document_create_and_query(client: TestClient, project_id: str) -> None:
    cat = _category(client, project_id)
    doc = _document(
        client,
        project_id,
        cat["id"],
        doc_number="ZL-2024-001",
        name="桩基施工方案",
        authoring_org="华建总包",
        author="张三",
        responsible_dept="技术部",
        doc_date=_days(0),
        keywords=["桩基", "方案"],
    )
    assert doc["code"].startswith("DOC-")
    assert doc["status"] == "draft"
    assert doc["category_name"] == cat["name"]
    assert doc["current_version"] == 1
    assert len(doc["status_events"]) == 1

    got = _data(client.get(_url(project_id, f"/{doc['id']}")))
    assert got["doc_number"] == "ZL-2024-001"

    # 列表筛选
    by_kw, _ = _page(client.get(_url(project_id), params={"keyword": "桩基"}))
    assert len(by_kw) == 1
    by_cat, _ = _page(client.get(_url(project_id), params={"category_id": cat["id"]}))
    assert len(by_cat) == 1
    by_dept, _ = _page(client.get(_url(project_id), params={"responsible_dept": "技术部"}))
    assert len(by_dept) == 1
    by_status, _ = _page(client.get(_url(project_id), params={"status": "draft"}))
    assert len(by_status) == 1


def test_document_number_unique_per_project(client: TestClient, project_id: str) -> None:
    cat = _category(client, project_id)
    _document(client, project_id, cat["id"], doc_number="DOC-001")
    response = client.post(
        _url(project_id),
        json={"doc_number": "DOC-001", "name": "另一份", "category_id": cat["id"]},
    )
    assert "已登记相同编号" in _error(response, 409)


def test_document_number_can_repeat_across_projects(
    client: TestClient, project_id: str, other_project_id: str
) -> None:
    cat = _category(client, project_id)
    other_cat = _category(client, other_project_id, "其他资料")
    _document(client, project_id, cat["id"], doc_number="DOC-001")
    # 另一项目可用相同编号
    doc = _document(client, other_project_id, other_cat["id"], doc_number="DOC-001")
    assert doc["doc_number"] == "DOC-001"


def test_document_update_only_in_draft(client: TestClient, project_id: str) -> None:
    cat = _category(client, project_id)
    doc = _document(client, project_id, cat["id"])
    updated = _data(
        client.patch(_url(project_id, f"/{doc['id']}"), json={"name": "修改后的名称"})
    )
    assert updated["name"] == "修改后的名称"


def test_document_update_blocked_when_not_editable(client: TestClient, project_id: str) -> None:
    cat = _category(client, project_id)
    doc = _document(client, project_id, cat["id"])
    _op(client, project_id, doc["id"], "submit")
    response = client.patch(_url(project_id, f"/{doc['id']}"), json={"name": "不可改"})
    assert "不允许修改" in _error(response, 422)


def test_unknown_field_rejected(client: TestClient, project_id: str) -> None:
    cat = _category(client, project_id)
    response = client.post(
        _url(project_id),
        json={"doc_number": "X", "name": "Y", "category_id": cat["id"], "bogus": 1},
    )
    assert response.status_code == 422


# ---------------- 审批状态机 ----------------


def test_approval_state_machine(client: TestClient, project_id: str) -> None:
    cat = _category(client, project_id)
    doc = _document(client, project_id, cat["id"])
    submitted = _op(client, project_id, doc["id"], "submit", operator="张三")
    assert submitted["status"] == "submitted"
    reviewing = _op(client, project_id, doc["id"], "review", operator="李四")
    assert reviewing["status"] == "reviewing"
    approved = _op(client, project_id, doc["id"], "approve", operator="王五", note="同意")
    assert approved["status"] == "approved"
    # 完整事件时间线
    events = _data(client.get(_url(project_id, "/events"), params={"document_id": doc["id"]}))
    assert [e["action"] for e in events] == ["create", "submit", "review", "approve"]


def test_illegal_transition_blocked(client: TestClient, project_id: str) -> None:
    cat = _category(client, project_id)
    doc = _document(client, project_id, cat["id"])
    # draft 不能直接 approve
    response = client.post(_url(project_id, f"/{doc['id']}/approve"), json={})
    assert "状态不允许" in _error(response, 422)
    # approved 不能再次 submit
    _op(client, project_id, doc["id"], "submit")
    _op(client, project_id, doc["id"], "review")
    _op(client, project_id, doc["id"], "approve")
    response = client.post(_url(project_id, f"/{doc['id']}/submit"), json={})
    assert "状态不允许" in _error(response, 422)


def test_reject_then_resubmit(client: TestClient, project_id: str) -> None:
    cat = _category(client, project_id)
    doc = _document(client, project_id, cat["id"])
    _op(client, project_id, doc["id"], "submit")
    _op(client, project_id, doc["id"], "review")
    rejected = _op(client, project_id, doc["id"], "reject", reason="方案需修改")
    assert rejected["status"] == "rejected"
    # 退回后可编辑
    updated = _data(client.patch(_url(project_id, f"/{doc['id']}"), json={"name": "修改后"}))
    assert updated["name"] == "修改后"
    # 重新提交
    resubmitted = _op(client, project_id, doc["id"], "submit")
    assert resubmitted["status"] == "submitted"


def test_void_requires_reason(client: TestClient, project_id: str) -> None:
    cat = _category(client, project_id)
    doc = _document(client, project_id, cat["id"])
    response = client.post(_url(project_id, f"/{doc['id']}/void"), json={})
    assert "作废必须填写原因" in _error(response, 422)
    voided = _op(client, project_id, doc["id"], "void", reason="重复登记")
    assert voided["status"] == "voided"


def test_archive_locks_document(client: TestClient, project_id: str) -> None:
    cat = _category(client, project_id)
    doc = _document(client, project_id, cat["id"])
    _op(client, project_id, doc["id"], "submit")
    _op(client, project_id, doc["id"], "review")
    _op(client, project_id, doc["id"], "approve")
    archived = _op(client, project_id, doc["id"], "archive")
    assert archived["status"] == "archived"
    assert archived["archived_date"] is not None
    # 已归档不能修改
    response = client.patch(_url(project_id, f"/{doc['id']}"), json={"name": "不可改"})
    assert "不允许修改" in _error(response, 422)
    # 已归档不能再次归档
    response = client.post(_url(project_id, f"/{doc['id']}/archive"), json={})
    assert "状态不允许" in _error(response, 422)


# ---------------- 项目隔离 ----------------


def test_project_isolation(client: TestClient, project_id: str, other_project_id: str) -> None:
    cat = _category(client, project_id)
    doc = _document(client, project_id, cat["id"], doc_number="DOC-ISO-001")
    # 其它项目看不到该档案
    other_items, _ = _page(client.get(_url(other_project_id)))
    assert len(other_items) == 0
    # 其它项目不能读取该档案
    response = client.get(_url(other_project_id, f"/{doc['id']}"))
    assert _error(response, 404) == "资料档案不存在"
    # 其它项目不能操作该档案
    response = client.post(_url(other_project_id, f"/{doc['id']}/submit"), json={})
    assert _error(response, 404) == "资料档案不存在"
