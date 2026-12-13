"""pytest 公共夹具。

环境变量在导入应用前注入，保证没有 .env 时测试仍指向本地 Docker 服务；
数据库与 Redis 集成测试必须连接真实服务，不允许 Mock。
"""

from __future__ import annotations

import os
from pathlib import Path

# 顶部先行设置：对应 docker-compose.yml 中暴露的本地开发端口
os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+asyncpg://construction:construction_pwd@localhost:5442/construction_pm",
)
os.environ.setdefault(
    "DATABASE_URL_SYNC",
    "postgresql+psycopg://construction:construction_pwd@localhost:5442/construction_pm",
)
os.environ.setdefault("REDIS_URL", "redis://localhost:6390/0")
os.environ.setdefault("STORAGE_BACKEND", "local")
os.environ.setdefault("STORAGE_ROOT", str(Path(__file__).parent / "_test_storage"))
os.environ.setdefault("CORS_ALLOWED_ORIGINS", "http://localhost:3010")

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app


@pytest.fixture(scope="session")
def client() -> TestClient:
    """同步测试客户端；with 语句负责触发 lifespan（建连/释放）。"""
    get_settings.cache_clear()
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client
