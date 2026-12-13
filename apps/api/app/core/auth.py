"""身份认证与授权依赖边界（P0-API-04）。

本阶段只建立接口与安全边界，不实现真实认证与业务权限模型：

- 未携带凭据：401 ``UNAUTHENTICATED``；
- 携带凭据但服务端尚未配置 Token 校验实现：503 ``AUTH_NOT_IMPLEMENTED``
  （绝不返回成功，也不伪造 JWT 验证结果）；
- 租户 / 项目 / 权限上下文缺失或越范围：403 ``PERMISSION_DENIED``。

测试身份（``TestOnlyIdentityVerifier``）只在 ``APP_ENV=test`` 且
``ENABLE_TEST_AUTH=true`` 时可用，且权限恒为空集，不能当作生产认证。
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Annotated, Protocol

from fastapi import Depends, Request

from app.core.config import Settings, get_request_settings
from app.core.exceptions import AppException, ForbiddenError, UnauthenticatedError


class AuthNotImplementedError(AppException):
    """认证/授权能力尚未实现。明确失败，不做任何降级放行。"""

    http_status = 503
    error_code = "AUTH_NOT_IMPLEMENTED"


@dataclass(frozen=True)
class AuthenticatedUser:
    """已认证用户的最小上下文。"""

    user_id: str
    display_name: str
    tenant_id: str
    permissions: frozenset[str] = field(default_factory=frozenset)
    is_test_identity: bool = False


@dataclass(frozen=True)
class TenantContext:
    """租户上下文：认证用户所属租户。"""

    tenant_id: str
    user: AuthenticatedUser


@dataclass(frozen=True)
class ProjectScope:
    """项目数据范围上下文。"""

    project_id: str
    tenant: TenantContext


class TokenVerifier(Protocol):
    """Token 校验接口。生产实现尚未提供。"""

    async def verify(self, token: str) -> AuthenticatedUser: ...


class ProjectAccessResolver(Protocol):
    """项目数据范围解析接口。生产实现尚未提供。"""

    async def resolve(self, project_id: str, tenant: TenantContext) -> ProjectScope: ...


class PermissionResolver(Protocol):
    """权限点校验接口。生产实现尚未提供。"""

    async def has_permission(self, code: str, tenant: TenantContext) -> bool: ...


@dataclass(frozen=True)
class TestOnlyIdentityVerifier:
    """测试身份校验器：仅在测试环境显式启用，权限恒为空集。"""

    prefix: str = "test:"

    async def verify(self, token: str) -> AuthenticatedUser:
        if not token.startswith(self.prefix):
            raise UnauthenticatedError("测试身份 Token 无效")
        user_id, _, tenant_id = token[len(self.prefix) :].partition("@")
        if not user_id or not tenant_id:
            raise UnauthenticatedError("测试身份 Token 无效")
        return AuthenticatedUser(
            user_id=user_id,
            display_name=f"test:{user_id}",
            tenant_id=tenant_id,
            permissions=frozenset(),
            is_test_identity=True,
        )


@dataclass(frozen=True)
class TestOnlyProjectAccessResolver:
    """测试用项目范围解析器：仅回显请求路径中的 project_id。"""

    async def resolve(self, project_id: str, tenant: TenantContext) -> ProjectScope:
        return ProjectScope(project_id=project_id, tenant=tenant)


@dataclass(frozen=True)
class TestOnlyPermissionResolver:
    """测试用权限解析器：不授予任何权限点。"""

    async def has_permission(self, code: str, tenant: TenantContext) -> bool:
        return False


def _test_auth_enabled(settings: Settings) -> bool:
    return settings.app_env == "test" and settings.enable_test_auth


def get_token_verifier(
    settings: Annotated[Settings, Depends(get_request_settings)],
) -> TokenVerifier | None:
    """返回 Token 校验实现；生产环境恒为 None（认证尚未实现）。"""
    if _test_auth_enabled(settings):
        return TestOnlyIdentityVerifier()
    return None


def get_project_resolver(
    settings: Annotated[Settings, Depends(get_request_settings)],
) -> ProjectAccessResolver | None:
    if _test_auth_enabled(settings):
        return TestOnlyProjectAccessResolver()
    return None


def get_permission_resolver(
    settings: Annotated[Settings, Depends(get_request_settings)],
) -> PermissionResolver | None:
    if _test_auth_enabled(settings):
        return TestOnlyPermissionResolver()
    return None


async def require_authenticated_user(
    request: Request,
    verifier: Annotated[TokenVerifier | None, Depends(get_token_verifier)],
) -> AuthenticatedUser:
    """认证依赖：无凭据 401；有凭据但无校验实现 503。"""
    authorization = request.headers.get("Authorization", "")
    scheme, _, token = authorization.partition(" ")
    if not authorization or scheme.lower() != "bearer" or not token.strip():
        raise UnauthenticatedError("缺少有效的认证凭据")
    if verifier is None:
        raise AuthNotImplementedError("身份认证尚未实现，无法校验凭据")
    return await verifier.verify(token.strip())


async def require_tenant_context(
    user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
) -> TenantContext:
    """租户上下文依赖：认证用户缺少租户归属时返回 403。"""
    if not user.tenant_id:
        raise ForbiddenError("缺少租户上下文")
    return TenantContext(tenant_id=user.tenant_id, user=user)


async def require_project_scope(
    project_id: str,
    tenant: Annotated[TenantContext, Depends(require_tenant_context)],
    resolver: Annotated[ProjectAccessResolver | None, Depends(get_project_resolver)],
) -> ProjectScope:
    """项目范围依赖：需路由声明 ``{project_id}`` 路径参数。"""
    if resolver is None:
        raise AuthNotImplementedError("项目数据范围校验尚未实现")
    return await resolver.resolve(project_id, tenant)


def require_permission(code: str) -> Callable[..., Awaitable[TenantContext]]:
    """权限点依赖工厂：未配置权限实现 503，权限不足 403。"""

    async def dependency(
        tenant: Annotated[TenantContext, Depends(require_tenant_context)],
        resolver: Annotated[PermissionResolver | None, Depends(get_permission_resolver)],
    ) -> TenantContext:
        if resolver is None:
            raise AuthNotImplementedError(f"权限校验尚未实现：{code}")
        if not await resolver.has_permission(code, tenant):
            raise ForbiddenError(f"缺少权限：{code}")
        return tenant

    return dependency
