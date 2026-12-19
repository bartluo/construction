"""P1-INTEGRATION-009：施工日志详情反向追溯试验检测取样记录专项测试。

全部通过真实 InMemorySiteLogRepository / InMemoryTestingRepository 与 create_app() 装配验证，
不依赖 Mock 仓储；只验证显式 site_log_id 关联，不修改样品、委托、报告或不合格处理记录。
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date
from threading import Barrier
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.exceptions import BusinessRuleError
from app.modules.site_log import InMemorySiteLogRepository
from app.modules.testing import InMemoryTestingRepository, SampleInput, SamplePatch

pytestmark = pytest.mark.usefixtures("client")

BASE = "/api/v1"
_LOOKUP_TIMEOUT = 10


def _project(client: TestClient, code: str) -> str:
    resp = client.post(f"{BASE}/projects", json={"code": code, "name": f"项目 {code}"})
    assert resp.status_code == 201, resp.text
    return resp.json()["data"]["id"]


def _log(client: TestClient, project_id: str, *, log_date: str, title: str) -> str:
    resp = client.post(
        f"{BASE}/site-logs/{project_id}/logs",
        json={
            "log_date": log_date,
            "weather": "晴",
            "construction_location": "A区",
            "construction_team": "钢筋一班",
            "title": title,
            "overview": "正常施工",
            "supervisor_note": "现场记录",
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["data"]["id"]


def _sample(
    client: TestClient,
    project_id: str,
    *,
    name: str = "混凝土试块",
    site_log_id: str | None = None,
    sample_date: str = "2026-12-02",
    specification: str = "C30",
    batch_no: str = "B-001",
    sample_note: str = "现场取样",
) -> dict[str, Any]:
    resp = client.post(
        f"{BASE}/testing/{project_id}/samples",
        json={
            "sample_date": sample_date,
            "sample_name": name,
            "specification": specification,
            "batch_no": batch_no,
            "sample_quantity": "1.50",
            "unit": "组",
            "sample_location": "A区基坑",
            "site_log_id": site_log_id,
            "sample_note": sample_note,
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["data"]


def _detail(client: TestClient, project_id: str, log_id: str) -> dict[str, Any]:
    resp = client.get(f"{BASE}/site-logs/{project_id}/logs/{log_id}")
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]


def _order(client: TestClient, project_id: str, sample_id: str) -> dict[str, Any]:
    resp = client.post(
        f"{BASE}/testing/{project_id}/orders",
        json={
            "agency_name": "检测机构A",
            "agency_qualification": "用户提供",
            "order_date": "2026-12-03",
            "items": [{"sample_id": sample_id, "sample_name": "混凝土试块"}],
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["data"]


def _report(
    client: TestClient, project_id: str, order_id: str, sample_id: str
) -> dict[str, Any]:
    resp = client.post(
        f"{BASE}/testing/{project_id}/reports",
        json={
            "order_id": order_id,
            "sample_id": sample_id,
            "report_date": "2026-12-06",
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
    assert resp.status_code == 201, resp.text
    return resp.json()["data"]


def _nonconformity(
    client: TestClient, project_id: str, report_id: str
) -> dict[str, Any]:
    resp = client.post(
        f"{BASE}/testing/{project_id}/nonconformities",
        json={"report_id": report_id, "reason": "强度不足", "material_name": "混凝土"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["data"]


def _sample_ids(items: list[dict[str, Any]]) -> set[str]:
    return {item["sample_id"] for item in items}


def test_real_repositories_are_wired(client: TestClient) -> None:
    assert isinstance(client.app.state.site_log_repository, InMemorySiteLogRepository)
    assert isinstance(client.app.state.testing_repository, InMemoryTestingRepository)


def test_sample_can_link_same_project_log(client: TestClient) -> None:
    pid = _project(client, "T9-LINK-001")
    log_id = _log(client, pid, log_date="2026-12-17", title="同项目日志")
    sample = _sample(client, pid, site_log_id=log_id)
    assert sample["site_log_id"] == log_id


def test_log_detail_reverse_queries_linked_sample(client: TestClient) -> None:
    pid = _project(client, "T9-LINK-002")
    log_id = _log(client, pid, log_date="2026-12-17", title="反向摘要")
    sample = _sample(
        client,
        pid,
        name="梁混凝土试块",
        site_log_id=log_id,
        sample_date="2026-12-18",
        specification="C35",
        batch_no="B-20261218",
        sample_note="东侧取样",
    )
    detail = _detail(client, pid, log_id)
    assert detail["testing_samples"] == [
        {
            "sample_id": sample["id"],
            "sample_no": sample["sample_no"],
            "sample_date": "2026-12-18",
            "sample_name": "梁混凝土试块",
            "specification": "C35",
            "batch_no": "B-20261218",
            "sample_quantity": "1.50",
            "unit": "组",
            "sample_location": "A区基坑",
            "material_id": None,
            "procurement_order_id": None,
            "status": "draft",
            "sample_note": "东侧取样",
        }
    ]


def test_one_log_returns_multiple_samples(client: TestClient) -> None:
    pid = _project(client, "T9-LINK-003")
    log_id = _log(client, pid, log_date="2026-12-17", title="多条取样")
    first = _sample(client, pid, name="试块一", site_log_id=log_id)
    second = _sample(client, pid, name="试块二", site_log_id=log_id, batch_no="B-002")
    detail = _detail(client, pid, log_id)
    assert _sample_ids(detail["testing_samples"]) == {first["id"], second["id"]}
    assert len(detail["testing_samples"]) == 2


def test_multiple_logs_do_not_mix_samples(client: TestClient) -> None:
    pid = _project(client, "T9-LINK-004")
    log1 = _log(client, pid, log_date="2026-12-17", title="日志一")
    log2 = _log(client, pid, log_date="2026-12-18", title="日志二")
    first = _sample(client, pid, name="试块一", site_log_id=log1)
    second = _sample(client, pid, name="试块二", site_log_id=log2)
    assert _sample_ids(_detail(client, pid, log1)["testing_samples"]) == {first["id"]}
    assert _sample_ids(_detail(client, pid, log2)["testing_samples"]) == {second["id"]}


def test_unlinked_samples_are_not_shown(client: TestClient) -> None:
    pid = _project(client, "T9-LINK-005")
    log_id = _log(client, pid, log_date="2026-12-17", title="无关联日志")
    _sample(client, pid, name="未关联试块")
    assert _detail(client, pid, log_id)["testing_samples"] == []


def test_cross_project_logs_and_samples_are_isolated(client: TestClient) -> None:
    pid1 = _project(client, "T9-P1-006")
    pid2 = _project(client, "T9-P2-006")
    log1 = _log(client, pid1, log_date="2026-12-17", title="项目一日志")
    log2 = _log(client, pid2, log_date="2026-12-17", title="项目二日志")
    sample1 = _sample(client, pid1, name="同名试块", site_log_id=log1)
    sample2 = _sample(client, pid2, name="同名试块", site_log_id=log2, batch_no="B-P2")
    assert _sample_ids(_detail(client, pid1, log1)["testing_samples"]) == {sample1["id"]}
    assert _sample_ids(_detail(client, pid2, log2)["testing_samples"]) == {sample2["id"]}

    blocked = client.patch(
        f"{BASE}/testing/{pid2}/samples/{sample1['id']}",
        json={"site_log_id": log2},
    )
    assert blocked.status_code == 404, blocked.text


def test_relinking_sample_moves_summary_between_logs(client: TestClient) -> None:
    pid = _project(client, "T9-LINK-007")
    log1 = _log(client, pid, log_date="2026-12-17", title="旧日志")
    log2 = _log(client, pid, log_date="2026-12-18", title="新日志")
    sample = _sample(client, pid, site_log_id=log1)
    assert _sample_ids(_detail(client, pid, log1)["testing_samples"]) == {sample["id"]}

    moved = client.patch(
        f"{BASE}/testing/{pid}/samples/{sample['id']}",
        json={"site_log_id": log2},
    )
    assert moved.status_code == 200, moved.text
    assert _detail(client, pid, log1)["testing_samples"] == []
    assert _sample_ids(_detail(client, pid, log2)["testing_samples"]) == {sample["id"]}


def test_unlinking_sample_removes_summary(client: TestClient) -> None:
    pid = _project(client, "T9-LINK-008")
    log_id = _log(client, pid, log_date="2026-12-17", title="解除关联")
    sample = _sample(client, pid, site_log_id=log_id)
    assert _sample_ids(_detail(client, pid, log_id)["testing_samples"]) == {sample["id"]}

    unlinked = client.patch(
        f"{BASE}/testing/{pid}/samples/{sample['id']}",
        json={"site_log_id": None},
    )
    assert unlinked.status_code == 200, unlinked.text
    assert unlinked.json()["data"]["site_log_id"] is None
    assert _detail(client, pid, log_id)["testing_samples"] == []


def test_updated_sample_fields_sync_into_summary(client: TestClient) -> None:
    pid = _project(client, "T9-LINK-009")
    log_id = _log(client, pid, log_date="2026-12-17", title="同步更新")
    sample = _sample(client, pid, site_log_id=log_id)

    updated = client.patch(
        f"{BASE}/testing/{pid}/samples/{sample['id']}",
        json={
            "sample_name": "更新后试块",
            "specification": "C40",
            "batch_no": "B-NEW",
            "sample_location": "B区",
            "sample_note": "更新备注",
        },
    )
    assert updated.status_code == 200, updated.text
    summary = _detail(client, pid, log_id)["testing_samples"][0]
    assert summary["sample_name"] == "更新后试块"
    assert summary["specification"] == "C40"
    assert summary["batch_no"] == "B-NEW"
    assert summary["sample_location"] == "B区"
    assert summary["sample_note"] == "更新备注"


def test_reverse_lookup_does_not_mutate_orders_reports_or_nonconformities(
    client: TestClient,
) -> None:
    pid = _project(client, "T9-LINK-010")
    log_id = _log(client, pid, log_date="2026-12-17", title="只读追溯")
    sample = _sample(client, pid, site_log_id=log_id)
    order = _order(client, pid, sample["id"])
    report = _report(client, pid, order["id"], sample["id"])
    nc = _nonconformity(client, pid, report["id"])

    repo = client.app.state.testing_repository
    before = (
        repo.get_order(pid, order["id"]).model_dump(),
        repo.get_report(pid, report["id"]).model_dump(),
        repo.get_nonconformity(pid, nc["id"]).model_dump(),
    )
    detail = _detail(client, pid, log_id)
    after = (
        repo.get_order(pid, order["id"]).model_dump(),
        repo.get_report(pid, report["id"]).model_dump(),
        repo.get_nonconformity(pid, nc["id"]).model_dump(),
    )
    assert detail["testing_samples"][0]["sample_id"] == sample["id"]
    assert before == after
    # 报告生成不自动推进样品状态，摘要必须反映样品真实状态
    assert detail["testing_samples"][0]["status"] == "draft"


def test_concurrent_sample_updates_and_log_reads_do_not_deadlock(client: TestClient) -> None:
    pid = _project(client, "T9-LINK-011")
    log_id = _log(client, pid, log_date="2026-12-17", title="并发安全")
    sample = _sample(client, pid, site_log_id=log_id)
    site_repo = client.app.state.site_log_repository
    testing_repo = client.app.state.testing_repository
    barrier = Barrier(12)

    def write(worker: int) -> None:
        barrier.wait(timeout=_LOOKUP_TIMEOUT)
        for index in range(6):
            testing_repo.update_sample(
                pid, sample["id"], SamplePatch(sample_note=f"并发-{worker}-{index}")
            )

    def read() -> None:
        barrier.wait(timeout=_LOOKUP_TIMEOUT)
        for _ in range(6):
            detail = site_repo.get_log(pid, log_id)
            assert {item.sample_id for item in detail.testing_samples} == {sample["id"]}

    with ThreadPoolExecutor(max_workers=12) as pool:
        futures = [pool.submit(write, i) for i in range(6)]
        futures.extend(pool.submit(read) for _ in range(6))
        for future in futures:
            future.result(timeout=_LOOKUP_TIMEOUT)


def test_summaries_are_independent_deep_copies(client: TestClient) -> None:
    pid = _project(client, "T9-LINK-012")
    log_id = _log(client, pid, log_date="2026-12-17", title="深拷贝")
    sample = _sample(client, pid, site_log_id=log_id)
    site_repo = client.app.state.site_log_repository
    testing_repo = client.app.state.testing_repository

    first = site_repo.get_log(pid, log_id)
    first.testing_samples[0].sample_name = "外部污染"
    second = site_repo.get_log(pid, log_id)
    assert second.testing_samples[0].sample_name == "混凝土试块"
    assert testing_repo.get_sample(pid, sample["id"]).sample_name == "混凝土试块"

    listed = testing_repo.list_samples(pid)
    listed[0].sample_name = "读取副本污染"
    assert site_repo.get_log(pid, log_id).testing_samples[0].sample_name == "混凝土试块"


def test_nonexistent_site_log_cannot_be_linked(client: TestClient) -> None:
    pid = _project(client, "T9-LINK-013")
    resp = client.post(
        f"{BASE}/testing/{pid}/samples",
        json={
            "sample_date": "2026-12-02",
            "sample_name": "不存在日志试块",
            "site_log_id": "missing-log-id",
        },
    )
    assert resp.status_code == 422, resp.text


def test_missing_site_log_lookup_is_not_silently_accepted() -> None:
    repo = InMemoryTestingRepository(project_exists=lambda project_id: True)
    with pytest.raises(BusinessRuleError, match="施工日志校验不可用"):
        repo.create_sample(
            "p1",
            SampleInput(
                sample_date=date(2026, 12, 2),
                sample_name="未校验关联试块",
                site_log_id="log-1",
            ),
        )
