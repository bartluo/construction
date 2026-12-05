"""进程级应用状态容器，拆出独立模块以避免 main 与路由层循环导入。"""

from __future__ import annotations

from dataclasses import dataclass

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.infrastructure.storage.base import StorageInterface


@dataclass
class AppState:
    """应用级单例资源：引擎、会话工厂、Redis 客户端与存储适配器。"""

    settings: Settings
    engine: AsyncEngine
    session_factory: async_sessionmaker[AsyncSession]
    redis: Redis
    storage: StorageInterface


class StateHolder:
    """可变状态容器。

    各模块通过 ``state_holder.current`` 访问运行态资源，
    避免 ``from ... import app_state`` 后在 lifespan 中重绑定失效的问题。
    """

    def __init__(self) -> None:
        self.current: AppState | None = None


# 进程级单例容器，在 lifespan 中填充 current
state_holder = StateHolder()


def get_app_state() -> AppState:
    """获取当前应用状态；lifespan 未完成时给出明确错误。"""
    if state_holder.current is None:
        raise RuntimeError("应用尚未完成启动：AppState 未初始化")
    return state_holder.current
