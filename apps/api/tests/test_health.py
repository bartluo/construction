"""健康检查测试：/health/live、/health（兼容别名）与 /health/ready（真实 PG/Redis）。"""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_liveness_returns_envelope(client: TestClient) -> None:
    response = client.get("/api/v1/health/live")
    assert response.status_code == 200
    body = response.json()
    assert body["data"]["status"] == "ok"
    assert body["data"]["app"] == "Construction PM"
    assert "version" in body["data"]
    assert body["request_id"] == response.headers["X-Request-ID"]
    # 存活探针不得泄露连接串
    assert "password" not in response.text.lower()


def test_legacy_health_alias_still_works(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["data"]["status"] == "ok"


def test_readiness_checks_real_dependencies(client: TestClient) -> None:
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 200
    body = response.json()
    assert body["data"]["status"] == "ok"
    assert body["data"]["dependencies"]["postgresql"] == "ok"
    assert body["data"]["dependencies"]["redis"] == "ok"
    # 响应不得携带凭据或内部堆栈
    assert "construction_pwd" not in response.text
    assert "traceback" not in response.text.lower()


def test_request_id_echoed(client: TestClient) -> None:
    response = client.get("/api/v1/health/live", headers={"X-Request-ID": "req-test-123"})
    assert response.headers["X-Request-ID"] == "req-test-123"
    assert response.json()["request_id"] == "req-test-123"


def test_unknown_route_returns_unified_error(client: TestClient) -> None:
    response = client.get("/api/v1/does-not-exist")
    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == "NOT_FOUND"
    assert "request_id" in body
    assert "traceback" not in response.text.lower()
