"""P1-DOCUMENT-001 工程资料与档案管理专项测试（D1 分类/目录/档案/状态机，D2 文件版本）。

全部通过真实 API 层 TestClient 验证：分类与目录 CRUD、资料档案创建/查询/修改、
项目隔离、资料编号唯一性、审批状态机、非法状态转换阻断、作废原因必填、
事件历史完整性、附件真实落盘与版本只追加。后续子阶段（收发文/借阅/归档/移交/
统计）在各自阶段补充。
"""

from __future__ import annotations

import base64
import hashlib
from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.state import state_holder
from app.infrastructure.storage import build_storage
from app.main import build_document_link_resolver
from app.modules.document import InMemoryDocumentRepository

BASE = "/api/v1/projects"


@pytest.fixture()
def client(client: TestClient) -> Iterator[TestClient]:
    """每个用例使用独立的资料仓储，避免用例间数据串扰（复用会话级应用实例）。"""
    original = client.app.state.document_repository
    # 复用应用工厂注入的只读关联解析器，保证跨模块关联校验与生产一致
    client.app.state.document_repository = InMemoryDocumentRepository(
        link_resolver=build_document_link_resolver(client.app),
        clock=_frozen_now,
    )
    try:
        yield client
    finally:
        client.app.state.document_repository = original


# 固定时钟：资料模块的“今天”取此值，测试不依赖实际运行日期
_FROZEN_DATE = datetime(2026, 6, 30, tzinfo=UTC)


def _frozen_now() -> datetime:
    return _FROZEN_DATE


def _new_project(client: TestClient, code: str) -> str:
    # 项目仓储为会话级共享，编码追加唯一后缀避免跨用例冲突
    unique = f"{code}-{uuid4().hex[:8].upper()}"
    response = client.post(BASE, json={"code": unique, "name": f"{unique} 项目"})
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
    disabled = _data(
        client.post(
            _url(project_id, f"/categories/{cat['id']}/disable"), json={"reason": "分类调整"}
        )
    )
    assert disabled["status"] == "inactive"
    assert disabled["status_events"][-1]["action"] == "disable"


def test_category_duplicate_conflict(client: TestClient, project_id: str) -> None:
    _category(client, project_id, "施工组织设计")
    response = client.post(_url(project_id, "/categories"), json={"name": "施工组织设计"})
    assert "已登记相同名称" in _error(response, 409)


def test_category_disable_with_active_directory_blocked(
    client: TestClient, project_id: str
) -> None:
    cat = _category(client, project_id)
    _directory(client, project_id, cat["id"])
    response = client.post(
        _url(project_id, f"/categories/{cat['id']}/disable"), json={"reason": "停用"}
    )
    assert "关联启用中的资料目录" in _error(response, 422)


# ---------------- 目录 CRUD ----------------


def test_directory_crud(client: TestClient, project_id: str) -> None:
    cat = _category(client, project_id)
    d = _directory(client, project_id, cat["id"])
    assert d["category_name"] == cat["name"]
    assert d["code"].startswith("DDI-")

    items, _ = _page(
        client.get(_url(project_id, "/directories"), params={"category_id": cat["id"]})
    )
    assert len(items) == 1

    updated = _data(
        client.patch(_url(project_id, f"/directories/{d['id']}"), json={"name": "主体目录"})
    )
    assert updated["name"] == "主体目录"

    disabled = _data(
        client.post(
            _url(project_id, f"/directories/{d['id']}/disable"), json={"reason": "目录停用"}
        )
    )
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
    updated = _data(client.patch(_url(project_id, f"/{doc['id']}"), json={"name": "修改后的名称"}))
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


# ---------------- 文件版本 ----------------


@pytest.fixture()
def storage_client(tmp_path: Any, client: TestClient) -> Iterator[TestClient]:
    """复用会话级客户端，仅替换资料仓储与存储根目录。

    不重新 create_app：AppState 是进程级单例，第二个应用的 lifespan 退出会
    关闭全局引擎，导致后续依赖真实 PG/Redis 的用例失败。
    """
    original_repo = client.app.state.document_repository
    original_storage = client.app.state.storage
    original_current = state_holder.current
    client.app.state.document_repository = InMemoryDocumentRepository()
    client.app.state.storage = build_storage("local", str(tmp_path))
    if original_current is not None:
        state_holder.current = replace(original_current, storage=client.app.state.storage)
    try:
        yield client
    finally:
        client.app.state.document_repository = original_repo
        client.app.state.storage = original_storage
        state_holder.current = original_current


@pytest.fixture()
def storage_project(storage_client: TestClient) -> tuple[TestClient, str, str]:
    pid = _new_project(storage_client, "P-DOC-VER")
    cat = _category(storage_client, pid)
    doc = _document(storage_client, pid, cat["id"])
    return storage_client, pid, doc["id"]


def _upload(
    client: TestClient, pid: str, name: str = "方案.pdf", raw: bytes = b"v1-bytes"
) -> dict[str, Any]:
    payload = {
        "name": name,
        "content_type": "application/pdf",
        "content_base64": base64.b64encode(raw).decode(),
        "note": "",
    }
    return _data(client.post(_url(pid, "/files/upload"), json=payload), 201)


def test_upload_persists_real_bytes(storage_project: tuple[TestClient, str, str]) -> None:
    client, pid, _ = storage_project
    raw = b"%PDF-1.4 real bytes"
    uploaded = _upload(client, pid, "施工方案.pdf", raw)
    file_meta = uploaded["file"]
    assert file_meta["status"] == "stored"
    assert file_meta["size"] == len(raw)
    assert file_meta["sha256"] == hashlib.sha256(raw).hexdigest()
    assert file_meta["storage_key"].startswith(f"documents/{pid}/")

    # 通过存储键能取回完全一致的字节
    response = client.get(
        _url(pid, "/files/download"), params={"storage_key": file_meta["storage_key"]}
    )
    assert response.status_code == 200
    assert response.content == raw


def test_upload_rejects_invalid_base64_and_empty(
    storage_project: tuple[TestClient, str, str],
) -> None:
    client, pid, _ = storage_project
    bad = client.post(
        _url(pid, "/files/upload"),
        json={"name": "x.bin", "content_type": "application/octet-stream", "content_base64": "@@@"},
    )
    assert "base64" in _error(bad, 422)
    empty = client.post(
        _url(pid, "/files/upload"),
        json={"name": "x.bin", "content_type": "application/octet-stream", "content_base64": ""},
    )
    assert empty.status_code == 422


def test_download_rejects_foreign_storage_key(
    storage_project: tuple[TestClient, str, str],
) -> None:
    client, pid, _ = storage_project
    response = client.get(
        _url(pid, "/files/download"), params={"storage_key": "documents/other/x.pdf"}
    )
    assert "不属于当前项目" in _error(response, 422)
    missing = client.get(
        _url(pid, "/files/download"), params={"storage_key": f"documents/{pid}/none.pdf"}
    )
    assert _error(missing, 404) == "附件不存在"


def test_add_version_appends_history(storage_project: tuple[TestClient, str, str]) -> None:
    client, pid, doc_id = storage_project
    first = _upload(client, pid, "v1.pdf", b"v1")
    v1 = _data(
        client.post(
            _url(pid, f"/{doc_id}/versions"),
            json={"attachments": [first], "change_note": "初版", "operator": "张三"},
        ),
        201,
    )
    assert v1["version_no"] == 2
    assert v1["code"].startswith("DVR-")
    second = _upload(client, pid, "v2.pdf", b"v2")
    v2 = _data(
        client.post(
            _url(pid, f"/{doc_id}/versions"),
            json={"attachments": [second], "change_note": "修订", "operator": "李四"},
        ),
        201,
    )
    assert v2["version_no"] == 3

    # 历史版本不被覆盖，版本号递增
    versions = _data(client.get(_url(pid, f"/{doc_id}/versions")))
    assert [v["version_no"] for v in versions] == [2, 3]
    assert versions[0]["attachments"][0]["file"]["name"] == "v1.pdf"
    assert versions[1]["attachments"][0]["file"]["name"] == "v2.pdf"

    doc = _data(client.get(_url(pid, f"/{doc_id}")))
    assert doc["current_version"] == 3
    events = _data(client.get(_url(pid, "/events"), params={"document_id": doc_id}))
    assert [e["action"] for e in events][-2:] == ["version", "version"]


def test_version_requires_stored_attachment(
    storage_project: tuple[TestClient, str, str],
) -> None:
    client, pid, doc_id = storage_project
    no_attachment = client.post(_url(pid, f"/{doc_id}/versions"), json={"attachments": []})
    assert "至少需要上传一个文件" in _error(no_attachment, 422)

    # 未落盘的元数据不能登记为版本
    fake = {
        "file": {
            "name": "fake.pdf",
            "size": 10,
            "content_type": "application/pdf",
            "storage_key": "",
            "sha256": "",
            "status": "stored",
        },
        "note": "",
    }
    response = client.post(_url(pid, f"/{doc_id}/versions"), json={"attachments": [fake]})
    assert "尚未完成存储" in _error(response, 422)


def test_version_blocked_after_archive(storage_project: tuple[TestClient, str, str]) -> None:
    client, pid, doc_id = storage_project
    uploaded = _upload(client, pid)
    _data(
        client.post(_url(pid, f"/{doc_id}/versions"), json={"attachments": [uploaded]}),
        201,
    )
    _op(client, pid, doc_id, "submit")
    _op(client, pid, doc_id, "review")
    _op(client, pid, doc_id, "approve")
    _op(client, pid, doc_id, "archive")

    response = client.post(_url(pid, f"/{doc_id}/versions"), json={"attachments": [uploaded]})
    assert "不允许新增文件版本" in _error(response, 422)


def test_version_idempotent(storage_project: tuple[TestClient, str, str]) -> None:
    client, pid, doc_id = storage_project
    uploaded = _upload(client, pid)
    payload = {"attachments": [uploaded], "idempotency_key": "ver-key-1"}
    first = _data(client.post(_url(pid, f"/{doc_id}/versions"), json=payload), 201)
    second = _data(client.post(_url(pid, f"/{doc_id}/versions"), json=payload), 201)
    assert first["id"] == second["id"]
    versions = _data(client.get(_url(pid, f"/{doc_id}/versions")))
    assert len(versions) == 1


# ---------------- 收发文 ----------------


def _archived_document(client: TestClient, pid: str) -> dict[str, Any]:
    cat = _category(client, pid)
    doc = _document(client, pid, cat["id"])
    for action in ("submit", "review", "approve", "archive"):
        _op(client, pid, doc["id"], action)
    return doc


def test_incoming_register_and_receive(client: TestClient, project_id: str) -> None:
    created = _data(
        client.post(
            _url(project_id, "/incoming"),
            json={
                "title": "监理通知单",
                "sender": "监理单位",
                "received_date": "2026-12-01",
                "urgent": True,
            },
        ),
        201,
    )
    assert created["code"].startswith("DIN-")
    assert created["status"] == "registered"

    received = _data(
        client.post(
            _url(project_id, f"/incoming/{created['id']}/receive"),
            json={"operator": "资料员甲", "note": "已签收"},
        )
    )
    assert received["status"] == "received"
    assert received["received_by"] == "资料员甲"
    assert received["received_at"] is not None

    # 不可重复签收
    again = client.post(_url(project_id, f"/incoming/{created['id']}/receive"), json={})
    assert "不允许从 received 流转到 received" in _error(again, 422)


def test_incoming_lists_scoped_by_project(
    client: TestClient, project_id: str, other_project_id: str
) -> None:
    _data(
        client.post(
            _url(project_id, "/incoming"),
            json={"title": "设计变更单", "sender": "设计院", "received_date": "2026-12-02"},
        ),
        201,
    )
    mine = _data(client.get(_url(project_id, "/incoming")))
    assert [item["title"] for item in mine] == ["设计变更单"]
    assert _data(client.get(_url(other_project_id, "/incoming"))) == []


def test_outgoing_issue_and_acknowledge(client: TestClient, project_id: str) -> None:
    created = _data(
        client.post(
            _url(project_id, "/outgoing"),
            json={"title": "工作联系单", "recipient": "建设单位", "issue_date": "2026-12-03"},
        ),
        201,
    )
    assert created["code"].startswith("DOU-")
    assert created["status"] == "draft"

    issued = _data(client.post(_url(project_id, f"/outgoing/{created['id']}/issue"), json={}))
    assert issued["status"] == "issued"
    assert issued["issued_at"] is not None

    acked = _data(
        client.post(
            _url(project_id, f"/outgoing/{created['id']}/acknowledge"),
            json={"note": "对方已签收"},
        )
    )
    assert acked["status"] == "acknowledged"
    assert acked["acknowledge_note"] == "对方已签收"


# ---------------- 借阅 ----------------


def test_borrow_requires_archived_document(client: TestClient, project_id: str) -> None:
    cat = _category(client, project_id)
    draft = _document(client, project_id, cat["id"])
    response = client.post(
        _url(project_id, "/borrows"),
        json={"document_id": draft["id"], "borrower": "借阅人甲"},
    )
    assert "仅已归档资料可申请借阅" in _error(response, 422)


def test_borrow_full_flow(client: TestClient, project_id: str) -> None:
    doc = _archived_document(client, project_id)
    borrow = _data(
        client.post(
            _url(project_id, "/borrows"),
            json={
                "document_id": doc["id"],
                "borrower": "借阅人甲",
                "department": "工程部",
                "purpose": "查阅",
                "planned_return_date": "2099-01-01",
            },
        ),
        201,
    )
    assert borrow["status"] == "requested"
    assert borrow["code"].startswith("DBR-")
    assert borrow["document_code"] == doc["doc_number"]

    # 未审批不可借出
    early = client.post(_url(project_id, f"/borrows/{borrow['id']}/lend"), json={})
    assert "不允许从 requested 流转到 lent" in _error(early, 422)

    approved = _data(
        client.post(
            _url(project_id, f"/borrows/{borrow['id']}/approve"),
            json={"operator": "档案员", "note": "同意"},
        )
    )
    assert approved["status"] == "approved"

    lent = _data(client.post(_url(project_id, f"/borrows/{borrow['id']}/lend"), json={}))
    assert lent["status"] == "lent"

    returned = _data(
        client.post(
            _url(project_id, f"/borrows/{borrow['id']}/return"),
            json={"note": "完整归还"},
        )
    )
    assert returned["status"] == "returned"

    # 不可重复归还
    again = client.post(_url(project_id, f"/borrows/{borrow['id']}/return"), json={})
    assert "不允许从 returned 流转到 returned" in _error(again, 422)


def test_borrow_overdue_flag(client: TestClient, project_id: str) -> None:
    doc = _archived_document(client, project_id)
    borrow = _data(
        client.post(
            _url(project_id, "/borrows"),
            json={
                "document_id": doc["id"],
                "borrower": "借阅人乙",
                "planned_return_date": "2026-12-31",
            },
        ),
        201,
    )
    _data(client.post(_url(project_id, f"/borrows/{borrow['id']}/approve"), json={}))
    _data(client.post(_url(project_id, f"/borrows/{borrow['id']}/lend"), json={}))
    items = _data(client.get(_url(project_id, "/borrows")))
    assert items[0]["overdue"] is False


def test_borrow_project_isolation(
    client: TestClient, project_id: str, other_project_id: str
) -> None:
    doc = _archived_document(client, project_id)
    borrow = _data(
        client.post(
            _url(project_id, "/borrows"),
            json={"document_id": doc["id"], "borrower": "借阅人丙"},
        ),
        201,
    )
    assert _data(client.get(_url(other_project_id, "/borrows"))) == []
    response = client.post(_url(other_project_id, f"/borrows/{borrow['id']}/approve"), json={})
    assert _error(response, 404) == "借阅记录不存在"


# ---------------- 归档 ----------------


def test_archive_requires_approval(client: TestClient, project_id: str) -> None:
    cat = _category(client, project_id)
    doc = _document(client, project_id, cat["id"])
    response = client.post(_url(project_id, f"/{doc['id']}/archive-check"), json={})
    assert "不允许归档" in _error(response, 422)


def test_archive_check_lists_missing_items(
    storage_client: TestClient, storage_project: tuple[TestClient, str, str]
) -> None:
    client, pid, doc_id = storage_project
    for action in ("submit", "review", "approve"):
        _op(client, pid, doc_id, action)

    # 未上传任何文件版本：检查失败，逐条列出缺失项，且不锁定
    failed = _data(client.post(_url(pid, f"/{doc_id}/archive-check"), json={"operator": "资料员"}))
    assert failed["check_status"] == "failed"
    assert "version" in failed["missing_keys"]
    assert "files" in failed["missing_keys"]
    assert failed["locked"] is False
    assert failed["completeness_rate"] < 1
    assert _data(client.get(_url(pid, f"/{doc_id}")))["status"] == "approved"

    # 补齐真实文件后检查通过：同一操作内完成归档与锁定
    uploaded = _upload(client, pid)
    _data(
        client.post(
            _url(pid, f"/{doc_id}/versions"),
            json={"attachments": [uploaded], "change_note": "归档版本"},
        ),
        201,
    )
    passed = _data(client.post(_url(pid, f"/{doc_id}/archive-check"), json={"operator": "资料员"}))
    assert passed["check_status"] == "passed"
    assert passed["missing_keys"] == []
    assert passed["completeness_rate"] == 1
    assert passed["locked"] is True
    assert passed["archived_at"] is not None
    assert _data(client.get(_url(pid, f"/{doc_id}")))["status"] == "archived"

    # 归档锁定后不可再新增文件版本
    blocked = client.post(
        _url(pid, f"/{doc_id}/versions"),
        json={"attachments": [uploaded], "change_note": "归档后覆盖"},
    )
    assert "不允许新增文件版本" in _error(blocked, 422)


def test_archive_locks_borrow_and_void(
    storage_client: TestClient, storage_project: tuple[TestClient, str, str]
) -> None:
    client, pid, doc_id = storage_project
    for action in ("submit", "review", "approve"):
        _op(client, pid, doc_id, action)
    uploaded = _upload(client, pid)
    _data(
        client.post(
            _url(pid, f"/{doc_id}/versions"),
            json={"attachments": [uploaded], "change_note": "首版"},
        ),
        201,
    )
    archived = _data(client.post(_url(pid, f"/{doc_id}/archive-check"), json={}))
    assert archived["check_status"] == "passed" and archived["locked"] is True

    # 归档后允许借阅，但已归档资料不可再作废
    borrow = _data(
        client.post(_url(pid, "/borrows"), json={"document_id": doc_id, "borrower": "甲"}),
        201,
    )
    _data(client.post(_url(pid, f"/borrows/{borrow['id']}/approve"), json={}))
    _data(client.post(_url(pid, f"/borrows/{borrow['id']}/lend"), json={}))
    assert _data(client.get(_url(pid, f"/{doc_id}")))["status"] == "archived"
    void = client.post(_url(pid, f"/{doc_id}/void"), json={"reason": "重复归档"})
    assert "不允许从 archived" in _error(void, 422)


def test_archive_completeness_metric(
    storage_client: TestClient, storage_project: tuple[TestClient, str, str]
) -> None:
    client, pid, doc_id = storage_project
    assert _data(client.get(_url(pid, "/archives/completeness"))) == {
        "total_documents": 1,
        "archived_documents": 0,
        "failed_checks": 0,
        "completeness_rate": 0.0,
    }
    for action in ("submit", "review", "approve"):
        _op(client, pid, doc_id, action)
    client.post(_url(pid, f"/{doc_id}/archive-check"), json={})
    metric = _data(client.get(_url(pid, "/archives/completeness")))
    assert metric["failed_checks"] == 1
    assert metric["archived_documents"] == 0


def test_archive_unknown_required_key_rejected(client: TestClient, project_id: str) -> None:
    cat = _category(client, project_id)
    doc = _document(client, project_id, cat["id"])
    for action in ("submit", "review", "approve"):
        _op(client, project_id, doc["id"], action)
    response = client.post(
        _url(project_id, f"/{doc['id']}/archive-check"),
        json={"required_keys": ["not-exists"]},
    )
    assert "未知的归档检查项" in _error(response, 422)


def test_archive_project_isolation(
    client: TestClient, project_id: str, other_project_id: str
) -> None:
    cat = _category(client, project_id)
    doc = _document(client, project_id, cat["id"])
    assert _data(client.get(_url(other_project_id, "/archives"))) == []
    response = client.post(_url(other_project_id, f"/{doc['id']}/archive-check"), json={})
    assert _error(response, 404) == "资料档案不存在"


# ---------------- 移交 ----------------


def test_transfer_snapshot_and_flow(
    storage_client: TestClient, storage_project: tuple[TestClient, str, str]
) -> None:
    client, pid, _ = storage_project
    # 复用 storage_project 已创建的目录，避免同项目内重复登记分类
    cat = _data(client.get(_url(pid, "/categories")))[0]
    doc_id = _document(client, pid, cat["id"], doc_number="ZL-TR-001")["id"]
    for action in ("submit", "review", "approve"):
        _op(client, pid, doc_id, action)
    uploaded = _upload(client, pid)
    _data(
        client.post(
            _url(pid, f"/{doc_id}/versions"),
            json={"attachments": [uploaded], "change_note": "移交版本"},
        ),
        201,
    )
    archive = _data(client.post(_url(pid, f"/{doc_id}/archive-check"), json={}))
    assert archive["check_status"] == "passed"

    transfer = _data(
        client.post(
            _url(pid, "/transfers"),
            json={
                "title": "竣工资料移交",
                "recipient": "建设单位",
                "transfer_date": "2026-12-20",
                "document_ids": [doc_id],
                "operator": "资料员",
            },
        ),
        201,
    )
    assert transfer["code"].startswith("DTR-")
    assert transfer["status"] == "draft"
    item = transfer["items"][0]
    assert item["document_id"] == doc_id
    # 资料创建即占用版本 1，首个登记版本为 2
    assert item["version_no"] == 2
    assert item["file_count"] == 1
    assert item["archive_code"] == archive["code"]

    handed = _data(
        client.post(
            _url(pid, f"/transfers/{transfer['id']}/hand-over"),
            json={"operator": "移交人", "note": "现场交接"},
        )
    )
    assert handed["status"] == "handed_over"
    assert handed["handed_over_at"] is not None
    received = _data(
        client.post(_url(pid, f"/transfers/{transfer['id']}/receive"), json={"operator": "接收人"})
    )
    assert received["status"] == "received"
    assert received["receiver"] == "接收人"

    # 已接收不可重复签收
    again = client.post(_url(pid, f"/transfers/{transfer['id']}/receive"), json={})
    assert "不允许从 received" in _error(again, 422)


def test_transfer_requires_archived_documents(client: TestClient, project_id: str) -> None:
    cat = _category(client, project_id)
    doc = _document(client, project_id, cat["id"])
    response = client.post(
        _url(project_id, "/transfers"),
        json={
            "title": "未归档移交",
            "recipient": "建设单位",
            "transfer_date": "2026-12-20",
            "document_ids": [doc["id"]],
        },
    )
    assert "尚未归档" in _error(response, 422)


def test_transfer_list_and_isolation(
    client: TestClient, project_id: str, other_project_id: str
) -> None:
    doc = _archived_document(client, project_id)
    transfer = _data(
        client.post(
            _url(project_id, "/transfers"),
            json={
                "title": "内部移交",
                "recipient": "档案室",
                "transfer_date": "2026-12-21",
                "document_ids": [doc["id"]],
            },
        ),
        201,
    )
    assert len(_data(client.get(_url(project_id, "/transfers")))) == 1
    assert _data(client.get(_url(other_project_id, "/transfers"))) == []
    response = client.post(
        _url(other_project_id, f"/transfers/{transfer['id']}/hand-over"), json={}
    )
    assert _error(response, 404) == "移交记录不存在"


# ---------------- 检索 / 统计 / 预警 ----------------


def test_search_documents_filters(client: TestClient, project_id: str) -> None:
    cat_a = _category(client, project_id, "施工组织设计")
    cat_b = _category(client, project_id, "会议纪要")
    first = _document(
        client,
        project_id,
        cat_a["id"],
        doc_number="ZL-100",
        name="主体结构施工方案",
        keywords=["主体", "方案"],
        confidentiality="confidential",
        doc_date="2026-11-01",
        responsible_dept="技术部",
    )
    second = _document(
        client,
        project_id,
        cat_b["id"],
        doc_number="HY-200",
        name="监理例会纪要",
        doc_date="2026-12-05",
        responsible_dept="项目部",
    )

    def search(**payload: Any) -> list[dict[str, Any]]:
        return _data(client.post(_url(project_id, "/search"), json=payload))

    assert {d["id"] for d in search()} == {first["id"], second["id"]}
    assert [d["id"] for d in search(keyword="施工方案")] == [first["id"]]
    assert [d["id"] for d in search(category_id=cat_b["id"])] == [second["id"]]
    assert [d["id"] for d in search(confidentiality="confidential")] == [first["id"]]
    assert [d["id"] for d in search(keyword_tag="方案")] == [first["id"]]
    assert [d["id"] for d in search(responsible_dept="技术")] == [first["id"]]
    assert [d["id"] for d in search(doc_date_from="2026-12-01")] == [second["id"]]
    assert [d["id"] for d in search(doc_date_to="2026-11-30")] == [first["id"]]
    assert [d["id"] for d in search(status="draft")] == [first["id"], second["id"]]
    assert search(status="archived") == []
    # has_link 为 False 时只返回没有任何跨模块关联的资料
    assert len(search(has_link=False)) == 2

    # 未知检索字段严格拒绝
    invalid = client.post(_url(project_id, "/search"), json={"unknown_field": 1})
    assert invalid.status_code == 422


def test_search_scoped_by_project(
    client: TestClient, project_id: str, other_project_id: str
) -> None:
    cat = _category(client, project_id)
    _document(client, project_id, cat["id"])
    other_cat = _category(client, other_project_id, "施工图纸")
    _document(client, other_project_id, other_cat["id"], doc_number="TU-001")
    mine = _data(client.post(_url(project_id, "/search"), json={}))
    assert len(mine) == 1
    theirs = _data(client.post(_url(other_project_id, "/search"), json={}))
    assert [d["doc_number"] for d in theirs] == ["TU-001"]


def test_statistics_and_warnings(client: TestClient, project_id: str) -> None:
    cat = _category(client, project_id)
    draft = _document(client, project_id, cat["id"], doc_number="ZL-001")
    approved = _document(client, project_id, cat["id"], doc_number="ZL-002")
    for action in ("submit", "review", "approve"):
        _op(client, project_id, approved["id"], action)
    voided = _document(client, project_id, cat["id"], doc_number="ZL-003")
    _op(client, project_id, voided["id"], "void", reason="重复登记")

    # 收文未签收
    _data(
        client.post(
            _url(project_id, "/incoming"),
            json={"title": "监理通知", "received_date": "2026-12-01"},
        ),
        201,
    )

    stats = _data(client.get(_url(project_id, "/statistics")))
    assert stats["total_documents"] == 3
    status_counts = {item["key"]: item["count"] for item in stats["by_status"]}
    assert status_counts["draft"] == 1
    assert status_counts["approved"] == 1
    assert status_counts["voided"] == 1
    assert stats["by_category"][0]["label"] == cat["name"]
    assert stats["by_category"][0]["count"] == 3
    assert stats["pending_incoming"] == 1
    assert stats["pending_archive"] == 1

    warnings = {item["code"]: item for item in _data(client.get(_url(project_id, "/warnings")))}
    assert warnings["incoming_unreceived"]["count"] == 1
    assert warnings["approved_unarchived"]["document_ids"] == [approved["id"]]
    assert warnings["document_without_version"]["count"] == 2  # 作废资料不计入
    assert draft["id"] in warnings["document_without_version"]["document_ids"]
    assert "borrow_overdue" not in warnings


def test_warnings_overdue_borrow(client: TestClient, project_id: str) -> None:
    """借阅登记时计划归还日必须不早于当天，逾期由时间推移形成，故回拨仓储时钟模拟。"""
    now = datetime.now(UTC)
    tick = [now]
    client.app.state.document_repository = InMemoryDocumentRepository(
        clock=lambda: tick[0],
        link_resolver=build_document_link_resolver(client.app),
    )
    doc = _archived_document(client, project_id)
    borrow = _data(
        client.post(
            _url(project_id, "/borrows"),
            json={
                "document_id": doc["id"],
                "borrower": "借阅人甲",
                "planned_return_date": (now + timedelta(days=3)).date().isoformat(),
            },
        ),
        201,
    )
    _data(client.post(_url(project_id, f"/borrows/{borrow['id']}/approve"), json={}))
    _data(client.post(_url(project_id, f"/borrows/{borrow['id']}/lend"), json={}))
    tick[0] = now + timedelta(days=10)
    stats = _data(client.get(_url(project_id, "/statistics")))
    assert stats["overdue_borrows"] == 1
    overdue = [
        item
        for item in _data(client.get(_url(project_id, "/warnings")))
        if item["code"] == "borrow_overdue"
    ]
    assert overdue and overdue[0]["level"] == "critical"
    assert overdue[0]["document_ids"] == [doc["id"]]


# ---------------- 跨模块只读关联 ----------------


def _wbs_task(client: TestClient, pid: str, code: str = "1", name: str = "主体结构") -> dict:
    response = client.post(f"{BASE}/{pid}/wbs", json={"code": code, "name": name})
    assert response.status_code == 201, response.text
    return dict(response.json()["data"])


def test_document_link_to_wbs_is_readonly(
    client: TestClient, project_id: str
) -> None:
    task = _wbs_task(client, project_id)
    cat = _category(client, project_id)
    doc = _document(client, project_id, cat["id"], wbs_task_id=task["id"])
    links = _data(client.get(_url(project_id, f"/{doc['id']}/links")))
    assert len(links) == 1
    assert links[0]["module"] == "wbs"
    assert links[0]["module_label"] == "WBS 任务"
    assert links[0]["code"] == task["code"]
    assert links[0]["name"] == task["name"]
    assert links[0]["exists"] is True
    # 只读：上游任务未被改动
    upstream = client.get(f"{BASE}/{project_id}/wbs/{task['id']}")
    assert upstream.status_code == 200
    assert upstream.json()["data"] == task


def test_document_link_rejects_foreign_or_missing(
    client: TestClient, project_id: str, other_project_id: str
) -> None:
    foreign_task = _wbs_task(client, other_project_id, code="X1", name="外部任务")
    cat = _category(client, project_id)
    # 跨项目 ID：存在但不属于当前项目
    cross = client.post(
        _url(project_id),
        json={
            "doc_number": "ZL-CROSS",
            "name": "跨项目关联",
            "category_id": cat["id"],
            "wbs_task_id": foreign_task["id"],
        },
    )
    assert "不存在或不属于当前项目" in _error(cross, 422)
    # 完全不存在的 ID
    missing = client.post(
        _url(project_id),
        json={
            "doc_number": "ZL-MISS",
            "name": "不存在关联",
            "category_id": cat["id"],
            "wbs_task_id": "wbs_missing",
        },
    )
    assert _error(missing, 422)
    assert _data(client.get(_url(project_id))) == []


def test_document_link_missing_upstream_marked(
    client: TestClient, project_id: str
) -> None:
    task = _wbs_task(client, project_id)
    cat = _category(client, project_id)
    doc = _document(client, project_id, cat["id"], wbs_task_id=task["id"])
    # 模拟上游记录在资料侧保留、但上游已不可查：直接删除上游任务
    delete = client.delete(f"{BASE}/{project_id}/wbs/{task['id']}")
    if delete.status_code != 200:
        pytest.skip("WBS 未提供删除接口，无法模拟上游记录消失")
    links = _data(client.get(_url(project_id, f"/{doc['id']}/links")))
    assert links[0]["exists"] is False
    assert links[0]["name"] == ""
    # 资料本身不被删除或改写
    assert _data(client.get(_url(project_id, f"/{doc['id']}")))["wbs_task_id"] == task["id"]
