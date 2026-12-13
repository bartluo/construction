"""首批九张业务表（P0-B1 已授权范围）。

来源：docs/engineering/04_DATABASE_DESIGN.md §4.2/§6.2/§6.5、05_DATA_DICTIONARY.md §1/§3.x。
迁移顺序（固定）：companies → users → roles → permissions → role_permissions
→ project_groups → projects → project_teams → user_roles。

设计边界：
- project_teams 不含 role_id（D-10 方案 A，FK-05 维持 REMOVED，编号不复用）。
- user_roles.supplier_id 可空且 P0 不建外键（SCOPE-OPEN-01）。
- user_roles 五列唯一键使用 NULLS NOT DISTINCT。
- 有效成员校验触发器（trg_user_roles_active_membership / trg_pt_leave_revoke）未批准，不在此实现。
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Computed,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Table,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.base import Base


class StandardColumns:
    """05 §1 通用字段（连接表除外）。"""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    created_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    updated_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)


class Company(Base, StandardColumns):
    """TENANT_ROOT：id 即 tenant_id。"""

    __tablename__ = "companies"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False, unique=True)
    short_name: Mapped[str | None] = mapped_column(String(50), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'active'"))
    tax_no: Mapped[str | None] = mapped_column(String(50), nullable=True, unique=True)
    contact_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    contact_phone: Mapped[str | None] = mapped_column(String(30), nullable=True)


class User(Base, StandardColumns):
    """TENANT_LEVEL：P0 仅 internal 用户，无 supplier_id。"""

    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("companies.id", name="fk_users_tenant_id"), nullable=False
    )
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    display_name: Mapped[str] = mapped_column(String(100), nullable=False)
    user_type: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'internal'")
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)

    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_users_tenant_id"),
        UniqueConstraint("tenant_id", "email", name="uq_users_tenant_email"),
        CheckConstraint("user_type IN ('internal')", name="user_type"),
    )


class Role(Base, StandardColumns):
    """TENANT_LEVEL：角色（user_roles / role_permissions 引用来源）。"""

    __tablename__ = "roles"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("companies.id", name="fk_roles_tenant_id"), nullable=False
    )
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    scope_type: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'active'"))

    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_roles_tenant_id"),
        UniqueConstraint("tenant_id", "code", name="uq_roles_tenant_code"),
        CheckConstraint("scope_type IN ('company', 'project', 'supplier')", name="scope_type"),
    )


class Permission(Base, StandardColumns):
    """GLOBAL_REFERENCE：权限点全局共享，无 tenant_id。"""

    __tablename__ = "permissions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    code: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    module: Mapped[str] = mapped_column(String(50), nullable=False)
    resource: Mapped[str] = mapped_column(String(100), nullable=False)
    action: Mapped[str] = mapped_column(String(30), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'active'"))


class RolePermission(Base):
    """CONNECTION_TABLE：联合主键 (tenant_id, role_id, permission_id)。"""

    __tablename__ = "role_permissions"

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, nullable=False
    )
    role_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, nullable=False)
    permission_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, nullable=False
    )

    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "role_id"],
            ["roles.tenant_id", "roles.id"],
            name="fk_role_permissions_role",
        ),
        ForeignKeyConstraint(
            ["permission_id"],
            ["permissions.id"],
            name="fk_role_permissions_permission",
        ),
        Index("ix_role_permissions_permission_id", "permission_id"),
    )


class ProjectGroup(Base, StandardColumns):
    """TENANT_LEVEL：项目组。"""

    __tablename__ = "project_groups"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("companies.id", name="fk_project_groups_tenant_id"),
        nullable=False,
    )
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    manager_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'active'"))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_pgroups_tenant_id"),
        UniqueConstraint("tenant_id", "code", name="uq_pgroups_tenant_code"),
        ForeignKeyConstraint(
            ["tenant_id", "manager_id"],
            ["users.tenant_id", "users.id"],
            name="fk_pgroups_manager",
        ),
    )


class Project(Base, StandardColumns):
    """PROJECT_LEVEL：project_id 为生成列（= id）。"""

    __tablename__ = "projects"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("companies.id", name="fk_projects_tenant_id"), nullable=False
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), Computed("id", persisted=True), nullable=False
    )
    group_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    contract_amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    planned_end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    actual_end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    project_manager_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)

    __table_args__ = (
        UniqueConstraint("tenant_id", "project_id", name="uq_projects_tenant_project"),
        UniqueConstraint("tenant_id", "code", name="uq_projects_tenant_code"),
        ForeignKeyConstraint(
            ["tenant_id", "group_id"],
            ["project_groups.tenant_id", "project_groups.id"],
            name="fk_projects_group",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "project_manager_id"],
            ["users.tenant_id", "users.id"],
            name="fk_projects_manager",
        ),
    )


project_teams = Table(
    "project_teams",
    Base.metadata,
    Column("tenant_id", UUID(as_uuid=True), nullable=False),
    Column("project_id", UUID(as_uuid=True), nullable=False),
    Column("user_id", UUID(as_uuid=True), nullable=False),
    Column("joined_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("left_at", DateTime(timezone=True), nullable=True),
    Column("is_owner", Boolean, nullable=False, server_default=text("false")),
    ForeignKeyConstraint(
        ["tenant_id", "project_id"],
        ["projects.tenant_id", "projects.project_id"],
        name="fk_project_teams_project",
    ),
    ForeignKeyConstraint(
        ["tenant_id", "user_id"],
        ["users.tenant_id", "users.id"],
        name="fk_project_teams_user",
    ),
    Index(
        "uq_pt_active",
        "tenant_id",
        "project_id",
        "user_id",
        unique=True,
        postgresql_where=text("left_at IS NULL"),
    ),
    comment="CONNECTION_TABLE：项目任职关系（无 role_id；无代理主键，由 uq_pt_active 约束）",
)

user_roles = Table(
    "user_roles",
    Base.metadata,
    Column("tenant_id", UUID(as_uuid=True), nullable=False),
    Column("user_id", UUID(as_uuid=True), nullable=False),
    Column("role_id", UUID(as_uuid=True), nullable=False),
    Column("project_id", UUID(as_uuid=True), nullable=True),
    Column("supplier_id", UUID(as_uuid=True), nullable=True),
    Column("scope_start", DateTime(timezone=True), nullable=True),
    Column("scope_end", DateTime(timezone=True), nullable=True),
    Column("granted_by", UUID(as_uuid=True), nullable=True),
    Column("revoked_at", DateTime(timezone=True), nullable=True),
    ForeignKeyConstraint(
        ["tenant_id", "user_id"],
        ["users.tenant_id", "users.id"],
        name="fk_user_roles_user",
    ),
    ForeignKeyConstraint(
        ["tenant_id", "role_id"],
        ["roles.tenant_id", "roles.id"],
        name="fk_user_roles_role",
    ),
    ForeignKeyConstraint(
        ["tenant_id", "project_id"],
        ["projects.tenant_id", "projects.project_id"],
        name="fk_user_roles_project",
    ),
    Index(
        "uq_user_roles_grant",
        "tenant_id",
        "user_id",
        "role_id",
        "project_id",
        "supplier_id",
        unique=True,
        postgresql_nulls_not_distinct=True,
    ),
    comment="CONNECTION_TABLE：角色授权关系（supplier_id P0 可空且无外键，SCOPE-OPEN-01）",
)
