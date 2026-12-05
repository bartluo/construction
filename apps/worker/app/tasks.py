"""基础设施验证任务。

P0-A 仅提供与业务无关的验证任务：
- infra_ping：验证任务可被提交、执行并返回结果；
- infra_failing：稳定失败，用于验证失败任务能被日志与 ARQ 重试机制识别。
二者都不读写任何业务数据。
"""

from __future__ import annotations

import logging

logger = logging.getLogger("construction_pm.worker.tasks")


async def infra_ping(ctx: dict, message: str = "ping") -> dict:
    """最小验证任务：记录开始与完成，回显入参。"""
    job_id = ctx.get("job_id", "-")
    logger.info("infra_ping started job_id=%s", job_id)
    result = {"status": "done", "echo": message, "job_id": job_id}
    logger.info("infra_ping finished job_id=%s", job_id)
    return result


async def infra_failing(ctx: dict) -> None:
    """稳定失败任务：异常会被 ARQ 捕获、记录并按 max_tries 重试。"""
    job_id = ctx.get("job_id", "-")
    logger.error("infra_failing triggered job_id=%s", job_id)
    raise RuntimeError("intentional failure for worker observability test")
