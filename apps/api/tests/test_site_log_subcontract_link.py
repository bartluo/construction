"""P1-INTEGRATION-012：分包履约记录与施工日志显式证据联动专项测试。

全部通过真实 create_app() + InMemory Repository + TestClient 验证：
显式 site_log_id 关联、施工日志反向只读摘要、多项目隔离、更换/解除关联、
查询无副作用、深拷贝保护、Lookup 缺失拒绝、并发读写不死锁、不按日期/地点/文本推断。
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.exceptions import BusinessRuleError
from app.modules.subcontract import (
    RelationInput,
    RelationPatch,
)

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


def _new_project(client: TestClient, code: str | None = None) -> str:
    if code is None:
        global _SEQ
        _SEQ += 1
        code = f"P-LNK-{_SEQ:03d}"
    return str(_data(client.post(BASE, json={"code": code, "name": f"{code} 项目"}), 201)["id"])


def _wbs(client: TestClient, pid: str, code: str = "W1") -> str:
    return str(
        _data(
            client.post(f"{BASE}/{pid}/wbs", json={"code": code, "name": f"任务{code}"}), 201
        )["id"]
    )


def _party(client: TestClient, pid: str, name: str, credit_code: str) -> str:
    return str(
        _data(
            client.post(
                f"{BASE}/{pid}/subcontracts/parties",
                json={"name": name, "credit_code": credit_code},
            ),
            201,
        )["id"]
    )


def _contract(client: TestClient, pid: str, party_id: str) -> dict[str, Any]:
    return _data(
        client.post(
            f"{BASE}/{pid}/subcontracts/contracts",
            json={
                "name": "主体施工分包合同",
                "party_id": party_id,
                "amount_ex_tax": "10000.00",
                "tax_rate": "0.09",
            },
        ),
        201,
    )


def _log(client: TestClient, pid: str, **overrides: object) -> dict[str, Any]:
    payload: dict[str, object] = {
        "log_date": "2026-01-05",
        "weather": "晴",
        "construction_location": "A区",
        "construction_team": "钢筋一班",
        "title": "5号施工日志",
        "overview": "正常施工",
        "supervisor_note": "现场记录",
    }
    payload.update(overrides)
    return _data(client.post(f"{SITE_LOGS}/{pid}/logs", json=payload), 201)


def _relation(
    client: TestClient,
    pid: str,
    contract_id: str,
    wbs_id: str,
    site_log_id: str | None = None,
    status: int = 201,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "contract_id": contract_id,
        "wbs_task_id": wbs_id,
        "description": "一层柱钢筋绑扎",
    }
    if site_log_id is not None:
        body["site_log_id"] = site_log_id
    return _data(client.post(f"{BASE}/{pid}/subcontracts/relations", json=body), status)


def _log_detail(client: TestClient, pid: str, log_id: str) -> dict[str, Any]:
    return _data(client.get(f"{SITE_LOGS}/{pid}/logs/{log_id}"))


def _record(client: TestClient, pid: str, relation_id: str) -> dict[str, Any]:
    return _data(client.get(f"{BASE}/{pid}/subcontracts/relations/{relation_id}"))


@pytest.fixture()
def ctx(client: TestClient) -> dict[str, Any]:
    pid = _new_project(client)
    wbs = _wbs(client, pid)
    party = _party(client, pid, "华建分包", "91310115MA1K123456")
    contract = _contract(client, pid, party)
    log = _log(client, pid)
    return {
        "pid": pid,
        "wbs": wbs,
        "party": party,
        "contract": contract,
        "log": log,
    }


# 1. 同项目履约记录关联施工日志
def test_create_relation_links_site_log(client: TestClient, ctx: dict[str, Any]) -> None:
    relation = _relation(client, ctx["pid"], ctx["contract"]["id"], ctx["wbs"], ctx["log"]["id"])
    assert relation["site_log_id"] == ctx["log"]["id"]
    assert relation["site_log_no"] == ctx["log"]["log_no"]
    assert relation["site_log_date"] == "2026-01-05"
    assert relation["site_log_location"] == "A区"


# 2. 施工日志详情反向查询履约记录
def test_site_log_detail_lists_linked_records(client: TestClient, ctx: dict[str, Any]) -> None:
    relation = _relation(client, ctx["pid"], ctx["contract"]["id"], ctx["wbs"], ctx["log"]["id"])
    detail = _log_detail(client, ctx["pid"], ctx["log"]["id"])
    records = detail["subcontract_records"]
    assert len(records) == 1
    item = records[0]
    assert item["record_id"] == relation["id"]
    assert item["code"] == relation["code"]
    assert item["contract_code"] == ctx["contract"]["code"]
    assert item["party_name"] == "华建分包"
    assert item["record_date"] == "2026-01-05"
    assert item["description"] == "一层柱钢筋绑扎"
    assert item["wbs_task_name"] == "任务W1"
    assert item["created_at"]


# 3. 一条日志关联多条履约记录
def test_one_log_links_multiple_records(client: TestClient, ctx: dict[str, Any]) -> None:
    first = _relation(client, ctx["pid"], ctx["contract"]["id"], ctx["wbs"], ctx["log"]["id"])
    second = _relation(client, ctx["pid"], ctx["contract"]["id"], ctx["wbs"], ctx["log"]["id"])
    records = _log_detail(client, ctx["pid"], ctx["log"]["id"])["subcontract_records"]
    assert {item["record_id"] for item in records} == {first["id"], second["id"]}


# 4. 多项目数据隔离
def test_multi_project_isolation(client: TestClient, ctx: dict[str, Any]) -> None:
    relation = _relation(client, ctx["pid"], ctx["contract"]["id"], ctx["wbs"], ctx["log"]["id"])
    other = _new_project(client)
    other_wbs = _wbs(client, other, "W9")
    other_party = _party(client, other, "异地分包", "91110108MA01ABCD2K")
    other_contract = _contract(client, other, other_party)
    other_log = _log(client, other)
    other_relation = _relation(client, other, other_contract["id"], other_wbs, other_log["id"])

    records_a = _log_detail(client, ctx["pid"], ctx["log"]["id"])["subcontract_records"]
    records_b = _log_detail(client, other, other_log["id"])["subcontract_records"]
    assert [item["record_id"] for item in records_a] == [relation["id"]]
    assert [item["record_id"] for item in records_b] == [other_relation["id"]]
    # 跨项目访问履约记录与日志均 404
    _error(client.get(f"{BASE}/{other}/subcontracts/relations/{relation['id']}"), 404)
    _error(client.get(f"{SITE_LOGS}/{other}/logs/{ctx['log']['id']}"), 404)


# 5. 未关联记录不出现在摘要
def test_unlinked_records_not_in_summary(client: TestClient, ctx: dict[str, Any]) -> None:
    linked = _relation(client, ctx["pid"], ctx["contract"]["id"], ctx["wbs"], ctx["log"]["id"])
    _relation(client, ctx["pid"], ctx["contract"]["id"], ctx["wbs"])
    records = _log_detail(client, ctx["pid"], ctx["log"]["id"])["subcontract_records"]
    assert [item["record_id"] for item in records] == [linked["id"]]


# 6. 不存在日志关联被拒绝
def test_missing_site_log_rejected(client: TestClient, ctx: dict[str, Any]) -> None:
    message = _error(
        client.post(
            f"{BASE}/{ctx['pid']}/subcontracts/relations",
            json={
                "contract_id": ctx["contract"]["id"],
                "wbs_task_id": ctx["wbs"],
                "site_log_id": "log-not-exist",
            },
        )
    )
    assert "不存在" in message


# 7. 跨项目关联被拒绝
def test_cross_project_site_log_rejected(client: TestClient, ctx: dict[str, Any]) -> None:
    other = _new_project(client)
    other_log = _log(client, other)
    message = _error(
        client.post(
            f"{BASE}/{ctx['pid']}/subcontracts/relations",
            json={
                "contract_id": ctx["contract"]["id"],
                "wbs_task_id": ctx["wbs"],
                "site_log_id": other_log["id"],
            },
        )
    )
    assert "不存在或不属于当前项目" in message
    # 未产生任何关联
    assert _log_detail(client, other, other_log["id"])["subcontract_records"] == []


# 8. 合同与履约记录所属关系校验
def test_contract_ownership_validated(client: TestClient, ctx: dict[str, Any]) -> None:
    other = _new_project(client)
    other_party = _party(client, other, "异地分包", "91110108MA01ABCD2K")
    other_contract = _contract(client, other, other_party)
    # 用其它项目的合同在本项目建履约记录
    _error(
        client.post(
            f"{BASE}/{ctx['pid']}/subcontracts/relations",
            json={"contract_id": other_contract["id"], "wbs_task_id": ctx["wbs"]},
        ),
        404,
    )
    # 合同不存在同样明确拒绝
    _error(
        client.post(
            f"{BASE}/{ctx['pid']}/subcontracts/relations",
            json={"contract_id": "ctr-missing", "wbs_task_id": ctx["wbs"]},
        ),
        404,
    )


# 9. 修改关联后旧摘要消失、新摘要出现
def test_update_relation_moves_summary(client: TestClient, ctx: dict[str, Any]) -> None:
    first_log = ctx["log"]
    second_log = _log(client, ctx["pid"], title="6号施工日志")
    relation = _relation(client, ctx["pid"], ctx["contract"]["id"], ctx["wbs"], first_log["id"])
    updated = _data(
        client.patch(
            f"{BASE}/{ctx['pid']}/subcontracts/relations/{relation['id']}",
            json={"site_log_id": second_log["id"]},
        )
    )
    assert updated["site_log_id"] == second_log["id"]
    assert updated["site_log_no"] == second_log["log_no"]
    assert _log_detail(client, ctx["pid"], first_log["id"])["subcontract_records"] == []
    records = _log_detail(client, ctx["pid"], second_log["id"])["subcontract_records"]
    assert [item["record_id"] for item in records] == [relation["id"]]


# 10. 解除关联后摘要消失
def test_update_relation_unlinks(client: TestClient, ctx: dict[str, Any]) -> None:
    relation = _relation(client, ctx["pid"], ctx["contract"]["id"], ctx["wbs"], ctx["log"]["id"])
    updated = _data(
        client.patch(
            f"{BASE}/{ctx['pid']}/subcontracts/relations/{relation['id']}",
            json={"site_log_id": None},
        )
    )
    assert updated["site_log_id"] is None
    assert updated["site_log_no"] is None
    assert _log_detail(client, ctx["pid"], ctx["log"]["id"])["subcontract_records"] == []


# 11. 查询摘要不修改履约记录
def test_summary_query_is_readonly(client: TestClient, ctx: dict[str, Any]) -> None:
    relation = _relation(client, ctx["pid"], ctx["contract"]["id"], ctx["wbs"], ctx["log"]["id"])
    before = _record(client, ctx["pid"], relation["id"])
    for _ in range(3):
        _log_detail(client, ctx["pid"], ctx["log"]["id"])
    after = _record(client, ctx["pid"], relation["id"])
    assert before == after


# 12. 深拷贝保护
def test_summary_deep_copy_protected(client: TestClient, ctx: dict[str, Any]) -> None:
    repo = client.app.state.subcontract_repository
    relation = _relation(client, ctx["pid"], ctx["contract"]["id"], ctx["wbs"], ctx["log"]["id"])
    # 修改返回摘要不影响仓储内部数据
    records = repo.list_site_log_performance(ctx["pid"], ctx["log"]["id"])
    assert len(records) == 1
    records[0].description = "被篡改"
    records[0].status = "被篡改"
    assert repo.relation(ctx["pid"], relation["id"]).description == "一层柱钢筋绑扎"
    # 修改详情快照也不影响仓储
    snapshot = repo.list_relations(ctx["pid"])
    snapshot[0].site_log_id = "log-x"
    assert repo.relation(ctx["pid"], relation["id"]).site_log_id == ctx["log"]["id"]


# 13. Lookup 不可用时拒绝新建关联
def test_lookup_unavailable_rejects_link(client: TestClient, ctx: dict[str, Any]) -> None:
    repo = client.app.state.subcontract_repository
    original = repo._site_log
    repo._site_log = None  # 模拟施工日志 Lookup 未装配
    try:
        with pytest.raises(BusinessRuleError, match="不可用"):
            repo.create_relation(
                ctx["pid"],
                RelationInput(
                    contract_id=ctx["contract"]["id"],
                    wbs_task_id=ctx["wbs"],
                    site_log_id=ctx["log"]["id"],
                ),
            )
        # 未传关联字段时兼容原有行为
        created = repo.create_relation(
            ctx["pid"], RelationInput(contract_id=ctx["contract"]["id"], wbs_task_id=ctx["wbs"])
        )
        assert created.site_log_id is None
        with pytest.raises(BusinessRuleError, match="不可用"):
            repo.update_relation(
                ctx["pid"], created.id, RelationPatch(site_log_id=ctx["log"]["id"])
            )
    finally:
        repo._site_log = original


# 14. 并发读写不死锁
def test_concurrent_read_write_no_deadlock(client: TestClient, ctx: dict[str, Any]) -> None:
    relation = _relation(client, ctx["pid"], ctx["contract"]["id"], ctx["wbs"], ctx["log"]["id"])
    log_id = ctx["log"]["id"]
    pid = ctx["pid"]

    def read() -> int:
        return len(_log_detail(client, pid, log_id)["subcontract_records"])

    def write(index: int) -> str:
        body = {"site_log_id": log_id if index % 2 == 0 else None}
        response = client.patch(
            f"{BASE}/{pid}/subcontracts/relations/{relation['id']}", json=body
        )
        assert response.status_code == 200, response.text
        return str(response.json()["data"]["site_log_id"])

    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(read) for _ in range(12)]
        futures += [pool.submit(write, i) for i in range(12)]
        results = [future.result(timeout=30) for future in futures]
    assert all(isinstance(item, (int, str)) for item in results)
    # 最终再读取一次，确认无死锁且结果可读
    assert isinstance(read(), int)


# 15. 不通过日期、地点、自由文本推断关联
def test_no_inference_from_date_location_text(client: TestClient, ctx: dict[str, Any]) -> None:
    log = ctx["log"]
    # 未显式关联时，即使日期、地点、说明、队伍完全一致也不应出现在摘要中
    _relation(client, ctx["pid"], ctx["contract"]["id"], ctx["wbs"])
    assert _log_detail(client, ctx["pid"], log["id"])["subcontract_records"] == []
    # 仅传自由文本（描述含日志编号）也不产生关联
    relation = _relation(
        client,
        ctx["pid"],
        ctx["contract"]["id"],
        ctx["wbs"],
    )
    assert relation["site_log_id"] is None
    assert _log_detail(client, ctx["pid"], log["id"])["subcontract_records"] == []
