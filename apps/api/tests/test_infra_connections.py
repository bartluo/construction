"""真实 PostgreSQL / Redis 连通性集成测试（禁止 Mock）。"""

from __future__ import annotations

import redis.asyncio as redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import get_settings


async def test_real_postgresql_select_one() -> None:
    settings = get_settings()
    engine = create_async_engine(settings.database_url, pool_pre_ping=True)
    try:
        async with engine.connect() as conn:
            result = await conn.execute(text("SELECT version()"))
            version = result.scalar_one()
        assert "PostgreSQL 16" in version
    finally:
        await engine.dispose()


async def test_real_redis_ping_and_roundtrip() -> None:
    settings = get_settings()
    client = redis.from_url(settings.redis_url, decode_responses=True)
    try:
        assert await client.ping() is True
        await client.set("p0a:test:key", "ok", ex=30)
        assert await client.get("p0a:test:key") == "ok"
        await client.delete("p0a:test:key")
    finally:
        await client.aclose()
