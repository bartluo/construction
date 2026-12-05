"""配置加载与校验测试。"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_settings_load_from_env() -> None:
    settings = Settings()
    assert settings.app_env == "test"
    assert "postgresql+asyncpg" in settings.database_url
    assert settings.redis_url.startswith("redis://")
    assert settings.storage_backend == "local"


def test_cors_accepts_comma_separated_string() -> None:
    settings = Settings(
        DATABASE_URL="postgresql+asyncpg://u:p@localhost:5442/db",
        DATABASE_URL_SYNC="postgresql+psycopg://u:p@localhost:5442/db",
        REDIS_URL="redis://localhost:6390/0",
        CORS_ALLOWED_ORIGINS="http://a.example, http://b.example",
    )
    assert settings.cors_allowed_origins == ["http://a.example", "http://b.example"]


def test_invalid_app_env_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(
            APP_ENV="not-an-env",
            DATABASE_URL="postgresql+asyncpg://u:p@localhost:5442/db",
            DATABASE_URL_SYNC="postgresql+psycopg://u:p@localhost:5442/db",
            REDIS_URL="redis://localhost:6390/0",
        )


def test_required_database_url_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)
