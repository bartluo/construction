"""P1-INTEGRATION-013：工程资料档案与施工日志显式证据联动专项测试。

全部通过真实 create_app() + InMemory Repository + TestClient 验证：
资料侧显式 site_log_id 关联、施工日志反向只读摘要、多项目隔离、更换/解除关联、
查询无副作用、深拷贝保护、Lookup 缺失拒绝、并发读写不死锁、不按日期/标题/地点/文件名推断。
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.exceptions import BusinessRuleError
from app.modules.document import DocumentInput, DocumentPatch

BASE = "/api/v1/projects"
SITE_LOGS = "/api/v1/site-logs"

_SEQ = 0


def _data(response: Any, status_code: int = 200) -> Any:
    assert response.status_code == status_code, response.text
    body = response.json()
    assert "data" in body, response.text
    return body["data"]


def _error(response: Any, status_code: int = 422) -> str:
    assert response.status_code == status_code, response.text
    return str(response.json()["error"]["message"])


def _new_project(client: TestClient) -> str:
    global _SEQ
    _SEQ += 1
    code = f"P-DOC-{_SEQ:03d}"
    return str(_data(client.post(BASE, json={"code": code, "name": f"{code} 项目"}), 201)["id"])


def _category(client: TestClient, pid: str, name: str = "施工记录") -> str:
    return str(
        _data(client.post(f"{BASE}/{pid}/documents/categories", json={"name": name}), 201)["id"]
    )


def _log(client: TestClient, pid: str, **overrides: object) -> dict[str, Any]:
    payload: dict[str, object] = {
        "log_date": "2026-02-10",
        "weather": "多云",
        "construction_location": "B区三层",
        "construction_team": "模板一班",
        "title": "10号施工日志",
        "overview": "三层模板安装",
        "supervisor_note": "现场记录",
    }
    payload.update(overrides)
    return _data(client.post(f"{SITE_LOGS}/{pid}/logs", json=payload), 201)


def _document(
    client: TestClient,
    pid: str,
    category_id: str,
    doc_number: str = "ZL-013-001",
    site_log_id: str | None = None,
    status: int = 201,
    **extra: Any,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "doc_number": doc_number,
        "name": "三层模板安装验收记录",
        "category_id": category_id,
        **extra,
    }
    if site_log_id is not None:
        body["site_log_id"] = site_log_id
    return _data(client.post(f"{BASE}/{pid}/documents", json=body), status)


def _log_detail(client: TestClient, pid: str, log_id: str) -> dict[str, Any]:
    return _data(client.get(f"{SITE_LOGS}/{pid}/logs/{log_id}"))


def _source_log(client: TestClient, pid: str, document_id: str) -> Any:
    return _data(client.get(f"{BASE}/{pid}/documents/{document_id}/site-log"))


@pytest.fixture()
def ctx(client: TestClient) -> dict[str, Any]:
    pid = _new_project(client)
    category = _category(client, pid)
    log = _log(client, pid)
    return {"pid": pid, "category": category, "log": log}


# 1. 同项目资料关联施工日志
def test_create_document_links_site_log(client: TestClient, ctx: dict[str, Any]) -> None:
    doc = _document(client, ctx["pid"], ctx["category"], site_log_id=ctx["log"]["id"])
    assert doc["site_log_id"] == ctx["log"]["id"]
    brief = _source_log(client, ctx["pid"], doc["id"])
    assert brief["log_id"] == ctx["log"]["id"]
    assert brief["log_no"] == ctx["log"]["log_no"]
    assert brief["log_date"] == "2026-02-10"
    assert brief["construction_location"] == "B区三层"
    assert brief["content_summary"] == "三层模板安装"
    assert brief["project_id"] == ctx["pid"]


# 2. 施工日志反向查询资料
def test_site_log_detail_lists_linked_documents(client: TestClient, ctx: dict[str, Any]) -> None:
    doc = _document(client, ctx["pid"], ctx["category"], site_log_id=ctx["log"]["id"])
    documents = _log_detail(client, ctx["pid"], ctx["log"]["id"])["documents"]
    assert len(documents) == 1
    item = documents[0]
    assert item["document_id"] == doc["id"]
    assert item["code"] == doc["code"]
    assert item["doc_number"] == "ZL-013-001"
    assert item["name"] == "三层模板安装验收记录"
    assert item["category_name"] == "施工记录"
    assert item["status"] == "draft"
    assert item["attachment_count"] == 0
    assert item["attachment_name"] == ""
    assert item["archived_date"] is None
    assert item["created_at"]


# 3. 一份资料关联多条日志（按现有单值模型设计：同一时刻只关联一条，切换后旧摘要消失）
def test_single_valued_link_moves_between_logs(client: TestClient, ctx: dict[str, Any]) -> None:
    second = _log(client, ctx["pid"], title="11号施工日志")
    doc = _document(client, ctx["pid"], ctx["category"], site_log_id=ctx["log"]["id"])
    _data(
        client.patch(
            f"{BASE}/{ctx['pid']}/documents/{doc['id']}",
            json={"site_log_id": second["id"]},
        )
    )
    assert _log_detail(client, ctx["pid"], ctx["log"]["id"])["documents"] == []
    documents = _log_detail(client, ctx["pid"], second["id"])["documents"]
    assert [item["document_id"] for item in documents] == [doc["id"]]
    # 现有模型为单值外键：一次只能指向一条日志
    assert _source_log(client, ctx["pid"], doc["id"])["log_id"] == second["id"]


# 4. 一条日志关联多份资料
def test_one_log_links_multiple_documents(client: TestClient, ctx: dict[str, Any]) -> None:
    first = _document(client, ctx["pid"], ctx["category"], site_log_id=ctx["log"]["id"])
    second = _document(
        client,
        ctx["pid"],
        ctx["category"],
        doc_number="ZL-013-002",
        site_log_id=ctx["log"]["id"],
    )
    documents = _log_detail(client, ctx["pid"], ctx["log"]["id"])["documents"]
    assert {item["document_id"] for item in documents} == {first["id"], second["id"]}


# 5. 多项目隔离
def test_multi_project_isolation(client: TestClient, ctx: dict[str, Any]) -> None:
    doc = _document(client, ctx["pid"], ctx["category"], site_log_id=ctx["log"]["id"])
    other = _new_project(client)
    other_category = _category(client, other)
    other_log = _log(client, other)
    other_doc = _document(client, other, other_category, site_log_id=other_log["id"])

    documents_a = _log_detail(client, ctx["pid"], ctx["log"]["id"])["documents"]
    documents_b = _log_detail(client, other, other_log["id"])["documents"]
    assert [item["document_id"] for item in documents_a] == [doc["id"]]
    assert [item["document_id"] for item in documents_b] == [other_doc["id"]]
    # 跨项目访问资料与日志均 404
    _error(client.get(f"{BASE}/{other}/documents/{doc['id']}"), 404)
    _error(client.get(f"{SITE_LOGS}/{other}/logs/{ctx['log']['id']}"), 404)


# 6. 未关联资料不进入摘要
def test_unlinked_documents_not_in_summary(client: TestClient, ctx: dict[str, Any]) -> None:
    linked = _document(client, ctx["pid"], ctx["category"], site_log_id=ctx["log"]["id"])
    _document(client, ctx["pid"], ctx["category"], doc_number="ZL-013-900")
    documents = _log_detail(client, ctx["pid"], ctx["log"]["id"])["documents"]
    assert [item["document_id"] for item in documents] == [linked["id"]]


# 7. 不存在日志被拒绝
def test_missing_site_log_rejected(client: TestClient, ctx: dict[str, Any]) -> None:
    message = _error(
        client.post(
            f"{BASE}/{ctx['pid']}/documents",
            json={
                "doc_number": "ZL-013-404",
                "name": "不存在日志",
                "category_id": ctx["category"],
                "site_log_id": "log-not-exist",
            },
        )
    )
    assert "不存在" in message
    # 被拒绝时不得留下半成品资料
    listed = _data(client.get(f"{BASE}/{ctx['pid']}/documents"))
    items = listed["items"] if isinstance(listed, dict) else listed
    assert all(item["doc_number"] != "ZL-013-404" for item in items)


# 8. 跨项目关联被拒绝
def test_cross_project_site_log_rejected(client: TestClient, ctx: dict[str, Any]) -> None:
    other = _new_project(client)
    other_log = _log(client, other)
    message = _error(
        client.post(
            f"{BASE}/{ctx['pid']}/documents",
            json={
                "doc_number": "ZL-013-X",
                "name": "跨项目日志",
                "category_id": ctx["category"],
                "site_log_id": other_log["id"],
            },
        )
    )
    assert "不存在或不属于当前项目" in message
    assert _log_detail(client, other, other_log["id"])["documents"] == []
    # 编辑时跨项目同样拒绝
    doc = _document(client, ctx["pid"], ctx["category"], doc_number="ZL-013-P")
    message = _error(
        client.patch(
            f"{BASE}/{ctx['pid']}/documents/{doc['id']}",
            json={"site_log_id": other_log["id"]},
        )
    )
    assert "不存在或不属于当前项目" in message
    assert _source_log(client, ctx["pid"], doc["id"]) is None


# 9. 修改关联后旧摘要消失、新摘要出现
def test_update_document_moves_summary(client: TestClient, ctx: dict[str, Any]) -> None:
    first_log = ctx["log"]
    second_log = _log(client, ctx["pid"], title="12号施工日志")
    doc = _document(client, ctx["pid"], ctx["category"], site_log_id=first_log["id"])
    updated = _data(
        client.patch(
            f"{BASE}/{ctx['pid']}/documents/{doc['id']}",
            json={"site_log_id": second_log["id"]},
        )
    )
    assert updated["site_log_id"] == second_log["id"]
    assert _log_detail(client, ctx["pid"], first_log["id"])["documents"] == []
    documents = _log_detail(client, ctx["pid"], second_log["id"])["documents"]
    assert [item["document_id"] for item in documents] == [doc["id"]]


# 10. 解除关联后摘要消失
def test_update_document_unlinks(client: TestClient, ctx: dict[str, Any]) -> None:
    doc = _document(client, ctx["pid"], ctx["category"], site_log_id=ctx["log"]["id"])
    updated = _data(
        client.patch(
            f"{BASE}/{ctx['pid']}/documents/{doc['id']}", json={"site_log_id": None}
        )
    )
    assert updated["site_log_id"] is None
    assert _log_detail(client, ctx["pid"], ctx["log"]["id"])["documents"] == []
    assert _source_log(client, ctx["pid"], doc["id"]) is None
    # 未传关联字段时保持原有行为
    unchanged = _data(
        client.patch(f"{BASE}/{ctx['pid']}/documents/{doc['id']}", json={"name": "改名后"})
    )
    assert unchanged["site_log_id"] is None


# 11. 查询摘要不修改原始资料
def test_summary_query_is_readonly(client: TestClient, ctx: dict[str, Any]) -> None:
    doc = _document(client, ctx["pid"], ctx["category"], site_log_id=ctx["log"]["id"])
    before = _data(client.get(f"{BASE}/{ctx['pid']}/documents/{doc['id']}"))
    for _ in range(3):
        _log_detail(client, ctx["pid"], ctx["log"]["id"])
        _source_log(client, ctx["pid"], doc["id"])
    after = _data(client.get(f"{BASE}/{ctx['pid']}/documents/{doc['id']}"))
    assert before == after


# 12. 深拷贝保护
def test_summary_deep_copy_protected(client: TestClient, ctx: dict[str, Any]) -> None:
    repo = client.app.state.document_repository
    doc = _document(client, ctx["pid"], ctx["category"], site_log_id=ctx["log"]["id"])
    summaries = repo.list_site_log_documents(ctx["pid"], ctx["log"]["id"])
    assert len(summaries) == 1
    summaries[0].name = "被篡改"
    summaries[0].status = "被篡改"
    stored = repo.get_document(ctx["pid"], doc["id"])
    assert stored.name == "三层模板安装验收记录"
    assert stored.status == "draft"
    # 修改资料快照不影响仓储，也不影响施工日志详情
    snapshot = repo.list_documents(ctx["pid"])
    snapshot[0].site_log_id = "log-x"
    assert repo.get_document(ctx["pid"], doc["id"]).site_log_id == ctx["log"]["id"]
    brief = repo.document_site_log(ctx["pid"], doc["id"])
    assert brief is not None
    brief.log_no = "被篡改"
    assert repo.document_site_log(ctx["pid"], doc["id"]).log_no == ctx["log"]["log_no"]


# 13. Lookup 不可用时拒绝建立关联
def test_lookup_unavailable_rejects_link(client: TestClient, ctx: dict[str, Any]) -> None:
    repo = client.app.state.document_repository
    original = repo._site_log_lookup
    repo._site_log_lookup = None  # 模拟施工日志 Lookup 未装配
    try:
        with pytest.raises(BusinessRuleError, match="不可用"):
            repo.create_document(
                ctx["pid"],
                DocumentInput(
                    doc_number="ZL-013-L1",
                    name="无校验",
                    category_id=ctx["category"],
                    site_log_id=ctx["log"]["id"],
                ),
            )
        # 未传关联字段时兼容原有行为
        created = repo.create_document(
            ctx["pid"],
            DocumentInput(
                doc_number="ZL-013-L2", name="无关联", category_id=ctx["category"]
            ),
        )
        assert created.site_log_id is None
        with pytest.raises(BusinessRuleError, match="不可用"):
            repo.update_document(
                ctx["pid"], created.id, DocumentPatch(site_log_id=ctx["log"]["id"])
            )
        # 显式解除关联不需要 Lookup
        cleared = repo.update_document(ctx["pid"], created.id, DocumentPatch(site_log_id=None))
        assert cleared.site_log_id is None
    finally:
        repo._site_log_lookup = original


# 14. 并发读写不死锁
def test_concurrent_read_write_no_deadlock(client: TestClient, ctx: dict[str, Any]) -> None:
    doc = _document(client, ctx["pid"], ctx["category"], site_log_id=ctx["log"]["id"])
    log_id = ctx["log"]["id"]
    pid = ctx["pid"]

    def read() -> int:
        return len(_log_detail(client, pid, log_id)["documents"])

    def write(index: int) -> str:
        body = {"site_log_id": log_id if index % 2 == 0 else None}
        response = client.patch(f"{BASE}/{pid}/documents/{doc['id']}", json=body)
        assert response.status_code == 200, response.text
        return str(response.json()["data"]["site_log_id"])

    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(read) for _ in range(12)]
        futures += [pool.submit(write, i) for i in range(12)]
        results = [future.result(timeout=30) for future in futures]
    assert all(isinstance(item, (int, str)) for item in results)
    assert isinstance(read(), int)


# 15. 不通过日期、标题、地点、文件名推断关联
def test_no_inference_from_date_title_location_file(
    client: TestClient, ctx: dict[str, Any]
) -> None:
    log = ctx["log"]
    # 日期、地点、队伍、标题、文件名全部与日志一致，但未显式关联
    _document(
        client,
        ctx["pid"],
        ctx["category"],
        doc_number="ZL-013-INF",
        name=log["title"],
        doc_date="2026-02-10",
        description="B区三层 模板一班 10号施工日志",
    )
    assert _log_detail(client, ctx["pid"], log["id"])["documents"] == []
    # 仅传自由文本不产生关联
    doc = _document(
        client, ctx["pid"], ctx["category"], doc_number="ZL-013-INF2", keywords=[log["log_no"]]
    )
    assert doc["site_log_id"] is None
    assert _log_detail(client, ctx["pid"], log["id"])["documents"] == []
