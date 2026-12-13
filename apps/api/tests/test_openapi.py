"""OpenAPI 文档生成测试。"""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_openapi_schema_generated(client: TestClient) -> None:
    response = client.get("/api/v1/openapi.json")
    assert response.status_code == 200
    schema = response.json()
    assert schema["info"]["title"] == "Construction PM API"
    paths = schema["paths"]
    assert "/api/v1/health/live" in paths
    assert "/api/v1/health/ready" in paths
    assert "/api/v1/health" in paths
    # 兼容别名显式标记 deprecated
    assert paths["/api/v1/health"]["get"]["deprecated"] is True


def test_docs_page_available(client: TestClient) -> None:
    response = client.get("/docs")
    assert response.status_code == 200
