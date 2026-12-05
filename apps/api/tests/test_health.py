"""/health 与 /health/ready 测试（就绪探针依赖真实 PG/Redis）。"""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_liveness(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["app"] == "Construction PM"
    assert "version" in body
    # 存活探针不得泄露连接串
    assert "password" not in response.text.lower()


def test_readiness_checks_real_dependencies(client: TestClient) -> None:
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["dependencies"]["postgresql"] == "ok"
    assert body["dependencies"]["redis"] == "ok"
    # 响应不得携带凭据或内部堆栈
    assert "construction_pwd" not in response.text
    assert "traceback" not in response.text.lower()


def test_request_id_echoed(client: TestClient) -> None:
    response = client.get("/api/v1/health", headers={"X-Request-ID": "req-test-123"})
    assert response.headers["X-Request-ID"] == "req-test-123"


def test_unexpected_error_returns_generic_body(client: TestClient) -> None:
    # 访问不存在的路由，验证统一错误结构且不暴露堆栈
    response = client.get("/api/v1/does-not-exist")
    assert response.status_code == 404
    body = response.json()
    assert "error" in body
    assert "request_id" in body
    assert "traceback" not in response.text.lower()
