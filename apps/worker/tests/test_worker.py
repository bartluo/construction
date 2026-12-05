"""ARQ Worker 测试：任务函数直调 + 真实 Redis 入队消费。"""

from __future__ import annotations

import asyncio
import contextlib
import os
import uuid

import pytest
from arq import create_pool
from arq.connections import RedisSettings
from arq.worker import Worker

os.environ.setdefault("REDIS_URL", "redis://localhost:6390/0")

from app.tasks import infra_failing, infra_ping


async def test_infra_ping_function_directly() -> None:
    result = await infra_ping({"job_id": "direct-1"}, "hello")
    assert result == {"status": "done", "echo": "hello", "job_id": "direct-1"}


async def test_infra_failing_raises() -> None:
    with pytest.raises(RuntimeError, match="intentional failure"):
        await infra_failing({"job_id": "fail-1"})


async def test_job_enqueued_and_consumed_by_worker() -> None:
    """真实 Redis：入队后由 Worker 消费，任务结束回调触发优雅关闭。"""
    redis_settings = RedisSettings.from_dsn(os.environ["REDIS_URL"])
    pool = await create_pool(redis_settings)
    job_finished = asyncio.Event()

    async def on_job_end(_ctx: dict) -> None:
        job_finished.set()

    try:
        unique_id = f"p0a-{uuid.uuid4().hex}"
        job = await pool.enqueue_job("infra_ping", "roundtrip", _job_id=unique_id)
        assert job is not None

        worker = Worker(
            [infra_ping, infra_failing],
            redis_pool=pool,
            on_job_end=on_job_end,
            keep_result=3600,
        )
        worker_task = asyncio.create_task(worker.main())
        await asyncio.wait_for(job_finished.wait(), timeout=15)
        result = await job.result(timeout=10)
        assert result["status"] == "done"
        assert result["echo"] == "roundtrip"

        # arq Worker 为常驻进程，测试中通过取消任务停止，再关闭连接池
        worker_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await worker_task
    finally:
        # 对已关闭的连接做容错
        with contextlib.suppress(ConnectionError, RuntimeError):
            await pool.aclose()
