"""ARQ Worker 入口。

启动方式：arq app.main.WorkerSettings
"""

from __future__ import annotations

from arq.connections import RedisSettings

from app.logging_config import configure_logging
from app.settings import get_worker_settings
from app.tasks import infra_failing, infra_ping

_settings = get_worker_settings()
configure_logging(_settings.log_level)


class WorkerSettings:
    """ARQ 通过该类发现队列、任务与重试策略。"""

    functions = [infra_ping, infra_failing]
    redis_settings = RedisSettings.from_dsn(_settings.redis_url)
    queue_name = _settings.arq_queue_name
    max_tries = _settings.max_tries
    job_timeout = _settings.job_timeout_seconds
    keep_result = 3600
