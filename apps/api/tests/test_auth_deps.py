"""认证 / 租户 / 项目范围 / 权限依赖边界测试（P0-API-04）。

探针路由仅在测试中挂载；验证的是依赖本身的行为，不是任何业务授权模型。
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated

import pytest
from fastapi import APIRouter, Depends, FastAPI
from fastapi.testclient import TestClient

from app.core.auth import (
    AuthenticatedUser,
    ProjectScope,
    TenantContext,
    require_authenticated_user,
    require_permission,
    require_project_scope,
    require_tenant_context,
)
from app.core.config import Settings
from app.core.responses import build_envelope
from app.main import create_app


def _settings(*, app_env: str = "test", enable_test_auth: bool = False) -> Settings:
    return Settings(
        APP_ENV=app_env,
        DATABASE_URL=os.environ["DATABASE_URL"],
        DATABASE_URL_SYNC=os.environ["DATABASE_URL_SYNC"],
        REDIS_URL=os.environ["REDIS_URL"],
        STORAGE_BACKEND="local",
        STORAGE_ROOT=os.environ["STORAGE_ROOT"],
        CORS_ALLOWED_ORIGINS="http://localhost:3010",
        ENABLE_TEST_AUTH=enable_test_auth,
    )


def _auth_router() -> APIRouter:
    router = APIRouter()

    @router.get("/probe/me")
    async def me(
        user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    ) -> dict:
        return build_envelope(
            {
                "user_id": user.user_id,
                "tenant_id": user.tenant_id,
                "is_test_identity": user.is_test_identity,
            }
        )

    @router.get("/probe/tenant")
    async def tenant(ctx: Annotated[TenantContext, Depends(require_tenant_context)]) -> dict:
        return build_envelope({"tenant_id": ctx.tenant_id, "user_id": ctx.user.user_id})

    @router.get("/probe/projects/{project_id}/scope")
    async def scope(project: Annotated[ProjectScope, Depends(require_project_scope)]) -> dict:
        return build_envelope(
            {
                "project_id": project.project_id,
                "tenant_id": project.tenant.tenant_id,
            }
        )

    @router.get("/probe/permission")
    async def permission(
        ctx: Annotated[TenantContext, Depends(require_permission("material:stock_move:create"))],
    ) -> dict:
        return build_envelope({"tenant_id": ctx.tenant_id})

    return router


def _build_app(*, app_env: str = "test", enable_test_auth: bool = False) -> FastAPI:
    app = create_app(_settings(app_env=app_env, enable_test_auth=enable_test_auth))
    app.include_router(_auth_router(), prefix="/api/v1")
    return app


@contextmanager
def _client(*, app_env: str = "test", enable_test_auth: bool = False) -> Iterator[TestClient]:
    app = _build_app(app_env=app_env, enable_test_auth=enable_test_auth)
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


def test_missing_credentials_returns_401() -> None:
    with _client(enable_test_auth=True) as client:
        response = client.get("/api/v1/probe/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"


def test_non_bearer_scheme_returns_401() -> None:
    with _client(enable_test_auth=True) as client:
        response = client.get("/api/v1/probe/me", headers={"Authorization": "Basic abc"})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"


@pytest.mark.parametrize("app_env", ["test", "staging", "production"])
def test_token_without_verifier_returns_503(app_env: str) -> None:
    """没有 Token 校验实现时，绝不返回成功，也不降级为默认身份。"""
    with _client(app_env=app_env, enable_test_auth=False) as client:
        response = client.get("/api/v1/probe/me", headers={"Authorization": "Bearer any"})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "AUTH_NOT_IMPLEMENTED"


def test_test_identity_requires_explicit_flag() -> None:
    # APP_ENV=test 但未开启 ENABLE_TEST_AUTH：测试身份不可用
    with _client(app_env="test", enable_test_auth=False) as client:
        response = client.get("/api/v1/probe/me", headers={"Authorization": "Bearer test:u1@t1"})
    assert response.status_code == 503


def test_test_identity_works_only_when_enabled() -> None:
    with _client(enable_test_auth=True) as client:
        response = client.get("/api/v1/probe/me", headers={"Authorization": "Bearer test:u1@t1"})
    assert response.status_code == 200
    data = response.json()["data"]
    assert data == {"user_id": "u1", "tenant_id": "t1", "is_test_identity": True}


def test_test_identity_rejects_malformed_token() -> None:
    with _client(enable_test_auth=True) as client:
        response = client.get("/api/v1/probe/me", headers={"Authorization": "Bearer abc"})
    assert response.status_code == 401


def test_tenant_context_available_with_test_identity() -> None:
    with _client(enable_test_auth=True) as client:
        response = client.get(
            "/api/v1/probe/tenant", headers={"Authorization": "Bearer test:u1@t1"}
        )
    assert response.status_code == 200
    assert response.json()["data"] == {"tenant_id": "t1", "user_id": "u1"}


def test_project_scope_requires_implementation() -> None:
    with _client(enable_test_auth=False) as client:
        response = client.get(
            "/api/v1/probe/projects/p-1/scope",
            headers={"Authorization": "Bearer test:u1@t1"},
        )
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "AUTH_NOT_IMPLEMENTED"


def test_project_scope_with_test_identity() -> None:
    with _client(enable_test_auth=True) as client:
        response = client.get(
            "/api/v1/probe/projects/p-1/scope",
            headers={"Authorization": "Bearer test:u1@t1"},
        )
    assert response.status_code == 200
    assert response.json()["data"] == {"project_id": "p-1", "tenant_id": "t1"}


def test_permission_denied_for_test_identity() -> None:
    # 测试身份不授予任何权限点，权限校验必须 403 而不是放行
    with _client(enable_test_auth=True) as client:
        response = client.get(
            "/api/v1/probe/permission", headers={"Authorization": "Bearer test:u1@t1"}
        )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "PERMISSION_DENIED"


def test_permission_requires_implementation() -> None:
    with _client(enable_test_auth=False) as client:
        response = client.get(
            "/api/v1/probe/permission", headers={"Authorization": "Bearer test:u1@t1"}
        )
    assert response.status_code == 503
