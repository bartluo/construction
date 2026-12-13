"""SQLAlchemy 2.0 声明基类与约束命名规范。

约束命名规范与 docs/engineering/04_DATABASE_DESIGN.md 的 uq_/fk_/ck_/ix_ 前缀保持一致；
显式命名的约束以模型中的 name 为准，命名规范仅用于未显式命名的情况。
"""

from __future__ import annotations

from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase

NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_name)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """首批九张业务表的声明基类（Alembic target_metadata 来源）。"""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)
