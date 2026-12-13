"""健康检查。

- ``GET /health/live``：进程存活探针，不检查下游依赖。
- ``GET /health/ready``：就绪探针，真实探测 PostgreSQL 与 Redis，任一失败返回 503。
- ``GET /health``：历史兼容别名，等价于存活探针，已标记 deprecated。

响应遵循统一成功信封，不包含密码、连接串或内部堆栈。
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request, Response, status

from app import __version__
from app.core.config import get_request_settings
from app.core.responses import build_envelope
from app.core.state import get_app_state
from app.infrastructure.db import check_database
from app.infrastructure.redis_client import check_redis

router = APIRouter(tags=["health"])


def _liveness_payload(request: Request) -> dict[str, str]:
    settings = get_request_settings(request)
    return {
        "status": "ok",
        "app": settings.app_name,
        "env": settings.app_env,
        "version": __version__,
    }


@router.get("/health/live")
async def liveness(request: Request) -> dict[str, Any]:
    """存活探针：进程可服务即成功，不检查下游依赖。"""
    return build_envelope(_liveness_payload(request))


@router.get("/health", deprecated=True)
async def liveness_compat(request: Request) -> dict[str, Any]:
    """历史兼容别名（等价 /health/live），保留以避免破坏已接入的调用方。"""
    return build_envelope(_liveness_payload(request))


@router.get("/health/ready")
async def readiness(response: Response) -> dict[str, Any]:
    """就绪探针：真实检查 PostgreSQL 与 Redis，任一失败返回 503。"""
    dependencies: dict[str, str] = {}
    overall_ok = True

    try:
        await check_database(get_app_state().engine)
        dependencies["postgresql"] = "ok"
    except Exception:
        dependencies["postgresql"] = "unavailable"
        overall_ok = False

    try:
        await check_redis(get_app_state().redis)
        dependencies["redis"] = "ok"
    except Exception:
        dependencies["redis"] = "unavailable"
        overall_ok = False

    if not overall_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return build_envelope(
        {
            "status": "ok" if overall_ok else "degraded",
            "dependencies": dependencies,
        }
    )
