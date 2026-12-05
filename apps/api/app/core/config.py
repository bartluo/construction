"""统一配置入口。

所有配置来自环境变量（本地开发由 .env 提供），敏感信息不允许硬编码。
缺少必要变量时 pydantic-settings 会在启动阶段直接抛出清晰的校验错误。
"""

from __future__ import annotations

import json
from functools import lru_cache
from typing import Annotated

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """应用配置。字段名与 .env.example 中的环境变量一一对应。"""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # 应用
    app_env: str = Field(default="development")
    app_name: str = Field(default="Construction PM")
    api_host: str = Field(default="0.0.0.0")
    api_port: int = Field(default=8010)
    log_level: str = Field(default="INFO")
    # NoDecode：禁止 pydantic-settings 把环境变量当 JSON 解析，统一由 validator 处理
    cors_allowed_origins: Annotated[list[str], NoDecode] = Field(default_factory=list)

    # 数据存储
    database_url: str = Field(..., description="异步 SQLAlchemy 数据库连接串")
    database_url_sync: str = Field(..., description="Alembic 同步数据库连接串")
    redis_url: str = Field(..., description="Redis 连接串，ARQ 与缓存共用")

    # 附件存储
    storage_backend: str = Field(default="local")
    storage_root: str = Field(default="./storage/data")

    @field_validator("app_env")
    @classmethod
    def _validate_env(cls, value: str) -> str:
        allowed = {"development", "test", "staging", "production"}
        if value not in allowed:
            raise ValueError(f"APP_ENV 必须是 {allowed} 之一，当前为: {value}")
        return value

    @field_validator("storage_backend")
    @classmethod
    def _validate_backend(cls, value: str) -> str:
        allowed = {"local", "minio"}
        if value not in allowed:
            raise ValueError(f"STORAGE_BACKEND 必须是 {allowed} 之一，当前为: {value}")
        return value

    @field_validator("cors_allowed_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        """允许用逗号分隔字符串或列表配置 CORS 来源。"""
        if isinstance(value, str):
            value = value.strip()
            if value.startswith("[") and value.endswith("]"):
                return json.loads(value)
            return [item.strip() for item in value.split(",") if item.strip()]
        return value


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """缓存单例配置，测试中可用 get_settings.cache_clear() 重置。"""
    # 字段由环境变量/.env 注入，mypy 无法识别 pydantic-settings 的填充机制
    return Settings()  # type: ignore[call-arg]
