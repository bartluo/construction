"""Redis 异步客户端单例与连通性检查。"""

from __future__ import annotations

import redis.asyncio as redis


def create_redis_client(redis_url: str) -> redis.Redis:
    # decode_responses=True 让健康检查拿到字符串，业务键统一 UTF-8
    return redis.from_url(
        redis_url,
        decode_responses=True,
        socket_connect_timeout=5,
        socket_timeout=5,
        health_check_interval=30,
    )


async def check_redis(client: redis.Redis) -> None:
    pong = await client.ping()
    if pong is not True:
        raise RuntimeError("Redis PING 未返回 PONG")
