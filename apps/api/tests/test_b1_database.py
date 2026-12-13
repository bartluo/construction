"""P0-B1 数据库实施验证（真实 PostgreSQL 16，不允许 SQLite/Mock）。

覆盖：九表结构、RLS 租户隔离、无上下文 fail-closed、跨租户 0 行、
cp_app 权限边界、唯一约束与并发、Alembic upgrade/downgrade 循环。

授权依据：docs/decision/20261213/B1_IMPLEMENTATION_AUTHORIZATION_001.md
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import psycopg
import pytest
from psycopg import sql
from sqlalchemy import text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

API_DIR = Path(__file__).resolve().parents[1]

APP_PASSWORD = "b1_test_app_pwd"
BOOTSTRAP_SECRET = "b1-test-bootstrap-secret"

NINE_TABLES = [
    "companies",
    "users",
    "roles",
    "permissions",
    "role_permissions",
    "project_groups",
    "projects",
    "project_teams",
    "user_roles",
]


def _base_url() -> URL:
    return make_url(os.environ["DATABASE_URL_SYNC"])


def _connect(dbname: str) -> psycopg.Connection[Any]:
    url = _base_url()
    return psycopg.connect(
        host=url.host,
        port=url.port,
        user=url.username,
        password=url.password,
        dbname=dbname,
        autocommit=True,
    )


def _run_alembic(action: str, sync_url: str, cwd: Path) -> None:
    env = os.environ.copy()
    env["DATABASE_URL_SYNC"] = sync_url
    result = subprocess.run(
        [sys.executable, "-m", "alembic", *action.split()],
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise AssertionError(
            f"alembic {action} 失败:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
        )


def _create_database(name: str) -> None:
    with _connect("postgres") as conn:
        conn.execute(f'CREATE DATABASE "{name}"')


def _drop_database(name: str) -> None:
    with _connect("postgres") as conn:
        conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


def _sync_url(dbname: str) -> str:
    return _base_url().set(database=dbname).render_as_string(hide_password=False)


def _async_url(dbname: str, user: str | None = None, password: str | None = None) -> URL:
    url = _base_url().set(drivername="postgresql+asyncpg", database=dbname)
    if user is not None:
        url = url.set(username=user, password=password)
    return url


@pytest.fixture(scope="session")
def b1_template() -> Iterator[str]:
    """用真实 PostgreSQL 跑一次迁移，得到一个可克隆的模板库（每测试隔离克隆）。"""
    name = f"construction_pm_b1tmpl_{uuid.uuid4().hex[:8]}"
    _create_database(name)
    try:
        _run_alembic("upgrade head", _sync_url(name), API_DIR)
        with _connect(name) as conn:
            conn.execute(
                sql.SQL("ALTER ROLE cp_app LOGIN PASSWORD {}").format(sql.Literal(APP_PASSWORD))
            )
            conn.execute(
                "INSERT INTO security.app_context_secrets (role_name, secret_hash) "
                "VALUES ('cp_app', security.digest(%s, 'sha256'))",
                (BOOTSTRAP_SECRET,),
            )
        yield name
    finally:
        _drop_database(name)


@pytest.fixture()
def b1_db(b1_template: str) -> Iterator[dict[str, Any]]:
    """每个测试克隆模板库，保证彼此数据隔离。"""
    name = f"construction_pm_b1test_{uuid.uuid4().hex[:8]}"
    with _connect("postgres") as conn:
        conn.execute(f'CREATE DATABASE "{name}" TEMPLATE "{b1_template}"')
    try:
        yield {"name": name, "sync_url": _sync_url(name)}
    finally:
        _drop_database(name)


def _engine(dbname: str, user: str | None = None, password: str | None = None) -> AsyncEngine:
    return create_async_engine(_async_url(dbname, user, password), poolclass=None)


class Seed:
    """一次测试所需的最小租户/项目数据。"""

    def __init__(self) -> None:
        self.tenant_a = uuid.uuid4()
        self.tenant_b = uuid.uuid4()
        self.user_a1 = uuid.uuid4()
        self.user_a2 = uuid.uuid4()
        self.user_b1 = uuid.uuid4()
        self.role_a = uuid.uuid4()
        self.perm = uuid.uuid4()
        self.group_a = uuid.uuid4()
        self.project_a1 = uuid.uuid4()
        self.project_a2 = uuid.uuid4()
        self.project_b1 = uuid.uuid4()

    async def apply(self, engine: AsyncEngine) -> None:
        now_actor = str(self.user_a1)
        async with engine.begin() as conn:
            for tenant, name in ((self.tenant_a, "租户A"), (self.tenant_b, "租户B")):
                await conn.execute(
                    text(
                        "INSERT INTO companies (id, name, created_by, updated_by) "
                        "VALUES (:id, :name, :actor, :actor)"
                    ),
                    {"id": tenant, "name": f"{name}-{tenant}", "actor": now_actor},
                )
            users = (
                (self.user_a1, self.tenant_a, "a1"),
                (self.user_a2, self.tenant_a, "a2"),
                (self.user_b1, self.tenant_b, "b1"),
            )
            for user_id, tenant_id, tag in users:
                await conn.execute(
                    text(
                        "INSERT INTO users (id, tenant_id, email, display_name, status, "
                        "created_by, updated_by) VALUES (:id, :tid, :email, :name, 'active', :actor, :actor)"
                    ),
                    {
                        "id": user_id,
                        "tid": tenant_id,
                        "email": f"{tag}-{user_id}@example.com",
                        "name": f"user-{tag}",
                        "actor": user_id,
                    },
                )
            await conn.execute(
                text(
                    "INSERT INTO roles (id, tenant_id, code, name, scope_type, created_by, updated_by) "
                    "VALUES (:id, :tid, :code, :name, 'project', :actor, :actor)"
                ),
                {
                    "id": self.role_a,
                    "tid": self.tenant_a,
                    "code": f"pm-{self.role_a}",
                    "name": "项目经理",
                    "actor": now_actor,
                },
            )
            await conn.execute(
                text(
                    "INSERT INTO permissions (id, code, module, resource, action, name, created_by, updated_by) "
                    "VALUES (:id, :code, 'core', 'project', 'read', '项目读取', :actor, :actor)"
                ),
                {"id": self.perm, "code": f"core:project:read:{self.perm}", "actor": now_actor},
            )
            await conn.execute(
                text(
                    "INSERT INTO project_groups (id, tenant_id, code, name, manager_id, created_by, updated_by) "
                    "VALUES (:id, :tid, :code, :name, :manager, :actor, :actor)"
                ),
                {
                    "id": self.group_a,
                    "tid": self.tenant_a,
                    "code": f"grp-{self.group_a}",
                    "name": "项目组A",
                    "manager": self.user_a1,
                    "actor": now_actor,
                },
            )
            projects = (
                (self.project_a1, self.tenant_a, "p-a1"),
                (self.project_a2, self.tenant_a, "p-a2"),
                (self.project_b1, self.tenant_b, "p-b1"),
            )
            for project_id, tenant_id, code in projects:
                await conn.execute(
                    text(
                        "INSERT INTO projects (id, tenant_id, group_id, code, name, status, "
                        "project_manager_id, created_by, updated_by) "
                        "VALUES (:id, :tid, :grp, :code, :name, 'active', :pm, :actor, :actor)"
                    ),
                    {
                        "id": project_id,
                        "tid": tenant_id,
                        "grp": self.group_a if tenant_id == self.tenant_a else None,
                        "code": f"{code}-{project_id}",
                        "name": code,
                        "pm": self.user_a1 if tenant_id == self.tenant_a else self.user_b1,
                        "actor": now_actor,
                    },
                )
            for project_id, user_id in (
                (self.project_a1, self.user_a1),
                (self.project_a2, self.user_a2),
            ):
                await conn.execute(
                    text(
                        "INSERT INTO project_teams (tenant_id, project_id, user_id, is_owner) "
                        "VALUES (:tid, :pid, :uid, true)"
                    ),
                    {"tid": self.tenant_a, "pid": project_id, "uid": user_id},
                )


async def _open_context_in_tx(
    conn: Any, tenant_id: uuid.UUID, user_id: uuid.UUID, scope: list[uuid.UUID]
) -> None:
    """在既有事务内签发上下文并写入 app.context_token（同一 xact_id）。"""
    token = await conn.scalar(
        text("SELECT public.fn_context_open(:secret, :tenant, :user, :scope, 'member')"),
        {"secret": BOOTSTRAP_SECRET, "tenant": tenant_id, "user": user_id, "scope": scope},
    )
    await conn.execute(text("SELECT set_config('app.context_token', :t, true)"), {"t": str(token)})


@pytest.mark.asyncio
async def test_nine_tables_and_migration_version(b1_db: dict[str, Any]) -> None:
    engine = _engine(b1_db["name"])
    try:
        async with engine.connect() as conn:
            rows = (
                (
                    await conn.execute(
                        text(
                            "SELECT tablename FROM pg_tables WHERE schemaname = 'public' "
                            "AND tablename <> 'alembic_version'"
                        )
                    )
                )
                .scalars()
                .all()
            )
            assert sorted(rows) == sorted(NINE_TABLES), rows
            version = await conn.scalar(text("SELECT version_num FROM alembic_version"))
            assert version == "b1_0001_core"
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_project_teams_has_no_role_id_and_no_fk05(b1_db: dict[str, Any]) -> None:
    engine = _engine(b1_db["name"])
    try:
        async with engine.connect() as conn:
            columns = (
                (
                    await conn.execute(
                        text(
                            "SELECT column_name FROM information_schema.columns "
                            "WHERE table_schema = 'public' AND table_name = 'project_teams'"
                        )
                    )
                )
                .scalars()
                .all()
            )
            assert "role_id" not in columns
            fk_to_roles = await conn.scalar(
                text(
                    "SELECT count(*) FROM information_schema.constraint_column_usage c "
                    "JOIN information_schema.table_constraints t "
                    "  ON t.constraint_name = c.constraint_name AND t.constraint_schema = c.constraint_schema "
                    "WHERE t.constraint_type = 'FOREIGN KEY' AND t.table_name = 'project_teams' "
                    "  AND c.table_name = 'roles'"
                )
            )
            assert fk_to_roles == 0
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_constraints_and_generated_column(b1_db: dict[str, Any]) -> None:
    engine = _engine(b1_db["name"])
    try:
        async with engine.connect() as conn:
            partial = await conn.scalar(
                text(
                    "SELECT indexdef FROM pg_indexes WHERE schemaname = 'public' "
                    "AND indexname = 'uq_pt_active'"
                )
            )
            assert partial is not None and "WHERE (left_at IS NULL)" in partial

            nulls_not_distinct = await conn.scalar(
                text(
                    "SELECT i.indnullsnotdistinct FROM pg_index i "
                    "JOIN pg_class c ON c.oid = i.indexrelid "
                    "WHERE c.relname = 'uq_user_roles_grant'"
                )
            )
            assert nulls_not_distinct is True

            generated = await conn.scalar(
                text(
                    "SELECT attgenerated FROM pg_attribute WHERE attrelid = 'public.projects'::regclass "
                    "AND attname = 'project_id'"
                )
            )
            assert generated == b"s"

            fk_names = (
                (
                    await conn.execute(
                        text(
                            "SELECT conname FROM pg_constraint WHERE contype = 'f' "
                            "AND conrelid IN ('public.projects'::regclass, 'public.project_teams'::regclass, "
                            "'public.user_roles'::regclass, 'public.role_permissions'::regclass)"
                        )
                    )
                )
                .scalars()
                .all()
            )
            for expected in (
                "fk_projects_group",
                "fk_projects_manager",
                "fk_project_teams_project",
                "fk_project_teams_user",
                "fk_user_roles_user",
                "fk_user_roles_role",
                "fk_user_roles_project",
                "fk_role_permissions_role",
                "fk_role_permissions_permission",
            ):
                assert expected in fk_names, (expected, fk_names)
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_rls_enabled_and_forced(b1_db: dict[str, Any]) -> None:
    engine = _engine(b1_db["name"])
    try:
        async with engine.connect() as conn:
            rows = (
                await conn.execute(
                    text(
                        "SELECT relname, relrowsecurity, relforcerowsecurity FROM pg_class "
                        "WHERE relnamespace = 'public'::regnamespace AND relkind = 'r' "
                        "AND relname = ANY(:names)"
                    ),
                    {"names": NINE_TABLES},
                )
            ).all()
            assert len(rows) == 9
            for relname, enabled, forced in rows:
                assert enabled is True, relname
                assert forced is True, relname
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_cp_app_privileges_boundary(b1_db: dict[str, Any]) -> None:
    engine = _engine(b1_db["name"])
    try:
        async with engine.connect() as conn:
            bypass = await conn.scalar(
                text("SELECT rolbypassrls FROM pg_roles WHERE rolname = 'cp_app'")
            )
            assert bypass is False
            superuser = await conn.scalar(
                text("SELECT rolsuper FROM pg_roles WHERE rolname = 'cp_app'")
            )
            assert superuser is False

            assert (
                await conn.scalar(
                    text("SELECT has_table_privilege('cp_app', 'public.companies', 'SELECT')")
                )
                is True
            )
            assert (
                await conn.scalar(
                    text("SELECT has_table_privilege('cp_app', 'public.companies', 'INSERT')")
                )
                is False
            )
            assert (
                await conn.scalar(
                    text("SELECT has_table_privilege('cp_app', 'public.permissions', 'UPDATE')")
                )
                is False
            )
            assert (
                await conn.scalar(
                    text("SELECT has_table_privilege('cp_app', 'public.users', 'SELECT')")
                )
                is True
            )
            assert (
                await conn.scalar(
                    text("SELECT has_table_privilege('cp_app', 'public.users', 'DELETE')")
                )
                is True
            )
            assert (
                await conn.scalar(
                    text("SELECT has_table_privilege('cp_app', 'public.users', 'TRUNCATE')")
                )
                is False
            )
            assert (
                await conn.scalar(
                    text("SELECT has_table_privilege('cp_app', 'public.users', 'REFERENCES')")
                )
                is False
            )

            owner_is_migration = await conn.scalar(
                text(
                    "SELECT pg_get_userbyid(relowner) = 'cp_migration' FROM pg_class "
                    "WHERE relname = 'users' AND relkind = 'r'"
                )
            )
            assert owner_is_migration is True
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_tenant_isolation(b1_db: dict[str, Any]) -> None:
    seed = Seed()
    admin = _engine(b1_db["name"])
    app = _engine(b1_db["name"], "cp_app", APP_PASSWORD)
    try:
        await seed.apply(admin)
        async with app.begin() as conn:
            await _open_context_in_tx(conn, seed.tenant_a, seed.user_a1, [seed.project_a1])
            users = (await conn.execute(text("SELECT id FROM users"))).scalars().all()
            assert set(users) == {seed.user_a1, seed.user_a2}
            assert seed.user_b1 not in users
            roles = (await conn.execute(text("SELECT id FROM roles"))).scalars().all()
            assert roles == [seed.role_a]
            companies = (await conn.execute(text("SELECT id FROM companies"))).scalars().all()
            assert companies == [seed.tenant_a]
            projects = (await conn.execute(text("SELECT id FROM projects"))).scalars().all()
            assert projects == [seed.project_a1]
            teams = (
                (await conn.execute(text("SELECT project_id FROM project_teams"))).scalars().all()
            )
            assert teams == [seed.project_a1]
    finally:
        await app.dispose()
        await admin.dispose()


@pytest.mark.asyncio
async def test_fail_closed_without_context(b1_db: dict[str, Any]) -> None:
    seed = Seed()
    admin = _engine(b1_db["name"])
    app = _engine(b1_db["name"], "cp_app", APP_PASSWORD)
    try:
        await seed.apply(admin)
        async with app.connect() as conn:
            for table in NINE_TABLES:
                count = await conn.scalar(text(f"SELECT count(*) FROM {table}"))
                if table == "permissions":
                    # permissions 是 GLOBAL_REFERENCE：策略 USING (true)，无上下文也可见
                    continue
                assert count == 0, table
    finally:
        await app.dispose()
        await admin.dispose()


@pytest.mark.asyncio
async def test_cross_tenant_and_empty_scope_return_zero_rows(b1_db: dict[str, Any]) -> None:
    seed = Seed()
    admin = _engine(b1_db["name"])
    app = _engine(b1_db["name"], "cp_app", APP_PASSWORD)
    try:
        await seed.apply(admin)
        async with app.begin() as conn:
            await _open_context_in_tx(conn, seed.tenant_a, seed.user_a1, [])
            count_b = await conn.scalar(
                text("SELECT count(*) FROM users WHERE tenant_id = :tid"), {"tid": seed.tenant_b}
            )
            assert count_b == 0
            projects = (await conn.execute(text("SELECT id FROM projects"))).scalars().all()
            assert projects == []
            teams = await conn.scalar(text("SELECT count(*) FROM project_teams"))
            assert teams == 0
    finally:
        await app.dispose()
        await admin.dispose()


@pytest.mark.asyncio
async def test_cp_app_cannot_write_companies_or_permissions(b1_db: dict[str, Any]) -> None:
    seed = Seed()
    admin = _engine(b1_db["name"])
    app = _engine(b1_db["name"], "cp_app", APP_PASSWORD)
    try:
        await seed.apply(admin)
        async with app.begin() as conn:
            await _open_context_in_tx(conn, seed.tenant_a, seed.user_a1, [seed.project_a1])
            with pytest.raises(Exception) as company_error:
                await conn.execute(
                    text(
                        "INSERT INTO companies (id, name, created_by, updated_by) "
                        "VALUES (:id, :name, :actor, :actor)"
                    ),
                    {"id": uuid.uuid4(), "name": f"x-{uuid.uuid4()}", "actor": seed.user_a1},
                )
            assert "permission denied" in str(company_error.value).lower()
        async with app.begin() as conn:
            with pytest.raises(Exception) as perm_error:
                await conn.execute(
                    text("UPDATE permissions SET name = 'hacked' WHERE id = :id"),
                    {"id": seed.perm},
                )
            assert "permission denied" in str(perm_error.value).lower()
    finally:
        await app.dispose()
        await admin.dispose()


@pytest.mark.asyncio
async def test_invalid_bootstrap_secret_rejected(b1_db: dict[str, Any]) -> None:
    app = _engine(b1_db["name"], "cp_app", APP_PASSWORD)
    try:
        async with app.begin() as conn:
            with pytest.raises(Exception) as error:
                await conn.execute(
                    text(
                        "SELECT public.fn_context_open('wrong-secret', :tenant, :user, '{}', 'member')"
                    ),
                    {"tenant": uuid.uuid4(), "user": uuid.uuid4()},
                )
            assert "引导密钥无效" in str(error.value)
    finally:
        await app.dispose()


@pytest.mark.asyncio
async def test_unique_constraint_users_email(b1_db: dict[str, Any]) -> None:
    seed = Seed()
    admin = _engine(b1_db["name"])
    try:
        await seed.apply(admin)
        async with admin.begin() as conn:
            with pytest.raises(Exception) as error:
                await conn.execute(
                    text(
                        "INSERT INTO users (id, tenant_id, email, display_name, status, "
                        "created_by, updated_by) VALUES (:id, :tid, :email, 'dup', 'active', :id, :id)"
                    ),
                    {
                        "id": uuid.uuid4(),
                        "tid": seed.tenant_a,
                        "email": f"a1-{seed.user_a1}@example.com",
                    },
                )
            assert "uq_users_tenant_email" in str(error.value)
    finally:
        await admin.dispose()


@pytest.mark.asyncio
async def test_user_roles_unique_nulls_not_distinct(b1_db: dict[str, Any]) -> None:
    seed = Seed()
    admin = _engine(b1_db["name"])
    try:
        await seed.apply(admin)
        insert = text(
            "INSERT INTO user_roles (tenant_id, user_id, role_id, project_id, supplier_id) "
            "VALUES (:tid, :uid, :rid, NULL, NULL)"
        )
        params = {"tid": seed.tenant_a, "uid": seed.user_a1, "rid": seed.role_a}
        async with admin.begin() as conn:
            await conn.execute(insert, params)
        async with admin.begin() as conn:
            with pytest.raises(Exception) as error:
                await conn.execute(insert, params)
            assert "uq_user_roles_grant" in str(error.value)
    finally:
        await admin.dispose()


@pytest.mark.asyncio
async def test_concurrent_active_membership_unique(b1_db: dict[str, Any]) -> None:
    seed = Seed()
    admin = _engine(b1_db["name"])
    try:
        await seed.apply(admin)
        params = {"tid": seed.tenant_a, "pid": seed.project_a1, "uid": seed.user_a2}
        # seed 已为 (project_a1, user_a1) 建了一条有效成员；此处用 user_a2 制造冲突
        # （project_a1, user_a2 尚无有效任职），两个并发事务同时插入同一条有效任职。

        async def attempt(delay: float) -> bool:
            async with admin.begin() as conn:
                await asyncio.sleep(delay)
                await conn.execute(
                    text(
                        "INSERT INTO project_teams (tenant_id, project_id, user_id) "
                        "VALUES (:tid, :pid, :uid)"
                    ),
                    params,
                )
            return True

        results = await asyncio.gather(attempt(0.0), attempt(0.2), return_exceptions=True)
        failures = [r for r in results if isinstance(r, BaseException)]
        assert len(failures) == 1, results
        assert "uq_pt_active" in str(failures[0])
    finally:
        await admin.dispose()


@pytest.mark.asyncio
async def test_migration_downgrade_upgrade_cycle(b1_db: dict[str, Any]) -> None:
    scratch = f"construction_pm_b1cycle_{uuid.uuid4().hex[:8]}"
    _create_database(scratch)
    try:
        sync_url = _sync_url(scratch)
        _run_alembic("upgrade head", sync_url, API_DIR)
        _run_alembic("downgrade base", sync_url, API_DIR)
        with _connect(scratch) as conn:
            remaining = conn.execute(
                "SELECT count(*) FROM pg_tables WHERE schemaname = 'public' AND tablename <> 'alembic_version'"
            ).fetchone()
            assert remaining is not None and remaining[0] == 0
            funcs = conn.execute(
                "SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace "
                "WHERE n.nspname IN ('public', 'security') "
                "AND p.proname LIKE 'fn_%'"
            ).fetchone()
            assert funcs is not None and funcs[0] == 0
        _run_alembic("upgrade head", sync_url, API_DIR)
        with _connect(scratch) as conn:
            count = conn.execute(
                "SELECT count(*) FROM pg_tables WHERE schemaname = 'public' AND tablename = ANY(%s)",
                (NINE_TABLES,),
            ).fetchone()
            assert count is not None and count[0] == 9
    finally:
        _drop_database(scratch)
