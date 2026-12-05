"""Alembic 运行环境。

P0-A 只建立可运行的空迁移框架：
- URL 从环境变量读取，不写入密码；
- target_metadata 为 None（尚无业务 ORM 模型），后续阶段再注册。
"""

from __future__ import annotations

import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# P0-A：无业务模型；P0-B 起在此汇聚各模块 metadata
target_metadata = None


def _database_url() -> str:
    # 迁移工具独立读取同步连接串，避免强制依赖完整应用配置（Redis 等）
    url = os.environ.get("DATABASE_URL_SYNC")
    if not url:
        raise RuntimeError("缺少环境变量 DATABASE_URL_SYNC，无法执行 Alembic 迁移")
    return url


def run_migrations_offline() -> None:
    context.configure(
        url=_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    section = config.get_section(config.config_ini_section, {})
    section["sqlalchemy.url"] = _database_url()
    connectable = engine_from_config(
        section,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
