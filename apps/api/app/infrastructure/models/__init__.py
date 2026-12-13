"""ORM 模型汇聚入口（Alembic target_metadata 使用）。"""

from __future__ import annotations

from app.infrastructure.base import Base
from app.infrastructure.models.core import (
    Company,
    Permission,
    Project,
    ProjectGroup,
    Role,
    RolePermission,
    User,
    project_teams,
    user_roles,
)

__all__ = [
    "Base",
    "Company",
    "Permission",
    "Project",
    "ProjectGroup",
    "Role",
    "RolePermission",
    "User",
    "project_teams",
    "user_roles",
]
