"""P1-TESTING-001 FIX-01：编号唯一性与检测报告完整性修复专项测试。

FIX-01A 编号唯一性（plan_no/sample_no/order_no/report_no 项目内唯一）。
FIX-01B 检测报告复核状态保护（普通创建/编辑不得修改 review_status）。
FIX-01C 检测报告判定一致性（整体判定必须与参数判定一致）。

全部使用真实 FastAPI TestClient + InMemory Repository，不做 Mock 业务替代。
"""

from __future__ import annotations

import concurrent.futures

_project_counter = 0


def _project(client, code: str | None = None) -> dict:
    global _project_counter
    _project_counter += 1
    project_code = code or f"F1-{_project_counter:04d}"
    r = client.post("/api/v1/projects", json={"code": project_code, "name": f"项目 {project_code}"})
    assert r.status_code == 201, r.text
    return r.json()["data"]


def _plan(client, pid: str, plan_no: str | None = None) -> dict:
    payload: dict = {
        "test_category": "混凝土",
        "test_item": "抗压强度",
        "planned_sample_date": "2026-12-01",
    }
    if plan_no is not None:
        payload["plan_no"] = plan_no
    r = client.post(f"/api/v1/testing/{pid}/plans", json=payload)
    assert r.status_code == 201, r.text
    return r.json()["data"]


def _sample(client, pid: str, sample_no: str | None = None) -> dict:
    payload: dict = {
        "sample_date": "2026-12-02",
        "sample_name": "混凝土试块",
        "sample_quantity": "1.5",
        "unit": "组",
    }
    if sample_no is not None:
        payload["sample_no"] = sample_no
    r = client.post(f"/api/v1/testing/{pid}/samples", json=payload)
    assert r.status_code == 201, r.text
    return r.json()["data"]


def _order(client, pid: str, sample_id: str, order_no: str | None = None) -> dict:
    payload: dict = {
        "agency_name": "检测机构A",
        "agency_qualification": "用户提供",
        "order_date": "2026-12-03",
        "items": [{"sample_id": sample_id, "sample_name": "混凝土试块"}],
    }
    if order_no is not None:
        payload["order_no"] = order_no
    r = client.post(f"/api/v1/testing/{pid}/orders", json=payload)
    assert r.status_code == 201, r.text
    return r.json()["data"]


def _report(
    client,
    pid: str,
    order_id: str,
    sample_id: str,
    *,
    report_no: str | None = None,
    conclusion: str = "pass",
    parameters: list | None = None,
) -> dict:
    payload: dict = {
        "order_id": order_id,
        "sample_id": sample_id,
        "report_date": "2026-12-06",
        "conclusion": conclusion,
        "parameters": parameters
        if parameters is not None
        else [
            {
                "parameter": "抗压强度",
                "result_value": "35.500",
                "unit": "MPa",
                "conclusion": conclusion,
            }
        ],
    }
    if report_no is not None:
        payload["report_no"] = report_no
    r = client.post(f"/api/v1/testing/{pid}/reports", json=payload)
    assert r.status_code == 201, r.text
    return r.json()["data"]


# ---------------------------------------------------------------------------
# FIX-01A：编号唯一性
# ---------------------------------------------------------------------------


def test_manual_duplicate_plan_no_conflict(client):
    pid = _project(client)["id"]
    _plan(client, pid, plan_no="PLAN-1000")
    r = client.post(
        f"/api/v1/testing/{pid}/plans",
        json={"test_category": "混凝土", "test_item": "抗压强度", "plan_no": "plan-1000"},
    )
    assert r.status_code == 409, r.text


def test_manual_duplicate_sample_no_conflict(client):
    pid = _project(client)["id"]
    _sample(client, pid, sample_no="SMP-1000")
    r = client.post(
        f"/api/v1/testing/{pid}/samples",
        json={"sample_date": "2026-12-02", "sample_name": "试块", "sample_no": "smp-1000"},
    )
    assert r.status_code == 409, r.text


def test_manual_duplicate_order_no_conflict(client):
    pid = _project(client)["id"]
    s = _sample(client, pid)
    _order(client, pid, s["id"], order_no="ORD-1000")
    r = client.post(
        f"/api/v1/testing/{pid}/orders",
        json={
            "agency_name": "机构B",
            "order_date": "2026-12-03",
            "items": [{"sample_id": s["id"], "sample_name": "试块"}],
            "order_no": "ord-1000",
        },
    )
    assert r.status_code == 409, r.text


def test_manual_duplicate_report_no_conflict(client):
    pid = _project(client)["id"]
    s = _sample(client, pid)
    o = _order(client, pid, s["id"])
    _report(client, pid, o["id"], s["id"], report_no="RPT-1000")
    r = client.post(
        f"/api/v1/testing/{pid}/reports",
        json={
            "order_id": o["id"],
            "sample_id": s["id"],
            "report_date": "2026-12-06",
            "conclusion": "pass",
            "parameters": [
                {"parameter": "抗压强度", "result_value": "35.500", "conclusion": "pass"}
            ],
            "report_no": "rpt-1000",
        },
    )
    assert r.status_code == 409, r.text


def test_patch_plan_to_duplicate_no_conflict(client):
    pid = _project(client)["id"]
    p1 = _plan(client, pid, plan_no="PLAN-1000")
    _plan(client, pid, plan_no="PLAN-2000")
    r = client.patch(f"/api/v1/testing/{pid}/plans/{p1['id']}", json={"plan_no": "PLAN-2000"})
    assert r.status_code == 409, r.text


def test_patch_report_to_duplicate_no_conflict(client):
    pid = _project(client)["id"]
    s = _sample(client, pid)
    o = _order(client, pid, s["id"])
    r1 = _report(client, pid, o["id"], s["id"], report_no="RPT-1000")
    _report(client, pid, o["id"], s["id"], report_no="RPT-2000")
    r = client.patch(f"/api/v1/testing/{pid}/reports/{r1['id']}", json={"report_no": "RPT-2000"})
    assert r.status_code == 409, r.text


def test_same_no_allowed_across_projects(client):
    pid1 = _project(client)["id"]
    pid2 = _project(client)["id"]
    _plan(client, pid1, plan_no="PLAN-1000")
    p2 = _plan(client, pid2, plan_no="PLAN-1000")
    assert p2["plan_no"] == "PLAN-1000"
    s1 = _sample(client, pid1, sample_no="SMP-1000")
    s2 = _sample(client, pid2, sample_no="SMP-1000")
    assert s1["sample_no"] == s2["sample_no"] == "SMP-1000"
    o1 = _order(client, pid1, s1["id"], order_no="ORD-1000")
    o2 = _order(client, pid2, s2["id"], order_no="ORD-1000")
    assert o1["order_no"] == o2["order_no"] == "ORD-1000"


def test_concurrent_manual_duplicate_only_one_succeeds(client):
    pid = _project(client)["id"]

    def create(i):
        return client.post(
            f"/api/v1/testing/{pid}/plans",
            json={"test_category": "混凝土", "test_item": "抗压强度", "plan_no": "PLAN-DUP"},
        )

    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        statuses = [r.status_code for r in pool.map(create, range(8))]
    assert statuses.count(201) == 1, statuses
    assert statuses.count(409) == 7, statuses


def test_conflict_leaves_records_and_events_unchanged(client):
    pid = _project(client)["id"]
    s = _sample(client, pid)
    o = _order(client, pid, s["id"])
    r1 = _report(client, pid, o["id"], s["id"], report_no="RPT-1000")
    _report(client, pid, o["id"], s["id"], report_no="RPT-2000")
    before = client.get(f"/api/v1/testing/{pid}/reports/{r1['id']}").json()["data"]
    events_before = len(before["events"])

    # 冲突的 PATCH 应拒绝，记录与事件完全不变
    resp = client.patch(f"/api/v1/testing/{pid}/reports/{r1['id']}", json={"report_no": "RPT-2000"})
    assert resp.status_code == 409, resp.text
    after = client.get(f"/api/v1/testing/{pid}/reports/{r1['id']}").json()["data"]
    assert after["report_no"] == "RPT-1000"
    assert len(after["events"]) == events_before


def test_auto_generated_no_unique_concurrent(client):
    pid = _project(client)["id"]

    def create_plan(i):
        return client.post(
            f"/api/v1/testing/{pid}/plans",
            json={"test_category": "混凝土", "test_item": "抗压强度"},
        ).json()["data"]["plan_no"]

    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        plan_nos = list(pool.map(create_plan, range(20)))
    assert len(set(plan_nos)) == 20, plan_nos


# ---------------------------------------------------------------------------
# FIX-01B：检测报告复核状态保护
# ---------------------------------------------------------------------------


def test_create_report_with_reviewed_rejected(client):
    pid = _project(client)["id"]
    s = _sample(client, pid)
    o = _order(client, pid, s["id"])
    r = client.post(
        f"/api/v1/testing/{pid}/reports",
        json={
            "order_id": o["id"],
            "sample_id": s["id"],
            "report_date": "2026-12-06",
            "conclusion": "pass",
            "parameters": [
                {"parameter": "抗压强度", "result_value": "35.500", "conclusion": "pass"}
            ],
            "review_status": "reviewed",
        },
    )
    assert r.status_code == 422, r.text


def test_create_report_defaults_pending(client):
    pid = _project(client)["id"]
    s = _sample(client, pid)
    o = _order(client, pid, s["id"])
    r = _report(client, pid, o["id"], s["id"])
    assert r["review_status"] == "pending"


def test_patch_report_with_reviewed_rejected(client):
    pid = _project(client)["id"]
    s = _sample(client, pid)
    o = _order(client, pid, s["id"])
    r1 = _report(client, pid, o["id"], s["id"])
    r = client.patch(
        f"/api/v1/testing/{pid}/reports/{r1['id']}", json={"review_status": "reviewed"}
    )
    assert r.status_code == 422, r.text


def test_patch_other_fields_does_not_change_review(client):
    pid = _project(client)["id"]
    s = _sample(client, pid)
    o = _order(client, pid, s["id"])
    r1 = _report(client, pid, o["id"], s["id"])
    r = client.patch(f"/api/v1/testing/{pid}/reports/{r1['id']}", json={"remark": "补充说明"})
    assert r.status_code == 200, r.text
    assert r.json()["data"]["review_status"] == "pending"


def test_reviewed_report_patch_rejected(client):
    pid = _project(client)["id"]
    s = _sample(client, pid)
    o = _order(client, pid, s["id"])
    r1 = _report(client, pid, o["id"], s["id"])
    # 直接通过真实 Repository 将报告标记为已复核（构造已复核状态，模拟受保护记录）
    repo = client.app.state.testing_repository
    repo_report = repo._require(repo._reports, pid, r1["id"], "检测报告")
    repo_report.review_status = "reviewed"
    resp = client.patch(f"/api/v1/testing/{pid}/reports/{r1['id']}", json={"remark": "修改"})
    assert resp.status_code == 422, resp.text


def test_invalid_request_leaves_report_and_events_unchanged(client):
    pid = _project(client)["id"]
    s = _sample(client, pid)
    o = _order(client, pid, s["id"])
    r1 = _report(client, pid, o["id"], s["id"])
    before = client.get(f"/api/v1/testing/{pid}/reports/{r1['id']}").json()["data"]
    events_before = len(before["events"])
    resp = client.patch(
        f"/api/v1/testing/{pid}/reports/{r1['id']}", json={"review_status": "reviewed"}
    )
    assert resp.status_code == 422, resp.text
    after = client.get(f"/api/v1/testing/{pid}/reports/{r1['id']}").json()["data"]
    assert after["review_status"] == "pending"
    assert len(after["events"]) == events_before


# ---------------------------------------------------------------------------
# FIX-01C：检测报告判定一致性
# ---------------------------------------------------------------------------


def test_all_params_pass_with_values_overall_pass_ok(client):
    pid = _project(client)["id"]
    s = _sample(client, pid)
    o = _order(client, pid, s["id"])
    r = _report(
        client,
        pid,
        o["id"],
        s["id"],
        conclusion="pass",
        parameters=[
            {
                "parameter": "抗压强度",
                "result_value": "35.500",
                "unit": "MPa",
                "conclusion": "pass",
            },
            {"parameter": "坍落度", "result_value": "180.000", "unit": "mm", "conclusion": "pass"},
        ],
    )
    assert r["conclusion"] == "pass"


def test_param_fail_but_overall_pass_rejected(client):
    pid = _project(client)["id"]
    s = _sample(client, pid)
    o = _order(client, pid, s["id"])
    r = client.post(
        f"/api/v1/testing/{pid}/reports",
        json={
            "order_id": o["id"],
            "sample_id": s["id"],
            "report_date": "2026-12-06",
            "conclusion": "pass",
            "parameters": [
                {
                    "parameter": "抗压强度",
                    "result_value": "20.000",
                    "unit": "MPa",
                    "conclusion": "fail",
                }
            ],
        },
    )
    assert r.status_code == 422, r.text


def test_param_undetermined_but_overall_pass_rejected(client):
    pid = _project(client)["id"]
    s = _sample(client, pid)
    o = _order(client, pid, s["id"])
    r = client.post(
        f"/api/v1/testing/{pid}/reports",
        json={
            "order_id": o["id"],
            "sample_id": s["id"],
            "report_date": "2026-12-06",
            "conclusion": "pass",
            "parameters": [
                {
                    "parameter": "抗压强度",
                    "result_value": "35.500",
                    "unit": "MPa",
                    "conclusion": "undetermined",
                }
            ],
        },
    )
    assert r.status_code == 422, r.text


def test_param_missing_value_but_overall_pass_rejected(client):
    pid = _project(client)["id"]
    s = _sample(client, pid)
    o = _order(client, pid, s["id"])
    r = client.post(
        f"/api/v1/testing/{pid}/reports",
        json={
            "order_id": o["id"],
            "sample_id": s["id"],
            "report_date": "2026-12-06",
            "conclusion": "pass",
            "parameters": [{"parameter": "抗压强度", "conclusion": "pass"}],
        },
    )
    assert r.status_code == 422, r.text


def test_empty_params_but_overall_pass_rejected(client):
    pid = _project(client)["id"]
    s = _sample(client, pid)
    o = _order(client, pid, s["id"])
    r = client.post(
        f"/api/v1/testing/{pid}/reports",
        json={
            "order_id": o["id"],
            "sample_id": s["id"],
            "report_date": "2026-12-06",
            "conclusion": "pass",
            "parameters": [],
        },
    )
    assert r.status_code == 422, r.text


def test_param_fail_overall_fail_ok(client):
    pid = _project(client)["id"]
    s = _sample(client, pid)
    o = _order(client, pid, s["id"])
    r = _report(
        client,
        pid,
        o["id"],
        s["id"],
        conclusion="fail",
        parameters=[
            {"parameter": "抗压强度", "result_value": "20.000", "unit": "MPa", "conclusion": "fail"}
        ],
    )
    assert r["conclusion"] == "fail"


def test_patch_param_to_fail_but_overall_pass_rejected(client):
    pid = _project(client)["id"]
    s = _sample(client, pid)
    o = _order(client, pid, s["id"])
    r1 = _report(client, pid, o["id"], s["id"], conclusion="pass")
    resp = client.patch(
        f"/api/v1/testing/{pid}/reports/{r1['id']}",
        json={
            "parameters": [
                {
                    "parameter": "抗压强度",
                    "result_value": "20.000",
                    "unit": "MPa",
                    "conclusion": "fail",
                }
            ]
        },
    )
    assert resp.status_code == 422, resp.text


def test_patch_param_to_undetermined_but_overall_pass_rejected(client):
    pid = _project(client)["id"]
    s = _sample(client, pid)
    o = _order(client, pid, s["id"])
    r1 = _report(client, pid, o["id"], s["id"], conclusion="pass")
    resp = client.patch(
        f"/api/v1/testing/{pid}/reports/{r1['id']}",
        json={
            "parameters": [
                {
                    "parameter": "抗压强度",
                    "result_value": "35.500",
                    "unit": "MPa",
                    "conclusion": "undetermined",
                }
            ]
        },
    )
    assert resp.status_code == 422, resp.text


def test_invalid_patch_leaves_report_unchanged(client):
    pid = _project(client)["id"]
    s = _sample(client, pid)
    o = _order(client, pid, s["id"])
    r1 = _report(
        client,
        pid,
        o["id"],
        s["id"],
        conclusion="pass",
        parameters=[
            {"parameter": "抗压强度", "result_value": "35.500", "unit": "MPa", "conclusion": "pass"}
        ],
    )
    before = client.get(f"/api/v1/testing/{pid}/reports/{r1['id']}").json()["data"]
    events_before = len(before["events"])
    resp = client.patch(
        f"/api/v1/testing/{pid}/reports/{r1['id']}",
        json={
            "parameters": [
                {
                    "parameter": "抗压强度",
                    "result_value": "20.000",
                    "unit": "MPa",
                    "conclusion": "fail",
                }
            ]
        },
    )
    assert resp.status_code == 422, resp.text
    after = client.get(f"/api/v1/testing/{pid}/reports/{r1['id']}").json()["data"]
    assert after["parameters"][0]["result_value"] == "35.500"
    assert after["parameters"][0]["conclusion"] == "pass"
    assert len(after["events"]) == events_before


# ---------------------------------------------------------------------------
# FIX-01A-R1：强制检测失败结论一致性
# ---------------------------------------------------------------------------


def test_param_fail_but_overall_undetermined_rejected(client):
    pid = _project(client)["id"]
    s = _sample(client, pid)
    o = _order(client, pid, s["id"])
    r = client.post(
        f"/api/v1/testing/{pid}/reports",
        json={
            "order_id": o["id"],
            "sample_id": s["id"],
            "report_date": "2026-12-06",
            "conclusion": "undetermined",
            "parameters": [
                {
                    "parameter": "抗压强度",
                    "result_value": "20.000",
                    "unit": "MPa",
                    "conclusion": "fail",
                }
            ],
        },
    )
    assert r.status_code == 422, r.text


def test_param_fail_but_overall_fail_ok(client):
    pid = _project(client)["id"]
    s = _sample(client, pid)
    o = _order(client, pid, s["id"])
    r = _report(
        client,
        pid,
        o["id"],
        s["id"],
        conclusion="fail",
        parameters=[
            {"parameter": "抗压强度", "result_value": "20.000", "unit": "MPa", "conclusion": "fail"}
        ],
    )
    assert r["conclusion"] == "fail"


def test_patch_param_to_fail_but_overall_undetermined_rejected(client):
    pid = _project(client)["id"]
    s = _sample(client, pid)
    o = _order(client, pid, s["id"])
    r1 = _report(client, pid, o["id"], s["id"], conclusion="undetermined")
    before = client.get(f"/api/v1/testing/{pid}/reports/{r1['id']}").json()["data"]
    events_before = len(before["events"])
    resp = client.patch(
        f"/api/v1/testing/{pid}/reports/{r1['id']}",
        json={
            "parameters": [
                {
                    "parameter": "抗压强度",
                    "result_value": "20.000",
                    "unit": "MPa",
                    "conclusion": "fail",
                }
            ]
        },
    )
    assert resp.status_code == 422, resp.text
    after = client.get(f"/api/v1/testing/{pid}/reports/{r1['id']}").json()["data"]
    assert after["parameters"][0]["conclusion"] == "undetermined"
    assert len(after["events"]) == events_before


def test_patch_param_to_fail_and_overall_fail_ok(client):
    pid = _project(client)["id"]
    s = _sample(client, pid)
    o = _order(client, pid, s["id"])
    r1 = _report(client, pid, o["id"], s["id"], conclusion="undetermined")
    resp = client.patch(
        f"/api/v1/testing/{pid}/reports/{r1['id']}",
        json={
            "conclusion": "fail",
            "parameters": [
                {
                    "parameter": "抗压强度",
                    "result_value": "20.000",
                    "unit": "MPa",
                    "conclusion": "fail",
                }
            ],
        },
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["data"]["conclusion"] == "fail"


def test_any_param_fail_requires_overall_fail_rejected(client):
    pid = _project(client)["id"]
    s = _sample(client, pid)
    o = _order(client, pid, s["id"])
    r = client.post(
        f"/api/v1/testing/{pid}/reports",
        json={
            "order_id": o["id"],
            "sample_id": s["id"],
            "report_date": "2026-12-06",
            "conclusion": "undetermined",
            "parameters": [
                {
                    "parameter": "抗压强度",
                    "result_value": "35.500",
                    "unit": "MPa",
                    "conclusion": "pass",
                },
                {
                    "parameter": "坍落度",
                    "result_value": "180.000",
                    "unit": "mm",
                    "conclusion": "fail",
                },
            ],
        },
    )
    assert r.status_code == 422, r.text
