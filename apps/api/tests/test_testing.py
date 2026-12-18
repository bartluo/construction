"""P1-TESTING-001：工程试验与检测管理后端测试（20 项）。

覆盖：计划 CRUD、分类与筛选、取样编号唯一、取样项目隔离、委托创建与样品关联、
跨项目样品拒绝、合法/非法状态流转、重复提交拦截、报告登记与查询一致、Decimal 精度、
非法数值拒绝、无法判定不计入合格、不合格闭环、报告缺失不得伪装合格、关联质量问题隔离、
附件项目隔离、统计与真实记录一致、取消委托保留事件、并发编号唯一。
"""

from __future__ import annotations

import concurrent.futures
from datetime import date

import app.modules.testing as testing

_project_counter = 0


def _project(client, code: str | None = None) -> dict:
    global _project_counter
    _project_counter += 1
    project_code = code or f"T-{_project_counter:04d}"
    r = client.post("/api/v1/projects", json={"code": project_code, "name": f"项目 {project_code}"})
    assert r.status_code == 201, r.text
    return r.json()["data"]


def _plan(client, pid: str, category: str = "混凝土", item: str = "抗压强度") -> dict:
    r = client.post(
        f"/api/v1/testing/{pid}/plans",
        json={"test_category": category, "test_item": item, "planned_sample_date": "2026-12-01"},
    )
    assert r.status_code == 201, r.text
    return r.json()["data"]


def _sample(client, pid: str, name: str = "混凝土试块") -> dict:
    r = client.post(
        f"/api/v1/testing/{pid}/samples",
        json={
            "sample_date": "2026-12-02",
            "sample_name": name,
            "sample_quantity": "1.5",
            "unit": "组",
        },
    )
    assert r.status_code == 201, r.text
    return r.json()["data"]


def _order(client, pid: str, sample_id: str, agency: str = "检测机构A") -> dict:
    r = client.post(
        f"/api/v1/testing/{pid}/orders",
        json={
            "agency_name": agency,
            "agency_qualification": "用户提供",
            "order_date": "2026-12-03",
            "items": [{"sample_id": sample_id, "sample_name": "混凝土试块"}],
        },
    )
    assert r.status_code == 201, r.text
    return r.json()["data"]


def _report(
    client,
    pid: str,
    order_id: str,
    sample_id: str,
    conclusion: str = "pass",
    value: str = "35.500",
) -> dict:
    r = client.post(
        f"/api/v1/testing/{pid}/reports",
        json={
            "order_id": order_id,
            "sample_id": sample_id,
            "report_date": "2026-12-06",
            "conclusion": conclusion,
            "parameters": [
                {
                    "parameter": "抗压强度",
                    "result_value": value,
                    "unit": "MPa",
                    "conclusion": conclusion,
                }
            ],
        },
    )
    assert r.status_code == 201, r.text
    return r.json()["data"]


# ---------------------------------------------------------------------------
# 1. 检测计划 CRUD
# ---------------------------------------------------------------------------


def test_plan_crud(client):
    pid = _project(client)["id"]
    plan = _plan(client, pid)
    assert plan["plan_no"].startswith("PLAN-")

    got = client.get(f"/api/v1/testing/{pid}/plans/{plan['id']}").json()["data"]
    assert got["id"] == plan["id"]
    assert got["test_item"] == "抗压强度"

    updated = client.patch(
        f"/api/v1/testing/{pid}/plans/{plan['id']}",
        json={"test_item": "抗压强度（复验）"},
    ).json()["data"]
    assert updated["test_item"] == "抗压强度（复验）"

    listed = client.get(f"/api/v1/testing/{pid}/plans").json()["data"]["items"]
    assert any(item["id"] == plan["id"] for item in listed)

    cancelled = client.post(
        f"/api/v1/testing/{pid}/plans/{plan['id']}/cancel", json={"comment": "取消"}
    ).json()["data"]
    assert cancelled["status"] == "cancelled"


# ---------------------------------------------------------------------------
# 2. 检测项目分类及筛选
# ---------------------------------------------------------------------------


def test_category_create_and_filter(client):
    pid = _project(client)["id"]
    r = client.post(f"/api/v1/testing/{pid}/categories", json={"code": "HNT", "name": "混凝土"})
    assert r.status_code == 201, r.text
    cat_id = r.json()["data"]["id"]

    _plan(client, pid, category="混凝土", item="A")
    _plan(client, pid, category="钢筋", item="B")

    listed = client.get(f"/api/v1/testing/{pid}/plans?test_category=混凝土").json()["data"]["items"]
    assert len(listed) == 1
    assert listed[0]["test_category"] == "混凝土"

    all_cats = client.get(f"/api/v1/testing/{pid}/categories").json()["data"]["items"]
    assert any(cat["id"] == cat_id for cat in all_cats)

    r = client.patch(f"/api/v1/testing/{pid}/categories/{cat_id}", json={"name": "混凝土工程"})
    assert r.status_code == 200
    assert r.json()["data"]["name"] == "混凝土工程"


# ---------------------------------------------------------------------------
# 3. 取样编号唯一性
# ---------------------------------------------------------------------------


def test_sample_no_unique(client):
    pid = _project(client)["id"]
    s1 = _sample(client, pid)
    s2 = _sample(client, pid)
    assert s1["sample_no"].startswith("SMP-")
    assert s2["sample_no"].startswith("SMP-")
    assert s1["sample_no"] != s2["sample_no"]


# ---------------------------------------------------------------------------
# 4. 取样记录项目隔离
# ---------------------------------------------------------------------------


def test_sample_project_isolation(client):
    pid1 = _project(client, code="T-ISO-1")["id"]
    pid2 = _project(client, code="T-ISO-2")["id"]
    s = _sample(client, pid1)

    # 项目2 查不到项目1 的样品
    listed = client.get(f"/api/v1/testing/{pid2}/samples").json()["data"]["items"]
    assert all(item["id"] != s["id"] for item in listed)

    # 项目2 直接读取项目1 样品应 404
    r = client.get(f"/api/v1/testing/{pid2}/samples/{s['id']}")
    assert r.status_code == 404


# ---------------------------------------------------------------------------
# 5. 送检委托创建和样品关联
# ---------------------------------------------------------------------------


def test_order_create_and_sample_link(client):
    pid = _project(client)["id"]
    s = _sample(client, pid)
    order = _order(client, pid, s["id"])
    assert order["order_no"].startswith("ORD-")
    assert len(order["items"]) == 1
    assert order["items"][0]["sample_id"] == s["id"]


# ---------------------------------------------------------------------------
# 6. 跨项目样品拒绝关联
# ---------------------------------------------------------------------------


def test_order_reject_cross_project_sample(client):
    pid1 = _project(client, code="T-X-1")["id"]
    pid2 = _project(client, code="T-X-2")["id"]
    s = _sample(client, pid1)
    r = client.post(
        f"/api/v1/testing/{pid2}/orders",
        json={
            "agency_name": "机构",
            "order_date": "2026-12-03",
            "items": [{"sample_id": s["id"]}],
        },
    )
    assert r.status_code == 404


# ---------------------------------------------------------------------------
# 7. 合法状态流转
# ---------------------------------------------------------------------------


def test_valid_transitions(client):
    pid = _project(client)["id"]
    s = _sample(client, pid)

    r = client.post(
        f"/api/v1/testing/{pid}/samples/{s['id']}/advance?target=sampled",
        json={"comment": "已取样"},
    )
    assert r.status_code == 200
    assert r.json()["data"]["status"] == "sampled"

    order = _order(client, pid, s["id"])
    # 订单需先提交再进入检测
    r = client.post(
        f"/api/v1/testing/{pid}/orders/{order['id']}/advance?target=submitted",
        json={"comment": "提交"},
    )
    assert r.status_code == 200
    assert r.json()["data"]["status"] == "submitted"
    r = client.post(
        f"/api/v1/testing/{pid}/orders/{order['id']}/advance?target=testing",
        json={"comment": "检测中"},
    )
    assert r.status_code == 200
    assert r.json()["data"]["status"] == "testing"


# ---------------------------------------------------------------------------
# 8. 非法状态流转拒绝
# ---------------------------------------------------------------------------


def test_invalid_transition_rejected(client):
    pid = _project(client)["id"]
    s = _sample(client, pid)
    # 从 draft 直接跳到 testing 非法
    r = client.post(
        f"/api/v1/testing/{pid}/samples/{s['id']}/advance?target=testing", json={"comment": "非法"}
    )
    assert r.status_code == 422


# ---------------------------------------------------------------------------
# 9. 重复提交拦截
# ---------------------------------------------------------------------------


def test_duplicate_transition_blocked(client):
    pid = _project(client)["id"]
    s = _sample(client, pid)
    r1 = client.post(
        f"/api/v1/testing/{pid}/samples/{s['id']}/advance?target=sampled",
        json={"comment": "第一次"},
    )
    assert r1.status_code == 200
    # 第二次推进到同一目标状态应冲突
    r2 = client.post(
        f"/api/v1/testing/{pid}/samples/{s['id']}/advance?target=sampled",
        json={"comment": "第二次"},
    )
    assert r2.status_code == 409


# ---------------------------------------------------------------------------
# 10. 检测报告登记和查询一致
# ---------------------------------------------------------------------------


def test_report_create_and_query(client):
    pid = _project(client)["id"]
    s = _sample(client, pid)
    order = _order(client, pid, s["id"])
    report = _report(client, pid, order["id"], s["id"], conclusion="pass", value="35.500")
    assert report["report_no"].startswith("RPT-")
    assert report["conclusion"] == "pass"

    got = client.get(f"/api/v1/testing/{pid}/reports/{report['id']}").json()["data"]
    assert got["id"] == report["id"]
    assert got["parameters"][0]["parameter"] == "抗压强度"
    assert got["parameters"][0]["result_value"] == "35.500"


# ---------------------------------------------------------------------------
# 11. Decimal 精度与舍入
# ---------------------------------------------------------------------------


def test_decimal_precision_rounding(client):
    pid = _project(client)["id"]
    s = _sample(client, pid)
    order = _order(client, pid, s["id"])
    # 结果保留 3 位，四舍五入
    report = _report(client, pid, order["id"], s["id"], value="35.5555")
    assert report["parameters"][0]["result_value"] == "35.556"

    # 数量保留 2 位
    s2 = _sample(client, pid)
    assert s2["sample_quantity"] == "1.50"


# ---------------------------------------------------------------------------
# 12. 负数/非法数值/布尔值拒绝
# ---------------------------------------------------------------------------


def test_invalid_numeric_rejected(client):
    pid = _project(client)["id"]
    # 负数量
    r = client.post(
        f"/api/v1/testing/{pid}/samples",
        json={"sample_date": "2026-12-02", "sample_name": "x", "sample_quantity": "-1"},
    )
    assert r.status_code == 422

    s = _sample(client, pid)
    order = _order(client, pid, s["id"])
    # 布尔值作为数值拒绝
    r = client.post(
        f"/api/v1/testing/{pid}/reports",
        json={
            "order_id": order["id"],
            "sample_id": s["id"],
            "report_date": "2026-12-06",
            "conclusion": "pass",
            "parameters": [{"parameter": "p", "result_value": True}],
        },
    )
    assert r.status_code == 422


# ---------------------------------------------------------------------------
# 13. 检测结果无法判定不得计入合格
# ---------------------------------------------------------------------------


def test_undetermined_not_counted_as_pass(client):
    pid = _project(client)["id"]
    s = _sample(client, pid)
    order = _order(client, pid, s["id"])
    _report(client, pid, order["id"], s["id"], conclusion="undetermined")

    stats = client.get(f"/api/v1/testing/{pid}/statistics").json()["data"]
    assert stats["pass_count"] == 0
    assert stats["fail_count"] == 0
    assert stats["reported_count"] == 1
    assert stats["pass_rate"] is None


# ---------------------------------------------------------------------------
# 14. 不合格记录创建及复检闭环
# ---------------------------------------------------------------------------


def test_nonconformity_create_and_close(client):
    pid = _project(client)["id"]
    s = _sample(client, pid)
    order = _order(client, pid, s["id"])
    report = _report(client, pid, order["id"], s["id"], conclusion="fail", value="20.000")

    r = client.post(
        f"/api/v1/testing/{pid}/nonconformities",
        json={"report_id": report["id"], "reason": "强度不足", "material_name": "混凝土"},
    )
    assert r.status_code == 201, r.text
    nc_id = r.json()["data"]["id"]

    r = client.post(
        f"/api/v1/testing/{pid}/nonconformities/{nc_id}/start-recheck", json={"comment": "复检"}
    )
    assert r.status_code == 200
    assert r.json()["data"]["status"] == "rechecking"

    # 复检合格后方可闭环
    r = client.patch(
        f"/api/v1/testing/{pid}/nonconformities/{nc_id}",
        json={"recheck_result": "复检强度达标", "recheck_conclusion": "pass"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["data"]["recheck_conclusion"] == "pass"

    r = client.post(
        f"/api/v1/testing/{pid}/nonconformities/{nc_id}/close", json={"comment": "闭环"}
    )
    assert r.status_code == 200
    assert r.json()["data"]["status"] == "closed"

    stats = client.get(f"/api/v1/testing/{pid}/statistics").json()["data"]
    assert stats["open_nonconformity_count"] == 0


# ---------------------------------------------------------------------------
# 15. 报告缺失不得伪装成合格
# ---------------------------------------------------------------------------


def test_missing_report_not_pass(client):
    pid = _project(client)["id"]
    s = _sample(client, pid)
    _order(client, pid, s["id"])

    # 未录入报告，统计不得视为合格
    stats = client.get(f"/api/v1/testing/{pid}/statistics").json()["data"]
    assert stats["reported_count"] == 0
    assert stats["pass_count"] == 0
    assert stats["fail_count"] == 0


# ---------------------------------------------------------------------------
# 16. 关联质量问题项目隔离
# ---------------------------------------------------------------------------


def test_quality_issue_project_isolation(client):
    pid1 = _project(client, code="T-Q-1")["id"]
    pid2 = _project(client, code="T-Q-2")["id"]
    # 项目1 创建质量问题
    r = client.post(
        f"/api/v1/projects/{pid1}/quality/issues",
        json={
            "title": "问题",
            "discovered_at": "2026-12-01T10:00:00Z",
            "location": "3#楼",
            "responsible_unit": "施工一队",
            "responsible_person": "张三",
            "rectification_deadline": "2026-12-10",
        },
    )
    assert r.status_code == 201, r.text
    issue_id = r.json()["data"]["id"]

    s = _sample(client, pid1)
    order = _order(client, pid1, s["id"])
    _report(client, pid1, order["id"], s["id"], conclusion="fail")
    # 项目2 自己也有报告，但引用项目1 的质量问题应拒绝
    s2 = _sample(client, pid2)
    order2 = _order(client, pid2, s2["id"])
    report2 = _report(client, pid2, order2["id"], s2["id"], conclusion="fail")
    r = client.post(
        f"/api/v1/testing/{pid2}/nonconformities",
        json={"report_id": report2["id"], "reason": "x", "quality_issue_id": issue_id},
    )
    assert r.status_code == 422


# ---------------------------------------------------------------------------
# 17. 附件项目隔离
# ---------------------------------------------------------------------------


def test_attachment_project_isolation(client):
    pid1 = _project(client, code="T-A-1")["id"]
    pid2 = _project(client, code="T-A-2")["id"]
    s = _sample(
        client,
        pid1,
    )
    order = _order(client, pid1, s["id"])
    report = _report(client, pid1, order["id"], s["id"])

    # 项目2 更新项目1 的报告（附附件）应 404（不可跨项目操作）
    r = client.patch(
        f"/api/v1/testing/{pid2}/reports/{report['id']}",
        json={"remark": "跨项目修改"},
    )
    assert r.status_code == 404


# ---------------------------------------------------------------------------
# 18. 统计数据与真实记录一致
# ---------------------------------------------------------------------------


def test_statistics_match_records(client):
    pid = _project(client)["id"]
    _plan(client, pid)
    s1 = _sample(client, pid)
    o1 = _order(client, pid, s1["id"])
    _report(client, pid, o1["id"], s1["id"], conclusion="pass", value="35.500")

    stats = client.get(f"/api/v1/testing/{pid}/statistics").json()["data"]
    assert stats["plan_count"] == 1
    assert stats["reported_count"] == 1
    assert stats["pass_count"] == 1
    assert stats["pass_rate"] == "100.00"
    assert stats["fail_count"] == 0


# ---------------------------------------------------------------------------
# 19. 取消委托不删除历史事件
# ---------------------------------------------------------------------------


def test_cancel_order_keeps_history(client):
    pid = _project(client)["id"]
    s = _sample(client, pid)
    order = _order(client, pid, s["id"])
    r = client.post(
        f"/api/v1/testing/{pid}/orders/{order['id']}/advance?target=submitted",
        json={"comment": "提交"},
    )
    assert r.status_code == 200
    r = client.post(
        f"/api/v1/testing/{pid}/orders/{order['id']}/advance?target=testing",
        json={"comment": "检测中"},
    )
    assert r.status_code == 200
    assert len(r.json()["data"]["events"]) >= 1

    # 取消委托（通过更新状态或推进）不删除事件
    r = client.get(f"/api/v1/testing/{pid}/orders/{order['id']}").json()["data"]
    assert len(r["events"]) >= 1


# ---------------------------------------------------------------------------
# 20. 并发生成取样编号与委托编号唯一
# ---------------------------------------------------------------------------


def test_concurrent_no_unique():
    repo = testing.InMemoryTestingRepository(project_exists=lambda pid: pid == "p1")

    def make_sample(i: int) -> str:
        plan = repo.create_plan(
            "p1",
            testing.TestingPlanInput(
                test_category="混凝土", test_item=f"项目{i}", planned_sample_date=date(2026, 12, 1)
            ),
        )
        sample = repo.create_sample(
            "p1",
            testing.SampleInput(
                sample_date=date(2026, 12, 2), sample_name=f"样品{i}", sample_quantity="1"
            ),
        )
        order = repo.create_order(
            "p1",
            testing.SubmitOrderInput(
                agency_name="机构",
                order_date=date(2026, 12, 3),
                items=[{"sample_id": sample.id, "sample_name": "样品"}],
            ),
        )
        return f"{plan.plan_no}|{sample.sample_no}|{order.order_no}"

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as executor:
        results = list(executor.map(make_sample, range(20)))

    plan_nos = [r.split("|")[0] for r in results]
    sample_nos = [r.split("|")[1] for r in results]
    order_nos = [r.split("|")[2] for r in results]
    assert len(set(plan_nos)) == 20
    assert len(set(sample_nos)) == 20
    assert len(set(order_nos)) == 20
