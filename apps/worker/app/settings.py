"""Worker 独立配置，从环境变量读取。"""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class WorkerSettingsConfig(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../../.env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    redis_url: str = Field(..., description="Redis 连接串")
    arq_queue_name: str = Field(default="arq:construction-pm")
    log_level: str = Field(default="INFO")
    max_tries: int = Field(default=2)
    job_timeout_seconds: int = Field(default=60)


@lru_cache(maxsize=1)
def get_worker_settings() -> WorkerSettingsConfig:
    return WorkerSettingsConfig()
