"""统一成功响应信封与异常处理测试。

探针路由仅在测试中挂载到 create_app() 生成的实例上，不新增任何生产业务接口。
"""

from __future__ import annotations

import re
from collections.abc import Iterator

import pytest
from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient

from app.core.exceptions import BusinessRuleError, NotFoundError
from app.core.responses import PageInfo, build_envelope
from app.main import create_app

REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def _probe_router() -> APIRouter:
    router = APIRouter()

    @router.get("/probe/ok")
    async def ok() -> dict:
        return build_envelope({"pong": True})

    @router.get("/probe/list")
    async def listing() -> dict:
        return build_envelope([], page=PageInfo(limit=20, has_more=False))

    @router.get("/probe/validate")
    async def validate(limit: int) -> dict:
        return build_envelope({"limit": limit})

    @router.get("/probe/business-rule")
    async def business_rule() -> dict:
        raise BusinessRuleError("库存不足，无法出库")

    @router.get("/probe/not-found")
    async def not_found() -> dict:
        raise NotFoundError("资源不存在")

    @router.get("/probe/boom")
    async def boom() -> dict:
        raise RuntimeError("password=hunter2 database_url=postgresql://u:hunter2@db/x")

    return router


def _build_probe_app() -> FastAPI:
    app = create_app()
    app.include_router(_probe_router(), prefix="/api/v1")
    return app


@pytest.fixture()
def probe_client() -> Iterator[TestClient]:
    app = _build_probe_app()
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


def test_success_envelope(probe_client: TestClient) -> None:
    response = probe_client.get("/api/v1/probe/ok")
    assert response.status_code == 200
    body = response.json()
    assert body["data"] == {"pong": True}
    assert body["request_id"] == response.headers["X-Request-ID"]
    assert "page" not in body


def test_list_envelope_contains_page(probe_client: TestClient) -> None:
    response = probe_client.get("/api/v1/probe/list")
    body = response.json()
    assert body["data"] == []
    assert body["page"] == {"next_cursor": None, "limit": 20, "has_more": False}


def test_validation_error_structure(probe_client: TestClient) -> None:
    response = probe_client.get("/api/v1/probe/validate", params={"limit": "abc"})
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert body["error"]["details"]
    assert body["error"]["details"][0]["field"].endswith("limit")
    assert body["request_id"] == response.headers["X-Request-ID"]


def test_business_rule_error(probe_client: TestClient) -> None:
    response = probe_client.get("/api/v1/probe/business-rule")
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "BUSINESS_RULE_VIOLATED"
    assert body["error"]["message"] == "库存不足，无法出库"


def test_not_found_error(probe_client: TestClient) -> None:
    response = probe_client.get("/api/v1/probe/not-found")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_unexpected_error_does_not_leak_details(probe_client: TestClient) -> None:
    response = probe_client.get("/api/v1/probe/boom")
    assert response.status_code == 500
    body = response.json()
    assert body["error"]["code"] == "INTERNAL_ERROR"
    assert "hunter2" not in response.text
    assert "RuntimeError" not in response.text
    assert "Traceback" not in response.text
    assert body["request_id"] == response.headers["X-Request-ID"]


def test_request_id_generated_when_absent(probe_client: TestClient) -> None:
    response = probe_client.get("/api/v1/probe/ok")
    request_id = response.headers["X-Request-ID"]
    assert REQUEST_ID_PATTERN.match(request_id)
    assert len(request_id) == 32


def test_request_id_passed_through(probe_client: TestClient) -> None:
    response = probe_client.get("/api/v1/probe/ok", headers={"X-Request-ID": "client-req-001"})
    assert response.headers["X-Request-ID"] == "client-req-001"
    assert response.json()["request_id"] == "client-req-001"


def test_invalid_request_id_is_replaced(probe_client: TestClient) -> None:
    # 含空格/非法字符的 request id 不得原样回传，避免日志注入
    response = probe_client.get("/api/v1/probe/ok", headers={"X-Request-ID": "bad id;rm -rf /"})
    returned = response.headers["X-Request-ID"]
    assert returned != "bad id;rm -rf /"
    assert REQUEST_ID_PATTERN.match(returned)


def test_too_long_request_id_is_replaced(probe_client: TestClient) -> None:
    response = probe_client.get("/api/v1/probe/ok", headers={"X-Request-ID": "a" * 65})
    assert response.headers["X-Request-ID"] != "a" * 65
    assert len(response.headers["X-Request-ID"]) == 32
