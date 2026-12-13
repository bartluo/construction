"""环境配置边界测试：缺失/非法配置与生产环境安全约束。"""

from __future__ import annotations

import os

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def _kwargs(**overrides: str) -> dict[str, str]:
    base = {
        "DATABASE_URL": os.environ["DATABASE_URL"],
        "DATABASE_URL_SYNC": os.environ["DATABASE_URL_SYNC"],
        "REDIS_URL": os.environ["REDIS_URL"],
        "STORAGE_BACKEND": "local",
        "STORAGE_ROOT": os.environ["STORAGE_ROOT"],
    }
    base.update(overrides)
    return base


def test_missing_required_redis_url(monkeypatch: pytest.MonkeyPatch) -> None:
    kwargs = {k: v for k, v in _kwargs().items() if k != "REDIS_URL"}
    monkeypatch.delenv("REDIS_URL", raising=False)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **kwargs)


def test_production_requires_explicit_cors() -> None:
    with pytest.raises(ValidationError, match="CORS_ALLOWED_ORIGINS"):
        Settings(**_kwargs(APP_ENV="production", CORS_ALLOWED_ORIGINS=""))


def test_production_rejects_wildcard_cors() -> None:
    with pytest.raises(ValidationError, match="通配符"):
        Settings(**_kwargs(APP_ENV="production", CORS_ALLOWED_ORIGINS="*"))


def test_production_rejects_test_identity() -> None:
    with pytest.raises(ValidationError, match="ENABLE_TEST_AUTH"):
        Settings(
            **_kwargs(
                APP_ENV="production",
                CORS_ALLOWED_ORIGINS="https://pm.example.com",
                ENABLE_TEST_AUTH="true",
            )
        )


def test_test_identity_rejected_outside_test_env() -> None:
    with pytest.raises(ValidationError, match="ENABLE_TEST_AUTH"):
        Settings(**_kwargs(APP_ENV="development", ENABLE_TEST_AUTH="true"))


def test_production_valid_config_accepted() -> None:
    settings = Settings(
        **_kwargs(APP_ENV="production", CORS_ALLOWED_ORIGINS="https://pm.example.com")
    )
    assert settings.app_env == "production"
    assert settings.cors_allowed_origins == ["https://pm.example.com"]
    assert settings.enable_test_auth is False


def test_development_defaults_are_safe() -> None:
    settings = Settings(**_kwargs(APP_ENV="development", CORS_ALLOWED_ORIGINS=""))
    assert settings.enable_test_auth is False
    assert settings.cors_allowed_origins == []
