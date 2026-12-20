"""P1-INTEGRATION-014：工程变更与工程资料档案双向证据联动专项测试。

全部通过真实 create_app() + InMemory Repository + TestClient 验证：
变更详情关联资料摘要、资料详情反向关联变更、替换/移除附件后的关联同步、
跨项目隔离、只读无副作用、深拷贝保护、Lookup 缺失明确失败、并发读写不死锁、
不按文本/日期/名称推断关联。
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.exceptions import BusinessRuleError
from app.modules.change import ChangePatch

BASE = "/api/v1/projects"


def _data(response: Any, status_code: int = 200) -> Any:
    assert response.status_code == status_code, response.text
    body = response.json()
    assert "data" in body, response.text
    return body["data"]


def _error(response: Any, status_code: int = 422) -> str:
    assert response.status_code == status_code, response.text
    return str(response.json()["error"]["message"])


def _new_project(client: TestClient) -> str:
    code = f"P-LNK-{uuid4().hex[:6].upper()}"
    return str(_data(client.post(BASE, json={"code": code, "name": f"{code} 项目"}), 201)["id"])


def _category(client: TestClient, pid: str, name: str = "设计变更") -> str:
    return str(
        _data(client.post(f"{BASE}/{pid}/documents/categories", json={"name": name}), 201)["id"]
    )


def _document(
    client: TestClient, pid: str, category_id: str, doc_number: str = "ZL-014-001", **extra: Any
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "doc_number": doc_number,
        "name": "承台尺寸调整设计变更单",
        "category_id": category_id,
        **extra,
    }
    return dict(_data(client.post(f"{BASE}/{pid}/documents", json=body), 201))


def _change(
    client: TestClient, pid: str, code: str = "CHG-014-001", **overrides: Any
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "code": code,
        "title": "承台尺寸调整",
        "change_type": "design",
        "proposed_by_org": "设计院",
        "proposer": "张工",
        "proposed_on": "2026-02-01",
        "reason": "地质条件与勘察报告不符",
        "original_design": "承台 2.0m×2.0m",
        "revised_design": "承台 2.4m×2.4m",
        "scope": "1# 楼基础",
        "affected_area": "A 区",
        "urgency": "high",
    }
    body.update(overrides)
    return dict(_data(client.post(f"{BASE}/{pid}/changes", json=body), 201))


def _detail(client: TestClient, pid: str, change_id: str) -> dict[str, Any]:
    return dict(_data(client.get(f"{BASE}/{pid}/changes/{change_id}/detail")))


def _reverse(client: TestClient, pid: str, document_id: str, status: int = 200) -> Any:
    return _data(
        client.get(f"{BASE}/{pid}/documents/{document_id}/change-records"), status
    )


@pytest.fixture()
def ctx(client: TestClient) -> dict[str, Any]:
    pid = _new_project(client)
    category = _category(client, pid)
    doc = _document(client, pid, category)
    change = _change(client, pid, attachments=[{"document_id": doc["id"], "note": "变更依据"}])
    return {"pid": pid, "category": category, "doc": doc, "change": change}


# 1. 同项目变更引用资料：引用经既有附件解析保存编号与名称
def test_change_references_document(client: TestClient, ctx: dict[str, Any]) -> None:
    attachments = _detail(client, ctx["pid"], ctx["change"]["id"])["change"]["attachments"]
    assert len(attachments) == 1
    assert attachments[0]["document_id"] == ctx["doc"]["id"]
    assert attachments[0]["document_code"] == ctx["doc"]["code"]
    assert attachments[0]["document_name"] == ctx["doc"]["name"]
    assert attachments[0]["note"] == "变更依据"


# 2. 工程变更详情返回正确资料摘要
def test_change_detail_returns_document_summary(
    client: TestClient, ctx: dict[str, Any]
) -> None:
    documents = _detail(client, ctx["pid"], ctx["change"]["id"])["documents"]
    assert len(documents) == 1
    item = documents[0]
    assert item["document_id"] == ctx["doc"]["id"]
    assert item["document_code"] == ctx["doc"]["code"]
    assert item["document_name"] == ctx["doc"]["name"]
    assert item["category_name"] == "设计变更"
    assert item["status"] == "draft"
    assert item["archived"] is False
    assert item["archived_date"] is None
    assert item["attachment_count"] == 0
    assert item["note"] == "变更依据"
    assert item["available"] is True


# 3. 资料反向查询单条变更
def test_document_lists_single_change(client: TestClient, ctx: dict[str, Any]) -> None:
    records = _reverse(client, ctx["pid"], ctx["doc"]["id"])
    assert len(records) == 1
    item = records[0]
    assert item["change_id"] == ctx["change"]["id"]
    assert item["code"] == ctx["change"]["code"]
    assert item["title"] == "承台尺寸调整"
    assert item["change_type"] == "design"
    assert item["status"] == "draft"
    assert item["proposed_on"] == "2026-02-01"
    assert item["project_id"] == ctx["pid"]


# 4. 一份资料被多个变更引用
def test_one_document_referenced_by_multiple_changes(
    client: TestClient, ctx: dict[str, Any]
) -> None:
    second = _change(
        client,
        ctx["pid"],
        code="CHG-014-002",
        title="材料替换",
        change_type="material",
        proposed_on="2026-01-15",
        attachments=[{"document_id": ctx["doc"]["id"]}],
    )
    records = _reverse(client, ctx["pid"], ctx["doc"]["id"])
    assert [item["change_id"] for item in records] == [second["id"], ctx["change"]["id"]]
    assert {item["code"] for item in records} == {"CHG-014-001", "CHG-014-002"}


# 5. 一个变更引用多份资料
def test_one_change_references_multiple_documents(
    client: TestClient, ctx: dict[str, Any]
) -> None:
    second = _document(client, ctx["pid"], ctx["category"], doc_number="ZL-014-002")
    _data(
        client.patch(
            f"{BASE}/{ctx['pid']}/changes/{ctx['change']['id']}",
            json={
                "attachments": [
                    {"document_id": ctx["doc"]["id"]},
                    {"document_id": second["id"]},
                ]
            },
        )
    )
    documents = _detail(client, ctx["pid"], ctx["change"]["id"])["documents"]
    assert [item["document_id"] for item in documents] == [ctx["doc"]["id"], second["id"]]
    assert all(item["available"] is True for item in documents)


# 6. 替换附件后旧关联消失
def test_replace_attachment_removes_old_link(
    client: TestClient, ctx: dict[str, Any]
) -> None:
    second = _document(client, ctx["pid"], ctx["category"], doc_number="ZL-014-REP")
    _data(
        client.patch(
            f"{BASE}/{ctx['pid']}/changes/{ctx['change']['id']}",
            json={"attachments": [{"document_id": second["id"]}]},
        )
    )
    documents = _detail(client, ctx["pid"], ctx["change"]["id"])["documents"]
    assert [item["document_id"] for item in documents] == [second["id"]]
    assert _reverse(client, ctx["pid"], ctx["doc"]["id"]) == []
    assert [item["change_id"] for item in _reverse(client, ctx["pid"], second["id"])] == [
        ctx["change"]["id"]
    ]


# 7. 移除附件后反向关联消失
def test_remove_attachment_removes_reverse_link(
    client: TestClient, ctx: dict[str, Any]
) -> None:
    _data(
        client.patch(
            f"{BASE}/{ctx['pid']}/changes/{ctx['change']['id']}",
            json={"attachments": []},
        )
    )
    assert _detail(client, ctx["pid"], ctx["change"]["id"])["documents"] == []
    assert _reverse(client, ctx["pid"], ctx["doc"]["id"]) == []


# 8. 不存在资料引用的处理：拒绝登记，不留下半成品关联
def test_missing_document_reference_rejected(
    client: TestClient, ctx: dict[str, Any]
) -> None:
    message = _error(
        client.post(
            f"{BASE}/{ctx['pid']}/changes",
            json={
                "code": "CHG-014-404",
                "title": "不存在资料",
                "change_type": "design",
                "proposed_on": "2026-02-01",
                "reason": "测试",
                "attachments": [{"document_id": "doc-not-exist"}],
            },
        ),
        404,
    )
    assert "不存在或不属于当前项目" in message
    listed = _data(client.get(f"{BASE}/{ctx['pid']}/changes"))
    items = listed["items"] if isinstance(listed, dict) else listed
    assert all(item["code"] != "CHG-014-404" for item in items)
    # 反向查询不存在的资料明确 404，不伪装成“无关联”
    _error(client.get(f"{BASE}/{ctx['pid']}/documents/doc-not-exist/change-records"), 404)


# 9. 跨项目资料引用拒绝
def test_cross_project_document_reference_rejected(
    client: TestClient, ctx: dict[str, Any]
) -> None:
    other = _new_project(client)
    other_doc = _document(client, other, _category(client, other), doc_number="ZL-014-X")
    message = _error(
        client.post(
            f"{BASE}/{ctx['pid']}/changes",
            json={
                "code": "CHG-014-X",
                "title": "跨项目资料",
                "change_type": "design",
                "proposed_on": "2026-02-01",
                "reason": "测试",
                "attachments": [{"document_id": other_doc["id"]}],
            },
        ),
        404,
    )
    assert "不存在或不属于当前项目" in message
    assert _reverse(client, other, other_doc["id"]) == []


# 10. 跨项目反向查询隔离
def test_cross_project_reverse_query_isolated(
    client: TestClient, ctx: dict[str, Any]
) -> None:
    other = _new_project(client)
    other_category = _category(client, other)
    other_doc = _document(client, other, other_category, doc_number="ZL-014-B")
    other_change = _change(
        client,
        other,
        code="CHG-014-B",
        attachments=[{"document_id": other_doc["id"]}],
    )
    # 各自项目只看到自己的关联
    assert [item["change_id"] for item in _reverse(client, other, other_doc["id"])] == [
        other_change["id"]
    ]
    assert _reverse(client, ctx["pid"], ctx["doc"]["id"])[0]["change_id"] == ctx["change"]["id"]
    # 用本项目 id 去查另一项目：资料不存在，不得跨项目回显
    _error(client.get(f"{BASE}/{other}/documents/{ctx['doc']['id']}/change-records"), 404)
    _error(client.get(f"{BASE}/{ctx['pid']}/changes/{other_change['id']}/detail"), 404)


# 11. 未关联资料不进入结果
def test_unlinked_document_not_in_results(client: TestClient, ctx: dict[str, Any]) -> None:
    loose = _document(client, ctx["pid"], ctx["category"], doc_number="ZL-014-LOOSE")
    assert _reverse(client, ctx["pid"], loose["id"]) == []
    documents = _detail(client, ctx["pid"], ctx["change"]["id"])["documents"]
    assert [item["document_id"] for item in documents] == [ctx["doc"]["id"]]


# 12. 查询不修改原始记录
def test_queries_are_readonly(client: TestClient, ctx: dict[str, Any]) -> None:
    before_change = _data(client.get(f"{BASE}/{ctx['pid']}/changes/{ctx['change']['id']}"))
    before_doc = _data(client.get(f"{BASE}/{ctx['pid']}/documents/{ctx['doc']['id']}"))
    before_events = _data(client.get(f"{BASE}/{ctx['pid']}/changes/events"))
    for _ in range(3):
        _detail(client, ctx["pid"], ctx["change"]["id"])
        _reverse(client, ctx["pid"], ctx["doc"]["id"])
    assert _data(client.get(f"{BASE}/{ctx['pid']}/changes/{ctx['change']['id']}")) == before_change
    assert _data(client.get(f"{BASE}/{ctx['pid']}/documents/{ctx['doc']['id']}")) == before_doc
    assert _data(client.get(f"{BASE}/{ctx['pid']}/changes/events")) == before_events


# 13. 深拷贝保护
def test_summary_deep_copy_protected(client: TestClient, ctx: dict[str, Any]) -> None:
    change_repo = client.app.state.change_repository
    doc_repo = client.app.state.document_repository
    detail = change_repo.change_detail(ctx["pid"], ctx["change"]["id"])
    detail.documents[0].document_name = "被篡改"
    detail.documents[0].status = "被篡改"
    assert change_repo.change_detail(ctx["pid"], ctx["change"]["id"]).documents[
        0
    ].document_name == "承台尺寸调整设计变更单"
    briefs = change_repo.list_document_change_briefs(ctx["pid"], ctx["doc"]["id"])
    briefs[0].title = "被篡改"
    assert (
        change_repo.list_document_change_briefs(ctx["pid"], ctx["doc"]["id"])[0].title
        == "承台尺寸调整"
    )
    records = doc_repo.document_change_records(ctx["pid"], ctx["doc"]["id"])
    records[0].code = "被篡改"
    assert doc_repo.document_change_records(ctx["pid"], ctx["doc"]["id"])[0].code == "CHG-014-001"
    # 篡改变更侧返回的附件快照不影响仓储
    snapshot = change_repo.get_change(ctx["pid"], ctx["change"]["id"])
    snapshot.attachments[0].document_name = "被篡改"
    assert (
        change_repo.get_change(ctx["pid"], ctx["change"]["id"]).attachments[0].document_name
        == "承台尺寸调整设计变更单"
    )


# 14. Lookup 不可用时明确失败
def test_lookup_unavailable_fails_explicitly(
    client: TestClient, ctx: dict[str, Any]
) -> None:
    doc_repo = client.app.state.document_repository
    change_repo = client.app.state.change_repository
    original = doc_repo._change_lookup
    doc_repo._change_lookup = None  # 模拟变更反向 Lookup 未装配
    try:
        with pytest.raises(BusinessRuleError) as raised:
            doc_repo.document_change_records(ctx["pid"], ctx["doc"]["id"])
        assert "不可用" in str(raised.value)
    finally:
        doc_repo._change_lookup = original
    # 变更侧资料 Lookup 不可用：摘要明确标记不可用，不伪造资料信息
    original_doc = change_repo._document_lookup
    change_repo._document_lookup = None
    try:
        documents = change_repo.change_detail(ctx["pid"], ctx["change"]["id"]).documents
        assert len(documents) == 1
        assert documents[0].available is False
        assert documents[0].category_name == ""
        assert documents[0].status == ""
        assert documents[0].attachment_count == 0
    finally:
        change_repo._document_lookup = original_doc
    # 资料在变更引用后被移除：摘要明确标记不可用，反向查询明确 404
    loose = _document(client, ctx["pid"], ctx["category"], doc_number="ZL-014-DEL")
    stale_change = _change(
        client,
        ctx["pid"],
        code="CHG-014-DEL",
        attachments=[{"document_id": loose["id"]}],
    )
    assert len(_reverse(client, ctx["pid"], loose["id"])) == 1
    doc_repo._pd(ctx["pid"]).documents.pop(loose["id"])
    stale_docs = change_repo.change_detail(ctx["pid"], stale_change["id"]).documents
    stale = next(item for item in stale_docs if item.document_id == loose["id"])
    assert stale.available is False
    assert stale.category_name == ""
    assert stale.attachment_count == 0
    _error(client.get(f"{BASE}/{ctx['pid']}/documents/{loose['id']}/change-records"), 404)


# 15. 并发读写不死锁
def test_concurrent_read_write_no_deadlock(client: TestClient, ctx: dict[str, Any]) -> None:
    pid = ctx["pid"]
    change_id = ctx["change"]["id"]
    doc_id = ctx["doc"]["id"]

    def read_change() -> int:
        return len(_detail(client, pid, change_id)["documents"])

    def read_document() -> int:
        return len(_reverse(client, pid, doc_id))

    def write(index: int) -> int:
        body = {"attachments": [{"document_id": doc_id}] if index % 2 == 0 else []}
        response = client.patch(f"{BASE}/{pid}/changes/{change_id}", json=body)
        assert response.status_code == 200, response.text
        return len(response.json()["data"]["attachments"])

    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(read_change) for _ in range(10)]
        futures += [pool.submit(read_document) for _ in range(10)]
        futures += [pool.submit(write, i) for i in range(10)]
        results = [future.result(timeout=60) for future in futures]
    assert all(isinstance(item, int) for item in results)


# 16. 不按文本、日期或名称推断关联
def test_no_inference_from_text_date_or_name(
    client: TestClient, ctx: dict[str, Any]
) -> None:
    # 编号、名称、日期、分类与变更完全一致，但未被附件显式引用
    _document(
        client,
        ctx["pid"],
        ctx["category"],
        doc_number=ctx["change"]["code"],
        name="承台尺寸调整",
        doc_date="2026-02-01",
        description="CHG-014-001 承台尺寸调整",
        keywords=[ctx["change"]["code"]],
    )
    documents = _detail(client, ctx["pid"], ctx["change"]["id"])["documents"]
    assert [item["document_id"] for item in documents] == [ctx["doc"]["id"]]
    # 反方向：名称与变更相同但无附件引用的资料，反向列表为空
    loose = _document(
        client, ctx["pid"], ctx["category"], doc_number="ZL-014-INF", name="承台尺寸调整"
    )
    assert _reverse(client, ctx["pid"], loose["id"]) == []
    # 变更侧自由文本不得影响附件解析
    patched = _data(
        client.patch(
            f"{BASE}/{ctx['pid']}/changes/{ctx['change']['id']}",
            json={"note": loose["id"]},
        )
    )
    assert patched["attachments"][0]["document_id"] == ctx["doc"]["id"]
    assert _reverse(client, ctx["pid"], loose["id"]) == []


# 17. 附件替换接口不接受空列表以外的隐式推断；空列表即显式移除
def test_change_patch_without_attachments_keeps_link(
    client: TestClient, ctx: dict[str, Any]
) -> None:
    _data(
        client.patch(
            f"{BASE}/{ctx['pid']}/changes/{ctx['change']['id']}",
            json={"title": "仅修改标题"},
        )
    )
    documents = _detail(client, ctx["pid"], ctx["change"]["id"])["documents"]
    assert [item["document_id"] for item in documents] == [ctx["doc"]["id"]]
    assert [item["change_id"] for item in _reverse(client, ctx["pid"], ctx["doc"]["id"])] == [
        ctx["change"]["id"]
    ]


# 18. 资料反向查询不会回调工程变更详情组装（跨模块只读 Lookup 无锁嵌套）
def test_reverse_query_uses_snapshot_lookup_only(
    client: TestClient, ctx: dict[str, Any]
) -> None:
    repo = client.app.state.document_repository
    calls: list[tuple[str, str]] = []
    original = repo._change_lookup

    def spy(project_id: str, document_id: str) -> Any:
        calls.append((project_id, document_id))
        return original(project_id, document_id)  # type: ignore[misc]

    repo._change_lookup = spy
    try:
        records = repo.document_change_records(ctx["pid"], ctx["doc"]["id"])
    finally:
        repo._change_lookup = original
    assert calls == [(ctx["pid"], ctx["doc"]["id"])]
    assert [item.change_id for item in records] == [ctx["change"]["id"]]


# 19. 变更侧 Patch 显式传入 attachments=None 时不改变关联
def test_change_patch_none_attachments_keeps_links(
    client: TestClient, ctx: dict[str, Any]
) -> None:
    repo = client.app.state.change_repository
    repo.update_change(
        ctx["pid"], ctx["change"]["id"], ChangePatch.model_validate({"urgency": "normal"})
    )
    documents = repo.change_detail(ctx["pid"], ctx["change"]["id"]).documents
    assert [item.document_id for item in documents] == [ctx["doc"]["id"]]
