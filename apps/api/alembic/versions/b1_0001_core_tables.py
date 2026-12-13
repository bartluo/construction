"""B1 首批九张业务表与 RLS 上下文基础设施

Revision ID: b1_0001_core
Revises:
Create Date: 2026-12-13

授权依据：docs/decision/20261213/B1_IMPLEMENTATION_AUTHORIZATION_001.md
设计依据：docs/engineering/04_DATABASE_DESIGN.md §5.1/§5.2/§5.3.1/§6.2/§6.5、
         docs/engineering/05_DATA_DICTIONARY.md §1/§3.x

迁移顺序（固定，不得调序）：
companies → users → roles → permissions → role_permissions
→ project_groups → projects → project_teams → user_roles

设计边界：
- project_teams 无 role_id；FK-05 维持 REMOVED 且编号不复用。
- user_roles.supplier_id 可空且 P0 不建外键（SCOPE-OPEN-01）。
- user_roles 五列唯一键使用 NULLS NOT DISTINCT。
- 未批准的有效成员校验触发器（trg_user_roles_active_membership / trg_pt_leave_revoke）不实现。
- 不创建 cp_audit_ro 角色（AUDIT-D4 = IMPLEMENTATION BLOCKED），因此不向其授予任何权限。
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "b1_0001_core"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


ROLE_DDL = """
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'cp_migration') THEN
    CREATE ROLE cp_migration NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE BYPASSRLS;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'cp_app') THEN
    CREATE ROLE cp_app NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'cp_worker') THEN
    CREATE ROLE cp_worker NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
  END IF;
END
$$;
"""

CONTEXT_SCHEMA_DDL = """
CREATE SCHEMA IF NOT EXISTS security AUTHORIZATION cp_migration;
REVOKE ALL ON SCHEMA security FROM PUBLIC;
CREATE EXTENSION IF NOT EXISTS pgcrypto SCHEMA security;

CREATE TABLE security.app_context_secrets (
  role_name   name PRIMARY KEY,
  secret_hash bytea NOT NULL,
  rotated_at  timestamptz NOT NULL DEFAULT clock_timestamp()
);
REVOKE ALL ON security.app_context_secrets FROM PUBLIC;
ALTER TABLE security.app_context_secrets OWNER TO cp_migration;

CREATE TABLE security.app_contexts (
  token             uuid PRIMARY KEY,
  tenant_id         uuid NOT NULL,
  user_id           uuid,
  project_scope     uuid[] NOT NULL DEFAULT '{}',
  role_scope        text NOT NULL CHECK (role_scope IN ('member','company_admin','supplier','worker','audit')),
  supplier_id       uuid,
  backend_pid       int NOT NULL,
  xact_id           bigint NOT NULL,
  session_user_name name NOT NULL,
  issued_at         timestamptz NOT NULL DEFAULT clock_timestamp(),
  expires_at        timestamptz NOT NULL,
  CHECK (expires_at > issued_at),
  CHECK (role_scope <> 'supplier' OR (supplier_id IS NOT NULL AND project_scope = '{}')),
  CHECK (role_scope <> 'company_admin' OR user_id IS NOT NULL)
);
CREATE INDEX ix_app_contexts_backend ON security.app_contexts (backend_pid);
CREATE INDEX ix_app_contexts_expiry ON security.app_contexts (expires_at);
REVOKE ALL ON security.app_contexts FROM PUBLIC;
ALTER TABLE security.app_contexts OWNER TO cp_migration;
"""

CONTEXT_FUNCTION_DDL = """
CREATE OR REPLACE FUNCTION public.fn_context_open(
  p_bootstrap_secret text,
  p_tenant_id        uuid,
  p_user_id          uuid,
  p_project_scope    uuid[],
  p_role_scope       text,
  p_supplier_id      uuid DEFAULT NULL,
  p_ttl_seconds      int  DEFAULT 300
) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, security
AS $$
DECLARE
  v_hash   bytea;
  v_stored bytea;
  v_token  uuid;
BEGIN
  IF p_tenant_id IS NULL OR p_user_id IS NULL OR p_role_scope IS NULL THEN
    RAISE EXCEPTION '上下文参数不完整' USING ERRCODE = '22023';
  END IF;
  IF p_role_scope NOT IN ('member','company_admin','supplier','worker','audit') THEN
    RAISE EXCEPTION '非法 role_scope: %', p_role_scope USING ERRCODE = '22023';
  END IF;
  IF p_ttl_seconds IS NULL OR p_ttl_seconds <= 0 OR p_ttl_seconds > 3600 THEN
    RAISE EXCEPTION '上下文 TTL 必须在 1..3600 秒' USING ERRCODE = '22023';
  END IF;

  SELECT s.secret_hash INTO v_stored
    FROM security.app_context_secrets s
   WHERE s.role_name = session_user::name;
  IF NOT FOUND THEN
    RAISE EXCEPTION '当前连接角色不允许打开上下文' USING ERRCODE = '42501';
  END IF;

  v_hash := security.digest(p_bootstrap_secret, 'sha256');
  IF v_hash IS DISTINCT FROM v_stored THEN
    RAISE EXCEPTION '上下文引导密钥无效' USING ERRCODE = '28P01';
  END IF;

  DELETE FROM security.app_contexts c
   WHERE c.backend_pid = pg_backend_pid()
      OR c.expires_at <= clock_timestamp();

  v_token := gen_random_uuid();
  INSERT INTO security.app_contexts
    (token, tenant_id, user_id, project_scope, role_scope, supplier_id,
     backend_pid, xact_id, session_user_name, expires_at)
  VALUES
    (v_token, p_tenant_id, p_user_id, COALESCE(p_project_scope, '{}'), p_role_scope, p_supplier_id,
     pg_backend_pid(), txid_current(), session_user::name,
     clock_timestamp() + make_interval(secs => p_ttl_seconds));
  RETURN v_token;
END;
$$;

ALTER FUNCTION public.fn_context_open(text, uuid, uuid, uuid[], text, uuid, int) OWNER TO cp_migration;
REVOKE ALL ON FUNCTION public.fn_context_open(text, uuid, uuid, uuid[], text, uuid, int) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.fn_context_open(text, uuid, uuid, uuid[], text, uuid, int)
  TO cp_app, cp_worker;

CREATE OR REPLACE FUNCTION security.fn_context_token() RETURNS uuid
LANGUAGE plpgsql STABLE SECURITY DEFINER
SET search_path = pg_catalog, security
AS $$
DECLARE v_text text;
BEGIN
  v_text := current_setting('app.context_token', true);
  IF v_text IS NULL
     OR v_text !~* '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$' THEN
    RETURN NULL;
  END IF;
  RETURN v_text::uuid;
EXCEPTION WHEN invalid_text_representation THEN
  RETURN NULL;
END;
$$;
REVOKE ALL ON FUNCTION security.fn_context_token() FROM PUBLIC;
ALTER FUNCTION security.fn_context_token() OWNER TO cp_migration;
CREATE OR REPLACE FUNCTION security.fn_current_context()
RETURNS TABLE (tenant_id uuid, user_id uuid, project_scope uuid[], role_scope text, supplier_id uuid)
LANGUAGE plpgsql STABLE SECURITY DEFINER
SET search_path = pg_catalog, security
AS $$
DECLARE v_token uuid;
BEGIN
  v_token := security.fn_context_token();
  IF v_token IS NULL THEN
    RETURN;
  END IF;
  RETURN QUERY
    SELECT c.tenant_id, c.user_id, c.project_scope, c.role_scope, c.supplier_id
      FROM security.app_contexts c
     WHERE c.token             = v_token
       AND c.backend_pid       = pg_backend_pid()
       AND c.xact_id           = txid_current()
       AND c.session_user_name = session_user::name
       AND c.expires_at        > statement_timestamp();
END;
$$;
REVOKE ALL ON FUNCTION security.fn_current_context() FROM PUBLIC;
ALTER FUNCTION security.fn_current_context() OWNER TO cp_migration;
GRANT EXECUTE ON FUNCTION security.fn_current_context() TO cp_app, cp_worker;

CREATE OR REPLACE FUNCTION public.fn_current_tenant_id() RETURNS uuid
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, security AS $$
  SELECT tenant_id FROM security.fn_current_context();
$$;

CREATE OR REPLACE FUNCTION public.fn_current_user_id() RETURNS uuid
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, security AS $$
  SELECT user_id FROM security.fn_current_context();
$$;

CREATE OR REPLACE FUNCTION public.fn_current_project_scope() RETURNS uuid[]
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, security AS $$
  SELECT project_scope FROM security.fn_current_context();
$$;

CREATE OR REPLACE FUNCTION public.fn_is_company_admin() RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, security AS $$
  SELECT COALESCE((SELECT role_scope = 'company_admin' FROM security.fn_current_context()), false);
$$;

CREATE OR REPLACE FUNCTION public.fn_current_supplier_id() RETURNS uuid
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, security AS $$
  SELECT supplier_id FROM security.fn_current_context();
$$;

CREATE OR REPLACE FUNCTION public.fn_context_close(p_token uuid) RETURNS void
LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, security AS $$
  DELETE FROM security.app_contexts
   WHERE token = p_token
     AND backend_pid = pg_backend_pid()
     AND session_user_name = session_user::name;
$$;

ALTER FUNCTION public.fn_current_tenant_id() OWNER TO cp_migration;
ALTER FUNCTION public.fn_current_user_id() OWNER TO cp_migration;
ALTER FUNCTION public.fn_current_project_scope() OWNER TO cp_migration;
ALTER FUNCTION public.fn_is_company_admin() OWNER TO cp_migration;
ALTER FUNCTION public.fn_current_supplier_id() OWNER TO cp_migration;
ALTER FUNCTION public.fn_context_close(uuid) OWNER TO cp_migration;

REVOKE ALL ON FUNCTION public.fn_current_tenant_id() FROM PUBLIC;
REVOKE ALL ON FUNCTION public.fn_current_user_id() FROM PUBLIC;
REVOKE ALL ON FUNCTION public.fn_current_project_scope() FROM PUBLIC;
REVOKE ALL ON FUNCTION public.fn_is_company_admin() FROM PUBLIC;
REVOKE ALL ON FUNCTION public.fn_current_supplier_id() FROM PUBLIC;
REVOKE ALL ON FUNCTION public.fn_context_close(uuid) FROM PUBLIC;

GRANT EXECUTE ON FUNCTION public.fn_current_tenant_id(),
  public.fn_current_user_id(), public.fn_current_project_scope(),
  public.fn_is_company_admin(), public.fn_current_supplier_id()
  TO cp_app, cp_worker;
GRANT EXECUTE ON FUNCTION public.fn_context_close(uuid) TO cp_app, cp_worker;
"""

TABLE_DDL: list[str] = [
    # 1. companies（TENANT_ROOT：id 即 tenant_id）
    """
    CREATE TABLE public.companies (
      id            uuid PRIMARY KEY,
      name          varchar(200) NOT NULL,
      short_name    varchar(50),
      status        varchar(20) NOT NULL DEFAULT 'active',
      tax_no        varchar(50),
      contact_name  varchar(100),
      contact_phone varchar(30),
      created_at    timestamptz NOT NULL DEFAULT now(),
      updated_at    timestamptz NOT NULL DEFAULT now(),
      created_by    uuid NOT NULL,
      updated_by    uuid NOT NULL,
      deleted_at    timestamptz,
      version       integer NOT NULL DEFAULT 1,
      snapshot      jsonb,
      CONSTRAINT uq_companies_name UNIQUE (name),
      CONSTRAINT uq_companies_tax_no UNIQUE (tax_no)
    )
    """,
    # 2. users（TENANT_LEVEL）
    """
    CREATE TABLE public.users (
      id            uuid PRIMARY KEY,
      tenant_id     uuid NOT NULL,
      email         varchar(255) NOT NULL,
      phone         varchar(30),
      display_name  varchar(100) NOT NULL,
      user_type     varchar(20) NOT NULL DEFAULT 'internal',
      status        varchar(20) NOT NULL,
      last_login_at timestamptz,
      password_hash varchar(255),
      created_at    timestamptz NOT NULL DEFAULT now(),
      updated_at    timestamptz NOT NULL DEFAULT now(),
      created_by    uuid NOT NULL,
      updated_by    uuid NOT NULL,
      deleted_at    timestamptz,
      version       integer NOT NULL DEFAULT 1,
      snapshot      jsonb,
      CONSTRAINT uq_users_tenant_id UNIQUE (tenant_id, id),
      CONSTRAINT uq_users_tenant_email UNIQUE (tenant_id, email),
      CONSTRAINT ck_users_user_type CHECK (user_type IN ('internal')),
      CONSTRAINT fk_users_tenant_id FOREIGN KEY (tenant_id) REFERENCES public.companies (id)
    )
    """,
    # 3. roles（TENANT_LEVEL）
    """
    CREATE TABLE public.roles (
      id          uuid PRIMARY KEY,
      tenant_id   uuid NOT NULL,
      code        varchar(50) NOT NULL,
      name        varchar(100) NOT NULL,
      scope_type  varchar(20) NOT NULL,
      status      varchar(20) NOT NULL DEFAULT 'active',
      created_at  timestamptz NOT NULL DEFAULT now(),
      updated_at  timestamptz NOT NULL DEFAULT now(),
      created_by  uuid NOT NULL,
      updated_by  uuid NOT NULL,
      deleted_at  timestamptz,
      version     integer NOT NULL DEFAULT 1,
      snapshot    jsonb,
      CONSTRAINT uq_roles_tenant_id UNIQUE (tenant_id, id),
      CONSTRAINT uq_roles_tenant_code UNIQUE (tenant_id, code),
      CONSTRAINT ck_roles_scope_type CHECK (scope_type IN ('company', 'project', 'supplier')),
      CONSTRAINT fk_roles_tenant_id FOREIGN KEY (tenant_id) REFERENCES public.companies (id)
    )
    """,
    # 4. permissions（GLOBAL_REFERENCE）
    """
    CREATE TABLE public.permissions (
      id         uuid PRIMARY KEY,
      code       varchar(100) NOT NULL,
      module     varchar(50) NOT NULL,
      resource   varchar(100) NOT NULL,
      action     varchar(30) NOT NULL,
      name       varchar(100) NOT NULL,
      status     varchar(20) NOT NULL DEFAULT 'active',
      created_at timestamptz NOT NULL DEFAULT now(),
      updated_at timestamptz NOT NULL DEFAULT now(),
      created_by uuid NOT NULL,
      updated_by uuid NOT NULL,
      deleted_at timestamptz,
      version    integer NOT NULL DEFAULT 1,
      snapshot   jsonb,
      CONSTRAINT uq_permissions_code UNIQUE (code)
    )
    """,
    # 5. role_permissions（CONNECTION_TABLE）
    """
    CREATE TABLE public.role_permissions (
      tenant_id     uuid NOT NULL,
      role_id       uuid NOT NULL,
      permission_id uuid NOT NULL,
      CONSTRAINT pk_role_permissions PRIMARY KEY (tenant_id, role_id, permission_id),
      CONSTRAINT fk_role_permissions_role FOREIGN KEY (tenant_id, role_id)
        REFERENCES public.roles (tenant_id, id),
      CONSTRAINT fk_role_permissions_permission FOREIGN KEY (permission_id)
        REFERENCES public.permissions (id)
    )
    """,
    "CREATE INDEX ix_role_permissions_permission_id ON public.role_permissions (permission_id)",
    # 6. project_groups（TENANT_LEVEL）
    """
    CREATE TABLE public.project_groups (
      id          uuid PRIMARY KEY,
      tenant_id   uuid NOT NULL,
      code        varchar(50) NOT NULL,
      name        varchar(200) NOT NULL,
      manager_id  uuid,
      status      varchar(20) NOT NULL DEFAULT 'active',
      description text,
      created_at  timestamptz NOT NULL DEFAULT now(),
      updated_at  timestamptz NOT NULL DEFAULT now(),
      created_by  uuid NOT NULL,
      updated_by  uuid NOT NULL,
      deleted_at  timestamptz,
      version     integer NOT NULL DEFAULT 1,
      snapshot    jsonb,
      CONSTRAINT uq_pgroups_tenant_id UNIQUE (tenant_id, id),
      CONSTRAINT uq_pgroups_tenant_code UNIQUE (tenant_id, code),
      CONSTRAINT fk_project_groups_tenant_id FOREIGN KEY (tenant_id)
        REFERENCES public.companies (id),
      CONSTRAINT fk_pgroups_manager FOREIGN KEY (tenant_id, manager_id)
        REFERENCES public.users (tenant_id, id)
    )
    """,
    # 7. projects（PROJECT_LEVEL：project_id 为生成列）
    """
    CREATE TABLE public.projects (
      id                 uuid PRIMARY KEY,
      tenant_id          uuid NOT NULL,
      project_id         uuid GENERATED ALWAYS AS (id) STORED,
      group_id           uuid,
      code               varchar(50) NOT NULL,
      name               varchar(200) NOT NULL,
      location           varchar(255),
      status             varchar(20),
      contract_amount    numeric(18, 2),
      start_date         date,
      planned_end_date   date,
      actual_end_date    date,
      project_manager_id uuid NOT NULL,
      created_at         timestamptz NOT NULL DEFAULT now(),
      updated_at         timestamptz NOT NULL DEFAULT now(),
      created_by         uuid NOT NULL,
      updated_by         uuid NOT NULL,
      deleted_at         timestamptz,
      version            integer NOT NULL DEFAULT 1,
      snapshot           jsonb,
      CONSTRAINT uq_projects_tenant_project UNIQUE (tenant_id, project_id),
      CONSTRAINT uq_projects_tenant_code UNIQUE (tenant_id, code),
      CONSTRAINT fk_projects_tenant_id FOREIGN KEY (tenant_id) REFERENCES public.companies (id),
      CONSTRAINT fk_projects_group FOREIGN KEY (tenant_id, group_id)
        REFERENCES public.project_groups (tenant_id, id),
      CONSTRAINT fk_projects_manager FOREIGN KEY (tenant_id, project_manager_id)
        REFERENCES public.users (tenant_id, id)
    )
    """,
    # 8. project_teams（CONNECTION_TABLE：无 role_id、无 FK-05）
    """
    CREATE TABLE public.project_teams (
      tenant_id  uuid NOT NULL,
      project_id uuid NOT NULL,
      user_id    uuid NOT NULL,
      joined_at  timestamptz NOT NULL DEFAULT now(),
      left_at    timestamptz,
      is_owner   boolean NOT NULL DEFAULT false,
      CONSTRAINT fk_project_teams_project FOREIGN KEY (tenant_id, project_id)
        REFERENCES public.projects (tenant_id, project_id),
      CONSTRAINT fk_project_teams_user FOREIGN KEY (tenant_id, user_id)
        REFERENCES public.users (tenant_id, id)
    )
    """,
    "CREATE UNIQUE INDEX uq_pt_active ON public.project_teams (tenant_id, project_id, user_id) "
    "WHERE left_at IS NULL",
    # 9. user_roles（CONNECTION_TABLE：supplier_id 可空、P0 无外键）
    """
    CREATE TABLE public.user_roles (
      tenant_id   uuid NOT NULL,
      user_id     uuid NOT NULL,
      role_id     uuid NOT NULL,
      project_id  uuid,
      supplier_id uuid,
      scope_start timestamptz,
      scope_end   timestamptz,
      granted_by  uuid,
      revoked_at  timestamptz,
      CONSTRAINT fk_user_roles_user FOREIGN KEY (tenant_id, user_id)
        REFERENCES public.users (tenant_id, id),
      CONSTRAINT fk_user_roles_role FOREIGN KEY (tenant_id, role_id)
        REFERENCES public.roles (tenant_id, id),
      CONSTRAINT fk_user_roles_project FOREIGN KEY (tenant_id, project_id)
        REFERENCES public.projects (tenant_id, project_id)
    )
    """,
    "CREATE UNIQUE INDEX uq_user_roles_grant ON public.user_roles "
    "(tenant_id, user_id, role_id, project_id, supplier_id) NULLS NOT DISTINCT",
]

# 表 owner 与 RLS（04 §5.1/§5.2.1：方案 A 单策略 AND；ENABLE + FORCE）
TABLE_OWNER_RLS_DDL: list[str] = [
    "ALTER TABLE public.companies OWNER TO cp_migration",
    "ALTER TABLE public.users OWNER TO cp_migration",
    "ALTER TABLE public.roles OWNER TO cp_migration",
    "ALTER TABLE public.permissions OWNER TO cp_migration",
    "ALTER TABLE public.role_permissions OWNER TO cp_migration",
    "ALTER TABLE public.project_groups OWNER TO cp_migration",
    "ALTER TABLE public.projects OWNER TO cp_migration",
    "ALTER TABLE public.project_teams OWNER TO cp_migration",
    "ALTER TABLE public.user_roles OWNER TO cp_migration",
    "ALTER TABLE public.companies ENABLE ROW LEVEL SECURITY",
    "ALTER TABLE public.companies FORCE ROW LEVEL SECURITY",
    "CREATE POLICY companies_tenant_scope ON public.companies FOR SELECT "
    "USING (id = public.fn_current_tenant_id())",
    "ALTER TABLE public.users ENABLE ROW LEVEL SECURITY",
    "ALTER TABLE public.users FORCE ROW LEVEL SECURITY",
    "CREATE POLICY users_tenant_scope ON public.users FOR ALL "
    "USING (tenant_id = public.fn_current_tenant_id()) "
    "WITH CHECK (tenant_id = public.fn_current_tenant_id())",
    "ALTER TABLE public.roles ENABLE ROW LEVEL SECURITY",
    "ALTER TABLE public.roles FORCE ROW LEVEL SECURITY",
    "CREATE POLICY roles_tenant_scope ON public.roles FOR ALL "
    "USING (tenant_id = public.fn_current_tenant_id()) "
    "WITH CHECK (tenant_id = public.fn_current_tenant_id())",
    "ALTER TABLE public.permissions ENABLE ROW LEVEL SECURITY",
    "ALTER TABLE public.permissions FORCE ROW LEVEL SECURITY",
    "CREATE POLICY permissions_read_all ON public.permissions FOR SELECT USING (true)",
    "ALTER TABLE public.role_permissions ENABLE ROW LEVEL SECURITY",
    "ALTER TABLE public.role_permissions FORCE ROW LEVEL SECURITY",
    "CREATE POLICY role_permissions_tenant_scope ON public.role_permissions FOR ALL "
    "USING (tenant_id = public.fn_current_tenant_id()) "
    "WITH CHECK (tenant_id = public.fn_current_tenant_id())",
    "ALTER TABLE public.project_groups ENABLE ROW LEVEL SECURITY",
    "ALTER TABLE public.project_groups FORCE ROW LEVEL SECURITY",
    "CREATE POLICY project_groups_tenant_scope ON public.project_groups FOR ALL "
    "USING (tenant_id = public.fn_current_tenant_id()) "
    "WITH CHECK (tenant_id = public.fn_current_tenant_id())",
    "ALTER TABLE public.projects ENABLE ROW LEVEL SECURITY",
    "ALTER TABLE public.projects FORCE ROW LEVEL SECURITY",
    "CREATE POLICY projects_tenant_project_scope ON public.projects FOR ALL "
    "USING (tenant_id = public.fn_current_tenant_id() "
    "AND project_id = ANY (public.fn_current_project_scope())) "
    "WITH CHECK (tenant_id = public.fn_current_tenant_id() "
    "AND project_id = ANY (public.fn_current_project_scope()))",
    "ALTER TABLE public.project_teams ENABLE ROW LEVEL SECURITY",
    "ALTER TABLE public.project_teams FORCE ROW LEVEL SECURITY",
    "CREATE POLICY project_teams_scope ON public.project_teams FOR ALL "
    "USING (tenant_id = public.fn_current_tenant_id() "
    "AND project_id = ANY (public.fn_current_project_scope())) "
    "WITH CHECK (tenant_id = public.fn_current_tenant_id() "
    "AND project_id = ANY (public.fn_current_project_scope()))",
    "ALTER TABLE public.user_roles ENABLE ROW LEVEL SECURITY",
    "ALTER TABLE public.user_roles FORCE ROW LEVEL SECURITY",
    "CREATE POLICY user_roles_scope ON public.user_roles FOR ALL "
    "USING (tenant_id = public.fn_current_tenant_id() "
    "AND (project_id IS NULL OR project_id = ANY (public.fn_current_project_scope()))) "
    "WITH CHECK (tenant_id = public.fn_current_tenant_id() "
    "AND (project_id IS NULL OR project_id = ANY (public.fn_current_project_scope())))",
]

# cp_app / cp_worker 权限边界（04 §5.2.4：companies/permissions 无写权限；无 TRUNCATE/REFERENCES/TRIGGER）
GRANT_DDL: list[str] = [
    "GRANT USAGE ON SCHEMA public TO cp_app, cp_worker",
    "GRANT SELECT ON public.companies TO cp_app, cp_worker",
    "GRANT SELECT ON public.permissions TO cp_app, cp_worker",
    "GRANT SELECT, INSERT, UPDATE, DELETE ON public.users TO cp_app, cp_worker",
    "GRANT SELECT, INSERT, UPDATE, DELETE ON public.roles TO cp_app, cp_worker",
    "GRANT SELECT, INSERT, UPDATE, DELETE ON public.role_permissions TO cp_app, cp_worker",
    "GRANT SELECT, INSERT, UPDATE, DELETE ON public.project_groups TO cp_app, cp_worker",
    "GRANT SELECT, INSERT, UPDATE, DELETE ON public.projects TO cp_app, cp_worker",
    "GRANT SELECT, INSERT, UPDATE, DELETE ON public.project_teams TO cp_app, cp_worker",
    "GRANT SELECT, INSERT, UPDATE, DELETE ON public.user_roles TO cp_app, cp_worker",
    "REVOKE CREATE ON SCHEMA public FROM PUBLIC",
]

DROP_DDL: list[str] = [
    "DROP TABLE IF EXISTS public.user_roles",
    "DROP TABLE IF EXISTS public.project_teams",
    "DROP TABLE IF EXISTS public.projects",
    "DROP TABLE IF EXISTS public.project_groups",
    "DROP TABLE IF EXISTS public.role_permissions",
    "DROP TABLE IF EXISTS public.permissions",
    "DROP TABLE IF EXISTS public.roles",
    "DROP TABLE IF EXISTS public.users",
    "DROP TABLE IF EXISTS public.companies",
    "DROP FUNCTION IF EXISTS public.fn_context_close(uuid)",
    "DROP FUNCTION IF EXISTS public.fn_current_supplier_id()",
    "DROP FUNCTION IF EXISTS public.fn_is_company_admin()",
    "DROP FUNCTION IF EXISTS public.fn_current_project_scope()",
    "DROP FUNCTION IF EXISTS public.fn_current_user_id()",
    "DROP FUNCTION IF EXISTS public.fn_current_tenant_id()",
    "DROP FUNCTION IF EXISTS public.fn_context_open(text, uuid, uuid, uuid[], text, uuid, int)",
    "DROP SCHEMA IF EXISTS security CASCADE",
    "REVOKE ALL ON SCHEMA public FROM cp_app, cp_worker",
    # 角色是 PostgreSQL 集群级对象：其他库仍在引用时 PostgreSQL 拒绝 DROP ROLE。
    # 降级保持可重复执行——无依赖则清理，有依赖则保留并给出 NOTICE（不破坏其他库）。
    "DO $$ BEGIN DROP ROLE IF EXISTS cp_app; "
    "EXCEPTION WHEN dependent_objects_still_exist THEN "
    "RAISE NOTICE 'skip DROP ROLE cp_app: still referenced by other databases'; END $$;",
    "DO $$ BEGIN DROP ROLE IF EXISTS cp_worker; "
    "EXCEPTION WHEN dependent_objects_still_exist THEN "
    "RAISE NOTICE 'skip DROP ROLE cp_worker: still referenced by other databases'; END $$;",
    "DO $$ BEGIN DROP ROLE IF EXISTS cp_migration; "
    "EXCEPTION WHEN dependent_objects_still_exist THEN "
    "RAISE NOTICE 'skip DROP ROLE cp_migration: still referenced by other databases'; END $$;",
]


def upgrade() -> None:
    op.execute(ROLE_DDL)
    op.execute(CONTEXT_SCHEMA_DDL)
    op.execute(CONTEXT_FUNCTION_DDL)
    for statement in TABLE_DDL:
        op.execute(statement)
    for statement in TABLE_OWNER_RLS_DDL:
        op.execute(statement)
    for statement in GRANT_DDL:
        op.execute(statement)


def downgrade() -> None:
    for statement in DROP_DDL:
        op.execute(statement)
