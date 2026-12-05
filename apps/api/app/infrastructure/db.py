"""SQLAlchemy 2.x 异步引擎与会话工厂。

约束（见 docs/engineering/04_DATABASE_DESIGN.md）：
- 不使用全局共享 Session，每个请求独立会话、独立事务；
- 引擎在应用生命周期内单例，连接池显式配置；
- 关闭时统一释放连接资源。
P0-A 不定义任何业务 ORM 模型。
"""

from __future__ import annotations

from collections.abc import AsyncGenerator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)


def create_engine(database_url: str) -> AsyncEngine:
    return create_async_engine(
        database_url,
        pool_size=5,
        max_overflow=10,
        pool_pre_ping=True,
        pool_recycle=1800,
        echo=False,
    )


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI 依赖：每请求一个会话，结束自动关闭。"""
    from app.core.state import get_app_state

    async with get_app_state().session_factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


async def check_database(engine: AsyncEngine) -> None:
    """连通性检查；失败时抛出异常由健康检查路由捕获。"""
    async with engine.connect() as conn:
        await conn.execute(text("SELECT 1"))
