"""CORS 配置测试：允许来源通过，未配置来源不被放行。"""

from __future__ import annotations

from fastapi.testclient import TestClient

ALLOWED_ORIGIN = "http://localhost:3010"


def test_preflight_from_allowed_origin(client: TestClient) -> None:
    response = client.options(
        "/api/v1/health/live",
        headers={
            "Origin": ALLOWED_ORIGIN,
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == ALLOWED_ORIGIN


def test_preflight_from_unknown_origin_is_not_allowed(client: TestClient) -> None:
    response = client.options(
        "/api/v1/health/live",
        headers={
            "Origin": "http://evil.example",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.headers.get("access-control-allow-origin") != "http://evil.example"
    assert response.headers.get("access-control-allow-origin") != "*"


def test_request_id_header_exposed_to_browser(client: TestClient) -> None:
    response = client.get("/api/v1/health/live", headers={"Origin": ALLOWED_ORIGIN})
    assert response.status_code == 200
    exposed = response.headers.get("access-control-expose-headers", "").lower()
    assert "x-request-id" in exposed
