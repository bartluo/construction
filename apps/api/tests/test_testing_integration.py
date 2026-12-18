"""P1-INTEGRATION-001 联动闭环专项测试。

覆盖：检测报告 → 不合格处理 → 关联质量问题 → 复检 → 闭环 的业务联动边界。
使用真实 FastAPI TestClient 与 InMemory Repository，不使用纯 Mock。
"""

from __future__ import annotations

_project_counter = 0


def _project(client, code: str | None = None) -> dict:
    global _project_counter
    _project_counter += 1
    project_code = code or f"I-{_project_counter:04d}"
    r = client.post("/api/v1/projects", json={"code": project_code, "name": f"项目 {project_code}"})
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


def _order(client, pid: str, sample_id: str) -> dict:
    r = client.post(
        f"/api/v1/testing/{pid}/orders",
        json={
            "agency_name": "检测机构A",
            "agency_qualification": "用户提供",
            "order_date": "2026-12-03",
            "items": [{"sample_id": sample_id, "sample_name": "混凝土试块"}],
        },
    )
    assert r.status_code == 201, r.text
    return r.json()["data"]


def _report(client, pid: str, order_id: str, sample_id: str, conclusion: str = "fail") -> dict:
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
                    "result_value": "20.000",
                    "unit": "MPa",
                    "conclusion": conclusion,
                }
            ],
        },
    )
    assert r.status_code == 201, r.text
    return r.json()["data"]


def _fail_report(client, pid: str) -> dict:
    s = _sample(client, pid)
    order = _order(client, pid, s["id"])
    return _report(client, pid, order["id"], s["id"], conclusion="fail")


def _issue(client, pid: str, title: str = "质量问题") -> dict:
    r = client.post(
        f"/api/v1/projects/{pid}/quality/issues",
        json={
            "title": title,
            "discovered_at": "2026-12-01T10:00:00Z",
            "location": "3#楼",
            "responsible_unit": "施工一队",
            "responsible_person": "张三",
            "rectification_deadline": "2026-12-10",
        },
    )
    assert r.status_code == 201, r.text
    return r.json()["data"]


def _nc(client, pid: str, report_id: str, issue_id: str | None = None) -> dict:
    payload: dict = {"report_id": report_id, "reason": "强度不足", "material_name": "混凝土"}
    if issue_id:
        payload["quality_issue_id"] = issue_id
    r = client.post(f"/api/v1/testing/{pid}/nonconformities", json=payload)
    assert r.status_code == 201, r.text
    return r.json()["data"]


# ---------------------------------------------------------------------------
# 1. 同项目检测报告创建不合格处理成功
# ---------------------------------------------------------------------------


def test_create_nonconformity_same_project(client):
    pid = _project(client)["id"]
    report = _fail_report(client, pid)
    nc = _nc(client, pid, report["id"])
    assert nc["status"] == "open"
    assert nc["report_id"] == report["id"]
    assert nc["events"][0]["action"] == "open"


# ---------------------------------------------------------------------------
# 2. 同项目质量问题关联成功（展示编号、标题、状态）
# ---------------------------------------------------------------------------


def test_link_quality_issue_same_project(client):
    pid = _project(client)["id"]
    report = _fail_report(client, pid)
    issue = _issue(client, pid, title="混凝土强度不足")
    nc = _nc(client, pid, report["id"], issue["id"])
    assert nc["quality_issue_id"] == issue["id"]
    brief = nc["quality_issue"]
    assert brief is not None
    assert brief["id"] == issue["id"]
    assert brief["code"] == issue["code"]
    assert brief["title"] == "混凝土强度不足"
    assert brief["status"] == issue["status"]


# ---------------------------------------------------------------------------
# 3. 不存在的质量问题关联失败
# ---------------------------------------------------------------------------


def test_link_nonexistent_quality_issue_rejected(client):
    pid = _project(client)["id"]
    report = _fail_report(client, pid)
    r = client.post(
        f"/api/v1/testing/{pid}/nonconformities",
        json={"report_id": report["id"], "reason": "x", "quality_issue_id": "iss-does-not-exist"},
    )
    assert r.status_code == 422


# ---------------------------------------------------------------------------
# 4. 跨项目质量问题关联失败
# ---------------------------------------------------------------------------


def test_link_cross_project_quality_issue_rejected(client):
    pid1 = _project(client, code="I-CROSS-1")["id"]
    pid2 = _project(client, code="I-CROSS-2")["id"]
    issue = _issue(client, pid1)
    report = _fail_report(client, pid2)
    r = client.post(
        f"/api/v1/testing/{pid2}/nonconformities",
        json={"report_id": report["id"], "reason": "x", "quality_issue_id": issue["id"]},
    )
    assert r.status_code == 422


# ---------------------------------------------------------------------------
# 5. 检测报告与质量问题项目不一致时拒绝（跨项目）
# ---------------------------------------------------------------------------


def test_report_quality_project_mismatch_rejected(client):
    pid1 = _project(client, code="I-MIS-1")["id"]
    pid2 = _project(client, code="I-MIS-2")["id"]
    issue = _issue(client, pid1)
    report = _fail_report(client, pid2)
    r = client.post(
        f"/api/v1/testing/{pid2}/nonconformities",
        json={"report_id": report["id"], "reason": "x", "quality_issue_id": issue["id"]},
    )
    assert r.status_code == 422


# ---------------------------------------------------------------------------
# 6. 不合格记录创建失败时不留下部分数据
# ---------------------------------------------------------------------------


def test_create_failure_leaves_no_partial_data(client):
    pid = _project(client)["id"]
    report = _fail_report(client, pid)
    # 引用不存在质量问题 → 校验失败
    r = client.post(
        f"/api/v1/testing/{pid}/nonconformities",
        json={"report_id": report["id"], "reason": "x", "quality_issue_id": "iss-missing"},
    )
    assert r.status_code == 422
    # 列表为空，未留下半成品
    listed = client.get(f"/api/v1/testing/{pid}/nonconformities").json()["data"]["items"]
    assert listed == []


# ---------------------------------------------------------------------------
# 7. 正常启动复检成功
# ---------------------------------------------------------------------------


def test_start_recheck_success(client):
    pid = _project(client)["id"]
    report = _fail_report(client, pid)
    nc = _nc(client, pid, report["id"])
    r = client.post(
        f"/api/v1/testing/{pid}/nonconformities/{nc['id']}/start-recheck", json={"comment": "复检"}
    )
    assert r.status_code == 200, r.text
    assert r.json()["data"]["status"] == "rechecking"
    assert r.json()["data"]["events"][-1]["action"] == "start_recheck"


# ---------------------------------------------------------------------------
# 8. 未启动复检时不允许执行复检关闭
# ---------------------------------------------------------------------------


def test_close_without_recheck_rejected(client):
    pid = _project(client)["id"]
    report = _fail_report(client, pid)
    nc = _nc(client, pid, report["id"])
    r = client.post(
        f"/api/v1/testing/{pid}/nonconformities/{nc['id']}/close", json={"comment": "x"}
    )
    assert r.status_code == 422
    # 记录保持 open
    got = client.get(f"/api/v1/testing/{pid}/nonconformities/{nc['id']}").json()["data"]
    assert got["status"] == "open"


# ---------------------------------------------------------------------------
# 9. 复检未通过时不允许关闭
# ---------------------------------------------------------------------------


def test_close_with_failed_recheck_rejected(client):
    pid = _project(client)["id"]
    report = _fail_report(client, pid)
    nc = _nc(client, pid, report["id"])
    client.post(
        f"/api/v1/testing/{pid}/nonconformities/{nc['id']}/start-recheck", json={"comment": "复检"}
    )
    r = client.patch(
        f"/api/v1/testing/{pid}/nonconformities/{nc['id']}",
        json={"recheck_result": "复检仍不达标", "recheck_conclusion": "fail"},
    )
    assert r.status_code == 200, r.text
    r = client.post(
        f"/api/v1/testing/{pid}/nonconformities/{nc['id']}/close", json={"comment": "x"}
    )
    assert r.status_code == 422
    got = client.get(f"/api/v1/testing/{pid}/nonconformities/{nc['id']}").json()["data"]
    assert got["status"] == "rechecking"


# ---------------------------------------------------------------------------
# 10. 复检通过后可以关闭
# ---------------------------------------------------------------------------


def test_close_after_passed_recheck_success(client):
    pid = _project(client)["id"]
    report = _fail_report(client, pid)
    nc = _nc(client, pid, report["id"])
    client.post(
        f"/api/v1/testing/{pid}/nonconformities/{nc['id']}/start-recheck", json={"comment": "复检"}
    )
    client.patch(
        f"/api/v1/testing/{pid}/nonconformities/{nc['id']}",
        json={"recheck_result": "复检达标", "recheck_conclusion": "pass"},
    )
    r = client.post(
        f"/api/v1/testing/{pid}/nonconformities/{nc['id']}/close", json={"comment": "闭环"}
    )
    assert r.status_code == 200, r.text
    assert r.json()["data"]["status"] == "closed"


# ---------------------------------------------------------------------------
# 11. 关闭检测不合格记录不改变质量问题原状态
# ---------------------------------------------------------------------------


def test_close_nonconformity_does_not_change_issue_status(client):
    pid = _project(client)["id"]
    report = _fail_report(client, pid)
    issue = _issue(client, pid)
    nc = _nc(client, pid, report["id"], issue["id"])
    before = client.get(f"/api/v1/projects/{pid}/quality/issues/{issue['id']}").json()["data"]
    assert before["status"] == issue["status"]

    client.post(
        f"/api/v1/testing/{pid}/nonconformities/{nc['id']}/start-recheck", json={"comment": "复检"}
    )
    client.patch(
        f"/api/v1/testing/{pid}/nonconformities/{nc['id']}",
        json={"recheck_conclusion": "pass"},
    )
    client.post(f"/api/v1/testing/{pid}/nonconformities/{nc['id']}/close", json={"comment": "闭环"})

    after = client.get(f"/api/v1/projects/{pid}/quality/issues/{issue['id']}").json()["data"]
    assert after["status"] == before["status"]


# ---------------------------------------------------------------------------
# 12. 已关闭检测不合格记录不得被普通 PATCH 重新打开
# ---------------------------------------------------------------------------


def test_closed_nonconformity_not_reopened_by_patch(client):
    pid = _project(client)["id"]
    report = _fail_report(client, pid)
    nc = _nc(client, pid, report["id"])
    client.post(
        f"/api/v1/testing/{pid}/nonconformities/{nc['id']}/start-recheck", json={"comment": "复检"}
    )
    client.patch(
        f"/api/v1/testing/{pid}/nonconformities/{nc['id']}",
        json={"recheck_conclusion": "pass"},
    )
    client.post(f"/api/v1/testing/{pid}/nonconformities/{nc['id']}/close", json={"comment": "闭环"})

    r = client.patch(
        f"/api/v1/testing/{pid}/nonconformities/{nc['id']}",
        json={"reason": "试图修改已关闭记录"},
    )
    assert r.status_code == 422
    got = client.get(f"/api/v1/testing/{pid}/nonconformities/{nc['id']}").json()["data"]
    assert got["status"] == "closed"
    assert got["reason"] == "强度不足"


# ---------------------------------------------------------------------------
# 13. 状态事件能够完整追溯
# ---------------------------------------------------------------------------


def test_status_events_traceable(client):
    pid = _project(client)["id"]
    report = _fail_report(client, pid)
    nc = _nc(client, pid, report["id"])
    client.post(
        f"/api/v1/testing/{pid}/nonconformities/{nc['id']}/start-recheck", json={"comment": "复检"}
    )
    client.patch(
        f"/api/v1/testing/{pid}/nonconformities/{nc['id']}",
        json={"recheck_conclusion": "pass"},
    )
    client.post(f"/api/v1/testing/{pid}/nonconformities/{nc['id']}/close", json={"comment": "闭环"})

    got = client.get(f"/api/v1/testing/{pid}/nonconformities/{nc['id']}").json()["data"]
    actions = [e["action"] for e in got["events"]]
    statuses = [e["status"] for e in got["events"]]
    assert actions == ["open", "start_recheck", "close"]
    assert statuses == ["open", "rechecking", "closed"]


# ---------------------------------------------------------------------------
# 14. 项目 A 的数据不得在项目 B 查询结果中出现
# ---------------------------------------------------------------------------


def test_project_data_isolated(client):
    pid1 = _project(client, code="I-ISO-1")["id"]
    pid2 = _project(client, code="I-ISO-2")["id"]
    report1 = _fail_report(client, pid1)
    issue1 = _issue(client, pid1)
    nc1 = _nc(client, pid1, report1["id"], issue1["id"])

    # 项目2 无任何不合格记录
    listed2 = client.get(f"/api/v1/testing/{pid2}/nonconformities").json()["data"]["items"]
    assert all(item["id"] != nc1["id"] for item in listed2)

    # 项目2 读取项目1 的记录应 404
    r = client.get(f"/api/v1/testing/{pid2}/nonconformities/{nc1['id']}")
    assert r.status_code == 404


# ---------------------------------------------------------------------------
# 15. 非法操作失败后原始记录和事件数量保持不变
# ---------------------------------------------------------------------------


def test_failed_operation_preserves_record_and_events(client):
    pid = _project(client)["id"]
    report = _fail_report(client, pid)
    nc = _nc(client, pid, report["id"])
    before = client.get(f"/api/v1/testing/{pid}/nonconformities/{nc['id']}").json()["data"]
    event_count_before = len(before["events"])

    # 未复检即关闭 → 失败
    r = client.post(
        f"/api/v1/testing/{pid}/nonconformities/{nc['id']}/close", json={"comment": "x"}
    )
    assert r.status_code == 422

    after = client.get(f"/api/v1/testing/{pid}/nonconformities/{nc['id']}").json()["data"]
    assert after["status"] == before["status"]
    assert len(after["events"]) == event_count_before
