"""健康检查：/health 存活探针、/health/ready 就绪探针。

就绪检查真实探测 PostgreSQL 与 Redis；
响应不包含密码、连接串或内部堆栈。
"""

from __future__ import annotations

from fastapi import APIRouter, Response, status

from app import __version__
from app.core.config import get_settings
from app.core.state import get_app_state
from app.infrastructure.db import check_database
from app.infrastructure.redis_client import check_redis

router = APIRouter(tags=["health"])


@router.get("/health")
async def liveness() -> dict[str, str]:
    """存活探针：进程可服务即成功，不检查下游依赖。"""
    settings = get_settings()
    return {
        "status": "ok",
        "app": settings.app_name,
        "env": settings.app_env,
        "version": __version__,
    }


@router.get("/health/ready")
async def readiness(response: Response) -> dict[str, object]:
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

    return {
        "status": "ok" if overall_ok else "degraded",
        "dependencies": dependencies,
    }
