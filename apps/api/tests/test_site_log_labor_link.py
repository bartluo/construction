"""P1-INTEGRATION-007：施工日志人员投入与劳务公司/班组双向只读联动专项测试。

覆盖：关联校验、归属/项目隔离、解除保留、反向摘要、自由文本不归属、
并发不死锁与摘要一致、不修改考勤/工资/人员档案、真实 create_app() 装配。
"""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.usefixtures("client")

BASE = "/api/v1"
DEADLOCK_TIMEOUT = 20.0
_company_seq = 0


def _headers() -> dict[str, str]:
    return {}


def _make_project(client: TestClient, code: str, name: str) -> str:
    r = client.post(f"{BASE}/projects", json={"code": code, "name": name}, headers=_headers())
    assert r.status_code == 201, r.text
    return r.json()["data"]["id"]


def _make_company(client: TestClient, project_id: str, code: str, name: str) -> str:
    global _company_seq
    _company_seq += 1
    # 合法统一社会信用代码：2 位类别 + 6 位数字 + 10 位字符
    valid_code = f"91{_company_seq:06d}MA01ABCD2{_company_seq % 10}"
    r = client.post(
        f"{BASE}/projects/{project_id}/labor/companies",
        json={"name": name, "credit_code": valid_code},
        headers=_headers(),
    )
    assert r.status_code == 201, r.text
    return r.json()["data"]["id"]


def _make_team(
    client: TestClient,
    project_id: str,
    name: str,
    company_id: str | None = None,
    trade: str = "钢筋",
    planned_count: int = 0,
) -> str:
    r = client.post(
        f"{BASE}/projects/{project_id}/labor/teams",
        json={
            "name": name,
            "company_id": company_id,
            "trade": trade,
            "planned_count": planned_count,
        },
        headers=_headers(),
    )
    assert r.status_code == 201, r.text
    return r.json()["data"]["id"]


def _make_log(client: TestClient, project_id: str, code_suffix: str = "") -> str:
    r = client.post(
        f"{BASE}/site-logs/{project_id}/logs",
        json={
            "log_date": "2026-01-05",
            "weather": "晴",
            "construction_location": f"A区{code_suffix}",
            "construction_team": "钢筋一班",
            "title": f"施工日志{code_suffix}",
            "overview": "正常施工",
            "supervisor_note": "现场记录",
        },
        headers=_headers(),
    )
    assert r.status_code == 201, r.text
    return r.json()["data"]["id"]


def _set_labor(client: TestClient, project_id: str, log_id: str, items: list[dict]) -> object:
    return client.put(
        f"{BASE}/site-logs/{project_id}/logs/{log_id}/labor-records",
        json=items,
        headers=_headers(),
    )


def _labor_item(
    company_id: str | None = None,
    team_id: str | None = None,
    *,
    trade: str = "钢筋",
    attendance: int = 10,
    working: int = 8,
    absence: int = 2,
    work_content: str = "绑扎钢筋",
    remark: str = "现场快照",
    labor_company: str = "",
    team: str = "",
) -> dict:
    return {
        "company_id": company_id,
        "team_id": team_id,
        "labor_company": labor_company,
        "team": team,
        "trade": trade,
        "attendance_count": attendance,
        "working_count": working,
        "absence_count": absence,
        "work_content": work_content,
        "remark": remark,
    }


def _team_detail(client: TestClient, project_id: str, team_id: str) -> dict:
    r = client.get(
        f"{BASE}/projects/{project_id}/labor/teams/{team_id}", headers=_headers()
    )
    assert r.status_code == 200, r.text
    return r.json()["data"]


def _attendance_count(client: TestClient, project_id: str) -> int:
    r = client.get(f"{BASE}/projects/{project_id}/labor/attendance", headers=_headers())
    assert r.status_code == 200, r.text
    return len(r.json()["data"])


def _wage_count(client: TestClient, project_id: str) -> int:
    r = client.get(f"{BASE}/projects/{project_id}/labor/wages", headers=_headers())
    assert r.status_code == 200, r.text
    return len(r.json()["data"])


# ---------------------------------------------------------------------------
# 1-6 关联校验
# ---------------------------------------------------------------------------


def test_link_company_success(client: TestClient) -> None:
    p = _make_project(client, "LNKC1", "关联公司项目")
    company = _make_company(client, p, "91110000111111111A", "劳务公司甲")
    log = _make_log(client, p)
    r = _set_labor(client, p, log, [_labor_item(company_id=company)])
    assert r.status_code == 200, r.text
    record = r.json()["data"]["labor_records"][0]
    assert record["company_id"] == company
    assert record["team_id"] is None
    assert record["labor_company"] == "劳务公司甲"


def test_link_team_success(client: TestClient) -> None:
    p = _make_project(client, "LNKT1", "关联班组项目")
    company = _make_company(client, p, "91110000111111111B", "劳务公司乙")
    team = _make_team(client, p, "钢筋班", company_id=company)
    log = _make_log(client, p)
    r = _set_labor(client, p, log, [_labor_item(team_id=team)])
    assert r.status_code == 200, r.text
    record = r.json()["data"]["labor_records"][0]
    assert record["team_id"] == team
    assert record["company_id"] == company, "只传 team_id 时应从班组资料取得所属公司"
    assert record["team"] == "钢筋班"


def test_team_company_mismatch_rejected(client: TestClient) -> None:
    p = _make_project(client, "LNKM1", "归属不一致项目")
    c1 = _make_company(client, p, "91110000111111111C", "公司甲")
    c2 = _make_company(client, p, "91110000111111111D", "公司乙")
    team = _make_team(client, p, "模板班", company_id=c2)
    log = _make_log(client, p)
    r = _set_labor(client, p, log, [_labor_item(company_id=c1, team_id=team)])
    assert r.status_code == 422, r.text


def test_cross_project_company_rejected(client: TestClient) -> None:
    p1 = _make_project(client, "LNKX1", "项目甲")
    p2 = _make_project(client, "LNKX2", "项目乙")
    company = _make_company(client, p2, "91110000111111111E", "乙分公司")
    log = _make_log(client, p1)
    r = _set_labor(client, p1, log, [_labor_item(company_id=company)])
    assert r.status_code == 422, r.text


def test_cross_project_team_rejected(client: TestClient) -> None:
    p1 = _make_project(client, "LNKY1", "项目甲")
    p2 = _make_project(client, "LNKY2", "项目乙")
    company = _make_company(client, p2, "91110000111111111F", "乙分公司")
    team = _make_team(client, p2, "乙班组", company_id=company)
    log = _make_log(client, p1)
    r = _set_labor(client, p1, log, [_labor_item(team_id=team)])
    assert r.status_code == 422, r.text


def test_nonexistent_company_and_team_rejected(client: TestClient) -> None:
    p = _make_project(client, "LNKN1", "不存在校验项目")
    log = _make_log(client, p)
    r1 = _set_labor(client, p, log, [_labor_item(company_id="co-not-exist")])
    r2 = _set_labor(client, p, log, [_labor_item(team_id="team-not-exist")])
    assert r1.status_code == 422, r1.text
    assert r2.status_code == 422, r2.text


# ---------------------------------------------------------------------------
# 7-8 解除与更新
# ---------------------------------------------------------------------------


def test_unlink_keeps_labor_record(client: TestClient) -> None:
    p = _make_project(client, "LNKU1", "解除关联项目")
    company = _make_company(client, p, "91110000111111111G", "劳务公司丙")
    log = _make_log(client, p)
    _set_labor(client, p, log, [_labor_item(company_id=company, work_content="砌墙")])
    r = _set_labor(client, p, log, [_labor_item(company_id=None, work_content="砌墙")])
    assert r.status_code == 200, r.text
    record = r.json()["data"]["labor_records"][0]
    assert record["company_id"] is None
    assert record["work_content"] == "砌墙"


def test_update_labor_updates_link(client: TestClient) -> None:
    p = _make_project(client, "LNKUP1", "更新关联项目")
    c1 = _make_company(client, p, "91110000111111111H", "公司甲")
    c2 = _make_company(client, p, "91110000111111111I", "公司乙")
    log = _make_log(client, p)
    _set_labor(client, p, log, [_labor_item(company_id=c1)])
    r = _set_labor(client, p, log, [_labor_item(company_id=c2)])
    assert r.status_code == 200, r.text
    assert r.json()["data"]["labor_records"][0]["company_id"] == c2


# ---------------------------------------------------------------------------
# 9-12 反向查询、摘要、隔离
# ---------------------------------------------------------------------------


def test_team_detail_reverse_lookup(client: TestClient) -> None:
    p = _make_project(client, "LNKR1", "反向查询项目")
    company = _make_company(client, p, "91110000111111111J", "公司甲")
    team = _make_team(client, p, "木工班", company_id=company, trade="木工")
    log = _make_log(client, p)
    _set_labor(client, p, log, [_labor_item(team_id=team, trade="木工", attendance=12)])
    detail = _team_detail(client, p, team)
    assert len(detail["site_log_usages"]) == 1
    usage = detail["site_log_usages"][0]
    assert usage["log_id"] == log
    assert usage["trade"] == "木工"
    assert usage["attendance_count"] == 12
    assert usage["team"] == "木工班"


def test_multi_logs_multi_teams_summary(client: TestClient) -> None:
    p = _make_project(client, "LNKR2", "多日志多班组项目")
    company = _make_company(client, p, "91110000111111111K", "公司甲")
    t1 = _make_team(client, p, "钢筋班", company_id=company, trade="钢筋")
    t2 = _make_team(client, p, "木工班", company_id=company, trade="木工")
    log1 = _make_log(client, p, "1")
    log2 = _make_log(client, p, "2")
    _set_labor(
        client,
        p,
        log1,
        [_labor_item(team_id=t1, attendance=5), _labor_item(team_id=t2, attendance=6)],
    )
    _set_labor(client, p, log2, [_labor_item(team_id=t1, attendance=7)])
    d1 = _team_detail(client, p, t1)
    d2 = _team_detail(client, p, t2)
    assert len(d1["site_log_usages"]) == 2
    assert len(d2["site_log_usages"]) == 1
    assert sorted(u["attendance_count"] for u in d1["site_log_usages"]) == [5, 7]
    assert {u["log_id"] for u in d1["site_log_usages"]} == {log1, log2}


def test_free_text_not_attributed_to_team(client: TestClient) -> None:
    p = _make_project(client, "LNKR3", "自由文本项目")
    company = _make_company(client, p, "91110000111111111L", "公司甲")
    team = _make_team(client, p, "钢筋班", company_id=company)
    log = _make_log(client, p)
    # 自由文本 team="钢筋班" 但未显式关联 team_id，不得进入班组摘要
    _set_labor(client, p, log, [_labor_item(team="钢筋班", labor_company="公司甲")])
    detail = _team_detail(client, p, team)
    assert detail["site_log_usages"] == []


def test_project_isolation(client: TestClient) -> None:
    p1 = _make_project(client, "LNKI1", "项目甲")
    p2 = _make_project(client, "LNKI2", "项目乙")
    c1 = _make_company(client, p1, "91110000111111111M", "甲公司")
    c2 = _make_company(client, p2, "91110000111111111N", "乙公司")
    t1 = _make_team(client, p1, "甲班", company_id=c1)
    t2 = _make_team(client, p2, "乙班", company_id=c2)
    log1 = _make_log(client, p1)
    log2 = _make_log(client, p2)
    _set_labor(client, p1, log1, [_labor_item(team_id=t1)])
    _set_labor(client, p2, log2, [_labor_item(team_id=t2)])
    assert len(_team_detail(client, p1, t1)["site_log_usages"]) == 1
    assert len(_team_detail(client, p2, t2)["site_log_usages"]) == 1
    assert _team_detail(client, p1, t1)["site_log_usages"][0]["log_id"] == log1
    assert _team_detail(client, p2, t2)["site_log_usages"][0]["log_id"] == log2


# ---------------------------------------------------------------------------
# 13-14 不修改正式考勤/工资/人员档案
# ---------------------------------------------------------------------------


def test_link_does_not_touch_attendance_or_wages(client: TestClient) -> None:
    p = _make_project(client, "LNKG1", "治理边界项目")
    company = _make_company(client, p, "91110000111111111O", "公司甲")
    team = _make_team(client, p, "钢筋班", company_id=company)
    log = _make_log(client, p)
    before_att = _attendance_count(client, p)
    before_wage = _wage_count(client, p)
    _set_labor(client, p, log, [_labor_item(team_id=team, attendance=999)])
    assert _attendance_count(client, p) == before_att
    assert _wage_count(client, p) == before_wage


def test_link_does_not_modify_company_or_team_profile(client: TestClient) -> None:
    p = _make_project(client, "LNKG2", "资料不变项目")
    company = _make_company(client, p, "91110000111111111P", "公司甲")
    team = _make_team(client, p, "钢筋班", company_id=company, trade="钢筋", planned_count=3)
    log = _make_log(client, p)
    _set_labor(client, p, log, [_labor_item(team_id=team, trade="电焊", attendance=50)])
    detail = _team_detail(client, p, team)
    assert detail["trade"] == "钢筋"
    assert detail["planned_count"] == 3


# ---------------------------------------------------------------------------
# 15-16 并发
# ---------------------------------------------------------------------------


def test_concurrent_link_and_team_detail_no_deadlock(client: TestClient) -> None:
    p = _make_project(client, "LNKD1", "并发不死锁项目")
    company = _make_company(client, p, "91110000111111111Q", "公司甲")
    team = _make_team(client, p, "钢筋班", company_id=company)
    logs = [_make_log(client, p, str(i)) for i in range(6)]

    def run(i: int) -> bool:
        if i % 2 == 0:
            r = _set_labor(client, p, logs[i % len(logs)], [_labor_item(team_id=team)])
            return r.status_code == 200
        return "site_log_usages" in _team_detail(client, p, team)

    with ThreadPoolExecutor(max_workers=12) as ex:
        futures = [ex.submit(run, i) for i in range(12)]
        results = [f.result(timeout=DEADLOCK_TIMEOUT) for f in futures]
    assert all(results)


def test_concurrent_write_summary_consistent(client: TestClient) -> None:
    p = _make_project(client, "LNKD2", "并发一致性项目")
    company = _make_company(client, p, "91110000111111111R", "公司甲")
    team = _make_team(client, p, "钢筋班", company_id=company)
    log = _make_log(client, p)
    _set_labor(client, p, log, [_labor_item(team_id=team, attendance=1)])
    start = threading.Barrier(8)

    def writer(i: int) -> None:
        start.wait()
        _set_labor(client, p, log, [_labor_item(team_id=team, attendance=i)])

    def reader(_: int) -> dict:
        start.wait()
        return _team_detail(client, p, team)

    with ThreadPoolExecutor(max_workers=8) as ex:
        futures = [ex.submit(writer, i) for i in range(4)] + [
            ex.submit(reader, i) for i in range(4)
        ]
        results = [f.result(timeout=DEADLOCK_TIMEOUT) for f in futures]
    for result in results[4:]:
        usages = result["site_log_usages"]
        assert len(usages) == 1
        assert 0 <= usages[0]["attendance_count"] <= 3


# ---------------------------------------------------------------------------
# FIX-01：劳务组织 active / 项目归属有效性校验
# ---------------------------------------------------------------------------


def _disable_company(client: TestClient, project_id: str, company_id: str) -> None:
    r = client.post(
        f"{BASE}/projects/{project_id}/labor/companies/{company_id}/disable",
        json={"operator": "管理员", "note": "停用校验"},
        headers=_headers(),
    )
    assert r.status_code == 200, r.text
    assert r.json()["data"]["status"] == "inactive"


def _log_detail(client: TestClient, project_id: str, log_id: str) -> dict:
    r = client.get(f"{BASE}/site-logs/{project_id}/logs/{log_id}", headers=_headers())
    assert r.status_code == 200, r.text
    return r.json()["data"]


def test_fix01_explicit_inactive_company_rejected(client: TestClient) -> None:
    p = _make_project(client, "F01C1", "停用公司项目")
    company = _make_company(client, p, "91110000200111111A", "已停用公司")
    _disable_company(client, p, company)
    log = _make_log(client, p)
    r = _set_labor(client, p, log, [_labor_item(company_id=company)])
    assert r.status_code == 422, r.text
    assert "停用" in r.text
    assert _log_detail(client, p, log)["labor_records"] == []


def test_fix01_team_with_inactive_company_rejected(client: TestClient) -> None:
    p = _make_project(client, "F01C2", "班组公司停用项目")
    company = _make_company(client, p, "91110000200111111B", "已停用公司")
    team = _make_team(client, p, "钢筋班", company_id=company)
    _disable_company(client, p, company)
    log = _make_log(client, p)
    r = _set_labor(client, p, log, [_labor_item(team_id=team)])
    assert r.status_code == 422, r.text
    assert "停用" in r.text
    assert _log_detail(client, p, log)["labor_records"] == []


def test_fix01_team_with_nonexistent_company_rejected(client: TestClient) -> None:
    p = _make_project(client, "F01C3", "班组公司不存在项目")
    team = _make_team(client, p, "木工班", company_id="co-missing")
    log = _make_log(client, p)
    r = _set_labor(client, p, log, [_labor_item(team_id=team)])
    assert r.status_code == 422, r.text
    assert _log_detail(client, p, log)["labor_records"] == []


def test_fix01_team_with_cross_project_company_rejected(client: TestClient) -> None:
    p1 = _make_project(client, "F01C4A", "日志项目")
    p2 = _make_project(client, "F01C4B", "公司项目")
    company = _make_company(client, p2, "91110000200111111C", "乙公司")
    team = _make_team(client, p1, "混凝土班", company_id=company)
    log = _make_log(client, p1)
    r = _set_labor(client, p1, log, [_labor_item(team_id=team)])
    assert r.status_code == 422, r.text
    assert _log_detail(client, p1, log)["labor_records"] == []


def test_fix01_team_without_company_links_team_only(client: TestClient) -> None:
    p = _make_project(client, "F01C5", "无公司班组项目")
    team = _make_team(client, p, "独立班组", company_id=None)
    log = _make_log(client, p)
    r = _set_labor(client, p, log, [_labor_item(team_id=team)])
    assert r.status_code == 200, r.text
    record = r.json()["data"]["labor_records"][0]
    assert record["team_id"] == team
    assert record["company_id"] is None


def test_fix01_existing_link_not_removed_after_company_disabled(client: TestClient) -> None:
    p = _make_project(client, "F01C6", "历史关联项目")
    company = _make_company(client, p, "91110000200111111D", "历史公司")
    log = _make_log(client, p)
    payload = [_labor_item(company_id=company, work_content="历史作业", remark="历史备注")]
    created = _set_labor(client, p, log, payload)
    assert created.status_code == 200, created.text
    original = created.json()["data"]["labor_records"][0]
    _disable_company(client, p, company)
    stored = _log_detail(client, p, log)["labor_records"][0]
    assert stored == original, "停用公司不得自动修改或删除已有关联记录"
    assert stored["company_id"] == company
    assert stored["work_content"] == "历史作业"


def test_fix01_invalid_item_causes_no_partial_write(client: TestClient) -> None:
    p = _make_project(client, "F01C7", "无部分写入项目")
    active = _make_company(client, p, "91110000200111111E", "有效公司")
    inactive = _make_company(client, p, "91110000200111111F", "停用公司")
    _disable_company(client, p, inactive)
    log = _make_log(client, p)
    r = _set_labor(
        client,
        p,
        log,
        [
            _labor_item(company_id=active, work_content="有效记录"),
            _labor_item(company_id=inactive, work_content="无效记录"),
        ],
    )
    assert r.status_code == 422, r.text
    assert _log_detail(client, p, log)["labor_records"] == [], "失败操作不得写入任何记录"


def test_fix01_inactive_team_rejected(client: TestClient) -> None:
    p = _make_project(client, "F01C8", "停用班组项目")
    team = _make_team(client, p, "停用班组", company_id=None)
    repo = client.app.state.labor_repository
    with repo._lock:
        repo._tm(p)[team].status = "inactive"
    log = _make_log(client, p)
    r = _set_labor(client, p, log, [_labor_item(team_id=team)])
    assert r.status_code == 422, r.text
    assert "停用" in r.text
    assert _log_detail(client, p, log)["labor_records"] == []
